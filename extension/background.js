/**
 * AI-PromptSecurity Service Worker (extension/background.js)
 * 
 * Handles backend /sanitize communication with fail-closed error handling.
 * Never logs raw prompts or sensitive entities to console/disk.
 */

const BACKEND_URL = "http://127.0.0.1:8000/sanitize";
const TIMEOUT_MS = 6000;

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message && message.type === "SANITIZE_PROMPT") {
    handleSanitize(message.text, message.conversation_id)
      .then((res) => sendResponse(res))
      .catch((err) => {
        sendResponse({
          success: false,
          error: err.name === "AbortError" ? "TIMEOUT" : "NETWORK_ERROR",
          message: err.message,
        });
      });
    return true; // Keep channel open for async response
  }

  if (message && message.type === "PING") {
    sendResponse({ success: true, status: "ok" });
    return false;
  }
});

async function handleSanitize(text, conversation_id) {
  if (typeof text !== "string") {
    return { success: false, error: "INVALID_INPUT" };
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);

  try {
    const resp = await fetch(BACKEND_URL, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(conversation_id ? { text, conversation_id } : { text }),
      signal: controller.signal,
    });

    clearTimeout(timer);

    if (!resp.ok) {
      return {
        success: false,
        error: `HTTP_${resp.status}`,
        message: "Backend returned non-200 status",
      };
    }

    const data = await resp.json();
    return {
      success: true,
      data,
    };
  } catch (err) {
    clearTimeout(timer);
    throw err;
  }
}
