"""
🎭 Gerçek Zamanlı Duygu Analizi Uygulaması (Modernize Edilmiş UI)
==================================================================
Kameranızı kullanarak yüzünüzdeki duygu durumunu gerçek zamanlı analiz eder.
DeepFace + YuNet + MediaPipe ile güçlendirilmiştir.

Desteklenen Duygular:
  😊 Mutlu (Happy)
  😢 Üzgün (Sad)
  😠 Kızgın (Angry)
  😨 Korkmuş (Fear)
  😲 Şaşkın (Surprise)
  😐 Nötr (Neutral)
  🤢 İğrenmiş (Disgust)

Kontroller:
  Q / ESC : Çıkış
  S       : Ekran görüntüsü kaydet
  M       : Ayna modunu aç/kapat
  H       : Duygu geçmişi grafiğini göster/gizle
  R       : İstatistikleri sıfırla (kamera hata ekranında: yeniden bağlan)

Kurulum ve çalıştırma:
  kur.bat                           Tek tıkla kurulum: .venv + tüm paketler (ilk kez)
  calistir.bat                      Uygulamayı başlatır; gerekirse kurulumu da yapar
  py -3.12 duygu_analiz.py          Paketlerin kurulu olduğu sürümle elle çalıştır

Komut satırı seçenekleri:
  --kamera 1              Farklı kamera indeksi kullan
  --kaynak video.mp4      Kamera yerine video dosyası oynat (kamerasız test)
  --kamera-tara           Kullanılabilir kameraları listeleyip çık (tanılama)
  --genislik / --yukseklik    İstenen kamera çözünürlüğü
  --ayna-kapali           Ayna modunu kapalı başlat

Mimari notu:
  Pencere, kamera açılışından ve model yüklemesinden ÖNCE oluşturulur; kamera
  okuması ve DeepFace yüklemesi ayrı thread'lerde ilerler. Böylece arayüz her
  koşulda anında görünür, kamera yoksa pencere içinde tanılama ekranı çıkar ve
  kamera sonradan takılırsa bağlantı kendiliğinden kurulur.
"""

import argparse
import os
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from numbers import Real
from pathlib import Path
from typing import Any

# Bu mesaj konsol UTF-8 ayarlanmadan once yazildigi icin bilerek ASCII'dir.
_EKSIK_PAKET_MESAJI = """
[HATA] Zorunlu paket bulunamadi: {paket}

Bu betik su anda su Python yorumlayicisi ile calisiyor:
  {yorumlayici}

EN KOLAY COZUM - proje klasorundeki kur.bat dosyasina cift tiklayin.
Gerekli her seyi izole bir .venv ortamina otomatik kurar; ardindan
uygulamayi calistir.bat ile baslatin.

Elle kurmak isterseniz - eksik paketleri AYNI yorumlayiciya kurun:
  "{yorumlayici}" -m pip install -r requirements.txt

Windows'ta birden fazla Python kuruluysa dogru surumu secmek icin:
  py -3.12 -m pip install -r requirements.txt
  py -3.12 duygu_analiz.py
"""

try:
    import cv2
    import cv2.data
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
except ImportError as _import_hatasi:  # pragma: no cover - ortam kurulum hatası
    print(
        _EKSIK_PAKET_MESAJI.format(
            paket=_import_hatasi.name or _import_hatasi,
            yorumlayici=sys.executable,
        )
    )
    raise SystemExit(2) from _import_hatasi


def konsol_utf8_ayarla():
    """DeepFace günlüklerindeki Unicode karakterlerin Windows konsolunu çökertmesini önle."""
    for akis in (sys.stdout, sys.stderr):
        yeniden_yapilandir = getattr(akis, "reconfigure", None)
        if callable(yeniden_yapilandir):
            try:
                yeniden_yapilandir(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def guvenli_konsol_metni(metin):
    """Yeniden yapılandırılamayan terminaller için yazdırılabilir metin üret."""
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    return str(metin).encode(encoding, errors="replace").decode(encoding, errors="replace")


konsol_utf8_ayarla()


PROJE_KLASORU = Path(__file__).resolve().parent

# Arayüz her zaman bu sabit tuval üzerine çizilir; kamera çözünürlüğü ne olursa
# olsun panellerin üst üste binmesini engeller.
TUVAL_GENISLIK = 1280
TUVAL_YUKSEKLIK = 720
TUVAL_ARKA_PLAN = (22, 14, 12)

KAMERA_GENISLIK = 1280
KAMERA_YUKSEKLIK = 720
KAMERA_FPS = 30
KAMERA_ISINMA_DENEMESI = 10
KAMERA_TARAMA_DERINLIGI = 3
KAMERA_YENIDEN_DENEME_SANIYE = 2.0
MAKS_ARDISIK_FRAME_HATASI = 30
PENCERE_ANAHTARI = "Duygu Analizi - Gercek Zamanli"
PENCERE_BASLIGI = "🎭 Duygu Analizi - Gerçek Zamanlı"
EKRAN_GORUNTUSU_KLASORU = PROJE_KLASORU / "screenshots"

YUNET_MODEL_YOLU = PROJE_KLASORU / "models" / "face_detection_yunet_2023mar.onnx"
FACE_LANDMARKER_MODEL_YOLU = PROJE_KLASORU / "models" / "face_landmarker.task"
FONT_NORMAL_YOLU = Path("C:/Windows/Fonts/segoeui.ttf")
FONT_KALIN_YOLU = Path("C:/Windows/Fonts/segoeuib.ttf")
FONT_EMOJI_YOLU = Path("C:/Windows/Fonts/seguiemj.ttf")

DUYGU_CEVIRISI = {
    "happy": "Mutlu",
    "sad": "Üzgün",
    "angry": "Kızgın",
    "fear": "Korkmuş",
    "surprise": "Şaşkın",
    "neutral": "Nötr",
    "disgust": "İğrenmiş",
}

DUYGU_EMOJI = {
    "happy": "😊",
    "sad": "😢",
    "angry": "😠",
    "fear": "😨",
    "surprise": "😲",
    "neutral": "😐",
    "disgust": "🤢",
}

# Arayüz vurgu renkleri (tümü OpenCV'nin BGR sırasında)
RENK_ALTIN = (100, 215, 255)
RENK_CAMGOBEGI = (255, 215, 80)
RENK_YESIL = (120, 235, 80)
RENK_AMBER = (50, 200, 255)
RENK_KIRMIZI = (70, 70, 255)
RENK_MOR = (240, 100, 180)

# Modern Siber / Neomutlu Renk Paleti (BGR formatında)
DUYGU_RENK = {
    "happy":    (80, 235, 120),   # Neon Zümrüt Yeşili
    "sad":      (240, 160, 50),   # Gökyüzü Mavisi
    "angry":    (70, 70, 255),    # Mercan Kırmızı
    "fear":     (220, 100, 200),  # Amethist Mor
    "surprise": (30, 220, 255),   # Siber Sarı / Camgöbeği
    "neutral":  (190, 195, 205),  # Platin Gri
    "disgust":  (80, 200, 150),   # Naneli Yeşil
}


@dataclass(frozen=True)
class YuzTespiti:
    x: int
    y: int
    w: int
    h: int
    guven: float
    noktalar: tuple[tuple[int, int], ...] = ()

    @property
    def alan(self):
        return self.w * self.h


class TurkceMetinKatmani:
    """Türkçe metinleri ve emojileri Pillow ile tek geçişte, yüksek kalitede çizer."""

    _fontlar: dict[tuple[int, bool, bool], Any] = {}
    _emoji_kullanilabilir: bool | None = None

    def __init__(self, img):
        self.img = img
        self.komutlar = []

    @classmethod
    def emoji_destegi(cls):
        """Renkli emoji fontu yalnızca gerçekten yüklenebiliyorsa kullanılsın."""
        if cls._emoji_kullanilabilir is None:
            cls._emoji_kullanilabilir = False
            if FONT_EMOJI_YOLU.exists():
                try:
                    ImageFont.truetype(str(FONT_EMOJI_YOLU), 16)
                    cls._emoji_kullanilabilir = True
                except OSError:
                    pass
        return cls._emoji_kullanilabilir

    @classmethod
    def _font_adaylari(cls, kalin, emoji):
        adaylar = []
        if emoji and cls.emoji_destegi():
            adaylar.append(FONT_EMOJI_YOLU)
        adaylar.append(FONT_KALIN_YOLU if kalin else FONT_NORMAL_YOLU)
        adaylar.append(Path("C:/Windows/Fonts/arialbd.ttf" if kalin else "C:/Windows/Fonts/arial.ttf"))
        adaylar.append(Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
        adaylar.append(Path("/System/Library/Fonts/Supplemental/Arial.ttf"))
        return adaylar

    @classmethod
    def _font(cls, olcek, kalinlik=1, emoji=False):
        piksel = max(12, round(float(olcek) * 32))
        kalin = kalinlik >= 2
        anahtar = (piksel, kalin, emoji)

        if anahtar not in cls._fontlar:
            font = None
            for yol in cls._font_adaylari(kalin, emoji):
                try:
                    if yol.exists():
                        font = ImageFont.truetype(str(yol), piksel)
                        break
                except OSError:
                    continue
            cls._fontlar[anahtar] = font or ImageFont.load_default()

        return cls._fontlar[anahtar]

    @staticmethod
    def _emoji_karakteri_mi(karakter):
        kod = ord(karakter)
        return (
            0x1F000 <= kod <= 0x1FAFF      # emoji blokları
            or 0x1F1E6 <= kod <= 0x1F1FF   # bayrak harfleri
            or 0x2600 <= kod <= 0x27BF     # ⚠ ⚡ ✅ 🔍 gibi semboller
            or 0x2300 <= kod <= 0x23FF     # ⏱ ⏳ ⌛
            or 0x2B00 <= kod <= 0x2BFF     # ⭐ ⬆
            or kod in (0x2139, 0x2122, 0x203C, 0x2049)
        )

    @classmethod
    def _parcala(cls, metin):
        """Metni emoji ve düz yazı bölümlerine ayır.

        Segoe UI Emoji fontu Türkçe harfleri (İ, ğ, ş) içermez; tüm dizeyi emoji
        fontuyla çizmek 'ANAL□Z□' gibi bozuk çıktı verir. Bu yüzden her bölüm
        kendi fontuyla, yan yana çizilir.
        """
        parcalar: list[tuple[str, bool]] = []
        for karakter in str(metin):
            # Varyasyon seçici ve ZWJ, önceki emoji parçasına ait olmalı.
            if karakter in ("️", "︎", "‍") and parcalar:
                parcalar[-1] = (parcalar[-1][0] + karakter, parcalar[-1][1])
                continue

            emoji_mi = cls._emoji_karakteri_mi(karakter)
            if parcalar and parcalar[-1][1] == emoji_mi:
                parcalar[-1] = (parcalar[-1][0] + karakter, emoji_mi)
            else:
                parcalar.append((karakter, emoji_mi))
        return parcalar

    @classmethod
    def _uzunluk(cls, font, yazi):
        try:
            return float(font.getlength(yazi))
        except (AttributeError, TypeError):
            kutu = font.getbbox(yazi)
            return float(kutu[2] - kutu[0]) if kutu else 0.0

    def boyut(self, metin, olcek, kalinlik=1, emoji=False):
        yazi = str(metin)
        temel_font = self._font(olcek, kalinlik, False)

        if emoji and self.emoji_destegi():
            genislik = sum(
                self._uzunluk(self._font(olcek, kalinlik, emoji_mi), parca)
                for parca, emoji_mi in self._parcala(yazi)
            )
        else:
            genislik = self._uzunluk(temel_font, yazi)

        try:
            kutu = temel_font.getbbox(yazi, anchor="ls")
        except (TypeError, ValueError):
            kutu = temel_font.getbbox(yazi)
        yukseklik = round(kutu[3] - kutu[1]) if kutu else 0
        return round(genislik), yukseklik

    def yaz(self, metin, konum, olcek, renk, kalinlik=1, emoji=False):
        self.komutlar.append(
            (str(metin), konum, float(olcek), renk, int(kalinlik), bool(emoji))
        )

    def _parca_ciz(self, cizim, konum, yazi, font, dolgu, embedded):
        try:
            cizim.text(
                konum,
                yazi,
                font=font,
                fill=dolgu,
                anchor="ls",
                embedded_color=embedded,
            )
        except (TypeError, ValueError, OSError):
            try:
                cizim.text(konum, yazi, font=font, fill=dolgu, anchor="ls")
            except (TypeError, ValueError, OSError):
                cizim.text(konum, yazi, font=font, fill=dolgu)

    def uygula(self):
        if not self.komutlar:
            return

        rgb = cv2.cvtColor(self.img, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(rgb)
        cizim = ImageDraw.Draw(pil_img)

        for metin, konum, olcek, renk, kalinlik, emoji in self.komutlar:
            b, g, r = (int(deger) for deger in renk)
            dolgu = (r, g, b)

            if emoji and self.emoji_destegi():
                x = float(konum[0])
                y = konum[1]
                for parca, emoji_mi in self._parcala(metin):
                    font = self._font(olcek, kalinlik, emoji_mi)
                    self._parca_ciz(cizim, (x, y), parca, font, dolgu, emoji_mi)
                    x += self._uzunluk(font, parca)
            else:
                font = self._font(olcek, kalinlik, False)
                self._parca_ciz(cizim, konum, metin, font, dolgu, False)

        self.komutlar.clear()
        self.img[:] = cv2.cvtColor(np.asarray(pil_img), cv2.COLOR_RGB2BGR)


class YuzDedektoru:
    """YuNet ile hassas yüz tespiti; model kullanılamazsa Haar'a geri döner."""

    def __init__(self):
        self.yunet = None
        self.haar = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        self.backend_adi = "Haar Cascade"
        self._yunet_hatasi_yazildi = False

        if YUNET_MODEL_YOLU.exists() and hasattr(cv2, "FaceDetectorYN"):
            try:
                self.yunet = cv2.FaceDetectorYN.create(
                    str(YUNET_MODEL_YOLU),
                    "",
                    (640, 360),
                    0.80,
                    0.30,
                    5000,
                )
                self.backend_adi = "YuNet"
            except cv2.error as hata:
                print(f"[UYARI] YuNet yüklenemedi, Haar kullanılacak: {hata}")

    def bul(self, frame):
        if self.yunet is not None:
            try:
                return self._yunet_ile_bul(frame)
            except cv2.error as hata:
                if not self._yunet_hatasi_yazildi:
                    print(f"[UYARI] YuNet tespiti başarısız, Haar kullanılacak: {hata}")
                    self._yunet_hatasi_yazildi = True

        return self._haar_ile_bul(frame)

    def _yunet_ile_bul(self, frame):
        yunet = self.yunet
        if yunet is None:
            return []

        h, w = frame.shape[:2]
        olcek = min(1.0, 640.0 / max(w, 1))
        kucuk_w = max(1, round(w * olcek))
        kucuk_h = max(1, round(h * olcek))
        kucuk = cv2.resize(frame, (kucuk_w, kucuk_h), interpolation=cv2.INTER_AREA)

        yunet.setInputSize((kucuk_w, kucuk_h))
        _, ham_yuzler = yunet.detect(kucuk)
        if ham_yuzler is None:
            return []

        ters_olcek = 1.0 / olcek
        yuzler = []

        for satir in ham_yuzler:
            x, y, fw, fh = (
                round(float(deger) * ters_olcek)
                for deger in satir[:4]
            )
            x = max(0, min(x, w - 1))
            y = max(0, min(y, h - 1))
            fw = max(1, min(fw, w - x))
            fh = max(1, min(fh, h - y))
            guven = float(satir[14])

            noktalar = tuple(
                (
                    round(float(satir[indeks]) * ters_olcek),
                    round(float(satir[indeks + 1]) * ters_olcek),
                )
                for indeks in range(4, 14, 2)
            )
            yuzler.append(YuzTespiti(x, y, fw, fh, guven, noktalar))

        return sorted(yuzler, key=lambda yuz: yuz.alan, reverse=True)

    def _haar_ile_bul(self, frame):
        h, w = frame.shape[:2]
        olcek = min(1.0, 640.0 / max(w, 1))
        kucuk = cv2.resize(
            frame,
            (max(1, round(w * olcek)), max(1, round(h * olcek))),
            interpolation=cv2.INTER_AREA,
        )
        gri = cv2.cvtColor(kucuk, cv2.COLOR_BGR2GRAY)
        ham_yuzler = self.haar.detectMultiScale(
            gri,
            scaleFactor=1.08,
            minNeighbors=6,
            minSize=(50, 50),
        )
        ters_olcek = 1.0 / olcek
        return sorted(
            [
                YuzTespiti(
                    round(float(x) * ters_olcek),
                    round(float(y) * ters_olcek),
                    round(float(fw) * ters_olcek),
                    round(float(fh) * ters_olcek),
                    0.70,
                )
                for x, y, fw, fh in ham_yuzler
            ],
            key=lambda yuz: yuz.alan,
            reverse=True,
        )


class YuzTakipci:
    """Birincil yüzü kareler arasında eşleştirip kutu titreşimini azaltır."""

    def __init__(self, alfa=0.42, kayip_toleransi=6):
        self.alfa = float(alfa)
        self.kayip_toleransi = int(kayip_toleransi)
        self.son_yuz: YuzTespiti | None = None
        self.kayip_kare = 0

    @staticmethod
    def _iou(a, b):
        sol = max(a.x, b.x)
        ust = max(a.y, b.y)
        sag = min(a.x + a.w, b.x + b.w)
        alt = min(a.y + a.h, b.y + b.h)
        kesisim = max(0, sag - sol) * max(0, alt - ust)
        birlesim = a.alan + b.alan - kesisim
        return kesisim / max(birlesim, 1)

    def _yumusat(self, eski, yeni):
        if eski is None:
            return yeni

        alfa = self.alfa

        def karistir(eski_deger, yeni_deger):
            return round((1.0 - alfa) * eski_deger + alfa * yeni_deger)

        noktalar = yeni.noktalar
        if eski.noktalar and len(eski.noktalar) == len(yeni.noktalar):
            noktalar = tuple(
                (karistir(ep[0], yp[0]), karistir(ep[1], yp[1]))
                for ep, yp in zip(eski.noktalar, yeni.noktalar)
            )

        return YuzTespiti(
            karistir(eski.x, yeni.x),
            karistir(eski.y, yeni.y),
            max(1, karistir(eski.w, yeni.w)),
            max(1, karistir(eski.h, yeni.h)),
            (1.0 - alfa) * eski.guven + alfa * yeni.guven,
            noktalar,
        )

    def guncelle(self, yuzler):
        if not yuzler:
            self.kayip_kare += 1
            if self.kayip_kare > self.kayip_toleransi:
                self.son_yuz = None
            return []

        self.kayip_kare = 0
        aday = yuzler[0]
        if self.son_yuz is not None:
            eslesen = max(yuzler, key=lambda yuz: self._iou(self.son_yuz, yuz))
            if self._iou(self.son_yuz, eslesen) >= 0.08:
                aday = eslesen

        birincil = self._yumusat(self.son_yuz, aday)
        self.son_yuz = birincil
        digerleri = sorted(
            (yuz for yuz in yuzler if yuz is not aday),
            key=lambda yuz: yuz.alan,
            reverse=True,
        )
        return [birincil, *digerleri]

    def sifirla(self):
        self.son_yuz = None
        self.kayip_kare = 0


@dataclass(frozen=True)
class YuzKalitesi:
    toplam: float
    netlik: float
    isik: float
    boyut: float
    poz: float
    algilama: float
    uygun: bool
    mesaj: str


def yuz_kalitesini_olc(frame, yuz, yuz_roi):
    """Analiz öncesinde netlik, ışık, yüz boyutu ve pozu puanla."""
    if yuz_roi is None or yuz_roi.size == 0:
        return YuzKalitesi(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, False, "Yüz görüntüsü yetersiz")

    gri = cv2.cvtColor(yuz_roi, cv2.COLOR_BGR2GRAY)
    gri = cv2.resize(gri, (192, 192), interpolation=cv2.INTER_AREA)
    parlaklik = float(np.mean(gri))
    kontrast = float(np.std(gri))
    laplace_varyansi = float(cv2.Laplacian(gri, cv2.CV_64F).var())

    keskinlik = float(np.clip((laplace_varyansi - 18.0) / 150.0, 0.0, 1.0))
    kontrast_puani = float(np.clip((kontrast - 18.0) / 38.0, 0.0, 1.0))
    netlik = 0.78 * keskinlik + 0.22 * kontrast_puani
    isik = float(np.clip(1.0 - abs(parlaklik - 132.0) / 108.0, 0.0, 1.0))

    frame_h, frame_w = frame.shape[:2]
    yuz_orani = min(yuz.w, yuz.h) / max(1, min(frame_w, frame_h))
    boyut = float(np.clip((yuz_orani - 0.085) / 0.18, 0.0, 1.0))

    poz = 0.65
    if len(yuz.noktalar) >= 3:
        goz_1 = np.asarray(yuz.noktalar[0], dtype=np.float64)
        goz_2 = np.asarray(yuz.noktalar[1], dtype=np.float64)
        burun = np.asarray(yuz.noktalar[2], dtype=np.float64)
        goz_ortasi = (goz_1 + goz_2) / 2.0
        goz_mesafesi = float(np.linalg.norm(goz_2 - goz_1))
        yatay_sapma = abs(float(burun[0] - goz_ortasi[0])) / max(goz_mesafesi, 1.0)
        egim = abs(float(np.degrees(np.arctan2(
            goz_2[1] - goz_1[1],
            goz_2[0] - goz_1[0],
        ))))
        if egim > 90.0:
            egim = abs(180.0 - egim)
        merkez_puani = float(np.clip(1.0 - yatay_sapma / 0.42, 0.0, 1.0))
        egim_puani = float(np.clip(1.0 - egim / 28.0, 0.0, 1.0))
        poz = 0.72 * merkez_puani + 0.28 * egim_puani

    algilama = float(np.clip((yuz.guven - 0.72) / 0.24, 0.0, 1.0))
    toplam = (
        0.29 * netlik
        + 0.22 * isik
        + 0.19 * boyut
        + 0.18 * poz
        + 0.12 * algilama
    )

    if isik < 0.30:
        mesaj = "Işığı artırın"
    elif netlik < 0.26:
        mesaj = "Sabit durun; görüntü bulanık"
    elif boyut < 0.28:
        mesaj = "Kameraya biraz yaklaşın"
    elif poz < 0.34:
        mesaj = "Yüzünüzü kameraya çevirin"
    else:
        mesaj = "Analiz için uygun"

    uygun = (
        toplam >= 0.46
        and isik >= 0.24
        and netlik >= 0.20
        and boyut >= 0.18
        and poz >= 0.28
    )
    return YuzKalitesi(
        float(np.clip(toplam, 0.0, 1.0)),
        float(netlik),
        float(isik),
        float(boyut),
        float(poz),
        float(algilama),
        uygun,
        mesaj,
    )


class DuyguFiltresi:
    """Anlık tahmin sıçramalarını EMA ve değişim eşiği ile yumuşatır."""

    def __init__(self, alfa=0.45, degisim_esigi=5.0):
        self.alfa = alfa
        self.degisim_esigi = degisim_esigi
        self.ortalamalar: dict[str, float] = {}
        self.mevcut: str | None = None

    def guncelle(self, olasiliklar):
        for duygu in DUYGU_CEVIRISI:
            yeni = float(olasiliklar.get(duygu, 0.0))
            eski = self.ortalamalar.get(duygu, yeni)
            self.ortalamalar[duygu] = self.alfa * yeni + (1 - self.alfa) * eski

        aday = max(
            self.ortalamalar,
            key=lambda duygu: self.ortalamalar[duygu],
        )

        if self.mevcut is not None and aday != self.mevcut:
            mevcut_puan = self.ortalamalar.get(self.mevcut, 0.0)
            aday_puan = self.ortalamalar[aday]
            if aday_puan < mevcut_puan + self.degisim_esigi:
                aday = self.mevcut

        self.mevcut = aday
        return aday, dict(self.ortalamalar)

    def sifirla(self):
        self.ortalamalar.clear()
        self.mevcut = None


@dataclass(frozen=True)
class IfadeSinyali:
    gulumseme: float
    kaynak: str


class IfadeDogrulayici:
    """DeepFace sonucunu MediaPipe blendshape sinyaliyle çapraz doğrular."""

    def __init__(self):
        self.landmarker = None
        self.backend_adi = "Gülümseme Cascade"
        self.gulumseme_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_smile.xml"
        )

    def yukle(self):
        if not FACE_LANDMARKER_MODEL_YOLU.exists():
            print("[UYARI] MediaPipe yüz işaretleyici modeli bulunamadı.")
            return

        try:
            import mediapipe as mp
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision

            secenekler = vision.FaceLandmarkerOptions(
                base_options=mp_python.BaseOptions(
                    model_asset_path=str(FACE_LANDMARKER_MODEL_YOLU)
                ),
                running_mode=vision.RunningMode.IMAGE,
                num_faces=1,
                min_face_detection_confidence=0.5,
                min_face_presence_confidence=0.5,
                output_face_blendshapes=True,
            )
            self.landmarker = vision.FaceLandmarker.create_from_options(secenekler)
            self._mp = mp
            self.backend_adi = "MediaPipe Blendshapes"
        except Exception as hata:
            self.landmarker = None
            print(
                "[UYARI] MediaPipe ifade doğrulayıcı yüklenemedi; "
                f"cascade kullanılacak: {guvenli_konsol_metni(hata)}"
            )

    def olc(self, yuz_roi):
        landmarker = self.landmarker
        if landmarker is not None:
            try:
                rgb = cv2.cvtColor(yuz_roi, cv2.COLOR_BGR2RGB)
                mp_gorsel = self._mp.Image(
                    image_format=self._mp.ImageFormat.SRGB,
                    data=rgb,
                )
                sonuc = landmarker.detect(mp_gorsel)
                if sonuc.face_blendshapes:
                    puanlar = {
                        kategori.category_name: float(kategori.score)
                        for kategori in sonuc.face_blendshapes[0]
                    }
                    gulumseme = (
                        puanlar.get("mouthSmileLeft", 0.0)
                        + puanlar.get("mouthSmileRight", 0.0)
                    ) / 2.0
                    return IfadeSinyali(
                        max(0.0, min(1.0, gulumseme)),
                        self.backend_adi,
                    )
            except Exception as hata:
                print(
                    "[UYARI] MediaPipe ifade ölçümü başarısız: "
                    f"{guvenli_konsol_metni(hata)}"
                )

        gri = cv2.cvtColor(yuz_roi, cv2.COLOR_BGR2GRAY)
        baslangic = gri.shape[0] // 2
        agiz_bolgesi = gri[baslangic:, :]
        gulumsemeler = self.gulumseme_cascade.detectMultiScale(
            agiz_bolgesi,
            scaleFactor=1.6,
            minNeighbors=20,
            minSize=(25, 12),
        )
        return IfadeSinyali(
            0.65 if len(gulumsemeler) > 0 else 0.0,
            self.backend_adi,
        )

    def kapat(self):
        landmarker = self.landmarker
        if landmarker is not None:
            try:
                landmarker.close()
            except Exception:
                pass
            self.landmarker = None


def olasiliklari_kalibre_et(olasiliklar, ifade_sinyali):
    """Aşırı güveni yumuşat ve doğrulanmayan 'mutlu' sonucunu nötre aktar."""
    temiz = {
        duygu: max(0.0, float(olasiliklar.get(duygu, 0.0)))
        for duygu in DUYGU_CEVIRISI
    }
    toplam = sum(temiz.values())
    if toplam <= 0:
        return {duygu: 0.0 for duygu in DUYGU_CEVIRISI}

    temiz = {duygu: deger * 100.0 / toplam for duygu, deger in temiz.items()}

    gulumseme = ifade_sinyali.gulumseme
    gulumseme_destegi = max(0.0, min(1.0, (gulumseme - 0.12) / 0.38))
    mutlu_tavani = 18.0 + 82.0 * gulumseme_destegi

    if temiz["happy"] > mutlu_tavani:
        aktarim = temiz["happy"] - mutlu_tavani
        temiz["happy"] = mutlu_tavani
        temiz["neutral"] += aktarim

    sicaklik = 1.18
    yumusak = {
        duygu: (deger + 0.25) ** (1.0 / sicaklik)
        for duygu, deger in temiz.items()
    }
    yumusak_toplam = sum(yumusak.values())
    return {
        duygu: deger * 100.0 / yumusak_toplam
        for duygu, deger in yumusak.items()
    }


def yuz_roi_hazirla(frame, yuz):
    """YuNet göz noktalarıyla yüzü düzleştirip kare ve dengeli bir ROI üret."""
    h, w = frame.shape[:2]
    kaynak = frame

    if len(yuz.noktalar) >= 2:
        sol_goz, sag_goz = sorted(yuz.noktalar[:2], key=lambda nokta: nokta[0])
        dx = sag_goz[0] - sol_goz[0]
        dy = sag_goz[1] - sol_goz[1]
        aci = float(np.degrees(np.arctan2(dy, dx)))

        if 2.0 <= abs(aci) <= 25.0:
            merkez = (
                (sol_goz[0] + sag_goz[0]) / 2.0,
                (sol_goz[1] + sag_goz[1]) / 2.0,
            )
            matris = cv2.getRotationMatrix2D(merkez, aci, 1.0)
            kaynak = cv2.warpAffine(
                frame,
                matris,
                (w, h),
                flags=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REFLECT_101,
            )

    merkez_x = yuz.x + yuz.w / 2.0
    merkez_y = yuz.y + yuz.h / 2.0
    kenar = max(yuz.w, yuz.h) * 1.42
    x1 = max(0, round(merkez_x - kenar / 2))
    y1 = max(0, round(merkez_y - kenar / 2))
    x2 = min(w, round(merkez_x + kenar / 2))
    y2 = min(h, round(merkez_y + kenar / 2))

    roi = kaynak[y1:y2, x1:x2]
    if roi.size == 0 or min(roi.shape[:2]) < 64:
        return None

    return roi


class DuyguAnalizMotoru:
    """Arka planda kesintisiz, non-blocking duygu analizi çalıştıran motor."""

    def __init__(self):
        self.son_sonuc: dict[str, Any] | None = None
        # Her yeni sonuçta artar; arayüz aynı sonucu birden çok kez işlemesin.
        self.sonuc_sirasi = 0
        self.analiz_suresi = 0.0
        self.lock = threading.Lock()
        self._model_yuklendi = False
        self.model_hatasi: str | None = None
        self.ifade_dogrulayici = IfadeDogrulayici()
        # Yükleme bitince (başarılı ya da hatalı) kurulur; arayüz buna bakar.
        self.hazir = threading.Event()

        self._mevcut_roi: np.ndarray | None = None
        self._roi_lock = threading.Lock()
        self._calisiyor = True
        self._yeni_talep = threading.Event()
        self._worker_thread: threading.Thread | None = None

    @property
    def kullanilabilir(self):
        return self._model_yuklendi and self.model_hatasi is None

    def arka_planda_yukle(self):
        """Modeli arayüzü bloklamadan yükle; kamera açılışıyla paralel çalışır."""
        def gorev():
            try:
                self.model_yukle()
            finally:
                self.hazir.set()

        threading.Thread(target=gorev, daemon=True, name="model-yukle").start()

    def model_yukle(self):
        """DeepFace modelini ön yükle ve arka plan worker thread'ini başlat."""
        try:
            from deepface import DeepFace
            dummy = np.zeros((48, 48, 3), dtype=np.uint8)
            DeepFace.analyze(
                dummy,
                actions=['emotion'],
                enforce_detection=False,
                silent=True,
                detector_backend='skip',
            )
            self.ifade_dogrulayici.yukle()
            self._model_yuklendi = True
            self.model_hatasi = None

            self._worker_thread = threading.Thread(target=self._analiz_worker, daemon=True)
            self._worker_thread.start()

            print("[OK] DeepFace modeli başarıyla yüklendi!")
            print(f"[OK] İfade doğrulayıcı: {self.ifade_dogrulayici.backend_adi}")
            return True
        except Exception as e:
            self.model_hatasi = str(e)
            print(f"[HATA] Model yüklenirken hata: {guvenli_konsol_metni(e)}")
            return False

    def analiz_talebi_gonder(self, yuz_roi):
        """Ana thread'den yeni yüz görüntüsünü kesintisiz olarak arka plana ilet."""
        if not self._model_yuklendi or yuz_roi is None:
            return
        with self._roi_lock:
            self._mevcut_roi = yuz_roi.copy()
        self._yeni_talep.set()

    def _analiz_worker(self):
        """Arka planda ana arayüz döngüsünü engellemeden sürekli analiz yapan işçi thread."""
        from deepface import DeepFace

        while self._calisiyor:
            self._yeni_talep.wait(timeout=0.05)
            self._yeni_talep.clear()

            with self._roi_lock:
                roi = self._mevcut_roi
                self._mevcut_roi = None

            if roi is None or not self._model_yuklendi:
                continue

            try:
                baslangic = time.time()
                sonuclar: Any = DeepFace.analyze(
                    roi,
                    actions=['emotion'],
                    enforce_detection=False,
                    silent=True,
                    detector_backend='skip'
                )

                if isinstance(sonuclar, list) and sonuclar:
                    sonuc = sonuclar[0]
                else:
                    sonuc = sonuclar

                if isinstance(sonuc, dict):
                    ham_olasiliklar = sonuc.get("emotion", {})
                    if isinstance(ham_olasiliklar, dict):
                        sayisal_olasiliklar = {
                            str(duygu): float(deger)
                            for duygu, deger in ham_olasiliklar.items()
                            if isinstance(deger, Real)
                        }
                        ifade_sinyali = self.ifade_dogrulayici.olc(roi)
                        kalibre = olasiliklari_kalibre_et(
                            sayisal_olasiliklar,
                            ifade_sinyali,
                        )
                        sonuc = dict(sonuc)
                        sonuc["emotion_raw"] = sayisal_olasiliklar
                        sonuc["emotion"] = kalibre
                        sonuc["dominant_emotion"] = max(
                            kalibre,
                            key=lambda duygu: kalibre[duygu],
                        )
                        sonuc["smile_score"] = ifade_sinyali.gulumseme
                        sonuc["expression_backend"] = ifade_sinyali.kaynak

                    sure = time.time() - baslangic
                    with self.lock:
                        self.son_sonuc = sonuc
                        self.sonuc_sirasi += 1
                        self.analiz_suresi = sure
            except Exception:
                pass

    def yeni_sonuc_al(self, bilinen_sira):
        """Yalnızca `bilinen_sira`dan daha yeni bir sonuç varsa döndür.

        Aynı tahminin her karede tekrar işlenmesini, dolayısıyla oturum
        istatistiklerinin ve zaman serisi grafiğinin şişmesini engeller.
        """
        with self.lock:
            if self.sonuc_sirasi == bilinen_sira:
                return None, bilinen_sira
            return self.son_sonuc, self.sonuc_sirasi

    def kapat(self):
        self._calisiyor = False
        self._yeni_talep.set()
        worker = self._worker_thread
        if worker is not None and worker.is_alive():
            worker.join(timeout=1.0)
        self.ifade_dogrulayici.kapat()


class DuyguGecmisi:
    """Duygu geçmişini takip eden sınıf."""

    def __init__(self, max_kayit=300):
        self.gecmis = deque(maxlen=max_kayit)
        self.duygu_sayaci = {d: 0 for d in DUYGU_CEVIRISI.keys()}
        self.toplam = 0

    def ekle(self, duygu, olasiliklar):
        self.gecmis.append({
            "duygu": duygu,
            "olasiliklar": olasiliklar,
            "zaman": time.time()
        })
        self.duygu_sayaci[duygu] = self.duygu_sayaci.get(duygu, 0) + 1
        self.toplam += 1

    def sifirla(self):
        self.gecmis.clear()
        self.duygu_sayaci = {d: 0 for d in DUYGU_CEVIRISI.keys()}
        self.toplam = 0

    def baskin_duygu(self):
        if self.toplam == 0:
            return "neutral"
        return max(
            self.duygu_sayaci,
            key=lambda duygu: self.duygu_sayaci[duygu],
        )

    def yuzde_hesapla(self):
        if self.toplam == 0:
            return {d: 0.0 for d in DUYGU_CEVIRISI.keys()}
        return {d: (s / self.toplam) * 100 for d, s in self.duygu_sayaci.items()}


class ToastBildirimi:
    """Ekran ortasında beliren modern bildirim kartı."""
    def __init__(self):
        self.metin = ""
        self.ikon = "ℹ️"
        self.bitis_zamani = 0.0
        self.renk = RENK_YESIL

    def goster(self, metin, ikon="ℹ️", sure=2.5, renk=RENK_YESIL):
        self.metin = metin
        self.ikon = ikon
        self.bitis_zamani = time.time() + sure
        self.renk = renk

    def ciz(self, img, metin_katman):
        if time.time() >= self.bitis_zamani or not self.metin:
            return

        h, w = img.shape[:2]
        tam_metin = f"{self.ikon}  {self.metin}"
        w_m, _ = metin_katman.boyut(tam_metin, 0.48, 2, emoji=True)

        card_w = w_m + 36
        card_h = 40
        cx = (w - card_w) // 2
        cy = h - 85

        yuvarlatilmis_dikdortgen(
            img,
            (cx, cy),
            (cx + card_w, cy + card_h),
            (38, 24, 18),
            kalinlik=2,
            r=10,
            dolgu=1,
            alfa=0.94,
            kenar_renk=self.renk
        )

        metin_katman.yaz(tam_metin, (cx + 18, cy + 27), 0.48, (255, 250, 245), 2, emoji=True)


# ── YENİ GELİŞMİŞ ÇİZİM FONKSİYONLARI ─────────────────────────────────────

def yuvarlatilmis_dikdortgen(img, pt1, pt2, renk, kalinlik=1, r=12, dolgu=-1, alfa=0.85, kenar_renk=None):
    """Gelişmiş yuvarlatılmış köşeli camgöbeği/koyu modern kart/panel çizimi."""
    x1, y1 = int(pt1[0]), int(pt1[1])
    x2, y2 = int(pt2[0]), int(pt2[1])
    w = x2 - x1
    h = y2 - y1
    if w <= 0 or h <= 0:
        return
    r = min(r, w // 2, h // 2)

    if dolgu != -1:
        mask = np.zeros((h, w), dtype=np.uint8)
        cv2.rectangle(mask, (r, 0), (w - r, h), 255, -1)
        cv2.rectangle(mask, (0, r), (w, h - r), 255, -1)
        cv2.circle(mask, (r, r), r, 255, -1)
        cv2.circle(mask, (w - r, r), r, 255, -1)
        cv2.circle(mask, (r, h - r), r, 255, -1)
        cv2.circle(mask, (w - r, h - r), r, 255, -1)

        # Görüntü dışına taşan kartlarda çizimin tamamen kaybolmaması için kırp.
        gy1, gy2 = max(0, y1), min(img.shape[0], y2)
        gx1, gx2 = max(0, x1), min(img.shape[1], x2)
        if gy2 > gy1 and gx2 > gx1:
            kirpik_mask = mask[gy1 - y1:gy2 - y1, gx1 - x1:gx2 - x1]
            roi = img[gy1:gy2, gx1:gx2]
            overlay_color = np.full(roi.shape, renk, dtype=np.uint8)
            alpha_mask = (kirpik_mask / 255.0)[:, :, np.newaxis] * alfa
            img[gy1:gy2, gx1:gx2] = (
                roi * (1.0 - alpha_mask) + overlay_color * alpha_mask
            ).astype(np.uint8)

    c_renk = kenar_renk if kenar_renk is not None else renk
    if kalinlik > 0:
        cv2.line(img, (x1 + r, y1), (x2 - r, y1), c_renk, kalinlik, cv2.LINE_AA)
        cv2.line(img, (x1 + r, y2), (x2 - r, y2), c_renk, kalinlik, cv2.LINE_AA)
        cv2.line(img, (x1, y1 + r), (x1, y2 - r), c_renk, kalinlik, cv2.LINE_AA)
        cv2.line(img, (x2, y1 + r), (x2, y2 - r), c_renk, kalinlik, cv2.LINE_AA)
        cv2.ellipse(img, (x1 + r, y1 + r), (r, r), 180, 0, 90, c_renk, kalinlik, cv2.LINE_AA)
        cv2.ellipse(img, (x2 - r, y1 + r), (r, r), 270, 0, 90, c_renk, kalinlik, cv2.LINE_AA)
        cv2.ellipse(img, (x1 + r, y2 - r), (r, r), 90, 0, 90, c_renk, kalinlik, cv2.LINE_AA)
        cv2.ellipse(img, (x2 - r, y2 - r), (r, r), 0, 0, 90, c_renk, kalinlik, cv2.LINE_AA)


def gradient_bar(img, x, y, w, h, oran, renk, r=4):
    """Sleek yuvarlatılmış progress bar (gradyan dolgulu, parlak parlama çizgili)."""
    oran = max(0.0, min(1.0, float(oran)))
    yuvarlatilmis_dikdortgen(img, (x, y), (x + w, y + h), (38, 28, 24), kalinlik=1, r=r, dolgu=1, alfa=0.9, kenar_renk=(68, 52, 45))

    dolgu_w = int(w * oran)
    if dolgu_w <= 2 or h <= 2:
        return

    # Hedef bölgeyi görüntü sınırlarına kırp; taşan panellerde çizim kaybolmasın.
    y1 = max(0, y + 1)
    y2 = min(img.shape[0], y + h - 1)
    x1 = max(0, x + 1)
    x2 = min(img.shape[1], x + 1 + dolgu_w)
    if y2 <= y1 or x2 <= x1:
        return

    # Vektörel gradyan: piksel döngüsü yerine tek seferde numpy ile üretilir.
    genislik = x2 - x1
    t = np.linspace(0.65, 1.0, genislik, dtype=np.float32)
    bgr = np.asarray(renk, dtype=np.float32).reshape(1, 3)
    satir = np.clip(t.reshape(genislik, 1) * bgr, 0, 255).astype(np.uint8)
    img[y1:y2, x1:x2] = np.broadcast_to(
        satir.reshape(1, genislik, 3),
        (y2 - y1, genislik, 3),
    )

    if dolgu_w < w - 2:
        cv2.line(img, (x + 1 + dolgu_w, y + 1), (x + 1 + dolgu_w, y + h - 2), (255, 255, 255), 1, cv2.LINE_AA)


def panel_ciz(img, metin, x, y, w, h, baslik="", alfa=0.88, baslik_renk=(255, 245, 240), baslik_ikon=""):
    """Yarı-saydam cam kart paneli ve şık başlık şeritleri."""
    yuvarlatilmis_dikdortgen(
        img,
        (x, y),
        (x + w, y + h),
        (30, 20, 16),
        kalinlik=1,
        r=14,
        dolgu=1,
        alfa=alfa,
        kenar_renk=(92, 68, 55)
    )

    if baslik:
        yuvarlatilmis_dikdortgen(
            img,
            (x + 2, y + 2),
            (x + w - 2, y + 36),
            (52, 35, 28),
            kalinlik=0,
            r=12,
            dolgu=1,
            alfa=0.92
        )
        cv2.line(img, (x + 16, y + 36), (x + w - 16, y + 36), (110, 80, 65), 1, cv2.LINE_AA)
        full_baslik = f"{baslik_ikon}  {baslik}".strip()
        metin.yaz(full_baslik, (x + 14, y + 26), 0.52, baslik_renk, 2, emoji=True)


def yuz_cercevesi_ciz(img, x, y, w, h, renk, kalinlik=2, hazir=True):
    """Futuristik AI HUD köşe tespiti (L-braketler, köşe noktaları ve aura glow)."""
    kose_uzunluk = max(18, int(min(w, h) * 0.22))

    if hazir:
        overlay = img.copy()
        cv2.rectangle(overlay, (x, y), (x + w, y + h), renk, -1)
        cv2.addWeighted(overlay, 0.08, img, 0.92, 0, img)

    cv2.rectangle(img, (x, y), (x + w, y + h), (60, 45, 40), 1, cv2.LINE_AA)

    # 4 Köşe L-Braketi
    cv2.line(img, (x, y), (x + kose_uzunluk, y), renk, kalinlik + 1, cv2.LINE_AA)
    cv2.line(img, (x, y), (x, y + kose_uzunluk), renk, kalinlik + 1, cv2.LINE_AA)
    cv2.circle(img, (x, y), 3, renk, -1, cv2.LINE_AA)

    cv2.line(img, (x + w, y), (x + w - kose_uzunluk, y), renk, kalinlik + 1, cv2.LINE_AA)
    cv2.line(img, (x + w, y), (x + w, y + kose_uzunluk), renk, kalinlik + 1, cv2.LINE_AA)
    cv2.circle(img, (x + w, y), 3, renk, -1, cv2.LINE_AA)

    cv2.line(img, (x, y + h), (x + kose_uzunluk, y + h), renk, kalinlik + 1, cv2.LINE_AA)
    cv2.line(img, (x, y + h), (x, y + h - kose_uzunluk), renk, kalinlik + 1, cv2.LINE_AA)
    cv2.circle(img, (x, y + h), 3, renk, -1, cv2.LINE_AA)

    cv2.line(img, (x + w, y + h), (x + w - kose_uzunluk, y + h), renk, kalinlik + 1, cv2.LINE_AA)
    cv2.line(img, (x + w, y + h), (x + w, y + h - kose_uzunluk), renk, kalinlik + 1, cv2.LINE_AA)
    cv2.circle(img, (x + w, y + h), 3, renk, -1, cv2.LINE_AA)

    # Nişangah Kesişimi
    mx, my = x + w // 2, y + h // 2
    cv2.line(img, (mx - 6, my), (mx + 6, my), renk, 1, cv2.LINE_AA)
    cv2.line(img, (mx, my - 6), (mx, my + 6), renk, 1, cv2.LINE_AA)


def yuz_isaretlerini_ciz(img, yuz, renk):
    """YuNet yüz işaretlerini ve estetik bağlama çizgilerini göster."""
    if not yuz.noktalar:
        return

    noktalar = yuz.noktalar
    overlay = img.copy()

    if len(noktalar) >= 5:
        cv2.line(overlay, noktalar[0], noktalar[1], renk, 1, cv2.LINE_AA)
        cv2.line(overlay, noktalar[0], noktalar[2], renk, 1, cv2.LINE_AA)
        cv2.line(overlay, noktalar[1], noktalar[2], renk, 1, cv2.LINE_AA)
        cv2.line(overlay, noktalar[3], noktalar[4], renk, 1, cv2.LINE_AA)
        cv2.line(overlay, noktalar[2], noktalar[3], renk, 1, cv2.LINE_AA)
        cv2.line(overlay, noktalar[2], noktalar[4], renk, 1, cv2.LINE_AA)

    for nokta in noktalar:
        cv2.circle(overlay, nokta, 2, (255, 255, 255), -1, cv2.LINE_AA)
        cv2.circle(overlay, nokta, 5, renk, 1, cv2.LINE_AA)

    cv2.addWeighted(overlay, 0.45, img, 0.55, 0, img)


def yuz_duygu_karti_ciz(img, metin, yuz, duygu, yuzde):
    """Birincil yüzün tepesinde yüzen modern duygu rozeti."""
    emoji = DUYGU_EMOJI.get(duygu, "😐")
    duygu_tr = DUYGU_CEVIRISI.get(duygu, duygu).upper()
    renk = DUYGU_RENK.get(duygu, (200, 200, 200))
    metin_tam = f"{emoji}  {duygu_tr}  %{yuzde:.0f}"

    w_m, _ = metin.boyut(metin_tam, 0.60, 2, emoji=True)
    card_w = w_m + 24
    card_h = 34

    cx = yuz.x + (yuz.w - card_w) // 2
    cy = yuz.y - card_h - 10
    if cy < 55:
        cy = yuz.y + yuz.h + 10

    cx = max(10, min(img.shape[1] - card_w - 10, cx))

    yuvarlatilmis_dikdortgen(
        img,
        (cx, cy),
        (cx + card_w, cy + card_h),
        (34, 22, 18),
        kalinlik=2,
        r=10,
        dolgu=1,
        alfa=0.92,
        kenar_renk=renk
    )

    metin.yaz(metin_tam, (cx + 12, cy + 24), 0.60, (255, 250, 245), 2, emoji=True)


def kalite_etiketi_ciz(img, metin, yuz, kalite):
    """Birincil yüzün altına kısa ve okunabilir kalite durumu yerleştir."""
    renk = RENK_YESIL if kalite.uygun else RENK_AMBER
    durum = "HAZIR" if kalite.uygun else "İYİLEŞTİR"
    etiket = f"{durum}  •  Kalite %{kalite.toplam * 100:.0f}"
    yazi_w, _ = metin.boyut(etiket, 0.40, 1)

    card_w = yazi_w + 22
    card_h = 24
    x = max(8, min(img.shape[1] - card_w - 8, yuz.x + (yuz.w - card_w) // 2))
    y = min(img.shape[0] - 45, yuz.y + yuz.h + 10)

    yuvarlatilmis_dikdortgen(
        img,
        (x, y),
        (x + card_w, y + card_h),
        (30, 20, 16),
        kalinlik=1,
        r=8,
        dolgu=1,
        alfa=0.88,
        kenar_renk=renk
    )

    cv2.circle(img, (x + 10, y + 12), 4, renk, -1, cv2.LINE_AA)
    metin.yaz(etiket, (x + 20, y + 17), 0.40, (245, 230, 220), 1)


def gecmis_grafigi_ciz(img, metin, gecmis, x, y, w, h):
    """Son duygu geçmişinin mini zaman serisi grafiğini çiz."""
    panel_ciz(img, metin, x, y, w, h, "DUYGU ZAMAN SERİSİ (Son 100 Kare)", 0.90, baslik_ikon="📊")

    if len(gecmis.gecmis) < 2:
        metin.yaz(
            "Grafik için veri bekleniyor...",
            (x + 16, y + h // 2 + 10),
            0.45,
            (175, 155, 150),
        )
        return

    grafik_x = x + 35
    grafik_y = y + 46
    grafik_w = w - 48
    grafik_h = h - 65

    # Izgara Çizgileri
    for val, label in [(0.0, "0"), (0.5, "50"), (1.0, "100")]:
        gy = grafik_y + grafik_h - int(grafik_h * val)
        cv2.line(img, (grafik_x, gy), (grafik_x + grafik_w, gy), (70, 50, 40), 1, cv2.LINE_AA)
        metin.yaz(f"%{label}", (x + 8, gy + 4), 0.30, (155, 135, 130))

    kayitlar = list(gecmis.gecmis)
    n = len(kayitlar)
    maks_nokta = min(n, 100)
    adim = grafik_w / max(1, maks_nokta - 1)

    for duygu_adi in ["happy", "neutral", "surprise", "sad", "angry"]:
        renk = DUYGU_RENK[duygu_adi]
        noktalar = []

        for i, kayit in enumerate(kayitlar[-maks_nokta:]):
            px = int(grafik_x + i * adim)
            oran = kayit["olasiliklar"].get(duygu_adi, 0) / 100.0
            py = grafik_y + grafik_h - int(grafik_h * oran)
            noktalar.append((px, py))

        if len(noktalar) >= 2:
            for j in range(1, len(noktalar)):
                cv2.line(img, noktalar[j - 1], noktalar[j], renk, 2, cv2.LINE_AA)


def istatistik_paneli_ciz(img, metin, gecmis, x, y, w, h):
    """Oturum istatistiklerini gösteren sol kart paneli."""
    panel_ciz(img, metin, x, y, w, h, "OTURUM İSTATİSTİKLERİ", 0.88, baslik_ikon="📈")

    if gecmis.toplam == 0:
        metin.yaz("Veri toplanıyor...", (x + 16, y + 60), 0.45, (175, 155, 150))
        return

    yuzdeler = gecmis.yuzde_hesapla()
    sirali = sorted(yuzdeler.items(), key=lambda item: item[1], reverse=True)

    bar_y = y + 46
    bar_w = w - 140

    for duygu, yuzde in sirali:
        renk = DUYGU_RENK.get(duygu, (200, 200, 200))
        emoji = DUYGU_EMOJI.get(duygu, "😐")
        isim = DUYGU_CEVIRISI.get(duygu, duygu)

        metin.yaz(f"{emoji} {isim}", (x + 14, bar_y + 14), 0.42, renk, emoji=True)
        gradient_bar(img, x + 95, bar_y + 2, bar_w, 12, yuzde / 100.0, renk, r=4)
        metin.yaz(
            f"%{yuzde:.0f}",
            (x + w - 38, bar_y + 14),
            0.38,
            (230, 215, 210),
        )

        bar_y += 24


def ana_panel_ciz(
    img,
    metin,
    duygu,
    olasiliklar,
    analiz_fps,
    kalite,
    analiz_durumu,
    dedektor_adi,
    panel_y=58,
):
    """Sağ Canlı Analiz kart paneli."""
    _, w = img.shape[:2]
    panel_w = 310
    panel_x = w - panel_w - 14
    panel_h = 360

    panel_ciz(img, metin, panel_x, panel_y, panel_w, panel_h, "CANLI ANALİZ", 0.88, baslik_ikon="⚡")

    durum_renk = (
        RENK_YESIL
        if kalite is not None and kalite.uygun
        else RENK_AMBER
    )
    # Durum etiketi panel başlığının sağına, kart sınırını taşırmadan hizalanır.
    baslik_w, _ = metin.boyut("⚡  CANLI ANALİZ", 0.52, 2, emoji=True)
    durum_alani = panel_w - baslik_w - 46
    durum_metni, durum_w = metni_kisalt(
        metin,
        analiz_durumu.upper(),
        max(40, durum_alani),
        0.35,
        2,
    )
    durum_x = panel_x + panel_w - 14 - durum_w
    cv2.circle(img, (durum_x - 10, panel_y + 19), 4, durum_renk, -1, cv2.LINE_AA)
    metin.yaz(durum_metni, (durum_x, panel_y + 24), 0.35, durum_renk, 2)

    # Görüntü Kalitesi
    kalite_yuzde = kalite.toplam * 100.0 if kalite is not None else 0.0
    metin.yaz(
        "Görüntü Kalitesi",
        (panel_x + 16, panel_y + 58),
        0.40,
        (195, 175, 170),
    )
    metin.yaz(
        f"%{kalite_yuzde:.0f}",
        (panel_x + panel_w - 52, panel_y + 58),
        0.42,
        durum_renk,
        2,
    )
    gradient_bar(
        img,
        panel_x + 16,
        panel_y + 66,
        panel_w - 32,
        8,
        kalite_yuzde / 100.0,
        durum_renk,
        r=4
    )

    # Baskın Duygu Hero Card
    if duygu is None:
        yuvarlatilmis_dikdortgen(
            img,
            (panel_x + 14, panel_y + 86),
            (panel_x + panel_w - 14, panel_y + 175),
            (38, 26, 22),
            kalinlik=1,
            r=10,
            dolgu=1,
            alfa=0.8,
            kenar_renk=(80, 60, 50)
        )
        metin.yaz(
            "🔍 Analiz Bekleniyor",
            (panel_x + 24, panel_y + 122),
            0.55,
            (230, 215, 210),
            2,
            emoji=True
        )
        aciklama = kalite.mesaj if kalite is not None else "Kameraya bakın"
        metin.yaz(
            aciklama,
            (panel_x + 24, panel_y + 150),
            0.40,
            durum_renk,
        )
    else:
        renk = DUYGU_RENK.get(duygu, (200, 200, 200))
        emoji = DUYGU_EMOJI.get(duygu, "😐")
        duygu_tr = DUYGU_CEVIRISI.get(duygu, duygu)
        ana_yuzde = float(olasiliklar.get(duygu, 0.0))

        yuvarlatilmis_dikdortgen(
            img,
            (panel_x + 14, panel_y + 86),
            (panel_x + panel_w - 14, panel_y + 185),
            (42, 28, 22),
            kalinlik=1,
            r=10,
            dolgu=1,
            alfa=0.9,
            kenar_renk=renk
        )

        metin.yaz(
            f"{emoji}  {duygu_tr}",
            (panel_x + 24, panel_y + 125),
            0.78,
            renk,
            2,
            emoji=True
        )
        metin.yaz(
            "Model Güveni",
            (panel_x + 24, panel_y + 150),
            0.38,
            (195, 175, 170),
        )
        metin.yaz(
            f"%{ana_yuzde:.1f}",
            (panel_x + panel_w - 65, panel_y + 150),
            0.46,
            renk,
            2,
        )
        gradient_bar(
            img,
            panel_x + 24,
            panel_y + 158,
            panel_w - 48,
            10,
            ana_yuzde / 100.0,
            renk,
            r=5
        )

        # Runner-up Emotions
        sirali = [
            oge
            for oge in sorted(
                olasiliklar.items(),
                key=lambda item: item[1],
                reverse=True,
            )
            if oge[0] != duygu
        ][:3]
        bar_y = panel_y + 200
        for d, yuzde in sirali:
            d_renk = DUYGU_RENK.get(d, (150, 150, 150))
            d_emoji = DUYGU_EMOJI.get(d, "")
            d_isim = DUYGU_CEVIRISI.get(d, d)
            metin.yaz(f"{d_emoji} {d_isim}", (panel_x + 16, bar_y + 13), 0.38, d_renk, emoji=True)
            gradient_bar(
                img,
                panel_x + 105,
                bar_y + 2,
                panel_w - 165,
                8,
                float(yuzde) / 100.0,
                d_renk,
                r=4
            )
            metin.yaz(
                f"%{float(yuzde):.0f}",
                (panel_x + panel_w - 48, bar_y + 13),
                0.35,
                (215, 200, 195),
            )
            bar_y += 26

    cv2.line(
        img,
        (panel_x + 16, panel_y + panel_h - 36),
        (panel_x + panel_w - 16, panel_y + panel_h - 36),
        (92, 68, 55),
        1,
        cv2.LINE_AA,
    )
    metin.yaz(
        f"🧠 {dedektor_adi} • DeepFace  |  {analiz_fps:.1f} op/s",
        (panel_x + 16, panel_y + panel_h - 13),
        0.35,
        (180, 155, 145),
        emoji=True
    )


def ust_bilgi_cubugu(img, metin, fps, ayna_modu, gecmis_goster, latency_ms=0):
    """Üst bilgi çubuğu (Modern Glass Header)."""
    h, w = img.shape[:2]

    yuvarlatilmis_dikdortgen(img, (0, 0), (w, 48), (26, 17, 14), kalinlik=0, r=0, dolgu=1, alfa=0.92)
    cv2.line(img, (0, 48), (w, 48), (92, 68, 55), 1, cv2.LINE_AA)

    # Başlık genişliği ölçülerek CANLI göstergesi hemen sağına yerleştirilir;
    # sabit koordinat kullanmak farklı font ölçeklerinde çakışmaya yol açıyordu.
    baslik = "🎭 AI DUYGU ANALİZİ"
    metin.yaz(baslik, (14, 32), 0.65, RENK_ALTIN, 2, emoji=True)
    baslik_w, _ = metin.boyut(baslik, 0.65, 2, emoji=True)

    canli_x = 14 + baslik_w + 22
    cv2.circle(img, (canli_x, 24), 5, RENK_YESIL, -1, cv2.LINE_AA)
    cv2.circle(img, (canli_x, 24), 9, RENK_YESIL, 1, cv2.LINE_AA)
    metin.yaz("CANLI", (canli_x + 15, 30), 0.42, RENK_YESIL, 2)

    curr_x = w - 15

    saat = datetime.now().strftime("%H:%M:%S")
    w_saat, _ = metin.boyut(f"🕒 {saat}", 0.45, 1, emoji=True)
    curr_x -= (w_saat + 15)
    metin.yaz(f"🕒 {saat}", (curr_x, 30), 0.45, (210, 195, 190), 1, emoji=True)

    if gecmis_goster:
        w_g, _ = metin.boyut("📊 GEÇMİŞ", 0.38, 2, emoji=True)
        curr_x -= (w_g + 20)
        yuvarlatilmis_dikdortgen(img, (curr_x - 6, 12), (curr_x + w_g + 6, 36), (70, 30, 40), kalinlik=1, r=6, dolgu=1, alfa=0.9, kenar_renk=RENK_MOR)
        metin.yaz("📊 GEÇMİŞ", (curr_x, 28), 0.38, (255, 140, 220), 2, emoji=True)

    if ayna_modu:
        w_a, _ = metin.boyut("🪞 AYNA", 0.38, 2, emoji=True)
        curr_x -= (w_a + 20)
        yuvarlatilmis_dikdortgen(img, (curr_x - 6, 12), (curr_x + w_a + 6, 36), (20, 40, 50), kalinlik=1, r=6, dolgu=1, alfa=0.9, kenar_renk=(40, 190, 255))
        metin.yaz("🪞 AYNA", (curr_x, 28), 0.38, (80, 210, 255), 2, emoji=True)

    if latency_ms > 0:
        ms_str = f"⏱️ {latency_ms:.0f}ms"
        w_ms, _ = metin.boyut(ms_str, 0.42, 1, emoji=True)
        curr_x -= (w_ms + 20)
        metin.yaz(ms_str, (curr_x, 30), 0.42, (200, 180, 170), 1, emoji=True)

    fps_renk = RENK_YESIL if fps >= 24 else ((50, 210, 255) if fps >= 15 else RENK_KIRMIZI)
    fps_str = f"⚡ {fps:.0f} FPS"
    w_fps, _ = metin.boyut(fps_str, 0.44, 2, emoji=True)
    curr_x -= (w_fps + 20)
    yuvarlatilmis_dikdortgen(img, (curr_x - 8, 12), (curr_x + w_fps + 8, 36), (28, 32, 20), kalinlik=1, r=6, dolgu=1, alfa=0.9, kenar_renk=fps_renk)
    metin.yaz(fps_str, (curr_x, 29), 0.44, fps_renk, 2, emoji=True)


def alt_bilgi_cubugu(img, metin):
    """Alt kısayol kontrol çubuğu (Keycap tasarımı)."""
    h, w = img.shape[:2]

    yuvarlatilmis_dikdortgen(img, (0, h - 38), (w, h), (26, 17, 14), kalinlik=0, r=0, dolgu=1, alfa=0.92)
    cv2.line(img, (0, h - 38), (w, h - 38), (92, 68, 55), 1, cv2.LINE_AA)

    kisayollar = [
        ("Q", "Çıkış"),
        ("S", "Fotoğraf Kaydet"),
        ("M", "Ayna Modu"),
        ("H", "Duygu Geçmişi"),
        ("R", "Sıfırla"),
    ]

    start_x = 16
    for tus, aciklama in kisayollar:
        w_tus, _ = metin.boyut(tus, 0.38, 2)
        w_acik, _ = metin.boyut(aciklama, 0.38, 1)

        box_w = max(20, w_tus + 10)
        yuvarlatilmis_dikdortgen(img, (start_x, h - 30), (start_x + box_w, h - 10), (58, 40, 32), kalinlik=1, r=5, dolgu=1, alfa=0.9, kenar_renk=(130, 98, 80))
        metin.yaz(tus, (start_x + (box_w - w_tus) // 2, h - 15), 0.38, RENK_ALTIN, 2)
        metin.yaz(aciklama, (start_x + box_w + 6, h - 15), 0.38, (205, 185, 180), 1)

        start_x += box_w + w_acik + 28


def ekran_goruntusu_kaydet(frame):
    """Ekran görüntüsünü çalışma dizininden bağımsız olarak proje klasörüne kaydet."""
    EKRAN_GORUNTUSU_KLASORU.mkdir(parents=True, exist_ok=True)
    yol = EKRAN_GORUNTUSU_KLASORU / f"duygu_analiz_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"

    try:
        # imencode + yazma, Unicode içeren yollarda imwrite'ın sessiz hatasını önler.
        basarili, tampon = cv2.imencode(".png", frame)
        if not basarili:
            raise OSError("PNG kodlaması başarısız")
        yol.write_bytes(tampon.tobytes())
    except (OSError, cv2.error) as hata:
        print(f"[HATA] Ekran görüntüsü kaydedilemedi: {guvenli_konsol_metni(hata)}")
        return None

    print(f"[KAYIT] Ekran görüntüsü kaydedildi: {yol}")
    return str(yol)


def hosgeldin_ekrani(img, metin, yukleme_adimi="Yapay zekâ modelleri hazırlanıyor...", durumlar=()):
    """Ultra-modern AI Yükleme ve Karşılama Ekranı."""
    h, w = img.shape[:2]

    img[:] = (28, 18, 15)

    grid_step = 40
    for gx in range(0, w, grid_step):
        cv2.line(img, (gx, 0), (gx, h), (38, 26, 22), 1, cv2.LINE_AA)
    for gy in range(0, h, grid_step):
        cv2.line(img, (0, gy), (w, gy), (38, 26, 22), 1, cv2.LINE_AA)

    card_w, card_h = 560, 348
    cx, cy = (w - card_w) // 2, (h - card_h) // 2
    yuvarlatilmis_dikdortgen(
        img,
        (cx, cy),
        (cx + card_w, cy + card_h),
        (40, 25, 20),
        kalinlik=2,
        r=16,
        dolgu=1,
        alfa=0.94,
        kenar_renk=RENK_CAMGOBEGI
    )

    baslik = "🎭 GERÇEK ZAMANLI DUYGU ANALİZİ"
    w_b, _ = metin.boyut(baslik, 0.9, 3, emoji=True)
    metin.yaz(baslik, (cx + (card_w - w_b) // 2, cy + 60), 0.9, RENK_ALTIN, 3, emoji=True)

    alt = "DeepFace + YuNet + MediaPipe Yapay Zekâ Motoru"
    w_a, _ = metin.boyut(alt, 0.45, 1)
    metin.yaz(alt, (cx + (card_w - w_a) // 2, cy + 95), 0.45, (205, 180, 170), 1)

    cv2.line(img, (cx + 40, cy + 115), (cx + card_w - 40, cy + 115), (105, 75, 60), 1, cv2.LINE_AA)

    aci = int(time.time() * 250) % 360
    sp_x, sp_y = w // 2, cy + 180
    cv2.ellipse(img, (sp_x, sp_y), (32, 32), 0, aci, aci + 240, (30, 220, 255), 3, cv2.LINE_AA)
    cv2.ellipse(img, (sp_x, sp_y), (22, 22), 0, -aci * 2, -aci * 2 + 180, (200, 120, 255), 2, cv2.LINE_AA)
    cv2.circle(img, (sp_x, sp_y), 4, RENK_YESIL, -1, cv2.LINE_AA)

    w_y, _ = metin.boyut(yukleme_adimi, 0.50, 1)
    metin.yaz(yukleme_adimi, (cx + (card_w - w_y) // 2, cy + 240), 0.50, (245, 230, 220), 1)

    # Alt adım listesi: her bileşenin hazır olup olmadığını canlı göster.
    durum_y = cy + 270
    for etiket, tamam in durumlar:
        isaret = "✅" if tamam else "⏳"
        satir = f"{isaret}  {etiket}"
        w_s, _ = metin.boyut(satir, 0.40, 1, emoji=True)
        metin.yaz(
            satir,
            (cx + (card_w - w_s) // 2, durum_y),
            0.40,
            (150, 225, 160) if tamam else (185, 160, 150),
            1,
            emoji=True,
        )
        durum_y += 24

    if not durumlar:
        ipucu = "⚡ YuNet Yüz Tespiti • MediaPipe İfade Doğrulama"
        w_i, _ = metin.boyut(ipucu, 0.40, 1)
        metin.yaz(ipucu, (cx + (card_w - w_i) // 2, cy + 280), 0.40, (165, 140, 130), 1)


def metni_kisalt(metin_katman, yazi, maks_genislik, olcek, kalinlik=1, emoji=False):
    """Metni verilen piksel genişliğine sığdır; taşarsa sonuna '…' ekle."""
    yazi = str(yazi)
    genislik, _ = metin_katman.boyut(yazi, olcek, kalinlik, emoji)
    if genislik <= maks_genislik:
        return yazi, genislik

    while yazi and genislik > maks_genislik:
        yazi = yazi[:-1]
        genislik, _ = metin_katman.boyut(f"{yazi}…", olcek, kalinlik, emoji)

    return f"{yazi}…", genislik


def metni_bol(metin_katman, yazi, maks_genislik, olcek, kalinlik=1):
    """Uzun mesajları panel genişliğine göre satırlara böl."""
    kelimeler = str(yazi).split()
    if not kelimeler:
        return [""]

    satirlar = []
    aktif = kelimeler[0]
    for kelime in kelimeler[1:]:
        aday = f"{aktif} {kelime}"
        if metin_katman.boyut(aday, olcek, kalinlik)[0] <= maks_genislik:
            aktif = aday
        else:
            satirlar.append(aktif)
            aktif = kelime
    satirlar.append(aktif)
    return satirlar


def hata_ekrani(img, metin, baslik, mesaj, ipuclari=(), alt_bilgi="Çıkmak için Q veya ESC"):
    """Kritik hatayı, nedenleri ve çözüm adımlarıyla birlikte pencere içinde göster."""
    h, w = img.shape[:2]
    img[:] = (28, 18, 15)

    grid_step = 40
    for gx in range(0, w, grid_step):
        cv2.line(img, (gx, 0), (gx, h), (38, 26, 22), 1, cv2.LINE_AA)
    for gy in range(0, h, grid_step):
        cv2.line(img, (0, gy), (w, gy), (38, 26, 22), 1, cv2.LINE_AA)

    card_w = min(680, w - 60)
    ic_genislik = card_w - 60
    mesaj_satirlari = metni_bol(metin, mesaj, ic_genislik, 0.46)
    ipucu_listesi = [ip for ip in ipuclari if ip]

    card_h = 172 + 26 * len(mesaj_satirlari) + 26 * len(ipucu_listesi)
    card_h = min(card_h, h - 40)
    cx, cy = (w - card_w) // 2, (h - card_h) // 2

    yuvarlatilmis_dikdortgen(
        img,
        (cx, cy),
        (cx + card_w, cy + card_h),
        (30, 20, 25),
        kalinlik=2,
        r=14,
        dolgu=1,
        alfa=0.94,
        kenar_renk=RENK_KIRMIZI,
    )

    imza = f"⚠️  {baslik}"
    w_b, _ = metin.boyut(imza, 0.72, 2, emoji=True)
    metin.yaz(imza, (cx + (card_w - w_b) // 2, cy + 52), 0.72, (90, 110, 255), 2, emoji=True)
    cv2.line(img, (cx + 30, cy + 68), (cx + card_w - 30, cy + 68), (90, 60, 70), 1, cv2.LINE_AA)

    y = cy + 100
    for satir in mesaj_satirlari:
        metin.yaz(satir, (cx + 30, y), 0.46, (235, 220, 215), 1)
        y += 26

    if ipucu_listesi:
        y += 8
        metin.yaz("Çözüm önerileri:", (cx + 30, y), 0.44, (90, 200, 255), 2)
        y += 26
        for ipucu in ipucu_listesi:
            cv2.circle(img, (cx + 36, y - 5), 3, RENK_YESIL, -1, cv2.LINE_AA)
            metin.yaz(ipucu, (cx + 48, y), 0.40, (210, 190, 180), 1)
            y += 26

    w_c, _ = metin.boyut(alt_bilgi, 0.42, 1)
    metin.yaz(
        alt_bilgi,
        (cx + (card_w - w_c) // 2, cy + card_h - 22),
        0.42,
        (175, 155, 150),
        1,
    )


def uyari_seridi_ciz(img, metin, mesaj):
    """Uygulama çalışmaya devam ederken üstte kalıcı uyarı şeridi göster."""
    w = img.shape[1]
    yuvarlatilmis_dikdortgen(
        img,
        (0, 48),
        (w, 78),
        (18, 34, 48),
        kalinlik=0,
        r=0,
        dolgu=1,
        alfa=0.92,
    )
    cv2.line(img, (0, 78), (w, 78), (60, 170, 255), 1, cv2.LINE_AA)
    metin.yaz(f"⚠️  {mesaj}", (16, 69), 0.42, (110, 200, 255), 2, emoji=True)


def kullanilabilir_backendler():
    """Platforma uygun yakalama backend'lerini öncelik sırasıyla ver."""
    backendler = []
    if sys.platform == "win32":
        backendler.append(("DirectShow", cv2.CAP_DSHOW))
        backendler.append(("Media Foundation", cv2.CAP_MSMF))
    backendler.append(("Varsayilan", cv2.CAP_ANY))
    return backendler


def kamera_ac(cihaz_no=0, genislik=KAMERA_GENISLIK, yukseklik=KAMERA_YUKSEKLIK, sessiz=False):
    """Belirtilen indeksten başlayarak kamerayı açmayı dene; bulunamazsa None."""
    for idx in range(cihaz_no, cihaz_no + KAMERA_TARAMA_DERINLIGI):
        for backend_adi, backend in kullanilabilir_backendler():
            if not sessiz:
                print(f"[...] Kamera deneniyor: İndeks {idx}, Backend: {backend_adi}")

            try:
                kamera = cv2.VideoCapture(idx, backend)
            except cv2.error:
                continue

            if not kamera.isOpened():
                kamera.release()
                continue

            # Çözünürlük ilk okumadan önce istenirse sürücü doğru formatı seçer.
            for ozellik, deger in (
                (cv2.CAP_PROP_FRAME_WIDTH, genislik),
                (cv2.CAP_PROP_FRAME_HEIGHT, yukseklik),
                (cv2.CAP_PROP_FPS, KAMERA_FPS),
            ):
                try:
                    kamera.set(ozellik, deger)
                except cv2.error:
                    pass

            frame = None
            ret = False
            for _ in range(KAMERA_ISINMA_DENEMESI):
                try:
                    ret, frame = kamera.read()
                except cv2.error:
                    ret, frame = False, None
                if ret and frame is not None and frame.size > 0:
                    break
                time.sleep(0.05)

            if ret and frame is not None and frame.size > 0:
                try:
                    etkin_backend = kamera.getBackendName()
                except cv2.error:
                    etkin_backend = backend_adi
                if not sessiz:
                    print(
                        f"[OK] Kamera bağlandı! İndeks: {idx}, Backend: {etkin_backend}, "
                        f"Çözünürlük: {frame.shape[1]}x{frame.shape[0]}"
                    )
                return kamera, idx, etkin_backend

            kamera.release()

    return None, -1, ""


def kameralari_tara(derinlik=6):
    """Tanılama amaçlı: hangi indekslerin görüntü verdiğini konsola yaz."""
    print("=" * 55)
    print("  KAMERA TARAMASI")
    print("=" * 55)
    bulunan = 0
    for idx in range(derinlik):
        for backend_adi, backend in kullanilabilir_backendler():
            try:
                kamera = cv2.VideoCapture(idx, backend)
                acik = kamera.isOpened()
                ret = False
                if acik:
                    ret, frame = kamera.read()
                    ret = bool(ret and frame is not None and frame.size > 0)
                kamera.release()
            except cv2.error:
                acik, ret = False, False

            durum = "GÖRÜNTÜ VAR" if ret else ("açıldı ama görüntü yok" if acik else "yok")
            print(f"  İndeks {idx:<2} | {backend_adi:<18} | {durum}")
            if ret:
                bulunan += 1

    print("-" * 55)
    if bulunan:
        print(f"[OK] {bulunan} çalışan kamera/backend kombinasyonu bulundu.")
    else:
        print("[HATA] Hiçbir kamera görüntü vermedi.")
        for satir in KAMERA_COZUM_ONERILERI:
            print(f"  • {satir}")
    return 0 if bulunan else 1


KAMERA_COZUM_ONERILERI = (
    "Kamerayı kullanan diğer uygulamaları kapatın (Zoom, Teams, Discord, tarayıcı).",
    "Ayarlar > Gizlilik ve güvenlik > Kamera: masaüstü uygulamalarına erişimi açın.",
    "USB kamerayı çıkarıp yeniden takın veya farklı bir porta bağlayın.",
    "Farklı bir indeks deneyin: python duygu_analiz.py --kamera 1",
    "Kamerasız test için: python duygu_analiz.py --kaynak video.mp4",
)


class GoruntuKaynagi:
    """Kamerayı/dosyayı arka planda açar, okur ve kopmalarda yeniden bağlanır.

    Arayüz döngüsü hiçbir zaman kamera açılışını beklemez; bu sayede pencere
    kamera yokken bile anında görünür ve tanılama ekranı gösterilebilir.
    """

    DURUM_ACILIYOR = "aciliyor"
    DURUM_HAZIR = "hazir"
    DURUM_HATA = "hata"

    def __init__(self, cihaz_no=0, dosya_yolu=None, genislik=KAMERA_GENISLIK, yukseklik=KAMERA_YUKSEKLIK):
        self.cihaz_no = int(cihaz_no)
        self.dosya_yolu = dosya_yolu
        self.genislik = int(genislik)
        self.yukseklik = int(yukseklik)

        self.durum = self.DURUM_ACILIYOR
        self.mesaj = "Kamera açılıyor..."
        self.kaynak_adi = ""

        self._frame: np.ndarray | None = None
        self._frame_id = 0
        self._lock = threading.Lock()
        self._calisiyor = True
        self._yeniden_dene = threading.Event()
        self._thread: threading.Thread | None = None

    # ── Genel API ────────────────────────────────────────────
    def baslat(self):
        self._thread = threading.Thread(target=self._dongu, daemon=True, name="kamera")
        self._thread.start()

    def kare_al(self):
        """Son kareyi ve kare kimliğini kopyalayarak döndür (non-blocking)."""
        with self._lock:
            if self._frame is None:
                return None, self._frame_id
            return self._frame.copy(), self._frame_id

    def yeniden_baglan(self):
        self._yeniden_dene.set()

    def kapat(self):
        self._calisiyor = False
        self._yeniden_dene.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)

    # ── İç işleyiş ───────────────────────────────────────────
    def _kaynak_ac(self):
        if self.dosya_yolu is not None:
            yol = Path(self.dosya_yolu)
            if not yol.exists():
                self.mesaj = f"Dosya bulunamadı: {yol.name}"
                return None
            kamera = cv2.VideoCapture(str(yol))
            if not kamera.isOpened():
                kamera.release()
                self.mesaj = f"Dosya açılamadı: {yol.name}"
                return None
            self.kaynak_adi = f"Dosya • {yol.name}"
            return kamera

        kamera, idx, backend = kamera_ac(
            self.cihaz_no,
            self.genislik,
            self.yukseklik,
            sessiz=self.durum == self.DURUM_HATA,
        )
        if kamera is None:
            self.mesaj = (
                f"Kamera bulunamadı (indeks {self.cihaz_no}"
                f"-{self.cihaz_no + KAMERA_TARAMA_DERINLIGI - 1} denendi)"
            )
            return None

        self.kaynak_adi = f"Kamera {idx} • {backend}"
        return kamera

    def _dongu(self):
        while self._calisiyor:
            kamera = self._kaynak_ac()

            if kamera is None:
                self.durum = self.DURUM_HATA
                # Kullanıcı kamerayı taktığında kendiliğinden toparlansın.
                self._yeniden_dene.wait(timeout=KAMERA_YENIDEN_DENEME_SANIYE)
                self._yeniden_dene.clear()
                continue

            self.durum = self.DURUM_HAZIR
            self.mesaj = self.kaynak_adi
            self._oku(kamera)
            kamera.release()

            if self._calisiyor:
                self.durum = self.DURUM_ACILIYOR
                self.mesaj = "Bağlantı koptu, yeniden bağlanılıyor..."
                with self._lock:
                    self._frame = None

    def _oku(self, kamera):
        hata_sayaci = 0
        dosya_modu = self.dosya_yolu is not None

        while self._calisiyor and not self._yeniden_dene.is_set():
            try:
                ret, frame = kamera.read()
            except cv2.error:
                ret, frame = False, None

            if not ret or frame is None or frame.size == 0:
                if dosya_modu:
                    # Video dosyası bittiyse başa sar.
                    kamera.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    ret, frame = kamera.read()
                    if ret and frame is not None and frame.size > 0:
                        hata_sayaci = 0
                        self._yaz(frame)
                        continue
                hata_sayaci += 1
                if hata_sayaci == 1:
                    print("[UYARI] Görüntü alınamadı; yeniden deneniyor...")
                if hata_sayaci >= MAKS_ARDISIK_FRAME_HATASI:
                    print("[HATA] Kaynaktan art arda görüntü alınamadı.")
                    return
                time.sleep(0.03)
                continue

            hata_sayaci = 0
            self._yaz(frame)

            if dosya_modu:
                time.sleep(1.0 / KAMERA_FPS)

        self._yeniden_dene.clear()

    def _yaz(self, frame):
        with self._lock:
            self._frame = frame
            self._frame_id += 1


def tuvale_yerlestir(frame, hedef_w=TUVAL_GENISLIK, hedef_h=TUVAL_YUKSEKLIK):
    """Kareyi en-boy oranını koruyarak sabit arayüz tuvaline yerleştir."""
    h, w = frame.shape[:2]
    if (w, h) == (hedef_w, hedef_h):
        return frame.copy()

    olcek = min(hedef_w / max(w, 1), hedef_h / max(h, 1))
    yeni_w = max(1, round(w * olcek))
    yeni_h = max(1, round(h * olcek))
    kucuk = cv2.resize(
        frame,
        (yeni_w, yeni_h),
        interpolation=cv2.INTER_AREA if olcek < 1.0 else cv2.INTER_LINEAR,
    )

    tuval = np.full((hedef_h, hedef_w, 3), TUVAL_ARKA_PLAN, dtype=np.uint8)
    x = (hedef_w - yeni_w) // 2
    y = (hedef_h - yeni_h) // 2
    tuval[y:y + yeni_h, x:x + yeni_w] = kucuk
    return tuval


def bos_tuval():
    return np.full((TUVAL_YUKSEKLIK, TUVAL_GENISLIK, 3), TUVAL_ARKA_PLAN, dtype=np.uint8)


def pencere_acik_mi(pencere_adi):
    """Kullanıcı pencerenin X düğmesine bastığında arka plan döngüsünü durdur."""
    try:
        return cv2.getWindowProperty(pencere_adi, cv2.WND_PROP_VISIBLE) >= 1
    except cv2.error:
        return False


def pencere_basligini_ayarla(pencere_anahtari, gorunen_baslik):
    """OpenCV'nin Windows başlığındaki UTF-8 bozulmasını Win32 Unicode API ile düzelt."""
    if sys.platform != "win32":
        return

    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowW.restype = wintypes.HWND
        user32.SetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
        user32.SetWindowTextW.restype = wintypes.BOOL

        for _ in range(10):
            pencere = user32.FindWindowW(None, pencere_anahtari)
            if pencere:
                user32.SetWindowTextW(pencere, gorunen_baslik)
                return
            cv2.waitKey(1)
            time.sleep(0.01)
    except Exception:
        pass


def pencereyi_one_getir(pencere_anahtari):
    """Pencereyi Windows'ta en öne getir ve odağı sağla."""
    if sys.platform != "win32":
        return

    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowW.restype = wintypes.HWND
        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]

        for _ in range(10):
            pencere = user32.FindWindowW(None, pencere_anahtari)
            if pencere:
                user32.ShowWindow(pencere, 9)  # SW_RESTORE / SW_NORMAL
                user32.SetForegroundWindow(pencere)
                return
            cv2.waitKey(1)
            time.sleep(0.01)
    except Exception:
        pass


def pencere_ac():
    """Pencereyi hemen oluştur ve GUI desteğini doğrula.

    Kamera veya model yüklemesinden ÖNCE çağrılır; böylece uygulama açılır
    açılmaz bir arayüz görünür, uzun süren işlemler arka planda ilerler.
    """
    try:
        cv2.namedWindow(PENCERE_ANAHTARI, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(PENCERE_ANAHTARI, TUVAL_GENISLIK, TUVAL_YUKSEKLIK)

        acilis = bos_tuval()
        metin = TurkceMetinKatmani(acilis)
        hosgeldin_ekrani(acilis, metin, "Uygulama başlatılıyor...")
        metin.uygula()
        cv2.imshow(PENCERE_ANAHTARI, acilis)
        cv2.waitKey(1)
    except cv2.error as hata:
        print("[HATA] OpenCV penceresi açılamadı.")
        print(f"       Ayrıntı: {guvenli_konsol_metni(hata)}")
        print()
        print("  Bu genellikle GUI desteği olmayan bir OpenCV kurulumundan kaynaklanır.")
        print("  Çözüm:")
        print("    pip uninstall -y opencv-python-headless")
        print("    pip install opencv-contrib-python")
        return False

    pencere_basligini_ayarla(PENCERE_ANAHTARI, PENCERE_BASLIGI)
    pencereyi_one_getir(PENCERE_ANAHTARI)
    return True


def ekrana_bas(gosterim):
    """Kareyi pencereye bas; pencere yok edilmişse False döndür."""
    try:
        cv2.imshow(PENCERE_ANAHTARI, gosterim)
        return True
    except cv2.error:
        return False


def yukleme_durumlari(kaynak, motor):
    """Karşılama ekranında gösterilecek bileşen hazırlık listesi."""
    return (
        (
            f"Görüntü kaynağı: {kaynak.kaynak_adi}"
            if kaynak.durum == GoruntuKaynagi.DURUM_HAZIR
            else "Görüntü kaynağı bağlanıyor",
            kaynak.durum == GoruntuKaynagi.DURUM_HAZIR,
        ),
        (
            "DeepFace duygu modeli"
            + ("" if motor.kullanilabilir else " yükleniyor"),
            motor.hazir.is_set(),
        ),
    )


def argumanlari_ayristir(argv):
    ayristirici = argparse.ArgumentParser(
        prog="duygu_analiz.py",
        description="Gerçek zamanlı yüz duygu analizi (DeepFace + YuNet + MediaPipe)",
    )
    ayristirici.add_argument(
        "--kamera",
        type=int,
        default=0,
        metavar="INDEKS",
        help="Kullanılacak kamera indeksi (varsayılan: 0)",
    )
    ayristirici.add_argument(
        "--kaynak",
        default=None,
        metavar="YOL",
        help="Kamera yerine kullanılacak video dosyası",
    )
    ayristirici.add_argument(
        "--genislik",
        type=int,
        default=KAMERA_GENISLIK,
        help=f"İstenen kamera genişliği (varsayılan: {KAMERA_GENISLIK})",
    )
    ayristirici.add_argument(
        "--yukseklik",
        type=int,
        default=KAMERA_YUKSEKLIK,
        help=f"İstenen kamera yüksekliği (varsayılan: {KAMERA_YUKSEKLIK})",
    )
    ayristirici.add_argument(
        "--ayna-kapali",
        action="store_true",
        help="Ayna modunu kapalı başlat",
    )
    ayristirici.add_argument(
        "--kamera-tara",
        action="store_true",
        help="Kullanılabilir kameraları listeleyip çık (tanılama)",
    )
    return ayristirici.parse_args(argv)


def oturum_ozeti_yaz(gecmis):
    if gecmis.toplam == 0:
        return

    print()
    print("=" * 45)
    print("  OTURUM ÖZETİ")
    print("=" * 45)
    yuzdeler = gecmis.yuzde_hesapla()
    for duygu, yuzde in sorted(yuzdeler.items(), key=lambda oge: oge[1], reverse=True):
        isim = DUYGU_CEVIRISI.get(duygu, duygu)
        dolu = int(yuzde / 5)
        bar = "█" * dolu + "░" * (20 - dolu)
        print(f"  {isim:10s} {bar} %{yuzde:.1f}")
    baskin = gecmis.baskin_duygu()
    print(f"\n  Baskın duygu: {DUYGU_CEVIRISI.get(baskin, baskin)}")
    print(f"  Toplam analiz: {gecmis.toplam}")
    print("=" * 45)


def main(argv=None):
    args = argumanlari_ayristir(argv)

    print("=" * 55)
    print("  DUYGU ANALİZİ - Gerçek Zamanlı Yüz Duygu Tespiti")
    print("=" * 55)
    print()

    if args.kamera_tara:
        return kameralari_tara()

    # ── 1) Önce arayüz: pencere her koşulda açılır ─────────
    if not pencere_ac():
        return 3

    # ── 2) Ağır işler arka planda, paralel olarak başlar ───
    kaynak = GoruntuKaynagi(
        cihaz_no=args.kamera,
        dosya_yolu=args.kaynak,
        genislik=args.genislik,
        yukseklik=args.yukseklik,
    )
    kaynak.baslat()

    motor = DuyguAnalizMotoru()
    motor.arka_planda_yukle()

    gecmis = DuyguGecmisi()
    duygu_filtresi = DuyguFiltresi()
    yuz_dedektoru = YuzDedektoru()
    yuz_takipci = YuzTakipci()
    toast = ToastBildirimi()
    print(f"[OK] Yüz tespit motoru: {yuz_dedektoru.backend_adi}")

    # ── Durum değişkenleri ────────────────────────────────
    ayna_modu = not args.ayna_kapali
    gecmis_goster = False
    mevcut_duygu: str | None = None
    mevcut_olasiliklar: dict[str, float] = {}
    mevcut_kalite: YuzKalitesi | None = None
    yuzler: list[YuzTespiti] = []
    analiz_durumu = "Başlatılıyor"
    temiz_tuval = bos_tuval()
    son_kare_id = -1
    fps = 0.0
    analiz_fps = 0.0
    fps_frame_sayaci = 0
    son_fps_zamani = time.time()
    son_analiz_zamani = 0.0
    son_sonuc_sirasi = 0
    analiz_araligi = 0.25
    son_yuz_zamani = time.time()
    son_guvenilir_analiz_zamani = 0.0
    model_hatasi_bildirildi = False
    cikis_kodu = 0

    print()
    print("Kontroller:")
    print("  Q / ESC : Çıkış")
    print("  S       : Ekran görüntüsü kaydet")
    print("  M       : Ayna modunu aç/kapat")
    print("  H       : Geçmiş grafiğini göster/gizle")
    print("  R       : İstatistikleri sıfırla (hata ekranında: yeniden bağlan)")
    print()

    try:
        while True:
            simdi = time.time()
            frame, kare_id = kaynak.kare_al()

            if frame is None:
                ekran_modu = (
                    "hata"
                    if kaynak.durum == GoruntuKaynagi.DURUM_HATA
                    else "acilis"
                )
            elif not motor.hazir.is_set():
                ekran_modu = "yukleme"
            else:
                ekran_modu = "analiz"

            # ── Kamera/model hazır değilken bilgilendirme ekranları ──
            if ekran_modu in ("hata", "acilis", "yukleme"):
                if frame is None:
                    gosterim = bos_tuval()
                else:
                    gosterim = tuvale_yerlestir(frame)
                    if ayna_modu:
                        gosterim = cv2.flip(gosterim, 1)

                metin = TurkceMetinKatmani(gosterim)

                if ekran_modu == "hata":
                    hata_ekrani(
                        gosterim,
                        metin,
                        "GÖRÜNTÜ KAYNAĞI AÇILAMADI",
                        kaynak.mesaj,
                        KAMERA_COZUM_ONERILERI,
                        "R: yeniden dene   •   Q / ESC: çıkış   "
                        "(kamera takıldığında otomatik bağlanır)",
                    )
                else:
                    katman = np.zeros_like(gosterim)
                    katman_metni = TurkceMetinKatmani(katman)
                    hosgeldin_ekrani(
                        katman,
                        katman_metni,
                        kaynak.mesaj
                        if ekran_modu == "acilis"
                        else "Yapay zekâ modelleri yükleniyor...",
                        durumlar=yukleme_durumlari(kaynak, motor),
                    )
                    katman_metni.uygula()
                    cv2.addWeighted(gosterim, 0.25, katman, 0.75, 0, gosterim)

                metin.uygula()
                if not ekrana_bas(gosterim):
                    break

                tus = cv2.waitKey(20) & 0xFF
                if tus in (ord("q"), 27):
                    break
                if tus == ord("r"):
                    kaynak.yeniden_baglan()
                    print("[BİLGİ] Görüntü kaynağına yeniden bağlanılıyor...")
                if tus == ord("m"):
                    ayna_modu = not ayna_modu
                if not pencere_acik_mi(PENCERE_ANAHTARI):
                    print("\n[ÇIKIŞ] Pencere kapatıldı.")
                    break
                continue

            # ── Model yüklenememişse yalnızca yüz tespitiyle devam et ──
            if motor.model_hatasi and not model_hatasi_bildirildi:
                model_hatasi_bildirildi = True
                cikis_kodu = 1
                toast.goster(
                    "Duygu modeli yüklenemedi - yalnızca yüz tespiti",
                    ikon="⚠️",
                    sure=6.0,
                    renk=(60, 170, 255),
                )

            # ── Yeni kare geldiyse tespit ve analiz yenilenir ──
            yeni_kare = kare_id != son_kare_id
            if yeni_kare:
                son_kare_id = kare_id
                temiz_tuval = tuvale_yerlestir(frame)
                if ayna_modu:
                    temiz_tuval = cv2.flip(temiz_tuval, 1)

                yuzler = yuz_takipci.guncelle(yuz_dedektoru.bul(temiz_tuval))
                yuz_roi = None

                if yuzler:
                    son_yuz_zamani = simdi
                    yuz_roi = yuz_roi_hazirla(temiz_tuval, yuzler[0])
                    mevcut_kalite = yuz_kalitesini_olc(temiz_tuval, yuzler[0], yuz_roi)
                    analiz_durumu = (
                        (
                            "Analiz aktif"
                            if mevcut_duygu is not None
                            and simdi - son_guvenilir_analiz_zamani <= 0.70
                            else "Analize hazır"
                        )
                        if mevcut_kalite.uygun
                        else mevcut_kalite.mesaj
                    )
                else:
                    mevcut_kalite = None
                    analiz_durumu = "Yüz algılanamadı"
                    if simdi - son_yuz_zamani > 1.0:
                        mevcut_duygu = None
                        mevcut_olasiliklar = {}
                        duygu_filtresi.sifirla()

                analiz_yapilabilir = (
                    motor.kullanilabilir
                    and bool(yuzler)
                    and mevcut_kalite is not None
                    and mevcut_kalite.uygun
                    and yuz_roi is not None
                )

                if not motor.kullanilabilir:
                    analiz_durumu = "Model yok • yalnızca tespit"

                if analiz_yapilabilir and simdi - son_analiz_zamani >= analiz_araligi:
                    son_analiz_zamani = simdi
                    motor.analiz_talebi_gonder(yuz_roi)

                # Arka plan worker'ın YENİ sonucunu engellemeden oku
                sonuc = None
                if analiz_yapilabilir:
                    sonuc, son_sonuc_sirasi = motor.yeni_sonuc_al(son_sonuc_sirasi)
                if sonuc:
                    olasiliklar = sonuc.get("emotion", {})
                    if isinstance(olasiliklar, dict):
                        ham_olasiliklar = {
                            str(duygu): float(deger)
                            for duygu, deger in olasiliklar.items()
                            if isinstance(deger, Real)
                        }
                        aday_duygu, filtreli_olasiliklar = duygu_filtresi.guncelle(
                            ham_olasiliklar
                        )
                        sirali_puanlar = sorted(filtreli_olasiliklar.values(), reverse=True)
                        en_yuksek = sirali_puanlar[0] if sirali_puanlar else 0.0
                        ikinci = sirali_puanlar[1] if len(sirali_puanlar) > 1 else 0.0
                        guvenilir = en_yuksek >= 34.0 and (
                            en_yuksek - ikinci >= 4.0 or en_yuksek >= 52.0
                        )

                        mevcut_olasiliklar = filtreli_olasiliklar
                        if guvenilir:
                            mevcut_duygu = aday_duygu
                            analiz_durumu = "Analiz aktif"
                            son_guvenilir_analiz_zamani = simdi
                            gecmis.ekle(mevcut_duygu, mevcut_olasiliklar)
                        else:
                            mevcut_duygu = None
                            analiz_durumu = "Model kararsız"
                    else:
                        mevcut_olasiliklar = {}
                        mevcut_duygu = None
                        analiz_durumu = "Tahmin alınamadı"

                    analiz_fps = 1.0 / max(motor.analiz_suresi, 0.001)

                if (
                    not analiz_yapilabilir
                    and son_guvenilir_analiz_zamani > 0
                    and simdi - son_guvenilir_analiz_zamani > 0.70
                ):
                    mevcut_duygu = None

            # ── Görselleştirme ────────────────────────────────
            gosterim = temiz_tuval.copy()
            metin = TurkceMetinKatmani(gosterim)
            panel_ust = 58

            ust_bilgi_cubugu(
                gosterim,
                metin,
                fps,
                ayna_modu,
                gecmis_goster,
                motor.analiz_suresi * 1000.0,
            )

            if not motor.kullanilabilir:
                uyari_seridi_ciz(
                    gosterim,
                    metin,
                    "Duygu modeli yüklenemedi - yalnızca yüz tespiti çalışıyor",
                )
                panel_ust = 88

            for indeks, yuz in enumerate(yuzler):
                birincil = indeks == 0
                kalite_uygun = mevcut_kalite is not None and mevcut_kalite.uygun
                renk = (
                    (
                        DUYGU_RENK.get(mevcut_duygu or "neutral", (200, 200, 200))
                        if kalite_uygun
                        else RENK_AMBER
                    )
                    if birincil
                    else (160, 145, 140)
                )

                yuz_cercevesi_ciz(
                    gosterim,
                    yuz.x,
                    yuz.y,
                    yuz.w,
                    yuz.h,
                    renk,
                    2,
                    hazir=birincil and kalite_uygun,
                )

                if birincil:
                    yuz_isaretlerini_ciz(gosterim, yuz, renk)
                    if mevcut_kalite is not None:
                        kalite_etiketi_ciz(gosterim, metin, yuz, mevcut_kalite)
                    if mevcut_duygu and kalite_uygun:
                        yuz_duygu_karti_ciz(
                            gosterim,
                            metin,
                            yuz,
                            mevcut_duygu,
                            mevcut_olasiliklar.get(mevcut_duygu, 0.0),
                        )

            ana_panel_ciz(
                gosterim,
                metin,
                mevcut_duygu if mevcut_kalite is not None and mevcut_kalite.uygun else None,
                mevcut_olasiliklar,
                analiz_fps,
                mevcut_kalite,
                analiz_durumu,
                yuz_dedektoru.backend_adi,
                panel_y=panel_ust,
            )

            istatistik_paneli_ciz(gosterim, metin, gecmis, 14, panel_ust, 260, 236)

            if gecmis_goster:
                gecmis_grafigi_ciz(
                    gosterim,
                    metin,
                    gecmis,
                    14,
                    gosterim.shape[0] - 235,
                    360,
                    188,
                )

            alt_bilgi_cubugu(gosterim, metin)

            if not yuzler:
                uyari = "🔍 Yüz Algılanamadı — Lütfen Kameraya Bakın"
                w_u, _ = metin.boyut(uyari, 0.55, 2, emoji=True)
                ux = (gosterim.shape[1] - w_u) // 2
                uy = gosterim.shape[0] // 2

                yuvarlatilmis_dikdortgen(
                    gosterim,
                    (ux - 20, uy - 28),
                    (ux + w_u + 20, uy + 12),
                    (38, 24, 20),
                    kalinlik=1,
                    r=10,
                    dolgu=1,
                    alfa=0.88,
                    kenar_renk=(105, 75, 60),
                )
                metin.yaz(uyari, (ux, uy), 0.55, (245, 225, 220), 2, emoji=True)

            toast.ciz(gosterim, metin)
            metin.uygula()

            if not ekrana_bas(gosterim):
                break

            # ── FPS ───────────────────────────────────────────
            fps_frame_sayaci += 1
            if simdi - son_fps_zamani >= 1.0:
                fps = fps_frame_sayaci / (simdi - son_fps_zamani)
                fps_frame_sayaci = 0
                son_fps_zamani = simdi

            # ── Klavye ────────────────────────────────────────
            tus = cv2.waitKey(1) & 0xFF

            if tus in (ord("q"), 27):
                print("\n[ÇIKIŞ] Uygulama kapatılıyor...")
                break

            if not pencere_acik_mi(PENCERE_ANAHTARI):
                print("\n[ÇIKIŞ] Pencere kapatıldı.")
                break

            if tus == ord("s"):
                yol = ekran_goruntusu_kaydet(gosterim)
                if yol:
                    toast.goster(
                        f"Kaydedildi: {os.path.basename(yol)}",
                        ikon="📸",
                        sure=2.5,
                    )
                else:
                    toast.goster(
                        "Ekran görüntüsü kaydedilemedi",
                        ikon="⚠️",
                        sure=2.5,
                        renk=RENK_KIRMIZI,
                    )

            elif tus == ord("m"):
                ayna_modu = not ayna_modu
                son_kare_id = -1  # tuvali yeni yönle tekrar üret
                yuz_takipci.sifirla()
                durum = "AÇIK" if ayna_modu else "KAPALI"
                toast.goster(f"Ayna Modu: {durum}", ikon="🪞", sure=2.0)
                print(f"[BİLGİ] Ayna modu: {durum}")

            elif tus == ord("h"):
                gecmis_goster = not gecmis_goster
                durum = "GÖSTERİLİYOR" if gecmis_goster else "GİZLENDİ"
                toast.goster(f"Geçmiş Grafiği: {durum}", ikon="📊", sure=2.0)
                print(f"[BİLGİ] Geçmiş grafiği: {durum}")

            elif tus == ord("r"):
                gecmis.sifirla()
                duygu_filtresi.sifirla()
                mevcut_duygu = None
                mevcut_olasiliklar = {}
                son_guvenilir_analiz_zamani = 0.0
                toast.goster("İstatistikler Sıfırlandı", ikon="🔄", sure=2.0)
                print("[BİLGİ] İstatistikler sıfırlandı!")

    except KeyboardInterrupt:
        print("\n[ÇIKIŞ] Ctrl+C ile kapatılıyor...")

    finally:
        kaynak.kapat()
        motor.kapat()
        cv2.destroyAllWindows()
        cv2.waitKey(1)
        oturum_ozeti_yaz(gecmis)
        print("\nGörüntüleme sona erdi. İyi günler! :)")

    return cikis_kodu


if __name__ == "__main__":
    raise SystemExit(main())
