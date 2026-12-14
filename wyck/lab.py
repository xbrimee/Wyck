"""Rapport complet du labo : `python -m wyck lab`."""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import datetime, timezone

from . import validation as v
from .engine import Run, simulate
from .models import EqualWeight, HoldOne, TrendVolTarget
from .universe import Market


@dataclass
class Line:
    name: str
    returns: list[float]
    equity: list[float]
    turnover: float

    @property
    def sharpe(self) -> float:
        return v.annual_sharpe(self.returns)

    @property
    def cagr(self) -> float:
        return v.cagr(self.returns)

    @property
    def drawdown(self) -> float:
        return v.drawdown(self.returns)


@dataclass
class LabReport:
    market: Market
    risk: str
    cash: float
    start: int
    lines: list[Line]  # walk-forward d'abord, puis les références
    schedule: list[tuple[int, dict]]
    trials: int
    threshold: float  # Sharpe annuel qu'on atteindrait par hasard en testant `trials` réglages
    deflated: float
    pbo: float
    boot: v.Bootstrap
    fees: list[tuple[float, float, float]]  # (multiple des frais, Sharpe, rendement annuel)


def _line(name: str, run: Run) -> Line:
    return Line(name, run.returns, run.equity, run.turnover)


def run_lab(
    market: Market,
    risk: str = "equilibre",
    cash: float = 1000.0,
    fee: float = 0.001,
    slippage: float = 0.0005,
    band: float = 0.05,
    samples: int = 1000,
) -> LabReport:
    if risk not in v.RISK:
        raise ValueError(f"risque inconnu : {risk} (choix : {', '.join(v.RISK)})")
    params = v.configs(target_vol=v.RISK[risk])
    sim = {"cash": cash, "fee": fee, "slippage": slippage, "band": band}
    wf = v.walk_forward(market, params, **sim)
    lines = [_line("wyck", wf.run)]
    for model in (HoldOne("BTC"), EqualWeight()):
        # Références dans leur définition standard : sans bande, rééquilibrage mensuel pour le panier.
        lines.append(_line(model.label(), simulate(market, model, start=wf.start, **{**sim, "band": 0.0})))

    # Sharpe dégonflé : chaque réglage de la grille compte comme un essai.
    trial_sharpes = [v.sharpe(run.returns[wf.start - v.WARMUP:]) for run in wf.trial_runs]
    threshold = v.expected_max_sharpe(len(trial_sharpes), statistics.pvariance(trial_sharpes))
    deflated = v.probabilistic_sharpe(lines[0].returns, threshold)
    pbo = v.overfitting([run.returns for run in wf.trial_runs]).pbo
    boot = v.bootstrap(lines[0].returns, {l.name: l.returns for l in lines[1:]}, samples=samples)

    fees = [(1.0, lines[0].sharpe, lines[0].cagr)]
    for k in (2.0, 3.0):
        run = v.walk_forward(market, params, cash=cash, fee=fee * k, slippage=slippage * k, band=band).run
        fees.append((k, v.annual_sharpe(run.returns), v.cagr(run.returns)))

    return LabReport(market, risk, cash, wf.start, lines, wf.schedule, len(params),
                     threshold * v.YEAR ** 0.5, deflated, pbo, boot, fees)


def _day(market: Market, t: int) -> str:
    return datetime.fromtimestamp(market.times[t] / 1000, tz=timezone.utc).strftime("%Y-%m-%d")


def _settings(p: dict) -> str:
    model = TrendVolTarget(**p)
    top = f"les {model.top_k} plus fortes" if model.top_k else "toutes les cryptos en tendance"
    fast = ", vol. rapide" if model.fast_vol else ""
    return f"horizons {'/'.join(map(str, model.lookbacks))} j, {top}{fast}"


def format_report(r: LabReport) -> list[str]:
    m = r.market
    years = (len(m) - 1 - r.start) / v.YEAR
    out = [
        f"Labo Wyck · {len(m.symbols)} cryptos · risque {r.risk} ({v.RISK[r.risk]:.0%} de volatilité visée)",
        f"Jugé hors échantillon du {_day(m, r.start)} au {_day(m, len(m) - 1)} ({years:.1f} ans), "
        f"départ {r.cash:g} USDT, frais et glissement compris.",
        "",
        f"{'':16}{'final':>10}{'par an':>9}{'pire baisse':>13}{'Sharpe':>8}{'rotation':>10}",
    ]
    for line in r.lines:
        final = r.cash * (1 + v.compound(line.returns))
        out.append(f"{line.name:16}{final:>10.0f}{line.cagr:>+9.1%}{-line.drawdown:>+13.1%}"
                   f"{line.sharpe:>8.2f}{line.turnover:>9.1f}x")
    out += ["", "Réglages choisis au fil du temps (sur le passé seul, tous les 6 mois) :"]
    for t, p in r.schedule:
        out.append(f"  dès le {_day(m, t)} : {_settings(p)}")

    b = r.boot
    out += [
        "",
        "Est-ce du hasard ?",
        f"  Sharpe dégonflé       {r.deflated:.2f}   (proba de battre le meilleur des {r.trials} essais "
        f"au hasard, seuil Sharpe {r.threshold:.2f})",
        f"  Surapprentissage PBO  {r.pbo:.2f}   (0 = aucun, 0.5 = pile ou face)",
        f"  Sharpe, 90 % des cas  {b.sharpe.low:.2f} à {b.sharpe.high:.2f}",
        f"  Par an, 90 % des cas  {b.cagr.low:+.0%} à {b.cagr.high:+.0%}",
        f"  Pire baisse probable  {-b.drawdown.mid:.0%} (jusqu'à {-b.drawdown.high:.0%})",
    ]
    for name, p in b.beats.items():
        out.append(f"  Bat {name:<17} {p:.0%} des histoires rejouées")
    out += ["", "Si les frais étaient plus élevés :"]
    for k, sr, growth in r.fees:
        out.append(f"  frais x{k:g}   Sharpe {sr:.2f}   par an {growth:+.1%}")
    out += ["", *verdict(r)]
    return out


def verdict(r: LabReport) -> list[str]:
    """Conclusion en clair, avec les limites."""
    wyck, btc = r.lines[0], r.lines[1]
    good = r.deflated > 0.95 and r.pbo < 0.25 and r.boot.beats.get(btc.name, 0) > 0.8
    lines = ["Verdict :"]
    if good:
        lines.append(f"  Sur le passé, l'avantage tient : meilleur Sharpe que {btc.name} "
                     f"({wyck.sharpe:.2f} contre {btc.sharpe:.2f}) et une pire baisse plus faible "
                     f"({-wyck.drawdown:.0%} contre {-btc.drawdown:.0%}).")
    else:
        lines.append("  Pas de preuve solide d'un avantage : à garder en argent fictif.")
    lines += [
        "  Limites : le passé ne se répète pas ; la liste des cryptos est celle d'aujourd'hui (biais du",
        "  survivant) ; une baisse de plus de moitié reste possible. Argent fictif d'abord.",
    ]
    return lines


def lab_svg(r: LabReport) -> str:
    from .report import equity_svg

    times = r.market.times[r.start:]
    series = [(l.name, [x * r.cash / l.equity[0] for x in l.equity]) for l in r.lines]
    title = f"Wyck hors échantillon · {r.cash:g} USDT au départ · frais compris"
    return equity_svg(times, series, title, currency="$", log=True)
