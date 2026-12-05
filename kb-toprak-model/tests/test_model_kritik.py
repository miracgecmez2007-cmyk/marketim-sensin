"""Kritik güvenlik kuralları – her test çalıştırmasında, eğitilmiş bir modelle rastgele ve uç girdilerle denenir.

Ayrıntılı ve büyük çaplı sürüm: python -m araclar.model_kritik_test (rapor üretir).
"""

import numpy as np

from araclar.model_kritik_test import guvenlik_testleri, siniflar_ve_guven
from tests.test_api import ANAHTAR, Y, aktif_api, api  # noqa: F401  (fixture'lar)


def _paket(istemci):
    from app.servis import _paket_yukle
    from ml.dongu import aktif_surum

    with istemci.app.state.oturum_fabrikasi() as s:
        return _paket_yukle(aktif_surum(s).dosya_yolu)


def test_guvenlik_kurallari_rastgele_ve_uc_girdilerde_bozulmaz(aktif_api):
    paket = _paket(aktif_api)
    with aktif_api.app.state.oturum_fabrikasi() as oturum:
        sonuc = guvenlik_testleri(oturum, aktif_api.app.state.ayarlar, paket, 150, np.random.default_rng(7))
    assert sum(sonuc["sayac"].values()) == 0, sonuc["ornek_hata"]
    for kural in ("A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9"):
        assert sonuc["denenen"][kural] > 0, f"{kural} hiç denenmedi"
    assert sonuc["a10"] is True  # üretimde sentetik model reddedildi
    assert sonuc["istatistik"]["kirpilan"] > 0  # sınırı aşan bozuk tablolar gerçekten kırpıldı


def test_besin_azalinca_ihtiyac_azalmaz(aktif_api):
    """Tarımsal tutarlılık: fosfor %40 azalınca fosfor ihtiyacı düşmemeli (en fazla %1 istisna)."""
    from araclar.model_kritik_test import SIRA, gercekci_girdiler
    import pandas as pd

    paket = _paket(aktif_api)
    df = pd.DataFrame([g for g, _ in gercekci_girdiler(400, 99)])
    df = df[df["urun"].isin(paket.urun_kategorileri)].reset_index(drop=True)
    once, _ = siniflar_ve_guven(paket, df)
    az = df.copy()
    az["fosfor_mg_kg"] *= 0.6
    sonra, _ = siniflar_ve_guven(paket, az)
    ters = np.mean([SIRA[b] < SIRA[a] for a, b in zip(once["fosfor_ihtiyaci"], sonra["fosfor_ihtiyaci"])])
    assert ters <= 0.01
