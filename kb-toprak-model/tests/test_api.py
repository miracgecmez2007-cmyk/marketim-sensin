"""7. adım testleri: API uçları, yönetici anahtarı ve Türkçe hata iletileri."""

import pytest
from fastapi.testclient import TestClient

from app.main import uygulama_olustur
from ml.sentetik_veri import SentetikAyarlar, sentetik_veri_uret, veritabanina_yaz

ANAHTAR = "test-anahtari-0123456789"
Y = {"X-Yonetici-Anahtari": ANAHTAR}
ANALIZ = dict(kaynak="sentetik", bolge="Akdeniz", il="Adana", urun="Pamuk", ph=7.7, organik_madde_yuzde=1.5,
              toplam_azot_yuzde=0.09, fosfor_mg_kg=12.0, potasyum_mg_kg=330.0, nem_yuzde=18.0, ec_ds_m=0.7, kirec_yuzde=14.0)


@pytest.fixture()
def api(test_ayarlari):
    """Yönetici anahtarı açık, sentetik verisi yüklü uygulama (henüz aktif model yok)."""
    ayarlar = test_ayarlari.model_copy(update={"yonetici_anahtari": ANAHTAR})
    c = TestClient(uygulama_olustur(ayarlar))
    with c.app.state.oturum_fabrikasi() as s:
        veritabanina_yaz(s, sentetik_veri_uret(SentetikAyarlar(adet=1200, tohum=17)))
    return c


@pytest.fixture()
def aktif_api(api):
    """v1 eğitilmiş ve API üzerinden onaylanmış."""
    assert api.post("/model/kontrol", json={"zorla": True}, headers=Y).json()["surum"] == "v1"
    assert api.post("/model/onayla", json={"surum": "v1", "kisi": "Test Uzmanı"}, headers=Y).status_code == 200
    return api


def test_yonetici_uclari_anahtarsiz_kapali(istemci):
    # Anahtar ayarlanmamış: uçlar tamamen kapalı
    assert istemci.get("/saglik").json()["yonetici_uclari"] == "kapali"
    for yol in ("/guvenli-sinirlar", "/doz-onerileri", "/model/surumler", "/model/inceleme"):
        y = istemci.get(yol, headers=Y)
        assert y.status_code == 403 and "kapalı" in y.json()["detail"]
    assert istemci.post("/model/onayla", json={"surum": "v1", "kisi": "Biri"}, headers=Y).status_code == 403


def test_yanlis_veya_eksik_anahtar_reddedilir(api):
    assert api.get("/saglik").json()["yonetici_uclari"] == "acik"
    assert api.get("/model/surumler").status_code == 401
    assert api.get("/model/surumler", headers={"X-Yonetici-Anahtari": "yanlis"}).status_code == 401
    assert api.get("/model/surumler", headers=Y).status_code == 200
    assert api.get("/model/surumler").headers["content-type"] == "application/json; charset=utf-8"


def test_kisa_anahtar_ucları_acmaz(test_ayarlari):
    c = TestClient(uygulama_olustur(test_ayarlari.model_copy(update={"yonetici_anahtari": "kisa"})))
    assert c.get("/model/surumler", headers={"X-Yonetici-Anahtari": "kisa"}).status_code == 403


def test_turkce_dogrulama_iletileri(api):
    y = api.post("/oneriler", json={**ANALIZ, "ph": 70, "bolge": "Avrupa"})
    assert y.status_code == 422
    govde = y.json()
    alanlar = {h["alan"]: h["ileti"] for h in govde["hatalar"]}
    assert alanlar["ph"] == "en fazla 10 olmalı"
    assert y.headers["content-type"] == "application/json; charset=utf-8"
    assert api.get("/saglik").headers["content-type"] == "application/json; charset=utf-8"
    assert alanlar["bolge"].startswith("şu değerlerden biri olmalı")
    assert govde["detail"].startswith("Girdi hatalı")
    eksik = api.post("/oneriler", json={k: v for k, v in ANALIZ.items() if k != "urun"}).json()
    assert {"alan": "urun", "ileti": "zorunlu alan eksik"} in eksik["hatalar"]


def test_model_yonetimi_ve_rapor(aktif_api):
    api = aktif_api
    s = api.get("/model/surumler", headers=Y).json()
    assert s[0]["surum"] == "v1" and s[0]["durum"] == "aktif" and s[0]["onaylayan"] == "Test Uzmanı"
    rapor = api.get("/model/surumler/v1/rapor", headers=Y)
    assert rapor.status_code == 200 and "değerlendirme raporu" in rapor.text and "SENTETİK" in rapor.text
    assert api.get("/model/surumler/v9/rapor", headers=Y).status_code == 404
    # Aktif sürüm yeniden onaylanamaz: anlaşılır 409
    y = api.post("/model/onayla", json={"surum": "v1", "kisi": "Test Uzmanı"}, headers=Y)
    assert y.status_code == 409 and "aktif" in y.json()["detail"]
    # Eşik dolmadan kontrol
    assert api.post("/model/kontrol", json={}, headers=Y).json()["egitildi"] is False
    # Zorla: v2 eğitilir, karara göre aday veya reddedildi; v1 aktif kalır
    v2 = api.post("/model/kontrol", json={"zorla": True}, headers=Y).json()
    assert v2["surum"] == "v2" and v2["durum"] in ("aday", "reddedildi")
    if v2["durum"] == "aday":
        assert api.post("/model/reddet", json={"surum": "v2", "kisi": "Test Uzmanı", "neden": "sahada denenmedi"},
                        headers=Y).status_code == 200
    assert api.get("/saglik").json()["aktif_model"] == "v1"
    # Arşivde sürüm yok: geri dönüş yapılamaz
    assert api.post("/model/geri-don", json={"surum": "v2", "kisi": "Test Uzmanı"}, headers=Y).status_code == 409


def test_oneri_kayit_ve_okuma(aktif_api):
    api = aktif_api
    o = api.post("/oneriler", json=ANALIZ).json()
    kayit = api.get(f"/oneriler/{o['oneri_id']}").json()
    assert kayit["model_surumu"] == "v1" and kayit["ihtiyac"] == o["ihtiyac"] and kayit["uzmana_danisin"]
    assert api.get("/oneriler/999999").status_code == 404
    ornek = api.get(f"/toprak-ornekleri/{o['ornek_id']}").json()
    assert ornek["urun"] == "Pamuk" and ornek["ph"] == 7.7
    assert api.get("/toprak-ornekleri/999999").status_code == 404


def test_hasat_sonucu_kurallari(aktif_api):
    api = aktif_api
    o = api.post("/oneriler", json=ANALIZ).json()
    temel = dict(ornek_id=o["ornek_id"], oneri_id=o["oneri_id"], kaynak="sentetik", urun="Pamuk", sezon="2027",
                 verim_kg_da=485, oneri_uygulandi=True, kontrol_verim_kg_da=470)
    assert api.post("/hasat-sonuclari", json=temel).status_code == 201
    hatalar = [
        ({"ornek_id": 999999}, "bulunamadı"),
        ({"urun": "Buğday"}, "aynı olmalı"),
        ({"kaynak": "gercek"}, "birbirine bağlanamaz"),
        ({"oneri_uygulandi": False}, "yalnızca öneri uygulandıysa"),
    ]
    for degisen, ileti in hatalar:
        y = api.post("/hasat-sonuclari", json={**temel, **degisen})
        assert y.status_code == 422 and ileti in y.json()["detail"], (degisen, y.json())
    assert api.post("/hasat-sonuclari", json={**temel, "verim_kg_da": -5}).status_code == 422


def test_uzman_tablolari_ve_miktar(aktif_api):
    api = aktif_api
    sinir = dict(urun="Pamuk", besin="N", ust_sinir_kg_da=9, kaynak_belge="Test sınır tablosu", onaylayan="Test Uzmanı",
                 onay_tarihi="2026-12-01")
    assert api.post("/guvenli-sinirlar", json=sinir, headers=Y).status_code == 201
    assert api.post("/guvenli-sinirlar", json=sinir, headers=Y).status_code == 409  # aynı ürün+besin
    assert api.post("/guvenli-sinirlar", json={**sinir, "besin": "K2O", "onaylayan": "x"}, headers=Y).status_code == 422
    doz = dict(urun="Pamuk", besin="N", kg_da=12, kaynak_belge="Test doz", onaylayan="Test Uzmanı", onay_tarihi="2026-12-01")
    # Sınırı aşan doz girişte reddedilir (öneri anındaki kırpma ayrıca test_guvenlik'te sınanır)
    y = api.post("/doz-onerileri", json={**doz, "sinif": "yuksek"}, headers=Y)
    assert y.status_code == 422 and "aşıyor" in y.json()["detail"]
    for sinif in ("dusuk", "orta", "yuksek"):
        assert api.post("/doz-onerileri", json={**doz, "sinif": sinif, "kg_da": 8}, headers=Y).status_code == 201
    assert len(api.get("/doz-onerileri", headers=Y).json()) == 3
    o = api.post("/oneriler", json=ANALIZ).json()
    if o["ihtiyac"]["azot_ihtiyaci"] != "belirsiz":
        n = o["miktarlar_kg_da"]["N"]
        assert n["kg_da"] == 8 and not n["kirpildi"] and n["sinir_kg_da"] == 9 and n["birim"] == "kg/dönüm saf besin"
    # Sınır silinince miktar verilmez
    sinir_id = api.get("/guvenli-sinirlar", headers=Y).json()[0]["id"]
    assert api.delete(f"/guvenli-sinirlar/{sinir_id}", headers=Y).status_code == 200
    assert api.delete(f"/guvenli-sinirlar/{sinir_id}", headers=Y).status_code == 404
    assert api.post("/oneriler", json=ANALIZ).json()["miktarlar_kg_da"] is None


def test_inceleme_listesi(aktif_api):
    api = aktif_api
    o = api.post("/oneriler", json=ANALIZ).json()
    api.post("/geri-bildirimler", json={"oneri_id": o["oneri_id"], "kaynak": "sentetik", "sonuc": "yaramadi", "notlar": "verim düştü"})
    liste = api.get("/model/inceleme", headers=Y).json()
    assert any(r["oneri_id"] == o["oneri_id"] and r["notlar"] == "verim düştü" for r in liste)


def test_api_belgesi_acilir(api):
    y = api.get("/openapi.json")
    assert y.status_code == 200
    yollar = set(y.json()["paths"])
    for yol in ("/oneriler", "/geri-bildirimler", "/hasat-sonuclari", "/guvenli-sinirlar", "/doz-onerileri",
                "/model/onayla", "/model/geri-don", "/model/reddet", "/model/kontrol", "/model/inceleme"):
        assert yol in yollar
