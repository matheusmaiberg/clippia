"""Efeito video.zoom.punch-in@1 — modifier LAB, slot V10, host video.layout.

Produz expressão de scale (zoom rápido) para o host V10 aplicar sobre o clipe:
sobe para 1+amount durante in_s, segura hold_s, desce durante out_s.

Build puro: sem I/O/rede/relógio. Tempos já no domínio do slot (GG5: sem speed).
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    at = float(params["at"])
    amount = float(params.get("amount", 0.12))
    in_s = float(params.get("in_s", 0.08))
    hold_s = float(params.get("hold_s", 1.2))
    out_s = float(params.get("out_s", 0.25))

    at_f = ctx.fmt.fmt("at", at)
    amount_f = ctx.fmt.fmt("amount", amount)
    in_f = ctx.fmt.fmt("in_s", in_s)
    hold_f = ctx.fmt.fmt("hold_s", hold_s)
    out_f = ctx.fmt.fmt("out_s", out_s)

    # Expressão de scale: 1 -> 1+amount durante in_s, mantém durante hold_s,
    # volta para 1 durante out_s (t em relação ao início do segmento do B-roll/clipe).
    # t_at = t - at ; sobe em [0, in_s]; plana em [in_s, in_s+hold_s]; desce em [in_s+hold_s, in_s+hold_s+out_s]
    t_at = f"(t-{at_f})"
    scale_expr = (
        f"1+{amount_f}*"
        f"min(1, max(0, clip({t_at}/{in_f},0,1)))*"
        f"max(0, min(1, clip(({t_at}-{in_f}-{hold_f})/{out_f},0,1)-1)*-1 + 1)"
    )
    # Simplificação robusta: escala = 1 + amount * rampa_sobe * rampa_desce
    # rampa_sobe = clip((t-at)/in_s, 0, 1)
    # rampa_desce = 1 - clip((t-at-in_s-hold_s)/out_s, 0, 1)
    scale_expr = (
        f"1+{amount_f}*"
        f"clip(({t_at})/{in_f},0,1)*"
        f"(1-clip(({t_at}-{in_f}-{hold_f})/{out_f},0,1))"
    )

    return FxOut(
        filters=[],
        inputs=[],
        out="",
        exprs={"scale_punch_in": scale_expr},
        events=[],
        findings=[],
    )
