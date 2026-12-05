"""Sentinel-1 GRD (ham, yer düzeltmesi yapılmamış) görüntüsünden tarla için gamma0 değeri.

Neden: Planetary Computer'da arazi düzeltmeli radar koleksiyonu (sentinel-1-rtc) yaklaşık iki hafta gecikiyor; ham
koleksiyon (sentinel-1-grd) birkaç gün içinde geliyor. Aradaki boşluk GRD ile GEÇİCİ olarak doldurulur; aynı çekimin
RTC'si gelince GRD ölçümü kullanımdan kaldırılır (silinmez).

Yöntem:
  1. Görüntünün yer kontrol noktalarıyla (GCP) ince plaka eğrisi (TPS) kullanılarak tarla, UTM ızgarasına yerleştirilir.
     Polinom yöntemi bu bölgede ~200 m kayma verdi; TPS ile kayma ~20 m (5 Aralık 2026 Çukurova karşılaştırması).
  2. Radyometrik kalibrasyon: gamma0 = (DN² − N) / A_gamma²  (A: kalibrasyon tablosu, N: termal gürültü; ikisi de
     ürünün XML dosyalarından, tarla merkezindeki değerle). Sonuç elipsoide göre gamma0'dır; düz arazide RTC'ye yakındır
     (aynı çekimde RTC ile oran ~0,99, piksel uyumu r ≈ 0,93). Eğimli arazide RTC'den sapabilir.
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

from uydu.kaynaklar.temel import BantVerisi, KaynakHatasi, Sahne

PAY_DERECE = 0.006  # okuma penceresi için tarla çevresine eklenen pay (~600 m; GCP konum hatasını karşılar)


def metin_oku(adres: str, zaman_asimi: float = 60) -> bytes:
    """XML dosyası: http(s) adresinden ya da (testlerde) yerel dosyadan."""
    if adres.startswith(("http://", "https://")):
        import requests

        yanit = requests.get(adres, timeout=zaman_asimi)
        yanit.raise_for_status()
        return yanit.content
    return Path(adres).read_bytes()


def lut_degeri(vektorler: list, satir: float, sutun: float, ad: str) -> float:
    """Kalibrasyon / gürültü vektör listesinden (satır, sütun) için değer: satırlar ve sütunlar arasında doğrusal."""
    if not vektorler:
        raise KaynakHatasi(f"Görüntü XML'inde '{ad}' tablosu yok.")
    satirlar = np.array([int(v.findtext("line")) for v in vektorler], dtype=float)
    degerler = []
    for v in vektorler:
        px = np.array(v.findtext("pixel").split(), float)
        lut = np.array(v.findtext(ad).split(), float)
        degerler.append(float(np.interp(sutun, px, lut)))
    return float(np.interp(satir, satirlar, degerler))


def gurultu_degeri(gurultu: ET.Element, satir: float, sutun: float) -> float:
    """Termal gürültü gücü N = menzil gürültüsü × azimut ölçeği (IPF 2.9 ve sonrası). Tablo yoksa 0."""
    menzil = gurultu.findall(".//noiseRangeVector")
    if not menzil:
        return 0.0
    n = lut_degeri(menzil, satir, sutun, "noiseRangeLut")
    for v in gurultu.findall(".//noiseAzimuthVector"):
        try:
            icinde = (int(v.findtext("firstRangeSample")) <= sutun <= int(v.findtext("lastRangeSample"))
                      and int(v.findtext("firstAzimuthLine")) <= satir <= int(v.findtext("lastAzimuthLine")))
        except (TypeError, ValueError):
            continue
        if icinde:
            hatlar = np.array(v.findtext("line").split(), float)
            lut = np.array(v.findtext("noiseAzimuthLut").split(), float)
            return n * float(np.interp(satir, hatlar, lut) if len(hatlar) > 1 else lut[0])
    return n


def gamma0(dn: np.ndarray, a_gamma: float, gurultu: float) -> np.ndarray:
    """DN (uint16) → gamma0 (doğrusal). Gürültü düşülünce sıfır ya da eksi kalan pikseller NaN olur."""
    deger = (dn.astype("float64") ** 2 - gurultu) / (a_gamma ** 2)
    deger[(dn <= 0) | ~np.isfinite(deger) | (deger <= 0)] = np.nan
    return deger


def utm_crs(boylam: float, enlem: float) -> str:
    dilim = int(math.floor((boylam + 180) / 6)) + 1
    return f"EPSG:{32600 + dilim if enlem >= 0 else 32700 + dilim}"


def grd_bant_oku(sahne: Sahne, bant: str, geometri: dict, cozunurluk_m: float) -> BantVerisi:
    """GRD görüntüsünün vv / vh bandını tarla ızgarasında gamma0 olarak okur."""
    import rasterio
    from rasterio.control import GroundControlPoint
    from rasterio.enums import Resampling
    from rasterio.features import geometry_mask
    from rasterio.transform import GCPTransformer
    from rasterio.warp import reproject
    from rasterio.windows import Window
    from shapely.geometry import mapping, shape

    from uydu.kaynaklar.planetary import _sertifika_yolu, izgara

    adres = sahne.varliklar.get(bant)
    kal_adres = sahne.varliklar.get(f"schema-calibration-{bant}")
    gur_adres = sahne.varliklar.get(f"schema-noise-{bant}")
    if not adres or not kal_adres:
        raise KaynakHatasi(f"{sahne.kimlik} görüntüsünde '{bant}' bandı ya da kalibrasyon dosyası yok.")
    tarla = shape(geometri)
    merkez = tarla.centroid
    crs = utm_crs(merkez.x, merkez.y)
    geom, donusum, (h, w) = izgara(geometri, crs, cozunurluk_m)
    ortam = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "GDAL_HTTP_MAX_RETRY": "2", "GDAL_HTTP_RETRY_DELAY": "2"}
    sertifika = _sertifika_yolu()
    if sertifika:
        ortam["GDAL_CURL_CA_BUNDLE"] = ortam["CURL_CA_BUNDLE"] = sertifika
    with rasterio.Env(**ortam):
        with rasterio.open(adres) as kaynak:
            gcps, gcp_crs = kaynak.gcps
            if not gcps:
                raise KaynakHatasi(f"{sahne.kimlik} / {bant}: görüntüde yer kontrol noktası (GCP) yok.")
            donustur = GCPTransformer(gcps, tps=True)
            minx, miny, maxx, maxy = tarla.buffer(PAY_DERECE).bounds
            koseler = [donustur.rowcol(x, y) for x in (minx, maxx) for y in (miny, maxy)]
            r0 = max(0, min(r for r, _ in koseler))
            r1 = min(kaynak.height, max(r for r, _ in koseler) + 1)
            c0 = max(0, min(c for _, c in koseler))
            c1 = min(kaynak.width, max(c for _, c in koseler) + 1)
            dn = np.zeros((h, w), dtype="float64")
            if r1 > r0 and c1 > c0:  # tarla görüntünün dışındaysa dn sıfır kalır → "veri yok"
                parca = kaynak.read(1, window=Window(c0, r0, c1 - c0, r1 - r0)).astype("float64")
                kaydirilmis = [GroundControlPoint(row=k.row - r0, col=k.col - c0, x=k.x, y=k.y, z=k.z) for k in gcps]
                reproject(parca, dn, gcps=kaydirilmis, src_crs=gcp_crs, dst_transform=donusum, dst_crs=crs,
                          resampling=Resampling.nearest, src_nodata=0, dst_nodata=0, SRC_METHOD="GCP_TPS")
            satir, sutun = donustur.rowcol(merkez.x, merkez.y, op=float)
    kalibrasyon = ET.fromstring(metin_oku(kal_adres))
    a_gamma = lut_degeri(kalibrasyon.findall(".//calibrationVector"), satir, sutun, "gamma")
    n = gurultu_degeri(ET.fromstring(metin_oku(gur_adres)), satir, sutun) if gur_adres else 0.0
    deger = gamma0(dn, a_gamma, n)
    tarla_ici = geometry_mask([mapping(geom)], out_shape=(h, w), transform=donusum, invert=True) & np.isfinite(deger)
    return BantVerisi(deger=deger, tarla_ici=tarla_ici)
