"""1. adım testleri: servis ayağa kalkıyor mu, veritabanına bağlanıyor mu?"""


def test_saglik_ucu_calisiyor(istemci, test_ayarlari):
    yanit = istemci.get("/saglik")
    assert yanit.status_code == 200
    govde = yanit.json()
    assert govde["durum"] == "calisiyor"
    assert govde["veritabani"] == "baglandi"
    assert govde["veritabani_turu"] == ("sqlite" if test_ayarlari.database_url.startswith("sqlite") else "postgresql")
    # Henüz eğitilmiş model yok
    assert govde["aktif_model"] is None


def test_model_klasoru_olusturuluyor(test_ayarlari, istemci):
    assert test_ayarlari.model_klasoru.is_dir()


def test_gerekli_paketler_yuklu():
    # Sonraki adımlarda kullanılacak makine öğrenmesi paketleri içe aktarılabiliyor mu?
    import lightgbm  # noqa: F401
    import pandas  # noqa: F401
    import sklearn  # noqa: F401
