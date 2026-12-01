"""Güvenli sınır tablosunda bölge ve alt sınır; uzman şablonunun aktarılması."""

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.guvenlik import guvenli_siniri_bul, miktarlari_hesapla
from app.main import uygulama_olustur
from app.tablolar import DozOnerisi, GuvenliSinir
from araclar.sablon_aktar import aktar, sablonu_oku

BASLIK = "ürün;bölge;besin;alt sınır;üst sınır;birim;kaynak / not"
PROJE = Path(__file__).resolve().parent.parent


def _dosya(tmp_path, *satirlar) -> Path:
    yol = tmp_path / "doldurulmus.csv"
    yol.write_bytes(("﻿" + "\r\n".join([BASLIK, *satirlar]) + "\r\n").encode("utf-8"))
    return yol


@pytest.fixture()
def oturum(istemci):
    with istemci.app.state.oturum_fabrikasi() as s:
        yield s


def _sinir(**degisen):
    v = dict(urun="Pamuk", bolge="Tümü", besin="N", alt_sinir_kg_da=None, ust_sinir_kg_da=12, kaynak_belge="Test",
             onaylayan="Test Uzmanı", onay_tarihi=date(2026, 12, 1))
    v.update(degisen)
    return GuvenliSinir(**v)


# ---------- Tablo kuralları ----------

def test_bolge_bazinda_ayri_sinir_ve_tekillik(oturum):
    oturum.add_all([_sinir(), _sinir(bolge="Akdeniz", ust_sinir_kg_da=9)])
    oturum.commit()
    oturum.add(_sinir(bolge="Akdeniz"))
    with pytest.raises(IntegrityError):
        oturum.commit()


@pytest.mark.parametrize("degisen", [{"alt_sinir_kg_da": 15}, {"bolge": "Avrupa"}, {"alt_sinir_kg_da": -1}])
def test_gecersiz_sinir_veritabaninda_reddedilir(oturum, degisen):
    oturum.add(_sinir(**degisen))
    with pytest.raises(IntegrityError):
        oturum.commit()


def test_once_bolge_sonra_tumu_kullanilir(oturum):
    oturum.add_all([_sinir(ust_sinir_kg_da=12), _sinir(bolge="Akdeniz", ust_sinir_kg_da=9)])
    oturum.commit()
    assert guvenli_siniri_bul(oturum, "Pamuk", "Akdeniz", "N").ust_sinir_kg_da == 9
    assert guvenli_siniri_bul(oturum, "Pamuk", "Ege", "N").ust_sinir_kg_da == 12
    assert guvenli_siniri_bul(oturum, "Buğday", "Ege", "N") is None


def test_miktar_bolge_sinirina_kirpilir_ve_alt_sinir_notu(oturum):
    oturum.add_all([
        _sinir(ust_sinir_kg_da=12),
        _sinir(bolge="Akdeniz", alt_sinir_kg_da=10, ust_sinir_kg_da=14),
        DozOnerisi(urun="Pamuk", besin="N", sinif="yuksek", kg_da=8, kaynak_belge="Test doz", onaylayan="Test Uzmanı",
                   onay_tarihi=date(2026, 12, 1)),
    ])
    oturum.commit()
    siniflar = {"azot_ihtiyaci": "yuksek", "fosfor_ihtiyaci": "belirsiz", "potasyum_ihtiyaci": "belirsiz"}
    akdeniz, aciklama = miktarlari_hesapla(oturum, "Pamuk", siniflar, "Akdeniz")
    assert akdeniz["N"]["kg_da"] == 8 and akdeniz["N"]["sinir_bolgesi"] == "Akdeniz" and not akdeniz["N"]["kirpildi"]
    assert any("alt sınırının" in a for a in aciklama)  # 8 < 10: miktar yükseltilmez, not düşülür
    ege, aciklama = miktarlari_hesapla(oturum, "Pamuk", siniflar, "Ege")
    assert ege["N"]["sinir_bolgesi"] == "Tümü" and not any("alt sınırının" in a for a in aciklama)


def test_api_alt_ustten_buyukse_turkce_hata(test_ayarlari):
    anahtar = "test-anahtari-0123456789"
    c = TestClient(uygulama_olustur(test_ayarlari.model_copy(update={"yonetici_anahtari": anahtar})))
    y = c.post("/guvenli-sinirlar", headers={"X-Yonetici-Anahtari": anahtar},
               json=dict(urun="Pamuk", bolge="Akdeniz", besin="N", alt_sinir_kg_da=15, ust_sinir_kg_da=10,
                         kaynak_belge="Test", onaylayan="Test Uzmanı", onay_tarihi="2026-12-01"))
    assert y.status_code == 422 and "Alt sınır üst sınırdan büyük olamaz" in y.json()["detail"]
    y = c.post("/guvenli-sinirlar", headers={"X-Yonetici-Anahtari": anahtar},
               json=dict(urun="Pamuk", besin="N", ust_sinir_kg_da=10, kaynak_belge="Test", onaylayan="Test Uzmanı",
                         onay_tarihi="2026-12-01"))
    assert y.status_code == 201
    liste = c.get("/guvenli-sinirlar", headers={"X-Yonetici-Anahtari": anahtar}).json()
    assert liste[0]["bolge"] == "Tümü" and liste[0]["alt_sinir_kg_da"] is None


# ---------- Şablon aktarma ----------

def test_bos_sablon_hicbir_satir_yazmaz():
    sonuc = sablonu_oku(PROJE / "sablonlar" / "uzman_doz_ve_guvenli_sinir_tablosu.csv")
    assert sonuc.hatalar == [] and sonuc.satirlar == [] and sonuc.atlanan == 24


def test_dolu_sablon_aktarilir(tmp_path, oturum):
    dosya = _dosya(tmp_path,
                   "Pamuk;Akdeniz;N (azot);6,5;12;kg/dönüm (saf besin);Örnek kılavuz s.12",
                   "Pamuk;Akdeniz;P2O5 (fosfor);;8.5;kg/dönüm (saf besin);Örnek kılavuz s.13",
                   "Buğday;Tümü;K2O (potasyum);;;kg/dönüm (saf besin);",  # doldurulmamış: atlanır
                   ";;;;;;")  # boş satır
    sonuc = sablonu_oku(dosya)
    assert sonuc.hatalar == [] and len(sonuc.satirlar) == 2 and sonuc.atlanan == 1
    assert sonuc.satirlar[0] == {"urun": "Pamuk", "bolge": "Akdeniz", "besin": "N", "alt_sinir_kg_da": 6.5,
                                 "ust_sinir_kg_da": 12.0, "kaynak_belge": "Örnek kılavuz s.12"}
    assert aktar(oturum, sonuc, "Ziraat Müh. Test", date(2026, 12, 10)) == 2
    kayit = oturum.scalars(select(GuvenliSinir).where(GuvenliSinir.besin == "P2O5")).one()
    assert kayit.ust_sinir_kg_da == 8.5 and kayit.alt_sinir_kg_da is None and kayit.onaylayan == "Ziraat Müh. Test"
    # Aynı dosya ikinci kez: --guncelle olmadan reddedilir ve hiçbir şey değişmez
    with pytest.raises(ValueError, match="zaten kayıtlı"):
        aktar(oturum, sablonu_oku(dosya), "Ziraat Müh. Test", date(2026, 12, 10))
    assert oturum.scalar(select(func.count()).select_from(GuvenliSinir)) == 2
    # --guncelle ile değiştirilir
    yeni = _dosya(tmp_path, "Pamuk;Akdeniz;N (azot);6,5;11;kg/dönüm (saf besin);Güncel kılavuz")
    aktar(oturum, sablonu_oku(yeni), "Ziraat Müh. Test", date(2026, 12, 11), guncelle=True)
    assert oturum.scalars(select(GuvenliSinir).where(GuvenliSinir.besin == "N")).one().ust_sinir_kg_da == 11


@pytest.mark.parametrize("satir,ileti", [
    ("Pamuk;Avrupa;N;;10;kg/dönüm saf besin;kaynak", "bölge"),
    ("Pamuk;Ege;Kükürt;;10;kg/dönüm saf besin;kaynak", "besin"),
    ("Pamuk;Ege;N;12;10;kg/dönüm saf besin;kaynak", "alt sınır (12) üst sınırdan (10) büyük"),
    ("Pamuk;Ege;N;5;;kg/dönüm saf besin;kaynak", "üst sınır zorunludur"),
    ("Pamuk;Ege;N;;10;kg/hektar;kaynak", "birim"),
    ("Pamuk;Ege;N;;10;kg/dönüm;kaynak", "birim"),  # "saf besin" yazılmalı
    ("Pamuk;Ege;P;;10;kg/dönüm saf besin;kaynak", "P2O5 olarak yazın"),
    ("Pamuk;Ege;fosfor;;10;kg/dönüm saf besin;kaynak", "P2O5 olarak yazın"),
    ("Pamuk;Ege;K;;10;kg/dönüm saf besin;kaynak", "K2O olarak yazın"),
    ("Pamuk;Ege;potasyum;;10;kg/dönüm saf besin;kaynak", "K2O olarak yazın"),
    ("Pamuk;Ege;N;;10;kg/dönüm saf besin;", "kaynak / not boş"),
    ("Pamuk;Ege;N;;1.250,5;kg/dönüm saf besin;kaynak", "geçerli bir sayı değil"),
    ("Pamuk;Ege;N;;250;kg/dönüm saf besin;kaynak", "kabul aralığının"),
    (";Ege;N;;10;kg/dönüm saf besin;kaynak", "ürün boş"),
])
def test_hatali_satirlar_anlasilir_hata_verir(tmp_path, satir, ileti):
    sonuc = sablonu_oku(_dosya(tmp_path, satir))
    assert len(sonuc.hatalar) == 1 and ileti in sonuc.hatalar[0] and "2. satır" in sonuc.hatalar[0]


def test_tek_hata_varsa_hicbir_sey_yazilmaz(tmp_path, oturum):
    sonuc = sablonu_oku(_dosya(tmp_path, "Pamuk;Ege;N;;10;kg/dönüm saf besin;kaynak", "Pamuk;Ege;P2O5;;abc;kg/dönüm saf besin;kaynak",
                               "Pamuk;Ege;N;;9;kg/dönüm saf besin;kaynak"))
    assert len(sonuc.hatalar) == 2  # sayı hatası + aynı satırın tekrarı
    with pytest.raises(ValueError, match="hiçbir satır yazılmadı"):
        aktar(oturum, sonuc, "Ziraat Müh. Test", date(2026, 12, 10))
    assert oturum.scalar(select(func.count()).select_from(GuvenliSinir)) == 0


def test_baslik_farkliysa_reddedilir(tmp_path):
    yol = tmp_path / "yanlis.csv"
    yol.write_text("urun;bolge;besin\nPamuk;Ege;N\n", encoding="utf-8")
    assert "Başlık satırı" in sablonu_oku(yol).hatalar[0]
