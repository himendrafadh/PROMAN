| Penyebab K4 | Prompt | Persen dari kontrol |
| --- | --- | --- |
| PERSON saja | 6 | 6.0% |
| **Total** | 6 | 6.0% |

| Subtipe kontrol | Kontrol | Berubah | Rate |
| --- | --- | --- | --- |
| safe_generic | 60 | 0 | 0.0% |
| non_person_entity | 20 | 0 | 0.0% |
| common_word | 20 | 6 | 30.0% |

| Casing | Kontrol | Berubah | Rate |
| --- | --- | --- | --- |
| lower | 50 | 3 | 6.0% |
| normal | 50 | 3 | 6.0% |

| Templat kontrol | Prompt berubah |
| --- | --- |
| dev_control_common_word_04 | 2 |
| dev_control_common_word_05 | 2 |
| dev_control_common_word_10 | 1 |
| dev_control_common_word_02 | 1 |

Kata sebelum pemicu:

| Kata tepat sebelum pemicu | Jumlah |
| --- | --- |
| perbedaan | 2 |
| dan | 2 |
| menemukan | 2 |
| penggunaan | 1 |
| membuat | 1 |

| ID | Subtipe/templat | Casing | Teks | Entitas pemicu: TIPE, nilai, offset, skor; label mentah model |
| --- | --- | --- | --- | --- |
| 443 | common_word_04 | normal | Apa perbedaan fajar dan rizki? | PERSON “fajar” [14,19) skor 0.9849; model: PER=0.98<br>PERSON “rizki” [24,29) skor 0.9764; model: PER=0.98 |
| 444 | common_word_05 | normal | Di mana saya bisa menemukan jaya? | PERSON “jaya” [28,32) skor 0.5590; model: PER=0.56 |
| 449 | common_word_10 | normal | Bagaimana penggunaan wulan yang benar? | PERSON “wulan” [21,26) skor 0.9048; model: PER=0.90 |
| 491 | common_word_02 | lower | bagaimana cara membuat indah? | PERSON “indah” [23,28) skor 0.9061; model: PER=0.91 |
| 493 | common_word_04 | lower | apa perbedaan indah dan eka? | PERSON “indah” [14,19) skor 0.9777; model: PER=0.98<br>PERSON “eka” [24,27) skor 0.9576; model: PER=0.96 |
| 494 | common_word_05 | lower | di mana saya bisa menemukan jaya? | PERSON “jaya” [28,32) skor 0.5590; model: PER=0.56 |