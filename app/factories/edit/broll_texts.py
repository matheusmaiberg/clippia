"""Textos de IA do plano de B-roll (`mostrar`/`busca` por ponto): prompt `broll_plan` via `ask` injetado.

A IA nunca vê nem escreve segundos (só palavra/contexto/busca do código). Em LOTES de
`LOTE_PONTOS` pontos (PRD-2 F3/RF5): erro/`BudgetExceeded` degrada SÓ o lote (as linhas ficam
`[sem_ia]` no plano e o clipe não falha); o custo reportado soma os lotes executados.
"""
from __future__ import annotations

import re

LOTE_PONTOS = 8      # teto de pontos por chamada (Q2 do PRD-2: 8/lote com o routing atual)


def _check_plano(pontos_n: int):
    def check(d) -> str | None:
        if not isinstance(d, dict) or not isinstance(d.get("pontos"), list):
            return "campo 'pontos' (lista) ausente"
        ids = [str(x.get("id")) for x in d["pontos"] if isinstance(x, dict)]
        falta = [f"p{k + 1}" for k in range(pontos_n) if f"p{k + 1}" not in ids]
        if falta:
            return f"ids sem resposta: {', '.join(falta[:5])}"
        for x in d["pontos"]:
            if not isinstance(x, dict) or not str(x.get("mostrar", "")).strip() or not str(x.get("busca", "")).strip():
                return f"ponto {x.get('id') if isinstance(x, dict) else x!r}: `mostrar` e `busca` são obrigatórios"
        return None
    return check


def _lote_user(chunk: list[dict]) -> str:
    linhas = [f"- p{k + 1}: palavra «{p['palavra']}» · em volta: {p['contexto']}" + (f" · busca_do_codigo: {p['busca_codigo']}" if p.get("busca_codigo") else "")
              for k, p in enumerate(chunk)]
    return "# Pontos de B-roll do clipe\n" + "\n".join(linhas) + "\n"


def textos_do_plano(ask, pts: list[dict], lote_pontos: int = LOTE_PONTOS) -> tuple[dict[int, dict], str, str | None, int]:
    """Textos por índice global em lotes de `lote_pontos`. -> (textos, modelo, erro, lotes_executados).
    Erro de um lote degrada só aquele lote (índices ausentes ⇒ `[sem_ia]` a jusante); `BudgetExceeded`
    degrada o lote e os restantes sem novas chamadas. O 4º elemento conta os lotes executados (custo)."""
    from core.llm_budget import BudgetExceeded
    lote_pontos = max(1, int(lote_pontos))
    out: dict[int, dict] = {}
    modelo, erros, executados = "", [], 0
    chunks = [pts[i:i + lote_pontos] for i in range(0, len(pts), lote_pontos)]
    for n, chunk in enumerate(chunks):
        executados += 1
        try:
            res = ask("broll_plan", "broll_plan", _lote_user(chunk), _check_plano(len(chunk)), task="broll_plan")
        except BudgetExceeded as e:
            erros.append(f"lote {n + 1}/{len(chunks)} BudgetExceeded: {str(e)[:120]}")
            break                                    # orçamento acabou: os lotes restantes degradam sem gastar
        except Exception as e:
            erros.append(f"lote {n + 1}/{len(chunks)} {type(e).__name__}: {str(e)[:120]}")
            continue
        if not modelo:
            modelo = res.model
        base = n * lote_pontos
        for x in res.data.get("pontos", []):
            m = re.fullmatch(r"p(\d+)", str(x.get("id", "")))
            if m and 1 <= int(m.group(1)) <= len(chunk):
                out[base + int(m.group(1)) - 1] = {"mostrar": " ".join(str(x["mostrar"]).split())[:110], "busca": " ".join(str(x["busca"]).split())[:80]}
    erro = "; ".join(erros)[:400] if erros else None
    return out, modelo, erro, executados
