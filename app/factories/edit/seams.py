"""Emendas: mede a energia do áudio MANTIDO nas bordas dos trechos e leva cada borda ao vale de silêncio mais próximo.

Por quê: o Whisper cola as palavras e erra ±50–100 ms; cortar no tempo dele deixava a emenda em cima de fala. O alinhamento forçado
(`align`) deu ~20 ms de precisão, mas fala contínua continua sem silêncio entre palavras.

Critério (corrigido): uma EMENDA junta o fim do trecho A (o que sobra antes do corte) com o começo do trecho B (o que sobra depois). Ela é limpa
quando pelo menos UM dos dois lados é silêncio (fim de palavra seguido de pausa, ou início de palavra depois de pausa: o ouvido não nota a junção).
É emenda ruim só quando os DOIS lados têm fala (cortamos no meio do som). O texto propõe o corte, o áudio decide.
"""
from __future__ import annotations

import re
import wave
from pathlib import Path

import numpy as np

SR = 16000


class Audio:
    def __init__(self, wav: Path):
        with wave.open(str(wav)) as w:
            if w.getframerate() != SR or w.getnchannels() != 1:
                raise ValueError(f"{wav.name}: esperado wav 16 kHz mono")
            self.x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
        n = len(self.x) // 160
        rms10 = np.sqrt(np.mean(self.x[: n * 160].reshape(n, 160) ** 2, axis=1) + 1e-9)
        self.floor_db = float(20 * np.log10(np.percentile(rms10, 5) / 32768 + 1e-9))      # piso de ruído do episódio

    def db(self, t0: float, t1: float) -> float:
        a, b = max(int(t0 * SR), 0), min(int(t1 * SR), len(self.x))
        if b <= a:
            return -120.0
        return float(20 * np.log10(np.sqrt(np.mean(self.x[a:b] ** 2) + 1e-9) / 32768 + 1e-9))

    def threshold(self, margin_db: float = 10.0) -> float:
        return self.floor_db + margin_db


def kept_db(au: Audio, t: float, side: str, dur: float = 0.015) -> float:
    """Energia do áudio que SOBRA junto da borda: fim do trecho = os `dur` s antes de t; começo do trecho = os `dur` s depois de t."""
    return au.db(t - dur, t) if side == "end" else au.db(t, t + dur)


def _word_in_range(words: list[dict], old: float, new: float) -> bool:
    """Mover a borda de `old` para `new` engoliria ou traria uma palavra inteira?"""
    lo, hi = min(old, new), max(old, new)
    if hi - lo < 1e-6:
        return False
    return any(w["s"] >= lo - 0.01 and w["e"] <= hi + 0.01 and w["e"] - w["s"] > 0.02 for w in words)


def _inside_word(words: list[dict], c: float, eps: float = 0.02) -> bool:
    """`c` cai no INTERIOR de uma palavra (fora da folga de borda)? Cortar aí come fonema."""
    return any(w["s"] + eps < c < w["e"] - eps for w in words)


def snap(au: Audio, words: list[dict], t: float, side: str, window_s: float = 0.12, margin_db: float = 10.0,
         step_s: float = 0.005, prefer_expand: bool = True,
         lo_bound: float | None = None, hi_bound: float | None = None) -> tuple[float, bool, float]:
    """-> (borda nova, lado mantido ficou em silêncio?, energia do lado mantido). Sem vale a borda NÃO se move.

    Nunca pousa no interior de uma palavra: se `t` está dentro de uma palavra (ex.:
    `--segs` manual no meio dela), a busca EXPANDE até cobrir a palavra inteira e o
    silêncio seguinte, ou recua ao silêncio anterior — cortar no meio ("swimming."
    virando "for", final truncado) vira palavra inteira mantida ou palavra inteira fora.
    Em empate de vale, prefere EXPANDIR (manter a palavra) a recuar (descartá-la).
    `lo_bound`/`hi_bound`, quando dados, limitam a busca (ex.: não aproximar da fala além da margem)."""
    thr = au.threshold(margin_db)
    orig = kept_db(au, t, side)
    lo, hi = t - window_s, t + window_s
    for w in words:                               # borda dentro de palavra: abre a janela até fora dela
        if w["s"] + 0.02 < t < w["e"] - 0.02:
            lo = min(lo, w["s"] - 0.05)
            hi = max(hi, w["e"] + 0.05)
    if lo_bound is not None:
        lo = max(lo, lo_bound)
    if hi_bound is not None:
        hi = min(hi, hi_bound)
    cands = []                                    # (c, db, expandir) — nunca dentro de palavra
    c = lo
    while c <= hi + 1e-9:
        if c >= 0 and not _inside_word(words, c) and not _word_in_range(words, t, c):
            cands.append((c, kept_db(au, c, side), (c - t) if side == "end" else (t - c)))
        c += step_s
    quietos = [x for x in cands if x[1] <= thr]
    if not quietos:
        return round(t, 3), False, orig
    # Entre os vales (<= limiar): preferir expandir (manter fala) ou contrair (cortar silêncio).
    sign = 1 if prefer_expand else -1
    best_t, best_db, _ = max(quietos, key=lambda x: (sign * x[2], -x[1]))
    return round(best_t, 3), True, best_db


def _overlaps(segs: list[list[float]], skip: int, a: float, b: float) -> bool:
    return any(k != skip and a < s[1] and s[0] < b for k, s in enumerate(segs))


def relocate(au: Audio, words: list[dict], units: list, segs: list[list[float]], i: int, side: str, max_add_s: float = 0.6,
             max_add_words: int = 2, max_cut_s: float = 0.8) -> tuple[float, str] | None:
    """Borda sem vale: tenta outro ponto de corte em FRONTEIRA DE FRASE (unidade) com vale. 1º EXPANDE (traz pouca fala: <= 0,6 s e 2 palavras),
    2º ENCOLHE no máx. `max_cut_s`. Limites pequenos de propósito: o motor nunca desfaz uma decisão editorial (frase cortada de propósito)."""
    a, b = segs[i]
    t = a if side == "start" else b
    if side == "start":
        cands = [("expandiu", u.start) for u in reversed(units) if t - max_add_s <= u.start < t - 0.05]
        cands += [("encolheu", u.start) for u in units if t + 0.05 < u.start < min(b - 1.0, t + max_cut_s)]
    else:
        cands = [("expandiu", u.end) for u in units if t + 0.05 < u.end <= t + max_add_s]
        cands += [("encolheu", u.end) for u in reversed(units) if max(a + 1.0, t - max_cut_s) < u.end < t - 0.05]
    for how, c in cands:
        nt, found, _ = snap(au, words, c, side)
        if not found:
            continue
        lo, hi = (nt, b) if side == "start" else (a, nt)
        if hi - lo < 1.0 or _overlaps(segs, i, lo, hi):
            continue
        added = [w for w in words if (nt <= w["s"] < t if side == "start" else t <= w["s"] < nt)] if how == "expandiu" else []
        if how == "expandiu" and (len(added) > max_add_words or abs(nt - t) > max_add_s):
            continue
        return nt, how
    return None


def dead_air_gaps(words: list[dict], segs: list[tuple[float, float]], min_gap_s: float = 0.45) -> list[dict]:
    """Silêncios embutidos nos trechos: intervalos sem palavra (cabeça, entre falas e cauda de cada trecho)
    maiores que `min_gap_s`, por palavra do alinhamento/transcrição. Só leitura — quem corta é `trim_dead_air`.
    -> [{trecho, de, ate, dur_s}] em segundos da ORIGEM."""
    out = []
    for i, (a, b) in enumerate(segs):
        ws = sorted((w for w in words if w["e"] > a and w["s"] < b), key=lambda w: w["s"])
        bounds = [(a, ws[0]["s"])] if ws else []
        bounds += [(p["e"], n["s"]) for p, n in zip(ws, ws[1:])]
        if ws:
            bounds.append((ws[-1]["e"], b))
        for g0, g1 in bounds:
            if g1 - g0 > min_gap_s:
                out.append({"trecho": i, "de": round(float(g0), 3), "ate": round(float(g1), 3),
                            "dur_s": round(float(g1 - g0), 3)})
    return out


def filler_candidates(words: list[dict], segs: list[tuple[float, float]], filler_regex, filler_max_words=5) -> list[dict]:
    """Fase 2 (PRD dead-air): candidatos a filler DENTRO dos trechos tocados, por regra explicita da
    receita (`cut_rules.filler_regex`/`filler_max_words`, mesmo conceito de `resolve.segments_from_units`).
    Deterministico e SO LEITURA: nao muta `words`/`segs` nem devolve trechos novos — quem reporta e
    `preflight.filler_findings` (AVISO); corte de filler e Fase 3 opt-in.
    Fronteira de palavra = invariante anti-falso-positivo: a sequencia candidata e de palavras inteiras
    (1..`filler_max_words`) e o regex precisa consumir a sequencia TODA (`match` ate o fim), entao
    "umbrella"/"yours"/"knowledge" nunca casam "um"/"you know". Varredura gulosa pela maior sequencia.
    -> [{trecho, de, ate, texto}] em segundos da ORIGEM."""
    try:
        max_words = int(filler_max_words)
    except (TypeError, ValueError):
        max_words = 5
    if max_words < 1 or not filler_regex:
        return []
    patterns = []
    for p in filler_regex:
        if not isinstance(p, str):
            continue
        try:
            patterns.append(re.compile(p))
        except re.error:
            continue                    # regex invalida na receita nao pode derrubar o preflight
    if not patterns:
        return []

    def _s(w):
        return w.get("s", w.get("start"))

    def _e(w):
        return w.get("e", w.get("end"))

    def _txt(w):
        return str(w.get("w", w.get("word", "")) or "").strip()

    out: list[dict] = []
    for i, (a, b) in enumerate(segs):
        ws = sorted((w for w in words if _s(w) is not None and _e(w) is not None and _txt(w)
                     and _e(w) > a and _s(w) < b), key=lambda w: _s(w))
        k = 0
        while k < len(ws):
            hit = None
            for n in range(min(max_words, len(ws) - k), 0, -1):    # maior sequencia primeiro (you know what... > you know)
                text = " ".join(_txt(w).lower() for w in ws[k:k + n])
                if any((m := r.match(text)) and m.end() == len(text) for r in patterns):
                    hit = n
                    break
            if hit is None:
                k += 1
                continue
            out.append({"trecho": i, "de": round(float(_s(ws[k])), 3), "ate": round(float(_e(ws[k + hit - 1])), 3),
                        "texto": " ".join(_txt(w) for w in ws[k:k + hit])})
            k += hit
    return out


def trim_dead_air(words: list[dict], segs: list[tuple[float, float]], au: Audio | None = None,
                  keep_s: float = 0.25, min_gap_s: float = 0.45) -> tuple[list[list[float]], list[dict]]:
    """Corte seco do tempo morto DENTRO dos trechos: cada silêncio maior que `min_gap_s` entre falas
    (e nas cabeças/caudas do trecho) encolhe para `keep_s` no total, meio a meio dos dois lados.
    Com `au` (wav do episódio), cada borda nova é levada ao vale de silêncio com `snap` (dentro da
    faixa segura [palavra+keep_s/2, ...]); sem vale seguro, mantém a margem por palavra (`keep_s/2`)
    em vez de pular o gap. Nunca corta o interior de palavra. -> (novos trechos, relatório do que saiu)."""
    out: list[list[float]] = []
    report: list[dict] = []
    for (a, b) in segs:
        gaps = dead_air_gaps(words, [(a, b)], min_gap_s)
        cuts = []          # (fim da peça mantida, início da próxima, metadados do gap)
        for g in gaps:
            lo, hi = g["de"], g["ate"]
            left = lo + keep_s / 2 if lo > a else lo
            right = hi - keep_s / 2 if hi < b else hi
            origem_inicio = "borda_segmento" if lo <= a else "margem_palavra"
            origem_fim = "borda_segmento" if hi >= b else "margem_palavra"
            if au is not None:
                win = max(0.05, (hi - lo - keep_s) / 2)
                floor = lo + keep_s / 2
                ceil = hi - keep_s / 2
                if lo > a:
                    nt, found, _ = snap(au, words, left, "end", window_s=win, prefer_expand=False,
                                        lo_bound=floor, hi_bound=ceil)
                    if found and floor <= nt <= ceil:
                        left = nt
                        origem_inicio = "snap"
                    else:
                        origem_inicio = "margem_palavra"  # sem vale seguro no intervalo: mantém margem (não corta fala)
                if hi < b:
                    nt, found, _ = snap(au, words, right, "start", window_s=win, prefer_expand=False,
                                        lo_bound=max(floor, left), hi_bound=ceil)
                    if found and max(floor, left) <= nt <= ceil:
                        right = nt
                        origem_fim = "snap"
                    else:
                        origem_fim = "margem_palavra"  # sem vale seguro no intervalo: mantém margem (não corta fala)
            if right - left <= 0.05:
                continue
            cuts.append((left, right, g, origem_inicio, origem_fim))
        cur = a
        pieces = []
        for left, right, g, origem_inicio, origem_fim in cuts:
            if left > cur:
                pieces.append([round(cur, 3), round(left, 3)])
            report.append({"de": round(float(left), 3), "ate": round(float(right), 3),
                           "removido_s": round(float(right - left), 3),
                           "trecho": int(g.get("trecho", 0)),
                           "gap_de": round(float(g["de"]), 3), "gap_ate": round(float(g["ate"]), 3),
                           "gap_dur_s": round(float(g["dur_s"]), 3),
                           "origem_inicio": origem_inicio, "origem_fim": origem_fim})
            cur = right
        if b > cur:
            pieces.append([round(cur, 3), round(float(b), 3)])
        out += [p for p in pieces if p[1] - p[0] >= 0.3]
    return out, report


def seam_levels(au: Audio, segs: list[tuple[float, float]]) -> list[dict]:
    """Por emenda interna: energia do fim mantido de A (`fim_db`) e do começo mantido de B (`inicio_db`). Emenda ruim = os dois acima do limiar."""
    out = []
    for i in range(len(segs) - 1):
        if abs(segs[i][1] - segs[i + 1][0]) < 0.03:
            continue
        out.append({"emenda": i, "fim_db": round(kept_db(au, segs[i][1], "end"), 1), "inicio_db": round(kept_db(au, segs[i + 1][0], "start"), 1)})
    return out


def is_bad(level: dict, thr_db: float) -> bool:
    return min(level["fim_db"], level["inicio_db"]) > thr_db


def snap_segments(au: Audio, words: list[dict], segs: list[tuple[float, float]], units: list | None = None, **kw) -> tuple[list[tuple[float, float]], list[dict]]:
    """1) leva cada borda ao vale do seu lado mantido; 2) nas emendas que seguem com fala dos DOIS lados, tenta realocar uma das bordas.
    -> (novos trechos, relatório por emenda: antes/depois e ação)."""
    out: list[list[float]] = [list(s) for s in segs]
    for i, (a, b) in enumerate(segs):
        for side, t in (("start", a), ("end", b)):
            if side == "start" and i > 0 and abs(segs[i - 1][1] - a) < 0.03:                # contínuo com o trecho anterior
                continue
            if side == "end" and i + 1 < len(segs) and abs(segs[i + 1][0] - b) < 0.03:
                continue
            nt, _, _ = snap(au, words, t, side, **kw)
            out[i][0 if side == "start" else 1] = nt
    for i in range(len(out)):                                    # o snap nunca cria sobreposição na origem: a borda que invadiu volta ao original
        for j in range(len(out)):
            if i != j and out[i][0] < out[j][1] and out[j][0] < out[i][1]:
                if out[i][1] != segs[i][1] and out[i][1] > out[j][0] >= out[i][0]:
                    out[i][1] = segs[i][1]
                if out[i][0] != segs[i][0] and out[i][0] < out[j][1] <= out[i][1]:
                    out[i][0] = segs[i][0]
    thr = au.threshold()
    report: list[dict] = []
    for i in range(len(out) - 1):
        if abs(out[i][1] - out[i + 1][0]) < 0.03:
            continue
        before = seam_levels(au, [tuple(segs[i]), tuple(segs[i + 1])])
        if not before:
            continue
        lv = seam_levels(au, [tuple(out[i]), tuple(out[i + 1])])[0]
        acao = "snap" if (abs(out[i][1] - segs[i][1]) > 0.004 or abs(out[i + 1][0] - segs[i + 1][0]) > 0.004) else "-"
        if is_bad(lv, thr) and units:
            for j, side in ((i, "end"), (i + 1, "start")):
                r = relocate(au, words, units, out, j, side)
                if r:
                    out[j][1 if side == "end" else 0] = r[0]
                    acao = r[1]
                    lv = seam_levels(au, [tuple(out[i]), tuple(out[i + 1])])[0]
                    if not is_bad(lv, thr):
                        break
        report.append({"emenda": i, "antes_db": [before[0]["fim_db"], before[0]["inicio_db"]], "depois_db": [lv["fim_db"], lv["inicio_db"]],
                       "ruim_antes": is_bad(before[0], thr), "ruim_depois": is_bad(lv, thr), "acao": acao})
    return [(round(a, 3), round(b, 3)) for a, b in out], report
