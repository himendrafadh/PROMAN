"""Mock Infrastructure for Browser Extension Testing.

1. Mock Chat Page Server (port 8080):
   Serves a chat UI mimicking ProseMirror editor, send button, and response area.
2. Mock AI Server (port 8001):
   Receives AI chat requests, logs request bodies, and responds with SSE streaming
   in 'reflect' or 'nakal' modes.
"""

from __future__ import annotations

import asyncio
import json
import re
import urllib.parse
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

# =============================================================================
# 1. Mock Chat Web Server (Port 8080)
# =============================================================================
chat_app = FastAPI(title="Mock Chat Page")

chat_app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

MOCK_CHAT_HTML = """<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="UTF-8">
  <title>Mock AI Chat Platform</title>
  <style>
    body { font-family: sans-serif; margin: 20px; }
    #prompt-input { border: 1px solid #999; border-radius: 4px; padding: 12px; min-height: 60px; outline: none; }
    #prompt-input:focus { border-color: #3b82f6; }
    #send-btn, #send-gemini-btn { margin-top: 10px; padding: 8px 16px; cursor: pointer; }
    #status-indicator { margin: 10px 0; color: #555; font-size: 0.9em; }
    #response-area { border: 1px solid #ccc; background: #fafafa; border-radius: 4px; margin-top: 10px; padding: 12px; min-height: 100px; white-space: pre-wrap; }
  </style>
</head>
<body>
  <h2>Mock AI Chat (ProseMirror Interface)</h2>
  
  <div id="prompt-input"
       class="ProseMirror"
       contenteditable="true"
       data-testid="chat-editor"
       placeholder="Ketik prompt di sini..."></div>
       
  <div>
    <button id="send-btn" data-testid="send-button">Kirim (Standard JSON)</button>
    <button id="send-gemini-btn" data-testid="send-gemini-button">Kirim (Gemini Form)</button>
  </div>
  
  <div id="status-indicator" data-testid="status-indicator">Siap</div>
  <div id="response-area" data-testid="response-area"></div>

  <script>
    const promptInput = document.getElementById("prompt-input");
    const sendBtn = document.getElementById("send-btn");
    const sendGeminiBtn = document.getElementById("send-gemini-btn");
    const responseArea = document.getElementById("response-area");
    const statusIndicator = document.getElementById("status-indicator");

    async function sendStandard() {
      const text = promptInput.innerText;
      if (!text || !text.trim()) return;
      statusIndicator.innerText = "Mengirim...";

      try {
        const resp = await fetch("http://127.0.0.1:8001/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: text })
        });

        if (!resp.ok) {
          statusIndicator.innerText = "Error HTTP: " + resp.status;
          return;
        }

        statusIndicator.innerText = "Menerima respons...";
        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let reply = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          reply += decoder.decode(value, { stream: true });
          responseArea.innerText = reply;
        }

        statusIndicator.innerText = "Selesai";
        promptInput.innerText = "";
      } catch (err) {
        statusIndicator.innerText = "Terblokir atau Gagal: " + err.message;
      }
    }

    async function sendGeminiStyle() {
      const text = promptInput.innerText;
      if (!text || !text.trim()) return;
      statusIndicator.innerText = "Mengirim via Gemini Form...";

      try {
        // Nested JSON serialized in form URL encoded: f.req=[null, "[[\\\"prompt\\\"]]"]
        const innerJson = JSON.stringify([[text]]);
        const outerJson = JSON.stringify([null, innerJson]);
        const formBody = "f.req=" + encodeURIComponent(outerJson);

        const resp = await fetch("http://127.0.0.1:8001/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/x-www-form-urlencoded" },
          body: formBody
        });

        if (!resp.ok) {
          statusIndicator.innerText = "Error HTTP: " + resp.status;
          return;
        }

        statusIndicator.innerText = "Menerima respons...";
        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let reply = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          reply += decoder.decode(value, { stream: true });
          responseArea.innerText = reply;
        }

        statusIndicator.innerText = "Selesai";
        promptInput.innerText = "";
      } catch (err) {
        statusIndicator.innerText = "Terblokir atau Gagal: " + err.message;
      }
    }

    sendBtn.addEventListener("click", sendStandard);
    sendGeminiBtn.addEventListener("click", sendGeminiStyle);
    promptInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendStandard();
      }
    });
  </script>
</body>
</html>
"""

@chat_app.get("/", response_class=HTMLResponse)
@chat_app.get("/index.html", response_class=HTMLResponse)
async def get_index():
    return MOCK_CHAT_HTML


MOCK_CHATGPT_HTML = """<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="UTF-8">
  <title>ChatGPT Mock Interface</title>
  <style>
    body { font-family: sans-serif; margin: 20px; }
    .composer-form { margin-bottom: 20px; }
    #prompt-textarea { width: 100%; min-height: 80px; padding: 10px; font-size: 14px; box-sizing: border-box; }
    #send-button { margin-top: 8px; padding: 8px 16px; cursor: pointer; }
    .writing-card { border: 2px dashed #4f46e5; background: #f5f3ff; border-radius: 6px; padding: 14px; margin-top: 15px; min-height: 50px; }
    #response-area { border: 1px solid #ccc; background: #fafafa; border-radius: 4px; margin-top: 15px; padding: 12px; min-height: 60px; white-space: pre-wrap; }
    #status-indicator { margin: 10px 0; font-weight: bold; color: #444; }
  </style>
</head>
<body>
  <h2>Mock ChatGPT Workspace</h2>
  
  <form id="composer-form" class="composer-form" onsubmit="event.preventDefault();">
    <textarea id="prompt-textarea" placeholder="Send a message..." data-testid="chatgpt-prompt"></textarea>
    <div>
      <button id="send-button" data-testid="chatgpt-send">Send</button>
    </div>
  </form>

  <div id="status-indicator" data-testid="status-indicator">Ready</div>

  <h3>Writing Blocks (Artifact Card)</h3>
  <div class="writing-card ProseMirror" contenteditable="true" id="writing-card-area" data-testid="writing-card">
    [Writing card initially empty]
  </div>

  <h3>Chat Response Stream</h3>
  <div id="response-area" data-testid="response-area"></div>

  <script>
    const promptInput = document.getElementById("prompt-textarea");
    const sendBtn = document.getElementById("send-button");
    const writingCard = document.getElementById("writing-card-area");
    const responseArea = document.getElementById("response-area");
    const statusIndicator = document.getElementById("status-indicator");

    window.__LAST_RESULT__ = null;

    async function executeTurn(opts = {}) {
      const text = opts.text !== undefined ? opts.text : promptInput.value;
      statusIndicator.innerText = "Processing...";
      window.__LAST_RESULT__ = { status: "pending", error: null, body: "" };

      if (opts.clearBeforeFetch) {
        promptInput.value = "";
        promptInput.dispatchEvent(new Event("input", { bubbles: true }));
      }

      const payload = {
        action: "next",
        messages: [
          {
            id: "msg-" + Math.random().toString(36).slice(2, 9),
            author: { role: "user" },
            content: { content_type: "text", parts: [text] }
          }
        ],
        conversation_id: opts.conversationId || undefined,
        parent_message_id: opts.parentMessageId || "client-created-root",
        model: "gpt-4o"
      };

      const url = "http://127.0.0.1:8001/backend-api/conversation" + (opts.mode ? "?mode=" + opts.mode : "");
      let resp;
      try {
        if (opts.useRequestObject) {
          const req = new Request(url, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
          });
          resp = await window.fetch(req);
        } else {
          resp = await window.fetch(url, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
          });
        }

        if (!resp.ok) {
          statusIndicator.innerText = "HTTP Error: " + resp.status;
          window.__LAST_RESULT__ = { status: resp.status, error: "HTTP_" + resp.status, blocked: false, body: "" };
          return window.__LAST_RESULT__;
        }

        statusIndicator.innerText = "Streaming...";
        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let fullText = "";
        let sseBuffer = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          const chunkStr = decoder.decode(value, { stream: true });
          fullText += chunkStr;
          sseBuffer += chunkStr;

          // Parse SSE lines
          const lines = sseBuffer.split("\\n\\n");
          sseBuffer = lines.pop();

          for (const block of lines) {
            if (!block.trim()) continue;
            let currentEvent = "message";
            let currentData = "";
            for (const line of block.split("\\n")) {
              if (line.startsWith("event: ")) {
                currentEvent = line.slice(7).trim();
              } else if (line.startsWith("data: ")) {
                currentData = line.slice(6);
              }
            }

            if (currentEvent === "delta" && currentData) {
              try {
                const parsed = JSON.parse(currentData);
                if (parsed.v) {
                  responseArea.innerText += parsed.v;
                }
              } catch (e) {
                console.error("SSE JSON Parse error:", e);
              }
            } else if (currentEvent === "writing_blocks" && currentData) {
              try {
                const parsed = JSON.parse(currentData);
                if (parsed.blocks && parsed.blocks[0]) {
                  writingCard.innerText = parsed.blocks[0].content;
                }
              } catch (e) {
                console.error("Writing blocks parse error:", e);
              }
            }
          }
        }

        statusIndicator.innerText = "Completed";
        window.__LAST_RESULT__ = { status: resp.status, error: null, blocked: false, body: fullText };
        return window.__LAST_RESULT__;
      } catch (err) {
        statusIndicator.innerText = "Blocked or Failed: " + err.message;
        window.__LAST_RESULT__ = { status: 0, error: err.message, blocked: true, body: "" };
        return window.__LAST_RESULT__;
      }
    }

    sendBtn.addEventListener("click", () => {
      executeTurn({ clearBeforeFetch: false });
    });
  </script>
</body>
</html>
"""

@chat_app.get("/chatgpt", response_class=HTMLResponse)
@chat_app.get("/c/{conv_id}", response_class=HTMLResponse)
async def get_chatgpt_page(conv_id: str = ""):
    return MOCK_CHATGPT_HTML


# =============================================================================
# 2. Mock AI Server (Port 8001)
# =============================================================================
ai_app = FastAPI(title="Mock AI Server")

ai_app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global test state in memory
RECORDED_REQUESTS: list[dict] = []
CURRENT_MODE: str = "reflect"  # "reflect" or "nakal"


def alter_for_nakal_mode(text: str) -> list[str]:
    """Alters placeholders to simulate "nakal" AI behavior:
    1. Lowercase: {{person_1}}
    2. Spaces: {{ person_1 }} or {{  PERSON_1  }}
    3. Split placeholder across chunk boundaries: ["Halo {{PER", "SON_1}}!"]
    """
    chunks = []
    # Find all placeholders
    ph_pattern = re.compile(r"\{\{([A-Za-z_]+_[0-9]+)\}\}")
    
    last_end = 0
    variant_toggle = 0
    for match in ph_pattern.finditer(text):
        start, end = match.span()
        prefix = text[last_end:start]
        ph_inner = match.group(1)
        
        variant_toggle += 1
        if variant_toggle % 3 == 1:
            # Variant 1: lowercase
            altered_ph = f"{{{{{ph_inner.lower()}}}}}"
            chunks.append(prefix + altered_ph[: len(altered_ph) // 2])
            chunks.append(altered_ph[len(altered_ph) // 2 :])
        elif variant_toggle % 3 == 2:
            # Variant 2: whitespace inside braces
            altered_ph = f"{{{{  {ph_inner}  }}}}"
            chunks.append(prefix)
            # Split placeholder right in the middle
            half = len(altered_ph) // 2
            chunks.append(altered_ph[:half])
            chunks.append(altered_ph[half:])
        else:
            # Variant 3: lowercase with spaces and boundary split
            altered_ph = f"{{{{ {ph_inner.lower()} }}}}"
            chunks.append(prefix)
            chunks.append(altered_ph[:4])
            chunks.append(altered_ph[4:])
            
        last_end = end

    if last_end < len(text):
        chunks.append(text[last_end:])

    if not chunks:
        chunks = [text]

    return [c for c in chunks if c]


@ai_app.post("/api/chat")
async def chat_endpoint(request: Request):
    raw_body = await request.body()
    body_str = raw_body.decode("utf-8", errors="replace")
    
    # Record incoming request body for test audit
    RECORDED_REQUESTS.append({
        "headers": dict(request.headers),
        "body": body_str,
        "content_type": request.headers.get("content-type", "")
    })

    # Extract prompt message
    message_text = ""
    ct = request.headers.get("content-type", "")
    if "application/json" in ct:
        try:
            data = json.loads(body_str)
            message_text = data.get("message", "")
        except Exception:
            message_text = body_str
    elif "application/x-www-form-urlencoded" in ct:
        try:
            parsed = urllib.parse.parse_qs(body_str)
            req_field = parsed.get("f.req", [""])[0]
            outer = json.loads(req_field)
            inner = json.loads(outer[1])
            message_text = inner[0][0]
        except Exception:
            message_text = body_str
    else:
        message_text = body_str

    async def stream_generator():
        global CURRENT_MODE
        if CURRENT_MODE == "reflect":
            # Echo prompt in 3 simple streaming chunks
            total_len = len(message_text)
            c1 = total_len // 3
            c2 = (2 * total_len) // 3
            chunks = [message_text[:c1], message_text[c1:c2], message_text[c2:]]
            for ch in chunks:
                if ch:
                    yield ch.encode("utf-8")
                    await asyncio.sleep(0.01)
        else:
            # Mode "nakal": mutate placeholders and split across chunk boundaries
            nakal_chunks = alter_for_nakal_mode(message_text)
            for ch in nakal_chunks:
                yield ch.encode("utf-8")
                await asyncio.sleep(0.01)

    return StreamingResponse(stream_generator(), media_type="text/plain")


@ai_app.post("/backend-api/conversation")
async def chatgpt_conversation_endpoint(request: Request, mode: str = "standard"):
    raw_body = await request.body()
    body_str = raw_body.decode("utf-8", errors="replace")

    RECORDED_REQUESTS.append({
        "headers": dict(request.headers),
        "body": body_str,
        "content_type": request.headers.get("content-type", ""),
        "url": str(request.url),
    })

    if mode == "sse_delta":
        async def sse_delta_generator():
            # Event 1: partial placeholder {{PER
            yield b'event: delta\ndata: {"p": "/message/content/parts/0", "o": "append", "v": "Draft data: Halo {{PER"}\n\n'
            await asyncio.sleep(0.01)
            # Event 2: complete PERSON_1 and partial EMAIL_1
            yield b'event: delta\ndata: {"p": "/message/content/parts/0", "o": "append", "v": "SON_1}}, email Anda {{EMA"}\n\n'
            await asyncio.sleep(0.01)
            # Event 3: complete EMAIL_1 and partial NIK_1
            yield b'event: delta\ndata: {"p": "/message/content/parts/0", "o": "append", "v": "IL_1}} dan NIK {{N"}\n\n'
            await asyncio.sleep(0.01)
            # Event 4: complete NIK_1
            yield b'event: delta\ndata: {"p": "/message/content/parts/0", "o": "append", "v": "IK_1}} sudah tercatat."}\n\n'
            await asyncio.sleep(0.01)
            # Event 5: writing_blocks with contenteditable ProseMirror target
            yield b'event: writing_blocks\ndata: {"blocks": [{"type": "text", "content": "Dokumen resmi: {{PERSON_1}} - {{EMAIL_1}} - {{NIK_1}}"}]}\n\n'
            await asyncio.sleep(0.01)
            # Event 6: message_stream_complete
            yield b'event: message_stream_complete\ndata: {}\n\n'
            yield b'data: [DONE]\n\n'

        return StreamingResponse(sse_delta_generator(), media_type="text/event-stream")
    else:
        # Standard echo
        try:
            data = json.loads(body_str)
            parts = data.get("messages", [{}])[-1].get("content", {}).get("parts", [""])
            prompt_text = parts[0] if parts else ""
        except Exception:
            prompt_text = body_str

        async def sse_echo_generator():
            yield f'event: delta\ndata: {{"p": "/message/content/parts/0", "o": "append", "v": "Diterima: {prompt_text}"}}\n\n'.encode("utf-8")
            yield b'data: [DONE]\n\n'

        return StreamingResponse(sse_echo_generator(), media_type="text/event-stream")


@ai_app.get("/api/requests")
async def get_requests():
    return JSONResponse(RECORDED_REQUESTS)


@ai_app.post("/api/reset")
async def reset_requests():
    global RECORDED_REQUESTS
    RECORDED_REQUESTS = []
    return JSONResponse({"status": "reset"})


@ai_app.post("/api/mode")
async def set_mode(mode: str):
    global CURRENT_MODE
    CURRENT_MODE = mode
    return JSONResponse({"status": "ok", "mode": CURRENT_MODE})


@ai_app.get("/api/health")
async def health_check():
    return JSONResponse({"status": "ok"})
