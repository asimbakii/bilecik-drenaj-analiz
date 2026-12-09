# Değişiklik Günlüğü

## [2.0.0] - 2026-12-09

### Eklendi
- **Varsayım kaydı** (`drenaj/varsayimlar.py`): V01–V18. Her varsayım için ifade, ön kayıtlı kabul ölçütü, otomatik durum,
  sayısal kanıt, etki ve ele alınış tutulur. Çıktılar: `varsayim_kaydi.csv/.json`, provenans ve rapor bölümü.
- **Doğrulama testleri** (`drenaj/dogrulama.py`):
  - V01/V06: plan sınırı özdeşliği (Netcad ↔ SNR_PLAN), aday CRS hipotez testi (bina içi oranı + OSM mesafesi), ±30 m artık kayma araması.
  - V02: TUREF dönem farkı üst sınırı.
  - V03: boru akar kotları + EGM2008 ile düşey datum testi.
  - V04: jeoit düzeltmesine duyarlılık. V05: DEM kaynağına sadakat. V08: kırma derinliği duyarlılığı.
- **Netcad NCZ okuyucu** (`drenaj/netcad_ncz.py`): katman tablosu, MPROJ projeksiyonu, alan ve yazı kayıtları, bütünlük ölçütleri.
- **Eğim–alan analizi** (`drenaj/esik_analizi.py`): roll-over, iki parçalı regresyon, ΔBIC, bootstrap güven aralığı.
- **Maruziyet modülü** (`drenaj/maruziyet.py`): bina, kritik tesis (OSM + Netcad), yol × akım yolu kesişimleri,
  kentsel gerçekçilik oranı, boru envanteri (V10), menfez testi (V11).
- **Yardımcı veri yükleyici** (`drenaj/ek_veri.py`): Netcad, OSM (`/vsizip/` + bbox önbelleği), boru envanteri, EGM2008.
- `--proje-koku` seçeneği ve `DRENAJ_PROJE_KOKU` ortam değişkeni.
- 3 harita (12–14), 3 grafik (g5–g7), 20 tablo, 6 GeoPackage katmanı, QGIS'te "Maruziyet ve Doğrulama Verileri" grubu.
- 9 yeni birim testi (toplam 27).

### Değişti
- CAD CRS artık sabit bir varsayım değil; V01 testiyle seçiliyor (Bilecik: EPSG:5254, DOĞRULANDI).
- `drenaj_*` katmanlarında `kot_bas_m` / `kot_son_m` ortometrik (EGM2008); elipsoidal değerler `kot_*_elipsoidal_m` alanlarında.
- Rapor, günlük ve durum metinlerindeki sabit iddialar ("geçici varsayım", "1/3 benzersiz", "(GH1, KH3)", "4 hat",
  "OSM'e 1,4–4,7 m", "deniz ≈37 m") veriden üretilen ifadelerle değiştirildi.
- Vektör/raster tutarlılık denetimi hücre boyutunu sabit 30 m yerine DEM'den okuyor.
- `BEKLENEN_VERILER` güncellendi: bina ve CRS teyidi karşılandı; kat adedi ve DEM ürün meta verisi eklendi.

### Düzeltildi
- `--proje-koku` kullanıldığında provenans ve günlük yollarının `relative_to` hatası.
