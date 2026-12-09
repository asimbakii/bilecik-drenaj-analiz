"""Netcad NCZ (sürüm 8.x) ikili çizim dosyası okuyucusu.

NCZ, Netcad'in belgelenmemiş (kapalı) çizim biçimidir; GDAL/OGR sürücüsü yoktur.
Bu modül, ``veriler/bina/*.NCZ`` dosyasını tersine mühendislikle çözümlenmiş
kayıt yapısına göre okur. Okuyucu *ihtiyatlıdır*: tanımadığı her baytı sayar ve
bütünlük ölçütlerini (atlanan bayt, kapanmayan halka, bbox tutarlılığı) döndürür;
bu ölçütler kalite kontrolde raporlanır. Çözümlenen yapı (Netcad 8.6.0.5118
dosyasıyla doğrulandı):

Dosya başlığı
    0x00  int32 sürüm/bayrak, ardından bölüm ofsetleri (int32)
    0x31  4 × float64: çizim kapsamı (Kuzey_min, Doğu_min, Kuzey_maks, Doğu_maks)

Katman tablosu
    ``?? ?? 12 00 <uzunluk:u8> <ad>`` kayıtları; sıra = katman numarası (0 tabanlı).

``MPROJ`` bölümü (projeksiyon tanımı)
    +10 u8 projeksiyon tipi (3 = Transverse Mercator), +15 int32 merkez meridyen (°),
    +19 float64 a, +27 float64 b (elipsoit yarı eksenleri), +35 float64 k0,
    +67 float64 false easting.

Nesne kayıtları  ``<etiket:u8 0x15|0x16> <uzunluk:int32> <tip> <tip> <katman:u8> ...``
    tip 7  = alan/çoklu çizgi:  +0x32 4 × float64 bbox (K1, D1, K2, D2), Pascal dizgi
             olarak nesne adı/numarası, ardından ``(Kuzey, Doğu, Z)`` float64 üçlüleri.
    tip 5  = yazı: +8 Kuzey, +16 Doğu, +24 Z (float64); +94 hizalama karakteri,
             +97 metin uzunluğu, +98 metin (Windows-1254).

Koordinatlar Türk jeodezi geleneğine uygun olarak (X = Kuzey, Y = Doğu) saklanır;
bu modül GIS düzenine (x = Doğu, y = Kuzey) çevirir.
"""
from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

# Bilinen Türkiye TM dilimleri (3°, k0=1, FE=500000) -> EPSG
_TM_EPSG = {
    "GRS80": {27: 5253, 30: 5254, 33: 5255, 36: 5256, 39: 5257, 42: 5258, 45: 5259},   # TUREF / TMxx
    "INTL1924": {27: 2319, 30: 2320, 33: 2321, 36: 2322, 39: 2323, 42: 2324, 45: 2325},  # ED50 / TMxx
}
_ELIPSOIT = {"GRS80": (6378137.0, 298.257222101), "WGS84": (6378137.0, 298.257223563),
             "INTL1924": (6378388.0, 297.0)}


@dataclass
class NczProjeksiyon:
    tip: int
    merkez_meridyen: float
    a: float
    b: float
    k0: float
    false_easting: float

    @property
    def ters_basiklik(self) -> float:
        return self.a / (self.a - self.b)

    @property
    def elipsoit(self) -> str | None:
        for ad, (a, invf) in _ELIPSOIT.items():
            if abs(self.a - a) < 1e-3 and abs(self.ters_basiklik - invf) < 1e-6:
                return ad
        return None

    @property
    def epsg(self) -> int | None:
        if self.tip != 3 or abs(self.k0 - 1.0) > 1e-12 or abs(self.false_easting - 500000.0) > 1e-6:
            return None
        return _TM_EPSG.get(self.elipsoit or "", {}).get(int(round(self.merkez_meridyen)))

    def proj4(self) -> str:
        return (f"+proj=tmerc +lat_0=0 +lon_0={self.merkez_meridyen:g} +k={self.k0:.12g} +x_0={self.false_easting:.3f} "
                f"+y_0=0 +a={self.a:.4f} +b={self.b:.6f} +units=m +no_defs")


@dataclass
class NczIcerik:
    yol: Path
    surum: str | None
    katmanlar: list[str]
    projeksiyon: NczProjeksiyon | None
    alanlar: list[dict] = field(default_factory=list)   # {'katman','ad','xy','kapali'}
    yazilar: list[dict] = field(default_factory=list)   # {'katman','x','y','metin','hizalama'}
    butunluk: dict = field(default_factory=dict)


def _katmanlar(b: bytes, bas: int, son: int) -> list[str]:
    adlar = []
    for m in re.finditer(rb"[\x00-\xff][\x00\x80]\x12\x00([\x01-\x1f])", b[bas:son]):
        n = m.group(1)[0]
        ad = b[bas + m.end(): bas + m.end() + n]
        if all(32 <= c < 256 for c in ad):
            adlar.append(ad.decode("cp1254", "replace"))
    return adlar


def _projeksiyon(b: bytes) -> NczProjeksiyon | None:
    i = b.find(b"\x05MPROJ\x00")
    if i < 0:
        return None
    i += 1  # 'M'
    try:
        tip = b[i + 10]
        cm = struct.unpack_from("<i", b, i + 15)[0]
        a, bb, k0 = struct.unpack_from("<3d", b, i + 19)
        fe = struct.unpack_from("<d", b, i + 67)[0]
    except struct.error:
        return None
    if not (6.3e6 < a < 6.4e6 and 6.3e6 < bb < 6.4e6):
        return None
    return NczProjeksiyon(tip, float(cm), a, bb, k0, fe)


def _kayit_mi(b: bytes, p: int) -> bool:
    return b[p] in (0x15, 0x16) and b[p + 5] in (5, 7) and b[p + 6] == b[p + 5] \
        and 8 <= struct.unpack_from("<i", b, p + 1)[0] < len(b)


def oku(yol: Path | str) -> NczIcerik:
    yol = Path(yol)
    b = yol.read_bytes()
    surum_m = re.search(rb"\x0a(\d+\.\d+\.\d+\.\d+)", b[:0x400])
    bolum_ofsetleri = [struct.unpack_from("<i", b, o)[0] for o in range(0x0d, 0x31, 4)]
    bolum_ofsetleri = [o for o in bolum_ofsetleri if 0 < o < len(b)]
    katman_bas = bolum_ofsetleri[0] if bolum_ofsetleri else 0
    katman_son = min([o for o in bolum_ofsetleri if o > katman_bas] or [katman_bas + 4096])
    katmanlar = _katmanlar(b, katman_bas, katman_son)
    proj = _projeksiyon(b)
    # ilk nesne kaydı: başlık bölümlerinin sonrasında zinciri geçerli başlatan ilk konum
    bas = max(bolum_ofsetleri) if bolum_ofsetleri else 0
    p = bas
    while p < len(b) - 8 and not _kayit_mi(b, p):
        p += 1
    ilk = p
    alanlar, yazilar = [], []
    atlanan, atlama_sayisi, tip_sayim = 0, 0, {}
    while p < len(b) - 8:
        if not _kayit_mi(b, p):
            atlanan += 1
            p += 1
            continue
        uz = struct.unpack_from("<i", b, p + 1)[0]
        r = b[p:p + 5 + uz]
        tip, katman = r[5], r[7]
        tip_sayim[(tip, katman)] = tip_sayim.get((tip, katman), 0) + 1
        if tip == 7:
            k1, d1, k2, d2 = struct.unpack_from("<4d", r, 0x32)
            kmin, kmaks, dmin, dmaks = min(k1, k2), max(k1, k2), min(d1, d2), max(d1, d2)
            tol = 1e-3 + 1e-9 * max(abs(kmaks), abs(dmaks))
            # ad: bbox'tan sonraki ilk Pascal dizgisi
            ad = ""
            q = 0x52
            while q < min(len(r), 0x70):
                n = r[q]
                if 0 < n < 40 and q + 1 + n <= len(r) and all(32 <= c < 256 for c in r[q + 1:q + 1 + n]):
                    ad = r[q + 1:q + 1 + n].decode("cp1254", "replace")
                    break
                q += 1
            # nokta dizisinin başlangıcı: bbox içinde kalan ilk ardışık (K, D, Z) üçlüleri
            bas_n = None
            for s in range(0x56, min(len(r) - 24, 0x100)):
                k, d, z = struct.unpack_from("<3d", r, s)
                if kmin - tol <= k <= kmaks + tol and dmin - tol <= d <= dmaks + tol and abs(z) < 1e5:
                    if s + 48 <= len(r):
                        k_, d_, _ = struct.unpack_from("<3d", r, s + 24)
                        if not (kmin - tol <= k_ <= kmaks + tol and dmin - tol <= d_ <= dmaks + tol):
                            continue
                    bas_n = s
                    break
            if bas_n is None:
                atlama_sayisi += 1
                p += 5 + uz
                continue
            n = (len(r) - bas_n) // 24
            xy = []
            disarida = 0
            for i in range(n):
                k, d, _ = struct.unpack_from("<3d", r, bas_n + 24 * i)
                if not (kmin - tol <= k <= kmaks + tol and dmin - tol <= d <= dmaks + tol):
                    disarida += 1
                    break
                xy.append((d, k))
            alanlar.append({"katman": katman, "katman_adi": katmanlar[katman] if katman < len(katmanlar) else str(katman),
                            "ad": ad, "xy": xy, "kapali": len(xy) > 2 and xy[0] == xy[-1],
                            "kuyruk_bayt": (len(r) - bas_n) - 24 * len(xy), "bbox_disi": disarida})
        elif tip == 5:
            k, d = struct.unpack_from("<2d", r, 8)
            metin = ""
            if len(r) >= 98:
                n = r[97]
                metin = r[98:98 + n].decode("cp1254", "replace")
            yazilar.append({"katman": katman, "katman_adi": katmanlar[katman] if katman < len(katmanlar) else str(katman),
                            "x": d, "y": k, "metin": metin, "hizalama": chr(r[94]) if len(r) > 94 else ""})
        p += 5 + uz
    butunluk = {
        "dosya_bayt": len(b), "nesne_bolumu_bayt": len(b) - ilk, "atlanan_bayt": atlanan,
        "atlanan_oran": atlanan / max(len(b) - ilk, 1), "cozulemeyen_alan_kaydi": atlama_sayisi,
        "kayit_tipleri": {f"tip{t}_katman{k}": v for (t, k), v in sorted(tip_sayim.items())},
        "alan_sayisi": len(alanlar), "kapanmayan_halka": sum(not a["kapali"] for a in alanlar),
        "bbox_disi_nokta_iceren": sum(a["bbox_disi"] > 0 for a in alanlar),
        "kuyruk_baytli_kayit": sum(a["kuyruk_bayt"] > 0 for a in alanlar),
        "yazi_sayisi": len(yazilar), "bos_yazi": sum(not y["metin"] for y in yazilar),
    }
    return NczIcerik(yol, surum_m.group(1).decode() if surum_m else None, katmanlar, proj, alanlar, yazilar, butunluk)


def geodataframe(icerik: NczIcerik, katmanlar: tuple[str, ...] | None = None, crs=None):
    """Alan nesnelerini poligon GeoDataFrame'e çevirir (CRS: dosyadaki MPROJ tanımı)."""
    import geopandas as gpd
    from shapely.geometry import Polygon

    if crs is None and icerik.projeksiyon is not None:
        crs = f"EPSG:{icerik.projeksiyon.epsg}" if icerik.projeksiyon.epsg else icerik.projeksiyon.proj4()
    kay = []
    for a in icerik.alanlar:
        if katmanlar and a["katman_adi"] not in katmanlar:
            continue
        xy = a["xy"]
        if len(xy) < 3:
            continue
        halka = xy if a["kapali"] else xy + [xy[0]]
        kay.append({"ncz_katman": a["katman_adi"], "ncz_nesne_no": a["ad"], "kapali_kayit": a["kapali"],
                    "dugum_sayisi": len(xy), "geometry": Polygon(halka)})
    return gpd.GeoDataFrame(kay, geometry="geometry", crs=crs)


def yazilar_gdf(icerik: NczIcerik, crs=None):
    import geopandas as gpd
    from shapely.geometry import Point

    if crs is None and icerik.projeksiyon is not None:
        crs = f"EPSG:{icerik.projeksiyon.epsg}" if icerik.projeksiyon.epsg else icerik.projeksiyon.proj4()
    kay = [{"ncz_katman": y["katman_adi"], "metin": y["metin"], "geometry": Point(y["x"], y["y"])} for y in icerik.yazilar]
    return gpd.GeoDataFrame(kay, geometry="geometry", crs=crs)
