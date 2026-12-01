"""5. adım testleri: kendini geliştirme döngüsü."""

import json

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.main import uygulama_olustur
from app.semalar import GeriBildirimGirdi
from app.servis import geri_bildirim_ekle
from app.tablolar import Etiket, GeriBildirim, ModelOlayi, ModelSurumu, Oneri
from ml.dongu import DonguHatasi, aktif_surum, dongu_kontrol, geri_don, karsilastir, onayla, reddet
from ml.sentetik_veri import SentetikAyarlar, sentetik_veri_uret, veritabanina_yaz
from ml.veri import HEDEFLER, TEST_SETI_DOSYASI, inceleme_listesi, zayif_etiketli_veri_yukle


# ---------- Saf karşılaştırma kuralı ----------

def _metrik(ort, besin=None, bolge=None, test=1000, en_sik=0.5):
    besin = besin or {h: ort for h in HEDEFLER}
    return {"ortalama_dogruluk": ort, "test_adedi": test,
            "hedefler": {h: {"dogruluk": besin[h]} for h in HEDEFLER},
            "bolge_ortalama_dogruluk": bolge or {"Ege": ort, "Akdeniz": ort},
            "karsilastirma": {h: {"en_sik_sinif": en_sik} for h in HEDEFLER}}


def test_karsilastirma_kurali(test_ayarlari):
    a = test_ayarlari
    assert karsilastir(_metrik(0.91), _metrik(0.90), a)["daha_iyi"]
    assert not karsilastir(_metrik(0.902), _metrik(0.90), a)["daha_iyi"]  # 0,5 puandan az artış
    # Ortalama iyi ama bir besin 1 puandan fazla geriliyor
    besin = {"azot_ihtiyaci": 0.95, "fosfor_ihtiyaci": 0.93, "potasyum_ihtiyaci": 0.875}
    sonuc = karsilastir(_metrik(0.918, besin=besin), _metrik(0.90), a)
    assert not sonuc["daha_iyi"] and any("potasyum" in n for n in sonuc["nedenler"])
    # Ortalama iyi ama bir bölge 2 puandan fazla geriliyor
    sonuc = karsilastir(_metrik(0.92, bolge={"Ege": 0.95, "Akdeniz": 0.87}), _metrik(0.90), a)
    assert not sonuc["daha_iyi"] and any("Akdeniz" in n for n in sonuc["nedenler"])
    # Farklı test seti: karşılaştırma geçersiz
    assert not karsilastir(_metrik(0.95, test=900), _metrik(0.90), a)["daha_iyi"]
    # Aktif model yoksa: en sık sınıftan en az 0,10 iyi olmalı
    assert karsilastir(_metrik(0.80, en_sik=0.6), None, a)["daha_iyi"]
    assert not karsilastir(_metrik(0.65, en_sik=0.6), None, a)["daha_iyi"]


# ---------- Veritabanıyla uçtan uca ----------

@pytest.fixture()
def ortam(istemci, test_ayarlari):
    fabrika = istemci.app.state.oturum_fabrikasi
    with fabrika() as s:
        veritabanina_yaz(s, sentetik_veri_uret(SentetikAyarlar(adet=1500, tohum=21)))
    # Testlerde eşik küçük tutulur
    return fabrika, test_ayarlari.model_copy(update={"yeniden_egitim_esigi": 30})


def _geri_bildirim_ver(oturum, adet, sonuc="ise_yaradi"):
    oneri_idleri = oturum.scalars(select(Oneri.id).order_by(Oneri.id).limit(adet)).all()
    for i in oneri_idleri:
        geri_bildirim_ekle(oturum, GeriBildirimGirdi(oneri_id=i, kaynak="sentetik", sonuc=sonuc))


def _olaylar(oturum):
    return oturum.scalars(select(ModelOlayi.olay).order_by(ModelOlayi.id)).all()


def test_ilk_model_onaylanir_ve_olaylar_kaydedilir(ortam):
    fabrika, ayarlar = ortam
    with fabrika() as s:
        v1 = dongu_kontrol(s, ayarlar, zorla=True)
        assert v1.surum == "v1" and v1.durum == "aday" and v1.metrikler["karar"]["daha_iyi"]
        assert aktif_surum(s) is None  # onaysız devreye girmez
        with pytest.raises(DonguHatasi, match="adı gerekli"):
            onayla(s, "v1", "", ayarlar)
        onayla(s, "v1", "Test Uzmanı", ayarlar)
        assert aktif_surum(s).surum == "v1" and s.get(ModelSurumu, v1.id).onaylayan == "Test Uzmanı"
        assert _olaylar(s) == ["esik_tetikledi", "egitim", "karsilastirma", "onay"]
        with pytest.raises(DonguHatasi, match="durumu 'aktif'"):
            onayla(s, "v1", "Test Uzmanı", ayarlar)


def _gercek_oneriler(oturum, ayarlar, adet):
    """Aktif modelden 'gercek' kaynaklı öneriler üretir (geri bildirim sayacını sınamak için)."""
    from app.semalar import ToprakOrnegiGirdi
    from app.servis import oneri_uret

    analiz = dict(kaynak="gercek", bolge="Ege", urun="Pamuk", ph=7.4, organik_madde_yuzde=1.8, toplam_azot_yuzde=0.1,
                  fosfor_mg_kg=14, potasyum_mg_kg=300, nem_yuzde=17, ec_ds_m=0.5, kirec_yuzde=8)
    return [oneri_uret(oturum, ToprakOrnegiGirdi(**analiz), ayarlar)["oneri_id"] for _ in range(adet)]


def test_esik_dolmadan_egitim_baslamaz_ve_yalniz_gercek_sayilir(ortam):
    fabrika, ayarlar = ortam
    with fabrika() as s:
        onayla(s, dongu_kontrol(s, ayarlar, zorla=True).surum, "Test Uzmanı", ayarlar)
        # Sentetik geri bildirimler sayaca girmez
        _geri_bildirim_ver(s, 40)
        assert dongu_kontrol(s, ayarlar) is None
        gercek = _gercek_oneriler(s, ayarlar, 30)
        for i in gercek[:29]:
            geri_bildirim_ekle(s, GeriBildirimGirdi(oneri_id=i, kaynak="gercek", sonuc="ise_yaradi"))
        assert dongu_kontrol(s, ayarlar) is None
        geri_bildirim_ekle(s, GeriBildirimGirdi(oneri_id=gercek[29], kaynak="gercek", sonuc="yaramadi"))
        yeni = dongu_kontrol(s, ayarlar)
        assert yeni is not None and yeni.surum == "v2"
        # Daha iyi değilse kendiliğinden reddedilir, daha iyiyse onay bekler; hiçbir durumda kendiliğinden aktif olmaz
        assert yeni.durum in ("aday", "reddedildi") and aktif_surum(s).surum == "v1"


def test_daha_iyi_olmayan_model_reddedilir_ve_onaylanamaz(ortam):
    fabrika, ayarlar = ortam
    katı = ayarlar.model_copy(update={"karsilastirma_min_artis": 0.5})  # imkânsız eşik
    with fabrika() as s:
        onayla(s, dongu_kontrol(s, ayarlar, zorla=True).surum, "Test Uzmanı", ayarlar)
        v2 = dongu_kontrol(s, katı, zorla=True)
        assert v2.durum == "reddedildi" and v2.metrikler["karar"]["nedenler"]
        with pytest.raises(DonguHatasi, match="durumu 'reddedildi'"):
            onayla(s, "v2", "Test Uzmanı", katı)
        assert aktif_surum(s).surum == "v1"


def test_bozuk_etiketle_egitilen_model_kendiliginden_reddedilir(ortam, test_ayarlari):
    fabrika, ayarlar = ortam
    with fabrika() as s:
        onayla(s, dongu_kontrol(s, ayarlar, zorla=True).surum, "Test Uzmanı", ayarlar)
        # Test setine dokunmadan eğitim etiketlerinin %60'ını rastgele boz
        test_idleri = set(json.loads((test_ayarlari.model_klasoru / TEST_SETI_DOSYASI).read_text(encoding="utf-8"))["ornek_idleri"])
        rng = np.random.default_rng(0)
        for e in s.scalars(select(Etiket)).all():
            if e.ornek_id not in test_idleri and rng.random() < 0.6:
                for h in HEDEFLER:
                    setattr(e, h, str(rng.choice(["dusuk", "orta", "yuksek"])))
        s.commit()
        v2 = dongu_kontrol(s, ayarlar, zorla=True)  # varsayılan "daha iyi" kuralıyla
        assert v2.durum == "reddedildi"
        assert v2.metrikler["ortalama_dogruluk"] < s.scalars(select(ModelSurumu).where(ModelSurumu.surum == "v1")).one().metrikler["ortalama_dogruluk"]
        assert aktif_surum(s).surum == "v1"


def test_onay_ve_geri_donus(ortam):
    fabrika, ayarlar = ortam
    gevsek = ayarlar.model_copy(update={"karsilastirma_min_artis": -1.0, "karsilastirma_max_besin_gerileme": 1.0,
                                        "karsilastirma_max_bolge_gerileme": 1.0})
    with fabrika() as s:
        onayla(s, dongu_kontrol(s, ayarlar, zorla=True).surum, "Test Uzmanı", ayarlar)
        v2 = dongu_kontrol(s, gevsek, zorla=True)
        assert v2.durum == "aday"
        onayla(s, "v2", "Test Uzmanı", gevsek)
        assert aktif_surum(s).surum == "v2"
        assert s.scalars(select(ModelSurumu.durum).where(ModelSurumu.surum == "v1")).one() == "arsiv"
        geri_don(s, "v1", "Test Uzmanı", gevsek)
        assert aktif_surum(s).surum == "v1"
        assert s.scalars(select(ModelSurumu.durum).where(ModelSurumu.surum == "v2")).one() == "arsiv"
        with pytest.raises(DonguHatasi, match="yalnızca arşivdeki"):
            geri_don(s, "v1", "Test Uzmanı", gevsek)
        # Elle red: yeni aday reddedilir
        v3 = dongu_kontrol(s, gevsek, zorla=True)
        reddet(s, v3.surum, "Test Uzmanı", "sahada denenmedi")
        assert s.get(ModelSurumu, v3.id).durum == "reddedildi"
        assert _olaylar(s).count("geri_donus") == 1


def test_eski_karsilastirmayla_onay_engellenir(ortam):
    fabrika, ayarlar = ortam
    gevsek = ayarlar.model_copy(update={"karsilastirma_min_artis": -1.0, "karsilastirma_max_besin_gerileme": 1.0,
                                        "karsilastirma_max_bolge_gerileme": 1.0})
    with fabrika() as s:
        onayla(s, dongu_kontrol(s, ayarlar, zorla=True).surum, "Test Uzmanı", ayarlar)
        dongu_kontrol(s, gevsek, zorla=True)  # v2: v1'e karşı
        dongu_kontrol(s, gevsek, zorla=True)  # v3: v1'e karşı
        onayla(s, "v3", "Test Uzmanı", gevsek)
        # v2 hâlâ v1'e göre karşılaştırılmış: şimdi aktif v3 olduğu için onaylanamaz
        with pytest.raises(DonguHatasi, match="Yeniden karşılaştırma"):
            onayla(s, "v2", "Test Uzmanı", gevsek)


def test_uretimde_sentetik_model_devreye_alinamaz(ortam):
    fabrika, ayarlar = ortam
    uretim = ayarlar.model_copy(update={"ortam": "uretim"})
    with fabrika() as s:
        v1 = dongu_kontrol(s, ayarlar, zorla=True)
        with pytest.raises(DonguHatasi, match="SENTETİK"):
            onayla(s, v1.surum, "Test Uzmanı", uretim)
        # Üretimde eğitim yalnızca gerçek veriyle yapılır; gerçek veri yok
        with pytest.raises(ValueError, match="en az 100"):
            dongu_kontrol(s, uretim, zorla=True)


def test_zayif_etiketler_ve_inceleme_listesi(ortam):
    fabrika, _ = ortam
    with fabrika() as s:
        oneriler = s.scalars(select(Oneri).order_by(Oneri.id).limit(3)).all()
        s.execute(delete(GeriBildirim).where(GeriBildirim.oneri_id.in_([o.id for o in oneriler])))
        for o in oneriler:  # uzman etiketini kaldır: zayıf etiket ancak o zaman kullanılır
            s.execute(delete(Etiket).where(Etiket.ornek_id == o.ornek_id))
        s.add_all([
            GeriBildirim(oneri_id=oneriler[0].id, kaynak="sentetik", sonuc="ise_yaradi"),
            GeriBildirim(oneri_id=oneriler[1].id, kaynak="sentetik", sonuc="yaramadi"),
            GeriBildirim(oneri_id=oneriler[2].id, kaynak="sentetik", sonuc="ise_yaradi"),
            GeriBildirim(oneri_id=oneriler[2].id, kaynak="sentetik", sonuc="yaramadi"),  # çelişkili: kullanılmaz
        ])
        s.commit()
        zayif = zayif_etiketli_veri_yukle(s, 0.5)
        assert zayif["ornek_id"].tolist() == [oneriler[0].ornek_id]
        assert zayif["agirlik"].tolist() == [0.5] and zayif["etiket_turu"].tolist() == ["geri_bildirim"]
        inceleme = {r["oneri_id"] for r in inceleme_listesi(s)}
        assert {oneriler[1].id, oneriler[2].id} <= inceleme


def test_api_geri_bildirim_esikte_arka_planda_egitir(test_ayarlari):
    ayarlar = test_ayarlari.model_copy(update={"yeniden_egitim_esigi": 5})
    istemci = TestClient(uygulama_olustur(ayarlar))
    fabrika = istemci.app.state.oturum_fabrikasi
    with fabrika() as s:
        veritabanina_yaz(s, sentetik_veri_uret(SentetikAyarlar(adet=800, tohum=5)))
        onayla(s, dongu_kontrol(s, ayarlar, zorla=True).surum, "Test Uzmanı", ayarlar)
        oneri_idleri = _gercek_oneriler(s, ayarlar, 5)
    assert istemci.post("/geri-bildirimler", json={"oneri_id": 999999, "kaynak": "gercek", "sonuc": "ise_yaradi"}).status_code == 422
    assert istemci.post("/geri-bildirimler", json={"oneri_id": oneri_idleri[0], "sonuc": "harika"}).status_code == 422
    for i in oneri_idleri[:4]:
        assert istemci.post("/geri-bildirimler", json={"oneri_id": i, "kaynak": "gercek", "sonuc": "ise_yaradi"}).status_code == 201
    assert len(istemci.get("/model/durum").json()["surumler"]) == 1  # eşik dolmadı
    istemci.post("/geri-bildirimler", json={"oneri_id": oneri_idleri[4], "kaynak": "gercek", "sonuc": "yaramadi"})
    durum = istemci.get("/model/durum").json()
    assert [s["surum"] for s in durum["surumler"]] == ["v1", "v2"]
    assert durum["aktif_surum"] == "v1"  # yeni sürüm onaysız devreye girmez
    assert istemci.get("/saglik").json()["aktif_model"] == "v1"
