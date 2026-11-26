"""Aşama 9c - Akademik rapor (PDF).

HTML olarak kurulur ve Qt (QTextDocument + QPrinter) ile PDF'e basılır;
ek bağımlılık gerektirmez. Tüm sayılar çalışma anındaki sonuçlardan gelir.
"""
from __future__ import annotations

import datetime as _dt
import html
from pathlib import Path

import numpy as np

from . import MOTOR_ADI, __version__
from . import yapilandirma as Y
from .kayit import BASARILI, HATA, KISMEN, VERI_BEKLIYOR, LOG, Baglam

GEN = 610  # rapor içi görsel genişliği (px, ~A4 metin genişliği)


def _f(v, n=1):
    try:
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return "–"
        s = f"{float(v):,.{n}f}"
        return s.replace(",", "X").replace(".", ",").replace("X", ".")
    except Exception:
        return html.escape(str(v))


def _tablo(df, sutunlar: dict, n=1, baslik=None) -> str:
    t = [f'<p class="tb">{html.escape(baslik)}</p>' if baslik else ""]
    t.append('<table cellspacing="0" cellpadding="3" width="100%">')
    t.append("<tr>" + "".join(f"<th>{html.escape(a)}</th>" for a in sutunlar.values()) + "</tr>")
    for _, r in df.iterrows():
        hucre = []
        for k in sutunlar:
            v = r[k]
            if isinstance(v, (int, np.integer)):
                hucre.append(f'<td align="right">{v:,}'.replace(",", ".") + "</td>")
            elif isinstance(v, (float, np.floating)):
                hucre.append(f'<td align="right">{_f(v, n)}</td>')
            else:
                hucre.append(f"<td>{html.escape(str(v))}</td>")
        t.append("<tr>" + "".join(hucre) + "</tr>")
    t.append("</table>")
    return "".join(t)


def _sekil(yol: Path, alt: str) -> str:
    if not yol.exists():
        return ""
    from PIL import Image

    with Image.open(yol) as im:
        w, h = im.size
    maks_yuk = 900  # A4 metin yüksekliğine sığması için (başlık + altyazı payı)
    gen = int(min(GEN, maks_yuk * w / h))
    return (f'<p align="center"><img src="{yol.as_posix()}" width="{gen}" height="{int(gen * h / w)}"></p>'
            f'<p class="alt">{html.escape(alt)}</p>')


def _html(bag: Baglam) -> str:
    P = bag.parametreler
    H_ = Y.KLASORLER["harita"]
    G_ = Y.KLASORLER["grafik"]
    d = bag.veri["dem"]
    oz = bag.veri["senaryo_ozet"]
    crs = bag.veri.get("crs", {})
    alt_oz = bag.veri.get("altyapi_ozet")
    kar = bag.veri.get("kararlilik", {})
    env = bag.veri.get("envanter", {})
    surum = bag.surumler
    tarih = _dt.date.today().strftime("%d.%m.%Y")
    adlar = list(bag.veri["senaryolar"])
    kir = d.get("kirma_katmani")
    en_kir = kir.sort_values("maks_kazi_m", ascending=False).iloc[0] if kir is not None and len(kir) else None
    alan_km2 = float(oz["calisma_alani_km2"].iloc[0])
    kap = bag.veri["kapsama"]["alan_km2"].iloc[0]

    def ys(ad, sinif="yagmursuyu_hatti", alan="oran_30m_ici_yuzde"):
        r = alt_oz[(alt_oz.senaryo == ad) & (alt_oz.sinif == sinif) & (alt_oz.hat == "TUM")]
        return r.iloc[0][alan] if len(r) else np.nan

    stil = """<style>
    body { font-family: 'Georgia'; font-size: 9.5pt; color:#191919; }
    h1 { font-family:'Helvetica Neue'; font-size: 17pt; color:#0e3d7e; margin-bottom:2px; }
    h2 { font-family:'Helvetica Neue'; font-size: 12.5pt; color:#0e3d7e; margin-top:16px; border-bottom:1px solid #999; }
    h3 { font-family:'Helvetica Neue'; font-size: 10.5pt; color:#1b64be; margin-top:10px; }
    p { text-align: justify; margin-top:3px; margin-bottom:5px; line-height:125%; }
    table { border-collapse: collapse; font-family:'Helvetica Neue'; font-size: 7.5pt; margin-bottom:6px; }
    th { background-color:#1f4e79; color:white; border:1px solid #1f4e79; font-weight:bold; }
    td { border:1px solid #c8c8c8; }
    .alt { font-size: 8pt; color:#444444; text-align:center; font-style: italic; margin-bottom:10px; }
    .tb { font-family:'Helvetica Neue'; font-size:8.5pt; font-weight:bold; color:#333; margin-bottom:2px; }
    .kutu { background-color:#eef4fb; border:1px solid #9dc8f7; padding:6px; }
    .uyari { background-color:#fff4e0; border:1px solid #f2a600; padding:6px; }
    .kucuk { font-size:8pt; color:#555; }
    </style>"""
    h = [f"<html><head><meta charset='utf-8'>{stil}</head><body>"]
    h.append(f"<h1>Bilecik Şehir Merkezi Drenaj Ağı Senaryoları ve Yağmur Suyu Altyapısının Mekânsal Karşılaştırması</h1>")
    h.append(f"<p class='kucuk'>Teknik/akademik rapor · {tarih} · {MOTOR_ADI} v{__version__} · "
             f"QGIS {html.escape(str(surum.get('qgis')))}, GDAL {surum.get('gdal')}, PROJ {surum.get('proj')}</p>")

    # Özet
    s0, s1, s2 = adlar[0], adlar[1], adlar[-1]
    ekip = (kar.get("ekip") or {}).get("ozet")
    ekip_cumle = ""
    if ekip is not None and len(ekip):
        r = ekip.iloc[-1]
        ekip_cumle = (f" Ekibin mevcut senaryo rasterı ile en yüksek karşılıklı örtüşme {oz['esik_ha'].iloc[-1]:g} ha senaryosunda "
                      f"elde edilmiştir (ekip hücrelerinin %{_f(r['ekip_hucrelerinin_30m_ici_yuzde'],0)}'i, model ağının "
                      f"%{_f(r['model_aginin_30m_ici_yuzde'],0)}'i karşı ağa ≤30 m).")
    h.append("<h2>Özet</h2>")
    h.append(
        f"<p>Bu çalışmada Bilecik şehir merkezi plan sınırı ({_f(alan_km2,2)} km²) için 30 m çözünürlüklü DEM'den D8 akış "
        f"modeliyle üç drenaj senaryosu (katkı alanı eşiği {', '.join(f'{x:g}' for x in P.esikler_ha)} ha) üretilmiş, "
        f"Strahler yöntemiyle sınıflandırılmış ve CAD çizimlerinden elde edilen yağmur suyu altyapısıyla karşılaştırılmıştır. "
        f"Eşikler hücre sayısıyla değil, her hücrenin elipsoidal gerçek alanı ({_f(bag.veri['hidro']['ort_hucre_m2'],2)} m²) ile "
        f"uygulanmıştır. Toplam akarsu uzunluğu {_f(oz['toplam_uzunluk_km'].iloc[0])}–{_f(oz['toplam_uzunluk_km'].iloc[-1])} km, "
        f"drenaj yoğunluğu {_f(oz['drenaj_yogunlugu_km_km2'].iloc[0],2)}–{_f(oz['drenaj_yogunlugu_km_km2'].iloc[-1],2)} km/km² "
        f"aralığındadır. Yağmur suyu hatlarının %{_f(ys(s0),0)} ({s0.replace('_',',')}) ile %{_f(ys(s2),0)} ({s2}) arası bölümü "
        f"bir akım yoluna 30 m'den yakındır.{ekip_cumle} DEM'de Karasu boğazında radar kaynaklı yapay bir set saptanmış ve "
        f"hibrit kırma-doldurma koşullandırmasıyla giderilmiştir. Yağış ve hidrodinamik taşkın simülasyonu kapsam dışıdır.</p>")

    # 1 Veri
    h.append("<h2>1. Veri ve Kaynaklar</h2>")
    dem = env.get("rasterler", {}).get("dem_utm35_30m", {})
    h.append(f"<p><b>DEM.</b> <i>dem_utm35_30m.tif</i> (EPSG:32635, 30 m; orijinal 1″ EPSG:4326 DEM'den bilineer üretilmiş), "
             f"SHA-256 <span class='kucuk'>{dem.get('sha256','')[:16]}…</span>. Geçerli hücre oranı %{_f(100*dem.get('gecerli_oran',np.nan),1)}; "
             "39–40°K/29–30°D paftası orijinalde NoData'dır. Yükseklikler büyük olasılıkla elipsoit tabanlıdır (deniz ≈37 m); "
             "bu durum akış yönlerini etkilemez, mutlak kotlar raporlanırken dikkate alınmalıdır.</p>")
    h.append("<p><b>CAD.</b> Güney Hat-1, 2, 3 ve Kuzey Hat-3 DWG çizimleri ODA File Converter + GDAL ile GeoPackage'a "
             f"dönüştürülmüş, EPSG:5254 (TUREF/TM30) <b>geçici</b> varsayımıyla tanımlanmıştır. Sınıflandırma yalnızca CAD katman "
             f"adlarına dayanır. Çalışma alanı SNR_PLAN çiziminin en büyük poligonudur.</p>")
    akk = bag.veri["altyapi_kk"]
    ak_ozet = akk.groupby("sinif")[["ham", "yinelenen", "aykiri", "sifir", "kullanilan"]].sum().reset_index()
    ak_ozet["sinif"] = ak_ozet["sinif"].map(Y.SINIF_ADLARI)
    h.append(_tablo(ak_ozet, {"sinif": "Altyapı sınıfı", "ham": "Ham öğe", "yinelenen": "Yinelenen/parça",
                              "aykiri": "Aykırı", "sifir": "Sıfır uzunluk", "kullanilan": "Kullanılan"}, 0,
                    "Tablo 1. CAD altyapı sınıfları ve geometri denetimi"))
    if env.get("ekip_senaryo_benzersiz_sayisi", 3) < 3:
        h.append("<p class='uyari'><b>Veri sorunu:</b> Ekipten gelen <i>senaryo_1</i>, <i>senaryo_2</i> ve <i>senaryo_3</i> "
                 "rasterları SHA-256 ile bayt bayt aynıdır; elde gerçekte tek ekip senaryosu vardır.</p>")

    # 2 Yöntem
    h.append("<h2>2. Yöntem</h2>")
    h.append(f"<h3>2.1 CRS</h3><p>Analiz CRS'i DEM'in yerel CRS'i olan WGS 84/UTM 35N'dir; raster yeniden örneklenmemiş, CAD "
             f"vektörleri dönüştürülmüştür ({html.escape(str(crs.get('donusum','')))}, beyan edilen doğruluk {crs.get('donusum_dogrulugu_m')} m). "
             f"Bilecik, UTM 35 merkez meridyeninin 3° doğusunda kaldığından nokta ölçek çarpanı k={_f(crs.get('utm_olcek_k',np.nan),6)}'dir; "
             "tüm uzunluklar k, alanlar k² ile düzeltilmiştir.</p>")
    dy_, dk = d["dolum_yalniz"], d["dolum"]
    h.append("<h3>2.2 DEM ön işleme ve analiz alanı</h3>")
    h.append(f"<p>Tam il DEM'i yerine, {P.kaba_cozunurluk_m:g} m'ye ortalama ile indirgenmiş DEM'de çalışma alanını besleyen katkı "
             f"alanı (≈{_f(d['katki_alani_km2_90m'],0)} km²) belirlenmiş; analiz alanı bu alan + {P.alan_tamponu_m/1000:g} km tampon olarak "
             f"30 m kaynak ızgarasına hizalı kesilmiştir ({d['alan_boyut'][0]}×{d['alan_boyut'][1]} hücre). "
             f"Yalnız Wang & Liu (2006) doldurması {_f(dy_['doldurulan_alan_km2'],1)} km²'lik, en derin noktası {_f(dy_['max_dolum_m'],0)} m olan "
             f"yapay bir göl üretmiştir. Bunun nedeni, Karasu boğazında (Bilecik kuzeyi) radar gölgesi/yansıma kaynaklı, vadiyi "
             f"~150–250 m yükseklikte kapatan hatalı DEM değerleridir (Şekil 10). Bu nedenle Lindsay (2016) hibrit yaklaşımı "
             f"uygulanmıştır: doldurma derinliği ≥{P.kirma_min_derinlik_m:g} m olan çöküntüler Dijkstra tabanlı en düşük kazı maliyetli "
             f"yol ile kırılmış, kalan küçük çukurlar Wang & Liu (min. eğim {P.min_egim_derece:g}°) ile doldurulmuştur. Sonuçta dolgu alanı "
             f"{_f(dk['doldurulan_alan_km2'],2)} km² (maks. {_f(dk['max_dolum_m'],1)} m), kazı {dk['kazilan_hucre']} hücre olmuştur"
             + (f"; en büyük kırma {_f(en_kir['uzunluk_m'],0)} m uzunluğunda ve en fazla {_f(en_kir['maks_kazi_m'],0)} m derinliktedir." if en_kir is not None else ".")
             + "</p>")
    h.append("<h3>2.3 Akış yönü, birikim, eşikler ve Strahler</h3>")
    esik = oz[["senaryo", "esik_ha", "esik_m2", "esik_hucre_esdeger"]]
    h.append(f"<p>D8 en dik iniş yönü (O'Callaghan & Mark, 1984; köşegen mesafe √2·30 m) hesaplanmış, akış birikimi hücre başına "
             f"<b>gerçek elipsoidal alan</b> (pyproj alan ölçeği, k²) ağırlığıyla m² cinsinden biriktirilmiştir. Akarsu hücresi: birikim ≥ eşik. "
             f"Strahler (1957) sırası topolojik sıralama üzerinden hesaplanmış, akarsu bağlantıları kaynak/kavşak arası çizgilere dönüştürülmüştür.</p>")
    h.append(_tablo(esik, {"senaryo": "Senaryo", "esik_ha": "Eşik (ha)", "esik_m2": "Eşik (m²)",
                           "esik_hucre_esdeger": "Gerçek hücre eşdeğeri"}, 2, "Tablo 2. Senaryo eşikleri"))
    h.append(f"<h3>2.4 Karşılaştırma ve kararlılık</h3><p>Her altyapı öğesi için en yakın akım yoluna mesafe, kesişim noktaları ve "
             f"{', '.join(f'{x:g}' for x in P.yakinlik_esikleri_m)} m tamponlar içinde kalan uzunluk hesaplanmıştır. "
             f"Akım yolu tarafındaki karşılaştırma yalnızca altyapı verisinin bulunduğu kapsama alanında ({_f(kap,2)} km², çalışma "
             f"alanının %{_f(100*kap/alan_km2,1)}'i) yapılmıştır. Kararlılık sınıfı: öğenin akım yoluna ≤{P.kararlilik_esigi_m:g} m olduğu "
             f"senaryo sayısıdır.</p>")
    h.append(_tablo(__import__("pandas").DataFrame([{"p": k, "v": str(v)} for k, v in vars(P).items()]),
                    {"p": "Parametre", "v": "Değer"}, 0, "Tablo 3. Analiz parametreleri"))

    # 3 Bulgular
    h.append("<h2>3. Bulgular</h2><h3>3.1 Drenaj senaryoları</h3>")
    h.append(_tablo(oz, {"senaryo": "Senaryo", "segment_sayisi": "Segment", "toplam_uzunluk_km": "Uzunluk (km)",
                         "drenaj_yogunlugu_km_km2": "Yoğunluk (km/km²)", "maks_strahler": "Maks. sıra",
                         "kenar_etkili_uzunluk_km": "Kenar etkili (km)", "kirma_uzerinde_uzunluk_km": "Kırma üzerinde (km)"}, 2,
                    "Tablo 4. Senaryo istatistikleri (çalışma alanı)"))
    b_ = kar.get("uzunluk_esik_ussu")
    rb = bag.veri["catallanma"]
    h.append(f"<p>Ağ uzunluğu eşikle L ∝ A<sup>b</sup> biçiminde ölçeklenmektedir (b={_f(b_,2)}). Çatallanma oranları "
             f"{_f(rb['Rb'].min(),1)}–{_f(rb['Rb'].max(),1)} aralığında olup doğal ağlar için bildirilen 3–5 aralığıyla büyük ölçüde uyumludur; "
             "en yüksek sıralarda örnek sayısı çok az olduğundan oranlar güvenilir değildir. "
             f"0,5 ha eşiği 30 m DEM'de yalnızca {_f(oz['esik_hucre_esdeger'].iloc[0],1)} hücreye karşılık gelir; bu senaryonun 1. derece "
             "kolları DEM gürültüsüne duyarlıdır ve kentsel yüzeyde (yol, bina) gerçek akım yollarını temsil etmeyebilir.</p>")
    for n, a in enumerate(adlar):
        pass
    h.append(_sekil(H_ / "05_senaryo_karsilastirma.png", "Şekil 5. Üç senaryonun Strahler sınıflaması (ayrıntılı haritalar: Şekil 2–4)"))
    h.append(_sekil(G_ / "g1_strahler_uzunluk.png", "Grafik 1. Strahler sırasına göre akarsu uzunluğu"))
    h.append("<h3>3.2 Altyapı ile karşılaştırma</h3>")
    if alt_oz is not None:
        t = alt_oz[alt_oz.hat == "TUM"].copy()
        t["sinif_adi"] = t["sinif_adi"]
        cizgi = t[t.sinif.isin(Y.CIZGI_SINIFLARI)]
        h.append(_tablo(cizgi, {"senaryo": "Senaryo", "sinif_adi": "Sınıf", "net_uzunluk_m": "Net uzunluk (m)",
                                "medyan_mesafe_m": "Medyan mesafe (m)", "oran_15m_ici_yuzde": "≤15 m (%)",
                                "oran_30m_ici_yuzde": "≤30 m (%)", "oran_60m_ici_yuzde": "≤60 m (%)",
                                "kesisim_sayisi": "Kesişim"}, 1, "Tablo 5. Çizgi altyapının akım yollarına yakınlığı"))
        nokta = t[t.sinif.isin(Y.NOKTA_SINIFLARI)]
        h.append(_tablo(nokta, {"senaryo": "Senaryo", "sinif_adi": "Sınıf", "oge_sayisi": "Öğe",
                                "medyan_mesafe_m": "Medyan mesafe (m)", "p90_mesafe_m": "P90 (m)",
                                "oge_15m_ici_yuzde": "≤15 m (%)", "oge_30m_ici_yuzde": "≤30 m (%)",
                                "medyan_katki_alani_ha": "Medyan katkı alanı (ha)"}, 1,
                        "Tablo 6. Rögar ve ızgaraların akım yollarına yakınlığı"))
        h.append(f"<p>Yağmur suyu hatlarının akım yollarına yakınlığı eşik büyüdükçe azalmaktadır (≤30 m: %{_f(ys(s0),0)} → %{_f(ys(s2),0)}). "
                 f"Bu beklenen bir sonuçtur: kentsel yağmur suyu hatları yol eksenlerini izler ve yollar topografik olarak vadi tabanlarına "
                 f"yakın uzanır; ince eşikte akım yolu yoğunluğu arttıkça rastlantısal yakınlık da artar. Olası menfezlerin "
                 f"%{_f(ys(s0,'menfez_olasi'),0)}'i ≤30 m içindedir; menfezlerin akım yolu geçişlerinde konumlanması beklendiğinden bu, "
                 "katman adına dayalı 'menfez' sınıflamasını destekleyen dolaylı bir kanıttır.</p>")
        h.append(_sekil(H_ / "06_altyapi_akim_yolu_karsilastirmasi.png", "Şekil 6. Akım yolları ve CAD altyapısı"))
        h.append(_sekil(G_ / "g3_mesafe_dagilimi.png", "Grafik 2. Altyapı öğelerinin akım yollarına mesafe dağılımı"))
        aa = bag.veri["akim_altyapi_ozet"]
        if len(aa):
            ag = aa.groupby(["senaryo", "karsilanma"])["uzunluk_m"].sum().unstack(fill_value=0)
            ag = (ag.div(ag.sum(axis=1), axis=0) * 100).reset_index()
            sut = {"senaryo": "Senaryo", **{c: c + " (%)" for c in ag.columns if c != "senaryo"}}
            h.append(_tablo(ag, sut, 1, "Tablo 7. Kapsama alanındaki akım yollarının yağmur suyu hattına mesafesi"))
            h.append(_sekil(H_ / "08_akim_yolu_altyapi_mesafesi.png",
                            "Şekil 8. Altyapıdan uzak akım yolları (saha doğrulaması için aday kesimler)"))
    h.append("<h3>3.3 Senaryo kararlılığı</h3>")
    if kar:
        ko = kar["oge_kararlilik"]
        sut = {"sinif_adi": "Sınıf", **{c: c for c in ko.columns if c != "sinif_adi"}}
        h.append(_tablo(ko, sut, 0, "Tablo 8. Öğe kararlılığı (≤30 m, 3 senaryo)"))
        h.append(_sekil(G_ / "g4_kararlilik.png", "Grafik 3. Kararlılık sınıflarının dağılımı"))
        h.append(_sekil(H_ / "07_senaryo_kararliligi.png", "Şekil 7. Altyapı öğelerinin senaryo kararlılığı"))
        sk = kar["strahler_kaymasi"]
        h.append(_tablo(sk, {"karsilastirma": "Karşılaştırma", "sira_farki": "Sıra farkı", "hucre": "Hücre",
                             "oran_yuzde": "Oran (%)"}, 1, "Tablo 9. Aynı hücrede Strahler sırasının eşiğe göre kayması"))
        h.append("<p>Strahler sırası eşiğe bağlı göreli bir ölçüdür: aynı vadi tabanı ince eşikte 1–2 sıra daha yüksek "
                 "sınıflanmaktadır. Bu nedenle sıra değerleri senaryolar arasında doğrudan karşılaştırılmamalı, ekip bulguları "
                 "raporlanırken kullanılan eşik mutlaka belirtilmelidir.</p>")
        yd = kar.get("yontem_duyarliligi")
        if yd is not None:
            h.append(_tablo(yd, {"senaryo": "Senaryo", "hibrit_hucre": "Hibrit (hücre)", "yalniz_doldurma_hucre": "Yalnız doldurma (hücre)",
                                 "jaccard": "Jaccard", "hibrit_in_doldurmaya_1hucre_ici_yuzde": "Hibrit→doldurma ≤1 hücre (%)",
                                 "doldurma_nin_hibrite_1hucre_ici_yuzde": "Doldurma→hibrit ≤1 hücre (%)"}, 3,
                            "Tablo 10. DEM koşullandırma yöntemine duyarlılık"))
            h.append("<p>Düşük Jaccard değerleri, yalnız doldurmanın Karasu vadi tabanında (yapay göl) paralel ve yapay akım yolları "
                     "ürettiğini gösterir; vadi tabanı dışındaki ağ iki yöntemde de büyük ölçüde aynıdır. Hibrit yöntem esas alınmıştır.</p>")
        if ekip is not None:
            h.append(_tablo(ekip, {"senaryo": "Model senaryosu", "ekip_ag_uzunlugu_yaklasik_km": "Ekip ağı (≈km)",
                                   "model_ag_uzunlugu_km": "Model ağı (km)",
                                   "ekip_hucrelerinin_30m_ici_yuzde": "Ekip→model ≤30 m (%)",
                                   "model_aginin_30m_ici_yuzde": "Model→ekip ≤30 m (%)",
                                   "sinif_sira_spearman_rho": "Spearman ρ"}, 2,
                            "Tablo 11. Ekip senaryosu (senaryo_1) ile karşılaştırma"))
            h.append(f"<p>Ekip rasterının sınıf değerleri {kar['ekip']['siniflar']} olup ardışık değildir; Strahler sırası olduğu "
                     "doğrulanamamıştır. Sınıf–sıra korelasyonu bu nedenle yalnızca betimleyici olarak verilmiştir.</p>")
            h.append(_sekil(H_ / "09_ekip_senaryosu_karsilastirma.png", "Şekil 9. Ekip senaryosu ve model ağı"))
    h.append(_sekil(H_ / "10_dem_yapayligi_ve_kirma.png", "Şekil 10. Karasu boğazındaki DEM yapaylığı ve kırma çözümü"))
    if bag.veri.get("bina_ozet") is not None:
        h.append("<h3>3.4 Bina</h3>" + _tablo(bag.veri["bina_ozet"], {c: c for c in bag.veri["bina_ozet"].columns}, 1))

    # 4 Kalite kontrol
    h.append("<h2>4. Kalite Kontrol</h2>")
    import pandas as pd

    kk = pd.DataFrame(bag.kalite)
    kk["deger"] = kk["deger"].astype(str).str.slice(0, 60)
    h.append(_tablo(kk[["kategori", "kontrol", "sonuc", "deger"]],
                    {"kategori": "Kategori", "kontrol": "Denetim", "sonuc": "Sonuç", "deger": "Değer"}, 2,
                    "Tablo 12. Otomatik kalite kontrol denetimleri"))

    # 5 Sınırlılıklar
    h.append("<h2>5. Sınırlılıklar</h2><ul>")
    for m in [
        "CAD verisinin CRS'i (EPSG:5254 TUREF/TM30) çizimlerde kayıtlı değildir; dolaylı kanıta dayalı geçici varsayımdır. "
        "Yanlış CRS durumunda tüm yakınlık sonuçları değişebilir.",
        "30 m DEM kentsel mikro topografyayı (yol eğimi, bordür, bina) temsil etmez; akım yolları ±15–30 m konum belirsizliği taşır. "
        "0,5 ha eşiği bu çözünürlükte ~5,6 hücredir ve ince kolları gürültüye duyarlıdır. Ekibin bahsettiği 12,5 m DEM elde değildir.",
        "DEM'de Karasu boğazındaki yapay set kırma ile giderilmiştir; kırma yolu gerçek talveg değil, en düşük maliyetli tahmindir.",
        "Karasu ana kolunun katkı alanı eksik pafta (39–40°K, 29–30°D NoData) nedeniyle kesiktir; ana kolun Strahler sırası ve "
        "katkı alanı olduğundan küçük hesaplanmış olabilir (kenar etkili segmentler işaretlenmiştir).",
        "Altyapı verisi yalnızca dört hattı ve çalışma alanının yaklaşık %" + _f(100 * kap / alan_km2, 0) + "'ini kapsar; "
        "sınıflandırma yalnızca CAD katman adlarına dayanır. Kanalizasyon yalnızca birkaç CAD parçasıyla temsil edilmektedir.",
        "Bina, imar, mevcut altyapı (Altyapılar XREF) verileri yoktur; bina karşılaştırması yapılamamıştır.",
        "Ekip senaryoları özdeştir ve sınıf anlamı belirsizdir; senaryolar arası ekip karşılaştırması yapılamamıştır.",
        "Yağış, sızma ve hidrodinamik taşkın simülasyonu kapsam dışıdır; sonuçlar yalnızca topografik akım yollarını ifade eder.",
        "Yükseklikler büyük olasılıkla elipsoit tabanlıdır; mutlak kotlar ortometrik kot olarak yorumlanmamalıdır."]:
        h.append(f"<li><p>{html.escape(m)}</p></li>")
    h.append("</ul>")

    # 6 Durum
    h.append("<h2>6. İşlem Durumu</h2>")
    ad_df = pd.DataFrame([{"adim": a.ad, "durum": a.durum, "aciklama": a.aciklama} for a in bag.adimlar])
    h.append(_tablo(ad_df, {"adim": "Aşama", "durum": "Durum", "aciklama": "Açıklama"}, 0, "Tablo 13. Aşama durumları"))
    h.append("<p><b>Veri bekleyen:</b> " + "; ".join(f"{html.escape(a)} ({html.escape(b)})" for a, b, _ in Y.BEKLENEN_VERILER) + ".</p>")

    # Kaynakça
    h.append("<h2>Kaynakça</h2><p class='kucuk'>"
             "Horton, R.E. (1945). Erosional development of streams and their drainage basins. <i>GSA Bulletin</i>, 56(3), 275–370.<br>"
             "Lindsay, J.B. (2016). Efficient hybrid breaching-filling sink removal methods for flow path enforcement in digital "
             "elevation models. <i>Hydrological Processes</i>, 30(6), 846–857.<br>"
             "Montgomery, D.R. & Dietrich, W.E. (1992). Channel initiation and the problem of landscape scale. <i>Science</i>, 255, 826–830.<br>"
             "O'Callaghan, J.F. & Mark, D.M. (1984). The extraction of drainage networks from digital elevation data. "
             "<i>Computer Vision, Graphics, and Image Processing</i>, 28(3), 323–344.<br>"
             "Strahler, A.N. (1957). Quantitative analysis of watershed geomorphology. <i>Transactions AGU</i>, 38(6), 913–920.<br>"
             "Wang, L. & Liu, H. (2006). An efficient method for identifying and filling surface depressions in digital elevation "
             "models for hydrologic analysis and modelling. <i>IJGIS</i>, 20(2), 193–213.</p>")
    h.append("<p class='kucuk'>Provenans (kaynak SHA-256, algoritma sürümleri, işlem kayıtları): "
             "ciktilar/kayitlar/provenans.json ve islem_*.log.</p>")
    h.append("</body></html>")
    return "".join(h)


def yaz(bag: Baglam) -> Path:
    from . import ortam

    ortam.qgis_uygulamasi()
    from PyQt5.QtCore import QMarginsF
    from PyQt5.QtGui import QPageLayout, QPageSize, QTextDocument
    from PyQt5.QtPrintSupport import QPrinter

    yol = Y.KLASORLER["rapor"] / "Bilecik_Drenaj_Akademik_Rapor.pdf"
    metin = _html(bag)
    (Y.KLASORLER["rapor"] / "Bilecik_Drenaj_Akademik_Rapor.html").write_text(metin, encoding="utf-8")
    yazici = QPrinter(QPrinter.HighResolution)
    yazici.setOutputFormat(QPrinter.PdfFormat)
    yazici.setOutputFileName(str(yol))
    yazici.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(18, 16, 18, 16), QPageLayout.Millimeter))
    yazici.setDocName("Bilecik Drenaj Akademik Rapor")
    belge = QTextDocument()
    belge.setDocumentMargin(0)
    belge.setHtml(metin)
    belge.print_(yazici)
    LOG.info("Rapor: %s (%.1f MB)", yol.name, yol.stat().st_size / 1e6)
    return yol
