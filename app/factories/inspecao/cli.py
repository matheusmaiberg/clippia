"""Comando `words`: py -3.12 -I -X utf8 app/run.py words INI FIM [--campaign shannon-briggs] [--file caminho.json]

Usa o transcript ALINHADO da campanha (<episodio>.aligned.json) quando existe; senão o do Whisper (<episodio>.json).
"""
from __future__ import annotations

from pathlib import Path


def cmd_words(a) -> None:
    from core.atomicio import read_json
    from core.paths import Campaign
    from .words import words_in_range
    if a.file:
        path = Path(a.file)
    else:
        c = Campaign.find(a.campaign)
        path = c.transcricao / f"{a.episode}.aligned.json"
        if not path.exists():
            path = c.transcript(a.episode)
    for line in words_in_range(read_json(path), a.ini, a.fim):
        print(line)


def register(sub) -> None:
    sp = sub.add_parser("words", help="palavras de um intervalo com tempo (transcript alinhado da campanha)")
    sp.add_argument("ini", type=float); sp.add_argument("fim", type=float)
    sp.add_argument("--campaign", default="shannon-briggs"); sp.add_argument("--episode", default="episodio")
    sp.add_argument("--file", default="", help="json de transcript explícito (substitui a campanha)")
    sp.set_defaults(fn=cmd_words)
