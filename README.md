# Bilecik Drenaj Analiz Motoru

Bilecik şehir merkezi için **DEM tabanlı drenaj ağı senaryolarını** üreten, **Strahler** yöntemiyle sınıflandıran ve
**yağmur suyu altyapısı (CAD), kanalizasyon ve bina** verileriyle mekânsal olarak karşılaştıran, tek komutla
çalışan akademik CBS analiz motoru.

> Yağış, sızma ve hidrodinamik taşkın simülasyonu **kapsam dışıdır**; sonuçlar yalnızca topografik akım yollarını ifade eder.

## İçindekiler
- [Ne yapar?](#ne-yapar)
- [Mimari](#mimari)
- [Gereksinimler](#gereksinimler)
- [Veri klasörü yapısı](#veri-klasörü-yapısı)
- [Çalıştırma](#çalıştırma)
- [Çıktılar](#çıktılar)
- [QGIS'te kullanım](#qgiste-kullanım)
- [ArcGIS Pro'da kullanım](#arcgis-proda-kullanım)
- [Yöntem özeti](#yöntem-özeti)
- [Parametreler](#parametreler)
- [Testler](#testler)
- [Sınırlılıklar](#sınırlılıklar)
- [Kaynakça](#kaynakça)
- [Lisans](#lisans)

## Ne yapar?

Uçtan uca tek iş akışı (`main.py`):

1. **Veri keşfi ve doğrulama**: tüm girdilerin envanteri, SHA-256 özetleri, özdeş dosya tespiti
2. **CRS ve geometri kontrolü**: çalışma kopyaları; boş, geçersiz, aykırı ve yinelenen CAD öğeleri
3. **DEM ön işleme**: havza tabanlı analiz alanı seçimi, hibrit kırma + doldurma koşullandırması
4. **Drenaj senaryoları**: 0,5 / 2,5 / 5 ha katkı alanı eşikleri (gerçek elipsoidal hücre alanıyla)
5. **Strahler sınıflandırması** ve Horton çatallanma oranları
6. **Altyapı karşılaştırması**: yağmur suyu hattı, rögar, ızgara, menfez, kanalizasyon ve bina; mesafe, kesişim ve tampon analizi
7. **Senaryo kararlılık analizi**: öğe kararlılığı, Strahler kayması, DEM yöntemine duyarlılık, ekip senaryosu karşılaştırması
8. **Kalite kontrol**: kütle dengesi, döngü, iç çukur, iç içelik, geometri ve CRS denetimleri, orijinal veri bütünlüğü
9. **Akademik çıktılar**: QGIS projesi, GeoPackage, CSV/Excel, 300 DPI haritalar, PDF rapor, provenans JSON/LOG
10. **QGIS doğrulaması**: üretilen proje yeniden açılır; katman geçerliliği, sayımlar ve CRS denetlenir

Her aşama **BAŞARILI / KISMEN TAMAMLANDI / VERİ BEKLİYOR / HATA / ATLANDI** durumlarından biriyle raporlanır.
Eksik veri için modüller hazırdır ama sonuç üretilmiş gibi gösterilmez.
Örneğin bina verisi `veriler/bina/` klasörüne konulduğunda bina analizi otomatik olarak çalışır.

**Kurallar**: Orijinal veriler ve mevcut QGIS projesi hiçbir zaman değiştirilmez. Analiz çalışma kopyaları üzerinde yapılır
ve bütünlük çalıştırma sonunda SHA-256 ile denetlenir. Kaynak rasterların yanına `.aux.xml` yazılmaz.

## Mimari

Modüler monolit: tek süreç, tek orkestratör, aşama başına bir modül.

```
main.py                  # orkestrasyon, adım durumları, provenans
drenaj/
  ortam.py               # QGIS/GDAL/PROJ ortamı (macOS + Windows otomatik)
  yapilandirma.py        # yollar, parametreler, CAD katman sınıflandırması
  kayit.py               # log, SHA-256, kalite kontrol kayıtları
  kesif.py               # 1  veri keşfi
  crs_geometri.py        # 2  CRS/geometri, çalışma kopyaları
  dem.py                 # 3  DEM ön işleme
  hidroloji.py           #    çekirdek algoritmalar (saf numpy, birim testli)
  senaryolar.py          # 4-5 senaryolar + Strahler
  altyapi.py             # 6  altyapı / kanalizasyon / bina
  kararlilik.py          # 7  kararlılık
  kalite.py              # 8  kalite kontrol
  tablolar.py            # 9  CSV + Excel
  haritalar.py           # 9  haritalar + grafikler
  rapor.py               # 9  akademik PDF rapor
  qgis_proje.py          # 9  GeoPackage + .qgz + A3 yerleşim
testler/                 # unittest (pytest gerekmez)
vendor/                  # openpyxl (saf Python, Excel çıktısı için)
```

## Gereksinimler

- **QGIS 3.34+** (3.44 ile test edildi). Motor, QGIS'in kendi Python yorumlayıcısıyla çalışır.
  QGIS'in Python'unda numpy, scipy, pandas, geopandas, shapely, pyproj, rasterio, matplotlib, GDAL ve PyQt5 hazır gelir.
- Excel çıktısı için `openpyxl` repoda `vendor/` altında bulunur; ayrıca kurulum gerekmez.
- Harici internet erişimi gerekmez.

## Veri klasörü yapısı

Veriler boyut ve lisans nedeniyle repoda **yoktur**. Repoyu klonladıktan sonra proje kök dizininde aşağıdaki yapıyı oluşturun:

```
veriler/
  dem_utm35_30m.tif                      # Çalışma DEM'i, EPSG:32635, 30 m (zorunlu)
  raster_kaynak/
    Bilecik_dem/dem/ ... info/           # Orijinal DEM (ArcGrid, EPSG:4326)
    Egim_ve_Drenaj_Yollari/              # Ekip senaryoları: senaryo_1..3, egim, info/ (ArcGrid)
  CAD/                                   # Orijinal DWG'ler (yalnızca envanter/SHA-256 için)
  CAD_calisma_TUREF_TM30/                # ODA+GDAL ile dönüştürülmüş, EPSG:5254 tanımlı GeoPackage'lar (zorunlu)
    02-GuneyHat-1PlnPrf.gpkg  02-Guney_Hat-2Pln.gpkg  03-Guney_Hat-3Pln.gpkg
    02-KuzeyHat-3PlnPrf.gpkg  SNR_PLAN.gpkg
  CAD_donusturulmus/oda_gpkg/            # katman_envanteri.csv, eksik_xref.csv
  bina/                                  # (isteğe bağlı) bina taban alanları .gpkg/.shp; CRS tanımlı olmalı
```

ArcGrid rasterlarında klasör adları ASCII ve boşluksuz olmalı, `info/` klasörü ayrılmamalıdır.
Farklı veri setleri için yollar ve CAD katman eşlemesi `drenaj/yapilandirma.py` dosyasından değiştirilir.

## Çalıştırma

**macOS**
```bash
/Applications/QGIS.app/Contents/MacOS/python main.py --test
```

**Windows** (OSGeo4W Shell veya QGIS kurulumundaki Python ile)
```bat
"C:\Program Files\QGIS 3.44\bin\python-qgis.bat" main.py --test
```

**Linux**
```bash
python3 main.py --test        # QGIS'in Python bağlamaları sistemde kurulu olmalı
```

| Seçenek | Açıklama |
|---|---|
| `--test` | Önce birim testlerini çalıştırır, başarısızsa durur |
| `--yeniden` | DEM önbelleğini yok sayar, ön işlemeyi baştan yapar |
| `--qgis-yok` | QGIS projesi ve yerleşimi üretmez (GeoPackage, tablolar, harita ve rapor yine üretilir) |

Kurulum macOS'ta otomatik bulunur. Farklı bir QGIS kurulumu için `QGIS_PREFIX` ortam değişkeni ayarlanabilir.
Süre yaklaşık 2–3 dakikadır; DEM önbelleği varken yaklaşık 1,5 dakikadır.

## Çıktılar

Tüm çıktılar `ciktilar/` altına yazılır:

| Klasör | İçerik |
|---|---|
| `qgis/` | `Bilecik_Drenaj_Analiz.qgz` (göreli yollar), `analiz_sonuclari.gpkg`, `rasterler/*.tif` |
| `tablolar/` | 19 CSV + `Bilecik_Drenaj_Analiz_Tablolari.xlsx`: senaryo istatistikleri, Strahler uzunlukları, kesişim ve yakınlık, kararlılık, kalite kontrol |
| `haritalar/` | 300 DPI PNG + PDF: lejantlı, ölçek çubuklu, kuzey oklu 10 harita ve QGIS A3 yerleşimi |
| `grafikler/` | Strahler uzunlukları, Horton grafiği, mesafe dağılımı, kararlılık |
| `rapor/` | `Bilecik_Drenaj_Akademik_Rapor.pdf`: metodoloji, parametreler, bulgular, kalite kontrol, sınırlılıklar, kaynakça |
| `kayitlar/` | `provenans.json` (kaynak SHA-256, algoritma sürümleri, işlem kaydı), `kalite_kontrol.json`, `durum_raporu.md/.json`, `islem_*.log` |
| `_calisma/` | Girdi kopyaları ve ara ürünler (önbellek; silinebilir) |

### Ölçüm çıktıları nerede?

Her ölçümün yazıldığı dosya aşağıda listelenmiştir. Yollar proje kök dizinine göredir. Tablolar hem CSV olarak
hem de `ciktilar/tablolar/Bilecik_Drenaj_Analiz_Tablolari.xlsx` içinde aynı adlı sayfada bulunur.

**Drenaj senaryoları ve Strahler**

| Ölçüm | Dosya |
|---|---|
| Senaryo eşikleri (ha, m², gerçek hücre eşdeğeri), toplam uzunluk, drenaj yoğunluğu, segment sayısı, maks. Strahler, kenar etkili uzunluk | `ciktilar/tablolar/senaryo_istatistikleri.csv` |
| Strahler sırasına göre uzunluk (km), segment sayısı, Horton akarsu sayısı | `ciktilar/tablolar/strahler_uzunluklari.csv` |
| Çatallanma oranları (Rb) | `ciktilar/tablolar/catallanma_oranlari.csv` |
| Segment bazında uzunluk, memba alanı, kot, eğim, kenar etkisi, kırma üzerinde olma | `ciktilar/tablolar/drenaj_segmentleri.csv` ve `ciktilar/qgis/analiz_sonuclari.gpkg` → `drenaj_S0_5ha`, `drenaj_S2_5ha`, `drenaj_S5ha` |
| Strahler rasterları | `ciktilar/qgis/rasterler/strahler_S0_5ha.tif`, `strahler_S2_5ha.tif`, `strahler_S5ha.tif` |
| Akış birikimi (ha, gerçek alan) | `ciktilar/qgis/rasterler/akis_birikimi_ha.tif` |
| Gerçek (elipsoidal) hücre alanı | `ciktilar/qgis/rasterler/hucre_alani_m2.tif` |

**Altyapı karşılaştırması (kesişim ve yakınlık)**

| Ölçüm | Dosya |
|---|---|
| Sınıf × hat × senaryo: medyan/P90 mesafe, net uzunluk, kesişim sayısı, 15/30/60/100 m tampon içi uzunluk ve oran | `ciktilar/tablolar/altyapi_yakinlik_kesisim.csv` |
| Öğe bazında mesafe, en yakın Strahler, kesişim sayısı, katkı alanı, kararlılık sınıfı | `ciktilar/tablolar/altyapi_oge_bazinda.csv` ve GeoPackage → `altyapi_*` katmanları |
| Akım yolu × hat kesişim noktaları (koordinat, Strahler, katkı alanı) | `ciktilar/tablolar/kesisim_noktalari.csv` ve GeoPackage → `kesisim_noktalari` |
| Kapsama alanındaki akım yollarının yağmur suyu hattına mesafesi (≤30 / 30–100 / >100 m) | `ciktilar/tablolar/akim_yolu_altyapi_karsilanma.csv` ve GeoPackage → `akim_yolu_altyapi_mesafesi_*` |
| CAD geometri denetimi (ham, yinelenen, aykırı, kullanılan öğe) | `ciktilar/tablolar/altyapi_geometri_denetimi.csv` |
| Bina karşılaştırması (yalnızca bina verisi varsa üretilir) | `ciktilar/tablolar/bina_karsilastirma.csv` ve GeoPackage → `bina_karsilastirma` |

**Senaryo kararlılığı**

| Ölçüm | Dosya |
|---|---|
| Öğe kararlılığı (3/3 yakın, eşiğe duyarlı, 0/3 uzak) | `ciktilar/tablolar/kararlilik_oge.csv` |
| Senaryolar arası mesafe aralığı ve değişim katsayısı | `ciktilar/tablolar/kararlilik_mesafe_duyarlilik.csv` |
| Aynı hücrede Strahler sırasının eşiğe göre kayması | `ciktilar/tablolar/kararlilik_strahler_kaymasi.csv` |
| DEM yöntemine duyarlılık (hibrit ve yalnız doldurma, Jaccard) | `ciktilar/tablolar/kararlilik_dem_yontemi.csv` |
| Ekip senaryosu ile örtüşme ve Spearman ρ | `ciktilar/tablolar/ekip_senaryosu_karsilastirma.csv` |
| Ekip sınıfı × model Strahler çapraz tablosu | `ciktilar/tablolar/ekip_sinif_strahler_capraz.csv` |

**DEM ön işleme, kalite kontrol ve provenans**

| Ölçüm | Dosya |
|---|---|
| Kırma yolları (maks. kazı, uzunluk, çöküntü derinliği) | `ciktilar/tablolar/dem_kirma_yollari.csv` ve GeoPackage → `dem_kirma_yollari` |
| DEM değişimi (koşullu − orijinal, m) | `ciktilar/qgis/rasterler/dem_degisim_m.tif` |
| Tüm kalite kontrol denetimleri ve sonuçları | `ciktilar/tablolar/kalite_kontrol.csv`, `ciktilar/kayitlar/kalite_kontrol.json` |
| Kullanılan parametreler | `ciktilar/tablolar/parametreler.csv` |
| Aşama durumları ve süreleri | `ciktilar/tablolar/adim_durumlari.csv`, `ciktilar/kayitlar/durum_raporu.md`, `durum_raporu.json` |
| Kaynak ve çıktı SHA-256 değerleri, algoritma sürümleri, işlem kaydı | `ciktilar/kayitlar/provenans.json` |
| Ayrıntılı işlem günlüğü | `ciktilar/kayitlar/islem_YYYYAAGG_SSDDSS.log` |

**Görsel çıktılar**

| Çıktı | Dosya |
|---|---|
| Haritalar (300 DPI, PNG + PDF) | `ciktilar/haritalar/01_…` – `11_qgis_yerlesim_A3_drenaj_altyapi` |
| Grafikler | `ciktilar/grafikler/g1_strahler_uzunluk`, `g2_horton`, `g3_mesafe_dagilimi`, `g4_kararlilik` |
| Akademik rapor | `ciktilar/rapor/Bilecik_Drenaj_Akademik_Rapor.pdf` (HTML kaynağı aynı klasörde) |

### GeoPackage katmanları (`analiz_sonuclari.gpkg`)

| Katman | Açıklama | Önemli alanlar |
|---|---|---|
| `calisma_alani`, `altyapi_kapsama_alani`, `analiz_alani_siniri` | Sınırlar | `alan_km2` |
| `drenaj_S0_5ha`, `drenaj_S2_5ha`, `drenaj_S5ha` | Akarsu segmentleri | `strahler`, `uzunluk_m`, `memba_alani_ha`, `egim_yuzde`, `kenar_etkisi`, `kirma_uzerinde` |
| `altyapi_yagmursuyu_hatti`, `altyapi_rogar`, `altyapi_izgara`, `altyapi_kanalizasyon`, `altyapi_menfez_olasi` | CAD altyapısı (EPSG:32635) | `mesafe_m_<senaryo>`, `en_yakin_strahler_<senaryo>`, `kesisim_<senaryo>`, `kararlilik_sinifi`, `katki_alani_ha` |
| `kesisim_noktalari` | Akım yolu × hat kesişimleri | `senaryo`, `strahler`, `katki_alani_ha` |
| `akim_yolu_altyapi_mesafesi_<senaryo>` | Kapsama alanındaki akım yolları | `yagmursuyu_mesafe_m`, `karsilanma` |
| `dem_kirma_yollari` | DEM kırma yolları | `maks_kazi_m`, `uzunluk_m` |

Tüm katmanlar **EPSG:32635 (WGS 84 / UTM 35N)** CRS'indedir.

## QGIS'te kullanım

### Hazır projeyi açmak
1. QGIS'te **Proje → Aç** ile `ciktilar/qgis/Bilecik_Drenaj_Analiz.qgz` dosyasını açın.
   Yollar görelidir; `ciktilar/qgis` klasörü bütün olarak taşınabilir.
2. Katman grupları:
   - **Çalışma Alanı**: plan sınırı, altyapı kapsama alanı, hidrolojik analiz alanı
   - **Altyapı Karşılaştırması**: yağmur suyu hatları, rögarlar, ızgaralar, menfezler, kesişimler, akım yolu → hat mesafesi
   - **Senaryo Kararlılığı**: altyapı öğeleri kararlılık sınıfına göre (Kararlı yakın / Eşiğe duyarlı / Kararlı uzak)
   - **Drenaj Senaryoları (Strahler)**: üç senaryo; vektör katmanlar sıraya göre renk ve kalınlıkla, ayrıca rasterlar
   - **DEM ve Kalite**: kırma yolları, DEM değişimi, akış birikimi, koşullandırılmış DEM, gerçek hücre alanı, D8 yönü
   - **Altlık**: gölgeli kabartma, isteğe bağlı uydu görüntüsü
3. Baskı için **Proje → Yerleşimler → "A3 - Drenaj ve Altyapı"** yerleşimini açıp **Dışa Aktar** (PDF/PNG) kullanın.

### Sık kullanılan işlemler
- **Belirli bir sıradan büyük akarsuları göstermek**: katmana sağ tıklayın → *Filtre* → `"strahler" >= 3`.
- **Akım yoluna yakın altyapıyı seçmek**: *Öznitelik tablosu* → *İfadeyle seç* → `"mesafe_m_S2_5ha" <= 30`.
- **Altyapıdan uzak akım yolları** (saha doğrulama adayları): `akim_yolu_altyapi_mesafesi_S0_5ha` katmanında
  `"karsilanma" = '>100 m: altyapıdan uzak'`.
- **Kendi projenize eklemek**: GeoPackage dosyasını Tarayıcı panelinden sürükleyin. Farklı CRS'deki projelerde QGIS anında dönüştürür.
- **Kritik kesişimler**: `kesisim_noktalari` katmanında `"katki_alani_ha" >= 5 AND "strahler" >= 3`.

## ArcGIS Pro'da kullanım

Analiz motoru QGIS altyapısını (Processing, PyQGIS) kullandığı için **analizin kendisi QGIS'in Python'uyla çalıştırılır**.
Üretilen tüm çıktılar açık formatlarda (GeoPackage, GeoTIFF, CSV, XLSX) olduğundan ArcGIS Pro'da doğrudan kullanılabilir.

### Katmanları eklemek
1. **Catalog** panelinde **Folders → Add Folder Connection** ile `ciktilar/qgis` klasörünü bağlayın.
2. `analiz_sonuclari.gpkg` dosyasını genişletin ve katmanları haritaya sürükleyin.
   ArcGIS Pro 2.x ve 3.x GeoPackage'ı doğrudan okur.
3. `rasterler/*.tif` dosyalarını (Strahler, akış birikimi, koşullandırılmış DEM vb.) aynı şekilde ekleyin.
4. Haritanın koordinat sistemini **WGS 1984 UTM Zone 35N (WKID 32635)** yapın: *Map Properties → Coordinate Systems*.

### Sembolojiyi kurmak
- **Strahler**: `drenaj_*` katmanı → *Symbology → Graduated Symbols* → alan `strahler`, yöntem *Manual Interval*,
  aralıklar 1, 2, …; renk açıktan koyu maviye, kalınlık sırayla artan (örn. 0,5–3 pt).
- **Kararlılık**: `altyapi_*` katmanı → *Unique Values* → alan `kararlilik_sinifi`.
- **Karşılanma**: `akim_yolu_altyapi_mesafesi_*` → *Unique Values* → alan `karsilanma`.
- **Strahler rasterı**: *Symbology → Unique Values*; 0 değeri NoData'dır.

### Analizi ArcGIS araçlarıyla genişletmek
- Seçim için *Select By Attributes* kullanın (QGIS ifadelerinin karşılığı): `mesafe_m_S2_5ha <= 30`, `strahler >= 3`.
- **Yakınlık analizini tekrarlamak**: *Near* veya *Generate Near Table* aracıyla (`altyapi_*` girdi, `drenaj_*` yakın öğe)
  sonuçlar `mesafe_m_*` alanlarıyla karşılaştırılabilir.
- **Tabloları kullanmak**: `ciktilar/tablolar/*.csv` dosyalarını *Add Data* ile ekleyin veya `.xlsx` dosyasını *Excel To Table* ile içe aktarın.
- **ArcGIS Spatial Analyst ile karşılaştırma**: *Fill*, *Flow Direction (D8)*, *Flow Accumulation* ve *Stream Order (STRAHLER)*
  araçlarıyla bağımsız bir ağ üretilebilir. Aynı `ciktilar/qgis/rasterler/dem_kosullu.tif` girdisi kullanılırsa
  sonuçlar büyük ölçüde örtüşmelidir. *Flow Accumulation* hücre sayısı verdiğinden eşik `eşik_m² / hücre_alanı`
  ile hesaplanmalıdır; bu motorda gerçek hücre alanı ≈ 899,34 m² olarak raporlanmıştır.

### Yerleşim (layout)
QGIS `.qgz` yerleşimleri ArcGIS'e aktarılamaz. ArcGIS Pro'da *Insert → New Layout → A3 Landscape* ile yeni bir
yerleşim oluşturup harita çerçevesi, lejant, ölçek çubuğu ve kuzey oku ekleyin. Hazır 300 DPI haritalar `ciktilar/haritalar/` klasöründedir.

## Yöntem özeti

| Aşama | Yöntem |
|---|---|
| Analiz alanı | 90 m DEM'de çalışma alanını besleyen katkı alanı + 2 km tampon; 30 m kaynak ızgarasına hizalı kırpma (yeniden örnekleme yok) |
| DEM koşullandırma | **Hibrit** (Lindsay 2016): Wang & Liu (2006) doldurma → doldurma derinliği ≥5 m olan çöküntülerde Dijkstra tabanlı en düşük maliyetli kırma → kalan küçük çukurlarda Wang & Liu (min. eğim 0,01°) |
| Akış yönü | D8 en dik iniş (O'Callaghan & Mark 1984), köşegen mesafe √2·dx |
| Akış birikimi | Hücre başına **gerçek elipsoidal alan** (pyproj alan ölçeği k²) ağırlığıyla, m² |
| Eşikler | 0,5 / 2,5 / 5 ha (5.000 / 25.000 / 50.000 m²); hücre sayısı değil gerçek alan |
| Sıralama | Strahler (1957); Horton çatallanma oranları |
| Karşılaştırma | En yakın akım yolu mesafesi, kesişim noktaları, 15/30/60/100 m tamponlar; akım yolu tarafı yalnızca altyapı kapsama alanında |
| Kararlılık | Öğenin ≤30 m yakın olduğu senaryo sayısı (0/3–3/3), mesafe aralığı, Strahler kayması, DEM yöntemine duyarlılık (Jaccard) |

**Neden hibrit koşullandırma?** Bilecik DEM'inde Karasu boğazı radar gölgesi kaynaklı ~150–250 m'lik yapay bir setle kapalıdır.
Yalnızca doldurma uygulanırsa ~55 km², 178 m derinliğinde yapay bir göl oluşur ve akış yanlış çıkışa yönelir.
Kırma yolları `dem_kirma_yollari` katmanında şeffaf biçimde raporlanır.

## Parametreler

`drenaj/yapilandirma.py` → `Parametreler`:

| Parametre | Varsayılan | Açıklama |
|---|---|---|
| `esikler_ha` | (0.5, 2.5, 5.0) | Katkı alanı eşikleri |
| `kaba_cozunurluk_m` | 90 | Havza tabanlı alan seçimi çözünürlüğü |
| `alan_tamponu_m` | 2000 | Analiz alanı tamponu |
| `min_egim_derece` | 0.01 | Wang & Liu minimum eğim |
| `kirma_min_derinlik_m` | 5.0 | Bu derinlikten büyük çöküntüler kırılır |
| `yakinlik_esikleri_m` | (15, 30, 60, 100) | Yakınlık tamponları |
| `kararlilik_esigi_m` | 30 | Kararlılık sınıflaması eşiği |
| `kapsama_tamponu_m` | 100 | Altyapı kapsama alanı tamponu |
| `harita_dpi` | 300 | Harita çözünürlüğü |

CAD CRS'i (`CAD_CRS = EPSG:5254`, TUREF/TM30) DWG'lerde kayıtlı olmadığından **geçici bir varsayımdır**.

## Testler

```bash
/Applications/QGIS.app/Contents/MacOS/python -m unittest discover -s testler -v
```

18 test şunları kapsar: D8 (düzlem, köşegen, NoData), kütle dengesi, topolojik sıralama, Strahler (Y kavşağı, 3. derece),
bağlantı vektörleştirme, katkı maskesi, kenar bayrağı, yapay set kırma, UTM35 gerçek hücre alanı, bina modülü (sentetik)
ve yapılandırma tutarlılığı.

## Sınırlılıklar

- CAD CRS'i doğrulanmamış bir varsayımdır. Yanlışsa yakınlık sonuçları değişir.
- 30 m DEM kentsel mikro topografyayı temsil etmez. Akım yollarında ±15–30 m konum belirsizliği vardır.
  0,5 ha eşiği bu çözünürlükte ≈5,6 hücreye karşılık gelir.
- DEM'de 39–40°K / 29–30°D paftası eksiktir. Karasu ana kolunun katkı alanı ve Strahler sırası bu yüzden kesiktir;
  ilgili segmentler `kenar_etkisi` alanıyla işaretlidir.
- Altyapı verisi dört hat ve çalışma alanının ~%7'si ile sınırlıdır. Sınıflandırma CAD katman adlarına dayanır.
- Bina ve mevcut altyapı (XREF) verileri gelene kadar ilgili modüller **VERİ BEKLİYOR** durumundadır.
- Yükseklikler büyük olasılıkla elipsoit tabanlıdır.

## Kaynakça

- Horton, R.E. (1945). Erosional development of streams and their drainage basins. *GSA Bulletin*, 56(3), 275–370.
- Lindsay, J.B. (2016). Efficient hybrid breaching-filling sink removal methods for flow path enforcement in digital elevation models. *Hydrological Processes*, 30(6), 846–857.
- O'Callaghan, J.F. & Mark, D.M. (1984). The extraction of drainage networks from digital elevation data. *CVGIP*, 28(3), 323–344.
- Strahler, A.N. (1957). Quantitative analysis of watershed geomorphology. *Transactions AGU*, 38(6), 913–920.
- Wang, L. & Liu, H. (2006). An efficient method for identifying and filling surface depressions in digital elevation models. *IJGIS*, 20(2), 193–213.

## Lisans

Kod [MIT Lisansı](LICENSE) ile lisanslanmıştır. `vendor/` altındaki openpyxl ve et_xmlfile kendi lisanslarına tabidir
(lisans dosyaları ilgili `*.dist-info` klasörlerindedir). Analizde kullanılan DEM ve CAD verileri bu repoya dahil
değildir ve bu lisansın kapsamında değildir.
