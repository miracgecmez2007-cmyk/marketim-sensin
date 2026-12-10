"""Yerel yönetim paneli için veri: sistem durumu, tarlalar ve uydu zaman serileri.

Panel yalnızca OKUR; hiçbir kaydı değiştirmez. Erişim: bu bilgisayardan (127.0.0.1) ya da yönetici anahtarıyla.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select

from app.config import Ayarlar
from app.sabitler import UYDU_GOSTERGELERI

UYDU_BITTI = re.compile(
    r"^(?P<zaman>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) \[\w+\] Günlük uydu güncellemesi bitti: (?P<ozet>.*)$")
HATA_SAYISI = re.compile(r"(\d+) hata")
YEDEK_KLASORU = re.compile(r"^\d{8}_\d{6}$")
# Bu süreden eski yedek ya da uydu çalışması "uyarı" sayılır (günlük görev + bilgisayar kapalı kalabilir)
GECIKME_SAAT = 36


def _saat_once(zaman: datetime, simdi: datetime) -> float:
    return round((simdi - zaman).total_seconds() / 3600, 1)


def son_uydu_calismasi(log_klasoru: Path, simdi: datetime) -> dict:
    """logs/uydu.log içindeki son "güncellemesi bitti" satırı."""
    dosya = Path(log_klasoru) / "uydu.log"
    if not dosya.exists():
        return {"durum": "yok", "ileti": "Uydu güncellemesi henüz hiç çalışmamış."}
    son = None
    for satir in dosya.read_text(encoding="utf-8", errors="replace").splitlines():
        eslesme = UYDU_BITTI.match(satir.strip())
        if eslesme:
            son = eslesme
    if son is None:
        return {"durum": "yok", "ileti": "Günlükte tamamlanmış bir uydu güncellemesi yok."}
    zaman = datetime.strptime(son["zaman"], "%Y-%m-%d %H:%M:%S")
    hata = int(HATA_SAYISI.search(son["ozet"]).group(1)) if HATA_SAYISI.search(son["ozet"]) else 0
    saat = _saat_once(zaman, simdi)
    durum = "hata" if hata else ("uyari" if saat > GECIKME_SAAT else "tamam")
    return {"durum": durum, "zaman": zaman.isoformat(timespec="minutes"), "saat_once": saat, "ozet": son["ozet"]}


def son_yedek(yedek_klasoru: Path, simdi: datetime) -> dict:
    """yedekler/ içindeki en yeni yedeğin bilgi.json dosyası."""
    klasor = Path(yedek_klasoru)
    adaylar = sorted((k for k in klasor.iterdir() if k.is_dir() and YEDEK_KLASORU.match(k.name)), reverse=True) \
        if klasor.exists() else []
    if not adaylar:
        return {"durum": "yok", "ileti": "Henüz yedek alınmamış (python -m araclar.yedekle)."}
    en_yeni = adaylar[0]
    zaman = datetime.strptime(en_yeni.name, "%Y%m%d_%H%M%S")
    try:
        bilgi = json.loads((en_yeni / "bilgi.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        bilgi = {"hatalar": ["bilgi.json okunamadı"]}
    hatalar = bilgi.get("hatalar") or []
    saat = _saat_once(zaman, simdi)
    durum = "hata" if hatalar else ("uyari" if saat > GECIKME_SAAT else "tamam")
    return {"durum": durum, "zaman": zaman.isoformat(timespec="minutes"), "saat_once": saat,
            "kayit": sum((bilgi.get("kayit_sayilari") or {}).values()), "model_dosyasi": bilgi.get("model_dosyasi"),
            "yedek_sayisi": len(adaylar), "hatalar": hatalar}


def panel_ozeti(oturum, ayarlar: Ayarlar, motor, simdi: datetime | None = None) -> dict:
    from app.db import sema_durumu
    from app.tablolar import Tarla, UyduOlcumu
    from ml.dongu import aktif_surum

    simdi = simdi or datetime.now()
    aktif = aktif_surum(oturum)
    try:
        sema = sema_durumu(motor)
        sema_bilgi = {"durum": "tamam" if sema["mevcut"] == sema["son"] else "uyari",
                      "mevcut": sema["mevcut"], "son": sema["son"]}
    except Exception as hata:  # noqa: BLE001
        sema_bilgi = {"durum": "hata", "ileti": str(hata)[:200]}

    kullanimda = UyduOlcumu.kullanimda.is_(True)
    sayilar = dict(oturum.execute(select(UyduOlcumu.tarla_id, func.count()).where(kullanimda).group_by(UyduOlcumu.tarla_id)).all())
    son_tarihler = dict(oturum.execute(
        select(UyduOlcumu.tarla_id, func.max(UyduOlcumu.goruntu_tarihi)).where(kullanimda).group_by(UyduOlcumu.tarla_id)).all())
    tarlalar = []
    for t in oturum.scalars(select(Tarla).order_by(Tarla.id)).all():
        son = {}
        for g in ("ndvi", "ndmi", "vh_vv"):
            o = oturum.scalars(select(UyduOlcumu).where(UyduOlcumu.tarla_id == t.id, UyduOlcumu.gosterge == g, kullanimda)
                               .order_by(UyduOlcumu.goruntu_tarihi.desc()).limit(1)).first()
            son[g] = {"deger": round(o.ortalama, 3), "tarih": o.goruntu_tarihi.date().isoformat(),
                      "gecici": o.on_isleme == "grd"} if o else None
        st = son_tarihler.get(t.id)
        tarlalar.append({"id": t.id, "ad": t.ad, "il": t.il, "alan_dekar": t.alan_dekar, "aktif": t.aktif,
                         "sinir_geojson": t.sinir_geojson,
                         "olcum_sayisi": sayilar.get(t.id, 0), "son_goruntu": st.date().isoformat() if st else None,
                         "son": son})

    return {
        "olusturma": simdi.isoformat(timespec="seconds"),
        "ortam": ayarlar.ortam,
        "model": {"durum": "tamam" if aktif else "uyari", "surum": aktif.surum if aktif else None,
                  "sentetik": bool(aktif.sentetik_veriyle) if aktif else None},
        "uydu": son_uydu_calismasi(ayarlar.log_klasoru, simdi),
        "yedek": son_yedek(ayarlar.yedek_klasoru, simdi),
        "sema": sema_bilgi,
        "tarlalar": tarlalar,
        "not": "Panel yalnızca bilgi gösterir. Uydu değerleri gübre miktarı belirlemez; karar için ürün etiketi ve "
               "ziraat mühendisi görüşü esastır.",
    }


def tarla_serileri(oturum, tarla) -> dict:
    from uydu.kayit import zaman_serisi

    return {
        "id": tarla.id, "ad": tarla.ad, "il": tarla.il, "alan_dekar": tarla.alan_dekar,
        "sinir_geojson": tarla.sinir_geojson,
        "seriler": {g: [{k: o[k] for k in ("tarih", "ortalama", "en_dusuk", "en_yuksek", "bulut_orani", "gecici")}
                        for o in zaman_serisi(oturum, tarla.id, g)] for g in UYDU_GOSTERGELERI},
    }
