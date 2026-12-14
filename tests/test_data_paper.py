import tempfile
import unittest
from pathlib import Path

from wyck import data, paper
from wyck.data import fetch_candles, load_history

from helpers import DAY, FakeBinance, candles_from


class DonneesTest(unittest.TestCase):
    def test_ignore_la_bougie_en_cours(self):
        candles = candles_from([1, 2, 3])
        now = candles[-1].time + DAY // 2  # la 3e bougie n'est pas finie
        got = fetch_candles("BTCEUR", "1d", limit=5, get=FakeBinance(candles), now_ms=now)
        self.assertEqual([c.close for c in got], [1, 2])

    def test_pagination(self):
        candles = candles_from([float(i) for i in range(2500)])
        fake = FakeBinance(candles)
        got = fetch_candles("BTCEUR", "1d", start_ms=0, get=fake, now_ms=10 ** 15)
        self.assertEqual(len(got), 2500)
        self.assertEqual(len(fake.calls), 3)

    def test_intervalle_inconnu(self):
        with self.assertRaises(ValueError):
            fetch_candles("BTCEUR", "3j", get=FakeBinance([]))

    def test_cache_complete_seulement_le_manquant(self):
        candles = candles_from([float(i) for i in range(1, 41)], start=data.to_ms("2024-01-01"))
        with tempfile.TemporaryDirectory() as tmp:
            first = FakeBinance(candles[:30])
            load_history("BTCEUR", "1d", "2024-01-01", Path(tmp), get=first, now_ms=10 ** 15)
            second = FakeBinance(candles)
            got = load_history("BTCEUR", "1d", "2024-01-01", Path(tmp), get=second, now_ms=10 ** 15)
            self.assertEqual(len(got), 40)
            self.assertEqual(int(second.calls[0]["startTime"]), candles[30].time)

    def test_cache_d_une_crypto_cotee_apres_le_debut(self):
        # Cotée le 2024-03-01 alors qu'on demande depuis 2024-01-01 : pas de retéléchargement complet.
        candles = candles_from([float(i) for i in range(1, 41)], start=data.to_ms("2024-03-01"))
        with tempfile.TemporaryDirectory() as tmp:
            load_history("SOLUSDT", "1d", "2024-01-01", Path(tmp), get=FakeBinance(candles[:30]), now_ms=10 ** 15)
            second = FakeBinance(candles)
            got = load_history("SOLUSDT", "1d", "2024-01-01", Path(tmp), get=second, now_ms=10 ** 15)
            self.assertEqual(len(got), 40)
            self.assertIn("endTime", second.calls[0])  # vérifie qu'il n'existe rien avant
            self.assertEqual(int(second.calls[1]["startTime"]), candles[30].time)


class MiroirTest(unittest.TestCase):
    def test_pays_refuse_passe_par_le_miroir(self):
        import urllib.error
        seen = []

        def fake(url):
            seen.append(url)
            if url.startswith(data.KLINES_URL):
                raise urllib.error.HTTPError(url, 451, "restricted location", {}, None)
            return [1]

        original = data._get
        data._get = fake
        try:
            self.assertEqual(data.http_get_json(data.KLINES_URL + "?symbol=BTCUSDT"), [1])
        finally:
            data._get = original
        self.assertEqual(seen[1], data.MIRROR_URL + "?symbol=BTCUSDT")


class PaperTradingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / "etat.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_cycle_complet(self):
        rising = candles_from([100 + i for i in range(120)])
        paper.init(self.state, "BTCEUR", "1d", "sma", {"fast": 5, "slow": 20}, cash=50)

        messages = paper.step(self.state, get=FakeBinance(rising), now_ms=10 ** 15)
        self.assertTrue(any("achat" in m for m in messages))

        again = paper.step(self.state, get=FakeBinance(rising), now_ms=10 ** 15)
        self.assertIn("Rien de nouveau", again[0])

        report = "\n".join(paper.status(self.state))
        self.assertIn("Valeur actuelle", report)

    def test_vend_quand_la_tendance_se_retourne(self):
        up = [100 + i for i in range(60)]
        down = up + [up[-1] - 3 * i for i in range(1, 30)]
        paper.init(self.state, "BTCEUR", "1d", "sma", {"fast": 5, "slow": 20}, cash=50)
        paper.step(self.state, get=FakeBinance(candles_from(up)), now_ms=10 ** 15)
        messages = paper.step(self.state, get=FakeBinance(candles_from(down)), now_ms=10 ** 15)
        self.assertTrue(any("vente" in m for m in messages))

    def test_parametres_invalides_refuses_avant_ecriture(self):
        with self.assertRaises(ValueError):
            paper.init(self.state, "BTCEUR", "1d", "sma", {"fast": 50, "slow": 10}, cash=50)
        self.assertFalse(self.state.exists())

    def test_sans_init(self):
        with self.assertRaises(FileNotFoundError):
            paper.step(self.state, get=FakeBinance([]))


if __name__ == "__main__":
    unittest.main()
