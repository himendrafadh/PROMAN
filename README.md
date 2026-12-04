<div align="center">

# 🛡️ PROMAN · AI Privacy Shield

### Ready with PROMAN: Safe Prompts, Zero Worry!

Screening of personal data and credentials in AI prompts, **100% local**, real-time, with no external proxy.

![Version](https://img.shields.io/badge/version-1.3.0-007A36?style=for-the-badge)
![Manifest](https://img.shields.io/badge/Chrome-Manifest%20V3-005224?style=for-the-badge)
![Fail-closed](https://img.shields.io/badge/mode-FAIL--CLOSED-D91E24?style=for-the-badge)
![Local](https://img.shields.io/badge/data-100%25%20LOCAL-007A36?style=for-the-badge)

**Group 2 · 4C-TNK · D4 Telecommunication Engineering · Politeknik Negeri Bandung**
*Data & Network Security* course

</div>

---

## 📌 Overview

Users often paste names, national ID numbers (NIK), tax IDs (NPWP), phone numbers, emails, and even API keys straight into cloud-based AI chat boxes. **AI Privacy Shield** (product codename **PROMAN**) intercepts the prompt in the browser, masks sensitive data through a local FastAPI backend, and only sends the sanitized text to the AI provider.

| | |
| :--- | :--- |
| **No proxy, no Root CA** | No mitmproxy, VM, or intermediary server. All processing happens on the user's computer. |
| **Dual-world MV3** | `MAIN` + `ISOLATED` + Service Worker, with minimal permissions (`storage`). |
| **Fail-closed** | If the filter fails, sending is blocked. Original data never slips through. |

---

## 🧭 Architecture

```text
Browser (ChatGPT / Claude)
   │  original prompt
   ▼
content_main.js  (MAIN world)  ── intercepts window.fetch / XMLHttpRequest
   │  MessagePort + requestId
   ▼
content_isolated.js  (ISOLATED world)
   │  chrome.runtime
   ▼
background.js  (Service Worker)
   │  POST http://127.0.0.1:8000/sanitize
   ▼
Local FastAPI ── Presidio + Indonesian recognizers + IndoBERT NER (ONNX)
   │  masked_text
   ▼
Anonymized prompt ──► AI server (Untrusted Zone)
```

**Trust boundary:** the browser, the extension, and FastAPI at `127.0.0.1:8000` form the *Trusted Zone*. The AI provider's cloud servers are the *Untrusted Zone*.

---

## 🔍 Detection Engine

| Entity | Method |
| :--- | :--- |
| `PERSON` | IndoBERT NER (`cahya/bert-base-indonesian-NER`) via ONNX Runtime, with a common-word filter and name recovery (threshold 0.14). Falls back to spaCy `xx_ent_wiki_sm`. |
| `EMAIL_ADDRESS` | Built-in Presidio recognizer. |
| `ID_NIK` | 4 regex patterns, 16-digit validation. |
| `ID_NPWP` | 15- and 16-digit formats, disambiguated by context. |
| `ID_PHONE` | `+62` / `62` / `08`. |
| `ID_ADDRESS` | Prefixes `Jl.`, `Jalan`, `Gg.`, `Gang`, `Blok`. |
| `CREDIT_CARD` | Regex + Luhn checksum. |
| `API_KEY` | Regex (`sk-`, `AIza`, `ghp_`, `xoxb-`, `AKIA`, JWT, `Bearer`) + 20 `detect-secrets` plugins + custom `CUSTOM_SECRET_PATTERNS`. |

### 3-Tier Policy

| Action | Behavior |
| :---: | :--- |
| 🟢 **MASK** | PII is replaced by numbered placeholders, e.g. `{{PERSON_1}}`, `{{NIK_1}}`, `{{EMAIL_1}}`. |
| 🟡 **WARN** | Code blocks (` ``` `) or internal-document keywords open a **Send / Cancel** dialog. |
| 🔴 **BLOCK** | API keys and credentials are stopped outright as `SECRET_BLOCKED`. |

Example transformation:

```text
Before: Write a letter for Budi Santoso, NIK 3273011406910003, phone 081234567890.
After : Write a letter for {{PERSON_1}}, NIK {{NIK_1}}, phone {{PHONE_1}}.
```

### Fail-Closed Gates

| Code | Trigger |
| :--- | :--- |
| `BACKEND_DOWN` | The local backend does not respond. |
| `SECRET_BLOCKED` | An API key or credential is detected. |
| `USER_CANCELLED` | The user clicks **Cancel** in the Warn dialog. |
| `RESIDUE_AFTER_REWRITE` | PII fragments remain after the payload is rewritten. |

Other codes also in use: `INVALID_BACKEND_RESPONSE`, `PROMPT_NOT_FOUND_IN_BODY`, `XHR_TRIPWIRE`.

---

## 📊 Evaluation Results

| Metric | Result |
| :--- | :--- |
| Physical packet leakage (`tcpdump`, `enp5s0`) | **0.00%** (0/76 entities), 5/5 API-key prompts blocked |
| Structured entities not leaked | **98.75%** (711/720) |
| Browser E2E tests | **400/400** succeeded |
| `PERSON` recall (N = 492) | **94.11%** partial, precision 93.35%, leakage 6.30% |
| Backend latency, 1,000 characters | median **100.01 ms**, p95 130.98 ms |
| Locust load, 25 clients | **0%** failures (0/3,431) |

These figures come from the files in [`reports/`](reports/), mainly [`final_numbers_for_report.md`](reports/final_numbers_for_report.md) and [`final_indicator_table.md`](reports/final_indicator_table.md).

> **Honest note:** the 9 full leaks come from a non-official NPWP format with the `2-3-3-1-3-4` pattern. Spelled-out numbers and addresses without a standard prefix are not yet covered. Manual tests on the real ChatGPT and Gemini sites (K8/S8) have not all been run.

---

## 🚀 Getting Started

### Prerequisites

- Python 3.10+ (tested on 3.12)
- Google Chrome or Microsoft Edge
- Git

### 1. Local backend

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
pip install onnx
python -m spacy download xx_ent_wiki_sm

# Build the ONNX model (*.onnx files are not stored in the repository)
python eval/ner_diagnosis/export_onnx.py

uvicorn main:app --host 127.0.0.1 --port 8000
```

Check: `http://127.0.0.1:8000/health` should return `{"status":"ok","engine":"onnx"}`. Swagger docs are at `/docs`.

> If the ONNX model has not been built, the backend automatically uses PyTorch.

### 2. Load the extension

1. Open `chrome://extensions` or `edge://extensions`.
2. Enable **Developer mode**.
3. Click **Load unpacked** and select the `extension/` folder.
4. Copy the extension **ID**. If it differs from the default, set it before running `uvicorn`:

```powershell
$env:ALLOWED_EXTENSION_IDS="<your-extension-id>"
```

5. Open `https://chatgpt.com` or `https://claude.ai`, click the extension icon, and make sure **Protect prompt** is on.

### 3. Demo scenarios

| # | Scenario | Expected result |
| :-: | :--- | :--- |
| 1 | Safe prompt, no PII | Passed through unchanged. |
| 2 | Prompt with name, NIK, email, phone | Sent as `{{PERSON_1}}`, `{{NIK_1}}`, and so on. |
| 3 | Prompt with a code block or the word `INTERNAL_ONLY` | **Warn** dialog appears. |
| 4 | Prompt with an API key | Blocked as `SECRET_BLOCKED`, no outgoing request. |
| 5 | Stop the backend, then send a prompt | Blocked as `BACKEND_DOWN`. |

Verify in **DevTools → Network** (Fetch/XHR filter) that the outgoing payload contains no original data.

---

## ⚙️ Configuration

All values are read from backend environment variables (`main.py`).

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `ALLOWED_EXTENSION_IDS` | Bundled extension ID | Extension IDs allowed by CORS (comma-separated). |
| `INFERENCE_BACKEND` | `onnx` | `onnx` or `pytorch`. |
| `ONNX_INTRA_OP_THREADS` | `8` | Number of ONNX Runtime threads. |
| `NER_ENGINE` | `indobert` | `spacy` forces spaCy with no fallback. |
| `ENABLE_DETECT_SECRETS` | `true` | Enable or disable the `detect-secrets` plugins. |
| `CUSTOM_SECRET_PATTERNS` | empty | Extra secret regexes (JSON list or comma-separated). |
| `POLICY_<ENTITY>` | `mask` (`API_KEY`: `block`) | Per-entity action: `mask`, `warn`, `block`. |

---

## 🔐 Security & Privacy

- **Strict CORS:** only `chrome-extension://<authorized ID>`, with Private Network Access support.
- **The placeholder map lives only in tab RAM.** It is never written to disk and disappears when the page reloads.
- **PII-free audit log:** `GET /audit/stats` contains only entity types and counts, with hashed conversation IDs.
- **Debug mode** (optional, in the popup) only prints numbers and block-reason codes to the Console, never prompt text.
- **Threat-model limit:** malicious page scripts (XSS) reading `MAIN` world memory are out of scope.

---

## 🧪 Testing

```powershell
pip install -r requirements-ext.txt
playwright install chromium

pytest tests/ -v
```

| File | Focus |
| :--- | :--- |
| `tests/test_extension*.py`, `test_alignment.py` | Playwright E2E: interception, Warn, fail-closed, multi-turn. |
| `tests/test_bugfix_regressions.py` | Backend regressions and a Node harness for the extension. |
| `tests/test_audit_concurrency.py` | Audit concurrency and `max_length` validation. |
| `tests/test_privacy_static.py` | Static audit for zero PII leakage in logs. |
| `eval/ner_diagnosis/` | Evaluation, tuning, and benchmark scripts. |
| `scripts/` | Latency benchmarks, Locust, PCAP inspection, report-number verification. |

---

## 🗂️ Repository Structure

```text
AI Prompt Security/
├── main.py                    # FastAPI backend
├── person_postprocessing.py   # PERSON result cleanup
├── prompt_segmentation.py     # Long-prompt segmentation (>500 characters)
├── extension/                 # Chrome MV3 extension
│   ├── manifest.json
│   ├── background.js
│   ├── content_main.js
│   ├── content_isolated.js
│   ├── ui/                    # Warn dialog
│   └── popup/
├── tests/                     # Automated tests
├── eval/ner_diagnosis/        # Evaluation and ONNX conversion
├── scripts/                   # Benchmarks and audits
├── reports/                   # Measurement results
└── docs/                      # Guides and UI contract
```

---

## 🚧 Limitations & Future Work

- **Validated sites:** ChatGPT and Claude. Gemini and other platforms (DeepSeek, Copilot, Perplexity) are still in the future-work stage.
- **Response restoration** (putting placeholders back to the original values on screen) is disabled by default (`aips_restore = false`) to stay stable against DOM changes from AI providers.
- The 16-digit filter is conservative because NIK has no checksum.
- Planned: a spelled-number converter, non-prefixed address patterns, and fewer false positives on informal greetings.

---

*Developed for academic purposes.*
