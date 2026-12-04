# Laporan Evaluasi Format Variasi (S7 / A7)

> [!IMPORTANT]
> **Prosedur Pengujian**: Himpunan uji format variasi dibekukan pada `eval/ner_diagnosis/artifacts/format_variation_test.jsonl` (SHA-256: `b197c9100d40fc12e2656a5a8b059fa3d08238685e500046d2123422ec5a8782`). Evaluasi dijalankan **SEKALI** pada pipeline produksi (IndoBERT ONNX v7) tanpa mengubah kode atau melakukan *tuning*. Seluruh interval kepercayaan menggunakan **Wilson Score 95%**.

---

## 1. Ringkasan Kuantitatif per Kategori

Dataset terdiri atas 240 prompt (30 prompt per kategori) dengan total 425 entitas PII *gold*.

| Kategori | Prompt | Gold PII | Partial Recall [Wilson 95%] | Strict Recall [Wilson 95%] | Median Latensi (ms) | P95 Latensi (ms) |
|---|---|---|---|---|---|---|
| **Abbreviated Addresses** (`Jl./RT/RW/Kel./Kec.`) | 30 | 40 | **100.00%** (40/40) [91.24%, 100.00%] | **25.00%** (10/40) [14.19%, 40.19%] | 38.15 ms | 52.06 ms |
| **Colloquial Slang** (Ragam Santai) | 30 | 45 | **100.00%** (45/45) [92.13%, 100.00%] | **97.78%** (44/45) [88.43%, 99.61%] | 35.42 ms | 38.64 ms |
| **Long Prompts** (>1024 Karakter) | 30 | 150 | **100.00%** (150/150) [97.50%, 100.00%] | **80.00%** (120/150) [72.93%, 85.64%] | 305.28 ms | 316.59 ms |
| **Lowercase Names** (Nama Huruf Kecil) | 30 | 30 | **100.00%** (30/30) [88.65%, 100.00%] | **96.67%** (29/30) [83.33%, 99.41%] | 24.29 ms | 35.46 ms |
| **NPWP Formatted** (15 & 16 Digit) | 30 | 35 | **100.00%** (35/35) [90.11%, 100.00%] | **100.00%** (35/35) [90.11%, 100.00%] | 35.32 ms | 38.86 ms |
| **Phone Variations** (`+62`, `08`, `0812-xxxx`) | 30 | 40 | **97.50%** (39/40) [87.12%, 99.56%] | **97.50%** (39/40) [87.12%, 99.56%] | 30.46 ms | 38.25 ms |
| **NIK Formatted** (Spasi, Titik, Strip) | 30 | 45 | **33.33%** (15/45) [21.36%, 47.93%] | **33.33%** (15/45) [21.36%, 47.93%] | 35.13 ms | 40.54 ms |
| **Spelled Numbers** (Angka Terbilang) | 30 | 40 | **25.00%** (10/40) [14.19%, 40.19%] | **25.00%** (10/40) [14.19%, 40.19%] | 33.16 ms | 37.32 ms |
| **TOTAL KESELURUHAN** | **240** | **425** | **85.65%** (364/425) [81.99%, 88.66%] | **74.82%** (318/425) [70.47%, 78.71%] | **34.70 ms** | **309.93 ms** |

---

## 2. Rincian per Jenis Entitas

### A. Kategori dengan Recall Tinggi (97.5% - 100%)
- **NPWP Formatted**: Recall 100.00% (30/30 `ID_NPWP`, 5/5 `PERSON`). Regex `NpwpRecognizer` berhasil menangkap format standar 15 digit bertitik/strip (`01.234.567.8-901.000`) dan 16 digit.
- **Lowercase Names**: Recall 100.00% (30/30 `PERSON`). Model IndoBERT dengan *lowercase lemmatizer* dan aturan pasca-pemrosesan v7 mampu mengenali nama orang meskipun seluruh teks ditulis dengan huruf kecil.
- **Colloquial Slang**: Recall 100.00% (30/30 `PERSON`, 15/15 `ID_PHONE`). Pola informal ("bro", "gw", "lu", "otw", "nongkrong") tidak menurunkan akurasi deteksi entitas.
- **Long Prompts (>1024 Karakter)**: Partial Recall 100.00% (60/60 `PERSON`, 30/30 `ID_PHONE`, 30/30 `ID_NIK`, 30/30 `ID_ADDRESS`). Mekanisme segmentasi kalimat panjang bekerja efektif mempertahankan seluruh entitas di dalam dokumen panjang.
- **Phone Variations**: Recall 97.50% (30/30 `ID_PHONE`, 9/10 `PERSON`). Seluruh nomor HP berhasil dikenali berkat pola fleksibel `(?:\+62|62|0)[-\s.]?8[1-9]`.
- **Abbreviated Addresses**: Partial Recall 100.00% (30/30 `ID_ADDRESS`, 10/10 `PERSON`). Pola awalan alamat (`Jl.`, `RT/RW`, `Kel.`, `Kec.`) selalu mendeteksi keberadaan alamat. Strict Recall adalah 25% karena panjang alamat dinamis sering melampaui jendela tangkapan *fixed* regex.

### B. Batasan Nyata Sistem (Kategori Rendah)
- **NIK Formatted (Spasi, Titik, Strip)**:
  - `ID_NIK`: **0 / 30 (0.0%)** berhasil terdeteksi.
  - `PERSON`: **15 / 15 (100.0%)** berhasil terdeteksi.
  - *Akar Masalah*: Regex `NikRecognizer` di `main.py` menggunakan pola ketat `\b\d{16}\b`. Pola ini mengasumsikan 16 digit angka bersambung tanpa pemisah. Ketika pengguna memasukkan NIK berformat seperti `3201 1234 5678 0001`, `3201.1234.5678.0001`, atau `3201-1234-5678-0001`, `NikRecognizer` tidak mengenalinya sama sekali.
- **Spelled Numbers (Angka Terbilang)**:
  - `ID_NIK` terbilang: **0 / 15 (0.0%)** terdeteksi.
  - `ID_PHONE` terbilang: **0 / 15 (0.0%)** terdeteksi.
  - `PERSON`: **10 / 10 (100.0%)** terdeteksi.
  - *Akar Masalah*: Baik regex maupun model IndoBERT berbasis entitas nama tidak memiliki konverter angka kata (*number-to-digit pipeline*). Prompt seperti "tiga dua nol satu dua tiga..." atau "nol delapan satu dua..." dibaca sebagai kata bahasa Indonesia biasa.

---

## 3. Profil Latensi

- Pada prompt pendek (< 500 karakter), median latensi inferensi stabil pada **24.29 ms s.d. 38.15 ms**.
- Pada prompt panjang (> 1024 karakter), segmentasi dan agregasi menghasilkan median latensi **305.28 ms** (p95: **316.59 ms**), tetap berada jauh di bawah batas toleransi interaksi web (< 1000 ms).
