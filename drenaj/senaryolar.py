"""Aşama 4-5 - Drenaj senaryoları (0,5 / 2,5 / 5 ha) ve Strahler sınıflandırması.

Eşikler HÜCRE SAYISI ile değil, her hücrenin gerçek (elipsoidal) alanıyla
biriktirilmiş katkı alanı (m²) ile uygulanır.
"""
from __future__ import annotations

import numpy as np

from . import hidroloji as H
from . import yapilandirma as Y
from .dem import _oku, _poligon_maskesi, raster_yaz
from .kayit import LOG, Baglam


def _senaryo_adi(ha: float) -> str:
    return f"S{ha:g}ha".replace(".", "_")


def calistir(bag: Baglam) -> dict:
    import geopandas as gpd
    import pandas as pd
    from shapely.geometry import LineString

    P = bag.parametreler
    d = bag.veri["dem"]
    R = Y.KLASORLER["raster"]
    z, gec, gt, wkt = _oku(d["dolu"])
    z0, _, _, _ = _oku(d["alan"])
    nr, nc = z.shape
    dx, dy = gt[1], abs(gt[5])

    yon = H.d8_yonleri(z, gec, dx, dy)
    alici = H.alici_indeksleri(yon)
    cep = H.topolojik_siralama(alici, gec.ravel())
    sirali = int(sum(c.size for c in cep))
    bag.kk("Topolojik sıralama (döngü yok)", "GEÇTİ" if sirali == int(gec.sum()) else "KALDI",
           f"{sirali}/{int(gec.sum())}", "tüm geçerli hücreler sıralandı", "Hidroloji")
    bag.islem("D8 akış yönü (O'Callaghan & Mark 1984)", uygulama="drenaj.hidroloji.d8_yonleri",
              kosegen_mesafe="sqrt(dx²+dy²)")

    # kenar / NoData komşusu
    gp = np.pad(gec, 1, constant_values=False)
    kenar = np.zeros_like(gec)
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            kenar |= ~gp[1 + di:1 + di + nr, 1 + dj:1 + dj + nc]
    kenar &= gec
    ic_cukur = int(((alici.reshape(z.shape) < 0) & gec & ~kenar).sum())
    bag.kk("İç çukur (çıkışsız hücre)", "GEÇTİ" if ic_cukur == 0 else "UYARI", ic_cukur,
           "koşullandırılmış DEM'de kenar dışı çıkışsız hücre", "Hidroloji")

    # QGIS Wang&Liu akış yönleriyle uyum
    try:
        qy, qg, _, _ = _oku(d["qgis_yon"])
        ortak = gec & qg & (yon >= 0)
        uyum = float((qy[ortak].astype(int) == yon[ortak]).mean())
        bag.kk("D8 ↔ QGIS Wang&Liu akış yönü uyumu", "GEÇTİ" if uyum > 0.9 else "UYARI",
               f"%{uyum*100:.2f}", "bağımsız iki uygulamanın hücre bazında aynı yönü seçme oranı", "Hidroloji")
    except Exception as e:  # pragma: no cover
        bag.uyar(f"QGIS akış yönü karşılaştırılamadı: {e}")

    # gerçek hücre alanı ve akış birikimi
    alan = H.hucre_alani_gercek(gt, z.shape, int(Y.ANALIZ_CRS.split(":")[1]))
    agirlik = np.where(gec, alan, 0.0).ravel()
    acc = H.akis_birikimi(alici, cep, agirlik)
    cikis = (alici < 0) & gec.ravel()
    denge = abs(acc[cikis].sum() - agirlik.sum()) / agirlik.sum()
    bag.kk("Akış birikimi kütle dengesi", "GEÇTİ" if denge < 1e-9 else "KALDI", f"{denge:.2e}",
           "Σ(çıkış birikimi) = Σ(geçerli hücre alanı)", "Hidroloji")
    bag.islem("Akış birikimi (gerçek hücre alanı ağırlıklı)", uygulama="drenaj.hidroloji.akis_birikimi",
              hucre_alani="pyproj areal_scale ile elipsoidal", ortalama_hucre_m2=float(alan[gec].mean()))
    kenar_etki = H.mansaba_yay_or(alici, cep, kenar.ravel())

    calisma = bag.veri["calisma_alani"].geometry.iloc[0]
    alan_mask = _poligon_maskesi(calisma, gt, z.shape, wkt)
    b = calisma.bounds
    T = P.pencere_tamponu_m
    jj0, jj1 = int((b[0] - T - gt[0]) // dx), int((b[2] + T - gt[0]) // dx) + 1
    ii0, ii1 = int((gt[3] - (b[3] + T)) // dy), int((gt[3] - (b[1] - T)) // dy) + 1
    pencere = np.zeros(z.shape, bool)
    pencere[max(ii0, 0):ii1, max(jj0, 0):jj1] = True

    # kırma ve dolgu hücreleri (segment niteliği için)
    kazi = (z < z0 - 0.01) & gec
    dolgu = (z > z0 + 0.5) & gec

    ort_hucre = float(alan[gec].mean())
    k_ort = float(np.sqrt((dx * dy) / ort_hucre))
    # rasterler
    raster_yaz(R / "akis_birikimi_ha.tif", np.where(gec, acc.reshape(z.shape) / 1e4, -1).astype(np.float32), gt, wkt, -1)
    raster_yaz(R / "akis_yonu_d8.tif", yon.astype(np.int16), gt, wkt, -1)
    raster_yaz(R / "dem_kosullu.tif", np.where(gec, z, -9999).astype(np.float32), gt, wkt, -9999)
    raster_yaz(R / "dem_degisim_m.tif", np.where(gec, z - z0, -9999).astype(np.float32), gt, wkt, -9999)
    raster_yaz(R / "hucre_alani_m2.tif", np.where(gec, alan, -1).astype(np.float32), gt, wkt, -1)

    from . import ek_veri as E

    N = E.jeoit_izgarasi(gt, z.shape, wkt)   # EGM2008; yoksa kotlar elipsoidal raporlanır
    Nf = N.ravel() if N is not None else None
    senaryolar = {}
    ozet_satir = []
    sira_satir = []
    for ha in P.esikler_ha:
        ad = _senaryo_adi(ha)
        esik = ha * 1e4
        akarsu = (acc >= esik) & gec.ravel()
        sira = H.strahler(alici, cep, akarsu)
        raster_yaz(R / f"strahler_{ad}.tif", sira.reshape(z.shape).astype(np.int16), gt, wkt, 0)
        # Strahler akarsu başlangıçları (Horton sayımları için)
        s = np.flatnonzero(akarsu)
        r = alici[s]
        m = r >= 0
        dmax = np.zeros(alici.size, np.int16)
        np.maximum.at(dmax, r[m], sira[s][m])
        bas = s[sira[s] > dmax[s]]
        bas_alan = bas[alan_mask.ravel()[bas]]
        N = {int(u): int((sira[bas_alan] == u).sum()) for u in np.unique(sira[bas_alan])}
        bag_ = H.akarsu_baglantilari(alici, akarsu, sira, pencere)
        kay = []
        for k, L in enumerate(bag_):
            hc = np.asarray(L["hucreler"])
            ii, jj = np.divmod(hc, nc)
            xy = np.c_[gt[0] + (jj + 0.5) * dx, gt[3] - (ii + 0.5) * dy]
            geom = LineString(xy)
            alt = hc[-2] if len(hc) >= 2 else hc[0]
            uz_grid = geom.length
            k_yerel = float(np.sqrt((dx * dy) / alan.ravel()[hc[0]]))
            uz = uz_grid / k_yerel
            kot_bas, kot_son = float(z.ravel()[hc[0]]), float(z.ravel()[hc[-1]])
            kay.append({
                "segment_id": f"{ad}-{k+1:06d}", "senaryo": ad, "esik_ha": ha, "strahler": L["sira"],
                "kaynak_segment": L["kaynak"], "uzunluk_m": uz, "memba_alani_ha": float(acc[alt] / 1e4),
                "kot_bas_elipsoidal_m": kot_bas, "kot_son_elipsoidal_m": kot_son,
                "kot_bas_m": kot_bas - float(Nf[hc[0]]) if Nf is not None else np.nan,
                "kot_son_m": kot_son - float(Nf[hc[-1]]) if Nf is not None else np.nan,
                "egim_yuzde": float((kot_bas - kot_son) / uz * 100) if uz > 0 else 0.0,
                "kenar_etkisi": bool(kenar_etki[alt]),
                "kirma_uzerinde": bool(kazi.ravel()[hc].any()),
                "dolgu_orani": float(dolgu.ravel()[hc].mean()),
                "geometry": geom})
        g = gpd.GeoDataFrame(kay, geometry="geometry", crs=Y.ANALIZ_CRS)
        kirpik = gpd.clip(g, calisma)
        kirpik = kirpik[kirpik.geom_type.isin(["LineString", "MultiLineString"])].copy()
        kirpik["uzunluk_m"] = kirpik.length / k_ort
        senaryolar[ad] = {"esik_ha": ha, "esik_m2": esik, "esik_hucre_esdeger": esik / ort_hucre,
                          "sira": sira, "akarsu": akarsu, "pencere_gdf": g, "gdf": kirpik, "N_horton": N}
        A = calisma.area / (k_ort ** 2) / 1e6
        Lkm = kirpik["uzunluk_m"].sum() / 1e3
        ozet_satir.append({
            "senaryo": ad, "esik_ha": ha, "esik_m2": esik, "esik_hucre_esdeger": round(esik / ort_hucre, 3),
            "ortalama_hucre_alani_m2": round(ort_hucre, 3), "segment_sayisi": len(kirpik),
            "toplam_uzunluk_km": round(Lkm, 3), "drenaj_yogunlugu_km_km2": round(Lkm / A, 3),
            "maks_strahler": int(kirpik["strahler"].max()) if len(kirpik) else 0,
            "akarsu_hucresi_alan_ici": int((akarsu & alan_mask.ravel()).sum()),
            "kenar_etkili_uzunluk_km": round(kirpik.loc[kirpik["kenar_etkisi"], "uzunluk_m"].sum() / 1e3, 3),
            "kirma_uzerinde_uzunluk_km": round(kirpik.loc[kirpik["kirma_uzerinde"], "uzunluk_m"].sum() / 1e3, 3),
            "calisma_alani_km2": round(A, 4)})
        for u, grp in kirpik.groupby("strahler"):
            sira_satir.append({"senaryo": ad, "esik_ha": ha, "strahler": int(u),
                               "akarsu_sayisi_horton": N.get(int(u), 0), "segment_sayisi": len(grp),
                               "uzunluk_km": round(grp["uzunluk_m"].sum() / 1e3, 3),
                               "ortalama_segment_m": round(grp["uzunluk_m"].mean(), 1)})
        LOG.info("Senaryo %-8s eşik %.1f ha (= %.2f hücre): %d segment, %.1f km, maks Strahler %d",
                 ad, ha, esik / ort_hucre, len(kirpik), Lkm, ozet_satir[-1]["maks_strahler"])
        bag.islem("Strahler sıralaması (Strahler 1957)", senaryo=ad, esik_m2=esik)

    ozet = pd.DataFrame(ozet_satir)
    from . import varsayimlar as V

    V.guncelle(bag, "V09", V.KISMEN,
               f"Katkı alanı DEM NoData'sına veya analiz alanı kenarına değen akarsu uzunluğu (çalışma alanı): "
               + "; ".join(f"{r.senaryo} {r.kenar_etkili_uzunluk_km:.2f} km / {r.toplam_uzunluk_km:.1f} km" for r in ozet.itertuples())
               + ". Bu segmentler 'kenar_etkisi' alanıyla işaretlidir; Strahler sırası ve katkı alanı alt sınırdır.",
               **{f"kenar_km_{r.senaryo}": r.kenar_etkili_uzunluk_km for r in ozet.itertuples()})
    sira_df = pd.DataFrame(sira_satir)
    # çatallanma oranları
    rb = []
    for ad, grp in sira_df.groupby("senaryo"):
        grp = grp.sort_values("strahler")
        n = grp.set_index("strahler")["akarsu_sayisi_horton"]
        for u in n.index:
            if u + 1 in n.index and n[u + 1] > 0:
                rb.append({"senaryo": ad, "strahler": int(u), "Rb": round(n[u] / n[u + 1], 3)})
    rb_df = pd.DataFrame(rb)
    # iç içelik kontrolü
    adlar = list(senaryolar)
    for a, b_ in zip(adlar[:-1], adlar[1:]):
        ic = bool(np.all(senaryolar[a]["akarsu"][senaryolar[b_]["akarsu"]]))
        bag.kk(f"Ağların iç içeliği {b_} ⊂ {a}", "GEÇTİ" if ic else "KALDI", ic, "", "Hidroloji")
    bag.veri["hidro"] = {"alici": alici, "cep": cep, "acc": acc, "gec": gec, "gt": gt, "wkt": wkt, "shape": z.shape,
                         "alan": alan, "kenar_etki": kenar_etki, "alan_mask": alan_mask, "pencere": pencere,
                         "z": z, "k_ort": k_ort, "ort_hucre_m2": ort_hucre, "yon": yon}
    bag.veri["senaryolar"] = senaryolar
    bag.veri["senaryo_ozet"] = ozet
    bag.veri["strahler_ozet"] = sira_df
    bag.veri["catallanma"] = rb_df
    return senaryolar
