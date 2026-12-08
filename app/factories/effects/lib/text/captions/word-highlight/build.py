"""Build do efeito V70.text-captions-word-highlight — layer, slot V70 (domínio pre).

Legenda com destaque palavra-a-palavra via arquivo .ass.
Retorna o filtro ass=; o graph.py adiciona [{last}] antes e [v]/[vo] depois.
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera o filtro ASS de captions com word-highlight."""
    ass_file = params.get("ass_file", "")
    if not ass_file:
        return FxOut(
            filters=[], inputs=[], out="",
            findings=[{"nivel": "ERRO", "msg": "ass_file não informado", "campo": "ass_file", "codigo": "fx_ass_sem_arquivo"}],
        )
    return FxOut(
        filters=[f"ass={ass_file}"],
        inputs=[],
        out="[v]",
    )
