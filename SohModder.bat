@echo off
rem Lance SohModder sous Windows (double-clic). La premiere fois (et apres une mise a jour), installe ce qu il faut.
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe (
  echo Installation de SohModder, une seule fois, patiente un peu...
  py -3 -m venv .venv 2>nul || python -m venv .venv
)
fc /b requirements.txt .venv\requirements.txt >nul 2>nul || (
  echo Installation des bibliotheques, patiente un peu...
  .venv\Scripts\python -m pip install -r requirements.txt && copy /y requirements.txt .venv\ >nul
)
start "" .venv\Scripts\pythonw.exe sohmod.py
