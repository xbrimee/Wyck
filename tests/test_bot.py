import json
import tempfile
import unittest
from pathlib import Path

from wyck import bot, brief, dashboard, notify
from wyck.models import TrendVolTarget
from wyck.universe import align

from helpers import DAY, FakeBinance, candles_from
from test_portfolio import walk

SYMBOLS = ["BTC", "ETH", "DOWN"]


def history():
    return {
        "BTC": candles_from(walk(700, 0.003, 0.03, 1)),
        "ETH": candles_from(walk(700, 0.002, 0.04, 2)),
        "DOWN": candles_from(walk(700, -0.003, 0.03, 3)),
    }


class BotTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "bot" / "etat.json"
        self.candles = history()
        self.get = FakeBinance({s + "USDT": c for s, c in self.candles.items()})

    def tearDown(self):
        self.tmp.cleanup()

    def now(self, i):
        """Juste après la clôture de la bougie i."""
        return self.candles["BTC"][i].time + DAY + 1

    def loader(self, i):
        def load(symbols):
            return align({s: self.candles[s][: i + 1] for s in symbols})
        return load

    def step(self, i):
        return bot.run(self.path, get=self.get, now_ms=self.now(i), history=self.loader(i))

    def test_init(self):
        bot.init(self.path, 50, "prudent", SYMBOLS)
        with self.assertRaises(ValueError):
            bot.init(self.path, 50)  # existe déjà
        bot.init(self.path, 80, force=True)
        self.assertEqual(bot.load(self.path)["initial"], 80)
        with self.assertRaises(ValueError):
            bot.init(self.path, 50, "yolo", force=True)
        with self.assertRaises(FileNotFoundError):
            bot.load(Path(self.tmp.name) / "absent.json")

    def test_un_jour_puis_rien_puis_le_lendemain(self):
        bot.init(self.path, 1000, "equilibre", SYMBOLS)
        first = self.step(600)
        self.assertTrue(first.new and first.refit)
        self.assertGreater(len(first.orders), 0)
        self.assertNotIn("DOWN", first.state["book"]["holdings"])
        again = self.step(600)
        self.assertFalse(again.new)  # même clôture : rien
        nxt = self.step(601)
        self.assertTrue(nxt.new)
        self.assertFalse(nxt.refit)  # pas avant 6 mois
        state = bot.load(self.path)
        self.assertEqual(len(state["history"]), 2)
        json.dumps(state)  # l'état reste du JSON valide

    def test_le_direct_fait_comme_le_backtest(self):
        bot.init(self.path, 1000, "equilibre", SYMBOLS)
        step = self.step(650)
        model = TrendVolTarget(**bot._params(step.state["params"]))
        model.prepare(align({s: c[:651] for s, c in self.candles.items()}))
        self.assertEqual(step.state["snapshot"]["target"], model.weights(650))

    def test_performance(self):
        bot.init(self.path, 1000, "equilibre", SYMBOLS)
        for i in (600, 601, 602):
            self.step(i)
        perf = bot.performance(bot.load(self.path))
        self.assertEqual(perf["days"], 3)
        self.assertGreaterEqual(perf["drawdown"], 0)


class ResumeTest(unittest.TestCase):
    def state(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "etat.json"
            candles = history()
            get = FakeBinance({s + "USDT": c for s, c in candles.items()})
            bot.init(path, 1000, "equilibre", SYMBOLS)
            for i in (600, 601):
                bot.run(path, get=get, now_ms=candles["BTC"][i].time + DAY + 1,
                        history=lambda symbols: align({s: candles[s] for s in symbols}))
            return bot.load(path)

    def test_resume(self):
        title, lines = brief.build(self.state())
        text = "\n".join(lines)
        self.assertTrue(title.startswith("Wyck · "))
        for needle in ("argent fictif", "Portefeuille", "Positions", "cash", "Risque", "réentraînement"):
            self.assertIn(needle, text)

    def test_resume_avant_le_premier_lancement(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = bot.init(Path(tmp) / "e.json")
        self.assertIn("pas encore tourné", brief.build(state)[1][0])

    def test_format_francais(self):
        self.assertEqual(brief.money(1234.5), "1 234,50 $")
        self.assertEqual(brief.pct(0.123), "+12,3 %")
        self.assertEqual(brief.pct(-0.00001), "+0,0 %")
        self.assertEqual(brief.date_fr(0), "jeudi 1 janvier 1970")
        self.assertEqual(brief.trend_words(4, 4), "hausse nette")
        self.assertEqual(brief.trend_words(0, 4), "baisse")

    def test_tableau_de_bord(self):
        page = dashboard.render(self.state())
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        for needle in ("Valeur du portefeuille", "Positions", "Marché", "chart-data"):
            self.assertIn(needle, page)
        with tempfile.TemporaryDirectory() as tmp:
            empty = dashboard.render(bot.init(Path(tmp) / "e.json"))
        self.assertIn("apparaîtra", empty)


class NotificationTest(unittest.TestCase):
    def setUp(self):
        self.sent = []

    def post(self, url, body, headers):
        self.sent.append((url, json.loads(body.decode("utf-8")), headers))

    def test_rien_de_configure(self):
        self.assertEqual(notify.send("t", "m", env={}, post=self.post), [])
        self.assertEqual(self.sent, [])

    def test_ntfy_et_discord(self):
        env = {"WYCK_NTFY_TOPIC": "sujet-secret", "WYCK_DISCORD_WEBHOOK": "https://discord.test/hook"}
        used = notify.send("Wyck · 50 $", "é" * 5000, env=env, post=self.post, click="https://x.test")
        self.assertEqual(used, ["ntfy", "discord"])
        url, payload, _ = self.sent[0]
        self.assertEqual(url, "https://ntfy.sh")
        self.assertEqual(payload["topic"], "sujet-secret")
        self.assertEqual(payload["click"], "https://x.test")
        self.assertLessEqual(len(payload["message"]), 3900)
        self.assertLessEqual(len(self.sent[1][1]["content"]), 2000)


if __name__ == "__main__":
    unittest.main()
