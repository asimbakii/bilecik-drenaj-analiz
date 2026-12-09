"""Aşama 7 - Senaryo kararlılık analizi.

1. Öğe kararlılığı: her altyapı öğesinin 3 senaryonun kaçında akım yoluna
   ≤ eşik (30 m) mesafede olduğu (0/3 ... 3/3).
2. Mesafe duyarlılığı: senaryolar arası mesafe aralığı (maks - min).
3. Strahler kayması: en kaba ağın (5 ha) hücrelerinde, ince senaryolardaki sıra farkı.
4. Yöntem duyarlılığı: yalnız-doldurma DEM'i ile hibrit (kırma+doldurma) DEM
   arasında akım yolu çakışması (aynı eşik).
5. Ekip senaryosu (senaryo_1) ile karşılaştırma: konumsal örtüşme ve sınıf uyumu.
"""
from __future__ import annotations

import numpy as np

from . import hidroloji as H
from . import yapilandirma as Y
from .dem import _oku
from .kayit import LOG, Baglam


def _ornekle(geoms, aralik):
    import shapely

    pts = []
    for g in geoms:
        for parca in shapely.get_parts(g):
            L = parca.length
            if L == 0:
                continue
            d = np.arange(0, L + 1e-9, aralik)
            pts.append(shapely.get_coordinates(shapely.line_interpolate_point(parca, d)))
    return np.vstack(pts) if pts else np.empty((0, 2))


def calistir(bag: Baglam) -> dict:
    import pandas as pd
    import shapely
    from scipy.spatial import cKDTree

    P = bag.parametreler
    alt = bag.veri["altyapi_sonuc"]
    adlar = list(bag.veri["senaryolar"])
    e = int(P.kararlilik_esigi_m)
    k = bag.veri["hidro"]["k_ort"]
    sonuc = {}

    # 1-2) öğe kararlılığı
    yakin = np.column_stack([alt[f"mesafe_m_{a}"].values <= P.kararlilik_esigi_m for a in adlar])
    alt["yakin_senaryo_sayisi"] = yakin.sum(axis=1)
    alt["kararlilik_sinifi"] = np.select(
        [alt["yakin_senaryo_sayisi"] == len(adlar), alt["yakin_senaryo_sayisi"] == 0],
        [f"Kararlı yakın ({len(adlar)}/{len(adlar)})", f"Kararlı uzak (0/{len(adlar)})"],
        default="Eşiğe duyarlı")
    M = np.column_stack([alt[f"mesafe_m_{a}"].values for a in adlar])
    alt["mesafe_araligi_m"] = M.max(axis=1) - M.min(axis=1)
    alt["mesafe_cv"] = np.where(M.mean(axis=1) > 0, M.std(axis=1) / M.mean(axis=1), 0.0)
    tablo = (alt.groupby(["sinif_adi", "kararlilik_sinifi"]).size().unstack(fill_value=0))
    tablo["toplam"] = tablo.sum(axis=1)
    sonuc["oge_kararlilik"] = tablo.reset_index()
    mes = alt.groupby("sinif_adi").agg(
        medyan_mesafe_araligi_m=("mesafe_araligi_m", "median"),
        p90_mesafe_araligi_m=("mesafe_araligi_m", lambda s: float(np.percentile(s, 90))),
        medyan_cv=("mesafe_cv", "median")).reset_index()
    sonuc["mesafe_duyarliligi"] = mes

    # V13: kararlılık eşiğine duyarlılık (15 / 30 / 60 m)
    from . import varsayimlar as V

    es_satir = []
    for esik in sorted(set(P.yakinlik_esikleri_m[:3]) | {P.kararlilik_esigi_m}):
        y_ = np.column_stack([alt[f"mesafe_m_{a}"].values <= esik for a in adlar]).sum(axis=1)
        es_satir.append({"esik_m": esik, "kararli_yakin_yuzde": float(100 * (y_ == len(adlar)).mean()),
                         "esige_duyarli_yuzde": float(100 * ((y_ > 0) & (y_ < len(adlar))).mean()),
                         "kararli_uzak_yuzde": float(100 * (y_ == 0).mean())})
    sonuc["esik_duyarliligi"] = pd.DataFrame(es_satir)
    V.guncelle(bag, "V13", V.SECIM, "Kararlılık sınıfı payları (kararlı yakın / eşiğe duyarlı / kararlı uzak, tüm öğeler): "
               + "; ".join(f"{r.esik_m:g} m: %{r.kararli_yakin_yuzde:.0f}/%{r.esige_duyarli_yuzde:.0f}/%{r.kararli_uzak_yuzde:.0f}"
                           for r in sonuc["esik_duyarliligi"].itertuples()) + ".",
               **{f"kararli_yakin_{int(r.esik_m)}m": r.kararli_yakin_yuzde for r in sonuc["esik_duyarliligi"].itertuples()})

    # ağ metriklerinin eşiğe duyarlılığı (log-log eğim: L ∝ A_esik^b)
    oz = bag.veri["senaryo_ozet"]
    b_ = np.polyfit(np.log(oz["esik_ha"]), np.log(oz["toplam_uzunluk_km"]), 1)[0]
    sonuc["uzunluk_esik_ussu"] = float(b_)
    bag.kk("Ağ uzunluğunun eşiğe duyarlılığı (L ∝ A^b)", "BİLGİ", round(float(b_), 3),
           "b≈-0,5 tipik (Montgomery & Dietrich 1992 türü ölçeklenme)", "Kararlılık")

    # 3) Strahler kayması (en kaba ağ hücrelerinde)
    S = bag.veri["senaryolar"]
    kaba = S[adlar[-1]]["akarsu"] & bag.veri["hidro"]["alan_mask"].ravel()
    kay = []
    for a in adlar[:-1]:
        fark = S[a]["sira"][kaba].astype(int) - S[adlar[-1]]["sira"][kaba].astype(int)
        deg, say = np.unique(fark, return_counts=True)
        for d_, s_ in zip(deg, say):
            kay.append({"karsilastirma": f"{a} − {adlar[-1]}", "sira_farki": int(d_), "hucre": int(s_),
                        "oran_yuzde": float(100 * s_ / kaba.sum())})
    sonuc["strahler_kaymasi"] = pd.DataFrame(kay)

    # 4) yöntem duyarlılığı: yalnız doldurma
    try:
        sonuc["yontem_duyarliligi"] = _yontem_duyarliligi(bag)
    except Exception as ex:  # pragma: no cover
        bag.uyar(f"Yöntem duyarlılığı hesaplanamadı: {ex}")

    # 5) ekip senaryosu
    try:
        sonuc["ekip"] = _ekip_karsilastirma(bag)
    except Exception as ex:
        bag.uyar(f"Ekip senaryosu karşılaştırılamadı: {ex}")
    bag.veri["kararlilik"] = sonuc
    bag.veri["altyapi_sonuc"] = alt
    for _, r in sonuc["oge_kararlilik"].iterrows():
        LOG.info("  Kararlılık %-28s %s", r["sinif_adi"], {c: int(r[c]) for c in tablo.columns})
    return sonuc


def _yontem_duyarliligi(bag: Baglam):
    import pandas as pd
    import shapely
    from scipy.spatial import cKDTree

    d = bag.veri["dem"]
    h = bag.veri["hidro"]
    z, gec, gt, _ = _oku(d["dolu_yalniz"])
    yon = H.d8_yonleri(z, gec, gt[1], abs(gt[5]))
    alici = H.alici_indeksleri(yon)
    cep = H.topolojik_siralama(alici, gec.ravel())
    acc = H.akis_birikimi(alici, cep, np.where(gec, h["alan"], 0).ravel())
    satir = []
    mask = h["alan_mask"].ravel()
    nc = h["shape"][1]
    for ad, S in bag.veri["senaryolar"].items():
        a1 = S["akarsu"] & mask
        a2 = (acc >= S["esik_m2"]) & gec.ravel() & mask
        ortak = (a1 & a2).sum()
        # 1 hücre toleranslı örtüşme
        def xy(m):
            i, j = np.divmod(np.flatnonzero(m), nc)
            return np.c_[j, i]
        t2 = cKDTree(xy(a2)) if a2.any() else None
        t1 = cKDTree(xy(a1)) if a1.any() else None
        tol1 = float((t2.query(xy(a1))[0] <= 1.5).mean()) if t2 is not None and a1.any() else np.nan
        tol2 = float((t1.query(xy(a2))[0] <= 1.5).mean()) if t1 is not None and a2.any() else np.nan
        satir.append({"senaryo": ad, "hibrit_hucre": int(a1.sum()), "yalniz_doldurma_hucre": int(a2.sum()),
                      "birebir_ortak_hucre": int(ortak), "jaccard": float(ortak / (a1 | a2).sum()),
                      "hibrit_in_doldurmaya_1hucre_ici_yuzde": 100 * tol1,
                      "doldurma_nin_hibrite_1hucre_ici_yuzde": 100 * tol2})
    df = pd.DataFrame(satir)
    for _, r in df.iterrows():
        bag.kk(f"Yöntem duyarlılığı {r['senaryo']} (hibrit vs yalnız doldurma)",
               "UYARI" if r["jaccard"] < 0.8 else "BİLGİ", f"Jaccard {r['jaccard']:.3f}",
               f"hibrit ağın %{r['hibrit_in_doldurmaya_1hucre_ici_yuzde']:.1f}'i doldurma ağına 1 hücre içinde", "Kararlılık")
    return df


def _ekip_karsilastirma(bag: Baglam):
    import pandas as pd
    from osgeo import gdal
    from scipy import stats
    from scipy.spatial import cKDTree

    yol = bag.veri["kopyalar"].get("ekip_senaryo_1")
    if yol is None:
        return None
    ds = gdal.Open(str(yol))
    a = ds.GetRasterBand(1).ReadAsArray()
    gt = ds.GetGeoTransform()
    nd = ds.GetRasterBand(1).GetNoDataValue()
    m = (a != nd) & (a > 0) & (a < 255)
    ii, jj = np.nonzero(m)
    xy = np.c_[gt[0] + (jj + 0.5) * gt[1], gt[3] + (ii + 0.5) * gt[5]]
    sinif = a[m].astype(int)
    k = bag.veri["hidro"]["k_ort"]
    calisma = bag.veri["calisma_alani"].geometry.iloc[0]
    import shapely

    ic = shapely.contains_xy(calisma, xy[:, 0], xy[:, 1])
    xy, sinif = xy[ic], sinif[ic]
    agac_ekip = cKDTree(xy)
    hucre = abs(gt[1])
    satir = []
    capraz = []
    for ad, S in bag.veri["senaryolar"].items():
        g = S["gdf"]
        pts = []
        sira_pts = []
        for geom, u in zip(g.geometry.values, g["strahler"].values):
            p = _ornekle([geom], 10.0)
            pts.append(p)
            sira_pts.append(np.full(len(p), u))
        pts = np.vstack(pts)
        sira_pts = np.concatenate(sira_pts)
        agac_biz = cKDTree(pts)
        d1, _ = agac_ekip.query(pts)            # bizim ağ -> ekip hücreleri
        d2, j2 = agac_biz.query(xy)             # ekip hücreleri -> bizim ağ
        d1, d2 = d1 / k, d2 / k
        esle = d2 <= 30
        rho = stats.spearmanr(sinif[esle], sira_pts[j2[esle]]).statistic if esle.sum() > 10 else np.nan
        satir.append({"senaryo": ad, "ekip_hucre_sayisi": int(len(xy)),
                      "ekip_ag_uzunlugu_yaklasik_km": float(len(xy) * hucre / 1e3),
                      "model_ag_uzunlugu_km": float(g["uzunluk_m"].sum() / 1e3),
                      "ekip_hucrelerinin_30m_ici_yuzde": float(100 * esle.mean()),
                      "model_aginin_30m_ici_yuzde": float(100 * (d1 <= 30).mean()),
                      "ekip_medyan_mesafe_m": float(np.median(d2)),
                      "sinif_sira_spearman_rho": float(rho) if rho == rho else None})
        if esle.any():
            ct = pd.crosstab(pd.Series(sinif[esle], name="ekip_sinifi"),
                             pd.Series(sira_pts[j2[esle]], name="model_strahler"))
            ct = ct.stack().reset_index(name="hucre")
            ct.insert(0, "senaryo", ad)
            capraz.append(ct)
    df = pd.DataFrame(satir)
    for _, r in df.iterrows():
        bag.kk(f"Ekip senaryosu örtüşmesi ({r['senaryo']})", "BİLGİ",
               f"ekip hücrelerinin %{r['ekip_hucrelerinin_30m_ici_yuzde']:.1f}'i modele ≤30 m",
               f"model ağının %{r['model_aginin_30m_ici_yuzde']:.1f}'i ekibe ≤30 m; ρ={r['sinif_sira_spearman_rho']}", "Kararlılık")
    siniflar = sorted(set(sinif.tolist()))
    ardisik = siniflar == list(range(1, max(siniflar) + 1))
    from . import varsayimlar as V

    benzersiz = bag.veri.get("envanter", {}).get("ekip_senaryo_benzersiz_sayisi", len(Y.EKIP_SENARYOLARI))
    V.guncelle(bag, "V12", V.REDDEDILDI if benzersiz < len(Y.EKIP_SENARYOLARI) else (V.DOGRULANDI if ardisik else V.KISMEN),
               f"{len(Y.EKIP_SENARYOLARI)} ekip senaryosu dosyasının SHA-256 ile {benzersiz}'i benzersiz içerikte; sınıf değerleri "
               f"{siniflar} ({'ardışık' if ardisik else 'ardışık değil — Strahler sırası olduğu doğrulanamıyor'}). "
               f"Karşılaştırma yalnızca konumsal örtüşme olarak raporlanır; sınıf–sıra korelasyonu betimleyicidir.",
               benzersiz=benzersiz, sinif_sayisi=len(siniflar), ardisik=ardisik)
    bag.kk("Ekip senaryosu sınıf yapısı", "BİLGİ" if ardisik else "UYARI", siniflar,
           "ardışık değil: Strahler sırası olduğu doğrulanamıyor, sınıf anlamı ekipten teyit edilmeli" if not ardisik else "", "Veri")
    return {"ozet": df, "capraz": pd.concat(capraz, ignore_index=True) if capraz else None,
            "siniflar": siniflar, "noktalar": (xy, sinif)}
