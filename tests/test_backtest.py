import unittest

from wyck import backtest
from wyck.backtest import Portfolio
from wyck.strategies import BuyAndHold, Strategy

from helpers import candles_from


class Scripted(Strategy):
    """Stratégie de test : suit une liste de décisions écrites à l'avance."""

    name = "script"

    def __init__(self, targets):
        super().__init__()
        self.targets = targets

    def target(self, i):
        return self.targets[i] if i < len(self.targets) else None


class MoteurTest(unittest.TestCase):
    def test_achat_simple_sans_frais_suit_le_cours(self):
        candles = candles_from([100, 110, 120, 150], opens=[100, 100, 110, 120])
        r = backtest.run(candles, BuyAndHold(), cash=1000, fee=0, slippage=0)
        # Décision à la clôture du jour 0, achat à l'ouverture du jour 1 (100).
        self.assertAlmostEqual(r.equity[-1], 1500.0)

    def test_execution_a_l_ouverture_suivante(self):
        # Le jour 1 ouvre à 200 : c'est le prix payé, pas la clôture du jour 0 (100).
        candles = candles_from([100, 200, 200], opens=[100, 200, 200])
        r = backtest.run(candles, BuyAndHold(), cash=1000, fee=0, slippage=0)
        self.assertAlmostEqual(r.equity[-1], 1000.0)
        self.assertAlmostEqual(r.equity[0], 1000.0)

    def test_frais_d_un_aller_retour(self):
        candles = candles_from([100] * 4)
        r = backtest.run(candles, Scripted([1.0, 0.0]), cash=1000, fee=0.001, slippage=0)
        self.assertAlmostEqual(r.equity[-1], 1000 * 0.999 * 0.999)
        self.assertAlmostEqual(r.fees_paid, 1000 * 0.001 + 1000 * 0.999 * 0.001)

    def test_glissement_de_prix(self):
        candles = candles_from([100] * 4)
        r = backtest.run(candles, Scripted([1.0, 0.0]), cash=1000, fee=0, slippage=0.01)
        self.assertAlmostEqual(r.equity[-1], 1000 / 1.01 * 0.99)

    def test_un_trade_complet(self):
        candles = candles_from([100, 100, 120, 120], opens=[100, 100, 120, 120])
        r = backtest.run(candles, Scripted([1.0, None, 0.0]), cash=1000, fee=0, slippage=0)
        self.assertEqual(len(r.trades), 1)
        self.assertAlmostEqual(r.trades[0].pnl, 200.0)
        self.assertAlmostEqual(r.trades[0].return_pct, 0.2)

    def test_pas_de_bougie(self):
        with self.assertRaises(ValueError):
            backtest.run([], BuyAndHold())


class PortefeuilleTest(unittest.TestCase):
    def test_ne_bouge_pas_pour_un_petit_ecart(self):
        p = Portfolio(cash=1000, fee=0, slippage=0)
        p.rebalance(1.0, 100, 0)
        self.assertIsNone(p.rebalance(0.995, 100, 1))

    def test_investissement_partiel(self):
        p = Portfolio(cash=1000, fee=0, slippage=0)
        p.rebalance(0.5, 100, 0)
        self.assertAlmostEqual(p.qty, 5.0)
        self.assertAlmostEqual(p.exposure(100), 0.5)

    def test_aller_retour_en_json(self):
        p = Portfolio(cash=1000, fee=0, slippage=0)
        p.rebalance(1.0, 100, 0)
        p.rebalance(0.0, 110, 1)
        copy = Portfolio.from_dict(p.to_dict())
        self.assertEqual(copy, p)
        self.assertAlmostEqual(copy.trades[0].pnl, 100.0)


if __name__ == "__main__":
    unittest.main()
