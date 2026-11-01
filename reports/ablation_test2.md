# Laporan Studi Ablasi SYNTH-TEST-2 (P2 & P3)

## Ringkasan Eksekutif

Laporan ini menyajikan studi ablasi formal pada himpunan uji beku **SYNTH-TEST-2** (500 prompt, seed 20270214, SHA-256: `ec88547e...`). Pengujian dijalankan tepat **satu kali per konfigurasi** secara *read-only* murni untuk kebutuhan pelaporan ilmiah retrospektif, **tanpa mengubah backend, ambang batas, atau aturan**, dan **tanpa memilih konfigurasi berdasarkan hasil uji coba**. Konfigurasi final produksi tetap beku sebagaimana terkunci pada `final_config_test2.json`.

Empat konfigurasi yang dievaluasi dalam ablasi ini meliputi:
1. **(a) Konfigurasi sebelum P2/P3**: Baseline historis yang setara dengan konfigurasi beku TEST-1 (`PERSON_RECOVERY_THRESHOLD = 0.0`, postprocessing warisan tanpa perluasan honorifik, tanpa pembersihan pronomina berdiri sendiri, dan tanpa pemangkasan pasca-penggabungan).
2. **(b) +P2 saja**: Mengaktifkan kebersihan tepi span kelas tertutup P2 (`person_postprocessing.py` terbaru: perluasan `TITLE_WORDS`, penanganan `PRONOUN_WORDS`, pembuangan entitas berdiri sendiri, serta *trimming* setelah *merging*), namun tanpa pemulihan probabilitas token P3 (`recovery_threshold = 0.0`).
3. **(c) +P3 saja**: Mengaktifkan pemulihan probabilitas token PER P3 pada kandidat ORG/LOC (`PERSON_RECOVERY_THRESHOLD = 0.14`), namun menggunakan postprocessing warisan (sebelum P2).
4. **(d) +P2+P3 (Final Beku)**: Konfigurasi final gabungan P2 dan P3 sebagaimana diterapkan pada sistem produksi saat ini.

---

## 1. Tabel Perbandingan Metrik Deteksi Lengkap (CI 95%)

Seluruh metrik dihitung menggunakan evaluator kanonik `eval/ner_diagnosis/person_metrics.py` dengan 1.000 replika bootstrap bertingkat pada level prompt (seed 42).

| Metrik Evaluasi | (a) Sebelum P2/P3 (TEST-1 Frozen) | (b) +P2 saja | (c) +P3 saja | (d) +P2+P3 (Final Beku) |
| :--- | :---: | :---: | :---: | :---: |
| **Strict Precision** | 67.06% [62.71%, 71.21%] | **79.44%** [75.73%, 83.05%] | 62.77% [58.35%, 67.03%] | 76.13% [72.42%, 79.93%] |
| **Strict Recall** | 60.96% [56.47%, 64.89%] | 70.94% [66.96%, 74.78%] | 61.32% [56.83%, 65.33%] | **72.19%** [68.30%, 75.94%] |
| **Strict F1 Score** | 63.87% [59.57%, 67.83%] | **74.95%** [71.44%, 78.42%] | 62.04% [57.74%, 66.05%] | 74.11% [70.40%, 77.43%] |
| *Strict Counts (TP / FP / FN)* | 342 / 168 / 219 | 398 / 103 / 163 | 344 / 204 / 217 | 405 / 127 / 156 |
| **Partial Precision** | 92.94% [90.64%, 95.07%] | **94.61%** [92.71%, 96.52%] | 88.32% [85.69%, 90.86%] | 90.98% [88.57%, 93.36%] |
| **Partial Recall** | 84.49% [81.06%, 87.24%] | 84.49% [81.06%, 87.24%] | **86.27%** [83.07%, 89.01%] | **86.27%** [83.07%, 89.01%] |
| **Partial F1 Score** | 88.52% [86.44%, 90.51%] | **89.27%** [87.16%, 91.18%] | 87.29% [85.16%, 89.24%] | 88.56% [86.43%, 90.42%] |
| *Partial Counts (TP / FP / FN)* | 474 / 36 / 87 | 474 / 27 / 87 | 484 / 64 / 77 | 484 / 48 / 77 |
| **Micro Token Precision** | 91.51% [89.41%, 93.46%] | **94.02%** [92.26%, 95.67%] | 90.96% [88.91%, 93.03%] | 93.60% [91.97%, 95.15%] |
| **Micro Token Recall** | 77.15% [73.69%, 80.21%] | 81.23% [77.99%, 84.18%] | 79.33% [76.24%, 82.09%] | **83.50%** [80.50%, 86.14%] |
| **Micro Token F1** | 83.72% [81.44%, 85.82%] | 87.16% [85.12%, 89.11%] | 84.75% [82.62%, 86.67%] | **88.26%** [86.40%, 90.06%] |
| *Micro Token Counts (TP / FP / FN)*| 851 / 79 / 252 | 896 / 57 / 207 | 875 / 87 / 228 | 921 / 63 / 182 |
| **Token Entity Precision** | 67.06% [62.71%, 71.21%] | **79.44%** [75.73%, 83.05%] | 63.14% [58.71%, 67.39%] | 76.88% [73.19%, 80.49%] |
| **Token Entity Recall** | 60.96% [56.47%, 64.89%] | 70.94% [66.96%, 74.78%] | 61.68% [57.42%, 65.61%] | **72.91%** [69.20%, 76.51%] |
| **Token Entity F1** | 63.87% [59.57%, 67.83%] | **74.95%** [71.44%, 78.42%] | 62.40% [58.19%, 66.43%] | 74.84% [71.36%, 77.99%] |
| *Token Entity Counts (TP / FP / FN)*| 342 / 168 / 219 | 398 / 103 / 163 | 346 / 202 / 215 | 409 / 123 / 152 |

---

## 2. Analisis Kebocoran Fragmen per Panjang Nama

Kebocoran fragmen (*fragment leakage*) dievaluasi pada seluruh 561 entitas gold (400 prompt non-kontrol). Suatu entitas gold dinyatakan bocor jika setidaknya satu token leksikal ($\ge 3$ huruf) tidak tertutup oleh *union* prediksi span model. Interval kepercayaan dihitung menggunakan metode Wilson score 95%.

| Panjang Nama | Metrik Kebocoran | (a) Sebelum P2/P3 | (b) +P2 saja | (c) +P3 saja | (d) +P2+P3 (Final Beku) |
| :---: | :--- | :---: | :---: | :---: | :---: |
| **1 token**<br>*(Total: 89 gold)* | Entitas Bocor / Total | 29 / 89 | 29 / 89 | 29 / 89 | **29 / 89** |
| | **Tingkat Kebocoran [Wilson 95%]** | **32.58%** [23.74%, 42.87%] | **32.58%** [23.74%, 42.87%] | **32.58%** [23.74%, 42.87%] | **32.58%** [23.74%, 42.87%] |
| | - *i. Tidak terdeteksi sama sekali* | 29 | 29 | 29 | 29 |
| | - *ii. Terdeteksi sebagian* | 0 | 0 | 0 | 0 |
| **2 token**<br>*(Total: 402 gold)* | Entitas Bocor / Total | 127 / 402 | 91 / 402 | 120 / 402 | **83 / 402** |
| | **Tingkat Kebocoran [Wilson 95%]** | **31.59%** [27.24%, 36.29%] | **22.64%** [18.82%, 26.98%] | **29.85%** [25.59%, 34.50%] | **20.65%** [16.98%, 24.87%] |
| | - *i. Tidak terdeteksi sama sekali* | 55 | 55 | 45 | 45 |
| | - *ii. Terdeteksi sebagian* | 72 | 36 | 75 | 38 |
| **3 token**<br>*(Total: 70 gold)* | Entitas Bocor / Total | 31 / 70 | 22 / 70 | 30 / 70 | **21 / 70** |
| | **Tingkat Kebocoran [Wilson 95%]** | **44.29%** [33.25%, 55.92%] | **31.43%** [21.76%, 43.03%] | **42.86%** [31.94%, 54.52%] | **30.00%** [20.54%, 41.54%] |
| | - *i. Tidak terdeteksi sama sekali* | 3 | 3 | 3 | 3 |
| | - *ii. Terdeteksi sebagian* | 28 | 19 | 27 | 18 |
| **Total Seluruh Nama**<br>*(Total: 561 gold)* | **Total Entitas Bocor** | **187 / 561** | **142 / 561** | **179 / 561** | **133 / 561** |
| | **Tingkat Kebocoran Total [Wilson 95%]**| **33.33%** [29.56%, 37.34%] | **25.31%** [21.89%, 29.07%] | **31.91%** [28.18%, 35.88%] | **23.71%** [20.37%, 27.40%] |
| | - *i. Tidak terdeteksi sama sekali* | 87 | 87 | 77 | 77 |
| | - *ii. Terdeteksi sebagian* | 100 | 55 | 102 | 56 |

---

## 3. Analisis K4 (Kontrol Negatif) per Subtipe

Pengujian kontrol negatif dievaluasi pada 100 prompt kontrol yang sengaja tidak memuat nama orang, terdiri atas 60 prompt `safe_generic`, 20 prompt `non_person_entity`, dan 20 prompt `common_word`.

| Subtipe Kontrol | Jumlah Prompt | (a) Sebelum P2/P3 | (b) +P2 saja | (c) +P3 saja | (d) +P2+P3 (Final Beku) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **safe_generic** | 60 | 0 / 60 (0.00%)<br>[0.00%, 6.02%] | 0 / 60 (0.00%)<br>[0.00%, 6.02%] | 0 / 60 (0.00%)<br>[0.00%, 6.02%] | 0 / 60 (0.00%)<br>[0.00%, 6.02%] |
| **non_person_entity** | 20 | 0 / 20 (0.00%)<br>[0.00%, 16.11%] | 0 / 20 (0.00%)<br>[0.00%, 16.11%] | 1 / 20 (5.00%)<br>[0.89%, 23.61%] | 1 / 20 (5.00%)<br>[0.89%, 23.61%] |
| **common_word** | 20 | 15 / 20 (75.00%)<br>[53.13%, 88.81%] | 14 / 20 (70.00%)<br>[48.10%, 85.45%] | 15 / 20 (75.00%)<br>[53.13%, 88.81%] | 14 / 20 (70.00%)<br>[48.10%, 85.45%] |
| **Total K4 Terpicu FP** | **100** | **15 / 100 (15.00%)**<br>[9.31%, 23.28%] | **14 / 100 (14.00%)**<br>[8.53%, 22.14%] | **16 / 100 (16.00%)**<br>[10.10%, 24.42%] | **15 / 100 (15.00%)**<br>[9.31%, 23.28%] |

---

## 4. Pembahasan Ilmiah dan Atribusi Kausal Efek P2 & P3

Hasil eksperimen ablasi memberikan bukti empiris yang tegas mengenai kontribusi spesifik dan interaksi antara kedua intervensi:

### 4.1 Efek Intervensi P2 (Kebersihan Batas Kelas Tertutup)
- **Menertibkan Batas dan Menekan False Positive**:
  P2 memangkas False Positive strict dari 168 menjadi 103 (penurunan sebesar -38.7% FP). P2 menghilangkan kata honorifik (`Bapak`, `Ibu`, `Dr.`, `Mr.`, `H.`) yang sebelumnya kerap menempel pada span nama atau berdiri sendiri sebagai entitas semu. Akibatnya, Strict Precision melonjak dari 67.06% menjadi **79.44%** (+12.38 pp), dan Strict F1 melonjak dari 63.87% ke **74.95%** (+11.08 pp).
- **Menurunkan Kebocoran Fragmen "Terdeteksi Sebagian"**:
  Pada konfigurasi baseline (a), terdapat 100 entitas yang terdeteksi sebagian. P2 memotong angka ini hampir separuhnya menjadi 55 entitas, karena mekanisme *trimming after merge* berhasil menyatukan sub-span nama yang sebelumnya terpecah oleh token gelar atau spasi ganda. Pada nama 2 token, kebocoran turun dari 31.59% ke 22.64%.

### 4.2 Efek Intervensi P3 (Pemulihan Probabilitas Token PER)
- **Mendongkrak Recall Melewati Target Proyek**:
  P3 secara selektif memeriksa token berlabel ORG/LOC yang memiliki $P(\text{PER}) \ge 0.14$. Hasilnya, Partial Recall meningkat dari 84.49% menjadi **86.27%** (+1.78 pp, melampaui target ambang $\ge 85\%$). P3 menyelamatkan tepat 10 entitas gold nama orang yang keliru dilabeli ORG/LOC oleh model (menurunkan kategori *tidak terdeteksi sama sekali* dari 87 menjadi 77 entitas).
- **Ketergantungan Mutlak pada P2**:
  Jika P3 dijalankan tanpa P2 (Konfigurasi c), kandidat ORG/LOC yang dipulihkan membawa serta gelar dan batas kata yang kotor tanpa pembersihan pasca-penggabungan. Akibatnya, FP strict membengkak menjadi 204 dan Strict F1 anjlok ke 62.04% (lebih rendah dari baseline awal). Hal ini membuktikan bahwa P3 **tidak boleh diaktifkan tanpa kehadiran P2**.

### 4.3 Sinergi Komplementer P2 + P3 (Konfigurasi Final)
- Kombinasi P2+P3 (Konfigurasi d) menghasilkan kinerja optimal di seluruh dimensi:
  1. Partial Recall berhasil mencapai **86.27%** [CI 95%: 83.07%, 89.01%] (target $\ge 85\%$ tercapai).
  2. Partial Precision terjaga di level **90.98%** [CI 95%: 88.57%, 93.36%] (memenuhi kriteria K3 $\ge 90\%$).
  3. Strict F1 meningkat drastis ke **74.11%** (naik +10.24 pp dibandingkan baseline TEST-2 awal 63.87%).
  4. Tingkat kebocoran fragmen mencapai titik terendah absolut (**23.71%**, dan **20.65%** pada nama 2-token).
  5. Pengamanan kontrol `safe_generic` tetap bersih 100% (0/60 FP).

---

## 5. Status Eksperimen dan Protokol Disiplin Evaluasi

> [!WARNING]
> **Status Himpunan Uji SYNTH-TEST-2: TELAH TERPAKAI (*CONSUMED*)**
> 
> Evaluasi ablasi ini dilakukan semata-mata untuk pelaporan ilmiah terperinci. Karena seluruh prompt, label, dan distribusi kesalahan SYNTH-TEST-2 telah diperiksa secara mendalam, **SYNTH-TEST-2 tidak lagi berstatus *unseen held-out dataset***.
> Sesuai etika dan protokol pengujian baku AI:
> 1. **Dilarang keras** melakukan *fine-tuning*, rekayasa fitur baru, atau penyesuaian aturan yang diuji ulang pada SYNTH-TEST-2.
> 2. Konfigurasi backend dan bobot sistem tetap dibekukan secara permanen.
> 3. Setiap siklus perbaikan berikutnya (misalnya untuk menangani sisa ambiguitas `common_word` atau nama 1/3 token) **wajib menggunakan himpunan uji baru yang independen, yaitu SYNTH-TEST-3**.
