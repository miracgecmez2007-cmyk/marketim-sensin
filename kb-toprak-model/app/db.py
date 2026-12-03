"""Veritabanı bağlantısı.

SQLAlchemy 2 kullanılır; aynı kod SQLite ve PostgreSQL ile çalışır.
Tablolar 2. adımda (veri şeması) bu dosyadaki Taban sınıfından türetilecek.
"""

import logging
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Taban(DeclarativeBase):
    """Tüm veritabanı tablolarının ortak tabanı."""


def motor_olustur(database_url: str) -> Engine:
    """Verilen adres için veritabanı motoru oluşturur."""
    baglanti_secenekleri = {}
    if database_url.startswith("sqlite"):
        # SQLite: FastAPI farklı iş parçacıklarından erişebilsin
        baglanti_secenekleri["check_same_thread"] = False
    motor = create_engine(database_url, connect_args=baglanti_secenekleri, pool_pre_ping=True)
    if database_url.startswith("sqlite"):
        # SQLite yabancı anahtar kısıtlarını varsayılan olarak denetlemez; her bağlantıda açılır
        @event.listens_for(motor, "connect")
        def _yabanci_anahtarlari_ac(dbapi_baglanti, _kayit):
            imlec = dbapi_baglanti.cursor()
            imlec.execute("PRAGMA foreign_keys=ON")
            imlec.close()
    return motor


PROJE_KOKU = Path(__file__).resolve().parent.parent
kayitci = logging.getLogger("kbtoprak.db")


def alembic_ayari(baglanti=None):
    """Alembic yapılandırması (migrations/ klasörü). Bağlantı verilirse geçişler o bağlantıda çalışır."""
    from alembic.config import Config

    ayar = Config(str(PROJE_KOKU / "alembic.ini"))
    ayar.set_main_option("script_location", str(PROJE_KOKU / "migrations"))
    if baglanti is not None:
        ayar.attributes["connection"] = baglanti
    return ayar


def sema_durumu(motor: Engine) -> dict:
    """Veritabanının şema sürümü: {"mevcut": "0001" | None, "son": "0001", "tablo_var": bool}."""
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory

    son = ScriptDirectory.from_config(alembic_ayari()).get_current_head()
    with motor.connect() as baglanti:
        tablolar = set(inspect(baglanti).get_table_names())
        mevcut = MigrationContext.configure(baglanti).get_current_revision()
    return {"mevcut": mevcut, "son": son, "tablo_var": bool(tablolar - {"alembic_version"})}


def tablolari_olustur(motor: Engine) -> None:
    """Veritabanını kullanıma hazırlar (şema sürümleri Alembic ile: migrations/).

    - Boş veritabanı: bütün tablolar kurulur ve en son şema sürümü olarak işaretlenir.
    - Şema sürümü eskiyse: veriye DOKUNULMAZ; günlüğe "python -m araclar.sema_guncelle" uyarısı yazılır
      (güncelleme önce yedek alır). Şema sürümü kaydı olmayan eski veritabanları da bu araçla işaretlenir.
    """
    from alembic import command

    from app import tablolar  # noqa: F401  (tabloların Taban'a kaydı için)

    durum = sema_durumu(motor)
    if not durum["tablo_var"]:
        with motor.begin() as baglanti:
            Taban.metadata.create_all(baglanti)
            command.stamp(alembic_ayari(baglanti), "head")
        return
    if durum["mevcut"] != durum["son"]:
        kayitci.warning("Veritabanı şeması güncel değil (mevcut: %s, son: %s). Güncellemek için: "
                        "python -m araclar.sema_guncelle", durum["mevcut"] or "kayıt yok", durum["son"])


def oturum_fabrikasi(motor: Engine) -> sessionmaker[Session]:
    """Veritabanı oturumu üreten fabrika."""
    return sessionmaker(bind=motor, autoflush=False, expire_on_commit=False)


def veritabani_calisiyor_mu(motor: Engine) -> bool:
    """Basit bir sorguyla bağlantıyı dener."""
    try:
        with motor.connect() as baglanti:
            baglanti.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def oturum_ver(fabrika: sessionmaker[Session]) -> Iterator[Session]:
    """İstek başına bir oturum açar ve iş bitince kapatır."""
    oturum = fabrika()
    try:
        yield oturum
    finally:
        oturum.close()
