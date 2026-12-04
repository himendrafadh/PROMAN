/**
 * AI-PromptSecurity Isolated Content Script (extension/content_isolated.js)
 * 
 * Runs in world: ISOLATED at document_start.
 * Bridges communication between MAIN world (via secure MessagePort),
 * Service Worker (chrome.runtime.sendMessage), and storage config (chrome.storage).
 */
(() => {
  "use strict";

  const HANDSHAKE_EVENT = "__AIPS_PORT_TRANSFER__";
  let isolatedPort = null;
  let portAcknowledged = false;
  const seenSanitizeRequestIds = new Set();

  function markRequestSeen(requestId) {
    if (!requestId) return false;
    if (seenSanitizeRequestIds.has(requestId)) return true;
    seenSanitizeRequestIds.add(requestId);
    if (seenSanitizeRequestIds.size > 200) {
      const oldest = seenSanitizeRequestIds.values().next().value;
      seenSanitizeRequestIds.delete(oldest);
    }
    return false;
  }

  function dispatchSanitize(text, conversation_id, onResult) {
    try {
      chrome.runtime.sendMessage(
        { type: "SANITIZE_PROMPT", text, conversation_id },
        (response) => {
          const lastError = chrome.runtime.lastError;
          const payload = lastError
            ? { success: false, error: "RUNTIME_ERROR", message: lastError.message }
            : response;
          onResult(payload);
        }
      );
    } catch (err) {
      onResult({
        success: false,
        error: "DISPATCH_ERROR",
        message: err.message,
      });
    }
  }

  // Popup <-> page bridge. The popup only ever receives counts, never values.
  const POPUP_TO_MAIN = {
    AIPS_POPUP_STATE: "PAGE_STATE_REQUEST",
    AIPS_POPUP_RESTORE: "RESTORE_NOW_REQUEST",
    AIPS_POPUP_CLEAR: "CLEAR_MAP_REQUEST",
  };
  const pendingPopup = new Map();

  try {
    chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
      if (!message || sender.id !== chrome.runtime.id) return false;
      const mainType = POPUP_TO_MAIN[message.type];
      if (!mainType) return false;

      const requestId = "popup_" + Math.random().toString(36).slice(2, 11);
      const timer = setTimeout(() => {
        if (pendingPopup.delete(requestId)) sendResponse({ ok: false });
      }, 2000);
      pendingPopup.set(requestId, (payload) => {
        clearTimeout(timer);
        sendResponse(payload);
      });
      if (isolatedPort && portAcknowledged) {
        isolatedPort.postMessage({ type: mainType, requestId });
      } else {
        window.postMessage({ source: "AIPS_ISOLATED", type: mainType, requestId }, "*");
      }
      return true; // async response
    });
  } catch (_) {}

  function handlePortMessage(event) {
    if (!event.data) return;
    const { type, requestId, text, conversation_id } = event.data;
    if (type === "PORT_ACK") {
      portAcknowledged = true;
      syncStorageConfig();
      return;
    }
    if (type === "POPUP_RESPONSE" && requestId) {
      const done = pendingPopup.get(requestId);
      if (done) {
        pendingPopup.delete(requestId);
        done({ ok: true, ...(event.data.payload || {}) });
      }
      return;
    }
    if (type === "QUERY_CONFIG" || type === "QUERY_DEBUG_MODE") {
      syncStorageConfig();
      return;
    }
    if (type === "SANITIZE_REQUEST") {
      if (markRequestSeen(requestId)) return;
      dispatchSanitize(text, conversation_id, (payload) => {
        if (isolatedPort) {
          isolatedPort.postMessage({
            type: "SANITIZE_RESPONSE",
            requestId,
            response: payload,
          });
        }
      });
    }
  }

  function sendPortToMain() {
    if (portAcknowledged) return;
    try {
      const ch = new MessageChannel();
      isolatedPort = ch.port1;
      isolatedPort.onmessage = handlePortMessage;
      // Transfer port2 via window.postMessage (Chromium strips MessagePort from CustomEvent.detail across worlds)
      window.postMessage(
        { source: "AIPS_ISOLATED", type: "AIPS_PORT_TRANSFER" },
        "*",
        [ch.port2]
      );
    } catch (_) {}
  }

  sendPortToMain();
  window.addEventListener("__AIPS_REQUEST_PORT__", () => {
    sendPortToMain();
  });

  // Sync config from chrome.storage to MAIN world
  function syncStorageConfig() {
    try {
      if (chrome.storage && chrome.storage.local) {
        chrome.storage.local.get(
          {
            aips_debug: false,
            aips_enabled: true,
            aips_restore: false,
          },
          (res) => {
            const isDebug = !!res.aips_debug;
            const isEnabled = res.aips_enabled !== false;
            const isRestore = res.aips_restore === true;

            if (isolatedPort) {
              isolatedPort.postMessage({
                type: "SET_CONFIG",
                debug: isDebug,
                enabled: isEnabled,
                restore: isRestore,
              });
            }

            // Only emit window.postMessage fallback before MessagePort handshake completes
            if (!portAcknowledged) {
              window.postMessage(
                {
                  source: "AIPS_ISOLATED",
                  type: "SET_CONFIG",
                  debug: isDebug,
                  enabled: isEnabled,
                  restore: isRestore,
                },
                "*"
              );

              window.postMessage(
                {
                  source: "AIPS_ISOLATED",
                  type: "SET_DEBUG_MODE",
                  debug: isDebug,
                },
                "*"
              );
            }
          }
        );
      }
    } catch (_) {}
  }

  syncStorageConfig();

  if (chrome.storage && chrome.storage.onChanged) {
    chrome.storage.onChanged.addListener((changes, area) => {
      if (area === "local") {
        if (
          changes.aips_debug !== undefined ||
          changes.aips_enabled !== undefined ||
          changes.aips_restore !== undefined
        ) {
          syncStorageConfig();
        }
      }
    });
  }

  // Legacy window.message handler for test runner backwards compatibility
  window.addEventListener("message", (event) => {
    if (event.source !== window || !event.data) return;

    const { source, type, requestId, text } = event.data;
    if (source !== "AIPS_MAIN") return;

    if (type === "POPUP_RESPONSE" && requestId) {
      const done = pendingPopup.get(requestId);
      if (done) {
        pendingPopup.delete(requestId);
        done({ ok: true, ...(event.data.payload || {}) });
      }
      return;
    }

    if (type === "QUERY_CONFIG" || type === "QUERY_DEBUG_MODE") {
      syncStorageConfig();
      return;
    }

    if (type !== "SANITIZE_REQUEST") return;
    // Once MessagePort is active, ignore window.postMessage SANITIZE_REQUEST to prevent
    // duplicate /sanitize backend calls and avoid interfering with localhost mock backends.
    if (portAcknowledged || markRequestSeen(requestId)) return;

    dispatchSanitize(text, event.data.conversation_id, (payload) => {
      window.postMessage(
        {
          source: "AIPS_ISOLATED",
          type: "SANITIZE_RESPONSE",
          requestId,
          response: payload,
        },
        "*"
      );
    });
  });
})();
