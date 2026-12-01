"""v1 düzeltmeleri: 'test' kaynağı, iki ayrı test seti, gerçek test setinde en az 50 örnek kuralı, uzman şablonu."""

import csv
from pathlib import Path

import pytest
from sqlalchemy import select

from app.tablolar import Etiket, GeriBildirim, HasatSonucu, Oneri, ToprakOrnegi
from ml.dongu import dongu_kontrol, karsilastir, onayla, yeni_geri_bildirim_sayisi
from ml.sentetik_veri import SentetikAyarlar, sentetik_veri_uret, veritabanina_yaz
from ml.veri import etiketli_veri_yukle, gercek_test_kovasinda, gercek_test_verisi

PROJE = Path(__file__).resolve().parent.parent
ANALIZ = dict(bolge="Ege", urun="Pamuk", ph=7.4, organik_madde_yuzde=1.8, toplam_azot_yuzde=0.1,
              fosfor_mg_kg=14.0, potasyum_mg_kg=300.0, nem_yuzde=17.0, ec_ds_m=0.5, kirec_yuzde=8.0)


@pytest.fixture()
def ortam(istemci, test_ayarlari):
    fabrika = istemci.app.state.oturum_fabrikasi
    with fabrika() as s:
        veritabanina_yaz(s, sentetik_veri_uret(SentetikAyarlar(adet=1200, tohum=41)))
    return fabrika, test_ayarlari


def _etiketli_gercek(oturum, adet, hasatli=True, kaynak="gercek"):
    """Uzman etiketli (ve isteğe bağlı hasatlı) gerçek/test kayıtları ekler; kimlikleri döndürür."""
    idler = []
    for i in range(adet):
        o = ToprakOrnegi(kaynak=kaynak, **{**ANALIZ, "organik_madde_yuzde": 1.0 + (i % 30) / 10})
        oturum.add(o)
        oturum.flush()
        sinif = "yuksek" if o.organik_madde_yuzde < 2.5 else "orta"
        oturum.add(Etiket(ornek_id=o.id, kaynak=kaynak, etiketleyen="Test Uzmanı", azot_ihtiyaci=sinif,
                          fosfor_ihtiyaci="orta", potasyum_ihtiyaci="orta"))
        if hasatli:
            oturum.add(HasatSonucu(ornek_id=o.id, kaynak=kaynak, urun="Pamuk", verim_kg_da=480, oneri_uygulandi=False))
        idler.append(o.id)
    oturum.commit()
    return idler


# ---------- 1. "test" kaynağı ----------

def test_test_kayitlari_egitime_girmez(ortam):
    fabrika, _ = ortam
    with fabrika() as s:
        test_idleri = _etiketli_gercek(s, 5, kaynak="test")
        df = etiketli_veri_yukle(s)
        assert not set(test_idleri) & set(df["ornek_id"])
        assert set(df["kaynak"]) == {"sentetik"}


def test_sayac_yalniz_gercek_geri_bildirimi_sayar(ortam):
    fabrika, ayarlar = ortam
    with fabrika() as s:
        dongu_kontrol(s, ayarlar, zorla=True)
        ornek = ToprakOrnegi(kaynak="test", **ANALIZ)
        s.add(ornek)
        s.flush()
        test_oneri = Oneri(ornek_id=ornek.id, kaynak="test", azot_ihtiyaci="orta", fosfor_ihtiyaci="orta",
                           potasyum_ihtiyaci="orta", guven=0.8)
        s.add(test_oneri)
        s.flush()
        sentetik_oneri = s.scalars(select(Oneri).where(Oneri.kaynak == "sentetik")).first()
        s.add_all([GeriBildirim(oneri_id=test_oneri.id, kaynak="test", sonuc="ise_yaradi"),
                   GeriBildirim(oneri_id=sentetik_oneri.id, kaynak="sentetik", sonuc="ise_yaradi")])
        s.commit()
        assert yeni_geri_bildirim_sayisi(s) == 0


def test_api_test_kaynagini_kabul_eder(istemci):
    y = istemci.post("/oneriler", json={**ANALIZ, "kaynak": "test"})
    assert y.status_code == 503  # aktif model yok; ama 'test' kaynağı doğrulamadan geçti
    assert istemci.post("/oneriler", json={**ANALIZ, "kaynak": "deneme"}).status_code == 422


# ---------- 2. İki test seti ve 50 kuralı ----------

def test_gercek_test_seti_kuralı_ve_sizinti_yok(ortam):
    fabrika, ayarlar = ortam
    with fabrika() as s:
        hasatli = _etiketli_gercek(s, 80, hasatli=True)
        hasatsiz = _etiketli_gercek(s, 40, hasatli=False)
        gt = set(gercek_test_verisi(s)["ornek_id"])
        # Yalnızca kovadaki ve hasadı bilinen gerçek kayıtlar
        assert gt == {i for i in hasatli if gercek_test_kovasinda(i)}
        assert not gt & set(hasatsiz)
        assert 0.1 < len(gt) / len(hasatli) < 0.45  # ~%25
        from ml.egitim import egit_ve_kaydet

        paket, olc, _ = egit_ve_kaydet(s, ayarlar.model_klasoru, kaynak=None)
        assert olc["gercek_test"]["test_adedi"] == len(gt)
        # Kovadaki gerçek kayıtlar (hasatsız olanlar dahil) eğitime girmedi
        kovadaki = {i for i in hasatli + hasatsiz if gercek_test_kovasinda(i)}
        assert paket.egitim_veri_sayisi == len(etiketli_veri_yukle(s)) - len(kovadaki) - olc["test_adedi"]


def test_gercek_test_50den_azsa_hicbir_surum_daha_iyi_sayilmaz(ortam):
    fabrika, ayarlar = ortam
    kural50 = ayarlar.model_copy(update={"gercek_test_min": 50, "karsilastirma_min_artis": -1.0,
                                         "karsilastirma_max_besin_gerileme": 1.0, "karsilastirma_max_bolge_gerileme": 1.0})
    with fabrika() as s:
        v1 = dongu_kontrol(s, kural50, zorla=True)  # aktif model yok, gevşek kurallar: yine de reddedilir
        assert v1.durum == "reddedildi"
        karar = v1.metrikler["karar"]
        assert not karar["daha_iyi"] and karar["gercek_test_adedi"] == 0
        assert "en az 50" in karar["nedenler"][0]
        rapor = (Path(v1.dosya_yolu).with_name("rapor.md")).read_text(encoding="utf-8")
        assert "## Gerçek test seti" in rapor and "Gerçek test setinde 0 örnek var; en az 50 gerekir" in rapor
        assert "## Sentetik test seti" in rapor and "## Karşılaştırma kararı" in rapor and "Daha iyi değil" in rapor


def test_gercek_test_yeterliyse_karsilastirma_gercek_sette(ortam):
    fabrika, ayarlar = ortam
    kural = ayarlar.model_copy(update={"gercek_test_min": 5})
    with fabrika() as s:
        _etiketli_gercek(s, 80, hasatli=True)
        v1 = dongu_kontrol(s, kural, zorla=True)
        assert v1.metrikler["karar"]["kiyaslanan"] == "gercek_test_en_sik_sinif"
        assert v1.metrikler["gercek_test"]["test_adedi"] >= 5
        if v1.durum == "aday":
            onayla(s, v1.surum, "Test Uzmanı", kural)
            v2 = dongu_kontrol(s, kural, zorla=True)
            assert v2.metrikler["karar"]["kiyaslanan"] == "gercek_test"


def test_karsilastir_saf_kural(test_ayarlari):
    ayar50 = test_ayarlari.model_copy(update={"gercek_test_min": 50})
    iyi = {"ortalama_dogruluk": 0.99, "test_adedi": 100, "hedefler": {}, "gercek_test": {"test_adedi": 49}}
    sonuc = karsilastir(iyi, {"ortalama_dogruluk": 0.5, "test_adedi": 100}, ayar50)
    assert not sonuc["daha_iyi"] and "49 örnek" in sonuc["nedenler"][0]


def test_50_kurali_api_uzerinden_yeniden_egitimde(test_ayarlari):
    """API ile zorla yeniden eğitim: gerçek test seti boşken yeni sürüm reddedilir ve gerekçe döner."""
    from fastapi.testclient import TestClient

    from app.main import uygulama_olustur

    anahtar = "test-anahtari-0123456789"
    ayar = test_ayarlari.model_copy(update={"gercek_test_min": 50, "yonetici_anahtari": anahtar})
    c = TestClient(uygulama_olustur(ayar))
    with c.app.state.oturum_fabrikasi() as s:
        veritabanina_yaz(s, sentetik_veri_uret(SentetikAyarlar(adet=800, tohum=3)))
    y = c.post("/model/kontrol", json={"zorla": True}, headers={"X-Yonetici-Anahtari": anahtar}).json()
    assert y["egitildi"] and y["durum"] == "reddedildi" and not y["daha_iyi"]
    assert "Gerçek test setinde 0 örnek var; en az 50" in y["nedenler"][0]
    assert c.get("/saglik").json()["aktif_model"] is None


def test_50_kurali_dongu_disinda_egitilen_adayin_onayinda(ortam):
    """'python -m ml.egitim' gibi döngü dışında eğitilen aday onaylanırken de 50 kuralı uygulanır."""
    from ml.dongu import DonguHatasi
    from ml.egitim import egit_ve_kaydet

    fabrika, ayarlar = ortam
    kural50 = ayarlar.model_copy(update={"gercek_test_min": 50})
    with fabrika() as s:
        paket, _, _ = egit_ve_kaydet(s, ayarlar.model_klasoru, kaynak=None, gercek_min=50)
        with pytest.raises(DonguHatasi, match="en az 50"):
            onayla(s, paket.surum, "Test Uzmanı", kural50)
        rapor = (ayarlar.model_klasoru / paket.surum / "rapor.md").read_text(encoding="utf-8")
        assert "Gerçek test setinde 0 örnek var; en az 50 gerekir" in rapor


# ---------- 3. Uzman şablonu ----------

def test_uzman_sablonu_turkce_ve_dogru_sutunlu():
    dosya = PROJE / "sablonlar" / "uzman_doz_ve_guvenli_sinir_tablosu.csv"
    ham = dosya.read_bytes()
    assert ham.startswith(b"\xef\xbb\xbf")  # Excel'de Türkçe harfler için UTF-8 BOM
    satirlar = list(csv.reader(ham.decode("utf-8-sig").splitlines(), delimiter=";"))
    assert satirlar[0][0].startswith("# UZMAN İÇİN")  # uzman için açıklama satırı (aktarımda atlanır)
    assert satirlar[1] == ["ürün", "bölge", "besin", "alt sınır", "üst sınır", "birim", "kaynak / not"]
    govde = satirlar[2:]
    assert govde and all(len(r) == 7 for r in govde)
    assert all(r[3] == "" and r[4] == "" for r in govde)  # sayılar uzmana bırakıldı
    assert {r[2] for r in govde} == {"N (azot)", "P2O5 (fosfor)", "K2O (potasyum)"}
    assert {r[5] for r in govde} == {"kg/dönüm saf besin"}
    assert (PROJE / "sablonlar" / "OKUBENI.txt").read_text(encoding="utf-8-sig").count("üst sınır") >= 1


# ---------- Geçiş aracı ----------

def test_sqlite_sema_yenileme_kimlikleri_korur(tmp_path):
    from app.db import motor_olustur, oturum_fabrikasi, tablolari_olustur
    from araclar.sqlite_sema_yenile import sema_yenile, test_olarak_isaretle

    db = tmp_path / "eski.db"
    motor = motor_olustur(f"sqlite:///{db.as_posix()}")
    tablolari_olustur(motor)
    with oturum_fabrikasi(motor)() as s:
        veritabanina_yaz(s, sentetik_veri_uret(SentetikAyarlar(adet=150, tohum=2)))
        ornek_id = s.scalars(select(Oneri.ornek_id)).first()
        idler = sorted(s.scalars(select(ToprakOrnegi.id)).all())
    motor.dispose()
    sayilar = sema_yenile(db)
    assert sayilar["toprak_ornekleri"] == 150 and sayilar["etiketler"] == 150
    assert list(tmp_path.glob("eski_yedek_*.db"))
    isaret = test_olarak_isaretle(db, [ornek_id])
    assert isaret["toprak_ornekleri"] == 1 and isaret["oneriler"] >= 1
    motor = motor_olustur(f"sqlite:///{db.as_posix()}")
    with oturum_fabrikasi(motor)() as s:
        assert sorted(s.scalars(select(ToprakOrnegi.id)).all()) == idler
        assert s.get(ToprakOrnegi, ornek_id).kaynak == "test"
        assert {o.kaynak for o in s.scalars(select(Oneri).where(Oneri.ornek_id == ornek_id))} == {"test"}
    motor.dispose()
