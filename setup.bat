@echo off
setlocal enabledelayedexpansion
title LinkedIn Lead Generation System - Setup & Dependency Installer
cd /d "%~dp0"

echo ==================================================================
echo         🚀 LINKEDIN LEAD GENERATION - SYSTEM AUTO-SETUP
echo ==================================================================
echo.

:: 1. Check if Python is installed
python --version >nul 2>&1
if %errorlevel% neq 0 (
    py --version >nul 2>&1
    if %errorlevel% neq 0 (
        echo [ERROR] Python aapke system mein install nahi hai ya PATH mein add nahi hai!
        echo.
        echo Kripya Python 3.10 ya latest version download karke install karein:
        echo 🔗 https://www.python.org/downloads/
        echo.
        echo [ZAROORI]: Install karte time "Add Python to PATH" par zaroor tick lagayein!
        echo ==================================================================
        pause
        exit /b 1
    )
)

:: 2. Run Dependency Checker & Installer
echo [1/2] Checking Python environment...
python --version
echo.

echo [2/2] Checking & installing required libraries from requirements.txt...
echo.
python src/check_env.py "%~dp0requirements.txt"

if %errorlevel% neq 0 (
    echo.
    echo [!] Setup adhoora reh gaya. Kripya apna Internet connection check karein.
    echo ==================================================================
    pause
    exit /b 1
)

echo.
echo ==================================================================
echo [SUCCESS] Sabhi requirements complete hain! System ready hai.
echo ==================================================================
echo.
set /p START_NOW="👉 Kya aap abhi system start karna chahte hain? (Y/N): "
if /i "%START_NOW%"=="y" (
    cls
    call "%~dp0start.bat"
) else (
    echo.
    echo Aap kabhi bhi 'start.bat' chala kar system use kar sakte hain!
    pause
)
