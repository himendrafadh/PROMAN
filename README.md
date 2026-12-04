<div align="center">

# 🛡️ PROMAN · AI Privacy Shield

### Sedia PROMAN, Prompt Aman, Tanpa Cemas!

Penyaringan data pribadi dan kredensial pada prompt AI, **100% lokal**, real-time, tanpa proxy eksternal.

![Versi](https://img.shields.io/badge/versi-1.3.0-007A36?style=for-the-badge)
![Manifest](https://img.shields.io/badge/Chrome-Manifest%20V3-005224?style=for-the-badge)
![Fail-closed](https://img.shields.io/badge/mode-FAIL--CLOSED-D91E24?style=for-the-badge)
![Lokal](https://img.shields.io/badge/data-100%25%20LOKAL-007A36?style=for-the-badge)

**Kelompok 2 · 4C-TNK · D4 Teknik Telekomunikasi · Politeknik Negeri Bandung**
Mata kuliah *Data & Network Security*

</div>

---

## 📌 Gambaran Singkat

Pengguna sering menempel nama, NIK, NPWP, nomor HP, email, hingga API key langsung ke kolom chat AI berbasis cloud. **AI Privacy Shield** (kode produk **PROMAN**) mencegat prompt di browser, menyamarkan data sensitif lewat backend FastAPI lokal, lalu hanya mengirim teks yang sudah aman ke penyedia AI.

| | |
| :--- | :--- |
| **Tanpa proxy & Root CA** | Tidak memakai mitmproxy, VM, atau server perantara. Semua pemrosesan terjadi di komputer pengguna. |
| **Dual-world MV3** | `MAIN` + `ISOLATED` + Service Worker, dengan izin minimal (`storage`). |
| **Fail-closed** | Jika filter gagal, pengiriman diblokir. Data asli tidak pernah lolos. |

---

## 🧭 Arsitektur

```text
Browser (ChatGPT / Claude)
   │  prompt asli
   ▼
content_main.js  (MAIN world)  ── mencegat window.fetch / XMLHttpRequest
   │  MessagePort + requestId
   ▼
content_isolated.js  (ISOLATED world)
   │  chrome.runtime
   ▼
background.js  (Service Worker)
   │  POST http://127.0.0.1:8000/sanitize
   ▼
FastAPI lokal ── Presidio + recognizer Indonesia + IndoBERT NER (ONNX)
   │  masked_text
   ▼
Prompt teranonimkan ──► Server AI (Untrusted Zone)
```

**Trust boundary:** browser + ekstensi + FastAPI `127.0.0.1:8000` adalah *Trusted Zone*. Server cloud AI adalah *Untrusted Zone*.

---

## 🔍 Mesin Deteksi

| Entitas | Metode |
| :--- | :--- |
| `PERSON` | IndoBERT NER (`cahya/bert-base-indonesian-NER`) via ONNX Runtime, dengan filter kata umum dan pemulihan nama (ambang 0,14). Fallback ke spaCy `xx_ent_wiki_sm`. |
| `EMAIL_ADDRESS` | Recognizer bawaan Presidio. |
| `ID_NIK` | Regex 4 pola, validasi 16 digit. |
| `ID_NPWP` | Format 15 dan 16 digit, disambiguasi lewat konteks. |
| `ID_PHONE` | `+62` / `62` / `08`. |
| `ID_ADDRESS` | Awalan `Jl.`, `Jalan`, `Gg.`, `Gang`, `Blok`. |
| `CREDIT_CARD` | Regex + checksum Luhn. |
| `API_KEY` | Regex (`sk-`, `AIza`, `ghp_`, `xoxb-`, `AKIA`, JWT, `Bearer`) + 20 plugin `detect-secrets` + pola kustom `CUSTOM_SECRET_PATTERNS`. |

### Kebijakan 3 Lapis

| Aksi | Perilaku |
| :---: | :--- |
| 🟢 **MASK** | PII diganti placeholder bernomor, mis. `{{PERSON_1}}`, `{{NIK_1}}`, `{{EMAIL_1}}`. |
| 🟡 **WARN** | Potongan kode (` ``` `) atau kata kunci dokumen internal memunculkan dialog **Kirim / Batal**. |
| 🔴 **BLOCK** | API key atau kredensial langsung ditahan sebagai `SECRET_BLOCKED`. |

Contoh transformasi:

```text
Sebelum : Buatkan surat untuk Budi Santoso, NIK 3273011406910003, HP 081234567890.
Sesudah : Buatkan surat untuk {{PERSON_1}}, NIK {{NIK_1}}, HP {{PHONE_1}}.
```

### Gerbang Fail-Closed

| Kode | Pemicu |
| :--- | :--- |
| `BACKEND_DOWN` | Backend lokal tidak merespons. |
| `SECRET_BLOCKED` | API key atau kredensial terdeteksi. |
| `USER_CANCELLED` | Pengguna menekan **Batal** pada dialog Warn. |
| `RESIDUE_AFTER_REWRITE` | Masih ada sisa fragmen PII setelah payload ditulis ulang. |

Kode lain yang juga dipakai: `INVALID_BACKEND_RESPONSE`, `PROMPT_NOT_FOUND_IN_BODY`, `XHR_TRIPWIRE`.

---

## 📊 Hasil Evaluasi

| Metrik | Hasil |
| :--- | :--- |
| Kebocoran paket fisik (`tcpdump`, `enp5s0`) | **0,00%** (0/76 entitas), 5/5 prompt API key diblokir |
| Entitas terstruktur tidak bocor | **98,75%** (711/720) |
| Uji E2E browser | **400/400** sukses |
| Recall `PERSON` (N = 492) | **94,11%** parsial, presisi 93,35%, kebocoran 6,30% |
| Latensi backend 1.000 karakter | median **100,01 ms**, p95 130,98 ms |
| Beban Locust 25 klien | **0%** gagal (0/3.431) |

Angka tersebut bersumber dari berkas di [`reports/`](reports/), terutama [`final_numbers_for_report.md`](reports/final_numbers_for_report.md) dan [`final_indicator_table.md`](reports/final_indicator_table.md).

> **Catatan jujur:** 9 kebocoran penuh berasal dari format NPWP non-resmi pola `2-3-3-1-3-4`. Angka terbilang dan alamat tanpa awalan baku belum tercakup. Uji manual pada ChatGPT dan Gemini sungguhan (K8/S8) belum seluruhnya dijalankan.

---

## 🚀 Menjalankan

### Prasyarat

- Python 3.10+ (diuji pada 3.12)
- Google Chrome atau Microsoft Edge
- Git

### 1. Backend lokal

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
pip install onnx
python -m spacy download xx_ent_wiki_sm

# Membuat model ONNX (berkas *.onnx tidak disimpan di repositori)
python eval/ner_diagnosis/export_onnx.py

uvicorn main:app --host 127.0.0.1 --port 8000
```

Cek: `http://127.0.0.1:8000/health` harus mengembalikan `{"status":"ok","engine":"onnx"}`. Dokumentasi Swagger ada di `/docs`.

> Jika model ONNX belum dibuat, backend otomatis memakai PyTorch.

### 2. Memuat ekstensi

1. Buka `chrome://extensions` atau `edge://extensions`.
2. Aktifkan **Developer mode**.
3. Klik **Load unpacked**, pilih folder `extension/`.
4. Salin **ID** ekstensi. Jika berbeda dari bawaan, set sebelum menjalankan `uvicorn`:

```powershell
$env:ALLOWED_EXTENSION_IDS="<id-ekstensi-anda>"
```

5. Buka `https://chatgpt.com` atau `https://claude.ai`, lalu klik ikon ekstensi dan pastikan **Lindungi prompt** aktif.

### 3. Skenario demo

| # | Skenario | Hasil yang diharapkan |
| :-: | :--- | :--- |
| 1 | Prompt aman tanpa PII | Diteruskan apa adanya. |
| 2 | Prompt berisi nama, NIK, email, HP | Terkirim sebagai `{{PERSON_1}}`, `{{NIK_1}}`, dan seterusnya. |
| 3 | Prompt berisi blok kode atau kata `INTERNAL_ONLY` | Dialog **Warn** muncul. |
| 4 | Prompt berisi API key | Diblokir `SECRET_BLOCKED`, tidak ada request keluar. |
| 5 | Matikan backend lalu kirim prompt | Diblokir `BACKEND_DOWN`. |

Verifikasi di **DevTools → Network** (filter Fetch/XHR) bahwa payload keluar tidak memuat data asli.

---

## ⚙️ Konfigurasi

Semua dibaca dari variabel lingkungan backend (`main.py`).

| Variabel | Default | Fungsi |
| :--- | :--- | :--- |
| `ALLOWED_EXTENSION_IDS` | ID ekstensi bawaan | Daftar ID ekstensi yang diizinkan CORS (pisah koma). |
| `INFERENCE_BACKEND` | `onnx` | `onnx` atau `pytorch`. |
| `ONNX_INTRA_OP_THREADS` | `8` | Jumlah thread ONNX Runtime. |
| `NER_ENGINE` | `indobert` | `spacy` memaksa spaCy tanpa fallback. |
| `ENABLE_DETECT_SECRETS` | `true` | Aktif atau nonaktif plugin `detect-secrets`. |
| `CUSTOM_SECRET_PATTERNS` | kosong | Regex rahasia tambahan (JSON list atau pisah koma). |
| `POLICY_<ENTITAS>` | `mask` (`API_KEY`: `block`) | Aksi per entitas: `mask`, `warn`, `block`. |

---

## 🔐 Keamanan & Privasi

- **CORS ketat:** hanya `chrome-extension://<ID terotorisasi>`, dengan dukungan Private Network Access.
- **Kamus placeholder hanya di RAM tab.** Tidak ditulis ke disk dan hilang saat halaman dimuat ulang.
- **Audit log tanpa PII:** `GET /audit/stats` hanya berisi tipe dan jumlah entitas, dengan ID percakapan di-hash.
- **Mode debug** (opsional, di popup) hanya mencetak angka dan kode alasan blokir ke Console, tidak pernah teks prompt.
- **Batasan threat model:** skrip halaman web jahat (XSS) yang membaca memori `MAIN` world berada di luar cakupan.

---

## 🧪 Pengujian

```powershell
pip install -r requirements-ext.txt
playwright install chromium

pytest tests/ -v
```

| Berkas | Fokus |
| :--- | :--- |
| `tests/test_extension*.py`, `test_alignment.py` | E2E Playwright: intersepsi, Warn, fail-closed, multi-turn. |
| `tests/test_bugfix_regressions.py` | Regresi backend dan harness Node untuk ekstensi. |
| `tests/test_audit_concurrency.py` | Konkurensi audit dan validasi `max_length`. |
| `tests/test_privacy_static.py` | Audit statis nol kebocoran PII pada log. |
| `eval/ner_diagnosis/` | Skrip evaluasi, tuning, dan benchmark. |
| `scripts/` | Benchmark latensi, Locust, inspeksi PCAP, verifikasi angka laporan. |

---

## 🗂️ Struktur Repositori

```text
AI Prompt Security/
├── main.py                    # Backend FastAPI
├── person_postprocessing.py   # Pembersihan hasil PERSON
├── prompt_segmentation.py     # Segmentasi prompt panjang (>500 karakter)
├── extension/                 # Ekstensi Chrome MV3
│   ├── manifest.json
│   ├── background.js
│   ├── content_main.js
│   ├── content_isolated.js
│   ├── ui/                    # Dialog Warn
│   └── popup/
├── tests/                     # Pengujian otomatis
├── eval/ner_diagnosis/        # Evaluasi dan konversi ONNX
├── scripts/                   # Benchmark dan audit
├── reports/                   # Hasil pengukuran
└── docs/                      # Panduan dan kontrak UI
```

---

## 🚧 Batasan & Pengembangan Lanjutan

- **Situs yang tervalidasi:** ChatGPT dan Claude. Gemini serta platform lain (DeepSeek, Copilot, Perplexity) masih tahap pengembangan lanjutan.
- **Pemulihan respons** (mengembalikan placeholder ke nilai asli di layar) dinonaktifkan secara bawaan (`aips_restore = false`) agar stabil terhadap perubahan DOM penyedia AI.
- Filter 16 digit bersikap konservatif karena NIK tidak punya checksum.
- Rencana: konverter angka terbilang, pola alamat non-prefiks, serta penekanan *false positive* pada sapaan informal.

---

## 👥 Tim

| Nama | NIM |
| :--- | :--- |
| Himendra Fadhil Gunawan | 231344070 |
| Muhamad Raihan Nugraha | 231344074 |

Kelompok 2 · 4C-TNK · D4 Teknik Telekomunikasi · Politeknik Negeri Bandung. Dikembangkan untuk keperluan akademik.
