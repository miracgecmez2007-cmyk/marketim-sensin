"""SENTETİK veri için etiket kuralı.

UYARI: Buradaki eşikler toprak analizi yorumunda yaygın kullanılan GENEL sınıflardan
esinlenmiş, yalnızca SENTETİK veriyi etiketlemek için yazılmış varsayımlardır.
Tarımsal tavsiye değildir. Gerçek veri ve uzman onaylı tablo geldiğinde değiştirilecektir.

Sınıflar besin İHTİYACINI anlatır: toprakta besin az → ihtiyaç "yuksek".
"""

from dataclasses import dataclass

# Azot ihtiyacı fazla olan ürünler (varsayım): bu ürünlerde organik madde eşikleri 0,5 puan yukarı kayar
YUKSEK_AZOT_ISTEYEN_URUNLER = {"Mısır", "Pamuk", "Domates", "Patates", "Şeker pancarı"}

SINIF_SIRASI = ("dusuk", "orta", "yuksek")


@dataclass(frozen=True)
class Esikler:
    """Varsayılan sentetik eşikler (README > Sentetik veri bölümünde tablo halinde)."""

    # Organik madde (%) → azot ihtiyacı: OM < alt → yüksek; alt–üst → orta; > üst → düşük
    om_alt: float = 2.0
    om_ust: float = 3.5
    # Yarayışlı fosfor (mg/kg) → fosfor ihtiyacı
    p_alt: float = 8.0
    p_ust: float = 20.0
    # Değişebilir potasyum (mg/kg) → potasyum ihtiyacı
    k_alt: float = 150.0
    k_ust: float = 300.0
    # Yüksek pH ve kireçte fosfor alımı zorlaşır: fosfor ihtiyacı bir basamak artar
    p_kisit_ph: float = 8.0
    p_kisit_kirec: float = 15.0
    # Toprak iyileştirme tetikleyicileri
    om_dusuk: float = 2.0
    ph_yuksek: float = 8.0
    kirec_yuksek: float = 15.0
    ph_dusuk: float = 5.5
    ec_tuzlu: float = 4.0  # dS/m; 4 üstü yaygın olarak "tuzlu" kabul edilir
    nem_cok_dusuk: float = 8.0
    nem_cok_yuksek: float = 40.0


ESIKLER = Esikler()


def _sinif(deger: float, alt: float, ust: float) -> str:
    """Besin miktarı düşükse ihtiyaç yüksektir."""
    if deger < alt:
        return "yuksek"
    if deger <= ust:
        return "orta"
    return "dusuk"


def bir_basamak_artir(sinif: str) -> str:
    i = SINIF_SIRASI.index(sinif)
    return SINIF_SIRASI[min(i + 1, len(SINIF_SIRASI) - 1)]


def ihtiyac_siniflari(ornek: dict, e: Esikler = ESIKLER) -> dict[str, str]:
    """Gürültüsüz (kurala göre) azot, fosfor, potasyum ihtiyaç sınıfları."""
    kayma = 0.5 if ornek["urun"] in YUKSEK_AZOT_ISTEYEN_URUNLER else 0.0
    azot = _sinif(ornek["organik_madde_yuzde"], e.om_alt + kayma, e.om_ust + kayma)
    fosfor = _sinif(ornek["fosfor_mg_kg"], e.p_alt, e.p_ust)
    kirec = ornek.get("kirec_yuzde") or 0.0
    if ornek["ph"] > e.p_kisit_ph and kirec > e.p_kisit_kirec:
        fosfor = bir_basamak_artir(fosfor)
    potasyum = _sinif(ornek["potasyum_mg_kg"], e.k_alt, e.k_ust)
    return {"azot_ihtiyaci": azot, "fosfor_ihtiyaci": fosfor, "potasyum_ihtiyaci": potasyum}


def iyilestirme_kodlari(ornek: dict, e: Esikler = ESIKLER) -> list[str]:
    """Kurala göre toprak iyileştirme önerisi kodları."""
    kodlar = []
    if ornek["organik_madde_yuzde"] < e.om_dusuk:
        kodlar.append("organik_madde_artir")
    if ornek["ph"] > e.ph_yuksek or (ornek.get("kirec_yuzde") or 0) > e.kirec_yuksek:
        kodlar.append("kirec_ve_mikro_besin_bak")
    if ornek["ph"] < e.ph_dusuk:
        kodlar.append("kireclemeyi_degerlendir")
    if (ornek.get("ec_ds_m") or 0) > e.ec_tuzlu:
        kodlar.append("tuzluluk_yonetimi")
    if ornek["nem_yuzde"] < e.nem_cok_dusuk or ornek["nem_yuzde"] > e.nem_cok_yuksek:
        kodlar.append("sulama_duzenini_gozden_gecir")
    return kodlar
