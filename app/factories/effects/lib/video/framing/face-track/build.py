"""Build do efeito V10.framing-face-track — modifier, slot V10 (domínio pre).

Produz track_expr (cx por tracking de rosto) para o host video.layout.
Replica track_expr do graph.py: árvore binária de if(lt(t,..)).

Build puro: sem I/O/rede/relógio. speed NÃO aparece aqui (GG5).
"""
from __future__ import annotations

import json

from factories.effects.core.contract import EffectContext, FxOut
from factories.effects.core.expr import track_expr


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera track_expr a partir das chaves de tracking.

    Replica track_expr (graph.py:116-134):
      - Chaves [[t, cx], ...] -> expressão linear por trechos em t
      - Árvore binária de if(lt(t,..)): profundidade log2(n)
      - Dois pontos no mesmo t = degrau seco (corte de plano)
    """
    track_raw = params.get("track")
    keys = json.loads(track_raw) if isinstance(track_raw, str) else track_raw

    cx = track_expr(keys) if keys else "0"

    return FxOut(
        filters=[],
        inputs=[],
        out="",
        exprs={"cx_expr": cx},
    )
