"""Agente candidate_pool (T2.2): LLM por janela de capítulo, paralelo, 1 requisicao por janela na primeira passada e N votantes
só nas janelas de alto valor (segunda passada). 0 requisicao no replay (fixtures congeladas).

Fluxo:
  1. Para cada capitulo do episode_map, divide em janelas de `window_dur` s com `window_overlap` s de sobreposicao.
  2. Cada janela vira 1 requisicao LLM (capacidade `moments_window`) com as unidades da faixa (<= 4 000 tokens de entrada).
  3. Janelas de alto valor (maior densidade de marcas fortes/calor) recebem `second_pass_n` votos (segunda passada).
  4. Valida cada resposta com `mllm.ingest` (mesma validacao do moment_finder: ids, duracao, patrocínio, t_min, gancho literal).
  5. Devolve candidatos brutos (schema candidate_pool/1) sem sobreposicao dentro de cada janela.

Saida: candidates[] ordenados por score, cada um com ch_id, janela, partes, hook, score, votos.
"""
from __future__ import annotations

import math
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

from core.contracts import DUR_MIN, DUR_MAX, HOOK_MAX_S, HOOK_TOL_S, UnitIndex, make_moment, make_moments_doc, part_indices, validate_moment
from core.schemas import check_schema

from factories.moments import llm as mllm, features, heuristic
from factories.moments.windows import pick_non_overlapping

from core.llm_budget import BudgetExceeded

from . import evidence, fit, episode_map
from .common import Ctx

VERSION = "2"
SCHEMA = "candidate_pool/1"
PROMPTS = ["moment_finder"]

WINDOW_DUR = 60.0      # duracao alvo de cada janela (s)
WINDOW_OVERLAP = 15.0  # sobreposicao entre janelas vizinhas (s)
MIN_WINDOW_DUR = 25.0  # janela menor que isso nao gera requisicao
TOP_PER_CHAPTER = 5    # janelas de alto valor por capitulo que recebem segunda passada
SECOND_PASS_N = 3      # numero de votos nas janelas de alto valor
MAX_INPUT_TOKENS = 4000  # teto de tokens de entrada por janela (~16 000 caracteres)

# Marcas que contam como "alto valor" para a segunda passada.
_STRONG_MARKS = ("excl", "intense", "laugh", "story", "calor pico", "calor alto", "grito", "reacao")


def _chapter_windows(ch_start: float, ch_end: float, dur: float = WINDOW_DUR,
                     overlap: float = WINDOW_OVERLAP) -> list[tuple[float, float]]:
    """Divide um capitulo em janelas com sobreposicao."""
    if ch_end - ch_start <= dur:
        return [(ch_start, ch_end)]
    wins = []
    a = ch_start
    while a < ch_end:
        b = min(ch_end, a + dur)
        if b - a >= MIN_WINDOW_DUR:
            wins.append((a, b))
        if b >= ch_end:
            break
        a = b - overlap
    return wins


def _chapter_range(idx: UnitIndex, ch: dict) -> tuple[float, float] | None:
    """Faixa em segundos de um capitulo do episode_map: `u_start`/`u_end` (ids de unidade) mandam;
    `start`/`end` em segundos so como alternativa. Sem nenhum dos dois -> None (capitulo pulado, nunca o episodio inteiro)."""
    us, ue = ch.get("u_start"), ch.get("u_end")
    if isinstance(us, str) and isinstance(ue, str) and us in idx.pos and ue in idx.pos:
        try:
            i, j = idx.span(us, ue)
        except ValueError:
            return None
        return idx.units[i].start, idx.units[j].end
    if ch.get("start") is not None and ch.get("end") is not None:
        i0 = idx.first_starting_at_or_after(float(ch["start"]))
        i1 = idx.last_ending_at_or_before(float(ch["end"]))
        if i1 < i0:
            return None
        return idx.units[i0].start, idx.units[i1].end
    return None


def _strong_count(text: str) -> int:
    f = heuristic.unit_features(text)
    return int(f["excl"] + f["intense"] + f["laugh"] + f["story"] + f["digit"])


def _window_text(idx: UnitIndex, a: float, b: float, t_min: float) -> str:
    """Monta o texto de entrada de uma janela (só unidades dentro [a,b), sem a faixa antes de t_min)."""
    i = idx.first_starting_at_or_after(a)
    j = idx.last_ending_at_or_before(b)
    lines: list[str] = []
    for k in range(i, j + 1):
        u = idx.units[k]
        if u.start < t_min - 1e-6:
            continue
        mk = []
        f = heuristic.unit_features(u.text)
        for n, v in f.items():
            if v:
                mk.append(n)
        mark = f"[{'|'.join(mk)}]" if mk else ""
        lines.append(f"[{u.uid} | {u.start:.0f}]{mark} {u.text}")
    return "\n".join(lines)


def _count_tokens(text: str) -> int:
    """Aproximacao grossa: ~4 caracteres por token."""
    return max(1, len(text) // 4)


def _check(d) -> str | None:
    if not isinstance(d, dict) or not isinstance(d.get("moments"), list) or not d["moments"]:
        return "campo 'moments' (lista nao vazia) ausente"
    return None


def run(ctx: Ctx) -> dict:
    import time as _t
    from core import log as clog

    clog.step("iniciando candidate_pool")
    t0 = _t.perf_counter()

    idx = ctx.idx
    c = ctx.c
    mp = ctx.inputs.get("episode_map") or {}
    caps = mp.get("chapters") or []
    stories = mp.get("stories") or []
    names = fit.names_from_map(mp)
    t_min = float(ctx.params.get("t_min", 0.0))
    window_dur = float(ctx.params.get("window_dur", WINDOW_DUR))
    window_overlap = float(ctx.params.get("window_overlap", WINDOW_OVERLAP))
    top_per_chapter = int(ctx.params.get("top_per_chapter", TOP_PER_CHAPTER))
    second_pass_n = int(ctx.params.get("second_pass_n", SECOND_PASS_N))

    # 1. Gera janelas por capitulo (faixa por u_start/u_end; janela repetida entre capitulos vira uma so).
    janelas: list[dict] = []   # {ch_idx, ch_title, a, b, texto, strong_score}
    vistas: set[tuple[float, float]] = set()
    caps_sem_faixa: list[str] = []
    for ch_k, ch in enumerate(caps):
        faixa = _chapter_range(idx, ch)
        if faixa is None:
            caps_sem_faixa.append(str(ch.get("title") or f"capitulo {ch_k + 1}"))
            continue
        u_start, u_end = faixa
        for a, b in _chapter_windows(u_start, u_end, dur=window_dur, overlap=window_overlap):
            chave = (round(a, 3), round(b, 3))
            if chave in vistas:
                continue
            vistas.add(chave)
            texto = _window_text(idx, a, b, t_min)
            if not texto.strip():
                continue
            if _count_tokens(texto) > MAX_INPUT_TOKENS:
                # reduz a janela pela metade e tenta de novo
                meio = (a + b) / 2
                texto = _window_text(idx, a, meio, t_min)
                if not texto.strip() or _count_tokens(texto) > MAX_INPUT_TOKENS:
                    texto = _window_text(idx, meio, b, t_min)
            strong = sum(_strong_count(ln.split("]", 1)[-1] if "]" in ln else ln) for ln in texto.split("\n"))
            janelas.append({
                "ch_idx": ch_k, "ch_title": ch.get("title", f"capitulo {ch_k + 1}"),
                "a": a, "b": b, "texto": texto, "strong": strong,
            })

    # 2. Primeira passada: so as janelas de maior valor por capitulo (1 voto cada), para ficar
    # dentro do session_limit. Seleciona top_first_pass janelas globalmente (ordenadas por strong).
    MAX_FIRST_PASS = int(ctx.params.get("max_first_pass", 20))
    janelas.sort(key=lambda j: -j["strong"])
    primeiro_passada = janelas[:MAX_FIRST_PASS]

    # Plano de requisicoes ANTES da rede: se nao cabe no orcamento, para sem chamada parcial.
    n_segunda_prev = min(top_per_chapter, len(primeiro_passada)) if second_pass_n > 1 else 0
    n_previstas = len(primeiro_passada) + n_segunda_prev
    budget = getattr(getattr(ctx, "client", None), "budget", None)
    if budget is not None and n_previstas:
        restam = budget.restantes()
        if n_previstas > restam:
            raise SystemExit(f"orçamento insuficiente para o candidate_pool: previstas {n_previstas} requisições "
                             f"({len(primeiro_passada)} na 1ª passada + {n_segunda_prev} na 2ª), restam {restam}; use --session-limit")

    def vote_window(j: dict, models: list[str]) -> tuple[dict, list[dict], str | None]:
        """-> (janela, momentos_validos, erro)."""
        ch = caps[j["ch_idx"]]
        brief = episode_map.brief({"chapters": [{"u_start": ch.get("u_start", ""), "u_end": ch.get("u_end", ""),
                                                  "title": j["ch_title"], "tone": "", "summary": ""}],
                                   "people": [], "brands": [], "tone": "", "candidates": []})
        user = (
            f"# Mapa do episodio (contexto)\n{brief}\n"
            f"## Janela {j['a']:.0f}–{j['b']:.0f}s do capitulo {j['ch_idx'] + 1} «{j['ch_title']}»\n"
            f"{j['texto']}\n"
        )
        try:
            res = ctx.ask("moments_window", "moment_finder", user, _check,
                          models=models, T_MIN=f"{t_min:g}", task=f"janela {j['ch_idx'] + 1} [{j['a']:.0f}-{j['b']:.0f}]")
            raws = res.data.get("moments", [])
            # Garante hook como texto literal da unidade (exige validate_moment): define a partir de hook_uid ou da parte hook.
            for r in raws:
                if not r.get("hook"):
                    hu = r.get("hook_uid")
                    if isinstance(hu, str) and hu in idx.pos:
                        r["hook"] = idx.units[idx.pos[hu]].text.strip()
                    elif r.get("parts"):
                        try:
                            hk = part_indices(idx, r["parts"][0])
                            if hk:
                                r["hook"] = idx.units[hk[0]].text.strip()
                        except (KeyError, ValueError, TypeError):
                            pass
            moments, stats = mllm.ingest(idx, raws, t_min=t_min, min_dur=DUR_MIN, max_dur=DUR_MAX,
                                         top=top_per_chapter, hook_max=HOOK_MAX_S + HOOK_TOL_S)
            # filtra: so momentos totalmente dentro da janela
            dentro: list[dict] = []
            for m in moments:
                i, j2 = idx.span(m["u_start"], m["u_end"])
                if idx.units[i].start >= j["a"] - 1e-6 and idx.units[j2].end <= j["b"] + 1e-6:
                    m["_janela"] = {"ch_idx": j["ch_idx"], "a": j["a"], "b": j["b"]}
                    dentro.append(m)
            return j, dentro, None
        except BudgetExceeded:
            raise  # orcamento estourado vale para a fase inteira; nunca vira "janela sem momento"
        except Exception as e:  # falha de modelo/validacao de uma janela nao derruba as outras (fica registrada)
            return j, [], str(e)[:300]

    resultados: list[tuple[dict, list[dict], str | None]] = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(vote_window, j, [ctx.ranked("moments_window")[0]]) for j in primeiro_passada]
        for fut in as_completed(futs):
            resultados.append(fut.result())

    # 3. Segunda passada: janelas de alto valor recebem N votos.
    resultados.sort(key=lambda r: -r[0]["strong"])
    alto_valor = resultados[:top_per_chapter]
    second_results: list[tuple[dict, list[dict], str | None]] = []
    if second_pass_n > 1 and alto_valor:
        modelos = ctx.ranked("moments_window")
        modelos_n = modelos[:second_pass_n]
        with ThreadPoolExecutor(max_workers=min(4, second_pass_n)) as ex:
            futs = [ex.submit(vote_window, r[0], modelos_n) for r in alto_valor]
            for fut in as_completed(futs):
                second_results.append(fut.result())
        # substitui os resultados de primeira passada das janelas de alto valor pelos da segunda
        av_keys = {id(r[0]) for r in alto_valor}
        resultados = [r for r in resultados if id(r[0]) not in av_keys] + second_results

    # 4. Agrupa candidatos por janela, remove sobreposicoes, ordena por score.
    todos: list[dict] = []
    erros: list[dict] = []
    for j, momentos, erro in resultados:
        if erro:
            erros.append({"janela": f"{j['ch_idx'] + 1} [{j['a']:.0f}-{j['b']:.0f}]", "erro": erro})
        for m in momentos:
            m.pop("_janela", None)
            m["ch_id"] = f"c{j['ch_idx'] + 1:02d}"
            m["ch_title"] = j["ch_title"]
            m["janela"] = {"a": j["a"], "b": j["b"]}
            todos.append(m)

    # Remove sobreposicoes entre candidatos de janelas diferentes (guloso por score).
    scored = []
    span_para_k = {}
    for k, m in enumerate(todos):
        try:
            i, j2 = idx.span(m["u_start"], m["u_end"])
        except (KeyError, ValueError):
            continue
        scored.append((float(m.get("score", 0.0)), i, j2))
        span_para_k[(i, j2)] = k
    chosen = pick_non_overlapping(scored, len(todos))
    escolhidos = {span_para_k[(i, j2)] for _, i, j2 in chosen}
    finais = [todos[k] for k in sorted(escolhidos)]
    for rank, m in enumerate(finais, 1):
        m["id"] = f"cp{rank:03d}"
        m["rank"] = rank

    removidos = len(todos) - len(finais)
    n_falhas = len(erros)
    if resultados and n_falhas == len(resultados):
        status = "erro"
    elif n_falhas:
        status = "parcial"
    else:
        status = "ok"
    if status != "ok":
        clog.warn(f"candidate_pool {status}: {n_falhas} de {len(resultados)} janelas sem resposta", janelas_falhas=n_falhas)

    dt = _t.perf_counter() - t0
    n_segunda = len(second_results)
    clog.step(f"candidate_pool concluído: {len(finais)} candidatos, {len(janelas)} janelas, {n_segunda} segunda-passada")
    clog.metric("phase_duration_s", round(dt, 3), phase="candidate_pool",
                candidatos=len(finais), janelas=len(janelas), segunda_passada=n_segunda)

    # Saída compatível com o crítico: clusters[] com momento, votos, duração, retenção, calor, pré-portão.
    clusters = []
    for m in finais:
        clusters.append({
            "id": m["id"], "rank": m["rank"],
            "votes": 1, "voters": ["candidate_pool"],
            "moment": m,
            "dur": m.get("dur"),
            "retention": {"score": m.get("score", 0.0), "components": {}},
            "heat": m.get("heat"),
            "pregate": {"estado": "limpo", "acoes": [], "anotacoes": []},
            "in_map": True,
            "heuristic": None,
            "score": m.get("score", 0.0),
            "ch_id": m.get("ch_id"),
            "ch_title": m.get("ch_title"),
            "janela": m.get("janela"),
        })
    for c in clusters:
        c["moment"].pop("_janela", None)

    return {"schema": SCHEMA, "version": VERSION, "created": datetime.now().isoformat(timespec="seconds"),
            "candidates": clusters,
            "clusters": clusters,
            "status": status,
            "metrics": {"janelas": len(janelas), "requisicoes": len(resultados) + n_segunda,
                        "janelas_falhas": n_falhas, "removidos": removidos,
                        "capitulos_sem_faixa": caps_sem_faixa,
                        "segunda_passada": n_segunda, "candidatos_brutos": len(todos),
                        "apos_dedupe": len(finais), "erros_janela": n_falhas,
                        "wall_s": round(dt, 3), "erros": erros[:10]}}
