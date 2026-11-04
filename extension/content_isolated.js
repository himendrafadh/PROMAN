/**
 * AI-PromptSecurity Isolated Content Script (extension/content_isolated.js)
 * 
 * Runs in world: ISOLATED at document_start.
 * Bridges communication between MAIN world (window.postMessage),
 * Service Worker (chrome.runtime.sendMessage), and storage config (chrome.storage).
 */
(() => {
  "use strict";

  // Sync config from chrome.storage to MAIN world
  function syncStorageConfig() {
    try {
      if (chrome.storage && chrome.storage.local) {
        chrome.storage.local.get(
          {
            aips_debug: false,
            aips_enabled: true,
            aips_restore: true,
          },
          (res) => {
            const isDebug = !!res.aips_debug;
            const isEnabled = res.aips_enabled !== false;
            const isRestore = res.aips_restore !== false;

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

            // Legacy backward-compatibility messages
            window.postMessage(
              {
                source: "AIPS_ISOLATED",
                type: "SET_DEBUG_MODE",
                debug: isDebug,
              },
              "*"
            );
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

  window.addEventListener("message", (event) => {
    // Only accept messages from the current window
    if (event.source !== window || !event.data) return;

    const { source, type, requestId, text } = event.data;
    if (source !== "AIPS_MAIN") return;

    if (type === "QUERY_CONFIG" || type === "QUERY_DEBUG_MODE") {
      syncStorageConfig();
      return;
    }

    if (type !== "SANITIZE_REQUEST") return;

    try {
      chrome.runtime.sendMessage(
        { type: "SANITIZE_PROMPT", text, conversation_id: event.data.conversation_id },
        (response) => {
          const lastError = chrome.runtime.lastError;
          const payload = lastError
            ? { success: false, error: "RUNTIME_ERROR", message: lastError.message }
            : response;

          window.postMessage(
            {
              source: "AIPS_ISOLATED",
              type: "SANITIZE_RESPONSE",
              requestId,
              response: payload,
            },
            "*"
          );
        }
      );
    } catch (err) {
      window.postMessage(
        {
          source: "AIPS_ISOLATED",
          type: "SANITIZE_RESPONSE",
          requestId,
          response: {
            success: false,
            error: "DISPATCH_ERROR",
            message: err.message,
          },
        },
        "*"
      );
    }
  });
})();
