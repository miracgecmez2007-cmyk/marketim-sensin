"""Şemada kullanılan sabit değer listeleri.

Veritabanında metin olarak saklanır ve kısıtlarla (CHECK) korunur; böylece aynı kod
SQLite ve PostgreSQL'de çalışır.
"""

# Verinin kaynağı: sentetik ve test kayıtları hiçbir zaman gerçek veriyle karıştırılmaz.
#   gercek   : sahadan gelen gerçek kayıt
#   sentetik : sistemi sınamak için üretilmiş veri
#   test     : elle yapılan deneme/gösterim kaydı; eğitime ve yeniden eğitim sayacına girmez
KAYNAKLAR = ("gercek", "sentetik", "test")

# Türkiye'nin 7 coğrafi bölgesi
BOLGELER = ("Akdeniz", "Ege", "Marmara", "İç Anadolu", "Karadeniz", "Doğu Anadolu", "Güneydoğu Anadolu")
# Uzman tablolarında "bölgeden bağımsız" satır
TUM_BOLGELER = "Tümü"

# Besin ihtiyacı sınıfı. "belirsiz": model emin değil, uzmana danışılmalı
IHTIYAC_SINIFLARI = ("dusuk", "orta", "yuksek", "belirsiz")

# Kullanıcı geri bildirimi
GERI_BILDIRIM_SONUCLARI = ("ise_yaradi", "yaramadi", "emin_degilim")

# Model sürümünün yaşam döngüsü: aday → (onayla) aktif → arsiv; ya da reddedildi
MODEL_DURUMLARI = ("aday", "aktif", "arsiv", "reddedildi")

# Güvenli sınır ve doz tablolarındaki besinler (gübre etiketlerindeki gösterimle).
# Fosfor her zaman P2O5, potasyum her zaman K2O olarak yazılır (element olarak P veya K değil).
BESINLER = ("N", "P2O5", "K2O")

# Uzman tablolarındaki tek geçerli birim: dönüm başına SAF BESİN kilogramı
BIRIM = "kg/dönüm saf besin"

# Toprak iyileştirme önerisi kodları (metinleri öneri adımında yazılacak)
IYILESTIRME_KODLARI = (
    "toprak_analizini_yenile",   # analiz eski veya eksik
    "organik_madde_artir",       # organik madde düşük
    "kirec_ve_mikro_besin_bak",  # yüksek pH / kireç: demir-çinko alımı
    "kireclemeyi_degerlendir",   # düşük pH
    "tuzluluk_yonetimi",         # yüksek EC
    "sulama_duzenini_gozden_gecir",  # nem çok düşük veya çok yüksek
)


# Uydu ölçümlerinin kaynağı ve göstergeleri
UYDU_KAYNAKLARI = ("sentinel-1", "sentinel-2")
UYDU_GOSTERGELERI = ("ndvi", "ndre", "ndmi", "vv", "vh", "vh_vv")
# Sentinel-1 ön işleme: rtc = arazi düzeltmeli (kesin), grd = ham görüntüden hesaplanan (geçici)
S1_ON_ISLEME = ("rtc", "grd")


def check_ifadesi(sutun: str, degerler: tuple[str, ...]) -> str:
    """CHECK kısıtı için 'sutun IN (...)' ifadesi üretir."""
    liste = ", ".join("'" + d.replace("'", "''") + "'" for d in degerler)
    return f"{sutun} IN ({liste})"
