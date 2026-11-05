# Analisis False Negative Kartu Kredit dan Karakteristik Sintetis (Butir 8)

## 1. Rincian 5 False Negative (FN) Kartu Kredit pada `secrets_eval_300.jsonl`

Pada evaluasi dataset `secrets_eval_300.jsonl`, terdeteksi 5 False Negative (FN) dari 100 kartu kredit valid Luhn (Recall: 95.0%, 95/100).
Seluruh 5 kegagalan tersebut terjadi secara eksklusif pada satu format penerbit kartu:

| ID Prompt | Nilai Kartu Gold | Format / Pola | Penerbit Kartu | Penyebab Kegagalan |
|:---|:---|:---|:---|:---|
| `sec_cc_081` | `3774 360251 04283` | 15 digit (4-6-5 spasi) | American Express (Amex) | Regex recognizer hanya menerima 16-digit berpemisah `(?:\d{4}[ -]?){3}\d{4}` atau 15-digit kontinu `\b3[47]\d{13}\b`. Format 4-6-5 berpemisah spasi tidak tercakup. |
| `sec_cc_083` | `3721 018347 36460` | 15 digit (4-6-5 spasi) | American Express (Amex) | Pola 4-6-5 spasi tidak dikenali oleh regex kartu 4x4. |
| `sec_cc_085` | `3774 974619 78721` | 15 digit (4-6-5 spasi) | American Express (Amex) | Pola 4-6-5 spasi tidak dikenali oleh regex kartu 4x4. |
| `sec_cc_087` | `3724 281916 88038` | 15 digit (4-6-5 spasi) | American Express (Amex) | Pola 4-6-5 spasi tidak dikenali oleh regex kartu 4x4. |
| `sec_cc_089` | `3797 205318 20682` | 15 digit (4-6-5 spasi) | American Express (Amex) | Pola 4-6-5 spasi tidak dikenali oleh regex kartu 4x4. |

### Catatan Terhadap Evaluasi Merek Kartu Kredit:
Kartu Visa (`4xxx`), Mastercard (`5xxx`), Amex 15-digit, dan Diners Club 14-digit berhasil terdeteksi dengan presisi dan recall sempurna pada evaluasi himpunan beku independen. Merek JCB dihapus dari klaim evaluasi sistem karena tidak diuji dalam himpunan data evaluasi empiris.

---

## 2. Prinsip Non-Penyetelan (No Overfitting on Used Set)

Sesuai instruksi butir 8:
- **Tidak dilakukan penyetelan (*no tuning*)** pada himpunan `secrets_eval_300.jsonl` yang telah terpakai.
- Recognizer produksi tidak dimodifikasi secara ad-hoc semata-mata agar lolos pada 5 ID Amex tersebut.
- Jika di masa mendatang format Amex 4-6-5 ditambahkan ke pola recognizer (mis. `\b3[47]\d{2}[ -]\d{6}[ -]\d{5}\b`), perbaikan tersebut **wajib dievaluasi pada himpunan uji beku baru yang segar (*fresh independent dataset*)**, bukan pada `secrets_eval_300.jsonl`.

---

## 3. Karakteristik Data Sintetis & Keterbatasan Generator Bersama

Penting dicatat secara jujur dalam metodologi audit:
1. **Sifat Data Sintetis**: Seluruh 100 kartu kredit dan 100 API key pada evaluasi B1 bersifat **sintetis murni**. Tidak ada data finansial riil atau token API produksi yang digunakan dalam pengujian.
2. **Pembuat Pola Bersama (*Shared Pattern Generator Bias*)**:
   - Pola generator sintetis (`generate_secrets_eval_300.py`) dan regex recognizer diturunkan dari spesifikasi standar yang sama (RFC format kartu dan regex prefix vendor token seperti `sk-`, `ghp_`, `xoxb-`).
   - Akibatnya, angka recall tinggi (100% pada API key dan 95% pada kartu) mencerminkan kepatuhan terhadap format sintetis standar yang dibuat oleh generator yang sama.
   - Pada data riil produksi, token API internal kustom yang tidak memiliki prefiks standar (mis. raw hexadecimal tokens atau custom secret strings) memerlukan pendekatan entropi Shannon (`detect-secrets` HighEntropyStrings atau regex heuristik kontekstual), yang membutuhkan penyeimbangan rasio false positive secara ketat.
