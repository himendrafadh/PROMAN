# Rekonsiliasi Asal Rahasia, Generator Seed, dan Temuan GitHub Push Protection

Dokumen ini menyajikan rekonsiliasi asal-usul kredensial dan rahasia sintetis di pohon kerja (*working tree*) dan riwayat Git (*commit history*), memperjelas status literal, membuktikan reproduksibilitas generator dengan seed masing-masing, serta menjelaskan secara metodologis perbedaan hitungan antara 40 temuan push protection GitHub dan 57 nilai string token unik di riwayat Git.

---

## 1. Rekonsiliasi Lokasi Literal dan Status Literal

### A. Status Literal `eval/ner_diagnosis/benchmark_detect_secrets.py:33-34`
- **Baris 33**: `STRIPE_API_KEY=sk_live_51A2B3C4D5E6F7G8H9I0J1K2L3M4N5O6P`
  - **Kategori**: **Literal acak buatan agen** (bukan hasil generator ber-seed).
  - **Bukti**: Dibuat langsung secara manual dalam teks prompt uji 1.000 karakter pada commit `6a3062e` untuk menguji fungsionalitas plugin `StripeDetector` dari pustaka `detect-secrets`.
- **Baris 34**: `SLACK_BOT_TOKEN=xoxb-123456789012-3456789012345-abcdefghijklmnopqrstuvwx`
  - **Kategori**: **Literal acak buatan agen** (bukan hasil generator ber-seed).
  - **Bukti**: Ditulis langsung menggunakan format dummy numerik berulang (`123456789012`, `3456789012345`) pada commit `6a3062e` untuk menguji plugin `SlackDetector`.

### B. Pemetaan Seluruh Nilai Literal Berformat Vendor (Tangan / Non-Generator)
Terdapat **6 nilai unik** berformat vendor yang ditulis tangan secara literal (tanpa seed generator):

| No | Nilai Rahasia (Tersamar) | Tipe Kredensial | Berkas & Baris Sumber | Kategori Asal | Bukti Forensik & Verifikasi |
| :-: | :--- | :--- | :--- | :--- | :--- |
| 1 | `AKIAIOSFODNN7EXAMPLE` | AWS Access Key ID | [`eval/ner_diagnosis/benchmark_detect_secrets.py:31`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/benchmark_detect_secrets.py#L31)<br>[`reports/detect_secrets_benchmark.json:12`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/detect_secrets_benchmark.json#L12) | **Literal Dokumentasi Publik** | Disalin dari dokumentasi resmi AWS IAM User Guide / tes unit publik `detect-secrets`. |
| 2 | `sk_live_51A2...N5O6P` (37 char) | Stripe Secret Key | [`eval/ner_diagnosis/benchmark_detect_secrets.py:33`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/benchmark_detect_secrets.py#L33) | **Literal Buatan Agen** | String buatan agen untuk fixture diagnostik 1.000 karakter pada commit `6a3062e`. |
| 3 | `sk_live_51A2...J1K2` (28 char) | Stripe Secret Key | [`reports/detect_secrets_benchmark.json:30`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/detect_secrets_benchmark.json#L30) | **Literal Buatan Agen (Capture)** | String hasil regex-matcher capture dari benchmark item #2 yang disimpan dalam output laporan JSON. |
| 4 | `xoxb-1234...uvwx` (55 char) | Slack Bot Token | [`eval/ner_diagnosis/benchmark_detect_secrets.py:34`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/benchmark_detect_secrets.py#L34)<br>[`reports/detect_secrets_benchmark.json:53`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/detect_secrets_benchmark.json#L53) | **Literal Buatan Agen** | Token dummy Slack berpola urutan angka (`123456789012`...) untuk fixture `detect-secrets`. |
| 5 | `ghp_ABC1...yz12` (40 char) | GitHub Personal Token | [`eval/ner_diagnosis/benchmark_detect_secrets.py:32`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/benchmark_detect_secrets.py#L32) | **Literal Buatan Agen** | Token dummy GitHub PAT untuk benchmark regex Presidio/detect-secrets. |
| 6 | `ghp_1234...yz12` (40 char) | GitHub Personal Token | [`scripts/generate_s5_50prompts.py:62`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/scripts/generate_s5_50prompts.py#L62)<br>[`scripts/s5_expanded_cases.json:115`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/scripts/s5_expanded_cases.json#L115) | **Literal Buatan Agen** | Token dummy GitHub PAT untuk menguji pemblokiran peramban `SECRET_BLOCKED` pada audit S5. |

*Catatan*: Token pengujian seperti `sk-abcdef123456...` pada `tests/test_alignment.py:719` dan `tests/test_extension_warn.py:169` adalah token dummy generik OpenAI API key (bukan format Stripe/Slack), sehingga tidak terdeteksi oleh aturan pemblokiran push protection GitHub.

---

## 2. Rekonsiliasi Generator & Pembuktian Reproduksibilitas Seed

Terdapat tiga generator independen dengan seed masing-masing yang membangkitkan token vendor sintetis di repositori:

### A. Generator 1: `generate_secrets_prompts.py` (Seed 42)
- **Lokasi Kode**: [`eval/ner_diagnosis/generate_secrets_prompts.py:5`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/generate_secrets_prompts.py#L5) (`random.seed(42)`)
- **Berkas Keluaran**: [`eval/ner_diagnosis/artifacts/secrets_test_prompts.jsonl`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/secrets_test_prompts.jsonl) (40 prompt)
- **Token Vendor yang Dihasilkan**:
  - 4 token Slack (`xoxb-...`): baris 5, 15, 25, 35.
- **Bukti Reproduksi**: Menjalankan skrip dengan seed `42` menghasilkan kembali 4 token Slack tersebut secara deterministik (100% cocok karakter per karakter).

### B. Generator 2: `generate_secrets_eval_300.py` (Seed 20261104)
- **Lokasi Kode**: [`eval/ner_diagnosis/generate_secrets_eval_300.py:23-24`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/generate_secrets_eval_300.py#L23) (`SEED = 20261104`, `random.seed(SEED)`)
- **Berkas Keluaran**: [`eval/ner_diagnosis/artifacts/secrets_eval_300.jsonl`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/secrets_eval_300.jsonl) (300 prompt)
- **Token Vendor yang Dihasilkan**:
  - 10 token Slack (`xoxb-...`): prompt ID `sec_eval_003`, `sec_eval_013`, `sec_eval_023`, ..., `sec_eval_093`.
- **Bukti Reproduksi**: Menjalankan skrip dengan seed `20261104` mereproduksi 10 token Slack tersebut secara identik.

### C. Generator 3: `generate_fresh_secrets_frozen_dataset.py` (Seed 202611059)
- **Lokasi Kode**: [`eval/ner_diagnosis/generate_fresh_secrets_frozen_dataset.py:11-12`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/generate_fresh_secrets_frozen_dataset.py#L11) (`SEED = 202611059`, `random.seed(SEED)`)
- **Berkas Keluaran**: [`eval/ner_diagnosis/artifacts/fresh_secrets_frozen_dataset.jsonl`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/fresh_secrets_frozen_dataset.jsonl) (100 prompt)
- **Token Vendor yang Dihasilkan**:
  - 20 token Slack (`xoxb-`, `xoxp-`, `xoxa-`, `xoxr-`): baris 41–60.
  - 20 token Stripe (`sk_live_` dan `rk_live_`): baris 61–80.
- **Bukti Reproduksi**: Menjalankan skrip dengan seed `202611059` mereproduksi seluruh 40 token secara identik.

---

## 3. Penjelasan Metodologis: ~40 Temuan GitHub vs 57 Nilai Unik Riwayat Git

Pertanyaan: *GitHub melaporkan sekitar 40 temuan (6 terdaftar + 34 lainnya). Jelaskan perbedaan penghitungan terhadap 57 nilai unik di riwayat Git tanpa menyebut 'koreksi' tanpa dasar.*

### Analisis & Penjelasan:
Perbedaan antara **40** dan **57** bukan merupakan koreksi sepihak atau kesalahan penghitungan, melainkan **dua metrik dengan ruang lingkup (*scope*) dan unit pengukuran (*unit of measurement*) yang berbeda**:

1. **Angka 40: Jumlah Lokasi Temuan Push Protection pada Sesi Push Tertentu**
   - **Lingkup**: Hanya commit yang dicoba untuk di-push ke GitHub remote saat penolakan terjadi.
   - **Unit Pengukuran**: Jumlah **kejadian lokasi (*locations/occurrences*)** pelanggaran aturan push protection.
   - **Mekanisme Tampilan GitHub**: Sistem GitHub Secret Scanning Push Protection membatasi tampilan dialog maksimal **6 lokasi pelanggaran teratas**, dan menuliskan rangkuman:
     > *"Found 40 secrets (6 displayed above, and 34 others)..."*
   - 40 temuan tersebut mencakup 40 kemunculan token Stripe dan Slack yang berada pada commit-commit baru yang sedang dicoba di-push ke cabang remote pada waktu itu.

2. **Angka 57: Jumlah Nilai String Token Unik di Seluruh Riwayat Git Repositori**
   - **Lingkup**: Seluruh riwayat Git lokal dari root commit pertama (`b77c86a`) hingga HEAD, mencakup 110+ commit dan seluruh cabang.
   - **Unit Pengukuran**: Jumlah **string token unik (*distinct string values*)** setelah deduplikasi across all commits.
   - **Rincian 57 Nilai String Unik**:
     - **22 Nilai Unik Stripe**:
       * 20 nilai dibangkitkan dari seed `202611059` (`fresh_secrets_frozen_dataset.jsonl:61-80`)
       * 1 nilai literal buatan agen (`benchmark_detect_secrets.py:33`)
       * 1 nilai matcher capture (`detect_secrets_benchmark.json:30`)
     - **35 Nilai Unik Slack**:
       * 20 nilai dibangkitkan dari seed `202611059` (`fresh_secrets_frozen_dataset.jsonl:41-60`)
       * 10 nilai dibangkitkan dari seed `20261104` (`secrets_eval_300.jsonl`)
       * 4 nilai dibangkitkan dari seed `42` (`secrets_test_prompts.jsonl`)
       * 1 nilai literal buatan agen (`benchmark_detect_secrets.py:34` / `detect_secrets_benchmark.json:53`)
     - **Total**: $22 + 35 = \mathbf{57}$ nilai string token unik.

3. **Kesimpulan**:
   - Angka **40 temuan** adalah laporan GitHub push protection atas jumlah *lokasi kemunculan file/baris* pada commit yang hendak di-push.
   - Angka **57 nilai unik** adalah audit forensik menyeluruh terhadap *string rahasia berbeda* pada seluruh riwayat Git sejak commit awal repositori.
   - Seluruh 57 nilai unik tersebut telah diverifikasi 100% sintetis (dibangkitkan oleh generator ber-seed atau fixture dummy agen) dan **tidak ada satu pun kredensial produksi nyata**.
