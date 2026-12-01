"""FastAPI uygulaması.

1. adımda yalnızca sağlık kontrolü vardır. Öneri, geri bildirim ve model
uçları sonraki adımlarda eklenecek.
"""

from fastapi import FastAPI

from app import __version__
from app.config import Ayarlar, ayarlari_al
from app.db import motor_olustur, oturum_fabrikasi, tablolari_olustur, veritabani_calisiyor_mu


def uygulama_olustur(ayarlar: Ayarlar | None = None) -> FastAPI:
    """Uygulamayı oluşturur. Testler kendi ayarlarını (ör. geçici veritabanı) verebilir."""
    ayarlar = ayarlar or ayarlari_al()

    # SQLite dosyası ve model klasörü yoksa oluşturulur
    if ayarlar.database_url.startswith("sqlite:///"):
        from pathlib import Path

        Path(ayarlar.database_url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    ayarlar.model_klasoru.mkdir(parents=True, exist_ok=True)

    motor = motor_olustur(ayarlar.database_url)
    tablolari_olustur(motor)
    uygulama = FastAPI(
        title="KB TOPRAK model servisi",
        version=__version__,
        description="Toprak analizine göre öneri veren ve geri bildirimle yeniden eğitilen model (geliştirme aşaması).",
    )
    uygulama.state.ayarlar = ayarlar
    uygulama.state.motor = motor
    uygulama.state.oturum_fabrikasi = oturum_fabrikasi(motor)

    @uygulama.get("/saglik", tags=["sistem"])
    def saglik() -> dict:
        """Servisin ve veritabanının çalışıp çalışmadığını bildirir."""
        return {
            "durum": "calisiyor",
            "surum": __version__,
            "veritabani": "baglandi" if veritabani_calisiyor_mu(motor) else "baglanamadi",
            "veritabani_turu": "sqlite" if ayarlar.database_url.startswith("sqlite") else "postgresql",
            # Henüz eğitilmiş model yok (4. adımda eklenecek)
            "aktif_model": None,
        }

    return uygulama


# uvicorn app.main:app ile çalıştırılan uygulama
app = uygulama_olustur()
