| Kelas kebocoran | Entitas gold | % dari bocor | % dari semua gold |
| --- | --- | --- | --- |
| i. tidak terdeteksi sama sekali | 85 | 65.9% | 16.0% |
| ii. terdeteksi sebagian (fragmen tertinggal) | 33 | 25.6% | 6.2% |
| iii. skor di bawah threshold (seluruh nama) | 11 | 8.5% | 2.1% |
| iv. dibuang postprocessing | 0 | 0.0% | 0.0% |
| **Total bocor** | 129 | 100% | 24.2% [20.8, 28.1] |

| Alasan fragmen tertinggal (kelas ii) | Entitas |
| --- | --- |
| tidak_terdeteksi | 24 |
| tidak_terdeteksi_label_lain | 9 |

| Posisi token yang tertinggal (kelas ii) | Token |
| --- | --- |
| akhir | 24 |
| awal | 9 |

Skor mentah fragmen/nama di bawah threshold (13 token): min 0.36, median 0.47, maks 0.50. Ini deskriptif; pemilihan ulang threshold tidak boleh memakai angka ini.

**Panjang nama (token)**

| Panjang nama (token) | Gold | Bocor | Rate [Wilson 95%] | i | ii | iii | iv |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2 | 532 | 129 | 24.2% [20.8, 28.1] | 85 | 33 | 11 | 0 |

**Jenis templat**

| Jenis templat | Gold | Bocor | Rate [Wilson 95%] | i | ii | iii | iv |
| --- | --- | --- | --- | --- | --- | --- | --- |
| colloquial | 175 | 70 | 40.0% [33.0, 47.4] | 44 | 20 | 6 | 0 |
| formal | 176 | 33 | 18.8% [13.7, 25.2] | 21 | 9 | 3 | 0 |
| mixed | 181 | 26 | 14.4% [10.0, 20.2] | 20 | 4 | 2 | 0 |

**Kategori prompt**

| Kategori prompt | Gold | Bocor | Rate [Wilson 95%] | i | ii | iii | iv |
| --- | --- | --- | --- | --- | --- | --- | --- |
| colloquial | 129 | 51 | 39.5% [31.5, 48.2] | 33 | 12 | 6 | 0 |
| formal | 129 | 26 | 20.2% [14.1, 27.9] | 16 | 7 | 3 | 0 |
| lowercase | 136 | 38 | 27.9% [21.1, 36.0] | 26 | 11 | 1 | 0 |
| mixed | 138 | 14 | 10.1% [6.1, 16.3] | 10 | 3 | 1 | 0 |

**Casing**

| Casing | Gold | Bocor | Rate [Wilson 95%] | i | ii | iii | iv |
| --- | --- | --- | --- | --- | --- | --- | --- |
| lower | 136 | 38 | 27.9% [21.1, 36.0] | 26 | 11 | 1 | 0 |
| normal | 396 | 91 | 23.0% [19.1, 27.4] | 59 | 22 | 10 | 0 |

**Ada gelar di depan nama**

| Ada gelar di depan nama | Gold | Bocor | Rate [Wilson 95%] | i | ii | iii | iv |
| --- | --- | --- | --- | --- | --- | --- | --- |
| tidak | 401 | 114 | 28.4% [24.2, 33.0] | 77 | 28 | 9 | 0 |
| ya | 131 | 15 | 11.5% [7.1, 18.0] | 8 | 5 | 2 | 0 |

**Penyebutan nama**

| Penyebutan nama | Gold | Bocor | Rate [Wilson 95%] | i | ii | iii | iv |
| --- | --- | --- | --- | --- | --- | --- | --- |
| kedua(extra) | 132 | 26 | 19.7% [13.8, 27.3] | 12 | 13 | 1 | 0 |
| pertama | 400 | 103 | 25.8% [21.7, 30.3] | 73 | 20 | 10 | 0 |

**Token akhir termasuk nama belakang umum (Putri/Raja/…)**

| Token akhir termasuk nama belakang umum (Putri/Raja/…) | Gold | Bocor | Rate [Wilson 95%] | i | ii | iii | iv |
| --- | --- | --- | --- | --- | --- | --- | --- |
| tidak | 381 | 71 | 18.6% [15.0, 22.9] | 45 | 20 | 6 | 0 |
| ya | 151 | 58 | 38.4% [31.0, 46.4] | 40 | 13 | 5 | 0 |

**Per templat (urut rate bocor)**

| Templat | Gold | Bocor | Rate |
| --- | --- | --- | --- |
| synth_test_colloquial_10 | 17 | 12 | 70.6% |
| synth_test_formal_02 | 14 | 8 | 57.1% |
| synth_test_colloquial_05 | 17 | 9 | 52.9% |
| synth_test_colloquial_01 | 18 | 9 | 50.0% |
| synth_test_colloquial_03 | 19 | 8 | 42.1% |
| synth_test_formal_06 | 16 | 6 | 37.5% |
| synth_test_colloquial_06 | 19 | 7 | 36.8% |
| synth_test_colloquial_09 | 19 | 7 | 36.8% |
| synth_test_colloquial_08 | 17 | 6 | 35.3% |
| synth_test_formal_05 | 17 | 6 | 35.3% |
| synth_test_mixed_10 | 16 | 5 | 31.2% |
| synth_test_colloquial_04 | 14 | 4 | 28.6% |
| synth_test_colloquial_07 | 18 | 5 | 27.8% |
| synth_test_mixed_08 | 20 | 5 | 25.0% |
| synth_test_formal_07 | 22 | 4 | 18.2% |
| synth_test_formal_09 | 22 | 4 | 18.2% |
| synth_test_colloquial_02 | 17 | 3 | 17.6% |
| synth_test_mixed_03 | 18 | 3 | 16.7% |
| synth_test_mixed_05 | 19 | 3 | 15.8% |
| synth_test_mixed_01 | 17 | 2 | 11.8% |
| synth_test_mixed_02 | 18 | 2 | 11.1% |
| synth_test_formal_01 | 19 | 2 | 10.5% |
| synth_test_mixed_07 | 19 | 2 | 10.5% |
| synth_test_mixed_09 | 20 | 2 | 10.0% |
| synth_test_formal_03 | 14 | 1 | 7.1% |
| synth_test_mixed_04 | 15 | 1 | 6.7% |
| synth_test_formal_10 | 17 | 1 | 5.9% |
| synth_test_formal_08 | 18 | 1 | 5.6% |
| synth_test_mixed_06 | 19 | 1 | 5.3% |
| synth_test_formal_04 | 17 | 0 | 0.0% |

**Contoh tiap kelas (8 pertama menurut ID)**

| Kelas | ID | Teks | Gold | Prediksi final yang beririsan | Skor mentah PERSON (<thr bila tidak lolos) |
| --- | --- | --- | --- | --- | --- |
| i.  | synth_test_0001 | Penyerahan sertifikat kepada Zizi Bulan akan dilaksanakan setelah sesi penutupa… | Zizi Bulan | — | — |
| i.  | synth_test_0007 | Tanda terima perlengkapan telah diserahkan langsung kepada Empluk Dewi. | Empluk Dewi | — | — |
| i.  | synth_test_0021 | Penyerahan sertifikat kepada Tirta Manullang akan dilaksanakan setelah sesi pen… | Tirta Manullang | — | — |
| i.  | synth_test_0024 | Permintaan akses laboratorium untuk Sdr. Gading Ratu menunggu pengesahan sekret… | Gading Ratu | — | — |
| i.  | synth_test_0044 | Permintaan akses laboratorium untuk Malik Situmorang menunggu pengesahan sekret… | Malik Situmorang | — | — |
| i.  | synth_test_0045 | Salinan keputusan bagi Wage Fujiati tersedia di loket pelayanan. Tembusan agend… | Wage Fujiati | — | — |
| i.  | synth_test_0052 | Panitia menetapkan Cinta Maryati sebagai narahubung kegiatan pelatihan. | Cinta Maryati | — | — |
| i.  | synth_test_0054 | Permintaan akses laboratorium untuk Bagus Manullang menunggu pengesahan sekreta… | Bagus Manullang | — | — |
| ii. | synth_test_0015 | Salinan keputusan bagi Sdr. Asmianto Manullang tersedia di loket pelayanan. Tem… | Asmianto Manullang | PERSON “Asmianto” 0.96 | “Asmianto” 0.96 |
| ii. | synth_test_0018 | Sekretariat menyediakan ruang konsultasi bagi Sdr. Rendy Maryati pada sesi kedu… | Bakti Sari | PERSON “Bakti” 0.51 | “Bakti” 0.51 |
| ii. | synth_test_0025 | Salinan keputusan bagi Amelia Haryanti tersedia di loket pelayanan. Tembusan ag… | Darijan Waluyo | PERSON “Waluyo” 0.91 | “Waluyo” 0.91 |
| ii. | synth_test_0058 | Sekretariat menyediakan ruang konsultasi bagi Yoga Mulyani pada sesi kedua. Tem… | Ganda Maya | PERSON “Ganda” 0.76 | “Ganda” 0.76 |
| ii. | synth_test_0065 | Salinan keputusan bagi Raharja Putri tersedia di loket pelayanan. | Raharja Putri | PERSON “Raharja” 0.51 | “Raharja” 0.51 |
| ii. | synth_test_0095 | Salinan keputusan bagi Arsipatra Setiawan tersedia di loket pelayanan. | Arsipatra Setiawan | PERSON “Setiawan” 0.87 | “Setiawan” 0.87 |
| ii. | synth_test_0099 | Pelaksanaan serah terima inventaris akan disaksikan oleh Sdr. Gandi Utama. | Gandi Utama | PERSON “Gandi” 0.55 | “Gandi” 0.55 |
| ii. | synth_test_0106 | yuk bantuin Balijan Manullang beresin meja abis acara nanti. Oh iya, Cinthia Ha… | Balijan Manullang | PERSON “Balijan” 0.54 | “Balijan” 0.54 |
| iii | synth_test_0050 | Notulen sidang mencatat Timbul Ratu sebagai penyampai usulan pertama. | Timbul Ratu | — | “Timbul” 0.50 |
| iii | synth_test_0051 | Penyerahan sertifikat kepada Salsabila Latupono akan dilaksanakan setelah sesi … | Salsabila Latupono | — | “Latupono” 0.50 |
| iii | synth_test_0085 | Salinan keputusan bagi Sdr. Cakrawangsa Pradana tersedia di loket pelayanan. | Cakrawangsa Pradana | — | “Pradana” 0.42 |
| iii | synth_test_0112 | wah, Kamidin Permata ternyata udah nyiapin camilan buat perjalanan kita. | Kamidin Permata | — | “Permata” 0.45 |
| iii | synth_test_0159 | boleh titip bekal ke Perkasa Habibi nggak, kulkasku lagi penuh nih. | Perkasa Habibi | — | “Habibi” 0.36 |
| iii | synth_test_0168 | jangan lupa sisain kursi buat Gatra Putri, dia masih di jalan. Oh iya, Ade Angg… | Gatra Putri | — | “Gatra Putri” 0.50 |
| iii | synth_test_0171 | titip bilang ke Ganep Fujiati, kuncinya ada di laci sebelah kiri ya. | Ganep Fujiati | — | “Fujiati” 0.48 |
| iii | synth_test_0195 | kalau Cahyo Ratu nanyain kabel charger, bilang ada di tasku ya. | Cahyo Ratu | — | “Ratu” 0.46 |