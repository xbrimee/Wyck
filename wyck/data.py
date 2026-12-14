"""Bougies (OHLCV) depuis l'API publique de Binance, avec un cache CSV local.

Aucune clé d'API n'est nécessaire : on ne lit que des données publiques.
"""

from __future__ import annotations

import csv
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

KLINES_URL = "https://api.binance.com/api/v3/klines"
MIRROR_URL = "https://data-api.binance.vision/api/v3/klines"  # données publiques, sans restriction de pays
USER_AGENT = "wyck/0.2 (+https://github.com/xbrimee/Wyck)"
INTERVAL_MS = {
    "1h": 3_600_000,
    "4h": 14_400_000,
    "1d": 86_400_000,
}

GetJson = Callable[[str], Any]


@dataclass(frozen=True)
class Candle:
    time: int  # heure d'ouverture, en millisecondes UTC
    open: float
    high: float
    low: float
    close: float
    volume: float

    @property
    def date(self) -> str:
        return datetime.fromtimestamp(self.time / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M")


def http_get_json(url: str) -> Any:
    """GET JSON. Si Binance refuse le pays (451, 403 : serveurs aux États-Unis, dont GitHub
    Actions), on passe par son miroir officiel des données publiques."""
    try:
        return _get(url)
    except urllib.error.HTTPError as error:
        if error.code in (403, 451) and url.startswith(KLINES_URL):
            return _get(MIRROR_URL + url[len(KLINES_URL):])
        raise


def _get(url: str) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def parse_klines(rows: list[list[Any]]) -> list[Candle]:
    return [
        Candle(int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5]))
        for r in rows
    ]


def to_ms(day: str) -> int:
    """'2020-01-31' -> millisecondes UTC."""
    return int(datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)


def fetch_candles(
    symbol: str,
    interval: str,
    start_ms: int | None = None,
    limit: int | None = None,
    get: GetJson = http_get_json,
    now_ms: int | None = None,
) -> list[Candle]:
    """Bougies clôturées uniquement.

    Avec start_ms : tout l'historique depuis cette date (pages de 1000 bougies).
    Sans start_ms : les `limit` dernières bougies.
    La bougie en cours n'est jamais renvoyée : son cours de clôture n'existe pas encore.
    """
    if interval not in INTERVAL_MS:
        raise ValueError(f"intervalle non pris en charge : {interval} (choix : {', '.join(INTERVAL_MS)})")
    step = INTERVAL_MS[interval]
    now = int(time.time() * 1000) if now_ms is None else now_ms

    candles: dict[int, Candle] = {}
    cursor = start_ms
    while True:
        params: dict[str, Any] = {"symbol": symbol, "interval": interval, "limit": 1000}
        if cursor is not None:
            params["startTime"] = cursor
        elif limit:
            params["limit"] = min(limit + 1, 1000)  # +1 : la dernière peut être en cours
        batch = parse_klines(get(f"{KLINES_URL}?{urllib.parse.urlencode(params)}"))
        for c in batch:
            candles[c.time] = c
        if cursor is None or len(batch) < 1000:
            break
        cursor = batch[-1].time + step

    closed = [c for t, c in sorted(candles.items()) if t + step <= now]
    return closed[-limit:] if limit else closed


def save_csv(path: Path, candles: list[Candle]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["time", "open", "high", "low", "close", "volume"])
        for c in candles:
            writer.writerow([c.time, c.open, c.high, c.low, c.close, c.volume])


def load_csv(path: Path) -> list[Candle]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return [
            Candle(int(r["time"]), float(r["open"]), float(r["high"]), float(r["low"]),
                   float(r["close"]), float(r["volume"]))
            for r in csv.DictReader(f)
        ]


def _listed_since(symbol: str, interval: str, first_ms: int, get: GetJson) -> bool:
    """Vrai si aucune bougie n'existe avant first_ms : le cache commence à la cotation."""
    params = {"symbol": symbol, "interval": interval, "endTime": first_ms - 1, "limit": 1}
    return not get(f"{KLINES_URL}?{urllib.parse.urlencode(params)}")


def load_history(
    symbol: str,
    interval: str,
    start: str = "2020-01-01",
    cache_dir: Path = Path("data"),
    get: GetJson = http_get_json,
    now_ms: int | None = None,
) -> list[Candle]:
    """Historique depuis `start`, lu dans le cache puis complété avec les bougies manquantes."""
    path = Path(cache_dir) / f"{symbol}-{interval}.csv"
    cached = load_csv(path)
    start_ms = to_ms(start)

    if cached and (cached[0].time <= start_ms or _listed_since(symbol, interval, cached[0].time, get)):
        fresh = fetch_candles(symbol, interval, cached[-1].time + INTERVAL_MS[interval], get=get, now_ms=now_ms)
        merged = {c.time: c for c in cached + fresh}
    else:
        merged = {c.time: c for c in fetch_candles(symbol, interval, start_ms, get=get, now_ms=now_ms)}

    candles = [merged[t] for t in sorted(merged)]
    save_csv(path, candles)
    return [c for c in candles if c.time >= start_ms]
