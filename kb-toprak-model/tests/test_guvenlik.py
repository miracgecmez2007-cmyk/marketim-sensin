"""6. adım testleri: güvenlik katmanı ve öneri üretimi."""

from datetime import date

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.guvenlik import guvenli_miktar
from app.main import uygulama_olustur
from app.semalar import ToprakOrnegiGirdi
from app.servis import ModelYokHatasi, oneri_uret
from app.tablolar import DozOnerisi, GuvenliSinir, Oneri
from ml.dongu import dongu_kontrol, onayla
from ml.sentetik_veri import SentetikAyarlar, sentetik_veri_uret, veritabanina_yaz

NORMAL = dict(kaynak="sentetik", bolge="Akdeniz", il="Adana", urun="Pamuk", ph=7.7, organik_madde_yuzde=1.5,
              toplam_azot_yuzde=0.09, fosfor_mg_kg=12.0, potasyum_mg_kg=330.0, nem_yuzde=18.0, ec_ds_m=0.7, kirec_yuzde=14.0)


@pytest.fixture()
def hazir(istemci, test_ayarlari):
    """Sentetik veri + onaylı (aktif) v1."""
    fabrika = istemci.app.state.oturum_fabrikasi
    with fabrika() as s:
        veritabanina_yaz(s, sentetik_veri_uret(SentetikAyarlar(adet=2000, tohum=31)))
        onayla(s, dongu_kontrol(s, test_ayarlari, zorla=True).surum, "Test Uzmanı", test_ayarlari)
    return fabrika, test_ayarlari, istemci


def _oneri(fabrika, ayarlar, **degisen):
    with fabrika() as s:
        return oneri_uret(s, ToprakOrnegiGirdi(**{**NORMAL, **degisen}), ayarlar)


def test_aktif_model_yoksa_oneri_verilmez(istemci, test_ayarlari):
    with istemci.app.state.oturum_fabrikasi() as s:
        with pytest.raises(ModelYokHatasi, match="onaylanmış"):
            oneri_uret(s, ToprakOrnegiGirdi(**NORMAL), test_ayarlari)
    yanit = istemci.post("/oneriler", json=NORMAL)
    assert yanit.status_code == 503 and "uzmana" in yanit.json()["detail"].lower()


def test_normal_oneri_kaydedilir_miktarsiz_ve_uyarili(hazir):
    fabrika, ayarlar, _ = hazir
    sonuc = _oneri(fabrika, ayarlar)
    assert sonuc["model_surumu"] == "v1"
    assert set(sonuc["ihtiyac"].values()) <= {"dusuk", "orta", "yuksek", "belirsiz"}
    assert sonuc["miktarlar_kg_da"] is None  # uzman tabloları boş
    assert len(sonuc["miktar_aciklamalari"]) == 3
    assert sonuc["uzmana_danisin"] is True
    assert any("SENTETİK" in u for u in sonuc["uyarilar"])
    assert "organik_madde_artir" in [i["kod"] for i in sonuc["iyilestirmeler"]]  # OM 1,5
    with fabrika() as s:
        kayit = s.get(Oneri, sonuc["oneri_id"])
        assert kayit.model_surum_id is not None and kayit.miktarlar_kg_da is None and kayit.uzmana_danis


def test_bilinmeyen_urun_belirsiz(hazir):
    fabrika, ayarlar, _ = hazir
    sonuc = _oneri(fabrika, ayarlar, urun="Kivi")
    assert set(sonuc["ihtiyac"].values()) == {"belirsiz"}
    assert any("Kivi" in n for n in sonuc["uzmana_danisma_nedenleri"])


def test_gorulmemis_bolge_urun_eslesmesi_belirsiz(hazir):
    fabrika, ayarlar, _ = hazir
    sonuc = _oneri(fabrika, ayarlar, bolge="Karadeniz", urun="Pamuk")  # sentetik veride Karadeniz'de pamuk yok
    assert set(sonuc["ihtiyac"].values()) == {"belirsiz"}
    assert any("Karadeniz" in n for n in sonuc["uzmana_danisma_nedenleri"])


def test_egitim_araligi_disindaki_deger_belirsiz(hazir):
    fabrika, ayarlar, _ = hazir
    sonuc = _oneri(fabrika, ayarlar, potasyum_mg_kg=2900)
    assert set(sonuc["ihtiyac"].values()) == {"belirsiz"}
    assert any("potasyum" in n for n in sonuc["uzmana_danisma_nedenleri"])


def test_tuzlu_ve_asiri_ph_uyarisi(hazir):
    fabrika, ayarlar, _ = hazir
    tuzlu = _oneri(fabrika, ayarlar, ec_ds_m=6.0)
    assert any("tuzlu" in n for n in tuzlu["uzmana_danisma_nedenleri"])
    assert "tuzluluk_yonetimi" in [i["kod"] for i in tuzlu["iyilestirmeler"]]
    eksik = _oneri(fabrika, ayarlar, ec_ds_m=None, kirec_yuzde=None)
    assert any("eksik" in n for n in eksik["uzmana_danisma_nedenleri"])


def test_dusuk_guven_belirsiz_olur_ve_miktar_verilmez(hazir):
    fabrika, ayarlar, _ = hazir
    from app.servis import _paket_yukle
    from ml.dongu import aktif_surum

    with fabrika() as s:
        paket = _paket_yukle(aktif_surum(s).dosya_yolu)  # servisin kullandığı (önbellekteki) paket
    eski = paket.guven_esigi
    try:
        paket.guven_esigi = 1.01  # hiçbir tahmin bu eşiği geçemez
        sonuc = _oneri(fabrika, ayarlar)
        assert set(sonuc["ihtiyac"].values()) == {"belirsiz"}
        assert all("belirsiz" in a for a in sonuc["miktar_aciklamalari"])
    finally:
        paket.guven_esigi = eski


def _tablolar(fabrika, urun, doz, sinir, besin="N"):
    with fabrika() as s:
        for sinif in ("dusuk", "orta", "yuksek"):
            s.add(DozOnerisi(urun=urun, besin=besin, sinif=sinif, kg_da=doz, kaynak_belge="Test tablosu",
                             onaylayan="Test Uzmanı", onay_tarihi=date(2026, 12, 1)))
        if sinir is not None:
            s.add(GuvenliSinir(urun=urun, besin=besin, ust_sinir_kg_da=sinir, kaynak_belge="Test sınırı",
                               onaylayan="Test Uzmanı", onay_tarihi=date(2026, 12, 1)))
        s.commit()


def test_miktar_yalnizca_iki_tabloyla_ve_sinira_kirpilarak(hazir):
    fabrika, ayarlar, _ = hazir
    # Yalnızca doz tablosu: miktar yok
    _tablolar(fabrika, "Pamuk", doz=12.0, sinir=None)
    sonuc = _oneri(fabrika, ayarlar)
    if sonuc["ihtiyac"]["azot_ihtiyaci"] != "belirsiz":
        assert sonuc["miktarlar_kg_da"] is None
        assert any("güvenli sınır yok" in a for a in sonuc["miktar_aciklamalari"])
    # Sınır eklenince miktar verilir ve sınırı aşamaz (doz 12 > sınır 9 → 9)
    with fabrika() as s:
        s.add(GuvenliSinir(urun="Pamuk", besin="N", ust_sinir_kg_da=9.0, kaynak_belge="Test sınırı",
                           onaylayan="Test Uzmanı", onay_tarihi=date(2026, 12, 1)))
        s.commit()
    sonuc = _oneri(fabrika, ayarlar)
    assert sonuc["ihtiyac"]["azot_ihtiyaci"] != "belirsiz"
    n = sonuc["miktarlar_kg_da"]["N"]
    assert n["kg_da"] == 9.0 and n["kirpildi"] and n["sinir_kg_da"] == 9.0
    assert any("indirildi" in a for a in sonuc["miktar_aciklamalari"])
    # Fosfor ve potasyum için tablo yok: yalnızca azot miktarı var
    assert set(sonuc["miktarlar_kg_da"]) == {"N"}


def test_guvenli_miktar_asla_siniri_asmaz_rastgele_deneme():
    rng = np.random.default_rng(123)
    for _ in range(5000):
        onerilen = float(rng.choice([rng.uniform(-50, 500), np.inf, -np.inf, np.nan, 0.0]))
        sinir = rng.choice([None, float(rng.uniform(-5, 100)), np.nan, 0.0])
        miktar, _ = guvenli_miktar(onerilen, None if sinir is None else float(sinir))
        if miktar is not None:
            assert sinir is not None and np.isfinite(miktar) and 0 <= miktar <= float(sinir)
    assert guvenli_miktar(5, None) == (None, False)
    assert guvenli_miktar(None, 10) == (None, False)
    assert guvenli_miktar(15, 10) == (10.0, True)
    assert guvenli_miktar(7, 10) == (7.0, False)


def test_doz_tablosu_kurallari(hazir):
    fabrika, *_ = hazir
    with fabrika() as s:
        s.add(DozOnerisi(urun="Buğday", besin="N", sinif="orta", kg_da=8, kaynak_belge="x", onaylayan=" ",
                         onay_tarihi=date(2026, 12, 1)))
        with pytest.raises(IntegrityError):
            s.commit()
        s.rollback()
        s.add(DozOnerisi(urun="Buğday", besin="N", sinif="belirsiz", kg_da=8, kaynak_belge="x", onaylayan="Uzman",
                         onay_tarihi=date(2026, 12, 1)))
        with pytest.raises(IntegrityError):
            s.commit()


def test_api_oneri_ve_geri_bildirim_zinciri(hazir):
    fabrika, ayarlar, istemci = hazir
    yanit = istemci.post("/oneriler", json=NORMAL)
    assert yanit.status_code == 201
    govde = yanit.json()
    assert govde["uzmana_danisin"] and govde["model_surumu"] == "v1"
    assert istemci.post("/oneriler", json={**NORMAL, "ph": 70}).status_code == 422
    gb = istemci.post("/geri-bildirimler", json={"oneri_id": govde["oneri_id"], "kaynak": "sentetik", "sonuc": "ise_yaradi"})
    assert gb.status_code == 201
    # Gerçek analiz sentetik bir öneriye bağlanamaz
    gb2 = istemci.post("/geri-bildirimler", json={"oneri_id": govde["oneri_id"], "kaynak": "gercek", "sonuc": "ise_yaradi"})
    assert gb2.status_code == 422
