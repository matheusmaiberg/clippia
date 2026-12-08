"""Build do efeito V60.overlay-progress-bar — layer, slot V60 (domínio pre).

Barra de progresso (color + overlay). Duração em domínio PRE (tl.pre_dur).
Replica o bloco de progress_bar do graph.py (linhas 708-712).

Build puro: sem I/O/rede/relógio. speed NÃO aparece aqui (GG5).

Retorna 2 filtros:
  filter[0]: fonte de cor (color+format, gera [bar]) — sem rótulo de entrada
  filter[1]: overlay — o graph.py adiciona o prefixo [{last}][bar] antes
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera os filtros de barra de progresso.

    Params:
      enabled — se a barra está ativada (se False, retorna sem filtros)
      height, y — geometria
      color — cor da barra (ffmpeg color expression)
      pre_dur — duração da linha pré-speed (já convertida pelo graph.py)

    Sem arquivo de entrada (usa color source).
    """
    if not params.get("enabled", True):
        return FxOut(filters=[], inputs=[], out="")

    cv = ctx.canvas
    W = cv["w"]
    height = int(params.get("height", 10))
    y = int(params.get("y", 940))
    color = params.get("color", "white@0.95")
    pre_dur = float(params.get("pre_dur", 10.0))

    # filter[0]: fonte de cor (sem rótulo de entrada — o graph.py adiciona se necessário)
    chain = f"color=c={color}:s={W}x{height}:d={pre_dur:.3f},format=rgba[bar]"

    # filter[1]: overlay (sem prefixo [{last}][bar] — o graph.py adiciona)
    overlay = f"overlay=x='-w+w*t/{pre_dur:.3f}':y={y}:format=auto[o2]"

    return FxOut(
        filters=[chain, overlay],
        inputs=[],
        out="[o2]",
    )
