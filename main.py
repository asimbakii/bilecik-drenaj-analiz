#!/usr/bin/env python3
"""Bilecik Drenaj Analiz Motoru - tek komutla uçtan uca iş akışı.

Kullanım (QGIS'in Python'u ile):
    macOS  : /Applications/QGIS.app/Contents/MacOS/python main.py
    Windows: "C:\\Program Files\\QGIS 3.44\\bin\\python-qgis.bat" main.py

Seçenekler:
    --test       Önce birim testlerini çalıştır (başarısızsa dur)
    --yeniden    DEM önbelleğini yok say, ön işlemeyi baştan yap
    --qgis-yok   QGIS projesi/yerleşimi üretme (yalnızca GeoPackage + tablolar + harita + rapor)
    --proje-koku veriler/ ve ciktilar/ klasörlerini içeren kök (varsayılan: kod klasörü)

Akış: veri keşfi → doğrulama verileri → CRS hipotez testi → DEM ön işleme ve DEM
varsayımları → 0,5/2,5/5 ha senaryolar → eşik temeli ve duyarlılık → Strahler →
altyapı/kanalizasyon/bina/tesis/boru karşılaştırması → kararlılık → kalite kontrol →
varsayım kaydı ve akademik çıktılar → QGIS doğrulaması. Tüm çıktılar ``ciktilar/``.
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

# --proje-koku, yapılandırma içe aktarılmadan önce ortam değişkenine yazılır
for _i, _a in enumerate(sys.argv):
    if _a == "--proje-koku" and _i + 1 < len(sys.argv):
        import os as _os

        _os.environ["DRENAJ_PROJE_KOKU"] = str(Path(sys.argv[_i + 1]).resolve())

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
    ap.add_argument("--proje-koku", default=None,
                    help="veriler/ ve ciktilar/ klasörlerini içeren kök (varsayılan: kod klasörü)")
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

    from drenaj import (altyapi, crs_geometri, dem, dogrulama, ek_veri, esik_analizi, haritalar, kalite, kararlilik,
                        kesif, maruziyet, qgis_proje, rapor, senaryolar, tablolar)
    from drenaj import varsayimlar as V

    bag.veri["varsayimlar"] = V.varsayilan_kayit()
    temel = {}
    S2 = "2. CRS ve geometri kontrolü"
    S4 = "4. Drenaj senaryoları (0,5 / 2,5 / 5 ha)"
    S6 = "6a. Altyapı (yağmur suyu) karşılaştırması"

    def a0():
        nonlocal temel
        temel.update(kesif.butunluk_temeli())
        kesif.calistir(bag)
        return BASARILI, f"{len(temel)} kaynak dosya SHA-256 ile kayıt altında"
    adim(bag, "1. Veri keşfi ve doğrulama", a0)

    def a1b():
        crs_geometri.calisma_kopyalari(bag)
        crs_geometri.calisma_alani(bag)
        n = ek_veri.ncz_yukle(bag)
        o = ek_veri.osm_yukle(bag)
        b = ek_veri.borular_yukle(bag)
        eksik = [a for a, x in [("Netcad bina", n), ("OSM", o), ("boru envanteri", b), ("jeoit", ek_veri.jeoit_yolu())]
                 if x is None]
        return (KISMEN, f"eksik: {', '.join(eksik)}") if eksik else \
            (BASARILI, f"{len(n['bina'])} bina, {len(o.get('yol', []))} OSM yolu, {len(b)} boru, EGM2008 jeoit")
    adim(bag, "2a. Doğrulama ve maruziyet verileri (Netcad, OSM, boru, jeoit)", a1b, "1. Veri keşfi ve doğrulama")

    def a1():
        r = dogrulama.plan_ve_crs_testi(bag)
        if bag.veri.get("cad_crs", Y.CAD_CRS) != Y.CAD_CRS:
            crs_geometri.calisma_alani(bag)
        crs_geometri.crs_denetimi(bag)
        crs_geometri.altyapi_yukle(bag)
        crs_geometri.kapsama_alani(bag)
        dogrulama.datum_donemi(bag) if "dem" in bag.veri else None
        v = bag.veri["varsayimlar"]["V01"]
        return (BASARILI if v.durum == V.DOGRULANDI else KISMEN), f"CAD CRS {r['secilen']}: {v.durum} (V01)"
    adim(bag, S2, a1, "2a. Doğrulama ve maruziyet verileri (Netcad, OSM, boru, jeoit)")

    def a2():
        d = dem.calistir(bag, yeniden=arg.yeniden)
        dogrulama.datum_donemi(bag)
        dogrulama.dem_kaynak_testi(bag)
        dogrulama.dusey_datum_testi(bag)
        v3, v5 = bag.veri["varsayimlar"]["V03"], bag.veri["varsayimlar"]["V05"]
        return BASARILI, (f"analiz alanı {d['alan_boyut'][0]}×{d['alan_boyut'][1]} hücre; {len(d['kirma_katmani'])} kırma yolu; "
                          f"düşey datum {v3.durum} (V03); kaynak sadakati {v5.durum} (V05)")
    adim(bag, "3. DEM ön işleme ve DEM varsayımları", a2, S2)

    def a3():
        senaryolar.calistir(bag)
        oz = bag.veri["senaryo_ozet"]
        return BASARILI, "; ".join(f"{r.senaryo}: {r.toplam_uzunluk_km:.1f} km" for r in oz.itertuples())
    adim(bag, S4, a3, "3. DEM ön işleme ve DEM varsayımları")

    def a3b():
        esik_analizi.calistir(bag)
        dogrulama.jeoit_duyarliligi(bag)
        dogrulama.kirma_duyarliligi(bag)
        ea = bag.veri["egim_alan"]
        vv = bag.veri["varsayimlar"]
        return BASARILI, (f"eğim-alan A_r = {ea['A_r_m2']/1e4:.2f} ha, ΔBIC = {ea['dBIC']:.1f}; jeoit {vv['V04'].durum}; "
                          f"kırma min Jaccard {bag.veri['kirma_duyarlilik']['jaccard'].min():.3f}")
    adim(bag, "4b. Eşik temeli ve duyarlılık (eğim-alan, jeoit, kırma)", a3b, S4)

    def a4():
        oz = bag.veri["senaryo_ozet"]
        kenar = oz["kenar_etkili_uzunluk_km"].max()
        return (KISMEN if kenar > 0 else BASARILI,
                f"maks. sıra {', '.join(str(x) for x in oz['maks_strahler'])}" +
                (f"; {kenar:.1f} km ana kolda katkı alanı eksik pafta nedeniyle kesik (V09)" if kenar > 0 else ""))
    adim(bag, "5. Strahler sınıflandırması", a4, S4)

    def a5():
        altyapi.calistir(bag)
        alt = bag.veri["altyapi_sonuc"]
        return BASARILI, f"{alt['hat'].nunique()} hat; " + ", ".join(
            f"{Y.SINIF_ADLARI[s]} {n}" for s, n in alt["sinif"].value_counts().items())
    adim(bag, S6, a5, S4)

    def a6():
        alt = bag.veri["altyapi_sonuc"]
        k = alt[alt["sinif"] == "kanalizasyon"]
        if not len(k):
            return VERI_BEKLIYOR, "kanalizasyon öğesi yok"
        return KISMEN, (f"yalnızca {len(k)} CAD parçası ({', '.join(sorted(k['hat'].unique()))}); "
                        "asıl ağ 'Altyapılar' XREF'lerinde (eksik)")
    adim(bag, "6b. Kanalizasyon karşılaştırması", a6, S6)

    def a7():
        oz = maruziyet.bina(bag)
        if oz is None:
            return VERI_BEKLIYOR, "bina verisi yok (veriler/bina/*.NCZ)"
        r = oz.iloc[min(1, len(oz) - 1)]
        return BASARILI, (f"{int(r['bina_sayisi'])} bina; {r['senaryo']}: {int(r['akim_yolu_kesen_bina'])} bina akım yolu ile "
                          f"kesişiyor, {int(r['bina_30m_ici'])} bina ≤30 m")
    adim(bag, "6c. Bina maruziyeti", a7, S4)

    def a7b():
        t = maruziyet.kritik_tesisler(bag)
        y = maruziyet.yol_kesisimleri(bag)
        g = maruziyet.kentsel_gerceklik(bag)
        maruziyet.menfez_testi(bag)
        if t is None and y is None:
            return VERI_BEKLIYOR, "OSM/Netcad tesis verisi yok"
        n_t = len(bag.veri.get("tesis_sonuc", []))
        n_y = bag.veri["yol_kesisim"].groupby("senaryo").size().to_dict() if y is not None else {}
        return BASARILI, f"{n_t} kritik tesis; yol × akım yolu kesişimi {n_y}"
    adim(bag, "6d. Kritik tesis, yol kesişimi ve kentsel gerçekçilik", a7b, S6)

    def a7c():
        r = maruziyet.borular(bag)
        if r is None:
            return VERI_BEKLIYOR, "boru envanteri yok"
        il = r["iliski"]
        return BASARILI, (f"envanterin %{r['boru_cad_yuzde']:.0f}'i CAD yağmur suyu hattıyla örtüşüyor; çap ↔ katkı alanı "
                          f"ρ = {il.get('rho_cap_katki', float('nan')):.2f}")
    adim(bag, "6e. Boru envanteri", a7c, S6)

    def a8():
        kararlilik.calistir(bag)
        v12 = bag.veri["varsayimlar"]["V12"]
        return KISMEN if v12.durum != V.DOGRULANDI else BASARILI, f"model senaryoları tamam; ekip senaryoları: {v12.durum} (V12)"
    adim(bag, "7. Senaryo kararlılık analizi", a8, S6)

    def a9():
        kalite.ag_denetimleri(bag)
        k = kalite.ozet(bag)
        return (HATA if k.get("KALDI") else BASARILI), f"{k}"
    adim(bag, "8. Kalite kontrol", a9, S4)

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
            ciktilar[str(p.relative_to(Y.PROJE_KOKU))] = {"sha256": sha256(p), "bayt": p.stat().st_size}
    env = bag.veri.get("envanter", {})
    provenans = {
        "motor": {"ad": MOTOR_ADI, "surum": __version__, "komut": " ".join(sys.argv)},
        "zaman": {"baslangic": bag.baslangic, "bitis": bitis},
        "ortam": ORTAM, "surumler": bag.surumler,
        "parametreler": vars(bag.parametreler),
        "crs": {"cad_beklenen": Y.CAD_CRS, "cad_secilen": bag.veri.get("cad_crs"), "analiz": Y.ANALIZ_CRS, **bag.veri.get("crs", {})},
        "veri_kaynaklari": env,
        "butunluk_temeli_sha256": temel,
        "algoritmalar": [
            {"ad": "Wang & Liu (2006) çukur doldurma", "uygulama": "QGIS native:fillsinkswangliu", "surum": bag.surumler.get("qgis")},
            {"ad": "Seçici en düşük maliyetli kırma (Lindsay 2016 hibrit)", "uygulama": "drenaj.hidroloji.secici_kirma", "surum": __version__},
            {"ad": "D8 akış yönü (O'Callaghan & Mark 1984)", "uygulama": "drenaj.hidroloji.d8_yonleri", "surum": __version__},
            {"ad": "Akış birikimi (gerçek hücre alanı)", "uygulama": "drenaj.hidroloji.akis_birikimi", "surum": __version__},
            {"ad": "Strahler (1957)", "uygulama": "drenaj.hidroloji.strahler", "surum": __version__},
            {"ad": "Netcad NCZ okuyucu (tersine mühendislik)", "uygulama": "drenaj.netcad_ncz", "surum": __version__},
            {"ad": "Eğim-alan analizi (roll-over, iki parçalı regresyon, BIC, bootstrap)", "uygulama": "drenaj.esik_analizi", "surum": __version__},
            {"ad": "Varsayım sınamaları V01-V18", "uygulama": "drenaj.dogrulama / drenaj.varsayimlar", "surum": __version__},
            {"ad": "Geometri işlemleri", "uygulama": "GEOS/shapely", "surum": bag.surumler.get("shapely")},
            {"ad": "Koordinat dönüşümü", "uygulama": "PROJ/pyproj", "surum": bag.surumler.get("proj")},
        ],
        "islem_kaydi": bag.islemler,
        "adimlar": [vars(a) for a in bag.adimlar],
        "kalite_kontrol": bag.kalite,
        "varsayimlar": V.sozluk(bag),
        "ek_veri_kaynaklari": {"netcad": (bag.veri.get("ncz") or {}).get("dosyalar"),
                               "osm": (bag.veri.get("osm") or {}).get("meta")},
        "uyarilar": bag.uyarilar,
        "ciktilar": ciktilar,
        "log": str(log_yolu.relative_to(Y.PROJE_KOKU)),
    }
    json_yaz(Y.KLASORLER["kayit"] / "provenans.json", provenans)
    json_yaz(Y.KLASORLER["kayit"] / "kalite_kontrol.json", bag.kalite)
    durum = {"basarili": [], "kismen": [], "veri_bekliyor": [], "hata_atlandi": []}
    for a in bag.adimlar:
        anahtar = {BASARILI: "basarili", KISMEN: "kismen", VERI_BEKLIYOR: "veri_bekliyor"}.get(a.durum, "hata_atlandi")
        durum[anahtar].append({"adim": a.ad, "aciklama": a.aciklama})
    json_yaz(Y.KLASORLER["kayit"] / "varsayim_kaydi.json", V.sozluk(bag))
    durum["varsayimlar"] = [{"kod": v["kod"], "konu": v["konu"], "durum": v["durum"]} for v in V.sozluk(bag)]
    durum["ekipten_beklenen_veriler"] = [{"veri": a, "aciklama": b, "konum": c} for a, b, c in Y.BEKLENEN_VERILER]
    json_yaz(Y.KLASORLER["kayit"] / "durum_raporu.json", durum)
    md = ["# İşlem Durum Raporu", f"_{bitis}_ · {MOTOR_ADI} v{__version__}", ""]
    for baslik, k in [("Başarılı", "basarili"), ("Kısmen tamamlanan", "kismen"), ("Veri bekleyen", "veri_bekliyor"),
                      ("Hata / atlanan", "hata_atlandi")]:
        md.append(f"## {baslik}")
        md += [f"- **{x['adim']}** — {x['aciklama']}" for x in durum[k]] or ["- (yok)"]
        md.append("")
    md.append("## Varsayım kaydı")
    md += [f"- **{x['kod']} {x['konu']}** — {x['durum']}" for x in durum["varsayimlar"]]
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
