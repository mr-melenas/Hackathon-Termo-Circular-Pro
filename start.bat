@echo off
REM AquaWatt - arrancar backend + frontend (Windows)
cd /d "%~dp0backend"

if not exist .venv (
  python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt

echo.
echo   AquaWatt corriendo en http://localhost:5000
echo   Ctrl+C para detener
echo.
python app.py
