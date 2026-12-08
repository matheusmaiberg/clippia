"""Build do efeito V10.layout-split-video — filtro, slot V10 (domínio pre).

Layout split-video: podcast em cima, trechos de vídeo externo embaixo.
Replica _split_top + fundo inferior + vstack do graph.py para [bg].

Build puro: sem I/O/rede/relógio. speed NÃO aparece aqui (GG5).
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera o filtro do split-video ([bg]) a partir de [cv].

    Replica _split_video_layout (graph.py:226-244):
      - [vtop] via scale_factor do host (V10.scale)
      - fundo [pb0] = color
      - cada trecho: trim+crop+scale+fps+setpts -> [phN], overlay sobre [pbN]
      - vstack [vtop][pbN] -> [bg]

    Os trechos de vídeo (inputs -i) são alocados pelo graph.py.
    """
    cv = ctx.canvas
    W, H = cv["w"], cv["h"]
    source_w = cv.get("source_w", W)
    vh = int(params.get("video_h", 858))
    bg = params.get("bg", "#000000")
    wf = float(params.get("work_fps", 60))
    pre_dur = float(params.get("pre_dur", 10.0))
    scale = params.get("scale", 1.0)
    cx = f"({params.get('default_cx', 960):g})"
    cy = f"({params.get('default_cy', 0.0):g})"

    # scale_factor do host (V10.scale modifier)
    scale_factor_expr = ctx.host_exprs.get("scale_factor", f"{scale:g}")

    ph_h = H - vh
    n_vclips = int(params.get("n_vclips", 0))

    filt = []
    # Topo (vídeo)
    zm_amount = float(params.get("zoom_amount", 0.0))
    if zm_amount == 0:
        cw = max(2, min(int(source_w), int(W / scale / 2) * 2))
        ch = max(2, min(int(vh), int(vh / scale / 2) * 2))
        filt.append(
            f"[cv]crop={cw}:{ch}:x='clip({cx}-{cw // 2},0,{source_w - cw})':"
            f"y='clip({cy}-{ch // 2},0,{vh - ch})',scale={W}:{vh},setsar=1[vtop]"
        )
    else:
        filt.append(
            f"[cv]scale=w='trunc({source_w}*{scale_factor_expr}/2)*2':"
            f"h='trunc({vh}*{scale_factor_expr}/2)*2':eval=frame,"
            f"crop={W}:{vh}:x='clip({cx}*iw/{source_w}-{W // 2},0,iw-{W})':"
            f"y='clip({cy}*ih/{vh}-{vh // 2},0,ih-{vh})',setsar=1[vtop]"
        )

    # Fundo inferior
    filt.append(f"color=c={bg}:s={W}x{ph_h}:d={pre_dur:.3f}:r={wf:.3f}[pb0]")

    # Cada trecho de vídeo
    for k in range(n_vclips):
        s = float(params.get(f"vclip_{k}_start", 0.0))
        e = float(params.get(f"vclip_{k}_end", 0.0))
        cw, ch, x0, y0 = params.get(f"vclip_{k}_crop", [source_w, vh, 0, 0])
        filt.append(
            f"[{n_vclips + k}:v]trim=duration={e - s:.4f},crop={cw}:{ch}:{x0}:{y0},"
            f"scale={W}:{ph_h}:flags=lanczos,setsar=1,fps={wf:.3f},"
            f"setpts=PTS-STARTPTS+{s:.4f}/TB[ph{k}]"
        )
        filt.append(
            f"[pb{k}][ph{k}]overlay=x=0:y=0:enable='between(t,{s:.4f},{e:.4f})':"
            f"eof_action=pass:format=auto[pb{k + 1}]"
        )

    filt.append(f"[vtop][pb{n_vclips}]vstack=inputs=2[bg]")

    return FxOut(
        filters=filt,
        inputs=[],
        out="[bg]",
    )
