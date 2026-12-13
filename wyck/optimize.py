"""Recherche de paramètres avec une période de test séparée (walk-forward simple).

Le piège classique du trading algorithmique : tester 1 000 réglages sur le passé et garder
le meilleur. Il sera excellent… sur ce passé-là. Ici, les paramètres sont choisis sur la
première partie des données (entraînement), puis jugés sur la suite, jamais vue (test).
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass

from . import backtest, metrics
from .data import Candle
from .strategies import BuyAndHold, build

GRIDS: dict[str, dict[str, list[float]]] = {
    "sma": {"fast": [5, 10, 20, 30, 50], "slow": [50, 100, 150, 200]},
    "rsi": {"period": [7, 14, 21], "low": [20, 25, 30, 35], "high": [65, 70, 75, 80]},
    "breakout": {"entry": [10, 20, 30, 55], "exit": [5, 10, 20]},
}


@dataclass
class Evaluation:
    params: dict[str, float]
    train: dict[str, float]
    test: dict[str, float]
    hold_test: dict[str, float]
    tested: int


def combinations(grid: dict[str, list[float]]) -> list[dict[str, float]]:
    keys = list(grid)
    return [dict(zip(keys, values)) for values in itertools.product(*(grid[k] for k in keys))]


def walk_forward(
    candles: list[Candle],
    name: str,
    interval: str,
    split: float = 0.7,
    grid: dict[str, list[float]] | None = None,
    **options: float,
) -> Evaluation:
    grid = grid or GRIDS[name]
    cut = int(len(candles) * split)
    if cut < 50 or len(candles) - cut < 50:
        raise ValueError("pas assez de bougies pour séparer entraînement et test")
    train = candles[:cut]

    best: tuple[float, float, dict[str, float]] | None = None
    tested = 0
    for params in combinations(grid):
        try:
            strategy = build(name, **params)
        except ValueError:
            continue  # combinaison invalide (ex. fast >= slow)
        tested += 1
        s = metrics.summary(backtest.run(train, strategy, **options), interval)
        key = (s["sharpe"], s["total_return"], params)
        if best is None or key[:2] > best[:2]:
            best = key
    if best is None:
        raise ValueError("aucune combinaison de paramètres valide")
    params = best[2]

    # Toute la série est rejouée (les indicateurs ont besoin du passé), mais on ne note que la partie test.
    trained = backtest.run(train, build(name, **params), **options)
    full = backtest.run(candles, build(name, **params), **options)
    hold = backtest.run(candles, BuyAndHold(), **options)
    return Evaluation(
        params=params,
        train=metrics.summary(trained, interval),
        test=metrics.summary(full, interval, start=cut),
        hold_test=metrics.summary(hold, interval, start=cut),
        tested=tested,
    )
