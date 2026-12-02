"""Uydu ölçümlerinin veritabanına yazılması ve zaman serisi sorgusu."""

from __future__ import annotations

from datetime import date, datetime, time, timezone

from sqlalchemy import func, select

from app.tablolar import UyduOlcumu


def kayitli_sahneler(oturum, tarla_id: int, kaynak: str) -> set[str]:
    return set(oturum.scalars(select(UyduOlcumu.sahne_kimligi).where(
        UyduOlcumu.tarla_id == tarla_id, UyduOlcumu.kaynak == kaynak)).all())


def son_goruntu_tarihi(oturum, tarla_id: int, kaynak: str) -> datetime | None:
    return oturum.scalar(select(func.max(UyduOlcumu.goruntu_tarihi)).where(
        UyduOlcumu.tarla_id == tarla_id, UyduOlcumu.kaynak == kaynak))


def kaydet(oturum, tarla_id: int, olcumler: list[dict]) -> int:
    """Ölçümleri yazar; aynı tarla + görüntü + gösterge zaten varsa atlar. Yazılan sayısını döndürür."""
    varolan = {(s, g) for s, g in oturum.execute(select(UyduOlcumu.sahne_kimligi, UyduOlcumu.gosterge)
                                                 .where(UyduOlcumu.tarla_id == tarla_id))}
    yazilan = 0
    for o in olcumler:
        anahtar = (o["sahne_kimligi"], o["gosterge"])
        if anahtar in varolan:
            continue
        oturum.add(UyduOlcumu(tarla_id=tarla_id, **o))
        varolan.add(anahtar)
        yazilan += 1
    oturum.commit()
    return yazilan


def zaman_serisi(oturum, tarla_id: int, gosterge: str, baslangic: date | None = None,
                 bitis: date | None = None) -> list[dict]:
    """Tarlanın bir göstergesi, tarihe göre sıralı."""
    sorgu = select(UyduOlcumu).where(UyduOlcumu.tarla_id == tarla_id, UyduOlcumu.gosterge == gosterge)
    if baslangic:
        sorgu = sorgu.where(UyduOlcumu.goruntu_tarihi >= datetime.combine(baslangic, time.min, tzinfo=timezone.utc))
    if bitis:
        sorgu = sorgu.where(UyduOlcumu.goruntu_tarihi <= datetime.combine(bitis, time.max, tzinfo=timezone.utc))
    return [{"tarih": o.goruntu_tarihi.isoformat(timespec="seconds"), "kaynak": o.kaynak, "sahne": o.sahne_kimligi,
             "ortalama": o.ortalama, "en_dusuk": o.en_dusuk, "en_yuksek": o.en_yuksek,
             "gecerli_piksel_orani": o.gecerli_piksel_orani, "bulut_orani": o.bulut_orani}
            for o in oturum.scalars(sorgu.order_by(UyduOlcumu.goruntu_tarihi)).all()]
