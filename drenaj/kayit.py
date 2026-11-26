"""Günlük (log), SHA-256, provenans ve adım durumları."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

BASARILI = "BAŞARILI"
KISMEN = "KISMEN TAMAMLANDI"
VERI_BEKLIYOR = "VERİ BEKLİYOR"
HATA = "HATA"
ATLANDI = "ATLANDI"

LOG = logging.getLogger("drenaj")


def gunluk_kur(kayit_klasoru: Path) -> Path:
    kayit_klasoru.mkdir(parents=True, exist_ok=True)
    zaman = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    yol = kayit_klasoru / f"islem_{zaman}.log"
    LOG.setLevel(logging.DEBUG)
    for h in list(LOG.handlers):
        LOG.removeHandler(h)
    bicim = logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s", "%Y-%m-%d %H:%M:%S")
    dosya = logging.FileHandler(yol, encoding="utf-8")
    dosya.setLevel(logging.DEBUG)
    dosya.setFormatter(bicim)
    ekran = logging.StreamHandler()
    ekran.setLevel(logging.INFO)
    ekran.setFormatter(logging.Formatter("%(asctime)s | %(message)s", "%H:%M:%S"))
    LOG.addHandler(dosya)
    LOG.addHandler(ekran)
    return yol


def sha256(yol: Path, blok: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        while True:
            b = f.read(blok)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def klasor_sha256(klasor: Path) -> dict[str, str]:
    """ArcGrid gibi klasör tabanlı veri setleri için dosya bazında SHA-256."""
    sonuc = {}
    for p in sorted(klasor.rglob("*")):
        if not p.is_file():
            continue
        if getattr(p.stat(), "st_flags", 0) & 0x40000000:  # iCloud: yerelde yok
            sonuc[str(p.relative_to(klasor))] = "YERELDE_YOK(iCloud)"
            continue
        sonuc[str(p.relative_to(klasor))] = sha256(p)
    return sonuc


def birlesik_sha256(ozetler: dict[str, str]) -> str:
    h = hashlib.sha256()
    for k in sorted(ozetler):
        h.update(k.encode("utf-8"))
        h.update(ozetler[k].encode("ascii"))
    return h.hexdigest()


@dataclass
class AdimSonucu:
    ad: str
    durum: str = ATLANDI
    aciklama: str = ""
    sure_s: float = 0.0
    ayrinti: dict = field(default_factory=dict)


@dataclass
class Baglam:
    """Aşamalar arasında taşınan ortak durum."""
    parametreler: Any
    baslangic: str = field(default_factory=lambda: _dt.datetime.now().isoformat(timespec="seconds"))
    adimlar: list[AdimSonucu] = field(default_factory=list)
    veri: dict = field(default_factory=dict)        # aşama ürünleri (bellek içi)
    provenans: dict = field(default_factory=dict)
    kalite: list[dict] = field(default_factory=list)
    uyarilar: list[str] = field(default_factory=list)
    surumler: dict = field(default_factory=dict)
    islemler: list[dict] = field(default_factory=list)   # algoritma çağrıları

    def uyar(self, metin: str) -> None:
        LOG.warning(metin)
        self.uyarilar.append(metin)

    def islem(self, algoritma: str, **parametreler) -> None:
        kayit = {"zaman": _dt.datetime.now().isoformat(timespec="seconds"), "algoritma": algoritma,
                 "parametreler": {k: (str(v) if isinstance(v, Path) else v) for k, v in parametreler.items()}}
        self.islemler.append(kayit)
        LOG.debug("İşlem: %s %s", algoritma, kayit["parametreler"])

    def kk(self, kontrol: str, sonuc: str, deger: Any = None, aciklama: str = "", kategori: str = "") -> None:
        """Kalite kontrol kaydı. sonuc: GEÇTİ | UYARI | KALDI | BİLGİ"""
        self.kalite.append({"kategori": kategori, "kontrol": kontrol, "sonuc": sonuc,
                            "deger": deger, "aciklama": aciklama})
        seviye = logging.WARNING if sonuc in ("UYARI", "KALDI") else logging.INFO
        LOG.log(seviye, "KK [%s] %s: %s %s", sonuc, kontrol, deger if deger is not None else "", aciklama)


def json_yaz(yol: Path, veri: Any) -> None:
    def donustur(o):
        if isinstance(o, Path):
            return str(o)
        try:
            import numpy as np

            if isinstance(o, np.integer):
                return int(o)
            if isinstance(o, np.floating):
                return float(o)
            if isinstance(o, np.ndarray):
                return o.tolist()
            if isinstance(o, np.bool_):
                return bool(o)
        except Exception:
            pass
        return str(o)

    yol.parent.mkdir(parents=True, exist_ok=True)
    with open(yol, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, indent=2, default=donustur)


class Zamanlayici:
    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *a):
        self.sure = time.perf_counter() - self.t0
