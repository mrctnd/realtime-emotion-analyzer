@echo off
REM =====================================================================
REM  Gercek Zamanli Duygu Analizi - Otomatik Kurulum
REM
REM  Kullanim : bu dosyaya cift tiklayin.
REM  Sessiz   : kur.bat --sessiz   (calistir.bat tarafindan kullanilir)
REM =====================================================================
setlocal
cd /d "%~dp0"
title Duygu Analizi - Kurulum

set "SESSIZ=0"
if /i "%~1"=="--sessiz" set "SESSIZ=1"

echo.
echo  =========================================================
echo     GERCEK ZAMANLI DUYGU ANALIZI  -  KURULUM
echo  =========================================================
echo.
echo  Bu betik gereken her seyi otomatik kurar:
echo     * .venv  - sisteminizi kirletmeyen, projeye ozel Python ortami
echo     * OpenCV, DeepFace, TensorFlow, MediaPipe paketleri
echo     * duygu modelinin onbellege indirilmesi
echo.
echo  Internet baglantisi gerekir. Ilk kurulumda yaklasik 1 GB
echo  indirilir; baglantiniza gore 5-15 dakika surebilir.
echo.

REM -------------------------------------------------- 1/5  Python bul
echo  [1/5] Uygun Python surumu araniyor...
set "PY_EXE="
set "UYARI_SURUM=0"
for %%V in (3.12 3.11 3.10 3.9) do call :python_dene "py -%%V"
if not defined PY_EXE call :python_dene "python"
if not defined PY_EXE call :python_dene "py -3" zorla
if not defined PY_EXE call :python_dene "python" zorla
if not defined PY_EXE goto :python_yok

echo        Yorumlayici : %PY_EXE%
%PY_EXE% -c "import sys; print('        Surum       : ' + sys.version.split()[0])"
if "%UYARI_SURUM%"=="1" (
    echo.
    echo  [UYARI] Bu proje Python 3.9 - 3.12 ile test edilmistir.
    echo          Bulunan surum farkli; MediaPipe / TensorFlow paketleri
    echo          kurulamayabilir. Sorun cikarsa Python 3.12 kurun:
    echo          https://www.python.org/downloads/release/python-3129/
    echo.
)

REM -------------------------------------------------- 2/5  Sanal ortam
echo.
echo  [2/5] Sanal ortam hazirlaniyor...
if exist ".venv\Scripts\python.exe" goto :venv_hazir
%PY_EXE% -m venv .venv
if errorlevel 1 goto :venv_hatasi
:venv_hazir
set "VENV_PY=%CD%\.venv\Scripts\python.exe"
if not exist "%VENV_PY%" goto :venv_hatasi
echo        Hazir: %CD%\.venv

REM -------------------------------------------------- 3/5  pip
echo.
echo  [3/5] pip guncelleniyor...
"%VENV_PY%" -m pip install --upgrade pip --disable-pip-version-check -q

REM -------------------------------------------------- 4/5  Paketler
echo.
echo  [4/5] Paketler kuruluyor - en uzun adim, lutfen bekleyin...
echo.
"%VENV_PY%" -m pip install -r requirements.txt --disable-pip-version-check
if errorlevel 1 goto :paket_hatasi

REM -------------------------------------------------- 5/5  Dogrulama
echo.
echo  [5/5] Kurulum dogrulaniyor...
"%VENV_PY%" -c "import cv2, numpy, PIL, mediapipe, deepface; print('        Tum paketler yuklendi.')"
if errorlevel 1 goto :paket_hatasi

echo        Duygu modeli onbellege aliniyor - bir kez, biraz surebilir...
"%VENV_PY%" -c "import numpy as np; from deepface import DeepFace; DeepFace.analyze(np.zeros((48,48,3),dtype='uint8'), actions=['emotion'], enforce_detection=False, silent=True, detector_backend='skip')" >nul 2>&1
if errorlevel 1 (
    echo        [BILGI] Model simdi indirilemedi; ilk calistirmada indirilecek.
) else (
    echo        Model hazir.
)

echo.
echo  =========================================================
echo     KURULUM TAMAMLANDI
echo  =========================================================
echo.
echo  Uygulamayi baslatmak icin  calistir.bat  dosyasina cift tiklayin.
echo.
if "%SESSIZ%"=="1" goto :bitir_sessiz

choice /C EH /N /M "  Uygulamayi simdi baslatmak ister misiniz? [E/H] " 2>nul
if errorlevel 2 goto :bitir
if errorlevel 1 (
    echo.
    call "%~dp0calistir.bat"
    goto :bitir_sessiz
)
goto :bitir

REM =====================================================================
REM  Hata ekranlari
REM =====================================================================
:python_yok
echo.
echo  [HATA] Bilgisayarinizda Python bulunamadi.
echo.
echo  Yapmaniz gerekenler:
echo     1. Python 3.12'yi indirin:
echo        https://www.python.org/downloads/release/python-3129/
echo        Sayfanin altindaki "Windows installer 64-bit" baglantisi.
echo     2. Kurulum ekraninin ALTINDAKI
echo        "Add python.exe to PATH" kutusunu MUTLAKA isaretleyin.
echo     3. Kurulum bitince bu dosyayi - kur.bat - tekrar calistirin.
echo.
goto :hata_bitir

:venv_hatasi
echo.
echo  [HATA] Sanal ortam olusturulamadi.
echo.
echo  Denenecekler:
echo     * Proje klasorundeki .venv klasorunu silip tekrar deneyin.
echo     * Projeyi Turkce karakter icermeyen kisa bir yola tasiyin,
echo       ornegin C:\duygu-analizi
echo     * OneDrive ile eslenen bir klasorde iseniz baska yere tasiyin.
echo.
goto :hata_bitir

:paket_hatasi
echo.
echo  [HATA] Paketler kurulamadi.
echo.
echo  Denenecekler:
echo     * Internet baglantinizi kontrol edip kur.bat'i tekrar calistirin;
echo       yarim kalan indirmeler kaldigi yerden devam eder.
echo     * Kurumsal ag / VPN arkasindaysaniz baglantiyi kapatip deneyin.
echo     * Python surumunuz 3.13 veya ustuyse Python 3.12 kurun:
echo       https://www.python.org/downloads/release/python-3129/
echo       Ardindan .venv klasorunu silip kur.bat'i tekrar calistirin.
echo     * Antivirus yaziliminiz kurulumu engelliyor olabilir.
echo.
goto :hata_bitir

REM =====================================================================
REM  Yardimci: %~1 yorumlayici komutu, %~2 "zorla" ise surum kontrolsuz
REM =====================================================================
:python_dene
if defined PY_EXE goto :eof
%~1 -c "import sys" >nul 2>&1
if errorlevel 1 goto :eof
if /i "%~2"=="zorla" goto :python_dene_zorla
%~1 -c "import sys; raise SystemExit(0 if sys.version_info[:2] in [(3,9),(3,10),(3,11),(3,12)] else 1)" >nul 2>&1
if errorlevel 1 goto :eof
set "PY_EXE=%~1"
goto :eof
:python_dene_zorla
set "PY_EXE=%~1"
set "UYARI_SURUM=1"
goto :eof

REM =====================================================================
:bitir
if "%SESSIZ%"=="0" pause
:bitir_sessiz
endlocal
exit /b 0

:hata_bitir
if "%SESSIZ%"=="0" pause
endlocal
exit /b 1
