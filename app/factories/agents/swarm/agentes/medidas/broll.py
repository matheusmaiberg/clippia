"""Medida `broll` (só código, 0 requisição; PRD banda curta RF7): conta, no trecho TOCADO, as âncoras do
léxico de B-roll DA CAMPANHA (`documentos/gatilhos.yaml` -> `lexicos.broll_eventos`/`broll_eventos`, via
`factories.effects.api.carregar_gatilhos` — a mesma fonte que o planner de B-roll usa no render).

SÓ ANOTA: grava `hits`/`ancoras` em medidas.json e ganha coluna no moments.md; NÃO entra no desempate nem
como peso na nota nesta fase. Sem léxico na campanha (arquivo ausente/vazio) a medida é AUSENTE — nunca
se inventa lista global em código. O léxico chega a `medir` pela chave `broll_lexico` do `lim` (o
`_lexico_da_campanha` do `agentes/medidas/__init__.py` resolve uma vez por run)."""
from __future__ import annotations

import re

FRASE_NOTA = ""        # broll NÃO entra na nota como peso (PRD RF7 fase 1): sem frase na âncora.


def _lexico(lim: dict | None) -> list[str]:
    bruto = (lim or {}).get("broll_lexico") or []
    return [str(x).strip() for x in bruto if str(x).strip()]


def medir(idx, momento: dict, lim: dict | None = None) -> dict | None:
    """-> {"hits": int, "ancoras": [str]} | None (None = sem léxico nesta campanha)."""
    lex = _lexico(lim)
    if not lex:
        return None
    from core.contracts import part_indices
    partes = momento.get("parts") or [{"role": "clip", "u_start": momento["u_start"], "u_end": momento["u_end"]}]
    texto = " ".join(idx.units[k].text for p in partes for k in part_indices(idx, p)).lower()
    ancoras = sorted({a for a in lex if re.search(r"\b" + re.escape(a.lower()) + r"\b", texto)})
    return {"hits": len(ancoras), "ancoras": ancoras}


def resumo(d: dict) -> str:
    """`2 âncoras (16oz gloves, knocked me out)` — formato curto p/ a coluna do moments.md."""
    n = int(d.get("hits") or 0)
    lista = ", ".join(d.get("ancoras") or [])
    return f"{n} âncoras ({lista})" if n else "0 âncoras"
