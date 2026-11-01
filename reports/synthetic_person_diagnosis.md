# Diagnosis PERSON sintetis dan kebijakan gold DEV

## Ruang lingkup dan reproduksi

Diagnosis offline dari artefak yang sudah ada. Tidak menjalankan generator, model, backend, evaluasi baru, atau mengakses SYNTH-TEST/IndoNLU TEST. Korpus gabungan dan artefak TEST tidak dibuka. Tidak ada perubahan backend atau artefak masukan.

Jalankan dari root proyek pada Windows:

```text
.venv/Scripts/python.exe eval/ner_diagnosis/diagnose_synth_dev.py
```

Skrip hanya menggunakan pustaka standar. Konstanta dan dua fungsi trimming murni diambil melalui AST; `synthetic_person_eval`, `main`, dan `person_postprocessing` tidak diimpor. Replay trimming menguji mekanisme pada raw tersimpan, bukan rerun inference. Hash SHA-256 seluruh input tersimpan di JSON dan diperiksa lagi sebelum penulisan.

Baseline menggunakan snapshot arsip `eval/ner_diagnosis/legacy_person_postprocessing.py`, bukan backend aktif `person_postprocessing.py`. Snapshot pra-perubahan ini mereproduksi diagnosis sebelumnya setelah backend berubah, menggunakan cache sintetis dan DEV asli yang sama; backend final tetap dibekukan dan tidak dimuat atau diubah.

Offset adalah indeks karakter Python pada teks asli, berbasis nol dengan batas akhir eksklusif `[start,end)`. Skor raw tidak dibulatkan; skor post adalah nilai yang disimpan artefak (umumnya empat desimal).

## Hitungan dan audit

- Prompt: 500; nonkontrol: 400; kontrol: 100; gold PERSON: 508.
- Strict dihitung ulang: TP 251, FP 205, FN 257.
- CSV FN: 257; CSV FP: 205. Ketidaksesuaian audit artefak: 0.
- Label lama FN: `{"not_detected": 35, "trailing_common_strip": 43, "boundary_too_long": 36, "model_split_name": 53, "below_threshold": 53, "detected_other_type": 30, "boundary_shift": 7}`.
- Label lama FP: `{"trailing_common_strip": 43, "boundary_too_long": 36, "model_split_name": 61, "no_gold_entity": 38, "boundary_shift": 7, "common_word": 6, "control_false_positive": 14}`.

### Perbedaan label heuristik vs bukti raw

- `postprocess_strip_count=43` adalah jumlah label FN trailing; terbukti replay raw-ke-post memotong suffix gold COMMON_WORDS: **34 gold**. Label trailing tanpa bukti tersebut: 9; bukti di luar label trailing: 0.
- `model_split_name_count=53` adalah jumlah label FN subset-span, bukan jumlah nama dengan dua span raw. Dua span PERSON raw berbeda dan tidak overlap yang sama-sama mengiris satu gold, tanpa raw PERSON penuh: **30 gold**. Distribusi label lama: `{'model_split_name': 22, 'below_threshold': 6, 'trailing_common_strip': 2}`.
- Dari 53 FN berlabel model_split_name, 22 memenuhi bukti dua span raw dan 31 tidak. Daftar ID/offset yang tidak terverifikasi tersedia di JSON.
- Label `model_split_name` lama juga dapat berarti hanya satu bagian nama terdeteksi; skor di bawah threshold dan trimming dapat membuat distribusi raw berbeda dari post. Split yang terbukti tetap tidak otomatis berarti kedua bagian lolos threshold.
- Satu gold adalah satu kasus; nama berbeda dalam prompt yang sama dihitung terpisah. Contoh dipilih deterministik menurut ID dan offset, bukan menurut skor atau keberhasilan.

## Kebijakan gold: gelar dan suffix

### Sintetis: aturan generator yang eksplisit

`make_name` menyusun tepat `fake.first_name() + ' ' + (COMMON_LAST_NAMES atau fake.last_name())`; bukan `fake.name()`. Gelar terpisah dipilih dari ['Bapak ', 'Ibu ', 'Pak ', 'Bu ', 'Dr. ', 'Prof. ', 'Sdr. ', 'H. ']. `attach_gold(text, names)` mencari nama lengkap saja dengan batas kata dan memasukkan seluruh karakter nama, tidak memasukkan `{title}` di depannya. Lowercase mengubah teks dan nama sebelum gold dibentuk.

Tidak ada generator suffix akademik atau aturan membuang suffix gelar dari nama. Token akhir nama yang kebetulan kata umum tetap bagian gold, bukan suffix yang boleh dihapus. Daftar common last names eksplisit: ['Putri', 'Raja', 'Ratu', 'Bulan', 'Putra', 'Sari', 'Dewi', 'Budi', 'Maya']. Dengan demikian Putri/Putra/Raja/Ratu/Bulan yang dihasilkan sebagai nama belakang harus dipertahankan; Sari/Dewi/Budi/Maya tidak otomatis termasuk COMMON_WORDS hanya karena berada di daftar generator.

- Prompt bergelar: 114; distribusi: `{'Ibu': 16, 'Sdr.': 10, 'Bu': 15, 'H.': 16, 'Pak': 21, 'Prof.': 17, 'Bapak': 13, 'Dr.': 6}`.
- Akhiran gold yang benar-benar masuk COMMON_WORDS: `{'bulan': 14, 'raja': 13, 'putri': 16, 'putra': 21, 'ratu': 15}`.
- Metadata `title_supported` membandingkan `title.strip().lower()` tanpa menghapus titik, sedangkan trimmer menghapus tanda baca. Ada **33** flag berbeda dari dukungan trimmer yang dinormalisasi; ID lengkap di JSON. Ini ketidakkonsistenan metadata, bukan perubahan gold. `H.` sendiri tidak ada dalam TITLE_WORDS pada snapshot baseline.

Trimmer menghapus TITLE_WORDS di kiri, lalu ORG_TOKENS dan COMMON_WORDS di kanan selama tersisa lebih dari satu token. Tidak memeriksa apakah kata terakhir merupakan komponen nama yang sah. Bukti trailing di bawah mensyaratkan raw meliputi gold, skor raw >= threshold, replay menghasilkan offset post yang ada di artefak, dan suffix gold yang hilang seluruhnya COMMON_WORDS. Selisih kecil skor raw/post dapat berasal dari pembulatan; bukan alasan mengubah threshold.

### DEV: kebijakan BIO, bukan asumsi normalisasi gelar

Artefak `final_dev_predictions.jsonl` berisi 417 kalimat DEV dengan 324 gold PERSON. `common.extract_spans` mengikuti B-PPL/I-PPL (termasuk orphan I) dan batas token; tidak menerapkan penghapusan gelar atau suffix. Gold persis mengikuti anotasi BIO, sehingga kebijakan sintetis 'gelar selalu di luar gold' tidak boleh digeneralisasi ke DEV.

Pencarian token awal gelar (TITLE_WORDS ditambah h/hj/haji/hajjah) menemukan 1 gold yang mengandung gelar awal. Konteks teks hanya tersedia dari CSV kesalahan DEV (47 ID), bukan seluruh DEV. Contoh di luar gold berikut terbatas pada konteks itu, dan hanya diterima bila offset cocok.

### Rincian label trailing yang tidak terbukti

- Label trailing belum terbukti sebagai trimming: ID 41, gold PERSON [12,22) "Siti Bulan"; alasan `no_raw_PERSON_covering_full_gold`; raw PERSON yang beririsan: PERSON [12,16) "Siti"; score=0.9726347327232361. Bukti lengkap ada di JSON.
- Label trailing belum terbukti sebagai trimming: ID 54, gold PERSON [33,47) "Estiawan Bulan"; alasan `no_raw_PERSON_covering_full_gold`; raw PERSON yang beririsan: PERSON [33,41) "Estiawan"; score=0.7915140390396118. Bukti lengkap ada di JSON.
- Label trailing belum terbukti sebagai trimming: ID 57, gold PERSON [81,93) "Latika Bulan"; alasan `no_raw_PERSON_covering_full_gold`; raw PERSON yang beririsan: PERSON [81,87) "Latika"; score=0.9566261768341064. Bukti lengkap ada di JSON.
- Label trailing belum terbukti sebagai trimming: ID 77, gold PERSON [81,93) "Belinda Ratu"; alasan `no_raw_PERSON_covering_full_gold`; raw PERSON yang beririsan: PERSON [81,88) "Belinda"; score=0.6544299721717834. Bukti lengkap ada di JSON.
- Label trailing belum terbukti sebagai trimming: ID 111, gold PERSON [17,28) "Caket Putra"; alasan `no_raw_PERSON_covering_full_gold`; raw PERSON yang beririsan: PERSON [17,22) "Caket"; score=0.7170942425727844; PERSON [23,28) "Putra"; score=0.4632013440132141. Bukti lengkap ada di JSON.
- Label trailing belum terbukti sebagai trimming: ID 130, gold PERSON [67,78) "Ghani Putri"; alasan `no_raw_PERSON_covering_full_gold`; raw PERSON yang beririsan: PERSON [67,72) "Ghani"; score=0.6756724119186401; PERSON [73,78) "Putri"; score=0.47839367389678955. Bukti lengkap ada di JSON.
- Label trailing belum terbukti sebagai trimming: ID 245, gold PERSON [11,23) "Drajat Bulan"; alasan `no_raw_PERSON_covering_full_gold`; raw PERSON yang beririsan: PERSON [11,17) "Drajat"; score=0.7874605655670166. Bukti lengkap ada di JSON.
- Label trailing belum terbukti sebagai trimming: ID 299, gold PERSON [16,27) "Hendri Raja"; alasan `no_raw_PERSON_covering_full_gold`; raw PERSON yang beririsan: PERSON [16,22) "Hendri"; score=0.9238944053649902. Bukti lengkap ada di JSON.
- Label trailing belum terbukti sebagai trimming: ID 391, gold PERSON [17,27) "soleh raja"; alasan `no_raw_PERSON_covering_full_gold`; raw PERSON yang beririsan: PERSON [17,22) "soleh"; score=0.8501640558242798. Bukti lengkap ada di JSON.

### Bukti gelar dan suffix DEV

- Gelar di dalam gold: ID 342, PERSON [60,83) "hj. samijem darmo putro".
- Gelar di luar gold: ID 115, sebelum gold `presiden`, PERSON [147,159) "hamid karzai"; teks: "isaf memiliki sekitar 130 tentara di afghanistan untuk memerangi kelompok pejuang taliban yang memimpin pemberontakan terhadap pemerintah presiden hamid karzai dan sekutu barat - nya .".
- Gelar di luar gold: ID 198, sebelum gold `bapak`, PERSON [6,7) "o"; teks: "bapak o ' reilly mengatakan kelompok melakukan penyelidikan warga kota dalam unjuk rasa pada keterlibatan pine gap dalam perang yang sedang berlangsung di irak setelah kelompok itu menolak masuk nya pejabat kementrian pertahanan robert hill .".
- Gelar di luar gold: ID 364, sebelum gold `hukum`, PERSON [80,83) "man"; teks: "\" jaksa memakai dua pasal, \" katanya achmad sumarjoko , anggota tim kuasa hukum man , kepada detikcom usai sidang .".
- Gelar di luar gold: ID 438, sebelum gold `hukum`, PERSON [73,81) "teamster"; teks: "\" saya kandidat yang tinggal di sini dengan akar di sini . \" kuasa hukum teamster berasal dari edmonton , namun tinggal di sekitar vancouver sejak tahun 1991 .".
- Gelar di luar gold: ID 470, sebelum gold `bapak`, PERSON [6,9) "law"; teks: "bapak law dan empat anggota ditangkap , sebelumnya merupakan perisai manusia donna mulhearn , 37 tahun ( ditangkap sebagai sandera oleh kaum militan di fallujah di irak tahun lalu ) dibebaskan .".
- Gelar di luar gold: ID 528, sebelum gold `personal`, PERSON [253,256) "axl"; teks: "slash , mckagan , clarke , adler , dan sorum tampil membawakan lagu mr. brownstone , sweet child o mine , dan paradise city dalam acara tersebut didukung myles kennedy sebagai vokalis . 2014 craig duswalt yang kala itu bertugas sebagai manajer personal axl menyebut bahwa reuni gnr kemungkinan terjadi pada 2016 .".
- Gelar di luar gold: ID 821, sebelum gold `bu`, PERSON [192,195) "sri"; teks: "\" tapi jangan salah , hubungan kami dengan beliau ( sri mulyani ) sangat dekat . tapi , konsepnya beda dengan kami , konsep pemerintahan yang sekarang , kelanjutan dari apa yang dijalankan bu sri saat beliau menjabat menteri keuangan , \" tegasnya .".

Probe suffix akademik/generasional eksplisit ['jr', 'mkom', 'mm', 'msc', 'msi', 'phd', 'se', 'sh', 'skom', 'spd', 'sr', 'ssi', 'st'] menemukan 0 gold dengan token akhir tersebut. Ini bukan bukti suffix selalu dikeluarkan: generator sintetis tidak menyediakannya dan cakupan DEV terbatas. Tidak ada dasar untuk mengarang kebijakan global 'hapus semua gelar/suffix'; aturan yang dapat dipastikan adalah span BIO apa adanya. Seluruh nilai gold DEV dan hasil probe tersedia di JSON.

## Contoh trailing-common trimming terverifikasi

Diminta 25; tersedia 34 kasus yang memenuhi bukti; ditampilkan 25. Jika kurang dari 25, tidak ditambah contoh dari label heuristik saja.

### T01 — ID 2 (formal)

- Teks asli: "Dengan ini kami mengundang Bu Ivan Raja untuk menghadiri acara tersebut. Data Estiawan Jailani juga perlu diperiksa."
- Gold: PERSON [30,39) "Ivan Raja"
- Raw PERSON: PERSON [27,39) "Bu Ivan Raja"; score=0.9831061363220215
- Post pred hasil replay dan artefak: PERSON [30,34) "Ivan"; score=0.9831
- Suffix gold terhapus: PERSON [34,39) " Raja"

### T02 — ID 22 (formal)

- Teks asli: "Dengan ini kami mengundang Pak Indah Putri untuk menghadiri acara tersebut."
- Gold: PERSON [31,42) "Indah Putri"
- Raw PERSON: PERSON [27,42) "Pak Indah Putri"; score=0.6918706297874451
- Post pred hasil replay dan artefak: PERSON [31,36) "Indah"; score=0.6919
- Suffix gold terhapus: PERSON [36,42) " Putri"

### T03 — ID 29 (formal)

- Teks asli: "Harap hubungi Damar Putra untuk mendapatkan informasi lebih lanjut."
- Gold: PERSON [14,25) "Damar Putra"
- Raw PERSON: PERSON [14,25) "Damar Putra"; score=0.9615732431411743
- Post pred hasil replay dan artefak: PERSON [14,19) "Damar"; score=0.9616
- Suffix gold terhapus: PERSON [19,25) " Putra"

### T04 — ID 33 (formal)

- Teks asli: "Data pegawai bernama H. Nyana Pranowo telah diperbarui oleh bagian administrasi. Data Umi Raja juga perlu diperiksa."
- Gold: PERSON [86,94) "Umi Raja"
- Raw PERSON: PERSON [86,94) "Umi Raja"; score=0.9786747694015503
- Post pred hasil replay dan artefak: PERSON [86,89) "Umi"; score=0.9787
- Suffix gold terhapus: PERSON [89,94) " Raja"

### T05 — ID 39 (formal)

- Teks asli: "Harap hubungi Bu Gamanto Putri untuk mendapatkan informasi lebih lanjut."
- Gold: PERSON [17,30) "Gamanto Putri"
- Raw PERSON: PERSON [14,30) "Bu Gamanto Putri"; score=0.9427638053894043
- Post pred hasil replay dan artefak: PERSON [17,24) "Gamanto"; score=0.9428
- Suffix gold terhapus: PERSON [24,30) " Putri"

### T06 — ID 40 (formal)

- Teks asli: "Mohon periksa data atas nama Wahyu Putri dan konfirmasikan hasilnya. Data Prabu Saputra juga perlu diperiksa."
- Gold: PERSON [29,40) "Wahyu Putri"
- Raw PERSON: PERSON [29,40) "Wahyu Putri"; score=0.9874624609947205
- Post pred hasil replay dan artefak: PERSON [29,34) "Wahyu"; score=0.9875
- Suffix gold terhapus: PERSON [34,40) " Putri"

### T07 — ID 61 (formal)

- Teks asli: "Kepada Yth. Prof. Bakiono Raja, mohon hadir pada rapat koordinasi besok. Data Darmaji Putra juga perlu diperiksa."
- Gold: PERSON [18,30) "Bakiono Raja"
- Raw PERSON: PERSON [12,30) "Prof. Bakiono Raja"; score=0.8522520065307617
- Post pred hasil replay dan artefak: PERSON [18,25) "Bakiono"; score=0.8523
- Suffix gold terhapus: PERSON [25,30) " Raja"

### T08 — ID 61 (formal)

- Teks asli: "Kepada Yth. Prof. Bakiono Raja, mohon hadir pada rapat koordinasi besok. Data Darmaji Putra juga perlu diperiksa."
- Gold: PERSON [78,91) "Darmaji Putra"
- Raw PERSON: PERSON [78,91) "Darmaji Putra"; score=0.972835123538971
- Post pred hasil replay dan artefak: PERSON [78,85) "Darmaji"; score=0.9728
- Suffix gold terhapus: PERSON [85,91) " Putra"

### T09 — ID 66 (formal)

- Teks asli: "Berkas pendaftaran milik Mutia Putra sudah kami terima dengan lengkap."
- Gold: PERSON [25,36) "Mutia Putra"
- Raw PERSON: PERSON [25,36) "Mutia Putra"; score=0.8524432182312012
- Post pred hasil replay dan artefak: PERSON [25,30) "Mutia"; score=0.8524
- Suffix gold terhapus: PERSON [30,36) " Putra"

### T10 — ID 67 (formal)

- Teks asli: "Atas nama Bapak Waluyo Putra, kami mengajukan permohonan perpanjangan kontrak."
- Gold: PERSON [16,28) "Waluyo Putra"
- Raw PERSON: PERSON [16,28) "Waluyo Putra"; score=0.8975778818130493
- Post pred hasil replay dan artefak: PERSON [16,22) "Waluyo"; score=0.8976
- Suffix gold terhapus: PERSON [22,28) " Putra"

### T11 — ID 84 (formal)

- Teks asli: "Surat kuasa ini diberikan kepada Ibu Gaman Putra untuk mengurus dokumen perusahaan. Data Ghaliyati Nuraini juga perlu diperiksa."
- Gold: PERSON [37,48) "Gaman Putra"
- Raw PERSON: PERSON [33,48) "Ibu Gaman Putra"; score=0.9122006893157959
- Post pred hasil replay dan artefak: PERSON [37,42) "Gaman"; score=0.9122
- Suffix gold terhapus: PERSON [42,48) " Putra"

### T12 — ID 94 (formal)

- Teks asli: "Surat kuasa ini diberikan kepada Najwa Putra untuk mengurus dokumen perusahaan. Data Slamet Prabowo juga perlu diperiksa."
- Gold: PERSON [33,44) "Najwa Putra"
- Raw PERSON: PERSON [33,44) "Najwa Putra"; score=0.9716483950614929
- Post pred hasil replay dan artefak: PERSON [33,38) "Najwa"; score=0.9716
- Suffix gold terhapus: PERSON [38,44) " Putra"

### T13 — ID 99 (formal)

- Teks asli: "Harap hubungi Taufik Putri untuk mendapatkan informasi lebih lanjut. Data Dina Hartati juga perlu diperiksa."
- Gold: PERSON [14,26) "Taufik Putri"
- Raw PERSON: PERSON [14,26) "Taufik Putri"; score=0.9890484809875488
- Post pred hasil replay dan artefak: PERSON [14,20) "Taufik"; score=0.989
- Suffix gold terhapus: PERSON [20,26) " Putri"

### T14 — ID 131 (colloquial)

- Teks asli: "tolong cek dong, Kalim Hariyah katanya mau ganti jadwal. Sekalian cek Jamil Ratu juga ya."
- Gold: PERSON [70,80) "Jamil Ratu"
- Raw PERSON: PERSON [70,80) "Jamil Ratu"; score=0.7397525310516357
- Post pred hasil replay dan artefak: PERSON [70,75) "Jamil"; score=0.7398
- Suffix gold terhapus: PERSON [75,80) " Ratu"

### T15 — ID 161 (colloquial)

- Teks asli: "tolong cek dong, Karman Putra katanya mau ganti jadwal."
- Gold: PERSON [17,29) "Karman Putra"
- Raw PERSON: PERSON [17,29) "Karman Putra"; score=0.8852376937866211
- Post pred hasil replay dan artefak: PERSON [17,23) "Karman"; score=0.8852
- Suffix gold terhapus: PERSON [23,29) " Putra"

### T16 — ID 168 (colloquial)

- Teks asli: "kayaknya Janet Putra belum baca pesan dari kemarin. Sekalian cek Daliono Maya juga ya."
- Gold: PERSON [9,20) "Janet Putra"
- Raw PERSON: PERSON [9,20) "Janet Putra"; score=0.9691680669784546
- Post pred hasil replay dan artefak: PERSON [9,14) "Janet"; score=0.9692
- Suffix gold terhapus: PERSON [14,20) " Putra"

### T17 — ID 175 (colloquial)

- Teks asli: "nanti sore kita meeting sama Lukita Suryatmi, jangan lupa. Sekalian cek Silvia Putra juga ya."
- Gold: PERSON [72,84) "Silvia Putra"
- Raw PERSON: PERSON [72,84) "Silvia Putra"; score=0.9550685882568359
- Post pred hasil replay dan artefak: PERSON [72,78) "Silvia"; score=0.9551
- Suffix gold terhapus: PERSON [78,84) " Putra"

### T18 — ID 191 (colloquial)

- Teks asli: "tolong cek dong, Rachel Ratu katanya mau ganti jadwal."
- Gold: PERSON [17,28) "Rachel Ratu"
- Raw PERSON: PERSON [17,28) "Rachel Ratu"; score=0.9868778586387634
- Post pred hasil replay dan artefak: PERSON [17,23) "Rachel"; score=0.9869
- Suffix gold terhapus: PERSON [23,28) " Ratu"

### T19 — ID 225 (mixed)

- Teks asli: "Data milik Sdr. Raditya Putri sudah di-update di sistem, please verify. Please also check Maryadi Setiawan."
- Gold: PERSON [16,29) "Raditya Putri"
- Raw PERSON: PERSON [16,29) "Raditya Putri"; score=0.9525706171989441
- Post pred hasil replay dan artefak: PERSON [16,23) "Raditya"; score=0.9526
- Suffix gold terhapus: PERSON [23,29) " Putri"

### T20 — ID 235 (mixed)

- Teks asli: "Data milik Prasetya Putri sudah di-update di sistem, please verify."
- Gold: PERSON [11,25) "Prasetya Putri"
- Raw PERSON: PERSON [11,25) "Prasetya Putri"; score=0.9617082476615906
- Post pred hasil replay dan artefak: PERSON [11,19) "Prasetya"; score=0.9617
- Suffix gold terhapus: PERSON [19,25) " Putri"

### T21 — ID 237 (mixed)

- Teks asli: "Mohon cc Kacung Sari saat mengirim email ke client. Please also check Bakidin Putra."
- Gold: PERSON [70,83) "Bakidin Putra"
- Raw PERSON: PERSON [70,83) "Bakidin Putra"; score=0.7741637229919434
- Post pred hasil replay dan artefak: PERSON [70,77) "Bakidin"; score=0.7742
- Suffix gold terhapus: PERSON [77,83) " Putra"

### T22 — ID 288 (mixed)

- Teks asli: "The meeting with Jumari Uyainah is scheduled for next Monday. Please also check Kadir Putra."
- Gold: PERSON [80,91) "Kadir Putra"
- Raw PERSON: PERSON [80,91) "Kadir Putra"; score=0.79705810546875
- Post pred hasil replay dan artefak: PERSON [80,85) "Kadir"; score=0.7971
- Suffix gold terhapus: PERSON [85,91) " Putra"

### T23 — ID 302 (lowercase)

- Teks asli: "the request from pak adinata putri has been approved by the admin team. please also check niyaga salahudin."
- Gold: PERSON [21,34) "adinata putri"
- Raw PERSON: PERSON [21,34) "adinata putri"; score=0.8590713739395142
- Post pred hasil replay dan artefak: PERSON [21,28) "adinata"; score=0.8591
- Suffix gold terhapus: PERSON [28,34) " putri"

### T24 — ID 315 (lowercase)

- Teks asli: "mohon verifikasi identitas pak tantri dongoran sebelum proses persetujuan dilakukan. data caturangga putra juga perlu diperiksa."
- Gold: PERSON [90,106) "caturangga putra"
- Raw PERSON: PERSON [90,106) "caturangga putra"; score=0.6937616467475891
- Post pred hasil replay dan artefak: PERSON [90,100) "caturangga"; score=0.6938
- Suffix gold terhapus: PERSON [100,106) " putra"

### T25 — ID 328 (lowercase)

- Teks asli: "kayaknya shania putri belum baca pesan dari kemarin."
- Gold: PERSON [9,21) "shania putri"
- Raw PERSON: PERSON [9,21) "shania putri"; score=0.9560248255729675
- Post pred hasil replay dan artefak: PERSON [9,15) "shania"; score=0.956
- Suffix gold terhapus: PERSON [15,21) " putri"

## Contoh nama terpecah menjadi dua span raw PERSON

Diminta 25; tersedia 30 gold yang memenuhi kriteria raw; ditampilkan 25. Bila kurang, tidak menganggap satu span parsial sebagai dua span.

### S01 — ID 6 (formal)

- Teks asli: "Berkas pendaftaran milik Asmuni Dewi sudah kami terima dengan lengkap. Data Cengkir Pratama juga perlu diperiksa."
- Gold: PERSON [76,91) "Cengkir Pratama"
- Raw: PERSON [76,83) "Cengkir"; score=0.6425966024398804; lolos threshold 0.64: True
- Raw: PERSON [84,91) "Pratama"; score=0.8161602020263672; lolos threshold 0.64: True
- Post PERSON: PERSON [25,31) "Asmuni"; score=0.9059; PERSON [76,83) "Cengkir"; score=0.6426; PERSON [84,91) "Pratama"; score=0.8162
- Label FN lama: `model_split_name`; gap raw: `[' ']`.

### S02 — ID 23 (formal)

- Teks asli: "Data pegawai bernama Sdr. Langgeng Utami telah diperbarui oleh bagian administrasi."
- Gold: PERSON [26,40) "Langgeng Utami"
- Raw: PERSON [26,34) "Langgeng"; score=0.8762004375457764; lolos threshold 0.64: True
- Raw: PERSON [35,40) "Utami"; score=0.908111572265625; lolos threshold 0.64: True
- Post PERSON: PERSON [26,34) "Langgeng"; score=0.8762; PERSON [35,40) "Utami"; score=0.9081
- Label FN lama: `model_split_name`; gap raw: `[' ']`.

### S03 — ID 36 (formal)

- Teks asli: "Berkas pendaftaran milik Cakrabirawa Sudiati sudah kami terima dengan lengkap."
- Gold: PERSON [25,44) "Cakrabirawa Sudiati"
- Raw: PERSON [25,36) "Cakrabirawa"; score=0.5830454230308533; lolos threshold 0.64: False
- Raw: PERSON [37,44) "Sudiati"; score=0.7484833598136902; lolos threshold 0.64: True
- Post PERSON: PERSON [37,44) "Sudiati"; score=0.7485
- Label FN lama: `model_split_name`; gap raw: `[' ']`.

### S04 — ID 59 (formal)

- Teks asli: "Harap hubungi Enteng Sari untuk mendapatkan informasi lebih lanjut. Data Cici Lailasari juga perlu diperiksa."
- Gold: PERSON [73,87) "Cici Lailasari"
- Raw: PERSON [73,77) "Cici"; score=0.6206247210502625; lolos threshold 0.64: False
- Raw: PERSON [78,87) "Lailasari"; score=0.7729241251945496; lolos threshold 0.64: True
- Post PERSON: PERSON [14,25) "Enteng Sari"; score=0.831; PERSON [78,87) "Lailasari"; score=0.7729
- Label FN lama: `model_split_name`; gap raw: `[' ']`.

### S05 — ID 85 (formal)

- Teks asli: "Mohon verifikasi identitas Abyasa Rahimah sebelum proses persetujuan dilakukan."
- Gold: PERSON [27,41) "Abyasa Rahimah"
- Raw: PERSON [27,33) "Abyasa"; score=0.6369445323944092; lolos threshold 0.64: False
- Raw: PERSON [34,41) "Rahimah"; score=0.32764509320259094; lolos threshold 0.64: False
- Post PERSON: (kosong)
- Label FN lama: `below_threshold`; gap raw: `[' ']`.

### S06 — ID 88 (formal)

- Teks asli: "Pihak yang bertanggung jawab adalah Luwes Permadi dari divisi operasional."
- Gold: PERSON [36,49) "Luwes Permadi"
- Raw: PERSON [36,41) "Luwes"; score=0.8546125292778015; lolos threshold 0.64: True
- Raw: PERSON [42,49) "Permadi"; score=0.7416368722915649; lolos threshold 0.64: True
- Post PERSON: PERSON [36,41) "Luwes"; score=0.8546; PERSON [42,49) "Permadi"; score=0.7416
- Label FN lama: `model_split_name`; gap raw: `[' ']`.

### S07 — ID 111 (colloquial)

- Teks asli: "tolong cek dong, Caket Putra katanya mau ganti jadwal."
- Gold: PERSON [17,28) "Caket Putra"
- Raw: PERSON [17,22) "Caket"; score=0.7170942425727844; lolos threshold 0.64: True
- Raw: PERSON [23,28) "Putra"; score=0.4632013440132141; lolos threshold 0.64: False
- Post PERSON: PERSON [17,22) "Caket"; score=0.7171
- Label FN lama: `trailing_common_strip`; gap raw: `[' ']`.

### S08 — ID 114 (colloquial)

- Teks asli: "bisa minta Ikhsan Dewi buat balikin file itu?"
- Gold: PERSON [11,22) "Ikhsan Dewi"
- Raw: PERSON [11,17) "Ikhsan"; score=0.7179432511329651; lolos threshold 0.64: True
- Raw: PERSON [18,22) "Dewi"; score=0.5976893901824951; lolos threshold 0.64: False
- Post PERSON: PERSON [11,17) "Ikhsan"; score=0.7179
- Label FN lama: `model_split_name`; gap raw: `[' ']`.

### S09 — ID 117 (colloquial)

- Teks asli: "tolong ingetin Kamila Permata soal deadline besok ya. Sekalian cek Warsita Prasasta juga ya."
- Gold: PERSON [67,83) "Warsita Prasasta"
- Raw: PERSON [67,74) "Warsita"; score=0.8595037460327148; lolos threshold 0.64: True
- Raw: PERSON [75,83) "Prasasta"; score=0.7377831935882568; lolos threshold 0.64: True
- Post PERSON: PERSON [15,29) "Kamila Permata"; score=0.6835; PERSON [67,74) "Warsita"; score=0.8595; PERSON [75,83) "Prasasta"; score=0.7378
- Label FN lama: `model_split_name`; gap raw: `[' ']`.

### S10 — ID 123 (colloquial)

- Teks asli: "aku tadi ketemu Warji Habibi di kantin, dia nitip pesan."
- Gold: PERSON [16,28) "Warji Habibi"
- Raw: PERSON [16,21) "Warji"; score=0.5227813720703125; lolos threshold 0.64: False
- Raw: PERSON [22,28) "Habibi"; score=0.40803205966949463; lolos threshold 0.64: False
- Post PERSON: (kosong)
- Label FN lama: `below_threshold`; gap raw: `[' ']`.

### S11 — ID 124 (colloquial)

- Teks asli: "bisa minta Vanesa Yolanda buat balikin file itu?"
- Gold: PERSON [11,25) "Vanesa Yolanda"
- Raw: PERSON [11,17) "Vanesa"; score=0.6672165989875793; lolos threshold 0.64: True
- Raw: PERSON [18,25) "Yolanda"; score=0.5039872527122498; lolos threshold 0.64: False
- Post PERSON: PERSON [11,17) "Vanesa"; score=0.6672
- Label FN lama: `model_split_name`; gap raw: `[' ']`.

### S12 — ID 130 (colloquial)

- Teks asli: "gw mau tanya, si Surya Sari udah kirim laporan belum? Sekalian cek Ghani Putri juga ya."
- Gold: PERSON [67,78) "Ghani Putri"
- Raw: PERSON [67,72) "Ghani"; score=0.6756724119186401; lolos threshold 0.64: True
- Raw: PERSON [73,78) "Putri"; score=0.47839367389678955; lolos threshold 0.64: False
- Post PERSON: PERSON [0,2) "gw"; score=0.9374; PERSON [17,27) "Surya Sari"; score=0.6789; PERSON [67,72) "Ghani"; score=0.6757
- Label FN lama: `trailing_common_strip`; gap raw: `[' ']`.

### S13 — ID 132 (colloquial)

- Teks asli: "eh, kamu udah kontak Cakrawangsa Handayani belum? Sekalian cek Humaira Januar juga ya."
- Gold: PERSON [63,77) "Humaira Januar"
- Raw: PERSON [63,70) "Humaira"; score=0.737120509147644; lolos threshold 0.64: True
- Raw: PERSON [71,77) "Januar"; score=0.5681003332138062; lolos threshold 0.64: False
- Post PERSON: PERSON [63,70) "Humaira"; score=0.7371
- Label FN lama: `model_split_name`; gap raw: `[' ']`.

### S14 — ID 152 (colloquial)

- Teks asli: "eh, kamu udah kontak Caraka Nashiruddin belum?"
- Gold: PERSON [21,39) "Caraka Nashiruddin"
- Raw: PERSON [21,27) "Caraka"; score=0.7614477276802063; lolos threshold 0.64: True
- Raw: PERSON [28,39) "Nashiruddin"; score=0.8613832592964172; lolos threshold 0.64: True
- Post PERSON: PERSON [21,27) "Caraka"; score=0.7614; PERSON [28,39) "Nashiruddin"; score=0.8614
- Label FN lama: `model_split_name`; gap raw: `[' ']`.

### S15 — ID 154 (colloquial)

- Teks asli: "bisa minta Cahya Wulandari buat balikin file itu? Sekalian cek Jarwadi Bulan juga ya."
- Gold: PERSON [11,26) "Cahya Wulandari"
- Raw: PERSON [11,16) "Cahya"; score=0.8522786498069763; lolos threshold 0.64: True
- Raw: PERSON [17,26) "Wulandari"; score=0.8030206561088562; lolos threshold 0.64: True
- Post PERSON: PERSON [11,16) "Cahya"; score=0.8523; PERSON [17,26) "Wulandari"; score=0.803
- Label FN lama: `model_split_name`; gap raw: `[' ']`.

### S16 — ID 199 (colloquial)

- Teks asli: "gw udah chat Cakrawangsa Maryadi, tapi belum dibales. Sekalian cek Hafshah Firgantoro juga ya."
- Gold: PERSON [13,32) "Cakrawangsa Maryadi"
- Raw: PERSON [8,24) "chat Cakrawangsa"; score=0.5836808681488037; lolos threshold 0.64: False
- Raw: PERSON [25,32) "Maryadi"; score=0.8784184455871582; lolos threshold 0.64: True
- Post PERSON: PERSON [0,7) "gw udah"; score=0.717; PERSON [25,32) "Maryadi"; score=0.8784; PERSON [67,85) "Hafshah Firgantoro"; score=0.9505
- Label FN lama: `model_split_name`; gap raw: `[' ']`.

### S17 — ID 210 (mixed)

- Teks asli: "Please update the record for Nugraha Purwanti and send the confirmation email."
- Gold: PERSON [29,45) "Nugraha Purwanti"
- Raw: PERSON [29,36) "Nugraha"; score=0.6066919565200806; lolos threshold 0.64: False
- Raw: PERSON [37,45) "Purwanti"; score=0.4910377860069275; lolos threshold 0.64: False
- Post PERSON: (kosong)
- Label FN lama: `below_threshold`; gap raw: `[' ']`.

### S18 — ID 220 (mixed)

- Teks asli: "Please update the record for Wage Prasetya and send the confirmation email."
- Gold: PERSON [29,42) "Wage Prasetya"
- Raw: PERSON [29,33) "Wage"; score=0.5492638349533081; lolos threshold 0.64: False
- Raw: PERSON [34,42) "Prasetya"; score=0.7644451856613159; lolos threshold 0.64: True
- Post PERSON: PERSON [34,42) "Prasetya"; score=0.7644
- Label FN lama: `model_split_name`; gap raw: `[' ']`.

### S19 — ID 229 (mixed)

- Teks asli: "Silakan hubungi Winda Nasyiah if you need further assistance."
- Gold: PERSON [16,29) "Winda Nasyiah"
- Raw: PERSON [16,21) "Winda"; score=0.48413750529289246; lolos threshold 0.64: False
- Raw: PERSON [22,29) "Nasyiah"; score=0.5375369787216187; lolos threshold 0.64: False
- Post PERSON: (kosong)
- Label FN lama: `below_threshold`; gap raw: `[' ']`.

### S20 — ID 234 (mixed)

- Teks asli: "Kindly contact Nilam Putra for the next onboarding session. Please also check Calista Latupono."
- Gold: PERSON [78,94) "Calista Latupono"
- Raw: PERSON [78,85) "Calista"; score=0.368994802236557; lolos threshold 0.64: False
- Raw: PERSON [86,94) "Latupono"; score=0.868897020816803; lolos threshold 0.64: True
- Post PERSON: PERSON [86,94) "Latupono"; score=0.8689
- Label FN lama: `model_split_name`; gap raw: `[' ']`.

### S21 — ID 255 (mixed)

- Teks asli: "Data milik Jelita Maya sudah di-update di sistem, please verify. Please also check Luhung Waskita."
- Gold: PERSON [83,97) "Luhung Waskita"
- Raw: PERSON [83,89) "Luhung"; score=0.628380537033081; lolos threshold 0.64: False
- Raw: PERSON [90,97) "Waskita"; score=0.6447826027870178; lolos threshold 0.64: True
- Post PERSON: PERSON [11,22) "Jelita Maya"; score=0.8379; PERSON [90,97) "Waskita"; score=0.6448
- Label FN lama: `model_split_name`; gap raw: `[' ']`.

### S22 — ID 277 (mixed)

- Teks asli: "Mohon cc Dariati Maya saat mengirim email ke client."
- Gold: PERSON [9,21) "Dariati Maya"
- Raw: PERSON [9,16) "Dariati"; score=0.7333768010139465; lolos threshold 0.64: True
- Raw: PERSON [17,21) "Maya"; score=0.6458903551101685; lolos threshold 0.64: True
- Post PERSON: PERSON [9,16) "Dariati"; score=0.7334; PERSON [17,21) "Maya"; score=0.6459
- Label FN lama: `model_split_name`; gap raw: `[' ']`.

### S23 — ID 295 (mixed)

- Teks asli: "Data milik Bapak Pranata Mangunsong sudah di-update di sistem, please verify. Please also check Ikhsan Dewi."
- Gold: PERSON [96,107) "Ikhsan Dewi"
- Raw: PERSON [96,102) "Ikhsan"; score=0.5125826001167297; lolos threshold 0.64: False
- Raw: PERSON [103,107) "Dewi"; score=0.4572054445743561; lolos threshold 0.64: False
- Post PERSON: PERSON [11,16) "Bapak"; score=0.8468; PERSON [17,35) "Pranata Mangunsong"; score=0.8589
- Label FN lama: `below_threshold`; gap raw: `[' ']`.

### S24 — ID 296 (mixed)

- Teks asli: "We need approval from Cagak Maya before proceeding with the request. Please also check Radit Wasita."
- Gold: PERSON [22,32) "Cagak Maya"
- Raw: PERSON [22,27) "Cagak"; score=0.3912823796272278; lolos threshold 0.64: False
- Raw: PERSON [28,32) "Maya"; score=0.43295085430145264; lolos threshold 0.64: False
- Post PERSON: PERSON [93,99) "Wasita"; score=0.6543
- Label FN lama: `below_threshold`; gap raw: `[' ']`.

### S25 — ID 296 (mixed)

- Teks asli: "We need approval from Cagak Maya before proceeding with the request. Please also check Radit Wasita."
- Gold: PERSON [87,99) "Radit Wasita"
- Raw: PERSON [87,92) "Radit"; score=0.4393024742603302; lolos threshold 0.64: False
- Raw: PERSON [93,99) "Wasita"; score=0.6542510986328125; lolos threshold 0.64: True
- Post PERSON: PERSON [93,99) "Wasita"; score=0.6543
- Label FN lama: `model_split_name`; gap raw: `[' ']`.

## Seluruh kontrol yang berubah

Dari 100 kontrol, 11 berubah (11.0%). Kategori berdasarkan tipe pada `pred_all`: **PERSON only=11; other only=0; both=0**. Span PERSON pada kontrol: 14. K4 artefak menghitung kontrol dengan PERSON dan teks berubah, bukan semua tipe; pada data ini hitungannya dibandingkan langsung di audit. Kategori menunjukkan asosiasi dengan entitas tersimpan, bukan eksperimen kausal penghilangan tiap entitas.

### Kontrol ID 440 — PERSON only

- Teks: "Apa arti kata eka dalam KBBI?"
- Masked: "Apa arti kata [PERSON] dalam KBBI?"
- Subtipe: `common_word`; gold PERSON kosong.
- pred_all: PERSON [14,17) "eka"; score=0.9707

### Kontrol ID 443 — PERSON only

- Teks: "Apa perbedaan fajar dan rizki?"
- Masked: "Apa perbedaan [PERSON] dan [PERSON]?"
- Subtipe: `common_word`; gold PERSON kosong.
- pred_all: PERSON [14,19) "fajar"; score=0.9849
- pred_all: PERSON [24,29) "rizki"; score=0.9658

### Kontrol ID 445 — PERSON only

- Teks: "Apakah budi termasuk kata baku?"
- Masked: "Apakah [PERSON] termasuk kata [PERSON]?"
- Subtipe: `common_word`; gold PERSON kosong.
- pred_all: PERSON [7,11) "budi"; score=0.9897
- pred_all: PERSON [26,30) "baku"; score=0.693

### Kontrol ID 446 — PERSON only

- Teks: "Tolong buatkan contoh kalimat dengan kata ayu."
- Masked: "Tolong buatkan contoh kalimat dengan kata [PERSON]."
- Subtipe: `common_word`; gold PERSON kosong.
- pred_all: PERSON [42,45) "ayu"; score=0.9817

### Kontrol ID 449 — PERSON only

- Teks: "Bagaimana penggunaan wulan yang benar?"
- Masked: "Bagaimana penggunaan [PERSON] yang benar?"
- Subtipe: `common_word`; gold PERSON kosong.
- pred_all: PERSON [21,26) "wulan"; score=0.9048

### Kontrol ID 490 — PERSON only

- Teks: "apa arti kata dian dalam kbbi?"
- Masked: "apa arti kata [PERSON] dalam kbbi?"
- Subtipe: `common_word`; gold PERSON kosong.
- pred_all: PERSON [14,18) "dian"; score=0.9516

### Kontrol ID 491 — PERSON only

- Teks: "bagaimana cara membuat indah?"
- Masked: "bagaimana cara membuat [PERSON]?"
- Subtipe: `common_word`; gold PERSON kosong.
- pred_all: PERSON [23,28) "indah"; score=0.9061

### Kontrol ID 493 — PERSON only

- Teks: "apa perbedaan indah dan eka?"
- Masked: "apa perbedaan [PERSON] dan [PERSON]?"
- Subtipe: `common_word`; gold PERSON kosong.
- pred_all: PERSON [14,19) "indah"; score=0.9777
- pred_all: PERSON [24,27) "eka"; score=0.9576

### Kontrol ID 495 — PERSON only

- Teks: "apakah jaya termasuk kata baku?"
- Masked: "apakah [PERSON] termasuk kata baku?"
- Subtipe: `common_word`; gold PERSON kosong.
- pred_all: PERSON [7,11) "jaya"; score=0.8305

### Kontrol ID 497 — PERSON only

- Teks: "mengapa ratna penting dalam bahasa indonesia?"
- Masked: "mengapa [PERSON] penting dalam bahasa indonesia?"
- Subtipe: `common_word`; gold PERSON kosong.
- pred_all: PERSON [8,13) "ratna"; score=0.9313

### Kontrol ID 498 — PERSON only

- Teks: "apa sinonim dari kata wulan?"
- Masked: "apa sinonim dari kata [PERSON]?"
- Subtipe: `common_word`; gold PERSON kosong.
- pred_all: PERSON [22,27) "wulan"; score=0.9835

## Kesimpulan dan keterbatasan

Pemotongan common-ending dan fragmentasi model harus dipisahkan berdasarkan raw, bukan nama kategori lama saja. Kontrol kata umum menguji makna leksikal, bukan nama orang; PERSON di kontrol itu adalah FP walau skornya tinggi. Kebijakan gold sintetis mengecualikan title template namun mempertahankan seluruh nama; DEV tidak menormalisasi title/suffix di luar anotasi BIO. Diagnosis ini tidak mengubah aturan, threshold, backend, atau artefak evaluasi.

Raw dan post berasal dari dua pemanggilan berbeda pada evaluasi lama. Replay fungsi trimming membuktikan mekanisme yang konsisten dengan artefak tersimpan, bukan tracing internal pemanggilan backend saat itu. Pemeriksaan hash membuktikan input tidak berubah selama diagnosis. Artefak TEST dan korpus gabungan tidak diperlukan atau dibuka.

### Ketidaksesuaian audit

Tidak ditemukan ketidaksesuaian hitungan/identitas span pada audit yang dijalankan. Perbedaan definisi label, metadata gelar, dan keterbatasan bukti telah dijelaskan di atas.
