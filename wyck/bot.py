"""Le bot en direct, en argent fictif : une décision par jour, après la clôture (00:00 UTC).

Chaque lancement :
1. télécharge les derniers cours clôturés des cryptos suivies ;
2. tous les 6 mois, refait le choix des réglages sur tout l'historique (comme le walk-forward
   du labo : le bot ne fait jamais en direct autre chose que ce qui a été testé) ;
3. calcule les poids visés et passe les ordres fictifs, au cours de clôture (sur un marché
   ouvert 24 h/24, c'est aussi le cours d'ouverture du jour suivant) ;
4. enregistre tout dans le fichier d'état : positions, historique, raisons de chaque choix.

Relancer le bot le même jour ne fait rien : il attend la prochaine clôture.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from . import validation
from .data import GetJson, http_get_json
from .engine import Book, Order, prices_at
from .models import TrendVolTarget
from .universe import DEFAULT_UNIVERSE, QUOTE, Market, load_market, recent_market

DEFAULT_STATE = Path("bot") / "etat.json"
LIVE_DAYS = 420  # assez pour l'horizon le plus long (240 j) et les volatilités
REFIT_DAYS = 182
DAY_MS = 86_400_000
HISTORY_START = "2018-01-01"


@dataclass
class Step:
    """Ce qui s'est passé lors d'un lancement."""

    new: bool  # une nouvelle clôture a été traitée
    refit: bool  # les réglages ont été recalculés
    orders: list[Order]
    state: dict


def init(
    path: Path,
    cash: float = 50.0,
    risk: str = "equilibre",
    symbols: Optional[list[str]] = None,
    force: bool = False,
) -> dict:
    if risk not in validation.RISK:
        raise ValueError(f"risque inconnu : {risk} (choix : {', '.join(validation.RISK)})")
    if cash <= 0:
        raise ValueError("le capital de départ doit être positif")
    if path.exists() and not force:
        raise ValueError(f"{path} existe déjà (ajoutez --force pour repartir de zéro)")
    state = {
        "version": 2,
        "created": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "symbols": list(symbols or DEFAULT_UNIVERSE),
        "quote": QUOTE,
        "risk": risk,
        "initial": cash,
        "params": None,
        "refit_time": None,
        "last_time": None,
        "book": asdict(Book(cash=cash, band=0.05)),
        "btc_start": None,
        "history": [],  # [heure, valeur, cours du BTC]
        "orders": [],
        "snapshot": None,
    }
    save(path, state)
    return state


def load(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"{path} introuvable : lancez d'abord « python -m wyck bot init »")
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)  # jamais d'état à moitié écrit


def run(
    path: Path,
    get: GetJson = http_get_json,
    now_ms: Optional[int] = None,
    history: Optional[Callable[[list[str]], Market]] = None,
) -> Step:
    state = load(path)
    market = recent_market(state["symbols"], state["quote"], days=LIVE_DAYS, get=get, now_ms=now_ms)
    if len(market) == 0:
        raise ValueError("aucun cours reçu de Binance")
    t = len(market) - 1
    today = market.times[t]
    if state["last_time"] is not None and today <= state["last_time"]:
        return Step(False, False, [], state)

    refit = state["refit_time"] is None or today - state["refit_time"] >= REFIT_DAYS * DAY_MS
    if refit:
        loader = history or (lambda symbols: load_market(symbols, state["quote"], start=HISTORY_START))
        full = loader(state["symbols"])
        params = validation.latest_choice(full, validation.configs(target_vol=validation.RISK[state["risk"]]),
                                          cash=1000.0, band=0.05)
        state["params"] = _jsonable(params)
        state["refit_time"] = today

    model = TrendVolTarget(**_params(state["params"]))
    model.prepare(market)
    target = model.weights(t)
    prices = prices_at(market, t)
    book = Book.from_dict(state["book"])
    orders = book.rebalance(target, prices, today) if target is not None else []

    value = book.value(prices)
    btc = prices.get("BTC")
    if state["btc_start"] is None:
        state["btc_start"] = btc
    state["book"] = asdict(book)
    state["last_time"] = today
    state["history"].append([today, round(value, 6), btc])
    state["orders"] = (state["orders"] + [asdict(o) for o in orders])[-500:]
    explained = model.explain(t)
    held = book.weights(prices)
    state["snapshot"] = {
        "time": today,
        "prices": prices,
        "target": target or {},
        "weights": held,
        "assets": explained,
        "portfolio_vol": model.portfolio_volatility(held, t),
        "label": model.label(),
    }
    save(path, state)
    return Step(True, refit, orders, state)


def _params(params: dict) -> dict:
    p = dict(params)
    p["lookbacks"] = tuple(p["lookbacks"])
    return p


def _jsonable(params: dict) -> dict:
    p = dict(params)
    p["lookbacks"] = list(p["lookbacks"])
    return p


# --- Lectures de l'état (pour le résumé et le tableau de bord) ---

def performance(state: dict) -> dict:
    """Valeur, gain depuis le départ, même chose pour le BTC acheté au départ, recul depuis le sommet."""
    history = state["history"]
    if not history:
        return {"value": state["initial"], "gain": 0.0, "btc_gain": 0.0, "drawdown": 0.0, "days": 0}
    value = history[-1][1]
    peak = max(h[1] for h in history)
    btc_now, btc_start = history[-1][2], state.get("btc_start")
    return {
        "value": value,
        "gain": value / state["initial"] - 1,
        "btc_gain": btc_now / btc_start - 1 if btc_now and btc_start else 0.0,
        "drawdown": 1 - value / peak if peak > 0 else 0.0,
        "days": len(history),
    }


def next_refit(state: dict) -> Optional[int]:
    return None if state["refit_time"] is None else state["refit_time"] + REFIT_DAYS * DAY_MS
