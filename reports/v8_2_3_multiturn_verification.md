# Laporan Verifikasi Regresi S8 & Rilis Tag v8.2.3-final

**Tanggal:** 2026-11-07  
**Basis Kode:** Tag `v8.2.3-final`  
**Status Evaluasi:** 100% LOLOS / SEMUA GERBANG REGRESI HIJAU  

---

## 1. Ringkasan Eksekutif

Berdasarkan temuan bug kritis dari pengujian fungsional manual (Skenario S8) pada `chatgpt.com` di bawah tag `v8.2.2-final`:
1. **Bug F3 (Fail-Open Multi-Turn):** Pesan kedua dalam satu sesi percakapan lolos tanpa sanitasi akibat DOM editor dikosongkan sebelum fetch, remount SPA ke `/c/<id>`, dan panggilan `fetch(new Request(url, init))` dengan `init` kosong di mana body berupa `ReadableStream`.
2. **Bug F2 (Gagal Pemulihan Respons SSE JSON-Patch & Kartu Writing):** Kurung kurawal penutup JSON merusak akumulator sliding buffer SSE, dan guard `isInsideEditable()` secara keliru menolak kartu balasan AI ProseMirror bertipe `contenteditable="true"`.

Seluruh perbaikan minimal telah diimplementasikan pada `extension/content_main.js` dengan prinsip **anti-fail-open struktural**. Tidak ada perubahan pada `main.py` maupun berkas beku. Pengujian regresi menyeluruh menunjukkan **tingkat kelulusan 100% (HIJAU)** di seluruh suite.

---

## 2. Rincian Hasil Pengujian Fungsional S8 (`tests/test_multiturn_and_writing_s8.py`)

Perintah eksekusi:  
`.venv/bin/pytest tests/test_multiturn_and_writing_s8.py --timeout=300 --timeout-method=thread -x`

| Kasus Uji | Skenario | Hasil v8.2.2-final | Hasil v8.2.3-final | Durasi |
|---|---|---|---|---|
| `test_multiturn_chatgpt_turn1_and_turn2_no_fail_open` | Giliran 1 disanitasi; Giliran 2 dengan editor dikosongkan (`textarea.value = ""`) dan pemanggilan `fetch(new Request(url, init))` | **GAGAL** (Raw PII Siti Aminah bocor ke Mock AI Server) | **LULUS** (Disanitasi menjadi `{{PERSON_2}}`, `{{EMAIL_2}}`, `{{NIK_2}}`; 0 nilai asli bocor) | 2.5s |
| `test_multiturn_turn3_after_page_reload` | Giliran 3 setelah reload halaman pada `/c/conv-synth-001` dengan pemanggilan `fetch(Request)` | **GAGAL** (Fail-open) | **LULUS** (Disanitasi; 0 nilai asli bocor) | 2.1s |
| `test_multiturn_negative_api_key_must_be_blocked` | Kunci rahasia sintetis Anthropic `sk-ant-api03-...` dikirim pada Giliran 2 | **GAGAL** (Bocor ke server AI) | **LULUS** (Diblokir fail-closed: `SECRET_BLOCKED`; 0 request keluar ke server AI) | 1.8s |
| `test_multiturn_negative_backend_down_must_fail_closed` | Simulasi backend mati / tidak merespons pada Giliran 2 | **GAGAL** (Bocor ke server AI) | **LULUS** (Diblokir fail-closed: `BACKEND_DOWN`; 0 request keluar ke server AI) | 1.9s |
| `test_writing_card_and_sse_json_patch_restoration` | Aliran SSE `event: delta` dengan placeholder terbelah batas paket (`{{PER` + `SON_1}}`) dan respons dirender di kartu `<div class="writing-card ProseMirror" contenteditable="true">` | **GAGAL** (`isInsideEditable()` menolak kartu; placeholder tertinggal di layar) | **LULUS** (Restorasi sempurna 100%; teks nama, email, NIK asli pulih di kartu tulisan) | 3.8s |

**Total Skor S8:** 5/5 PASSED (100%) dalam 12.10 detik.

---

## 3. Hasil Gerbang Regresi Ekstensi & Paritas Backend

Semua pengujian regresi dijalankan dengan timeout ketat `--timeout=300 --timeout-method=thread -x`.

### 3.1 Suite Ekstensi (`tests/test_extension.py`)
Perintah: `.venv/bin/pytest tests/test_extension.py --timeout=300 --timeout-method=thread -x`  
- **Hasil:** 10 passed in 39.52s (100% Lulus)
- **Komponen Tervalidasi:**
  - UI Contract & Span Deduplication (`adapter.js`)
  - Warn Preview dialog & user cancel fail-closed
  - S5 Multi-turn sequential placeholders & boundary-split stream restoration
  - Reliabilitas K5 (100 iterasi berturut-turut tanpa kegagalan)
  - Variasi format serialisasi (Standard JSON, Gemini nested `f.req`, form URL-encoded)
  - Pass-through telemetry non-prompt (`{ message: "PING_HEARTBEAT" }`) tanpa interferensi

### 3.2 Suite Penyelarasan DOM & Input Protection (`tests/test_alignment.py`)
Perintah: `.venv/bin/pytest tests/test_alignment.py --timeout=300 --timeout-method=thread -x`  
- **Hasil:** 18 passed in 34.89s (100% Lulus)
- **Komponen Tervalidasi:**
  - Proteksi input pengguna (`textarea`, `input`, elemen `contenteditable` umum di luar area respons) tidak termutasi oleh DOM observer.
  - Kartu balasan AI (`.writing-card`, `#writing-card-area`, `[data-message-author-role="assistant"]`) berhasil dipulihkan secara otomatis.
  - Rekonsiliasi placeholder parsial dan normalisasi *adjacent text nodes* (`node.normalize()`).

### 3.3 Suite Placeholder False-Block (`tests/test_residue_placeholder.py`)
Perintah: `.venv/bin/pytest tests/test_residue_placeholder.py --timeout=300 --timeout-method=thread -x`  
- **Hasil:** 3 passed in 9.89s (100% Lulus)
- **Komponen Tervalidasi:**
  - Tes A: PERSON bernilai "NIK" diteruskan dengan placeholder tanpa false-block.
  - Tes B: Kontrol keamanan residu sungguhan tetap diblokir fail-closed (`RESIDUE_AFTER_REWRITE`).
  - Tes C: Kata "EMAIL", "PERSON", "CARD" sebagai entitas tidak memicu false block.

### 3.4 Gerbang Paritas Backend v8 (`eval/ner_diagnosis/verify_v8_regression_gate.py`)
Perintah: `.venv/bin/python eval/ner_diagnosis/verify_v8_regression_gate.py`  
- **Hasil:** 5/5 Dataset Identik 100% dengan v7:
  1. `SYNTH-TEST-2` (500 prompt): 500/500 identik (100.00%)
  2. `SYNTH-TEST-3` (500 prompt): Metrik F1, Precision, Recall identik persis
  3. `LONG-TEST` (100 prompt): Round-trip 100/100 (100.00%)
  4. `LONG-TEST-2` (100 prompt): 100/100 (100.00%) identik
  5. `SYNTH-DEV` Kontrol (100 prompt): 0 FP CARD/APIKEY

---

## 4. Mekanisme Perbaikan Teknis

### 4.1 Anti-Fail-Open Multi-Turn
- **Ekstraksi Body Objek `Request`:** Pada `window.fetch`, jika argumen pertama berupa objek `Request` dan `init.body === undefined`, ekstensi membaca teks body melalui `await resource.clone().text()`. Request yang telah disanitasi kemudian dikirim menggunakan instance `new Request(resource, newInit)`.
- **Deteksi Struktural Payload (`extractPromptFromPayload`):** Jika body request merupakan format percakapan JSON ChatGPT (`messages[*].author.role === "user"` dan `content.parts`), ekstensi langsung mengekstrak teks prompt dari payload tersebut, menghilangkan ketergantungan rapuh pada DOM textarea yang sudah dikosongkan oleh UI.
- **Rolling Snapshot & Outbound Content Tripwire:** Menyimpan *rolling snapshot* teks non-kosong terakhir di level dokumen, dan memeriksa body keluar untuk memastikan tidak ada rahasia berisiko tinggi (`sk-ant-api03-...`, `sk_live_...`, dll.) yang lolos tanpa sanitasi.

### 4.2 Desanitisasi Respons SSE JSON-Patch & Kartu Writing
- **Sadar Baris SSE JSON (`processSSELine`):** Aliran SSE JSON (`data: {"p": "...", "o": "append", "v": "..."}`) diproses per baris. Fragmen placeholder parsial (seperti `{{PER`) pada nilai string `"v"` ditahan di akumulator `pendingDeltaText` tanpa merusak tanda kutip atau kurung kurawal JSON, memastikan setiap paket `data:` yang diteruskan ke klien ChatGPT merupakan JSON yang 100% valid.
- **Penyempurnaan Guard `isInsideEditable()`:** Secara eksplisit mengizinkan elemen kartu respons AI (`.writing-card`, `#writing-card-area`, `#response-area`, `[data-message-author-role="assistant"]`), sehingga `domObserver` memulihkan placeholder di dalam kartu respons AI meskipun elemen tersebut berstatus `contenteditable="true"`.

---

## 5. Audit Port dan Lingkungan
- Port `8000`, `8001`, dan `8080` diverifikasi kosong sebelum dan sesudah seluruh siklus pengujian (`ports clean`).
- Tidak ada data nyata yang digunakan; seluruh pengujian menggunakan data sintetis murni.
- Tag rilis `v8.2.2-final` dipertahankan utuh pada komit aslinya, dan tag baru `v8.2.3-final` disematkan pada komit penutupan ini.
