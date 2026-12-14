"""Graphique de la valeur du portefeuille, en SVG, sans bibliothèque externe."""

from __future__ import annotations

from datetime import datetime, timezone
from html import escape
import math
from typing import Sequence, Union

from .data import Candle

COLORS = ["#0F766E", "#C2410C", "#1D4ED8", "#7C3AED"]
REFERENCE = "#9CA3AF"  # l'achat simple (hold, hold-btc), toujours en gris
SECOND_REFERENCE = "#D6A35C"  # le panier à parts égales


def _color(label: str, k: int) -> str:
    if label.startswith("hold"):
        return REFERENCE
    if label == "equal-weight":
        return SECOND_REFERENCE
    return COLORS[k % len(COLORS)]


def equity_svg(
    candles: Sequence[Union[Candle, int]],
    series: Sequence[tuple[str, Sequence[float]]],
    title: str = "",
    currency: str = "€",
    width: int = 960,
    height: int = 380,
    log: bool = False,
) -> str:
    """Courbes de valeur du portefeuille ; la première série est mise en avant.

    `candles` : les bougies ou directement leurs heures (ms). `log` : échelle logarithmique,
    plus juste sur plusieurs années (une même hausse en % a la même hauteur).
    """
    left, right, top, bottom = 64, 24, 84, 40
    plot_w, plot_h = width - left - right, height - top - bottom
    values = [v for _, s in series for v in s]
    low, high = min(values), max(values)
    if high == low:
        high = low + 1
    if log:
        low, high = low / 1.15, high * 1.15
    else:
        pad = (high - low) * 0.05
        low, high = max(low - pad, 0), high + pad
    scale = (lambda v: math.log10(max(v, 1e-9))) if log else (lambda v: v)

    def x(i: int) -> float:
        return left + plot_w * i / max(len(candles) - 1, 1)

    def y(v: float) -> float:
        return top + plot_h * (1 - (scale(v) - scale(low)) / (scale(high) - scale(low)))

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'font-family="system-ui, -apple-system, Segoe UI, sans-serif" font-size="12">',
        f'<rect width="{width}" height="{height}" fill="#FFFFFF"/>',
    ]
    if title:
        parts.append(f'<text x="{left}" y="26" font-size="15" font-weight="600" fill="#111827">{escape(title)}</text>')

    for v in (_log_ticks(low, high) if log else _nice_ticks(low, high, 5)):
        parts.append(f'<line x1="{left}" x2="{width - right}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="#E5E7EB"/>')
        parts.append(f'<text x="{left - 8}" y="{y(v) + 4:.1f}" text-anchor="end" fill="#6B7280">'
                     f'{_money(v)} {escape(currency)}</text>')

    last_year = None
    for i, c in enumerate(candles):
        stamp = c if isinstance(c, int) else c.time
        year = datetime.fromtimestamp(stamp / 1000, tz=timezone.utc).year
        if year != last_year and i > 0:
            parts.append(f'<text x="{x(i):.1f}" y="{height - 14}" text-anchor="middle" fill="#6B7280">{year}</text>')
        last_year = year

    for k, (label, s) in reversed(list(enumerate(series))):
        points = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(s))
        stroke = 2.2 if k == 0 else 1.5
        parts.append(f'<polyline points="{points}" fill="none" stroke="{_color(label, k)}" '
                     f'stroke-width="{stroke}" stroke-linejoin="round"/>')

    legend_x, legend_y = left, 54
    for k, (label, s) in enumerate(series):
        text = f"{label} : {_money(s[-1])} {currency}"
        item = 18 + len(text) * 5.9 + 24
        if legend_x + item > width - right:
            legend_x, legend_y = left, legend_y + 18
        parts.append(f'<rect x="{legend_x:.0f}" y="{legend_y - 5}" width="12" height="3" fill="{_color(label, k)}"/>')
        parts.append(f'<text x="{legend_x + 18:.0f}" y="{legend_y}" fill="#374151">{escape(text)}</text>')
        legend_x += item

    parts.append("</svg>")
    return "\n".join(parts)


def _nice_ticks(low: float, high: float, count: int) -> list[float]:
    raw = (high - low) / count
    magnitude = 10 ** (len(str(int(raw))) - 1) if raw >= 1 else 1
    step = next(m * magnitude for m in (1, 2, 2.5, 5, 10) if m * magnitude >= raw)
    start = (low // step + 1) * step
    ticks = []
    v = start
    while v < high:
        ticks.append(v)
        v += step
    return ticks


def _log_ticks(low: float, high: float) -> list[float]:
    """Graduations 1-2-5 sur chaque puissance de 10."""
    ticks = []
    for power in range(math.floor(math.log10(max(low, 1e-9))), math.ceil(math.log10(high)) + 1):
        for m in (1, 2, 5):
            v = m * 10 ** power
            if low <= v <= high:
                ticks.append(v)
    return ticks


def _money(value: float) -> str:
    return f"{value:,.0f}".replace(",", " ")
