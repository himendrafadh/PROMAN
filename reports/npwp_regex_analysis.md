# Analisis Format Regex NPWP dan Pengujian Empiris 4 Format Sintetis

Dokumen ini menyajikan analisis teknis pola ekspresi reguler (regex) `NpwpRecognizer` pada [`main.py`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/main.py) serta hasil pengujian empiris terhadap 4 variasi format NPWP sintetis sesuai instruksi Tahap 14 Butir 4 (tanpa mengubah kode).

---

## 1. Analisis Pola Regex NPWP pada `main.py`

Pada `main.py` (baris 328–365), kelas `NpwpRecognizer` mendefinisikan tiga pola regex untuk mengenali Nomor Pokok Wajib Pajak:

1. **`npwp_15_digit`**:
   `r"\b\d{2}[ .-]?\d{3}[ .-]?\d{3}[ .-]?\d{1}[ .-]?\d{3}[ .-]?\d{3}\b"`
   - Format: 2 - 3 - 3 - 1 - 3 - **3** (total tepat 15 digit).
   - Mendukung pemisah titik, strip, spasi, atau tanpa pemisah.
2. **`npwp_16_digit_separated`**:
   `r"\b\d{4}[ .-]\d{4}[ .-]\d{4}[ .-]\d{4}\b"`
   - Format: 4 - 4 - 4 - 4 (total tepat 16 digit).
3. **`npwp_new_16_digit`**:
   `r"\b\d{16}\b"`
   - Format: 16 digit angka numerik kontinu tanpa tanda pemisah.

### Mengapa Pola `99.999.999.9-999.9999` (Pola 2-3-3-1-3-4) Tidak Cocok?
Pola `99.999.999.9-999.9999` memiliki susunan blok:
- Blok 1: 2 digit (`99.`)
- Blok 2: 3 digit (`999.`)
- Blok 3: 3 digit (`999.`)
- Blok 4: 1 digit (`9-`)
- Blok 5: 3 digit (`999.`)
- Blok 6: **4 digit** (`9999`)
Penyebab kegagalan pencocokan (*false negative*):
- Regex `npwp_15_digit` mewajibkan blok terakhir berisi tepat 3 digit (`\d{3}`), sehingga gagal karena blok terakhir memiliki 4 digit.
- Regex `npwp_16_digit_separated` mewajibkan pemisahan blok 4-4-4-4, sehingga gagal cocok dengan struktur 2-3-3-1-3-4.
- Regex `npwp_new_16_digit` mewajibkan 16 digit kontinu tanpa pemisah, sehingga gagal cocok karena adanya titik dan tanda strip.
- Akibatnya, seluruh 9 kasus NPWP format ini pada himpunan realistis tidak terdeteksi oleh recognizer dan lolos apa adanya ke teks keluar (bocor penuh).

---

## 2. Pengujian Empiris 4 Format NPWP Sintetis via Analyzer

Pengujian dijalankan langsung menggunakan mesin `analyzer` Presidio dari `main.py` di lingkungan virtualenv `.venv` tanpa mengubah kode aplikasi:

| No | Format Sintetis yang Diuji | Contoh Teks Input Uji | Status Deteksi | Tipe Entitas Terdeteksi & Skor |
| :-: | :--- | :--- | :---: | :--- |
| (i) | **16 digit bersambung berawalan 0** (Format DJP Badan: "0" + 15 digit lama) | `"NPWP perusahaan kami adalah 0123456789012345 tolong dicatat."` | **TERDETEKSI** | `ID_NIK` (score=1.00)<br>`ID_NPWP` (score=1.00 via `npwp_new_16_digit`) |
| (ii) | **15 digit berpemisah format lama** (Standar klasik DJP) | `"NPWP perusahaan kami adalah 01.234.567.8-901.234 tolong dicatat."` | **TERDETEKSI** | `ID_NPWP` (score=1.00 via `npwp_15_digit`) |
| (iii) | **"0" + format lama berpemisah** (`0 99.999.999.9-999.999`) | `"NPWP perusahaan kami adalah 0 01.234.567.8-901.234 tolong dicatat."` | **TERDETEKSI** | `ID_NPWP` (score=1.00 pada bagian 15 digit berpemisah) |
| (iv) | **Pola 2-3-3-1-3-4 dari himpunan baru** (`99.999.999.9-999.9999`) | `"NPWP perusahaan kami adalah 01.234.567.8-901.2345 tolong dicatat."` | **TIDAK TERDETEKSI** | *None* (0 recognizer cocok; teks diteruskan tanpa disanitasi) |

---

## 3. Catatan Regulasi Resmi DJP (pajak.go.id)

Sesuai dengan regulasi resmi Direktorat Jenderal Pajak (DJP) Kementerian Keuangan Republik Indonesia (PMK No. 112/PMK.03/2022 jo. PER-06/PJ/2024 yang berlaku penuh per 1 Juli 2024):
1. **Wajib Pajak Orang Pribadi**: Menggunakan NIK 16 digit.
2. **Wajib Pajak Badan, Instansi Pemerintah, dan Bukan Penduduk**: Menggunakan NPWP 16 digit yang dibentuk dengan menambahkan digit angka `"0"` di depan 15 digit NPWP lama (menjadi deretan 16 digit angka).
3. **Ketiadaan Format Pemisah Resmi 2-3-3-1-3-4**: DJP / portal resmi pajak.go.id **TIDAK PERNAH menerbitkan atau menetapkan format bertanda pemisah standar `2-3-3-1-3-4` (`99.999.999.9-999.9999`)**. Format tersebut merupakan konstruksi fiktif buatan penyusun dataset uji yang tidak mencerminkan format dokumen pajak resmi Indonesia.

Sesuai instruksi aturan penutupan, sistem dibiarkan apa adanya (**read-only, tidak ada perubahan kode**).
