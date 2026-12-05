"""Sentinel-2 göstergeleri (NDVI, NDRE, NDMI) ve Sentinel-1 radar değerleri (VV, VH, VH/VV).

Sentinel-2 (koleksiyon: sentinel-2-l2a)
  - Görüntü genelinde bulut oranı ayardaki eşiğin (%20) üstündeyse görüntü aramada elenir.
  - SCL katmanıyla yalnızca BİTKİ (4) ve ÇIPLAK TOPRAK (5) pikselleri tutulur; bulut (8, 9, 10),
    bulut gölgesi (3), kar (11), su (6), doygun/geçersiz (0, 1) ve diğer sınıflar atılır.
  - NDVI = (B08 − B04) / (B08 + B04)          10 m  (bitki sağlığı)
  - NDRE = (B8A − B05) / (B8A + B05)          20 m  (azot durumu göstergesi)
  - NDMI = (B8A − B11) / (B8A + B11)          20 m  (bitki su durumu)
  - İşleme sürümü 04.00 ve sonrası görüntülerde yansıma için -1000 kayması uygulanır.
Sentinel-1 (koleksiyon: sentinel-1-rtc)
  - VV ve VH (doğrusal geri saçılım), piksel bazında VH/VV oranı; bulut etkilemez.
Her iki uydu: tarla içindeki geçerli piksel oranı ayardaki eşiğin (%50) altındaysa görüntü atlanır.
"""

from __future__ import annotations

import logging

import numpy as np

from uydu.kaynaklar.temel import Sahne, UyduKaynagi

S2_KOLEKSIYON = "sentinel-2-l2a"
S1_KOLEKSIYON = "sentinel-1-rtc"
S1_GRD_KOLEKSIYON = "sentinel-1-grd"  # ham radar; RTC gecikirken geçici olarak kullanılır
SCL_GECERLI = (4, 5)  # bitki, çıplak toprak

kayitci = logging.getLogger("kbtoprak.uydu")


class SahneAtlandi(Exception):
    """Görüntü kullanılamaz (ör. tarla üstü bulutlu); hata değil, bilgi olarak loglanır."""


def normalize_fark(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """(a − b) / (a + b); payda 0 ise NaN."""
    a, b = a.astype("float64"), b.astype("float64")
    payda = a + b
    with np.errstate(divide="ignore", invalid="ignore"):
        sonuc = (a - b) / payda
    sonuc[~np.isfinite(sonuc) | (payda == 0)] = np.nan
    return sonuc


def scl_maskesi(scl: np.ndarray) -> np.ndarray:
    """SCL sınıflarından geçerli (bitki / çıplak toprak) piksel maskesi."""
    return np.isin(scl.astype("int64"), SCL_GECERLI)


def istatistik(deger: np.ndarray, gecerli: np.ndarray) -> dict | None:
    """Geçerli piksellerde ortalama / en düşük / en yüksek. Geçerli piksel yoksa None."""
    secili = deger[gecerli & np.isfinite(deger)]
    if secili.size == 0:
        return None
    en_dusuk, en_yuksek = float(secili.min()), float(secili.max())
    # Kayan nokta yuvarlaması ortalamayı en düşüğün milyarda biri kadar altına düşürebilir; aralığa sabitlenir
    ortalama = min(max(float(secili.mean()), en_dusuk), en_yuksek)
    return {"ortalama": ortalama, "en_dusuk": en_dusuk, "en_yuksek": en_yuksek, "piksel_sayisi": int(secili.size)}


def yansima(dn: np.ndarray, sahne: Sahne) -> np.ndarray:
    """Sentinel-2 L2A sayısal değerini yansımaya çevirir (işleme sürümü ≥ 04.00 ise -1000 kayması)."""
    try:
        surum = float(str(sahne.ozellikler.get("s2:processing_baseline") or "0").strip())
    except ValueError:
        surum = 0.0
    kayma = -1000.0 if surum >= 4.0 else 0.0
    return (dn + kayma) / 10000.0


def _olcum(sahne: Sahne, kaynak_adi: str, saglayici: str, gosterge: str, ist: dict, oran: float) -> dict:
    return {"kaynak": kaynak_adi, "saglayici": saglayici, "sahne_kimligi": sahne.kimlik, "goruntu_tarihi": sahne.tarih,
            "gosterge": gosterge, "gecerli_piksel_orani": round(oran, 4),
            "bulut_orani": sahne.bulut_orani if kaynak_adi == "sentinel-2" else None,
            "on_isleme": None if kaynak_adi == "sentinel-2" else ("grd" if sahne.koleksiyon == S1_GRD_KOLEKSIYON else "rtc"),
            **ist}


def sentinel2_isle(kaynak: UyduKaynagi, sahne: Sahne, geometri: dict, min_gecerli_oran: float, oku) -> list[dict]:
    """Bir Sentinel-2 görüntüsünden NDVI, NDRE, NDMI. `oku(sahne, bant, çözünürlük)` yeniden denemeli okuyucudur."""
    sonuc = []
    for cozunurluk, gostergeler in ((10, {"ndvi": ("B08", "B04")}), (20, {"ndre": ("B8A", "B05"), "ndmi": ("B8A", "B11")})):
        scl = oku(sahne, "SCL", cozunurluk)
        tarla = scl.tarla_ici
        if not tarla.any():
            raise SahneAtlandi(f"{sahne.kimlik}: tarla görüntünün dışında veya veri yok.")
        temiz = tarla & scl_maskesi(scl.deger)
        oran = float(temiz.sum() / tarla.sum())
        if oran < min_gecerli_oran:
            raise SahneAtlandi(f"{sahne.kimlik}: tarla üzerinde bulutsuz piksel oranı %{oran * 100:.0f} "
                               f"(en az %{min_gecerli_oran * 100:.0f} gerekir); görüntü atlandı.")
        bantlar = {}
        for ad in {b for cift in gostergeler.values() for b in cift}:
            bv = oku(sahne, ad, cozunurluk)
            bantlar[ad] = yansima(bv.deger, sahne)
            temiz &= bv.tarla_ici
        for gosterge, (a, b) in gostergeler.items():
            ist = istatistik(normalize_fark(bantlar[a], bantlar[b]), temiz)
            if ist:
                sonuc.append(_olcum(sahne, "sentinel-2", kaynak.ad, gosterge, ist, oran))
    return sonuc


def sentinel1_isle(kaynak: UyduKaynagi, sahne: Sahne, geometri: dict, min_gecerli_oran: float, oku) -> list[dict]:
    """Bir Sentinel-1 görüntüsünden (RTC ya da geçici GRD) VV, VH ve VH/VV (doğrusal)."""
    vv, vh = oku(sahne, "vv", 10), oku(sahne, "vh", 10)
    tarla = vv.tarla_ici | vh.tarla_ici
    if not tarla.any():
        raise SahneAtlandi(f"{sahne.kimlik}: tarla görüntünün dışında veya veri yok.")
    gecerli = vv.tarla_ici & vh.tarla_ici & (vv.deger > 0) & (vh.deger > 0)
    oran = float(gecerli.sum() / tarla.sum())
    if oran < min_gecerli_oran:
        raise SahneAtlandi(f"{sahne.kimlik}: tarla üzerinde geçerli radar pikseli oranı %{oran * 100:.0f}; görüntü atlandı.")
    with np.errstate(divide="ignore", invalid="ignore"):
        oranlar = np.where(gecerli, vh.deger / vv.deger, np.nan)
    sonuc = []
    for gosterge, deger in (("vv", vv.deger), ("vh", vh.deger), ("vh_vv", oranlar)):
        ist = istatistik(deger, gecerli)
        if ist:
            sonuc.append(_olcum(sahne, "sentinel-1", kaynak.ad, gosterge, ist, oran))
    return sonuc
