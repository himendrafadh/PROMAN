/**
 * AI-PromptSecurity UI Adapter (extension/ui/adapter.js)
 * 
 * Fixed adapter contract between core extension logic and UI layer.
 * All UI interactions (real or test stub) MUST go through this interface.
 */
(() => {
  "use strict";

  /**
   * Helper: Redacts sensitive entity text so full values are never exposed to UI.
   * e.g., "Budi Santoso" -> "Bu***so", "3171234567890123" -> "31***23"
   */
  function createPreviewText(value) {
    if (!value || typeof value !== "string") return "***";
    const str = value.trim();
    if (str.length <= 4) {
      return str[0] + "***";
    }
    return str.slice(0, 2) + "***" + str.slice(-2);
  }

  /**
   * Helper: Resolves and removes overlapping entities on identical or intersecting spans.
   * Keeps the entity with the highest score. If scores are tied, keeps the first one.
   */
  function filterOverlappingEntities(entities) {
    if (!Array.isArray(entities) || entities.length <= 1) {
      return entities ? entities.slice() : [];
    }

    // Sort by start ascending, then by score descending
    const sorted = entities.slice().sort((a, b) => {
      const startDiff = (a.start ?? 0) - (b.start ?? 0);
      if (startDiff !== 0) return startDiff;
      return (b.score ?? 0) - (a.score ?? 0);
    });

    const nonOverlapping = [];
    for (const ent of sorted) {
      const eStart = ent.start ?? 0;
      const eEnd = ent.end ?? 0;

      // Check overlap with already chosen entities
      let hasOverlap = false;
      for (const chosen of nonOverlapping) {
        const cStart = chosen.start ?? 0;
        const cEnd = chosen.end ?? 0;
        // Overlap condition: max(start) < min(end)
        if (Math.max(eStart, cStart) < Math.min(eEnd, cEnd)) {
          hasOverlap = true;
          break;
        }
      }

      if (!hasOverlap) {
        nonOverlapping.push(ent);
      }
    }

    // Preserve original text order (start ascending)
    return nonOverlapping.sort((a, b) => (a.start ?? 0) - (b.start ?? 0));
  }

  // Active UI delegate (can be real UI or test stub)
  let activeImplementation = null;

  const adapter = {
    /**
     * Registers a UI implementation (e.g., test stub or real Shadow DOM UI).
     */
    registerImplementation(impl) {
      activeImplementation = impl;
    },

    /**
     * Retrieves the active implementation or defaults to stub if available.
     */
    getImplementation() {
      if (activeImplementation) return activeImplementation;
      if (window.__AIPS_UI_STUB__) return window.__AIPS_UI_STUB__;
      return null;
    },

    /**
     * Displays preview panel to user before sending.
     * @param {Object} options
     * @param {Array} options.entities - Extracted entities
     * @param {string} options.mode - Preview mode
     * @returns {Promise<'send' | 'cancel'>}
     */
    async showPreview({ entities, mode = "standard", warnings = [] } = {}) {
      // 1. Sanitize & deduplicate spans before handing off to UI
      const deduped = filterOverlappingEntities(entities || []);

      // 2. Prepare safe preview items (full raw values NEVER exposed)
      const safePreviewList = deduped.map((ent) => ({
        type: ent.entity_type || ent.type || "UNKNOWN",
        placeholder: ent.placeholder || ent.assigned_placeholder || "",
        preview_text: createPreviewText(ent.entity_value || ent.value || ""),
      }));

      const impl = this.getImplementation();
      if (impl && typeof impl.showPreview === "function") {
        return impl.showPreview({
          entities: safePreviewList,
          mode,
          warnings: Array.isArray(warnings) ? warnings : [],
        });
      }

      // Default fallback if no UI registered: proceed with send
      return "send";
    },

    /**
     * Displays a blocked banner when fail-closed conditions are met.
     * @param {string} reason
     */
    showBlockedBanner(reason) {
      const impl = this.getImplementation();
      if (impl && typeof impl.showBlockedBanner === "function") {
        impl.showBlockedBanner(reason);
      }
    },

    /**
     * Sets operational status indicator.
     * @param {'active' | 'off' | 'error'} status
     */
    setStatus(status) {
      const impl = this.getImplementation();
      if (impl && typeof impl.setStatus === "function") {
        impl.setStatus(status);
      }
    },

    // Exposed utility functions
    filterOverlappingEntities,
    createPreviewText,
  };

  window.__AIPS_ADAPTER__ = adapter;
})();
