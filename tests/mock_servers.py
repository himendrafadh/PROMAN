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
