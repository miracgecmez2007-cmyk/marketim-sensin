"""Uydu geçiş takvimi: Sentinel uydularının bir tarlanın üzerinden bir sonraki geçişleri (yörünge hesabıyla).

Yörünge verisi (TLE) Celestrak'tan alınır, `veri/tle/` klasöründe saklanır ve günde en fazla bir kez yenilenir
(Celestrak'ın istediği gibi). İnternet yoksa son kayıtlı veri kullanılır. Hesap internetsizdir (skyfield / SGP4).

Bir geçişin "görüntü alabilir" sayılması için tarla, cihazın tarama şeridinde olmalıdır:
- Sentinel-2 (optik, MSI): şerit yere izdüşümün iki yanında ~145 km (toplam 290 km); yalnızca GÜNDÜZ, güneye inen
  geçişlerde görüntü alınır (yerel saat ~10:30). Bulut varsa görüntü kullanılamayabilir.
- Sentinel-1 (radar, IW): sağa bakan cihaz; tarla izdüşümün SAĞINDA ~345–620 km uzaklıkta olmalıdır (geliş açısı
  ~29°–46°). Gece ve gündüz, bulut fark etmez; ancak görüntü yalnızca uydunun çekim planındaki geçişlerde alınır.
Bu yüzden takvimdeki tarihler "olası geçiş"tir; gerçek görüntü, uydunun planına ve (optikte) buluta bağlıdır.
"""

from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

kayitci = logging.getLogger("kbtoprak.uydu")

# Ad (Celestrak) → (tür, cihaz). Sentinel-1A takvime alınmaz: 10 Kasım – 9 Aralık 2026 arasında Türkiye üzerinde hiç
# görüntü almadı (Planetary Computer kayıtları; aynı dönemde 7 olası geçişinin hiçbiri çekilmedi). Yeniden görüntü
# almaya başlarsa buraya eklenir.
UYDULAR = {
    "SENTINEL-1C": ("radar", "sentinel-1"), "SENTINEL-1D": ("radar", "sentinel-1"),
    "SENTINEL-2A": ("optik", "sentinel-2"), "SENTINEL-2B": ("optik", "sentinel-2"), "SENTINEL-2C": ("optik", "sentinel-2"),
}
TLE_ADRESI = "https://celestrak.org/NORAD/elements/gp.php?NAME={ad}&FORMAT=TLE"
TLE_YENILEME_SAAT = 24
S2_YARI_SERIT_KM = 145.0 + 5.0  # 290 km şerit + 5 km pay
S1_YAKIN_KM, S1_UZAK_KM = 345.0, 620.0  # IW şeridi, izdüşümden sağa uzaklık
DUNYA_KM = 6371.0
TURKIYE = timezone(timedelta(hours=3))


@dataclass
class Gecis:
    uydu: str
    tur: str  # optik / radar
    cihaz: str  # sentinel-1 / sentinel-2
    zaman: datetime  # en yakın geçiş anı (UTC)
    uzaklik_km: float  # tarlanın yere izdüşüme uzaklığı
    taraf: str  # sağ / sol (uçuş yönüne göre)
    yon: str  # inen (kuzeyden güneye) / çıkan
    gunduz: bool

    def sozluk(self) -> dict:
        yerel = self.zaman.astimezone(TURKIYE)
        return {"uydu": self.uydu, "tur": self.tur, "cihaz": self.cihaz, "zaman_utc": self.zaman.isoformat(timespec="minutes"),
                "zaman_yerel": yerel.isoformat(timespec="minutes"), "uzaklik_km": round(self.uzaklik_km),
                "taraf": self.taraf, "yon": self.yon, "gunduz": self.gunduz}


# ---------------------------------------------------------------- yörünge verisi (TLE)
def tle_yukle(klasor: Path, internet: bool = True, simdi: float | None = None, indir=None) -> dict[str, tuple[str, str]]:
    """Her uydu için (satır1, satır2). Kayıt 24 saatten eskiyse ve internet varsa yenilenir; olmazsa eski kayıt."""
    klasor = Path(klasor)
    klasor.mkdir(parents=True, exist_ok=True)
    simdi = simdi or time.time()
    indir = indir or _indir
    sonuc = {}
    for ad in UYDULAR:
        dosya = klasor / f"{ad}.txt"
        eski = not dosya.exists() or simdi - dosya.stat().st_mtime > TLE_YENILEME_SAAT * 3600
        if eski and internet:
            try:
                metin = indir(TLE_ADRESI.format(ad=ad))
                satirlar = tle_ayikla(metin)
                if satirlar:
                    dosya.write_text("\n".join([ad, *satirlar]) + "\n", encoding="utf-8")
            except Exception as hata:  # noqa: BLE001 – internet yoksa eski kayıtla devam
                kayitci.warning("%s yörünge verisi indirilemedi (%s); son kayıtlı veri kullanılacak.", ad, hata)
        if dosya.exists():
            satirlar = tle_ayikla(dosya.read_text(encoding="utf-8"))
            if satirlar:
                sonuc[ad] = satirlar
    return sonuc


def tle_ayikla(metin: str) -> tuple[str, str] | None:
    """Metindeki ilk geçerli TLE çiftini (1 … / 2 …) döndürür."""
    satirlar = [s.rstrip() for s in metin.splitlines() if s.strip()]
    for i in range(len(satirlar) - 1):
        if satirlar[i].startswith("1 ") and satirlar[i + 1].startswith("2 ") and len(satirlar[i]) >= 69:
            return satirlar[i], satirlar[i + 1]
    return None


def _indir(adres: str) -> str:
    import requests

    yanit = requests.get(adres, timeout=30, headers={"User-Agent": "kbtoprak-uydu-takvimi/1.0"})
    yanit.raise_for_status()
    return yanit.text


# ---------------------------------------------------------------- geometri
def _uzaklik_km(enlem1, boylam1, enlem2, boylam2):
    e1, e2 = np.radians(enlem1), np.radians(enlem2)
    de, db = e2 - e1, np.radians(boylam2 - boylam1)
    a = np.sin(de / 2) ** 2 + np.cos(e1) * np.cos(e2) * np.sin(db / 2) ** 2
    return 2 * DUNYA_KM * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def _yon_derece(enlem1, boylam1, enlem2, boylam2) -> float:
    e1, e2 = math.radians(enlem1), math.radians(enlem2)
    db = math.radians(boylam2 - boylam1)
    y = math.sin(db) * math.cos(e2)
    x = math.cos(e1) * math.sin(e2) - math.sin(e1) * math.cos(e2) * math.cos(db)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def gunes_yuksekligi(enlem: float, boylam: float, an: datetime) -> float:
    """Güneşin ufuktan yüksekliği (derece), NOAA yaklaşık formülü (~0,5° doğruluk). 0'ın üstü: gündüz."""
    an = an.astimezone(timezone.utc)
    gun = an.timetuple().tm_yday
    saat = an.hour + an.minute / 60 + an.second / 3600
    g = 2 * math.pi / 365 * (gun - 1 + (saat - 12) / 24)
    zaman_denk = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g)
                           - 0.040849 * math.sin(2 * g))
    egim = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    gercek_gunes_dk = saat * 60 + zaman_denk + 4 * boylam
    saat_acisi = math.radians(gercek_gunes_dk / 4 - 180)
    e = math.radians(enlem)
    cos_z = math.sin(e) * math.sin(egim) + math.cos(e) * math.cos(egim) * math.cos(saat_acisi)
    return 90 - math.degrees(math.acos(max(-1.0, min(1.0, cos_z))))


def goruntu_alabilir(g: Gecis) -> bool:
    """Tarla cihazın tarama şeridinde mi? (Sentinel-2: gündüz inen geçiş; Sentinel-1: sağda 345–620 km)"""
    if g.cihaz == "sentinel-2":
        return g.uzaklik_km <= S2_YARI_SERIT_KM and g.yon == "inen" and g.gunduz
    return g.taraf == "sağ" and S1_YAKIN_KM <= g.uzaklik_km <= S1_UZAK_KM


def gecisleri_hesapla(tle: dict[str, tuple[str, str]], enlem: float, boylam: float, baslangic: datetime, gun: int = 14,
                      yalniz_goruntu: bool = True) -> list[Gecis]:
    """Başlangıçtan itibaren `gun` gün içindeki geçişler (en yakın geçiş anı), zamana göre sıralı."""
    from skyfield.api import EarthSatellite, load, wgs84

    ts = load.timescale(builtin=True)
    baslangic = baslangic.astimezone(timezone.utc)
    kaba = np.arange(0, gun * 86400, 20.0)  # 20 sn adım (yer izi ~136 km); en yakın an sonra inceltilir
    zamanlar = ts.utc(baslangic.year, baslangic.month, baslangic.day, baslangic.hour, baslangic.minute,
                      baslangic.second + kaba)
    sonuc = []
    for ad, (s1, s2) in tle.items():
        tur, cihaz = UYDULAR.get(ad, ("?", "?"))
        uydu = EarthSatellite(s1, s2, ad, ts)
        alt = wgs84.subpoint(uydu.at(zamanlar))
        enl, boy = alt.latitude.degrees, alt.longitude.degrees
        d = _uzaklik_km(enl, boy, enlem, boylam)
        yerel_min = np.where((d[1:-1] <= d[:-2]) & (d[1:-1] < d[2:]) & (d[1:-1] < 900))[0] + 1
        for i in yerel_min:
            # en yakın anı 0,5 sn adımla inceltir
            ince = baslangic.second + kaba[i] + np.arange(-20, 20.01, 0.5)
            tz = ts.utc(baslangic.year, baslangic.month, baslangic.day, baslangic.hour, baslangic.minute, ince)
            a2 = wgs84.subpoint(uydu.at(tz))
            e2, b2 = a2.latitude.degrees, a2.longitude.degrees
            d2 = _uzaklik_km(e2, b2, enlem, boylam)
            j = int(np.clip(np.argmin(d2), 1, len(d2) - 2))
            rota = _yon_derece(e2[j - 1], b2[j - 1], e2[j + 1], b2[j + 1])
            hedef = _yon_derece(e2[j], b2[j], enlem, boylam)
            taraf = "sağ" if 0 < (hedef - rota) % 360 < 180 else "sol"
            an = tz[j].utc_datetime().replace(microsecond=0)
            g = Gecis(uydu=ad, tur=tur, cihaz=cihaz, zaman=an, uzaklik_km=float(d2[j]), taraf=taraf,
                      yon="inen" if e2[j + 1] < e2[j - 1] else "çıkan", gunduz=gunes_yuksekligi(enlem, boylam, an) > 0)
            if not yalniz_goruntu or goruntu_alabilir(g):
                sonuc.append(g)
    return sorted(sonuc, key=lambda g: g.zaman)


def tarla_takvimi(tle: dict, geometri: dict, baslangic: datetime | None = None, gun: int = 14) -> dict:
    """Tarla merkezi için olası görüntü geçişleri ve özet (her tür için bir sonraki geçiş)."""
    from shapely.geometry import shape

    merkez = shape(geometri).centroid
    baslangic = baslangic or datetime.now(timezone.utc)
    gecisler = gecisleri_hesapla(tle, merkez.y, merkez.x, baslangic, gun)
    sonraki = {}
    for tur in ("optik", "radar"):
        ilk = next((g for g in gecisler if g.tur == tur), None)
        sonraki[tur] = ilk.sozluk() if ilk else None
    return {"baslangic": baslangic.isoformat(timespec="minutes"), "gun": gun, "uydular": sorted(tle),
            "eksik_uydular": sorted(set(UYDULAR) - set(tle)), "sonraki": sonraki, "gecisler": [g.sozluk() for g in gecisler],
            "not": "Olası geçişlerdir: radar görüntüsü uydunun çekim planına, optik görüntü buluta bağlıdır."}
