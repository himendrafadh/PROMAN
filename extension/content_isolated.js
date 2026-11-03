/**
 * AI-PromptSecurity Isolated Content Script (extension/content_isolated.js)
 * 
 * Runs in world: ISOLATED at document_start.
 * Bridges communication between MAIN world (window.postMessage)
 * and Service Worker (chrome.runtime.sendMessage).
 */
(() => {
  "use strict";

  window.addEventListener("message", (event) => {
    // Only accept messages from the current window
    if (event.source !== window || !event.data) return;

    const { source, type, requestId, text } = event.data;
    if (source !== "AIPS_MAIN" || type !== "SANITIZE_REQUEST") return;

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
