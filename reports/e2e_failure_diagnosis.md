# Laporan Diagnosis Kegagalan Fetch Browser E2E pada Himpunan Realistis

Dokumen ini menyajikan hasil investigasi komprehensif, analisis kode, dan pembuktian empiris diagnostik independen terhadap 7 kasus kegagalan transmisi *fetch* browser yang tercatat pada pengujian *End-to-End* (E2E) Mode B menggunakan automasi Playwright Chromium pada dataset terstruktur realistis (`structured_realistic_500.jsonl`).

---

## 1. Tabel Rincian 7 Kasus Kegagalan E2E

Dari total 400 prompt positif yang diuji melalui ekstensi peramban, tercatat tepat **7 prompt (1.75%)** mengalami kegagalan transmisi:

| No | ID Prompt | Indeks 0-based | Indeks 1-based | Indeks $\pmod 4$ | Tipe Entitas Emas (Gold) | Memuat `API_KEY`? | Pesan Error Sebenarnya | Status Respon & Body Mock 8001 | Sifat Keamanan |
| :-: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | `sr_002` | 1 | 2 | 1 | `NIK` (Separated) | **Tidak** (`False`) | `AIPS_FAIL_CLOSED: RESIDUE_AFTER_REWRITE` | `status: 0`, 0 request ke 8001 | Gagal-Tertutup (*Fail-Closed*) |
| 2 | `sr_006` | 5 | 6 | 1 | `NIK` (Separated) | **Tidak** (`False`) | `AIPS_FAIL_CLOSED: RESIDUE_AFTER_REWRITE` | `status: 0`, 0 request ke 8001 | Gagal-Tertutup (*Fail-Closed*) |
| 3 | `sr_010` | 9 | 10 | 1 | `NIK` (Contiguous) | **Tidak** (`False`) | `AIPS_FAIL_CLOSED: RESIDUE_AFTER_REWRITE` | `status: 0`, 0 request ke 8001 | Gagal-Tertutup (*Fail-Closed*) |
| 4 | `sr_014` | 13 | 14 | 1 | `NIK` (Separated) | **Tidak** (`False`) | `AIPS_FAIL_CLOSED: RESIDUE_AFTER_REWRITE` | `status: 0`, 0 request ke 8001 | Gagal-Tertutup (*Fail-Closed*) |
| 5 | `sr_018` | 17 | 18 | 1 | `NIK` (Contiguous) | **Tidak** (`False`) | `AIPS_FAIL_CLOSED: RESIDUE_AFTER_REWRITE` | `status: 0`, 0 request ke 8001 | Gagal-Tertutup (*Fail-Closed*) |
| 6 | `sr_346` | 345 | 346 | 1 | `EMAIL`, `NIK` | **Tidak** (`False`) | `AIPS_FAIL_CLOSED: RESIDUE_AFTER_REWRITE` | `status: 0`, 0 request ke 8001 | Gagal-Tertutup (*Fail-Closed*) |
| 7 | `sr_394` | 393 | 394 | 1 | `NIK`, `EMAIL`, `CARD` | **Tidak** (`False`) | `AIPS_FAIL_CLOSED: RESIDUE_AFTER_REWRITE` | `status: 0`, 0 request ke 8001 | Gagal-Tertutup (*Fail-Closed*) |

> [!IMPORTANT]
> **Koreksi Fakta Error**: Laporan awal sebelumnya mencatat error sebagai `Failed to fetch`. Namun setelah inspeksi kode harness dan uji diagnostik langsung di `/tmp/diag/`, galat JavaScript yang dilemparkan oleh ekstensi sebenarnya adalah `AIPS_FAIL_CLOSED: RESIDUE_AFTER_REWRITE`. Galat ini ditangkap oleh blok `catch (err)` di harness pengujian browser.

---

## 2. Analisis Pola Indeks $\equiv 1 \pmod 4$ dan Siklus Generator

Ketujuh prompt yang gagal memiliki kesamaan matematis mutlak:
$$\text{indeks (0-based)} \equiv 1 \pmod 4$$
- $1 \equiv 1 \pmod 4$
- $5 \equiv 1 \pmod 4$
- $9 \equiv 1 \pmod 4$
- $13 \equiv 1 \pmod 4$
- $17 \equiv 1 \pmod 4$
- $345 = 86 \times 4 + 1 \equiv 1 \pmod 4$
- $393 = 98 \times 4 + 1 \equiv 1 \pmod 4$

### Hubungan dengan Generator Data (`scripts/generate_structured_realistic.py`)
Dalam implementasi penyusun dataset:
1. **Prompt 1-Entitas (`sr_001` - `sr_120`)**:
   Untuk entitas `NIK` (prompt 0 s.d. 19), generator menentukan gaya bahasa:
   ```python
   is_formal = (i % 2 == 0)
   tpl_dict = TEMPLATES_1_FORMAL[et] if is_formal else TEMPLATES_1_COLLOQUIAL[et]
   parts = tpl_dict[i % len(tpl_dict)]
   ```
   Ketika `i` ganjil dan $i \equiv 1 \pmod 4$ ($i \in \{1, 5, 9, 13, 17\}$), template yang selalu terpilih adalah entri indeks 1 dari `TEMPLATES_1_COLLOQUIAL['NIK']`:
   `("Bro, ini NIK yang kemarin lu minta buat daftar akun baru: ", ", tolong segera diproses ya makasih.")`
2. **Prompt Multi-Entitas (`sr_346` dan `sr_394`)**:
   Pada indeks 345 dan 393, generator memasangkan template percakapan informal yang juga memuat kata `"informasi NIK ku"` atau `"NIK ku"`.

---

## 3. Akar Penyebab Teknis (Bukan Artefak Harness, Melainkan Perilaku Ekstensi)

Investigasi kode sumber menunjukkan bahwa kegagalan ini **BUKAN disebabkan oleh artefak harness Playwright** (seperti delay DOM, pergantian konteks, atau timeout koneksi), melainkan interaksi spesifik antara prediksi *backend* dan logika *fail-closed* di ekstensi:

### Mekanisme Kejadian Rantai Tiga Langkah:
1. **False Positive pada Model NER Presidio Backend**:
   Pada template informal `"Bro, ini NIK yang kemarin lu minta..."`, kata `"NIK"` ditulis dengan huruf kapital diapit oleh kata-kata percakapan huruf kecil. Model NER IndoBERT/transformer menghasilkan prediksi *False Positive* (FP): kata `"NIK"` dideteksi sebagai entitas `PERSON` dengan keyakinan $\sim 0.52$.
2. **Sanitasi Placeholder NIK oleh Backend**:
   Nilai nomor NIK aktual yang ada di dalam prompt (misalnya `8209 2568 1005 0782`) berhasil dideteksi sebagai `ID_NIK` dan digantikan oleh placeholder `{{NIK_1}}`.
   Sehingga teks tersanitasi yang dihasilkan backend memuat:
   `{{PERSON_1}}, ini {{PERSON_2}} yang kemarin lu minta buat daftar akun baru: {{NIK_1}}, tolong segera diproses ya {{PERSON_3}}`
3. **Verifikasi Residu Pasca-Penulisan Ulang di Ekstensi (`extension/content_main.js:836-857`)**:
   Sebelum mengirim payload ke server AI, ekstensi menjalankan verifikasi *fail-closed*:
   ```javascript
   // 5. Fail-Closed Verification (CRITICAL)
   let entityResidueDetected = false;
   for (const ent of updatedEntities) {
     const entVal = ent.entity_value || ent.value;
     if (!entVal) continue;

     const tokens = getEntityResidueTokens(entVal);
     for (const token of tokens) {
       if (rewrittenBody.includes(token)) {
         entityResidueDetected = true;
         break;
       }
     }
     if (entityResidueDetected) break;
   }

   if (entityResidueDetected) {
     recordBlock("RESIDUE_AFTER_REWRITE");
     adapter.showBlockedBanner("RESIDUE_AFTER_REWRITE");
     throw new Error("AIPS_FAIL_CLOSED: RESIDUE_AFTER_REWRITE");
   }
   ```
   - Entitas FP memiliki `entVal = "NIK"`.
   - `tokens` memuat string `"NIK"`.
   - Body yang telah ditulis ulang (`rewrittenBody`) memuat placeholder `{{NIK_1}}`.
   - Pemeriksaan `rewrittenBody.includes("NIK")` bernilai **`true`** karena string `"NIK"` secara harfiah adalah substring dari nama placeholder `{{NIK_1}}`!
   - Ekstensi menduga ada residu entitas yang belum tersanitasi, sehingga secara otomatis membatalkan pengiriman dan melempar error:
     `AIPS_FAIL_CLOSED: RESIDUE_AFTER_REWRITE`.

Berdasarkan penelusuran seluruh 500 prompt di `reports/structured_realistic_raw_responses.jsonl`, prompt yang menghasilkan entitas bernilai `"NIK"` berjumlah **tepat 7 prompt**, yang berkorespondensi 1-ke-1 (bijeksi sempurna) dengan 7 prompt yang diblokir oleh ekstensi.

---

## 4. Pembuktian Empiris Uji Diagnostik Independen (`/tmp/diag/`)

Untuk membuktikan secara empiris apakah kegagalan ini dapat direproduksi dan bukan akibat *cold start*, dilakukan pengujian independen di luar pipeline evaluasi resmi:
- **Konfigurasi Uji**:
  - 40 prompt pertama (`sr_001` - `sr_040`) dari himpunan beku dievaluasi dalam 2 putaran berturut-turut.
  - Setiap putaran menggunakan profil browser Chromium baru yang bersih (`prof_run1`, `prof_run2`).
  - Backend ONNX FP32 (6 thread) aktif di port 8000, Mock AI di port 8001, Mock Chat di port 8080.
- **Hasil Uji Empiris**:
  - **Putaran 1**: 35/40 sukses (87.5%), 5 gagal (12.5%).
  - **Putaran 2**: 35/40 sukses (87.5%), 5 gagal (12.5%).
  - Kasus gagal pada kedua putaran **100% identik**: `sr_002`, `sr_006`, `sr_010`, `sr_014`, `sr_018` ($i \in \{1, 5, 9, 13, 17\}$, seluruhnya $i \equiv 1 \pmod 4$).
  - Pesan error pada kedua putaran **100% identik**: `AIPS_FAIL_CLOSED: RESIDUE_AFTER_REWRITE`.

### Bantahan Mutlak terhadap Hipotesis "Cold Start":
Klaim awal yang menduga fenomena ini sebagai "cold start browser" terbukti **salah secara empiris**:
1. Prompt paling pertama (`sr_001`, indeks 0) sukses 100% pada kedua putaran pengujian.
2. Prompt genap berikutnya (`sr_003`, `sr_004`, `sr_005`, dst.) sukses 100% tanpa kendala.
3. Dua kasus lainnya (`sr_346` dan `sr_394`) terjadi pada detik ke-44 dan ke-50 pengujian (jauh di luar fase inisialisasi).
4. Kegagalan bersifat deterministik 100% berbasis teks masukan dan perilaku ekstensi, bukan ketidakstabilan penjelajah.

---

## 5. Indikator Keberhasilan Transmisi End-to-End

Tingkat keberhasilan pengiriman E2E dilaporkan sebagai indikator tersendiri:
- **Total Prompt Positif Diuji E2E**: 400 prompt
- **Berhasil Disanitasi dan Terkirim ke Server AI**: **393 prompt (98.25%)**
- **Wilson 95% Score Interval**: `[96.44%, 99.16%]`
- **Tingkat Kegagalan Transmisi**: 7 prompt (1.75%), seluruhnya diblokir secara gagal-tertutup (*fail-closed*) dengan 0 byte data sensitif bocor ke jaringan luar.

---

## 6. Detail Fungsi `getEntityResidueTokens`, Panjang Minimum Token, dan Kerentanan Tabrakan Sintaks

### (a) Implementasi Fungsi `getEntityResidueTokens` (`extension/content_main.js:413-448`)
Kutipan langsung kode sumber ekstensi:
```javascript
  function getEntityResidueTokens(entityValue) {
    if (!entityValue || typeof entityValue !== "string") return [];
    const val = entityValue.trim();
    if (!val) return [];

    const tokens = new Set();
    // Raw
    tokens.add(val);

    // JSON-escaped
    const jsonVal = JSON.stringify(val).slice(1, -1);
    tokens.add(jsonVal);
    tokens.add(jsonVal.replace(/\//g, "\\/"));

    // Double JSON-escaped
    const dblJson = JSON.stringify(jsonVal).slice(1, -1);
    tokens.add(dblJson);

    // URL-encoded
    const urlVal = encodeURIComponent(val);
    tokens.add(urlVal);
    tokens.add(urlVal.replace(/%20/g, "+"));

    // URL-encoded of JSON-escaped
    const urlJson = encodeURIComponent(jsonVal);
    tokens.add(urlJson);
    tokens.add(urlJson.replace(/%20/g, "+"));

    // URL-encoded of double JSON-escaped
    const urlDblJson = encodeURIComponent(dblJson);
    tokens.add(urlDblJson);
    tokens.add(urlDblJson.replace(/%20/g, "+"));

    // Filter out trivial tokens (empty or whitespace)
    return Array.from(tokens).filter((t) => t.length > 0);
  }
```

- **Aturan Normalisasi**:
  1. Melakukan `.trim()` pada string nilai entitas asli.
  2. Membangun representasi serialisasi berlapis: nilai mentah (*raw*), *JSON-escaped*, *double JSON-escaped*, *URL-encoded*, serta kombinasi spasi `%20` $\leftrightarrow$ `+`.
- **Panjang Minimum Token**:
  Filter akhir hanya menyaring token tidak kosong: `filter((t) => t.length > 0)`. **Tidak terdapat batas ambang panjang minimum token** (misalnya $\ge 3$ atau $\ge 4$). Semua string dengan panjang $\ge 1$ karakter diizinkan lolos sebagai token residu.
- **Format Persis Placeholder yang Digunakan**:
  `{{TYPE_INDEX}}` (misalnya: `{{NIK_1}}`, `{{PERSON_1}}`, `{{EMAIL_1}}`, `{{PHONE_1}}`, `{{CARD_1}}`, `{{NPWP_1}}`, `{{ADDRESS_1}}`).

### (b) Daftar String yang Rawan Bertabrakan dengan Sintaks Placeholder
Karena pengecekan residu menggunakan operator substring mentah `rewrittenBody.includes(token)`, string apa pun yang terdeteksi sebagai entitas dan merupakan substring dari struktur nama placeholder akan memicu pembatalan *fail-closed*:

| Placeholder Sasaran | Substring Rawan Bertabrakan (Panjang $\ge 2$) | Potensi Muncul pada Teks Bahasa Indonesia |
| :--- | :--- | :--- |
| `{{NIK_n}}` | `"NIK"`, `"NI"`, `"IK"` | **Tinggi**: Kata `"NIK"` sering muncul dalam kalimat percakapan dan rentan dideteksi sebagai *False Positive* `PERSON` oleh model NER. |
| `{{PERSON_n}}` | `"PERSON"`, `"PERSO"`, `"ERSON"`, `"PER"`, `"SON"`, `"PE"`, `"ON"` | Sedang: Kata pinjaman bahasa Inggris atau singkatan. |
| `{{EMAIL_n}}` | `"EMAIL"`, `"MAIL"`, `"EMA"` | **Tinggi**: Kata `"EMAIL"` dan `"mail"` sangat umum dalam instruksi/percakapan. |
| `{{PHONE_n}}` | `"PHONE"`, `"HON"`, `"ONE"` | Sedang: Kata `"phone"` dan kata numerik bahasa Inggris `"one"`. |
| `{{CARD_n}}` | `"CARD"`, `"CAR"`, `"ARD"` | Sedang: Kata `"card"` dan `"car"`. |
| `{{NPWP_n}}` | `"NPWP"`, `"NPW"`, `"PWP"` | **Tinggi**: Kata singkatan `"NPWP"` umum dalam konteks perpajakan Indonesia. |
| `{{ADDRESS_n}}` | `"ADDRESS"`, `"ADD"`, `"DRESS"` | Sedang: Kata `"address"` atau istilah pakaian `"dress"`. |

---

## 7. Audit Seluruh Berkas Mentah E2E di Repositori

Pemeriksaan komparatif dengan skrip otomatis terhadap seluruh berkas evaluasi E2E yang tersimpan di repositori menghasilkan ringkasan berikut:

| No | Dataset / Evaluasi | Berkas Data Mentah | Total Entitas / Kasus Uji | Jumlah Prompt Gagal `RESIDUE_AFTER_REWRITE` | Status |
| :-: | :--- | :--- | :---: | :---: | :---: |
| 1 | **S2 DEV (Mode B)** | [`reports/s2_e2e_per_entity.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/s2_e2e_per_entity.json) | 508 entitas (608 audit records) | **0** | Bersih (100% lolos E2E) |
| 2 | **S2 TEST-3 (Mode B)** | [`reports/s2_e2e_per_entity.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/s2_e2e_per_entity.json) | 492 entitas (592 audit records) | **0** | Bersih (100% lolos E2E) |
| 3 | **S5 Network Privacy Capture** | [`reports/s5_raw_hits_v2.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/s5_raw_hits_v2.json) | 50 prompt (76 nilai sintetis) | **0** | Bersih (100% lolos E2E) |
| 4 | **Kontrol Negatif (Decoy)** | [`reports/structured_realistic_summary.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/structured_realistic_summary.json) | 100 prompt kontrol | **0** | Bersih (0 diblokir E2E) |
| 5 | **S1 Passthrough (Mode A)** | [`reports/s1_mode_a_500_benchmark.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/s1_mode_a_500_benchmark.json) | 500 prompt passthrough | **0** | Bersih (Mode A passthrough) |
| 6 | **Himpunan Realistis 500 (Mode B)** | [`reports/structured_realistic_per_entity.json`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/reports/structured_realistic_per_entity.json) | 400 prompt positif (720 entitas) | **7** | `sr_002`, `006`, `010`, `014`, `018`, `346`, `394` |

---

## 8. Evaluasi Kasus Residu Sungguhan vs Tabrakan Nama Placeholder

> [!IMPORTANT]
> **Pernyataan Tegas**: Dari seluruh berkas data mentah evaluasi E2E yang tersimpan di repositori ini, **TIDAK ADA SATU PUN KASUS `RESIDUE_AFTER_REWRITE` YANG BUKAN AKIBAT TABRAKAN NAMA PLACEHOLDER**.
>
> Tepat **7 dari 7 kasus (100.0%)** kegagalan `RESIDUE_AFTER_REWRITE` yang terjadi adalah akibat tabrakan langsung antara nilai entitas *False Positive* Presidio (`entity_value: "NIK"`) dengan tag nama placeholder (`{{NIK_1}}`) di dalam *rewritten body*. 
>
> **Jumlah kasus residu sungguhan (kebocoran nilai sensitif asli yang gagal disanitasi lalu tertahan oleh residu) adalah TEPAT 0 KASUS (NOL)**.
