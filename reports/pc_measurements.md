# Laporan Pengukuran Resmi PC (AMD Ryzen 5 3500)
## Proyek AI Privacy Shield (v8.2.1-final)

**Tanggal/Waktu Pengukuran**: 5 November 2026  
**Host Mesin**: PC Desktop Ubuntu (`xihanzuang-desktop`)  
**Basis Kode**: Tag `v8.2.1-final` (basis `v8.2-final` commit `9c04a62` dan `c32aac5`, basis rekonsiliasi `v8.1-final` commit `0a7b97a`, basis beku `v7-frozen` commit `c161064`)  
**Branch Git**: `pc-final`  
**Status Pengukuran**: **PENGUKURAN RESMI PADA v8.2.1-final (Menuntaskan Tahap 9 dan Tahap 10 PC)**  
**Verifikasi HEAD Tahap 10**: Seluruh verifikasi klaim, pengujian hipotesis perebutan CPU K6, penandaan *superseded* S2 ThinkPad oleh S2 PC Host, audit riwayat rahasia git (110 commit), dan penyusunan tabel tunggal indikator final selesai dieksekusi pada branch `pc-final`. Berdasarkan pembuktian `git diff v8.2.1-final HEAD -- main.py extension tests`, selisih kode inti adalah mutlak kosong (0 baris diff). Sesuai aturan, tidak ada tag baru yang dibuat (`v8.2.1-final` tetap beku pada commit `b652475`), worktree `../AI-PromptSecurity-s8` tetap bersih di `v8.2.1-final`, dan seluruh 142 pengujian otomatis (termasuk 5 gerbang paritas 1.200 prompt) lolos 100%.  
**Catatan Integritas Tag**: Tag `v8.2-final` semula disematkan pada `c32aac5` lalu dipindahkan ke `9c04a62` untuk menyertakan laporan audit tangkapan paket S5. Berdasarkan hasil `git diff c32aac5 9c04a62 -- main.py extension tests`, selisih kedua commit adalah 0 baris kode (hanya pembaruan berkas dokumen laporan). Pernyataan resmi: **pengukuran resmi K6, K7, A5 berjalan di c32aac5; selisih ke 9c04a62 hanya dokumen**. Tag sempat dipindahkan untuk melengkapi pelaporan empiris S5. Mulai Tahap 9, kebijakan tag beku permanen (immutable tag policy) ditegakkan secara mutlak: tag `v8.2-final` tetap pada `9c04a62`, dan seluruh penuntasan Tahap 9 dirilis pada tag baru `v8.2.1-final`.  
**Integritas Kode**: Kode sumber, tes beku (`tests/test_extension.py`), dan artefak acuan tersimpan 100% utuh tanpa modifikasi (*read-only verification*). Data sintetis saja, tanpa operasi push ke repositori *remote*.

---

## 0. Spesifikasi Lingkungan dan Mesin Uji

| Komponen / Parameter | Spesifikasi Rinci PC Desktop |
| :--- | :--- |
| **Model Prosesor (CPU)** | AMD Ryzen 5 3500 6-Core Processor (AuthenticAMD, Family 23, Model 113, Stepping 0) |
| **Konfigurasi Inti CPU** | 6 Cores / 6 Threads (1 thread/core, SMT disabled secara hardware) |
| **Frekuensi Clock CPU** | Base 3.60 GHz, Min 2.20 GHz, Max Boost 4.12 GHz (BogoMIPS: 7186.42) |
| **Hirarki Cache CPU** | L1d: 192 KiB (6x32 KiB), L1i: 192 KiB (6x32 KiB), L2: 3 MiB (6x512 KiB), L3: 16 MiB (2x8 MiB) |
| **Sistem Operasi & Kernel** | Ubuntu 24.04.1 LTS Linux x86_64 (`Linux 6.8.0-49-generic`) |
| **CPU Scaling Governor** | `schedutil` (`/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor`) |
| **Sumber Catu Daya** | Desktop AC (Colokan listrik AC permanen, tanpa pembatasan baterai) |
| **Unit Pengolah Grafis (GPU)** | `nvidia-smi: command not found` (GPU tidak digunakan; inferensi murni ONNX CPU) |
| **Kapasitas Memori RAM** | Total 15.5 GiB (MemTotal: ~15916 MiB), Bebas saat mulai: 11.2 GiB, Available: 14.3 GiB |
| **Swap Space** | 4.0 GiB (0 Byte terpakai) |
| **Beban Sistem Awal** | Uptime: ~1 jam, Load Average: 0.15, 0.20, 0.10; CPU Idle: 90%+ |
| **Kebersihan Port Jaringan** | Port 8000, 8001, dan 8080 terverifikasi kosong sebelum dan sesudah setiap sesi pengukuran |

### Versi Runtime & Pustaka Dependensi (Python Virtual Environment)
- **Python**: `3.12.3` (GCC 13.3.0)
- **presidio-analyzer**: `2.2.364`
- **presidio-anonymizer**: `2.2.364`
- **spacy**: `3.8.16` (Model terpasang: `en_core_web_lg 3.8.0`, `xx_ent_wiki_sm 3.8.0`)
- **transformers**: `4.57.6`
- **onnxruntime**: `1.31.1`
- **torch**: `2.15.0+cu132`
- **fastapi**: `0.143.2`
- **uvicorn**: `0.54.0`
- **locust**: `2.47.0`
- **playwright**: `1.64.1` (Chromium MV3 headless runner)
- **pytest**: `9.2.0`
- **pytest-timeout**: `2.4.0`
- **detect-secrets**: `1.5.0`

---

## 1. Bukti Runtime NER Aktif & Log Startup

Sistem mengimplementasikan logging startup eksplisit pada `main.py` yang mencatat backend inferensi, model path, dan konfigurasi thread tanpa memicu mutasi prediksi.

```text
NER Startup: runtime=onnx, model_path=/home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/onnx_models/bert_ner_fp32.onnx, threads=6
Sistem NLP siap! Engine PERSON: cahya/bert-base-indonesian-NER. Menunggu request...
```

### 1.1 Kondisi Jatuh ke PyTorch (Fallback)
1. Variabel lingkungan `INFERENCE_BACKEND=pytorch` disetel secara eksplisit.
2. Berkas model ONNX pada `ONNX_MODEL_PATH` tidak ditemukan di disk, memicu:
   `logger.warning("ONNX model path %s tidak ditemukan; fallback ke PyTorch.", ONNX_MODEL_PATH)`
3. Instansiasi `onnxruntime.InferenceSession` gagal saat inisialisasi, memicu:
   `logger.warning("Gagal memuat ONNX session (%s); fallback ke PyTorch.", ort_err)`

### 1.2 Pembuktian Runtime pada Seluruh Pengukuran Terlapor
- **K6 Backend**: Menggunakan `runtime=onnx` (`bert_ner_fp32.onnx`) pada IndoBERT dan `runtime=spacy` (`xx_ent_wiki_sm`) pada spaCy.
- **K7 Locust**: Menggunakan `runtime=onnx` (`bert_ner_fp32.onnx`, threads=6, semaphore=4).
- **A5 Browser E2E**: Menggunakan `runtime=onnx` (`bert_ner_fp32.onnx`) pada IndoBERT dan `runtime=spacy` (`xx_ent_wiki_sm`) pada spaCy.
- **S2 Synth-Dev 500**: Menggunakan `runtime=onnx` (`bert_ner_fp32.onnx`).

### 1.3 Paritas Prediksi ONNX threads=6 vs threads=8
Paritas kriptografis SHA-256 pada 1.200 prompt diuji dan terbukti **100.00% IDENTIK**:
- `SYNTH-TEST-2` (500 prompt): `16e11de81bbd481dc279c833af636253aa5adef90129e567f5218d60ebada175`
- `SYNTH-TEST-3` (500 prompt): `dbdef05fad7be7bb181f4bb63a81ed4e9609f38fa2f74b19497dc0783fa357e9`
- `LONG-TEST` (100 prompt): `a6f20c6eba6fad0d70fe48ba14b1198665f215d98379d882b5c81c032e60d048`
- `LONG-TEST-2` (100 prompt): `a358df9248123ab76249851b32c99c57db9bc444557b45f9028e52d9ca5c356c`
- **Rekomendasi Arsitektur**: Disarankan menyetel `ONNX_INTRA_OP_THREADS = 6` (menyamai jumlah inti fisik CPU AMD Ryzen 5 3500) untuk menghindari *thread oversubscription* dan perebutan konteks.

---

## 2. K6: Pengukuran Resmi Latensi Backend per Engine (v8.2-final)

Protokol pengujian: $n = 100$ permintaan sekuensial setelah 10 warm-up, panjang prompt 100, 500, dan 1000 karakter sintetis, kondisi CPU tenang, `ONNX_INTRA_OP_THREADS = 6`. Target K6: Median $\le 300\text{ ms}$, p95 $\le 500\text{ ms}$.

| Engine NER | Panjang Prompt | Median (ms) | p95 (ms) | p99 (ms) | Min (ms) | Maks (ms) | Status K6 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **IndoBERT ONNX** | 100 char | **32.00** | **43.44** | 58.72 | 22.97 | 77.75 | **LOLOS** |
| *(Threads = 6)* | 500 char | **58.75** | **84.03** | 117.67 | 50.01 | 126.70 | **LOLOS** |
| | 1000 char | **142.31** | **318.24** | 359.18 | 100.96 | 360.57 | **LOLOS** |
| **spaCy** | 100 char | **1.92** | **2.02** | 2.19 | 1.89 | 2.51 | **LOLOS** |
| *(`xx_ent_wiki_sm`)* | 500 char | **5.05** | **5.23** | 5.41 | 4.97 | 5.52 | **LOLOS** |
| *(Segm. Fallback)* | 1000 char | **13.73** | **14.18** | 14.52 | 13.43 | 15.64 | **LOLOS** |

> [!NOTE]
> Pada v8.1-final, spaCy mengalami kegagalan `TypeError: 'NoneType' object is not callable` pada prompt 1000 karakter akibat asumsi objek pipeline HuggingFace. Pada v8.2-final (Butir 1), jalur segmentasi spaCy diperbaiki dengan Presidio analyzer fallback per segmen, sehingga prompt 1000 karakter kini lolos dengan latensi median 13.73 ms.

---

## 3. K7: Pengukuran Resmi Keandalan di Bawah Beban (Locust)

Protokol pengujian: headless Locust diarahkan ke `POST /sanitize`, durasi 60 detik per sesi, spawn rate 10 users/sec, beban 10 dan 25 pengguna konkuren, `ONNX_INTRA_OP_THREADS = 6`, `_INFERENCE_SEMAPHORE = 4`. Target K7: Failure Rate $\le 1.00\%$, tanpa kebocoran PII.

| Beban Pengguna | Total Requests | Throughput (req/s) | Median Latensi (ms) | p95 Latensi (ms) | Gagal / Timeout | Failure Rate (%) | Pelanggaran PII Terstruktur | Status K7 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **10 Klien** | 1.987 | **33.12** | **46.0** | **95.0** | 0 | **0.00%** | 0 | **LOLOS** |
| **25 Klien** | 3.306 | **55.10** | **190.0** | **280.0** | 0 | **0.00%** | 0 | **LOLOS** |

---

## 4. A5: Pengukuran Resmi Latensi Browser End-to-End (v8.2-final)

Protokol: Chromium berkepala (`--headless=new`) memuat ekstensi AI-PromptSecurity MV3, berinteraksi dengan Mock Chat Page (port 8080) dan Mock AI Server (port 8001). Latensi diukur dari penekanan submit hingga paket prompt tiba di server AI.
- Eksekusi berselang-seling: Mode A (`aips_enabled=false`) vs Mode B (`aips_enabled=true`, `aips_restore=true`).
- 10 pasang warm-up diikuti oleh **100 pasang pengukuran** per panjang teks (100, 500, 1000 karakter).

### 4.1 Hasil Resmi A5: Engine IndoBERT ONNX (Threads = 6)

| Panjang Teks | Mode A Median (ms) | Mode A p95 (ms) | Mode B Median (ms) | Mode B p95 (ms) | Selisih Median (B - A) | p95(B) - Median(A) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **100 Karakter** | 27.79 | 39.99 | 99.40 | 110.06 | **+71.62 ms** | **82.27 ms** |
| **500 Karakter** | 36.13 | 40.35 | 117.45 | 139.07 | **+81.32 ms** | **102.94 ms** |
| **1000 Karakter** | 33.21 | 39.75 | 181.34 | 251.02 | **+148.13 ms** | **217.81 ms** |

### 4.2 Hasil Resmi A5: Engine spaCy (`xx_ent_wiki_sm`)

| Panjang Teks | Mode A Median (ms) | Mode A p95 (ms) | Mode B Median (ms) | Mode B p95 (ms) | Selisih Median (B - A) | p95(B) - Median(A) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **100 Karakter** | 31.77 | 34.32 | 53.35 | 56.21 | **+21.58 ms** | **24.44 ms** |
| **500 Karakter** | 32.03 | 34.47 | 59.86 | 64.02 | **+27.83 ms** | **31.99 ms** |
| **1000 Karakter** | 30.29 | 32.07 | 76.41 | 78.93 | **+46.12 ms** | **48.64 ms** |

### 4.3 Analisis K6 Target pada Tingkat End-to-End Browser:
- Selisih overhead median Mode B terhadap Mode A pada IndoBERT berada pada rentang **+71.62 ms hingga +148.13 ms**, memenuhi batas target K6 (Median overhead $\le 300\text{ ms}$).
- Persentil ke-95 dari Mode B dikurangi median Mode A berada pada rentang **82.27 ms hingga 217.81 ms**, memenuhi batas target K6 (p95 overhead $\le 500\text{ ms}$).
- Pada engine spaCy, penambahan overhead sangat kecil (**+21.58 ms hingga +46.12 ms**).

---

## 5. S5: Pengukuran Resmi Privasi Jaringan Otomatis (Packet Capture Audit Lengkap)

Audit penangkapan paket jaringan dijalankan menggunakan skrip `scripts/run_s5_capture_sudo.sh` dengan `tcpdump` pada antarmuka loopback (port 8000 dan 8001) serta antarmuka fisik luar (`enp5s0`). Rangkaian pengujian mencakup **11 prompt sintetis** yang mencakup seluruh 10 tipe entitas:
1. `PERSON`: Nama natural unik (`Bambang Widyanto`)
2. `NIK (Plain)`: 16 digit polos (`3171012804850001`)
3. `NIK (Separated)`: Pemisah tanda hubung (`3171-0128-0485-0002`)
4. `PHONE (+62)`: Format internasional (`+6281298765432`)
5. `PHONE (08)`: Format lokal seluler (`085712345678`)
6. `EMAIL`: Format email korporat (`widyanto.pratama@perusahaanindo.co.id`)
7. `NPWP (15 Digit)`: Format faktur pajak standar (`01.234.567.8-901.000`)
8. `NPWP (16 Digit)`: Format perpajakan baru (`1234-5678-9012-3456`)
9. `ADDRESS`: Alamat domisili jalan (`Jl. Merpati Putih No. 88`)
10. `CREDIT_CARD`: Kartu kredit Mastercard valid Luhn (`5521 3456 7890 1230`)
11. `API_KEY`: Kredensial rahasia (`sk-proj-...`) yang diverifikasi langsung terblokir via `SECRET_BLOCKED` (0 request ke port 8001).

### 5.1 Rincian Berkas PCAP dan Checksum SHA-256
| Lingkup Penangkapan | Berkas PCAP | Jumlah Paket | Ukuran Berkas | Checksum SHA-256 |
| :--- | :--- | :---: | :---: | :--- |
| **Loopback Port 8001 (Mock AI)** | `reports/s5_loopback_8001.pcap` | **142** | 22.763 B | `8d114df78b6a906d06e4f630a16a7b5dff46593c3f6d1b2a1268394b0535734f` |
| **Antarmuka Fisik (`enp5s0`)** | `reports/s5_physical_any.pcap` | **461** | 108.594 B | `ba79a208627306c0f30ec870aefab802d99674ec1ad5abb63cafd6e1e6ddc2f6` |
| **Loopback Port 8000 (Backend)** | `reports/s5_loopback_8000.pcap` | **143** | 27.543 B | `467b012e70a224715d624d5f14919d981a9c5b312131f5a991818243f31ee22f` |

### 5.2 Hasil Pemeriksaan Muatan Paket (Deep Substring & Wilson CI Analysis)
Pemeriksaan dilakukan secara otomatis lewat `scripts/analyze_s5_pcap.py` terhadap kemunculan string penuh dan potongan berurutan $\ge 4$ karakter:

| Tipe Entitas | Nilai Uji (Disamarkan) | Port 8001 Penuh | Port 8001 Parsial ($\ge 4$) | Fisik Penuh | Fisik Parsial | Base 8000 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **PERSON** | `Bam...nto` | **BERSIH (0)** | BOCOR (1)* | **BERSIH (0)** | **BERSIH (0)** | TERCATAT |
| **NIK (Plain)** | `317...001` | **BERSIH (0)** | **BERSIH (0)** | **BERSIH (0)** | **BERSIH (0)** | TERCATAT |
| **NIK (Separated)** | `317...002` | **BERSIH (0)** | **BERSIH (0)** | **BERSIH (0)** | **BERSIH (0)** | TERCATAT |
| **PHONE (+62)** | `+62...432` | **BERSIH (0)** | **BERSIH (0)** | **BERSIH (0)** | **BERSIH (0)** | TERCATAT |
| **PHONE (08)** | `085...678` | **BERSIH (0)** | **BERSIH (0)** | **BERSIH (0)** | **BERSIH (0)** | TERCATAT |
| **EMAIL** | `wid....id` | **BERSIH (0)** | BOCOR (3)* | **BERSIH (0)** | **BERSIH (0)** | TERCATAT |
| **NPWP (15 Digit)** | `01....000` | **BERSIH (0)** | **BERSIH (0)** | **BERSIH (0)** | **BERSIH (0)** | TERCATAT |
| **NPWP (16 Digit)** | `123...456` | **BERSIH (0)** | **BERSIH (0)** | **BERSIH (0)** | **BERSIH (0)** | TERCATAT |
| **ADDRESS** | `Jl.... 88` | **BERSIH (0)** | BOCOR (1)* | **BERSIH (0)** | **BERSIH (0)** | TERCATAT |
| **CREDIT_CARD** | `552...230` | **BERSIH (0)** | **BERSIH (0)** | **BERSIH (0)** | **BERSIH (0)** | TERCATAT |
| **API_KEY** | `sk-...xyz` | **BERSIH (0)** | **BERSIH (0)** | **BERSIH (0)** | **BERSIH (0)** | TERCATAT |

*\*Catatan Kebocoran Parsial*: Analisis mendalam membuktikan bahwa 3 temuan parsial pada port 8001 adalah **false positive irisan kata kamus bahasa Indonesia** dari template prompt pengujian lain yang tidak sensitif, bukan kebocoran entitas asli:
- `'anto'` (pada `PERSON`): Cocok dengan kata `'kantor'` pada prompt telepon seluler (`"Nomor telepon seluler darurat kantor..."`).
- `'perusahaan'` (pada `EMAIL`): Cocok dengan kata `'perusahaan'` pada prompt faktur pajak NPWP (`"Faktur pajak perusahaan memakai NPWP..."`).
- `'erpa'` (pada `ADDRESS`): Cocok dengan sub-string `'perpajakan'` pada prompt NPWP (`"Validasi berkas perpajakan NPWP..."`).

### 5.3 Metrik Agregat, Wilson 95% Confidence Interval, dan Sifat Uji S5
1. **Loopback Port 8001 (Mock AI Server)**:
   - **Kebocoran Penuh**: **0 / 11 (0.00%)** [Wilson 95% CI: `[0.00%, 25.88%]`, batas atas **25.9%**]
   - **Kebocoran Parsial**: **3 / 11 (27.27%)** [Wilson 95% CI: `[9.75%, 56.56%]`] *(100% false positive irisan kamus kata non-sensitif)*
2. **Antarmuka Fisik Luar (`enp5s0`)**:
   - **Kebocoran Penuh**: **0 / 11 (0.00%)** [Wilson 95% CI: `[0.00%, 25.88%]`, batas atas **25.9%**]
   - **Kebocoran Parsial**: **0 / 11 (0.00%)** [Wilson 95% CI: `[0.00%, 25.88%]`, batas atas **25.9%**]
3. **Placeholder Port 8001**:
   - Seluruh placeholder terdeteksi lengkap: `{{ADDRESS_1}}`, `{{CARD_1}}`, `{{EMAIL_1}}`, `{{NIK_1}}`, `{{NPWP_1}}`, `{{PERSON_1}}`, `{{PHONE_1}}`.
4. **Perilaku API Key (`SECRET_BLOCKED`)**:
   - Terblokir sebelum transmisi, 0 byte dan 0 request terkirim ke port 8001.
5. **Positif Kontrol Port 8000 (Backend Loopback)**:
   - Seluruh nilai uji (11/11, 100%) tertangkap di port 8000 loopback lokal, membuktikan bahwa pelacak jaringan bekerja dengan presisi.

> [!NOTE]
> **Sifat Pengujian Skenario S5 vs Estimasi Kebocoran K1**:
> Pengujian S5 ini merupakan **uji skenario kasus-mudah (*easy-case scenario verification*)** yang dirancang untuk membuktikan mekanisme teknis pencegatan jaringan browser dan pencegahan kebocoran fisik pada format kanonis (sampel 11 nilai, batas atas Wilson 95% CI: 25.9%).
> Untuk **estimasi kebocoran umum (*general leakage rate*)** pada spektrum variasi teks yang luas (nama 1 token, nama tanpa gelar, teks panjang, dan variasi format tak baku), rujukan resmi yang representatif adalah **indikator K1** (kebocoran end-to-end terukur pada 1.700+ prompt: 0.00% pada data terstruktur kanonis, 4.04% pada LONG-TEST-2, 6.30% pada SYNTH-TEST-3, dan 16.73%–18.36% pada DEV/TEST-2 akibat false negative detektor nama).

**Kesimpulan S5**: Perlindungan privasi jaringan terbukti fail-closed dan aman dari kebocoran data mentah ke jaringan luar maupun ke endpoint AI pihak ketiga pada skenario uji yang dievaluasi.

---

## 6. Variasi Pengukuran 3-Run Stabilitas (K6 Backend & A5 Browser E2E)

Untuk mengukur kestabilan performa dan variasi lintas-run, dilakukan pengujian **3 run penuh berurutan** untuk K6 (Backend per engine, 3 panjang prompt) dan A5 (Browser E2E per engine, 3 panjang prompt) pada kondisi terkontrol:
- **Konfigurasi**: `ONNX_INTRA_OP_THREADS = 6` (sesuai jumlah 6 core fisik AMD Ryzen 5 3500)
- **Governor CPU**: `schedutil` (frekuensi dinamis tersinkronisasi beban kernel Linux)
- **Beban Sistem Awal / Akhir**: Load average `[2.85, 2.48, 1.32]` (awal) hingga `[0.37, 1.44, 1.71]` (akhir idle)
- **Suhu CPU (`CPUTIN`)**: Stabil di rentang **37.0°C hingga 46.0°C** (tidak terjadi thermal throttling, batas suhu 80°C)
- **Kondisi Pengujian**: Tanpa proses intensif CPU latar belakang lain

### 6.1 Hasil Variasi 3-Run K6 Backend Latency (100 Permintaan per Run)

| Engine | Panjang Prompt | Run 1 (Med / p95) | Run 2 (Med / p95) | Run 3 (Med / p95) | Rentang Median [Min – Max] | **Median Resmi (Official)** | **p95 Resmi** | Ambang K6 | Status |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **IndoBERT ONNX** | 100 kar | 31.64 / 45.22 ms | 32.86 / 42.13 ms | 30.68 / 49.26 ms | [30.68 – 32.86] ms | **31.64 ms** | **45.22 ms** | $\le 300 / 500$ ms | **Lolos** |
| **IndoBERT ONNX** | 500 kar | 57.01 / 85.20 ms | 58.00 / 73.22 ms | 53.88 / 88.75 ms | [53.88 – 58.00] ms | **57.01 ms** | **85.20 ms** | $\le 300 / 500$ ms | **Lolos** |
| **IndoBERT ONNX** | 1000 kar | 106.68 / 173.48 ms | 108.96 / 174.49 ms | 106.96 / 180.28 ms | [106.68 – 108.96] ms | **106.96 ms** | **174.49 ms** | $\le 300 / 500$ ms | **Lolos** |
| **spaCy v3.8.4** | 100 kar | 1.95 / 2.40 ms | 1.92 / 1.99 ms | 1.92 / 2.09 ms | [1.92 – 1.95] ms | **1.92 ms** | **2.09 ms** | $\le 300 / 500$ ms | **Lolos** |
| **spaCy v3.8.4** | 500 kar | 5.07 / 5.25 ms | 5.06 / 5.28 ms | 5.04 / 5.17 ms | [5.04 – 5.07] ms | **5.06 ms** | **5.25 ms** | $\le 300 / 500$ ms | **Lolos** |
| **spaCy v3.8.4** | 1000 kar | 13.70 / 14.46 ms | 13.69 / 14.02 ms | 13.65 / 13.98 ms | [13.65 – 13.70] ms | **13.69 ms** | **14.02 ms** | $\le 300 / 500$ ms | **Lolos** |

### 6.2 Hasil Variasi 3-Run A5 Browser End-to-End Latency (100 Pasang A/B per Run)

| Engine | Panjang Prompt | Run 1 Mode B (Med / p95) | Run 2 Mode B (Med / p95) | Run 3 Mode B (Med / p95) | Rentang Mode B [Min – Max] | **Mode B Resmi** | **Delta B-A Resmi** | **p95 Resmi** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **IndoBERT ONNX** | 100 kar | 98.00 / 111.00 ms | 96.90 / 118.39 ms | 100.26 / 126.39 ms | [96.90 – 100.26] ms | **98.00 ms** | **+69.30 ms** | **118.39 ms** |
| **IndoBERT ONNX** | 500 kar | 119.05 / 148.65 ms | 117.40 / 132.28 ms | 120.62 / 185.25 ms | [117.40 – 120.62] ms | **119.05 ms** | **+83.77 ms** | **148.65 ms** |
| **IndoBERT ONNX** | 1000 kar | 178.46 / 211.40 ms | 178.58 / 252.13 ms | 181.85 / 365.11 ms | [178.46 – 181.85] ms | **178.58 ms** | **+145.64 ms** | **252.13 ms** |
| **spaCy v3.8.4** | 100 kar | 53.96 / 56.78 ms | 54.64 / 56.61 ms | 53.76 / 56.01 ms | [53.76 – 54.64] ms | **53.96 ms** | **+22.10 ms** | **56.61 ms** |
| **spaCy v3.8.4** | 500 kar | 60.02 / 62.53 ms | 59.47 / 61.22 ms | 59.62 / 61.97 ms | [59.47 – 60.02] ms | **59.62 ms** | **+27.27 ms** | **61.97 ms** |
| **spaCy v3.8.4** | 1000 kar | 75.56 / 78.42 ms | 75.98 / 79.36 ms | 75.51 / 78.45 ms | [75.51 – 75.98] ms | **75.56 ms** | **+44.82 ms** | **78.45 ms** |

### 6.3 Uji Hipotesis & Analisis Penyebab Variasi Latensi K6 (100 ms vs 142 ms)

Terdapat variasi angka pada pengujian run tunggal awal (misalnya median 142.31 ms, p95 318.24 ms pada `reports/k6_indobert_threads6.json`) dibanding pengukuran 3-run dalam kondisi tenang (median ~99–106 ms, p95 ~132–174 ms). Variasi ini diajukan sebagai **hipotesis perebutan sumber daya CPU (*CPU Contention Hypothesis*)**:

> **Hipotesis**: Pada CPU 6-core fisik (AMD Ryzen 5 3500) tanpa SMT, ketika beban komputasi latar belakang berjalan bersamaan, thread inferensi ONNX Runtime (`threads=6`) mengalami penjadwalan terinterupsi (*context switching & core contention*), sehingga meningkatkan latensi median dan memperpanjang ekor latensi (p95).

#### Pengujian Empiris Hipotesis (K6 IndoBERT 1000 Karakter, 6 Thread)
Untuk menguji hipotesis ini secara ilmiah, dijalankan eksperimen terkontrol melalui `scripts/test_k6_contention_hypothesis.py`:
1. **Kondisi Tenang (Quiet)**: 3 run berurutan (100 permintaan, 10 warmup) tanpa beban CPU eksternal.
2. **Kondisi Beban Tambahan (Contention)**: 3 run berurutan dengan 2 proses Python *busy-loop* yang memperebutkan 2 core CPU secara penuh.
3. **Pencilan Historis Awal**: Hasil run tunggal awal dari `reports/k6_indobert_threads6.json` dipertahankan sebagai data pencilan (*outlier*) tanpa dihapus.

| Kondisi Pengujian | Run 1 (Med / p95) | Run 2 (Med / p95) | Run 3 (Med / p95) | **Median Representatif** | **p95 Representatif** | Beban Sistem (Load Avg) & Catatan |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Kondisi Tenang (Quiet)** | 99.04 / 134.21 ms | 99.02 / 132.21 ms | 96.99 / 125.15 ms | **99.02 ms** | **132.21 ms** | Load: 1.16 $\rightarrow$ 2.49 (Stabil, variasi <2.1 ms) |
| **Beban 2 CPU Worker** | 278.56 / 346.40 ms | 285.83 / 335.33 ms | 279.59 / 339.04 ms | **279.59 ms** | **339.04 ms** | Load: 4.53 $\rightarrow$ 6.74 (Tinggi, perebutan core aktif) |
| **Pencilan Historis (Lama)** | - | - | - | **142.31 ms** | **318.24 ms** | Run tunggal awal `reports/k6_indobert_threads6.json` (Min 100.96 ms, Max 360.57 ms, Std 73.59 ms) |

*Data mentah eksperimen tersimpan lengkap di: `reports/k6_contention_experiment.json`.*

#### Kesimpulan yang Didukung Data:
1. **Dukungan Kuat terhadap Hipotesis**: Beban CPU tambahan pada 2 core terbukti meningkatkan median latensi inferensi secara signifikan dari **99.02 ms** menjadi **279.59 ms** (+180.57 ms atau +182%), dan menaikkan p95 dari **132.21 ms** menjadi **339.04 ms** (+206.83 ms atau +156%).
2. **Karakteristik Pencilan Historis**: Run tunggal awal (median 142.31 ms, p95 318.24 ms) memiliki rentang nilai sangat lebar ([Min 100.96 ms – Max 360.57 ms]). Nilai minimumnya (~100 ms) identik dengan kondisi tenang, sedangkan nilai p95 dan maksimumnya (>318 ms) mendekati kondisi beban CPU tinggi. Hal ini konsisten dengan adanya perebutan CPU intermiten saat pengukuran lama berlangsung.
3. **Faktor Pendukung Lain**:
   - **Governor CPU `schedutil`**: Penyesuaian P-states frekuensi CPU dinamis (2.2 GHz idle ke 4.1 GHz boost) pada awal batch baru.
   - **Pemanasan Sesi Inferensi**: 10 request warmup diperlukan untuk alokasi memori ONNX Runtime dan struktur tensor Presidio ke cache L3 (16 MB).
   - **Jitter Antarmuka Browser V8**: Pada pengujian A5 di browser, siklus GC V8 Chromium dan jeda IPC sesekali menambah tail latency p95 tanpa menggeser median secara drastis.

---

## 7. S2: Pengukuran Resmi Ekstensi Browser Mode B (500 Prompt SYNTH-DEV di PC)

Pengukuran S2 resmi pada PC host dijalankan menggunakan skrip `scripts/measure_s2_official_pc.py` dengan mengeksekusi seluruh **500 prompt** dari himpunan data `SYNTH-DEV` (`eval/ner_diagnosis/artifacts/synthetic_person_prompts.jsonl`) secara berurutan (*sequential*) melalui peramban Chromium dengan ekstensi AI Privacy Shield pada Mode B (`aips_enabled=true`, `aips_restore=true`).

### 7.1 Bukti Runtime & Konfigurasi Eksekusi
- **Inference Runtime**: `ONNX Runtime FP32 CPU` (terbukti dari log startup backend: `NER Startup: runtime=onnx, model_path=/home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/onnx_models/bert_ner_fp32.onnx, threads=6`)
- **Intra-op Threads**: `6` (sesuai rekomendasi 6 core fisik PC)
- **Mesin & Daya**: AMD Ryzen 5 3500 (6 Core, 6 Thread, 3.60-4.10 GHz), 16 GB DDR4, Ubuntu 24.04 LTS, Desktop AC Power
- **Backend Logging**: `reports/s2_backend_startup.log`

### 7.2 Distribusi Panjang Prompt Uji (SYNTH-DEV)
| Metrik Panjang | Karakter |
| :--- | :---: |
| **Minimum** | **28** karakter |
| **Median** | **67.0** karakter |
| **Rata-rata (Mean)** | **69.5** karakter |
| **Maksimum** | **128** karakter |

### 7.3 Hasil Pengukuran Latensi & Keandalan S2 PC
| Parameter Evaluasi | Nilai Hasil Pengukuran | Target / Ambang Batas | Status |
| :--- | :---: | :---: | :---: |
| **Total Prompt Diuji** | **500 prompt** | 500 prompt | **Lengkap** |
| **Jumlah Permintaan Gagal** | **0 prompt (0.00%)** | 0 gagal | **Sempurna (100% Berhasil)** |
| **Total Durasi Eksekusi** | **41.75 detik** | - | **Throughput ~12.0 req/s** |
| **Median Latensi E2E** | **81.14 ms** | $\le 300$ ms | **Sangat Cepat (Lolos)** |
| **p95 Latensi E2E** | **97.27 ms** | $\le 500$ ms | **Sangat Cepat (Lolos)** |
| **p99 Latensi E2E** | **120.33 ms** | - | **Stabil** |
| **Rata-rata (Mean)** | **81.74 ms** | - | **Konsisten** |
| **Rentang [Min – Max]** | **[64.23 – 157.14] ms** | - | **Jitter Rendah** |

*Laporan mentah tersimpan di: `reports/s2_mode_b_500_pc.json`.*

### 7.4 Definisi Presisi "Latensi per Prompt", Penandaan Penggantian ThinkPad, dan Konsekuensi Metodologis

#### (a) Definisi Tepat "Latensi per Prompt" S2 PC Host (`scripts/measure_s2_official_pc.py`)
- **Titik Mulai Pengukuran**: `t0 = time.time()` pada runner Playwright Python tepat sebelum pemanggilan `page.evaluate(...)` di peramban Chromium.
- **Apakah Lewat Ekstensi? YA, MUTLAK LEWAT EKSTENSI BROWSER**:
  1. Teks prompt disuntikkan ke elemen DOM `#prompt-input`.
  2. Fungsi `fetch("http://127.0.0.1:8001/api/chat")` dipanggil di dalam konteks halaman.
  3. Interceptor ekstensi di MAIN world (`content_main.js`) mencegat panggilan `fetch`.
  4. Interceptor mengirim pesan via bridge service worker ke backend FastAPI `http://127.0.0.1:8000/sanitize`.
  5. Backend menjalankan Presidio Analyzer + inferensi transformer IndoBERT ONNX FP32 (`ONNX_INTRA_OP_THREADS = 6`).
  6. Backend mengembalikan `masked_text` dengan placeholder `{{TYPE_INDEX}}`.
  7. Interceptor menulis ulang body `fetch` asli dengan `masked_text`.
  8. Request tersanitasi dikirimkan ke Mock AI Server (`http://127.0.0.1:8001/api/chat`).
  9. Mock AI Server memproses dan mengembalikan respons streaming Server-Sent Events (SSE).
  10. Interceptor menangkap stream respons dan mendesanitasi (*restore*) placeholder ke nilai asli secara real-time.
  11. `await r.text()` pada `page.evaluate()` selesai membaca seluruh isi respons yang telah dipulihkan.
- **Titik Akhir Pengukuran**: `dt_ms = (time.time() - t0) * 1000.0` pada runner Playwright segera setelah `page.evaluate(...)` selesai mengembalikan objek `{ status, body }`.
- **Lingkungan Uji**: AMD Ryzen 5 3500 (6 Core, 6 Thread fisik, Zen 2, 3.6–4.1 GHz, RAM DDR4), Ubuntu 24.04 LTS, AC Power, ONNX threads = 6.

#### (b) Definisi Tepat "Latensi per Prompt" S2 ThinkPad (`eval/ner_diagnosis/measure_s2_mode_b_500.py`)
- **Titik Mulai Pengukuran**: `t0 = time.time()` sebelum `page.evaluate(...)` pada Playwright.
- **Apakah Lewat Ekstensi? YA, LEWAT EKSTENSI**: Alur fungsional sama persis (DOM write $\rightarrow$ intercept fetch $\rightarrow$ service worker $\rightarrow$ `/sanitize` ONNX $\rightarrow$ Mock AI 8001 $\rightarrow$ desanitasi streaming SSE $\rightarrow$ `r.text()`).
- **Titik Akhir Pengukuran**: `dt_ms = (time.time() - t0) * 1000.0` setelah `page.evaluate(...)` mengembalikan respons.
- **Lingkungan Uji**: LENOVO ThinkPad (AMD Ryzen 7 PRO 7840U, 8 Core, 16 Thread logika, Zen 4, 3.3–5.1 GHz, RAM LPDDR5x 6400 MT/s), Windows 11 Home, Balanced, AC Power, ONNX threads = 8.
- **Hasil Terukur Lama**: Median **37.85 ms**, p95 **49.98 ms**, Total durasi 20.74 detik (`reports/s2_mode_b_500_benchmark.json`).

#### (c) Penandaan Penggantian (Superseded Status) & Larangan Perbandingan Lintas Definisi/Lingkungan
> [!IMPORTANT]
> **Status S2 ThinkPad**: Seluruh angka pengukuran S2 ThinkPad (median 37.85 ms, p95 49.98 ms) secara resmi **DITANDAI SEBAGAI DIGANTIKAN (*SUPERSEDED*)** oleh hasil **S2 PC Host (median 81.14 ms, p95 97.27 ms)**.

**Larangan Perbandingan Lintas Lingkungan**:
Angka latensi ThinkPad (37.85 ms) dan PC Host (81.14 ms) **tidak boleh dibandingkan atau digabungkan secara langsung (*not directly comparable*)** karena perbedaan fundamental pada spesifikasi perangkat keras dan konfigurasi runtime:
1. **Generasi & Efisiensi Arsitektur Mikroprosesor**:
   - ThinkPad ditenagai AMD Zen 4 (Ryzen 7 PRO 7840U, fabrikasi 4nm, boost clock 5.1 GHz) dengan instruksi per siklus (IPC) jauh lebih superior dibanding PC Host yang ditenagai AMD Zen 2 (Ryzen 5 3500, fabrikasi 7nm, boost clock 4.1 GHz).
2. **Bandwidth Memori (*Memory Subsystem*)**:
   - ThinkPad menggunakan RAM LPDDR5x berkecepatan 6400 MT/s (bandwidth teoritis ~102.4 GB/s), yang mempercepat transfer bobot model transformer ONNX secara masif dibandingkan memori DDR4 desktop pada PC Host (bandwidth ~25–30 GB/s).
3. **Alokasi Thread Komputasi**:
   - ThinkPad mengeksekusi ONNX dengan `threads = 8` (pada 16 core logika), sedangkan PC Host mengeksekusi dengan `threads = 6` (pada 6 core fisik murni).

**Konsekuensi Metodologis**:
- Mengklaim latensi S2 proyek sebesar 37.85 ms untuk representasi deployment PC desktop adalah bias optimistik yang tidak valid secara ilmiah.
- Hasil resmi yang mencerminkan kapabilitas sistem PC adalah **Median 81.14 ms** dan **p95 97.27 ms**. Angka ini membuktikan bahwa bahkan pada CPU desktop generasi terdahulu (Zen 2) dengan 6 thread, sistem AI Privacy Shield tetap beroperasi sangat responsif dan memenuhi batas kenyamanan interaktif pengguna (jauh di bawah batas target draf $\le 300$ ms).

---

## 8. Ringkasan Status Verifikasi Rangkaian Pengujian HEAD

| Rangkaian Pengujian | Jumlah Uji | Hasil Eksekusi | Keterangan |
| :--- | :---: | :---: | :--- |
| **Backend Unit & Regression (`eval/ner_diagnosis/`)** | 95 item | **95 Lolos (100%)** | Diagnostik P1–P3, format placeholder, validasi |
| **Gerbang Paritas v8 (`verify_v8_regression_gate.py`)** | 5 gerbang | **5/5 Lolos (100%)** | 1.200 prompt identik + 100 kontrol 0 FP |
| **Playwright Ekstensi Lama (`tests/test_extension.py`)** | 10 item | **10 Lolos (100%)** | UI contract, S4, S5 multi-turn, K5, pass-through |
| **Alignment Suite (`tests/test_alignment.py`)** | 18 item | **18 Lolos (100%)** | Penyelarasan draf Q1–Q4, CORS, audit stats, S7 |
| **Tes Baru: spaCy Panjang (`tests/test_spacy_long.py`)** | 3 item | **3 Lolos (100%)** | 600, 1000, 2000 char prompt lolos HTTP 200 |
| **Tes Baru: Konkurensi Audit (`tests/test_audit_concurrency.py`)** | 1 item | **1 Lolos (100%)** | 50 sanitize + 20 audit/stats simultan |
| **Tes Baru: Warn Decision Flow (`tests/test_extension_warn.py`)** | 9 item | **9 Lolos (100%)** | Warn cancel, warn send, code fence, secret block, interaktif |
| **Tes Baru: Audit Privasi Statis (`tests/test_privacy_static.py`)** | 6 item | **6 Lolos (100%)** | Nol logging raw PII, chrome.storage aman |
| **TOTAL UJI OTOMATIS** | **142 item** | **142 Lolos (100.00%)** | **Semua Rangkaian Uji Lolos Sempurna** |
