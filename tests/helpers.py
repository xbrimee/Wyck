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
