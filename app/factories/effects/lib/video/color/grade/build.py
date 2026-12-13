"""Build do efeito video.color.grade@1 — layer, slot V5 (domínio pre, chain_rank 15).

Look "Dark Teal & Orange": sombras frias, realces quentes preservados, contraste alto.
Cadeia (uma string de filtros FFmpeg, sem rótulos):
  colorbalance (sombras/meios frios; realces ficam quentes) -> curves (contraste/pretos/sombras/realces/brancos)
  -> vibrance (saturação seletiva) -> eq (saturação global) -> unsharp -> vignette -> lut3d opcional.

Escalas: todos os parâmetros em -100..100 (como num editor); contraste/curvas em pontos da curva 0..1.
Build puro: sem I/O/rede/relógio. Não depende de ctx.fmt: os valores derivados usam formato fixo.
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def _f(v: float, nd: int = 4) -> str:
    return format(round(v, nd), "g")


def build(params: dict, ctx: EffectContext) -> FxOut:
    p = lambda k, d=0.0: float(params.get(k, d))
    contrast, highlights, shadows = p("contrast"), p("highlights"), p("shadows")
    whites, blacks = p("whites"), p("blacks")
    temperature, tint = p("temperature"), p("tint")
    saturation, vibrance, sharpen = p("saturation"), p("vibrance"), p("sharpen")
    vig_int = p("vignette_intensity")
    lut_file = params.get("lut_file") or ""

    parts: list[str] = []

    # 1) Temperatura/tint. Negativo = frio: azula SOMBRAS e MEIOS; realces ficam (levemente) quentes.
    cool = -temperature * 0.01                      # -10 -> +0.10
    rs, bs = -0.5 * cool, 0.8 * cool
    rm, bm = -0.2 * cool, 0.3 * cool
    rh, bh = 0.0, 0.0                               # realces intocados (não esfria nem esquenta)
    gm = tint * 0.005 * 0.5
    gs = tint * 0.005 * 0.3
    if cool or tint:
        parts.append(f"colorbalance=rs={_f(rs)}:gs={_f(gs)}:bs={_f(bs)}:rm={_f(rm)}:gm={_f(gm)}:bm={_f(bm)}:"
                     f"rh={_f(rh)}:gh=0:bh={_f(bh)}")

    # 2) Curva mestre: pontos (x, y) monotônicos. contraste = S em 0.25/0.75; sombras/realces deslocam esses pontos;
    #    pretos mexem no pé da curva (x=0.1); brancos no topo.
    pts = [
        (0.0, 0.0),
        (0.1, 0.1 + blacks * 0.001),
        (0.25, 0.25 - contrast * 0.0015 + shadows * 0.001),
        (0.5, 0.5),
        (0.75, 0.75 + contrast * 0.0015 + highlights * 0.001),
        (1.0, 1.0 + whites * 0.001),
    ]
    out_pts, prev = [], -1.0
    for x, y in pts:
        y = min(max(y, 0.0), 1.0)
        y = max(y, prev + 0.001) if x else 0.0      # força crescente: curva monotônica
        y = min(y, 1.0)
        out_pts.append((x, y))
        prev = y
    if any(abs(x - y) > 1e-9 for x, y in out_pts):
        parts.append("curves=master='" + " ".join(f"{_f(x)}/{_f(y)}" for x, y in out_pts) + "'")

    # 3) Vibrance (satura mais o que está menos saturado; poupa tons de pele) e saturação global
    if vibrance:
        parts.append(f"vibrance=intensity={_f(max(-2.0, min(2.0, vibrance * 0.02)), 3)}")
    if saturation:
        parts.append(f"eq=saturation={_f(max(0.0, min(3.0, 1 + saturation * 0.01)), 3)}")

    # 4) Nitidez (luma apenas)
    if sharpen > 0:
        parts.append(f"unsharp=5:5:{_f(min(2.0, sharpen * 0.02), 3)}:5:5:0")

    # 5) Vinheta: no FFmpeg `angle` MAIOR = vinheta MAIS forte (PI/5 ~ 0.63 é o padrão, já visível; PI/2 escurece até preto).
    #    20% -> ~0.36 rad: só um escurecimento leve nas bordas, sem desenhar um oval.
    if vig_int > 0:
        ang = min(1.2, 0.2 + min(vig_int, 100) * 0.008)
        parts.append(f"vignette=angle={_f(ang, 3)}")

    # 6) LUT opcional
    if lut_file:
        parts.append(f"lut3d='{lut_file}'")

    return FxOut(filters=[",".join(parts) or "null"], inputs=[], out="", exprs={}, events=[], findings=[])
