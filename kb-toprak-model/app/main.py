"""FastAPI uygulaması.

Uçlar (şimdilik):
  GET  /saglik              servis ve veritabanı durumu, aktif model
  POST /oneriler            toprak analizi → güvenlik katmanından geçmiş öneri
  POST /geri-bildirimler    öneri geri bildirimi; eşik dolarsa arka planda yeniden eğitim
  GET  /model/durum         sürümler, aktif sürüm, eşik durumu, son olaylar
Öneri, hasat ve model yönetimi (onay / geri dönüş) uçları 7. adımda eklenecek.
"""

from fastapi import BackgroundTasks, FastAPI, HTTPException

from app import __version__
from app.config import Ayarlar, ayarlari_al
from app.db import motor_olustur, oturum_fabrikasi, tablolari_olustur, veritabani_calisiyor_mu
from app.semalar import GeriBildirimGirdi, ToprakOrnegiGirdi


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
    fabrika = oturum_fabrikasi(motor)
    uygulama = FastAPI(
        title="KB TOPRAK model servisi",
        version=__version__,
        description="Toprak analizine göre öneri veren ve geri bildirimle yeniden eğitilen model (geliştirme aşaması).",
    )
    uygulama.state.ayarlar = ayarlar
    uygulama.state.motor = motor
    uygulama.state.oturum_fabrikasi = fabrika

    @uygulama.get("/saglik", tags=["sistem"])
    def saglik() -> dict:
        """Servisin ve veritabanının çalışıp çalışmadığını bildirir."""
        from ml.dongu import aktif_surum

        with fabrika() as oturum:
            aktif = aktif_surum(oturum)
        return {
            "durum": "calisiyor",
            "surum": __version__,
            "ortam": ayarlar.ortam,
            "veritabani": "baglandi" if veritabani_calisiyor_mu(motor) else "baglanamadi",
            "veritabani_turu": "sqlite" if ayarlar.database_url.startswith("sqlite") else "postgresql",
            "aktif_model": aktif.surum if aktif else None,
            "aktif_model_sentetik": bool(aktif.sentetik_veriyle) if aktif else None,
        }

    @uygulama.post("/oneriler", tags=["öneri"], status_code=201)
    def oneri(girdi: ToprakOrnegiGirdi) -> dict:
        """Toprak analizine göre öneri: ihtiyaç sınıfları, iyileştirme önerileri, (varsa) güvenli miktarlar.

        Her öneri güvenlik katmanından geçer ve "uzmana danışın" gerekçeleriyle döner.
        """
        from app.servis import ModelYokHatasi, oneri_uret

        with fabrika() as oturum:
            try:
                return oneri_uret(oturum, girdi, ayarlar)
            except ModelYokHatasi as hata:
                raise HTTPException(status_code=503, detail=str(hata)) from hata

    @uygulama.post("/geri-bildirimler", tags=["geri bildirim"], status_code=201)
    def geri_bildirim(girdi: GeriBildirimGirdi, arka_plan: BackgroundTasks) -> dict:
        """Bir öneri hakkında geri bildirim kaydeder.

        Yanıt hemen döner; yeniden eğitim eşiği dolduysa yeni sürüm arka planda eğitilir ve
        karşılaştırılır. Yeni sürüm kendiliğinden devreye ALINMAZ; onay gerekir.
        """
        from app.servis import GirdiHatasi, egitim_esigini_kontrol_et, geri_bildirim_ekle

        with fabrika() as oturum:
            try:
                kayit = geri_bildirim_ekle(oturum, girdi)
            except GirdiHatasi as hata:
                raise HTTPException(status_code=422, detail=str(hata)) from hata
            kayit_id = kayit.id
        arka_plan.add_task(egitim_esigini_kontrol_et, fabrika, ayarlar)
        return {"id": kayit_id, "ileti": "Geri bildirim kaydedildi. Teşekkürler."}

    @uygulama.get("/model/durum", tags=["model"])
    def model_durum() -> dict:
        """Model sürümleri, aktif sürüm, yeniden eğitim eşiği ve son olaylar."""
        from ml.dongu import durum_ozeti

        with fabrika() as oturum:
            return durum_ozeti(oturum, ayarlar)

    return uygulama


# uvicorn app.main:app ile çalıştırılan uygulama
app = uygulama_olustur()
