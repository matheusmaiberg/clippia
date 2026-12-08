"""Build do efeito V10.layout-standard — filtro, slot V10 (domínio pre).

Concatena os segmentos da fonte e aplica escala 9:16 com zoom de abertura.
Produz [bg] a partir de [cv] (entrada upstream já concatenada pelo grafo).

Build puro: sem I/O/rede/relógio. Tempos já no domínio do slot (GG5: sem speed).
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera scale + crop do layout standard a partir de [cv] (upstream).

    Replica o template antigo do graph.py byte-a-byte (GG2):
      [cv]scale=w='trunc({H}*{sw}/{sh}*{Z}/2)*2':h='trunc({H}*{Z}/2)*2':eval=frame,
      crop={W}:{H}:x='clip(({cx})*iw/{sw}-{W//2},0,iw-{W})':y='(ih-{H})/2',setsar=1[bg]

    O zoom_factor_expr vem de V10.scale via ctx.host_exprs["scale_factor"]
    (ou "1" quando não há zoom). base_scale = H/sh para standard.
    """
    cv = ctx.canvas
    W, H = cv["w"], cv["h"]
    sw = cv.get("source_w", W)
    sh = cv.get("source_h", round(sw * 9 / 16))

    # scale_factor do host (V10.scale modifier) — já inclui base_scale * zoom
    scale_factor_expr = ctx.host_exprs.get("scale_factor", "1.0")

    cx = f"({params.get('default_cx', 960):g})"
    cy_offset = f"({params.get('default_cy', 0.0):g})"

    # scale + crop (replica exata do graph.py:662-664 para GG2)
    filt = (
        f"[cv]scale=w='trunc({H}*{sw}/{sh}*{scale_factor_expr}/2)*2':"
        f"h='trunc({H}*{scale_factor_expr}/2)*2':eval=frame,"
        f"crop={W}:{H}:x='clip({cx}*iw/{sw}-{W // 2},0,iw-{W})':"
        f"y='(ih-{H})/2',setsar=1[bg]"
    )

    return FxOut(
        filters=[filt],
        inputs=[],
        out="[bg]",
    )
