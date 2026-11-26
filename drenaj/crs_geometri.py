"""Aşama 2 - CRS ve geometri kontrolü, çalışma kopyaları.

* Analizde kullanılan tüm girdiler ``ciktilar/_calisma/girdi_kopyalari`` altına
  kopyalanır, SHA-256 ile kopya doğruluğu denetlenir; sonraki tüm aşamalar
  yalnızca bu kopyaları okur.
* CAD verisi EPSG:5254 (TUREF/TM30) GEÇİCİ varsayımıyla okunur ve DEM'in
  CRS'ine (EPSG:32635) dönüştürülür. Raster yeniden örneklenmez.
* Geometri denetimi: boş, geçersiz, sıfır uzunluk, Z bileşeni, aykırı konum,
  yinelenen öğe.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np

from . import yapilandirma as Y
from .kayit import LOG, Baglam, sha256


def _kopyala(kaynak: Path, hedef_klasor: Path) -> Path:
    hedef_klasor.mkdir(parents=True, exist_ok=True)
    hedef = hedef_klasor / kaynak.name
    if kaynak.is_dir():
        if hedef.exists():
            shutil.rmtree(hedef)
        shutil.copytree(kaynak, hedef)
    else:
        if not hedef.exists() or sha256(hedef) != sha256(kaynak):
            shutil.copy2(kaynak, hedef)
    return hedef


def calisma_kopyalari(bag: Baglam) -> dict:
    kop = Y.KLASORLER["kopya"]
    yollar = {"dem": _kopyala(Y.DEM_CALISMA, kop)}
    cad = kop / "CAD_TUREF_TM30"
    for ad in sorted(set(Y.HATLAR.values()) | {Y.CALISMA_ALANI["dosya"]}):
        yollar[ad] = _kopyala(Y.CAD_KLASORU / ad, cad)
    ekip = kop / "ekip_senaryolari"
    # ArcGrid: info/ klasörü ile birlikte kopyalanmalı; ASCII ve boşluksuz ad
    ekip.mkdir(parents=True, exist_ok=True)
    for ad in Y.EKIP_SENARYOLARI + [Y.EKIP_EGIM, "info"]:
        k = Y.EKIP_SENARYO_KLASORU / ad
        if k.exists():
            yollar[f"ekip_{ad}"] = _kopyala(k, ekip)
    # kopya doğrulama
    hatali = []
    for ad, hedef in yollar.items():
        if hedef.is_file():
            kaynak = Y.DEM_CALISMA if ad == "dem" else Y.CAD_KLASORU / hedef.name
            if sha256(kaynak) != sha256(hedef):
                hatali.append(ad)
    bag.kk("Çalışma kopyaları SHA-256 eşleşmesi", "GEÇTİ" if not hatali else "KALDI",
           f"{len(yollar)} girdi", ", ".join(hatali), "Bütünlük")
    bag.veri["kopyalar"] = yollar
    return yollar


def crs_denetimi(bag: Baglam) -> dict:
    import pyproj

    sonuc = {}
    tr = pyproj.Transformer.from_crs(Y.CAD_CRS, Y.ANALIZ_CRS, always_xy=True)
    sonuc["donusum"] = tr.description
    sonuc["donusum_dogrulugu_m"] = tr.accuracy
    sonuc["donusum_pipeline"] = tr.definition
    bag.kk("CAD → analiz CRS dönüşümü", "BİLGİ", f"{Y.CAD_CRS} → {Y.ANALIZ_CRS}",
           f"{tr.description}; doğruluk {tr.accuracy} m (TUREF≈ITRF96≈WGS84, datum kayması ihmal)", "CRS")
    bag.kk("CAD CRS varsayımı", "UYARI", Y.CAD_CRS,
           "DWG'lerde CRS kaydı yok; TUREF/TM30 GEÇİCİ çalışma varsayımı (OSM yollarına medyan 1,4-4,7 m)", "CRS")
    # Gidiş-dönüş testi
    x, y = 498000.0, 4445000.0
    X, Yy = tr.transform(x, y)
    x2, y2 = tr.transform(X, Yy, direction="INVERSE")
    hata = float(np.hypot(x - x2, y - y2))
    bag.kk("Dönüşüm gidiş-dönüş hatası", "GEÇTİ" if hata < 1e-3 else "UYARI", f"{hata:.2e} m", "", "CRS")
    # Ölçek çarpanı (UTM35, 30°D merkez meridyenden 3° uzak)
    lon, lat = pyproj.Transformer.from_crs(Y.ANALIZ_CRS, 4326, always_xy=True).transform(X, Yy)
    f = pyproj.Proj(Y.ANALIZ_CRS).get_factors(lon, lat)
    sonuc["utm_olcek_k"] = float(f.meridional_scale)
    sonuc["utm_alan_olcegi"] = float(f.areal_scale)
    bag.kk("UTM35N nokta ölçek çarpanı (Bilecik)", "BİLGİ", round(sonuc["utm_olcek_k"], 6),
           "grid uzunlukları k ile, alanlar k² ile düzeltilir", "CRS")
    ftm = pyproj.Proj(Y.CAD_CRS).get_factors(*pyproj.Transformer.from_crs(Y.CAD_CRS, 4326, always_xy=True).transform(x, y))
    sonuc["tm30_olcek_k"] = float(ftm.meridional_scale)
    bag.veri["crs"] = sonuc
    return sonuc


def _iki_boyut(geoms):
    import shapely

    return shapely.force_2d(geoms)


def calisma_alani(bag: Baglam):
    import geopandas as gpd

    yol = bag.veri["kopyalar"][Y.CALISMA_ALANI["dosya"]]
    g = gpd.read_file(yol, layer=Y.CALISMA_ALANI["katman"])
    g = g.set_geometry(_iki_boyut(g.geometry.values))
    if g.crs is None:
        g = g.set_crs(Y.CAD_CRS)
    gecersiz = int((~g.is_valid).sum())
    g["geometry"] = g.geometry.make_valid()
    g["alan_km2"] = g.area / 1e6
    secilen = g.loc[[g["alan_km2"].idxmax()]].copy()
    bag.kk("Çalışma alanı (SNR plan sınırı)", "BİLGİ", f"{secilen['alan_km2'].iloc[0]:.3f} km² (TM30)",
           f"{len(g)} poligondan en büyüğü seçildi; {gecersiz} geçersiz geometri onarıldı. "
           "SNR_PLAN sınıfı 'Belirsiz' (plan sınırı benzeri)", "Veri")
    alan = secilen.to_crs(Y.ANALIZ_CRS)[["geometry"]].reset_index(drop=True)
    alan["ad"] = "SNR plan sınırı (çalışma alanı)"
    alan["alan_km2"] = alan.area / 1e6
    bag.veri["calisma_alani"] = alan
    return alan


def altyapi_yukle(bag: Baglam):
    """Altyapı sınıflarını çalışma kopyalarından okur, denetler ve dönüştürür."""
    import geopandas as gpd
    import pandas as pd
    import shapely

    P = bag.parametreler
    alan = bag.veri["calisma_alani"]
    alan_tm = alan.to_crs(Y.CAD_CRS).geometry.iloc[0]
    kayitlar = []
    kk_satirlari = []
    for t in Y.ALTYAPI:
        yol = bag.veri["kopyalar"][t.dosya]
        g = gpd.read_file(yol, layer=t.katman)
        if g.crs is None:
            g = g.set_crs(Y.CAD_CRS)
        g = g[g["Layer"].isin(t.cad_katmanlari)].copy()
        satir = {"sinif": t.sinif, "hat": t.hat, "kaynak_katman": t.katman, "ham": len(g)}
        if g.empty:
            satir.update(bos=0, gecersiz=0, sifir=0, aykiri=0, yinelenen=0, kullanilan=0)
            kk_satirlari.append(satir)
            continue
        z_var = bool(shapely.has_z(g.geometry.values).any())
        g = g.set_geometry(_iki_boyut(g.geometry.values))
        bos = g.geometry.is_empty | g.geometry.isna()
        g = g[~bos]
        gecersiz = ~g.is_valid
        if gecersiz.any():
            g.loc[gecersiz, "geometry"] = g.loc[gecersiz, "geometry"].make_valid()
        sifir = pd.Series(False, index=g.index)
        if t.sinif in Y.CIZGI_SINIFLARI:
            sifir = g.length < 0.01
            g = g[~sifir]
        else:
            # nokta sınıfları: poligon/çizgi -> temsilî nokta (merkez)
            if not (g.geom_type.isin(["Point"]).all()):
                g["geometry"] = g.geometry.centroid
        # aykırı: çalışma alanına aykiri_mesafe_m'den uzak
        mesafe = g.distance(alan_tm)
        aykiri = mesafe > P.aykiri_mesafe_m
        for _, r in g[aykiri].iterrows():
            bag.uyar(f"Aykırı CAD öğesi dışlandı: {t.hat}/{r['Layer']} ({r.geometry.wkt[:60]}) "
                     f"çalışma alanına {mesafe[_]:.0f} m")
        g = g[~aykiri]
        # yinelenenler
        if t.sinif in Y.CIZGI_SINIFLARI:
            anahtar = shapely.to_wkb(shapely.normalize(g.geometry.values), output_dimension=2)
            yinelenen = pd.Series(anahtar, index=g.index).duplicated()
        else:
            # aynı fiziksel nesneyi temsil eden parçaları kümele (ör. ızgaranın kenar çizgileri)
            tol = {"izgara": 1.5}.get(t.sinif, P.nokta_tekil_tolerans_m)
            kume = shapely.union_all(g.geometry.buffer(tol).values)
            kumeler = list(getattr(kume, "geoms", [kume]))
            agac = shapely.STRtree(kumeler)
            etiket = agac.query(g.geometry.values, predicate="intersects")
            kume_no = np.full(len(g), -1)
            kume_no[etiket[0]] = etiket[1]
            g = g.assign(_kume=kume_no)
            merkez = g.groupby("_kume").geometry.apply(lambda s: shapely.centroid(shapely.union_all(s.values)))
            yinelenen = pd.Series(g["_kume"].duplicated().values, index=g.index)
            g = g[~yinelenen.values].copy()
            g["geometry"] = merkez.loc[g["_kume"]].values
            g = g.drop(columns="_kume")
        if t.sinif in Y.CIZGI_SINIFLARI:
            g = g[~yinelenen.values]
        satir.update(bos=int(bos.sum()), gecersiz=int(gecersiz.sum()), sifir=int(sifir.sum()),
                     aykiri=int(aykiri.sum()), yinelenen=int(yinelenen.sum()), kullanilan=len(g), z_bileseni=z_var)
        kk_satirlari.append(satir)
        g = g.rename(columns={"Layer": "cad_katmani", "EntityHandle": "cad_handle"})
        g["sinif"] = t.sinif
        g["sinif_adi"] = Y.SINIF_ADLARI[t.sinif]
        g["hat"] = t.hat
        g["hat_adi"] = Y.HAT_ADLARI[t.hat]
        g["kaynak"] = f"{t.dosya}|{t.katman}"
        g["siniflama_guveni"] = t.guven
        kayitlar.append(g[["sinif", "sinif_adi", "hat", "hat_adi", "cad_katmani", "cad_handle", "kaynak",
                           "siniflama_guveni", "geometry"]])
    tum = gpd.GeoDataFrame(pd.concat(kayitlar, ignore_index=True), crs=Y.CAD_CRS).to_crs(Y.ANALIZ_CRS)
    tum["oge_id"] = [f"{s[:3].upper()}-{h}-{i:04d}" for i, (s, h) in enumerate(zip(tum["sinif"], tum["hat"]))]
    kk = pd.DataFrame(kk_satirlari)
    bag.veri["altyapi"] = tum
    bag.veri["altyapi_kk"] = kk
    toplam = kk[["ham", "bos", "gecersiz", "sifir", "aykiri", "yinelenen", "kullanilan"]].sum()
    bag.kk("CAD geometri denetimi", "UYARI" if (toplam["aykiri"] + toplam["gecersiz"]) else "GEÇTİ",
           dict(toplam.astype(int)), "boş/geçersiz/sıfır uzunluk/aykırı/yinelenen öğeler", "Geometri")
    for s, grp in tum.groupby("sinif"):
        LOG.info("  %-18s %4d öğe", Y.SINIF_ADLARI[s], len(grp))
    return tum


def kapsama_alani(bag: Baglam):
    """Altyapı verisinin bulunduğu alan: hat bazında dışbükey zarf + tampon, çalışma alanıyla kesişim.
    Akım yolu - altyapı karşılaştırmaları yalnızca bu alanda anlamlıdır."""
    import geopandas as gpd
    import shapely

    P = bag.parametreler
    alt = bag.veri["altyapi"]
    alan = bag.veri["calisma_alani"].geometry.iloc[0]
    parcalar = []
    for hat, g in alt[alt["sinif"].isin(["yagmursuyu_hatti", "rogar", "izgara"])].groupby("hat"):
        parcalar.append({"hat": hat, "hat_adi": Y.HAT_ADLARI[hat],
                         "geometry": shapely.convex_hull(shapely.union_all(g.geometry.values)).buffer(P.kapsama_tamponu_m)})
    kg = gpd.GeoDataFrame(parcalar, crs=Y.ANALIZ_CRS)
    birlesik = shapely.union_all(kg.geometry.values)
    disarida = birlesik.difference(alan).area
    kapsama = gpd.GeoDataFrame({"ad": ["Altyapı veri kapsama alanı"]}, geometry=[birlesik.intersection(alan)], crs=Y.ANALIZ_CRS)
    kapsama["alan_km2"] = kapsama.area / 1e6
    oran = kapsama["alan_km2"].iloc[0] / (alan.area / 1e6)
    bag.kk("Altyapı kapsama alanı", "BİLGİ", f"{kapsama['alan_km2'].iloc[0]:.3f} km² (çalışma alanının %{oran*100:.1f}'i)",
           f"çalışma alanı dışında kalan {disarida/1e6:.3f} km²", "Kapsam")
    bag.veri["kapsama"] = kapsama
    bag.veri["kapsama_hat"] = kg
    return kapsama
