"""Ligne de commande : python -m wyck <commande> --help"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import backtest, bot, brief, dashboard, lab, metrics, notify, optimize, paper, report, validation
from .data import INTERVAL_MS, load_history
from .strategies import STRATEGIES, BuyAndHold, build, parse_params
from .universe import load_market


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="wyck",
        description="Bot de trading crypto en argent fictif : backtests, labo anti-surapprentissage et bot quotidien.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def market(p: argparse.ArgumentParser) -> None:
        p.add_argument("--symbol", default="BTCEUR", help="paire Binance (défaut : BTCEUR)")
        p.add_argument("--interval", default="1d", choices=list(INTERVAL_MS), help="durée d'une bougie (défaut : 1d)")
        p.add_argument("--start", default="2020-01-01", help="début des données, AAAA-MM-JJ (défaut : 2020-01-01)")
        p.add_argument("--cash", type=float, default=50.0, help="capital de départ (défaut : 50)")
        p.add_argument("--fee", type=float, default=0.001, help="frais par ordre (défaut : 0.001 = 0,1 %%)")
        p.add_argument("--slippage", type=float, default=0.0005, help="glissement de prix (défaut : 0.0005)")
        p.add_argument("--cache", type=Path, default=Path("data"), help="dossier du cache CSV (défaut : data)")

    p = sub.add_parser("backtest", help="teste une stratégie sur le passé")
    market(p)
    p.add_argument("--strategy", default="sma", choices=list(STRATEGIES))
    p.add_argument("--param", action="append", metavar="NOM=VALEUR", help="ex. --param fast=20 --param slow=100")
    p.add_argument("--svg", type=Path, help="enregistre le graphique en SVG")

    p = sub.add_parser("compare", help="compare toutes les stratégies avec leurs réglages par défaut")
    market(p)
    p.add_argument("--svg", type=Path, help="enregistre le graphique en SVG")

    p = sub.add_parser("optimize", help="cherche les meilleurs réglages, puis les juge sur une période jamais vue")
    market(p)
    p.add_argument("--strategy", default="sma", choices=[s for s in optimize.GRIDS])
    p.add_argument("--split", type=float, default=0.7, help="part des données pour l'entraînement (défaut : 0.7)")

    p = sub.add_parser("paper", help="paper trading sur les cours en direct")
    p.add_argument("action", choices=["init", "step", "status"])
    p.add_argument("--state", type=Path, default=paper.DEFAULT_STATE, help=f"fichier d'état (défaut : {paper.DEFAULT_STATE})")
    p.add_argument("--symbol", default="BTCEUR")
    p.add_argument("--interval", default="1d", choices=list(INTERVAL_MS))
    p.add_argument("--strategy", default="sma", choices=list(STRATEGIES))
    p.add_argument("--param", action="append", metavar="NOM=VALEUR")
    p.add_argument("--cash", type=float, default=50.0)

    p = sub.add_parser("lab", help="portefeuille multi-cryptos : le jugement complet (walk-forward, surapprentissage, bootstrap)")
    p.add_argument("--risk", default="equilibre", choices=list(validation.RISK), help="niveau de risque (défaut : equilibre)")
    p.add_argument("--start", default="2018-01-01", help="début des données (défaut : 2018-01-01)")
    p.add_argument("--cash", type=float, default=1000.0, help="capital simulé (défaut : 1000, pour que le minimum de 5 USDT par ordre ne fausse pas les références)")
    p.add_argument("--fee", type=float, default=0.001)
    p.add_argument("--slippage", type=float, default=0.0005)
    p.add_argument("--samples", type=int, default=1000, help="tirages du bootstrap (défaut : 1000)")
    p.add_argument("--cache", type=Path, default=Path("data"))
    p.add_argument("--svg", type=Path, help="enregistre la courbe hors échantillon en SVG")

    p = sub.add_parser("bot", help="le bot multi-cryptos en direct, en argent fictif")
    p.add_argument("action", choices=["init", "run", "status", "dashboard"])
    p.add_argument("--state", type=Path, default=bot.DEFAULT_STATE, help=f"fichier d'état (défaut : {bot.DEFAULT_STATE})")
    p.add_argument("--cash", type=float, default=50.0, help="capital fictif de départ, en USDT (init)")
    p.add_argument("--risk", default="equilibre", choices=list(validation.RISK), help="niveau de risque (init)")
    p.add_argument("--force", action="store_true", help="remplace un état existant (init)")
    p.add_argument("--notify", action="store_true", help="envoie le résumé sur ntfy ou Discord (run)")
    p.add_argument("--html", type=Path, help="écrit aussi le tableau de bord HTML (run, dashboard)")
    p.add_argument("--link", help="adresse du tableau de bord, ouverte en touchant la notification")

    args = parser.parse_args(argv)
    try:
        return COMMANDS[args.command](args)
    except (ValueError, OSError) as error:  # OSError : fichier absent ou réseau coupé
        print(f"Erreur : {error}", file=sys.stderr)
        return 2


def _candles(args: argparse.Namespace):
    candles = load_history(args.symbol, args.interval, args.start, args.cache)
    if len(candles) < 2:
        raise ValueError("pas assez de données pour cette paire et cette période")
    return candles


def _options(args: argparse.Namespace) -> dict[str, float]:
    return {"cash": args.cash, "fee": args.fee, "slippage": args.slippage}


def cmd_backtest(args: argparse.Namespace) -> int:
    candles = _candles(args)
    result = backtest.run(candles, build(args.strategy, **parse_params(args.param)), **_options(args))
    hold = backtest.run(candles, BuyAndHold(), **_options(args))
    _print_table(args, candles, [result, hold])
    if args.svg:
        _write_svg(args, candles, [result, hold])
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    candles = _candles(args)
    results = [backtest.run(candles, build(name), **_options(args)) for name in STRATEGIES if name != "hold"]
    results.sort(key=lambda r: r.equity[-1], reverse=True)
    results.append(backtest.run(candles, BuyAndHold(), **_options(args)))
    _print_table(args, candles, results)
    if args.svg:
        _write_svg(args, candles, results)
    return 0


def cmd_optimize(args: argparse.Namespace) -> int:
    candles = _candles(args)
    ev = optimize.walk_forward(candles, args.strategy, args.interval, args.split, **_options(args))
    cut = candles[int(len(candles) * args.split)]
    print(f"{ev.tested} réglages testés sur l'entraînement ({candles[0].date[:10]} → {cut.date[:10]}).")
    print(f"Meilleur : {build(args.strategy, **ev.params).label()}\n")
    rows = [("Entraînement (déjà vu)", ev.train), ("Test (jamais vu)", ev.test), ("Achat simple, même test", ev.hold_test)]
    print(f"{'':26}{'rendement':>11}{'par an':>9}{'pire baisse':>13}{'Sharpe':>8}")
    for label, s in rows:
        print(f"{label:26}{s['total_return']:>+11.1%}{s['cagr']:>+9.1%}{-s['max_drawdown']:>+13.1%}{s['sharpe']:>8.2f}")
    verdict = "bat" if ev.test["sharpe"] > ev.hold_test["sharpe"] else "ne bat pas"
    print(f"\nSur la période de test, la stratégie {verdict} l'achat simple (Sharpe).")
    return 0


def cmd_paper(args: argparse.Namespace) -> int:
    if args.action == "init":
        paper.init(args.state, args.symbol, args.interval, args.strategy, parse_params(args.param), args.cash)
        print(f"Portefeuille fictif créé : {args.cash:g} sur {args.symbol}, stratégie {args.strategy}. ({args.state})")
        print("Lancez « python -m wyck paper step » une fois par bougie.")
    elif args.action == "step":
        print("\n".join(paper.step(args.state)))
    else:
        print("\n".join(paper.status(args.state)))
    return 0


def cmd_lab(args: argparse.Namespace) -> int:
    print("Chargement des cours…", file=sys.stderr)
    market = load_market(start=args.start, cache_dir=args.cache)
    print(f"Labo en cours ({len(validation.configs())} réglages, walk-forward, bootstrap)…", file=sys.stderr)
    result = lab.run_lab(market, args.risk, args.cash, args.fee, args.slippage, samples=args.samples)
    print("\n".join(lab.format_report(result)))
    if args.svg:
        args.svg.parent.mkdir(parents=True, exist_ok=True)
        args.svg.write_text(lab.lab_svg(result), encoding="utf-8")
        print(f"\nGraphique : {args.svg}")
    return 0


def cmd_bot(args: argparse.Namespace) -> int:
    if args.action == "init":
        bot.init(args.state, args.cash, args.risk, force=args.force)
        print(f"Bot créé : {args.cash:g} USDT fictifs, risque {args.risk}. ({args.state})")
        print("Lancez « python -m wyck bot run » une fois par jour, après 00:00 UTC.")
        return 0
    if args.action == "run":
        step = bot.run(args.state)
        state = step.state
        if not step.new:
            print("Rien de nouveau : la prochaine clôture est à 00:00 UTC.")
        else:
            if step.refit:
                print("Réglages recalculés sur tout l'historique.\n")
            title, lines = brief.build(state)
            print("\n".join(lines))
            if args.notify:
                sent = notify.send(title, "\n".join(lines), click=args.link)
                print(f"\nNotification : {', '.join(sent) if sent else 'aucun canal configuré (WYCK_NTFY_TOPIC ou WYCK_DISCORD_WEBHOOK)'}")
        if args.html:
            _write_html(args.html, state)
        return 0
    state = bot.load(args.state)
    if args.action == "status":
        print("\n".join(brief.build(state)[1]))
    else:
        _write_html(args.html or args.state.parent / "index.html", state)
    return 0


def _write_html(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dashboard.render(state), encoding="utf-8")
    print(f"Tableau de bord : {path}")


def _print_table(args: argparse.Namespace, candles, results) -> None:
    print(f"{args.symbol} · {args.interval} · {candles[0].date[:10]} → {candles[-1].date[:10]} · "
          f"départ {args.cash:g} · frais {args.fee:.2%}\n")
    print(f"{'stratégie':34}{'final':>10}{'rendement':>11}{'par an':>9}{'pire baisse':>13}{'Sharpe':>8}{'trades':>8}{'investi':>9}")
    for r in results:
        s = metrics.summary(r, args.interval)
        print(f"{r.strategy:34}{s['final']:>10.2f}{s['total_return']:>+11.1%}{s['cagr']:>+9.1%}"
              f"{-s['max_drawdown']:>+13.1%}{s['sharpe']:>8.2f}{s['trades']:>8}{s['exposure']:>9.0%}")


def _write_svg(args: argparse.Namespace, candles, results) -> None:
    title = f"{args.symbol} · {args.cash:g} € au départ · frais compris"
    svg = report.equity_svg(candles, [(r.strategy, r.equity) for r in results], title)
    args.svg.parent.mkdir(parents=True, exist_ok=True)
    args.svg.write_text(svg, encoding="utf-8")
    print(f"\nGraphique : {args.svg}")


COMMANDS = {
    "backtest": cmd_backtest, "compare": cmd_compare, "optimize": cmd_optimize, "paper": cmd_paper,
    "lab": cmd_lab, "bot": cmd_bot,
}
