"""Planejador único de B-roll (PRD-2, RF1/RF2): UMA semântica para o plano `broll.md` e para a
sugestão do pré-voo. Puro sobre os primitivos de `broll_slots` (`params/fit/zones/candidates/
played_words`): não importa `Timeline` nem `people` — recebe a linha do tempo já montada de quem
chama (`people.tok` chega só transitivamente, via `broll_slots`).

Matriz §7.2 (decisão por eixo):
- algoritmo = o antigo A (`pontos`): gancho sequencial na cadência da receita (`cada_s`);
- âncora fraca = A: palavra mais longa da janela + aviso (nunca sentinela que para tudo);
- gancho = A: `phases[hook]` (cold open) soma à zona proibida, com o clamp da cadência;
- espaçamento = A: fim→início >= `spacing_s`;
- `existing` (B-roll já no spec) = B: conta na cobertura e bloqueia janela sobreposta;
- `density_cap_s`/`repeat_penalty` = B como teto duro / penalidade de repetição no score.
"""
from __future__ import annotations

import math

_FUNC = frozenset("""about above after again also always another because been before being both can could does doing done down each even ever every from
gonna gotta have here into just keep kind know like made make many maybe more most much must never only other over really right said same
should since some still such take than that their them then there these they thing things think this those through today very want well were
what when where which while will with would yeah your you're don't it's that's i'm i've""".split())


def _txt(w: dict) -> str:
    return str(w.get("w", "")).strip(" ,.?!;:\"'()[]")


def _pontuar(pw: list[dict], i: int) -> float:
    """Quão concreta/filmável é a palavra `i` (0 = não serve de âncora)."""
    k, txt = pw[i].get("k", ""), _txt(pw[i])
    if len(k) < 4 or k in _FUNC or not txt:
        return 0.0
    s = 1.0 + min(len(k), 10) / 10.0
    inicio_frase = i == 0 or str(pw[i - 1].get("w", "")).rstrip().endswith((".", "?", "!"))
    if txt[:1].isupper() and not inicio_frase:
        s += 2.0
    if any(ch.isdigit() for ch in txt):
        s += 1.0
    return s


def _existentes(spec: dict | None, existing) -> list[tuple[float, float]]:
    if existing is not None:
        return [(float(a), float(b)) for a, b in existing if float(b) > float(a)]
    return [(float(b["start"]), float(b["end"])) for b in (spec or {}).get("broll") or []
            if b.get("start") is not None and b.get("end") is not None and float(b["end"]) > float(b["start"])]


def planejar(words: list[dict], tl, recipe: dict | None, spec: dict | None = None, registry: dict | None = None,
             lex: dict | None = None, gatilhos=None, sufixo: str = "", convidado: str = "", existing=None) -> dict:
    """Pontos de B-roll em tempo FINAL na cadência da receita (matriz §7.2). Determinístico, sem IA/rede.
    -> {"pontos": [{inicio, fim, palavra, t, t_palavra, contexto, busca_codigo, consulta, tipo}],
        "avisos": [...], "gancho_s": float, "zonas": [(a, b)], "existentes": [(a, b)]}"""
    from . import broll_slots as BS
    if gatilhos is not None:
        lex = BS.lex_do_gatilhos(gatilhos)
    p, lex = BS.params(recipe), lex or BS.load_lexico()
    cada, folga = float(p["gap_max_s"]), 0.05
    dur = tl.final_dur
    gancho = BS.hook_guard_end(recipe)  # guarda só hook de abertura; headline persistente (9999/persist) => 0
    for ph in (spec or {}).get("phases") or []:                      # o gancho do momento (cold open) também é zona proibida
        if ph.get("role") == "hook":
            gancho = max(gancho, float(ph.get("end", 0.0)))
    avisos: list[str] = []
    teto_gancho = cada - p["min_s"] - 0.1                            # gancho maior que isso impede cumprir a cadência: o pré-voo acusará a lacuna
    if gancho > teto_gancho:
        avisos.append(f"gancho até {gancho:.1f}s deixa o 1º B-roll depois de {cada:g}s: a lacuna inicial é inevitável")
        gancho = teto_gancho
    zs = BS.zones(tl, dur, p, gancho)
    pw = BS.played_words(words, tl)
    cands_reg = {round(c["t"], 2): c for c in BS.candidates(pw, registry or {}, zs, dur, p, lex, sufixo=sufixo, convidado=convidado)}
    cand = []
    for i, w in enumerate(pw):
        base = _pontuar(pw, i)
        reg = cands_reg.get(round(w["t"], 2))
        janela = BS.fit(w["t"], zs, dur, p)
        if janela is None or not w.get("k"):
            continue
        cand.append({"t": w["t"], "janela": janela, "score": base + (reg["score"] if reg else 0.0), "i": i, "reg": reg, "fraca": base <= 0 and reg is None})
    fixed = sorted(_existentes(spec, existing))

    def sobrepoe(j) -> bool:                                         # `existing` conta na cobertura: nunca planejar por cima
        return any(j[0] < e1 and s1 < j[1] for s1, e1 in fixed)

    cap = max(1, math.floor(dur / p["density_cap_s"])) if p.get("density_cap_s") else None   # B como teto DURO
    chosen: list[dict] = []
    usadas: set = set()
    fim_cob = 0.0                                                    # fim da última cobertura (escolhido ou existente)
    pendentes = list(fixed)
    teto_avisado = False
    for _ in range(400):
        absorver = [sp for sp in pendentes if sp[0] < fim_cob + cada]     # existentes dentro do horizonte viram cobertura
        if absorver:
            fim_cob = max(fim_cob, max(e for _, e in absorver))
            pendentes = [sp for sp in pendentes if sp not in absorver]
            continue
        if dur - fim_cob <= cada - folga:
            break
        if cap is not None and len(fixed) + len(chosen) >= cap:
            if not teto_avisado:
                avisos.append(f"density_cap_s: teto duro de {cap} B-rolls ({len(fixed)} existentes + {len(chosen)} novos); a lacuna restante fica para o pré-voo acusar")
                teto_avisado = True
            break
        lo = (fim_cob + p["spacing_s"]) if (chosen or fim_cob > 0) else 0.0
        hi = fim_cob + cada - folga
        pool = [c for c in cand if lo - 1e-6 <= c["janela"][0] <= hi and not sobrepoe(c["janela"])]
        fortes = [c for c in pool if not c["fraca"]]
        if fortes:
            pool = fortes
        elif pool:                                                   # nenhuma palavra concreta na janela: a mais longa serve de âncora (o usuário troca a busca)
            avisos.append(f"âncora fraca em {max(pool, key=lambda c: len(pw[c['i']]['k']))['t']:.1f}s (sem palavra concreta entre {lo:.1f}s e {hi:.1f}s)")
            pool = [max(pool, key=lambda c: (len(pw[c["i"]]["k"]), -c["janela"][0]))]

        def score_aj(c):
            reg = c.get("reg") or {}
            return c["score"] - (p["repeat_penalty"] if reg.get("key") in usadas else 0.0)

        if not pool:
            avisos.append(f"sem palavra concreta viável entre {fim_cob:.1f}s e {hi:.1f}s: lacuna de B-roll (o pré-voo acusa)")
            fim_cob = hi
            continue
        pick = max(pool, key=lambda c: (round(score_aj(c), 3), -c["janela"][0]))
        chosen.append(pick)
        if (pick.get("reg") or {}).get("key"):
            usadas.add(pick["reg"]["key"])
        fim_cob = pick["janela"][1]
    out = []
    for c in chosen:
        i = c["i"]
        ctx_words = " ".join(_txt(x) for x in pw[max(0, i - 7):i + 8])
        consulta = (c["reg"] or {}).get("consulta", "")
        out.append({"inicio": round(c["janela"][0], 2), "fim": round(c["janela"][1], 2), "palavra": _txt(pw[i]), "t": round(c["t"], 2),
                    "t_palavra": round(c["t"], 2), "contexto": ctx_words,
                    "busca_codigo": consulta, "consulta": consulta, "tipo": (c["reg"] or {}).get("tipo", "palavra")})
    return {"pontos": out, "avisos": avisos, "gancho_s": round(gancho, 2),  # fim da guarda de abertura (não headline persistente)
            "zonas": [(round(a, 2), round(b, 2)) for a, b in zs], "existentes": fixed}


def formatar_sugestoes(res: dict, limit: int = 6) -> str:
    """Texto curto das sugestões para a mensagem do pré-voo (substitui o antigo `broll_slots.format_slots`)."""
    linhas = [f"{pt['inicio']:.2f}-{pt['fim']:.2f}s «{pt['palavra']}» ({pt.get('tipo', 'palavra')}) busca: \"{pt.get('consulta') or pt.get('busca_codigo', '')}\""
              for pt in res["pontos"][:limit]]
    return "; ".join(linhas) or "nenhum slot achado: escolha uma palavra concreta e um silêncio >= 0,25 s fora do gancho e das emendas"
