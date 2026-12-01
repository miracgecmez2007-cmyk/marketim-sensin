"""Ziraat mühendisinin doldurduğu GÜVENLİ SINIR şablonunu (sablonlar/uzman_doz_ve_guvenli_sinir_tablosu.csv)
güvenli sınır tablosuna aktarır. (Doz tablosu için: araclar/doz_aktar.py)

Kurallar:
  - Önce BÜTÜN satırlar denetlenir. Tek bir satırda hata varsa HİÇBİR şey yazılmaz (ya hep ya hiç).
  - "#" ile başlayan açıklama satırları ve alt/üst sınırı boş satırlar atlanır.
  - Birim yalnızca "kg/dönüm saf besin"; besin yalnızca N, P2O5, K2O (araclar/sablon_ortak.py).
  - "kaynak / not" zorunludur.
  - Aynı ürün + bölge + besin zaten kayıtlıysa hata verilir; --guncelle ile eskisi değiştirilir.
  - Onaylayan kişi ve onay tarihi komut satırından verilir ve her satıra yazılır.

Kullanım:
    python -m araclar.sablon_aktar --dosya doldurulmus.csv --onaylayan "Ad Soyad" --onay-tarihi 2026-12-10 --kuru
    python -m araclar.sablon_aktar --dosya doldurulmus.csv --onaylayan "Ad Soyad" --onay-tarihi 2026-12-10
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from sqlalchemy import select

from araclar.sablon_ortak import besin_coz, birim_denetle, bolge_denetle, satirlari_oku, sayi_coz

SUTUNLAR = ["ürün", "bölge", "besin", "alt sınır", "üst sınır", "birim", "kaynak / not"]


@dataclass
class AktarimSonucu:
    satirlar: list[dict] = field(default_factory=list)  # yazılacak (denetimden geçmiş) satırlar
    atlanan: int = 0  # doldurulmamış satırlar
    hatalar: list[str] = field(default_factory=list)
    uyarilar: list[str] = field(default_factory=list)


def sablonu_oku(dosya: Path) -> AktarimSonucu:
    """Dosyayı okur ve denetler; veritabanına dokunmaz."""
    sonuc = AktarimSonucu()
    satirlar, baslik_hatasi = satirlari_oku(dosya, SUTUNLAR)
    if baslik_hatasi:
        sonuc.hatalar.append(baslik_hatasi)
        return sonuc
    gorulen = set()
    for no, (urun, bolge, besin_m, alt_m, ust_m, birim, kaynak) in satirlar:
        if not ust_m and not alt_m:
            sonuc.atlanan += 1
            continue
        yer = f"{no}. satır ({urun or '?'} / {bolge or '?'} / {besin_m or '?'})"
        try:
            if not urun:
                raise ValueError("ürün boş")
            bolge_denetle(bolge)
            besin = besin_coz(besin_m)
            alt, ust = sayi_coz(alt_m), sayi_coz(ust_m)
            if ust is None:
                raise ValueError("alt sınır var ama üst sınır boş; üst sınır zorunludur")
            if not 0 < ust <= 100:
                raise ValueError(f"üst sınır {ust:g} kabul aralığının (0–100 kg/dönüm saf besin) dışında")
            if alt is not None and alt > ust:
                raise ValueError(f"alt sınır ({alt:g}) üst sınırdan ({ust:g}) büyük")
            birim_denetle(birim)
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


def _rapor_yaz(sonuc: AktarimSonucu) -> None:
    print(f"Denetlendi: {len(sonuc.satirlar)} satır yazılmaya hazır, {sonuc.atlanan} satır boş (atlandı).")
    for u in sonuc.uyarilar:
        print(" ! Uyarı:", u)
    if sonuc.hatalar:
        print("HATALAR (hiçbir şey yazılmadı):")
        for h in sonuc.hatalar:
            print(" -", h)


def main() -> None:
    ap = argparse.ArgumentParser(description="Güvenli sınır şablonunu güvenli sınır tablosuna aktarır.")
    ap.add_argument("--dosya", type=Path, required=True)
    ap.add_argument("--onaylayan", required=True, help="Tabloyu onaylayan ziraat mühendisinin adı")
    ap.add_argument("--onay-tarihi", type=date.fromisoformat, required=True, help="YYYY-AA-GG")
    ap.add_argument("--guncelle", action="store_true", help="Var olan ürün+bölge+besin satırlarını değiştir")
    ap.add_argument("--kuru", action="store_true", help="Yalnızca denetle, veritabanına yazma")
    arg = ap.parse_args()

    sonuc = sablonu_oku(arg.dosya)
    _rapor_yaz(sonuc)
    if sonuc.hatalar:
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
