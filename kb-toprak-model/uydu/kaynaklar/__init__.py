"""Uydu veri kaynakları. Yeni sağlayıcı (ör. Copernicus Data Space) eklemek için UyduKaynagi'ndan
türeyen bir sınıf yazıp kaynak_olustur() içine eklemek yeterlidir."""

from uydu.kaynaklar.temel import (  # noqa: F401
    BaglantiHatasi,
    BantVerisi,
    IstekLimitiHatasi,
    KaynakHatasi,
    Sahne,
    UyduKaynagi,
)


def kaynak_olustur(ayarlar) -> "UyduKaynagi":
    """Ayardaki sağlayıcıya göre kaynak nesnesi."""
    if ayarlar.uydu_saglayici == "planetary-computer":
        from uydu.kaynaklar.planetary import PlanetaryComputerKaynagi

        return PlanetaryComputerKaynagi(ayarlar.uydu_stac_adresi, ayarlar.pc_abonelik_anahtari)
    raise KaynakHatasi(f"Tanınmayan uydu veri sağlayıcısı: {ayarlar.uydu_saglayici!r} "
                       "(şimdilik yalnızca 'planetary-computer').")
