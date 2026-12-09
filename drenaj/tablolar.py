"""Aşama 9a - CSV ve Excel çıktıları."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from . import yapilandirma as Y
from .kayit import LOG, Baglam

SUTUN_ADLARI = {
    "senaryo": "Senaryo", "esik_ha": "Eşik (ha)", "esik_m2": "Eşik (m²)",
    "esik_hucre_esdeger": "Eşik (hücre eşdeğeri)", "ortalama_hucre_alani_m2": "Ort. gerçek hücre alanı (m²)",
    "segment_sayisi": "Segment sayısı", "toplam_uzunluk_km": "Toplam uzunluk (km)",
    "drenaj_yogunlugu_km_km2": "Drenaj yoğunluğu (km/km²)", "maks_strahler": "Maks. Strahler",
}


def _tablolar(bag: Baglam) -> dict:
    import pandas as pd

    T: dict = {}
    T["senaryo_istatistikleri"] = bag.veri["senaryo_ozet"]
    T["strahler_uzunluklari"] = bag.veri["strahler_ozet"]
    T["catallanma_oranlari"] = bag.veri["catallanma"]
    alt = bag.veri.get("altyapi_ozet")
    if alt is not None:
        T["altyapi_yakinlik_kesisim"] = alt.round(3)
        oge = bag.veri["altyapi_sonuc"].drop(columns="geometry").copy()
        T["altyapi_oge_bazinda"] = oge.round(3)
        kes = bag.veri["kesisimler"]
        if len(kes):
            k = kes.drop(columns="geometry").copy()
            k["x"] = kes.geometry.x.round(3)
            k["y"] = kes.geometry.y.round(3)
            T["kesisim_noktalari"] = k.round(3)
        T["akim_yolu_altyapi_karsilanma"] = bag.veri["akim_altyapi_ozet"].round(3)
    kar = bag.veri.get("kararlilik", {})
    if kar:
        T["kararlilik_oge"] = kar["oge_kararlilik"]
        T["kararlilik_mesafe_duyarlilik"] = kar["mesafe_duyarliligi"].round(3)
        T["kararlilik_strahler_kaymasi"] = kar["strahler_kaymasi"].round(3)
        if kar.get("yontem_duyarliligi") is not None:
            T["kararlilik_dem_yontemi"] = kar["yontem_duyarliligi"].round(4)
        if kar.get("ekip") and kar["ekip"].get("ozet") is not None:
            T["ekip_senaryosu_karsilastirma"] = kar["ekip"]["ozet"].round(3)
            if kar["ekip"].get("capraz") is not None:
                T["ekip_sinif_strahler_capraz"] = kar["ekip"]["capraz"]
    # drenaj segmentleri (öznitelik)
    seg = []
    for ad, S in bag.veri["senaryolar"].items():
        g = S["gdf"].drop(columns="geometry").copy()
        seg.append(g)
    T["drenaj_segmentleri"] = pd.concat(seg, ignore_index=True).round(3)
    if bag.veri.get("bina_ozet") is not None:
        T["bina_karsilastirma"] = bag.veri["bina_ozet"]
    kirma = bag.veri["dem"].get("kirma_katmani")
    if kirma is not None and len(kirma):
        T["dem_kirma_yollari"] = kirma.drop(columns="geometry").round(3)
    T["altyapi_geometri_denetimi"] = bag.veri["altyapi_kk"]
    # --- v2: varsayım kaydı, doğrulama testleri, eşik temeli, maruziyet, boru envanteri
    from . import varsayimlar as V

    T["varsayim_kaydi"] = V.tablo(bag)
    ct = bag.veri.get("crs_testi") or {}
    if ct.get("hipotezler") is not None:
        T["crs_hipotez_testi"] = ct["hipotezler"].round(4)
        T["crs_artik_kayma_izgarasi"] = ct["kayma"].round(4)
    if ct.get("plan"):
        T["plan_siniri_ozdesligi"] = pd.DataFrame([ct["plan"]])
    if bag.veri.get("dusey_datum"):
        T["dusey_datum_testi"] = bag.veri["dusey_datum"]["tablo"].round(3)
    if bag.veri.get("jeoit_duyarlilik"):
        T["jeoit_duyarliligi"] = bag.veri["jeoit_duyarlilik"]["tablo"].round(5)
    if bag.veri.get("kirma_duyarlilik") is not None:
        T["kirma_derinligi_duyarliligi"] = bag.veri["kirma_duyarlilik"].round(4)
    if bag.veri.get("egim_alan"):
        T["egim_alan_kutulari"] = bag.veri["egim_alan"]["tablo"].round(5)
        T["egim_alan_ozet"] = bag.veri["egim_alan"]["ozet"].round(4)
    if kar and kar.get("esik_duyarliligi") is not None:
        T["kararlilik_esik_duyarliligi"] = kar["esik_duyarliligi"].round(2)
    if bag.veri.get("bina_sonuc") is not None:
        T["bina_oge_bazinda"] = bag.veri["bina_sonuc"].drop(columns="geometry").round(3)
    if bag.veri.get("tesis_ozet") is not None:
        T["kritik_tesis_ozet"] = bag.veri["tesis_ozet"].round(2)
        T["kritik_tesis_oge_bazinda"] = bag.veri["tesis_sonuc"].drop(columns="geometry").round(2)
    if bag.veri.get("yol_kesisim") is not None:
        g = bag.veri["yol_kesisim"]
        k = g.drop(columns="geometry").copy()
        k["x"], k["y"] = g.geometry.x.round(2), g.geometry.y.round(2)
        T["yol_akim_kesisimleri"] = k.round(3)
        T["yol_akim_kesisim_ozet"] = bag.veri["yol_kesisim_ozet"].round(2)
    if bag.veri.get("kentsel_gerceklik") is not None:
        T["kentsel_gerceklik"] = bag.veri["kentsel_gerceklik"].round(3)
    if bag.veri.get("boru_sonuc") is not None:
        T["boru_envanteri_analiz"] = bag.veri["boru_sonuc"].drop(columns="geometry").round(3)
        bo = bag.veri["boru_ozet"]
        if bo.get("cap") is not None:
            T["boru_cap_ozet"] = bo["cap"].round(3)
        T["boru_kontrol"] = pd.DataFrame([{"olcum": k_, "deger": v} for k_, v in
                                          {**bo["kontrol"], **bo["iliski"], "boru_cad_eslesme_yuzde": bo["boru_cad_yuzde"],
                                           "cad_karsilanma_yuzde": bo["cad_karsilanma_yuzde"]}.items()])
    T["kalite_kontrol"] = pd.DataFrame(bag.kalite).astype({"deger": str})
    p = bag.parametreler
    T["parametreler"] = pd.DataFrame([{"parametre": k, "deger": str(v)} for k, v in vars(p).items()] +
                                     [{"parametre": "CAD_CRS (V01 testiyle seçilen)", "deger": bag.veri.get("cad_crs", Y.CAD_CRS)},
                                      {"parametre": "ANALIZ_CRS", "deger": Y.ANALIZ_CRS}])
    T["adim_durumlari"] = pd.DataFrame([{"adim": a.ad, "durum": a.durum, "aciklama": a.aciklama,
                                         "sure_s": round(a.sure_s, 2)} for a in bag.adimlar])
    return T


def yaz(bag: Baglam) -> dict:
    import pandas as pd

    klasor = Y.KLASORLER["tablo"]
    T = _tablolar(bag)
    yollar = {}
    for ad, df in T.items():
        yol = klasor / f"{ad}.csv"
        df.to_csv(yol, index=False, encoding="utf-8-sig")
        yollar[ad] = yol
    xlsx = klasor / "Bilecik_Drenaj_Analiz_Tablolari.xlsx"
    try:
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter

        with pd.ExcelWriter(xlsx, engine="openpyxl") as w:
            icindekiler = pd.DataFrame({"sayfa": [a[:31] for a in T], "satir_sayisi": [len(d) for d in T.values()]})
            icindekiler.to_excel(w, sheet_name="icindekiler", index=False)
            for ad, df in T.items():
                df.to_excel(w, sheet_name=ad[:31], index=False)
            for ws in w.book.worksheets:
                ws.freeze_panes = "A2"
                for c in ws[1]:
                    c.font = Font(bold=True, color="FFFFFF")
                    c.fill = PatternFill("solid", fgColor="1F4E79")
                    c.alignment = Alignment(wrap_text=True, vertical="center")
                for i, col in enumerate(ws.columns, 1):
                    uz = max((len(str(c.value)) for c in list(col)[:200] if c.value is not None), default=8)
                    ws.column_dimensions[get_column_letter(i)].width = min(max(10, uz + 2), 60)
        yollar["xlsx"] = xlsx
    except ImportError as e:
        bag.uyar(f"Excel yazılamadı (openpyxl yok): {e}; CSV'ler üretildi")
    LOG.info("Tablolar: %d CSV + %s", len(T), xlsx.name if xlsx.exists() else "Excel yok")
    bag.veri["tablo_yollari"] = yollar
    return yollar
