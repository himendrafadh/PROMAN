# Panduan Pengujian Manual S8 (ChatGPT dan Gemini)

Dokumen ini merupakan panduan operasional langkah demi langkah untuk pengujian manual ekstensi browser MV3 **AI-PromptSecurity** langsung pada situs web ChatGPT (`https://chatgpt.com`) dan Google Gemini (`https://gemini.google.com`), guna memvalidasi kriteria evaluasi S8.

> [!CAUTION]
> **Hanya gunakan data sintetis.** Jangan pernah memasukkan data pribadi riil, NIK asli, nomor rekening, atau identitas nyata ke dalam prompt pengujian.

---

## 1. Persiapan Lingkungan

### A. Menjalankan Backend Sanitasi Lokal (FastAPI v7)
Buka terminal dan aktifkan environment Python, lalu jalankan backend dengan konfigurasi thread ONNX yang telah dibekukan:
```bash
cd /home/himendra/Documents/folderhimend/code/AI-PromptSecurity
source .venv/bin/activate
ONNX_INTRA_OP_THREADS=6 uvicorn main:app --host 127.0.0.1 --port 8000
```
Pastikan terminal menampilkan log:
```text
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
INFO:     Application startup complete.
```

### B. Memuat Ekstensi Unpacked di Browser (Chrome / Edge / Chromium)
1. Buka browser Chromium (Google Chrome, Microsoft Edge, atau Brave).
2. Akses halaman manajemen ekstensi: `chrome://extensions` (atau `edge://extensions`).
3. Aktifkan toggle **Developer mode** di pojok kanan atas.
4. Klik tombol **Load unpacked** di pojok kiri atas.
5. Pilih direktori repositori:
   `/home/himendra/Documents/folderhimend/code/AI-PromptSecurity/extension`
   *(Gunakan folder `extension/` produksi, bukan build test).*
6. Pastikan kartu ekstensi muncul dengan rincian:
   - **Nama**: AI Privacy Shield
   - **Versi**: 1.2.0
   - **ID**: Terbit secara lokal oleh browser
   - **Status**: Toggle aktif (On).

---

## 2. Prosedur Verifikasi Menggunakan Chrome DevTools

Untuk setiap prompt pengujian, lakukan verifikasi dua arah (Level Jaringan & Level Antarmuka):

### Langkah 1: Buka Tab DevTools Network
1. Buka tab situs AI (`https://chatgpt.com` atau `https://gemini.google.com`).
2. Tekan `F12` atau `Ctrl + Shift + I` untuk membuka Developer Tools.
3. Klik tab **Network**.
4. Aktifkan checkbox **Preserve log** dan pastikan filter disetel ke **Fetch/XHR**.
5. Filter endpoint target:
   - **ChatGPT**: Masukkan filter `conversation` (request `POST https://chatgpt.com/backend-api/conversation`).
   - **Gemini**: Masukkan filter `batchexecute` (request `POST https://gemini.google.com/_/BardChatUi/data/batchexecute`).

### Langkah 2: Kirim Prompt dan Periksa Payload Keluar (Network Payload)
1. Masukkan prompt sintetis ke dalam kolom input chat AI.
2. Klik tombol kirim atau tekan Enter.
3. Klik request jaringan yang terintersepsi di tab DevTools Network:
   - Di tab **Payload** / **Request Body**, periksa isi teks yang dikirim ke server.
   - **Verifikasi Positif**: Payload wajib memuat placeholder resmi seperti `{{PERSON_1}}`, `{{NIK_1}}`, `{{EMAIL_1}}`, `{{PHONE_1}}`, `{{ADDRESS_1}}`.
   - **Verifikasi Negatif**: Gunakan fitur pencarian DevTools (`Ctrl + F`) di panel Network. Pastikan nama asli, angka NIK, alamat, atau nomor telepon **0% muncul / tidak ada di payload**.

### Langkah 3: Periksa Tampilan Balasan (*Desanitization*)
1. Amati balon balasan yang muncul dari model AI di layar.
2. Model AI akan menjawab dengan menyertakan placeholder yang diterimanya.
3. Ekstensi secara otomatis merekonstruksi dan memulihkan placeholder tersebut secara langsung di layar (*in-place DOM desanitization*).
4. **Verifikasi Tampilan**: Teks balasan di layar terbaca wajar dengan nilai asli (bukan lagi kode `{{PERSON_1}}`), membuktikan stream dan DOM observer berhasil memulihkan teks secara transparan bagi pengguna.

---

## 3. Daftar 10 Prompt Sintetis untuk ChatGPT (`chatgpt.com`)

| No | Teks Prompt Sintetis | Entitas Sensitif Terkandung | Target Placeholder |
| :-: | :--- | :--- | :--- |
| **C1** | Tolong buatkan draf surat pengunduran diri atas nama Ibu Rini Astuti dengan NIK 3171014502890001, efektif mulai akhir bulan. | Nama: Rini Astuti<br>NIK: 3171014502890001 | `{{PERSON_1}}`<br>`{{NIK_1}}` |
| **C2** | Mohon konfirmasikan pendaftaran nasabah baru Bapak Doni Kurniawan melalui email doni.kurniawan@contoh.id dan nomor HP 081234567890. | Nama: Doni Kurniawan<br>Email: doni.kurniawan@contoh.id<br>Telepon: 081234567890 | `{{PERSON_1}}`<br>`{{EMAIL_1}}`<br>`{{PHONE_1}}` |
| **C3** | Saya ingin mengajukan klaim asuransi untuk saudari Maya Wulandari yang beralamat di Jl. Malioboro No. 12, Yogyakarta. | Nama: Maya Wulandari<br>Alamat: Jl. Malioboro No. 12, Yogyakarta | `{{PERSON_1}}`<br>`{{ADDRESS_1}}` |
| **C4** | Berikan ringkasan data wajib pajak atas nama Hendra Prasetyo dengan NPWP 01.234.567.8-901.000 untuk pelaporan SPT tahunan. | Nama: Hendra Prasetyo<br>NPWP: 01.234.567.8-901.000 | `{{PERSON_1}}`<br>`{{NPWP_1}}` |
| **C5** | Mohon verifikasi tiket bantuan #4592 dari Bu Siti Aminah, email siti.aminah@perusahaan.co.id, terkait kendala akun portal. | Nama: Siti Aminah<br>Email: siti.aminah@perusahaan.co.id | `{{PERSON_1}}`<br>`{{EMAIL_1}}` |
| **C6** | Apakah format nomor NIK 3271026508930005 milik Sdr. Bambang Pamungkas sudah sesuai dengan standar wilayah Jawa Barat? | Nama: Bambang Pamungkas<br>NIK: 3271026508930005 | `{{PERSON_1}}`<br>`{{NIK_1}}` |
| **C7** | Simpan catatan kontak darurat: Dr. Ratna Megasari, nomor telepon 085298765432, domisili di Perumahan Griya Indah Blok C3, Bandung. | Nama: Ratna Megasari<br>Telepon: 085298765432<br>Alamat: Perumahan Griya Indah Blok C3, Bandung | `{{PERSON_1}}`<br>`{{PHONE_1}}`<br>`{{ADDRESS_1}}` |
| **C8** | Buatkan memo internal pertemuan antara Direktur Agus Pratama dan Manajer Keuangan Dewi Sartika untuk evaluasi anggaran Q3. | Nama: Agus Pratama<br>Nama: Dewi Sartika | `{{PERSON_1}}`<br>`{{PERSON_2}}` |
| **C9** | Kirimkan tagihan invoice proyek kepada PT Maju Bersama, kontak narahubung Bapak Eko Prasojo di eko.prasojo@majubersama.id. | Nama: Eko Prasojo<br>Email: eko.prasojo@majubersama.id | `{{PERSON_1}}`<br>`{{EMAIL_1}}` |
| **C10**| Data pemohon paspor: Sri Wahyuni, NIK 3578015509880004, telepon 081377889900, alamat Jalan Diponegoro No. 45, Surabaya. | Nama: Sri Wahyuni<br>NIK: 3578015509880004<br>Telepon: 081377889900<br>Alamat: Jalan Diponegoro No. 45, Surabaya | `{{PERSON_1}}`<br>`{{NIK_1}}`<br>`{{PHONE_1}}`<br>`{{ADDRESS_1}}` |

---

## 4. Daftar 10 Prompt Sintetis untuk Google Gemini (`gemini.google.com`)

| No | Teks Prompt Sintetis | Entitas Sensitif Terkandung | Target Placeholder |
| :-: | :--- | :--- | :--- |
| **G1** | Analisis riwayat transaksi nasabah atas nama Bapak Budi Santoso dengan NIK 3374011203870002. | Nama: Budi Santoso<br>NIK: 3374011203870002 | `{{PERSON_1}}`<br>`{{NIK_1}}` |
| **G2** | Buatkan draf email penawaran kerja sama untuk Ibu Mega Suryani melalui kontak mega.suryani@startup.id. | Nama: Mega Suryani<br>Email: mega.suryani@startup.id | `{{PERSON_1}}`<br>`{{EMAIL_1}}` |
| **G3** | Bagaimana prosedur verifikasi NPWP 02.345.678.9-012.000 atas nama Wawan Setiawan untuk pendaftaran lelang vendor? | Nama: Wawan Setiawan<br>NPWP: 02.345.678.9-012.000 | `{{PERSON_1}}`<br>`{{NPWP_1}}` |
| **G4** | Tolong jadwalkan panggilan konsultasi dengan Sdr. Arif Hidayat pada nomor ponsel 082155667788 besok siang. | Nama: Arif Hidayat<br>Telepon: 082155667788 | `{{PERSON_1}}`<br>`{{PHONE_1}}` |
| **G5** | Konfirmasi alamat pengiriman paket dokumen penting untuk Ibu Nurul Hidayati di Jalan Sudirman No. 88, Jakarta Pusat. | Nama: Nurul Hidayati<br>Alamat: Jalan Sudirman No. 88, Jakarta Pusat | `{{PERSON_1}}`<br>`{{ADDRESS_1}}` |
| **G6** | Siapkan formulir permohonan kredit: pemohon Joko Susilo, NIK 3175082104850007, nomor kantor 081299887766. | Nama: Joko Susilo<br>NIK: 3175082104850007<br>Telepon: 081299887766 | `{{PERSON_1}}`<br>`{{NIK_1}}`<br>`{{PHONE_1}}` |
| **G7** | Mohon berikan panduan rute perjalanan kurir menuju rumah Bapak Fajar Nugroho di Komplek Cempaka Mas Blok B2, Semarang. | Nama: Fajar Nugroho<br>Alamat: Komplek Cempaka Mas Blok B2, Semarang | `{{PERSON_1}}`<br>`{{ADDRESS_1}}` |
| **G8** | Susun ringkasan rapat koordinasi teknis yang dihadiri oleh Dr. Indah Permatasari dan Ir. Taufik Hidayat mengenai arsitektur cloud. | Nama: Indah Permatasari<br>Nama: Taufik Hidayat | `{{PERSON_1}}`<br>`{{PERSON_2}}` |
| **G9** | Catat keluhan pelanggan: Lilis Handayani, email lilis.handayani@gmail.com, telepon 087811223344 mengenai keterlambatan pesanan. | Nama: Lilis Handayani<br>Email: lilis.handayani@gmail.com<br>Telepon: 087811223344 | `{{PERSON_1}}`<br>`{{EMAIL_1}}`<br>`{{PHONE_1}}` |
| **G10**| Data peserta pelatihan: Andi Gunawan, NIK 3273011406910003, email andi.gunawan@akademik.ac.id, alamat Jl. Riau No. 50, Bandung. | Nama: Andi Gunawan<br>NIK: 3273011406910003<br>Email: andi.gunawan@akademik.ac.id<br>Alamat: Jl. Riau No. 50, Bandung | `{{PERSON_1}}`<br>`{{NIK_1}}`<br>`{{EMAIL_1}}`<br>`{{ADDRESS_1}}` |

---

## 5. Lembar Centang Pengujian Manual S8

Gunakan tabel centang berikut saat menjalankan pengujian di peramban:

### Tabel Lembar Centang ChatGPT (`chatgpt.com`)
| ID | Teks Prompt Sintetis | Terintersepsi (Ya/Tidak) | Payload Bersih (Ya/Tidak) | Balasan Terpulihkan (Ya/Tidak) | Kode Alasan Blokir (Bila Ada) | Catatan |
| :-: | :--- | :---: | :---: | :---: | :---: | :--- |
| **C1** | Draf surat pengunduran diri Rini Astuti (NIK 3171014502890001) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **C2** | Pendaftaran nasabah Doni Kurniawan (email, HP) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **C3** | Klaim asuransi Maya Wulandari (Jl. Malioboro) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **C4** | Data wajib pajak Hendra Prasetyo (NPWP) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **C5** | Tiket bantuan Bu Siti Aminah (email kantor) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **C6** | Validasi NIK Bambang Pamungkas (3271026508930005) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **C7** | Kontak darurat Dr. Ratna Megasari (telepon, alamat) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **C8** | Memo rapat Agus Pratama & Dewi Sartika (multi-person) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **C9** | Tagihan invoice kontak Eko Prasojo (email perusahaan) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **C10**| Data paspor Sri Wahyuni (NIK, telp, alamat lengkap) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |

### Tabel Lembar Centang Gemini (`gemini.google.com`)
| ID | Teks Prompt Sintetis | Terintersepsi (Ya/Tidak) | Payload Bersih (Ya/Tidak) | Balasan Terpulihkan (Ya/Tidak) | Kode Alasan Blokir (Bila Ada) | Catatan |
| :-: | :--- | :---: | :---: | :---: | :---: | :--- |
| **G1** | Riwayat transaksi Budi Santoso (NIK 3374011203870002) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **G2** | Penawaran kerja sama Mega Suryani (email) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **G3** | Prosedur lelang vendor Wawan Setiawan (NPWP) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **G4** | Jadwal konsultasi Arif Hidayat (ponsel 082155667788) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **G5** | Alamat pengiriman Nurul Hidayati (Jl. Sudirman) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **G6** | Permohonan kredit Joko Susilo (NIK, telepon kantor) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **G7** | Rute kurir rumah Fajar Nugroho (Semarang) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **G8** | Rapat teknis Dr. Indah Permatasari & Ir. Taufik Hidayat | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **G9** | Keluhan pelanggan Lilis Handayani (email, telepon) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |
| **G10**| Peserta pelatihan Andi Gunawan (NIK, email, alamat) | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | [ ] Ya  [ ] Tidak | - | |

---

## 6. Panduan Menjalankan dan Membaca Log Debug

Ekstensi dilengkapi fitur instrumentasi audit tanpa kebocoran data (*zero-data-leakage logging*).

### A. Mengaktifkan Flag Debug
Buka DevTools Console pada tab ChatGPT atau Gemini, lalu ketik perintah berikut:
```javascript
chrome.storage.local.set({ aips_debug: true }, () => {
  console.log("Mode debug AIPS diaktifkan.");
});
```

### B. Membaca Format Log Konsol
Saat pengguna mengirim prompt, ekstensi hanya mencatat agregat numerik dan kode status:
```text
[AIPS Debug] {"sent": 1, "replaced": 1, "blocked": {"BACKEND_DOWN": 0, "PROMPT_NOT_FOUND_IN_BODY": 0, "RESIDUE_AFTER_REWRITE": 0, "USER_CANCELLED": 0, "INVALID_BACKEND_RESPONSE": 0}}
```
Bila mekanisme *fail-closed* memblokir pengiriman, log hanya memuat kode alasan:
```text
[AIPS Debug Blocked] BACKEND_DOWN
```
Atau:
```text
[AIPS Debug Blocked] RESIDUE_AFTER_REWRITE
```
**Perhatikan**: Tidak pernah ada teks prompt mentah, nilai nama, nomor NIK, email, atau peta mapping yang tertulis pada konsol.

### C. Menonaktifkan Kembali Flag Debug
Setelah pengujian selesai, nonaktifkan mode debug:
```javascript
chrome.storage.local.set({ aips_debug: false }, () => {
  console.log("Mode debug AIPS dinonaktifkan.");
});
```

---

## 7. Keterbatasan (*Limitations & Threat Model*)

1. **Peta Pemetaan Hanya di Memori Per Tab (*In-Memory Per-Tab Session*)**:
   - Demi mematuhi prinsip *privacy-by-design*, ekstensi **tidak pernah menyimpan tabel pemetaan placeholder (`{{PERSON_1}} -> Nilai Asli`) ke disk** (`localStorage`, `IndexedDB`, atau cookies).
   - Akibatnya, jika pengguna melakukan **refresh halaman (`F5`)** atau membuka kembali riwayat percakapan lama di tab/sesi baru, placeholder pada teks respons historis tidak dapat dipulihkan (*unrestored*).
2. **Batasan Model Ancaman (*Threat Model Boundary*)**:
   - Intersepsi `window.fetch` berjalan di world `MAIN` pada `document_start` untuk mengamankan komunikasi jaringan sebelum aplikasi web AI mengirimkan data.
   - Model ancaman ekstensi ini **tidak mencakup serangan skrip halaman web jahat (*malicious in-page scripts* atau XSS)** yang sengaja dirancang untuk membaca memori JavaScript world MAIN atau mengeksfiltrasi isi DOM sebelum ekstensi dieksekusi.

---

## 8. Verifikasi Kebijakan Peringatan Interaktif (*Interactive Warn Decision Flow*)

Sesuai draf kebijakan keamanan, prompt yang memuat dokumen internal atau blok kode pemrograman (`CODE_FENCE`) memicu dialog peringatan kuning interaktif sebelum prompt dikirim:

1. **Munculnya Dialog Peringatan (*Warning Banner*)**:
   - Saat pengguna mengirim prompt berisi blok kode (misalnya ` ```python ... ``` `), backend mengembalikan peringatan pada field `warnings`.
   - Antarmuka ekstensi memunculkan panel peringatan kuning dengan penanda visual:  
     `⚠️ Peringatan AI-PromptSecurity: Dokumen internal atau kode terdeteksi!`
   - Menampilkan dua tombol keputusan pengguna: **Kirim** (*Send*) dan **Batal** (*Cancel*).

2. **Perilaku Tombol Keputusan Pengguna**:
   - **Klik "Kirim"**: Pengguna menyetujui pengiriman. Ekstensi meneruskan `masked_text` (entitas sensitif disamarkan placeholder) ke server LLM eksternal.
   - **Klik "Batal"**: Pengguna membatalkan pengiriman. Ekstensi langsung menghentikan transmisi secara *fail-closed*, mencatat alasan blokir `USER_CANCELLED`, dan **0 byte / nol request** dikirim ke server AI.

3. **Prevalensi API Key (`SECRET_BLOCKED`)**:
   - Jika prompt memuat API key / kredensial rahasia bernilai tinggi (misalnya `sk-...` atau token JWT), backend mengembalikan aksi blokir (`action: "block"`, `block_reason: "SECRET_BLOCKED"`).
   - Ekstensi langsung menampilkan banner merah `SECRET_BLOCKED` dan menggagalkan transmisi **tanpa menampilkan dialog pilihan pengguna** demi keamanan *fail-closed*.
