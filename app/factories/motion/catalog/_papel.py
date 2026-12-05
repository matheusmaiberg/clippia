"""Kit `papel-meio-tom` para os tipos v2 do catálogo (stat-counter, quote-torn, photo-collage, headline-stack, timeline-ruler).

Reaproveita as peças POLIDAS do nível avançado (motion/elements.py: folha rasgada, etiqueta, carimbo, fita, `on2` em dois, sombra, textura de papel)
dentro de uma placa de interlúdio. Diferenças para o advanced: o elemento NÃO vira `.clip` próprio (a cena é o único clip; a visibilidade vem do
`fromTo` de entrada), e o tremor/flash do carimbo agem na placa do próprio interlúdio (não no #stage global).

Zonas (1080x1920): marca d'água [20,100,350,275] fica sobre a faixa kraft (tom médio, o logo preto e branco não some); texto próprio só em
ZONE_A (y 300-1160) e ZONE_B (y 1475-1860); a faixa de legenda (y 1180-1460) fica livre. Determinístico (semente por id), sem relógio/rede.
"""
from __future__ import annotations

import re

from .. import elements as E
from .. import styles as S
from ._common import transitions

FONTS = {"ariblk.ttf": "ArialBlack", "impact.ttf": "ImpactF", "georgiab.ttf": "GeorgiaB", "courbd.ttf": "CourierB"}
WM_BOX = (20, 100, 350, 275)
CAPTION_Y = (1180, 1460)
ZONE_A = (300, 1160)
ZONE_B = (1475, 1860)
INK, YEL, WHITE, KRAFT, PAPER = E.INK, E.YEL, E.WHITE, E.KRAFT, E.PAPER

HEAD_CSS = (S.root_css() + "".join(f'@font-face{{font-family:"{fam}";src:url("assets/fonts/{fn}")}}' for fn, fam in FONTS.items()) + E.PAPER_CSS +
            ".pp .pe{position:absolute}.pp-bg{position:absolute;inset:0}"
            ".pp-vig{position:absolute;inset:0;background:radial-gradient(ellipse at 50% 42%,rgba(255,255,255,0) 55%,rgba(60,40,10,.28))}"
            ".pp-shk{position:absolute;inset:0}.pp-fl{position:absolute;inset:0;background:#fff;opacity:0}"
            ".pp-txt{font-family:ArialBlack;color:" + E.V_INK + ";white-space:nowrap}")
ON2_JS = "const on2=(base,d)=>{const e=gsap.parseEase(base),n=Math.max(1,Math.round(d*15));return p=>e(Math.floor(p*n)/n)};\n"
_CLIP_RX = re.compile(r'<div class="clip" id="([^"]+)" data-start="[^"]*" data-duration="[^"]*" data-track-index="[^"]*" ')


def q(t: float) -> float:
    return E.q(t)


def piece(pid: str, gen, it: dict) -> tuple[str, str]:
    """Elemento do elements.py dentro da placa: sem `.clip` próprio; tremor/flash redirecionados para a placa do interlúdio."""
    h, j = gen(it)
    h = _CLIP_RX.sub(r'<div class="pe" id="\1" ', h, count=1)
    j = j.replace('"#stage"', f'"#{pid}-shk"').replace('"#flash"', f'"#{pid}-fl"')
    return h, j


def item(pid: str, key: str, t_in: float, t_out: float, box, text: str = "", params: dict | None = None, motion: dict | None = None) -> dict:
    return {"id": f"{pid}_{key}", "t_in": t_in, "t_out": t_out, "box": list(box), "text": text, "params": params or {}, "motion": motion or {}}


def kraft_band(pid: str, top: int = 0, h: int = 300, key: str = "kb") -> str:
    """Faixa kraft rasgada (topo: atrás da marca d'água, tom médio; base: moldura da colagem): meio-tom, profundidade de papel."""
    return (f'<div class="pe" style="left:0;top:{top}px;width:1080px;height:{h}px;filter:{E.SHADOW}"><div style="position:absolute;inset:0;background:{E.V_KRAFT};'
            f'clip-path:{E.torn(pid + key, 1080, h, 16, 44)};background-image:radial-gradient(rgba(0,0,0,.18) 22%,transparent 24%);background-size:12px 12px"></div></div>')


def plate(pid: str, inner: str, t0: float, dur: float) -> str:
    return (f'<div class="clip scene" id="{pid}" data-start="{t0:.4f}" data-duration="{dur:.4f}" data-track-index="1"><div class="plate pp" id="{pid}-p">'
            f'<div class="paper pp-bg"></div><div class="pp-vig"></div><div class="pp-shk" id="{pid}-shk">{kraft_band(pid)}{kraft_band(pid, 1650, 300, "kc")}{inner}</div>'
            f'<div class="pp-fl" id="{pid}-fl"></div></div></div>')


def scene(pid: str, inner: str, js: str, t0: float, dur: float, kind_in: str = "baixo", kind_out: str = "esq") -> tuple[str, str]:
    return plate(pid, inner, t0, dur), transitions(pid, t0, dur, kind_in, kind_out) + js


def text_w(s: str, fs: float, k: float = 0.78) -> float:
    """Largura aproximada de texto em ArialBlack MAIÚSCULO (k ~ 0,78 em)."""
    return len(s) * fs * k


def fit_fs(s: str, max_w: float, hi: int, lo: int, k: float = 0.78) -> int:
    fs = hi
    while fs > lo and text_w(s, fs, k) > max_w:
        fs -= 2
    return fs


def wrap_lines(text: str, fs: float, max_w: float, k: float) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        nxt = (cur + " " + w).strip()
        if cur and len(nxt) * fs * k > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = nxt
    if cur:
        lines.append(cur)
    return lines


def wrap_balanced(text: str, fs: float, max_w: float, k: float) -> list[str]:
    """Quebra gulosa e depois equilibrada: mesma quantidade de linhas, com a linha mais longa o menor possível (evita palavra órfã na última linha)."""
    base = wrap_lines(text, fs, max_w, k)
    best, w = base, max_w
    while w > fs * k * 3:
        w -= fs * k
        cand = wrap_lines(text, fs, w, k)
        if len(cand) != len(base):
            break
        best = cand
    return best


def roll_values(a: int, b: int, max_steps: int = 14) -> list[int]:
    """Valores intermediários do contador (sem o inicial), no máximo `max_steps` (pula de forma uniforme quando o salto é grande)."""
    n = abs(b - a)
    if n == 0:
        return []
    k = min(n, max_steps)
    out = [a + round((b - a) * i / k) for i in range(1, k + 1)]
    return [v for i, v in enumerate(out) if i == 0 or v != out[i - 1]]


def label_ok_len(fs: list, key: str, v, mx: int, wid: str, t: float, required: bool = False) -> None:
    if v is None or v == "":
        if required:
            fs.append({"nivel": "ERRO", "codigo": "interludio_param", "t": t, "msg": f"{wid}: falta o parâmetro «{key}»"})
        return
    if not isinstance(v, str):
        fs.append({"nivel": "ERRO", "codigo": "interludio_param", "t": t, "msg": f"{wid}: «{key}» precisa ser texto"})
    elif len(v) > mx:
        fs.append({"nivel": "ERRO", "codigo": "texto_longo", "t": t, "msg": f"{wid}: «{key}» com {len(v)} caracteres (máx. {mx}): «{v}»"})


def int_ok(fs: list, key: str, v, lo: int, hi: int, wid: str, t: float) -> bool:
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        fs.append({"nivel": "ERRO", "codigo": "interludio_param", "t": t, "msg": f"{wid}: «{key}» deve ser inteiro entre {lo} e {hi} (veio {v!r})"})
        return False
    return True
