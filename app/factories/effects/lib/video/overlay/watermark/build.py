"""Build do efeito V40.overlay-watermark — layer, slot V40 (domínio final).

Marca d'água (logo PNG): posição bottom-center (logo pequeno) ou tela cheia 1080x1920.
Replica o bloco de watermark do graph.py (linhas 681-690).

Build puro: sem I/O/rede/relógio. speed NÃO aparece aqui (GG5).

Retorna 2 filtros:
  filter[0]: processamento da entrada (scale+format) — aplicado ao input pelo graph.py
  filter[1]: overlay — o graph.py adiciona o prefixo [{last}][wm] antes
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera os filtros de marca d'água.

    O input do arquivo PNG é alocado pelo graph.py (índice = len(ctx.inputs)).
    O graph.py adiciona [{last}][wm] antes de filter[1].
    """
    position = params.get("position", "bottom-center")
    width = int(params.get("width", 318))
    margin_bottom = int(params.get("margin_bottom", 160))
    margin_top = int(params.get("margin_top", 0))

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

    # filter[0]: processamento da entrada (sem rótulo de entrada — o graph.py adiciona)
    if position in ("bottom-center", "top-center"):
        chain = f"scale={width}:-1,format=rgba[wm]"
    else:
        chain = f"scale=1080:1920,format=rgba[wm]"

    # filter[1]: overlay (sem prefixo [{last}][wm] — o graph.py adiciona)
    if position == "bottom-center":
        overlay = f"overlay=x='(main_w-overlay_w)/2':y='main_h-overlay_h-{margin_bottom}':format=auto[o1]"
    elif position == "top-center":
        overlay = f"overlay=x='(main_w-overlay_w)/2':y={margin_top}:format=auto[o1]"
    else:
        overlay = "overlay=0:0:format=auto[o1]"

    return FxOut(
        filters=[chain, overlay],
        inputs=[["-i", asset_path.as_posix()]],
        out="[o1]",
    )
