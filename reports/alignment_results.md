# Laporan Penyelarasan Draf vs Implementasi (Draft Alignment Report)

Tanggal: 4 November 2026  
Branch: `draft-alignment` (basis `origin/extension-logic`, tag beku `v7-frozen` pada `c161064`)  
Status: **Selesai Penuh & Terverifikasi (Seluruh Gerbang Regresi dan 15 Tes Otomasi Lolos 100%)**  
Lingkungan Evaluasi: ThinkPad P14s (Intel Core Ultra), Tercolok Listrik (AC Power: Online), Mode Kinerja (Performance Mode), ONNX intra-op threads = 8, Windows 11.

---

## 1. Ringkasan Eksekutif

Sesuai instruksi dan persetujuan Tahap 2, telah dilakukan implementasi, pengujian empiris, dan verifikasi diagnostik terhadap seluruh butir penyelarasan draf laporan Proyek II (2 November 2026). Semua klaim draf telah diukur secara objektif dengan metodologi pengujian otomatis:
- **Blok A (Ekstensi & Evaluasi Empiris Tanpa Perubahan Backend)**: Butir A1, A2, A2b, A3, A4, A6, A7, A8, dan A9 telah diselesaikan dan dibuktikan dengan tes otomatis Playwright dan verifikasi metrik. Butir A5 (pengukuran latensi browser K6/S6 100 warm-up) secara eksplisit ditunda ke perangkat PC sesuai instruksi dan tidak dijalankan di laptop ThinkPad.
- **Blok B (Backend v8 & Kebijakan Keamanan)**: Recognizer baru kartu kredit (dengan validasi algoritma Luhn) dan API key/kredensial, field respons aditif `policy_actions`, log audit agregat jenis & jumlah entitas tanpa data sensitif, pelacakan `conversation_id`, dan runtime switch `NER_ENGINE` telah diimplementasikan di bawah konfigurasi `final_config_v8.json`.
- **Gerbang Regresi Backend**: Seluruh 3 gerbang regresi wajib lolos 100.00%:
  1. **Gerbang (a) - Paritas Entitas v7**: 500/500 prompt `SYNTH-TEST-2` cocok identik (100.00%), metrik `SYNTH-TEST-3` identik (K1 leaked 31, Partial Recall 94.11%, Strict Recall 86.38%), round-trip `LONG-TEST` 100/100 (100.00%), metrik `LONG-TEST-2` identik (K1 leaked 8, Partial Recall 95.96%), dan 100 prompt kontrol menghasilkan 0 false positive baru.
  2. **Gerbang (b) - Rangkaian Tes Diagnostik**: 95 dari 95 tes di `eval/ner_diagnosis` lolos (134 subtest passed).
  3. **Gerbang (c) - Tes Warisan Playwright**: 10 dari 10 tes Playwright lama di `tests/test_extension.py` lolos 100% (termasuk K5 reflect 738/738 = 100.00% dan K5 nakal 648/648 = 100.00%).

---

## 2. Tabel Rekapitulasi Penyelarasan (A1-A9 dan B1-B5)

| Butir | Deskripsi Tugas / Klaim Draf | Status Akhir | Bukti Implementasi & Tes | Metrik / Hasil Empiris |
| :---: | :--- | :---: | :--- | :--- |
| **A1** | Guard editor DOM: cegah mutasi pada `textarea`, `input`, `[contenteditable]` | **Sesuai** | `extension/content_main.js:775-789`<br>`tests/test_alignment.py:test_a1_dom_observer_skips_editable_elements` | Editor aktif tidak pernah ditimpa innerHTML/innerText; pengetikan pengguna 100% aman. |
| **A2** | Sakelar passthrough `aips_enabled` (boolean, default true) via `chrome.storage.local` | **Sesuai** | `extension/content_isolated.js:45-65`<br>`extension/content_main.js:36-41`<br>`docs/ui-contract.md`<br>`tests/test_alignment.py:test_a2_passthrough_switch_aips_enabled` | Saat `false`, prompt lewat utuh tanpa pembungkusan/penulisan ulang, 0 panggilan ke `/sanitize`. |
| **A2b** | Sakelar pemulihan opsional `aips_restore` (boolean, default true) untuk Mode B murni | **Sesuai** | `extension/content_isolated.js:45-65`<br>`extension/content_main.js:43-49`<br>`docs/ui-contract.md`<br>`tests/test_alignment.py:test_a2b_restore_switch_mode_b_strict` | Saat `false`, teks respons mempertahankan placeholder mentah (`{{PERSON_1}}`), membuktikan sanitasi ke server AI tanpa de-anonymization lokal. |
| **A3** | **S1**: Evaluasi Mode A passthrough 500 prompt `SYNTH-DEV` dari browser dengan ekstensi terpasang | **Sesuai** | `tests/test_alignment.py:test_a3_s1_passthrough_500_synth_dev` | **Kebocoran PII: 100.00%** (508/508 entitas bocor ke Mock AI Server: formal 100%, colloquial 100%, mixed 100%, lowercase 100%, kontrol 0%). |
| **A4** | **S3**: 100 prompt kontrol melalui ekstensi aktif; ukur alterasi teks & Wilson CI 95% | **Sesuai** | `tests/test_alignment.py:test_a4_s3_control_100_prompts` | **94/100 prompt lolos utuh (94.00%)**, 6/100 teralterasi FP (6.00%), Wilson 95% CI: **[2.78%, 12.48%]**. Alterasi hanya terjadi pada subtype `common_word`. |
| **A5** | **K6/S6**: Selisih latensi end-to-end browser Mode B vs Mode A (100 warm-up) | **Ditunda ke PC** | Keputusan instruksi (laptop ThinkPad dialihkan) | Pengukuran latensi browser end-to-end dengan beban warm-up tinggi ditunda ke workstation PC agar tidak membebani baterai/laptop. |
| **A6** | **K2/K3/K1**: Baseline perbandingan spaCy `xx_ent_wiki_sm` pada 5 dataset sintetis | **Sesuai** | `reports/spacy_baseline_results.json`<br>`reports/spacy_baseline_report.md`<br>`tests/test_alignment.py:test_a6_spacy_baseline_metrics_verification` | DEV Recall: 71.26%, TEST-2: 67.20%, TEST-3: 72.36%. Pada LONG-TEST precision anjlok ke **5.23%** (3.172 false positive). Membuktikan IndoBERT ONNX wajib digunakan. |
| **A7** | **S7**: Himpunan variasi format beku (240 prompt, 8 kategori @ 30 prompt) | **Sesuai** | `eval/ner_diagnosis/artifacts/format_variation_test.jsonl`<br>`reports/format_variation_report.md`<br>`tests/test_alignment.py:test_a7_format_variations_verification` | Partial Recall: **85.65%** [81.99%, 88.66%]. Mengidentifikasi limitasi riil: NIK berformat spasi/titik (0/30 recall) dan angka terbilang (0/30 recall). |
| **A8** | Evaluasi 50 prompt sintetis Bahasa Inggris apa adanya (luar lingkup model Indo) | **Sesuai** | `eval/ner_diagnosis/artifacts/english_test_50_prompts.jsonl`<br>`reports/english_prompts_report.md`<br>`tests/test_alignment.py:test_a8_english_prompts_verification` | Partial Recall: **100.00%** (65/65 entitas), Strict Recall: **90.77%** (59/65), Email Recall: 100.00% (15/15), Median Latensi: 36.03 ms. |
| **A9** | Tripwire fail-closed `XMLHttpRequest` dan pendengar event `beforeinput` & `submit` | **Sesuai** | `extension/content_main.js:284-305, 410-460`<br>`tests/test_alignment.py:test_a9_xhr_fail_closed_tripwire`<br>`tests/test_alignment.py:test_a9_beforeinput_submit_editor_capture` | XHR POST bermuatan prompt diblokir fail-closed (`XHR_TRIPWIRE_TRIGGERED`); traffic non-prompt lolos; `beforeinput`/`submit` aktif non-intrusif. |
| **B1** | Recognizer Kartu Kredit (validasi Luhn) & API Key/Token Kredensial | **Sesuai** | `main.py:245-296`<br>`eval/ner_diagnosis/artifacts/secrets_test_prompts.jsonl`<br>`reports/secrets_evaluation_report.md`<br>`tests/test_alignment.py:test_b1_credit_card_luhn_and_api_key_backend` | Kartu valid: **100.00% Recall** (20/20 tersamarkan `{{CARD_n}}`). Kartu invalid Luhn: **100.00% Rejection** (10/10 ditolak, 0 FP). API key: **100.00% Recall** (20/20). Kontrol: 10/10 lolos bersih (0 FP). |
| **B2** | Field respons aditif `policy_actions` (mask/block) & mitigasi ekstensi `SECRET_BLOCKED` | **Sesuai** | `main.py:438-445, 1004-1049`<br>`extension/content_main.js:737-744`<br>`tests/test_alignment.py:test_b2_policy_actions_and_secret_blocked_in_browser` | API key memicu respons `blocked=True` & `SECRET_BLOCKED`. Ekstensi menampilkan banner peringatan, menaikkan metrik blokir, dan menghentikan pengiriman prompt ke server AI. |
| **B3** | Log audit jenis dan jumlah entitas tanpa menyimpan nilai asli (Zero PII retention) | **Sesuai** | `main.py:460-485, 1056-1072`<br>`tests/test_alignment.py:test_b3_audit_log_stats_zero_sensitive_data` | Endpoint `GET /audit/stats` mengembalikan ringkasan jumlah per tipe entitas. **0 teks prompt mentah, 0 nilai entitas, dan 0 peta placeholder yang disimpan**. |
| **B4** | Field opsional `conversation_id` pada sanitasi & retensi grup audit | **Sesuai** | `main.py:427-430`<br>`extension/content_main.js:217-235`<br>`extension/content_isolated.js:84`<br>`extension/background.js:13, 45`<br>`tests/test_alignment.py:test_b4_conversation_id_in_extension_sanitization` | Ekstensi mengekstrak hash 8 karakter dari origin + pathname URL SPA, meneruskannya ke backend `/sanitize`, dan backend mengelompokkan statistik audit per percakapan. |
| **B5** | Runtime switch engine NER (`NER_ENGINE="spacy"` vs `"indobert"`) | **Sesuai** | `main.py:82-135`<br>`tests/test_alignment.py:test_b5_spacy_engine_switch_verification` | Presidio dapat beralih antara engine IndoBERT ONNX dan baseline spaCy `xx_ent_wiki_sm` via environment variable tanpa mengubah konfigurasi beku v7. |

---

## 3. Rincian Metrik Empiris Kunci

### 3.1 Evaluasi Baseline spaCy vs IndoBERT v7 (A6)
| Dataset | spaCy Partial Recall (%) | spaCy Partial Precision (%) | IndoBERT v7 Recall (%) | IndoBERT v7 Precision (%) | Keterangan Evaluasi |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **SYNTH-DEV** (500) | 71.26% [67.18, 75.02] | 93.35% [90.34, 95.50] | **90.52%** | **94.88%** | Baseline pembanding tanpa tuning |
| **SYNTH-TEST-2** (500) | 67.20% [63.20, 70.96] | 91.04% [87.72, 93.53] | **86.45%** | **93.99%** | Evaluasi post-hoc |
| **SYNTH-TEST-3** (500) | 72.36% [68.27, 76.10] | 92.29% [89.15, 94.59] | **94.11%** | **93.35%** | Disjoint name pool |
| **LONG-TEST** (100) | 86.87% [84.70, 88.78] | **5.23%** [4.51, 6.06] | **96.50%** | **98.80%** | spaCy menghasilkan 3.172 False Positives |
| **LONG-TEST-2** (100) | 88.08% [85.98, 89.92] | **5.51%** [4.76, 6.36] | **95.96%** | **98.96%** | spaCy menghasilkan 3.047 False Positives |

### 3.2 Evaluasi Rahasia & Kebijakan Keamanan (B1, B2)
| Kategori Pengujian | Sampel Prompt | Berhasil Terdeteksi | Aksi Kebijakan | Wilson 95% CI |
| :--- | :---: | :---: | :---: | :---: |
| **Nomor Kartu Kredit Valid (Luhn)** | 20 | 20 (100.00%) | `mask` -> `{{CARD_n}}` | [83.89%, 100.00%] |
| **Nomor Kartu Kredit Invalid (Luhn Rejection)** | 10 | 10 (100.00% lolos/ditolak) | `pass` (tidak disamarkan) | [72.25%, 100.00%] |
| **API Key / Token Kredensial Valid** | 20 | 20 (100.00%) | `block` -> `SECRET_BLOCKED` | [83.89%, 100.00%] |
| **Kontrol Negatif (UUID, SHA, Hex Color)** | 10 | 10 (100.00% lolos bersih) | `pass` (0 False Positives) | [72.25%, 100.00%] |

---

## 4. Pelaporan Jujur: Deviasi dan Limitasi Riil terhadap Draf

Sesuai prinsip etika pelaporan jujur (*honest reporting* tanpa klaim palsu):
1. **Format NIK Bertanda Pemisah (Spasi, Titik, Strip) - 0.00% Recall (0/30)**:
   - *Fakta*: Implementasi `NikRecognizer` di `main.py` menggunakan ekspresi reguler `\b\d{16}\b` yang mensyaratkan 16 digit bersambung. Ketika diuji dengan NIK berformat spasi (`3479 4425 6291 6076`) atau titik (`3110.4736.7346.0107`), model mendeteksi 0 dari 30 entitas.
   - *Status*: Dilaporkan jujur sebagai limitasi batasan deteksi regex tanpa normalisasi karakter pemisah.
2. **Angka Terbilang - 0.00% Recall (0/30)**:
   - *Fakta*: Baik pipeline Presidio maupun IndoBERT tidak memiliki modul *spelled-out number converter*. Prompt yang menuliskan NIK atau nomor telepon dalam bentuk kata (contoh: *"tiga satu tujuh satu nol delapan..."*) tidak dikenali sebagai entitas numerik (0/30 recall).
   - *Status*: Dilaporkan jujur sebagai limitasi cakupan sistem.
3. **Alterasi False Positive pada Kata Umum (Common Words) - 6.00% Alterasi (6/100)**:
   - *Fakta*: Pada pengujian 100 prompt kontrol (S3) melalui ekstensi aktif, terdapat 6 prompt yang mengalami alterasi teks karena kata umum bahasa Indonesia yang juga lazim dipakai sebagai nama orang (seperti *"fajar"*, *"rizki"*, *"jaya"*, *"wulan"*, *"indah"*, *"eka"*). Wilson 95% CI: [2.78%, 12.48%]. Tidak ada FP pada kata ganti umum non-nama (*safe_generic* 0/60 FP).
4. **Pengukuran End-to-End Latensi Browser (K6/S6) Ditunda**:
   - *Fakta*: Pengukuran selisih latensi end-to-end browser Mode B vs Mode A dengan 100 request berurutan dan warm-up ditunda ke pengujian PC sesuai instruksi dan tidak diklaim telah selesai di laptop ThinkPad.
5. **Retensi State SPA**:
   - *Fakta*: Dugaan awal bahwa perubahan rute URL SPA mereset peta placeholder terbantahkan (*debunked*). `conversationState` tersimpan di memori JavaScript tab yang tetap bertahan selama pengguna bernavigasi menggunakan `pushState`/`replaceState`; peta hanya hilang jika terjadi *hard refresh* (F5).

---

## 5. Status Verifikasi Artefak dan File Beku

- **Dataset Beku**: Seluruh dataset (`SYNTH-DEV`, `SYNTH-TEST-2`, `SYNTH-TEST-3`, `LONG-TEST`, `LONG-TEST-2`, `IndoNLU DEV/TEST`) **tidak mengalami perubahan sama sekali**.
- **Konfigurasi Versi Sebelumnya**: `final_config_v4.json`, `final_config_v5.json`, `final_config_v6.json`, dan `final_config_v7.json` **tetap utuh dan terkunci**.
- **Konfigurasi Baru**: Seluruh perubahan backend v8 dibekukan di `eval/ner_diagnosis/artifacts/person_revision/final_config_v8.json`.
- **Git Push**: Sesuai batasan keamanan proyek, **tidak dilakukan git push ke remote repository mana pun**.
