"""Çiftçi uçlarının erişim denetimi ve istek sınırı.

- İstemci anahtarı: KBT_ISTEMCI_ANAHTARLARI ayarlıysa çiftçi uçları "X-Istemci-Anahtari" başlığı ister
  (yönetici anahtarı da kabul edilir). Ayarlı değilse geliştirmede açık, üretimde kapalıdır.
- İstek sınırı: aynı istemciden (anahtar; yoksa IP adresi) son 60 saniyede KBT_ISTEK_SINIRI_DAKIKA'dan fazla
  istek gelirse 429 ve "Retry-After" döner. /saglik ve API belgesi sınırsızdır.
  Not: sayaç bellektedir; birden çok sunucu/işlemde her biri ayrı sayar (o durumda ortak bir sayaç gerekir).
"""

from __future__ import annotations

import hashlib
import math
import secrets
import threading
import time
from collections import deque

SINIRSIZ_YOLLAR = ("/saglik", "/docs", "/redoc", "/openapi.json")


def anahtar_gecerli(verilen: str | None, gecerliler: list[str]) -> bool:
    """Sabit sürede karşılaştırma (anahtar tahmini zamanlamadan anlaşılamasın)."""
    if not verilen:
        return False
    sonuc = False
    for a in gecerliler:
        sonuc |= secrets.compare_digest(verilen.encode(), a.encode())
    return sonuc


class IstekSayaci:
    """Kayan pencereli (60 sn) basit istek sayacı."""

    def __init__(self, dakikada: int, saat=time.monotonic):
        self.dakikada = dakikada
        self.saat = saat
        self._kayit: dict[str, deque] = {}
        self._kilit = threading.Lock()
        self._sayac = 0

    def izin(self, kimlik: str) -> tuple[bool, int]:
        """(izin var mı, izin yoksa kaç saniye sonra). dakikada <= 0 ise sınır yok."""
        if self.dakikada <= 0:
            return True, 0
        simdi = self.saat()
        with self._kilit:
            kuyruk = self._kayit.setdefault(kimlik, deque())
            while kuyruk and simdi - kuyruk[0] >= 60:
                kuyruk.popleft()
            if len(kuyruk) >= self.dakikada:
                return False, max(1, math.ceil(60 - (simdi - kuyruk[0])))
            kuyruk.append(simdi)
            self._sayac += 1
            if self._sayac % 1000 == 0:  # bellek büyümesin: boşalmış kimlikleri temizle
                for k in [k for k, q in self._kayit.items() if not q or simdi - q[-1] >= 60]:
                    del self._kayit[k]
            return True, 0


def istemci_kimligi(basliklar, ip: str | None, gecerliler: list[str]) -> str:
    """Sınır için kimlik: GEÇERLİ bir anahtar varsa onun özeti (anahtarın kendisi bellekte tutulmaz), yoksa IP.

    Geçersiz anahtarlar IP'ye sayılır; böylece rastgele anahtar uydurarak sınır aşılamaz.
    """
    for baslik in ("x-istemci-anahtari", "x-yonetici-anahtari"):
        deger = basliklar.get(baslik)
        if deger and anahtar_gecerli(deger, gecerliler):
            return "anahtar:" + hashlib.sha256(deger.encode()).hexdigest()[:16]
    return "ip:" + (ip or "bilinmiyor")
