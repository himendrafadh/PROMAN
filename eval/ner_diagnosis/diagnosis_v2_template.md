# Diagnosis v2: kebocoran fragmen, K4, dan pola templat (tanpa perubahan backend)

## Ringkasan temuan

Konfigurasi dibekukan: aggregation `max`, threshold 0.50, postprocessing terbaru (hash sumber terverifikasi sama dengan `final_config.json`). Tidak ada kode backend yang diubah.

1. **K4 TEST-1 = 14/100, 100% disebabkan PERSON** (0 dari recognizer lain). Seluruhnya di subtipe `common_word` (14 dari 20 kontrol, 70%); `safe_generic` 0/60 dan `non_person_entity` 0/20. Pemicunya kata yang juga nama depan umum (mis. *dian, jaya, sari*) di konteks yang jelas membahas kata (`kata X`, `kosakata X`).
2. **Aturan filter leksikal dari ronde sebelumnya tidak menggeneralisasi, dan itu salah satu penyebab K4 DEV 6 vs TEST 14.** Pola regex ditulis dengan melihat templat kontrol DEV: keenam templat DEV yang memuat penanda "kata/arti/makna/sinonim" tertutup, sedangkan 6 K4 DEV yang tersisa semuanya dari templat tanpa penanda. Frasa baru di TEST-1 (`Tuliskan kata X`, `Cari rima untuk kata X`, `... pada kata X dan Y`, `kosakata X`) tidak tercakup. Penurunan K4 DEV oleh aturan itu (11 → 4 pada threshold saat itu; 6 pada threshold final 0.50) bersifat in-sample, bukan bukti generalisasi.
3. **Kebocoran fragmen 129/532 (24.2%)**: 85 nama (65.9% dari yang bocor) tidak terdeteksi sama sekali, 33 (25.6%) terdeteksi sebagian, 11 (8.5%) berskor di bawah 0.50, 0 dibuang postprocessing. **Postprocessing bukan penyebab kebocoran saat ini**; sumbernya model.
4. **Sebagian besar nama yang terlewat bukan "tidak dilihat" model, tetapi diberi label lain**: 59 dari 85 nama yang tidak terdeteksi (TEST-1) dan 36 dari 75 (DEV) beririsan dengan label non-PER (terutama ORG, lalu LOC). ORG/LOC tidak ikut di-mask oleh backend.
5. **Kesenjangan DEV vs TEST-1 untuk metrik nama kecil** (FN strict/gold 37.8% vs 36.8%; partial recall 83.27% vs 81.95%), jadi kekurangan ini bersifat inheren pada model + data, bukan overfit. Pengecualian jelas hanya K4 (poin 2).
6. **44 dari 196 FN strict TEST-1 berasal dari satu templat tambahan** ("Add {name2} ..."): kata kerja imperatif Inggris di awal kalimat ikut terbawa ke span nama. Ditambah "Assign {name}" (11 token), pola ini menyumbang sekitar 28% FN strict TEST-1. Pola ini tidak ada di DEV, sehingga tidak ikut tertangkap saat tuning.
7. **Jarak ke target partial recall ≥85%**: TEST-1 butuh TP ≥ 453 dari 532 (sekarang 436, kurang 17 nama); DEV butuh ≥ 432 dari 508 (sekarang 423, kurang 9). Dari 96 nama yang sama sekali terlewat di TEST-1 cukup ± 18% yang diselamatkan. Ini sekadar ukuran masalah, bukan dasar memilih threshold.
8. **SYNTH-TEST-2 dibekukan** (seed 20270214, hash di bawah), tidak dijalankan. Berbeda dari TEST-1, ia memuat nama 1 dan 3 token, nama di awal kalimat, dan nama dalam daftar, yang tidak ada di DEV maupun TEST-1.

> **Status SYNTH-TEST-1: tidak lagi bersih.** Isi, label, dan kesalahannya sudah dibaca untuk diagnosis ini. Tidak boleh dipakai memilih aturan atau threshold. Evaluasi akhir perbaikan berikutnya harus memakai SYNTH-TEST-2.

## 0. Ruang lingkup, aturan disiplin, dan apa yang dijalankan

| Hal | Status |
| --- | --- |
| Backend (`main.py`, `person_postprocessing.py`) | tidak diubah; hash sama dengan `final_config.json` |
| SYNTH-TEST-1 | dibaca hanya-baca untuk diagnosis; **model dijalankan sekali lagi untuk mengambil skor mentah** (di bawah threshold) karena evaluator final tidak menyimpannya. Replay postprocessing pada skor mentah diverifikasi **identik** dengan 500 prediksi final tersimpan (tipe, offset, skor 4 desimal) di DEV dan TEST-1. Tidak ada threshold/aturan yang dipilih darinya. |
| SYNTH-TEST-2 | dibekukan dan dikunci (read-only + `synth_test2_lock.json`); **model tidak dijalankan**, prediksi tidak ada. Teks templatnya sengaja tidak ditampilkan di laporan (hanya ID, tag, hash), agar tidak menggoda untuk menyesuaikan aturan; teks ada di manifest untuk audit. |
| IndoNLU TEST | tidak dijalankan. IndoNLU DEV hanya dibaca untuk menghitung paparan konteks pemicu (statistik anotasi), tanpa menjalankan model. |
| Statistik | interval Wilson 95% per sel; sel kecil (n<30) hanya indikatif. Tanpa koreksi perbandingan ganda. Fitur templat saling berkelindan, jadi pola adalah **asosiasi**, bukan sebab-akibat. |

Definisi metrik tetap sama dengan `reports/synthetic_person_report.md`. Definisi tambahan:

- **Kelas kebocoran** (per entitas gold yang bocor, saling lepas, urutan prioritas): token gold ≥3 huruf yang tidak tertutup union `pred_all` disebut *tertinggal*.
  - **i. tidak terdeteksi sama sekali**: tidak ada prediksi akhir yang beririsan dengan gold, dan tidak ada span PERSON mentah (skor berapa pun) di token tertinggal. Subinfo: label non-PER dari model pada token itu.
  - **ii. terdeteksi sebagian**: ada prediksi akhir yang beririsan dengan gold tetapi ≥1 token tertinggal.
  - **iii. skor di bawah threshold**: tidak ada prediksi akhir beririsan, tetapi ada span PERSON mentah dengan skor <0.50 di token tertinggal.
  - **iv. dibuang postprocessing**: ada span PERSON mentah dengan skor ≥0.50 yang hilang di postprocessing/pembersihan.
- **Jenis kesalahan batas** (FN/FP strict non-kontrol): `terlalu panjang` (prediksi memuat gold + token lain), `terlalu pendek` (prediksi hanya sebagian gold), `terpecah`, `bergeser`, `tidak terdeteksi`, `spurious`. Satu kesalahan batas menghasilkan satu FN **dan** satu FP strict.
- **Fitur templat** (posisi nama, kata sebelum, konteks kiri) diturunkan otomatis dari struktur templat; kolom "Kata sebelum" ditampilkan agar bisa diaudit.

## 1a. K4: 14 prompt kontrol yang berubah di SYNTH-TEST-1

**Jawaban: 14 dari 14 disebabkan PERSON; 0 dari recognizer lain** (ID_NIK/ID_PHONE/ID_NPWP/ID_ADDRESS/EMAIL tidak pernah terpicu; kontrol memang tidak memuat angka atau email). Tidak ada kasus campuran.

{{include:sections/test1_k4.md}}

Pembacaan:

- Semua 14 prompt punya penanda eksplisit yang membahas kata (`kata` 11×, `kosakata` 3×) langsung sebelum istilah pertama; istilah kedua mengikuti `dan` (5 span). Skor 0.70-0.99: model yakin ini nama.
- Perbandingan dengan DEV (6 K4, semuanya PERSON saja, 6 dari 20 `common_word`):

{{include:sections/dev_k4.md}}

- **Perbedaan mekanisme**: K4 DEV yang tersisa berada di templat tanpa penanda (`Apa perbedaan X dan Y?`, `Di mana saya bisa menemukan X?`, `Bagaimana cara membuat X?`, `penggunaan X yang benar`). K4 TEST-1 berada di templat **dengan** penanda yang frasanya belum pernah dilihat aturan. Aturan lama mencakup tepat enam templat DEV berpenanda (`arti kata`, `makna`, `sinonim dari kata`, `dengan kata`, `termasuk kata baku`, `penting dalam bahasa`).
- **Ambiguitas yang tidak bisa diselesaikan aturan**: `Di mana saya bisa menemukan jaya?` memuat kata yang memang nama depan umum dan tidak ada penanda bahasa. Untuk filter privasi, me-mask-nya bisa dianggap perilaku wajar. Subtipe `common_word` adalah 20% dari kontrol; target K4 ≤5% berarti hampir seluruh subtipe ini harus lolos, termasuk yang tanpa penanda. **Saran**: laporkan K4 terpisah untuk kontrol berpenanda dan tanpa penanda, dan tinjau apakah target ≤5% memang dimaksudkan untuk keduanya.
- Casing tidak membedakan (lower 8/50 vs normal 6/50), sejalan dengan tokenizer `do_lower_case=true`.

## 1b. Kebocoran fragmen 24.25% (129/532) di SYNTH-TEST-1

Pembanding DEV: 146/508 (28.7%). Total bocor dari kode analisis sama persis dengan `fragment_leakage` evaluator (129 dan 146; ada assert).

{{include:sections/test1_leak.md}}

**Pembanding DEV (analisis yang sama):**

{{include:sections/dev_leak.md}}

**Konteks kiri dan label model pada nama yang bocor** (untuk kebutuhan usulan; diturunkan dari struktur teks, bukan dari aturan baru). "Honorifik" = bapak/ibu/pak/bu/sdr/dr/prof/h/hj/yth/kak/mr/si langsung sebelum nama; "relasional" = kepada/untuk/bagi/buat/ke/sama/oleh/milik/punya/dari/dengan.

TEST-1:

{{include:sections/test1_evidence.md}}

DEV:

{{include:sections/dev_evidence.md}}

Pembacaan:

1. **(i) tidak terdeteksi sama sekali = 65.9% dari kebocoran TEST-1 (51.4% di DEV)**. Dari 85 nama itu, 59 beririsan dengan label non-PER (ORG 34, LOC 18, EVT 8, lainnya sedikit; satu nama bisa punya >1 label), median skor label itu 0.63; 26 sama sekali tanpa label. DEV serupa: ORG 27 dari 36 yang berlabel. Jadi lebih dari separuh adalah **kebingungan label** (nama marga/nama jarang dibaca sebagai ORG/LOC), bukan ketiadaan sinyal.
2. **(ii) terdeteksi sebagian = 25.6% (TEST-1) dan 41.8% (DEV)**. Fragmen yang tertinggal hampir seluruhnya "tidak terdeteksi" oleh model (24/33 TEST-1; 46/61 DEV) dan sisanya berlabel lain (9; 13). Hampir tidak ada yang "di bawah threshold" (0 di TEST-1; 2 di DEV). **Posisi token yang tertinggal tidak konsisten antar set**: TEST-1 kebanyakan token akhir (24 akhir vs 9 awal), DEV sebaliknya (33 awal vs 28 akhir). Tidak ada dasar untuk aturan "perluas ke kanan" atau "perluas ke kiri" saja.
3. **(iii) di bawah threshold = 8.5% (11 nama)**. Skor mentah token berkisar 0.36-0.50 (median 0.47). Angka ini deskriptif; threshold dipilih ulang hanya di DEV. Sweep DEV sebelumnya menunjukkan menurunkan threshold ke 0.40-0.45 tidak menutup target recall.
4. **Panjang nama**: seluruh gold di SYNTH-DEV dan SYNTH-TEST-1 terdiri dari 2 token (532 dan 508). **Pertanyaan per panjang 1 dan 3+ token tidak dapat dijawab dari kedua set ini.** SYNTH-TEST-2 memuat 89 nama 1-token, 402 2-token, 70 3-token untuk menjawabnya.
5. **Per jenis templat**: kolokial paling bocor di kedua set (TEST-1 40.0%, DEV 38.6%); formal paling rendah (18.8%; 15.9%); campur tidak konsisten (14.4% vs 32.0%), jadi bergantung templat, bukan register.
6. **Per casing**: TEST-1 lower 27.9% vs normal 23.0%; DEV lower 23.8% vs normal 30.4%. Arahnya berlawanan dan CI saling menutup; tidak ada efek casing yang konsisten (konsisten dengan model uncased).
7. **Gelar di depan nama menurunkan kebocoran sekitar 2.5 kali di kedua set** (TEST-1 11.5% vs 28.4%; DEV 14.2% vs 34.7%). Model sendiri memakai honorifik sebagai petunjuk; kasus sulit adalah nama tanpa gelar.
8. **Nama yang berakhiran nama belakang umum (Putri/Raja/Ratu/Bulan/Putra/Sari/Dewi/Budi/Maya) lebih sering bocor** (TEST-1 38.4% vs 18.6%; DEV 38.0% vs 24.9%), padahal aturan trailing-common sudah dihapus. Catatan: set sintetis memakai kata-kata ini pada ±30% nama; prevalensi di dunia nyata tidak diketahui.
9. **Penyebutan kedua (kalimat tambahan)** tidak lebih mudah: TEST-1 19.7% vs 25.8% bocor; arahnya berbeda dari FN strict karena FN nama-2 di TEST-1 didominasi masalah batas ("Add", lihat 1c).

## 1c. 63 templat TEST-1 vs templat DEV

Ringkasan agregat (FN dan FP strict non-kontrol):

| Set | Gold | FN strict | FN/gold | FP strict (non-kontrol) | Partial FN | Partial recall |
| --- | --- | --- | --- | --- | --- | --- |
| SYNTH-DEV | 508 | 192 | 37.8% | 144 (termasuk 8 dari kontrol) | 85 | 83.27% |
| SYNTH-TEST-1 | 532 | 196 | 36.8% | 141 (termasuk 19 dari kontrol) | 96 | 81.95% |

Templat baru tidak lebih sulit secara agregat. Perbedaan ada pada **jenis** kesalahan: DEV didominasi `terlalu pendek` (57) dan `tidak terdeteksi` (85); TEST-1 oleh `tidak terdeteksi` (96) dan `terlalu panjang` (67).

### TEST-1 (30 templat nama + 3 tambahan + 30 kontrol)

{{include:sections/test1_templates.md}}

### DEV (comparator; templat dipetakan dari definisi `synthetic_person_eval.py` dengan regex, 0 prompt ambigu)

{{include:sections/dev_templates.md}}

### Templat terburuk dan polanya

**FN strict terbanyak, TEST-1** (FN nama-1 / nama-2 dipisah karena kalimat tambahan ikut mengotori templat utama):

1. `mixed_07` "Assign {title}{name} ...": 18 FN dari 19 gold (94.7%). Kata kerja imperatif Inggris di awal kalimat ikut masuk ke span (`Assign <nama>`). Pola linguistik: **nama langsung setelah kata kerja imperatif kapital di awal kalimat, campur Inggris**.
2. `mixed_08` "... milik {name} ...": 13 FN; 7 di antaranya nama-2 ("Add ...").
3. `colloquial_10` "boleh titip bekal ke {name} nggak ...": 12 FN (70.6%), terutama tidak terdeteksi (partial FN 9). Pola: **kolokial, nama setelah preposisi `ke`**. Dari 12 nama yang bocor, 5 diberi label LOC (dibaca sebagai tujuan: `ke X`), 1 ORG/NOR; hanya 4 yang berlabel PER sebagian.
4. `colloquial_01` (`barusan {name}`) 50% dan `colloquial_05` (`punya {name}`) 52.9%: kolokial, nama setelah partikel waktu/posesif.
5. `formal_02` "Penyerahan sertifikat kepada {name} akan ...": 57.1% bocor padahal formal; **nama setelah `kepada` dalam kalimat panjang**. Dari 8 nama bocor, 7 berlabel ORG/EVT oleh model (3 hanya ORG, 3 ORG+EVT, 1 EVT+PER di bawah threshold), 1 tanpa label.

**Kalimat tambahan campur "Add {name2}"**: 47 dari 48 nama-2 gagal strict, 44 karena `Add` ikut tertelan. Ini **satu templat tunggal** yang menyumbang 22.4% (44/196) FN strict TEST-1 dan sebab utama "campur" tampak paling buruk di strict (45.9%) tetapi terbaik di partial (12.2% FN partial): masalahnya batas, bukan deteksi.

**FP strict terbanyak, TEST-1**:

1. `mixed_07`: 17 FP (pasangan dari FN `Assign`).
2. `colloquial_02` "titip bilang ke {name}, ...": 15 FP, 14 di antaranya span spurious `titip` (token pertama prompt, huruf kecil) berskor 0.977-0.979. Pola: **token pertama kalimat kolokial yang berupa kata kerja** dilabeli PERSON.
3. `mixed_08` 8 FP, `mixed_05`/`mixed_09` 7 FP: pasangan FN "terlalu panjang".

**FP spurious non-kontrol**: TEST-1 22 (`titip` 14, `sdr` 5, `add` 2, `wah` 1); DEV 29 (`gw` 18, `yth` 6, `cc` 2, `dr`/`sdr` 2, `cc h.` 1). **15/22 (TEST-1) dan 18/29 (DEV) berada di offset 0**, yaitu token pertama prompt. Sebagian adalah honorifik berdiri sendiri (`sdr`, `yth`, `dr`), sebagian kata ganti/kata kerja kolokial (`gw`, `titip`).

### Pola linguistik: agregat fitur dan jenis kesalahan

Agregat memakai fitur struktural templat (otomatis). Tabel DEV dan TEST-1 saling berdampingan di bagian per-templat di atas; ringkasnya:

| Pola | TEST-1 | DEV | Konsisten? |
| --- | --- | --- | --- |
| Nama di **awal kalimat** | tidak ada templat | tidak ada templat | **tidak teruji** (ada di TEST-2) |
| Nama **dalam daftar** ("A, B, dan C") | tidak ada templat | tidak ada templat | **tidak teruji** (ada di TEST-2) |
| Setelah **kata kerja / nomina** | FN 37.7%, bocor 22.2% | FN 36.5%, bocor 27.8% | ya, sedang |
| Setelah **preposisi** (kepada/untuk/bagi/oleh/ke/buat) | FN 36.6%, bocor 27.8% | FN 40.8%, bocor 24.5% | ya, sedang-tinggi |
| Setelah **posesif** (milik/punya) | FN 59.5%, bocor 37.8% | FN 29.4%, bocor 23.5% | **tidak** (TEST-1 terdongkrak "Add"/titip-bekal) |
| Setelah **koma** (klausa pembuka) | FN 26.6%, bocor 16.0% | FN 35.3%, bocor 35.3% (n kecil) | lemah |
| Nama di **akhir kalimat** | FN 17.1%, bocor 5.7% (35 gold, 2 templat) | tidak ada templat | indikatif saja |
| **Kolokial** | partial FN 28.6%, bocor 40.0% | 24.1%, 38.6% | **ya**, terburuk untuk deteksi |
| **Formal** | 13.6%, 18.8% | 6.5%, 15.9% | ya, terbaik |
| **Campur Inggris** | strict FN 45.9% tapi partial FN 12.2% | 40.7% / 19.8% | kesalahannya di **batas**, bukan deteksi (TEST-1) |
| **Casing** lower vs normal | FN 39.7% vs 35.9% | 34.9% vs 38.7% | **tidak** konsisten |

Jenis kesalahan (strict, non-kontrol) dan token tambahan pada `terlalu panjang`. Catatan: tabel token di atas menghitung **semua** token tambahan; angka di teks berikut menghitung **token pertama di kiri nama** per kasus.

- TEST-1 FN: tidak terdeteksi 96, terlalu panjang 67, terlalu pendek 32, bergeser 1. Dari 67 `terlalu panjang` (dihitung dari token pertama di kiri nama): 12 berawalan gelar (`H.` 9, `Bapak`/`Ibu`/`Pak` 1 masing-masing), 55 berawalan kata kerja imperatif Inggris (`Add` 44, `Assign` 11).
- DEV FN: tidak terdeteksi 85, terlalu pendek 57, terlalu panjang 46, bergeser 4. Dari 46: 18 berawalan gelar (`H.` 13, `Yth.` 2, `Ibu` 2, `Pak` 1), 3 berawalan partikel `si`, 17 berawalan kata kolokial/serapan (`gw` 8, `cc` 5, `chat` 4), 8 hanya kelebihan di kanan nama (`regarding`).
- **Honorifik `H.` tidak ada di daftar gelar** `TITLE_WORDS` (hanya `h` kosong), sehingga ikut terprediksi sebagai bagian nama; kebijakan gold sintetis menempatkan gelar di luar span.
- **Interaksi merge-vs-trim** (terverifikasi pada span mentah): 3 kasus di masing-masing set (DEV dan TEST-1) gelar yang dikenal `TITLE_WORDS` (`Bapak`/`Ibu`/`Pak`, skor mentah 0.58-0.90) dikeluarkan model sebagai span PERSON **terpisah** dari namanya. Penghapusan gelar hanya berlaku bila span punya >1 token, sehingga span `Ibu` berdiri sendiri dipertahankan lalu **digabung** oleh langkah merge ke nama di sebelahnya, dan gelar ikut masuk ke prediksi akhir.

## 2. SYNTH-TEST-2 (dibekukan, tidak dijalankan)

{{test2_summary}}

**Cara pemakaian yang disarankan nanti** (belum diimplementasikan): bekukan konfigurasi dan hash kode terlebih dahulu; jalankan satu kali dengan penanda eksklusif seperti pada TEST-1. Runner final saat ini (`person_final_evaluation.py`) terikat ke jalur TEST-1, jadi perlu mode `test2` terpisah. Jangan membuka teks templat TEST-2 sebelum konfigurasi akhir dibekukan.

## 3. Usulan perbaikan (maksimal 3; belum diimplementasikan)

Semua usulan harus dipilih dan dituning **hanya** di SYNTH-DEV (+ himpunan probe DEV baru bila disebut) dan dijaga oleh IndoNLU DEV (strict F1 turun ≤1 pp, partial F1 turun ≤0.5 pp, baik terhadap baseline maupun langkah terakhir yang diterima). Evaluasi terakhir satu kali pada TEST-2.

**Batas penjaga IndoNLU DEV yang perlu diketahui** (dihitung dari anotasi DEV, tanpa menjalankan model):

- Seluruh 417 kalimat IndoNLU DEV **huruf kecil**; tidak ada satu pun huruf kapital. Usulan yang bergantung pada kapitalisasi tidak dapat diuji regresinya di sana.
- Kemunculan `kata X` sebanyak 29, **seluruhnya didahului tanda baca/kutip atau awal teks** (atribusi berita "..., kata Tito"); 17 di antaranya PERSON. Tidak ada contoh `kata X` setelah kata biasa, jadi penjaga tidak dapat mendeteksi kerugian pada konstruksi metalinguistik.
- Setelah kata relasional, token berikutnya jarang PERSON: `kepada` 1 dari 22 (7 IND, 2 PLC), `untuk` 0 dari 71, `bagi` 0 dari 5, `oleh` 5 dari 24, `dari` 1 dari 61, `dengan` 4 dari 87. **Preposisi bukan pemicu nama yang spesifik di data berita**; honorifik hanya 5 kemunculan (3 PPL).
- Karena itu, tiap usulan memerlukan himpunan DEV tambahan (lihat "Cara uji"), dibuat dengan seed baru dan dicek tidak beririsan dengan DEV/TEST-1/TEST-2 (assert hash teks dan templat).

### P1. Generalisasi penanda metalinguistik (target: K4)

- **Hipotesis**: istilah yang langsung didahului penanda bahasa (`kata`, `kosakata`, `istilah`, `huruf pada kata`, `ejaan`) *dan* penanda itu tidak didahului tanda baca/kutip (jadi bukan atribusi "..., kata X") adalah sebutan kata, bukan orang; daftar `X dan Y` yang melanjutkan istilah tersebut ikut diperlakukan sama. Bukti: 14/14 K4 TEST-1 berpenanda `kata`/`kosakata` (11 dan 3), 5 span kedua mengikuti `dan`; 29/29 `kata X` di IndoNLU DEV didahului tanda baca/kutip atau berada di awal teks (atribusi berita), jadi pembeda "tidak didahului tanda baca" memisahkan atribusi berita dari metalinguistik, setidaknya di data ini.
- **Efek yang diharapkan (batas atas dari bukti)**: sampai 14 prompt K4 TEST-1 (observasi saja; jangan dipakai tuning). Di SYNTH-DEV efeknya ≈0 pada K4 (6 sisa semuanya tanpa penanda).
- **Risiko FP/FN**: yang berisiko adalah **FN nama asli**: `sampaikan kata Budi ke tim`, `menurut kata Pak Andi`, nama satu kata setelah `kata`. Mitigasi: hanya istilah **satu token tanpa gelar dan tanpa token kapital kedua** (nama dua kata seperti `kata Budi Santoso` tetap PERSON); tidak berlaku bila penanda diawali tanda baca atau kata ucap (`ujar`, `kata` di klausa pelaporan). Risiko menyerupai ronde sebelumnya: aturan yang pas dengan frasa yang dilihat. Jangan mengambil frasa dari templat TEST-1.
- **Cara uji**:
  1. Bangun *DEV-META* (seed baru, ≥100 prompt): negatif = sebutan kata berpenanda dengan frasa beragam (≥15 templat, termasuk daftar `A dan B`); positif = nama asli setelah `kata`/`kosakata`/`istilah` dalam atribusi tengah kalimat, nama 1 dan 2 token.
  2. Terima hanya jika: K4 pada negatif DEV-META turun ≥50% relatif, recall pada positif DEV-META turun ≤2 pp, SYNTH-DEV strict/partial F1 tidak turun, IndoNLU DEV dalam batas guard (mengingat penjaga ini tidak punya kasus berisiko, kriteria 2 yang utama).
  3. Laporkan K4 terpisah **berpenanda** dan **tanpa penanda**; K4 tanpa penanda diperkirakan tetap 6/100 dan memerlukan keputusan definisi, bukan aturan.

### P2. Kebersihan tepi span dengan kelas tertutup (target: FN/FP strict dari batas)

- **Hipotesis**: tiga kebocoran batas disebabkan kelas kata tertutup yang dapat didaftar tanpa melihat nama: (a) gelar/honorifik tidak lengkap (`H.`, `Hj.`, `Kak`, `Mr.`, `Mrs.`, `Yth.`, `Sdr.`); (b) urutan **merge sebelum trim gelar** meloloskan gelar yang dipisah model (3 kasus di tiap set); (c) honorifik atau kata ganti kolokial berdiri sendiri sebagai span (`Sdr`, `Yth`, `Dr`, `gw`) yang diprediksi PERSON.
- **Bukti ukuran (DEV)**: 18 dari 46 FN `terlalu panjang` berawalan gelar (plus 3 `si`); spurious DEV 29 (dari itu `gw` 18, `yth` 6, `dr`/`sdr` 2). TEST-1: 12 FN berawalan gelar, `sdr` 5 spurious. Batas atas strict recall DEV ≈ +3.5 pp (18/508) dan TEST-1 ≈ +2.3 pp (12/532), ditambah pengurangan FP. Ini batas atas: FN yang sama juga bisa tetap salah bila ada token tambahan lain.
- **Yang sengaja tidak diusulkan**: memangkas token awal berdaftar kata (`add`, `assign`, `chat`, `cc`, `titip`). Itu kelas terbuka dan serupa dengan aturan trailing-common yang pernah merugikan (memotong nama sah). Pola `Add/Assign` (TEST-1) dan `chat/gw/udah` (DEV) berbeda mekanismenya; satu aturan tidak mencakup keduanya. Ditangani oleh P3(b) jika hook token-level lolos uji.
- **Risiko**: kebijakan gold IndoNLU menyertakan gelar dalam span pada sedikit kasus (mis. `hj. samijem darmo putro`), jadi penghapusan gelar yang lebih luas dapat menurunkan strict di IndoNLU DEV. `Si`/`Kak` kadang bagian panggilan yang disengaja. `Dr`/`Prof` berdiri sendiri pada kalimat yang memang menyebut gelarnya.
- **Cara uji**: terapkan satu per satu (a), (b), (c); ukur delta pada SYNTH-DEV (strict/partial/FP) dan IndoNLU DEV; tambahkan probe DEV kecil untuk gelar-tanpa-nama dan nama berawalan `Si`/`Kak`. Terima tiap bagian hanya bila guard lolos dan delta strict SYNTH-DEV positif.

### P3. Lapisan probabilitas PER token-level (target: recall nama yang terlewat dan batas)

- **Hipotesis**: nama yang diberi label ORG/LOC memiliki probabilitas PER non-trivial pada token yang sama, sedangkan entitas ORG/LOC yang benar memiliki probabilitas PER rendah. Sinyal ini (probabilitas kelas PER di logit, bukan argmax) dapat memisahkan keduanya tanpa leksikon. Bukti: 59/85 nama tak terdeteksi TEST-1 dan 36/75 DEV beririsan label non-PER (median skor label 0.63 dan 0.57). Bagian (b) memakai probabilitas yang sama di tepi span ≥3 token untuk memangkas token berprobabilitas PER jauh di bawah rata-rata span (mekanisme untuk `Add/Assign/chat`, tanpa daftar kata).
- **Efek yang diharapkan**: pool whole-name miss TEST-1 96 (butuh pulih ±17 untuk 85%); DEV 85 (butuh ±9). Class (ii) fragmen: 33 (TEST-1) dan 61 (DEV).
- **Risiko FP**: tinggi. Nama merek/organisasi berkapital yang berlabel ORG dapat dibaca sebagai PERSON, dan K4 subtipe `non_person_entity` dapat naik dari 0/20; IndoNLU DEV tidak berkapital sehingga tidak mendeteksi hal ini. Biaya: butuh pass kedua (atau pipeline `aggregation_strategy="none"`) sehingga latensi p95 dapat naik; ukur.
- **Cara uji dengan kriteria berhenti dulu (go/no-go)**:
  1. **Langkah 0 (tanpa mengubah backend)**: pada DEV ekstrak probabilitas PER token-level untuk (+) span gold nama yang berlabel non-PER dan (−) entitas ORG/LOC gold sebenarnya (kontrol `non_person_entity` SYNTH-DEV dan IndoNLU DEV gold IND/PLC). Hentikan bila AUC pemisahan <0.85.
  2. Tambahkan *DEV-HN* (hard negatives, seed baru): ORG/LOC/merek berkapital setelah honorifik dan preposisi relasional; terima hanya bila FP pada DEV-HN tidak naik >1 pp dan K4 total SYNTH-DEV tidak naik.
  3. Ukur latensi median/p95 dan terima hanya bila IndoNLU DEV dalam guard.
  4. Sweep threshold probabilitas pada DEV saja, lalu dibekukan sebelum TEST-2.

**Urutan pelaksanaan yang disarankan**: P2 (murah, dapat diukur sekarang) → P1 (butuh DEV-META, risiko FN nama asli perlu diukur eksplisit) → P3 (langkah 0 sebagai gerbang; jangan lanjut bila AUC rendah). **Ekspektasi realistis**: bahkan dengan ketiganya, K4 tanpa penanda dan nama yang benar-benar tidak dikenali model (class i tanpa label, 26 dari 85 di TEST-1 dan 39 dari 75 di DEV) tidak tertangani oleh postprocessing; target partial recall ≥85% dan K4 ≤5% mungkin tetap tidak tercapai tanpa model/fine-tuning atau definisi K4 yang direvisi.

## 4. Keterbatasan

- Analisis TEST-1 mengasosiasikan templat dan kesalahan; tiap templat berbeda dalam banyak hal sekaligus (kosakata, panjang, posisi), sehingga bukan uji kausal.
- Nama sintetis (Faker id_ID, 2 token) tidak mewakili nama nyata; panjang nama 1 dan 3+ tidak teruji di DEV/TEST-1.
- Bukti penjaga IndoNLU DEV lemah untuk usulan berbasis kapitalisasi, honorifik, dan konstruksi metalinguistik (lihat batas di bagian 3).
- Pemetaan templat DEV memakai regex dari definisi generator; seluruh 500 prompt cocok tepat satu templat (0 ambigu).
- Kolom FN/FP per templat memakai definisi strict; satu kesalahan batas = 1 FN + 1 FP.

## 5. Artefak dan reproduksi

Semua dari root proyek, Windows Python venv, offline (`HF_HUB_OFFLINE=1`):

```text
.venv/Scripts/python.exe eval/ner_diagnosis/collect_raw_diagnosis_v2.py   # skor mentah DEV+TEST-1 (verifikasi replay == prediksi final)
.venv/Scripts/python.exe eval/ner_diagnosis/analyze_diagnosis_v2.py       # tabel analisis
.venv/Scripts/python.exe eval/ner_diagnosis/verify_synth_test2.py         # integritas + kunci TEST-2 (menolak menimpa)
.venv/Scripts/python.exe eval/ner_diagnosis/build_diagnosis_v2_report.py  # merakit laporan ini
```

| Berkas | Isi |
| --- | --- |
| `eval/ner_diagnosis/collect_raw_diagnosis_v2.py` | pengumpul skor mentah (diagnosis saja) |
| `eval/ner_diagnosis/analyze_diagnosis_v2.py` | analisis K4, kebocoran, templat |
| `eval/ner_diagnosis/artifacts/diagnosis_v2/` | `raw_dev.jsonl`, `raw_test1.jsonl`, `analysis.json`, `sections/*.md` |
| `eval/ner_diagnosis/freeze_synth_test2.py` | generator TEST-2 |
| `eval/ner_diagnosis/artifacts/synth_test2_frozen.jsonl`, `synth_test2_manifest.json`, `synth_test2_lock.json` | TEST-2 beku (read-only) |
| `eval/ner_diagnosis/verify_synth_test2.py` | verifikasi independen dan penguncian |
| `eval/ner_diagnosis/build_diagnosis_v2_report.py`, `diagnosis_v2_template.md` | perakit laporan dan narasinya |
