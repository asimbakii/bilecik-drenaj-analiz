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
    netcad_ncz   -> Netcad NCZ ikili dosya okuyucusu (bina, plan sınırı, projeksiyon)
    ek_veri      -> Netcad, OSM, boru envanteri ve EGM2008 jeoit verilerinin yüklenmesi
    varsayimlar  -> varsayım kaydı (V01-V18): ifade, ön kayıtlı ölçüt, durum, kanıt
    dogrulama    -> varsayım sınamaları (CRS, düşey datum, jeoit, DEM kaynağı, kırma eşiği)
    esik_analizi -> eğim-alan analizi (eşik seçiminin ampirik temeli)
    maruziyet    -> bina, kritik tesis, yol kesişimi, kentsel gerçekçilik, boru envanteri
"""

__version__ = "2.0.0"
MOTOR_ADI = "Bilecik Drenaj Analiz Motoru"
