/**
 * AI-PromptSecurity Isolated Content Script (extension/content_isolated.js)
 * 
 * Runs in world: ISOLATED at document_start.
 * Bridges communication between MAIN world (window.postMessage),
 * Service Worker (chrome.runtime.sendMessage), and storage config (chrome.storage).
 */
(() => {
  "use strict";

  // Sync debug mode from chrome.storage to MAIN world
  function syncDebugMode() {
    try {
      if (chrome.storage && chrome.storage.local) {
        chrome.storage.local.get({ aips_debug: false }, (res) => {
          window.postMessage(
            {
              source: "AIPS_ISOLATED",
              type: "SET_DEBUG_MODE",
              debug: !!res.aips_debug,
            },
            "*"
          );
        });
      }
    } catch (_) {}
  }

  syncDebugMode();

  if (chrome.storage && chrome.storage.onChanged) {
    chrome.storage.onChanged.addListener((changes, area) => {
      if (area === "local" && changes.aips_debug !== undefined) {
        window.postMessage(
          {
            source: "AIPS_ISOLATED",
            type: "SET_DEBUG_MODE",
            debug: !!changes.aips_debug.newValue,
          },
          "*"
        );
      }
    });
  }

  window.addEventListener("message", (event) => {
    // Only accept messages from the current window
    if (event.source !== window || !event.data) return;

    const { source, type, requestId, text } = event.data;
    if (source !== "AIPS_MAIN") return;

    if (type === "QUERY_DEBUG_MODE") {
      syncDebugMode();
      return;
    }

    if (type !== "SANITIZE_REQUEST") return;

    try {
      chrome.runtime.sendMessage(
        { type: "SANITIZE_PROMPT", text },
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
