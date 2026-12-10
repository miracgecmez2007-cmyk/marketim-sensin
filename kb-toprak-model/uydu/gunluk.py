"""Günlük uydu güncellemesi: her aktif tarla için yeni Sentinel-1 / Sentinel-2 görüntüsü var mı?

Komut:  python -m uydu.gunluk            (bütün aktif tarlalar)
        python -m uydu.gunluk --tarla 3  (tek tarla)
Windows Görev Zamanlayıcı ile her gün çalıştırmak için: araclar\\uydu_gorevi_olustur.ps1

Kurallar:
  - Bağlantı kesintisi ve istek limiti (429) artan bekleme ile yeniden denenir; denemeler biterse
    o tarla / görüntü atlanır, iş durmaz.
  - Bulutsuz görüntü bulunamaması hata değildir; bilgi olarak loglanır.
  - Bir tarladaki beklenmedik hata diğer tarlaları etkilemez. Bütün iletiler Türkçe ve logs/uydu.log'a yazılır.
"""

from __future__ import annotations

import argparse
import logging
import time
from datetime import date, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path

from sqlalchemy import select

from app.config import Ayarlar
from app.tablolar import Tarla
from uydu.islem import S1_GRD_KOLEKSIYON, S1_KOLEKSIYON, S2_KOLEKSIYON, SahneAtlandi, sentinel1_isle, sentinel2_isle
from uydu.kaynaklar.temel import BaglantiHatasi, IstekLimitiHatasi, KaynakHatasi, UyduKaynagi
from uydu.kayit import gecicileri_kaldir, kaydet, kayitli_sahneler, son_goruntu_tarihi

KAYITCI_ADI = "kbtoprak.uydu"


def kayitci_kur(log_klasoru: Path) -> logging.Logger:
    """Türkçe uydu günlüğü: logs/uydu.log (1 MB'ta döner, 5 eski dosya saklanır) + ekran."""
    kayitci = logging.getLogger(KAYITCI_ADI)
    kayitci.setLevel(logging.INFO)
    log_klasoru.mkdir(parents=True, exist_ok=True)
    dosya = str((log_klasoru / "uydu.log").resolve())
    for h in list(kayitci.handlers):  # klasör değiştiyse eski dosyaya yazmayı bırak
        if isinstance(h, RotatingFileHandler) and h.baseFilename != dosya:
            kayitci.removeHandler(h)
            h.close()
    if not any(isinstance(h, RotatingFileHandler) for h in kayitci.handlers):
        isleyici = RotatingFileHandler(dosya, maxBytes=1_000_000, backupCount=5, encoding="utf-8")
        isleyici.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S"))
        kayitci.addHandler(isleyici)
    return kayitci


def yeniden_dene(islev, ayarlar: Ayarlar, kayitci: logging.Logger, baglam: str, bekle=time.sleep):
    """Geçici hatalarda (bağlantı, 429) artan beklemeyle yeniden dener; kalıcı hatayı hemen iletir."""
    bekleme = ayarlar.uydu_ilk_bekleme_sn
    for deneme in range(1, ayarlar.uydu_deneme_sayisi + 1):
        try:
            return islev()
        except IstekLimitiHatasi as hata:
            sure = hata.bekleme_sn or bekleme
            neden = "İstek limiti aşıldı"
        except BaglantiHatasi:
            sure = bekleme
            neden = "Bağlantı sorunu"
        if deneme == ayarlar.uydu_deneme_sayisi:
            kayitci.error("%s: %s; %d deneme sonunda vazgeçildi.", baglam, neden, deneme)
            raise BaglantiHatasi(f"{baglam}: {neden.lower()}, {deneme} deneme başarısız.")
        kayitci.warning("%s: %s, %.0f sn sonra yeniden denenecek (deneme %d/%d).", baglam, neden, sure, deneme,
                        ayarlar.uydu_deneme_sayisi)
        bekle(sure)
        bekleme *= 2
    return None  # buraya ulaşılmaz


def tarla_guncelle(oturum, tarla: Tarla, kaynak: UyduKaynagi, ayarlar: Ayarlar, kayitci: logging.Logger,
                   bugun: date | None = None, bekle=time.sleep) -> dict:
    """Tek tarla için her iki uydunun yeni görüntülerini işler. Dönüş: özet sayılar."""
    bugun = bugun or date.today()
    ozet = {"tarla_id": tarla.id, "yeni_olcum": 0, "islenen_sahne": 0, "atlanan_sahne": 0, "hata": 0}
    # Sırası önemli: önce kesin radar (RTC) işlenir; sonra RTC'nin henüz gelmediği günler ham radarla (GRD) GEÇİCİ
    # olarak doldurulur. Aynı çekimin RTC'si sonradan gelince geçici ölçüm kullanımdan kalkar (silinmez).
    gecisler = [("sentinel-2", S2_KOLEKSIYON, ayarlar.uydu_bulut_max, sentinel2_isle, None, "sentinel-2"),
                ("sentinel-1", S1_KOLEKSIYON, None, sentinel1_isle, "rtc", "sentinel-1")]
    if ayarlar.uydu_s1_grd_tamamla:
        gecisler.append(("sentinel-1", S1_GRD_KOLEKSIYON, None, sentinel1_isle, "grd", "sentinel-1 ham radar (geçici)"))
    for kaynak_adi, koleksiyon, bulut_max, isle, on_isleme, etiket in gecisler:
        # GRD, kesin RTC verisinin bittiği günden başlar; RTC ve Sentinel-2 kendi son kayıtlarından devam eder
        son = son_goruntu_tarihi(oturum, tarla.id, kaynak_adi, "rtc" if on_isleme == "grd" else on_isleme)
        baslangic = (son.date() + timedelta(days=1)) if son else bugun - timedelta(days=ayarlar.uydu_ilk_gun)
        if baslangic > bugun:
            continue
        baglam = f"Tarla {tarla.id} ({tarla.ad}) / {etiket}"
        try:
            sahneler = yeniden_dene(lambda: kaynak.ara(koleksiyon, tarla.sinir_geojson, baslangic, bugun, bulut_max),
                                    ayarlar, kayitci, f"{baglam} arama", bekle)
        except KaynakHatasi as hata:
            kayitci.error("%s: görüntü araması yapılamadı: %s", baglam, hata)
            ozet["hata"] += 1
            continue
        islenmis = kayitli_sahneler(oturum, tarla.id, kaynak_adi)
        # GRD: zaten işlenmiş ya da kesin (RTC) ölçümü olan çekimler atlanır
        sahneler = [s for s in sahneler if s.kimlik not in islenmis and s.kimlik + "_rtc" not in islenmis]
        if not sahneler:
            kosul = f" (bulut oranı %{bulut_max:g}'nin altında)" if bulut_max is not None else ""
            kayitci.info("%s: %s – %s arasında uygun yeni görüntü%s bulunamadı.", baglam, baslangic, bugun, kosul)
            continue

        def oku(sahne, bant, cozunurluk):
            return yeniden_dene(lambda: kaynak.bant_oku(sahne, bant, tarla.sinir_geojson, cozunurluk),
                                ayarlar, kayitci, f"{baglam} {sahne.kimlik} {bant}", bekle)

        for sahne in sahneler:
            try:
                olcumler = isle(kaynak, sahne, tarla.sinir_geojson, ayarlar.uydu_min_gecerli_oran, oku)
            except SahneAtlandi as neden:
                kayitci.info("%s: %s", baglam, neden)
                ozet["atlanan_sahne"] += 1
                continue
            except KaynakHatasi as hata:
                kayitci.error("%s: %s görüntüsü işlenemedi: %s", baglam, sahne.kimlik, hata)
                ozet["hata"] += 1
                continue
            yazilan = kaydet(oturum, tarla.id, olcumler)
            ozet["yeni_olcum"] += yazilan
            ozet["islenen_sahne"] += 1
            kayitci.info("%s: %s (%s) işlendi, %d gösterge kaydedildi.", baglam, sahne.kimlik,
                         sahne.tarih.date().isoformat(), yazilan)
            if on_isleme == "rtc":
                kaldirilan = gecicileri_kaldir(oturum, tarla.id, sahne.kimlik)
                if kaldirilan:
                    kayitci.info("%s: aynı çekimin %d geçici (ham radar) ölçümü kesin ölçümle değiştirildi; eski kayıtlar "
                                 "silinmedi, kullanımdan kaldırıldı.", baglam, kaldirilan)
    return ozet


def gunluk_calistir(oturum_fabrikasi, kaynak: UyduKaynagi, ayarlar: Ayarlar, tarla_id: int | None = None,
                    bugun: date | None = None, bekle=time.sleep) -> dict:
    """Bütün aktif tarlaları (veya tek tarlayı) günceller. Hiçbir durumda istisna fırlatmaz."""
    kayitci = kayitci_kur(ayarlar.log_klasoru)
    kayitci.info("Günlük uydu güncellemesi başladı (sağlayıcı: %s).", kaynak.ad)
    toplam = {"tarla": 0, "yeni_olcum": 0, "islenen_sahne": 0, "atlanan_sahne": 0, "hata": 0}
    try:
        with oturum_fabrikasi() as oturum:
            sorgu = select(Tarla).where(Tarla.aktif.is_(True))
            if tarla_id is not None:
                sorgu = select(Tarla).where(Tarla.id == tarla_id)
            tarlalar = oturum.scalars(sorgu).all()
            for tarla in tarlalar:
                toplam["tarla"] += 1
                try:
                    ozet = tarla_guncelle(oturum, tarla, kaynak, ayarlar, kayitci, bugun, bekle)
                except Exception as hata:  # noqa: BLE001 – bir tarla diğerlerini durdurmasın
                    oturum.rollback()
                    kayitci.exception("Tarla %s işlenirken beklenmeyen hata: %s", tarla.id, hata)
                    toplam["hata"] += 1
                    continue
                for k in ("yeni_olcum", "islenen_sahne", "atlanan_sahne", "hata"):
                    toplam[k] += ozet[k]
    except Exception as hata:  # noqa: BLE001 – ör. veritabanına ulaşılamadı
        kayitci.exception("Günlük uydu güncellemesi tamamlanamadı: %s", hata)
        toplam["hata"] += 1
    kayitci.info("Günlük uydu güncellemesi bitti: %d tarla, %d görüntü işlendi, %d atlandı, %d yeni ölçüm, %d hata.",
                 toplam["tarla"], toplam["islenen_sahne"], toplam["atlanan_sahne"], toplam["yeni_olcum"], toplam["hata"])
    return toplam


def main() -> None:
    ap = argparse.ArgumentParser(description="Tarlalar için yeni Sentinel-1 / Sentinel-2 görüntülerini işler.")
    ap.add_argument("--tarla", type=int, default=None, help="Yalnızca bu tarla")
    arg = ap.parse_args()

    from app.config import ayarlari_al
    from app.db import motor_olustur, oturum_fabrikasi, tablolari_olustur
    from uydu.kaynaklar import kaynak_olustur

    ayarlar = ayarlari_al()
    motor = motor_olustur(ayarlar.database_url)
    tablolari_olustur(motor)
    try:
        kaynak = kaynak_olustur(ayarlar)
    except KaynakHatasi as hata:
        kayitci_kur(ayarlar.log_klasoru).error("Uydu kaynağı kurulamadı: %s", hata)
        raise SystemExit(1)
    ozet = gunluk_calistir(oturum_fabrikasi(motor), kaynak, ayarlar, arg.tarla)
    try:  # geçiş takvimi için yörünge verisini tazele (internetsiz panelde de son veri kullanılsın)
        from uydu.gecis import tle_yukle

        tle_yukle(ayarlar.uydu_tle_klasoru, internet=ayarlar.uydu_tle_internet)
    except Exception as hata:  # noqa: BLE001
        kayitci_kur(ayarlar.log_klasoru).warning("Yörünge verisi yenilenemedi: %s", hata)
    print(ozet)


if __name__ == "__main__":
    main()
