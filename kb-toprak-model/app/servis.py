"""İş kuralları: API uçları ve komut satırı bu işlevleri kullanır.

5. adımda yalnızca geri bildirim kaydı ve otomatik yeniden eğitim tetiklemesi vardır;
öneri ve hasat işlevleri sonraki adımlarda eklenecek.
"""

from __future__ import annotations

import logging

from sqlalchemy import select

from app.config import Ayarlar
from app.semalar import GeriBildirimGirdi
from app.tablolar import GeriBildirim, Oneri

kayitci = logging.getLogger("kbtoprak.servis")


class GirdiHatasi(Exception):
    """Kullanıcıya gösterilecek, anlaşılır Türkçe iletili hata."""


def geri_bildirim_ekle(oturum, girdi: GeriBildirimGirdi) -> GeriBildirim:
    """Geri bildirimi kaydeder. Yeniden eğitim kontrolü ayrıca (arka planda) yapılır: egitim_esigini_kontrol_et."""
    oneri = oturum.get(Oneri, girdi.oneri_id)
    if oneri is None:
        raise GirdiHatasi(f"{girdi.oneri_id} numaralı öneri bulunamadı.")
    if oneri.kaynak != girdi.kaynak:
        raise GirdiHatasi("Gerçek ve sentetik kayıtlar birbirine bağlanamaz.")
    kayit = GeriBildirim(oneri_id=oneri.id, kaynak=girdi.kaynak, sonuc=girdi.sonuc, notlar=girdi.notlar)
    oturum.add(kayit)
    oturum.commit()
    return kayit


def egitim_esigini_kontrol_et(oturum_fabrikasi, ayarlar: Ayarlar) -> str | None:
    """Eşik dolduysa yeni sürüm eğitir ve karşılaştırır (devreye ALMAZ; onay gerekir).

    Kendi oturumunu açar; API'de geri bildirim yanıtı döndükten sonra arka planda çalıştırılır.
    Eğitilen sürümün adını döndürür; eğitim yapılmadıysa None.
    """
    from ml.dongu import DonguHatasi, dongu_kontrol

    with oturum_fabrikasi() as oturum:
        try:
            yeni = dongu_kontrol(oturum, ayarlar)
        except DonguHatasi as hata:  # ör. başka bir eğitim sürüyor: sonraki geri bildirimde yeniden denenir
            kayitci.info("Yeniden eğitim atlandı: %s", hata)
            return None
        except ValueError as hata:  # ör. yeterli etiketli veri yok
            kayitci.warning("Yeniden eğitim yapılamadı: %s", hata)
            return None
    return yeni.surum if yeni else None


class ModelYokHatasi(Exception):
    """Aktif (onaylı) model yokken öneri istenirse."""


SENTETIK_UYARI = "SENTETİK veriyle eğitilmiş model: bu öneri yalnızca sistemi sınamak içindir, karar için kullanmayın."
_paket_onbellegi: dict[str, object] = {}


def _paket_yukle(dosya_yolu: str):
    """Model dosyasını bir kez yükleyip bellekte tutar."""
    import joblib

    if dosya_yolu not in _paket_onbellegi:
        _paket_onbellegi[dosya_yolu] = joblib.load(dosya_yolu)
    return _paket_onbellegi[dosya_yolu]


def oneri_uret(oturum, girdi, ayarlar: Ayarlar) -> dict:
    """Toprak analizini kaydeder, aktif modelle öneri üretir, güvenlik katmanından geçirip kaydeder.

    Kural: şüphe varsa "belirsiz" ve "uzmana danışın"; miktar yalnızca uzman tablolarıyla ve
    güvenli sınıra kırpılarak verilir.
    """
    import pandas as pd

    from app.guvenlik import IYILESTIRME_METNI, alisilmadik_girdi, miktarlari_hesapla, toprak_uyarilari
    from app.tablolar import ToprakOrnegi
    from ml.dongu import aktif_surum
    from ml.etiket_kurali import iyilestirme_kodlari
    from ml.veri import HEDEFLER, SINIFLAR

    tarla = tarla_denetle(oturum, girdi.tarla_id)
    aktif = aktif_surum(oturum)
    if aktif is None:
        raise ModelYokHatasi("Henüz onaylanmış (aktif) bir model yok; öneri verilemiyor. Bir uzmana danışın.")
    if aktif.sentetik_veriyle and ayarlar.uretimde:  # dongu.onayla bunu zaten engeller; ikinci kilit
        raise ModelYokHatasi("Üretim ortamında sentetik model kullanılamaz.")
    paket = _paket_yukle(aktif.dosya_yolu)

    veri = girdi.model_dump()
    ornek = ToprakOrnegi(**veri)
    oturum.add(ornek)
    oturum.flush()

    # 1) Model
    olas = paket.olasiliklar(pd.DataFrame([veri]))
    siniflar, guvenler = {}, {}
    for h in HEDEFLER:
        p = olas[h][0]
        i = int(p.argmax())
        guvenler[h] = round(float(p[i]), 3)
        siniflar[h] = SINIFLAR[i] if p[i] >= paket.guven_esigi else "belirsiz"

    # 2) Alışılmadık girdi: modelin bilmediği yerde tahmin yürütülmez
    alisilmadik = alisilmadik_girdi(paket, veri)
    if alisilmadik:
        siniflar = {h: "belirsiz" for h in HEDEFLER}

    # 3) Uzmana danışın gerekçeleri
    nedenler = list(alisilmadik) + toprak_uyarilari(veri)
    belirsizler = [h for h in HEDEFLER if siniflar[h] == "belirsiz"]
    if belirsizler and not alisilmadik:
        nedenler.append("Model bazı besinlerde emin değil (güven eşiğin altında).")
    if paket.sentetik_veriyle:
        nedenler.append("Model sentetik veriyle eğitildi.")
    uyarilar = [SENTETIK_UYARI] if paket.sentetik_veriyle else []

    # 4) Miktar (yalnızca uzman tablolarıyla, güvenli sınıra kırpılarak)
    miktarlar, miktar_aciklamalari = miktarlari_hesapla(oturum, veri["urun"], siniflar, veri["bolge"])

    kodlar = iyilestirme_kodlari(veri)
    oneri = Oneri(
        ornek_id=ornek.id, model_surum_id=aktif.id, kaynak=veri["kaynak"], **siniflar,
        iyilestirmeler=kodlar, miktarlar_kg_da=miktarlar, guven=min(guvenler.values()), uzmana_danis=True,
        aciklama=" ".join(uyarilar + nedenler)[:2000] or None,
    )
    # Varsayım: geliştirme aşamasında her öneri "uzmana danışın" taşır; gerekçeler ayrıca listelenir
    oturum.add(oneri)
    oturum.commit()
    return {
        "ornek_id": ornek.id,
        "oneri_id": oneri.id,
        "model_surumu": aktif.surum,
        "ihtiyac": siniflar,
        "guven": guvenler,
        "iyilestirmeler": [{"kod": k, "metin": IYILESTIRME_METNI[k]} for k in kodlar],
        "miktarlar_kg_da": miktarlar,
        "miktar_aciklamalari": miktar_aciklamalari,
        "uzmana_danisin": True,
        "uzmana_danisma_nedenleri": nedenler,
        "uyarilar": uyarilar,
        "uydu": uydu_ozeti(oturum, tarla, veri.get("numune_tarihi")),
        "not": "Doz ve uygulama için her zaman ürün etiketi ve ziraat mühendisi görüşü esastır.",
    }


def tarla_denetle(oturum, tarla_id: int | None):
    """Analize bağlanacak tarla kayıtlı olmalı. Tarla yoksa anlaşılır hata; bağ istenmediyse None."""
    if tarla_id is None:
        return None
    from app.tablolar import Tarla

    tarla = oturum.get(Tarla, tarla_id)
    if tarla is None:
        raise GirdiHatasi(f"{tarla_id} numaralı tarla bulunamadı; önce tarlayı ekleyin (GET /tarlalar ile listeye bakın).")
    return tarla


def uydu_ozeti(oturum, tarla, tarih=None) -> dict | None:
    """Analizin tarlasına ait, numune tarihinden önceki son 30 gündeki en yeni uydu değerleri (yalnızca bilgi).

    Bu değerler öneriyi, ihtiyaç sınıfını ya da miktarı DEĞİŞTİRMEZ.
    """
    import math
    from datetime import date

    from ml.uydu_ozellikleri import uydu_ozellikleri

    if tarla is None:
        return None
    degerler = uydu_ozellikleri(oturum, tarla.id, tarih or date.today())
    return {
        "tarla_id": tarla.id, "tarla_adi": tarla.ad,
        "son_30_gun": {ad.removeprefix("uydu_"): (None if math.isnan(d) else round(d, 4)) for ad, d in degerler.items()},
        "not": "Uydu değerleri yalnızca bilgi içindir; öneriyi ve miktarı değiştirmez.",
    }


def hasat_ekle(oturum, girdi):
    """Hasat verimini kaydeder; örnek, öneri, kaynak ve ürün tutarlılığını denetler."""
    from app.tablolar import HasatSonucu, ToprakOrnegi

    ornek = oturum.get(ToprakOrnegi, girdi.ornek_id)
    if ornek is None:
        raise GirdiHatasi(f"{girdi.ornek_id} numaralı toprak örneği bulunamadı.")
    if ornek.kaynak != girdi.kaynak:
        raise GirdiHatasi("Gerçek ve sentetik kayıtlar birbirine bağlanamaz.")
    if girdi.urun.casefold() != ornek.urun.casefold():
        raise GirdiHatasi(f"Hasat ürünü ({girdi.urun}) toprak örneğindeki ürünle ({ornek.urun}) aynı olmalı.")
    if girdi.oneri_id is not None:
        oneri = oturum.get(Oneri, girdi.oneri_id)
        if oneri is None or oneri.ornek_id != ornek.id:
            raise GirdiHatasi(f"{girdi.oneri_id} numaralı öneri bu toprak örneğine ait değil.")
    if girdi.kontrol_verim_kg_da is not None and not girdi.oneri_uygulandi:
        raise GirdiHatasi("Kontrol parseli verimi yalnızca öneri uygulandıysa girilir (karşılaştırma için).")
    kayit = HasatSonucu(**girdi.model_dump())
    oturum.add(kayit)
    oturum.commit()
    return kayit


def yaramadi_sayisi(oturum) -> int:
    """Uzmanın incelemesini bekleyen 'yaramadı' geri bildirimi sayısı."""
    return len(oturum.scalars(select(GeriBildirim.id).where(GeriBildirim.sonuc == "yaramadi")).all())
