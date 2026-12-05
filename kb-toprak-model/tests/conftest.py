"""Testler için ortak hazırlık: her test geçici bir veritabanı ve model klasörüyle çalışır."""

import os

# joblib'in Windows'taki çekirdek sayısı uyarısını önler (paketler içe aktarılmadan önce ayarlanmalı)
os.environ.setdefault("LOKY_MAX_CPU_COUNT", str(os.cpu_count() or 1))

import pytest  # noqa: E402
from fastapi.testclient import TestClient

from app.config import Ayarlar
from app.main import uygulama_olustur


# PostgreSQL'de çalıştırmak için (her test kendi geçici veritabanını alır, sonunda silinir):
#   $env:KBT_TEST_PG = "postgresql+psycopg://kullanici@127.0.0.1:5432/postgres"; .venv\Scripts\python -m pytest
# Boşsa testler SQLite dosyasıyla çalışır (varsayılan).
PG_YONETICI = os.environ.get("KBT_TEST_PG")


@pytest.fixture()
def test_ayarlari(tmp_path) -> Ayarlar:
    """Gerçek veritabanına dokunmayan geçici ayarlar."""
    # gercek_test_min=0: eski testler sentetik karşılaştırmayla çalışır; 50 kuralı ayrı testlerde sınanır
    adres = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    pg_ad = None
    if PG_YONETICI:
        import uuid

        from sqlalchemy import create_engine, text

        pg_ad = "kbt_test_" + uuid.uuid4().hex[:12]
        yonetici = create_engine(PG_YONETICI, isolation_level="AUTOCOMMIT")
        with yonetici.connect() as b:
            b.execute(text(f'CREATE DATABASE "{pg_ad}"'))
        yonetici.dispose()
        adres = PG_YONETICI.rsplit("/", 1)[0] + "/" + pg_ad
    yield Ayarlar(database_url=adres, model_klasoru=tmp_path / "modeller", gercek_test_min=0)
    if pg_ad:
        from sqlalchemy import create_engine, text

        yonetici = create_engine(PG_YONETICI, isolation_level="AUTOCOMMIT")
        with yonetici.connect() as b:
            b.execute(text(f'DROP DATABASE IF EXISTS "{pg_ad}" WITH (FORCE)'))
        yonetici.dispose()


@pytest.fixture()
def istemci(test_ayarlari) -> TestClient:
    """API'ye istek atan test istemcisi."""
    return TestClient(uygulama_olustur(test_ayarlari))
