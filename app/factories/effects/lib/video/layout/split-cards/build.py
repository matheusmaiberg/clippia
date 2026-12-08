"""Build do efeito V10.layout-split-cards — filtro, slot V10 (domínio pre).

Layout split-cards: vídeo em cima, fundo liso embaixo (cartões via ASS).
Replica _split_cards_layout do graph.py para [bg].

Build puro: sem I/O/rede/relógio. speed NÃO aparece aqui (GG5).
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera o filtro do split-cards ([bg]) a partir de [cv].

    Replica _split_cards_layout (graph.py:247-250):
      - [vtop] via scale_factor do host (V10.scale)
      - fundo [pb0] = color
      - vstack [vtop][pb0] -> [bg]

    Os cartões ASS são desenhados por cima no slot V70 (não aqui).
    """
    cv = ctx.canvas
    W, H = cv["w"], cv["h"]
    source_w = cv.get("source_w", W)
    vh = int(params.get("video_h", 858))
    bg = params.get("bg", "#000000")
    pre_dur = float(params.get("pre_dur", 10.0))
    scale = params.get("scale", 1.0)
    cx = f"({params.get('default_cx', 960):g})"
    cy = f"({params.get('default_cy', 0.0):g})"

    # scale_factor do host (V10.scale modifier)
    scale_factor_expr = ctx.host_exprs.get("scale_factor", f"{scale:g}")

    zm_amount = float(params.get("zoom_amount", 0.0))
    if zm_amount == 0:
        cw = max(2, min(int(source_w), int(W / scale / 2) * 2))
        ch = max(2, min(int(vh), int(vh / scale / 2) * 2))
        filt = [
            f"[cv]crop={cw}:{ch}:x='clip({cx}-{cw // 2},0,{source_w - cw})':"
            f"y='clip({cy}-{ch // 2},0,{vh - ch})',scale={W}:{vh},setsar=1[vtop]",
        ]
    else:
        filt = [
            f"[cv]scale=w='trunc({source_w}*{scale_factor_expr}/2)*2':"
            f"h='trunc({vh}*{scale_factor_expr}/2)*2':eval=frame,"
            f"crop={W}:{vh}:x='clip({cx}*iw/{source_w}-{W // 2},0,iw-{W})':"
            f"y='clip({cy}*ih/{vh}-{vh // 2},0,ih-{vh})',setsar=1[vtop]",
        ]

    ph_h = H - vh
    filt.append(f"color=c={bg}:s={W}x{ph_h}:d={pre_dur:.3f}[pb0]")
    filt.append("[vtop][pb0]vstack=inputs=2[bg]")

    return FxOut(
        filters=filt,
        inputs=[],
        out="[bg]",
    )
