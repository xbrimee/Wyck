import math
import unittest

from wyck.strategies import STRATEGIES, Breakout, SmaCross, build, parse_params

from helpers import candles_from


def wave(n=400):
    """Cours qui monte et descend, pour déclencher les signaux de toutes les stratégies."""
    return [100 + 30 * math.sin(i / 15) + i * 0.1 for i in range(n)]


class PasDeRegardVersLeFuturTest(unittest.TestCase):
    """La décision du jour i ne doit pas changer si on modifie les cours après i."""

    def test_toutes_les_strategies(self):
        prices = wave()
        cut = 250
        changed = prices[:cut + 1] + [p * 3 for p in prices[cut + 1:]]
        for name in STRATEGIES:
            with self.subTest(strategie=name):
                a, b = build(name), build(name)
                a.prepare(candles_from(prices))
                b.prepare(candles_from(changed))
                self.assertEqual([a.target(i) for i in range(cut + 1)], [b.target(i) for i in range(cut + 1)])


class SmaCrossTest(unittest.TestCase):
    def test_investi_en_tendance_haussiere(self):
        s = SmaCross(fast=3, slow=5)
        s.prepare(candles_from(list(range(1, 20))))
        self.assertIsNone(s.target(3))
        self.assertEqual(s.target(10), 1.0)

    def test_sort_en_tendance_baissiere(self):
        s = SmaCross(fast=3, slow=5)
        s.prepare(candles_from(list(range(20, 1, -1))))
        self.assertEqual(s.target(10), 0.0)

    def test_refuse_fast_plus_grand_que_slow(self):
        with self.assertRaises(ValueError):
            SmaCross(fast=50, slow=20)


class BreakoutTest(unittest.TestCase):
    def test_achete_sur_un_nouveau_plus_haut(self):
        s = Breakout(entry=3, exit=2)
        s.prepare(candles_from([10, 10, 10, 10, 15]))
        self.assertEqual(s.target(4), 1.0)

    def test_vend_sous_le_plus_bas(self):
        s = Breakout(entry=3, exit=2)
        s.prepare(candles_from([10, 10, 10, 10, 5]))
        self.assertEqual(s.target(4), 0.0)


class ParametresTest(unittest.TestCase):
    def test_lecture(self):
        self.assertEqual(parse_params(["fast=20", "slow=100"]), {"fast": 20.0, "slow": 100.0})

    def test_format_invalide(self):
        with self.assertRaises(ValueError):
            parse_params(["fast20"])

    def test_parametre_inconnu(self):
        with self.assertRaises(ValueError):
            build("sma", vitesse=3)

    def test_strategie_inconnue(self):
        with self.assertRaises(ValueError):
            build("martingale")

    def test_libelle(self):
        self.assertEqual(build("sma", fast=10, slow=50).label(), "sma(fast=10, slow=50)")


if __name__ == "__main__":
    unittest.main()
