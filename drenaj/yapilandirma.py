"""Yollar, analiz parametreleri ve CAD katman sınıflandırması.

Altyapı sınıflandırması mevcut QGIS projesindeki (Bilecik_Drenaj.qgz) katman
filtrelerinin birebir karşılığıdır; yalnızca CAD katman adlarına dayanır.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

KOD_KOKU = Path(__file__).resolve().parents[1]
# Veri ve çıktı kökü: --proje-koku seçeneği veya DRENAJ_PROJE_KOKU ortam değişkeni; yoksa kod kökü.
PROJE_KOKU = Path(os.environ.get("DRENAJ_PROJE_KOKU") or KOD_KOKU).resolve()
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
BINA_KLASORU = VERI / "bina"          # bina taban alanları: Netcad .NCZ (belediye) veya gpkg/shp
BORU_KLASORU = VERI / "borular"       # öznitelikli yağmur suyu boru envanteri (shp veya zip içinde shp)
OSM_KLASORU = VERI / "osm"            # HOT OSM export zip'leri (yol, eğitim, sağlık)
JEOIT_KLASORU = VERI / "jeoit"        # EGM2008 jeoit ızgarası (PROJ CDN: us_nga_egm08_25.tif)
MEVCUT_QGIS_PROJESI = PROJE_KOKU / "Bilecik_Drenaj.qgz"

OSM_DOSYALARI = {"yol": "hotosm_tur_roads_osm_shp.zip",
                 "egitim": "hotosm_tur_education_facilities_osm_shp.zip",
                 "saglik": "hotosm_tur_health_facilities_osm_shp.zip"}
JEOIT_DOSYASI = "us_nga_egm08_25.tif"
# Boru envanteri alan eşlemesi: iç ad -> kaynak alan adı (çap mm, boy m, eğim %, akar kotları m ortometrik)
BORU_ALANLARI = {"cap_mm": "Boru_Capi", "boy_m": "Boru_Boyu", "egim_yuzde": "Egim",
                 "giris_kot_m": "Giris_Kot", "cikis_kot_m": "Cikis_Kot"}

# CAD çizimlerinin CRS'i: aday hipotezler. Seçim, V01 hipotez testiyle (dogrulama.cad_crs_testi)
# her çalıştırmada yapılır; CAD_CRS beklenen (sıfır) hipotezdir.
CAD_CRS = "EPSG:5254"                      # TUREF / TM30
CAD_CRS_ADAYLARI = ("EPSG:5254", "EPSG:2320")   # TUREF/TM30, ED50/TM30
ANALIZ_CRS = "EPSG:32635"  # WGS 84 / UTM 35N (DEM'in yerel CRS'i; raster yeniden örneklenmez)

CALISMA_ALANI = {"dosya": "SNR_PLAN.gpkg", "katman": "poligon", "secim": "en_buyuk"}

# Netcad bina dosyası katmanları
NCZ_KATMANLARI = {"bina": ("Z_YAPI_PL",), "resmi_kurum": ("RESMI_KURUM",), "plan_siniri": ("SNR_PLANONAMA",),
                  "etiket": ("YAZI", "RESMI_KURUM")}

# OSM sınıfları
ARAC_YOLU_SINIFLARI = ("motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential",
                       "living_street", "service", "motorway_link", "trunk_link", "primary_link", "secondary_link",
                       "tertiary_link", "road")
TESIS_SINIFLARI = {
    # kategori: (veri kümesi, amenity değerleri, healthcare değerleri, building değerleri)
    "egitim": ("egitim", ("school", "kindergarten", "university", "college"), (), ("school", "university", "kindergarten", "college")),
    "saglik": ("saglik", ("hospital", "clinic", "doctors", "dentist"), ("hospital", "clinic", "centre", "doctor", "dentist"), ("hospital",)),
    "eczane": ("saglik", ("pharmacy",), ("pharmacy",), ()),
}


@dataclass
class Parametreler:
    esikler_ha: tuple = (0.5, 2.5, 5.0)
    kaba_cozunurluk_m: float = 90.0         # havza tabanlı alan seçimi için
    alan_tamponu_m: float = 2000.0          # analiz alanı (domain) tamponu
    pencere_tamponu_m: float = 1000.0       # vektörleştirme penceresi = çalışma alanı + tampon
    min_egim_derece: float = 0.01           # Wang & Liu minimum eğim
    kirma_min_derinlik_m: float = 5.0       # bu derinlikten büyük çöküntüler kırılır (Lindsay 2016)
    kirma_max_yol_hucre: int = 2000         # kırma yolu üst sınırı (hücre)
    kirma_duyarlilik_m: tuple = (2.5, 10.0)  # V08 duyarlılık analizi için alternatif kırma derinlikleri
    yakinlik_esikleri_m: tuple = (15.0, 30.0, 60.0, 100.0)
    kararlilik_esigi_m: float = 30.0        # 1 hücre: senaryo kararlılık sınıflaması
    kapsama_tamponu_m: float = 100.0        # altyapı kapsama alanı (karşılaştırma alanı)
    nokta_tekil_tolerans_m: float = 0.5
    aykiri_mesafe_m: float = 5000.0         # çalışma alanına bu mesafeden uzak CAD öğesi = aykırı
    harita_dpi: int = 300
    # --- V01 CRS hipotez testi (ön kayıtlı ölçütler)
    crs_ornek_araligi_m: float = 5.0        # yağmur suyu hatları bu aralıkla örneklenir
    crs_bina_ici_maks_yuzde: float = 2.0    # kabul: örnek noktaların bina içinde kalma oranı
    crs_osm_medyan_maks_m: float = 5.0      # kabul: OSM araç yollarına medyan mesafe
    crs_plan_cakisma_maks_m: float = 0.01   # SNR_PLAN ↔ Netcad plan onama sınırı köşe sapması
    crs_kaydirma_arama_m: int = 30          # artık kayma ızgara araması (±m)
    # --- V03 düşey datum testi
    boru_gomulme_makul_m: tuple = (0.5, 10.0)   # yağmur suyu borusu akar kotu derinliği makul aralığı
    # --- V04/V05/V08 kabul ölçütleri
    jeoit_d8_uyum_min: float = 0.99
    jeoit_jaccard_min: float = 0.98
    dem_kaynak_p99_maks_m: float = 0.5
    kirma_jaccard_min: float = 0.90
    # --- V07 eğim-alan analizi
    sa_kutu_log10: float = 0.1              # log10(A) kutu genişliği
    sa_min_hucre_kutu: int = 30             # kutu başına en az hücre
    sa_bootstrap: int = 200                 # kırılma noktası güven aralığı için yeniden örnekleme
    # --- V10/V11
    boru_cad_esleme_m: float = 1.0
    menfez_yol_esigi_m: float = 10.0
    # --- maruziyet
    tesis_etiket_esleme_m: float = 50.0     # Netcad yazı etiketi → resmi kurum poligonu
    yol_tamponu_m: float = 15.0             # kentsel gerçekçilik: yol koridoru genişliği (yarı)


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

# Veri bekleyen girdiler (ekipten beklenenler). Bina ve CRS teyidi v2.0'da karşılandı
# (Netcad bina dosyası + CRS hipotez testi); ekip senaryolarının durumu çalışma anında yeniden denetlenir.
BEKLENEN_VERILER = [
    ("Altyapılar XREF", "GüneyHat-1/2/3 ve KuzeyHat-3 'Altyapılar' çizimleri (mevcut kanalizasyon, su vb.)", "veriler/CAD/"),
    ("Kuzey Hat-1 ve 2", "Kuzey hatlarının proje çizimleri", "veriler/CAD/"),
    ("Farklı ekip senaryoları", "senaryo_1-3 içerik olarak farklı dosyalar ve sınıf değerlerinin anlamı", "veriler/raster_kaynak/Egim_ve_Drenaj_Yollari/"),
    ("12,5 m DEM", "Ekibin bahsettiği 12,5 m DEM", "veriler/"),
    ("DEM ürün meta verisi", "Kaynak ürün adı, sürümü ve edinme tarihi (düşey datum ampirik olarak belirlendi)", "-"),
    ("Kat adedi", "Netcad 'Z_KAT_ADEDI' yazıları boş; bina kat adedi/kullanım bilgisi", "veriler/bina/"),
]


def klasorleri_olustur() -> None:
    for k in KLASORLER.values():
        k.mkdir(parents=True, exist_ok=True)
