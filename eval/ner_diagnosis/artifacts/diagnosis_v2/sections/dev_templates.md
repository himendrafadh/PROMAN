**Per templat (urut FN strict)**

| Templat | Isi | Posisi nama | Kata sebelum | Prompt | Gold | FN strict | FN/gold | FN nama-1 / nama-2 | FP strict | FN partial | FP partial | Bocor/gold |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| dev_colloquial_10 | gw udah chat {name}, tapi belum dibales.{extra} | after_verb_or_noun | chat | 13 | 17 | 13 | 76.5% | 13 / 0 (dari 4 nama-2) | 18 | 0 | 5 | 5.9% |
| dev_mixed_04 | Tolong follow up ke {title}{name} regarding the pending task.{extra} | after_preposition | ke | 13 | 19 | 13 | 68.4% | 13 / 0 (dari 6 nama-2) | 11 | 2 | 0 | 26.3% |
| dev_mixed_08 | Mohon cc {title}{name} saat mengirim email ke client.{extra} | after_verb_or_noun | cc | 13 | 15 | 11 | 73.3% | 11 / 0 (dari 2 nama-2) | 10 | 4 | 3 | 40.0% |
| dev_colloquial_08 | tolong ingetin {name} soal deadline besok ya.{extra} | after_verb_or_noun | ingetin | 14 | 20 | 10 | 50.0% | 7 / 3 (dari 6 nama-2) | 4 | 6 | 0 | 50.0% |
| dev_colloquial_01 | gw mau tanya, si {name} udah kirim laporan belum?{extra} | after_si | si | 13 | 14 | 9 | 64.3% | 9 / 0 (dari 1 nama-2) | 16 | 6 | 13 | 57.1% |
| dev_colloquial_07 | si {name} lagi cuti, jadi hubungi yang lain aja.{extra} | after_si | si | 13 | 16 | 9 | 56.2% | 8 / 1 (dari 3 nama-2) | 4 | 5 | 0 | 43.8% |
| dev_formal_06 | Mohon verifikasi identitas {title}{name} sebelum proses persetujuan… | after_verb_or_noun | identitas | 13 | 17 | 9 | 52.9% | 9 / 0 (dari 4 nama-2) | 5 | 4 | 0 | 41.2% |
| dev_colloquial_03 | eh, kamu udah kontak {name} belum?{extra} | after_verb_or_noun | kontak | 13 | 17 | 8 | 47.1% | 6 / 2 (dari 4 nama-2) | 4 | 4 | 0 | 47.1% |
| dev_colloquial_04 | aku tadi ketemu {name} di kantin, dia nitip pesan.{extra} | after_verb_or_noun | ketemu | 13 | 17 | 8 | 47.1% | 6 / 2 (dari 4 nama-2) | 0 | 8 | 0 | 47.1% |
| dev_mixed_02 | Can you ask {title}{name} to review the document before tomorrow?{e… | after_verb_or_noun | ask | 13 | 18 | 8 | 44.4% | 6 / 2 (dari 5 nama-2) | 4 | 4 | 0 | 33.3% |
| dev_mixed_05 | Kindly contact {title}{name} for the next onboarding session.{extra} | after_verb_or_noun | contact | 13 | 18 | 8 | 44.4% | 6 / 2 (dari 5 nama-2) | 4 | 4 | 0 | 44.4% |
| dev_formal_01 | Mohon periksa data atas nama {title}{name} dan konfirmasikan hasiln… | after_verb_or_noun | nama | 14 | 18 | 7 | 38.9% | 6 / 1 (dari 4 nama-2) | 5 | 3 | 1 | 33.3% |
| dev_formal_07 | Berkas pendaftaran milik {title}{name} sudah kami terima dengan len… | after_possessive(milik/punya) | milik | 14 | 15 | 7 | 46.7% | 6 / 1 (dari 1 nama-2) | 6 | 1 | 0 | 33.3% |
| dev_mixed_07 | We need approval from {title}{name} before proceeding with the requ… | after_verb_or_noun | from | 13 | 14 | 7 | 50.0% | 6 / 1 (dari 1 nama-2) | 1 | 6 | 0 | 50.0% |
| dev_mixed_10 | Silakan hubungi {title}{name} if you need further assistance.{extra} | after_verb_or_noun | hubungi | 13 | 18 | 7 | 38.9% | 5 / 2 (dari 5 nama-2) | 5 | 2 | 0 | 38.9% |
| dev_colloquial_02 | tolong cek dong, {name} katanya mau ganti jadwal.{extra} | after_comma | dong | 14 | 17 | 6 | 35.3% | 4 / 2 (dari 3 nama-2) | 3 | 3 | 0 | 35.3% |
| dev_colloquial_05 | bisa minta {name} buat balikin file itu?{extra} | after_verb_or_noun | minta | 14 | 17 | 6 | 35.3% | 4 / 2 (dari 3 nama-2) | 3 | 3 | 0 | 35.3% |
| dev_colloquial_06 | nanti sore kita meeting sama {name}, jangan lupa.{extra} | after_preposition | sama | 13 | 15 | 6 | 40.0% | 5 / 1 (dari 2 nama-2) | 2 | 4 | 0 | 40.0% |
| dev_mixed_01 | Please update the record for {title}{name} and send the confirmatio… | after_verb_or_noun | for | 13 | 14 | 6 | 42.9% | 6 / 0 (dari 1 nama-2) | 1 | 6 | 1 | 42.9% |
| dev_colloquial_09 | kayaknya {name} belum baca pesan dari kemarin.{extra} | after_verb_or_noun | kayaknya | 13 | 16 | 4 | 25.0% | 1 / 3 (dari 3 nama-2) | 3 | 1 | 0 | 25.0% |
| dev_formal_04 | Data pegawai bernama {title}{name} telah diperbarui oleh bagian adm… | after_verb_or_noun | bernama | 14 | 19 | 4 | 21.1% | 3 / 1 (dari 5 nama-2) | 3 | 1 | 0 | 10.5% |
| dev_formal_10 | Harap hubungi {title}{name} untuk mendapatkan informasi lebih lanju… | after_verb_or_noun | hubungi | 14 | 20 | 4 | 20.0% | 4 / 0 (dari 6 nama-2) | 4 | 0 | 0 | 0.0% |
| dev_mixed_03 | The request from {title}{name} has been approved by the admin team.… | after_verb_or_noun | from | 14 | 19 | 4 | 21.1% | 3 / 1 (dari 5 nama-2) | 1 | 3 | 0 | 21.1% |
| dev_formal_02 | Kepada Yth. {title}{name}, mohon hadir pada rapat koordinasi besok.… | after_verb_or_noun | yth | 13 | 17 | 3 | 17.6% | 3 / 0 (dari 4 nama-2) | 9 | 0 | 6 | 5.9% |
| dev_formal_03 | Dengan ini kami mengundang {title}{name} untuk menghadiri acara ter… | after_verb_or_noun | mengundang | 13 | 16 | 3 | 18.8% | 3 / 0 (dari 3 nama-2) | 3 | 0 | 0 | 6.2% |
| dev_formal_09 | Pihak yang bertanggung jawab adalah {title}{name} dari divisi opera… | after_verb_or_noun | adalah | 13 | 15 | 3 | 20.0% | 3 / 0 (dari 2 nama-2) | 1 | 2 | 0 | 13.3% |
| dev_mixed_06 | Data milik {title}{name} sudah di-update di sistem, please verify.{… | after_possessive(milik/punya) | milik | 14 | 19 | 3 | 15.8% | 2 / 1 (dari 5 nama-2) | 1 | 2 | 0 | 15.8% |
| dev_mixed_09 | The meeting with {title}{name} is scheduled for next Monday.{extra} | after_verb_or_noun | with | 14 | 18 | 3 | 16.7% | 0 / 3 (dari 4 nama-2) | 2 | 1 | 0 | 16.7% |
| dev_formal_08 | Atas nama {title}{name}, kami mengajukan permohonan perpanjangan ko… | after_verb_or_noun | nama | 13 | 18 | 2 | 11.1% | 1 / 1 (dari 5 nama-2) | 2 | 0 | 0 | 11.1% |
| dev_formal_05 | Surat kuasa ini diberikan kepada {title}{name} untuk mengurus dokum… | after_preposition | kepada | 13 | 15 | 1 | 6.7% | 1 / 0 (dari 2 nama-2) | 1 | 0 | 0 | 6.7% |

| Kalimat tambahan (nama-2) menurut register | Nama-2 | FN strict | FN/gold | di antaranya terlalu panjang |
| --- | --- | --- | --- | --- |
| formal | 36 | 4 | 11.1% | 0 |
| colloquial | 33 | 16 | 48.5% | 0 |
| mixed | 39 | 12 | 30.8% | 0 |

**Agregat fitur linguistik (otomatis dari struktur templat)**

| Fitur | Nilai | Prompt | Gold | FN strict | FN/gold | FN partial | FNp/gold | FP strict | FP partial | Bocor/gold |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| follows | comma | 52 | 67 | 24 | 35.8% | 4 | 6.0% | 31 | 11 | 14.9% |
| follows | continues | 348 | 441 | 168 | 38.1% | 81 | 18.4% | 105 | 18 | 30.8% |
| left_bucket | 1-2 | 147 | 194 | 67 | 34.5% | 27 | 13.9% | 49 | 9 | 27.8% |
| left_bucket | 3-5 | 253 | 314 | 125 | 39.8% | 58 | 18.5% | 87 | 20 | 29.3% |
| position | after_comma | 14 | 17 | 6 | 35.3% | 3 | 17.6% | 3 | 0 | 35.3% |
| position | after_possessive(milik/punya) | 28 | 34 | 10 | 29.4% | 3 | 8.8% | 7 | 0 | 23.5% |
| position | after_preposition | 39 | 49 | 20 | 40.8% | 6 | 12.2% | 14 | 0 | 24.5% |
| position | after_si | 26 | 30 | 18 | 60.0% | 11 | 36.7% | 20 | 13 | 50.0% |
| position | after_verb_or_noun | 293 | 378 | 138 | 36.5% | 62 | 16.4% | 92 | 16 | 27.8% |
| casing | lower | 100 | 126 | 44 | 34.9% | 18 | 14.3% | 34 | 8 | 23.8% |
| casing | normal | 300 | 382 | 148 | 38.7% | 67 | 17.5% | 102 | 21 | 30.4% |
| mention | kedua(extra) | — | 108 | 32 | 29.6% | — | — | — | — | 29.6% |
| mention | pertama | — | 400 | 160 | 40.0% | — | — | — | — | 28.5% |
| register | colloquial | 133 | 166 | 79 | 47.6% | 40 | 24.1% | 57 | 18 | 38.6% |
| register | formal | 134 | 170 | 43 | 25.3% | 11 | 6.5% | 39 | 7 | 15.9% |
| register | mixed | 133 | 172 | 70 | 40.7% | 34 | 19.8% | 40 | 4 | 32.0% |

**Jenis kesalahan**

| Jenis FN strict (non-kontrol) | Jumlah |
| --- | --- |
| tidak_terdeteksi | 85 |
| prediksi_terlalu_pendek | 57 |
| prediksi_terlalu_panjang | 46 |
| bergeser | 4 |

| Jenis FP strict | Jumlah |
| --- | --- |
| terlalu_pendek | 57 |
| terlalu_panjang | 46 |
| spurious_non_kontrol | 29 |
| spurious_kontrol | 8 |
| bergeser | 4 |

**Token yang ikut terprediksi pada kasus ‘terlalu panjang’**

| Token tambahan di KIRI nama (prediksi terlalu panjang) | Jumlah |
| --- | --- |
| h. | 14 |
| chat | 12 |
| gw | 8 |
| udah | 8 |
| cc | 5 |
| si | 3 |
| yth. | 2 |
| ibu | 2 |
| pak | 1 |

| Token tambahan di KANAN nama (prediksi terlalu panjang) | Jumlah |
| --- | --- |
| regarding | 8 |