"""Efeito video.zoom.cut-alternate@1 — modifier LAB, slot V10, host video.layout.

Alterna por corte de câmera: plano zoomado faz push-in LENTO até `amount`
ao longo do plano (limitado por `push_s`); plano seguinte volta ao normal
com tracking. Começa zoomado quando `start_zoomed`. Os cortes (`cuts`) e o
fim (`end_s`) vêm do host a partir dos blocos do tracking, no domínio em que
o host avalia `t`; a queda aos cortes é mascarada pela própria troca de plano.

Build puro: sem I/O/rede/relógio. `zoom_factor_at` é a mesma matemática em
Python — fonte única para o `faceplace` escalar a âncora da legenda.
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def _intervals(cuts, end_s: float, start_zoomed: bool):
    """(início, fim, zoomado) por plano, alternando a partir do primeiro."""
    bounds = [0.0] + [float(c) for c in cuts] + [float(end_s)]
    return [(bounds[i], bounds[i + 1], (i % 2 == 0) == bool(start_zoomed))
            for i in range(len(bounds) - 1) if bounds[i + 1] > bounds[i]]


def parse_start_zoomed(value) -> bool:
    """`start_zoomed` declarado na receita: bool direto ou string ("false"/"0"/"no"/"" = desligado).
    Fonte única — o CameraPlan importa daqui em vez de reparsear."""
    if isinstance(value, bool):
        return value
    return str(value).lower() not in ("0", "false", "no", "")


def zoom_factor_at(cuts, amount: float, start_zoomed: bool, push_s: float, end_s: float, t: float) -> float:
    """Fator de escala em `t` (numérico): plano zoomado empurra 1 -> 1+amount em
    min(duração do plano, push_s) e segura; plano normal fica em 1.
    Fora de todos os intervalos (t<0, t>=end_s, end_s=0) devolve 1.0 — é o que a expressão
    de `build` produz nesses pontos (cada termo zera fora do seu [a,b))."""
    for a, b, zoomed in _intervals(cuts or [], end_s, start_zoomed):
        if a <= t < b:
            if not zoomed:
                return 1.0
            ramp = min(b - a, push_s) if push_s and push_s > 0 else (b - a)
            return 1.0 + float(amount) * min(1.0, max(0.0, (t - a) / ramp if ramp > 0 else 1.0))
    return 1.0


def build(params: dict, ctx: EffectContext) -> FxOut:
    amount = float(params.get("amount", 0.12))
    push_s = float(params.get("push_s", 0) or 0)
    end_s = float(params.get("end_s", 0) or 0)
    start_zoomed = parse_start_zoomed(params.get("start_zoomed", True))
    cuts = [float(c) for c in (params.get("cuts") or [])]

    amount_f = ctx.fmt.fmt("amount", amount)
    terms = []
    for a, b, zoomed in _intervals(cuts, end_s, start_zoomed):
        if not zoomed:
            continue
        ramp = min(b - a, push_s) if push_s > 0 else (b - a)
        ramp_f = f"{ramp:.4f}"
        terms.append(f"if(lt(t,{a:.4f}),0,if(lt(t,{b:.4f}),clip((t-{a:.4f})/{ramp_f},0,1),0))")
    level = "+".join(terms) if terms else "0"
    scale_expr = f"(1+{amount_f}*({level}))"

    return FxOut(
        filters=[],
        inputs=[],
        out="",
        exprs={"scale_cut_zoom": scale_expr},
        events=[],
        findings=[],
    )
