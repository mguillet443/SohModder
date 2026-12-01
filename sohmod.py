#!/usr/bin/env -S sh -c 'exec "$(dirname "$0")/.venv/bin/python" "$0" "$@"'
"""Outil de modding pour Ship of Harkinian. Aide : ./sohmod.py --help"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sohmod.cli import main  # noqa: E402

main(sys.argv[1:])
