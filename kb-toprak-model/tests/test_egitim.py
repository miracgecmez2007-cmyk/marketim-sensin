"""4. adım testleri: eğitim, değerlendirme, sabit test seti ve sürüm kaydı."""

import json

import joblib
import pytest
from sqlalchemy import select

from app.sabitler import BOLGELER
from app.tablolar import ModelSurumu
from ml.egitim import egit_ve_kaydet
from ml.sentetik_veri import SentetikAyarlar, sentetik_veri_uret, veritabanina_yaz
from ml.veri import HEDEFLER, TEST_SETI_DOSYASI


@pytest.fixture()
def egitilmis(istemci, test_ayarlari):
    """Geçici veritabanına 2.000 sentetik örnek yazar ve ilk modeli eğitir."""
    fabrika = istemci.app.state.oturum_fabrikasi
    with fabrika() as s:
        veritabanina_yaz(s, sentetik_veri_uret(SentetikAyarlar(adet=2000, tohum=11)))
        paket, olc, kiyas = egit_ve_kaydet(s, test_ayarlari.model_klasoru)
    return fabrika, test_ayarlari, paket, olc, kiyas


def test_model_basit_yontemlerden_iyi(egitilmis):
    *_, olc, kiyas = egitilmis
    for h in HEDEFLER:
        # Hiçbir şey öğrenmeyen "en sık sınıf"tan belirgin iyi, kural tavanından fazla uzak değil
        assert olc["hedefler"][h]["dogruluk"] > kiyas[h]["en_sik_sinif"] + 0.15
        assert olc["hedefler"][h]["dogruluk"] > kiyas[h]["etiket_kurali"] - 0.08
    assert 0.75 < olc["ortalama_dogruluk"] <= 0.95


def test_bolge_bazinda_olcum_var(egitilmis):
    *_, olc, _ = egitilmis
    assert set(olc["bolge_ortalama_dogruluk"]) == set(BOLGELER)
    for h in HEDEFLER:
        matris = olc["hedefler"][h]["karisiklik"]["matris"]
        assert sum(map(sum, matris)) == olc["test_adedi"]


def test_belirsiz_esigi_olculuyor(egitilmis):
    *_, olc, _ = egitilmis
    for h in HEDEFLER:
        v = olc["hedefler"][h]
        assert 0.5 < v["kapsama"] <= 1.0
        # Sentetik veride hatalar rastgele etiket gürültüsünden gelir; güven eşiği onları ayıramaz.
        # Bu yüzden yalnızca "eşik doğruluğu belirgin düşürmüyor" denetlenir (README > 4. adım notu).
        assert v["kapsanan_dogruluk"] >= v["dogruluk"] - 0.01


def test_aday_olarak_kaydedilir_ve_yeniden_yuklenir(egitilmis):
    fabrika, ayarlar, paket, olc, _ = egitilmis
    with fabrika() as s:
        kayit = s.scalars(select(ModelSurumu)).one()
    assert kayit.surum == "v1" and kayit.durum == "aday" and kayit.sentetik_veriyle
    klasor = ayarlar.model_klasoru / "v1"
    assert (klasor / "rapor.md").read_text(encoding="utf-8").count("SENTETİK") >= 1
    assert json.loads((klasor / "metrikler.json").read_text(encoding="utf-8"))["ortalama_dogruluk"] == olc["ortalama_dogruluk"]
    yuklenen = joblib.load(kayit.dosya_yolu)
    ornek = [{"bolge": "Akdeniz", "urun": "Pamuk", "ph": 7.8, "organik_madde_yuzde": 1.2, "toplam_azot_yuzde": 0.07,
              "fosfor_mg_kg": 25, "potasyum_mg_kg": 400, "nem_yuzde": 18, "ec_ds_m": 0.6, "kirec_yuzde": 12}]
    import pandas as pd

    tahmin = yuklenen.tahmin(pd.DataFrame(ornek))
    assert tahmin == paket.tahmin(pd.DataFrame(ornek))
    assert set(tahmin) == set(HEDEFLER)
    # Bilinmeyen ürün de hata vermeden tahmin edilir (kategori dışı → bilinmiyor)
    yuklenen.tahmin(pd.DataFrame([{**ornek[0], "urun": "Kivi"}]))


def test_sabit_test_seti_degismez_ikinci_surum_ayni_setle(egitilmis):
    fabrika, ayarlar, *_ , olc1, _ = egitilmis
    dosya = ayarlar.model_klasoru / TEST_SETI_DOSYASI
    ilk = json.loads(dosya.read_text(encoding="utf-8"))["ornek_idleri"]
    with fabrika() as s:
        # Yeni veri eklense de test seti aynı kalır
        veritabanina_yaz(s, sentetik_veri_uret(SentetikAyarlar(adet=300, tohum=99)))
        paket2, olc2, _ = egit_ve_kaydet(s, ayarlar.model_klasoru)
    assert paket2.surum == "v2"
    assert json.loads(dosya.read_text(encoding="utf-8"))["ornek_idleri"] == ilk
    assert olc2["test_adedi"] == olc1["test_adedi"]


def test_az_veriyle_egitim_reddedilir(istemci, test_ayarlari):
    with istemci.app.state.oturum_fabrikasi() as s:
        with pytest.raises(ValueError, match="en az 100"):
            egit_ve_kaydet(s, test_ayarlari.model_klasoru)
