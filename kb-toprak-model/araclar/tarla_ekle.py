"""Bir GeoJSON tarla sınırı dosyasını uydu takibi için `tarlalar` tablosuna ekler.

  - Dosya GeoJSON Feature (properties içinde "ad", "il" olabilir) ya da düz Polygon / MultiPolygon olabilir.
  - Sınır, API ile aynı kurallarla denetlenir (WGS84 [boylam, enlem], geçerli çokgen, 0,1-100.000 dekar).
  - Aynı adda tarla zaten varsa yenisi eklenmez; var olanın numarası yazılır (komut tekrar çalıştırılabilir).
  - Hiçbir kayıt silinmez veya değiştirilmez. Bu komut internete çıkmaz.

Kullanım:
    python -m araclar.tarla_ekle                                   # ÖRNEK Çukurova tarlası
    python -m araclar.tarla_ekle --dosya benim_tarlam.geojson --ad "Kuzey parsel" --il Adana
    python -m araclar.tarla_ekle --kuru                            # yalnızca denetle, yazma

Ardından canlı deneme (Planetary Computer'a yalnızca tarla sınırı ve tarih aralığı gider):
    python -m uydu.gunluk --tarla <numara>
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.semalar import TarlaGirdi, tarla_alani_dekar
from app.tablolar import Tarla

ORNEK_DOSYA = Path(__file__).resolve().parent.parent / "ornekler" / "ornek_tarla_cukurova.geojson"


def dosyadan_girdi(dosya: Path, ad: str | None = None, il: str | None = None) -> TarlaGirdi:
    """GeoJSON dosyasını okuyup denetler. Hata iletisi Türkçe ValueError olarak döner."""
    try:
        veri = json.loads(Path(dosya).read_text(encoding="utf-8-sig"))
    except FileNotFoundError as hata:
        raise ValueError(f"Dosya bulunamadı: {dosya}") from hata
    except json.JSONDecodeError as hata:
        raise ValueError(f"Dosya GeoJSON (JSON) olarak okunamadı: {hata}") from hata
    if not isinstance(veri, dict):
        raise ValueError("Dosya tek bir GeoJSON Feature veya Polygon / MultiPolygon içermeli.")
    if veri.get("type") == "FeatureCollection":
        ogeler = veri.get("features") or []
        if len(ogeler) != 1:
            raise ValueError(f"Dosyada {len(ogeler)} tarla var; her dosyada tek tarla olmalı.")
        veri = ogeler[0]
    ozellikler = (veri.get("properties") or {}) if veri.get("type") == "Feature" else {}
    tarla_adi = ad or ozellikler.get("ad") or Path(dosya).stem
    try:
        return TarlaGirdi(ad=tarla_adi, il=il or ozellikler.get("il"), sinir_geojson=veri)
    except ValidationError as hata:
        iletiler = "; ".join(str(h.get("msg", "")).removeprefix("Value error, ") for h in hata.errors())
        raise ValueError(f"Tarla sınırı kabul edilmedi: {iletiler}") from hata


def tarla_ekle(oturum: Session, girdi: TarlaGirdi) -> tuple[Tarla, bool]:
    """Tarlayı ekler. Aynı adda tarla varsa onu döner ve hiçbir şey yazmaz. (tarla, yeni_mi)"""
    var_olan = oturum.scalars(select(Tarla).where(Tarla.ad == girdi.ad).order_by(Tarla.id)).first()
    if var_olan is not None:
        return var_olan, False
    tarla = Tarla(ad=girdi.ad, il=girdi.il, sinir_geojson=girdi.sinir_geojson,
                  alan_dekar=round(tarla_alani_dekar(girdi.sinir_geojson), 2))
    oturum.add(tarla)
    oturum.commit()
    return tarla, True


def main() -> None:
    ap = argparse.ArgumentParser(description="GeoJSON tarla sınırını uydu takibi için ekler.")
    ap.add_argument("--dosya", type=Path, default=ORNEK_DOSYA, help="GeoJSON dosyası (varsayılan: ÖRNEK Çukurova)")
    ap.add_argument("--ad", default=None, help="Tarla adı (dosyadakinin yerine)")
    ap.add_argument("--il", default=None, help="İl (dosyadakinin yerine)")
    ap.add_argument("--kuru", action="store_true", help="Yalnızca denetle, veritabanına yazma")
    arg = ap.parse_args()

    try:
        girdi = dosyadan_girdi(arg.dosya, arg.ad, arg.il)
    except ValueError as hata:
        raise SystemExit(f"Yapılamadı: {hata}")
    alan = tarla_alani_dekar(girdi.sinir_geojson)
    print(f"Sınır geçerli: \"{girdi.ad}\" ({girdi.il or 'il yok'}), {alan:.2f} dekar.")
    if arg.kuru:
        print("Kuru çalıştırma: veritabanına yazılmadı.")
        return

    from app.config import ayarlari_al
    from app.db import motor_olustur, oturum_fabrikasi, tablolari_olustur

    ayarlar = ayarlari_al()
    motor = motor_olustur(ayarlar.database_url)
    tablolari_olustur(motor)
    with oturum_fabrikasi(motor)() as oturum:
        tarla, yeni = tarla_ekle(oturum, girdi)
    if yeni:
        print(f"Tarla eklendi: numara {tarla.id}.")
    else:
        print(f"Bu adda tarla zaten kayıtlı (numara {tarla.id}); yeni kayıt eklenmedi.")
    print(f"Canlı deneme için:  python -m uydu.gunluk --tarla {tarla.id}")


if __name__ == "__main__":
    main()
