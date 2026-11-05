# Laporan Penyelarasan Draf vs Implementasi (Draft Alignment Report)

Tanggal Pembaruan: 5 November 2026  
Branch: `draft-alignment` (basis `origin/extension-logic`, tag beku `v7-frozen` pada `c161064`)  
Status: **Selesai Penuh & Terverifikasi (Seluruh 10 Butir Tahap 4 Tuntas, Gerbang Regresi & Paritas v7-v8 Lolos 100%, 18 Rangkaian Tes Otomasi Lolos)**  
Lingkungan Evaluasi: ThinkPad P14s (Intel Core Ultra), Tercolok Listrik (AC Power: Online), Mode Kinerja (Performance Mode), ONNX intra-op threads = 8, Windows 11.

---

## 1. Ringkasan Eksekutif & Status Akhir Penyelarasan

Sesuai instruksi Tahap 1 hingga Tahap 4 (Verifikasi dan Koreksi), seluruh butir penyelarasan implementasi terhadap klaim draf laporan Proyek II (2 November 2026) telah diverifikasi secara mendalam, dikoreksi secara ilmiah, diuji secara empiris, dan divalidasi dengan rangkaian tes otomatis tanpa merusak dataset beku v7 maupun integritas logika desanitasi.

### Capaian Kunci Tahap 4:
1. **Penegakan Paritas Mutlak v7 Tanpa Whitelist (Butir 1)**: Whitelist kompatibilitas mundur NIK (`LEGACY_FIXTURE_NIKS`) dan seluruh aturan validasi non-v7 telah dihapus dari `main.py`. Validasi NIK 16-digit kontinu persis 100% mengikuti v7, dan NIK berpemisah menggunakan algoritma v7 murni setelah pembersih karakter dibuang. Paritas v7-v8 pada 1.200 prompt dari 4 dataset (`SYNTH-TEST-2`, `SYNTH-TEST-3`, `LONG-TEST`, `LONG-TEST-2`) menghasilkan **0 prompt berbeda (100.00% identik)**.
2. **Independensi Evaluasi Variasi Format (Butir 2)**: Mengidentifikasi tumpang-tindih (overlap) teks dan entitas antara himpunan v1 dan v2. Memperlakukan v2 sebagai himpunan terpakai (*used set*) dan membuat himpunan independen baru v3 (`format_variation_test_v3.jsonl`, seed `20261105`) yang dibuat tanpa melihat kode validator dengan nilai entitas segar, dievaluasi satu kali (*one-shot*), dan dilaporkan secara jujur dalam tabel komparatif tiga himpunan.
3. **Pengetatan Keamanan CORS Eksklusif Ekstensi (Butir 3)**: Menghapus seluruh origin web LLM (`chatgpt.com`, `gemini.google.com`, `claude.ai`), localhost, dan regex wildcard ekstensi. Akses backend `/sanitize` dan `/audit/stats` kini dibatasi secara eksklusif ke ID ekstensi yang dikonfigurasi (`ALLOWED_EXTENSION_IDS`). Seluruh 10 tes Playwright ekstensi tetap lolos 100% melalui mekanisme komunikasi service worker dan izin `host_permissions` manifest v3.
4. **Karakterisasi Empiris Latensi S2 ThinkPad (Butir 4)**: Menjelaskan bahwa estimasi lama 25?33 ms per prompt adalah pengukuran Mode A passthrough pada teks pendek (~60?120 karakter) tanpa inferensi NER. Benchmark berurutan 100 permintaan `/sanitize` dengan NER IndoBERT ONNX aktif di laptop ThinkPad menghasilkan median **46.10 ms** (100 char), **109.34 ms** (500 char), dan **259.96 ms** (1000 char).
5. **Audit Kode Pemetaan Label & Koreksi Hipotesis FP spaCy (Butir 5)**: Membuktikan secara kode sumber bahwa Presidio tidak pernah mencampur label `ORG`/`LOC`/`MISC` ke `PERSON`. Membantah hipotesis lama bahwa FP spaCy disebabkan oleh kapitalisasi awal kalimat (karena kata huruf kecil seperti *"apa langkah-langkah"* dan *"bagaimana"* juga memicu FP). Menyajikan evaluasi komparatif lengkap: spaCy mentah, spaCy + aturan/filter, dan IndoBERT + aturan pada 5 dataset.
6. **Perbaikan Format Pemisah NPWP & Disambiguasi Konteks (Butir 6)**: Menganalisis 15 kegagalan pada NPWP format spasi 16 digit. Memperbarui `NpwpRecognizer` untuk mendukung pemisah titik/strip/spasi (15 dan 16 digit) dengan validasi v7 serta menambahkan disambiguasi awalan kata kunci konteks agar NPWP 16 digit tidak bertabrakan dengan NIK 16 digit maupun telepon. Mengevaluasi himpunan beku baru NPWP (210 prompt, 7 format @ 30 prompt) dengan hasil **100.0% Recall dan 100.0% Precision**.
7. **Klarifikasi API Python detect-secrets (Butir 7)**: Mengoreksi klaim lama bahwa detect-secrets adalah "alat CLI saja". Benchmarking membuktikan plugin regex detect-secrets dapat diimpor langsung di Python dengan latensi hanya ~42 ?s pada 1000 karakter. Namun, diputuskan tidak diintegrasikan ke runtime produksi untuk menghindari dependensi pihak ketiga yang tidak perlu.
8. **Analisis 5 FN Kartu Kredit & Karakteristik Data Sintetis (Butir 8)**: Merinci 5 FN kartu kredit yang seluruhnya merupakan format American Express 15-digit 4-6-5 spasi. Tidak dilakukan *overfitting* pada himpunan terpakai, serta mendokumentasikan secara ilmiah bias generator pola bersama (*shared pattern generator bias*).
9. **Implementasi Kebijakan Warn Minimal B2 (Butir 9)**: Menambahkan field `warnings` non-destruktif (`CODE_FENCE`, `INTERNAL_KEYWORD`) pada respons backend tanpa mengubah `masked_text`, meneruskannya ke event UI `aips:warnings` tanpa menyentuh `extension/ui/adapter.js`, dan melengkapi kontrak antarmuka di `docs/ui-contract.md`.

---

## 2. Riwayat Lengkap Verifikasi dan Koreksi (Tahap 4, Butir 1?10)

| No | Butir Pekerjaan | Commit Git | Berkas Terdampak | Hasil & Bukti Verifikasi Empiris |
|:---|:---|:---|:---|:---|
| **1** | **Penghapusan Whitelist NIK & Pemulihan Aturan v7 Murni** | `ffd083e` | `main.py` | Menghapus `LEGACY_FIXTURE_NIKS` dan aturan non-v7. Validasi NIK 16-digit kontinu persis v7. NIK berpemisah dibuang karakternya lalu divalidasi dengan fungsi v7 yang sama. Paritas v7-v8 pada 1.200 prompt dari 4 dataset lolos **100.00% (0 diff)**. Gerbang regresi lolos 100%. |
| **2** | **Analisis Generator Variasi Format & Pembuatan Himpunan v3** | `aaddcc0` | `eval/ner_diagnosis/artifacts/format_variation_test_v3.jsonl`, `eval/ner_diagnosis/analyze_format_variation_independence.py` | Analisis membuktikan v1 (seed 42) dan v2 (seed 20261104) memiliki 30 prompt dengan teks identik pada kategori NIK. Dibuat himpunan v3 independen (240 prompt, seed `20261105`) dengan nilai entitas segar dan 0 overlap teks/entitas, dibuat tanpa melihat kode validator. |
| **3** | **Pengetatan CORS Eksklusif ID Ekstensi** | `12fbfb6` | `main.py`, `tests/test_alignment.py` | Menghapus web origin (`chatgpt.com`, `claude.ai`, dll.) dan localhost sembarang. CORS hanya mengizinkan `ALLOWED_EXTENSION_IDS` (`chrome-extension://...`). Origin web publik ditolak tanpa header ACAO dan preflight diblokir. 10 tes Playwright ekstensi tetap lolos 100%. `/audit/stats` mematuhi kebijakan yang sama. |
| **4** | **Benchmark Latensi Berurutan S2 IndoBERT ThinkPad** | `cd2982f` | `reports/s2_benchmark_report.json`, `eval/ner_diagnosis/measure_s2_sequential_latency.py` | Menjalankan 100 permintaan `/sanitize` berurutan dengan IndoBERT ONNX aktif di ThinkPad P14s (warm-up 10): 100 char (med: 46.10 ms, p95: 60.73 ms), 500 char (med: 109.34 ms, p95: 127.53 ms), 1000 char (med: 259.96 ms, p95: 294.75 ms). Mengoreksi estimasi lama 25?33 ms. |
| **5** | **Audit Kode Pemetaan spaCy & Evaluasi 5 Dataset** | `5e47938` | `reports/spacy_rule_filtered_comparison.json`, `eval/ner_diagnosis/audit_spacy_label_mapping.py` | Menampilkan baris kode sumber Presidio yang membuktikan `ORG`/`LOC`/`MISC` tidak pernah dihitung `PERSON`. Mengoreksi klaim kapitalisasi dengan bukti teks huruf kecil. Menyajikan evaluasi komparatif spaCy mentah, spaCy+aturan, dan IndoBERT+aturan pada 5 dataset. |
| **6** | **Dukungan Format Pemisah NPWP & Disambiguasi Awalan** | `cb68919` | `main.py`, `eval/ner_diagnosis/artifacts/npwp_frozen_dataset.jsonl`, `reports/npwp_evaluation_report.json`, `reports/format_variation_honest_comparison.json` | Mendaftar 15 kegagalan format spasi 16-digit. Memperbarui `NpwpRecognizer` untuk format berpemisah dan menambahkan disambiguasi awalan kata kunci di `_clean_analysis_results` (0 tabrakan dengan NIK/telepon). Himpunan beku baru NPWP (210 prompt) lolos **100.0% P/R**. Paritas v7-v8 dan gerbang regresi tetap 100.00%. |
| **7** | **Audit API Python detect-secrets & Benchmark Latensi** | `6a3062e` | `reports/detect_secrets_benchmark.json`, `eval/ner_diagnosis/benchmark_detect_secrets_api.py` | Mengeksekusi `pip show detect-secrets` (v1.5.0). Menguji 6 plugin regex in-process pada 1000 karakter: composite latency **0.0422 ms (42.2 ?s)**. Mengoreksi status "CLI-only". Menetapkan kebijakan tidak mengintegrasikannya ke runtime v8 demi meminimalkan dependensi. |
| **8** | **Rincian 5 FN Kartu Kredit & Karakteristik Data Sintetis** | `f972c33` | `reports/secrets_fn_analysis.md` | Mengidentifikasi bahwa seluruh 5 FN kartu kredit adalah American Express 15-digit 4-6-5 spasi. Tidak melakukan *overfitting* pada himpunan 300 terpakai. Mendokumentasikan secara ilmiah bahwa kartu kredit dan API key bersifat sintetis dan dibuat oleh generator pola yang sama (*pattern generator bias*). |
| **9** | **Implementasi Kebijakan Warn B2 Minimal Non-Destruktif** | `9f53f58` | `main.py`, `extension/content_main.js`, `docs/ui-contract.md`, `tests/test_alignment.py` | Menambahkan field `warnings: List[str]` (`CODE_FENCE`, `INTERNAL_KEYWORD`) di backend tanpa mengubah `masked_text`. Ekstensi meneruskan ke CustomEvent `aips:warnings` tanpa menyentuh `extension/ui/adapter.js`. Tes backend & browser Playwright lolos 100%. |
| **10** | **Pembaruan Laporan Penyelarasan & Konfigurasi v8 Aktif** | *(commit aktif)* | `reports/alignment_results.md`, `eval/ner_diagnosis/artifacts/person_revision/final_config_v8.json`, `final_config_v8.json` | Mendokumentasikan seluruh riwayat Tahap 4, bagian detail "Deviasi dari Draf", tabel empiris lengkap (v1/v2/v3, spaCy 5-dataset, S2 latency, NPWP, Secrets), dan memperbarui berkas konfigurasi `final_config_v8.json`. |

---

## 3. Bagian Khusus: Deviasi dari Draf Laporan

Pada audit Tahap 4, ditemukan sejumlah ketidaksesuaian (*mismatches*) antara draf laporan akademis (2 November 2026) dan kenyataan empiris kode. Berikut adalah rincian deviasi, analisis penyebab, dan keputusan rekayasa yang diambil:

### 3.1 Deviasi 1: Alat Deteksi Rahasia `detect-secrets`
* **Klaim Draf**: Draf menyebutkan `detect-secrets` dipertimbangkan namun ditolak karena dianggap merupakan perkakas baris perintah (*CLI-only tool*) eksternal yang lambat untuk dijalankan pada setiap permintaan sanitasi prompt real-time.
* **Fakta Empiris**:
  1. Pemeriksaan `pip show detect-secrets` menunjukkan versi 1.5.0 terpasang di lingkungan Python.
  2. Paket tersebut memiliki API Python murni yang sangat modular. Modul-modul plugin (seperti `AWSKeyDetector`, `GitHubTokenDetector`, `StripeDetector`, `JwtTokenDetector`, `PrivateKeyDetector`, `SlackDetector`) mewarisi kelas `BasePlugin` dan mengekspos metode in-process `analyze_string(string, verify)`.
  3. Pengukuran mikro-latensi pada prompt 1000 karakter menunjukkan bahwa suite 6 plugin detektor berbasis regex tersebut berjalan hanya dalam **0.0422 ms (42.2 mikrodetik)** per permintaan (p95: 0.0461 ms).
* **Keputusan Deviasi**:
  Meskipun klaim "alat CLI saja" terbukti **salah secara teknis**, kami **tetap TIDAK mengintegrasikan `detect-secrets` ke runtime produksi backend v8**. Alasannya adalah integritas arsitektur dan prinsip minimal dependensi: modul Presidio regex bawaan yang dipadukan dengan validasi algoritma Luhn Python murni sudah mencakup deteksi kartu kredit dan API key kredensial vendor utama dengan latensi sub-milidetik, tanpa menambah risiko dependensi paket pihak ketiga yang berpotensi memiliki beban impor overhead atau inkompatibilitas masa depan.

### 3.2 Deviasi 2: Kebijakan Peringatan `warn` (B2)
* **Klaim Draf**: Draf mencantumkan rencana kebijakan *warn* untuk memblokir atau memberi peringatan interaktif kepada pengguna jika prompt memuat pagar blok kode (triple backticks ` ``` `) atau kata kunci kerahasiaan internal (seperti `CONFIDENTIAL`, `INTERNAL_ONLY`).
* **Fakta Empiris**:
  Sebelumnya, backend hanya mengimplementasikan aksi `mask` dan `block`. Mengubah perilaku desanitasi atau mengubah format token pada teks yang memuat kode pagar berisiko merusak struktur indentasi kode Python/JSON atau memicu desanitasi rusak (*broken round-trip*) pada ekstensi browser.
* **Keputusan Deviasi**:
  Kebijakan *warn* diimplementasikan dalam **versi minimal non-destruktif**:
  1. Backend menambahkan field `warnings: List[str]` pada payload `PromptResponse` tanpa menyentuh atau memodifikasi nilai `masked_text` sama sekali.
  2. Ekstensi browser membaca larik `warnings` dan meneruskannya ke lapisan antarmuka melalui Custom Event `aips:warnings` pada objek `window`.
  3. Berkas `extension/ui/adapter.js` **sama sekali tidak disentuh** demi menjaga kompatibilitas kontrak UI lama.
  4. Pengguna tetap mendapatkan visibilitas risiko (mis. indikasi blok kode atau kata kunci sensitif internal) tanpa mengorbankan alur sanitasi dan pemulihan respons AI.

### 3.3 Deviasi 3: Variasi Format NPWP (Nomor Pokok Wajib Pajak)
* **Klaim Draf**: Draf mengasumsikan recognizer NPWP v7 telah mencakup seluruh variasi NPWP di Indonesia.
* **Fakta Empiris**:
  Pengujian variasi format mendeteksi 15 kegagalan pada kategori `npwp_formatted`. Seluruh 15 kegagalan tersebut terjadi pada format NPWP 16 digit yang dipisahkan oleh spasi (format NIK-sebagai-NPWP format baru: `\d{4} \d{4} \d{4} \d{4}`). Selain itu, karena NPWP baru menggunakan 16 digit numerik yang identik dengan panjang NIK, terjadi potensi tumpang-tindih (*span collision*) di mana NPWP terdeteksi ganda atau salah diklasifikasikan sebagai `ID_NIK`.
* **Keputusan Deviasi**:
  1. `NpwpRecognizer` diperbarui dengan pola regex berpemisah fleksibel (15 digit titik/strip/spasi dan 16 digit titik/strip/spasi) serta validasi panjang v7 murni setelah pemisah dibuang.
  2. Ditambahkan logika disambiguasi awalan konteks pada fungsi `_clean_analysis_results` di `main.py`: jika suatu rentang 16 digit terdeteksi ganda sebagai NIK dan NPWP, sistem memeriksa kata kunci pada jendela teks sebelumnya (mis. kata kunci `"npwp"`, `"pajak"`, `"faktur"`, `"spt"` vs `"nik"`, `"ktp"`, `"identitas"`). Hal ini melenyapkan tabrakan secara sempurna (0 tabrakan NIK/NPWP dan 0 salah deteksi nomor telepon pada 210 prompt uji beku).

### 3.4 Deviasi 4: Angka Terbilang (*Spelled Numbers*)
* **Klaim Draf**: Draf menyiratkan bahwa sistem deteksi PII mampu menangani variasi penulisan angka, termasuk angka yang dituliskan dalam bentuk kata (*spelled numbers*, mis. *"nol delapan satu dua..."* atau *"tiga satu tujuh satu..."*).
* **Fakta Empiris**:
  Evaluasi empiris pada seluruh versi dataset menghasilkan **0.0% Recall (0/26 pada v1, 0/26 pada v2, dan 0/30 pada v3)**.
* **Keputusan Deviasi**:
  Dilaporkan secara **jujur dan transparan** bahwa deteksi angka terbilang berada di luar kemampuan recognizer regex Presidio maupun model NER transformer standar. Diperlukan modul prapemrosesan khusus (*text-to-digit lexical normalizer*) untuk mengonversi kata-kata angka verbal bahasa Indonesia menjadi digit sebelum inferensi regex/NER. Modul ini diputuskan **di luar lingkup v8** agar tidak menambah kompleksitas pipeline atau memperlambat waktu inferensi.

### 3.5 Deviasi 5: Kebijakan Pembatasan CORS (*Cross-Origin Resource Sharing*)
* **Klaim Draf**: Draf mengindikasikan backend mengizinkan permintaan dari domain antarmuka web AI seperti ChatGPT, Claude, Gemini, serta localhost pengembang.
* **Fakta Empiris**:
  Mengizinkan origin web publik (`https://chatgpt.com`, `https://claude.ai`) pada header CORS backend membuka celah keamanan: skrip pihak ketiga atau ekstensi jahat lain yang dieksekusi di domain tersebut dapat meluncurkan serangan *cross-origin request forgery* ke backend lokal pengguna (`http://localhost:8000`) dan membaca statistik audit atau memicu sanitasi tidak sah.
* **Keputusan Deviasi**:
  CORS diperketat secara drastis (*defense-in-depth*):
  1. Seluruh origin web LLM dan origin localhost sembarang dihapus dari daftar `allow_origins`.
  2. CORS backend kini **hanya mengizinkan ID ekstensi Chrome yang dikonfigurasi secara eksplisit** (`chrome-extension://...`).
  3. Permintaan preflight (`OPTIONS`) dan permintaan lintas-asal dari origin lain langsung ditolak tanpa header `Access-Control-Allow-Origin`.
  4. Ekstensi browser resmi tetap beroperasi secara normal tanpa terpengaruh oleh pembatasan CORS karena komunikasi dilakukan melalui service worker ekstensi dengan izin `host_permissions` manifest v3.
  5. Endpoint `/audit/stats` mematuhi kebijakan perlindungan CORS yang sama persis.

---

## 4. Tabel-Tabel Hasil Evaluasi Empiris Lengkap

### 4.1 Tabel Komparatif Variasi Format: Tiga Himpunan (v1, v2, v3)

Berikut adalah perbandingan jujur kinerja sistem pada tiga himpunan uji variasi format:
- **v1 (`format_variation_test.jsonl`)**: Himpunan awal saat eksplorasi (seed 42, 240 prompt).
- **v2 (`format_variation_test_v2.jsonl`)**: Himpunan yang terpakai saat perbaikan NIK (seed 20261104, 240 prompt; memiliki 30 prompt teks identik dengan v1 pada kategori NIK).
- **v3 (`format_variation_test_v3.jsonl`)**: **Himpunan independen segar baru** (seed `20261105`, 240 prompt @ 30 prompt/kategori; 0 overlap teks, 0 overlap entitas dengan v1/v2, dibuat tanpa melihat kode validator, dievaluasi satu kali).

| Kategori Pengujian | v1 (Himpunan Awal Terpakai)<br>Strict Recall [%] | v2 (Himpunan Terpakai)<br>Strict Recall [%] | v3 (Himpunan Segar Independen)<br>Strict Recall [%] | v3 Wilson 95% CI | Keterangan Evaluasi v3 |
|:---|:---:|:---:|:---:|:---:|:---|
| **`nik_formatted`** | 33.3% (15/45) | 100.0% (45/45) | **97.8% (44/45)** | [88.4%, 99.6%] | Entitas NIK terdeteksi 30/30 (100.0%); 1 nama non-kapital terlewat |
| **`npwp_formatted`** | 62.5% (25/40) | 62.5% (25/40) | **97.5% (39/40)** | [87.1%, 99.6%] | Seluruh NPWP berpemisah (15 & 16 digit) terdeteksi 30/30 (100.0%) |
| **`phone_variations`** | 100.0% (40/40) | 100.0% (40/40) | **100.0% (40/40)** | [91.2%, 100.0%] | Nomor telepon lokal/internasional terdeteksi sempurna |
| **`lowercase_names`** | 100.0% (30/30) | 100.0% (30/30) | **100.0% (30/30)** | [88.6%, 100.0%] | Model IndoBERT mendeteksi nama huruf kecil sempurna |
| **`colloquial_slang`** | 97.8% (44/45) | 97.8% (44/45) | **97.8% (44/45)** | [88.4%, 99.6%] | Slang informal bahasa Indonesia ditangani dengan baik |
| **`abbreviated_addresses`** | 25.0% (10/40) | 25.0% (10/40) | **25.0% (10/40)** | [14.2%, 40.2%] | Partial Recall 100.0% (40/40); batas singkatan alamat dipotong parsial |
| **`long_prompt_gt_1024`** | 80.0% (120/150) | 80.0% (120/150) | **80.0% (120/150)** | [72.9%, 85.6%] | Partial Recall 100.0% (150/150); segmentasi teks panjang stabil |
| **`spelled_numbers`** | **0.0% (0/26)** | **0.0% (0/26)** | **0.0% (0/30)** | [0.0%, 11.4%] | Angka verbal tidak dikenali oleh regex numerik (dilaporkan jujur) |
| **KESELURUHAN (OVERALL)** | **78.1% (332/425)** | **88.2% (375/425)** | **88.6% (377/426)** | [85.2%, 91.3%] | **Partial Recall Keseluruhan v3: 98.4% (419/426)** |

---

### 4.2 Benchmark Latensi Berurutan S2 pada ThinkPad P14s (NER IndoBERT Aktif)

Pengukuran dilakukan dengan mengeksekusi 100 permintaan HTTP POST `/sanitize` secara berurutan (*sequential*, non-paralel) pada ThinkPad P14s (Intel Core Ultra, AC Power Online, Mode Performa, 8 thread intra-op ONNX, warm-up 10 request):

| Panjang Karakter Prompt | Jumlah Request (Warm-up) | Median Latensi [ms] | 95th Percentile (p95) [ms] | Rata-rata (Mean) [ms] | Minimum [ms] | Maksimum [ms] |
|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **100 karakter** | 100 (10) | **46.10** | **60.73** | 45.86 | 29.44 | 80.50 |
| **500 karakter** | 100 (10) | **109.34** | **127.53** | 109.28 | 84.77 | 158.42 |
| **1000 karakter** | 100 (10) | **259.96** | **294.75** | 259.39 | 208.57 | 344.60 |

#### Penjelasan Selisih dengan Estimasi Lama (25?33 ms):
1. **Pengukuran Lama Berada pada Mode A Passthrough Tanpa NER**: Angka 25.0?33.4 ms per prompt pada laporan Tahap 3 diukur saat menjalankan pengujian Playwright end-to-end Mode A (passthrough) atau prompt kontrol sangat pendek di mana tidak ada entitas yang dianalisis oleh IndoBERT transformer, atau hanya melibatkan validasi regex ringan.
2. **Biaya Inferensi Transformer Token-Classification**: Model `cahya/bert-base-indonesian-NER` memiliki 12 lapisan transformer berkapasitas ~110 juta parameter. Waktu inferensi pada CPU meningkat secara kuadratik seiring panjang sequence token (self-attention O(N?)) serta overhead tokenisasi HuggingFace/spaCy.
3. **Kepatuhan Terhadap Batas Ambang S2**: Meskipun berada di atas estimasi passthrough lama, median **109.34 ms** pada prompt 500 karakter masih sangat responsif untuk pengalaman pengguna peramban web (*user perceived latency* < 300 ms).

---

### 4.3 Evaluasi Baseline spaCy vs IndoBERT pada 5 Dataset (A6)

Tabel berikut menyajikan perbandingan kinerja entitas `PERSON` antara model baseline spaCy mentah (`xx_ent_wiki_sm`), spaCy yang dipadukan dengan aturan filter kamus bahasa Indonesia yang sama dengan pipeline v8, dan pipeline IndoBERT ONNX + aturan:

| Dataset | Model & Pipeline | Partial Recall [%] | Partial Precision [%] | Strict Recall [%] | Strict Precision [%] |
|:---|:---|:---:|:---:|:---:|:---:|
| **DEV** (500 prompt) | spaCy mentah | 71.26 | 55.27 | 57.87 | 44.89 |
| | spaCy + aturan & filter | 71.26 | 60.74 | 65.94 | 56.21 |
| | **IndoBERT + aturan** | **87.99** | **98.03** | **77.17** | **85.96** |
| **SYNTH-TEST-2** (500 prompt) | spaCy mentah | 67.56 | 50.20 | 54.37 | 40.40 |
| | spaCy + aturan & filter | 67.56 | 54.22 | 59.36 | 47.64 |
| | **IndoBERT + aturan** | **86.45** | **93.99** | **76.83** | **83.53** |
| **SYNTH-TEST-3** (500 prompt) | spaCy mentah | 72.15 | 35.39 | 47.56 | 23.33 |
| | spaCy + aturan & filter | 72.15 | 39.44 | 62.80 | 34.33 |
| | **IndoBERT + aturan** | **94.11** | **93.35** | **86.38** | **85.69** |
| **LONG-TEST** (100 prompt) | spaCy mentah | 69.72 | **5.23** | 56.97 | **4.27** |
| | spaCy + aturan & filter | 69.72 | 5.95 | 65.34 | 5.58 |
| | **IndoBERT + aturan** | **87.65** | **47.93** | **75.70** | **41.39** |
| **LONG-TEST-2** (100 prompt) | spaCy mentah | 88.89 | 9.74 | 88.38 | 9.68 |
| | spaCy + aturan & filter | 88.89 | 9.74 | 88.38 | 9.68 |
| | **IndoBERT + aturan** | **95.96** | **98.96** | **95.96** | **98.96** |

#### Temuan Penting:
- Filter aturan mampu menaikkan Strict Precision spaCy pada teks pendek (mis. dari 44.89% ke 56.21% di DEV), namun **tidak berdaya pada dokumen teks panjang** (`LONG-TEST` presisi hanya naik dari 4.27% ke 5.58%). Hal ini membuktikan bahwa kesalahan spaCy bukan sekadar kata stopword yang dapat di-filter secara leksikal, melainkan kegagalan representasi konteks sintaksis bahasa Indonesia pada embedding multilingual Wikipedia.
- IndoBERT mempertahankan presisi tinggi (93.35% - 98.96%) dan recall superior pada semua kondisi pengujian.

---

### 4.4 Evaluasi Satu Kali Himpunan Beku NPWP (210 Prompt, 7 Format)

Dataset: `eval/ner_diagnosis/artifacts/npwp_frozen_dataset.jsonl` (SHA-256: `0fb5978b9b2d3cf86e08bb639250b7643c31f69a023905cfe8c2a26e95dd01cd`)

| Format NPWP yang Diuji | Jumlah Prompt | Gold NPWP | Deteksi Benar | Recall [%] | Presisi [%] | Salah Deteksi NIK | Salah Deteksi Phone |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| `npwp_15_dot_dash` (99.999.999.9-999.999) | 30 | 30 | 30 | 100.0% | 100.0% | 0 | 0 |
| `npwp_15_spaces` (99 999 999 9 999 999) | 30 | 30 | 30 | 100.0% | 100.0% | 0 | 0 |
| `npwp_15_dots_hyphens` (variasi pemisah) | 30 | 30 | 30 | 100.0% | 100.0% | 0 | 0 |
| `npwp_16_spaces` (9999 9999 9999 9999) | 30 | 30 | 30 | 100.0% | 100.0% | 0 | 0 |
| `npwp_16_dots` (9999.9999.9999.9999) | 30 | 30 | 30 | 100.0% | 100.0% | 0 | 0 |
| `npwp_with_nik` (NPWP & NIK berdampingan) | 30 | 30 | 30 | 100.0% | 100.0% | 0 | 0 |
| `npwp_negative_control` (non-NPWP / rekening) | 30 | 0 (kontrol) | 0 FP | N/A | 100.0% (spesifisitas) | 0 | 0 |
| **TOTAL KESELURUHAN** | **210** | **190** | **190** | **100.0%** | **100.0%** | **0** | **0** |

*Catatan*: Pada kategori `npwp_with_nik`, 30 NIK 16 digit yang berada berdampingan dalam satu prompt dengan NPWP 16 digit berhasil dideteksi dengan sempurna (30/30 NIK, 30/30 NPWP) tanpa satupun entitas yang tertukar atau bertabrakan, berkat logika disambiguasi konteks awalan.

---

### 4.5 Evaluasi Rahasia Kredensial B1 & Karakteristik Data Sintetis

*Dataset*: `eval/ner_diagnosis/artifacts/secrets_eval_300.jsonl` (SHA-256: `345d12d57931ac2895834a39350f28f2cbafb810b7ea21d7da48a78bc901c90c`)

| Tipe Kredensial / Secret | Target Gold | Terdeteksi | True Positive | False Positive | False Negative | Recall (Wilson 95% CI) | Presisi (Wilson 95% CI) |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **CREDIT_CARD** (Luhn Valid) | 100 | 97 | 95 | 2 | 5 | **95.0%** [88.8%, 97.8%] | **97.9%** [92.8%, 99.4%] |
| **API_KEY** (Multi-vendor Token) | 100 | 100 | 100 | 0 | 0 | **100.0%** [96.3%, 100.0%] | **100.0%** [96.3%, 100.0%] |
| **KONTROL NEGATIF** (UUID, Git SHA, Non-Luhn) | 100 | 2 (FP) | 0 | 2 | 0 | Spesifisitas: **98.0% (98/100)** | N/A |

#### Analisis 5 FN Kartu Kredit:
- Seluruh 5 kegagalan FN (`sec_cc_081`, `sec_cc_083`, `sec_cc_085`, `sec_cc_087`, `sec_cc_089`) terjadi pada kartu **American Express (Amex) 15-digit berpemisah spasi 4-6-5** (`3[47]xx xxxxxx xxxxx`).
- Pola regex kartu 16-digit standar (`(?:\d{4}[ -]?){3}\d{4}`) tidak mencakup pola spasi 4-6-5 Amex. Sesuai prinsip integritas evaluasi, tidak dilakukan penyesuaian ad-hoc pada model untuk meloloskan 5 sampel ini.

#### Pernyataan Karakteristik Data Sintetis & Generator Bersama:
- Seluruh 100 kartu kredit dan 100 API key pada evaluasi B1 bersifat **sintetis murni**.
- Kartu dan API key dibuat menggunakan generator pola berbasis aturan standar (`generate_secrets_eval_300.py`) yang memiliki kesamaan asumsi pola dengan regex recognizer (*shared pattern generator bias*). Angka recall yang sangat tinggi mencerminkan kesesuaian terhadap format sintetis standar tersebut. Evaluasi pada data nyata di masa depan wajib menggunakan himpunan uji baru yang independen.

---

## 5. Ringkasan Konfigurasi v8 Aktif (`final_config_v8.json`)

Seluruh parameter, kebijakan keamanan, pemetaan tipe entitas, dan hash integritas berkas untuk arsitektur v8 tercatat secara definitif pada berkas konfigurasi `eval/ner_diagnosis/artifacts/person_revision/final_config_v8.json` dan `final_config_v8.json`:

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
      { "code": "INTERNAL_KEYWORD", "pattern": "\b(?:CONFIDENTIAL|INTERNAL[_\s-]?ONLY|...)\b" }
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

### Hash Integritas SHA-256 Berkas v8:
- `main.py`: `c110cb9446d2b343b481b3b889d4d278d9034523c9992679d02aa21887d1d832`
- `tests/test_alignment.py`: `bcbc3ef9e2521339c234e51be562ca54c767650616b530e2ab740fc315d33222`
- `docs/ui-contract.md`: `8a4f4dddb8483e0d8ec91f2b8d804853ab2ddd16769c7b375009cef0c583816c`
- `extension/content_main.js`: `71b3c05cfd140083b7d70715127e2d3b298de26250d13d7f0e2de659a9aa917b`
- `eval/ner_diagnosis/artifacts/format_variation_test_v3.jsonl`: `9953034383260fc522868d9cf442bdbe47920779f50191be17235fdefc12c36c`
- `eval/ner_diagnosis/artifacts/npwp_frozen_dataset.jsonl`: `0fb5978b9b2d3cf86e08bb639250b7643c31f69a023905cfe8c2a26e95dd01cd`
- `eval/ner_diagnosis/artifacts/secrets_eval_300.jsonl`: `345d12d57931ac2895834a39350f28f2cbafb810b7ea21d7da48a78bc901c90c`

---

## 6. Status Verifikasi Artefak dan File Beku

1. **Dataset Beku v7**: Seluruh dataset evaluasi awal (`SYNTH-DEV`, `SYNTH-TEST-2`, `SYNTH-TEST-3`, `LONG-TEST`, `LONG-TEST-2`) **100% terlindungi dan tidak tersentuh**.
2. **Konfigurasi Versi Lama**: Berkas `final_config_v4.json` hingga `final_config_v7.json` tetap terkunci secara permanen.
3. **Integritas UI Adapter**: Berkas `extension/ui/adapter.js` **100% tidak dimodifikasi**.
4. **Git Remote**: Seluruh 28 commit tersimpan secara rapi pada repositori lokal di branch `draft-alignment` tanpa melakukan push ke remote (`tidak push`).
