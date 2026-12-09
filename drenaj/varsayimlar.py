"""Varsayım kaydı: analizdeki her varsayımın açık tanımı, sınaması ve durumu.

Bilimsel beyan için her varsayım aşağıdaki biçimde kayıt altına alınır:

* **ifade**      - varsayımın kendisi (ne kabul ediliyor)
* **olcut**      - kabul/ret ölçütü; çalışmadan ÖNCE kodda sabitlenmiştir (ön kayıt)
* **durum**      - DOĞRULANDI | REDDEDİLDİ | KISMEN DOĞRULANDI | DOĞRULANAMADI | YÖNTEMSEL SEÇİM | VERİ BEKLİYOR
* **kanit**      - çalışma anında hesaplanan sayısal kanıt (metin + ölçüm sözlüğü)
* **etki**       - varsayım yanlışsa sonuçlara etkisi
* **ele_alinis** - analizde nasıl ele alındığı (düzeltme, duyarlılık analizi, işaretleme)

Durumlar yalnızca test fonksiyonları tarafından değiştirilir; test edilemeyen
varsayımlar tanımdaki varsayılan durumuyla raporlanır. Kayıt
``ciktilar/tablolar/varsayim_kaydi.csv`` ve ``ciktilar/kayitlar/varsayim_kaydi.json``
dosyalarına yazılır ve akademik raporun "Varsayımlar ve Doğrulama" bölümünü oluşturur.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

DOGRULANDI = "DOĞRULANDI"
REDDEDILDI = "REDDEDİLDİ"
KISMEN = "KISMEN DOĞRULANDI"
DOGRULANAMADI = "DOĞRULANAMADI"
SECIM = "YÖNTEMSEL SEÇİM"
VERI_YOK = "VERİ BEKLİYOR"


@dataclass
class Varsayim:
    kod: str
    konu: str
    ifade: str
    olcut: str
    durum: str
    etki: str
    ele_alinis: str
    kanit: str = ""
    olcumler: dict = field(default_factory=dict)
    kaynak: str = ""


# Tanımlar: (konu, ifade, ölçüt, varsayılan durum, etki, ele alınış, kaynak)
TANIMLAR: dict[str, tuple] = {
    "V01": ("Yatay CRS - CAD çizimleri",
            "DWG çizimlerindeki koordinatlar TUREF / TM30 (EPSG:5254, GRS80, 30°D, k0=1, FE=500 000 m) sistemindedir.",
            "(a) SNR_PLAN çiziminin belediye Netcad dosyasındaki (projeksiyonu açıkça tanımlı) plan onama sınırıyla köşe "
            "düzeyinde çakışması (maks. sapma < 0,01 m); (b) aday CRS'ler arasında yağmur suyu hattı örnek noktalarının bina "
            "taban alanı içinde kalma oranı en düşük olan aday seçilir; seçilen aday için oran ≤ %2 ve OSM araç yollarına "
            "medyan mesafe ≤ 5 m olmalıdır.",
            DOGRULANAMADI,
            "Yanlış CRS tüm yakınlık/kesişim sonuçlarını onlarca-yüzlerce metre kaydırır.",
            "Hipotez testi her çalıştırmada yinelenir; seçilen CRS ile çalışma kopyaları okunur.",
            "EPSG Geodetic Parameter Dataset; Netcad NCZ MPROJ bloğu"),
    "V02": ("Datum farkı TUREF ↔ WGS 84",
            "TUREF (ITRF96, 2005.0 dönemi) ile DEM'in WGS 84 çerçevesi arasındaki fark analiz ölçeğinde ihmal edilebilir.",
            "Levha hareketi kaynaklı dönem farkının üst sınırı (≈2,5 cm/yıl × yıl farkı) DEM hücre boyutunun %5'inden küçük olmalıdır.",
            SECIM,
            "< 1 m yatay kayma; 30 m hücre ve ±15-30 m akım yolu belirsizliği yanında ihmal edilebilir.",
            "PROJ 'ballpark' dönüşümü kullanılır; üst sınır raporlanır.",
            "Reilinger ve ark. (2006) GPS hız alanı"),
    "V03": ("DEM düşey datumu",
            "Çalışma DEM'inin yükseklikleri elipsoidal (GRS80/WGS 84 elipsoidi) yüksekliklerdir.",
            "Yağmur suyu borularının proje akar kotları (ortometrik) ile DEM yüzeyi karşılaştırılır. Hipotez altında ima edilen "
            "gömülme derinliği medyanı [0,5; 10] m aralığında olmalı, rakip hipotez (ortometrik DEM) bu aralığın dışında kalmalıdır.",
            DOGRULANAMADI,
            "Mutlak kotlar ≈ N (jeoit ondülasyonu, Bilecik'te ≈38-39 m) kadar yüksek okunur; akış yönleri etkilenmez (bkz. V04).",
            "Hidrolojik işlemler orijinal DEM üzerinde yapılır; raporlanan kotlar EGM2008 ile ortometriğe (H = h − N) çevrilir.",
            "Pavlis ve ark. (2012) EGM2008"),
    "V04": ("Jeoit düzeltmesinin akış ağına etkisi",
            "Elipsoidal → ortometrik dönüşüm (H = h − N) akış yönlerini ve akarsu ağını değiştirmez.",
            "Çalışma alanında D8 yön uyumu ≥ %99 ve her senaryoda akarsu hücresi Jaccard benzerliği ≥ 0,98.",
            DOGRULANAMADI,
            "N'nin yatay gradyanı arazi eğimine göre küçük olduğundan etkisi ihmal edilebilir beklenir.",
            "Duyarlılık testi: koşullandırılmış DEM'den N çıkarılıp D8/birikim yeniden hesaplanır.",
            ""),
    "V05": ("Çalışma DEM'inin kaynağa sadakati",
            "dem_utm35_30m.tif, orijinal 1″ DEM'in EPSG:32635'e bilineer yeniden örneklenmesidir; ek düzenleme içermez.",
            "Orijinal DEM bilineer olarak aynı ızgaraya yeniden örneklendiğinde fark P99 < 0,5 m olmalıdır.",
            DOGRULANAMADI,
            "Kaynakta olmayan bir düzeltme (ör. düzleştirme) akış yollarını değiştirebilir.",
            "Çalışma alanı penceresinde gdal.Warp ile bağımsız yeniden üretim ve fark istatistiği.",
            ""),
    "V06": ("Çalışma alanı",
            "SNR_PLAN çizimindeki en büyük poligon, Bilecik şehir merkezi plan onama sınırıdır.",
            "Poligon, belediye Netcad dosyasındaki 'SNR_PLANONAMA' katmanının poligonuyla aynı olmalıdır.",
            DOGRULANAMADI,
            "Farklı bir sınır, alan bazlı metrikleri (drenaj yoğunluğu, maruziyet sayıları) değiştirir.",
            "Köşe düzeyinde karşılaştırma (V01-a ile aynı test).",
            ""),
    "V07": ("Katkı alanı eşikleri",
            "0,5 / 2,5 / 5 ha eşikleri, 30 m DEM'den kanal başlangıcı için makul aralığı kapsar.",
            "Eğim-alan (S-A) ilişkisinde yamaç → vadi dönüm noktası (A_r) belirlenir; tüm eşikler A_r'nin üzerinde olmalıdır. "
            "Roll-over sonrasında iki parçalı modelin tek doğruya üstünlüğü ΔBIC > 10 ile sınanır; destekleniyorsa kırılma A_c "
            "ve %95 güven aralığı raporlanır.",
            SECIM,
            "Eşik, ağ yoğunluğunu ve Strahler sırasını doğrudan belirler (L ∝ A^b).",
            "Tek eşik yerine üç senaryo + kararlılık analizi; S-A kırılma noktası ampirik dayanak olarak raporlanır.",
            "Montgomery & Dietrich (1988, 1992); Montgomery & Foufoula-Georgiou (1993); Tarboton ve ark. (1991); Kass & Raftery (1995)"),
    "V08": ("DEM koşullandırma (kırma derinliği)",
            "Doldurma derinliği ≥ 5 m olan çöküntüler DEM hatasıdır ve kırılmalıdır; daha sığ olanlar doldurulur.",
            "Kırma derinliği eşiği 2,5 ve 10 m alındığında çalışma alanında akarsu ağı Jaccard ≥ 0,90 olmalıdır.",
            SECIM,
            "Eşik, Karasu boğazındaki yapay setin nasıl giderildiğini ve vadi tabanı akım yollarını etkiler.",
            "Hibrit yöntem (Lindsay 2016) + eşik duyarlılık analizi + yalnız-doldurma karşılaştırması.",
            "Lindsay (2016); Wang & Liu (2006)"),
    "V09": ("Eksik DEM paftası",
            "39-40°K / 29-30°D paftasındaki NoData alanı çalışma alanının akış ağını yalnızca işaretli segmentlerde etkiler.",
            "Katkı alanı NoData'ya değen akarsu uzunluğu ölçülür ve 'kenar_etkisi' ile işaretlenir.",
            KISMEN,
            "Karasu ana kolunun katkı alanı ve Strahler sırası olduğundan küçük hesaplanır.",
            "Etkilenen segmentler işaretlenir; Strahler sırası bu segmentlerde alt sınır olarak yorumlanır.",
            ""),
    "V10": ("Altyapı sınıflandırması",
            "CAD katman adları (ör. 'YagmurSuyu Mecrası', 'Manhole') öğenin altyapı sınıfını doğru gösterir.",
            "Yağmur suyu hattı sınıfının, öznitelikli (çap, akar kot) boru envanteriyle ≤ 1 m içinde örtüşen uzunluk oranı raporlanır; "
            "≥ %80 ise kısmen doğrulanmış sayılır.",
            DOGRULANAMADI,
            "Yanlış sınıflanan öğeler sınıf bazlı yakınlık istatistiklerini saptırır.",
            "Sınıflandırma tablosu ekte verilir; boru envanteriyle çapraz kontrol yapılır.",
            ""),
    "V11": ("'Menfez (olası)' sınıfı",
            "'COLUVERT CONCRETE' katmanındaki çizgiler yol altı menfezleridir.",
            "Öğelerin ≥ %50'si bir OSM araç yoluna ≤ 10 m olmalıdır (menfezler yol geçişlerinde bulunur).",
            DOGRULANAMADI,
            "Sınıf belirsiz kalırsa menfez istatistikleri yalnızca betimleyici yorumlanmalıdır.",
            "Sınıf 'olası' etiketiyle ayrı raporlanır; yol yakınlık testi uygulanır.",
            ""),
    "V12": ("Ekip senaryoları",
            "senaryo_1-3 rasterları farklı drenaj senaryolarını temsil eder ve sınıf değerleri Strahler sırasıdır.",
            "Dosyalar SHA-256 ile karşılaştırılır; sınıf değerleri ardışık (1..n) olmalıdır.",
            DOGRULANAMADI,
            "Özdeş dosyalar senaryolar arası ekip karşılaştırmasını olanaksız kılar; sınıf anlamı bilinmeden sıra korelasyonu yorumlanamaz.",
            "Benzersiz içerik sayısı otomatik belirlenir; karşılaştırma yalnızca konumsal örtüşme olarak raporlanır.",
            ""),
    "V13": ("Yakınlık / kararlılık eşiği",
            "Bir altyapı öğesinin akım yoluna ≤ 30 m (1 hücre) olması 'yakın' kabul edilir.",
            "Sınıflama 15 ve 60 m eşikleriyle yinelenir; sınıf dağılımı raporlanır.",
            SECIM,
            "Eşik, kararlılık sınıflarının oranını belirler.",
            "Çoklu eşik (15/30/60/100 m) tabloları ve kararlılık eşik duyarlılığı.",
            ""),
    "V14": ("Altyapı kapsama alanı",
            "Akım yolu → altyapı karşılaştırması, altyapı verisinin bulunduğu hatların dışbükey zarfı + 100 m ile sınırlandırılır.",
            "Kapsama alanının çalışma alanına oranı raporlanır.",
            SECIM,
            "Kapsama dışındaki akım yolları 'altyapıdan uzak' sayılmaz (veri yokluğu ≠ altyapı yokluğu).",
            "Karşılanma sınıflaması yalnızca kapsama alanında yapılır.",
            ""),
    "V15": ("Bina verisi",
            "Belediye Netcad dosyasındaki 'Z_YAPI_PL' poligonları güncel bina taban alanlarıdır.",
            "Dosya bütünlüğü (kapanmayan halka, çözülemeyen kayıt) ve kat adedi özniteliğinin varlığı denetlenir.",
            DOGRULANAMADI,
            "Güncel olmayan veya eksik bina verisi maruziyet sayılarını eksik/fazla gösterir; kat adedi yoksa nüfus/kat analizi yapılamaz.",
            "Maruziyet yalnızca taban alanı ve sayı olarak raporlanır.",
            ""),
    "V16": ("OSM verisinin tamlığı",
            "OpenStreetMap yol ve tesis verisi çalışma alanında yeterince tamdır.",
            "Gönüllü veri; tamlık ölçülemez. Yalnızca CRS testi ve betimleyici maruziyet için kullanılır.",
            SECIM,
            "Eksik tesisler maruziyet sayılarını eksik gösterir; CRS testi yol yoğunluğundan etkilenmez.",
            "Anlık görüntü tarihi ve lisans (ODbL) provenansa yazılır; sonuçlar alt sınır olarak yorumlanır.",
            "OpenStreetMap katkıcıları; HOT export (oex)"),
    "V17": ("Topoğrafik akım yolu yaklaşımı",
            "Akım yolları yalnızca yüzey topoğrafyasıyla belirlenir; yağış, sızma, boru kapasitesi ve hidrodinamik etkiler yoktur.",
            "Kapsam beyanıdır; sınanmaz.",
            SECIM,
            "Sonuçlar taşkın derinliği/olasılığı değil, potansiyel yüzey akım koridorları olarak yorumlanmalıdır.",
            "Tüm metrikler 'topoğrafik akım yolu' terimiyle raporlanır.",
            "O'Callaghan & Mark (1984)"),
    "V18": ("Aykırı CAD öğeleri",
            "Çalışma alanına 5 km'den uzak CAD öğeleri çizim hatasıdır (ör. orijin yakınındaki bloklar).",
            "Dışlanan öğe sayısı raporlanır.",
            SECIM,
            "Gerçek öğe dışlanırsa sayımlar eksik kalır.",
            "Dışlanan her öğe uyarı olarak günlüğe yazılır.",
            ""),
}


def varsayilan_kayit() -> dict[str, Varsayim]:
    k = {}
    for kod, (konu, ifade, olcut, durum, etki, ele, kaynak) in TANIMLAR.items():
        k[kod] = Varsayim(kod, konu, ifade, olcut, durum, etki, ele, kaynak=kaynak)
    return k


def guncelle(bag, kod: str, durum: str, kanit: str, **olcumler) -> None:
    """Bir varsayımın durumunu ve kanıtını kaydeder (yalnızca test fonksiyonlarından çağrılır)."""
    from .kayit import LOG

    kay = bag.veri.setdefault("varsayimlar", varsayilan_kayit())
    v = kay[kod]
    v.durum = durum
    v.kanit = kanit
    v.olcumler.update({k: (float(x) if hasattr(x, "__float__") and not isinstance(x, (bool, int, str)) else x)
                       for k, x in olcumler.items()})
    LOG.info("VARSAYIM %s [%s] %s — %s", kod, durum, v.konu, kanit)


def tablo(bag):
    import pandas as pd

    kay = bag.veri.setdefault("varsayimlar", varsayilan_kayit())
    satir = []
    for v in kay.values():
        d = asdict(v)
        d["olcumler"] = "; ".join(f"{k}={_bicim(x)}" for k, x in v.olcumler.items())
        satir.append(d)
    return pd.DataFrame(satir)[["kod", "konu", "durum", "ifade", "olcut", "kanit", "olcumler", "etki", "ele_alinis", "kaynak"]]


def sozluk(bag) -> list[dict]:
    kay = bag.veri.setdefault("varsayimlar", varsayilan_kayit())
    return [asdict(v) for v in kay.values()]


def _bicim(x):
    if isinstance(x, float):
        return f"{x:.4g}"
    return str(x)
