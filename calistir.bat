@echo off
REM =====================================================================
REM  Gercek Zamanli Duygu Analizi - Baslatici
REM
REM  Bu dosyaya cift tiklamak yeterlidir. Gerekli paketler kurulu degilse
REM  kurulumu - kur.bat - kendisi baslatir.
REM =====================================================================
setlocal
cd /d "%~dp0"
title Duygu Analizi

set "PY_EXE="

REM 1) Projeye ozel sanal ortam - kur.bat bunu olusturur
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import cv2, deepface" >nul 2>&1 && set "PY_EXE=.venv\Scripts\python.exe"
)

REM 2) Paketleri gercekten iceren bir sistem Python'u ara
if not defined PY_EXE (
    for %%V in (3.12 3.11 3.10 3.9 3.13 3.14) do (
        if not defined PY_EXE (
            py -%%V -c "import cv2, deepface" >nul 2>&1 && set "PY_EXE=py -%%V"
        )
    )
)
if not defined PY_EXE (
    python -c "import cv2, deepface" >nul 2>&1 && set "PY_EXE=python"
)

REM 3) Hicbiri yoksa kurulumu otomatik baslat
if not defined PY_EXE (
    echo.
    echo  [BILGI] Gerekli paketler bulunamadi. Kurulum baslatiliyor...
    echo          Bu islem ilk seferde 5-15 dakika surebilir.
    echo.
    call "%~dp0kur.bat" --sessiz
    if exist ".venv\Scripts\python.exe" set "PY_EXE=.venv\Scripts\python.exe"
)

if not defined PY_EXE (
    echo.
    echo  [HATA] Kurulum tamamlanamadi.
    echo         Ayrintili mesajlar icin  kur.bat  dosyasini calistirin.
    echo.
    pause
    exit /b 2
)

echo  [BILGI] Kullanilan yorumlayici: %PY_EXE%
%PY_EXE% duygu_analiz.py %*
set "SONUC=%ERRORLEVEL%"

if not "%SONUC%"=="0" (
    echo.
    echo  [BILGI] Uygulama %SONUC% kodu ile kapandi.
    pause
)
endlocal & exit /b %SONUC%
