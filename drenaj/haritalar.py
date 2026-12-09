"""Aşama 9b - 300 DPI, lejantlı, ölçekli akademik haritalar (PNG + PDF) ve grafikler."""
from __future__ import annotations

import numpy as np

from . import yapilandirma as Y
from .kayit import LOG, Baglam

_LEJ = dict(loc="upper center", bbox_to_anchor=(0.5, -0.07), ncol=3, fontsize=6.5, frameon=False)
# Doğrulanmış palet (dataviz referans paleti; validate_palette.js ile denetlendi)
SENARYO_RENK = ["#257de0", "#f47230", "#00b894"]
MAVI_RAMPA = ["#84b9f3", "#6aabf1", "#519ced", "#338ced", "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"]
KARARLILIK_RENK = {"yakın": "#257de0", "duyarlı": "#f2a600", "uzak": "#6a4ce2"}
KARSILANMA_RENK = {"≤30 m: altyapıya yakın": "#00b894", "30-100 m: kısmen": "#f2a600", ">100 m: altyapıdan uzak": "#ee7fac"}
METIN = "#191919"
IKINCIL = "#666666"
KAYNAK_NOTU = ("Veri: DEM 30 m (EPSG:32635), CAD çizimleri (TUREF/TM30, V01 testiyle doğrulandı), Netcad bina, "
               "© OpenStreetMap katkıcıları (ODbL). Projeksiyon: WGS 84 / UTM 35N. Bilecik Drenaj Analiz Motoru v2")


def _mpl():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.edgecolor": IKINCIL,
                         "axes.labelcolor": IKINCIL, "xtick.color": IKINCIL, "ytick.color": IKINCIL,
                         "pdf.fonttype": 42, "savefig.dpi": 300})
    return plt


def _golge(bag, kapsam):
    from osgeo import gdal

    d = bag.veri["dem"]
    ds = gdal.Open(str(d["golgeli"]))
    gt = ds.GetGeoTransform()
    x0, y0, x1, y1 = kapsam
    j0 = max(0, int((x0 - gt[0]) / gt[1]))
    j1 = min(ds.RasterXSize, int(np.ceil((x1 - gt[0]) / gt[1])))
    i0 = max(0, int((gt[3] - y1) / abs(gt[5])))
    i1 = min(ds.RasterYSize, int(np.ceil((gt[3] - y0) / abs(gt[5]))))
    a = ds.GetRasterBand(1).ReadAsArray(j0, i0, j1 - j0, i1 - i0).astype(float)
    a[a == 0] = np.nan
    ext = (gt[0] + j0 * gt[1], gt[0] + j1 * gt[1], gt[3] - i1 * abs(gt[5]), gt[3] - i0 * abs(gt[5]))
    return a, ext


def _olcek_cubugu(ax, kapsam):
    x0, y0, x1, y1 = kapsam
    gen = x1 - x0
    hedef = gen / 5
    adaylar = [50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000]
    L = min(adaylar, key=lambda a: abs(a - hedef))
    bx, by = x0 + gen * 0.04, y0 + (y1 - y0) * 0.045
    h = (y1 - y0) * 0.008
    for k in range(4):
        ax.add_patch(__import__("matplotlib.patches", fromlist=["Rectangle"]).Rectangle(
            (bx + k * L / 4, by), L / 4, h, facecolor=METIN if k % 2 == 0 else "white", edgecolor=METIN, lw=0.6, zorder=20))
    etiket = (lambda v: f"{v/1000:g} km") if L >= 1000 else (lambda v: f"{v:g} m")
    for v in (0, L / 2, L):
        ax.text(bx + v, by + h * 1.8, etiket(v) if v else "0", ha="center", va="bottom", fontsize=6.5, color=METIN, zorder=20)


def _kuzey_oku(ax, kapsam):
    x0, y0, x1, y1 = kapsam
    x, y = x1 - (x1 - x0) * 0.05, y1 - (y1 - y0) * 0.11
    ax.annotate("K", xy=(x, y + (y1 - y0) * 0.06), xytext=(x, y), ha="center", va="top", fontsize=10, fontweight="bold",
                color=METIN, arrowprops=dict(arrowstyle="-|>", color=METIN, lw=1.2), zorder=20)


def _cerceve(ax, kapsam, baslik, alt_baslik=None):
    x0, y0, x1, y1 = kapsam
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.ticklabel_format(useOffset=False, style="plain")
    from matplotlib.ticker import FuncFormatter, MaxNLocator

    ax.xaxis.set_major_locator(MaxNLocator(5))
    ax.yaxis.set_major_locator(MaxNLocator(5))
    ond = 0 if (x1 - x0) > 8000 else (1 if (x1 - x0) > 800 else 2)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v/1000:.{ond}f}"))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v/1000:.{ond}f}"))
    ax.set_xlabel("Doğu (km, UTM 35N)", fontsize=7, labelpad=1)
    ax.set_ylabel("Kuzey (km, UTM 35N)", fontsize=7)
    ax.tick_params(labelsize=6.5)
    ax.grid(color="#bbbbbb", lw=0.3, alpha=0.6)
    import textwrap

    baslik = "\n".join(textwrap.wrap(baslik, 60))
    if alt_baslik:
        alt_baslik = "\n".join(textwrap.wrap(alt_baslik, 95))
    ax.set_title(baslik, fontsize=11, color=METIN, loc="left", fontweight="bold", pad=(8 + 11 * (alt_baslik.count("\n") + 1)) if alt_baslik else 6)
    if alt_baslik:
        ax.text(0, 1.01, alt_baslik, transform=ax.transAxes, fontsize=7.5, color=IKINCIL, va="bottom")
    _olcek_cubugu(ax, kapsam)
    _kuzey_oku(ax, kapsam)


def _kaydet(fig, ad, bag) -> list:
    yollar = []
    ax0 = fig.axes[0]
    ax0.text(0.995, 0.005, KAYNAK_NOTU, transform=ax0.transAxes, fontsize=4.8, color=IKINCIL, ha="right", va="bottom",
             zorder=30, bbox=dict(facecolor="white", alpha=0.75, edgecolor="none", pad=1.5))
    for uz in ("png", "pdf"):
        p = Y.KLASORLER["harita"] / f"{ad}.{uz}"
        fig.savefig(p, dpi=bag.parametreler.harita_dpi, bbox_inches="tight")
        yollar.append(p)
    __import__("matplotlib.pyplot").pyplot.close(fig)
    return yollar


def _genislet(b, oran=0.04, kare=False):
    x0, y0, x1, y1 = b
    dx, dy = (x1 - x0) * oran, (y1 - y0) * oran
    return (x0 - dx, y0 - dy, x1 + dx, y1 + dy)


def _strahler_ciz(ax, g, maks=8, alfa=1.0, etiket=True, zorder=5):
    if g is None or not len(g):
        return []
    from matplotlib.lines import Line2D

    tut = []
    uyum = max(maks, int(g["strahler"].max()))
    for u in sorted(g["strahler"].unique()):
        renk = MAVI_RAMPA[min(int(round((u - 1) / max(uyum - 1, 1) * (len(MAVI_RAMPA) - 1))), len(MAVI_RAMPA) - 1)]
        gg = g[g["strahler"] == u]
        gg.plot(ax=ax, color=renk, linewidth=0.35 + 0.35 * u, alpha=alfa, zorder=zorder + u * 0.01)
        if etiket:
            tut.append(Line2D([0], [0], color=renk, lw=0.35 + 0.35 * u, label=f"Strahler {u}"))
    return tut


def haritalar(bag: Baglam) -> list:
    plt = _mpl()
    import geopandas as gpd
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    yollar = []
    alan = bag.veri["calisma_alani"]
    kapsama = bag.veri["kapsama"]
    sen = bag.veri["senaryolar"]
    adlar = list(sen)
    d = bag.veri["dem"]
    ak = _genislet(alan.total_bounds, 0.05)

    # 1) çalışma alanı ve analiz alanı
    fig, ax = plt.subplots(figsize=(8.3, 9.5))
    dk = d["alan_kapsam"]
    a, ext = _golge(bag, dk)
    ax.imshow(a, cmap="gray", extent=ext, vmin=0, vmax=255, alpha=0.9, zorder=1)
    from osgeo import gdal

    zz = gdal.Open(str(d["alan"])).ReadAsArray().astype(float)
    zz[(zz < -1000) | (zz > 1e10)] = np.nan
    im = ax.imshow(zz, cmap="terrain", extent=(dk[0], dk[2], dk[1], dk[3]), alpha=0.45, zorder=2, vmin=100, vmax=1300)
    nod = np.isnan(zz)
    if nod.any():
        ax.imshow(np.where(nod, 1, np.nan), cmap="Greys", vmin=0, vmax=2, extent=(dk[0], dk[2], dk[1], dk[3]), alpha=0.5, zorder=3)
    alan.boundary.plot(ax=ax, color="#d0021b", lw=1.4, zorder=8)
    kapsama.boundary.plot(ax=ax, color="#6a4ce2", lw=1.0, zorder=8)
    kir = d.get("kirma_katmani")
    if kir is not None and len(kir):
        kir.plot(ax=ax, color="#ec4647", lw=1.4, zorder=9)
    sen[adlar[-1]]["pencere_gdf"].plot(ax=ax, color="#0e3d7e", lw=0.5, zorder=7)
    cb = fig.colorbar(im, ax=ax, shrink=0.45, pad=0.02)
    cb.set_label("Yükseklik (m, DEM; olası elipsoit tabanlı)", fontsize=7)
    cb.ax.tick_params(labelsize=6)
    tut = [Line2D([0], [0], color="#d0021b", lw=1.4, label="Çalışma alanı (SNR plan sınırı)"),
           Line2D([0], [0], color="#6a4ce2", lw=1.0, label="Altyapı veri kapsama alanı"),
           Line2D([0], [0], color="#0e3d7e", lw=0.8, label=f"Akım yolları ({adlar[-1].replace('_', ',')}, pencere)"),
           Line2D([0], [0], color="#ec4647", lw=2.2, label="DEM kırma yolları (Lindsay 2016)"),
           Patch(facecolor="#bdbdbd", label="DEM NoData (eksik pafta)")]
    ax.legend(**_LEJ, handles=tut)
    _cerceve(ax, (dk[0], dk[1], dk[2], dk[3]), "Şekil 1. Analiz alanı, katkı havzası ve veri kapsamı",
             f"Analiz alanı {d['alan_boyut'][0]}×{d['alan_boyut'][1]} hücre (30 m); çalışma alanını besleyen katkı alanı ≈{d['katki_alani_km2_90m']:.0f} km²")
    yollar += _kaydet(fig, "01_analiz_alani_ve_veri_kapsami", bag)

    # 2-4) senaryolar
    for n, ad in enumerate(adlar):
        S = sen[ad]
        fig, ax = plt.subplots(figsize=(7.5, 9.5))
        a, ext = _golge(bag, ak)
        ax.imshow(a, cmap="gray", extent=ext, vmin=0, vmax=255, alpha=0.55, zorder=1)
        tut = _strahler_ciz(ax, S["gdf"], maks=int(max(s["gdf"]["strahler"].max() for s in sen.values())))
        alan.boundary.plot(ax=ax, color="#d0021b", lw=1.2, zorder=8)
        kp = S["gdf"][S["gdf"]["kenar_etkisi"]]
        if len(kp):
            kp.plot(ax=ax, color="#ec4647", lw=0.8, linestyle=(0, (2, 1.5)), zorder=9)
            tut.append(Line2D([0], [0], color="#ec4647", lw=0.8, ls="--", label="Kenar/NoData etkili (kesik katkı alanı)"))
        tut.append(Line2D([0], [0], color="#d0021b", lw=1.2, label="Çalışma alanı"))
        ax.legend(**_LEJ, handles=tut, title="Strahler sırası", title_fontsize=7)
        oz = bag.veri["senaryo_ozet"].iloc[n]
        _cerceve(ax, ak, f"Şekil {2+n}. Drenaj senaryosu {S['esik_ha']:g} ha — Strahler sınıflaması",
                 f"Eşik {S['esik_m2']:.0f} m² = {S['esik_hucre_esdeger']:.2f} gerçek hücre; toplam {oz['toplam_uzunluk_km']:.1f} km; "
                 f"yoğunluk {oz['drenaj_yogunlugu_km_km2']:.2f} km/km²")
        yollar += _kaydet(fig, f"0{2+n}_senaryo_{ad}_strahler", bag)

    # 5) küçük çoklu karşılaştırma
    fig, axs = plt.subplots(1, 3, figsize=(15, 7.2))
    a, ext = _golge(bag, ak)
    for ax, ad in zip(axs, adlar):
        ax.imshow(a, cmap="gray", extent=ext, vmin=0, vmax=255, alpha=0.5)
        _strahler_ciz(ax, sen[ad]["gdf"], maks=8, etiket=False)
        alan.boundary.plot(ax=ax, color="#d0021b", lw=1)
        _cerceve(ax, ak, f"{sen[ad]['esik_ha']:g} ha", None)
    fig.suptitle("Şekil 5. Senaryoların karşılaştırılması (aynı ölçek; çizgi kalınlığı/koyuluğu = Strahler sırası)",
                 x=0.01, ha="left", fontsize=11, fontweight="bold")
    yollar += _kaydet(fig, "05_senaryo_karsilastirma", bag)

    # 6) altyapı ile karşılaştırma
    alt = bag.veri["altyapi_sonuc"]
    kb = _genislet(kapsama.total_bounds, 0.06)
    orta = adlar[1] if len(adlar) > 1 else adlar[0]
    fig, ax = plt.subplots(figsize=(9, 10.5))
    a, ext = _golge(bag, kb)
    ax.imshow(a, cmap="gray", extent=ext, vmin=0, vmax=255, alpha=0.5, zorder=1)
    tut = _strahler_ciz(ax, sen[orta]["pencere_gdf"].cx[kb[0]:kb[2], kb[1]:kb[3]], maks=8, alfa=0.75)
    stil = {"yagmursuyu_hatti": dict(color="#191919", lw=0.9), "kanalizasyon": dict(color="#8c564b", lw=1.6),
            "menfez_olasi": dict(color="#6a4ce2", lw=1.6)}
    for s, st in stil.items():
        g = alt[alt.sinif == s]
        if len(g):
            g.plot(ax=ax, zorder=10, **st)
            tut.append(Line2D([0], [0], label=Y.SINIF_ADLARI[s], **st))
    for s, (renk, mk) in {"rogar": ("#ec4647", "o"), "izgara": ("#f2a600", "s")}.items():
        g = alt[alt.sinif == s]
        g.plot(ax=ax, color=renk, markersize=7, marker=mk, edgecolor="white", linewidth=0.3, zorder=11)
        tut.append(Line2D([0], [0], color=renk, marker=mk, lw=0, markersize=4, label=Y.SINIF_ADLARI[s]))
    kes = bag.veri["kesisimler"]
    kk = kes[kes.senaryo == orta] if len(kes) else kes
    if len(kk):
        kk.plot(ax=ax, marker="x", color="#0b0b0b", markersize=14, linewidth=0.8, zorder=12)
        tut.append(Line2D([0], [0], color="#0b0b0b", marker="x", lw=0, label="Akım yolu × hat kesişimi"))
    kapsama.boundary.plot(ax=ax, color="#6a4ce2", lw=0.8, ls="--", zorder=6)
    ax.legend(**_LEJ, handles=tut)
    _cerceve(ax, kb, f"Şekil 6. Akım yolları ({sen[orta]['esik_ha']:g} ha) ile CAD altyapısının karşılaştırılması",
             "CAD CRS'i TUREF/TM30 (V01 hipotez testiyle doğrulandı, artık kayma ≤ 3 m); 30 m DEM kaynaklı ±15-30 m belirsizlik")
    yollar += _kaydet(fig, "06_altyapi_akim_yolu_karsilastirmasi", bag)

    # 7) kararlılık
    fig, ax = plt.subplots(figsize=(9, 10.5))
    ax.imshow(a, cmap="gray", extent=ext, vmin=0, vmax=255, alpha=0.5, zorder=1)
    for ad, renk in zip(adlar, SENARYO_RENK):
        sen[ad]["pencere_gdf"].cx[kb[0]:kb[2], kb[1]:kb[3]].plot(ax=ax, color=renk, lw=0.5, alpha=0.6, zorder=3)
    tut = [Line2D([0], [0], color=r, lw=1, label=f"Akım yolu {sen[a_]['esik_ha']:g} ha") for a_, r in zip(adlar, SENARYO_RENK)]
    for anahtar, renk in KARARLILIK_RENK.items():
        g = alt[alt["kararlilik_sinifi"].str.lower().str.contains(anahtar)]
        if not len(g):
            continue
        ad_ = g["kararlilik_sinifi"].iloc[0]
        ci = g[g.sinif.isin(Y.CIZGI_SINIFLARI)]
        no = g[g.sinif.isin(Y.NOKTA_SINIFLARI)]
        if len(ci):
            ci.plot(ax=ax, color=renk, lw=1.5, zorder=10)
        if len(no):
            no.plot(ax=ax, color=renk, markersize=8, edgecolor="white", linewidth=0.3, zorder=11)
        tut.append(Line2D([0], [0], color=renk, lw=1.5, marker="o", markersize=4, label=f"Altyapı: {ad_} (n={len(g)})"))
    ax.legend(**_LEJ, handles=tut)
    _cerceve(ax, kb, "Şekil 7. Senaryo kararlılığı: altyapı öğelerinin akım yoluna yakınlığı",
             f"Yakın = akım yoluna ≤{bag.parametreler.kararlilik_esigi_m:g} m; sınıf = yakın olduğu senaryo sayısı (3 senaryo)")
    yollar += _kaydet(fig, "07_senaryo_kararliligi", bag)

    # 8) karşılanma
    ka = bag.veri.get("akim_altyapi", {})
    if ka:
        ince = adlar[0]
        fig, ax = plt.subplots(figsize=(9, 10.5))
        ax.imshow(a, cmap="gray", extent=ext, vmin=0, vmax=255, alpha=0.5, zorder=1)
        g = ka[ince]
        tut = []
        for kar, renk in KARSILANMA_RENK.items():
            gg = g[g["karsilanma"] == kar]
            if len(gg):
                gg.plot(ax=ax, color=renk, lw=0.6 + 0.3 * gg["strahler"].clip(upper=6), zorder=5)
                tut.append(Line2D([0], [0], color=renk, lw=2,
                                  label=f"{kar} ({gg['uzunluk_m'].sum()/1000:.2f} km)"))
        alt[alt.sinif == "yagmursuyu_hatti"].plot(ax=ax, color="#191919", lw=0.6, zorder=6)
        tut.append(Line2D([0], [0], color="#191919", lw=0.8, label="Yağmur suyu hattı (CAD)"))
        kapsama.boundary.plot(ax=ax, color="#6a4ce2", lw=0.8, ls="--", zorder=6)
        tut.append(Line2D([0], [0], color="#6a4ce2", lw=0.8, ls="--", label="Kapsama alanı"))
        ax.legend(**_LEJ, handles=tut)
        _cerceve(ax, kb, f"Şekil 8. Akım yollarının yağmur suyu altyapısına mesafesi ({sen[ince]['esik_ha']:g} ha)",
                 "Yalnızca altyapı verisinin bulunduğu kapsama alanında; 'uzak' akım yolları saha doğrulaması için adaydır")
        yollar += _kaydet(fig, "08_akim_yolu_altyapi_mesafesi", bag)

    # 9) ekip senaryosu
    ek = bag.veri.get("kararlilik", {}).get("ekip")
    if ek and ek.get("noktalar") is not None:
        xy, sinif = ek["noktalar"]
        fig, ax = plt.subplots(figsize=(7.5, 9.5))
        a2, ext2 = _golge(bag, ak)
        ax.imshow(a2, cmap="gray", extent=ext2, vmin=0, vmax=255, alpha=0.5)
        sen[adlar[-1]]["gdf"].plot(ax=ax, color="#257de0", lw=1.4, zorder=4)
        ax.scatter(xy[:, 0], xy[:, 1], s=0.6, c="#f47230", zorder=5, linewidths=0)
        alan.boundary.plot(ax=ax, color="#d0021b", lw=1.1)
        ax.legend(**_LEJ, handles=[Line2D([0], [0], color="#257de0", lw=1.4, label=f"Model akım yolları {sen[adlar[-1]]['esik_ha']:g} ha"),
                           Line2D([0], [0], color="#f47230", marker="o", lw=0, markersize=3, label="Ekip senaryosu hücreleri (13 m)"),
                           Line2D([0], [0], color="#d0021b", lw=1.1, label="Çalışma alanı")])
        r = ek["ozet"].iloc[-1]
        _cerceve(ax, ak, "Şekil 9. Ekip senaryosu (senaryo_1) ile model ağının karşılaştırılması",
                 f"Ekip hücrelerinin %{r['ekip_hucrelerinin_30m_ici_yuzde']:.0f}'i, model ağının %{r['model_aginin_30m_ici_yuzde']:.0f}'i karşı ağa ≤30 m")
        yollar += _kaydet(fig, "09_ekip_senaryosu_karsilastirma", bag)

    # 10) DEM koşullandırma (boğaz)
    if kir is not None and len(kir):
        en = kir.sort_values("maks_kazi_m", ascending=False).iloc[0]
        bb = _genislet(en.geometry.buffer(2500).bounds, 0.0)
        from osgeo import gdal as _g

        ds = _g.Open(str(d["dolu_yalniz"]))
        z0 = _g.Open(str(d["alan"])).ReadAsArray().astype(float)
        zd = ds.ReadAsArray().astype(float)
        dz = np.where((z0 > -1000) & (z0 < 1e10), zd - z0, np.nan)
        dz[dz < 0.5] = np.nan
        fig, ax = plt.subplots(figsize=(8.5, 8.5))
        a3, ext3 = _golge(bag, bb)
        ax.imshow(a3, cmap="gray", extent=ext3, vmin=0, vmax=255, alpha=0.9)
        im = ax.imshow(dz, cmap="Blues", extent=(dk[0], dk[2], dk[1], dk[3]), alpha=0.7, vmin=0, vmax=np.nanmax(dz))
        kir.plot(ax=ax, color="#ec4647", lw=2.4, zorder=8)
        sen[adlar[-1]]["pencere_gdf"].plot(ax=ax, color="#0e3d7e", lw=0.8, zorder=7)
        cb = fig.colorbar(im, ax=ax, shrink=0.5, pad=0.02)
        cb.set_label("Yalnız doldurma ile oluşan yapay göl derinliği (m)", fontsize=7)
        ax.legend(**_LEJ, handles=[Line2D([0], [0], color="#ec4647", lw=2.4, label=f"Kırma yolu (maks. kazı {en['maks_kazi_m']:.0f} m, {en['uzunluk_m']:.0f} m)"),
                           Line2D([0], [0], color="#0e3d7e", lw=0.8, label="Hibrit DEM'den akım yolları (5 ha)")],
                  )
        _cerceve(ax, bb, "Şekil 10. DEM yapaylığı: Karasu boğazındaki yapay set ve kırma çözümü",
                 "Radar gölgesi kaynaklı yüksek değerler vadiyi kapatıyor; yalnız doldurma vadi tabanında yapay göl üretir")
        yollar += _kaydet(fig, "10_dem_yapayligi_ve_kirma", bag)
    yollar += _ek_haritalar(bag, plt, ak)
    LOG.info("Haritalar: %d dosya", len(yollar))
    return yollar


def _ek_haritalar(bag, plt, ak) -> list:
    """v2 haritaları: bina/tesis maruziyeti, yol × akım yolu kesişimleri, boru envanteri."""
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    yollar = []
    sen = bag.veri["senaryolar"]
    adlar = list(sen)
    orta = adlar[1] if len(adlar) > 1 else adlar[0]
    alan = bag.veri["calisma_alani"]
    b = bag.veri.get("bina_sonuc")
    if b is not None and len(b):
        fig, ax = plt.subplots(figsize=(8.5, 10))
        a, ext = _golge(bag, ak)
        ax.imshow(a, cmap="gray", extent=ext, vmin=0, vmax=255, alpha=0.45, zorder=1)
        m = b[f"mesafe_m_{orta}"]
        sinif = [("akım yolu bina ile kesişiyor", b[f"akim_kesiyor_{orta}"], "#d0021b"),
                 ("≤15 m", (m <= 15) & ~b[f"akim_kesiyor_{orta}"], "#f47230"),
                 ("15–30 m", (m > 15) & (m <= 30), "#f2a600"), (">30 m", m > 30, "#c8c8c8")]
        tut = []
        for et, mask, renk in sinif:
            g = b[mask]
            if len(g):
                g.plot(ax=ax, color=renk, linewidth=0, zorder=4)
            tut.append(Patch(facecolor=renk, label=f"Bina: {et} (n={int(mask.sum())})"))
        _strahler_ciz(ax, sen[orta]["gdf"], maks=8, etiket=False, alfa=0.8, zorder=5)
        tut.append(Line2D([0], [0], color="#257de0", lw=1.2, label=f"Akım yolları {sen[orta]['esik_ha']:g} ha (Strahler)"))
        t = bag.veri.get("tesis_sonuc")
        if t is not None and len(t):
            for kat, (renk, mk) in {"egitim": ("#6a4ce2", "^"), "saglik": ("#00b894", "P"), "resmi_kurum": ("#191919", "s"),
                                    "eczane": ("#9dc8f7", ".")}.items():
                g = t[t.kategori == kat]
                if len(g):
                    c = g.geometry.representative_point()
                    ax.scatter(c.x, c.y, s=22, marker=mk, color=renk, edgecolor="white", linewidth=0.4, zorder=9)
                    tut.append(Line2D([0], [0], color=renk, marker=mk, lw=0, markersize=5,
                                      label={"egitim": "Eğitim", "saglik": "Sağlık", "resmi_kurum": "Resmi kurum",
                                             "eczane": "Eczane"}[kat] + f" (n={len(g)})"))
        alan.boundary.plot(ax=ax, color="#d0021b", lw=1.1, zorder=8)
        ax.legend(**{**_LEJ, "ncol": 2}, handles=tut)
        _cerceve(ax, ak, f"Şekil 12. Bina ve kritik tesislerin akım yollarına yakınlığı ({sen[orta]['esik_ha']:g} ha)",
                 "Bina: belediye Netcad dosyası (Z_YAPI_PL); tesisler: OSM + Netcad resmi kurum. Topoğrafik akım yolu yakınlığı "
                 "taşkın tehlikesi değildir (V17).")
        yollar += _kaydet(fig, "12_bina_kritik_tesis_maruziyeti", bag)
    y = bag.veri.get("yol_kesisim")
    if y is not None and len(y):
        fig, ax = plt.subplots(figsize=(8.5, 10))
        a, ext = _golge(bag, ak)
        ax.imshow(a, cmap="gray", extent=ext, vmin=0, vmax=255, alpha=0.45, zorder=1)
        yol = bag.veri["osm"]["yol"]
        yol[yol.arac_yolu].clip(alan).plot(ax=ax, color="#8c8c8c", lw=0.45, zorder=3)
        _strahler_ciz(ax, sen[orta]["gdf"], maks=8, etiket=False, alfa=0.5, zorder=4)
        g = y[y.senaryo == orta]
        tut = [Line2D([0], [0], color="#8c8c8c", lw=1, label="OSM araç yolu")]
        for (alt_, ust_), renk in zip([(1, 1), (2, 2), (3, 3), (4, 99)], ["#9dc8f7", "#f2a600", "#f47230", "#d0021b"]):
            gg = g[(g.strahler >= alt_) & (g.strahler <= ust_)]
            if len(gg):
                gg.plot(ax=ax, color=renk, markersize=6 + 4 * alt_, edgecolor="white", linewidth=0.3, zorder=9)
            tut.append(Line2D([0], [0], color=renk, marker="o", lw=0, markersize=3 + alt_,
                              label=f"Kesişim, Strahler {alt_ if ust_ == alt_ else f'≥{alt_}'} (n={len(gg)})"))
        bag.veri["kapsama"].boundary.plot(ax=ax, color="#6a4ce2", lw=0.8, ls="--", zorder=6)
        tut.append(Line2D([0], [0], color="#6a4ce2", lw=0.8, ls="--", label="Altyapı veri kapsama alanı"))
        alan.boundary.plot(ax=ax, color="#d0021b", lw=1.1, zorder=8)
        ax.legend(**{**_LEJ, "ncol": 2}, handles=tut)
        _cerceve(ax, ak, f"Şekil 13. Akım yolu × araç yolu kesişimleri ({sen[orta]['esik_ha']:g} ha)",
                 "Potansiyel menfez / yüzey akışı geçiş noktaları; yol verisi © OpenStreetMap katkıcıları")
        yollar += _kaydet(fig, "13_yol_akim_yolu_kesisimleri", bag)
    br = bag.veri.get("boru_sonuc")
    if br is not None and len(br) and "cap_mm" in br:
        kb = _genislet(br.total_bounds, 0.12)
        fig, ax = plt.subplots(figsize=(8, 10))
        a, ext = _golge(bag, kb)
        ax.imshow(a, cmap="gray", extent=ext, vmin=0, vmax=255, alpha=0.5, zorder=1)
        _strahler_ciz(ax, sen[orta]["pencere_gdf"].cx[kb[0]:kb[2], kb[1]:kb[3]], maks=8, etiket=False, alfa=0.6, zorder=3)
        caplar = sorted(br["cap_mm"].unique())
        tut = []
        for i, c in enumerate(caplar):
            renk = MAVI_RAMPA[min(int(i / max(len(caplar) - 1, 1) * (len(MAVI_RAMPA) - 1)), len(MAVI_RAMPA) - 1)]
            br[br.cap_mm == c].plot(ax=ax, color="#191919", lw=0.8 + 3.0 * i / max(len(caplar) - 1, 1) + 0.8, zorder=6)
            br[br.cap_mm == c].plot(ax=ax, color=renk, lw=0.8 + 3.0 * i / max(len(caplar) - 1, 1), zorder=7)
            tut.append(Line2D([0], [0], color=renk, lw=1 + 2.5 * i / max(len(caplar) - 1, 1), label=f"Ø {c:g} mm (n={int((br.cap_mm == c).sum())})"))
        il = bag.veri["boru_ozet"]["iliski"]
        ax.legend(**{**_LEJ, "ncol": 4}, handles=tut)
        _cerceve(ax, kb, "Şekil 14. Yağmur suyu boru envanteri (çap) ve topoğrafik akım yolları",
                 f"Çap ↔ çıkış noktası katkı alanı Spearman ρ = {il.get('rho_cap_katki', float('nan')):.2f}; "
                 f"arka planda {sen[orta]['esik_ha']:g} ha akım yolları")
        yollar += _kaydet(fig, "14_boru_envanteri_cap", bag)
    return yollar


def grafikler(bag: Baglam) -> list:
    plt = _mpl()
    yollar = []
    so = bag.veri["strahler_ozet"]
    adlar = list(bag.veri["senaryolar"])
    etiket = {a: f"{bag.veri['senaryolar'][a]['esik_ha']:g} ha" for a in adlar}

    def kaydet(fig, ad):
        for uz in ("png", "pdf"):
            p = Y.KLASORLER["grafik"] / f"{ad}.{uz}"
            fig.savefig(p, dpi=300, bbox_inches="tight")
            yollar.append(p)
        plt.close(fig)

    def sade(ax):
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.grid(axis="y", color="#e5e5e5", lw=0.6)
        ax.set_axisbelow(True)

    # G1 Strahler sırasına göre uzunluk
    fig, ax = plt.subplots(figsize=(7, 3.8))
    siralar = sorted(so["strahler"].unique())
    w = 0.8 / len(adlar)
    for k, (a, r) in enumerate(zip(adlar, SENARYO_RENK)):
        g = so[so.senaryo == a].set_index("strahler")["uzunluk_km"].reindex(siralar).fillna(0)
        ax.bar(np.array(siralar) + (k - (len(adlar) - 1) / 2) * w, g.values, width=w * 0.92, color=r, label=etiket[a])
    ax.set_xlabel("Strahler sırası")
    ax.set_ylabel("Uzunluk (km)")
    ax.set_title("Strahler sırasına göre akarsu uzunluğu (çalışma alanı)", loc="left", fontsize=10, color=METIN)
    ax.legend(frameon=False, title="Eşik")
    ax.set_xticks(siralar)
    sade(ax)
    kaydet(fig, "g1_strahler_uzunluk")

    # G2 Horton (log N - sıra)
    fig, ax = plt.subplots(figsize=(5.5, 3.8))
    for a, r in zip(adlar, SENARYO_RENK):
        g = so[(so.senaryo == a) & (so.akarsu_sayisi_horton > 0)]
        ax.semilogy(g["strahler"], g["akarsu_sayisi_horton"], marker="o", color=r, lw=2, markersize=6, label=etiket[a])
    ax.set_xlabel("Strahler sırası")
    ax.set_ylabel("Akarsu sayısı (log)")
    ax.set_title("Horton akarsu sayısı yasası", loc="left", fontsize=10, color=METIN)
    ax.legend(frameon=False)
    sade(ax)
    kaydet(fig, "g2_horton")

    # G3 ECDF mesafe
    alt = bag.veri.get("altyapi_sonuc")
    if alt is not None:
        fig, axs = plt.subplots(1, 3, figsize=(11, 3.6), sharey=True)
        for ax, s in zip(axs, ["yagmursuyu_hatti", "rogar", "izgara"]):
            g = alt[alt.sinif == s]
            for a, r in zip(adlar, SENARYO_RENK):
                v = np.sort(g[f"mesafe_m_{a}"].values)
                ax.step(v, np.arange(1, len(v) + 1) / len(v) * 100, where="post", color=r, lw=2, label=etiket[a])
            ax.axvline(30, color="#999999", lw=0.8, ls="--")
            ax.set_title(f"{Y.SINIF_ADLARI[s]} (n={len(g)})", fontsize=9, loc="left")
            ax.set_xlabel("En yakın akım yoluna mesafe (m)")
            ax.set_xlim(0, 150)
            sade(ax)
        axs[0].set_ylabel("Kümülatif öğe oranı (%)")
        axs[0].legend(frameon=False, title="Eşik")
        fig.suptitle("Altyapı öğelerinin akım yollarına mesafe dağılımı (kesik çizgi: 30 m)", x=0.01, ha="left", fontsize=10)
        kaydet(fig, "g3_mesafe_dagilimi")

        # G4 kararlılık
        kar = bag.veri["kararlilik"]["oge_kararlilik"].set_index("sinif_adi")
        sut = [c for c in kar.columns if c != "toplam"]
        sira = sorted(sut, key=lambda c: 0 if "yakın" in c else (1 if "duyarlı" in c else 2))
        renk = [KARARLILIK_RENK["yakın"], KARARLILIK_RENK["duyarlı"], KARARLILIK_RENK["uzak"]]
        oran = kar[sira].div(kar["toplam"], axis=0) * 100
        fig, ax = plt.subplots(figsize=(7.5, 3.4))
        sol = np.zeros(len(oran))
        for c, r in zip(sira, renk):
            ax.barh(oran.index, oran[c], left=sol, color=r, label=c, edgecolor="white", linewidth=1.5)
            for y, (l, v) in enumerate(zip(sol, oran[c])):
                if v >= 8:
                    ax.text(l + v / 2, y, f"%{v:.0f}", ha="center", va="center", fontsize=7,
                            color="#0b0b0b" if r == KARARLILIK_RENK["duyarlı"] else "white")
            sol += oran[c].values
        ax.set_xlabel("Öğe oranı (%)")
        ax.set_title("Senaryo kararlılığı (≤30 m yakınlık, 3 senaryo)", loc="left", fontsize=10, color=METIN)
        ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.22), fontsize=7)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        kaydet(fig, "g4_kararlilik")
    yollar += _ek_grafikler(bag, plt, kaydet, sade)
    LOG.info("Grafikler: %d dosya", len(yollar))
    return yollar


def _ek_grafikler(bag, plt, kaydet, sade) -> list:
    """v2 grafikleri: eğim-alan, düşey datum testi, CRS hipotez testi."""
    once = []
    ea = bag.veri.get("egim_alan")
    if ea:
        fig, ax = plt.subplots(figsize=(7, 4.2))
        A = 10 ** ea["x"] / 1e4
        ax.fill_between(A, ea["q25_S"], ea["q75_S"], color="#9dc8f7", alpha=0.5, lw=0, label="Çeyrekler arası (IQR)")
        ax.loglog(A, ea["medyan_S"], "o", color="#1757ac", markersize=3.5, label="Kutu medyanı")
        x = ea["x"][ea["fit_maskesi"]]
        md = ea["model"]
        yfit = (md["a"] + md["b1"] * x + md["b2"] * np.maximum(x - md["xc"], 0)) if ea["kirilma_destekli"] else (md["tek_a"] + md["tek_egim"] * x)
        ax.loglog(10 ** x / 1e4, 10 ** yfit, color="#191919", lw=1.4,
                  label=f"Uydurma (θ = {ea['theta']:.2f}; ΔBIC = {ea['dBIC']:.1f})")
        ax.axvline(ea["A_r_m2"] / 1e4, color="#6a4ce2", lw=1, ls=":", label=f"Dönüm noktası A_r = {ea['A_r_m2']/1e4:.2f} ha")
        for e_, r in zip(bag.parametreler.esikler_ha, SENARYO_RENK):
            ax.axvline(e_, color=r, lw=1.2, ls="--")
            ax.text(e_, ea["q75_S"].max() * 1.15, f"{e_:g} ha", color=r, fontsize=7, ha="center")
        ax.set_xlabel("Memba katkı alanı A (ha)")
        ax.set_ylabel("Yerel eğim S (m/m)")
        ax.set_title("Eğim–alan ilişkisi ve senaryo eşikleri (V07)", loc="left", fontsize=10, color=METIN)
        ax.legend(frameon=False, fontsize=7)
        sade(ax)
        kaydet(fig, "g5_egim_alan")
        once.append("g5")
    dd = bag.veri.get("dusey_datum")
    if dd:
        fig, ax = plt.subplots(figsize=(7, 3.6))
        lo, hi = bag.parametreler.boru_gomulme_makul_m
        ax.axvspan(lo, hi, color="#00b894", alpha=0.12, label=f"Makul gömülme aralığı ({lo:g}–{hi:g} m)")
        ax.hist(dd["d_elp"], bins=30, color="#257de0", alpha=0.85, label="DEM elipsoidal varsayımı: h − N − akar kot")
        ax.hist(dd["d_ort"], bins=30, color="#f47230", alpha=0.85, label="DEM ortometrik varsayımı: h − akar kot")
        ax.set_xlabel("İma edilen boru gömülme derinliği (m)")
        ax.set_ylabel("Boru uç noktası")
        ax.set_title(f"Düşey datum testi (V03): {dd['nokta']} boru uç noktası, EGM2008 N = {dd['N_medyan']:.2f} m",
                     loc="left", fontsize=10, color=METIN)
        ax.legend(frameon=False, fontsize=7)
        sade(ax)
        kaydet(fig, "g6_dusey_datum_testi")
    ct = bag.veri.get("crs_testi") or {}
    if ct.get("kayma") is not None:
        kd = ct["kayma"]
        fig, axs = plt.subplots(1, 2, figsize=(10, 4.2), gridspec_kw={"width_ratios": [1, 1.25]})
        h = ct["hipotezler"]
        ax = axs[0]
        yx = np.arange(len(h))
        ax.barh(yx - 0.18, h["bina_ici_yuzde"], height=0.34, color="#d0021b", label="Bina içinde kalan nokta (%)")
        ax.barh(yx + 0.18, h["osm_medyan_m"], height=0.34, color="#257de0", label="OSM araç yoluna medyan (m)")
        ax.set_yticks(yx, [f"{a}\n{n.split('/')[0].strip()}" for a, n in zip(h.hipotez, h.crs_adi)], fontsize=7)
        for i, r in enumerate(h.itertuples()):
            ax.text(r.bina_ici_yuzde + 0.3, i - 0.18, f"%{r.bina_ici_yuzde:.1f}", va="center", fontsize=7)
            ax.text(r.osm_medyan_m + 0.3, i + 0.18, f"{r.osm_medyan_m:.1f} m", va="center", fontsize=7)
        ax.invert_yaxis()
        ax.set_title("Aday CRS hipotezleri", loc="left", fontsize=10, color=METIN)
        ax.legend(frameon=False, fontsize=7, loc="lower right")
        sade(ax)
        ax = axs[1]
        pv = kd.pivot(index="dy_m", columns="dx_m", values="bina_ici_yuzde")
        im = ax.imshow(pv.values, origin="lower", cmap="Reds", extent=(pv.columns.min() - 0.5, pv.columns.max() + 0.5,
                                                                       pv.index.min() - 0.5, pv.index.max() + 0.5))
        po = kd.pivot(index="dy_m", columns="dx_m", values="osm_medyan_m")
        cs = ax.contour(po.columns, po.index, po.values, levels=6, colors="#1757ac", linewidths=0.7)
        ax.clabel(cs, fontsize=6, fmt="%.1f m")
        ax.plot(0, 0, "k+", markersize=10)
        ox, oy, _ = ct["kayma_osm_opt"]
        ax.plot(ox, oy, "o", mfc="none", mec="#1757ac", markersize=7)
        cb = fig.colorbar(im, ax=ax, shrink=0.85)
        cb.set_label("Bina içinde kalan nokta (%)", fontsize=7)
        ax.set_xlabel("Doğu kayması dx (m)")
        ax.set_ylabel("Kuzey kayması dy (m)")
        ax.set_title(f"Artık kayma araması ({ct['secilen']}); kontur: OSM medyanı", loc="left", fontsize=10, color=METIN)
        fig.suptitle("CAD yatay CRS hipotez testi (V01)", x=0.01, ha="left", fontsize=11, fontweight="bold")
        kaydet(fig, "g7_crs_hipotez_testi")
    return []
