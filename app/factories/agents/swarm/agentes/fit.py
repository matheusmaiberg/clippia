"""Ajustador DETERMINÍSTICO de duração (0 requisição): leva um momento fora da BANDA de duração para dentro da janela; a IA nunca participa e o resultado passa por validate_moment.
LONGO: corta enrolação do menor valor ao maior sem quebrar a história (nunca toca em `hook`/`payoff`, em unidade com negação/ressalva, na 1ª que cita cada pessoa nem nas marcadas `nao_cortar` pela IA da ficha); máximo `max_drops` cortes; 1ª passada só em emenda limpa.
CURTO: estende com unidades vizinhas coerentes (sem pausa > gap_max_s, sem patrocínio, mesma história), escolhendo o passo que mantém a nota de retenção; termina o payoff em frase completa.
Cada ajuste vira um registro (`acoes`) com a unidade, o motivo e a nota de retenção antes/depois.
BANDA: a janela é a da CAMPANHA (`banda` = min, max, alvo; fonte única `campaign_cfg.banda_dur`). Sem banda = contrato global (25-60/alvo 60) e o comportamento é o de sempre.
"""
from __future__ import annotations

import re

from core import log as clog
from core.contracts import DUR_ALVO_PADRAO, DUR_MAX, DUR_MIN, HOOK_MAX_S, HOOK_TOL_S, STORY_MAX_S, norm as _norm, part_indices, parts_duration, validate_moment  # noqa: F401

from factories.moments import features

from . import retention

VERSION = "3"
PROMPTS: list[str] = []
DEFAULTS = {"target_max": DUR_MAX - 0.5, "target_min": DUR_MIN + 1.0, "max_drops": 6, "stretch_to": DUR_MAX - 2.0, "gap_max_s": 1.5, "stretch": True}
NEGATION = re.compile(r"\b(?:not|never|no|nobody|nothing|none|neither|nor|but|however|except|unless|although|though|only if|didn't|couldn't|wouldn't|can't|won't|don't|wasn't|isn't|aren't|weren't|hadn't|haven't|shouldn't)\b|n't\b|^(?:but|however|unless|except)\b", re.I)
JUNK = re.compile(r"^(?:yeah|yes|right|okay|ok|man|wow|uh+|um+|you know(?: what i'?m saying)?|i mean|exactly|true|for real|oh|damn|wild)[\s.,!?]*$", re.I)
END = re.compile(r"[.!?][\"'”’)]*\s*$")


def banda_padrao() -> tuple[float, float, float]:
    """Banda padrão (contrato global): (25, 60, 60)."""
    return (DUR_MIN, DUR_MAX, DUR_ALVO_PADRAO)


def _banda(banda) -> tuple[float, float, float]:
    """Normaliza a banda recebida: (min, max, alvo). Sem banda (ou banda inválida) = contrato global."""
    if not banda:
        return banda_padrao()
    try:
        lo, hi, alvo = (float(x) for x in banda)
    except (TypeError, ValueError):
        return banda_padrao()
    return (lo, hi, alvo)


def cfg_banda(banda) -> dict:
    """Alvos do ajuste derivados da BANDA: corta até `max-0,5`, estica até o `alvo` (se o alvo for o topo
    da banda, estica até `max-2`, como sempre). Sem folga quando o alvo está no piso da banda.
    Banda padrão (25/60/60) -> os mesmos valores de `DEFAULTS`."""
    lo, hi, alvo = _banda(banda)
    target_max = hi - 0.5
    target_min = alvo if alvo - lo < 1.0 else lo + 1.0
    return {"target_max": target_max, "target_min": min(target_min, target_max),
            "stretch_to": alvo if alvo < hi else hi - 2.0}


def _cfg_alvos(cfg_in: dict | None, banda) -> dict:
    """Cruza os alvos do usuário com a BANDA (limite duro).

    Dentro da banda, o valor do usuário vence; fora, ele é limitado ao limite da banda e o
    ajuste fica visível no log central. A janela final é coerente: `target_min <= stretch_to <= target_max`.
    """
    lo, hi, _alvo = _banda(banda)
    derivados = cfg_banda(banda)
    pedidos: dict[str, float] = {}
    for key in ("target_max", "target_min", "stretch_to"):
        if not cfg_in or key not in cfg_in:
            continue
        try:
            pedidos[key] = float(cfg_in[key])
        except (TypeError, ValueError):
            clog.warn(f"fit: alvo '{key}' do usuário é inválido; mantido o valor derivado da banda",
                      codigo="fit_alvo_invalido", campo=key, valor_pedido=str(cfg_in[key]),
                      valor_aplicado=derivados[key], banda_min=lo, banda_max=hi)
    limitados = {key: min(max(valor, lo), hi) for key, valor in pedidos.items()}
    cfg = {**derivados, **limitados}
    if cfg["target_min"] > cfg["target_max"]:
        cfg["target_min"] = cfg["target_max"]
    cfg["stretch_to"] = min(max(cfg["stretch_to"], cfg["target_min"]), cfg["target_max"])
    for key, pedido in pedidos.items():
        aplicado = cfg[key]
        if aplicado != pedido:
            motivo = "fora_da_banda" if limitados[key] != pedido else "alvos_incoerentes"
            clog.warn(f"fit: alvo '{key}' do usuário ajustado de {pedido:g} para {aplicado:g} s "
                      f"(banda {lo:g}–{hi:g})",
                      codigo="fit_alvo_limitado", campo=key, valor_pedido=pedido,
                      valor_aplicado=aplicado, motivo=motivo, banda_min=lo, banda_max=hi)
    return cfg


def _words_n(t: str) -> int:
    return len(t.split())


def keep_value(idx, k: int, played_ks: list[int]) -> float:
    """Quanto vale MANTER a unidade k (maior = mais valiosa). Código puro."""
    u = idx.units[k]
    t = u.text.strip()
    v = 1.0 if retention._strong(t) else 0.0
    v += min(_words_n(t), 25) / 50
    if re.search(r"\d", t) or re.search(r"\b[A-Z][a-z]{2,}\b", t[1:]):
        v += 0.4
    if JUNK.match(t) or (_words_n(t) <= 5 and retention.FILLERS.search(t)):
        v -= 1.2
    fills = len(retention.FILLERS.findall(t))
    v -= 0.3 * fills
    me = _norm(t)
    for nb in (k - 1, k + 1, k - 2, k + 2):                       # repetição da vizinha
        if nb in played_ks and nb != k:
            o = _norm(idx.units[nb].text)
            if me and o and (me == o or (len(me) > 8 and (me in o or o in me))):
                v -= 0.8
                break
    return v


def _flat(idx, parts: list[dict]) -> list[int]:
    return [k for p in parts for k in part_indices(idx, p)]


def _nao_cortar_de(m: dict | None) -> list:
    """Unidades intocáveis declaradas pela IA na ficha, viajando no momento cru (`flags.nao_cortar`, espelho do campo da ficha)."""
    if not isinstance(m, dict):
        return []
    v = m.get("nao_cortar") or (m.get("flags") or {}).get("nao_cortar")
    return list(v) if isinstance(v, (list, tuple, set)) else []


def _protected(idx, parts: list[dict], names: list[str], nao_cortar=None) -> set[int]:
    prot: set[int] = set()
    for p in parts:
        if p.get("role") in ("hook", "payoff"):
            prot |= set(part_indices(idx, p))
    for u in nao_cortar or []:                       # RF4: a IA marcou; o código só confere que o ID existe
        if isinstance(u, str) and u in idx.pos:
            prot.add(idx.pos[u])
        elif isinstance(u, int) and not isinstance(u, bool) and 0 <= u < len(idx.units):
            prot.add(u)
    seen: set[str] = set()
    for k in _flat(idx, parts):
        t = idx.units[k].text
        if NEGATION.search(t):
            prot.add(k)
        for n in names:
            if n not in seen and re.search(r"\b" + re.escape(n) + r"\b", t, re.I):
                seen.add(n)
                prot.add(k)
    return prot


def _ret(idx, parts, words, cfg_ret, m0: dict) -> float:
    m = {**m0, "parts": parts}
    return retention.retention(idx, m, words, cfg_ret)["score"]


def _clean(idx, k: int, played: set[int]) -> bool:
    """Emenda limpa: a unidade fecha em ponto e a anterior tocada também."""
    if not END.search(idx.units[k].text):
        return False
    prev = next((j for j in range(k - 1, -1, -1) if j in played), None)
    return prev is None or bool(END.search(idx.units[prev].text))


def shorten(idx, parts: list[dict], words, cfg: dict, cfg_ret: dict, names: list[str], m0: dict,
            banda: tuple[float, float, float] | None = None, nao_cortar=None) -> tuple[list[dict] | None, dict]:
    parts = [dict(p) for p in parts]
    _lo, hi, _alvo = _banda(banda)
    prot = _protected(idx, parts, names, nao_cortar if nao_cortar is not None else _nao_cortar_de(m0))
    acoes, drops = [], 0
    for relaxed in (False, True):
        while parts_duration(idx, parts) > cfg["target_max"] and drops < cfg["max_drops"]:
            played = set(_flat(idx, parts))
            cands = [(keep_value(idx, k, sorted(played)), -idx.units[k].dur, k, pi) for pi, p in enumerate(parts) if p.get("role") not in ("hook", "payoff")
                     for k in part_indices(idx, p) if k not in prot and len(part_indices(idx, p)) > 1 and (relaxed or _clean(idx, k, played))]
            if not cands:
                break
            v, _, k, pi = min(cands)
            before = parts_duration(idx, parts)
            parts[pi]["drop"] = sorted(set(parts[pi].get("drop") or []) | {idx.units[k].uid}, key=lambda u: idx.pos[u])
            drops += 1
            acoes.append({"acao": "cortou", "uid": idx.units[k].uid, "texto": idx.units[k].text[:80], "valor": round(v, 2),
                          "motivo": "baixo valor (muleta/repetição/sem gancho)", "segundos": round(before - parts_duration(idx, parts), 1),
                          **({"aviso": "corte_no_meio_de_frase"} if relaxed else {})})
    d = parts_duration(idx, parts)
    if d > hi:
        return None, {"motivo": "nao_coube", "dur": round(d, 1), "acoes": acoes, "detalhe": f"{drops} cortes e ainda {d:.1f}s > {hi:g}s sem quebrar hook/payoff/negação/referente"}
    return parts, {"acoes": acoes, "dur": round(d, 1)}


def _neighbor_ok(idx, k: int, played: set[int], gap_max: float, lo_k: int, hi_k: int, t_min: float, direction: int) -> bool:
    if not (0 <= k < len(idx.units)) or k in played:
        return False
    u = idx.units[k]
    if features.RE_SPONSOR.search(u.text) or u.start < t_min:
        return False
    ref = idx.units[(lo_k if direction < 0 else hi_k)]
    gap = (ref.start - u.end) if direction < 0 else (u.start - ref.end)
    if gap > gap_max:
        return False
    return (idx.units[max(hi_k, k)].end - idx.units[min(lo_k, k)].start) <= STORY_MAX_S


def extend(idx, parts: list[dict], words, cfg: dict, cfg_ret: dict, t_min: float, m0: dict,
           banda: tuple[float, float, float] | None = None) -> tuple[list[dict] | None, dict]:
    parts = [dict(p) for p in parts]
    lo, _hi, _alvo = _banda(banda)
    body = [i for i, p in enumerate(parts) if p.get("role") != "hook"]
    first, last = body[0], body[-1]
    acoes = []
    base = _ret(idx, parts, words, cfg_ret, m0)
    min_ok = cfg_ret.get("min_score", retention.DEFAULT_CFG["min_score"])
    hooks_idx = set()
    for p in parts:
        if p.get("role") == "hook":
            hooks_idx |= set(part_indices(idx, p))

    def trial(side: str):
        played = set(_flat(idx, parts))
        ks = sorted(played)
        lo_k, hi_k = ks[0], ks[-1]
        if side == "back":
            p = parts[first]
            k = idx.pos[p["u_start"]] - 1
            if not _neighbor_ok(idx, k, played, cfg["gap_max_s"], idx.pos[p["u_start"]], hi_k, t_min, -1):
                return None
            q = dict(p, u_start=idx.units[k].uid)
        else:
            p = parts[last]
            k = idx.pos[p["u_end"]] + 1
            if not _neighbor_ok(idx, k, played, cfg["gap_max_s"], lo_k, idx.pos[p["u_end"]], t_min, +1):
                return None
            q = dict(p, u_end=idx.units[k].uid)
        if JUNK.match(idx.units[k].text.strip()) and side == "back":
            return None
        new = [dict(x) for x in parts]
        new[first if side == "back" else last] = q
        if len(set(_flat(idx, new))) != len(_flat(idx, new)):
            return None
        return new, k

    guard = 0
    while guard < 30:
        guard += 1
        d = parts_duration(idx, parts)
        below = d < cfg["target_min"]
        ends_ok = END.search(idx.units[part_indices(idx, parts[last])[-1]].text) is not None
        if not below and ends_ok and (not cfg.get("stretch") or d >= cfg["stretch_to"]):
            break
        opts = []
        for side in ("back", "fwd"):
            r = trial(side)
            if r:
                new, k = r
                opts.append((_ret(idx, new, words, cfg_ret, m0), side == "back", side, new, k))
        if not opts:
            break
        s, _, side, new, k = max(opts)
        if not below:                                              # esticar além do mínimo só se a nota NÃO cai
            if (s < base - 1e-9 or s < min_ok) and ends_ok:
                break
            if not ends_ok and side == "back":
                fw = [o for o in opts if o[2] == "fwd"]
                if not fw:
                    break
                s, _, side, new, k = fw[0]
        parts = new
        base = s
        acoes.append({"acao": "estendeu", "lado": "antes" if side == "back" else "depois", "uid": idx.units[k].uid, "texto": idx.units[k].text[:80],
                      "motivo": "abaixo do mínimo" if below else ("fechar frase do payoff" if not ends_ok else "mais história sem perder retenção"), "retencao": round(s, 3)})
    d = parts_duration(idx, parts)
    if d < lo:
        return None, {"motivo": "nao_coube", "dur": round(d, 1), "acoes": acoes, "detalhe": f"sem vizinhas coerentes para chegar a {lo:g}s (parou em {d:.1f}s)"}
    return parts, {"acoes": acoes, "dur": round(d, 1)}


def fit_parts(idx, m: dict, words, cfg_in: dict | None = None, cfg_ret: dict | None = None, names: list[str] | None = None, t_min: float = 0.0,
              banda: tuple[float, float, float] | None = None, nao_cortar=None) -> tuple[dict | None, dict]:
    """Momento (moments/1 ou cru com `parts`) -> (momento ajustado | None, info{estado: dentro|ajustado|falhou, acoes, dur_antes, dur_depois, retencao_antes/depois}).
    `banda` = (min, max, alvo) da CAMPANHA (fonte: `campaign_cfg.banda_dur`): a janela do ajuste e a validação.
    Sem banda = contrato global (25-60/alvo 60) -> os alvos e o resultado são os de sempre, byte a byte.
    Momento sem `parts` (contíguo) não é ajustado aqui: estado `nao_aplicavel`."""
    lo, hi, _alvo = _banda(banda)
    cfg = {**DEFAULTS, **(cfg_in or {})}
    cfg = {**cfg, **_cfg_alvos(cfg_in, banda)}     # banda = limite duro; dentro dela, o usuário manda
    cfg_ret = {**retention.DEFAULT_CFG, **(cfg_ret or {})}
    parts = m.get("parts")
    if not parts:
        return m, {"estado": "nao_aplicavel", "motivo": "momento contíguo (sem parts)"}
    try:
        d0 = parts_duration(idx, parts)
    except (KeyError, ValueError, TypeError):
        return m, {"estado": "nao_aplicavel", "motivo": "ids inválidos"}
    nc = list(nao_cortar) if nao_cortar is not None else _nao_cortar_de(m)
    info = {"dur_antes": round(d0, 1)}
    if nc:
        info["nao_cortar"] = nc
    if lo <= d0 <= hi:
        return m, {**info, "estado": "dentro", "acoes": []}
    r0 = _ret(idx, parts, words, cfg_ret, m)
    new, det = (shorten(idx, parts, words, cfg, cfg_ret, names or [], m, banda, nao_cortar=nc) if d0 > hi
                else extend(idx, parts, words, cfg, cfg_ret, t_min, m, banda))
    info.update(det, retencao_antes=r0)
    if new is None:
        return None, {**info, "estado": "falhou"}
    out = dict(m)
    out["parts"] = new
    ks = _flat(idx, new)
    out["u_start"], out["u_end"] = idx.units[min(ks)].uid, idx.units[max(ks)].uid
    out["start"], out["end"] = round(idx.units[min(ks)].start, 3), round(idx.units[max(ks)].end, 3)
    out["dur"] = round(parts_duration(idx, new), 3)
    errs = validate_moment(out, idx, lo, hi, HOOK_MAX_S + HOOK_TOL_S)
    info["retencao_depois"] = _ret(idx, new, words, cfg_ret, out)
    if errs:
        return None, {**info, "estado": "falhou", "motivo": "validacao", "detalhe": "; ".join(errs)[:300]}
    if info["retencao_depois"] < info["retencao_antes"] - 0.03:
        info["aviso"] = "retencao_caiu"
    return out, {**info, "estado": "ajustado", "dur_depois": out["dur"]}


def names_from_map(mp: dict | None) -> list[str]:
    out = []
    for p in (mp or {}).get("people") or []:
        for t in re.findall(r"[A-Za-z']{4,}", p.get("name", "")):
            if t.lower() not in [x.lower() for x in out]:
                out.append(t)
    return out
