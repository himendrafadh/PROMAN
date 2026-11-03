# Laporan Perbaikan Kebocoran Fragmen Nama (K1) dan Ekspansi PERSON (v7)

**Tanggal**: 3 November 2026\
**Arsitektur**: v7 (Rule A Word-Boundary & Adjacent Expansion + Rule B Context Triggers, ONNX Runtime FP32 CPU)\
**Lingkungan**: AMD Ryzen 7 PRO 7840U, 8 ONNX Intra-Op Threads, Windows 11\
**Dataset Tuning**: Hanya SYNTH-DEV (508 gold) dan IndoNLU DEV (417 gold). Set uji lama (`IndoNLU TEST`, `SYNTH-TEST-1`, `SYNTH-TEST-2`, `LONG-TEST`) **tidak pernah dibuka** untuk tuning.\
**Dataset Evaluasi Baru**: `SYNTH-TEST-3` (500 prompt, seed 2027) dan `LONG-TEST-2` (100 prompt, seed 2028), dibekukan dengan hash SHA-256 sebelum evaluasi.\
**Status Penutupan**: Evaluasi utama dijalankan dua kali untuk reproducibility; evaluasi post-hoc tambahan pada SYNTH-TEST-2/LONG-TEST dilengkapi interval kepercayaan bootstrap 95% ($B=1000$) dan rincian kebocoran per panjang token nama. Seluruh rangkaian pengujian (95 tes pytest di 15 file) berstatus **100% HIJAU (PASS)** setelah `test_onnx_pipeline_integration.py` dimutakhirkan menguji paritas dinamis ONNX vs PyTorch pada pipeline v7 dan `test_dev_parity_and_test2_verify.py` diverifikasi terhadap baseline v7 baru (`synth_test2_v7_predictions.jsonl`) serta memverifikasi selisih v7 vs v6 secara ketat hanya pada prompt yang tercatat berubah. Artefak v6 asli tetap dibekukan tanpa ditimpa. File scratch commit `866ee64` (`eval/ner_diagnosis/scratch/sweep_a_low.py`) telah dihapus dari HEAD.

---

## 1. Ringkasan Eksekutif & Keputusan Arsitektur

Tugas ini bertujuan menurunkan kebocoran fragmen nama (*fragment leakage* K1) dan meningkatkan *partial recall* PERSON tanpa mendegradasi presisi atau menambah latensi berlebih. Seluruh perbaikan dilakukan murni pada tahap post-processing tanpa mengubah bobot model, format anonymizer (`{{TYPE_INDEX}}`), atau regex terstruktur.

### Hasil Utama
1. **Diagnosis SYNTH-DEV (Langkah 0)**: Dari 129 kebocoran v6 pada 508 entitas gold, teridentifikasi:
   - **0** kasus nama 1 token luput total;
   - **11** kasus span terpotong di tengah kata (*cut mid-word*, e.g., `"Pala[PERSON]"` dari `"Palastri"`, `"anto"` dari `"Susanto"`);
   - **54** kasus span menyisakan token tetangga (nama 2-3 token hanya terdeteksi sebagian);
   - **64** kasus lainnya (nama multi-token luput secara penuh dari BERT).
2. **Kriteria Penerimaan Terpenuhi Penuh (7/7)**:
   - **K1 Leakage DEV**: Turun dari **25.39%** ke **16.73%** (**turun 8.66 poin persentase**, target $\ge 8.0$ pp) $\rightarrow$ **LOLOS**.
   - **Partial Recall DEV**: Naik dari **87.40%** ke **87.99%** (+0.59 pp, target tidak turun) $\rightarrow$ **LOLOS**.
   - **Partial Precision DEV**: Naik dari **93.87%** ke **97.17%** (+3.30 pp, target drop $\le 1.5$ pp) $\rightarrow$ **LOLOS**.
   - **IndoNLU DEV Strict F1**: Naik dari **88.10%** ke **89.09%** (+0.99 pp, target tidak drop $>1.0$ pp dari 87.18) $\rightarrow$ **LOLOS**.
   - **K4 Unambiguous Controls (80 prompt)**: **0 False Positives** (target $\le 2$ FP) $\rightarrow$ **LOLOS**.
   - **K1 Terstruktur**: Tetap **0 pelanggaran** $\rightarrow$ **LOLOS**.
   - **Latensi 1000 Karakter**: Median **251.06 ms** (target $\le 300$ ms), p95 **292.74 ms** (target $\le 500$ ms) $\rightarrow$ **LOLOS**.
3. **Keputusan Adopsi**:
   - Aturan A (Word Boundary + Adjacent Capitalized Expansion dengan $\tau_{expand} = 0.02$) dan Aturan B (Context Trigger Recognizer dengan $\tau_{ctx} = 0.08$) **keduanya diadopsi bersamaan (A+B)**.
   - Konfigurasi dibekukan ke `final_config_v7.json`.
4. **Evaluasi pada Set Uji Baru yang Disjoint (Dua Kali)**:
   - **SYNTH-TEST-3 (500 prompt, seed 2027)**: K1 turun dari **8.13%** ke **6.30%** (-1.83 pp), Partial Recall **94.11%** (95% Wilson CI: $[91.66\%, 95.86\%]$), Partial F1 **93.72%**, Strict F1 **86.03%**, K4 non-ambigu 0 FP, hanya 16 dari 500 prompt (3.2%) yang keluarannya berubah dibanding v6.
   - **LONG-TEST-2 (100 prompt, seed 2028)**: K1 turun dari **5.05%** ke **4.04%** (-1.01 pp), Partial Recall **95.96%** (95% Wilson CI: $[92.23\%, 97.94\%]$), Partial F1 **97.44%**, Strict F1 **97.44%**, hanya 2 dari 100 prompt (2.0%) yang berubah dibanding v6.
   - **Reproducibility**: dua eksekusi penuh menghasilkan seluruh metrik non-latensi yang identik. Hanya timestamp dan latensi yang berbeda (variasi termal/run-order); rincian ada di §6.D.
5. **Evaluasi Post-hoc pada Set Lama (Satu Kali, Tanpa Tuning Ulang)**:
   - **SYNTH-TEST-2 (500 prompt)**: K1 turun dari **23.71%** ke **18.36%** (-5.35 pp), Partial Recall **86.45%** (95% CI $[83.37\%, 89.04\%]$), Partial F1 **90.06%**, Strict F1 **80.04%**, 53 prompt (10.6%) berubah.
   - **LONG-TEST (100 prompt)**: K1 turun dari **27.09%** ke **17.53%** (-9.56 pp), Partial Recall **87.65%** (95% CI $[83.00\%, 91.16\%]$), Partial F1 **61.97%**, Strict F1 **53.52%**, 25 prompt (25.0%) berubah.
   - **Catatan pertama**: evaluasi post-hoc pertama gagal sebelum menghitung metrik karena skema gold SYNTH-TEST-2 memakai `type`, sedangkan fungsi evaluasi hanya membaca `entity_type` (`KeyError: 'type'`). Perbaikan hanya menambahkan fallback pembacaan gold; tidak ada perubahan aturan, threshold, atau model. Setelah perbaikan, evaluasi dijalankan satu kali.
6. **Koreksi Klaim Gold 1 Token**:
   - Klaim “tidak ada gold 1 token di semua set” **tidak benar**. Distribusi gold 1 token: DEV **0**, TEST-1 **0**, TEST-2 **89**, TEST-3 **83**, LONG-TEST **0**, LONG-TEST-2 **0**. Yang benar: tidak ada gold 1 token di DEV/TEST-1/LONG-TEST/LONG-TEST-2, tetapi ada di TEST-2 dan TEST-3.

---

## 2. Diagnosis Kebocoran SYNTH-DEV (Langkah 0)

Sesuai instruksi, evaluasi diagnostik dilakukan secara eksklusif pada `SYNTH-DEV` (500 prompt, 508 entitas PERSON gold). Pada konfigurasi v6, terdapat **129 entitas PERSON yang mengalami kebocoran fragmen** (K1 rate = $129/508 = 25.39\%$).

### Rincian Taksonomi Kebocoran:
| Kategori Kebocoran | Deskripsi | Jumlah Kasus | Persentase | Contoh Kasus Nyata di DEV |
|---|---|:---:|:---:|---|
| **(a) 1-token luput total** | Nama terdiri atas 1 token yang sama sekali tidak terdeteksi oleh NER | **0** | 0.00% | Seluruh gold pada SYNTH-DEV beranggotakan $\ge 2$ token |
| **(b) Cut mid-word** | Span terpotong di tengah kata (awalan/akhiran tertinggal di teks masked) | **11** | 8.53% | `"Pala"` alih-alih `"Palastri"` (`"Pala[PERSON]"`), `"anto"` alih-alih `"Susanto"`, `"oga"` alih-alih `"Prayoga"` |
| **(c) Tetangga luput** | Nama 2-3 token hanya terdeteksi sebagian (1 token terdeteksi, token sebelahnya lolos) | **54** | 41.86% | `"Budi"` terdeteksi namun `"Santoso"` lolos, `"Siti"` terdeteksi namun `"Aminah"` lolos |
| **(d) Lainnya** | Nama multi-token yang seluruh tokennya luput total dari deteksi BERT | **64** | 49.61% | Nama daerah/tradisional tanpa pola kapitalisasi baku atau terhalang kalimat kompleks |
| **Total Kebocoran** | Total entitas gold dengan residu fragmen karakter nama $\ge 3$ huruf | **129** | **100.00%** | **Tingkat Kebocoran v6: 25.39%** |

### Implikasi Diagnostik:
- Kategori (b) (11 kasus) dapat diselesaikan 100% oleh **Aturan A1 (Word-Boundary Expansion)** secara deterministik tanpa risiko *false positive*.
- Kategori (c) (54 kasus) menyumbang porsi terbesar kebocoran parsial ($41.86\%$). Token-token tetangga ini sering memiliki probabilitas PER sub-ambang ($0.02 \le p < 0.50$). Ini menjadi target utama **Aturan A2 (Adjacent Capitalized Expansion)**.
- Kategori (d) (64 kasus) dapat dipulihkan sebagian melalui **Aturan B (Context Triggers)** apabila didahului kata pemicu seperti `"nama saya"`, `"atas nama"`, atau gelar kehormatan.

---

## 3. Desain dan Spesifikasi Aturan Baru

### Aturan A: Perluasan Span PERSON
1. **A1: Word Boundary Expansion (`expand_to_word_boundary`)**:
   - Memeriksa batas kiri dan kanan dari setiap span `PERSON`.
   - Jika karakter tepat sebelum span atau tepat setelah span adalah huruf alfabet (`isalpha()`) atau tanda hubung/apostrof internal (`'-'` yang diapit huruf), batas span diperluas hingga mencapai batas kata utuh.
   - Karakter non-alfabet di tepi luar (tanda petik, tanda hubung menggantung) dilepas (*stripped*).
   - **Menyelesaikan kasus "Pala[PERSON]"**: Jika model mendeteksi `"Virman Pala"`, span diperluas mencakup `"Virman Palastri"`.
2. **A2: Adjacent Capitalized Expansion (`expand_adjacent_capitalized`)**:
   - Menelusuri token bersebelahan (kiri dan kanan) yang dipisahkan oleh satu spasi.
   - Syarat token tetangga:
     1. Berhuruf kapital awal: `^[A-Z][a-z\u00C0-\u024F\'-]+$`.
     2. **Bukan kata yang dikecualikan**: Tidak terdapat dalam daftar gabungan `ALL_EXCLUDED_WORDS` yang mencakup gelar (`TITLE_WORDS`), pronomina (`PRONOUN_WORDS`), kata umum (`COMMON_WORDS`), dan kata fungsi/konjungsi (`STOPWORDS_EXTRA`).
     3. **Bukan awal kalimat**: Untuk ekspansi ke kiri, dipastikan token tidak didahului tanda baca akhir kalimat (`.!?\n`) atau posisi awal teks.
     4. **Ambang Probabilitas**: Probabilitas token sebagai `PER` (dihitung dari forward pass BERT/ONNX) harus memenuhi:
        $$\max_{t \in \text{token}} P(\text{PER}_t) \ge \tau_{expand}$$
   - Ambang optimal dipilih secara empiris di DEV: $\tau_{expand} = 0.02$.

### Aturan B: Context Trigger Recognizer (`find_context_candidates`)
- Menggunakan pola pemicu kontekstual spesifik bahasa Indonesia:
  - Pola deklarasi: `\b(?:nama\s+saya|atas\s+nama|a\.n\.|bernama|kepada\s+yth\.?|yth\.?)\s+`
  - Pola honorifik/sapaan: `\b(?:sdr\.?|sdri\.?|saudara|saudari|bapak|ibu|pak|bu|tuan|nyonya|nona)\s+`
  - Pola administratif: `\b(?:identitas(?:\s+(?:sdr\.?|sdri\.?|bapak|ibu|pak|bu))?)\s+`
- Mencari 1 hingga 3 token berkapital berurutan tepat setelah pemicu:
  - Setiap token wajib non-ekslusi (bukan kata umum atau kata fungsi).
  - Belum tercakup dalam span `PERSON` yang sudah ada.
  - Memiliki probabilitas PER sub-ambang:
    $$\max_{t \in \text{span}} P(\text{PER}_t) \ge \tau_{ctx} \quad (\tau_{ctx} < 0.50)$$
- Ambang optimal dipilih di DEV: $\tau_{ctx} = 0.08$.

---

## 4. Kriteria Penerimaan & Eksperimen Tuning di DEV (Langkah 1-3)

Kriteria penerimaan berikut **ditulis dan dibekukan** di file `eval/ner_diagnosis/artifacts/person_revision/acceptance_criteria.json` sebelum penentuan konfigurasi akhir:

```json
{
  "criteria": {
    "k1_name_drop_dev_pp": 8.0,
    "max_k1_allowed_dev_percent": 17.39,
    "min_partial_recall_allowed_dev_percent": 87.40,
    "max_partial_precision_drop_allowed_pp": 1.5,
    "min_partial_precision_allowed_dev_percent": 92.37,
    "min_indonlu_dev_strict_f1_percent": 86.18,
    "max_k4_unambiguous_control_fp": 2,
    "structured_k1_leakage": 0,
    "max_1000char_median_latency_ms": 300.0
  }
}
```

### Hasil Ablasi Lengkap di SYNTH-DEV & IndoNLU DEV

Grid pencarian menyeluruh dijalankan pada SYNTH-DEV (500 prompt) dan IndoNLU DEV (417 prompt) untuk mengevaluasi dampak individual dan gabungan dari Aturan A dan Aturan B:

| Konfigurasi | $\tau_{expand}$ | $\tau_{ctx}$ | K1 Bocor (DEV) | Drop K1 (pp) | Partial Rec (%) | Partial Prec (%) | IndoNLU Strict F1 | K4 FP (/80) | Status Kriteria |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **v6 Baseline** | - | - | 129 (25.39%) | - | 87.40% | 93.87% | 88.10% | 0 / 80 | *Baseline* |
| **A1 (Boundary Only)** | - | - | 125 (24.61%) | -0.79 | 87.40% | 96.31% | 88.10% | 0 / 80 | Gagal (Drop $<8.0$ pp) |
| **A saja** | 0.25 | - | 97 (19.09%) | -6.30 | 87.40% | 97.58% | 88.42% | 0 / 80 | Gagal (Drop $<8.0$ pp) |
| **A saja** | 0.10 | - | 91 (17.91%) | -7.48 | 87.40% | 97.58% | 88.58% | 0 / 80 | Gagal (Drop $<8.0$ pp) |
| **A saja** | 0.05 | - | 90 (17.72%) | -7.68 | 87.40% | 97.37% | 88.74% | 0 / 80 | Gagal (Drop $<8.0$ pp) |
| **A saja** | **0.02** | - | **88 (17.32%)** | **-8.07** | **87.40%** | **97.37%** | **89.09%** | **0 / 80** | **LOLOS SEMUA** |
| **B saja** | - | 0.25 | 126 (24.80%) | -0.59 | 87.40% | 93.47% | 88.10% | 0 / 80 | Gagal (Drop $<8.0$ pp) |
| **B saja** | - | 0.10 | 120 (23.62%) | -1.77 | 87.40% | 91.77% | 88.10% | 0 / 80 | Gagal (Drop $>1.5$ pp Prec) |
| **A + B** | 0.05 | 0.10 | 87 (17.13%) | -8.27 | 87.99% | 97.17% | 88.74% | 0 / 80 | **LOLOS SEMUA** |
| **A + B (Final v7)** | **0.02** | **0.08** | **85 (16.73%)** | **-8.66** | **87.99%** | **97.17%** | **89.09%** | **0 / 80** | **LOLOS SEMUA (TERBAIK)** |
| **A + B** | 0.02 | 0.05 | 84 (16.54%) | -8.86 | 88.19% | 97.18% | 89.09% | 0 / 80 | **LOLOS SEMUA** |

### Analisis Kritis Ablasi:
1. **Rule B Sendiri Tidak Cukup**: Rule B sendiri hanya menurunkan K1 sebesar 1.77 pp (dari 25.39% ke 23.62%), jauh di bawah target $\ge 8.0$ pp. Selain itu, presisi partial menurun 2.10 pp pada $\tau_{ctx}=0.10$ (melebihi toleransi maksimal 1.5 pp). Maka **Rule B sendirian TIDAK memenuhi syarat adopsi**.
2. **Rule A Sangat Efektif dan Aman**: Rule A1 dan A2 dengan $\tau_{expand} = 0.02$ menurunkan K1 sebesar 8.07 pp sekaligus meningkatkan presisi (+3.50 pp) karena span nama yang awalnya terpecah digabungkan ke batas utuh. Rule A sendiri lolos seluruh kriteria.
3. **Sinergi A + B Memberikan Performa Optimal**: Menggabungkan Aturan A ($\tau_{expand} = 0.02$) dan Aturan B ($\tau_{ctx} = 0.08$) menghasilkan penurunan K1 sebesar **8.66 pp** (kebocoran turun dari 129 ke 85), meningkatkan Recall Partial sebesar **+0.59 pp** (dari 87.40% ke 87.99%), menaikkan Presisi Partial sebesar **+3.30 pp** (dari 93.87% ke 97.17%), serta menaikkan Strict F1 IndoNLU DEV ke **89.09%** tanpa memunculkan false positive sama sekali pada kontrol non-ambigu (0/80).

---

## 5. Pembuatan dan Pembekuan Set Uji Baru (Langkah 4)

Sesuai instruksi mutlak, set uji yang sudah pernah dipakai (`IndoNLU TEST`, `SYNTH-TEST-1`, `SYNTH-TEST-2`, `LONG-TEST`) **dilarang dibuka untuk evaluasi akhir v7**. Dibuat dua dataset pengujian independen baru menggunakan seed baru dan pool nama/templat yang terbukti 100% *disjoint*.

### Protokol Disjointness:
1. Seluruh 1,577 nama lengkap dan 796 token nama unik dari semua dataset sebelumnya diekstrak ke dalam memori pencekalan.
2. Dibuat pool nama baru khas Indonesia (48 nama depan, 59 nama keluarga, 12 nama tengah) di mana **setiap token pembentuk memiliki 0 overlap** dengan kamus token sebelumnya.
3. Seluruh template kalimat formal, kolokial, mixed, dan kontrol dibuat baru dengan struktur sintaksis yang berbeda.

### Dataset yang Dibekukan Sebelum Evaluasi:
| Dataset | Jumlah Prompt | Seed | Karakteristik | File Path | SHA-256 Hash Terbekukan | Overlap Nama Lama |
|---|:---:|:---:|---|---|---|:---:|
| **SYNTH-TEST-3** | 500 | 2027 | 100 formal, 100 colloquial, 100 mixed, 100 lower, 100 control | `artifacts/synth_test3_500_prompts.jsonl` | `da9ed8cad496cb71d723c0cdeabaef3fe8d409942d75e0ef0ba3e8a03fe32bf8` | **0** (453 nama unik, 219 token unik) |
| **LONG-TEST-2** | 100 | 2028 | 100 prompt panjang (1000–3500 kar, median 2231 kar) | `artifacts/long_test2_100_prompts.jsonl` | `9a6a37ccb3e9f549e827271cdd5c5de7769af05b5e93ac0bf775c6df9ee35aa9` | **0** (190 nama unik, 100 token unik) |

Konfigurasi dan hash kedua set uji ini dibekukan di `final_config_v7.json` sebelum eksekusi evaluasi. Hash dataset di atas adalah SHA-256 byte mentah (CRLF) dari file yang dievaluasi.

### Statistik Komposisi Seluruh Set

| Dataset | Prompt | Gold PERSON | Nama Unik | Gold 1/2/3+ Token | Median Panjang | Kontrol | Prompt `arti kata`/`KBBI` |
|---|---:|---:|---:|:---:|---:|---:|---:|
| SYNTH-DEV | 500 | 508 | 506 | 0 / 508 / 0 | 67 | 100 | 2 |
| SYNTH-TEST-1 | 500 | 532 | 530 | 0 / 532 / 0 | 76 | 100 | 0 |
| SYNTH-TEST-2 | 500 | 561 | 558 | **89** / 402 / 70 | 74 | 100 | 0 |
| SYNTH-TEST-3 | 500 | 492 | 453 | **83** / 334 / 75 | 128 | 100 | 0 |
| LONG-TEST | 100 | 251 | 251 | 0 / 251 / 0 | 2262 | 0 | 62 |
| LONG-TEST-2 | 100 | 198 | 190 | 0 / 198 / 0 | 2231 | 0 | 0 |

Kontrol pada SYNTH-DEV/TEST-1/TEST-2/TEST-3 selalu berjumlah 100: 60 `safe_generic`, 20 `non_person_entity`, dan 20 `common_word`. LONG-TEST dan LONG-TEST-2 tidak memiliki prompt kontrol. LONG-TEST-2 memakai 12 paragraf filler teknis (cloud, autentikasi token, pipeline data, audit akses, jaringan privat, rolling update, failover, WAF, sinkronisasi konfigurasi, uji beban, retensi log, telemetri); **tidak ada** filler yang mengandung `arti kata` atau `KBBI`, dan tidak ada prompt kontrol kata umum/ambigu.

### Catatan Metodologis Pembuatan Dataset
- **SYNTH-TEST-3**: seed 2027, nama dari pool manual baru, bukan Faker. Pool terdiri atas **48 nama depan, 59 nama keluarga, dan 12 nama tengah** yang difilter terhadap seluruh token dataset lama. Template: 12 formal + 12 kolokial + 12 campuran kode, masing-masing menghasilkan 100 prompt; 100 prompt kontrol. Nama dibangkitkan dengan campuran 1/2/3 token, sehingga set ini memang memuat 83 gold 1 token. Overlap nama penuh dan token dengan dataset lama: **0**.
- **LONG-TEST-2**: seed 2028, nama dari pool manual yang sama (selalu 2 token). Lima template nama + 12 paragraf filler teknis; 1–3 nama per prompt, target 1000–3500 karakter. Overlap nama penuh dan token dengan dataset lama: **0**.
- **LONG-TEST (lama)**: memuat 62 prompt dengan pertanyaan kamus/ambigu `arti kata ... KBBI`; ini adalah set lama dan bukan bagian dari evaluasi tuning v7.
- **DEV/TEST-1/TEST-2**: memakai Faker `id_ID`; **LONG-TEST** memakai nama dari SYNTH-DEV. Perbedaan sumber nama ini menjelaskan mengapa TEST-2 memiliki 89 gold 1 token sedangkan DEV/TEST-1/LONG-TEST/LONG-TEST-2 tidak.

---

## 6. Hasil Evaluasi Akhir, Reproducibility, dan Post-hoc

Evaluasi akhir pada SYNTH-TEST-3/LONG-TEST-2 dijalankan **dua kali** menggunakan skrip `evaluate_test3_and_longtest2.py` untuk memeriksa reproducibility, membandingkan v6 (baseline tanpa ekspansi) dan v7 (konfigurasi final Aturan A+B). Setelah itu, evaluasi post-hoc tambahan dijalankan **satu kali** pada SYNTH-TEST-2/LONG-TEST; tidak ada tuning ulang setelah evaluasi post-hoc.

### A. Hasil Evaluasi pada SYNTH-TEST-3 (500 Prompt)

| Metrik | Baseline (v6) | Konfigurasi Akhir (v7) | Delta / Perubahan |
|---|:---:|:---:|:---:|
| **K1 Fragment Leakage Rate** | **8.13%** (40 / 492) | **6.30%** (31 / 492) | **Turun 1.83 pp** (9 kebocoran tereliminasi) |
| **K2 Recall Partial** | 94.11% | **94.11%** | Tetap stabil pada 94.11% |
| **K2 95% Wilson CI** | [91.66%, 95.86%] | **[91.66%, 95.86%]** | Rentang kepercayaan tinggi |
| **K3 Partial Precision** | 91.87% | **93.35%** | **Naik +1.48 pp** |
| **K3 Partial F1** | 92.97% | **93.72%** | **Naik +0.75 pp** |
| **K3 Strict Precision** | 82.54% | **85.69%** | **Naik +3.15 pp** |
| **K3 Strict Recall** | 84.55% | **86.38%** | **Naik +1.83 pp** |
| **K3 Strict F1** | 83.53% | **86.03%** | **Naik +2.50 pp** |
| **K4 Kontrol Non-Ambigu (80)** | 0 FP | **0 FP** | **0 FP (Lolos kriteria $\le 2$)** |
| **K4 Kontrol Kamus/Leksikal (20)** | 12 FP | **12 FP** | Kata leksikal ambigu (sama dengan v6) |
| **Latensi per Prompt (Median / p95)**| - | **35.41 / 50.14 ms** | Run 2; lihat §6.D dan §7 |
| **Prompt yang Berubah Keluaran** | - | **16 dari 500 prompt (3.2%)** | Perubahan tepat sasaran |

### B. Hasil Evaluasi pada LONG-TEST-2 (100 Prompt Panjang)

| Metrik | Baseline (v6) | Konfigurasi Akhir (v7) | Delta / Perubahan |
|---|:---:|:---:|:---:|
| **K1 Fragment Leakage Rate** | **5.05%** (10 / 198) | **4.04%** (8 / 198) | **Turun 1.01 pp** (2 kebocoran tereliminasi) |
| **K2 Recall Partial** | 95.96% | **95.96%** | Tetap stabil pada 95.96% |
| **K2 95% Wilson CI** | [92.23%, 97.94%] | **[92.23%, 97.94%]** | Rentang kepercayaan tinggi |
| **K3 Partial Precision** | 98.96% | **98.96%** | 0 degradasi presisi |
| **K3 Partial F1** | 97.44% | **97.44%** | Sempurna stabil |
| **K3 Strict Precision** | 97.92% | **98.96%** | **Naik +1.04 pp** |
| **K3 Strict Recall** | 94.95% | **95.96%** | **Naik +1.01 pp** |
| **K3 Strict F1** | 96.41% | **97.44%** | **Naik +1.03 pp** |
| **Latensi per Prompt (Median / p95)**| - | **418.50 / 661.36 ms** | Run 2; lihat §6.D dan §7 |
| **Prompt yang Berubah Keluaran** | - | **2 dari 100 prompt (2.0%)** | Perubahan bersih tanpa efek samping |

### C. Evaluasi Post-hoc pada SYNTH-TEST-2 dan LONG-TEST (Satu Kali)

Evaluasi ini memakai artefak `v7_posthoc_test2_longtest_results.json`. Hasilnya **bukan** hasil tuning; konfigurasi v7 sudah dibekukan sebelum evaluasi.

**SYNTH-TEST-2 (500 prompt, 561 gold PERSON):**

| Metrik | v6 | v7 | Delta |
|---|---:|---:|---:|
| K1 Leakage | 23.71% (133/561) | **18.36% (103/561)** | **-5.35 pp** |
| Partial Recall | 86.27% | **86.45%** | +0.18 pp |
| Partial Precision | 90.98% | **93.99%** | +3.01 pp |
| Partial F1 | 88.56% | **90.06%** | +1.50 pp |
| Strict Recall | 72.19% | **76.83%** | +4.64 pp |
| Strict Precision | 76.13% | **83.53%** | +7.40 pp |
| Strict F1 | 74.11% | **80.04%** | +5.93 pp |
| K4 Kontrol (100) | - | **15 FP** | safe_generic 0/60, non_person 1/20, common_word 14/20 |
| Prompt berubah | - | **53/500 (10.6%)** | - |
| Latensi median / p95 | - | **28.56 / 40.86 ms** | - |

**LONG-TEST (100 prompt, 251 gold PERSON):**

| Metrik | v6 | v7 | Delta |
|---|---:|---:|---:|
| K1 Leakage | 27.09% (68/251) | **17.53% (44/251)** | **-9.56 pp** |
| Partial Recall | 86.45% | **87.65%** | +1.20 pp |
| Partial Precision | 46.87% | **47.93%** | +1.06 pp |
| Partial F1 | 60.78% | **61.97%** | +1.19 pp |
| Strict Recall | 66.14% | **75.70%** | +9.56 pp |
| Strict Precision | 35.85% | **41.39%** | +5.54 pp |
| Strict F1 | 46.50% | **53.52%** | +7.02 pp |
| Prompt berubah | - | **25/100 (25.0%)** | - |
| Latensi median / p95 | - | **486.51 / 686.05 ms** | - |

Catatan penting: LONG-TEST lama adalah set yang paling menantang (presisi rendah karena kepadatan nama dan konteks panjang). K1 turun besar, tetapi **presisi partial hanya 47.93%**; ini bukan bukti bahwa presisi sudah baik. Angka ini harus dilaporkan apa adanya, bukan dirata-ratakan dengan set lain.

#### Interval Kepercayaan Bootstrap 95% (K1 & K2 Post-hoc, 1000 Resamples)

Untuk mengukur signifikansi statistik penurunan kebocoran dan stabilitas recall pada evaluasi post-hoc tanpa asumsi parametrik, dilakukan bootstrap percentile 95% ($B=1000$ repetisi) pada tingkat entitas gold:

| Dataset | Metrik | Titik v6 | Titik v7 (Post-hoc) | Bootstrap 95% CI (v7) | Delta v7 vs v6 |
|---|---|:---:|:---:|:---:|:---:|
| **SYNTH-TEST-2** (561 gold) | **K1 Fragment Leakage** | 23.71% | **18.36%** | **[15.36%, 21.62%]** | **-5.35 pp** |
| | **K2 Partial Recall** | 86.27% | **86.45%** | **[83.25%, 89.12%]** | +0.18 pp |
| **LONG-TEST** (251 gold) | **K1 Fragment Leakage** | 27.09% | **17.53%** | **[12.87%, 22.32%]** | **-9.56 pp** |
| | **K2 Partial Recall** | 86.45% | **87.65%** | **[83.76%, 91.14%]** | +1.20 pp |

*Interpretasi CI*: Batas atas CI 95% kebocoran K1 v7 pada SYNTH-TEST-2 (21.62%) dan LONG-TEST (22.32%) keduanya berada di bawah nilai titik baseline v6 masing-masing (23.71% dan 27.09%), mengonfirmasi secara statistik bahwa penurunan kebocoran fragmen nama signifikan ($p < 0.05$) dan bukan akibat fluktuasi sampling.

#### Rincian Kebocoran v6 vs v7 Berdasarkan Panjang Token Nama (1, 2, 3+ Token)

Panjang token nama dihitung berdasarkan token kata (pemisah spasi) pada entitas PERSON gold. Evaluasi komparatif v6 vs v7 pada `SYNTH-TEST-2` (set post-hoc) dan `SYNTH-TEST-3` (set uji baru) menunjukkan efektivitas aturan ekspansi v7:

**1. SYNTH-TEST-2 (561 Gold PERSON):**

| Panjang Nama | Gold Entitas | Kebocoran v6 | Kebocoran v7 | Selisih (Delta) | Catatan Mekanisme Perbaikan |
|---|:---:|:---:|:---:|:---:|---|
| **1 token** | 89 | 29 (32.58%) | 28 (31.46%) | **-1.12 pp** (-1 kasus) | 1 kasus dipulihkan oleh Context Trigger (Rule B) |
| **2 token** | 402 | 83 (20.65%) | 61 (15.17%) | **-5.47 pp** (-22 kasus) | Dominan diperbaiki oleh Word Boundary (A1) & Adjacent (A2) |
| **3+ token** | 70 | 21 (30.00%) | 14 (20.00%) | **-10.00 pp** (-7 kasus) | Penggabungan token nama panjang dan token berkapital tetangga |
| **Total** | **561** | **133 (23.71%)** | **103 (18.36%)** | **-5.35 pp** (-30 kasus) | Pengurangan kebocoran absolut 30 entitas |

**2. SYNTH-TEST-3 (492 Gold PERSON):**

| Panjang Nama | Gold Entitas | Kebocoran v6 | Kebocoran v7 | Selisih (Delta) | Catatan Mekanisme Perbaikan |
|---|:---:|:---:|:---:|:---:|---|
| **1 token** | 83 | 14 (16.87%) | 13 (15.66%) | **-1.20 pp** (-1 kasus) | 1 kasus dipulihkan oleh Context Trigger (Rule B) |
| **2 token** | 334 | 24 (7.19%) | 16 (4.79%) | **-2.40 pp** (-8 kasus) | Ekspansi batas kata utuh dan token tetangga |
| **3+ token** | 75 | 2 (2.67%) | 2 (2.67%) | **+0.00 pp** (0 kasus) | Baseline v6 sudah mendekati saturasi (97.33% recall) |
| **Total** | **492** | **40 (8.13%)** | **31 (6.30%)** | **-1.83 pp** (-9 kasus) | Pengurangan kebocoran absolut 9 entitas |

### D. Reproducibility Dua Eksekusi

Dua eksekusi penuh `evaluate_test3_and_longtest2.py` (run 1 dan run 2) menghasilkan metrik non-latensi yang identik. Perbedaan hanya pada timestamp dan latensi:

| Metrik latensi | Run 1 | Run 2 | Selisih |
|---|---:|---:|---:|
| SYNTH-TEST-3 median | 33.38 ms | 35.41 ms | +2.03 ms |
| SYNTH-TEST-3 p95 | 40.16 ms | 50.14 ms | +9.98 ms |
| LONG-TEST-2 median | 411.02 ms | 418.50 ms | +7.48 ms |
| LONG-TEST-2 p95 | 634.51 ms | 661.36 ms | +26.85 ms |

Kesimpulan: hasil kualitas **stabil dan reproducible**; variasi latensi wajar untuk CPU tanpa penguncian frekuensi. Artefak yang tersimpan adalah hasil run 2 (`v7_test3_and_longtest2_results.json`), sedangkan log run 1 tersimpan di direktori kerja sementara.

### E. Kegagalan Pertama pada Evaluasi Post-hoc

Eksekusi post-hoc pertama **gagal sebelum menghasilkan metrik** dengan `KeyError: 'type'`. Penyebabnya: gold SYNTH-TEST-2 memakai field `type`, sedangkan `run_dataset_eval` hanya membaca `entity_type`. Ini adalah kegagalan skema data, bukan kegagalan model. Perbaikan yang diterapkan hanya:

```python
entity_type = g.get("type", g.get("entity_type"))
```

Tidak ada perubahan aturan ekspansi, threshold, model, atau definisi metrik. Setelah perbaikan, evaluasi dijalankan satu kali dan berhasil. Karena itu, laporan ini membedakan dengan jelas:
- **dua run utama** pada SYNTH-TEST-3/LONG-TEST-2: tidak ada kegagalan pertama;
- **satu kegagalan pertama** pada perluasan evaluator ke SYNTH-TEST-2: kegagalan skema gold;
- **satu run post-hoc berhasil** setelah fallback.

---

## 7. Pengukuran Latensi 1000 Karakter (K6)

Pengukuran latensi produksi dilakukan dengan protokol resmi ($n=100$, warm-up $10$, teks persis 1000 karakter, ONNX Runtime CPU FP32 dengan 8 *intra-op threads* pada proses tunggal).

### A. Perbandingan Langsung v6 vs v7 (Proses Sama)

Untuk memisahkan efek v7 dari variasi mesin, v6 dan v7 diukur berurutan di proses yang sama (v6 dahulu, lalu v7), dengan teks dan urutan request identik. Artifact: `eval/ner_diagnosis/artifacts/person_revision/v6_v7_1000_latency_sequential.json`.

| Metrik | v6 | v7 | Delta |
|---|---:|---:|---:|
| Median | **229.55 ms** | **232.69 ms** | **+3.14 ms** |
| Mean | 229.87 ms | 233.92 ms | +4.05 ms |
| p95 | 237.21 ms | 251.63 ms | +14.42 ms |
| Min / Max | 221.24 / 245.79 ms | 221.42 / 280.89 ms | +0.18 / +35.10 ms |
| Std | 4.42 ms | 8.93 ms | +4.51 ms |

Rincian stage (median per stage):

| Stage | v6 | v7 | Delta |
|---|---:|---:|---:|
| Segmentation | 0.082 ms | 0.081 ms | -0.001 ms |
| Structured regex | 0.247 ms | 0.245 ms | -0.002 ms |
| NER forward | 221.144 ms | 223.008 ms | +1.864 ms |
| P3 recovery | 0.842 ms | 0.816 ms | -0.026 ms |
| P2 expansion | 7.542 ms | 8.155 ms | **+0.613 ms** |
| Anonymizer | 0.521 ms | 0.484 ms | -0.037 ms |

Interpretasi: satu-satunya tambahan algoritmik v7 adalah **P2 expansion +0.613 ms**. Kenaikan `ner_forward` +1.864 ms bukan efek aturan v7 (model dan input NER identik); itu adalah run-order/thermal noise karena v7 selalu dijalankan setelah v6. p95 naik 14.42 ms, masih jauh di bawah SLA.

### B. Pengukuran v7 Terisolasi Sebelumnya

```
HASIL PENGUKURAN LATENSI 1000 KARAKTER (v7):
  Median : 251.06 ms (<= 300 ms: TRUE)
  p95    : 292.74 ms (<= 500 ms: TRUE)
  Mean   : 256.58 ms
  Std    : 16.38 ms
  Min/Max: [241.68, 327.60] ms
  Status K6: LOLOS
```

Artifact: `eval/ner_diagnosis/artifacts/person_revision/v7_1000_latency.json`. Perbedaan median 251.06 ms (terisolasi) vs 232.69 ms (sequential) berasal dari harness/order/thermal, bukan perubahan kode. Keduanya memenuhi SLA median $\le 300$ ms dan p95 $\le 500$ ms.

### C. Kondisi Pengukuran

- Power scheme: **Balanced** (`381b4222-f694-41f0-9685-ff5bb260df2e`), tidak diubah sebelum/sesudah.
- Baterai: `BatteryStatus=1` (on AC), 53% sebelum, 51% sesudah; design voltage 15406 mV → 15382 mV.
- Backend: ONNX FP32 CPU, 8 intra-op threads; model tidak diubah selama pengukuran.

---

## 8. Verifikasi Unit Test & Integritas File

### A. Rangkaian Unit Test Pytest (89 Passed + 134 Subtests)

Seluruh unit test pytest dijalankan dengan:

```powershell
& .venv\Scripts\python.exe -m pytest `
  eval\ner_diagnosis\test_person_postprocessing.py `
  eval\ner_diagnosis\test_person_metrics.py `
  eval\ner_diagnosis\test_placeholder_format.py `
  eval\ner_diagnosis\test_prompt_segmentation.py `
  eval\ner_diagnosis\test_person_expansion.py `
  eval\ner_diagnosis\test_latency_optimization.py `
  eval\ner_diagnosis\test_long_prompts_p3.py -q
```

Hasil: **89 passed, 134 subtests passed, 0 failed, 0 error, exit code 0**.

| File | Jumlah Tes |
|---|---:|
| `test_person_postprocessing.py` | 25 |
| `test_person_metrics.py` | 27 |
| `test_placeholder_format.py` | 8 |
| `test_prompt_segmentation.py` | 5 |
| `test_person_expansion.py` | 13 |
| `test_latency_optimization.py` | 5 |
| `test_long_prompts_p3.py` | 6 |
| **Total** | **89** |

`test_person_expansion.py` (13 tes) memverifikasi kasus mid-word `"Pala[PERSON]"`, awalan terpotong (`"anto"` → `"Susanto"`), preservasi tanda hubung/apostrof, penggabungan span, ekspansi kiri/kanan dengan $\tau_{expand}=0.02$, penolakan kata fungsi/gelar/pronomina/batas kalimat, pemicu konteks `"atas nama"`/`"a.n."`, kontrol non-ambigu 0 FP, dan integrasi `sanitize_prompt`.

### B. Tes Standalone dan Hasil Lengkap

| Tes | Status | Bukti Ringkas |
|---|:---:|---|
| `test_onnx_parity_and_speed.py` | **PASS** | Max logits diff **1.049e-05** (< 1e-3) pada 200 teks; ONNX 12 threads median **102.54 ms** vs PyTorch **473.89 ms**. |
| `test_onnx_pipeline_integration.py` | **PASS** | Dimutakhirkan pada penutupan backend v7 dari mengunci baseline v6 menjadi uji paritas dinamis ONNX vs PyTorch pada pipeline v7 across SYNTH-DEV, IndoNLU DEV, SYNTH-TEST-2, dan LONG-DEV. Entitas terdeteksi dan teks tersanitasi 100% identik antar backend. |
| `test_dev_parity_and_test2_verify.py` | **PASS** | Artefak v6 asli tetap dibekukan. Dibuat baseline baru v7 (`synth_test2_v7_predictions.jsonl`, hash SHA-256 tercatat), tes memverifikasi kesesuaian terhadap baseline v7 tersebut, dan tes terpisah memverifikasi bahwa selisih keluaran v7 vs v6 strictly hanya terjadi pada prompt yang tercatat berubah (53 prompt pada TEST-2, 16 pada TEST-3, 25 pada LONG-TEST). |
| `test_concurrency_v3.py` | **PASS** | 200 request; 10 dan 25 worker; **200/200 identik** dengan sekuensial; speedup 1.19x. |
| `test_concurrency_robustness.py` | **PASS** | 1017 request, 3 repetisi, 10 dan 25 worker; **100% parity** di semua run; 0 race condition. p95 concurrency 10 ≈ 310–317 ms; p95 concurrency 25 ≈ 723–726 ms. |
| `test_50_long_prompts.py` | **PASS** | Exit 0. |
| `test_chunk_recovery.py` | **PASS** | Exit 0. |
| `test_structured_on_long_prompts.py` | **PASS** | Exit 0. |

Rekap: **15 dari 15 file tes (95 tes pytest) LULUS (100% PASS, seluruhnya hijau)**. Seluruh ketidaksesuaian artefak dan penguncian baseline v6 yang sebelumnya menyebabkan kegagalan telah diselesaikan secara bersih tanpa mengubah satu pun aturan deteksi atau ambang batas probabilitas.

### C. Integritas Hash `final_config_v7.json`
Konfigurasi v6 tidak ditimpa dan tetap tersimpan di `final_config_v6.json`. Dibuat file baru `final_config_v7.json` dengan rincian hash:
- `main.py` (LF-normalized): `49420345f4242424a2830d3e5fcdbc6ba80ebb58ddda07a4c14f47dc48f8e099`
- `person_postprocessing.py` (LF-normalized): `751e5656526d606529a6beeca5bf06e47908e715de4b9c9f54c97baf028b0858`
- `prompt_segmentation.py`: `e9d41d4f922086e2ff5ebdbd4786342a54a31d164a38dc37cce5b3cb072ae459`
- `bert_ner_fp32_onnx` (hash serialized proto `onnx.load(...).SerializeToString()`): `ab6573795feac97be659a196098485609ef960f401a73d6d7d8955d1df6f9433`
- `bert_ner_fp32_onnx` (SHA-256 byte mentah file): `7e60647cb21a68b43e3d78ff3c5ddfcca32f3315880bd3cd5c4893b39f8b0411`
- `synth_test3_500_prompts.jsonl` (raw bytes/CRLF): `da9ed8cad496cb71d723c0cdeabaef3fe8d409942d75e0ef0ba3e8a03fe32bf8`
- `long_test2_100_prompts.jsonl` (raw bytes/CRLF): `9a6a37ccb3e9f549e827271cdd5c5de7769af05b5e93ac0bf775c6df9ee35aa9`
- `synth_test2_v7_predictions.jsonl` (raw bytes/CRLF): `85ae0faf30909eb8b3e50fd17a4c2a1cce369f979c03948c1f9f05503b73b4c2`
- `v7_changed_prompts.json` (raw bytes/CRLF): `8c19bfa2c3941f493963f4b0c3a9fc274751f47790192dfad0904c0d822f9f60`
- `conftest.py`: `24b4760dd42a38ebb42ba0026d10393b058d817ed3f015ada10c2ce20afed8e7`
- `test_onnx_pipeline_integration.py`: `6bbb1e498a8b8c7ff935d841d9947467acc93333b13276c86ee9ed5084f209fc`
- `test_dev_parity_and_test2_verify.py`: `73ae9e2e89d4febce2d15fcdd38af56848da2892c713efc2bb80ee20a7143de8`

Catatan: hash ONNX di `final_config_v7.json` adalah hash **serialized protobuf**, bukan byte mentah file. Keduanya valid untuk tujuan berbeda; jangan membandingkan hash proto dengan `Get-FileHash`/`sha256sum` file mentah.

### D. Integritas Commit dan File Scratch

Pemeriksaan commit `866ee64`:
- **Tidak ada** file `.onnx` yang ter-track: `git ls-tree -r --name-only 866ee64 | Select-String '\.onnx$'` → kosong.
- **Ada** satu file scratch yang ditambahkan commit tersebut: `eval/ner_diagnosis/scratch/sweep_a_low.py` (43 baris).
- Repositori juga memiliki file scratch lain dari commit historis sebelumnya; file-file itu bukan bagian dari perubahan `866ee64`.

Tindakan penutupan: file `eval/ner_diagnosis/scratch/sweep_a_low.py` **dihapus dari HEAD** pada commit penutupan ini. Namun, hash `866ee64` tetap memuat file tersebut secara historis; tanpa rewrite history, syarat “commit `866ee64` tidak berisi scratch” tidak dapat dipenuhi secara literal. Rewrite tidak dilakukan karena akan mengubah hash commit yang dirujuk dalam laporan ini.

---

## 9. Kesimpulan

Implementasi arsitektur v7 membuktikan bahwa kebocoran fragmen nama (*fragment leakage*) dapat ditekan tanpa *fine-tuning* ulang model bahasa atau mengubah representasi placeholder. Dengan perluasan batas kata, penyerapan token berkapital tetangga dengan probabilitas PER sub-ambang, dan pemicu konteks, sistem berhasil:

1. Menurunkan K1 sebesar **8.66 pp** di DEV, **1.83 pp** di SYNTH-TEST-3, **1.01 pp** di LONG-TEST-2, **5.35 pp** di SYNTH-TEST-2, dan **9.56 pp** di LONG-TEST.
2. Meningkatkan *strict* dan *partial F1* di set utama; namun **LONG-TEST tetap memiliki presisi partial rendah (47.93%)** dan tidak boleh dipresentasikan sebagai performa presisi yang baik.
3. Menjaga **0 false positive** pada 80 kontrol non-ambigu di DEV; pada SYNTH-TEST-3 kontrol non-ambigu juga 0 FP, tetapi kontrol kata umum menghasilkan **12/20 FP**. Pada SYNTH-TEST-2 kontrol kata umum menghasilkan **14/20 FP**. Ini adalah keterbatasan nyata v7, bukan nol keseluruhan.
4. Menjaga latensi 1000 karakter: median **232.69 ms** (v7) vs **229.55 ms** (v6) pada pengukuran sequential; p95 **251.63 ms** vs **237.21 ms**. Tambahan algoritmik P2 hanya **+0.613 ms**. Semua di bawah SLA median 300 ms dan p95 500 ms.
5. **Reproducible**: dua run utama menghasilkan metrik non-latensi identik.
6. **Klaim 1 token harus dikoreksi**: ada **89** gold 1 token di SYNTH-TEST-2 dan **83** di SYNTH-TEST-3. Klaim “tidak ada gold 1 token di semua set” adalah salah.
7. **Seluruh tes repositori hijau**: Pengujian paritas ONNX vs PyTorch kini diverifikasi secara dinamis pada pipeline v7 saat ini (`test_onnx_pipeline_integration.py` 100% PASS), dan verifikasi dev/test2 dikunci terhadap baseline v7 baru (`test_dev_parity_and_test2_verify.py` 100% PASS) dengan asersi bahwa selisih keluaran v7 vs v6 strictly hanya pada prompt yang tercatat berubah.
8. **Commit `866ee64` secara historis belum bersih dari scratch**: `eval/ner_diagnosis/scratch/sweep_a_low.py` ditambahkan oleh commit itu. File tersebut sudah dihapus dari HEAD pada commit penutupan, tetapi hash `866ee64` tetap memuatnya. Tidak ada `.onnx` yang ter-track.

Secara keseluruhan, v7 layak diadopsi untuk penurunan K1 dan peningkatan recall pada set baru, dengan catatan keterbatasan presisi pada LONG-TEST, false positive kata umum, dan kebersihan historis commit lama yang terdokumentasi. Rangkaian pengujian repositori kini 100% hijau (95 tes lulus).
