"""Ham radar (Sentinel-1 GRD) ile geçici doldurma: kalibrasyon, okuma ve RTC gelince değiştirme (internetsiz)."""

from datetime import date, datetime, timezone

import numpy as np
import pytest
from sqlalchemy import func, select

from app.tablolar import UyduOlcumu
from ml.uydu_ozellikleri import uydu_ozellikleri
from tests.test_uydu import TARLA, SahteKaynak, _bant, _log, ortam  # noqa: F401  (fixture)
from uydu.gunluk import gunluk_calistir
from uydu.islem import S1_GRD_KOLEKSIYON, S1_KOLEKSIYON
from uydu.kaynaklar.grd import gamma0, grd_bant_oku, gurultu_degeri, lut_degeri, utm_crs
from uydu.kaynaklar.temel import Sahne
from uydu.kayit import zaman_serisi
import xml.etree.ElementTree as ET

KALIBRASYON = """<calibration><calibrationVectorList count="2">
  <calibrationVector><line>0</line><pixel count="3">0 100 200</pixel><sigmaNought count="3">400 420 440</sigmaNought>
    <gamma count="3">500 520 540</gamma></calibrationVector>
  <calibrationVector><line>100</line><pixel count="3">0 100 200</pixel><sigmaNought count="3">400 420 440</sigmaNought>
    <gamma count="3">600 620 640</gamma></calibrationVector>
</calibrationVectorList></calibration>"""
GURULTU = """<noise><noiseRangeVectorList count="1">
  <noiseRangeVector><line>0</line><pixel count="2">0 200</pixel><noiseRangeLut count="2">100 300</noiseRangeLut></noiseRangeVector>
</noiseRangeVectorList><noiseAzimuthVectorList count="1"><noiseAzimuthVector><swath>IW1</swath>
  <firstAzimuthLine>0</firstAzimuthLine><firstRangeSample>0</firstRangeSample><lastAzimuthLine>500</lastAzimuthLine>
  <lastRangeSample>500</lastRangeSample><line count="2">0 500</line><noiseAzimuthLut count="2">1 1</noiseAzimuthLut>
</noiseAzimuthVector></noiseAzimuthVectorList></noise>"""


def test_kalibrasyon_tablosu_satir_ve_sutunda_dogrusal():
    vek = ET.fromstring(KALIBRASYON).findall(".//calibrationVector")
    assert lut_degeri(vek, 0, 100, "gamma") == pytest.approx(520)
    assert lut_degeri(vek, 50, 100, "gamma") == pytest.approx(570)  # iki satırın ortası
    assert lut_degeri(vek, 100, 50, "gamma") == pytest.approx(610)  # iki sütunun ortası
    assert gurultu_degeri(ET.fromstring(GURULTU), 10, 100) == pytest.approx(200)
    assert gurultu_degeri(ET.fromstring("<noise/>"), 10, 100) == 0.0  # eski ürün: gürültü tablosu yok


def test_gamma0_gurultu_dusulur_ve_gecersiz_pikseller_nan():
    dn = np.array([[0, 10], [100, 200]], dtype="uint16")
    g = gamma0(dn, a_gamma=500.0, gurultu=200.0)
    assert np.isnan(g[0, 0])  # veri yok
    assert np.isnan(g[0, 1])  # 10² − 200 < 0
    assert g[1, 0] == pytest.approx((100 ** 2 - 200) / 500 ** 2)
    assert g[1, 1] == pytest.approx((200 ** 2 - 200) / 500 ** 2)


def test_utm_dilimi():
    assert utm_crs(35.37, 36.78) == "EPSG:32636"
    assert utm_crs(39.7, 41.0) == "EPSG:32637"
    assert utm_crs(-70.6, -33.4) == "EPSG:32719"


def test_gcp_ile_yerlestirilen_yerel_grd_dosyasi_okunur(tmp_path):
    """Gerçek dosya biçimi: yer kontrol noktalı GeoTIFF + kalibrasyon ve gürültü XML'i."""
    import rasterio
    from rasterio.control import GroundControlPoint

    dn = np.full((200, 200), 150, dtype="uint16")
    # Görüntü 35.295–35.305 D, 36.995–37.005 K aralığını kaplar; 10 kontrol noktası (satır → enlem, sütun → boylam)
    gcps = [GroundControlPoint(row=r, col=c, x=35.295 + c * 0.00005, y=37.005 - r * 0.00005, z=0)
            for r in (0, 50, 100, 150, 199) for c in (0, 199)]
    tif = tmp_path / "grd_vv.tif"
    with rasterio.open(tif, "w", driver="GTiff", width=200, height=200, count=1, dtype="uint16",
                       gcps=gcps, crs="EPSG:4326") as dosya:
        dosya.gcps = (gcps, "EPSG:4326")
        dosya.write(dn, 1)
    (tmp_path / "kal.xml").write_text(KALIBRASYON, encoding="utf-8")
    (tmp_path / "gur.xml").write_text(GURULTU, encoding="utf-8")
    sahne = Sahne(kimlik="S1Z_GRD", koleksiyon=S1_GRD_KOLEKSIYON, tarih=datetime(2026, 12, 1, tzinfo=timezone.utc),
                  bulut_orani=None, varliklar={"vv": str(tif), "schema-calibration-vv": str(tmp_path / "kal.xml"),
                                               "schema-noise-vv": str(tmp_path / "gur.xml")})
    b = grd_bant_oku(sahne, "vv", TARLA, 10)
    assert b.tarla_ici.sum() >= 50  # ~10 dekar ≈ 100 piksel (10 m)
    degerler = b.deger[b.tarla_ici]
    # Tarla merkezi (37,0005 K, 35,3005 D) → satır 90, sütun 110 → A_gamma = 522 + 0,9 × 100 = 612, gürültü = 210
    beklenen = (150 ** 2 - 210) / 612 ** 2
    assert np.allclose(degerler, beklenen, rtol=0.01)


def test_tarla_goruntu_disindaysa_veri_yok(tmp_path):
    import rasterio
    from rasterio.control import GroundControlPoint

    gcps = [GroundControlPoint(row=r, col=c, x=30.0 + c * 0.00005, y=40.0 - r * 0.00005, z=0)
            for r in (0, 99) for c in (0, 99)]
    tif = tmp_path / "uzak.tif"
    with rasterio.open(tif, "w", driver="GTiff", width=100, height=100, count=1, dtype="uint16",
                       gcps=gcps, crs="EPSG:4326") as dosya:
        dosya.gcps = (gcps, "EPSG:4326")
        dosya.write(np.full((100, 100), 150, dtype="uint16"), 1)
    (tmp_path / "kal.xml").write_text(KALIBRASYON, encoding="utf-8")
    sahne = Sahne(kimlik="S1Z_UZAK", koleksiyon=S1_GRD_KOLEKSIYON, tarih=datetime(2026, 12, 1, tzinfo=timezone.utc),
                  bulut_orani=None, varliklar={"vv": str(tif), "schema-calibration-vv": str(tmp_path / "kal.xml")})
    assert not grd_bant_oku(sahne, "vv", TARLA, 10).tarla_ici.any()


# ---------- Günlük iş: geçici GRD, sonra kesin RTC ----------

def _s1(kimlik, koleksiyon, gun):
    return Sahne(kimlik=kimlik, koleksiyon=koleksiyon, tarih=datetime(2026, 11, gun, 15, 40, tzinfo=timezone.utc),
                 bulut_orani=None, varliklar={})


def _radar(kimlik, vv, vh):
    return {(kimlik, "vv", 10): _bant(np.full((4, 4), vv)), (kimlik, "vh", 10): _bant(np.full((4, 4), vh))}


def test_rtc_gecikirken_grd_gecici_doldurur_rtc_gelince_kullanimdan_kalkar(ortam):
    fabrika, ayarlar, tarla_id = ortam
    rtc_10, grd_10, grd_20 = _s1("S1X_10_rtc", S1_KOLEKSIYON, 10), _s1("S1X_10", S1_GRD_KOLEKSIYON, 10), _s1("S1X_20", S1_GRD_KOLEKSIYON, 20)
    bantlar = {**_radar("S1X_10_rtc", 0.20, 0.05), **_radar("S1X_10", 0.21, 0.05), **_radar("S1X_20", 0.30, 0.06)}
    kaynak = SahteKaynak(sahneler={S1_KOLEKSIYON: [rtc_10], S1_GRD_KOLEKSIYON: [grd_10, grd_20]}, bantlar=bantlar)

    ozet = gunluk_calistir(fabrika, kaynak, ayarlar, bugun=date(2026, 12, 2), bekle=lambda s: None)
    assert ozet["hata"] == 0 and ozet["islenen_sahne"] == 2  # RTC 10 Kasım + geçici GRD 20 Kasım (GRD 10 Kasım atlanır)
    with fabrika() as s:
        seri = zaman_serisi(s, tarla_id, "vv")
        assert [(o["tarih"][:10], o["gecici"]) for o in seri] == [("2026-11-10", False), ("2026-11-20", True)]
        assert seri[1]["ortalama"] == pytest.approx(0.30) and seri[1]["on_isleme"] == "grd"
        assert uydu_ozellikleri(s, tarla_id, date(2026, 11, 25))["uydu_vv"] == pytest.approx(0.30)

    # 20 Kasım çekiminin kesin (RTC) ölçümü geldi
    kaynak.sahneler[S1_KOLEKSIYON].append(_s1("S1X_20_rtc", S1_KOLEKSIYON, 20))
    kaynak.bantlar.update(_radar("S1X_20_rtc", 0.28, 0.06))
    ozet = gunluk_calistir(fabrika, kaynak, ayarlar, bugun=date(2026, 12, 10), bekle=lambda s: None)
    assert ozet["hata"] == 0
    with fabrika() as s:
        seri = zaman_serisi(s, tarla_id, "vv")
        assert [(o["tarih"][:10], o["gecici"], round(o["ortalama"], 2)) for o in seri] == [
            ("2026-11-10", False, 0.20), ("2026-11-20", False, 0.28)]
        assert uydu_ozellikleri(s, tarla_id, date(2026, 11, 25))["uydu_vv"] == pytest.approx(0.28)
        # Geçici ölçümler silinmedi, kullanımdan kaldırıldı
        kalan = s.scalars(select(UyduOlcumu).where(UyduOlcumu.sahne_kimligi == "S1X_20")).all()
        assert len(kalan) == 3 and not any(o.kullanimda for o in kalan)
    assert "kesin ölçümle değiştirildi" in _log(ayarlar)
    assert "ham radar (geçici)" in _log(ayarlar)


def test_grd_tamamlama_kapatilabilir(ortam):
    fabrika, ayarlar, tarla_id = ortam
    kaynak = SahteKaynak(sahneler={S1_GRD_KOLEKSIYON: [_s1("S1X_20", S1_GRD_KOLEKSIYON, 20)]}, bantlar=_radar("S1X_20", 0.3, 0.06))
    gunluk_calistir(fabrika, kaynak, ayarlar.model_copy(update={"uydu_s1_grd_tamamla": False}), bugun=date(2026, 12, 2),
                    bekle=lambda s: None)
    with fabrika() as s:
        assert s.scalar(select(func.count()).select_from(UyduOlcumu)) == 0


def test_panel_ve_api_geciciyi_isaretler(ortam, istemci):
    fabrika, ayarlar, tarla_id = ortam
    kaynak = SahteKaynak(sahneler={S1_GRD_KOLEKSIYON: [_s1("S1X_20", S1_GRD_KOLEKSIYON, 20)]}, bantlar=_radar("S1X_20", 0.3, 0.06))
    gunluk_calistir(fabrika, kaynak, ayarlar, bugun=date(2026, 12, 2), bekle=lambda s: None)
    y = istemci.get(f"/tarlalar/{tarla_id}/zaman-serisi", params={"gosterge": "vh_vv"}).json()
    assert y["adet"] == 1 and y["seri"][0]["gecici"] is True and y["seri"][0]["on_isleme"] == "grd"
