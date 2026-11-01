| Penyebab K4 | Prompt | Persen dari kontrol |
| --- | --- | --- |
| PERSON saja | 14 | 14.0% |
| **Total** | 14 | 14.0% |

| Subtipe kontrol | Kontrol | Berubah | Rate |
| --- | --- | --- | --- |
| safe_generic | 60 | 0 | 0.0% |
| non_person_entity | 20 | 0 | 0.0% |
| common_word | 20 | 14 | 70.0% |

| Casing | Kontrol | Berubah | Rate |
| --- | --- | --- | --- |
| lower | 50 | 8 | 16.0% |
| normal | 50 | 6 | 12.0% |

| Templat kontrol | Prompt berubah |
| --- | --- |
| synth_test_control_common_word_02 | 2 |
| synth_test_control_common_word_03 | 2 |
| synth_test_control_common_word_05 | 2 |
| synth_test_control_common_word_06 | 2 |
| synth_test_control_common_word_07 | 2 |
| synth_test_control_common_word_09 | 1 |
| synth_test_control_common_word_01 | 1 |
| synth_test_control_common_word_04 | 1 |
| synth_test_control_common_word_10 | 1 |

Kata sebelum pemicu:

| Kata tepat sebelum pemicu | Jumlah |
| --- | --- |
| kata | 11 |
| dan | 5 |
| kosakata | 3 |

| ID | Subtipe/templat | Casing | Teks | Entitas pemicu: TIPE, nilai, offset, skor; label mentah model |
| --- | --- | --- | --- | --- |
| synth_test_0441 | common_word_02 | normal | Tuliskan kata fajar dengan pemisahan huruf memakai tanda hubung. | PERSON “fajar” [14,19) skor 0.8191; model: PER=0.82 |
| synth_test_0442 | common_word_03 | normal | Bandingkan jumlah huruf pada kata jaya dan sari. | PERSON “jaya” [34,38) skor 0.9105; model: PER=0.91<br>PERSON “sari” [43,47) skor 0.8605; model: PER=0.86 |
| synth_test_0444 | common_word_05 | normal | Susun latihan ejaan yang memakai kosakata ayu. | PERSON “ayu” [42,45) skor 0.9498; model: PER=0.95 |
| synth_test_0445 | common_word_06 | normal | Cari rima untuk kata budi dalam latihan puisi. | PERSON “budi” [21,25) skor 0.9858; model: PER=0.99 |
| synth_test_0446 | common_word_07 | normal | Urutkan kata putri dan wulan menurut abjad. | PERSON “putri” [13,18) skor 0.9581; model: PER=0.96<br>PERSON “wulan” [23,28) skor 0.9001; model: PER=0.90 |
| synth_test_0448 | common_word_09 | normal | Beri penjelasan tentang kelas kata untuk kosakata dian. | PERSON “dian” [50,54) skor 0.7386; model: PER=0.74 |
| synth_test_0490 | common_word_01 | lower | kelompokkan kata dewi berdasarkan jumlah suku katanya. | PERSON “dewi” [17,21) skor 0.9615; model: PER=0.96 |
| synth_test_0491 | common_word_02 | lower | tuliskan kata galih dengan pemisahan huruf memakai tanda hubung. | PERSON “galih” [14,19) skor 0.6977; model: PER=0.70 |
| synth_test_0492 | common_word_03 | lower | bandingkan jumlah huruf pada kata jaya dan rizki. | PERSON “jaya” [34,38) skor 0.9675; model: PER=0.97<br>PERSON “rizki” [43,48) skor 0.9853; model: PER=0.99 |
| synth_test_0493 | common_word_04 | lower | tentukan vokal yang muncul dalam kata dian. | PERSON “dian” [38,42) skor 0.9938; model: PER=0.99 |
| synth_test_0494 | common_word_05 | lower | susun latihan ejaan yang memakai kosakata eka. | PERSON “eka” [42,45) skor 0.9832; model: PER=0.98 |
| synth_test_0495 | common_word_06 | lower | cari rima untuk kata dian dalam latihan puisi. | PERSON “dian” [21,25) skor 0.9891; model: PER=0.99 |
| synth_test_0496 | common_word_07 | lower | urutkan kata ratna dan ayu menurut abjad. | PERSON “ratna” [13,18) skor 0.9838; model: PER=0.98<br>PERSON “ayu” [23,26) skor 0.8189; model: PER=0.82 |
| synth_test_0499 | common_word_10 | lower | hitung kemunculan konsonan pada kata sari dan maya. | PERSON “sari” [37,41) skor 0.7490; model: PER=0.75<br>PERSON “maya” [46,50) skor 0.7756; model: PER=0.78 |