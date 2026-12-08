"""Build do efeito V10.layout-split — filtro, slot V10 (domínio pre).

Layout split: vídeo em cima (1080 x video_h), fotos embaixo (1080 x 1920-video_h).
Replica _split_top do graph.py para o [vtop], depois cada foto é adicionada
pelo graph.py via overlays sobre [pb0]..[pbN] e vstack final.

Build puro: sem I/O/rede/relógio. speed NÃO aparece aqui (GG5).
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera o filtro do topo do split ([vtop]) a partir de [cv].

    Replica _split_top (graph.py:196-223):
      - amount == 0: crop na fonte antes de scale (otimização G3.2)
      - amount > 0: scale com scale_factor_expr

    scale_factor_expr vem de V10.scale via ctx.host_exprs["scale_factor"].
    Para split: base_scale = ly["scale"], scale_factor = scale * zoom_factor.
    """
    cv = ctx.canvas
    W = cv["w"]
    source_w = cv.get("source_w", W)
    vh = int(params.get("video_h", 858))
    scale = params.get("scale", 1.0)
    cx = f"({params.get('default_cx', 960):g})"
    cy = f"({params.get('default_cy', 0.0):g})"

    # scale_factor do host (V10.scale modifier)
    scale_factor_expr = ctx.host_exprs.get("scale_factor", f"{scale:g}")

    zm_amount = float(params.get("zoom_amount", 0.0))
    if zm_amount == 0:
        # Otimização: recorte na fonte antes de scale (G3.2)
        cw = max(2, min(int(source_w), int(W / scale / 2) * 2))
        ch = max(2, min(int(vh), int(vh / scale / 2) * 2))
        filt = (
            f"[cv]crop={cw}:{ch}:x='clip({cx}-{cw // 2},0,{source_w - cw})':"
            f"y='clip({cy}-{ch // 2},0,{vh - ch})',scale={W}:{vh},setsar=1[vtop]"
        )
    else:
        filt = (
            f"[cv]scale=w='trunc({source_w}*{scale_factor_expr}/2)*2':"
            f"h='trunc({vh}*{scale_factor_expr}/2)*2':eval=frame,"
            f"crop={W}:{vh}:x='clip({cx}*iw/{source_w}-{W // 2},0,iw-{W})':"
            f"y='clip({cy}*ih/{vh}-{vh // 2},0,ih-{vh})',setsar=1[vtop]"
        )

    return FxOut(
        filters=[filt],
        inputs=[],
        out="[vtop]",
    )
