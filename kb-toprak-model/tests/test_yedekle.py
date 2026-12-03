"""Günlük yedek aracı: tutarlı kopya, denetim, eski yedeklerin güvenli temizliği (internetsiz)."""

import json
import sqlite3
import zipfile
from contextlib import closing
from datetime import datetime, timedelta

import pytest

from app.config import Ayarlar
from araclar.yedekle import eskileri_temizle, yedek_al

SIMDI = datetime(2026, 12, 3, 6, 0, 0)


@pytest.fixture()
def ortam(tmp_path):
    db = tmp_path / "veri" / "kbtoprak.db"
    db.parent.mkdir()
    with closing(sqlite3.connect(db)) as b:
        b.execute("CREATE TABLE toprak_ornekleri (id INTEGER PRIMARY KEY, ph REAL)")
        b.executemany("INSERT INTO toprak_ornekleri (ph) VALUES (?)", [(7.1,), (7.4,), (8.0,)])
        b.commit()
    modeller = tmp_path / "model_kayitlari" / "v1"
    modeller.mkdir(parents=True)
    (modeller / "model.joblib").write_bytes(b"model")
    (modeller / "rapor.md").write_text("rapor", encoding="utf-8")
    return Ayarlar(database_url=f"sqlite:///{db.as_posix()}", model_klasoru=tmp_path / "model_kayitlari",
                   yedek_klasoru=tmp_path / "yedekler", log_klasoru=tmp_path / "logs")


def test_yedek_alinir_denetlenir_ve_bilgi_yazilir(ortam):
    ozet = yedek_al(ortam, simdi=SIMDI)
    assert ozet["hatalar"] == []
    klasor = ortam.yedek_klasoru / "20261203_060000"
    assert ozet["kayit_sayilari"] == {"toprak_ornekleri": 3}
    with closing(sqlite3.connect(klasor / "kbtoprak.db")) as b:
        assert b.execute("SELECT COUNT(*) FROM toprak_ornekleri").fetchone()[0] == 3
    with zipfile.ZipFile(klasor / "model_kayitlari.zip") as zf:
        assert sorted(zf.namelist()) == ["v1/model.joblib", "v1/rapor.md"]
    bilgi = json.loads((klasor / "bilgi.json").read_text(encoding="utf-8"))
    assert bilgi["kayit_sayilari"] == {"toprak_ornekleri": 3} and bilgi["hatalar"] == []
    assert "Yedek alındı" in (ortam.log_klasoru / "yedek.log").read_text(encoding="utf-8")


def test_kaynak_veritabani_degismez(ortam):
    db = ortam.database_url.removeprefix("sqlite:///")
    once = open(db, "rb").read()
    yedek_al(ortam, simdi=SIMDI)
    assert open(db, "rb").read() == once


def _klasorler(yedekler, gunler):
    yedekler.mkdir(parents=True, exist_ok=True)
    for gun in gunler:
        (yedekler / (SIMDI - timedelta(days=gun)).strftime("%Y%m%d_%H%M%S")).mkdir()


def test_eski_yedekler_silinir_en_yeni_uc_ve_baska_klasorler_kalir(tmp_path):
    yedekler = tmp_path / "yedekler"
    _klasorler(yedekler, [1, 5, 13, 15, 20, 40])
    (yedekler / "elle_alinan_yedek").mkdir()
    silinen = eskileri_temizle(yedekler, 14, SIMDI)
    assert len(silinen) == 3  # 15, 20, 40 gün önceki
    kalan = sorted(k.name for k in yedekler.iterdir())
    assert "elle_alinan_yedek" in kalan and len(kalan) == 4


def test_hepsi_eski_olsa_bile_en_yeni_uc_yedek_kalir(tmp_path):
    yedekler = tmp_path / "yedekler"
    _klasorler(yedekler, [30, 40, 50, 60, 70])
    assert len(eskileri_temizle(yedekler, 14, SIMDI)) == 2
    assert len(list(yedekler.iterdir())) == 3


def test_veritabani_yoksa_hata_yazilir_cokmez_ve_eski_yedekler_silinmez(ortam):
    _klasorler(ortam.yedek_klasoru, [30, 40, 50, 60])
    eksik = ortam.model_copy(update={"database_url": "sqlite:///" + str(ortam.yedek_klasoru / "yok.db")})
    ozet = yedek_al(eksik, simdi=SIMDI)
    assert ozet["veritabani"] is None and any("Veritabanı yedeklenemedi" in h for h in ozet["hatalar"])
    assert ozet["silinen"] == []
    assert len([k for k in ortam.yedek_klasoru.iterdir() if k.name != "20261203_060000"]) == 4
    assert "Yedek EKSİK" in (ortam.log_klasoru / "yedek.log").read_text(encoding="utf-8")


def test_postgresql_icin_pg_dump_yoksa_anlasilir_hata(ortam, monkeypatch):
    monkeypatch.setattr("araclar.yedekle.shutil.which", lambda _ad: None)
    pg = ortam.model_copy(update={"database_url": "postgresql+psycopg://k:s@localhost/kbtoprak"})
    ozet = yedek_al(pg, simdi=SIMDI)
    assert any("pg_dump bulunamadı" in h for h in ozet["hatalar"])
    assert ozet["model_dosyasi"] == 2  # model yedeği yine alınır
