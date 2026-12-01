"""SENTETİK başlangıç verisi üreteci (3. adım).

Üretilen her kayıt kaynak="sentetik" olarak işaretlenir. Bu veri gerçek tarlaları temsil
etmez: bölge profilleri, verim düzeyleri ve "önerinin işe yarama" olasılıkları sistemi
sınamak için yazılmış VARSAYIMLARDIR. Sentetik veriyle eğitilen model ancak buradaki
kuralları öğrenir; çiftçiye öneri vermek için kullanılmaz.

Komut satırı:
    python -m ml.sentetik_veri --adet 5000 --tohum 42 --temizle
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np

from ml.etiket_kurali import SINIF_SIRASI, ihtiyac_siniflari, iyilestirme_kodlari

ETIKETLEYEN = "sentetik_kural"
SENTETIK_NOT = "SENTETİK – gerçek ölçüm değildir, karar için kullanmayın."


@dataclass(frozen=True)
class BolgeProfili:
    """Bir bölgedeki toprak değerlerinin VARSAYIMSAL dağılımı."""

    iller: tuple[str, ...]
    urunler: dict[str, float]  # ürün → seçilme olasılığı
    ph: tuple[float, float]  # ortalama, standart sapma
    om_medyan: float  # organik madde %, log-normal medyan
    p_medyan: float  # fosfor mg/kg
    k_medyan: float  # potasyum mg/kg
    ec_medyan: float  # dS/m
    ec_yayilim: float  # log-normal sigma (büyükse tuzlu örnek olasılığı artar)
    nem: tuple[float, float]  # %, ortalama ve sapma


# Varsayım: genel bölgesel eğilimler (ör. Karadeniz asidik ve organik maddece zengin,
# Akdeniz ve Güneydoğu kireçli ve organik maddesi düşük). Uzman onaylı değildir.
BOLGE_PROFILLERI: dict[str, BolgeProfili] = {
    "Akdeniz": BolgeProfili(("Adana", "Mersin", "Hatay", "Antalya", "Osmaniye"),
                            {"Pamuk": .30, "Mısır": .25, "Buğday": .20, "Domates": .15, "Narenciye": .10},
                            (7.7, .40), 1.6, 12, 320, .60, .70, (18, 6)),
    "Ege": BolgeProfili(("İzmir", "Aydın", "Manisa", "Denizli"),
                        {"Pamuk": .25, "Zeytin": .20, "Buğday": .20, "Mısır": .20, "Domates": .15},
                        (7.4, .50), 1.8, 14, 300, .50, .60, (17, 6)),
    "Marmara": BolgeProfili(("Tekirdağ", "Edirne", "Bursa", "Balıkesir"),
                            {"Buğday": .35, "Ayçiçeği": .30, "Mısır": .20, "Domates": .15},
                            (7.0, .60), 2.2, 15, 280, .40, .50, (20, 6)),
    "İç Anadolu": BolgeProfili(("Konya", "Ankara", "Eskişehir", "Niğde"),
                               {"Buğday": .35, "Arpa": .25, "Şeker pancarı": .20, "Patates": .20},
                               (7.9, .35), 1.5, 9, 380, .70, .90, (14, 5)),
    "Karadeniz": BolgeProfili(("Samsun", "Ordu", "Trabzon", "Rize"),
                              {"Fındık": .45, "Mısır": .25, "Çay": .30},
                              (5.9, .70), 3.2, 10, 220, .30, .40, (28, 7)),
    "Doğu Anadolu": BolgeProfili(("Erzurum", "Kars", "Muş", "Van"),
                                 {"Buğday": .40, "Arpa": .30, "Şeker pancarı": .15, "Patates": .15},
                                 (7.3, .50), 2.4, 8, 300, .40, .60, (19, 6)),
    "Güneydoğu Anadolu": BolgeProfili(("Şanlıurfa", "Diyarbakır", "Mardin", "Gaziantep"),
                                      {"Pamuk": .35, "Buğday": .30, "Mısır": .20, "Mercimek": .15},
                                      (7.8, .30), 1.3, 8, 400, .80, .90, (15, 6)),
}

# Varsayım: ürünlerin SENTETİK ortalama verimi (kg/dönüm). Pamukta kütlü pamuk.
TEMEL_VERIM: dict[str, float] = {
    "Buğday": 320, "Arpa": 290, "Mısır": 1050, "Pamuk": 480, "Domates": 6500, "Patates": 3200,
    "Şeker pancarı": 6800, "Ayçiçeği": 240, "Fındık": 110, "Çay": 1300, "Narenciye": 3500,
    "Zeytin": 450, "Mercimek": 140,
}


@dataclass
class SentetikAyarlar:
    """Üretim ayarları (hepsi varsayım; README'de belgelenmiştir)."""

    adet: int = 5000
    tohum: int = 42
    etiket_gurultusu: float = 0.10  # etiketlerin ~%10'u bir basamak kaydırılır (gerçek belirsizliği taklit)
    oneri_orani: float = 0.60  # örneklerin kaçına geçmişte öneri verilmiş sayılır
    eski_oneri_hatasi: float = 0.20  # eski (kural tabanlı) önericinin her besinde yanılma olasılığı
    geri_bildirim_orani: float = 0.70  # önerilerin kaçına geri bildirim gelir
    hasat_orani: float = 0.50  # önerilerin kaçına hasat sonucu girilir
    baslangic_tarihi: date = date(2024, 1, 1)
    bitis_tarihi: date = date(2026, 11, 30)
    bolge_agirliklari: dict[str, float] = field(default_factory=lambda: {b: 1.0 for b in BOLGE_PROFILLERI})


def _lognormal(rng: np.random.Generator, medyan: float, sigma: float) -> float:
    return float(medyan * np.exp(rng.normal(0.0, sigma)))


def _kaydir(rng: np.random.Generator, sinif: str) -> str:
    """Sınıfı bir basamak aşağı veya yukarı kaydırır (sınırda kalırsa tek yöne)."""
    i = SINIF_SIRASI.index(sinif)
    adaylar = [j for j in (i - 1, i + 1) if 0 <= j < len(SINIF_SIRASI)]
    return SINIF_SIRASI[int(rng.choice(adaylar))]


def toprak_ornegi_uret(rng: np.random.Generator, bolge: str, ayar: SentetikAyarlar) -> dict:
    """Bölge profiline göre birbiriyle ilişkili toprak değerleri üretir."""
    p = BOLGE_PROFILLERI[bolge]
    urunler, olasiliklar = zip(*p.urunler.items())
    urun = str(rng.choice(urunler, p=np.array(olasiliklar) / sum(olasiliklar)))
    ph = float(np.clip(rng.normal(*p.ph), 4.0, 9.0))
    om = float(np.clip(_lognormal(rng, p.om_medyan, 0.40), 0.2, 12.0))
    # Toplam azot organik maddeyle ilişkilidir (yaklaşık OM / 17), üzerine ölçüm gürültüsü
    azot = float(np.clip(om / 17.24 * rng.normal(1.0, 0.12), 0.01, 1.5))
    # Kireç: yüksek pH'lı topraklarda çok daha olası
    kirec = float(np.clip(_lognormal(rng, 14.0 if ph > 7.3 else 2.0, 0.55 if ph > 7.3 else 0.8), 0.0, 60.0))
    fosfor = float(np.clip(_lognormal(rng, p.p_medyan, 0.60), 0.5, 200.0))
    potasyum = float(np.clip(_lognormal(rng, p.k_medyan, 0.45), 40.0, 1500.0))
    ec = float(np.clip(_lognormal(rng, p.ec_medyan, p.ec_yayilim), 0.05, 30.0))
    nem = float(np.clip(rng.normal(*p.nem), 2.0, 60.0))
    gun = int(rng.integers(0, (ayar.bitis_tarihi - ayar.baslangic_tarihi).days + 1))
    return {
        "kaynak": "sentetik", "bolge": bolge, "il": str(rng.choice(p.iller)), "urun": urun,
        "numune_tarihi": ayar.baslangic_tarihi + timedelta(days=gun),
        "ph": round(ph, 2), "organik_madde_yuzde": round(om, 2), "toplam_azot_yuzde": round(azot, 3),
        "fosfor_mg_kg": round(fosfor, 1), "potasyum_mg_kg": round(potasyum, 0), "nem_yuzde": round(nem, 1),
        "ec_ds_m": round(ec, 2), "kirec_yuzde": round(kirec, 1), "notlar": SENTETIK_NOT,
    }


@dataclass
class SentetikVeri:
    """Üretilen kayıtlar (veritabanından bağımsız, sıra numaralarıyla bağlanır)."""

    ornekler: list[dict]
    etiketler: list[dict]  # örnek sırasıyla aynı; gürültülü (eğitim hedefi)
    temiz_etiketler: list[dict]  # gürültüsüz kural çıktısı (yalnızca ölçüm/test için)
    oneriler: list[dict]  # "ornek_sira" alanıyla örneğe bağlı
    geri_bildirimler: list[dict]  # "oneri_sira" alanıyla öneriye bağlı
    hasatlar: list[dict]  # "ornek_sira" ve "oneri_sira" ile bağlı


def sentetik_veri_uret(ayar: SentetikAyarlar | None = None) -> SentetikVeri:
    """Aynı ayar ve tohumla her zaman aynı veriyi üretir."""
    ayar = ayar or SentetikAyarlar()
    rng = np.random.default_rng(ayar.tohum)
    bolgeler, agirliklar = zip(*ayar.bolge_agirliklari.items())
    agirliklar = np.array(agirliklar, dtype=float) / sum(agirliklar)

    ornekler, etiketler, temizler, oneriler, geri, hasatlar = [], [], [], [], [], []
    for sira in range(ayar.adet):
        ornek = toprak_ornegi_uret(rng, str(rng.choice(bolgeler, p=agirliklar)), ayar)
        temiz = ihtiyac_siniflari(ornek)
        gurultulu = {k: (_kaydir(rng, v) if rng.random() < ayar.etiket_gurultusu else v) for k, v in temiz.items()}
        ornekler.append(ornek)
        temizler.append(temiz)
        etiketler.append({**gurultulu, "kaynak": "sentetik", "etiketleyen": ETIKETLEYEN})

        if rng.random() >= ayar.oneri_orani:
            continue
        # Geçmişteki (varsayımsal) kural tabanlı önericinin çıktısı: her besinde %20 yanılır
        verilen = {k: (_kaydir(rng, v) if rng.random() < ayar.eski_oneri_hatasi else v) for k, v in temiz.items()}
        dogru = verilen == temiz
        oneri_sira = len(oneriler)
        oneriler.append({
            "ornek_sira": sira, "kaynak": "sentetik", **verilen,
            "iyilestirmeler": iyilestirme_kodlari(ornek), "miktarlar_kg_da": None,
            "guven": round(float(rng.uniform(0.5, 0.9)), 2), "uzmana_danis": True, "aciklama": SENTETIK_NOT,
        })
        # Varsayım: doğru öneri %75, yanlış öneri %35 olasılıkla "işe yaradı" bulunur; %10 "emin değilim"
        if rng.random() < ayar.geri_bildirim_orani:
            r = rng.random()
            sonuc = "emin_degilim" if r < 0.10 else ("ise_yaradi" if r < 0.10 + 0.9 * (0.75 if dogru else 0.35) else "yaramadi")
            geri.append({"oneri_sira": oneri_sira, "kaynak": "sentetik", "sonuc": sonuc, "notlar": SENTETIK_NOT})
        # Varsayım: uygulanan doğru öneri sentetik verimi ~%3 artırır, yanlışı ~%2 düşürür (yalnızca döngüyü sınamak için)
        if rng.random() < ayar.hasat_orani:
            temel = TEMEL_VERIM[ornek["urun"]] * _lognormal(rng, 1.0, 0.12)
            uygulandi = bool(rng.random() < 0.8)
            etki = (1.03 if dogru else 0.98) if uygulandi else 1.0
            kontrol = round(temel * _lognormal(rng, 1.0, 0.06), 1) if uygulandi and rng.random() < 0.6 else None
            hasatlar.append({
                "ornek_sira": sira, "oneri_sira": oneri_sira, "kaynak": "sentetik", "urun": ornek["urun"],
                "sezon": f"{ornek['numune_tarihi'].year} (sentetik)",
                "verim_kg_da": round(min(temel * etki * _lognormal(rng, 1.0, 0.05), 99999), 1),
                "oneri_uygulandi": uygulandi, "kontrol_verim_kg_da": kontrol,
            })
    return SentetikVeri(ornekler, etiketler, temizler, oneriler, geri, hasatlar)


def veritabanina_yaz(oturum, veri: SentetikVeri, temizle: bool = False) -> dict[str, int]:
    """Sentetik veriyi veritabanına yazar.

    temizle=True: önce yalnızca kaynak='sentetik' kayıtlar silinir; gerçek veriye dokunulmaz.
    """
    from sqlalchemy import delete

    from app.tablolar import Etiket, GeriBildirim, HasatSonucu, ModelSurumu, Oneri, ToprakOrnegi  # noqa: F401

    if temizle:
        # Örnekler silinince bağlı kayıtlar veritabanı kısıtıyla (CASCADE) silinir
        for tablo in (GeriBildirim, HasatSonucu, Oneri, Etiket, ToprakOrnegi):
            oturum.execute(delete(tablo).where(tablo.kaynak == "sentetik"))
        oturum.commit()

    ornek_nesneleri = [ToprakOrnegi(**o) for o in veri.ornekler]
    oturum.add_all(ornek_nesneleri)
    oturum.flush()  # kimlikler oluşsun
    oturum.add_all([Etiket(ornek_id=ornek_nesneleri[i].id, **e) for i, e in enumerate(veri.etiketler)])
    oneri_nesneleri = []
    for o in veri.oneriler:
        alanlar = {k: v for k, v in o.items() if k != "ornek_sira"}
        oneri_nesneleri.append(Oneri(ornek_id=ornek_nesneleri[o["ornek_sira"]].id, **alanlar))
    oturum.add_all(oneri_nesneleri)
    oturum.flush()
    oturum.add_all([
        GeriBildirim(oneri_id=oneri_nesneleri[g["oneri_sira"]].id, **{k: v for k, v in g.items() if k != "oneri_sira"})
        for g in veri.geri_bildirimler
    ])
    oturum.add_all([
        HasatSonucu(ornek_id=ornek_nesneleri[h["ornek_sira"]].id, oneri_id=oneri_nesneleri[h["oneri_sira"]].id,
                    **{k: v for k, v in h.items() if k not in ("ornek_sira", "oneri_sira")})
        for h in veri.hasatlar
    ])
    oturum.commit()
    return {"ornek": len(veri.ornekler), "etiket": len(veri.etiketler), "oneri": len(veri.oneriler),
            "geri_bildirim": len(veri.geri_bildirimler), "hasat": len(veri.hasatlar)}


def ozet(veri: SentetikVeri) -> dict:
    """Üretilen verinin kısa özeti (README ve kontrol için)."""
    import pandas as pd

    df = pd.DataFrame(veri.ornekler)
    et = pd.DataFrame(veri.etiketler)
    temiz = pd.DataFrame(veri.temiz_etiketler)
    sutunlar = ["azot_ihtiyaci", "fosfor_ihtiyaci", "potasyum_ihtiyaci"]
    return {
        "adet": len(df),
        "bolge_ortalamalari": df.groupby("bolge")[["ph", "organik_madde_yuzde", "fosfor_mg_kg", "potasyum_mg_kg", "ec_ds_m"]]
        .mean().round(2).to_dict(orient="index"),
        "sinif_dagilimi": {s: et[s].value_counts(normalize=True).round(3).to_dict() for s in sutunlar},
        "gurultu_orani": {s: round(float((et[s] != temiz[s]).mean()), 3) for s in sutunlar},
        "tuzlu_ornek_orani": round(float((df["ec_ds_m"] > 4).mean()), 3),
        "oneri": len(veri.oneriler), "geri_bildirim": len(veri.geri_bildirimler), "hasat": len(veri.hasatlar),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="SENTETİK başlangıç verisi üretir ve veritabanına yazar.")
    ap.add_argument("--adet", type=int, default=5000)
    ap.add_argument("--tohum", type=int, default=42)
    ap.add_argument("--temizle", action="store_true", help="Önce mevcut SENTETİK kayıtları siler (gerçek veriye dokunmaz)")
    arg = ap.parse_args()

    from app.config import ayarlari_al
    from app.db import motor_olustur, oturum_fabrikasi, tablolari_olustur

    ayarlar = ayarlari_al()
    motor = motor_olustur(ayarlar.database_url)
    tablolari_olustur(motor)
    veri = sentetik_veri_uret(SentetikAyarlar(adet=arg.adet, tohum=arg.tohum))
    with oturum_fabrikasi(motor)() as oturum:
        sayilar = veritabanina_yaz(oturum, veri, temizle=arg.temizle)
    print("SENTETİK veri yazıldı:", sayilar)
    import json

    print(json.dumps(ozet(veri), ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
