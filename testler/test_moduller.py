"""Modül testleri: yapılandırma tutarlılığı ve veri bekleyen bina modülü (sentetik veri)."""
import sys
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))

from drenaj import ortam  # noqa: E402

ortam.hazirla(KOK)

from drenaj import yapilandirma as Y  # noqa: E402


class TestYapilandirma(unittest.TestCase):
    def test_cad_dosyalari_var(self):
        for t in Y.ALTYAPI:
            self.assertTrue((Y.CAD_KLASORU / t.dosya).exists(), t.dosya)
            self.assertIn(t.sinif, Y.SINIF_ADLARI)

    def test_esikler_artan(self):
        e = Y.Parametreler().esikler_ha
        self.assertEqual(list(e), sorted(e))
        self.assertEqual(tuple(e), (0.5, 2.5, 5.0))


class TestBinaModulu(unittest.TestCase):
    def test_sentetik_bina(self):
        import geopandas as gpd
        from shapely.geometry import LineString, box

        from drenaj.altyapi import bina_analizi

        akim = gpd.GeoDataFrame({"strahler": [1]}, geometry=[LineString([(0, 0), (100, 0)])], crs="EPSG:32635")
        binalar = gpd.GeoDataFrame({"id": [1, 2, 3]}, geometry=[box(10, -5, 20, 5),     # akımı kesiyor
                                                                 box(40, 10, 50, 20),    # 10 m uzakta
                                                                 box(40, 80, 50, 90)],   # 80 m uzakta
                                   crs="EPSG:32635")
        b, oz = bina_analizi(binalar, {"S": {"gdf": akim}}, k=1.0, esikler_m=(15.0, 30.0))
        r = oz.iloc[0]
        self.assertEqual(r["akim_yolu_kesen_bina"], 1)
        self.assertEqual(r["bina_15m_ici"], 2)
        self.assertEqual(r["bina_30m_ici"], 2)
        self.assertAlmostEqual(b["mesafe_m_S"].iloc[2], 80.0)

    def test_bina_verisi_yoksa_none(self):
        from drenaj import altyapi

        if not altyapi.bina_kaynaklari():
            from drenaj.kayit import Baglam

            self.assertIsNone(altyapi.bina_calistir(Baglam(Y.Parametreler())))


if __name__ == "__main__":
    unittest.main()
