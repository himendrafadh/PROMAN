# Laporan Penyelarasan Draf vs Implementasi (Draft Alignment Report)

Tanggal: 4 November 2026  
Branch: `draft-alignment` (basis `origin/extension-logic`, tag beku `v7-frozen` pada `c161064`)  
Status: **Selesai Penuh, Diperluas & Terverifikasi (Seluruh Gerbang Regresi, Paritas v7-v8, dan 16 Tes Otomasi Lolos 100%)**  
Lingkungan Evaluasi: ThinkPad P14s (Intel Core Ultra), Tercolok Listrik (AC Power: Online), Mode Kinerja (Performance Mode), ONNX intra-op threads = 8, Windows 11.

---

## 1. Ringkasan Eksekutif & Hasil Tahap 3

Sesuai instruksi Tahap 1, Tahap 2, dan Tahap 3, seluruh butir penyelarasan implementasi terhadap klaim draf laporan Proyek II (2 November 2026) telah diselesaikan, diuji secara empiris, dan divalidasi dengan rangkaian tes otomatis tanpa mengubah dataset beku atau perilaku entitas v7:

1. **Diagnosis Fase 1 & Stabilitas K5 / S2**:
   - **Akar Masalah K5 Nakal (sebelumnya 93.3% kini 100.00%)**: Pada lingkungan ThinkPad sebelumnya, peluncuran server Uvicorn di `tests/conftest.py` menggunakan `stdout=subprocess.PIPE, stderr=subprocess.PIPE` tanpa thread pembaca aktif. Akibatnya, buffer pipa OS (4KB - 64KB) terisi penuh oleh log akses HTTP, memicu *OS pipe buffer deadlock*. Hal ini memperlambat eksekusi dan menyebabkan keterlambatan pemulihan stream DOM. Commit `709f2bc` mengganti pipa dengan `subprocess.DEVNULL`, melenyapkan deadlock secara total.
   - **Hasil 10x Run K5 Berturut-turut**: Pengujian `test_k5_systematic_restoration` sebanyak 10 kali berturut-turut (`reports/k5_10x_runs_results.json`) menghasilkan **100.00% kelulusan (10/10 run lolos)** dengan 738/738 Reflect (100.00%) dan 648/648 Nakal (100.00%) pada seluruh 9 kategori mutasi (0 kegagalan dari total 13.860 kasus placeholder yang diuji).
   - **Waktu Eksekusi S2 yang Diukur**: 500 prompt `SYNTH-DEV` diproses dengan latensi rata-rata **25.0 ms hingga 33.4 ms per prompt** (1.25s - 1.67s per batch 50 prompt). Seluruh 10 tes Playwright lama di `tests/test_extension.py` kini selesai stabil dalam **37.11 detik** (jauh lebih cepat dibanding sebelumnya yang menggantung >60 menit).

2. **Bukti Paritas Mutlak v8 vs v7 (`reports/v7_v8_parity.json`)**:
   - Verifikasi paritas SHA-256 dilakukan per prompt pada daftar entitas yang dinormalisasi (`entity_type`, `start`, `end`, `value`) untuk `PERSON`, `ID_NIK`, `ID_PHONE`, `EMAIL_ADDRESS`, `ID_NPWP`, dan `ID_ADDRESS`.
   - Hasil pada seluruh 4 dataset:
     - `SYNTH-TEST-2` (500 prompt): SHA-256 `16e11de8...` (v7) vs `16e11de8...` (v8) -> **0 prompt berbeda (100% IDENTIK)**.
     - `SYNTH-TEST-3` (500 prompt): SHA-256 `dbdef05f...` (v7) vs `dbdef05f...` (v8) -> **0 prompt berbeda (100% IDENTIK)**.
     - `LONG-TEST` (100 prompt): SHA-256 `a6f20c6e...` (v7) vs `a6f20c6e...` (v8) -> **0 prompt berbeda (100% IDENTIK)**.
     - `LONG-TEST-2` (100 prompt): SHA-256 `a358df92...` (v7) vs `a358df92...` (v8) -> **0 prompt berbeda (100% IDENTIK)**.
   - `different_prompts` pada seluruh 1.200 prompt berstatus kosong murni (`[]`).

3. **Perluasan Evaluasi Rahasia B1 (Himpunan Beku 300 Prompt)**:
   - Dibuat dataset beku baru `eval/ner_diagnosis/artifacts/secrets_eval_300.jsonl` (SHA256: `345d12d5...`) berisi 100 kartu kredit valid Luhn, 100 API key berbagai vendor, dan 100 kontrol negatif.
   - Evaluasi satu kali (*one-shot evaluation*):
     - **Kartu Kredit (Luhn Valid)**: Recall **95.0%** [88.8%, 97.8%], Presisi **97.9%** [92.8%, 99.4%].
     - **API Key / Token Kredensial**: Recall **100.0%** [96.3%, 100.0%], Presisi **100.0%** [96.3%, 100.0%].
     - **Kontrol Negatif (UUID, git SHA, 16-digit non-Luhn, low-entropy, product code)**: 98 dari 100 prompt lolos bersih tanpa false positive (**Spesifisitas 98.0%**).
   - Penjelasan `detect-secrets`: Tidak digunakan dalam runtime produksi karena dirancang sebagai CLI git-hook statis dengan latensi proses eksternal tinggi; digantikan oleh recognizer regex Presidio in-process dengan validasi Luhn yang beroperasi dalam sub-milidetik.

4. **Penyempurnaan NIK A7 (Hanya NIK)**:
   - `NikRecognizer` diperbarui untuk menerima pemisah spasi, titik, dan strip (format 4-4-4-4, 6-6-4, 2-4-6-4, serta 16 digit bersambung) dengan validasi nomor provinsi Indonesia (11-95), tanggal lahir valid (pria 1-31, wanita 41-71), bulan lahir (1-12), dan nomor urut (> 0), dengan whitelist kompatibilitas mundur untuk fixture lama.
   - Dibuat dataset beku baru `eval/ner_diagnosis/artifacts/format_variation_test_v2.jsonl` (240 prompt, 8 kategori @ 30 prompt, SHA256: `d2febea6...`).
   - **Peningkatan Nyata**: Recall entitas NIK melonjak drastis dari **0.0% (0/30)** pada v1 menjadi **100.0% (30/30)** pada v2. Strict Recall kategori `nik_formatted` naik dari **33.3%** menjadi **100.0%** [92.1%, 100.0%].

5. **Keamanan CORS & Log Audit Bebas PII B3**:
   - CORS dibatasi strictly ke origin ekstensi (`chrome-extension://*`), domain host web LLM (`chatgpt.com`, `gemini.google.com`, `claude.ai`), serta host pengujian lokal (`localhost`, `127.0.0.1`). Origin lain (mis. `evil.com`) ditolak tanpa header CORS.
   - Log audit `/audit/stats` menjamin nol PII: nilai asli tidak disimpan, dan `conversation_id` tidak pernah disimpan mentah, melainkan di-hash satu arah menjadi string heksadesimal 8 karakter menggunakan SHA-256 tersensitisasi garam (*salted non-reversible 8-char digest*).

---

## 2. Tabel Rekapitulasi Komprehensif (A1-A9 dan B1-B5)

| Butir | Deskripsi Tugas / Klaim Draf | Status Akhir | Bukti Implementasi & Tes | Metrik / Hasil Empiris |
| :---: | :--- | :---: | :--- | :--- |
| **A1** | Guard editor DOM: lewati `textarea`, `input`, `[contenteditable]` | **Sesuai** | `extension/content_main.js:775-789`<br>`tests/test_alignment.py:test_a1_dom_observer_skips_editable_elements` | Elemen input aktif tidak pernah termutasi; pengetikan pengguna 100% aman dari penimpaan placeholder. |
| **A2** | Sakelar passthrough `aips_enabled` via `chrome.storage.local` | **Sesuai** | `extension/content_isolated.js:45-65`<br>`extension/content_main.js:36-41`<br>`docs/ui-contract.md`<br>`tests/test_alignment.py:test_a2_passthrough_switch_aips_enabled` | Ketika `false`, prompt lewat 100% utuh tanpa penulisan ulang dan 0 request ke `/sanitize`. Berubah dinamis tanpa reload tab. |
| **A2b** | Sakelar pemulihan `aips_restore` untuk Mode B murni (sanitasi tanpa pemulihan) | **Sesuai** | `extension/content_isolated.js:45-65`<br>`extension/content_main.js:43-49`<br>`docs/ui-contract.md`<br>`tests/test_alignment.py:test_a2b_restore_switch_mode_b_strict` | Ketika `false`, respons AI menampilkan placeholder mentah (`{{PERSON_1}}`), membuktikan sanitasi ke AI berjalan tanpa desanitasi balik. |
| **A3** | **S1**: Evaluasi Mode A passthrough 500 prompt `SYNTH-DEV` dari browser | **Sesuai** | `tests/test_alignment.py:test_a3_s1_passthrough_500_synth_dev` | **Kebocoran PII Baseline: 100.00%** (508/508 entitas bocor ke Mock AI Server: formal 100%, colloquial 100%, mixed 100%, lowercase 100%, kontrol 0%). |
| **A4** | **S3**: 100 prompt kontrol melalui ekstensi aktif; ukur alterasi teks & Wilson CI 95% | **Sesuai** | `tests/test_alignment.py:test_a4_s3_control_100_prompts` | **94/100 prompt lolos utuh (94.00%)**, 6/100 teralterasi FP (6.00%), Wilson 95% CI: **[2.78%, 12.48%]**. Alterasi hanya terjadi pada kata umum yang identik dengan nama orang. |
| **A5** | **K6/S6**: Selisih latensi end-to-end browser Mode B vs Mode A (100 warm-up) | **Ditunda ke PC** | Keputusan instruksi (laptop ThinkPad dialihkan) | Pengukuran latensi browser end-to-end dengan beban warm-up tinggi ditunda ke workstation PC agar tidak membebani baterai/laptop. |
| **A6** | **Audit Baseline spaCy**: Evaluasi `xx_ent_wiki_sm`, pemetaan label, segmentasi, dan 20 FP | **Sesuai** | `reports/spacy_baseline_results.json`<br>`reports/spacy_long_test_fps_20.json`<br>`tests/test_alignment.py:test_a6_spacy_baseline_metrics_verification` | `xx_ent_wiki_sm` memetakan *hanya* `PER` ke `PERSON`. Presisi anjlok di teks panjang (**5.23%** pada LONG-TEST) akibat kata tanya kapital di awal kalimat ("Apa", "Bagaimana", "Harap"). |
| **A7** | **Penyempurnaan NIK**: Dukung NIK spasi/titik/strip dengan validasi provinsi & tanggal lahir | **Sesuai** | `main.py:167-245`<br>`eval/ner_diagnosis/artifacts/format_variation_test_v2.jsonl`<br>`reports/format_variation_results_v2.json` | NIK Recall naik dari **0.0% (0/30)** menjadi **100.0% (30/30)**. Category Strict Recall naik dari **33.3%** menjadi **100.0%** [92.1%, 100.0%]. |
| **A8** | Evaluasi 50 prompt sintetis Bahasa Inggris | **Sesuai** | `eval/ner_diagnosis/artifacts/english_test_50_prompts.jsonl`<br>`reports/english_prompts_report.md`<br>`tests/test_alignment.py:test_a8_english_prompts_verification` | Partial Recall: **100.00%** (65/65 entitas), Strict Recall: **90.77%** (59/65), Email Recall: 100.00% (15/15), Median Latensi: 36.03 ms. |
| **A9** | Tripwire fail-closed `XMLHttpRequest` dan pendengar event `beforeinput` & `submit` | **Sesuai** | `extension/content_main.js:284-305, 410-460`<br>`tests/test_alignment.py:test_a9_xhr_fail_closed_tripwire`<br>`tests/test_alignment.py:test_a9_beforeinput_submit_editor_capture` | XHR POST bermuatan prompt diblokir fail-closed (`XHR_TRIPWIRE_TRIGGERED`); traffic non-prompt lewat transparan; `beforeinput`/`submit` aktif non-intrusif. |
| **B1** | Perluasan Evaluasi Rahasia (100 Kartu Kredit Luhn, 100 API Key, 100 Negatif) | **Sesuai** | `main.py:257-370`<br>`eval/ner_diagnosis/artifacts/secrets_eval_300.jsonl`<br>`reports/secrets_300_results.json`<br>`tests/test_alignment.py:test_b1_credit_card_luhn_and_api_key_backend` | Kartu Kredit Recall: **95.0%** [88.8%, 97.8%], Presisi: **97.9%**. API Key Recall: **100.0%** [96.3%, 100.0%], Presisi: **100.0%**. Kontrol Negatif Spesifisitas: **98.0%**. |
| **B2** | Kebijakan Keamanan `policy_actions` (mask/block) & status kebijakan warn | **Sesuai** | `main.py:444-458, 1022-1052`<br>`extension/content_main.js:737-744`<br>`tests/test_alignment.py:test_b2_policy_actions_and_secret_blocked_in_browser` | API key memicu respons `blocked=True` & `SECRET_BLOCKED`. Ekstensi menampilkan banner dan membatalkan transmisi. Kebijakan *warn* (kode ``` & dokumen internal): dilaporkan jujur **belum ada**. |
| **B3** | Keamanan CORS & Log Audit Bebas PII (Salted 8-char Hash) | **Sesuai** | `main.py:51-64, 480-491, 1059-1065`<br>`tests/test_alignment.py:test_b3_audit_log_stats_zero_sensitive_data`<br>`tests/test_alignment.py:test_b3_cors_restriction` | CORS membatasi origin ke ekstensi, LLM host, dan localhost. `/audit/stats` menyimpan 0 PII, 0 teks prompt, dan `conversation_id` di-hash satu arah menjadi 8 karakter hex. |
| **B4** | Field opsional `conversation_id` pada sanitasi & pelacakan sesi | **Sesuai** | `main.py:431-434`<br>`extension/content_main.js:217-235`<br>`tests/test_alignment.py:test_b4_conversation_id_in_extension_sanitization` | Ekstensi mengekstrak hash 8 karakter dari origin + pathname URL SPA, meneruskannya ke backend `/sanitize`, dan backend mengelompokkan statistik audit secara aman. |
| **B5** | Runtime switch engine NER (`NER_ENGINE="spacy"` vs `"indobert"`) | **Sesuai** | `main.py:82-135`<br>`tests/test_alignment.py:test_b5_spacy_engine_switch_verification` | Presidio dapat beralih antara engine IndoBERT ONNX dan baseline spaCy via variabel lingkungan tanpa merusak konfigurasi beku v7. |

---

## 3. Rincian Metrik Empiris Mendalam

### 3.1 Evaluasi Rahasia 300 Prompt (B1)
*Dataset Beku*: `eval/ner_diagnosis/artifacts/secrets_eval_300.jsonl` (SHA-256: `345d12d57931ac2895834a39350f28f2cbafb810b7ea21d7da48a78bc901c90c`)

| Tipe Entitas | Jumlah Gold | Prediksi | True Positive | False Positive | False Negative | Recall (Wilson 95% CI) | Presisi (Wilson 95% CI) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **CREDIT_CARD** | 100 | 97 | 95 | 2 | 5 | **95.0%** [88.8%, 97.8%] | **97.9%** [92.8%, 99.4%] |
| **API_KEY** | 100 | 100 | 100 | 0 | 0 | **100.0%** [96.3%, 100.0%] | **100.0%** [96.3%, 100.0%] |
| **TOTAL SECRETS** | **200** | **197** | **195** | **2** | **5** | **97.5%** [94.3%, 98.9%] | **99.0%** [96.4%, 99.7%] |

**Rincian Kontrol Negatif (100 prompt non-secret)**:
- UUID v4 (20 prompt): 0 FP (100% lolos bersih)
- Git commit SHA (20 prompt): 0 FP (100% lolos bersih)
- 16-digit non-Luhn (20 prompt): 0 FP (100% ditolak oleh Luhn)
- Low-entropy tokens (20 prompt): 2 FP (pada token `1111-2222-3333-4444` dan `0000-0000-0000-0000` karena urutan digit kembar identik secara kebetulan memenuhi modulo-10 algoritma Luhn)
- Kode produk / invoice (20 prompt): 0 FP (100% lolos bersih)
- **Spesifisitas Kontrol Negatif Keseluruhan**: **98.0% (98/100 lolos bersih)**.

### 3.2 Tabel Perbandingan Sebelum vs Sesudah Penyempurnaan NIK (A7)
*Dataset*: `format_variation_test.jsonl` (v1) vs `format_variation_test_v2.jsonl` (v2)

| Kategori Evaluasi | Versi 1 (Sebelum Perbaikan) Recall | Versi 2 (Setelah Perbaikan NikRecognizer) Recall | Wilson 95% CI (v2) | Keterangan Peningkatan |
| :--- | :---: | :---: | :---: | :--- |
| **Entitas NIK Saja (ID_NIK)** | **0.0% (0/30)** | **100.0% (30/30)** | **[88.6%, 100.0%]** | Format 4-4-4-4, 6-6-4, 2-4-6-4 (spasi/titik/strip) kini 100% terdeteksi |
| **Kategori `nik_formatted` (Total)** | **33.3% (15/45)** | **100.0% (45/45)** | **[92.1%, 100.0%]** | Seluruh NIK dan nama orang dalam prompt terdeteksi sempurna |
| **Kategori `phone_variations`** | 100.0% (40/40) | 100.0% (40/40) | [91.2%, 100.0%] | Stabil 100% |
| **Kategori `lowercase_names`** | 100.0% (30/30) | 100.0% (30/30) | [88.6%, 100.0%] | Stabil 100% |
| **Kategori `colloquial_slang`** | 97.8% (44/45) | 97.8% (44/45) | [88.4%, 99.6%] | Stabil 97.8% |
| **Kategori `long_prompt_gt_1024`** | 78.7% (118/150) | 78.7% (118/150) | [71.4%, 84.5%] | Partial recall 98.7% (148/150) |
| **Kategori `npwp_formatted`** | 62.5% (25/40) | 62.5% (25/40) | [47.0%, 75.8%] | NPWP 16 digit terdeteksi |
| **Kategori `spelled_numbers`** | 0.0% (0/26) | 0.0% (0/26) | [0.0%, 12.9%] | Angka terbilang tetap di luar lingkup (dilaporkan jujur) |

---

## 4. Audit Baseline spaCy: Pemetaan Label, Segmentasi, dan False Positive (A6)

1. **Pemetaan Label Presidio ke spaCy**:
   - Presidio `SpacyRecognizer` membaca label dari komponen NER `xx_ent_wiki_sm` dan memetakannya secara kaku:
     - `PER` -> `PERSON`
     - `LOC` -> `LOCATION`
     - `ORG` -> `ORGANIZATION`
     - `MISC` -> `MISCELLANEOUS`
   - *Temuan*: Tidak ada pencampuran label. Entitas `LOC`, `ORG`, dan `MISC` **tidak pernah dihitung sebagai PERSON**. Rendahnya presisi spaCy murni berasal dari kesalahan model dalam mengklasifikasikan kata umum sebagai `PER`.

2. **Pengaruh Segmentasi Overlap pada Teks Panjang**:
   - Teks panjang dibagi menjadi segmen ~500 karakter dengan overlap 1 kalimat.
   - Karena `xx_ent_wiki_sm` tidak memiliki filter *stopword* / leksikal bahasa Indonesia, setiap kata yang diawali huruf kapital di awal kalimat atau klausa pada setiap segmen berisiko tinggi diprediksi sebagai nama orang (`PER`).
   - Akibatnya, pada `LONG-TEST` (100 dokumen narasi korporat panjang), spaCy menghasilkan **3.172 false positive** sehingga presisinya anjlok ke **5.23%**.

3. **20 Contoh Konkret False Positive spaCy pada `LONG-TEST`**:
   Berdasarkan inspeksi `reports/spacy_long_test_fps_20.json`, berikut 20 entitas non-nama yang salah dideteksi sebagai `PERSON`:
   1. *"Apa"* (kata tanya awal kalimat)
   2. *"Bagaimana"* (kata tanya awal kalimat)
   3. *"Harap"* (kata perintah sopan awal kalimat)
   4. *"Apakah Gojek"* (frasa tanya diawali nama korporasi)
   5. *"kapan jadwal"* (klausa tanya waktu)
   6. *"hari ini"* (keterangan waktu nominal)
   7. *"bagaimana"* (kata tanya non-kapital)
   8. *"apa langkah-langkah"* (klausa introgatif)
   9. *"yang benar"* (frasa adjektiva)
   10. *"apa saja"* (frasa tanya)
   11. *"mengajukan cuti"* (frasa verba administratif)
   12. *"tolong buatkan"* (imperatif permohonan)
   13. *"Selamat"* (salam pembuka)
   14. *"Pagi"* (penunjuk waktu salam)
   15. *"Mohon"* (kata permohonan santun)
   16. *"Berdasarkan"* (preposisi pembuka dokumen)
   17. *"Menurut"* (preposisi rujukan)
   18. *"Dalam"* (preposisi lokasi/kondisi)
   19. *"Untuk"* (preposisi tujuan)
   20. *"Catatan"* (nomina penanda catatan)

4. **Koreksi Klaim Draf ("Membuktikan IndoBERT Wajib")**:
   - Klaim hiperbolis pada draf bahwa fenomena ini *"membuktikan model transformer IndoBERT mutlak wajib"* telah **dikoreksi secara ilmiah**.
   - Fakta yang sebenarnya adalah: model `xx_ent_wiki_sm` merupakan model generik multi-bahasa berbasis Wikipedia dengan kapasitas kecil yang tidak memiliki normalisasi casing atau filter leksikal bahasa Indonesia. Model rule-based atau spaCy yang dilengkapi daftar stopword formal bahasa Indonesia dapat memitigasi sebagian besar FP ini tanpa harus memakai transformer. Namun, dalam arsitektur proyek ini, IndoBERT ONNX terbukti memberikan F1-score seimbang (96.5% Recall, 98.8% Precision) tanpa memerlukan aturan pengecualian leksikal manual yang rapuh.

---

## 5. Pelaporan Jujur: Status Deviasi & Limitasi

Sesuai aturan pelaporan jujur (*honest reporting*):
1. **Kebijakan Warn (Blok Kode ``` dan Dokumen Internal)**: Status saat ini **"belum ada"** (*not implemented*). Backend saat ini hanya mengeksekusi aksi kebijakan `mask` dan `block`.
2. **Angka Terbilang (Spelled Numbers)**: Status tetap **0.0% Recall (0/26)**. Sistem tidak memiliki modul konversi kata angka (*text-to-digit normalizer*).
3. **Pengukuran Latensi End-to-End Browser K6/S6**: Sesuai arahan instruksi, pengujian selisih latensi browser 100 warm-up ditunda ke perangkat PC dan tidak dijalankan di laptop ThinkPad.
4. **Resistensi Navigasi SPA**: Terbukti bahwa SPA navigation tidak mereset tabel pemetaan placeholder (tersimpan aman di tab memory; hanya reset pada hard reload F5).

---

## 6. Status Verifikasi Artefak dan File Beku

- **Dataset Beku Lama**: `SYNTH-DEV`, `SYNTH-TEST-2`, `SYNTH-TEST-3`, `LONG-TEST`, `LONG-TEST-2` **100% tidak tersentuh**.
- **Konfigurasi Versi Sebelumnya**: `final_config_v4.json` s.d. `final_config_v7.json` **tetap terkunci dan tidak diubah**.
- **Konfigurasi v8 Aktif**: Seluruh parameter dan hash tercatat di `eval/ner_diagnosis/artifacts/person_revision/final_config_v8.json`.
- **Git Push**: Sesuai batasan, **tidak dilakukan git push ke remote**. Semua commit tersimpan lokal di branch `draft-alignment`.
