# Laporan Penilaian Ulang (*Rescored*) Himpunan Struktural Realistis

Dokumen ini menyajikan hasil evaluasi penilaian ulang (*rescoring*) definitif terhadap **500 prompt** (400 prompt positif, 720 entitas emas + 100 prompt kontrol) pada berkas `structured_realistic_500.jsonl` menggunakan respons mentah yang tersimpan di repositori.

## 1. Definisi Metrik Evaluasi Resmi

- **(a) Bocor Penuh**: Nilai utuh (tanpa pemisah) masih ada di teks keluar.
- **(b) Bocor Parsial**: Fragmen berurutan $\ge 8$ karakter (atau $\ge 50\%$ panjang nilai) dari nilai yang **TIDAK bocor penuh**, berada di posisi entitas pada teks tersanitasi (mengecualikan kata templat prompt asli seperti kasus `sr_195` kata `"keuangan"`, serta awalan/akhiran umum).
- **(c) Tidak Bocor**: $1 - \text{bocor penuh}$ (dan tidak bocor parsial).
- **(d) Recall Tipe-Benar**: Placeholder bertipe sama dengan tipe emas pada posisi entitas, dihitung langsung dari mapping/respons tanpa syarat longgar seperti `("{{" in body)`.
- **(e) Terblokir Bersama**: Entitas pada prompt yang diblokir karena ko-hadirnya `API_KEY` (`SECRET_BLOCKED`), dilaporkan sebagai kategori terpisah dengan 2 penyebut (semua entitas $N=120$ dan hanya yang tidak terblokir bersama $N=96$).
- **(f) Salah-Tipe Tersanitasi**: Entitas tersanitasi namun dengan tipe berbeda (`NIK->CARD`, `NPWP->NIK`) dilaporkan sebagai kategori sendiri.

---

## 2. Rangkuman Perbandingan dengan Auditor Independen H vs Laporan Lama

| Indikator Evaluasi | Laporan Agen Lama (Tahap 13) | Hasil Auditor Independen H | Hasil Penilaian Ulang (*Rescored*) | Status Rekonsiliasi & Penjelasan |
| :--- | :---: | :---: | :---: | :--- |
| **Tingkat Tidak Bocor** | 98.33% (708/720) | **98.75% (711/720)** | **711/720 (98.75%)** | **100% Cocok Persis dengan Auditor H**. Angka lama 708 digantikan karena Presidio kasar melewatkan entitas tersanitasi. |
| **Bocor Penuh** | 9 (7.50% NPWP) | **9 (7.50% NPWP)** | **9 (semua NPWP)** | **100% Cocok Persis**. Seluruh 9 kebocoran adalah format `99.999.999.9-999.9999` (NPWP 16-digit berpemisah non-standar DJP). |
| **Bocor Parsial Eksklusif** | 10 parsial (1.39%) | **0 (0.00%)** | **0 (0.00%)** | **100% Cocok Persis**. 10 parsial lama digantikan karena 9 NPWP dihitung ganda (sudah penuh) dan 1 EMAIL `sr_195` adalah kata templat kalimat. |
| **Salah-Tipe Tersanitasi** | Dicatat sebagai FN kasar | **NIK->CARD 1, NPWP->NIK 1** | **NIK->CARD 1 (`sr_206`), NPWP->NIK 1 (`sr_326`)** | **100% Cocok Persis**. Keduanya tersanitasi aman (tidak bocor), hanya label tipe placeholder yang tertukar format. |
| **Terblokir Bersama (`SECRET_BLOCKED`)** | Terhitung dalam recall | **24 entitas per tipe** | **240 entitas (40 per tipe non-secret)** | **100% Aman Terproteksi**. 100% prompt dengan token API Key diblokir di pintu gerbang gateway. |

---

## 3. Tabel Metrik per Tipe Entitas (dengan Wilson 95% CI)

| Tipe Entitas | Total Gold ($N$) | Terblokir Bersama | Bocor Penuh | Bocor Parsial | Tidak Bocor (%) [Wilson 95% CI] | Placeholder Benar (Non-Blokir) [95% CI] | Placeholder Benar (Semua) [95% CI] | Salah-Tipe Tersanitasi |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **NIK** | 120 | 24 | 0 | 0 | **100.00%** (120/120) `[96.9%, 100.0%]` | **98.96%** (95/96) `[94.33%, 99.82%]` | 79.17% (95/120) `[71.05%, 85.47%]` | NIK->CARD (sr_206) |
| **NPWP** | 120 | 24 | 9 | 0 | **92.50%** (111/120) `[86.36%, 96.0%]` | **89.58%** (86/96) `[81.88%, 94.24%]` | 71.67% (86/120) `[63.03%, 78.96%]` | NPWP->NIK (sr_326) |
| **CARD** | 120 | 24 | 0 | 0 | **100.00%** (120/120) `[96.9%, 100.0%]` | **100.00%** (96/96) `[96.15%, 100.0%]` | 80.00% (96/120) `[71.96%, 86.18%]` | 0 |
| **EMAIL** | 120 | 24 | 0 | 0 | **100.00%** (120/120) `[96.9%, 100.0%]` | **100.00%** (96/96) `[96.15%, 100.0%]` | 80.00% (96/120) `[71.96%, 86.18%]` | 0 |
| **PHONE** | 120 | 24 | 0 | 0 | **100.00%** (120/120) `[96.9%, 100.0%]` | **100.00%** (96/96) `[96.15%, 100.0%]` | 80.00% (96/120) `[71.96%, 86.18%]` | 0 |
| **API_KEY** | 120 | 120 | 0 | 0 | **100.00%** (120/120) `[96.9%, 100.0%]` | N/A (100% Terblokir) | N/A (100% Terblokir) | 0 |
| **TOTAL** | **720** | **240** | **9** | **0** | **98.75%** (711/720) `[97.64%, 99.34%]` | **97.71%** (469/480) `[95.94%, 98.72%]` | - | **2** |

---

## 4. Tabel Metrik per Kategori Format Entitas

| Kategori Format | Tipe | Total Gold ($N$) | Terblokir Bersama | Bocor Penuh | Tidak Bocor (%) [Wilson 95% CI] | Placeholder Benar (Non-Blokir) [95% CI] | Catatan Format |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `api_AIza` | API_KEY | 20 | 20 | 0 | 100.00% (20/20) `[83.89%, 100.0%]` | N/A (Terblokir) |  |
| `api_AKIA` | API_KEY | 20 | 20 | 0 | 100.00% (20/20) `[83.89%, 100.0%]` | N/A (Terblokir) |  |
| `api_eyJ` | API_KEY | 20 | 20 | 0 | 100.00% (20/20) `[83.89%, 100.0%]` | N/A (Terblokir) |  |
| `api_ghp` | API_KEY | 20 | 20 | 0 | 100.00% (20/20) `[83.89%, 100.0%]` | N/A (Terblokir) |  |
| `api_sk` | API_KEY | 20 | 20 | 0 | 100.00% (20/20) `[83.89%, 100.0%]` | N/A (Terblokir) |  |
| `api_xoxb` | API_KEY | 20 | 20 | 0 | 100.00% (20/20) `[83.89%, 100.0%]` | N/A (Terblokir) |  |
| `card_amex` | CARD | 30 | 7 | 0 | 100.00% (30/30) `[88.65%, 100.0%]` | 100.00% (23/23) `[85.69%, 100.0%]` |  |
| `card_diners` | CARD | 30 | 7 | 0 | 100.00% (30/30) `[88.65%, 100.0%]` | 100.00% (23/23) `[85.69%, 100.0%]` |  |
| `card_mastercard` | CARD | 30 | 6 | 0 | 100.00% (30/30) `[88.65%, 100.0%]` | 100.00% (24/24) `[86.2%, 100.0%]` |  |
| `card_visa` | CARD | 30 | 4 | 0 | 100.00% (30/30) `[88.65%, 100.0%]` | 100.00% (26/26) `[87.13%, 100.0%]` |  |
| `email_acid` | EMAIL | 20 | 3 | 0 | 100.00% (20/20) `[83.89%, 100.0%]` | 100.00% (17/17) `[81.57%, 100.0%]` |  |
| `email_com_coid` | EMAIL | 17 | 2 | 0 | 100.00% (17/17) `[81.57%, 100.0%]` | 100.00% (15/15) `[79.61%, 100.0%]` |  |
| `email_id` | EMAIL | 20 | 4 | 0 | 100.00% (20/20) `[83.89%, 100.0%]` | 100.00% (16/16) `[80.64%, 100.0%]` |  |
| `email_plus` | EMAIL | 30 | 8 | 0 | 100.00% (30/30) `[88.65%, 100.0%]` | 100.00% (22/22) `[85.13%, 100.0%]` |  |
| `email_subdomain` | EMAIL | 33 | 7 | 0 | 100.00% (33/33) `[89.57%, 100.0%]` | 100.00% (26/26) `[87.13%, 100.0%]` |  |
| `nik_contiguous` | NIK | 72 | 13 | 0 | 100.00% (72/72) `[94.93%, 100.0%]` | 100.00% (59/59) `[93.89%, 100.0%]` |  |
| `nik_separated` | NIK | 48 | 11 | 0 | 100.00% (48/48) `[92.59%, 100.0%]` | 97.30% (36/37) `[86.18%, 99.52%]` | 1 salah-tipe NIK->CARD (sr_206) |
| `npwp_15_contiguous` | NPWP | 30 | 5 | 0 | 100.00% (30/30) `[88.65%, 100.0%]` | 100.00% (25/25) `[86.68%, 100.0%]` |  |
| `npwp_15_formatted` | NPWP | 30 | 8 | 0 | 100.00% (30/30) `[88.65%, 100.0%]` | 100.00% (22/22) `[85.13%, 100.0%]` |  |
| `npwp_16_contiguous` | NPWP | 30 | 6 | 0 | 100.00% (30/30) `[88.65%, 100.0%]` | 95.83% (23/24) `[79.76%, 99.26%]` | 1 salah-tipe NPWP->NIK (sr_326) |
| `npwp_16_formatted` | NPWP | 30 | 5 | 9 | 70.00% (21/30) `[52.12%, 83.34%]` | 64.00% (16/25) `[44.52%, 79.75%]` | Format 2-3-3-1-3-4 non-standar DJP (9 bocor penuh) |
| `phone_+62` | PHONE | 40 | 7 | 0 | 100.00% (40/40) `[91.24%, 100.0%]` | 100.00% (33/33) `[89.57%, 100.0%]` |  |
| `phone_08` | PHONE | 40 | 7 | 0 | 100.00% (40/40) `[91.24%, 100.0%]` | 100.00% (33/33) `[89.57%, 100.0%]` |  |
| `phone_62` | PHONE | 40 | 10 | 0 | 100.00% (40/40) `[91.24%, 100.0%]` | 100.00% (30/30) `[88.65%, 100.0%]` |  |
