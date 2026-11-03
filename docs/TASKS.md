# Status & Daftar Tugas Proyek AI-PromptSecurity

Dokumen ini adalah acuan resmi status proyek dan daftar tugas terperinci (*work breakdown*) untuk sistem proteksi prompt privasi AI (**AI-PromptSecurity** / *AI Privacy Shield*). Dokumen disusun agar rekan tim pengembang antarmuka (**[Rekan UI]**) dan pengembang backend/logika (**[Himendra]**) memiliki kejelasan batas kerja, antarmuka kontrak, dan syarat selesai (*completion criteria*) yang terverifikasi tanpa ambigu.

---

## 1. Ringkasan Status Proyek & Indikator K1–K8 serta S1–S8

Sistem AI-PromptSecurity telah menyelesaikan implementasi fondasi backend v7 (engine `cahya/bert-base-indonesian-NER` dengan akselerasi ONNX FP32 CPU, aturan ekspansi pascapemrosesan A/B, serta Presidio PII terstruktur) dan logika inti ekstensi browser Manifest V3 (*fail-closed* fetch interception di MAIN world, service worker CORS proxy, deduplikasi penomoran placeholder tingkat percakapan, dan *chunk boundary stream restoration*). Seluruh 10 skenario pengujian otomatis Playwright lolos 100%, menghasilkan integritas sanitasi ekstensi 100.00% pada 500 prompt sintetis. Tahap berikutnya difokuskan pada penyelesaian antarmuka visual pengguna (preview dialog, banner blokir edukatif, popup, tema gelap, Shadow DOM) oleh **[Rekan UI]**, uji coba manual live S8 pada ChatGPT dan Gemini, serta finalisasi naskah laporan akhir.

### 1.1 Tabel Ringkas Indikator Kinerja Utama (K1–K8)

| Indikator | Target Proyek | Hasil Terukur | Status | Dataset & Evaluasi | Bukti Artefak / Laporan |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **K1: Fragment Leakage (Nama PERSON)** | $\le 15.0\%$ pada himpunan sulit | **6.30%** (31/492 bocor)<br>**4.04%** (8/198 bocor)<br>**16.73%** (85/508 bocor)<br>**18.36%** (103/561 bocor)<br>*(Nama 1-token: 31.36% / 37/118)* | **Tercapai** (Test-3 & Long-2)<br>**Belum** (Test-2 & DEV) | • `SYNTH-TEST-3` (Independen, seed 2027)<br>• `LONG-TEST-2` (Independen, seed 2028)<br>• `SYNTH-DEV` (Post-hoc tuning v7)<br>• `SYNTH-TEST-2` (Post-hoc evaluasi)<br>*(Keputusan target sulit ditunda ke fine-tuning)* | • [`reports/person_expansion.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/person_expansion.md)<br>• [`v7_test3_and_longtest2_results.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/person_revision/v7_test3_and_longtest2_results.json)<br>• [`v7_posthoc_test2_longtest_results.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/person_revision/v7_posthoc_test2_longtest_results.json) |
| **K2: Kebocoran PII Terstruktur & Partial Recall** | 0% bocor PII terstruktur;<br>Partial Recall $\ge 85.0\%$ | • **0.00% bocor** (NIK, HP, Email, NPWP, Alamat = 0 bocor)<br>• Partial Recall: **94.11%** (Test-3), **95.96%** (Long-2), **86.45%** (Test-2) | **Tercapai** | • Semua dataset sintetis (DEV, Test-2, Test-3, Long-Test, Long-Test-2)<br>• Wilson 95% CI Test-3: $[91.66\%, 95.86\%]$ | • [`reports/person_expansion.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/person_expansion.md)<br>• [`final_config_v7.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/person_revision/final_config_v7.json) |
| **K3: Presisi & Strict F1 (PERSON)** | Partial Prec $\ge 90.0\%$;<br>Strict F1 meningkat vs baseline | • Partial Prec: **93.35%** (Test-3), **93.99%** (Test-2), **97.17%** (DEV)<br>• Strict F1: **86.03%** (Test-3), **80.04%** (Test-2), **89.09%** (IndoNLU DEV) | **Tercapai** | • `SYNTH-TEST-3` (Independen)<br>• `SYNTH-TEST-2` (Post-hoc)<br>• `IndoNLU DEV` (Benchmark formal 417 teks) | • [`reports/person_expansion.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/person_expansion.md)<br>• [`reports/synthetic_test2_report.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/synthetic_test2_report.md) |
| **K4: False Positive Non-Person pada Kontrol** | $\le 2$ FP (Kontrol Non-Ambigu);<br>$\le 5.0\%$ (Total Kontrol) | • Non-ambigu: **0 FP / 80** (Test-3 & DEV), **1 FP / 80** (Test-2: *Indosat Ooredoo*)<br>• Leksikal/Kamus: **12 FP / 20** (Test-3), **14 FP / 20** (Test-2)<br>• Total: 12% (Test-3), 15% (Test-2) | **Tercapai** (Non-ambigu)<br>**Belum** (Kata leksikal ambigu tanpa P1) | • Subtipe kontrol 100 prompt:<br>- 60 `safe_generic`<br>- 20 `non_person_entity`<br>- 20 `common_word` (kata kamus tanpa konteks) | • [`reports/synthetic_test2_report.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/synthetic_test2_report.md)<br>• [`reports/person_expansion.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/person_expansion.md) |
| **K5: Pemulihan Stream & Penanganan Nakal** | $\ge 99.0\%$ (Reflect)<br>$\ge 90.0\%$ (Nakal/Mutasi) | • Reflect: **100.00%** (738/738, Wilson CI $[99.48\%, 100.00\%]$)<br>• Nakal: **100.00%** (648/648, Wilson CI $[99.41\%, 100.00\%]$)<br>• Total kegagalan: **0** | **Tercapai** | • Pengujian sistematis Playwright 9 varian mutasi, multi-turn $\ge 10$, pemotongan chunk di setiap posisi karakter | • [`tests/test_extension.py`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/tests/test_extension.py)<br>• Commit `f1fca64` |
| **K6: Latensi Inferensi Dokumen (1000 Chars)** | Median $\le 300\text{ ms}$;<br>p95 $\le 500\text{ ms}$ | • ThinkPad (8 thd): Median **216.54 ms**, p95 **220.96 ms**<br>• PC Ubuntu (6 thd): Median **248.10 ms**, p95 **285.40 ms**<br>• 500 char: Median **99.99 ms**, p95 **140.26 ms** | **Tercapai** | • n=100 prompt, warm-up 10 iterasi<br>• ThinkPad: Ryzen 7 PRO 7840U, Baterai Balanced<br>• PC: Ryzen 5 3500, AC Listrik | • [`reports/onnx_latency.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/onnx_latency.md)<br>• [`reports/latency_optimization.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/latency_optimization.md) |
| **K7: Throughput & Robustness Konkuren Locust** | Throughput $\ge 15.0\text{ req/s}$;<br>Failure Rate = 0.00%;<br>0 PII Violation | • 10 Klien: **31.58 req/s** (ThinkPad), **33.30 req/s** (PC), 0% fail, med 47 ms<br>• 25 Klien: **51.65 req/s** (ThinkPad), **57.50 req/s** (PC), 0% fail, med 220 ms | **Tercapai** | • Durasi 60 detik beban konstan, validasi respons ketat terhadap gold `SYNTH-DEV` | • [`eval/ner_diagnosis/artifacts/locust_final_v7_results.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/locust_final_v7_results.json)<br>• Commit `c161064` |
| **K8: Dukungan Browser & Platform Web Nyata** | ChatGPT & Gemini didukung via MAIN world fetch rewrite | • Intersepsi fetch MAIN world fail-closed, DOM reading, stream restoration SSE/chunked lolos simulasi Playwright | **Menunggu Uji Manual** | • Lingkungan uji mock browser Playwright (Tahap 1 lolos)<br>• Uji langsung ChatGPT & Gemini live (Tahap 2) | • [`docs/README-S8-MANUAL.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/docs/README-S8-MANUAL.md)<br>• Commit `f1fca64` |

---

### 1.2 Tabel Ringkas Indikator Ekstensi Browser (S1–S8)

| Indikator | Definisi & Target | Hasil Verifikasi Terukur | Status | Bukti Kode & Artefak |
| :--- | :--- | :--- | :---: | :--- |
| **S1** | Service Worker CORS Proxy ke Backend | Berhasil mem-forward sanitasi dari content script ke `http://127.0.0.1:8000/sanitize` tanpa blokir CORS MV3 | **Tercapai** | • [`extension/background.js`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/extension/background.js)<br>• [`extension/content_isolated.js`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/extension/content_isolated.js) |
| **S2** | Integritas Ekstensi & Kebocoran E2E (500 SYNTH-DEV) | • **Integritas Ekstensi**: **100.00%** (456/456 entitas terdeteksi backend berhasil dihapus dari body keluar dalam semua serialisasi)<br>• **Kebocoran E2E**: **444/500 prompt bersih** (88.80%), 56 prompt (11.20%) bocor nama PERSON akibat false negative model baseline, **0/500 (0.00%) bocor PII terstruktur** | **Tercapai** | • [`tests/test_extension.py#L568`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/tests/test_extension.py#L568)<br>• Commit `f1fca64` |
| **S3** | Konsistensi Penomoran Placeholder Percakapan | `{{TYPE_INDEX}}` konsisten antar giliran chat (multi-turn) menggunakan mapping backend v7 yang disinkronkan ke memori percakapan | **Tercapai** | • [`extension/content_main.js#L268`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/extension/content_main.js#L268)<br>• Commit `4b7febd` |
| **S4** | Logika Cancel vs Send pada Preview | • **Cancel**: 0 request jaringan keluar, teks editor dipulihkan utuh<br>• **Send**: Hanya body `masked_text` terserialisasi yang dikirim, 0 nilai mentah keluar | **Tercapai** | • [`tests/test_extension.py#L128`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/tests/test_extension.py#L128)<br>• Commit `4b7febd` |
| **S5** | Pemulihan Stream Multi-Turn & Chunk Boundary Split | Berhasil memulihkan nama asli pada respon streaming SSE/chunked meskipun token placeholder terpotong di batas chunk | **Tercapai** | • [`tests/test_extension.py#L172`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/tests/test_extension.py#L172)<br>• Commit `4b7febd` |
| **S6** | Fail-Closed Blocking & Kode Alasan Tetap | Membatalkan request keluar jika backend mati, prompt tidak ditemukan, atau residu PII tersisa; mengirimkan kode alasan tetap ke `showBlockedBanner(reason)` | **Tercapai** | • [`extension/content_main.js#L210`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/extension/content_main.js#L210)<br>• Commit `f1fca64` |
| **S7** | Kebersihan Audit Log & Debug Flag Storage | Toggle `chrome.storage.local: { aips_debug: boolean }` mencatat HANYA agregat angka dan kode alasan ke konsol; 0 PII, 0 prompt, dan 0 mapping bocor | **Tercapai** | • [`tests/test_extension.py#L678`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/tests/test_extension.py#L678)<br>• Commit `f1fca64` |
| **S8** | Verifikasi Manual ChatGPT & Gemini Nyata | Eksekusi manual 10 prompt sintetis per situs pada DevTools Network dan tampilan balasan | **Menunggu Uji Manual** | • [`docs/README-S8-MANUAL.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/docs/README-S8-MANUAL.md)<br>• Commit `f1fca64` |

---

## 2. Panduan Menjalankan Sistem (Untuk Rekan Tim)

Bagian ini memuat instruksi operasional langsung agar rekan tim dapat menjalankan lingkungan pengembangan lokal dan mengeksekusi tes tanpa kendala.

### 2.1 Branch Git yang Digunakan
- **Branch Aktif Pengembangan Ekstensi & UI**: `extension-logic`
- **Branch Stabil Backend v7**: `finetune-experiments` (commit `c161064`)
- **Branch Utama**: `main` (hanya diperbarui melalui review dan merge formal)

Pastikan berada pada branch yang tepat sebelum bekerja:
```bash
git checkout extension-logic
```

### 2.2 Menjalankan Backend Sanitasi Lokal
Backend FastAPI berjalan pada port 8000 dengan akselerasi ONNX Runtime CPU. Setel variabel `ONNX_INTRA_OP_THREADS` sesuai arsitektur CPU lokal (rekomendasi: 6 untuk CPU 6-core seperti Ryzen 5 3500; 8 untuk Ryzen 7 PRO 7840U):

```bash
# Aktifkan virtual environment
source .venv/bin/activate

# Jalankan server uvicorn
ONNX_INTRA_OP_THREADS=6 uvicorn main:app --host 127.0.0.1 --port 8000
```
Verifikasi endpoint health check:
```bash
curl http://127.0.0.1:8000/
# Output diharapkan: {"status":"healthy", ...}
```

### 2.3 Memuat Ekstensi Unpacked di Browser Chrome
1. Buka Google Chrome atau Chromium, ketik `chrome://extensions/` pada bilah URL.
2. Aktifkan sakelar **Developer mode** di sudut kanan atas.
3. Klik tombol **Load unpacked** di sudut kiri atas.
4. Pilih direktori repositori:
   - Untuk penggunaan harian: pilih folder `extension/`.
   - Untuk pengujian otomatis Playwright: folder pengujian dibangun otomatis di `build/test-extension/` oleh skrip build manifest uji.

### 2.4 Menjalankan Suite Pengujian Otomatis
1. **Membangun Manifest Uji & Menjalankan Tes Playwright Ekstensi**:
   ```bash
   # Jalankan skrip pembuat manifest uji (menambahkan localhost/127.0.0.1)
   python scripts/build_test_manifest.py

   # Eksekusi seluruh suite Playwright (10 skenario)
   .venv/bin/pytest tests/test_extension.py -v -s
   ```
2. **Menjalankan Tes Regresi Backend & Diagnostik NER**:
   ```bash
   .venv/bin/pytest eval/ner_diagnosis/test_person_expansion.py -v
   .venv/bin/pytest eval/ner_diagnosis/test_onnx_pipeline_integration.py -v
   ```

---

## 3. Tugas Backend

Bagian ini memetakan seluruh pencapaian backend yang telah dibuktikan dengan commit dan artefak, serta daftar tugas yang masih terbuka.

### 3.1 Tugas Selesai (Backend)
- [x] ~~**Baseline Presidio Analyzer & spaCy**~~: Evaluasi awal integrasi Presidio dengan model `xx_ent_wiki_sm` dan `en_core_web_lg` sebagai pembanding dasar (*baseline comparison*). *(Bukti: `reports/synthetic_person_report.md` Step 2, commit `9a675d3`, `6e0f6f0`)*
- [x] ~~**Engine Transformer `cahya/bert-base-indonesian-NER`**~~: Integrasi recognizer khusus Presidio berbasis HuggingFace Transformers untuk bahasa Indonesia. *(Bukti: commit `aa7510c`, `6e0f6f0`, `main.py`)*
- [x] ~~**Aturan P2 (Pembersihan Tepi Span Kata Tugas) & P3 (Pemulihan Probabilitas PER)**~~: Implementasi pembersihan kata tugas bahasa Indonesia di tepi span nama dan pemulihan token subword berkapital dengan threshold recovery $\tau = 0.14$. *(Bukti: commit `6e7ba61`, `4850c28`, `reports/synthetic_test2_report.md`, `person_postprocessing.py`)*
- [x] ~~**Single Forward Pass & Thread-Local State**~~: Optimasi eksekusi model satu kali per inferensi untuk kebutuhan deteksi dan pemulihan, serta isolasi konteks via `threading.local()` untuk keamanan multi-threading FastAPI. *(Bukti: commit `35243ca`, `d54ade8`, `reports/latency_optimization.md`, `main.py`)*
- [x] ~~**Segmentasi Prompt Panjang Kalimat Bertumpuk**~~: Implementasi `prompt_segmentation.py` dengan jendela 500 karakter dan *1-sentence overlap* untuk mencegah degradasi atensi BERT pada teks panjang. *(Bukti: commit `6e0f6f0`, `d54ade8`, `reports/latency_optimization.md`)*
- [x] ~~**Engine Inferensi ONNX Runtime FP32 CPU (K6)**~~: Ekspor model BERT ke ONNX FP32 dengan dynamic axes dan threading tuning, memangkas latensi 1000 karakter ke median 216.54 ms. *(Bukti: commit `45801bb`, `reports/onnx_latency.md`, `eval/ner_diagnosis/artifacts/person_revision/final_config_v4.json`)*
- [x] ~~**Placeholder Bernomor & Mapping Konsisten (v5)**~~: Anonymizer yang menghasilkan format `{{TYPE_INDEX}}` beserta kamus pemetaan dua arah untuk pemulihan respons. *(Bukti: commit `d0b80f4`)*
- [x] ~~**Union Span Merging (v6)**~~: Penggabungan cerdas span tumpang tindih (*overlapping/adjacent spans*) sebelum anonimisasi untuk mencegah nesting placeholder dan residu rusak. *(Bukti: commit `6b252e1`)*
- [x] ~~**Aturan Ekspansi Pascapemrosesan A/B (v7)**~~: Aturan A (*word boundary & adjacent capitalized token expansion* $\tau_{expand} = 0.02$) dan Aturan B (*context trigger expansion* $\tau_{ctx} = 0.08$) yang menurunkan kebocoran K1 sebesar 8.66 pp di DEV. *(Bukti: commit `866ee64`, `145f711`, `c161064`, `reports/person_expansion.md`, `final_config_v7.json`)*
- [x] ~~**Evaluasi Independen (TEST-3, LONG-TEST-2) & Post-Hoc (TEST-2, LONG-TEST)**~~: Pengujian satu kali pada dataset baru beku `SYNTH-TEST-3` (K1 6.30%) dan `LONG-TEST-2` (K1 4.04%), serta pencatatan transparan hasil post-hoc `SYNTH-TEST-2` (K1 18.36%). *(Bukti: commit `145f711`, `c161064`, `reports/person_expansion.md`)*
- [x] ~~**Uji Beban Locust K7 (ThinkPad & PC Ubuntu)**~~: Uji beban konkurensi 10 dan 25 pengguna selama 60 detik dengan throughput $>30\text{ req/s}$, 0% failure, dan 0 pelanggaran struktur. *(Bukti: commit `45801bb`, `c161064`, `reports/latency_optimization.md`, `eval/ner_diagnosis/artifacts/locust_final_v7_results.json`)*
- [x] ~~**Setup & Kompatibilitas Lingkungan Linux Ubuntu**~~: Konfigurasi dependensi headless di Ubuntu Linux, verifikasi threading 6-core Ryzen 5 3500, dan isolasi file lock. *(Bukti: commit `c161064`, `4b7febd`, `requirements-linux.txt`)*

### 3.2 Tugas Belum Selesai (Backend)
- [ ] **Keputusan Formal Target K1 Nama PERSON pada Set Sulit**:
  - **Pemilik**: [Himendra] & [Bersama]
  - **Keterangan**: Target K1 $\le 15.0\%$ belum tercapai pada dataset sulit seperti `SYNTH-TEST-2` (18.36%) dan `SYNTH-DEV` (16.73%) akibat keterbatasan bawaan model pre-trained pada nama 1-token unik tanpa gelar (kebocoran nama 1-token di TEST-2 mencapai 31.36%). Perlu keputusan formal tertulis: menetapkan baseline v7 sebagai pencapaian akhir rilis v1.1.0 dan mencatat selisih target secara jujur di laporan, atau melanjutkan ke opsi fine-tuning.
  - **Syarat Selesai**: Notulen keputusan tertulis disetujui bersama dan dicantumkan pada bagian evaluasi laporan akhir.
- [ ] **Fine-Tuning Domain-Spesifik Model NER (Opsional)**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Melatih ulang / fine-tuning transformer `cahya/bert-base-indonesian-NER` menggunakan dataset nama Indonesia kontemporer dan augmentasi konteks prompt LLM untuk menangani nama 1-token dan kata ambigu. Membutuhkan mesin ber-GPU NVIDIA (CUDA aktif) dan desain korpus anotasi baru.
  - **Syarat Selesai**: Script pelatihan berjalan di GPU, menghasilkan bobot ONNX baru yang mencapai K1 $\le 15.0\%$ pada data uji tanpa mendegradasi F1 IndoNLU.
- [ ] **Modul Deny-List Nama Pengguna Lokal (Opsional)**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Fitur kamus kata sensitif kustom pengguna (*custom user deny-list*) yang dapat disanitasi secara langsung via exact match/Aho-Corasick sebelum pemanggilan NER.
  - **Syarat Selesai**: Modul terintegrasi di pipeline backend v7 dengan overhead latensi $< 1\text{ ms}$.

---

## 4. Tugas Ekstensi (Logika Inti)

Bagian ini memetakan pencapaian logika inti ekstensi browser Manifest V3 yang dikerjakan pada branch `extension-logic`.

### 4.1 Tugas Selesai (Logika Ekstensi)
- [x] ~~**Audit Arsitektur Tahap 0 & Migrasi File Lama**~~: Memindahkan file `content.js` monolitik lama ke `extension/legacy/content.js` melalui `git mv` sebagai referensi markup rekan UI. *(Bukti: commit `4b7febd`)*
- [x] ~~**Intersepsi Fetch MAIN World Fail-Closed (`document_start`)**~~: Menginjeksi `extension/content_main.js` di awal pemuatan halaman, membungkus `window.fetch`, membaca prompt editor via DOM hook, mengganti string prompt mentah di body keluar dengan `masked_text`, dan membatalkan request (*fail-closed*) jika backend gagal atau residu terdeteksi. *(Bukti: commit `4b7febd`, `f1fca64`, `extension/content_main.js`)*
- [x] ~~**Service Worker CORS Proxy**~~: `extension/background.js` meneruskan request sanitasi dari content script ke backend lokal `http://127.0.0.1:8000/sanitize` untuk menghindari pembatasan CORS browser. *(Bukti: commit `4b7febd`, `extension/background.js`)*
- [x] ~~**Penomoran Ulang Tingkat Percakapan**~~: `conversationState.applyBackendMapping` memastikan entitas berulang dalam percakapan multi-turn mendapatkan indeks placeholder yang konsisten. *(Bukti: commit `4b7febd`, `extension/content_main.js`)*
- [x] ~~**Pemulihan Respons Streaming (Stream Reader Interception)**~~: Pembacaan stream SSE/chunked LLM dengan buffer pemulihan yang mampu merekonstruksi placeholder yang terpotong di batas chunk (*chunk boundary split*) kembali ke nilai asli. *(Bukti: commit `4b7febd`, `f1fca64`, `extension/content_main.js`)*
- [x] ~~**Standardisasi Kode Alasan Blokir Tetap**~~: Pengiriman kode alasan baku ke fungsi `showBlockedBanner(reason)`: `BACKEND_DOWN`, `PROMPT_NOT_FOUND_IN_BODY`, `RESIDUE_AFTER_REWRITE`, `USER_CANCELLED`, `INVALID_BACKEND_RESPONSE`. *(Bukti: commit `f1fca64`, `extension/content_main.js`)*
- [x] ~~**Flag Debug Penyimpanan (`chrome.storage.local`)**~~: Konfigurasi toggle `aips_debug` yang hanya mencatat agregat angka dan kode alasan ke konsol, 100% bebas dari kebocoran teks prompt, PII mentah, atau peta mapping. *(Bukti: commit `f1fca64`, `extension/content_isolated.js`, `extension/content_main.js`)*
- [x] ~~**Perilaku Pass-Through Permisif**~~: Request non-prompt (telemetri, auth, polling) dan prompt tanpa entitas sensitif diteruskan tanpa perubahan body. *(Bukti: commit `4b7febd`, `f1fca64`, `tests/test_extension.py`)*
- [x] ~~**Suite Pengujian Otomatis Playwright (10/10 Lolos)**~~: Pengujian komprehensif mock ChatGPT, Gemini nested form-urlencoded, pemulihan mutasi nakal K5, pemisahan metrik S2, cancel/send S4, stream multi-turn S5, dan audit log S7. *(Bukti: commit `4b7febd`, `f1fca64`, `tests/test_extension.py`)*
- [x] ~~**Kontrak Antarmuka UI & Stub Headless**~~: Perumusan kontrak decoupled di `docs/ui-contract.md`, adapter di `extension/ui/adapter.js`, dan stub di `extension/ui/stub.js`. *(Bukti: commit `4b7febd`, `docs/ui-contract.md`)*
- [x] ~~**Panduan Verifikasi Manual Tahap 2 (README S8)**~~: Penyusunan panduan pengujian manual 10 prompt ChatGPT dan 10 prompt Gemini di `docs/README-S8-MANUAL.md`. *(Bukti: commit `f1fca64`, `docs/README-S8-MANUAL.md`)*

### 4.2 Tugas Belum Selesai (Logika Ekstensi)
- [ ] **Uji Manual S8 pada ChatGPT Nyata (10 Prompt)**:
  - **Pemilik**: [Himendra] / [Bersama]
  - **Keterangan**: Menjalankan pengujian manual 10 prompt sintetis di https://chatgpt.com menggunakan Chrome unpacked extension dan backend lokal, memverifikasi DevTools Network (payload JSON `masked_text` bebas PII) dan tampilan UI respons (nama/PII terpulihkan).
  - **Syarat Selesai**: Tabel verifikasi 10 prompt di `docs/README-S8-MANUAL.md` tercentang penuh tanpa kebocoran data di Network.
- [ ] **Uji Manual S8 pada Gemini Nyata (10 Prompt)**:
  - **Pemilik**: [Himendra] / [Bersama]
  - **Keterangan**: Menjalankan pengujian manual 10 prompt sintetis di https://gemini.google.com, memverifikasi penulisan ulang form-encoded nested JSON `f.req` dan pemulihan respons streaming.
  - **Syarat Selesai**: Tabel verifikasi 10 prompt Gemini tercentang penuh tanpa kesalahan serialisasi.
- [ ] **Perbaikan Temuan S8 Berdasarkan Kode Alasan Blokir**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Jika selama pengujian live S8 terjadi pemblokiran tak terduga (*false positive blocking*), lakukan diagnosis kode alasan (`PROMPT_NOT_FOUND_IN_BODY` dll.) dan sempurnakan selector DOM atau parser body.
  - **Syarat Selesai**: 20 prompt pengujian manual lolos tanpa kegagalan pemblokiran keliru.
- [ ] **Tes Negatif Pemulihan Stream (Negative Placeholder Restoration Test)**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Membuat skenario uji otomatis Playwright tambahan untuk memastikan teks biasa dalam respons yang kebetulan berformat mirip placeholder (misalnya dokumentasi kode `{{NAMA_VARIABEL}}` atau template Jinja) yang TIDAK terdaftar di memori sesi TIDAK ikut terubah atau dirusak oleh pemulih stream.
  - **Syarat Selesai**: Uji otomatis baru ditambahkan ke `tests/test_extension.py` dan lolos 100%.
- [ ] **Review Kode, Push & Merge Branch `extension-logic` ke `main`**:
  - **Pemilik**: [Himendra] & [Bersama]
  - **Keterangan**: Melakukan tinjauan kode final (*code review*) menyeluruh terhadap semua berkas MV3, memastikan seluruh tes CI/CD lolos, kemudian melakukan merge branch `extension-logic` ke `main`.
  - **Syarat Selesai**: Branch `extension-logic` ter-merge bersih ke `main` di repositori remote.

---

## 5. Tugas Antarmuka Pengguna (UI) — Khusus Rekan UI

Bagian ini adalah panduan kerja utama bagi **[Rekan UI]**. Seluruh logika inti telah terisolasi di balik adapter, sehingga rekan UI dapat fokus membangun elemen visual berkualitas tinggi, ramah pengguna, dan aksesibel tanpa khawatir merusak logika intersepsi jaringan. Rujuk selalu spesifikasi lengkap di [`docs/ui-contract.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/docs/ui-contract.md).

### 5.1 Aturan & Batasan Kerja Rekan UI
1. **Zona Berkas yang Boleh Diubah**: Hanya direktori `extension/ui/` (misalnya membuat `extension/ui/views.js`, `extension/ui/styles.css`, dll.). **DILARANG MENGUBAH** berkas `extension/ui/adapter.js` karena berkas tersebut adalah gerbang kontrak baku logika.
2. **Kerahasiaan Data**: UI dilarang keras mencatat nilai sensitif asli atau teks prompt mentah ke `console.log`.
3. **Penyimpanan Lokal**: UI dilarang menyimpan teks asli, teks prompt, atau peta mapping ke `chrome.storage` atau disk. Seluruh nilai hanya berada di memori volatile.
4. **Privasi Tampilan (Masking by Default)**: Dalam dialog preview, nilai asli entitas wajib disamarkan secara default (misalnya `Agus P***` atau tombol *Reveal*). Nilai penuh hanya ditampilkan jika pengguna secara sadar mengklik tombol buka privasi.

### 5.2 Daftar Tugas Belum Selesai (UI)
- [ ] **Implementasi Panel Dialog Konfirmasi `showPreview(...)`**:
  - **Pemilik**: [Rekan UI]
  - **Keterangan**: Membangun dialog interaktif mengambang (*floating modal/popover*) saat entitas terdeteksi. Wajib menyertakan elemen dengan atribut `data-testid` berikut untuk kompatibilitas pengujian Playwright:
    - `data-testid="preview-panel"`: Elemen kontainer utama dialog.
    - `data-testid="preview-entity-list"`: Daftar entitas PII yang terdeteksi (tipe entitas, placeholder, dan preview tersensor).
    - `data-testid="preview-send"`: Tombol untuk mengonfirmasi pengiriman prompt yang telah disanitasi (memanggil `onConfirm()`).
    - `data-testid="preview-cancel"`: Tombol untuk membatalkan pengiriman (memanggil `onCancel()`).
  - **Syarat Selesai**: Dialog muncul saat sanitasi mendeteksi entitas; tombol konfirmasi dan pembatalan memicu callback secara benar.
- [ ] **Implementasi Banner Notifikasi Pemblokiran `showBlockedBanner(reason)`**:
  - **Pemilik**: [Rekan UI]
  - **Keterangan**: Membangun banner peringatan visual di bagian atas editor saat request diblokir demi keamanan (*fail-closed*). Menyediakan teks edukatif ramah pengguna berdasarkan 5 kode alasan baku:
    - `BACKEND_DOWN`: "Layanan privasi lokal tidak aktif. Prompt diblokir demi keamanan data Anda. Pastikan server backend berjalan di port 8000."
    - `PROMPT_NOT_FOUND_IN_BODY`: "Sistem tidak dapat memverifikasi isi prompt pada lalu lintas jaringan. Pengiriman dibatalkan."
    - `RESIDUE_AFTER_REWRITE`: "Peringatan: Nilai sensitif masih terdeteksi dalam data keluar setelah sanitasi. Pengiriman diblokir total."
    - `USER_CANCELLED`: "Pengiriman prompt dibatalkan oleh pengguna."
    - `INVALID_BACKEND_RESPONSE`: "Format data dari layanan privasi tidak valid. Pengiriman dibatalkan."
    Menyediakan tombol tutup/dismiss untuk menyembunyikan banner.
  - **Syarat Selesai**: Banner muncul dengan pesan sesuai parameter `reason` dan dapat ditutup pengguna.
- [ ] **Implementasi Indikator Status Proteksi `setStatus(status)`**:
  - **Pemilik**: [Rekan UI]
  - **Keterangan**: Komponen visual kecil di dekat kotak editor yang menunjukkan status sistem:
    - `'active'`: Ikon hijau (Proteksi Privasi Aktif).
    - `'off'`: Ikon abu-abu (Proteksi Nonaktif).
    - `'error'`: Ikon merah (Layanan Terkendala).
  - **Syarat Selesai**: Tampilan indikator berubah sesuai argumen status dari adapter.
- [ ] **Pengembangan Halaman Popup Ekstensi (`popup.html` & `popup.js`)**:
  - **Pemilik**: [Rekan UI]
  - **Keterangan**: Membangun UI popup saat ikon ekstensi diklik di bilah toolbar browser:
    - Sakelar utama (Toggle Switch): Mengaktifkan / menonaktifkan proteksi ekstensi.
    - Konfigurasi Alamat Backend: Kolom input URL backend (default: `http://127.0.0.1:8000`).
    - Sakelar Debug Mode: Toggle untuk menyetel `aips_debug` di `chrome.storage.local`.
    - Indikator konektivitas: Tombol "Cek Koneksi Backend".
  - **Syarat Selesai**: Nilai pengaturan tersimpan ke `chrome.storage.local` dan memengaruhi perilaku ekstensi secara real-time.
- [ ] **Enkapsulasi Shadow DOM, Aksesibilitas (a11y) & Tema Gelap (Dark Mode)**:
  - **Pemilik**: [Rekan UI]
  - **Keterangan**: Membungkus seluruh elemen UI halaman host (`showPreview`, `showBlockedBanner`, `setStatus`) di dalam Shadow DOM tertutup (`attachShadow({ mode: 'open' })`) agar styling ChatGPT/Gemini tidak merusak UI ekstensi dan sebaliknya. Mendukung navigasi keyboard penuh (`Escape` untuk batal, `Tab` trap, `Enter` untuk konfirmasi) dan adaptasi warna otomatis sesuai preferensi tema gelap (*dark mode*).
  - **Syarat Selesai**: Nol benturan CSS dengan situs host; lolos uji kontras warna dan navigasi keyboard.
- [ ] **Penggantian Stub Headless dengan UI Asli & Verifikasi Tes Otomatis**:
  - **Pemilik**: [Rekan UI] & [Himendra]
  - **Keterangan**: Mengalihkan import pada `extension/ui/adapter.js` dari `stub.js` ke modul UI visual yang baru dibuat, lalu mengeksekusi `.venv/bin/pytest tests/test_extension.py`.
  - **Syarat Selesai**: Seluruh 10 skenario Playwright tetap lolos 100% dengan antarmuka visual yang terpasang.
- [ ] **Desain & Integrasi Aset Ikon Resmi Ekstensi**:
  - **Pemilik**: [Rekan UI]
  - **Keterangan**: Mendesain dan menyediakan aset ikon ekstensi "AI Privacy Shield" dalam format PNG ukuran 16x16, 32x32, 48x48, dan 128x128 piksel, serta mendaftarkannya pada `manifest.json`.
  - **Syarat Selesai**: Ikon tampil pada browser toolbar dan daftar ekstensi Chrome.

---

## 6. Tugas Laporan Akhir

Bagian ini mencatat status penyusunan dokumen laporan akhir proyek (*final report/paper*).

### 6.1 Tugas Selesai (Laporan)
- [x] ~~**Penyusunan Draft Pertama Laporan Akhir (1–2 November)**~~: Pengumpulan draft awal naskah laporan yang memuat latar belakang, tinjauan pustaka, rancangan arsitektur backend, dan metodologi pengujian. *(Bukti: arsip draft laporan 1-2 November, catatan evaluasi commit `45801bb` & `866ee64`)*

### 6.2 Tugas Belum Selesai (Laporan)
- [ ] **Pembaruan Tabel 2 Spesifikasi Ekstensi pada Laporan**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Memperbarui spesifikasi teknis pada Tabel 2 laporan: nama manifest resmi "AI Privacy Shield", versi rilis `1.1.0`, izin permissions (`storage`), dan deklarasi host permissions (mencantumkan `*://chatgpt.com/*`, `*://gemini.google.com/*`, dan `*://claude.ai/*` dengan catatan penjelasan jujur bahwa domain Claude disertakan pada manifest untuk pengembangan lanjutan tetapi berada di luar ruang lingkup pengujian evaluasi K8 rilis ini).
  - **Syarat Selesai**: Naskah Tabel 2 laporan mencerminkan konfigurasi `extension/manifest.json` v1.1.0 secara presisi.
- [ ] **Penyelesaian Perbaikan Minor Redaksional & Tipografi Draft**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Melakukan perbaikan editorial spesifik pada naskah draft:
    - Memperbaiki konsistensi penomoran subbab lampiran (penomoran B.1).
    - Memperbaiki klaim jumlah sampel evaluasi S2: ubah teks "125 prompt" menjadi "500 prompt sintetis".
    - Memperbaiki kesalahan ketik (*typo*): kata "enginer" menjadi "engine".
    - Memperbaiki orientasi panah alur data pada diagram arsitektur Figure 1 (interaksi MAIN world, ISOLATED bridge, dan Background Service Worker).
    - Memperbaiki format sitasi dan mencantumkan DOI resmi pada referensi pustaka [3].
    - Memperbarui status publikasi dan tanggal akses daring pada referensi pustaka [4].
  - **Syarat Selesai**: Seluruh butir perbaikan redaksional diterapkan pada dokumen laporan akhir.
- [ ] **Penyusunan Tabel Evaluasi K1–K8 yang Jujur & Transparan**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Menyajikan tabel komparatif lengkap K1–K8 yang memuat angka terukur asli, membedakan secara tegas antara definisi Strict F1 vs Partial F1 (K3), rincian kontrol non-ambigu vs kata leksikal kamus (K4), serta melabeli sifat himpunan uji secara jujur: Himpunan Uji Independen (`SYNTH-TEST-3`, `LONG-TEST-2`) vs Himpunan Uji Post-Hoc (`SYNTH-TEST-2`, `LONG-TEST`) vs Himpunan Tuning Awal (`SYNTH-DEV`).
  - **Syarat Selesai**: Tabel metrik laporan final menyajikan data objektif tanpa manipulasi angka.
- [ ] **Dokumentasi Spesifikasi Mesin & Kondisi Pengukuran Kinerja**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Mendokumentasikan secara rinci dua lingkungan perangkat keras pengujian untuk memastikan keterulangan (*reproducibility*):
    - **Laptop ThinkPad**: Prosesor AMD Ryzen 7 PRO 7840U (8 core/16 thread), OS Windows 11 Pro, skema daya *Balanced*, beroperasi pada daya baterai (*discharging*), alokasi ONNX intra-op threads = 8.
    - **PC Desktop**: Prosesor AMD Ryzen 5 3500 (6 core/6 thread), OS Ubuntu 24.04 Linux, beroperasi pada catu daya listrik AC, alokasi ONNX intra-op threads = 6.
  - **Syarat Selesai**: Bab metodologi pengujian memuat parameter lingkungan komputasi lengkap.
- [ ] **Penyusunan Bab Keterbatasan Sistem (*Limitations Section*)**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Menuliskan analisis keterbatasan sistem secara terbuka pada bab diskusi laporan:
    - *Latency Cliff*: Lonjakan waktu inferensi di sekitar batas panjang 500 karakter akibat mekanisme segmentasi bertingkat (`max_segment_size = 500`).
    - *Volatile Memory Mapping*: Kamus pemulihan placeholder hanya disimpan di memori volatile tab per sesi chat; placeholder tidak dapat dipulihkan jika halaman di-refresh atau dibuka dari riwayat chat lama.
    - *Threat Model Boundary*: Model ancaman dirancang khusus mencegah eksfiltrasi prompt sensitif ke penyedia LLM eksternal; sistem tidak memitigasi serangan ekstensi jahat lain berizin tinggi atau skrip XSS host.
    - *Kebocoran Nama 1-Token*: Nama bersuku kata tunggal tanpa konteks jabatan mengalami kebocoran ~31.36% pada set sulit TEST-2 akibat representasi subword tokenizer BERT bahasa Indonesia.
    - *Domain Shift*: Potensi penurunan akurasi pada korpus di luar percakapan umum (misalnya teks berita formal atau terminologi teknis asing).
    - *Ambiguitas Kata Kamus*: Kata umum bahasa Indonesia yang identik dengan nama depan (seperti *dian, jaya, budi, eka*) rentan terdeteksi sebagai nama jika muncul tanpa penanda konteks.
  - **Syarat Selesai**: Subbab keterbatasan terintegrasi rapi pada bab pembahasan laporan.
- [ ] **Finalisasi Tag Repositori & Rujukan Git SHA**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Menandai commit rilis final dengan Git tag resmi (misal `v1.1.0-final`) dan mencantumkan tautan commit SHA permanen pada naskah laporan untuk transparansi audit publik.
  - **Syarat Selesai**: Git tag terbit di GitHub dan dicantumkan pada bagian ketersediaan kode laporan.

---

## 7. Aturan Penting & Panduan Integritas Proyek

Seluruh kontributor wajib mematuhi protokol kepatuhan berikut demi menjaga integritas data dan keberlanjutan proyek:

1. **Dilarang Menimpa Artefak Beku (*Frozen Artifacts*)**:
   - Berkas konfigurasi historis (`final_config_v*.json`, `acceptance_criteria.json`, dll.) dan seluruh himpunan data (`.jsonl`, `.csv`) berstatus beku permanen. Dilarang mengubah, menimpa, atau memperbarui berkas-berkas tersebut.
2. **Backend v7 Dibekukan**:
   - Logika pemrosesan backend v7 (`main.py`, `person_postprocessing.py`, recognizer regex) telah diaudit dan dibekukan. Penyesuaian logika hanya diperbolehkan melalui diskusi arsitektur dan pembuatan versi konfigurasi baru.
3. **Prosedur Git & Larangan Push Langsung ke `main`**:
   - Seluruh pekerjaan antarmuka dikembangkan pada branch `extension-logic` atau branch fitur UI turunan.
   - Dilarang melakukan git push langsung atau force push ke branch `main`. Seluruh penggabungan ke `main` wajib melalui *Pull Request* dan *review* kelolosan tes.
4. **Kepatuhan Privasi Data Sintetis**:
   - Seluruh pengujian otomatis, pengujian manual live (S8), maupun cuplikan dokumen **hanya boleh menggunakan data sintetis** (nama rekaan, NIK acak valid format, email dummy).
   - **DILARANG MENULISKAN DATA PRIBADI ATAU IDENTITAS ASLI** ke dalam basis kode, dokumen, konfigurasi, log konsol, maupun tangkapan layar.
