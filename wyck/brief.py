"""Le point du jour, en français : ce que fait le bot et pourquoi."""

from __future__ import annotations

from datetime import datetime, timezone

from .bot import next_refit, performance

DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
          "septembre", "octobre", "novembre", "décembre"]


def date_fr(time_ms: int) -> str:
    d = datetime.fromtimestamp(time_ms / 1000, tz=timezone.utc)
    return f"{DAYS[d.weekday()]} {d.day} {MONTHS[d.month - 1]} {d.year}"


def money(value: float, unit: str = "$") -> str:
    text = f"{value:,.2f}".replace(",", " ").replace(".", ",")
    return f"{text} {unit}"


def pct(value: float, sign: bool = True) -> str:
    if abs(value) < 0.0005:
        value = 0.0  # pas de « -0,0 % »
    text = f"{value:+.1%}" if sign else f"{value:.0%}"
    return text.replace(".", ",").replace("%", " %")


def trend_words(up: int, horizons: int) -> str:
    if up == horizons:
        return "hausse nette"
    if up == 0:
        return "baisse"
    if up * 2 >= horizons:
        return "plutôt haussière"
    return "plutôt baissière"


def market_mood(assets: dict) -> str:
    ready = [a for a in assets.values() if a.get("ready")]
    if not ready:
        return "Pas encore assez d'historique pour juger le marché."
    rising = sum(a["up"] * 2 > a["horizons"] for a in ready)
    share = rising / len(ready)
    mood = "porteur" if share >= 0.6 else "baissier" if share <= 0.25 else "partagé"
    if rising == 0:
        return f"Marché {mood} : aucune des {len(ready)} cryptos n'est en tendance haussière."
    noun = "crypto" if rising == 1 else "cryptos"
    return f"Marché {mood} : {rising} {noun} sur {len(ready)} en tendance haussière."


def build(state: dict) -> tuple[str, list[str]]:
    """(titre, lignes) du résumé, à afficher ou à envoyer en notification."""
    snap = state.get("snapshot")
    if not snap:
        return "Wyck", ["Le bot n'a pas encore tourné : lancez « python -m wyck bot run »."]
    perf = performance(state)
    title = f"Wyck · {money(perf['value'])} ({pct(perf['gain'])})"
    lines = [date_fr(snap["time"]).capitalize() + " · argent fictif", ""]

    lines.append(f"Portefeuille : {money(perf['value'])}, soit {pct(perf['gain'])} depuis le départ "
                 f"({money(state['initial'])}). Le BTC seul : {pct(perf['btc_gain'])}.")

    today = [o for o in state["orders"] if o["time"] == snap["time"]]
    if today:
        verbs = {"achat": "achat", "vente": "vente"}
        parts = [f"{verbs[o['side']]} {o['symbol']} {money(o['value'])}" for o in today]
        lines.append("Ordres du jour : " + " ; ".join(parts) + ".")
    elif not snap["target"] and not snap["weights"]:
        lines.append("Aucun ordre : le bot reste en cash tant qu'aucune crypto n'est en hausse.")
    else:
        lines.append("Aucun ordre aujourd'hui : les positions restent proches de leur cible.")

    lines += ["", "Positions :"]
    weights = snap["weights"]
    assets = snap["assets"]
    for symbol, w in sorted(weights.items(), key=lambda kv: -kv[1]):
        a = assets.get(symbol, {})
        if a.get("ready"):
            why = (f"tendance {trend_words(a['up'], a['horizons'])} "
                   f"({a['up']}/{a['horizons']} horizons), volatilité {pct(a['vol'], False)}")
        else:
            why = "historique trop court"
        lines.append(f"  {symbol:<5} {pct(w, False):>5}  {why}")
    cash = 1 - sum(weights.values())
    lines.append(f"  {'cash':<5} {pct(max(cash, 0), False):>5}  en attente, à l'abri des baisses")

    out = [s for s, a in assets.items() if a.get("ready") and s not in weights and a["up"] * 2 > a["horizons"]]
    if out:
        lines.append(f"En hausse mais pas retenues (moins fortes) : {', '.join(sorted(out))}.")

    lines += ["", market_mood(assets)]
    lines.append(f"Risque : volatilité estimée {pct(snap['portfolio_vol'], False)} par an, "
                 f"recul depuis le sommet {pct(-perf['drawdown'])}.")
    refit = next_refit(state)
    if refit:
        lines.append(f"Réglages : {snap['label']} · prochain réentraînement le {date_fr(refit)}.")
    return title, lines
