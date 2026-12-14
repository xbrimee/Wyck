"""Plusieurs cryptomonnaies alignées sur le même calendrier.

Biais du survivant : la liste ci-dessous contient des cryptos qui existent encore aujourd'hui.
Une crypto disparue entre-temps n'y figure pas, ce qui embellit un peu le passé. On limite
l'effet en prenant des cryptos déjà grosses avant 2021, et chacune n'entre dans les calculs
qu'à partir de sa cotation sur Binance.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .data import GetJson, fetch_candles, http_get_json, load_history

DEFAULT_UNIVERSE = [
    "BTC", "ETH", "BNB", "XRP", "ADA", "LTC", "LINK", "DOGE",
    "TRX", "BCH", "XLM", "ETC", "SOL", "AVAX", "DOT",
]
QUOTE = "USDT"


@dataclass
class Market:
    """Cours alignés : closes[s][t] est la clôture de s le jour t (None avant sa cotation)."""

    times: list[int]
    symbols: list[str]
    opens: dict[str, list[Optional[float]]]
    closes: dict[str, list[Optional[float]]]
    interval: str = "1d"
    cache: dict = field(default_factory=dict, repr=False, compare=False)  # calculs partagés entre modèles

    def __len__(self) -> int:
        return len(self.times)

    def listed(self, symbol: str, t: int) -> bool:
        return self.closes[symbol][t] is not None

    def slice(self, start: int, end: int | None = None) -> "Market":
        end = len(self.times) if end is None else end
        return Market(
            self.times[start:end],
            list(self.symbols),
            {s: v[start:end] for s, v in self.opens.items()},
            {s: v[start:end] for s, v in self.closes.items()},
            self.interval,
        )


def align(candles_by_symbol: dict, interval: str = "1d") -> Market:
    """Aligne des historiques sur un même calendrier.

    Un jour manquant après la cotation (panne de la bourse) reprend le dernier cours connu :
    la position ne disparaît pas pour autant.
    """
    times = sorted({c.time for candles in candles_by_symbol.values() for c in candles})
    index = {t: i for i, t in enumerate(times)}
    opens: dict[str, list[Optional[float]]] = {}
    closes: dict[str, list[Optional[float]]] = {}
    for symbol, candles in candles_by_symbol.items():
        o: list[Optional[float]] = [None] * len(times)
        c: list[Optional[float]] = [None] * len(times)
        for candle in candles:
            o[index[candle.time]] = candle.open
            c[index[candle.time]] = candle.close
        last = None
        for t in range(len(times)):
            if c[t] is None and last is not None:
                o[t] = c[t] = last
            last = c[t] if c[t] is not None else last
        opens[symbol], closes[symbol] = o, c
    return Market(times, list(candles_by_symbol), opens, closes, interval)


def load_market(
    symbols: list[str] | None = None,
    quote: str = QUOTE,
    interval: str = "1d",
    start: str = "2018-01-01",
    cache_dir: Path = Path("data"),
) -> Market:
    """Historique complet de chaque crypto (avec cache), pour les backtests."""
    symbols = symbols or DEFAULT_UNIVERSE
    histories = {}
    for symbol in symbols:
        candles = load_history(symbol + quote, interval, start, cache_dir)
        if candles:
            histories[symbol] = candles
    return align(histories, interval)


def recent_market(
    symbols: list[str],
    quote: str = QUOTE,
    interval: str = "1d",
    days: int = 400,
    get: GetJson = http_get_json,
    now_ms: int | None = None,
) -> Market:
    """Les derniers jours de chaque crypto, pour le bot en direct."""
    histories = {}
    for symbol in symbols:
        candles = fetch_candles(symbol + quote, interval, limit=days, get=get, now_ms=now_ms)
        if candles:
            histories[symbol] = candles
    return align(histories, interval)
