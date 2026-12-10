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

    # Çiftçi / kooperatif uygulamasının kullandığı uçlar için anahtarlar (virgülle ayrılmış, her biri en az 16
    # karakter; "X-Istemci-Anahtari" başlığıyla gönderilir). Ayarlanmamışsa: geliştirmede uçlar açık,
    # ÜRETİMDE KAPALI. Her uygulamaya / kooperatife ayrı anahtar verilip gerektiğinde tek tek iptal edilebilir.
    istemci_anahtarlari: str | None = None
    # Aynı istemciden (anahtar, yoksa IP adresi) dakikada en fazla istek. 0: sınır yok (yalnızca geliştirme/test).
    istek_siniri_dakika: int = 60
    # Yerel yönetim paneline (/panel) anahtarsız girebilen adresler (virgülle). Başka adresten yalnızca
    # yönetici anahtarıyla girilir. Varsayılan: yalnızca bu bilgisayar.
    panel_izinli_adresler: str = "127.0.0.1,::1,localhost"

    # ---------- Uydu verisi ----------
    # Veri sağlayıcı: şimdilik "planetary-computer" (ileride "copernicus" eklenebilir)
    uydu_saglayici: str = "planetary-computer"
    uydu_stac_adresi: str = "https://planetarycomputer.microsoft.com/api/stac/v1"
    # İsteğe bağlı Planetary Computer abonelik anahtarı (gerekmez; yalnızca .env'de tutulur)
    pc_abonelik_anahtari: str | None = None
    # Sentinel-2: görüntü genelinde bulut oranı bu yüzdeyi aşarsa elenir
    uydu_bulut_max: float = 20.0
    # Tarla içinde geçerli (bulutsuz, gölgesiz) piksel oranı bunun altındaysa görüntü atlanır (varsayım)
    uydu_min_gecerli_oran: float = 0.5
    # Tarla için hiç kayıt yoksa geriye doğru kaç günlük görüntü aranır
    uydu_ilk_gun: int = 60
    # Bağlantı kesintisi / istek limiti: en çok deneme sayısı ve ilk bekleme (saniye, her denemede ikiye katlanır)
    uydu_deneme_sayisi: int = 4
    uydu_ilk_bekleme_sn: float = 30.0
    # Arazi düzeltmeli radar (RTC) gecikirken aradaki günleri ham radar (GRD) ile geçici olarak doldur
    uydu_s1_grd_tamamla: bool = True
    # Uydu geçiş takvimi: yörünge verisi (TLE) klasörü, günde en fazla bir kez Celestrak'tan yenilenir
    uydu_tle_klasoru: Path = PROJE_KOKU / "veri" / "tle"
    uydu_tle_internet: bool = True
    uydu_gecis_gun: int = 14
    # Türkçe günlük (log) klasörü (uydu.log, yedek.log)
    log_klasoru: Path = PROJE_KOKU / "logs"

    # ---------- Yedekleme ----------
    # Günlük yedeklerin klasörü (Git'e girmez) ve kaç gün saklanacağı. En yeni 3 yedek süreden bağımsız hep kalır.
    yedek_klasoru: Path = PROJE_KOKU / "yedekler"
    yedek_saklama_gun: int = 14

    @property
    def uretimde(self) -> bool:
        return self.ortam == "uretim"

    @property
    def istemci_anahtar_listesi(self) -> list[str]:
        """Geçerli (en az 16 karakter) istemci anahtarları; kısa olanlar yok sayılır."""
        return [a.strip() for a in (self.istemci_anahtarlari or "").split(",") if len(a.strip()) >= 16]


@lru_cache
def ayarlari_al() -> Ayarlar:
    """Ayarları bir kez okuyup önbellekte tutar."""
    return Ayarlar()
