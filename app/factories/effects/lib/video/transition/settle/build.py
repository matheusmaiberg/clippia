"""Build do efeito video.transition.settle@1 — modifier, slot V20, host video.broll.fullscreen.

Produz expressão de escala que retorna a 1.0 ao longo de settle_s (começa
ampliado em `scale`, converge para 1.0).

Build puro: sem I/O/rede/relógio. Tempos já no domínio do slot (GG5: sem speed).
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    scale = float(params["scale"])
    settle_s = float(params["settle_s"])

    scale_f = ctx.fmt.fmt("scale", scale)
    settle_s_f = ctx.fmt.fmt("settle_s", settle_s)
    diff_f = ctx.fmt.fmt("scale", scale - 1.0)

    # Expressão de escala: comeca em `scale` e converge para 1.0 ao longo de settle_s
    scale_expr = f"1+{diff_f}*pow(1-clip(t/{settle_s_f},0,1),3)"

    return FxOut(
        filters=[],
        inputs=[],
        out="",
        exprs={"scale_settle": scale_expr},
        events=[],
        findings=[],
    )
