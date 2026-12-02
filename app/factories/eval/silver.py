"""Gabarito 'prata': momentos que alguém já escolheu fora do nosso método (editores do podcast, usuário).

Poucos itens e aproximados: serve de alarme, não de métrica principal (a principal é o julgamento cego).
Arquivo: content/<c>/avaliacao/prata.json = {"fonte": "...", "itens": [{"id","start","end","aproximado","origem"}]}
"""
from __future__ import annotations

from pathlib import Path

from core.atomicio import read_json


def load(path: Path, t_min: float = 0.0) -> list[dict]:
    """Só itens que começam a partir de t_min (o que está na região de exemplos não pode ser avaliado)."""
    if not path.exists():
        return []
    return [s for s in read_json(path)["itens"] if s["start"] >= t_min]
