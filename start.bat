@echo off
title LinkedIn Lead Generation System
cd /d "%~dp0"

:: Quick check if dependencies are installed
python -c "import requests, bs4, pandas, pydantic, dotenv, tqdm, colorama, lxml" >nul 2>&1
if %errorlevel% neq 0 (
    echo [i] Naye system par pehli baar chal raha hai.
    echo [+] Jaroori libraries check aur install ki ja rahi hain...
    call "%~dp0setup.bat"
    exit /b
)

echo Starting LinkedIn Lead Generation System...
python main.py
pause
