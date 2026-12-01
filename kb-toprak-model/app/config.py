"""Uygulama ayarları.

Ayarlar ortam değişkenlerinden veya proje klasöründeki .env dosyasından okunur.
Örnek: KBT_DATABASE_URL=postgresql+psycopg://kullanici:sifre@sunucu:5432/kbtoprak
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Proje kök klasörü (kb-toprak-model/)
PROJE_KOKU = Path(__file__).resolve().parent.parent


class Ayarlar(BaseSettings):
    """Tüm ayarlar tek yerde. Ortam değişkeni öneki: KBT_"""

    model_config = SettingsConfigDict(env_prefix="KBT_", env_file=PROJE_KOKU / ".env", extra="ignore")

    # Varsayım: geliştirmede SQLite kullanılır (kullanıcı onayı, 1 Aralık 2026).
    # Sunucuda PostgreSQL için yalnızca bu adres değiştirilir; kod aynı kalır.
    database_url: str = f"sqlite:///{(PROJE_KOKU / 'veri' / 'kbtoprak.db').as_posix()}"

    # Eğitilmiş model sürümlerinin saklandığı klasör
    model_klasoru: Path = PROJE_KOKU / "model_kayitlari"

    # Kaç yeni geri bildirimde otomatik yeniden eğitim başlayacağı (5. adımda kullanılacak)
    yeniden_egitim_esigi: int = 200


@lru_cache
def ayarlari_al() -> Ayarlar:
    """Ayarları bir kez okuyup önbellekte tutar."""
    return Ayarlar()
