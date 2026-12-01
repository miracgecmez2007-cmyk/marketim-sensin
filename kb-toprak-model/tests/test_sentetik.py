"""3. adım testleri: sentetik veri üreteci."""

import pandas as pd
import pytest
from sqlalchemy import func, select

from app.tablolar import Etiket, GeriBildirim, HasatSonucu, Oneri, ToprakOrnegi
from ml.etiket_kurali import ihtiyac_siniflari, iyilestirme_kodlari
from ml.sentetik_veri import SentetikAyarlar, ozet, sentetik_veri_uret, veritabanina_yaz


@pytest.fixture(scope="module")
def veri():
    return sentetik_veri_uret(SentetikAyarlar(adet=3000, tohum=7))


def test_ayni_tohum_ayni_veri():
    a = sentetik_veri_uret(SentetikAyarlar(adet=200, tohum=1))
    b = sentetik_veri_uret(SentetikAyarlar(adet=200, tohum=1))
    c = sentetik_veri_uret(SentetikAyarlar(adet=200, tohum=2))
    assert a.ornekler == b.ornekler and a.etiketler == b.etiketler and a.hasatlar == b.hasatlar
    assert a.ornekler != c.ornekler


def test_her_kayit_sentetik_etiketli(veri):
    for liste in (veri.ornekler, veri.etiketler, veri.oneriler, veri.geri_bildirimler, veri.hasatlar):
        assert liste and all(k["kaynak"] == "sentetik" for k in liste)
    assert all("SENTETİK" in o["notlar"] for o in veri.ornekler)


def test_degerler_sema_araliklarinda(veri):
    df = pd.DataFrame(veri.ornekler)
    assert df["ph"].between(3, 10).all()
    assert df["organik_madde_yuzde"].between(0, 30).all()
    assert df["toplam_azot_yuzde"].between(0, 2).all()
    assert df["fosfor_mg_kg"].between(0, 500).all()
    assert df["potasyum_mg_kg"].between(0, 3000).all()
    assert df["nem_yuzde"].between(0, 100).all()
    assert df["ec_ds_m"].between(0, 50).all()


def test_bolgesel_egilimler(veri):
    ort = pd.DataFrame(veri.ornekler).groupby("bolge").mean(numeric_only=True)
    # Karadeniz daha asidik ve organik maddece zengin; Güneydoğu en düşük organik madde
    assert ort.loc["Karadeniz", "ph"] < ort.loc["Akdeniz", "ph"] - 1
    assert ort.loc["Karadeniz", "organik_madde_yuzde"] > ort.loc["Güneydoğu Anadolu", "organik_madde_yuzde"] * 2
    # Azot organik maddeyle güçlü ilişkili
    df = pd.DataFrame(veri.ornekler)
    assert df["organik_madde_yuzde"].corr(df["toplam_azot_yuzde"]) > 0.8


def test_sinif_dagilimi_dengesiz_degil(veri):
    et = pd.DataFrame(veri.etiketler)
    for sutun in ("azot_ihtiyaci", "fosfor_ihtiyaci", "potasyum_ihtiyaci"):
        oranlar = et[sutun].value_counts(normalize=True)
        assert set(oranlar.index) == {"dusuk", "orta", "yuksek"}
        assert oranlar.max() < 0.80 and oranlar.min() > 0.05


def test_etiket_gurultusu_yaklasik_yuzde_on(veri):
    g = ozet(veri)["gurultu_orani"]
    assert all(0.07 <= v <= 0.13 for v in g.values())


def test_etiket_kurali_ornekleri():
    temel = dict(urun="Buğday", ph=7.0, organik_madde_yuzde=1.5, fosfor_mg_kg=25, potasyum_mg_kg=200, kirec_yuzde=5, nem_yuzde=20)
    assert ihtiyac_siniflari(temel) == {"azot_ihtiyaci": "yuksek", "fosfor_ihtiyaci": "dusuk", "potasyum_ihtiyaci": "orta"}
    # Mısırda azot eşiği 0,5 yukarı kayar: OM 2,2 buğdayda "orta", mısırda "yuksek"
    assert ihtiyac_siniflari({**temel, "organik_madde_yuzde": 2.2})["azot_ihtiyaci"] == "orta"
    assert ihtiyac_siniflari({**temel, "urun": "Mısır", "organik_madde_yuzde": 2.2})["azot_ihtiyaci"] == "yuksek"
    # Yüksek pH + kireç fosfor ihtiyacını bir basamak artırır
    assert ihtiyac_siniflari({**temel, "fosfor_mg_kg": 15, "ph": 8.2, "kirec_yuzde": 20})["fosfor_ihtiyaci"] == "yuksek"
    kodlar = iyilestirme_kodlari({**temel, "ph": 5.0, "ec_ds_m": 6, "nem_yuzde": 5})
    assert {"organik_madde_artir", "kireclemeyi_degerlendir", "tuzluluk_yonetimi", "sulama_duzenini_gozden_gecir"} <= set(kodlar)


def test_dogru_oneri_daha_cok_ise_yaradi(veri):
    # 5. adımdaki döngünün öğreneceği sinyal: doğru öneriler daha sık "işe yaradı" alır
    temiz = veri.temiz_etiketler
    dogru, yanlis = [], []
    for g in veri.geri_bildirimler:
        o = veri.oneriler[g["oneri_sira"]]
        ayni = all(o[k] == temiz[o["ornek_sira"]][k] for k in ("azot_ihtiyaci", "fosfor_ihtiyaci", "potasyum_ihtiyaci"))
        (dogru if ayni else yanlis).append(g["sonuc"] == "ise_yaradi")
    assert sum(dogru) / len(dogru) > sum(yanlis) / len(yanlis) + 0.2


def test_veritabanina_yazma_ve_yalniz_sentetigi_temizleme(istemci):
    fabrika = istemci.app.state.oturum_fabrikasi
    with fabrika() as s:
        gercek = ToprakOrnegi(kaynak="gercek", bolge="Ege", urun="Zeytin", ph=7.2, organik_madde_yuzde=1.9,
                              toplam_azot_yuzde=0.1, fosfor_mg_kg=12, potasyum_mg_kg=250, nem_yuzde=15)
        s.add(gercek)
        s.commit()
        kucuk = sentetik_veri_uret(SentetikAyarlar(adet=300, tohum=3))
        sayi = veritabanina_yaz(s, kucuk)
        assert sayi["ornek"] == 300
        assert s.scalar(select(func.count()).select_from(Etiket)) == 300
        assert s.scalar(select(func.count()).select_from(Oneri)) == len(kucuk.oneriler)
        # Yeniden yazarken temizle: sentetikler değişir, gerçek kayıt kalır
        veritabanina_yaz(s, sentetik_veri_uret(SentetikAyarlar(adet=100, tohum=4)), temizle=True)
        assert s.scalar(select(func.count()).select_from(ToprakOrnegi).where(ToprakOrnegi.kaynak == "sentetik")) == 100
        assert s.scalar(select(func.count()).select_from(ToprakOrnegi).where(ToprakOrnegi.kaynak == "gercek")) == 1
        for tablo in (GeriBildirim, HasatSonucu, Oneri, Etiket):
            assert s.scalar(select(func.count()).select_from(tablo).where(tablo.kaynak == "gercek")) == 0
