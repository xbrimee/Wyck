"""Paper trading : la stratégie tourne sur les vrais cours, avec de l'argent fictif.

À lancer une fois par bougie (par exemple chaque jour avec une tâche planifiée ou cron).
Chaque passage lit les dernières bougies clôturées, demande sa décision à la stratégie
et l'exécute dans un portefeuille simulé, enregistré dans un fichier JSON.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .backtest import Portfolio
from .data import GetJson, fetch_candles, http_get_json
from .strategies import build

DEFAULT_STATE = Path("paper") / "etat.json"


def init(
    path: Path,
    symbol: str,
    interval: str,
    strategy: str,
    params: dict[str, float],
    cash: float,
    fee: float = 0.001,
    slippage: float = 0.0005,
) -> dict:
    build(strategy, **params)  # vérifie la stratégie et ses paramètres avant d'écrire quoi que ce soit
    state = {
        "symbol": symbol,
        "interval": interval,
        "strategy": strategy,
        "params": params,
        "initial": cash,
        "start_price": None,
        "last_candle": 0,
        "portfolio": Portfolio(cash=cash, fee=fee, slippage=slippage).to_dict(),
        "history": [],
    }
    _save(path, state)
    return state


def step(path: Path, get: GetJson = http_get_json, now_ms: int | None = None) -> list[str]:
    """Un passage : renvoie ce qui s'est passé, en clair."""
    state = _load(path)
    strategy = build(state["strategy"], **state["params"])
    lookback = 400  # assez pour les indicateurs les plus longs
    candles = fetch_candles(state["symbol"], state["interval"], limit=lookback, get=get, now_ms=now_ms)
    if not candles:
        return ["Aucune bougie reçue."]
    last = candles[-1]
    if last.time <= state["last_candle"]:
        return [f"Rien de nouveau : la dernière bougie ({last.date}) est déjà traitée."]

    book = Portfolio.from_dict(state["portfolio"])
    if state["start_price"] is None:
        state["start_price"] = last.close

    strategy.prepare(candles)
    target = strategy.target(len(candles) - 1)
    messages = [f"{last.date} UTC · {state['symbol']} clôture à {last.close:,.2f}".replace(",", " ")]
    if target is None:
        messages.append("Pas de signal : la position ne change pas.")
    else:
        order = book.rebalance(target, last.close, last.time)
        messages.append(f"Signal : {target:.0%} investi · " + (order or "position déjà conforme"))

    equity = book.equity(last.close)
    state["portfolio"] = book.to_dict()
    state["last_candle"] = last.time
    state["history"].append({"time": last.time, "price": last.close, "equity": equity})
    _save(path, state)
    messages.append(f"Valeur du portefeuille : {equity:,.2f}".replace(",", " "))
    return messages


def status(path: Path) -> list[str]:
    state = _load(path)
    book = Portfolio.from_dict(state["portfolio"])
    lines = [
        f"{build(state['strategy'], **state['params']).label()} sur {state['symbol']} ({state['interval']})",
        f"Capital de départ : {state['initial']:,.2f}".replace(",", " "),
    ]
    if not state["history"]:
        return lines + ["Pas encore de passage : lancez « wyck paper step »."]

    first, last = state["history"][0], state["history"][-1]
    perf = last["equity"] / state["initial"] - 1
    hold = last["price"] / state["start_price"] - 1
    since = datetime.fromtimestamp(first["time"] / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
    lines += [
        f"Valeur actuelle : {last['equity']:,.2f} ({perf:+.1%})".replace(",", " "),
        f"Si on avait juste acheté le {since} : {hold:+.1%}",
        f"Investi : {book.exposure(last['price']):.0%} · trades terminés : {len(book.trades)}"
        f" · frais payés : {book.fees_paid:.2f}",
    ]
    return lines


def _load(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"{path} n'existe pas : lancez d'abord « wyck paper init ».")
    return json.loads(path.read_text(encoding="utf-8"))


def _save(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
