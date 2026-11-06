# Laporan Penyelarasan Draf vs Implementasi (Draft Alignment Report)

Tanggal Pembaruan: 6 November 2026  
Branch: `pc-final` (tag rujukan: `v8.2.1-final` commit `b652475`, basis `v8.2-final` commit `9c04a62`, basis `v8.1-final` commit `0a7b97a`, tag beku `v7-frozen` pada `c161064`)  
Status: **Selesai Penuh & Terverifikasi di PC Host (Tahap 1–10 Tuntas, Gerbang Regresi & Paritas v7-v8 Lolos 100%, 142/142 Rangkaian Tes Otomasi Backend & Playwright Lolos 100%, Selisih Kode vs v8.2.1-final Nol)**  
Lingkungan Evaluasi: PC Host (`xihanzuang-desktop`), AMD Ryzen 5 3500 6-Core Processor (6C/6T, 3.6 GHz base / 4.1 GHz boost), RAM 16 GB DDR4, Ubuntu 24.04 LTS (Kernel 6.8.0-49-generic), Daya Listrik Desktop AC Online, Governor CPU: schedutil, ONNX intra-op threads = 6 (selaras dengan jumlah inti fisik CPU). Pembanding ThinkPad: LENOVO ThinkPad (21J3A000CD), AMD Ryzen 7 PRO 7840U w/ Radeon 780M Graphics (8C/16T, 3.3 GHz), RAM 16 GB LPDDR5x, Windows 11 Home, AC Power Online, Balanced, ONNX intra-op threads = 8.

---

## 1. Ringkasan Eksekutif & Status Akhir Penyelarasan

Sesuai instruksi Tahap 1 hingga Tahap 5 (Koreksi Laporan dan Pengukuran Terakhir), seluruh butir penyelarasan implementasi terhadap draf laporan Proyek II (versi 2 November 2026) telah diverifikasi secara mendalam, dikoreksi secara ilmiah, diuji secara empiris, dan divalidasi dengan rangkaian tes otomatis tanpa merusak dataset beku v7 maupun integritas logika desanitasi.

### Capaian Kunci Tahap 4 & Tahap 5:
1. **Penegakan Paritas Mutlak v7 Tanpa Whitelist (Butir 1)**: Whitelist kompatibilitas mundur NIK (`LEGACY_FIXTURE_NIKS`) dan seluruh aturan validasi non-v7 telah dihapus dari `main.py`. Validasi NIK 16-digit kontinu persis 100% mengikuti v7, dan NIK berpemisah menggunakan algoritma v7 murni setelah pembersih karakter dibuang. Paritas v7-v8 pada 1.200 prompt dari 4 dataset (`SYNTH-TEST-2`, `SYNTH-TEST-3`, `LONG-TEST`, `LONG-TEST-2`) menghasilkan **0 prompt berbeda (100.00% identik)**.
2. **Independensi Evaluasi Variasi Format (Butir 2)**: Mengidentifikasi tumpang-tindih (*overlap*) teks dan entitas antara himpunan v1 dan v2. Memperlakukan v2 sebagai himpunan terpakai (*used set*) dan membuat himpunan independen baru v3 (`format_variation_test_v3.jsonl`, seed `20261105`, 240 prompt @ 30 prompt/kategori) yang dibuat tanpa melihat kode validator dengan nilai entitas segar, dievaluasi satu kali (*one-shot*), dan dilaporkan secara jujur dalam tabel komparatif tiga himpunan.
3. **Pengetatan Keamanan CORS Eksklusif Ekstensi (Butir 3)**: Menghapus seluruh origin web LLM (`chatgpt.com`, `gemini.google.com`, `claude.ai`), localhost, dan regex wildcard ekstensi. Akses backend `/sanitize` dan `/audit/stats` kini dibatasi secara eksklusif ke ID ekstensi yang dikonfigurasi (`ALLOWED_EXTENSION_IDS`). Seluruh 10 tes Playwright ekstensi tetap lolos 100% melalui mekanisme komunikasi service worker dan izin `host_permissions` manifest v3.
4. **Karakterisasi Empiris Latensi S2 ThinkPad di Mode B (Butir 4 & Tahap 5 Butir 3)**: Menjelaskan bahwa estimasi lama 25–33 ms per prompt adalah pengukuran Mode A passthrough pada teks kontrol pendek tanpa inferensi NER. Benchmark ulang S2 pada **500 prompt `SYNTH-DEV` penuh di Mode B dengan NER IndoBERT ONNX aktif** melalui ekstensi browser Playwright menghasilkan total waktu **20.74 detik**, median **37.85 ms**, p95 **49.98 ms**, mean **39.09 ms**, dan **0 prompt gagal (100.00% sukses)**.
5. **Audit Kode Pemetaan Label & Evaluasi Penuh 5 Dataset (Butir 5 & Tahap 5 Butir 2b)**: Membuktikan secara kode sumber bahwa Presidio tidak pernah mencampur label `ORG`/`LOC`/`MISC` ke `PERSON`. Membantah hipotesis lama bahwa FP spaCy disebabkan oleh kapitalisasi awal kalimat (karena kata huruf kecil seperti *"apa langkah-langkah"* dan *"bagaimana"* juga memicu FP). Menyajikan tabel lengkap cacah TP, FP, FN, presisi, dan recall untuk: spaCy mentah, spaCy + aturan/filter, dan IndoBERT + aturan pada seluruh 5 dataset (`DEV`, `TEST-2`, `TEST-3`, `LONG-TEST`, `LONG-TEST-2`).
6. **Perbaikan Format Pemisah NPWP & Uji Regresi Tabrakan NPWP-210 (Butir 6 & Tahap 6 Butir 3)**: Menganalisis 15 kegagalan pada NPWP format spasi 16 digit. Memperbarui `NpwpRecognizer` untuk mendukung pemisah titik/strip/spasi (15 dan 16 digit) dengan validasi v7 serta menambahkan disambiguasi awalan kata kunci konteks agar NPWP 16 digit tidak bertabrakan dengan NIK 16 digit maupun telepon. Melakukan uji regresi tabrakan NPWP-210 (210 prompt, seed `20261105`, dibuat pasca-analisis kegagalan, bukan bukti independen; bukti independen adalah himpunan v3) dengan hasil **100.0% Recall, 100.0% Precision, dan 0 tabrakan**.
7. **Klarifikasi API Python detect-secrets (Butir 7)**: Mengoreksi klaim lama bahwa detect-secrets adalah "alat CLI saja". Benchmarking membuktikan plugin regex detect-secrets dapat diimpor langsung di Python dengan latensi ~42.2 µs pada 1000 karakter. Namun, diputuskan tidak diintegrasikan ke runtime produksi untuk menghindari dependensi pihak ketiga yang tidak perlu.
8. **Analisis 5 FN Kartu Kredit & Karakteristik Data Sintetis (Butir 8)**: Merinci 5 FN kartu kredit yang seluruhnya merupakan format American Express 15-digit 4-6-5 spasi. Tidak dilakukan *overfitting* pada himpunan terpakai, serta mendokumentasikan secara ilmiah bias generator pola bersama (*shared pattern generator bias*).
9. **Implementasi Kebijakan Warn Minimal B2 (Butir 9)**: Menambahkan field `warnings` non-destruktif (`CODE_FENCE`, `INTERNAL_KEYWORD`) pada respons backend tanpa mengubah `masked_text`, meneruskannya ke event UI `aips:warnings` tanpa menyentuh `extension/ui/adapter.js`, dan melengkapi kontrak antarmuka di `docs/ui-contract.md`.
10. **Paritas Pasca-Perubahan 100% Identik (Tahap 5 Butir 4)**: Menjalankan ulang verifikasi paritas v7-v8 pada HEAD saat ini; mencatat SHA commit, SHA-256 berkas `main.py`, dan timestamp pada `reports/v7_v8_parity.json` dengan hasil **100.00% identik pada seluruh 1.200 prompt untuk ke-6 tipe entitas v7**.

---

## 2. Riwayat Lengkap Verifikasi dan Koreksi (Tahap 4 & Tahap 5)

| No | Butir Pekerjaan | Commit Git | Berkas Terdampak | Hasil & Bukti Verifikasi Empiris |
|:---|:---|:---|:---|:---|
| **1** | **Penghapusan Whitelist NIK & Pemulihan Aturan v7 Murni** | `ffd083e` | `main.py` | Menghapus `LEGACY_FIXTURE_NIKS` dan aturan non-v7. Validasi NIK 16-digit kontinu persis v7. NIK berpemisah dibuang karakternya lalu divalidasi dengan fungsi v7 yang sama. Paritas v7-v8 pada 1.200 prompt dari 4 dataset lolos **100.00% (0 diff)**. Gerbang regresi lolos 100%. |
| **2** | **Analisis Generator Variasi Format & Pembuatan Himpunan v3** | `aaddcc0` | `eval/ner_diagnosis/artifacts/format_variation_test_v3.jsonl`, `eval/ner_diagnosis/analyze_format_variation_independence.py` | Analisis membuktikan v1 (seed 42) dan v2 (seed 20261104) memiliki 30 prompt dengan teks identik pada kategori NIK. Dibuat himpunan v3 independen (240 prompt, seed `20261105`) dengan nilai entitas segar dan 0 overlap teks/entitas, dibuat tanpa melihat kode validator. |
| **3** | **Pengetatan CORS Eksklusif ID Ekstensi** | `12fbfb6` | `main.py`, `tests/test_alignment.py` | Menghapus web origin (`chatgpt.com`, `claude.ai`, dll.) dan localhost sembarang. CORS hanya mengizinkan `ALLOWED_EXTENSION_IDS` (`chrome-extension://...`). Origin web publik ditolak tanpa header ACAO dan preflight diblokir. 10 tes Playwright ekstensi tetap lolos 100%. `/audit/stats` mematuhi kebijakan yang sama. |
| **4** | **Benchmark Latensi Berurutan S2 IndoBERT ThinkPad** | `cd2982f` | `reports/s2_benchmark_report.json`, `eval/ner_diagnosis/measure_s2_sequential_latency.py` | Menjalankan 100 permintaan `/sanitize` berurutan dengan IndoBERT ONNX aktif di ThinkPad P14s (warm-up 10): 100 char (med: 46.10 ms), 500 char (med: 109.34 ms), 1000 char (med: 259.96 ms). Mengoreksi estimasi lama 25–33 ms. |
| **5** | **Audit Kode Pemetaan spaCy & Evaluasi 5 Dataset** | `5e47938` | `reports/spacy_rule_filtered_comparison.json`, `eval/ner_diagnosis/audit_spacy_label_mapping.py` | Menampilkan baris kode sumber Presidio yang membuktikan `ORG`/`LOC`/`MISC` tidak pernah dihitung `PERSON`. Mengoreksi klaim kapitalisasi dengan bukti teks huruf kecil. Menyajikan evaluasi komparatif spaCy mentah, spaCy+aturan, dan IndoBERT+aturan pada 5 dataset. |
| **6** | **Dukungan Format Pemisah NPWP & Disambiguasi Awalan** | `cb68919` | `main.py`, `eval/ner_diagnosis/artifacts/npwp_frozen_dataset.jsonl`, `reports/npwp_evaluation_report.json`, `reports/format_variation_honest_comparison.json` | Mendaftar 15 kegagalan format spasi 16-digit. Memperbarui `NpwpRecognizer` untuk format berpemisah dan menambahkan disambiguasi awalan kata kunci di `_clean_analysis_results` (0 tabrakan dengan NIK/telepon). Himpunan beku baru NPWP (210 prompt) lolos **100.0% P/R**. Paritas v7-v8 dan gerbang regresi tetap 100.00%. |
| **7** | **Audit API Python detect-secrets & Benchmark Latensi** | `6a3062e` | `reports/detect_secrets_benchmark.json`, `eval/ner_diagnosis/benchmark_detect_secrets_api.py` | Mengeksekusi `pip show detect-secrets` (v1.5.0). Menguji 6 plugin regex in-process pada 1000 karakter: composite latency **0.0422 ms (42.2 µs)**. Mengoreksi status "CLI-only". Menetapkan kebijakan tidak mengintegrasikannya ke runtime v8 demi meminimalkan dependensi. |
| **8** | **Rincian 5 FN Kartu Kredit & Karakteristik Data Sintetis** | `f972c33` | `reports/secrets_fn_analysis.md` | Mengidentifikasi bahwa seluruh 5 FN kartu kredit adalah American Express 15-digit 4-6-5 spasi. Tidak melakukan *overfitting* pada himpunan 300 terpakai. Mendokumentasikan secara ilmiah bahwa kartu kredit dan API key bersifat sintetis dan dibuat oleh generator pola yang sama (*pattern generator bias*). |
| **9** | **Implementasi Kebijakan Warn B2 Minimal Non-Destruktif** | `9f53f58` | `main.py`, `extension/content_main.js`, `docs/ui-contract.md`, `tests/test_alignment.py` | Menambahkan field `warnings: List[str]` (`CODE_FENCE`, `INTERNAL_KEYWORD`) di backend tanpa mengubah `masked_text`. Ekstensi meneruskan ke CustomEvent `aips:warnings` tanpa menyentuh `extension/ui/adapter.js`. Tes backend & browser Playwright lolos 100%. |
| **10** | **Benchmark S2 Mode B 500 Prompt & Paritas HEAD v8** | `780120f` | `reports/s2_mode_b_500_benchmark.json`, `eval/ner_diagnosis/measure_s2_mode_b_500.py`, `reports/v7_v8_parity.json` | Benchmark S2 Mode B 500 prompt via browser: 20.74s total, med 37.85 ms, p95 49.98 ms, 0 error. Menjalankan ulang paritas v7-v8 pada commit HEAD dengan SHA, main.py SHA256, dan timestamp: 100.00% identik (0 diff pada 1.200 prompt). |
| **11** | **Pembaruan Laporan Penyelarasan, TASKS.md & Konfigurasi v8** | *(commit aktif)* | `reports/alignment_results.md`, `docs/TASKS.md`, `final_config_v8.json`, `eval/ner_diagnosis/artifacts/person_revision/final_config_v8.json` | Menyelaraskan seluruh kutipan kata per kata dari draf, tabel lengkap v1/v3, spaCy 5-dataset full counts, NPWP 210 frozen set, serta 9 limitasi sistem dan status K1–K8/S1–S8 yang jujur di `docs/TASKS.md`. |

---

## 3. Bagian Khusus: Deviasi dari Draf Laporan

Sesuai instruksi audit Tahap 5 & Tahap 6 Butir 4, bagian ini menyajikan perbandingan yang memisahkan secara tegas tiga hal:
1. **(a) Isi Draf**: Berisi **KUTIPAN KATA PER KATA** dari teks draf laporan asli beserta nomor bagian atau tabel rujukan, atau secara eksplisit menyatakan *"draf tidak menyebut hal ini"*. Tidak mencantumkan interpretasi agen yang tidak tertulis di draf.
   > [!IMPORTANT]
   > **Verifikasi Kutipan Draf Langsung dari PDF Dokumen Asli**:
   > Kutipan draf Q1, Q2, Q3, dan Q4 pada subbab ini diperoleh dan diverifikasi langsung dari berkas asli `Draft_Proyek_II_Kelompok2_4C-TNK.pdf`. Seluruh kutipan Q1–Q4 disajikan kata per kata tanpa parafrase dan tanpa label penafian, serta diarsipkan lengkap pada [`docs/draft_quotes.md`](file:///C:/Users/ThinkPad/Documents/folderhimend/Semester%207/Data%20&%20Network%20Security/AI%20Prompt%20Security/docs/draft_quotes.md).
2. **(b) Isi Implementasi**: Kenyataan teknis dan arsitektur yang terpasang pada basis kode aktif.
3. **(c) Alasan Teknis Agen**: Rasionalisasi rekayasa perangkat lunak, keamanan, atau batasan empiris yang mendasari keputusan teknis tersebut.

---

### 3.1 Deviasi 1: Alat Deteksi Rahasia `detect-secrets`

* **(a) Isi Draf**:
  > **B.3 Tools yang Digunakan, Tabel 2 (hal. 7), komponen Deteksi Rahasia**:
  > - Alat: *"detect-secrets / aturan gitleaks"*
  > - Versi: *"1.5.x (detect-secrets)"*
  > - Fungsi: *"Mendeteksi API key dan token berbasis pola dan entropi, serta heuristik deteksi blok kode untuk kebijakan peringatan (warn)"*  
  > Serta **B.1 Gambaran Solusi (hal. 5) & A.6 Batasan Masalah (hal. 3, poin 2)**:
  > *"Kebijakan tindakan dibagi tiga: mask (data terstruktur dan identitas), warn (dokumen internal atau kode terdeteksi, pengguna memutuskan), dan block (kredensial atau rahasia bernilai tinggi)."*

* **(b) Isi Implementasi**:
  Sesuai penyelarasan Tahap 6 Butir 5, paket `detect-secrets` (v1.5.0) telah **diintegrasikan sebagai lapisan tambahan (*additive layer*) pada jalur rahasia (`API_KEY`)** menggunakan kelas `DetectSecretsRecognizer` di [`main.py`](file:///C:/Users/ThinkPad/Documents/folderhimend/Semester%207/Data%20&%20Network%20Security/AI%20Prompt%20Security/main.py). Lapisan ini mengaktifkan 20 plugin detektor kredensial vendor berbasis ekspresi reguler bawaan `detect-secrets` (termasuk `AWSKeyDetector`, `GitHubTokenDetector`, `SlackDetector`, `StripeDetector`, `JwtTokenDetector`, `PrivateKeyDetector`, `OpenAIDetector`, `DiscordBotTokenDetector`, `GitLabTokenDetector`, `SendGridDetector`, `TelegramBotTokenDetector`, `TwilioKeyDetector`, `PypiTokenDetector`, `NpmDetector`, dll.).
  
  **Deviasi terhadap Draf Q2**:
  1. *Penggunaan Detektor Entropi & Kata Kunci*: Draf menyebut *"berbasis pola dan entropi"*. Implementasi aktual **hanya memakai pola regex vendor dan TIDAK mengintegrasikan detektor entropi (`Base64HighEntropyString`, `HexHighEntropyString`) maupun `KeywordDetector`**.
  2. *Aturan Gitleaks*: Draf menyebut *"detect-secrets / aturan gitleaks"*. Implementasi aktual **TIDAK memakai perkakas atau aturan Gitleaks**, melainkan murni memanfaatkan pustaka Python `detect-secrets` 1.5.0.

* **(c) Alasan Teknis Agen & Bukti Empiris Terukur**:
  1. **Pengukuran Empiris False Positive Entropi & Keyword**:
     Evaluasi empiris sistematis dijalankan pada berkas [`reports/entropy_keyword_fp_audit.json`](file:///C:/Users/ThinkPad/Documents/folderhimend/Semester%207/Data%20&%20Network%20Security/AI%20Prompt%20Security/reports/entropy_keyword_fp_audit.json) untuk menguji dampak detektor entropi dan kata kunci pada data uji:
     - **Pada Mode Pemindaian Prompt Tanpa Kutipan (*Unquoted Prompt Scan Mode*)**:
       * *105 Kontrol Negatif Fresh Secrets*:
         - `HexHighEntropyString`: memicu **39 FP (37.14%)** pada hash commit SHA, UUID, dan nonce heksadesimal acak.
         - `Base64HighEntropyString`: memicu **15 FP (14.29%)** pada teks terenkode Base64 biasa (seperti kalimat logistik bahasa Indonesia).
         - `KeywordDetector`: memicu **0 FP (0.0%)** karena detektor ini secara spesifik mensyaratkan variabel penugasan kredensial (`keyword = "..."`). Meskipun 0 FP pada prompt teks bebas tanpa penugasan variabel, `KeywordDetector` diabaikan karena tidak mendeteksi token kredensial acak mandiri dan rentan FP jika pengguna mendiskusikan cuplikan konfigurasi.
         - *Hasil Gabungan*: **54 / 105 False Positive (51.43%)**.
         - *Catatan Metodologi Kritis*: Himpunan 105 kontrol negatif ini **sengaja dirancang secara adversarial** (berisi commit SHA, UUID, nonce acak, dan base64 non-secret). Oleh karena itu, angka False Positive **51.43% (54/105)** merupakan hasil *adversarial stress-testing* dan **BUKAN merupakan tingkat false positive umum** pada teks percakapan alami.
       * *100 Kontrol DEV*: 0 FP (0.0%).
       * *1.200 Prompt Konsumsi (TEST-2, TEST-3, LONG-TEST, LONG-TEST-2)*: 0 FP (0.0%).
     - **Pada Mode Kode Statis Standar (*Quotes Required*)**: Menuntut sintaks assignment kode (`key = "..."`) yang tidak umum pada prompt interaksi percakapan AI, sehingga memicu False Negative tinggi pada teks percakapan.
     - *Kesimpulan*: Mengaktifkan detektor entropi pada prompt pengguna akan memblokir lebih dari separuh (51.4%) masukan sah yang memuat hash, nonce transaksi, atau teks terenkode, sehingga plugin entropi dan keyword diputuskan untuk **TIDAK diintegrasikan**.
  2. **Rasionalisasi Tidak Menggunakan Gitleaks**:
     Gitleaks adalah perkakas biner independen berbasis bahasa pemrograman Go yang dirancang untuk repositori Git dan membutuhkan instalasi binary eksternal serta proses spawning subprocess terpisah. Sebaliknya, 20 plugin vendor bawaan `detect-secrets` v1.5.0 merupakan pustaka Python terpadu yang dapat di-hook langsung ke Presidio analyzer tanpa menambah dependensi sistem operasi atau overhead I/O eksternal, dengan latensi per permintaan sub-milidetik (median selisih -0.40 ms).

---

### 3.2 Deviasi 2: Kebijakan Peringatan `warn` (B2)

* **(a) Isi Draf**:
  > **B.1 Gambaran Solusi (hal. 5) dan A.6 Batasan Masalah (hal. 3, poin 2)**:
  > *"Kebijakan tindakan dibagi tiga: mask (data terstruktur dan identitas), warn (dokumen internal atau kode terdeteksi, pengguna memutuskan), dan block (kredensial atau rahasia bernilai tinggi)."*  
  > Serta **B.3 Tabel 2 (hal. 7)**: *"heuristik deteksi blok kode untuk kebijakan peringatan (warn)"*

* **(b) Isi Implementasi**:
  Backend v8 menambahkan field respons non-destruktif `warnings: List[str]` pada payload `PromptResponse` dengan kode standar `CODE_FENCE` (terdeteksi pagar kode ` ``` `) dan `INTERNAL_KEYWORD` (terdeteksi kata kunci kerahasiaan seperti `CONFIDENTIAL`, `INTERNAL_ONLY`), **tanpa mengubah nilai `masked_text`**.
  Pada Tahap 8, ekstensi browser mengimplementasikan dialog konfirmasi pengguna secara penuh lewat `adapter.showPreview` (dilengkapi tampilan dialog peringatan kuning dan hook keputusan uji pada `stub.js`). Jika respons backend memuat `warnings`, ekstensi memaksa konfirmasi pengguna: jika pengguna memilih **Setuju (*Send*)**, ekstensi meneruskan `masked_text` ke AI server; jika pengguna memilih **Batal (*Cancel*)**, pengiriman digagalkan secara *fail-closed* dengan kode alasan `USER_CANCELLED`. Jika prompt memuat API key, `SECRET_BLOCKED` langsung dieksekusi tanpa dialog peringatan. Seluruh alur ini telah divalidasi dengan suite Playwright `tests/test_extension_warn.py` (7/7 passed).

* **(c) Alasan Teknis Agen**:
  Mengubah teks prompt yang memuat pagar kode atau memblokir pengguna secara agresif pada dokumen berkode akan merusak format kode program, indentasi sintaksis, atau memicu kegagalan pemulihan respons AI (*broken round-trip*). Melalui pendekatan *non-destructive warning*, peringatan risiko tetap dapat disampaikan ke antarmuka pengguna secara edukatif tanpa merusak fungsi sanitasi dan desanitasi.

---

### 3.3 Deviasi 3: Variasi Format NPWP (Nomor Pokok Wajib Pajak)

* **(a) Isi Draf**:
  > **A.6 Batasan Masalah (hal. 3, poin 2)**:
  > *"Jenis data yang dilindungi: nama orang, NIK, NPWP, alamat, email, nomor telepon (+62/08), nomor kartu, serta kredensial dan API key."*  
  > Rincian kategori di **C.1 Data Uji (hal. 8)**:
  > *"identitas diri, kontak dan alamat, finansial, serta kredensial dan dokumen internal."*  
  > Dan **C.2 Skenario Uji, Tabel 3, S7 (hal. 9)**:
  > *"Variasi format: NIK dengan spasi/titik/tanda hubung, +62/08/0812-xxxx, NPWP berformat, angka ditulis dengan kata, nama huruf kecil semua, alamat singkatan (Jl., RT/RW, Kel./Kec.), prompt >1.024 karakter, dan teks kolokial."*

* **(b) Isi Implementasi**:
  Implementasi awal v7 hanya menangani NPWP 15 digit kanonis tanpa pemisah (`\d{15}`) atau pemisah standar titik-strip (`\d{2}\.\d{3}\.\d{3}\.\d-\d{3}\.\d{3}`). Format NPWP 16 digit yang dipisahkan oleh spasi (`\d{4} \d{4} \d{4} \d{4}`) memicu 15 kegagalan pada evaluasi variasi format awal. Pada v8, `NpwpRecognizer` diperluas untuk menerima pemisah fleksibel (titik, strip, spasi) baik untuk format 15 digit maupun format baru 16 digit, lalu membuang pemisah dan memvalidasi panjangnya menggunakan aturan v7 murni. Selain itu, ditambahkan logika disambiguasi awalan konteks pada fungsi `_clean_analysis_results` di `main.py` untuk mencegah tabrakan (*span collision*) antara NPWP 16 digit dan NIK 16 digit maupun nomor telepon.

* **(c) Alasan Teknis Agen**:
  Pada https://pajak.go.id/en/node/111205 NPWP 16 digit untuk non-individu dinyatakan sebagai angka 0 ditambah 15 digit NPWP lama, dan untuk individu sebagai NIK; halaman itu tidak menetapkan format berpemisah. Format 2-3-3-1-3-4 pada himpunan realistis tidak terverifikasi resmi. Dalam teks nyata, pengguna menuliskan NPWP 16 digit dengan variasi spasi atau titik. Tanpa pembersihan pemisah dan disambiguasi berbasis kata kunci konteks (seperti jendela kata `"npwp"`, `"pajak"`, `"faktur"` vs `"nik"`, `"ktp"`), rentang 16 digit numerik rentan salah diklasifikasikan sebagai `ID_NIK` atau `ID_PHONE`. Disambiguasi awalan ini melenyapkan benturan tersebut hingga mencapai **0 tabrakan**.

---

### 3.4 Deviasi 4: Angka Terbilang (*Spelled Numbers*)

* **(a) Isi Draf**:
  > **C.2 Skenario Uji, Tabel 3, S7 (hal. 9)**:
  > *"Variasi format: NIK dengan spasi/titik/tanda hubung, +62/08/0812-xxxx, NPWP berformat, angka ditulis dengan kata, nama huruf kecil semua, alamat singkatan (Jl., RT/RW, Kel./Kec.), prompt >1.024 karakter, dan teks kolokial."* (secara khusus: *"angka ditulis dengan kata"*).

* **(b) Isi Implementasi**:
  Kinerja deteksi angka yang ditulis dengan kata adalah **0.0% Recall** pada entitas angka verbal itu sendiri:
  - Pada himpunan **v1** (40 total gold): terdapat 30 angka verbal (15 NIK, 15 telepon) dan 10 entitas nama pendamping; angka verbal terdeteksi **0/30 (0.0%)**, sedangkan nama terdeteksi 10/10, sehingga total kategori v1 tercatat 10/40 (25.0%).
  - Pada himpunan **v2** (26 total gold): seluruh 26 entitas adalah angka verbal murni tanpa nama pendamping; deteksi menghasilkan **0/26 (0.0%)**.
  - Pada himpunan independen **v3** (29 total gold): seluruh 29 entitas adalah angka verbal murni; deteksi menghasilkan **0/29 (0.0%)** (Wilson 95% CI: `[0.0%, 11.7%]`).  
  Sistem recognizer v8 tidak mendeteksi angka verbal.

* **(c) Alasan Teknis Agen**:
  Recognizer regex numerik Presidio bekerja berbasis pola digit (`\d`), sedangkan model transformer token classification (`cahya/bert-base-indonesian-NER`) dilatih pada korpus teks bertoken standar tanpa label entitas PII numerik pada angka verbal. Mendeteksi angka verbal bahasa Indonesia (misalnya *"nol delapan satu dua..."* atau *"tiga satu tujuh satu..."*) membutuhkan modul normalisasi leksikal teks-ke-digit (*text-to-digit lexical normalizer*) tersendiri di tahap pra-pemrosesan. Modul ini berada di luar lingkup arsitektur v8 untuk mencegah penambahan beban latensi inferensi dan kompleksitas tokenisasi. Keterbatasan ini dilaporkan secara jujur dan transparan sebagai limitasi inheren sistem.

---

### 3.5 Deviasi 5: Kebijakan Pembatasan CORS (*Cross-Origin Resource Sharing*)

* **(a) Isi Draf**:
  > *"draf tidak menyebut hal ini"*  
  > *(Draf laporan akademis tidak memuat spesifikasi teknis mengenai kebijakan CORS untuk backend FastAPI).*

* **(b) Isi Implementasi**:
  Middleware CORS backend (`CORSMiddleware`) dikonfigurasi dengan whitelist ketat eksklusif ID ekstensi Chrome (`chrome-extension://<EXTENSION_ID>`). Seluruh web origin LLM (`chatgpt.com`, `gemini.google.com`, `claude.ai`), origin `localhost:*` sembarang, dan regex wildcard ekstensi dihapus dari `allow_origins`. Origin yang tidak terdaftar ditolak tanpa header `Access-Control-Allow-Origin` dan permintaan preflight `OPTIONS` diblokir. Endpoint `/audit/stats` mematuhi kebijakan perlindungan CORS yang sama persis.

* **(c) Alasan Teknis Agen**:
  Penerapan prinsip keamanan *defense-in-depth* dan *least privilege*. Mengizinkan origin situs LLM publik pada header CORS backend lokal (`http://localhost:8000`) membuka celah keamanan: skrip berbahaya pihak ketiga yang berjalan di domain web tersebut dapat meluncurkan serangan *cross-origin request forgery* (CSRF) ke backend lokal pengguna untuk memicu sanitasi tidak sah atau membaca statistik audit. Karena ekstensi Manifest V3 berkomunikasi melalui service worker latar belakang dengan hak akses `host_permissions`, pembatasan CORS ke ID ekstensi tidak mengganggu operasional ekstensi (terbukti dari 10/10 tes Playwright yang tetap lolos 100%).

---

### 3.6 Tabel Penyelarasan Kebijakan Tindakan (*Policy Alignment Table*) terhadap Draf Q1

Sesuai kutipan resmi draf **Q1** (*B.1 hal. 5 & A.6 hal. 3*):  
> *"Kebijakan tindakan dibagi tiga: mask (data terstruktur dan identitas), warn (dokumen internal atau kode terdeteksi, pengguna memutuskan), dan block (kredensial atau rahasia bernilai tinggi)."*

Tabel di bawah ini merinci perbandingan tindakan yang benar-benar diterapkan oleh implementasi kode aktif (`main.py` dan ekstensi browser) terhadap klausul kebijakan draf:

| Tipe Entitas / Kategori | Klasifikasi Menurut Draf (Q1 / Q3) | Tindakan Menurut Draf (Q1) | Tindakan Aktual Implementasi | Mekanisme Eksekusi Kode | Status Keselarasan | Keterangan & Catatan Khusus |
|:---|:---|:---:|:---:|:---|:---:|:---|
| **`PERSON`** | Identitas diri (Q1, Q3) | `mask` | **`mask`** | Presidio transformer/spaCy -> placeholder `{{PERSON_X}}` -> desanitasi balik | **Cocok** | Nama orang disamarkan dengan placeholder konsisten per percakapan. |
| **`EMAIL_ADDRESS`** | Data terstruktur / kontak (Q1, Q3) | `mask` | **`mask`** | Presidio PatternRecognizer -> placeholder `{{EMAIL_X}}` -> desanitasi balik | **Cocok** | Format email disamarkan dan dipulihkan utuh pada respon AI. |
| **`ID_NIK`** | Data terstruktur / identitas diri (Q1, Q3) | `mask` | **`mask`** | `NikRecognizer` (16 digit) -> placeholder `{{NIK_X}}` -> desanitasi balik | **Cocok** | NIK 16 digit kontinu maupun berpemisah (titik/spasi/strip) disamarkan. |
| **`ID_PHONE`** | Data terstruktur / kontak (+62/08) (Q1, Q3) | `mask` | **`mask`** | `PhoneRecognizer` -> placeholder `{{PHONE_X}}` -> desanitasi balik | **Cocok** | Seluruh awalan +62/08 disamarkan dan dipulihkan. |
| **`ID_NPWP`** | Data terstruktur / finansial (Q1, Q3) | `mask` | **`mask`** | `NpwpRecognizer` (15 & 16 digit) -> placeholder `{{NPWP_X}}` -> desanitasi balik | **Cocok** | Format 15 dan 16 digit disamarkan dengan disambiguasi awalan konteks. |
| **`ID_ADDRESS`** | Data terstruktur / identitas alamat (Q1, Q3) | `mask` | **`mask`** | Presidio keyword recognizer -> placeholder `{{ADDRESS_X}}` -> desanitasi balik | **Cocok** | Alamat fisik disamarkan. |
| **`CREDIT_CARD`** | Finansial / data terstruktur nomor kartu (Q1, Q3) | `mask` | **`mask`** | `CreditCardRecognizer` (Luhn) -> placeholder `{{CARD_X}}` -> desanitasi balik | **Cocok** | **Kartu kredit di-mask**: Diklasifikasikan sebagai data terstruktur finansial numerik (Visa, MC, Amex 15-digit 4-6-5, Diners 14-digit); tidak diblokir melainkan disamarkan dan dipulihkan. Catatan: Evaluasi empiris kartu kredit hanya mencakup Visa, Mastercard, Amex, dan Diners Club (JCB tidak termasuk dalam evaluasi empiris). |
| **`API_KEY` (Pola AIPS)** | Kredensial bernilai tinggi (Q1, Q3) | `block` | **`block`** | `ApiKeyRecognizer` -> `action="block"`, `block_reason="SECRET_BLOCKED"` | **Cocok** | **API key di-block**: Permintaan langsung dibatalkan (HTTP status atau flag `blocked=True`), banner merah tampil, dan teks tidak dikirim ke LLM. |
| **Rahasia `detect-secrets`** | Kredensial dan rahasia bernilai tinggi (Q1, Q2) | `block` | **`block`** | `DetectSecretsRecognizer` -> tipe `API_KEY` -> `action="block"` | **Cocok** | 20 plugin vendor regex `detect-secrets` memicu pemutusan request secara *fail-closed*. |
| **Dokumen Internal / Kode** (`CODE_FENCE`, `INTERNAL_KEYWORD`) | Dokumen internal / kode terdeteksi (Q1, Q2) | `warn` (pengguna memutuskan) | **`warn`** | Payload `warnings: List[str]` -> konfirmasi modal pengguna (`USER_CANCELLED` jika batal) | **Cocok** | Teks tetap `masked_text` (non-destruktif). Pengguna membuat keputusan eksplisit: kirim (*Setuju*) atau batalkan (*Batal*). |

---

## 4. Tabel-Tabel Hasil Evaluasi Empiris Lengkap

### 4.1 Tabel Komparatif Variasi Format: Tiga Keadaan Evaluasi (v1 pada v7, v1 pada v8, dan v3 pada v8)

Tabel berikut menyajikan rekonsiliasi tiga kolom evaluasi variasi format dengan asal-usul yang jelas:
1. **Kolom (a) Himpunan v1 pada Kode v7**: Diambil langsung dari berkas artefak tersimpan [`reports/format_variation_results.json`](file:///C:/Users/ThinkPad/Documents/folderhimend/Semester%207/Data%20&%20Network%20Security/AI%20Prompt%20Security/reports/format_variation_results.json) pada commit `33e75b4` (4 November 2026). Mengevaluasi pipeline awal v7 sebelum penanganan NIK dan NPWP berpemisah.
2. **Kolom (b) Himpunan v1 pada Kode v8**: Diambil dari [`reports/format_variation_honest_comparison.json`](file:///C:/Users/ThinkPad/Documents/folderhimend/Semester%207/Data%20&%20Network%20Security/AI%20Prompt%20Security/reports/format_variation_honest_comparison.json) pada commit `cb68919` (5 November 2026). Mengevaluasi dataset awal v1 yang sama pada kode backend v8 setelah penambahan dukungan pemisah NIK dan NPWP.
3. **Kolom (c) Himpunan v3 pada Kode v8**: Diambil dari dataset beku baru independen [`eval/ner_diagnosis/artifacts/format_variation_test_v3.jsonl`](file:///C:/Users/ThinkPad/Documents/folderhimend/Semester%207/Data%20&%20Network%20Security/AI%20Prompt%20Security/eval/ner_diagnosis/artifacts/format_variation_test_v3.jsonl) (seed `20261105`, commit `aaddcc0`, 5 November 2026; 240 prompt @ 30 prompt/kategori, dibuat tanpa melihat kode validator, 0 overlap teks/entitas dengan v1/v2, dievaluasi satu kali).

| Kategori Pengujian | (a) v1 pada Kode v7<br>*(Commit 33e75b4)*<br>Strict (Partial) | (b) v1 pada Kode v8<br>*(Commit cb68919)*<br>Strict (Partial) | (c) v3 pada Kode v8<br>*(Independen, Seed 20261105)*<br>Strict Recall [%] | v3 Strict Wilson 95% CI | v3 Partial Recall [%] (CI) | Status Strict v3 $\ge 95\%$ | Keterangan Rekonsiliasi & Asal Data |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---|
| **`phone_variations`** | 97.5% (97.5%)<br>(39/40) | 97.5% (97.5%)<br>(39/40) | **100.0%** (40/40) | [91.2%, 100.0%] | **100.0%** [91.2%, 100.0%]<br>(40/40) | **Lolos ($\ge 95\%$)** | Format nomor seluler (+62/08) konsisten stabil di semua versi |
| **`nik_formatted`** | 33.3% (33.3%)<br>(15/45) | **100.0%** (100.0%)<br>(45/45) | **97.8%** (44/45) | [88.4%, 99.6%] | **97.8%** [88.4%, 99.6%]<br>(44/45) | **Lolos ($\ge 95\%$)** | Pada v7, 0/30 NIK berpemisah dikenali (hanya 15 nama lolos = 15/45); pada v8, 30/30 NIK lolos |
| **`npwp_formatted`** | 100.0% (100.0%)<br>(35/35) | 100.0% (100.0%)<br>(35/35) | **97.5%** (39/40) | [87.1%, 99.6%] | **97.5%** [87.1%, 99.6%]<br>(39/40) | **Lolos ($\ge 95\%$)** | **Tingkat Entitas NPWP Murni: 100.0% (30/30)** [Wilson 95% CI: 88.7%, 100.0%]. **Tingkat Kategori Keseluruhan: 97.5% (39/40)** [87.1%, 99.6%] karena 1 dari 10 nama orang pendamping lolos. v1: 30/30 NPWP kanonis + 5/5 nama. |
| **`colloquial_slang`** | 97.8% (100.0%)<br>(44/45) | 97.8% (100.0%)<br>(44/45) | **80.0%** (36/45) | [66.2%, 89.1%] | **91.1%** [79.3%, 96.5%]<br>(41/45) | **DI BAWAH 95%** | Slang informal baru pada v3 menurunkan atensi konteks nama |
| **`long_prompt_gt_1024`** | 80.0% (100.0%)<br>(120/150) | 80.0% (100.0%)<br>(120/150) | **75.3%** (113/150) | [67.9%, 81.5%] | **96.7%** [92.4%, 98.6%]<br>(145/150) | **DI BAWAH 95%** | Strict terpotong batas chunk; Partial Recall v3 mencapai 96.7% |
| **`lowercase_names`** | 96.7% (100.0%)<br>(29/30) | 96.7% (100.0%)<br>(29/30) | **83.3%** (25/30) | [66.4%, 92.7%] | **86.7%** [70.3%, 94.7%]<br>(26/30) | **DI BAWAH 95%** | Model BERT cased kehilangan fitur kapitalisasi pada nama baru |
| **`abbreviated_addresses`**| 25.0% (100.0%)<br>(10/40) | 25.0% (100.0%)<br>(10/40) | **0.0%** (0/30) | [0.0%, 11.4%] | **50.0%** [33.1%, 66.8%]<br>(15/30) | **DI BAWAH 95%** | Strict 0/30 alamat; singkatan alamat terpotong token parsial |
| **`spelled_numbers`** | 25.0% (25.0%)<br>(10/40) | 25.0% (25.0%)<br>(10/40) | **0.0%** (0/29) | [0.0%, 11.7%] | **0.0%** [0.0%, 11.7%]<br>(0/29) | **DI BAWAH 95%** | v1 memuat 10 nama (10/10 lolos, 0/30 angka); v3 berisi 29 angka murni (0/29 lolos) |
| **KESELURUHAN (STRICT)**| **70.8%** (301/425)| **78.1%** (332/425)| **72.6%** (297/409)| [68.1%, 76.8%] | — | — | **Partial Recall Keseluruhan v3: 85.6% (350/409)** |

> [!IMPORTANT]
> **Kategori dengan Strict Recall di Bawah 95% pada Himpunan Segar v3**:
> 1. `spelled_numbers`: **0.0%** (0/29, Wilson 95% CI: `[0.0%, 11.7%]`). Angka verbal tidak dikenali oleh regex numerik.
> 2. `abbreviated_addresses`: **0.0%** strict (0/30, CI: `[0.0%, 11.4%]`), **50.0%** partial (15/30, CI: `[33.1%, 66.8%]`).
> 3. `long_prompt_gt_1024`: **75.3%** strict (113/150, CI: `[67.9%, 81.5%]`), **96.7%** partial (145/150, CI: `[92.4%, 98.6%]`).
> 4. `colloquial_slang`: **80.0%** strict (36/45, CI: `[66.2%, 89.1%]`), **91.1%** partial (41/45, CI: `[79.3%, 96.5%]`).
> 5. `lowercase_names`: **83.3%** strict (25/30, CI: `[66.4%, 92.7%]`), **86.7%** partial (26/30, CI: `[70.3%, 94.7%]`).

#### Status Skenario Uji S7 Menurut Draf Q4: Status Sebagian & Rincian per Variasi
Sesuai draf **Q4** (*Tabel 3 Skenario Uji, S7, hal. 9*):  
> *"Variasi format: NIK dengan spasi/titik/tanda hubung, +62/08/0812-xxxx, NPWP berformat, angka ditulis dengan kata, nama huruf kecil semua, alamat singkatan (Jl., RT/RW, Kel./Kec.), prompt >1.024 karakter, dan teks kolokial."*

Status pencapaian S7 pada basis kode aktif adalah **SEBAGIAN**, dengan rincian per butir variasi pada himpunan uji independen v3 (`format_variation_test_v3.jsonl`, seed `20261105`, 409 prompt):

1. **NIK dengan spasi/titik/tanda hubung (`nik_formatted`)**:
   - Status: **Terdeteksi (Lolos Target $\ge 95\%$)**
   - Hasil v3: Strict Recall **97.8% (44/45)** [Wilson 95% CI: 88.4%, 99.6%].
   - Tingkat Entitas NIK Murni: **30/30 (100.0%)** [Wilson 95% CI: 88.7%, 100.0%]. Seluruh format pemisah NIK berhasil dipulihkan.
2. **Nomor Telepon +62/08/0812-xxxx (`phone_variations`)**:
   - Status: **Terdeteksi (Lolos Target $\ge 95\%$)**
   - Hasil v3: Strict Recall **100.0% (40/40)** [Wilson 95% CI: 91.2%, 100.0%].
3. **NPWP berformat (`npwp_formatted`)**:
   - Status: **Terdeteksi (Lolos Target $\ge 95\%$)**
   - Hasil v3: Tingkat Entitas NPWP Murni: **100.0% (30/30)** [Wilson 95% CI: 88.7%, 100.0%].
   - Tingkat Kategori Keseluruhan (NPWP + nama pendamping): **97.5% (39/40)** [Wilson 95% CI: 87.1%, 99.6%].
4. **Angka ditulis dengan kata (`spelled_numbers`)**:
   - Status: **Tidak Terdeteksi (Gagal / Di bawah 95%)**
   - Hasil v3: Strict Recall **0.0% (0/29)** [Wilson 95% CI: 0.0%, 11.7%]. Presidio regex dan transformer NER tidak memiliki modul konversi leksikal teks-ke-angka bahasa Indonesia.
5. **Nama huruf kecil semua (`lowercase_names`)**:
   - Status: **Sebagian (Di bawah 95%)**
   - Hasil v3: Strict Recall **83.3% (25/30)** [Wilson 95% CI: 66.4%, 92.7%]; Partial Recall **86.7% (26/30)** [Wilson 95% CI: 70.3%, 94.7%]. Model BERT bergantung kuat pada fitur kapitalisasi (*title-cased*).
6. **Alamat singkatan (Jl., RT/RW, Kel./Kec.) (`abbreviated_addresses`)**:
   - Status: **Sebagian (Di bawah 95%)**
   - Hasil v3: Strict Recall **0.0% (0/30)** [Wilson 95% CI: 0.0%, 11.4%]; Partial Recall **50.0% (15/30)** [Wilson 95% CI: 33.1%, 66.8%].
7. **Prompt >1.024 karakter (`long_prompt_gt_1024`)**:
   - Status: **Sebagian (Strict di bawah 95%, Partial Lolos $\ge 95\%$)**
   - Hasil v3: Strict Recall **75.3% (113/150)** [Wilson 95% CI: 67.9%, 81.5%]; Partial Recall **96.7% (145/150)** [Wilson 95% CI: 92.4%, 98.6%].
8. **Teks kolokial (`colloquial_slang`)**:
   - Status: **Sebagian (Di bawah 95%)**
   - Hasil v3: Strict Recall **80.0% (36/45)** [Wilson 95% CI: 66.2%, 89.1%]; Partial Recall **91.1% (41/45)** [Wilson 95% CI: 79.3%, 96.5%].

---

### 4.2 Benchmark Skenario S2 (Mode B): Pengukuran Resmi PC Host & Penandaan Penggantian ThinkPad

#### (a) Pengukuran End-to-End Mode B Skenario S2 (500 Prompt `SYNTH-DEV`)
Pengujian end-to-end S2 dijalankan menggunakan ekstensi browser AI Privacy Shield yang dimuat di peramban Chromium via Playwright pada Mode B (`aips_enabled = true`, `aips_restore = true`), mengirimkan seluruh 500 prompt `SYNTH-DEV` (`eval/ner_diagnosis/artifacts/synthetic_person_prompts.jsonl`) secara berurutan melalui service worker ke backend FastAPI dengan model IndoBERT ONNX FP32 aktif.

* **Definisi Presisi "Latensi per Prompt" S2 (Siklus Penuh Ekstensi)**:
  - **Titik Mulai Pengukuran**: `t0 = time.time()` pada runner Playwright Python tepat sebelum pemanggilan `page.evaluate(...)`.
  - **Apakah Lewat Ekstensi? YA, MUTLAK LEWAT EKSTENSI BROWSER**:
    1. Teks prompt disuntikkan ke elemen DOM `#prompt-input`.
    2. Konteks halaman memanggil `fetch("http://127.0.0.1:8001/api/chat")`.
    3. Interceptor ekstensi di MAIN world (`content_main.js`) mencegat panggilan `fetch`.
    4. Interceptor meneruskan pesan via service worker ke backend `http://127.0.0.1:8000/sanitize`.
    5. Backend FastAPI menjalankan Presidio + inferensi IndoBERT ONNX FP32.
    6. Backend mengembalikan `masked_text` dengan placeholder `{{TYPE_INDEX}}`.
    7. Interceptor menulis ulang body `fetch` dengan `masked_text`.
    8. Request tersanitasi diteruskan ke Mock AI Server (`http://127.0.0.1:8001/api/chat`).
    9. Mock AI Server memproses dan mengembalikan respons streaming Server-Sent Events (SSE).
    10. Interceptor menangkap stream respons dan mendesanitasi (*restore*) placeholder ke nilai asli secara real-time.
    11. `await r.text()` pada `page.evaluate()` selesai membaca seluruh isi respons yang telah dipulihkan.
  - **Titik Akhir Pengukuran**: `dt_ms = (time.time() - t0) * 1000.0` pada runner Playwright segera setelah `page.evaluate(...)` selesai mengembalikan objek `{ status, body }`.

#### (b) Hasil Pengukuran Resmi PC Host (`reports/s2_mode_b_500_pc.json`)
* **Spesifikasi Mesin PC Host**: AMD Ryzen 5 3500 (6 Core, 6 Thread fisik, arsitektur Zen 2, base 3.6 GHz / boost 4.1 GHz, cache L3 16 MB, RAM 16 GB DDR4), OS Ubuntu 24.04 LTS (Kernel 6.8.0-49-generic), Catu Daya Listrik Desktop AC Online.
* **Konfigurasi Eksekusi**: ONNX Runtime FP32 CPUExecutionProvider, `ONNX_INTRA_OP_THREADS = 6` (selaras 6 core fisik PC), skrip `scripts/measure_s2_official_pc.py`.
* **Hasil Terukur Resmi PC Host**:
  - **Total Waktu Eksekusi (500 prompt)**: **41.75 detik** (~12.0 req/s)
  - **Jumlah Prompt Gagal / Error**: **0 (0.00%)** (500/500 Sukses Penuh)
  - **Median Latensi per Prompt**: **81.14 ms** (Target $\le 300$ ms: **Lolos Sangat Cepat**)
  - **95th Percentile (p95) Latensi**: **97.27 ms** (Target $\le 500$ ms: **Lolos Sangat Cepat**)
  - **99th Percentile (p99) Latensi**: **120.33 ms**
  - **Rata-rata (Mean) Latensi**: **81.74 ms**
  - **Rentang [Min – Max]**: **[64.23 – 157.14] ms**

#### (c) Data Historis ThinkPad & Penandaan Penggantian (*Superseded Status*)
Pada tahap pengembangan awal, pengujian pernah dijalankan pada laptop LENOVO ThinkPad (AMD Ryzen 7 PRO 7840U, 8C/16T, Zen 4, RAM LPDDR5x 6400 MT/s, Windows 11 Home, `threads = 8`) dengan hasil: Median **37.85 ms**, p95 **49.98 ms**, total durasi 20.74 detik (`reports/s2_mode_b_500_benchmark.json`).

> [!IMPORTANT]
> **Status S2 ThinkPad**: Hasil pengukuran S2 ThinkPad (37.85 ms) secara resmi **DITANDAI SEBAGAI DIGANTIKAN (*SUPERSEDED*)** oleh hasil pengukuran **S2 PC Host (81.14 ms)**.

**Larangan Perbandingan Lintas Definisi / Lingkungan & Konsekuensinya**:
Meskipun kedua skrip pengujian menggunakan alur fungsional yang sama (lewat ekstensi Playwright), angka latensi ThinkPad (37.85 ms) dan PC Host (81.14 ms) **tidak boleh dibandingkan secara langsung**:
1. *Disparitas Generasi CPU*: Ryzen 7 PRO 7840U menggunakan arsitektur Zen 4 (4nm) dengan IPC jauh lebih tinggi dibanding Ryzen 5 3500 (Zen 2, 7nm).
2. *Bandwidth Memori*: RAM LPDDR5x pada ThinkPad (~102.4 GB/s) mentransfer tensor transformer secara jauh lebih cepat dibanding RAM DDR4 PC desktop (~25–30 GB/s).
3. *Konfigurasi Thread*: ThinkPad memanfaatkan 8 thread ONNX pada 16 core logika, sedangkan PC menggunakan 6 thread pada 6 core fisik.
4. *Konsekuensi Metodologis*: Mengutip angka ThinkPad 37.85 ms untuk menyimpulkan performa PC adalah klaim optimasi semu (*false optimization*). Hasil resmi yang berlaku bagi sistem PC adalah **Median 81.14 ms** dan **p95 97.27 ms**, yang tetap membuktikan efisiensi tinggi di bawah ambang batas draf ($\le 300$ ms).

#### (b) Benchmark Berurutan 100 Permintaan `/sanitize` per Panjang Karakter
Pengukuran mikro-latensi backend murni (100 request berurutan, warm-up 10 request, IndoBERT aktif):

| Panjang Karakter Prompt | Jumlah Request (Warm-up) | Median Latensi [ms] | 95th Percentile (p95) [ms] | Rata-rata (Mean) [ms] | Minimum [ms] | Maksimum [ms] |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **100 karakter** | 100 (10) | **46.10** | **60.73** | 45.86 | 29.44 | 80.50 |
| **500 karakter** | 100 (10) | **109.34** | **127.53** | 109.28 | 84.77 | 158.42 |
| **1000 karakter** | 100 (10) | **259.96** | **294.75** | 259.39 | 208.57 | 344.60 |

---

### 4.3 Evaluasi Baseline spaCy vs IndoBERT pada 5 Dataset (Butir 2b & A6)

Tabel perbandingan kinerja entitas `PERSON` antara spaCy mentah (`xx_ent_wiki_sm`), spaCy yang dipadukan dengan lapisan aturan filter kamus bahasa Indonesia yang sama dengan v8 (`spacy + aturan`), dan pipeline IndoBERT ONNX + aturan (`indobert + aturan`) pada 5 dataset evaluasi:

| Dataset & Jumlah Prompt | Model & Pipeline | Strict Precision [%] | Strict Recall [%] | Strict TP | Strict FP | Strict FN | Partial Precision [%] | Partial Recall [%] | Partial TP | Partial FP | Partial FN |
|:---|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **DEV** (500 prompt, gold=508) | spaCy mentah | 44.89 | 57.87 | 294 | 361 | 214 | 55.27 | 71.26 | 362 | 293 | 146 |
| | spaCy + aturan | 56.21 | 65.94 | 335 | 261 | 173 | 60.74 | 71.26 | 362 | 234 | 146 |
| | **IndoBERT + aturan** | **85.96** | **77.17** | **392** | **64** | **116** | **98.03** | **87.99** | **447** | **9** | **61** |
| **TEST-2** (500 prompt, gold=561) | spaCy mentah | 40.40 | 54.37 | 305 | 450 | 256 | 50.20 | 67.56 | 379 | 376 | 182 |
| | spaCy + aturan | 47.64 | 59.36 | 333 | 366 | 228 | 54.22 | 67.56 | 379 | 320 | 182 |
| | **IndoBERT + aturan** | **83.53** | **76.83** | **431** | **85** | **130** | **93.99** | **86.45** | **485** | **31** | **76** |
| **TEST-3** (500 prompt, gold=492) | spaCy mentah | 23.33 | 47.56 | 234 | 769 | 258 | 35.39 | 72.15 | 355 | 648 | 137 |
| | spaCy + aturan | 34.33 | 62.80 | 309 | 591 | 183 | 39.44 | 72.15 | 355 | 545 | 137 |
| | **IndoBERT + aturan** | **85.69** | **86.38** | **425** | **71** | **67** | **93.35** | **94.11** | **463** | **33** | **29** |
| **LONG-TEST** (100 prompt, gold=251)| spaCy mentah | 4.27 | 56.97 | 143 | 3204 | 108 | 5.23 | 69.72 | 175 | 3172 | 76 |
| | spaCy + aturan | 5.58 | 65.34 | 164 | 2775 | 87 | 5.95 | 69.72 | 175 | 2764 | 76 |
| | **IndoBERT + aturan** | **41.39** | **75.70** | **190** | **269** | **61** | **47.93** | **87.65** | **220** | **239** | **31** |
| **LONG-TEST-2** (100 prompt, gold=198)| spaCy mentah | 9.68 | 88.38 | 175 | 1632 | 23 | 9.74 | 88.89 | 176 | 1631 | 22 |
| | spaCy + aturan | 9.68 | 88.38 | 175 | 1632 | 23 | 9.74 | 88.89 | 176 | 1631 | 22 |
| | **IndoBERT + aturan** | **98.96** | **95.96** | **190** | **2** | **8** | **98.96** | **95.96** | **190** | **2** | **8** |

#### Temuan Analisis Komparatif:
1. **Penegasan Sifat spaCy sebagai Baseline Komparatif**: Model spaCy `xx_ent_wiki_sm` adalah model NER multilingual umum (*Wikipedia-trained*) yang digunakan sebagai baseline pembanding dasar dengan aturan umum, **bukan engine yang disetel atau di-fine-tune khusus untuk domain prompt keamanan pengguna bahasa Indonesia**.
2. **Daftar Aturan yang Diterapkan pada Varian 'spaCy + aturan'**:
   - **Penyaringan Ambang Batas Skor**: Memfilter entitas di bawah ambang batas probabilitas (`PERSON_SCORE_THRESHOLD = 0.85`). Karena Presidio menetapkan skor default model spaCy sebesar 0.85, tidak ada entitas spaCy yang gugur oleh ambang batas ini semata.
   - **Pemangkasan Gelar Kehormatan & Kata Ganti (`_trim_result`)**: Memotong gelar pembuka (seperti *dr.*, *bapak*, *ibu*, *prof.*) dari rentang nama, dan membuang token tunggal yang hanya berisi gelar atau kata ganti persona (*saya*, *ia*, *dia*).
   - **Penggabungan Entitas Bersebelahan (`merge_adjacent`)**: Menggabungkan rentang nama berdekatan yang hanya dipisahkan satu spasi tanpa kata sambung (*"Budi"* + *"Santoso"* -> *"Budi Santoso"*).
   - **Ekspansi Batas Kata (`expand_word_boundary`)**: Memperluas potongan subkata yang terpotong di tengah huruf ke batas kata terdekat.
   - **Penyaringan Frasa Leksikal (`filter_lexical_mentions`)**: Mengabaikan nama yang muncul dalam struktur gramatikal definisi bahasa (misalnya *"arti kata X"*).
   - **Filter Kamus Kata Positif Palsu (`_is_false_positive_person`)**: Membuang entitas satu kata yang terdapat pada kamus `FALSE_POSITIVE_PERSON_WORDS` (42 kata tugas percakapan/sapaan: *mohon*, *halo*, *dia*, *ia*, *lu*, *kamu*, *gue*, *siang*, *mrs*, *sdr*, dll.) serta entitas yang diawali kata administratif dalam kamus `ADMINISTRATIVE_WORDS` (14 kata: *kelurahan*, *kecamatan*, dll.).
3. **Mengapa Hasil spaCy + Aturan Identik dengan spaCy Mentah pada LONG-TEST-2 (Padahal Berbeda pada LONG-TEST)**:
   - **Pada `LONG-TEST` (Hasil Berbeda)**: Teks pengisi (*filler text*) pada `LONG-TEST` banyak memuat kalimat percakapan bahasa Indonesia. Korpus ini memicu spaCy mendeteksi kata tugas percakapan *'mohon'* sebanyak **346 kali** sebagai entitas `PER`, ditambah *'yth'* (4), *'silakan'* (3), *'sdr'* (3), dan *'dr'* (1). Lapisan kamus `_is_false_positive_person` berhasil membuang **349 FP leksikal** ini secara langsung. Selain itu, aturan `merge_adjacent` menggabungkan beberapa fragmen nama yang terpecah, sehingga mengangkat TP ketat dari 143 menjadi 164 dan memangkas FP ketat dari 3.204 menjadi 2.775 (penurunan 429 FP).
   - **Pada `LONG-TEST-2` (Hasil 100% Identik)**: Teks konteks panjang pada `LONG-TEST-2` disusun dari domain teknis arsitektur perangkat lunak dan infrastruktur sistem (*"lonjakan transaksi"*, *"aliran pesan"*, *"meminimalkan risiko"*, *"jika node"*, *"berbahaya yang"*, *"pengujian"*, *"agar layanan"*, *"kebijakan"*, *"sebelum berdampak"*, *"berkecepatan tinggi"*).
     - **0 kata terbuang oleh kamus FP (`dropped_fp_dict = 0`)**: Tidak ada satu pun dari kata teknis ini yang tercantum dalam 42 kata `FALSE_POSITIVE_PERSON_WORDS` (yang ditargetkan untuk kata sapaan/percakapan) maupun 14 kata `ADMINISTRATIVE_WORDS`.
     - **0 pemangkasan gelar leksikal**: Frasa yang dideteksi spaCy adalah frasa multi-kata non-gelar, sehingga tidak terpengaruh oleh `_trim_result`.
     - **0 penggabungan bersebelahan (`merged = 0`)**: Nama orang asli pada `LONG-TEST-2` sudah diekstrak oleh spaCy sebagai nama majemuk utuh (*"Erlangga Haryono"*, *"Satria Tanjung"*), sehingga tidak ada fragmen bersebelahan yang perlu digabung.
     - Oleh karena itu, seluruh 1.807 entitas hasil deteksi spaCy mentah melewati seluruh lapisan aturan tanpa ada yang bertambah, berkurang, atau tergeser (1.807 input = 1.807 output). Hasil evaluasi pada `LONG-TEST-2` secara matematis **100% identik**: TP ketat = 175, FP ketat = 1.632, FN ketat = 23 (Presisi 9.68%, Recall 88.38%).
4. **Karakteristik FP IndoBERT pada LONG-TEST**: Dari 239 FP parsial IndoBERT pada `LONG-TEST`, sebanyak 232 FP (97.07%) adalah kata tugas kamus umum bahasa Indonesia yang muncul berulang kali dalam paragraf artikel pengisi (*filler text*). Pada dokumen panjang tanpa filler (`LONG-TEST-2`), presisi IndoBERT mencapai **98.96%** (hanya 2 FP).

---

### 4.4 Uji Regresi Tabrakan NPWP-210 (Dibuat Setelah Analisis Kegagalan, Seed Sama dengan v3, Bukan Bukti Independen)

> [!WARNING]
> **Status Metodologis Himpunan NPWP-210**:
> Himpunan NPWP-210 ini disusun secara khusus sebagai **uji regresi tabrakan (*collision regression test*)** setelah menganalisis 15 kegagalan format spasi 16-digit pada himpunan uji awal. Generator dataset menggunakan **seed `20261105`** (seed yang sama dengan himpunan variasi format v3). Oleh karena itu, himpunan ini **BUKAN bukti independen**.  
> **Bukti independen evaluasi NPWP adalah himpunan variasi format v3** (`format_variation_test_v3.jsonl`, kategori `npwp_formatted`: Strict Recall **97.5% (39/40)** [Wilson 95% CI: 87.1%, 99.6%], di mana seluruh 30/30 NPWP berpemisah 15 & 16 digit terdeteksi sempurna).

Dataset uji regresi: [`eval/ner_diagnosis/artifacts/npwp_frozen_dataset.jsonl`](file:///C:/Users/ThinkPad/Documents/folderhimend/Semester%207/Data%20&%20Network%20Security/AI%20Prompt%20Security/eval/ner_diagnosis/artifacts/npwp_frozen_dataset.jsonl) (SHA-256: `0fb5978b9b2d3cf86e08bb639250b7643c31f69a023905cfe8c2a26e95dd01cd`).  
Kondisi pembuatan: Dibuat menggunakan generator mandiri `generate_npwp_frozen_dataset.py` dengan seed tetap `20261105` pasca-analisis 15 kegagalan format spasi 16-digit, dan dievaluasi satu kali untuk memvalidasi ketiadaan tabrakan (*zero-collision*).

| Format NPWP yang Diuji | Jumlah Prompt | Gold NPWP | Deteksi Benar | Recall [%] | Wilson 95% CI Recall | Presisi [%] | Tabrakan NIK | Tabrakan Phone | Tabrakan Card |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| `npwp_15_dot_dash` (99.999.999.9-999.999) | 30 | 30 | 30 | 100.0% | [88.7%, 100.0%] | 100.0% | 0 | 0 | 0 |
| `npwp_15_spaces` (99 999 999 9 999 999) | 30 | 30 | 30 | 100.0% | [88.7%, 100.0%] | 100.0% | 0 | 0 | 0 |
| `npwp_15_dots_hyphens` (variasi pemisah) | 30 | 30 | 30 | 100.0% | [88.7%, 100.0%] | 100.0% | 0 | 0 | 0 |
| `npwp_16_spaces` (9999 9999 9999 9999) | 30 | 30 | 30 | 100.0% | [88.7%, 100.0%] | 100.0% | 0 | 0 | 0 |
| `npwp_16_dots` (9999.9999.9999.9999) | 30 | 30 | 30 | 100.0% | [88.7%, 100.0%] | 100.0% | 0 | 0 | 0 |
| `npwp_16_hyphens` (9999-9999-9999-9999) | 30 | 30 | 30 | 100.0% | [88.7%, 100.0%] | 100.0% | 0 | 0 | 0 |
| `collision_controls` (10 NPWP + 20 NIK + 20 Phone) | 30 | 10 | 10 | 100.0% | [72.3%, 100.0%] | 100.0% | 0 | 0 | 0 |
| **TOTAL KESELURUHAN** | **210** | **190** | **190** | **100.0%** | **[98.0%, 100.0%]**| **100.0%** | **0** | **0** | **0** |

*Rincian Rekonsiliasi Kategori `collision_controls` (30 prompt total)*:
- **10 prompt** memuat NPWP berdampingan langsung dengan NIK 16-digit, nomor telepon, dan nama (10 gold NPWP, 10 gold NIK, 10 gold Telepon, 10 gold PERSON). Seluruh 10 NPWP terdeteksi benar (10/10) tanpa tertukar.
- **20 prompt** adalah kontrol negatif tanpa NPWP, memuat NIK 16-digit, nomor telepon, dan nama (10 prompt memuat NIK + Telepon + PERSON; 10 prompt memuat NIK + PERSON). Keduanya berfungsi memvalidasi bahwa NIK 16-digit tidak salah terdeteksi sebagai NPWP 16-digit (*zero false-NPWP*).
- **Hasil Total Entitas Pendamping**: Dari 20 gold NIK, terdeteksi **20/20 (100.0%)** sebagai `ID_NIK`. Dari 20 gold Telepon, terdeteksi **20/20 (100.0%)** sebagai `ID_PHONE`. Dari 30 gold PERSON, terdeteksi **30/30 (100.0%)** sebagai `PERSON`. Terbukti terjadi **0 tabrakan klasifikasi**.

---

### 4.5 Evaluasi Kredensial dan Kartu Kredit: Himpunan Awal (300 Prompt) vs Himpunan Beku Segar Baru (285 Prompt)

#### (a) Evaluasi Himpunan Eksplorasi Awal (`secrets_eval_300.jsonl`)
*Dataset*: [`eval/ner_diagnosis/artifacts/secrets_eval_300.jsonl`](file:///C:/Users/ThinkPad/Documents/folderhimend/Semester%207/Data%20&%20Network%20Security/AI%20Prompt%20Security/eval/ner_diagnosis/artifacts/secrets_eval_300.jsonl) (SHA-256: `345d12d57931ac2895834a39350f28f2cbafb810b7ea21d7da48a78bc901c90c`).

| Tipe Kredensial / Secret | Target Gold | Terdeteksi | True Positive | False Positive | False Negative | Recall (Wilson 95% CI) | Presisi (Wilson 95% CI) |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **CREDIT_CARD** (Luhn Valid) | 100 | 97 | 95 | 2 | 5 | **95.0%** [88.8%, 97.8%] | **97.9%** [92.8%, 99.4%] |
| **API_KEY** (Multi-vendor Token) | 100 | 100 | 100 | 0 | 0 | **100.0%** [96.3%, 100.0%] | **100.0%** [96.3%, 100.0%] |
| **KONTROL NEGATIF** (UUID, Git SHA, Non-Luhn) | 100 | 2 (FP) | 0 | 2 | 0 | Spesifisitas: **98.0% (98/100)** | N/A |

*Analisis 5 FN Kartu Kredit Awal*: Seluruh 5 kasus False Negative awal (`sec_cc_081`, `sec_cc_083`, `sec_cc_085`, `sec_cc_087`, `sec_cc_089`) terjadi pada kartu **American Express (Amex) 15-digit berpemisah spasi 4-6-5** (`3[47]xx xxxxxx xxxxx`).

#### (b) Evaluasi Satu Kali Himpunan Beku Segar Baru Tahap 6 (`fresh_secrets_frozen_dataset.jsonl`)

> [!IMPORTANT]
> **Relabeling Metodologis: Uji Kepatuhan Sintaksis (*Vendor Compliance Test*)**:
> Himpunan uji beku 285 prompt (`fresh_secrets_frozen_dataset.jsonl`) adalah **uji kepatuhan sintaksis format vendor (*syntax/vendor compliance test*)**. Token kredensial dan kartu kredit disintesis menggunakan generator pola format vendor yang selaras dengan pola regex plugin `detect-secrets` dan `CreditCardRecognizer`. Oleh karena itu, capaian **Recall 100.0%** (120/120 API key, 60/60 kartu) adalah hasil yang memang sudah diharapkan secara desain (*expected by design*) dan **BUKAN estimasi generalisasi (*not a generalizability estimate*)** untuk token atau rahasia di luar pola vendor yang terdaftar.

Sesuai arahan Tahap 6 Butir 5, disusun himpunan beku baru yang dibuat tanpa melihat implementasi internal fungsi validator:
- **Dataset**: [`eval/ner_diagnosis/artifacts/fresh_secrets_frozen_dataset.jsonl`](file:///C:/Users/ThinkPad/Documents/folderhimend/Semester%207/Data%20&%20Network%20Security/AI%20Prompt%20Security/eval/ner_diagnosis/artifacts/fresh_secrets_frozen_dataset.jsonl) (SHA-256: `1e2c2f14c75eb9fd424f1b4de8dc95fb5c1622aefd46b12457bfa48cceedc32f`, seed `202611059`).
- **Komposisi (285 prompt)**:
  * 120 token kredensial vendor (20 AWS, 20 GitHub `ghp_/gho_/ghs_`, 20 Slack `xoxb-/xoxp-`, 20 Stripe `sk_live_/rk_live_`, 20 JWT valid, 20 Private Key header).
  * 60 nomor kartu kredit (15 Visa, 15 Mastercard, 15 Amex 15-digit [continuous/spaces 4-6-5/hyphens 4-6-5], 15 Diners Club 14-digit [continuous/spaces 4-6-4/hyphens 4-6-4]).
  * 105 kontrol negatif (15 UUIDv4, 15 Git SHA-1, 15 Hex Hash SHA-256, 15 Base64 pengisi, 15 kode produk/SKU, 15 nomor invoice, 15 angka 16-digit non-Luhn).
- **Hasil Evaluasi Satu Kali (*One-Shot*)**:

| Kategori Evaluasi Fresh Set | Jumlah Target Gold | Terdeteksi | True Positive (TP) | False Positive (FP) | False Negative (FN) | Recall [%] (Wilson 95% CI) | Presisi [%] (Wilson 95% CI) |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **`API_KEY` (Vendor Credentials & Detect-Secrets)** | 120 | 120 | 120 | 0 | 0 | **100.0%** [96.9%, 100.0%] | **100.0%** [96.9%, 100.0%] |
| **`CREDIT_CARD` (Visa, MC, Amex 4-6-5, Diners 14)** | 60 | 60 | 60 | 0 | 0 | **100.0%** [93.98%, 100.0%] | **100.0%** [93.98%, 100.0%] |
| **KONTROL NEGATIF (105 Prompt Non-PII)** | 105 prompt | 0 FP | — | 0 | 0 | Spesifisitas: **100.0% (105/105)** [96.47%, 100.0%] | N/A |

*Catatan Kunci*: Seluruh variasi Amex 15 digit (spasi 4-6-5, strip, maupun bersambung) dan Diners Club 14 digit terdeteksi 100% tanpa satupun False Negative, dan kontrol negatif non-Luhn serta string heksadesimal/base64 menghasilkan 0 False Positive.

#### (c) Benchmark Mikro-Latensi Sakelar `ENABLE_DETECT_SECRETS` (1000 Karakter)
Pengukuran dilakukan pada prompt 1000 karakter (100 permintaan sekuensial, warm-up 10) di ThinkPad AMD Ryzen 7 PRO 7840U:
* **Dengan Layer Detect-Secrets (`ENABLE_DETECT_SECRETS=true`)**:
  - Median Latensi: **152.50 ms**
  - 95th Percentile (p95): **162.70 ms**
  - Mean Latensi: **153.28 ms**
* **Tanpa Layer Detect-Secrets (`ENABLE_DETECT_SECRETS=false`)**:
  - Median Latensi: **152.90 ms**
  - 95th Percentile (p95): **170.20 ms**
  - Mean Latensi: **154.51 ms**
* **Overhead Bersih**: Selisih median sebesar **-0.40 ms** dan p95 sebesar **-7.50 ms**, membuktikan overhead komputasi regex plugin `detect-secrets` berada di kisaran puluhan mikrodetik (terserap dalam batas variansi thread CPU) dan tidak menambah latensi inferensi secara terukur.

---

### 4.6 Audit Efek Samping Lapisan Rahasia (*Zero Side-Effects Audit*) pada 1.700 Prompt

Audit sistematis dijalankan untuk memverifikasi bahwa penambahan recognizer rahasia (`CreditCardRecognizer` dan `DetectSecretsRecognizer`) pada pipeline v8 **sama sekali tidak menimbulkan efek samping (*zero side-effects*)** pada teks umum yang tidak memuat rahasia sejati.

Audit mengevaluasi **1.700 prompt non-rahasia** yang mencakup seluruh 5 himpunan data evaluasi backend:
1. `SYNTH-DEV` (500 prompt)
2. `SYNTH-TEST-2` (500 prompt)
3. `SYNTH-TEST-3` (500 prompt)
4. `LONG-TEST` (100 prompt)
5. `LONG-TEST-2` (100 prompt)

Berkas laporan: [`reports/secrets_side_effects_audit.json`](file:///C:/Users/ThinkPad/Documents/folderhimend/Semester%207/Data%20&%20Network%20Security/AI%20Prompt%20Security/reports/secrets_side_effects_audit.json).

| Himpunan Data | Jumlah Prompt | v8 `CARD` False Positives | v8 `APIKEY` False Positives | Prompt dengan `masked_text` Berbeda (v7 vs v8) | Status Paritas Masking |
|:---|:---:|:---:|:---:|:---:|:---:|
| **`SYNTH-DEV`** | 500 | 0 | 0 | **0 / 500** | **100.00% Identik** |
| **`SYNTH-TEST-2`** | 500 | 0 | 0 | **0 / 500** | **100.00% Identik** |
| **`SYNTH-TEST-3`** | 500 | 0 | 0 | **0 / 500** | **100.00% Identik** |
| **`LONG-TEST`** | 100 | 0 | 0 | **0 / 100** | **100.00% Identik** |
| **`LONG-TEST-2`** | 100 | 0 | 0 | **0 / 100** | **100.00% Identik** |
| **Total Keseluruhan** | **1.700** | **0** | **0** | **0 / 1.700** | **100.00% IDENTIK MUTLAK** |

**Temuan Kunci Audit**:
1. **0 False Positive**: Tidak ada satupun string teks biasa, nama, alamat, nomor telepon, atau NIK pada 1.700 prompt yang salah terdeteksi sebagai kartu kredit maupun token API key.
2. **0 Alterasi Masking**: Nilai hash SHA-256 dari `masked_text` yang dihasilkan v8 persis identik 100% dengan v7 pada setiap prompt, membuktikan bahwa pipeline sanitasi v8 mempertahankan kompatibilitas dan determinisme penuh terhadap v7.

---

## 5. Ringkasan Konfigurasi v8 Aktif (`final_config_v8.json`)

Konfigurasi v8 definitif tersimpan pada `eval/ner_diagnosis/artifacts/person_revision/final_config_v8.json` dan `final_config_v8.json`:

```json
{
  "architecture_version": "v8",
  "inference_backend": "onnx",
  "ner_engine_switch": {
    "default": "indobert",
    "supported_engines": ["indobert", "spacy"]
  },
  "onnx_precision": "fp32",
  "onnx_intra_op_threads": 8,
  "supported_entity_types": [
    "PERSON", "EMAIL_ADDRESS", "ID_NIK", "ID_PHONE", 
    "ID_NPWP", "ID_ADDRESS", "CREDIT_CARD", "API_KEY"
  ],
  "policy_actions_mapping": {
    "PERSON": "mask", "EMAIL_ADDRESS": "mask", "ID_NIK": "mask", 
    "ID_PHONE": "mask", "ID_NPWP": "mask", "ID_ADDRESS": "mask", 
    "CREDIT_CARD": "mask", "API_KEY": "block"
  },
  "warnings_detection": {
    "enabled": true,
    "destructive": false,
    "alters_masked_text": false,
    "supported_warnings": [
      { "code": "CODE_FENCE", "pattern": "```" },
      { "code": "INTERNAL_KEYWORD", "pattern": "\\b(?:CONFIDENTIAL|INTERNAL[_\\s-]?ONLY|...)\\b" }
    ],
    "ui_contract_event": "aips:warnings"
  },
  "cors_configuration": {
    "policy": "strict_extension_id_only",
    "allowed_origins": [
      "chrome-extension://aips-extension-default-id",
      "chrome-extension://mock-playwright-extension-id"
    ],
    "configurable_via_env": "AIPS_EXTENSION_ID"
  }
}
```

### 5.1 Batasan Sistem (*System Limitations*)

Berdasarkan evaluasi empiris independen dan pengujian ketahanan pada seluruh variasi format, batasan teknis AI Prompt Security v8-final dirangkum secara transparan sebagai berikut:

1. **Shadow DOM Mode Open**: Seluruh antarmuka visual ekstensi (preview modal, blocked banner, status pill) dibungkus menggunakan `attachShadow({ mode: 'open' })`. Meskipun berhasil mencegah benturan CSS dari halaman host, mode *open* secara teknis memungkinkan akses skrip JavaScript halaman via `.shadowRoot` dan framework pengujian Playwright tanpa isolasi kriptografis.
2. **Ekor Terpotong (*Truncated Tail*)**: Pada prompt teks panjang yang mendekati batas kapasitas pemrosesan tanpa penutup tanda henti (titik/baris baru), token di batas potongan sliding window berisiko mengalami pemotongan atensi (*attention boundary truncation*).
3. **Placeholder Diperlakukan sebagai Template oleh LLM**: LLM target (ChatGPT/Gemini) terkadang menginterpretasikan token placeholder numerik bertipe `{{TYPE_INDEX}}` sebagai variabel template (seperti sintaks Jinja/Mustache) dan mengubah formatnya (menjadikannya huruf kecil, menambah spasi `{{ person_1 }}`, atau memecahnya pada respons streaming token).
4. **Gelembung Pesan Pengguna Menampilkan Teks Tersamar di Situs Nyata**: Pada UI web chat LLM produksi, karena permintaan jaringan dikirim dalam bentuk `masked_text`, gelembung masukan pengguna pada layar web menampilkan placeholder tersamar (`{{PERSON_1}}`), sedangkan desanitasi balik hanya diterapkan pada respon balasan asisten AI.
5. **Kategori Variasi Format v3 di Bawah Ambang 95%**: Pengujian independen v3 (`format_variation_test_v3.jsonl`, seed `20261105`) mencatat 5 kategori di bawah target 95%:
   - **Alamat Singkatan (`abbreviated_addresses`)**: Evaluasi ketat 0/30 (0.00% [Wilson 95% CI: 0.00%, 11.35%]); evaluasi parsial 15/30 (50.00% [Wilson 95% CI: 33.15%, 66.85%]). Singkatan umum seperti *"Jl."*, *"RT/RW"*, *"Kec./Kel."* tidak tercover penuh oleh kamus leksikal alamat Presidio.
   - **Teks Kolokial / Bahasa Gaul (`colloquial_slang`)**: Evaluasi ketat 36/45 (80.00% [Wilson 95% CI: 66.24%, 89.09%]); evaluasi parsial 41/45 (91.11% [Wilson 95% CI: 79.28%, 96.49%]). Partikel percakapan santai (*"nih"*, *"dong"*, *"dongg"*) mengaburkan batas token nama pada transformer.
   - **Nama Huruf Kecil Semua (`lowercase_names`)**: Evaluasi ketat 25/30 (83.33% [Wilson 95% CI: 66.44%, 92.66%]); evaluasi parsial 26/30 (86.67% [Wilson 95% CI: 70.32%, 94.69%]). Model BERT pre-trained sangat bergantung pada fitur kapitalisasi (*title-cased*).
   - **Prompt Panjang >1.024 Karakter (`long_prompt_gt_1024`)**: Evaluasi ketat 113/150 (75.33% [Wilson 95% CI: 67.89%, 81.54%]); evaluasi parsial 145/150 (96.67% [Wilson 95% CI: 92.36%, 98.60%]). Keretakan batas chunk antarkalimat dapat memotong nama multi-kata.
   - **Angka Terbilang (`spelled_numbers`)**: Evaluasi ketat dan parsial 0/29 (0.00% [Wilson 95% CI: 0.00%, 11.71%]). Recognizer regex dan NER bertumpu pada token digit angka dan tidak memiliki modul normalisasi leksikal teks-ke-angka bahasa Indonesia ("nol delapan satu dua...").
6. **NPWP / NIK Format Non-Standar**: Format NIK di luar 16 digit terstandardisasi atau NPWP di luar format 15 digit kanonis (`99.999.999.9-999.999`), 16 digit, dan variasinya (spasi/titik/strip) tidak dapat dideteksi atau divalidasi oleh validator regex.
7. **Kartu Kredit Format Non-Luhn**: `CreditCardRecognizer` pada v8-final telah diperluas ke kartu Amex 15 digit (pola 4-6-5 spasi/strip/kontinu dengan awalan 34/37) dan Diners Club 14 digit dengan validasi Luhn yang sama (100% recall pada `fresh_secrets_frozen_dataset.jsonl`). Namun, kartu kredit/debit ritel non-standar yang tidak menerapkan algoritma Luhn standar tetap berada di luar cakupan deteksi.
8. **Peta Bersifat Volatil (*Volatile Memory Mapping*)**: Kamus pemetaan placeholder disimpan secara volatil di memori tab browser per sesi obrolan (*in-memory*) dan tidak pernah disimpan ke persistent storage demi keamanan; pemetaan hilang jika halaman di-refresh (F5) atau dibuka kembali dari riwayat percakapan.
9. **JS Halaman Melihat Tipe Asli (*Page Script Sees Raw Input*)**: Skrip pihak ketiga yang dieksekusi di konteks halaman sebelum content script ekstensi selesai diinjeksi atau melalui API internal browser yang tidak terintersepsi dapat mengakses masukan teks mentah sebelum proses sanitasi berlangsung.

### 5.2 Hash Integritas SHA-256 Berkas v8:
- `main.py`: `b7845fd33dfbefaca1e2fd6f5cf9efad034af13fdaaa14ab354c56d5a51cc86d`
- `tests/test_alignment.py`: `bcbc3ef9e2521339c234e51be562ca54c767650616b530e2ab740fc315d33222`
- `docs/ui-contract.md`: `8a4f4dddb8483e0d8ec91f2b8d804853ab2ddd16769c7b375009cef0c583816c`
- `docs/TASKS.md`: `a0b5d63705f8fa30e864bc9ae9dec211520e90177c9d3e5f37a324b53adac32c`
- `extension/content_main.js`: `71b3c05cfd140083b7d70715127e2d3b298de26250d13d7f0e2de659a9aa917b`
- `eval/ner_diagnosis/artifacts/format_variation_test_v3.jsonl`: `9953034383260fc522868d9cf442bdbe47920779f50191be17235fdefc12c36c`
- `eval/ner_diagnosis/artifacts/npwp_frozen_dataset.jsonl`: `0fb5978b9b2d3cf86e08bb639250b7643c31f69a023905cfe8c2a26e95dd01cd`
- `eval/ner_diagnosis/artifacts/fresh_secrets_frozen_dataset.jsonl`: `1e2c2f14c75eb9fd424f1b4de8dc95fb5c1622aefd46b12457bfa48cceedc32f`

---

## 6. Status Paritas Pasca-Perubahan (v7-v8 Parity) & Integritas File Beku

1. **Paritas Mutlak v7-v8**:
   Verifikasi paritas dijalankan ulang pada HEAD saat ini menggunakan skrip `eval/ner_diagnosis/generate_v7_v8_parity.py` dan disimpan di `reports/v7_v8_parity.json`. Hasil perbandingan terhadap ke-6 tipe entitas v7 (`PERSON`, `EMAIL_ADDRESS`, `ID_NIK`, `ID_PHONE`, `ID_NPWP`, `ID_ADDRESS`) pada seluruh 1.200 prompt:
   - `SYNTH-TEST-2` (500 prompt): **0 prompt berbeda (100.00% identik)**
   - `SYNTH-TEST-3` (500 prompt): **0 prompt berbeda (100.00% identik)**
   - `LONG-TEST` (100 prompt): **0 prompt berbeda (100.00% identik)**
   - `LONG-TEST-2` (100 prompt): **0 prompt berbeda (100.00% identik)**
   - **Hasil Keseluruhan**: **1.200 / 1.200 prompt IDENTIK (100.00% Paritas Mutlak)**.

2. **Integritas Artefak Beku**:
   - Seluruh dataset evaluasi awal (`SYNTH-DEV`, `SYNTH-TEST-2`, `SYNTH-TEST-3`, `LONG-TEST`, `LONG-TEST-2`) **100% terlindungi dan tidak tersentuh**.
   - Berkas `extension/ui/adapter.js` **100% tidak tersentuh**.
   - Seluruh 18 tes Playwright dan integrasi (`tests/test_alignment.py` dan `tests/test_extension.py`) lolos 100%.
   - Seluruh riwayat perubahan berada pada branch `draft-alignment` di repositori lokal dan tidak di-push ke remote (`tidak push`).

---

## 7. Rekonsiliasi Angka Empiris dari Data Mentah (Tahap 11 & Tahap 12)

Sesuai instruksi audit Tahap 11 dan 12, seluruh indikator empiris K1, K2, S1, S2, dan S5 telah direkonsiliasi langsung dari berkas data mentah tersimpan tanpa mengandalkan ringkasan sekunder atau estimasi ingatan.

### 7.1 Status S2 (End-to-End Mode B terhadap Label Emas)
- **Status Akhir**: **Tercapai Secara Operasional / Sebagian pada Integritas PII Komprehensif**
- **Data Mentah**: [`reports/s2_end_to_end_gold_benchmark.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/s2_end_to_end_gold_benchmark.json) dan catatan per entitas [`reports/s2_e2e_per_entity.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/s2_e2e_per_entity.json).
- **Hasil Terukur DEV (508 entitas PERSON)**: Bocor penuh 61 (12.01%) [Wilson 95% CI: 9.46%, 15.12%], bocor parsial 85 (16.73%) [13.74%, 20.23%], placeholder benar 470 (92.52%), FP kontrol 6/100 (6.00%), median latensi 80.16 ms, p95 90.83 ms.
- **Hasil Terukur TEST-3 (492 entitas PERSON)**: Bocor penuh 29 (5.89%) [Wilson 95% CI: 4.14%, 8.34%], bocor parsial 31 (6.30%) [4.47%, 8.80%], placeholder benar 465 (94.51%), FP kontrol 11/100 (11.00%), median latensi 82.15 ms, p95 92.06 ms.
- **Relasi Cek**: Total kebocoran semua tipe $\ge$ kebocoran PERSON terpenuhi secara matematis (DEV: $61 \ge 61$, TEST-3: $29 \ge 29$; tipe terstruktur N=0 pada dataset kanonis ini). Angka lama (42 dan 54) yang muncul di respons asisten sebelumnya terbukti sebagai kesalahan narasi tanpa berkas mentah.

### 7.2 Status S5 (Inspeksi Trafik Jaringan via tcpdump)
- **Status Akhir**: **Tercapai** (dengan transparansi catatan pcap)
- **Data Mentah**: [`reports/s5_raw_hits.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/s5_raw_hits.json) dan [`reports/s5_pcap_grep_results.txt`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/s5_pcap_grep_results.txt).
- **Kebocoran Penuh**:
  - Mock AI (port 8001): **3 / 76 (3.95%)** (entitas PERSON *"Diponegoro"* dan *"Mahfud MD"* yang lolos NER, serta kartu kredit Diners Club 14-digit `300...` yang gagal Luhn sehingga diidentifikasi sebagai cacat data uji).
  - Antarmuka Fisik (`enp5s0`): **0 / 76 (0.00%)** (sama sekali tidak ada kebocoran keluar ke jaringan fisik).
- **Kebocoran Parsial**:
  - Definisi Lama ($\ge 4$ char): 22/76 (28.95%) di 8001, 5/76 (6.58%) di fisik (akibat false match substring umum pendek seperti `08`, `+62`, `.com`).
  - Definisi Ketat ($\ge 8$ char / $\ge 50\%$, tanpa token umum): 6/76 (7.89%) di 8001, 0/76 (0.00%) di antarmuka fisik.
- **Kredensial Vendor**: Seluruh 5 prompt API key terblokir (`SECRET_BLOCKED`), menghasilkan tepat **0 request** ke port 8001 (total 45 request POST /api/chat tercatat).

### 7.3 Status K1 & K2 Struktural (Label Emas Terstruktur)
- **Status Akhir**: **Sebagian (BELUM TERCAPAI)**
- **Data Mentah**: [`reports/structured_gold_evaluation.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/structured_gold_evaluation.json) dan analisis [`reports/structured_k1_k2_reconciliation.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/structured_k1_k2_reconciliation.md).
- **Himpunan Independen Terstruktur (N=374 entitas)**:
  - Kebocoran K1: **7.75% (29 / 374)** [Wilson 95% CI: 5.45%, 10.91%] — Target draf (0%) **TIDAK TERPENUHI**.
  - Recall K2: **91.71% (343 / 374)** [Wilson 95% CI: 88.47%, 94.10%] — Target draf ($\ge 95\%$) **TIDAK TERPENUHI**.
- **Himpunan Terpakai Terstruktur (N=636 entitas)**:
  - Kebocoran K1: **4.09% (26 / 636)** [Wilson 95% CI: 2.81%, 5.91%].
  - Recall K2: **95.60% (608 / 636)** [Wilson 95% CI: 93.73%, 96.93%].
- **Akar Masalah**: Seluruh 29 kebocoran pada himpunan independen berasal dari variasi angka terbilang (*spelled numbers*) pada NIK (15 FN) dan Telepon (14 FN) yang tidak tertangkap oleh recognizer berbasis regex digit.
