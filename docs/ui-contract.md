# Kontrak Antarmuka UI (UI Contract) - AI-PromptSecurity (Versi 1.1 Warn-Enabled)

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

### Implementasi Adaptor untuk Kebijakan Warn dengan Keputusan Pengguna (Q1) - Sudah Diterapkan (Versi Kontrak 1.1)

Sesuai kutipan draf **Q1** (*B.1 hal. 5 & A.6 hal. 3*):
> *"Kebijakan tindakan dibagi tiga: mask (data terstruktur dan identitas), warn (dokumen internal atau kode terdeteksi, pengguna memutuskan), dan block (kredensial atau rahasia bernilai tinggi)."*

Sesuai otorisasi perubahan aditif minimum pada Tahap 8 Butir 1, dukungan penerusan `warnings` **telah diterapkan** pada `extension/ui/adapter.js` dan `extension/ui/stub.js`:

1. **Penerusan Argumen pada `extension/ui/adapter.js` (Sudah Diterapkan)**:
   ```javascript
   async showPreview({ entities, mode = "standard", warnings = [] } = {}) {
     ...
     return impl.showPreview({
       entities: safePreviewList,
       mode,
       warnings: Array.isArray(warnings) ? warnings : []
     });
   }
   ```
   * **Kompatibilitas Mundur**: Implementasi UI lama atau tiruan (*dummy*) yang hanya menerima `{ entities, mode }` tetap berfungsi normal tanpa error karena JavaScript mengabaikan properti objek tambahan.

2. **Dukungan Pengujian pada `extension/ui/stub.js` (Sudah Diterapkan)**:
   * Menampilkan dialog/banner peringatan kuning dengan penanda visual `⚠️ Peringatan AI-PromptSecurity`, daftar kode peringatan, tombol **Kirim** (`#aips-stub-btn-send` / `data-testid="preview-send"`), dan tombol **Batal** (`#aips-stub-btn-cancel` / `data-testid="preview-cancel"`).
   * **Mode Interaktif Bawaan (*Default Interactive Decision*)**: Jika `warnings` tidak kosong dan tidak ada hook uji eksplisit (`window.__aipsStubDecision` dan `window.__AIPS_TEST__.decision` bernilai `undefined`), stub secara otomatis mengaktifkan mode interaktif yang menunggu keputusan sungguhan dari klik tombol pengguna (**Kirim** -> `'send'`, **Batal** -> `'cancel'`).
   * **Hook Pengujian Otomatis**: Menyediakan hook eksplisit `window.__aipsStubDecision` dan `window.__AIPS_TEST__.decision` (nilai: `'send'`, `'cancel'`, atau `'interactive'`). Bila hook eksplisit ini disetel, stub segera mengeksekusi aksi yang dikonfigurasi tanpa menunggu interaksi manual.
   * **Prompt Tanpa Warnings**: Jika `warnings` kosong dan tidak ada hook disetel, stub segera melanjutkan pengiriman (`'send'`) secara non-blocking (*pass-through*).

3. **Kewajiban Implementasi UI Baru (Raihan)**:
   * **WAJIB Menampilkan Warnings**: Komponen modal baru yang dibuat Raihan **wajib** memeriksa array `warnings`. Jika `warnings.length > 0`, UI wajib menampilkan tanda/kartu peringatan kuning bahwa dokumen internal atau kode terdeteksi.
   * **WAJIB Mengembalikan Keputusan Pengguna**:
     - **Batal (*Cancel*)**: Mengembalikan Promise resolved ke `'cancel'`. Ekstensi memblokir pengiriman dengan kode alasan `USER_CANCELLED`.
     - **Setuju (*Send*)**: Mengembalikan Promise resolved ke `'send'`. Ekstensi meneruskan `masked_text` ke LLM.
   * **Tanpa Peringatan & Tanpa PII**: Jika `warnings` kosong dan tidak ada entitas PII, pengiriman berlangsung otomatis (*pass-through*) tanpa dialog.

### B. `showBlockedBanner(reason)`
* **Deskripsi**: Dipanggil saat mekanisme *fail-closed* terpicu. Parameter `reason` menggunakan kode string tetap terstandarisasi.
* **Kode Alasan Blokir Tetap & Pesan Rekomendasi**:
  | Kode Alasan | Deskripsi Pemicu | Pesan UI yang Dianjurkan (*Proposed Message*) |
  | :--- | :--- | :--- |
  | `BACKEND_DOWN` | Backend sanitasi (`http://127.0.0.1:8000/sanitize`) tidak dapat dihubungi, mengalami batas waktu (*timeout*), atau mengembalikan status HTTP 5xx/error jaringan. | "Layanan sanitasi lokal tidak aktif. Request dibatalkan demi keamanan." |
  | `PROMPT_NOT_FOUND_IN_BODY` | Teks prompt yang dibaca dari editor tidak ditemukan pada body permintaan keluar dalam format serialisasi apa pun saat penggantian string. | "Gagal memverifikasi isi prompt pada payload request. Pengiriman dibatalkan." |
  | `RESIDUE_AFTER_REWRITE` | Nilai entitas sensitif asli (dalam bentuk mentah, JSON-escaped, maupun URL-encoded) masih terdeteksi pada payload setelah penulisan ulang selesai (verifikasi *fail-closed*). | "Sisa data sensitif terdeteksi setelah penulisan ulang. Request dibatalkan demi privasi." |
  | `USER_CANCELLED` | Pengguna memilih opsi batalkan (*cancel*) pada panel pratinjau konfirmasi. | "Pengiriman prompt dibatalkan oleh pengguna." |
  | `INVALID_BACKEND_RESPONSE` | Backend merespons status 200 tetapi struktur JSON tidak memuat `masked_text` atau korup. | "Respon backend tidak valid. Request dibatalkan." |
  | `SECRET_BLOCKED` | Backend kebijakan keamanan mendeteksi kredensial, token akses, atau API key berisiko tinggi (`policy_actions: block`). | "Pengiriman dibatalkan: Terdeteksi kredensial atau rahasia sensitif (API key / token akses) yang dilarang dikirim ke AI eksternal." |
  | `XHR_TRIPWIRE_TRIGGERED` | Permintaan keluar dikirim menggunakan protokol `XMLHttpRequest` (XHR), yang diblokir demi keamanan fail-closed. | "Pengiriman dibatalkan: Aplikasi web menggunakan transmisi lama (XMLHttpRequest) yang tidak didukung pipeline isolasi stream." |

* **Penanganan Kode Alasan Tidak Dikenal (*Unknown Reason Handling*)**:
  Jika komponen UI menerima kode alasan di luar tabel di atas (misalnya pembaruan kode di masa depan), komponen UI **WAJIB menyediakan fallback pesan umum** dan **DILARANG melempar exception tak tertangani**:
  * Pesan Fallback: `"Pengiriman prompt dibatalkan demi keamanan privasi (Kode: ${reason || 'UNKNOWN_ERROR'})."`

### C. `setStatus(status)`
* **Deskripsi**: Memperbarui status operasional ekstensi pada indikator antarmuka.
* **Parameter**:
  * `status`: `'active' | 'off' | 'error'`.

---

## 3. Perilaku Pass-Through (Pengiriman Tanpa Perubahan)

Logika ekstensi menerapkan aturan pass-through tegas tanpa interferensi pada kondisi non-PII:
1. **Prompt Tanpa Entitas Sensitif**:
   Bila backend `/sanitize` mengembalikan 0 entitas (`extracted_entities: []` atau `mapping` kosong dan `masked_text === original_text`), request diteruskan ke server AI **100% tanpa perubahan (*unmodified pass-through*)** dan dialog konfirmasi pratinjau tidak dimunculkan.
2. **Request Non-Prompt**:
   Permintaan jaringan yang bukan pengiriman prompt chat (misalnya polling latar belakang, telemetri, aset statis, atau permintaan GET) lewat secara transparan tanpa intersepsi body.

---

## 4. Resolusi Duplikasi Rentang Entitas (Span Deduplication)

Sesuai aturan keamanan fail-closed, **LOGIKA INTI menghapus duplikasi entitas pada rentang yang sama sebelum memanggil `showPreview`**.
* Contoh kasus: Rentang string 16 digit terdeteksi sebagai `ID_NIK` (skor 0.60) sekaligus `ID_NPWP` (skor 0.85).
* Logika inti akan memilih entitas dengan skor probabilitas tertinggi, atau memilih salah satu bila skor identik, sehingga `showPreview` hanya menerima daftar entitas unik non-overlapping.

---

## 5. Mode Debug Audit Log (`chrome.storage`)

Ekstensi menyediakan flag debug opsional:
* Kunci penyimpanan: `{ aips_debug: boolean }` pada `chrome.storage.local` (default: `false`).
* Ketika aktif (`true`), ekstensi mencatat metrik operasional ke konsol browser dengan format strictly numerik dan kode alasan:
  ```json
  [AIPS Debug] {"sent": 5, "replaced": 3, "blocked": {"BACKEND_DOWN": 0, "RESIDUE_AFTER_REWRITE": 0, ...}}
  ```
* **Jaminan Keamanan**: Flag debug **TIDAK PERNAH mencatat teks prompt asli, nilai entitas sensitif, atau tabel pemetaan placeholder** ke konsol.

---

## 6. Atribut Wajib `data-testid` untuk UI Asli

Untuk memastikan pengujian otomatis Playwright dapat memvalidasi komponen UI yang dibuat oleh rekan tim tanpa terikat pada struktur CSS/styling, elemen-elemen berikut **wajib menyertakan atribut `data-testid`**:

| `data-testid` | Elemen | Keterangan |
| :--- | :--- | :--- |
| `preview-panel` | Kontainer dialog panel preview | Kontainer utama modal konfirmasi sanitasi |
| `preview-entity-list` | Kontainer / list entitas | Menampilkan daftar `[type, placeholder, preview_text]` |
| `preview-send` | Tombol 'Kirim' / 'Lanjutkan' | Saat diklik, me-resolve Promise `showPreview` ke `'send'` |
| `preview-cancel` | Tombol 'Batal' | Saat diklik, me-resolve Promise `showPreview` ke `'cancel'` |
| `blocked-banner` | Elemen banner pemblokiran | Ditampilkan saat `showBlockedBanner(reason)` dipanggil |

---

## 7. Stub Tanpa Tampilan (`ui/stub.js`)

Untuk keperluan pengujian otomatis fungsional (headless tanpa ketergantungan render visual), disediakan implementasi stub di `extension/ui/stub.js`:
* Menyimpan semua panggilan ke array `window.__AIPS_TEST__.events`.
* Mengambil keputusan preview dari hook uji `window.__aipsStubDecision` atau `window.__AIPS_TEST__.decision` (nilai: `'send'`, `'cancel'`, `'interactive'`).
* **Keputusan Interaktif**: Bila `warnings` tidak kosong dan tidak ada hook uji yang disetel, stub menampilkan banner peringatan `#aips-stub-warning-banner` dan menunggu klik pada tombol **Kirim** (`#aips-stub-btn-send`) atau **Batal** (`#aips-stub-btn-cancel`).
* Bila `warnings` kosong dan tidak ada hook disetel, stub segera mengembalikan `'send'` untuk alur pass-through.
* Mendukung rendering DOM banner stub untuk assertion Playwright (`#aips-stub-warning-banner`, `#aips-stub-dialog-title`, `#aips-stub-warning-list`).




---



## 8. Kontrak Konfigurasi Popup & Status Operasional (`chrome.storage.local`)

Untuk mendukung sakelar kontrol pada popup ekstensi, logika ekstensi membaca dua kunci konfigurasi boolean dari `chrome.storage.local`:

1. **`aips_enabled`** (`boolean`, default: `true`): Sakelar utama proteksi ekstensi.
2. **`aips_restore`** (`boolean`, default: `true`): Sakelar pemulihan desanitasi (*desanitization stream & DOM restoration*).

### Tiga Keadaan Operasional (*Operational States*)

| Keadaan / Mode | `aips_enabled` | `aips_restore` | Perilaku Ekstensi |
| :--- | :---: | :---: | :--- |
| **Mode B** (Default / Proteksi Penuh) | `true` | `true` | **Sanitasi aktif, penulisan ulang aktif, pemulihan aktif**: Prompt disanitasi sebelum dikirim ke AI, dan placeholder dipulihkan kembali ke nilai asli secara transparan pada respons stream dan elemen DOM tampilan. |
| **Mode B-ketat** (Sanitasi Saja Tanpa Pemulihan) | `true` | `false` | **Sanitasi aktif, penulisan ulang aktif, pemulihan MATI**: Prompt disanitasi sebelum dikirim ke AI, penomoran konsisten per percakapan tetap berjalan, namun pemulihan respons dimatikan sepenuhnya (tanpa TransformStream desanitasi dan tanpa manipulasi DOM). Teks respons AI menampilkan placeholder mentah apa adanya. |
| **Mode A** (Passthrough / Nonaktif) | `false` | *(diabaikan)* | **Ekstensi passthrough total**: Tidak ada penulisan ulang, tidak memanggil endpoint `/sanitize`, dan tidak ada pemulihan respons. Seluruh request keluar diteruskan 100% utuh apa adanya. `aips_enabled = false` secara hierarkis mengalahkan `aips_restore`. |

### Ketentuan Teknis & Keamanan:
- **Sinkronisasi Dinamis**: Perubahan nilai pada `chrome.storage.local` didengar via `chrome.storage.onChanged` dan langsung berlaku pada permintaan (*fetch*) berikutnya tanpa perlu memuat ulang (*reload*) halaman.
- **Kerahasiaan Data**: Kunci konfigurasi pada `chrome.storage.local` hanya boleh bernilai boolean murni. Dilarang keras mencatat atau menyimpan teks prompt asli, nilai entitas sensitif, atau tabel pemetaan (*mapping*) ke storage.
---

## 9. Kontrak Notifikasi Peringatan (*Warnings Contract Event*)

Untuk mendeteksi kondisi prompt non-fatal yang berpotensi memiliki risiko kebocoran konteks (seperti blok kode terpagar atau kata kunci rahasia internal) tanpa mengubah alur sanitasi entitas utama:

1. **Backend `/sanitize` Response**:
   Backend menyertakan larik string `warnings` pada payload respons:
   ```json
   {
     "original_text": "...",
     "masked_text": "...",
     "extracted_entities": [...],
     "warnings": ["CODE_FENCE", "INTERNAL_KEYWORD"]
   }
   ```
   * **`CODE_FENCE`**: Terdeteksi saat prompt memuat pagar kode tiga tanda aksen kubur (*triple backticks* ` ``` `).
   * **`INTERNAL_KEYWORD`**: Terdeteksi saat prompt memuat kata kunci pembatasan internal (seperti `CONFIDENTIAL`, `INTERNAL_ONLY`, `RESTRICTED`, `PROPRIETARY`, `TOP_SECRET`, atau `INTERNAL_KEYWORD`).
   * **Integritas Masking**: Kehadiran peringatan **TIDAK MENGUBAH** isi `masked_text` maupun logika masking entitas sensitif.

2. **Event Kontrak UI Ekstensi (`aips:warnings`)**:
   Logika ekstensi meneruskan daftar peringatan ke lapisan antarmuka melalui Custom Event pada objek `window` tanpa menyentuh `extension/ui/adapter.js`:
   * **Nama Event**: `aips:warnings`
   * **Payload Event**:
     ```javascript
     window.addEventListener("aips:warnings", (e) => {
       console.log("Peringatan aktif:", e.detail.warnings); // e.g. ["CODE_FENCE"]
       console.log("Waktu kejadian:", e.detail.timestamp);
     });
     ```
   * **Pencatatan Stub Pengujian**: Pada lingkungan test headless (`ui/stub.js`), event peringatan dicatat pada `window.__AIPS_TEST__.events` dengan format `{ type: "warnings", warnings: [...], timestamp: ... }`.
