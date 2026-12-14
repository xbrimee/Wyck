"""Moteur de portefeuille multi-cryptos (backtest et bot en direct).

Mêmes règles que le moteur à un seul actif :
- décision à la clôture du jour t, exécution à l'ouverture du jour t + 1 ;
- frais et glissement de prix sur chaque ordre ;
- pas d'emprunt ni de vente à découvert.
Pour limiter les frais, une position n'est ajustée que si l'écart dépasse `band`
(2 points de pourcentage par défaut) ; une entrée ou une sortie complète passe toujours.
Comme sur Binance, un ordre de moins de `min_order` (5 USDT) n'est pas passé.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional

from .models import Model, Weights
from .universe import Market


@dataclass
class Order:
    time: int
    symbol: str
    side: str  # "achat" ou "vente"
    qty: float
    price: float
    value: float
    fee: float


@dataclass
class Book:
    """Portefeuille simulé : liquidités (en USDT) et quantités détenues."""

    cash: float
    holdings: dict[str, float] = field(default_factory=dict)
    fee: float = 0.001
    slippage: float = 0.0005
    band: float = 0.02
    min_order: float = 5.0  # Binance refuse les ordres de moins de 5 USDT
    fees_paid: float = 0.0

    def value(self, prices: dict[str, Optional[float]]) -> float:
        return self.cash + sum(q * (prices.get(s) or 0.0) for s, q in self.holdings.items())

    def weights(self, prices: dict[str, Optional[float]]) -> Weights:
        total = self.value(prices)
        if total <= 0:
            return {}
        return {s: q * (prices.get(s) or 0.0) / total for s, q in self.holdings.items() if q > 0}

    def rebalance(self, target: Weights, prices: dict[str, Optional[float]], time: int) -> list[Order]:
        """Ordres pour approcher les poids visés : ventes d'abord, achats ensuite."""
        total = self.value(prices)
        current = self.weights(prices)
        orders: list[Order] = []
        symbols = set(current) | set(target)

        def gap(s: str) -> float:
            return target.get(s, 0.0) - current.get(s, 0.0)

        for s in sorted(symbols, key=gap):
            price = prices.get(s)
            if not price:
                continue
            diff = gap(s)
            held = self.holdings.get(s, 0.0) > 0
            full_exit = target.get(s, 0.0) == 0 and held
            entry = target.get(s, 0.0) > 0 and not held
            # La bande ne filtre que les ajustements : une entrée ou une sortie complète passe toujours.
            if abs(diff) < self.band and not (full_exit or entry):
                continue
            if diff < 0:
                qty = self.holdings[s] if full_exit else min(self.holdings.get(s, 0.0), -diff * total / price)
                if qty * price < self.min_order:
                    continue  # trop petit pour la bourse : on garde ce reliquat
                fill = price * (1 - self.slippage)
                gross = qty * fill
                fee = gross * self.fee
                self.cash += gross - fee
                self.holdings[s] = self.holdings.get(s, 0.0) - qty
                if self.holdings[s] <= 1e-12:
                    del self.holdings[s]
                self.fees_paid += fee
                orders.append(Order(time, s, "vente", qty, fill, gross, fee))
            elif diff > 0:
                spend = min(diff * total, self.cash)
                if spend < max(self.min_order, 1e-9):
                    continue
                fill = price * (1 + self.slippage)
                fee = spend * self.fee
                qty = (spend - fee) / fill
                self.cash -= spend
                self.holdings[s] = self.holdings.get(s, 0.0) + qty
                self.fees_paid += fee
                orders.append(Order(time, s, "achat", qty, fill, spend, fee))
        return orders

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Book":
        return cls(**data)


@dataclass
class Run:
    model: str
    market: Market
    equity: list[float]
    weights: list[Weights]  # poids réels à chaque clôture
    orders: list[Order]
    fees_paid: float
    initial: float

    @property
    def returns(self) -> list[float]:
        return [b / a - 1 for a, b in zip(self.equity, self.equity[1:])]

    @property
    def turnover(self) -> float:
        """Volume échangé par an, en multiple du capital moyen."""
        years = max(len(self.equity) - 1, 1) / 365
        average = sum(self.equity) / len(self.equity)
        return sum(o.value for o in self.orders) / average / years if average else 0.0


def prices_at(market: Market, t: int, kind: str = "close") -> dict[str, Optional[float]]:
    series = market.closes if kind == "close" else market.opens
    return {s: series[s][t] for s in market.symbols}


def simulate(
    market: Market,
    model: Model,
    cash: float = 1000.0,
    fee: float = 0.001,
    slippage: float = 0.0005,
    band: float = 0.02,
    start: int = 0,
    every: int = 1,
    min_order: float = 5.0,
) -> Run:
    """Rejoue le modèle sur le marché.

    Les jours avant `start` servent seulement à chauffer les indicateurs.
    `every` : une décision tous les N jours (moins d'ordres, donc moins de frais).
    """
    model.prepare(market)
    book = Book(cash=cash, fee=fee, slippage=slippage, band=band, min_order=min_order)
    equity: list[float] = []
    weights: list[Weights] = []
    orders: list[Order] = []
    pending: Optional[Weights] = None

    for t in range(start, len(market)):
        if pending is not None:
            orders += book.rebalance(pending, prices_at(market, t, "open"), market.times[t])
            pending = None
        closes = prices_at(market, t)
        equity.append(book.value(closes))
        weights.append(book.weights(closes))
        if (t - start) % every == 0:
            pending = model.weights(t)

    return Run(model.label(), market.slice(start), equity, weights, orders, book.fees_paid, cash)
