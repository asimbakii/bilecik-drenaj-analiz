#!/usr/bin/env python3
"""Bilecik Drenaj Analiz Motoru - tek komutla uçtan uca iş akışı.

Kullanım (QGIS'in Python'u ile):
    macOS  : /Applications/QGIS.app/Contents/MacOS/python main.py
    Windows: "C:\\Program Files\\QGIS 3.44\\bin\\python-qgis.bat" main.py

Seçenekler:
    --test       Önce birim testlerini çalıştır (başarısızsa dur)
    --yeniden    DEM önbelleğini yok say, ön işlemeyi baştan yap
    --qgis-yok   QGIS projesi/yerleşimi üretme (yalnızca GeoPackage + tablolar + harita + rapor)

Akış: veri keşfi → CRS/geometri → DEM ön işleme → 0,5/2,5/5 ha senaryolar →
Strahler → altyapı/kanalizasyon/bina karşılaştırması → kararlılık → kalite
kontrol → akademik çıktılar → QGIS doğrulaması. Tüm çıktılar ``ciktilar/``.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import sys
import time
import traceback
from pathlib import Path

KOK = Path(__file__).resolve().parent
sys.path.insert(0, str(KOK))

from drenaj import ortam  # noqa: E402

ORTAM = ortam.hazirla(KOK)

from drenaj import MOTOR_ADI, __version__  # noqa: E402
from drenaj import yapilandirma as Y  # noqa: E402
from drenaj.kayit import (ATLANDI, BASARILI, HATA, KISMEN, LOG, VERI_BEKLIYOR, AdimSonucu, Baglam,  # noqa: E402
                          gunluk_kur, json_yaz, sha256)


def adim(bag: Baglam, ad: str, fonk, *on_kosul: str):
    """Bir aşamayı çalıştırır, süresini ve durumunu kaydeder.
    fonk -> (durum, açıklama) veya None (BAŞARILI)."""
    sonuc = AdimSonucu(ad)
    basarisiz = [a.ad for a in bag.adimlar if a.ad in on_kosul and a.durum in (HATA, ATLANDI)]
    if basarisiz:
        sonuc.durum, sonuc.aciklama = ATLANDI, f"ön koşul başarısız: {', '.join(basarisiz)}"
        bag.adimlar.append(sonuc)
        LOG.warning("ATLANDI  %s (%s)", ad, sonuc.aciklama)
        return None
    LOG.info("─" * 70)
    LOG.info("▶ %s", ad)
    t0 = time.perf_counter()
    try:
        r = fonk()
        durum, aciklama = (r if isinstance(r, tuple) else (BASARILI, ""))
        sonuc.durum, sonuc.aciklama = durum, aciklama
    except Exception as e:
        sonuc.durum, sonuc.aciklama = HATA, f"{type(e).__name__}: {e}"
        LOG.error("HATA %s: %s\n%s", ad, e, traceback.format_exc())
    sonuc.sure_s = time.perf_counter() - t0
    bag.adimlar.append(sonuc)
    LOG.info("  → %s (%.1f s) %s", sonuc.durum, sonuc.sure_s, sonuc.aciklama)
    return sonuc


def testleri_calistir() -> bool:
    import unittest

    paket = unittest.defaultTestLoader.discover(str(KOK / "testler"))
    sonuc = unittest.TextTestRunner(verbosity=1).run(paket)
    return sonuc.wasSuccessful()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=MOTOR_ADI)
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--yeniden", action="store_true")
    ap.add_argument("--qgis-yok", action="store_true")
    arg = ap.parse_args(argv)

    Y.klasorleri_olustur()
    log_yolu = gunluk_kur(Y.KLASORLER["kayit"])
    try:
        from osgeo import gdal

        gdal.UseExceptions()
    except Exception:
        pass
    bag = Baglam(Y.Parametreler())
    bag.surumler = {**ortam.surumler(), "motor": __version__}
    LOG.info("%s v%s | QGIS %s | GDAL %s", MOTOR_ADI, __version__, bag.surumler.get("qgis"), bag.surumler.get("gdal"))

    if arg.test:
        LOG.info("Birim testleri çalıştırılıyor...")
        if not testleri_calistir():
            LOG.error("Birim testleri başarısız; iş akışı durduruldu.")
            return 2

    from drenaj import (altyapi, crs_geometri, dem, haritalar, kalite, kararlilik, kesif, qgis_proje, rapor,
                        senaryolar, tablolar)

    temel = {}

    def a0():
        nonlocal temel
        temel.update(kesif.butunluk_temeli())
        kesif.calistir(bag)
        return BASARILI, f"{len(temel)} kaynak dosya SHA-256 ile kayıt altında"
    adim(bag, "1. Veri keşfi ve doğrulama", a0)

    def a1():
        crs_geometri.calisma_kopyalari(bag)
        crs_geometri.crs_denetimi(bag)
        crs_geometri.calisma_alani(bag)
        crs_geometri.altyapi_yukle(bag)
        crs_geometri.kapsama_alani(bag)
        return KISMEN, "CAD CRS (EPSG:5254) geçici varsayım; doğrulanamadı"
    adim(bag, "2. CRS ve geometri kontrolü", a1, "1. Veri keşfi ve doğrulama")

    def a2():
        d = dem.calistir(bag, yeniden=arg.yeniden)
        return BASARILI, (f"analiz alanı {d['alan_boyut'][0]}×{d['alan_boyut'][1]} hücre; "
                          f"{len(d['kirma_katmani'])} kırma yolu; katkı alanı NoData'ya değiyor" if d["katki_nodata_temas_hucre_90m"]
                          else f"{len(d['kirma_katmani'])} kırma yolu")
    adim(bag, "3. DEM ön işleme", a2, "2. CRS ve geometri kontrolü")

    def a3():
        senaryolar.calistir(bag)
        oz = bag.veri["senaryo_ozet"]
        return BASARILI, "; ".join(f"{r.senaryo}: {r.toplam_uzunluk_km:.1f} km" for r in oz.itertuples())
    adim(bag, "4. Drenaj senaryoları (0,5 / 2,5 / 5 ha)", a3, "3. DEM ön işleme")

    def a4():
        oz = bag.veri["senaryo_ozet"]
        kenar = oz["kenar_etkili_uzunluk_km"].max()
        return (KISMEN if kenar > 0 else BASARILI,
                f"maks. sıra {', '.join(str(x) for x in oz['maks_strahler'])}" +
                (f"; {kenar:.1f} km ana kolda katkı alanı eksik pafta nedeniyle kesik" if kenar > 0 else ""))
    adim(bag, "5. Strahler sınıflandırması", a4, "4. Drenaj senaryoları (0,5 / 2,5 / 5 ha)")

    def a5():
        altyapi.calistir(bag)
        return BASARILI, "yağmur suyu hatları, rögar, ızgara, olası menfez (4 hat)"
    adim(bag, "6a. Altyapı (yağmur suyu) karşılaştırması", a5, "4. Drenaj senaryoları (0,5 / 2,5 / 5 ha)")

    def a6():
        n = int((bag.veri["altyapi_sonuc"]["sinif"] == "kanalizasyon").sum())
        if n == 0:
            return VERI_BEKLIYOR, "kanalizasyon öğesi yok"
        return KISMEN, f"yalnızca {n} CAD parçası (GH1, KH3); asıl ağ 'Altyapılar' XREF'lerinde (eksik)"
    adim(bag, "6b. Kanalizasyon karşılaştırması", a6, "6a. Altyapı (yağmur suyu) karşılaştırması")

    def a7():
        oz = altyapi.bina_calistir(bag)
        if oz is None:
            return VERI_BEKLIYOR, f"bina verisi yok; modül hazır ({Y.BINA_KLASORU.relative_to(KOK)}/ klasörüne gpkg/shp eklenince çalışır)"
        return BASARILI, f"{int(oz['bina_sayisi'].iloc[0])} bina"
    adim(bag, "6c. Bina karşılaştırması", a7, "4. Drenaj senaryoları (0,5 / 2,5 / 5 ha)")

    def a8():
        kararlilik.calistir(bag)
        ek = bag.veri["kararlilik"].get("ekip")
        if ek is None:
            return KISMEN, "ekip senaryosu karşılaştırılamadı"
        return KISMEN, "model senaryoları kararlılığı tamam; ekip senaryoları özdeş (1/3 benzersiz), sınıf anlamı belirsiz"
    adim(bag, "7. Senaryo kararlılık analizi", a8, "6a. Altyapı (yağmur suyu) karşılaştırması")

    def a9():
        kalite.ag_denetimleri(bag)
        k = kalite.ozet(bag)
        return (HATA if k.get("KALDI") else BASARILI), f"{k}"
    adim(bag, "8. Kalite kontrol", a9, "4. Drenaj senaryoları (0,5 / 2,5 / 5 ha)")

    def a10():
        y1 = haritalar.haritalar(bag)
        y2 = haritalar.grafikler(bag)
        return BASARILI, f"{len(y1)//2} harita + {len(y2)//2} grafik (PNG+PDF, 300 DPI)"
    adim(bag, "9a. Haritalar ve grafikler", a10, "7. Senaryo kararlılık analizi")

    def a11():
        qgis_proje.geopackage_yaz(bag)
        if arg.qgis_yok:
            return KISMEN, "GeoPackage yazıldı; QGIS projesi istenmedi (--qgis-yok)"
        qgis_proje.proje_olustur(bag)
        return BASARILI, f"{qgis_proje.PROJE_ADI} + {qgis_proje.GPKG_ADI} + A3 yerleşim"
    adim(bag, "9b. QGIS projesi ve GeoPackage", a11, "7. Senaryo kararlılık analizi")

    def a12():
        if arg.qgis_yok:
            return ATLANDI, "--qgis-yok"
        ortam.qgis_uygulamasi()
        from qgis.core import QgsProject

        pr = QgsProject.instance()
        pr.clear()
        if not pr.read(str(Y.KLASORLER["qgis"] / qgis_proje.PROJE_ADI)):
            return HATA, "proje okunamadı"
        gecersiz = [l.name() for l in pr.mapLayers().values() if not l.isValid()]
        import geopandas as gpd

        uyumsuz = []
        for ad, S in bag.veri["senaryolar"].items():
            l = pr.mapLayersByName(f"Drenaj {S['esik_ha']:g} ha (Strahler)")
            if not l or l[0].featureCount() != len(S["gdf"]):
                uyumsuz.append(ad)
            elif l[0].crs().authid() != Y.ANALIZ_CRS:
                uyumsuz.append(f"{ad}-CRS")
        bag.kk("QGIS projesi yeniden açma", "GEÇTİ" if not gecersiz and not uyumsuz else "KALDI",
               f"{len(pr.mapLayers())} katman; geçersiz {len(gecersiz)}; sayım/CRS uyumsuz {len(uyumsuz)}",
               ", ".join(gecersiz + uyumsuz), "Çıktı")
        pr.clear()
        return (BASARILI if not gecersiz and not uyumsuz else HATA), f"{len(gecersiz)} geçersiz katman"
    adim(bag, "10. QGIS doğrulaması (proje yeniden açma)", a12, "9b. QGIS projesi ve GeoPackage")

    # bütünlük (orijinaller değişmedi mi)
    def a13():
        degisen = kalite.butunluk_denetimi(bag, temel, kesif.butunluk_temeli())
        return (BASARILI, "orijinal veriler ve mevcut QGIS projesi değişmedi") if not degisen else \
            (KISMEN, f"{len(degisen)} dosyada değişiklik (QGIS oturumu kaynaklı olabilir): {degisen[:3]}")
    adim(bag, "11. Orijinal veri bütünlüğü", a13, "1. Veri keşfi ve doğrulama")

    def a14():
        tablolar.yaz(bag)
        rapor.yaz(bag)
        return BASARILI, "CSV + Excel + akademik rapor (PDF)"
    adim(bag, "9c. Tablolar ve akademik rapor", a14, "7. Senaryo kararlılık analizi")
    try:  # adım durumlarının son hâli tablolara da yansısın
        tablolar.yaz(bag)
    except Exception:
        pass

    # ---------------------------------------------------------------- provenans
    bitis = _dt.datetime.now().isoformat(timespec="seconds")
    ciktilar = {}
    for p in sorted(Y.CIKTI.rglob("*")):
        if p.is_file() and "_calisma" not in p.parts and p.suffix not in (".log",):
            ciktilar[str(p.relative_to(KOK))] = {"sha256": sha256(p), "bayt": p.stat().st_size}
    env = bag.veri.get("envanter", {})
    provenans = {
        "motor": {"ad": MOTOR_ADI, "surum": __version__, "komut": " ".join(sys.argv)},
        "zaman": {"baslangic": bag.baslangic, "bitis": bitis},
        "ortam": ORTAM, "surumler": bag.surumler,
        "parametreler": vars(bag.parametreler),
        "crs": {"cad_varsayim": Y.CAD_CRS, "analiz": Y.ANALIZ_CRS, **bag.veri.get("crs", {})},
        "veri_kaynaklari": env,
        "butunluk_temeli_sha256": temel,
        "algoritmalar": [
            {"ad": "Wang & Liu (2006) çukur doldurma", "uygulama": "QGIS native:fillsinkswangliu", "surum": bag.surumler.get("qgis")},
            {"ad": "Seçici en düşük maliyetli kırma (Lindsay 2016 hibrit)", "uygulama": "drenaj.hidroloji.secici_kirma", "surum": __version__},
            {"ad": "D8 akış yönü (O'Callaghan & Mark 1984)", "uygulama": "drenaj.hidroloji.d8_yonleri", "surum": __version__},
            {"ad": "Akış birikimi (gerçek hücre alanı)", "uygulama": "drenaj.hidroloji.akis_birikimi", "surum": __version__},
            {"ad": "Strahler (1957)", "uygulama": "drenaj.hidroloji.strahler", "surum": __version__},
            {"ad": "Geometri işlemleri", "uygulama": "GEOS/shapely", "surum": bag.surumler.get("shapely")},
            {"ad": "Koordinat dönüşümü", "uygulama": "PROJ/pyproj", "surum": bag.surumler.get("proj")},
        ],
        "islem_kaydi": bag.islemler,
        "adimlar": [vars(a) for a in bag.adimlar],
        "kalite_kontrol": bag.kalite,
        "uyarilar": bag.uyarilar,
        "ciktilar": ciktilar,
        "log": str(log_yolu.relative_to(KOK)),
    }
    json_yaz(Y.KLASORLER["kayit"] / "provenans.json", provenans)
    json_yaz(Y.KLASORLER["kayit"] / "kalite_kontrol.json", bag.kalite)
    durum = {"basarili": [], "kismen": [], "veri_bekliyor": [], "hata_atlandi": []}
    for a in bag.adimlar:
        anahtar = {BASARILI: "basarili", KISMEN: "kismen", VERI_BEKLIYOR: "veri_bekliyor"}.get(a.durum, "hata_atlandi")
        durum[anahtar].append({"adim": a.ad, "aciklama": a.aciklama})
    durum["ekipten_beklenen_veriler"] = [{"veri": a, "aciklama": b, "konum": c} for a, b, c in Y.BEKLENEN_VERILER]
    json_yaz(Y.KLASORLER["kayit"] / "durum_raporu.json", durum)
    md = ["# İşlem Durum Raporu", f"_{bitis}_ · {MOTOR_ADI} v{__version__}", ""]
    for baslik, k in [("Başarılı", "basarili"), ("Kısmen tamamlanan", "kismen"), ("Veri bekleyen", "veri_bekliyor"),
                      ("Hata / atlanan", "hata_atlandi")]:
        md.append(f"## {baslik}")
        md += [f"- **{x['adim']}** — {x['aciklama']}" for x in durum[k]] or ["- (yok)"]
        md.append("")
    md.append("## Ekipten beklenen veriler")
    md += [f"- {x['veri']}: {x['aciklama']}" for x in durum["ekipten_beklenen_veriler"]]
    (Y.KLASORLER["kayit"] / "durum_raporu.md").write_text("\n".join(md), encoding="utf-8")

    LOG.info("═" * 70)
    LOG.info("ÖZET  (%s)", bitis)
    for a in bag.adimlar:
        LOG.info("  %-18s %-45s %s", a.durum, a.ad, a.aciklama[:90])
    LOG.info("Çıktılar: %s", Y.CIKTI)
    hata = any(a.durum == HATA for a in bag.adimlar)
    return 1 if hata else 0


if __name__ == "__main__":
    sys.exit(main())
