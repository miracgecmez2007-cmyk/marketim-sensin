"""Alembic şema geçişleri: tablo tanımlarıyla uyum, eski veritabanının güvenli işaretlenmesi (internetsiz)."""

import pytest
from alembic import command
from sqlalchemy import inspect, text

from app.config import Ayarlar
from app.db import Taban, alembic_ayari, motor_olustur, sema_durumu, tablolari_olustur
from araclar.sema_guncelle import farklar, guncelle


@pytest.fixture()
def motor(tmp_path):
    m = motor_olustur(f"sqlite:///{(tmp_path / 'g.db').as_posix()}")
    yield m
    m.dispose()


def _ayarlar(tmp_path):
    return Ayarlar(database_url=f"sqlite:///{(tmp_path / 'g.db').as_posix()}", model_klasoru=tmp_path / "m")


def test_bos_veritabani_kurulur_ve_son_surum_isaretlenir(motor):
    tablolari_olustur(motor)
    durum = sema_durumu(motor)
    assert durum["tablo_var"] and durum["mevcut"] == durum["son"] == "0001"
    tablolari_olustur(motor)  # ikinci çağrı bir şey bozmaz
    assert sema_durumu(motor)["mevcut"] == "0001"


def test_gecisler_tablo_tanimlariyla_birebir_uyusur(motor):
    """Tablolar değişip geçiş dosyası yazılmazsa bu test kırılır."""
    with motor.begin() as b:
        command.upgrade(alembic_ayari(b), "head")
    assert farklar(motor) == []
    tablolar = set(inspect(motor).get_table_names())
    assert {"toprak_ornekleri", "tarlalar", "uydu_olcumleri", "alembic_version"} <= tablolar
    with motor.begin() as b:
        command.downgrade(alembic_ayari(b), "base")
    assert set(inspect(motor).get_table_names()) == {"alembic_version"}


def test_gecislerle_kurulan_veritabaninda_kisitlar_calisir(motor):
    with motor.begin() as b:
        command.upgrade(alembic_ayari(b), "head")
    with pytest.raises(Exception):
        with motor.begin() as b:  # pH aralık kısıtı geçişte de var
            b.execute(text("INSERT INTO toprak_ornekleri (kaynak, bolge, urun, ph, organik_madde_yuzde, "
                           "toplam_azot_yuzde, fosfor_mg_kg, potasyum_mg_kg, nem_yuzde) "
                           "VALUES ('test', 'Akdeniz', 'Pamuk', 14, 1, 0.1, 10, 100, 10)"))


def _eski_veritabani(motor):
    """Alembic öncesi gibi: tablolar var, şema sürümü kaydı yok, içinde kayıt var."""
    from app import tablolar  # noqa: F401

    Taban.metadata.create_all(motor)
    with motor.begin() as b:
        b.execute(text("INSERT INTO tarlalar (olusturma, ad, sinir_geojson, alan_dekar, aktif) VALUES ('2026-01-01 00:00:00', 'Eski', '{}', 10, 1)"))


def test_eski_veritabani_yedekten_sonra_isaretlenir_kayitlar_korunur(motor, tmp_path):
    _eski_veritabani(motor)
    assert sema_durumu(motor)["mevcut"] is None
    yedekler = []
    satirlar = guncelle(_ayarlar(tmp_path), motor, yedek=lambda a: yedekler.append(1) or {"hatalar": [], "klasor": "x"})
    assert yedekler == [1]
    assert sema_durumu(motor)["mevcut"] == "0001"
    assert any("Şema güncellendi" in s for s in satirlar)
    with motor.connect() as b:
        assert b.execute(text("SELECT ad FROM tarlalar")).scalar_one() == "Eski"


def test_kuru_calistirma_hicbir_sey_degistirmez(motor, tmp_path):
    _eski_veritabani(motor)
    satirlar = guncelle(_ayarlar(tmp_path), motor, kuru=True, yedek=lambda a: pytest.fail("yedek alınmamalı"))
    assert "Kuru çalıştırma" in satirlar[-1] and sema_durumu(motor)["mevcut"] is None


def test_yedek_alinamazsa_guncelleme_yapilmaz(motor, tmp_path):
    _eski_veritabani(motor)
    with pytest.raises(ValueError, match="Yedek alınamadığı için"):
        guncelle(_ayarlar(tmp_path), motor, yedek=lambda a: {"hatalar": ["disk dolu"], "klasor": None})
    assert sema_durumu(motor)["mevcut"] is None


def test_uyusmayan_eski_veritabani_isaretlenmez(motor, tmp_path):
    _eski_veritabani(motor)
    with motor.begin() as b:
        b.execute(text("DROP TABLE hasat_sonuclari"))
    with pytest.raises(ValueError, match="uyuşmuyor"):
        guncelle(_ayarlar(tmp_path), motor, yedek=lambda a: pytest.fail("yedek alınmamalı"))
    assert sema_durumu(motor)["mevcut"] is None


def test_eski_surumdeki_veritabani_uyari_verir_dokunulmaz(motor, caplog):
    _eski_veritabani(motor)
    with caplog.at_level("WARNING", logger="kbtoprak.db"):
        tablolari_olustur(motor)
    assert "python -m araclar.sema_guncelle" in caplog.text
    assert sema_durumu(motor)["mevcut"] is None
