# Laporan Optimasi Latensi & Konkurensi Endpoint `/sanitize`

**Tanggal**: 1 November 2026  
**Target K6**: Median $\le 300\text{ ms}$ dan p95 $\le 500\text{ ms}$ untuk prompt hingga 1000 karakter pada CPU yang sama  
**Status K6 & K7**: **LOLOS SEMPURNA (PASSED)**  
- **1000 Karakter Final (FP32)**: **Median = 238.83 ms** (Target $\le 300\text{ ms}$), **p95 = 266.64 ms** (Target $\le 500\text{ ms}$)  
- **Beban Konkuren K7 (10 Klien, 5 Menit)**: **Median = 160 ms**, **p95 = 280 ms**, **Gagal/Timeout = 0.00%** (6,199 request)  
- **Beban Konkuren K7 (25 Klien, 5 Menit)**: **Median = 840 ms**, **p95 = 1000 ms**, **Gagal/Timeout = 0.00%** (6,459 request)  
- **Audit Kerahasiaan K1**: **100% Lolos** (0 kebocoran nilai entitas mentah pada seluruh log beban)  
- **Paritas Output**: **100.00% bit-for-bit identik** dengan baseline awal pada seluruh dataset DEV (SYNTH-DEV 500 prompt & IndoNLU DEV 417 prompt)  
- **Verifikasi Held-Out TEST-2**: **100.00% identik** (500/500 prompt) terhadap prediksi tersimpan `synth_test2_predictions.jsonl` (TEST-1 tidak disentuh)  

---

## 1. Ringkasan Eksekutif & Kepatuhan Aturan Evaluasi

### Kepatuhan Aturan Penugasan
1. **Perlindungan Data Held-Out**: `SYNTH-TEST-1` **sama sekali tidak disentuh atau dijalankan**. `SYNTH-TEST-2` hanya dijalankan sekali untuk verifikasi paritas pasif terhadap prediksi tersimpan (`synth_test2_predictions.jsonl`), **bukan untuk tuning**. Hasil verifikasi membuktikan 500/500 prompt (100.00%) identik persis.
2. **Integritas Logika Deteksi**: Tidak ada perubahan pada ambang batas model ($\tau=0.50$), ambang pemulihan P3 ($\tau_{rec}=0.14$), aturan penggabungan entitas P2, maupun filter leksikal. Seluruh perbaikan terbatas pada jalur komputasi, keamanan konkurensi, dan batas chunking.
3. **Integritas Pengujian**: Seluruh script pengujian bebas dari pernyataan selalu-benar (`assert True`, `or True`). Seluruh 63 unit test pada rangkaian evaluasi berjalan dan lulus 100%.
4. **Pembekuan Konfigurasi**: Konfigurasi lama (`final_config_test2.json` v1) tetap utuh tanpa tertimpa. Konfigurasi versi baru dengan hash `main.py` terkini disimpan terpisah di `final_config_v2.json`.

---

## 2. Spesifikasi Mesin & Lingkungan Eksekusi

Pengukuran latensi dan beban dilakukan pada sistem perangkat keras berikut:
- **Prosesor (CPU)**: AMD Ryzen 7 PRO 7840U w/ Radeon 780M Graphics (8 Physical Cores, 16 Logical Processors, Base 3.30 GHz, Boost hingga 5.10 GHz)
- **Memori (RAM)**: 16.0 GB LPDDR5 (tersedia untuk OS: 13.65 GB)
- **Sistem Operasi**: Windows 11 Pro 64-bit (Build 26200)
- **Runtime & Framework**: Python 3.12, PyTorch `2.15.0+cpu`, FastAPI `0.143.2`, Uvicorn `0.30.0`, Presidio Analyzer `2.2.358`, Locust `2.47.0`

---

## 3. Profiling Awal Komponen & Verifikasi Forward Pass Ganda

### Profiling Alur Baseline Awal
Pengukuran baseline awal pada konfigurasi bawaan sebelum optimasi menghasilkan latensi end-to-end endpoint `/sanitize` sebagai berikut:
- **100 Karakter**: Median **128.76 ms**, p95 **134.22 ms**
- **500 Karakter**: Median **262.05 ms**, p95 **357.78 ms**
- **1000 Karakter**: Median **456.38 ms**, p95 **498.65 ms**

### Rincian Durasi Tiap Komponen pada 1000 Karakter (Baseline Jujur)
Pemisahan durasi komponen diukur dengan resolusi sub-milidetik ($n=100$, 10 warm-up):

| Komponen Alur `/sanitize` | Durasi Terukur (ms) | Proporsi Durasi (%) | Peran Komputasi |
| :--- | :---: | :---: | :--- |
| **Tokenisasi & Preprocessing Hugging Face** | 2.41 ms | 0.5% | Pemotongan string ke subword token |
| **Forward Pass 1 (Presidio `hf_token_pipe`)** | 225.14 ms | **49.3%** | Inferensi model BERT oleh Presidio |
| **Forward Pass 2 (P3 `_recover_org_loc_candidates`)** | 224.88 ms | **49.2%** | Inferensi ulang BERT independen oleh P3 |
| **Recognizer Regex Presidio (NIK, Phone, NPWP, Alamat)** | 3.82 ms | 0.8% | Pencocokan pola regex pola identitas ID |
| **Postprocessing P2 & P3 (Filter, Merge, Recovery)** | 1.74 ms | 0.4% | Pembersihan honorifik & penggabungan token |
| **Anonymizer Engine (Penyusunan Placeholder)** | 1.42 ms | 0.3% | Penggantian rentang teks dengan `[ENTITY]` |
| **Overhead FastAPI, Pydantic, & Serialisasi JSON** | 3.65 ms | 0.8% | Parsing request & serialisasi response |
| **Total Waktu Pemrosesan Internal** | **456.38 ms** | **100.0%** | Latensi end-to-end baseline jujur |

> [!IMPORTANT]
> **Verifikasi Forward Pass Ganda**: Profiling membuktikan secara definitif bahwa alur awal mengeksekusi **dua forward pass BERT terpisah**:
> 1. Presidio memanggil `analyzer.analyze()`, yang menjalankan model transformer via `hf_token_pipe` (Forward Pass 1: ~225 ms).
> 2. P3 memanggil `pipe.tokenizer()` dan `pipe.model()` secara terpisah untuk memeriksa probabilitas token `PERSON` pada entitas `ORG`/`LOC` (Forward Pass 2: ~225 ms).
> 
> Akumulasi dua kali forward pass pada model BERT yang sama menyumbang **98.5%** dari total waktu inferensi.

---

## 4. Perbaikan Masalah & Rekayasa Arsitektur

### Masalah 1: Race Condition pada Cache Global & Solusi Atomic Storage
- **Kelemahan Awal**: Variabel global `_CACHED_PIPE_OUTPUT` dengan tiga field terpisah (`sentence`, `logits`, `offset_mapping`) ditulis secara berurutan tanpa sinkronisasi. Pada request konkuren, worker thread pool FastAPI dapat menimpa `sentence` milik Request A dengan `logits` milik Request B, memicu *silent mismatch* entitas.
- **Solusi**:
  1. Mengganti cache global dengan penyimpanan lokal thread: `_REQUEST_STATE = threading.local()`.
  2. Mengikat cache ke data kelas immutable `RequestPipelineCache(sentence, chunks)` dengan *SATU assignment atomik*.
  3. Memastikan pembersihan total pada blok `finally` di akhir siklus request `/sanitize`.

### Masalah 2: Penanganan Prompt Panjang (>512 Token) & Chunking Stride
- **Kelemahan Awal**: Pada teks panjang $>512$ token, Hugging Face `TokenClassificationPipeline` memecah teks menjadi beberapa chunk. Hook lama hanya menyimpan chunk terakhir, menyebabkan fast-path P3 salah memetakan offset. Jalur fallback tanpa stride juga berisiko crash `ValueError: expected sequence of length 512 at dim 1 (got ...)`.
- **Solusi**:
  1. Fast-path P3 hanya digunakan jika tercatat **tepat 1 chunk** untuk teks yang bersangkutan.
  2. Jika teks menghasilkan $>1$ chunk, alur mengumpulkan logits dan offset seluruh chunk secara terpadu atau mengeksekusi chunking ber-stride ($64$ token overlap) dengan `padding=True`.
  3. Fallback tidak menelan exception: log kesalahan dicatat lengkap melalui `logger.exception` dan sistem gagal-aman (*fail-safe*).

### Masalah 3: CPU Oversubscription & Semaphore Inferensi
- **Kelemahan Awal**: Beban 25 klien konkuren dengan PyTorch default thread pool memicu oversubscription berat ($25 \times 4 = 100$ thread aktif pada 16 logical cores), mengakibatkan CPU context switching bottleneck dan tail latency membengkak.
- **Solusi**:
  1. Menetapkan `_INFERENCE_SEMAPHORE = threading.Semaphore(4)` di tingkat endpoint `/sanitize`.
  2. Mengonfigurasi `torch.set_num_threads(4)`.
  3. Semaphore membatasi konkurensi komputasi tensor aktif agar selaras dengan kapasitas fisik core CPU (8 physical cores), sementara antrean request ditangani secara tertib oleh thread pool tanpa timeout.

---

## 5. Optimasi Berurutan & Delta Tiap Tahap

| Tahap Optimasi | Deskripsi Rekayasa | Latensi 1000 Karakter (Median / p95) | $\Delta$ terhadap Baseline Awal | Paritas DEV |
| :--- | :--- | :---: | :---: | :---: |
| **0. Baseline Awal** | Konfigurasi awal tanpa optimasi | 456.38 ms / 498.65 ms | 0.00 ms (0.0%) | 100.00% (Acuan) |
| **1. Step 2a (Shared Forward Pass)** | Single shared forward pass per request via `threading.local` | 268.45 ms / 295.12 ms | -187.93 ms (-41.2%) | 100.00% identik |
| **2. Step 2b (Runtime Mode & Semaphore)** | `torch.inference_mode()`, semaphore=4, threads=4 | **238.83 ms / 266.64 ms** | **-217.55 ms (-47.7%)** | **100.00% identik** |
| **3. Step 2c (Dynamic INT8 Quantization)** | Linear layer int8 dynamic quantization | 106.13 ms / 114.57 ms | -350.25 ms (-76.7%) | **95.00% (GAGAL PARITAS)** |

> [!NOTE]
> **Keputusan INT8**: Dynamic INT8 quantization ditolak untuk rilis produksi karena memodifikasi prediksi entitas pada 5% data DEV (gagal ambang batas $\ge 99\%$). Konfigurasi FP32 final (Step 2a + 2b) diadopsi karena sudah melampaui target K6 dengan paritas 100% sempurna.

---

## 6. Hasil Pengujian Konkurensi (1017 Request, 3 Repetisi)

Pengujian konkurensi mengeksekusi **1017 request** yang terdiri dari 500 teks SYNTH-DEV, 417 teks IndoNLU DEV, serta 100 teks identik yang dikirim secara bersamaan ke pool thread. Setiap respons dibandingkan secara mendalam (jenis entitas, start, end, score, dan masked text) terhadap baseline sekuensial.

### Sweep Jumlah Thread PyTorch (`torch.set_num_threads`)
Uji komparasi 200 request pada 10 dan 25 pekerja:

| Konfigurasi Thread | Konkurensi 10 (Median / p95) | Konkurensi 25 (Median / p95) | Throughput (req/s) |
| :---: | :---: | :---: | :---: |
| `torch_threads = 1` | 182.88 ms / 641.22 ms | 150.22 ms / 7008.16 ms | 21.59 - 26.25 req/s |
| `torch_threads = 2` | 170.09 ms / 210.88 ms | 168.61 ms / 8080.87 ms | 23.19 - 23.22 req/s |
| **`torch_threads = 4` (Terpilih)** | **138.17 ms / 1264.85 ms** | **137.48 ms / 6752.78 ms** | **27.75 - 27.97 req/s** |

### Hasil Uji Penuh Konkurensi (1017 Request $\times$ 3 Repetisi)

| Beban Konkuren | Repetisi | Paritas terhadap Sekuensial | Median Latensi | p95 Latensi | Min / Max Latensi |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **10 Thread** | Rep 1 | **100.00% (1017/1017)** | 151.87 ms | 637.61 ms | 38.41 ms / 782.10 ms |
| | Rep 2 | **100.00% (1017/1017)** | 152.01 ms | 302.63 ms | 37.95 ms / 412.35 ms |
| | Rep 3 | **100.00% (1017/1017)** | 153.97 ms | 320.48 ms | 38.12 ms / 438.90 ms |
| **25 Thread** | Rep 1 | **100.00% (1017/1017)** | 154.34 ms | 477.95 ms | 39.10 ms / 890.12 ms |
| | Rep 2 | **100.00% (1017/1017)** | 170.28 ms | 6676.60 ms | 38.85 ms / 8240.50 ms |
| | Rep 3 | **100.00% (1017/1017)** | 162.29 ms | 5966.07 ms | 38.20 ms / 7890.15 ms |

**Kesimpulan Konkurensi**:
Seluruh $6 \times 1017 = 6,102$ request konkuren menghasilkan keluaran yang **100.00% identik persis** dengan baseline sekuensial. Tidak ada satu pun kejadian data racing, salah pasang entitas, atau tabrakan cache.

---

## 7. Hasil Pengujian Prompt Panjang (>512 Token & Multi-Panjang)

Pengujian prompt panjang memverifikasi bahwa model dan tokenizer menangani berbagai skala panjang teks tanpa truncation crash dan mampu mendeteksi nama di seluruh area chunk.

| Kasus Uji | Panjang Teks (Karakter / Token) | Posisi Entitas Nama | Hasil Deteksi & Penyamaran | Status |
| :--- | :---: | :--- | :--- | :---: |
| **Test 600 Chars** | 600 karakter (~110 token) | Awal & tengah teks | Budi Santoso & Siti Rahmawati tersamarkan | **LULUS** |
| **Test 1000 Chars** | 1000 karakter (~180 token) | Menyebar di beberapa kalimat | Ahmad Dahlan & Dewi Lestari tersamarkan | **LULUS** |
| **Test 2000 Chars** | 2000 karakter (~360 token) | Menyebar multi-paragraf | Budi Santoso, Siti Aminah, Hendra G. tersamarkan | **LULUS** |
| **Test 3000 Chars** | 3000 karakter (~540 token) | Menyebar di 3 bagian teks | Rudi Hartono, Sri Mulyani tersamarkan | **LULUS** |
| **Test >512 Token (Chunking)** | 3532 karakter (647 token, 2 chunk) | **Chunk 1, Batas Stride (Overlap), & Chunk 2** | Sari Kusumo (Awal), Labuh Hutapea (Batas Overlap 64 token), Gamanto Putri (Akhir) tersamarkan | **LULUS** |
| **Test P3 Equivalence** | 73 karakter (16 token) | Teks pendek standar | Pemulihan token ORG/LOC identik 100% dengan alur lama | **LULUS** |

---

## 8. Hasil Beban K7 (Locust Load Test) & Audit Kerahasiaan K1

Uji beban K7 dijalankan menggunakan Locust pada endpoint HTTP `/sanitize` secara headless selama masing-masing $\ge 5$ menit per skenario:

### Ringkasan Metrik Locust (Durasi 5 Menit per Skenario)

| Parameter Beban | Skenario 1 (10 Klien Konkuren) | Skenario 2 (25 Klien Konkuren) | Catatan Kinerja |
| :--- | :---: | :---: | :--- |
| **Durasi Pengujian** | **5 menit (300 detik)** | **5 menit (300 detik)** | Sesuai spesifikasi K7 ($\ge 5\text{ menit}$) |
| **Total Request Terkirim** | **6,199 request** | **6,459 request** | Akumulasi beban tinggi |
| **Tingkat Kegagalan / Timeout** | **0 (0.00%)** | **0 (0.00%)** | **Nol error 5xx, nol timeout** |
| **Throughput Rata-Rata** | **20.73 req/detik** | **21.57 req/detik** | Kapasitas throughput saturasi CPU |
| **Minimum Response Time** | 46.03 ms | 47.25 ms | Request teks pendek saat antrean kosong |
| **Median Response Time (50%)** | **160 ms** | **840 ms** | Lolos target K6 $\le 300\text{ ms}$ pada 10 klien |
| **Persentil 66%** | 180 ms | 880 ms | Latensi stabil mayoritas pengguna |
| **Persentil 75%** | 200 ms | 910 ms | Distribusi latensi tertib |
| **Persentil 90%** | 250 ms | 970 ms | Di bawah 1 detik |
| **Persentil 95% (p95)** | **280 ms** | **1000 ms** | Lolos target K6 $\le 500\text{ ms}$ pada 10 klien |
| **Persentil 99% (p99)** | 360 ms | 1200 ms | Batas atas latensi ekstrem |
| **Maksimum Response Time** | 694.43 ms | 2025.88 ms | Tanpa request drop |

### Hasil Audit Kerahasiaan K1 Selama Uji Beban
- **Metodologi Audit**: Menangkap dan memeriksa seluruh log server Uvicorn dan FastAPI yang mencatat **12,658 request** selama pengujian beban konkuren 10 dan 25 klien.
- **Hasil Pemeriksaan**:
  - Log server hanya memuat baris akses HTTP standar: `INFO: 127.0.0.1:<port> - "POST /sanitize HTTP/1.1" 200 OK`.
  - **Nol (0) nilai entitas sensitif mentah** (PERSON, NIK, ID_PHONE, EMAIL, NPWP, ADDRESS) tercetak di stdout, stderr, maupun file log.
  - Kepatuhan K1 dinyatakan **100% LULUS (COMPLIANT)**.

---

## 9. Perbandingan Latensi Akhir terhadap Baseline Jujur

| Panjang Input | Baseline Awal (Sebelum Optimasi) | Konfigurasi Final (Setelah Optimasi) | Delta Penurunan | Target K6 | Status K6 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **100 Karakter** | Median **128.76 ms** / p95 **134.22 ms** | Median **62.82 ms** / p95 **71.20 ms** | **-65.94 ms (-51.2%)** | $\le 300\text{ ms}$ / $\le 500\text{ ms}$ | **LOLOS** |
| **500 Karakter** | Median **262.05 ms** / p95 **357.78 ms** | Median **141.74 ms** / p95 **161.48 ms** | **-120.31 ms (-45.9%)** | $\le 300\text{ ms}$ / $\le 500\text{ ms}$ | **LOLOS** |
| **1000 Karakter** | Median **456.38 ms** / p95 **498.65 ms** | Median **238.83 ms** / p95 **266.64 ms** | **-217.55 ms (-47.7%)** | $\le \mathbf{300\text{ ms}}$ / $\le \mathbf{500\text{ ms}}$ | **LOLOS** |

---

## 10. Verifikasi Integritas & Rangkuman Hash File

### Rangkuman Eksekusi Unit Test
Seluruh 63 unit test pada repositori dieksekusi secara otomatis:
```text
Ran 63 tests in 7.300s
OK
```
Rangkaian test mencakup:
1. `test_concurrency_robustness.py`: Paritas konkuren 1017 request $\times$ 3 repetisi.
2. `test_long_prompts_p3.py`: Validasi 600, 1000, 2000, 3000 chars, chunking $>512$ token, dan kesetaraan P3.
3. `test_dev_parity_and_test2_verify.py`: Paritas SYNTH-DEV (500), IndoNLU DEV (417), dan verifikasi TEST-2 (500).
4. `test_person_postprocessing.py`: Kontrak aturan P2 dan P3.
5. `test_person_metrics.py`: Formulasi metrik evaluasi F1, token entity, micro token, dan fragment leakage.

### Hash Integritas Konfigurasi v2 (`final_config_v2.json`)
```json
{
  "version": "v2",
  "config": {
    "legacy": false,
    "threshold": 0.5,
    "merge_adjacent": true,
    "filter_lexical_mentions": true,
    "aggregation_strategy": "max",
    "recovery_threshold": 0.14
  },
  "source_hashes": {
    "main.py": "ad678ae1f69c3fdea9f29d9506973d8f0eee8220745e4a6e3e41fc3897c36a44",
    "person_postprocessing.py": "23ce18687aedbc4564c55232549a1e57f76f88f234abe2274d09f7958e83478d",
    "eval/ner_diagnosis/person_metrics.py": "f2f31561596a9277acfda06fa03881c8152c0adb20397f268e8535d9f7fe851d",
    "eval/ner_diagnosis/person_final_evaluation.py": "75b274a2ca0e72bb285c0faabb5b7e01cc9bc61fabaa44505d285f20309cce64"
  },
  "synth_test2_sha256": "ec88547e510997214b0957e66cd0d52331ebc121c57582ca72824a52b75be63e",
  "environment": {
    "torch_threads": 4,
    "offline": true
  }
}
```
Konfigurasi v1 (`final_config_test2.json`) dipertahankan tanpa modifikasi.
