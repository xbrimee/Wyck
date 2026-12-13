"""Stratégies de trading.

Une stratégie répond à une seule question, à la clôture de chaque bougie :
quelle part du capital doit être investie ? 1.0 = tout, 0.0 = rien, None = ne rien changer.
Le moteur exécute la décision à l'ouverture de la bougie suivante.
"""

from __future__ import annotations

from typing import Optional

from . import indicators as ind
from .data import Candle


class Strategy:
    name = "base"
    defaults: dict[str, float] = {}

    def __init__(self, **params: float) -> None:
        unknown = set(params) - set(self.defaults)
        if unknown:
            raise ValueError(f"{self.name} : paramètre inconnu {', '.join(sorted(unknown))}")
        self.params = {**self.defaults, **params}

    def prepare(self, candles: list[Candle]) -> None:
        """Calcule les indicateurs une fois pour toute la série (chacun reste causal)."""

    def target(self, i: int) -> Optional[float]:
        raise NotImplementedError

    def label(self) -> str:
        if not self.params:
            return self.name
        args = ", ".join(f"{k}={_fmt(v)}" for k, v in self.params.items())
        return f"{self.name}({args})"


class BuyAndHold(Strategy):
    """Référence : acheter au début et ne plus rien toucher."""

    name = "hold"

    def target(self, i: int) -> Optional[float]:
        return 1.0


class SmaCross(Strategy):
    """Suivi de tendance : investi quand la moyenne courte est au-dessus de la longue."""

    name = "sma"
    defaults = {"fast": 20, "slow": 100}

    def __init__(self, **params: float) -> None:
        super().__init__(**params)
        if self.params["fast"] >= self.params["slow"]:
            raise ValueError("sma : fast doit être plus petit que slow")

    def prepare(self, candles: list[Candle]) -> None:
        closes = [c.close for c in candles]
        self.fast = ind.sma(closes, int(self.params["fast"]))
        self.slow = ind.sma(closes, int(self.params["slow"]))

    def target(self, i: int) -> Optional[float]:
        fast, slow = self.fast[i], self.slow[i]
        if fast is None or slow is None:
            return None
        return 1.0 if fast > slow else 0.0


class RsiReversion(Strategy):
    """Retour à la moyenne : achète quand le RSI est très bas, revend quand il est très haut."""

    name = "rsi"
    defaults = {"period": 14, "low": 30, "high": 70}

    def prepare(self, candles: list[Candle]) -> None:
        self.rsi = ind.rsi([c.close for c in candles], int(self.params["period"]))

    def target(self, i: int) -> Optional[float]:
        value = self.rsi[i]
        if value is None:
            return None
        if value < self.params["low"]:
            return 1.0
        if value > self.params["high"]:
            return 0.0
        return None


class Breakout(Strategy):
    """Cassure (canal de Donchian) : achète au plus haut de N jours, revend au plus bas de M jours."""

    name = "breakout"
    defaults = {"entry": 20, "exit": 10}

    def prepare(self, candles: list[Candle]) -> None:
        self.closes = [c.close for c in candles]
        self.highs = ind.rolling_max([c.high for c in candles], int(self.params["entry"]))
        self.lows = ind.rolling_min([c.low for c in candles], int(self.params["exit"]))

    def target(self, i: int) -> Optional[float]:
        if i == 0:
            return None
        # Canal des bougies précédentes : la bougie i ne peut pas « casser » son propre plus haut.
        high, low = self.highs[i - 1], self.lows[i - 1]
        if high is None or low is None:
            return None
        if self.closes[i] > high:
            return 1.0
        if self.closes[i] < low:
            return 0.0
        return None


STRATEGIES: dict[str, type[Strategy]] = {
    s.name: s for s in (BuyAndHold, SmaCross, RsiReversion, Breakout)
}


def build(name: str, **params: float) -> Strategy:
    if name not in STRATEGIES:
        raise ValueError(f"stratégie inconnue : {name} (choix : {', '.join(STRATEGIES)})")
    return STRATEGIES[name](**params)


def parse_params(pairs: list[str] | None) -> dict[str, float]:
    """['fast=20', 'slow=100'] -> {'fast': 20.0, 'slow': 100.0}"""
    params: dict[str, float] = {}
    for pair in pairs or []:
        key, sep, value = pair.partition("=")
        if not sep:
            raise ValueError(f"paramètre attendu sous la forme nom=valeur : {pair}")
        params[key.strip()] = float(value)
    return params


def _fmt(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)
