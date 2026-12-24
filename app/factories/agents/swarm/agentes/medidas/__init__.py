"""Biblioteca de medidas do swarm (só código, 0 requisição), chamada pela nota — sem fase própria no grafo: roda as medidas listadas em `dimensionamento.medidas` (padrão `["loop"]`) sobre os momentos do pool; a nota grava o `medidas.json` a partir dela (por id de momento). O moments.md ganha uma coluna por medida e o `loop.score` entra no desempate da ordenação (nunca altera a nota); desde a emenda RF7 as medidas NÃO entram no prompt do critic (prompt cego — ancoragem provada no caso controlado m540).
Com `medidas: []`/`nenhuma`, nada é computado nem gravado e nota e moments.md saem byte a byte como antes. Medida nova = um módulo com `medir(idx, momento, lim)`, `resumo(dict)`, `FRASE_NOTA` + uma linha em REGISTRO."""
from __future__ import annotations

from . import broll, loop

VERSION = "1"
PROMPTS: list[str] = []
SCHEMA = "medidas/1"
REGISTRO = {"loop": loop, "broll": broll}          # o default de `medidas` continua ["loop"] (dimensionamento); broll é opt-in por run


def resumos(por_medida: dict | None) -> dict[str, str]:
    """{medida: dict} de UM momento -> {medida: resumo curto}; medida fora do registro (arquivo antigo) é ignorada."""
    return {n: REGISTRO[n].resumo(d) for n, d in (por_medida or {}).items() if n in REGISTRO and d}


def frase_nota(por_momento: dict | None) -> str:
    """Frase(s) da âncora da nota para as medidas presentes ('' sem medidas: o prompt sai igual ao de antes)."""
    nomes = {n for v in (por_momento or {}).values() for n in v if n in REGISTRO}
    return "".join(REGISTRO[n].FRASE_NOTA for n in REGISTRO if n in nomes)


def _lexico_da_campanha(ctx) -> list[str]:
    """Léxico de B-roll da campanha (`documentos/gatilhos.yaml` via `carregar_gatilhos` — a mesma fonte do
    planner no render). Sem arquivo/leitura falha = [] (medida broll ausente; nunca inventar lista global)."""
    try:
        from factories.effects.api import carregar_gatilhos
        g = carregar_gatilhos(ctx.c.documento("gatilhos.yaml"))
    except Exception:
        return []
    return [str(x) for x in (getattr(g, "broll_eventos", None) or [])] if g is not None else []


def run(ctx) -> dict:
    import time
    from core import log as clog
    from ... import dimensionamento
    t0 = time.perf_counter()
    dim = dimensionamento.of(ctx.params)
    nomes = list(dim["medidas"])
    pool = ctx.inputs.get("pool") or {}
    lim = dict(dim)                                          # medidas recebem o dimensionamento como `lim`
    if "broll" in nomes:
        lim["broll_lexico"] = _lexico_da_campanha(ctx)       # RF7: léxico resolvido 1x por run; vazio = broll ausente
    por: dict[str, dict] = {}
    falhas = 0
    for c in (pool.get("candidates") or []) if nomes else []:
        r = {}
        for n in nomes:
            try:
                med = REGISTRO[n].medir(ctx.idx, c["moment"], lim)
            except (KeyError, ValueError, TypeError, IndexError):
                falhas += 1                                  # medida que falha = sem medida daquele momento (nunca inventa)
                med = None
            if med is not None:                              # broll sem léxico volta None e NÃO grava (ausente != 0 hits)
                r[n] = med
        if r:
            por[c["id"]] = r
    doc = {"schema": SCHEMA, "version": VERSION, "medidas": nomes, "limites": {k: dim[k] for k in dim if k.startswith("loop_")}, "n_momentos": len(por), "por_momento": por}
    if falhas:
        clog.warn(f"medidas: {falhas} medida(s) falharam (momentos sem essa medida)", falhas=falhas)
    clog.step(f"medidas concluídas: {nomes or 'nenhuma'} em {len(por)} momentos")
    clog.metric("phase_duration_s", round(time.perf_counter() - t0, 3), phase="nota", momentos=len(por))
    return {**doc, "_files": {"medidas.json": doc}}
