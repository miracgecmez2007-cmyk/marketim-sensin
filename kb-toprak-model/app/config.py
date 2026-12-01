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

    # "gelistirme" veya "uretim". Üretimde sentetik veriyle eğitilmiş model devreye alınamaz
    # ve eğitim yalnızca gerçek veriyle yapılır.
    ortam: str = "gelistirme"

    # Son eğitimden bu yana kaç yeni geri bildirimde otomatik yeniden eğitim başlar
    yeniden_egitim_esigi: int = 200

    # "Daha iyi" kuralı (varsayım; README > Kendini geliştirme döngüsü):
    # yeni model ortalama doğrulukta en az bu kadar önde olmalı (0,005 = 0,5 puan) …
    karsilastirma_min_artis: float = 0.005
    # … hiçbir bölgede bundan fazla gerilememeli …
    karsilastirma_max_bolge_gerileme: float = 0.02
    # … hiçbir besinde bundan fazla gerilememeli.
    karsilastirma_max_besin_gerileme: float = 0.01
    # Gerçek test setinde (gerçek, uzman etiketli, hasadı bilinen kayıtlar) bu kadar örnek olana kadar
    # HİÇBİR yeni sürüm "daha iyi" sayılmaz. 0 yalnızca geliştirme/test içindir (sentetik karşılaştırmaya düşer).
    gercek_test_min: int = 50
    # Henüz aktif model yokken ilk model, "hep en sık sınıf" yönteminden her besinde en az bu kadar iyi olmalı
    ilk_model_min_ustunluk: float = 0.10

    # "İşe yaradı" geri bildirimi alan önerilerden türetilen zayıf etiketlerin eğitim ağırlığı (uzman etiketi = 1)
    zayif_etiket_agirligi: float = 0.5

    # Yönetici uçları (uzman tabloları, model onayı / geri dönüş) için anahtar.
    # Varsayım: ayarlanmamışsa yönetici uçları TAMAMEN KAPALIDIR. En az 16 karakter olmalı.
    yonetici_anahtari: str | None = None

    @property
    def uretimde(self) -> bool:
        return self.ortam == "uretim"


@lru_cache
def ayarlari_al() -> Ayarlar:
    """Ayarları bir kez okuyup önbellekte tutar."""
    return Ayarlar()
