"""Efeito macro.broll.smooth@1 — macro estável (default de video.broll.fullscreen).

Macro não tem slot nem build: compose.expand o transforma em atômicos antes da
validação (PRD §8.1). Este build.py existe por contrato de pasta, mas nunca é
chamado para macros (kind == macro).
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Macros não executam build. Expandir via compose.expand antes da validação."""
    raise NotImplementedError(
        "macro.broll.smooth@1 nao tem build: usar compose.expand para transformar em atômicos")
