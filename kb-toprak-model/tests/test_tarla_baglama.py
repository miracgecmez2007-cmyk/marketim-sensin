"""Toprak analizine tarla seçimi: analiz bir tarlaya bağlanır, öneride uydu özeti yalnızca bilgi olarak döner."""

from datetime import date, datetime, timedelta, timezone

from app.tablolar import Tarla, ToprakOrnegi, UyduOlcumu
from tests.test_api import ANALIZ, ANAHTAR, Y, aktif_api, api  # noqa: F401  (fixture'lar)

SINIR = {"type": "Polygon", "coordinates": [[[35.300, 37.000], [35.303, 37.000], [35.303, 37.002],
                                             [35.300, 37.002], [35.300, 37.000]]]}


def _tarla_ve_olcum(istemci, ndvi=0.61, gun_once=5) -> int:
    with istemci.app.state.oturum_fabrikasi() as s:
        tarla = Tarla(ad="Deneme parseli", il="Adana", sinir_geojson=SINIR, alan_dekar=60.0)
        s.add(tarla)
        s.flush()
        s.add(UyduOlcumu(tarla_id=tarla.id, kaynak="sentinel-2", saglayici="sahte", sahne_kimligi="S2_TEST",
                         goruntu_tarihi=datetime.now(timezone.utc) - timedelta(days=gun_once), gosterge="ndvi",
                         ortalama=ndvi, en_dusuk=ndvi - 0.1, en_yuksek=ndvi + 0.1, gecerli_piksel_orani=1.0,
                         piksel_sayisi=600, bulut_orani=3.0))
        s.commit()
        return tarla.id


def test_tarla_listesi(api):
    assert api.get("/tarlalar").json() == []
    tarla_id = _tarla_ve_olcum(api)
    assert api.get("/tarlalar").json() == [
        {"id": tarla_id, "ad": "Deneme parseli", "il": "Adana", "alan_dekar": 60.0, "aktif": True}]


def test_oneri_tarlaya_baglanir_ve_uydu_ozeti_yalniz_bilgi(aktif_api):
    tarla_id = _tarla_ve_olcum(aktif_api)
    tarlasiz = aktif_api.post("/oneriler", json=ANALIZ).json()
    tarlali = aktif_api.post("/oneriler", json={**ANALIZ, "tarla_id": tarla_id}).json()
    assert tarlasiz["uydu"] is None
    assert tarlali["uydu"]["tarla_id"] == tarla_id
    assert tarlali["uydu"]["son_30_gun"]["ndvi"] == 0.61
    assert tarlali["uydu"]["son_30_gun"]["vv"] is None  # radar ölçümü yok
    assert "değiştirmez" in tarlali["uydu"]["not"]
    # Uydu bilgisi öneriyi değiştirmez: aynı analiz → aynı ihtiyaç, güven ve miktar
    for alan in ("ihtiyac", "guven", "miktarlar_kg_da", "iyilestirmeler"):
        assert tarlali[alan] == tarlasiz[alan]
    kayit = aktif_api.get(f"/toprak-ornekleri/{tarlali['ornek_id']}").json()
    assert kayit["tarla_id"] == tarla_id
    assert aktif_api.get(f"/toprak-ornekleri/{tarlasiz['ornek_id']}").json()["tarla_id"] is None


def test_eski_uydu_olcumu_ozete_girmez(aktif_api):
    tarla_id = _tarla_ve_olcum(aktif_api, gun_once=45)
    y = aktif_api.post("/oneriler", json={**ANALIZ, "tarla_id": tarla_id}).json()
    assert y["uydu"]["son_30_gun"]["ndvi"] is None


def test_olmayan_tarla_turkce_reddedilir_ve_kayit_acilmaz(aktif_api):
    with aktif_api.app.state.oturum_fabrikasi() as s:
        once = s.query(ToprakOrnegi).count()
    y = aktif_api.post("/oneriler", json={**ANALIZ, "tarla_id": 999})
    assert y.status_code == 422 and "999 numaralı tarla bulunamadı" in y.json()["detail"]
    with aktif_api.app.state.oturum_fabrikasi() as s:
        assert s.query(ToprakOrnegi).count() == once


def test_kayitli_analiz_sonradan_baglanir_ve_bag_kaldirilir(aktif_api):
    tarla_id = _tarla_ve_olcum(aktif_api)
    ornek_id = aktif_api.post("/oneriler", json=ANALIZ).json()["ornek_id"]
    yol = f"/toprak-ornekleri/{ornek_id}/tarla"
    assert aktif_api.put(yol, json={"tarla_id": tarla_id}).status_code == 401  # yönetici anahtarı gerekir
    y = aktif_api.put(yol, json={"tarla_id": tarla_id}, headers=Y)
    assert y.status_code == 200 and "bağlandı" in y.json()["ileti"]
    assert aktif_api.get(f"/toprak-ornekleri/{ornek_id}").json()["tarla_id"] == tarla_id
    assert aktif_api.put(yol, json={"tarla_id": 999}, headers=Y).status_code == 422
    assert aktif_api.put("/toprak-ornekleri/99999/tarla", json={"tarla_id": tarla_id}, headers=Y).status_code == 404
    y = aktif_api.put(yol, json={"tarla_id": None}, headers=Y)
    assert y.status_code == 200 and "kaldırıldı" in y.json()["ileti"]
    assert aktif_api.get(f"/toprak-ornekleri/{ornek_id}").json()["tarla_id"] is None


def test_gecersiz_tarla_numarasi(api):
    y = api.post("/oneriler", json={**ANALIZ, "tarla_id": 0})
    assert y.status_code == 422 and any(h["alan"] == "tarla_id" for h in y.json()["hatalar"])
