"""Build do efeito V70.text-ass-render — layer, slot V70 (domínio pre).

Aplica arquivo .ass como legenda sobre o vídeo.
Replica o bloco de ASS do graph.py (linhas 713-720).

Build puro: sem I/O/rede/relógio. speed NÃO aparece aqui (GG5).

Retorna 1 filtro:
  filter[0]: ass={ass_file} — o graph.py adiciona [{last}] antes e [v]/[vo] depois
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut


def build(params: dict, ctx: EffectContext) -> FxOut:
    """Gera o filtro ASS.

    Params:
      ass_file — caminho/nome do arquivo .ass (legenda, hook, cartões)

    O graph.py adiciona [{last}] antes e [v] (speed==1.0) ou [vo] (speed!=1.0) depois.
    """
    ass_file = params.get("ass_file", "")
    if not ass_file:
        return FxOut(
            filters=[],
            inputs=[],
            out="",
            findings=[{
                "nivel": "ERRO",
                "msg": "ass_file não informado",
                "campo": "ass_file",
                "codigo": "fx_ass_sem_arquivo",
            }],
        )

    return FxOut(
        filters=[f"ass={ass_file}"],
        inputs=[],
        out="[v]",
    )
