"""Aşama 6 - Altyapı, kanalizasyon ve bina verileriyle mekânsal karşılaştırma.

Her senaryo için:
* çizgi altyapı (yağmur suyu, kanalizasyon, olası menfez): en yakın akım yoluna
  mesafe, kesişim noktaları, tampon (15/30/60/100 m) içinde kalan uzunluk;
* nokta altyapı (rögar, ızgara): en yakın akım yoluna mesafe, en yakın akımın
  Strahler sırası, nokta katkı alanı (3x3 pencere maksimum);
* akım yolu tarafı: altyapı kapsama alanında her segmentin en yakın yağmur suyu
  hattına mesafesi ("altyapıya yakın / uzak akım yolları");
* bina: veri geldiğinde çalışan hazır modül (``bina_analizi``).
"""
from __future__ import annotations

import numpy as np

from . import yapilandirma as Y
from .kayit import LOG, Baglam


def _gercek(uzunluk, k):
    return uzunluk / k


def _nokta_katki_ha(bag: Baglam, geoms) -> np.ndarray:
    h = bag.veri["hidro"]
    gt, (nr, nc) = h["gt"], h["shape"]
    acc = h["acc"].reshape(nr, nc)
    import shapely

    xy = shapely.get_coordinates(geoms)
    j = ((xy[:, 0] - gt[0]) // gt[1]).astype(int)
    i = ((gt[3] - xy[:, 1]) // abs(gt[5])).astype(int)
    out = np.full(len(xy), np.nan)
    for k, (a, b) in enumerate(zip(i, j)):
        if 0 <= a < nr and 0 <= b < nc:
            out[k] = acc[max(a - 1, 0):a + 2, max(b - 1, 0):b + 2].max() / 1e4
    return out


def calistir(bag: Baglam) -> dict:
    import geopandas as gpd
    import pandas as pd
    import shapely

    P = bag.parametreler
    alt = bag.veri["altyapi"].copy()
    k = bag.veri["hidro"]["k_ort"]
    alt["uzunluk_m"] = np.where(alt["sinif"].isin(Y.CIZGI_SINIFLARI), alt.length / k, np.nan)
    nokta = alt["sinif"].isin(Y.NOKTA_SINIFLARI)
    alt.loc[nokta, "katki_alani_ha"] = _nokta_katki_ha(bag, alt.loc[nokta].geometry.values)
    ozet = []
    kesisimler = []
    akim_tarafi = {}
    akim_ozet = []
    kapsama = bag.veri["kapsama"].geometry.iloc[0]
    yagmur = alt[alt["sinif"] == "yagmursuyu_hatti"]
    yagmur_birlesik = shapely.union_all(yagmur.geometry.values)
    acc2 = bag.veri["hidro"]["acc"]
    for ad, S in bag.veri["senaryolar"].items():
        akim = S["pencere_gdf"]
        agac = shapely.STRtree(akim.geometry.values)
        idx, mes = agac.query_nearest(alt.geometry.values, return_distance=True, all_matches=False)
        # query_nearest çıktısı (2,n): [girdi indeksi, ağaç indeksi]
        mesafe = np.full(len(alt), np.nan)
        sira = np.full(len(alt), 0)
        mesafe[idx[0]] = mes
        sira[idx[0]] = akim["strahler"].values[idx[1]]
        alt[f"mesafe_m_{ad}"] = mesafe / k
        alt[f"en_yakin_strahler_{ad}"] = sira
        # tamponlar yalnızca altyapı çevresindeki akımlar için (hız)
        x0, y0, x1, y1 = alt.total_bounds
        pay = 2 * max(P.yakinlik_esikleri_m) * k
        yerel = akim.cx[x0 - pay:x1 + pay, y0 - pay:y1 + pay]
        akim_birlesik = shapely.union_all(yerel.geometry.values)
        tamponlar = {d: akim_birlesik.buffer(d * k, quad_segs=8) for d in P.yakinlik_esikleri_m}
        cizgi = alt["sinif"].isin(Y.CIZGI_SINIFLARI)
        # kesişimler
        kes_say = np.zeros(len(alt), dtype=int)
        cand = agac.query(alt.loc[cizgi].geometry.values, predicate="intersects")
        cizgi_idx = np.flatnonzero(cizgi.values)
        for a_, b_ in zip(cizgi_idx[cand[0]], cand[1]):
            ix = shapely.intersection(alt.geometry.values[a_], akim.geometry.values[b_])
            pts = shapely.get_parts(ix)
            pts = [p if p.geom_type == "Point" else p.representative_point() for p in pts if not p.is_empty]
            kes_say[a_] += len(pts)
            for p in pts:
                kesisimler.append({"senaryo": ad, "esik_ha": S["esik_ha"], "oge_id": alt["oge_id"].iat[a_],
                                   "sinif": alt["sinif"].iat[a_], "sinif_adi": alt["sinif_adi"].iat[a_],
                                   "hat": alt["hat"].iat[a_], "segment_id": akim["segment_id"].iat[b_],
                                   "strahler": int(akim["strahler"].iat[b_]), "geometry": p})
        alt[f"kesisim_{ad}"] = np.where(cizgi, kes_say, 0)
        for d, tmp in tamponlar.items():
            if d == P.kararlilik_esigi_m:
                alt[f"yakin{int(d)}_{ad}"] = alt[f"mesafe_m_{ad}"] <= d
        # sınıf × hat özetleri
        for (sinif, hat), g in list(alt.groupby(["sinif", "hat"])) + [((s, "TUM"), gg) for s, gg in alt.groupby("sinif")]:
            satir = {"senaryo": ad, "esik_ha": S["esik_ha"], "sinif": sinif, "sinif_adi": Y.SINIF_ADLARI[sinif],
                     "hat": hat, "oge_sayisi": len(g),
                     "medyan_mesafe_m": float(np.nanmedian(g[f"mesafe_m_{ad}"])),
                     "p90_mesafe_m": float(np.nanpercentile(g[f"mesafe_m_{ad}"], 90)),
                     "min_mesafe_m": float(np.nanmin(g[f"mesafe_m_{ad}"]))}
            if sinif in Y.CIZGI_SINIFLARI:
                net = shapely.union_all(g.geometry.values)
                satir["toplam_uzunluk_m"] = float(g["uzunluk_m"].sum())
                satir["net_uzunluk_m"] = float(net.length / k)
                satir["kesisim_sayisi"] = int(g[f"kesisim_{ad}"].sum())
                satir["kesisen_oge_sayisi"] = int((g[f"kesisim_{ad}"] > 0).sum())
                for d, tmp in tamponlar.items():
                    icte = net.intersection(tmp).length / k
                    satir[f"uzunluk_{int(d)}m_ici_m"] = float(icte)
                    satir[f"oran_{int(d)}m_ici_yuzde"] = float(100 * icte / satir["net_uzunluk_m"]) if satir["net_uzunluk_m"] else np.nan
            else:
                satir["medyan_katki_alani_ha"] = float(np.nanmedian(g["katki_alani_ha"]))
                for d in P.yakinlik_esikleri_m:
                    satir[f"oge_{int(d)}m_ici_yuzde"] = float(100 * (g[f"mesafe_m_{ad}"] <= d).mean())
            ozet.append(satir)

        # akım yolu tarafı: kapsama alanında
        ak = gpd.clip(akim, kapsama)
        ak = ak[ak.geom_type.isin(["LineString", "MultiLineString"])].copy()
        if len(ak):
            ak["uzunluk_m"] = ak.length / k
            ak["yagmursuyu_mesafe_m"] = shapely.distance(ak.geometry.values, yagmur_birlesik) / k
            ak["karsilanma"] = pd.cut(ak["yagmursuyu_mesafe_m"], [-1, 30, 100, np.inf],
                                      labels=["≤30 m: altyapıya yakın", "30-100 m: kısmen", ">100 m: altyapıdan uzak"]).astype(str)
            akim_tarafi[ad] = ak
            for (u, kar), g in ak.groupby(["strahler", "karsilanma"]):
                akim_ozet.append({"senaryo": ad, "esik_ha": S["esik_ha"], "strahler": int(u), "karsilanma": kar,
                                  "segment_sayisi": len(g), "uzunluk_m": float(g["uzunluk_m"].sum())})
    kes = gpd.GeoDataFrame(kesisimler, geometry="geometry", crs=Y.ANALIZ_CRS) if kesisimler else \
        gpd.GeoDataFrame({"senaryo": []}, geometry=[], crs=Y.ANALIZ_CRS)
    if len(kes):
        kes["katki_alani_ha"] = _nokta_katki_ha(bag, kes.geometry.values)
    ozet_df = pd.DataFrame(ozet)
    akim_ozet_df = pd.DataFrame(akim_ozet)
    if len(akim_ozet_df):
        top = akim_ozet_df.groupby("senaryo")["uzunluk_m"].transform("sum")
        akim_ozet_df["oran_yuzde"] = 100 * akim_ozet_df["uzunluk_m"] / top
    bag.veri["altyapi_sonuc"] = alt
    bag.veri["altyapi_ozet"] = ozet_df
    bag.veri["kesisimler"] = kes
    bag.veri["akim_altyapi"] = akim_tarafi
    bag.veri["akim_altyapi_ozet"] = akim_ozet_df
    for ad in bag.veri["senaryolar"]:
        r = ozet_df[(ozet_df.senaryo == ad) & (ozet_df.sinif == "yagmursuyu_hatti") & (ozet_df.hat == "TUM")]
        if len(r):
            r = r.iloc[0]
            LOG.info("  %s: yağmur suyu hattı medyan mesafe %.1f m; 30 m içinde %%%.1f; %d kesişim",
                     ad, r["medyan_mesafe_m"], r["oran_30m_ici_yuzde"], r["kesisim_sayisi"])
    return {"ozet": ozet_df, "kesisimler": kes}


# ------------------------------------------------------------------ bina
def bina_kaynaklari() -> list:
    if not Y.BINA_KLASORU.exists():
        return []
    return sorted(list(Y.BINA_KLASORU.glob("*.gpkg")) + list(Y.BINA_KLASORU.glob("*.shp")))


def bina_analizi(binalar, senaryolar: dict, k: float, esikler_m=(15.0, 30.0, 60.0)):
    """Bina taban alanları ile akım yolları karşılaştırması (veri geldiğinde).

    binalar: Poligon GeoDataFrame (analiz CRS'inde). Döndürür: (bina tablosu, özet).
    """
    import pandas as pd
    import shapely

    b = binalar.copy()
    b = b[b.geometry.notna() & ~b.geometry.is_empty].copy()
    b["geometry"] = b.geometry.make_valid()
    b["taban_alani_m2"] = b.area / k ** 2
    ozet = []
    for ad, S in senaryolar.items():
        akim = S["pencere_gdf"] if "pencere_gdf" in S else S["gdf"]
        birlesik = shapely.union_all(akim.geometry.values)
        b[f"mesafe_m_{ad}"] = shapely.distance(b.geometry.values, birlesik) / k
        b[f"akim_kesiyor_{ad}"] = shapely.intersects(b.geometry.values, birlesik)
        satir = {"senaryo": ad, "bina_sayisi": len(b),
                 "akim_yolu_kesen_bina": int(b[f"akim_kesiyor_{ad}"].sum()),
                 "medyan_mesafe_m": float(b[f"mesafe_m_{ad}"].median())}
        for d in esikler_m:
            tampon = birlesik.buffer(d * k)
            satir[f"bina_{int(d)}m_ici"] = int((b[f"mesafe_m_{ad}"] <= d).sum())
            satir[f"taban_alani_{int(d)}m_ici_m2"] = float(
                shapely.area(shapely.intersection(b.geometry.values, tampon)).sum() / k ** 2) if len(b) else 0.0
        ozet.append(satir)
    return b, pd.DataFrame(ozet)


def bina_calistir(bag: Baglam):
    """Bina verisi varsa analiz eder; yoksa None döner (VERİ BEKLİYOR)."""
    import geopandas as gpd
    import pandas as pd

    kaynak = bina_kaynaklari()
    if not kaynak:
        return None
    parca = []
    for p in kaynak:
        g = gpd.read_file(p)
        if g.crs is None:
            bag.uyar(f"Bina verisi CRS tanımsız: {p.name} — analize alınmadı (CRS belirtilmeli)")
            continue
        parca.append(g.to_crs(Y.ANALIZ_CRS))
    if not parca:
        return None
    binalar = gpd.GeoDataFrame(pd.concat(parca, ignore_index=True), crs=Y.ANALIZ_CRS)
    binalar = binalar[binalar.geom_type.isin(["Polygon", "MultiPolygon"])]
    b, oz = bina_analizi(binalar, bag.veri["senaryolar"], bag.veri["hidro"]["k_ort"],
                         tuple(d for d in bag.parametreler.yakinlik_esikleri_m if d <= 60))
    bag.veri["bina_sonuc"] = b
    bag.veri["bina_ozet"] = oz
    return oz
