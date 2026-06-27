@echo off
REM Launcher Q-Salt — dwuklik uruchamia program.
REM Przy pierwszym uruchomieniu doinstaluje brakujace biblioteki.
cd /d "%~dp0"
python -c "import numpy,pandas,openpyxl,xlrd,matplotlib" 1>nul 2>nul
if errorlevel 1 (
  echo Instaluje wymagane biblioteki...
  python -m pip install -r "wymagania.txt"
)
python "Q-Salt.pyw"
if errorlevel 1 pause
