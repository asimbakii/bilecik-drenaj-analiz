"""Aşama 4b - Katkı alanı eşiğinin ampirik temeli: eğim-alan (S-A) analizi (V07).

Kanal başlangıcı için yaygın ölçüt, yerel eğim S ile memba katkı alanı A arasındaki
ilişkinin değişmesidir (Montgomery & Dietrich 1988, 1992; Tarboton ve ark. 1991):
tepe yamaçlarında S, A ile artar veya sabittir; akarsu kesiminde S = k_s · A^(−θ)
güç yasası geçerlidir (Flint 1974).

Yöntem
1. Eğim: koşullandırılmış DEM'de hücreden D8 alıcısına düşüş / mesafe. Koşullandırmada
   değişen (doldurulan/kırılan) ve kenar/NoData etkili hücreler dışlanır; S ≤ 0 dışlanır.
2. log10(A) eşit aralıklı kutulara bölünür; her kutuda medyan S (kutu başına ≥ n hücre).
3. Dönüm noktası (roll-over) A_r: medyan eğimin en büyük olduğu kutu; ıraksak tepe
   yamaçlarından yakınsak vadilere geçişi gösterir (Montgomery & Foufoula-Georgiou 1993).
4. A ≥ max(A_r, 3 hücre) kutularında tek doğru ile sürekli iki parçalı doğru
   (log S = a + b1·x + b2·max(x − x_c, 0)) karşılaştırılır; x_c ızgara aramasıyla bulunur.
   İki parçalı model ancak ΔBIC = BIC₁ − BIC₂ > 10 ise desteklenmiş sayılır
   (Kass & Raftery 1995). θ, akarsu kesimindeki eğim katsayısının −1 katıdır.
5. A_c için %95 güven aralığı: hücre düzeyinde bootstrap (yerine koyarak yeniden örnekleme).
"""
from __future__ import annotations

import math

import numpy as np

from . import hidroloji as H
from . import varsayimlar as V
from .kayit import LOG, Baglam


def yerel_egim(z: np.ndarray, alici: np.ndarray, yon: np.ndarray, dx: float, dy: float) -> np.ndarray:
    """D8 alıcısına doğru eğim (m/m); alıcısı olmayan hücreler NaN."""
    zf = z.ravel()
    s = np.full(zf.size, np.nan)
    m = alici >= 0
    k = yon.ravel()[m].astype(int)
    L = np.array([math.hypot(di * dy, dj * dx) for di, dj in H.YON_OFSET])[k]
    s[m] = (zf[m] - zf[alici[m]]) / L
    return s


def kutula(A: np.ndarray, S: np.ndarray, genislik: float, min_n: int):
    x = np.log10(A)
    kenar = np.arange(np.floor(x.min() / genislik) * genislik, x.max() + genislik, genislik)
    idx = np.digitize(x, kenar) - 1
    sira = np.argsort(idx, kind="stable")
    idx_s, S_s = idx[sira], S[sira]
    sinir = np.flatnonzero(np.r_[True, idx_s[1:] != idx_s[:-1], True])
    xc, med, q25, q75, n = [], [], [], [], []
    for a, b in zip(sinir[:-1], sinir[1:]):
        if b - a < min_n:
            continue
        q = np.percentile(S_s[a:b], [25, 50, 75])
        xc.append(kenar[idx_s[a]] + genislik / 2)
        q25.append(q[0]); med.append(q[1]); q75.append(q[2]); n.append(b - a)
    return np.array(xc), np.array(med), np.array(q25), np.array(q75), np.array(n)


def _bic(sse, n, k):
    return n * np.log(max(sse, 1e-300) / n) + k * np.log(n)


def parcali_uydur(x: np.ndarray, y: np.ndarray, adim: float = 0.02, min_nokta: int = 4):
    """Sürekli iki parçalı doğru: y = a + b1 x + b2 max(x - xc, 0). (xc, a, b1, b2, sse) döndürür."""
    en_iyi = None
    for xc in np.arange(x[min_nokta - 1], x[-min_nokta] + 1e-9, adim):
        X = np.c_[np.ones_like(x), x, np.maximum(x - xc, 0)]
        coef = np.linalg.lstsq(X, y, rcond=None)[0]
        sse = float(np.sum((X @ coef - y) ** 2))
        if en_iyi is None or sse < en_iyi[-1]:
            en_iyi = (float(xc), *map(float, coef), sse)
    return en_iyi


def _model(x, y):
    X1 = np.c_[np.ones_like(x), x]
    c1 = np.linalg.lstsq(X1, y, rcond=None)[0]
    sse1 = float(np.sum((X1 @ c1 - y) ** 2))
    xb, a, b1, b2, sse2 = parcali_uydur(x, y)
    dbic = _bic(sse1, len(x), 2) - _bic(sse2, len(x), 4)   # 2. model: a, b1, b2, xc
    return {"tek_egim": float(c1[1]), "tek_a": float(c1[0]), "xc": xb, "a": a, "b1": b1, "b2": b2,
            "sse1": sse1, "sse2": sse2, "dBIC": float(dbic)}


def egim_alan(z, z0, gec, yon, alici, acc, kenar_etki, dx, dy, genislik=0.1, min_n=30, bootstrap=200,
              tohum=20260101) -> dict:
    S = yerel_egim(z, alici, yon, dx, dy)
    degismemis = (np.abs(z - z0) < 0.01).ravel()
    m = gec.ravel() & degismemis & ~kenar_etki & np.isfinite(S) & (S > 0) & (acc > 0)
    A, Sm = acc[m], S[m]
    hucre = float(np.median(np.abs(dx * dy)))
    xc, med, q25, q75, n = kutula(A, Sm, genislik, min_n)
    i_r = int(np.argmax(med))
    xr = xc[i_r]
    alt = max(xr, np.log10(3 * hucre))
    sec = xc >= alt - 1e-9
    mdl = _model(xc[sec], np.log10(med[sec]))
    kirilma_var = mdl["dBIC"] > 10
    theta = -(mdl["b1"] + mdl["b2"]) if kirilma_var else -mdl["tek_egim"]
    rng = np.random.default_rng(tohum)
    kir = []
    for _ in range(bootstrap):
        i = rng.integers(0, A.size, A.size)
        bx, bm, *_r = kutula(A[i], Sm[i], genislik, min_n)
        s2 = bx >= alt - 1e-9
        if s2.sum() >= 8:
            kir.append(parcali_uydur(bx[s2], np.log10(bm[s2]))[0])
    kir = np.array(kir)
    return {"x": xc, "medyan_S": med, "q25_S": q25, "q75_S": q75, "n": n, "fit_maskesi": sec,
            "A_r_m2": float(10 ** xr), "S_r": float(med[i_r]), "A_c_m2": float(10 ** mdl["xc"]),
            "A_c_ga95_m2": (float(10 ** np.percentile(kir, 2.5)), float(10 ** np.percentile(kir, 97.5))) if len(kir) else (np.nan, np.nan),
            "kirilma_destekli": bool(kirilma_var), "dBIC": mdl["dBIC"], "theta": float(theta),
            "theta_ust": float(-(mdl["b1"] + mdl["b2"])), "theta_alt": float(-mdl["b1"]),
            "model": mdl, "hucre": int(m.sum()), "bootstrap_n": len(kir)}


def calistir(bag: Baglam) -> dict:
    import pandas as pd

    from .dem import _oku

    P = bag.parametreler
    h = bag.veri["hidro"]
    z0, _, _, _ = _oku(bag.veri["dem"]["alan"])
    r = egim_alan(h["z"], z0, h["gec"], h["yon"], h["alici"], h["acc"], h["kenar_etki"], h["gt"][1], abs(h["gt"][5]),
                  P.sa_kutu_log10, P.sa_min_hucre_kutu, P.sa_bootstrap)
    Ar, Ac = r["A_r_m2"] / 1e4, r["A_c_m2"] / 1e4
    lo, hi = (v / 1e4 for v in r["A_c_ga95_m2"])
    es = np.array(P.esikler_ha, float)
    ustte = bool(es.min() >= Ar)
    kirilma = (f"iki parçalı model destekleniyor (ΔBIC = {r['dBIC']:.1f}); kırılma A_c = {Ac:.2f} ha "
               f"(%95 GA {lo:.2f}–{hi:.2f} ha), θ kırılma öncesi {r['theta_alt']:.2f}, sonrası {r['theta_ust']:.2f}"
               if r["kirilma_destekli"] else
               f"roll-over sonrasında istatistiksel olarak desteklenen bir kırılma yok (ΔBIC = {r['dBIC']:.1f} ≤ 10); "
               f"tek güç yasası θ = {r['theta']:.2f}")
    durum = V.SECIM
    V.guncelle(bag, "V07", durum,
               f"{r['hucre']:,} hücrede eğim-alan ilişkisinin dönüm noktası (yamaç → vadi geçişi) A_r = {Ar:.2f} ha "
               f"(≈{Ar*1e4/float(h['ort_hucre_m2']):.0f} hücre); {kirilma}. Tüm senaryo eşikleri ({', '.join(f'{x:g}' for x in es)} ha) "
               f"A_r'nin {'üzerindedir, yani yakınsak vadi kesiminde kalır' if ustte else 'altına inmektedir'}. 30 m DEM, A_r'nin "
               f"çözünürlük sınırına yakın olması nedeniyle tek bir kanal başlangıç eşiğini ayırt etmeye yetmez; eşikler bu nedenle "
               f"yöntemsel seçim olarak kalır ve üç senaryo ile duyarlılık raporlanır.",
               A_r_ha=Ar, A_c_ha=Ac, A_c_ga95_alt_ha=lo, A_c_ga95_ust_ha=hi, dBIC=r["dBIC"], theta=r["theta"],
               kirilma_destekli=r["kirilma_destekli"], hucre=r["hucre"])
    bag.kk("Eğim-alan dönüm noktası (yamaç→vadi)", "BİLGİ", f"A_r = {Ar:.2f} ha; ΔBIC = {r['dBIC']:.1f}",
           f"θ = {r['theta']:.2f}; kırılma {'destekli' if r['kirilma_destekli'] else 'desteklenmiyor'}", "Hidroloji")
    bag.islem("Eğim-alan analizi (roll-over + iki parçalı log-log regresyon, BIC, bootstrap)", hucre=r["hucre"],
              kutu=len(r["x"]), kutu_log10=P.sa_kutu_log10, bootstrap=r["bootstrap_n"])
    tablo = pd.DataFrame({"log10_A_m2": r["x"], "A_ha": 10 ** r["x"] / 1e4, "medyan_egim": r["medyan_S"],
                          "q25_egim": r["q25_S"], "q75_egim": r["q75_S"], "hucre": r["n"], "uydurmada": r["fit_maskesi"]})
    ozet = pd.DataFrame([{"A_r_ha": Ar, "S_r": r["S_r"], "A_c_ha": Ac, "A_c_ga95_alt_ha": lo, "A_c_ga95_ust_ha": hi,
                          "dBIC": r["dBIC"], "kirilma_destekli": r["kirilma_destekli"], "theta": r["theta"],
                          "theta_kirilma_oncesi": r["theta_alt"], "theta_kirilma_sonrasi": r["theta_ust"],
                          "hucre": r["hucre"], "kutu": len(r["x"]), "bootstrap": r["bootstrap_n"]}])
    LOG.info("Eğim-alan: A_r = %.2f ha, A_c = %.2f ha, ΔBIC = %.1f, θ = %.2f", Ar, Ac, r["dBIC"], r["theta"])
    bag.veri["egim_alan"] = {**r, "tablo": tablo, "ozet": ozet}
    return bag.veri["egim_alan"]
