"""Método B (baseline): heurística de texto sobre unidades. Existe para ser BATIDO por outros métodos.

Pontua cada unidade (exclamação, números, marcadores de história, palavras fortes, risada, nomes próprios,
enrolação) e cada janela pela densidade (pontos por 30 s) mais bônus/penalidades de borda. Janela com
patrocinador é descartada. Pesos ficam em WEIGHTS e vão para o registro do experimento.

v2 (2026-12-02): a densidade sozinha escolheu um trecho de skins ("Monica/Yuri", "sleigh") que o pré-voo
reprovou por gancho sem sujeito, palavrão e pausas. Agora a janela também é pontuada por QUALIDADE DE CORTE
(gancho literal <= 3,5 s, sujeito da campanha nos 3 s iniciais, payoff no fim, sem palavrão/pausas longas)
e por FEEDBACK dos erros já medidos (`runs/erros.jsonl`, escrito por `clippia clip-audit`). Tudo determinístico:
nenhum modelo, nenhum segredo, nenhuma chamada de rede. IDs de unidade entram; segundos saem do código.

v4 (2026-12-19): DESENVOLVIMENTO entre gancho e payoff vira traço pontuado — bônus por segundos de miolo
entre a unidade do gancho e a última (payoff), penalidade quando não há miolo (`sem_desenvolvimento`).
Momento bom = ideia abre (gancho <=3,5s), é falada um pouco (desenvolvimento) e fecha (payoff).
"""
from __future__ import annotations

import re
from itertools import accumulate
from typing import Any, Sequence

from core.contracts import HOOK_MAX_S, UnitIndex, dur_pref, make_moment
from .windows import Range, iter_windows, pick_non_overlapping

VERSION = "4"
WEIGHTS = {"excl": 1.2, "digit": 0.5, "story": 1.0, "intense": 0.8, "laugh": 1.0, "name": 0.15,
           "filler": -0.6, "after_question": 1.0, "continuation_start": -1.5, "sentence_end": 0.5,
           "open_end": -0.5, "dur_bonus": 1.5,                 # dur_bonus: 0 no mínimo da banda, +1.5 no ALVO (sem banda: 25 s → 60 s)
           "hook": 3.0, "payoff": 2.0, "subject": 2.5, "desenvolvimento": 2.5,
           "profanity": -2.0, "pause": -1.2, "low_wpm": -1.0, "feedback": -2.0,
           "reacao": 3.0, "reacao_cada": 0.6}                  # motor de áudio: pico forte + nº de reações
REACAO_CAT = 0.6               # excitação mínima para a janela virar categoria "reacao"

RE_STORY = re.compile(r"\b(?:he|she|they|i|we)\s+(?:hit|knocked|punched|jumped|dropped|slapped|called|told|said|woke|passed|fell|grabbed|threw|kicked)\b"
                      r"|\bone day\b|\band then\b|\bi remember\b|\bthe next\b", re.I)
RE_INTENSE = re.compile(r"\b(?:crazy|insane|wild|nuts|unreal|never|hardest|worst|killed|dead|blood|scared|afraid|shocked|"
                        r"knocked out|out cold|unconscious|lawsuit|fired|arrested|jail|prison|gun|knife|millions?|billions?)\b", re.I)
RE_LAUGH = re.compile(r"\b(?:ha ?ha+|lol|laughs?|laughing|hilarious|funny)\b", re.I)
RE_FILLER = re.compile(r"\byou know\b|\bwhat i'm saying\b|\bi mean\b|\bkind of\b|\bsort of\b", re.I)
RE_SPONSOR = re.compile(r"promo code|sign up|sportsbook|parlay|\bbet(?:ting)?\b|\bodds\b|presented by|use code|fathead|doublecoverage\d+|"
                        r"(?:using|use) (?:our|the) code|% off|support us|\bmerch\b|signing up", re.I)
RE_CONT = re.compile(r"^(?:and|but|so|because|which|or|then|also)\b", re.I)
RE_NAME = re.compile(r"(?<![.?!]\s)(?<!^)\b[A-Z][a-z]{2,}\b")
RE_PROFANITY = re.compile(r"\b(?:fuck(?:ing|ed|er)?|shit(?:ty)?|bitch|bastard|nigg\w*|cunt)\b", re.I)
PAUSE_S = 0.35              # mesma régua do clip-score (pauses_ge_350ms)
WPM_MIN, WPM_OK = 120.0, 180.0


def unit_features(text: str) -> dict[str, float]:
    return {
        "excl": text.count("!"), "digit": min(len(re.findall(r"\d+", text)), 3),
        "story": len(RE_STORY.findall(text)), "intense": min(len(RE_INTENSE.findall(text)), 3),
        "laugh": len(RE_LAUGH.findall(text)), "name": min(len(RE_NAME.findall(text)), 4),
        "filler": min(len(RE_FILLER.findall(text)), 3), "sponsor": len(RE_SPONSOR.findall(text)),
        "profanity": min(len(RE_PROFANITY.findall(text)), 3),
    }


def normalize_feedback(raw: Any) -> dict[str, Any]:
    """Converte um ou vários registros `errors/1` (de `runs/erros.jsonl`) em penalidades para o ranking.

    ERRO com `feedback.bloqueio` = trecho reprovado: o código NÃO propõe aquele momento de novo.
    AVISO (e ERRO sem bloqueio) só desconta pontos — o portão humano continua soberano.
    """
    rows = raw if isinstance(raw, list) else ([raw] if raw else [])
    if len(rows) == 1 and isinstance(rows[0], dict) and {"bloqueio", "bloquear_uids", "penalizar_codigos"} & set(rows[0]):
        rows = [{"feedback": rows[0]}]          # feedback direto (teste/chamada interna), sem o envelope errors/1
    out: dict[str, Any] = {"bloqueio": False, "bloquear_uids": set(), "bloquear_trechos": [],
                           "penalizar_codigos": set(), "n": 0, "clips": []}
    for row in rows:
        if not isinstance(row, dict):
            continue
        fb = row.get("feedback") or {}
        if not isinstance(fb, dict):
            continue
        out["n"] += 1
        out["clips"].append(row.get("clip", ""))
        if fb.get("bloqueio"):
            out["bloqueio"] = True
            for uid in fb.get("bloquear_uids") or []:
                out["bloquear_uids"].add(str(uid))
            for seg in fb.get("bloquear_trechos") or []:
                if len(seg) == 2:
                    out["bloquear_trechos"].append((float(seg[0]), float(seg[1])))
        for code in fb.get("penalizar_codigos") or []:
            out["penalizar_codigos"].add(str(code))
    return out


def window_quality(idx: UnitIndex, i: int, j: int, subjects: Sequence[str] = ()) -> dict[str, Any]:
    """Qualidade de CORTE de uma janela contígua, em 0..1 por traço. Zero chamada de modelo.

    O gancho é a melhor frase LITERAL que começa nos primeiros 3,5 s e cabe neles; o payoff é a última
    unidade (frase que fecha). `subjects` = nomes da campanha (falantes + aliases): sem nenhum deles nos
    3 s iniciais, o espectador frio não sabe de quem é o vídeo (`gancho_sem_sujeito`).
    """
    from . import features                      # import preguiçoso: features reusa as regex desta factory

    us = idx.units[i:j + 1]
    text = " ".join(u.text for u in us)
    start = us[0].start
    cands: list[tuple[float, int]] = []
    for k in range(i, j + 1):
        u = idx.units[k]
        if u.start - start > HOOK_MAX_S:
            break
        if u.dur > HOOK_MAX_S:
            continue
        sc = features.hook_score(idx, k)
        if sc > 0:
            cands.append((sc, k))
    if cands:
        sc, k = max(cands)
        hook = idx.units[k].text.strip()
        hook_val = min(max(sc / 5.0, 0.0), 1.0)
    else:
        hook = us[0].text.strip()
        hook_val = 0.0
    if len(hook) > 160:
        hook = hook[:160].rsplit(" ", 1)[0]
    early = " ".join(u.text for u in us if u.start - start <= HOOK_MAX_S) + " " + hook
    names = [s.lower() for s in subjects if s and s.strip()]
    subject_ok = any(n in early.lower() for n in names) if names else bool(RE_NAME.search(early))
    payoff_val = min(max(features.payoff_score(idx, j) / 5.0, 0.0), 1.0)
    hk_idx = max(cands)[1] if cands else i
    dev_s = (idx.units[j - 1].end - idx.units[hk_idx + 1].start) if j - 1 > hk_idx else 0.0   # miolo entre gancho e payoff
    dev_val = min(max(dev_s / 8.0, 0.0), 1.0)
    prof = min(len(RE_PROFANITY.findall(text)), 3) / 3.0
    gaps = [us[k].start - us[k - 1].end for k in range(1, len(us))]
    pauses = min(sum(1 for g in gaps if g >= PAUSE_S), 3) / 3.0
    dur = max(us[-1].end - start, 1e-6)
    wpm = len(text.split()) * 60.0 / dur
    low_wpm = min(max((WPM_OK - wpm) / (WPM_OK - WPM_MIN), 0.0), 1.0)
    flags = set()
    if hook_val < 0.4:
        flags.add("gancho_fraco")
    if not subject_ok:
        flags.add("gancho_sem_sujeito")
    if payoff_val < 0.4:
        flags.add("payoff_fraco")
    if dev_s < 3.0:
        flags.add("sem_desenvolvimento")
    if prof:
        flags.add("palavrao")
    if pauses > 0.3:
        flags.add("pausas_demais")
    if low_wpm > 0.5:
        flags.add("wpm_baixo")
    return {"hook": hook, "hook_uid": idx.units[hk_idx].uid,
            "hook_val": round(hook_val, 3), "subject_ok": bool(subject_ok),
            "payoff": round(payoff_val, 3), "payoff_uid": us[-1].uid,
            "desenvolvimento": round(dev_val, 3), "desenvolvimento_s": round(dev_s, 1),
            "profanity": round(prof, 3), "pauses": round(pauses, 3), "wpm": round(wpm, 1),
            "low_wpm": round(low_wpm, 3), "flags": sorted(flags)}


def _window_reaction(signals: dict[str, dict] | None, us, i: int, j: int) -> dict[str, Any] | None:
    """Reação acústica da janela (motor de áudio): pico (excitação) e densidade de reações. None sem sinais."""
    if not signals:
        return None
    marks = [signals[u.uid] for u in us[i:j + 1] if u.uid in signals]
    if not marks:
        return None
    exc = max((m.get("excitacao", 0.0) for m in marks), default=0.0)
    n_re = sum(1 for m in marks if m.get("reacao"))
    n_gr = sum(1 for m in marks if m.get("grito"))
    if exc <= 0.0 and not n_re:
        return None
    return {"excitacao": round(exc, 3), "n_reacao": n_re, "n_grito": n_gr}


def find_moments(idx: UnitIndex, *, min_dur: float = 25.0, max_dur: float = 60.0, t_min: float = 0.0,
                 exclude: Sequence[Range] = (), top: int = 10, subjects: Sequence[str] = (),
                 feedback: dict[str, Any] | None = None, quality: bool = True,
                 signals: dict[str, dict] | None = None, reacao_weight: float | None = None,
                 dur_alvo: float | None = None, band_s: float | None = None) -> list[dict]:
    """Janelas pontuadas pela heurística. `dur_alvo` = alvo da banda da campanha (pico do `dur_bonus`):
    sem ele, o alvo é o máximo da banda (monótono, como sempre). `band_s` (opt-in RF8): além do top
    global não-sobreposto, resgata a melhor janela de cada faixa de `band_s`s com fala sem nenhum pick
    — sem isso, o top global pode deixar uma faixa inteira do episódio sem heurístico (deserto de 421 s
    no Howard ep5 NEW). Sem `band_s` = comportamento histórico idêntico."""
    us, W = idx.units, WEIGHTS
    feats = [unit_features(u.text) for u in us]
    uscore = [sum(W[k] * v for k, v in f.items() if k in W) for f in feats]
    pre = [0.0] + list(accumulate(uscore))
    pre_sp = [0] + list(accumulate(int(f["sponsor"] > 0) for f in feats))
    fb = normalize_feedback(feedback) if quality else None

    scored: list[tuple[float, int, int, dict[str, Any]]] = []
    for i, j in iter_windows(idx, min_dur, max_dur, t_min, exclude):
        if pre_sp[j + 1] - pre_sp[i]:
            continue
        dur = us[j].end - us[i].start
        s = (pre[j + 1] - pre[i]) / dur * 30
        if i > 0 and us[i - 1].text.rstrip().endswith("?"):
            s += W["after_question"]
        if RE_CONT.match(us[i].text):
            s += W["continuation_start"]
        s += W["sentence_end"] if us[j].text.rstrip().endswith((".", "?", "!")) else W["open_end"]
        s += W["dur_bonus"] * dur_pref(dur, min_dur, max_dur, dur_alvo)

        q = window_quality(idx, i, j, subjects) if quality else {}
        re = _window_reaction(signals, us, i, j)
        if re:
            w_re = W["reacao"] if reacao_weight is None else reacao_weight
            s += w_re * re["excitacao"] + W["reacao_cada"] * re["n_reacao"]
            q["reacao"] = re
        if q:
            s += (W["hook"] * q["hook_val"] + W["payoff"] * q["payoff"]
                  + W["subject"] * (1 if q["subject_ok"] else -1)
                  + W["desenvolvimento"] * q.get("desenvolvimento", 0.0)
                  + W["profanity"] * q["profanity"] + W["pause"] * q["pauses"]
                  + W["low_wpm"] * q["low_wpm"])
            if q.get("desenvolvimento_s", 0.0) < 3.0:
                s -= 2.0                                       # ideia abre e fecha sem ser falada: não é momento
            if fb and fb["n"]:
                uids = {u.uid for u in us[i:j + 1]}
                blocked = bool(uids & fb["bloquear_uids"]) or any(
                    a < us[j].end and us[i].start < b for a, b in fb["bloquear_trechos"])
                if blocked and fb["bloqueio"]:
                    continue                                   # erro objetivo: não propor de novo
                pen = len(set(q["flags"]) & fb["penalizar_codigos"])
                if blocked:
                    pen += 1
                s += W["feedback"] * pen
                q["feedback_penalidades"] = pen
        scored.append((s, i, j, q))

    by_span = {(i, j): q for _, i, j, q in scored}
    picks = pick_non_overlapping([(s, a, b) for s, a, b, _ in scored], top)
    if band_s:
        def _band(t: float) -> int:
            return int((t - t_min) // band_s) if band_s else 0
        cobertas = {_band(us[a].start) for _, a, _b in picks}
        for sc, i, j, _q in sorted(scored, key=lambda x: -x[0]):
            if _band(us[i].start) in cobertas:
                continue
            if all(j < a or i > b for _, a, b in picks):
                picks.append((sc, i, j))                       # 1 resgate por faixa: não-sobreposto com os picks
                cobertas.add(_band(us[i].start))
    out = []
    for rank, (sc, i, j) in enumerate(picks, start=1):
        qq = by_span.get((i, j), {})
        agg: dict[str, float] = {}
        for f in feats[i:j + 1]:
            for k, v in f.items():
                if v and k != "sponsor":
                    agg[k] = agg.get(k, 0) + v
        hook = qq.get("hook") or us[max(range(i, j + 1), key=lambda k: uscore[k])].text
        if len(hook) > 160:
            hook = hook[:160].rsplit(" ", 1)[0]
        re = qq.get("reacao") or {}
        re_val = float(re.get("excitacao", 0.0))
        tem_reacao = bool(re.get("n_reacao") or re.get("n_grito"))
        cat = ("reacao" if (tem_reacao and re_val >= REACAO_CAT) else
               "humor" if agg.get("laugh") else "historia" if agg.get("story", 0) >= 2 else "frase" if agg.get("excl") else "outro")
        reason = ", ".join(f"{k}×{int(v)}" for k, v in sorted(agg.items(), key=lambda kv: -abs(W.get(kv[0], 0) * kv[1]))[:4])
        if re:
            bits = ([f"grito×{int(re['n_grito'])}"] if re.get("n_grito") else []) + \
                   ([f"reacao×{int(re['n_reacao'])}"] if re.get("n_reacao") else [])
            if not bits:
                bits = [f"pico {re.get('excitacao', 0.0):.2f}"]
            reason = ", ".join(bits) + (f", {reason}" if reason else "")
        flags: dict[str, Any] = {"qualidade": {k: v for k, v in qq.items() if k != "hook"}} if qq else {}
        if qq.get("feedback_penalidades"):
            flags["feedback_penalidades"] = qq["feedback_penalidades"]
        out.append(make_moment(idx, f"m{rank:03d}", rank, us[i].uid, us[j].uid, sc, hook, reason, cat, flags))
    return out
