# Laporan revisi deteksi PERSON sintetis


## Ringkasan dan batas eksperimen


Laporan ini dirender dari metrik/prediksi tersimpan, tanpa inference, tuning, perubahan backend, atau pemanggilan ulang evaluator final. Pemilihan konfigurasi hanya memakai DEV. SYNTH-TEST adalah held-out sintetis; **bukan IndoNLU TEST**. Kategori kesalahan dan nama di tabel hanya digunakan untuk diagnosis retrospektif, bukan sebagai input aturan.


Konfigurasi final: `{"aggregation_strategy": "max", "filter_lexical_mentions": true, "legacy": false, "merge_adjacent": true, "threshold": 0.5}`. Kriteria pemilihan tersimpan: DEV only: guard cumulative+incremental; prefer partial R>=.85 and K4 total<=.05; maximize partial F1, strict F1.


| Set final live | Strict F1 | Partial recall | Partial F1 | K4 total | Target |
| --- | --- | --- | --- | --- | --- |
| SYNTH-DEV | 65.29% | 83.27% | 87.40% | 6.00% | R≥85: TIDAK; K4≤5: TIDAK |
| SYNTH-TEST | 66.60% | 81.95% | 86.42% | 14.00% | R≥85: TIDAK; K4≤5: TIDAK |

Target proyek adalah partial recall ≥85% **dan** K4 total ≤5%. Status di atas dilaporkan apa adanya: perbaikan F1 tidak boleh dianggap mencapai target yang masih gagal.


## Definisi metrik dan ketidakpastian


- Offset adalah indeks karakter Unicode Python `[start,end)`, bukan byte/subword. Detection metrics hanya untuk PERSON. P=TP/(TP+FP), R=TP/(TP+FN), F1=2TP/(2TP+FP+FN); penyebut nol menghasilkan nol.
- **Strict**: one-to-one exact character offsets, maximum cardinality; duplikat tetap entitas terpisah.
- **Partial**: maximum-cardinality bipartite matching one-to-one dengan overlap offset positif. Bukan greedy matching, bukan kecocokan string di lokasi lain, dan **bukan fallback substring `common.py` lama**. Skor lama yang dihitung dengan definisi berbeda tidak dipertukarkan.
- **token_entity**: pencocokan entitas one-to-one jika himpunan indeks token yang diiris masing-masing span sama persis dan tidak kosong. Ini bukan sekadar berbagi satu token.
- **token**: micro token membership, union indeks token PERSON gold vs prediksi; irisan=TP, pred−gold=FP, gold−pred=FN. Bukan metrik entitas. Offset token tersimpan dipakai bila tersedia; jika tidak, tokenisasi regex Unicode `\w+|[^\w\s]`, tanpa token whitespace.
- **Bootstrap CI95**: 1000 resampling prompt utuh dengan replacement, seed 42, percentile 2.5/97.5 (interpolasi linear). TP/FP/FN micro dihitung ulang per replika, bukan sampling entitas/token. Semua P/R/F1 strict, partial, token_entity, token serta leakage memakai CI tersimpan dari `person_metrics.evaluate`; writer tidak menghitung ulang evaluator. CI marginal bukan uji signifikansi berpasangan atas selisih konfigurasi.
- **Fragment leakage**: suatu gold bocor bila setidaknya satu token leksikal gold berisi ≥3 huruf Unicode dan ada karakter token itu tidak tertutup **union pred_all**. Token tertutup sebagian tetap bocor. Penyebut **seluruh gold PERSON**, termasuk gold tanpa token eligible (yang tidak bisa bocor). `person_only` memakai union PERSON saja dan dilaporkan terpisah.
- **K4** per prompt kontrol: person mencakup PERSON-only dan both; total mencakup semua pred_all; other_only tanpa PERSON; both memuat PERSON dan tipe lain. `person − both + other_only + both = total`; bukan jumlah span atau tebakan dari masked_text.


## DEV: ablation incremental dan cumulative


Semua Δ dalam percentage points (pp). Δ incremental dibanding konfigurasi **terakhir diterima**, Δ cumulative terhadap baseline replay pada tabel, bukan baseline API historis yang membulatkan skor. Guard berlaku pada IndoNLU DEV: penurunan strict F1 ≤1 pp dan partial F1 ≤0.5 pp, baik terhadap baseline **maupun** langkah terakhir diterima. Tidak ada batas guard Indo yang diam-diam diterapkan sebagai jaminan pada SYNTH.


| Langkah | Set | Strict F1 | Δ ink. pp | Δ kum. pp | Partial F1 | Δ ink. pp | Δ kum. pp | Lolos guard Indo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| baseline | SYNTH-DEV | 52.07% | +0.00 | +0.00 | 80.91% | +0.00 | +0.00 | YA |
| baseline | IndoNLU DEV | 89.97% | +0.00 | +0.00 | 91.22% | +0.00 | +0.00 | YA |
| a_remove_trailing_common_limit_org | SYNTH-DEV | 59.13% | +7.05 | +7.05 | 80.91% | +0.00 | +0.00 | YA |
| a_remove_trailing_common_limit_org | IndoNLU DEV | 89.34% | -0.63 | -0.63 | 91.22% | +0.00 | +0.00 | YA |
| b_merge_single_space | SYNTH-DEV | 60.53% | +1.40 | +8.45 | 82.54% | +1.63 | +1.63 | YA |
| b_merge_single_space | IndoNLU DEV | 89.34% | +0.00 | -0.63 | 91.22% | +0.00 | +0.00 | YA |
| c_aggregation_max | SYNTH-DEV | 63.56% | +3.03 | +11.48 | 83.26% | +0.72 | +2.35 | YA |
| c_aggregation_max | IndoNLU DEV | 89.27% | -0.07 | -0.70 | 91.45% | +0.22 | +0.22 | YA |
| e_lexical_context | SYNTH-DEV | 64.10% | +0.54 | +12.03 | 83.97% | +0.71 | +3.06 | YA |
| e_lexical_context | IndoNLU DEV | 89.27% | +0.00 | -0.70 | 91.45% | +0.00 | +0.22 | YA |
| f_threshold_sweep | SYNTH-DEV | 65.29% | +1.19 | +13.21 | 87.40% | +3.42 | +6.48 | YA |
| f_threshold_sweep | IndoNLU DEV | 88.99% | -0.28 | -0.98 | 91.44% | -0.01 | +0.21 | YA |

### Baseline historis vs baseline replay


| Set | Metrik | TP | FP | FN | P [CI95] | R [CI95] | F1 [CI95] |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SYNTH historis (skor tersimpan) | strict | 251 | 205 | 257 | 55.04% [50.53%, 59.39%] | 49.41% [45.16%, 53.57%] | 52.07% [47.85%, 56.07%] |
| SYNTH historis (skor tersimpan) | partial | 390 | 66 | 118 | 85.53% [82.40%, 88.50%] | 76.77% [73.06%, 80.40%] | 80.91% [78.07%, 83.39%] |
| SYNTH historis (skor tersimpan) | token_entity | 251 | 205 | 257 | 55.04% [50.53%, 59.39%] | 49.41% [45.16%, 53.57%] | 52.07% [47.85%, 56.07%] |
| SYNTH historis (skor tersimpan) | token | 685 | 126 | 331 | 84.46% [81.79%, 87.21%] | 67.42% [63.75%, 71.07%] | 74.99% [72.33%, 77.52%] |
| SYNTH replay baseline | strict | 251 | 205 | 257 | 55.04% [50.53%, 59.39%] | 49.41% [45.16%, 53.57%] | 52.07% [47.85%, 56.07%] |
| SYNTH replay baseline | partial | 390 | 66 | 118 | 85.53% [82.40%, 88.50%] | 76.77% [73.06%, 80.40%] | 80.91% [78.07%, 83.39%] |
| SYNTH replay baseline | token_entity | 251 | 205 | 257 | 55.04% [50.53%, 59.39%] | 49.41% [45.16%, 53.57%] | 52.07% [47.85%, 56.07%] |
| SYNTH replay baseline | token | 685 | 126 | 331 | 84.46% [81.79%, 87.21%] | 67.42% [63.75%, 71.07%] | 74.99% [72.33%, 77.52%] |
| IndoNLU DEV baseline | strict | 287 | 27 | 37 | 91.40% [87.91%, 94.72%] | 88.58% [84.76%, 91.79%] | 89.97% [86.87%, 92.55%] |
| IndoNLU DEV baseline | partial | 291 | 23 | 33 | 92.68% [89.53%, 95.72%] | 89.81% [86.32%, 92.77%] | 91.22% [88.58%, 93.52%] |
| IndoNLU DEV baseline | token_entity | 289 | 25 | 35 | 92.04% [88.50%, 95.25%] | 89.20% [85.36%, 92.31%] | 90.60% [87.52%, 93.16%] |
| IndoNLU DEV baseline | token | 466 | 30 | 41 | 93.95% [90.87%, 96.65%] | 91.91% [88.86%, 94.47%] | 92.92% [90.56%, 94.91%] |

Replay memakai raw tanpa pembulatan sedangkan prediksi historis menyimpan skor post yang dibulatkan. Jangan menyebut kedua baseline identik tanpa memeriksa angkanya.


### Eksperimen broad lexical yang ditolak


Aturan broad yang mengenali `kata NAME` tanpa governing metalinguistic context ditolak: frasa jurnalistik seperti **`kata NAME`** berarti atribusi ujaran orang, bukan pembahasan kata. Menyaringnya menghilangkan PERSON sah dan melanggar guard IndoNLU DEV. Eksperimen tersimpan di [rejected_broad_lexical_experiment.json](../eval/ner_diagnosis/artifacts/person_revision/rejected_broad_lexical_experiment.json).


| Langkah | Set | Strict F1 | Δ ink. pp | Δ kum. pp | Partial F1 | Δ ink. pp | Δ kum. pp | Lolos guard Indo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| baseline | SYNTH-DEV | 52.07% | +0.00 | +0.00 | 80.91% | +0.00 | +0.00 | YA |
| baseline | IndoNLU DEV | 89.97% | +0.00 | +0.00 | 91.22% | +0.00 | +0.00 | YA |
| a_remove_trailing_common_limit_org | SYNTH-DEV | 59.13% | +7.05 | +7.05 | 80.91% | +0.00 | +0.00 | YA |
| a_remove_trailing_common_limit_org | IndoNLU DEV | 89.34% | -0.63 | -0.63 | 91.22% | +0.00 | +0.00 | YA |
| b_merge_single_space | SYNTH-DEV | 60.53% | +1.40 | +8.45 | 82.54% | +1.63 | +1.63 | YA |
| b_merge_single_space | IndoNLU DEV | 89.34% | +0.00 | -0.63 | 91.22% | +0.00 | +0.00 | YA |
| e_lexical_context | SYNTH-DEV | 61.05% | +0.52 | +8.97 | 83.24% | +0.70 | +2.33 | TIDAK |
| e_lexical_context | IndoNLU DEV | 87.54% | -1.80 | -2.43 | 89.14% | -2.09 | -2.09 | TIDAK |
| f_threshold_sweep | SYNTH-DEV | 61.85% | +1.32 | +9.78 | 86.67% | +4.13 | +5.76 | YA |
| f_threshold_sweep | IndoNLU DEV | 89.13% | -0.21 | -0.84 | 91.58% | +0.35 | +0.35 | YA |

Aturan lexical final hanya mengecualikan span term yang **secara gramatikal governed**: `arti/makna/sinonim/antonim/definisi/ejaan [dari] [kata] TERM`, `dengan kata TERM`, `termasuk kata baku`, `TERM termasuk kata baku`, atau `TERM penting/digunakan dalam bahasa`. Pengecualian hanya di dalam captured term, bukan seluruh kalimat. Tidak ada daftar nama kontrol atau whitelist nama orang/perusahaan. Nama lain di kalimat tetap dilindungi. Revisi lain menghapus trimming trailing COMMON_WORDS, membatasi marker organisasi ke `pt/cv/tbk/inc`, dan menggabungkan PERSON yang dipisahkan tepat satu spasi dengan batas tanda baca/konjungsi; kedua span harus lolos threshold sendiri-sendiri.


## Aggregation dan alignment


| Strategi | Set | Strict P/R/F1 | Partial P/R/F1 | raw_split | post_split | Eligible Indo |
| --- | --- | --- | --- | --- | --- | --- |
| simple | SYNTH-DEV | 65.45% / 56.30% / 60.53% | 89.24% / 76.77% / 82.54% | 30 | 0 | YA |
| simple | IndoNLU DEV | 90.76% / 87.96% / 89.34% | 92.68% / 89.81% / 91.22% | — | — | YA |
| first | SYNTH-DEV | 67.91% / 57.48% / 62.26% | 90.00% / 76.18% / 82.52% | 13 | 0 | YA |
| first | IndoNLU DEV | 90.22% / 88.27% / 89.24% | 92.43% / 90.43% / 91.42% | — | — | YA |
| average | SYNTH-DEV | 73.66% / 53.94% / 62.27% | 90.05% / 65.94% / 76.14% | 4 | 0 | TIDAK |
| average | IndoNLU DEV | 91.13% / 69.75% / 79.02% | 93.15% / 71.30% / 80.77% | — | — | TIDAK |
| max | SYNTH-DEV | 68.81% / 59.06% / 63.56% | 90.14% / 77.36% / 83.26% | 4 | 0 | YA |
| max | IndoNLU DEV | 89.97% / 88.58% / 89.27% | 92.16% / 90.74% / 91.45% | — | — | YA |

`raw_split`/`post_split` menghitung gold yang diiris ≥2 span PERSON terpisah tanpa span yang meliputi gold penuh; bukan jumlah semua subword tokenizer. Pada artefak DEV, **max: 4 vs simple: 30 raw split**: konsisten dengan lebih sedikit fragmentasi akibat agregasi subword, bukan bukti bahwa seluruh error batas selesai. Split post bisa nol karena merge sementara nama masih terlewat atau batasnya salah. Warning strict alignment dari pipeline perlu dibaca sebagai peringatan pemetaan token/karakter: skor strict sensitif terhadap offset gelar, tanda baca, dan BIO. Writer tidak menjalankan pipeline dan tidak menghitung/mengarang jumlah warning. Partial dan token metrics tidak menggantikan kebutuhan strict alignment yang benar.


## Kurva threshold DEV (0.40–0.85, langkah 0.05)


| Threshold | SYNTH strict P/R/F1 | SYNTH partial P/R/F1 | K4 person | K4 total | Indo strict P/R/F1 | Indo partial P/R/F1 | Eligible Indo | Target SYNTH |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.40 | 68.30% / 63.19% / 65.64% | 91.49% / 84.65% / 87.93% | 6/100 | 6.00% | 87.16% / 90.12% / 88.62% | 89.55% / 92.59% / 91.05% | TIDAK | R≥85: TIDAK; K4≤5: TIDAK |
| 0.45 | 68.67% / 62.99% / 65.71% | 91.63% / 84.06% / 87.68% | 6/100 | 6.00% | 87.43% / 90.12% / 88.75% | 89.82% / 92.59% / 91.19% | TIDAK | R≥85: TIDAK; K4≤5: TIDAK |
| 0.50 | 68.70% / 62.20% / 65.29% | 91.96% / 83.27% / 87.40% | 6/100 | 6.00% | 88.18% / 89.81% / 88.99% | 90.61% / 92.28% / 91.44% | YA | R≥85: TIDAK; K4≤5: TIDAK |
| 0.55 | 69.38% / 62.01% / 65.49% | 91.85% / 82.09% / 86.69% | 6/100 | 6.00% | 88.96% / 89.51% / 89.23% | 91.41% / 91.98% / 91.69% | YA | R≥85: TIDAK; K4≤5: TIDAK |
| 0.60 | 69.55% / 60.24% / 64.56% | 91.82% / 79.53% / 85.23% | 4/100 | 4.00% | 90.03% / 89.20% / 89.61% | 92.21% / 91.36% / 91.78% | YA | R≥85: TIDAK; K4≤5: YA |
| 0.65 | 70.35% / 58.86% / 64.09% | 92.00% / 76.97% / 83.82% | 4/100 | 4.00% | 89.97% / 88.58% / 89.27% | 92.16% / 90.74% / 91.45% | YA | R≥85: TIDAK; K4≤5: YA |
| 0.70 | 71.32% / 57.28% / 63.54% | 91.91% / 73.82% / 81.88% | 4/100 | 4.00% | 90.48% / 87.96% / 89.20% | 92.70% / 90.12% / 91.39% | YA | R≥85: TIDAK; K4≤5: YA |
| 0.75 | 71.50% / 55.31% / 62.38% | 91.60% / 70.87% / 79.91% | 4/100 | 4.00% | 91.23% / 86.73% / 88.92% | 93.18% / 88.58% / 90.82% | TIDAK | R≥85: TIDAK; K4≤5: YA |
| 0.80 | 71.05% / 52.17% / 60.16% | 91.15% / 66.93% / 77.19% | 4/100 | 4.00% | 92.18% / 83.64% / 87.70% | 94.22% / 85.49% / 89.64% | TIDAK | R≥85: TIDAK; K4≤5: YA |
| 0.85 | 73.96% / 49.21% / 59.10% | 91.42% / 60.83% / 73.05% | 4/100 | 4.00% | 92.20% / 80.25% / 85.81% | 94.33% / 82.10% / 87.79% | TIDAK | R≥85: TIDAK; K4≤5: YA |

Kurva ini hanya DEV, bukan TEST. Eligibility bukan berarti memenuhi kedua target. Seleksi mendahulukan kandidat eligible yang mencapai kedua target; bila tidak ada, maksimalkan partial F1 lalu strict F1 sesuai kriteria tersimpan, tanpa memoles kegagalan.


## Casing: perbandingan paired dan observasional


Konfigurasi tokenizer cache diperiksa tanpa memuat model:
| Konfigurasi | do_lower_case | SHA-256 |
| --- | --- | --- |
| C:/Users/ThinkPad/.cache/huggingface/hub/models--cahya--bert-base-indonesian-NER/snapshots/a3a3fa494cf7555ef87f446af5e826de3ed181c0/tokenizer_config.json | true | 1fa41aa86183c3b5f1a1aff11269a7edcb4a2722d754df7ffee8546cd371731f |
`do_lower_case=true`: tokenizer BERT menormalisasi huruf menjadi lowercase. Ini memverifikasi perilaku tokenizer, bukan sekadar menyimpulkan dari nama model.
Snapshot cache belum tentu snapshot run apabila revisi model tidak dicatat dalam audit; hasil identik tetap merupakan observasi berpasangan, bukan bukti kausal independen.

| Set | Metrik | TP | FP | FN | P [CI95] | R [CI95] | F1 [CI95] |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Paired DEV normal | strict | 234 | 102 | 148 | 69.64% [64.05%, 75.08%] | 61.26% [56.23%, 66.34%] | 65.18% [60.23%, 70.15%] |
| Paired DEV normal | partial | 315 | 21 | 67 | 93.75% [91.23%, 96.12%] | 82.46% [78.65%, 86.14%] | 87.74% [85.25%, 90.18%] |
| Paired DEV normal | token_entity | 234 | 102 | 148 | 69.64% [64.05%, 75.08%] | 61.26% [56.23%, 66.34%] | 65.18% [60.23%, 70.15%] |
| Paired DEV normal | token | 581 | 80 | 183 | 87.90% [84.77%, 90.81%] | 76.05% [72.01%, 80.13%] | 81.54% [78.95%, 84.05%] |
| Paired DEV lowercase | strict | 234 | 102 | 148 | 69.64% [64.05%, 75.08%] | 61.26% [56.23%, 66.34%] | 65.18% [60.23%, 70.15%] |
| Paired DEV lowercase | partial | 315 | 21 | 67 | 93.75% [91.23%, 96.12%] | 82.46% [78.65%, 86.14%] | 87.74% [85.25%, 90.18%] |
| Paired DEV lowercase | token_entity | 234 | 102 | 148 | 69.64% [64.05%, 75.08%] | 61.26% [56.23%, 66.34%] | 65.18% [60.23%, 70.15%] |
| Paired DEV lowercase | token | 581 | 80 | 183 | 87.90% [84.77%, 90.81%] | 76.05% [72.01%, 80.13%] | 81.54% [78.95%, 84.05%] |

Skor/count keempat metrik paired identik: **YA**. Paired mengubah casing saja pada prompt normal nonkontrol yang sama; offset tetap karena panjang teks dipastikan sama. Identik pada metrik agregat tidak otomatis membuktikan setiap prediksi individual identik.


| Casing DEV asli (bukan paired) | Strict P/R/F1 | Partial P/R/F1 |
| --- | --- | --- |
| normal | 69.64% / 61.26% / 65.18% | 93.75% / 82.46% / 87.74% |
| lower | 70.69% / 65.08% / 67.77% | 93.10% / 85.71% / 89.26% |

Kelompok casing asli berisi prompt/nama berbeda, sehingga selisih antarkelompok tidak boleh diatribusikan hanya ke kapitalisasi.


## Metrik final dan CI95


| Set | Metrik | TP | FP | FN | P [CI95] | R [CI95] | F1 [CI95] |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SYNTH-DEV live API | strict | 316 | 144 | 192 | 68.70% [64.45%, 72.55%] | 62.20% [57.96%, 66.60%] | 65.29% [61.39%, 69.20%] |
| SYNTH-DEV live API | partial | 423 | 37 | 85 | 91.96% [89.26%, 94.21%] | 83.27% [79.92%, 86.60%] | 87.40% [85.06%, 89.44%] |
| SYNTH-DEV live API | token_entity | 316 | 144 | 192 | 68.70% [64.45%, 72.55%] | 62.20% [57.96%, 66.60%] | 65.29% [61.39%, 69.20%] |
| SYNTH-DEV live API | token | 785 | 122 | 231 | 86.55% [83.97%, 89.06%] | 77.26% [73.90%, 80.76%] | 81.64% [79.39%, 83.92%] |
| SYNTH-TEST live API | strict | 336 | 141 | 196 | 70.44% [66.59%, 74.37%] | 63.16% [59.20%, 66.93%] | 66.60% [62.83%, 70.18%] |
| SYNTH-TEST live API | partial | 436 | 41 | 96 | 91.40% [88.79%, 94.09%] | 81.95% [78.69%, 85.07%] | 86.42% [84.09%, 88.55%] |
| SYNTH-TEST live API | token_entity | 336 | 141 | 196 | 70.44% [66.59%, 74.37%] | 63.16% [59.20%, 66.93%] | 66.60% [62.83%, 70.18%] |
| SYNTH-TEST live API | token | 839 | 120 | 225 | 87.49% [85.61%, 89.49%] | 78.85% [75.64%, 81.82%] | 82.95% [80.88%, 84.83%] |
| SYNTH-DEV final replay (bukan live timing) | strict | 316 | 144 | 192 | 68.70% [64.45%, 72.55%] | 62.20% [57.96%, 66.60%] | 65.29% [61.39%, 69.20%] |
| SYNTH-DEV final replay (bukan live timing) | partial | 423 | 37 | 85 | 91.96% [89.26%, 94.21%] | 83.27% [79.92%, 86.60%] | 87.40% [85.06%, 89.44%] |
| SYNTH-DEV final replay (bukan live timing) | token_entity | 316 | 144 | 192 | 68.70% [64.45%, 72.55%] | 62.20% [57.96%, 66.60%] | 65.29% [61.39%, 69.20%] |
| SYNTH-DEV final replay (bukan live timing) | token | 785 | 122 | 231 | 86.55% [83.97%, 89.06%] | 77.26% [73.90%, 80.76%] | 81.64% [79.39%, 83.92%] |
| IndoNLU DEV final replay | strict | 291 | 39 | 33 | 88.18% [84.45%, 91.85%] | 89.81% [86.09%, 92.91%] | 88.99% [85.88%, 91.74%] |
| IndoNLU DEV final replay | partial | 299 | 31 | 25 | 90.61% [87.18%, 93.81%] | 92.28% [89.13%, 94.87%] | 91.44% [88.89%, 93.60%] |
| IndoNLU DEV final replay | token_entity | 293 | 37 | 31 | 88.79% [85.03%, 92.40%] | 90.43% [86.86%, 93.51%] | 89.60% [86.47%, 92.31%] |
| IndoNLU DEV final replay | token | 477 | 41 | 30 | 92.08% [88.93%, 95.05%] | 94.08% [91.59%, 96.19%] | 93.07% [90.85%, 94.96%] |

### TEST per kategori — agregasi posthoc prediksi final


Tabel ini hanya mengelompokkan output final yang sudah dibekukan; tidak ada inference, pemanggilan ulang evaluator final, bootstrap baru, pemilihan konfigurasi, atau tuning TEST. Strict memakai exact offsets; partial memakai augmenting paths untuk maximum-cardinality overlap satu-ke-satu. Jumlah TP/FP/FN antar kategori diverifikasi sama dengan metrik agregat tersimpan. CI95 hanya tersedia pada tabel agregat di atas, bukan diestimasi ulang untuk subkelompok ini. `control` tidak memiliki gold; R/F1 nol mengikuti konvensi penyebut nol, bukan bukti recall pada tugas PERSON.


| Kategori TEST | Prompt | Gold | Pred PERSON | Strict TP/FP/FN | Strict P/R/F1 | Partial TP/FP/FN | Partial P/R/F1 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| formal | 100 | 129 | 112 | 96/16/33 | 85.71% / 74.42% / 79.67% | 110/2/19 | 98.21% / 85.27% / 91.29% |
| colloquial | 100 | 129 | 101 | 78/23/51 | 77.23% / 60.47% / 67.83% | 90/11/39 | 89.11% / 69.77% / 78.26% |
| mixed | 100 | 138 | 130 | 80/50/58 | 61.54% / 57.97% / 59.70% | 127/3/11 | 97.69% / 92.03% / 94.78% |
| lowercase | 100 | 136 | 115 | 82/33/54 | 71.30% / 60.29% / 65.34% | 109/6/27 | 94.78% / 80.15% / 86.85% |
| control | 100 | 0 | 19 | 0/19/0 | 0.00% / 0.00% / 0.00% | 0/19/0 | 0.00% / 0.00% / 0.00% |

### K4 TEST: kategori penyebab teramati (posthoc, bukan aturan)


Penyebab di sini adalah **asosiasi deskriptif** subtipe/template dan tipe span yang tersimpan, bukan pembuktian kausal dengan ablation baru. False positive pada konteks metalinguistik menunjukkan penggunaan kata umum yang dilabeli PERSON; konteks tersebut tidak otomatis tercakup oleh pola governed lexical final yang sempit. Tidak memakai nama kontrol sebagai blacklist dan **tidak memperluas aturan setelah melihat TEST**.


| Subtipe | Kategori deskriptif | Kontrol | PERSON | Total | Other-only | Both | Span PERSON | Total rate dalam subtipe |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| safe_generic | Kontrol generik aman | 60 | 0 | 0 | 0 | 0 | 0 | 0.00% |
| non_person_entity | Kontrol entitas non-PERSON | 20 | 0 | 0 | 0 | 0 | 0 | 0.00% |
| common_word | Kata umum dalam konteks metalinguistik dilabeli PERSON | 20 | 14 | 14 | 0 | 0 | 19 | 70.00% |

| Casing kontrol TEST | Kontrol | Terkena K4 | Rate |
| --- | --- | --- | --- |
| lower | 50 | 8 | 16.00% |
| normal | 50 | 6 | 12.00% |

K4 total: **14/100 prompt**, dengan **19 span PERSON**. Satu prompt dengan dua span tetap satu kasus K4. Perbedaan casing di sini bukan intervensi paired: isi/nama sampel berbeda. Seluruh kasus K4 final berikut ditampilkan agar penyebab deskriptif dapat diaudit tanpa merancang aturan baru.


| ID | Subtipe | Template | Teks | Prediksi final |
| --- | --- | --- | --- | --- |
| synth_test_0441 | common_word | synth_test_control_common_word_02 | Tuliskan kata fajar dengan pemisahan huruf memakai tanda hubung. | [{"entity_type": "PERSON", "start": 14, "end": 19, "score": 0.8191, "value": "fajar"}] |
| synth_test_0442 | common_word | synth_test_control_common_word_03 | Bandingkan jumlah huruf pada kata jaya dan sari. | [{"entity_type": "PERSON", "start": 34, "end": 38, "score": 0.9105, "value": "jaya"}, {"entity_type": "PERSON", "start": 43, "end": 47, "score": 0.8605, "value": "sari"}] |
| synth_test_0444 | common_word | synth_test_control_common_word_05 | Susun latihan ejaan yang memakai kosakata ayu. | [{"entity_type": "PERSON", "start": 42, "end": 45, "score": 0.9498, "value": "ayu"}] |
| synth_test_0445 | common_word | synth_test_control_common_word_06 | Cari rima untuk kata budi dalam latihan puisi. | [{"entity_type": "PERSON", "start": 21, "end": 25, "score": 0.9858, "value": "budi"}] |
| synth_test_0446 | common_word | synth_test_control_common_word_07 | Urutkan kata putri dan wulan menurut abjad. | [{"entity_type": "PERSON", "start": 13, "end": 18, "score": 0.9581, "value": "putri"}, {"entity_type": "PERSON", "start": 23, "end": 28, "score": 0.9001, "value": "wulan"}] |
| synth_test_0448 | common_word | synth_test_control_common_word_09 | Beri penjelasan tentang kelas kata untuk kosakata dian. | [{"entity_type": "PERSON", "start": 50, "end": 54, "score": 0.7386, "value": "dian"}] |
| synth_test_0490 | common_word | synth_test_control_common_word_01 | kelompokkan kata dewi berdasarkan jumlah suku katanya. | [{"entity_type": "PERSON", "start": 17, "end": 21, "score": 0.9615, "value": "dewi"}] |
| synth_test_0491 | common_word | synth_test_control_common_word_02 | tuliskan kata galih dengan pemisahan huruf memakai tanda hubung. | [{"entity_type": "PERSON", "start": 14, "end": 19, "score": 0.6977, "value": "galih"}] |
| synth_test_0492 | common_word | synth_test_control_common_word_03 | bandingkan jumlah huruf pada kata jaya dan rizki. | [{"entity_type": "PERSON", "start": 34, "end": 38, "score": 0.9675, "value": "jaya"}, {"entity_type": "PERSON", "start": 43, "end": 48, "score": 0.9853, "value": "rizki"}] |
| synth_test_0493 | common_word | synth_test_control_common_word_04 | tentukan vokal yang muncul dalam kata dian. | [{"entity_type": "PERSON", "start": 38, "end": 42, "score": 0.9938, "value": "dian"}] |
| synth_test_0494 | common_word | synth_test_control_common_word_05 | susun latihan ejaan yang memakai kosakata eka. | [{"entity_type": "PERSON", "start": 42, "end": 45, "score": 0.9832, "value": "eka"}] |
| synth_test_0495 | common_word | synth_test_control_common_word_06 | cari rima untuk kata dian dalam latihan puisi. | [{"entity_type": "PERSON", "start": 21, "end": 25, "score": 0.9891, "value": "dian"}] |
| synth_test_0496 | common_word | synth_test_control_common_word_07 | urutkan kata ratna dan ayu menurut abjad. | [{"entity_type": "PERSON", "start": 13, "end": 18, "score": 0.9838, "value": "ratna"}, {"entity_type": "PERSON", "start": 23, "end": 26, "score": 0.8189, "value": "ayu"}] |
| synth_test_0499 | common_word | synth_test_control_common_word_10 | hitung kemunculan konsonan pada kata sari dan maya. | [{"entity_type": "PERSON", "start": 37, "end": 41, "score": 0.749, "value": "sari"}, {"entity_type": "PERSON", "start": 46, "end": 50, "score": 0.7756, "value": "maya"}] |

### Leakage dan K4 final


| Set | Coverage | Bocor/semua gold | Rate | CI95 |
| --- | --- | --- | --- | --- |
| SYNTH-DEV | fragment_leakage | 146/508 | 28.74% | [24.66%, 32.62%] |
| SYNTH-DEV | fragment_leakage_person_only | 146/508 | 28.74% | [24.66%, 32.62%] |
| SYNTH-TEST | fragment_leakage | 129/532 | 24.25% | [20.90%, 27.82%] |
| SYNTH-TEST | fragment_leakage_person_only | 129/532 | 24.25% | [20.90%, 27.82%] |
| IndoNLU DEV | fragment_leakage | 24/324 | 7.41% | [4.83%, 10.36%] |
| IndoNLU DEV | fragment_leakage_person_only | 24/324 | 7.41% | [4.83%, 10.36%] |

| Set | Kontrol | PERSON (incl both) | Total | Other-only | Both | PERSON rate | Total rate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DEV | 100 | 6 | 6 | 0 | 0 | 6.00% | 6.00% |
| TEST | 100 | 14 | 14 | 0 | 0 | 14.00% | 14.00% |

### Latensi API live, warmup dikecualikan


| Sumber | Median ms | p95 ms | Environment/audit |
| --- | --- | --- | --- |
| DEV live | 92.180 | 115.098 | {"environment": {"device": "cpu", "threads": 2, "torch_version": "2.15.0+cpu"}, "final_config_sha256": "0b613224d8120a7cc82b2d6103965d8872c15b25ed37bebdce5e57e557885036", "inference_passes": 1, "input_sha256": "b066b403b4479c1a915222ff4a445f28a66870180398e7f1a7c69544d33e3526", "prediction_sha256": "db366e09bbdeb4bac690acac215ca88ea867bbdd15ffdebcf856970eb175885b", "timing_scope": "sanitize_prompt: model + all recognizers + postprocess + anonymizer + response", "warmup_included": false} |
| TEST live | 128.691 | 167.604 | {"environment": {"device": "cpu", "threads": 2, "torch_version": "2.15.0+cpu"}, "final_config_sha256": "0b613224d8120a7cc82b2d6103965d8872c15b25ed37bebdce5e57e557885036", "inference_passes": 1, "input_sha256": "eb8e937955ffd6b3cca9a8cd826eb26c675aa17af79dabeb056f76b3dec039bb", "prediction_sha256": "f31c847695a49fd187a5e63da1ac5cd0232a8d712427c14454e840af3d7f1093", "timing_scope": "sanitize_prompt: model + all recognizers + postprocess + anonymizer + response", "warmup_included": false} |

Latensi historis cache: median 49.719 ms, p95 58.119 ms. Angka historis **bukan controlled speed comparison** terhadap live: jumlah thread dan kondisi runtime berbeda/tidak direkam seragam. Tidak menghitung klaim speedup. `postprocess_ms` replay dan timing analyzer-only tidak disamakan dengan end-to-end. Live mengukur pemanggilan fungsi API `sanitize_prompt` (model, semua recognizer, postprocess, anonymizer, response), **bukan HTTP/network latency**. Satu warmup terpisah dilakukan sebelum loop dan tidak masuk statistik; audit `warmup_included=false` diperiksa.


## Integritas holdout, ID, template, dan seed


Sumber held-out `synth_test_frozen.jsonl` tidak dibuka oleh writer, bahkan untuk hashing. Hash sumber dibaca dari manifest dan dicocokkan dengan audit final. [Manifest lengkap](../eval/ner_diagnosis/artifacts/synth_test_manifest.json) memuat seluruh 500 `ids`, `template_ids`, `record_templates` (mapping ID→template), sampling pools, definisi template, dan pemeriksaan disjointness. Tidak perlu memadatkan 500 ID ke tabel yang sulit diaudit.


| Atribut | Nilai |
| --- | --- |
| Seed DEV historis | 42 (synthetic_person_metrics.json) |
| Seed SYNTH-TEST | 20261101 |
| Seed bootstrap | 42 |
| Prompt TEST | 500 |
| Jumlah template TEST | 63 |
| SHA-256 input TEST (manifest) | eb8e937955ffd6b3cca9a8cd826eb26c675aa17af79dabeb056f76b3dec039bb |
| SHA-256 manifest | 861ef78a3421aa9a154045ea0073f054c47bfcb6ed18b750e44bd2c1a32dd4a0 |
| Generator SHA-256 | b0e539690312892bce87403702d17803b42fb488dd2392500684ce7f84eba7f3 |
| Generator lama SHA-256 | d118da0b744df6181f180d64e322d3f470c0b59a3841c261620d4e82e92df91a |
| Faker versi/locale | 40.43.0 / id_ID |
| Kategori | {"colloquial": 100, "control": 100, "formal": 100, "lowercase": 100, "mixed": 100} |
| Subtipe kontrol | {"common_word": 20, "non_person_entity": 20, "safe_generic": 60} |
| Sampling terealisasi | {"names": 532, "prompts_colloquial": 133, "prompts_formal": 134, "prompts_mixed": 133, "sampled_common_last_names": 151, "second_name_prompts": 132, "titles_colloquial": 0, "titles_formal": 65, "titles_mixed": 34} |
| Pemeriksaan pembekuan | {"comparison": "Unicode casefold and whitespace normalization", "dev_sources": [{"path": "eval/ner_diagnosis/artifacts/synthetic_person_prompts.jsonl", "rows": 500, "sha256": "b066b403b4479c1a915222ff4a445f28a66870180398e7f1a7c69544d33e3526"}], "dev_text_collisions": 0, "dev_unique_texts_checked": 489, "evaluation_run": false, "frozen_outputs_read_back": false, "new_template_count": 63, "old_template_count": 73, "templates_disjoint_from_dev_ast": true, "unique_texts": 500} |

Flag `evaluation_run=false` pada manifest merupakan keadaan **saat pembekuan**, bukan penyangkalan terhadap run final yang kemudian selesai.


Marker integritas once-only: `synth_test_run_started.json` dibuat eksklusif sebelum held-out dibuka oleh evaluator; `synth_test_run_completed.json` menyatakan selesai. Writer memverifikasi status/count, hash config, hash prediksi/metrik, audit satu inference pass, hash manifest dan DEV, ID final, serta warmup. Marker melindungi entrypoint evaluator resmi; bukan bukti kriptografis bahwa tidak pernah ada eksekusi di luar prosedur tersebut.


```json
{
  "status": "completed",
  "count": 500,
  "prediction_sha256": "f31c847695a49fd187a5e63da1ac5cd0232a8d712427c14454e840af3d7f1093",
  "metrics_sha256": "13eebe393c908dea835f88a4ec0082277042f4b1776fc3a8a291da0daa0acff5",
  "final_config_sha256": "0b613224d8120a7cc82b2d6103965d8872c15b25ed37bebdce5e57e557885036",
  "completed_unix": 1793508555.8119133
}
```

### Source hashes yang dibekukan sebelum run final


| Source | SHA-256 frozen |
| --- | --- |
| eval/ner_diagnosis/person_final_evaluation.py | f0547ada7fa3d1e7845182bf24e4db7711e8a1f89072b40d18be6436488cb5bf |
| eval/ner_diagnosis/person_metrics.py | f2f31561596a9277acfda06fa03881c8152c0adb20397f268e8535d9f7fe851d |
| main.py | 29530c3f438f2410c556b962bb14357fc5fd5a086e59c541108b26f61567252a |
| person_postprocessing.py | 43573865ab3009beb3c7b25c4509276e135a837ab47b3399616796e453cbc58c |

Source hashes di atas merupakan provenance run pada final_config, bukan klaim bahwa writer telah mengeksekusi atau mengubah source tersebut.


### Definisi semua template TEST (tanpa teks instansiasi held-out)


| Template ID | Definisi |
| --- | --- |
| synth_test_colloquial_01 | barusan {name} ngajak patungan buat beli kado, kamu ikut nggak?{extra} |
| synth_test_colloquial_02 | titip bilang ke {name}, kuncinya ada di laci sebelah kiri ya.{extra} |
| synth_test_colloquial_03 | wah, {name} ternyata udah nyiapin camilan buat perjalanan kita.{extra} |
| synth_test_colloquial_04 | besok jemput {name} di halte depan kampus aja, jangan di gerbang.{extra} |
| synth_test_colloquial_05 | aku pinjem payung punya {name} dulu soalnya hujannya deres banget.{extra} |
| synth_test_colloquial_06 | kalau {name} nanyain kabel charger, bilang ada di tasku ya.{extra} |
| synth_test_colloquial_07 | yuk bantuin {name} beresin meja abis acara nanti.{extra} |
| synth_test_colloquial_08 | tadi {name} cerita kalau sepedanya baru selesai diservis.{extra} |
| synth_test_colloquial_09 | jangan lupa sisain kursi buat {name}, dia masih di jalan.{extra} |
| synth_test_colloquial_10 | boleh titip bekal ke {name} nggak, kulkasku lagi penuh nih.{extra} |
| synth_test_control_common_word_01 | Kelompokkan kata {word} berdasarkan jumlah suku katanya. |
| synth_test_control_common_word_02 | Tuliskan kata {word} dengan pemisahan huruf memakai tanda hubung. |
| synth_test_control_common_word_03 | Bandingkan jumlah huruf pada kata {word} dan {word2}. |
| synth_test_control_common_word_04 | Tentukan vokal yang muncul dalam kata {word}. |
| synth_test_control_common_word_05 | Susun latihan ejaan yang memakai kosakata {word}. |
| synth_test_control_common_word_06 | Cari rima untuk kata {word} dalam latihan puisi. |
| synth_test_control_common_word_07 | Urutkan kata {word} dan {word2} menurut abjad. |
| synth_test_control_common_word_08 | Jelaskan perubahan makna kata {word} jika diberi imbuhan. |
| synth_test_control_common_word_09 | Beri penjelasan tentang kelas kata untuk kosakata {word}. |
| synth_test_control_common_word_10 | Hitung kemunculan konsonan pada kata {word} dan {word2}. |
| synth_test_control_non_person_entity_01 | Bandingkan opsi konektivitas {org} untuk cabang di {kota}. |
| synth_test_control_non_person_entity_02 | Tampilkan daftar kanal resmi {org} yang melayani wilayah {kota}. |
| synth_test_control_non_person_entity_03 | Uraikan persyaratan migrasi arsip ke layanan {org} {waktu}. |
| synth_test_control_non_person_entity_04 | Carikan informasi akses transportasi menuju fasilitas {org} di {kota}. |
| synth_test_control_non_person_entity_05 | Ringkas pengumuman kebijakan privasi terbaru dari {org}. |
| synth_test_control_non_person_entity_06 | Susun pertanyaan tentang ketersediaan jaringan {org} di {kota}. |
| synth_test_control_non_person_entity_07 | Bandingkan cakupan layanan {org} di {kota} dengan wilayah lain. |
| synth_test_control_non_person_entity_08 | Terangkan prosedur pendaftaran akun institusi melalui {org}. |
| synth_test_control_non_person_entity_09 | Rangkum pilihan koneksi cadangan untuk layanan {org} {waktu}. |
| synth_test_control_non_person_entity_10 | Cari ketentuan aksesibilitas fasilitas {org} di {kota}. |
| synth_test_control_safe_generic_01 | Susun panduan pencadangan otomatis untuk {sistem} {waktu}. |
| synth_test_control_safe_generic_02 | Berapa kapasitas penyimpanan yang diperlukan {sistem} untuk {dokumen}? |
| synth_test_control_safe_generic_03 | Uraikan risiko membuka {dokumen} dari {sistem} melalui jaringan publik. |
| synth_test_control_safe_generic_04 | Tuliskan urutan pemulihan {sistem} setelah listrik padam {waktu}. |
| synth_test_control_safe_generic_05 | Adakah batas ukuran unggahan {dokumen} pada {sistem}? |
| synth_test_control_safe_generic_06 | Buat daftar pemeriksaan enkripsi {dokumen} sebelum diunggah ke {sistem}. |
| synth_test_control_safe_generic_07 | Sebutkan indikator kesehatan {sistem} yang perlu dipantau {waktu}. |
| synth_test_control_safe_generic_08 | Bandingkan penyimpanan lokal dan cloud untuk {dokumen} pada {sistem}. |
| synth_test_control_safe_generic_09 | Rancang penamaan folder agar {dokumen} pada {sistem} mudah ditelusuri. |
| synth_test_control_safe_generic_10 | Terangkan dampak zona waktu pada pencatatan log {sistem} {waktu}. |
| synth_test_extra_colloquial |  Oh iya, {name2} juga pengen ikutan ngobrol. |
| synth_test_extra_formal |  Tembusan agenda yang sama ditujukan kepada {name2}. |
| synth_test_extra_mixed |  Add {name2} juga ke participant roster. |
| synth_test_formal_01 | Notulen sidang mencatat {title}{name} sebagai penyampai usulan pertama.{extra} |
| synth_test_formal_02 | Penyerahan sertifikat kepada {title}{name} akan dilaksanakan setelah sesi penutupan.{extra} |
| synth_test_formal_03 | Panitia menetapkan {title}{name} sebagai narahubung kegiatan pelatihan.{extra} |
| synth_test_formal_04 | Dalam daftar kehadiran, {title}{name} tercatat mengikuti seluruh sesi.{extra} |
| synth_test_formal_05 | Permintaan akses laboratorium untuk {title}{name} menunggu pengesahan sekretariat.{extra} |
| synth_test_formal_06 | Salinan keputusan bagi {title}{name} tersedia di loket pelayanan.{extra} |
| synth_test_formal_07 | Pada agenda berikutnya, {title}{name} dijadwalkan memaparkan hasil kunjungan.{extra} |
| synth_test_formal_08 | Tanda terima perlengkapan telah diserahkan langsung kepada {title}{name}.{extra} |
| synth_test_formal_09 | Sekretariat menyediakan ruang konsultasi bagi {title}{name} pada sesi kedua.{extra} |
| synth_test_formal_10 | Pelaksanaan serah terima inventaris akan disaksikan oleh {title}{name}.{extra} |
| synth_test_mixed_01 | For the workshop recap, {title}{name} akan membagikan catatan diskusinya.{extra} |
| synth_test_mixed_02 | Tambahkan {title}{name} ke waiting list untuk sesi hands-on berikutnya.{extra} |
| synth_test_mixed_03 | The equipment handover untuk {title}{name} berlangsung setelah lunch break.{extra} |
| synth_test_mixed_04 | Di halaman acknowledgments, mention kontribusi {title}{name} pada pilot project.{extra} |
| synth_test_mixed_05 | Reserve a visitor badge buat {title}{name} di reception desk lantai dasar.{extra} |
| synth_test_mixed_06 | Untuk sesi lightning talk, {title}{name} mendapat slot sebelum coffee break.{extra} |
| synth_test_mixed_07 | Assign {title}{name} sebagai moderator di breakout room nomor dua.{extra} |
| synth_test_mixed_08 | The travel itinerary milik {title}{name} mencakup transit selama dua jam.{extra} |
| synth_test_mixed_09 | Masukkan {title}{name} dalam speaker lineup setelah opening remarks.{extra} |
| synth_test_mixed_10 | Before the rehearsal starts, antarkan {title}{name} ke backstage area.{extra} |

## Audit error strict final live


FP/FN berasal dari exact one-to-one offsets, bukan field `strict_fp_items`/`pred_person` historis yang mungkin terbawa di record replay. Hanya `gold_person` dan **pred_all final live** dipakai. Satu boundary mismatch dapat menghasilkan satu FP dan satu FN. `split` berarti ≥2 bagian terpisah mengiris gold tanpa prediksi penuh; `overlap_boundary` berarti overlap tetapi tidak cocok exact (termasuk duplikat exact yang kehabisan pasangan); `unmatched` FN tidak memiliki overlap PERSON; `spurious_control` dan `spurious_noncontrol` membedakan FP kontrol dan nonkontrol tanpa overlap. Kategori hanya diagnosis berbasis offset, bukan klaim sebab model/trimming tanpa bukti raw. Urutan: frekuensi kategori menurun, tie nama kategori alfabetis, lalu ID dan offset menaik. CSV berisi **semua** error; masing-masing tabel menampilkan maksimal 30, tanpa contoh rekaan.


### DEV FP — 144 aktual, 30 ditampilkan




| Kategori | Jumlah |
| --- | --- |
| overlap_boundary | 107 |
| spurious_noncontrol | 29 |
| spurious_control | 8 |

[CSV lengkap dev_fp.csv](../eval/ner_diagnosis/artifacts/person_revision/dev_fp.csv)

| ID | Offset | Span error | Kategori | Skor | Overlap counterpart | Teks prompt |
| --- | --- | --- | --- | --- | --- | --- |
| 3 | [21,38) | H. Vicky Palastri | overlap_boundary | 0.9339 | [{"start": 24, "end": 38, "value": "Vicky Palastri"}] | Data pegawai bernama H. Vicky Palastri telah diperbarui oleh bagian administrasi. |
| 6 | [25,31) | Asmuni | overlap_boundary | 0.9059 | [{"start": 25, "end": 36, "value": "Asmuni Dewi"}] | Berkas pendaftaran milik Asmuni Dewi sudah kami terima dengan lengkap. Data Cengkir Pratama juga perlu diperiksa. |
| 6 | [84,91) | Pratama | overlap_boundary | 0.8162 | [{"start": 76, "end": 91, "value": "Cengkir Pratama"}] | Berkas pendaftaran milik Asmuni Dewi sudah kami terima dengan lengkap. Data Cengkir Pratama juga perlu diperiksa. |
| 21 | [7,28) | Yth. H. Praba Hutapea | overlap_boundary | 0.8108 | [{"start": 15, "end": 28, "value": "Praba Hutapea"}] | Kepada Yth. H. Praba Hutapea, mohon hadir pada rapat koordinasi besok. |
| 27 | [10,15) | Labuh | overlap_boundary | 0.6167 | [{"start": 10, "end": 23, "value": "Labuh Hutapea"}] | Atas nama Labuh Hutapea, kami mengajukan permohonan perpanjangan kontrak. |
| 33 | [21,37) | H. Nyana Pranowo | overlap_boundary | 0.9515 | [{"start": 24, "end": 37, "value": "Nyana Pranowo"}] | Data pegawai bernama H. Nyana Pranowo telah diperbarui oleh bagian administrasi. Data Umi Raja juga perlu diperiksa. |
| 41 | [12,16) | Siti | overlap_boundary | 0.9726 | [{"start": 12, "end": 22, "value": "Siti Bulan"}] | Kepada Yth. Siti Bulan, mohon hadir pada rapat koordinasi besok. Data Yuni Puspita juga perlu diperiksa. |
| 50 | [29,46) | H. Betania Widodo | overlap_boundary | 0.9852 | [{"start": 32, "end": 46, "value": "Betania Widodo"}] | Mohon periksa data atas nama H. Betania Widodo dan konfirmasikan hasilnya. |
| 52 | [27,42) | H. Edison Putri | overlap_boundary | 0.9567 | [{"start": 30, "end": 42, "value": "Edison Putri"}] | Dengan ini kami mengundang H. Edison Putri untuk menghadiri acara tersebut. |
| 54 | [33,41) | Estiawan | overlap_boundary | 0.972 | [{"start": 33, "end": 47, "value": "Estiawan Bulan"}] | Surat kuasa ini diberikan kepada Estiawan Bulan untuk mengurus dokumen perusahaan. |
| 55 | [27,45) | H. Jumadi Purwanti | overlap_boundary | 0.9746 | [{"start": 30, "end": 45, "value": "Jumadi Purwanti"}] | Mohon verifikasi identitas H. Jumadi Purwanti sebelum proses persetujuan dilakukan. |
| 56 | [25,42) | Ibu Genta Saptono | overlap_boundary | 0.899 | [{"start": 29, "end": 42, "value": "Genta Saptono"}] | Berkas pendaftaran milik Ibu Genta Saptono sudah kami terima dengan lengkap. |
| 57 | [81,87) | Latika | overlap_boundary | 0.9751 | [{"start": 81, "end": 93, "value": "Latika Bulan"}] | Atas nama Bu Laila Aryani, kami mengajukan permohonan perpanjangan kontrak. Data Latika Bulan juga perlu diperiksa. |
| 60 | [29,37) | Cemplunk | overlap_boundary | 0.8619 | [{"start": 29, "end": 42, "value": "Cemplunk Sari"}] | Mohon periksa data atas nama Cemplunk Sari dan konfirmasikan hasilnya. |
| 69 | [14,32) | H. Jefri Puspasari | overlap_boundary | 0.9851 | [{"start": 17, "end": 32, "value": "Jefri Puspasari"}] | Harap hubungi H. Jefri Puspasari untuk mendapatkan informasi lebih lanjut. |
| 72 | [27,44) | Pak Gasti Santoso | overlap_boundary | 0.8032 | [{"start": 31, "end": 44, "value": "Gasti Santoso"}] | Dengan ini kami mengundang Pak Gasti Santoso untuk menghadiri acara tersebut. |
| 75 | [36,43) | Fujiati | overlap_boundary | 0.8722 | [{"start": 27, "end": 43, "value": "Langgeng Fujiati"}] | Mohon verifikasi identitas Langgeng Fujiati sebelum proses persetujuan dilakukan. |
| 79 | [14,29) | H. Cinthia Raja | overlap_boundary | 0.968 | [{"start": 17, "end": 29, "value": "Cinthia Raja"}] | Harap hubungi H. Cinthia Raja untuk mendapatkan informasi lebih lanjut. |
| 80 | [36,40) | Budi | overlap_boundary | 0.833 | [{"start": 29, "end": 40, "value": "Danuja Budi"}] | Mohon periksa data atas nama Danuja Budi dan konfirmasikan hasilnya. |
| 82 | [40,50) | Napitupulu | overlap_boundary | 0.5867 | [{"start": 32, "end": 50, "value": "Ophelia Napitupulu"}] | Dengan ini kami mengundang Sdr. Ophelia Napitupulu untuk menghadiri acara tersebut. |
| 85 | [27,33) | Abyasa | overlap_boundary | 0.6369 | [{"start": 27, "end": 41, "value": "Abyasa Rahimah"}] | Mohon verifikasi identitas Abyasa Rahimah sebelum proses persetujuan dilakukan. |
| 90 | [38,45) | Laksita | overlap_boundary | 0.9798 | [{"start": 29, "end": 45, "value": "Cawisono Laksita"}] | Mohon periksa data atas nama Cawisono Laksita dan konfirmasikan hasilnya. Data Cahyo Nasyidah juga perlu diperiksa. |
| 95 | [27,36) | Ghaliyati | overlap_boundary | 0.9765 | [{"start": 27, "end": 45, "value": "Ghaliyati Pangestu"}] | Mohon verifikasi identitas Ghaliyati Pangestu sebelum proses persetujuan dilakukan. |
| 96 | [25,28) | Leo | overlap_boundary | 0.6677 | [{"start": 25, "end": 35, "value": "Leo Wacana"}] | Berkas pendaftaran milik Leo Wacana sudah kami terima dengan lengkap. |
| 105 | [38,47) | Rahmawati | overlap_boundary | 0.984 | [{"start": 29, "end": 47, "value": "Jagaraga Rahmawati"}] | nanti sore kita meeting sama Jagaraga Rahmawati, jangan lupa. |
| 109 | [8,29) | chat Jagapati Hidayat | overlap_boundary | 0.815 | [{"start": 13, "end": 29, "value": "Jagapati Hidayat"}] | gw udah chat Jagapati Hidayat, tapi belum dibales. |
| 110 | [14,30) | si Atma Sitompul | overlap_boundary | 0.6028 | [{"start": 17, "end": 30, "value": "Atma Sitompul"}] | gw mau tanya, si Atma Sitompul udah kirim laporan belum? |
| 111 | [17,22) | Caket | overlap_boundary | 0.7171 | [{"start": 17, "end": 28, "value": "Caket Putra"}] | tolong cek dong, Caket Putra katanya mau ganti jadwal. |
| 114 | [18,22) | Dewi | overlap_boundary | 0.5977 | [{"start": 11, "end": 22, "value": "Ikhsan Dewi"}] | bisa minta Ikhsan Dewi buat balikin file itu? |
| 119 | [8,28) | chat Harjasa Kuswoyo | overlap_boundary | 0.9456 | [{"start": 13, "end": 28, "value": "Harjasa Kuswoyo"}] | gw udah chat Harjasa Kuswoyo, tapi belum dibales. |

### DEV FN — 192 aktual, 30 ditampilkan




| Kategori | Jumlah |
| --- | --- |
| overlap_boundary | 107 |
| unmatched | 85 |

[CSV lengkap dev_fn.csv](../eval/ner_diagnosis/artifacts/person_revision/dev_fn.csv)

| ID | Offset | Span error | Kategori | Skor | Overlap counterpart | Teks prompt |
| --- | --- | --- | --- | --- | --- | --- |
| 3 | [24,38) | Vicky Palastri | overlap_boundary |  | [{"start": 21, "end": 38, "value": "H. Vicky Palastri"}] | Data pegawai bernama H. Vicky Palastri telah diperbarui oleh bagian administrasi. |
| 6 | [25,36) | Asmuni Dewi | overlap_boundary |  | [{"start": 25, "end": 31, "value": "Asmuni"}] | Berkas pendaftaran milik Asmuni Dewi sudah kami terima dengan lengkap. Data Cengkir Pratama juga perlu diperiksa. |
| 6 | [76,91) | Cengkir Pratama | overlap_boundary |  | [{"start": 84, "end": 91, "value": "Pratama"}] | Berkas pendaftaran milik Asmuni Dewi sudah kami terima dengan lengkap. Data Cengkir Pratama juga perlu diperiksa. |
| 21 | [15,28) | Praba Hutapea | overlap_boundary |  | [{"start": 7, "end": 28, "value": "Yth. H. Praba Hutapea"}] | Kepada Yth. H. Praba Hutapea, mohon hadir pada rapat koordinasi besok. |
| 27 | [10,23) | Labuh Hutapea | overlap_boundary |  | [{"start": 10, "end": 15, "value": "Labuh"}] | Atas nama Labuh Hutapea, kami mengajukan permohonan perpanjangan kontrak. |
| 33 | [24,37) | Nyana Pranowo | overlap_boundary |  | [{"start": 21, "end": 37, "value": "H. Nyana Pranowo"}] | Data pegawai bernama H. Nyana Pranowo telah diperbarui oleh bagian administrasi. Data Umi Raja juga perlu diperiksa. |
| 41 | [12,22) | Siti Bulan | overlap_boundary |  | [{"start": 12, "end": 16, "value": "Siti"}] | Kepada Yth. Siti Bulan, mohon hadir pada rapat koordinasi besok. Data Yuni Puspita juga perlu diperiksa. |
| 50 | [32,46) | Betania Widodo | overlap_boundary |  | [{"start": 29, "end": 46, "value": "H. Betania Widodo"}] | Mohon periksa data atas nama H. Betania Widodo dan konfirmasikan hasilnya. |
| 52 | [30,42) | Edison Putri | overlap_boundary |  | [{"start": 27, "end": 42, "value": "H. Edison Putri"}] | Dengan ini kami mengundang H. Edison Putri untuk menghadiri acara tersebut. |
| 54 | [33,47) | Estiawan Bulan | overlap_boundary |  | [{"start": 33, "end": 41, "value": "Estiawan"}] | Surat kuasa ini diberikan kepada Estiawan Bulan untuk mengurus dokumen perusahaan. |
| 55 | [30,45) | Jumadi Purwanti | overlap_boundary |  | [{"start": 27, "end": 45, "value": "H. Jumadi Purwanti"}] | Mohon verifikasi identitas H. Jumadi Purwanti sebelum proses persetujuan dilakukan. |
| 56 | [29,42) | Genta Saptono | overlap_boundary |  | [{"start": 25, "end": 42, "value": "Ibu Genta Saptono"}] | Berkas pendaftaran milik Ibu Genta Saptono sudah kami terima dengan lengkap. |
| 57 | [81,93) | Latika Bulan | overlap_boundary |  | [{"start": 81, "end": 87, "value": "Latika"}] | Atas nama Bu Laila Aryani, kami mengajukan permohonan perpanjangan kontrak. Data Latika Bulan juga perlu diperiksa. |
| 60 | [29,42) | Cemplunk Sari | overlap_boundary |  | [{"start": 29, "end": 37, "value": "Cemplunk"}] | Mohon periksa data atas nama Cemplunk Sari dan konfirmasikan hasilnya. |
| 69 | [17,32) | Jefri Puspasari | overlap_boundary |  | [{"start": 14, "end": 32, "value": "H. Jefri Puspasari"}] | Harap hubungi H. Jefri Puspasari untuk mendapatkan informasi lebih lanjut. |
| 72 | [31,44) | Gasti Santoso | overlap_boundary |  | [{"start": 27, "end": 44, "value": "Pak Gasti Santoso"}] | Dengan ini kami mengundang Pak Gasti Santoso untuk menghadiri acara tersebut. |
| 75 | [27,43) | Langgeng Fujiati | overlap_boundary |  | [{"start": 36, "end": 43, "value": "Fujiati"}] | Mohon verifikasi identitas Langgeng Fujiati sebelum proses persetujuan dilakukan. |
| 79 | [17,29) | Cinthia Raja | overlap_boundary |  | [{"start": 14, "end": 29, "value": "H. Cinthia Raja"}] | Harap hubungi H. Cinthia Raja untuk mendapatkan informasi lebih lanjut. |
| 80 | [29,40) | Danuja Budi | overlap_boundary |  | [{"start": 36, "end": 40, "value": "Budi"}] | Mohon periksa data atas nama Danuja Budi dan konfirmasikan hasilnya. |
| 82 | [32,50) | Ophelia Napitupulu | overlap_boundary |  | [{"start": 40, "end": 50, "value": "Napitupulu"}] | Dengan ini kami mengundang Sdr. Ophelia Napitupulu untuk menghadiri acara tersebut. |
| 85 | [27,41) | Abyasa Rahimah | overlap_boundary |  | [{"start": 27, "end": 33, "value": "Abyasa"}] | Mohon verifikasi identitas Abyasa Rahimah sebelum proses persetujuan dilakukan. |
| 90 | [29,45) | Cawisono Laksita | overlap_boundary |  | [{"start": 38, "end": 45, "value": "Laksita"}] | Mohon periksa data atas nama Cawisono Laksita dan konfirmasikan hasilnya. Data Cahyo Nasyidah juga perlu diperiksa. |
| 95 | [27,45) | Ghaliyati Pangestu | overlap_boundary |  | [{"start": 27, "end": 36, "value": "Ghaliyati"}] | Mohon verifikasi identitas Ghaliyati Pangestu sebelum proses persetujuan dilakukan. |
| 96 | [25,35) | Leo Wacana | overlap_boundary |  | [{"start": 25, "end": 28, "value": "Leo"}] | Berkas pendaftaran milik Leo Wacana sudah kami terima dengan lengkap. |
| 105 | [29,47) | Jagaraga Rahmawati | overlap_boundary |  | [{"start": 38, "end": 47, "value": "Rahmawati"}] | nanti sore kita meeting sama Jagaraga Rahmawati, jangan lupa. |
| 109 | [13,29) | Jagapati Hidayat | overlap_boundary |  | [{"start": 8, "end": 29, "value": "chat Jagapati Hidayat"}] | gw udah chat Jagapati Hidayat, tapi belum dibales. |
| 110 | [17,30) | Atma Sitompul | overlap_boundary |  | [{"start": 14, "end": 30, "value": "si Atma Sitompul"}] | gw mau tanya, si Atma Sitompul udah kirim laporan belum? |
| 111 | [17,28) | Caket Putra | overlap_boundary |  | [{"start": 17, "end": 22, "value": "Caket"}] | tolong cek dong, Caket Putra katanya mau ganti jadwal. |
| 114 | [11,22) | Ikhsan Dewi | overlap_boundary |  | [{"start": 18, "end": 22, "value": "Dewi"}] | bisa minta Ikhsan Dewi buat balikin file itu? |
| 119 | [13,28) | Harjasa Kuswoyo | overlap_boundary |  | [{"start": 8, "end": 28, "value": "chat Harjasa Kuswoyo"}] | gw udah chat Harjasa Kuswoyo, tapi belum dibales. |

### TEST FP — 141 aktual, 30 ditampilkan




| Kategori | Jumlah |
| --- | --- |
| overlap_boundary | 100 |
| spurious_noncontrol | 22 |
| spurious_control | 19 |

[CSV lengkap test_fp.csv](../eval/ner_diagnosis/artifacts/person_revision/test_fp.csv)

| ID | Offset | Span error | Kategori | Skor | Overlap counterpart | Teks prompt |
| --- | --- | --- | --- | --- | --- | --- |
| synth_test_0002 | [19,43) | Bapak Baktianto Yulianti | overlap_boundary | 0.5845 | [{"start": 25, "end": 43, "value": "Baktianto Yulianti"}] | Panitia menetapkan Bapak Baktianto Yulianti sebagai narahubung kegiatan pelatihan. |
| synth_test_0015 | [28,36) | Asmianto | overlap_boundary | 0.9642 | [{"start": 28, "end": 46, "value": "Asmianto Manullang"}] | Salinan keputusan bagi Sdr. Asmianto Manullang tersedia di loket pelayanan. Tembusan agenda yang sama ditujukan kepada Jati Zulkarnain. |
| synth_test_0018 | [125,130) | Bakti | overlap_boundary | 0.5084 | [{"start": 125, "end": 135, "value": "Bakti Sari"}] | Sekretariat menyediakan ruang konsultasi bagi Sdr. Rendy Maryati pada sesi kedua. Tembusan agenda yang sama ditujukan kepada Bakti Sari. |
| synth_test_0025 | [119,125) | Waluyo | overlap_boundary | 0.9063 | [{"start": 111, "end": 125, "value": "Darijan Waluyo"}] | Salinan keputusan bagi Amelia Haryanti tersedia di loket pelayanan. Tembusan agenda yang sama ditujukan kepada Darijan Waluyo. |
| synth_test_0029 | [57,73) | H. Dartono Putri | overlap_boundary | 0.9883 | [{"start": 60, "end": 73, "value": "Dartono Putri"}] | Pelaksanaan serah terima inventaris akan disaksikan oleh H. Dartono Putri. |
| synth_test_0056 | [24,40) | H. Caraka Usamah | overlap_boundary | 0.9682 | [{"start": 27, "end": 40, "value": "Caraka Usamah"}] | Pada agenda berikutnya, H. Caraka Usamah dijadwalkan memaparkan hasil kunjungan. |
| synth_test_0058 | [119,124) | Ganda | overlap_boundary | 0.7583 | [{"start": 119, "end": 129, "value": "Ganda Maya"}] | Sekretariat menyediakan ruang konsultasi bagi Yoga Mulyani pada sesi kedua. Tembusan agenda yang sama ditujukan kepada Ganda Maya. |
| synth_test_0062 | [19,34) | H. Dipa Halimah | overlap_boundary | 0.9676 | [{"start": 22, "end": 34, "value": "Dipa Halimah"}] | Panitia menetapkan H. Dipa Halimah sebagai narahubung kegiatan pelatihan. |
| synth_test_0065 | [23,30) | Raharja | overlap_boundary | 0.5103 | [{"start": 23, "end": 36, "value": "Raharja Putri"}] | Salinan keputusan bagi Raharja Putri tersedia di loket pelayanan. |
| synth_test_0069 | [57,74) | H. Slamet Hastuti | overlap_boundary | 0.9776 | [{"start": 60, "end": 74, "value": "Slamet Hastuti"}] | Pelaksanaan serah terima inventaris akan disaksikan oleh H. Slamet Hastuti. |
| synth_test_0079 | [57,74) | Ibu Emil Yulianti | overlap_boundary | 0.6041 | [{"start": 61, "end": 74, "value": "Emil Yulianti"}] | Pelaksanaan serah terima inventaris akan disaksikan oleh Ibu Emil Yulianti. Tembusan agenda yang sama ditujukan kepada Wawan Nasyidah. |
| synth_test_0095 | [33,41) | Setiawan | overlap_boundary | 0.8721 | [{"start": 23, "end": 41, "value": "Arsipatra Setiawan"}] | Salinan keputusan bagi Arsipatra Setiawan tersedia di loket pelayanan. |
| synth_test_0098 | [46,63) | Pak Bagus Narpati | overlap_boundary | 0.7051 | [{"start": 50, "end": 63, "value": "Bagus Narpati"}] | Sekretariat menyediakan ruang konsultasi bagi Pak Bagus Narpati pada sesi kedua. |
| synth_test_0099 | [62,67) | Gandi | overlap_boundary | 0.5539 | [{"start": 62, "end": 73, "value": "Gandi Utama"}] | Pelaksanaan serah terima inventaris akan disaksikan oleh Sdr. Gandi Utama. |
| synth_test_0106 | [12,19) | Balijan | overlap_boundary | 0.5361 | [{"start": 12, "end": 29, "value": "Balijan Manullang"}] | yuk bantuin Balijan Manullang beresin meja abis acara nanti. Oh iya, Cinthia Haryanto juga pengen ikutan ngobrol. |
| synth_test_0109 | [71,77) | Sadina | overlap_boundary | 0.9153 | [{"start": 71, "end": 83, "value": "Sadina Putra"}] | boleh titip bekal ke Wira Dewi nggak, kulkasku lagi penuh nih. Oh iya, Sadina Putra juga pengen ikutan ngobrol. |
| synth_test_0115 | [6,10) | Rafi | overlap_boundary | 0.9885 | [{"start": 6, "end": 16, "value": "Rafi Putra"}] | kalau Rafi Putra nanyain kabel charger, bilang ada di tasku ya. Oh iya, Belinda Andriani juga pengen ikutan ngobrol. |
| synth_test_0115 | [80,88) | Andriani | overlap_boundary | 0.9741 | [{"start": 72, "end": 88, "value": "Belinda Andriani"}] | kalau Rafi Putra nanyain kabel charger, bilang ada di tasku ya. Oh iya, Belinda Andriani juga pengen ikutan ngobrol. |
| synth_test_0119 | [21,29) | Maryanto | overlap_boundary | 0.8723 | [{"start": 21, "end": 38, "value": "Maryanto Sihotang"}] | boleh titip bekal ke Maryanto Sihotang nggak, kulkasku lagi penuh nih. Oh iya, Cagak Marbun juga pengen ikutan ngobrol. |
| synth_test_0122 | [81,87) | Atmaja | overlap_boundary | 0.9733 | [{"start": 81, "end": 94, "value": "Atmaja Usamah"}] | wah, Queen Puspasari ternyata udah nyiapin camilan buat perjalanan kita. Oh iya, Atmaja Usamah juga pengen ikutan ngobrol. |
| synth_test_0134 | [24,30) | Jasmin | overlap_boundary | 0.5871 | [{"start": 24, "end": 40, "value": "Jasmin Sihombing"}] | aku pinjem payung punya Jasmin Sihombing dulu soalnya hujannya deres banget. |
| synth_test_0136 | [64,71) | Karimah | overlap_boundary | 0.8402 | [{"start": 64, "end": 78, "value": "Karimah Sirait"}] | yuk bantuin Dinda Usamah beresin meja abis acara nanti. Oh iya, Karimah Sirait juga pengen ikutan ngobrol. |
| synth_test_0140 | [8,13) | Setya | overlap_boundary | 0.7705 | [{"start": 8, "end": 19, "value": "Setya Bulan"}] | barusan Setya Bulan ngajak patungan buat beli kado, kamu ikut nggak? Oh iya, Rendy Rahmawati juga pengen ikutan ngobrol. |
| synth_test_0145 | [75,79) | Gada | overlap_boundary | 0.767 | [{"start": 75, "end": 87, "value": "Gada Nasyiah"}] | kalau Mala Hassanah nanyain kabel charger, bilang ada di tasku ya. Oh iya, Gada Nasyiah juga pengen ikutan ngobrol. |
| synth_test_0156 | [12,21) | Gabriella | overlap_boundary | 0.977 | [{"start": 12, "end": 33, "value": "Gabriella Simanjuntak"}] | yuk bantuin Gabriella Simanjuntak beresin meja abis acara nanti. Oh iya, Iriana Farida juga pengen ikutan ngobrol. |
| synth_test_0165 | [11,15) | Budi | overlap_boundary | 0.7611 | [{"start": 6, "end": 15, "value": "Wani Budi"}] | kalau Wani Budi nanyain kabel charger, bilang ada di tasku ya. Oh iya, Dinda Dewi juga pengen ikutan ngobrol. |
| synth_test_0200 | [82,100) | Add Baktianto Ratu | overlap_boundary | 0.8947 | [{"start": 86, "end": 100, "value": "Baktianto Ratu"}] | For the workshop recap, Sdr. Darmaji Haryanti akan membagikan catatan diskusinya. Add Baktianto Ratu juga ke participant roster. |
| synth_test_0206 | [0,22) | Assign Respati Saptono | overlap_boundary | 0.981 | [{"start": 7, "end": 22, "value": "Respati Saptono"}] | Assign Respati Saptono sebagai moderator di breakout room nomor dua. Add Gatot Yulianti juga ke participant roster. |
| synth_test_0206 | [69,87) | Add Gatot Yulianti | overlap_boundary | 0.9614 | [{"start": 73, "end": 87, "value": "Gatot Yulianti"}] | Assign Respati Saptono sebagai moderator di breakout room nomor dua. Add Gatot Yulianti juga ke participant roster. |
| synth_test_0210 | [75,95) | Add Maryanto Pertiwi | overlap_boundary | 0.9777 | [{"start": 79, "end": 95, "value": "Maryanto Pertiwi"}] | For the workshop recap, Hendra Prabowo akan membagikan catatan diskusinya. Add Maryanto Pertiwi juga ke participant roster. |

### TEST FN — 196 aktual, 30 ditampilkan




| Kategori | Jumlah |
| --- | --- |
| overlap_boundary | 100 |
| unmatched | 96 |

[CSV lengkap test_fn.csv](../eval/ner_diagnosis/artifacts/person_revision/test_fn.csv)

| ID | Offset | Span error | Kategori | Skor | Overlap counterpart | Teks prompt |
| --- | --- | --- | --- | --- | --- | --- |
| synth_test_0002 | [25,43) | Baktianto Yulianti | overlap_boundary |  | [{"start": 19, "end": 43, "value": "Bapak Baktianto Yulianti"}] | Panitia menetapkan Bapak Baktianto Yulianti sebagai narahubung kegiatan pelatihan. |
| synth_test_0015 | [28,46) | Asmianto Manullang | overlap_boundary |  | [{"start": 28, "end": 36, "value": "Asmianto"}] | Salinan keputusan bagi Sdr. Asmianto Manullang tersedia di loket pelayanan. Tembusan agenda yang sama ditujukan kepada Jati Zulkarnain. |
| synth_test_0018 | [125,135) | Bakti Sari | overlap_boundary |  | [{"start": 125, "end": 130, "value": "Bakti"}] | Sekretariat menyediakan ruang konsultasi bagi Sdr. Rendy Maryati pada sesi kedua. Tembusan agenda yang sama ditujukan kepada Bakti Sari. |
| synth_test_0025 | [111,125) | Darijan Waluyo | overlap_boundary |  | [{"start": 119, "end": 125, "value": "Waluyo"}] | Salinan keputusan bagi Amelia Haryanti tersedia di loket pelayanan. Tembusan agenda yang sama ditujukan kepada Darijan Waluyo. |
| synth_test_0029 | [60,73) | Dartono Putri | overlap_boundary |  | [{"start": 57, "end": 73, "value": "H. Dartono Putri"}] | Pelaksanaan serah terima inventaris akan disaksikan oleh H. Dartono Putri. |
| synth_test_0056 | [27,40) | Caraka Usamah | overlap_boundary |  | [{"start": 24, "end": 40, "value": "H. Caraka Usamah"}] | Pada agenda berikutnya, H. Caraka Usamah dijadwalkan memaparkan hasil kunjungan. |
| synth_test_0058 | [119,129) | Ganda Maya | overlap_boundary |  | [{"start": 119, "end": 124, "value": "Ganda"}] | Sekretariat menyediakan ruang konsultasi bagi Yoga Mulyani pada sesi kedua. Tembusan agenda yang sama ditujukan kepada Ganda Maya. |
| synth_test_0062 | [22,34) | Dipa Halimah | overlap_boundary |  | [{"start": 19, "end": 34, "value": "H. Dipa Halimah"}] | Panitia menetapkan H. Dipa Halimah sebagai narahubung kegiatan pelatihan. |
| synth_test_0065 | [23,36) | Raharja Putri | overlap_boundary |  | [{"start": 23, "end": 30, "value": "Raharja"}] | Salinan keputusan bagi Raharja Putri tersedia di loket pelayanan. |
| synth_test_0069 | [60,74) | Slamet Hastuti | overlap_boundary |  | [{"start": 57, "end": 74, "value": "H. Slamet Hastuti"}] | Pelaksanaan serah terima inventaris akan disaksikan oleh H. Slamet Hastuti. |
| synth_test_0079 | [61,74) | Emil Yulianti | overlap_boundary |  | [{"start": 57, "end": 74, "value": "Ibu Emil Yulianti"}] | Pelaksanaan serah terima inventaris akan disaksikan oleh Ibu Emil Yulianti. Tembusan agenda yang sama ditujukan kepada Wawan Nasyidah. |
| synth_test_0095 | [23,41) | Arsipatra Setiawan | overlap_boundary |  | [{"start": 33, "end": 41, "value": "Setiawan"}] | Salinan keputusan bagi Arsipatra Setiawan tersedia di loket pelayanan. |
| synth_test_0098 | [50,63) | Bagus Narpati | overlap_boundary |  | [{"start": 46, "end": 63, "value": "Pak Bagus Narpati"}] | Sekretariat menyediakan ruang konsultasi bagi Pak Bagus Narpati pada sesi kedua. |
| synth_test_0099 | [62,73) | Gandi Utama | overlap_boundary |  | [{"start": 62, "end": 67, "value": "Gandi"}] | Pelaksanaan serah terima inventaris akan disaksikan oleh Sdr. Gandi Utama. |
| synth_test_0106 | [12,29) | Balijan Manullang | overlap_boundary |  | [{"start": 12, "end": 19, "value": "Balijan"}] | yuk bantuin Balijan Manullang beresin meja abis acara nanti. Oh iya, Cinthia Haryanto juga pengen ikutan ngobrol. |
| synth_test_0109 | [71,83) | Sadina Putra | overlap_boundary |  | [{"start": 71, "end": 77, "value": "Sadina"}] | boleh titip bekal ke Wira Dewi nggak, kulkasku lagi penuh nih. Oh iya, Sadina Putra juga pengen ikutan ngobrol. |
| synth_test_0115 | [6,16) | Rafi Putra | overlap_boundary |  | [{"start": 6, "end": 10, "value": "Rafi"}] | kalau Rafi Putra nanyain kabel charger, bilang ada di tasku ya. Oh iya, Belinda Andriani juga pengen ikutan ngobrol. |
| synth_test_0115 | [72,88) | Belinda Andriani | overlap_boundary |  | [{"start": 80, "end": 88, "value": "Andriani"}] | kalau Rafi Putra nanyain kabel charger, bilang ada di tasku ya. Oh iya, Belinda Andriani juga pengen ikutan ngobrol. |
| synth_test_0119 | [21,38) | Maryanto Sihotang | overlap_boundary |  | [{"start": 21, "end": 29, "value": "Maryanto"}] | boleh titip bekal ke Maryanto Sihotang nggak, kulkasku lagi penuh nih. Oh iya, Cagak Marbun juga pengen ikutan ngobrol. |
| synth_test_0122 | [81,94) | Atmaja Usamah | overlap_boundary |  | [{"start": 81, "end": 87, "value": "Atmaja"}] | wah, Queen Puspasari ternyata udah nyiapin camilan buat perjalanan kita. Oh iya, Atmaja Usamah juga pengen ikutan ngobrol. |
| synth_test_0134 | [24,40) | Jasmin Sihombing | overlap_boundary |  | [{"start": 24, "end": 30, "value": "Jasmin"}] | aku pinjem payung punya Jasmin Sihombing dulu soalnya hujannya deres banget. |
| synth_test_0136 | [64,78) | Karimah Sirait | overlap_boundary |  | [{"start": 64, "end": 71, "value": "Karimah"}] | yuk bantuin Dinda Usamah beresin meja abis acara nanti. Oh iya, Karimah Sirait juga pengen ikutan ngobrol. |
| synth_test_0140 | [8,19) | Setya Bulan | overlap_boundary |  | [{"start": 8, "end": 13, "value": "Setya"}] | barusan Setya Bulan ngajak patungan buat beli kado, kamu ikut nggak? Oh iya, Rendy Rahmawati juga pengen ikutan ngobrol. |
| synth_test_0145 | [75,87) | Gada Nasyiah | overlap_boundary |  | [{"start": 75, "end": 79, "value": "Gada"}] | kalau Mala Hassanah nanyain kabel charger, bilang ada di tasku ya. Oh iya, Gada Nasyiah juga pengen ikutan ngobrol. |
| synth_test_0156 | [12,33) | Gabriella Simanjuntak | overlap_boundary |  | [{"start": 12, "end": 21, "value": "Gabriella"}] | yuk bantuin Gabriella Simanjuntak beresin meja abis acara nanti. Oh iya, Iriana Farida juga pengen ikutan ngobrol. |
| synth_test_0165 | [6,15) | Wani Budi | overlap_boundary |  | [{"start": 11, "end": 15, "value": "Budi"}] | kalau Wani Budi nanyain kabel charger, bilang ada di tasku ya. Oh iya, Dinda Dewi juga pengen ikutan ngobrol. |
| synth_test_0200 | [86,100) | Baktianto Ratu | overlap_boundary |  | [{"start": 82, "end": 100, "value": "Add Baktianto Ratu"}] | For the workshop recap, Sdr. Darmaji Haryanti akan membagikan catatan diskusinya. Add Baktianto Ratu juga ke participant roster. |
| synth_test_0206 | [7,22) | Respati Saptono | overlap_boundary |  | [{"start": 0, "end": 22, "value": "Assign Respati Saptono"}] | Assign Respati Saptono sebagai moderator di breakout room nomor dua. Add Gatot Yulianti juga ke participant roster. |
| synth_test_0206 | [73,87) | Gatot Yulianti | overlap_boundary |  | [{"start": 69, "end": 87, "value": "Add Gatot Yulianti"}] | Assign Respati Saptono sebagai moderator di breakout room nomor dua. Add Gatot Yulianti juga ke participant roster. |
| synth_test_0210 | [79,95) | Maryanto Pertiwi | overlap_boundary |  | [{"start": 75, "end": 95, "value": "Add Maryanto Pertiwi"}] | For the workshop recap, Hendra Prabowo akan membagikan catatan diskusinya. Add Maryanto Pertiwi juga ke participant roster. |

## Reproduksi tanpa menjalankan ulang evaluasi final


Dari root proyek, setelah seluruh artefak final tersedia:


```text
.venv/Scripts/python.exe eval/ner_diagnosis/write_person_revision_report.py
```

Opsional `--tokenizer-config PATH` menunjuk `tokenizer_config.json` cache untuk mencatat `do_lower_case`; tidak mengunduh atau memuat model. Writer hanya menulis laporan ini dan `eval/ner_diagnosis/artifacts/person_revision/{dev,test}_{fp,fn}.csv`. Tidak menjalankan `person_final_evaluation.py` lagi. Perintah/provenance tahap sebelumnya (dokumentasi saja, **jangan rerun setelah freeze/TEST**):


```text
.venv/Scripts/python.exe eval/ner_diagnosis/diagnose_synth_dev.py
.venv/Scripts/python.exe eval/ner_diagnosis/person_dev_experiments.py
.venv/Scripts/python.exe eval/ner_diagnosis/person_final_evaluation.py freeze
.venv/Scripts/python.exe eval/ner_diagnosis/person_final_evaluation.py latency-dev
.venv/Scripts/python.exe eval/ner_diagnosis/person_final_evaluation.py test
```

Tidak ada perintah IndoNLU TEST. Nama sumber historis `eval/ner_diagnosis/data/nerp_test_preprocess.txt` tidak berarti eksperimen menggunakan IndoNLU TEST: loader memakai hanya `dev_ids` tersimpan pada `eval/ner_diagnosis/artifacts/split_dev_test.json`, dicocokkan dengan `dev_predictions_cahya_bert_simple.jsonl`. Writer tidak membuka korpus tersebut. Backend diff/patch dihasilkan terpisah oleh proses induk, bukan oleh writer.


### Provenance input laporan


| Input | SHA-256 |
| --- | --- |
| C:/Users/ThinkPad/.cache/huggingface/hub/models--cahya--bert-base-indonesian-NER/snapshots/a3a3fa494cf7555ef87f446af5e826de3ed181c0/tokenizer_config.json | 1fa41aa86183c3b5f1a1aff11269a7edcb4a2722d754df7ffee8546cd371731f |
| eval/ner_diagnosis/artifacts/person_revision/dev_experiments.json | 866b6ffba232bb5f5c183fdb7ab8b02d0d722a885daf463e9fb763aead2fb38f |
| eval/ner_diagnosis/artifacts/person_revision/final_config.json | 0b613224d8120a7cc82b2d6103965d8872c15b25ed37bebdce5e57e557885036 |
| eval/ner_diagnosis/artifacts/person_revision/rejected_broad_lexical_experiment.json | 7f661c79e76c9119331c69c31e93f9ee75bf7b08048ee7d053649d0fd1ab4e86 |
| eval/ner_diagnosis/artifacts/person_revision/synth_dev_live_metrics.json | 798b2b78d8b4a7bdf8bd7c44c1f5dcd04cc1d421ba3a42b94293840c1d7b89eb |
| eval/ner_diagnosis/artifacts/person_revision/synth_dev_live_predictions.jsonl | db366e09bbdeb4bac690acac215ca88ea867bbdd15ffdebcf856970eb175885b |
| eval/ner_diagnosis/artifacts/person_revision/synth_test_metrics.json | 13eebe393c908dea835f88a4ec0082277042f4b1776fc3a8a291da0daa0acff5 |
| eval/ner_diagnosis/artifacts/person_revision/synth_test_predictions.jsonl | f31c847695a49fd187a5e63da1ac5cd0232a8d712427c14454e840af3d7f1093 |
| eval/ner_diagnosis/artifacts/person_revision/synth_test_run_completed.json | 65c7a0e4ad5bedb6d47731592989eb4d7763117f8e0cd77acb2afec1e75dab3b |
| eval/ner_diagnosis/artifacts/person_revision/synth_test_run_started.json | 5a5495d57605929299f479d8e2f9b3fe388c6e7af800bdfc1621c473effdba06 |
| eval/ner_diagnosis/artifacts/synth_test_manifest.json | 861ef78a3421aa9a154045ea0073f054c47bfcb6ed18b750e44bd2c1a32dd4a0 |
| eval/ner_diagnosis/artifacts/synthetic_person_metrics.json | 8554558e3bf62d57b8ab9b74585d52e368c8baae7ba9b9ac69899c18888a924c |
| reports/synthetic_person_diagnosis.md | 31d54021858da17c38275e1ec99750398347bf6ea96ae9c52d116a28614a7649 |

## Diagnosis DEV asli — konten lengkap


Bagian berikut menyertakan **seluruh** `reports/synthetic_person_diagnosis.md`, termasuk 25 contoh trailing, 25 split, 11 kontrol, kebijakan gold, dan batas buktinya. Angka di dalam diagnosis adalah baseline historis, bukan metrik final di atas. Keterangan tidak mengakses TEST pada dokumen itu berlaku pada pekerjaan diagnosis aslinya.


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
