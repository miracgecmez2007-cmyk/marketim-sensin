"""Ziraat mühendisinin doldurduğu şablonu (sablonlar/uzman_doz_ve_guvenli_sinir_tablosu.csv)
güvenli sınır tablosuna aktarır.

Kurallar:
  - Önce BÜTÜN satırlar denetlenir. Tek bir satırda hata varsa HİÇBİR şey yazılmaz (ya hep ya hiç).
  - Üst sınırı boş bırakılan satırlar "doldurulmamış" sayılır ve atlanır.
  - Ondalık için virgül veya nokta kabul edilir (7,5 / 7.5). Binlik ayırıcı kabul edilmez.
  - Birim "kg/dönüm" ile başlamalıdır (saf besin). Başka birim reddedilir; dönüştürme yapılmaz.
  - "kaynak / not" zorunludur (dayanak belge veya açıklama).
  - Aynı ürün + bölge + besin zaten kayıtlıysa hata verilir; --guncelle ile eskisi değiştirilir.
  - Onaylayan kişi ve onay tarihi komut satırından verilir ve her satıra yazılır.

Kullanım:
    python -m araclar.sablon_aktar --dosya doldurulmus.csv --onaylayan "Ad Soyad" --onay-tarihi 2026-12-10 --kuru
    python -m araclar.sablon_aktar --dosya doldurulmus.csv --onaylayan "Ad Soyad" --onay-tarihi 2026-12-10
"""

from __future__ import annotations

import argparse
import csv
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from sqlalchemy import select

from app.sabitler import BOLGELER, TUM_BOLGELER

SUTUNLAR = ["ürün", "bölge", "besin", "alt sınır", "üst sınır", "birim", "kaynak / not"]
_BESIN = {"n": "N", "azot": "N", "p2o5": "P2O5", "fosfor": "P2O5", "k2o": "K2O", "potasyum": "K2O"}
_SAYI = re.compile(r"^\d+([.,]\d+)?$")


@dataclass
class AktarimSonucu:
    satirlar: list[dict] = field(default_factory=list)  # yazılacak (denetimden geçmiş) satırlar
    atlanan: int = 0  # üst sınırı boş (doldurulmamış) satırlar
    hatalar: list[str] = field(default_factory=list)


def _besin_coz(metin: str) -> str | None:
    """'N (azot)', 'P2O5', 'potasyum', 'K₂O' gibi yazımları N / P2O5 / K2O'ya çevirir."""
    sade = metin.replace("₂", "2").replace("₅", "5").strip().lower()
    ilk = re.split(r"[\s(]", sade, maxsplit=1)[0]
    return _BESIN.get(ilk) or _BESIN.get(sade)


def _sayi_coz(metin: str) -> float | None:
    metin = metin.strip()
    if not metin:
        return None
    if not _SAYI.match(metin):
        raise ValueError(f"“{metin}” geçerli bir sayı değil (örn. 7,5; binlik ayırıcı kullanmayın)")
    return float(metin.replace(",", "."))


def sablonu_oku(dosya: Path) -> AktarimSonucu:
    """Dosyayı okur ve denetler; veritabanına dokunmaz."""
    sonuc = AktarimSonucu()
    metin = dosya.read_bytes().decode("utf-8-sig")
    okuyucu = csv.reader(metin.splitlines(), delimiter=";")
    baslik = [b.strip().lower() for b in next(okuyucu, [])]
    if baslik[:7] != SUTUNLAR:
        sonuc.hatalar.append(f"Başlık satırı beklenenden farklı. Beklenen: {';'.join(SUTUNLAR)}")
        return sonuc
    gorulen = set()
    for no, satir in enumerate(okuyucu, start=2):
        if not any(h.strip() for h in satir):
            continue  # tamamen boş satır
        satir = (satir + [""] * 7)[:7]
        urun, bolge, besin_m, alt_m, ust_m, birim, kaynak = (h.strip() for h in satir)
        if not ust_m and not alt_m:
            sonuc.atlanan += 1  # doldurulmamış
            continue
        yer = f"{no}. satır ({urun or '?'} / {bolge or '?'} / {besin_m or '?'})"
        try:
            if not urun:
                raise ValueError("ürün boş")
            if bolge not in BOLGELER and bolge != TUM_BOLGELER:
                raise ValueError(f"bölge “{bolge}” tanınmadı; 7 bölgeden biri veya “{TUM_BOLGELER}” olmalı")
            besin = _besin_coz(besin_m)
            if besin is None:
                raise ValueError(f"besin “{besin_m}” tanınmadı; N, P2O5 veya K2O olmalı")
            alt, ust = _sayi_coz(alt_m), _sayi_coz(ust_m)
            if ust is None:
                raise ValueError("alt sınır var ama üst sınır boş; üst sınır zorunludur")
            if not 0 < ust <= 100:
                raise ValueError(f"üst sınır {ust:g} kabul aralığının (0–100 kg/dönüm) dışında")
            if alt is not None and alt > ust:
                raise ValueError(f"alt sınır ({alt:g}) üst sınırdan ({ust:g}) büyük")
            if not birim.lower().startswith("kg/dönüm"):
                raise ValueError(f"birim “{birim}” kabul edilmiyor; kg/dönüm (saf besin) olmalı")
            if len(kaynak) < 3:
                raise ValueError("kaynak / not boş; dayanak belge veya açıklama zorunludur")
            anahtar = (urun.casefold(), bolge, besin)
            if anahtar in gorulen:
                raise ValueError("aynı ürün + bölge + besin dosyada iki kez var")
            gorulen.add(anahtar)
            sonuc.satirlar.append({"urun": urun, "bolge": bolge, "besin": besin, "alt_sinir_kg_da": alt,
                                   "ust_sinir_kg_da": ust, "kaynak_belge": kaynak[:500]})
        except ValueError as hata:
            sonuc.hatalar.append(f"{yer}: {hata}")
    return sonuc


def aktar(oturum, sonuc: AktarimSonucu, onaylayan: str, onay_tarihi: date, guncelle: bool = False) -> int:
    """Denetimden geçmiş satırları tek işlemde yazar; hata varsa hiçbir şey yazmaz."""
    from app.tablolar import GuvenliSinir

    if sonuc.hatalar:
        raise ValueError("Şablonda hata var; hiçbir satır yazılmadı.")
    if len(onaylayan.strip()) < 3:
        raise ValueError("Onaylayan kişinin adı gerekli.")
    try:
        for s in sonuc.satirlar:
            var = oturum.scalars(select(GuvenliSinir).where(
                GuvenliSinir.urun == s["urun"], GuvenliSinir.bolge == s["bolge"], GuvenliSinir.besin == s["besin"])).one_or_none()
            if var is not None and not guncelle:
                raise ValueError(f"{s['urun']} / {s['bolge']} / {s['besin']} zaten kayıtlı; değiştirmek için --guncelle kullanın.")
            if var is not None:
                oturum.delete(var)
                oturum.flush()
            oturum.add(GuvenliSinir(**s, onaylayan=onaylayan.strip(), onay_tarihi=onay_tarihi))
        oturum.commit()
    except Exception:
        oturum.rollback()
        raise
    return len(sonuc.satirlar)


def main() -> None:
    ap = argparse.ArgumentParser(description="Uzman şablonunu güvenli sınır tablosuna aktarır.")
    ap.add_argument("--dosya", type=Path, required=True)
    ap.add_argument("--onaylayan", required=True, help="Tabloyu onaylayan ziraat mühendisinin adı")
    ap.add_argument("--onay-tarihi", type=date.fromisoformat, required=True, help="YYYY-AA-GG")
    ap.add_argument("--guncelle", action="store_true", help="Var olan ürün+bölge+besin satırlarını değiştir")
    ap.add_argument("--kuru", action="store_true", help="Yalnızca denetle, veritabanına yazma")
    arg = ap.parse_args()

    sonuc = sablonu_oku(arg.dosya)
    print(f"Denetlendi: {len(sonuc.satirlar)} satır yazılmaya hazır, {sonuc.atlanan} satır boş (atlandı).")
    if sonuc.hatalar:
        print("HATALAR (hiçbir şey yazılmadı):")
        for h in sonuc.hatalar:
            print(" -", h)
        raise SystemExit(1)
    if arg.kuru:
        print("Kuru çalıştırma: veritabanına yazılmadı.")
        return

    from app.config import ayarlari_al
    from app.db import motor_olustur, oturum_fabrikasi, tablolari_olustur

    ayarlar = ayarlari_al()
    motor = motor_olustur(ayarlar.database_url)
    tablolari_olustur(motor)
    with oturum_fabrikasi(motor)() as oturum:
        try:
            print(f"{aktar(oturum, sonuc, arg.onaylayan, arg.onay_tarihi, arg.guncelle)} satır güvenli sınır tablosuna yazıldı.")
        except ValueError as hata:
            raise SystemExit(f"Yapılamadı: {hata}")


if __name__ == "__main__":
    main()
