@echo off
REM Duygu Analizi baslatici
REM Gerekli paketlerin kurulu oldugu Python surumunu otomatik secer.
setlocal
cd /d "%~dp0"

set "PY_EXE="

REM 1) Sanal ortam varsa onu kullan
if exist ".venv\Scripts\python.exe" set "PY_EXE=.venv\Scripts\python.exe"

REM 2) Paketleri gercekten iceren bir surum bul (once 3.12, sonra digerleri)
if not defined PY_EXE (
    for %%V in (3.12 3.13 3.11 3.14) do (
        if not defined PY_EXE (
            py -%%V -c "import cv2, deepface" >nul 2>&1 && set "PY_EXE=py -%%V"
        )
    )
)

REM 3) Son care: varsayilan python
if not defined PY_EXE (
    python -c "import cv2, deepface" >nul 2>&1 && set "PY_EXE=python"
)

if not defined PY_EXE (
    echo.
    echo [HATA] Gerekli paketlerin kurulu oldugu bir Python bulunamadi.
    echo.
    echo Kurulum icin:
    echo    py -3.12 -m pip install -r requirements.txt
    echo.
    pause
    exit /b 2
)

echo [BILGI] Kullanilan yorumlayici: %PY_EXE%
%PY_EXE% duygu_analiz.py %*
set "SONUC=%ERRORLEVEL%"

if not "%SONUC%"=="0" (
    echo.
    echo [BILGI] Uygulama %SONUC% kodu ile kapandi.
    pause
)
endlocal & exit /b %SONUC%
