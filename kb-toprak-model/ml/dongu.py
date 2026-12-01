"""Kendini geliştirme döngüsü (5. adım).

Akış:
  1. Son eğitimden bu yana gelen geri bildirim sayısı eşiğe ulaşınca yeni eğitim başlar
     (veya elle: "kontrol --zorla").
  2. Yeni sürüm, aktif sürümle AYNI sabit test setinde karşılaştırılır.
  3. Daha iyi değilse kendiliğinden "reddedildi" olur; devreye alınamaz.
  4. Daha iyiyse "aday" (onay bekliyor) kalır. Yalnızca bir insan onaylarsa aktif olur;
     eski aktif sürüm arşive gider.
  5. Arşivdeki her sürüme geri dönülebilir.
Her adım model_olaylari tablosuna yazılır.

Komut satırı:
    python -m ml.dongu durum
    python -m ml.dongu kontrol [--zorla]
    python -m ml.dongu onayla v2 --kisi "Ad Soyad"
    python -m ml.dongu geri-don v1 --kisi "Ad Soyad"
    python -m ml.dongu reddet v3 --kisi "Ad Soyad" --neden "..."
"""

from __future__ import annotations

import argparse
import threading
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select

from app.config import Ayarlar
from app.tablolar import GeriBildirim, ModelOlayi, ModelSurumu
from ml.veri import HEDEFLER

# Aynı anda tek eğitim (geliştirme için yeterli; çok sunuculu kurulumda veritabanı kilidi gerekir)
_egitim_kilidi = threading.Lock()


class DonguHatasi(Exception):
    """Kullanıcıya gösterilecek, anlaşılır Türkçe iletili hata."""


def olay_yaz(oturum, olay: str, aciklama: str, surum: str | None = None, kisi: str = "sistem", ayrinti: dict | None = None) -> None:
    oturum.add(ModelOlayi(olay=olay, surum=surum, kisi=kisi, aciklama=aciklama, ayrinti=ayrinti or {}))


def aktif_surum(oturum) -> ModelSurumu | None:
    return oturum.scalars(select(ModelSurumu).where(ModelSurumu.durum == "aktif")).one_or_none()


def surum_bul(oturum, surum: str) -> ModelSurumu:
    kayit = oturum.scalars(select(ModelSurumu).where(ModelSurumu.surum == surum)).one_or_none()
    if kayit is None:
        raise DonguHatasi(f"{surum} adlı bir model sürümü yok.")
    return kayit


def son_egitim_zamani(oturum) -> datetime | None:
    return oturum.scalar(select(func.max(ModelSurumu.olusturma)))


def yeni_geri_bildirim_sayisi(oturum) -> int:
    """Son eğitimden bu yana gelen GERÇEK geri bildirim sayısı (hiç eğitim yoksa tümü).

    Sentetik ve test geri bildirimleri sayılmaz: otomatik yeniden eğitimi yalnızca sahadan gelen
    gerçek geri bildirimler tetikler. (Sentetik veriyle sınamak için: "kontrol --zorla".)
    """
    sorgu = select(func.count()).select_from(GeriBildirim).where(GeriBildirim.kaynak == "gercek")
    son = son_egitim_zamani(oturum)
    if son is not None:
        sorgu = sorgu.where(GeriBildirim.olusturma > son)
    return int(oturum.scalar(sorgu) or 0)


def _puan(x: float) -> str:
    """Doğruluk farkını okunur yazar: 0.001 → '+0,1 puan'."""
    return f"{x * 100:+.1f} puan".replace(".", ",")


def karsilastir(aday: dict, aktif: dict | None, ayarlar: Ayarlar, aktif_gercek: dict | None = None) -> dict:
    """Aday sürüm, aktif sürümden 'daha iyi' mi? Saf işlev: yalnızca ölçü sözlüklerine bakar.

    Kural sırası:
      1. Gerçek test setinde en az `gercek_test_min` örnek yoksa → hiçbir sürüm "daha iyi" sayılmaz.
      2. Gerçek test setinde örnek varsa → karşılaştırma GERÇEK test setinde yapılır
         (aktif sürümün aynı setteki ölçüleri `aktif_gercek` ile verilir).
      3. Yalnızca gercek_test_min = 0 ve gerçek set boşsa (geliştirme/test) → sentetik test setine bakılır.
    Aktif sürüm yoksa aday, 'hep en sık sınıf' yönteminden her besinde belirgin iyi olmalıdır.
    """
    gercek = aday.get("gercek_test") or {"test_adedi": 0}
    n = gercek.get("test_adedi", 0)
    if n < ayarlar.gercek_test_min:
        return {"daha_iyi": False, "kiyaslanan": "gercek_test_yetersiz", "gercek_test_adedi": n, "farklar": {},
                "nedenler": [f"Gerçek test setinde {n} örnek var; en az {ayarlar.gercek_test_min} gerçek ve hasadı bilinen "
                             "örnek olmadan hiçbir yeni sürüm daha iyi sayılmaz."]}
    if n > 0:
        if aktif is not None and not aktif_gercek:
            return {"daha_iyi": False, "kiyaslanan": "gercek_test", "gercek_test_adedi": n, "farklar": {},
                    "nedenler": ["Aktif sürüm gerçek test setinde değerlendirilemedi; karşılaştırma yapılamadı."]}
        sonuc = _kural(gercek, aktif_gercek if aktif is not None else None, ayarlar)
        return {**sonuc, "kiyaslanan": "gercek_test" if aktif is not None else "gercek_test_en_sik_sinif", "gercek_test_adedi": n}
    if not aday.get("test_adedi"):
        return {"daha_iyi": False, "kiyaslanan": "yok", "farklar": {}, "gercek_test_adedi": 0,
                "nedenler": ["Değerlendirme için test verisi yok."]}
    return {**_kural(aday, aktif, ayarlar), "gercek_test_adedi": 0}


def _kural(aday: dict, aktif: dict | None, ayarlar: Ayarlar) -> dict:
    """'Daha iyi' kuralı, aynı test setindeki iki ölçü bloğu için."""
    nedenler: list[str] = []
    if aktif is None:
        for h in HEDEFLER:
            fark = aday["hedefler"][h]["dogruluk"] - aday["karsilastirma"][h]["en_sik_sinif"]
            if fark < ayarlar.ilk_model_min_ustunluk:
                nedenler.append(f"{h}: en sık sınıf yönteminden yalnızca {_puan(fark)} iyi "
                                f"(en az {_puan(ayarlar.ilk_model_min_ustunluk)} gerekir)")
        return {"daha_iyi": not nedenler, "kiyaslanan": "en_sik_sinif", "nedenler": nedenler, "farklar": {}}

    farklar = {"ortalama_dogruluk": round(aday["ortalama_dogruluk"] - aktif["ortalama_dogruluk"], 4)}
    if farklar["ortalama_dogruluk"] < ayarlar.karsilastirma_min_artis:
        nedenler.append(f"ortalama doğruluk farkı {_puan(farklar['ortalama_dogruluk'])}; "
                        f"en az {_puan(ayarlar.karsilastirma_min_artis)} gerekir")
    for h in HEDEFLER:
        f = round(aday["hedefler"][h]["dogruluk"] - aktif["hedefler"][h]["dogruluk"], 4)
        farklar[h] = f
        if f < -ayarlar.karsilastirma_max_besin_gerileme:
            nedenler.append(f"{h} doğruluğu {_puan(f)} değişti (en fazla {_puan(-ayarlar.karsilastirma_max_besin_gerileme)} gerileme)")
    bolge_farklari = {}
    for b, d in aday.get("bolge_ortalama_dogruluk", {}).items():
        if b in aktif.get("bolge_ortalama_dogruluk", {}):
            f = round(d - aktif["bolge_ortalama_dogruluk"][b], 4)
            bolge_farklari[b] = f
            if f < -ayarlar.karsilastirma_max_bolge_gerileme:
                nedenler.append(f"{b} bölgesinde doğruluk {_puan(f)} değişti (en fazla {_puan(-ayarlar.karsilastirma_max_bolge_gerileme)} gerileme)")
    farklar["bolgeler"] = bolge_farklari
    if aday.get("test_adedi") != aktif.get("test_adedi"):
        nedenler.append("test seti boyutu farklı; karşılaştırma geçersiz (sabit test seti değişmiş olabilir)")
    return {"daha_iyi": not nedenler, "kiyaslanan": "aktif", "nedenler": nedenler, "farklar": farklar}


def aktif_gercek_olcu(oturum, aktif: ModelSurumu | None) -> dict | None:
    """Aktif sürümü BUGÜNKÜ gerçek test setinde yeniden değerlendirir (adayla aynı sınav için)."""
    import joblib

    from ml.egitim import test_seti_olc
    from ml.veri import etiketli_veri_yukle, gercek_test_verisi

    if aktif is None or not Path(aktif.dosya_yolu).exists():
        return None
    gercek_df = gercek_test_verisi(oturum)
    if gercek_df.empty:
        return None
    paket = joblib.load(aktif.dosya_yolu)
    egitim_df = etiketli_veri_yukle(oturum)  # yalnızca "en sık sınıf" kıyası için
    return test_seti_olc(paket, egitim_df, gercek_df)


def _rapora_karar_ekle(kayit: ModelSurumu, karar: dict) -> None:
    """Karşılaştırma kararını sürümün rapor dosyasının sonuna ekler."""
    dosya = Path(kayit.dosya_yolu).with_name("rapor.md")
    if not dosya.exists():
        return
    sonuc = "**Daha iyi** – onay bekliyor." if karar["daha_iyi"] else "**Daha iyi değil** – kendiliğinden reddedildi."
    satirlar = ["", "## Karşılaştırma kararı", "",
                f"- Karşılaştırılan: {karar.get('aktif_surum') or 'aktif sürüm yok (temel yöntem)'}",
                f"- Gerçek test seti: {karar.get('gercek_test_adedi', 0)} örnek", f"- Sonuç: {sonuc}"]
    satirlar += [f"- Gerekçe: {n}" for n in karar.get("nedenler", [])]
    dosya.write_text(dosya.read_text(encoding="utf-8") + "\n".join(satirlar) + "\n", encoding="utf-8")


def egit_ve_karsilastir(oturum, ayarlar: Ayarlar, neden: str) -> ModelSurumu:
    """Yeni sürüm eğitir, aktif sürümle karşılaştırır ve kararı yazar."""
    from ml.egitim import egit_ve_kaydet

    if not _egitim_kilidi.acquire(blocking=False):
        raise DonguHatasi("Şu an başka bir eğitim sürüyor; bitince yeniden deneyin.")
    try:
        # Üretimde yalnızca gerçek veriyle eğitilir; geliştirmede gerçek + sentetik (test kayıtları asla)
        kaynak = "gercek" if ayarlar.uretimde else None
        paket, _, _ = egit_ve_kaydet(oturum, ayarlar.model_klasoru, kaynak=kaynak,
                                     zayif_agirlik=ayarlar.zayif_etiket_agirligi, gercek_min=ayarlar.gercek_test_min)
        yeni = surum_bul(oturum, paket.surum)
        olay_yaz(oturum, "egitim", f"{yeni.surum} eğitildi ({neden}).", yeni.surum,
                 ayrinti={"egitim_veri_sayisi": yeni.egitim_veri_sayisi, "zayif_etiket": paket.zayif_etiket_sayisi})
        aktif = aktif_surum(oturum)
        aktif_gercek = aktif_gercek_olcu(oturum, aktif) if (yeni.metrikler.get("gercek_test") or {}).get("test_adedi") else None
        karar = karsilastir(yeni.metrikler, aktif.metrikler if aktif else None, ayarlar, aktif_gercek)
        karar["aktif_surum"] = aktif.surum if aktif else None
        yeni.metrikler = {**yeni.metrikler, "karar": karar}
        _rapora_karar_ekle(yeni, karar)
        if karar["daha_iyi"]:
            olay_yaz(oturum, "karsilastirma", f"{yeni.surum} {karar['aktif_surum'] or 'temel yöntem'} karşısında daha iyi; onay bekliyor.",
                     yeni.surum, ayrinti=karar)
        else:
            yeni.durum = "reddedildi"
            olay_yaz(oturum, "red", f"{yeni.surum} daha iyi değil; kendiliğinden reddedildi.", yeni.surum, ayrinti=karar)
        oturum.commit()
        return yeni
    finally:
        _egitim_kilidi.release()


def dongu_kontrol(oturum, ayarlar: Ayarlar, zorla: bool = False) -> ModelSurumu | None:
    """Eşik dolduysa (veya zorla) yeni eğitim yapar; dolmadıysa hiçbir şey yapmaz."""
    sayi = yeni_geri_bildirim_sayisi(oturum)
    if not zorla and sayi < ayarlar.yeniden_egitim_esigi:
        return None
    neden = "elle başlatıldı" if zorla else f"{sayi} yeni geri bildirim, eşik {ayarlar.yeniden_egitim_esigi}"
    olay_yaz(oturum, "esik_tetikledi", f"Yeniden eğitim başladı: {neden}.", ayrinti={"yeni_geri_bildirim": sayi})
    oturum.commit()
    return egit_ve_karsilastir(oturum, ayarlar, neden)


def _sentetik_engeli(kayit: ModelSurumu, ayarlar: Ayarlar) -> None:
    if kayit.sentetik_veriyle and ayarlar.uretimde:
        raise DonguHatasi(f"{kayit.surum} SENTETİK veriyle eğitildi; üretim ortamında devreye alınamaz.")


def _aktif_yap(oturum, kayit: ModelSurumu) -> str | None:
    """Mevcut aktif sürümü arşive alır, verilen sürümü aktif yapar. Eski aktifin adını döndürür."""
    eski = aktif_surum(oturum)
    if eski is not None:
        eski.durum = "arsiv"
        oturum.flush()  # tek-aktif kısıtı: önce eskisi arşive
    kayit.durum = "aktif"
    return eski.surum if eski else None


def onayla(oturum, surum: str, kisi: str, ayarlar: Ayarlar) -> ModelSurumu:
    """Daha iyi bulunmuş aday sürümü insan onayıyla devreye alır."""
    if not kisi or len(kisi.strip()) < 3:
        raise DonguHatasi("Onaylayan kişinin adı gerekli.")
    kayit = surum_bul(oturum, surum)
    if kayit.durum != "aday":
        raise DonguHatasi(f"{surum} onaylanamaz: durumu '{kayit.durum}' (yalnızca 'aday' onaylanır).")
    karar = (kayit.metrikler or {}).get("karar")
    if not karar:
        # Döngü dışında eğitilmiş aday (ör. ilk model): şimdi karşılaştır
        aktif = aktif_surum(oturum)
        aktif_gercek = aktif_gercek_olcu(oturum, aktif) if (kayit.metrikler.get("gercek_test") or {}).get("test_adedi") else None
        karar = karsilastir(kayit.metrikler, aktif.metrikler if aktif else None, ayarlar, aktif_gercek)
        karar["aktif_surum"] = aktif.surum if aktif else None
        kayit.metrikler = {**kayit.metrikler, "karar": karar}
        _rapora_karar_ekle(kayit, karar)
    if not karar["daha_iyi"]:
        raise DonguHatasi(f"{surum} aktif sürümden daha iyi değil: " + "; ".join(karar["nedenler"]))
    aktif = aktif_surum(oturum)
    if aktif is not None and karar.get("aktif_surum") != aktif.surum:
        raise DonguHatasi(f"{surum}, {karar.get('aktif_surum')} ile karşılaştırılmıştı ama şimdi aktif sürüm {aktif.surum}. "
                          "Yeniden karşılaştırma için yeni eğitim yapın.")
    _sentetik_engeli(kayit, ayarlar)
    if not Path(kayit.dosya_yolu).exists():
        raise DonguHatasi(f"{surum} model dosyası bulunamadı: {kayit.dosya_yolu}")
    eski = _aktif_yap(oturum, kayit)
    kayit.onaylayan, kayit.onay_tarihi = kisi.strip(), datetime.now(timezone.utc)
    olay_yaz(oturum, "onay", f"{surum} devreye alındı" + (f"; {eski} arşive alındı." if eski else "."), surum, kisi.strip(),
             {"onceki_aktif": eski})
    oturum.commit()
    return kayit


def geri_don(oturum, surum: str, kisi: str, ayarlar: Ayarlar) -> ModelSurumu:
    """Arşivdeki bir sürümü yeniden aktif yapar (ör. yeni sürüm sahada sorun çıkarırsa)."""
    if not kisi or len(kisi.strip()) < 3:
        raise DonguHatasi("Geri dönüşü yapan kişinin adı gerekli.")
    kayit = surum_bul(oturum, surum)
    if kayit.durum != "arsiv":
        raise DonguHatasi(f"{surum} için geri dönülemez: durumu '{kayit.durum}' (yalnızca arşivdeki sürümlere dönülür).")
    _sentetik_engeli(kayit, ayarlar)
    if not Path(kayit.dosya_yolu).exists():
        raise DonguHatasi(f"{surum} model dosyası bulunamadı: {kayit.dosya_yolu}")
    eski = _aktif_yap(oturum, kayit)
    olay_yaz(oturum, "geri_donus", f"{surum} yeniden devreye alındı" + (f"; {eski} arşive alındı." if eski else "."),
             surum, kisi.strip(), {"onceki_aktif": eski})
    oturum.commit()
    return kayit


def reddet(oturum, surum: str, kisi: str, neden: str) -> ModelSurumu:
    """Onay bekleyen bir adayı insan kararıyla reddeder."""
    kayit = surum_bul(oturum, surum)
    if kayit.durum != "aday":
        raise DonguHatasi(f"{surum} reddedilemez: durumu '{kayit.durum}'.")
    kayit.durum = "reddedildi"
    olay_yaz(oturum, "red", f"{surum} reddedildi: {neden}", surum, kisi.strip() or "bilinmiyor")
    oturum.commit()
    return kayit


def durum_ozeti(oturum, ayarlar: Ayarlar) -> dict:
    """Döngünün anlık durumu."""
    aktif = aktif_surum(oturum)
    surumler = oturum.scalars(select(ModelSurumu).order_by(ModelSurumu.olusturma)).all()
    olaylar = oturum.scalars(select(ModelOlayi).order_by(ModelOlayi.tarih.desc()).limit(10)).all()
    return {
        "ortam": ayarlar.ortam,
        "aktif_surum": aktif.surum if aktif else None,
        "yeni_geri_bildirim": yeni_geri_bildirim_sayisi(oturum),
        "esik": ayarlar.yeniden_egitim_esigi,
        "surumler": [{"surum": s.surum, "durum": s.durum, "sentetik": s.sentetik_veriyle,
                      "ortalama_dogruluk": (s.metrikler or {}).get("ortalama_dogruluk"),
                      "karar": ((s.metrikler or {}).get("karar") or {}).get("daha_iyi")} for s in surumler],
        "son_olaylar": [{"tarih": o.tarih.isoformat(timespec="seconds") if o.tarih else None, "olay": o.olay,
                         "surum": o.surum, "kisi": o.kisi, "aciklama": o.aciklama} for o in olaylar],
    }


def main() -> None:
    import json

    ap = argparse.ArgumentParser(description="Model sürümlerini yönetir: kontrol, onay, geri dönüş.")
    alt = ap.add_subparsers(dest="komut", required=True)
    alt.add_parser("durum")
    k = alt.add_parser("kontrol")
    k.add_argument("--zorla", action="store_true", help="Eşik dolmasa da yeniden eğit")
    for ad in ("onayla", "geri-don", "reddet"):
        p = alt.add_parser(ad)
        p.add_argument("surum")
        p.add_argument("--kisi", required=True, help="İşlemi yapan kişinin adı (kayda geçer)")
        if ad == "reddet":
            p.add_argument("--neden", required=True)
    arg = ap.parse_args()

    from app.config import ayarlari_al
    from app.db import motor_olustur, oturum_fabrikasi, tablolari_olustur

    ayarlar = ayarlari_al()
    motor = motor_olustur(ayarlar.database_url)
    tablolari_olustur(motor)
    with oturum_fabrikasi(motor)() as oturum:
        try:
            if arg.komut == "durum":
                print(json.dumps(durum_ozeti(oturum, ayarlar), ensure_ascii=False, indent=2))
            elif arg.komut == "kontrol":
                yeni = dongu_kontrol(oturum, ayarlar, zorla=arg.zorla)
                if yeni is None:
                    print(f"Eşik dolmadı ({yeni_geri_bildirim_sayisi(oturum)} / {ayarlar.yeniden_egitim_esigi}); eğitim yapılmadı.")
                else:
                    karar = yeni.metrikler["karar"]
                    print(f"{yeni.surum} eğitildi → durum: {yeni.durum}.")
                    print("Gerekçe:", "daha iyi" if karar["daha_iyi"] else "; ".join(karar["nedenler"]))
            elif arg.komut == "onayla":
                print(f"{onayla(oturum, arg.surum, arg.kisi, ayarlar).surum} devreye alındı.")
            elif arg.komut == "geri-don":
                print(f"{geri_don(oturum, arg.surum, arg.kisi, ayarlar).surum} yeniden devreye alındı.")
            elif arg.komut == "reddet":
                print(f"{reddet(oturum, arg.surum, arg.kisi, arg.neden).surum} reddedildi.")
        except DonguHatasi as hata:
            raise SystemExit(f"Yapılamadı: {hata}")


if __name__ == "__main__":
    main()
