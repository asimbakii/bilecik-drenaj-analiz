<div align="center">

# 🌧️ Bilecik Drenaj Analiz Motoru

**DEM tabanlı drenaj senaryoları · Strahler sınıflandırması · yağmur suyu altyapısı, bina ve kritik tesis karşılaştırması**
<br>
**v2.0: Her varsayımı sınanan, bilimsel beyana hazır sürüm**

<br>

<img alt="Sürüm" src="https://img.shields.io/badge/s%C3%BCr%C3%BCm-2.0.0-1f4e79?style=for-the-badge">
<img alt="QGIS" src="https://img.shields.io/badge/QGIS-3.34%2B%20(3.44%20test)-589632?style=for-the-badge&logo=qgis&logoColor=white">
<img alt="Python" src="https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white">
<img alt="Testler" src="https://img.shields.io/badge/birim%20testi-27%2F27-2ea44f?style=for-the-badge">
<img alt="Lisans" src="https://img.shields.io/badge/lisans-MIT-lightgrey?style=for-the-badge">

<br><br>

<a href="#-v20-yenilikleri">Yenilikler</a> ·
<a href="#-çözülen-sorunlar">Çözülen sorunlar</a> ·
<a href="#-varsayım-kaydı-v01v18">Varsayım kaydı</a> ·
<a href="#-hızlı-başlangıç">Hızlı başlangıç</a> ·
<a href="#-veri-klasörü">Veri</a> ·
<a href="#-çıktılar">Çıktılar</a> ·
<a href="#-yöntem">Yöntem</a> ·
<a href="#-kaynakça">Kaynakça</a>

</div>

<br>

> [!NOTE]
> Motor yalnızca **topoğrafik akım yollarını** modeller. Yağış, sızma, boru kapasitesi ve hidrodinamik taşkın simülasyonu
> kapsam dışıdır (varsayım **V17**). "Akım yoluna yakınlık" bir taşkın tehlikesi ölçüsü değildir.

---

## 🚀 v2.0 yenilikleri

v1.0 çalışan bir analiz zinciriydi, ancak sonuçları birkaç **sınanmamış varsayıma** dayanıyordu. Bunlar arasında CAD çizimlerinin
koordinat sistemi, DEM'in düşey datumu ve eşik seçimi vardı. v2.0 bu varsayımların her birini **açık bir kayda**
dönüştürür ve **ön kayıtlı ölçütlerle** bağımsız verilere karşı sınar. Böylece motor ve sonuçları bilimsel bir makalede
gerekçesiyle beyan edilebilir.

<table>
<tr>
<td width="50%" valign="top">

### 🧾 Varsayım kaydı
`drenaj/varsayimlar.py`: 18 varsayımın her biri için **ifade**, çalışmadan önce kodda sabitlenen **kabul ölçütü**,
çalışma anında hesaplanan **kanıt**, **durum** ve sonuçlara **etkisi** tutulur. Kayıt tabloya, JSON'a, provenansa ve
akademik raporun yeni *"Varsayımlar ve Doğrulama"* bölümüne yazılır.

</td>
<td width="50%" valign="top">

### 🔬 Doğrulama testleri
`drenaj/dogrulama.py`: yatay CRS hipotez testi, düşey datum testi, jeoit duyarlılığı, DEM kaynağına sadakat,
kırma derinliği duyarlılığı. Durumlar elle değil, sayısal kanıta göre **otomatik** atanır.

</td>
</tr>
<tr>
<td valign="top">

### 📂 Netcad NCZ okuyucu
`drenaj/netcad_ncz.py`: GDAL'ın açamadığı, belgelenmemiş Netcad 8.x ikili biçimi için **tersine mühendislikle yazılmış**
okuyucu. Projeksiyonu dosyanın kendi `MPROJ` bloğundan okur ve kendi bütünlüğünü raporlar (atlanan bayt, kapanmayan
halka, bbox tutarlılığı).

</td>
<td valign="top">

### 📈 Eşik seçiminin ampirik temeli
`drenaj/esik_analizi.py`: **eğim–alan (S–A) analizi**. Dönüm noktası (roll-over), iki parçalı log-log regresyon,
**ΔBIC** model karşılaştırması ve bootstrap güven aralığı.

</td>
</tr>
<tr>
<td valign="top">

### 🏘️ Maruziyet analizleri
`drenaj/maruziyet.py`: **9.120 bina**, **173 kritik tesis** (eğitim, sağlık, resmi kurum), **araç yolu × akım yolu
kesişimleri**, akım yollarının bina ve yol koridorlarıyla ilişkisini ölçen **kentsel gerçekçilik** oranı.

</td>
<td valign="top">

### 🔧 Boru envanteri
Çaplı, akar kotlu **226 yağmur suyu borusu**: veri tutarlılığı, CAD sınıflamasının çapraz denetimi, çap ↔ topoğrafik
katkı alanı ilişkisi ve düşey datum testinin girdisi.

</td>
</tr>
</table>

**Yeni veriler**

| Veri | Kaynak | Kullanım |
|---|---|---|
| `veriler/bina/BINA.NCZ` | Belediye, Netcad 8.6 | 9.120 bina, 91 resmi kurum, **plan onama sınırı**, açık projeksiyon tanımı |
| `veriler/borular/Borular_32635_UTM35N.zip` | Proje ekibi | Çap, boy, eğim, giriş/çıkış akar kotu |
| `veriler/osm/hotosm_tur_*.zip` | HOT OSM, anlık görüntü 2026-12-02, ODbL | Araç yolları, eğitim ve sağlık tesisleri |
| `veriler/jeoit/us_nga_egm08_25.tif` | NGA EGM2008 ([PROJ CDN](https://cdn.proj.org/)) | Düşey datum testi, ortometrik kot |

**Diğer değişiklikler:** `--proje-koku` seçeneği eklendi; veri ve çıktı klasörü koddan ayrı tutulabiliyor. Segment kotları
artık **ortometrik** (EGM2008), elipsoidal değerler `kot_*_elipsoidal_m` alanlarında. 3 yeni harita, 3 yeni grafik,
20 yeni tablo, 6 yeni GeoPackage katmanı eklendi. QGIS projesinde *"Maruziyet ve Doğrulama Verileri"* grubu var. Kodda
sabit yazılmış varsayım metinleri ("geçici varsayım", "1/3 benzersiz", "4 hat" vb.) kaldırıldı; tüm ifadeler
çalışma anındaki veriden üretiliyor. Testler 18'den 27'ye çıktı ve tamamı Windows'ta (QGIS 3.44.15) geçiyor.

---

## ✅ Çözülen sorunlar

<table>
<thead>
<tr><th>#</th><th>v1.0'daki sorun</th><th>v2.0'daki çözüm</th><th>Sonuç</th></tr>
</thead>
<tbody>
<tr>
<td><b>1</b></td>
<td><b>CAD koordinat sistemi "geçici varsayım"dı.</b> DWG'lerde CRS kaydı yoktu; EPSG:5254, OSM'e göre elle yapılmış dolaylı bir kontrole dayanıyordu.</td>
<td>(a) Belediye Netcad dosyasının <code>MPROJ</code> bloğu çözüldü: TM 30°, k0 = 1, FE = 500 000, <b>GRS80</b> (1/f = 298,257222101) → EPSG:5254.<br>(b) <code>SNR_PLAN.dwg</code>'nin 3 poligonu, Netcad'deki plan onama sınırıyla <b>2.528 düğümde birebir aynı</b> (maks. sapma 9×10⁻¹⁰ m).<br>(c) Aday CRS hipotez testi ve ±30 m artık kayma araması.</td>
<td>🟢 <b>V01 DOĞRULANDI</b><br>TUREF: hat noktalarının %0,65'i bina içinde, OSM'e medyan 2,45 m<br>ED50: %22,4 ve 12,2 m (reddedildi)<br>artık kayma ≤ 3 m</td>
</tr>
<tr>
<td><b>2</b></td>
<td><b>DEM düşey datumu belirsizdi</b> ("büyük olasılıkla elipsoit tabanlı").</td>
<td>226 borunun proje akar kotları (ortometrik) ile DEM yüzeyi ve EGM2008 jeoidi karşılaştırıldı.</td>
<td>🟢 <b>V03 DOĞRULANDI</b><br>DEM − akar kot = 44,0 m; N = 38,6 m<br>ima edilen gömülme: elipsoidal <b>5,4 m</b> ✔ / ortometrik 44 m ✘</td>
</tr>
<tr>
<td><b>3</b></td>
<td>Elipsoidal kotların akış ağına etkisi bilinmiyordu.</td>
<td>H = h − N ile D8 ve akarsu ağı yeniden hesaplandı.</td>
<td>🟡 <b>V04 KISMEN</b>: D8 uyumu %99,7; Jaccard 0,967–0,989 (ölçüt 0,98)</td>
</tr>
<tr>
<td><b>4</b></td>
<td><b>0,5 / 2,5 / 5 ha eşikleri gerekçesizdi.</b></td>
<td>Eğim–alan analizi: 901.359 hücre, roll-over, ΔBIC, bootstrap.</td>
<td>🔵 <b>V07 YÖNTEMSEL SEÇİM</b>: yamaç→vadi dönümü A_r = 0,18 ha; tüm eşikler bunun üzerinde. Ayrık bir kırılma yok (ΔBIC = 1,5), bu yüzden üç senaryo ve duyarlılık analizi gerekçelendirildi.</td>
</tr>
<tr>
<td><b>5</b></td>
<td>Kırma derinliği eşiği (5 m) gerekçesizdi.</td>
<td>2,5 ve 10 m eşikleriyle koşullandırma yinelendi.</td>
<td>🔵 <b>V08</b>: akarsu ağı Jaccard ≥ <b>0,991</b>; sonuç bu eşiğe duyarsız</td>
</tr>
<tr>
<td><b>6</b></td>
<td><b>Bina verisi yoktu</b> (modül "VERİ BEKLİYOR" durumundaydı).</td>
<td>Netcad NCZ okuyucu ve bina maruziyet modülü yazıldı.</td>
<td>9.120 bina; 2,5 ha'da 501 bina akım yoluyla kesişiyor, 2.525 bina ≤ 30 m</td>
</tr>
<tr>
<td><b>7</b></td>
<td>Altyapı sınıflaması yalnızca CAD katman adlarına dayanıyordu.</td>
<td>Öznitelikli boru envanteriyle çapraz kontrol yapıldı.</td>
<td>🟡 <b>V10 KISMEN</b>: envanterin %87'si "yağmur suyu hattı" sınıfıyla ≤ 1 m içinde örtüşüyor</td>
</tr>
<tr>
<td><b>8</b></td>
<td>"Menfez (olası)" sınıfı belirsizdi.</td>
<td>OSM araç yollarına yakınlık testi uygulandı.</td>
<td>🟡 <b>V11 KISMEN</b>: öğelerin %81'i bir yola ≤ 10 m</td>
</tr>
<tr>
<td><b>9</b></td>
<td>Çalışma alanının ne olduğu ("plan sınırı benzeri") belirsizdi.</td>
<td>Netcad katman adı ve düğüm özdeşliği kullanıldı.</td>
<td>🟢 <b>V06 DOĞRULANDI</b>: plan onama sınırı (22,735 km²)</td>
</tr>
<tr>
<td><b>10</b></td>
<td>Rapor ve günlükte sabit yazılmış iddialar vardı ("1/3 benzersiz", "(GH1, KH3)", "OSM'e 1,4–4,7 m"…).</td>
<td>Tüm ifadeler artık çalışma anındaki veriden üretiliyor.</td>
<td>Veri değişirse metin de değişir</td>
</tr>
<tr>
<td><b>11</b></td>
<td>Kod ve veri aynı klasörde olmak zorundaydı.</td>
<td><code>--proje-koku</code> seçeneği eklendi.</td>
<td>Repo verisiz kalabiliyor</td>
</tr>
</tbody>
</table>

<details>
<summary><b>📊 Doğrulama grafikleri (tıklayın)</b></summary>
<br>
<p align="center"><img src="docs/gorseller/g7_crs_hipotez_testi.png" width="900" alt="CRS hipotez testi"><br><sub>V01: Aday CRS'ler ve artık kayma araması. Isı haritası bina içinde kalan nokta oranını, konturlar OSM araç yollarına medyan mesafeyi gösterir.</sub></p>
<p align="center"><img src="docs/gorseller/g6_dusey_datum_testi.png" width="700" alt="Düşey datum testi"><br><sub>V03: Boru akar kotlarına göre ima edilen gömülme derinliği; yalnız elipsoidal hipotez makul aralıkta.</sub></p>
<p align="center"><img src="docs/gorseller/g5_egim_alan.png" width="700" alt="Eğim-alan"><br><sub>V07: Eğim–alan ilişkisi, dönüm noktası ve senaryo eşikleri.</sub></p>
<p align="center"><img src="docs/gorseller/g4_kararlilik.png" width="700" alt="Kararlılık"><br><sub>Altyapı öğelerinin senaryo kararlılığı.</sub></p>
</details>

---

## 🧾 Varsayım kaydı (V01–V18)

Her çalıştırmada `ciktilar/tablolar/varsayim_kaydi.csv` ve `ciktilar/kayitlar/varsayim_kaydi.json` olarak üretilir.
Durumlar: 🟢 DOĞRULANDI · 🟡 KISMEN DOĞRULANDI · 🔴 REDDEDİLDİ · ⚪ DOĞRULANAMADI · 🔵 YÖNTEMSEL SEÇİM · ⏳ VERİ BEKLİYOR

| Kod | Varsayım | Ön kayıtlı ölçüt (özet) | Durum (Bilecik, v2.0) |
|---|---|---|---|
| V01 | CAD çizimleri TUREF/TM30 (EPSG:5254) | Plan sınırı özdeşliği < 0,01 m; bina içi ≤ %2; OSM medyan ≤ 5 m | 🟢 DOĞRULANDI |
| V02 | TUREF ↔ WGS 84 dönem farkı ihmal edilebilir | Üst sınır < hücrenin %5'i | 🔵 0,66 m (%2,2) |
| V03 | DEM elipsoidal | İma edilen gömülme medyanı 0,5–10 m | 🟢 DOĞRULANDI |
| V04 | Jeoit düzeltmesi ağı değiştirmez | D8 uyumu ≥ %99, Jaccard ≥ 0,98 | 🟡 KISMEN |
| V05 | Çalışma DEM'i kaynağın bilineer yeniden örneklemesi | P99 \|Δ\| < 0,5 m | 🟡 KISMEN (P99 0,52 m, medyan 0,05 m) |
| V06 | Çalışma alanı = plan onama sınırı | Netcad SNR_PLANONAMA ile özdeşlik | 🟢 DOĞRULANDI |
| V07 | Katkı alanı eşikleri | Eşikler > A_r; kırılma için ΔBIC > 10 | 🔵 YÖNTEMSEL SEÇİM |
| V08 | Kırma derinliği 5 m | Alternatif eşiklerde Jaccard ≥ 0,90 | 🔵 sağlandı (≥ 0,991) |
| V09 | Eksik DEM paftasının etkisi sınırlı | Etkilenen uzunluk işaretlenir | 🟡 4,16 km işaretli |
| V10 | CAD katman adı sınıflaması | Boru envanteri örtüşmesi ≥ %80 | 🟡 KISMEN (%87) |
| V11 | "COLUVERT" çizgileri menfezdir | ≥ %50'si yola ≤ 10 m | 🟡 KISMEN (%81) |
| V12 | Ekip senaryoları farklı ve sınıflar Strahler | SHA-256 benzersizlik, ardışık sınıf | 🔴 REDDEDİLDİ (1/3 benzersiz; sınıflar 1-2-3-4-7) |
| V13 | Yakınlık eşiği 30 m | 15/60 m ile yineleme | 🔵 raporlandı |
| V14 | Altyapı kapsama alanı (+100 m) | Kapsama oranı raporlanır | 🔵 %7,3 |
| V15 | Netcad binaları güncel taban alanıdır | Dosya bütünlüğü, kat adedi varlığı | 🟡 bütünlük tam; kat adedi yok |
| V16 | OSM yeterince tamdır | Ölçülemez; alt sınır yorumu | 🔵 |
| V17 | Yalnız topoğrafik akım | Kapsam beyanı | 🔵 |
| V18 | 5 km'den uzak CAD öğeleri hatalıdır | Dışlanan sayı raporlanır | 🔵 0 / 1.148 |

> [!TIP]
> Makalede "Yöntem" ve "Sınırlılıklar" bölümleri için `ciktilar/rapor/Bilecik_Drenaj_Akademik_Rapor.pdf` içindeki
> **4. Varsayımlar ve Doğrulama** bölümü doğrudan kaynak olarak kullanılabilir. Her varsayımın kanıt cümlesi sayısal
> değerleriyle oradadır.

---

## ⚡ Hızlı başlangıç

**Windows** (QGIS kurulumundaki Python ile; PowerShell)
```powershell
& "C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" main.py --test --proje-koku "D:\Bilecik_Proje"
```

**macOS**
```bash
/Applications/QGIS.app/Contents/MacOS/python main.py --test --proje-koku ~/Bilecik_Proje
```

| Seçenek | Açıklama |
|---|---|
| `--test` | Önce 27 birim testini çalıştırır; başarısızsa durur |
| `--yeniden` | DEM ve kırma-duyarlılık önbelleklerini yok sayar |
| `--qgis-yok` | QGIS projesi ve yerleşimi üretmez |
| `--proje-koku YOL` | `veriler/` ve `ciktilar/` klasörlerini içeren kök (varsayılan: kod klasörü) |

Süre: önbellekle ≈ 2,5 dk, `--yeniden` ile ≈ 3,5 dk (1098×1013 hücrelik analiz alanı). İnternet erişimi gerekmez.
Gerekenler: **QGIS 3.34+** (numpy, scipy, pandas, geopandas, shapely, pyproj, GDAL, PyQt5 QGIS ile gelir). `openpyxl`
repoda `vendor/` altındadır.

---

## 📁 Veri klasörü

Veriler boyut ve lisans nedeniyle repoda **yoktur**. `--proje-koku` ile verilen klasörde şu yapı beklenir:

```text
veriler/
├─ dem_utm35_30m.tif                    # Çalışma DEM'i, EPSG:32635, 30 m            (zorunlu)
├─ raster_kaynak/
│  ├─ Bilecik_dem/dem/ … info/          # Orijinal 1″ DEM (ArcGrid, EPSG:4326)         (V05)
│  └─ Egim_ve_Drenaj_Yollari/           # Ekip senaryoları senaryo_1..3, egim, info/   (V12)
├─ CAD/                                 # Orijinal DWG'ler (yalnız envanter + SHA-256)
├─ CAD_calisma_TUREF_TM30/*.gpkg        # ODA + GDAL dönüşümleri                      (zorunlu)
├─ CAD_donusturulmus/oda_gpkg/          # katman_envanteri.csv, eksik_xref.csv
├─ bina/BINA.NCZ                        # 🆕 Netcad bina dosyası (gpkg/shp de olur)    (V01, V06, V15)
├─ borular/*.zip | *.shp                # 🆕 Boru envanteri (CRS tanımlı)              (V03, V10)
├─ osm/hotosm_tur_{roads,education_facilities,health_facilities}_osm_shp.zip   🆕   (V01, V11)
└─ jeoit/us_nga_egm08_25.tif            # 🆕 https://cdn.proj.org/us_nga_egm08_25.tif  (V03, V04)
```

İsteğe bağlı veriler (🆕) yoksa ilgili adımlar **VERİ BEKLİYOR** veya **KISMEN** durumuna düşer ve ilgili varsayımlar
**DOĞRULANAMADI** olarak raporlanır. Sonuç asla üretilmiş gibi gösterilmez. Ülke ölçeğindeki OSM zip'leri açılmaz;
yalnızca çalışma alanı kutusu `/vsizip/` ile okunur ve önbelleğe alınır.

**Kurallar:** Orijinal veriler hiçbir zaman değiştirilmez. Tüm girdiler `ciktilar/_calisma/girdi_kopyalari/` altına
SHA-256 doğrulamalı olarak kopyalanır ve bütünlük çalıştırma sonunda yeniden denetlenir. `GDAL_PAM_ENABLED=NO` ile
kaynakların yanına `.aux.xml` yazılmaz.

---

## 📦 Çıktılar

<table>
<tr><th>Klasör</th><th>İçerik</th></tr>
<tr><td><code>rapor/</code></td><td>📄 <b>Bilecik_Drenaj_Akademik_Rapor.pdf</b>: özet, veri, yöntem, bulgular, <b>varsayımlar ve doğrulama</b>, kalite kontrol, sınırlılıklar, kaynakça</td></tr>
<tr><td><code>tablolar/</code></td><td>📊 39 CSV + <code>Bilecik_Drenaj_Analiz_Tablolari.xlsx</code></td></tr>
<tr><td><code>haritalar/</code></td><td>🗺️ 13 harita (300 DPI, PNG + PDF) ve QGIS A3 yerleşimi</td></tr>
<tr><td><code>grafikler/</code></td><td>📈 7 grafik: Strahler, Horton, mesafe, kararlılık, <b>eğim–alan</b>, <b>düşey datum</b>, <b>CRS testi</b></td></tr>
<tr><td><code>qgis/</code></td><td>🧭 <code>Bilecik_Drenaj_Analiz.qgz</code> (göreli yollar), <code>analiz_sonuclari.gpkg</code> (EPSG:32635), rasterler</td></tr>
<tr><td><code>kayitlar/</code></td><td>🔏 <code>provenans.json</code>, <code>varsayim_kaydi.json</code>, <code>kalite_kontrol.json</code>, <code>durum_raporu.md/.json</code>, işlem günlüğü</td></tr>
</table>

<details>
<summary><b>🆕 v2.0 tabloları ve katmanları</b></summary>

| Tablo (`ciktilar/tablolar/`) | İçerik |
|---|---|
| `varsayim_kaydi` | V01–V18: ifade, ölçüt, durum, kanıt, ölçümler, etki, ele alınış |
| `crs_hipotez_testi`, `crs_artik_kayma_izgarasi`, `plan_siniri_ozdesligi` | V01 / V06 |
| `dusey_datum_testi`, `jeoit_duyarliligi` | V03 / V04 |
| `egim_alan_ozet`, `egim_alan_kutulari` | V07 |
| `kirma_derinligi_duyarliligi`, `kararlilik_esik_duyarliligi` | V08 / V13 |
| `bina_karsilastirma`, `bina_oge_bazinda` | Bina maruziyeti (senaryo özetleri ve bina bazında) |
| `kritik_tesis_ozet`, `kritik_tesis_oge_bazinda` | Eğitim, sağlık, eczane, resmi kurum |
| `yol_akim_kesisimleri`, `yol_akim_kesisim_ozet` | Potansiyel geçiş/menfez noktaları |
| `kentsel_gerceklik` | Akım uzunluğunun bina ve yol koridorlarına göre zenginleşme oranı |
| `boru_envanteri_analiz`, `boru_cap_ozet`, `boru_kontrol` | Boru envanteri (V10) |

| GeoPackage katmanı | Önemli alanlar |
|---|---|
| `bina_maruziyet` | `mesafe_m_<senaryo>`, `akim_kesiyor_<senaryo>`, `en_yakin_strahler_<senaryo>`, `taban_alani_m2` |
| `kritik_tesisler` | `kategori`, `ad`, `kaynak` (OSM/Netcad), `mesafe_m_<senaryo>` |
| `yol_akim_kesisimleri` | `senaryo`, `strahler`, `yol_sinifi`, `katki_alani_ha`, `kapsama_icinde`, `en_yakin_cad_drenaj_m` |
| `boru_envanteri` | `cap_mm`, `giris_kot_m`, `cikis_kot_m`, `gomulme_derinligi_giris_m`, `cad_eslesme_yuzde`, `katki_alani_cikis_ha` |
| `osm_arac_yollari`, `netcad_resmi_kurum` | Bağlam katmanları |
| `drenaj_*` (güncellendi) | `kot_bas_m` / `kot_son_m` artık **ortometrik (EGM2008)**; `kot_*_elipsoidal_m` eklendi |

</details>

<details>
<summary><b>v1.0'dan devralınan tablolar</b></summary>

`senaryo_istatistikleri`, `strahler_uzunluklari`, `catallanma_oranlari`, `drenaj_segmentleri`, `altyapi_yakinlik_kesisim`,
`altyapi_oge_bazinda`, `kesisim_noktalari`, `akim_yolu_altyapi_karsilanma`, `altyapi_geometri_denetimi`, `kararlilik_oge`,
`kararlilik_mesafe_duyarlilik`, `kararlilik_strahler_kaymasi`, `kararlilik_dem_yontemi`, `ekip_senaryosu_karsilastirma`,
`ekip_sinif_strahler_capraz`, `dem_kirma_yollari`, `kalite_kontrol`, `parametreler`, `adim_durumlari`.

</details>

---

## 🧠 Yöntem

```text
 1  Veri keşfi ─ SHA-256 envanter, özdeş dosya tespiti
 2a Doğrulama verileri ─ Netcad NCZ · OSM (bbox) · boru envanteri · EGM2008
 2  CRS hipotez testi (V01, V06) ─ seçilen CRS ile CAD → EPSG:32635
 3  DEM ön işleme ─ havza tabanlı alan · hibrit kırma+doldurma · V02, V03, V05
 4  Senaryolar 0,5 / 2,5 / 5 ha ─ gerçek elipsoidal hücre alanı · ortometrik kot
 4b Eşik temeli ve duyarlılık ─ eğim–alan (V07) · jeoit (V04) · kırma eşiği (V08)
 5  Strahler + Horton
 6  Altyapı · kanalizasyon · bina · kritik tesis · yol kesişimi · boru (V10, V11, V15)
 7  Kararlılık (V12, V13) → 8 Kalite kontrol → 9 Tablo/harita/rapor/QGIS → 10-11 Doğrulama, bütünlük
```

| Aşama | Yöntem |
|---|---|
| DEM koşullandırma | **Hibrit** (Lindsay 2016): Wang & Liu (2006) doldurma → ≥ 5 m çöküntülerde Dijkstra en düşük maliyetli kırma → kalan çukurlar Wang & Liu |
| Akış | D8 (O'Callaghan & Mark 1984); birikim hücre başına **gerçek elipsoidal alan** ile (m²) |
| Sıralama | Strahler (1957), Horton çatallanma oranları |
| Eşik temeli | Eğim–alan: roll-over (Montgomery & Foufoula-Georgiou 1993), iki parçalı regresyon + ΔBIC (Kass & Raftery 1995), bootstrap |
| CRS testi | 5 m aralıklı yağmur suyu hattı örnekleri; bina içi oranı (0,5 m maske) ve OSM araç yollarına mesafe; ±30 m / 1 m kayma ızgarası |
| Düşey datum | Boru uç noktalarında DEM (bilineer) − akar kot, EGM2008 N (bilineer); iki hipotezin ima ettiği gömülme derinliği |
| Karşılaştırma | En yakın akım yolu, kesişimler, 15/30/60/100 m tamponlar, kararlılık sınıfı, zenginleşme oranı |

**Neden hibrit koşullandırma?** Karasu boğazında radar kaynaklı yapay bir set vardır. Yalnızca doldurma uygulanırsa
≈ 55 km² büyüklüğünde ve 178 m derinliğinde yapay bir göl oluşur. Kırma eşiğinin sonuca etkisi ihmal edilebilir düzeydedir (V08).

<details>
<summary><b>⚙️ Parametreler</b> (<code>drenaj/yapilandirma.py → Parametreler</code>)</summary>

| Parametre | Varsayılan | Açıklama |
|---|---|---|
| `esikler_ha` | (0.5, 2.5, 5.0) | Katkı alanı eşikleri (V07) |
| `kirma_min_derinlik_m` / `kirma_duyarlilik_m` | 5.0 / (2.5, 10.0) | Kırma eşiği ve duyarlılık (V08) |
| `yakinlik_esikleri_m` / `kararlilik_esigi_m` | (15, 30, 60, 100) / 30 | Yakınlık (V13) |
| `kapsama_tamponu_m` | 100 | Altyapı kapsama alanı (V14) |
| `crs_bina_ici_maks_yuzde` / `crs_osm_medyan_maks_m` | 2.0 / 5.0 | V01 kabul ölçütleri |
| `crs_plan_cakisma_maks_m` / `crs_kaydirma_arama_m` | 0.01 / 30 | V01/V06 |
| `boru_gomulme_makul_m` | (0.5, 10.0) | V03 makul gömülme aralığı |
| `jeoit_d8_uyum_min` / `jeoit_jaccard_min` | 0.99 / 0.98 | V04 |
| `dem_kaynak_p99_maks_m` | 0.5 | V05 |
| `sa_kutu_log10` / `sa_min_hucre_kutu` / `sa_bootstrap` | 0.1 / 30 / 200 | V07 |
| `boru_cad_esleme_m` / `menfez_yol_esigi_m` | 1.0 / 10.0 | V10 / V11 |

Ölçütler **ön kayıtlıdır**: sonuç görüldükten sonra değiştirilirse bu, makalede beyan edilmelidir.
</details>

<details>
<summary><b>🧭 QGIS ve ArcGIS Pro'da kullanım</b></summary>

**QGIS:** `ciktilar/qgis/Bilecik_Drenaj_Analiz.qgz` dosyasını açın (yollar göreli). Gruplar: Çalışma Alanı ·
**Maruziyet ve Doğrulama Verileri** · Altyapı Karşılaştırması · Senaryo Kararlılığı · Drenaj Senaryoları · DEM ve Kalite ·
Altlık. Baskı için *Proje → Yerleşimler → "A3 - Drenaj ve Altyapı"*.

Örnek filtreler: `"strahler" >= 3` · `"mesafe_m_S2_5ha" <= 30` · `"katki_alani_ha" >= 5 AND "strahler" >= 3` ·
`yol_akim_kesisimleri`: `"kapsama_icinde" = 1 AND "en_yakin_cad_drenaj_m" > 30`.

**ArcGIS Pro:** `analiz_sonuclari.gpkg` ve `rasterler/*.tif` doğrudan eklenebilir. Harita CRS'i WGS 1984 UTM Zone 35N
(WKID 32635) olmalı. Analizin kendisi QGIS'in Python'uyla çalışır; çıktıların tamamı açık formattadır.
</details>

---

## 🧪 Testler

```powershell
& "C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" -m unittest discover -s testler -v
```

Toplam **27 test**. v1'den gelenler: D8, kütle dengesi, topolojik sıralama, Strahler, vektörleştirme, katkı maskesi,
yapay set kırma, UTM35 hücre alanı, bina modülü. v2'de eklenenler: Netcad projeksiyon eşleme (TUREF/ED50/bilinmeyen),
sentetik NCZ kaydı çözümü, gerçek dosya bütünlüğü (veri varsa), iki parçalı regresyonun bilinen kırılmayı bulması,
kutu medyanı, varsayım kaydı ve poligon maskesi.

---

## ⚠️ Sınırlılıklar

- 30 m DEM kentsel mikro topoğrafyayı temsil etmez; akım yollarında ±15–30 m konum belirsizliği vardır. Eğim–alan
  dönümü (0,18 ha) çözünürlük sınırındadır (V07).
- Karasu ana kolunun katkı alanı eksik pafta nedeniyle kesiktir (V09).
- Altyapı verisi 4 hat ve çalışma alanının %7,3'ü ile sınırlıdır. Mevcut altyapı ve imar XREF'leri eksiktir.
- Netcad dosyasında tarih ve kat adedi bilgisi yoktur (V15). OSM tamlığı ölçülemez (V16).
- Ekip senaryoları özdeştir ve sınıf anlamı belirsizdir (V12).
- Netcad okuyucu tersine mühendisliğe dayanır. Yalnızca 8.6.0.5118 sürümüyle doğrulanmıştır ve bütünlük
  ölçütleri her çalıştırmada raporlanır.

---

## 📚 Kaynakça

<details>
<summary>Göster</summary>

- Flint, J.J. (1974). Stream gradient as a function of order, magnitude, and discharge. *Water Resources Research*, 10(5), 969–973.
- Horton, R.E. (1945). Erosional development of streams and their drainage basins. *GSA Bulletin*, 56(3), 275–370.
- Kass, R.E. & Raftery, A.E. (1995). Bayes factors. *JASA*, 90(430), 773–795.
- Lindsay, J.B. (2016). Efficient hybrid breaching-filling sink removal methods for flow path enforcement in digital elevation models. *Hydrological Processes*, 30(6), 846–857.
- Montgomery, D.R. & Dietrich, W.E. (1988). Where do channels begin? *Nature*, 336, 232–234.
- Montgomery, D.R. & Dietrich, W.E. (1992). Channel initiation and the problem of landscape scale. *Science*, 255, 826–830.
- Montgomery, D.R. & Foufoula-Georgiou, E. (1993). Channel network source representation using digital elevation models. *Water Resources Research*, 29(12), 3925–3934.
- O'Callaghan, J.F. & Mark, D.M. (1984). The extraction of drainage networks from digital elevation data. *CVGIP*, 28(3), 323–344.
- OpenStreetMap katkıcıları (2026). HOT ülke dışa aktarımı (TUR), ODbL 1.0.
- Pavlis, N.K., Holmes, S.A., Kenyon, S.C. & Factor, J.K. (2012). The development and evaluation of the Earth Gravitational Model 2008 (EGM2008). *JGR*, 117, B04406.
- Reilinger, R. ve ark. (2006). GPS constraints on continental deformation in the Africa-Arabia-Eurasia continental collision zone. *JGR*, 111, B05411.
- Strahler, A.N. (1957). Quantitative analysis of watershed geomorphology. *Transactions AGU*, 38(6), 913–920.
- Tarboton, D.G., Bras, R.L. & Rodriguez-Iturbe, I. (1991). On the extraction of channel networks from digital elevation data. *Hydrological Processes*, 5(1), 81–100.
- Wang, L. & Liu, H. (2006). An efficient method for identifying and filling surface depressions in digital elevation models. *IJGIS*, 20(2), 193–213.

</details>

---

## 🗒️ Sürüm geçmişi

| Sürüm | Özet |
|---|---|
| **2.0.0** | Varsayım kaydı (V01–V18) ve otomatik sınamalar; Netcad NCZ okuyucu; CRS ve düşey datumun doğrulanması; eğim–alan analizi; jeoit ve kırma duyarlılığı; bina, kritik tesis, yol kesişimi ve boru envanteri analizleri; ortometrik kotlar; `--proje-koku`; 27 test. Ayrıntı: [CHANGELOG.md](CHANGELOG.md) |
| 1.0.0 | DEM tabanlı senaryolar, Strahler, CAD altyapı karşılaştırması, kararlılık, QGIS projesi, akademik rapor |

## 📜 Lisans

Kod [MIT Lisansı](LICENSE) ile lisanslanmıştır. `vendor/` altındaki openpyxl ve et_xmlfile kendi lisanslarına tabidir.
Analiz verileri (DEM, CAD, Netcad, boru envanteri) repoya dahil değildir ve bu lisansın kapsamında değildir.
OSM türevi çıktılar **ODbL 1.0** koşullarına tabidir: "© OpenStreetMap katkıcıları".
