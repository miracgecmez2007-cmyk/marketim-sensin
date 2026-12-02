"""ÖRNEK tarla dosyası ve tarla ekleme aracı (internetsiz)."""

import json

import pytest

from app.db import motor_olustur, oturum_fabrikasi, tablolari_olustur
from app.semalar import tarla_alani_dekar
from app.tablolar import Tarla
from araclar.tarla_ekle import ORNEK_DOSYA, dosyadan_girdi, tarla_ekle


def test_ornek_tarla_cukurova_60_donum_ve_ornek_etiketli():
    girdi = dosyadan_girdi(ORNEK_DOSYA)
    assert girdi.ad.startswith("ÖRNEK")
    assert girdi.il == "Adana"
    assert tarla_alani_dekar(girdi.sinir_geojson) == pytest.approx(60, abs=0.5)
    # [boylam, enlem]: Çukurova (Adana güneyi) içinde
    xs, ys = zip(*girdi.sinir_geojson["coordinates"][0])
    assert 35.0 < min(xs) < max(xs) < 36.0 and 36.5 < min(ys) < max(ys) < 37.1


def test_tarla_ekle_ayni_adi_ikinci_kez_eklemez(test_ayarlari):
    motor = motor_olustur(test_ayarlari.database_url)
    tablolari_olustur(motor)
    with oturum_fabrikasi(motor)() as oturum:
        ilk, yeni1 = tarla_ekle(oturum, dosyadan_girdi(ORNEK_DOSYA))
        ikinci, yeni2 = tarla_ekle(oturum, dosyadan_girdi(ORNEK_DOSYA))
        assert (yeni1, yeni2) == (True, False)
        assert ilk.id == ikinci.id
        assert ilk.alan_dekar == pytest.approx(60, abs=0.5)
        assert oturum.query(Tarla).count() == 1


def test_ad_ve_il_komuttan_degistirilir(tmp_path):
    dosya = tmp_path / "duz.geojson"
    dosya.write_text(json.dumps(json.loads(ORNEK_DOSYA.read_text(encoding="utf-8"))["geometry"]), encoding="utf-8")
    girdi = dosyadan_girdi(dosya, ad="Kuzey parsel", il="Hatay")
    assert (girdi.ad, girdi.il) == ("Kuzey parsel", "Hatay")
    assert dosyadan_girdi(dosya).ad == "duz"  # ad yoksa dosya adı


@pytest.mark.parametrize("icerik, ileti", [
    ('{"type": "Point", "coordinates": [35.3, 36.8]}', "Polygon"),
    ("bozuk {", "okunamadı"),
    ('{"type": "FeatureCollection", "features": []}', "tek tarla"),
    ('{"type": "Polygon", "coordinates": [[[36.78, 35.37], [36.78, 135.0], [37.0, 135.0], [36.78, 35.37]]]}', "WGS84"),
])
def test_hatali_dosya_turkce_reddedilir(tmp_path, icerik, ileti):
    dosya = tmp_path / "kotu.geojson"
    dosya.write_text(icerik, encoding="utf-8")
    with pytest.raises(ValueError, match=ileti):
        dosyadan_girdi(dosya)


def test_olmayan_dosya(tmp_path):
    with pytest.raises(ValueError, match="bulunamadı"):
        dosyadan_girdi(tmp_path / "yok.geojson")
