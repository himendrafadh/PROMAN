#!/usr/bin/env bash
# ==============================================================================
# S5: Pengukuran Privasi Jaringan Otomatis (Perintah sudo untuk Pengguna)
# Jalankan skrip ini dengan sudo: sudo bash scripts/run_s5_capture_sudo.sh
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKTREE_DIR="$(dirname "$SCRIPT_DIR")"
REPORTS_DIR="$WORKTREE_DIR/reports"
mkdir -p "$REPORTS_DIR"

PCAP_LO_8001="$REPORTS_DIR/s5_loopback_8001.pcap"
PCAP_PHYSICAL="$REPORTS_DIR/s5_physical_any.pcap"
PCAP_LO_8000="$REPORTS_DIR/s5_loopback_8000.pcap"
GREP_REPORT="$REPORTS_DIR/s5_pcap_grep_results.txt"

echo "=== [1/4] Memulai Packet Capture via tcpdump (memerlukan sudo) ==="
# (a) Tangkap loopback port 8001 (Mock AI Server)
tcpdump -i lo -nn -s 0 -w "$PCAP_LO_8001" "tcp port 8001" &
PID_DUMP_8001=$!

# (b) Tangkap antarmuka fisik non-loopback (mis. enp5s0 / any not lo)
# Menghindari lo agar hanya lalu lintas jaringan luar yang tertangkap
tcpdump -i enp5s0 -nn -s 0 -w "$PCAP_PHYSICAL" &
PID_DUMP_PHYSICAL=$!

# (c) Tangkap loopback port 8000 (Backend lokal) sebagai pembanding baseline
tcpdump -i lo -nn -s 0 -w "$PCAP_LO_8000" "tcp port 8000" &
PID_DUMP_8000=$!

sleep 2
echo "Packet capture aktif. PID: 8001=$PID_DUMP_8001, Phys=$PID_DUMP_PHYSICAL, 8000=$PID_DUMP_8000"

echo "=== [2/4] Menjalankan Tes Browser Ekstensi Mode B dengan Marker Sintetis ==="
# Jalankan sebagai user non-root pemilik repo
REAL_USER="${SUDO_USER:-$(id -un)}"
sudo -u "$REAL_USER" "$WORKTREE_DIR/.venv/bin/python" "$SCRIPT_DIR/run_s5_network_privacy.py"

echo "=== [3/4] Menghentikan Packet Capture ==="
sleep 2
kill -2 "$PID_DUMP_8001" "$PID_DUMP_PHYSICAL" "$PID_DUMP_8000" || true
wait "$PID_DUMP_8001" 2>/dev/null || true
wait "$PID_DUMP_PHYSICAL" 2>/dev/null || true
wait "$PID_DUMP_8000" 2>/dev/null || true

echo "=== [4/4] Memeriksa Payload PCAP dengan Grep ==="
echo "=================================================================" > "$GREP_REPORT"
echo "HASIL AUDIT PRIVASI JARINGAN S5 (PCAP ANALYSIS)" >> "$GREP_REPORT"
echo "Tanggal/Waktu: $(date -Iseconds)" >> "$GREP_REPORT"
echo "Penanda Unik: SYN_Budi_Santoso, 3171012345678901, SYN_budi@contoh.id" >> "$GREP_REPORT"
echo "=================================================================" >> "$GREP_REPORT"

echo -e "\n--- (a) Audit Port 8001 (Situs Tiruan Mock AI Server) ---" >> "$GREP_REPORT"
echo "Harapan: Payload memuat placeholder ({{PERSON_1}}, {{NIK_1}}) dan TIDAK memuat penanda asli." >> "$GREP_REPORT"
tcpdump -A -r "$PCAP_LO_8001" | grep -E "(SYN_Budi_Santoso|3171012345678901|SYN_budi@contoh.id)" || echo "BERSIH: Tidak ada penanda asli yang bocor ke port 8001!" >> "$GREP_REPORT"
echo "Pemeriksaan Placeholder pada port 8001:" >> "$GREP_REPORT"
tcpdump -A -r "$PCAP_LO_8001" | grep -o -E "\{\{[A-Z_]+_[0-9]+\}\}" | sort -u >> "$GREP_REPORT" || true

echo -e "\n--- (b) Audit Antarmuka Fisik (enp5s0 / Physical Interface) ---" >> "$GREP_REPORT"
echo "Harapan: TIDAK ADA paket yang memuat penanda asli ke jaringan luar." >> "$GREP_REPORT"
tcpdump -A -r "$PCAP_PHYSICAL" | grep -E "(SYN_Budi_Santoso|3171012345678901|SYN_budi@contoh.id)" || echo "BERSIH: Nol paket penanda asli bocor ke antarmuka fisik luar!" >> "$GREP_REPORT"

echo -e "\n--- (c) Audit Port 8000 (Backend Lokal di Loopback) ---" >> "$GREP_REPORT"
echo "Harapan: Nilai asli hanya boleh ada di sini untuk proses sanitasi lokal." >> "$GREP_REPORT"
tcpdump -A -r "$PCAP_LO_8000" | grep -E "(SYN_Budi_Santoso|3171012345678901|SYN_budi@contoh.id)" | head -n 5 >> "$GREP_REPORT" || echo "Tidak tertangkap" >> "$GREP_REPORT"

echo "Audit selesai. Laporan lengkap tersimpan di: $GREP_REPORT"
cat "$GREP_REPORT"
