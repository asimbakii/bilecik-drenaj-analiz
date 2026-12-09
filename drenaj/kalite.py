"""Aşama 8 - Kalite kontrol.

Önceki aşamalarda toplanan denetimlere ek olarak:
* orijinal verilerin ve mevcut QGIS projesinin bütünlüğü (SHA-256 başlangıç = bitiş),
* çıktı akarsu geometrilerinin geçerliliği, CRS'i, sıfır uzunluk,
* vektör uzunluğu ↔ raster hücre sayısı tutarlılığı,
* Strahler bütünlüğü (mansaba doğru sıra azalmaz),
* altyapı öğelerinin DEM kapsamı içinde olması.
"""
from __future__ import annotations

import numpy as np

from . import yapilandirma as Y
from .kayit import Baglam


def ag_denetimleri(bag: Baglam) -> None:
    import shapely

    h = bag.veri["hidro"]
    alici = h["alici"]
    for ad, S in bag.veri["senaryolar"].items():
        g = S["gdf"]
        gecersiz = int((~g.is_valid).sum())
        sifir = int((g.length <= 0).sum())
        bag.kk(f"Akarsu geometrisi geçerli ({ad})", "GEÇTİ" if gecersiz == 0 and sifir == 0 else "KALDI",
               f"{len(g)} segment; geçersiz {gecersiz}, sıfır uzunluk {sifir}", "", "Çıktı")
        bag.kk(f"Akarsu CRS ({ad})", "GEÇTİ" if str(g.crs.to_epsg()) == Y.ANALIZ_CRS.split(":")[1] else "KALDI",
               g.crs.to_string(), "", "Çıktı")
        # Strahler monotonluğu (hücre)
        s = np.flatnonzero(S["akarsu"])
        r = alici[s]
        m = r >= 0
        dusus = int((S["sira"][r[m]] < S["sira"][s[m]]).sum())
        bag.kk(f"Strahler mansaba azalmaz ({ad})", "GEÇTİ" if dusus == 0 else "KALDI", dusus, "", "Hidroloji")
        # vektör uzunluğu ↔ hücre adımı
        pg = S["pencere_gdf"]
        pencere = h["pencere"].ravel()
        n_hucre = int((S["akarsu"] & pencere).sum())
        ort_adim = pg.length.sum() / max(n_hucre, 1)
        dx = abs(h["gt"][1])
        tamam = dx <= ort_adim <= dx * np.sqrt(2) + 1
        bag.kk(f"Vektör/raster tutarlılığı ({ad})", "GEÇTİ" if tamam else "UYARI",
               f"hücre başına {ort_adim:.1f} m", f"beklenen {dx:.0f}-{dx*np.sqrt(2):.1f} m (dik/köşegen)", "Çıktı")
    # altyapı DEM kapsamında mı
    alt = bag.veri["altyapi"]
    b = bag.veri["dem"]["alan_kapsam"]
    disarida = int((~alt.geometry.within(shapely.box(*b))).sum())
    bag.kk("Altyapı öğeleri analiz DEM'i içinde", "GEÇTİ" if disarida == 0 else "UYARI", disarida, "", "Kapsam")
    # kenar etkisi
    oz = bag.veri["senaryo_ozet"]
    for _, r in oz.iterrows():
        if r["kenar_etkili_uzunluk_km"] > 0:
            bag.kk(f"Kenar/NoData etkili akarsu ({r['senaryo']})", "UYARI", f"{r['kenar_etkili_uzunluk_km']:.2f} km",
                   "membası NoData/alan sınırına değen akarsu: katkı alanı ve Strahler sırası olduğundan küçük", "Hidroloji")


def butunluk_denetimi(bag: Baglam, temel: dict, son: dict) -> list:
    degisen = sorted(k for k in temel if temel.get(k) != son.get(k))
    eksik = sorted(k for k in temel if k not in son)
    yeni = sorted(k for k in son if k not in temel)
    bag.kk("Orijinal veri ve mevcut QGIS projesi değişmedi (SHA-256)",
           "GEÇTİ" if not degisen and not eksik else "KALDI",
           f"{len(temel)} dosya; değişen {len(degisen)}, silinen {len(eksik)}, yeni {len(yeni)}",
           ("; ".join(degisen[:5]) + (" — QGIS oturumu açık GeoPackage'lara yazmış olabilir" if degisen else "")), "Bütünlük")
    return degisen


def ozet(bag: Baglam) -> dict:
    import pandas as pd

    df = pd.DataFrame(bag.kalite)
    sayim = df["sonuc"].value_counts().to_dict() if len(df) else {}
    return {"toplam": len(df), **sayim}
