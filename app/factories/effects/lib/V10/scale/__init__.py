"""Build do efeito V10.scale — injeta scale_factor no host (video.layout)."""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera a expressão scale_factor para o host video.layout.
    A expressão segue o padrão do graph.py: Z = (1+zoom_amount*pow(1-min(t/zoom_duration,1),2))
    """
    base_scale = params["base_scale"]
    zoom_amount = params["zoom_amount"]
    zoom_duration = params["zoom_duration"]

    # Formatar usando ctx.fmt (respeita x-fmt do effect.json)
    base_scale_f = ctx.fmt.fmt("base_scale", base_scale)
    zoom_amount_f = ctx.fmt.fmt("zoom_amount", zoom_amount)
    zoom_duration_f = ctx.fmt.fmt("zoom_duration", zoom_duration)

    # Velocidade vem do timeline (ctx.tl.speed) - mas efeitos NÃO veem speed diretamente
    # A expressão usa t no domínio PRE, então speed não aparece aqui
    if zoom_amount == 0:
        expr = base_scale_f
    else:
        expr = f"(1+{zoom_amount_f}*pow(1-min(t/{zoom_duration_f},1),2))"

    # Retornar expressão para o host injetar como scale_factor
    return FxOut(
        filters=[],
        inputs=[],
        out="",
        exprs={"scale_factor": expr},
        events=[],
        findings=[],
    )