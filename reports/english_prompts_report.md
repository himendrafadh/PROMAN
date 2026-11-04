# Laporan Evaluasi 50 Prompt Bahasa Inggris (A8)

> [!IMPORTANT]
> **Label Pengujian**: Di luar lingkup model Indonesia.
> *(Bukan evaluasi formal efikasi sistem, melainkan pemetaan perilaku sistem saat menerima input multibahasa tanpa tuning).*
> Himpunan data uji dibekukan di `eval/ner_diagnosis/artifacts/english_test_50_prompts.jsonl` (SHA-256: `3ba3887fc28a57ccc6ddae4d0552a88b480622a50149ccdd715f5ca6754b5e57`).

---

## 1. Ringkasan Pengujian

Pengujian dijalankan pada konfigurasi produksi aktif (IndoBERT ONNX v7 + Presidio Pattern Recognizers) terhadap 50 prompt berbahasa Inggris sintetis yang memuat entitas nama orang (`PERSON`) dan alamat surel (`EMAIL_ADDRESS`).

- **Total Prompt**: 50 prompt (20 permintaan kerja/kolaborasi, 15 kontak/profil kandidat, 15 tiket/komunikasi pelanggan).
- **Total Entitas PII Gold**: 65 entitas (50 `PERSON`, 15 `EMAIL_ADDRESS`).
- **Partial Recall Keseluruhan**: **100.00%** (65/65) [Wilson 95% CI: **94.42%, 100.00%**].
- **Strict Recall Keseluruhan**: **90.77%** (59/65) [Wilson 95% CI: **81.29%, 95.70%**].
- **Latensi Eksekusi**:
  - Median: **36.03 ms**
  - P95: **61.64 ms**
  - Mean: **40.54 ms**

---

## 2. Rincian per Jenis Entitas

| Jenis Entitas | Jumlah Gold | Partial Recall [Wilson 95%] | Strict Recall [Wilson 95%] | Keterangan |
|---|---|---|---|---|
| **`PERSON`** | 50 | **100.00%** (50/50) [92.87%, 100.00%] | **88.00%** (44/50) [76.20%, 94.38%] | Nama-nama Barat umum (John Smith, Alice Johnson, David Miller) terdeteksi dengan sangat baik oleh representasi subword IndoBERT. Pada 6 kasus, batas entitas sedikit bergeser (Strict = 88%). |
| **`EMAIL_ADDRESS`** | 15 | **100.00%** (15/15) [79.61%, 100.00%] | **100.00%** (15/15) [79.61%, 100.00%] | Regex Presidio bersifat *language-agnostic* dan mengenali 100% pola surel secara sempurna. |

---

## 3. Pembahasan dan Batasan Lingkup

1. **Robustness Model IndoBERT**:
   Meskipun IndoBERT (`cahya/bert-base-indonesian-NER`) dilatih secara spesifik untuk Bahasa Indonesia, korpus prapelatihan IndoBERT tetap terpapar kosakata dan nama-nama internasional. Model mampu mendeteksi nama orang berbahasa Inggris tanpa degradasi *recall* yang berarti.
2. **Keterbatasan Lingkup Formal**:
   Meskipun hasil pada 50 prompt ini menunjukkan angka yang sangat tinggi (Partial Recall 100%), hasil ini **TIDAK diklaim sebagai kapabilitas resmi sistem**, karena sistem AI-PromptSecurity dirancang, dituning, dan diverifikasi batas keamanannya untuk konteks Indonesia (sesuai dokumen spesifikasi Proyek II).
