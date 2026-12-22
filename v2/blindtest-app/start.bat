@echo off
cd /d "%~dp0"
echo Installing / checking libraries...
python -m pip install -q -r requirements.txt
echo.
echo Your computer address on Wi-Fi (use the IPv4 one on your iPhone, with :8000 at the end):
ipconfig | findstr IPv4
echo.
echo Starting the app. On this PC open http://localhost:8000 . Close this window to stop it.
python -m uvicorn app:app --host 0.0.0.0 --
port 8000 --reload