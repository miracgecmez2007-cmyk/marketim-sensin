"""FastAPI uygulaması: KB TOPRAK model servisi.

Herkese açık: GET /saglik (servis durumu ve aktif model).

Çiftçi / kooperatif uygulaması uçları (KBT_ISTEMCI_ANAHTARLARI ayarlıysa "X-Istemci-Anahtari" başlığı gerekir;
üretimde anahtarsız kapalı; hepsinde istemci başına dakikalık istek sınırı vardır):
  POST /oneriler                        toprak analizi (+ isteğe bağlı tarla_id) → güvenlik katmanından geçmiş öneri
  GET  /oneriler/{id}                   kaydedilmiş öneri
  GET  /toprak-ornekleri/{id}           kaydedilmiş toprak analizi
  POST /geri-bildirimler                öneri işe yaradı mı? (eşik dolarsa arka planda yeniden eğitim)
  POST /hasat-sonuclari                 hasat verimi
  GET  /model/durum                     sürümler, eşik, son olaylar (yalnızca okuma)
  GET  /tarlalar, /tarlalar/{id}, /tarlalar/{id}/zaman-serisi   tarla listesi, sınır, uydu zaman serisi
  GET  /tarlalar/{id}/gecisler          önümüzdeki günlerde olası uydu geçişleri (yörünge hesabı)

Yönetici uçları ("X-Yonetici-Anahtari" başlığı gerekir; anahtar ayarlanmamışsa kapalı):
  GET/POST /guvenli-sinirlar, DELETE /guvenli-sinirlar/{id}
  GET/POST /doz-onerileri,    DELETE /doz-onerileri/{id}
  GET  /model/surumler, GET /model/surumler/{surum}/rapor, GET /model/inceleme
  POST /model/kontrol, /model/onayla, /model/geri-don, /model/reddet
  POST /tarlalar, POST /tarlalar/{id}/uydu-guncelle, PUT /toprak-ornekleri/{id}/tarla

Yerel yönetim paneli (bu bilgisayardan ya da yönetici anahtarıyla):
  GET  /panel, /panel/veri, /panel/tarla/{id}, /panel/tarla/{id}/gecisler   (yalnızca okuma)
  POST /panel/tarlalar, /panel/tarla/{id}/uydu-guncelle                    (tarla ekleme; "X-KBT-Panel: 1" başlığı)
"""

import secrets
from datetime import date
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, PlainTextResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import __version__
from app.config import Ayarlar, ayarlari_al
from app.db import motor_olustur, oturum_fabrikasi, tablolari_olustur, veritabani_calisiyor_mu
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.hatalar import UTF8JSONResponse, dogrulama_hatasi, http_hatasi
from app.semalar import (
    DozOnerisiGirdi,
    GeriBildirimGirdi,
    GuvenliSinirGirdi,
    HasatSonucuGirdi,
    KisiGirdi,
    KontrolGirdi,
    RedGirdi,
    TarlaBaglaGirdi,
    TarlaGirdi,
    ToprakOrnegiCikti,
    ToprakOrnegiGirdi,
)


def uygulama_olustur(ayarlar: Ayarlar | None = None) -> FastAPI:
    """Uygulamayı oluşturur. Testler kendi ayarlarını (ör. geçici veritabanı) verebilir."""
    ayarlar = ayarlar or ayarlari_al()

    # SQLite dosyası ve model klasörü yoksa oluşturulur
    if ayarlar.database_url.startswith("sqlite:///"):
        Path(ayarlar.database_url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    ayarlar.model_klasoru.mkdir(parents=True, exist_ok=True)

    motor = motor_olustur(ayarlar.database_url)
    tablolari_olustur(motor)
    fabrika = oturum_fabrikasi(motor)
    uygulama = FastAPI(
        title="KB TOPRAK model servisi",
        version=__version__,
        description="Toprak analizine göre öneri veren ve geri bildirimle yeniden eğitilen model (geliştirme aşaması). "
                    "Öneriler karar için tek başına kullanılmaz; ürün etiketi ve ziraat mühendisi görüşü esastır.",
        default_response_class=UTF8JSONResponse,
    )
    uygulama.state.ayarlar = ayarlar
    uygulama.state.motor = motor
    uygulama.state.oturum_fabrikasi = fabrika
    uygulama.add_exception_handler(RequestValidationError, dogrulama_hatasi)
    uygulama.add_exception_handler(StarletteHTTPException, http_hatasi)

    # ---------- Yönetici doğrulaması ----------
    def yonetici(x_yonetici_anahtari: str | None = Header(default=None)) -> None:
        anahtar = ayarlar.yonetici_anahtari
        if not anahtar or len(anahtar) < 16:
            raise HTTPException(403, "Yönetici uçları kapalı: sunucuda KBT_YONETICI_ANAHTARI (en az 16 karakter) ayarlanmamış.")
        if not x_yonetici_anahtari or not secrets.compare_digest(x_yonetici_anahtari, anahtar):
            raise HTTPException(401, "Yönetici anahtarı eksik veya hatalı (X-Yonetici-Anahtari başlığı).")

    # ---------- Çiftçi uçları: istemci anahtarı ve istek sınırı ----------
    from app.erisim import SINIRSIZ_YOLLAR, IstekSayaci, anahtar_gecerli, istemci_kimligi

    yonetici_listesi = [ayarlar.yonetici_anahtari] if ayarlar.yonetici_anahtari and len(ayarlar.yonetici_anahtari) >= 16 else []
    istemci_listesi = ayarlar.istemci_anahtar_listesi
    uygulama.state.istek_sayaci = IstekSayaci(ayarlar.istek_siniri_dakika)

    def istemci(x_istemci_anahtari: str | None = Header(default=None),
                x_yonetici_anahtari: str | None = Header(default=None)) -> None:
        if not istemci_listesi:
            if ayarlar.uretimde:
                raise HTTPException(403, "Çiftçi uçları kapalı: üretimde KBT_ISTEMCI_ANAHTARLARI (en az 16 karakter) "
                                         "ayarlanmalı.")
            return  # geliştirme: anahtar tanımlı değilse açık
        if anahtar_gecerli(x_istemci_anahtari, istemci_listesi) or anahtar_gecerli(x_yonetici_anahtari, yonetici_listesi):
            return
        raise HTTPException(401, "İstemci anahtarı eksik veya hatalı (X-Istemci-Anahtari başlığı).")

    @uygulama.middleware("http")
    async def istek_siniri(istek, sonraki):
        if istek.url.path not in SINIRSIZ_YOLLAR:
            kimlik = istemci_kimligi(istek.headers, istek.client.host if istek.client else None,
                                     istemci_listesi + yonetici_listesi)
            izin, bekle = uygulama.state.istek_sayaci.izin(kimlik)
            if not izin:
                return UTF8JSONResponse(
                    {"detail": f"Çok fazla istek: dakikada en fazla {ayarlar.istek_siniri_dakika} istek. "
                               f"{bekle} saniye sonra yeniden deneyin."},
                    status_code=429, headers={"Retry-After": str(bekle)})
        return await sonraki(istek)

    ciftci = [Depends(istemci)]

    def _dongu_hatasi(islem):
        """Döngü hatalarını anlaşılır HTTP yanıtına çevirir."""
        from ml.dongu import DonguHatasi

        with fabrika() as oturum:
            try:
                return islem(oturum)
            except DonguHatasi as hata:
                raise HTTPException(409, str(hata)) from hata
            except ValueError as hata:  # ör. eğitim için yeterli veri yok
                raise HTTPException(409, str(hata)) from hata

    # ---------- Sistem ----------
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
            "yonetici_uclari": "acik" if ayarlar.yonetici_anahtari and len(ayarlar.yonetici_anahtari) >= 16 else "kapali",
            "istemci_anahtari": ("gerekli" if istemci_listesi else
                                 "ayarlanmadı: üretimde çiftçi uçları kapalı" if ayarlar.uretimde
                                 else "gerekmiyor (geliştirme)"),
            "istek_siniri_dakika": ayarlar.istek_siniri_dakika or None,
        }

    # ---------- Öneri ----------
    @uygulama.post("/oneriler", tags=["öneri"], status_code=201, dependencies=ciftci)
    def oneri(girdi: ToprakOrnegiGirdi) -> dict:
        """Toprak analizine göre öneri: ihtiyaç sınıfları, iyileştirme önerileri, (varsa) güvenli miktarlar.

        Her öneri güvenlik katmanından geçer ve "uzmana danışın" gerekçeleriyle döner.
        """
        from app.servis import GirdiHatasi, ModelYokHatasi, oneri_uret

        with fabrika() as oturum:
            try:
                return oneri_uret(oturum, girdi, ayarlar)
            except GirdiHatasi as hata:
                raise HTTPException(status_code=422, detail=str(hata)) from hata
            except ModelYokHatasi as hata:
                raise HTTPException(status_code=503, detail=str(hata)) from hata

    @uygulama.get("/oneriler/{oneri_id}", tags=["öneri"], dependencies=ciftci)
    def oneri_getir(oneri_id: int) -> dict:
        """Kaydedilmiş bir öneriyi ve hangi model sürümünün verdiğini döndürür."""
        from app.guvenlik import IYILESTIRME_METNI
        from app.tablolar import Oneri

        with fabrika() as oturum:
            o = oturum.get(Oneri, oneri_id)
            if o is None:
                raise HTTPException(404, f"{oneri_id} numaralı öneri bulunamadı.")
            return {
                "oneri_id": o.id, "ornek_id": o.ornek_id, "kaynak": o.kaynak,
                "olusturma": o.olusturma.isoformat(timespec="seconds") if o.olusturma else None,
                "model_surumu": o.model_surumu.surum if o.model_surumu else None,
                "ihtiyac": {"azot_ihtiyaci": o.azot_ihtiyaci, "fosfor_ihtiyaci": o.fosfor_ihtiyaci,
                            "potasyum_ihtiyaci": o.potasyum_ihtiyaci},
                "iyilestirmeler": [{"kod": k, "metin": IYILESTIRME_METNI.get(k, k)} for k in (o.iyilestirmeler or [])],
                "miktarlar_kg_da": o.miktarlar_kg_da, "guven": o.guven, "uzmana_danisin": o.uzmana_danis,
                "aciklama": o.aciklama, "geri_bildirim_sayisi": len(o.geri_bildirimler),
            }

    @uygulama.get("/toprak-ornekleri/{ornek_id}", tags=["öneri"], response_model=ToprakOrnegiCikti, dependencies=ciftci)
    def ornek_getir(ornek_id: int):
        """Kaydedilmiş bir toprak analizini döndürür."""
        from app.tablolar import ToprakOrnegi

        with fabrika() as oturum:
            ornek = oturum.get(ToprakOrnegi, ornek_id)
            if ornek is None:
                raise HTTPException(404, f"{ornek_id} numaralı toprak örneği bulunamadı.")
            return ToprakOrnegiCikti.model_validate(ornek)

    @uygulama.put("/toprak-ornekleri/{ornek_id}/tarla", tags=["öneri"], dependencies=[Depends(yonetici)])
    def ornek_tarla_bagla(ornek_id: int, girdi: TarlaBaglaGirdi) -> dict:
        """Kayıtlı bir toprak analizini bir tarlaya bağlar ya da bağı kaldırır (tarla_id: null). Analiz değişmez."""
        from app.servis import GirdiHatasi, tarla_denetle
        from app.tablolar import ToprakOrnegi

        with fabrika() as oturum:
            ornek = oturum.get(ToprakOrnegi, ornek_id)
            if ornek is None:
                raise HTTPException(404, f"{ornek_id} numaralı toprak örneği bulunamadı.")
            try:
                tarla_denetle(oturum, girdi.tarla_id)
            except GirdiHatasi as hata:
                raise HTTPException(422, str(hata)) from hata
            ornek.tarla_id = girdi.tarla_id
            oturum.commit()
            ileti = (f"Toprak analizi {girdi.tarla_id} numaralı tarlaya bağlandı." if girdi.tarla_id
                     else "Toprak analizinin tarla bağı kaldırıldı.")
            return {"ornek_id": ornek_id, "tarla_id": girdi.tarla_id, "ileti": ileti}

    # ---------- Geri bildirim ve hasat ----------
    @uygulama.post("/geri-bildirimler", tags=["geri bildirim"], status_code=201, dependencies=ciftci)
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

    @uygulama.post("/hasat-sonuclari", tags=["geri bildirim"], status_code=201, dependencies=ciftci)
    def hasat(girdi: HasatSonucuGirdi) -> dict:
        """Hasat verimini kaydeder (kg/dönüm). Varsa yan yana kontrol parselinin verimi de girilir."""
        from app.servis import GirdiHatasi, hasat_ekle

        with fabrika() as oturum:
            try:
                kayit = hasat_ekle(oturum, girdi)
            except GirdiHatasi as hata:
                raise HTTPException(422, str(hata)) from hata
            return {"id": kayit.id, "ileti": "Hasat sonucu kaydedildi."}

    # ---------- Model (herkese açık, yalnızca okuma) ----------
    @uygulama.get("/model/durum", tags=["model"], dependencies=ciftci)
    def model_durum() -> dict:
        """Model sürümleri, aktif sürüm, yeniden eğitim eşiği ve son olaylar."""
        from ml.dongu import durum_ozeti

        with fabrika() as oturum:
            return durum_ozeti(oturum, ayarlar)

    # ---------- Tarlalar ve uydu verisi ----------
    uygulama.state.uydu_kaynagi = None  # testler sahte kaynak verebilir; yoksa ayardaki sağlayıcı kurulur

    def _tarla(oturum, tarla_id: int):
        from app.tablolar import Tarla

        tarla = oturum.get(Tarla, tarla_id)
        if tarla is None:
            raise HTTPException(404, f"{tarla_id} numaralı tarla bulunamadı.")
        return tarla

    @uygulama.post("/tarlalar", tags=["uydu"], status_code=201, dependencies=[Depends(yonetici)])
    def tarla_ekle(girdi: TarlaGirdi) -> dict:
        """Uydu takibi için tarla sınırı kaydeder (GeoJSON, WGS84). Günlük iş bu tarlaya da bakar."""
        from app.semalar import tarla_alani_dekar
        from app.tablolar import Tarla

        with fabrika() as oturum:
            tarla = Tarla(ad=girdi.ad, il=girdi.il, sinir_geojson=girdi.sinir_geojson,
                          alan_dekar=round(tarla_alani_dekar(girdi.sinir_geojson), 2))
            oturum.add(tarla)
            oturum.commit()
            return {"id": tarla.id, "alan_dekar": tarla.alan_dekar, "ileti": "Tarla kaydedildi."}

    @uygulama.get("/tarlalar", tags=["uydu"], dependencies=ciftci)
    def tarla_listesi() -> list[dict]:
        """Kayıtlı tarlalar (toprak analizi girerken tarla seçmek için). Sınır çizgisi için GET /tarlalar/{id}."""
        from app.tablolar import Tarla

        with fabrika() as oturum:
            return [{"id": t.id, "ad": t.ad, "il": t.il, "alan_dekar": t.alan_dekar, "aktif": t.aktif}
                    for t in oturum.scalars(select(Tarla).order_by(Tarla.id)).all()]

    @uygulama.get("/tarlalar/{tarla_id}", tags=["uydu"], dependencies=ciftci)
    def tarla_getir(tarla_id: int) -> dict:
        from sqlalchemy import func

        from app.tablolar import UyduOlcumu

        with fabrika() as oturum:
            t = _tarla(oturum, tarla_id)
            sayilar = dict(oturum.execute(select(UyduOlcumu.kaynak, func.count()).where(UyduOlcumu.tarla_id == t.id)
                                          .group_by(UyduOlcumu.kaynak)).all())
            return {"id": t.id, "ad": t.ad, "il": t.il, "alan_dekar": t.alan_dekar, "aktif": t.aktif,
                    "sinir_geojson": t.sinir_geojson, "olcum_sayisi": sayilar}

    @uygulama.get("/tarlalar/{tarla_id}/zaman-serisi", tags=["uydu"], dependencies=ciftci)
    def tarla_zaman_serisi(tarla_id: int, gosterge: str = "ndvi", baslangic: date | None = None,
                           bitis: date | None = None) -> dict:
        """Tarlanın bir göstergesi tarihe göre: ndvi, ndre, ndmi (Sentinel-2) veya vv, vh, vh_vv (Sentinel-1)."""
        from app.sabitler import UYDU_GOSTERGELERI
        from uydu.kayit import zaman_serisi

        if gosterge not in UYDU_GOSTERGELERI:
            raise HTTPException(422, f"Gösterge şunlardan biri olmalı: {', '.join(UYDU_GOSTERGELERI)}.")
        with fabrika() as oturum:
            _tarla(oturum, tarla_id)
            seri = zaman_serisi(oturum, tarla_id, gosterge, baslangic, bitis)
        return {"tarla_id": tarla_id, "gosterge": gosterge, "adet": len(seri), "seri": seri,
                "not": "Uydu göstergeleri tek başına gübre miktarı belirlemez; yalnızca izleme ve ek bilgi içindir."}

    # ---------- Uydu geçiş takvimi (yörünge hesabı; 1 saat bellekte saklanır) ----------
    uygulama.state.gecis_onbellegi = {}

    def _gecis_takvimi(tarla_id: int) -> dict:
        from datetime import datetime, timezone

        from uydu.gecis import tarla_takvimi, tle_yukle

        with fabrika() as oturum:
            tarla = _tarla(oturum, tarla_id)
            geometri, ad = tarla.sinir_geojson, tarla.ad
        anahtar = (tarla_id, datetime.now(timezone.utc).strftime("%Y%m%d%H"))
        if anahtar not in uygulama.state.gecis_onbellegi:
            tle = tle_yukle(ayarlar.uydu_tle_klasoru, internet=ayarlar.uydu_tle_internet)
            if not tle:
                raise HTTPException(503, "Uydu yörünge verisi yok: internet bağlantısı gelince günlük uydu işi ya da bu sayfa "
                                         "veriyi indirir.")
            uygulama.state.gecis_onbellegi = {anahtar: tarla_takvimi(tle, geometri, gun=ayarlar.uydu_gecis_gun)}
        return {"tarla_id": tarla_id, "tarla_adi": ad, **uygulama.state.gecis_onbellegi[anahtar]}

    @uygulama.get("/tarlalar/{tarla_id}/gecisler", tags=["uydu"], dependencies=ciftci)
    def tarla_gecisleri(tarla_id: int) -> dict:
        """Önümüzdeki günlerde tarlanın üzerinden geçecek Sentinel uyduları (olası görüntü tarihleri)."""
        return _gecis_takvimi(tarla_id)

    @uygulama.post("/tarlalar/{tarla_id}/uydu-guncelle", tags=["uydu"], dependencies=[Depends(yonetici)])
    def tarla_uydu_guncelle(tarla_id: int) -> dict:
        """Bu tarla için yeni Sentinel-1 / Sentinel-2 görüntülerini hemen işler (günlük işin elle çalıştırılması)."""
        from uydu.gunluk import gunluk_calistir
        from uydu.kaynaklar import KaynakHatasi, kaynak_olustur

        with fabrika() as oturum:
            _tarla(oturum, tarla_id)
        try:
            kaynak = uygulama.state.uydu_kaynagi or kaynak_olustur(ayarlar)
        except KaynakHatasi as hata:
            raise HTTPException(503, str(hata)) from hata
        ozet = gunluk_calistir(fabrika, kaynak, ayarlar, tarla_id=tarla_id)
        return {**ozet, "ileti": "Uydu güncellemesi tamamlandı; ayrıntılar logs/uydu.log dosyasında."}

    # ---------- Yerel yönetim paneli (yalnızca okuma) ----------
    panel_adresleri = {a.strip() for a in ayarlar.panel_izinli_adresler.split(",") if a.strip()}

    def panel_erisimi(istek: Request, x_yonetici_anahtari: str | None = Header(default=None)) -> None:
        if istek.client and istek.client.host in panel_adresleri:
            return
        if anahtar_gecerli(x_yonetici_anahtari, yonetici_listesi):
            return
        raise HTTPException(403, "Yönetim paneli yalnızca bu bilgisayardan (127.0.0.1) ya da yönetici anahtarıyla açılır.")

    def panel_yazma(x_kbt_panel: str | None = Header(default=None)) -> None:
        """Kayıt değiştiren panel istekleri özel bir başlık taşımalı: başka bir sitenin, tarayıcı üzerinden bu
        bilgisayardaki servise istek göndermesini (CSRF) engeller (özel başlık, tarayıcıda ön onay gerektirir)."""
        if x_kbt_panel != "1":
            raise HTTPException(403, "Bu işlem yalnızca yönetim panelinden yapılabilir.")

    from fastapi.staticfiles import StaticFiles

    uygulama.mount("/panel/statik", StaticFiles(directory=Path(__file__).parent / "static"), name="panel_statik")
    uygulama.state.panel_uydu_calisiyor = set()

    @uygulama.get("/", include_in_schema=False)
    def kok():
        """Ana adres yönetim paneline yönlendirir (panelin kendi erişim kuralı geçerlidir)."""
        from fastapi.responses import RedirectResponse

        return RedirectResponse("/panel")

    @uygulama.get("/panel", tags=["panel"], include_in_schema=False, dependencies=[Depends(panel_erisimi)])
    def panel_sayfasi():
        return HTMLResponse((Path(__file__).parent / "panel.html").read_text(encoding="utf-8"),
                            media_type="text/html; charset=utf-8")

    @uygulama.get("/panel/veri", tags=["panel"], dependencies=[Depends(panel_erisimi)])
    def panel_veri() -> dict:
        """Panel özeti: model, son uydu çalışması, son yedek, şema sürümü, tarlalar (yalnızca okuma)."""
        from app.panel import panel_ozeti

        with fabrika() as oturum:
            return panel_ozeti(oturum, ayarlar, motor)

    @uygulama.post("/panel/tarlalar", tags=["panel"], status_code=201,
                   dependencies=[Depends(panel_erisimi), Depends(panel_yazma)])
    def panel_tarla_ekle(girdi: TarlaGirdi) -> dict:
        """Panelde haritadan çizilen ya da yüklenen tarla sınırını kaydeder (aynı ad ikinci kez eklenmez)."""
        from araclar.tarla_ekle import tarla_ekle

        with fabrika() as oturum:
            tarla, yeni = tarla_ekle(oturum, girdi)
            if not yeni:
                raise HTTPException(409, f"“{girdi.ad}” adında bir tarla zaten kayıtlı (numara {tarla.id}); başka bir ad verin.")
            return {"id": tarla.id, "ad": tarla.ad, "alan_dekar": tarla.alan_dekar, "ileti": "Tarla kaydedildi."}

    @uygulama.post("/panel/tarla/{tarla_id}/uydu-guncelle", tags=["panel"], status_code=202,
                   dependencies=[Depends(panel_erisimi), Depends(panel_yazma)])
    def panel_uydu_guncelle(tarla_id: int, arka_plan: BackgroundTasks) -> dict:
        """Tarlanın uydu verisini arka planda getirir (son 60 gün; birkaç dakika sürebilir)."""
        from uydu.gunluk import gunluk_calistir
        from uydu.kaynaklar import KaynakHatasi, kaynak_olustur

        with fabrika() as oturum:
            _tarla(oturum, tarla_id)
        if tarla_id in uygulama.state.panel_uydu_calisiyor:
            return {"ileti": "Bu tarlanın uydu verisi zaten getiriliyor; birkaç dakika sonra sayfayı yenileyin."}
        try:
            kaynak = uygulama.state.uydu_kaynagi or kaynak_olustur(ayarlar)
        except KaynakHatasi as hata:
            raise HTTPException(503, str(hata)) from hata

        def calistir():
            uygulama.state.panel_uydu_calisiyor.add(tarla_id)
            try:
                gunluk_calistir(fabrika, kaynak, ayarlar, tarla_id=tarla_id)
            finally:
                uygulama.state.panel_uydu_calisiyor.discard(tarla_id)

        arka_plan.add_task(calistir)
        return {"ileti": "Uydu verisi arka planda getiriliyor; birkaç dakika sonra \"Yenile\"ye basın."}

    @uygulama.get("/panel/tarla/{tarla_id}/gecisler", tags=["panel"], dependencies=[Depends(panel_erisimi)])
    def panel_tarla_gecisleri(tarla_id: int) -> dict:
        """Panel için uydu geçiş takvimi (yalnızca bu bilgisayardan)."""
        return _gecis_takvimi(tarla_id)

    @uygulama.get("/panel/tarla/{tarla_id}", tags=["panel"], dependencies=[Depends(panel_erisimi)])
    def panel_tarla(tarla_id: int) -> dict:
        """Bir tarlanın bütün uydu göstergeleri (zaman serisi) ve sınırı."""
        from app.panel import tarla_serileri

        with fabrika() as oturum:
            return tarla_serileri(oturum, _tarla(oturum, tarla_id))

    # ---------- Uzman tabloları (yönetici) ----------
    def _tablo_uclari(yol: str, tablo, girdi_sinifi, etiket: str, alanlar: tuple[str, ...], denetle=None):
        @uygulama.get(f"/{yol}", tags=["uzman tabloları"], dependencies=[Depends(yonetici)], name=f"{yol}_liste")
        def liste() -> list[dict]:
            with fabrika() as oturum:
                return [{"id": k.id, **{a: getattr(k, a) for a in alanlar}} for k in oturum.scalars(select(tablo)).all()]

        @uygulama.post(f"/{yol}", tags=["uzman tabloları"], status_code=201, dependencies=[Depends(yonetici)],
                       name=f"{yol}_ekle")
        def ekle(girdi: girdi_sinifi) -> dict:  # type: ignore[valid-type]
            with fabrika() as oturum:
                if denetle:
                    denetle(oturum, girdi)
                kayit = tablo(**girdi.model_dump())
                oturum.add(kayit)
                try:
                    oturum.commit()
                except IntegrityError as hata:
                    raise HTTPException(409, f"Bu {etiket} zaten kayıtlı; değiştirmek için önce silin.") from hata
                return {"id": kayit.id, "ileti": f"{etiket.capitalize()} kaydedildi."}

        @uygulama.delete(f"/{yol}/{{kayit_id}}", tags=["uzman tabloları"], dependencies=[Depends(yonetici)],
                         name=f"{yol}_sil")
        def sil(kayit_id: int) -> dict:
            with fabrika() as oturum:
                kayit = oturum.get(tablo, kayit_id)
                if kayit is None:
                    raise HTTPException(404, f"{kayit_id} numaralı kayıt bulunamadı.")
                oturum.delete(kayit)
                oturum.commit()
                return {"ileti": f"{etiket.capitalize()} silindi."}

    from app.tablolar import DozOnerisi, GuvenliSinir

    _tablo_uclari("guvenli-sinirlar", GuvenliSinir, GuvenliSinirGirdi, "güvenli sınır",
                  ("urun", "bolge", "besin", "alt_sinir_kg_da", "ust_sinir_kg_da", "birim", "kaynak_belge", "onaylayan",
                   "onay_tarihi"))

    def _doz_sinir_denetimi(oturum, girdi) -> None:
        """Doz satırı yalnızca güvenli sınırı varsa ve üst sınırı aşmıyorsa kabul edilir (aktarma aracıyla aynı kural)."""
        from app.guvenlik import doz_sinir_denetimi

        hata, _ = doz_sinir_denetimi(oturum, girdi.urun, girdi.bolge, girdi.besin, girdi.kg_da)
        if hata:
            raise HTTPException(422, f"Kaydedilmedi: {hata}.")

    _tablo_uclari("doz-onerileri", DozOnerisi, DozOnerisiGirdi, "doz önerisi",
                  ("urun", "bolge", "besin", "sinif", "kg_da", "birim", "uygulama_zamani", "kaynak_belge", "onaylayan",
                   "onay_tarihi"), denetle=_doz_sinir_denetimi)

    # ---------- Model yönetimi (yönetici) ----------
    @uygulama.get("/model/surumler", tags=["model yönetimi"], dependencies=[Depends(yonetici)])
    def surumler() -> list[dict]:
        """Bütün sürümler, ölçüleri ve karşılaştırma kararlarıyla."""
        from app.tablolar import ModelSurumu

        with fabrika() as oturum:
            return [{
                "surum": s.surum, "durum": s.durum, "sentetik_veriyle": s.sentetik_veriyle,
                "egitim_veri_sayisi": s.egitim_veri_sayisi,
                "olusturma": s.olusturma.isoformat(timespec="seconds") if s.olusturma else None,
                "ortalama_dogruluk": (s.metrikler or {}).get("ortalama_dogruluk"),
                "bolge_ortalama_dogruluk": (s.metrikler or {}).get("bolge_ortalama_dogruluk"),
                "karar": (s.metrikler or {}).get("karar"), "onaylayan": s.onaylayan,
            } for s in oturum.scalars(select(ModelSurumu).order_by(ModelSurumu.olusturma)).all()]

    @uygulama.get("/model/surumler/{surum}/rapor", tags=["model yönetimi"], dependencies=[Depends(yonetici)],
                  response_class=PlainTextResponse)
    def rapor(surum: str) -> str:
        """Sürümün Türkçe değerlendirme raporu (Markdown)."""
        from ml.dongu import surum_bul

        def oku(oturum):
            dosya = Path(surum_bul(oturum, surum).dosya_yolu).with_name("rapor.md")
            if not dosya.exists():
                raise HTTPException(404, f"{surum} için rapor dosyası bulunamadı.")
            return dosya.read_text(encoding="utf-8")

        try:
            return _dongu_hatasi(oku)
        except HTTPException as hata:
            if hata.status_code == 409:  # sürüm yok
                raise HTTPException(404, hata.detail) from hata
            raise

    @uygulama.get("/model/inceleme", tags=["model yönetimi"], dependencies=[Depends(yonetici)])
    def inceleme() -> list[dict]:
        """"Yaramadı" geri bildirimi alan, uzmanın bakması gereken öneriler (eğitime girmezler)."""
        from ml.veri import inceleme_listesi

        with fabrika() as oturum:
            return [{**r, "tarih": r["tarih"].isoformat(timespec="seconds") if r["tarih"] else None}
                    for r in inceleme_listesi(oturum)]

    @uygulama.post("/model/kontrol", tags=["model yönetimi"], dependencies=[Depends(yonetici)])
    def kontrol(girdi: KontrolGirdi) -> dict:
        """Eşik dolduysa (veya zorla) yeni sürüm eğitir ve karşılaştırır. Devreye ALMAZ."""
        from ml.dongu import dongu_kontrol, yeni_geri_bildirim_sayisi

        def isle(oturum):
            yeni = dongu_kontrol(oturum, ayarlar, zorla=girdi.zorla)
            if yeni is None:
                return {"egitildi": False, "ileti": f"Eşik dolmadı ({yeni_geri_bildirim_sayisi(oturum)} / "
                                                    f"{ayarlar.yeniden_egitim_esigi}); eğitim yapılmadı."}
            karar = yeni.metrikler["karar"]
            return {"egitildi": True, "surum": yeni.surum, "durum": yeni.durum, "daha_iyi": karar["daha_iyi"],
                    "nedenler": karar["nedenler"], "ortalama_dogruluk": yeni.metrikler["ortalama_dogruluk"]}

        return _dongu_hatasi(isle)

    @uygulama.post("/model/onayla", tags=["model yönetimi"], dependencies=[Depends(yonetici)])
    def onayla_uc(girdi: KisiGirdi) -> dict:
        """Daha iyi bulunmuş aday sürümü devreye alır; eski aktif sürüm arşive gider."""
        from ml.dongu import onayla

        return _dongu_hatasi(lambda o: {"ileti": f"{onayla(o, girdi.surum, girdi.kisi, ayarlar).surum} devreye alındı."})

    @uygulama.post("/model/geri-don", tags=["model yönetimi"], dependencies=[Depends(yonetici)])
    def geri_don_uc(girdi: KisiGirdi) -> dict:
        """Arşivdeki bir sürümü yeniden devreye alır."""
        from ml.dongu import geri_don

        return _dongu_hatasi(lambda o: {"ileti": f"{geri_don(o, girdi.surum, girdi.kisi, ayarlar).surum} yeniden devreye alındı."})

    @uygulama.post("/model/reddet", tags=["model yönetimi"], dependencies=[Depends(yonetici)])
    def reddet_uc(girdi: RedGirdi) -> dict:
        """Onay bekleyen bir adayı reddeder."""
        from ml.dongu import reddet

        return _dongu_hatasi(lambda o: {"ileti": f"{reddet(o, girdi.surum, girdi.kisi, girdi.neden).surum} reddedildi."})

    return uygulama


# uvicorn app.main:app ile çalıştırılan uygulama
app = uygulama_olustur()
