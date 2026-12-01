"""Ziraat mühendisinin doldurduğu DOZ şablonunu (sablonlar/uzman_doz_tablosu.csv) doz tablosuna aktarır.

Kurallar (güvenli sınır aracıyla aynı, ek olarak sınır kontrolü):
  - Önce BÜTÜN satırlar denetlenir; tek bir satırda hata varsa HİÇBİR şey yazılmaz (ya hep ya hiç).
  - Her miktar güvenli sınır tablosundaki ÜST SINIRLA kontrol edilir:
      * bölgeye özel doz → o bölgenin sınırı, yoksa "Tümü" sınırı;
      * "Tümü" dozu → o ürün + besindeki EN DÜŞÜK üst sınır (her bölgede kullanılabileceği için).
    Sınırı aşan ya da güvenli sınırı hiç tanımlı olmayan satır varsa hiçbir şey yazılmaz.
    (Önce güvenli sınır şablonunu aktarın.) Alt sınırın altında kalan miktar yalnızca uyarıdır.
  - "#" açıklama satırları ve miktarı boş satırlar atlanır.
  - Birim yalnızca "kg/dönüm saf besin"; besin yalnızca N, P2O5, K2O; sınıf düşük / orta / yüksek.
  - "kaynak / not" ve "onaylayan uzman" her satırda zorunludur; onay tarihi komut satırından verilir.
  - Aynı ürün + bölge + besin + sınıf kayıtlıysa hata; --guncelle ile değiştirilir.

Kullanım:
    python -m araclar.doz_aktar --dosya doz.csv --onay-tarihi 2026-12-10 --kuru
    python -m araclar.doz_aktar --dosya doz.csv --onay-tarihi 2026-12-10 [--guncelle]
"""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from sqlalchemy import select

from araclar.sablon_aktar import AktarimSonucu, _rapor_yaz
from araclar.sablon_ortak import besin_coz, birim_denetle, bolge_denetle, satirlari_oku, sayi_coz, sinif_coz

SUTUNLAR = ["ürün", "bölge", "besin", "ihtiyaç sınıfı", "önerilen miktar", "birim", "uygulama zamanı",
            "kaynak / not", "onaylayan uzman"]


def sablonu_oku(dosya: Path) -> AktarimSonucu:
    """Biçim denetimi (veritabanına bakmadan)."""
    sonuc = AktarimSonucu()
    satirlar, baslik_hatasi = satirlari_oku(dosya, SUTUNLAR)
    if baslik_hatasi:
        sonuc.hatalar.append(baslik_hatasi)
        return sonuc
    gorulen = set()
    for no, (urun, bolge, besin_m, sinif_m, miktar_m, birim, zaman, kaynak, onaylayan) in satirlar:
        if not miktar_m:
            sonuc.atlanan += 1
            continue
        yer = f"{no}. satır ({urun or '?'} / {bolge or '?'} / {besin_m or '?'} / {sinif_m or '?'})"
        try:
            if not urun:
                raise ValueError("ürün boş")
            bolge_denetle(bolge)
            besin = besin_coz(besin_m)
            sinif = sinif_coz(sinif_m)
            miktar = sayi_coz(miktar_m)
            if not 0 <= miktar <= 100:
                raise ValueError(f"önerilen miktar {miktar:g} kabul aralığının (0–100 kg/dönüm saf besin) dışında")
            birim_denetle(birim)
            if len(kaynak) < 3:
                raise ValueError("kaynak / not boş; dayanak belge veya açıklama zorunludur")
            if len(onaylayan) < 3:
                raise ValueError("onaylayan uzman boş; her satırda onaylayan uzmanın adı zorunludur")
            anahtar = (urun.casefold(), bolge, besin, sinif)
            if anahtar in gorulen:
                raise ValueError("aynı ürün + bölge + besin + sınıf dosyada iki kez var")
            gorulen.add(anahtar)
            sonuc.satirlar.append({"urun": urun, "bolge": bolge, "besin": besin, "sinif": sinif, "kg_da": miktar,
                                   "uygulama_zamani": zaman[:200] or None, "kaynak_belge": kaynak[:500],
                                   "onaylayan": onaylayan[:80], "_yer": yer})
        except ValueError as hata:
            sonuc.hatalar.append(f"{yer}: {hata}")
    return sonuc


def sinirla_denetle(oturum, sonuc: AktarimSonucu) -> AktarimSonucu:
    """Her miktarı güvenli sınır tablosuyla karşılaştırır; aşan / sınırsız satırlar hata olur."""
    from app.guvenlik import doz_sinir_denetimi

    for s in sonuc.satirlar:
        hata, uyari = doz_sinir_denetimi(oturum, s["urun"], s["bolge"], s["besin"], s["kg_da"])
        if hata:
            sonuc.hatalar.append(f"{s['_yer']}: {hata}")
        elif uyari:
            sonuc.uyarilar.append(f"{s['_yer']}: {uyari}")
    return sonuc


def aktar(oturum, sonuc: AktarimSonucu, onay_tarihi: date, guncelle: bool = False) -> int:
    """Sınır denetimini (yeniden) yapar ve hata yoksa tek işlemde yazar; aksi halde hiçbir şey yazmaz."""
    from app.tablolar import DozOnerisi

    if sonuc.hatalar:
        raise ValueError("Şablonda hata var; hiçbir satır yazılmadı.")
    sinirla_denetle(oturum, sonuc)
    if sonuc.hatalar:
        raise ValueError("Güvenli sınırı aşan veya sınırı tanımsız satır var; hiçbir satır yazılmadı.")
    try:
        for s in sonuc.satirlar:
            alanlar = {k: v for k, v in s.items() if not k.startswith("_")}
            var = oturum.scalars(select(DozOnerisi).where(
                DozOnerisi.urun == s["urun"], DozOnerisi.bolge == s["bolge"], DozOnerisi.besin == s["besin"],
                DozOnerisi.sinif == s["sinif"])).one_or_none()
            if var is not None and not guncelle:
                raise ValueError(f"{s['urun']} / {s['bolge']} / {s['besin']} / {s['sinif']} zaten kayıtlı; "
                                 "değiştirmek için --guncelle kullanın.")
            if var is not None:
                oturum.delete(var)
                oturum.flush()
            oturum.add(DozOnerisi(**alanlar, onay_tarihi=onay_tarihi))
        oturum.commit()
    except Exception:
        oturum.rollback()
        raise
    return len(sonuc.satirlar)


def main() -> None:
    ap = argparse.ArgumentParser(description="Doz şablonunu doz tablosuna aktarır (güvenli sınır kontrolüyle).")
    ap.add_argument("--dosya", type=Path, required=True)
    ap.add_argument("--onay-tarihi", type=date.fromisoformat, required=True, help="YYYY-AA-GG")
    ap.add_argument("--guncelle", action="store_true", help="Var olan ürün+bölge+besin+sınıf satırlarını değiştir")
    ap.add_argument("--kuru", action="store_true", help="Yalnızca denetle (sınır kontrolü dahil), veritabanına yazma")
    arg = ap.parse_args()

    from app.config import ayarlari_al
    from app.db import motor_olustur, oturum_fabrikasi, tablolari_olustur

    ayarlar = ayarlari_al()
    motor = motor_olustur(ayarlar.database_url)
    tablolari_olustur(motor)
    sonuc = sablonu_oku(arg.dosya)
    with oturum_fabrikasi(motor)() as oturum:
        if not sonuc.hatalar:
            sinirla_denetle(oturum, sonuc)
        _rapor_yaz(sonuc)
        if sonuc.hatalar:
            raise SystemExit(1)
        if arg.kuru:
            print("Kuru çalıştırma: veritabanına yazılmadı.")
            return
        sonuc.uyarilar.clear()  # aktar() denetimi yeniden yapar
        try:
            print(f"{aktar(oturum, sonuc, arg.onay_tarihi, arg.guncelle)} satır doz tablosuna yazıldı.")
        except ValueError as hata:
            raise SystemExit(f"Yapılamadı: {hata}")


if __name__ == "__main__":
    main()
