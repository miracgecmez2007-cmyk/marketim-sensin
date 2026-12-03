"""Alembic ortamı: şema geçişleri uygulamanın tablolarıyla (app.tablolar) ve ayarlarıyla çalışır.

Bağlantı önceliği: (1) çağıranın verdiği açık bağlantı (config.attributes["connection"]; uygulama ve testler),
(2) config'e verilen adres (sqlalchemy.url), (3) KBT_DATABASE_URL / .env.
SQLite ALTER TABLE desteği kısıtlı olduğu için "batch" kipi kullanılır (tablo yeniden kurularak değiştirilir).
"""

from alembic import context

from app import tablolar  # noqa: F401  (tabloların Taban'a kaydı)
from app.db import Taban, motor_olustur

config = context.config
hedef_metadata = Taban.metadata


def _ayarla(baglanti) -> None:
    context.configure(connection=baglanti, target_metadata=hedef_metadata,
                      render_as_batch=baglanti.dialect.name == "sqlite", compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def cevrim_disi() -> None:
    """SQL çıktısı üretir (veritabanına bağlanmadan): alembic upgrade head --sql"""
    context.configure(url=_adres(), target_metadata=hedef_metadata, literal_binds=True,
                      render_as_batch=_adres().startswith("sqlite"))
    with context.begin_transaction():
        context.run_migrations()


def _adres() -> str:
    adres = config.get_main_option("sqlalchemy.url")
    if adres:
        return adres
    from app.config import ayarlari_al

    return ayarlari_al().database_url


def cevrim_ici() -> None:
    baglanti = config.attributes.get("connection")
    if baglanti is not None:
        _ayarla(baglanti)
        return
    motor = motor_olustur(_adres())
    try:
        with motor.connect() as baglanti:
            _ayarla(baglanti)
            baglanti.commit()
    finally:
        motor.dispose()


if context.is_offline_mode():
    cevrim_disi()
else:
    cevrim_ici()
