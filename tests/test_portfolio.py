import math
import random
import unittest

from wyck.engine import Book, simulate
from wyck.models import EqualWeight, HoldOne, TrendVolTarget, build_model
from wyck.universe import align

from helpers import DAY, candles_from


def walk(n, drift, vol, seed, start=100.0):
    """Cours fictif : marche aléatoire avec tendance."""
    rng = random.Random(seed)
    out, price = [], start
    for _ in range(n):
        price *= math.exp(drift + vol * rng.gauss(0, 1))
        out.append(price)
    return out


def market(n=600, late=300):
    """UP monte, DOWN baisse, LATE n'est cotée qu'après `late` jours."""
    return align({
        "UP": candles_from(walk(n, 0.004, 0.02, 1)),
        "DOWN": candles_from(walk(n, -0.004, 0.005, 2)),
        "LATE": candles_from(walk(n - late, 0.002, 0.04, 3), start=late * DAY),
    })


class UniversTest(unittest.TestCase):
    def test_alignement(self):
        m = market()
        self.assertEqual(len(m), 600)
        self.assertIsNone(m.closes["LATE"][299])
        self.assertIsNotNone(m.closes["LATE"][300])
        self.assertFalse(m.listed("LATE", 10))

    def test_jour_manquant_reprend_le_dernier_cours(self):
        a = candles_from([1, 2, 3, 4])
        b = [c for i, c in enumerate(candles_from([10, 20, 30, 40])) if i != 2]
        m = align({"A": a, "B": b})
        self.assertEqual(m.closes["B"], [10, 20, 20, 40])

    def test_slice_ne_partage_pas_le_cache(self):
        m = market()
        m.cache["x"] = 1
        self.assertEqual(m.slice(10).cache, {})
        self.assertEqual(len(m.slice(10, 20)), 10)


class TendanceTest(unittest.TestCase):
    def setUp(self):
        self.market = market()
        self.model = TrendVolTarget()
        self.model.prepare(self.market)

    def test_achete_la_hausse_evite_la_baisse(self):
        w = self.model.weights(550)
        self.assertGreater(w.get("UP", 0), 0)
        self.assertNotIn("DOWN", w)

    def test_attend_assez_d_historique(self):
        self.assertFalse(self.model.ready("LATE", 400))  # 100 jours de cotation < 240
        self.assertTrue(self.model.ready("LATE", 560))
        self.assertEqual(self.model.weights(100), {})

    def test_limites(self):
        for t in range(250, 600, 25):
            w = self.model.weights(t)
            self.assertLessEqual(sum(w.values()), 1 + 1e-9)
            self.assertTrue(all(0 <= v <= 0.35 + 1e-9 for v in w.values()))

    def test_aucune_lecture_du_futur(self):
        t = 450
        before = self.model.weights(t)
        changed = market()
        for s in changed.symbols:
            for k in range(t + 1, len(changed)):
                changed.closes[s][k] *= 3  # on bouleverse tout ce qui suit t
        other = TrendVolTarget()
        other.prepare(changed)
        self.assertEqual(other.weights(t), before)

    def test_plus_de_risque_plus_investi(self):
        low, high = TrendVolTarget(target_vol=0.2), TrendVolTarget(target_vol=0.8)
        low.prepare(self.market)
        high.prepare(self.market)
        self.assertLessEqual(sum(low.weights(550).values()), sum(high.weights(550).values()))

    def test_volatilite_visee(self):
        model = TrendVolTarget(target_vol=0.2, max_weight=1)
        model.prepare(self.market)
        w = model.weights(550)
        self.assertAlmostEqual(model.portfolio_volatility(w, 550), 0.2, places=6)

    def test_top_k(self):
        model = TrendVolTarget(top_k=1)
        model.prepare(self.market)
        self.assertLessEqual(len(model.weights(580)), 1)

    def test_explication(self):
        info = self.model.explain(550)
        self.assertEqual(info["UP"]["horizons"], 4)
        self.assertGreater(info["UP"]["up"], info["DOWN"]["up"])
        self.assertTrue(info["UP"]["vol"] > 0)

    def test_reglages_invalides(self):
        with self.assertRaises(ValueError):
            TrendVolTarget(lookbacks=(1,))
        with self.assertRaises(ValueError):
            TrendVolTarget(target_vol=0)

    def test_build_model(self):
        self.assertEqual(build_model("trend", lookbacks="10/30").lookbacks, (10, 30))
        self.assertEqual(build_model("hold-eth").symbol, "ETH")
        self.assertIsInstance(build_model("equal-weight"), EqualWeight)
        with self.assertRaises(ValueError):
            build_model("magie")


class CarnetTest(unittest.TestCase):
    def test_entree_et_sortie(self):
        book = Book(cash=100, fee=0, slippage=0, band=0.1, min_order=0)
        book.rebalance({"A": 0.04}, {"A": 10}, 0)  # entrée sous la bande : passe quand même
        self.assertAlmostEqual(book.holdings["A"], 0.4)
        book.rebalance({"A": 0.06}, {"A": 10}, 1)  # ajustement de 2 points < bande : ignoré
        self.assertAlmostEqual(book.holdings["A"], 0.4)
        book.rebalance({}, {"A": 10}, 2)  # sortie complète
        self.assertNotIn("A", book.holdings)
        self.assertAlmostEqual(book.cash, 100)

    def test_frais_et_glissement(self):
        book = Book(cash=1000, fee=0.001, slippage=0.0005, band=0, min_order=0)
        orders = book.rebalance({"A": 1.0}, {"A": 100}, 0)
        self.assertAlmostEqual(orders[0].price, 100.05)
        self.assertAlmostEqual(book.fees_paid, 1.0)
        self.assertAlmostEqual(book.holdings["A"], 999 / 100.05)
        self.assertAlmostEqual(book.cash, 0)

    def test_minimum_binance(self):
        book = Book(cash=50, fee=0, slippage=0, band=0, min_order=5)
        orders = book.rebalance({"A": 0.06, "B": 0.5}, {"A": 1, "B": 1}, 0)  # A : 3 USDT, refusé
        self.assertEqual([o.symbol for o in orders], ["B"])

    def test_vend_avant_d_acheter(self):
        book = Book(cash=0, holdings={"A": 10}, fee=0, slippage=0, band=0, min_order=0)
        book.rebalance({"B": 1.0}, {"A": 10, "B": 5}, 0)
        self.assertNotIn("A", book.holdings)
        self.assertAlmostEqual(book.holdings["B"], 20)

    def test_aller_retour_json(self):
        book = Book(cash=12.5, holdings={"A": 1.5}, fees_paid=0.3)
        self.assertEqual(Book.from_dict(book.to_dict()), book)


class SimulationTest(unittest.TestCase):
    def test_decision_a_la_cloture_execution_le_lendemain(self):
        m = market()
        run = simulate(m, HoldOne("UP"), cash=1000, start=10, min_order=0)
        first = run.orders[0]
        self.assertEqual(first.time, m.times[11])
        self.assertAlmostEqual(first.price, m.opens["UP"][11] * 1.0005)
        self.assertEqual(run.equity[0], 1000)  # rien d'investi avant l'exécution

    def test_moins_de_decisions(self):
        m = market()
        daily = simulate(m, TrendVolTarget(), cash=1000, start=250)
        weekly = simulate(m, TrendVolTarget(), cash=1000, start=250, every=7)
        self.assertLessEqual(len(weekly.orders), len(daily.orders))

    def test_panier_mensuel(self):
        m = market()
        run = simulate(m, EqualWeight(), cash=1000, start=0, band=0, min_order=0)
        self.assertGreater(len(run.orders), 0)
        self.assertGreater(run.weights[-1].get("LATE", 0), 0)  # entrée dans le panier après sa cotation


if __name__ == "__main__":
    unittest.main()
