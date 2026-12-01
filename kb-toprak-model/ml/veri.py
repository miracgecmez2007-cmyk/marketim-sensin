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

TEST_SETI_DOSYASI = "test_seti.json"


def etiketli_veri_yukle(oturum, kaynak: str | None = None) -> pd.DataFrame:
    """Etiketi olan toprak örneklerini tek tabloda döndürür.

    kaynak: "sentetik", "gercek" veya None (hepsi). Gerçek ve sentetik veri aynı modelde
    birleştirilecekse bu bilinçli bir karar olmalıdır (README > Varsayımlar).
    """
    sorgu = select(ToprakOrnegi, Etiket).join(Etiket, Etiket.ornek_id == ToprakOrnegi.id)
    if kaynak:
        sorgu = sorgu.where(ToprakOrnegi.kaynak == kaynak)
    satirlar = []
    for ornek, etiket in oturum.execute(sorgu):
        satir = {"ornek_id": ornek.id, "kaynak": ornek.kaynak}
        satir.update({k: getattr(ornek, k) for k in OZELLIKLER})
        satir.update({h: getattr(etiket, h) for h in HEDEFLER})
        satirlar.append(satir)
    return pd.DataFrame(satirlar, columns=["ornek_id", "kaynak", *OZELLIKLER, *HEDEFLER])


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
