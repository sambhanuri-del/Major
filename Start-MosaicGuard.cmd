@echo off
cd /d "%~dp0"
if not exist backend\.venv\Scripts\python.exe (
 echo Follow the Python setup in README.md first.
 pause
 exit /b 1
)
if not exist frontend\dist\index.html (
 echo Run npm ci and npm run build in frontend first.
 pause
 exit /b 1
)
echo Open http://127.0.0.1:8000 once startup completes. Press Ctrl+C to stop.
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
if errorlevel 1 pause
