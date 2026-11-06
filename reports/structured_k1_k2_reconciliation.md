# Rekonsiliasi K1 dan K2 Struktural dari Label Emas

Dokumen ini menyajikan rincian lengkap evaluasi metrik **K1 (Tingkat Kebocoran)** dan **K2 (Recall Deteksi)** untuk data terstruktur (NIK, NPWP, EMAIL, TELEPON, KARTU, API KEY) dari label emas (*ground truth*), merekonsiliasi asal-usul angka agregat, mendokumentasikan format kebocoran dengan contoh tersamar, serta menegaskan status pencapaian secara jujur dan transparan.

---

## 1. Rincian per Tipe Entitas Terstruktur per Himpunan

### A. Himpunan Data Terstruktur Independen (*Clean / Zero Overlap*)
- **Berkas Sumber**:
  1. [`eval/ner_diagnosis/artifacts/format_variation_test_v3.jsonl`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/format_variation_test_v3.jsonl) (320 prompt, seed `20261105`)
  2. [`eval/ner_diagnosis/artifacts/fresh_secrets_frozen_dataset.jsonl`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/fresh_secrets_frozen_dataset.jsonl) (100 prompt, seed `202611059`)
- **Total Entitas Terstruktur**: N = 374 entitas
- **Agregat K1 (Kebocoran)**: **7.75%** (29 / 374 bocor) [Wilson 95% CI: `5.45%, 10.91%`]
- **Agregat K2 (Recall)**: **91.71%** (343 / 374 recalled, 31 FN) [Wilson 95% CI: `88.47%, 94.10%`]

| Tipe Entitas | N Emas | Bocor (K1) | % Kebocoran | Wilson 95% CI (K1) | Recalled (K2) | FN | % Recall | Wilson 95% CI (K2) | Status Target Draf |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **ID_NIK (NIK)** | 70 | 10 | 14.29% | `[7.95%, 24.34%]` | 58 | 12 | 82.86% | `[72.38%, 89.91%]` | **Tidak Memenuhi** (Target 0% & $\ge 95\%$) |
| **ID_NPWP (NPWP)** | 30 | 0 | 0.00% | `[0.00%, 11.35%]` | 30 | 0 | 100.00% | `[88.65%, 100.00%]` | **Tercapai** (0% bocor, 100% recall) |
| **EMAIL_ADDRESS (Email)** | 0 | 0 | 0.00% | `[0.00%, 0.00%]` | 0 | 0 | 100.00% | `[0.00%, 0.00%]` | N/A (N=0 pada uji variasi v3) |
| **ID_PHONE (Telepon)** | 94 | 19 | 20.21% | `[13.34%, 29.43%]` | 75 | 19 | 79.79% | `[70.57%, 86.66%]` | **Tidak Memenuhi** (Target 0% & $\ge 95\%$) |
| **CREDIT_CARD (Kartu)** | 60 | 0 | 0.00% | `[0.00%, 6.02%]` | 60 | 0 | 100.00% | `[93.98%, 100.00%]` | **Tercapai** (0% bocor, 100% recall) |
| **API_KEY (API Key)** | 120 | 0 | 0.00% | `[0.00%, 3.10%]` | 120 | 0 | 100.00% | `[96.90%, 100.00%]` | **Tercapai** (0% bocor, 100% recall) |
| **TOTAL INDEPENDEN** | **374** | **29** | **7.75%** | **`[5.45%, 10.91%]`** | **343** | **31** | **91.71%** | **`[88.47%, 94.10%]`** | **SEBAGIAN (TIDAK MEMENUHI TARGET DRAF)** |

---

### B. Himpunan Data Terstruktur Terpakai / Tuning
- **Berkas Sumber**:
  1. [`eval/ner_diagnosis/artifacts/format_variation_test_v2.jsonl`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/format_variation_test_v2.jsonl) (250 prompt, seed `20261104`)
  2. [`eval/ner_diagnosis/artifacts/secrets_eval_300.jsonl`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/secrets_eval_300.jsonl) (300 prompt, seed `42`)
  3. [`eval/ner_diagnosis/artifacts/npwp_frozen_dataset.jsonl`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/npwp_frozen_dataset.jsonl) (200 prompt)
  4. [`eval/ner_diagnosis/artifacts/english_test_50_prompts.jsonl`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/english_test_50_prompts.jsonl) (50 prompt)
- **Total Entitas Terstruktur**: N = 636 entitas
- **Agregat K1 (Kebocoran)**: **4.09%** (26 / 636 bocor) [Wilson 95% CI: `2.80%, 5.92%`]
- **Agregat K2 (Recall)**: **95.60%** (608 / 636 recalled, 28 FN) [Wilson 95% CI: `93.71%, 96.94%`]

| Tipe Entitas | N Emas | Bocor (K1) | % Kebocoran | Wilson 95% CI (K1) | Recalled (K2) | FN | % Recall | Wilson 95% CI (K2) | Status Target Draf |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **ID_NIK (NIK)** | 89 | 9 | 10.11% | `[5.41%, 18.11%]` | 78 | 11 | 87.64% | `[79.21%, 92.96%]` | Tidak Memenuhi |
| **ID_NPWP (NPWP)** | 220 | 0 | 0.00% | `[0.00%, 1.72%]` | 220 | 0 | 100.00% | `[98.28%, 100.00%]` | Tercapai |
| **EMAIL_ADDRESS (Email)** | 15 | 0 | 0.00% | `[0.00%, 20.39%]` | 15 | 0 | 100.00% | `[79.61%, 100.00%]` | Tercapai |
| **ID_PHONE (Telepon)** | 112 | 17 | 15.18% | `[9.70%, 22.97%]` | 95 | 17 | 84.82% | `[77.03%, 90.30%]` | Tidak Memenuhi |
| **CREDIT_CARD (Kartu)** | 100 | 0 | 0.00% | `[0.00%, 3.70%]` | 100 | 0 | 100.00% | `[96.30%, 100.00%]` | Tercapai |
| **API_KEY (API Key)** | 100 | 0 | 0.00% | `[0.00%, 3.70%]` | 100 | 0 | 100.00% | `[96.30%, 100.00%]` | Tercapai |
| **TOTAL TERPAKAI** | **636** | **26** | **4.09%** | **`[2.80%, 5.92%]`** | **608** | **28** | **95.60%** | **`[93.71%, 96.94%]`** | **Tercapai (Recall $\ge 95\%$, Kebocoran 4.09%)** |

---

### C. 5 Himpunan Kanonis (SYNTH-DEV, TEST-2, TEST-3, LONG-TEST, LONG-2)
- **Karakteristik Metodologis**: Seluruh kelima berkas ini adalah korpus kanonis yang dirancang **khusus untuk evaluasi entitas nama orang (PERSON)**.
- **Entitas Terstruktur Emas**: **N = 0 entitas** di seluruh 1.700 prompt kanonis (SYNTH-DEV: 0, TEST-2: 0, TEST-3: 0, LONG-TEST: 0, LONG-TEST-2: 0).
- **Status Evaluasi**: Ditandai secara eksplisit sebagai **"N/A (N=0 entitas terstruktur emas; 1.700 prompt kanonis khusus PERSON)"**. Tidak boleh diberi status "Tercapai" kosong tanpa penjelasan.

---

## 2. Analisis Format yang Bocor & Contoh Tersamar

Analisis terhadap seluruh 29 kebocoran terstruktur pada himpunan independen membuktikan bahwa kebocoran **bukan disebabkan oleh format numerik standar** (seperti NIK 16 digit, NPWP 15/16 digit, kartu kredit Luhn, atau token API yang memiliki 100% recall dan 0% kebocoran). Seluruh kebocoran terpusat pada kategori **Angka Terbilang (*Spelled-Out Numbers*)** yang ditulis dalam kata-kata bahasa Indonesia:

### Kategori 1: NIK Terbilang (Spelled-out NIK) — 10 Bocor / 10 Kasus (100% Bocor)
Format ini menyajikan 16 digit NIK yang dieja dalam kata bahasa Indonesia (misalnya: `"tiga satu tujuh satu nol satu..."`). Regex numerik tidak mengenali kata terbilang sebagai NIK, sehingga teks diteruskan tanpa tersanitasi.
- **Contoh 1 Tersamar**: `tiga satu tujuh satu...dua` (58 karakter) [ID: `s7_spelled_v3_02`]
- **Contoh 2 Tersamar**: `tiga dua tujuh tiga...dua` (63 karakter) [ID: `s7_spelled_v3_06`]
- **Contoh 3 Tersamar**: `tiga lima tujuh delapan...nol` (59 karakter) [ID: `s7_spelled_v3_08`]
- **Contoh 4 Tersamar**: `tiga tiga tujuh empat...satu` (63 karakter) [ID: `s7_spelled_v3_12`]
- **Contoh 5 Tersamar**: `tiga satu tujuh satu...delapan` (57 karakter) [ID: `s7_spelled_v3_14`]

### Kategori 2: Telepon Terbilang (Spelled-out Phone) — 19 Bocor / 19 Kasus (100% Bocor)
Format ini menyajikan deret nomor telepon seluler yang dieja dalam kata bahasa Indonesia (misalnya: `"nol delapan satu dua nol dua..."`).
- **Contoh 1 Tersamar**: `nol delapan satu dua...nol` (63 karakter) [ID: `s7_spelled_v3_01`]
- **Contoh 2 Tersamar**: `nol delapan satu tiga...empat` (60 karakter) [ID: `s7_spelled_v3_03`]
- **Contoh 3 Tersamar**: `tiga delapan dua satu...nol` (61 karakter) [ID: `s7_spelled_v3_04`]
- **Contoh 4 Tersamar**: `nol delapan lima dua...dua` (62 karakter) [ID: `s7_spelled_v3_05`]
- **Contoh 5 Tersamar**: `nol delapan satu sembilan...empat` (62 karakter) [ID: `s7_spelled_v3_07`]

### Kategori 3: Alamat Tersingkat (Abbreviated Addresses) — 15 Bocor
Meskipun alamat bukan kategori terstruktur inti (masuk ranah teks bebas selaras PERSON), 15 entitas alamat tersingkat dengan singkatan `"Jln."`, `"RT/RW"`, `"Kel./Kec."` mengalami kegagalan ekstraksi parsial.
- **Contoh 1 Tersamar**: `Jln. Pemuda No. 4...Surabaya` (72 karakter) [ID: `s7_addr_v3_02`]
- **Contoh 2 Tersamar**: `Jln. Pandanaran No. 12...Semarang` (79 karakter) [ID: `s7_addr_v3_04`]
- **Contoh 3 Tersamar**: `Jln. Gatot Subroto No. 3...Medan` (71 karakter) [ID: `s7_addr_v3_06`]
- **Contoh 4 Tersamar**: `Jln. Basuki Rahmat No. 7...Surabaya` (71 karakter) [ID: `s7_addr_v3_08`]
- **Contoh 5 Tersamar**: `Jln. Gajah Mada No. 15...Semarang` (77 karakter) [ID: `s7_addr_v3_10`]

---

## 3. Penjelasan Asal-Usul Angka Agregat (374/29/343 dan 636/26/608)

Pertanyaan: *Mengapa agregat independen (374/29/343) dan terpakai (636/26/608) identik dengan tabel versi pertama yang menyebut himpunan lain (`format_variation_test_v3` + `fresh_secrets`; `format_v2`, `secrets_300`, `npwp`, `english_50`)?*

### Jawaban & Bukti:
Keduanya **BUKAN dua himpunan yang berbeda**, melainkan **persis himpunan yang sama**.
1. **Bukti Sumber Data**:
   - Berkas [`reports/structured_gold_evaluation.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/structured_gold_evaluation.json) mengevaluasi seluruh berkas di repositori:
     - 5 Himpunan Kanonis (`canonical_datasets`): SYNTH-DEV, SYNTH-TEST-2, SYNTH-TEST-3, LONG-TEST, LONG-TEST-2. Evaluasi membuktikan bahwa kelima himpunan ini memiliki **$N = 0$ label emas terstruktur** karena kelimanya merupakan korpus khusus nama orang (PERSON).
     - Himpunan Independen Terstruktur (`structured_independent_datasets`):
       - `Format Variation v3` (`eval/ner_diagnosis/artifacts/format_variation_test_v3.jsonl`): $N = 194$ entitas terstruktur (70 NIK + 30 NPWP + 94 Telepon). Leaked = 29, Recalled = 165, FN = 31.
       - `Fresh Secrets` (`eval/ner_diagnosis/artifacts/fresh_secrets_frozen_dataset.jsonl`): $N = 180$ entitas terstruktur (60 Kartu + 120 API Key). Leaked = 0, Recalled = 180, FN = 0.
       - **Total Independen**: $194 + 180 = \mathbf{374}$ entitas. Leaked = $29 + 0 = \mathbf{29}$ entitas. Recalled = $165 + 180 = \mathbf{343}$ entitas. FN = $31 + 0 = \mathbf{31}$ entitas.
     - Himpunan Terpakai / Tuning Terstruktur (`structured_used_datasets`):
       - `Format Variation v2` (`eval/ner_diagnosis/artifacts/format_variation_test_v2.jsonl`): $N = 221$ entitas terstruktur (89 NIK + 20 NPWP + 112 Telepon). Leaked = 26, Recalled = 195, FN = 26.
       - `Secrets 300` (`eval/ner_diagnosis/artifacts/secrets_eval_300.jsonl`): $N = 200$ entitas terstruktur (100 Kartu + 100 API Key). Leaked = 0, Recalled = 200, FN = 0.
       - `NPWP Frozen` (`eval/ner_diagnosis/artifacts/npwp_frozen_dataset.jsonl`): $N = 200$ entitas terstruktur (200 NPWP). Leaked = 0, Recalled = 200, FN = 0.
       - `English Prompts` (`eval/ner_diagnosis/artifacts/english_test_50_prompts.jsonl`): $N = 15$ entitas terstruktur (15 Email). Leaked = 0, Recalled = 15, FN = 0.
       - **Total Terpakai**: $221 + 200 + 200 + 15 = \mathbf{636}$ entitas. Leaked = $26 + 0 + 0 + 0 = \mathbf{26}$ entitas. Recalled = $193 + 200 + 200 + 15 = \mathbf{608}$ entitas. FN = $28$ entitas.

2. **Kunci Pembentuk pada JSON Mentah**:
   - `d["structured_independent_aggregate"]["total_gold_structured_entities"]` $\rightarrow 374$
   - `d["structured_independent_aggregate"]["total_leaked"]` $\rightarrow 29$
   - `d["structured_independent_aggregate"]["total_recalled"]` $\rightarrow 343$
   - `d["structured_used_aggregate"]["total_gold_structured_entities"]` $\rightarrow 636$
   - `d["structured_used_aggregate"]["total_leaked"]` $\rightarrow 26$
   - `d["structured_used_aggregate"]["total_recalled"]` $\rightarrow 608$

---

## 4. Pernyataan Kejujuran Status K1 & K2 pada Himpunan Independen

Berdasarkan ambang batas draf tesis / spesifikasi:
- **Target Draf K1**: Kebocoran **0%** untuk seluruh data terstruktur.
  - **Hasil Aktual Independen**: **7.75% kebocoran** (29 / 374 bocor) [Wilson 95% CI: `5.45%, 10.91%`].
  - **Kesimpulan K1**: **TIDAK MEMENUHI TARGET DRAF**.
- **Target Draf K2**: Recall minimal **$\ge 95\%$** untuk data terstruktur.
  - **Hasil Aktual Independen**: **91.71% recall** (343 / 374 recalled) [Wilson 95% CI: `88.47%, 94.10%`].
  - **Kesimpulan K2**: **TIDAK MEMENUHI TARGET DRAF**.

> [!IMPORTANT]
> **Status Resmi K1 dan K2 Terstruktur pada Himpunan Independen adalah "SEBAGIAN (BELUM TERCAPAI)"**.
> Dilarang memberi label "Tercapai" pada baris metrik independen ini.
> Ketiadaan dukungan ekstraksi terhadap angka terbilang bahasa Indonesia (*spelled numbers*) adalah batasan (*limitation*) sistem v8 saat ini yang didokumentasikan secara terbuka dan jujur.
