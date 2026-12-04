"""Regression tests for security, multi-turn, segmentation, and extension bug fixes."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]


# =============================================================================
# 1. Backend Regression Tests
# =============================================================================
def test_long_prompt_api_key_after_address_still_blocks():
    """Bug 1a: Long prompt (>500 chars) with API_KEY inside greedy Jl. address span
    must NOT drop API_KEY and must still return blocked=True (SECRET_BLOCKED)."""
    import main

    pad = (
        "Ini adalah kalimat pengisi yang cukup panjang untuk melewati batas lima ratus karakter "
        "pada jalur segmentasi prompt panjang. "
    ) * 5
    prompt = pad + "Alamat Jl. Sudirman No 10 api key sk-1234567890abcdefghijklmnop"
    assert len(prompt) > main.LONG_PROMPT_CHAR_THRESHOLD

    resp = main.sanitize_prompt(main.PromptRequest(text=prompt))
    assert resp.blocked is True, f"Expected SECRET_BLOCKED on long prompt, got: {resp}"
    assert resp.block_reason == "SECRET_BLOCKED"
    assert any(e.entity_type == "API_KEY" for e in resp.extracted_entities)


def test_long_prompt_npwp_16_digit_disambiguated_from_nik():
    """Bug 1b: 16-digit NPWP with context clue on long prompt (>500 chars) must be classified
    as ID_NPWP, not wiped out by ID_NIK before context disambiguation."""
    import main

    pad = (
        "Ini adalah kalimat pengisi yang cukup panjang untuk melewati batas lima ratus karakter "
        "pada jalur segmentasi prompt panjang. "
    ) * 5
    prompt = pad + "Nomor NPWP saya adalah 1234-5678-9012-3456."
    assert len(prompt) > main.LONG_PROMPT_CHAR_THRESHOLD

    resp = main.sanitize_prompt(main.PromptRequest(text=prompt))
    types_for_num = [
        e.entity_type for e in resp.extracted_entities if e.entity_value == "1234-5678-9012-3456"
    ]
    assert types_for_num == ["ID_NPWP"], f"Expected ['ID_NPWP'], got {types_for_num}"


def test_long_prompt_nik_passing_luhn_disambiguated_from_credit_card():
    """Bug 1c: 16-digit NIK with 'NIK' context clue that happens to pass Luhn checksum
    must remain ID_NIK on long prompts (>500 chars)."""
    import main

    pad = (
        "Ini adalah kalimat pengisi yang cukup panjang untuk melewati batas lima ratus karakter "
        "pada jalur segmentasi prompt panjang. "
    ) * 5
    # 4532015112830366 passes Luhn checksum
    prompt = pad + "Nomor NIK KTP saya adalah 4532015112830366."
    assert len(prompt) > main.LONG_PROMPT_CHAR_THRESHOLD

    resp = main.sanitize_prompt(main.PromptRequest(text=prompt))
    types_for_num = [
        e.entity_type for e in resp.extracted_entities if e.entity_value == "4532015112830366"
    ]
    assert types_for_num == ["ID_NIK"], f"Expected ['ID_NIK'], got {types_for_num}"


def test_enterprise_secret_recognizer_invalid_regex_does_not_crash(monkeypatch):
    """Bug 8: Malformed CUSTOM_SECRET_PATTERNS must be skipped cleanly without HTTP 500."""
    import main

    monkeypatch.setenv("CUSTOM_SECRET_PATTERNS", "[invalid(, \\bVALID-SECRET-[0-9]{6}\\b")
    resp_ok = main.sanitize_prompt(main.PromptRequest(text="Halo dunia tanpa rahasia."))
    assert resp_ok.blocked is False

    resp_block = main.sanitize_prompt(main.PromptRequest(text="Rahasia: VALID-SECRET-123456"))
    assert resp_block.blocked is True
    assert resp_block.block_reason == "SECRET_BLOCKED"


def test_requirements_txt_includes_main_runtime_dependencies():
    """Bug 7: requirements.txt must list core runtime dependencies imported/used by main.py."""
    req_text = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    for pkg in ("torch", "transformers", "onnxruntime", "detect-secrets"):
        assert pkg in req_text, f"Missing runtime dependency '{pkg}' in requirements.txt"


# =============================================================================
# 2. Extension JS Logic Regression Tests (Node VM execution of content_main.js)
# =============================================================================
def _run_node_harness(script_body: str) -> dict:
    """Runs extension/content_main.js inside a lightweight Node.js DOM mock and returns JSON."""
    content_main_path = (ROOT / "extension" / "content_main.js").as_posix()
    wrapper = f"""
const fs = require('fs');
const vm = require('vm');

function makeSandbox(hostname, href) {{
  const listeners = {{}};
  const postedMessages = [];
  const portMessages = [];
  let capturedPort = null;

  const doc = {{
    body: null,
    querySelector: () => null,
    addEventListener: () => {{}},
    createTreeWalker: (root, what, filter) => {{
      const nodes = [];
      function walk(n) {{
        if (!n) return;
        if (n.nodeType === 3) {{
          if (!filter || filter.acceptNode(n) === 1) nodes.push(n);
        }}
        for (const c of (n.childNodes || [])) walk(c);
      }}
      walk(root);
      let idx = 0;
      return {{ nextNode: () => (idx < nodes.length ? nodes[idx++] : null) }};
    }},
  }};

  const sandbox = {{
    console,
    setTimeout,
    clearTimeout,
    URL,
    URLSearchParams,
    Headers: global.Headers,
    Request: global.Request,
    Response: global.Response,
    ReadableStream: global.ReadableStream,
    TextDecoder: global.TextDecoder,
    TextEncoder: global.TextEncoder,
    DOMException: global.DOMException,
    Node: {{ ELEMENT_NODE: 1, TEXT_NODE: 3 }},
    NodeFilter: {{ SHOW_TEXT: 4, FILTER_ACCEPT: 1, FILTER_REJECT: 2 }},
    MutationObserver: class {{ observe() {{}} disconnect() {{}} }},
    CustomEvent: class {{ constructor(type, init) {{ this.type = type; this.detail = init && init.detail; }} stopImmediatePropagation() {{}} }},
    document: doc,
    XMLHttpRequest: class {{ open() {{}} send() {{}} }},
    history: {{ pushState() {{}}, replaceState() {{}} }},
    location: {{ origin: 'https://' + hostname, hostname, pathname: '/c/123', href }},
    fetch: async (...args) => (sandbox.__MOCK_FETCH__ ? sandbox.__MOCK_FETCH__(...args) : new Response('ok', {{ status: 200 }})),
    addEventListener(type, fn) {{ (listeners[type] = listeners[type] || []).push(fn); }},
    removeEventListener(type, fn) {{ listeners[type] = (listeners[type] || []).filter(f => f !== fn); }},
    dispatchEvent(ev) {{ (listeners[ev.type] || []).forEach(fn => fn(ev)); }},
    postMessage(msg) {{ postedMessages.push(msg); }},
    __TEST_HELPERS__: {{
      listeners,
      postedMessages,
      portMessages,
      connectPort() {{
        capturedPort = {{
          onmessage: null,
          postMessage(msg) {{ portMessages.push(msg); }},
        }};
        sandbox.dispatchEvent(new sandbox.CustomEvent('__AIPS_PORT_TRANSFER__', {{ detail: {{ port: capturedPort }} }}));
        return capturedPort;
      }},
      getPort() {{ return capturedPort; }},
    }},
  }};
  sandbox.window = sandbox;
  sandbox.globalThis = sandbox;
  const code = fs.readFileSync({json.dumps(content_main_path)}, 'utf8');
  vm.runInNewContext(code, sandbox);
  return sandbox;
}}

(async () => {{
  {script_body}
}})().catch((err) => {{
  console.error(err && err.stack ? err.stack : String(err));
  process.exit(1);
}});
"""
    proc = subprocess.run(
        ["node", "-e", wrapper],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert proc.returncode == 0, f"Node harness failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
    return json.loads(proc.stdout.strip())


def test_js_multiturn_collision_and_entity_prefix_lookup():
    """Bugs 3 & 4: Single-pass placeholder substitution prevents overwrites, and
    non-PERSON entity types resolve their conversation placeholders properly."""
    res = _run_node_harness("""
      const sb = makeSandbox('chatgpt.com', 'https://chatgpt.com/c/123');
      const state = sb.__AIPS_CONVERSATION_STATE__;
      const t1 = state.applyBackendMapping(
        { '{{PERSON_1}}': 'Alice', '{{PERSON_2}}': 'Bob', '{{EMAIL_1}}': 'alice@example.com', '{{NIK_1}}': '3201234567890001' },
        'Dari {{PERSON_1}} ke {{PERSON_2}}, email {{EMAIL_1}}, NIK {{NIK_1}}',
        [
          { entity_type: 'PERSON', entity_value: 'Alice' },
          { entity_type: 'PERSON', entity_value: 'Bob' },
          { entity_type: 'EMAIL_ADDRESS', entity_value: 'alice@example.com' },
          { entity_type: 'ID_NIK', entity_value: '3201234567890001' },
        ]
      );
      const t2 = state.applyBackendMapping(
        { '{{PERSON_1}}': 'Bob', '{{PERSON_2}}': 'Charlie' },
        'Kirim dari {{PERSON_1}} ke {{PERSON_2}}',
        [
          { entity_type: 'PERSON', entity_value: 'Bob' },
          { entity_type: 'PERSON', entity_value: 'Charlie' },
        ]
      );
      const t3 = state.applyBackendMapping(
        { '{{PERSON_1}}': 'Bob', '{{PERSON_2}}': 'Alice' },
        'Swap {{PERSON_1}} dan {{PERSON_2}}',
        []
      );
      console.log(JSON.stringify({
        t1Placeholders: t1.updatedEntities.map(e => [e.entity_type, e.placeholder]),
        t2Masked: t2.conversationMaskedText,
        t3Masked: t3.conversationMaskedText,
      }));
    """)
    assert res["t1Placeholders"] == [
        ["PERSON", "{{PERSON_1}}"],
        ["PERSON", "{{PERSON_2}}"],
        ["EMAIL_ADDRESS", "{{EMAIL_1}}"],
        ["ID_NIK", "{{NIK_1}}"],
    ]
    assert res["t2Masked"] == "Kirim dari {{PERSON_2}} ke {{PERSON_3}}"
    assert res["t3Masked"] == "Swap {{PERSON_2}} dan {{PERSON_1}}"


def test_js_prod_security_no_postmessage_leak_and_no_config_spoof_and_upload_allowed():
    """Bugs 2, 5, 6, 9, 10: On production origin (chatgpt.com):
    - Raw prompt NEVER broadcasts over window.postMessage when MessagePort is connected.
    - Host-page window.postMessage cannot disable protection via SET_CONFIG/SET_ENABLED_MODE.
    - Non-chat FormData/Blob uploads on chatgpt.com are NOT blocked by UNSUPPORTED_PAYLOAD_TYPE.
    - Cancelled preview does NOT commit entities or increment conversation counters.
    - Popup RESTORE_NOW_REQUEST deduplicates requestId and counts only mapped placeholders."""
    res = _run_node_harness("""
      const sb = makeSandbox('chatgpt.com', 'https://chatgpt.com/c/123');
      // Simulate stub.js setting __AIPS_TEST__ in production
      sb.__AIPS_TEST__ = { events: [] };
      const port = sb.__TEST_HELPERS__.connectPort();

      // 1. Attempt to spoof SET_ENABLED_MODE via window.postMessage on chatgpt.com -> must be ignored!
      (sb.__TEST_HELPERS__.listeners['message'] || []).forEach(fn => fn({
        source: sb,
        data: { source: 'AIPS_ISOLATED', type: 'SET_ENABLED_MODE', enabled: false }
      }));

      // 2. Non-chat FormData/Blob upload to chatgpt.com/backend-api/files -> must NOT throw UNSUPPORTED_PAYLOAD_TYPE
      let uploadAllowed = false;
      try {
        await sb.fetch('https://chatgpt.com/backend-api/files', {
          method: 'POST',
          body: new Uint8Array([1, 2, 3]),
        });
        uploadAllowed = true;
      } catch (e) {
        uploadAllowed = false;
      }

      // 3. Chat endpoint with binary body -> MUST still fail-closed!
      let chatBinaryBlocked = false;
      try {
        await sb.fetch('https://chatgpt.com/backend-api/conversation', {
          method: 'POST',
          body: new Uint8Array([1, 2, 3]),
        });
      } catch (e) {
        chatBinaryBlocked = String(e.message).includes('UNSUPPORTED_PAYLOAD_TYPE');
      }

      // 4. Send prompt, cancel in preview -> verify:
      //    (a) zero window.postMessage SANITIZE_REQUEST leaked
      //    (b) conversationState remains empty (no state pollution on cancel)
      sb.__AIPS_ADAPTER__ = {
        async showPreview() { return 'cancel'; },
        showBlockedBanner() {},
        setStatus() {},
        filterOverlappingEntities: (e) => e,
      };
      sb.__TEST_HELPERS__.postedMessages.length = 0;
      sb.__TEST_HELPERS__.portMessages.length = 0;

      const origPortPost = port.postMessage.bind(port);
      port.postMessage = (msg) => {
        origPortPost(msg);
        if (msg.type === 'SANITIZE_REQUEST') {
          setTimeout(() => {
            port.onmessage({
              data: {
                type: 'SANITIZE_RESPONSE',
                requestId: msg.requestId,
                response: {
                  success: true,
                  data: {
                    original_text: msg.text,
                    masked_text: 'Halo {{PERSON_1}}',
                    extracted_entities: [{ entity_type: 'PERSON', entity_value: 'Budi Santoso', start: 5, end: 17, score: 0.99 }],
                    mapping: { '{{PERSON_1}}': 'Budi Santoso' },
                    warnings: [],
                  },
                },
              },
            });
          }, 5);
        }
      };

      let cancelled = false;
      try {
        await sb.fetch('https://chatgpt.com/backend-api/conversation', {
          method: 'POST',
          body: JSON.stringify({
            action: 'next',
            messages: [{ author: { role: 'user' }, content: { parts: ['Halo Budi Santoso'] } }],
          }),
        });
      } catch (e) {
        cancelled = e && e.name === 'AbortError';
      }

      const leakedViaPostMessage = sb.__TEST_HELPERS__.postedMessages.some(
        m => m && m.type === 'SANITIZE_REQUEST'
      );
      const sentViaPortCount = sb.__TEST_HELPERS__.portMessages.filter(
        m => m && m.type === 'SANITIZE_REQUEST'
      ).length;
      const mappedAfterCancel = sb.__AIPS_CONVERSATION_STATE__.placeholderToOriginal.size;
      const personCounterAfterCancel = sb.__AIPS_CONVERSATION_STATE__.typeCounters.PERSON;

      // 5. Popup RESTORE_NOW_REQUEST deduplication + exact mapped placeholder count
      sb.__AIPS_CONVERSATION_STATE__.placeholderToOriginal.set('{{PERSON_1}}', 'Budi Santoso');
      const textNode = { nodeType: 3, nodeValue: 'Halo {{PERSON_1}} dan {{UNKNOWN_9}}', parentElement: { closest: () => null } };
      sb.document.body = { nodeType: 1, closest: () => null, childNodes: [textNode] };
      sb.__TEST_HELPERS__.portMessages.length = 0;
      port.onmessage({ data: { type: 'RESTORE_NOW_REQUEST', requestId: 'popup_dedup_1' } });
      port.onmessage({ data: { type: 'RESTORE_NOW_REQUEST', requestId: 'popup_dedup_1' } });
      const popupReplies = sb.__TEST_HELPERS__.portMessages.filter(m => m && m.type === 'POPUP_RESPONSE');

      console.log(JSON.stringify({
        uploadAllowed,
        chatBinaryBlocked,
        cancelled,
        leakedViaPostMessage,
        sentViaPortCount,
        mappedAfterCancel,
        personCounterAfterCancel,
        popupReplyCount: popupReplies.length,
        restoredCount: popupReplies[0] && popupReplies[0].payload.restored,
        restoredText: textNode.nodeValue,
      }));
    """)
    assert res["uploadAllowed"] is True
    assert res["chatBinaryBlocked"] is True
    assert res["cancelled"] is True
    assert res["leakedViaPostMessage"] is False
    assert res["sentViaPortCount"] == 1
    assert res["mappedAfterCancel"] == 0
    assert res["personCounterAfterCancel"] == 1
    assert res["popupReplyCount"] == 1
    assert res["restoredCount"] == 1
    assert res["restoredText"] == "Halo Budi Santoso dan {{UNKNOWN_9}}"


def test_js_spa_new_chat_adoption_when_nav_bypassed_pushstate():
    """If SPA navigated from /c/old to / without triggering history.pushState before fetch,
    syncing pathname on fetch must preserve mappings when /c/new is later pushed."""
    res = _run_node_harness("""
      const sb = makeSandbox('chatgpt.com', 'https://chatgpt.com/c/old-chat-111');
      // Initialize at /c/old-chat-111, then simulate site navigating to '/' without pushState
      sb.location.pathname = '/';
      sb.location.href = 'https://chatgpt.com/';

      const port = sb.__TEST_HELPERS__.connectPort();
      sb.__AIPS_ADAPTER__ = {
        async showPreview() { return 'send'; },
        showBlockedBanner() {},
        setStatus() {},
        filterOverlappingEntities: (e) => e,
      };
      const origPortPost = port.postMessage.bind(port);
      port.postMessage = (msg) => {
        origPortPost(msg);
        if (msg.type === 'SANITIZE_REQUEST') {
          setTimeout(() => {
            port.onmessage({
              data: {
                type: 'SANITIZE_RESPONSE',
                requestId: msg.requestId,
                response: {
                  success: true,
                  data: {
                    original_text: msg.text,
                    masked_text: 'Halo {{PERSON_1}}',
                    extracted_entities: [{ entity_type: 'PERSON', entity_value: 'Budi Santoso', start: 5, end: 17, score: 0.99 }],
                    mapping: { '{{PERSON_1}}': 'Budi Santoso' },
                    warnings: [],
                  },
                },
              },
            });
          }, 5);
        }
      };

      await sb.fetch('https://chatgpt.com/backend-api/conversation', {
        method: 'POST',
        body: JSON.stringify({
          action: 'next',
          messages: [{ author: { role: 'user' }, content: { parts: ['Halo Budi Santoso'] } }],
        }),
      });

      const sizeBeforeReplace = sb.__AIPS_CONVERSATION_STATE__.placeholderToOriginal.size;
      // Simulate ChatGPT assigning new conversation URL after stream starts
      sb.location.pathname = '/c/new-chat-222';
      sb.location.href = 'https://chatgpt.com/c/new-chat-222';
      sb.history.replaceState({}, '', '/c/new-chat-222');
      const sizeAfterReplace = sb.__AIPS_CONVERSATION_STATE__.placeholderToOriginal.size;

      // Background sub-endpoints like /backend-api/conversation/gen_title must NOT trigger PROMPT_NOT_FOUND_IN_BODY
      let bgGenTitleAllowed = false;
      try {
        await sb.fetch('https://chatgpt.com/backend-api/conversation/gen_title', {
          method: 'POST',
          body: JSON.stringify({ message_id: 'msg_1', model: 'gpt-4o' }),
        });
        bgGenTitleAllowed = true;
      } catch (e) {
        bgGenTitleAllowed = false;
      }

      console.log(JSON.stringify({ sizeBeforeReplace, sizeAfterReplace, bgGenTitleAllowed }));
    """)
    assert res["sizeBeforeReplace"] == 1
    assert res["sizeAfterReplace"] == 1
    assert res["bgGenTitleAllowed"] is True


def test_js_two_step_new_chat_adoption_during_async_sanitize():
    """Reproduces live ChatGPT 2-step New Chat URL flow:
    NEW_CHAT -> temp CHAT_ID while requestSanitize awaits -> COMMIT -> final CHAT_ID via replaceState.
    Mapping MUST survive, while a subsequent pushState to /c/other456 MUST reset."""
    res = _run_node_harness("""
      const sb = makeSandbox('chatgpt.com', 'https://chatgpt.com/');
      sb.location.pathname = '/';
      sb.location.href = 'https://chatgpt.com/';

      const port = sb.__TEST_HELPERS__.connectPort();
      sb.__AIPS_ADAPTER__ = {
        async showPreview() { return 'send'; },
        showBlockedBanner() {},
        setStatus() {},
        filterOverlappingEntities: (e) => e,
      };
      const origPortPost = port.postMessage.bind(port);
      port.postMessage = (msg) => {
        origPortPost(msg);
        if (msg.type === 'SANITIZE_REQUEST') {
          // Simulate ChatGPT optimistically switching / -> /c/temp-client-id while /sanitize is in-flight
          sb.location.pathname = '/c/temp-client-id';
          sb.location.href = 'https://chatgpt.com/c/temp-client-id';
          sb.history.replaceState({}, '', '/c/temp-client-id');
          setTimeout(() => {
            port.onmessage({
              data: {
                type: 'SANITIZE_RESPONSE',
                requestId: msg.requestId,
                response: {
                  success: true,
                  data: {
                    original_text: msg.text,
                    masked_text: 'Nama: {{PERSON_1}}',
                    extracted_entities: [{ entity_type: 'PERSON', entity_value: 'Budi Santoso', start: 6, end: 18, score: 0.99 }],
                    mapping: { '{{PERSON_1}}': 'Budi Santoso' },
                    warnings: [],
                  },
                },
              },
            });
          }, 5);
        }
      };

      await sb.fetch('https://chatgpt.com/backend-api/conversation', {
        method: 'POST',
        body: JSON.stringify({
          action: 'next',
          messages: [{ author: { role: 'user' }, content: { parts: ['Nama: Budi Santoso'] } }],
        }),
      });

      const sizeAfterCommit = sb.__AIPS_CONVERSATION_STATE__.placeholderToOriginal.size;

      // Simulate ChatGPT finalizing /c/temp-client-id -> /c/final-server-id via replaceState
      sb.location.pathname = '/c/final-server-id';
      sb.location.href = 'https://chatgpt.com/c/final-server-id';
      sb.history.replaceState({}, '', '/c/final-server-id');
      const sizeAfterFinalReplace = sb.__AIPS_CONVERSATION_STATE__.placeholderToOriginal.size;

      // Opening a genuinely different conversation via pushState MUST still reset
      sb.location.pathname = '/c/other-chat-999';
      sb.location.href = 'https://chatgpt.com/c/other-chat-999';
      sb.history.pushState({}, '', '/c/other-chat-999');
      const sizeAfterPushOther = sb.__AIPS_CONVERSATION_STATE__.placeholderToOriginal.size;

      console.log(JSON.stringify({ sizeAfterCommit, sizeAfterFinalReplace, sizeAfterPushOther }));
    """)
    assert res["sizeAfterCommit"] == 1
    assert res["sizeAfterFinalReplace"] == 1
    assert res["sizeAfterPushOther"] == 0


def test_js_sse_token_split_placeholder_coalescing():
    """Live ChatGPT streams {{PERSON_1}} and {{NIK_1}} across separate JSON SSE delta events
    (e.g. '{{', 'PERSON', '_1', '}}'). createDesanitizedResponse must coalesce and restore
    them BEFORE ChatGPT's client Markdown parser sees '{{...}}'."""
    res = _run_node_harness("""
      const sb = makeSandbox('chatgpt.com', 'https://chatgpt.com/c/123');
      sb.__AIPS_RESTORE__ = true;
      const port = sb.__TEST_HELPERS__.connectPort();
      sb.__AIPS_ADAPTER__ = {
        async showPreview() { return 'send'; },
        showBlockedBanner() {},
        setStatus() {},
        filterOverlappingEntities: (e) => e,
      };
      const origPortPost = port.postMessage.bind(port);
      port.postMessage = (msg) => {
        origPortPost(msg);
        if (msg.type === 'SANITIZE_REQUEST') {
          setTimeout(() => {
            port.onmessage({
              data: {
                type: 'SANITIZE_RESPONSE',
                requestId: msg.requestId,
                response: {
                  success: true,
                  data: {
                    original_text: msg.text,
                    masked_text: 'Salin: {{PERSON_1}}, {{NIK_1}}',
                    extracted_entities: [
                      { entity_type: 'PERSON', entity_value: 'Budi Santoso', start: 7, end: 19, score: 0.99 },
                      { entity_type: 'ID_NIK', entity_value: '3201234567890001', start: 21, end: 37, score: 1.0 },
                    ],
                    mapping: { '{{PERSON_1}}': 'Budi Santoso', '{{NIK_1}}': '3201234567890001' },
                    warnings: [],
                  },
                },
              },
            });
          }, 5);
        }
      };

      const sseEvents = [
        'event: delta\\ndata: {"p":"/message/content/parts/0","o":"append","v":"• Nama: "}\\n\\n',
        'event: delta\\ndata: {"v":"{{"}\\n\\n',
        'event: delta\\ndata: {"v":"PERSON"}\\n\\n',
        'event: delta\\ndata: {"v":"_1"}\\n\\n',
        'event: delta\\ndata: {"v":"}}"}\\n\\n',
        'event: delta\\ndata: {"v":"\\\\n• NIK: {{NIK"}\\n\\n',
        'event: delta\\ndata: {"v":"_1}}"}\\n\\n',
        'event: delta\\ndata: {"v":[{"p":"/message/content/parts/0","o":"append","v":" {{"}]}\\n\\n',
        'event: delta\\ndata: {"v":[{"p":"/message/content/parts/0","o":"append","v":"PERSON_1}}"},{"p":"/message/status","o":"replace","v":"finished"}]}\\n\\n',
        'event: delta\\ndata: {"o":"patch","v":[{"p":"/message/content/parts/0","o":"append","v":" {code}"}]}\\n\\n',
        'data: [DONE]\\n\\n',
      ];
      sb.__MOCK_FETCH__ = async () => new sb.Response(
        new sb.ReadableStream({
          start(c) {
            const enc = new sb.TextEncoder();
            // Also split one SSE frame mid-JSON across two byte chunks
            const joined = sseEvents.join('');
            c.enqueue(enc.encode(joined.slice(0, 80)));
            c.enqueue(enc.encode(joined.slice(80)));
            c.close();
          },
        }),
        { status: 200, headers: { 'content-type': 'text/event-stream; charset=utf-8' } }
      );

      const resp = await sb.fetch('https://chatgpt.com/backend-api/f/conversation', {
        method: 'POST',
        body: JSON.stringify({
          action: 'next',
          messages: [{ author: { role: 'user' }, content: { parts: ['Salin: Budi Santoso, 3201234567890001'] } }],
        }),
      });
      const rawOut = await resp.text();
      let assembled = '';
      for (const block of rawOut.split('\\n\\n')) {
        if (!block.trim()) continue;
        const dataLine = block.split('\\n').find(l => l.startsWith('data: '));
        if (!dataLine) continue;
        const payload = dataLine.slice(6).trim();
        if (payload === '[DONE]') continue;
        const obj = JSON.parse(payload);
        if (typeof obj.v === 'string') assembled += obj.v;
        else if (Array.isArray(obj.v) && obj.v[0] && typeof obj.v[0].v === 'string') assembled += obj.v[0].v;
      }
      console.log(JSON.stringify({ assembled, rawOutHasBracePlaceholder: /\\{\\{(?:PERSON|NIK)_1\\}\\}/.test(rawOut) }));
    """)
    assert res["rawOutHasBracePlaceholder"] is False
    assert res["assembled"] == "• Nama: Budi Santoso\n• NIK: 3201234567890001 Budi Santoso {code}"


def test_js_gemini_urlsearchparams_freq_with_parens():
    """Gemini URLSearchParams encodes spaces as '+' and '()' as %28/%29;
    extractPromptFromPayload and body rewriting must handle it cleanly."""
    res = _run_node_harness("""
      const sb = makeSandbox('gemini.google.com', 'https://gemini.google.com/app');
      const port = sb.__TEST_HELPERS__.connectPort();
      sb.__AIPS_ADAPTER__ = {
        async showPreview() { return 'send'; },
        showBlockedBanner() {},
        setStatus() {},
        filterOverlappingEntities: (e) => e,
      };
      const origPortPost = port.postMessage.bind(port);
      port.postMessage = (msg) => {
        origPortPost(msg);
        if (msg.type === 'SANITIZE_REQUEST') {
          setTimeout(() => {
            port.onmessage({
              data: {
                type: 'SANITIZE_RESPONSE',
                requestId: msg.requestId,
                response: {
                  success: true,
                  data: {
                    original_text: msg.text,
                    masked_text: 'Cek milik {{PERSON_1}}: def sapa(nama): pass',
                    extracted_entities: [{ entity_type: 'PERSON', entity_value: 'Agus Pratama', start: 10, end: 22, score: 0.99 }],
                    mapping: { '{{PERSON_1}}': 'Agus Pratama' },
                    warnings: ['CODE_FENCE'],
                  },
                },
              },
            });
          }, 5);
        }
      };

      let sentBody = '';
      sb.__MOCK_FETCH__ = async (url, init) => {
        sentBody = init && init.body ? String(init.body) : '';
        return new sb.Response('ok', { status: 200 });
      };

      const prompt = 'Cek milik Agus Pratama: def sapa(nama): pass';
      const inner = JSON.stringify([[prompt]]);
      const outer = JSON.stringify([null, inner]);
      const params = new sb.URLSearchParams({ 'f.req': outer });

      await sb.fetch('https://gemini.google.com/_/BardChatUi/data/assistant.lamda.BardFrontendService/StreamGenerate', {
        method: 'POST',
        body: params,
      });

      const decoded = decodeURIComponent(sentBody.replace(/\\+/g, ' '));
      console.log(JSON.stringify({
        leaked: sentBody.includes('Agus') || decoded.includes('Agus'),
        hasPlaceholder: decoded.includes('{{PERSON_1}}'),
        sentCount: sb.__AIPS_METRICS__.total_sent,
      }));
    """)
    assert res["leaked"] is False
    assert res["hasPlaceholder"] is True
    assert res["sentCount"] == 1


def test_js_claude_uint8array_body_and_content_block_delta_sse():
    """Claude completion fetch with Uint8Array UTF-8 JSON body + parent_message_uuid
    and Anthropic content_block_delta SSE stream split across tokens."""
    res = _run_node_harness("""
      const sb = makeSandbox('claude.ai', 'https://claude.ai/chat/111');
      sb.__AIPS_RESTORE__ = true;
      const port = sb.__TEST_HELPERS__.connectPort();
      sb.__AIPS_ADAPTER__ = {
        async showPreview() { return 'send'; },
        showBlockedBanner() {},
        setStatus() {},
        filterOverlappingEntities: (e) => e,
      };
      const origPortPost = port.postMessage.bind(port);
      port.postMessage = (msg) => {
        origPortPost(msg);
        if (msg.type === 'SANITIZE_REQUEST') {
          setTimeout(() => {
            port.onmessage({
              data: {
                type: 'SANITIZE_RESPONSE',
                requestId: msg.requestId,
                response: {
                  success: true,
                  data: {
                    original_text: msg.text,
                    masked_text: 'Nama: {{PERSON_1}}',
                    extracted_entities: [{ entity_type: 'PERSON', entity_value: 'Budi Santoso', start: 6, end: 18, score: 0.99 }],
                    mapping: { '{{PERSON_1}}': 'Budi Santoso' },
                    warnings: [],
                  },
                },
              },
            });
          }, 5);
        }
      };

      let sentBodyText = '';
      sb.__MOCK_FETCH__ = async (url, init) => {
        sentBodyText = new sb.TextDecoder().decode(init.body);
        const sse = [
          'event: content_block_delta\\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"Halo {{"}}\\n\\n',
          'event: content_block_delta\\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"PERSON"}}\\n\\n',
          'event: content_block_delta\\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"_1}}!"}}\\n\\n',
          'event: message_stop\\ndata: {"type":"message_stop"}\\n\\n',
        ].join('');
        return new sb.Response(
          new sb.ReadableStream({
            start(c) { c.enqueue(new sb.TextEncoder().encode(sse)); c.close(); },
          }),
          { status: 200, headers: { 'content-type': 'text/event-stream' } }
        );
      };

      const rawBytes = new sb.TextEncoder().encode(JSON.stringify({
        prompt: 'Nama: Budi Santoso',
        parent_message_uuid: '00000000-0000-0000-0000-000000000000',
        timezone: 'Asia/Jakarta',
        attachments: [],
      }));

      const resp = await sb.fetch('https://claude.ai/api/organizations/org1/chat_conversations/conv1/completion', {
        method: 'POST',
        body: rawBytes,
      });
      const rawOut = await resp.text();
      let assembled = '';
      for (const block of rawOut.split('\\n\\n')) {
        if (!block.trim()) continue;
        const dataLine = block.split('\\n').find(l => l.startsWith('data: '));
        if (!dataLine) continue;
        const obj = JSON.parse(dataLine.slice(6));
        if (obj.type === 'content_block_delta' && obj.delta && obj.delta.text) {
          assembled += obj.delta.text;
        }
      }
      console.log(JSON.stringify({
        leaked: sentBodyText.includes('Budi Santoso'),
        hasPlaceholder: sentBodyText.includes('{{PERSON_1}}'),
        assembled,
      }));
    """)
    assert res["leaked"] is False
    assert res["hasPlaceholder"] is True
    assert res["assembled"] == "Halo Budi Santoso!"
