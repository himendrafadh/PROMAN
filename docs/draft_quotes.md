# Kutipan Resmi Draf Proyek II Kelompok 2 (4C-TNK)

Berkas Sumber: `Draft_Proyek_II_Kelompok2_4C-TNK.pdf`  
Status: Terverifikasi langsung dari dokumen PDF draf asli oleh pengguna.

---

### (Q1) Kebijakan Tindakan Tiga Tingkat
- **Lokasi Draf**: Bagian B.1 *Gambaran Solusi* (halaman 5) dan Bagian A.6 *Batasan Masalah* (halaman 3, poin 2).
- **Kutipan Kata Per Kata**:
  > "Kebijakan tindakan dibagi tiga: mask (data terstruktur dan identitas), warn (dokumen internal atau kode terdeteksi, pengguna memutuskan), dan block (kredensial atau rahasia bernilai tinggi)."

---

### (Q2) Komponen Deteksi Rahasia
- **Lokasi Draf**: Bagian B.3 *Tools yang Digunakan*, Tabel 2 (halaman 7), komponen Deteksi Rahasia.
- **Kutipan Kata Per Kata**:
  - **Alat**:
    > "detect-secrets / aturan gitleaks"
  - **Versi**:
    > "1.5.x (detect-secrets)"
  - **Fungsi**:
    > "Mendeteksi API key dan token berbasis pola dan entropi, serta heuristik deteksi blok kode untuk kebijakan peringatan (warn)"

---

### (Q3) Jenis Data yang Dilindungi & Kategori Data Uji
- **Lokasi Draf**: Bagian A.6 *Batasan Masalah* (halaman 3, poin 2) dan Bagian C.1 *Data Uji* (halaman 8).
- **Kutipan Kata Per Kata**:
  - **Jenis Data (A.6, hal. 3, poin 2)**:
    > "Jenis data yang dilindungi: nama orang, NIK, NPWP, alamat, email, nomor telepon (+62/08), nomor kartu, serta kredensial dan API key."
  - **Rincian Kategori Data Uji (C.1, hal. 8)**:
    > "identitas diri, kontak dan alamat, finansial, serta kredensial dan dokumen internal."

---

### (Q4) Skenario Pengujian S7: Variasi Format
- **Lokasi Draf**: Bagian C.2 *Skenario Uji*, Tabel 3, S7 (halaman 9).
- **Kutipan Kata Per Kata**:
  > "Variasi format: NIK dengan spasi/titik/tanda hubung, +62/08/0812-xxxx, NPWP berformat, angka ditulis dengan kata, nama huruf kecil semua, alamat singkatan (Jl., RT/RW, Kel./Kec.), prompt >1.024 karakter, dan teks kolokial."
