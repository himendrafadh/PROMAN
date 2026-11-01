| Kelas kebocoran | Entitas gold | % dari bocor | % dari semua gold |
| --- | --- | --- | --- |
| i. tidak terdeteksi sama sekali | 75 | 51.4% | 14.8% |
| ii. terdeteksi sebagian (fragmen tertinggal) | 61 | 41.8% | 12.0% |
| iii. skor di bawah threshold (seluruh nama) | 10 | 6.8% | 2.0% |
| iv. dibuang postprocessing | 0 | 0.0% | 0.0% |
| **Total bocor** | 146 | 100% | 28.7% [25.0, 32.8] |

| Alasan fragmen tertinggal (kelas ii) | Entitas |
| --- | --- |
| tidak_terdeteksi | 46 |
| tidak_terdeteksi_label_lain | 13 |
| di_bawah_threshold | 2 |

| Posisi token yang tertinggal (kelas ii) | Token |
| --- | --- |
| awal | 33 |
| akhir | 28 |

Skor mentah fragmen/nama di bawah threshold (15 token): min 0.34, median 0.46, maks 0.49. Ini deskriptif; pemilihan ulang threshold tidak boleh memakai angka ini.

**Panjang nama (token)**

| Panjang nama (token) | Gold | Bocor | Rate [Wilson 95%] | i | ii | iii | iv |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2 | 508 | 146 | 28.7% [25.0, 32.8] | 75 | 61 | 10 | 0 |

**Jenis templat**

| Jenis templat | Gold | Bocor | Rate [Wilson 95%] | i | ii | iii | iv |
| --- | --- | --- | --- | --- | --- | --- | --- |
| colloquial | 166 | 64 | 38.6% [31.5, 46.1] | 36 | 24 | 4 | 0 |
| formal | 170 | 27 | 15.9% [11.2, 22.1] | 10 | 16 | 1 | 0 |
| mixed | 172 | 55 | 32.0% [25.5, 39.3] | 29 | 21 | 5 | 0 |

**Kategori prompt**

| Kategori prompt | Gold | Bocor | Rate [Wilson 95%] | i | ii | iii | iv |
| --- | --- | --- | --- | --- | --- | --- | --- |
| colloquial | 125 | 50 | 40.0% [31.8, 48.8] | 30 | 17 | 3 | 0 |
| formal | 127 | 21 | 16.5% [11.1, 24.0] | 7 | 14 | 0 | 0 |
| lowercase | 126 | 30 | 23.8% [17.2, 32.0] | 16 | 12 | 2 | 0 |
| mixed | 130 | 45 | 34.6% [27.0, 43.1] | 22 | 18 | 5 | 0 |

**Casing**

| Casing | Gold | Bocor | Rate [Wilson 95%] | i | ii | iii | iv |
| --- | --- | --- | --- | --- | --- | --- | --- |
| lower | 126 | 30 | 23.8% [17.2, 32.0] | 16 | 12 | 2 | 0 |
| normal | 382 | 116 | 30.4% [26.0, 35.2] | 59 | 49 | 8 | 0 |

**Ada gelar di depan nama**

| Ada gelar di depan nama | Gold | Bocor | Rate [Wilson 95%] | i | ii | iii | iv |
| --- | --- | --- | --- | --- | --- | --- | --- |
| tidak | 360 | 125 | 34.7% [30.0, 39.8] | 65 | 53 | 7 | 0 |
| ya | 148 | 21 | 14.2% [9.5, 20.7] | 10 | 8 | 3 | 0 |

**Penyebutan nama**

| Penyebutan nama | Gold | Bocor | Rate [Wilson 95%] | i | ii | iii | iv |
| --- | --- | --- | --- | --- | --- | --- | --- |
| kedua(extra) | 108 | 32 | 29.6% [21.8, 38.8] | 11 | 19 | 2 | 0 |
| pertama | 400 | 114 | 28.5% [24.3, 33.1] | 64 | 42 | 8 | 0 |

**Token akhir termasuk nama belakang umum (Putri/Raja/…)**

| Token akhir termasuk nama belakang umum (Putri/Raja/…) | Gold | Bocor | Rate [Wilson 95%] | i | ii | iii | iv |
| --- | --- | --- | --- | --- | --- | --- | --- |
| tidak | 358 | 89 | 24.9% [20.7, 29.6] | 41 | 41 | 7 | 0 |
| ya | 150 | 57 | 38.0% [30.6, 46.0] | 34 | 20 | 3 | 0 |

**Per templat (urut rate bocor)**

| Templat | Gold | Bocor | Rate |
| --- | --- | --- | --- |
| dev_colloquial_01 | 14 | 8 | 57.1% |
| dev_colloquial_08 | 20 | 10 | 50.0% |
| dev_mixed_07 | 14 | 7 | 50.0% |
| dev_colloquial_03 | 17 | 8 | 47.1% |
| dev_colloquial_04 | 17 | 8 | 47.1% |
| dev_mixed_05 | 18 | 8 | 44.4% |
| dev_colloquial_07 | 16 | 7 | 43.8% |
| dev_mixed_01 | 14 | 6 | 42.9% |
| dev_formal_06 | 17 | 7 | 41.2% |
| dev_colloquial_06 | 15 | 6 | 40.0% |
| dev_mixed_08 | 15 | 6 | 40.0% |
| dev_mixed_10 | 18 | 7 | 38.9% |
| dev_colloquial_02 | 17 | 6 | 35.3% |
| dev_colloquial_05 | 17 | 6 | 35.3% |
| dev_formal_01 | 18 | 6 | 33.3% |
| dev_mixed_02 | 18 | 6 | 33.3% |
| dev_formal_07 | 15 | 5 | 33.3% |
| dev_mixed_04 | 19 | 5 | 26.3% |
| dev_colloquial_09 | 16 | 4 | 25.0% |
| dev_mixed_03 | 19 | 4 | 21.1% |
| dev_mixed_09 | 18 | 3 | 16.7% |
| dev_mixed_06 | 19 | 3 | 15.8% |
| dev_formal_09 | 15 | 2 | 13.3% |
| dev_formal_08 | 18 | 2 | 11.1% |
| dev_formal_04 | 19 | 2 | 10.5% |
| dev_formal_05 | 15 | 1 | 6.7% |
| dev_formal_03 | 16 | 1 | 6.2% |
| dev_colloquial_10 | 17 | 1 | 5.9% |
| dev_formal_02 | 17 | 1 | 5.9% |
| dev_formal_10 | 20 | 0 | 0.0% |

**Contoh tiap kelas (8 pertama menurut ID)**

| Kelas | ID | Teks | Gold | Prediksi final yang beririsan | Skor mentah PERSON (<thr bila tidak lolos) |
| --- | --- | --- | --- | --- | --- |
| i.  | 0 | Mohon periksa data atas nama Ibu Sari Kusumo dan konfirmasikan hasilnya. Data A… | Asirwanda Bulan | — | — |
| i.  | 18 | Pihak yang bertanggung jawab adalah Nasim Sari dari divisi operasional. Data Ma… | Nasim Sari | — | — |
| i.  | 25 | Mohon verifikasi identitas Kezia Nababan sebelum proses persetujuan dilakukan. … | Kezia Nababan | — | — |
| i.  | 45 | Mohon verifikasi identitas Sdr. Laswi Wacana sebelum proses persetujuan dilakuk… | Laswi Wacana | — | — |
| i.  | 65 | Mohon verifikasi identitas Cagak Ratu sebelum proses persetujuan dilakukan. Dat… | Cagak Ratu | — | — |
| i.  | 86 | Berkas pendaftaran milik Bu Marsudi Lestari sudah kami terima dengan lengkap. | Marsudi Lestari | — | — |
| i.  | 98 | Pihak yang bertanggung jawab adalah Bu Pangeran Bulan dari divisi operasional. | Pangeran Bulan | — | — |
| i.  | 102 | eh, kamu udah kontak Cagak Putri belum? | Cagak Putri | — | — |
| ii. | 6 | Berkas pendaftaran milik Asmuni Dewi sudah kami terima dengan lengkap. Data Cen… | Asmuni Dewi | PERSON “Asmuni” 0.91 | “Asmuni” 0.91 |
| ii. | 6 | Berkas pendaftaran milik Asmuni Dewi sudah kami terima dengan lengkap. Data Cen… | Cengkir Pratama | PERSON “Pratama” 0.82 | “Pratama” 0.82 |
| ii. | 27 | Atas nama Labuh Hutapea, kami mengajukan permohonan perpanjangan kontrak. | Labuh Hutapea | PERSON “Labuh” 0.62 | “Labuh” 0.62 |
| ii. | 41 | Kepada Yth. Siti Bulan, mohon hadir pada rapat koordinasi besok. Data Yuni Pusp… | Siti Bulan | PERSON “Siti” 0.97 | “Siti” 0.97 |
| ii. | 54 | Surat kuasa ini diberikan kepada Estiawan Bulan untuk mengurus dokumen perusaha… | Estiawan Bulan | PERSON “Estiawan” 0.97 | “Estiawan” 0.97 |
| ii. | 57 | Atas nama Bu Laila Aryani, kami mengajukan permohonan perpanjangan kontrak. Dat… | Latika Bulan | PERSON “Latika” 0.98 | “Latika” 0.98 |
| ii. | 60 | Mohon periksa data atas nama Cemplunk Sari dan konfirmasikan hasilnya. | Cemplunk Sari | PERSON “Cemplunk” 0.86 | “Cemplunk” 0.86 |
| ii. | 75 | Mohon verifikasi identitas Langgeng Fujiati sebelum proses persetujuan dilakuka… | Langgeng Fujiati | PERSON “Fujiati” 0.87 | “Fujiati” 0.87 |
| iii | 133 | aku tadi ketemu Baktianto Sari di kantin, dia nitip pesan. Sekalian cek Shania … | Baktianto Sari | — | “Baktianto” 0.47 |
| iii | 157 | tolong ingetin Kiandra Riyanti soal deadline besok ya. Sekalian cek Bahuwirya R… | Kiandra Riyanti | — | “Riyanti” 0.34 |
| iii | 160 | gw mau tanya, si Elisa Sihotang udah kirim laporan belum? | Elisa Sihotang | — | “Elisa” 0.42 |
| iii | 224 | Kindly contact Titin Nababan for the next onboarding session. | Titin Nababan | — | “Nababan” 0.49 |
| iii | 246 | We need approval from Limar Mayasari before proceeding with the request. | Limar Mayasari | — | “Mayasari” 0.39 |
| iii | 259 | Silakan hubungi Prof. Shakila Sinaga if you need further assistance. Please als… | Wadi Handayani | — | “Handayani” 0.34 |
| iii | 295 | Data milik Bapak Pranata Mangunsong sudah di-update di sistem, please verify. P… | Ikhsan Dewi | — | “Ikhsan Dewi” 0.48 |
| iii | 296 | We need approval from Cagak Maya before proceeding with the request. Please als… | Cagak Maya | — | “Cagak Maya” 0.41 |