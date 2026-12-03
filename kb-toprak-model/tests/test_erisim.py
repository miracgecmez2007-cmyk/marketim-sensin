"""Çiftçi uçları: istemci anahtarı ve dakikalık istek sınırı."""

import pytest
from fastapi.testclient import TestClient

from app.erisim import IstekSayaci
from app.main import uygulama_olustur

ISTEMCI_1 = "kooperatif-anahtari-0001"
ISTEMCI_2 = "kooperatif-anahtari-0002"
YONETICI = "yonetici-anahtari-0123456789"
CIFTCI_UCLARI = ["/model/durum", "/tarlalar", "/oneriler/1", "/toprak-ornekleri/1", "/tarlalar/1/zaman-serisi"]


def _istemci(test_ayarlari, **degisen) -> TestClient:
    return TestClient(uygulama_olustur(test_ayarlari.model_copy(update=degisen)))


def test_gelistirmede_anahtar_tanimli_degilse_acik(test_ayarlari):
    c = _istemci(test_ayarlari)
    assert c.get("/model/durum").status_code == 200
    assert c.get("/saglik").json()["istemci_anahtari"] == "gerekmiyor (geliştirme)"


def test_uretimde_anahtar_tanimli_degilse_kapali(test_ayarlari):
    c = _istemci(test_ayarlari, ortam="uretim")
    for yol in CIFTCI_UCLARI:
        y = c.get(yol)
        assert y.status_code == 403 and "KBT_ISTEMCI_ANAHTARLARI" in y.json()["detail"], yol
    assert c.post("/oneriler", json={}).status_code in (403, 422)
    assert c.get("/saglik").status_code == 200
    assert "kapalı" in c.get("/saglik").json()["istemci_anahtari"]


def test_anahtar_tanimliysa_gerekir(test_ayarlari):
    c = _istemci(test_ayarlari, istemci_anahtarlari=f"{ISTEMCI_1}, {ISTEMCI_2},kisa", yonetici_anahtari=YONETICI)
    assert c.get("/saglik").json()["istemci_anahtari"] == "gerekli"
    for yol in CIFTCI_UCLARI:
        y = c.get(yol)
        assert y.status_code == 401 and "X-Istemci-Anahtari" in y.json()["detail"], yol
    assert c.get("/model/durum", headers={"X-Istemci-Anahtari": "yanlis-anahtar-000000"}).status_code == 401
    assert c.get("/model/durum", headers={"X-Istemci-Anahtari": "kisa"}).status_code == 401  # kısa anahtar geçersiz
    assert c.get("/model/durum", headers={"X-Istemci-Anahtari": ISTEMCI_1}).status_code == 200
    assert c.get("/model/durum", headers={"X-Istemci-Anahtari": ISTEMCI_2}).status_code == 200
    assert c.get("/model/durum", headers={"X-Yonetici-Anahtari": YONETICI}).status_code == 200  # yönetici de girer
    # İstemci anahtarı yönetici uçlarını AÇMAZ
    assert c.get("/model/surumler", headers={"X-Istemci-Anahtari": ISTEMCI_1}).status_code == 401


def test_istek_siniri_asilinca_429_ve_turkce_ileti(test_ayarlari):
    c = _istemci(test_ayarlari, istek_siniri_dakika=3)
    assert [c.get("/model/durum").status_code for _ in range(3)] == [200, 200, 200]
    y = c.get("/model/durum")
    assert y.status_code == 429
    assert "dakikada en fazla 3 istek" in y.json()["detail"]
    assert 1 <= int(y.headers["Retry-After"]) <= 60
    assert y.headers["content-type"] == "application/json; charset=utf-8"
    assert c.get("/saglik").status_code == 200  # sağlık denetimi sınırsız


def test_istek_siniri_istemci_basina_ayri(test_ayarlari):
    c = _istemci(test_ayarlari, istemci_anahtarlari=f"{ISTEMCI_1},{ISTEMCI_2}", istek_siniri_dakika=2)
    h1, h2 = {"X-Istemci-Anahtari": ISTEMCI_1}, {"X-Istemci-Anahtari": ISTEMCI_2}
    assert [c.get("/model/durum", headers=h1).status_code for _ in range(3)] == [200, 200, 429]
    assert c.get("/model/durum", headers=h2).status_code == 200


def test_uydurma_anahtarlarla_sinir_asilamaz(test_ayarlari):
    c = _istemci(test_ayarlari, istemci_anahtarlari=ISTEMCI_1, istek_siniri_dakika=2)
    kodlar = [c.get("/model/durum", headers={"X-Istemci-Anahtari": f"uydurma-anahtar-{i:06d}"}).status_code
              for i in range(3)]
    assert kodlar == [401, 401, 429]  # geçersiz anahtarlar aynı IP sayılır


def test_sayac_pencere_dolunca_yeniden_izin_verir():
    zaman = [1000.0]
    s = IstekSayaci(2, saat=lambda: zaman[0])
    assert s.izin("a") == (True, 0) and s.izin("a") == (True, 0)
    izin, bekle = s.izin("a")
    assert not izin and bekle == 60
    zaman[0] += 45
    assert s.izin("a") == (False, 15)
    zaman[0] += 15
    assert s.izin("a") == (True, 0)


@pytest.mark.parametrize("dakikada", [0, -1])
def test_sinir_kapatilabilir(dakikada):
    s = IstekSayaci(dakikada)
    assert all(s.izin("a")[0] for _ in range(1000))
