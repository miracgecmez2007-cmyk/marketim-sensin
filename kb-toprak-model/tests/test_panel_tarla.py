"""Panelden tarla ekleme ve uydu verisini başlatma: yerel erişim, özel başlık (CSRF), doğrulama, arka plan işi."""

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.main import uygulama_olustur
from app.tablolar import Tarla, UyduOlcumu
from tests.test_radar_grd import _radar, _s1
from tests.test_uydu import SahteKaynak
from uydu.islem import S1_KOLEKSIYON

YONETICI = "yonetici-anahtari-0123456789"
P = {"X-KBT-Panel": "1"}
KARE = {"type": "Polygon", "coordinates": [[[35.37, 36.77], [35.375, 36.77], [35.375, 36.775], [35.37, 36.775], [35.37, 36.77]]]}


def _panel(test_ayarlari, tmp_path, **degisen):
    ayarlar = test_ayarlari.model_copy(update={"panel_izinli_adresler": "testclient", "log_klasoru": tmp_path / "logs", **degisen})
    return TestClient(uygulama_olustur(ayarlar))


def test_panelden_tarla_eklenir_ve_ozette_siniriyla_gorunur(test_ayarlari, tmp_path):
    c = _panel(test_ayarlari, tmp_path)
    y = c.post("/panel/tarlalar", json={"ad": "Kuzey parsel", "il": "Adana", "sinir_geojson": KARE}, headers=P)
    assert y.status_code == 201
    v = y.json()
    assert v["ad"] == "Kuzey parsel" and 240 < v["alan_dekar"] < 255  # 0,005° × 0,005° Adana'da ≈ 556 m × 445 m ≈ 247,5 dönüm
    t = c.get("/panel/veri").json()["tarlalar"][0]
    assert t["id"] == v["id"] and t["sinir_geojson"] == KARE


def test_ayni_ad_ve_gecersiz_sinir_turkce_reddedilir(test_ayarlari, tmp_path):
    c = _panel(test_ayarlari, tmp_path)
    assert c.post("/panel/tarlalar", json={"ad": "A", "sinir_geojson": KARE}, headers=P).status_code == 201
    y = c.post("/panel/tarlalar", json={"ad": "A", "sinir_geojson": KARE}, headers=P)
    assert y.status_code == 409 and "zaten kayıtlı" in y.json()["detail"]
    kelebek = {"type": "Polygon", "coordinates": [[[35.37, 36.77], [35.375, 36.775], [35.375, 36.77], [35.37, 36.775], [35.37, 36.77]]]}
    y = c.post("/panel/tarlalar", json={"ad": "B", "sinir_geojson": kelebek}, headers=P)
    assert y.status_code == 422 and "geçersiz" in str(y.json())
    with c.app.state.oturum_fabrikasi() as s:
        assert s.scalar(select(func.count()).select_from(Tarla)) == 1


def test_ozel_baslik_olmadan_kayit_yapilmaz(test_ayarlari, tmp_path):
    """Başka bir sitenin tarayıcı üzerinden gönderdiği istek (özel başlık yok) reddedilir."""
    c = _panel(test_ayarlari, tmp_path)
    y = c.post("/panel/tarlalar", json={"ad": "Saldırı", "sinir_geojson": KARE})
    assert y.status_code == 403 and "yönetim panelinden" in y.json()["detail"]
    assert c.post("/panel/tarla/1/uydu-guncelle").status_code == 403


def test_baska_bilgisayardan_anahtarsiz_kayit_yapilmaz(test_ayarlari, tmp_path):
    c = _panel(test_ayarlari, tmp_path, panel_izinli_adresler="127.0.0.1", yonetici_anahtari=YONETICI)
    assert c.post("/panel/tarlalar", json={"ad": "X", "sinir_geojson": KARE}, headers=P).status_code == 403
    y = c.post("/panel/tarlalar", json={"ad": "X", "sinir_geojson": KARE}, headers={**P, "X-Yonetici-Anahtari": YONETICI})
    assert y.status_code == 201


def test_uydu_verisi_arka_planda_getirilir(test_ayarlari, tmp_path):
    c = _panel(test_ayarlari, tmp_path)
    tarla_id = c.post("/panel/tarlalar", json={"ad": "Uydu deneme", "sinir_geojson": KARE}, headers=P).json()["id"]
    from datetime import date, timedelta

    gun = (date.today() - timedelta(days=5)).day
    sahne = _s1("S1X_YENI_rtc", S1_KOLEKSIYON, gun)
    sahne.tarih = sahne.tarih.replace(year=date.today().year, month=(date.today() - timedelta(days=5)).month)
    c.app.state.uydu_kaynagi = SahteKaynak(sahneler={S1_KOLEKSIYON: [sahne]}, bantlar=_radar("S1X_YENI_rtc", 0.2, 0.05))
    y = c.post(f"/panel/tarla/{tarla_id}/uydu-guncelle", headers=P)
    assert y.status_code == 202 and "arka planda" in y.json()["ileti"]
    with c.app.state.oturum_fabrikasi() as s:  # TestClient arka plan işini yanıttan sonra hemen çalıştırır
        assert s.scalar(select(func.count()).select_from(UyduOlcumu).where(UyduOlcumu.tarla_id == tarla_id)) == 3
    assert c.post("/panel/tarla/999/uydu-guncelle", headers=P).status_code == 404


def test_harita_kitapligi_yerelden_sunulur(test_ayarlari, tmp_path):
    c = _panel(test_ayarlari, tmp_path)
    y = c.get("/panel/statik/leaflet/leaflet.js")
    assert y.status_code == 200 and "Leaflet 1.9.4" in y.text[:200]
    assert c.get("/panel/statik/leaflet/leaflet.css").status_code == 200
    sayfa = c.get("/panel").text
    assert "/panel/statik/leaflet/leaflet.js" in sayfa and "Yeni tarla çiz" in sayfa
