"""Varsayım sınamaları (V01-V08). Her test ön kayıtlı ölçütü (yapilandirma.Parametreler)
uygular, sayısal kanıtı ``varsayimlar`` kaydına yazar ve kalite kontrol kaydı üretir.

V01/V06  CAD yatay CRS ve çalışma alanı  - plan sınırı özdeşliği + aday CRS hipotez testi + artık kayma
V02      TUREF ↔ WGS 84 dönem farkı      - analitik üst sınır
V03      DEM düşey datumu                - boru akar kotları ile DEM yüzeyi
V04      Jeoit düzeltmesinin etkisi      - D8 / akarsu ağı duyarlılığı
V05      Çalışma DEM'inin kaynağa sadakati - bağımsız yeniden örnekleme
V08      Kırma derinliği eşiği           - alternatif eşiklerle ağ benzerliği
"""
from __future__ import annotations

import datetime as _dt

import numpy as np

from . import ek_veri as E
from . import hidroloji as H
from . import varsayimlar as V
from . import yapilandirma as Y
from .kayit import LOG, Baglam


def _ornekle(geoms, aralik: float) -> np.ndarray:
    import shapely

    pts = []
    for g in geoms:
        for p in shapely.get_parts(g):
            if p.length == 0:
                continue
            pts.append(shapely.get_coordinates(shapely.line_interpolate_point(p, np.arange(0, p.length, aralik))))
    return np.vstack(pts) if pts else np.empty((0, 2))


def _yogun_agac(lines, adim: float = 1.0):
    from scipy.spatial import cKDTree

    xy = _ornekle(lines, adim)
    return cKDTree(xy) if len(xy) else None


def _maske(geoms, x0, y0, x1, y1, cozunurluk):
    """Poligonları bellek içi rastere yakar (hızlı nokta-içinde sorgusu için)."""
    from osgeo import gdal, ogr

    nc, nr = int(np.ceil((x1 - x0) / cozunurluk)), int(np.ceil((y1 - y0) / cozunurluk))
    ds = gdal.GetDriverByName("MEM").Create("", nc, nr, 1, gdal.GDT_Byte)
    ds.SetGeoTransform((x0, cozunurluk, 0, y1, 0, -cozunurluk))
    mem = ogr.GetDriverByName("Memory").CreateDataSource("m")
    L = mem.CreateLayer("p", None, ogr.wkbMultiPolygon)
    for g in geoms:
        f = ogr.Feature(L.GetLayerDefn())
        f.SetGeometry(ogr.CreateGeometryFromWkb(g.wkb))
        L.CreateFeature(f)
    gdal.RasterizeLayer(ds, [1], L, burn_values=[1])
    a = ds.GetRasterBand(1).ReadAsArray().astype(bool)

    def ici(x, y):
        j = ((np.asarray(x) - x0) / cozunurluk).astype(int)
        i = ((y1 - np.asarray(y)) / cozunurluk).astype(int)
        ok = (i >= 0) & (i < nr) & (j >= 0) & (j < nc)
        out = np.zeros(len(j), bool)
        out[ok] = a[i[ok], j[ok]]
        return out
    return ici


# ======================================================================= V01/V06
def _cad_ham(bag: Baglam):
    """Çalışma kopyalarından CRS'siz (ham sayısal) CAD geometrileri."""
    import geopandas as gpd
    import shapely

    plan = gpd.read_file(bag.veri["kopyalar"][Y.CALISMA_ALANI["dosya"]], layer=Y.CALISMA_ALANI["katman"])
    plan_geoms = shapely.force_2d(plan.geometry.values)
    hat = []
    for t in Y.ALTYAPI:
        if t.sinif != "yagmursuyu_hatti":
            continue
        g = gpd.read_file(bag.veri["kopyalar"][t.dosya], layer=t.katman)
        g = g[g["Layer"].isin(t.cad_katmanlari)]
        hat.extend(shapely.force_2d(g.geometry.values))
    return plan_geoms, hat


def plan_ve_crs_testi(bag: Baglam) -> dict:
    import pandas as pd
    import pyproj
    import shapely
    from scipy.spatial import cKDTree

    P = bag.parametreler
    ncz = bag.veri.get("ncz") or {}
    osm = bag.veri.get("osm") or {}
    sonuc: dict = {"secilen": Y.CAD_CRS}
    plan_geoms, hat = _cad_ham(bag)

    # (a) plan sınırı özdeşliği (ham koordinat; CRS'den bağımsız)
    plan_ok = False
    nplan = ncz.get("plan_ham")
    if nplan is not None and len(nplan):
        A = shapely.get_coordinates(plan_geoms)
        B = shapely.get_coordinates(nplan.geometry.values)
        d1, _ = cKDTree(B).query(A)
        d2, _ = cKDTree(A).query(B)
        maks = float(max(d1.max(), d2.max()))
        alan_cad = sorted(float(a) for a in shapely.area(plan_geoms))
        alan_ncz = sorted(float(a) for a in shapely.area(nplan.geometry.values))
        alan_fark = max(abs(a - b) for a, b in zip(alan_cad, alan_ncz)) if len(alan_cad) == len(alan_ncz) else np.nan
        plan_ok = maks < P.crs_plan_cakisma_maks_m and len(alan_cad) == len(alan_ncz)
        sonuc["plan"] = {"cad_poligon": len(alan_cad), "ncz_poligon": len(alan_ncz), "cad_dugum": len(A), "ncz_dugum": len(B),
                         "maks_dugum_sapmasi_m": maks, "maks_alan_farki_m2": alan_fark}
        bag.kk("SNR_PLAN ↔ Netcad plan onama sınırı (ham koordinat)", "GEÇTİ" if plan_ok else "UYARI",
               f"maks. düğüm sapması {maks:.2e} m; {len(A)}/{len(B)} düğüm; {len(alan_cad)}/{len(alan_ncz)} poligon",
               f"ölçüt < {P.crs_plan_cakisma_maks_m} m", "CRS")
        V.guncelle(bag, "V06", V.DOGRULANDI if plan_ok else V.DOGRULANAMADI,
                   (f"SNR_PLAN.dwg'nin {len(alan_cad)} poligonu, belediye Netcad dosyasındaki 'SNR_PLANONAMA' katmanının "
                    f"{len(alan_ncz)} poligonuyla düğüm düzeyinde aynıdır (maks. sapma {maks:.1e} m; en büyük poligon "
                    f"{max(alan_cad)/1e6:.4f} km²).") if plan_ok else f"Plan sınırları örtüşmüyor (maks. sapma {maks:.2f} m).",
                   maks_dugum_sapmasi_m=maks, maks_alan_farki_m2=alan_fark)
    else:
        V.guncelle(bag, "V06", V.DOGRULANAMADI, "Netcad plan onama sınırı yok; karşılaştırma yapılamadı.")

    # (b) aday CRS hipotez testi
    bina = ncz.get("bina")
    yol = osm.get("yol")
    if bina is None or yol is None or not len(hat):
        V.guncelle(bag, "V01", V.DOGRULANAMADI, "Bina (Netcad) veya OSM yol verisi yok; hipotez testi yapılamadı.")
        bag.veri["cad_crs"] = Y.CAD_CRS
        bag.veri["crs_testi"] = sonuc
        return sonuc
    plan_buyuk = max(plan_geoms, key=lambda g: g.area)
    Pham = _ornekle(hat, P.crs_ornek_araligi_m)
    yakin = shapely.distance(shapely.points(Pham), plan_buyuk) <= P.aykiri_mesafe_m
    Pham = Pham[yakin]
    arac = yol[yol["arac_yolu"]]
    agac = _yogun_agac(arac.geometry.values, 1.0)
    x0, y0, x1, y1 = bina.total_bounds
    pay = 600.0
    ici = _maske(bina.geometry.values, x0 - pay, y0 - pay, x1 + pay, y1 + pay, 0.5)
    satir = []
    donusmus = {}
    for aday in Y.CAD_CRS_ADAYLARI:
        tr = pyproj.Transformer.from_crs(aday, Y.ANALIZ_CRS, always_xy=True)
        x, y = tr.transform(Pham[:, 0], Pham[:, 1])
        donusmus[aday] = (np.asarray(x), np.asarray(y))
        d, _ = agac.query(np.c_[x, y])
        b = ici(x, y)
        satir.append({"hipotez": aday, "crs_adi": pyproj.CRS(aday).name, "ornek_nokta": len(x),
                      "osm_medyan_m": float(np.median(d)), "osm_p90_m": float(np.percentile(d, 90)),
                      "bina_ici_yuzde": float(100 * b.mean())})
    df = pd.DataFrame(satir).sort_values(["bina_ici_yuzde", "osm_medyan_m"]).reset_index(drop=True)
    en_iyi = df.iloc[0]
    kabul = en_iyi["bina_ici_yuzde"] <= P.crs_bina_ici_maks_yuzde and en_iyi["osm_medyan_m"] <= P.crs_osm_medyan_maks_m
    df["karar"] = ["SEÇİLDİ" if (i == 0 and kabul) else ("REDDEDİLDİ" if i > 0 else "ÖLÇÜTÜ KARŞILAMIYOR")
                   for i in range(len(df))]
    sonuc["hipotezler"] = df

    # (c) artık kayma ızgara araması (seçilen hipotez etrafında)
    xb, yb = donusmus[en_iyi["hipotez"]]
    R = int(P.crs_kaydirma_arama_m)
    kay = []
    for dx in range(-R, R + 1):
        for dy in range(-R, R + 1):
            d, _ = agac.query(np.c_[xb + dx, yb + dy])
            kay.append((dx, dy, float(np.median(d)), float(100 * ici(xb + dx, yb + dy).mean())))
    kd = pd.DataFrame(kay, columns=["dx_m", "dy_m", "osm_medyan_m", "bina_ici_yuzde"])
    o1 = kd.sort_values(["osm_medyan_m", "bina_ici_yuzde"]).iloc[0]
    kd["_r"] = np.hypot(kd.dx_m, kd.dy_m)
    o2 = kd.sort_values(["bina_ici_yuzde", "_r"]).iloc[0]
    kd = kd.drop(columns="_r")
    sonuc["kayma"] = kd
    sonuc["kayma_osm_opt"] = (float(o1.dx_m), float(o1.dy_m), float(o1.osm_medyan_m))
    sonuc["kayma_bina_opt"] = (float(o2.dx_m), float(o2.dy_m), float(o2.bina_ici_yuzde))

    secilen = en_iyi["hipotez"] if kabul else Y.CAD_CRS
    sonuc["secilen"] = secilen
    bag.veri["cad_crs"] = secilen
    for _, r in df.iterrows():
        bag.kk(f"CAD CRS hipotezi {r['hipotez']}", "GEÇTİ" if r["karar"] == "SEÇİLDİ" else "BİLGİ",
               f"bina içi %{r['bina_ici_yuzde']:.2f}; OSM medyan {r['osm_medyan_m']:.2f} m (P90 {r['osm_p90_m']:.1f} m)",
               f"{r['crs_adi']} — {r['karar']}", "CRS")
    rakip = df.iloc[1:] if len(df) > 1 else df.iloc[0:0]
    rakip_txt = "; ".join(f"{r['hipotez']}: bina içi %{r['bina_ici_yuzde']:.1f}, OSM medyan {r['osm_medyan_m']:.1f} m"
                          for _, r in rakip.iterrows())
    kanit = (f"(a) Plan sınırı özdeşliği: {'sağlandı' if plan_ok else 'sağlanamadı'} "
             f"(Netcad MPROJ: {(ncz.get('dosyalar') or [{}])[0].get('crs', '?')}). "
             f"(b) {len(Pham)} yağmur suyu hattı örnek noktası ({P.crs_ornek_araligi_m:g} m aralık): {en_iyi['hipotez']} altında "
             f"%{en_iyi['bina_ici_yuzde']:.2f}'i bina içinde, OSM araç yollarına medyan {en_iyi['osm_medyan_m']:.2f} m; "
             f"rakip(ler) — {rakip_txt}. (c) Artık kayma: bina örtüşmesi ({o2.dx_m:+.0f}, {o2.dy_m:+.0f}) m'de, "
             f"OSM medyanı ({o1.dx_m:+.0f}, {o1.dy_m:+.0f}) m'de en küçük (OSM medyanı {o1.osm_medyan_m:.2f} m).")
    if secilen == Y.CAD_CRS and kabul and plan_ok:
        durum = V.DOGRULANDI
    elif kabul and secilen == Y.CAD_CRS:
        durum = V.KISMEN
    elif kabul:
        durum = V.REDDEDILDI
        bag.uyar(f"CAD CRS hipotezi {Y.CAD_CRS} reddedildi; {secilen} kullanılacak")
    else:
        durum = V.DOGRULANAMADI
        bag.uyar("Hiçbir aday CRS ön kayıtlı ölçütü karşılamadı; varsayılan CAD_CRS kullanılıyor")
    V.guncelle(bag, "V01", durum, kanit, bina_ici_yuzde=en_iyi["bina_ici_yuzde"], osm_medyan_m=en_iyi["osm_medyan_m"],
               artik_kayma_osm_dx=o1.dx_m, artik_kayma_osm_dy=o1.dy_m, artik_kayma_bina_dx=o2.dx_m,
               artik_kayma_bina_dy=o2.dy_m, secilen=secilen)
    bag.veri["crs_testi"] = sonuc
    return sonuc


# ============================================================================ V02
def datum_donemi(bag: Baglam) -> None:
    import pyproj

    tr = pyproj.Transformer.from_crs(bag.veri.get("cad_crs", Y.CAD_CRS), Y.ANALIZ_CRS, always_xy=True)
    yil = _dt.date.today().year + _dt.date.today().timetuple().tm_yday / 365.25
    ust = 0.03 * (yil - 2005.0)   # ITRF'de Anadolu bloğu hızı için muhafazakâr üst sınır ≈ 3 cm/yıl
    hucre = abs(bag.veri["dem"]["gt"][1]) if "dem" in bag.veri and "gt" in bag.veri["dem"] else 30.0
    V.guncelle(bag, "V02", V.SECIM,
               f"PROJ dönüşümü: {tr.description} (beyan edilen doğruluk {tr.accuracy} m). TUREF 2005.0 dönemi ile bugünkü "
               f"çerçeve arasındaki farkın üst sınırı ≈ 3 cm/yıl × {yil - 2005:.1f} yıl = {ust:.2f} m; bu, {hucre:.0f} m hücrenin "
               f"%{100 * ust / hucre:.1f}'idir (ölçüt < %5).",
               ust_sinir_m=ust, hucre_m=hucre, proj_dogruluk_m=tr.accuracy if tr.accuracy is not None else -1)


# ============================================================================ V05
def dem_kaynak_testi(bag: Baglam) -> None:
    from osgeo import gdal

    P = bag.parametreler
    if not Y.DEM_ORIJINAL.exists():
        V.guncelle(bag, "V05", V.DOGRULANAMADI, "Orijinal DEM bulunamadı.")
        return
    ds = gdal.Open(str(Y.DEM_CALISMA))
    gt = ds.GetGeoTransform()
    b = bag.veri["calisma_alani"].total_bounds
    pay = 1000.0
    j0 = int((b[0] - pay - gt[0]) // gt[1])
    j1 = int((b[2] + pay - gt[0]) // gt[1]) + 1
    i0 = int((gt[3] - (b[3] + pay)) // abs(gt[5]))
    i1 = int((gt[3] - (b[1] - pay)) // abs(gt[5])) + 1
    w = ds.GetRasterBand(1).ReadAsArray(j0, i0, j1 - j0, i1 - i0).astype(np.float64)
    nd = ds.GetRasterBand(1).GetNoDataValue()
    x0, y1 = gt[0] + j0 * gt[1], gt[3] + i0 * gt[5]
    x1, y0 = gt[0] + j1 * gt[1], gt[3] + i1 * gt[5]
    yeniden = gdal.Warp("", str(Y.DEM_ORIJINAL), format="MEM", dstSRS=ds.GetProjection(), outputBounds=(x0, y0, x1, y1),
                        width=j1 - j0, height=i1 - i0, resampleAlg="bilinear", outputType=gdal.GDT_Float64)
    r = yeniden.GetRasterBand(1).ReadAsArray()
    rnd = yeniden.GetRasterBand(1).GetNoDataValue()
    m = np.isfinite(w) & np.isfinite(r) & (np.abs(w) < 1e30) & (np.abs(r) < 1e30)
    if nd is not None:
        m &= w != nd
    if rnd is not None:
        m &= r != rnd
    fark = np.abs(w[m] - r[m])
    p99 = float(np.percentile(fark, 99))
    ok = p99 < P.dem_kaynak_p99_maks_m
    bag.kk("Çalışma DEM'i ↔ orijinalin bağımsız bilineer yeniden örneklemesi", "GEÇTİ" if ok else "UYARI",
           f"medyan |Δ| {np.median(fark):.3f} m, P99 {p99:.3f} m, maks {fark.max():.2f} m", f"{m.sum()} hücre", "DEM")
    V.guncelle(bag, "V05", V.DOGRULANDI if ok else V.KISMEN,
               f"Çalışma alanı + {pay/1000:g} km penceresinde ({m.sum()} hücre) orijinal 1″ DEM gdal.Warp (bilineer) ile aynı "
               f"ızgaraya yeniden örneklendi: medyan |Δ| = {np.median(fark):.3f} m, P99 = {p99:.3f} m, maks = {fark.max():.2f} m "
               f"(ölçüt P99 < {P.dem_kaynak_p99_maks_m} m).",
               medyan_fark_m=float(np.median(fark)), p99_fark_m=p99, maks_fark_m=float(fark.max()), hucre=int(m.sum()))


# ============================================================================ V03
def dusey_datum_testi(bag: Baglam) -> dict | None:
    import pandas as pd
    import shapely

    P = bag.parametreler
    bor = bag.veri.get("borular")
    if bor is None or not {"giris_kot_m", "cikis_kot_m"} <= set(bor.columns):
        V.guncelle(bag, "V03", V.DOGRULANAMADI, "Akar kotlu boru envanteri yok; düşey datum sınanamadı.")
        return None
    if E.jeoit_yolu() is None:
        V.guncelle(bag, "V03", V.DOGRULANAMADI, f"EGM2008 jeoit ızgarası ({Y.JEOIT_DOSYASI}) yok.")
        return None
    bas = np.array([shapely.get_coordinates(g)[0] for g in bor.geometry.values])
    son = np.array([shapely.get_coordinates(g)[-1] for g in bor.geometry.values])
    xy = np.r_[bas, son]
    kot = np.r_[bor["giris_kot_m"].values, bor["cikis_kot_m"].values].astype(float)
    h = E.raster_nokta(bag.veri["kopyalar"]["dem"], xy[:, 0], xy[:, 1])
    N = E.jeoit_noktalar(xy[:, 0], xy[:, 1])
    gec = np.isfinite(h) & np.isfinite(kot) & np.isfinite(N)
    d_ort = (h - kot)[gec]            # DEM ortometrik ise gömülme derinliği
    d_elp = (h - N - kot)[gec]        # DEM elipsoidal ise gömülme derinliği
    alt, ust = P.boru_gomulme_makul_m

    def ozet(d):
        return {"medyan_m": float(np.median(d)), "q25_m": float(np.percentile(d, 25)), "q75_m": float(np.percentile(d, 75)),
                "p05_m": float(np.percentile(d, 5)), "p95_m": float(np.percentile(d, 95)),
                "makul_aralikta_yuzde": float(100 * ((d >= alt) & (d <= ust)).mean())}
    oe, oo = ozet(d_elp), ozet(d_ort)
    elp_ok = alt <= oe["medyan_m"] <= ust
    ort_ok = alt <= oo["medyan_m"] <= ust
    tablo = pd.DataFrame([{"hipotez": "DEM elipsoidal (H = h − N)", **oe, "karar": "KABUL" if elp_ok else "RED"},
                          {"hipotez": "DEM ortometrik (H = h)", **oo, "karar": "KABUL" if ort_ok else "RED"}])
    if elp_ok and not ort_ok:
        durum = V.DOGRULANDI
    elif ort_ok and not elp_ok:
        durum = V.REDDEDILDI
    else:
        durum = V.DOGRULANAMADI
    Nm = float(np.median(N[gec]))
    V.guncelle(bag, "V03", durum,
               f"{gec.sum()} boru uç noktasında DEM − akar kotu medyanı {np.median(d_ort):.2f} m (IQR {oo['q25_m']:.2f}–{oo['q75_m']:.2f}). "
               f"EGM2008 jeoit ondülasyonu N = {Nm:.2f} m. Elipsoidal hipotezde ima edilen gömülme derinliği medyanı "
               f"{oe['medyan_m']:.2f} m (makul aralık {alt:g}–{ust:g} m: {'içinde' if elp_ok else 'dışında'}); ortometrik "
               f"hipotezde {oo['medyan_m']:.1f} m ({'içinde' if ort_ok else 'dışında'}).",
               jeoit_N_medyan_m=Nm, dem_eksi_kot_medyan_m=float(np.median(d_ort)), elipsoidal_derinlik_medyan_m=oe["medyan_m"],
               ortometrik_derinlik_medyan_m=oo["medyan_m"], nokta=int(gec.sum()))
    bag.kk("Düşey datum testi (boru akar kotu ↔ DEM)", "GEÇTİ" if durum == V.DOGRULANDI else "UYARI",
           f"elipsoidal hipotez derinlik medyanı {oe['medyan_m']:.2f} m; ortometrik {oo['medyan_m']:.1f} m", f"N = {Nm:.2f} m", "DEM")
    r = {"tablo": tablo, "d_elp": d_elp, "d_ort": d_ort, "N_medyan": Nm, "nokta": int(gec.sum())}
    bag.veri["dusey_datum"] = r
    return r


# ============================================================================ V04
def jeoit_duyarliligi(bag: Baglam) -> dict | None:
    import pandas as pd

    P = bag.parametreler
    h = bag.veri["hidro"]
    N = E.jeoit_izgarasi(h["gt"], h["shape"], h["wkt"])
    if N is None:
        V.guncelle(bag, "V04", V.DOGRULANAMADI, "Jeoit ızgarası yok.")
        return None
    bag.veri["jeoit_N"] = N
    gec = h["gec"]
    zH = np.where(gec, h["z"] - N, np.nan)
    yon2 = H.d8_yonleri(zH, gec, h["gt"][1], abs(h["gt"][5]))
    alici2 = H.alici_indeksleri(yon2)
    cep2 = H.topolojik_siralama(alici2, gec.ravel())
    acc2 = H.akis_birikimi(alici2, cep2, np.where(gec, h["alan"], 0.0).ravel())
    m = h["alan_mask"] & gec
    uyum = float((yon2[m] == h["yon"][m]).mean())
    satir = []
    for ad, S in bag.veri["senaryolar"].items():
        a1 = S["akarsu"] & m.ravel()
        a2 = (acc2 >= S["esik_m2"]) & m.ravel()
        satir.append({"senaryo": ad, "jaccard": float((a1 & a2).sum() / max((a1 | a2).sum(), 1))})
    df = pd.DataFrame(satir)
    gN = np.hypot(*np.gradient(np.where(gec, N, np.nan), abs(h["gt"][5]), h["gt"][1]))
    ok = uyum >= P.jeoit_d8_uyum_min and df["jaccard"].min() >= P.jeoit_jaccard_min
    V.guncelle(bag, "V04", V.DOGRULANDI if ok else V.KISMEN,
               f"Analiz alanında N = {np.nanmin(N[gec]):.2f}–{np.nanmax(N[gec]):.2f} m, gradyan medyanı "
               f"{np.nanmedian(gN):.1e} m/m. H = h − N ile D8 yön uyumu %{100*uyum:.3f} (çalışma alanı); akarsu Jaccard "
               + ", ".join(f"{r.senaryo} {r.jaccard:.4f}" for r in df.itertuples())
               + f" (ölçüt: uyum ≥ %{100*P.jeoit_d8_uyum_min:g}, Jaccard ≥ {P.jeoit_jaccard_min}).",
               d8_uyum=uyum, jaccard_min=float(df["jaccard"].min()), N_min_m=float(np.nanmin(N[gec])),
               N_maks_m=float(np.nanmax(N[gec])), N_gradyan_medyan=float(np.nanmedian(gN)))
    bag.kk("Jeoit düzeltmesine duyarlılık (D8 yön uyumu)", "GEÇTİ" if ok else "UYARI", f"%{100*uyum:.3f}",
           f"min Jaccard {df['jaccard'].min():.4f}", "DEM")
    r = {"d8_uyum": uyum, "tablo": df}
    bag.veri["jeoit_duyarlilik"] = r
    return r


# ============================================================================ V08
def kirma_duyarliligi(bag: Baglam) -> dict | None:
    import json

    import pandas as pd

    from . import dem as D
    from .kayit import sha256

    P = bag.parametreler
    d = bag.veri["dem"]
    h = bag.veri["hidro"]
    C = Y.KLASORLER["calisma"]
    m = (h["alan_mask"] & h["gec"]).ravel()
    satir = []
    on = C / "kirma_duyarlilik.json"
    anahtar = {"dem": sha256(d["alan"]), "esikler": list(P.kirma_duyarlilik_m), "ana": P.kirma_min_derinlik_m,
               "senaryo": [float(x) for x in P.esikler_ha], "surum": 1}
    if on.exists():
        k = json.loads(on.read_text(encoding="utf-8"))
        if k.get("anahtar") == anahtar:
            satir = k["satir"]
    if not satir:
        for derinlik in P.kirma_duyarlilik_m:
            k = D._kosullandir(bag, d["alan"], f"duy_kirma_{derinlik:g}".replace(".", "_"), min_derinlik=derinlik)
            z, gec, gt, _ = D._oku(k["son"])
            yon = H.d8_yonleri(z, gec, gt[1], abs(gt[5]))
            alici = H.alici_indeksleri(yon)
            cep = H.topolojik_siralama(alici, gec.ravel())
            acc = H.akis_birikimi(alici, cep, np.where(gec, h["alan"], 0.0).ravel())
            for ad, S in bag.veri["senaryolar"].items():
                a1 = S["akarsu"] & m
                a2 = (acc >= S["esik_m2"]) & m
                satir.append({"kirma_derinligi_m": derinlik, "senaryo": ad,
                              "kirilan_cokuntu": int(sum(y["basarili"] for y in k["yollar"])),
                              "jaccard": float((a1 & a2).sum() / max((a1 | a2).sum(), 1))})
        on.write_text(json.dumps({"anahtar": anahtar, "satir": satir}), encoding="utf-8")
    df = pd.DataFrame(satir)
    ok = df["jaccard"].min() >= P.kirma_jaccard_min
    V.guncelle(bag, "V08", V.SECIM,
               f"Kırma derinliği eşiği {P.kirma_min_derinlik_m:g} m yerine "
               + ", ".join(f"{x:g}" for x in P.kirma_duyarlilik_m) + " m alındığında çalışma alanındaki akarsu ağı Jaccard: "
               + "; ".join(f"{r.kirma_derinligi_m:g} m/{r.senaryo} {r.jaccard:.3f}" for r in df.itertuples())
               + f". Ölçüt (≥ {P.kirma_jaccard_min}) {'sağlandı' if ok else 'sağlanmadı'}: sonuçlar eşik seçimine "
               + ("duyarsızdır." if ok else "duyarlıdır; ilgili kesimler yorumlanırken dikkat edilmelidir."),
               jaccard_min=float(df["jaccard"].min()), olcut_saglandi=bool(ok))
    bag.kk("Kırma derinliği duyarlılığı (V08)", "GEÇTİ" if ok else "UYARI", f"min Jaccard {df['jaccard'].min():.3f}",
           ", ".join(f"{x:g} m" for x in P.kirma_duyarlilik_m), "Kararlılık")
    bag.veri["kirma_duyarlilik"] = df
    return {"tablo": df}
