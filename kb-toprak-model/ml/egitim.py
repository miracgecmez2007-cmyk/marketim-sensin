"""Model eğitimi, değerlendirme ve sürüm kaydı (4. adım).

Her besin (azot, fosfor, potasyum) için ayrı bir LightGBM sınıflandırıcı eğitilir.
Değerlendirme hep SABİT test setiyle yapılır. Yeni sürüm "aday" olarak kaydedilir;
devreye alma insan onayı ister (5. adım).

Komut satırı:
    python -m ml.egitim                 # sentetik veriyle yeni aday sürüm eğitir
    python -m ml.egitim --esik 0.6      # "belirsiz" güven eşiği
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score

from ml.etiket_kurali import ihtiyac_siniflari
from ml.veri import HEDEFLER, SAYISAL_OZELLIKLER, SINIFLAR, etiketli_veri_yukle, ozellik_tablosu, sabit_test_seti

# Bir bölge–ürün eşleşmesinin "görülmüş" sayılması için eğitimdeki en az örnek sayısı (varsayım)
GORULEN_ESLESME_MIN = 10

# Varsayım: en olası sınıfın olasılığı bu değerin altındaysa model "belirsiz" der ve uzmana yönlendirir
VARSAYILAN_GUVEN_ESIGI = 0.60

# LightGBM ayarları: gürültülü etiketi ezberlememesi için sade tutuldu (az yaprak, yaprakta en az 40 örnek).
# Deneme (4. adım): daha büyük model ve olasılık kalibrasyonu (sigmoid / isotonic) doğruluğu artırmadı.
MODEL_AYARLARI = dict(n_estimators=200, learning_rate=0.05, num_leaves=15, min_child_samples=40, reg_lambda=1.0,
                      subsample=0.9, subsample_freq=1, colsample_bytree=0.9, random_state=42, verbose=-1)


@dataclass
class ModelPaketi:
    """Diske kaydedilen her şey: modeller ve onları kullanmak için gereken bilgiler."""

    surum: str
    modeller: dict[str, LGBMClassifier]
    urun_kategorileri: list[str]
    guven_esigi: float
    sentetik_veriyle: bool
    egitim_tarihi: str
    egitim_veri_sayisi: int
    zayif_etiket_sayisi: int = 0
    # Güvenlik katmanı için (6. adım): eğitimde görülen değer aralıkları (%0,5–%99,5 dilim) ve
    # en az GORULEN_ESLESME_MIN örnekle görülen bölge–ürün eşleşmeleri. Eski paketlerde None olabilir.
    ozellik_araliklari: dict[str, tuple[float, float]] | None = None
    gorulen_bolge_urun: list[tuple[str, str]] | None = None

    def olasiliklar(self, df: pd.DataFrame) -> dict[str, np.ndarray]:
        """Her hedef için (satır × [dusuk, orta, yuksek]) olasılık matrisi."""
        x = ozellik_tablosu(df, self.urun_kategorileri)
        sonuc = {}
        for hedef, model in self.modeller.items():
            p = model.predict_proba(x)
            # Sınıf sırasını sabitle (eğitimde bir sınıf hiç görülmediyse 0 sütunu eklenir)
            tam = np.zeros((len(x), len(SINIFLAR)))
            for j, sinif in enumerate(model.classes_):
                tam[:, SINIFLAR.index(sinif)] = p[:, j]
            sonuc[hedef] = tam
        return sonuc

    def tahmin(self, df: pd.DataFrame) -> dict[str, list[str]]:
        """Sınıf tahmini; güven eşiğin altındaysa 'belirsiz'."""
        cikti = {}
        for hedef, p in self.olasiliklar(df).items():
            en_iyi = p.argmax(axis=1)
            cikti[hedef] = [SINIFLAR[i] if p[k, i] >= self.guven_esigi else "belirsiz" for k, i in enumerate(en_iyi)]
        return cikti


def egit(egitim_df: pd.DataFrame, surum: str, guven_esigi: float = VARSAYILAN_GUVEN_ESIGI) -> ModelPaketi:
    """Üç besin için modelleri eğitir."""
    urunler = sorted(egitim_df["urun"].dropna().unique().tolist())
    x = ozellik_tablosu(egitim_df, urunler)
    modeller = {}
    for hedef in HEDEFLER:
        model = LGBMClassifier(**MODEL_AYARLARI)
        # Zayıf (geri bildirimden türetilen) etiketler daha düşük ağırlıkla öğrenilir
        agirlik = egitim_df["agirlik"].to_numpy() if "agirlik" in egitim_df.columns else None
        model.fit(x, egitim_df[hedef], sample_weight=agirlik)
        modeller[hedef] = model
    # Eğitimde görülen aralıklar: bunların dışındaki girdiye model güvenle cevap veremez
    araliklar = {}
    for s in SAYISAL_OZELLIKLER:
        deger = pd.to_numeric(egitim_df[s], errors="coerce").dropna()
        if len(deger):
            araliklar[s] = (float(deger.quantile(0.005)), float(deger.quantile(0.995)))
    sayim = egitim_df.groupby(["bolge", "urun"]).size()
    eslesmeler = sorted((str(b), str(u)) for (b, u), n in sayim.items() if n >= GORULEN_ESLESME_MIN)
    return ModelPaketi(
        surum=surum, modeller=modeller, urun_kategorileri=urunler, guven_esigi=guven_esigi,
        sentetik_veriyle=bool((egitim_df["kaynak"] == "sentetik").any()),
        egitim_tarihi=datetime.now(timezone.utc).isoformat(timespec="seconds"), egitim_veri_sayisi=len(egitim_df),
        ozellik_araliklari=araliklar, gorulen_bolge_urun=eslesmeler,
    )


def _hedef_olcumleri(dogru: pd.Series, tahmin: np.ndarray) -> dict:
    return {
        "dogruluk": round(float(accuracy_score(dogru, tahmin)), 4),
        "hata_orani": round(1 - float(accuracy_score(dogru, tahmin)), 4),
        "makro_f1": round(float(f1_score(dogru, tahmin, labels=SINIFLAR, average="macro", zero_division=0)), 4),
    }


def degerlendir(paket: ModelPaketi, test_df: pd.DataFrame) -> dict:
    """Sabit test setinde ölçümler: genel, sınıf bazında, bölge bazında, 'belirsiz' eşiğiyle kapsama."""
    olas = paket.olasiliklar(test_df)
    sonuc: dict = {"test_adedi": len(test_df), "guven_esigi": paket.guven_esigi, "hedefler": {}}
    for hedef in HEDEFLER:
        p = olas[hedef]
        tahmin = np.array(SINIFLAR)[p.argmax(axis=1)]
        dogru = test_df[hedef].to_numpy()
        guvenli = p.max(axis=1) >= paket.guven_esigi
        olc = _hedef_olcumleri(test_df[hedef], tahmin)
        olc["karisiklik"] = {
            "siniflar": SINIFLAR,
            "matris": confusion_matrix(dogru, tahmin, labels=SINIFLAR).tolist(),  # satır: doğru, sütun: tahmin
        }
        olc["bolge_dogrulugu"] = {
            b: round(float((g[hedef].to_numpy() == tahmin[g.index.to_numpy()]).mean()), 4)
            for b, g in test_df.reset_index(drop=True).groupby("bolge")
        }
        olc["kapsama"] = round(float(guvenli.mean()), 4)  # modelin cevap verdiği oran
        olc["kapsanan_dogruluk"] = round(float((tahmin[guvenli] == dogru[guvenli]).mean()), 4) if guvenli.any() else None
        sonuc["hedefler"][hedef] = olc
    # Özet: üç besinin ortalaması
    sonuc["ortalama_dogruluk"] = round(float(np.mean([v["dogruluk"] for v in sonuc["hedefler"].values()])), 4)
    sonuc["ortalama_makro_f1"] = round(float(np.mean([v["makro_f1"] for v in sonuc["hedefler"].values()])), 4)
    sonuc["bolge_ortalama_dogruluk"] = {
        b: round(float(np.mean([v["bolge_dogrulugu"].get(b, np.nan) for v in sonuc["hedefler"].values()])), 4)
        for b in sorted(test_df["bolge"].unique())
    }
    return sonuc


def test_seti_olc(paket: ModelPaketi, egitim_df: pd.DataFrame, test_df: pd.DataFrame) -> dict:
    """Bir test setindeki ölçüler + basit yöntemlerle karşılaştırma; set boşsa yalnızca {'test_adedi': 0}."""
    if test_df is None or test_df.empty:
        return {"test_adedi": 0}
    test_df = test_df.reset_index(drop=True)
    return {**degerlendir(paket, test_df), "karsilastirma": karsilastirma_yontemleri(egitim_df, test_df)}


def karsilastirma_yontemleri(egitim_df: pd.DataFrame, test_df: pd.DataFrame) -> dict:
    """Modelin anlamlı olup olmadığını görmek için iki basit yöntem.

    - en_sik_sinif: her zaman eğitimde en sık görülen sınıfı söyler
    - etiket_kurali: sentetik veriyi üreten kuralın kendisi (gürültü yüzünden ~%90 tavanı gösterir)
    """
    kural = [ihtiyac_siniflari(r) for r in test_df.to_dict(orient="records")]
    sonuc = {}
    for hedef in HEDEFLER:
        en_sik = egitim_df[hedef].mode()[0]
        sonuc[hedef] = {
            "en_sik_sinif": round(float((test_df[hedef] == en_sik).mean()), 4),
            "etiket_kurali": round(float(np.mean([k[hedef] == d for k, d in zip(kural, test_df[hedef])])), 4),
        }
    return sonuc


def _y(x: float | None) -> str:
    """Türkçe yüzde biçimi: 0.913 → %91,3"""
    return "-" if x is None else "%" + f"{x * 100:.1f}".replace(".", ",")


ADLAR = {"azot_ihtiyaci": "Azot", "fosfor_ihtiyaci": "Fosfor", "potasyum_ihtiyaci": "Potasyum"}


def _gercek_bolumu(gercek: dict, gercek_min: int) -> list[str]:
    """Rapordaki 'Gerçek test seti' bölümü."""
    n = gercek.get("test_adedi", 0)
    satirlar = ["", "## Gerçek test seti", "",
                "Yalnızca **gerçek**, uzman etiketli ve **hasat sonucu bilinen** kayıtlar girer; bu kayıtlar eğitime hiç girmez."]
    if n < gercek_min:
        satirlar += ["", f"> **Gerçek test setinde {n} örnek var; en az {gercek_min} gerekir.** Bu sayıya ulaşılana kadar",
                     "> hiçbir yeni sürüm “daha iyi” sayılmaz ve otomatik karşılaştırma devreye alma önermez."]
    if n == 0:
        return satirlar
    satirlar += ["", "| Besin | Doğruluk | Hata oranı | Makro F1 | En sık sınıf |", "|---|---|---|---|---|"]
    for h in HEDEFLER:
        v, k = gercek["hedefler"][h], gercek["karsilastirma"][h]
        satirlar.append(f"| {ADLAR[h]} | {_y(v['dogruluk'])} | {_y(v['hata_orani'])} | {v['makro_f1']:.3f} | {_y(k['en_sik_sinif'])} |")
    satirlar += ["", f"Ortalama doğruluk (gerçek): **{_y(gercek['ortalama_dogruluk'])}** – {n} örnek"]
    return satirlar


def _rapor_metni(paket: ModelPaketi, olc: dict, kiyas: dict, gercek_min: int = 50) -> str:
    """Türkçe değerlendirme raporu (Markdown): sentetik test seti ve gerçek test seti ayrı ayrı."""
    adlar = ADLAR
    gercek = olc.get("gercek_test", {"test_adedi": 0})
    satirlar = [
        f"# Model {paket.surum} – değerlendirme raporu", "",
        f"- Eğitim tarihi: {paket.egitim_tarihi} (UTC)",
        f"- Eğitim verisi: {paket.egitim_veri_sayisi} örnek",
        f"- Sentetik test seti: {olc['test_adedi']} örnek · Gerçek test seti: {gercek.get('test_adedi', 0)} örnek",
        f"- Güven eşiği: {paket.guven_esigi} (altında 'belirsiz – uzmana danışın')",
    ]
    if paket.sentetik_veriyle:
        satirlar += ["", "> **SENTETİK veriyle eğitildi.** Bu ölçüler modelin sentetik kuralı ne kadar öğrendiğini",
                     "> gösterir; gerçek tarlada işe yaradığını göstermez. Çiftçiye öneri için kullanılmaz."]
    satirlar += _gercek_bolumu(gercek, gercek_min)
    if not olc.get("test_adedi"):
        return "\n".join(satirlar + ["", "## Sentetik test seti", "", "Sentetik test seti boş."]) + "\n"
    satirlar += ["", "## Sentetik test seti", "",
                 "| Besin | Doğruluk | Hata oranı | Makro F1 | Kapsama | Kapsananlarda doğruluk | En sık sınıf | Etiket kuralı |",
                 "|---|---|---|---|---|---|---|---|"]
    for h in HEDEFLER:
        v, k = olc["hedefler"][h], kiyas[h]
        satirlar.append(f"| {adlar[h]} | {_y(v['dogruluk'])} | {_y(v['hata_orani'])} | {v['makro_f1']:.3f} | {_y(v['kapsama'])} | "
                        f"{_y(v['kapsanan_dogruluk'])} | {_y(k['en_sik_sinif'])} | {_y(k['etiket_kurali'])} |")
    satirlar += ["", f"Ortalama doğruluk (sentetik): **{_y(olc['ortalama_dogruluk'])}**, ortalama makro F1: **{olc['ortalama_makro_f1']:.3f}**", "",
                 "## Bölge bazında doğruluk (sentetik test seti, üç besinin ortalaması)", "", "| Bölge | Doğruluk |", "|---|---|"]
    satirlar += [f"| {b} | {_y(d)} |" for b, d in olc["bolge_ortalama_dogruluk"].items()]
    satirlar += ["", "## Karışıklık tabloları (sentetik test seti; satır: doğru sınıf, sütun: tahmin)", ""]
    for h in HEDEFLER:
        m = olc["hedefler"][h]["karisiklik"]["matris"]
        satirlar += [f"**{adlar[h]}**", "", "| | düşük | orta | yüksek |", "|---|---|---|---|"]
        satirlar += [f"| {s} | {r[0]} | {r[1]} | {r[2]} |" for s, r in zip(("düşük", "orta", "yüksek"), m)]
        satirlar.append("")
    satirlar += ["## Okuma notları", "",
                 "- **Kapsama:** modelin 'belirsiz' demeden cevap verdiği örneklerin oranı.",
                 "- **Etiket kuralı** sütunu sentetik veriyi üreten kuralın kendi başarısıdır; etiketlerin ~%10'u bilerek",
                 "  bozulduğu için ~%90 bir tavandır. Model bunun üzerine çıkamaz, yaklaşması beklenir.",
                 "- **En sık sınıf** sütunu hiçbir şey öğrenmeyen bir yöntemin başarısıdır; model bunun belirgin üzerinde olmalıdır."]
    return "\n".join(satirlar) + "\n"


def surum_kaydet(oturum, paket: ModelPaketi, olc: dict, kiyas: dict, klasor: Path, gercek_min: int = 50) -> Path:
    """Modeli diske ve sürüm tablosuna 'aday' olarak yazar."""
    from app.tablolar import ModelSurumu

    hedef_klasor = klasor / paket.surum
    hedef_klasor.mkdir(parents=True, exist_ok=False)  # aynı sürüm adı ezilmez
    dosya = hedef_klasor / "model.joblib"
    joblib.dump(paket, dosya)
    metrikler = {**olc, "karsilastirma": kiyas}
    (hedef_klasor / "metrikler.json").write_text(json.dumps(metrikler, ensure_ascii=False, indent=1), encoding="utf-8")
    (hedef_klasor / "rapor.md").write_text(_rapor_metni(paket, olc, kiyas, gercek_min), encoding="utf-8")
    oturum.add(ModelSurumu(
        surum=paket.surum, durum="aday", sentetik_veriyle=paket.sentetik_veriyle,
        egitim_veri_sayisi=paket.egitim_veri_sayisi, metrikler=metrikler, dosya_yolu=str(dosya),
        aciklama="SENTETİK veriyle eğitildi; çiftçiye öneri için kullanılmaz." if paket.sentetik_veriyle else None,
    ))
    oturum.commit()
    return dosya


def sonraki_surum_adi(oturum) -> str:
    """v1, v2, ... sırasıyla."""
    from sqlalchemy import select

    from app.tablolar import ModelSurumu

    adlar = oturum.scalars(select(ModelSurumu.surum)).all()
    sayilar = [int(a[1:]) for a in adlar if a.startswith("v") and a[1:].isdigit()]
    return f"v{max(sayilar, default=0) + 1}"


def egit_ve_kaydet(oturum, klasor: Path, kaynak: str | None = "sentetik",
                   guven_esigi: float = VARSAYILAN_GUVEN_ESIGI,
                   zayif_agirlik: float | None = None, gercek_min: int = 50) -> tuple[ModelPaketi, dict, dict]:
    """Uçtan uca: veriyi oku, iki test setini ayır, eğit, değerlendir, aday olarak kaydet.

    - Sentetik test seti: sabit dosyadaki sentetik kayıtlar.
    - Gerçek test seti: kovadaki, uzman etiketli ve hasadı bilinen gerçek kayıtlar. Kovadaki gerçek
      kayıtlar (hasadı henüz bilinmese de) eğitime hiç girmez.
    zayif_agirlik verilirse 'işe yaradı' geri bildirimlerinden türetilen zayıf etiketler de
    bu ağırlıkla eğitime katılır (test setlerine asla girmezler).
    """
    from ml.veri import gercek_test_kovasinda, gercek_test_verisi, zayif_etiketli_veri_yukle

    df = etiketli_veri_yukle(oturum, kaynak=kaynak)
    if len(df) < 100:
        raise ValueError(f"Eğitim için en az 100 etiketli örnek gerekir (şu an {len(df)}).")
    sentetik_test_idleri = sabit_test_seti(df, klasor)
    gercek_kovada = (df["kaynak"] == "gercek") & df["ornek_id"].map(lambda i: gercek_test_kovasinda(int(i)))
    sentetik_test_maske = df["ornek_id"].isin(sentetik_test_idleri)
    egitim_df = df[~sentetik_test_maske & ~gercek_kovada]
    sentetik_test_df = df[sentetik_test_maske].reset_index(drop=True)
    gercek_test_df = gercek_test_verisi(oturum) if kaynak in (None, "gercek") else None
    zayif = zayif_etiketli_veri_yukle(oturum, zayif_agirlik, kaynak=kaynak) if zayif_agirlik else None
    if zayif is not None and len(zayif):
        zayif = zayif[~((zayif["kaynak"] == "gercek") & zayif["ornek_id"].map(lambda i: gercek_test_kovasinda(int(i))))]
        egitim_df = pd.concat([egitim_df, zayif], ignore_index=True)
    egitim_df = egitim_df.reset_index(drop=True)
    paket = egit(egitim_df, sonraki_surum_adi(oturum), guven_esigi)
    paket.zayif_etiket_sayisi = int(0 if zayif is None else len(zayif))
    sentetik = test_seti_olc(paket, egitim_df, sentetik_test_df)
    kiyas = sentetik.pop("karsilastirma", {})
    olc = {**sentetik, "gercek_test": test_seti_olc(paket, egitim_df, gercek_test_df),
           "zayif_etiket_sayisi": paket.zayif_etiket_sayisi}
    surum_kaydet(oturum, paket, olc, kiyas, klasor, gercek_min)
    return paket, olc, kiyas


def main() -> None:
    ap = argparse.ArgumentParser(description="Yeni model sürümü eğitir ve 'aday' olarak kaydeder.")
    ap.add_argument("--esik", type=float, default=VARSAYILAN_GUVEN_ESIGI, help="'belirsiz' güven eşiği (0–1)")
    ap.add_argument("--kaynak", choices=["sentetik", "gercek", "hepsi"], default="sentetik")
    arg = ap.parse_args()

    from app.config import ayarlari_al
    from app.db import motor_olustur, oturum_fabrikasi, tablolari_olustur

    ayarlar = ayarlari_al()
    motor = motor_olustur(ayarlar.database_url)
    tablolari_olustur(motor)
    # ÖNEMLİ: "python -m ml.egitim" ile çalışınca bu dosya "__main__" modülüdür. Model paketi buradaki
    # sınıfla kaydedilirse uygulama onu yükleyemez. Bu yüzden işlev "ml.egitim" modülünden çağrılır.
    from ml.egitim import egit_ve_kaydet as _egit_ve_kaydet

    with oturum_fabrikasi(motor)() as oturum:
        paket, olc, _ = _egit_ve_kaydet(oturum, ayarlar.model_klasoru,
                                       None if arg.kaynak == "hepsi" else arg.kaynak, arg.esik,
                                       gercek_min=ayarlar.gercek_test_min)
    print(f"Model {paket.surum} 'aday' olarak kaydedildi. Ortalama doğruluk (sentetik test): {_y(olc.get('ortalama_dogruluk'))}; "
          f"gerçek test seti: {olc['gercek_test']['test_adedi']} örnek")
    print(f"Rapor: {ayarlar.model_klasoru / paket.surum / 'rapor.md'}")


if __name__ == "__main__":
    main()
