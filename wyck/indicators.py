"""Indicateurs techniques, calculés en une passe.

Règle commune : la valeur à l'indice i n'utilise que les données jusqu'à i inclus.
Aucun indicateur ne regarde le futur (vérifié dans tests/test_strategies.py).
Avant d'avoir assez d'historique, la valeur est None.
"""

from __future__ import annotations

from collections import deque
from typing import Optional, Sequence

Series = list[Optional[float]]


def sma(values: Sequence[float], n: int) -> Series:
    """Moyenne mobile simple sur n périodes."""
    out: Series = []
    total = 0.0
    for i, v in enumerate(values):
        total += v
        if i >= n:
            total -= values[i - n]
        out.append(total / n if i >= n - 1 else None)
    return out


def ema(values: Sequence[float], n: int) -> Series:
    """Moyenne mobile exponentielle, amorcée par la moyenne simple des n premières valeurs."""
    out: Series = []
    k = 2 / (n + 1)
    current: float | None = None
    for i, v in enumerate(values):
        if i < n - 1:
            out.append(None)
            continue
        current = sum(values[:n]) / n if current is None else v * k + current * (1 - k)
        out.append(current)
    return out


def rsi(values: Sequence[float], n: int = 14) -> Series:
    """RSI de Wilder (0 à 100)."""
    out: Series = [None] * len(values)
    if len(values) <= n:
        return out
    gains = losses = 0.0
    for i in range(1, n + 1):
        change = values[i] - values[i - 1]
        gains += max(change, 0.0)
        losses += max(-change, 0.0)
    avg_gain, avg_loss = gains / n, losses / n
    out[n] = _rsi_value(avg_gain, avg_loss)
    for i in range(n + 1, len(values)):
        change = values[i] - values[i - 1]
        avg_gain = (avg_gain * (n - 1) + max(change, 0.0)) / n
        avg_loss = (avg_loss * (n - 1) + max(-change, 0.0)) / n
        out[i] = _rsi_value(avg_gain, avg_loss)
    return out


def _rsi_value(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    return 100 - 100 / (1 + avg_gain / avg_loss)


def rolling_max(values: Sequence[float], n: int) -> Series:
    """Plus haut des n dernières valeurs (fenêtre glissante, O(len))."""
    return _rolling(values, n, lambda a, b: a >= b)


def rolling_min(values: Sequence[float], n: int) -> Series:
    """Plus bas des n dernières valeurs."""
    return _rolling(values, n, lambda a, b: a <= b)


def _rolling(values: Sequence[float], n: int, keeps) -> Series:
    out: Series = []
    window: deque[int] = deque()  # indices, valeurs « dominantes » en tête
    for i, v in enumerate(values):
        while window and keeps(v, values[window[-1]]):
            window.pop()
        window.append(i)
        if window[0] <= i - n:
            window.popleft()
        out.append(values[window[0]] if i >= n - 1 else None)
    return out
