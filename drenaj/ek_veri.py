"""Aşama 2b - Bağımsız doğrulama ve maruziyet verileri.

* Netcad bina dosyası (``veriler/bina/*.NCZ``): bina taban alanları, resmi kurum
  alanları ve plan onama sınırı. Projeksiyon dosyanın kendi MPROJ bloğundan okunur.
* OSM (HOT export, ``veriler/osm/*.zip``): araç yolları, eğitim ve sağlık tesisleri.
  Ülke ölçeğindeki zip'ler yalnızca çalışma alanı kutusu için okunur ve önbelleğe alınır.
* Yağmur suyu boru envanteri (``veriler/borular/``): çap, boy, eğim, giriş/çıkış akar kotu.
* EGM2008 jeoit ızgarası (``veriler/jeoit/``): düşey datum testi ve ortometrik kot.

Tüm kaynaklar önce ``ciktilar/_calisma/girdi_kopyalari`` altına kopyalanır (SHA-256
doğrulamalı); analizler yalnızca kopyaları okur.
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

import numpy as np

from . import netcad_ncz
from . import yapilandirma as Y
from .kayit import LOG, Baglam, sha256


def _kopya(kaynak: Path, alt: str) -> Path:
    from .crs_geometri import _kopyala

    hedef = _kopyala(kaynak, Y.KLASORLER["kopya"] / alt)
    if sha256(hedef) != sha256(kaynak):
        raise RuntimeError(f"Çalışma kopyası doğrulanamadı: {kaynak}")
    return hedef


def _glob_ci(klasor: Path, uzanti: str) -> list[Path]:
    if not klasor.exists():
        return []
    return sorted(p for p in klasor.iterdir() if p.is_file() and p.suffix.lower() == uzanti.lower())


# --------------------------------------------------------------------- Netcad
def ncz_kaynaklari() -> list[Path]:
    return _glob_ci(Y.BINA_KLASORU, ".ncz")


def ncz_yukle(bag: Baglam) -> dict | None:
    import geopandas as gpd
    import pandas as pd

    kaynaklar = ncz_kaynaklari()
    if not kaynaklar:
        bag.kk("Netcad bina dosyası", "UYARI", "yok", f"{Y.BINA_KLASORU} içinde .NCZ yok", "Veri")
        return None
    sonuc = {"dosyalar": [], "bina": [], "kurum": [], "plan": [], "etiket": [], "plan_ham": []}
    for kaynak in kaynaklar:
        yol = _kopya(kaynak, "bina")
        ic = netcad_ncz.oku(yol)
        b = ic.butunluk
        temiz = b["atlanan_oran"] < 1e-3 and b["kapanmayan_halka"] == 0 and b["cozulemeyen_alan_kaydi"] == 0 \
            and b["bbox_disi_nokta_iceren"] == 0
        bag.kk(f"Netcad okuma bütünlüğü ({kaynak.name})", "GEÇTİ" if temiz else "UYARI",
               f"{b['alan_sayisi']} alan, {b['yazi_sayisi']} yazı; atlanan {b['atlanan_bayt']} bayt (%{100*b['atlanan_oran']:.4f})",
               f"kapanmayan halka {b['kapanmayan_halka']}, çözülemeyen kayıt {b['cozulemeyen_alan_kaydi']}, "
               f"bbox dışı {b['bbox_disi_nokta_iceren']}; sürüm {ic.surum}", "Veri")
        pj = ic.projeksiyon
        if pj is None:
            bag.uyar(f"{kaynak.name}: MPROJ projeksiyon bloğu okunamadı; dosya analize alınmadı")
            continue
        crs = f"EPSG:{pj.epsg}" if pj.epsg else pj.proj4()
        bag.kk(f"Netcad projeksiyon tanımı ({kaynak.name})", "GEÇTİ" if pj.epsg else "UYARI",
               f"TM {pj.merkez_meridyen:g}°, k0={pj.k0:g}, FE={pj.false_easting:.0f}, a={pj.a:.0f}, 1/f={pj.ters_basiklik:.9f}",
               f"elipsoit {pj.elipsoit} → {crs}", "CRS")
        bag.islem("netcad_ncz.oku (tersine mühendislik okuyucu)", dosya=kaynak.name, surum=ic.surum, crs=crs,
                  katmanlar=ic.katmanlar, **{k: v for k, v in b.items() if k != "kayit_tipleri"})
        sonuc["dosyalar"].append({"dosya": kaynak.name, "sha256": sha256(kaynak), "surum": ic.surum, "crs": crs,
                                  "katmanlar": ic.katmanlar, "butunluk": b,
                                  "projeksiyon": {"tip": pj.tip, "merkez_meridyen": pj.merkez_meridyen, "a": pj.a, "b": pj.b,
                                                  "ters_basiklik": pj.ters_basiklik, "k0": pj.k0,
                                                  "false_easting": pj.false_easting, "elipsoit": pj.elipsoit, "epsg": pj.epsg}})
        g = netcad_ncz.geodataframe(ic, crs=crs)
        g["kaynak_dosya"] = kaynak.name
        g["geometry"] = g.geometry.make_valid()
        for anahtar, katmanlar in (("bina", Y.NCZ_KATMANLARI["bina"]), ("kurum", Y.NCZ_KATMANLARI["resmi_kurum"]),
                                   ("plan", Y.NCZ_KATMANLARI["plan_siniri"])):
            gg = g[g["ncz_katman"].isin(katmanlar)]
            if len(gg):
                sonuc[anahtar].append(gg.to_crs(Y.ANALIZ_CRS))
                if anahtar == "plan":
                    sonuc["plan_ham"].append(gg)
        e = netcad_ncz.yazilar_gdf(ic, crs=crs)
        e = e[(e["metin"].str.strip() != "") & e["ncz_katman"].isin(Y.NCZ_KATMANLARI["etiket"])]
        if len(e):
            sonuc["etiket"].append(e.to_crs(Y.ANALIZ_CRS))
        kat = [y for y in ic.yazilar if y["katman_adi"] == "Z_KAT_ADEDI"]
        sonuc["kat_adedi_yazi"] = len(kat)
        sonuc["kat_adedi_dolu"] = sum(bool(y["metin"].strip()) for y in kat)

    def birlestir(liste):
        if not liste:
            return None
        return gpd.GeoDataFrame(pd.concat(liste, ignore_index=True), crs=liste[0].crs)

    for k in ("bina", "kurum", "plan", "etiket", "plan_ham"):
        sonuc[k] = birlestir(sonuc[k])
    bina = sonuc["bina"]
    if bina is not None:
        bina = bina[~bina.geometry.is_empty & bina.geometry.notna()].copy()
        bina["bina_id"] = [f"B{i:05d}" for i in range(len(bina))]
        sonuc["bina"] = bina
    kurum = sonuc["kurum"]
    if kurum is not None and sonuc["etiket"] is not None:
        kurum = _etiketle(kurum, sonuc["etiket"], bag.parametreler.tesis_etiket_esleme_m)
        sonuc["kurum"] = kurum
    LOG.info("Netcad: %s bina, %s resmi kurum alanı, %s plan sınırı poligonu, %s etiket",
             *(len(sonuc[k]) if sonuc[k] is not None else 0 for k in ("bina", "kurum", "plan", "etiket")))
    bag.veri["ncz"] = sonuc
    return sonuc


def _etiketle(kurum, etiket, esik_m):
    """Yazı etiketlerini (ör. 'HASTANE', 'BELEDİYE') resmi kurum poligonlarına bağlar:
    önce poligon içinde kalan etiket, yoksa ≤ esik_m en yakın etiket."""
    import shapely

    kurum = kurum.copy().reset_index(drop=True)
    ad = [""] * len(kurum)
    yontem = [""] * len(kurum)
    agac = shapely.STRtree(kurum.geometry.values)
    ici = agac.query(etiket.geometry.values, predicate="within")
    for e_i, k_i in zip(*ici):
        if not ad[k_i]:
            ad[k_i], yontem[k_i] = etiket["metin"].iat[e_i], "poligon içi"
    eagac = shapely.STRtree(etiket.geometry.values)
    for i, g in enumerate(kurum.geometry.values):
        if ad[i]:
            continue
        j, d = eagac.query_nearest(g, return_distance=True)
        if len(j) and d[0] <= esik_m:
            ad[i], yontem[i] = etiket["metin"].iat[j[0]], f"en yakın etiket ({d[0]:.0f} m)"
    kurum["kurum_adi"] = ad
    kurum["etiket_yontemi"] = yontem
    return kurum


# ------------------------------------------------------------------------ OSM
def _osm_meta(zip_yol: Path) -> dict:
    meta = {"dosya": zip_yol.name}
    try:
        with zipfile.ZipFile(zip_yol) as z:
            ad = next((n for n in z.namelist() if n.lower().endswith("readme.txt")), None)
            if ad:
                for satir in z.read(ad).decode("utf-8", "replace").splitlines():
                    for anahtar in ("Generated", "Snapshot", "License", "Source", "Dataset", "Features", "oex version"):
                        if satir.strip().startswith(anahtar + ":"):
                            meta[anahtar.lower().replace(" ", "_")] = satir.split(":", 1)[1].strip()
    except zipfile.BadZipFile:
        meta["hata"] = "bozuk zip"
    return meta


def _zip_katmanlari(zip_yol: Path) -> list[str]:
    with zipfile.ZipFile(zip_yol) as z:
        return sorted(n[:-4] for n in z.namelist() if n.lower().endswith(".shp"))


def osm_yukle(bag: Baglam) -> dict | None:
    import geopandas as gpd
    import pandas as pd
    from shapely.geometry import box

    mevcut = {k: Y.OSM_KLASORU / v for k, v in Y.OSM_DOSYALARI.items() if (Y.OSM_KLASORU / v).exists()}
    if not mevcut:
        bag.kk("OSM verisi", "UYARI", "yok", f"{Y.OSM_KLASORU} içinde HOT OSM zip'i yok", "Veri")
        return None
    alan = bag.veri["calisma_alani"]
    kutu_utm = box(*alan.total_bounds).buffer(3000, join_style=2)
    kutu = tuple(round(v, 4) for v in gpd.GeoSeries([kutu_utm], crs=Y.ANALIZ_CRS).to_crs(4326).total_bounds)
    anahtar = {"kutu": kutu, "surum": 1, "zipler": {k: sha256(p) for k, p in mevcut.items()}}
    onbellek = Y.KLASORLER["calisma"] / "osm_kirpilmis.gpkg"
    anahtar_yol = Y.KLASORLER["calisma"] / "osm_onbellek.json"
    sonuc: dict = {"meta": {k: _osm_meta(p) for k, p in mevcut.items()}, "kutu_4326": kutu}
    if onbellek.exists() and anahtar_yol.exists() and json.loads(anahtar_yol.read_text(encoding="utf-8")) == anahtar:
        import pyogrio

        for ad, _ in pyogrio.list_layers(onbellek):
            sonuc[ad] = gpd.read_file(onbellek, layer=ad)
        LOG.info("OSM önbellekten okundu (%s)", onbellek.name)
    else:
        if onbellek.exists():
            onbellek.unlink()
        for ad, zip_yol in mevcut.items():
            parcalar = []
            for katman in _zip_katmanlari(zip_yol):
                g = gpd.read_file(f"/vsizip/{zip_yol.as_posix()}/{katman}.shp", bbox=kutu)
                if len(g):
                    g["osm_katman"] = katman
                    parcalar.append(g)
            if not parcalar:
                continue
            g = gpd.GeoDataFrame(pd.concat(parcalar, ignore_index=True), crs=parcalar[0].crs).to_crs(Y.ANALIZ_CRS)
            for c in g.columns:
                if g[c].dtype == object and c != "geometry":
                    g[c] = g[c].astype(str).replace({"None": "", "nan": ""})
            sonuc[ad] = g
            g.to_file(onbellek, layer=ad, driver="GPKG")
            bag.islem("OSM kırpma (/vsizip/ + bbox)", veri=ad, zip=zip_yol.name, kutu_4326=kutu, oge=len(g))
        anahtar_yol.write_text(json.dumps(anahtar), encoding="utf-8")
    if "yol" in sonuc:
        yol = sonuc["yol"]
        yol = yol[yol.geom_type.isin(["LineString", "MultiLineString"])].copy()
        yol["arac_yolu"] = yol["highway"].isin(Y.ARAC_YOLU_SINIFLARI)
        sonuc["yol"] = yol
    for ad, m in sonuc["meta"].items():
        bag.kk(f"OSM {ad}", "BİLGİ", f"{len(sonuc.get(ad, [])) if ad in sonuc else 0} öğe (kutu içinde)",
               f"anlık görüntü {m.get('snapshot', '?')}; lisans {m.get('license', '?')}", "Veri")
    bag.veri["osm"] = sonuc
    return sonuc


def kritik_tesisler(bag: Baglam):
    """OSM eğitim/sağlık tesisleri + Netcad resmi kurum alanları -> tek tablo (EPSG:32635)."""
    import geopandas as gpd
    import pandas as pd
    import shapely

    parca = []
    osm = bag.veri.get("osm") or {}
    for kategori, (veri, amenity, healthcare, building) in Y.TESIS_SINIFLARI.items():
        g = osm.get(veri)
        if g is None or not len(g):
            continue
        m = g.get("amenity", pd.Series("", index=g.index)).isin(amenity)
        if healthcare and "healthcare" in g:
            m |= g["healthcare"].isin(healthcare)
        if building and "building" in g:
            m |= g["building"].isin(building)
        if kategori == "saglik":  # eczaneleri sağlık tesisinden ayır
            m &= ~g.get("amenity", pd.Series("", index=g.index)).isin(("pharmacy",))
            if "healthcare" in g:
                m &= ~g["healthcare"].isin(("pharmacy",))
        gg = g[m].copy()
        if not len(gg):
            continue
        # aynı tesisi temsil eden nokta + poligon çiftlerinde poligonu tut
        pol = gg[gg.geom_type.isin(["Polygon", "MultiPolygon"])]
        nok = gg[~gg.index.isin(pol.index)]
        if len(pol) and len(nok):
            ici = shapely.STRtree(pol.geometry.values).query(nok.geometry.values, predicate="within")
            nok = nok.drop(nok.index[np.unique(ici[0])])
        gg = pd.concat([pol, nok])
        gg = gpd.GeoDataFrame({"kategori": kategori, "kaynak": "OSM", "ad": gg.get("name", ""),
                               "tur": gg.get("amenity", "").where(gg.get("amenity", "") != "", gg.get("building", "")),
                               "osm_id": gg.get("id", "").astype(str)}, geometry=gg.geometry.values, crs=Y.ANALIZ_CRS)
        parca.append(gg)
    ncz = bag.veri.get("ncz") or {}
    kurum = ncz.get("kurum")
    if kurum is not None and len(kurum):
        parca.append(gpd.GeoDataFrame({"kategori": "resmi_kurum", "kaynak": "Netcad", "ad": kurum["kurum_adi"].values,
                                       "tur": "RESMI_KURUM", "osm_id": ""}, geometry=kurum.geometry.values, crs=Y.ANALIZ_CRS))
    if not parca:
        return None
    t = gpd.GeoDataFrame(pd.concat(parca, ignore_index=True), crs=Y.ANALIZ_CRS)
    alan = bag.veri["calisma_alani"].geometry.iloc[0]
    t = t[t.intersects(alan)].reset_index(drop=True)
    t["tesis_id"] = [f"T{i:04d}" for i in range(len(t))]
    return t


# --------------------------------------------------------------------- borular
def boru_kaynaklari() -> list[Path]:
    return _glob_ci(Y.BORU_KLASORU, ".shp") + _glob_ci(Y.BORU_KLASORU, ".zip")


def borular_yukle(bag: Baglam):
    import geopandas as gpd
    import pandas as pd

    kaynaklar = boru_kaynaklari()
    if not kaynaklar:
        bag.kk("Boru envanteri", "UYARI", "yok", f"{Y.BORU_KLASORU} boş", "Veri")
        return None
    parca = []
    for k in kaynaklar:
        if k.suffix.lower() == ".shp":
            yol = k  # shapefile bileşenleri birlikte okunur; kaynak klasörden yalnızca okunur
            g = gpd.read_file(yol)
        else:
            yol = _kopya(k, "borular")
            g = gpd.read_file(f"zip://{yol.as_posix()}")
        if g.crs is None:
            bag.uyar(f"Boru verisi CRS tanımsız: {k.name} — analize alınmadı")
            continue
        g["kaynak_dosya"] = k.name
        parca.append(g.to_crs(Y.ANALIZ_CRS))
    if not parca:
        return None
    g = gpd.GeoDataFrame(pd.concat(parca, ignore_index=True), crs=Y.ANALIZ_CRS)
    ad = {v: k for k, v in Y.BORU_ALANLARI.items() if v in g.columns}
    g = g.rename(columns=ad)
    eksik = [k for k in Y.BORU_ALANLARI if k not in g.columns]
    if eksik:
        bag.uyar(f"Boru envanterinde beklenen alanlar yok: {eksik}")
    g = g[g.geom_type.isin(["LineString", "MultiLineString"])].reset_index(drop=True)
    g["boru_id"] = [f"P{i:04d}" for i in range(len(g))]
    bag.kk("Boru envanteri", "BİLGİ", f"{len(g)} boru, {g.length.sum()/1000:.2f} km",
           f"alanlar: {', '.join(c for c in Y.BORU_ALANLARI if c in g.columns)}; CRS {parca[0].crs.to_string() if parca else ''}", "Veri")
    bag.veri["borular"] = g
    return g


# ----------------------------------------------------------------------- jeoit
def jeoit_yolu() -> Path | None:
    p = Y.JEOIT_KLASORU / Y.JEOIT_DOSYASI
    return p if p.exists() else None


def jeoit_izgarasi(gt, shape, wkt) -> np.ndarray | None:
    """EGM2008 jeoit ondülasyonu N (m), verilen raster ızgarasında (bilineer)."""
    from osgeo import gdal

    p = jeoit_yolu()
    if p is None:
        return None
    nr, nc = shape
    x0, y1 = gt[0], gt[3]
    x1, y0 = gt[0] + nc * gt[1], gt[3] + nr * gt[5]
    ds = gdal.Warp("", str(p), format="MEM", dstSRS=wkt, outputBounds=(x0, y0, x1, y1), width=nc, height=nr,
                   resampleAlg="bilinear")
    return ds.GetRasterBand(1).ReadAsArray().astype(np.float64)


def jeoit_noktalar(x, y) -> np.ndarray | None:
    """Analiz CRS'indeki noktalarda N (m), bilineer."""
    import pyproj
    from osgeo import gdal

    p = jeoit_yolu()
    if p is None:
        return None
    lon, lat = pyproj.Transformer.from_crs(Y.ANALIZ_CRS, 4326, always_xy=True).transform(np.asarray(x), np.asarray(y))
    ds = gdal.Open(str(p))
    gt = ds.GetGeoTransform()
    c = (lon - gt[0]) / gt[1] - 0.5
    r = (lat - gt[3]) / gt[5] - 0.5
    c0, r0 = int(np.floor(c.min())), int(np.floor(r.min()))
    w, h = int(np.floor(c.max())) - c0 + 2, int(np.floor(r.max())) - r0 + 2
    a = ds.GetRasterBand(1).ReadAsArray(c0, r0, w, h).astype(np.float64)
    return bilineer(a, c - c0, r - r0)


def bilineer(a: np.ndarray, c, r) -> np.ndarray:
    """Hücre merkezli dizide (sütun, satır) kesirli konumlarda bilineer değer."""
    c = np.asarray(c, dtype=float)
    r = np.asarray(r, dtype=float)
    c0 = np.clip(np.floor(c).astype(int), 0, a.shape[1] - 2)
    r0 = np.clip(np.floor(r).astype(int), 0, a.shape[0] - 2)
    fc, fr = c - c0, r - r0
    return (a[r0, c0] * (1 - fc) * (1 - fr) + a[r0, c0 + 1] * fc * (1 - fr) +
            a[r0 + 1, c0] * (1 - fc) * fr + a[r0 + 1, c0 + 1] * fc * fr)


def raster_nokta(yol: Path, x, y) -> np.ndarray:
    """GeoTIFF'ten (analiz CRS'i) noktalarda bilineer değer; NoData -> NaN."""
    from osgeo import gdal

    ds = gdal.Open(str(yol))
    gt = ds.GetGeoTransform()
    b = ds.GetRasterBand(1)
    c = (np.asarray(x) - gt[0]) / gt[1] - 0.5
    r = (np.asarray(y) - gt[3]) / gt[5] - 0.5
    c0, r0 = max(int(np.floor(c.min())) - 1, 0), max(int(np.floor(r.min())) - 1, 0)
    w = min(int(np.floor(c.max())) + 3, ds.RasterXSize) - c0
    h = min(int(np.floor(r.max())) + 3, ds.RasterYSize) - r0
    a = b.ReadAsArray(c0, r0, w, h).astype(np.float64)
    nd = b.GetNoDataValue()
    if nd is not None:
        a[a == nd] = np.nan
    a[np.abs(a) > 1e30] = np.nan
    return bilineer(a, c - c0, r - r0)
