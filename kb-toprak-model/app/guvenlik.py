"""Güvenlik katmanı (6. adım).

Modelin ham çıktısı çiftçiye ulaşmadan önce buradan geçer:
  1. Alışılmadık girdi → ilgili sınıflar "belirsiz", uzmana danışın.
  2. Miktar yalnızca uzman onaylı iki tablo (doz_onerileri + guvenli_sinirlar) doluysa verilir
     ve HER ZAMAN güvenli üst sınıra kırpılır.
  3. "Uzmana danışın" gerekçeleri tek yerde toplanır.

Eşikler varsayımdır ve uzman onayı bekler (README > Güvenlik katmanı).
"""

from __future__ import annotations

import math

from sqlalchemy import select

from app.tablolar import DozOnerisi, GuvenliSinir

# Hedef (model çıktısı) → gübre etiketindeki besin gösterimi
HEDEF_BESIN = {"azot_ihtiyaci": "N", "fosfor_ihtiyaci": "P2O5", "potasyum_ihtiyaci": "K2O"}
BESIN_ADI = {"N": "azot (N)", "P2O5": "fosfor (P₂O₅)", "K2O": "potasyum (K₂O)"}
OZELLIK_ADI = {
    "ph": "pH", "organik_madde_yuzde": "organik madde (%)", "toplam_azot_yuzde": "toplam azot (%)",
    "fosfor_mg_kg": "fosfor (mg/kg)", "potasyum_mg_kg": "potasyum (mg/kg)", "nem_yuzde": "nem (%)",
    "ec_ds_m": "tuzluluk EC (dS/m)", "kirec_yuzde": "kireç (%)",
}

# Varsayım: her zaman uzmana yönlendiren toprak koşulları (uzman onayı bekler)
EC_TUZLU = 4.0  # dS/m; 4 üstü yaygın olarak "tuzlu" kabul edilir
PH_COK_DUSUK = 5.0
PH_COK_YUKSEK = 8.5

# Toprak iyileştirme kodlarının çiftçiye gösterilecek metni (talimat değil, değerlendirme önerisi)
IYILESTIRME_METNI = {
    "toprak_analizini_yenile": "Toprak analizini yenileyin; eksik değerleri (tuzluluk, kireç) de isteyin.",
    "organik_madde_artir": "Organik madde düşük görünüyor: ahır gübresi, yeşil gübre ve anızın toprağa kazandırılması gibi organik madde yönetimini uzmanınızla değerlendirin.",
    "kirec_ve_mikro_besin_bak": "pH veya kireç yüksek: demir ve çinko alımı zorlaşabilir; mikro besin analizini isteyin.",
    "kireclemeyi_degerlendir": "pH düşük: kireçleme gerekip gerekmediğini ve miktarını analiz sonucuna göre uzmanınızla belirleyin.",
    "tuzluluk_yonetimi": "Tuzluluk yüksek: drenaj, yıkama ve tuza dayanıklı çeşit konusunda uzman görüşü alın.",
    "sulama_duzenini_gozden_gecir": "Toprak nemi çok düşük veya çok yüksek: sulama düzenini gözden geçirin.",
}


def _sayi(x: float) -> str:
    """Türkçe ve kısa sayı: 5.64065 → '5,64', 6.0 → '6'."""
    return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def alisilmadik_girdi(paket, girdi: dict) -> list[str]:
    """Modelin eğitimde görmediği girdileri bulur; her biri bir gerekçe metnidir."""
    nedenler = []
    if girdi["urun"] not in paket.urun_kategorileri:
        nedenler.append(f"“{girdi['urun']}” ürünü modelin eğitim verisinde yok.")
    elif paket.gorulen_bolge_urun is not None and (girdi["bolge"], girdi["urun"]) not in {tuple(x) for x in paket.gorulen_bolge_urun}:
        nedenler.append(f"{girdi['bolge']} bölgesinde {girdi['urun']} için eğitimde yeterli örnek yok.")
    araliklar = getattr(paket, "ozellik_araliklari", None)
    if araliklar is None:
        nedenler.append("Bu model sürümünde eğitim aralığı bilgisi yok; girdinin olağan olup olmadığı denetlenemedi.")
    else:
        for ad, (alt, ust) in araliklar.items():
            deger = girdi.get(ad)
            if deger is None:
                continue
            if deger < alt or deger > ust:
                nedenler.append(f"{OZELLIK_ADI.get(ad, ad)} değeri ({_sayi(deger)}) eğitimde görülen aralığın "
                                f"({_sayi(alt)} – {_sayi(ust)}) dışında.")
    return nedenler


def toprak_uyarilari(girdi: dict) -> list[str]:
    """Model ne derse desin uzmana yönlendiren toprak koşulları."""
    nedenler = []
    if (girdi.get("ec_ds_m") or 0) > EC_TUZLU:
        nedenler.append(f"Toprak tuzlu görünüyor (EC {_sayi(girdi['ec_ds_m'])} dS/m > {_sayi(EC_TUZLU)}).")
    if girdi["ph"] < PH_COK_DUSUK:
        nedenler.append(f"pH çok düşük ({_sayi(girdi['ph'])} < {_sayi(PH_COK_DUSUK)}).")
    if girdi["ph"] > PH_COK_YUKSEK:
        nedenler.append(f"pH çok yüksek ({_sayi(girdi['ph'])} > {_sayi(PH_COK_YUKSEK)}).")
    if girdi.get("ec_ds_m") is None or girdi.get("kirec_yuzde") is None:
        nedenler.append("Tuzluluk (EC) veya kireç ölçümü eksik.")
    return nedenler


def guvenli_miktar(onerilen: float | None, sinir: float | None) -> tuple[float | None, bool]:
    """Son kapı: miktar asla güvenli sınırı aşamaz.

    Sınır yoksa veya değerler geçersizse miktar VERİLMEZ (None). Dönüş: (miktar, kırpıldı_mı).
    """
    if onerilen is None or sinir is None:
        return None, False
    if not (math.isfinite(onerilen) and math.isfinite(sinir)) or onerilen < 0 or sinir <= 0:
        return None, False
    if onerilen > sinir:
        return float(sinir), True
    return float(onerilen), False


def guvenli_siniri_bul(oturum, urun: str, bolge: str | None, besin: str):
    """Önce ilgili bölgenin satırı, yoksa bölgeden bağımsız ("Tümü") satır."""
    from app.sabitler import TUM_BOLGELER

    adaylar = oturum.scalars(select(GuvenliSinir).where(
        GuvenliSinir.urun == urun, GuvenliSinir.besin == besin,
        GuvenliSinir.bolge.in_([b for b in (bolge, TUM_BOLGELER) if b]))).all()
    return next((s for s in adaylar if s.bolge == bolge), None) or next((s for s in adaylar if s.bolge == TUM_BOLGELER), None)


def doz_sinir_denetimi(oturum, urun: str, bolge: str, besin: str, kg_da: float) -> tuple[str | None, str | None]:
    """Bir doz satırının güvenli sınırla uyumu. Dönüş: (hata, uyarı).

    - Bölgeye özel doz: o bölgenin sınırı, yoksa "Tümü" sınırı geçerlidir; hiç sınır yoksa hata.
    - "Tümü" dozu sınırı olan HER bölgede kullanılabileceği için o ürün + besindeki EN DÜŞÜK üst sınırı aşamaz.
    - Alt sınırın altında kalması hata değil, uyarıdır.
    """
    from app.sabitler import TUM_BOLGELER

    if bolge == TUM_BOLGELER:
        sinirlar = oturum.scalars(select(GuvenliSinir).where(GuvenliSinir.urun == urun, GuvenliSinir.besin == besin)).all()
    else:
        s = guvenli_siniri_bul(oturum, urun, bolge, besin)
        sinirlar = [s] if s else []
    if not sinirlar:
        return f"{urun} / {bolge} / {besin} için güvenli sınır yok; önce güvenli sınır tablosunu doldurun.", None
    en_dusuk = min(sinirlar, key=lambda s: s.ust_sinir_kg_da)
    if kg_da > en_dusuk.ust_sinir_kg_da:
        return (f"önerilen miktar ({_sayi(kg_da)}) güvenli üst sınırı ({_sayi(en_dusuk.ust_sinir_kg_da)}, "
                f"bölge: {en_dusuk.bolge}) aşıyor"), None
    altlar = [s for s in sinirlar if s.alt_sinir_kg_da is not None and kg_da < s.alt_sinir_kg_da]
    if altlar:
        return None, f"önerilen miktar ({_sayi(kg_da)}) alt sınırın ({_sayi(altlar[0].alt_sinir_kg_da)}, bölge: {altlar[0].bolge}) altında"
    return None, None


def doz_bul(oturum, urun: str, bolge: str | None, besin: str, sinif: str):
    """Önce ilgili bölgenin doz satırı, yoksa bölgeden bağımsız ("Tümü") satır."""
    from app.sabitler import TUM_BOLGELER

    adaylar = oturum.scalars(select(DozOnerisi).where(
        DozOnerisi.urun == urun, DozOnerisi.besin == besin, DozOnerisi.sinif == sinif,
        DozOnerisi.bolge.in_([b for b in (bolge, TUM_BOLGELER) if b]))).all()
    return next((d for d in adaylar if d.bolge == bolge), None) or next((d for d in adaylar if d.bolge == TUM_BOLGELER), None)


def miktarlari_hesapla(oturum, urun: str, siniflar: dict[str, str], bolge: str | None = None) -> tuple[dict | None, list[str]]:
    """Uzman tablolarına göre miktarlar. Dönüş: ({besin: {...}} veya None, açıklamalar)."""
    aciklamalar = []
    sonuc = {}
    for hedef, sinif in siniflar.items():
        besin = HEDEF_BESIN[hedef]
        if sinif == "belirsiz":
            aciklamalar.append(f"{BESIN_ADI[besin]}: ihtiyaç belirsiz olduğu için miktar verilmedi.")
            continue
        doz = doz_bul(oturum, urun, bolge, besin, sinif)
        sinir = guvenli_siniri_bul(oturum, urun, bolge, besin)
        if doz is None or sinir is None:
            eksik = " ve ".join(x for x, yok in (("doz tablosu", doz is None), ("güvenli sınır", sinir is None)) if yok)
            aciklamalar.append(f"{BESIN_ADI[besin]}: {urun} için uzman onaylı {eksik} yok; miktar verilmedi.")
            continue
        miktar, kirpildi = guvenli_miktar(doz.kg_da, sinir.ust_sinir_kg_da)
        if miktar is None:
            aciklamalar.append(f"{BESIN_ADI[besin]}: tablo değerleri geçersiz; miktar verilmedi.")
            continue
        sonuc[besin] = {"kg_da": round(miktar, 2), "sinir_kg_da": sinir.ust_sinir_kg_da,
                        "alt_sinir_kg_da": sinir.alt_sinir_kg_da, "sinir_bolgesi": sinir.bolge, "kirpildi": kirpildi,
                        "birim": "kg/dönüm saf besin", "doz_bolgesi": doz.bolge, "uygulama_zamani": doz.uygulama_zamani,
                        "kaynak": doz.kaynak_belge, "onaylayan": doz.onaylayan}
        # Alt sınır yalnızca kontrol içindir: miktar yükseltilmez, uzmana not düşülür
        if sinir.alt_sinir_kg_da is not None and miktar < sinir.alt_sinir_kg_da:
            aciklamalar.append(f"{BESIN_ADI[besin]}: doz tablosundaki miktar ({_sayi(miktar)}) uzman alt sınırının "
                               f"({_sayi(sinir.alt_sinir_kg_da)}) altında; uzman tablosunu kontrol edin.")
        if kirpildi:
            aciklamalar.append(f"{BESIN_ADI[besin]}: tablodaki miktar ({_sayi(doz.kg_da)}) güvenli sınırı aştığı için "
                               f"{_sayi(sinir.ust_sinir_kg_da)} kg/dönüme indirildi.")
    return (sonuc or None), aciklamalar
