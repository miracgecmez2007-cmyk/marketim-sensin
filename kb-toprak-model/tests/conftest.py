"""Testler için ortak hazırlık: her test geçici bir veritabanı ve model klasörüyle çalışır."""

import os

# joblib'in Windows'taki çekirdek sayısı uyarısını önler (paketler içe aktarılmadan önce ayarlanmalı)
os.environ.setdefault("LOKY_MAX_CPU_COUNT", str(os.cpu_count() or 1))

import pytest  # noqa: E402
from fastapi.testclient import TestClient

from app.config import Ayarlar
from app.main import uygulama_olustur


@pytest.fixture()
def test_ayarlari(tmp_path) -> Ayarlar:
    """Gerçek veritabanına dokunmayan geçici ayarlar."""
    # gercek_test_min=0: eski testler sentetik karşılaştırmayla çalışır; 50 kuralı ayrı testlerde sınanır
    return Ayarlar(
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        model_klasoru=tmp_path / "modeller",
        gercek_test_min=0,
    )


@pytest.fixture()
def istemci(test_ayarlari) -> TestClient:
    """API'ye istek atan test istemcisi."""
    return TestClient(uygulama_olustur(test_ayarlari))
