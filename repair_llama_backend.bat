@echo off
setlocal
cd /d "%~dp0"
title MojeAI - Oprava CPU backendu

set "PYTHON=python\python.exe"
if not exist "%PYTHON%" (
    echo [CHYBA] Portable Python nebyl nalezen. Spust nejprve setup_portable.bat.
    pause
    exit /b 1
)

echo Kontroluji nastroj pro detekci procesoru...
"%PYTHON%" -m pip install "py-cpuinfo>=9.0.0,<10"
if errorlevel 1 (
    echo [CHYBA] Nepodarilo se nainstalovat detekci CPU.
    pause
    exit /b 1
)

echo.
echo Vybiram bezpecne sestaveni llama-cpp-python...
"%PYTHON%" tools\install_llama_backend.py
if errorlevel 1 (
    echo [CHYBA] Instalace CPU backendu selhala.
    pause
    exit /b 1
)

echo.
echo Hotovo. Podrobnosti najdes v Nastaveni MojeAI.
pause
exit /b 0
