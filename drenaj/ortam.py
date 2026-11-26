"""QGIS / GDAL / PROJ çalışma ortamının hazırlanması.

Bu modül, osgeo/pyproj/qgis içe aktarılmadan ÖNCE çağrılmalıdır. macOS ve
Windows QGIS kurulumlarını otomatik bulur; ``QGIS_PREFIX`` ortam değişkeni ile
elle de belirtilebilir.
"""
from __future__ import annotations

import glob
import os
import sys
from pathlib import Path

_HAZIR = False
_QGS_APP = None


def qgis_onekini_bul() -> Path | None:
    aday = os.environ.get("QGIS_PREFIX")
    if aday and Path(aday).exists():
        return Path(aday)
    exe = Path(sys.executable).resolve()
    # macOS: /Applications/QGIS.app/Contents/MacOS/python3.12
    for p in [exe.parent, *exe.parents]:
        if (p / "qgis_process").exists() or (p / "bin" / "qgis_process.bat").exists():
            return p
        if p.name == "Contents" and (p / "MacOS").exists():
            return p / "MacOS"
    for p in ["/Applications/QGIS.app/Contents/MacOS", *glob.glob(r"C:\Program Files\QGIS*\apps\qgis*")]:
        if Path(p).exists():
            return Path(p)
    return None


def hazirla(proje_koku: Path) -> dict:
    """GDAL_DATA, PROJ_DATA, Qt ve vendor yollarını ayarlar."""
    global _HAZIR
    bilgi: dict = {}
    onek = qgis_onekini_bul()
    bilgi["qgis_onek"] = str(onek) if onek else None
    if onek is not None and sys.platform == "darwin":
        kaynak = onek.parent / "Resources" / "qgis"
        os.environ.setdefault("GDAL_DATA", str(kaynak / "gdal"))
        os.environ.setdefault("PROJ_DATA", str(kaynak / "proj"))
        os.environ.setdefault("PROJ_LIB", str(kaynak / "proj"))
        eklenti = kaynak / "python" / "plugins"
        if eklenti.exists() and str(eklenti) not in sys.path:
            sys.path.append(str(eklenti))
    elif onek is not None and os.name == "nt":
        kok = onek.parents[1]
        os.environ.setdefault("GDAL_DATA", str(kok / "share" / "gdal"))
        os.environ.setdefault("PROJ_DATA", str(kok / "share" / "proj"))
        eklenti = onek / "python" / "plugins"
        if eklenti.exists() and str(eklenti) not in sys.path:
            sys.path.append(str(eklenti))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("MPLBACKEND", "Agg")
    os.environ.setdefault("CPL_LOG", os.devnull)
    # Kaynak rasterların yanına .aux.xml yazılmasını engelle (orijinalleri koru)
    os.environ["GDAL_PAM_ENABLED"] = "NO"
    vendor = proje_koku / "vendor"
    if vendor.exists() and str(vendor) not in sys.path:
        sys.path.append(str(vendor))
    _HAZIR = True
    bilgi["GDAL_DATA"] = os.environ.get("GDAL_DATA")
    bilgi["PROJ_DATA"] = os.environ.get("PROJ_DATA")
    return bilgi


def qgis_uygulamasi():
    """Başsız (headless) QgsApplication ve Processing'i bir kez başlatır."""
    global _QGS_APP
    if _QGS_APP is not None:
        return _QGS_APP
    from qgis.core import QgsApplication

    onek = qgis_onekini_bul()
    if onek is not None:
        QgsApplication.setPrefixPath(str(onek), True)
    _QGS_APP = QgsApplication([], False)
    _QGS_APP.initQgis()
    try:
        from processing.core.Processing import Processing

        Processing.initialize()
    except Exception:  # Processing yoksa yerel algoritmalar yine de kayıtlı olabilir
        from qgis.analysis import QgsNativeAlgorithms

        QgsApplication.processingRegistry().addProvider(QgsNativeAlgorithms())
    return _QGS_APP


def surumler() -> dict:
    """Algoritma ve kütüphane sürümleri (provenans için)."""
    s: dict = {"python": sys.version.split()[0], "platform": sys.platform}
    for ad, mod in [("numpy", "numpy"), ("scipy", "scipy"), ("pandas", "pandas"),
                    ("geopandas", "geopandas"), ("shapely", "shapely"), ("pyproj", "pyproj"),
                    ("rasterio", "rasterio"), ("matplotlib", "matplotlib"), ("openpyxl", "openpyxl")]:
        try:
            m = __import__(mod)
            s[ad] = getattr(m, "__version__", "?")
        except Exception:
            s[ad] = None
    try:
        from osgeo import gdal

        s["gdal"] = gdal.__version__
    except Exception:
        s["gdal"] = None
    try:
        import pyproj

        s["proj"] = pyproj.proj_version_str
    except Exception:
        pass
    try:
        from qgis.core import Qgis

        s["qgis"] = Qgis.version()
    except Exception:
        s["qgis"] = None
    try:
        import shapely

        s["geos"] = shapely.geos_version_string
    except Exception:
        pass
    return s
