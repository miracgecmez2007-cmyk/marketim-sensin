"""Giriş doğrulama şemaları (Pydantic).

API'ye gelen veri veritabanına yazılmadan önce burada denetlenir; hatalı değer
kullanıcıya anlaşılır bir Türkçe iletiyle geri döner. Aralıklar tablolardaki
kısıtlarla aynıdır.
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.sabitler import BOLGELER, BESINLER, GERI_BILDIRIM_SONUCLARI, IHTIYAC_SINIFLARI, KAYNAKLAR, TUM_BOLGELER

Kaynak = Literal[KAYNAKLAR]  # type: ignore[valid-type]
Bolge = Literal[BOLGELER]  # type: ignore[valid-type]
BolgeVeyaTumu = Literal[BOLGELER + (TUM_BOLGELER,)]  # type: ignore[valid-type]
IhtiyacSinifi = Literal[IHTIYAC_SINIFLARI]  # type: ignore[valid-type]
GeriBildirimSonucu = Literal[GERI_BILDIRIM_SONUCLARI]  # type: ignore[valid-type]
Besin = Literal[BESINLER]  # type: ignore[valid-type]


class ToprakOrnegiGirdi(BaseModel):
    """Yeni toprak analizi girişi."""

    model_config = ConfigDict(str_strip_whitespace=True)

    kaynak: Kaynak = "gercek"
    bolge: Bolge
    il: str | None = Field(default=None, max_length=40)
    urun: str = Field(min_length=1, max_length=60)
    numune_tarihi: date | None = None
    ph: float = Field(ge=3, le=10, description="pH (1:2,5 su)")
    organik_madde_yuzde: float = Field(ge=0, le=30, description="Organik madde, %")
    toplam_azot_yuzde: float = Field(ge=0, le=2, description="Toplam azot, %")
    fosfor_mg_kg: float = Field(ge=0, le=500, description="Yarayışlı fosfor (P), mg/kg")
    potasyum_mg_kg: float = Field(ge=0, le=3000, description="Değişebilir potasyum (K), mg/kg")
    nem_yuzde: float = Field(ge=0, le=100, description="Toprak nemi, %")
    ec_ds_m: float | None = Field(default=None, ge=0, le=50, description="Tuzluluk (EC), dS/m")
    kirec_yuzde: float | None = Field(default=None, ge=0, le=90, description="Kireç (CaCO3), %")
    notlar: str | None = Field(default=None, max_length=2000)
    tarla_id: int | None = Field(default=None, gt=0, description="İsteğe bağlı: analizin alındığı tarla (GET /tarlalar)")

    @field_validator("numune_tarihi")
    @classmethod
    def gelecek_tarih_olamaz(cls, deger: date | None) -> date | None:
        if deger is not None and deger > date.today():
            raise ValueError("Numune tarihi gelecekte olamaz.")
        return deger


class ToprakOrnegiCikti(ToprakOrnegiGirdi):
    """Kaydedilmiş toprak örneği."""

    model_config = ConfigDict(from_attributes=True)
    id: int


class TarlaBaglaGirdi(BaseModel):
    """Kayıtlı bir toprak analizini bir tarlaya bağlar (None: bağı kaldırır)."""

    tarla_id: int | None = Field(gt=0)


class GeriBildirimGirdi(BaseModel):
    """Bir öneri hakkında geri bildirim."""

    model_config = ConfigDict(str_strip_whitespace=True)

    oneri_id: int = Field(gt=0)
    kaynak: Kaynak = "gercek"
    sonuc: GeriBildirimSonucu
    notlar: str | None = Field(default=None, max_length=2000)


class HasatSonucuGirdi(BaseModel):
    """Hasat verimi girişi (kg/dönüm)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    ornek_id: int = Field(gt=0)
    oneri_id: int | None = Field(default=None, gt=0)
    kaynak: Kaynak = "gercek"
    urun: str = Field(min_length=1, max_length=60)
    sezon: str | None = Field(default=None, max_length=40)
    verim_kg_da: float = Field(ge=0, le=100000)
    oneri_uygulandi: bool
    kontrol_verim_kg_da: float | None = Field(default=None, ge=0, le=100000)


class DozOnerisiGirdi(BaseModel):
    """Uzman onaylı 'ihtiyaç sınıfı → miktar' satırı. Kaynak belge ve onaylayan zorunludur."""

    model_config = ConfigDict(str_strip_whitespace=True)

    urun: str = Field(min_length=1, max_length=60)
    bolge: BolgeVeyaTumu = "Tümü"
    besin: Besin
    sinif: Literal["dusuk", "orta", "yuksek"]
    kg_da: float = Field(ge=0, le=100, description="kg/dönüm SAF BESİN (fosfor P2O5, potasyum K2O)")
    birim: Literal["kg/dönüm saf besin"] = "kg/dönüm saf besin"
    uygulama_zamani: str | None = Field(default=None, max_length=200)
    kaynak_belge: str = Field(min_length=3, max_length=500)
    onaylayan: str = Field(min_length=3, max_length=80)
    onay_tarihi: date


class TarlaGirdi(BaseModel):
    """Uydu takibi için tarla: GeoJSON Polygon veya MultiPolygon (WGS84: [boylam, enlem])."""

    model_config = ConfigDict(str_strip_whitespace=True)

    ad: str = Field(min_length=1, max_length=120)
    il: str | None = Field(default=None, max_length=40)
    sinir_geojson: dict

    @field_validator("sinir_geojson")
    @classmethod
    def gecerli_sinir(cls, deger: dict) -> dict:
        from shapely.geometry import shape

        if deger.get("type") == "Feature":
            deger = deger.get("geometry") or {}
        if deger.get("type") not in ("Polygon", "MultiPolygon"):
            raise ValueError("Tarla sınırı GeoJSON Polygon veya MultiPolygon olmalı.")
        try:
            geom = shape(deger)
        except Exception as hata:  # noqa: BLE001
            raise ValueError(f"Tarla sınırı okunamadı: {hata}") from hata
        minx, miny, maxx, maxy = geom.bounds
        if not (-180 <= minx <= maxx <= 180 and -90 <= miny <= maxy <= 90):
            raise ValueError("Koordinatlar [boylam, enlem] sırasında ve WGS84 derecesi olmalı.")
        if not geom.is_valid or geom.is_empty:
            raise ValueError("Tarla sınırı geçersiz (kendini kesen ya da boş çokgen).")
        alan = tarla_alani_dekar(deger)
        if not 0.1 <= alan <= 100_000:
            raise ValueError(f"Tarla alanı {alan:.1f} dekar; 0,1 ile 100.000 dekar arasında olmalı.")
        return deger


def tarla_alani_dekar(geojson: dict) -> float:
    """Elipsoit üzerinde gerçek alan (1 dekar = 1 dönüm = 1.000 m²)."""
    from pyproj import Geod
    from shapely.geometry import shape

    alan_m2, _ = Geod(ellps="WGS84").geometry_area_perimeter(shape(geojson))
    return abs(alan_m2) / 1000.0


class KisiGirdi(BaseModel):
    """Model yönetimi işlemleri: işlemi yapan kişinin adı kayda geçer."""

    model_config = ConfigDict(str_strip_whitespace=True)

    surum: str = Field(min_length=2, max_length=40)
    kisi: str = Field(min_length=3, max_length=80)


class RedGirdi(KisiGirdi):
    neden: str = Field(min_length=3, max_length=500)


class KontrolGirdi(BaseModel):
    zorla: bool = False


class GuvenliSinirGirdi(BaseModel):
    """Uzman onaylı gübre aralığı. Kaynak belge ve onaylayan zorunludur; üst sınır güvenlik sınırıdır."""

    model_config = ConfigDict(str_strip_whitespace=True)

    urun: str = Field(min_length=1, max_length=60)
    bolge: BolgeVeyaTumu = "Tümü"
    besin: Besin
    alt_sinir_kg_da: float | None = Field(default=None, ge=0, le=100, description="kg/dönüm SAF BESİN (isteğe bağlı)")
    ust_sinir_kg_da: float = Field(gt=0, le=100, description="kg/dönüm SAF BESİN; asla aşılmaz")
    birim: Literal["kg/dönüm saf besin"] = "kg/dönüm saf besin"
    kaynak_belge: str = Field(min_length=3, max_length=500)
    onaylayan: str = Field(min_length=3, max_length=80)
    onay_tarihi: date

    @model_validator(mode="after")
    def alt_ustten_buyuk_olamaz(self):
        if self.alt_sinir_kg_da is not None and self.alt_sinir_kg_da > self.ust_sinir_kg_da:
            raise ValueError("Alt sınır üst sınırdan büyük olamaz.")
        return self
