"""Uydu geçiş takvimi (internetsiz): yörünge verisi önbelleği, geçiş hesabı, tarama şeridi kuralları, API.

Yörünge verileri 10 Aralık 2026'da Celestrak'tan alınan gerçek kayıtlardır. Beklenen geçişler, aynı yörüngelerin
10 Kasım – 9 Aralık 2026 gerçek çekimleriyle karşılaştırılarak doğrulanmıştır (optik 18/18, radar 15/15).
"""

import time
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import uygulama_olustur
from app.tablolar import Tarla
from uydu.gecis import (Gecis, gecisleri_hesapla, goruntu_alabilir, gunes_yuksekligi, tarla_takvimi, tle_ayikla,
                        tle_yukle)

TLE = {
    "SENTINEL-1C": ("1 62261U 24235A   26344.22403506  .00000292  00000+0  71687-4 0  9999",
                    "2 62261  98.1822 349.0150 0001263  90.4910 269.6434 14.59199227107085"),
    "SENTINEL-1D": ("1 66315U 25251A   26343.98418591  .00000083  00000+0  27218-4 0  9993",
                    "2 66315  98.1817 348.8323 0001178  85.8007 274.3327 14.59201052 58362"),
    "SENTINEL-2A": ("1 40697U 15028A   26344.29844233  .00000063  00000+0  40816-4 0  9997",
                    "2 40697  98.5653  56.5640 0001247  94.1012 266.0314 14.30823482598910"),
    "SENTINEL-2B": ("1 42063U 17013A   26344.29145470 -.00000064  00000+0 -75957-5 0  9997",
                    "2 42063  98.5700  56.5561 0001181  94.5612 265.5706 14.30819241509820"),
    "SENTINEL-2C": ("1 60989U 24157A   26344.18651899  .00000108  00000+0  57754-4 0  9997",
                    "2 60989  98.5704  56.4506 0001159 109.6083 250.5225 14.30820442118151"),
}
CUKUROVA = (36.78, 35.37)
BASLANGIC = datetime(2026, 12, 10, 15, 0, tzinfo=timezone.utc)
SINIR = {"type": "Polygon", "coordinates": [[[35.3683, 36.7791], [35.3717, 36.7791], [35.3717, 36.7809],
                                             [35.3683, 36.7809], [35.3683, 36.7791]]]}


def _tle_klasoru(klasor):
    klasor.mkdir(parents=True, exist_ok=True)
    for ad, (s1, s2) in TLE.items():
        (klasor / f"{ad}.txt").write_text(f"{ad}\n{s1}\n{s2}\n", encoding="utf-8")
    return klasor


def test_tle_ayikla():
    s1, s2 = TLE["SENTINEL-2A"]
    assert tle_ayikla(f"SENTINEL-2A\n{s1}\n{s2}\n") == (s1, s2)
    assert tle_ayikla("No GP data found") is None


def test_tle_onbellegi_gunde_bir_kez_indirir_ve_internetsizken_eski_kaydi_kullanir(tmp_path):
    indirilen = []

    def indir(adres):
        indirilen.append(adres)
        ad = adres.split("NAME=")[1].split("&")[0]
        return "{}\n{}\n{}\n".format(ad, *TLE.get(ad, TLE["SENTINEL-2A"]))

    tle = tle_yukle(tmp_path, indir=indir)
    assert len(indirilen) == 5 and set(tle) == set(TLE)
    tle_yukle(tmp_path, indir=indir)
    assert len(indirilen) == 5  # 24 saat dolmadan yeniden indirilmez

    def kopuk(adres):
        raise ConnectionError("internet yok")

    eski = time.time() + 2 * 86400  # iki gün sonrası: kayıtlar eskidi
    assert set(tle_yukle(tmp_path, simdi=eski, indir=kopuk)) == set(TLE)  # indirilemedi → eski kayıt
    assert tle_yukle(tmp_path / "bos", internet=False) == {}


def test_bilinen_gecisler_dogru_hesaplanir():
    """Gerçek çekim düzeniyle doğrulanmış iki geçiş: Sentinel-2A gündüz, Sentinel-1C akşam."""
    g = gecisleri_hesapla(TLE, *CUKUROVA, BASLANGIC, gun=14)
    s2a = next(x for x in g if x.uydu == "SENTINEL-2A")
    assert s2a.zaman.strftime("%Y-%m-%d %H:%M") in ("2026-12-12 08:29", "2026-12-12 08:30")
    assert s2a.uzaklik_km == pytest.approx(96, abs=5) and s2a.yon == "inen" and s2a.gunduz
    s1c = next(x for x in g if x.uydu == "SENTINEL-1C")
    assert s1c.zaman.strftime("%Y-%m-%d %H:%M") in ("2026-12-15 15:33", "2026-12-15 15:34")
    assert s1c.taraf == "sağ" and 345 <= s1c.uzaklik_km <= 620 and s1c.yon == "çıkan" and not s1c.gunduz
    assert all(goruntu_alabilir(x) for x in g)
    assert [x.zaman for x in g] == sorted(x.zaman for x in g)
    # Sentinel-2 her 2-3 günde, Sentinel-1 haftada birkaç kez: 14 günde makul sayıda geçiş
    assert 8 <= sum(x.tur == "optik" for x in g) <= 16 and 6 <= sum(x.tur == "radar" for x in g) <= 16


def test_tarama_seridi_kurallari():
    an = BASLANGIC

    def g(cihaz, km, taraf="sağ", yon="inen", gunduz=True):
        return Gecis("X", "optik" if cihaz == "sentinel-2" else "radar", cihaz, an, km, taraf, yon, gunduz)

    assert goruntu_alabilir(g("sentinel-2", 120))
    assert not goruntu_alabilir(g("sentinel-2", 200))  # şeridin dışında
    assert not goruntu_alabilir(g("sentinel-2", 50, yon="çıkan", gunduz=False))  # gece geçişi: optik görüntü yok
    assert goruntu_alabilir(g("sentinel-1", 450))
    assert not goruntu_alabilir(g("sentinel-1", 450, taraf="sol"))  # radar sağa bakar
    assert not goruntu_alabilir(g("sentinel-1", 100))  # izdüşüme çok yakın


def test_gunes_yuksekligi():
    adana = 36.78, 35.37
    assert gunes_yuksekligi(*adana, datetime(2026, 12, 15, 15, 33, tzinfo=timezone.utc)) < 0  # 18:33, gece
    assert gunes_yuksekligi(*adana, datetime(2026, 12, 15, 3, 42, tzinfo=timezone.utc)) < 0  # 06:42, gün doğmadı
    assert 25 < gunes_yuksekligi(*adana, datetime(2026, 12, 15, 8, 30, tzinfo=timezone.utc)) < 32
    assert gunes_yuksekligi(*adana, datetime(2026, 6, 21, 9, 40, tzinfo=timezone.utc)) == pytest.approx(76.7, abs=1)


def test_tarla_takvimi_ozeti():
    t = tarla_takvimi(TLE, SINIR, BASLANGIC, 14)
    assert t["sonraki"]["optik"]["uydu"] == "SENTINEL-2A"
    assert t["sonraki"]["optik"]["zaman_yerel"].startswith("2026-12-12T11:")  # Türkiye saati
    assert t["sonraki"]["radar"]["cihaz"] == "sentinel-1"
    assert "SENTINEL-1A" not in t["uydular"] and t["eksik_uydular"] == []
    assert "çekim planına" in t["not"]


def test_api_gecis_takvimi(test_ayarlari, tmp_path):
    ayarlar = test_ayarlari.model_copy(update={"uydu_tle_klasoru": _tle_klasoru(tmp_path / "tle"), "uydu_tle_internet": False,
                                               "panel_izinli_adresler": "testclient"})
    c = TestClient(uygulama_olustur(ayarlar))
    with c.app.state.oturum_fabrikasi() as s:
        t = Tarla(ad="ÖRNEK", il="Adana", sinir_geojson=SINIR, alan_dekar=60.0)
        s.add(t)
        s.commit()
        tarla_id = t.id
    y = c.get(f"/tarlalar/{tarla_id}/gecisler")
    assert y.status_code == 200
    v = y.json()
    assert v["tarla_adi"] == "ÖRNEK" and v["sonraki"]["optik"] and v["sonraki"]["radar"] and v["gecisler"]
    assert c.get(f"/panel/tarla/{tarla_id}/gecisler").status_code == 200
    assert c.get("/tarlalar/999/gecisler").status_code == 404
    # Yörünge verisi hiç yoksa anlaşılır hata
    bos = TestClient(uygulama_olustur(ayarlar.model_copy(update={"uydu_tle_klasoru": tmp_path / "yok"})))
    with bos.app.state.oturum_fabrikasi() as s:
        s.add(Tarla(ad="B", il=None, sinir_geojson=SINIR, alan_dekar=60.0))
        s.commit()
    y = bos.get("/tarlalar/1/gecisler")
    assert y.status_code == 503 and "yörünge verisi" in y.json()["detail"]
