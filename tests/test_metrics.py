import unittest

from wyck import metrics
from wyck.backtest import Trade


class MetriquesTest(unittest.TestCase):
    def test_rendement_total(self):
        self.assertAlmostEqual(metrics.total_return([100, 150]), 0.5)

    def test_pire_baisse(self):
        self.assertAlmostEqual(metrics.max_drawdown([100, 120, 60, 90, 130]), 0.5)

    def test_aucune_baisse(self):
        self.assertEqual(metrics.max_drawdown([1, 2, 3]), 0.0)

    def test_rendement_annualise(self):
        # Doubler en 2 ans = environ +41,4 % par an.
        equity = [100 * 2 ** (i / 730) for i in range(731)]
        self.assertAlmostEqual(metrics.cagr(equity, 365), 2 ** 0.5 - 1, places=6)

    def test_sharpe_sans_volatilite(self):
        self.assertEqual(metrics.sharpe([100, 100, 100], 365), 0.0)

    def test_sharpe_positif_quand_ca_monte(self):
        self.assertGreater(metrics.sharpe([100, 101, 103, 102, 105], 365), 0)

    def test_taux_de_reussite(self):
        trades = [Trade(0, 1, 1, 1, cost=100, proceeds=110), Trade(0, 1, 1, 1, cost=100, proceeds=90)]
        self.assertEqual(metrics.win_rate(trades), 0.5)
        self.assertEqual(metrics.win_rate([]), 0.0)


if __name__ == "__main__":
    unittest.main()
