"""Microsoft Planetary Computer kaynağı (STAC API). Hesap ve API anahtarı gerektirmez.

Dosya adresleri planetary_computer.sign_inplace ile kısa süreli imzalanır. İsteğe bağlı abonelik
anahtarı (daha yüksek istek limiti) yalnızca .env'den okunur.
"""

from __future__ import annotations

import functools
import logging
import math
import os
import shutil
import tempfile
from datetime import date
from pathlib import Path

import numpy as np

from uydu.kaynaklar.temel import BaglantiHatasi, BantVerisi, IstekLimitiHatasi, KaynakHatasi, Sahne, UyduKaynagi

kayitci = logging.getLogger("kbtoprak.uydu")


def ascii_sertifika(kaynak: str, adaylar: list[Path]) -> str | None:
    """Sertifika dosyasının yolu Türkçe karakter (ör. "HERŞEY") içeriyorsa onu Türkçe karaktersiz bir klasöre kopyalar.

    Windows'ta GDAL'ın içindeki curl, yolu Türkçe karakterli sertifika dosyasını açamaz; o zaman bulut üzerindeki
    hiçbir görüntü okunamaz. Dönüş: kullanılacak yol; uygun klasör yoksa None.
    """
    if kaynak.isascii():
        return kaynak
    icerik = Path(kaynak).read_bytes()
    for klasor in adaylar:
        hedef = Path(klasor) / "cacert.pem"
        if not str(hedef).isascii():
            continue
        try:
            hedef.parent.mkdir(parents=True, exist_ok=True)
            if not hedef.exists() or hedef.read_bytes() != icerik:
                shutil.copyfile(kaynak, hedef)
            return str(hedef)
        except OSError:
            continue
    return None


def _sertifika_kaynagi() -> str | None:
    """GDAL'ın kullanacağı sertifika dosyası: ortamda ayarlı olan (kütüphaneler GDAL_CURL_CA_BUNDLE'ı certifi'ye
    yönlendirebiliyor) ya da certifi'nin dosyası."""
    for ad in ("GDAL_CURL_CA_BUNDLE", "CURL_CA_BUNDLE"):
        if os.environ.get(ad):
            return os.environ[ad]
    try:
        import certifi
    except ImportError:
        return None
    return certifi.where()


@functools.lru_cache(maxsize=1)
def _sertifika_yolu() -> str | None:
    """GDAL için Türkçe karaktersiz yoldaki sertifika dosyası (rasterio yüklendikten sonra çağrılmalı).

    Ayar süreç geneline yapılır: GDAL bulut dosyalarını yardımcı iş parçacıklarıyla da okur ve rasterio.Env
    ayarları yalnızca o anki iş parçacığında geçerlidir.
    """
    kaynak = _sertifika_kaynagi()
    if not kaynak or not os.path.isfile(kaynak):
        return None
    adaylar = [Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "kbtoprak",
               Path(tempfile.gettempdir()) / "kbtoprak", Path(os.environ.get("PROGRAMDATA") or "C:/ProgramData") / "kbtoprak"]
    yol = ascii_sertifika(kaynak, adaylar)
    if yol and yol != kaynak:
        from rasterio.env import set_gdal_config

        for ad in ("GDAL_CURL_CA_BUNDLE", "CURL_CA_BUNDLE"):
            os.environ[ad] = yol
            set_gdal_config(ad, yol)
        kayitci.info("Sertifika dosyası Türkçe karaktersiz klasöre kopyalandı: %s", yol)
    if yol is None:
        kayitci.warning("Sertifika dosyası Türkçe karaktersiz bir klasöre kopyalanamadı; görüntüler okunamayabilir. "
                        "Projeyi adında Türkçe karakter olmayan bir klasöre taşımayı deneyin.")
    return yol


def izgara(geometri: dict, crs, cozunurluk_m: float):
    """Tarla sınırını görüntünün koordinat sistemine çevirir ve ortak ızgarayı kurar.

    Aynı görüntünün bütün bantları aynı ızgarada okunur; böylece 10 m ve 20 m bantlar piksel piksel eşleşir.
    Dönüş: (geometri_crs, affine dönüşüm, (satır, sütun)).
    """
    from pyproj import Transformer
    from rasterio.transform import from_origin
    from shapely.geometry import shape
    from shapely.ops import transform as donustur

    donusturucu = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    geom = donustur(donusturucu.transform, shape(geometri))
    r = float(cozunurluk_m)
    minx, miny, maxx, maxy = geom.bounds
    minx, miny = math.floor(minx / r) * r, math.floor(miny / r) * r
    maxx, maxy = math.ceil(maxx / r) * r, math.ceil(maxy / r) * r
    sekil = (max(1, round((maxy - miny) / r)), max(1, round((maxx - minx) / r)))
    return geom, from_origin(minx, maxy, r, r), sekil


class PlanetaryComputerKaynagi(UyduKaynagi):
    ad = "planetary-computer"

    def __init__(self, stac_adresi: str, abonelik_anahtari: str | None = None):
        self.stac_adresi = stac_adresi
        self.abonelik_anahtari = abonelik_anahtari
        self._istemci = None

    def _baglan(self):
        if self._istemci is None:
            import planetary_computer
            from pystac_client import Client

            if self.abonelik_anahtari:
                planetary_computer.settings.set_subscription_key(self.abonelik_anahtari)
            try:
                self._istemci = Client.open(self.stac_adresi, modifier=planetary_computer.sign_inplace)
            except Exception as hata:  # noqa: BLE001 – aşağıda sınıflandırılır
                raise _hata_cevir(hata, "STAC kataloğuna bağlanılamadı") from hata
        return self._istemci

    def ara(self, koleksiyon: str, geometri: dict, baslangic: date, bitis: date,
            bulut_max: float | None = None) -> list[Sahne]:
        istemci = self._baglan()
        sorgu = {"eo:cloud_cover": {"lt": bulut_max}} if bulut_max is not None else None
        try:
            arama = istemci.search(collections=[koleksiyon], intersects=geometri,
                                   datetime=f"{baslangic.isoformat()}/{bitis.isoformat()}", query=sorgu)
            ogeler = list(arama.items())
        except Exception as hata:  # noqa: BLE001
            raise _hata_cevir(hata, f"{koleksiyon} araması başarısız") from hata
        sahneler = []
        for oge in ogeler:
            bulut = oge.properties.get("eo:cloud_cover")
            if bulut_max is not None and bulut is not None and bulut >= bulut_max:
                continue  # sunucu sorguyu uygulamadıysa ikinci kontrol
            sahneler.append(Sahne(
                kimlik=oge.id, koleksiyon=koleksiyon, tarih=oge.datetime, bulut_orani=bulut,
                varliklar={ad: v.href for ad, v in oge.assets.items()},
                ozellikler={k: oge.properties.get(k) for k in ("s2:processing_baseline", "platform", "sat:orbit_state")},
            ))
        return sorted(sahneler, key=lambda s: s.tarih)

    def bant_oku(self, sahne: Sahne, bant: str, geometri: dict, cozunurluk_m: float) -> BantVerisi:
        if sahne.koleksiyon == "sentinel-1-grd":  # ham radar: GCP ile yerleştirme + kalibrasyon (uydu/kaynaklar/grd.py)
            from uydu.kaynaklar.grd import grd_bant_oku

            try:
                return grd_bant_oku(sahne, bant, geometri, cozunurluk_m)
            except KaynakHatasi:
                raise
            except Exception as hata:  # noqa: BLE001
                raise _hata_cevir(hata, f"{sahne.kimlik} / {bant} okunamadı") from hata
        return dosyadan_bant_oku(sahne, bant, geometri, cozunurluk_m)


def dosyadan_bant_oku(sahne: Sahne, bant: str, geometri: dict, cozunurluk_m: float) -> BantVerisi:
    """Bandı (bulut üzerindeki COG veya yerel dosya) tarla ızgarasında okur."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.features import geometry_mask
    from rasterio.windows import from_bounds
    from shapely.geometry import mapping

    adres = sahne.varliklar.get(bant)
    if not adres:
        raise KaynakHatasi(f"{sahne.kimlik} görüntüsünde '{bant}' bandı yok.")
    try:
        ortam = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "GDAL_HTTP_MAX_RETRY": "2", "GDAL_HTTP_RETRY_DELAY": "2"}
        sertifika = _sertifika_yolu()
        if sertifika:
            ortam["GDAL_CURL_CA_BUNDLE"] = ortam["CURL_CA_BUNDLE"] = sertifika  # GDAL önce GDAL_CURL_CA_BUNDLE'a bakar
        with rasterio.Env(**ortam):
            with rasterio.open(adres) as kaynak:
                geom, donusum, (h, w) = izgara(geometri, kaynak.crs, cozunurluk_m)
                minx, maxy = donusum.c, donusum.f
                pencere = from_bounds(minx, maxy - h * cozunurluk_m, minx + w * cozunurluk_m, maxy, kaynak.transform)
                bos = kaynak.nodata
                veri = kaynak.read(1, window=pencere, out_shape=(h, w), resampling=Resampling.nearest,
                                   boundless=True, fill_value=bos if bos is not None else 0).astype("float64")
    except KaynakHatasi:
        raise
    except Exception as hata:  # noqa: BLE001
        raise _hata_cevir(hata, f"{sahne.kimlik} / {bant} okunamadı") from hata
    tarla_ici = geometry_mask([mapping(geom)], out_shape=(h, w), transform=donusum, invert=True)
    if bos is not None:
        tarla_ici &= veri != bos
    tarla_ici &= np.isfinite(veri)
    return BantVerisi(deger=veri, tarla_ici=tarla_ici)


def _hata_cevir(hata: Exception, baglam: str) -> KaynakHatasi:
    """Kütüphane hatalarını üç türe ayırır: istek limiti, geçici bağlantı, kalıcı."""
    durum = getattr(hata, "status_code", None)
    yanit = getattr(hata, "response", None)
    if durum is None and yanit is not None:
        durum = getattr(yanit, "status_code", None)
    metin = str(hata)
    if durum == 429 or "429" in metin or "Too Many Requests" in metin:
        bekleme = None
        try:
            bekleme = float(yanit.headers.get("Retry-After")) if yanit is not None else None
        except (TypeError, ValueError, AttributeError):
            bekleme = None
        return IstekLimitiHatasi(f"{baglam}: istek limiti aşıldı (429).", bekleme)
    gecici_turler = ("ConnectionError", "Timeout", "ReadTimeout", "ConnectTimeout", "RasterioIOError", "CPLE_HttpResponse")
    if (durum is not None and durum >= 500) or type(hata).__name__ in gecici_turler or "timed out" in metin.lower():
        return BaglantiHatasi(f"{baglam}: geçici bağlantı sorunu ({type(hata).__name__}: {metin[:200]}).")
    if isinstance(hata, UnicodeDecodeError):
        return KaynakHatasi(f"{baglam}: GDAL hata iletisi okunamadı (Windows'ta klasör yolunda Türkçe karakter "
                            f"olabilir; sertifika ayarını kontrol edin): {metin[:120]}")
    return KaynakHatasi(f"{baglam}: {type(hata).__name__}: {metin[:200]}")
