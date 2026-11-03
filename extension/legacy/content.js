(() => {
  "use strict";

  const API_URL = "http://127.0.0.1:8000/sanitize";
  const PLACEHOLDER_REGEX =
    /\[(?:PERSON|EMAIL_ADDRESS|ID_NIK|ID_PHONE|ID_NPWP|ID_ADDRESS)\]/g;

  const INPUT_SELECTORS = [
    "#prompt-textarea",
    'rich-textarea div[contenteditable="true"]',
    'div[contenteditable="true"][role="textbox"]',
    'div.ql-editor[contenteditable="true"]',
    'div[contenteditable="true"].ProseMirror',
    'div.ProseMirror[contenteditable="true"]',
    '[data-testid="prompt-textarea"]',
    'div[contenteditable="true"][data-testid*="prompt"]',
    'textarea[placeholder*="Message"]',
    'textarea[placeholder*="message"]',
    'textarea[placeholder*="prompt"]',
    'textarea[placeholder*="Ask"]',
  ];

  const SPECIFIC_SEND_BUTTON_SELECTORS = [
    'button[data-testid="send-button"]',
    'button[data-testid="fruitjuice-send-button"]',
    'button[data-testid*="send-message"]',
    'button[aria-label*="Send"]',
    'button[aria-label*="Send Message"]',
    'button[aria-label*="Kirim"]',
    ".send-button",
  ];

  const RESPONSE_SELECTORS = [
    '[data-message-author-role="assistant"]',
    '[data-message-author-role="user"]',
    'article[data-testid^="conversation-turn-"]',
    "message-content",
    "model-response",
    ".model-response-text",
    ".response-container",
    ".markdown",
    '[data-testid="chat-message"]',
    '[data-testid^="turn-"]',
    ".font-claude-message",
    'article[data-testid*="message"]',
  ];

  let placeholderMapping = {};
  let restoreCursor = {};
  let isProcessing = false;
  let bypassNextSubmit = false;
  let scanTimer = null;

  const log = (...args) => console.log("[AI Privacy Shield]", ...args);

  function isVisible(element) {
    if (!element) return false;
    const rect = element.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  }

  function getPromptInput() {
    for (const selector of INPUT_SELECTORS) {
      const elements = Array.from(document.querySelectorAll(selector));
      const visible = elements.find(isVisible);
      if (visible) return visible;
    }
    return null;
  }

  function isSendButton(button, input) {
    if (!button) return false;

    if (button.matches(SPECIFIC_SEND_BUTTON_SELECTORS.join(","))) {
      return !/stop|hentikan|feedback|masukan/i.test(
        button.getAttribute("aria-label") || ""
      );
    }

    const form = input?.closest("form");
    return Boolean(form && form.contains(button) && button.type === "submit");
  }

  function getSendButton(input) {
    const form = input?.closest("form");
    if (form) {
      const formButton = Array.from(
        form.querySelectorAll('button[type="submit"], button')
      ).find((button) => isVisible(button) && isSendButton(button, input));
      if (formButton) return formButton;
    }

    for (const selector of SPECIFIC_SEND_BUTTON_SELECTORS) {
      const buttons = Array.from(document.querySelectorAll(selector)).filter(
        (button) => isVisible(button) && isSendButton(button, input)
      );
      if (buttons.length > 0) return buttons[buttons.length - 1];
    }

    return null;
  }

  function getInputText(input) {
    if (
      input instanceof HTMLTextAreaElement ||
      input instanceof HTMLInputElement
    ) {
      return input.value;
    }
    return input.innerText || input.textContent || "";
  }

  function normalizeText(value) {
    return value.replace(/\u00a0/g, " ").replace(/\s+/g, " ").trim();
  }

  function dispatchInputEvent(input, text) {
    input.dispatchEvent(
      new InputEvent("input", {
        bubbles: true,
        composed: true,
        inputType: "insertText",
        data: text,
      })
    );
    input.dispatchEvent(new Event("change", { bubbles: true, composed: true }));
  }

  function setInputText(input, text) {
    input.focus();

    if (
      input instanceof HTMLTextAreaElement ||
      input instanceof HTMLInputElement
    ) {
      const prototype =
        input instanceof HTMLTextAreaElement
          ? HTMLTextAreaElement.prototype
          : HTMLInputElement.prototype;
      const valueSetter = Object.getOwnPropertyDescriptor(
        prototype,
        "value"
      )?.set;

      if (valueSetter) {
        valueSetter.call(input, text);
      } else {
        input.value = text;
      }

      dispatchInputEvent(input, text);
      return;
    }

    const selection = window.getSelection();
    let inserted = false;

    if (selection) {
      const range = document.createRange();
      range.selectNodeContents(input);
      selection.removeAllRanges();
      selection.addRange(range);

      try {
        inserted = document.execCommand("insertText", false, text);
      } catch (error) {
        inserted = false;
      }
    }

    if (!inserted) {
      input.textContent = text;
    }

    dispatchInputEvent(input, text);
  }

  function mergeMapping(first, second) {
    const merged = {};

    for (const [key, values] of Object.entries(first)) {
      merged[key] = values.slice();
    }

    for (const [key, values] of Object.entries(second)) {
      if (!merged[key]) merged[key] = [];
      merged[key].push(...values);
    }

    return merged;
  }

  function buildPlaceholderMapping(originalText, maskedText) {
    const parts = [];
    let lastIndex = 0;
    const regex = new RegExp(PLACEHOLDER_REGEX.source, "g");
    let match;

    while ((match = regex.exec(maskedText)) !== null) {
      parts.push({
        type: "text",
        value: maskedText.slice(lastIndex, match.index),
      });
      parts.push({ type: "placeholder", value: match[0] });
      lastIndex = match.index + match[0].length;
    }
    parts.push({ type: "text", value: maskedText.slice(lastIndex) });

    const memo = new Map();

    function align(partIndex, originalCursor) {
      if (partIndex >= parts.length) {
        return originalText.slice(originalCursor).trim() === "" ? {} : null;
      }

      const memoKey = `${partIndex}:${originalCursor}`;
      if (memo.has(memoKey)) return memo.get(memoKey);

      const part = parts[partIndex];

      if (part.type === "text") {
        if (!part.value) {
          const result = align(partIndex + 1, originalCursor);
          memo.set(memoKey, result);
          return result;
        }

        const foundAt = originalText.indexOf(part.value, originalCursor);
        if (foundAt === -1) {
          memo.set(memoKey, null);
          return null;
        }

        const result = align(partIndex + 1, foundAt + part.value.length);
        memo.set(memoKey, result);
        return result;
      }

      const nextPart = parts[partIndex + 1];

      if (!nextPart) {
        const entityValue = originalText.slice(originalCursor).trim();
        const result = entityValue ? { [part.value]: [entityValue] } : null;
        memo.set(memoKey, result);
        return result;
      }

      if (nextPart.type === "placeholder") {
        memo.set(memoKey, null);
        return null;
      }

      const nextText = nextPart.value;

      if (!nextText) {
        const entityValue = originalText.slice(originalCursor).trim();
        if (!entityValue) {
          memo.set(memoKey, null);
          return null;
        }

        const rest = align(partIndex + 1, originalText.length);
        const result = rest
          ? mergeMapping({ [part.value]: [entityValue] }, rest)
          : null;
        memo.set(memoKey, result);
        return result;
      }

      let searchFrom = originalCursor;
      let attempts = 0;

      while (attempts < 500) {
        attempts += 1;
        const foundAt = originalText.indexOf(nextText, searchFrom);
        if (foundAt === -1) break;

        const entityValue = originalText
          .slice(originalCursor, foundAt)
          .trim();

        if (entityValue) {
          const rest = align(partIndex + 1, foundAt);
          if (rest) {
            const result = mergeMapping(
              { [part.value]: [entityValue] },
              rest
            );
            memo.set(memoKey, result);
            return result;
          }
        }

        searchFrom = foundAt + 1;
      }

      memo.set(memoKey, null);
      return null;
    }

    return align(0, 0);
  }

  function updatePlaceholderMapping(originalText, maskedText) {
    if (maskedText === originalText) {
      placeholderMapping = {};
      restoreCursor = {};
      return;
    }

    let mapping = null;

    try {
      mapping = buildPlaceholderMapping(originalText, maskedText);
    } catch (error) {
      console.error("[AI Privacy Shield] Gagal membuat pemetaan:", error);
    }

    if (!mapping) {
      placeholderMapping = {};
      restoreCursor = {};
      log("Pemetaan placeholder gagal dibuat; de-anonimisasi dilewati.");
      return;
    }

    placeholderMapping = mapping;
    restoreCursor = {};
    log("Pemetaan placeholder:", placeholderMapping);
  }

  function deAnonymizeText(text) {
    return text.replace(PLACEHOLDER_REGEX, (placeholder) => {
      const values = placeholderMapping[placeholder];
      if (!values || values.length === 0) return placeholder;

      const cursor = restoreCursor[placeholder] || 0;
      const value = values[Math.min(cursor, values.length - 1)];
      restoreCursor[placeholder] = cursor + 1;
      return value;
    });
  }

  function shouldSkipTextNode(node) {
    const parent = node.parentElement;
    if (!parent) return false;

    return Boolean(
      parent.closest(
        'textarea, input, script, style, noscript, [contenteditable="true"]'
      )
    );
  }

  function processTextNode(node) {
    if (!node || node.nodeType !== Node.TEXT_NODE) return;
    if (shouldSkipTextNode(node)) return;
    if (!node.nodeValue || !node.nodeValue.includes("[")) return;

    const restored = deAnonymizeText(node.nodeValue);
    if (restored !== node.nodeValue) {
      node.nodeValue = restored;
    }
  }

  function scanAndRestore(root) {
    if (!root) return;

    if (root.nodeType === Node.TEXT_NODE) {
      processTextNode(root);
      return;
    }

    if (root.nodeType !== Node.ELEMENT_NODE) return;
    if (
      root.matches(
        'textarea, input, script, style, noscript, [contenteditable="true"]'
      )
    ) {
      return;
    }

    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let node = walker.nextNode();
    while (node) {
      processTextNode(node);
      node = walker.nextNode();
    }
  }

  function scheduleResponseScan() {
    if (Object.keys(placeholderMapping).length === 0) return;
    if (scanTimer) return;

    scanTimer = window.setTimeout(() => {
      scanTimer = null;
      for (const selector of RESPONSE_SELECTORS) {
        document.querySelectorAll(selector).forEach(scanAndRestore);
      }
    }, 100);
  }

  function showErrorNotification(message) {
    const notification = document.createElement("div");
    notification.textContent = message;

    Object.assign(notification.style, {
      position: "fixed",
      top: "16px",
      right: "16px",
      zIndex: "2147483647",
      maxWidth: "360px",
      padding: "12px 16px",
      borderRadius: "8px",
      background: "#b91c1c",
      color: "#ffffff",
      fontFamily: "Arial, sans-serif",
      fontSize: "14px",
      lineHeight: "1.4",
      boxShadow: "0 4px 16px rgba(0, 0, 0, 0.25)",
    });

    document.documentElement.appendChild(notification);
    window.setTimeout(() => notification.remove(), 6000);
  }

  async function waitForEnabledButton(button, timeoutMs = 1200) {
    if (!button) return false;

    const startedAt = Date.now();
    while (Date.now() - startedAt < timeoutMs) {
      const disabled =
        button.disabled || button.getAttribute("aria-disabled") === "true";
      if (!disabled) return true;
      await new Promise((resolve) => window.setTimeout(resolve, 50));
    }

    return !button.disabled && button.getAttribute("aria-disabled") !== "true";
  }

  function simulateSubmit(input, sendButton) {
    const button = sendButton || getSendButton(input);
    const disabled =
      !button ||
      button.disabled ||
      button.getAttribute("aria-disabled") === "true";

    if (!disabled) {
      button.click();
      return;
    }

    input.focus();
    input.dispatchEvent(
      new KeyboardEvent("keydown", {
        key: "Enter",
        code: "Enter",
        keyCode: 13,
        which: 13,
        bubbles: true,
        cancelable: true,
      })
    );
  }

  async function interceptAndSubmit(input, sendButton) {
    if (isProcessing) return;

    isProcessing = true;
    const originalText = getInputText(input);

    try {
      const response = await fetch(API_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: originalText }),
      });

      if (!response.ok) {
        throw new Error(`Backend mengembalikan HTTP ${response.status}`);
      }

      const data = await response.json();
      const maskedText =
        typeof data.masked_text === "string"
          ? data.masked_text
          : originalText;

      updatePlaceholderMapping(originalText, maskedText);
      setInputText(input, maskedText);

      await new Promise((resolve) => window.setTimeout(resolve, 100));

      if (normalizeText(getInputText(input)) !== normalizeText(maskedText)) {
        throw new Error("Gagal menimpa teks pada kolom input.");
      }

      bypassNextSubmit = true;
      const button = sendButton || getSendButton(input);
      await waitForEnabledButton(button);
      simulateSubmit(input, button);
    } catch (error) {
      console.error("[AI Privacy Shield] Gagal memproses prompt:", error);
      showErrorNotification(
        "AI Privacy Shield tidak dapat memproses prompt. Pastikan backend lokal berjalan di port 8000."
      );
    } finally {
      window.setTimeout(() => {
        isProcessing = false;
        bypassNextSubmit = false;
      }, 800);
    }
  }

  function handleKeyDown(event) {
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
    if (isProcessing) return;

    const input = getPromptInput();
    if (!input) return;

    const target = event.target;
    if (target !== input && !input.contains(target)) return;

    if (bypassNextSubmit) {
      bypassNextSubmit = false;
      return;
    }

    const text = getInputText(input);
    if (!text.trim()) return;

    event.preventDefault();
    event.stopImmediatePropagation();
    interceptAndSubmit(input, getSendButton(input));
  }

  function handleClick(event) {
    if (event.button !== 0 || isProcessing) return;

    const button = event.target.closest?.("button");
    if (!button) return;

    const couldBeSendButton =
      button.matches(SPECIFIC_SEND_BUTTON_SELECTORS.join(",")) ||
      button.type === "submit";
    if (!couldBeSendButton) return;

    const input = getPromptInput();
    if (!input || !isSendButton(button, input)) return;

    if (bypassNextSubmit) {
      bypassNextSubmit = false;
      return;
    }

    const text = getInputText(input);
    if (!text.trim()) return;

    event.preventDefault();
    event.stopImmediatePropagation();
    interceptAndSubmit(input, button);
  }

  document.addEventListener("keydown", handleKeyDown, true);
  document.addEventListener("click", handleClick, true);

  const observer = new MutationObserver((mutations) => {
    for (const mutation of mutations) {
      if (mutation.type === "characterData") {
        processTextNode(mutation.target);
      } else {
        mutation.addedNodes.forEach((node) => {
          if (node.nodeType === Node.TEXT_NODE) {
            processTextNode(node);
          } else if (node.nodeType === Node.ELEMENT_NODE) {
            scanAndRestore(node);
          }
        });
      }
    }

    scheduleResponseScan();
  });

  observer.observe(document.documentElement, {
    childList: true,
    subtree: true,
    characterData: true,
  });

  log("aktif! Sedang memantau kolom chat...");
})();
