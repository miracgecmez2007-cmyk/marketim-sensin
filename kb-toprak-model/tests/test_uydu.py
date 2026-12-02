"""Uydu modülü testleri. İnternet GEREKTİRMEZ: sahte veri kaynağı, sahte STAC yanıtları ve yerel GeoTIFF."""

import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.main import uygulama_olustur
from app.semalar import TarlaGirdi, tarla_alani_dekar
from app.tablolar import Tarla, UyduOlcumu
from ml.uydu_ozellikleri import uydu_ozellikleri
from uydu.gunluk import gunluk_calistir, yeniden_dene
from uydu.islem import (S1_KOLEKSIYON, S2_KOLEKSIYON, SahneAtlandi, normalize_fark, scl_maskesi, sentinel1_isle,
                        sentinel2_isle, yansima)
from uydu.kaynaklar import kaynak_olustur
from uydu.kaynaklar.temel import (BaglantiHatasi, BantVerisi, IstekLimitiHatasi, KaynakHatasi, Sahne,
                                  UyduKaynagi)
from uydu.kayit import zaman_serisi

PROJE = Path(__file__).resolve().parent.parent
# Adana yakınında ~10 dekarlık kare (boylam, enlem)
TARLA = {"type": "Polygon", "coordinates": [[[35.300, 37.000], [35.301, 37.000], [35.301, 37.001],
                                              [35.300, 37.001], [35.300, 37.000]]]}
BUGUN = date(2026, 12, 2)


def _bant(deger, tarla_ici=None):
    deger = np.asarray(deger, dtype="float64")
    return BantVerisi(deger=deger, tarla_ici=np.ones(deger.shape, bool) if tarla_ici is None else tarla_ici)


def _s2_bantlari(bulutlu_piksel=1):
    """10 m: 4×4, 20 m: 2×2. İşleme sürümü 05.09 → yansıma = (DN − 1000) / 10000."""
    scl10 = np.full((4, 4), 4)
    scl10.flat[:bulutlu_piksel] = 9  # bulut
    scl20 = np.full((2, 2), 5)
    return {
        ("SCL", 10): _bant(scl10), ("SCL", 20): _bant(scl20),
        ("B08", 10): _bant(np.full((4, 4), 4000)), ("B04", 10): _bant(np.full((4, 4), 1500)),
        ("B8A", 20): _bant(np.full((2, 2), 4000)), ("B05", 20): _bant(np.full((2, 2), 2000)),
        ("B11", 20): _bant(np.full((2, 2), 3000)),
    }


class SahteKaynak(UyduKaynagi):
    """Önceden tanımlı görüntüler ve bantlar döndüren kaynak. `hatalar` sırayla fırlatılır."""

    ad = "sahte"

    def __init__(self, sahneler=None, bantlar=None, hatalar=None):
        self.sahneler = sahneler or {}
        self.bantlar = bantlar or {}
        self.hatalar = list(hatalar or [])
        self.arama_sayisi = 0

    def ara(self, koleksiyon, geometri, baslangic, bitis, bulut_max=None):
        self.arama_sayisi += 1
        if self.hatalar:
            raise self.hatalar.pop(0)
        return [s for s in self.sahneler.get(koleksiyon, []) if baslangic <= s.tarih.date() <= bitis
                and (bulut_max is None or s.bulut_orani is None or s.bulut_orani < bulut_max)]

    def bant_oku(self, sahne, bant, geometri, cozunurluk_m):
        return self.bantlar[(sahne.kimlik, bant, cozunurluk_m)]


def _s2_sahne(kimlik="S2A_1", gun=5, bulut=7.5):
    return Sahne(kimlik=kimlik, koleksiyon=S2_KOLEKSIYON, tarih=datetime(2026, 11, gun, 8, 30, tzinfo=timezone.utc),
                 bulut_orani=bulut, varliklar={}, ozellikler={"s2:processing_baseline": "05.09"})


def _s1_sahne(kimlik="S1A_1", gun=6):
    return Sahne(kimlik=kimlik, koleksiyon=S1_KOLEKSIYON, tarih=datetime(2026, 11, gun, 15, 40, tzinfo=timezone.utc),
                 bulut_orani=None, varliklar={})


def _kaynak(**degisen):
    s2, s1 = _s2_sahne(), _s1_sahne()
    bantlar = {(s2.kimlik, b, r): v for (b, r), v in _s2_bantlari().items()}
    bantlar[(s1.kimlik, "vv", 10)] = _bant(np.full((4, 4), 0.2))
    bantlar[(s1.kimlik, "vh", 10)] = _bant(np.full((4, 4), 0.05))
    v = dict(sahneler={S2_KOLEKSIYON: [s2], S1_KOLEKSIYON: [s1]}, bantlar=bantlar)
    v.update(degisen)
    return SahteKaynak(**v)


@pytest.fixture()
def ortam(istemci, test_ayarlari, tmp_path):
    ayarlar = test_ayarlari.model_copy(update={"log_klasoru": tmp_path / "logs", "uydu_ilk_bekleme_sn": 1.0})
    fabrika = istemci.app.state.oturum_fabrikasi
    with fabrika() as s:
        t = Tarla(ad="Deneme tarlası", il="Adana", sinir_geojson=TARLA, alan_dekar=tarla_alani_dekar(TARLA))
        s.add(t)
        s.commit()
        tarla_id = t.id
    return fabrika, ayarlar, tarla_id


def _log(ayarlar):
    return (ayarlar.log_klasoru / "uydu.log").read_text(encoding="utf-8")


# ---------- Hesaplar ----------

def test_normalize_fark_ve_sifir_payda():
    s = normalize_fark(np.array([0.3, 0.0, 0.2]), np.array([0.05, 0.0, 0.2]))
    assert s[0] == pytest.approx(0.25 / 0.35) and math.isnan(s[1]) and s[2] == 0


def test_scl_yalniz_bitki_ve_ciplak_toprak():
    scl = np.array([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11])
    assert scl_maskesi(scl).tolist() == [s in (4, 5) for s in range(12)]


def test_yansima_islem_surumune_gore_kayar():
    dn = np.array([2000.0])
    assert yansima(dn, _s2_sahne())[0] == pytest.approx(0.1)  # 05.09 → (2000 − 1000) / 10000
    eski = _s2_sahne()
    eski.ozellikler = {"s2:processing_baseline": "03.01"}
    assert yansima(dn, eski)[0] == pytest.approx(0.2)


def test_sentinel2_ndvi_ndre_ndmi_ve_bulut_maskesi():
    s = _s2_sahne()
    bantlar = _s2_bantlari(bulutlu_piksel=1)
    olcum = {o["gosterge"]: o for o in sentinel2_isle(_kaynak(), s, TARLA, 0.5, lambda sh, b, r: bantlar[(b, r)])}
    assert set(olcum) == {"ndvi", "ndre", "ndmi"}
    # B08 0,3 / B04 0,05 → NDVI 0,7143; B8A 0,3 / B05 0,1 → NDRE 0,5; B8A 0,3 / B11 0,2 → NDMI 0,2
    assert olcum["ndvi"]["ortalama"] == pytest.approx(0.25 / 0.35)
    assert olcum["ndre"]["ortalama"] == pytest.approx(0.5) and olcum["ndmi"]["ortalama"] == pytest.approx(0.2)
    assert olcum["ndvi"]["piksel_sayisi"] == 15 and olcum["ndvi"]["gecerli_piksel_orani"] == pytest.approx(15 / 16)
    assert olcum["ndvi"]["kaynak"] == "sentinel-2" and olcum["ndvi"]["bulut_orani"] == 7.5


def test_tarla_ustu_bulutluysa_goruntu_atlanir():
    bantlar = _s2_bantlari(bulutlu_piksel=10)  # 10/16 bulut → %37 temiz < %50
    with pytest.raises(SahneAtlandi, match="bulutsuz piksel oranı"):
        sentinel2_isle(_kaynak(), _s2_sahne(), TARLA, 0.5, lambda sh, b, r: bantlar[(b, r)])


def test_sentinel1_vv_vh_ve_oran():
    s = _s1_sahne()
    vv = np.full((4, 4), 0.2)
    vv[0, 0] = 0  # geçersiz piksel
    bantlar = {"vv": _bant(vv), "vh": _bant(np.full((4, 4), 0.05))}
    olcum = {o["gosterge"]: o for o in sentinel1_isle(_kaynak(), s, TARLA, 0.5, lambda sh, b, r: bantlar[b])}
    assert olcum["vh_vv"]["ortalama"] == pytest.approx(0.25) and olcum["vv"]["ortalama"] == pytest.approx(0.2)
    assert olcum["vv"]["kaynak"] == "sentinel-1" and olcum["vv"]["bulut_orani"] is None
    assert olcum["vh"]["piksel_sayisi"] == 15


# ---------- Günlük iş, kayıt, zaman serisi ----------

def test_gunluk_is_kaydeder_ve_tekrar_calisinca_cogaltmaz(ortam):
    fabrika, ayarlar, tarla_id = ortam
    kaynak = _kaynak()
    ozet = gunluk_calistir(fabrika, kaynak, ayarlar, bugun=BUGUN)
    assert ozet["yeni_olcum"] == 6 and ozet["islenen_sahne"] == 2 and ozet["hata"] == 0
    ikinci = gunluk_calistir(fabrika, kaynak, ayarlar, bugun=BUGUN)
    assert ikinci["yeni_olcum"] == 0
    with fabrika() as s:
        assert s.scalar(select(func.count()).select_from(UyduOlcumu)) == 6
        seri = zaman_serisi(s, tarla_id, "ndvi")
        assert len(seri) == 1 and seri[0]["kaynak"] == "sentinel-2" and seri[0]["tarih"].startswith("2026-11-05")
    log = _log(ayarlar)
    assert "Günlük uydu güncellemesi bitti" in log and "işlendi" in log


def test_zaman_serisi_tarihe_gore_sirali_ve_aralikli(ortam):
    fabrika, ayarlar, tarla_id = ortam
    sahneler = [_s2_sahne("S2_c", 20), _s2_sahne("S2_a", 3), _s2_sahne("S2_b", 11)]
    bantlar = {(s.kimlik, b, r): v for s in sahneler for (b, r), v in _s2_bantlari().items()}
    gunluk_calistir(fabrika, SahteKaynak({S2_KOLEKSIYON: sahneler}, bantlar), ayarlar, bugun=BUGUN)
    with fabrika() as s:
        seri = zaman_serisi(s, tarla_id, "ndmi")
        assert [x["sahne"] for x in seri] == ["S2_a", "S2_b", "S2_c"]
        assert [x["sahne"] for x in zaman_serisi(s, tarla_id, "ndmi", date(2026, 11, 10), date(2026, 11, 15))] == ["S2_b"]


def test_bulut_esigini_asan_goruntu_alinmaz_ve_turkce_loglanir(ortam):
    fabrika, ayarlar, _ = ortam
    kaynak = SahteKaynak({S2_KOLEKSIYON: [_s2_sahne(bulut=35.0)], S1_KOLEKSIYON: []})
    ozet = gunluk_calistir(fabrika, kaynak, ayarlar, bugun=BUGUN)
    assert ozet["hata"] == 0 and ozet["yeni_olcum"] == 0
    log = _log(ayarlar)
    assert "bulut oranı %20'nin altında) bulunamadı" in log
    assert "sentinel-1: " in log and "uygun yeni görüntü bulunamadı" in log


def test_istek_limiti_sonra_basari_bekler_ve_devam_eder(ortam):
    fabrika, ayarlar, _ = ortam
    import logging

    beklemeler = []
    kaynak = _kaynak(hatalar=[IstekLimitiHatasi("429", bekleme_sn=7), BaglantiHatasi("kesinti")])
    sonuc = yeniden_dene(lambda: kaynak.ara(S2_KOLEKSIYON, TARLA, BUGUN - timedelta(days=60), BUGUN, 20),
                         ayarlar, logging.getLogger("kbtoprak.uydu"), "Deneme", bekle=beklemeler.append)
    assert len(sonuc) == 1 and beklemeler == [7, 2.0]  # 429'da sunucunun süresi, sonra artan bekleme


def test_baglanti_hep_kesikse_coker_degil_loglar(ortam, monkeypatch):
    fabrika, ayarlar, _ = ortam
    monkeypatch.setattr("uydu.gunluk.time.sleep", lambda s: None)
    kaynak = _kaynak(hatalar=[BaglantiHatasi("kesinti")] * 4)  # sentinel-2 araması 4 kez başarısız
    ozet = gunluk_calistir(fabrika, kaynak, ayarlar, bugun=BUGUN)
    assert ozet["hata"] == 1 and ozet["yeni_olcum"] == 3  # sentinel-1 yine işlendi
    log = _log(ayarlar)
    assert "Bağlantı sorunu, 1 sn sonra yeniden denenecek" in log and "4 deneme sonunda vazgeçildi" in log


def test_beklenmeyen_hata_bir_tarlayi_atlar_digerlerini_durdurmaz(ortam):
    fabrika, ayarlar, tarla_id = ortam
    with fabrika() as s:
        s.add(Tarla(ad="İkinci", sinir_geojson=TARLA, alan_dekar=10))
        s.commit()

    class Bozuk(SahteKaynak):
        def ara(self, koleksiyon, geometri, baslangic, bitis, bulut_max=None):
            if self.arama_sayisi == 0:
                self.arama_sayisi += 1
                raise RuntimeError("beklenmeyen")
            return super().ara(koleksiyon, geometri, baslangic, bitis, bulut_max)

    k = _kaynak()
    ozet = gunluk_calistir(fabrika, Bozuk(k.sahneler, k.bantlar), ayarlar, bugun=BUGUN)
    assert ozet["tarla"] == 2 and ozet["hata"] == 1 and ozet["yeni_olcum"] == 6
    assert "beklenmeyen hata" in _log(ayarlar)


def test_veritabani_hatasinda_bile_istisna_firlatmaz(ortam):
    _, ayarlar, _ = ortam

    def bozuk_fabrika():
        raise RuntimeError("veritabanı yok")

    ozet = gunluk_calistir(bozuk_fabrika, _kaynak(), ayarlar, bugun=BUGUN)
    assert ozet["hata"] == 1 and "tamamlanamadı" in _log(ayarlar)


# ---------- Planetary Computer kaynağı (internetsiz) ----------

def test_hata_turleri_ayrilir():
    from uydu.kaynaklar.planetary import _hata_cevir

    class Yanit:
        status_code = 429
        headers = {"Retry-After": "12"}

    class APIHatasi(Exception):
        def __init__(self, durum):
            super().__init__(f"HTTP {durum}")
            self.status_code = durum
            self.response = Yanit() if durum == 429 else None

    limit = _hata_cevir(APIHatasi(429), "x")
    assert isinstance(limit, IstekLimitiHatasi) and limit.bekleme_sn == 12
    assert isinstance(_hata_cevir(APIHatasi(503), "x"), BaglantiHatasi)
    assert type(_hata_cevir(APIHatasi(400), "x")) is KaynakHatasi

    class ConnectionError(Exception):  # noqa: A001 – requests'teki adla aynı
        pass

    assert isinstance(_hata_cevir(ConnectionError("kopuk"), "x"), BaglantiHatasi)


def test_planetary_arama_sahte_stac_yanitiyla(monkeypatch):
    import pystac

    from uydu.kaynaklar.planetary import PlanetaryComputerKaynagi

    def oge(kimlik, bulut):
        o = pystac.Item(kimlik, TARLA, [35.3, 37.0, 35.301, 37.001], datetime(2026, 11, 5, tzinfo=timezone.utc),
                        {"eo:cloud_cover": bulut, "s2:processing_baseline": "05.09"})
        o.add_asset("B04", pystac.Asset("https://ornek/B04.tif"))
        return o

    istekler = {}

    class SahteArama:
        def items(self):
            return [oge("az_bulut", 5.0), oge("cok_bulut", 40.0)]

    class SahteIstemci:
        def search(self, **kw):
            istekler.update(kw)
            return SahteArama()

    monkeypatch.setattr("pystac_client.Client.open", lambda *a, **k: SahteIstemci())
    sahneler = PlanetaryComputerKaynagi("https://ornek/stac").ara(S2_KOLEKSIYON, TARLA, date(2026, 11, 1),
                                                                  date(2026, 11, 30), 20)
    assert [s.kimlik for s in sahneler] == ["az_bulut"]  # sunucu süzmese de ikinci kontrol eler
    assert istekler["query"] == {"eo:cloud_cover": {"lt": 20}} and istekler["collections"] == [S2_KOLEKSIYON]
    assert istekler["datetime"] == "2026-11-01/2026-11-30"
    assert sahneler[0].varliklar["B04"] == "https://ornek/B04.tif"


def test_planetary_429_istek_limitine_cevrilir(monkeypatch):
    from pystac_client.exceptions import APIError

    from uydu.kaynaklar.planetary import PlanetaryComputerKaynagi

    class SahteIstemci:
        def search(self, **kw):
            hata = APIError("Too Many Requests")  # pystac-client yanıttan böyle kurar
            hata.status_code = 429
            raise hata

    monkeypatch.setattr("pystac_client.Client.open", lambda *a, **k: SahteIstemci())
    with pytest.raises(IstekLimitiHatasi):
        PlanetaryComputerKaynagi("https://ornek/stac").ara(S1_KOLEKSIYON, TARLA, date(2026, 11, 1), date(2026, 11, 2))


def test_yerel_geotiff_tarla_sinirina_gore_okunur(tmp_path):
    import rasterio
    from pyproj import Transformer
    from rasterio.transform import from_origin

    from uydu.kaynaklar.planetary import dosyadan_bant_oku

    t = Transformer.from_crs("EPSG:4326", "EPSG:32636", always_xy=True)
    x0, y0 = t.transform(35.2995, 37.0015)  # tarlanın biraz kuzeybatısı
    veri = np.arange(40 * 40, dtype="uint16").reshape(40, 40) + 1
    dosya = tmp_path / "B04.tif"
    with rasterio.open(dosya, "w", driver="GTiff", height=40, width=40, count=1, dtype="uint16", crs="EPSG:32636",
                       transform=from_origin(x0, y0, 10, 10), nodata=0) as hedef:
        hedef.write(veri, 1)
    sahne = Sahne("yerel", S2_KOLEKSIYON, datetime(2026, 11, 5, tzinfo=timezone.utc), 1.0, {"B04": str(dosya)})
    b10 = dosyadan_bant_oku(sahne, "B04", TARLA, 10)
    b20 = dosyadan_bant_oku(sahne, "B04", TARLA, 20)
    alan_piksel = tarla_alani_dekar(TARLA) * 1000 / 100  # ~10 m piksel sayısı
    assert 0.6 * alan_piksel < b10.tarla_ici.sum() < 1.4 * alan_piksel
    assert b20.deger.shape[0] * 2 in (b10.deger.shape[0], b10.deger.shape[0] + 1)  # ortak ızgara
    assert (b10.deger[b10.tarla_ici] >= 1).all()
    with pytest.raises(KaynakHatasi, match="bandı yok"):
        dosyadan_bant_oku(sahne, "B08", TARLA, 10)


def test_bilinmeyen_saglayici(test_ayarlari):
    with pytest.raises(KaynakHatasi, match="Tanınmayan"):
        kaynak_olustur(test_ayarlari.model_copy(update={"uydu_saglayici": "baska"}))
    assert kaynak_olustur(test_ayarlari).ad == "planetary-computer"  # bağlantı kurmadan oluşur


# ---------- API ve model özelliği ----------

def test_api_tarla_zaman_serisi_ve_guncelleme(test_ayarlari, tmp_path):
    anahtar = "test-anahtari-0123456789"
    Y = {"X-Yonetici-Anahtari": anahtar}
    ayarlar = test_ayarlari.model_copy(update={"yonetici_anahtari": anahtar, "log_klasoru": tmp_path / "logs"})
    c = TestClient(uygulama_olustur(ayarlar))
    assert c.post("/tarlalar", json={"ad": "A", "sinir_geojson": TARLA}).status_code == 401
    y = c.post("/tarlalar", json={"ad": "Deneme", "il": "Adana", "sinir_geojson": TARLA}, headers=Y)
    assert y.status_code == 201 and 9 < y.json()["alan_dekar"] < 11
    tarla_id = y.json()["id"]
    hatali = [
        {"type": "Point", "coordinates": [35.3, 37.0]},
        {"type": "Polygon", "coordinates": [[[35.3, 37.0], [35.301, 37.001], [35.301, 37.0], [35.3, 37.001], [35.3, 37.0]]]},
        {"type": "Polygon", "coordinates": [[[37.0, 135.3], [37.0, 135.4], [37.1, 135.4], [37.0, 135.3]]]},
    ]
    for g in hatali:
        assert c.post("/tarlalar", json={"ad": "X", "sinir_geojson": g}, headers=Y).status_code == 422
    c.app.state.uydu_kaynagi = _kaynak()
    guncel = c.post(f"/tarlalar/{tarla_id}/uydu-guncelle", headers=Y).json()
    assert guncel["yeni_olcum"] == 6
    seri = c.get(f"/tarlalar/{tarla_id}/zaman-serisi", params={"gosterge": "vh_vv"}).json()
    assert seri["adet"] == 1 and seri["seri"][0]["ortalama"] == pytest.approx(0.25) and "gübre" in seri["not"]
    assert c.get(f"/tarlalar/{tarla_id}/zaman-serisi", params={"gosterge": "evi"}).status_code == 422
    assert c.get("/tarlalar/999/zaman-serisi").status_code == 404
    assert c.get(f"/tarlalar/{tarla_id}").json()["olcum_sayisi"] == {"sentinel-1": 3, "sentinel-2": 3}


def test_uydu_ozellikleri_son_deger_ve_eksik(ortam):
    fabrika, ayarlar, tarla_id = ortam
    gunluk_calistir(fabrika, _kaynak(), ayarlar, bugun=BUGUN)
    with fabrika() as s:
        oz = uydu_ozellikleri(s, tarla_id, date(2026, 11, 10))
        assert oz["uydu_ndvi"] == pytest.approx(0.25 / 0.35) and oz["uydu_vh_vv"] == pytest.approx(0.25)
        assert all(math.isnan(v) for v in uydu_ozellikleri(s, tarla_id, date(2026, 11, 1)).values())  # öncesi yok
        assert all(math.isnan(v) for v in uydu_ozellikleri(s, None, date(2026, 11, 10)).values())


def test_tarla_girdisi_dogrulama():
    assert TarlaGirdi(ad="A", sinir_geojson={"type": "Feature", "geometry": TARLA}).sinir_geojson["type"] == "Polygon"
    with pytest.raises(ValueError, match="0,1 ile 100.000 dekar"):
        TarlaGirdi(ad="Dev", sinir_geojson={"type": "Polygon", "coordinates": [[[30, 36], [36, 36], [36, 40], [30, 40], [30, 36]]]})


def test_gizli_ayarlar_git_disinda():
    gitignore = (PROJE / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gitignore and "!.env.ornek" in gitignore
    ornek = (PROJE / ".env.ornek").read_text(encoding="utf-8")
    assert all(s.startswith("#") or not s.strip() for s in ornek.splitlines())  # içinde değer yok, yalnızca açıklama


# --- Windows: Türkçe karakterli klasör yolu (canlı denemede bulunan sorun) ---

def test_sertifika_turkce_karakterli_yoldan_ascii_klasore_kopyalanir(tmp_path):
    from uydu.kaynaklar.planetary import ascii_sertifika

    kaynak = tmp_path / "HERŞEY" / "cacert.pem"
    kaynak.parent.mkdir()
    kaynak.write_bytes(b"-----BEGIN CERTIFICATE-----\nORNEK\n")
    turkce_aday, ascii_aday = tmp_path / "ÇALIŞMA", tmp_path / "kbtoprak"
    yol = ascii_sertifika(str(kaynak), [turkce_aday, ascii_aday])
    assert yol == str(ascii_aday / "cacert.pem") and yol.isascii()
    assert Path(yol).read_bytes() == kaynak.read_bytes()
    assert not turkce_aday.exists()  # Türkçe karakterli aday atlanır
    kaynak.write_bytes(b"YENI")  # kaynak değişirse kopya yenilenir
    assert Path(ascii_sertifika(str(kaynak), [ascii_aday])).read_bytes() == b"YENI"
    assert ascii_sertifika(str(kaynak), [turkce_aday]) is None  # uygun klasör yok


def test_sertifika_yolu_zaten_ascii_ise_aynen_kullanilir(tmp_path):
    from uydu.kaynaklar.planetary import ascii_sertifika

    kaynak = tmp_path / "cacert.pem"
    kaynak.write_bytes(b"x")
    assert ascii_sertifika(str(kaynak), [tmp_path / "baska"]) == str(kaynak)
    assert not (tmp_path / "baska").exists()


def test_sertifika_kaynagi_ortamdaki_gdal_ayarini_one_alir(monkeypatch):
    from uydu.kaynaklar.planetary import _sertifika_kaynagi

    monkeypatch.setenv("GDAL_CURL_CA_BUNDLE", r"C:\HERŞEY\gdal.pem")
    monkeypatch.setenv("CURL_CA_BUNDLE", r"C:\diger.pem")
    assert _sertifika_kaynagi() == r"C:\HERŞEY\gdal.pem"


def test_okunamayan_gdal_iletisi_anlasilir_turkce_hataya_cevrilir():
    from uydu.kaynaklar.planetary import _hata_cevir

    ham = r"C:\Users\x\HERŞEY\cacert.pem".encode("cp1254")
    hata = _hata_cevir(UnicodeDecodeError("utf-8", ham, 12, 13, "invalid continuation byte"), "S1 / vv okunamadı")
    assert type(hata) is KaynakHatasi and "Türkçe karakter" in str(hata)
