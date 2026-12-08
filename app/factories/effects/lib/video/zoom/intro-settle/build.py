"""Build do efeito video.zoom.intro-settle — modifier que injeta scale_factor no host (video.layout)."""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera a expressão scale_factor modificada para o host video.layout.
    
    A expressão do host (layout) vem em ctx.host_exprs["scale_factor"].
    O modifier multiplica: host_expr * (1 + amount * pow(1 - min(t/duration_s, 1), curve))
    
    Otimização: se amount == 0, retorna expressão original do host (sem zoom = mantém crop= no split).
    """
    amount = params["amount"]
    duration_s = params["duration_s"]
    curve = params["curve"]

    # Formatar usando ctx.fmt (respeita x-fmt do effect.json)
    amount_f = ctx.fmt.fmt("amount", amount)
    duration_s_f = ctx.fmt.fmt("duration_s", duration_s)

    # Expressão base do host (ex.: "1.0" ou "min(1080/iw,1920/ih)*1.0")
    host_expr = ctx.host_exprs.get("scale_factor", "1.0")

    # Se amount == 0, retorna expressão original (otimização split: crop= antes de scale=)
    if amount == 0:
        expr = host_expr
    else:
        # Modifier: host_expr * (1 + amount * pow(1 - min(t/duration_s, 1), curve))
        zoom_expr = f"(1+{amount_f}*pow(1-min(t/{duration_s_f},1),{curve}))"
        expr = f"({host_expr})*{zoom_expr}"

    # Retornar expressão para o host injetar como scale_factor
    return FxOut(
        filters=[],
        inputs=[],
        out="",
        exprs={"scale_factor": expr},
        events=[],
        findings=[],
    )