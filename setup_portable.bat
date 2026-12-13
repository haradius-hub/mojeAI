@echo off
setlocal
cd /d "%~dp0"
title MojeAI - Portable Setup

set "PYTHON=python\python.exe"

echo ============================================================
echo    MOJEAI - PORTABLE SETUP
echo ============================================================
echo.

if not exist "%PYTHON%" goto :download_python

echo [INFO] Kontroluji Portable Python...
"%PYTHON%" -c "import socket, ssl, sqlite3, zlib" >nul 2>&1
if errorlevel 1 (
    echo [VAROVANI] Portable Python je nekompletni nebo poskozeny.
    echo [INFO] Obnovuji soubory z oficialni distribuce Pythonu...
    goto :download_python
)
echo [INFO] Kontroluji nainstalovane zavislosti...
"%PYTHON%" -c "import flask, flask_cors, requests, google.genai, openai, huggingface_hub, cpuinfo, ddgs, pypdf, docx, openpyxl, pptx, odf.opendocument, reportlab" >nul 2>&1
if errorlevel 1 (
    echo [INFO] Nektere zavislosti chybi. Doplnim je bez mazani stavajicich balicku.
    goto :repair_dependencies
)
echo [OK] Python i zavislosti jsou pripraveny.
goto :launch_ready

:download_python
echo [1/4] Stahuji Embedded Python 3.12.3...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.3/python-3.12.3-embed-amd64.zip' -OutFile 'python.zip'"
if errorlevel 1 goto :download_error
if not exist "python.zip" goto :download_error

echo [2/4] Rozbaluji nebo obnovuji Python...
if not exist "python" mkdir "python"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; Expand-Archive -Path 'python.zip' -DestinationPath 'python' -Force"
if errorlevel 1 goto :extract_error
del "python.zip"

if not exist "%PYTHON%" goto :python_error
"%PYTHON%" -c "import socket, ssl, sqlite3, zlib" >nul 2>&1
if errorlevel 1 goto :python_error

:python_ready
if not exist "python\python312._pth" (
    echo [CHYBA] Soubor python\python312._pth nebyl nalezen.
    goto :error
)

echo [3/4] Povoleni site-packages...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $p='python\python312._pth'; $c=Get-Content $p; $c=$c -replace '^#import site$','import site'; Set-Content -Path $p -Value $c"
if errorlevel 1 goto :error

echo Cistim predchozi Python balicky...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $p='python\Lib\site-packages'; if (Test-Path $p) { Remove-Item -LiteralPath $p -Recurse -Force }; New-Item -ItemType Directory -Force -Path $p | Out-Null"
if errorlevel 1 goto :error

echo Stahuji get-pip.py...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; Invoke-WebRequest -Uri 'https://bootstrap.pypa.io/get-pip.py' -OutFile 'get-pip.py'"
if errorlevel 1 goto :download_error
if not exist "get-pip.py" goto :download_error

echo Instaluji cisty pip...
"%PYTHON%" get-pip.py
if errorlevel 1 goto :error

"%PYTHON%" -m pip --version
if errorlevel 1 goto :error

echo.
echo [4/4] Instaluji zakladni zavislosti...
"%PYTHON%" -m pip install --upgrade pip setuptools wheel
if errorlevel 1 goto :error

"%PYTHON%" -m pip install -r requirements.txt
if errorlevel 1 goto :error

echo.
echo Instaluji CPU backend podle podpory instrukcnich sad procesoru...
"%PYTHON%" tools\install_llama_backend.py
if errorlevel 1 (
    echo [VAROVANI] Kontrola nebo instalace llama-cpp-python se nezdarila.
    echo Cloudove modely mohou fungovat, ale lokalni GGUF a semanticka pamet nebudou dostupne.
)

echo.
echo ============================================================
echo    PORTABLE PROSTREDI JE PRIPRAVENO
echo ============================================================
echo Instalace dokoncena. Vracim se do spousteciho skriptu...
echo.
exit /b 0

:repair_dependencies
echo [INFO] Opravuji chybejici zavislosti bez odstraneni existujicich balicku...
"%PYTHON%" -m pip install -r requirements.txt
if errorlevel 1 goto :error
goto :launch_ready

:launch_ready
echo.
echo [INFO] Kontroluji funkcnost HTTP zavislosti (requests/charset-normalizer)...
"%PYTHON%" -c "import requests; import charset_normalizer; print('requests', requests.__version__, '| charset-normalizer', charset_normalizer.__version__)" >nul 2>&1
if errorlevel 1 (
    echo [VAROVANI] Balicek requests nebo charset-normalizer je poskozeny.
    echo [INFO] Ciste preinstaluji pouze tyto dve HTTP zavislosti...
    "%PYTHON%" -m pip install --force-reinstall --no-cache-dir "charset-normalizer>=3.3" "requests>=2.31.0"
    if errorlevel 1 goto :dependency_repair_error
)
"%PYTHON%" -c "import requests; import charset_normalizer; print('requests', requests.__version__, '| charset-normalizer', charset_normalizer.__version__)" 
if errorlevel 1 goto :dependency_repair_error
echo [OK] HTTP zavislosti jsou funkcni.

echo [INFO] Overuji kompatibilitu lokalniho CPU backendu...
if not exist "data\llama_backend.json" (
    "%PYTHON%" tools\verify_existing_llama_backend.py
    if errorlevel 1 (
        echo [VAROVANI] Stavajici lokalni backend se nepodarilo overit.
        echo Pro novou instalaci pouzij repair_llama_backend.bat.
        echo Cloudove modely zustavaji dostupne.
    )
)
echo [OK] Portable prostredi je pripravene.
exit /b 0

:dependency_repair_error
echo.
echo [CHYBA] Oprava HTTP zavislosti se nezdarila nebo jejich import stale selhava.
echo Server nebyl spusten. Ostatni balicky a data nebyly hromadne mazany.
goto :error

:download_error
echo [CHYBA] Stazeni souboru se nezdarilo. Zkontroluj pripojeni k internetu.
goto :error

:extract_error
echo [CHYBA] Rozbaleni Embedded Pythonu se nezdarilo.
if exist "python.zip" del "python.zip"
goto :error

:python_error
echo [CHYBA] Ani obnovena distribuce Pythonu neprosla kontrolou modulu.
echo Zkontroluj antivir a obsah slozky python.
goto :error

:error
echo.
echo [CHYBA] Instalace nebyla dokoncena. Zkontroluj hlaseni vyse.
if exist "python.zip" del "python.zip"
pause
exit /b 1
