"""Mesures de performance d'un backtest.

Les cryptomonnaies s'échangent 24 h/24, 7 j/7 : une année compte 365 jours de cotation.
"""

from __future__ import annotations

import math
import statistics
from typing import Sequence

from .backtest import Result, Trade

PERIODS_PER_YEAR = {"1h": 24 * 365, "4h": 6 * 365, "1d": 365}


def returns(equity: Sequence[float]) -> list[float]:
    return [b / a - 1 for a, b in zip(equity, equity[1:]) if a > 0]


def total_return(equity: Sequence[float]) -> float:
    return equity[-1] / equity[0] - 1 if equity and equity[0] > 0 else 0.0


def cagr(equity: Sequence[float], periods_per_year: int) -> float:
    """Rendement annualisé."""
    if len(equity) < 2 or equity[0] <= 0 or equity[-1] <= 0:
        return 0.0
    years = (len(equity) - 1) / periods_per_year
    return (equity[-1] / equity[0]) ** (1 / years) - 1


def max_drawdown(equity: Sequence[float]) -> float:
    """Pire baisse depuis un sommet, en fraction positive (0.5 = -50 %)."""
    peak = -math.inf
    worst = 0.0
    for value in equity:
        peak = max(peak, value)
        if peak > 0:
            worst = max(worst, 1 - value / peak)
    return worst


def sharpe(equity: Sequence[float], periods_per_year: int) -> float:
    """Ratio de Sharpe annualisé (taux sans risque à 0)."""
    r = returns(equity)
    if len(r) < 2:
        return 0.0
    deviation = statistics.stdev(r)
    if deviation == 0:
        return 0.0
    return statistics.mean(r) / deviation * math.sqrt(periods_per_year)


def win_rate(trades: Sequence[Trade]) -> float:
    return sum(t.pnl > 0 for t in trades) / len(trades) if trades else 0.0


def summary(result: Result, interval: str, start: int = 0) -> dict[str, float]:
    """Résumé chiffré, éventuellement à partir de la bougie `start` (période de test)."""
    ppy = PERIODS_PER_YEAR[interval]
    equity = result.equity[start:]
    first_time = result.candles[start].time
    trades = [t for t in result.trades if t.entry_time >= first_time]
    exposure = result.exposure[start:]
    return {
        "final": equity[-1] / equity[0] * result.initial,
        "total_return": total_return(equity),
        "cagr": cagr(equity, ppy),
        "max_drawdown": max_drawdown(equity),
        "sharpe": sharpe(equity, ppy),
        "trades": len(trades),
        "win_rate": win_rate(trades),
        "exposure": sum(exposure) / len(exposure) if exposure else 0.0,
    }
