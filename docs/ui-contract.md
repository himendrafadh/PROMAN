# Kontrak Antarmuka UI (UI Contract) - AI-PromptSecurity

Dokumen ini mendefinisikan kontrak antarmuka antara logika inti ekstensi browser MV3 (*Extension Core Logic*) dan antarmuka pengguna (*User Interface*).

---

## 1. Pembagian Peran dan Batasan Pengembang (Teammate Boundaries)

1. **Ranah Rekan Tim**:
   - Rekan tim **hanya mengubah berkas di dalam direktori `ui/`** (seperti membuat komponen visual, dialog konfirmasi, banner, atau styling).
   - Antarmuka dan tanda tangan fungsi pada `ui/adapter.js` **TIDAK BOLEH DIUBAH** karena logika inti ekstensi bergantung penuh pada fungsi-fungsi tersebut.
2. **Isolasi Shadow DOM**:
   - Seluruh elemen visual UI (panel pratinjau, modal, notifikasi banner) **wajib dirender di dalam Shadow DOM** tertutup (`attachShadow({ mode: 'closed' })` atau `mode: 'open'`) agar gaya CSS host halaman AI (ChatGPT, Gemini, Claude) tidak bocor ke UI ekstensi, dan gaya UI ekstensi tidak merusak tampilan situs AI.
3. **Kerahasiaan Data & Audit Log**:
   - Komponen UI **DILARANG KERAS mencatat teks prompt asli, nilai entitas sensitif penuh, atau tabel pemetaan ke konsol browser** (`console.log`, `console.warn`, `console.error`, dsb.).
   - Komponen UI **DILARANG KERAS menyimpan tabel pemetaan (*mapping*) ke disk** (`localStorage`, `sessionStorage`, `IndexedDB`, `chrome.storage`, cookies, dsb.). Semua status sensitif berada di memori per sesi tab.

---

## 2. Spesifikasi Antarmuka Adaptor (`ui/adapter.js`)

Logika inti hanya berkomunikasi dengan lapisan tampilan melalui adaptor seragam di `extension/ui/adapter.js`:

### A. `showPreview({ entities, mode }) -> Promise<'send' | 'cancel'>`
* **Deskripsi**: Dipanggil ketika entitas sensitif terdeteksi pada prompt pengguna sebelum request dikirim ke AI. Menampilkan panel konfirmasi pratinjau ke pengguna.
* **Parameter**:
  * `entities`: Larik objek entitas yang telah disaring dari tumpang tindih rentang (*deduplicated*):
    ```typescript
    Array<{
      type: string;           // Contoh: "PERSON", "EMAIL", "NIK", "PHONE", "NPWP", "ADDRESS"
      placeholder: string;    // Contoh: "{{PERSON_1}}", "{{EMAIL_1}}"
      preview_text: string;   // Versi tersamarkan/terpotong (contoh: "B***o", "3171***0123").
                              // NILAI ASLI PENUH TIDAK PERNAH DIKIRIM KE UI.
    }>
    ```
  * `mode`: Mode pratinjau, string opsional (misal: `"standard"`).
* **Return**:
  * Mengembalikan `Promise` yang me-resolve ke string:
    * `'send'`: Pengguna menyetujui pengiriman prompt tersanitasi (*masked_text*).
    * `'cancel'`: Pengguna membatalkan pengiriman. Permintaan fetch ke server AI akan dibatalkan seketika tanpa ada request keluar.

### B. `showBlockedBanner(reason)`
* **Deskripsi**: Dipanggil saat mekanisme *fail-closed* terpicu (contoh: backend mati/timeout, nilai entitas asli masih terdeteksi di payload setelah rewriting, atau kesalahan serialisasi).
* **Parameter**:
  * `reason`: String alasan pemblokiran yang aman untuk ditampilkan ke pengguna (contoh: `"Backend sanitasi tidak merespons"` atau `"Verifikasi integritas payload gagal: pengiriman dibatalkan demi keamanan data."`).

### C. `setStatus(status)`
* **Deskripsi**: Memperbarui status operasional ekstensi pada indikator antarmuka.
* **Parameter**:
  * `status`: `'active' | 'off' | 'error'`.

---

## 3. Resolusi Duplikasi Rentang Entitas (Span Deduplication)

Sesuai aturan keamanan fail-closed, **LOGIKA INTI menghapus duplikasi entitas pada rentang yang sama sebelum memanggil `showPreview`**.
* Contoh kasus: Rentang string 16 digit terdeteksi sebagai `ID_NIK` (skor 0.60) sekaligus `ID_NPWP` (skor 0.60).
* Logika inti akan memilih entitas dengan skor probabilitas tertinggi, atau memilih salah satu bila skor identik, sehingga `showPreview` hanya menerima daftar entitas unik non-overlapping.

---

## 4. Atribut Wajib `data-testid` untuk UI Asli

Untuk memastikan pengujian otomatis Playwright dapat memvalidasi komponen UI yang dibuat oleh rekan tim tanpa terikat pada struktur CSS/styling, elemen-elemen berikut **wajib menyertakan atribut `data-testid`**:

| `data-testid` | Elemen | Keterangan |
| :--- | :--- | :--- |
| `preview-panel` | Kontainer dialog panel preview | Kontainer utama modal konfirmasi sanitasi |
| `preview-entity-list` | Kontainer / list entitas | Menampilkan daftar `[type, placeholder, preview_text]` |
| `preview-send` | Tombol 'Kirim' / 'Lanjutkan' | Saat diklik, me-resolve Promise `showPreview` ke `'send'` |
| `preview-cancel` | Tombol 'Batal' | Saat diklik, me-resolve Promise `showPreview` ke `'cancel'` |
| `blocked-banner` | Elemen banner pemblokiran | Ditampilkan saat `showBlockedBanner(reason)` dipanggil |

---

## 5. Stub Tanpa Tampilan (`ui/stub.js`)

Untuk keperluan pengujian otomatis fungsional (headless tanpa ketergantungan render visual), disediakan implementasi stub di `extension/ui/stub.js`:
* Menyimpan semua panggilan ke array `window.__AIPS_TEST__.events`.
* Mengambil keputusan preview dari hook uji `window.__AIPS_TEST__.decision` (default `'send'`, dapat disetel `'cancel'`).
* Tanpa elemen markup DOM dan tanpa CSS styling.
