# Laporan Diagnosis Bug Kritis v8.2.2-final: F3 (Fail-Open Multi-Turn) & F2 (SSE JSON-Patch Writing Cards)

**Tanggal:** 2026-11-07  
**Basis Kode:** Tag `v8.2.2-final` (Commit: `4e0b46b06852b0d4401729634560b9da7904245a`)  
**Status Audit:** READ-ONLY / Pre-Fix Root-Cause Analysis  

---

## 1. Ringkasan Eksekutif

Pada pengujian fungsional manual (Skenario S8) pada antarmuka web ChatGPT (`chatgpt.com`) dengan ekstensi tag `v8.2.2-final`, ditemukan dua kerentanan fungsional kritis:
1. **Bug F3 (Fail-Open pada Pesan Kedua / Multi-Turn):** Pada percakapan lanjutan dalam satu thread chat yang sama (`conversation_id` dan `parent_message_id` UUID), request pengiriman prompt kedua lolos ke `originalFetch` membawa data PII/rahasia mentah tanpa disamarkan dan tanpa diblokir secara fail-closed.
2. **Bug F2 (Gagal Pemulihan Respons Kartu "Writing" & SSE JSON-Patch):** Respons AI yang dialirkan melalui Server-Sent Events (SSE) berformat JSON-patch (`event: delta`, `"o": "append"`, `"p": "/message/content/parts/0"`, `writing_blocks`) gagal dipulihkan ke nilai aslinya ketika placeholder terpecah lintas paket SSE atau ketika komponen respons dirender di dalam kartu bertipe rich-text/ProseMirror yang memiliki atribut `contenteditable="true"`.

Laporan ini membedah mekanisme internal `extension/content_main.js` baris demi baris guna mengungkap akar penyebab kegagalan dan menetapkan desain perbaikan anti-fail-open.

---

## 2. Akar Masalah F3: Fail-Open Pesan Kedua (Multi-Turn)

### 2.1 Alur Logika `window.fetch` Saat Ini
Pada `extension/content_main.js` baris 656–720, `window.fetch` saat ini menentukan apakah sebuah request merupakan pengiriman prompt melalui rantai seleksi berikut:
1. **Pemeriksaan Metode HTTP & Body (Baris 665–676):**
   ```javascript
   const method = (init.method || (resource && resource.method) || "GET").toUpperCase();
   let rawBody = init.body !== undefined ? init.body : (resource && resource.body);
   if ((method !== "POST" && method !== "PUT") || rawBody === undefined || rawBody === null) {
     return originalFetch.apply(this, arguments); // PASS-THROUGH 1
   }
   ```
2. **Konversi Tipe Body (Baris 682–690):**
   ```javascript
   if (typeof rawBody === "string") {
     bodyString = rawBody;
   } else if (rawBody instanceof URLSearchParams) {
     isURLSearchParams = true;
     bodyString = rawBody.toString();
   } else {
     // For binary or unhandled body types, pass through without altering
     return originalFetch.apply(this, arguments); // PASS-THROUGH
   }
   ```
3. **Pengambilan Teks Kandidat dari DOM Editor (Baris 693–703):**
   ```javascript
   const candidatePrompt = (
     capturedPromptText ||
     readEditorText() ||
     latestEditorText ||
     ""
   ).trim();

   if (!candidatePrompt) {
     return originalFetch.apply(this, arguments); // PASS-THROUGH 2 (FAIL-OPEN!)
   }
   ```
4. **Pencocokan Serialisasi Teks Kandidat di dalam Body (Baris 706–719):**
   ```javascript
   const testVariants = getSerializationVariants(candidatePrompt, "__AIPS_PROBE__");
   let matchedInBody = false;
   for (const { orig } of testVariants) {
     if (bodyString.includes(orig)) {
       matchedInBody = true;
       break;
     }
   }
   if (!matchedInBody) {
     return originalFetch.apply(this, arguments); // PASS-THROUGH 3 (FAIL-OPEN!)
   }
   ```

### 2.2 Skenario Pemicu Fail-Open pada Multi-Turn
Empat kondisi spesifik pada aplikasi web modern (khususnya SPA ChatGPT) memicu kegagalan sistematis pada rantai di atas:

1. **SPA Route Change & DOM Remount (`/` ke `/c/<id>`):**
   Pada pesan pertama, URL berubah secara client-side ke `/c/<conversation_id>`. React/Next.js melakukan reconciler update atau me-remount subtree elemen composer `#prompt-textarea`. Referensi DOM yang sebelumnya diakses oleh fungsi `readEditorText()` dapat mengalami lag/stale state saat submit kedua dieksekusi.
2. **Pengosongan Editor Sebelum Pemanggilan Fetch (Fase Prewarm/`prepare`):**
   Saat pengguna menekan tombol kirim atau Enter, event loop ChatGPT sering kali langsung mengosongkan editor textarea (`el.value = ""`) sebelum request jaringan `POST /backend-api/conversation` diinisiasi (atau setelah request pendamping `prepare`).
   Pada pesan pertama (baris 781 dan baris 866):
   ```javascript
   capturedPromptText = "";
   ```
   Variabel `capturedPromptText` telah di-reset menjadi string kosong `""`.
   Ketika pesan kedua dikirimkan:
   - Jika tombol kirim diklik atau form disubmit melalui shortcut internal React tanpa event `keydown` Enter standar yang tertangkap, `capturedPromptText` tetap `""`.
   - Karena editor sudah dikosongkan oleh UI sebelum `window.fetch` dipanggil, `readEditorText()` mengembalikan `""`.
   - Jika event `input` sempat menembak nilai kosong, `latestEditorText` tertimpa menjadi `""`.
   - Hasilnya: `candidatePrompt` bernilai `""`.
   - Kode langsung mengeksekusi **PASS-THROUGH 2 (Baris 701–703)** dan memanggil `originalFetch.apply(this, arguments)`. Payload yang memuat PII dikirimkan secara mentah tanpa perlindungan apa pun (FAIL-OPEN)!
3. **Panggilan `fetch(new Request(url, init))` dengan `init` undefined:**
   Banyak arsitektur client SDK (seperti ChatGPT conduit) membungkus request menggunakan class `Request`:
   `fetch(new Request("/backend-api/conversation", { method: "POST", body: jsonPayload }))`
   Dalam kasus ini, `arguments[1]` (`init`) tidak disediakan atau `init.body === undefined`.
   Sesuai spesifikasi WHATWG Fetch API, properti `Request.prototype.body` adalah sebuah **`ReadableStream`**, BUKAN string!
   Pada baris 687–690:
   `rawBody` bertipe objek stream, bukan string dan bukan `URLSearchParams`. Kode langsung melompat ke blok `else` dan mengembalikan `originalFetch.apply(this, arguments)`. Ini merupakan bypass fail-open total.
4. **Ketiadaan Deteksi Struktural Payload (Anti-Fail-Open Flaw):**
   Ekstensi sepenuhnya bergantung pada DOM scraping (`readEditorText`) untuk mengetahui apakah ada prompt. Ekstensi tidak melakukan inspeksi struktur JSON request body. Pada endpoint percakapan ChatGPT, format payload selalu deterministik:
   `{"messages": [{"author": {"role": "user"}, "content": {"parts": ["..."]}}], "action": "next", ...}`.
   Karena tidak mengekstrak prompt secara langsung dari payload `POST`, kegagalan pembacaan DOM editor langsung menyebabkan payload terkirim utuh tanpa desanitasi ke `originalFetch`.

### 2.3 Nomor Baris Pasti Penyebab Fail-Open
- **Baris 674–676:** Mengabaikan request jika `rawBody === undefined || rawBody === null`.
- **Baris 687–690:** Passthrough tanpa mitigasi jika `rawBody` berupa `ReadableStream` dari objek `Request`.
- **Baris 701–703:** Passthrough jika `!candidatePrompt` akibat editor sudah kosong atau remount.
- **Baris 717–719:** Passthrough jika varian string kandidat tidak ditemukan persis di dalam body.

---

## 3. Akar Masalah F2: Gagal Restorasi SSE JSON-Patch & Kartu Writing

### 3.1 Masalah Aliran Stream SSE JSON-Patch (`createDesanitizingStream`)
Pada `extension/content_main.js` baris 465–506:
```javascript
function createDesanitizingStream(placeholderMap) {
  let buffer = "";
  // ...
  return new TransformStream({
    transform(chunk, controller) {
      buffer += decoder.decode(chunk, { stream: true });
      let safeIndex = buffer.length;
      const lastOpenDouble = buffer.lastIndexOf("{{");
      const lastCloseDouble = buffer.lastIndexOf("}}");
      const lastOpenSingle = buffer.lastIndexOf("{");

      let potentialOpen = -1;
      if (lastOpenDouble !== -1 && lastOpenDouble > lastCloseDouble) {
        potentialOpen = lastOpenDouble;
      } else if (buffer.endsWith("{") || (lastOpenSingle !== -1 && buffer.lastIndexOf("}") < lastOpenSingle)) {
        potentialOpen = lastOpenSingle;
      }

      if (potentialOpen !== -1 && (buffer.length - potentialOpen) <= 60) {
        safeIndex = potentialOpen;
      }

      const safePart = buffer.slice(0, safeIndex);
      buffer = buffer.slice(safeIndex);

      if (safePart) {
        const restored = restorePlaceholders(safePart, placeholderMap);
        controller.enqueue(encoder.encode(restored));
      }
    },
    // ...
  });
}
```

Ketika respons dialirkan via format SSE JSON-patch, setiap baris data berformat:
`data: {"p": "/message/content/parts/0", "o": "append", "v": "Halo {{PER"}\n\n`
diikuti event delta berikutnya:
`data: {"p": "/message/content/parts/0", "o": "append", "v": "SON_1}}"}\n\n`

Dua kegagalan fatal terjadi:
1. **Kurung Kurawal Penutup JSON Menipu Logika Single-Brace:**
   Pada akhir baris terdapat penutup JSON `}\n\n`. Karakter `}` berada di indeks setelah `{`, sehingga `buffer.lastIndexOf("}") < lastOpenSingle` selalu bernilai `false`. Akibatnya, pemotongan satu kurung `{` gagal dideteksi.
2. **Pelanggaran Batas Paket JSON (JSON Syntax Rupture):**
   Jika `lastOpenDouble` terdeteksi di dalam field `"v": "Halo {{PER"`, dan sliding buffer menahan string dari `{{`, maka `safePart` yang dikeluarkan adalah:
   `data: {"p": "/message/content/parts/0", "o": "append", "v": "Halo `
   Bagian penutup `}\n\n` tertahan di `buffer`.
   Ketika `safePart` diteruskan ke JSON parser klien ChatGPT di thread utama browser, parser melempar `SyntaxError: Unexpected end of JSON input` karena string JSON tidak ditutup secara valid!
   Sebaliknya, jika baris di-flush tanpa restorasi, `data: {"v": "Halo {{PER"}\n\n` dikirimkan dalam keadaan tidak lengkap. Ketika baris kedua `data: {"v": "SON_1}}"}\n\n` tiba, regex `restorePlaceholders()` (`/(?:\{\{|\{)\s*([A-Za-z_]+_[0-9]+)\s*(?:\}\}|\})/gi`) gagal mencocokkan `SON_1}}` karena tanda pembuka `{{` telah hilang pada baris sebelumnya.

### 3.2 Penolakan Kartu "Writing" oleh `isInsideEditable()`
Pada `extension/content_main.js` baris 510–518:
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

Kartu "Writing" / artifact pada ChatGPT dirender menggunakan komponen editor dokumen (seperti ProseMirror) dengan atribut `contenteditable="true"` (`<div class="writing-card ProseMirror" contenteditable="true">`) agar AI dapat menampilkan draf tulisan interaktif.
- Guard `isInsideEditable(node)` secara keliru mendeteksi elemen respons AI ini sebagai elemen input prompt pengguna.
- Akibatnya, pada baris 524, 530, 556, dan 568:
  - `scanAndRestoreDOM()` langsung melakukan `return` (REJECT).
  - `domObserver` menolak dan melewatkan setiap mutasi teks di dalam elemen kartu balasan AI.
  - Placeholder `{{PERSON_1}}`, `{{EMAIL_1}}`, `{{NIK_1}}` di dalam kartu Writing tetap tertampil mentah di layar pengguna tanpa pernah dipulihkan.

---

## 4. Desain Strategi Perbaikan (v8.2.3-final)

### 4.1 Anti-Fail-Open & Intersepsi Multi-Giliran
1. **Dukungan Penuh Objek `Request`:**
   Membaca body dari `resource.clone().text()` jika `resource instanceof Request` dan `init.body === undefined`, lalu merekonstruksi `new Request(resource, newInit)` dengan body yang telah disanitasi.
2. **Deteksi Struktural Payload (DOM-Independent):**
   Memeriksa apakah `bodyString` merupakan JSON percakapan (memiliki field `messages` dengan role `user` dan array `content.parts` berisi teks). Jika ditemukan, ekstrak prompt pengguna langsung dari payload tanpa bergantung pada DOM editor.
3. **Rolling Snapshot & Event Delegation:**
   Mempertahankan *rolling snapshot* teks non-kosong terakhir di level dokumen dengan timestamp, mencegah pengosongan editor saat `prepare` menghilangkan referensi prompt.
4. **Outbound Content Tripwire:**
   Sebelum memanggil `originalFetch`, periksa apakah request ke endpoint percakapan masih memuat teks mentah yang terdeteksi sensitif. Jika sanitasi gagal mengubah nilai, lakukan blokir fail-closed (`RESIDUE_AFTER_REWRITE` atau penolakan eksplisit) daripada membiarkannya lolos.

### 4.2 Pemulihan Respons SSE JSON-Patch & Kartu Writing
1. **Stream Parser Sadar Baris SSE JSON (`data: {...}`):**
   Untuk format SSE JSON, pemotongan buffer harus menghormati baris paket `\n\n`. Penggabungan fragmen teks antar-event `delta` dilakukan pada level nilai field `"v"` sebelum ditransmisikan, atau parser mempertahankan buffer lengkap per baris `data: ` sehingga struktur JSON selalu valid saat di-parse oleh aplikasi klien.
2. **Penyempurnaan Guard `isInsideEditable()`:**
   Membatasi `isInsideEditable()` secara ketat HANYA pada form composer input pengguna (`#prompt-textarea`, `form textarea`, `[role="textbox"]` di dalam area composer), dan mengecualikan elemen balasan percakapan (seperti `.writing-card`, `.agent-turn`, atau kartu respons yang memuat `contenteditable="true"`).

---
*Laporan ini disusun sebagai prasyarat Tahap A sebelum penulisan tes merah dan perbaikan kode.*
