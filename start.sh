#!/usr/bin/env bash
# AquaWatt - arrancar backend + frontend
set -e
cd "$(dirname "$0")/backend"

if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q -r requirements.txt

echo ""
echo "  AquaWatt corriendo en http://localhost:5000"
echo "  Ctrl+C para detener"
echo ""
python app.py
