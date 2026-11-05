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

# Bersihkan pcap lama
rm -f "$PCAP_LO_8001" "$PCAP_PHYSICAL" "$PCAP_LO_8000"

echo "=== [1/4] Memulai Packet Capture via tcpdump (memerlukan sudo) ==="
# (a) Tangkap loopback port 8001 (Mock AI Server)
tcpdump -i lo -nn -s 0 -w "$PCAP_LO_8001" "tcp port 8001" &
PID_DUMP_8001=$!

# (b) Tangkap antarmuka fisik non-loopback (enp5s0)
tcpdump -i enp5s0 -nn -s 0 -w "$PCAP_PHYSICAL" &
PID_DUMP_PHYSICAL=$!

# (c) Tangkap loopback port 8000 (Backend lokal) sebagai pembanding baseline
tcpdump -i lo -nn -s 0 -w "$PCAP_LO_8000" "tcp port 8000" &
PID_DUMP_8000=$!

sleep 2
echo "Packet capture aktif. PID: 8001=$PID_DUMP_8001, Phys=$PID_DUMP_PHYSICAL, 8000=$PID_DUMP_8000"

echo "=== [2/4] Menjalankan Tes Browser Ekstensi Mode B dengan 11 Marker Sintetis ==="
# Jalankan sebagai user non-root pemilik repo
REAL_USER="${SUDO_USER:-$(id -un)}"
sudo -u "$REAL_USER" "$WORKTREE_DIR/.venv/bin/python" "$SCRIPT_DIR/run_s5_network_privacy.py"

echo "=== [3/4] Menghentikan Packet Capture ==="
sleep 2
kill -2 "$PID_DUMP_8001" "$PID_DUMP_PHYSICAL" "$PID_DUMP_8000" || true
wait "$PID_DUMP_8001" 2>/dev/null || true
wait "$PID_DUMP_PHYSICAL" 2>/dev/null || true
wait "$PID_DUMP_8000" 2>/dev/null || true

# Pastikan permission berkas pcap dapat dibaca oleh user biasa
chown "$REAL_USER":"$REAL_USER" "$PCAP_LO_8001" "$PCAP_PHYSICAL" "$PCAP_LO_8000" 2>/dev/null || true

echo "=== [4/4] Memeriksa Payload PCAP dengan Deep Substring & Wilson CI Analysis ==="
sudo -u "$REAL_USER" "$WORKTREE_DIR/.venv/bin/python" "$SCRIPT_DIR/analyze_s5_pcap.py"
chown "$REAL_USER":"$REAL_USER" "$REPORTS_DIR/s5_pcap_grep_results.txt" 2>/dev/null || true
