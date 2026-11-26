"""Yollar, analiz parametreleri ve CAD katman sınıflandırması.

Altyapı sınıflandırması mevcut QGIS projesindeki (Bilecik_Drenaj.qgz) katman
filtrelerinin birebir karşılığıdır; yalnızca CAD katman adlarına dayanır.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

PROJE_KOKU = Path(__file__).resolve().parents[1]
VERI = PROJE_KOKU / "veriler"
CIKTI = PROJE_KOKU / "ciktilar"

KLASORLER = {
    "qgis": CIKTI / "qgis",
    "raster": CIKTI / "qgis" / "rasterler",
    "tablo": CIKTI / "tablolar",
    "harita": CIKTI / "haritalar",
    "grafik": CIKTI / "grafikler",
    "rapor": CIKTI / "rapor",
    "kayit": CIKTI / "kayitlar",
    "calisma": CIKTI / "_calisma",          # çalışma kopyaları ve ara ürünler
    "kopya": CIKTI / "_calisma" / "girdi_kopyalari",
}

# ----------------------------------------------------------------- girdiler
DEM_CALISMA = VERI / "dem_utm35_30m.tif"                      # 30 m, EPSG:32635
DEM_ORIJINAL = VERI / "raster_kaynak" / "Bilecik_dem" / "dem"  # 1", EPSG:4326 (ArcGrid)
EKIP_SENARYO_KLASORU = VERI / "raster_kaynak" / "Egim_ve_Drenaj_Yollari"
EKIP_SENARYOLARI = ["senaryo_1", "senaryo_2", "senaryo_3"]
EKIP_EGIM = "egim"
CAD_KLASORU = VERI / "CAD_calisma_TUREF_TM30"
CAD_ORIJINAL_KLASORU = VERI / "CAD"
BINA_KLASORU = VERI / "bina"          # bina verisi geldiğinde buraya konur (gpkg/shp)
MEVCUT_QGIS_PROJESI = PROJE_KOKU / "Bilecik_Drenaj.qgz"

CAD_CRS = "EPSG:5254"     # TUREF / TM30 - GEÇİCİ çalışma varsayımı
ANALIZ_CRS = "EPSG:32635"  # WGS 84 / UTM 35N (DEM'in yerel CRS'i; raster yeniden örneklenmez)

CALISMA_ALANI = {"dosya": "SNR_PLAN.gpkg", "katman": "poligon", "secim": "en_buyuk"}


@dataclass
class Parametreler:
    esikler_ha: tuple = (0.5, 2.5, 5.0)
    kaba_cozunurluk_m: float = 90.0         # havza tabanlı alan seçimi için
    alan_tamponu_m: float = 2000.0          # analiz alanı (domain) tamponu
    pencere_tamponu_m: float = 1000.0       # vektörleştirme penceresi = çalışma alanı + tampon
    min_egim_derece: float = 0.01           # Wang & Liu minimum eğim
    kirma_min_derinlik_m: float = 5.0       # bu derinlikten büyük çöküntüler kırılır (Lindsay 2016)
    kirma_max_yol_hucre: int = 2000         # kırma yolu üst sınırı (hücre)
    yakinlik_esikleri_m: tuple = (15.0, 30.0, 60.0, 100.0)
    kararlilik_esigi_m: float = 30.0        # 1 hücre: senaryo kararlılık sınıflaması
    kapsama_tamponu_m: float = 100.0        # altyapı kapsama alanı (karşılaştırma alanı)
    nokta_tekil_tolerans_m: float = 0.5
    aykiri_mesafe_m: float = 5000.0         # çalışma alanına bu mesafeden uzak CAD öğesi = aykırı
    harita_dpi: int = 300


@dataclass
class AltyapiTanimi:
    sinif: str              # yagmursuyu_hatti | rogar | izgara | kanalizasyon | menfez_olasi
    hat: str
    dosya: str
    katman: str             # GeoPackage katmanı (cizgi/poligon/blok_ekleme/nokta)
    cad_katmanlari: tuple
    guven: str = "orta"     # orta | belirsiz (yalnızca katman adına dayalı)


HATLAR = {
    "GH1": "02-GuneyHat-1PlnPrf.gpkg",
    "GH2": "02-Guney_Hat-2Pln.gpkg",
    "GH3": "03-Guney_Hat-3Pln.gpkg",
    "KH3": "02-KuzeyHat-3PlnPrf.gpkg",
}
HAT_ADLARI = {"GH1": "Güney Hat-1", "GH2": "Güney Hat-2", "GH3": "Güney Hat-3", "KH3": "Kuzey Hat-3"}

SINIF_ADLARI = {
    "yagmursuyu_hatti": "Yağmur suyu hattı",
    "rogar": "Rögar / baca",
    "izgara": "Yağmur suyu ızgarası",
    "kanalizasyon": "Mevcut kanalizasyon hattı",
    "menfez_olasi": "Menfez (olası)",
    "bina": "Bina",
}

ALTYAPI: list[AltyapiTanimi] = [
    # --- yağmur suyu hatları (proje: "Altyapı Ağı / Yağmur Suyu Hatları")
    AltyapiTanimi("yagmursuyu_hatti", "GH1", HATLAR["GH1"], "cizgi", ("BORU_MERKEZ", "TreAltı_Dre_Baca_Kollektör")),
    AltyapiTanimi("yagmursuyu_hatti", "GH2", HATLAR["GH2"], "cizgi", (
        "Kısım 1 - 1.Kademe YagmurSuyu Mecrası", "Kısım 1 - IZGARA - IZGARA BAGLANTI",
        "Kısım 2 - 1.Kademe YagmurSuyu Mecrası", "Kısım 2 - IZGARA - IZGARA BAGLANTI")),
    AltyapiTanimi("yagmursuyu_hatti", "GH3", HATLAR["GH3"], "cizgi", (
        "Kısım 1 - 1.Kademe YagmurSuyu Mecrası", "Kısım 2 - 1.Kademe YagmurSuyu Mecrası")),
    AltyapiTanimi("yagmursuyu_hatti", "KH3", HATLAR["KH3"], "cizgi", (
        "60x40_Izgaralı_Baca_Kollektör", "Mevcut_Baca_Bağlantı_Kollektör", "Pipe_Center", "TreAltı_Dre_Baca_Kollektör")),
    # --- rögarlar (proje: "Altyapı Ağı / Rögarlar")
    AltyapiTanimi("rogar", "GH1", HATLAR["GH1"], "blok_ekleme", ("Drainage", "TreAltı_Drenaj_Bacası")),
    AltyapiTanimi("rogar", "GH2", HATLAR["GH2"], "blok_ekleme", ("Manhole_Circular",)),
    AltyapiTanimi("rogar", "GH2", HATLAR["GH2"], "poligon", ("Kısım 1 - Şütlü Baca",)),
    AltyapiTanimi("rogar", "GH3", HATLAR["GH3"], "blok_ekleme", ("Manhole_Circular",)),
    AltyapiTanimi("rogar", "GH3", HATLAR["GH3"], "poligon", ("Kısım 1 - Şütlü Baca",)),
    AltyapiTanimi("rogar", "KH3", HATLAR["KH3"], "blok_ekleme", ("TreAltı_Drenaj_Bacası",)),
    # --- ızgaralar (proje: "Altyapı Ağı / Izgaralar"); GH3 çizgileri poligon sınırlarının
    #     tekrarı olduğundan yalnızca poligonlar kullanılır
    AltyapiTanimi("izgara", "GH2", HATLAR["GH2"], "cizgi", ("Kısım 1 - YagmurSuyu Izgarası",)),
    AltyapiTanimi("izgara", "GH3", HATLAR["GH3"], "poligon", (
        "Kısım 1 - Hesaba Giren Izgaralar", "Kısım 1 - Kavşak ve Yol Agızlarına Fazladan Atılmış Izgaralar",
        "Kısım 1 - YagmurSuyu Izgarası", "Kısım 2 - Hesaba Giren Izgaralar")),
    AltyapiTanimi("izgara", "KH3", HATLAR["KH3"], "blok_ekleme", ("60x40_Izgaralı_Baca",)),
    # --- kanalizasyon (yalnızca CAD'de çizili parçalar; asıl ağ eksik XREF'lerde)
    AltyapiTanimi("kanalizasyon", "GH1", HATLAR["GH1"], "cizgi", ("Waste_Water_Existing_Line",)),
    AltyapiTanimi("kanalizasyon", "KH3", HATLAR["KH3"], "cizgi", ("Waste_Water_Existing_Line",)),
    # --- menfez (olası) - proje: "Doğrulama Bekleyen / Menfezler"
    AltyapiTanimi("menfez_olasi", "GH1", HATLAR["GH1"], "cizgi", ("COLUVERT CONCRETE",), "belirsiz"),
    AltyapiTanimi("menfez_olasi", "KH3", HATLAR["KH3"], "cizgi", ("COLUVERT CONCRETE",), "belirsiz"),
]

CIZGI_SINIFLARI = ("yagmursuyu_hatti", "kanalizasyon", "menfez_olasi")
NOKTA_SINIFLARI = ("rogar", "izgara")

# Veri bekleyen girdiler (ekipten beklenenler)
BEKLENEN_VERILER = [
    ("Bina", "Bina taban alanları (Bilecik-imar / Alım XREF'leri)", "veriler/bina/*.gpkg|*.shp"),
    ("Altyapılar XREF", "GüneyHat-1/2/3 ve KuzeyHat-3 'Altyapılar' çizimleri (mevcut kanalizasyon, su vb.)", "veriler/CAD/"),
    ("Kuzey Hat-1 ve 2", "Kuzey hatlarının proje çizimleri", "veriler/CAD/"),
    ("Üç farklı ekip senaryosu", "senaryo_1-3 bayt bayt aynı; farklı dosyalar bekleniyor", "veriler/raster_kaynak/Egim_ve_Drenaj_Yollari/"),
    ("12,5 m DEM", "Ekibin bahsettiği 12,5 m DEM", "veriler/"),
    ("CRS teyidi", "DWG'lerin gerçek koordinat sistemi (TUREF/TM30 varsayım)", "-"),
]


def klasorleri_olustur() -> None:
    for k in KLASORLER.values():
        k.mkdir(parents=True, exist_ok=True)
