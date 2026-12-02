#!/usr/bin/env bash
set -euo pipefail

echo "[*] Installation de Scrapling et de ses moteurs (Fetcher + StealthyFetcher)..."
pip install -r requirements.txt
scrapling install
patchright install chromium
echo "[+] Installation terminée !"
