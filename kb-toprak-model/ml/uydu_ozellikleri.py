"""Uydu göstergelerinden modele EK ÖZELLİK üretimi (şimdilik eğitimde KULLANILMIYOR).

Bir toprak analizi bir tarlaya bağlıysa (toprak_ornekleri.tarla_id), analiz tarihinden önceki son
`gun` gün içindeki en yeni NDVI, NDRE, NDMI, VV, VH ve VH/VV ortalamaları döndürülür; yoksa NaN.

Neden henüz eğitimde yok: sentetik etiketlerin uyduyla bir ilişkisi yok; model ancak gerçek uydu verisi
ve uzman etiketi birlikte biriktiğinde bu özelliklerden anlamlı bir şey öğrenebilir. Eklendiğinde de uydu
verisi TEK BAŞINA miktar belirlemez: güvenli sınırlar, uzman tabloları ve onay akışı aynen geçerlidir.
"""

from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import select

from app.sabitler import UYDU_GOSTERGELERI
from app.tablolar import UyduOlcumu

OZELLIK_ADLARI = [f"uydu_{g}" for g in UYDU_GOSTERGELERI]


def uydu_ozellikleri(oturum, tarla_id: int | None, tarih: date, gun: int = 30) -> dict[str, float]:
    """Tarih öncesindeki son `gun` gün içindeki en yeni değerler (yoksa NaN)."""
    sonuc = {ad: math.nan for ad in OZELLIK_ADLARI}
    if tarla_id is None:
        return sonuc
    bitis = datetime.combine(tarih, time.max, tzinfo=timezone.utc)
    baslangic = datetime.combine(tarih - timedelta(days=gun), time.min, tzinfo=timezone.utc)
    for gosterge in UYDU_GOSTERGELERI:
        son = oturum.scalars(select(UyduOlcumu).where(
            UyduOlcumu.tarla_id == tarla_id, UyduOlcumu.gosterge == gosterge, UyduOlcumu.kullanimda.is_(True),
            UyduOlcumu.goruntu_tarihi >= baslangic, UyduOlcumu.goruntu_tarihi <= bitis)
            .order_by(UyduOlcumu.goruntu_tarihi.desc()).limit(1)).first()
        if son is not None:
            sonuc[f"uydu_{gosterge}"] = son.ortalama
    return sonuc
