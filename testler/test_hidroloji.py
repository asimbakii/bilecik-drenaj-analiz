"""Hidroloji çekirdeği birim testleri (unittest; pytest gerektirmez).

Çalıştırma:  <QGIS python> -m unittest discover -s testler -v
"""
import sys
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))

from drenaj import ortam  # noqa: E402

ortam.hazirla(KOK)

import numpy as np  # noqa: E402

from drenaj import hidroloji as h  # noqa: E402


def _calistir(z, esik_hucre, dx=30.0):
    gecerli = np.isfinite(z)
    yon = h.d8_yonleri(z, gecerli, dx, dx)
    alici = h.alici_indeksleri(yon)
    cep = h.topolojik_siralama(alici, gecerli.ravel())
    acc = h.akis_birikimi(alici, cep, np.ones(z.size))
    akarsu = acc >= esik_hucre
    sira = h.strahler(alici, cep, akarsu)
    return yon, alici, cep, acc, akarsu, sira


class TestD8(unittest.TestCase):
    def test_egimli_duzlem_dogu(self):
        z = np.tile(np.arange(10, 0, -1, dtype=float), (5, 1))  # doğuya doğru alçalır
        yon = h.d8_yonleri(z, np.isfinite(z), 30, 30)
        self.assertTrue(np.all(yon[:, :-1] == 2))   # 2 = doğu
        self.assertTrue(np.all(yon[:, -1] == -1))   # kenar: çıkış

    def test_kosegen_mesafe(self):
        # köşegen düşüş 1.0, dik düşüş 0.8 -> dik eğim 0.8/30 > 1.0/42.4 ise dik seçilmeli
        z = np.array([[5, 5, 5], [5, 5, 4.2], [5, 5, 4.0]])
        yon = h.d8_yonleri(z, np.isfinite(z), 30, 30)
        self.assertEqual(yon[1, 1], 2)

    def test_nodata_cikis(self):
        z = np.array([[3.0, 2.0, np.nan], [3.0, 2.5, 3.0]])
        yon = h.d8_yonleri(z, np.isfinite(z), 30, 30)
        self.assertEqual(yon[0, 2], -1)


class TestBirikimVeStrahler(unittest.TestCase):
    def setUp(self):
        # V şekilli vadi: orta sütun (j=3) güneye akar, yamaçlar vadiye iner
        nr, nc = 12, 7
        ii, jj = np.indices((nr, nc))
        self.z = 100 - ii * 1.0 + np.abs(jj - 3) * 5.0
        self.sonuc = _calistir(self.z, esik_hucre=3)

    def test_kutle_dengesi(self):
        yon, alici, cep, acc, akarsu, sira = self.sonuc
        cikislar = alici < 0
        self.assertAlmostEqual(acc[cikislar].sum(), self.z.size, places=6)

    def test_tum_hucreler_siralandi(self):
        _, _, cep, *_ = self.sonuc
        self.assertEqual(sum(c.size for c in cep), self.z.size)

    def test_strahler_vadi(self):
        yon, alici, cep, acc, akarsu, sira = self.sonuc
        s = sira.reshape(self.z.shape)
        # orta kolda sıra mansaba doğru azalmaz
        kol = s[:, 3]
        kol = kol[kol > 0]
        self.assertTrue(np.all(np.diff(kol) >= 0))
        self.assertGreaterEqual(kol.max(), 2)

    def test_y_kavsagi(self):
        """İki 1. derece kol birleşince 2. derece oluşmalı (elle kurulu alıcı ağı)."""
        # 0->2, 1->2, 2->3, 3->-1 ; 4->3 (tek 1. derece kol 2. dereceye katılır: sıra değişmez)
        alici = np.array([2, 2, 3, -1, 3], dtype=np.int64)
        cep = h.topolojik_siralama(alici, np.ones(5, bool))
        akarsu = np.ones(5, bool)
        sira = h.strahler(alici, cep, akarsu)
        self.assertEqual(sira.tolist(), [1, 1, 2, 2, 1])

    def test_iki_ikinci_derece(self):
        # (0,1)->2 [2. derece], (3,4)->5 [2. derece], 2,5 -> 6 => 3. derece
        alici = np.array([2, 2, 6, 5, 5, 6, -1], dtype=np.int64)
        cep = h.topolojik_siralama(alici, np.ones(7, bool))
        sira = h.strahler(alici, cep, np.ones(7, bool))
        self.assertEqual(int(sira[6]), 3)
        self.assertEqual(int(sira[2]), 2)

    def test_baglantilar_tum_hucreleri_kapsar(self):
        alici = np.array([2, 2, 6, 5, 5, 6, -1], dtype=np.int64)
        cep = h.topolojik_siralama(alici, np.ones(7, bool))
        akarsu = np.ones(7, bool)
        sira = h.strahler(alici, cep, akarsu)
        bag = h.akarsu_baglantilari(alici, akarsu, sira)
        # kaynaklar: 0,1,3,4 ; kavşaklar: 2,5,6 (6 iki vericili ve çıkış)
        baslar = sorted(b["hucreler"][0] for b in bag)
        self.assertEqual(baslar, [0, 1, 2, 3, 4, 5])
        kapsanan = set(c for b in bag for c in b["hucreler"])
        self.assertEqual(kapsanan, set(range(7)))

    def test_memba_maskesi(self):
        alici = np.array([2, 2, 6, 5, 5, 6, -1], dtype=np.int64)
        cep = h.topolojik_siralama(alici, np.ones(7, bool))
        hedef = np.zeros(7, bool)
        hedef[2] = True
        m = h.membaya_yay_or(alici, cep, hedef)
        self.assertEqual(np.flatnonzero(m).tolist(), [0, 1, 2])

    def test_kenar_bayragi_mansaba(self):
        alici = np.array([2, 2, 6, 5, 5, 6, -1], dtype=np.int64)
        cep = h.topolojik_siralama(alici, np.ones(7, bool))
        b = np.zeros(7, bool)
        b[3] = True
        m = h.mansaba_yay_or(alici, cep, b)
        self.assertEqual(np.flatnonzero(m).tolist(), [3, 5, 6])


class TestSeciciKirma(unittest.TestCase):
    def _basit_doldur(self, z):
        """Test için basit öncelik-taşkın doldurma (kenarlar çıkış)."""
        import heapq

        nr, nc = z.shape
        zd = z.copy()
        kapali = np.zeros(z.shape, bool)
        yig = []
        for i in range(nr):
            for j in range(nc):
                if i in (0, nr - 1) or j in (0, nc - 1):
                    heapq.heappush(yig, (zd[i, j], i, j))
                    kapali[i, j] = True
        while yig:
            e, i, j = heapq.heappop(yig)
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    a, b = i + di, j + dj
                    if 0 <= a < nr and 0 <= b < nc and not kapali[a, b]:
                        kapali[a, b] = True
                        zd[a, b] = max(zd[a, b], e)
                        heapq.heappush(yig, (zd[a, b], a, b))
        return zd

    def test_set_kirilir(self):
        # kuzeye akan vadi (sütun 5), satır 4'te 50 m'lik yapay set; yamaçlar yüksek
        nr, nc = 15, 11
        ii, jj = np.indices((nr, nc))
        z = 100.0 + ii * 1.0 + np.abs(jj - 5) * 30.0
        z[4, :] = np.maximum(z[4, :], 160.0)  # set (yamaçlardan da yüksek değil, vadiyi tıkar)
        zd = self._basit_doldur(z)
        self.assertGreater((zd - z).max(), 5)  # doldurma büyük bir göl oluşturur
        zk, yollar = h.secici_kirma(z, zd, np.isfinite(z), min_derinlik=5.0)
        self.assertTrue(yollar and yollar[0]["basarili"])
        # kırma sonrası doldurma neredeyse hiç gerektirmemeli
        zd2 = self._basit_doldur(zk)
        self.assertLess((zd2 - zk).max(), 0.01)
        # kazı vadi ekseninde (sütun 4-6) olmalı
        degisen = np.argwhere(zk < z)
        self.assertTrue(np.all(np.abs(degisen[:, 1] - 5) <= 1))


class TestHucreAlani(unittest.TestCase):
    def test_utm35_bilecik_olcek(self):
        # Bilecik ~30°D, UTM35 merkez meridyeni 27°D: k ≈ 1.0004, alan ≈ 900/k²
        tr = (750000.0, 30.0, 0.0, 4450000.0, 0.0, -30.0)
        a = h.hucre_alani_gercek(tr, (40, 40), 32635, adim=16)
        self.assertTrue(np.all(a < 900.0))
        self.assertTrue(np.all(a > 898.5))

    def test_esik_hucre(self):
        a = np.full((3, 3), 899.0)
        self.assertAlmostEqual(h.esik_hucre_sayisi(5000, a), 5000 / 899.0)


if __name__ == "__main__":
    unittest.main()
