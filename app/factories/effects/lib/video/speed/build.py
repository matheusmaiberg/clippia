"""Build do efeito V80.video-speed — filter, slot V80 (domínio pre).

Motor de velocidade: owner=engine. O engine aplica setpts/atempo diretamente
no graph.py; este efeito é apenas um ponto de registro (pass-through).

Build puro: sem I/O/rede/relógio. Nenhuma palavra 'speed' aqui (GG5).
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Pass-through: o engine trata a velocidade fora deste efeito."""
    return FxOut(filters=[], inputs=[], out="")
