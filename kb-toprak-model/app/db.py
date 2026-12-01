"""Veritabanı bağlantısı.

SQLAlchemy 2 kullanılır; aynı kod SQLite ve PostgreSQL ile çalışır.
Tablolar 2. adımda (veri şeması) bu dosyadaki Taban sınıfından türetilecek.
"""

from collections.abc import Iterator

from sqlalchemy import create_engine, event, text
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


def tablolari_olustur(motor: Engine) -> None:
    """Eksik tabloları oluşturur.

    Varsayım: geliştirme aşamasında şema değişiklikleri için geçiş (migration) aracı yok;
    gerçek veriyle sunucuya çıkmadan önce Alembic eklenecek.
    """
    from app import tablolar  # noqa: F401  (tabloların Taban'a kaydı için)

    Taban.metadata.create_all(motor)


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
