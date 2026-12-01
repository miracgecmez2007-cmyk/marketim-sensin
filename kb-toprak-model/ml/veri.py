"""Eğitim verisinin veritabanından okunması ve sabit test seti.

Sabit test seti: bir kez seçilen örnek kimlikleri dosyaya yazılır ve sonraki bütün
model sürümleri aynı örneklerle değerlendirilir (5. adımdaki karşılaştırma için şart).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import select

from app.sabitler import BOLGELER
from app.tablolar import Etiket, ToprakOrnegi

# Modelin kullandığı girdiler
SAYISAL_OZELLIKLER = [
    "ph", "organik_madde_yuzde", "toplam_azot_yuzde", "fosfor_mg_kg", "potasyum_mg_kg",
    "nem_yuzde", "ec_ds_m", "kirec_yuzde",
]
KATEGORIK_OZELLIKLER = ["bolge", "urun"]
OZELLIKLER = KATEGORIK_OZELLIKLER + SAYISAL_OZELLIKLER

# Tahmin edilen hedefler (besin başına ayrı model)
HEDEFLER = ["azot_ihtiyaci", "fosfor_ihtiyaci", "potasyum_ihtiyaci"]
SINIFLAR = ["dusuk", "orta", "yuksek"]

TEST_SETI_DOSYASI = "test_seti.json"  # SENTETİK test seti (yalnızca sentetik kayıtlar)

# GERÇEK test seti: kimliğe göre sabit bir kuralla gerçek kayıtların ~%25'i bu kovaya düşer.
# Kovadaki gerçek kayıtlar HİÇBİR ZAMAN eğitime girmez (hasadı henüz bilinmese bile; sızıntı olmasın).
# Kovadaki kayıt, uzman etiketi VE en az bir hasat sonucu olunca gerçek test setinde sayılır.
GERCEK_TEST_KOVA_SAYISI = 4  # 1/4 ≈ %25


def gercek_test_kovasinda(ornek_id: int) -> bool:
    """Kimliğe göre sabit (her çalıştırmada aynı) seçim."""
    import hashlib

    ozet = hashlib.sha256(f"kbtoprak-gercek-test-{ornek_id}".encode()).digest()
    return ozet[0] % GERCEK_TEST_KOVA_SAYISI == 0


def gercek_test_verisi(oturum) -> pd.DataFrame:
    """Gerçek test seti: kovadaki, uzman etiketli ve hasat sonucu bilinen gerçek kayıtlar."""
    from app.tablolar import HasatSonucu

    df = etiketli_veri_yukle(oturum, kaynak="gercek")
    if df.empty:
        return df
    hasatli = set(oturum.scalars(select(HasatSonucu.ornek_id).where(HasatSonucu.kaynak == "gercek")).all())
    maske = df["ornek_id"].map(lambda i: gercek_test_kovasinda(int(i)) and int(i) in hasatli)
    return df[maske].reset_index(drop=True)


def etiketli_veri_yukle(oturum, kaynak: str | None = None) -> pd.DataFrame:
    """Etiketi olan toprak örneklerini tek tabloda döndürür.

    kaynak: "sentetik", "gercek" veya None (gerçek + sentetik). "test" kayıtları HİÇBİR ZAMAN
    eğitime girmez. Gerçek ve sentetik veri aynı modelde birleştirilecekse bu bilinçli bir karar
    olmalıdır (README > Varsayımlar).
    """
    sorgu = (select(ToprakOrnegi, Etiket).join(Etiket, Etiket.ornek_id == ToprakOrnegi.id)
             .where(ToprakOrnegi.kaynak != "test"))
    if kaynak:
        sorgu = sorgu.where(ToprakOrnegi.kaynak == kaynak)
    satirlar = []
    for ornek, etiket in oturum.execute(sorgu):
        satir = {"ornek_id": ornek.id, "kaynak": ornek.kaynak, "agirlik": 1.0, "etiket_turu": "uzman"}
        satir.update({k: getattr(ornek, k) for k in OZELLIKLER})
        satir.update({h: getattr(etiket, h) for h in HEDEFLER})
        satirlar.append(satir)
    return pd.DataFrame(satirlar, columns=SUTUNLAR)


SUTUNLAR = ["ornek_id", "kaynak", "agirlik", "etiket_turu", *OZELLIKLER, *HEDEFLER]


def zayif_etiketli_veri_yukle(oturum, agirlik: float, kaynak: str | None = None) -> pd.DataFrame:
    """'İşe yaradı' geri bildirimi alan önerilerden ZAYIF etiketler.

    Kurallar (varsayım, README > Kendini geliştirme döngüsü):
    - Örneğin uzman etiketi varsa zayıf etiket kullanılmaz (uzman önce gelir).
    - Öneride 'belirsiz' sınıf varsa kullanılmaz.
    - Aynı öneriye en az bir 'işe yaradı' gelmiş ve hiç 'yaramadı' gelmemiş olmalı.
    - Aynı örneğe birden çok uygun öneri varsa en yenisi alınır.
    """
    from app.tablolar import GeriBildirim, Oneri

    sorgu = (select(Oneri, ToprakOrnegi).join(ToprakOrnegi, Oneri.ornek_id == ToprakOrnegi.id)
             .outerjoin(Etiket, Etiket.ornek_id == ToprakOrnegi.id).where(Etiket.id.is_(None))
             .where(ToprakOrnegi.kaynak != "test"))
    if kaynak:
        sorgu = sorgu.where(ToprakOrnegi.kaynak == kaynak)
    sonuclar: dict[int, dict] = {}
    for oneri, ornek in oturum.execute(sorgu.order_by(Oneri.olusturma)):
        if any(getattr(oneri, h) == "belirsiz" for h in HEDEFLER):
            continue
        sonuc_listesi = oturum.scalars(select(GeriBildirim.sonuc).where(GeriBildirim.oneri_id == oneri.id)).all()
        if "ise_yaradi" not in sonuc_listesi or "yaramadi" in sonuc_listesi:
            continue
        satir = {"ornek_id": ornek.id, "kaynak": ornek.kaynak, "agirlik": agirlik, "etiket_turu": "geri_bildirim"}
        satir.update({k: getattr(ornek, k) for k in OZELLIKLER})
        satir.update({h: getattr(oneri, h) for h in HEDEFLER})
        sonuclar[ornek.id] = satir  # en yenisi kalır
    return pd.DataFrame(list(sonuclar.values()), columns=SUTUNLAR)


def inceleme_listesi(oturum) -> list[dict]:
    """'Yaramadı' geri bildirimi alan öneriler: eğitime girmez, uzmanın bakması gerekir."""
    from app.tablolar import GeriBildirim, Oneri

    sorgu = (select(Oneri.id, Oneri.ornek_id, GeriBildirim.olusturma, GeriBildirim.notlar)
             .join(GeriBildirim, GeriBildirim.oneri_id == Oneri.id).where(GeriBildirim.sonuc == "yaramadi")
             .order_by(GeriBildirim.olusturma.desc()))
    return [{"oneri_id": r[0], "ornek_id": r[1], "tarih": r[2], "notlar": r[3]} for r in oturum.execute(sorgu)]


def ozellik_tablosu(df: pd.DataFrame, urun_kategorileri: list[str]) -> pd.DataFrame:
    """Model girdisini hazırlar. Kategoriler sabittir: eğitimde görülmeyen ürün 'bilinmiyor' (NaN) olur."""
    x = df[OZELLIKLER].copy()
    x["bolge"] = pd.Categorical(x["bolge"], categories=list(BOLGELER))
    x["urun"] = pd.Categorical(x["urun"], categories=urun_kategorileri)
    for s in SAYISAL_OZELLIKLER:
        x[s] = pd.to_numeric(x[s], errors="coerce").astype(float)
    return x


def sabit_test_seti(df: pd.DataFrame, klasor: Path, oran: float = 0.2, tohum: int = 2026) -> set[int]:
    """Sabit test setini döndürür; yoksa bölgeye göre katmanlı seçip dosyaya yazar.

    Dosya bir kez oluştuktan sonra değişmez. Yeni eklenen örnekler test setine girmez,
    yalnızca eğitimde kullanılır; böylece sürümler hep aynı sınavla karşılaştırılır.
    """
    dosya = klasor / TEST_SETI_DOSYASI
    if dosya.exists():
        return set(json.loads(dosya.read_text(encoding="utf-8"))["ornek_idleri"])
    # Sentetik test setine yalnızca sentetik ve uzman etiketli örnekler girer
    # (gerçek kayıtların kendi test seti vardır; zayıf etiketler sınav için güvenilir değildir)
    if "etiket_turu" in df.columns:
        df = df[df["etiket_turu"] == "uzman"]
    if "kaynak" in df.columns:
        df = df[df["kaynak"] == "sentetik"]
    rng = np.random.default_rng(tohum)
    secilen: list[int] = []
    for _, grup in df.groupby("bolge"):
        kimlikler = grup["ornek_id"].to_numpy()
        adet = max(1, int(round(len(kimlikler) * oran)))
        secilen.extend(int(i) for i in rng.choice(kimlikler, size=adet, replace=False))
    klasor.mkdir(parents=True, exist_ok=True)
    dosya.write_text(json.dumps({
        "aciklama": "Sabit test seti: tüm model sürümleri bu örneklerle karşılaştırılır. Elle değiştirmeyin.",
        "oran": oran, "tohum": tohum, "adet": len(secilen), "ornek_idleri": sorted(secilen),
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    return set(secilen)
