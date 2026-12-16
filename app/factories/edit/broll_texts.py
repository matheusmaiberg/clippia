"""Textos de IA do plano de B-roll (`mostrar`/`busca` por ponto): prompt `broll_plan` via `ask` injetado.

A IA nunca vê nem escreve segundos (só palavra/contexto/busca do código). Na F1 é 1 chamada
por clipe (comportamento idêntico ao antigo `broll_plan.textos_do_plano`); os lotes com
degradação por lote são a F3 deste módulo.
"""
from __future__ import annotations

import re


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


def textos_do_plano(ask, pts: list[dict]) -> tuple[dict[int, dict], str, str | None]:
    """1 chamada `broll_plan` por clipe: o que mostrar + busca de cada ponto. -> (textos por índice, modelo, erro)."""
    from core.llm_budget import BudgetExceeded
    linhas = [f"- p{k + 1}: palavra «{p['palavra']}» · em volta: {p['contexto']}" + (f" · busca_do_codigo: {p['busca_codigo']}" if p.get("busca_codigo") else "")
              for k, p in enumerate(pts)]
    user = "# Pontos de B-roll do clipe\n" + "\n".join(linhas) + "\n"
    try:
        res = ask("broll_plan", "broll_plan", user, _check_plano(len(pts)), task="broll_plan")
    except BudgetExceeded:
        raise
    except Exception as e:
        return {}, "", f"{type(e).__name__}: {str(e)[:200]}"
    out: dict[int, dict] = {}
    for x in res.data.get("pontos", []):
        m = re.fullmatch(r"p(\d+)", str(x.get("id", "")))
        if m and 1 <= int(m.group(1)) <= len(pts):
            out[int(m.group(1)) - 1] = {"mostrar": " ".join(str(x["mostrar"]).split())[:110], "busca": " ".join(str(x["busca"]).split())[:80]}
    return out, res.model, None
