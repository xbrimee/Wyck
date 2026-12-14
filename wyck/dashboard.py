"""Tableau de bord HTML du bot : une seule page, sans dépendance, lisible hors ligne ou sur GitHub Pages."""

from __future__ import annotations

import json
from html import escape

from .bot import performance
from .brief import date_fr, money, pct, trend_words

CSS = """
.viz-root{color-scheme:light;--surface-0:#f6f6f4;--surface-1:#ffffff;--border:#e4e4e0;--grid:#ececea;
--text-primary:#191919;--text-secondary:#666666;--series-1:#257de0;--reference:#a3a3a3;--good:#008a17;--bad:#d03b3b}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;
--surface-0:#111111;--surface-1:#191919;--border:#2c2c2c;--grid:#262626;--text-primary:#efefef;
--text-secondary:#9c9c9c;--series-1:#338ced;--reference:#6f6f6f;--good:#0aac23;--bad:#eb6263}}
*{box-sizing:border-box}
body{margin:0}
.viz-root{min-height:100vh;background:var(--surface-0);color:var(--text-primary);
font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;padding:40px 20px}
main{max-width:980px;margin:0 auto}
header{display:flex;justify-content:space-between;align-items:baseline;gap:16px;flex-wrap:wrap;margin-bottom:28px}
h1{font-size:22px;letter-spacing:-.01em;margin:0}
h2{font-size:13px;font-weight:600;text-transform:uppercase;letter-spacing:.06em;color:var(--text-secondary);margin:0 0 14px}
.muted{color:var(--text-secondary)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin-bottom:12px}
.card{background:var(--surface-1);border:1px solid var(--border);border-radius:12px;padding:20px}
.tile .label{font-size:13px;color:var(--text-secondary)}
.tile .value{font-size:30px;font-weight:600;letter-spacing:-.02em;font-variant-numeric:tabular-nums;margin-top:4px}
.tile .sub{font-size:13px;color:var(--text-secondary);font-variant-numeric:tabular-nums}
.up{color:var(--good)}.down{color:var(--bad)}
section{margin-top:12px}
.chart{position:relative}
.chart svg{display:block;width:100%;height:auto}
.legend{display:flex;gap:18px;font-size:13px;color:var(--text-secondary);margin-bottom:8px}
.key{display:inline-block;width:14px;height:2px;vertical-align:middle;margin-right:6px}
.tip{position:absolute;pointer-events:none;background:var(--surface-1);border:1px solid var(--border);
border-radius:8px;padding:8px 10px;font-size:13px;box-shadow:0 4px 16px rgba(0,0,0,.08);display:none;white-space:nowrap}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th{font-size:12px;font-weight:500;color:var(--text-secondary);text-align:left;padding:0 8px 8px;border-bottom:1px solid var(--border)}
td{padding:9px 8px;border-bottom:1px solid var(--grid)}
td.num,th.num{text-align:right}
.bar{height:8px;border-radius:0 4px 4px 0;background:var(--series-1);min-width:2px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media (max-width:760px){.grid2{grid-template-columns:1fr}}
footer{margin-top:28px;font-size:13px;color:var(--text-secondary)}
"""

SCRIPT = """
(function(){
  var box=document.getElementById('chart'); if(!box) return;
  var data=JSON.parse(document.getElementById('chart-data').textContent);
  var svg=box.querySelector('svg'), tip=box.querySelector('.tip'), cross=svg.querySelector('#cross');
  var dotA=svg.querySelector('#dot-a'), dotB=svg.querySelector('#dot-b');
  function show(evt){
    var r=svg.getBoundingClientRect(), x=(evt.clientX-r.left)*data.w/r.width;
    var i=Math.round((x-data.left)/data.step); i=Math.max(0,Math.min(data.points.length-1,i));
    var p=data.points[i]; cross.setAttribute('x1',p.x); cross.setAttribute('x2',p.x); cross.style.display='';
    dotA.setAttribute('cx',p.x); dotA.setAttribute('cy',p.ya); dotA.style.display='';
    dotB.setAttribute('cx',p.x); dotB.setAttribute('cy',p.yb); dotB.style.display='';
    tip.innerHTML='<div class="muted">'+p.d+'</div><div>Wyck <b>'+p.a+'</b></div><div class="muted">BTC seul '+p.b+'</div>';
    tip.style.display='block';
    var left=p.x*r.width/data.w+14; if(left>r.width-170) left-=190; tip.style.left=left+'px'; tip.style.top='8px';
  }
  function hide(){tip.style.display='none';cross.style.display='none';dotA.style.display='none';dotB.style.display='none';}
  svg.addEventListener('pointermove',show); svg.addEventListener('pointerleave',hide);
})();
"""


def _chart(state: dict) -> str:
    """Valeur du portefeuille et BTC seul, tous deux ramenés au capital de départ."""
    history = state["history"]
    if len(history) < 2:
        return '<p class="muted">La courbe apparaîtra après deux jours de fonctionnement.</p>'
    initial, btc0 = state["initial"], state.get("btc_start") or history[0][2]
    wyck = [h[1] for h in history]
    btc = [initial * h[2] / btc0 if h[2] and btc0 else initial for h in history]
    w, h, left, right, top, bottom = 920, 300, 56, 16, 12, 28
    low, high = min(wyck + btc), max(wyck + btc)
    pad = (high - low) * 0.08 or 1
    low, high = low - pad, high + pad
    step = (w - left - right) / (len(history) - 1)
    x = lambda i: left + i * step
    y = lambda v: top + (h - top - bottom) * (1 - (v - low) / (high - low))

    parts = [f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="Valeur du portefeuille et du BTC seul">']
    for k in range(5):
        v = low + (high - low) * k / 4
        parts.append(f'<line x1="{left}" x2="{w - right}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="var(--grid)"/>')
        parts.append(f'<text x="{left - 8}" y="{y(v) + 4:.1f}" text-anchor="end" font-size="12" '
                     f'fill="var(--text-secondary)">{v:,.0f}</text>'.replace(",", " "))
    for i in (0, len(history) - 1):
        anchor = "start" if i == 0 else "end"
        parts.append(f'<text x="{x(i):.1f}" y="{h - 8}" text-anchor="{anchor}" font-size="12" '
                     f'fill="var(--text-secondary)">{_short(history[i][0])}</text>')
    for values, color, width in ((btc, "var(--reference)", 1.5), (wyck, "var(--series-1)", 2)):
        points = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(values))
        parts.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="{width}" '
                     'stroke-linejoin="round" stroke-linecap="round"/>')
    parts.append(f'<line id="cross" y1="{top}" y2="{h - bottom}" stroke="var(--text-secondary)" '
                 'stroke-dasharray="3 3" style="display:none"/>')
    parts.append('<circle id="dot-b" r="4" fill="var(--reference)" stroke="var(--surface-1)" stroke-width="2" style="display:none"/>')
    parts.append('<circle id="dot-a" r="4" fill="var(--series-1)" stroke="var(--surface-1)" stroke-width="2" style="display:none"/>')
    parts.append(f'<rect x="{left}" y="0" width="{w - left - right}" height="{h}" fill="transparent"/>')
    parts.append("</svg>")
    data = {
        "w": w, "left": left, "step": step,
        "points": [{"x": round(x(i), 1), "ya": round(y(a), 1), "yb": round(y(b), 1), "d": _short(history[i][0]),
                    "a": money(a), "b": money(b)} for i, (a, b) in enumerate(zip(wyck, btc))],
    }
    legend = ('<div class="legend"><span><i class="key" style="background:var(--series-1)"></i>Wyck</span>'
              '<span><i class="key" style="background:var(--reference)"></i>BTC acheté au départ</span></div>')
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return (legend + '<div class="chart" id="chart">' + "".join(parts) + '<div class="tip"></div></div>'
            f'<script type="application/json" id="chart-data">{payload}</script>')


def _short(time_ms: int) -> str:
    from datetime import datetime, timezone
    return datetime.fromtimestamp(time_ms / 1000, tz=timezone.utc).strftime("%d/%m/%Y")


def _tone(value: float) -> str:
    return "up" if value > 0 else "down" if value < 0 else ""


def render(state: dict) -> str:
    perf = performance(state)
    snap = state.get("snapshot") or {}
    weights = snap.get("weights", {})
    assets = snap.get("assets", {})
    when = date_fr(snap["time"]) if snap else "pas encore lancé"
    edge = perf["gain"] - perf["btc_gain"]

    tiles = f"""
<div class="tiles">
 <div class="card tile"><div class="label">Valeur</div><div class="value">{escape(money(perf['value']))}</div>
  <div class="sub">départ {escape(money(state['initial']))}</div></div>
 <div class="card tile"><div class="label">Depuis le départ</div>
  <div class="value {_tone(perf['gain'])}">{escape(pct(perf['gain']))}</div><div class="sub">{perf['days']} jours</div></div>
 <div class="card tile"><div class="label">BTC seul, même période</div>
  <div class="value">{escape(pct(perf['btc_gain']))}</div>
  <div class="sub {_tone(edge)}">écart {escape(pct(edge))}</div></div>
 <div class="card tile"><div class="label">Recul depuis le sommet</div>
  <div class="value">{escape(pct(-perf['drawdown']))}</div>
  <div class="sub">volatilité visée {escape(pct(_target(state), False))}</div></div>
</div>"""

    top = max(weights.values(), default=0) or 1
    rows = []
    for s, w in sorted(weights.items(), key=lambda kv: -kv[1]):
        rows.append(f'<tr><td>{escape(s)}</td><td class="num">{escape(pct(w, False))}</td>'
                    f'<td style="width:55%"><div class="bar" style="width:{w / top * 100:.1f}%"></div></td></tr>')
    cash = max(1 - sum(weights.values()), 0)
    rows.append(f'<tr><td class="muted">cash</td><td class="num muted">{escape(pct(cash, False))}</td><td></td></tr>')
    positions = ('<div class="card"><h2>Positions</h2><table><tr><th>Crypto</th><th class="num">Part</th><th></th></tr>'
                 + "".join(rows) + "</table></div>")

    market_rows = []
    for s, a in sorted(assets.items(), key=lambda kv: -(kv[1].get("score") or -99)):
        if not a.get("ready"):
            market_rows.append(f'<tr><td>{escape(s)}</td><td class="muted" colspan="3">historique trop court</td></tr>')
            continue
        held = "oui" if s in weights else ""
        market_rows.append(
            f'<tr><td>{escape(s)}</td><td>{escape(trend_words(a["up"], a["horizons"]))} '
            f'<span class="muted">{a["up"]}/{a["horizons"]}</span></td>'
            f'<td class="num">{escape(pct(a["vol"], False))}</td><td class="num">{held}</td></tr>')
    market = ('<div class="card"><h2>Marché</h2><table><tr><th>Crypto</th><th>Tendance</th>'
              '<th class="num">Volatilité</th><th class="num">Détenue</th></tr>' + "".join(market_rows) + "</table></div>")

    orders = state["orders"][-12:][::-1]
    order_rows = "".join(
        f'<tr><td>{escape(_short(o["time"]))}</td><td>{escape(o["side"])}</td><td>{escape(o["symbol"])}</td>'
        f'<td class="num">{escape(money(o["value"]))}</td><td class="num muted">{escape(money(o["fee"]))}</td></tr>'
        for o in orders)
    orders_html = ('<div class="card"><h2>Derniers ordres</h2>'
                   + (f'<table><tr><th>Jour</th><th>Sens</th><th>Crypto</th><th class="num">Montant</th>'
                      f'<th class="num">Frais</th></tr>{order_rows}</table>' if orders
                      else '<p class="muted">Aucun ordre pour l\'instant.</p>') + "</div>")

    label = escape(snap.get("label", ""))
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Wyck · {escape(money(perf['value']))}</title><style>{CSS}</style></head>
<body><div class="viz-root"><main>
<header><h1>Wyck</h1><span class="muted">{escape(when)} · argent fictif</span></header>
{tiles}
<section class="card"><h2>Valeur du portefeuille</h2>{_chart(state)}</section>
<section class="grid2">{positions}{orders_html}</section>
<section>{market}</section>
<footer>{label}<br>Décision chaque jour à la clôture (00:00 UTC). Aucune promesse de gain :
les performances passées ne disent rien de l'avenir.</footer>
</main></div><script>{SCRIPT}</script></body></html>
"""


def _target(state: dict) -> float:
    from .validation import RISK
    return RISK.get(state.get("risk", "equilibre"), 0.4)
