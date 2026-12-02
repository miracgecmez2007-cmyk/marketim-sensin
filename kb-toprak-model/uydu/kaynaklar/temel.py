"""Veri kaynağı arayüzü: her sağlayıcı aynı iki işlevi sunar (ara, bant_oku)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime

import numpy as np


class KaynakHatasi(Exception):
    """Kaynakla ilgili genel hata (kalıcı; yeniden denemek işe yaramaz)."""


class BaglantiHatasi(KaynakHatasi):
    """Geçici bağlantı sorunu (kesinti, zaman aşımı, sunucu hatası): yeniden denenir."""


class IstekLimitiHatasi(KaynakHatasi):
    """İstek limiti aşıldı (HTTP 429): sunucunun bildirdiği süre kadar beklenip yeniden denenir."""

    def __init__(self, ileti: str, bekleme_sn: float | None = None):
        super().__init__(ileti)
        self.bekleme_sn = bekleme_sn


@dataclass
class Sahne:
    """Bir uydu görüntüsü (STAC öğesi)."""

    kimlik: str
    koleksiyon: str
    tarih: datetime
    bulut_orani: float | None  # yalnızca optik (Sentinel-2), %
    varliklar: dict[str, str]  # bant adı → dosya adresi (imzalı)
    ozellikler: dict = field(default_factory=dict)


@dataclass
class BantVerisi:
    """Tarla sınırına göre kesilmiş tek bant. Tüm bantlar aynı ızgarada (aynı şekil) okunur."""

    deger: np.ndarray  # float
    tarla_ici: np.ndarray  # bool: piksel tarla sınırı içinde ve veri var


class UyduKaynagi(ABC):
    """Bütün sağlayıcıların uyması gereken arayüz."""

    ad: str = "bilinmiyor"

    @abstractmethod
    def ara(self, koleksiyon: str, geometri: dict, baslangic: date, bitis: date,
            bulut_max: float | None = None) -> list[Sahne]:
        """Tarla sınırıyla kesişen görüntüleri döndürür (bulut_max verilirse fazlası elenir)."""

    @abstractmethod
    def bant_oku(self, sahne: Sahne, bant: str, geometri: dict, cozunurluk_m: float) -> BantVerisi:
        """Bandı tarla sınırına göre, verilen çözünürlükteki ortak ızgarada okur."""
