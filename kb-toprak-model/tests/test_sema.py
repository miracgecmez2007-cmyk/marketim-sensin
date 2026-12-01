"""2. adım testleri: veri şeması, kısıtlar ve giriş doğrulama."""

from datetime import date, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from app.semalar import GuvenliSinirGirdi, HasatSonucuGirdi, ToprakOrnegiGirdi
from app.tablolar import GeriBildirim, GuvenliSinir, HasatSonucu, ModelSurumu, Oneri, ToprakOrnegi

TABLOLAR = {"toprak_ornekleri", "etiketler", "model_surumleri", "oneriler", "geri_bildirimler", "hasat_sonuclari", "guvenli_sinirlar"}


def ornek_degerleri(**degisen):
    """Geçerli bir toprak örneği; testler istedikleri alanı değiştirir."""
    degerler = dict(
        kaynak="sentetik", bolge="Akdeniz", il="Adana", urun="Pamuk", ph=7.6, organik_madde_yuzde=1.4,
        toplam_azot_yuzde=0.09, fosfor_mg_kg=9.0, potasyum_mg_kg=310.0, nem_yuzde=18.0, ec_ds_m=0.9, kirec_yuzde=14.0,
    )
    degerler.update(degisen)
    return degerler


def oneri_degerleri(ornek, **degisen):
    degerler = dict(
        ornek=ornek, kaynak="sentetik", azot_ihtiyaci="orta", fosfor_ihtiyaci="yuksek", potasyum_ihtiyaci="dusuk",
        iyilestirmeler=["organik_madde_artir"], guven=0.7, uzmana_danis=True,
    )
    degerler.update(degisen)
    return degerler


@pytest.fixture()
def oturum(istemci):
    """Uygulamanın (geçici) veritabanına bağlı bir oturum."""
    fabrika = istemci.app.state.oturum_fabrikasi
    with fabrika() as s:
        yield s


def test_tum_tablolar_olusturuluyor(istemci):
    tablolar = set(inspect(istemci.app.state.motor).get_table_names())
    assert TABLOLAR <= tablolar


def test_tam_zincir_kaydedilir(oturum):
    ornek = ToprakOrnegi(**ornek_degerleri())
    oneri = Oneri(**oneri_degerleri(ornek))
    oturum.add_all([ornek, oneri, GeriBildirim(oneri=oneri, kaynak="sentetik", sonuc="ise_yaradi")])
    oturum.add(HasatSonucu(ornek=ornek, oneri_id=None, kaynak="sentetik", urun="Pamuk", verim_kg_da=480,
                           oneri_uygulandi=True, kontrol_verim_kg_da=470))
    oturum.commit()

    kayit = oturum.scalars(select(ToprakOrnegi)).one()
    assert kayit.oneriler[0].geri_bildirimler[0].sonuc == "ise_yaradi"
    assert kayit.hasatlar[0].verim_kg_da == 480
    # Sınırlar onaylanana kadar miktar boş kalır
    assert kayit.oneriler[0].miktarlar_kg_da is None


@pytest.mark.parametrize("alan,deger", [
    ("ph", 70), ("organik_madde_yuzde", -1), ("fosfor_mg_kg", 5000), ("nem_yuzde", 120),
    ("bolge", "Avrupa"), ("kaynak", "uydurma"), ("ec_ds_m", 99),
])
def test_gecersiz_ornek_veritabaninda_reddedilir(oturum, alan, deger):
    oturum.add(ToprakOrnegi(**ornek_degerleri(**{alan: deger})))
    with pytest.raises(IntegrityError):
        oturum.commit()


def test_olmayan_oneriye_geri_bildirim_reddedilir(oturum):
    oturum.add(GeriBildirim(oneri_id=999, kaynak="gercek", sonuc="yaramadi"))
    with pytest.raises(IntegrityError):
        oturum.commit()


def test_ornek_silinince_bagli_kayitlar_silinir(oturum):
    ornek = ToprakOrnegi(**ornek_degerleri())
    oneri = Oneri(**oneri_degerleri(ornek))
    oturum.add_all([ornek, oneri, GeriBildirim(oneri=oneri, kaynak="sentetik", sonuc="emin_degilim")])
    oturum.commit()
    oturum.delete(ornek)
    oturum.commit()
    assert oturum.scalars(select(Oneri)).all() == []
    assert oturum.scalars(select(GeriBildirim)).all() == []


def _model(surum, durum):
    return ModelSurumu(surum=surum, durum=durum, sentetik_veriyle=True, egitim_veri_sayisi=100, dosya_yolu=f"{surum}.joblib")


def test_ayni_anda_tek_aktif_model(oturum):
    oturum.add_all([_model("v1", "aktif"), _model("v2", "aday"), _model("v3", "aday")])
    oturum.commit()  # birden çok aday olabilir
    oturum.add(_model("v4", "aktif"))
    with pytest.raises(IntegrityError):
        oturum.commit()


def test_guvenli_sinir_kurallari(oturum):
    sinir = dict(urun="Pamuk", besin="N", ust_sinir_kg_da=15, kaynak_belge="Uzman tablosu", onaylayan="Ziraat Müh. Örnek",
                 onay_tarihi=date(2026, 12, 1))
    oturum.add(GuvenliSinir(**sinir))
    oturum.commit()
    # Aynı ürün ve besin için ikinci sınır olamaz
    oturum.add(GuvenliSinir(**sinir))
    with pytest.raises(IntegrityError):
        oturum.commit()
    oturum.rollback()
    # Onaylayan boş olamaz
    oturum.add(GuvenliSinir(**{**sinir, "besin": "K2O", "onaylayan": "  "}))
    with pytest.raises(IntegrityError):
        oturum.commit()


def test_giris_dogrulama_anlasilir_hata_verir():
    with pytest.raises(ValidationError) as hata:
        ToprakOrnegiGirdi(**ornek_degerleri(ph=14))
    assert "ph" in str(hata.value)
    with pytest.raises(ValidationError):
        ToprakOrnegiGirdi(**ornek_degerleri(bolge="Avrupa"))
    with pytest.raises(ValidationError):
        ToprakOrnegiGirdi(**ornek_degerleri(numune_tarihi=date.today() + timedelta(days=1)))
    with pytest.raises(ValidationError):
        HasatSonucuGirdi(ornek_id=1, urun="Pamuk", verim_kg_da=-5, oneri_uygulandi=True)
    with pytest.raises(ValidationError):
        GuvenliSinirGirdi(urun="Pamuk", besin="N", ust_sinir_kg_da=15, kaynak_belge="x", onaylayan="Ali Veli",
                          onay_tarihi=date(2026, 12, 1))
    # Geçerli giriş kabul edilir; boşluklar temizlenir
    g = ToprakOrnegiGirdi(**ornek_degerleri(urun="  Pamuk  "))
    assert g.urun == "Pamuk"
