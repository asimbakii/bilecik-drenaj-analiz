"""Çekirdek hidroloji algoritmaları (saf numpy; birim testlidir).

- D8 akış yönü (O'Callaghan & Mark, 1984): en dik iniş, köşegen mesafe √(dx²+dy²).
- Topolojik sıralama: Kahn algoritmasının toplu (batch) vektörel uygulaması.
- Akış birikimi: hücre başına GERÇEK (elipsoidal) hücre alanı ağırlıklı, m².
- Strahler (1957) akarsu sıralaması.
- Akarsu bağlantılarının (link) vektörleştirilmesi.

Yön kodları QGIS Wang & Liu çıktısıyla aynıdır: 0=K, 1=KD, 2=D, 3=GD, 4=G, 5=GB, 6=B, 7=KB.
"""
from __future__ import annotations

import math

import numpy as np

YON_OFSET = np.array([(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)], dtype=np.int64)


def d8_yonleri(z: np.ndarray, gecerli: np.ndarray, dx: float, dy: float) -> np.ndarray:
    """Her hücre için D8 yön kodu (0-7); alçak komşusu olmayan/geçersiz hücreler -1."""
    nr, nc = z.shape
    zp = np.pad(z.astype(np.float64), 1, constant_values=np.nan)
    vp = np.pad(gecerli, 1, constant_values=False)
    en_iyi = np.zeros(z.shape, dtype=np.float64)
    yon = np.full(z.shape, -1, dtype=np.int8)
    zc = z.astype(np.float64)
    for k, (di, dj) in enumerate(YON_OFSET):
        mesafe = math.hypot(di * dy, dj * dx)
        zn = zp[1 + di:1 + di + nr, 1 + dj:1 + dj + nc]
        vn = vp[1 + di:1 + di + nr, 1 + dj:1 + dj + nc]
        with np.errstate(invalid="ignore"):
            egim = (zc - zn) / mesafe
        egim[~vn] = -np.inf
        m = egim > en_iyi
        en_iyi[m] = egim[m]
        yon[m] = k
    yon[~gecerli] = -1
    return yon


def alici_indeksleri(yon: np.ndarray) -> np.ndarray:
    """Yön kodlarından düz (flat) alıcı hücre indeksi; çıkış/geçersiz = -1."""
    nr, nc = yon.shape
    ii, jj = np.indices(yon.shape)
    alici = np.full(yon.size, -1, dtype=np.int64)
    m = yon >= 0
    k = yon[m].astype(np.int64)
    ri = ii[m] + YON_OFSET[k, 0]
    rj = jj[m] + YON_OFSET[k, 1]
    alici[np.flatnonzero(m)] = ri * nc + rj
    return alici


def topolojik_siralama(alici: np.ndarray, gecerli_duz: np.ndarray) -> list[np.ndarray]:
    """Membadan mansaba toplu sıralama. Her eleman, tüm vericileri önceki
    elemanlarda bulunan hücrelerin kümesidir."""
    n = alici.size
    var = alici >= 0
    giris = np.bincount(alici[var], minlength=n).astype(np.int32)
    on = np.flatnonzero(gecerli_duz & (giris == 0))
    cepheler: list[np.ndarray] = []
    while on.size:
        cepheler.append(on)
        r = alici[on]
        r = r[r >= 0]
        if r.size == 0:
            break
        ur, sayi = np.unique(r, return_counts=True)
        giris[ur] -= sayi.astype(np.int32)
        on = ur[giris[ur] == 0]
    return cepheler


def akis_birikimi(alici: np.ndarray, cepheler: list[np.ndarray], agirlik: np.ndarray) -> np.ndarray:
    """Hücrenin kendisi dahil memba katkı toplamı (ağırlık birimiyle, ör. m²)."""
    acc = agirlik.astype(np.float64).ravel().copy()
    for on in cepheler:
        r = alici[on]
        m = r >= 0
        if m.any():
            np.add.at(acc, r[m], acc[on[m]])
    return acc


def mansaba_yay_or(alici: np.ndarray, cepheler: list[np.ndarray], bayrak: np.ndarray) -> np.ndarray:
    """Boolean bayrağı mansaba yayar (ör. 'membası alan kenarına/NoData'ya değiyor')."""
    b = bayrak.ravel().astype(np.uint8).copy()
    for on in cepheler:
        r = alici[on]
        m = r >= 0
        if m.any():
            np.maximum.at(b, r[m], b[on[m]])
    return b.astype(bool)


def membaya_yay_or(alici: np.ndarray, cepheler: list[np.ndarray], hedef: np.ndarray) -> np.ndarray:
    """Hedef hücrelere akan tüm hücreler (katkı alanı maskesi)."""
    b = hedef.ravel().astype(bool).copy()
    for on in reversed(cepheler):
        r = alici[on]
        m = r >= 0
        if m.any():
            b[on[m]] |= b[r[m]]
    return b


def strahler(alici: np.ndarray, cepheler: list[np.ndarray], akarsu: np.ndarray) -> np.ndarray:
    """Strahler sırası (akarsu olmayan hücreler 0)."""
    n = alici.size
    akarsu = akarsu.ravel()
    sira = np.zeros(n, dtype=np.int16)
    en_buyuk = np.zeros(n, dtype=np.int16)
    sayac = np.zeros(n, dtype=np.int16)
    for on in cepheler:
        f = on[akarsu[on]]
        if f.size == 0:
            continue
        o = np.where(en_buyuk[f] == 0, 1, en_buyuk[f] + (sayac[f] >= 2)).astype(np.int16)
        sira[f] = o
        r = alici[f]
        m = r >= 0
        r, o = r[m], o[m]
        if r.size == 0:
            continue
        m2 = akarsu[r]          # alıcı akarsu olmalı (birikim monoton artar)
        r, o = r[m2], o[m2]
        if r.size == 0:
            continue
        idx = np.lexsort((-o, r))
        rs, os_ = r[idx], o[idx]
        ilk = np.r_[True, rs[1:] != rs[:-1]]
        ur = rs[ilk]
        bm = os_[ilk]
        grup = np.cumsum(ilk) - 1
        esit = (os_ == bm[grup]).astype(np.int64)
        bc = np.bincount(grup, weights=esit).astype(np.int16)
        mevcut = en_buyuk[ur]
        c = sayac[ur]
        buyuk = bm > mevcut
        esitm = bm == mevcut
        en_buyuk[ur] = np.where(buyuk, bm, mevcut)
        sayac[ur] = np.where(buyuk, bc, np.where(esitm, c + bc, c))
    return sira


def akarsu_baglantilari(alici: np.ndarray, akarsu: np.ndarray, sira: np.ndarray,
                        pencere: np.ndarray | None = None) -> list[dict]:
    """Akarsu hücrelerini bağlantılara (link) böler.

    Bağlantı; bir kaynaktan (akarsu vericisi 0) veya kavşaktan (akarsu vericisi ≥2)
    başlar, bir sonraki kavşağa (dahil) veya çıkışa kadar devam eder. ``pencere``
    verilirse yalnızca penceredeki başlangıçlar izlenir ve pencere dışına
    çıkıldığında (ilk dış hücre dahil) durulur.
    """
    akarsu = akarsu.ravel()
    s = np.flatnonzero(akarsu)
    r = alici[s]
    m = r >= 0
    verici = np.bincount(r[m], minlength=alici.size)
    # yalnızca akarsu vericileri sayılır (r akarsu, s akarsu)
    baslangic = s[verici[s] != 1]
    if pencere is not None:
        pencere = pencere.ravel()
        baslangic = baslangic[pencere[baslangic]]
    bag = []
    for b in baslangic:
        yol = [int(b)]
        c = int(b)
        while True:
            n = int(alici[c])
            if n < 0:
                break
            yol.append(n)
            if verici[n] != 1:
                break
            if pencere is not None and not pencere[n]:
                break
            c = n
        if len(yol) >= 2:
            bag.append({"hucreler": yol, "sira": int(sira[b]), "kaynak": bool(verici[b] == 0)})
    return bag


def secici_kirma(z: np.ndarray, z_dolu: np.ndarray, gecerli: np.ndarray, min_derinlik: float = 5.0,
                 max_ziyaret: int = 3_000_000, eps: float = 1e-3, max_yol_hucre: int = 2000):
    """Seçici en düşük maliyetli kırma (Lindsay, 2016 hibrit yaklaşımı).

    Doldurma derinliği ``min_derinlik``'ten büyük her çöküntü için, çöküntü
    tabanından taban kotundan DAHA ALÇAK ilk hücreye (veya alçak bir kenar/NoData
    komşusuna) Dijkstra ile en düşük toplam kazı maliyetli yol bulunur ve yol
    boyunca kotlar monoton azalacak şekilde düşürülür. Kalan küçük çukurlar
    sonradan doldurma ile giderilir.

    Döndürür: (kırılmış z, yol listesi [{'hucreler','taban_kot','maks_kazi','hacim_m_hucre'}])
    """
    import heapq

    from scipy import ndimage

    nr, nc = z.shape
    derinlik = np.where(gecerli, z_dolu - z, 0.0)
    etiket, n = ndimage.label(derinlik > 1e-3, structure=np.ones((3, 3)))
    if n == 0:
        return z.copy(), []
    maks = ndimage.maximum(derinlik, etiket, index=np.arange(1, n + 1))
    hedefler = np.flatnonzero(maks >= min_derinlik) + 1
    zk = z.copy()
    zf = zk.ravel()
    gec = gecerli.ravel()
    # kenar / NoData komşusu hücreler: alçak ise çıkış sayılır
    gp = np.pad(gecerli, 1, constant_values=False)
    kenar = np.zeros_like(gecerli)
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            kenar |= ~gp[1 + di:1 + di + nr, 1 + dj:1 + dj + nc]
    kenar = (kenar & gecerli).ravel()
    yollar = []
    komsu = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]
    for lab in hedefler:
        idx = np.flatnonzero(etiket.ravel() == lab)
        taban = int(idx[np.argmin(zf[idx])])
        zt = zf[taban]
        maliyet = {taban: 0.0}
        ata = {taban: -1}
        uzunluk = {taban: 0}
        yigin = [(0.0, taban)]
        bulunan = -1
        ziyaret = 0
        while yigin:
            m, c = heapq.heappop(yigin)
            if m > maliyet.get(c, np.inf):
                continue
            ziyaret += 1
            if c != taban and (zf[c] < zt - eps or (kenar[c] and zf[c] <= zt)):
                bulunan = c
                break
            if ziyaret > max_ziyaret or uzunluk[c] >= max_yol_hucre:
                continue
            ci, cj = divmod(c, nc)
            for di, dj in komsu:
                ni, nj = ci + di, cj + dj
                if 0 <= ni < nr and 0 <= nj < nc:
                    q = ni * nc + nj
                    if not gec[q]:
                        continue
                    yeni = m + max(0.0, zf[q] - zt)
                    if yeni < maliyet.get(q, np.inf):
                        maliyet[q] = yeni
                        ata[q] = c
                        uzunluk[q] = uzunluk[c] + 1
                        heapq.heappush(yigin, (yeni, q))
        if bulunan < 0:
            yollar.append({"hucreler": [taban], "taban_kot": float(zt), "basarili": False,
                           "maks_kazi": 0.0, "hacim_m_hucre": 0.0, "ziyaret": ziyaret})
            continue
        yol = []
        c = bulunan
        while c != -1:
            yol.append(c)
            c = ata[c]
        yol.reverse()  # tabandan çıkışa
        onceki = zf[yol[0]]
        maks_kazi = 0.0
        hacim = 0.0
        for c in yol[1:-1]:
            yeni = min(zf[c], onceki - eps)
            kazi = zf[c] - yeni
            maks_kazi = max(maks_kazi, kazi)
            hacim += kazi
            zf[c] = yeni
            onceki = yeni
        yollar.append({"hucreler": yol, "taban_kot": float(zt), "basarili": True, "maks_kazi": float(maks_kazi),
                       "hacim_m_hucre": float(hacim), "ziyaret": ziyaret, "maks_derinlik_dolum": float(maks[lab - 1])})
    return zk, yollar


def hucre_alani_gercek(transform, shape, crs_epsg: int, adim: int = 32) -> np.ndarray:
    """Her hücrenin elipsoidal (gerçek) alanı, m².

    Transverse Mercator konform olduğundan alan ölçek çarpanı k²'dir; pyproj
    ``areal_scale`` seyrek bir ızgarada hesaplanır ve çift doğrusal enterpolasyonla
    tüm hücrelere dağıtılır.
    """
    import pyproj
    from scipy.interpolate import RegularGridInterpolator

    nr, nc = shape
    x0, dx, _, y0, _, dyn = transform[0], transform[1], transform[2], transform[3], transform[4], transform[5]
    dy = abs(dyn)
    satir = np.unique(np.r_[np.arange(0, nr, adim), nr - 1])
    sutun = np.unique(np.r_[np.arange(0, nc, adim), nc - 1])
    X = x0 + (sutun + 0.5) * dx
    Y = y0 - (satir + 0.5) * dy
    XX, YY = np.meshgrid(X, Y)
    tr = pyproj.Transformer.from_crs(crs_epsg, 4326, always_xy=True)
    lon, lat = tr.transform(XX, YY)
    proj = pyproj.Proj(f"EPSG:{crs_epsg}")
    fak = proj.get_factors(lon, lat)
    olcek = np.asarray(fak.areal_scale, dtype=np.float64).reshape(XX.shape)
    if len(satir) > 1 and len(sutun) > 1:
        f = RegularGridInterpolator((satir, sutun), olcek)
        ii, jj = np.meshgrid(np.arange(nr), np.arange(nc), indexing="ij")
        olcek_tam = f(np.stack([ii.ravel(), jj.ravel()], axis=1)).reshape(shape)
    else:
        olcek_tam = np.full(shape, float(olcek.mean()))
    return (dx * dy) / olcek_tam


def esik_hucre_sayisi(esik_m2: float, hucre_alani: np.ndarray) -> float:
    return float(esik_m2 / np.nanmean(hucre_alani))
