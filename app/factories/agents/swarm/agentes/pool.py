"""Agente pool (F2): lista de momentos por CÓDIGO, a 0 requisição. Substitui o `candidate_pool` por janelas de LLM.

Fontes (nenhuma chama modelo):
  (a) fichas `stories[]` do episode_map -> momento montado (gancho = `hook_options[0]` via `hook.fit_hook`; payoff = `payoff_uid`; `fit` ajusta a duração;
      o `pregate.Gate` conserta o que der);
  (b) heurístico `moments.heuristic.find_moments(top=K)`, K = minutos de fala útil (arredondado para cima).
Fusão por sobreposição >= 50 % das unidades tocadas: fica a de maior retenção; as outras vão para `variantes[]`.
NUNCA remove: falha objetiva (duração fora de 25-60 s, ID/faixa inválida, pré-portão sem conserto) vira risco (`duracao_fora`, `nao_renderizavel`) e o
momento continua na lista. `listados + fundidos == gerados`; `removidos == 0`.
IDs `m###` estáveis (sha1 das unidades tocadas), persistidos em `runs/<run>/moment_ids.json`.

LACUNAS (F3): capítulo (`core.chapters.load`) com fala >= 20 s e SEM momento depois da fusão -> 1 chamada `moments_window`/`moment_finder` com o texto do
capítulo inteiro (<= 4 000 tokens; acima disso, 2 metades), 4 em paralelo. Falha de modelo/validação -> `lacunas_sem_ia[]` (capítulo, faixa, motivo); nada é removido.
Sem lacuna = 0 requisição. O plano (nº de pedidos) é conferido contra o orçamento ANTES da 1ª chamada.

Saída `pool/1`: candidates[] (id, origem ficha|heuristico|lacuna_llm, ch_id, ch_title, moment, retention, pregate, code_risks, variantes[]), lacunas[], lacunas_sem_ia[], metrics.
"""
from __future__ import annotations

import hashlib
import math
import time
from datetime import datetime

from core import atomicio
from core.contracts import DUR_MAX, DUR_MIN, HOOK_MAX_S, HOOK_TOL_S, make_moment, validate_moment

from concurrent.futures import ThreadPoolExecutor

from core.llm_budget import BudgetExceeded

from factories.moments import heuristic, llm as mllm

from . import critic, episode_map, evidence, fit, hook, pregate, retention
from .common import Ctx, played

VERSION = "1"
SCHEMA = "pool/1"
PROMPTS: list[str] = []

MIN_FALA_LACUNA_S = 20.0   # capítulo com menos fala que isso não vira lacuna
MAX_INPUT_TOKENS = 4000    # teto de entrada por chamada (~4 caracteres por token); acima disso o capítulo vai em 2 metades
OVERLAP_MIN = 0.5      # fração das unidades tocadas (do menor) em comum para dois momentos serem o mesmo


def story_alts(idx, stories: list[dict], raw: dict) -> list[str]:
    """Opções de gancho das fichas cuja faixa cruza as unidades que o momento toca (IDs, na ordem das fichas)."""
    from core.contracts import part_indices
    parts = raw.get("parts")
    if not parts:
        return []
    try:
        ks = [k for p in parts for k in part_indices(idx, p)]
    except (KeyError, ValueError, TypeError):
        return []
    lo, hi = (min(ks), max(ks)) if ks else (0, -1)
    out: list[str] = []
    for s in stories:
        if idx.pos[s["u_start"]] <= hi and idx.pos[s["u_end"]] >= lo:
            out += [u for u in s.get("hook_options") or [] if u not in out]
    return out


# ------------------------------------------------------------------------------------------------ (a) fichas
def _story_raw(idx, s: dict) -> dict | None:
    """Ficha -> momento cru montado (partes hook / setup / payoff). None se a ficha não tem IDs válidos."""
    us, ue = s.get("u_start"), s.get("u_end")
    if us not in idx.pos or ue not in idx.pos:
        return None
    i, j = idx.pos[us], idx.pos[ue]
    if j < i:
        return None
    opts = [u for u in (s.get("hook_options") or []) if u in idx.pos and i <= idx.pos[u] <= j]
    hk = opts[0] if opts else us
    pay = s.get("payoff_uid")
    pk = idx.pos.get(pay) if isinstance(pay, str) else None
    parts = [{"role": "hook", "u_start": hk, "u_end": hk}]
    if pk is not None and i <= pk <= j and pk > i:
        parts.append({"role": "setup", "u_start": us, "u_end": idx.units[pk - 1].uid})
        parts.append({"role": "payoff", "u_start": idx.units[pk].uid, "u_end": ue})
    else:
        parts.append({"role": "payoff", "u_start": us, "u_end": ue})
    return {"parts": parts, "hook_uid": hk, "hook": idx.units[idx.pos[hk]].text.strip(),
            "reason": str(s.get("why") or "")[:300], "category": str(s.get("kind") or "historia")}


def _from_story(idx, s: dict, stories: list[dict], words, params: dict, names: list[str]) -> dict | None:
    raw = _story_raw(idx, s)
    if raw is None:
        return None
    fixed, info = hook.fit_hook(idx, raw, story_alts(idx, stories, raw))
    if fixed is None:                                      # gancho consumiu a parte / longo demais: segue contíguo, sem partes (nada some)
        i, j = idx.pos[s["u_start"]], idx.pos[s["u_end"]]
        m = make_moment(idx, "m000", 0, s["u_start"], s["u_end"], 0.0, idx.units[i].text.strip(), raw["reason"], raw["category"],
                        flags={"gancho": {**info, "aviso": "gancho da ficha não coube; momento contíguo"}})
        return m
    m = make_moment(idx, "m000", 0, fixed["parts"][0]["u_start"], fixed["parts"][-1]["u_end"], 0.0, fixed["hook"], raw["reason"], raw["category"],
                    flags={"gancho": info}, parts=fixed["parts"])
    if params.get("fit_enabled", True):
        fm, finfo = fit.fit_parts(idx, m, words, params.get("fit"), params.get("retention"), names, params.get("t_min", 0.0))
        if fm is not None and finfo.get("estado") == "ajustado":
            m = dict(fm, flags={**(m.get("flags") or {}), "fit": {k: v for k, v in finfo.items() if k != "estado"}})
    return m


# ------------------------------------------------------------------------------------------------ riscos objetivos
def objective_risks(ctx: Ctx, m: dict) -> list[dict]:
    """Falha objetiva medida pelo código -> risco (nunca remove)."""
    out: list[dict] = []
    try:
        errs = validate_moment(m, ctx.idx, DUR_MIN, DUR_MAX, HOOK_MAX_S + HOOK_TOL_S)
    except (KeyError, ValueError, TypeError, IndexError) as e:
        return [{"code": "nao_renderizavel", "detail": f"ID de unidade inválido: {e}"[:300], "source": "codigo"}]
    for e in errs:
        code = "duracao_fora" if "duração" in e else "nao_renderizavel"
        out.append({"code": code, "detail": e[:300], "source": "codigo"})
    try:
        why = evidence.touches_blocked(ctx.idx, played(ctx.idx, m), float(ctx.params.get("t_min", 0.0)), evidence.exclude_ranges(ctx.c))
    except (KeyError, ValueError, TypeError):
        why = None
    if why:
        out.append({"code": "nao_renderizavel", "detail": f"toca região bloqueada ({why})", "source": "codigo"})
    return out


# ------------------------------------------------------------------------------------------------ fusão e IDs
def _played_set(idx, m: dict) -> set[int]:
    try:
        return set(played(idx, m))
    except (KeyError, ValueError, TypeError):
        return set()


def fuse(idx, items: list[dict]) -> tuple[list[dict], int]:
    """Guloso por retenção: sobreposição >= OVERLAP_MIN vira variante do que já ficou. -> (mantidos, fundidos)."""
    order = sorted(items, key=lambda it: (-it["retention"]["score"], it["origem"] != "ficha"))
    kept: list[dict] = []
    fundidos = 0
    for it in order:
        s = it["_set"]
        for k in kept:
            if s and k["_set"] and len(s & k["_set"]) / max(min(len(s), len(k["_set"])), 1) >= OVERLAP_MIN:
                k["variantes"].append({"origem": it["origem"], "u_start": it["moment"]["u_start"], "u_end": it["moment"]["u_end"],
                                       "hook": it["moment"].get("hook", ""), "retention": it["retention"]["score"]})
                fundidos += 1
                break
        else:
            kept.append(it)
    return kept, fundidos


def _sha(idx, m: dict) -> str:
    ks = sorted(_played_set(idx, m))
    return hashlib.sha1(",".join(idx.units[k].uid for k in ks).encode()).hexdigest()


def assign_ids(idx, items: list[dict], previous: dict[str, str] | None = None) -> dict[str, str]:
    """`m###` estável: derivado do sha1 das unidades tocadas, com sondagem linear em colisão; ids já gravados antes mandam."""
    mapa = dict(previous or {})
    usados = set(mapa.values())
    for it in sorted(items, key=lambda x: _sha(idx, x["moment"])):
        h = _sha(idx, it["moment"])
        if h in mapa:
            it["id"] = mapa[h]
            continue
        n = int(h[:8], 16) % 999 + 1
        while f"m{n:03d}" in usados:
            n = n % 999 + 1
        mapa[h] = f"m{n:03d}"
        usados.add(mapa[h])
        it["id"] = mapa[h]
    return mapa


# ------------------------------------------------------------------------------------------------ capítulos
def chapters_of(ctx: Ctx) -> list[dict]:
    """Capítulos em segundos (`core.chapters.load`: YouTube -> mapa -> 120 s). Falha ao ler = sem capítulos (nunca derruba o pool)."""
    if ctx.params.get("_chapters") is not None:
        return ctx.params["_chapters"]
    try:
        from core import chapters
        return chapters.load(ctx.c, ctx.episode)
    except Exception:
        return []


def _chapter_for(chs: list[dict], m: dict) -> tuple[str | None, str | None]:
    best, ov = None, 0.0
    for k, ch in enumerate(chs):
        o = min(m["end"], ch["end"]) - max(m["start"], ch["start"])
        if o > ov:
            best, ov = (f"c{k + 1:02d}", ch.get("title")), o
    return best or (None, None)


def _speech_minutes(idx, t_min: float) -> float:
    return sum(u.end - u.start for u in idx.units if u.start >= t_min) / 60.0


# ------------------------------------------------------------------------------------------------ lacunas
def _units_text(idx, a: float, b: float, t_min: float) -> str:
    i, j = idx.first_starting_at_or_after(a), idx.last_ending_at_or_before(b)
    lines: list[str] = []
    for k in range(i, j + 1):
        u = idx.units[k]
        if u.start < t_min - 1e-6:
            continue
        mk = [n for n, v in heuristic.unit_features(u.text).items() if v]
        lines.append(f"[{u.uid} | {u.start:.0f}]{'[' + '|'.join(mk) + ']' if mk else ''} {u.text}")
    return "\n".join(lines)


def _tokens(text: str) -> int:
    return max(1, len(text) // 4)


def gap_chunks(idx, ch: dict, t_min: float) -> list[tuple[float, float, str]]:
    """Capítulo -> 1 pedaço (texto inteiro) ou 2 metades se passar do teto de tokens. Pedaço sem texto some."""
    a, b = float(ch["start"]), float(ch["end"])
    txt = _units_text(idx, a, b, t_min)
    if not txt.strip():
        return []
    if _tokens(txt) <= MAX_INPUT_TOKENS:
        return [(a, b, txt)]
    meio = (a + b) / 2
    out = []
    for x, y in ((a, meio), (meio, b)):
        t = _units_text(idx, x, y, t_min)
        if t.strip():
            out.append((x, y, t))
    return out


def find_gaps(ctx: Ctx, chs: list[dict], cands: list[dict]) -> list[dict]:
    """Capítulos com fala >= 20 s e nenhum momento listado."""
    t_min = float(ctx.params.get("t_min", 0.0))
    cobertos = {c["ch_id"] for c in cands if c.get("ch_id")}
    out = []
    for k, ch in enumerate(chs):
        cid = f"c{k + 1:02d}"
        if cid in cobertos:
            continue
        fala = sum(u.end - u.start for u in ctx.idx.units if ch["start"] <= u.start < ch["end"] and u.start >= t_min)
        if fala >= MIN_FALA_LACUNA_S:
            out.append({"ch_idx": k, "ch_id": cid, "title": ch.get("title"), "start": ch["start"], "end": ch["end"], "fala_s": round(fala, 1)})
    return out


def _check(d) -> str | None:
    if not isinstance(d, dict) or not isinstance(d.get("moments"), list) or not d["moments"]:
        return "campo 'moments' (lista não vazia) ausente"
    return None


def _prepare_raws(ctx: Ctx, raws: list, stories: list[dict], words, names: list[str]) -> list[dict]:
    """Gancho por ID + ajuste de duração (código) nos momentos crus do modelo, antes da validação."""
    idx, out = ctx.idx, []
    for r in raws:
        if not isinstance(r, dict):
            out.append(r)
            continue
        if not r.get("hook"):
            hu = r.get("hook_uid")
            if isinstance(hu, str) and hu in idx.pos:
                r["hook"] = idx.units[idx.pos[hu]].text.strip()
        fixed, _info = hook.fit_hook(idx, r, story_alts(idx, stories, r) if r.get("parts") else [])
        if fixed is None:
            out.append(r)                                    # o ingest anota o motivo; nada some aqui
            continue
        fixed = dict(fixed)
        if words is not None and ctx.params.get("fit_enabled", True) and fixed.get("parts"):
            fm, finfo = fit.fit_parts(idx, fixed, words, ctx.params.get("fit"), ctx.params.get("retention"), names, ctx.params.get("t_min", 0.0))
            if fm is not None and finfo.get("estado") == "ajustado":
                fixed = dict(fm)
        out.append(fixed)
    return out


def _ask_gap(ctx: Ctx, gap: dict, a: float, b: float, texto: str, mp: dict, stories: list[dict], words, names: list[str]) -> tuple[list[dict], str | None]:
    """1 chamada por pedaço. -> (momentos válidos, erro). BudgetExceeded sobe; qualquer outra falha vira anotação."""
    t_min = float(ctx.params.get("t_min", 0.0))
    brief = episode_map.brief({"chapters": [{"u_start": "", "u_end": "", "title": gap["title"] or "", "tone": "", "summary": ""}],
                               "people": mp.get("people") or [], "brands": mp.get("brands") or [], "tone": mp.get("tone") or "", "candidates": []})
    user = f"# Mapa do episodio (contexto)\n{brief}\n## Capítulo {gap['ch_idx'] + 1} «{gap['title']}» ({a:.0f}–{b:.0f}s)\n{texto}\n"
    try:
        res = ctx.ask("moments_window", "moment_finder", user, _check, T_MIN=f"{t_min:g}", CH_IDX=gap["ch_idx"] + 1,
                      CAP_START=f"{gap['start']:.0f}", CAP_END=f"{gap['end']:.0f}", WINDOW_START=f"{a:.0f}", WINDOW_END=f"{b:.0f}",
                      task=f"lacuna {gap['ch_id']} [{a:.0f}-{b:.0f}]")
        raws = _prepare_raws(ctx, res.data.get("moments", []), stories, words, names)
        moments, stats = mllm.ingest(ctx.idx, raws, t_min=t_min, min_dur=DUR_MIN, max_dur=DUR_MAX, top=5, hook_max=HOOK_MAX_S + HOOK_TOL_S)
        dentro = []
        for m in moments:                                    # só o que cabe no pedaço pedido
            i, j = ctx.idx.span(m["u_start"], m["u_end"])
            if ctx.idx.units[i].start >= a - 1e-6 and ctx.idx.units[j].end <= b + 1e-6:
                dentro.append(m)
        if not dentro:
            return [], f"nenhum momento válido na resposta ({'; '.join(stats.get('erros') or [])[:200] or 'fora da faixa'})"
        return dentro, None
    except BudgetExceeded:
        raise
    except Exception as e:
        return [], f"{type(e).__name__}: {str(e)[:260]}"


def _check_budget(ctx: Ctx, n: int) -> None:
    budget = getattr(getattr(ctx, "client", None), "budget", None)
    if budget is None or not n or not hasattr(budget, "restantes"):
        return
    restam = budget.restantes()
    if n > restam:
        raise SystemExit(f"orçamento insuficiente para as lacunas do pool: previstas {n} requisições, restam {restam}; use --session-limit")


# ------------------------------------------------------------------------------------------------ run
def _item(ctx: Ctx, gate, origem: str, m: dict, words, rcfg: dict, hm, hmax: float) -> dict:
    """Momento -> item do pool: pré-portão (conserta), retenção e riscos de código. Nunca descarta."""
    idx = ctx.idx
    extra: list[dict] = []
    try:
        m2, pinfo = gate.process(m, words)
    except Exception as e:                                           # o pré-portão não derruba o pool: vira risco
        m2, pinfo = None, {"estado": "descartado", "motivo": "erro_pregate", "detalhe": str(e)[:200], "acoes": [], "anotacoes": []}
    if m2 is None:
        extra.append({"code": "nao_renderizavel", "detail": f"pré-portão: {pinfo.get('motivo')}: {pinfo.get('detalhe', '')}"[:300], "source": "codigo"})
        m2 = m
    try:
        ret = retention.retention(idx, m2, words, rcfg)
    except (KeyError, ValueError, TypeError, IndexError):
        ret = {"score": 0.0, "components": {}}
    have: set[tuple] = set()
    risks: list[dict] = []
    for r in critic.code_risks(m2, idx) + critic.pregate_risks({"moment": m2, "pregate": pinfo}) + objective_risks(ctx, m2) + extra:
        key = (r["code"], r["detail"][:60])
        if key not in have:
            have.add(key)
            risks.append(r)
    dur = m2.get("dur") or round(m2["end"] - m2["start"], 1)
    return {"origem": origem, "moment": m2, "pregate": pinfo, "retention": ret, "code_risks": risks, "dur": dur,
            "heat": round(evidence.heat_of(hm, m2["start"], m2["end"]) / hmax, 3) if hm else None,
            "variantes": [], "_set": _played_set(idx, m2)}


def _label(chs: list[dict], items: list[dict]) -> None:
    for it in items:
        it["ch_id"], it["ch_title"] = _chapter_for(chs, it["moment"])


def run(ctx: Ctx) -> dict:
    from core import log as clog
    clog.step("iniciando pool")
    t0 = time.perf_counter()
    idx = ctx.idx
    mp = ctx.inputs.get("episode_map") or {}
    stories = mp.get("stories") or []
    names = fit.names_from_map(mp)
    words = ctx.words()
    t_min = float(ctx.params.get("t_min", 0.0))
    rcfg = {**retention.DEFAULT_CFG, **ctx.params.get("retention", {})}
    gate = pregate.Gate(ctx, stories, names)
    hm = evidence.heat_levels(ctx.c)
    hmax = max((v for _, _, v in hm), default=1.0) or 1.0

    brutos: list[tuple[str, dict]] = []
    for s in stories:
        m = _from_story(idx, s, stories, words, ctx.params, names)
        if m is not None:
            brutos.append(("ficha", m))
    n_fichas = len(brutos)
    k_heur = max(1, math.ceil(_speech_minutes(idx, t_min)))
    for m in heuristic.find_moments(idx, min_dur=DUR_MIN, max_dur=DUR_MAX, t_min=t_min, exclude=evidence.exclude_ranges(ctx.c), top=k_heur):
        brutos.append(("heuristico", m))

    items = [_item(ctx, gate, origem, m, words, rcfg, hm, hmax) for origem, m in brutos]
    gerados = len(items)
    chs = chapters_of(ctx)
    _label(chs, items)
    kept, fundidos = fuse(idx, items)

    # ---- lacunas: capítulo com fala e sem momento -> 1 chamada por capítulo (2 metades se passar de 4 000 tokens)
    lacunas = find_gaps(ctx, chs, kept)
    pedidos: list[tuple[dict, float, float, str]] = []
    for g in lacunas:
        for a, b, texto in gap_chunks(idx, chs[g["ch_idx"]], t_min):
            pedidos.append((g, a, b, texto))
    _check_budget(ctx, len(pedidos))
    sem_ia: list[dict] = []
    novos: list[dict] = []
    if pedidos:
        with ThreadPoolExecutor(max_workers=4) as ex:
            futs = [ex.submit(_ask_gap, ctx, g, a, b, texto, mp, stories, words, names) for g, a, b, texto in pedidos]
            respostas = [f.result() for f in futs]
        for (g, a, b, _t), (moments, erro) in zip(pedidos, respostas):
            if erro:
                sem_ia.append({"ch_id": g["ch_id"], "capitulo": g["title"], "faixa": [round(a, 1), round(b, 1)], "motivo": erro})
                continue
            novos += [_item(ctx, gate, "lacuna_llm", m, words, rcfg, hm, hmax) for m in moments]
        gerados += len(novos)
        _label(chs, novos)
        kept, f2 = fuse(idx, kept + novos)
        fundidos += f2
    lacunas_sem_ia = [x for x in sem_ia if not any(it.get("ch_id") == x["ch_id"] for it in kept)]    # metade que falhou com a outra respondendo não deixa o capítulo aberto

    prev = {}
    mids = (ctx.run_dir / "moment_ids.json") if getattr(ctx, "run_dir", None) else None
    if mids is not None and mids.exists():
        try:
            prev = atomicio.read_json(mids) or {}
        except (ValueError, OSError):
            prev = {}
    mapa = assign_ids(idx, kept, prev)
    if mids is not None:
        atomicio.write_json(mids, mapa)

    kept.sort(key=lambda it: (-it["retention"]["score"], it["id"]))
    cands: list[dict] = []
    for rank, it in enumerate(kept, 1):
        m = it["moment"]
        m["id"], m["rank"] = it["id"], rank
        m["score"] = it["retention"]["score"]
        i, j = idx.span(m["u_start"], m["u_end"])
        in_map = any(not (j < idx.pos[x["u_start"]] or i > idx.pos[x["u_end"]]) for x in mp.get("candidates") or [])
        cands.append({"id": it["id"], "rank": rank, "origem": it["origem"], "ch_id": it.get("ch_id"), "ch_title": it.get("ch_title"), "moment": m,
                      "dur": it["dur"], "retention": it["retention"], "heat": it["heat"], "pregate": it["pregate"],
                      "code_risks": it["code_risks"], "variantes": it["variantes"], "score": m["score"],
                      "votes": 1, "voters": ["pool"], "in_map": in_map, "heuristic": None})
    cobertos = {c["ch_id"] for c in cands if c["ch_id"]}
    por_origem: dict[str, int] = {}
    for c in cands:
        por_origem[c["origem"]] = por_origem.get(c["origem"], 0) + 1
    status = "parcial" if lacunas_sem_ia else "ok"
    if lacunas_sem_ia:
        clog.warn(f"pool parcial: {len(lacunas_sem_ia)} lacunas sem resposta do modelo (anotadas em lacunas_sem_ia)", janelas_falhas=len(lacunas_sem_ia))
    dt = time.perf_counter() - t0
    clog.step(f"pool concluído: {len(cands)} momentos ({n_fichas} fichas, {len(lacunas)} lacunas), {fundidos} fundidos")
    clog.metric("phase_duration_s", round(dt, 3), phase="pool", listados=len(cands), fundidos=fundidos, lacunas=len(lacunas))
    return {"schema": SCHEMA, "version": VERSION, "created": datetime.now().isoformat(timespec="seconds"),
            "candidates": cands, "lacunas": lacunas, "lacunas_sem_ia": lacunas_sem_ia, "status": status,
            "capitulos": [{"id": f"c{k + 1:02d}", "title": ch.get("title"), "start": ch["start"], "end": ch["end"]} for k, ch in enumerate(chs)],
            "metrics": {"gerados": gerados, "listados": len(cands), "por_origem": por_origem, "fundidos": fundidos, "removidos": gerados - fundidos - len(cands),
                        "capitulos_total": len(chs), "capitulos_cobertos": len(cobertos), "lacunas": len(lacunas),
                        "janelas_falhas": len(lacunas_sem_ia), "requisicoes": len(pedidos), "wall_s": round(dt, 3)}}
