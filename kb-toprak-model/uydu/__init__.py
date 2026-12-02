"""Sentinel-1 ve Sentinel-2 uydu verisi modülü.

Akış: kaynak (ör. Planetary Computer) → görüntü arama → tarla sınırına göre bant okuma →
göstergeler (NDVI, NDRE, NDMI, VV, VH, VH/VV) → tarla bazında istatistik → veritabanı (zaman serisi).

Uydu verisi tek başına gübre miktarı belirlemez; modele yalnızca ek özellik olarak girebilir.
"""
