"""Momento (IDs de unidade) -> trechos de origem, de forma determinística: padding pelas palavras vizinhas e jump cut
de enrolação curta. Nada aqui chama LLM.

Padding: o corte começa pad_start antes da 1ª palavra e termina pad_end depois da última, mas nunca invade a palavra vizinha
(neighbor_gap_s de folga), então não vaza "We back..." nem corta palavra no meio.
"""
from __future__ import annotations

import re

from core.contracts import HOOK_MAX_S, HOOK_TOL_S, UnitIndex

# Teto de trechos por intervalo contínuo: 7 trechos = 6 emendas (o pré-voo só avisa
# acima disso, `emendas_demais`). Acima, os vãos menores são juntados (ver abaixo).
MAX_SPANS = 7


def flat_words(transcript: dict) -> list[dict]:
    return [w for s in transcript["segments"] for w in s["words"]]


def load_words(c, episode: str = "") -> list[dict]:
    """Palavras do episódio com o tempo do ALINHAMENTO FORÇADO (<ep>.aligned.json, ~20 ms) quando existe; senão a
    transcrição de PLATAFORMA (.yt/.drive/.tw) e só então a oficial (Whisper) — mesma ordem/índices nos três."""
    from core.atomicio import read_json
    from core.units_index import platform_transcript_path
    ep = c.episode_id(episode)
    al = c.transcricao / f"{ep}.aligned.json"
    return flat_words(read_json(al if al.exists() else platform_transcript_path(c, ep)))


def segments_from_units(idx: UnitIndex, words: list[dict], i: int, j: int, cr: dict,
                        skip: frozenset[int] = frozenset()) -> list[tuple[float, float]]:
    rx = [re.compile(p) for p in cr["filler_regex"]]
    us = idx.units[i:j + 1]
    kept = []
    for k, u in enumerate(us):
        n = u.w1 - u.w0 + 1
        filler = 0 < k < len(us) - 1 and n <= cr["filler_max_words"] and any(r.match(u.text.strip().lower()) for r in rx)
        if not filler and (i + k) not in skip:
            kept.append(u)
    spans: list[list[int]] = []
    for u in kept:
        if spans and spans[-1][1] == u.w0 - 1:
            spans[-1][1] = u.w1
        else:
            spans.append([u.w0, u.w1])
    # Fatiar demais enche de emenda em fala contínua (m500: 8 emendas, 3 ERRO de
    # pré-voo). Com spans demais, junta os adjacentes de MENOR vão de origem até o
    # teto — o vão juntado (filler curto entre eles) volta a tocar, mas a história
    # contínua deixa de ser picotada. Com poucos spans nada muda (filler segue fora).
    while len(spans) > MAX_SPANS:
        gaps = [(words[spans[k + 1][0]]["s"] - words[spans[k][1]]["e"], k) for k in range(len(spans) - 1)]
        _, k = min(gaps)
        spans[k][1] = spans[k + 1][1]
        del spans[k + 1]
    lead = [re.compile(x) for x in cr.get("lead_trim_regex", [])]
    out = []
    for a, b in spans:
        a = trim_lead(words, a, b, lead, cr.get("lead_trim_max_words", 3))
        a = trim_lead_words(words, a, b, set(cr.get("lead_trim_words", [])))
        a = trim_lead_words(words, a, b, set(cr.get("lead_trim_words", [])))
        lo = words[a - 1]["e"] + cr["neighbor_gap_s"] if a > 0 else 0.0
        hi = words[b + 1]["s"] - cr["neighbor_gap_s"] if b + 1 < len(words) else words[b]["e"] + cr["pad_end_s"]
        start = min(max(lo, words[a]["s"] - cr["pad_start_s"]), words[a]["s"])
        end = max(min(hi, words[b]["e"] + cr["pad_end_s"]), words[b]["e"])
        out.append((round(start, 3), round(end, 3)))
    return out


def trim_lead(words: list[dict], a: int, b: int, lead: list, max_words: int) -> int:
    """Pula interjeições curtas no começo do trecho (ex.: 'Let's go.' antes da pergunta): a 1ª frase só sai se tiver <= max_words
    palavras, casar com a lista e sobrar fala depois dela. Devolve o novo índice da 1ª palavra."""
    while True:
        t = next((k for k in range(a, b) if words[k]["w"].strip()[-1:] in ".?!"), None)
        if t is None or t - a + 1 > max_words:
            return a
        sent = " ".join(w["w"].strip().lower() for w in words[a:t + 1]).strip(".?!, ")
        if not any(r.match(sent) for r in lead):
            return a
        a = t + 1


def trim_lead_words(words: list[dict], a: int, b: int, drop: set[str]) -> int:
    """Pula palavras-muleta soltas no começo do trecho ('So but by the time...' -> 'but by the time...'), sem esvaziar o trecho."""
    while a < b and re.sub(r"[^\w']", "", words[a]["w"].lower()) in drop:
        a += 1
    return a


def trim_lead_words(words: list[dict], a: int, b: int, drop: set[str]) -> int:
    """Pula palavras-muleta soltas no começo do trecho ('So but by the time...' -> 'but by the time...'), sem esvaziar o trecho."""
    while a < b and re.sub(r"[^\w']", "", words[a]["w"].lower()) in drop:
        a += 1
    return a


def segments_from_parts(idx: UnitIndex, words: list[dict], parts: list[dict], cr: dict) -> list[tuple[float, float]]:
    """Partes do momento montado -> trechos de origem NA ORDEM DE REPRODUÇÃO (cold open, setup, tensão, payoff).
    `drop` explícito da parte vira jump cut; o padding de cada trecho nunca invade a palavra vizinha."""
    out: list[tuple[float, float]] = []
    for p in parts:
        i, j = idx.span(p["u_start"], p["u_end"])
        out += segments_from_units(idx, words, i, j, cr, frozenset(idx.pos[u] for u in p.get("drop", [])))
    return normalize_segments(out)


def phases_for_parts(idx: UnitIndex, words: list[dict], parts: list[dict], cr: dict, final_dur: float) -> list[dict]:
    """`phases` do clip.json (core/phases.py) a partir de `parts`: a duração de cada parte na origem, acumulada e escalada para a duração
    FINAL do clipe (absorve velocidade, padding, câmera e snap de emenda sem recalcular cada corte)."""
    from core.phases import phases_from_parts
    durs = []
    for p in parts:
        i, j = idx.span(p["u_start"], p["u_end"])
        durs.append(sum(b - a for a, b in segments_from_units(idx, words, i, j, cr, frozenset(idx.pos[u] for u in p.get("drop", [])))))
    total = sum(durs) or 1.0
    ranges, t = [], 0.0
    for d in durs:
        ranges.append((t * final_dur / total, (t + d) * final_dur / total))
        t += d
    return phases_from_parts(parts, ranges)


def phases_default(segs: list[tuple[float, float]], speed: float = 1.0) -> list[dict]:
    """`phases` plausível a partir dos trechos, na ORDEM DE REPRODUÇÃO: 1º trecho =
    hook, último = payoff, miolo = setup (primeira metade) e tension (segunda).
    O autor ajusta os tempos no clip.yaml; o builder não exige mais declarar
    hook/setup/tension/payoff à mão em corte extenso evidente (ERRO
    `fases_obrigatorias` da rodada guillaume). Se o 1º trecho é longo demais para
    gancho, o hook é cortado em HOOK_MAX_S e o resto do trecho vira setup.
    Devolve [] se a lista gerada não valida (nunca grava phases inválido)."""
    if len(segs) < 2 or speed <= 0:
        return []
    bounds, t = [], 0.0
    for a, b in segs:
        t += max(0.0, b - a) / speed
        bounds.append(t)
    n = len(segs)
    mid = list(range(1, n - 1))
    cut = (len(mid) + 1) // 2                     # setup fica com a metade (teto) do miolo
    roles = ["hook"] + ["setup"] * cut + ["tension"] * (len(mid) - cut) + ["payoff"]
    if bounds[0] > HOOK_MAX_S + HOOK_TOL_S:      # 1º trecho longo: hook nos primeiros HOOK_MAX_S
        roles = ["hook", "setup"] + roles[1:]
        edges = [0.0, HOOK_MAX_S, bounds[0]] + bounds[1:]
    else:
        edges = [0.0] + bounds
    brutas = [{"role": r, "start": round(edges[i], 3), "end": round(edges[i + 1], 3)}
              for i, r in enumerate(roles) if edges[i + 1] > edges[i]]
    out: list[dict] = []
    for p in brutas:                              # comprime papéis repetidos adjacentes
        if out and out[-1]["role"] == p["role"]:
            out[-1]["end"] = p["end"]
        else:
            out.append(dict(p))
    from core.phases import validate_phases
    return [] if validate_phases(out, bounds[-1]) else out


def normalize_segments(segs: list[tuple[float, float]], eps: float = 0.02, max_word_overlap: float = 0.35) -> list[tuple[float, float]]:
    """1) palavras do Whisper que se sobrepõem fazem o fim de um trecho passar do início de outro: encurta o que começa antes;
    2) trechos consecutivos na reprodução que são contínuos na origem viram UM (sem emenda nem queda de áudio no meio da frase)."""
    segs = [list(s) for s in segs]
    for x in range(len(segs)):
        for y in range(len(segs)):
            if x != y and segs[x][0] <= segs[y][0] < segs[x][1] and segs[x][1] - segs[y][0] <= max_word_overlap:
                segs[x][1] = segs[y][0]
    out: list[list[float]] = []
    for a, b in segs:
        if out and out[-1][0] <= a <= out[-1][1] + eps:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(round(a, 3), round(b, 3)) for a, b in out]


def find_phrase_played(words: list[dict], phrase: str, segments: list[tuple[float, float]], occurrence: int = 1) -> float | None:
    """Como find_phrase, mas só nas palavras que realmente tocam e na ORDEM DE REPRODUÇÃO (cold open, lacunas dropadas)."""
    played = [w for a, b in segments for w in words if w["s"] >= a - 0.02 and w["e"] <= b + 0.1]
    tgt = [re.sub(r"[^\w']", "", p.lower()) for p in phrase.split()]
    norm = [re.sub(r"[^\w']", "", w["w"].lower()) for w in played]
    for k in range(len(played) - len(tgt) + 1):
        if norm[k:k + len(tgt)] == tgt:
            occurrence -= 1
            if occurrence == 0:
                return played[k]["s"]
    return None


def find_phrase(words: list[dict], phrase: str, lo: float, hi: float, occurrence: int = 1) -> float | None:
    """Tempo de origem em que a N-ésima ocorrência da frase (palavras seguidas, sem pontuação/caixa) começa dentro de [lo, hi]."""
    tgt = [re.sub(r"[^\w']", "", p.lower()) for p in phrase.split()]
    norm = [re.sub(r"[^\w']", "", w["w"].lower()) for w in words]
    for k in range(len(words) - len(tgt) + 1):
        if lo <= words[k]["s"] <= hi and norm[k:k + len(tgt)] == tgt:
            occurrence -= 1
            if occurrence == 0:
                return words[k]["s"]
    return None
