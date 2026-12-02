"""Argumentos comuns dos comandos de campanha: `--campaign` e `--episode` (mesmos nomes e padrões de sempre)."""
from __future__ import annotations

DEFAULT_CAMPAIGN = "shannon-briggs"
DEFAULT_EPISODE = "episodio"


def add_campaign_args(sp) -> None:
    sp.add_argument("--campaign", default=DEFAULT_CAMPAIGN)
    sp.add_argument("--episode", default=DEFAULT_EPISODE)
