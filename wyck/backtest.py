"""Moteur de backtest et portefeuille simulé (le même sert au paper trading).

Pour rester honnête avec le passé :
- la décision est prise à la clôture de la bougie i, avec les seules données connues à ce moment ;
- elle est exécutée à l'ouverture de la bougie i + 1 ;
- chaque ordre paie des frais (0,1 % par défaut, comme Binance) et un glissement de prix.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional

from .data import Candle
from .strategies import Strategy


@dataclass
class Trade:
    entry_time: int
    entry_price: float
    exit_time: int
    exit_price: float
    cost: float  # montant total engagé, frais compris
    proceeds: float  # montant récupéré, frais déduits

    @property
    def pnl(self) -> float:
        return self.proceeds - self.cost

    @property
    def return_pct(self) -> float:
        return self.pnl / self.cost if self.cost else 0.0


@dataclass
class Portfolio:
    cash: float
    qty: float = 0.0
    fee: float = 0.001
    slippage: float = 0.0005
    min_trade: float = 0.01  # n'ajuste pas la position pour moins de 1 % du capital
    fees_paid: float = 0.0
    trades: list[Trade] = field(default_factory=list)
    open_time: Optional[int] = None
    open_price: float = 0.0
    open_cost: float = 0.0
    open_proceeds: float = 0.0

    def equity(self, price: float) -> float:
        return self.cash + self.qty * price

    def exposure(self, price: float) -> float:
        total = self.equity(price)
        return self.qty * price / total if total > 0 else 0.0

    def rebalance(self, target: float, price: float, time: int) -> Optional[str]:
        """Achète ou vend pour que `target` (0 à 1) du capital soit investi. Renvoie l'ordre passé."""
        target = min(max(target, 0.0), 1.0)
        total = self.equity(price)
        diff = target * total - self.qty * price
        if total <= 0 or abs(diff) < self.min_trade * total:
            return None

        if diff > 0:
            spend = min(diff, self.cash)
            fill = price * (1 + self.slippage)
            fee = spend * self.fee
            bought = (spend - fee) / fill
            if self.qty == 0:
                self.open_time, self.open_price = time, fill
                self.open_cost = self.open_proceeds = 0.0
            self.cash -= spend
            self.qty += bought
            self.open_cost += spend
            self.fees_paid += fee
            return f"achat de {bought:.6f} à {fill:,.2f}".replace(",", " ")

        sold = self.qty if target == 0 else min(self.qty, -diff / price)
        fill = price * (1 - self.slippage)
        gross = sold * fill
        fee = gross * self.fee
        self.cash += gross - fee
        self.qty -= sold
        self.open_proceeds += gross - fee
        self.fees_paid += fee
        if self.qty <= 1e-12:
            self.qty = 0.0
            self.trades.append(Trade(self.open_time or time, self.open_price, time, fill,
                                     self.open_cost, self.open_proceeds))
            self.open_time = None
        return f"vente de {sold:.6f} à {fill:,.2f}".replace(",", " ")

    def to_dict(self) -> dict:
        data = asdict(self)
        data["trades"] = [asdict(t) for t in self.trades]
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Portfolio":
        data = dict(data)
        trades = [Trade(**t) for t in data.pop("trades", [])]
        return cls(trades=trades, **data)


@dataclass
class Result:
    strategy: str
    candles: list[Candle]
    equity: list[float]  # valeur du portefeuille à chaque clôture
    exposure: list[float]  # part investie à chaque clôture
    trades: list[Trade]
    fees_paid: float
    initial: float


def run(
    candles: list[Candle],
    strategy: Strategy,
    cash: float = 1000.0,
    fee: float = 0.001,
    slippage: float = 0.0005,
) -> Result:
    if not candles:
        raise ValueError("aucune bougie à tester")
    strategy.prepare(candles)
    book = Portfolio(cash=cash, fee=fee, slippage=slippage)
    equity: list[float] = []
    exposure: list[float] = []
    pending: Optional[float] = None

    for i, candle in enumerate(candles):
        if pending is not None:
            book.rebalance(pending, candle.open, candle.time)
            pending = None
        equity.append(book.equity(candle.close))
        exposure.append(book.exposure(candle.close))
        pending = strategy.target(i)

    return Result(strategy.label(), candles, equity, exposure, list(book.trades), book.fees_paid, cash)
