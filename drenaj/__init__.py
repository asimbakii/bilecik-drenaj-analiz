"""Bilecik Drenaj Analiz Motoru (modüler monolit).

Akış ``main.py`` tarafından yönetilir; her alt modül tek bir aşamadan sorumludur:

    ortam        -> QGIS/GDAL/PROJ çalışma ortamının hazırlanması
    yapilandirma -> yollar, parametreler, CAD katman sınıflandırması
    kayit        -> günlük (log), SHA-256, provenans, adım durumları
    kesif        -> veri keşfi ve doğrulama
    crs_geometri -> CRS ve geometri kontrolü, çalışma kopyaları
    dem          -> DEM ön işleme (havza tabanlı alan, Wang & Liu doldurma)
    hidroloji    -> D8, akış birikimi, eşikler, Strahler, vektörleştirme
    senaryolar   -> 0,5 / 2,5 / 5 ha senaryolarının üretilmesi
    altyapi      -> altyapı / kanalizasyon / bina karşılaştırmaları
    kararlilik   -> senaryo kararlılık analizi ve ekip senaryosu karşılaştırması
    kalite       -> kalite kontrol
    tablolar     -> CSV / Excel çıktıları
    haritalar    -> 300 DPI haritalar ve grafikler
    rapor        -> akademik PDF rapor
    qgis_proje   -> analiz QGIS projesi (.qgz) ve GeoPackage
"""

__version__ = "1.0.0"
MOTOR_ADI = "Bilecik Drenaj Analiz Motoru"
