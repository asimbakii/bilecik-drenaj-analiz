"""v2 modül testleri: Netcad okuyucu, projeksiyon eşleme, eğim-alan, varsayım kaydı, CRS testi yardımcıları."""
import os
import struct
import sys
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))

from drenaj import ortam  # noqa: E402

ortam.hazirla(KOK)

import numpy as np  # noqa: E402

from drenaj import esik_analizi as SA  # noqa: E402
from drenaj import netcad_ncz as N  # noqa: E402
from drenaj import varsayimlar as V  # noqa: E402
from drenaj import yapilandirma as Y  # noqa: E402


class TestNetcadProjeksiyon(unittest.TestCase):
    def test_turef_tm30(self):
        p = N.NczProjeksiyon(3, 30.0, 6378137.0, 6356752.314140356, 1.0, 500000.0)
        self.assertEqual(p.elipsoit, "GRS80")
        self.assertEqual(p.epsg, 5254)

    def test_ed50_tm30(self):
        a = 6378388.0
        p = N.NczProjeksiyon(3, 30.0, a, a * (1 - 1 / 297.0), 1.0, 500000.0)
        self.assertEqual(p.elipsoit, "INTL1924")
        self.assertEqual(p.epsg, 2320)

    def test_bilinmeyen_proj4(self):
        p = N.NczProjeksiyon(3, 31.0, 6378137.0, 6356752.314140356, 1.0, 500000.0)
        self.assertIsNone(p.epsg)
        self.assertIn("+lon_0=31", p.proj4())


class TestNetcadKayit(unittest.TestCase):
    def test_sentetik_alan_kaydi(self):
        """Tek bir tip-7 (alan) kaydını sentetik bayt dizisinden çözümler."""
        kare = [(4445000.0, 497000.0), (4445000.0, 497010.0), (4445010.0, 497010.0), (4445010.0, 497000.0), (4445000.0, 497000.0)]
        govde = bytearray(0x8d - 5)
        govde[0:3] = bytes([7, 7, 3])
        struct.pack_into("<4d", govde, 0x32 - 5, 4445000.0, 497000.0, 4445010.0, 497010.0)
        govde[0x61 - 5] = 3
        govde[0x62 - 5:0x65 - 5] = b"123"
        for k, d in kare:
            govde += struct.pack("<3d", k, d, 0.0)
        kayit = bytes([0x16]) + struct.pack("<i", len(govde)) + bytes(govde)
        dosya = b"\x00" * 64 + kayit + b"\x00" * 16
        yol = Path(os.environ.get("TEMP", "/tmp")) / "test_sentetik.ncz"
        yol.write_bytes(dosya)
        ic = N.oku(yol)
        self.assertEqual(len(ic.alanlar), 1)
        a = ic.alanlar[0]
        self.assertTrue(a["kapali"])
        self.assertEqual(a["ad"], "123")
        self.assertEqual(a["xy"][1], (497010.0, 4445000.0))   # (Doğu, Kuzey) düzenine çevrildi
        yol.unlink()

    @unittest.skipUnless((Y.BINA_KLASORU / "BINA.NCZ").exists(), "gerçek Netcad dosyası yok")
    def test_gercek_dosya_butunluk(self):
        ic = N.oku(Y.BINA_KLASORU / "BINA.NCZ")
        b = ic.butunluk
        self.assertEqual(b["kapanmayan_halka"], 0)
        self.assertEqual(b["cozulemeyen_alan_kaydi"], 0)
        self.assertLess(b["atlanan_oran"], 1e-3)
        self.assertEqual(ic.projeksiyon.epsg, 5254)


class TestEgimAlan(unittest.TestCase):
    def test_parcali_uydurma_kirilmayi_bulur(self):
        x = np.linspace(3, 7, 41)
        y = np.where(x < 5, -0.05 * x, -0.05 * 5 - 0.5 * (x - 5)) + 1.0
        xc, a, b1, b2, sse = SA.parcali_uydur(x, y)
        self.assertAlmostEqual(xc, 5.0, delta=0.05)
        self.assertAlmostEqual(-(b1 + b2), 0.5, delta=0.02)
        self.assertLess(sse, 1e-6)

    def test_kutula_medyan(self):
        A = np.r_[np.full(50, 1e3), np.full(50, 1e5)]
        S = np.r_[np.full(50, 0.2), np.full(50, 0.05)]
        x, med, *_ = SA.kutula(A, S, 0.1, 30)
        self.assertEqual(len(x), 2)
        self.assertAlmostEqual(med[0], 0.2)
        self.assertAlmostEqual(med[1], 0.05)


class TestVarsayimKaydi(unittest.TestCase):
    def test_tum_tanimlar_ve_guncelleme(self):
        from drenaj.kayit import Baglam

        bag = Baglam(Y.Parametreler())
        k = V.varsayilan_kayit()
        self.assertEqual(len(k), 18)
        V.guncelle(bag, "V01", V.DOGRULANDI, "test", olcum=1.5)
        t = V.tablo(bag)
        self.assertEqual(t.loc[t.kod == "V01", "durum"].iat[0], V.DOGRULANDI)
        self.assertIn("olcum=1.5", t.loc[t.kod == "V01", "olcumler"].iat[0])
        for v in k.values():
            self.assertTrue(v.olcut and v.ifade and v.etki)


class TestMaske(unittest.TestCase):
    def test_poligon_maskesi_ici(self):
        from shapely.geometry import box

        from drenaj.dogrulama import _maske

        ici = _maske([box(10, 10, 20, 20)], 0, 0, 30, 30, 0.5)
        r = ici(np.array([15.0, 25.0, 10.2]), np.array([15.0, 15.0, 19.8]))
        self.assertEqual(r.tolist(), [True, False, True])


if __name__ == "__main__":
    unittest.main()
