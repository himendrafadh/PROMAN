# Diagnosis Presisi Partial PERSON pada LONG-TEST v7 (47.93%)

**Tanggal**: 3 November 2026  
**Status**: Analisis diagnostik post-hoc (read-only, tanpa tuning, tanpa modifikasi kode/konfigurasi)  
**Dataset**: `eval/ner_diagnosis/artifacts/long_test_100_prompts.jsonl` (100 prompt panjang, 251 gold PERSON)  
**Hasil Prediksi Tersimpan**: [`reports/long_test_v7_predictions.jsonl`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/long_test_v7_predictions.jsonl)  
**Tujuan**: Mengurai akar penyebab rendahnya presisi partial PERSON (47.93%) pada `LONG-TEST` v7, memverifikasi hipotesis duplikasi segmentasi, mengklasifikasikan seluruh 239 False Positive (FP), dan menghitung presisi diagnostik tanpa mengubah angka resmi laporan.

---

## 1. Ringkasan Eksekutif & Reproduksi

Pada evaluasi post-hoc pipeline v7 terhadap dataset uji panjang `LONG-TEST` (sebagaimana tercatat pada [`v7_posthoc_test2_longtest_results.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/person_revision/v7_posthoc_test2_longtest_results.json#L87-L91) dan [`reports/person_expansion.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/person_expansion.md#L236-L251)), presisi partial entitas PERSON berada pada angka **47.93%**. Angka ini jauh lebih rendah dibandingkan presisi pada `SYNTH-TEST-2` (93.99%).

Untuk memahami penyebab penurunan presisi tersebut, pipeline v7 dijalankan ulang secara read-only pada 100 prompt `LONG-TEST`. Hasil prediksi lengkap disimpan pada [`reports/long_test_v7_predictions.jsonl`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/long_test_v7_predictions.jsonl).

### 1.1 Hasil Verifikasi Metrik

Evaluasi menggunakan pustaka evaluasi standar [`person_metrics.py`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/person_metrics.py) menghasilkan angka yang **100% identik** dengan artefak beku:

| Metrik Evaluasi | True Positive (TP) | False Positive (FP) | False Negative (FN) | Nilai Terukur | Keterangan |
|---|:---:|:---:|:---:|:---:|---|
| **Partial PERSON** | **220** | **239** | **31** | **47.93% Precision** / **87.65% Recall** / **61.97% F1** | Sesuai artefak v7 resmi (220 / 459 = 47.9303%) |
| **Strict PERSON** | 190 | 269 | 61 | 41.39% Precision / 75.70% Recall / 53.52% F1 | Sesuai artefak v7 resmi (190 / 459 = 41.3943%) |
| **Gold PERSON** | - | - | - | **251 entitas** (220 TP + 31 FN) | 100 prompt (panjang 1.000–3.487 karakter) |
| **Total Prediksi** | - | - | - | **459 entitas PERSON** | 220 TP + 239 FP |

### 1.2 Cara Reproduksi Mandiri

Jalankan perintah berikut dari direktori root repositori:

```bash
.venv/bin/python3 -c "
import json
from person_metrics import evaluate
records = [json.loads(l) for l in open('reports/long_test_v7_predictions.jsonl')]
eval_records = [{'gold_person': [{'entity_type': 'PERSON', 'start': g['start'], 'end': g['end']} for g in r['gold_entities']], 'pred_all': r['pred_all']} for r in records]
m = evaluate(eval_records)
print(f'Partial: TP={m[\"partial\"][\"tp\"]}, FP={m[\"partial\"][\"fp\"]}, FN={m[\"partial\"][\"fn\"]}, P={m[\"partial\"][\"precision\"]*100:.2f}%, R={m[\"partial\"][\"recall\"]*100:.2f}%')
"
```

---

## 2. Taksonomi dan Distribusi 239 False Positive (FP)

Seluruh 239 kemunculan False Positive (FP) pada pencocokan partial dianalisis dan diklasifikasikan ke dalam 5 kategori:

1. **(a) Nama sungguhan yang tidak ada di ground truth (anotasi tidak lengkap)**: Entitas nama orang riil yang ada di dalam teks prompt namun luput dianotasi pada berkas gold.
2. **(b) Organisasi / lokasi / produk / peran teknis yang salah dianggap nama**: Nama institusi, merek, sistem, atau perangkat lunak yang disalahartikan sebagai PERSON.
3. **(c) Kata kamus umum (`common_word`)**: Kata kosakata umum bahasa Indonesia (terdaftar di KBBI) yang juga lazim dipakai sebagai nama diri orang, dan muncul dalam konteks semantik/leksikal umum.
4. **(d) Fragmen potongan dari nama yang benar**: Pecahan atau irisan bagian dari entitas nama yang sah, termasuk gelar atau fragmen tambahan yang terpisah akibat tokenisasi atau pemotongan.
5. **(e) Lainnya (artefak pemotongan ujung teks sintetik)**: Token buntut (*trailing token*) yang terpotong di tengah kata pada akhir prompt akibat batas panjang karakter generator sintetik.

### Tabel Distribusi Klasifikasi False Positive

| Kategori | Deskripsi | Jumlah FP | Persentase | Rincian Entitas / Token |
|---|---|:---:|:---:|---|
| **(c) Kata kamus umum (`common_word`)** | Kata kosakata baku KBBI yang ambigu/polisemi dengan nama diri | **232** | **97.07%** | `fajar` (49), `rizki` (49), `eka` (43), `wulan` (39), `jaya` (32), `indah` (9), `sandi` (9), `budi` (2) |
| **(e) Lainnya (artefak pemotongan ujung prompt)** | Token terpotong di tengah kata (*hard truncation*) pada akhir teks prompt sintetik | **5** | **2.09%** | `de` (PID 30), `s` (PID 35), `deploy apli` (PID 48), `la` (PID 54), `jel` (PID 60) |
| **(b) Organisasi / sistem / produk** | Nama modul teknis sistem organisasi | **1** | **0.42%** | `admin` (PID 99, pada konteks `dashboard admin`) |
| **(d) Fragmen potongan dari nama yang benar** | Potongan gelar/prefiks nama yang terpisah dari entitas nama gold | **1** | **0.42%** | `cc H` (PID 86, prefiks gelar 'H.' (Haji) terpotong sebelum gold `Lulut Suwarno`) |
| **(a) Nama sungguhan tak berlabel di gold** | Nama orang lengkap yang luput dari anotasi dataset | **0** | **0.00%** | Tidak ditemukan nama orang lengkap yang terlewat dalam anotasi gold *(lihat catatan)* |
| **Total** | **Seluruh False Positive Partial v7** | **239** | **100.00%** | Dominan 97.07% disebabkan oleh leksikon kata kamus umum |

> [!NOTE]
> **Catatan Kategori (a) vs (d)**:  
> Pada kasus PID 86 (`Mohon cc H. Lulut Suwarno saat mengirim email`), gold hanya menandai `Lulut Suwarno` (start 1007, end 1020). Model mendeteksi dua span terpisah: `cc H` [1001:1005] dan `Lulut Suwarno` [1007:1020]. `Lulut Suwarno` cocok sebagai True Positive. Span `cc H` menjadi False Positive. Jika `cc H` dipandang sebagai bagian gelar nama yang tidak tercakup dalam gold (anotasi nama tidak lengkap), maka Kategori (a) berjumlah **1** (0.42%) dan Kategori (d) berjumlah **0**. Dalam kedua skenario klasifikasi, kesimpulan diagnostik utama tidak berubah.

---

## 3. Pemeriksaan Khusus: Overlap Segmentasi 500 Karakter

Salah satu hipotesis awal mengenai rendahnya presisi pada prompt panjang adalah: *apakah segmentasi kalimat 500 karakter dengan overlap 1 kalimat pada prompt panjang (`prompt_segmentation.py`) menghasilkan deteksi ganda yang dihitung dua kali pada evaluasi?*

Untuk menjawab hipotesis ini secara objektif, dilakukan audit pelacakan terhadap 100 prompt `LONG-TEST`:

### 3.1 Alur Pemrosesan Segmentasi
1. Teks prompt panjang dipotong oleh `create_overlapping_segments(text, max_segment_size=500)` menjadi segmen-segmen dengan jendela maksimal 500 karakter dan *overlap* sejauh 1 kalimat pada perbatasan segmen.
2. Dari 100 prompt `LONG-TEST`, terbentuk total **541 segmen**.
3. Inferensi batched NER Presidio dijalankan pada ke-541 segmen tersebut dan menghasilkan total **895 kandidat mentah** sebelum deduplikasi.
4. Pada wilayah irisan kalimat *overlap* antara segmen $k$ dan segmen $k+1$, model mendeteksi tepat **75 kandidat duplikat/tumpang-tindih**.
5. Seluruh kandidat mentah kemudian dialirkan ke `deduplicate_overlapping_results()` dan penggabungan span adjacent pada `postprocess_person_results()`.

### 3.2 Hasil Audit Pasca-Deduplikasi
- **Jumlah span identik dalam `pred_all`**: **0** (tidak ada dua span prediksi dengan `start` dan `end` yang sama).
- **Jumlah span bertumpuk dalam `pred_all`**: **0** (tidak ada pasangan prediksi yang saling tumpang-tindih).
- **Jumlah entitas prediksi akhir**: Tepat **459 entitas PERSON** (220 TP + 239 FP).

> [!IMPORTANT]
> **Kesimpulan Overlap Segmentasi**:  
> Seluruh 75 kandidat yang muncul di area overlap 1 kalimat **berhasil digabungkan/dibersihkan secara sempurna** oleh fungsi `deduplicate_overlapping_results()`. Tidak ada satu pun deteksi ganda akibat segmentasi yang lolos ke hasil akhir maupun terhitung ganda pada metrik FP.  
> **Kontribusi duplikasi segmentasi terhadap 239 FP adalah 0 (0.00%)**.

---

## 4. Sampel Kasus Sintetis per Kategori

Berikut adalah contoh kontekstual dari data sintetis untuk setiap kategori kesalahan (hanya memuat data sintetis, tanpa data pribadi riil).

### 4.1 Kategori (c): Kata Kamus Umum (`common_word`) — 10 Contoh Representatif

Kata-kata ini berasal dari kalimat kontrol K4 yang dimasukkan secara berulang sebagai kalimat pengisi (*filler*) saat pembentukan prompt panjang sintetik:

1. **`fajar`** (PID 1, Skor: 0.9850, Offset [1749:1754])  
   *Konteks*: `"... tim support aplikasi hr? Apa perbedaan fajar dan rizki? Bagaimana cara mengirim data pelanggan ..."`
2. **`rizki`** (PID 1, Skor: 0.9924, Offset [1759:1764])  
   *Konteks*: `"... tim support aplikasi hr? Apa perbedaan fajar dan rizki? Bagaimana cara mengirim data pelanggan ..."`
3. **`eka`** (PID 1, Skor: 0.9325, Offset [1217:1220])  
   *Konteks*: `"... Azure minggu depan? apa perbedaan indah dan eka? apa sinonim dari kata wulan? Bagaimana cara ..."`
4. **`wulan`** (PID 1, Skor: 0.9123, Offset [668:673])  
   *Konteks*: `"... keuntungan menggunakan Gojek? Bagaimana penggunaan wulan yang benar? Apa status maintenance ..."`
5. **`jaya`** (PID 4, Skor: 0.7972, Offset [472:476])  
   *Konteks*: `"... bagaimana cara membuat indah? di mana saya bisa menemukan jaya? Kapan batch processing berikutnya ..."`
6. **`indah`** (PID 4, Skor: 0.8396, Offset [296:301])  
   *Konteks*: `"... tim support aplikasi hr? apa perbedaan indah dan eka? Apakah Gojek menyediakan API pembayaran? ..."`
7. **`sandi`** (PID 21, Skor: 0.7948, Offset [2758:2763])  
   *Konteks*: `"... database produksi gagal? bagaimana prosedur penggantian kata sandi di aplikasi HR? Tolong ..."`  
   *(Catatan: model menandai "sandi" dari frasa majemuk "kata sandi" / password).*
8. **`budi`** (PID 3, Skor: 0.9944, Offset [2072:2076])  
   *Konteks*: `"... bagaimana cara mereset password di portal internal? Apakah budi termasuk kata baku? tolong buatkan ..."`  
   *(Catatan: model menandai "budi" dari pertanyaan leksikal "budi pekerti / budi").*
9. **`fajar`** (PID 3, Skor: 0.9898, Offset [933:938])  
   *Konteks*: `"... apakah telkom indonesia tersedia di Jakarta? Apa perbedaan fajar dan rizki? mohon periksa data ..."`
10. **`wulan`** (PID 1, Skor: 0.8323, Offset [3069:3074])  
    *Konteks*: `"... apa langkah-langkah verifikasi berkas pengajuan? Bagaimana penggunaan wulan yang benar? Apa sinonim ..."`

### 4.2 Kategori (e): Artefak Pemotongan Ujung Prompt (*Trailing Truncation*) — Seluruh 5 Kasus

Generator prompt panjang sintetik memotong teks secara kaku pada panjang target tertentu (`target_len`), sehingga kalimat terakhir terpotong di tengah kata (*truncated subword*). Token buntut tanpa penutup kalimat ini membingungkan subword tokenizer model NER:

1. **`de`** (PID 30, Skor: 0.5103, Offset [2596:2598], Panjang prompt: 2598)  
   *Konteks*: `"... Microsoft Azure minggu depan? tolong buatkan contoh kalimat de"`  
   *(Terpotong persis pada akhir prompt; potongan dari kata "dengan").*
2. **`s`** (PID 35, Skor: 0.8253, Offset [1030:1031], Panjang prompt: 1031)  
   *Konteks*: `"... rekomendasi untuk optimasi query di aplikasi HR? di mana s"`  
   *(Terpotong persis pada akhir prompt; potongan dari kata "saya").*
3. **`deploy apli`** (PID 48, Skor: 0.5000, Offset [2383:2394], Panjang prompt: 2394)  
   *Konteks*: `"... menghubungi tim support aplikasi hr? Bagaimana cara deploy apli"`  
   *(Terpotong persis pada akhir prompt; potongan dari frasa "deploy aplikasi").*
4. **`la`** (PID 54, Skor: 0.7179, Offset [3133:3135], Panjang prompt: 3135)  
   *Konteks*: `"... status maintenance Microsoft Azure minggu depan? apa la"`  
   *(Terpotong persis pada akhir prompt; potongan dari frasa "apa langkah-langkah").*
5. **`jel`** (PID 60, Skor: 0.6340, Offset [1044:1047], Panjang prompt: 1047)  
   *Konteks*: `"... Please also check Cakrabuana Hasanah. jel"`  
   *(Terpotong persis pada akhir prompt; potongan dari kata "jelaskan").*

### 4.3 Kategori (b): Organisasi / Sistem / Produk — 1 Kasus

1. **`admin`** (PID 99, Skor: 0.5000, Offset [924:929])  
   *Konteks*: `"... mohon jelaskan proses onboarding karyawan baru di dashboard admin. tolong cek apakah layanan portal ..."`  
   *(Model menandai kata "admin" yang merujuk pada peran antarmuka sistem "dashboard admin").*

### 4.4 Kategori (d): Fragmen Nama / Gelar Terpisah — 1 Kasus

1. **`cc H`** (PID 86, Skor: 0.5705, Offset [1001:1005])  
   *Konteks*: `"... tolong buatkan contoh kalimat dengan kata bulan. Mohon cc H. Lulut Suwarno saat mengirim email ke client. ..."`  
   *Gold*: `Lulut Suwarno` [1007:1020].  
   *Prediksi*: Model mendeteksi dua span: `cc H` [1001:1005] dan `Lulut Suwarno` [1007:1020]. Karena titik dan spasi memisahkan inisial gelar "H." (Haji) dari nama belakang, model menghasilkan span terpisah yang mencakup kata "cc" dan gelar "H".

---

## 5. Perhitungan Ulang Presisi Diagnostik

Sesuai instruksi tugas, dihitung presisi partial diagnostik dengan mengecualikan kategori yang bukan merupakan False Positive sejati (yaitu mengecualikan Kategori (a) jika ada nama riil yang luput dianotasi di dataset):

### 5.1 Perhitungan Presisi Diagnostik (Tanpa Kategori a)

$$\text{Presisi Diagnostik} = \frac{\text{TP}}{\text{TP} + (\text{FP} - \text{Count}_{\text{Kategori (a)}})}$$

- **Skenario Standar (Kategori a = 0)**:
  $$\text{Presisi Diagnostik} = \frac{220}{220 + 239} = \mathbf{47.93\%} \quad \text{\textit{(diagnostik, bukan klaim)}}$$
- **Skenario Alternatif (Kategori a = 1, jika `cc H` dianggap varian nama tak dianotasi)**:
  $$\text{Presisi Diagnostik} = \frac{220}{220 + 238} = \frac{220}{458} = \mathbf{48.03\%} \quad \text{\textit{(diagnostik, bukan klaim)}}$$

> [!NOTE]
> **Temuan Diagnostik Krusial**:  
> Rendahnya angka presisi partial pada `LONG-TEST` (47.93%) **BUKAN disebabkan oleh kecacatan anotasi dataset** (bukan karena dataset kurang lengkap menandai nama riil). Dataset `LONG-TEST` bersih dari nama tak berlabel.

### 5.2 Analisis Diagnostik Lanjutan: Dampak Distractor Kalimat Kontrol K4

Secara arsitektural dan eksperimental, 97.07% dari seluruh False Positive (232 dari 239 kasus) berasal secara eksklusif dari 8 kata leksikon kamus umum:

$$\text{FP}_{\text{common\_word}} = 49 (\text{fajar}) + 49 (\text{rizki}) + 43 (\text{eka}) + 39 (\text{wulan}) + 32 (\text{jaya}) + 9 (\text{indah}) + 9 (\text{sandi}) + 2 (\text{budi}) = 232$$

Jika dievaluasi secara terpisah untuk mengukur presisi model pada teks di luar kalimat kontrol kata ambigu (*pure diagnostic isolation*):
- $\text{FP}_{\text{non-distractor}} = 239 - 232 - 5 = \mathbf{2} \text{ kasus}$ (`admin` dan `cc H`).
- Presisi diagnostik pada entitas non-distractor kamus: $\frac{220}{220 + 2} = \mathbf{99.10\%}$.

Namun, dalam evaluasi sistem keamanan AI, kalimat-kalimat kontrol ini adalah bagian sah dari pengujian ketahanan (S3/K4). Oleh karena itu, **angka resmi tetap 47.93%** dan tidak diubah.

---

## 6. Kesimpulan Jujur dan Batasan Teknis

Berdasarkan analisis diagnostik menyeluruh terhadap 100 prompt dan 239 False Positive v7:

1. **Overlap Segmentasi Bukan Penyebab FP**:  
   Deduplikasi span pada `prompt_segmentation.py` terbukti bekerja 100% efektif. 75 kandidat mentah yang terdeteksi pada jendela tumpang-tindih 1 kalimat antarsegmen berhasil disatukan. Tidak ada satupun entitas yang dihitung ganda.
2. **Akar Penyebab Sejati Adalah Polisemi Kata Kamus Umum**:  
   97.07% False Positive terjadi karena model token-classification multilingual BERT (`cahya/bert-base-indonesian-NER`) dan aturan pelonggaran threshold v7 memprioritaskan *recall* privasi (K2 partial recall mencapai 87.65%, K1 kebocoran turun ke 17.53%). Konsekuensi langsungnya adalah tingginya alarm palsu (*over-masking*) ketika kata-kata kamus umum yang identik dengan nama orang Indonesia (*fajar*, *rizki*, *eka*, *wulan*, *jaya*, *indah*, *sandi*, *budi*) muncul dalam kalimat konteks semantik bahasa.
3. **Artefak Truncation Sintetik Menyumbang 2.09%**:  
   Pemotongan string di tengah kata pada akhir prompt sintetik menghasilkan 5 FP token buntut (`de`, `s`, `deploy apli`, `la`, `jel`). Ini adalah keterbatasan prosedur sintesis prompt panjang dengan *hard character slicing*, bukan kegagalan logika inferensi produksi.
4. **Kebijakan Fail-Closed Tetap Terjaga**:  
   Dalam konteks keamanan data dan kepatuhan privasi (fail-closed), *over-masking* terhadap kata umum jauh lebih dapat ditoleransi daripada *under-masking* (kebocoran data pribadi asli). Namun demikian, angka 47.93% mencerminkan kenyataan teknis bahwa model masih mengalami distorsi presisi yang nyata pada dokumen panjang berkepadatan leksikal ambigu tinggi.
5. **Integritas Pelaporan**:  
   Laporan ini tidak mengubah angka resmi di berkas laporan manapun. Seluruh analisis ini berlabel post-hoc dan diagnostik murni untuk dokumentasi teknis repositori.
