@echo off
setlocal
cd /d "%~dp0\.."
title MojeAI - Overeni existujiciho CPU backendu

set "PYTHON=python\python.exe"
if not exist "%PYTHON%" (
    echo [CHYBA] Portable Python nebyl nalezen. Spust nejprve setup_portable.bat.
    pause
    exit /b 1
)

"%PYTHON%" -m pip install "py-cpuinfo>=9.0.0,<10"
if errorlevel 1 (
    echo [CHYBA] Nepodarilo se pripravit detekci CPU.
    pause
    exit /b 1
)

"%PYTHON%" tools\verify_existing_llama_backend.py
if errorlevel 1 (
    echo.
    echo [INFO] Backend nebyl overen. Stavajici instalace zustala beze zmeny.
)
echo.
pause
