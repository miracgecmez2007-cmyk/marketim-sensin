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


def yaramadi_sayisi(oturum) -> int:
    """Uzmanın incelemesini bekleyen 'yaramadı' geri bildirimi sayısı."""
    return len(oturum.scalars(select(GeriBildirim.id).where(GeriBildirim.sonuc == "yaramadi")).all())
