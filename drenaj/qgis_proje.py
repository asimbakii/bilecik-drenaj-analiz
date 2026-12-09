"""Aşama 9d - Analiz GeoPackage'ı ve YENİ QGIS projesi (.qgz).

Mevcut ``Bilecik_Drenaj.qgz`` değiştirilmez; sonuçlar
``ciktilar/qgis/Bilecik_Drenaj_Analiz.qgz`` projesine göreli yollarla yazılır.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from . import yapilandirma as Y
from .haritalar import KARARLILIK_RENK, KARSILANMA_RENK, MAVI_RAMPA
from .kayit import LOG, Baglam

GPKG_ADI = "analiz_sonuclari.gpkg"
PROJE_ADI = "Bilecik_Drenaj_Analiz.qgz"


def geopackage_yaz(bag: Baglam) -> Path:
    import geopandas as gpd
    from shapely.geometry import box

    yol = Y.KLASORLER["qgis"] / GPKG_ADI
    if yol.exists():
        yol.unlink()
    katmanlar: dict = {}
    katmanlar["calisma_alani"] = bag.veri["calisma_alani"]
    katmanlar["altyapi_kapsama_alani"] = bag.veri["kapsama"]
    d = bag.veri["dem"]
    katmanlar["analiz_alani_siniri"] = gpd.GeoDataFrame(
        {"ad": ["Hidrolojik analiz alanı (katkı alanı + tampon)"], "katki_alani_km2_90m": [d["katki_alani_km2_90m"]]},
        geometry=[box(*d["alan_kapsam"])], crs=Y.ANALIZ_CRS)
    for ad, S in bag.veri["senaryolar"].items():
        katmanlar[f"drenaj_{ad}"] = S["gdf"]
    alt = bag.veri["altyapi_sonuc"]
    for s in alt["sinif"].unique():
        g = alt[alt["sinif"] == s].copy()
        katmanlar[f"altyapi_{s}"] = g
    kes = bag.veri.get("kesisimler")
    if kes is not None and len(kes):
        katmanlar["kesisim_noktalari"] = kes
    for ad, g in bag.veri.get("akim_altyapi", {}).items():
        katmanlar[f"akim_yolu_altyapi_mesafesi_{ad}"] = g
    kir = d.get("kirma_katmani")
    if kir is not None and len(kir):
        katmanlar["dem_kirma_yollari"] = kir
    if bag.veri.get("bina_sonuc") is not None:
        katmanlar["bina_maruziyet"] = bag.veri["bina_sonuc"]
    if bag.veri.get("tesis_sonuc") is not None:
        katmanlar["kritik_tesisler"] = bag.veri["tesis_sonuc"]
    if bag.veri.get("yol_kesisim") is not None:
        katmanlar["yol_akim_kesisimleri"] = bag.veri["yol_kesisim"]
    if bag.veri.get("boru_sonuc") is not None:
        katmanlar["boru_envanteri"] = bag.veri["boru_sonuc"]
    osm = bag.veri.get("osm") or {}
    if osm.get("yol") is not None:
        y = osm["yol"]
        katmanlar["osm_arac_yollari"] = y[y["arac_yolu"]][[c for c in ("id", "name", "highway", "bridge", "geometry") if c in y]].clip(
            bag.veri["calisma_alani"])
    ncz = bag.veri.get("ncz") or {}
    if ncz.get("kurum") is not None:
        katmanlar["netcad_resmi_kurum"] = ncz["kurum"]
    for ad, g in katmanlar.items():
        g = g.copy()
        for c in g.columns:
            if g[c].dtype == bool:
                g[c] = g[c].astype(int)
        g.to_file(yol, layer=ad, driver="GPKG")
    bag.veri["gpkg_katmanlari"] = list(katmanlar)
    LOG.info("GeoPackage: %s (%d katman)", yol.name, len(katmanlar))
    return yol


def _renk(h):
    from qgis.PyQt.QtGui import QColor

    return QColor(h)


def _strahler_stil(lyr, maks):
    from qgis.core import QgsGraduatedSymbolRenderer, QgsLineSymbol, QgsRendererRange

    araliklar = []
    for u in range(1, maks + 1):
        renk = MAVI_RAMPA[min(int(round((u - 1) / max(maks - 1, 1) * (len(MAVI_RAMPA) - 1))), len(MAVI_RAMPA) - 1)]
        sem = QgsLineSymbol.createSimple({"color": renk, "width": str(0.2 + 0.18 * u), "capstyle": "round"})
        araliklar.append(QgsRendererRange(u - 0.5, u + 0.5, sem, f"Strahler {u}"))
    r = QgsGraduatedSymbolRenderer("strahler", araliklar)
    lyr.setRenderer(r)


def _kategorik(lyr, alan, renkler: dict, geom: str, boyut=0.6):
    from qgis.core import (QgsCategorizedSymbolRenderer, QgsLineSymbol, QgsMarkerSymbol, QgsRendererCategory)

    kat = []
    for deger in sorted(set(lyr.uniqueValues(lyr.fields().indexOf(alan)))):
        renk = next((v for k, v in renkler.items() if k.lower() in str(deger).lower()), "#999999")
        if geom == "cizgi":
            sem = QgsLineSymbol.createSimple({"color": renk, "width": str(boyut)})
        else:
            sem = QgsMarkerSymbol.createSimple({"name": "circle", "color": renk, "size": str(boyut), "outline_color": "white",
                                                "outline_width": "0.1"})
        kat.append(QgsRendererCategory(deger, sem, str(deger)))
    lyr.setRenderer(QgsCategorizedSymbolRenderer(alan, kat))


def proje_olustur(bag: Baglam) -> Path:
    from . import ortam

    ortam.qgis_uygulamasi()
    from qgis.core import (QgsCoordinateReferenceSystem, QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol, QgsProject,
                           QgsRasterLayer, QgsSingleSymbolRenderer, QgsVectorLayer)

    Q = Y.KLASORLER["qgis"]
    R = Y.KLASORLER["raster"]
    shutil.copy2(bag.veri["dem"]["golgeli"], R / "golgeli_kabartma.tif")
    gpkg = Q / GPKG_ADI
    proje_yolu = Q / PROJE_ADI
    pr = QgsProject.instance()
    pr.clear()
    pr.setCrs(QgsCoordinateReferenceSystem(Y.ANALIZ_CRS))
    pr.setTitle("Bilecik Drenaj Analizi - Sonuçlar (otomatik üretim)")
    pr.writeEntryBool("Paths", "/Absolute", False)
    kok = pr.layerTreeRoot()
    gruplar = {}
    for g in ["Çalışma Alanı", "Maruziyet ve Doğrulama Verileri", "Altyapı Karşılaştırması", "Senaryo Kararlılığı",
              "Drenaj Senaryoları (Strahler)", "DEM ve Kalite", "Altlık"]:
        gruplar[g] = kok.addGroup(g)

    def vektor(katman, ad, grup, gorunur=True):
        lyr = QgsVectorLayer(f"{gpkg}|layername={katman}", ad, "ogr")
        if not lyr.isValid():
            bag.uyar(f"QGIS katmanı geçersiz: {katman}")
            return None
        pr.addMapLayer(lyr, False)
        n = gruplar[grup].addLayer(lyr)
        n.setItemVisibilityChecked(gorunur)
        return lyr

    def raster(dosya, ad, grup, gorunur=False):
        lyr = QgsRasterLayer(str(R / dosya), ad)
        if not lyr.isValid():
            bag.uyar(f"QGIS rasterı geçersiz: {dosya}")
            return None
        pr.addMapLayer(lyr, False)
        n = gruplar[grup].addLayer(lyr)
        n.setItemVisibilityChecked(gorunur)
        return lyr

    # çalışma alanı
    l = vektor("calisma_alani", "Çalışma alanı (SNR plan sınırı)", "Çalışma Alanı")
    l.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({"color": "0,0,0,0", "outline_color": "#d0021b", "outline_width": "0.6"})))
    l = vektor("altyapi_kapsama_alani", "Altyapı veri kapsama alanı", "Çalışma Alanı")
    l.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({"color": "0,0,0,0", "outline_color": "#6a4ce2", "outline_width": "0.4", "outline_style": "dash"})))
    l = vektor("analiz_alani_siniri", "Hidrolojik analiz alanı", "Çalışma Alanı", False)
    l.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({"color": "0,0,0,0", "outline_color": "#444444", "outline_width": "0.4"})))
    # maruziyet ve doğrulama
    mg = "Maruziyet ve Doğrulama Verileri"
    kats = bag.veri.get("gpkg_katmanlari", [])
    if "yol_akim_kesisimleri" in kats:
        l = vektor("yol_akim_kesisimleri", "Yol × akım yolu kesişimleri", mg, False)
        l.setSubsetString("\"senaryo\" = '" + list(bag.veri["senaryolar"])[min(1, len(bag.veri["senaryolar"]) - 1)] + "'")
        l.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({"name": "circle", "color": "#f47230", "size": "1.8",
                                                                             "outline_color": "white", "outline_width": "0.1"})))
    if "kritik_tesisler" in kats:
        l = vektor("kritik_tesisler", "Kritik tesisler (OSM + Netcad)", mg)
        _kategorik(l, "kategori", {"egitim": "#6a4ce2", "saglik": "#00b894", "resmi_kurum": "#191919", "eczane": "#9dc8f7"}, "nokta", 2.4)
    if "boru_envanteri" in kats:
        l = vektor("boru_envanteri", "Yağmur suyu boru envanteri (çap)", mg, False)
        l.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple({"color": "#0e3d7e", "width": "0.9"})))
    if "osm_arac_yollari" in kats:
        l = vektor("osm_arac_yollari", "OSM araç yolları", mg, False)
        l.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple({"color": "#8c8c8c", "width": "0.3"})))
    if "netcad_resmi_kurum" in kats:
        l = vektor("netcad_resmi_kurum", "Resmi kurum alanları (Netcad)", mg, False)
        l.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({"color": "0,0,0,0", "outline_color": "#191919", "outline_width": "0.4"})))
    if "bina_maruziyet" in kats:
        ad2 = list(bag.veri["senaryolar"])[min(1, len(bag.veri["senaryolar"]) - 1)]
        l = vektor("bina_maruziyet", f"Binalar - akım yoluna mesafe ({ad2})", mg)
        from qgis.core import QgsGraduatedSymbolRenderer, QgsRendererRange

        aralik = []
        for a_, b_, renk, et in [(0, 15, "#f47230", "≤15 m"), (15, 30, "#f2a600", "15–30 m"), (30, 1e6, "#d9d9d9", ">30 m")]:
            aralik.append(QgsRendererRange(a_, b_, QgsFillSymbol.createSimple({"color": renk, "outline_style": "no"}), et))
        l.setRenderer(QgsGraduatedSymbolRenderer(f"mesafe_m_{ad2}", aralik))
    # altyapı
    alt_grup = "Altyapı Karşılaştırması"
    if "kesisim_noktalari" in bag.veri.get("gpkg_katmanlari", []):
        l = vektor("kesisim_noktalari", "Akım yolu × hat kesişimleri", alt_grup, False)
        l.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({"name": "cross2", "color": "#0b0b0b", "size": "2.6"})))
    stil = {"yagmursuyu_hatti": ("Yağmur suyu hatları", {"color": "#191919", "width": "0.5"}),
            "kanalizasyon": ("Mevcut kanalizasyon (CAD parçaları)", {"color": "#8c564b", "width": "0.8"}),
            "menfez_olasi": ("Menfez (olası)", {"color": "#6a4ce2", "width": "0.8"})}
    for s, (ad, st) in stil.items():
        if f"altyapi_{s}" in bag.veri["gpkg_katmanlari"]:
            l = vektor(f"altyapi_{s}", ad, alt_grup)
            l.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple(st)))
    for s, (ad, renk, sekil) in {"rogar": ("Rögarlar", "#ec4647", "circle"), "izgara": ("Izgaralar", "#f2a600", "square")}.items():
        if f"altyapi_{s}" in bag.veri["gpkg_katmanlari"]:
            l = vektor(f"altyapi_{s}", ad, alt_grup)
            l.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({"name": sekil, "color": renk, "size": "1.6", "outline_color": "white", "outline_width": "0.1"})))
    for ad in bag.veri.get("akim_altyapi", {}):
        l = vektor(f"akim_yolu_altyapi_mesafesi_{ad}", f"Akım yolu → yağmur suyu hattı mesafesi ({ad})", alt_grup, False)
        _kategorik(l, "karsilanma", {"≤30": KARSILANMA_RENK["≤30 m: altyapıya yakın"], "30-100": KARSILANMA_RENK["30-100 m: kısmen"],
                                     ">100": KARSILANMA_RENK[">100 m: altyapıdan uzak"]}, "cizgi", 0.8)
    # kararlılık
    for s, ad in [("yagmursuyu_hatti", "Kararlılık - yağmur suyu hatları"), ("rogar", "Kararlılık - rögarlar"),
                  ("izgara", "Kararlılık - ızgaralar")]:
        if f"altyapi_{s}" in bag.veri["gpkg_katmanlari"]:
            l = vektor(f"altyapi_{s}", ad, "Senaryo Kararlılığı", False)
            _kategorik(l, "kararlilik_sinifi", KARARLILIK_RENK, "cizgi" if s == "yagmursuyu_hatti" else "nokta",
                       0.8 if s == "yagmursuyu_hatti" else 2.0)
    # senaryolar
    maks = int(max(S["gdf"]["strahler"].max() for S in bag.veri["senaryolar"].values()))
    for n, (ad, S) in enumerate(bag.veri["senaryolar"].items()):
        l = vektor(f"drenaj_{ad}", f"Drenaj {S['esik_ha']:g} ha (Strahler)", "Drenaj Senaryoları (Strahler)", n == 1)
        _strahler_stil(l, maks)
        raster(f"strahler_{ad}.tif", f"Strahler raster {S['esik_ha']:g} ha", "Drenaj Senaryoları (Strahler)")
    # DEM ve kalite
    if "dem_kirma_yollari" in bag.veri["gpkg_katmanlari"]:
        l = vektor("dem_kirma_yollari", "DEM kırma yolları (Lindsay 2016)", "DEM ve Kalite")
        l.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple({"color": "#ec4647", "width": "0.9"})))
    for dosya, ad in [("dem_degisim_m.tif", "DEM değişimi (koşullu − orijinal, m)"), ("akis_birikimi_ha.tif", "Akış birikimi (ha, gerçek alan)"),
                      ("dem_kosullu.tif", "Koşullandırılmış DEM"), ("hucre_alani_m2.tif", "Gerçek hücre alanı (m²)"),
                      ("akis_yonu_d8.tif", "D8 akış yönü")]:
        raster(dosya, ad, "DEM ve Kalite")
    hs = raster("golgeli_kabartma.tif", "Gölgeli kabartma", "Altlık", True)
    if hs is not None:
        hs.renderer().setOpacity(0.55) if hasattr(hs.renderer(), "setOpacity") else None
    xyz = QgsRasterLayer("type=xyz&url=https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/%7Bz%7D/%7By%7D/%7Bx%7D&zmax=19&zmin=0",
                         "Uydu (Esri World Imagery)", "wms")
    if xyz.isValid():
        pr.addMapLayer(xyz, False)
        gruplar["Altlık"].addLayer(xyz).setItemVisibilityChecked(False)
    _yerlesim(bag, pr)
    pr.write(str(proje_yolu))
    LOG.info("QGIS projesi: %s (%d katman)", proje_yolu.name, len(pr.mapLayers()))
    bag.veri["qgis_proje"] = proje_yolu
    return proje_yolu


def _yerlesim(bag: Baglam, pr) -> None:
    """A3 yatay yerleşim: harita + lejant + ölçek + kuzey oku; 300 DPI PDF/PNG dışa aktarım."""
    from qgis.core import (QgsLayoutExporter, QgsLayoutItemLabel, QgsLayoutItemLegend, QgsLayoutItemMap,
                           QgsLayoutItemPicture, QgsLayoutItemScaleBar, QgsLayoutPoint, QgsLayoutSize, QgsPrintLayout,
                           QgsRectangle, QgsUnitTypes)
    from qgis.PyQt.QtGui import QFont

    yer = QgsPrintLayout(pr)
    yer.initializeDefaults()
    yer.setName("A3 - Drenaj ve Altyapı")
    sayfa = yer.pageCollection().page(0)
    sayfa.setPageSize("A3", 1)  # yatay
    harita = QgsLayoutItemMap(yer)
    harita.attemptMove(QgsLayoutPoint(20, 22, QgsUnitTypes.LayoutMillimeters))
    harita.attemptResize(QgsLayoutSize(285, 262, QgsUnitTypes.LayoutMillimeters))
    b = bag.veri["calisma_alani"].total_bounds
    harita.zoomToExtent(QgsRectangle(b[0] - 300, b[1] - 300, b[2] + 300, b[3] + 300))
    harita.setFrameEnabled(True)
    gorunur = [l for l in pr.mapLayers().values()
               if pr.layerTreeRoot().findLayer(l.id()).isVisible() and l.name() != "Uydu (Esri World Imagery)"]
    harita.setLayers(gorunur)
    harita.setKeepLayerSet(True)
    harita.grid().setEnabled(True)
    harita.grid().setIntervalX(2000)
    harita.grid().setIntervalY(2000)
    harita.grid().setAnnotationEnabled(True)
    harita.grid().setAnnotationPrecision(0)
    harita.grid().setFrameStyle(harita.grid().FrameStyle.Zebra)
    from qgis.core import QgsLayoutItemMapGrid as _G
    for kenar in (_G.Left, _G.Right):
        harita.grid().setAnnotationDirection(_G.Vertical, kenar)
    yer.addLayoutItem(harita)
    baslik = QgsLayoutItemLabel(yer)
    baslik.setText("Bilecik şehir merkezi – drenaj senaryosu (2,5 ha, Strahler) ve CAD yağmur suyu altyapısı")
    baslik.setFont(QFont("Arial", 18, QFont.Bold))
    baslik.attemptMove(QgsLayoutPoint(8, 6, QgsUnitTypes.LayoutMillimeters))
    baslik.attemptResize(QgsLayoutSize(400, 12, QgsUnitTypes.LayoutMillimeters))
    yer.addLayoutItem(baslik)
    lej = QgsLayoutItemLegend(yer)
    lej.setLinkedMap(harita)
    lej.setLegendFilterByMapEnabled(True)
    lej.setTitle("Lejant")
    lej.setAutoUpdateModel(False)
    agac = lej.model().rootGroup()
    for dugum in list(agac.findLayers()):
        if dugum.layer() is not None and dugum.layer().name() in ("Gölgeli kabartma",):
            dugum.parent().removeChildNode(dugum)
    lej.attemptMove(QgsLayoutPoint(312, 22, QgsUnitTypes.LayoutMillimeters))
    yer.addLayoutItem(lej)
    olcek = QgsLayoutItemScaleBar(yer)
    olcek.setStyle("Single Box")
    olcek.setLinkedMap(harita)
    olcek.setUnits(QgsUnitTypes.DistanceKilometers)
    olcek.setUnitLabel("km")
    olcek.setNumberOfSegments(4)
    olcek.setNumberOfSegmentsLeft(0)
    olcek.setUnitsPerSegment(0.5)
    olcek.attemptMove(QgsLayoutPoint(312, 262, QgsUnitTypes.LayoutMillimeters))
    yer.addLayoutItem(olcek)
    kuzey = QgsLayoutItemPicture(yer)
    kuzey.setPicturePath(":/images/north_arrows/layout_default_north_arrow.svg")
    kuzey.attemptMove(QgsLayoutPoint(287, 26, QgsUnitTypes.LayoutMillimeters))
    kuzey.attemptResize(QgsLayoutSize(14, 18, QgsUnitTypes.LayoutMillimeters))
    yer.addLayoutItem(kuzey)
    notu = QgsLayoutItemLabel(yer)
    notu.setText("Projeksiyon: WGS 84 / UTM 35N (EPSG:32635). DEM 30 m, hibrit kırma+doldurma koşullandırma; "
                 "CAD CRS: TUREF/TM30 (V01 hipotez testiyle doğrulandı). Bina: Netcad; yollar: © OpenStreetMap katkıcıları. "
                 "Bilecik Drenaj Analiz Motoru v2 – otomatik üretim.")
    notu.setFont(QFont("Arial", 8))
    notu.attemptMove(QgsLayoutPoint(8, 292, QgsUnitTypes.LayoutMillimeters))
    notu.attemptResize(QgsLayoutSize(400, 5, QgsUnitTypes.LayoutMillimeters))
    yer.addLayoutItem(notu)
    pr.layoutManager().addLayout(yer)
    ex = QgsLayoutExporter(yer)
    ayar = QgsLayoutExporter.PdfExportSettings()
    ayar.dpi = bag.parametreler.harita_dpi
    hedef = Y.KLASORLER["harita"] / "11_qgis_yerlesim_A3_drenaj_altyapi"
    s1 = ex.exportToPdf(str(hedef) + ".pdf", ayar)
    iayar = QgsLayoutExporter.ImageExportSettings()
    iayar.dpi = bag.parametreler.harita_dpi
    s2 = ex.exportToImage(str(hedef) + ".png", iayar)
    if s1 != QgsLayoutExporter.Success or s2 != QgsLayoutExporter.Success:
        bag.uyar(f"QGIS yerleşim dışa aktarımı başarısız (pdf={s1}, png={s2})")
    else:
        LOG.info("QGIS yerleşimi dışa aktarıldı: %s.pdf/.png", hedef.name)
