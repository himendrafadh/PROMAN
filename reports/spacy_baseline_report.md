# Laporan Evaluasi Baseline spaCy (`xx_ent_wiki_sm`)

> [!IMPORTANT]
> **Label Pengujian**: Baseline pembanding, bukan evaluasi model v7, tanpa tuning.
> Pengujian ini dilakukan untuk melengkapi komparasi arsitektural antara model multilingual umum bawaan Presidio (`xx_ent_wiki_sm`) melawan pipeline utama IndoBERT ONNX v7 pada 5 himpunan data evaluasi sintetis.

---

## 1. Ringkasan Metrik Komparatif

Pengujian dijalankan secara *post-hoc* tanpa *tuning* parameter pada 5 himpunan data uji sintetis:
1. `SYNTH-DEV` (500 prompt, 508 gold PERSON)
2. `SYNTH-TEST-2` (500 prompt, 561 gold PERSON)
3. `SYNTH-TEST-3` (500 prompt, 492 gold PERSON)
4. `LONG-TEST` (100 prompt, 251 gold PERSON)
5. `LONG-TEST-2` (100 prompt, 198 gold PERSON)

Seluruh interval kepercayaan (CI) menggunakan **Wilson Score 95%**.

| Himpunan Data | Model NER | K2 Partial Recall [Wilson 95%] | K2 Strict Recall [Wilson 95%] | K3 Partial Precision [Wilson 95%] | K3 Strict Precision [Wilson 95%] | K1 Kebocoran Nama [Wilson 95%] | Median Latensi (ms) |
|---|---|---|---|---|---|---|---|
| **SYNTH-DEV** | **spaCy xx_ent_wiki_sm** | **71.26%** [67.18%, 75.02%] | **57.87%** [53.54%, 62.09%] | **55.27%** [51.44%, 59.03%] | **44.89%** [41.12%, 48.71%] | **24.21%** (123/508) [20.69%, 28.12%] | **4.00 ms** |
| *(pembanding)* | *IndoBERT v7* | *87.99%* | *78.54%* | *94.88%* | *84.68%* | *7.48%* (38/508) | *28.00 ms* |
| **SYNTH-TEST-2** | **spaCy xx_ent_wiki_sm** | **67.56%** [63.58%, 71.30%] | **54.37%** [50.23%, 58.45%] | **50.20%** [46.64%, 53.76%] | **40.40%** [36.95%, 43.94%] | **26.02%** (146/561) [22.57%, 29.81%] | **3.95 ms** |
| *(pembanding)* | *IndoBERT v7* | *86.45%* [83.37%, 89.04%] | *76.83%* | *93.99%* | *83.53%* | *18.36%* (103/561) | *28.56 ms* |
| **SYNTH-TEST-3** | **spaCy xx_ent_wiki_sm** | **72.15%** [68.03%, 75.93%] | **47.56%** [43.18%, 51.98%] | **35.39%** [32.50%, 38.40%] | **23.33%** [20.82%, 26.05%] | **26.02%** (128/492) [22.34%, 30.07%] | **4.82 ms** |
| *(pembanding)* | *IndoBERT v7* | *94.11%* [91.66%, 95.86%] | *82.52%* | *93.33%* | *89.87%* | *6.30%* (31/492) | *35.41 ms* |
| **LONG-TEST** | **spaCy xx_ent_wiki_sm** | **69.72%** [63.77%, 75.07%] | **56.97%** [50.79%, 62.95%] | **5.23%** [4.52%, 6.04%] | **4.27%** [3.64%, 5.01%] | **26.29%** (66/251) [21.24%, 32.07%] | **45.57 ms** |
| *(pembanding)* | *IndoBERT v7* | *87.65%* [83.00%, 91.16%] | *75.70%* | *47.93%* | *41.39%* | *17.53%* (44/251) | *486.51 ms* |
| **LONG-TEST-2** | **spaCy xx_ent_wiki_sm** | **88.89%** [83.75%, 92.55%] | **88.38%** [83.17%, 92.13%] | **9.74%** [8.46%, 11.19%] | **9.68%** [8.41%, 11.13%] | **6.06%** (12/198) [3.50%, 10.29%] | **37.62 ms** |
| *(pembanding)* | *IndoBERT v7* | *95.96%* [92.23%, 97.94%] | *95.96%* | *98.96%* | *98.96%* | *4.04%* (8/198) | *462.10 ms* |

---

## 2. Analisis Temuan

1. **Recall (K2)**:
   - Model `xx_ent_wiki_sm` menghasilkan recall parsial berkisar **67.56% s.d. 72.15%** pada set prompt pendek (`SYNTH-DEV`, `SYNTH-TEST-2`, `SYNTH-TEST-3`). Nilai ini tertinggal **15% - 22%** di bawah pipeline IndoBERT v7 (86.45% - 94.11%).
   - Pada batas ketat (*strict boundaries*), kelemahan spaCy semakin terlihat: Strict Recall berada di kisaran **47.56% - 57.87%**, karena model sering kali menyertakan kata sapaan atau memotong token nama.

2. **Precision (K3) dan False Positives**:
   - Presisi spaCy pada prompt pendek sangat rendah (**35.39% - 55.27%**).
   - Pada dokumen panjang (`LONG-TEST` dan `LONG-TEST-2`), presisi spaCy anjlok drastis ke **5.23%** (3,172 False Positive) dan **9.74%** (1,631 False Positive). Penyebab utamanya adalah `xx_ent_wiki_sm` menandai kata-kata umum, kata kerja, dan istilah teknis sebagai PERSON ketika muncul di dalam teks panjang.

3. **Kebocoran Nama (K1)**:
   - Tingkat kebocoran nama spaCy berada stabil di kisaran **24% - 26%** pada prompt pendek (sekitar 1 dari setiap 4 nama lolos tanpa tersamarkan).
   - Sebagai perbandingan, IndoBERT v7 berhasil menekan kebocoran hingga **6.30%** di SYNTH-TEST-3 dan **4.04%** di LONG-TEST-2.

4. **Latensi**:
   - Satu-satunya keunggulan `xx_ent_wiki_sm` adalah latensi yang sangat rendah: median **~4 ms** pada prompt pendek dan **~40 ms** pada prompt panjang, berkat arsitektur berbasis aturan / CNN ringan tanpa dependensi transformer tebal.

5. **Kesimpulan Desain**:
   - Hasil pengujian kuantitatif ini membuktikan validitas keputusan arsitektur pada Proyek II: **model multilingual bawaan Presidio (`xx_ent_wiki_sm`) tidak memadai untuk deteksi nama Indonesia di lingkungan produksi privasi tinggi**, baik dari sisi recall (kebocoran tinggi) maupun presisi (over-masking ekstrem pada prompt panjang). Pipeline IndoBERT ONNX yang disesuaikan merupakan kebutuhan mutlak.
