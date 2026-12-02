"""Método A (controle): reaproveita candidatos_pre.json (gerado pelo antigo rank_candidates, já removido) (janelas de 30 s em segundos).

Os segundos são convertidos em IDs de unidade (começo: 1ª unidade que começa a partir de start; fim: última
unidade que termina até end), para o resultado passar pelo mesmo contrato e avaliador dos outros métodos.
"""
from __future__ import annotations

from core.contracts import UnitIndex, make_moment
from .windows import pick_non_overlapping

VERSION = "1"


def find_moments(idx: UnitIndex, candidatos: list[dict], *, t_min: float = 0.0, top: int = 10) -> list[dict]:
    scored = []
    for c in candidatos:
        if c["start"] < t_min:
            continue
        i = idx.first_starting_at_or_after(c["start"])
        j = idx.last_ending_at_or_before(c["end"])
        if j >= i:
            scored.append((float(c["score"]), i, j))
    out = []
    for rank, (sc, i, j) in enumerate(pick_non_overlapping(scored, top), start=1):
        us = idx.units
        out.append(make_moment(idx, f"m{rank:03d}", rank, us[i].uid, us[j].uid, sc, us[i].text[:160],
                               "score do rank_candidates.py (energia, densidade, pausa→pico)"))
    return out
