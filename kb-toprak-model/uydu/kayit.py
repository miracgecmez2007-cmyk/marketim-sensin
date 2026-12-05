"""Uydu ölçümlerinin veritabanına yazılması ve zaman serisi sorgusu."""

from __future__ import annotations

from datetime import date, datetime, time, timezone

from sqlalchemy import func, select

from app.tablolar import UyduOlcumu


def kayitli_sahneler(oturum, tarla_id: int, kaynak: str) -> set[str]:
    return set(oturum.scalars(select(UyduOlcumu.sahne_kimligi).where(
        UyduOlcumu.tarla_id == tarla_id, UyduOlcumu.kaynak == kaynak)).all())


def son_goruntu_tarihi(oturum, tarla_id: int, kaynak: str, on_isleme: str | None = None) -> datetime | None:
    """Kaynağın (isteğe bağlı: yalnızca rtc ya da grd) en yeni görüntü tarihi."""
    sorgu = select(func.max(UyduOlcumu.goruntu_tarihi)).where(UyduOlcumu.tarla_id == tarla_id, UyduOlcumu.kaynak == kaynak)
    if on_isleme is not None:
        sorgu = sorgu.where(UyduOlcumu.on_isleme == on_isleme)
    return oturum.scalar(sorgu)


def grd_kimligi(rtc_kimligi: str) -> str:
    """RTC görüntü kimliği → aynı çekimin GRD kimliği (Planetary Computer: RTC = GRD + "_rtc")."""
    return rtc_kimligi.removesuffix("_rtc")


def gecicileri_kaldir(oturum, tarla_id: int, rtc_kimligi: str) -> int:
    """Aynı çekimin geçici (GRD) ölçümlerini kullanımdan kaldırır; kayıtlar SİLİNMEZ. Etkilenen satır sayısı."""
    from sqlalchemy import update

    sonuc = oturum.execute(update(UyduOlcumu).where(
        UyduOlcumu.tarla_id == tarla_id, UyduOlcumu.sahne_kimligi == grd_kimligi(rtc_kimligi),
        UyduOlcumu.on_isleme == "grd", UyduOlcumu.kullanimda.is_(True)).values(kullanimda=False))
    oturum.commit()
    return sonuc.rowcount or 0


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
    """Tarlanın bir göstergesi, tarihe göre sıralı (yalnızca kullanımdaki ölçümler; geçici GRD olanlar işaretli)."""
    sorgu = select(UyduOlcumu).where(UyduOlcumu.tarla_id == tarla_id, UyduOlcumu.gosterge == gosterge,
                                     UyduOlcumu.kullanimda.is_(True))
    if baslangic:
        sorgu = sorgu.where(UyduOlcumu.goruntu_tarihi >= datetime.combine(baslangic, time.min, tzinfo=timezone.utc))
    if bitis:
        sorgu = sorgu.where(UyduOlcumu.goruntu_tarihi <= datetime.combine(bitis, time.max, tzinfo=timezone.utc))
    return [{"tarih": o.goruntu_tarihi.isoformat(timespec="seconds"), "kaynak": o.kaynak, "sahne": o.sahne_kimligi,
             "ortalama": o.ortalama, "en_dusuk": o.en_dusuk, "en_yuksek": o.en_yuksek,
             "gecerli_piksel_orani": o.gecerli_piksel_orani, "bulut_orani": o.bulut_orani,
             "on_isleme": o.on_isleme, "gecici": o.on_isleme == "grd"}
            for o in oturum.scalars(sorgu.order_by(UyduOlcumu.goruntu_tarihi)).all()]
