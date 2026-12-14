from wyck.data import INTERVAL_MS, Candle

DAY = INTERVAL_MS["1d"]


def candles_from(closes, opens=None, start=0):
    """Bougies journalières fabriquées à partir de cours de clôture."""
    out = []
    for i, close in enumerate(closes):
        open_ = opens[i] if opens else (closes[i - 1] if i else close)
        out.append(Candle(start + i * DAY, open_, max(open_, close), min(open_, close), close, 1.0))
    return out


def kline_rows(candles):
    """Format de réponse de l'API Binance /api/v3/klines."""
    return [[c.time, str(c.open), str(c.high), str(c.low), str(c.close), str(c.volume),
             c.time + DAY - 1, "0", 0, "0", "0", "0"] for c in candles]


class FakeBinance:
    """Remplace l'API : sert des bougies fabriquées, par pages de 1000 comme la vraie.

    `candles` : une liste de bougies, ou un dict {paire: bougies} pour plusieurs cryptos.
    """

    def __init__(self, candles):
        self.candles = candles
        self.calls = []

    def __call__(self, url):
        from urllib.parse import parse_qs, urlparse

        query = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        self.calls.append(query)
        candles = self.candles[query["symbol"]] if isinstance(self.candles, dict) else self.candles
        limit = int(query["limit"])
        if "startTime" in query:
            start = int(query["startTime"])
            selected = [c for c in candles if c.time >= start][:limit]
        elif "endTime" in query:
            end = int(query["endTime"])
            selected = [c for c in candles if c.time <= end][-limit:]
        else:
            selected = candles[-limit:]
        return kline_rows(selected)
