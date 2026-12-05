"""Veritabanı şemasını en son sürüme günceller (Alembic geçişleri: migrations/versions/).

Adımlar:
  1. Şema sürümünü gösterir (mevcut / son).
  2. Şema sürümü kaydı olmayan eski veritabanı (Alembic öncesi): tablolar başlangıç şemasıyla (0001) birebir
     uyuşuyorsa 0001 olarak işaretlenir; uyuşmuyorsa farklar yazılır ve hiçbir şey yapılmaz.
  3. Güncelleme gerekiyorsa ÖNCE YEDEK alınır (araclar.yedekle); yedek alınamazsa güncelleme yapılmaz.
  4. Geçişler uygulanır. Kayıtlar silinmez; her geçiş dosyası ne yaptığını açıklar.

Kullanım:
    python -m araclar.sema_guncelle --kuru     # yalnızca durumu ve bekleyen geçişleri göster
    python -m araclar.sema_guncelle            # yedek al + güncelle
Yeni geçiş yazmak (geliştirici): tabloyu app/tablolar.py'de değiştirip
    .venv\\Scripts\\alembic revision --autogenerate -m "ne değişti"
ile dosya üretin, dosyayı gözden geçirin, testleri çalıştırın.
"""

from __future__ import annotations

import argparse

from sqlalchemy.engine import Engine

from app.config import Ayarlar
from app.db import Taban, alembic_ayari, motor_olustur, sema_durumu, tablolari_olustur

BASLANGIC = "0001"


def farklar(motor: Engine) -> list:
    """Veritabanı ile tablo tanımları arasındaki farklar (Alembic karşılaştırması). Boş liste: uyuşuyor."""
    from alembic.autogenerate import compare_metadata
    from alembic.runtime.migration import MigrationContext

    from app import tablolar  # noqa: F401

    with motor.connect() as baglanti:
        baglam = MigrationContext.configure(baglanti, opts={"compare_type": True})
        return compare_metadata(baglam, Taban.metadata)


def baslangic_semasi() -> dict[str, set[str]]:
    """Başlangıç sürümünün (0001) tabloları ve sütunları: geçici bellek veritabanında 0001'e kadar geçiş uygulanır."""
    from alembic import command
    from sqlalchemy import inspect

    gecici = motor_olustur("sqlite://")
    try:
        with gecici.begin() as baglanti:
            command.upgrade(alembic_ayari(baglanti), BASLANGIC)
            ins = inspect(baglanti)
            return {t: {k["name"] for k in ins.get_columns(t)} for t in ins.get_table_names() if t != "alembic_version"}
    finally:
        gecici.dispose()


def baslangic_farki(motor: Engine) -> list[str]:
    """Şema kaydı olmayan (Alembic öncesi) veritabanının 0001 tablolarıyla farkları. Boş liste: uyuşuyor."""
    from sqlalchemy import inspect

    beklenen = baslangic_semasi()
    with motor.connect() as baglanti:
        ins = inspect(baglanti)
        var = {t: {k["name"] for k in ins.get_columns(t)} for t in ins.get_table_names() if t != "alembic_version"}
    fark = [f"eksik tablo: {t}" for t in sorted(set(beklenen) - set(var))]
    fark += [f"beklenmeyen tablo: {t}" for t in sorted(set(var) - set(beklenen))]
    for t in sorted(set(beklenen) & set(var)):
        if beklenen[t] != var[t]:
            fark.append(f"{t}: sütunlar farklı (eksik {sorted(beklenen[t] - var[t])}, fazla {sorted(var[t] - beklenen[t])})")
    return fark


def guncelle(ayarlar: Ayarlar, motor: Engine, kuru: bool = False, yedek=None) -> list[str]:
    """Şemayı günceller; yapılanları Türkçe satırlar olarak döndürür. Güvenli değilse ValueError."""
    from alembic import command
    from alembic.script import ScriptDirectory

    satirlar = []
    durum = sema_durumu(motor)
    satirlar.append(f"Şema sürümü: mevcut {durum['mevcut'] or 'kayıt yok'}, son {durum['son']}.")
    if not durum["tablo_var"]:
        if not kuru:
            tablolari_olustur(motor)
            satirlar.append("Veritabanı boştu: bütün tablolar kuruldu ve en son sürüm olarak işaretlendi.")
        return satirlar

    mevcut = durum["mevcut"]
    if mevcut is None:
        fark = baslangic_farki(motor)
        if fark:
            raise ValueError("Şema sürümü kaydı yok ve tablolar başlangıç şemasıyla uyuşmuyor; otomatik işaretlenmedi. "
                             f"Farklar: {fark}")
        satirlar.append("Şema sürümü kaydı yok (Alembic öncesi veritabanı); tablolar başlangıç şemasıyla uyuşuyor.")

    betikler = ScriptDirectory.from_config(alembic_ayari())
    bekleyen = [b.revision for b in betikler.iterate_revisions(durum["son"], mevcut or "base")]
    if mevcut is None:
        bekleyen = [r for r in bekleyen if r != BASLANGIC]
    if mevcut == durum["son"]:
        satirlar.append("Şema güncel; yapılacak bir şey yok.")
        return satirlar
    satirlar.append(f"Uygulanacak geçişler: {', '.join(reversed(bekleyen)) or 'yok (yalnızca işaretleme)'}.")
    if kuru:
        satirlar.append("Kuru çalıştırma: hiçbir şey değiştirilmedi.")
        return satirlar

    if yedek is None:
        from araclar.yedekle import yedek_al as yedek
    ozet = yedek(ayarlar)
    if ozet["hatalar"]:
        raise ValueError("Yedek alınamadığı için güncelleme yapılmadı: " + "; ".join(ozet["hatalar"]))
    satirlar.append(f"Yedek alındı: {ozet['klasor']}")

    with motor.begin() as baglanti:
        ayar = alembic_ayari(baglanti)
        if mevcut is None:
            command.stamp(ayar, BASLANGIC)
        command.upgrade(ayar, "head")
    satirlar.append(f"Şema güncellendi: {sema_durumu(motor)['mevcut']}.")
    return satirlar


def main() -> None:
    ap = argparse.ArgumentParser(description="Veritabanı şemasını yedek alarak en son sürüme günceller.")
    ap.add_argument("--kuru", action="store_true", help="Yalnızca durumu göster, değiştirme")
    arg = ap.parse_args()

    from app.config import ayarlari_al

    ayarlar = ayarlari_al()
    motor = motor_olustur(ayarlar.database_url)
    try:
        for satir in guncelle(ayarlar, motor, kuru=arg.kuru):
            print(satir)
    except ValueError as hata:
        raise SystemExit(f"Yapılamadı: {hata}")
    finally:
        motor.dispose()


if __name__ == "__main__":
    main()
