"""Build do efeito video.transition.slide-in@1 — modifier, slot V20, host video.broll.fullscreen.

Produz expressões de alpha (fade-in) e blur (desfoque horizontal que decai)
para o host B-roll aplicar sobre a entrada do clipe.

Build puro: sem I/O/rede/relógio. Tempos já no domínio do slot (GG5: sem speed).
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    in_s = float(params["in_s"])
    in_curve = int(params["in_curve"])
    blur_sigma = float(params["blur_sigma"])
    alpha_in_s = float(params["alpha_in_s"])

    in_s_f = ctx.fmt.fmt("in_s", in_s)
    alpha_in_f = ctx.fmt.fmt("alpha_in_s", alpha_in_s)
    sigma_f = ctx.fmt.fmt("blur_sigma", blur_sigma)
    curve_f = ctx.fmt.fmt("in_curve", float(in_curve))

    # Expressão de alpha: rampa de 0 a 1 durante alpha_in_s (a partir de t=0 do segmento)
    alpha_in = f"if(lt(t,{alpha_in_f}),t/{alpha_in_f},1)"

    # Expressão de blur: sigma ativo durante 60% do deslize, depois 0
    blur_end = 0.6 * in_s
    blur_end_f = ctx.fmt.fmt("in_s", blur_end)
    blur_sigma_expr = f"if(lt(t,{blur_end_f}),{sigma_f},0)"

    # Expressão de posição de entrada (deslize da direita): x = W * (1 - clip(t/in_s,0,1))^curve
    slide_x = f"W*pow(1-clip(t/{in_s_f},0,1),{curve_f})"

    return FxOut(
        filters=[],
        inputs=[],
        out="",
        exprs={
            "alpha_in": alpha_in,
            "blur_sigma": blur_sigma_expr,
            "slide_x": slide_x,
        },
        events=[],
        findings=[],
    )
