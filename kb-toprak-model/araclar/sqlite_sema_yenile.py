"""Geliştirme SQLite veritabanını güncel şemaya taşır ve isteğe bağlı kayıtları "test" olarak işaretler.

Neden: SQLite, var olan bir tablodaki CHECK kısıtını (ör. kaynak IN (...)) yerinde değiştiremez.
Bu araç yeni şemayla boş bir veritabanı kurar, bütün satırları KİMLİKLERİYLE kopyalar (sabit test
setindeki kimlikler bozulmasın), sayıları doğrular ve eski dosyayı yedekleyip yerine koyar.
Gerçek sunucuda (PostgreSQL) bu iş Alembic geçişleriyle yapılmalıdır.

Kullanım:
    python -m araclar.sqlite_sema_yenile                      # yalnızca şemayı yenile
    python -m araclar.sqlite_sema_yenile --test-ornek 5001    # ayrıca 5001 numaralı örneği ve bağlı
                                                              # öneri/geri bildirim/hasat kayıtlarını "test" yap
"""

from __future__ import annotations

import argparse
import shutil
from datetime import datetime
from pathlib import Path

from sqlalchemy import MetaData, create_engine, func, select, text, update

from app.config import ayarlari_al
from app.db import Taban, motor_olustur, tablolari_olustur


def _sqlite_yolu(url: str) -> Path:
    if not url.startswith("sqlite:///"):
        raise SystemExit("Bu araç yalnızca SQLite içindir; PostgreSQL'de Alembic kullanın.")
    return Path(url.removeprefix("sqlite:///"))


def sema_yenile(db: Path) -> dict[str, int]:
    """Yeni şemayla yeniden kurar; tablo başına kopyalanan satır sayısını döndürür."""
    yeni = db.with_suffix(".yeni.db")
    if yeni.exists():
        yeni.unlink()
    eski_motor = create_engine(f"sqlite:///{db.as_posix()}")
    yeni_motor = motor_olustur(f"sqlite:///{yeni.as_posix()}")
    tablolari_olustur(yeni_motor)
    eski_meta = MetaData()
    eski_meta.reflect(bind=eski_motor)
    sayilar = {}
    with eski_motor.connect() as kaynak, yeni_motor.begin() as hedef:
        hedef.execute(text("PRAGMA foreign_keys=OFF"))  # kopyalama sırasında sıra sorunu olmasın
        for tablo in Taban.metadata.sorted_tables:  # bağımlılık sırasıyla
            if tablo.name not in eski_meta.tables:
                sayilar[tablo.name] = 0
                continue
            eski_tablo = eski_meta.tables[tablo.name]
            ortak = [c.name for c in tablo.columns if c.name in eski_tablo.columns]
            satirlar = [dict(r._mapping) for r in kaynak.execute(select(*[eski_tablo.c[a] for a in ortak]))]
            if satirlar:
                hedef.execute(tablo.insert(), satirlar)
            sayilar[tablo.name] = len(satirlar)
    # Doğrulama: her tablodaki satır sayısı aynı olmalı
    with eski_motor.connect() as k, yeni_motor.connect() as h:
        for tablo in Taban.metadata.sorted_tables:
            if tablo.name in eski_meta.tables:
                a = k.execute(select(func.count()).select_from(eski_meta.tables[tablo.name])).scalar()
                b = h.execute(select(func.count()).select_from(tablo)).scalar()
                if a != b:
                    raise SystemExit(f"Doğrulama başarısız: {tablo.name} eski {a}, yeni {b}. Eski dosyaya dokunulmadı.")
        h.execute(text("PRAGMA foreign_key_check"))
    eski_motor.dispose()
    yeni_motor.dispose()
    yedek = db.with_name(f"{db.stem}_yedek_{datetime.now():%Y%m%d_%H%M%S}.db")
    shutil.copy2(db, yedek)
    yeni.replace(db)
    print(f"Yedek: {yedek}")
    return sayilar


def test_olarak_isaretle(db: Path, ornek_idleri: list[int]) -> dict[str, int]:
    """Verilen örnekleri ve onlara bağlı öneri, geri bildirim, hasat kayıtlarını kaynak='test' yapar."""
    from app.tablolar import Etiket, GeriBildirim, HasatSonucu, Oneri, ToprakOrnegi

    motor = motor_olustur(f"sqlite:///{db.as_posix()}")
    with motor.begin() as b:
        oneri_idleri = list(b.execute(select(Oneri.id).where(Oneri.ornek_id.in_(ornek_idleri))).scalars())
        sonuc = {
            "toprak_ornekleri": b.execute(update(ToprakOrnegi).where(ToprakOrnegi.id.in_(ornek_idleri)).values(kaynak="test")).rowcount,
            "oneriler": b.execute(update(Oneri).where(Oneri.id.in_(oneri_idleri)).values(kaynak="test")).rowcount,
            "geri_bildirimler": b.execute(update(GeriBildirim).where(GeriBildirim.oneri_id.in_(oneri_idleri)).values(kaynak="test")).rowcount,
            "hasat_sonuclari": b.execute(update(HasatSonucu).where(HasatSonucu.ornek_id.in_(ornek_idleri)).values(kaynak="test")).rowcount,
            "etiketler": b.execute(update(Etiket).where(Etiket.ornek_id.in_(ornek_idleri)).values(kaynak="test")).rowcount,
        }
    motor.dispose()
    return sonuc


def main() -> None:
    ap = argparse.ArgumentParser(description="SQLite şemasını yeniler; isteğe bağlı kayıtları 'test' yapar.")
    ap.add_argument("--test-ornek", type=int, nargs="*", default=[], help="'test' yapılacak toprak örneği numaraları")
    arg = ap.parse_args()
    db = _sqlite_yolu(ayarlari_al().database_url)
    if not db.exists():
        raise SystemExit(f"Veritabanı bulunamadı: {db}")
    print("Şema yenilendi, kopyalanan satırlar:", sema_yenile(db))
    if arg.test_ornek:
        print("'test' olarak işaretlendi:", test_olarak_isaretle(db, arg.test_ornek))


if __name__ == "__main__":
    main()
