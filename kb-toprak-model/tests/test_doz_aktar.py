"""Doz şablonu, doz aktarma aracı (güvenli sınır kontrolüyle) ve birim netliği."""

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.guvenlik import doz_bul, miktarlari_hesapla
from app.main import uygulama_olustur
from app.tablolar import DozOnerisi, GuvenliSinir
from araclar import doz_aktar

PROJE = Path(__file__).resolve().parent.parent
BASLIK = "ürün;bölge;besin;ihtiyaç sınıfı;önerilen miktar;birim;uygulama zamanı;kaynak / not;onaylayan uzman"
B = "kg/dönüm saf besin"


def _dosya(tmp_path, *satirlar) -> Path:
    yol = tmp_path / "doz.csv"
    yol.write_bytes(("﻿# açıklama satırı\r\n" + "\r\n".join([BASLIK, *satirlar]) + "\r\n").encode("utf-8"))
    return yol


@pytest.fixture()
def oturum(istemci):
    with istemci.app.state.oturum_fabrikasi() as s:
        # Güvenli sınırlar: Pamuk N Tümü 12, Akdeniz 9; Pamuk P2O5 yalnızca Ege 8
        s.add_all([
            GuvenliSinir(urun="Pamuk", bolge="Tümü", besin="N", alt_sinir_kg_da=4, ust_sinir_kg_da=12, kaynak_belge="Test",
                         onaylayan="Test Uzmanı", onay_tarihi=date(2026, 12, 1)),
            GuvenliSinir(urun="Pamuk", bolge="Akdeniz", besin="N", ust_sinir_kg_da=9, kaynak_belge="Test",
                         onaylayan="Test Uzmanı", onay_tarihi=date(2026, 12, 1)),
            GuvenliSinir(urun="Pamuk", bolge="Ege", besin="P2O5", ust_sinir_kg_da=8, kaynak_belge="Test",
                         onaylayan="Test Uzmanı", onay_tarihi=date(2026, 12, 1)),
        ])
        s.commit()
        yield s


def _doz_sayisi(oturum):
    return oturum.scalar(select(func.count()).select_from(DozOnerisi))


# ---------- Birim netliği ----------

def test_birim_disinda_deger_veritabaninda_reddedilir(oturum):
    oturum.add(GuvenliSinir(urun="Buğday", besin="N", ust_sinir_kg_da=10, birim="kg/hektar", kaynak_belge="x",
                            onaylayan="Test Uzmanı", onay_tarihi=date(2026, 12, 1)))
    with pytest.raises(IntegrityError):
        oturum.commit()
    oturum.rollback()
    oturum.add(DozOnerisi(urun="Buğday", besin="N", sinif="orta", kg_da=5, birim="kg/dönüm", kaynak_belge="x",
                          onaylayan="Test Uzmanı", onay_tarihi=date(2026, 12, 1)))
    with pytest.raises(IntegrityError):
        oturum.commit()


def test_sablonlarin_basinda_uzman_aciklamasi_var():
    for ad in ("uzman_doz_ve_guvenli_sinir_tablosu.csv", "uzman_doz_tablosu.csv"):
        satirlar = (PROJE / "sablonlar" / ad).read_bytes().decode("utf-8-sig").splitlines()
        assert satirlar[0].startswith("# UZMAN İÇİN") and ";" not in satirlar[0]
        assert "saf besin" in satirlar[0] and "P2O5" in satirlar[0] and "K2O" in satirlar[0]
        assert all(B in s for s in satirlar[2:] if s)  # birim sütunu dolu ve doğru


# ---------- Doz şablonu ----------

def test_bos_doz_sablonu_hicbir_sey_yazmaz():
    sonuc = doz_aktar.sablonu_oku(PROJE / "sablonlar" / "uzman_doz_tablosu.csv")
    assert sonuc.hatalar == [] and sonuc.satirlar == [] and sonuc.atlanan == 72


def test_gecerli_doz_aktarilir_ve_bolgeyle_bulunur(tmp_path, oturum):
    dosya = _dosya(tmp_path,
                   f"Pamuk;Akdeniz;N (azot);yüksek;8,5;{B};ekimle birlikte;Kılavuz s.4;Ziraat Müh. A",
                   f"Pamuk;Tümü;N (azot);orta;6;{B};;Kılavuz s.4;Ziraat Müh. A",
                   f"Pamuk;Ege;P2O5 (fosfor);yüksek;7;{B};taban gübresi;Kılavuz s.5;Ziraat Müh. B",
                   f"Pamuk;Ege;K2O (potasyum);düşük;;{B};;;")  # boş: atlanır
    sonuc = doz_aktar.sablonu_oku(dosya)
    assert sonuc.hatalar == [] and len(sonuc.satirlar) == 3 and sonuc.atlanan == 1
    assert doz_aktar.aktar(oturum, sonuc, date(2026, 12, 10)) == 3
    d = doz_bul(oturum, "Pamuk", "Akdeniz", "N", "yuksek")
    assert d.kg_da == 8.5 and d.uygulama_zamani == "ekimle birlikte" and d.onaylayan == "Ziraat Müh. A" and d.birim == B
    assert doz_bul(oturum, "Pamuk", "Karadeniz", "N", "orta").bolge == "Tümü"  # bölge yoksa Tümü
    miktar, _ = miktarlari_hesapla(oturum, "Pamuk", {"azot_ihtiyaci": "yuksek", "fosfor_ihtiyaci": "belirsiz",
                                                      "potasyum_ihtiyaci": "belirsiz"}, "Akdeniz")
    assert miktar["N"]["kg_da"] == 8.5 and miktar["N"]["birim"] == B and miktar["N"]["uygulama_zamani"] == "ekimle birlikte"


@pytest.mark.parametrize("satir,ileti", [
    (f"Pamuk;Akdeniz;N;yüksek;10;{B};;Kılavuz;Uzman A", "üst sınırı (9, bölge: Akdeniz) aşıyor"),  # bölge sınırı 9
    (f"Pamuk;Tümü;N;yüksek;10;{B};;Kılavuz;Uzman A", "üst sınırı (9, bölge: Akdeniz) aşıyor"),  # Tümü → en düşük sınır
    (f"Pamuk;Akdeniz;P2O5;yüksek;5;{B};;Kılavuz;Uzman A", "güvenli sınır yok"),  # Akdeniz P2O5 sınırı yok
    (f"Buğday;Tümü;N;orta;5;{B};;Kılavuz;Uzman A", "güvenli sınır yok"),
])
def test_siniri_asan_veya_sinirsiz_satir_hicbir_seyi_yazdirmaz(tmp_path, oturum, satir, ileti):
    gecerli = f"Pamuk;Ege;P2O5;orta;5;{B};;Kılavuz;Uzman A"
    sonuc = doz_aktar.sablonu_oku(_dosya(tmp_path, gecerli, satir))
    assert sonuc.hatalar == []
    with pytest.raises(ValueError, match="hiçbir satır yazılmadı"):
        doz_aktar.aktar(oturum, sonuc, date(2026, 12, 10))
    assert any(ileti in h for h in sonuc.hatalar), sonuc.hatalar
    assert _doz_sayisi(oturum) == 0  # geçerli satır da yazılmadı


def test_alt_sinirin_altinda_uyari_verir_ama_yazar(tmp_path, oturum):
    sonuc = doz_aktar.sablonu_oku(_dosya(tmp_path, f"Pamuk;Ege;N;düşük;3;{B};;Kılavuz;Uzman A"))  # Tümü alt sınır 4
    doz_aktar.sinirla_denetle(oturum, sonuc)
    assert sonuc.hatalar == [] and "alt sınırın" in sonuc.uyarilar[0]
    sonuc.uyarilar.clear()
    assert doz_aktar.aktar(oturum, sonuc, date(2026, 12, 10)) == 1


@pytest.mark.parametrize("satir,ileti", [
    (f"Pamuk;Ege;N;çok yüksek;5;{B};;Kılavuz;Uzman A", "ihtiyaç sınıfı"),
    (f"Pamuk;Ege;fosfor;orta;5;{B};;Kılavuz;Uzman A", "P2O5 olarak yazın"),
    (f"Pamuk;Ege;K;orta;5;{B};;Kılavuz;Uzman A", "K2O olarak yazın"),
    ("Pamuk;Ege;N;orta;5;kg/dekar;;Kılavuz;Uzman A", "birim"),
    (f"Pamuk;Ege;N;orta;5;{B};;;Uzman A", "kaynak / not boş"),
    (f"Pamuk;Ege;N;orta;5;{B};;Kılavuz;", "onaylayan uzman boş"),
    (f"Pamuk;Avrupa;N;orta;5;{B};;Kılavuz;Uzman A", "bölge"),
    (f"Pamuk;Ege;N;orta;5.000,5;{B};;Kılavuz;Uzman A", "geçerli bir sayı değil"),
])
def test_bicim_hatalari_anlasilir(tmp_path, satir, ileti):
    sonuc = doz_aktar.sablonu_oku(_dosya(tmp_path, satir))
    assert len(sonuc.hatalar) == 1 and ileti in sonuc.hatalar[0], sonuc.hatalar


def test_guncelle_ve_tekrar(tmp_path, oturum):
    satir = f"Pamuk;Ege;P2O5;orta;5;{B};;Kılavuz;Uzman A"
    doz_aktar.aktar(oturum, doz_aktar.sablonu_oku(_dosya(tmp_path, satir)), date(2026, 12, 10))
    with pytest.raises(ValueError, match="zaten kayıtlı"):
        doz_aktar.aktar(oturum, doz_aktar.sablonu_oku(_dosya(tmp_path, satir)), date(2026, 12, 10))
    yeni = f"Pamuk;Ege;P2O5;orta;6;{B};;Yeni kılavuz;Uzman A"
    doz_aktar.aktar(oturum, doz_aktar.sablonu_oku(_dosya(tmp_path, yeni)), date(2026, 12, 11), guncelle=True)
    assert oturum.scalars(select(DozOnerisi)).one().kg_da == 6
    # Aynı satır dosyada iki kez
    assert "iki kez" in doz_aktar.sablonu_oku(_dosya(tmp_path, satir, satir)).hatalar[0]


def test_api_doz_ekleme_de_siniri_denetler(test_ayarlari):
    anahtar = "test-anahtari-0123456789"
    Y = {"X-Yonetici-Anahtari": anahtar}
    c = TestClient(uygulama_olustur(test_ayarlari.model_copy(update={"yonetici_anahtari": anahtar})))
    doz = dict(urun="Pamuk", bolge="Ege", besin="N", sinif="orta", kg_da=10, kaynak_belge="Test", onaylayan="Test Uzmanı",
               onay_tarihi="2026-12-01")
    y = c.post("/doz-onerileri", json=doz, headers=Y)
    assert y.status_code == 422 and "güvenli sınır yok" in y.json()["detail"]
    c.post("/guvenli-sinirlar", json=dict(urun="Pamuk", besin="N", ust_sinir_kg_da=8, kaynak_belge="Test",
                                          onaylayan="Test Uzmanı", onay_tarihi="2026-12-01"), headers=Y)
    y = c.post("/doz-onerileri", json=doz, headers=Y)
    assert y.status_code == 422 and "aşıyor" in y.json()["detail"]
    assert c.post("/doz-onerileri", json={**doz, "kg_da": 7, "uygulama_zamani": "ekimde"}, headers=Y).status_code == 201
    assert c.post("/doz-onerileri", json={**doz, "kg_da": 7, "birim": "kg/hektar"}, headers=Y).status_code == 422
    liste = c.get("/doz-onerileri", headers=Y).json()
    assert liste[0]["birim"] == B and liste[0]["uygulama_zamani"] == "ekimde" and liste[0]["bolge"] == "Ege"
