"""Acesso às unidades (frases com ID) de um episódio: usado por vários comandos (moments, eval, edit).

Fica no core (e não em cli/) para que nenhuma factory dependa da camada de CLI nem do cli de outra factory.
O core NÃO importa factories: o estágio `units` é registrado por quem chama (`from factories import stages` na factory
que usa `units_for`; a CLI importa todas as factories antes de rodar qualquer comando).
"""
from __future__ import annotations

from .contracts import UnitIndex
from .paths import Campaign
from .stage import registered, run_stage


def units_for(c: Campaign, episode: str, force: bool = False):
    """(resultado do estágio, UnitIndex) das unidades do episódio, cacheado em c.cache."""
    if not registered("units"):
        raise RuntimeError("estágio 'units' não registrado: faça `from factories import stages` no código que chama units_for")
    r = run_stage("units", {"transcript": c.transcript(episode)}, {}, c.cache, force=force)
    return r, UnitIndex.from_doc(r.load())
