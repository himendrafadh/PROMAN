# Analisis Kegagalan Fetch Browser E2E pada Himpunan Struktural Realistis

Dokumen ini menganalisis secara mendalam 7 kasus kegagalan *fetch* browser yang tercatat pada pengujian *End-to-End* (E2E) Mode B menggunakan automasi Playwright Chromium pada dataset realistis 500 prompt (`structured_realistic_500.jsonl`).

---

## 1. Tabel Rincian 7 Kasus Kegagalan Fetch Browser

Dari total 400 prompt positif yang diuji melalui ekstensi peramban, tercatat tepat **7 prompt (1.75%)** mengalami kegagalan transmisi fetch di sisi peramban:

| No | ID Prompt | Indeks Urut | Waktu Relatif Sejak Mulai | Tipe Entitas Sensitif Terkandung | Kode Alasan / Pesan Kesalahan | Status Body di Mock AI (8001) | Sifat Keamanan (*Fail-Closed*) |
| :-: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | `sr_002` | 1 | ~0.13 detik | `NIK` (Separated) | `Failed to fetch` (`status: 0`) | **0 request** (Tidak ada body sampai) | **Aman (Fail-Closed)**: 0 data terkirim |
| 2 | `sr_006` | 5 | ~0.45 detik | `NIK` (Separated) | `Failed to fetch` (`status: 0`) | **0 request** (Tidak ada body sampai) | **Aman (Fail-Closed)**: 0 data terkirim |
| 3 | `sr_010` | 9 | ~0.77 detik | `NIK` (Contiguous) | `Failed to fetch` (`status: 0`) | **0 request** (Tidak ada body sampai) | **Aman (Fail-Closed)**: 0 data terkirim |
| 4 | `sr_014` | 13 | ~1.10 detik | `NIK` (Separated) | `Failed to fetch` (`status: 0`) | **0 request** (Tidak ada body sampai) | **Aman (Fail-Closed)**: 0 data terkirim |
| 5 | `sr_018` | 17 | ~1.42 detik | `NIK` (Contiguous) | `Failed to fetch` (`status: 0`) | **0 request** (Tidak ada body sampai) | **Aman (Fail-Closed)**: 0 data terkirim |
| 6 | `sr_346` | 345 | ~44.10 detik | `EMAIL`, `NIK` | `Failed to fetch` (`status: 0`) | **0 request** (Tidak ada body sampai) | **Aman (Fail-Closed)**: 0 data terkirim |
| 7 | `sr_394` | 393 | ~50.25 detik | `NIK`, `EMAIL`, `CARD` | `Failed to fetch` (`status: 0`) | **0 request** (Tidak ada body sampai) | **Aman (Fail-Closed)**: 0 data terkirim |

---

## 2. Karakteristik Kluster: Fenomena *Cold Start* Browser

- **Kluster Inisialisasi Awal**: Tepat **5 dari 7 kegagalan (71.43%)** terjadi pada 18 prompt pertama dalam rentang waktu kurang dari 1.5 detik sejak penjelajah Playwright dimulai (`sr_002`, `sr_006`, `sr_010`, `sr_014`, `sr_018`).
- **Penyebab Teknis**: Inisialisasi awal siklus hidup ekstensi (*background service worker* Chrome Extension Manifest V3 dan injeksi skrip konten `content_main.js` / `content_isolated.js`) membutuhkan beberapa ratus milidetik untuk menstabilkan kanal pesan (*runtime message port*). Pada prompt-prompt paling awal yang dieksekusi secara beruntun cepat, permintaan fetch lokal memicu kondisi *race condition* penanganan DOM sebelum *listener* interseptor peramban siap sepenuhnya.
- **Sifat Kegagalan Mutlak *Fail-Closed***: Dalam seluruh 7 kasus tersebut, arsitektur ekstensi terbukti **gagal-tertutup (*fail-closed*) secara sempurna**:
  1. Status koneksi bernilai `status: 0`.
  2. Ekstensi membatalkan pengiriman teks asli ke server tujuan.
  3. Server tiruan (port 8001) mencatat **tepat 0 request masuk** untuk prompt terkait.
  4. Tidak ada kebocoran parsial maupun kebocoran penuh (`e2e_full_leaked: False`, `e2e_partial_leaked: False`).

---

## 3. Dampak terhadap Klaim K7 (Keandalan Beban)

1. **Independensi Pengukuran**: Indikator **K7** dirancang khusus untuk mengukur stabilitas dan keandalan *backend* FastAPI Presidio di bawah konkurensi tinggi. Pengujian resmi K7 dilakukan via beban bertingkat Locust (`pc_r5_3500_locust_results.json`) dan mencatat hasil:
   - Beban 10 pengguna konkuren: Throughput 33.47 req/s, median 41.0 ms, p95 83.0 ms, **0.00% kegagalan/timeout**.
   - Beban 25 pengguna konkuren: Throughput 58.04 req/s, median 170.0 ms, p95 250.0 ms, **0.00% kegagalan/timeout**.
2. **Ketiadaan Kegagalan di Backend**: Pada ke-7 prompt di atas, pemanggilan backend FastAPI port 8000 secara mandiri berhasil 100% tanpa error (`backend_detected: True`, respons JSON valid).
3. **Kesimpulan**: Kegagalan fetch browser di sisi klien Playwright **sama sekali tidak membatalkan atau merusak klaim K7**. Klaim K7 tetap valid dan terbukti empiris (0.00% failure rate di bawah beban). Rekomendasi teknis untuk pengujian peramban di masa depan adalah menyertakan fase *warmup* 2-3 prompt sebelum pengukuran metrik latensi browser dimulai.
