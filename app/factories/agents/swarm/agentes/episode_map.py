"""Agente episode_map v5, em DOIS estágios (rev. 6 do PRD swarm-simplificacao): a chamada única (mapa + 14-20 fichas, saída 6-9k tokens) estourava o read timeout.
Estágio 1 "mapa" (capacidade `episode_map`, prompt `episode_map_v4`): 1 chamada com o episódio inteiro, saída curta (chapters, people, brands, tone).
Estágio 2 "fichas" (capacidade `episode_fichas`, prompt `fichas` v3 — `prompt_store.load` pega a maior versão): 1 chamada por JANELA de capítulos (~4-6 min, 30 s de sobreposição), em paralelo (3), 2 a 4 fichas cada.
Fusão por código: junta, remove sobreposição >= 50 % entre janelas, reordena e renumera `sNN`. Janela sem resposta = sem fichas dali (status `parcial`, `fichas_sem_ia[]`; o pool por código cobre);
falha total do estágio 1 = erro claro. Orçamento conferido ANTES da rede (estimado antes do mapa; exato antes das fichas). Saída `episode_map/3` (consumidores do `brief` não mudam):
chapters, people, brands, tone, candidates (SEMPRE); `stories` só com `with_stories`. O código CONFERE tudo sem LLM: IDs existentes/dentro da faixa; nome de cada pessoa na unidade `first_uid`;
`narrator` x câmera ativa (`speakers.py`); ganchos faltantes preenchidos pelo código. O mapa é o contexto FIXO das tarefas seguintes (`brief`).
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

from core.contracts import HOOK_MAX_S, STORY_MAX_S
from core.llm_budget import BudgetExceeded

from .. import dimensionamento
from . import evidence, retention, speakers
from .common import RISK_CODES, Ctx, uid_ok

VERSION = "5"
PROMPTS = ["episode_map", "fichas", "dur_rule"]
STORY_CAP_S = STORY_MAX_S - 10.0       # ficha acima disto é cortada pelo código (o finder copiava a faixa da ficha e estourava a regra de 120 s entre as pontas)
STORY_TAIL = 2                         # unidades depois do payoff que a ficha cortada ainda leva
OVERLAP_MIN = 0.5                      # fração das unidades (da menor) em comum para duas fichas de janelas diferentes serem a mesma
MONTAGEM_ROLES = ("setup", "tension", "payoff")   # corpo da montagem proposta pela IA (hook fica fora: cold-open continua intercambiável)


def blocked_ranges(ctx: Ctx) -> list[tuple[float, float]]:
    return evidence.exclude_ranges(ctx.c)


def units_text(ctx: Ctx) -> str:
    """Episódio anotado SEM o trecho antes do t_min da campanha e sem as faixas de exclusoes.json (viram uma linha `[faixa excluída]`)."""
    return evidence.annotated_units(ctx.c, ctx.idx, ctx.params.get("t_min", 0.0), blocked_ranges(ctx), ctx.episode)


def cap_story(idx, a: str, b: str, payoff: str | None, cap: float = STORY_CAP_S) -> tuple[str, str, dict | None]:
    """Ficha acima de `cap` s: corta em volta do `payoff_uid` (fim = payoff + STORY_TAIL unidades; início = o primeiro que cabe) ou, sem payoff, os primeiros `cap` s.
    -> (u_start, u_end, info|None). Código puro."""
    i, j = idx.span(a, b)
    dur = lambda x, y: idx.units[y].end - idx.units[x].start               # noqa: E731
    if dur(i, j) <= cap:
        return a, b, None
    if payoff and i <= idx.pos[payoff] <= j:
        e = idx.pos[payoff]
        while e < j and e - idx.pos[payoff] < STORY_TAIL and dur(i, e + 1) <= cap + 15:
            e += 1
        s0 = i
        while s0 < e and dur(s0, e) > cap:
            s0 += 1
        how = "em_volta_do_payoff"
    else:
        s0, e = i, i
        while e < j and dur(i, e + 1) <= cap:
            e += 1
        how = "primeiros_segundos"
    return idx.units[s0].uid, idx.units[e].uid, {"modo": how, "de": [a, b], "dur_antes": round(dur(i, j), 1), "dur_depois": round(dur(s0, e), 1)}


def trim_blocked(idx, a: str, b: str, t_min: float, excl) -> tuple[str, str, dict | None]:
    """Ficha que cruza região bloqueada (antes do t_min / faixa excluída): fica com a MAIOR sequência de unidades livres. Vazia = (a, a, {'vazia': True})."""
    i, j = idx.span(a, b)
    runs, cur = [], []
    for k in range(i, j + 1):
        if evidence.blocked(idx.units[k], t_min, excl):
            if cur:
                runs.append(cur)
            cur = []
        else:
            cur.append(k)
    if cur:
        runs.append(cur)
    if len(runs) == 1 and runs[0][0] == i and runs[0][-1] == j:
        return a, b, None
    if not runs:
        return a, a, {"vazia": True}
    best = max(runs, key=lambda r: idx.units[r[-1]].end - idx.units[r[0]].start)
    return idx.units[best[0]].uid, idx.units[best[-1]].uid, {"modo": "regiao_bloqueada", "de": [a, b]}


def _span_ok(idx, a, b) -> bool:
    return uid_ok(idx, a) and uid_ok(idx, b) and idx.pos[a] <= idx.pos[b]


def _inside(idx, u, a, b) -> bool:
    return uid_ok(idx, u) and idx.pos[a] <= idx.pos[u] <= idx.pos[b]


def _validar_montagem(idx, montagem, a: str, b: str, pay: str | None, motivos: dict | None = None) -> tuple[list[dict] | None, int]:
    """Valida a `montagem` da ficha item a item (padrão dos ganchos) com REPARO LOCAL seguro: range com role
    inválido, ID inexistente/fora do span aparado [a, b] ou invertido é descartado e contado, sem derrubar a ficha.
    Ranges são ordenados por posição; sobreposição e papel regressivo (setup->tension->payoff só avança) descartam
    só o range ofensor. Payoff: range que contém o `payoff_uid` começando antes é aparado para começar nele (cauda
    > STORY_TAIL+1 é truncada no teto, payoff_uid..+STORY_TAIL); payoff ausente/deslocado/duplicado é substituído por
    UM payoff derivado do `payoff_uid` válido dentro do span (payoff_uid..min(+STORY_TAIL, fim do span)), removendo
    extras e qualquer range que sobreponha o derivado — payoff_uid nunca é inventado. Sem payoff_uid válido, None.
    Só vale como montagem a estrutura final sã: ordenada, sem sobreposição, papéis não decrescentes e exatamente um
    payoff no fim, começando no `payoff_uid` com no máximo STORY_TAIL+1 unidades; senão None (a ficha segue —RF2/RF3).
    Telemetria: `motivos` (dict opcional, mesclado) conta por ocorrência payoff_start_divergente, payoff_nao_ultimo,
    payoff_duplicado, papel_regressivo, overlap, fora_span, payoff_largo, range_invalido e payoff_ausente.
    -> (ranges normalizados | None, invalidos = itens descartados + itens reparados). Campo ausente = (None, 0)."""
    cont: dict[str, int] = {}

    def mark(code: str, n: int = 1) -> None:
        cont[code] = cont.get(code, 0) + n

    def done(out, inv: int):
        if isinstance(motivos, dict):
            for k, v in cont.items():
                motivos[k] = motivos.get(k, 0) + v
        return out, inv

    if montagem is None:
        return done(None, 0)
    if not isinstance(montagem, list) or not montagem:
        mark("range_invalido")
        return done(None, 1)
    if a not in idx.pos or b not in idx.pos or idx.pos[a] > idx.pos[b]:
        mark("range_invalido")
        return done(None, 1)
    a_k, b_k = idx.pos[a], idx.pos[b]
    pay_k = idx.pos[pay] if isinstance(pay, str) and pay in idx.pos and a_k <= idx.pos[pay] <= b_k else None
    rank = {role: n for n, role in enumerate(MONTAGEM_ROLES)}
    parsed, invalidos = [], 0
    for r in montagem:
        if not isinstance(r, dict) or r.get("role") not in rank:
            mark("range_invalido")
            invalidos += 1
            continue
        us, ue = r.get("u_start"), r.get("u_end")
        if us not in idx.pos or ue not in idx.pos or not (a_k <= idx.pos[us] <= b_k and a_k <= idx.pos[ue] <= b_k):
            mark("fora_span")
            invalidos += 1
            continue
        if idx.pos[us] > idx.pos[ue]:
            mark("range_invalido")
            invalidos += 1
            continue
        parsed.append({"role": r["role"], "u_start": us, "u_end": ue, "_s": idx.pos[us], "_e": idx.pos[ue]})
    if not parsed:
        return done(None, invalidos or 1)
    parsed.sort(key=lambda r: (r["_s"], r["_e"], rank[r["role"]]))
    nao_ultimos = sum(1 for r in parsed[:-1] if r["role"] == "payoff")
    if nao_ultimos:
        mark("payoff_nao_ultimo", nao_ultimos)
    kept: list[dict] = []
    prev_end, prev_rank = -1, -1
    for r in parsed:
        if r["_s"] <= prev_end:
            mark("overlap")
            invalidos += 1
            continue
        if rank[r["role"]] < prev_rank:
            mark("papel_regressivo")
            invalidos += 1
            continue
        kept.append(r)
        prev_end, prev_rank = r["_e"], rank[r["role"]]
    if pay_k is None:                                   # sem payoff_uid válido: nunca inventar um
        payoffs = [r for r in kept if r["role"] == "payoff"]
        if payoffs:
            mark("payoff_start_divergente", len(payoffs))
            invalidos += len(payoffs)
        else:
            mark("payoff_ausente")
        return done(None, invalidos or 1)
    payoff_ranges = [r for r in kept if r["role"] == "payoff"]
    chosen: dict | None = None
    if payoff_ranges:
        if len(payoff_ranges) > 1:
            mark("payoff_duplicado", len(payoff_ranges) - 1)
        perfeitos = [r for r in payoff_ranges if r["_s"] == pay_k and r["_e"] - r["_s"] + 1 <= STORY_TAIL + 1]
        contidos = [r for r in payoff_ranges if r["_s"] <= pay_k <= r["_e"]]
        src = perfeitos[0] if perfeitos else (contidos[0] if contidos else None)
        if src is not None:
            invalidos += len(payoff_ranges) - 1        # extras duplicados descartados
            chosen = dict(src)
            reparado = False
            if chosen["_s"] < pay_k:                    # começa antes mas contém: apara a cabeça
                mark("payoff_start_divergente")
                chosen.update(_s=pay_k, u_start=idx.units[pay_k].uid)
                reparado = True
            if chosen["_e"] - chosen["_s"] + 1 > STORY_TAIL + 1:   # cauda larga: trunca no teto
                mark("payoff_largo")
                chosen.update(_e=min(pay_k + STORY_TAIL, b_k))
                chosen["u_end"] = idx.units[chosen["_e"]].uid
                reparado = True
            if reparado:
                invalidos += 1
            kept = [chosen if r is src else r for r in kept if r is src or r["role"] != "payoff"]
        else:                                           # deslocado (não contém o payoff_uid): sai, deriva abaixo
            mark("payoff_start_divergente", len(payoff_ranges))
            invalidos += len(payoff_ranges)
            kept = [r for r in kept if r["role"] != "payoff"]
    if chosen is None:                                  # deriva UM payoff final do payoff_uid válido
        if not payoff_ranges:
            mark("payoff_ausente")
            invalidos += 1
        der_e = min(pay_k + STORY_TAIL, b_k)
        chosen = {"role": "payoff", "u_start": idx.units[pay_k].uid, "u_end": idx.units[der_e].uid, "_s": pay_k, "_e": der_e}
        antes: list[dict] = []
        for r in kept:
            if r["_e"] < pay_k:
                antes.append(r)
            elif r["_s"] <= der_e:
                mark("overlap")
                invalidos += 1
            else:
                mark("papel_regressivo")
                invalidos += 1
        kept = antes + [chosen]
    pos_chosen = next((n for n, r in enumerate(kept) if r is chosen), None)
    if pos_chosen is None or pos_chosen != len(kept) - 1:   # payoff tem de ser o último
        if pos_chosen is not None:
            mark("papel_regressivo", len(kept) - 1 - pos_chosen)
            invalidos += len(kept) - 1 - pos_chosen
            kept = kept[:pos_chosen + 1]
        else:
            return done(None, invalidos or 1)
    out = [{"role": r["role"], "u_start": r["u_start"], "u_end": r["u_end"]} for r in kept]
    sanidade = True
    payoffs = [(r["_s"], r["_e"]) for r in kept if r["role"] == "payoff"]
    prev_end, prev_rank = -1, -1
    for r in kept:
        if r["_s"] <= prev_end or rank[r["role"]] < prev_rank or not (a_k <= r["_s"] <= r["_e"] <= b_k):
            sanidade = False
            break
        prev_end, prev_rank = r["_e"], rank[r["role"]]
    if (not sanidade or len(payoffs) != 1 or kept[-1]["role"] != "payoff" or payoffs[0][0] != pay_k
            or payoffs[0][1] - payoffs[0][0] + 1 > STORY_TAIL + 1):
        return done(None, invalidos or 1)
    return done(out, invalidos)


def _validar_nao_cortar(idx, nao_cortar, montagem: list[dict] | None, a: str | None = None, b: str | None = None,
                        motivos: dict | None = None) -> tuple[list[str], int]:
    """`nao_cortar` item a item: só uids existentes, sem repetição, no máximo 5. Conjunto permitido = ranges da
    montagem validada; SEM montagem válida, cai para o span aparado [a, b] quando informado (run: u_start/u_end da
    ficha) — uids dentro do span sobrevivem em vez de sumirem em cascata. Sem montagem e sem span (chamada legada):
    uid existente é descartado por cascata. Telemetria em `motivos`: nao_cortar_cascata (sem montagem/span),
    nao_cortar_fora (existe, fora do conjunto permitido), nao_cortar_invalido (inexistente/repetido/excedente/não-lista).
    -> (uids válidos, descartados). Campo ausente = ([], 0)."""
    cont: dict[str, int] = {}

    def mark(code: str, n: int = 1) -> None:
        cont[code] = cont.get(code, 0) + n

    def done(out, inv: int):
        if isinstance(motivos, dict):
            for k, v in cont.items():
                motivos[k] = motivos.get(k, 0) + v
        return out, inv

    if nao_cortar is None:
        return done([], 0)
    if not isinstance(nao_cortar, list):
        mark("nao_cortar_invalido")
        return done([], 1)
    dentro: set[int] | None = None
    if montagem:
        dentro = set()
        for r in montagem:
            if isinstance(r, dict) and r.get("u_start") in idx.pos and r.get("u_end") in idx.pos:
                dentro.update(range(idx.pos[r["u_start"]], idx.pos[r["u_end"]] + 1))
    elif a in idx.pos and b in idx.pos and idx.pos[a] <= idx.pos[b]:
        dentro = set(range(idx.pos[a], idx.pos[b] + 1))          # fallback: span aparado da ficha
    out, invalidos = [], 0
    for u in nao_cortar:
        if not uid_ok(idx, u) or u in out:
            mark("nao_cortar_invalido")
            invalidos += 1
        elif dentro is None:
            mark("nao_cortar_cascata")
            invalidos += 1
        elif idx.pos[u] not in dentro:
            mark("nao_cortar_fora")
            invalidos += 1
        else:
            out.append(u)
    if len(out) > 5:
        mark("nao_cortar_invalido", len(out) - 5)
        invalidos += len(out) - 5
        out = out[:5]
    return done(out, invalidos)


def check(idx):
    """Estágio 1: só o mapa (capítulos com IDs válidos)."""
    def validate(d) -> str | None:
        if not isinstance(d, dict) or not isinstance(d.get("chapters"), list) or not d["chapters"]:
            return "campo 'chapters' (lista não vazia) ausente"
        for ch in d["chapters"]:
            if not isinstance(ch, dict) or not _span_ok(idx, ch.get("u_start"), ch.get("u_end")):
                return f"capítulo com u_start/u_end inexistente ou fora de ordem: {str(ch)[:100]}"
        return None
    return validate


def check_fichas(d) -> str | None:
    """Estágio 2: lista `stories` (pode ser vazia: janela de patrocínio); a conferência de cada ficha é do código."""
    if not isinstance(d, dict) or not isinstance(d.get("stories"), list):
        return "campo 'stories' (lista de fichas) ausente"
    return None


# ------------------------------------------------------------------------------------------------ janelas do estágio 2
def plan_windows(chs: list[dict], total_s: float | None = None, dim: dict | None = None) -> list[dict]:
    """Capítulos em segundos -> janelas CONTÍGUAS [a, b] de `janela_min_s` a `janela_max_s` (dimensionamento; capítulos curtos agrupados; capítulo maior que o máximo é partido em partes iguais).
    Cada janela: {a, b, titulos}. Código puro."""
    dim = dim or dimensionamento.resolve()
    WIN_MIN_S, WIN_MAX_S = float(dim["janela_min_s"]), float(dim["janela_max_s"])
    chs = sorted((c for c in chs if c["end"] > c["start"]), key=lambda c: c["start"])
    pieces: list[dict] = []
    for ch in chs:
        n = max(1, -(-int(ch["end"] - ch["start"] + 0.999) // int(WIN_MAX_S)))
        step = (ch["end"] - ch["start"]) / n
        for k in range(n):
            pieces.append({"a": ch["start"] + k * step, "b": ch["start"] + (k + 1) * step, "titulos": [ch.get("title") or ""]})
    wins: list[dict] = []
    cur: dict | None = None
    for p in pieces:
        if cur is not None and p["b"] - cur["a"] > WIN_MAX_S:
            wins.append(cur)
            cur = None
        if cur is None:
            cur = dict(p, titulos=list(p["titulos"]))
        else:
            cur["b"] = p["b"]
            cur["titulos"] += p["titulos"]
        if cur["b"] - cur["a"] >= WIN_MIN_S:
            wins.append(cur)
            cur = None
    if cur is not None:
        if wins and cur["b"] - cur["a"] < WIN_MIN_S / 2 and cur["b"] - wins[-1]["a"] <= WIN_MAX_S * 1.25:
            wins[-1]["b"] = cur["b"]
            wins[-1]["titulos"] += cur["titulos"]
        else:
            wins.append(cur)
    for k in range(len(wins) - 1):                      # contíguas: nenhum trecho do episódio fica sem janela
        wins[k]["b"] = wins[k + 1]["a"]
    if wins:
        wins[0]["a"] = 0.0
        if total_s:
            wins[-1]["b"] = max(wins[-1]["b"], float(total_s))
    return wins


def _chapters_seconds(idx, chapters: list[dict]) -> list[dict]:
    from core import chapters as chmod
    return chmod._norm([{"title": ch.get("title"), "start": idx.units[idx.pos[ch["u_start"]]].start, "end": idx.units[idx.pos[ch["u_end"]]].end} for ch in chapters])


def map_vars(dim: dict) -> dict:
    """Placeholders do prompt do mapa (nada de número fixo no texto)."""
    return {"N_CAP_MIN": dim["capitulos_min"], "N_CAP_MAX": dim["capitulos_max"]}


def fichas_vars(dim: dict, a: float, b: float) -> dict:
    """Placeholders do prompt de fichas."""
    fmin, fmax = dimensionamento.fichas_faixa(dim)
    return {"N_FICHAS_MIN": fmin, "N_FICHAS_MAX": fmax, "SOBREPOSICAO": dim["sobreposicao_s"], "WINDOW_START": f"{a:.0f}", "WINDOW_END": f"{b:.0f}"}


def mapa_user(ctx: Ctx) -> str:
    return f"# Entrada: {len(ctx.idx)} unidades\n\n{evidence.LEGENDA}\n\n" + units_text(ctx) + "\n"


def _hint_chapters(ctx: Ctx) -> list[dict]:
    """Capítulos sem LLM (YouTube -> mapa antigo -> 120 s): só para ESTIMAR o orçamento antes do estágio 1."""
    try:
        from core import chapters
        return chapters.load(ctx.c, ctx.episode)
    except Exception:
        return []


def _check_budget(ctx: Ctx, n: int, quem: str) -> None:
    budget = getattr(getattr(ctx, "client", None), "budget", None)
    if budget is None or not n or not hasattr(budget, "restantes"):
        return
    restam = budget.restantes()
    if n > restam:
        raise SystemExit(f"orçamento insuficiente para o episode_map ({quem}): previstas {n} requisições, restam {restam}; use --session-limit")


def _overlap(idx, x: dict, y: dict) -> float:
    i1, j1 = idx.pos[x["u_start"]], idx.pos[x["u_end"]]
    i2, j2 = idx.pos[y["u_start"]], idx.pos[y["u_end"]]
    com = min(j1, j2) - max(i1, i2) + 1
    return max(0, com) / max(min(j1 - i1, j2 - i2) + 1, 1)


def merge_fichas(idx, raw: list[tuple[int, dict]]) -> tuple[list[dict], int]:
    """Fichas (janela, ficha) -> lista ordenada por posição, sem sobreposição >= 50 % entre janelas diferentes (fica a maior).
    Ficha sem faixa válida segue no fim (o laço do `run` a descarta e conta). -> (fichas, removidas_por_borda)."""
    def valida(f):
        return isinstance(f, dict) and _span_ok(idx, f.get("u_start"), f.get("u_end"))
    ok = [(w, f) for w, f in raw if valida(f)]
    bad = [f for w, f in raw if not valida(f)]
    ok.sort(key=lambda x: (idx.pos[x[1]["u_start"]], idx.pos[x[1]["u_end"]]))
    kept: list[tuple[int, dict]] = []
    removidas = 0
    for w, f in ok:
        for k, (w2, g) in enumerate(kept):
            if w2 != w and _overlap(idx, f, g) >= OVERLAP_MIN:
                if (idx.pos[f["u_end"]] - idx.pos[f["u_start"]]) > (idx.pos[g["u_end"]] - idx.pos[g["u_start"]]):
                    kept[k] = (w, f)
                removidas += 1
                break
        else:
            kept.append((w, f))
    kept.sort(key=lambda x: (idx.pos[x[1]["u_start"]], idx.pos[x[1]["u_end"]]))
    return [f for _, f in kept] + bad, removidas


def _window_user(mp: dict, k: int, n: int, w: dict, lo: float, hi: float, texto: str) -> str:
    brief_d = {"chapters": mp["chapters"], "people": mp["people"], "brands": mp["brands"], "tone": mp["tone"], "candidates": []}
    return (f"# Mapa do episódio (contexto)\n{brief(brief_d)}\n## Janela {k + 1} de {n} ({w['a']:.0f}–{w['b']:.0f} s; texto de {lo:.0f} a {hi:.0f} s)\n"
            f"Capítulos aqui: {'; '.join(t for t in w['titulos'] if t) or '-'}\n\n{texto}\n")


def _ask_window(ctx: Ctx, mp: dict, k: int, n: int, w: dict, t_min: float, excl) -> tuple[list[dict], str | None, int, int]:
    """1 chamada por janela. -> (fichas dentro do trecho, erro, unidades_no_texto, fichas_fora_da_janela).
    O 4º conta fichas VÁLIDAS descartadas por cruzar a borda do trecho pedido (L1, só observabilidade;
    ficha inválida não conta aqui). BudgetExceeded sobe; qualquer outra falha vira anotação."""
    dim = dimensionamento.of(ctx.params)
    lo, hi = max(0.0, w["a"] - dim["sobreposicao_s"]), w["b"] + dim["sobreposicao_s"]
    texto = evidence.annotated_units(ctx.c, ctx.idx, t_min, excl, ctx.episode, t_from=lo, t_to=hi)
    ids = re.findall(r"^\[(u\d+) \|", texto, re.M)
    if not ids:
        return [], None, 0, 0                               # janela sem fala útil (antes do t_min / excluída): nada a pedir
    try:
        res = ctx.ask("episode_fichas", "fichas", _window_user(mp, k, n, w, lo, hi, texto), check_fichas, T_MIN=f"{t_min:g}",
                      **fichas_vars(dim, w["a"], w["b"]), task=f"fichas janela {k + 1}/{n} [{w['a']:.0f}-{w['b']:.0f}]")
    except BudgetExceeded:
        raise
    except Exception as e:
        return [], f"{type(e).__name__}: {str(e)[:260]}", len(ids), 0
    lo_k, hi_k = ctx.idx.pos[ids[0]], ctx.idx.pos[ids[-1]]
    dentro, fora = [], 0
    for f in res.data.get("stories", []):
        if not (isinstance(f, dict) and _span_ok(ctx.idx, f.get("u_start"), f.get("u_end"))):
            continue                                        # inválida ≠ borda (não entra neste contador)
        if lo_k <= ctx.idx.pos[f["u_start"]] and ctx.idx.pos[f["u_end"]] <= hi_k:
            dentro.append(f)                                # só o que cabe no trecho pedido
        else:
            fora += 1                                       # válida, mas cruza a borda estendida da janela
    return dentro, None, len(ids), fora


def code_hook_options(idx, i: int, j: int, n: int = 3) -> list[str]:
    """Ganchos por código: frases curtas (<= HOOK_MAX_S) e fortes dentro da faixa, as mais fortes/curtas primeiro."""
    cand = [(k, u) for k, u in enumerate(idx.units[i:j + 1], i) if 0.8 <= u.dur <= HOOK_MAX_S and len(u.text.split()) >= 3 and retention._strong(u.text)]
    cand.sort(key=lambda x: (-sum(bool(v) for v in retention.heuristic.unit_features(x[1].text).values()), x[1].dur))
    return [u.uid for _, u in cand[:n]]


def _fix_people(idx, people: list[dict]) -> tuple[list[dict], int]:
    """O nome da pessoa tem que aparecer (escrito) na unidade first_uid; senão procura a 1ª unidade com o nome; senão zera. -> (people, corrigidos)."""
    fixed = 0
    for p in people:
        toks = [t.lower() for t in re.findall(r"[A-Za-z']{3,}", p["name"])]
        if not toks:
            continue
        ok = p["first_uid"] and any(t in idx.units[idx.pos[p["first_uid"]]].text.lower() for t in toks)
        if not ok:
            hit = next((u.uid for u in idx.units if any(re.search(r"\b" + re.escape(t) + r"\b", u.text.lower()) for t in toks[-1:])), None)
            p["first_uid_original"] = p["first_uid"]
            p["first_uid"] = hit
            fixed += 1
    return people, fixed


def run(ctx: Ctx) -> dict:
    """REQ-EPM-01: Output minimalista por padrão.
    with_stories = ctx.params.get("with_stories", False) controla se inclui `stories` completo.
    """
    import time
    from core import log as clog
    clog.step("iniciando episode_map")
    t0 = time.perf_counter()
    t_min = ctx.params["t_min"]
    with_stories = ctx.params.get("with_stories", False)
    excl = blocked_ranges(ctx)
    idx = ctx.idx
    # ---- estágio 1: mapa (1 chamada, saída curta). Orçamento estimado ANTES da rede (janelas a partir dos capítulos sem LLM).
    dim = dimensionamento.of(ctx.params)
    hint = plan_windows(_hint_chapters(ctx), idx.units[-1].end if len(idx) else None, dim)
    _check_budget(ctx, 1 + len(hint), f"mapa + {len(hint)} janelas estimadas")
    res = ctx.ask("episode_map", "episode_map", mapa_user(ctx), check(idx), T_MIN=f"{t_min:g}", **map_vars(dim), task="episode_map")
    d = res.data
    mapa = {"chapters": d["chapters"], "people": [p for p in d.get("people") or [] if isinstance(p, dict) and p.get("name")],
            "brands": [b for b in d.get("brands") or [] if isinstance(b, dict) and b.get("name")], "tone": str(d.get("tone", ""))}
    # ---- estágio 2: fichas por janela, em paralelo (falha local = sem fichas daquele trecho)
    wins = plan_windows(_chapters_seconds(idx, d["chapters"]), idx.units[-1].end, dim) or hint
    _check_budget(ctx, len(wins), f"{len(wins)} janelas de fichas")
    with ThreadPoolExecutor(max_workers=dim["concorrencia"]) as ex:
        futs = [clog.submit(ex, _ask_window, ctx, mapa, k, len(wins), w, t_min, excl) for k, w in enumerate(wins)]
        respostas = [f.result() for f in futs]
    raw_pairs: list[tuple[int, dict]] = []
    fichas_sem_ia: list[dict] = []
    fichas_fora_janela = 0
    for k, (w, (fs, erro, _n, fora)) in enumerate(zip(wins, respostas)):
        fichas_fora_janela += fora
        if erro:
            fichas_sem_ia.append({"janela": k + 1, "faixa": [round(w["a"], 1), round(w["b"], 1)], "capitulos": w["titulos"], "motivo": erro})
        raw_pairs += [(k, f) for f in fs]
    raw_stories, removidas_borda = merge_fichas(idx, raw_pairs)
    d = dict(mapa, stories=raw_stories)
    stats = {"fichas_cortadas_110s": 0, "fichas_aparadas_regiao_bloqueada": 0, "fichas_invalidas": 0, "ganchos_invalidos": 0, "ganchos_por_codigo": 0, "payoff_invalido": 0, "risco_codigo_desconhecido": 0, "montagens_invalidas": 0, "nao_cortar_invalidos": 0, "montagem_motivos": {}, "nao_cortar_motivos": {}}
    stories = []
    stats.update(fichas_borda_removidas=removidas_borda, fichas_fora_da_janela=fichas_fora_janela,
                 janelas_fichas=len(wins), janelas_sem_ia=len(fichas_sem_ia))
    cands: list[dict] = []
    for x in raw_stories:
        if not (isinstance(x, dict) and _span_ok(idx, x.get("u_start"), x.get("u_end"))):
            stats["fichas_invalidas"] += 1
            continue
        a, b = x["u_start"], x["u_end"]
        a, b, tinfo = trim_blocked(idx, a, b, t_min, excl)
        if tinfo and tinfo.get("vazia"):
            stats["fichas_invalidas"] += 1
            continue
        stats["fichas_aparadas_regiao_bloqueada"] += bool(tinfo)
        pay0 = x.get("payoff_uid") if _inside(idx, x.get("payoff_uid"), a, b) else None
        a, b, cinfo = cap_story(idx, a, b, pay0)
        stats["fichas_cortadas_110s"] += bool(cinfo)
        hooks = []
        for u in x.get("hook_options") or []:
            if _inside(idx, u, a, b) and u not in hooks:
                hooks.append(u)
            else:
                stats["ganchos_invalidos"] += 1
        src = "ia"
        if not hooks:
            hooks, src = code_hook_options(idx, *idx.span(a, b)), "codigo"
            stats["ganchos_por_codigo"] += 1
        pay = x.get("payoff_uid")
        if not _inside(idx, pay, a, b):
            pay = None
            stats["payoff_invalido"] += 1
        risks = []
        for r in x.get("risks") or []:
            if isinstance(r, dict):
                code = r.get("code") if r.get("code") in RISK_CODES else "outro"
                stats["risco_codigo_desconhecido"] += code != r.get("code")
                risks.append({"code": code, "detail": str(r.get("detail", ""))[:240]})
        refs = [{"pronoun": str(r.get("pronoun", ""))[:8], "refers_to": str(r.get("refers_to", "?"))[:60], "at_uid": r.get("at_uid") if uid_ok(idx, r.get("at_uid")) else None}
                for r in x.get("referents") or [] if isinstance(r, dict)]
        motivos_mont: dict = {}
        montagem, invalidos_mont = _validar_montagem(idx, x.get("montagem"), a, b, pay, motivos_mont)
        stats["montagens_invalidas"] += invalidos_mont
        for _cod, _n in motivos_mont.items():
            stats["montagem_motivos"][_cod] = stats["montagem_motivos"].get(_cod, 0) + _n
        motivos_nc: dict = {}
        nao_cortar, invalidos_nc = _validar_nao_cortar(idx, x.get("nao_cortar"), montagem, a, b, motivos_nc)
        stats["nao_cortar_invalidos"] += invalidos_nc
        for _cod, _n in motivos_nc.items():
            stats["nao_cortar_motivos"][_cod] = stats["nao_cortar_motivos"].get(_cod, 0) + _n
        stories.append({"id": f"s{len(stories) + 1:02d}", "u_start": a, "u_end": b, "ajuste_codigo": [i for i in (tinfo, cinfo) if i] or None, "kind": str(x.get("kind", "outro")), "why": str(x.get("why", ""))[:300],
                        "narrator": str(x.get("narrator", ""))[:60], "referents": refs, "context_missing": str(x.get("context_missing", ""))[:300],
                        "hook_options": hooks[:3], "hook_words": x.get("hook_words") if isinstance(x.get("hook_words"), list) else None,
                        "hook_source": src, "payoff_uid": pay, "montagem": montagem, "nao_cortar": nao_cortar, "risks": risks})
    # conferência do narrador x câmera (código; 0 requisição) - só se with_stories
    aliases = dict(ctx.params.get("speaker_aliases") or {})
    track = {}
    if with_stories and stories:
        samples = {s["id"]: speakers.sample_uids(idx, s["u_start"], s["u_end"]) for s in stories}
        track = speakers.speaker_track(ctx.c, idx, ctx.units_key, [u for v in samples.values() for u in v], episode=ctx.episode) if ctx.params.get("check_speakers", True) else {}
        stats.update(narradores_inconsistentes=0, narradores_nao_verificados=0)
        for s in stories:
            s["narrator_check"] = speakers.check_narrator(idx, track, samples[s["id"]], s["narrator"], aliases)
            st = s["narrator_check"]["status"]
            stats["narradores_inconsistentes"] += st == "inconsistente"
            stats["narradores_nao_verificados"] += st == "nao_verificado"
    people = [{"name": str(p["name"]), "role": str(p.get("role", "other")), "first_uid": p.get("first_uid") if uid_ok(idx, p.get("first_uid")) else None,
               "notes": str(p.get("notes", ""))[:300]} for p in d.get("people") or [] if isinstance(p, dict) and p.get("name")]
    people, stats["pessoas_first_uid_corrigido"] = _fix_people(idx, people)
    brands = [{"name": str(b["name"]), "first_uid": b.get("first_uid") if uid_ok(idx, b.get("first_uid")) else None}
              for b in d.get("brands") or [] if isinstance(b, dict) and b.get("name")]
    # candidates: derivados das fichas
    if stories:
        cands = [{"u_start": s["u_start"], "u_end": s["u_end"], "why": s["why"], "kind": s["kind"]} for s in stories]
    dt = time.perf_counter() - t0
    clog.step(f"episode_map concluído: {len(stories)} histórias, {len(cands)} candidatos (with_stories={with_stories})")
    clog.metric("phase_duration_s", round(dt, 3), phase="episode_map", stories=len(stories), candidates=len(cands))
    out = {"schema": "episode_map/3", "chapters": d["chapters"], "people": people, "brands": brands, "tone": str(d.get("tone", "")),
           "candidates": cands, "descartes": stats, "camera_checada": bool(track),
           "status": "parcial" if fichas_sem_ia else "ok", "fichas_sem_ia": fichas_sem_ia,
           "metrics": {"janelas": len(wins), "janelas_falhas": len(fichas_sem_ia), "requisicoes": 1 + sum(1 for r in respostas if r[2]), "wall_s": round(dt, 3)}}
    if with_stories:
        out["stories"] = stories
    return out


def _story_line(s: dict) -> str:
    nc = s.get("narrator_check") or {}
    if nc.get("status") == "inconsistente":
        narr = f"{s['narrator']} «CONFERIR: {nc['motivo']}; quem narra de fato parece ser {nc['dominant']}»"
    elif nc.get("status") == "ok":
        narr = f"{s['narrator']} (câmera confirma)"
    else:
        narr = f"{s['narrator']} (não verificado)"
    refs = "; ".join(f"{r['pronoun']}={r['refers_to']}" for r in s["referents"]) or "-"
    risks = "; ".join(f"{r['code']}: {r['detail']}" for r in s["risks"] if r["code"] != "imagem_negativa") or "nenhum"
    info = "; ".join(r["detail"] for r in s["risks"] if r["code"] == "imagem_negativa")
    risks += f" | nota informativa (não influencia a escolha): {info}" if info else ""
    return (f"- {s['id']} {s['u_start']}–{s['u_end']} ({s['kind']}): {s['why']} | narrador: {narr} | pronomes: {refs} | contexto que falta: {s['context_missing'] or '-'} | "
            f"ganchos: {', '.join(s['hook_options']) or '-'} | payoff: {s['payoff_uid'] or '-'} | riscos: {risks}")


def brief(data: dict) -> str:
    """Contexto fixo do mapa para TODOS os agentes seguintes (texto; sem segundos)."""
    L = ["## Mapa do episódio (feito por outro agente e conferido pelo código; pode errar)", f"Tom: {data.get('tone', '')}", "", "Capítulos:"]
    L += [f"- {c['u_start']}–{c['u_end']} «{c.get('title', '')}» ({c.get('tone', '')}): {c.get('summary', '')}" for c in data["chapters"]]
    L += ["", "Pessoas:"] + [f"- {p['name']} ({p['role']}): {p['notes']}" for p in data["people"]]
    if data["brands"]:
        L += ["", "Marcas/patrocinadores (nunca em texto de tela; trechos de patrocínio não servem): " + ", ".join(b["name"] for b in data["brands"])]
    if data.get("stories"):
        L += ["", "Fichas de história (narrador, a quem cada pronome se refere, contexto que falta para o espectador frio, ganchos e payoff por ID, riscos):"]
        L += [_story_line(s) for s in data["stories"]]
    else:
        L += ["", "Candidatos amplos:"] + [f"- {c['u_start']}–{c['u_end']} ({c['kind']}): {c['why']}" for c in data["candidates"]]
    return "\n".join(L) + "\n"
