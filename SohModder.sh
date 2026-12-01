#!/bin/bash
# Lance SohModder (interface graphique). Double-clique ou tape ./SohModder.sh
cd "$(dirname "$0")"
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt; }
exec .venv/bin/python sohmod.py
