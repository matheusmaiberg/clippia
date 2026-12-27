"""Agente pool: lista de momentos por CÓDIGO, a 0 requisição (substitui o `candidate_pool` por janelas de LLM).
Fontes: (a) fichas `stories[]` do episode_map -> momento montado (gancho `hook.fit_hook`, payoff `payoff_uid`, `fit` ajusta a duração, `pregate.Gate` conserta); (b) heurístico `find_moments(top=K)`.
Fusão por sobreposição >= 50 %: fica a de maior retenção — ficha vence heurístico sobreposto dentro de `FICHA_FUSE_EPS` —, as outras vão para `variantes[]` completas. NUNCA remove: falha objetiva vira risco (`duracao_fora`, `nao_renderizavel`) e o momento segue na lista
(`listados + fundidos == gerados`; `removidos == 0`). IDs `m###` estáveis (sha1 das unidades), persistidos em `runs/<run>/moment_ids.json`.
LACUNAS: capítulo com fala >= 20 s e SEM momento -> 1 chamada `moments_window` com o texto do capítulo (<= 4 000 tokens; acima, 2 metades), 4 em paralelo. Falha -> `lacunas_sem_ia[]`;
sem lacuna = 0 requisição; o plano de pedidos é conferido contra o orçamento ANTES da 1ª chamada. Saída `pool/1`: candidates[], lacunas[], lacunas_sem_ia[], metrics.
"""
from __future__ import annotations

import copy
import hashlib
import math
import re
import time
from collections import Counter
from datetime import datetime

from core import atomicio
from core import log as clog
from core.contracts import DUR_ALVO_PADRAO, DUR_MAX, DUR_MIN, HOOK_MAX_S, HOOK_TOL_S, make_moment, norm, part_indices, parts_duration, validate_moment
from core.viewer_promise import fallback_contract as _vp_fallback_contract, gate as _vp_gate, normalize_context_ok as _vp_normalize_context_ok

from concurrent.futures import ThreadPoolExecutor

from core.llm_budget import BudgetExceeded

from factories.moments import heuristic, llm as mllm

from .. import dimensionamento
from . import episode_map, nota, evidence, fit, hook, pregate, retention, transcricao
from .common import Ctx, played

VERSION = "4"   # RF9.2: split estrutural em ficha contígua > banda (entra no fingerprint; run reusado não pula)
SCHEMA = "pool/1"
PROMPTS: list[str] = []

MIN_FALA_LACUNA_S = 20.0   # capítulo com menos fala que isso não vira lacuna
MAX_INPUT_TOKENS = 4000    # teto de entrada por chamada (~4 caracteres por token); acima disso o capítulo vai em 2 metades
OVERLAP_MIN = 0.5      # fração das unidades tocadas (do menor) em comum para dois momentos serem o mesmo
FICHA_FUSE_EPS = 0.03  # vantagem da ficha na fusão, SÓ intra-sobreposição: Δret <= ε entre ficha e
                       # heurístico sobrepostos fica com a ficha (calibre: Δret=0,026 perdido nos runs
                       # 20261219-185538/194832); sem sobreposição a retenção pura manda, nunca global
HOOK_TOKEN_MIN = 0.8   # fração dos tokens do gancho menor que precisam aparecer no outro NA MESMA ORDEM
HOOK_TOKEN_MINIMO = 3  # gancho com menos de 3 tokens ("Yes", "Right") é ruído, não duplicata: fica fora da regra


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
_MONTAGEM_ROLES = ("setup", "tension", "payoff")
_PRON_RE = re.compile(r"\b(?:he|him|his|she|her|hers)\b", re.I)
# spoiler (guarda de gancho) é texto: dentro da faixa do payoff ou texto contido no payoff — ver `_eh_spoiler`


def _montagem_valida(idx, s: dict, i: int, j: int) -> list[dict] | None:
    """Ranges do corpo propostos pela IA na ficha -> cópias normalizadas ou None (sem montagem válida = comportamento atual).

    Estrutural: lista não vazia, roles setup/tension/payoff, IDs existentes e dentro do span, ordenados e sem
    sobreposição, exatamente um payoff no fim começando no `payoff_uid` com ≤ STORY_TAIL+1 unidades (payoff estreito).
    A duração NÃO é critério aqui (ajuste de escopo: montagem longa segue longa; `duracao_fora` é risco informativo)."""
    mont = s.get("montagem")
    pay = s.get("payoff_uid")
    pk = idx.pos.get(pay) if isinstance(pay, str) else None
    if not isinstance(mont, list) or not mont or pk is None or not i <= pk <= j:
        return None
    rank = {role: n for n, role in enumerate(_MONTAGEM_ROLES)}
    out, prev_end, prev_rank, payoffs = [], -1, -1, []
    for r in mont:
        if not isinstance(r, dict) or r.get("role") not in rank:
            return None
        us, ue = r.get("u_start"), r.get("u_end")
        if us not in idx.pos or ue not in idx.pos:
            return None
        a_, b_ = idx.pos[us], idx.pos[ue]
        if a_ > b_ or a_ < i or b_ > j or a_ <= prev_end or rank[r["role"]] < prev_rank:
            return None
        out.append({"role": r["role"], "u_start": us, "u_end": ue})
        prev_end, prev_rank = b_, rank[r["role"]]
        if r["role"] == "payoff":
            payoffs.append((a_, b_))
    if len(payoffs) != 1 or out[-1]["role"] != "payoff" or payoffs[0][0] != pk or payoffs[0][1] - payoffs[0][0] + 1 > episode_map.STORY_TAIL + 1:
        return None
    return out


def _nao_cortar_valido(idx, s: dict, montagem: list[dict] | None) -> list[str]:
    """`nao_cortar` da ficha conferido pelo código: só uids existentes DENTRO dos ranges da montagem válida,
    sem repetição, no máximo 5. Sem montagem válida, o conjunto permitido cai para o span da ficha
    [u_start, u_end] (mesmo fallback do episode_map): uid dentro do span sobrevive para o fit proteger."""
    raw = s.get("nao_cortar")
    if not isinstance(raw, (list, tuple)):
        return []
    dentro: set[int] = set()
    for r in montagem or []:
        if r.get("u_start") in idx.pos and r.get("u_end") in idx.pos:
            dentro.update(range(idx.pos[r["u_start"]], idx.pos[r["u_end"]] + 1))
    if not dentro and not montagem:
        us, ue = s.get("u_start"), s.get("u_end")
        if us in idx.pos and ue in idx.pos and idx.pos[us] <= idx.pos[ue]:
            dentro = set(range(idx.pos[us], idx.pos[ue] + 1))
    out: list[str] = []
    for u in raw:
        if isinstance(u, str) and u in idx.pos and idx.pos[u] in dentro and u not in out:
            out.append(u)
    return out[:5]


def _payoff_faixa(idx, s: dict, i: int, j: int, montagem: list[dict] | None) -> tuple[int, int] | None:
    """Faixa (1ª, última unidade) do payoff para o guarda de spoiler; None sem payoff próprio (história sem payoff_uid
    segue no comportamento atual: o payoff é a história inteira e todo gancho estaria 'dentro' dele)."""
    if montagem:
        p = next(r for r in montagem if r["role"] == "payoff")
        return idx.pos[p["u_start"]], idx.pos[p["u_end"]]
    pay = s.get("payoff_uid")
    pk = idx.pos.get(pay) if isinstance(pay, str) else None
    if pk is not None and i <= pk <= j and pk > i:
        return pk, j
    return None


def _texto_contido_no_payoff(hook: str, payoff: str) -> bool:
    """Contenção TOTAL ordenada (guarda dura): todos os tokens do gancho como subsequência do payoff.
    Diferente do `_gancho_contido` (0.8, dedupe): bloquear hook aqui exige repetição integral — texto
    parecido (mesma fórmula, outro número) não é spoiler."""
    ta, tb = hook.split(), payoff.split()
    if len(ta) < HOOK_TOKEN_MINIMO or not tb:
        return False
    return _lcs_tokens(ta, tb) >= len(ta)


def _eh_spoiler(idx, k: int | None, payoff_range: tuple[int, int] | None) -> bool:
    """Gancho que já entrega a resposta: dentro da faixa do payoff ou com o texto integralmente
    contido no payoff. Distância em unidades NÃO é spoiler: loop apertado legítimo
    (hook colado no payoff com texto diverso) passa."""
    if payoff_range is None or k is None:
        return False
    lo, hi = payoff_range
    if lo <= k <= hi:
        return True
    return _texto_contido_no_payoff(idx.units[k].text, " ".join(u.text for u in idx.units[lo:hi + 1]))


def _story_raw(idx, s: dict) -> dict | None:
    """Ficha -> momento cru montado (partes hook / setup / payoff). None se a ficha não tem IDs válidos.
    Com `montagem` estruturalmente válida, o corpo são os ranges dela; sem montagem (ou payoff inválido), o
    comportamento de sempre. Guarda de spoiler (RF7): 1ª opção de gancho que não entrega o payoff; nenhuma
    opção boa marca `hook_spoiler` para o `_from_story` seguir contíguo sem cold-open. `nao_cortar` conferido
    viaja no cru para o fit proteger (RF4)."""
    us, ue = s.get("u_start"), s.get("u_end")
    if us not in idx.pos or ue not in idx.pos:
        return None
    i, j = idx.pos[us], idx.pos[ue]
    if j < i:
        return None
    opts = [u for u in (s.get("hook_options") or []) if u in idx.pos and i <= idx.pos[u] <= j]
    montagem = _montagem_valida(idx, s, i, j)
    payoff_range = _payoff_faixa(idx, s, i, j, montagem)
    hk, hook_spoiler = us, False
    if opts:
        escolhida = next((u for u in opts if not _eh_spoiler(idx, idx.pos[u], payoff_range)), None)
        if escolhida is not None:
            hk = escolhida
        else:
            hk, hook_spoiler = opts[0], True
    pay = s.get("payoff_uid")
    pk = idx.pos.get(pay) if isinstance(pay, str) else None
    parts = [{"role": "hook", "u_start": hk, "u_end": hk}]
    if montagem:
        parts += [dict(r) for r in montagem]
    elif pk is not None and i <= pk <= j and pk > i:
        parts.append({"role": "setup", "u_start": us, "u_end": idx.units[pk - 1].uid})
        parts.append({"role": "payoff", "u_start": idx.units[pk].uid, "u_end": ue})
    else:
        parts.append({"role": "payoff", "u_start": us, "u_end": ue})
    return {"parts": parts, "hook_uid": hk, "hook": idx.units[idx.pos[hk]].text.strip(),
            "reason": str(s.get("why") or "")[:300], "category": str(s.get("kind") or "historia"),
            "context_missing": str(s.get("context_missing") or "").strip() or None,  # RF3: a ficha declara; a nota lê
            "montagem": montagem, "nao_cortar": _nao_cortar_valido(idx, s, montagem),
            "hook_spoiler": hook_spoiler, "_payoff_range": payoff_range}


def _banda_params(params: dict) -> tuple[float, float, float]:
    bruto = (params or {}).get("dur_band")
    try:
        lo, hi, alvo = (float(x) for x in bruto)
    except (TypeError, ValueError):
        return (DUR_MIN, DUR_MAX, DUR_ALVO_PADRAO)
    return (lo, hi, alvo)


def _retencao_momento(idx, m: dict, words, params: dict) -> float | None:
    try:
        rcfg = {**retention.DEFAULT_CFG, **(params.get("retention") or {})}
        return float(retention.retention(idx, m, words, rcfg)["score"])
    except Exception:                                    # telemetria nunca derruba o pool
        return None


def _costuras_limpas(idx, parts: list[dict]) -> bool:
    """Cada salto entre ranges do corpo cai em frase completa dos dois lados (`fit._clean`); hook→corpo é cold-open, não é costura."""
    try:
        body = [k for p in parts[1:] for k in part_indices(idx, p)]
    except (KeyError, ValueError, TypeError, IndexError):
        return False
    played_body = set(body)
    return all(k == prev + 1 or fit._clean(idx, k, played_body) for prev, k in zip(body, body[1:]))


def _pronome_orfao(idx, ks: list[int], names: list[str], caps=()) -> bool:
    """Espelho simples do `pronome_sem_dono` do pregate (o pool monta antes de o pregate rodar): pronome nos primeiros
    ~12 s tocados sem pessoa nomeada antes na fala tocada. `caps` = nomes capitalizados detectados nas unidades que a
    montagem dropou (conferidos com caixa, para detritos como 'The' não virarem nome)."""
    lowers = [str(n).lower() for n in names or [] if n]
    cap_list = [str(c) for c in caps or [] if c]
    t, before, seen = 0.0, "", False
    for k in ks:
        u = idx.units[k]
        mm = _PRON_RE.search(u.text)
        if mm and t <= 12.0 and not seen:
            antes = before + " " + u.text[:mm.start()]
            txt = antes.lower()
            nomeado = (any(re.search(r"\b" + re.escape(n) + r"\b", txt) for n in lowers)
                       or any(re.search(r"\b" + re.escape(c) + r"\b", antes) for c in cap_list))
            if not nomeado:
                return True
            seen = True
        elif mm:
            seen = True
        before += " " + u.text
        t += u.dur
    return False


_CAP_STOP = {"The", "A", "An", "And", "But", "So", "Then", "When", "While", "It", "He", "She", "They", "We", "You",
             "This", "That", "These", "Those", "There", "What", "Why", "How", "Yes", "Yeah", "Well", "Oh", "No",
             "Not", "If", "In", "On", "At", "For", "To", "From", "After", "Before", "Now", "Just", "My", "His", "Her"}


def _caps_dropados(idx, ks) -> list[str]:
    """Tokens capitalizados (potenciais nomes de pessoa) nas unidades dropadas — ex.: a unidade que apresentava
    'Maria' saiu na montagem; sem isto o original tambem pareceria orfao (Maria fora dos nomes do mapa) e o
    pronome NOVO da montagem passaria batido."""
    out: list[str] = []
    for k in ks or []:
        if 0 <= k < len(idx.units):
            for tok in re.findall(r"\b[A-Z][a-z]{2,}\b", idx.units[k].text):
                if tok not in _CAP_STOP and tok not in out:
                    out.append(tok)
    return out


def _nomes_da_ficha(s: dict) -> list[str]:
    """Fallback de nomes alem dos do mapa (>=4 letras): `narrator` + `referents[].refers_to` da propria ficha."""
    vals = [str(s.get("narrator") or "")]
    for r in s.get("referents") or []:
        if isinstance(r, dict):
            vals.append(str(r.get("refers_to") or ""))
    out: list[str] = []
    for v in vals:
        for tok in re.findall(r"[A-Za-z']{3,}", v):
            if tok.lower() not in ("the", "and", "who") and tok.lower() not in [x.lower() for x in out]:
                out.append(tok)
    return out


def _orfao_de_momento(idx, m: dict, names: list[str], caps=()) -> bool:
    """Pronome sem dono no roteiro tocado, na régua do pregate (`pronome_sem_dono`, que a nota expõe como
    `pronome_sem_referente`): pessoa nomeada = nomes do mapa + ficha (`names`) ou capitalizado dropado (`caps`),
    não o registro de assets do pré-voo — usar o registro marcaria os dois lados (montagem e original) e
    esconderia o órfão NOVO da montagem."""
    try:
        return _pronome_orfao(idx, played(idx, m), names, caps)
    except Exception:
        return False


def _telemetria_montagem(fonte: str, aceita: bool, dur_antes, dur_depois, ret_antes, ret_depois, montagem_longa: bool = False,
                         banda=None, motivo_rejeicao: str | None = None) -> dict:
    """Espelho das `acoes` do fit para a decisão montagem: fonte, duração e retenção antes (original) / depois (final).
    `montagem_longa`: aceite parcial — encurtou, mas o resultado segue acima do teto da banda da campanha (`banda`)."""
    def _r(v, nd=3):
        return round(float(v), nd) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    delta = round(ret_depois - ret_antes, 3) if isinstance(ret_antes, (int, float)) and isinstance(ret_depois, (int, float)) else None
    na_banda = False
    if banda and isinstance(dur_depois, (int, float)):
        try:
            lo_b, hi_b = float(banda[0]), float(banda[1])
            na_banda = lo_b <= dur_depois <= hi_b
        except (TypeError, ValueError, IndexError):
            na_banda = False
    return {"fonte": fonte, "aceita": bool(aceita), "montagem_longa": bool(montagem_longa),
            "motivo": "montagem_longa" if montagem_longa else None, "motivo_rejeicao": motivo_rejeicao,
            "na_banda": bool(na_banda),
            "dur_antes": _r(dur_antes, 1), "dur_depois": _r(dur_depois, 1),
            "retencao_antes": _r(ret_antes), "retencao_depois": _r(ret_depois), "delta_retencao": delta}


def _sem_cold_open(idx, raw: dict) -> dict | None:
    """Hook imprestável (todos spoiler ou hook_longo) com CORPO aproveitável: mantem o corpo como parts SEM
    cold-open — o hook vira a primeira unidade do corpo (e sai do range dela), preservando setup/tension/payoff
    e a telemetria da montagem. Corpo = montagem válida; sem montagem (referência `m_fb` do aceite), as
    `parts[1:]` do cru original (setup+payoff). None se o corpo degenera (ex.: montagem de uma unidade so de
    payoff): ai o chamador cai no contiguo."""
    mont = raw.get("montagem") or [p for p in (raw.get("parts") or [])[1:] if isinstance(p, dict)]
    if not mont:
        return None
    f_uid = mont[0].get("u_start")
    if f_uid not in idx.pos:
        return None
    f = idx.pos[f_uid]
    rest: list[dict] = []
    for n, r in enumerate(mont):
        a_, b_ = idx.pos[r["u_start"]], idx.pos[r["u_end"]]
        if n == 0:
            if a_ < b_:
                rest.append({"role": r["role"], "u_start": idx.units[a_ + 1].uid, "u_end": r["u_end"]})
        else:
            rest.append(dict(r))
    if not rest or rest[-1].get("role") != "payoff":
        return None
    out = dict(raw)
    out.update(parts=[{"role": "hook", "u_start": f_uid, "u_end": f_uid}] + rest,
               hook_uid=f_uid, hook=idx.units[f].text.strip(), hook_spoiler=False, _sem_cold_open=True)
    return out


def _from_story(idx, s: dict, stories: list[dict], words, params: dict, names: list[str]) -> dict | None:
    raw = _story_raw(idx, s)
    if raw is None:
        return None
    i, j = idx.pos[s["u_start"]], idx.pos[s["u_end"]]

    def _contiguo(info_gancho: dict) -> dict:              # fallback existente: contíguo sem partes (nada some)
        return make_moment(idx, "m000", 0, s["u_start"], s["u_end"], 0.0, idx.units[i].text.strip(), raw["reason"], raw["category"],
                           flags={"gancho": info_gancho}, context_missing=raw.get("context_missing"))

    if raw.get("hook_spoiler"):
        # B2: com montagem válida o corpo fica como parts sem cold-open (hook = 1ª unidade do corpo);
        # so sem montagem (ou corpo degenerado) o spoiler cai no contiguo sem partes, como antes.
        detached = _sem_cold_open(idx, raw) if raw.get("montagem") else None
        if detached is None:
            return _contiguo({"acao": "descartado", "motivo": "hook_spoiler", "hook_uid": raw["hook_uid"],
                              "hook_s": round(idx.units[idx.pos[raw["hook_uid"]]].dur, 2),
                              "aviso": "gancho da ficha entrega o payoff (spoiler); momento contíguo"})
        raw = detached
    alts = story_alts(idx, stories, raw)
    if raw.get("_payoff_range") is not None:               # o fit_hook também não troca para um spoiler
        alts = [u for u in alts if u in idx.pos and not _eh_spoiler(idx, idx.pos[u], raw["_payoff_range"])]
    era_spoiler_detached = bool(raw.get("_sem_cold_open"))   # destacado pelo guarda de spoiler logo acima
    fixed, info = hook.fit_hook(idx, raw, alts)
    if (fixed is None and info.get("motivo") == "hook_longo" and raw.get("montagem")
            and not raw.get("_sem_cold_open")):
        # Forma 2: gancho longo NÃO derruba montagem válida (Dana, run 20261219-185538) — sem cold-open
        # (hook = 1ª unidade do corpo) e o fluxo normal (aceite RF5 + rechecagem pós-fit) decide.
        detached = _sem_cold_open(idx, raw)
        if detached is not None:
            alts2 = story_alts(idx, stories, detached)
            if detached.get("_payoff_range") is not None:
                alts2 = [u for u in alts2 if u in idx.pos and not _eh_spoiler(idx, idx.pos[u], detached["_payoff_range"])]
            fixed2, info2 = hook.fit_hook(idx, detached, alts2)
            if fixed2 is not None:
                raw, fixed = detached, fixed2
                info = {**info2, "aviso": "gancho da ficha não coube (hook_longo); sem cold-open (hook = primeira unidade do corpo)"}
    if fixed is not None and era_spoiler_detached:
        info = {**info, "aviso": "gancho da ficha era spoiler; sem cold-open (hook = primeira unidade do corpo)"}
    if fixed is None:                                      # gancho consumiu a parte / longo demais: segue contíguo, sem partes (nada some)
        return _contiguo({**info, "aviso": "gancho da ficha não coube; momento contíguo"})
    nc = list(raw.get("nao_cortar") or [])
    extra_flags = {"nao_cortar": nc} if nc else {}         # viaja no momento cru: o fit (e o refit do pregate) protege via flags

    def _momento(fx: dict, inf: dict) -> dict:
        return make_moment(idx, "m000", 0, fx["parts"][0]["u_start"], fx["parts"][-1]["u_end"], 0.0, fx["hook"], raw["reason"], raw["category"],
                           flags={"gancho": inf, **extra_flags}, parts=fx["parts"], context_missing=raw.get("context_missing"))

    m = _momento(fixed, info)

    def _fit(m_in: dict) -> tuple[dict, dict]:
        if not params.get("fit_enabled", True):
            return m_in, {"estado": "desligado"}
        # banda da campanha (min, max, alvo): vem dos params da fase (`dur_band`; o mesmo que `pool.banda(ctx)` lê)
        fm, finfo = fit.fit_parts(idx, m_in, words, params.get("fit"), params.get("retention"), names, params.get("t_min", 0.0), banda=params.get("dur_band"))
        if fm is not None and finfo.get("estado") == "ajustado":
            return dict(fm, flags={**(m_in.get("flags") or {}), "fit": {k: v for k, v in finfo.items() if k != "estado"}}), finfo
        return m_in, finfo

    if not raw.get("montagem"):
        m2, _finfo = _fit(m)
        return m2
    # ---- montagem da IA presente: aceite = válida + ESTRITAMENTE mais curta que o original (decisão do usuário:
    # banda é meta no prompt, não gate; acima do teto da campanha segue fonte "montagem", mas sinaliza
    # `montagem_longa` (aceite parcial) e o fit fino decide o resto aparando — rechecado depois do fit (B1).
    _lo, hi_b, _alvo = _banda_params(params)
    banda_tupla = (_lo, hi_b, _alvo)     # banda da campanha normalizada (params dur_band ou contrato global)
    raw_fb = _story_raw(idx, {k: v for k, v in s.items() if k != "montagem"})   # o original de hoje, como referência
    m_fb = None
    if raw_fb is not None and not raw_fb.get("hook_spoiler"):
        alts_fb = story_alts(idx, stories, raw_fb)
        if raw_fb.get("_payoff_range") is not None:
            alts_fb = [u for u in alts_fb if u in idx.pos and not _eh_spoiler(idx, idx.pos[u], raw_fb["_payoff_range"])]
        fixed_fb, info_fb = hook.fit_hook(idx, raw_fb, alts_fb)
        if fixed_fb is not None:
            m_fb = make_moment(idx, "m000", 0, fixed_fb["parts"][0]["u_start"], fixed_fb["parts"][-1]["u_end"], 0.0, fixed_fb["hook"],
                               raw_fb["reason"], raw_fb["category"], flags={"gancho": info_fb, **extra_flags}, parts=fixed_fb["parts"],
                               context_missing=raw_fb.get("context_missing"))
    if m_fb is None and raw_fb is not None:
        # original também sem hook que caiba (hook_longo/spoiler): referência COM parts (setup+payoff do
        # original, sem cold-open) — rejeição da montagem cai nela, não no contíguo do span inteiro.
        detached_fb = _sem_cold_open(idx, raw_fb)
        if detached_fb is not None:
            alts_fb2 = story_alts(idx, stories, detached_fb)
            if detached_fb.get("_payoff_range") is not None:
                alts_fb2 = [u for u in alts_fb2 if u in idx.pos and not _eh_spoiler(idx, idx.pos[u], detached_fb["_payoff_range"])]
            fixed_fb2, info_fb2 = hook.fit_hook(idx, detached_fb, alts_fb2)
            if fixed_fb2 is not None:
                m_fb = make_moment(idx, "m000", 0, fixed_fb2["parts"][0]["u_start"], fixed_fb2["parts"][-1]["u_end"], 0.0, fixed_fb2["hook"],
                                   raw_fb["reason"], raw_fb["category"], flags={"gancho": info_fb2, **extra_flags}, parts=fixed_fb2["parts"],
                                   context_missing=raw_fb.get("context_missing"))
    if m_fb is None:                                       # fallback sem partes: referência é o contíguo do span
        m_fb = make_moment(idx, "m000", 0, s["u_start"], s["u_end"], 0.0, idx.units[i].text.strip(), raw["reason"], raw["category"],
                           flags=dict(extra_flags) or None, context_missing=raw.get("context_missing"))
    dur_antes = m_fb.get("dur")
    ret_antes = _retencao_momento(idx, m_fb, words, params)
    try:
        erros = validate_moment(m, idx, 0.0, 1e9, HOOK_MAX_S + HOOK_TOL_S)   # sem banda: papéis/ordem/duplicatas/hook/história
    except Exception as e:                                 # noqa: BLE001 - aceite vira recusa, nada some
        erros = [str(e)]
    # B1(a): nomes alem dos do mapa — narrator/referents da ficha + capitalizados das unidades que a montagem dropou
    # (sem isto, antecedente fora do mapa marcava os dois lados como orfaos e o orfao NOVO passava).
    try:
        ks_cand = played(idx, m)
        ks_fb = played(idx, m_fb)
    except Exception:                                      # noqa: BLE001 - sem como comparar: recusa a montagem
        ks_cand, ks_fb = [], []
    nomes_todos = list(names or []) + _nomes_da_ficha(s)
    caps_drop = _caps_dropados(idx, sorted(set(ks_fb) - set(ks_cand)))
    encurtou = isinstance(dur_antes, (int, float)) and (m.get("dur") or 1e9) < dur_antes - 1e-9   # estritamente mais curta
    costuras_ok = _costuras_limpas(idx, m.get("parts") or [])
    pronome_novo = _orfao_de_momento(idx, m, nomes_todos, caps_drop) and not _orfao_de_momento(idx, m_fb, nomes_todos, caps_drop)
    motivo_rejeicao: str | None = ("validacao" if erros else None) or (None if costuras_ok else "costura_suja") \
        or (None if encurtou else "nao_encurtou") or ("pronome_orfao_novo" if pronome_novo else None)
    if motivo_rejeicao is None:                            # aceite pre-fit: fit fino apara, e o resultado é RECHECADO (B1b)
        final = m
        finfo_fit: dict = {}
        if (final.get("dur") or 0.0) > hi_b:               # fit fino sobre a montagem: só apara longa; curta NÃO é esticada à força
            final, finfo_fit = _fit(final)
        if finfo_fit.get("estado") == "ajustado":          # o fit mexeu nas partes: pronome/costura do RESULTADO contam
            try:
                ks_final = played(idx, final)
            except Exception:                              # noqa: BLE001
                ks_final = []
            caps_pos = list(dict.fromkeys([*caps_drop, *_caps_dropados(idx, sorted(set(ks_cand) - set(ks_final)))]))
            if not _costuras_limpas(idx, final.get("parts") or []):
                motivo_rejeicao = "costura_suja_pos_fit"
            elif _orfao_de_momento(idx, final, nomes_todos, caps_pos) and not _orfao_de_momento(idx, m_fb, nomes_todos, caps_pos):
                motivo_rejeicao = "pronome_orfao_novo_pos_fit"
        if motivo_rejeicao is None:
            ret_depois = _retencao_momento(idx, final, words, params)
            longa = (final.get("dur") or 0.0) > hi_b       # B3: parcial = acima do TETO da banda da campanha (sem limiar fixo)
            flags = {**(final.get("flags") or {}),
                     "montagem": _telemetria_montagem("montagem", True, dur_antes, final.get("dur"), ret_antes, ret_depois,
                                                      montagem_longa=longa, banda=banda_tupla)}
            if longa:
                flags["montagem_longa"] = True
            return dict(final, flags=flags)
    final, finfo = _fit(m_fb)                              # rejeitou (pre ou pos-fit): cascata de hoje sobre o original
    fonte = "fit" if finfo.get("estado") == "ajustado" else "original"
    ret_depois = finfo.get("retencao_depois") if fonte == "fit" else _retencao_momento(idx, final, words, params)
    return dict(final, flags={**(final.get("flags") or {}),
                              "montagem": _telemetria_montagem(fonte, False, dur_antes, final.get("dur"), ret_antes, ret_depois,
                                                               banda=banda_tupla, motivo_rejeicao=motivo_rejeicao)})


# ------------------------------------------------------------------------------------------------ riscos objetivos
def banda(ctx: Ctx) -> tuple[float, float, float]:
    """Banda de duração da CAMPANHA (min, max, alvo) em segundos.

    O runner injeta `dur_band` nos params da fase (`campaign_cfg.banda_dur`, fonte única); fase sem
    o param (ex.: testes) cai no contrato global — igual à banda padrão de sempre.
    """
    bruto = (getattr(ctx, "params", None) or {}).get("dur_band")
    try:
        lo, hi, alvo = (float(x) for x in bruto)
    except (TypeError, ValueError):
        return (DUR_MIN, DUR_MAX, DUR_ALVO_PADRAO)
    return (lo, hi, alvo)


def _trilha(idx, m: dict, banda_t: tuple[float, float] | None = None) -> str:
    """RF9: trilha do momento pela duração TOCADA (parts somadas; sem parts, `dur`/span) vs a banda:
    dentro = `shorts`, acima = `arco`, abaixo = `curto`. Sem banda = contrato global (25-60).
    Só classifica — a ordenação continua a de sempre (gate > duracao_fora > nota)."""
    lo, hi = banda_t if banda_t else (DUR_MIN, DUR_MAX)
    dur = 0.0
    if m.get("parts"):
        try:
            dur = float(parts_duration(idx, m["parts"]))
        except (KeyError, ValueError, TypeError, IndexError):
            dur = 0.0
    if dur <= 0:                                      # sem parts: span via idx manda; `dur` declarada é só reserva
        try:
            i, j = idx.span(m["u_start"], m["u_end"])
            dur = idx.units[j].end - idx.units[i].start
        except (KeyError, ValueError, TypeError, IndexError, AttributeError):
            try:
                dur = float(m.get("dur") or 0.0)
            except (TypeError, ValueError):
                dur = 0.0
    if dur <= 0:
        return "curto"
    if dur > hi:
        return "arco"
    if dur < lo:
        return "curto"
    return "shorts"


def _signal_context(ctx: Ctx) -> tuple[dict[str, dict] | None, float | None, dict]:
    """Sinais ac?sticos (lazy+cache, config-gated). No-op total quando desligado/indispon?vel.

    Boundary ?nica pool<->sinais: o pool n?o conhece wav/cache/schema; s? consome
    (marks, reacao_weight, evidencia). Nunca bloqueia o pool."""
    try:
        from factories.moments import signals as _sig
    except Exception:
        return None, None, {"ativado": False, "motivo": "import_error"}
    try:
        cfg = _sig.config(ctx.c)
        if not isinstance(cfg, dict):
            cfg = {}
    except Exception as e:
        try:
            clog.warn("pool: config de sinais indispon?vel; seguindo sem sinal", erro=type(e).__name__)
        except Exception:
            pass
        return None, None, {"ativado": False, "motivo": "config_erro", "erro": type(e).__name__}
    config_ativado = bool(cfg.get("ativado"))
    try:
        doc = _sig.load(ctx.c, ctx.episode, ctx.idx)
        if not doc:
            meta = {"ativado": False}
            if config_ativado:
                meta["config_ativado"] = True
                try:
                    meta["motivo"] = "wav_ausente" if not _sig.wav_for(ctx.c, ctx.episode).exists() else "sem_sinal"
                except Exception:
                    meta["motivo"] = "sem_sinal"
            if cfg.get("usar_no_pool"):
                meta["usar_no_pool"] = bool(cfg.get("usar_no_pool"))
            if cfg.get("perfil"):
                meta["perfil"] = cfg.get("perfil")
            return None, None, meta
        raw = _sig.marks(doc)
        marks = raw if isinstance(raw, dict) else {}
        peso = cfg.get("peso_reacao")
        if peso is not None and (isinstance(peso, bool) or not isinstance(peso, (int, float)) or not math.isfinite(float(peso))):
            peso = None
        meta = _sig.describe(doc)
        meta["marks"] = len(marks)
        if peso is not None:
            meta["reacao_weight"] = float(peso)
        meta["usar_no_pool"] = bool(cfg.get("usar_no_pool"))
        if cfg.get("perfil"):
            meta["perfil"] = cfg.get("perfil")
        return marks, peso, meta
    except Exception as e:
        try:
            clog.warn("pool: sinais ac?sticos indispon?veis; seguindo sem sinal", erro=type(e).__name__)
        except Exception:
            pass
        meta = {"ativado": False, "motivo": "erro", "erro": type(e).__name__}
        if config_ativado:
            meta["config_ativado"] = True
        return None, None, meta


_SIGNAL_TOP_N = 10


def _moment_signal(idx, m: dict, marks: dict[str, dict] | None) -> dict | None:
    """Evidência de sinal acústico por momento (telemetria; não altera score/ranking)."""
    if marks is None:
        return None
    try:
        ks = played(idx, m)
    except Exception:
        return {"medido": False, "unidades_marcadas": 0, "n_reacao": 0, "n_grito": 0,
                "excitacao_max": 0.0, "tem_reacao": False}
    n_re = n_gr = marcadas = 0
    exc = 0.0
    for k in ks:
        try:
            mk = marks.get(idx.units[k].uid)
        except Exception:
            continue
        if not isinstance(mk, dict) or not mk:
            continue
        marcadas += 1
        try:
            exc = max(exc, float(mk.get("excitacao") or 0.0))
        except Exception:
            pass
        if mk.get("reacao"):
            n_re += 1
        if mk.get("grito"):
            n_gr += 1
    return {
        "medido": True,
        "unidades_marcadas": marcadas,
        "n_reacao": n_re,
        "n_grito": n_gr,
        "excitacao_max": round(exc, 4),
        "tem_reacao": (n_re + n_gr) > 0,
    }


_HOOK_CTX_CODES = frozenset({
    "pronome_sem_dono", "pronome_sem_referente", "referente_ambiguo",
    "contexto_faltando", "abertura_host_cta", "gancho_fora_da_janela",
})


def _hook_context_ok(it: dict) -> bool:
    """Gate Fase 4: reação só ganha prioridade com hook/contexto minimamente ok."""
    pg = it.get("pregate") or {}
    if pg.get("estado") == "descartado":
        return False
    for a in pg.get("anotacoes") or []:
        if a.get("code") in _HOOK_CTX_CODES:
            return False
    for r in it.get("code_risks") or []:
        if r.get("code") in _HOOK_CTX_CODES:
            return False
    m = it.get("moment") or {}
    if not str(m.get("hook") or "").strip():
        return False
    return True


def _reaction_tiebreak(idx, m: dict, marks: dict[str, dict] | None) -> tuple[float, int]:
    """Tiebreaker leve (Fase 3): só desempata; nunca substitui retenção."""
    if not marks:
        return (0.0, 0)
    try:
        ks = played(idx, m)
    except Exception:
        return (0.0, 0)
    exc = 0.0
    n = 0
    for k in ks:
        try:
            mk = marks.get(idx.units[k].uid)
        except Exception:
            continue
        if not isinstance(mk, dict):
            continue
        try:
            exc = max(exc, float(mk.get("excitacao") or 0.0))
        except Exception:
            pass
        if mk.get("reacao"):
            n += 1
        if mk.get("grito"):
            n += 1
    return (round(exc, 4), n)


def _reaction_priority(it: dict, idx, marks: dict[str, dict] | None, usar_no_pool: bool) -> tuple[float, int]:
    """Prioridade de reação para desempate (Fase 3), bloqueada sem hook/contexto (Fase 4)."""
    if not usar_no_pool or not marks:
        return (0.0, 0)
    tb = _reaction_tiebreak(idx, it.get("moment") or {}, marks)
    if tb == (0.0, 0):
        return tb
    if not _hook_context_ok(it):
        return (0.0, 0)
    return tb


def _signal_observability(cands: list[dict], sig_marks: dict[str, dict] | None, top_n: int = _SIGNAL_TOP_N) -> dict:
    """Métricas comparáveis de impacto do sinal (telemetria; não altera seleção/score)."""
    units_com_reacao = None
    if sig_marks is not None:
        units_com_reacao = sum(1 for mk in sig_marks.values() if isinstance(mk, dict) and mk.get("reacao"))
    top = cands[:max(top_n, 0)]
    exc_vals: list[float] = []
    n_reacao_top = None
    if sig_marks is not None:
        n_reacao_top = 0
        for c in top:
            sm = c.get("sinais")
            if not isinstance(sm, dict):
                continue
            if sm.get("tem_reacao"):
                n_reacao_top += 1
            if sm.get("medido"):
                try:
                    exc_vals.append(float(sm.get("excitacao_max") or 0.0))
                except Exception:
                    pass
    heur = [c for c in cands if c.get("origem") == "heuristico"]
    medido = sig_marks is not None
    heur_com_reacao = sum(1 for c in heur if isinstance(c.get("sinais"), dict) and c["sinais"].get("tem_reacao")) if medido else None
    # "influenciou candidatos": sinal foi passado ao heurístico E houve material (reação/excitação) em candidato heurístico.
    influenciou = False
    if sig_marks:
        for c in heur:
            sm = c.get("sinais")
            if not isinstance(sm, dict):
                continue
            if sm.get("tem_reacao"):
                influenciou = True
                break
            try:
                if float(sm.get("excitacao_max") or 0.0) > 0.0:
                    influenciou = True
                    break
            except Exception:
                continue
    reacao_sem_contexto = None
    total_com_reacao = None
    falso_positivo_ruido = None
    elegiveis_tiebreak = None
    if medido:
        total_com_reacao = sum(1 for c in cands if isinstance(c.get("sinais"), dict) and c["sinais"].get("tem_reacao"))
        reacao_sem_contexto = sum(1 for c in cands if isinstance(c.get("sinais"), dict) and c["sinais"].get("reacao_sem_contexto"))
        elegiveis_tiebreak = sum(1 for c in cands if isinstance(c.get("sinais"), dict) and c["sinais"].get("tem_reacao") and c["sinais"].get("contexto_ok"))
        falso_positivo_ruido = {
            "reacao_sem_contexto": reacao_sem_contexto,
            "total_com_reacao": total_com_reacao,
            "taxa": round(reacao_sem_contexto / total_com_reacao, 4) if total_com_reacao else None,
        }
    return {
        "units_com_reacao": units_com_reacao,
        "top_n": top_n,
        "n_reacao_topN": n_reacao_top,
        "excitacao_media_topN": round(sum(exc_vals) / len(exc_vals), 4) if exc_vals else None,
        "sinal_influenciou_candidatos": influenciou,
        "candidatos_heuristicos_com_reacao": heur_com_reacao,
        "candidatos_heuristicos_total": len(heur),
        "candidatos_com_reacao_total": sum(1 for c in cands if isinstance(c.get("sinais"), dict) and c["sinais"].get("tem_reacao")) if medido else None,
        "categoria_reacao_heuristicos": sum(1 for c in heur if ((c.get("moment") or {}).get("category") == "reacao")),
        "reacao_sem_contexto_topN": sum(1 for c in top if isinstance(c.get("sinais"), dict) and c["sinais"].get("reacao_sem_contexto")) if medido else None,
        "reacao_sem_contexto_total": reacao_sem_contexto,
        "elegiveis_tiebreak": elegiveis_tiebreak,
        "falso_positivo_ruido": falso_positivo_ruido,
    }


def objective_risks(ctx: Ctx, m: dict, health: dict | None = None, words: list[dict] | None = None) -> list[dict]:
    """Falha objetiva medida pelo código -> risco (nunca remove)."""
    out: list[dict] = []
    lo, hi, _alvo = banda(ctx)
    try:
        errs = validate_moment(m, ctx.idx, lo, hi, HOOK_MAX_S + HOOK_TOL_S)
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
    out += transcricao.riscos(m, ctx.idx, health=health, words=words)
    return out


def _payoff_text(idx, m: dict) -> str:
    """Texto do payoff (proxy para checagem de alinhamento da promessa)."""
    parts = m.get("parts") or []
    payoff = [p for p in parts if p.get("role") == "payoff"]
    if payoff:
        try:
            ks = [k for p in payoff for k in part_indices(idx, p)]
            return " ".join(idx.units[k].text for k in ks).strip()
        except (KeyError, ValueError, TypeError, IndexError):
            return ""
    try:
        i, j = idx.span(m["u_start"], m["u_end"])
        tail = max(i, j - max(1, (j - i + 1) // 3) + 1)
        return " ".join(idx.units[k].text for k in range(tail, j + 1)).strip()
    except (KeyError, ValueError, TypeError):
        return ""


def viewer_promise(idx, m: dict, code_risks: list[dict] | None = None) -> dict:
    """Contrato de promessa do viewer (deterministico; reusa core.viewer_promise).

    Preenche campos faltantes por fallback (compat com LLM antigo/sem contrato) e
    avalia o gate sobre o contrato efetivo.
    """
    opening = str(m.get("hook") or "").strip()
    overlay = m.get("overlay") or []
    overlay_text = " / ".join(str(x) for x in overlay) if isinstance(overlay, list) else str(overlay)
    payoff = _payoff_text(idx, m)
    data = _vp_fallback_contract(m, opening_text=opening, payoff_text=payoff, overlay_text=overlay_text, code_risks=code_risks)
    ctx = _vp_normalize_context_ok(data.get("context_ok"))
    res = _vp_gate(data, opening_text=opening, payoff_text=payoff, overlay_text=overlay_text)
    reason_codes: list[str] = []
    for f in res.get("findings") or []:
        if f.get("nivel") == "ERRO":
            code = str(f.get("codigo") or "")
            if code and code not in reason_codes:
                reason_codes.append(code)
    if res.get("contract_errors") and "contrato_invalido" not in reason_codes:
        reason_codes.append("contrato_invalido")
    if ctx["ok"] is not True and not reason_codes:
        reason_codes.append("contexto_faltando")
    # Avisos do gate via superficie decide() (avisos F2): AVISOs nao bloqueiam o
    # lote, mas ficam registrados no gate em vez de se perderem na borda do pool.
    from core.findings import decide as _decide, to_preflight_dict as _to_pf
    _dec = _decide(res.get("findings") or [], mode="preflight_only", domain="swarm")
    return {
        "viewer_effect": data.get("viewer_effect"),
        "promise_1s": data.get("promise_1s"),
        "payoff_proof": data.get("payoff_proof"),
        "context_ok": ctx["ok"],
        "context_note": ctx["note"],
        "gate": {
            "pass": res["status"] == "pass",
            "status": res["status"],
            "reason_codes": reason_codes,
            "reasons": res.get("reasons") or [],
            "warnings": [_to_pf(f) for f in _dec.warnings],
        },
    }


# ------------------------------------------------------------------------------------------------ fusão e IDs
def _played_set(idx, m: dict) -> set[int]:
    try:
        return set(played(idx, m))
    except (KeyError, ValueError, TypeError):
        return set()


def fuse(idx, items: list[dict], *, sig_marks: dict[str, dict] | None = None, usar_no_pool: bool = False) -> tuple[list[dict], int]:
    """Guloso por retenção: sobreposição >= OVERLAP_MIN vira variante do que já ficou. -> (mantidos, fundidos).
    Forma 1: ficha atrás de heurístico SOBREPOSTO com Δret <= FICHA_FUSE_EPS sobe para antes dele na ordem
    (empate dentro de ε fica com a ficha) — só intra-sobreposição; fora dela (ou Δret > ε) nada muda."""
    def _k(it):
        ret = -_ret_val(it)
        if not usar_no_pool or not sig_marks:
            return (ret, it["origem"] != "ficha")
        exc, n = _reaction_priority(it, idx, sig_marks, usar_no_pool)
        return (ret, -exc, -n, it["origem"] != "ficha")

    def _sobrepoe(a, b):
        return bool(a["_set"] and b["_set"]) and len(a["_set"] & b["_set"]) / max(min(len(a["_set"]), len(b["_set"])), 1) >= OVERLAP_MIN

    order = sorted(items, key=_k)
    for it in list(order):                                   # ε intra-sobreposição: ajuste local na ordem gulosa
        if it["origem"] != "ficha":
            continue
        pos = next(n for n, x in enumerate(order) if x is it)
        alvo = next((n for n, x in enumerate(order[:pos])
                     if x["origem"] == "heuristico" and _sobrepoe(x, it)
                     and 0.0 <= _ret_val(x) - _ret_val(it) <= FICHA_FUSE_EPS + 1e-9), None)
        if alvo is not None:
            order.pop(pos)
            order.insert(alvo, it)
    kept: list[dict] = []
    fundidos = 0
    for it in order:
        for k in kept:
            if _sobrepoe(it, k):
                mom_v = it["moment"]                         # variante completa: parts + telemetria da montagem
                _vf = (mom_v.get("flags") or {})   # RF9.2/I2: proveniência do split sobrevive na variante (beat absorvido continua rastreável)
                k["variantes"].append({"origem": it["origem"], "u_start": mom_v["u_start"], "u_end": mom_v["u_end"],
                                       "hook": mom_v.get("hook", ""), "retention": it["retention"]["score"],
                                       "parts": copy.deepcopy(mom_v.get("parts")),
                                       "flags": {"montagem": copy.deepcopy(_vf.get("montagem")),
                                                 **{kk: copy.deepcopy(_vf[kk]) for kk in ("split_resgate", "split_fronteira", "parent_span") if kk in _vf}}})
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


# ------------------------------------------------------------------------------------------------ ganchos repetidos
def _chave_gancho(it: dict) -> str:
    """Gancho normalizado para comparar o texto sem maiúsculas nem pontuação."""
    return norm(str((it.get("moment") or {}).get("hook") or ""))


def _lcs_tokens(a: list[str], b: list[str]) -> int:
    """Maior sequência comum aos dois ganchos, na ordem em que aparece (subsequência ordenada)."""
    linha = [0] * (len(b) + 1)
    for ta in a:
        diag = 0
        for j, tb in enumerate(b, 1):
            anterior = linha[j]
            if ta == tb:
                linha[j] = diag + 1
            elif linha[j - 1] > linha[j]:
                linha[j] = linha[j - 1]
            diag = anterior
    return linha[-1]


def _gancho_contido(a: str, b: str) -> bool:
    """Dois ganchos são equivalentes quando são iguais ou os tokens do menor aparecem no maior como
    subsequência ORDENADA, cobrindo >= HOOK_TOKEN_MIN dos tokens do menor.
    Ordem importa: os mesmos tokens fora de ordem NÃO são duplicata (crédito do programa x fala).
    Gancho com menos de HOOK_TOKEN_MINIMO tokens não entra na regra (igualdade também)."""
    if not a or not b:
        return False
    ta, tb = a.split(), b.split()
    if len(ta) > len(tb):
        ta, tb = tb, ta
    if len(ta) < HOOK_TOKEN_MINIMO:
        return False
    if a == b:
        return True
    comuns = sum((Counter(ta) & Counter(tb)).values())      # pré-filtro barato: sem multiconjunto suficiente, nem calcula ordem
    if comuns / len(ta) < HOOK_TOKEN_MIN:
        return False
    return _lcs_tokens(ta, tb) / len(ta) >= HOOK_TOKEN_MIN


def _anotar_gancho_duplicado(it: dict, id_irmao: str) -> None:
    """Acrescenta o risco de gancho repetido, citando o id do irmão."""
    detail = f"Gancho repetido com o momento {id_irmao}."
    riscos = it.setdefault("code_risks", [])
    if not any(r.get("code") == "gancho_duplicado" and r.get("detail") == detail for r in riscos):
        riscos.append({"code": "gancho_duplicado", "detail": detail, "source": "codigo"})


def anotar_ganchos_duplicados(items: list[dict]) -> None:
    """Anota os dois lados de cada gancho repetido; não funde, remove nem reordena os momentos."""
    chaves = [_chave_gancho(it) for it in items]
    for i, a in enumerate(chaves):
        if not a:
            continue
        for j in range(i + 1, len(items)):
            b = chaves[j]
            if b and _gancho_contido(a, b):
                _anotar_gancho_duplicado(items[i], str(items[j].get("id") or ""))
                _anotar_gancho_duplicado(items[j], str(items[i].get("id") or ""))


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


GAP_TEMPORAL_MIN_S = 180.0   # RF8: trecho descoberto com >= 180 s de fala e zero candidates vira lacuna de LLM


def find_temporal_gaps(ctx: Ctx, chs: list[dict], cands: list[dict], ja: list[dict]) -> list[dict]:
    """RF8: lacuna por cobertura temporal. A lacuna por capítulo (find_gaps) não enxerga cauda descoberta
    DENTRO de capítulo coberto — no Howard ep5 NEW, `capitulos_cobertos=7/7` com `lacunas=0` escondia um
    deserto de 421 s (3010–3431 s) sem nenhum candidate. Aqui: união dos intervalos dos kept MENOS os
    ranges das lacunas de capítulo (`ja`) — subtrair (não descartar o trecho que encosta nela) preserva a
    cauda fora do capítulo; o pedaço restante com >= 180 s de FALA (soma das durações das units) vira
    lacuna com ch_idx/ch_id do capítulo de sobreposição majoritária."""
    t_min = float(ctx.params.get("t_min", 0.0))
    idx = ctx.idx
    if not idx.units:
        return []
    lo = min(float(u.start) for u in idx.units)
    hi = max(float(u.end) for u in idx.units)
    ivs = sorted((float(m["start"]), float(m["end"])) for c in cands
                 if isinstance((m := c.get("moment") or {}), dict)
                 and isinstance(m.get("start"), (int, float)) and isinstance(m.get("end"), (int, float))
                 and m["end"] > m["start"])
    desc = []
    ponta = lo
    for a, b in ivs:
        if a > ponta:
            desc.append((ponta, a))
        ponta = max(ponta, b)
    if ponta < hi:
        desc.append((ponta, hi))
    for g in ja:    # subtrai os ranges de lacuna de capítulo: a parte coberta por ela não repete a chamada
        ga, gb = float(g["start"]), float(g["end"])
        novo = []
        for a, b in desc:
            if gb <= a or ga >= b:
                novo.append((a, b))
                continue
            if ga > a:
                novo.append((a, ga))
            if gb < b:
                novo.append((gb, b))
        desc = novo
    out = []
    for a, b in desc:
        fala = sum(u.end - u.start for u in idx.units if a <= u.start < b and u.start >= t_min)
        if fala < GAP_TEMPORAL_MIN_S:
            continue
        best_k, best_ov = None, 0.0
        for k, ch in enumerate(chs):
            ov = min(b, float(ch["end"])) - max(a, float(ch["start"]))
            if ov > best_ov:
                best_k, best_ov = k, ov
        if best_k is None:
            continue
        out.append({"ch_idx": best_k, "ch_id": f"c{best_k + 1:02d}", "title": chs[best_k].get("title"),
                    "start": a, "end": b, "fala_s": round(fala, 1), "gap_tipo": "temporal"})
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
            fm, finfo = fit.fit_parts(idx, fixed, words, ctx.params.get("fit"), ctx.params.get("retention"), names, ctx.params.get("t_min", 0.0), banda=banda(ctx))
            if fm is not None and finfo.get("estado") == "ajustado":
                fixed = dict(fm)
        out.append(fixed)
    return out


def _reparar_gap(idx, r: dict, a: float, b: float) -> tuple[dict | None, list[str]]:
    """Conserto POR CÓDIGO de um momento cru da lacuna, antes de validar (nada some por falha objetiva): unidade repetida entre partes -> `drop` na parte posterior;
    unidade fora do pedaço [a, b] -> `drop` (contíguo: apara as pontas). -> (momento | None se não sobra unidade alguma, ações aplicadas)."""
    acoes: list[str] = []
    dentro = lambda k: idx.units[k].start >= a - 1e-6 and idx.units[k].end <= b + 1e-6    # noqa: E731
    try:
        if r.get("parts"):
            vistos: set[int] = set()
            novas = []
            for p in r["parts"]:
                ks = part_indices(idx, p)
                rep = [k for k in ks if k in vistos]
                fora = [k for k in ks if k not in vistos and not dentro(k)]
                if rep:
                    acoes.append(f"unidade repetida entre partes: {len(rep)} em {p.get('role')}")
                if fora:
                    acoes.append(f"{len(fora)} unidade(s) fora da faixa do capítulo em {p.get('role')}")
                vistos |= set(ks)
                if len(rep) + len(fora) == len(ks):
                    continue                                                  # a parte inteira caiu
                q = dict(p)
                if rep or fora:
                    q["drop"] = sorted(set(p.get("drop") or []) | {idx.units[k].uid for k in rep + fora}, key=lambda u: idx.pos[u])
                novas.append(q)
            return ({**r, "parts": novas} if novas else None), acoes
        i, j = idx.span(r["u_start"], r["u_end"])
        ks = [k for k in range(i, j + 1) if dentro(k)]
        if not ks:
            return None, acoes
        if (ks[0], ks[-1]) != (i, j):
            acoes.append("aparado à faixa do capítulo")
        return {**r, "u_start": idx.units[ks[0]].uid, "u_end": idx.units[ks[-1]].uid}, acoes
    except (KeyError, ValueError, TypeError, IndexError, AttributeError):
        return None, acoes


def _split_contiguo(idx, m: dict, lo: float, hi: float) -> list[dict]:
    """RF9/RF9.1: bloco CONTÍGUO (sem parts) acima da banda vindo do resgate -> beats dentro da banda.
    Fronteiras: frase ([.?!] no fim da unidade) primeiro; se inviável ou >5 beats, fronteira de
    UNIDADE (chunk ~12s — plataforma sem pontuação; split_fronteira="chunk").
    Partição por DP de mínimo de beats: cada beat em [lo, hi]; sem partição viável devolve o bloco
    inteiro sinalizado `sem_particao_dp` (trilha arco). O pai NÃO volta à lista: quem divide não
    disputa fusão com os beats (só `parent_span` nos filhos). Corte só em unidade inteira."""
    if m.get("parts"):
        return [m]
    try:
        i, j = idx.span(m["u_start"], m["u_end"])
    except (KeyError, ValueError, TypeError, IndexError, AttributeError):
        return [m]
    if idx.units[j].end - idx.units[i].start <= hi:
        return [m]
    def _particao(fronteiras: list[int]) -> list[tuple[int, int]] | None:
        """DP de MÍNIMO de beats (retroativo): minBeats[a] = menor nº de beats do sufixo a..j."""
        if not fronteiras or fronteiras[-1] != j:
            return None
        starts = [i] + [f + 1 for f in fronteiras[:-1]]
        INF = float("inf")
        minb: dict[int, float] = {j + 1: 0}
        prox: dict[int, int] = {}
        for a in reversed(starts):
            melhor, melhor_f = INF, None
            for f in fronteiras:
                if f < a:
                    continue
                d = idx.units[f].end - idx.units[a].start
                if d > hi:
                    break
                if d >= lo and f + 1 in minb and minb[f + 1] + 1 < melhor:
                    melhor, melhor_f = minb[f + 1] + 1, f
            if melhor_f is not None:
                minb[a] = melhor
                prox[a] = melhor_f
        if i not in minb:
            return None
        out: list[tuple[int, int]] = []
        a = i
        while a <= j:
            f = prox[a]
            out.append((a, f))
            a = f + 1
        return out

    fronteiras_frase = [k for k in range(i, j + 1) if fit.END.search(idx.units[k].text)]
    beats = _particao(fronteiras_frase) if fronteiras_frase else None
    modo = "frase"
    if beats is None or not (2 <= len(beats) <= 5):
        # RF9.1: frase inviável (esparsa) ou >5 beats -> chunk (plataforma sem pontuação)
        beats, modo = _particao(list(range(i, j + 1))), "chunk"
    if beats is None or not (2 <= len(beats) <= 5):
        m["flags"] = {**(m.get("flags") or {}), "split_resgate": "sem_particao_dp"}
        return [m]
    out = []
    for n, (x, y) in enumerate(beats):
        bm = dict(m)
        bm["u_start"], bm["u_end"] = idx.units[x].uid, idx.units[y].uid
        bm["start"] = float(idx.units[x].start)
        bm["end"] = float(idx.units[y].end)
        bm["dur"] = round(bm["end"] - bm["start"], 3)
        # hook do pai só vale se literal DENTRO do beat; senão o beat ganha a 1ª unidade (fix revisão RF9)
        hook_pai = str(m.get("hook") or "")
        texto_beat = norm(" ".join(idx.units[k].text for k in range(x, y + 1)))
        bm["hook"] = hook_pai if hook_pai and norm(hook_pai) in texto_beat else idx.units[x].text.strip()
        bm["flags"] = {**(m.get("flags") or {}),
                       "split_resgate": f"beat {n + 1}/{len(beats)} do bloco contíguo de {round(idx.units[j].end - idx.units[i].start, 1)}s",
                       "split_fronteira": modo,   # RF9.1: "frase" | "chunk"
                       "parent_span": [idx.units[i].uid, idx.units[j].uid]}
        out.append(bm)
    return out


def _expandir_split_estrutural(idx, brutos: list, lo: float, hi: float) -> tuple[list, dict]:
    """RF9.2: fronteira ESTRUTURAL do split aplicada às FICHAS (assinado) — momento contíguo sem parts
    com span > hi vira beats via `_split_contiguo` (pai fora, `sem_particao_dp` mantém o bloco).
    Heurístico FORA por construção (origem != "ficha" nunca entra: já nasce em banda).
    -> (brutos expandidos, {"split_tentativas_ficha": N, "split_sem_particao_ficha": N}) p/ métrica honesta (I1)."""
    out: list = []
    tentativas = sem_particao = 0
    for origem, m in brutos:
        if origem == "ficha" and not m.get("parts"):
            try:
                i, j = idx.span(m["u_start"], m["u_end"])
                if idx.units[j].end - idx.units[i].start > hi:
                    tentativas += 1
                    beats = _split_contiguo(idx, m, lo, hi)
                    if len(beats) == 1 and (beats[0].get("flags") or {}).get("split_resgate") == "sem_particao_dp":
                        sem_particao += 1
                    out += [(origem, b) for b in beats]
                    continue
            except (KeyError, ValueError, TypeError, IndexError, AttributeError):
                pass
        out.append((origem, m))
    return out, {"split_tentativas_ficha": tentativas, "split_sem_particao_ficha": sem_particao}


def _montar_gap(idx, r: dict, stats: dict) -> dict | None:
    """Momento cru -> momento do pool SEM validar duração/gancho (isso vira risco em `objective_risks`). None só sem unidade válida. Gancho falado longo demais: vira contíguo."""
    try:
        parts = r.get("parts")
        hook_txt = str(r.get("hook") or "")
        aviso = None
        if parts:
            ks = [k for p in parts for k in part_indices(idx, p)]
            if not ks:
                return None
            if parts[0].get("role") == "hook" and parts_duration(idx, parts[:1]) > HOOK_MAX_S + HOOK_TOL_S:
                parts, aviso = None, "gancho falado longo demais; momento contíguo"      # mesma saída das fichas (`_from_story`)
            u_s, u_e = idx.units[min(ks)].uid, idx.units[max(ks)].uid
        else:
            u_s, u_e = r["u_start"], r["u_end"]
            idx.span(u_s, u_e)
        i, j = idx.span(u_s, u_e)
        texto = " ".join(idx.units[k].text for k in (part_indices(idx, parts[0]) if parts else range(i, j + 1)))
        if not hook_txt or aviso or norm(hook_txt) not in norm(texto):
            hook_txt = (idx.units[part_indices(idx, parts[0])[0]] if parts else idx.units[i]).text.strip()
        title = str(r.get("title", ""))
        m = make_moment(idx, "m000", 0, u_s, u_e, 0.0, hook_txt, str(r.get("reason", "")), str(r.get("category", "outro")),
                        flags={"gancho": {"aviso": aviso}} if aviso else None, parts=parts, overlay=mllm._clean_overlay(r.get("overlay"), stats),
                        title="" if mllm.CJK.search(title) else title[:90], sense_check=str(r.get("sense_check", "")))
        from core.viewer_promise import extract_contract_fields
        contract = extract_contract_fields(r)
        if contract:
            m.update(contract)
        return m
    except (KeyError, ValueError, TypeError, IndexError, AttributeError):
        return None


def _ingest_gap(ctx: Ctx, raws: list, a: float, b: float, stories, words, names) -> tuple[list[dict], dict]:
    """Falha objetiva de um momento de lacuna (unidade repetida, gancho longo, fora da faixa, duração) é CONSERTADA por código ou vira risco anotado; só momento sem unidade
    válida alguma fica de fora. Momento que já passa na validação normal sai igual a antes."""
    idx = ctx.idx
    t_min = float(ctx.params.get("t_min", 0.0))
    lo, hi, _alvo = banda(ctx)
    stats = {"overlay_invalido": 0, "reparados": 0, "anotados": 0, "sem_unidade": 0, "truncados": 0, "erros": []}
    out: list[dict] = []
    for r in raws:
        if not isinstance(r, dict):
            stats["sem_unidade"] += 1
            stats["erros"].append("momento malformado (não é objeto)")
            continue
        rep, acoes = _reparar_gap(idx, dict(r), a, b)
        if rep is None:
            stats["sem_unidade"] += 1
            stats["erros"].append("sem unidade válida dentro da faixa do capítulo")
            continue
        pr = _prepare_raws(ctx, [rep], stories, words, names)[0]
        ms, st = mllm.ingest(idx, [pr], t_min=t_min, min_dur=lo, max_dur=hi, top=1, hook_max=HOOK_MAX_S + HOOK_TOL_S)
        if ms and not acoes:
            out.append(ms[0])
            continue
        m = ms[0] if ms else _montar_gap(idx, pr, stats)
        if m is None:
            stats["sem_unidade"] += 1
            stats["erros"].append("sem unidade válida")
            continue
        stats["reparados" if ms else "anotados"] += 1
        m["flags"] = {**(m.get("flags") or {}), "reparo_lacuna": acoes + ([] if ms else (st.get("erros") or [])[:2])}
        out.append(m)
    # RF9.1: o teto de 5 conta RAWS (promessas por lacuna), não a saída — um bloco dividido
    # (2-4 beats) não pode estrangular os raws seguintes da mesma lacuna a ponto de sumir
    # com o bloco inteiro (reteste Howard: m200 dividido foi cortado pelo teto de saída).
    # O desempate dentro do teto continua sendo a ordem do modelo + a fusão/nota depois.
    recebidos = len([x for x in out])
    stats["truncados"] = max(0, recebidos - 5)
    kept: list[dict] = []
    for m in out[:5]:
        kept += _split_contiguo(idx, m, lo, hi)   # beats do pai; pai não volta à fusão
    return kept, stats


def _ask_gap(ctx: Ctx, gap: dict, a: float, b: float, texto: str, mp: dict, stories: list[dict], words, names: list[str]) -> tuple[list[dict], str | None, int]:
    """1 chamada por pedaço. -> (momentos, erro, truncados). BudgetExceeded sobe; qualquer outra falha vira anotação. Momento com falha objetiva entra na lista (consertado ou com risco)."""
    t_min = float(ctx.params.get("t_min", 0.0))
    brief = episode_map.brief({"chapters": [{"u_start": "", "u_end": "", "title": gap["title"] or "", "tone": "", "summary": ""}],
                               "people": mp.get("people") or [], "brands": mp.get("brands") or [], "tone": mp.get("tone") or "", "candidates": []})
    _rotulo = "Trecho descoberto" if gap.get("gap_tipo") == "temporal" else "Capítulo"
    user = f"# Mapa do episodio (contexto)\n{brief}\n## {_rotulo} {gap['ch_idx'] + 1} «{gap['title']}» ({a:.0f}–{b:.0f}s)\n{texto}\n"
    try:
        res = ctx.ask("moments_window", "moment_finder", user, _check, T_MIN=f"{t_min:g}", CH_IDX=gap["ch_idx"] + 1,
                      CAP_START=f"{gap['start']:.0f}", CAP_END=f"{gap['end']:.0f}", WINDOW_START=f"{a:.0f}", WINDOW_END=f"{b:.0f}",
                      task=f"lacuna {gap['ch_id']} [{a:.0f}-{b:.0f}]")
        dentro, stats = _ingest_gap(ctx, res.data.get("moments", []), a, b, stories, words, names)
        trunc = int(stats.get("truncados") or 0)
        if not dentro:
            return [], f"nenhum momento com unidade válida na resposta ({'; '.join(stats.get('erros') or [])[:200] or 'resposta vazia'})", trunc
        return dentro, None, trunc
    except BudgetExceeded:
        raise
    except Exception as e:
        return [], f"{type(e).__name__}: {str(e)[:260]}", 0


def _check_budget(ctx: Ctx, n: int) -> None:
    budget = getattr(getattr(ctx, "client", None), "budget", None)
    if budget is None or not n or not hasattr(budget, "restantes"):
        return
    restam = budget.restantes()
    if n > restam:
        raise SystemExit(f"orçamento insuficiente para as lacunas do pool: previstas {n} requisições, restam {restam}; use --session-limit")


def _budget_restantes(ctx: Ctx) -> int | None:
    """Requisições restantes no orçamento da sessão; None = sem orçamento checável (pede tudo)."""
    budget = getattr(getattr(ctx, "client", None), "budget", None)
    if budget is None or not hasattr(budget, "restantes"):
        return None
    return budget.restantes()


GAP_TEMPORAL_MAX_PEDIDOS = 4   # teto de pedidos de lacuna temporal (prioridade abaixo das de capítulo)


# ------------------------------------------------------------------------------------------------ run
def _ret_val(it: dict) -> float:
    """Score de retenção p/ ORDENAÇÃO/fusão: numérico vale ele; `None` (não medida, L3) vale 0 — o campo
    guardado continua `None` (ausente ≠ 0); só a chave de ordenação trata como 0, como `nota.ordenar`."""
    v = (it.get("retention") or {}).get("score") if isinstance(it, dict) else None
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0


def _item(ctx: Ctx, gate, origem: str, m: dict, words, rcfg: dict, hm, hmax: float, health: dict | None = None) -> dict:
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
    except Exception as e:   # L3: retenção que explode (qualquer exceção) é não medida ≠ 0 — score None + marcador visível; nunca derruba o pool
        erro = f"{type(e).__name__}: {str(e)[:200]}"
        ret = {"score": None, "components": {}, "detail": {"nao_medida": erro}}
        extra.append({"code": "retencao_nao_medida", "detail": f"retenção não medida ({erro}) — ausente não é zero", "source": "codigo"})
    have: set[tuple] = set()
    risks: list[dict] = []
    for r in nota.code_risks(m2, idx, policy=gate.policy) + nota.pregate_risks({"moment": m2, "pregate": pinfo}) + objective_risks(ctx, m2, health=health, words=words) + extra:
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
    from core import transcript_health
    try:
        health = transcript_health.load(ctx.c, ctx.episode)       # uma leitura por execução; 0 requisição
    except Exception as e:
        # saúde corrompida NÃO é "não há nada": a fala perdida fica sem medição (n/a no G11)
        health = None
        clog.warn(f"saúde da transcrição indisponível ({type(e).__name__}); a fala perdida NÃO é medida "
                  f"(o check do G11 fica n/a)")

    brutos: list[tuple[str, dict]] = []
    for s in stories:
        m = _from_story(idx, s, stories, words, ctx.params, names)
        if m is not None:
            brutos.append(("ficha", m))
    n_fichas = len(brutos)
    k_heur = max(1, math.ceil(_speech_minutes(idx, t_min)))
    lo, hi, alvo = banda(ctx)
    sig_marks, sig_reacao_weight, sig_meta = _signal_context(ctx)
    usar_no_pool = bool(sig_meta.get("usar_no_pool")) and bool(sig_marks)
    if sig_meta.get("ativado"):
        clog.info("pool: sinais acústicos ativos", gritos=sig_meta.get("gritos"), reacoes=sig_meta.get("reacoes"), unidades=sig_meta.get("unidades"), marks=sig_meta.get("marks"), usar_no_pool=usar_no_pool)
    for m in heuristic.find_moments(idx, min_dur=lo, max_dur=hi, dur_alvo=alvo, t_min=t_min, exclude=evidence.exclude_ranges(ctx.c), top=k_heur, signals=sig_marks, reacao_weight=sig_reacao_weight, band_s=600.0):   # RF8: resgate por faixa de 600 s (0 LLM)
        brutos.append(("heuristico", m))

    brutos, split_meta = _expandir_split_estrutural(idx, brutos, lo, hi)   # RF9.2/I1: ficha contígua > banda -> beats (antes do _item)
    items = [_item(ctx, gate, origem, m, words, rcfg, hm, hmax, health) for origem, m in brutos]
    gerados = len(items)
    chs = chapters_of(ctx)
    _label(chs, items)
    kept, fundidos = fuse(idx, items, sig_marks=sig_marks, usar_no_pool=usar_no_pool)

    # ---- lacunas: capítulo com fala e sem momento -> 1 chamada por capítulo (2 metades se passar de 4 000 tokens);
    #      RF8: + trecho descoberto >= 180 s de fala dentro de capítulo coberto (mesma maquinaria de gap_chunks)
    _lac_cap = find_gaps(ctx, chs, kept)
    _lac_temp = find_temporal_gaps(ctx, chs, kept, _lac_cap)
    lacunas = _lac_cap + _lac_temp
    sem_ia: list[dict] = []   # excedente de teto temporal entra aqui antes da execução (fix de ordem)
    pedidos: list[tuple[dict, float, float, str]] = []
    for g in _lac_cap:    # capítulo tem prioridade de orçamento (comportamento histórico, aborto claro)
        for a, b, texto in gap_chunks(idx, chs[g["ch_idx"]], t_min):
            pedidos.append((g, a, b, texto))
    _check_budget(ctx, len(pedidos))
    pedidos_temp: list[tuple[dict, float, float, str]] = []
    for g in _lac_temp:   # temporal: pedaço no range descoberto; teto + sobra de orçamento, nunca aborta o pool
        faixa = g
        for a, b, texto in gap_chunks(idx, faixa, t_min):
            pedidos_temp.append((g, a, b, texto))
    restam = _budget_restantes(ctx)
    teto = GAP_TEMPORAL_MAX_PEDIDOS if restam is None else max(0, min(GAP_TEMPORAL_MAX_PEDIDOS, restam - len(pedidos)))
    if len(pedidos_temp) > teto:
        clog.warn(f"pool: lacunas temporais além do teto ({len(pedidos_temp)} pedidos, teto {teto}); excedente registrado em lacunas_sem_ia", teto=teto)
        for g, a, _b, _t in pedidos_temp[teto:]:
            sem_ia.append({"ch_id": g["ch_id"], "capitulo": g["title"], "faixa": [round(a, 1), round(_b, 1)],
                           "motivo": "teto de lacunas temporais", "gap_tipo": "temporal"})
        pedidos_temp = pedidos_temp[:teto]
    pedidos += pedidos_temp
    novos: list[dict] = []
    lacuna_truncados = 0                                   # L2: momentos além do teto de 5 por lacuna, somados
    if pedidos:
        with ThreadPoolExecutor(max_workers=dimensionamento.of(ctx.params)["concorrencia"]) as ex:
            futs = [clog.submit(ex, _ask_gap, ctx, g, a, b, texto, mp, stories, words, names) for g, a, b, texto in pedidos]
            respostas = [f.result() for f in futs]
        for (g, a, b, _t), (moments, erro, trunc) in zip(pedidos, respostas):
            lacuna_truncados += trunc
            if erro:
                sem_ia.append({"ch_id": g["ch_id"], "capitulo": g["title"], "faixa": [round(a, 1), round(b, 1)], "motivo": erro,
                                **({"gap_tipo": "temporal"} if g.get("gap_tipo") == "temporal" else {})})
                continue
            novos += [_item(ctx, gate, "lacuna_llm", m, words, rcfg, hm, hmax, health) for m in moments]
        gerados += len(novos)
        _label(chs, novos)
        kept, f2 = fuse(idx, kept + novos, sig_marks=sig_marks, usar_no_pool=usar_no_pool)
        fundidos += f2
    # metade que falhou com a outra respondendo não deixa o CAPÍTULO aberto — mas lacuna temporal só existe
    # DENTRO de capítulo coberto: filtrar por ch_id a apagaria sempre (RF8 fix: temporal fica na lista)
    lacunas_sem_ia = [x for x in sem_ia
                      if x.get("gap_tipo") == "temporal"
                      or not any(it.get("ch_id") == x["ch_id"] for it in kept)]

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
    anotar_ganchos_duplicados(kept)          # depois dos ids: o risco cita o irmão; a lista não muda

    if usar_no_pool:
        kept.sort(key=lambda it: (-_ret_val(it),) + tuple(-x for x in _reaction_priority(it, idx, sig_marks, True)) + (it["id"],))
    else:
        kept.sort(key=lambda it: (-_ret_val(it), it["id"]))
    cands: list[dict] = []
    for rank, it in enumerate(kept, 1):
        m = it["moment"]
        m["id"], m["rank"] = it["id"], rank
        m["score"] = it["retention"]["score"]
        i, j = idx.span(m["u_start"], m["u_end"])
        in_map = any(not (j < idx.pos[x["u_start"]] or i > idx.pos[x["u_end"]]) for x in mp.get("candidates") or [])
        cand = {"id": it["id"], "rank": rank, "origem": it["origem"], "ch_id": it.get("ch_id"), "ch_title": it.get("ch_title"), "moment": m,
                "dur": it["dur"], "retention": it["retention"], "heat": it["heat"], "pregate": it["pregate"],
                "code_risks": it["code_risks"], "variantes": it["variantes"], "score": m["score"],
                "trilha": _trilha(idx, m, banda(ctx)[:2]),   # RF9: shorts/arco/curto pela duração tocada (só classifica)
                "votes": 1, "voters": ["pool"], "in_map": in_map, "heuristic": None}
        cand["viewer_promise"] = viewer_promise(idx, m, code_risks=it["code_risks"])
        sm = _moment_signal(idx, m, sig_marks)
        if sm is not None:
            ctx_ok = _hook_context_ok(it)
            sm["contexto_ok"] = ctx_ok
            sm["reacao_sem_contexto"] = bool(sm.get("tem_reacao")) and not ctx_ok
            cand["sinais"] = sm
        cands.append(cand)
    cobertos = {c["ch_id"] for c in cands if c["ch_id"]}
    por_origem: dict[str, int] = {}
    por_trilha: dict[str, int] = {}
    n_split_beats = 0   # RF9.2/I1: beats SOBREVIVENTES na lista, separados por origem (tentativas/sem-partição vêm de split_meta)
    n_split_beats_ficha = 0
    for c in cands:
        por_origem[c["origem"]] = por_origem.get(c["origem"], 0) + 1
        por_trilha[c.get("trilha") or "curto"] = por_trilha.get(c.get("trilha") or "curto", 0) + 1
        if str((c["moment"].get("flags") or {}).get("split_resgate") or "").startswith("beat "):
            n_split_beats += 1
            if c["origem"] == "ficha":
                n_split_beats_ficha += 1
    status = "parcial" if lacunas_sem_ia else "ok"
    if lacunas_sem_ia:
        clog.warn(f"pool parcial: {len(lacunas_sem_ia)} lacunas sem resposta do modelo (anotadas em lacunas_sem_ia)", janelas_falhas=len(lacunas_sem_ia))
    dt = time.perf_counter() - t0
    try:
        sig_meta = {**sig_meta, "usar_no_pool": usar_no_pool, "ordenacao_por_reacao": usar_no_pool, **_signal_observability(cands, sig_marks)}
    except Exception as e:
        clog.warn("pool: observabilidade de sinais falhou; seguindo sem telemetria extra", erro=type(e).__name__)
        sig_meta = {**sig_meta, "usar_no_pool": usar_no_pool, "ordenacao_por_reacao": usar_no_pool}
    clog.step(f"pool concluído: {len(cands)} momentos ({n_fichas} fichas, {len(lacunas)} lacunas), {fundidos} fundidos")
    clog.metric("phase_duration_s", round(dt, 3), phase="pool", listados=len(cands), fundidos=fundidos, lacunas=len(lacunas))
    return {"schema": SCHEMA, "version": VERSION, "created": datetime.now().isoformat(timespec="seconds"),
            "candidates": cands, "lacunas": lacunas, "lacunas_sem_ia": lacunas_sem_ia, "status": status,
            "capitulos": [{"id": f"c{k + 1:02d}", "title": ch.get("title"), "start": ch["start"], "end": ch["end"]} for k, ch in enumerate(chs)],
            "metrics": {"gerados": gerados, "listados": len(cands), "por_origem": por_origem, "por_trilha": por_trilha, "fundidos": fundidos, "removidos": gerados - fundidos - len(cands),
                        "capitulos_total": len(chs), "capitulos_cobertos": len(cobertos), "lacunas": len(lacunas), "lacuna_truncados": lacuna_truncados, "split_beats": n_split_beats, "split_beats_ficha": n_split_beats_ficha, **split_meta,
                        "janelas_falhas": len(lacunas_sem_ia), "requisicoes": len(pedidos), "wall_s": round(dt, 3),
                        "sinais": sig_meta}}
