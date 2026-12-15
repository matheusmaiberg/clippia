"""Build do efeito video.mask.rounded@1 — moldura 4:5 com cantos arredondados sobre canvas preto.

Contrato de rótulos: entra `[mv]` (a janela já recortada e graduada, `target_width x target_height`),
sai `[bg]` (canvas cheio). `FxOut.filters` traz as LINHAS do filter_graph (uma por item), sem input extra:

- máscara = UM quadro gerado por `geq` e repetido por `loop` (custo de 1 quadro, não por quadro);
- abertura animada = duas barras pretas que deslizam por `overlay` com `t` (o `crop` não aceita `t` em w/h);
- `pad` centra a janela no canvas preto.

Build puro: sem I/O/rede/relógio.
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    W, H = int(ctx.canvas["w"]), int(ctx.canvas["h"])
    fps = ctx.canvas.get("fps", 30)
    bw, bh = int(params["target_width"]), int(params["target_height"])
    r = int(params["corner_radius"])
    if bw > W or bh > H:
        return FxOut(findings=[{"nivel": "ERRO", "campo": "target_height", "msg": f"janela {bw}x{bh} maior que o canvas {W}x{H}"}])

    bg = str(params.get("bg_color") or "black")                       # knob layout.bg (default preto = legado)
    lum_bg = 235 if bg.strip().lower() in ("white", "0xffffff", "0xfff", "#ffffff") else 16
    dist = f"hypot(max(max({r}-X-0.5,X+0.5-({bw}-{r})),0),max(max({r}-Y-0.5,Y+0.5-({bh}-{r})),0))"
    lines = [
        f"color=c={bg}:s={bw}x{bh}:r={fps}:d=0.04,format=yuva420p,"
        f"geq=lum='{lum_bg}':cb='128':cr='128':a='255*gt({dist},{r})',loop=loop=-1:size=1:start=0[mk]",
        "[mv][mk]overlay=0:0:format=auto:shortest=1[mc]",
    ]
    last = "mc"
    if params["enabled_open"] and params.get("bars_top", True):
        d = float(params["anim_duration"])
        bar = (bh - int(params["start_height"])) // 2
        if bar > 0 and d > 0:
            x = f"min(t/{d},1)"
            e = f"(2*{x}-{x}*{x})"                      # ease-out quad
            for nome, y in (("bt", f"-{bar}*{e}"), ("bb", f"{bh - bar}+{bar}*{e}")):
                lines.append(f"color=c={bg}:s={bw}x{bar}:r={fps}:d={d + 0.1:.3f}[{nome}]")
                lines.append(f"[{last}][{nome}]overlay=x=0:y='{y}':eof_action=repeat:"
                             f"enable='lt(t,{d + 0.05:.3f})':format=auto[m{nome}]")
                last = f"m{nome}"
    oy = int(params.get("offset_y", 0))
    lines.append(f"[{last}]pad={W}:{H}:{(W - bw) // 2}:{max(0, (H - bh) // 2 + oy)}:color={bg},setsar=1[bg]")
    return FxOut(filters=lines, inputs=[], out="[bg]", exprs={}, events=[], findings=[])
