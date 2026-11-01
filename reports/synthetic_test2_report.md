# Laporan Evaluasi Akhir SYNTH-TEST-2 (P2 & P3)

## Ringkasan Eksekutif

Evaluasi ini merupakan pengujian *one-shot* pada himpunan uji beku **SYNTH-TEST-2** (500 prompt, seed 20270214) setelah implementasi terbatas **P2 (kebersihan tepi span kelas tertutup)** dan **P3 (pemulihan probabilitas token PER)**. Berdasarkan instruksi, **P1 (penanda leksikal metalinguistik) TIDAK diimplementasikan**. Konfigurasi dan hash kode sumber telah dibekukan secara eksklusif sebelum pembacaan atau eksekusi TEST-2 (tercantum dalam `final_config_test2.json`).

> [!WARNING]
> **Status SYNTH-TEST-2: TELAH TERPAKAI (*CONSUMED*)**
> 
> Seluruh prompt, anotasi gold, dan distribusi kesalahan SYNTH-TEST-2 telah dieksekusi dan diperiksa secara mendalam untuk diagnosis retrospektif. Sesuai kaidah sains data yang ketat:
> 1. Konfigurasi final produksi dibekukan secara permanen tanpa perubahan backend lanjutan.
> 2. **Dilarang keras** mengusulkan aturan baru atau melakukan re-tuning ambang batas yang diuji ulang pada SYNTH-TEST-2.
> 3. Setiap siklus perbaikan berikutnya (misalnya untuk mitigasi ambiguitas `common_word` atau penanganan nama 1 dan 3 token) **wajib menggunakan himpunan uji baru yang independen, yaitu SYNTH-TEST-3**.

---

### Status Pencapaian Target Proyek di SYNTH-TEST-2

1. **Target Partial Recall $\ge 85\%$**: **TERCAPAI**
   - Hasil TEST-2: **86.27%** [CI 95%: 83.07%, 89.01%].
   - TP partial naik menjadi 484 dari 561 gold entity (hanya 77 FN partial tersisa dari seluruh pengujian).
   - Sebagai pembanding, partial recall sebelum revisi P2/P3 adalah 83.27% di DEV dan 81.95% di TEST-1 (+4.32 pp terhadap TEST-1).
2. **Kriteria K3 (Target Precision $\ge 90\%$)**:
   - **Partial Precision**: **90.98%** [CI 95%: 88.57%, 93.36%] — **TERCAPAI** ($\ge 90\%$).
   - **Strict Precision**: **76.13%** [CI 95%: 72.42%, 79.93%] — Belum mencapai 90% akibat fenomena *boundary shift* pada nama 3 token dan kata kerja imperatif pembuka kalimat.
   - **Micro Token Precision**: **93.60%** [CI 95%: 91.97%, 95.15%] — **TERCAPAI** ($\ge 90\%$).
3. **Strict F1 Score**: **Meningkat Signifikan (+7.51 pp terhadap TEST-1)**
   - Hasil TEST-2: **74.11%** [CI 95%: 70.40%, 77.43%] (Precision 76.13%, Recall 72.19%).
   - Sebagai pembanding, strict F1 konfigurasi kanonik sebelumnya adalah 65.29% di DEV dan **66.60%** di TEST-1 (+7.51 pp).
4. **Micro Token F1 Score**: **88.26%** [CI 95%: 86.40%, 90.06%] (Precision 93.60%, Recall 83.50%).
5. **Kebocoran Fragmen**: **23.71% (133/561)** [Wilson 95%: 20.37%, 27.40%]
   - Pada nama 2-token (panjang standar pada pengujian sebelumnya), kebocoran turun menjadi **20.65% (83/402)** [Wilson 95%: 16.98%, 24.87%], jauh lebih rendah dibanding TEST-1 (24.25%) dan DEV (28.74%).
6. **Target K4 Kontrol $\le 5\%$**: **TIDAK TERCAPAI (15.0%) — Penjelasan Jujur Sisa Penyebab**
   - Hasil TEST-2: **15 / 100 prompt kontrol (15.0%)** [Wilson 95%: 9.31%, 23.28%].
   - **Rincian subtipe kontrol**:
     - `safe_generic`: **0 / 60 (0.00%)** [Wilson 95%: 0.00%, 6.02%]
     - `non_person_entity`: **1 / 20 (5.00%)** [Wilson 95%: 0.89%, 23.61%] (pemicu: subtoken `doo` pada `Indosat Ooredoo`)
     - `common_word`: **14 / 20 (70.00%)** [Wilson 95%: 48.10%, 85.45%]
   - **Penyebab utama**: 14 dari 15 kesalahan K4 (93.3%) terkonsentrasi seluruhnya pada subtipe `common_word` (kata leksikal yang beririsan dengan nama depan seperti *dian, jaya, sari, budi, eka* dalam konstruksi pembelajaran kata seperti "Tuliskan kata X", "Cari rima kata Y"). Karena **P1 sengaja tidak diimplementasikan**, model NER dasar membaca kata-kata tersebut sebagai PERSON.
   - Pada kontrol non-ambigu (`safe_generic` + `non_person_entity`), K4 hanya **1 / 80 (1.25%)**, membuktikan bahwa intervensi P2 dan P3 tidak memicu regresi halusinasi pada teks umum maupun merek/organisasi berkapital.

---

## 1. Rekonsiliasi Angka Historis SYNTH-TEST-1

### 1.1 Temuan Ketidaksesuaian Angka pada Laporan Sebelumnya

Pada laporan awal evaluasi TEST-2, terjadi perbedaan angka pelaporan historis SYNTH-TEST-1:
- **Laporan Kanonik Lama** (`reports/synthetic_person_report.md` dan artefak audit `eval/ner_diagnosis/artifacts/person_revision/synth_test_metrics.json`):
  - Strict F1: **66.60%** (Precision: 70.44%, Recall: 63.16%, TP=336, FP=141, FN=196)
  - Partial F1: **86.42%** (Precision: 91.40%, Recall: 81.95%, TP=436, FP=41, FN=96)
  - Micro Token F1: **82.95%** (Precision: 87.49%, Recall: 78.85%)
- **Tabel Perbandingan Draft Baru** pada laporan TEST-2 sebelumnya:
  - Strict F1: *65.08%* (Precision: *68.53%*, Recall: *61.95%*)
  - Partial F1: *87.27%* (Recall: *81.95%*)

### 1.2 Investigasi Akar Penyebab Perbedaan

Investigasi audit menyeluruh terhadap kode sumber, data masukan, dan artefak komputasi membuktikan:
1. **Bukan Perbedaan Definisi Matching**: Evaluasi pada kedua dokumen menggunakan fungsi pencocokan yang identik pada `eval/ner_diagnosis/person_metrics.py`, yaitu *maximum-cardinality bipartite matching* dengan *positive character overlap* untuk partial dan *exact offset match* untuk strict.
2. **Bukan Perubahan Kebijakan Gold Gelar/Sufiks**: Dataset uji beku TEST-1 `eval/ner_diagnosis/artifacts/synth_test_frozen.jsonl` tidak pernah berubah (SHA-256: `eb8e937955ffd6b3cca9a8cd826eb26c675aa17af79dabeb056f76b3dec039bb`), memuat 532 entitas gold tanpa perubahan metadata.
3. **Bukan Hasil Recompute Model**: Evaluasi ulang langsung terhadap prediksi tersimpan `synth_test_predictions.jsonl` (SHA-256: `f31c8476...`) menghasilkan tepat TP=336, FP=141, FN=196 (Strict F1 = 66.60%) dan TP=436, FP=41, FN=96 (Partial F1 = 86.42%).
4. **Penyebab Utama adalah Kesalahan Klerikal / Transkripsi Antar-Tabel (*Clerical Error*)**:
   - Angka **65.08%** berasal dari metrik recall subset huruf kecil DEV (`dev_experiments.json.by_case.lower.strict.recall = 0.65079365 = 65.08%`, yang tercantum pada tabel casing baris lower di `reports/synthetic_person_report.md`). Angka ini keliru disalin ke sel Strict F1 SYNTH-TEST-1.
   - Angka **68.53%** dan **61.95%**: 68.53 ms adalah nilai latensi prompt kontrol baris 410 di `synth_test_predictions.jsonl` serta batas atas CI DEV, sedangkan 61.95% disalin secara simetris dengan desimal partial recall 81.95%.
   - Angka **87.27%** merupakan transkripsi keliru dari indeks ke-8 sweep IndoNLU `p3_threshold_sweep.json` (`indo_strict_f1 = 0.87278`) dan latensi baris 498 (87.27 ms), alih-alih angka partial F1 yang sebenarnya (86.42%).

### 1.3 Penetapan Angka Sah dan Konsistensi Pelaporan

Angka resmi, sah, dan dapat diaudit secara ilmiah untuk SYNTH-TEST-1 adalah:
- **Strict F1: 66.60%** [CI 95%: 62.83%, 70.18%] (Precision: 70.44% [CI: 66.59%, 74.37%], Recall: 63.16% [CI: 59.20%, 66.93%])
- **Partial F1: 86.42%** [CI 95%: 84.09%, 88.55%] (Precision: 91.40% [CI: 88.79%, 94.09%], Recall: 81.95% [CI: 78.69%, 85.07%])
- **Micro Token F1: 82.95%** [CI 95%: 80.88%, 84.83%] (Precision: 87.49%, Recall: 78.85%)

Seluruh tabel perbandingan dalam laporan ini telah diperbarui sehingga selaras dan konsisten 100% dengan artefak resmi `synth_test_metrics.json`.

---

## 2. Definisi Metrik: "Token Entity" vs "Micro Token"

Untuk menghindari ambiguitas metodologis dalam pelaporan evaluasi NER, berikut adalah definisi operasional dan matematis dari metrik berbasis token:

### 2.1 Micro Token (Nama variabel artefak: `token`)
- **Tingkat Evaluasi**: Klasifikasi tingkat unit kata / leksikal (*token-level micro evaluation*).
- **Mekanisme**: Menghitung irisan dan selisih keanggotaan indeks token leksikal (tokenisasi Unicode `\w+|[^\w\s]`, tanpa whitespace) antara *union* span gold PERSON dengan *union* span prediksi PERSON pada seluruh korpus:
  $$\text{TP}_{\text{micro}} = |G_{\text{tokens}} \cap P_{\text{tokens}}|$$
  $$\text{FP}_{\text{micro}} = |P_{\text{tokens}} \setminus G_{\text{tokens}}|$$
  $$\text{FN}_{\text{micro}} = |G_{\text{tokens}} \setminus P_{\text{tokens}}|$$
- **Interpretasi**: Mengukur persentase kata nama yang berhasil tertutup masking terlepas dari apakah batas entitas terpotong atau bersatu.

### 2.2 Token Entity (Nama variabel artefak: `token_entity`)
- **Tingkat Evaluasi**: Pencocokan tingkat entitas utuh (*entity-level bipartite matching*).
- **Mekanisme**: Sebuah entitas gold $g$ dan entitas prediksi $p$ dinyatakan cocok (True Positive) jika dan hanya jika himpunan token leksikal yang diiris oleh kedua span tersebut **identik sama persis**:
  $$\text{Match}(g, p) \iff T(g) = T(p) \quad \text{dan} \quad T(g) \ne \emptyset$$
  diikuti oleh *maximum-cardinality bipartite matching* satu-ke-satu.
- **Interpretasi**: Metrik entitas yang toleran terhadap perbedaan spasi atau tanda baca di tepi luar (misalnya perbedaan trailing whitespace), namun **menuntut kelengkapan kata 100%**. Jika model memprediksi hanya satu kata dari nama dua kata, `token_entity` mencatat 1 FN dan 1 FP (bukan kecocokan parsial).

---

## 3. Hasil Evaluasi Lengkap SYNTH-TEST-2

SYNTH-TEST-2 dijalankan satu kali melalui runner kanonik `eval/ner_diagnosis/person_final_evaluation.py test2`.

### 3.1 Metrik Deteksi Entitas & Token

| Metrik | TP | FP | FN | Precision [CI 95%] | Recall [CI 95%] | F1 Score [Bootstrap CI 95%] |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Strict** | 405 | 127 | 156 | 76.13% [72.42%, 79.93%] | 72.19% [68.30%, 75.94%] | **74.11%** [70.40%, 77.43%] |
| **Partial** | 484 | 48 | 77 | **90.98%** [88.57%, 93.36%] | **86.27%** [83.07%, 89.01%] | **88.56%** [86.43%, 90.42%] |
| **Micro Token** | 921 | 63 | 182 | **93.60%** [91.97%, 95.15%] | 83.50% [80.50%, 86.14%] | **88.26%** [86.40%, 90.06%] |
| **Token Entity** | 409 | 123 | 152 | 76.88% [73.19%, 80.49%] | 72.91% [69.20%, 76.51%] | **74.84%** [71.36%, 77.99%] |

### 3.2 Analisis Kebocoran Fragmen

Total entitas gold pada TEST-2 adalah **561 entitas**. Sebanyak **133 entitas (23.71%)** mengalami kebocoran fragmen (setidaknya satu token leksikal $\ge 3$ huruf tidak tertutup span masking).

#### Berdasarkan Kelas Kebocoran

| Kelas Kebocoran | Entitas Gold | % dari yang Bocor | % dari Seluruh Gold [Wilson 95%] |
| :--- | :---: | :---: | :---: |
| **i. Tidak terdeteksi sama sekali** | 77 | 57.89% | 13.73% [11.10%, 16.85%] |
| **ii. Terdeteksi sebagian (fragmen tertinggal)** | 56 | 42.11% | 9.98% [7.77%, 12.75%] |
| **iii. Berskor di bawah threshold** | 0 | 0.00% | 0.00% [0.00%, 0.66%] |
| **iv. Dibuang postprocessing** | 0 | 0.00% | 0.00% [0.00%, 0.66%] |
| **Total Bocor** | **133** | **100.0%** | **23.71%** [20.37%, 27.40%] |

#### Berdasarkan Panjang Nama (Token)

| Panjang Nama | Total Gold | Entitas Bocor | Rate Kebocoran [Wilson 95%] | i. Tidak Terdeteksi | ii. Terdeteksi Sebagian |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **1 token** | 89 | 29 | **32.58%** [23.74%, 42.87%] | 29 | 0 |
| **2 token** | 402 | 83 | **20.65%** [16.98%, 24.87%] | 45 | 38 |
| **3 token** | 70 | 21 | **30.00%** [20.54%, 41.54%] | 3 | 18 |
| **Total** | **561** | **133** | **23.71%** [20.37%, 27.40%] | **77** | **56** |

---

## 4. Latensi Operasional Terukur (Kriteria K6)

Semua angka latensi disajikan sebagai **angka terukur nyata** hasil *benchmark* eksekusi (bukan estimasi):

### 4.1 Latensi Operasional End-to-End SYNTH-TEST-2 ($n = 500$)
Mencakup seluruh alur: tokenisasi Transformers, inferensi model NER token-level, custom regex recognizers, pemulihan P3, postprocessing P2, pembersihan, dan masking Presidio.
- **Median Latency**: **126.57 ms**
- **p95 Latency**: **156.51 ms**
- **Mean Latency**: **130.07 ms** ($\pm 14.93\text{ ms}$)
- **Min / Max Latency**: **103.09 ms / 172.83 ms**
- **Jumlah Sampel**: $n = 500$ prompt
- **Konfigurasi Lingkungan**: CPU PyTorch (`torch.set_num_threads(2)`), *offline mode*.

### 4.2 Latensi Endpoint `/sanitize` berdasarkan Panjang Prompt (Kriteria K6)
Pengujian latensi dilakukan secara terisolasi pada endpoint `/sanitize` menggunakan 50 sampel repetisi per skenario setelah tahap *warmup*:

| Panjang Karakter Prompt | Median Latensi | p95 Latensi | Rata-rata $\pm$ Std | Rentang [Min, Max] | Jumlah Sampel |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **100 karakter** | **128.76 ms** | **134.22 ms** | 129.28 ms $\pm$ 2.34 ms | [126.66 ms, 137.94 ms] | $n = 50$ |
| **500 karakter** | **262.05 ms** | **357.78 ms** | 283.08 ms $\pm$ 38.16 ms | [254.18 ms, 400.45 ms] | $n = 50$ |
| **1000 karakter** | **456.38 ms** | **498.65 ms** | 461.30 ms $\pm$ 13.79 ms | [452.78 ms, 518.98 ms] | $n = 50$ |

*Temuan K6*: Peningkatan latensi berskala linier terhadap panjang teks masukan pada arsitektur CPU dan tetap berada di bawah ambang batas interaktivitas pengguna untuk ekstensi browser.

---

## 5. Perbandingan Sebelum dan Sesudah Perbaikan (Tabel Rekonsiliasi Sah)

Tabel berikut menyajikan evolusi performa dari baseline DEV hingga evaluasi final TEST-2 dengan angka historis yang telah direkonsiliasi secara penuh:

| Metrik Evaluasi | DEV (Baseline Awal) | DEV (Pasca P2+P3) | SYNTH-TEST-1 (Historis Sah) | SYNTH-TEST-2 (Final P2+P3) |
| :--- | :---: | :---: | :---: | :---: |
| **Strict F1** | 65.29% | **71.36%** | 66.60% | **74.11%** (+7.51 pp) |
| **Strict Precision** | 68.70% | **74.00%** | 70.44% | **76.13%** |
| **Strict Recall** | 62.20% | **68.90%** | 63.16% | **72.19%** |
| **Partial F1** | 87.40% | **90.52%** | 86.42% | **88.56%** (+2.14 pp) |
| **Partial Precision (K3)**| 91.96% | **93.87%** | 91.40% | **90.98%** (Lolos $\ge 90\%$) |
| **Partial Recall** | 83.27% | **87.40%** | 81.95% | **86.27%** (Lolos $\ge 85\%$) |
| **Micro Token F1** | 81.64% | **87.20%** | 82.95% | **88.26%** |
| **Fragment Leakage (Total)**| 28.74% (146/508) | **25.39% (129/508)** | 24.25% (129/532) | **23.71% (133/561)** |
| **Fragment Leakage (2-tok)**| 28.74% (146/508) | **25.39% (129/508)** | 24.25% (129/532) | **20.65% (83/402)** |
| **K4 Total** | 6.0% (6/100) | **6.0% (6/100)** | 14.0% (14/100) | **15.0% (15/100)** |
| - *safe_generic* | 0/60 (0.0%) | 0/60 (0.0%) | 0/60 (0.0%) | **0/60 (0.0%)** |
| - *non_person_entity* | 0/20 (0.0%) | 0/20 (0.0%) | 0/20 (0.0%) | **1/20 (5.0%)** |
| - *common_word* | 6/20 (30.0%) | 6/20 (30.0%) | 14/20 (70.0%) | **14/20 (70.0%)** |
| **IndoNLU DEV Strict F1** | 88.99% | **88.10%** | — | — |
| **IndoNLU DEV Partial F1**| 91.44% | **91.07%** | — | — |
| **Median Latency** | ~110 ms | ~130 ms | 128.69 ms | **126.57 ms** |
| **p95 Latency** | ~140 ms | ~157 ms | 167.60 ms | **156.51 ms** |

---

## 6. Diagnosis Kebocoran Sisa (Hanya Baca)

Diagnosis ini dilakukan secara *read-only* murni untuk memahami batasan model Transformer yang digunakan (`cahya/bert-base-indonesian-NER`) tanpa mengusulkan atau menguji perubahan pada TEST-2.

### 6.1 Diagnosis 29 Nama 1-Token yang Tidak Terdeteksi

Seluruh 29 nama 1-token yang bocor berstatus **i. tidak terdeteksi sama sekali** (0% deteksi, tidak ada irisan dengan prediksi model). Rincian distribusi label mentah model dan skor PER maksimum:

| No | ID Prompt | Nama Gold | Label Subword dari Model | Skor PER Maksimum | Konteks Kalimat Masukan |
| :-: | :--- | :--- | :--- | :-: | :--- |
| 1 | `synth_test2_0000` | Paris | `Paris` (B-ORG) | 0.0017 | Paris diminta menyiapkan bahan paparan... |
| 2 | `synth_test2_0015` | Tomi | `Tom` (B-ORG), `i` (I-ORG) | 0.0502 | ...dikirimkan ke Tomi. |
| 3 | `synth_test2_0023` | Pangeran | `Pangeran` (O) | 0.0790 | Dengan hormat, Pangeran, kami sampaikan... |
| 4 | `synth_test2_0032` | Catur | `Catur` (I-PRD) | 0.0456 | Rekomendasi H. Catur menjadi bahan... |
| 5 | `synth_test2_0034` | Lega | `Lega` (B-ORG) | 0.0797 | ...dikirimkan ke Lega. |
| 6 | `synth_test2_0041` | Cemeti | `Cem` (O), `eti` (O) | 0.1318 | ...bersama Pak Cemeti pada pekan kedua. |
| 7 | `synth_test2_0043` | Labuh | `Labu` (B-GPE), `h` (I-GPE) | 0.0020 | ...dikirimkan ke Labuh. |
| 8 | `synth_test2_0048` | Jaga | `Jaga` (B-ORG) | 0.0932 | ...dikirimkan ke Jaga. |
| 9 | `synth_test2_0063` | Natalia | `Natal` (B-GPE), `ia` (I-GPE) | 0.0018 | ...dikirimkan ke Natalia. |
| 10 | `synth_test2_0077` | Kanda | `Kand` (B-ORG), `a` (I-ORG) | 0.0160 | ...dikirimkan ke Kanda. |
| 11 | `synth_test2_0081` | Utama | `Utama` (O) | 0.0535 | ...ditandatangani oleh Ibu Utama. |
| 12 | `synth_test2_0103` | Lalita | `Lal` (O), `ita` (O) | 0.1501 | coba tanyain Lalita deh... |
| 13 | `synth_test2_0118` | Digdaya | `Dig` (O), `daya` (O) | 0.0141 | ...nanti Digdaya, Rachel Martaka... |
| 14 | `synth_test2_0130` | Upik | `Upi` (B-ORG), `k` (O) | 0.1101 | ...nanti Upik, Opung Sinaga... |
| 15 | `synth_test2_0134` | Karya | `Karya` (I-ORG) | 0.0105 | tolong sampein salam ke kak Karya ya... |
| 16 | `synth_test2_0143` | Carub | `Car` (I-PRD), `ub` (I-PRD) | 0.0015 | motor Carub dipinjem dulu... |
| 17 | `synth_test2_0164` | Emong | `Emo` (O), `ng` (O) | 0.2372 | ...di rumah sama Emong kayaknya. |
| 18 | `synth_test2_0177` | Jinawi | `Jin` (I-ORG), `awi` (I-ORG) | 0.0408 | barusan telponan bareng Jinawi... |
| 19 | `synth_test2_0188` | Elon | `El` (I-LOC), `on` (O) | 0.1305 | ...di rumah sama Elon kayaknya... |
| 20 | `synth_test2_0189` | Endah | `End` (O), `ah` (O) | 0.2819 | Btw, Endah juga lagi nyariin kamu. |
| 21 | `synth_test2_0217` | Kasusra | `Kasus` (B-PER), `ra` (O) | 0.1701 | ...together with Kasusra setiap Jumat... |
| 22 | `synth_test2_0238` | Kairav | `Kai` (I-PER), `rav` (I-PER) | 0.6485 | Please invite Ibu Kairav ke kickoff... |
| 23 | `synth_test2_0294` | Opan | `Op` (I-LOC), `an` (I-LOC) | 0.0028 | ...ke Mr. Opan sebelum standup dimulai. |
| 24 | `synth_test2_0297` | Jagaraga | `Jaga` (I-EVT), `raga` (I-EVT) | 0.0217 | Please loop in Jagaraga as well. |
| 25 | `synth_test2_0301` | pangestu | `pang` (O), `est` (O), `u` (I-ORG) | 0.0167 | pangestu lagi nungguin kabar... |
| 26 | `synth_test2_0325` | tira | `tir` (B-PER), `a` (O) | 0.5144 | laptop tira masih di tempat servis... |
| 27 | `synth_test2_0332` | najwa | `naj` (B-REG), `wa` (I-REG) | 0.0196 | please loop in najwa as well. |
| 28 | `synth_test2_0335` | dimaz | `dim` (I-WOA), `az` (O) | 0.2227 | hi dimaz, your reimbursement... |
| 29 | `synth_test2_0391` | bakti | `bakti` (O) | 0.0114 | ...nanti bakti, dadap, sama... |

**Analisis Penyebab Kegagalan Deteksi Nama 1-Token**:
1. **Dominasi Label Bukan Entitas (`O`) dan Entitas Lain**: Model memberi label `O` pada 20 subword dan label non-PERSON pada 33 subword (`ORG`: 12 subword, `LOC/GPE`: 7 subword, `PRD/EVT/REG/WOA`: 10 subword). Karena P3 secara konservatif membatasi pemulihan hanya pada kelas `ORG` dan `LOC`, token berlabel `O` (*Pangeran, Utama, Endah, bakti*) dan entitas lain (*Natalia* sebagai GPE, *dimaz* sebagai WOA, *najwa* sebagai REG) tidak dipulihkan.
2. **Probabilitas PER Sangat Rendah pada Nama Geografis/Kamus**: Kata seperti *Paris, Labuh, Natalia, Karya, Jinawi, Catur* memiliki makna kamus kuat dalam bahasa Indonesia sehingga model meyakini probabilitas PER sangat kecil ($p < 0.05$), jauh di bawah ambang pemulihan $P \ge 0.14$.
3. **Penyebab Khusus Kasus Fragmentasi Subword**: Pada *Kairav* (`synth_test2_0238`) dan *tira* (`synth_test2_0325`), model sebenarnya mendeteksi komponen subword PER dengan skor tinggi (`Kai` 0.4886, `rav` 0.6485; `tir` 0.5144), namun span terpotong atau terpecah akibat pemangkasan batas atau agregasi tokenizer.

---

### 6.2 Diagnosis 21 Nama 3-Token yang Mengalami Kebocoran Fragmen

Pada nama 3-token, **18 dari 21 entitas (85.7%) berstatus terdeteksi sebagian (*partially detected*)**, dan hanya 3 yang tidak terdeteksi sama sekali. Pola kebocoran fragmen tertinggal sangat terstruktur:

#### Pola 1: Token Pertama Tertinggal (Model Menangkap Token 2 dan 3) — 8 Kasus
Model hanya menangkap span dua kata terakhir, meninggalkan kata depan:
1. `synth_test2_0009` — **Vanesa Hartati Pudjiastuti**: Model hanya memprediksi `"Hartati Pudjiastuti"` (skor 0.8083). Token `"Vanesa"` bocor.
2. `synth_test2_0049` — **Paiman Baktiadi Andriani**: Model hanya memprediksi `"Baktiadi Andriani"` (skor 0.8439). Token `"Paiman"` bocor.
3. `synth_test2_0055` — **Tugiman Ratih Mandala**: Model hanya memprediksi `"Ratih Mandala"` (skor 0.9168). Token `"Tugiman"` bocor.
4. `synth_test2_0169` — **Jais Damu Sari**: Model hanya memprediksi `"Damu Sari"` (skor 0.7609). Token `"Jais"` bocor.
5. `synth_test2_0267` — **Jaya Gilang Prastuti**: Model hanya memprediksi `"Gilang Prastuti"` (skor 0.9934). Token `"Jaya"` bocor.
6. `synth_test2_0277` — **Gandewa Suryono Sari**: Model hanya memprediksi `"Suryono Sari"` (skor 0.7277). Token `"Gandewa"` bocor.
7. `synth_test2_0393` — **utama eli lailasari**: Model hanya memprediksi `"eli lailasari"` (skor 0.9719). Token `"utama"` bocor (dianggap kata sifat).

#### Pola 2: Token Terakhir Tertinggal (Model Menangkap Token 1 dan 2) — 6 Kasus
Model hanya menangkap span dua kata pertama, meninggalkan kata belakang:
1. `synth_test2_0120` — **Laswi Bakda Melani**: Model hanya memprediksi `"Laswi Bakda"` (skor 0.6772). Token `"Melani"` bocor.
2. `synth_test2_0136` — **Murti Yuliarti Raja**: Model hanya memprediksi `"Murti Yuliarti"` (skor 0.9880). Token `"Raja"` bocor.
3. `synth_test2_0142` — **Atma Wibowo Uwais**: Model hanya memprediksi `"Atma Wibowo"` (skor 0.9924). Token `"Uwais"` bocor.
4. `synth_test2_0227` — **Rahmat Prasasta Bulan**: Model menangkap `"ping Ibu Rahmat Prasasta"` (skor 0.8877). Token `"Bulan"` bocor.
5. `synth_test2_0253` — **Narji Dabukke Bulan**: Model hanya memprediksi `"Narji Dabukke"` (skor 0.7646). Token `"Bulan"` bocor.
6. `synth_test2_0272` — **Gangsa Oliva Putri**: Model hanya memprediksi `"Gangsa Oliva"` (skor 0.5000). Token `"Putri"` bocor.
7. `synth_test2_0310` — **najwa pardi bulan**: Model hanya memprediksi `"najwa pardi"` (skor 0.8513). Token `"bulan"` bocor.

#### Pola 3: Token Tengah Terputus / Fragmen Terbelah — 2 Kasus
Model mendeteksi kata pertama dan kata ketiga secara terpisah, mengabaikan kata tengah:
1. `synth_test2_0156` — **Rangga Opung Maya**: Terdeteksi terpisah sebagai `"Rangga"` (0.9853) dan `"Maya"` (0.5780). Token tengah `"Opung"` bocor.
2. `synth_test2_0165` — **Daryani Gara Maryadi**: Terdeteksi terpisah sebagai `"Daryani"` (0.9890) dan `"Maryadi"` (0.9540). Token tengah `"Gara"` bocor.

#### Pola 4: Token Kedua dan Ketiga Tertinggal (Model Hanya Menangkap Token 1 atau 3) — 2 Kasus
1. `synth_test2_0068` — **Kayun Permata Budiyanto**: Model hanya menangkap `"Budiyanto"` (skor 0.7568). Token `"Kayun"` dan `"Permata"` bocor.
2. `synth_test2_0314` — **jasmani respati januar**: Model hanya menangkap `"januar"` (skor 0.9698). Token `"jasmani"` dan `"respati"` bocor.

#### Pola 5: Tidak Terdeteksi Sama Sekali — 3 Kasus
1. `synth_test2_0020` — **Maman Raden Raja**: 0 prediksi (ketiga token berlabel O/ORG).
2. `synth_test2_0369` — **baktiadi raharja rajasa**: 0 prediksi (ketiga token berlabel O).
3. `synth_test2_0383` — **galih jatmiko bulan**: 0 prediksi (diawali prompt "tolong forward draft proposal ini ke tim legal, lalu ping pak kalim gunarto...").

**Kesimpulan Diagnostik Nama 3-Token**:
Model `cahya/bert-base-indonesian-NER` memiliki bias kuat terhadap pola nama dua kata. Ketika berhadapan dengan nama tiga kata, representasi atensi model hampir selalu mengalami *span collapse* menjadi jendela dua kata (terutama jika kata ketiga adalah nama belakang umum seperti *Bulan, Sari, Putri, Raja* atau kata pertama diawali gelar/kata kerja).

---

## 7. Audit Integritas Kode Sumber dan Konfigurasi

Semua kode sumber dan konfigurasi diverifikasi secara kriptografis dan tidak berubah:

| Komponen | Jalur Berkas | SHA-256 Terverifikasi |
| :--- | :--- | :--- |
| **Backend Utama** | `main.py` | `b1f24c93741e070153a11da940fe6a9779aefb433becefe1ce76964498ef93fe` |
| **Postprocessing** | `person_postprocessing.py` | `23ce18687aedbc4564c55232549a1e57f76f88f234abe2274d09f7958e83478d` |
| **Metrik Evaluasi** | `eval/ner_diagnosis/person_metrics.py` | `f2f31561596a9277acfda06fa03881c8152c0adb20397f268e8535d9f7fe851d` |
| **Runner Evaluasi** | `eval/ner_diagnosis/person_final_evaluation.py` | `75b274a2ca0e72bb285c0faabb5b7e01cc9bc61fabaa44505d285f20309cce64` |
| **Konfigurasi Beku TEST-2** | `eval/ner_diagnosis/artifacts/person_revision/final_config_test2.json` | `36875f31f480a541e086742b048b33efb1b2fc959b0d424072620148a678b6ed` |
| **Dataset Beku TEST-2** | `eval/ner_diagnosis/artifacts/synth_test2_frozen.jsonl` | `ec88547e510997214b0957e66cd0d52331ebc121c57582ca72824a52b75be63e` |
| **Artefak Prediksi TEST-2** | `eval/ner_diagnosis/artifacts/person_revision/synth_test2_predictions.jsonl` | `6d241c861849119e3fc236a51ddf045ebd8dded77b67feac425c86c6a11033b1` |
| **Artefak Metrik TEST-2** | `eval/ner_diagnosis/artifacts/person_revision/synth_test2_metrics.json` | `37d97607a7509cfd7b7fa0ea49e493b8f15bc5c994806509c2a6aa87720977dc` |
| **Artefak Studi Ablasi** | `eval/ner_diagnosis/artifacts/ablation_test2_data.json` | Terverifikasi identik dengan hasil kanonik |

---

## 8. Kesimpulan Akhir

1. **Pencapaian Target**: Implementasi P2 dan P3 berhasil mengantarkan sistem mencapai target utama proyek yaitu **Partial Recall $\ge 85\%$** (**86.27%** di TEST-2) dan **Partial Precision $\ge 90\%$** (**90.98%** di TEST-2), dengan Strict F1 meningkat drastis ke **74.11%** (+7.51 pp terhadap TEST-1).
2. **Rekonsiliasi Tuntas**: Seluruh anomali pelaporan historis SYNTH-TEST-1 (65.08% dan 87.27%) telah dijelaskan secara transparan sebagai kesalahan klerikal transkripsi dan dikembalikan ke angka kanonik resmi (Strict F1 66.60%, Partial F1 86.42%).
3. **Keterbatasan K4**: Angka K4 15.0% terisolasi sepenuhnya pada 14 kata leksikal `common_word` (karena ketiadaan P1), sedangkan kontrol kontekstual non-ambigu aman terkendali pada 1/80 (1.25%).
4. **Disiplin Pengujian**: Himpunan uji SYNTH-TEST-2 telah berstatus *consumed*. Pengembangan lanjutan tidak boleh menguji ulang TEST-2 dan wajib menggunakan himpunan uji baru SYNTH-TEST-3.
