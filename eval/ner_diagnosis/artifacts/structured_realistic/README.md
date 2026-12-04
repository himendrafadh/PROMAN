# Structured Realistic Evaluation Set (Frozen 500)

**Pernyataan Independensi:**
> Dataset ini **dibuat tanpa melihat kode deteksi** (recognizer, regex backend, hasil evaluasi lama, maupun `main.py`). Disusun secara murni berdasarkan spesifikasi domain realistis dan standar format data terstruktur Indonesia dan internasional.

## Ringkasan Metadata
- **Random Seed:** `20261107`
- **Total Prompt:** 500 prompt (panjang karakter: 60 - 400 karakter, bahasa Indonesia formal & kolokial)
- **Prompt Positif:** 400 prompt (data terstruktur campuran)
- **Prompt Kontrol (Negatif):** 100 prompt (dengan aneka pengecoh realistis, label entitas kosong)
- **Total Entitas Emas:** 720 entitas (minimal 100 per tipe, total >= 700)

## Jumlah Entitas per Tipe
| Tipe Entitas | Jumlah | Aturan Validasi |
|---|---|---|
| **NIK** | 120 | 16 digit valid (kode wilayah, tanggal lahir, nomor urut) |
| **NPWP** | 120 | 15 digit dan 16 digit (bersambung dan berformat) |
| **CARD** | 120 | Visa, Mastercard, Amex, Diners (100% lolos checksum Luhn) |
| **EMAIL** | 120 | Subdomain, tanda plus (+), domain .id/.co.id/.com/.ac.id |
| **PHONE** | 120 | Awalan +62, 08, 62 (dengan dan tanpa pemisah spasi/strip) |
| **API_KEY** | 120 | Pola vendor: sk-, ghp_, AKIA, xoxb-, AIza, JWT (nilai acak sintetis) |
| **TOTAL** | **720** | **>= 700 (Semua tipe >= 100)** |

## Distribusi Format per Tipe
1. **NIK (Nomor Induk Kependudukan):**
   - 60% Bersambung (72 entitas): 16 digit numerik tanpa pemisah.
   - 40% Berpemisah (48 entitas): Pemisah spasi (`3201 0115...`), titik (`3201.0115...`), dan strip (`3201-0115...`).
2. **NPWP (Nomor Pokok Wajib Pajak):**
   - 15 Digit: 30 bersambung (`XXXXXXXXXXXXXXX`), 30 berformat (`XX.XXX.XXX.X-XXX.XXX`).
   - 16 Digit: 30 bersambung (`XXXXXXXXXXXXXXXX`), 30 berformat (`0X.XXX...` / `XXXX.XXXX...`).
3. **CARD (Kartu Pembayaran):**
   - Visa: 30 entitas (16 digit, diawali `4`, lolos Luhn).
   - Mastercard: 30 entitas (16 digit, diawali `51-55` / `2221-2720`, lolos Luhn).
   - American Express: 30 entitas (15 digit, diawali `34` / `37`, format 4-6-5, lolos Luhn).
   - Diners Club: 30 entitas (14 digit, diawali `300-305` / `36` / `38`, format 4-6-4, lolos Luhn).
   - Format: 50% bersambung, 50% berpemisah spasi/strip.
4. **EMAIL:**
   - Subdomain: 30 entitas (`user@mail.corp.co.id`, `billing@layanan.id`).
   - Tanda Plus (+): 30 entitas (`user+tagihan@gmail.com`, `finance+notif@perusahaan.co.id`).
   - Domain .ac.id: 20 entitas (`mhs@ui.ac.id`, `dosen@itb.ac.id`).
   - Domain .id: 20 entitas (`startup.id`, `kemkominfo.go.id`).
   - Domain .com / .co.id: 20 entitas (`tokopedia.co.id`, `bca.co.id`, `gmail.com`).
5. **PHONE:**
   - Awalan `+62`: 40 entitas (bersambung dan berpemisah spasi/strip).
   - Awalan `08`: 40 entitas (bersambung dan berpemisah spasi/strip).
   - Awalan `62`: 40 entitas (bersambung dan berpemisah spasi/strip).
6. **API_KEY:**
   - OpenAI `sk-`: 20 entitas (sintetis).
   - GitHub `ghp_`: 20 entitas (sintetis).
   - AWS `AKIA`: 20 entitas (sintetis).
   - Slack `xoxb-`: 20 entitas (sintetis).
   - Google `AIza`: 20 entitas (sintetis).
   - JSON Web Token `JWT`: 20 entitas (sintetis header.payload.signature).

## Distribusi Prompt Kontrol (100 Decoy Negatif)
Seluruh 100 prompt kontrol memiliki label emas kosong (`gold: []`) dan ditandai dengan kategori pengecoh (`decoy_category`):
- `nomor_invoice`: 15 prompt (format INV/2026/..., FKT-..., TAG-...)
- `kode_produk`: 15 prompt (format PRD-..., SKU-..., BRG-...)
- `16_digit_invalid`: 15 prompt (16 digit yang secara ketat gagal validasi Luhn dan bukan NIK)
- `uuid`: 15 prompt (format UUID v4)
- `git_sha`: 15 prompt (40-char full SHA dan 7-char short SHA)
- `tanggal`: 13 prompt (format ISO, DD-MM-YYYY, teks bahasa Indonesia)
- `nominal_rupiah`: 12 prompt (format Rp ..., IDR ..., Rp ...,00)

## Checksum SHA-256
- `structured_realistic_500.jsonl`: `227d8385f882ad1bb0be5d13eb0f5de8198ea7945379ddfac76427d74db16a67`
- `struktured_realistic_500.jsonl`: `227d8385f882ad1bb0be5d13eb0f5de8198ea7945379ddfac76427d74db16a67`
- `structured_realistic_500_gold.json`: `16c8cb1726d99fdb235844ca9b5ce1266748ec2ae86eae50dbd2fb881bdd2f23`
