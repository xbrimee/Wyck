import random
import unittest

from wyck import lab
from wyck import validation as v
from wyck.models import TrendVolTarget

from wyck.universe import align

from helpers import DAY, candles_from
from test_portfolio import market, walk

SMALL_GRID = {"lookbacks": [(20, 60), (40, 120)], "top_k": [0]}


def noise(n, seed, edge=0.0):
    rng = random.Random(seed)
    return [edge + rng.gauss(0, 0.02) for _ in range(n)]


class StatistiquesTest(unittest.TestCase):
    def test_bases(self):
        self.assertAlmostEqual(v.compound([0.1, -0.1]), -0.01)
        self.assertAlmostEqual(v.drawdown([0.5, -0.5, 0.2]), 0.5)
        self.assertEqual(v.sharpe([0.01, 0.01]), 0.0)  # aucune variation
        self.assertAlmostEqual(v.cagr([0.0] * 365), 0.0)

    def test_moments_loi_normale(self):
        skew, kurt = v.moments(noise(20000, 1))
        self.assertAlmostEqual(skew, 0, delta=0.1)
        self.assertAlmostEqual(kurt, 3, delta=0.2)

    def test_sharpe_probabiliste(self):
        r = noise(1000, 2, edge=0.002)
        self.assertAlmostEqual(v.probabilistic_sharpe(r, v.sharpe(r)), 0.5)
        self.assertGreater(v.probabilistic_sharpe(r), 0.9)
        self.assertLess(v.probabilistic_sharpe(r[:50]), v.probabilistic_sharpe(r))  # moins de données, moins sûr

    def test_hasard_et_nombre_d_essais(self):
        self.assertEqual(v.expected_max_sharpe(1, 0.01), 0.0)
        self.assertLess(v.expected_max_sharpe(10, 0.01), v.expected_max_sharpe(1000, 0.01))
        r = noise(1000, 3, edge=0.001)
        dsr, threshold = v.deflated_sharpe(r, [v.sharpe(noise(1000, s)) for s in range(50)])
        self.assertGreater(threshold, 0)
        self.assertLess(dsr, v.probabilistic_sharpe(r))


class SurapprentissageTest(unittest.TestCase):
    def test_un_vrai_avantage_ne_surapprend_pas(self):
        matrix = [noise(800, 10, edge=0.008)] + [noise(800, s) for s in range(11, 16)]
        self.assertLess(v.overfitting(matrix, blocks=8).pbo, 0.1)

    def test_du_pur_hasard_surapprend(self):
        matrix = [noise(800, s) for s in range(20, 40)]
        self.assertGreater(v.overfitting(matrix, blocks=8).pbo, 0.2)

    def test_entrees_invalides(self):
        with self.assertRaises(ValueError):
            v.overfitting([noise(100, 1)], blocks=8)


class BootstrapTest(unittest.TestCase):
    def test_indices(self):
        idx = v.bootstrap_indices(100, 10, random.Random(1))
        self.assertEqual(len(idx), 100)
        self.assertTrue(all(0 <= i < 100 for i in idx))

    def test_intervalles_et_comparaison(self):
        r = noise(500, 4, edge=0.002)
        worse = [x - 0.004 for x in r]
        b = v.bootstrap(r, {"moins bien": worse}, samples=200)
        self.assertLessEqual(b.sharpe.low, b.sharpe.mid)
        self.assertLessEqual(b.sharpe.mid, b.sharpe.high)
        self.assertEqual(b.beats["moins bien"], 1.0)
        self.assertEqual(v.bootstrap(r, samples=50).sharpe, v.bootstrap(r, samples=50).sharpe)  # reproductible


class WalkForwardTest(unittest.TestCase):
    def setUp(self):
        self.market = market(n=900, late=300)
        self.params = v.configs(SMALL_GRID, target_vol=0.4)

    def test_grille(self):
        self.assertEqual(len(v.configs()), 12)
        self.assertTrue(all(p["target_vol"] == 0.4 for p in self.params))

    def test_choix_sur_le_passe_seulement(self):
        wf = v.walk_forward(self.market, self.params, first_train=200, refit=100, cash=1000)
        self.assertEqual(wf.start, v.WARMUP + 200)
        self.assertEqual(len(wf.run.equity), len(self.market) - wf.start)
        first_day, first_params = wf.schedule[0]
        # Changer l'avenir ne change pas le premier choix.
        changed = market(n=900, late=300)
        for s in changed.symbols:
            for k in range(first_day + 1, len(changed)):
                changed.closes[s][k] *= 0.5 if s == "UP" else 2
        again = v.walk_forward(changed, self.params, first_train=200, refit=100, cash=1000)
        self.assertEqual(again.schedule[0], (first_day, first_params))

    def test_switching(self):
        model = v.Switching([TrendVolTarget(), TrendVolTarget(top_k=1)], [(300, 0), (500, 1)])
        self.assertIsNone(model.active(299))
        self.assertEqual(model.active(400), 0)
        self.assertEqual(model.active(800), 1)

    def test_historique_trop_court(self):
        with self.assertRaises(ValueError):
            v.walk_forward(self.market.slice(0, 400), self.params)


class LaboTest(unittest.TestCase):
    def test_rapport(self):
        m = align({
            "BTC": candles_from(walk(1100, 0.002, 0.03, 5)),
            "ETH": candles_from(walk(1100, 0.001, 0.04, 6)),
            "LATE": candles_from(walk(800, 0.002, 0.05, 7), start=300 * DAY),
        })
        report = lab.run_lab(m, "prudent", samples=50)
        text = "\n".join(lab.format_report(report))
        for needle in ("hold-btc", "equal-weight", "Sharpe dégonflé", "PBO", "Verdict", "frais x3"):
            self.assertIn(needle, text)
        self.assertTrue(lab.lab_svg(report).startswith("<svg"))
        with self.assertRaises(ValueError):
            lab.run_lab(m, "yolo")


if __name__ == "__main__":
    unittest.main()
