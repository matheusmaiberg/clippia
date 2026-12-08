"""Build do efeito V10.framing-camera-windows — modifier, slot V10 (domínio pre).

Produz expressões cx_expr e cy_expr para o host video.layout usar no recorte.
Replica camera_exprs / cx_expr do graph.py.

Build puro: sem I/O/rede/relógio. speed NÃO aparece aqui (GG5).
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut
from factories.effects.core.expr import camera_exprs, cx_expr


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera cx_expr e cy_expr a partir das janelas de câmera.

    Replica camera_exprs (graph.py:161-188):
      - Se len(cameras) * len(segments) > BIG_CAMERAS: árvore balanceada (_step_tree)
      - Senão: if() aninhado com between()

    Tempos convertidos de origem para pre via Timeline.
    """
    default_cx = float(params.get("default_cx", 960))
    default_cy = float(params.get("default_cy", 0.0))
    tl = ctx.tl

    cameras = []
    cameras_raw = params.get("cameras")
    if cameras_raw:
        import json
        cameras = json.loads(cameras_raw) if isinstance(cameras_raw, str) else cameras_raw

    cx, cy = camera_exprs(default_cx, default_cy, cameras, tl)

    return FxOut(
        filters=[],
        inputs=[],
        out="",
        exprs={"cx_expr": cx, "cy_expr": cy},
    )
