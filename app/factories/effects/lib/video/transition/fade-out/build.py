"""Build do efeito video.transition.fade-out@1 — modifier, slot V20, host video.broll.fullscreen.

Produz expressão de fade to black nos ultimos out_s segundos antes do final
do B-roll (o host substitui END pelo tempo de fim real).

Build puro: sem I/O/rede/relógio. Tempos já no domínio do slot (GG5: sem speed).
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut

END_PLACEHOLDER = "END"  # o host substitui pelo tempo de fim real do B-roll


def build(params: dict, ctx: EffectContext) -> FxOut:
    out_s = float(params["out_s"])
    out_s_f = ctx.fmt.fmt("out_s", out_s)

    # Expressão de fade to black: alpha=1 ate END-out_s, depois decai para 0 em out_s
    # END eh um placeholder substituido pelo host com o tempo de fim real do B-roll
    fade_out = f"if(lt(t,{END_PLACEHOLDER}-{out_s_f}),1,({END_PLACEHOLDER}-t)/{out_s_f})"

    return FxOut(
        filters=[],
        inputs=[],
        out="",
        exprs={"fade_out": fade_out},
        events=[],
        findings=[],
    )
