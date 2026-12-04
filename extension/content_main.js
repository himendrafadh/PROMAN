/**
 * AI-PromptSecurity Main World Content Script (extension/content_main.js)
 * 
 * Runs in world: MAIN at document_start.
 * Intercepts window.fetch before any website script executes (Fail-Closed).
 * Sanitizes prompts via Service Worker, rewrites request body across all serializations,
 * verifies zero entity residue, and desanitizes response streams & DOM.
 */
(() => {
  "use strict";

  // Prevent multiple injections
  if (window.__AIPS_INITIALIZED__) return;
  window.__AIPS_INITIALIZED__ = true;

  // Adapter reference
  const getAdapter = () =>
    window.__AIPS_ADAPTER__ || {
      showPreview: async () => "send",
      showBlockedBanner: (r) => {},
      setStatus: () => {},
      filterOverlappingEntities: (e) => e,
    };

  // =========================================================================
  // 0. Configuration & Debug Logging (chrome.storage backed)
  // =========================================================================
  let isDebugActive = false;
  let isAipsEnabled = true;
  // Response restoration is disabled by default (reserved for future development).
  let isAipsRestore = false;

  function isDebug() {
    return isDebugActive || !!window.__AIPS_DEBUG__;
  }

  function isEnabled() {
    if (window.__AIPS_ENABLED__ !== undefined) {
      return !!window.__AIPS_ENABLED__;
    }
    return isAipsEnabled;
  }

  function isRestoreEnabled() {
    if (!isEnabled()) return false;
    if (window.__AIPS_RESTORE__ !== undefined) {
      return !!window.__AIPS_RESTORE__;
    }
    return isAipsRestore;
  }
  const debugMetrics = {
    total_sent: 0,
    successfully_replaced: 0,
    url_resets: 0,
    url_transitions: [],
    desanitizer_wrapped: 0,
    desanitizer_restored_hits: 0,
    sse_unhandled_shapes: [],
    last_unsupported_payload: null,
    blocked_reasons: {
      BACKEND_DOWN: 0,
      PROMPT_NOT_FOUND_IN_BODY: 0,
      RESIDUE_AFTER_REWRITE: 0,
      USER_CANCELLED: 0,
      INVALID_BACKEND_RESPONSE: 0,
      XHR_TRIPWIRE: 0,
      SECRET_BLOCKED: 0,
    },
  };

  function logDebugStats() {
    if (!isDebug()) return;
    // Log strictly numbers and reason codes - ZERO prompt text or entity values!
    console.info(
      "[AIPS Debug]",
      JSON.stringify({
        sent: debugMetrics.total_sent,
        replaced: debugMetrics.successfully_replaced,
        blocked: debugMetrics.blocked_reasons,
      })
    );
  }

  function recordBlock(reason) {
    if (debugMetrics.blocked_reasons[reason] !== undefined) {
      debugMetrics.blocked_reasons[reason]++;
    }
    if (isDebug()) {
      console.info("[AIPS Debug Blocked]", reason);
    }
    logDebugStats();
  }

  function recordSent(replaced = false) {
    debugMetrics.total_sent++;
    if (replaced) {
      debugMetrics.successfully_replaced++;
    }
    logDebugStats();
  }

  // Secure MessagePort IPC with Isolated World
  const isLocalTestHost =
    typeof window !== "undefined" &&
    window.location &&
    (window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost");
  let isolatedMainPort = null;
  const pendingPortRequests = new Map();
  const handledPopupRequestIds = new Set();

  function setupPortFromIsolated(port) {
    if (!port) return;
    isolatedMainPort = port;
    isolatedMainPort.onmessage = (event) => {
      if (!event.data) return;
      const { type, requestId, response, debug, enabled, restore } = event.data;
      if (type === "PAGE_STATE_REQUEST" || type === "RESTORE_NOW_REQUEST" || type === "CLEAR_MAP_REQUEST") {
        answerPopupRequest(type, requestId);
      } else if (type === "SET_CONFIG") {
        isDebugActive = !!debug;
        isAipsEnabled = enabled !== false;
        isAipsRestore = restore === true;
      } else if (type === "SANITIZE_RESPONSE" && requestId) {
        const handler = pendingPortRequests.get(requestId);
        if (handler) {
          pendingPortRequests.delete(requestId);
          handler(response);
        }
      }
    };
    try {
      isolatedMainPort.postMessage({ type: "PORT_ACK" });
    } catch (_) {}
  }

  // Popup requests. Replies carry counts only; entity values never leave this world.
  function answerPopupRequest(type, requestId) {
    if (!requestId) return;
    if (handledPopupRequestIds.has(requestId)) return;
    handledPopupRequestIds.add(requestId);
    if (handledPopupRequestIds.size > 200) {
      const oldest = handledPopupRequestIds.values().next().value;
      handledPopupRequestIds.delete(oldest);
    }

    const payload = {};
    if (type === "RESTORE_NOW_REQUEST") {
      payload.restored = restoreWholePage();
    } else if (type === "CLEAR_MAP_REQUEST") {
      conversationState.reset();
      payload.cleared = true;
    }
    payload.mapped = conversationState.placeholderToOriginal.size;
    payload.sent = debugMetrics.total_sent;
    payload.replaced = debugMetrics.successfully_replaced;
    payload.blocked = Object.values(debugMetrics.blocked_reasons).reduce((a, b) => a + b, 0);
    if (isolatedMainPort) {
      isolatedMainPort.postMessage({ type: "POPUP_RESPONSE", requestId, payload });
    } else {
      window.postMessage({ source: "AIPS_MAIN", type: "POPUP_RESPONSE", requestId, payload }, "*");
    }
  }

  window.addEventListener(
    "__AIPS_PORT_TRANSFER__",
    (e) => {
      if (e.detail && e.detail.port) {
        setupPortFromIsolated(e.detail.port);
        e.stopImmediatePropagation();
      }
    },
    true
  );

  window.dispatchEvent(new CustomEvent("__AIPS_REQUEST_PORT__"));

  // Listen for config and popup fallback messages.
  // On production origins, config updates are ONLY trusted over the isolated MessagePort
  // so host-page scripts in MAIN world cannot disable protection via window.postMessage.
  window.addEventListener("message", (event) => {
    if (event.source !== window || !event.data) return;
    if (event.data.source === "AIPS_ISOLATED") {
      const t = event.data.type;
      if (t === "AIPS_PORT_TRANSFER" && event.ports && event.ports[0] && !isolatedMainPort) {
        setupPortFromIsolated(event.ports[0]);
        return;
      }
      if (t === "PAGE_STATE_REQUEST" || t === "RESTORE_NOW_REQUEST" || t === "CLEAR_MAP_REQUEST") {
        if (!isolatedMainPort || isLocalTestHost) {
          answerPopupRequest(t, event.data.requestId);
        }
        return;
      }
      if (!isLocalTestHost) return;
      if (event.data.type === "SET_CONFIG") {
        isDebugActive = !!event.data.debug;
        isAipsEnabled = event.data.enabled !== false;
        isAipsRestore = event.data.restore === true;
      } else if (event.data.type === "SET_DEBUG_MODE") {
        isDebugActive = !!event.data.debug;
      } else if (event.data.type === "SET_ENABLED_MODE") {
        isAipsEnabled = event.data.enabled !== false;
      } else if (event.data.type === "SET_RESTORE_MODE") {
        isAipsRestore = event.data.restore === true;
      }
    }
  });

  // Expose metrics container for tests
  window.__AIPS_METRICS__ = debugMetrics;

  // =========================================================================
  // 1. In-Memory Conversation Mapping State (Per-Tab, Never to Disk)
  // =========================================================================
  const ENTITY_TYPE_TO_PREFIX = {
    PERSON: "PERSON",
    EMAIL_ADDRESS: "EMAIL",
    ID_NIK: "NIK",
    ID_PHONE: "PHONE",
    ID_NPWP: "NPWP",
    ID_ADDRESS: "ADDRESS",
    CREDIT_CARD: "CARD",
    API_KEY: "APIKEY",
  };

  function normalizeEntityPrefix(entityType) {
    const raw = String(entityType || "").toUpperCase();
    if (!raw) return "ENTITY";
    return ENTITY_TYPE_TO_PREFIX[raw] || raw.replace(/^ID_/, "");
  }

  const conversationState = {
    // Key: `${prefix}:${entity_value.trim().toLowerCase()}` -> assignedPlaceholder
    entityToPlaceholder: new Map(),
    // Counter per entity placeholder prefix: { PERSON: 1, EMAIL: 1, ... }
    typeCounters: {
      PERSON: 1,
      EMAIL: 1,
      NIK: 1,
      PHONE: 1,
      NPWP: 1,
      ADDRESS: 1,
      CARD: 1,
      APIKEY: 1,
    },
    // Reverse lookup: normalized placeholder -> original entity value
    placeholderToOriginal: new Map(),

    reset() {
      this.entityToPlaceholder.clear();
      this.typeCounters = {
        PERSON: 1,
        EMAIL: 1,
        NIK: 1,
        PHONE: 1,
        NPWP: 1,
        ADDRESS: 1,
        CARD: 1,
        APIKEY: 1,
      };
      this.placeholderToOriginal.clear();
    },

    /**
     * Computes conversation-level placeholder renumbering without mutating state
     * until `commit()` is called (prevents state pollution on user cancel or fail-closed).
     * Uses single-pass regex substitution to prevent sequential placeholder collisions.
     */
    prepareBackendMapping(backendMapping, maskedText, extractedEntities) {
      if (!backendMapping || typeof backendMapping !== "object") {
        return {
          conversationMaskedText: maskedText,
          updatedEntities: extractedEntities || [],
          commit() {},
        };
      }

      const backendToConv = new Map();
      const stagedEntityToPlaceholder = new Map(this.entityToPlaceholder);
      const stagedCounters = { ...this.typeCounters };
      const stagedPlaceholderToOriginal = new Map();

      for (const [backendPh, origValue] of Object.entries(backendMapping)) {
        if (!origValue) continue;

        // Parse entity prefix from placeholder (e.g., "{{PERSON_1}}" -> "PERSON")
        const typeMatch = backendPh.match(/^\{\{\s*([A-Za-z_]+)_[0-9]+\s*\}\}$/);
        const entityPrefix = typeMatch ? normalizeEntityPrefix(typeMatch[1]) : "ENTITY";

        const entityKey = `${entityPrefix}:${origValue.trim().toLowerCase()}`;
        let convPh;

        if (stagedEntityToPlaceholder.has(entityKey)) {
          convPh = stagedEntityToPlaceholder.get(entityKey);
        } else {
          const counter = stagedCounters[entityPrefix] || 1;
          convPh = `{{${entityPrefix}_${counter}}}`;
          stagedCounters[entityPrefix] = counter + 1;
          stagedEntityToPlaceholder.set(entityKey, convPh);
        }

        backendToConv.set(backendPh, convPh);
        stagedPlaceholderToOriginal.set(convPh, origValue);
      }

      // Single-pass replacement prevents chained overwrite collisions
      // (e.g., {{PERSON_1}} -> {{PERSON_2}} followed by {{PERSON_2}} -> {{PERSON_3}})
      const conversationMaskedText =
        typeof maskedText === "string"
          ? maskedText.replace(/\{\{\s*[A-Za-z_]+_[0-9]+\s*\}\}/g, (match) =>
              backendToConv.has(match) ? backendToConv.get(match) : match
            )
          : maskedText;

      // Update extracted entities with conversation placeholders using normalized prefixes
      const updatedEntities = (extractedEntities || []).map((ent) => {
        const val = ent.entity_value || ent.value || "";
        const prefix = normalizeEntityPrefix(ent.entity_type || ent.type || "");
        const key = `${prefix}:${val.trim().toLowerCase()}`;
        const convPh = stagedEntityToPlaceholder.get(key) || ent.placeholder || "";
        return {
          ...ent,
          assigned_placeholder: convPh,
          placeholder: convPh,
        };
      });

      const commit = () => {
        for (const [k, v] of stagedEntityToPlaceholder.entries()) {
          this.entityToPlaceholder.set(k, v);
        }
        this.typeCounters = { ...this.typeCounters, ...stagedCounters };
        for (const [ph, orig] of stagedPlaceholderToOriginal.entries()) {
          this.placeholderToOriginal.set(ph, orig);
        }
      };

      return { conversationMaskedText, updatedEntities, commit };
    },

    /**
     * Re-numbers backend placeholders into conversation-level scope and commits immediately.
     */
    applyBackendMapping(backendMapping, maskedText, extractedEntities) {
      const prepared = this.prepareBackendMapping(backendMapping, maskedText, extractedEntities);
      prepared.commit();
      return {
        conversationMaskedText: prepared.conversationMaskedText,
        updatedEntities: prepared.updatedEntities,
      };
    },
  };

  // Expose state container for tests
  window.__AIPS_CONVERSATION_STATE__ = conversationState;

  // =========================================================================
  // 2. Messaging Bridge to Service Worker via Isolated Content Script
  // =========================================================================
  function getConversationId() {
    try {
      const raw = window.location.origin + window.location.pathname;
      let h = 0x811c9dc5;
      for (let i = 0; i < raw.length; i++) {
        h ^= raw.charCodeAt(i);
        h = Math.imul(h, 0x01000193);
      }
      return (h >>> 0).toString(16).padStart(8, "0").slice(0, 8);
    } catch {
      return "00000000";
    }
  }

  // SPA navigation tracking and state cleanup
  let activeConversationId = getConversationId();
  let activePathname = window.location.pathname;
  let pendingNewChatAdoption = false;
  let lastNavMethod = "";

  // A brand-new chat lives at a root-like path until the first reply is created,
  // then the site rewrites the URL to /c/<id>, /chat/<id>, /app/<id>, ...
  function isNewChatPath(pathname) {
    return /^\/(?:new|app|chat)?\/?$/.test(pathname || "/");
  }

  function classifyPathForMetrics(pathname) {
    if (isNewChatPath(pathname)) return "NEW_CHAT";
    if (/^\/(?:c|app|chat)\/[^/]+/.test(pathname || "")) return "CHAT_ID";
    if (/^\/g\/[^/]+/.test(pathname || "")) return "GPT_APP";
    return "OTHER";
  }

  function checkUrlChangeAndResetState() {
    const currentId = getConversationId();
    if (currentId === activeConversationId) return;

    const previousPath = activePathname;
    activeConversationId = currentId;
    activePathname = window.location.pathname;

    // New chat -> its own freshly created conversation URL is the SAME conversation:
    // keep the mapping, otherwise the first reply loses its restoration and numbering
    // restarts at 1 while the AI still sees the old placeholders.
    // Also handle 2-step new-chat allocation (NEW_CHAT -> temp CHAT_ID during async sanitize -> final CHAT_ID).
    const adoptedNewChat =
      conversationState.placeholderToOriginal.size > 0 &&
      !isNewChatPath(activePathname) &&
      (isNewChatPath(previousPath) || (pendingNewChatAdoption && lastNavMethod !== "push"));
    if (adoptedNewChat) {
      pendingNewChatAdoption = false;
      debugMetrics.url_transitions.push(`${classifyPathForMetrics(previousPath)}->${classifyPathForMetrics(activePathname)}:ADOPTED`);
      if (debugMetrics.url_transitions.length > 20) debugMetrics.url_transitions.shift();
      return;
    }

    // If transitioning from NEW_CHAT -> CHAT_ID before COMMIT ran (e.g. while requestSanitize is awaiting),
    // keep pendingNewChatAdoption armed so the subsequent temp->final CHAT_ID rewrite adopts the mapping.
    if (!(pendingNewChatAdoption && isNewChatPath(previousPath) && conversationState.placeholderToOriginal.size === 0)) {
      pendingNewChatAdoption = false;
    }

    debugMetrics.url_resets++;
    debugMetrics.url_transitions.push(`${classifyPathForMetrics(previousPath)}->${classifyPathForMetrics(activePathname)}:RESET`);
    if (debugMetrics.url_transitions.length > 20) debugMetrics.url_transitions.shift();

    conversationState.reset();
    capturedPromptText = "";
    latestEditorText = "";
  }

  const originalPushState = window.history.pushState;
  if (typeof originalPushState === "function") {
    window.history.pushState = function () {
      lastNavMethod = "push";
      const result = originalPushState.apply(this, arguments);
      checkUrlChangeAndResetState();
      return result;
    };
  }

  const originalReplaceState = window.history.replaceState;
  if (typeof originalReplaceState === "function") {
    window.history.replaceState = function () {
      lastNavMethod = "replace";
      const result = originalReplaceState.apply(this, arguments);
      checkUrlChangeAndResetState();
      return result;
    };
  }

  window.addEventListener("popstate", () => {
    lastNavMethod = "pop";
    checkUrlChangeAndResetState();
  });
  if (typeof window.navigation === "object" && window.navigation && typeof window.navigation.addEventListener === "function") {
    window.navigation.addEventListener("navigatesuccess", () => {
      lastNavMethod = "nav";
      checkUrlChangeAndResetState();
    });
  }

  function requestSanitize(text) {
    return new Promise((resolve, reject) => {
      const requestId = "aips_" + Math.random().toString(36).slice(2, 11);
      // Keep client timeout slightly above background.js TIMEOUT_MS (6000 ms)
      const timeoutTimer = setTimeout(() => {
        pendingPortRequests.delete(requestId);
        window.removeEventListener("message", onMessage);
        reject(new Error("AIPS: Sanitization request timed out"));
      }, 7000);

      function handleResponse(response) {
        clearTimeout(timeoutTimer);
        pendingPortRequests.delete(requestId);
        window.removeEventListener("message", onMessage);
        if (response && response.success) {
          resolve(response.data);
        } else {
          reject(new Error((response && response.error) || "Sanitization failed"));
        }
      }

      function onMessage(event) {
        if (event.source !== window || !event.data) return;
        const { source, type, requestId: resId, response } = event.data;
        if (source === "AIPS_ISOLATED" && type === "SANITIZE_RESPONSE" && resId === requestId) {
          handleResponse(response);
        }
      }

      if (isLocalTestHost || !isolatedMainPort) {
        window.addEventListener("message", onMessage);
      }
      pendingPortRequests.set(requestId, handleResponse);

      const requestPayload = {
        type: "SANITIZE_REQUEST",
        requestId,
        text,
        conversation_id: getConversationId(),
      };

      // In localhost mock-backend tests, route strictly to window.postMessage so mock handler intercepts
      if (isLocalTestHost && window.__MOCK_BACKEND__) {
        window.postMessage(
          {
            source: "AIPS_MAIN",
            ...requestPayload,
          },
          "*"
        );
        return;
      }

      if (isolatedMainPort) {
        isolatedMainPort.postMessage(requestPayload);
      }

      // Only emit on window.postMessage in localhost test harnesses or if port handshake hasn't completed.
      // Never broadcast raw prompts to MAIN world window.postMessage on production AI sites.
      if (!isolatedMainPort || isLocalTestHost) {
        window.postMessage(
          {
            source: "AIPS_MAIN",
            ...requestPayload,
          },
          "*"
        );
      }
    });
  }

  // =========================================================================
  // 3. DOM Editor Hook & Structural Payload Extraction (Anti-Fail-Open)
  // =========================================================================
  let capturedPromptText = "";
  let latestEditorText = "";

  function readEditorText() {
    const selectors = [
      "#prompt-input", // Mock Chat Page
      "#prompt-textarea", // ChatGPT
      "form textarea",
      "div.ProseMirror[contenteditable='true']",
      "div[contenteditable='true']",
      "textarea",
    ];

    for (const sel of selectors) {
      const el = document.querySelector(sel);
      if (el) {
        // Do not read from assistant response cards or artifact components
        if (
          el.closest &&
          el.closest(
            '.writing-card, #writing-card-area, #response-area, [data-message-author-role="assistant"], [data-message-author-role="system"], .agent-turn, .model-response'
          )
        ) {
          continue;
        }
        if (el.tagName === "TEXTAREA" || el.tagName === "INPUT") {
          const val = el.value;
          if (val && val.trim().length > 0) return val;
        } else {
          const val = el.innerText || el.textContent;
          if (val && val.trim().length > 0) return val;
        }
      }
    }
    return "";
  }

  function updateLatestEditor(e) {
    const el = e.target;
    if (!el) return;
    if (
      el.closest &&
      el.closest(
        '.writing-card, #writing-card-area, #response-area, [data-message-author-role="assistant"], [data-message-author-role="system"], .agent-turn, .model-response'
      )
    ) {
      return;
    }
    let text = "";
    if (el.tagName === "TEXTAREA" || el.tagName === "INPUT") {
      text = el.value;
    } else if (el.isContentEditable || (el.getAttribute && el.getAttribute("contenteditable") === "true")) {
      text = el.innerText || el.textContent;
    }
    if (text && text.trim().length > 0) {
      latestEditorText = text.trim();
    }
  }

  window.addEventListener("input", updateLatestEditor, true);
  window.addEventListener("beforeinput", updateLatestEditor, true);
  window.addEventListener("keyup", updateLatestEditor, true);
  window.addEventListener("change", updateLatestEditor, true);

  window.addEventListener(
    "keydown",
    (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        const text = readEditorText() || latestEditorText;
        if (text) capturedPromptText = text;
      }
    },
    true
  );

  window.addEventListener(
    "click",
    (e) => {
      const btn = e.target.closest("button, [role='button'], input[type='submit']");
      if (btn) {
        const text = readEditorText() || latestEditorText;
        if (text) capturedPromptText = text;
      }
    },
    true
  );

  window.addEventListener(
    "submit",
    () => {
      const text = readEditorText() || latestEditorText;
      if (text) capturedPromptText = text;
    },
    true
  );

  /**
   * Structural Payload Detection (Bebas Ketergantungan DOM):
   * Extracts user prompt directly from outgoing JSON or form body across ChatGPT, Claude, and Gemini formats.
   */
  function extractPromptFromPayload(bodyString) {
    if (!bodyString || typeof bodyString !== "string") return null;
    try {
      const parsed = JSON.parse(bodyString);
      if (parsed && typeof parsed === "object") {
        // 1. ChatGPT format: messages array with role user and content.parts
        if (Array.isArray(parsed.messages)) {
          for (let i = parsed.messages.length - 1; i >= 0; i--) {
            const msg = parsed.messages[i];
            if (!msg) continue;
            const isUser = (msg.author && msg.author.role === "user") || msg.role === "user";
            if (isUser && msg.content) {
              if (Array.isArray(msg.content.parts) && msg.content.parts.length > 0) {
                const textParts = msg.content.parts.filter(
                  (p) => typeof p === "string" && p.trim().length > 0
                );
                if (textParts.length > 0) {
                  return textParts.join("\n");
                }
              } else if (typeof msg.content === "string" && msg.content.trim().length > 0) {
                return msg.content;
              } else if (Array.isArray(msg.content)) {
                // Anthropic format: content: [{type: "text", text: "..."}]
                const textBlocks = msg.content
                  .filter((b) => b && b.type === "text" && typeof b.text === "string")
                  .map((b) => b.text);
                if (textBlocks.length > 0) {
                  return textBlocks.join("\n");
                }
              }
            }
          }
        }

        // 2. Completion API payload format (OpenAI / Anthropic Claude / generic completion)
        if (
          parsed.model ||
          parsed.stream !== undefined ||
          parsed.action === "next" ||
          parsed.parent_message_uuid !== undefined ||
          parsed.timezone !== undefined ||
          parsed.rendering_mode !== undefined ||
          parsed.locale !== undefined ||
          Array.isArray(parsed.attachments)
        ) {
          if (typeof parsed.prompt === "string" && parsed.prompt.trim().length > 0) {
            return parsed.prompt;
          }
          if (typeof parsed.input === "string" && parsed.input.trim().length > 0) {
            return parsed.input;
          }
        }
      }
    } catch {
      // Not plain JSON
    }

    // 3. Gemini format (URL-encoded f.req parameter, supporting both %20 and '+' space encoding)
    if (bodyString.includes("f.req=")) {
      try {
        const match = bodyString.match(/(?:^|&)f\.req=([^&]+)/);
        if (match) {
          const outerRaw = decodeURIComponent(match[1].replace(/\+/g, " "));
          const outer = JSON.parse(outerRaw);
          if (Array.isArray(outer) && typeof outer[1] === "string") {
            const inner = JSON.parse(outer[1]);
            if (Array.isArray(inner) && Array.isArray(inner[0]) && typeof inner[0][0] === "string") {
              return inner[0][0];
            }
          }
        }
      } catch {}
    }

    return null;
  }

  // =========================================================================
  // 4. Serialization Helpers: Multi-Format Matching & Replacement
  // =========================================================================
  function getSerializationVariants(text, replacement) {
    const pairs = [];
    function add(orig, rep) {
      if (orig && rep && orig !== rep) {
        pairs.push({ orig, rep });
      }
    }

    // 1. Raw
    add(text, replacement);

    // 2. JSON-escaped
    const jsonOrig = JSON.stringify(text).slice(1, -1);
    const jsonRep = JSON.stringify(replacement).slice(1, -1);
    add(jsonOrig, jsonRep);

    // JSON with escaped forward slash
    const jsonSlashOrig = jsonOrig.replace(/\//g, "\\/");
    const jsonSlashRep = jsonRep.replace(/\//g, "\\/");
    add(jsonSlashOrig, jsonSlashRep);

    // 3. Double JSON-escaped (nested string within JSON string)
    const dblJsonOrig = JSON.stringify(jsonOrig).slice(1, -1);
    const dblJsonRep = JSON.stringify(jsonRep).slice(1, -1);
    add(dblJsonOrig, dblJsonRep);

    // 4. URL-encoded
    const urlOrig = encodeURIComponent(text);
    const urlRep = encodeURIComponent(replacement);
    add(urlOrig, urlRep);

    // 5. URL-encoded with '+' for spaces
    const urlPlusOrig = urlOrig.replace(/%20/g, "+");
    const urlPlusRep = urlRep.replace(/%20/g, "+");
    add(urlPlusOrig, urlPlusRep);

    function encodeFormStrict(str) {
      return encodeURIComponent(str)
        .replace(/[!'()*]/g, (c) => "%" + c.charCodeAt(0).toString(16).toUpperCase())
        .replace(/%20/g, "+");
    }

    // 6. URL-encoded of JSON-escaped
    const urlJsonOrig = encodeURIComponent(jsonOrig);
    const urlJsonRep = encodeURIComponent(jsonRep);
    add(urlJsonOrig, urlJsonRep);

    const urlJsonPlusOrig = urlJsonOrig.replace(/%20/g, "+");
    const urlJsonPlusRep = urlJsonRep.replace(/%20/g, "+");
    add(urlJsonPlusOrig, urlJsonPlusRep);

    // 7. URL-encoded of double JSON-escaped (e.g. Gemini f.req body)
    const urlDblJsonOrig = encodeURIComponent(dblJsonOrig);
    const urlDblJsonRep = encodeURIComponent(dblJsonRep);
    add(urlDblJsonOrig, urlDblJsonRep);

    const urlDblJsonPlusOrig = urlDblJsonOrig.replace(/%20/g, "+");
    const urlDblJsonPlusRep = urlDblJsonRep.replace(/%20/g, "+");
    add(urlDblJsonPlusOrig, urlDblJsonPlusRep);

    // 8. Strict URLSearchParams form encoding (encodes ()'!* and '+' for spaces)
    add(encodeFormStrict(dblJsonOrig), encodeFormStrict(dblJsonRep));
    add(encodeFormStrict(jsonOrig), encodeFormStrict(jsonRep));
    add(encodeFormStrict(text), encodeFormStrict(replacement));

    // Sort descending by length so larger substrings match before sub-fragments
    pairs.sort((a, b) => b.orig.length - a.orig.length);
    return pairs;
  }

  function getEntityResidueTokens(entityValue) {
    if (!entityValue || typeof entityValue !== "string") return [];
    const val = entityValue.trim();
    if (!val) return [];

    const tokens = new Set();
    // Raw
    tokens.add(val);

    // JSON-escaped
    const jsonVal = JSON.stringify(val).slice(1, -1);
    tokens.add(jsonVal);
    tokens.add(jsonVal.replace(/\//g, "\\/"));

    // Double JSON-escaped
    const dblJson = JSON.stringify(jsonVal).slice(1, -1);
    tokens.add(dblJson);

    // URL-encoded
    const urlVal = encodeURIComponent(val);
    tokens.add(urlVal);
    tokens.add(urlVal.replace(/%20/g, "+"));

    // URL-encoded of JSON-escaped
    const urlJson = encodeURIComponent(jsonVal);
    tokens.add(urlJson);
    tokens.add(urlJson.replace(/%20/g, "+"));

    // URL-encoded of double JSON-escaped
    const urlDblJson = encodeURIComponent(dblJson);
    tokens.add(urlDblJson);
    tokens.add(urlDblJson.replace(/%20/g, "+"));

    // Filter out trivial tokens (empty or whitespace)
    return Array.from(tokens).filter((t) => t.length > 0);
  }

  // =========================================================================
  // 5. Response Stream & DOM Desanitization
  // =========================================================================
  // Restores {{TYPE_N}} placeholders. When escapeJson is true the restored value is
  // JSON-string-escaped, so values containing quotes, backslashes or newlines cannot
  // corrupt a JSON / SSE response body.
  function restorePlaceholdersWithCount(text, placeholderMap, escapeJson = false) {
    if (!text || !placeholderMap) return { text, count: 0 };
    const isMap = placeholderMap instanceof Map;
    const size = isMap ? placeholderMap.size : Object.keys(placeholderMap).length;
    if (size === 0) return { text, count: 0 };

    let count = 0;
    // Match {{TYPE_INDEX}} with optional whitespace, case variations, or missing one brace
    const restored = text.replace(/(?:\{\{|\{)\s*([A-Za-z_]+_[0-9]+)\s*(?:\}\}|\})/gi, (match, inner) => {
      const normalizedKey = "{{" + inner.replace(/\s+/g, "").toUpperCase() + "}}";
      let value;
      if (isMap) {
        if (placeholderMap.has(normalizedKey)) value = placeholderMap.get(normalizedKey);
      } else if (Object.prototype.hasOwnProperty.call(placeholderMap, normalizedKey)) {
        value = placeholderMap[normalizedKey];
      }
      if (typeof value !== "string") return match;
      count++;
      return escapeJson ? JSON.stringify(value).slice(1, -1) : value;
    });
    return { text: restored, count };
  }

  function restorePlaceholders(text, placeholderMap, escapeJson = false) {
    return restorePlaceholdersWithCount(text, placeholderMap, escapeJson).text;
  }

  // Only textual bodies may be rewritten. Binary payloads (images, protobuf, audio)
  // would be corrupted by a UTF-8 decode/encode round trip.
  function isTextualResponse(response) {
    const type = ((response.headers && response.headers.get("content-type")) || "").toLowerCase();
    return /(?:text\/|json|event-stream|x-ndjson|javascript|xml)/.test(type);
  }

  function isJsonLikeResponse(response) {
    const type = ((response.headers && response.headers.get("content-type")) || "").toLowerCase();
    return /(?:json|event-stream|x-ndjson)/.test(type);
  }

  /**
   * Finds the index in `str` where a trailing partial placeholder starts (e.g. "{{", "{{PER", "{PERSON_1}"),
   * or returns `str.length` if there is no trailing partial placeholder.
   */
  function findTrailingPartialPlaceholderIndex(str) {
    if (!str) return 0;
    const match = str.match(/(?:\{\{|\{)[A-Za-z0-9_ ]*\}?$/);
    if (!match) return str.length;
    if (str.endsWith("}}")) return str.length;
    // Complete single-brace placeholder like "{PERSON_1}" should be restored immediately, not held
    if (/^\{\s*[A-Za-z_]+_[0-9]+\s*\}$/.test(match[0])) return str.length;
    if (match[0].length > 32) return str.length;
    return str.length - match[0].length;
  }

  function isSseResponse(response) {
    const type = ((response.headers && response.headers.get("content-type")) || "").toLowerCase();
    return type.includes("event-stream");
  }

  /**
   * Desanitizes response body streams (including SSE / Server-Sent Events from ChatGPT).
   * - For `text/event-stream`, coalesces token-split placeholders across consecutive SSE `delta`
   *   JSON events (e.g. `{"v":"{{"}` + `{"v":"PERSON"}` + `{"v":"_1"}` + `{"v":"}}"}`) so
   *   placeholders are restored BEFORE the client Markdown/UI renderer ever sees `{{...}}`.
   * - Also buffers chunk-split placeholders across raw byte chunk boundaries.
   */
  function createDesanitizedResponse(response, placeholderMap) {
    if (!response || !response.body || typeof response.body.getReader !== "function") {
      return response;
    }

    if (!isTextualResponse(response)) {
      return response;
    }
    const escapeJson = isJsonLikeResponse(response);
    const sseMode = isSseResponse(response);

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    const encoder = new TextEncoder();

    if (sseMode) {
      let sseBuffer = "";
      let pendingTail = "";
      let pendingMeta = null; // { eventName, p, o, isPatchArray }
      let activeDeltaPath = null;

      function emitSseJsonBlock(controller, meta, valueStr) {
        let payloadObj;
        if (meta && meta.claudeIndex !== undefined) {
          payloadObj = {
            type: "content_block_delta",
            index: meta.claudeIndex,
            delta: { type: "text_delta", text: valueStr },
          };
        } else if (meta && meta.isPatchArray) {
          payloadObj = {
            ...(meta.p !== undefined || meta.o !== undefined ? { o: "patch" } : {}),
            v: [{ ...(meta.p !== undefined ? { p: meta.p } : {}), o: "append", v: valueStr }],
          };
        } else {
          payloadObj = {};
          if (meta && meta.p !== undefined) payloadObj.p = meta.p;
          if (meta && meta.o !== undefined) payloadObj.o = meta.o;
          payloadObj.v = valueStr;
        }
        const prefix = meta && meta.eventName ? `event: ${meta.eventName}\n` : "";
        controller.enqueue(encoder.encode(`${prefix}data: ${JSON.stringify(payloadObj)}\n\n`));
      }

      function flushPendingTail(controller) {
        if (!pendingTail) {
          pendingMeta = null;
          return;
        }
        const res = restorePlaceholdersWithCount(pendingTail, placeholderMap, false);
        debugMetrics.desanitizer_restored_hits += res.count;
        emitSseJsonBlock(controller, pendingMeta, res.text);
        pendingTail = "";
        pendingMeta = null;
      }

      function processSseBlock(controller, block) {
        if (!block || !block.trim()) {
          controller.enqueue(encoder.encode(block + "\n\n"));
          return;
        }

        const lines = block.split(/\r?\n/);
        let eventName = null;
        let dataLine = null;
        let isSimpleDataEvent = true;

        for (const line of lines) {
          if (line.startsWith("event:")) {
            eventName = line.slice(6).trim();
          } else if (line.startsWith("data:")) {
            if (dataLine !== null) isSimpleDataEvent = false;
            dataLine = line.slice(5).trimStart();
          } else if (line.trim() !== "") {
            isSimpleDataEvent = false;
          }
        }

        if (isSimpleDataEvent && dataLine && dataLine !== "[DONE]") {
          try {
            const parsed = JSON.parse(dataLine);
            if (
              parsed &&
              parsed.type === "content_block_delta" &&
              parsed.delta &&
              parsed.delta.type === "text_delta" &&
              typeof parsed.delta.text === "string"
            ) {
              const blockPath = `claude:${parsed.index ?? 0}`;
              if (activeDeltaPath !== null && blockPath !== activeDeltaPath) {
                flushPendingTail(controller);
              }
              activeDeltaPath = blockPath;
              const combined = pendingTail + parsed.delta.text;
              const safeEnd = findTrailingPartialPlaceholderIndex(combined);
              const safeText = combined.slice(0, safeEnd);
              const nextTail = combined.slice(safeEnd);
              if (safeText.length > 0) {
                const res = restorePlaceholdersWithCount(safeText, placeholderMap, false);
                debugMetrics.desanitizer_restored_hits += res.count;
                const outObj = {
                  ...parsed,
                  delta: { ...parsed.delta, text: res.text },
                };
                const prefix = eventName ? `event: ${eventName}\n` : "";
                controller.enqueue(encoder.encode(`${prefix}data: ${JSON.stringify(outObj)}\n\n`));
                pendingMeta = null;
              } else if (!pendingMeta) {
                pendingMeta = { eventName, claudeIndex: parsed.index ?? 0 };
              }
              pendingTail = nextTail;
              return;
            }

            const deltaItems = [];

            if (parsed && typeof parsed.v === "string" && (parsed.o === undefined || parsed.o === "append")) {
              deltaItems.push({
                text: parsed.v,
                p: parsed.p,
                o: parsed.o,
                isPatchArray: false,
                topOp: parsed.o,
              });
            } else if (
              parsed &&
              (parsed.o === undefined || parsed.o === "patch") &&
              Array.isArray(parsed.v) &&
              parsed.v.length > 0 &&
              parsed.v.every((item) => item && item.o === "append" && typeof item.v === "string")
            ) {
              for (const item of parsed.v) {
                deltaItems.push({
                  text: item.v,
                  p: item.p,
                  o: "append",
                  isPatchArray: true,
                  topOp: parsed.o,
                });
              }
            } else if (
              parsed &&
              (parsed.o === undefined || parsed.o === "patch") &&
              Array.isArray(parsed.v) &&
              parsed.v.length > 0
            ) {
              // Mixed patch array (e.g. [append:string, replace:string, append:object, ...]):
              // process each element in order so append:string items still coalesce with pendingTail.
              const outPatches = [];
              for (const item of parsed.v) {
                if (item && item.o === "append" && typeof item.v === "string") {
                  if (item.p !== undefined && activeDeltaPath !== null && item.p !== activeDeltaPath) {
                    flushPendingTail(controller);
                  }
                  if (item.p !== undefined) {
                    activeDeltaPath = item.p;
                  }
                  const combined = pendingTail + item.v;
                  const safeEnd = findTrailingPartialPlaceholderIndex(combined);
                  const safeText = combined.slice(0, safeEnd);
                  const nextTail = combined.slice(safeEnd);
                  if (safeText.length > 0) {
                    const res = restorePlaceholdersWithCount(safeText, placeholderMap, false);
                    debugMetrics.desanitizer_restored_hits += res.count;
                    outPatches.push({ ...item, v: res.text });
                    pendingMeta = null;
                  } else if (!pendingMeta) {
                    pendingMeta = { eventName, p: item.p, o: "append", isPatchArray: true };
                  }
                  pendingTail = nextTail;
                } else {
                  if (pendingTail) {
                    flushPendingTail(controller);
                  }
                  if (item && typeof item.v === "string") {
                    const res = restorePlaceholdersWithCount(item.v, placeholderMap, false);
                    debugMetrics.desanitizer_restored_hits += res.count;
                    outPatches.push({ ...item, v: res.text });
                  } else if (item && item.v !== undefined) {
                    const rawItem = JSON.stringify(item);
                    const res = restorePlaceholdersWithCount(rawItem, placeholderMap, true);
                    debugMetrics.desanitizer_restored_hits += res.count;
                    outPatches.push(res.count > 0 ? JSON.parse(res.text) : item);
                  } else {
                    outPatches.push(item);
                  }
                }
              }
              if (outPatches.length > 0) {
                const outObj = {
                  ...(parsed.o !== undefined ? { o: parsed.o } : {}),
                  v: outPatches,
                };
                const prefix = eventName ? `event: ${eventName}\n` : "";
                controller.enqueue(encoder.encode(`${prefix}data: ${JSON.stringify(outObj)}\n\n`));
              }
              return;
            }

            if (deltaItems.length > 0) {
              for (const item of deltaItems) {
                if (item.p !== undefined && activeDeltaPath !== null && item.p !== activeDeltaPath) {
                  flushPendingTail(controller);
                }
                if (item.p !== undefined) {
                  activeDeltaPath = item.p;
                }

                const combined = pendingTail + item.text;
                const safeEnd = findTrailingPartialPlaceholderIndex(combined);
                const safeText = combined.slice(0, safeEnd);
                const nextTail = combined.slice(safeEnd);

                if (safeText.length > 0) {
                  const res = restorePlaceholdersWithCount(safeText, placeholderMap, false);
                  debugMetrics.desanitizer_restored_hits += res.count;
                  const emitMeta = pendingMeta
                    ? {
                        eventName: pendingMeta.eventName || eventName,
                        p: pendingMeta.p !== undefined ? pendingMeta.p : item.p,
                        o: pendingMeta.o !== undefined ? pendingMeta.o : item.o,
                        isPatchArray: pendingMeta.isPatchArray || item.isPatchArray,
                      }
                    : { eventName, p: item.p, o: item.o, isPatchArray: item.isPatchArray };
                  emitSseJsonBlock(controller, emitMeta, res.text);
                  pendingMeta = null;
                } else if (!pendingMeta) {
                  pendingMeta = { eventName, p: item.p, o: item.o, isPatchArray: item.isPatchArray };
                }

                pendingTail = nextTail;
              }
              return;
            } else if (eventName === "delta" && parsed && typeof parsed === "object") {
              const shape =
                "keys=" +
                Object.keys(parsed).join(",") +
                "|o=" +
                String(parsed.o) +
                "|v=" +
                (Array.isArray(parsed.v)
                  ? "arr[" + parsed.v.map((x) => (x && typeof x === "object" ? `${x.o}:${typeof x.v}` : typeof x)).join(";") + "]"
                  : typeof parsed.v);
              if (debugMetrics.sse_unhandled_shapes.length < 15 && !debugMetrics.sse_unhandled_shapes.includes(shape)) {
                debugMetrics.sse_unhandled_shapes.push(shape);
              }
            }
          } catch (_) {
            // Fall through to raw SSE block restoration
          }
        }

        // Any non-delta/non-append event flushes buffered fragment first so ordering stays exact
        flushPendingTail(controller);
        const res = restorePlaceholdersWithCount(block, placeholderMap, escapeJson);
        debugMetrics.desanitizer_restored_hits += res.count;
        controller.enqueue(encoder.encode(res.text + "\n\n"));
      }

      const sseStream = new ReadableStream({
        async start(controller) {
          try {
            while (true) {
              const { done, value } = await reader.read();
              if (done) {
                sseBuffer += decoder.decode();
                // Normalize CRLF boundaries if any remain
                const normalized = sseBuffer.replace(/\r\n/g, "\n");
                const parts = normalized.split("\n\n");
                for (let i = 0; i < parts.length; i++) {
                  const part = parts[i];
                  if (part.trim().length > 0) {
                    processSseBlock(controller, part);
                  }
                }
                flushPendingTail(controller);
                controller.close();
                break;
              }

              sseBuffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
              let sepIdx;
              while ((sepIdx = sseBuffer.indexOf("\n\n")) !== -1) {
                const block = sseBuffer.slice(0, sepIdx);
                sseBuffer = sseBuffer.slice(sepIdx + 2);
                processSseBlock(controller, block);
              }
            }
          } catch (err) {
            controller.error(err);
          } finally {
            reader.releaseLock();
          }
        },
        cancel(reason) {
          return reader.cancel(reason);
        },
      });

      const headers = new Headers(response.headers);
      headers.delete("content-length");
      return new Response(sseStream, {
        status: response.status,
        statusText: response.statusText,
        headers,
      });
    }

    let buffer = "";

    const stream = new ReadableStream({
      async start(controller) {
        try {
          while (true) {
            const { done, value } = await reader.read();
            if (done) {
              buffer += decoder.decode();
              if (buffer.length > 0) {
                const res = restorePlaceholdersWithCount(buffer, placeholderMap, escapeJson);
                debugMetrics.desanitizer_restored_hits += res.count;
                controller.enqueue(encoder.encode(res.text));
                buffer = "";
              }
              controller.close();
              break;
            }

            buffer += decoder.decode(value, { stream: true });

            // Handle potential placeholder split across chunk boundaries (e.g. {{PER ... SON_1}})
            let safeIndex = buffer.length;
            const partialMatch = buffer.match(/(?:\{\{|\{)[A-Za-z0-9_\s]*\}?$/);
            if (partialMatch && !buffer.endsWith("}}") && partialMatch[0].length <= 60) {
              safeIndex = buffer.length - partialMatch[0].length;
            }

            if (safeIndex > 0) {
              const safePart = buffer.slice(0, safeIndex);
              buffer = buffer.slice(safeIndex);
              const res = restorePlaceholdersWithCount(safePart, placeholderMap, escapeJson);
              debugMetrics.desanitizer_restored_hits += res.count;
              controller.enqueue(encoder.encode(res.text));
            }
          }
        } catch (err) {
          controller.error(err);
        } finally {
          reader.releaseLock();
        }
      },
      cancel(reason) {
        return reader.cancel(reason);
      },
    });

    const headers = new Headers(response.headers);
    headers.delete("content-length");

    return new Response(stream, {
      status: response.status,
      statusText: response.statusText,
      headers: headers,
    });
  }

  function wrapResponseWithDesanitizer(response) {
    if (
      isRestoreEnabled() &&
      response &&
      response.body &&
      conversationState.placeholderToOriginal &&
      conversationState.placeholderToOriginal.size > 0
    ) {
      try {
        debugMetrics.desanitizer_wrapped++;
        // Snapshot the map so SPA route resets mid-stream cannot wipe active stream restoration
        return createDesanitizedResponse(
          response,
          new Map(conversationState.placeholderToOriginal)
        );
      } catch (streamErr) {
        return response;
      }
    }
    return response;
  }

  // MutationObserver for DOM Desanitization
  function isInsideEditable(node) {
    if (!node) return false;
    const el = node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement;
    if (!el) return false;

    // 1. Explicitly allow AI response elements, writing cards, and artifact containers (even if contenteditable)
    if (
      el.closest &&
      el.closest(
        '.writing-card, #writing-card-area, #response-area, [data-message-author-role="assistant"], [data-message-author-role="system"], .agent-turn, .model-response, [data-testid="writing-card"]'
      )
    ) {
      return false;
    }

    // 2. Protect user prompt composer inputs and general contenteditable / input elements
    return Boolean(
      el.closest(
        'textarea, input, [contenteditable="true"], [contenteditable=""], [contenteditable]:not([contenteditable="false"])'
      )
    );
  }

  let isRestoringDOM = false;

  const PLACEHOLDER_TEST = /(?:\{\{|\{)\s*[A-Za-z_]+_[0-9]+\s*(?:\}\}|\})/i;
  const PLACEHOLDER_GLOBAL = /(?:\{\{|\{)\s*[A-Za-z_]+_[0-9]+\s*(?:\}\}|\})/gi;

  // Returns the number of placeholders restored. `force` bypasses the auto-restore
  // switch so the popup's manual "restore now" works even when auto-restore is off.
  function scanAndRestoreDOM(node, placeholderMap, force = false) {
    if (!force && !isRestoreEnabled()) return 0;
    if (!node || !placeholderMap || placeholderMap.size === 0) return 0;
    if (isInsideEditable(node)) return 0;
    let restoredCount = 0;

    const walker = document.createTreeWalker(
      node,
      NodeFilter.SHOW_TEXT,
      {
        acceptNode(n) {
          if (isInsideEditable(n)) return NodeFilter.FILTER_REJECT;
          return NodeFilter.FILTER_ACCEPT;
        },
      },
      false
    );
    let textNode;
    while ((textNode = walker.nextNode())) {
      const val = textNode.nodeValue;
      if (val && PLACEHOLDER_TEST.test(val)) {
        const result = restorePlaceholdersWithCount(val, placeholderMap);
        if (result.count > 0 && result.text !== val) {
          restoredCount += result.count;
          textNode.nodeValue = result.text;
        }
      }
    }
    return restoredCount;
  }

  // Manual restore from the popup: scan the whole page once.
  function restoreWholePage() {
    const map = conversationState.placeholderToOriginal;
    if (!document.body || !map || map.size === 0) return 0;
    isRestoringDOM = true;
    try {
      return scanAndRestoreDOM(document.body, map, true);
    } finally {
      isRestoringDOM = false;
    }
  }

  const domObserver = new MutationObserver((mutations) => {
    if (isRestoringDOM || !isRestoreEnabled()) return;
    const map = conversationState.placeholderToOriginal;
    if (!map || map.size === 0) return;

    isRestoringDOM = true;
    try {
      for (const mut of mutations) {
        if (mut.type === "childList") {
          for (const added of mut.addedNodes) {
            if (isInsideEditable(added)) continue;
            if (added.nodeType === Node.TEXT_NODE) {
              const val = added.nodeValue;
              if (val && /(?:\{\{|\{)\s*[A-Za-z_]+_[0-9]+\s*(?:\}\}|\})/i.test(val)) {
                added.nodeValue = restorePlaceholders(val, map);
              }
            } else if (added.nodeType === Node.ELEMENT_NODE) {
              scanAndRestoreDOM(added, map);
            }
          }
        } else if (mut.type === "characterData") {
          const target = mut.target;
          if (isInsideEditable(target)) continue;
          const val = target.nodeValue;
          if (val && /(?:\{\{|\{)\s*[A-Za-z_]+_[0-9]+\s*(?:\}\}|\})/i.test(val)) {
            const restored = restorePlaceholders(val, map);
            if (restored !== val) {
              target.nodeValue = restored;
            }
          }
        }
      }
    } finally {
      isRestoringDOM = false;
    }
  });

  if (document.body) {
    domObserver.observe(document.body, { childList: true, subtree: true, characterData: true });
  } else {
    document.addEventListener("DOMContentLoaded", () => {
      domObserver.observe(document.body, { childList: true, subtree: true, characterData: true });
    });
  }

  // =========================================================================
  // 5.5 MAIN World XMLHttpRequest Interception (Tripwire Fail-Closed)
  // =========================================================================
  function isMonitoredLlmTarget(targetUrl) {
    const baseHref = (typeof window !== "undefined" && window.location && window.location.href) || "http://localhost/";
    let resolvedUrl = String(targetUrl || "");
    try {
      if (resolvedUrl) {
        resolvedUrl = new URL(resolvedUrl, baseHref).href;
      }
    } catch (_) {}

    // Match actual LLM conversation/completion endpoints (and local mock AI server)
    // rather than blindly matching the entire page origin, so non-chat FormData/Blob uploads
    // (e.g., images, files, audio, telemetry) on ChatGPT/Gemini/Claude are not falsely blocked.
    const monitoredEndpointPatterns = [
      /127\.0\.0\.1:8001/i,
      /localhost:8001/i,
      /\/api\/chat(?:\/|$|\?)/i,
      /\/backend-api\/(?:f\/)?conversation(?:\/|$|\?)/i,
      /\/chat_conversations\/[^/]+\/completion/i,
      /\/completion(?:\/|$|\?)/i,
      /StreamGenerate/i,
      /BardChatUi\/data\/assistant\.lamda\.BardFrontendService/i,
    ];
    return monitoredEndpointPatterns.some((pattern) => pattern.test(resolvedUrl));
  }

  const originalXHROpen = window.XMLHttpRequest.prototype.open;
  const originalXHRSend = window.XMLHttpRequest.prototype.send;

  window.XMLHttpRequest.prototype.open = function (method, url) {
    this._aips_method = (method || "GET").toUpperCase();
    this._aips_url = String(url || "");
    return originalXHROpen.apply(this, arguments);
  };

  window.XMLHttpRequest.prototype.send = function (body) {
    // Mode A: Passthrough when extension is disabled
    if (!isEnabled()) {
      return originalXHRSend.apply(this, arguments);
    }

    const method = this._aips_method || "GET";
    if ((method !== "POST" && method !== "PUT") || body === undefined || body === null) {
      return originalXHRSend.apply(this, arguments);
    }

    let bodyString = "";
    if (typeof body === "string") {
      bodyString = body;
    } else if (body instanceof URLSearchParams) {
      bodyString = body.toString();
    } else {
      if (isMonitoredLlmTarget(this._aips_url)) {
        recordBlock("XHR_TRIPWIRE");
        const adapter = getAdapter();
        adapter.showBlockedBanner("XHR_TRIPWIRE");
        throw new Error("AIPS_FAIL_CLOSED: UNSUPPORTED_PAYLOAD_TYPE");
      }
      return originalXHRSend.apply(this, arguments);
    }

    const candidatePrompt = (
      capturedPromptText ||
      readEditorText() ||
      latestEditorText ||
      extractPromptFromPayload(bodyString) ||
      ""
    ).trim();

    if (!candidatePrompt) {
      return originalXHRSend.apply(this, arguments);
    }

    const testVariants = getSerializationVariants(candidatePrompt, "__AIPS_PROBE__");
    let matchedInBody = false;
    for (const { orig } of testVariants) {
      if (bodyString.includes(orig)) {
        matchedInBody = true;
        break;
      }
    }

    if (matchedInBody) {
      // Tripwire fail-closed: block un-sanitized prompt transmitted over XHR
      recordBlock("XHR_TRIPWIRE");
      const adapter = getAdapter();
      adapter.showBlockedBanner("XHR_TRIPWIRE");
      throw new Error("AIPS_FAIL_CLOSED: XHR_TRIPWIRE_TRIGGERED");
    }

    return originalXHRSend.apply(this, arguments);
  };

  // =========================================================================
  // 6. MAIN World Fetch Interception (Fail-Closed Core)
  // =========================================================================
  const originalFetch = window.fetch;

  window.fetch = async function (resource, init = {}) {
    const adapter = getAdapter();

    // Mode A: Passthrough when extension is disabled
    if (!isEnabled()) {
      return originalFetch.apply(this, arguments);
    }

    // Check request method
    const method = (
      init.method ||
      (resource && resource.method) ||
      "GET"
    ).toUpperCase();

    let rawBody = init.body;
    let isRequestInstance = false;

    // Handle fetch(new Request(url, init)) where resource is a Request object
    if (resource && typeof resource === "object" && typeof resource.clone === "function") {
      isRequestInstance = true;
      if (rawBody === undefined) {
        try {
          const clonedBuf = await resource.clone().arrayBuffer();
          rawBody = clonedBuf && clonedBuf.byteLength > 0 ? new Uint8Array(clonedBuf) : null;
        } catch (e) {
          try {
            rawBody = await resource.clone().text();
          } catch (_) {
            rawBody = resource.body;
          }
        }
      }
    } else if (rawBody === undefined && resource) {
      rawBody = resource.body;
    }

    // PASS-THROUGH 1: If not a POST/PUT with a body, pass through completely unchanged
    if ((method !== "POST" && method !== "PUT") || rawBody === undefined || rawBody === null) {
      return originalFetch.apply(this, arguments);
    }

    // Sync SPA pathname before processing prompt in case navigation bypassed history.pushState
    checkUrlChangeAndResetState();

    const targetUrlForDecode =
      typeof resource === "string" ? resource : resource && resource.url ? resource.url : "";
    const isMonitoredTargetForDecode = isMonitoredLlmTarget(targetUrlForDecode);

    async function gzipDecompressBytes(bytes) {
      if (typeof DecompressionStream !== "function" || typeof Response !== "function" || typeof Blob !== "function") {
        return null;
      }
      try {
        const ds = new DecompressionStream("gzip");
        const stream = new Blob([bytes]).stream().pipeThrough(ds);
        const ab = await new Response(stream).arrayBuffer();
        return new Uint8Array(ab);
      } catch (_) {
        return null;
      }
    }

    async function gzipCompressString(str) {
      if (typeof CompressionStream !== "function" || typeof Response !== "function" || typeof Blob !== "function") {
        return null;
      }
      try {
        const cs = new CompressionStream("gzip");
        const stream = new Blob([new TextEncoder().encode(str)]).stream().pipeThrough(cs);
        const ab = await new Response(stream).arrayBuffer();
        return new Uint8Array(ab);
      } catch (_) {
        return null;
      }
    }

    function tryDecodeStructuredUtf8(bytes) {
      try {
        const decoded = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
        if (/^\s*[\{\[]/.test(decoded) || decoded.includes("f.req=")) {
          return decoded;
        }
      } catch (_) {}
      return "";
    }

    // Convert body to string representation for inspection
    let bodyString = "";
    let isURLSearchParams = false;
    let isBinaryBufferBody = false;
    let isGzipBody = false;
    let isStreamBody = false;
    let connectFrameFlag = null;
    let blobBodyType = null;
    let extractedBytes = null;

    if (typeof rawBody === "string") {
      bodyString = rawBody;
    } else if (rawBody instanceof URLSearchParams) {
      isURLSearchParams = true;
      bodyString = rawBody.toString();
    } else if (
      typeof ArrayBuffer === "function" &&
      (rawBody instanceof ArrayBuffer || ArrayBuffer.isView(rawBody))
    ) {
      extractedBytes =
        rawBody instanceof ArrayBuffer
          ? new Uint8Array(rawBody)
          : new Uint8Array(rawBody.buffer, rawBody.byteOffset, rawBody.byteLength);
      isBinaryBufferBody = true;
    } else if (
      typeof Blob === "function" &&
      rawBody instanceof Blob &&
      (isMonitoredTargetForDecode ||
        !rawBody.type ||
        /(?:json|text|x-www-form-urlencoded)/i.test(rawBody.type))
    ) {
      try {
        if (typeof rawBody.arrayBuffer === "function") {
          extractedBytes = new Uint8Array(await rawBody.arrayBuffer());
        } else if (typeof rawBody.text === "function") {
          bodyString = await rawBody.text();
        }
        blobBodyType = rawBody.type || "application/json";
      } catch (_) {
        extractedBytes = null;
        bodyString = "";
      }
    } else if (
      isMonitoredTargetForDecode &&
      typeof ReadableStream === "function" &&
      rawBody instanceof ReadableStream &&
      typeof Response === "function"
    ) {
      try {
        const ab = await new Response(rawBody).arrayBuffer();
        extractedBytes = new Uint8Array(ab);
        isStreamBody = true;
        isBinaryBufferBody = true;
      } catch (_) {
        extractedBytes = null;
      }
    }

    if (extractedBytes && extractedBytes.length > 0 && !bodyString) {
      // 1. Check GZIP magic header (0x1f 0x8b)
      if (extractedBytes.length >= 2 && extractedBytes[0] === 0x1f && extractedBytes[1] === 0x8b) {
        const unzipped = await gzipDecompressBytes(extractedBytes);
        if (unzipped) {
          const decoded = tryDecodeStructuredUtf8(unzipped);
          if (decoded) {
            bodyString = decoded;
            isGzipBody = true;
          }
        }
      }

      // 2. Check plain UTF-8 JSON / form payload
      if (!bodyString) {
        const decoded = tryDecodeStructuredUtf8(extractedBytes);
        if (decoded) {
          bodyString = decoded;
        }
      }

      // 3. Check 5-byte Connect-RPC / gRPC-Web framed JSON envelope
      if (!bodyString && extractedBytes.length >= 6 && (extractedBytes[0] === 0 || extractedBytes[0] === 1)) {
        const frameLen =
          ((extractedBytes[1] << 24) >>> 0) |
          (extractedBytes[2] << 16) |
          (extractedBytes[3] << 8) |
          extractedBytes[4];
        if (5 + frameLen === extractedBytes.length) {
          let payloadBytes = extractedBytes.subarray(5);
          if (extractedBytes[0] === 1 && payloadBytes.length >= 2 && payloadBytes[0] === 0x1f && payloadBytes[1] === 0x8b) {
            payloadBytes = (await gzipDecompressBytes(payloadBytes)) || payloadBytes;
          }
          const decoded = tryDecodeStructuredUtf8(payloadBytes);
          if (decoded) {
            bodyString = decoded;
            connectFrameFlag = extractedBytes[0];
          }
        }
      }
    }

    if (!bodyString && typeof rawBody !== "string" && !(rawBody instanceof URLSearchParams)) {
      if (isMonitoredTargetForDecode) {
        let headerContentType = "";
        let headerContentEncoding = "";
        try {
          const hdrs = new Headers(
            init.headers || (resource && resource.headers ? resource.headers : undefined)
          );
          headerContentType = hdrs.get("content-type") || "";
          headerContentEncoding = hdrs.get("content-encoding") || "";
        } catch (_) {}
        debugMetrics.last_unsupported_payload = {
          bodyCtor: rawBody && rawBody.constructor ? rawBody.constructor.name : typeof rawBody,
          blobType: rawBody && typeof rawBody.type === "string" ? rawBody.type : "",
          byteLen: extractedBytes ? extractedBytes.length : -1,
          firstBytes: extractedBytes ? Array.from(extractedBytes.slice(0, 4)) : [],
          contentType: headerContentType,
          contentEncoding: headerContentEncoding,
          isRequestInstance,
        };
        recordBlock("XHR_TRIPWIRE");
        adapter.showBlockedBanner("XHR_TRIPWIRE");
        throw new Error("AIPS_FAIL_CLOSED: UNSUPPORTED_PAYLOAD_TYPE");
      }
      // For binary or unhandled body types on non-monitored targets, pass through without altering
      return originalFetch.apply(this, arguments);
    }

    // Structural payload extraction (Anti-Fail-Open)
    const structuralPrompt = extractPromptFromPayload(bodyString);

    // Obtain candidate prompt text from editor, rolling snapshot, or structural payload
    let candidatePrompt = (
      capturedPromptText ||
      readEditorText() ||
      latestEditorText ||
      ""
    ).trim();

    if (!candidatePrompt && structuralPrompt) {
      candidatePrompt = structuralPrompt.trim();
    }

    // Verify whether request body contains candidate prompt in ANY serialization form
    let matchedInBody = false;
    if (candidatePrompt) {
      const testVariants = getSerializationVariants(candidatePrompt, "__AIPS_PROBE__");
      for (const { orig } of testVariants) {
        if (bodyString.includes(orig)) {
          matchedInBody = true;
          break;
        }
      }
    }

    // If editor candidate did not match body but structural prompt exists, align with structural prompt
    if (!matchedInBody && structuralPrompt) {
      candidatePrompt = structuralPrompt.trim();
      matchedInBody = true;
    }

    // PASS-THROUGH: If not matched and no structural prompt, check Outbound Content Tripwire before passthrough
    if (!matchedInBody) {
      const targetUrl = typeof resource === "string" ? resource : (resource && resource.url ? resource.url : "");
      let isAiConversationTarget = /(?:backend-api\/(?:f\/)?conversation(?:$|\?)|chat_conversations\/[^/]+\/completion|\/completion(?:$|\?))/i.test(targetUrl);

      if (!isAiConversationTarget) {
        try {
          const parsedTest = JSON.parse(bodyString);
          if (
            parsedTest &&
            (parsedTest.action === "next" ||
              (Array.isArray(parsedTest.messages) &&
                parsedTest.messages.some((m) => m && (m.role === "user" || (m.author && m.author.role === "user")))))
          ) {
            isAiConversationTarget = true;
          }
        } catch (_) {}
      }

      if (isAiConversationTarget) {
        recordBlock("PROMPT_NOT_FOUND_IN_BODY");
        adapter.showBlockedBanner("PROMPT_NOT_FOUND_IN_BODY");
        throw new Error("AIPS_FAIL_CLOSED: PROMPT_EXTRACTION_FAILED");
      }

      // Outbound Content Tripwire:
      // If request carries known high-risk secrets, block fail-closed!
      const highRiskSecretPattern = /(?:sk-ant-api03-[A-Za-z0-9_-]{20,}|sk_live_[0-9a-zA-Z]{24}|xox[baprs]-[0-9]{10,}|AKIA[0-9A-Z]{16})/;
      if (highRiskSecretPattern.test(bodyString)) {
        recordBlock("SECRET_BLOCKED");
        adapter.showBlockedBanner("SECRET_BLOCKED");
        throw new Error("AIPS_FAIL_CLOSED: SECRET_BLOCKED");
      }

      // If body carries text from user's rolling buffer into conversation/chat endpoint, fail-closed!
      if (latestEditorText && latestEditorText.length >= 8) {
        const editorVariants = getSerializationVariants(latestEditorText, "__PROBE__");
        let editorMatched = false;
        for (const { orig } of editorVariants) {
          if (bodyString.includes(orig)) {
            editorMatched = true;
            break;
          }
        }
        if (editorMatched) {
          recordBlock("RESIDUE_AFTER_REWRITE");
          adapter.showBlockedBanner("RESIDUE_AFTER_REWRITE");
          throw new Error("AIPS_FAIL_CLOSED: RESIDUE_AFTER_REWRITE");
        }
      }

      if (isStreamBody && extractedBytes) {
        const passInit = { ...init, body: extractedBytes };
        delete passInit.duplex;
        return originalFetch.call(this, resource, passInit);
      }
      return originalFetch.apply(this, arguments);
    }

    // =======================================================================
    // PROMPT DETECTED -> FAIL-CLOSED SANITIZATION PIPELINE
    // =======================================================================
    if (isNewChatPath(window.location.pathname)) {
      pendingNewChatAdoption = true;
    }

    let sanitizeData;
    try {
      sanitizeData = await requestSanitize(candidatePrompt);
    } catch (err) {
      // Backend unreachable or timeout -> FAIL CLOSED: BLOCK REQUEST
      recordBlock("BACKEND_DOWN");
      adapter.showBlockedBanner("BACKEND_DOWN");
      throw new Error("AIPS_FAIL_CLOSED: BACKEND_DOWN");
    }

    if (!sanitizeData || typeof sanitizeData !== "object" || sanitizeData.masked_text === undefined) {
      recordBlock("INVALID_BACKEND_RESPONSE");
      adapter.showBlockedBanner("INVALID_BACKEND_RESPONSE");
      throw new Error("AIPS_FAIL_CLOSED: INVALID_BACKEND_RESPONSE");
    }

    if (sanitizeData.blocked || sanitizeData.block_reason === "SECRET_BLOCKED") {
      recordBlock("SECRET_BLOCKED");
      adapter.showBlockedBanner("SECRET_BLOCKED");
      throw new Error("AIPS_FAIL_CLOSED: SECRET_BLOCKED");
    }

    const {
      original_text,
      masked_text,
      extracted_entities = [],
      mapping = {},
      warnings = [],
    } = sanitizeData;

    // Forward backend warnings to UI Contract event without touching adapter.js
    if (Array.isArray(warnings) && warnings.length > 0) {
      window.dispatchEvent(
        new CustomEvent("aips:warnings", {
          detail: {
            warnings: warnings.slice(),
            timestamp: Date.now(),
          },
        })
      );
      if (window.__AIPS_TEST__) {
        window.__AIPS_TEST__.events.push({
          type: "warnings",
          warnings: warnings.slice(),
          timestamp: Date.now(),
        });
      }
    }

    // PASS-THROUGH 4: Backend found no entities AND no warnings -> pass through request completely unchanged!
    const hasWarnings = Array.isArray(warnings) && warnings.length > 0;
    const hasEntities =
      (Array.isArray(extracted_entities) && extracted_entities.length > 0) ||
      (mapping && Object.keys(mapping).length > 0);

    if (!hasEntities && !hasWarnings) {
      recordSent(false); // Sent without modification
      capturedPromptText = "";
      latestEditorText = "";
      let resp;
      if (isStreamBody && extractedBytes) {
        const passInit = { ...init, body: extractedBytes };
        delete passInit.duplex;
        resp = await originalFetch.call(this, resource, passInit);
      } else if (isRequestInstance && typeof Request === "function") {
        try {
          resp = await originalFetch.call(this, new Request(resource, init));
        } catch {
          resp = await originalFetch.apply(this, arguments);
        }
      } else {
        resp = await originalFetch.apply(this, arguments);
      }
      return wrapResponseWithDesanitizer(resp);
    }

    // 1. Stage multi-turn conversation mapping & renumbering (commit only after user confirms & rewrite passes)
    let conversationMaskedText = masked_text || candidatePrompt;
    let updatedEntities = [];
    let commitConversationMapping = () => {};
    if (hasEntities) {
      const convResult = conversationState.prepareBackendMapping(
        mapping,
        masked_text,
        extracted_entities
      );
      conversationMaskedText = convResult.conversationMaskedText;
      updatedEntities = convResult.updatedEntities;
      commitConversationMapping = convResult.commit;
    }

    // 2. Span deduplication before UI preview
    const dedupedEntities = adapter.filterOverlappingEntities(updatedEntities);

    // 3. UI Preview & Warn Confirmation Hook (Forces user decision if warnings or entities exist)
    const decision = await adapter.showPreview({
      entities: dedupedEntities,
      mode: "standard",
      warnings: hasWarnings ? warnings.slice() : [],
    });

    if (decision === "cancel") {
      // User cancelled -> BLOCK REQUEST WITHOUT SENDING (Fail-closed, no state committed)
      recordBlock("USER_CANCELLED");
      adapter.showBlockedBanner("USER_CANCELLED");
      throw new DOMException("Permintaan pengiriman dibatalkan oleh pengguna.", "AbortError");
    }

    // 4. Request Body Rewriting
    let rewrittenBody = bodyString;
    const replacementVariants = getSerializationVariants(
      candidatePrompt,
      conversationMaskedText
    );

    let replacementCount = 0;
    for (const { orig, rep } of replacementVariants) {
      if (rewrittenBody.includes(orig)) {
        rewrittenBody = rewrittenBody.split(orig).join(rep);
        replacementCount++;
      }
    }

    if (candidatePrompt !== conversationMaskedText && replacementCount === 0) {
      recordBlock("PROMPT_NOT_FOUND_IN_BODY");
      adapter.showBlockedBanner("PROMPT_NOT_FOUND_IN_BODY");
      throw new Error("AIPS_FAIL_CLOSED: PROMPT_NOT_FOUND_IN_BODY");
    }

    // 5. Fail-Closed Verification (CRITICAL)
    // Verify no original entity values remain in any serialization format
    // Strip valid placeholder syntax from inspection copy so placeholder tokens like {{NIK_1}}
    // do not trigger false residue detection when entity value happens to be "NIK"
    const bodyForResidueCheck = rewrittenBody
      .replace(/\{\{[A-Za-z_]+_\d+\}\}/g, "")
      .replace(/%7B%7B[A-Za-z_]+_\d+%7D%7D/gi, "");

    let entityResidueDetected = false;
    for (const ent of updatedEntities) {
      const entVal = ent.entity_value || ent.value;
      if (!entVal) continue;

      const tokens = getEntityResidueTokens(entVal);
      for (const token of tokens) {
        if (bodyForResidueCheck.includes(token)) {
          entityResidueDetected = true;
          break;
        }
      }
      if (entityResidueDetected) break;
    }

    if (entityResidueDetected) {
      recordBlock("RESIDUE_AFTER_REWRITE");
      adapter.showBlockedBanner("RESIDUE_AFTER_REWRITE");
      throw new Error("AIPS_FAIL_CLOSED: RESIDUE_AFTER_REWRITE");
    }

    // Commit conversation mapping only after preview approval, rewrite, and residue verification succeed
    commitConversationMapping();
    debugMetrics.url_transitions.push(
      `COMMIT:${conversationState.placeholderToOriginal.size}@${classifyPathForMetrics(window.location.pathname)}`
    );
    if (debugMetrics.url_transitions.length > 20) debugMetrics.url_transitions.shift();

    // Clear captured & rolling editor snapshots after successful rewrite
    capturedPromptText = "";
    latestEditorText = "";

    // Prepare rewritten arguments for originalFetch
    const newInit = { ...init };
    if (isStreamBody) {
      delete newInit.duplex;
    }
    if (isURLSearchParams) {
      newInit.body = new URLSearchParams(rewrittenBody);
    } else if (connectFrameFlag !== null) {
      let payloadBytes = new TextEncoder().encode(rewrittenBody);
      if (connectFrameFlag === 1) {
        const zipped = await gzipCompressString(rewrittenBody);
        if (zipped) payloadBytes = zipped;
      }
      const framed = new Uint8Array(5 + payloadBytes.length);
      framed[0] = connectFrameFlag;
      framed[1] = (payloadBytes.length >>> 24) & 0xff;
      framed[2] = (payloadBytes.length >>> 16) & 0xff;
      framed[3] = (payloadBytes.length >>> 8) & 0xff;
      framed[4] = payloadBytes.length & 0xff;
      framed.set(payloadBytes, 5);
      newInit.body = blobBodyType !== null && typeof Blob === "function"
        ? new Blob([framed], { type: blobBodyType })
        : framed;
    } else if (isGzipBody) {
      const zipped = await gzipCompressString(rewrittenBody);
      if (!zipped) {
        recordBlock("XHR_TRIPWIRE");
        adapter.showBlockedBanner("XHR_TRIPWIRE");
        throw new Error("AIPS_FAIL_CLOSED: UNSUPPORTED_PAYLOAD_TYPE");
      }
      newInit.body = blobBodyType !== null && typeof Blob === "function"
        ? new Blob([zipped], { type: blobBodyType })
        : zipped;
    } else if (isBinaryBufferBody) {
      newInit.body = new TextEncoder().encode(rewrittenBody);
    } else if (blobBodyType !== null && typeof Blob === "function") {
      newInit.body = new Blob([rewrittenBody], { type: blobBodyType });
    } else {
      newInit.body = rewrittenBody;
    }

    // Record success
    recordSent(true);

    // Execute original fetch with sanitized payload (supporting Request object)
    let response;
    if (isRequestInstance && typeof Request === "function") {
      try {
        const rewrittenRequest = new Request(resource, newInit);
        response = await originalFetch.call(this, rewrittenRequest);
      } catch (reqErr) {
        response = await originalFetch.call(this, resource, newInit);
      }
    } else {
      response = await originalFetch.call(this, resource, newInit);
    }

    // 6. Wrap response body stream for automatic desanitization
    return wrapResponseWithDesanitizer(response);
  };
})();
