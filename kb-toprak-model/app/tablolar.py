"""Veritabanı tabloları (2. adım: veri şeması).

Tablolar:
  toprak_ornekleri   toprak analizi sonuçları (isteğe bağlı tarla bağıyla)
  tarlalar           uydu verisi için tarla sınırları (GeoJSON)
  uydu_olcumleri     Sentinel-1 / Sentinel-2 tarla bazında göstergeler (zaman serisi)
  etiketler          örnek başına "doğru" ihtiyaç sınıfları (eğitim hedefi; 3. adımda eklendi)
  model_surumleri    eğitilmiş her model sürümü (aday / aktif / arşiv / reddedildi)
  oneriler           bir toprak örneği için modelin verdiği öneri
  geri_bildirimler   öneri işe yaradı mı?
  hasat_sonuclari    hasat verimi (öneri uygulanan ve varsa kontrol parseli)
  guvenli_sinirlar   uzman onaylı gübre üst sınırları (uzman doldurana kadar boş)
  doz_onerileri      uzman onaylı sınıf → miktar tablosu (6. adımda eklendi; uzman doldurana kadar boş)
  model_olaylari     eğitim, karşılaştırma, onay, red, geri dönüş kaydı (5. adımda eklendi)

Değer aralıkları ölçüm hatalarını yakalamak içindir (ör. pH 70 yazılması); tarımsal
eşik değildir. Varsayılan birimler README'deki veri sözlüğünde açıklanmıştır.
"""

from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Taban
from app.sabitler import (
    BESINLER,
    BOLGELER,
    GERI_BILDIRIM_SONUCLARI,
    IHTIYAC_SINIFLARI,
    KAYNAKLAR,
    BIRIM,
    MODEL_DURUMLARI,
    S1_ON_ISLEME,
    TUM_BOLGELER,
    UYDU_GOSTERGELERI,
    UYDU_KAYNAKLARI,
    check_ifadesi,
)


def simdi() -> datetime:
    """Kayıt zamanı her zaman UTC olarak saklanır."""
    return datetime.now(timezone.utc)


class ToprakOrnegi(Taban):
    """Bir parselden alınmış toprak analizi."""

    __tablename__ = "toprak_ornekleri"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    kaynak: Mapped[str] = mapped_column(String(10))
    bolge: Mapped[str] = mapped_column(String(30))
    il: Mapped[str | None] = mapped_column(String(40))
    urun: Mapped[str] = mapped_column(String(60))
    numune_tarihi: Mapped[date | None] = mapped_column(Date)

    # Analiz değerleri (birimler: README > Veri sözlüğü)
    ph: Mapped[float] = mapped_column(Float)
    organik_madde_yuzde: Mapped[float] = mapped_column(Float)
    toplam_azot_yuzde: Mapped[float] = mapped_column(Float)
    fosfor_mg_kg: Mapped[float] = mapped_column(Float)
    potasyum_mg_kg: Mapped[float] = mapped_column(Float)
    nem_yuzde: Mapped[float] = mapped_column(Float)
    ec_ds_m: Mapped[float | None] = mapped_column(Float)  # tuzluluk, isteğe bağlı
    kirec_yuzde: Mapped[float | None] = mapped_column(Float)  # isteğe bağlı
    notlar: Mapped[str | None] = mapped_column(Text)
    # İsteğe bağlı: analizin alındığı tarla (uydu özellikleri bu bağla bulunur)
    tarla_id: Mapped[int | None] = mapped_column(ForeignKey("tarlalar.id", ondelete="SET NULL"))

    oneriler: Mapped[list["Oneri"]] = relationship(back_populates="ornek", cascade="all, delete-orphan")
    hasatlar: Mapped[list["HasatSonucu"]] = relationship(back_populates="ornek", cascade="all, delete-orphan")
    etiket: Mapped["Etiket | None"] = relationship(back_populates="ornek", cascade="all, delete-orphan", uselist=False)

    __table_args__ = (
        CheckConstraint(check_ifadesi("kaynak", KAYNAKLAR), name="ck_ornek_kaynak"),
        CheckConstraint(check_ifadesi("bolge", BOLGELER), name="ck_ornek_bolge"),
        CheckConstraint("ph BETWEEN 3 AND 10", name="ck_ornek_ph"),
        CheckConstraint("organik_madde_yuzde BETWEEN 0 AND 30", name="ck_ornek_om"),
        CheckConstraint("toplam_azot_yuzde BETWEEN 0 AND 2", name="ck_ornek_azot"),
        CheckConstraint("fosfor_mg_kg BETWEEN 0 AND 500", name="ck_ornek_fosfor"),
        CheckConstraint("potasyum_mg_kg BETWEEN 0 AND 3000", name="ck_ornek_potasyum"),
        CheckConstraint("nem_yuzde BETWEEN 0 AND 100", name="ck_ornek_nem"),
        CheckConstraint("ec_ds_m IS NULL OR ec_ds_m BETWEEN 0 AND 50", name="ck_ornek_ec"),
        CheckConstraint("kirec_yuzde IS NULL OR kirec_yuzde BETWEEN 0 AND 90", name="ck_ornek_kirec"),
        Index("ix_ornek_bolge_urun", "bolge", "urun"),
    )


class Tarla(Taban):
    """Uydu verisi için tarla sınırı (GeoJSON Polygon / MultiPolygon, WGS84 boylam-enlem).

    Sınır metin olarak saklanır; PostGIS gerekmez (ileride eklenebilir).
    """

    __tablename__ = "tarlalar"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    ad: Mapped[str] = mapped_column(String(120))
    il: Mapped[str | None] = mapped_column(String(40))
    sinir_geojson: Mapped[dict] = mapped_column(JSON)
    alan_dekar: Mapped[float] = mapped_column(Float)  # 1 dekar = 1 dönüm = 1.000 m²
    aktif: Mapped[bool] = mapped_column(Boolean, default=True)  # günlük iş yalnızca aktif tarlalara bakar

    olcumler: Mapped[list["UyduOlcumu"]] = relationship(back_populates="tarla", cascade="all, delete-orphan")

    __table_args__ = (CheckConstraint("alan_dekar > 0", name="ck_tarla_alan"),)


class UyduOlcumu(Taban):
    """Bir uydu görüntüsünden tarla bazında tek bir gösterge (ortalama / en düşük / en yüksek).

    kaynak: sentinel-1 veya sentinel-2 · saglayici: veriyi veren hizmet (ör. planetary-computer).
    Aynı tarla + görüntü + gösterge ikinci kez yazılmaz (günlük iş tekrar çalışsa bile).
    """

    __tablename__ = "uydu_olcumleri"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    tarla_id: Mapped[int] = mapped_column(ForeignKey("tarlalar.id", ondelete="CASCADE"))
    kaynak: Mapped[str] = mapped_column(String(12))
    saglayici: Mapped[str] = mapped_column(String(40))
    sahne_kimligi: Mapped[str] = mapped_column(String(200))
    goruntu_tarihi: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    gosterge: Mapped[str] = mapped_column(String(10))
    ortalama: Mapped[float] = mapped_column(Float)
    en_dusuk: Mapped[float] = mapped_column(Float)
    en_yuksek: Mapped[float] = mapped_column(Float)
    gecerli_piksel_orani: Mapped[float] = mapped_column(Float)
    piksel_sayisi: Mapped[int] = mapped_column(Integer)
    bulut_orani: Mapped[float | None] = mapped_column(Float)  # yalnızca Sentinel-2 (görüntü geneli, %)
    # Sentinel-1: rtc (arazi düzeltmeli, kesin) ya da grd (ham görüntüden, geçici). Sentinel-2'de boş.
    on_isleme: Mapped[str | None] = mapped_column(String(4))
    # Aynı çekimin kesin (RTC) ölçümü gelince geçici GRD ölçümü kullanımdan kalkar (silinmez)
    kullanimda: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())

    tarla: Mapped[Tarla] = relationship(back_populates="olcumler")

    __table_args__ = (
        CheckConstraint(check_ifadesi("kaynak", UYDU_KAYNAKLARI), name="ck_uydu_kaynak"),
        CheckConstraint(check_ifadesi("gosterge", UYDU_GOSTERGELERI), name="ck_uydu_gosterge"),
        CheckConstraint("gecerli_piksel_orani BETWEEN 0 AND 1", name="ck_uydu_oran"),
        CheckConstraint("en_dusuk <= ortalama AND ortalama <= en_yuksek", name="ck_uydu_istatistik"),
        CheckConstraint("on_isleme IS NULL OR " + check_ifadesi("on_isleme", S1_ON_ISLEME), name="ck_uydu_on_isleme"),
        UniqueConstraint("tarla_id", "sahne_kimligi", "gosterge", name="uq_uydu_tarla_sahne_gosterge"),
        Index("ix_uydu_seri", "tarla_id", "gosterge", "goruntu_tarihi"),
    )


class Etiket(Taban):
    """Bir toprak örneği için 'doğru' kabul edilen ihtiyaç sınıfları: modelin eğitim hedefi.

    Sentetik veride 'sentetik_kural' tarafından, gerçek veride ziraat mühendisi tarafından verilir.
    (3. adımda eklendi: öneriler modelin çıktısıdır, eğitim hedefi olarak kullanılamaz.)
    """

    __tablename__ = "etiketler"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ornek_id: Mapped[int] = mapped_column(ForeignKey("toprak_ornekleri.id", ondelete="CASCADE"), unique=True)
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    kaynak: Mapped[str] = mapped_column(String(10))
    etiketleyen: Mapped[str] = mapped_column(String(80))
    azot_ihtiyaci: Mapped[str] = mapped_column(String(10))
    fosfor_ihtiyaci: Mapped[str] = mapped_column(String(10))
    potasyum_ihtiyaci: Mapped[str] = mapped_column(String(10))

    ornek: Mapped[ToprakOrnegi] = relationship(back_populates="etiket")

    __table_args__ = (
        CheckConstraint(check_ifadesi("kaynak", KAYNAKLAR), name="ck_etiket_kaynak"),
        CheckConstraint(check_ifadesi("azot_ihtiyaci", IHTIYAC_SINIFLARI[:3]), name="ck_etiket_azot"),
        CheckConstraint(check_ifadesi("fosfor_ihtiyaci", IHTIYAC_SINIFLARI[:3]), name="ck_etiket_fosfor"),
        CheckConstraint(check_ifadesi("potasyum_ihtiyaci", IHTIYAC_SINIFLARI[:3]), name="ck_etiket_potasyum"),
    )


class ModelSurumu(Taban):
    """Eğitilmiş bir model sürümü. Aynı anda en fazla bir sürüm 'aktif' olabilir."""

    __tablename__ = "model_surumleri"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    surum: Mapped[str] = mapped_column(String(40), unique=True)
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    durum: Mapped[str] = mapped_column(String(12), default="aday")
    sentetik_veriyle: Mapped[bool] = mapped_column(Boolean)  # sentetik veriyle eğitildiyse çiftçiye gösterilmez
    egitim_veri_sayisi: Mapped[int] = mapped_column(Integer)
    metrikler: Mapped[dict] = mapped_column(JSON, default=dict)  # doğruluk, hata oranı, bölge bazında başarı
    dosya_yolu: Mapped[str] = mapped_column(String(300))
    onaylayan: Mapped[str | None] = mapped_column(String(80))
    onay_tarihi: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    aciklama: Mapped[str | None] = mapped_column(Text)

    oneriler: Mapped[list["Oneri"]] = relationship(back_populates="model_surumu")

    __table_args__ = (
        CheckConstraint(check_ifadesi("durum", MODEL_DURUMLARI), name="ck_model_durum"),
        CheckConstraint("egitim_veri_sayisi >= 0", name="ck_model_veri_sayisi"),
        # Aktif sürüm tekliği: hem SQLite hem PostgreSQL kısmi benzersiz indeksi destekler
        Index(
            "ux_model_tek_aktif",
            "durum",
            unique=True,
            sqlite_where=text("durum = 'aktif'"),
            postgresql_where=text("durum = 'aktif'"),
        ),
    )


class Oneri(Taban):
    """Bir toprak örneği için verilen öneri.

    Güvenli sınır tablosu uzman tarafından onaylanana kadar 'miktarlar' boş kalır;
    öneri yalnızca ihtiyaç sınıfı ve iyileştirme önerilerinden oluşur.
    """

    __tablename__ = "oneriler"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ornek_id: Mapped[int] = mapped_column(ForeignKey("toprak_ornekleri.id", ondelete="CASCADE"))
    model_surum_id: Mapped[int | None] = mapped_column(ForeignKey("model_surumleri.id", ondelete="SET NULL"))
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    kaynak: Mapped[str] = mapped_column(String(10))

    azot_ihtiyaci: Mapped[str] = mapped_column(String(10))
    fosfor_ihtiyaci: Mapped[str] = mapped_column(String(10))
    potasyum_ihtiyaci: Mapped[str] = mapped_column(String(10))
    iyilestirmeler: Mapped[list] = mapped_column(JSON, default=list)  # IYILESTIRME_KODLARI listesinden
    miktarlar_kg_da: Mapped[dict | None] = mapped_column(JSON)  # {"N": 8.0, ...}; sınırlar onaylanana kadar NULL
    guven: Mapped[float] = mapped_column(Float)  # 0–1
    uzmana_danis: Mapped[bool] = mapped_column(Boolean, default=True)
    aciklama: Mapped[str | None] = mapped_column(Text)

    ornek: Mapped[ToprakOrnegi] = relationship(back_populates="oneriler")
    model_surumu: Mapped[ModelSurumu | None] = relationship(back_populates="oneriler")
    geri_bildirimler: Mapped[list["GeriBildirim"]] = relationship(back_populates="oneri", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint(check_ifadesi("kaynak", KAYNAKLAR), name="ck_oneri_kaynak"),
        CheckConstraint(check_ifadesi("azot_ihtiyaci", IHTIYAC_SINIFLARI), name="ck_oneri_azot"),
        CheckConstraint(check_ifadesi("fosfor_ihtiyaci", IHTIYAC_SINIFLARI), name="ck_oneri_fosfor"),
        CheckConstraint(check_ifadesi("potasyum_ihtiyaci", IHTIYAC_SINIFLARI), name="ck_oneri_potasyum"),
        CheckConstraint("guven BETWEEN 0 AND 1", name="ck_oneri_guven"),
        Index("ix_oneri_ornek", "ornek_id"),
    )


class GeriBildirim(Taban):
    """Kullanıcının öneri hakkındaki geri bildirimi."""

    __tablename__ = "geri_bildirimler"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    oneri_id: Mapped[int] = mapped_column(ForeignKey("oneriler.id", ondelete="CASCADE"))
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    kaynak: Mapped[str] = mapped_column(String(10))
    sonuc: Mapped[str] = mapped_column(String(14))
    notlar: Mapped[str | None] = mapped_column(Text)

    oneri: Mapped[Oneri] = relationship(back_populates="geri_bildirimler")

    __table_args__ = (
        CheckConstraint(check_ifadesi("kaynak", KAYNAKLAR), name="ck_gb_kaynak"),
        CheckConstraint(check_ifadesi("sonuc", GERI_BILDIRIM_SONUCLARI), name="ck_gb_sonuc"),
        # Yeniden eğitim eşiği "son eğitimden sonraki geri bildirim sayısı"na bakar
        Index("ix_gb_olusturma", "olusturma"),
    )


class HasatSonucu(Taban):
    """Hasat verimi. Öneri uygulanan parselin yanında varsa kontrol parseli de girilir."""

    __tablename__ = "hasat_sonuclari"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ornek_id: Mapped[int] = mapped_column(ForeignKey("toprak_ornekleri.id", ondelete="CASCADE"))
    oneri_id: Mapped[int | None] = mapped_column(ForeignKey("oneriler.id", ondelete="SET NULL"))
    olusturma: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    kaynak: Mapped[str] = mapped_column(String(10))
    urun: Mapped[str] = mapped_column(String(60))
    sezon: Mapped[str | None] = mapped_column(String(40))
    verim_kg_da: Mapped[float] = mapped_column(Float)
    oneri_uygulandi: Mapped[bool] = mapped_column(Boolean)
    kontrol_verim_kg_da: Mapped[float | None] = mapped_column(Float)

    ornek: Mapped[ToprakOrnegi] = relationship(back_populates="hasatlar")

    __table_args__ = (
        CheckConstraint(check_ifadesi("kaynak", KAYNAKLAR), name="ck_hasat_kaynak"),
        CheckConstraint("verim_kg_da BETWEEN 0 AND 100000", name="ck_hasat_verim"),
        CheckConstraint("kontrol_verim_kg_da IS NULL OR kontrol_verim_kg_da BETWEEN 0 AND 100000", name="ck_hasat_kontrol"),
    )


class ModelOlayi(Taban):
    """Model yaşam döngüsü olay kaydı (5. adımda eklendi): kim, ne zaman, ne yaptı.

    olay: esik_tetikledi, egitim, karsilastirma, onay, red, geri_donus
    """

    __tablename__ = "model_olaylari"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tarih: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=simdi)
    olay: Mapped[str] = mapped_column(String(20))
    surum: Mapped[str | None] = mapped_column(String(40))
    kisi: Mapped[str] = mapped_column(String(80))  # "sistem" veya onaylayan kişinin adı
    aciklama: Mapped[str] = mapped_column(Text)
    ayrinti: Mapped[dict] = mapped_column(JSON, default=dict)

    __table_args__ = (
        CheckConstraint(check_ifadesi("olay", ("esik_tetikledi", "egitim", "karsilastirma", "onay", "red", "geri_donus")),
                        name="ck_olay_turu"),
        Index("ix_olay_tarih", "tarih"),
    )


class DozOnerisi(Taban):
    """Uzman onaylı 'ihtiyaç sınıfı → miktar' tablosu (kg/dönüm SAF BESİN; fosfor P2O5, potasyum K2O).

    Miktar yalnızca bu tablo VE guvenli_sinirlar aynı ürün ve besin için doluysa verilir;
    sonuç her zaman güvenli sınıra kırpılır. Öneride önce ilgili bölgenin satırı, yoksa "Tümü" kullanılır.
    (Bölge, uygulama zamanı ve birim 1 Aralık 2026'da doz şablonuyla uyum için eklendi.)
    """

    __tablename__ = "doz_onerileri"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    urun: Mapped[str] = mapped_column(String(60))
    bolge: Mapped[str] = mapped_column(String(30), default=TUM_BOLGELER)
    besin: Mapped[str] = mapped_column(String(5))
    sinif: Mapped[str] = mapped_column(String(10))
    kg_da: Mapped[float] = mapped_column(Float)
    birim: Mapped[str] = mapped_column(String(30), default=BIRIM)
    uygulama_zamani: Mapped[str | None] = mapped_column(String(200))
    kaynak_belge: Mapped[str] = mapped_column(Text)
    onaylayan: Mapped[str] = mapped_column(String(80))
    onay_tarihi: Mapped[date] = mapped_column(Date)

    __table_args__ = (
        CheckConstraint(check_ifadesi("besin", BESINLER), name="ck_doz_besin"),
        CheckConstraint(check_ifadesi("bolge", BOLGELER + (TUM_BOLGELER,)), name="ck_doz_bolge"),
        CheckConstraint(check_ifadesi("sinif", IHTIYAC_SINIFLARI[:3]), name="ck_doz_sinif"),
        CheckConstraint(check_ifadesi("birim", (BIRIM,)), name="ck_doz_birim"),
        CheckConstraint("kg_da >= 0 AND kg_da <= 100", name="ck_doz_deger"),
        CheckConstraint("length(trim(kaynak_belge)) > 0 AND length(trim(onaylayan)) > 0", name="ck_doz_zorunlu"),
        UniqueConstraint("urun", "bolge", "besin", "sinif", name="uq_doz_urun_bolge_besin_sinif"),
    )


class GuvenliSinir(Taban):
    """Uzman onaylı gübre aralığı (kg/dönüm, saf besin olarak).

    - ust_sinir_kg_da: GÜVENLİK sınırı; hiçbir önerilen miktar bunu aşamaz.
    - alt_sinir_kg_da: isteğe bağlı kontrol değeri; doz tablosundaki miktar bunun altındaysa öneriye
      "uzman tablosunu kontrol edin" notu düşülür (miktar yükseltilmez).
    - bolge: 7 bölgeden biri ya da "Tümü". Öneride önce ilgili bölgenin satırı, yoksa "Tümü" kullanılır.
    Bu tablo boşken sistem miktar vermez. Her satırda kaynak, onaylayan ve onay tarihi zorunludur.
    (Bölge ve alt sınır 1 Aralık 2026'da uzman şablonuyla uyum için eklendi.)
    """

    __tablename__ = "guvenli_sinirlar"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    urun: Mapped[str] = mapped_column(String(60))
    bolge: Mapped[str] = mapped_column(String(30), default=TUM_BOLGELER)
    besin: Mapped[str] = mapped_column(String(5))
    alt_sinir_kg_da: Mapped[float | None] = mapped_column(Float)
    ust_sinir_kg_da: Mapped[float] = mapped_column(Float)
    birim: Mapped[str] = mapped_column(String(30), default=BIRIM)
    kaynak_belge: Mapped[str] = mapped_column(Text)
    onaylayan: Mapped[str] = mapped_column(String(80))
    onay_tarihi: Mapped[date] = mapped_column(Date)

    __table_args__ = (
        CheckConstraint(check_ifadesi("besin", BESINLER), name="ck_sinir_besin"),
        CheckConstraint(check_ifadesi("bolge", BOLGELER + (TUM_BOLGELER,)), name="ck_sinir_bolge"),
        CheckConstraint(check_ifadesi("birim", (BIRIM,)), name="ck_sinir_birim"),
        CheckConstraint("ust_sinir_kg_da > 0 AND ust_sinir_kg_da <= 100", name="ck_sinir_deger"),
        CheckConstraint("alt_sinir_kg_da IS NULL OR (alt_sinir_kg_da >= 0 AND alt_sinir_kg_da <= ust_sinir_kg_da)",
                        name="ck_sinir_alt"),
        CheckConstraint("length(trim(kaynak_belge)) > 0 AND length(trim(onaylayan)) > 0", name="ck_sinir_zorunlu"),
        UniqueConstraint("urun", "bolge", "besin", name="uq_sinir_urun_bolge_besin"),
    )
