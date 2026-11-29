@echo off
setlocal
cd /d "%~dp0"
title MojeAI - Systemovy Python (izolovane prostredi)

echo.
echo ============================================================
echo    MOJEAI - SYSTEMOVY PYTHON (IZOLOVANE PROSTREDI)
echo ============================================================
echo.

where py >nul 2>&1
if not errorlevel 1 (
    set "PYTHON_CMD=py -3"
) else (
    where python >nul 2>&1
    if errorlevel 1 (
        echo [CHYBA] Python nebyl nalezen. Nainstaluj Python a povol PATH.
        pause
        exit /b 1
    )
    set "PYTHON_CMD=python"
)

if not exist ".venv-system\Scripts\python.exe" (
    echo Vytvarim izolovane prostredi .venv-system...
    %PYTHON_CMD% -m venv .venv-system
    if errorlevel 1 (
        echo [CHYBA] Vytvoreni virtualniho prostredi selhalo.
        pause
        exit /b 1
    )
)

set "VENV_PYTHON=%CD%\.venv-system\Scripts\python.exe"
echo Pouzivam izolovane zavislosti v .venv-system.
echo Aktualizuji pip...
"%VENV_PYTHON%" -m pip install --upgrade pip
if errorlevel 1 goto :install_error

echo.
echo Instaluji nebo aktualizuji zavislosti mojeAI...
"%VENV_PYTHON%" -m pip install -r requirements.txt
if errorlevel 1 goto :install_error

echo.
echo Spoustim server v novem okne...
start "MojeAI - Server (System Python)" /D "%CD%" cmd /k ""%VENV_PYTHON%" app.py"

echo.
echo ============================================================
echo    VYBER PROHLIZECE
echo ============================================================
"%VENV_PYTHON%" browser_launcher.py --wait
if errorlevel 1 (
    echo [VAROVANI] Server se nepodarilo overit nebo otevrit prohlizec.
)

echo.
echo Server bezi na http://127.0.0.1:5000
echo Pro ukonceni zavri okno serveru.
echo.
pause
exit /b 0

:install_error
echo.
echo [CHYBA] Instalace zavislosti selhala.
echo Ostatni Python aplikace nebyly zmeneny; balicky jsou pouze v .venv-system.
pause
exit /b 1
