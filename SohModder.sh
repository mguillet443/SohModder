#!/bin/bash
# Lance SohModder (interface graphique). Double-clique ou tape ./SohModder.sh
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
# (ré)installe les bibliothèques la première fois et après une mise à jour de SohModder
cmp -s requirements.txt .venv/requirements.txt || { .venv/bin/pip install -q -r requirements.txt && cp requirements.txt .venv/; }
exec .venv/bin/python sohmod.py
