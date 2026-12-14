"""Notifications sur le téléphone : ntfy (application gratuite, sans compte) ou un salon Discord.

Réglages par variables d'environnement, jamais écrits dans le dépôt :
- WYCK_NTFY_TOPIC : nom du sujet ntfy (choisissez-le long et imprévisible, il fait office de mot de passe) ;
- WYCK_NTFY_SERVER : serveur ntfy (défaut : https://ntfy.sh) ;
- WYCK_DISCORD_WEBHOOK : adresse d'un webhook Discord.
"""

from __future__ import annotations

import json
import os
import urllib.request
from typing import Callable, Mapping

from .data import USER_AGENT

Post = Callable[[str, bytes, dict], None]


def http_post(url: str, body: bytes, headers: dict) -> None:
    request = urllib.request.Request(url, data=body, headers={"User-Agent": USER_AGENT, **headers}, method="POST")
    with urllib.request.urlopen(request, timeout=30) as response:
        response.read()


def ntfy(topic: str, title: str, message: str, server: str = "https://ntfy.sh",
         click: str | None = None, post: Post = http_post) -> None:
    payload = {"topic": topic, "title": title, "message": message[:3900]}
    if click:
        payload["click"] = click
    post(server.rstrip("/"), json.dumps(payload, ensure_ascii=False).encode("utf-8"),
         {"Content-Type": "application/json"})


def discord(webhook: str, title: str, message: str, post: Post = http_post) -> None:
    content = f"**{title}**\n```\n{message}\n```"
    if len(content) > 2000:
        content = content[:1990] + "\n```"
    post(webhook, json.dumps({"content": content}).encode("utf-8"), {"Content-Type": "application/json"})


def send(title: str, message: str, env: Mapping[str, str] | None = None, post: Post = http_post,
         click: str | None = None) -> list[str]:
    """Envoie partout où c'est configuré ; renvoie les canaux utilisés."""
    env = os.environ if env is None else env
    sent = []
    if env.get("WYCK_NTFY_TOPIC"):
        ntfy(env["WYCK_NTFY_TOPIC"], title, message, env.get("WYCK_NTFY_SERVER") or "https://ntfy.sh", click, post)
        sent.append("ntfy")
    if env.get("WYCK_DISCORD_WEBHOOK"):
        discord(env["WYCK_DISCORD_WEBHOOK"], title, message, post)
        sent.append("discord")
    return sent
