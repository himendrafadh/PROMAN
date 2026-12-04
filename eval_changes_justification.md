# Justifikasi Perubahan Harness Evaluasi: Monkeypatch `RecognizerListLoader`

Dokumen ini mendokumentasikan justifikasi teknis, analisis risiko, cakupan isolasi, dan bukti paritas empiris untuk monkeypatch `RecognizerListLoader` yang diimplementasikan pada harness evaluasi diagnostik NER di [`eval/ner_diagnosis/common.py`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/common.py#L427-L435).

---

## 1. Deklarasi Batasan & Cakupan (*Scope*)

> [!IMPORTANT]
> **Isolasi Penuh pada Harness Evaluasi**:
> Perubahan monkeypatch ini **HANYA** memengaruhi modul internal pengujian dan diagnostik di bawah `eval/ner_diagnosis/common.py`.
> 
> Kode runtime produksi di [`main.py`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/main.py) dan [`extension/`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/extension/) **SAMA SEKALI TIDAK TERSENTUH, TIDAK MEMUAT, DAN TIDAK TERPENGARUH**.
> Integritas kode beku terverifikasi 100%:
> ```bash
> git diff v8.2.1-final HEAD -- main.py extension tests  # Output: KOSONG (0 baris diff)
> ```

---

## 2. Rincian Teknis Implementasi Monkeypatch

Lokasi implementasi: [`eval/ner_diagnosis/common.py:427-435`](file:///home/himendra/Documents/folderhimend/code/AI-PromptSecurity/eval/ner_diagnosis/common.py#L427-L435) pada fungsi `build_analyzer()`.

```python
from presidio_analyzer.recognizer_registry.recognizers_loader_utils import RecognizerListLoader

_orig_get_cls = RecognizerListLoader.get_existing_recognizer_cls

def _safe_get_cls(recognizer_name: str):
    all_existing = RecognizerListLoader.get_all_existing_recognizers()
    for r in all_existing:
        if r.__name__ == recognizer_name and r.__module__.startswith("presidio_analyzer"):
            return r
    return _orig_get_cls(recognizer_name)

RecognizerListLoader.get_existing_recognizer_cls = staticmethod(_safe_get_cls)
```

---

## 3. Alasan Teknis (*Technical Rationale*)

1. **Mekanisme Default Presidio Analyzer**:
   Secara *default*, metode bawaan `RecognizerListLoader.get_existing_recognizer_cls(recognizer_name)` melakukan introspeksi kelas Python runtime (`__subclasses__()`) untuk memetakan nama kelas recognizer ke implementasinya saat inisialisasi konfigurasi recognizer.
2. **Masalah Benturan (*Namespace Collision*) di Harness Evaluasi**:
   Harness evaluasi menjalankan pengujian diagnostik berulang-ulang, melakukan impor dinamis terhadap berbagai recognizer kustom (misalnya `NikRecognizer`, `NpwpRecognizer`, recognizer regex rahasia, dll.), dan membuat instansiasi `AnalyzerEngine` berkali-kali dalam satu proses Python yang panjang.
   Ketika recognizer kustom atau modul eksternal dimuat, pencarian global `get_existing_recognizer_cls` dapat memicu ambiguitas atau *lookup failure* jika ada kelas dengan nama identik di luar paket inti Presidio atau ketika modul turunan didaftarkan ulang.
3. **Solusi Aman (*Safe Resolution*)**:
   Monkeypatch `_safe_get_cls` menjamin bahwa ketika Presidio mencari kelas recognizer standar berdasarkan nama, resolver memprioritaskan kelas yang secara eksplisit berasal dari paket internal resmi Presidio (`r.__module__.startswith("presidio_analyzer")`). Jika tidak ada kecocokan eksplisit, ia secara aman jatuh balik (*safe fallback*) ke metode asli `_orig_get_cls(recognizer_name)`.
   Dengan demikian, harness evaluasi dapat melakukan ratusan pengujian berulang tanpa mengalami kegagalan impor kelas atau ambiguitas runtime.

---

## 4. Analisis Risiko (*Risk Assessment*)

| Dimensi Risiko | Penilaian | Penjelasan & Mitigasi |
| :--- | :---: | :--- |
| **Dampak pada Runtime Produksi (`main.py`)** | **Nihil (0%)** | `main.py` menggunakan konfigurasi mandiri saat *bootstrap* FastAPI dan tidak pernah mengimpor `eval/ner_diagnosis/common.py`. Seluruh rute produksi (`/sanitize`, `/deanonymize`) berjalan independen dari harness evaluasi. |
| **Dampak pada Ekstensi Browser Chrome** | **Nihil (0%)** | Ekstensi browser berbasis JavaScript/TypeScript di direktori `extension/` berjalan di lingkungan V8 browser dan berkomunikasi hanya via REST API HTTP ke port 8000. |
| **Dampak pada Suite Pengujian Pytest (`tests/`)** | **Nihil (0%)** | Berkas pengujian unit dan integrasi di `tests/` menguji `main.py` dan utilitas inti secara terisolasi tanpa memanggil modul diagnostik `eval/`. |
| **Potensi Distorsi Logika Evaluasi** | **Nihil (0%)** | Monkeypatch hanya memengaruhi proses resolusi kelas tipe string ke kelas objek Presidio saat analyzer dibangun; tidak ada perubahan pada logika pembobotan skor, pola *regex*, analisis konteks, atau thresholding. |

---

## 5. Bukti Paritas Empiris 1.200 Prompt

Untuk membuktikan secara ilmiah bahwa inferensi yang dijalankan melalui harness evaluasi menghasilkan hasil yang **100% identik** dengan backend FastAPI produksi:

1. **Metodologi Pengujian Paritas**:
   Skrip `scripts/verify_parity_raw.py` mengeksekusi 1.200 prompt uji (kombinasi 500 SYNTH-DEV, 500 SYNTH-TEST-2, dan 200 SYNTH-TEST-3) pada:
   - Jalur Produksi: Endpoint HTTP `/sanitize` backend FastAPI `main.py`.
   - Jalur Evaluasi: Harness diagnostik `eval/ner_diagnosis/common.py` (yang menggunakan monkeypatch).
2. **Hasil Paritas (`reports/v7_v8_parity.json`)**:
   - Total prompt yang diuji: **1.200 prompt**.
   - Prompt identik (*exact match* karakter per karakter): **1.200 (100.0%)**.
   - Ketidakcocokan (*mismatch*): **0 (0.0%)**.
3. **Kesimpulan Paritas**:
   Paritas absolut 100% membuktikan bahwa monkeypatch `RecognizerListLoader` tidak mengubah perilaku deteksi, masking, maupun pemrosesan teks sedemikian rupa, melainkan murni bertindak sebagai perlindungan stabilitas registrasi kelas pada harness evaluasi.
