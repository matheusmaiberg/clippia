"""Build do efeito audio.edge.segment-fade@1 — fade-in/borda-inicial + fade-out/borda-final (domínio PRE).

Produz: afade=t=in:st=0:d=<fade_in_s>,afade=t=out:st=<dur-fade_out>:d=<fade_out_s>

Tempos já vêm no domínio do slot (pre) — NÃO usar speed aqui (GG5).
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera o filtro de fade de borda de um segmento de áudio.

    Parâmetros:
      fade_in_s  — duração do fade-in no início (domínio pre, x-tempo: pre)
      fade_out_s — duração do fade-out no fim   (domínio pre, x-tempo: pre)
      duration_s — duração total do trecho      (domínio pre, x-tempo: pre)
    """
    fade_in_f = ctx.fmt.fmt("fade_in_s", params["fade_in_s"])
    fade_out_f = ctx.fmt.fmt("fade_out_s", params["fade_out_s"])
    duration_f = ctx.fmt.fmt("duration_s", params["duration_s"])

    # st do fade-out = duracao total - fade_out_s (calcula com numeros, nao com strings formatadas)
    st_out = float(params["duration_s"]) - float(params["fade_out_s"])
    st_out_f = ctx.fmt.fmt("duration_s", st_out)

    filter_str = (
        f"afade=t=in:st=0:d={fade_in_f},"
        f"afade=t=out:st={st_out_f}:d={fade_out_f}"
    )

    return FxOut(
        filters=[filter_str],
        inputs=[[]],
        out="[aedge]",
        exprs={},
        events=[],
        findings=[],
    )
