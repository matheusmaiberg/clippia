"""Gancho por ID: a IA indica `hook_uid` (+ `hook_words` opcional, índices de palavra); o CÓDIGO monta a parte `hook`, recorta a frase literal e
aplica o limite de tempo. Nada de "gancho não literal" (o texto sai das unidades) nem reprovação por 0,1 s quando há como caber.

Ordem de ajuste (a unidade é o menor corte que o motor de edição toca; recorte DENTRO da unidade exigiria contrato novo em `parts`):
  1. a faixa inteira da parte `hook` cabe em HOOK_MAX_S: mantém;
  2. janela menor de unidades consecutivas da parte `hook` que contém o `hook_uid` e cabe: recorta;
  3. `hook_uid` sozinho passa do limite: tenta as opções de gancho da ficha (IDs do episode_map) que caibam: troca;
  4. `hook_uid` entre HOOK_MAX_S e HOOK_MAX_S + HOOK_TOL_S: mantém com AVISO (flags.hook_aviso) para crítico/usuário, não descarta;
  5. senão descarta com motivo `hook_longo`.
"""
from __future__ import annotations

from core.contracts import HOOK_MAX_S, HOOK_TOL_S, part_indices


def _run_dur(idx, a: int, b: int) -> float:
    return idx.units[b].end - idx.units[a].start


def _phrase(idx, a: int, b: int, words) -> str:
    txt = " ".join(idx.units[k].text.strip() for k in range(a, b + 1))
    if a == b and isinstance(words, (list, tuple)) and len(words) == 2 and all(isinstance(x, int) for x in words):
        tok = idx.units[a].text.split()
        i, j = words
        if 0 <= i <= j < len(tok):
            return " ".join(tok[i:j + 1])
    return txt


def fit_hook(idx, raw: dict, alts: list[str] | None = None, hook_max: float = HOOK_MAX_S, tol: float = HOOK_TOL_S) -> tuple[dict | None, dict]:
    """-> (momento cru corrigido | None, info{acao, hook_uid, hook_s, aviso?, motivo?}). Momento sem `parts` passa intacto."""
    parts = raw.get("parts")
    if not parts or not isinstance(parts, list) or not isinstance(parts[0], dict) or parts[0].get("role") != "hook":
        return raw, {"acao": "intacto"}
    try:
        K = part_indices(idx, parts[0])
    except (KeyError, ValueError, TypeError):
        return raw, {"acao": "intacto"}                       # a validação normal reporta os IDs inválidos
    hu = raw.get("hook_uid")
    h = idx.pos.get(hu) if isinstance(hu, str) else None
    if h is None:
        h = K[0] if K else None
    if h is None:
        return raw, {"acao": "intacto"}
    words = raw.get("hook_words")
    chosen, acao, aviso = None, "mantido", None
    if h in K:                                                # 1 e 2: janelas da faixa do gancho que contêm h
        run_lo = h
        while run_lo - 1 in K:
            run_lo -= 1
        run_hi = h
        while run_hi + 1 in K:
            run_hi += 1
        wins = [(a, b) for a in range(run_lo, h + 1) for b in range(h, run_hi + 1) if _run_dur(idx, a, b) <= hook_max]
        if wins:
            chosen = max(wins, key=lambda w: (_run_dur(idx, *w), -(w[1] - w[0])))
            acao = "mantido" if (chosen[0] == K[0] and chosen[1] == K[-1] and len(K) == run_hi - run_lo + 1) else "recortado"
    if chosen is None:                                        # 3: opções de gancho da ficha
        for u in alts or []:
            k = idx.pos.get(u)
            if k is not None and k != h and _run_dur(idx, k, k) <= hook_max:
                chosen, h, acao = (k, k), k, "trocado_por_opcao_da_ficha"
                break
    if chosen is None and _run_dur(idx, h, h) <= hook_max + tol:       # 4: aviso
        chosen, acao = (h, h), "mantido_com_aviso"
        aviso = f"gancho de {_run_dur(idx, h, h):.1f}s (limite {hook_max:g}s; tolerância {tol:g}s)"
    if chosen is None:
        return None, {"acao": "descartado", "motivo": "hook_longo", "hook_uid": idx.units[h].uid, "hook_s": round(_run_dur(idx, h, h), 2)}
    a, b = chosen
    played = set(range(a, b + 1))
    new_parts = [{"role": "hook", "u_start": idx.units[a].uid, "u_end": idx.units[b].uid}]
    for p in parts[1:]:                                       # a unidade do gancho não toca de novo: vira `drop` onde estiver
        try:
            i, j = idx.span(p["u_start"], p["u_end"])
        except (KeyError, ValueError, TypeError):
            return raw, {"acao": "intacto"}
        hit = [idx.units[k].uid for k in played if i <= k <= j]
        q = dict(p)
        if hit:
            q["drop"] = sorted(set(p.get("drop") or []) | set(hit), key=lambda u: idx.pos[u])
            if not part_indices(idx, q):
                return None, {"acao": "descartado", "motivo": "gancho_consome_parte", "hook_uid": idx.units[h].uid}
        new_parts.append(q)
    out = dict(raw)
    out["parts"] = new_parts
    out["hook_uid"] = idx.units[h].uid
    out["hook"] = _phrase(idx, a, b, words)
    info = {"acao": acao, "hook_uid": idx.units[h].uid, "hook_s": round(_run_dur(idx, a, b), 2)}
    if aviso:
        info["aviso"] = aviso
    return out, info
