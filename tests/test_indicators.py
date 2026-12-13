import unittest

from wyck import indicators as ind


class SmaTest(unittest.TestCase):
    def test_moyenne_simple(self):
        self.assertEqual(ind.sma([1, 2, 3, 4, 5], 3), [None, None, 2.0, 3.0, 4.0])

    def test_periode_de_un(self):
        self.assertEqual(ind.sma([4, 8], 1), [4.0, 8.0])


class EmaTest(unittest.TestCase):
    def test_amorcee_par_la_moyenne_simple(self):
        out = ind.ema([2, 4, 6, 8], 3)
        self.assertEqual(out[:2], [None, None])
        self.assertAlmostEqual(out[2], 4.0)
        self.assertAlmostEqual(out[3], 8 * 0.5 + 4 * 0.5)


class RsiTest(unittest.TestCase):
    def test_hausse_continue_vaut_100(self):
        self.assertEqual(ind.rsi(list(range(1, 30)), 14)[-1], 100.0)

    def test_baisse_continue_vaut_0(self):
        self.assertAlmostEqual(ind.rsi(list(range(30, 1, -1)), 14)[-1], 0.0)

    def test_valeur_de_reference(self):
        # Exemple classique (14 périodes). Calcul à la main sur les 14 premières variations :
        # gains 3,34 / 14 = 0,23857 ; pertes 1,40 / 14 = 0,1 ; RS = 2,3857 ; RSI = 100 - 100 / 3,3857 = 70,46.
        prices = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42,
                  45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28]
        self.assertAlmostEqual(ind.rsi(prices, 14)[14], 70.464, places=3)

    def test_pas_assez_de_donnees(self):
        self.assertEqual(ind.rsi([1, 2, 3], 14), [None, None, None])


class RollingTest(unittest.TestCase):
    def test_plus_haut_glissant(self):
        self.assertEqual(ind.rolling_max([3, 1, 4, 1, 5, 9, 2, 6], 3), [None, None, 4, 4, 5, 9, 9, 9])

    def test_plus_bas_glissant(self):
        self.assertEqual(ind.rolling_min([3, 1, 4, 1, 5, 9, 2, 6], 3), [None, None, 1, 1, 1, 1, 2, 2])

    def test_identique_au_calcul_naif(self):
        import random
        rng = random.Random(7)
        values = [rng.uniform(0, 100) for _ in range(300)]
        for n in (1, 5, 20):
            naive = [max(values[i - n + 1:i + 1]) if i >= n - 1 else None for i in range(len(values))]
            self.assertEqual(ind.rolling_max(values, n), naive)


if __name__ == "__main__":
    unittest.main()
