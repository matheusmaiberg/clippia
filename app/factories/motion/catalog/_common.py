"""Peças comuns do catálogo: tokens do pack, placa de fundo (tom médio, para o logo preto e branco da marca d'água não sumir) e transições de entrada/saída."""
from __future__ import annotations

import json

PACK = {
    "nome": "registry-basico@1",
    "titulo": "Archivo Black",
    "rotulo": "Inter",
    "mao": "Caveat",
    "tinta": "#141414",
    "papel": "#f4f2ec",
    "acento": "#ffd400",
    "alerta": "#ff2a4d",
    "azul": "#2a7fff",
    "ciano": "#35c8d9",
}
IN_S, OUT_S = 0.22, 0.2


def js_str(v) -> str:
    return json.dumps(v, ensure_ascii=False)


def plate(pid: str, bg: str, inner: str, t0: float, dur: float) -> str:
    return f'<div class="clip scene" id="{pid}" data-start="{t0:.4f}" data-duration="{dur:.4f}" data-track-index="1"><div class="plate" id="{pid}-p" style="background:{bg}">{inner}</div></div>'


def transitions(pid: str, t0: float, dur: float, kind_in: str = "baixo", kind_out: str = "esq") -> str:
    """Entrada: a placa chega por baixo (ou pela direita); saída: sai para a esquerda (ou para cima). Pura função do tempo da timeline."""
    fi = {"baixo": "y:1920,x:0", "dir": "x:1080,y:0", "esq": "x:-1080,y:0"}[kind_in]
    fo = {"esq": "x:-1080,y:0", "cima": "y:-1920,x:0", "baixo": "y:1920,x:0"}[kind_out]
    return (f'tl.fromTo("#{pid}-p",{{{fi}}},{{x:0,y:0,duration:{IN_S},ease:"power3.out"}},{t0:.4f});'
            f'tl.to("#{pid}-p",{{{fo},duration:{OUT_S},ease:"power3.in"}},{t0 + dur - OUT_S - 0.02:.4f});')


BASE_CSS = """
.scene{left:0;top:0;width:1080px;height:1920px}
.plate{position:absolute;left:0;top:0;width:1080px;height:1920px;overflow:hidden}
.grain{position:absolute;inset:0;background-image:radial-gradient(rgba(0,0,0,.13) 1.2px,transparent 1.4px);background-size:9px 9px;opacity:.5}
.abs{position:absolute}
.ln{white-space:nowrap}
"""
