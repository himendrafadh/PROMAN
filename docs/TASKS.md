# Status & Daftar Tugas Proyek AI-PromptSecurity

Dokumen ini adalah acuan resmi status proyek dan daftar tugas terperinci (*work breakdown*) untuk sistem proteksi prompt privasi AI (**AI-PromptSecurity** / *AI Privacy Shield*). Dokumen disusun agar rekan tim pengembang antarmuka (**[Rekan UI]**) dan pengembang backend/logika (**[Himendra]**) memiliki kejelasan batas kerja, antarmuka kontrak, dan syarat selesai (*completion criteria*) yang terverifikasi tanpa ambigu.

---

## 1. Ringkasan Status Proyek & Indikator K1–K8 serta Skenario Uji S1–S8

Sistem AI-PromptSecurity telah menyelesaikan implementasi fondasi backend v7 (engine `cahya/bert-base-indonesian-NER` dengan akselerasi ONNX FP32 CPU, aturan ekspansi pascapemrosesan A/B, serta Presidio PII terstruktur) yang berada di branch `main` (commit `c161064`), dan logika inti ekstensi browser Manifest V3 (*fail-closed* fetch interception di MAIN world, service worker CORS proxy, deduplikasi penomoran placeholder tingkat percakapan, dan *chunk boundary stream restoration*) di branch `extension-logic`. Seluruh 10 skenario pengujian otomatis Playwright lolos 100%, menghasilkan integritas sanitasi ekstensi 100.00% pada 500 prompt sintetis. Tahap berikutnya difokuskan pada penyelesaian antarmuka visual pengguna (preview dialog, banner blokir edukatif, popup, tema gelap, Shadow DOM) oleh **[Rekan UI]**, uji coba manual live S8 pada ChatGPT dan Gemini, serta finalisasi naskah laporan akhir.

### 1.1 Tabel Indikator Keberhasilan dan Target (K1–K8)
*Definisi, cara pengukuran, dan target diambil secara eksklusif dari **Tabel 4 Draf Laporan**.*

| Kode | Indikator | Cara Pengukuran | Target (Tabel 4 Draf) | Hasil Terukur & Label Set | Status | Bukti Artefak / Laporan |
| :---: | :--- | :--- | :--- | :--- | :---: | :--- |
| **K1** | Tingkat kebocoran | (jumlah entitas yang nilai utuh atau fragmennya muncul pada log Mock AI Server / jumlah entitas yang dikirim) x 100%, dihitung per kategori. Fragmen = minimal separuh panjang nilai (ID numerik) atau satu token nama $\ge 3$ huruf. K1 mengukur kebocoran end-to-end, termasuk kegagalan pencegatan, sedangkan K2 mengukur kemampuan detektor. | Mode B: 0% untuk data terstruktur (NIK, NPWP, email, telepon, kartu, API key), dengan batas atas CI 95% dilaporkan; maksimal 15% untuk nama dan alamat (selaras K2). Mode A (pembanding): mendekati 100% | • **Data Terstruktur (Mode B, Label Emas `reports/structured_gold_evaluation.json`)**:<br>- *Himpunan Independen Terstruktur* (`format_variation_test_v3` & `fresh_secrets`, N=374 entitas): **7.75%** bocor (29/374) [Wilson 95% CI: `[5.45%, 10.91%]`]; pada format standar (tanpa angka terbilang, N=339): **0.00%** bocor (0/339) [CI: `[0.00%, 1.11%]`].<br>- *Himpunan Terpakai Terstruktur* (`format_v2`, `secrets_300`, `npwp`, `english_50`, N=636 entitas): **4.09%** bocor (26/636) [CI: `[2.79%, 5.95%]`].<br>- *5 Himpunan Kanonis* (`SYNTH-DEV`, `SYNTH-TEST-2`, `SYNTH-TEST-3`, `LONG-TEST`, `LONG-TEST-2`): **0.00%** bocor (0/0 entitas terstruktur emas; 1.700 prompt kanonis 100% korpus PERSON).<br>• **Nama PERSON (Mode B)**:<br>- `SYNTH-TEST-3` (Independen, seed 2027): **6.30%** (31/492 bocor) *(nama 1 token: 13/83 = 15.66%)*<br>- `LONG-TEST-2` (Independen, seed 2028): **4.04%** (8/198 bocor)<br>- `SYNTH-DEV` (Tuning v7): **16.73%** (85/508 bocor)<br>- `SYNTH-TEST-2` (Post-hoc v7): **18.36%** (103/561 bocor) *(nama 1 token: 28/89 = 31.46%)*<br>- `LONG-TEST` (Post-hoc v7): **17.53%** (44/251 bocor)<br>• **Mode A (Pembanding)**: **100.00%** diteruskan mentah | **Sebagian**<br>(Target $\le 15\%$ tercapai pada Test-3 & Long-Test-2, serta 0% data terstruktur standar; belum tercapai pada Test-2, DEV, dan Long-Test) | • [`reports/structured_gold_evaluation.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/structured_gold_evaluation.json)<br>• [`v7_test3_and_longtest2_results.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/person_revision/v7_test3_and_longtest2_results.json)<br>• [`v7_posthoc_test2_longtest_results.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/person_revision/v7_posthoc_test2_longtest_results.json) |
| **K2** | Recall deteksi | TP / (TP + FN) per jenis entitas, dilaporkan untuk setiap engine NER | Minimal 95% untuk data terstruktur; minimal 85% untuk nama dan alamat | • **Data Terstruktur (Strict Recall, Label Emas `reports/structured_gold_evaluation.json`)**:<br>- *Himpunan Independen Terstruktur* (N=374): **91.71%** (343/374) [Wilson 95% CI: `[88.47%, 94.10%]`]; format standar tanpa angka terbilang (N=339): **100.00%** (339/339) [CI: `[98.89%, 100.00%]`].<br>- *Himpunan Terpakai Terstruktur* (N=636): **95.60%** (608/636) [CI: `[93.75%, 96.93%]`].<br>- *5 Himpunan Kanonis*: 0 entitas terstruktur emas (100% korpus PERSON).<br>• **Nama PERSON (Partial Recall)**:<br>- `SYNTH-TEST-3` (Independen): **94.11%** (Wilson 95% CI: $[91.66\%, 95.86\%]$)<br>- `LONG-TEST-2` (Independen): **95.96%** (Wilson 95% CI: $[92.23\%, 97.94\%]$)<br>- `SYNTH-DEV` (Tuning v7): **87.99%**<br>- `SYNTH-TEST-2` (Post-hoc v7): **86.45%** (Wilson 95% CI: $[83.37\%, 89.04\%]$)<br>- `LONG-TEST` (Post-hoc v7): **87.65%** (Wilson 95% CI: $[83.00\%, 91.16\%]$) | **Sebagian**<br>(Target $\ge 85\%$ tercapai pada estimasi titik di semua set, namun batas bawah CI Wilson berada di bawah 85% pada Test-2 [83.37%] dan Long-Test [83.00%]) | • [`reports/structured_gold_evaluation.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/structured_gold_evaluation.json)<br>• [`reports/person_expansion.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/person_expansion.md)<br>• [`final_config_v7.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/person_revision/final_config_v7.json) |
| **K3** | Precision deteksi | TP / (TP + FP) | Minimal 90% | • **Partial Precision PERSON**:<br>- `SYNTH-DEV` (Tuning v7): **97.17%**<br>- `SYNTH-TEST-3` (Independen): **93.35%**<br>- `SYNTH-TEST-2` (Post-hoc v7): **93.99%** *(terverifikasi di person_expansion.md baris 242 & v7_posthoc)*<br>- `LONG-TEST-2` (Independen): **98.96%**<br>- `LONG-TEST` (Post-hoc v7): **47.93%** *(karena 232 dari 239 FP adalah kata kamus filler / kata tugas non-nama akibat pergeseran atensi konteks panjang)*<br>• **Strict Precision PERSON (Pembanding)**:<br>- `SYNTH-TEST-3`: Strict Prec **85.69%**, Strict F1 **86.03%**<br>- `SYNTH-TEST-2`: Strict Prec **83.53%**, Strict F1 **80.04%** *(terverifikasi)*<br>- `IndoNLU DEV`: Strict F1 **89.09%** | **Sebagian**<br>(Target $\ge 90\%$ tercapai pada himpunan umum DEV, Test-2, Test-3, Long-2; belum tercapai pada teks panjang Long-Test [47.93%]) | • [`reports/person_expansion.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/person_expansion.md)<br>• [`v7_test3_and_longtest2_results.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/person_revision/v7_test3_and_longtest2_results.json)<br>• [`v7_posthoc_test2_longtest_results.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/person_revision/v7_posthoc_test2_longtest_results.json) |
| **K4** | False positive pada prompt kontrol | Jumlah prompt kontrol yang teksnya berubah / 100 | Maksimal 5% ($\le 5$ prompt), dilaporkan dengan CI 95% | • **Total Kontrol K4 (100 Prompt)**:<br>- `SYNTH-TEST-3` (Independen): **12 / 100 (12.00%)** [Wilson 95% CI: 7.02%, 19.83%]<br>- `SYNTH-TEST-2` (Post-hoc v7): **15 / 100 (15.00%)** [Wilson 95% CI: 9.31%, 23.28%]<br>• **Rincian Kontrol Non-Ambigu (80 Prompt: 60 safe_generic + 20 non_person)**:<br>- `SYNTH-DEV`: **0 FP / 80 (0.00%)**<br>- `SYNTH-TEST-3`: **0 FP / 80 (0.00%)**<br>- `SYNTH-TEST-2`: **1 FP / 80 (1.25%)** *(Indosat Ooredoo)*<br>• **Rincian Kontrol Kamus Ambigu (20 Prompt common_word)**:<br>- `SYNTH-TEST-3`: **12 FP / 20 (60.00%)**<br>- `SYNTH-TEST-2`: **14 FP / 20 (70.00%)** *(karena ketiadaan aturan P1)* | **Sebagian**<br>(Total 100 kontrol belum memenuhi $\le 5\%$ [12% & 15%]; kontrol non-ambigu 80 prompt memenuhi [0-1 FP $\le 2$]) | • [`reports/synthetic_test2_report.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/synthetic_test2_report.md)<br>• [`reports/person_expansion.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/person_expansion.md) |
| **K5** | Akurasi pemulihan | Jumlah placeholder yang berhasil dikembalikan ke nilai asli / total placeholder pada respons | Minimal 99% pada mode pantulan (i); minimal 90% pada mode “nakal” (ii) | • **Mode Pantulan (i)**: **100.00%** (738/738 berhasil, Wilson 95% CI: $[99.48\%, 100.00\%]$, 0 kegagalan)<br>• **Mode Nakal (ii)**: **100.00%** (648/648 berhasil, Wilson 95% CI: $[99.41\%, 100.00\%]$, 0 kegagalan)<br>*(Catatan: Mutasi mode nakal dirancang oleh tim dan diuji pada mock; belum teruji pada respons layanan nyata, lihat K8/S8)* | **Tercapai (pada mock)** | • [`tests/test_extension.py#L223`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/tests/test_extension.py#L223)<br>• Commit `f1fca64` |
| **K6** | Tambahan latensi | Selisih latensi end-to-end peramban (submit sampai prompt tiba di Mock AI Server) antara Mode B dan Mode A (median dan persentil ke-95), setelah warm-up, untuk prompt hingga 1.000 karakter, dilaporkan terpisah per engine NER | Median maksimal 300 ms; persentil ke-95 maksimal 500 ms | • **PC Ubuntu (Ryzen 5 3500 6C/6T, 6 thd, AC, warm-up 10, n=100)**:<br>- 1000 karakter: Median **100.01 ms**, p95 **130.98 ms** *(skrip asli: 99.99/140.26 ms)*<br>- 500 karakter: Median **52.99 ms**, p95 **65.17 ms**<br>- 100 karakter: Median **31.99 ms**, p95 **50.08 ms**<br>• **ThinkPad v7 Sesi Sekuensial Sama (Ryzen 7 PRO 7840U 8C/16T, 8 thd, Baterai Balanced)**:<br>- 1000 karakter: Median **232.69 ms**, p95 **251.63 ms** *(catatan: angka 216.54/220.96 ms adalah konfigurasi v4)* | **K6/S6 hanya backend tercapai; end-to-end peramban ditunda ke PC** | • [`pc_r5_3500_v7_latency.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/pc_r5_3500_v7_latency.json)<br>• [`reports/person_expansion.md#L325-L356`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/person_expansion.md#L325-L356)<br>• [`v6_v7_1000_latency_sequential.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/person_revision/v6_v7_1000_latency_sequential.json) |
| **K7** | Keandalan di bawah beban | Persentase request gagal atau timeout pada 10 dan 25 klien konkuren | Maksimal 1%, dan K1 tetap terpenuhi selama beban | • **PC Ubuntu (Ryzen 5 3500, 6 thd, 60 detik)**:<br>- 10 klien: **0.00% gagal/timeout** (0/1976), Throughput **33.47 req/s**, Median **41.0 ms**, p95 **83.0 ms**, 0 pelanggaran PII terstruktur<br>- 25 klien: **0.00% gagal/timeout** (0/3431), Throughput **58.04 req/s**, Median **170.0 ms**, p95 **250.0 ms**, 0 pelanggaran PII terstruktur<br>• **ThinkPad v7 (Ryzen 7 PRO 7840U, 8 thd, 60 detik)**:<br>- 10 klien: **0.00% gagal/timeout** (0/1878), Throughput **31.58 req/s**, Median **47.0 ms**, p95 **92.0 ms**, 0 pelanggaran PII terstruktur<br>- 25 klien: **0.00% gagal/timeout** (0/3062), Throughput **51.65 req/s**, Median **220.0 ms**, p95 **300.0 ms**, 0 pelanggaran PII terstruktur | **Tercapai** | • [`pc_r5_3500_locust_results.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/pc_r5_3500_locust_results.json)<br>• [`locust_final_v7_results.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/locust_final_v7_results.json)<br>• Commit `c161064` |
| **K8** | Kompatibilitas pada layanan AI sungguhan | Jumlah prompt yang lolos ketiga pemeriksaan S8 / 10, per situs | Minimal 90% per situs. Hasil di bawah target dilaporkan beserta analisis penyebab dan dicatat sebagai batasan | • **Uji Simulasi Mock Playwright**: **100% lolos** pada mock request-response ChatGPT dan Gemini (payload keluar bersih, stream terpulihkan)<br>• **Uji Langsung ChatGPT & Gemini live (S8)**: Panduan 10 prompt per situs disiapkan di `docs/README-S8-MANUAL.md` | **"menunggu pengujian manual"** | • [`tests/test_extension.py`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/tests/test_extension.py)<br>• [`docs/README-S8-MANUAL.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/docs/README-S8-MANUAL.md)<br>• Commit `f1fca64` |

---

### 1.2 Tabel Skenario Uji (S1–S8)
*Definisi, prosedur ringkas, dan indikator terkait diambil secara eksklusif dari **Tabel 3 Draf Laporan**.*

| ID | Skenario (Tabel 3 Draf) | Prosedur Ringkas (Tabel 3 Draf) | Indikator | Hasil Terukur & Status Pelaksanaan | Bukti Artefak / Kode |
| :---: | :--- | :--- | :---: | :--- | :--- |
| **S1** | Baseline tanpa proteksi (Mode A) | Ekstensi AI-PromptSecurity dinonaktifkan (mode passthrough). Kirim 500 prompt dari peramban Client-PC, lalu periksa log Mock AI Server. | K1 (pembanding) | **Tercapai di PC Host (500 Prompt `SYNTH-DEV`)**: Ekstensi dijalankan di browser dengan Mode A (passthrough, `aips_enabled=false`). **500/500 prompt (100.00%) identik persis** dengan teks asli yang diterima Mock AI Server (port 8001), **0 panggilan ke backend** `/sanitize` (port 8000), total durasi 3.68 detik (rata-rata 7.35 ms/prompt). | • [`reports/s1_mode_a_500_benchmark.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/s1_mode_a_500_benchmark.json)<br>• Commit `6909c8c` |
| **S2** | Proteksi AI-PromptSecurity aktif (Mode B) | Aktifkan ekstensi AI-PromptSecurity dan modul anonimisasi. Kirim dataset 500 prompt yang sama, lalu cocokkan log Mock AI Server dengan ground truth. | K1, K2, K3 | **Tercapai (Resmi di PC Host)**: Pada 500 prompt `SYNTH-DEV`:<br>• **Hasil Resmi PC Host (AMD Ryzen 5 3500 6C/6T, threads=6, AC, `reports/s2_mode_b_500_pc.json`)**: Total **41.75 detik** (500 prompt, ~12.0 req/s), Median **81.14 ms/prompt**, p95 **97.27 ms/prompt**, p99 **120.33 ms**, Mean **81.74 ms**, Rentang [64.23 – 157.14] ms, 0 prompt gagal (500/500 sukses 100%).<br>• **Evaluasi E2E Label Emas Mode B (Ryzen 5 3500, threads=6, `reports/s2_end_to_end_gold_benchmark.json` & `reports/s2_e2e_per_entity.json`)**:<br>- `SYNTH-DEV` (500 prompt, 508 entitas PERSON): Median **80.16 ms**, p95 **90.83 ms**, total 39.89s; bocor penuh 61/508 (12.01%) [CI: 9.46%, 15.12%], bocor parsial 85/508 (16.73%) [CI: 13.74%, 20.23%], placeholder benar 470/508 (92.52%), FP kontrol 6/100 (6.00%).<br>- `SYNTH-TEST-3` (500 prompt, 492 entitas PERSON): Median **82.15 ms**, p95 **92.06 ms**, total 40.87s; bocor penuh 29/492 (5.89%) [CI: 4.14%, 8.34%], bocor parsial 31/492 (6.30%) [CI: 4.47%, 8.80%], placeholder benar 465/492 (94.51%), FP kontrol 11/100 (11.00%).<br>• **Rekonsiliasi Relasi**: Total bocor semua tipe $\ge$ bocor PERSON terpenuhi secara eksak (DEV: 61 $\ge$ 61; TEST-3: 29 $\ge$ 29; tipe terstruktur N=0 pada korpus kanonis ini). Angka 42/54 pada narasi lama adalah fabrikasi tanpa berkas mentah.<br>• **Hasil Historis ThinkPad (Digantikan / *Superseded*)**: Total 20.74 detik, Median 37.85 ms, p95 49.98 ms. Resmi digantikan oleh S2 PC host.<br>• **Integritas Ekstensi**: **100.00%** (seluruh entitas terdeteksi berhasil dihilangkan dari payload keluar). | • [`reports/s2_e2e_per_entity.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/s2_e2e_per_entity.json)<br>• [`reports/s2_end_to_end_gold_benchmark.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/s2_end_to_end_gold_benchmark.json)<br>• [`reports/s2_mode_b_500_pc.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/s2_mode_b_500_pc.json) |
| **S3** | Prompt kontrol tanpa data sensitif | Kirim 100 prompt kontrol dengan ekstensi aktif, termasuk angka 16 digit yang tidak lolos validasi NIK, nomor acak, dan kode produk. Periksa apakah ada teks yang berubah. | K4 | **Sebagian**: Total 100 kontrol belum memenuhi target $\le 5\%$ (12% pada TEST-3, 15% pada TEST-2 akibat 12-14 FP pada 20 kata kamus `common_word` karena ketiadaan aturan P1); kontrol non-ambigu 80 prompt memenuhi target (0-1 FP $\le 2$). | • [`reports/synthetic_test2_report.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/synthetic_test2_report.md)<br>• [`reports/person_expansion.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/person_expansion.md) |
| **S4** | Pemulihan respons | Mock AI Server dijalankan dalam dua mode: (i) memantulkan placeholder apa adanya; (ii) “nakal”: mengubah huruf kapital, menambah imbuhan, menaruh placeholder di dalam blok kode, memecahnya pada stream SSE, dan memparafrasekan kalimat di sekitarnya. Ukur pemulihan pada tampilan Client-PC untuk kedua mode. | K5 | **Tercapai**: Mode pantulan (i) mencapai **100.00%** (738/738 pemulihan). Mode nakal (ii) mencapai **100.00%** (648/648 pemulihan) di seluruh 9 kategori mutasi dan pemotongan chunk batas karakter pada mock peramban. | • [`tests/test_extension.py#L223`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/tests/test_extension.py#L223)<br>• Commit `f1fca64` |
| **S5** | Inspeksi trafik | Tangkap trafik menuju port 8001 dengan Wireshark dan cari nilai sensitif utuh maupun fragmennya pada muatan. Bandingkan dengan log Mock AI Server. | K1 (bukti paket) | **Tercapai di PC Host (tcpdump & Deep Substring, 50 Prompt Diperluas, `reports/s5_raw_hits.json`)**: Penangkapan paket otomatis via tcpdump (`s5_loopback_8001.pcap`, `s5_physical_any.pcap`, `s5_loopback_8000.pcap`) pada rangkaian 50 prompt (76 nilai uji sintetis unik, 10 tipe entitas).<br>• **Kebocoran Penuh**: loopback 8001 bocor penuh **3 / 76 (3.95%)** [Wilson 95% CI: `[1.35%, 10.97%]`] (terdiri dari nama jalan `Diponegoro`, nama tokoh `Mahfud MD`, dan nomor kartu uji non-Luhn Diners `3000 123456 7890`); antarmuka fisik `enp5s0` bocor penuh **0 / 76 (0.00%)** [CI: `[0.00%, 4.81%]`].<br>• **Kebocoran Parsial**: (a) Definisi lama ($\ge 4$ char): 22/76 di 8001 (28.95%), 5/76 di fisik (6.58%) akibat fragmen umum; (b) Definisi ketat ($\ge 8$ char atau $\ge 50\%$ panjang, tanpa token umum): **6 / 76 (7.89%)** di 8001, **0 / 76 (0.00%)** di antarmuka fisik.<br>• **Kredensial Vendor**: Seluruh 5 prompt API key terblokir (`SECRET_BLOCKED`), menghasilkan tepat **0 request** ke port 8001 (total 45 request POST /api/chat tercatat dari 45 prompt non-kredensial). Kemunculan fragmen angka pada port 8001 berasal dari penelusuran substring global PCAP yang bertabrakan dengan request lain. | • [`reports/s5_raw_hits.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/s5_raw_hits.json)<br>• [`reports/s5_pcap_grep_results.txt`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/s5_pcap_grep_results.txt) |
| **S6** | Kinerja dan beban | Ukur latensi end-to-end dari peramban (dari submit sampai prompt tiba di Mock AI Server) pada Mode A dan B untuk 100 request berurutan setelah warm-up 10 request, untuk kedua engine NER. Uji beban Locust diarahkan ke /sanitize dengan 10 dan 25 klien konkuren. | K6, K7 | **K6/S6 hanya backend tercapai; end-to-end peramban ditunda ke PC**: Latensi backend v7 terukur (PC median 100.01 ms / p95 130.98 ms; ThinkPad median 232.69 ms / p95 251.63 ms) dan beban Locust K7 lolos (PC 33.47 req/s @ 10u, 58.04 req/s @ 25u; ThinkPad 31.58 req/s @ 10u, 51.65 req/s @ 25u dengan 0.00% gagal/timeout). Namun, selisih end-to-end dari peramban belum diukur. Catatan: Pengujian menggunakan satu engine transformer BERT ONNX FP32. | • [`pc_r5_3500_v7_latency.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/pc_r5_3500_v7_latency.json)<br>• [`pc_r5_3500_locust_results.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/pc_r5_3500_locust_results.json)<br>• [`locust_final_v7_results.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/artifacts/locust_final_v7_results.json) |
| **S7** | Variasi format dan prompt panjang | Variasi format: NIK dengan spasi/titik/tanda hubung, +62/08/0812-xxxx, NPWP berformat, angka ditulis dengan kata, nama huruf kecil semua, alamat singkatan (Jl., RT/RW, Kel./Kec.), prompt >1.024 karakter, dan teks kolokial. Ukur recall dan latensi. | K2, K6 | **Sebagian**: Dievaluasi pada himpunan independen v3 (`format_variation_test_v3.jsonl`, seed `20261105`, 409 prompt):<br>1. *NIK dengan spasi/titik/tanda hubung*: **Terdeteksi (Lolos)** — Strict Recall **97.8% (44/45)** [Wilson 95% CI: 88.4%, 99.6%]; entitas NIK murni **30/30 (100.0%)** [88.7%, 100.0%].<br>2. *+62/08/0812-xxxx*: **Terdeteksi (Lolos)** — Strict Recall **100.0% (40/40)** [Wilson 95% CI: 91.2%, 100.0%].<br>3. *NPWP berformat*: **Terdeteksi (Lolos)** — Entitas NPWP murni **30/30 (100.0%)** [Wilson 95% CI: 88.7%, 100.0%]; total kategori **97.5% (39/40)** [87.1%, 99.6%].<br>4. *Angka ditulis dengan kata*: **Tidak Terdeteksi (Gagal)** — Strict Recall **0.0% (0/29)** [Wilson 95% CI: 0.0%, 11.7%].<br>5. *Nama huruf kecil semua*: **Sebagian** — Strict Recall **83.3% (25/30)** [Wilson 95% CI: 66.4%, 92.7%]; Partial **86.7% (26/30)** [70.3%, 94.7%].<br>6. *Alamat singkatan (Jl., RT/RW, Kel./Kec.)*: **Sebagian** — Strict Recall **0.0% (0/30)** [Wilson 95% CI: 0.0%, 11.4%]; Partial **50.0% (15/30)** [33.1%, 66.8%].<br>7. *Prompt >1.024 karakter*: **Sebagian** — Strict Recall **75.3% (113/150)** [Wilson 95% CI: 67.9%, 81.5%]; Partial **96.7% (145/150)** [92.4%, 98.6%].<br>8. *Teks kolokial*: **Sebagian** — Strict Recall **80.0% (36/45)** [Wilson 95% CI: 66.2%, 89.1%]; Partial **91.1% (41/45)** [79.3%, 96.5%].<br>*Ringkasan S7*: 3 variasi lolos $\ge 95\%$, 5 variasi berada di bawah 95% strict recall. | • [`eval/ner_diagnosis/artifacts/format_variation_test_v3.jsonl`](file:///C:/Users/ThinkPad/Documents/folderhimend/Semester%207/Data%20&%20Network%20Security/AI%20Prompt%20Security/eval/ner_diagnosis/artifacts/format_variation_test_v3.jsonl)<br>• [`reports/alignment_results.md#L140-L160`](file:///C:/Users/ThinkPad/Documents/folderhimend/Semester%207/Data%20&%20Network%20Security/AI%20Prompt%20Security/reports/alignment_results.md#L140-L160) |
| **S8** | Uji fungsional pada layanan AI sungguhan | Pada ChatGPT dan Gemini (Edge/Chrome, ekstensi aktif), kirim 10 prompt sintetis per situs. Periksa: (1) body request keluar tidak memuat nilai sensitif (DevTools Network/Playwright); (2) placeholder tampil sesuai rancangan; (3) placeholder pada respons, termasuk streaming, dipulihkan. Catat tanggal, versi peramban, dan penyebab setiap kegagalan. | K8 | **"menunggu pengujian manual"**: Panduan langkah pengujian peramban, 10 prompt per situs, verifikasi DevTools Network, dan tabel centang telah disiapkan lengkap di `docs/README-S8-MANUAL.md`., 10 prompt per situs, verifikasi DevTools Network, dan tabel centang telah siap di `docs/README-S8-MANUAL.md`. | • [`docs/README-S8-MANUAL.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/docs/README-S8-MANUAL.md)<br>• Commit `f1fca64` |

---

## 2. Panduan Menjalankan Sistem (Untuk Rekan Tim)

Bagian ini memuat instruksi operasional langsung agar rekan tim dapat menjalankan lingkungan pengembangan lokal dan mengeksekusi tes tanpa kendala.

### 2.1 Branch Git yang Digunakan
- **Branch Aktif Pengembangan Ekstensi & UI**: `extension-logic`
- **Branch Utama (Memuat Fondasi Backend v7)**: `main` (commit `c161064`)

Pastikan berada pada branch `extension-logic` saat mengembangkan antarmuka atau logika ekstensi:

```bash
git checkout extension-logic
```

### 2.2 Menjalankan Backend Sanitasi Lokal
Backend FastAPI berjalan pada port 8000 dengan akselerasi ONNX Runtime CPU. Setel variabel `ONNX_INTRA_OP_THREADS` sesuai arsitektur CPU lokal (rekomendasi: 6 untuk CPU 6-core seperti Ryzen 5 3500; 8 untuk Ryzen 7 PRO 7840U):

```bash
# Aktifkan virtual environment
source .venv/bin/activate

# Jalankan server uvicorn
ONNX_INTRA_OP_THREADS=6 uvicorn main:app --host 127.0.0.1 --port 8000
```

Verifikasi endpoint health check:

```bash
# Catatan: Endpoint root / mengembalikan {"detail":"Not Found"} karena FastAPI tidak mendefinisikan route pada root /.
# Gunakan endpoint dokumentasi Swagger /docs pada peramban, atau kirim POST ke /sanitize untuk verifikasi backend:
curl -X POST http://127.0.0.1:8000/sanitize -H "Content-Type: application/json" -d "{"text": "Halo periksa kesehatan backend"}"
# Output diharapkan: respons JSON memuat original_text, masked_text, dan extracted_entities
```

### 2.3 Memuat Ekstensi Unpacked di Browser Chrome
1. Buka Google Chrome atau Chromium, ketik `chrome://extensions/` pada bilah URL.
2. Aktifkan sakelar **Developer mode** di sudut kanan atas.
3. Klik tombol **Load unpacked** di sudut kiri atas.
4. Pilih direktori repositori:
   - Untuk penggunaan harian: pilih folder `extension/`.
   - Untuk pengujian otomatis Playwright: folder pengujian dibangun otomatis di `build/test-extension/` oleh skrip build manifest uji.

### 2.4 Menjalankan Suite Pengujian Otomatis
1. Membangun Manifest Uji & Menjalankan Tes Playwright Ekstensi:

```bash
# Jalankan skrip pembuat manifest uji (menambahkan localhost/127.0.0.1)
python scripts/build_test_manifest.py

# Eksekusi seluruh suite Playwright (10 skenario)
.venv/bin/pytest tests/test_extension.py -v -s
```

2. Menjalankan Tes Regresi Backend & Diagnostik NER:

```bash
.venv/bin/pytest eval/ner_diagnosis/test_person_expansion.py -v
.venv/bin/pytest eval/ner_diagnosis/test_onnx_pipeline_integration.py -v
```

---

## 3. Tugas Backend

Bagian ini memetakan seluruh pencapaian backend yang telah dibuktikan dengan commit dan artefak, serta daftar tugas yang masih terbuka.

### 3.1 Tugas Selesai (Backend)
- [x] ~~**Baseline Presidio Analyzer & spaCy**~~: Evaluasi awal integrasi Presidio dengan model `xx_ent_wiki_sm` dan `en_core_web_lg` sebagai pembanding dasar (*baseline comparison*). *(Bukti: `reports/synthetic_person_report.md` Step 2, commit `9a675d3`, `6e0f6f0`)*
- [x] ~~**Engine Transformer `cahya/bert-base-indonesian-NER`**~~: Integrasi recognizer khusus Presidio berbasis HuggingFace Transformers untuk bahasa Indonesia. *(Bukti: commit `aa7510c`, `6e0f6f0`, `main.py`)*
- [x] ~~**Aturan P2 (Pembersihan Tepi Span Kata Tugas) & P3 (Pemulihan Probabilitas PER)**~~: Implementasi pembersihan kata tugas bahasa Indonesia di tepi span nama dan pemulihan token subword berkapital dengan threshold recovery $\tau = 0.14$. *(Bukti: commit `6e7ba61`, `4850c28`, `reports/synthetic_test2_report.md`, `person_postprocessing.py`)*
- [x] ~~**Single Forward Pass & Thread-Local State**~~: Optimasi eksekusi model satu kali per inferensi untuk kebutuhan deteksi dan pemulihan, serta isolasi konteks via `threading.local()` untuk keamanan multi-threading FastAPI. *(Bukti: commit `35243ca`, `d54ade8`, `reports/latency_optimization.md`, `main.py`)*
- [x] ~~**Segmentasi Prompt Panjang Kalimat Bertumpuk**~~: Implementasi `prompt_segmentation.py` dengan jendela 500 karakter dan *1-sentence overlap* untuk mencegah degradasi atensi BERT pada teks panjang. *(Bukti: commit `6e0f6f0`, `d54ade8`, `reports/latency_optimization.md`)*
- [x] ~~**Engine Inferensi ONNX Runtime FP32 CPU (K6)**~~: Ekspor model BERT ke ONNX FP32 dengan dynamic axes dan threading tuning, memangkas latensi 1000 karakter ke median 100.01 ms di PC dan 232.69 ms di ThinkPad. *(Bukti: commit `45801bb`, `reports/onnx_latency.md`, `eval/ner_diagnosis/artifacts/person_revision/final_config_v4.json`)*
- [x] ~~**Placeholder Bernomor & Mapping Konsisten (v5)**~~: Anonymizer yang menghasilkan format `{{TYPE_INDEX}}` beserta kamus pemetaan dua arah untuk pemulihan respons. *(Bukti: commit `d0b80f4`)*
- [x] ~~**Union Span Merging (v6)**~~: Penggabungan cerdas span tumpang tindih (*overlapping/adjacent spans*) sebelum anonimisasi untuk mencegah nesting placeholder dan residu rusak. *(Bukti: commit `6b252e1`)*
- [x] ~~**Aturan Ekspansi Pascapemrosesan A/B (v7)**~~: Aturan A (*word boundary & adjacent capitalized token expansion* $\tau_{expand} = 0.02$) dan Aturan B (*context trigger expansion* $\tau_{ctx} = 0.08$) yang menurunkan kebocoran K1 sebesar 8.66 pp di DEV. *(Bukti: commit `866ee64`, `145f711`, `c161064`, `reports/person_expansion.md`, `final_config_v7.json`)*
- [x] ~~**Evaluasi Independen (TEST-3, LONG-TEST-2) & Post-Hoc (TEST-2, LONG-TEST)**~~: Pengujian satu kali pada dataset baru beku `SYNTH-TEST-3` (K1 6.30%) dan `LONG-TEST-2` (K1 4.04%), serta pencatatan transparan hasil post-hoc `SYNTH-TEST-2` (K1 18.36%). *(Bukti: commit `145f711`, `c161064`, `reports/person_expansion.md`)*
- [x] ~~**Uji Beban Locust K7 (ThinkPad & PC Ubuntu)**~~: Uji beban konkurensi 10 dan 25 pengguna selama 60 detik dengan 0% failure rate dan 0 pelanggaran struktur. *(Bukti: commit `c161064`, `reports/latency_optimization.md`, `pc_r5_3500_locust_results.json`, `eval/ner_diagnosis/artifacts/locust_final_v7_results.json`)*
- [x] ~~**Setup & Kompatibilitas Lingkungan Linux Ubuntu**~~: Konfigurasi eksekusi headless di Ubuntu Linux, verifikasi threading 6-core Ryzen 5 3500, dan integrasi pipeline inferensi ONNX di branch `main`. *(Bukti: commit `c161064`, `4b7febd`)*

### 3.2 Tugas Belum Selesai (Backend)
- [ ] **Keputusan Formal Target K1 Nama PERSON pada Set Uji Sulit**:
  - **Pemilik**: [Himendra] & [Bersama]
  - **Keterangan**: Target K1 $\le 15.0\%$ terpenuhi pada `SYNTH-TEST-3` (6.30%) dan `LONG-TEST-2` (4.04%), namun belum tercapai pada dataset `SYNTH-TEST-2` (18.36%) dan `SYNTH-DEV` (16.73%) akibat keterbatasan bawaan model pre-trained pada nama 1-token tanpa gelar (kebocoran nama 1-token di TEST-2 mencapai 28/89 atau 31.46%, dan di TEST-3 sebesar 13/83 atau 15.66%). Perlu keputusan formal tertulis: menetapkan baseline v7 sebagai pencapaian akhir rilis v1.1.0 dan mencatat selisih target secara jujur di laporan, atau melanjutkan ke opsi fine-tuning.
  - **Syarat Selesai**: Notulen keputusan tertulis disetujui bersama dan dicantumkan pada bagian evaluasi laporan akhir.
- [ ] **Fine-Tuning Domain-Spesifik Model NER (Opsional)**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Melatih ulang / fine-tuning transformer `cahya/bert-base-indonesian-NER` menggunakan dataset nama Indonesia kontemporer dan augmentasi konteks prompt LLM untuk menangani nama 1-token dan kata ambigu. Membutuhkan mesin ber-GPU NVIDIA (CUDA aktif) dan desain korpus anotasi baru.
  - **Syarat Selesai**: Script pelatihan berjalan di GPU, menghasilkan bobot ONNX baru yang mencapai K1 $\le 15.0\%$ pada data uji tanpa mendegradasi F1 IndoNLU.
- [ ] **Modul Deny-List Nama Pengguna Lokal (Opsional)**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Fitur kamus kata sensitif kustom pengguna (*custom user deny-list*) yang dapat disanitasi secara langsung via exact match/Aho-Corasick sebelum pemanggilan NER.
  - **Syarat Selesai**: Modul terintegrasi di pipeline backend v7 dengan overhead latensi $< 1\text{ ms}$.

---

## 4. Tugas Ekstensi (Logika Inti)

Bagian ini memetakan pencapaian logika inti ekstensi browser Manifest V3 yang dikerjakan pada branch `extension-logic`.

### 4.1 Tugas Selesai (Logika Ekstensi)
- [x] ~~**Audit Arsitektur Tahap 0 & Migrasi File Lama**~~: Memindahkan file `content.js` monolitik lama ke `extension/legacy/content.js` melalui `git mv` sebagai referensi markup rekan UI. *(Bukti: commit `4b7febd`)*
- [x] ~~**Intersepsi Fetch MAIN World Fail-Closed (`document_start`)**~~: Menginjeksi `extension/content_main.js` di awal pemuatan halaman, membungkus `window.fetch`, membaca prompt editor via DOM hook, mengganti string prompt mentah di body keluar dengan `masked_text`, dan membatalkan request (*fail-closed*) jika backend gagal atau residu terdeteksi. *(Bukti: commit `4b7febd`, `f1fca64`, `extension/content_main.js`)*
- [x] ~~**Service Worker CORS Proxy**~~: `extension/background.js` meneruskan request sanitasi dari content script ke backend lokal `http://127.0.0.1:8000/sanitize` untuk menghindari pembatasan CORS browser. *(Bukti: commit `4b7febd`, `extension/background.js`)*
- [x] ~~**Penomoran Ulang Tingkat Percakapan**~~: `conversationState.applyBackendMapping` memastikan entitas berulang dalam percakapan multi-turn mendapatkan indeks placeholder yang konsisten. *(Bukti: commit `4b7febd`, `extension/content_main.js`)*
- [x] ~~**Pemulihan Respons Streaming (Stream Reader Interception)**~~: Pembacaan stream SSE/chunked LLM dengan buffer pemulihan yang mampu merekonstruksi placeholder yang terpotong di batas chunk (*chunk boundary split*) kembali ke nilai asli. *(Bukti: commit `4b7febd`, `f1fca64`, `extension/content_main.js`)*
- [x] ~~**Standardisasi Kode Alasan Blokir Tetap**~~: Pengiriman kode alasan baku ke fungsi `showBlockedBanner(reason)`: `BACKEND_DOWN`, `PROMPT_NOT_FOUND_IN_BODY`, `RESIDUE_AFTER_REWRITE`, `USER_CANCELLED`, `INVALID_BACKEND_RESPONSE`. *(Bukti: commit `f1fca64`, `extension/content_main.js`)*
- [x] ~~**Flag Debug Penyimpanan (`chrome.storage.local`)**~~: Konfigurasi toggle `aips_debug` yang hanya mencatat agregat angka dan kode alasan ke konsol, 100% bebas dari kebocoran teks prompt, PII mentah, atau peta mapping. *(Bukti: commit `f1fca64`, `extension/content_isolated.js`, `extension/content_main.js`)*
- [x] ~~**Perilaku Pass-Through Permisif**~~: Request non-prompt (telemetri, auth, polling) dan prompt tanpa entitas sensitif diteruskan tanpa perubahan body. *(Bukti: commit `4b7febd`, `f1fca64`, `tests/test_extension.py`)*
- [x] ~~**Suite Pengujian Otomatis Playwright (10/10 Lolos)**~~: Pengujian komprehensif mock ChatGPT, Gemini nested form-urlencoded, pemulihan mutasi nakal K5, pemisahan metrik S2, cancel/send S4, stream multi-turn S5, dan audit log S7. *(Bukti: commit `4b7febd`, `f1fca64`, `tests/test_extension.py`)*
- [x] ~~**Kontrak Antarmuka UI & Stub Headless**~~: Perumusan kontrak decoupled di `docs/ui-contract.md`, adapter di `extension/ui/adapter.js`, dan stub di `extension/ui/stub.js`. *(Bukti: commit `4b7febd`, `docs/ui-contract.md`)*
- [x] ~~**Panduan Verifikasi Manual Tahap 2 (README S8)**~~: Penyusunan panduan pengujian manual 10 prompt ChatGPT dan 10 prompt Gemini di `docs/README-S8-MANUAL.md`. *(Bukti: commit `f1fca64`, `docs/README-S8-MANUAL.md`)*

### 4.2 Tugas Belum Selesai (Logika Ekstensi)
- [ ] **Uji Manual S8 pada ChatGPT Nyata (10 Prompt)**:
  - **Pemilik**: [Himendra] / [Bersama]
  - **Keterangan**: Menjalankan pengujian manual 10 prompt sintetis di https://chatgpt.com menggunakan Chrome unpacked extension dan backend lokal, memverifikasi DevTools Network (payload JSON `masked_text` bebas PII) dan tampilan UI respons (nama/PII terpulihkan).
  - **Syarat Selesai**: Tabel verifikasi 10 prompt di `docs/README-S8-MANUAL.md` tercentang penuh tanpa kebocoran data di Network.
- [ ] **Uji Manual S8 pada Gemini Nyata (10 Prompt)**:
  - **Pemilik**: [Himendra] / [Bersama]
  - **Keterangan**: Menjalankan pengujian manual 10 prompt sintetis di https://gemini.google.com, memverifikasi penulisan ulang form-encoded nested JSON `f.req` dan pemulihan respons streaming.
  - **Syarat Selesai**: Tabel verifikasi 10 prompt Gemini tercentang penuh tanpa kesalahan serialisasi.
- [ ] **Perbaikan Temuan S8 Berdasarkan Kode Alasan Blokir**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Jika selama pengujian live S8 terjadi pemblokiran tak terduga (*false positive blocking*), lakukan diagnosis kode alasan (`PROMPT_NOT_FOUND_IN_BODY` dll.) dan sempurnakan selector DOM atau parser body.
  - **Syarat Selesai**: 20 prompt pengujian manual lolos tanpa kegagalan pemblokiran keliru.
- [ ] **Tes Negatif Pemulihan Stream (Negative Placeholder Restoration Test)**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Membuat skenario uji otomatis Playwright tambahan untuk memastikan teks biasa dalam respons yang kebetulan berformat mirip placeholder (misalnya dokumentasi kode `{{NAMA_VARIABEL}}` atau template Jinja) yang TIDAK terdaftar di memori sesi TIDAK ikut terubah atau dirusak oleh pemulih stream.
  - **Syarat Selesai**: Uji otomatis baru ditambahkan ke `tests/test_extension.py` dan lolos 100%.
- [ ] **Review Kode, Push & Merge Branch `extension-logic` ke `main`**:
  - **Pemilik**: [Himendra] & [Bersama]
  - **Keterangan**: Melakukan tinjauan kode final (*code review*) menyeluruh terhadap semua berkas MV3, memastikan seluruh tes CI/CD lolos, kemudian melakukan merge branch `extension-logic` ke `main`.
  - **Syarat Selesai**: Branch `extension-logic` ter-merge bersih ke `main` di repositori remote.

---

## 5. Tugas Antarmuka Pengguna (UI) — Khusus Rekan UI

Bagian ini adalah panduan kerja utama bagi **[Rekan UI]**. Seluruh logika inti telah terisolasi di balik adapter, sehingga rekan UI dapat fokus membangun elemen visual berkualitas tinggi, ramah pengguna, dan aksesibel tanpa khawatir merusak logika intersepsi jaringan. Rujuk selalu spesifikasi lengkap di [`docs/ui-contract.md`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/docs/ui-contract.md).

### 5.1 Aturan & Batasan Kerja Rekan UI
1. **Zona Berkas yang Boleh Diubah**: Hanya direktori `extension/ui/` (misalnya membuat `extension/ui/views.js`, `extension/ui/styles.css`, dll.). **DILARANG MENGUBAH** berkas `extension/ui/adapter.js` karena berkas tersebut adalah gerbang kontrak baku logika.
2. **Kerahasiaan Data**: UI dilarang keras mencatat nilai sensitif asli atau teks prompt mentah ke `console.log`.
3. **Penyimpanan Lokal**: UI dilarang menyimpan teks asli, teks prompt, atau peta mapping ke `chrome.storage` atau disk. Seluruh nilai hanya berada di memori volatile.
4. **Privasi Tampilan (Masking by Default)**: Dalam dialog preview, nilai asli entitas wajib disamarkan secara default (misalnya `Agus P***` atau tombol *Reveal*). Nilai penuh hanya ditampilkan jika pengguna secara sadar mengklik tombol buka privasi.

### 5.2 Daftar Tugas Belum Selesai (UI)
- [ ] **Implementasi Panel Dialog Konfirmasi `showPreview(...)`**:
  - **Pemilik**: [Rekan UI]
  - **Keterangan**: Membangun dialog interaktif mengambang (*floating modal/popover*) saat entitas terdeteksi. Wajib menyertakan elemen dengan atribut `data-testid` berikut untuk kompatibilitas pengujian Playwright:
    - `data-testid="preview-panel"`: Elemen kontainer utama dialog.
    - `data-testid="preview-entity-list"`: Daftar entitas PII yang terdeteksi (tipe entitas, placeholder, dan preview tersensor).
    - `data-testid="preview-send"`: Tombol untuk mengonfirmasi pengiriman prompt yang telah disanitasi (memanggil `onConfirm()`).
    - `data-testid="preview-cancel"`: Tombol untuk membatalkan pengiriman (memanggil `onCancel()`).
  - **Syarat Selesai**: Dialog muncul saat sanitasi mendeteksi entitas; tombol konfirmasi dan pembatalan memicu callback secara benar.
- [ ] **Implementasi Banner Notifikasi Pemblokiran `showBlockedBanner(reason)`**:
  - **Pemilik**: [Rekan UI]
  - **Keterangan**: Membangun banner peringatan visual di bagian atas editor saat request diblokir demi keamanan (*fail-closed*). Menyediakan teks edukatif ramah pengguna berdasarkan 5 kode alasan baku:
    - `BACKEND_DOWN`: "Layanan privasi lokal tidak aktif. Prompt diblokir demi keamanan data Anda. Pastikan server backend berjalan di port 8000."
    - `PROMPT_NOT_FOUND_IN_BODY`: "Sistem tidak dapat memverifikasi isi prompt pada lalu lintas jaringan. Pengiriman dibatalkan."
    - `RESIDUE_AFTER_REWRITE`: "Peringatan: Nilai sensitif masih terdeteksi dalam data keluar setelah sanitasi. Pengiriman diblokir total."
    - `USER_CANCELLED`: "Pengiriman prompt dibatalkan oleh pengguna."
    - `INVALID_BACKEND_RESPONSE`: "Format data dari layanan privasi tidak valid. Pengiriman dibatalkan."
    Menyediakan tombol tutup/dismiss untuk menyembunyikan banner.
  - **Syarat Selesai**: Banner muncul dengan pesan sesuai parameter `reason` dan dapat ditutup pengguna.
- [ ] **Implementasi Indikator Status Proteksi `setStatus(status)`**:
  - **Pemilik**: [Rekan UI]
  - **Keterangan**: Komponen visual kecil di dekat kotak editor yang menunjukkan status sistem:
    - `'active'`: Ikon hijau (Proteksi Privasi Aktif).
    - `'off'`: Ikon abu-abu (Proteksi Nonaktif).
    - `'error'`: Ikon merah (Layanan Terkendala).
  - **Syarat Selesai**: Tampilan indikator berubah sesuai argumen status dari adapter.
- [ ] **Pengembangan Halaman Popup Ekstensi (`popup.html` & `popup.js`)**:
  - **Pemilik**: [Rekan UI]
  - **Keterangan**: Membangun UI popup saat ikon ekstensi diklik di bilah toolbar browser:
    - Sakelar utama (Toggle Switch): Mengaktifkan / menonaktifkan proteksi ekstensi.
    - Sakelar Debug Mode: Toggle untuk menyetel `aips_debug` di `chrome.storage.local` (default nonaktif).
    - Indikator status backend: Menampilkan status konektivitas ke `http://127.0.0.1:8000`.
    *(Catatan Keamanan: Fitur input bebas alamat backend ditiadakan karena manifest produksi membatasi izin host secara ketat hanya ke `http://127.0.0.1:8000/*`; mengizinkan URL eksternal bebas berisiko tinggi membocorkan prompt mentah ke server pihak ketiga yang tidak tepercaya).*
  - **Syarat Selesai**: Nilai pengaturan tersimpan ke `chrome.storage.local` dan memengaruhi perilaku ekstensi secara real-time.
- [ ] **Enkapsulasi Shadow DOM, Aksesibilitas (a11y) & Tema Gelap (Dark Mode)**:
  - **Pemilik**: [Rekan UI]
  - **Keterangan**: Membungkus seluruh elemen UI halaman host (`showPreview`, `showBlockedBanner`, `setStatus`) di dalam Shadow DOM dengan mode terbuka (`attachShadow({ mode: 'open' })`). Mode 'open' dipilih sesuai `docs/ui-contract.md` agar gaya CSS halaman AI host (ChatGPT/Gemini) terisolasi penuh tanpa merusak UI ekstensi, sekaligus memungkinkan runner pengujian Playwright menembus shadow root untuk memvalidasi atribut `data-testid` secara langsung tanpa bypass JavaScript khusus. Mendukung navigasi keyboard penuh (`Escape` untuk batal, `Tab` trap, `Enter` untuk konfirmasi) dan adaptasi warna otomatis sesuai preferensi tema gelap (*dark mode*).
  - **Syarat Selesai**: Nol benturan CSS dengan situs host; lolos uji kontras warna dan navigasi keyboard.
- [ ] **Penggantian Stub Headless dengan UI Asli & Verifikasi Tes Otomatis**:
  - **Pemilik**: [Rekan UI] & [Himendra]
  - **Keterangan**: Mengalihkan import pada `extension/ui/adapter.js` dari `stub.js` ke modul UI visual yang baru dibuat, lalu mengeksekusi `.venv/bin/pytest tests/test_extension.py`.
  - **Syarat Selesai**: Seluruh 10 skenario Playwright tetap lolos 100% dengan antarmuka visual yang terpasang.
- [ ] **Desain & Integrasi Aset Ikon Resmi Ekstensi**:
  - **Pemilik**: [Rekan UI]
  - **Keterangan**: Mendesain dan menyediakan aset ikon ekstensi "AI Privacy Shield" dalam format PNG ukuran 16x16, 32x32, 48x48, dan 128x128 piksel, serta mendaftarkannya pada `manifest.json`.
  - **Syarat Selesai**: Ikon tampil pada browser toolbar dan daftar ekstensi Chrome.

---

## 6. Tugas Laporan Akhir

Bagian ini mencatat status penyusunan dokumen laporan akhir proyek (*final report/paper*).

### 6.1 Tugas Selesai (Laporan)
- [x] ~~**Penyusunan Draft Pertama Laporan Akhir (1–2 November)**~~: Pengumpulan draft awal naskah laporan yang memuat latar belakang, tinjauan pustaka, rancangan arsitektur backend, dan metodologi pengujian. *(Bukti: arsip draft laporan 1-2 November, catatan evaluasi commit `45801bb` & `866ee64`)*

### 6.2 Tugas Belum Selesai (Laporan)
- [ ] **Rekonsiliasi Klaim Draf terhadap Tabel 3 dan Tabel 4**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Menyelaraskan seluruh teks klaim narasi draf laporan yang memiliki perbedaan terhadap definisi dan target resmi pada Tabel 3 dan Tabel 4:
    - Mengoreksi narasi sampel S2: ubah teks lama "125 prompt" menjadi "500 prompt sintetis" sesuai skenario S2 Tabel 3.
    - Menyelaraskan klaim K1 nama: laporkan secara transparan pencapaian target $\le 15\%$ pada `SYNTH-TEST-3` (6.30%) dan `LONG-TEST-2` (4.04%), serta jelaskan keterbatasan pada `SYNTH-TEST-2` (18.36%) dan `SYNTH-DEV` (16.73%) yang dipicu kebocoran nama 1-token (31.46% di TEST-2 vs 15.66% di TEST-3).
    - Menyelaraskan klaim K4 prompt kontrol: jelaskan secara jujur bahwa kontrol non-ambigu aman terkendali pada 0-1 FP (0.00%-1.25%, memenuhi syarat $\le 5\%$), sedangkan total 100 kontrol berada di 12%-15% akibat 12-14 FP pada 20 kata kamus leksikal `common_word` karena ketiadaan aturan P1.
    - Menyelaraskan target K7 beban: pastikan target narasi merujuk pada "Maksimal 1% request gagal/timeout dan K1 tetap terpenuhi" sesuai Tabel 4, bukan ambang throughput buatan.
  - **Syarat Selesai**: Seluruh ketidaksesuaian teks draf laporan terhadap Tabel 3 dan Tabel 4 telah diselaraskan.
- [ ] **Pembaruan Tabel 2 Spesifikasi Ekstensi pada Laporan**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Memperbarui spesifikasi teknis pada Tabel 2 laporan: nama manifest resmi "AI Privacy Shield", versi rilis `1.1.0`, izin permissions (`storage`), dan deklarasi host permissions (mencantumkan `*://chatgpt.com/*`, `*://gemini.google.com/*`, dan `*://claude.ai/*` dengan catatan penjelasan jujur bahwa domain Claude disertakan pada manifest untuk pengembangan lanjutan tetapi berada di luar ruang lingkup pengujian evaluasi K8 rilis ini).
  - **Syarat Selesai**: Naskah Tabel 2 laporan mencerminkan konfigurasi `extension/manifest.json` v1.1.0 secara presisi.
- [ ] **Penyelesaian Perbaikan Minor Redaksional & Tipografi Draft**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Melakukan perbaikan editorial spesifik pada naskah draft:
    - Memperbaiki konsistensi penomoran subbab lampiran (penomoran B.1).
    - Memperbaiki kesalahan ketik (*typo*): kata "enginer" menjadi "engine".
    - Memperbaiki orientasi panah alur data pada diagram arsitektur Figure 1 (interaksi MAIN world, ISOLATED bridge, dan Background Service Worker).
    - Memperbaiki format sitasi dan mencantumkan DOI resmi pada referensi pustaka [3].
    - Memperbarui status publikasi dan tanggal akses daring pada referensi pustaka [4].
  - **Syarat Selesai**: Seluruh butir perbaikan redaksional diterapkan pada dokumen laporan akhir.
- [ ] **Penyusunan Tabel Evaluasi K1–K8 yang Jujur & Transparan**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Menyajikan tabel komparatif lengkap K1–K8 yang memuat angka terukur asli, membedakan secara tegas antara definisi Strict F1 vs Partial F1 (K3), rincian kontrol non-ambigu vs kata leksikal kamus (K4), serta melabeli sifat himpunan uji secara jujur: Himpunan Uji Independen (`SYNTH-TEST-3`, `LONG-TEST-2`) vs Himpunan Uji Post-Hoc (`SYNTH-TEST-2`, `LONG-TEST`) vs Himpunan Tuning Awal (`SYNTH-DEV`).
  - **Syarat Selesai**: Tabel metrik laporan final menyajikan data objektif tanpa manipulasi angka.
- [ ] **Dokumentasi Spesifikasi Mesin & Kondisi Pengukuran Kinerja**:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Mendokumentasikan secara rinci dua lingkungan perangkat keras pengujian untuk memastikan keterulangan (*reproducibility*):
    - **Laptop ThinkPad (Lingkungan Pengujian Utama)**:
      * Manufaktur & Model: LENOVO ThinkPad (21J3A000CD)
      * Prosesor: AMD Ryzen 7 PRO 7840U w/ Radeon 780M Graphics (8 Core fisik, 16 Thread logika, Max Clock 3301 MHz)
      * Memori RAM: 16 GB LPDDR5x Hynix 6400 MT/s (14.661.345.280 byte terpasang, ~13.65 GB usable)
      * Sistem Operasi: Microsoft Windows 11 Home 64-bit (Build 26200)
      * Skema Daya: Balanced (Power Scheme GUID: `381b4222-f694-41f0-9685-ff5bb260df2e`)
      * Status Daya saat Pengukuran: Tercolok Listrik (`PowerOnline: True`, `Charging: True`, `BatteryStatus: 2`, Baterai ~50%)
      * Konfigurasi Eksekusi ONNX: CPUExecutionProvider, FP32, `ONNX_INTRA_OP_THREADS = 8`
      * Pengukuran yang dijalankan di ThinkPad: S2 Mode B 500 prompt, benchmark mikro-latensi backend sekuensial (100, 500, 1000 char), evaluasi paritas v7-v8 (1.200 prompt), evaluasi 5-dataset spaCy vs IndoBERT, uji NPWP beku 210 prompt, evaluasi variasi format v1/v2/v3, uji rahasia 300 prompt, dan seluruh 18 tes integrasi serta 10 tes Playwright.
    - **PC Desktop**: Prosesor AMD Ryzen 5 3500 (6 core/6 thread), OS Ubuntu 24.04 Linux, beroperasi pada catu daya listrik AC, alokasi ONNX intra-op threads = 6.
  - **Syarat Selesai**: Bab metodologi pengujian memuat parameter lingkungan komputasi lengkap.
- [x] ~~**Penyusunan Bab Keterbatasan Sistem (*Limitations Section*)**~~:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Menuliskan analisis 9 keterbatasan sistem secara terbuka dan transparan pada bab pembahasan laporan:
    1. *Shadow DOM open*: Elemen UI ekstensi (preview dialog, blocked banner, status indicator) dibungkus menggunakan `attachShadow({ mode: 'open' })` untuk isolasi gaya CSS dari halaman host; meskipun melindungi dari benturan stylesheet situs web, mode 'open' memungkinkan akses JavaScript halaman via `.shadowRoot` dan runner Playwright tanpa isolasi kriptografis.
    2. *Ekor Terpotong (*Truncated Tail*)*: Pada dokumen teks sangat panjang yang mendekati batas buffer atau segmentasi tanpa penutup kalimat yang jelas, token di ujung potongan rentan mengalami pergeseran batas atensi (*attention boundary truncation*).
    3. *Placeholder Diperlakukan sebagai Template oleh LLM*: LLM (ChatGPT/Gemini) terkadang menginterpretasikan token placeholder `{{TYPE_INDEX}}` sebagai variabel template kode pemrograman dan mengubah formatnya (menjadikannya huruf kecil, menambah spasi `{{ person_1 }}`, atau memotongnya antar-chunk streaming).
    4. *Gelembung Pesan Pengguna Menampilkan Teks Tersamar di Situs Nyata*: Pada antarmuka situs web AI produksi (ChatGPT/Gemini), karena permintaan jaringan dikirim dalam bentuk `masked_text`, gelembung obrolan pengguna di layar menampilkan teks tersamar dengan placeholder (`{{PERSON_1}}`), sedangkan desanitasi balik hanya terjadi pada gelembung balasan AI.
    5. *Angka Terbilang (*Spelled Numbers*) Rentan Lolos*: Sistem recognizer regex dan transformer NER berbasis token digit numerik dan tidak memiliki modul normalisasi leksikal teks-ke-angka bahasa Indonesia ("nol delapan satu dua..."), sehingga recall untuk entitas angka terbilang adalah 0/29 entitas (0.00% [Wilson 95% CI: 0.00%, 11.71%]) pada himpunan uji independen v3 (pada v1: 0/30 angka terdeteksi [10/40 total kategori]; pada v2: 0/26 angka; pada v3: 0/29 angka [0.00%, 11.71%]).
    6. *Kategori Variasi Format v3 di Bawah Ambang 95%*: Pengujian variasi format independen v3 (`format_variation_test_v3.jsonl`, seed `20261105`) menunjukkan 5 kategori di bawah target 95%:
       - *Alamat Singkatan (`abbreviated_addresses`)*: Evaluasi ketat 0/30 (0.00% [Wilson 95% CI: 0.00%, 11.35%]); evaluasi parsial 15/30 (50.00% [Wilson 95% CI: 33.15%, 66.85%]). Hal ini disebabkan singkatan "Jl.", "RT/RW", "Kec./Kel." tidak dimodelkan penuh oleh recognizer alamat berbasis kamus kata kunci.
       - *Teks Kolokial / Bahasa Gaul (`colloquial_slang`)*: Evaluasi ketat 36/45 (80.00% [Wilson 95% CI: 66.24%, 89.09%]); evaluasi parsial 41/45 (91.11% [Wilson 95% CI: 79.28%, 96.49%]). Partikel bahasa gaul (*"nih"*, *"dong"*, *"dongg"*) menggeser batas token nama pada transformer.
       - *Nama Huruf Kecil Semua (`lowercase_names`)*: Evaluasi ketat 25/30 (83.33% [Wilson 95% CI: 66.44%, 92.66%]); evaluasi parsial 26/30 (86.67% [Wilson 95% CI: 70.32%, 94.69%]). Model BERT pre-trained sangat bergantung pada fitur kapitalisasi (*title-cased tokens*).
       - *Prompt Panjang >1.024 Karakter (`long_prompt_gt_1024`)*: Evaluasi ketat 113/150 (75.33% [Wilson 95% CI: 67.89%, 81.54%]); evaluasi parsial 145/150 (96.67% [Wilson 95% CI: 92.36%, 98.60%]). Keretakan batas chunk segmentasi kalimat menyebabkan pergeseran batas rentang nama majemuk.
       - *Angka Terbilang (`spelled_numbers`)*: Evaluasi ketat dan parsial 0/29 (0.00% [Wilson 95% CI: 0.00%, 11.71%]).
    7. *NPWP / NIK Format Non-Standar*: Format NIK di luar 16 digit kontinu dan variasi pemisah yang didukung (spasi/titik/strip), atau NPWP selain format kanonis 15 digit (`99.999.999.9-999.999`), 16 digit, dan variasinya, tidak dapat divalidasi oleh validator regex.
    8. *Kartu Kredit Format Non-Luhn*: Pada v8-final, `CreditCardRecognizer` telah diperluas untuk mendeteksi kartu Amex 15 digit (pola 4-6-5 spasi/strip/kontinu dengan awalan 34/37) dan Diners Club 14 digit dengan validasi Luhn yang sama (100% recall pada `fresh_secrets_frozen_dataset.jsonl`). Namun, kartu proprietary tanpa algoritma checksum Luhn standar tetap di luar cakupan deteksi.
    9. *Peta Bersifat Volatil (*Volatile Memory Mapping*)*: Kamus pemulihan placeholder hanya disimpan di memori volatile tab per sesi obrolan (*in-memory*) dan tidak pernah ditulis ke disk demi privasi pengguna; pemetaan akan hilang jika tab di-refresh (F5) atau dibuka kembali dari riwayat percakapan lama.
    10. *JS Halaman Melihat Tipe Asli (*Page Script Sees Raw Input*)*: Skrip JavaScript pihak ketiga yang berjalan di halaman sebelum ekstensi diinjeksi atau melalui API internal browser yang tidak terintersepsi dapat melihat input teks mentah sebelum sanitasi.
  - **Syarat Selesai**: Subbab keterbatasan terintegrasi rapi pada bab pembahasan laporan.
- [x] ~~**Dokumentasi Versi Manifest, Versi Paket, Mode Operasi, dan Git Tag/SHA**~~:
  - **Pemilik**: [Himendra]
  - **Keterangan**: Mendokumentasikan secara presisi spesifikasi versi teknis sistem:
    - **Nama & Versi Manifest Sebenarnya**: `"name": "AI Privacy Shield"`, `"version": "1.2.0"` (pada `extension/manifest.json` dan `extension/manifest.test.json`, dikoreksi dari klaim milestone lama `"1.1.0"` atau draf `"1.0"`).
    - **Versi Paket Utama Lingkungan Evaluasi**: Python 3.12.10, Presidio Analyzer 2.2.364, spaCy 3.8.16, transformers 4.57.6, onnxruntime 1.31.1, torch 2.15.0, FastAPI 0.143.2, Uvicorn 0.54.0, Locust 2.47.0, Faker 40.43.0, Playwright 1.64.1, detect-secrets 1.5.0.
    - **Mode Operasi Ekstensi & Kunci Konfigurasi (`chrome.storage.local`)**:
      * *Mode A (Passthrough)*: `aips_enabled = false`. Seluruh prompt dikirim langsung ke LLM tanpa sanitasi (0 overhead).
      * *Mode B (Proteksi Penuh)*: `aips_enabled = true`, `aips_restore = true`. Sanitasi sisi keluar ke LLM aktif dan desanitasi balasan AI aktif secara real-time.
      * *Mode B-Ketat (Strict Sanitization)*: `aips_enabled = true`, `aips_restore = false`. Sanitasi sisi keluar ke LLM aktif, namun desanitasi respons AI dinonaktifkan (menampilkan placeholder mentah seperti `{{PERSON_1}}`).
    - **Rujukan Git SHA & Tag**: Tag dasar v7 beku `v7-frozen` (`c161064`), tag beku rekonsiliasi draf `v8.1-final` (`0a7b97a`), tag penyelesaian PC Tahap 8 `v8.2-final` (`9c04a62`), tag rilis Tahap 9-15 `v8.2.1-final` (`b652475`), dan tag rilis perbaikan Tahap 16 `v8.2.2-final` pada branch `pc-final`.
    - **Penyelesaian Tahap 16 (v8.2.2-final)**:
      * Perbaikan bug false-block pada pengecekan residu entitas di `extension/content_main.js` (penghapusan sintaks placeholder sebelum pengecekan residu).
      * Penambahan pengujian regresi TDD `tests/test_residue_placeholder.py` (3 tes: Tes A kasus PERSON="NIK" lolos, Tes B kontrol keamanan fail-closed tetap aktif, Tes C entitas nama placeholder lain lolos).
      * Evaluasi ulang E2E Structured Realistic (`scripts/measure_structured_realistic_v822.py`): tingkat keberhasilan penanganan naik menjadi 400/400 (100.00%), 0 false-block, kebocoran penuh tetap 9/720 NPWP non-standar, 0 kebocoran parsial eksklusif, dan 7 prompt target lolos tersanitasi.
      * Evaluasi empiris S2 DEV dan TEST-3 (`reports/s2_e2e_per_entity_v822.json`): membuktikan 0 dampak false-block, hasil identik persis dengan data mentah lama (61/508 penuh di DEV, 29/492 di TEST-3).
      * Kelulusan gerbang regresi penuh 145/145 tes otomatis (142 beku + 3 baru) dan paritas 1.200 prompt 100%.
    - **Penyelesaian Tahap 15 (v8.2.1-final)**:
      * Investigasi 7 kegagalan fetch E2E membuktikan bijeksi pada slot 1 mod 4 akibat Presidio FP PERSON="NIK" bertabrakan dengan `{{NIK_1}}`.
      * Koreksi regulasi NPWP ke tautan resmi DJP pajak.go.id node 111205.
      * Analisis sensitivitas post-hoc NPWP (N=690, 0% bocor penuh, 100% tidak bocor).
    - **Penyelesaian Tahap 14 (v8.2.1-final)**:
      * Penilaian ulang resmi himpunan terstruktur realistis selaras kriteria Auditor H (711/720 tidak bocor [98.75%], 9 NPWP penuh, 0 parsial eksklusif, 2 salah-tipe).
      * Pembuatan tag anotasi permanen v7-frozen dan v8-final.
    - **Penyelesaian Tahap 9 PC (v8.2.1-final)**:
      * Audit integritas tag v8.2-final: membuktikan selisih c32aac5 dan 9c04a62 adalah 0 baris kode.
      * Pengujian privasi jaringan S5 lengkap 50 prompt sintetis diperluas (76 nilai uji unik, 10 tipe entitas) dengan packet capture fisik & loopback serta analisis Wilson 95% CI (3/76 bocor 8001 [CI 1.35%, 10.97%], 0/76 bocor fisik, 5/5 SECRET_BLOCKED terverifikasi menghasilkan 0 request ke 8001).
      * Keputusan interaktif peringatan default pada `extension/ui/stub.js` (menunggu klik pengguna sebelum mengirim) dengan 2 tes Playwright baru (`tests/test_extension_warn.py`).
      * Pengukuran variasi latensi 3-run stabil pada K6 dan A5, serta karakterisasi jitter komputasi.
      * Pengukuran resmi S2 ekstensi browser pada 500 prompt SYNTH-DEV di PC host (median 81.14 ms, 0 kegagalan).
      * Laporan inventarisasi rahasia lengkap `reports/secret_scan_inventory.md` memindai 433 berkas (1.515 token sintetis terklasifikasi, 0 kredensial asli).
      * Penuntasan seluruh gerbang pengujian: 142/142 tes otomatis lolos 100% dan verifikasi paritas mutlak v7 pada 1.200 prompt.
    - **Penyelesaian Tahap 8 PC (v8.2-final)**:
      * Fallback segmentasi kalimat spaCy pada prompt >500 char (`tests/test_spacy_long.py`).
      * Penggantian `_AUDIT_LOCK` ke `threading.RLock()` dengan salinan dalam kunci dan uji stres konkurensi (`tests/test_audit_concurrency.py`).
      * Log startup runtime NER aktif (`runtime=onnx/torch/spacy`, `model_path`, `threads`) dan pembuktian paritas 1.200 prompt identik 100% pada threads=6 dan threads=8.
      * Penerusan warnings pada `extension/ui/adapter.js` dan penegakan keputusan pengguna (kirim/batal) pada `extension/content_main.js` serta `extension/ui/stub.js` (`tests/test_extension_warn.py`).
      * Audit privasi statis nol kebocoran PII dan sanitasi `extension/legacy/content.js` (`tests/test_privacy_static.py`).
      * Pembaruan tabel kebijakan draf menjadi "Cocok", penghapusan klaim JCB, pemisahan KeywordDetector, dan catatan himpunan adversarial 105 negatif.
  - **Syarat Selesai**: Spesifikasi versi aktual dan mode operasi tercatat lengkap pada dokumentasi tugas.

---

## 7. Aturan Penting & Panduan Integritas Proyek

Seluruh kontributor wajib mematuhi protokol kepatuhan berikut demi menjaga integritas data dan keberlanjutan proyek:

1. **Dilarang Menimpa Artefak Beku (*Frozen Artifacts*)**:
   - Berkas konfigurasi historis (`final_config_v*.json`, `acceptance_criteria.json`, dll.) dan seluruh himpunan data (`.jsonl`, `.csv`) berstatus beku permanen. Dilarang mengubah, menimpa, atau memperbarui berkas-berkas tersebut.
2. **Backend v7 Dibekukan**:
   - Logika pemrosesan backend v7 (`main.py`, `person_postprocessing.py`, recognizer regex) telah diaudit dan dibekukan di branch `main`. Penyesuaian logika hanya diperbolehkan melalui diskusi arsitektur dan pembuatan versi konfigurasi baru.
3. **Prosedur Git & Larangan Push Langsung ke `main`**:
   - Seluruh pekerjaan antarmuka dikembangkan pada branch `extension-logic` atau branch fitur UI turunan.
   - Dilarang melakukan git push langsung atau force push ke branch `main`. Seluruh penggabungan ke `main` wajib melalui *Pull Request* dan *review* kelolosan tes.
4. **Kepatuhan Privasi Data Sintetis**:
   - Seluruh pengujian otomatis, pengujian manual live (S8), maupun cuplikan dokumen **hanya boleh menggunakan data sintetis** (nama rekaan, NIK acak valid format, email dummy).
   - **DILARANG MENULISKAN DATA PRIBADI ATAU IDENTITAS ASLI** ke dalam basis kode, dokumen, konfigurasi, log konsol, maupun tangkapan layar.
