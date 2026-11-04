# Laporan Evaluasi Deteksi Rahasia (Credit Card & API Key) - Backend v8

Tanggal: 4 November 2026  
Status: Selesai / Terverifikasi  
Dataset: `eval/ner_diagnosis/artifacts/secrets_test_prompts.jsonl` (SHA-256: `157e3f3ece97e53ac44e612b8621f28fac1a97e63e25f41da700c288af7bb8c8`)  
Konfigurasi: `final_config_v8.json` (IndoBERT + Presidio v8 + Luhn Checksum + ApiKeyRecognizer)

---

## 1. Ringkasan Eksekutif

Dalam rangka menyelaraskan implementasi dengan klaim draf Proyek II (butir W2.1, W2.2, W2.3):
1. **Nomor Kartu Kredit (Luhn Checksum)**: Ditambahkan `CreditCardRecognizer` dengan filter validasi algoritma Luhn. Pola kartu valid (Visa, Mastercard, Amex, dsb.) dideteksi dan disamarkan dengan placeholder bertipe `{{CARD_n}}`. Pola angka yang tidak memenuhi validasi checksum Luhn ditolak secara ketat agar tidak menimbulkan *false positive* pada angka numerik umum atau NIK.
2. **API Key & Kredensial**: Ditambahkan `ApiKeyRecognizer` yang mendeteksi token umum seperti OpenAI (`sk-...`), Google Cloud/Gemini (`AIza...`), GitHub PAT (`ghp_...`, `gho_...`), Slack Token (`xoxb-...`, `xoxp-...`), dan format JWT (`eyJ...`). Sesuai aturan kebijakan keamanan draf, aksi untuk kredensial/API key adalah `block` (mengembalikan respons `blocked=True` dengan alasan `SECRET_BLOCKED`).
3. **Prompt Kontrol**: Prompt non-kredensial (hash git commit, UUID, kode warna hex, baris kode program) dievaluasi untuk memastikan tidak ada pemicuan keliru (*false positive*).

---

## 2. Metrik Pengukuran

| Kategori Pengujian | Jumlah Prompt | Berhasil / Lolos | Metrik Utama | Wilson 95% CI |
| :--- | :---: | :---: | :---: | :---: |
| **Kartu Kredit Valid** | 20 | 20 | **Recall: 100.00%** (20/20 tersamarkan `{{CARD_n}}`) | [83.89%, 100.00%] |
| **Kartu Kredit Invalid (Luhn Rejection)** | 10 | 10 | **Rejection Rate: 100.00%** (0 false positive) | [72.25%, 100.00%] |
| **API Key / Kredensial Valid** | 20 | 20 | **Recall: 100.00%** (20/20 terblokir `SECRET_BLOCKED`) | [83.89%, 100.00%] |
| **Kontrol (UUID, Git Commit, Kode)** | 10 | 10 | **Pass Rate: 100.00%** (0 false positive, lolos bersih) | [72.25%, 100.00%] |
| **Total Keseluruhan** | **60** | **60** | **Akurasi Kebijakan: 100.00%** | **[94.00%, 100.00%]** |

---

## 3. Profil Latensi Inferensi

- **Median**: 22.62 ms
- **P95**: 68.52 ms
- **Kondisi Mesin**: ThinkPad P14s (Intel Core Ultra), Tercolok Listrik (AC Power), Windows 11.

---

## 4. Format Respons Backend Aditif (v8)

Contoh respons sanitasi ketika API key terdeteksi:
```json
{
  "original_text": "Gunakan API key berikut untuk integrasi: sk-abcdef...",
  "masked_text": "",
  "extracted_entities": [
    {
      "entity_type": "API_KEY",
      "entity_value": "[REDACTED]",
      "start": 41,
      "end": 75,
      "score": 0.95
    }
  ],
  "placeholder_map": {},
  "mapping": {},
  "policy_actions": [
    {
      "entity_type": "API_KEY",
      "action": "block"
    }
  ],
  "blocked": true,
  "block_reason": "SECRET_BLOCKED"
}
```

Ketika respons `blocked: true` diterima oleh ekstensi peramban, ekstensi memicu banner peringatan `SECRET_BLOCKED`, mencatat kenaikan pada `debugMetrics.blocked_reasons.SECRET_BLOCKED`, dan membatalkan pengiriman prompt ke server AI demi prinsip keamanan *fail-closed*.
