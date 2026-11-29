# AI Privacy Shield - AI Prompt Security

> Real-time PII masking & privacy guard for ChatGPT dan Google Gemini, sepenuhnya lokal.

**AI Privacy Shield** adalah ekstensi browser Manifest V3 yang bekerja bersama backend FastAPI lokal dan Microsoft Presidio. Prompt disadap di browser, dikirim ke backend lokal untuk disamarkan, lalu prompt yang sudah dianonimkan dikirim ke ChatGPT/Gemini. Respons AI yang mengandung placeholder dikembalikan ke nilai asli hanya di antarmuka pengguna.

Arsitektur ini **tidak memakai mitmproxy, VM Ubuntu, VirtualBox, atau server perantara eksternal**. Semua pemrosesan PII berjalan di komputer pengguna.

---

## Arsitektur

```text
Browser (ChatGPT / Gemini)
        |
        |  prompt asli
        v
Chrome Extension (content.js)
        |
        |  POST /sanitize
        v
FastAPI lokal (127.0.0.1:8000)
        |
        v
Microsoft Presidio + spaCy
        |
        |  masked_text
        v
Chrome Extension
        |
        |  prompt teranonimkan
        v
ChatGPT / Gemini
```

Pemetaan placeholder ke nilai asli disimpan sementara di memori content script dan dipakai untuk de-anonimisasi tampilan respons.

---

## Fitur

- Intersepsi prompt sebelum dikirim ke AI.
- Deteksi dan masking PII Indonesia:
  - NIK 16 digit
  - NPWP format lama 15 digit dan format baru 16 digit
  - Nomor HP Indonesia (`+62`, `62`, `08`)
  - Alamat Indonesia berbasis awalan `Jl.`, `Jalan`, `Gg.`, `Gang`, `Blok`
- Deteksi entitas Presidio bawaan: `PERSON` dan `EMAIL_ADDRESS`.
- Placeholder memakai kurung siku: `[PERSON]`, `[ID_NIK]`, `[ID_NPWP]`, `[ID_PHONE]`, `[ID_ADDRESS]`, `[EMAIL_ADDRESS]`.
- De-anonimisasi respons AI secara lokal menggunakan `MutationObserver`.
- Fail-closed: jika backend lokal tidak aktif, prompt dibatalkan.

---

## Struktur Direktori

```text
AI Prompt Security/
├── main.py
├── requirements.txt
├── README.md
├── .gitignore
├── extension/
│   ├── manifest.json
│   ├── background.js
│   ├── content_main.js
│   ├── content_isolated.js
│   ├── ui/
│   └── popup/
├── skrip_dataset.py
├── dataset_sintetis.csv
└── dataset_indonlu.py
```

---

## Prasyarat

- Python 3.10 atau lebih baru
- Google Chrome atau Microsoft Edge versi terbaru
- Git

---

## 1. Menjalankan Backend Lokal

```powershell
cd "AI Prompt Security"

python -m venv .venv
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
python -m spacy download xx_ent_wiki_sm

uvicorn main:app --reload --port 8000
```

Backend tersedia di:

- API: `http://127.0.0.1:8000`
- Swagger UI: `http://127.0.0.1:8000/docs`
- Endpoint sanitasi: `POST http://127.0.0.1:8000/sanitize`

Jika Extension ID yang dihasilkan Chrome di komputer Anda berbeda dari bawaan, atur variabel lingkungan `ALLOWED_EXTENSION_IDS` sebelum menjalankan `uvicorn` (mis. `$env:ALLOWED_EXTENSION_IDS="<extension-id-anda>"`).

Biarkan terminal backend tetap berjalan selama ekstensi digunakan.

---

## 2. Memasang Ekstensi di Chrome/Edge

1. Buka `chrome://extensions` atau `edge://extensions`.
2. Aktifkan **Developer mode**.
3. Klik **Load unpacked**.
4. Pilih folder `extension/` dari repositori ini.
5. Pastikan ekstensi **AI Privacy Shield** muncul dan aktif.
6. Buka tab baru ke `https://chatgpt.com` atau `https://gemini.google.com`.
7. Buka DevTools Console dan pastikan muncul log:

```text
[AI Privacy Shield] aktif! Sedang memantau kolom chat...
```

---

## 3. Cara Menggunakan

1. Pastikan backend lokal berjalan.
2. Buka ChatGPT atau Gemini.
3. Tulis prompt yang mengandung data pribadi, misalnya:

```text
Tolong buatkan surat untuk Budi Santoso dengan NIK 3201234567890001,
NPWP 12.345.678.9-123.000, dan hubungi via wa 081234567890.
```

4. Tekan **Enter** atau klik tombol kirim.
5. Ekstensi akan:
   - menghentikan pengiriman prompt asli,
   - memanggil backend lokal,
   - mengganti isi kolom dengan teks yang sudah disamarkan,
   - mengirim prompt teranonimkan ke AI.
6. Prompt yang dikirim ke AI berisi placeholder seperti:

```text
Tolong buatkan surat untuk [PERSON] dengan NIK [ID_NIK],
NPWP [ID_NPWP], dan hubungi via wa [ID_PHONE].
```

7. Saat respons AI muncul, placeholder dikembalikan menjadi nilai asli hanya di tampilan browser.

---

## 4. Popup Ekstensi & Pemulihan Respons

Klik ikon ekstensi untuk membuka popup bergaya Apple (mendukung mode terang dan gelap):

- **Lindungi prompt**: aktif/nonaktifkan penyamaran.
- **Pulihkan otomatis**: nilai asli ditampilkan kembali di jawaban AI, hanya di layarmu.
- **Pulihkan respons sekarang**: pindai ulang halaman dan pulihkan placeholder yang masih tersisa, bahkan saat pemulihan otomatis mati.
- **Hapus pemetaan**: buang pemetaan placeholder percakapan dari memori tab.
- **Ringkasan sesi**: jumlah prompt dikirim, disamarkan, dan diblokir di tab aktif.
- Popup hanya menerima angka. Nilai asli dan teks prompt tidak pernah keluar dari halaman.

Pemetaan tetap hanya di memori tab dan hilang saat halaman dimuat ulang.

---

## Alur Data & Keamanan

- Prompt asli tidak dikirim langsung ke penyedia AI.
- Prompt asli hanya dikirim ke backend lokal `127.0.0.1:8000`.
- Yang dikirim ke ChatGPT/Gemini adalah `masked_text`.
- Pemetaan placeholder disimpan di memori content script dan hilang saat halaman di-reload.
- Jika backend tidak aktif atau gagal merespons, prompt dibatalkan dan pengguna melihat notifikasi error.
- Tidak ada proxy eksternal, VM, atau layanan cloud tambahan.

---

## Contoh API

**Request:**

```json
{
  "text": "NIK 3201234567890001, NPWP 12.345.678.9-123.000, HP +62 812-3456-7890."
}
```

**Response:**

```json
{
  "original_text": "NIK 3201234567890001, NPWP 12.345.678.9-123.000, HP +62 812-3456-7890.",
  "masked_text": "NIK [ID_NIK], NPWP [ID_NPWP], HP [ID_PHONE]."
}
```

---

## Pengujian Dataset

```powershell
python skrip_dataset.py
python dataset_indonlu.py
```

- `skrip_dataset.py` membuat dataset sintetis PII Indonesia.
- `dataset_indonlu.py` mengunduh data uji IndoNER dari IndoNLU.

---

## Tech Stack

- **Backend:** FastAPI, Uvicorn, Pydantic
- **NLP/Privacy:** Microsoft Presidio, spaCy (`xx_ent_wiki_sm`)
- **Extension:** Chrome Extension Manifest V3, Vanilla JavaScript
- **Testing:** Faker, Pandas, IndoNLU

---

## Batasan

- Selector DOM ChatGPT/Gemini dapat berubah sewaktu-waktu.
- Placeholder dengan tipe yang sama dan muncul lebih dari sekali dipulihkan secara best-effort berdasarkan urutan kemunculan.
- De-anonimisasi streaming bergantung pada struktur DOM situs.
- Ekstensi hanya aktif di `chatgpt.com` dan `gemini.google.com`.
- Backend harus berjalan di `127.0.0.1:8000`.

---

## Lisensi

Dikembangkan untuk keperluan akademik mata kuliah **Data & Network Security**.
