#!/usr/bin/env bash
# =====================================================================
# PROMAN — AI Privacy Shield v1.3.0
# Non-Docker local setup script (Linux / macOS / Git Bash)
# =====================================================================
set -euo pipefail

echo "[1/5] Creating Python virtual environment (.venv)..."
python3 -m venv .venv
source .venv/bin/activate

echo "[2/5] Installing Python dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

echo "[3/5] Downloading spaCy multilingual fallback model (xx_ent_wiki_sm)..."
python -m spacy download xx_ent_wiki_sm

echo "[4/5] Preparing .env from .env.example..."
if [ ! -f .env ] && [ -f .env.example ]; then
  cp .env.example .env
  echo "  -> Created .env (edit ALLOWED_EXTENSION_IDS if your Chrome ID differs)"
else
  echo "  -> .env already exists, keeping current file"
fi

echo "[5/5] Done!"
echo ""
echo "Optional (export ONNX FP32 model for faster CPU inference):"
echo "  source .venv/bin/activate && pip install onnx && python eval/ner_diagnosis/export_onnx.py"
echo ""
echo "Start the backend (strict loopback 127.0.0.1:8000):"
echo "  source .venv/bin/activate && python main.py"
