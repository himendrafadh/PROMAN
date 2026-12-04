# Audit Klaim Draf Laporan vs Implementasi Aktual (AI-PromptSecurity)

**Tanggal Audit**: 4 November 2026  
**Cabang Git (Branch)**: `draft-alignment` (berbasis `extension-logic` commit `6a86083`, divergen dari tag `v7-frozen` commit `c161064`)  
**Status Audit**: Tahap 1 Selesai (Laporan Audit & Rencana Kerja)

---

## 1. Ringkasan Eksekutif Hasil Audit

Audit ini memeriksa secara menyeluruh 14 klaim utama (A1–A14) dari Draf Laporan Proyek II (versi 2 November 2026) terhadap basis kode aktual di branch `main` dan `extension-logic`.

### Ringkasan Status per Kategori
* **Sesuai (Fulfilled)**: **1 klaim** (A6)
* **Sebagian (Partially Fulfilled)**: **7 klaim** (A1, A3, A5, A8, A10, A11, A14)
* **Berbeda / Sebagian (Deviated / Partially Fulfilled)**: **2 klaim** (A9, A13)
* **Tidak Ada (Not Implemented / Missing)**: **4 klaim** (A2, A4, A7, A12)
* **Total Klaim Diaudit**: **14 klaim**

---

## 2. Tabel Utama Audit Klaim Draf vs Implementasi

| Kode | Klaim Draf Laporan | Status | Bukti (File, Baris, Commit, Tes) | Apa yang Harus Dikerjakan agar Sesuai | Estimasi Jam | Risiko & Catatan |
| :---: | :--- | :---: | :--- | :--- | :---: | :--- |
| **A1** | **B.1 langkah 2**: Pembungkus `fetch` DAN `XMLHttpRequest`, serta pendengar event `beforeinput` dan `submit` pada editor. | **Sebagian** | • `fetch` terbungkus di `extension/content_main.js:506-710` (commit `4b7febd`).<br>• `XMLHttpRequest`: TIDAK ADA (0 referensi di `extension/`).<br>• Event editor: Hanya menangani `input`, `keydown` (Enter), dan `click` (`content_main.js:255-288`). `beforeinput` dan `submit` tidak ada. | 1. Tambahkan wrapper `XMLHttpRequest.prototype.open` & `send` di MAIN world.<br>2. Tambahkan event listener `beforeinput` dan `submit` pada window/document. | 3.5 jam | Wrapper XHR harus difilter hati-hati agar tidak mengganggu request internal non-chat. `beforeinput` pada editor React/ProseMirror sering memuat data parsial sehingga tetap perlu pembacaan DOM editor. |
| **A2** | **B.1 langkah 3**: `conversation_id` dikirim bersama teks ke `/sanitize`. Cek retensi `conversationState` saat URL berubah dari chat baru ke `/c/<id>` atau `/chat/<id>`. | **Tidak ada** | • `main.py:358-359`: `PromptRequest` hanya memuat `text: str`.<br>• `content_main.js:185-225`: `requestSanitize` hanya mengirim `text`.<br>• `content_main.js:77-175`: `conversationState` bersifat flat per-tab di memori tanpa pelacakan URL atau pemisahan session ID. | 1. Backend v8: Tambahkan field opsional `conversation_id: Optional[str] = None` pada `PromptRequest` (dipakai untuk audit log).<br>2. Ekstensi: Ekstrak ID percakapan dari URL (`/c/([a-zA-Z0-9-]+)`), hash SHA-256 terpotong, dan teruskan ke request sanitasi. | 2.0 jam | **Ralat Dugaan Bug**: Dugaan bug bahwa perubahan URL SPA mereset peta **tidak terbukti**. `conversationState` tersimpan di memori JavaScript tab yang tetap bertahan selama transisi rute SPA (`pushState`/`replaceState`); peta hanya terhapus bila pengguna melakukan *full reload* (F5). Sesuai batasan privasi, pemetaan tidak ditulis ke disk. |
| **A3** | **A.6 (hal. 3, poin 2) & C.1 (hal. 8)**: "Jenis data yang dilindungi: nama orang, NIK, NPWP, alamat, email, nomor telepon (+62/08), nomor kartu, serta kredensial dan API key." Rincian kategori: identitas diri, kontak dan alamat, finansial, serta kredensial dan dokumen internal; placeholder bertipe dan konsisten per percakapan. | **Sebagian** | • PERSON, NIK, NPWP, ADDRESS, EMAIL, PHONE terimplementasi di `main.py:147-215` dan `content_main.js:80-90`.<br>• Placeholder konsisten bertipe `{{TYPE_INDEX}}` terbukti di `content_main.js:108-165`.<br>• Nomor Kartu (Luhn) dan API Key/Kredensial: TIDAK ADA di v7. | 1. Backend v8: Tambahkan `CreditCardRecognizer` (dengan algoritma validasi Luhn checksum).<br>2. Backend v8: Tambahkan `ApiKeyRecognizer` (pola regex token umum: `sk-`, `ghp_`, `AKIA`, bearer, plus cek entropi).<br>3. Ekstensi: Daftarkan tipe `CARD` dan `KEY` pada `typeCounters`. | 4.5 jam | Validasi Luhn harus ketat agar tidak mendeteksi 16 digit NIK sebagai kartu kredit secara keliru. Pola API key harus diuji agar tidak memicu FP pada commit hash atau UUID. |
| **A4** | **B.1 (hal. 5), A.6 (hal. 3, poin 2), B.3 Tabel 2 (hal. 7)**: "Kebijakan tindakan dibagi tiga: mask (data terstruktur dan identitas), warn (dokumen internal atau kode terdeteksi, pengguna memutuskan), dan block (kredensial atau rahasia bernilai tinggi)." detect-secrets 1.5.x: "Mendeteksi API key dan token berbasis pola dan entropi, serta heuristik deteksi blok kode untuk kebijakan peringatan (warn)". | **Tidak ada** | • `main.py:370-376`: `PromptResponse` hanya memuat masking (`masked_text`, `mapping`). Tidak ada field `policy_actions`.<br>• `detect-secrets` tidak terdaftar di `requirements.txt`.<br>• Ekstensi (`content_main.js:560-660`) hanya memblokir karena kegagalan teknis integritas (*fail-closed*), bukan aturan kebijakan bisnis. | 1. Backend v8: Tambahkan field aditif opsional `policy_actions: Optional[Dict[str, str]] = None` pada `PromptResponse`.<br>2. Petakan tipe: identitas/terstruktur -> `mask`, API key/kredensial -> `block`, dokumen internal -> `warn`.<br>3. Ekstensi: Tangani respon `block` dengan menampilkan banner alasan baru (`SECRET_BLOCKED`) dan hentikan request. | 5.0 jam | Jangan mengubah format field respons lama (`masked_text`, `extracted_entities`, dll.) agar kompatibilitas mundur 10 tes Playwright lama tetap 100%. |
| **A5** | **B.1 langkah 7**: Log audit jenis dan jumlah entitas tanpa nilai asli. | **Sebagian** | • `tests/test_extension.py:678`: Tes `test_audit_log_zero_sensitive_data` membuktikan console log bebas dari nilai asli PII.<br>• `content_main.js:42-50`: Mencatat angka agregat (`sent`, `replaced`, `blocked`).<br>• Pencatatan rincian **jenis dan jumlah entitas** (misal `{ PERSON: 1, NIK: 2 }`) belum diimplementasikan. | 1. Backend v8: Tambahkan audit log via `logger.info("AUDIT_LOG: %s", entity_counts)` (hanya tipe & jumlah, tanpa nilai entitas).<br>2. Ekstensi: Tambahkan penghitung per jenis entitas ke dalam `debugMetrics` atau console debug. | 1.5 jam | Risiko sangat rendah. Nilai mentah PII dan teks prompt dilarang keras masuk ke dalam format string log. |
| **A6** | **B.1 langkah 6, K5, S4**: Pemulihan streaming (MutationObserver dan stream), toleran huruf kapital dan imbuhan, placeholder terpecah. | **Sesuai** | • `content_main.js:398-441`: `createDesanitizingStream` dengan buffer pemulihan boundary-split.<br>• `content_main.js:443-499`: `scanAndRestoreDOM` & `domObserver` di level DOM.<br>• `content_main.js:387-396`: Regex toleran lowercase/spasi/kurung parsial.<br>• Lolos 100% pada tes Playwright `test_s4_logic_cancel_and_send` (:128), `test_s5_multi_turn_and_boundary_split_stream` (:172), dan `test_k5_systematic_restoration` (:223). | Tidak ada. Komponen ini sudah terimplementasi penuh dan terverifikasi dengan tes otomatis Playwright komprehensif. | 0 jam | Tidak ada risiko. |
| **A7** | **S1 dan Mode A**: 500 prompt dikirim dari peramban dengan ekstensi nonaktif (passthrough), log Mock AI Server diperiksa membuktikan 100% kebocoran. | **Tidak ada** | • `tests/test_extension.py:494`: Hanya menguji passthrough pada 1 prompt non-PII.<br>• `tests/test_extension.py:568`: Menguji 500 prompt pada Mode B (ekstensi aktif).<br>• Pengujian 500 prompt penuh pada Mode A (ekstensi nonaktif) dari browser belum pernah dijalankan ke Mock AI Server. | 1. Buat tes Playwright baru di `tests/test_alignment.py` untuk Mode A: jalankan browser tanpa ekstensi.<br>2. Kirim 500 prompt `SYNTH-DEV`, catat log di Mock AI Server, dan assert bahwa seluruh entitas sensitif bocor 100.00%. | 2.0 jam | Rendah. Pengujian standar otomasi Playwright. |
| **A8** | **S3**: 100 prompt kontrol dikirim melalui ekstensi aktif (termasuk 16 digit tak lolos NIK, nomor acak, kode produk); periksa apakah ada teks berubah. | **Sebagian** | • Dataset 100 kontrol sudah dibekukan di `eval/ner_diagnosis/artifacts/synthetic_person_prompts.jsonl` (`control: true`).<br>• Evaluasi backend K4 tercatat di `eval/ner_diagnosis/artifacts/diagnosis_v2/sections/dev_k4.md`.<br>• Tes otomatis Playwright yang khusus mengirimkan 100 kontrol ini melalui ekstensi dan mengukur alterasi teks pada browser belum dibuat terpisah. | 1. Buat tes Playwright baru di `tests/test_alignment.py` untuk S3: ambil 100 prompt kontrol.<br>2. Kirim melalui ekstensi aktif ke Mock AI Server.<br>3. Bandingkan body yang diterima Mock Server vs input asli (ukur berapa prompt yang lolos utuh vs teralterasi FP). | 2.0 jam | Rendah. Dataset sudah ada dan beku. |
| **A9** | **K6 dan S6**: Selisih latensi end-to-end peramban (submit sampai tiba di Mock AI Server) Mode B vs Mode A (median & p95, warm-up 10, 100 request berurutan, panjang hingga 1.000 karakter, terpisah per engine spaCy vs IndoBERT). | **Sebagian / Berbeda** | • Latensi backend v4 ONNX tercatat di `reports/onnx_latency.md` (median 100–216 ms pada 1000 karakter).<br>• Selisih latensi **end-to-end dari browser** (Mode A vs Mode B) belum diukur di Playwright.<br>• Di `main.py:85-130`, engine spaCy hanya aktif jika transformer gagal (fallback), tidak ada switch runtime tanpa modifikasi kode beku. | 1. Buat skrip pengukuran latensi browser Playwright di `tests/test_alignment.py` (10 warm-up, 100 request Mode A vs B, hitung median dan p95).<br>2. Pada backend v8 (bila diizinkan), tambahkan env var `NER_ENGINE="spacy"` vs `"indobert"` agar engine spaCy dapat diukur secara terpisah. | 3.5 jam | Latensi browser dipengaruhi beban sistem lokal ThinkPad; pengukuran harus dilakukan tanpa aplikasi berat lain berjalan di background. |
| **A10** | **K2, K3 per engine NER (spaCy vs IndoBERT)**: Hasil mana yang sudah ada di `reports/` dan mana yang belum. | **Sebagian** | • **SUDAH ADA**: Perbandingan spaCy vs IndoBERT pada **IndoNLU DEV** di `eval/ner_diagnosis/reports/step2_engine_comparison.md` dan baseline spaCy pada **IndoNLU TEST** di `eval/ner_diagnosis/artifacts/final_test_metrics.json`.<br>• **BELUM ADA**: Evaluasi spaCy `xx_ent_wiki_sm` pada himpunan uji sintetis (`SYNTH-DEV`, `SYNTH-TEST-2`, `LONG-TEST`). | 1. Buat skrip evaluasi mandiri untuk menjalankan spaCy `xx_ent_wiki_sm` pada himpunan sintetis `SYNTH-TEST-2` (evaluasi post-hoc tanpa tuning).<br>2. Laporkan K2 Recall dan K3 Precision beserta Wilson CI 95% ke file laporan baru di `reports/`. | 2.5 jam | Rendah. Inferensi spaCy sangat cepat (~5 ms per teks). |
| **A11** | **C.2 Tabel 3, S7 (hal. 9)**: "Variasi format: NIK dengan spasi/titik/tanda hubung, +62/08/0812-xxxx, NPWP berformat, angka ditulis dengan kata, nama huruf kecil semua, alamat singkatan (Jl., RT/RW, Kel./Kec.), prompt >1.024 karakter, dan teks kolokial." Ukur recall dan latensi. | **Sebagian** | • Prompt panjang (>1.024 karakter) sudah diuji di `reports/long_prompt_v3.md` dan `reports/person_expansion.md` (`LONG-TEST` & `LONG-TEST-2`).<br>• Pengujian sistematis variasi format spesifik (NIK spasi/titik, angka dieja huruf, teks kolokial) belum diuji sebagai himpunan terpisah. | 1. Buat himpunan uji sintetis baru yang beku `eval/ner_diagnosis/artifacts/format_variation_test.jsonl`.<br>2. Jalankan 1 kali evaluasi recall (K2) dan latensi (K6).<br>3. Laporkan hasilnya secara transparan di laporan baru `reports/format_variation_report.md`. | 3.5 jam | Angka dieja kata ("tiga lima...") dan nama huruf kecil semua diprediksi memiliki recall rendah pada model cased BERT (sesuai temuan error awal). Hasil harus dilaporkan apa adanya tanpa re-tuning. |
| **A12** | **A.6**: Cakupan bahasa Indonesia DAN Inggris. | **Tidak ada / Sangat Terbatas** | • `main.py:18, 140`: `supported_languages=["id"]`. Endpoint `/sanitize` hanya memanggil `analyzer.analyze(..., language="id")`.<br>• Model NER person yang aktif adalah `cahya/bert-base-indonesian-NER` (khusus Bahasa Indonesia).<br>• Tidak ada konfigurasi dwibahasa aktif atau dataset evaluasi Bahasa Inggris di `reports/`. | 1. Buat himpunan uji kecil teks Bahasa Inggris (50 prompt berisi nama Inggris, email, alamat).<br>2. Ukur performa deteksi apa adanya pada pipeline saat ini.<br>3. Catat hasil objektif dan tuliskan deviasi ini secara jujur di laporan akhir. | 2.0 jam | Rendah. Dijalankan murni untuk pengukuran objektif, bukan re-training. |
| **A13** | **Tabel 2**: Versi aktual komponen di ThinkPad vs versi acuan draf; nama dan versi manifest vs draf ("AI-PromptSecurity" 1.0); cara IndoBERT terintegrasi (draf menyebut `TransformersNlpEngine` Presidio). | **Sebagian / Berbeda** | • **Versi Aktual ThinkPad**: Python 3.12.10, Presidio 2.2.364, spaCy 3.8.16, transformers 4.57.6, onnxruntime 1.31.1, torch 2.15.0, FastAPI 0.143.2, Uvicorn 0.54.0, Locust 2.47.0, Faker 40.43.0, Playwright 1.64.1.<br>• **Verifikasi Versi Manifest**: Nilai aktual pada kedua berkas manifest (`manifest.json` dan `manifest.test.json`) adalah **`"1.2.0"`** sejak commit `4b7febd` (saat perombakan arsitektur MV3 fail-closed; sebelumnya commit `5acb5c2` adalah `"1.0.0"`). Catatan di `docs/TASKS.md` yang menyebut `v1.1.0` adalah teks draft narasi milestone lama, sehingga nilai yang benar dan valid pada kode aktual adalah **`1.2.0`**.<br>• **Integrasi IndoBERT**: Draf menyebut `TransformersNlpEngine`. Implementasi aktual adalah arsitektur hybrid di mana forward pass di-hook ke ONNX Runtime FP32 CPU langsung (`main.py:440-540`). | 1. Sajikan tabel komparatif versi komponen dan arsitektur di laporan audit.<br>2. Rekonsiliasi perbedaan penamaan manifest dan nomor versi (aktual 1.2.0) pada revisi naskah laporan akhir. | 1.0 jam | Tidak ada risiko kode. |
| **A14** | **Pemeriksaan Keamanan**: (1) Apakah manifest memuat `legacy/content.js`; (2) Apakah `domObserver` melewati `textarea/input/[contenteditable]`; (3) Log yang mencetak nilai asli, prompt, atau peta. | **Sebagian / Perlu Perbaikan Guard DOM** | • Manifest: Bersih. `manifest.json` dan `manifest.test.json` TIDAK memuat berkas legacy.<br>• Logging: Kode aktif bersih dari log PII mentah.<br>• **Temuan Keamanan**: `domObserver` dan `scanAndRestoreDOM` di `content_main.js:443-499` **TIDAK memiliki guard** pengecualian elemen editor (`textarea`, `input`, `[contenteditable]`). | 1. Tambahkan fungsi pengecekan guard pada `content_main.js`: `el.closest('textarea, input, [contenteditable="true"]')`.<br>2. Pastikan node di dalam elemen editor diabaikan saat pemulihan DOM. | 0.5 jam | Sangat rendah. Menutup celah potensial rusaknya teks yang sedang diketik pengguna di editor. |

---

## 3. Butir Pengujian Manual (Wajib Dikerjakan Pengguna Sendiri)

Dua butir pengujian berikut secara teknis berada di luar batas eksekusi otomatis subagent / terminal CI, dan memerlukan tindakan manual langsung oleh pengembang utama (**[Himendra]**):

1. **Skenario S5: Inspeksi Trafik Jaringan dengan Wireshark & Npcap (di Host ThinkPad)**
   * **Deskripsi**: Menangkap paket data TCP mentah yang keluar dari browser menuju port 8001 (Mock AI Server) menggunakan Wireshark yang terpasang dengan Npcap di sistem operasi Windows host ThinkPad.
   * **Tujuan**: Membuktikan secara forensik pada level paket jaringan (*packet capture*) bahwa muatan HTTP POST tidak memuat nilai asli entitas sensitif maupun fragmennya.
   * **Catatan Status**: Pengujian otomatis Playwright di lingkungan uji saat ini memverifikasi hal ini melalui listener jaringan internal Playwright (`recorded_requests`), namun bukti tangkapan file PCAP Wireshark memerlukan eksekusi manual di mesin fisik host.

2. **Skenario S8: Pengujian Interaksi Nyata pada ChatGPT dan Google Gemini**
   * **Deskripsi**: Memuat ekstensi *unpacked* di browser Chrome fisik, membuka `https://chatgpt.com` dan `https://gemini.google.com`, lalu mengirimkan masing-masing 10 prompt pengujian sintetis dengan mengamati tab DevTools Network dan tampilan UI respons.
   * **Panduan Operasional**: Panduan langkah demi langkah, template prompt sintetis, dan tabel centang verifikasi telah disusun secara lengkap di [docs/README-S8-MANUAL.md](file:///C:/Users/ThinkPad/Documents/folderhimend/Semester%207/Data%20&%20Network%20Security/AI%20Prompt%20Security/docs/README-S8-MANUAL.md).
   * **Tujuan**: Memvalidasi ketahanan pencegatan *fetch/XHR* pada antarmuka produksi OpenAI dan Google yang sesungguhnya di luar lingkungan mock server.

---

## 4. Usulan Rencana Kerja Terperinci (Work Breakdown Structure)

Rencana kerja dibagi secara tegas menjadi tiga kategori untuk memudahkan persetujuan per butir:

### Kelompok I: Ekstensi & Pengukuran (Tanpa Mengubah Backend v7)
*Pekerjaan pada kelompok ini berfokus pada penyelarasan ekstensi browser dan pemenuhan bukti pengujian/pengukuran yang belum sempat dijalankan.*

1. **W1.1 (A14) - Penambahan Guard Editor DOM pada `content_main.js`**
   * *Aksi*: Tambahkan pengecekan `el.closest('textarea, input, [contenteditable="true"]')` di `scanAndRestoreDOM` dan `domObserver`.
   * *Estimasi*: 0.5 jam.
2. **W1.2 (A1) - Pembungkus `XMLHttpRequest` dan Listener `beforeinput`/`submit`**
   * *Aksi*: Tambahkan interception XHR pada `content_main.js` di MAIN world dan dengarkan event `beforeinput`/`submit`.
   * *Estimasi*: 3.5 jam.
3. **W1.3 (A7) - Suite Pengujian Otomatis S1 (Mode A Baseline 500 Prompt)**
   * *Aksi*: Buat file pengujian baru `tests/test_alignment.py` dengan fungsi `test_s1_mode_a_500_prompts_baseline()`. Jalankan browser Playwright tanpa ekstensi, kirim 500 prompt `SYNTH-DEV`, dan catat bukti kebocoran 100.00% di Mock Server.
   * *Estimasi*: 2.0 jam.
4. **W1.4 (A8) - Suite Pengujian Otomatis S3 (100 Prompt Kontrol)**
   * *Aksi*: Buat fungsi uji `test_s3_control_100_prompts()` di `tests/test_alignment.py`. Kirim 100 prompt kontrol melalui ekstensi aktif dan hitung proporsi prompt yang lolos tanpa perubahan body.
   * *Estimasi*: 2.0 jam.
5. **W1.5 (A9) - Pengukuran Latensi End-to-End Peramban (K6 / S6 Browser)**
   * *Aksi*: Buat skrip benchmark Playwright untuk mengukur waktu dari submit hingga request tiba di mock server (10 warm-up, 100 request Mode A vs B, hitung median dan p95).
   * *Estimasi*: 3.0 jam.
6. **W1.6 (A10) - Evaluasi Baseline spaCy `xx_ent_wiki_sm` pada Himpunan Uji Sintetis**
   * *Aksi*: Buat skrip evaluasi mandiri untuk mengevaluasi model spaCy pada `SYNTH-TEST-2` (evaluasi post-hoc tanpa tuning), laporkan K2 dan K3 dengan Wilson CI di file laporan baru.
   * *Estimasi*: 2.5 jam.
7. **W1.7 (A11) - Evaluasi Himpunan Uji Variasi Format (S7)**
   * *Aksi*: Susun dataset sintetis beku `eval/ner_diagnosis/artifacts/format_variation_test.jsonl`, ukur recall dan latensi, simpan di `reports/format_variation_report.md`.
   * *Estimasi*: 3.5 jam.
8. **W1.8 (A12) - Evaluasi Himpunan Uji Bahasa Inggris (A.6)**
   * *Aksi*: Susun 50 prompt sintetis Bahasa Inggris, jalankan evaluasi pengukuran apa adanya melalui pipeline saat ini, dan catat hasilnya secara objektif.
   * *Estimasi*: 2.0 jam.

**Total Estimasi Kelompok I**: **19.0 jam**

---

### Kelompok II: Backend v8 (Memerlukan Izin Eksplisit & Gerbang Regresi)
*Pekerjaan pada kelompok ini hanya boleh dikerjakan jika disetujui, menggunakan konfigurasi baru `final_config_v8.json`, dan wajib lolos gerbang regresi (paritas entitas v7, 95 tes `ner_diagnosis`, dan 10 tes Playwright).*

1. **W2.1 (A3) - Recognizer Kartu Kredit (Luhn) & API Key/Kredensial**
   * *Aksi*: Buat `CreditCardRecognizer` dengan verifikasi Luhn dan `ApiKeyRecognizer` (regex token `sk-`, `ghp_`, `AKIA`, bearer, plus entropy) di `main.py` di bawah konfigurasi v8.
   * *Estimasi*: 4.0 jam.
2. **W2.2 (A4) - Kebijakan Aditif `policy_actions` (Mask, Warn, Block)**
   * *Aksi*: Tambahkan field opsional `policy_actions` pada `PromptResponse`. Integrasikan aksi `block` (alasan `SECRET_BLOCKED`) dan `warn` pada ekstensi tanpa merusak struktur field lama.
   * *Estimasi*: 4.5 jam.
3. **W2.3 (A5) - Penghitung Audit Log Jenis & Jumlah Entitas**
   * *Aksi*: Tambahkan pencatatan audit log `logger.info("AUDIT: %s", entity_counts)` di backend dan agregasi jenis entitas pada metrik ekstensi.
   * *Estimasi*: 1.5 jam.
4. **W2.4 (A2) - Field Opsional `conversation_id` untuk Audit Log**
   * *Aksi*: Tambahkan field opsional `conversation_id: Optional[str] = None` pada `PromptRequest` backend. Ekstensi mengirim hash SHA-256 terpotong dari ID di URL (bukan ID mentah) hanya untuk pencatatan audit log backend, tanpa membuat isolasi state mapping per sesi dan tanpa menulis ke disk.
   * *Estimasi*: 1.5 jam.

**Total Estimasi Kelompok II**: **11.5 jam**

---

### Kelompok III: Penjelasan & Rekonsiliasi Naskah Laporan Akhir
*Klaim-klaim berikut tidak memerlukan perubahan kode produksi, melainkan penjelasan objektif, transparan, dan jujur pada dokumen laporan akhir:*

1. **Rekonsiliasi Tabel 2 Spesifikasi Komponen (A13)**:
   * Cantumkan tabel versi aktual komponen Python di lingkungan pengujian (ThinkPad & PC).
   * Jelaskan penamaan manifest resmi `"AI Privacy Shield"` versi `1.2.0` yang disempurnakan dari rancangan awal draf (`"AI-PromptSecurity"` versi `1.0`).
   * Dokumentasikan secara transparan arsitektur integrasi IndoBERT aktual: bahwa alih-alih menggunakan pipeline standar Presidio `TransformersNlpEngine` bawaan, sistem menggunakan arsitektur hybrid dengan *forward pass hooking* langsung ke ONNX Runtime FP32 CPU guna memangkas latensi dokumen 1.000 karakter ke $< 250\text{ ms}$ dan memungkinkan aturan pascapemrosesan probabilitas token P2/P3/v7.
2. **Penjelasan Karakteristik Engine spaCy vs IndoBERT (A9, A10)**:
   * Jelaskan di bab pembahasan bahwa model bawaan spaCy multilingual (`xx_ent_wiki_sm`) memiliki performa recall nama yang sangat rendah pada Bahasa Indonesia (Strict F1 9.97% vs IndoBERT 87.18%), sehingga keputusan desain arsitektur difokuskan sepenuhnya pada IndoBERT ONNX.
3. **Penjelasan Batasan Huruf Kecil & Angka Kata (A11)**:
   * Jelaskan bahwa model pre-trained BERT cased sangat bergantung pada kapitalisasi token untuk mendeteksi entitas nama, sehingga nama huruf kecil tanpa konteks dan angka yang dieja kata menjadi keterbatasan inheren (*inherent limitation*) model bahasa yang dilaporkan secara jujur.
4. **Penjelasan Fokus Yurisdiksi Bahasa Indonesia (A12)**:
   * Jelaskan bahwa ruang lingkup utama penelitian Proyek II difokuskan pada perlindungan data pribadi sesuai UU PDP Indonesia (NIK 16 digit, NPWP 15-16 digit, nomor telepon seluler Indonesia, alamat lokal, dan nama Indonesia), sedangkan data berbahasa Inggris yang bersifat universal (seperti format email) tetap terlindungi oleh regex standar Presidio.
5. **Rekonsiliasi Prompt Kontrol K4 (A8)**:
   * Laporkan secara terbuka bahwa kontrol non-ambigu aman terkendali pada 0–1 FP (0.00%–1.25%, memenuhi target $\le 5\%$), sedangkan total 100 kontrol berada di kisaran 12%–15% akibat 12–14 FP pada 20 kata kamus leksikal `common_word` karena ketiadaan aturan pemfilteran kata tugas kamus P1.
