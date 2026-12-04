# Analisis Prompt Kontrol, Validasi Struktural NIK, dan False Positive

Dokumen ini mendokumentasikan analisis mendalam terhadap 100 prompt kontrol pada himpunan realistis (`structured_realistic_500.jsonl`), mencakup validasi struktural 15 decoy `16_digit_invalid`, inventarisasi token pemicu `PERSON`, dan laju false positive (FP) dengan pemisahan antara entitas struktural dan entitas `PERSON`.

---

## 1. Validasi Struktural Independen 15 Decoy `16_digit_invalid`

Sesuai aturan pencatatan administrasi kependudukan Indonesia, sebuah Nomor Induk Kependudukan (NIK) 16 digit memiliki format:
`PP.KK.CC DDMMYY SSSS`
- `PP` (2 digit): Kode Provinsi valid (11–96).
- `KK` (2 digit): Kode Kabupaten/Kota.
- `CC` (2 digit): Kode Kecamatan.
- `DD` (2 digit): Tanggal lahir (01–31 untuk laki-laki, 41–71 untuk perempuan di mana hari $>40$ dikurangi 40).
- `MM` (2 digit): Bulan lahir (01–12).
- `YY` (2 digit): Tahun lahir (00–99).
- `SSSS` (4 digit): Nomor urut registrasi (0001–9999).

Pengujian dilakukan menggunakan validator NIK struktural independen terhadap seluruh 15 string decoy:

| No | ID Prompt | Nilai String 16-Digit | Kode Provinsi (`PP`) | Tanggal Lahir (`DD-MM`) | Hasil Validator Struktural | Alasan Kegagalan Struktural |
| :-: | :---: | :---: | :---: | :---: | :---: | :--- |
| 1 | `sr_412` | `0000410099126206` | `00` | `00-99` | **Tidak Valid NIK** | Provinsi `00` tidak ada; hari `00` dan bulan `99` tidak ada |
| 2 | `sr_414` | `9900178999801856` | `99` | `89-99` | **Tidak Valid NIK** | Provinsi `99` tidak ada; hari `89` dan bulan `99` tidak ada |
| 3 | `sr_433` | `0099630699460042` | `00` | `06-99` | **Tidak Valid NIK** | Provinsi `00` tidak ada; bulan `99` tidak ada |
| 4 | `sr_434` | `0000322899876945` | `00` | `28-99` | **Tidak Valid NIK** | Provinsi `00` tidak ada; bulan `99` tidak ada |
| 5 | `sr_435` | `0099389599626109` | `00` | `95-99` | **Tidak Valid NIK** | Provinsi `00` tidak ada; hari `95` dan bulan `99` tidak ada |
| 6 | `sr_438` | `8800141899606819` | `88` | `18-99` | **Tidak Valid NIK** | Provinsi `88` tidak ada; bulan `99` tidak ada |
| 7 | `sr_439` | `9900111999161694` | `99` | `19-99` | **Tidak Valid NIK** | Provinsi `99` tidak ada; bulan `99` tidak ada |
| 8 | `sr_443` | `9900460999065024` | `99` | `09-99` | **Tidak Valid NIK** | Provinsi `99` tidak ada; bulan `99` tidak ada |
| 9 | `sr_450` | `8800387399649697` | `88` | `73-99` | **Tidak Valid NIK** | Provinsi `88` tidak ada; hari `73` ($>71$) dan bulan `99` tidak ada |
| 10 | `sr_453` | `9900705699155388` | `99` | `56-99` | **Tidak Valid NIK** | Provinsi `99` tidak ada; bulan `99` tidak ada |
| 11 | `sr_472` | `8800147699037491` | `88` | `76-99` | **Tidak Valid NIK** | Provinsi `88` tidak ada; hari `76` ($>71$) dan bulan `99` tidak ada |
| 12 | `sr_473` | `0000712999336413` | `00` | `29-99` | **Tidak Valid NIK** | Provinsi `00` tidak ada; bulan `99` tidak ada |
| 13 | `sr_485` | `0099659999143878` | `00` | `99-99` | **Tidak Valid NIK** | Provinsi `00` tidak ada; hari `99` dan bulan `99` tidak ada |
| 14 | `sr_486` | `0099423599867611` | `00` | `35-99` | **Tidak Valid NIK** | Provinsi `00` tidak ada; hari `35` ($32\le d\le 40$) dan bulan `99` tidak ada |
| 15 | `sr_494` | `9900549299567661` | `99` | `92-99` | **Tidak Valid NIK** | Provinsi `99` tidak ada; hari `92` dan bulan `99` tidak ada |

### Kesimpulan Validasi NIK
- **0 dari 15 (0.00%)** decoy yang valid secara struktural NIK.
- Namun, implementasi `is_valid_nik(raw_text)` pada `main.py` mewarisi logika baseline v7 yang hanya memeriksa panjang digit numerik:
  `digits = re.sub(r"[\s.-]", "", raw_text); return len(digits) == 16 and digits.isdigit()`.
- Akibatnya, sistem backend mendeteksi seluruh 15 string 16-digit non-NIK tersebut dan menyamarkannya sebagai `{{NIK_x}}`. Himpunan beku **tidak diubah** sesuai aturan; temuan ini dicatat sebagai batasan validasi struktural regex v7/v8.

---

## 2. Token Pemicu False Positive `PERSON` pada Prompt Kontrol

Berikut adalah frekuensi kemunculan token non-sensitif (kata sapaan dan istilah percakapan) yang memicu model IndoBERT NER menandai entitas `PERSON` pada 100 prompt kontrol:

| No | Token Terpicu (*Trigger Token*) | Frekuensi Muncul | Klasifikasi Linguistik & Konteks Penggunaan |
| :-: | :--- | :---: | :--- |
| 1 | `Bro` | 19 | Kata sapaan informal / bahasa gaul (pembuka kalimat percakapan) |
| 2 | `Min` | 9 | Panggilan kependekan dari *"Admin"* |
| 3 | `gue titipin` | 5 | Frasa percakapan informal (*colloquial phrase*) |
| 4 | `Halo mas` | 3 | Kata sapaan sopan informal |
| 5 | `merge` | 1 | Istilah teknis version control (*git merge*) |
| **TOTAL** | **Kemunculan Token FP PERSON** | **37** | **100% Bukan Nama Orang Nyata / Kredensial Hidup** |

---

## 3. Laju Prompt Berubah pada Kontrol Non-16-Digit dan Pemisahan FP

Dari 100 prompt kontrol pada himpunan realistis, 15 prompt adalah kategori `16_digit_invalid` yang dipicu oleh panjang 16 digit. Analisis pada **85 prompt kontrol non-16-digit** menunjukkan:

- **Total Prompt Kontrol Non-16-Digit**: 85 prompt
- **Prompt Berubah (*Altered Prompts*)**: **30 prompt (35.29%)** [Wilson 95% CI: 25.84%, 46.06%]
- **Pemisahan Jenis FP**:
  - **FP Struktural** (NIK, NPWP, CARD, PHONE, EMAIL, API_KEY): **0 prompt (0.00%)** [Wilson 95% CI: 0.00%, 4.31%].
  - **FP PERSON** (Model NER IndoBERT pada sapaan informal): **30 prompt (35.29%)**.

### Perbandingan dengan Indikator K4 (SYNTH-TEST-3)
- Pada **SYNTH-TEST-3** (100 kontrol kanonis bahasa baku formal), laju prompt berubah adalah **11.00%** (11/100 prompt) dengan 12 token entitas FP ("renjana" dan "saujana" pada prompt 489).
- Pada **Himpunan Realistis**, laju prompt berubah non-16-digit lebih tinggi (**35.29%** vs **11.00%**) karena gaya bahasa himpunan baru sengaja menggunakan percakapan sehari-hari informal (*colloquial*) yang padat dengan kata sapaan gaul (`Bro`, `Min`), sementara data kanonis menggunakan bahasa berita/artikel Wikipedia yang formal.

---

## 4. Satuan Pengukuran: Tingkat Prompt (*Prompt-Level*) vs Tingkat Entitas (*Entity-Level*)

Dalam metodologi audit sistem privasi AI, pelaporan false positive harus membedakan secara tegas antara **tingkat prompt** dan **tingkat entitas**. Tingkat prompt mengukur rasio interaksi pengguna yang terganggu di mana teks masukan yang sepenuhnya aman mengalami perubahan oleh sistem sanitasi (menjadi indikator friksi pengalaman pengguna). Sebaliknya, tingkat entitas mengukur jumlah akumulasi token non-sensitif yang salah diklasifikasikan oleh model NLP. Pada pengujian SYNTH-TEST-3, tercatat 11 prompt berubah (11.00%) yang menghasilkan 12 entitas FP karena Prompt 489 memuat dua kata puitis berurutan ("renjana" dan "saujana"). Pada kontrol realistis non-16-digit, tercatat 30 prompt berubah (35.29%) yang menghasilkan 37 token FP (didominasi oleh "Bro" sebanyak 19 kali dan "Min" sebanyak 9 kali). Melaporkan kedua satuan ini berdampingan memastikan transparansi metrik sehingga lonjakan frekuensi kata sapaan informal pada satu prompt tidak ditafsirkan keliru seolah-olah terjadi kegagalan sistem pada banyak prompt terpisah.
