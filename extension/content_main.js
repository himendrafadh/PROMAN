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
  let isAipsRestore = true;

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
  let isolatedMainPort = null;
  const pendingPortRequests = new Map();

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
        isAipsRestore = restore !== false;
      } else if (type === "SANITIZE_RESPONSE" && requestId) {
        const handler = pendingPortRequests.get(requestId);
        if (handler) {
          pendingPortRequests.delete(requestId);
          handler(response);
        }
      }
    };
  }

  // Popup requests. Replies carry counts only; entity values never leave this world.
  function answerPopupRequest(type, requestId) {
    if (!requestId) return;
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
    }
    window.postMessage({ source: "AIPS_MAIN", type: "POPUP_RESPONSE", requestId, payload }, "*");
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

  // Listen for config and debug mode toggles from isolated script (fallback)
  window.addEventListener("message", (event) => {
    if (event.source !== window || !event.data) return;
    if (event.data.source === "AIPS_ISOLATED") {
      const t = event.data.type;
      if (t === "PAGE_STATE_REQUEST" || t === "RESTORE_NOW_REQUEST" || t === "CLEAR_MAP_REQUEST") {
        answerPopupRequest(t, event.data.requestId);
        return;
      }
      if (event.data.type === "SET_CONFIG") {
        isDebugActive = !!event.data.debug;
        isAipsEnabled = event.data.enabled !== false;
        isAipsRestore = event.data.restore !== false;
      } else if (event.data.type === "SET_DEBUG_MODE") {
        isDebugActive = !!event.data.debug;
      } else if (event.data.type === "SET_ENABLED_MODE") {
        isAipsEnabled = event.data.enabled !== false;
      } else if (event.data.type === "SET_RESTORE_MODE") {
        isAipsRestore = event.data.restore !== false;
      }
    }
  });

  // Expose metrics container for tests
  window.__AIPS_METRICS__ = debugMetrics;

  // =========================================================================
  // 1. In-Memory Conversation Mapping State (Per-Tab, Never to Disk)
  // =========================================================================
  const conversationState = {
    // Key: `${entity_type}:${entity_value.toLowerCase()}` -> assignedPlaceholder
    entityToPlaceholder: new Map(),
    // Counter per entity type: { PERSON: 1, EMAIL: 1, ... }
    typeCounters: {
      PERSON: 1,
      EMAIL: 1,
      NIK: 1,
      PHONE: 1,
      NPWP: 1,
      ADDRESS: 1,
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
      };
      this.placeholderToOriginal.clear();
    },

    /**
     * Re-numbers backend placeholders into conversation-level scope.
     * Reuses existing placeholders for identical entities, assigns new sequential IDs for new ones.
     */
    applyBackendMapping(backendMapping, maskedText, extractedEntities) {
      if (!backendMapping || typeof backendMapping !== "object") {
        return { conversationMaskedText: maskedText, updatedEntities: extractedEntities };
      }

      // Map: backendPlaceholder (e.g. "{{PERSON_1}}") -> conversationPlaceholder (e.g. "{{PERSON_2}}")
      const backendToConv = new Map();

      for (const [backendPh, origValue] of Object.entries(backendMapping)) {
        if (!origValue) continue;

        // Parse entity type from placeholder (e.g., "{{PERSON_1}}" -> "PERSON")
        const typeMatch = backendPh.match(/^\{\{\s*([A-Za-z_]+)_[0-9]+\s*\}\}$/);
        const entityType = typeMatch ? typeMatch[1].toUpperCase() : "ENTITY";

        const entityKey = `${entityType}:${origValue.toLowerCase()}`;
        let convPh;

        if (this.entityToPlaceholder.has(entityKey)) {
          convPh = this.entityToPlaceholder.get(entityKey);
        } else {
          const counter = this.typeCounters[entityType] || 1;
          convPh = `{{${entityType}_${counter}}}`;
          this.typeCounters[entityType] = counter + 1;
          this.entityToPlaceholder.set(entityKey, convPh);
        }

        backendToConv.set(backendPh, convPh);
        this.placeholderToOriginal.set(convPh, origValue);
      }

      // Rewrite masked_text with conversation placeholders
      let conversationMaskedText = maskedText;
      // Sort keys by length descending to prevent partial replacement collisions
      const sortedBackendPhs = Array.from(backendToConv.keys()).sort(
        (a, b) => b.length - a.length
      );
      for (const bPh of sortedBackendPhs) {
        const cPh = backendToConv.get(bPh);
        conversationMaskedText = conversationMaskedText.split(bPh).join(cPh);
      }

      // Update extracted entities with conversation placeholders
      const updatedEntities = (extractedEntities || []).map((ent) => {
        const val = ent.entity_value || ent.value;
        const type = (ent.entity_type || ent.type || "").toUpperCase();
        const key = `${type}:${(val || "").toLowerCase()}`;
        const convPh = this.entityToPlaceholder.get(key) || ent.placeholder || "";
        return {
          ...ent,
          assigned_placeholder: convPh,
          placeholder: convPh,
        };
      });

      return { conversationMaskedText, updatedEntities };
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

  // A brand-new chat lives at a root-like path until the first reply is created,
  // then the site rewrites the URL to /c/<id>, /chat/<id>, /app/<id>, ...
  function isNewChatPath(pathname) {
    return /^\/(?:new|app|chat)?\/?$/.test(pathname || "/");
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
    const adoptedNewChat =
      isNewChatPath(previousPath) &&
      !isNewChatPath(activePathname) &&
      conversationState.placeholderToOriginal.size > 0;
    if (adoptedNewChat) return;

    conversationState.reset();
    capturedPromptText = "";
    latestEditorText = "";
  }

  const originalPushState = window.history.pushState;
  if (typeof originalPushState === "function") {
    window.history.pushState = function () {
      const result = originalPushState.apply(this, arguments);
      checkUrlChangeAndResetState();
      return result;
    };
  }

  const originalReplaceState = window.history.replaceState;
  if (typeof originalReplaceState === "function") {
    window.history.replaceState = function () {
      const result = originalReplaceState.apply(this, arguments);
      checkUrlChangeAndResetState();
      return result;
    };
  }

  window.addEventListener("popstate", checkUrlChangeAndResetState);

  function requestSanitize(text) {
    return new Promise((resolve, reject) => {
      const requestId = "aips_" + Math.random().toString(36).slice(2, 11);
      const timeoutTimer = setTimeout(() => {
        pendingPortRequests.delete(requestId);
        window.removeEventListener("message", onMessage);
        reject(new Error("AIPS: Sanitization request timed out"));
      }, 5000);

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

      window.addEventListener("message", onMessage);
      pendingPortRequests.set(requestId, handleResponse);

      const requestPayload = {
        type: "SANITIZE_REQUEST",
        requestId,
        text,
        conversation_id: getConversationId(),
      };

      if (isolatedMainPort) {
        isolatedMainPort.postMessage(requestPayload);
      }

      // In test automation environments, emit to window so test runners can mock responses
      if (window.__AIPS_TEST__ || window.__MOCK_BACKEND__) {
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

        // 2. Completion API payload format with explicit model/chat parameters
        if (parsed.model || parsed.stream !== undefined || parsed.action === "next") {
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

    // 3. Gemini format (URL-encoded f.req parameter)
    if (bodyString.includes("f.req=")) {
      try {
        const match = bodyString.match(/(?:^|&)f\.req=([^&]+)/);
        if (match) {
          const outerRaw = decodeURIComponent(match[1]);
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
  function restorePlaceholders(text, placeholderMap, escapeJson = false) {
    if (!text || !placeholderMap) return text;
    const isMap = placeholderMap instanceof Map;
    const size = isMap ? placeholderMap.size : Object.keys(placeholderMap).length;
    if (size === 0) return text;

    // Match {{TYPE_INDEX}} with optional whitespace, case variations, or missing one brace
    return text.replace(/(?:\{\{|\{)\s*([A-Za-z_]+_[0-9]+)\s*(?:\}\}|\})/gi, (match, inner) => {
      const normalizedKey = "{{" + inner.replace(/\s+/g, "").toUpperCase() + "}}";
      let value;
      if (isMap) {
        if (placeholderMap.has(normalizedKey)) value = placeholderMap.get(normalizedKey);
      } else if (Object.prototype.hasOwnProperty.call(placeholderMap, normalizedKey)) {
        value = placeholderMap[normalizedKey];
      }
      if (typeof value !== "string") return match;
      return escapeJson ? JSON.stringify(value).slice(1, -1) : value;
    });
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
   * Desanitizes response body streams (including SSE / Server-Sent Events from ChatGPT).
   * Reads stream using getReader() and TextDecoder, buffers chunks to handle split placeholders,
   * restores original entity values via mapping dictionary, and enqueues TextEncoder-encoded chunks.
   */
  function createDesanitizedResponse(response, placeholderMap) {
    if (!response || !response.body || typeof response.body.getReader !== "function") {
      return response;
    }

    if (!isTextualResponse(response)) {
      return response;
    }
    const escapeJson = isJsonLikeResponse(response);

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    const encoder = new TextEncoder();
    let buffer = "";

    const stream = new ReadableStream({
      async start(controller) {
        try {
          while (true) {
            const { done, value } = await reader.read();
            if (done) {
              buffer += decoder.decode();
              if (buffer.length > 0) {
                const restored = restorePlaceholders(buffer, placeholderMap, escapeJson);
                controller.enqueue(encoder.encode(restored));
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
              const restored = restorePlaceholders(safePart, placeholderMap, escapeJson);
              controller.enqueue(encoder.encode(restored));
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
        return createDesanitizedResponse(
          response,
          conversationState.placeholderToOriginal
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
        const restored = restorePlaceholders(val, placeholderMap);
        if (restored !== val) {
          restoredCount += (val.match(PLACEHOLDER_GLOBAL) || []).length;
          textNode.nodeValue = restored;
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
    const currentOrigin = (typeof window !== "undefined" && window.location && window.location.origin) || "";
    const currentHref = (typeof window !== "undefined" && window.location && window.location.href) || "";
    const fullTarget = String(targetUrl || currentHref);
    const monitoredPatterns = [
      /chatgpt\.com/i,
      /claude\.ai/i,
      /gemini\.google\.com/i,
      /127\.0\.0\.1:8001/i,
      /localhost:8001/i,
      /\/api\/chat/i,
      /\/backend-api\/conversation/i,
      /\/completion/i,
    ];
    return monitoredPatterns.some((pattern) => pattern.test(fullTarget) || pattern.test(currentOrigin));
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
          rawBody = await resource.clone().text();
        } catch (e) {
          rawBody = resource.body;
        }
      }
    } else if (rawBody === undefined && resource) {
      rawBody = resource.body;
    }

    // PASS-THROUGH 1: If not a POST/PUT with a body, pass through completely unchanged
    if ((method !== "POST" && method !== "PUT") || rawBody === undefined || rawBody === null) {
      return originalFetch.apply(this, arguments);
    }

    // Convert body to string representation for inspection
    let bodyString = "";
    let isURLSearchParams = false;

    if (typeof rawBody === "string") {
      bodyString = rawBody;
    } else if (rawBody instanceof URLSearchParams) {
      isURLSearchParams = true;
      bodyString = rawBody.toString();
    } else {
      const targetUrl = typeof resource === "string" ? resource : (resource && resource.url ? resource.url : "");
      if (isMonitoredLlmTarget(targetUrl)) {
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
      let isAiConversationTarget = /(?:backend-api\/conversation|chat_conversations|\/completion)/i.test(targetUrl);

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

      return originalFetch.apply(this, arguments);
    }

    // =======================================================================
    // PROMPT DETECTED -> FAIL-CLOSED SANITIZATION PIPELINE
    // =======================================================================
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
      let resp;
      if (isRequestInstance && typeof Request === "function") {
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

    // 1. Multi-turn conversation mapping & renumbering
    let conversationMaskedText = masked_text || candidatePrompt;
    let updatedEntities = [];
    if (hasEntities) {
      const convResult = conversationState.applyBackendMapping(
        mapping,
        masked_text,
        extracted_entities
      );
      conversationMaskedText = convResult.conversationMaskedText;
      updatedEntities = convResult.updatedEntities;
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
      // User cancelled -> BLOCK REQUEST WITHOUT SENDING (Fail-closed)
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

    // Clear captured prompt after successful rewrite
    capturedPromptText = "";

    // Prepare rewritten arguments for originalFetch
    const newInit = { ...init };
    if (isURLSearchParams) {
      newInit.body = new URLSearchParams(rewrittenBody);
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
