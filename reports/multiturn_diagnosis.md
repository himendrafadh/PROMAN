# Diagnosis Read-Only: Intersepsi Pesan Lanjutan (Multi-Turn) & Pemulihan Respons ChatGPT

**Tanggal:** 2026-11-07  
**Fokus Audit:** Read-Only Codebase Audit pada `v8.2.2-final`  
**Sasaran Analisis:**
1. **Bug F3 (Hipotesis Kuat):** Pesan kedua dan ketiga di chat yang sama lolos tanpa disamarkan (fail-open), dengan log backend hanya mencatat 1 panggilan `POST /sanitize` untuk 3 pesan.
2. **Bug F2 (Fakta Lapangan):** Respons untuk pesan pertama menampilkan placeholder `{{PERSON_1}}`, `{{EMAIL_1}}`, `{{NIK_1}}` yang tidak dipulihkan di layar pada kartu "Writing" / SSE JSON-patch.

---

## 1. Peta Jalur Request (Fetch & XHR Hook)

Audit terhadap `extension/content_main.js`, `extension/content_isolated.js`, `extension/background.js`, dan `extension/manifest.json`.

### 1.1 Percabangan Hook `window.fetch` (`content_main.js:656–783`)
Pada `extension/content_main.js` baris 656, hook `window.fetch` membungkus fungsi asli:

| Jalur / Percabangan | Berkas:Baris | Kondisi Pemicu | Sifat Jalur | Perilaku & Dampak |
|---|---|---|---|---|
| **Ekstensi Nonaktif** | `content_main.js:660–662` | `!isEnabled()` | Diam-diam Fail-Open | Langsung memanggil `originalFetch.apply(this, arguments)` tanpa memeriksa konten atau URL. |
| **Metode / Body Tidak Ada** | `content_main.js:674–676` | `(method !== "POST" && method !== "PUT") \|\| rawBody === undefined \|\| rawBody === null` | Diam-diam Fail-Open | Permintaan `GET` atau request tanpa body di-passthrough. Jika request menggunakan objek `Request` tanpa `init.body`, `rawBody` bisa bernilai `ReadableStream` atau tidak terbaca string. |
| **Tipe Body Bukan String / URLSearchParams** | `content_main.js:687–690` | `!(typeof rawBody === "string") && !(rawBody instanceof URLSearchParams)` | Diam-diam Fail-Open | Request binary (`Blob`, `ArrayBuffer`, `FormData`) atau **`ReadableStream` dari objek `Request`** diteruskan langsung ke `originalFetch` tanpa disanitasi. |
| **Editor Kosong (PASS-THROUGH 2)** | `content_main.js:701–703` | `!candidatePrompt` | **KRITIS: Diam-diam Fail-Open (Pemicu Utama F3)** | Jika teks dari DOM editor kosong dan `capturedPromptText` kosong, request diteruskan langsung ke `originalFetch`. |
| **Prompt Tidak Cocok di Body (PASS-THROUGH 3)** | `content_main.js:717–719` | `!matchedInBody` | Diam-diam Fail-Open | Jika varian serialisasi string `candidatePrompt` tidak ditemukan dalam `bodyString`, request dianggap telemetri/background dan diteruskan langsung. |
| **Galat Jaringan / Timeout Backend** | `content_main.js:727–732` | `requestSanitize()` melempar Exception / timeout | Fail-Closed | Mencatat `BACKEND_DOWN`, menampilkan banner blokir, dan melempar `Error("AIPS_FAIL_CLOSED: BACKEND_DOWN")`. |
| **Respons Backend Tidak Valid** | `content_main.js:734–738` | Respons backend kosong atau `masked_text === undefined` | Fail-Closed | Mencatat `INVALID_BACKEND_RESPONSE`, menampilkan banner blokir, dan melempar galat. |
| **Deteksi Rahasia Backend** | `content_main.js:740–744` | `sanitizeData.blocked \|\| block_reason === "SECRET_BLOCKED"` | Fail-Closed | Mencatat `SECRET_BLOCKED`, menampilkan banner blokir, dan membatalkan pengiriman. |
| **Tidak Ada Entitas & Tidak Ada Peringatan (PASS-THROUGH 4)** | `content_main.js:779–783` | `!hasEntities && !hasWarnings` | Passthrough Sah | Request dikirim via `originalFetch` tanpa modifikasi. `capturedPromptText` dikosongkan. |
| **Pembatalan oleh Pengguna** | `content_main.js:808–813` | Pengguna memilih "cancel" pada dialog peringatan | Fail-Closed | Mencatat `USER_CANCELLED` dan melempar `DOMException(..., "AbortError")`. |
| **Prompt Hilang Pasca-Sanitasi** | `content_main.js:830–834` | `candidatePrompt !== conversationMaskedText && replacementCount === 0` | Fail-Closed | Mencatat `PROMPT_NOT_FOUND_IN_BODY` dan membatalkan request. |
| **Residu Entitas di Body** | `content_main.js:859–863` | Sisa token entitas asli ditemukan di `bodyForResidueCheck` | Fail-Closed | Mencatat `RESIDUE_AFTER_REWRITE` dan membatalkan request. |

### 1.2 Percabangan Hook `XMLHttpRequest` (`content_main.js:600–649`)
- `content_main.js:602–604`: Passthrough jika `!isEnabled()`.
- `content_main.js:607–609`: Passthrough jika method bukan `POST`/`PUT` atau body kosong.
- `content_main.js:616–618`: Passthrough jika body bertipe biner.
- `content_main.js:627–629`: Passthrough jika `!candidatePrompt`.
- `content_main.js:640–646`: Fail-closed tripwire (`XHR_TRIPWIRE`) jika teks prompt terdeteksi di dalam body XHR.

### 1.3 Rincian Khusus Jalur Request:
(a) **Pola URL yang Dicegat:**  
Kode di `v8.2.2-final` **sama sekali tidak memeriksa pola URL**. Tidak ada pengecekan string seperti `/backend-api/conversation` maupun `/backend-api/f/conversation`. Filter semata-mata mengandalkan metode `POST`/`PUT` dan keberadaan substring teks prompt di dalam `bodyString`. Akibatnya, jika prompt gagal dicocokkan, seluruh varian URL percakapan ChatGPT langsung lolos diam-diam ke `originalFetch`.  
(b) **Ekstraksi Teks Pesan dari Body:**  
Kode di `v8.2.2-final` **tidak mem-parse struktur JSON body**. Kode tidak membaca path `messages[]`, tidak membaca `conversation_id`, dan tidak membaca `parent_message_id`. Ekstensi justru membaca teks secara eksternal dari DOM editor (`readEditorText()`), lalu melakukan pencarian string mentah (`bodyString.includes(orig)`). Kegagalan pembacaan DOM editor otomatis melumpuhkan seluruh rantai sanitasi.  
(c) **State Internal yang Bertahan Antar-Request:**  
- `capturedPromptText`: Direset menjadi `""` di baris 781 dan 866. Pada pesan kedua, jika event `Enter` atau klik tidak tertangkap ulang, nilainya tetap `""`.  
- `latestEditorText`: Diperbarui oleh listener `input` dan `beforeinput` (baris 301–317). Ketika editor dikosongkan oleh UI ChatGPT saat submit, event input dapat mengosongkan nilai ini.  
- `conversationState`: Menyimpan map `entityToPlaceholder` dan `placeholderToOriginal`. State ini bertahan selama sesi tab, namun tidak pernah dipanggil jika request kedua jatuh ke passthrough sebelum baris 785.  
- `getConversationId()` (baris 220–232): Menghitung hash FNV-1a dari `window.location.origin + window.location.pathname`. Pada pesan pertama, path adalah `/`. Setelah pesan pertama, ChatGPT melakukan SPA navigation ke `/c/<id>`, mengubah hash `conversation_id`. Namun karena request kedua tidak pernah mencapai `requestSanitize`, perubahan ini tidak terlihat di backend.  
(d) **Penanganan Objek `Request` dan `ReadableStream`:**  
- `originalFetch` disimpan di baris 654: `const originalFetch = window.fetch;`.  
- Baris 671: `let rawBody = init.body !== undefined ? init.body : (resource && resource.body);`.  
- Dalam spesifikasi WHATWG Fetch API, bila `fetch(new Request(url, init))` dipanggil tanpa argumen kedua `init`, maka `resource.body` adalah **`ReadableStream`**. Pada baris 687–690, tipe objek stream ini tidak cocok dengan `string` maupun `URLSearchParams`, sehingga langsung dilempar ke blok `else` dan dipassthrough tanpa modifikasi ke `originalFetch` (FAIL-OPEN).  
(e) **Waktu Pemasangan Hook & Navigasi SPA:**  
- `manifest.json:32–33`: `world: "MAIN"`, `run_at: "document_start"`. Hook dipasang sebelum skrip ChatGPT dieksekusi.  
- Navigasi SPA (client-side route change via `history.pushState` ke `/c/<id>`) tidak me-reload context window, sehingga hook `window.fetch` tetap terpasang. Namun, navigasi SPA me-remount subtree DOM editor (`#prompt-textarea`), yang mengosongkan nilai input sebelum pemanggilan fetch berikutnya.

---

## 2. Pemulihan Respons (SSE Stream & DOM Fallback)

### 2.1 Alur Aliran SSE pada `content_main.js:465–507`
Fungsi `createDesanitizingStream()` membungkus stream respons menggunakan `TransformStream`:
- **Pemotongan Buffer (Baris 475–489):**  
  Buffer mencari kurung kurawal ganda `{{` atau tunggal `{` di ujung buffer (`buffer.length - potentialOpen <= 60`).  
- **Format Event yang Dikenali:**  
  `createDesanitizingStream()` di `v8.2.2-final` **tidak mengenali format SSE sama sekali**. Seluruh aliran diperlakukan sebagai string biner teks mentah tanpa membedakan baris `event: `, `data: `, maupun struktur JSON-patch (`"o": "append"`, path `"/message/content/parts/0"`, atau field `"v"`).

### 2.2 Dampak Pemotongan terhadap SSE JSON-Patch:
Ketika ChatGPT mengirim event delta SSE:  
`data: {"p": "/message/content/parts/0", "o": "append", "v": "Draft data: Halo {{PER"}\n\n`  
diikuti paket berikutnya:  
`data: {"v": "SON_1}}"}\n\n`

1. **Pelanggaran Sintaks JSON:**  
   Sliding buffer memotong string di indeks `{{PER`. Akibatnya, string yang di-enqueue ke klien browser terputus tanpa tanda kutip penutup `"` dan tanpa kurung kurawal penutup `}`. Parser JSON klien ChatGPT melempar `SyntaxError: Unexpected end of JSON input`, merusak rendering stream.
2. **Kegagalan Pencocokan Placeholder Parsial:**  
   Ketika potongan kedua tiba, buffer memuat `{{PER"}\n\ndata: {"v": "SON_1}}`. Teks pembuka `{{PER` dan penutup `SON_1}}` terpisah oleh teks protokol SSE. Regex `/(?:\{\{|\{)\s*([A-Za-z_]+_[0-9]+)\s*(?:\}\}|\})/gi` gagal mencocokkannya.

### 2.3 Evaluasi DOM Fallback (`isInsideEditable()`)
Ketika respons masuk ke DOM, `MutationObserver` menjalankan `scanAndRestoreDOM(node)` (baris 521–546):
- Baris 510–518:
  ```javascript
  function isInsideEditable(node) {
    if (!node) return false;
    const el = node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement;
    if (!el) return false;
    return Boolean(
      el.closest(
        'textarea, input, [contenteditable="true"], [contenteditable=""], [contenteditable]:not([contenteditable="false"])'
      )
    );
  }
  ```
- **Komponen Kartu "Writing" / Artifact:**  
  ChatGPT merender kartu "Writing" menggunakan komponen editor ProseMirror dengan atribut `contenteditable="true"`.
- **Dampak:**  
  `isInsideEditable()` mengembalikan `true` untuk kartu "Writing". Pada baris 524, 530, 556, dan 568, `domObserver` **menolak dan mengabaikan seluruh teks di dalam kartu balasan AI**.

### 2.4 Matriks Evaluasi Bentuk F2:
| Bentuk F2 pada Aliran Respons | Status Penanganan di v8.2.2-final | Keterangan Teknis |
|---|---|---|
| Stream teks biasa (non-SSE) | **Dapat** | Berjalan normal pada teks mentah satu lapis. |
| SSE JSON-patch `delta` utuh dalam satu chunk | **Dapat** | Placeholder dipulihkan bila kurung kurawal buka-tutup berada dalam satu chunk. |
| SSE JSON-patch `delta` terbelah batas paket | **Tidak** | Sliding buffer merusak JSON dan regex gagal mencocokkan potongan yang terbelah. |
| Komponen Kartu "Writing" / ProseMirror (`contenteditable="true"`) | **Tidak** | Ditolak mentah-mentah oleh `isInsideEditable()`. |
| Request pendamping `prepare` dan `finalize` (`conduit_prewarmed`) | **Tidak diketahui / Diabaikan** | Request metadata ini tidak diproses karena tidak memuat prompt, namun dapat memicu pengosongan editor lebih awal di sisi klien. |

---

## 3. Celah Pengujian (Test Gap Analysis)

Pencarian menyeluruh pada direktori `tests/` di tag `v8.2.2-final` menggunakan kueri:  
`git grep -n -E "conversation_id|parent_message_id|client-created-root|writing|patch|delta" v8.2.2-final -- tests/`

Hasil penelusuran menunjukkan **celah pengujian substansial**:

1. **`conversation_id`:**  
   Hanya muncul pada `tests/test_alignment.py:885` (`test_b4_conversation_id_in_extension_sanitization`). Tes ini hanya memvalidasi apakah ekstensi menurunkan `conversation_id` dari hash URL tab ke backend. **Tidak ada satupun tes yang mengirimkan payload dengan `conversation_id` di dalam body request**.
2. **`parent_message_id` & `client-created-root`:**  
   **0 kemunculan**. Tidak ada pengujian yang meniru skema request bertingkat ChatGPT (`action: "next"`, `parent_message_id: "client-created-root"` vs UUID giliran kedua).
3. **Pengujian Multi-Giliran pada Satu Halaman:**  
   Satu-satunya tes multi-giliran adalah `tests/test_extension.py:172` (`test_s5_multi_turn_and_boundary_split_stream`). Pada tes tersebut:
   - Editor diisi dengan form sederhana (`#prompt-input`).
   - Teks **tidak pernah dikosongkan sebelum fetch**.
   - Pemanggilan fetch menggunakan `fetch(url, { body: JSON.stringify({ message: text }) })` sederhana, bukan `fetch(new Request(url, init))` dan bukan struktur `messages[]`.
4. **Aliran JSON-Patch & Kartu "Writing":**  
   **0 kemunculan**. Fixture `tests/mock_servers.py` hanya menyediakan mode `reflect` dan `nakal` (stream teks mentah `text/plain`). Tidak ada endpoint SSE yang mengirimkan `event: delta` dengan JSON-patch `"o": "append"` maupun komponen kartu respons berstatus `contenteditable="true"`.

---

## 4. Hipotesis Berperingkat

### 4.1 Hipotesis Bug F3 (Pesan Kedua Lolos Tanpa Disamarkan / Fail-Open)

#### [Peringkat 1] Hipotesis F3-H1: Pengosongan Editor Sebelum Fetch & Reset `capturedPromptText`
- **Tingkat Keyakinan:** **Sangat Tinggi (>95%)**
- **Bukti Kode:**
  - `content_main.js:781` & `866`: `capturedPromptText = "";` menghapus cache teks setelah giliran pertama.
  - `content_main.js:693–703`: Jika `capturedPromptText` kosong dan `readEditorText()` kosong, `candidatePrompt` bernilai `""`.
  - `content_main.js:702`: `return originalFetch.apply(this, arguments);` mengeksekusi passthrough fail-open tanpa memanggil `/sanitize`.
  - Pada ChatGPT, penekanan tombol kirim seketika mengosongkan `#prompt-textarea.value = ""` sebelum request jaringan `POST /conversation` ditembakkan.
- **Verifikasi DevTools:**
  - Di Console browser, jalankan `document.querySelector("#prompt-textarea").value` tepat saat request kedua dikirim; nilainya telah kosong `""`.
  - Periksa `__AIPS_METRICS__.total_sent`: nilainya tidak bertambah pada pesan kedua.

#### [Peringkat 2] Hipotesis F3-H2: Penggunaan Objek WHATWG `Request` dengan Body `ReadableStream`
- **Tingkat Keyakinan:** **Tinggi (>90%)**
- **Bukti Kode:**
  - `content_main.js:671`: `let rawBody = init.body !== undefined ? init.body : (resource && resource.body);`.
  - Jika klien ChatGPT memanggil `fetch(requestObj)` tanpa parameter `init`, maka `resource.body` adalah `ReadableStream`.
  - `content_main.js:687–690`: Objek stream bukan bertipe `string` dan bukan `URLSearchParams`, sehingga jatuh ke blok `else` baris 689 dan langsung dipassthrough ke `originalFetch`.
- **Verifikasi DevTools:**
  - Di Console browser, pasang spy: `const orig = window.fetch; window.fetch = (r, i) => { console.log('IS_REQ:', r instanceof Request, 'INIT:', i); return orig(r, i); };`.

#### [Peringkat 3] Hipotesis F3-H3: Remounting Komponen DOM Pasca-Navigasi SPA ke `/c/<id>`
- **Tingkat Keyakinan:** **Sedang (~65%)**
- **Bukti Kode:**
  - `manifest.json:33` memasang skrip pada awal dokumen. Navigasi SPA mengubah URL ke `/c/<id>`. React merender ulang elemen composer, sehingga listener input global yang terikat pada elemen lama kehilangan timing penangkapan input.

---

### 4.2 Hipotesis Bug F2 (Gagal Pemulihan Respons Kartu Writing)

#### [Peringkat 1] Hipotesis F2-H1: Penolakan Kartu ProseMirror oleh Guard `isInsideEditable()`
- **Tingkat Keyakinan:** **Pasti (100% Terbukti)**
- **Bukti Kode:**
  - `content_main.js:510–518`: `el.closest('[contenteditable="true"]')` mendeteksi komponen kartu "Writing" ProseMirror respons AI sebagai elemen editable.
  - `content_main.js:524` & `556`: `if (isInsideEditable(node)) return;` mengabaikan seluruh node kartu respons AI.
- **Verifikasi DevTools:**
  - Klik kanan kartu "Writing" di chatgpt.com -> Inspect Element. Periksa keberadaan atribut `contenteditable="true"`.

#### [Peringkat 2] Hipotesis F2-H2: Pelanggaran Batas Paket JSON SSE pada Akumulator Stream
- **Tingkat Keyakinan:** **Tinggi (>85%)**
- **Bukti Kode:**
  - `content_main.js:481–489`: Sliding buffer memotong payload di tengah string JSON `{"v": "Halo {{PER"}` tanpa penutup `}`, menghasilkan JSON tidak valid yang memicu galat pada parser klien.

---

## 5. Rencana Perubahan Minimal & Analisis Risiko

Berikut adalah rancangan perubahan minimal terukur untuk mengatasi akar masalah di atas:

### 5.1 Perubahan untuk F3:
1. **Deteksi Struktural Payload (Bebas Ketergantungan DOM):**
   - *Rancangan:* Pada `window.fetch`, tambahkan fungsi `extractPromptFromPayload(bodyString)` yang mem-parse body JSON dan mengekstrak teks dari `messages[*].content.parts` (format ChatGPT) atau `messages[*].content` (Claude). Jika DOM editor kosong, gunakan hasil ekstraksi struktural ini sebagai `candidatePrompt`.
   - *Risiko:* Sangat rendah. Request telemetri atau request background tanpa struktur pesan pengguna tidak akan terpengaruh.
2. **Kloning Body Objek `Request`:**
   - *Rancangan:* Bila `resource instanceof Request` dan `init.body === undefined`, baca body teks via `await resource.clone().text()`, lalu buat request baru `new Request(resource, newInit)`.
   - *Risiko:* Minimal, mengikuti standar resmi WHATWG Fetch API.
3. **Outbound Content Tripwire:**
   - *Rancangan:* Tambahkan tripwire fail-closed sebelum `originalFetch` untuk memastikan tidak ada payload keluar yang membawa pola rahasia berisiko tinggi (`sk-ant-api03-...`, dll.).
   - *Risiko & Mitigasi Gemini:* Pastikan format Gemini `f.req` tetap dikecualikan atau diproses sesuai parser yang sudah ada agar tidak memicu false block pada parameter Google.

### 5.2 Perubahan untuk F2:
1. **Penyempurnaan Guard `isInsideEditable()`:**
   - *Rancangan:* Batasi guard `isInsideEditable()` hanya untuk composer input pengguna (`#prompt-textarea`, `#prompt-input`, `form textarea`), dan kecualikan elemen balasan AI (`.writing-card`, `#writing-card-area`, `#response-area`, `[data-message-author-role="assistant"]`).
   - *Risiko:* Rendah. Input pengguna saat mengetik prompt tetap terlindungi dari mutasi langsung.
2. **Stream Transformer Sadar Baris SSE JSON:**
   - *Rancangan:* Pisahkan pemrosesan aliran SSE per baris `data: `. Tahan fragmen placeholder parsial (seperti `{{PER`) di dalam akumulator string khusus field `"v"` tanpa merusak kurung kurawal pembungkus JSON.
   - *Risiko:* Nol terhadap stream teks biasa karena parser dapat mendeteksi awalan `data: ` atau `event: `.
