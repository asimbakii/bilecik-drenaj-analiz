"""Aşama 6c-6e - Bina, kritik tesis ve yol maruziyeti; boru envanteri; sınıf doğrulamaları.

* Bina (Netcad 'Z_YAPI_PL'): akım yoluna mesafe, kesişim, tampon içi taban alanı.
* Kritik tesisler (OSM eğitim/sağlık + Netcad resmi kurum): akım yoluna mesafe ve Strahler.
* Yol × akım yolu kesişimleri: potansiyel menfez/geçiş gereksinim noktaları; altyapı kapsama
  alanında, 30 m içinde CAD drenaj öğesi bulunup bulunmadığı.
* Kentsel gerçekçilik: akım yolu uzunluğunun bina içinde / yol koridorunda kalan oranının,
  bu yüzeylerin alan payına oranı (zenginleşme oranı; 1 = rastlantısal).
* Boru envanteri: veri tutarlılığı, CAD ile eşleşme (V10), çap ↔ katkı alanı ilişkisi.
* 'Menfez (olası)' sınıfının yol yakınlığı testi (V11).

Tüm metrikler topoğrafik akım yollarına dayanır (V17); taşkın tehlikesi değildir.
"""
from __future__ import annotations

import numpy as np

from . import ek_veri as E
from . import varsayimlar as V
from . import yapilandirma as Y
from .kayit import LOG, Baglam


def _katki_ha(bag, xy):
    h = bag.veri["hidro"]
    gt, (nr, nc) = h["gt"], h["shape"]
    acc = h["acc"].reshape(nr, nc)
    j = ((xy[:, 0] - gt[0]) // gt[1]).astype(int)
    i = ((gt[3] - xy[:, 1]) // abs(gt[5])).astype(int)
    out = np.full(len(xy), np.nan)
    for k, (a, b) in enumerate(zip(i, j)):
        if 0 <= a < nr and 0 <= b < nc:
            out[k] = acc[max(a - 1, 0):a + 2, max(b - 1, 0):b + 2].max() / 1e4
    return out


def _en_yakin(geoms, akim, k, maks_m=2000.0):
    import shapely

    agac = shapely.STRtree(akim.geometry.values)
    idx, d = agac.query_nearest(geoms, return_distance=True, all_matches=False, max_distance=maks_m * k)
    mes = np.full(len(geoms), np.nan)
    sira = np.zeros(len(geoms), int)
    mes[idx[0]] = d / k
    sira[idx[0]] = akim["strahler"].values[idx[1]]
    return mes, sira


# =========================================================================== bina
def bina(bag: Baglam):
    import pandas as pd
    import shapely

    ncz = bag.veri.get("ncz") or {}
    b = ncz.get("bina")
    if b is None or not len(b):
        V.guncelle(bag, "V15", V.VERI_YOK, "Bina verisi yok.")
        return None
    P = bag.parametreler
    k = bag.veri["hidro"]["k_ort"]
    alan = bag.veri["calisma_alani"].geometry.iloc[0]
    b = b[b.intersects(alan)].copy()
    b["taban_alani_m2"] = b.area / k ** 2
    ozet = []
    for ad, S in bag.veri["senaryolar"].items():
        akim = S["pencere_gdf"]
        b[f"mesafe_m_{ad}"], b[f"en_yakin_strahler_{ad}"] = _en_yakin(b.geometry.values, akim, k)
        kes = shapely.STRtree(akim.geometry.values).query(b.geometry.values, predicate="intersects")
        isaret = np.zeros(len(b), bool)
        isaret[np.unique(kes[0])] = True
        b[f"akim_kesiyor_{ad}"] = isaret
        satir = {"senaryo": ad, "esik_ha": S["esik_ha"], "bina_sayisi": len(b),
                 "toplam_taban_alani_ha": float(b["taban_alani_m2"].sum() / 1e4),
                 "akim_yolu_kesen_bina": int(b[f"akim_kesiyor_{ad}"].sum()),
                 "kesen_strahler2plus": int((b[f"akim_kesiyor_{ad}"] & (b[f"en_yakin_strahler_{ad}"] >= 2)).sum()),
                 "kesen_strahler3plus": int((b[f"akim_kesiyor_{ad}"] & (b[f"en_yakin_strahler_{ad}"] >= 3)).sum()),
                 "medyan_mesafe_m": float(np.nanmedian(b[f"mesafe_m_{ad}"]))}
        for d in P.yakinlik_esikleri_m[:3]:
            satir[f"bina_{int(d)}m_ici"] = int((b[f"mesafe_m_{ad}"] <= d).sum())
            satir[f"bina_{int(d)}m_ici_yuzde"] = float(100 * (b[f"mesafe_m_{ad}"] <= d).mean())
        ozet.append(satir)
    oz = pd.DataFrame(ozet)
    bag.veri["bina_sonuc"] = b
    bag.veri["bina_ozet"] = oz
    kat = (ncz.get("kat_adedi_yazi", 0), ncz.get("kat_adedi_dolu", 0))
    d0 = (ncz.get("dosyalar") or [{}])[0]
    bt = d0.get("butunluk", {})
    V.guncelle(bag, "V15", V.KISMEN,
               f"Netcad {d0.get('surum')} dosyasından {bt.get('alan_sayisi', 0)} alan nesnesi okundu (kapanmayan halka "
               f"{bt.get('kapanmayan_halka')}, çözülemeyen kayıt {bt.get('cozulemeyen_alan_kaydi')}, atlanan bayt "
               f"%{100*bt.get('atlanan_oran', 0):.4f}); çalışma alanında {len(b)} bina. Dosyada tarih/güncellik bilgisi yoktur; "
               f"'Z_KAT_ADEDI' katmanındaki {kat[0]} yazının {kat[1]}'i dolu — kat adedi kullanılamaz.",
               bina=len(b), kat_adedi_yazi=kat[0], kat_adedi_dolu=kat[1])
    LOG.info("Bina: %d bina; %s", len(b), "; ".join(f"{r.senaryo}: {r.akim_yolu_kesen_bina} kesişen" for r in oz.itertuples()))
    return oz


# =================================================================== kritik tesis
def kritik_tesisler(bag: Baglam):
    import pandas as pd

    t = E.kritik_tesisler(bag)
    if t is None or not len(t):
        return None
    k = bag.veri["hidro"]["k_ort"]
    P = bag.parametreler
    for ad, S in bag.veri["senaryolar"].items():
        t[f"mesafe_m_{ad}"], t[f"en_yakin_strahler_{ad}"] = _en_yakin(t.geometry.values, S["pencere_gdf"], k)
    ozet = []
    for (ad, S) in bag.veri["senaryolar"].items():
        for kat, g in list(t.groupby("kategori")) + [("TUM", t)]:
            satir = {"senaryo": ad, "esik_ha": S["esik_ha"], "kategori": kat, "tesis": len(g),
                     "medyan_mesafe_m": float(np.nanmedian(g[f"mesafe_m_{ad}"]))}
            for d in P.yakinlik_esikleri_m[:3]:
                satir[f"{int(d)}m_ici"] = int((g[f"mesafe_m_{ad}"] <= d).sum())
            satir["30m_ici_strahler3plus"] = int(((g[f"mesafe_m_{ad}"] <= 30) & (g[f"en_yakin_strahler_{ad}"] >= 3)).sum())
            ozet.append(satir)
    bag.veri["tesis_sonuc"] = t
    bag.veri["tesis_ozet"] = pd.DataFrame(ozet)
    LOG.info("Kritik tesis: %d (%s)", len(t), t["kategori"].value_counts().to_dict())
    return bag.veri["tesis_ozet"]


# ================================================================= yol kesişimleri
def yol_kesisimleri(bag: Baglam):
    import geopandas as gpd
    import pandas as pd
    import shapely

    osm = bag.veri.get("osm") or {}
    yol = osm.get("yol")
    if yol is None:
        return None
    arac = yol[yol["arac_yolu"]].reset_index(drop=True)
    alan = bag.veri["calisma_alani"].geometry.iloc[0]
    kapsama = bag.veri["kapsama"].geometry.iloc[0]
    alt = bag.veri["altyapi_sonuc"]
    alt_agac = shapely.STRtree(alt.geometry.values)
    k = bag.veri["hidro"]["k_ort"]
    kay = []
    for ad, S in bag.veri["senaryolar"].items():
        akim = S["gdf"]
        agac = shapely.STRtree(arac.geometry.values)
        a_i, y_i = agac.query(akim.geometry.values, predicate="intersects")
        for a, yi in zip(a_i, y_i):
            ix = shapely.intersection(akim.geometry.values[a], arac.geometry.values[yi])
            for p in shapely.get_parts(ix):
                if p.is_empty:
                    continue
                p = p if p.geom_type == "Point" else p.representative_point()
                kay.append({"senaryo": ad, "esik_ha": S["esik_ha"], "segment_id": akim["segment_id"].iat[a],
                            "strahler": int(akim["strahler"].iat[a]), "yol_sinifi": arac["highway"].iat[yi],
                            "kopru": str(arac["bridge"].iat[yi]) if "bridge" in arac else "",
                            "yol_adi": arac["name"].iat[yi] if "name" in arac else "", "geometry": p})
    if not kay:
        return None
    g = gpd.GeoDataFrame(kay, geometry="geometry", crs=Y.ANALIZ_CRS)
    # aynı noktada birden fazla yol parçası -> tekil (0,5 m)
    g["_k"] = [f"{s}|{round(x*2)}|{round(y*2)}" for s, x, y in zip(g.senaryo, g.geometry.x, g.geometry.y)]
    g = g.drop_duplicates("_k").drop(columns="_k").reset_index(drop=True)
    g = g[g.within(alan)].reset_index(drop=True)
    g["katki_alani_ha"] = _katki_ha(bag, shapely.get_coordinates(g.geometry.values))
    g["kapsama_icinde"] = g.within(kapsama)
    idx, d = alt_agac.query_nearest(g.geometry.values, return_distance=True, all_matches=False)
    g["en_yakin_cad_drenaj_m"] = np.nan
    g.loc[idx[0], "en_yakin_cad_drenaj_m"] = d / k
    g["en_yakin_cad_sinif"] = ""
    g.loc[idx[0], "en_yakin_cad_sinif"] = alt["sinif"].values[idx[1]]
    g.loc[~g["kapsama_icinde"], ["en_yakin_cad_drenaj_m"]] = np.nan
    g.loc[~g["kapsama_icinde"], "en_yakin_cad_sinif"] = ""
    oz = []
    for (ad, u), gg in g.groupby(["senaryo", "strahler"]):
        kp = gg[gg.kapsama_icinde]
        oz.append({"senaryo": ad, "strahler": int(u), "kesisim": len(gg),
                   "medyan_katki_alani_ha": float(np.nanmedian(gg.katki_alani_ha)),
                   "kapsama_icinde": len(kp), "kapsamada_30m_ici_cad_drenaj": int((kp.en_yakin_cad_drenaj_m <= 30).sum())})
    bag.veri["yol_kesisim"] = g
    bag.veri["yol_kesisim_ozet"] = pd.DataFrame(oz)
    LOG.info("Yol × akım yolu kesişimi: %s", g.groupby("senaryo").size().to_dict())
    return g


# ============================================================ kentsel gerçekçilik
def kentsel_gerceklik(bag: Baglam):
    import pandas as pd
    import shapely

    ncz = bag.veri.get("ncz") or {}
    osm = bag.veri.get("osm") or {}
    alan = bag.veri["calisma_alani"].geometry.iloc[0]
    k = bag.veri["hidro"]["k_ort"]
    yuzeyler = {}
    if ncz.get("bina") is not None:
        yuzeyler["bina_ici"] = shapely.union_all(ncz["bina"].geometry.values).intersection(alan)
    if osm.get("yol") is not None:
        a = osm["yol"][osm["yol"]["arac_yolu"]]
        yuzeyler[f"yol_{bag.parametreler.yol_tamponu_m:g}m_koridoru"] = shapely.union_all(
            a.geometry.buffer(bag.parametreler.yol_tamponu_m * k).values).intersection(alan)
    if not yuzeyler:
        return None
    satir = []
    for ad, S in bag.veri["senaryolar"].items():
        L = S["gdf"].length.sum()
        for yz, geom in yuzeyler.items():
            pay = geom.area / alan.area
            ic = shapely.intersection(S["gdf"].geometry.values, geom)
            Li = shapely.length(ic).sum()
            satir.append({"senaryo": ad, "esik_ha": S["esik_ha"], "yuzey": yz, "alan_payi_yuzde": 100 * pay,
                          "akim_uzunlugu_payi_yuzde": 100 * Li / L, "zenginlesme_orani": (Li / L) / pay if pay else np.nan})
    df = pd.DataFrame(satir)
    bag.veri["kentsel_gerceklik"] = df
    return df


# ======================================================================= borular
def borular(bag: Baglam):
    import pandas as pd
    import shapely
    from scipy import stats

    b = bag.veri.get("borular")
    if b is None or not len(b):
        V.guncelle(bag, "V10", V.DOGRULANAMADI, "Boru envanteri yok.")
        return None
    P = bag.parametreler
    b = b.copy()
    k = bag.veri["hidro"]["k_ort"]
    bas = np.array([shapely.get_coordinates(g)[0] for g in b.geometry.values])
    son = np.array([shapely.get_coordinates(g)[-1] for g in b.geometry.values])
    dem = bag.veri["kopyalar"]["dem"]
    hb, hs = E.raster_nokta(dem, bas[:, 0], bas[:, 1]), E.raster_nokta(dem, son[:, 0], son[:, 1])
    b["geom_uzunluk_m"] = b.length / k
    kontrol = {}
    if {"giris_kot_m", "cikis_kot_m"} <= set(b.columns):
        b["akis_yonu_cekimle_uyumlu"] = b["giris_kot_m"] > b["cikis_kot_m"]
        kontrol["cekim_uyumu_yuzde"] = 100 * b["akis_yonu_cekimle_uyumlu"].mean()
        b["dem_yuzeyi_ayni_yonde_alcaliyor"] = hb > hs
        kontrol["dem_yon_uyumu_yuzde"] = 100 * np.nanmean(b["dem_yuzeyi_ayni_yonde_alcaliyor"])
        if "boy_m" in b and "egim_yuzde" in b:
            hes = 100 * (b["giris_kot_m"] - b["cikis_kot_m"]) / b["boy_m"]
            kontrol["egim_tutarlilik_medyan_fark_yuzde"] = float(np.nanmedian(np.abs(hes - b["egim_yuzde"])))
            kontrol["boy_tutarlilik_medyan_fark_m"] = float(np.nanmedian(np.abs(b["boy_m"] - b["geom_uzunluk_m"])))
        N = bag.veri.get("jeoit_N_nokta")
        Nb = E.jeoit_noktalar(bas[:, 0], bas[:, 1])
        if Nb is not None:
            b["gomulme_derinligi_giris_m"] = hb - Nb - b["giris_kot_m"]
    # CAD eşleşmesi (V10)
    alt = bag.veri["altyapi_sonuc"]
    yag = alt[alt["sinif"] == "yagmursuyu_hatti"]
    pts, sahip = [], []
    for i, g in enumerate(b.geometry.values):
        d = np.arange(0, g.length, 1.0)
        pts.append(shapely.get_coordinates(shapely.line_interpolate_point(g, d)))
        sahip.append(np.full(len(d), i))
    pts, sahip = np.vstack(pts), np.concatenate(sahip)
    agac = shapely.STRtree(yag.geometry.values)
    idx, dd = agac.query_nearest(shapely.points(pts), return_distance=True, all_matches=False)
    dist = np.full(len(pts), np.inf)
    dist[idx[0]] = dd / k
    hat = np.full(len(pts), "", dtype=object)
    hat[idx[0]] = yag["hat"].values[idx[1]]
    esle = dist <= P.boru_cad_esleme_m
    b["cad_eslesme_yuzde"] = [100 * esle[sahip == i].mean() for i in range(len(b))]
    b["cad_hat"] = [pd.Series(hat[(sahip == i) & esle]).mode().iat[0] if ((sahip == i) & esle).any() else ""
                    for i in range(len(b))]
    boru_oran = float(100 * esle.mean())
    # yağmur suyu hattı CAD uzunluğunun boru envanteriyle karşılanan kısmı
    cad_pts = []
    for g in yag.geometry.values:
        for p in shapely.get_parts(g):
            if p.length:
                cad_pts.append(shapely.get_coordinates(shapely.line_interpolate_point(p, np.arange(0, p.length, 1.0))))
    cad_pts = np.vstack(cad_pts)
    bagac = shapely.STRtree(b.geometry.values)
    _, d2 = bagac.query_nearest(shapely.points(cad_pts), return_distance=True, all_matches=False)
    cad_oran = float(100 * (d2 / k <= P.boru_cad_esleme_m).mean())
    hat_kapsama = {}
    for hh in sorted(h for h in set(b["cad_hat"]) if h):
        gg = yag[yag.hat == hh]
        p_ = np.vstack([shapely.get_coordinates(shapely.line_interpolate_point(p, np.arange(0, p.length, 1.0)))
                        for g in gg.geometry.values for p in shapely.get_parts(g) if p.length])
        _, d3 = bagac.query_nearest(shapely.points(p_), return_distance=True, all_matches=False)
        hat_kapsama[hh] = float(100 * (d3 / k <= P.boru_cad_esleme_m).mean())
    hat_kapsama = {h_: v for h_, v in hat_kapsama.items() if v >= 10}   # <%10 kapsama: rastlantısal temas
    hatlar = list(hat_kapsama)
    V.guncelle(bag, "V10", V.KISMEN if boru_oran >= 80 else V.DOGRULANAMADI,
               f"Öznitelikli boru envanterinin ({len(b)} boru, {b['geom_uzunluk_m'].sum()/1000:.2f} km) uzunluğunun "
               f"%{boru_oran:.1f}'i, 'yağmur suyu hattı' sınıfına ≤ {P.boru_cad_esleme_m:g} m içinde örtüşür "
               f"(hat bazında yağmur suyu hattı uzunluğunun envanterle karşılanan payı: "
               f"{', '.join(f'{h} %{v:.0f}' for h, v in hat_kapsama.items()) or '-'}). Bu, ilgili "
               f"hat(lar)daki katman adı sınıflamasını ({', '.join(hatlar)}) doğrular; tüm yağmur suyu hattı sınıfının "
               f"%{cad_oran:.1f}'i envanterle karşılanır, diğer hatlar ve rögar/ızgara sınıfları yalnızca katman adına dayanır. "
               f"Not: envanter konumu CAD'den türetilmiştir (bağımsız konum kanıtı değildir); doğrulama özniteliklere dayanır.",
               boru_cad_eslesme_yuzde=boru_oran, cad_karsilanma_yuzde=cad_oran)
    # topoğrafya ilişkisi
    b["katki_alani_cikis_ha"] = _katki_ha(bag, son)
    S2 = list(bag.veri["senaryolar"])[min(1, len(bag.veri["senaryolar"]) - 1)]
    for ad, S in bag.veri["senaryolar"].items():
        b[f"mesafe_m_{ad}"], b[f"en_yakin_strahler_{ad}"] = _en_yakin(b.geometry.values, S["pencere_gdf"], k)
    iliski = {}
    if "cap_mm" in b:
        r1 = stats.spearmanr(b["cap_mm"], b["katki_alani_cikis_ha"], nan_policy="omit")
        r2 = stats.spearmanr(b["cap_mm"], b[f"en_yakin_strahler_{S2}"], nan_policy="omit")
        iliski = {"rho_cap_katki": float(r1.statistic), "p_cap_katki": float(r1.pvalue),
                  "rho_cap_strahler": float(r2.statistic), "p_cap_strahler": float(r2.pvalue), "strahler_senaryo": S2}
        bag.kk("Boru çapı ↔ topoğrafik katkı alanı (Spearman)", "BİLGİ",
               f"ρ = {r1.statistic:.2f} (p = {r1.pvalue:.1e})", f"çap ↔ Strahler ({S2}) ρ = {r2.statistic:.2f}", "Altyapı")
    for ad_, v in kontrol.items():
        bag.kk(f"Boru envanteri: {ad_}", "BİLGİ", round(float(v), 3), "", "Altyapı")
    cap = None
    if "cap_mm" in b:
        cap = b.groupby("cap_mm").agg(boru=("boru_id", "size"), uzunluk_m=("geom_uzunluk_m", "sum"),
                                      medyan_katki_alani_ha=("katki_alani_cikis_ha", "median"),
                                      medyan_mesafe_m=(f"mesafe_m_{S2}", "median"),
                                      medyan_gomulme_m=("gomulme_derinligi_giris_m", "median") if "gomulme_derinligi_giris_m" in b else ("boru_id", "size")
                                      ).reset_index()
    bag.veri["boru_sonuc"] = b
    bag.veri["boru_ozet"] = {"kontrol": kontrol, "iliski": iliski, "cap": cap, "boru_cad_yuzde": boru_oran,
                             "cad_karsilanma_yuzde": cad_oran, "hat_kapsama": hat_kapsama}
    return bag.veri["boru_ozet"]


# ======================================================================= menfez
def menfez_testi(bag: Baglam) -> None:
    import shapely

    P = bag.parametreler
    alt = bag.veri["altyapi_sonuc"]
    m = alt[alt["sinif"] == "menfez_olasi"]
    yol = (bag.veri.get("osm") or {}).get("yol")
    if not len(m) or yol is None:
        V.guncelle(bag, "V11", V.DOGRULANAMADI, "Menfez öğesi veya OSM yol verisi yok.")
        return
    k = bag.veri["hidro"]["k_ort"]
    a = shapely.union_all(yol[yol["arac_yolu"]].geometry.values)
    d = shapely.distance(m.geometry.values, a) / k
    oran = float(100 * (d <= P.menfez_yol_esigi_m).mean())
    ad = list(bag.veri["senaryolar"])
    akim = float(100 * (m[f"mesafe_m_{ad[0]}"] <= 30).mean())
    V.guncelle(bag, "V11", V.KISMEN if oran >= 50 else V.DOGRULANAMADI,
               f"{len(m)} 'menfez (olası)' öğesinin %{oran:.0f}'i bir OSM araç yoluna ≤ {P.menfez_yol_esigi_m:g} m "
               f"(medyan {np.median(d):.1f} m); %{akim:.0f}'i {ad[0]} akım yoluna ≤ 30 m. Ölçüt (≥ %50) "
               f"{'sağlandı: yol geçişinde konumlanma, menfez yorumuyla tutarlıdır' if oran >= 50 else 'sağlanmadı'}.",
               yol_yakin_yuzde=oran, medyan_yol_mesafesi_m=float(np.median(d)), akim_yakin_yuzde=akim, oge=len(m))
