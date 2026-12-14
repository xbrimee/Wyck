"""Le labo : est-ce que le modèle marche vraiment, ou est-ce qu'on s'est raconté une histoire ?

Un backtest flatteur ne prouve rien : en essayant assez de réglages, on finit toujours par en
trouver un qui aurait gagné. Ce module mesure ce risque avec les outils de la recherche :

- walk-forward : les réglages sont choisis sur le passé seul, puis jugés sur la suite ;
- Sharpe dégonflé (Bailey et López de Prado, 2014) : le meilleur Sharpe attendu par pur hasard
  quand on teste N réglages, et la probabilité que le nôtre fasse mieux que ce hasard ;
- probabilité de surapprentissage, PBO (Bailey, Borwein, López de Prado et Zhu, 2017) :
  à quelle fréquence le meilleur réglage du passé finit dans la moitié basse ensuite ;
- bootstrap par blocs (Politis et Romano, 1994) : un intervalle de confiance plutôt qu'un chiffre.
"""

from __future__ import annotations

import itertools
import math
import random
import statistics
from dataclasses import dataclass, field
from statistics import NormalDist
from typing import Callable, Optional, Sequence

from .engine import Run, simulate
from .models import Model, TrendVolTarget, Weights
from .universe import Market

EULER = 0.5772156649015329
YEAR = 365

# Les réglages essayés par le labo (et par le bot quand il se réentraîne).
# La volatilité visée n'en fait pas partie : c'est un choix de risque, pas un réglage à optimiser.
GRID = {
    "lookbacks": [(20, 60, 120, 240), (10, 30, 90, 180), (60, 120, 240)],
    "top_k": [0, 5],
    "fast_vol": [0, 20],
}
RISK = {"prudent": 0.25, "equilibre": 0.40, "offensif": 0.60}  # volatilité annuelle visée
WARMUP = 250  # jours d'historique nécessaires avant la première décision


def configs(grid: dict | None = None, **fixed) -> list[dict]:
    """Toutes les combinaisons de la grille ; `fixed` s'ajoute à chacune (ex. target_vol=0.4)."""
    grid = grid or GRID
    keys = list(grid)
    return [{**dict(zip(keys, values)), **fixed} for values in itertools.product(*(grid[k] for k in keys))]


# --- Statistiques de base (rendements par période, non annualisés) ---

def sharpe(returns: Sequence[float]) -> float:
    if len(returns) < 2:
        return 0.0
    sd = statistics.pstdev(returns)
    return statistics.fmean(returns) / sd if sd > 0 else 0.0


def annual_sharpe(returns: Sequence[float], periods: int = YEAR) -> float:
    return sharpe(returns) * math.sqrt(periods)


def moments(returns: Sequence[float]) -> tuple[float, float]:
    """Asymétrie et kurtosis (3 pour une loi normale)."""
    n = len(returns)
    if n < 3:
        return 0.0, 3.0
    mean = statistics.fmean(returns)
    m2 = sum((r - mean) ** 2 for r in returns) / n
    if m2 == 0:
        return 0.0, 3.0
    m3 = sum((r - mean) ** 3 for r in returns) / n
    m4 = sum((r - mean) ** 4 for r in returns) / n
    return m3 / m2 ** 1.5, m4 / m2 ** 2


def compound(returns: Sequence[float]) -> float:
    total = 1.0
    for r in returns:
        total *= 1 + r
    return total - 1


def cagr(returns: Sequence[float], periods: int = YEAR) -> float:
    growth = 1 + compound(returns)
    return growth ** (periods / len(returns)) - 1 if returns and growth > 0 else -1.0


def drawdown(returns: Sequence[float]) -> float:
    value, peak, worst = 1.0, 1.0, 0.0
    for r in returns:
        value *= 1 + r
        peak = max(peak, value)
        worst = max(worst, 1 - value / peak)
    return worst


# --- Sharpe probabiliste et dégonflé ---

def probabilistic_sharpe(returns: Sequence[float], benchmark: float = 0.0) -> float:
    """Probabilité que le vrai Sharpe dépasse `benchmark`, vu la longueur et la forme des données."""
    sr = sharpe(returns)
    skew, kurt = moments(returns)
    t = len(returns)
    denominator = 1 - skew * sr + (kurt - 1) / 4 * sr ** 2
    if t < 2 or denominator <= 0:
        return 0.0
    return NormalDist().cdf((sr - benchmark) * math.sqrt(t - 1) / math.sqrt(denominator))


def expected_max_sharpe(trials: int, variance: float) -> float:
    """Meilleur Sharpe attendu parmi `trials` stratégies sans aucun talent (par période)."""
    if trials <= 1 or variance <= 0:
        return 0.0
    z = NormalDist().inv_cdf
    return math.sqrt(variance) * ((1 - EULER) * z(1 - 1 / trials) + EULER * z(1 - 1 / (trials * math.e)))


def deflated_sharpe(returns: Sequence[float], trial_sharpes: Sequence[float]) -> tuple[float, float]:
    """(DSR, seuil) : probabilité que le Sharpe batte le meilleur des hasards, et ce seuil."""
    variance = statistics.pvariance(trial_sharpes) if len(trial_sharpes) > 1 else 0.0
    threshold = expected_max_sharpe(len(trial_sharpes), variance)
    return probabilistic_sharpe(returns, threshold), threshold


# --- Probabilité de surapprentissage (CSCV) ---

@dataclass
class Overfitting:
    pbo: float  # part des découpages où le meilleur du passé finit sous la médiane ensuite
    logits: list[float]
    degradation: float  # Sharpe hors échantillon moyen du meilleur, moins son Sharpe dans l'échantillon


def overfitting(matrix: Sequence[Sequence[float]], blocks: int = 16) -> Overfitting:
    """matrix[i][t] : rendement du réglage i au jour t. Découpe le temps en `blocks` morceaux."""
    n, length = len(matrix), min(len(row) for row in matrix)
    if n < 2 or blocks < 2 or blocks % 2 or length < blocks * 2:
        raise ValueError("labo : il faut au moins 2 réglages et assez de jours pour le découpage")
    size = length // blocks
    # Sommes par bloc : le Sharpe d'une combinaison de blocs se calcule sans tout relire.
    stats = []
    for row in matrix:
        per_block = []
        for b in range(blocks):
            chunk = row[b * size:(b + 1) * size]
            per_block.append((sum(chunk), sum(r * r for r in chunk)))
        stats.append(per_block)

    def block_sharpe(i: int, chosen: Sequence[int]) -> float:
        s1 = sum(stats[i][b][0] for b in chosen)
        s2 = sum(stats[i][b][1] for b in chosen)
        count = size * len(chosen)
        mean = s1 / count
        var = s2 / count - mean * mean
        return mean / math.sqrt(var) if var > 0 else 0.0

    logits, gaps = [], []
    everything = range(blocks)
    for train in itertools.combinations(everything, blocks // 2):
        test = [b for b in everything if b not in train]
        in_sample = [block_sharpe(i, train) for i in range(n)]
        best = max(range(n), key=in_sample.__getitem__)
        out = [block_sharpe(i, test) for i in range(n)]
        rank = sum(o < out[best] for o in out) + 1  # 1 = le pire, n = le meilleur
        w = rank / (n + 1)
        logits.append(math.log(w / (1 - w)))
        gaps.append(out[best] - in_sample[best])
    pbo = sum(l <= 0 for l in logits) / len(logits)
    return Overfitting(pbo, logits, statistics.fmean(gaps) * math.sqrt(YEAR))


# --- Bootstrap stationnaire ---

def bootstrap_indices(length: int, block: float, rng: random.Random) -> list[int]:
    """Indices tirés par blocs de longueur aléatoire (moyenne `block`) : garde les séries de jours."""
    out, i = [], rng.randrange(length)
    p = 1 / block
    for _ in range(length):
        out.append(i)
        i = rng.randrange(length) if rng.random() < p else (i + 1) % length
    return out


@dataclass
class Interval:
    low: float
    mid: float
    high: float


@dataclass
class Bootstrap:
    sharpe: Interval
    cagr: Interval
    drawdown: Interval
    beats: dict[str, float] = field(default_factory=dict)  # P(Sharpe > celui de la référence)


def bootstrap(
    returns: Sequence[float],
    references: dict[str, Sequence[float]] | None = None,
    samples: int = 1000,
    block: float = 20,
    seed: int = 7,
    level: float = 0.90,
) -> Bootstrap:
    """Rejoue l'histoire 1000 fois dans un ordre différent ; les références suivent les mêmes jours."""
    references = references or {}
    rng = random.Random(seed)
    sharpes, cagrs, drawdowns = [], [], []
    wins = {name: 0 for name in references}
    for _ in range(samples):
        idx = bootstrap_indices(len(returns), block, rng)
        sample = [returns[i] for i in idx]
        sr = annual_sharpe(sample)
        sharpes.append(sr)
        cagrs.append(cagr(sample))
        drawdowns.append(drawdown(sample))
        for name, ref in references.items():
            wins[name] += sr > annual_sharpe([ref[i] for i in idx])

    def interval(values: list[float]) -> Interval:
        values = sorted(values)
        tail = (1 - level) / 2
        pick = lambda q: values[min(int(q * len(values)), len(values) - 1)]
        return Interval(pick(tail), pick(0.5), pick(1 - tail))

    return Bootstrap(interval(sharpes), interval(cagrs), interval(drawdowns),
                     {name: count / samples for name, count in wins.items()})


# --- Walk-forward : le bot se réentraîne régulièrement, sans jamais voir la suite ---

class Switching(Model):
    """Applique à chaque période les réglages choisis à son début."""

    def __init__(self, models: list[Model], schedule: list[tuple[int, int]], name: str = "walk-forward") -> None:
        self.models = models
        self.schedule = sorted(schedule)  # (premier jour, indice du modèle)
        self.name = name

    def prepare(self, market: Market) -> None:
        super().prepare(market)
        used = {i for _, i in self.schedule}
        for i in used:
            self.models[i].prepare(market)

    def active(self, t: int) -> Optional[int]:
        current = None
        for start, i in self.schedule:
            if start <= t:
                current = i
        return current

    def weights(self, t: int) -> Optional[Weights]:
        i = self.active(t)
        return None if i is None else self.models[i].weights(t)


@dataclass
class WalkForward:
    run: Run  # portefeuille réel du walk-forward, frais de changement de réglage compris
    schedule: list[tuple[int, dict]]  # (jour, réglages choisis)
    start: int  # premier jour jugé hors échantillon
    trial_runs: list[Run]  # chaque réglage sur toute la période (pour le Sharpe dégonflé et la PBO)
    trial_params: list[dict]


def select(trial_returns: Sequence[Sequence[float]], end: int, objective: Callable = sharpe) -> int:
    """Indice du meilleur réglage avec les rendements des jours < end seulement."""
    return max(range(len(trial_returns)), key=lambda i: objective(trial_returns[i][:end]))


def walk_forward(
    market: Market,
    params: list[dict] | None = None,
    first_train: int = 365,
    refit: int = 182,
    warmup: int = WARMUP,
    factory: Callable[..., Model] = TrendVolTarget,
    **sim,
) -> WalkForward:
    """Choisit les réglages sur [warmup, b) puis les applique sur [b, b + refit), b avançant de `refit`."""
    params = params or configs()
    runs = [simulate(market, factory(**p), start=warmup, **sim) for p in params]
    trial_returns = [r.returns for r in runs]  # trial_returns[i][k] : du jour warmup+k à warmup+k+1
    first = warmup + first_train
    if first >= len(market) - 1:
        raise ValueError("labo : pas assez d'historique pour un walk-forward")

    schedule: list[tuple[int, int]] = []
    for b in range(first, len(market) - 1, refit):
        best = select(trial_returns, b - warmup)
        if not schedule or schedule[-1][1] != best:
            schedule.append((b, best))
    model = Switching([factory(**p) for p in params], schedule)
    # Le portefeuille démarre au premier jour jugé : rien de ce qui précède n'est compté.
    run = simulate(market, model, start=first, **sim)
    return WalkForward(run, [(b, params[i]) for b, i in schedule], first, runs, params)


def latest_choice(market: Market, params: list[dict], warmup: int = WARMUP, **sim) -> dict:
    """Réglages que le bot doit utiliser aujourd'hui : les meilleurs sur tout l'historique connu."""
    returns = [simulate(market, TrendVolTarget(**p), start=warmup, **sim).returns for p in params]
    return params[select(returns, len(market))]
