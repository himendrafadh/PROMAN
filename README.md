# PROMAN — AI Privacy Shield (v1.3.0)

Zero-proxy, fail-closed browser DLP extension protecting Indonesian PII and developer secrets before prompts leave the browser to ChatGPT & Claude.

![Manifest V3](https://img.shields.io/badge/Chrome-Manifest%20V3-005224?style=flat-square)
![FastAPI](https://img.shields.io/badge/Backend-FastAPI-007A36?style=flat-square)
![ONNX Runtime](https://img.shields.io/badge/Inference-ONNX%20Runtime-0F172A?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square)
![License: MIT](https://img.shields.io/badge/License-MIT-D91E24?style=flat-square)

![PROMAN Demo](docs/assets/demo.gif)
<!-- Replace docs/assets/demo.gif with a short screen recording GIF (e.g., MASK, WARN, BLOCK, BACKEND_DOWN) or a PNG screenshot. -->

---

## 1. The Problem & Threat Model

**Shadow AI** happens when engineers, analysts, or customer-support teams paste real names, ID numbers, internal snippets, or `.env` credentials directly into cloud-based LLM chat interfaces. Once submitted over HTTPS, that data leaves the organization's trust boundary and may be logged, retained, or reviewed outside local control.

For Indonesia-facing teams, this creates direct compliance exposure under **UU PDP No. 27 Tahun 2022** (Indonesia's Personal Data Protection Law), which mandates protection of both general and specific personal data before cross-border transfer.

PROMAN enforces local client-side Data Loss Prevention (DLP) strictly inside the user's machine (`browser + MV3 extension + 127.0.0.1:8000`) through a **3-tier policy engine** and **fail-closed execution**:

| Action | Triggered By | Runtime Behavior |
| :--- | :--- | :--- |
| **`MASK`** | Indonesian & general PII: `PERSON`, `ID_NIK` (16-digit, 4 patterns), `ID_NPWP` (15/16-digit), `ID_PHONE` (`+62`/`62`/`08`), `ID_ADDRESS`, `EMAIL_ADDRESS`, `CREDIT_CARD` (Luhn checksum) | Replaced in-place via single-pass numbered anonymization (`{{PERSON_1}}`, `{{NIK_1}}`, `{{EMAIL_1}}`, etc.). Session dictionary lives only in tab RAM. |
| **`WARN`** | Code fences (`` ``` ``) and internal markers (`INTERNAL_ONLY`, `CONFIDENTIAL`, `RESTRICTED`, `PROPRIETARY`, `TOP_SECRET`) | Halts outbound fetch and displays an interactive yellow confirmation dialog (**Cancel** = 0 bytes sent; **Send** = forwards sanitized `masked_text`). |
| **`BLOCK`** | `API_KEY` / secrets (`sk-`, `AIza`, `gh[pousr]_`, `xox[bpar]-`, `AKIA`, JWT, `Bearer`), 20 `detect-secrets` plugins, plus `CUSTOM_SECRET_PATTERNS` | Unconditional hard block (`AIPS_FAIL_CLOSED: SECRET_BLOCKED`) with **0 bytes** egress. Overrides `WARN` and returns redacted values only. |

**Fail-Closed Guarantees (7 Gates):**  
If any critical check fails, the `window.fetch` / `XMLHttpRequest` wrapper aborts transmission **before** leaving the browser—never falling back to fail-open:
`BACKEND_DOWN` · `INVALID_BACKEND_RESPONSE` · `SECRET_BLOCKED` · `USER_CANCELLED` · `PROMPT_NOT_FOUND_IN_BODY` · `RESIDUE_AFTER_REWRITE` · `XHR_TRIPWIRE`.

*Out of scope:* malicious in-page scripts (XSS) capable of reading `MAIN` world memory before `document_start`.

---

## 2. Zero-Proxy Architecture

```mermaid
flowchart LR
    UI["ChatGPT / Claude Web UI"] --> MAIN["content_main.js (MAIN world / window.fetch & XHR hook)"]
    MAIN -->|"MessagePort + requestId"| ISO["content_isolated.js (ISOLATED world) & background.js (SW)"]
    ISO -->|"POST /sanitize (loopback)"| API["Local FastAPI (127.0.0.1:8000)"]

    subgraph HYBRID["Parallel Hybrid Detection Pipeline"]
        direction TB
        DET["Deterministic: ID Regex (NIK/NPWP/HP/Address), Luhn, detect-secrets (20 plugins)"]
        PROB["Probabilistic: cahya/bert-base-indonesian-NER FP32 ONNX (logit recovery tau=0.14, spaCy fallback)"]
    end

    API --> DET
    API --> PROB
    DET --> MASK["Sanitized Payload ({{PERSON_1}}, {{NIK_1}})"]
    PROB --> MASK
    MASK -->|"Trust Boundary: Intact HTTPS (No MITM Proxy, No Root CA)"| LLM["Cloud LLM Server (Untrusted Zone)"]
```

**Security boundaries in code (`main.py`):**
- **Loopback-only binding:** defaults to `PROMAN_HOST=127.0.0.1` (Docker maps host `127.0.0.1:8000:8000`).
- **Strict CORS:** explicit `chrome-extension://<ID>` whitelist via `ALLOWED_EXTENSION_IDS`, with optional `PROMAN_ALLOW_ANY_EXTENSION=true` (`^chrome-extension://[a-z]{32}$`) for unpacked reviewers. Public web origins are always rejected.
- **Header-only DoS guard & optional auth:** rejects `Content-Length > PROMAN_MAX_BODY_BYTES` (`131072` B → HTTP `413`), enforces `max_length=20000` (`422`), and supports optional constant-time `X-PROMAN-Token` auth (`PROMAN_API_TOKEN`).
- **Zero PII retention:** session mappings live solely in tab memory; `GET /audit/stats` stores only integer counts and 8-hex-char salted SHA-256 conversation hashes inside an LRU-evicted `OrderedDict` (cap `5,000`).

---

## 3. Quantitative Evaluation & PCAP Audit

All figures below are taken directly from recorded evaluation artifacts in [`reports/`](reports/) (no hand-estimated numbers):

| Metric | Measured Result | Scope / Hardware |
| :--- | :--- | :--- |
| **Physical Packet Leak (`tcpdump`, `enp5s0`)** | **`0.00%`** (`0/76` PII leaked; `5/5` API keys blocked, `0 bytes` egress) | 50 synthetic multi-entity prompts, deep substring PCAP inspection |
| **Structured Entities Safe Rate** | **`98.75%`** (`711/720`) | `structured_realistic_500.jsonl` (remaining 9 leaks are non-official NPWP `2-3-3-1-3-4`) |
| **Structured Recall (Non-Block)** | **`97.71%`** (`469/480`) | `structured_realistic_500.jsonl` |
| **Browser E2E Pass Rate** | **`400/400`** (`100.00%`) | Positive non-secret prompts via MV3 extension |
| **Indonesian `PERSON` NER (IndoBERT ONNX)** | Partial Recall **`94.11%`** (`N = 492`) · Partial Precision **`93.35%`** (`N = 496`) | `SYNTH-TEST-3` (independent seed `2027`) |
| **Real-Time Latency (1,000 chars)** | Median **`100.01 ms`** · P95 **`130.98 ms`** | AMD Ryzen 5 3500 (6C/6T), sequential `n = 100` |
| **Backend Latency (IndoBERT ONNX 6-thread)** | `31.6 / 45.2 ms` (@ 100 chars) · `57.0 / 85.2 ms` (@ 500 chars) · `107.0 / 174.5 ms` (@ 1,000 chars) | Median / P95 on AMD Ryzen 5 3500 (spaCy fallback: `1.9–14.0 ms`) |
| **Load Test (Locust)** | **`0%`** failure rate · **`58.04 req/s`** | `25` concurrent clients, `60 s` duration |

*Reproducibility:* full breakdowns live in [`reports/final_numbers_for_report.md`](reports/final_numbers_for_report.md) and [`reports/final_indicator_table.md`](reports/final_indicator_table.md).

---

## 4. Design Decisions & Trade-Offs

- **Zero-Proxy (`window.fetch` / XHR interception) over MITM Proxy / Root CA:**  
  Local TLS-terminating proxies (e.g., `mitmproxy`) require installing a custom Root CA, break certificate pinning, and increase operational attack surface. Intercepting inside the MV3 `MAIN` world at `document_start` preserves native browser HTTPS end-to-end and isolates privileged `chrome.*` APIs in `ISOLATED` world behind a private `MessagePort`.
- **Auto-unmasking disabled by default (`aips_restore = false`):**  
  Automatically replacing placeholders back into live ChatGPT/Claude DOM nodes risks re-exposing original PII to third-party page scripts, telemetry observers, or fragile streaming DOM updates. In `v1.3.0`, the restoration UI is hidden and disabled by default so the security guarantee focuses strictly on zero outbound leakage.
- **Deterministic secret filtering over high-entropy heuristics:**  
  Generic Base64/Hex entropy detectors and `KeywordDetector` produced a `51.43%` false-positive rate on benign text during offline auditing. Because `API_KEY` triggers a hard `BLOCK`, PROMAN explicitly loads 20 vendor-specific `detect-secrets` plugins instead.
- **Known Limitations:**
  - Active support covers **ChatGPT** and **Claude**; **Google Gemini** (XHR / `f.req`) and **DeepSeek** are on the roadmap.
  - Indonesian NIK has no official mathematical checksum (unlike Luhn for credit cards), so the 16-digit validator errs on the conservative side (may mask non-NIK 16-digit decoys).
  - Non-official NPWP pattern `2-3-3-1-3-4`, spelled-out numbers, and addresses lacking standard prefixes (`Jl.`, `Jalan`, `Gg.`, `Gang`, `Blok`) are not yet fully covered.

---

## 5. Quick Start (Docker & Manual)

### Option A — Docker Compose (Recommended for Reviewers)

> **Note:** Docker runs only the local **FastAPI backend** (`127.0.0.1:8000`). The Chrome/Edge MV3 extension is still loaded manually via **Load unpacked** (see below).

```bash
git clone https://github.com/himendrafadh/PROMAN.git
cd PROMAN
docker compose up --build
```

The container uses `requirements-docker.txt` (lean runtime with **CPU-only PyTorch**, `onnx`, and `onnxruntime`), runs as a non-root user (`proman`), persists model caches in named volumes (`proman_hf_cache`, `proman_onnx_models`), and publishes strictly on `127.0.0.1:8000`. Environment variables can be overridden via a `.env` file or shell exports (Compose reads `.env` automatically for `${VAR:-default}` substitution).

On first boot, the backend falls back to PyTorch until the FP32 ONNX graph is exported into the persistent volume (no manual `pip install` needed):

```bash
docker compose exec proman-backend python eval/ner_diagnosis/export_onnx.py
docker compose restart
```

### Option B — Local Python (Non-Docker)

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m spacy download xx_ent_wiki_sm
Copy-Item .env.example .env

# Optional: export ONNX FP32 model for faster CPU inference (otherwise PyTorch is used)
pip install onnx
python eval/ner_diagnosis/export_onnx.py

python main.py
```

**Linux / macOS / Git Bash:**
```bash
bash setup.sh          # or: make setup
# Optional: make export-onnx
.venv/bin/python main.py   # or: make run
```

Verify backend health at `http://127.0.0.1:8000/health` (expected: `{"status":"ok","engine":"onnx"}` or `"torch"`/`"spacy"`).

### Load the Browser Extension (Chrome / Edge)

1. Open `chrome://extensions` or `edge://extensions` and enable **Developer mode**.
2. Click **Load unpacked** and select the **`extension/`** directory.
3. Copy the generated Extension **ID** and set `ALLOWED_EXTENSION_IDS=<your-id>` in `.env` (or set `PROMAN_ALLOW_ANY_EXTENSION=true`), then restart the backend.
4. Open `https://chatgpt.com` or `https://claude.ai` and verify the popup reports the backend online.

### Quick Verification (Smoke Test & Manual Checks)

Run the automated backend smoke & security tests:
```bash
pytest tests/test_security_smoke.py tests/test_privacy_static.py -v
```

Manual checks with DevTools (**Network → Fetch/XHR** open):
- **`MASK`:** Send `Tolong buat surat untuk Budi Santoso, NIK 3273011406910003, HP 081234567890, email budi.santoso@contoh.id.` → Outgoing payload contains `{{PERSON_1}}`, `{{NIK_1}}`, `{{PHONE_1}}`, `{{EMAIL_1}}` with zero raw values.
- **`BLOCK`:** Send a dummy key formatted like `sk-TEST1234567890abcdef1234567890` → Aborted immediately as `AIPS_FAIL_CLOSED: SECRET_BLOCKED` (`0` new network requests).
- **`BACKEND_DOWN`:** Stop the backend (`Ctrl+C` or `docker compose down`) and send any prompt → Aborted fail-closed as `AIPS_FAIL_CLOSED: BACKEND_DOWN`.

---

## 6. Roadmap (v1.4) & Authors

### Planned for v1.4
- **INT8 ONNX quantization** to reduce model footprint (~420 MB FP32 → ~110 MB) and cold-start time.
- **Opt-in local "Copy with Original Values" side-panel** to restore placeholders outside the LLM DOM without re-exposing PII to page scripts.
- **Custom keyword & policy settings UI** directly in the extension popup.
- **Platform adapters** for **Google Gemini (XHR)** and **DeepSeek**.

### Authors
- **Himendra Fadhil Gunawan**
- **Muhammad Raihan Nugraha**

Licensed under the [MIT License](LICENSE).
