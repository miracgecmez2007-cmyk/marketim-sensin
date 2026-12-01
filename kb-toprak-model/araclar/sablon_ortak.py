"""Uzman şablonlarını (güvenli sınır ve doz) okumak için ortak, katı kurallar.

- "#" ile başlayan satırlar açıklamadır ve atlanır (uzman için şablonun başındaki not).
- Birim yalnızca "kg/dönüm saf besin" (parantezli yazım da kabul: "kg/dönüm (saf besin)").
- Besin yalnızca N, P2O5, K2O. Fosfor P2O5, potasyum K2O olarak yazılmalıdır; "P", "K", "fosfor",
  "potasyum" tek başına KABUL EDİLMEZ (element ile oksit karışmasın: 1 kg P ≈ 2,29 kg P2O5).
- Ondalık için virgül veya nokta; binlik ayırıcı yok.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

from app.sabitler import BIRIM, BOLGELER, TUM_BOLGELER

_SAYI = re.compile(r"^\d+([.,]\d+)?$")
_BESIN_GECERLI = {"n": "N", "p2o5": "P2O5", "k2o": "K2O"}
_SINIF = {"düşük": "dusuk", "dusuk": "dusuk", "orta": "orta", "yüksek": "yuksek", "yuksek": "yuksek"}


def satirlari_oku(dosya: Path, beklenen_baslik: list[str]) -> tuple[list[tuple[int, list[str]]], str | None]:
    """Açıklama satırlarını atlayıp (satır_no, hücreler) listesi ve varsa başlık hatası döndürür."""
    metin = dosya.read_bytes().decode("utf-8-sig")
    satirlar = []
    baslik = None
    for no, satir in enumerate(csv.reader(metin.splitlines(), delimiter=";"), start=1):
        if satir and satir[0].lstrip().startswith("#"):
            continue  # açıklama
        if baslik is None:
            baslik = [h.strip().lower() for h in satir]
            if baslik[:len(beklenen_baslik)] != beklenen_baslik:
                return [], f"Başlık satırı beklenenden farklı. Beklenen: {';'.join(beklenen_baslik)}"
            continue
        if not any(h.strip() for h in satir):
            continue  # boş satır
        satirlar.append((no, [h.strip() for h in (satir + [""] * len(beklenen_baslik))[:len(beklenen_baslik)]]))
    if baslik is None:
        return [], "Dosyada başlık satırı yok."
    return satirlar, None


def besin_coz(metin: str) -> str:
    """'N (azot)', 'P2O5 (fosfor)', 'K₂O' → N / P2O5 / K2O. Belirsiz yazımlar anlaşılır hatayla reddedilir."""
    sade = metin.replace("₂", "2").replace("₅", "5").strip().lower()
    ilk = re.split(r"[\s(]", sade, maxsplit=1)[0]
    if ilk in _BESIN_GECERLI:
        return _BESIN_GECERLI[ilk]
    if ilk in ("p", "fosfor", "p2o"):
        raise ValueError(f"besin “{metin}” belirsiz; fosforu P2O5 olarak yazın (element P değil)")
    if ilk in ("k", "potasyum"):
        raise ValueError(f"besin “{metin}” belirsiz; potasyumu K2O olarak yazın (element K değil)")
    raise ValueError(f"besin “{metin}” tanınmadı; N, P2O5 veya K2O olmalı")


def birim_denetle(metin: str) -> None:
    sade = " ".join(metin.lower().replace("(", " ").replace(")", " ").split())
    if sade != BIRIM:
        raise ValueError(f"birim “{metin}” kabul edilmiyor; “{BIRIM}” olmalı (dönüm başına saf besin kilogramı)")


def bolge_denetle(metin: str) -> str:
    if metin not in BOLGELER and metin != TUM_BOLGELER:
        raise ValueError(f"bölge “{metin}” tanınmadı; 7 bölgeden biri veya “{TUM_BOLGELER}” olmalı")
    return metin


def sinif_coz(metin: str) -> str:
    sinif = _SINIF.get(metin.strip().lower())
    if sinif is None:
        raise ValueError(f"ihtiyaç sınıfı “{metin}” tanınmadı; düşük, orta veya yüksek olmalı")
    return sinif


def sayi_coz(metin: str) -> float | None:
    metin = metin.strip()
    if not metin:
        return None
    if not _SAYI.match(metin):
        raise ValueError(f"“{metin}” geçerli bir sayı değil (örn. 7,5; binlik ayırıcı kullanmayın)")
    return float(metin.replace(",", "."))
