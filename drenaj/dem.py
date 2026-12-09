"""Aşama 3 - DEM ön işleme.

1. Kaba (90 m) DEM ile çalışma alanını besleyen tüm katkı alanı bulunur
   (tam il DEM'i yerine hidrolojik olarak yeterli en küçük analiz alanı).
2. Analiz alanı = katkı alanı ∪ çalışma alanı, + tampon; 30 m kaynak ızgarasına
   hizalı kırpılır (yeniden örnekleme yok).
3. Çukurlar QGIS 'native:fillsinkswangliu' (Wang & Liu, 2006) ile doldurulur.
4. Doldurma derinliği, gölgeli kabartma ve eğim türetilir.

Ara ürünler parametre + girdi SHA-256 anahtarıyla önbelleğe alınır.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import hidroloji as H
from . import yapilandirma as Y
from .kayit import LOG, Baglam, sha256


def _oku(yol: Path):
    from osgeo import gdal

    ds = gdal.Open(str(yol))
    b = ds.GetRasterBand(1)
    a = b.ReadAsArray().astype(np.float64)
    nd = b.GetNoDataValue()
    gecerli = np.isfinite(a) & (np.abs(a) < 1e30)
    if nd is not None:
        gecerli &= a != nd
    a[~gecerli] = np.nan
    return a, gecerli, ds.GetGeoTransform(), ds.GetProjection()


def raster_yaz(yol: Path, dizi: np.ndarray, gt, wkt: str, nodata=None, tip=None) -> Path:
    from osgeo import gdal

    tipler = {np.dtype("float32"): gdal.GDT_Float32, np.dtype("float64"): gdal.GDT_Float64,
              np.dtype("int16"): gdal.GDT_Int16, np.dtype("int32"): gdal.GDT_Int32,
              np.dtype("uint8"): gdal.GDT_Byte, np.dtype("int8"): gdal.GDT_Int8}
    yol.parent.mkdir(parents=True, exist_ok=True)
    drv = gdal.GetDriverByName("GTiff")
    ds = drv.Create(str(yol), dizi.shape[1], dizi.shape[0], 1, tip or tipler[dizi.dtype],
                    options=["COMPRESS=DEFLATE", "TILED=YES", "PREDICTOR=2" if dizi.dtype.kind == "f" else "PREDICTOR=1"])
    ds.SetGeoTransform(gt)
    ds.SetProjection(wkt)
    b = ds.GetRasterBand(1)
    if nodata is not None:
        b.SetNoDataValue(nodata)
    b.WriteArray(dizi)
    b.FlushCache()
    ds = None
    return yol


def _wang_liu(bag: Baglam, giris: Path, dolu: Path, yon: Path | None = None) -> None:
    from . import ortam

    ortam.qgis_uygulamasi()
    import processing  # noqa: F401  (Processing.initialize ortam'da yapıldı)
    from qgis.core import QgsApplication, QgsProcessingContext, QgsProcessingFeedback

    alg = QgsApplication.processingRegistry().algorithmById("native:fillsinkswangliu")
    params = {"INPUT": str(giris), "BAND": 1, "MIN_SLOPE": bag.parametreler.min_egim_derece,
              "OUTPUT_FILLED_DEM": str(dolu)}
    if yon is not None:
        params["OUTPUT_FLOW_DIRECTIONS"] = str(yon)
    ctx, fb = QgsProcessingContext(), QgsProcessingFeedback()
    sonuc, ok = alg.run(params, ctx, fb)
    if not ok:
        raise RuntimeError(f"native:fillsinkswangliu başarısız: {sonuc}")
    bag.islem("native:fillsinkswangliu (QGIS)", girdi=giris.name, MIN_SLOPE=bag.parametreler.min_egim_derece,
              cikti=dolu.name)


def _kosullandir(bag: Baglam, giris: Path, ad: str, yon_cikti: Path | None = None,
                 min_derinlik: float | None = None) -> dict:
    """Hibrit hidrolojik koşullandırma: Wang&Liu doldurma -> seçici kırma -> Wang&Liu doldurma.
    ``min_derinlik`` verilirse parametredeki kırma derinliği yerine kullanılır (duyarlılık analizi)."""
    P = bag.parametreler
    min_derinlik = P.kirma_min_derinlik_m if min_derinlik is None else min_derinlik
    C = Y.KLASORLER["calisma"]
    ilk = C / f"{ad}_dolu_yalniz.tif"
    kirik = C / f"{ad}_kirilmis.tif"
    son = C / f"{ad}_kosullu.tif"
    _wang_liu(bag, giris, ilk)
    z, gec, gt, wkt = _oku(giris)
    zd, _, _, _ = _oku(ilk)
    zk, yollar = H.secici_kirma(np.where(gec, z, np.nan), np.where(gec, zd, np.nan), gec,
                                min_derinlik=min_derinlik, max_yol_hucre=P.kirma_max_yol_hucre)
    bag.islem("secici_kirma (Lindsay 2016 hibrit, Dijkstra en düşük kazı maliyeti)", girdi=giris.name,
              min_derinlik_m=min_derinlik, max_yol_hucre=P.kirma_max_yol_hucre,
              kirilan=sum(y["basarili"] for y in yollar), basarisiz=sum(not y["basarili"] for y in yollar))
    raster_yaz(kirik, np.where(gec, zk, -9999.0).astype(np.float32), gt, wkt, nodata=-9999.0)
    _wang_liu(bag, kirik, son, yon_cikti)
    return {"ilk": ilk, "kirik": kirik, "son": son, "yollar": yollar, "gt": gt, "shape": z.shape}


def calistir(bag: Baglam, yeniden: bool = False) -> dict:
    from osgeo import gdal

    P = bag.parametreler
    C = Y.KLASORLER["calisma"]
    dem = bag.veri["kopyalar"]["dem"]
    anahtar = {"dem_sha256": sha256(dem), "kaba": P.kaba_cozunurluk_m, "tampon": P.alan_tamponu_m,
               "min_egim": P.min_egim_derece, "kirma": [P.kirma_min_derinlik_m, P.kirma_max_yol_hucre],
               "alan_m2": round(float(bag.veri["calisma_alani"].area.iloc[0]), 1), "surum": 2}
    onbellek = C / "dem_onbellek.json"
    cikti = {"kaba": C / "dem_kaba_90m.tif", "alan": C / "dem_analiz_alani.tif",
             "dolu_yalniz": C / "alan30_dolu_yalniz.tif", "kirik": C / "alan30_kirilmis.tif",
             "dolu": C / "alan30_kosullu.tif", "qgis_yon": C / "akis_yonu_qgis_wangliu.tif",
             "kirma_json": C / "kirma_yollari.json"}
    if not yeniden and onbellek.exists() and all(p.exists() for p in cikti.values()):
        kay = json.loads(onbellek.read_text(encoding="utf-8"))
        if kay.get("anahtar") == anahtar:
            LOG.info("DEM ön işleme önbellekten kullanılıyor (%s)", onbellek.name)
            bag.veri["dem"] = {**{k: Path(v) for k, v in kay["yollar"].items()}, **kay["bilgi"]}
            bag.veri["dem"]["kirma_yollari"] = json.loads(cikti["kirma_json"].read_text(encoding="utf-8"))
            _turev(bag)
            return bag.veri["dem"]

    # 1) kaba DEM ve katkı alanı
    gdal.Warp(str(cikti["kaba"]), str(dem), xRes=P.kaba_cozunurluk_m, yRes=P.kaba_cozunurluk_m,
              resampleAlg="average", targetAlignedPixels=True, creationOptions=["COMPRESS=DEFLATE", "TILED=YES"])
    bag.islem("gdal.Warp", amac="kaba DEM", cozunurluk=P.kaba_cozunurluk_m, yontem="average")
    kaba = _kosullandir(bag, cikti["kaba"], "kaba90")
    z, gec, gt, wkt = _oku(kaba["son"])
    yon = H.d8_yonleri(z, gec, gt[1], abs(gt[5]))
    alici = H.alici_indeksleri(yon)
    cep = H.topolojik_siralama(alici, gec.ravel())
    hedef = _poligon_maskesi(bag.veri["calisma_alani"].geometry.iloc[0], gt, z.shape, wkt)
    katki = H.membaya_yay_or(alici, cep, hedef.ravel()).reshape(z.shape)
    ii, jj = np.nonzero(katki | hedef)
    xmin = gt[0] + jj.min() * gt[1] - P.alan_tamponu_m
    xmax = gt[0] + (jj.max() + 1) * gt[1] + P.alan_tamponu_m
    ymax = gt[3] + ii.min() * gt[5] + P.alan_tamponu_m
    ymin = gt[3] + (ii.max() + 1) * gt[5] - P.alan_tamponu_m
    katki_km2 = float(katki.sum() * gt[1] * abs(gt[5]) / 1e6)
    gec_p = np.pad(gec, 1, constant_values=False)
    nodata_komsu = np.zeros_like(gec)
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            nodata_komsu |= ~gec_p[1 + di:1 + di + gec.shape[0], 1 + dj:1 + dj + gec.shape[1]]
    katki_nodata = int((katki & nodata_komsu & gec).sum())
    # 2) 30 m kırpma (kaynak ızgarasına hizalı)
    src = gdal.Open(str(dem))
    sgt = src.GetGeoTransform()
    j0 = max(0, int(np.floor((xmin - sgt[0]) / sgt[1])))
    j1 = min(src.RasterXSize, int(np.ceil((xmax - sgt[0]) / sgt[1])))
    i0 = max(0, int(np.floor((ymax - sgt[3]) / sgt[5])))
    i1 = min(src.RasterYSize, int(np.ceil((ymin - sgt[3]) / sgt[5])))
    gdal.Translate(str(cikti["alan"]), src, srcWin=[j0, i0, j1 - j0, i1 - i0],
                   creationOptions=["COMPRESS=DEFLATE", "TILED=YES", "PREDICTOR=2"])
    src = None
    bag.islem("gdal.Translate", amac="analiz alanı kırpma (yeniden örnekleme yok)", srcWin=[j0, i0, j1 - j0, i1 - i0])
    # 3) hibrit koşullandırma (30 m)
    k30 = _kosullandir(bag, cikti["alan"], "alan30", cikti["qgis_yon"])
    yollar = [{**{k: v for k, v in y.items() if k != "hucreler"}, "hucreler": [int(c) for c in y["hucreler"]]}
              for y in k30["yollar"]]
    cikti["kirma_json"].write_text(json.dumps(yollar), encoding="utf-8")
    bilgi = {"katki_alani_km2_90m": katki_km2, "katki_nodata_temas_hucre_90m": katki_nodata,
             "kaba_kirma_sayisi": int(sum(y["basarili"] for y in kaba["yollar"])),
             "alan_srcwin": [j0, i0, j1 - j0, i1 - i0], "alan_boyut": [i1 - i0, j1 - j0],
             "alan_kapsam": [sgt[0] + j0 * sgt[1], sgt[3] + i1 * sgt[5], sgt[0] + j1 * sgt[1], sgt[3] + i0 * sgt[5]]}
    onbellek.write_text(json.dumps({"anahtar": anahtar, "yollar": {k: str(v) for k, v in cikti.items()},
                                    "bilgi": bilgi}, ensure_ascii=False, indent=2), encoding="utf-8")
    bag.veri["dem"] = {**cikti, **bilgi, "kirma_yollari": yollar}
    _turev(bag)
    return bag.veri["dem"]


def _poligon_maskesi(geom, gt, shape, wkt) -> np.ndarray:
    from osgeo import gdal, ogr, osr

    drv = gdal.GetDriverByName("MEM")
    ds = drv.Create("", shape[1], shape[0], 1, gdal.GDT_Byte)
    ds.SetGeoTransform(gt)
    ds.SetProjection(wkt)
    mem = ogr.GetDriverByName("Memory").CreateDataSource("m")
    srs = osr.SpatialReference()
    srs.ImportFromWkt(wkt)
    L = mem.CreateLayer("p", srs, ogr.wkbPolygon)
    f = ogr.Feature(L.GetLayerDefn())
    f.SetGeometry(ogr.CreateGeometryFromWkb(geom.wkb))
    L.CreateFeature(f)
    gdal.RasterizeLayer(ds, [1], L, burn_values=[1], options=["ALL_TOUCHED=TRUE"])
    return ds.GetRasterBand(1).ReadAsArray().astype(bool)


def _turev(bag: Baglam) -> None:
    """Koşullandırma istatistikleri, kırma yolları katmanı, gölgeli kabartma, eğim."""
    import geopandas as gpd
    from osgeo import gdal
    from shapely.geometry import LineString

    d = bag.veri["dem"]
    C = Y.KLASORLER["calisma"]
    z0, g0, gt, wkt = _oku(d["alan"])
    z1, g1, _, _ = _oku(d["dolu"])
    zy, _, _, _ = _oku(d["dolu_yalniz"])
    fark = np.where(g0 & g1, z1 - z0, np.nan)
    yalniz = np.where(g0, zy - z0, np.nan)
    hucre = gt[1] * abs(gt[5])

    def ozet(dz):
        poz = dz > 0.01
        neg = dz < -0.01
        return {"doldurulan_hucre": int(poz.sum()), "doldurulan_alan_km2": float(poz.sum() * hucre / 1e6),
                "max_dolum_m": float(np.nanmax(np.where(poz, dz, 0))),
                "p99_dolum_m": float(np.nanpercentile(dz[poz], 99)) if poz.any() else 0.0,
                "dolum_hacmi_hm3": float(np.nansum(np.where(poz, dz, 0)) * hucre / 1e6),
                "kazilan_hucre": int(neg.sum()), "max_kazi_m": float(-np.nanmin(np.where(neg, dz, 0))),
                "kazi_hacmi_hm3": float(-np.nansum(np.where(neg, dz, 0)) * hucre / 1e6)}

    d["dolum_yalniz"] = ozet(yalniz)
    d["dolum"] = {**ozet(fark), "gecerli_hucre": int(g0.sum()), "toplam_hucre": int(g0.size)}
    d["gt"] = gt
    d["wkt"] = wkt
    d["shape"] = z0.shape
    # kırma yolları -> çizgi katmanı
    nc = z0.shape[1]
    kay = []
    for k, y in enumerate(d.get("kirma_yollari", [])):
        if not y.get("basarili") or len(y["hucreler"]) < 2:
            continue
        ii, jj = np.divmod(np.asarray(y["hucreler"]), nc)
        xy = np.c_[gt[0] + (jj + 0.5) * gt[1], gt[3] + (ii + 0.5) * gt[5]]
        kay.append({"kirma_id": k + 1, "taban_kot_m": round(y["taban_kot"], 2),
                    "kapali_cokuntu_derinligi_m": round(y.get("maks_derinlik_dolum", 0.0), 2),
                    "maks_kazi_m": round(y["maks_kazi"], 2), "uzunluk_m": float(LineString(xy).length),
                    "hucre_sayisi": len(y["hucreler"]), "geometry": LineString(xy)})
    kg = gpd.GeoDataFrame(kay, geometry="geometry", crs=Y.ANALIZ_CRS) if kay else \
        gpd.GeoDataFrame({"kirma_id": []}, geometry=[], crs=Y.ANALIZ_CRS)
    d["kirma_katmani"] = kg
    gs = C / "golgeli_kabartma.tif"
    if not gs.exists() or gs.stat().st_mtime < Path(d["alan"]).stat().st_mtime:
        gdal.DEMProcessing(str(gs), str(d["alan"]), "hillshade", azimuth=315, altitude=45, zFactor=1.5,
                           computeEdges=True, creationOptions=["COMPRESS=DEFLATE"])
        gdal.DEMProcessing(str(C / "egim_derece.tif"), str(d["alan"]), "slope", computeEdges=True,
                           creationOptions=["COMPRESS=DEFLATE"])
        bag.islem("gdal.DEMProcessing", urun="hillshade+slope", azimut=315, yukseklik=45)
    d["golgeli"] = gs
    d["egim"] = C / "egim_derece.tif"
    dy_, dk = d["dolum_yalniz"], d["dolum"]
    bag.kk("Yalnız doldurma ile çöküntü (karşılaştırma)", "UYARI" if dy_["max_dolum_m"] > 50 else "BİLGİ",
           f"{dy_['doldurulan_alan_km2']:.2f} km², maks {dy_['max_dolum_m']:.1f} m",
           "büyük değer DEM yapaylığına (ör. kapalı boğaz) işaret eder", "DEM")
    bag.kk("Hibrit koşullandırma (kırma + doldurma)", "BİLGİ",
           f"dolum {dk['doldurulan_alan_km2']:.2f} km² (maks {dk['max_dolum_m']:.1f} m); "
           f"kazı {dk['kazilan_hucre']} hücre (maks {dk['max_kazi_m']:.1f} m)",
           f"{len(kg)} kırma yolu", "DEM")
    if len(kg):
        en = kg.sort_values("maks_kazi_m", ascending=False).iloc[0]
        bag.kk("En büyük kırma", "UYARI" if en["maks_kazi_m"] > 50 else "BİLGİ",
               f"{en['maks_kazi_m']:.1f} m kazı, {en['uzunluk_m']:.0f} m",
               f"kapalı çöküntü derinliği {en['kapali_cokuntu_derinligi_m']:.1f} m", "DEM")
    if d.get("katki_nodata_temas_hucre_90m", 0) > 0:
        bag.kk("Katkı alanı DEM NoData'sına temas", "UYARI", d["katki_nodata_temas_hucre_90m"],
               "membada eksik pafta/alan sınırı: katkı alanı ve Strahler kesik olabilir", "DEM")
    else:
        bag.kk("Katkı alanı DEM NoData'sına temas", "GEÇTİ", 0, "katkı alanı tamamen geçerli DEM içinde", "DEM")
