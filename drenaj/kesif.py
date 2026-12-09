"""Aşama 1 - Veri keşfi ve doğrulama.

Tüm girdileri envanterler, SHA-256 özetlerini çıkarır (orijinal bütünlük
denetimi için temel çizgi), raster/vektör meta verilerini okur ve bilinen
veri sorunlarını otomatik olarak yeniden doğrular.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from . import yapilandirma as Y
from .kayit import LOG, Baglam, birlesik_sha256, klasor_sha256, sha256


def _raster_ozeti(yol: Path) -> dict:
    from osgeo import gdal

    ds = gdal.OpenEx(str(yol), gdal.OF_RASTER | gdal.OF_READONLY)
    if ds is None:
        return {"hata": "açılamadı"}
    b = ds.GetRasterBand(1)
    gt = ds.GetGeoTransform()
    srs = ds.GetSpatialRef()
    epsg = None
    if srs is not None:
        srs.AutoIdentifyEPSG()
        epsg = srs.GetAuthorityCode(None)
        if epsg is None:
            try:
                eslesme = srs.FindMatches()
                if eslesme and eslesme[0][1] >= 90:
                    epsg = eslesme[0][0].GetAuthorityCode(None)
            except Exception:
                pass
    ozet = {
        "surucu": ds.GetDriver().ShortName, "genislik": ds.RasterXSize, "yukseklik": ds.RasterYSize,
        "piksel_x": gt[1], "piksel_y": gt[5], "orijin": [gt[0], gt[3]],
        "kapsam": [gt[0], gt[3] + gt[5] * ds.RasterYSize, gt[0] + gt[1] * ds.RasterXSize, gt[3]],
        "crs_epsg": epsg, "crs_adi": srs.GetName() if srs else None,
        "nodata": b.GetNoDataValue(), "veri_tipi": gdal.GetDataTypeName(b.DataType),
    }
    # bellek dostu istatistik: büyük rasterlarda örnekleme yerine tam okuma (≤50 M hücre)
    if ds.RasterXSize * ds.RasterYSize <= 60_000_000:
        a = b.ReadAsArray().astype(np.float64)
        nd = b.GetNoDataValue()
        gecerli = np.isfinite(a)
        if nd is not None:
            gecerli &= a != nd
            gecerli &= np.abs(a) < 1e30
        ozet["gecerli_oran"] = float(gecerli.mean())
        if gecerli.any():
            v = a[gecerli]
            ozet.update(min=float(v.min()), max=float(v.max()), ortalama=float(v.mean()))
            if ozet["veri_tipi"] in ("Byte", "Int16", "UInt16", "Int32") and v.max() - v.min() < 50:
                deg, say = np.unique(v.astype(int), return_counts=True)
                ozet["siniflar"] = {int(d): int(s) for d, s in zip(deg, say)}
    return ozet


def calistir(bag: Baglam) -> dict:
    env: dict = {"rasterler": {}, "vektorler": {}, "cad_orijinal": {}, "diger": {}}
    # --- rasterler
    env["rasterler"]["dem_utm35_30m"] = {"yol": Y.DEM_CALISMA, "sha256": sha256(Y.DEM_CALISMA),
                                         "boyut_bayt": Y.DEM_CALISMA.stat().st_size, **_raster_ozeti(Y.DEM_CALISMA)}
    org = klasor_sha256(Y.DEM_ORIJINAL)
    env["rasterler"]["dem_orijinal"] = {"yol": Y.DEM_ORIJINAL, "sha256_klasor": birlesik_sha256(org),
                                        "dosyalar": org, **_raster_ozeti(Y.DEM_ORIJINAL)}
    for ad in Y.EKIP_SENARYOLARI + [Y.EKIP_EGIM]:
        k = Y.EKIP_SENARYO_KLASORU / ad
        if not k.exists():
            env["rasterler"][ad] = {"yol": k, "durum": "YOK"}
            continue
        oz = klasor_sha256(k)
        env["rasterler"][ad] = {"yol": k, "sha256_klasor": birlesik_sha256(oz), "dosyalar": oz, **_raster_ozeti(k)}

    # --- ekip senaryolarının özdeşliği
    h = {ad: env["rasterler"][ad].get("sha256_klasor") for ad in Y.EKIP_SENARYOLARI}
    benzersiz = sorted(set(v for v in h.values() if v))
    env["ekip_senaryo_benzersiz_sayisi"] = len(benzersiz)
    if len(benzersiz) < len(Y.EKIP_SENARYOLARI):
        bag.uyar(f"Ekip senaryoları özdeş: {len(Y.EKIP_SENARYOLARI)} dosyadan {len(benzersiz)} benzersiz içerik "
                 f"(SHA-256). Karşılaştırma tek ekip senaryosu ile yapılacak.")
        bag.kk("Ekip senaryoları benzersizliği", "UYARI", f"{len(benzersiz)}/{len(Y.EKIP_SENARYOLARI)}",
               "senaryo_1-3 bayt bayt aynı", "Veri")

    # --- CAD çalışma kopyaları (EPSG:5254 tanımlı)
    from osgeo import ogr

    for p in sorted(Y.CAD_KLASORU.glob("*.gpkg")):
        ds = ogr.Open(str(p), 0)
        katmanlar = {}
        for i in range(ds.GetLayerCount()):
            L = ds.GetLayerByIndex(i)
            srs = L.GetSpatialRef()
            katmanlar[L.GetName()] = {"nesne": L.GetFeatureCount(),
                                      "crs": (srs.GetAuthorityName(None) + ":" + srs.GetAuthorityCode(None)) if srs and srs.GetAuthorityCode(None) else None,
                                      "geometri": ogr.GeometryTypeToName(L.GetGeomType()),
                                      "kapsam": list(L.GetExtent()) if L.GetFeatureCount() else None}
        env["vektorler"][p.name] = {"yol": p, "sha256": sha256(p), "boyut_bayt": p.stat().st_size, "katmanlar": katmanlar}
        ds = None
    for p in sorted(Y.CAD_ORIJINAL_KLASORU.iterdir()):
        if p.is_file() and not p.name.startswith("."):
            env["cad_orijinal"][p.name] = {"yol": p, "sha256": sha256(p), "boyut_bayt": p.stat().st_size}
    for p in [Y.VERI / "CAD_donusturulmus" / "oda_gpkg" / "katman_envanteri.csv",
              Y.VERI / "CAD_donusturulmus" / "oda_gpkg" / "eksik_xref.csv", Y.MEVCUT_QGIS_PROJESI]:
        if p.exists():
            env["diger"][p.name] = {"yol": p, "sha256": sha256(p)}

    # --- eksik XREF'ler
    xref = Y.VERI / "CAD_donusturulmus" / "oda_gpkg" / "eksik_xref.csv"
    if xref.exists():
        import pandas as pd

        df = pd.read_csv(xref, encoding="utf-8-sig")
        env["eksik_xref"] = df.to_dict("records")
        bag.kk("Eksik XREF", "UYARI", f"{len(df)} kayıt / {df['xref_adi'].nunique()} farklı",
               "imar, Alım ve Altyapılar çizimleri yok (bina, yol, mevcut altyapı)", "Veri")

    # --- v2 ek veriler: bina (Netcad), boru envanteri, OSM, jeoit
    from . import ek_veri as E

    env["ek_veriler"] = {}
    for grup, dosyalar in [("bina", E.ncz_kaynaklari()), ("borular", E.boru_kaynaklari()),
                           ("osm", [Y.OSM_KLASORU / v for v in Y.OSM_DOSYALARI.values() if (Y.OSM_KLASORU / v).exists()]),
                           ("jeoit", [p for p in [E.jeoit_yolu()] if p])]:
        env["ek_veriler"][grup] = {p.name: {"yol": p, "sha256": sha256(p), "boyut_bayt": p.stat().st_size} for p in dosyalar}
        if not dosyalar:
            bag.kk(f"Ek veri: {grup}", "UYARI", "yok", "ilgili doğrulama/maruziyet adımları VERİ BEKLİYOR olur", "Veri")
    env["bina_kaynaklari"] = [str(p) for p in E.ncz_kaynaklari()]

    # --- DEM bilinen sorunlar
    dem = env["rasterler"]["dem_utm35_30m"]
    bag.kk("Çalışma DEM CRS", "GEÇTİ" if dem["crs_epsg"] == "32635" else "KALDI", dem["crs_epsg"], "", "CRS")
    kare = abs(abs(dem["piksel_x"]) - abs(dem["piksel_y"])) < 1e-9
    bag.kk("DEM piksel kare/kuzey yukarı", "GEÇTİ" if kare else "UYARI", f"{dem['piksel_x']} x {dem['piksel_y']}", "", "DEM")
    bag.kk("DEM geçerli hücre oranı", "BİLGİ", round(dem.get("gecerli_oran", float('nan')), 4),
           "39-40°K / 29-30°D paftası orijinalde NoData", "DEM")
    ek = env["rasterler"].get("senaryo_1", {})
    if ek.get("siniflar"):
        bag.kk("Ekip senaryosu sınıfları", "BİLGİ", ek["siniflar"],
               f"geçerli oran {ek.get('gecerli_oran', 0):.3f}; {ek.get('piksel_x', 0):.2f} m", "Veri")
    LOG.info("Keşif: %d raster, %d CAD GeoPackage, %d orijinal CAD dosyası",
             len(env["rasterler"]), len(env["vektorler"]), len(env["cad_orijinal"]))
    bag.veri["envanter"] = env
    return env


SF_DATALESS = 0x40000000  # macOS: iCloud'a taşınmış, yerel diskte içeriği olmayan dosya


def yerelde_yok(p: Path) -> bool:
    return bool(getattr(p.stat(), "st_flags", 0) & SF_DATALESS)


def butunluk_temeli() -> dict[str, str]:
    """Orijinal veriler + mevcut QGIS projesi için SHA-256 temel çizgisi.

    iCloud'a boşaltılmış (dataless) dosyalar indirilmeye zorlanmaz; 'YERELDE_YOK'
    olarak kaydedilir. Okunamayan dosyalar 'OKUNAMADI' olarak işaretlenir."""
    ozet = {}
    dosyalar = [p for p in sorted(Y.VERI.rglob("*")) if p.is_file() and p.name != ".DS_Store"]
    if Y.MEVCUT_QGIS_PROJESI.exists():
        dosyalar.append(Y.MEVCUT_QGIS_PROJESI)
    for p in dosyalar:
        anahtar = str(p.relative_to(Y.PROJE_KOKU))
        if yerelde_yok(p):
            ozet[anahtar] = "YERELDE_YOK(iCloud)"
            continue
        try:
            ozet[anahtar] = sha256(p)
        except OSError as e:
            ozet[anahtar] = f"OKUNAMADI({e.errno})"
    return ozet
