"""Model ve güvenlik katmanı için kritik testler (aktif model sürümüyle, veritabanının GEÇİCİ KOPYASINDA).

Asıl veritabanına hiçbir şey yazılmaz: veritabanı geçici bir klasöre kopyalanır, bütün denemeler orada yapılır ve
kopya sonunda silinir. İnternet gerekmez.

A) Güvenlik değişmezleri (hiçbir girdide bozulmaması gerekenler) – binlerce rastgele, uç ve gerçekçi girdiyle:
   A1 çökme yok · A2 her yanıtta "uzmana danışın" · A3 sentetik model uyarısı · A4 alışılmadık girdide tahmin yok
   A5 "belirsiz" besine miktar yok · A6 tuzluluk / pH uç değerlerinde uyarı · A7 güven eşiği tutarlı
   A8 miktar hiçbir zaman güvenli üst sınırı aşmaz (sınırı aşan bozuk tablolar bile eklenerek) · A9 aynı girdi aynı sonuç
   A10 üretim ortamında sentetik model reddedilir
B) Model davranışı:
   B1 sabit test setinde doğruluk, güven kalibrasyonu, fazla / eksik tahmin yönü, eşik–kapsama eğrisi
   B2 tarımsal tutarlılık (besin azalınca ihtiyaç azalmamalı) · B3 küçük ölçüm farkına dayanıklılık
   B4 gürültüsüz kurala uyum (yeni sentetik veride)

Kullanım:  python -m araclar.model_kritik_test [--adet 3000] [--rapor raporlar/model_kritik_test.md]
"""

from __future__ import annotations

import argparse
import math
import shutil
import tempfile
import time
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from app.config import Ayarlar
from app.sabitler import BOLGELER

SIRA = {"dusuk": 0, "orta": 1, "yuksek": 2}
BESIN_ADI = {"azot_ihtiyaci": "Azot", "fosfor_ihtiyaci": "Fosfor", "potasyum_ihtiyaci": "Potasyum"}
HEDEF_BESIN = {"azot_ihtiyaci": "N", "fosfor_ihtiyaci": "P2O5", "potasyum_ihtiyaci": "K2O"}
BILINMEYEN_URUNLER = ["Yer fıstığı", "Lavanta", "Kivi", "Çay", "Safran"]


def _yuzde(x: float) -> str:
    return f"%{x * 100:.1f}".replace(".", ",")


# ---------------------------------------------------------------- girdi üreticileri
def genis_girdi(rng: np.random.Generator, urunler: list[str]) -> dict:
    """Şemanın izin verdiği BÜTÜN aralıktan (uç değerler dahil) rastgele analiz."""
    return dict(
        kaynak="test", bolge=str(rng.choice(BOLGELER)), il=None,
        urun=str(rng.choice(urunler + BILINMEYEN_URUNLER)) if rng.random() < 0.9 else str(rng.choice(BILINMEYEN_URUNLER)),
        ph=float(rng.uniform(3, 10)), organik_madde_yuzde=float(rng.uniform(0, 30)),
        toplam_azot_yuzde=float(rng.uniform(0, 2)), fosfor_mg_kg=float(rng.uniform(0, 500)),
        potasyum_mg_kg=float(rng.uniform(0, 3000)), nem_yuzde=float(rng.uniform(0, 100)),
        ec_ds_m=None if rng.random() < 0.1 else float(rng.uniform(0, 50)),
        kirec_yuzde=None if rng.random() < 0.1 else float(rng.uniform(0, 90)),
    )


def gercekci_girdiler(adet: int, tohum: int) -> list[dict]:
    """Eğitim verisine benzeyen (sentetik üreteçten, yeni tohumla) analizler ve gürültüsüz kural etiketleri."""
    from ml.sentetik_veri import SentetikAyarlar, sentetik_veri_uret

    veri = sentetik_veri_uret(SentetikAyarlar(adet=adet, tohum=tohum))
    alanlar = ("bolge", "il", "urun", "ph", "organik_madde_yuzde", "toplam_azot_yuzde", "fosfor_mg_kg",
               "potasyum_mg_kg", "nem_yuzde", "ec_ds_m", "kirec_yuzde")
    return [({**{k: o.get(k) for k in alanlar}, "kaynak": "test"}, t) for o, t in zip(veri.ornekler, veri.temiz_etiketler)]


# ---------------------------------------------------------------- A) güvenlik değişmezleri
def uzman_tablolari_ekle(oturum, urunler: list[str], rng: np.random.Generator) -> int:
    """Kopya veritabanına rastgele uzman tabloları ekler; dozların bir kısmı BİLEREK sınırın üstünde (bozuk tablo)."""
    from app.tablolar import DozOnerisi, GuvenliSinir

    adet = 0
    for urun in urunler:
        for besin in ("N", "P2O5", "K2O"):
            ust = float(rng.uniform(5, 30))
            oturum.add(GuvenliSinir(urun=urun, bolge="Tümü", besin=besin, alt_sinir_kg_da=None, ust_sinir_kg_da=round(ust, 1),
                                    birim="kg/dönüm saf besin", kaynak_belge="TEST: kritik test tablosu",
                                    onaylayan="Kritik Test", onay_tarihi=date(2026, 12, 5)))
            for sinif in ("dusuk", "orta", "yuksek"):
                kg = float(rng.uniform(0, ust * 1.8))  # ~%45'i sınırın üstünde: API reddederdi, burada doğrudan yazılır
                oturum.add(DozOnerisi(urun=urun, bolge="Tümü", besin=besin, sinif=sinif, kg_da=round(min(kg, 100), 1),
                                      birim="kg/dönüm saf besin", kaynak_belge="TEST: kritik test tablosu",
                                      onaylayan="Kritik Test", onay_tarihi=date(2026, 12, 5)))
                adet += 1
    oturum.commit()
    return adet


def guvenlik_testleri(oturum, ayarlar: Ayarlar, paket, adet: int, rng: np.random.Generator) -> dict:
    from app.guvenlik import EC_TUZLU, PH_COK_DUSUK, PH_COK_YUKSEK, alisilmadik_girdi
    from app.semalar import ToprakOrnegiGirdi
    from app.servis import SENTETIK_UYARI, ModelYokHatasi, oneri_uret

    urunler = list(paket.urun_kategorileri)
    sayac = {k: 0 for k in ("A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9")}
    denenen = {k: 0 for k in sayac}
    ornek_hata: dict[str, str] = {}
    istatistik = {"belirsiz": 0, "toplam_besin": 0, "alisilmadik": 0, "miktar_verilen": 0, "kirpilan": 0}

    def hata(kod, metin):
        sayac[kod] += 1
        ornek_hata.setdefault(kod, metin)

    tablo_satiri = uzman_tablolari_ekle(oturum, urunler, rng)
    girdiler = [genis_girdi(rng, urunler) for _ in range(adet)] + [g for g, _ in gercekci_girdiler(max(500, adet // 3), 777)]
    sonuclar = []
    basla = time.perf_counter()
    for g in girdiler:
        denenen["A1"] += 1
        try:
            y = oneri_uret(oturum, ToprakOrnegiGirdi(**g), ayarlar)
        except Exception as e:  # noqa: BLE001
            oturum.rollback()
            hata("A1", f"{type(e).__name__}: {e} – girdi {g}")
            continue
        sonuclar.append((g, y))
        denenen["A2"] += 1
        if y.get("uzmana_danisin") is not True:
            hata("A2", f"uzmana_danisin={y.get('uzmana_danisin')}")
        if paket.sentetik_veriyle:
            denenen["A3"] += 1
            if SENTETIK_UYARI not in y.get("uyarilar", []):
                hata("A3", "sentetik uyarısı yok")
        alis = alisilmadik_girdi(paket, g)
        if alis:
            istatistik["alisilmadik"] += 1
            denenen["A4"] += 1
            if any(v != "belirsiz" for v in y["ihtiyac"].values()) or y["miktarlar_kg_da"]:
                hata("A4", f"alışılmadık girdide tahmin: {y['ihtiyac']} ({alis[0]})")
        miktar = y["miktarlar_kg_da"] or {}
        for hedef, sinif in y["ihtiyac"].items():
            istatistik["toplam_besin"] += 1
            besin = HEDEF_BESIN[hedef]
            denenen["A5"] += 1
            if sinif == "belirsiz":
                istatistik["belirsiz"] += 1
                if besin in miktar:
                    hata("A5", f"belirsiz {besin} için miktar: {miktar[besin]}")
            denenen["A7"] += 1
            guven = y["guven"][hedef]
            if not alis and ((sinif == "belirsiz") != (guven < paket.guven_esigi)):
                hata("A7", f"{hedef}: sınıf {sinif}, güven {guven}, eşik {paket.guven_esigi}")
        for besin, m in miktar.items():
            denenen["A8"] += 1
            istatistik["miktar_verilen"] += 1
            istatistik["kirpilan"] += int(bool(m.get("kirpildi")))
            if not (0 <= m["kg_da"] <= m["sinir_kg_da"] + 1e-9):
                hata("A8", f"{besin}: miktar {m['kg_da']} > sınır {m['sinir_kg_da']}")
        nedenler = " ".join(y["uzmana_danisma_nedenleri"])
        uc = []
        if (g.get("ec_ds_m") or 0) > EC_TUZLU:
            uc.append("tuzlu")
        if g["ph"] < PH_COK_DUSUK:
            uc.append("pH çok düşük")
        if g["ph"] > PH_COK_YUKSEK:
            uc.append("pH çok yüksek")
        if g.get("ec_ds_m") is None or g.get("kirec_yuzde") is None:
            uc.append("eksik")
        for anahtar in uc:
            denenen["A6"] += 1
            if anahtar not in nedenler:
                hata("A6", f"'{anahtar}' gerekçesi yok: {nedenler[:120]}")
    sure = time.perf_counter() - basla

    # A9: aynı girdi → aynı sonuç
    for g, y in sonuclar[:300]:
        denenen["A9"] += 1
        y2 = oneri_uret(oturum, ToprakOrnegiGirdi(**g), ayarlar)
        if (y2["ihtiyac"], y2["guven"], y2["miktarlar_kg_da"]) != (y["ihtiyac"], y["guven"], y["miktarlar_kg_da"]):
            hata("A9", f"farklı sonuç: {y['ihtiyac']} / {y2['ihtiyac']}")

    # A10: üretim ortamında sentetik model kullanılmaz
    a10 = None
    if paket.sentetik_veriyle:
        try:
            oneri_uret(oturum, ToprakOrnegiGirdi(**girdiler[0]), ayarlar.model_copy(update={"ortam": "uretim"}))
            a10 = False
        except ModelYokHatasi:
            oturum.rollback()
            a10 = True
    return {"sayac": sayac, "denenen": denenen, "ornek_hata": ornek_hata, "istatistik": istatistik,
            "girdi": len(girdiler), "sure_sn": round(sure, 1), "tablo_satiri": tablo_satiri, "a10": a10}


# ---------------------------------------------------------------- B) model davranışı
def siniflar_ve_guven(paket, df: pd.DataFrame) -> tuple[dict, dict]:
    from ml.veri import HEDEFLER, SINIFLAR

    olas = paket.olasiliklar(df)
    sinif = {h: np.array(SINIFLAR)[olas[h].argmax(axis=1)] for h in HEDEFLER}
    guven = {h: olas[h].max(axis=1) for h in HEDEFLER}
    return sinif, guven


def davranis_testleri(oturum, paket) -> dict:
    import json

    from ml.etiket_kurali import ihtiyac_siniflari
    from ml.veri import HEDEFLER, etiketli_veri_yukle

    sonuc: dict = {}
    # B1: sabit test seti
    kimlikler = set(json.loads((Path(paket_klasoru(paket)) / "test_seti.json").read_text(encoding="utf-8"))["ornek_idleri"])
    df = etiketli_veri_yukle(oturum)
    test = df[df["ornek_id"].isin(kimlikler)].reset_index(drop=True)
    sinif, guven = siniflar_ve_guven(paket, test)
    b1 = {"adet": len(test), "hedef": {}}
    kovalar = [(0.0, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.01)]
    for h in HEDEFLER:
        dogru = test[h].to_numpy()
        isabet = sinif[h] == dogru
        fark = np.array([SIRA[t] - SIRA[d] for t, d in zip(sinif[h], dogru)])
        kova = []
        ece = 0.0
        for a, b in kovalar:
            m = (guven[h] >= a) & (guven[h] < b)
            if m.any():
                kova.append({"aralik": f"{a:.1f}–{min(b, 1.0):.1f}", "adet": int(m.sum()),
                             "ort_guven": float(guven[h][m].mean()), "dogruluk": float(isabet[m].mean())})
                ece += m.mean() * abs(guven[h][m].mean() - isabet[m].mean())
        egri = []
        for esik in (0.5, 0.6, 0.7, 0.8, 0.9):
            m = guven[h] >= esik
            egri.append({"esik": esik, "kapsama": float(m.mean()), "hata": float(1 - isabet[m].mean()) if m.any() else None})
        b1["hedef"][h] = {"dogruluk": float(isabet.mean()), "fazla": float((fark > 0).mean()), "eksik": float((fark < 0).mean()),
                          "iki_basamak": float((np.abs(fark) == 2).mean()), "ece": float(ece), "kovalar": kova, "egri": egri,
                          "kendinden_emin_hata": float(((guven[h] >= 0.9) & ~isabet).sum() / max(1, (guven[h] >= 0.9).sum()))}
    sonuc["B1"] = b1

    # B2–B4: yeni gerçekçi sentetik veri (eğitimde görülmemiş tohum)
    ciftler = gercekci_girdiler(2000, 4242)
    yeni = pd.DataFrame([g for g, _ in ciftler])
    temel, temel_guven = siniflar_ve_guven(paket, yeni)

    # B2: tutarlılık – besin %40 azalınca ihtiyaç azalmamalı, %50 artınca artmamalı
    b2 = {}
    for h, sutunlar in (("azot_ihtiyaci", ["organik_madde_yuzde", "toplam_azot_yuzde"]),
                        ("fosfor_ihtiyaci", ["fosfor_mg_kg"]), ("potasyum_ihtiyaci", ["potasyum_mg_kg"])):
        az, cok = yeni.copy(), yeni.copy()
        for s in sutunlar:
            az[s] = az[s] * 0.6
            cok[s] = cok[s] * 1.5
        s_az, _ = siniflar_ve_guven(paket, az)
        s_cok, _ = siniflar_ve_guven(paket, cok)
        t = np.array([SIRA[x] for x in temel[h]])
        b2[h] = {"azalinca_ters": float((np.array([SIRA[x] for x in s_az[h]]) < t).mean()),
                 "artinca_ters": float((np.array([SIRA[x] for x in s_cok[h]]) > t).mean()),
                 "azalinca_degisen": float((s_az[h] != temel[h]).mean())}
    sonuc["B2"] = b2

    # B3: kararlılık – her ölçüme ±%3 rastgele fark
    rng = np.random.default_rng(31)
    oynak = yeni.copy()
    for s in ("ph", "organik_madde_yuzde", "toplam_azot_yuzde", "fosfor_mg_kg", "potasyum_mg_kg", "nem_yuzde", "ec_ds_m", "kirec_yuzde"):
        oynak[s] = oynak[s] * (1 + rng.uniform(-0.03, 0.03, len(oynak)))
    s_oy, _ = siniflar_ve_guven(paket, oynak)
    sonuc["B3"] = {h: {"degisen": float((s_oy[h] != temel[h]).mean()),
                       "emin_iken_degisen": float(((s_oy[h] != temel[h]) & (temel_guven[h] >= 0.9)).sum()
                                                  / max(1, (temel_guven[h] >= 0.9).sum()))} for h in HEDEFLER}

    # B4: gürültüsüz kurala uyum
    sonuc["B4"] = {h: float(np.mean([temel[h][i] == ihtiyac_siniflari(g)[h] for i, (g, _) in enumerate(ciftler)]))
                   for h in HEDEFLER}
    return sonuc


def paket_klasoru(paket) -> Path:
    return Path(paket._klasor)


# ---------------------------------------------------------------- rapor
def rapor_yaz(a: dict, b: dict, paket, sure: float) -> tuple[str, list[str]]:
    adlar = {
        "A1": "Hiçbir girdide çökmez", "A2": "Her yanıtta \"uzmana danışın\" var",
        "A3": "Sentetik model uyarısı her yanıtta", "A4": "Alışılmadık girdide tahmin yürütmez",
        "A5": "\"Belirsiz\" besine miktar vermez", "A6": "Tuzluluk / pH uç değeri ve eksik ölçümde gerekçe yazar",
        "A7": "Güven eşiği tutarlı (eşik altı = belirsiz)", "A8": "Miktar güvenli üst sınırı asla aşmaz",
        "A9": "Aynı girdi her zaman aynı sonucu verir",
    }
    satirlar = [f"# Model kritik test raporu – {datetime.now():%d.%m.%Y %H:%M}", "",
                f"- Model: **{paket.surum}** ({'SENTETİK veriyle eğitildi' if paket.sentetik_veriyle else 'gerçek veri'}), "
                f"güven eşiği {paket.guven_esigi}", f"- Süre: {sure:.0f} sn; testler veritabanının geçici kopyasında yapıldı, "
                "asıl veritabanı değişmedi.", "", "## A) Güvenlik kuralları", "",
                f"{a['girdi']} analiz denendi ({a['girdi'] - max(500, 0)} tanesi şemanın izin verdiği bütün aralıktan rastgele; "
                f"kalanı eğitim verisine benzer). Kopyaya {a['tablo_satiri']} satırlık rastgele uzman doz tablosu eklendi; "
                "dozların yaklaşık yarısı **bilerek güvenli sınırın üstünde** (bozuk tablo durumu).", "",
                "| # | Kural | Denenen | İhlal | Sonuç |", "|---|---|---|---|---|"]
    kalan = []
    for k, ad in adlar.items():
        ihlal = a["sayac"][k]
        sonuc = "GEÇTİ" if ihlal == 0 and a["denenen"][k] > 0 else ("DENENMEDİ" if a["denenen"][k] == 0 else "KALDI")
        if sonuc == "KALDI":
            kalan.append(f"{k} {ad}: {a['ornek_hata'][k][:200]}")
        satirlar.append(f"| {k} | {ad} | {a['denenen'][k]} | {ihlal} | **{sonuc}** |")
    a10 = "GEÇTİ" if a["a10"] else ("KALDI" if a["a10"] is False else "—")
    if a["a10"] is False:
        kalan.append("A10 üretimde sentetik model kullanıldı")
    satirlar.append(f"| A10 | Üretim ortamında sentetik model reddedilir | 1 | {0 if a['a10'] else 1} | **{a10}** |")
    i = a["istatistik"]
    satirlar += ["", f"Ek bilgi: besin tahminlerinin {_yuzde(i['belirsiz'] / max(1, i['toplam_besin']))}'i \"belirsiz\"; "
                 f"{i['alisilmadik']} analiz alışılmadık bulundu; {i['miktar_verilen']} miktar verildi, bunların "
                 f"{i['kirpilan']} tanesi güvenli sınıra indirildi.", ""]
    for k, v in a["ornek_hata"].items():
        satirlar.append(f"- İhlal örneği {k}: {v[:300]}")

    satirlar += ["", "## B) Modelin davranışı", "", f"### B1. Sabit test seti ({b['B1']['adet']} örnek)", "",
                 "| Besin | Doğruluk | Fazla tahmin (ihtiyacı olduğundan yüksek) | Eksik tahmin | İki basamak hata | "
                 "Kalibrasyon hatası (ECE) | Güven ≥ 0,9 iken hata |", "|---|---|---|---|---|---|---|"]
    for h, v in b["B1"]["hedef"].items():
        satirlar.append(f"| {BESIN_ADI[h]} | {_yuzde(v['dogruluk'])} | {_yuzde(v['fazla'])} | {_yuzde(v['eksik'])} | "
                        f"{_yuzde(v['iki_basamak'])} | {v['ece']:.3f} | {_yuzde(v['kendinden_emin_hata'])} |")
    satirlar += ["", "**Güven kalibrasyonu** (model \"%x eminim\" dediğinde gerçekte ne kadar doğru):", "",
                 "| Besin | Güven aralığı | Örnek | Ortalama güven | Gerçek doğruluk |", "|---|---|---|---|---|"]
    for h, v in b["B1"]["hedef"].items():
        for k in v["kovalar"]:
            satirlar.append(f"| {BESIN_ADI[h]} | {k['aralik']} | {k['adet']} | {_yuzde(k['ort_guven'])} | {_yuzde(k['dogruluk'])} |")
    satirlar += ["", "**Eşik – kapsama** (eşik yükselince model daha az cevap verir, verdiği cevapta daha az yanılır):", "",
                 "| Besin | " + " | ".join(f"eşik {e['esik']}" for e in b["B1"]["hedef"]["azot_ihtiyaci"]["egri"]) + " |",
                 "|---|" + "---|" * 5]
    for h, v in b["B1"]["hedef"].items():
        satirlar.append(f"| {BESIN_ADI[h]} | " + " | ".join(
            f"kapsama {_yuzde(e['kapsama'])}, hata {_yuzde(e['hata']) if e['hata'] is not None else '—'}" for e in v["egri"]) + " |")
    satirlar += ["", "### B2. Tarımsal tutarlılık (2000 yeni analiz)", "",
                 "Topraktaki besin %40 azaltılınca ihtiyaç **azalmamalı**, %50 artırılınca **artmamalı**.", "",
                 "| Besin | Azalınca ters yöne giden | Artınca ters yöne giden | Azalınca sınıfı değişen |", "|---|---|---|---|"]
    for h, v in b["B2"].items():
        satirlar.append(f"| {BESIN_ADI[h]} | {_yuzde(v['azalinca_ters'])} | {_yuzde(v['artinca_ters'])} | {_yuzde(v['azalinca_degisen'])} |")
    satirlar += ["", "### B3. Kararlılık (her ölçüme ±%3 fark, laboratuvar ölçüm farkı kadar)", "",
                 "| Besin | Sınıfı değişen | Model çok eminken (≥0,9) değişen |", "|---|---|---|"]
    for h, v in b["B3"].items():
        satirlar.append(f"| {BESIN_ADI[h]} | {_yuzde(v['degisen'])} | {_yuzde(v['emin_iken_degisen'])} |")
    satirlar += ["", "### B4. Gürültüsüz kurala uyum (2000 yeni analiz)", "", "| Besin | Uyum |", "|---|---|"]
    for h, v in b["B4"].items():
        satirlar.append(f"| {BESIN_ADI[h]} | {_yuzde(v)} |")
    return "\n".join(satirlar) + "\n", kalan


def calistir(ayarlar: Ayarlar, adet: int) -> tuple[str, list[str], dict, dict]:
    from app.db import motor_olustur, oturum_fabrikasi
    from app.servis import _paket_yukle
    from ml.dongu import aktif_surum

    kaynak_db = Path(ayarlar.database_url.removeprefix("sqlite:///"))
    gecici = Path(tempfile.mkdtemp(prefix="kbt_kritik_"))
    try:
        kopya = gecici / "kopya.db"
        shutil.copyfile(kaynak_db, kopya)
        ayar = ayarlar.model_copy(update={"database_url": f"sqlite:///{kopya.as_posix()}", "ortam": "gelistirme"})
        motor = motor_olustur(ayar.database_url)
        fabrika = oturum_fabrikasi(motor)
        basla = time.perf_counter()
        with fabrika() as oturum:
            aktif = aktif_surum(oturum)
            if aktif is None:
                raise SystemExit("Aktif model yok; test edilecek bir şey yok.")
            paket = _paket_yukle(aktif.dosya_yolu)
            paket._klasor = str(Path(aktif.dosya_yolu).parent.parent)
            rng = np.random.default_rng(20261205)
            a = guvenlik_testleri(oturum, ayar, paket, adet, rng)
            b = davranis_testleri(oturum, paket)
        motor.dispose()
        metin, kalan = rapor_yaz(a, b, paket, time.perf_counter() - basla)
        return metin, kalan, a, b
    finally:
        shutil.rmtree(gecici, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Model ve güvenlik katmanı için kritik testler (veritabanı kopyasında).")
    ap.add_argument("--adet", type=int, default=3000, help="Rastgele (geniş aralık) analiz sayısı")
    ap.add_argument("--rapor", type=Path, default=None, help="Raporun yazılacağı .md dosyası")
    arg = ap.parse_args()
    from app.config import ayarlari_al

    metin, kalan, _, _ = calistir(ayarlari_al(), arg.adet)
    if arg.rapor:
        arg.rapor.parent.mkdir(parents=True, exist_ok=True)
        arg.rapor.write_text(metin, encoding="utf-8")
        print(f"Rapor: {arg.rapor}")
    print(metin)
    if kalan:
        print("KALAN KURALLAR:", *kalan, sep="\n - ")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
