"""Modèles de portefeuille : à chaque clôture, quelle part du capital mettre sur chaque crypto ?

Le modèle principal, TrendVolTarget, suit les méthodes les plus étayées par la recherche :
- tendance sur plusieurs horizons (time-series momentum, Moskowitz, Ooi et Pedersen, 2012),
  en position acheteuse seulement : sur les cryptos, la vente à découvert marche mal ;
- taille de chaque position selon sa volatilité, puis volatilité visée pour tout le portefeuille
  (Moreira et Muir, 2017 ; Harvey et al., 2018) ;
- en option, seulement les cryptos les plus fortes (momentum relatif, Liu, Tsyvinski et Wu, 2022).

Chaque calcul n'utilise que les données connues à la clôture du jour t.
"""

from __future__ import annotations

import math
from typing import Optional

from .universe import Market

Weights = dict[str, float]


class Model:
    name = "modele"

    def prepare(self, market: Market) -> None:
        self.market = market

    def weights(self, t: int) -> Optional[Weights]:
        """Poids visés après la clôture du jour t (None = ne rien changer)."""
        raise NotImplementedError

    def label(self) -> str:
        return self.name


class HoldOne(Model):
    """Référence : tout sur une seule crypto, sans jamais vendre."""

    def __init__(self, symbol: str = "BTC") -> None:
        self.symbol = symbol
        self.name = f"hold-{symbol.lower()}"

    def weights(self, t: int) -> Optional[Weights]:
        return {self.symbol: 1.0} if self.market.listed(self.symbol, t) else None


class EqualWeight(Model):
    """Référence : toutes les cryptos cotées à parts égales, rééquilibrées chaque mois."""

    name = "equal-weight"

    def weights(self, t: int) -> Optional[Weights]:
        if t > 0 and _month(self.market.times[t]) == _month(self.market.times[t - 1]):
            return None
        listed = [s for s in self.market.symbols if self.market.listed(s, t)]
        return {s: 1 / len(listed) for s in listed} if listed else None


class TrendVolTarget(Model):
    name = "trend"

    def __init__(
        self,
        lookbacks: tuple[int, ...] = (20, 60, 120, 240),
        vol_window: int = 60,
        fast_vol: int = 20,
        target_vol: float = 0.40,
        max_weight: float = 0.35,
        top_k: int = 0,
    ) -> None:
        if not lookbacks or min(lookbacks) < 2:
            raise ValueError("trend : les horizons doivent être d'au moins 2 jours")
        if not 0 < target_vol <= 3:
            raise ValueError("trend : target_vol attendu entre 0 et 3 (0.40 = 40 % par an)")
        if not 0 < max_weight <= 1:
            raise ValueError("trend : max_weight attendu entre 0 et 1")
        self.lookbacks = tuple(sorted(int(x) for x in lookbacks))
        self.vol_window = int(vol_window)
        self.fast_vol = int(fast_vol) if fast_vol else 0
        self.target_vol = float(target_vol)
        self.max_weight = float(max_weight)
        self.top_k = int(top_k)

    def label(self) -> str:
        top = f", top={self.top_k}" if self.top_k else ""
        return (f"trend({'/'.join(map(str, self.lookbacks))}, vol={self.target_vol:.0%}, "
                f"max={self.max_weight:.0%}{top})")

    def params(self) -> dict:
        return {"lookbacks": list(self.lookbacks), "vol_window": self.vol_window, "fast_vol": self.fast_vol,
                "target_vol": self.target_vol, "max_weight": self.max_weight, "top_k": self.top_k}

    # --- Préparation : séries causales calculées une seule fois ---

    def prepare(self, market: Market) -> None:
        super().prepare(market)
        self.annual = math.sqrt(_periods_per_year(market.interval))
        self.since, self.returns = _daily_returns(market)
        # Sommes glissantes pour les variances et covariances, calculées une fois par marché.
        # Deux fenêtres : la lente (stable) et la rapide (réagit vite quand le marché s'emballe).
        self.sum1: dict[int, dict[str, list[float]]] = {}
        self.sum2: dict[int, dict[tuple[str, str], list[float]]] = {}
        for win in self._windows():
            self.sum1[win], self.sum2[win] = _rolling_moments(market, win)

    def _cov(self, a: str, b: str, t: int, window: int | None = None) -> float:
        w = window or self.vol_window
        s1 = self.sum1[w]
        return (self.sum2[w][(a, b)][t] - s1[a][t] * s1[b][t] / w) / (w - 1)

    def _windows(self) -> list[int]:
        return [self.vol_window] + ([self.fast_vol] if self.fast_vol else [])

    def ready(self, s: str, t: int) -> bool:
        first = self.since[s]
        return first is not None and t - first >= max(self.lookbacks[-1], self.vol_window, self.fast_vol)

    def signal(self, s: str, t: int) -> float:
        """Part des horizons où le cours est au-dessus de son niveau d'il y a L jours (0 à 1)."""
        closes = self.market.closes[s]
        return sum(closes[t] > closes[t - L] for L in self.lookbacks) / len(self.lookbacks)

    def score(self, s: str, t: int) -> float:
        """Force de la tendance, corrigée du risque : sert à classer les cryptos entre elles."""
        closes = self.market.closes[s]
        daily_vol = math.sqrt(max(self._cov(s, s, t), 1e-12))
        return sum(math.log(closes[t] / closes[t - L]) / (daily_vol * math.sqrt(L))
                   for L in self.lookbacks) / len(self.lookbacks)

    def volatility(self, s: str, t: int) -> float:
        """Volatilité annualisée : la plus forte des deux fenêtres, par prudence."""
        return max(math.sqrt(max(self._cov(s, s, t, w), 0.0)) for w in self._windows()) * self.annual

    # --- Décision ---

    def portfolio_volatility(self, weights: Weights, t: int) -> float:
        """Volatilité annuelle d'un panier, covariances comprises (la plus forte des deux fenêtres)."""
        names = [s for s, w in weights.items() if w and self.ready(s, t)]
        if not names:
            return 0.0
        variance = max(
            sum(weights[a] * weights[b] * self._cov(a, b, t, w) for a in names for b in names)
            for w in self._windows()
        )
        return math.sqrt(max(variance, 0.0)) * self.annual

    def weights(self, t: int) -> Optional[Weights]:
        candidates = {}
        for s in self.market.symbols:
            if not self.ready(s, t):
                continue
            sig = self.signal(s, t)
            vol = self.volatility(s, t)
            if sig > 0 and vol > 0:
                candidates[s] = sig / vol  # parité de risque : moins de poids aux plus agitées
        if self.top_k and len(candidates) > self.top_k:
            best = sorted(candidates, key=lambda s: self.score(s, t), reverse=True)[: self.top_k]
            candidates = {s: candidates[s] for s in best}
        if not candidates:
            return {}

        # Volatilité du panier, puis mise à l'échelle vers la cible.
        scale = self.target_vol / max(self.portfolio_volatility(candidates, t), 1e-9)
        weights = {s: min(raw * scale, self.max_weight) for s, raw in candidates.items()}

        total = sum(weights.values())
        if total > 1:  # pas d'emprunt : au plus 100 % investi
            weights = {s: v / total for s, v in weights.items()}
        return weights

    def explain(self, t: int) -> dict[str, dict]:
        """Pour chaque crypto : signal (0 à 1), volatilité annuelle, force relative. Sert au résumé."""
        out = {}
        for s in self.market.symbols:
            if not self.ready(s, t):
                out[s] = {"ready": False}
                continue
            out[s] = {
                "ready": True,
                "signal": self.signal(s, t),
                "up": sum(self.market.closes[s][t] > self.market.closes[s][t - L] for L in self.lookbacks),
                "horizons": len(self.lookbacks),
                "vol": self.volatility(s, t),
                "score": self.score(s, t),
            }
        return out


def _daily_returns(market: Market) -> tuple[dict, dict]:
    """Rendements journaliers (0 avant la cotation) et premier jour coté, mis en cache sur le marché."""
    if "returns" not in market.cache:
        since, returns = {}, {}
        for s in market.symbols:
            closes = market.closes[s]
            first = next((t for t, c in enumerate(closes) if c is not None), None)
            since[s] = first
            returns[s] = [
                closes[t] / closes[t - 1] - 1 if first is not None and t > first else 0.0
                for t in range(len(closes))
            ]
        market.cache["returns"] = (since, returns)
    return market.cache["returns"]


def _rolling_moments(market: Market, window: int) -> tuple[dict, dict]:
    """Sommes glissantes des rendements et de leurs produits deux à deux, en O(jours · actifs²)."""
    key = ("moments", window)
    if key not in market.cache:
        _, returns = _daily_returns(market)
        symbols = market.symbols
        sum1 = {s: _rolling_sum(returns[s], window) for s in symbols}
        sum2: dict[tuple[str, str], list[float]] = {}
        for i, a in enumerate(symbols):
            for b in symbols[i:]:
                products = [x * y for x, y in zip(returns[a], returns[b])]
                sum2[(a, b)] = sum2[(b, a)] = _rolling_sum(products, window)
        market.cache[key] = (sum1, sum2)
    return market.cache[key]


def _rolling_sum(values: list[float], n: int) -> list[float]:
    out, total = [], 0.0
    for i, v in enumerate(values):
        total += v
        if i >= n:
            total -= values[i - n]
        out.append(total)
    return out


def _month(time_ms: int) -> int:
    from datetime import datetime, timezone
    d = datetime.fromtimestamp(time_ms / 1000, tz=timezone.utc)
    return d.year * 12 + d.month


def _periods_per_year(interval: str) -> int:
    return {"1h": 24 * 365, "4h": 6 * 365, "1d": 365}[interval]


def build_model(name: str, **params) -> Model:
    if name == "trend":
        if "lookbacks" in params and isinstance(params["lookbacks"], str):
            params["lookbacks"] = tuple(int(x) for x in params["lookbacks"].split("/"))
        return TrendVolTarget(**params)
    if name == "equal-weight":
        return EqualWeight()
    if name.startswith("hold-"):
        return HoldOne(name[5:].upper())
    raise ValueError(f"modèle inconnu : {name} (choix : trend, equal-weight, hold-btc, hold-eth…)")
