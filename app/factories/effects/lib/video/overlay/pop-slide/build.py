"""Build do efeito V50.overlay-pop-slide — layer, slot V50 (domínio final).

Imagem que desliza lateralmente sobre o vídeo (pop).
Replica o bloco de pop do graph.py (linhas 699-707).

Build puro: sem I/O/rede/relógio. speed NÃO aparece aqui (GG5).

Retorna 2 filtros:
  filter[0]: processamento da entrada (scale+format) — aplicado ao input pelo graph.py
  filter[1]: overlay — o graph.py adiciona o prefixo [{last}][pk{N}] antes
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera os filtros de pop slide.

    Params (já no domínio do slot V50 = final, exceto slide_s em pre):
      at, duration — início/duração em domínio final (já convertidos pelo graph.py)
      side — 'right' ou 'left'
      height, y, margin — geometria
      slide_s — duração do deslize (já convertida para final pelo graph.py)

    O input do arquivo é alocado pelo graph.py.
    """
    at = float(params["at"])
    duration = float(params["duration"])
    side = params.get("side", "right")
    height = int(params.get("height", 600))
    y = int(params.get("y", 800))
    margin = int(params.get("margin", 40))
    slide_s = float(params.get("slide_s", 0.3))

    asset_id = params.get("file", "")
    asset_path = ctx.assets.get_path(asset_id) or ctx.assets.get_path(asset_id.split(":", 1)[1] if ":" in asset_id else asset_id)
    if asset_path is None:
        return FxOut(
            filters=[],
            inputs=[],
            out="",
            findings=[{
                "nivel": "ERRO",
                "msg": f"asset nao resolvido: {asset_id}",
                "campo": "file",
                "codigo": "fx_asset_nao_resolvido",
            }],
        )

    ps = at
    pd = duration
    e = ps + pd
    T = slide_s
    k = (f"(1-pow(1-min(clip((t-{ps:.4f})/{T:.4f},0,1),"
         f"clip(({e:.4f}-t)/{T:.4f},0,1)),2))")
    if side == "right":
        x = f"W-(w+{margin})*{k}"
    else:
        x = f"-w+(w+{margin})*{k}"

    # filter[0]: processamento da entrada (sem rótulo — o graph.py adiciona)
    chain = f"scale=-2:{height},format=rgba"

    # filter[1]: overlay (sem prefixo [{last}][pk{N}] — o graph.py adiciona)
    overlay = (f"overlay=x='{x}':y={y}:enable='between(t,{ps:.4f},{e:.4f})':"
               f"shortest=1:format=auto")

    return FxOut(
        filters=[chain, overlay],
        inputs=[["-loop", "1", "-t", f"{ctx.tl.pre_dur + 1:.3f}", "-i", asset_path.as_posix()]],
        out="[op]",
    )
