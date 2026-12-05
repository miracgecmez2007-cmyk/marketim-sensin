"""Yerel yönetim paneli: erişim kuralı, özet verisi, tarla serileri; panel hiçbir kaydı değiştirmez."""

import json
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.main import uygulama_olustur
from app.panel import son_uydu_calismasi, son_yedek
from app.tablolar import Tarla, UyduOlcumu

YONETICI = "yonetici-anahtari-0123456789"
SINIR = {"type": "Polygon", "coordinates": [[[35.30, 37.00], [35.303, 37.00], [35.303, 37.002], [35.30, 37.002],
                                             [35.30, 37.00]]]}
SIMDI = datetime(2026, 12, 4, 9, 0, 0)


def _panel(test_ayarlari, tmp_path, **degisen):
    ayarlar = test_ayarlari.model_copy(update={"log_klasoru": tmp_path / "logs", "yedek_klasoru": tmp_path / "yedekler",
                                               "panel_izinli_adresler": "testclient", **degisen})
    return TestClient(uygulama_olustur(ayarlar))


def _tarla(c, olcum=True) -> int:
    with c.app.state.oturum_fabrikasi() as s:
        t = Tarla(ad="ÖRNEK parsel", il="Adana", sinir_geojson=SINIR, alan_dekar=60.0)
        s.add(t)
        s.flush()
        if olcum:
            for i, (g, d) in enumerate([("ndvi", 0.41), ("ndvi", 0.45), ("vh_vv", 0.22)]):
                s.add(UyduOlcumu(tarla_id=t.id, kaynak="sentinel-1" if g == "vh_vv" else "sentinel-2", saglayici="sahte",
                                 sahne_kimligi=f"S{i}", goruntu_tarihi=datetime(2026, 11, 10 + i, tzinfo=timezone.utc),
                                 gosterge=g, ortalama=d, en_dusuk=d - .1, en_yuksek=d + .1, gecerli_piksel_orani=1.0,
                                 piksel_sayisi=600, bulut_orani=None if g == "vh_vv" else 4.0))
        s.commit()
        return t.id


def test_panel_yalniz_izinli_adresten_ya_da_yonetici_anahtariyla(test_ayarlari, tmp_path):
    kapali = _panel(test_ayarlari, tmp_path, panel_izinli_adresler="127.0.0.1,::1", yonetici_anahtari=YONETICI)
    for yol in ("/panel", "/panel/veri", "/panel/tarla/1"):
        y = kapali.get(yol)
        assert y.status_code == 403 and "yalnızca bu bilgisayardan" in y.json()["detail"], yol
    assert kapali.get("/panel/veri", headers={"X-Yonetici-Anahtari": "yanlis-anahtar-000000"}).status_code == 403
    assert kapali.get("/panel/veri", headers={"X-Yonetici-Anahtari": YONETICI}).status_code == 200
    acik = _panel(test_ayarlari, tmp_path)
    sayfa = acik.get("/panel")
    assert sayfa.status_code == 200 and sayfa.headers["content-type"] == "text/html; charset=utf-8"
    assert "KB TOPRAK Yönetim Paneli" in sayfa.text and "gübre" in acik.get("/panel/veri").json()["not"]
    assert acik.get("/", follow_redirects=False).headers["location"] == "/panel"


def test_panel_ozeti_bos_sistemde_anlasilir(test_ayarlari, tmp_path):
    v = _panel(test_ayarlari, tmp_path).get("/panel/veri").json()
    assert v["tarlalar"] == []
    assert v["uydu"]["durum"] == "yok" and v["yedek"]["durum"] == "yok"
    assert v["model"] == {"durum": "uyari", "surum": None, "sentetik": None}
    assert v["sema"]["durum"] == "tamam" and v["sema"]["mevcut"] == v["sema"]["son"]


def test_panel_tarla_ozeti_ve_serileri(test_ayarlari, tmp_path):
    c = _panel(test_ayarlari, tmp_path)
    tarla_id = _tarla(c)
    t = c.get("/panel/veri").json()["tarlalar"][0]
    assert t["olcum_sayisi"] == 3 and t["son_goruntu"] == "2026-11-12"
    assert t["son"]["ndvi"] == {"deger": 0.45, "tarih": "2026-11-11", "gecici": False} and t["son"]["ndmi"] is None
    d = c.get(f"/panel/tarla/{tarla_id}").json()
    assert d["sinir_geojson"] == SINIR and set(d["seriler"]) == {"ndvi", "ndre", "ndmi", "vv", "vh", "vh_vv"}
    assert [o["ortalama"] for o in d["seriler"]["ndvi"]] == [0.41, 0.45]  # tarihe göre sıralı
    assert d["seriler"]["ndre"] == []
    assert c.get("/panel/tarla/999").status_code == 404


def test_panel_hicbir_kaydi_degistirmez(test_ayarlari, tmp_path):
    c = _panel(test_ayarlari, tmp_path)
    tarla_id = _tarla(c)
    def anlik():  # bütün tabloların içeriği (SQLite ve PostgreSQL'de aynı şekilde)
        from sqlalchemy import inspect, text

        motor = c.app.state.motor
        with motor.connect() as b:
            return {t: b.execute(text(f'SELECT * FROM "{t}" ORDER BY 1')).all() for t in inspect(motor).get_table_names()}

    once = anlik()
    for yol in ("/panel", "/panel/veri", f"/panel/tarla/{tarla_id}"):
        assert c.get(yol).status_code == 200
    assert anlik() == once
    for yol in ("/panel/veri", f"/panel/tarla/{tarla_id}"):  # yalnızca GET
        assert c.post(yol).status_code == 405


def test_son_uydu_calismasi_logdan_okunur(tmp_path):
    log = tmp_path / "uydu.log"
    log.write_text(
        "2026-12-03 06:30:01 [INFO] Günlük uydu güncellemesi bitti: 1 tarla, 2 görüntü işlendi, 0 atlandı, 6 yeni ölçüm, 0 hata.\n"
        "2026-12-04 06:30:05 [INFO] Günlük uydu güncellemesi başladı (sağlayıcı: planetary-computer).\n"
        "2026-12-04 06:31:00 [INFO] Günlük uydu güncellemesi bitti: 1 tarla, 0 görüntü işlendi, 0 atlandı, 0 yeni ölçüm, 2 hata.\n",
        encoding="utf-8")
    s = son_uydu_calismasi(tmp_path, SIMDI)
    assert s["durum"] == "hata" and s["zaman"] == "2026-12-04T06:31" and "2 hata" in s["ozet"]
    log.write_text("2026-12-01 06:31:00 [INFO] Günlük uydu güncellemesi bitti: 1 tarla, 0 görüntü işlendi, 0 atlandı, "
                   "0 yeni ölçüm, 0 hata.\n", encoding="utf-8")
    assert son_uydu_calismasi(tmp_path, SIMDI)["durum"] == "uyari"  # 36 saatten eski
    log.write_text("bozuk satır\n", encoding="utf-8")
    assert son_uydu_calismasi(tmp_path, SIMDI)["durum"] == "yok"


def test_son_yedek_bilgisi(tmp_path):
    def yedek(ad, bilgi):
        k = tmp_path / ad
        k.mkdir()
        (k / "bilgi.json").write_text(json.dumps(bilgi), encoding="utf-8")

    yedek("20261203_060000", {"kayit_sayilari": {"a": 1}, "model_dosyasi": 1, "hatalar": []})
    yedek("20261204_060000", {"kayit_sayilari": {"a": 5, "b": 7}, "model_dosyasi": 3, "hatalar": []})
    (tmp_path / "elle_alinan").mkdir()
    s = son_yedek(tmp_path, SIMDI)
    assert s["durum"] == "tamam" and s["kayit"] == 12 and s["yedek_sayisi"] == 2 and s["saat_once"] == 3.0
    yedek("20261204_070000", {"hatalar": ["disk dolu"]})
    assert son_yedek(tmp_path, SIMDI)["durum"] == "hata"
    assert son_yedek(tmp_path, SIMDI + timedelta(days=3))["durum"] == "hata"
    assert son_yedek(tmp_path / "yok", SIMDI)["durum"] == "yok"
