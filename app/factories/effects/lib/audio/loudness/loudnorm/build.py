"""Build do efeito audio.loudness.loudnorm@1 — normalização EBU R128 para entrega."""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def _fmt_measured(value: float | str) -> str:
    """Formata valores measured_* preservando a precisão original.
    Se for string, usa direto (compatibilidade com golden antigo).
    Se for float, usa precisão total (sem arredondar para .1f)."""
    if isinstance(value, str):
        return value
    # Para float, usa representação completa sem arredondar para 1 casa
    # (o golden antigo usava os valores brutos do JSON do ffmpeg)
    return f"{value:.10f}".rstrip('0').rstrip('.') if '.' in f"{value:.10f}" else str(value)


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera o filtro loudnorm do ffmpeg.
    
    Três modos:
    - one_pass: loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000
    - analyze: loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json (passada 1, só mede)
    - linear: loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=...:measured_TP=...:measured_LRA=...:measured_thresh=...:offset=...:linear=true:print_format=summary,aresample=48000 (passada 2)
    
    O motor chama build() duas vezes para analyze/linear:
    1. primeira chamada com mode="analyze" -> filtro com print_format=json
    2. segunda chamada com mode="linear" + measured_* injetados nos params
    """
    # Formatar parâmetros principais usando ctx.fmt (respeita x-fmt do effect.json = "g")
    I_f = ctx.fmt.fmt("I", params["I"])
    TP_f = ctx.fmt.fmt("TP", params["TP"])
    LRA_f = ctx.fmt.fmt("LRA", params["LRA"])
    mode = params["mode"]
    
    base = f"loudnorm=I={I_f}:TP={TP_f}:LRA={LRA_f}"
    
    if mode == "analyze":
        # Passada 1: só mede, imprime JSON no stderr
        filter_str = f"{base}:print_format=json"
    elif mode == "linear":
        # Passada 2: usa valores medidos da passada 1
        # measured_* são injetados pelo engine na 2ª chamada
        # Usar _fmt_measured para preservar precisão original (compatibilidade golden)
        measured_I = _fmt_measured(params["measured_I"])
        measured_TP = _fmt_measured(params["measured_TP"])
        measured_LRA = _fmt_measured(params["measured_LRA"])
        measured_thresh = _fmt_measured(params["measured_thresh"])
        offset = _fmt_measured(params["offset"])
        
        filter_str = (
            f"{base}:measured_I={measured_I}:measured_TP={measured_TP}:"
            f"measured_LRA={measured_LRA}:measured_thresh={measured_thresh}:"
            f"offset={offset}:linear=true:print_format=summary,aresample=48000"
        )
    else:
        # one_pass: normalização em uma passada
        filter_str = f"{base},aresample=48000"
    
    return FxOut(
        filters=[filter_str],
        inputs=[[]],
        out="[aloud]",
        exprs={},
        events=[],
        findings=[],
    )