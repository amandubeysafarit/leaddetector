@echo off
chcp 65001 >nul
title LinkedIn Lead Generation System - Web Dashboard
cd /d "%~dp0"

python -c "import fastapi, uvicorn, requests, bs4, pandas, pydantic, dotenv" >nul 2>&1
if %errorlevel% neq 0 (
    echo [+] Installing missing web/system requirements...
    call "%~dp0setup.bat"
)

echo ==================================================================
echo     Starting Web Dashboard at: http://127.0.0.1:8000
echo     (Band karne ke liye is window ko close karein ya Ctrl+C dabayein)
echo ==================================================================
start /b cmd /c "timeout /t 5 >nul && start "" http://127.0.0.1:8000"
python -m uvicorn web_app:app --host 127.0.0.1 --port 8000
pause
