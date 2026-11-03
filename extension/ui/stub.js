/**
 * AI-PromptSecurity UI Stub (extension/ui/stub.js)
 * 
 * Headless test stub without markup or styling.
 * Used for automated test execution and assertion verification.
 */
(() => {
  "use strict";

  // Global test state container
  window.__AIPS_TEST__ = window.__AIPS_TEST__ || {
    decision: "send",
    events: [],
    reset() {
      this.events = [];
      this.decision = "send";
    },
  };

  const stubImplementation = {
    /**
     * Resolves to the test-configured decision ('send' or 'cancel').
     */
    async showPreview({ entities, mode }) {
      const eventRecord = {
        type: "showPreview",
        data: { entities, mode },
        timestamp: Date.now(),
      };
      window.__AIPS_TEST__.events.push(eventRecord);

      const decision = window.__AIPS_TEST__.decision || "send";
      return decision;
    },

    /**
     * Records blocked banner event.
     */
    showBlockedBanner(reason) {
      window.__AIPS_TEST__.events.push({
        type: "showBlockedBanner",
        reason: String(reason || ""),
        timestamp: Date.now(),
      });
    },

    /**
     * Records status change event.
     */
    setStatus(status) {
      window.__AIPS_TEST__.events.push({
        type: "setStatus",
        status: String(status || ""),
        timestamp: Date.now(),
      });
    },
  };

  window.__AIPS_UI_STUB__ = stubImplementation;

  // Automatically register stub with adapter if adapter is loaded
  if (window.__AIPS_ADAPTER__) {
    window.__AIPS_ADAPTER__.registerImplementation(stubImplementation);
  }
})();
