"""Fase OPCIONAL `medidas` do swarm (só código, 0 requisição): roda as medidas listadas em `dimensionamento.medidas` (padrão `["loop"]`) sobre os momentos do pool e grava
`medidas.json` à parte (por id de momento). A nota só LÊ (uma linha por momento no prompt) e o moments.md ganha uma coluna por medida; nada filtra nem reordena.
Sem a fase no grafo, ou com `medidas: []`, nota e moments.md saem byte a byte como antes. Medida nova = um módulo com `medir(idx, momento, lim)`, `resumo(dict)`, `FRASE_NOTA` + uma linha em REGISTRO."""
from __future__ import annotations

from . import loop

VERSION = "1"
PROMPTS: list[str] = []
SCHEMA = "medidas/1"
REGISTRO = {"loop": loop}


def resumos(por_medida: dict | None) -> dict[str, str]:
    """{medida: dict} de UM momento -> {medida: resumo curto}; medida fora do registro (arquivo antigo) é ignorada."""
    return {n: REGISTRO[n].resumo(d) for n, d in (por_medida or {}).items() if n in REGISTRO and d}


def frase_nota(por_momento: dict | None) -> str:
    """Frase(s) da âncora da nota para as medidas presentes ('' sem medidas: o prompt sai igual ao de antes)."""
    nomes = {n for v in (por_momento or {}).values() for n in v if n in REGISTRO}
    return "".join(REGISTRO[n].FRASE_NOTA for n in REGISTRO if n in nomes)


def run(ctx) -> dict:
    import time
    from core import log as clog
    from ... import dimensionamento
    t0 = time.perf_counter()
    dim = dimensionamento.of(ctx.params)
    nomes = list(dim["medidas"])
    pool = ctx.inputs.get("pool") or {}
    por: dict[str, dict] = {}
    falhas = 0
    for c in (pool.get("candidates") or []) if nomes else []:
        r = {}
        for n in nomes:
            try:
                r[n] = REGISTRO[n].medir(ctx.idx, c["moment"], dim)
            except (KeyError, ValueError, TypeError, IndexError):
                falhas += 1                                  # medida que falha = sem medida daquele momento (nunca inventa)
        if r:
            por[c["id"]] = r
    doc = {"schema": SCHEMA, "version": VERSION, "medidas": nomes, "limites": {k: dim[k] for k in dim if k.startswith("loop_")}, "n_momentos": len(por), "por_momento": por}
    if falhas:
        clog.warn(f"medidas: {falhas} medida(s) falharam (momentos sem essa medida)", falhas=falhas)
    clog.step(f"medidas concluídas: {nomes or 'nenhuma'} em {len(por)} momentos")
    clog.metric("phase_duration_s", round(time.perf_counter() - t0, 3), phase="medidas", momentos=len(por))
    return {**doc, "_files": {"medidas.json": doc}}
