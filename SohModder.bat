@echo off
rem Lance SohModder sous Windows (double-clic). La premiere fois, installe ce qu il faut.
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe (
  echo Installation de SohModder, une seule fois, patiente un peu...
  py -3 -m venv .venv 2>nul || python -m venv .venv
  .venv\Scripts\python -m pip install -r requirements.txt
)
start "" .venv\Scripts\pythonw.exe sohmod.py
