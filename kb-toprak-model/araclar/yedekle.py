"""Veritabanı ve model dosyalarının günlük yedeği.

Her çalıştırmada `yedekler/YYYYAAGG_SSDDss/` klasörü oluşur:
  - kbtoprak.db           SQLite'ın tutarlı kopyası (çalışan servisi durdurmadan, SQLite'ın kendi yedek işleviyle)
    ya da kbtoprak.sql    PostgreSQL'de pg_dump çıktısı (pg_dump kuruluysa)
  - model_kayitlari.zip   bütün model sürümleri ve raporları
  - bilgi.json            tarih, tablo başına kayıt sayısı, denetim sonucu

Kurallar:
  - Yedek alındıktan sonra açılıp denetlenir (SQLite bütünlük denetimi + kayıt sayıları); bozuksa log'a hata yazılır.
  - Eski yedekler: `KBT_YEDEK_SAKLAMA_GUN` (14) günden eski olanlar silinir, ama en yeni 3 yedek her durumda kalır.
    Yalnızca bu aracın oluşturduğu biçimdeki klasörlere dokunulur; veri/ içindeki elle alınmış yedeklere dokunulmaz.
  - Hiçbir durumda çökmez; sonuç Türkçe olarak logs/yedek.log dosyasına yazılır.

Kullanım:
    python -m araclar.yedekle
    python -m araclar.yedekle --saklama-gun 30
Geri yükleme (servis kapalıyken): yedekteki kbtoprak.db dosyasını veri/kbtoprak.db yerine kopyalayın;
model_kayitlari.zip içeriğini model_kayitlari/ klasörüne açın. Önce mevcut dosyaların kopyasını alın.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import shutil
import sqlite3
import subprocess
import zipfile
from contextlib import closing
from datetime import datetime, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.config import Ayarlar

KAYITCI_ADI = "kbtoprak.yedek"
KLASOR_BICIMI = re.compile(r"^\d{8}_\d{6}$")
EN_AZ_KALAN = 3


def kayitci_kur(log_klasoru: Path) -> logging.Logger:
    kayitci = logging.getLogger(KAYITCI_ADI)
    kayitci.setLevel(logging.INFO)
    log_klasoru.mkdir(parents=True, exist_ok=True)
    dosya = str((log_klasoru / "yedek.log").resolve())
    for h in list(kayitci.handlers):
        if isinstance(h, RotatingFileHandler) and h.baseFilename != dosya:
            kayitci.removeHandler(h)
            h.close()
    if not any(isinstance(h, RotatingFileHandler) for h in kayitci.handlers):
        dh = RotatingFileHandler(dosya, maxBytes=512_000, backupCount=3, encoding="utf-8")
        dh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S"))
        kayitci.addHandler(dh)
    return kayitci


def _sqlite_yolu(database_url: str) -> Path | None:
    if database_url.startswith("sqlite:///"):
        return Path(database_url.removeprefix("sqlite:///"))
    return None


def sqlite_yedekle(kaynak: Path, hedef: Path) -> dict[str, int]:
    """SQLite'ın yedek işleviyle tutarlı kopya alır, sonra kopyayı denetler. Dönüş: tablo → kayıt sayısı."""
    if not kaynak.exists():
        raise FileNotFoundError(f"Veritabanı dosyası yok: {kaynak}")
    # closing: Windows'ta dosya kilidi kalmasın (sqlite3'ün "with" bloğu bağlantıyı kapatmaz)
    with closing(sqlite3.connect(kaynak.resolve().as_uri() + "?mode=ro", uri=True)) as kaynak_bag, \
            closing(sqlite3.connect(hedef)) as hedef_bag:
        kaynak_bag.backup(hedef_bag)
    with closing(sqlite3.connect(hedef)) as bag:
        sonuc = bag.execute("PRAGMA integrity_check").fetchone()[0]
        if sonuc != "ok":
            raise RuntimeError(f"Yedeğin bütünlük denetimi başarısız: {sonuc}")
        tablolar = [r[0] for r in bag.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {t: bag.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tablolar}


def postgres_yedekle(database_url: str, hedef: Path) -> None:
    """pg_dump ile düz SQL yedeği. pg_dump kurulu değilse hata."""
    pg_dump = shutil.which("pg_dump")
    if not pg_dump:
        raise RuntimeError("pg_dump bulunamadı; PostgreSQL yedeği için PostgreSQL istemci araçlarını kurun.")
    adres = database_url.replace("+psycopg", "").replace("+psycopg2", "")
    with open(hedef, "wb") as cikti:
        islem = subprocess.run([pg_dump, "--no-owner", "--dbname", adres], stdout=cikti, stderr=subprocess.PIPE,
                               timeout=1800, check=False)
    if islem.returncode != 0:
        raise RuntimeError(f"pg_dump hata verdi: {islem.stderr.decode('utf-8', 'replace')[:300]}")


def modelleri_sikistir(klasor: Path, hedef: Path) -> int:
    """Model klasörünü zip'e koyar. Dönüş: dosya sayısı."""
    adet = 0
    with zipfile.ZipFile(hedef, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        if klasor.exists():
            for dosya in sorted(klasor.rglob("*")):
                if dosya.is_file():
                    zf.write(dosya, dosya.relative_to(klasor).as_posix())
                    adet += 1
    return adet


def eskileri_temizle(yedek_klasoru: Path, saklama_gun: int, simdi: datetime) -> list[str]:
    """Süresi dolmuş yedek klasörlerini siler (en yeni EN_AZ_KALAN her durumda kalır). Dönüş: silinenler."""
    klasorler = sorted((k for k in yedek_klasoru.iterdir() if k.is_dir() and KLASOR_BICIMI.match(k.name)),
                       key=lambda k: k.name, reverse=True)
    sinir = simdi - timedelta(days=saklama_gun)
    silinen = []
    for klasor in klasorler[EN_AZ_KALAN:]:
        try:
            tarih = datetime.strptime(klasor.name, "%Y%m%d_%H%M%S")
        except ValueError:
            continue
        if tarih < sinir:
            shutil.rmtree(klasor)
            silinen.append(klasor.name)
    return silinen


def yedek_al(ayarlar: Ayarlar, saklama_gun: int | None = None, simdi: datetime | None = None) -> dict:
    """Yedek alır, denetler, eskileri temizler. Hiçbir durumda istisna fırlatmaz; özet sözlüğü döner."""
    kayitci = kayitci_kur(ayarlar.log_klasoru)
    simdi = simdi or datetime.now()
    saklama_gun = ayarlar.yedek_saklama_gun if saklama_gun is None else saklama_gun
    ozet = {"klasor": None, "veritabani": None, "kayit_sayilari": {}, "model_dosyasi": 0, "silinen": [], "hatalar": []}
    try:
        ayarlar.yedek_klasoru.mkdir(parents=True, exist_ok=True)
        klasor = ayarlar.yedek_klasoru / simdi.strftime("%Y%m%d_%H%M%S")
        klasor.mkdir(exist_ok=False)
        ozet["klasor"] = str(klasor)
    except Exception as hata:  # noqa: BLE001
        ozet["hatalar"].append(f"Yedek klasörü oluşturulamadı: {hata}")
        kayitci.error("Yedek alınamadı: yedek klasörü oluşturulamadı: %s", hata)
        return ozet

    sqlite_dosyasi = _sqlite_yolu(ayarlar.database_url)
    try:
        if sqlite_dosyasi is not None:
            ozet["kayit_sayilari"] = sqlite_yedekle(sqlite_dosyasi, klasor / "kbtoprak.db")
            ozet["veritabani"] = "kbtoprak.db"
        else:
            postgres_yedekle(ayarlar.database_url, klasor / "kbtoprak.sql")
            ozet["veritabani"] = "kbtoprak.sql"
    except Exception as hata:  # noqa: BLE001
        ozet["hatalar"].append(f"Veritabanı yedeklenemedi: {hata}")
        kayitci.error("Veritabanı yedeklenemedi: %s", hata)

    try:
        ozet["model_dosyasi"] = modelleri_sikistir(ayarlar.model_klasoru, klasor / "model_kayitlari.zip")
    except Exception as hata:  # noqa: BLE001
        ozet["hatalar"].append(f"Model dosyaları yedeklenemedi: {hata}")
        kayitci.error("Model dosyaları yedeklenemedi: %s", hata)

    try:
        (klasor / "bilgi.json").write_text(json.dumps(
            {"tarih": simdi.isoformat(timespec="seconds"), **{k: v for k, v in ozet.items() if k != "silinen"}},
            ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as hata:  # noqa: BLE001
        ozet["hatalar"].append(f"bilgi.json yazılamadı: {hata}")

    if ozet["veritabani"] is not None:  # yeni yedek sağlam değilse eski yedekler silinmez
        try:
            ozet["silinen"] = eskileri_temizle(ayarlar.yedek_klasoru, saklama_gun, simdi)
        except Exception as hata:  # noqa: BLE001
            ozet["hatalar"].append(f"Eski yedekler temizlenemedi: {hata}")
            kayitci.error("Eski yedekler temizlenemedi: %s", hata)

    toplam = sum(ozet["kayit_sayilari"].values())
    if ozet["hatalar"]:
        kayitci.error("Yedek EKSİK: %s (%d hata).", klasor.name, len(ozet["hatalar"]))
    else:
        kayitci.info("Yedek alındı: %s, %d tablo / %d kayıt, %d model dosyası, %d eski yedek silindi.",
                     klasor.name, len(ozet["kayit_sayilari"]), toplam, ozet["model_dosyasi"], len(ozet["silinen"]))
    return ozet


def main() -> None:
    ap = argparse.ArgumentParser(description="Veritabanı ve model dosyalarını yedekler, eski yedekleri temizler.")
    ap.add_argument("--saklama-gun", type=int, default=None, help="Kaç günlük yedek saklanır (varsayılan: ayardan, 14)")
    arg = ap.parse_args()

    from app.config import ayarlari_al

    ozet = yedek_al(ayarlari_al(), arg.saklama_gun)
    if ozet["hatalar"]:
        print("Yedek EKSİK:")
        for h in ozet["hatalar"]:
            print(" -", h)
        raise SystemExit(1)
    print(f"Yedek alındı: {ozet['klasor']}")
    print(f"  {sum(ozet['kayit_sayilari'].values())} kayıt, {ozet['model_dosyasi']} model dosyası, "
          f"{len(ozet['silinen'])} eski yedek silindi.")


if __name__ == "__main__":
    main()
