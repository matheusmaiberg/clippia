"""Mineração de momentos por FRASE (não por janela arbitrária), com beat, cobertura e novidade.

Diferenças em relação à heurística `heuristic.py` (que continua sendo o piso do benchmark):

  * R1 fronteira: o span começa em unidade que ABRE frase e termina em unidade que FECHA frase
    (`.`, `?`, `!`). Nunca termina em "...this is so".
  * R2 rendimento: `min_score` + `top="all"` (sem teto arbitrário de 10/30).
  * R3 beat: taxonomia fechada (`BEATS`) com teto absoluto e fracionário por beat; "outro" tem teto.
  * R4 dedupe: Jaccard de 3-gramas > 0.6 ou mesmo beat + mesmo substantivo distintivo.
  * R5 cobertura: cota por bloco de `block_s` segundos antes de completar por score global.
  * R6 novidade: `used_ranges` (clipes existentes/histórico) bloqueiam (`exclude_used`) ou
    descontam (`novelty`) o score.
  * R7 pausa: medida por VAD/energia no wav (quando existe), e as flags são calibradas por
    percentil do próprio corpus — nenhuma flag dispara em >40% das janelas.
  * R8 duração: pico em ~30 s, decaindo até 60 s; hard cap em `max_dur`. Com a banda da campanha
    (`dur_min`/`dur_max`/`dur_alvo`) a curva usa a faixa dela (mesma forma: pico, patamar e cauda negativa).
  * R9 tela: o momento já sai com `overlay` (2 linhas <= 24), `title` e `cta_question`.
  * R10 id estável: `m-<uid_inicial>-<hash curto do span>` (rank não entra).
  * R11 cold open: `cold_open=True` monta `parts` (payoff primeiro) sem repetir unidade.

Puro e determinístico: sem modelo, sem rede. Lê o wav só para o VAD (numpy), e nunca escreve nada.
"""
from __future__ import annotations

import hashlib
import math
import re
import wave
from bisect import bisect_left, bisect_right
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Any, Iterable, Iterator, Sequence

import numpy as np

from core.contracts import UnitIndex, make_moment

VERSION = "1"

BEATS = ("pull_raro", "preco_upgrade", "fail_morte", "historia_pessoal", "reacao_chat",
         "vitoria", "tutorial", "conflito", "outro")

DUR_MIN = 22.0
DUR_MAX = 60.0
DUR_TARGET = 30.0
DUR_SWEET_MAX = 45.0
HOOK_MAX_S = 3.5
PAUSE_MIN_S = 0.35

WEIGHTS = {
    "excl": 1.2, "digit": 0.5, "story": 1.0, "intense": 0.8, "laugh": 1.0,
    "name": 0.15, "filler": -0.6, "after_question": 1.0,
    "continuation_start": -1.5, "hook": 3.0, "payoff": 2.0, "subject": 2.5,
    "profanity": -2.0, "reacao": 3.0, "reacao_cada": 0.6, "dur": 1.5,
    "novelty": -2.0,
}

# --- léxico de beat (fechado) -------------------------------------------------
_BEAT_RX = {
    "pull_raro": re.compile(r"\b(?:pull(?:ed|ing)?|rare|rarity|legendary|mythic|gold|pack|rolled|roll|loot|"
                            r"jackpot|epic|spawn(?:ed)?|secret|hidden|unlock(?:ed)?|drop(?:ped)?)\b", re.I),
    "preco_upgrade": re.compile(r"\b(?:price|prices|cost|costs|expensive|cheap|upgrade|bought|buy|buying|paid|pay|"
                                r"dollars?|bucks?|deal|sale|worth|value)\b", re.I),
    "fail_morte": re.compile(r"\b(?:died?|dead|death|killed?|fell|fail(?:ed)?|lost|lose|losing|missed|miss|botched|"
                             r"screwed|rip|respawn|eliminated|threw it|fucked up|messed up)\b", re.I),
    "historia_pessoal": re.compile(r"\b(?:i remember|when i was|back in|one day|my mom|my dad|my brother|my sister|"
                                   r"my friend|growing up|i used to|last year|yesterday|story|the time i)\b", re.I),
    "reacao_chat": re.compile(r"\b(?:chat|donation|donate|donated|sub|subscriber|raid|viewers?|stream|comment|"
                              r"clip it|clip that|look at chat|in chat)\b", re.I),
    "vitoria": re.compile(r"\b(?:won|win|winning|victory|champion|first place|victory royale|gg|clutch|carried|"
                          r"beat|defeated|number one|top one)\b", re.I),
    "tutorial": re.compile(r"\b(?:how to|you need to|first you|then you|step|tutorial|learn|tip|guide|"
                           r"strategy|trick|the way you|all you have to)\b", re.I),
    "conflito": re.compile(r"\b(?:fight|fighting|beef|argue|arguing|mad|angry|yelled|screamed|versus|vs|"
                           r"complained|blame|toxic|hate|fired|arrested)\b", re.I),
}
_BEAT_PRIORITY = list(BEATS[:-1])

RE_SPONSOR = re.compile(r"promo code|sign up|sportsbook|parlay|\bbet(?:ting)?\b|\bodds\b|presented by|use code|"
                        r"fathead|doublecoverage\d+|(?:using|use) (?:our|the) code|% off|support us|\bmerch\b|signing up", re.I)
RE_CONT = re.compile(r"^(?:and|but|so|because|which|or|then|also)\b", re.I)
RE_PROFANITY = re.compile(r"\b(?:fuck\w*|shit(?:ty)?|bitch|bastard|nigg\w*|cunt|asshole|dick)\b", re.I)
RE_NAME = re.compile(r"\b[A-Z][a-z]{2,}\b")
RE_TOKEN = re.compile(r"[A-Za-z][A-Za-z'’-]{1,}")

STOPWORDS = frozenset("""
a about above after again against all am an and any are aren't as at be because been before being below between both
but by can can't cannot could couldn't did didn't do does doesn't doing don't down during each few for from further
had hadn't has hasn't have haven't having he he'd he'll he's her here here's hers herself him himself his how how's
i i'd i'll i'm i've if in into is isn't it it's its itself let's me more most mustn't my myself no nor not of off on
once only or other ought our ours ourselves out over own same shan't she she'd she'll she's should shouldn't so some
such than that that's the their theirs them themselves then there there's these they they'd they'll they're they've
this those through to too under until up very was wasn't we we'd we'll we're we've were weren't what what's when
when's where where's which while who who's whom why why's with won't would wouldn't you you'd you'll you're you've
your yours yourself yourselves just like really got get getting go going gonna wanna know mean think see look
""".split())

_CTA = {
    "pull_raro": ["Would you chase this pull too?", "Is this the luckiest pull ever?"],
    "preco_upgrade": ["Would you pay that price?", "Is this upgrade worth it?"],
    "fail_morte": ["Would you have survived that?", "Was that the worst fail?"],
    "historia_pessoal": ["Could this happen to you?", "What would you have done?"],
    "reacao_chat": ["Would chat react the same way?", "Did you see that live?"],
    "vitoria": ["Would you call that a win?", "Was that the play of the day?"],
    "tutorial": ["Would you try this trick?", "Did you know this was possible?"],
    "conflito": ["Whose side are you on?", "Was that fair?"],
    "outro": ["What would you do here?", "Did you catch that moment?"],
}


# --- fronteira de frase -------------------------------------------------------
def ends_sentence(u) -> bool:
    return u.text.strip().rstrip("\"'”’)").endswith((".", "?", "!"))


def starts_sentence(idx: UnitIndex, i: int) -> bool:
    return i == 0 or ends_sentence(idx.units[i - 1])


def iter_phrase_spans(idx: UnitIndex, min_dur: float = DUR_MIN, max_dur: float = DUR_MAX,
                      t_min: float = 0.0, exclude: Sequence[tuple[float, float]] = ()) -> Iterator[tuple[int, int]]:
    """(i, j) com i abrindo frase e j fechando frase, min_dur <= dur <= max_dur.

    Para cada início, avança até o primeiro fim de frase com dur >= min_dur e continua enquanto
    couber em max_dur. O espaço de busca cai de "toda sequência contígua" para "toda frase".
    """
    us = idx.units
    n = len(us)
    for i in range(n):
        u0 = us[i]
        if u0.start < t_min or not starts_sentence(idx, i):
            continue
        if any(u0.start < r1 and r0 < u0.end for r0, r1 in exclude):
            continue
        for j in range(i, n):
            end = us[j].end
            d = end - u0.start
            if d > max_dur:
                break
            if d < min_dur or not ends_sentence(us[j]):
                continue
            if any(u0.start < r1 and r0 < end for r0, r1 in exclude):
                continue
            yield i, j


# --- beat / tokens ------------------------------------------------------------
def beat_scores(text: str) -> Counter:
    return Counter({b: len(rx.findall(text)) for b, rx in _BEAT_RX.items() if rx.search(text)})


_STRONG_BEATS = ("fail_morte", "historia_pessoal", "vitoria", "tutorial", "conflito")


def classify_beat(text: str, reaction: bool = False) -> str:
    """Beats específicos mandam; reação acústica vira categoria quando não há assunto claro.

    Reação NÃO é só bônus de score: em gameplay o pico é o próprio momento. Mas ela não
    sobrescreve um beat temático (preço/pull/história), para não apagar a variedade.
    """
    sc = beat_scores(text)
    strong = [b for b in _STRONG_BEATS if sc.get(b)]
    if strong:
        return max(strong, key=lambda b: (sc.get(b, 0), -_STRONG_BEATS.index(b)))
    if reaction and not (sc.get("pull_raro") or sc.get("preco_upgrade")):
        return "reacao_chat"
    if sc:
        return max(_BEAT_PRIORITY, key=lambda b: (sc.get(b, 0), -_BEAT_PRIORITY.index(b)))
    return "reacao_chat" if reaction else "outro"


def content_tokens(text: str) -> set[str]:
    out = set()
    for t in RE_TOKEN.findall(text.lower()):
        t = t.strip("'’-")
        if len(t) >= 3 and t not in STOPWORDS:
            out.add(t)
    return out


def trigrams(text: str) -> set[tuple[str, str, str]]:
    ws = re.findall(r"[a-z0-9']+", text.lower())
    return {(ws[k], ws[k + 1], ws[k + 2]) for k in range(len(ws) - 2)}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


# --- VAD (energia no wav) -----------------------------------------------------
SR = 16000


class VAD:
    """Pausas medidas por energia no wav 16 kHz mono (não por gap de word-timestamp)."""

    def __init__(self, wav: Path, frame_ms: float = 25.0, hop_ms: float = 10.0, margin_db: float = 10.0,
                 min_pause_s: float = PAUSE_MIN_S):
        with wave.open(str(wav)) as w:
            if w.getframerate() != SR or w.getnchannels() != 1:
                raise ValueError(f"{wav.name}: esperado wav {SR} Hz mono")
            x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        frame = max(int(SR * frame_ms / 1000.0), 1)
        hop = max(int(SR * hop_ms / 1000.0), 1)
        n = (len(x) - frame) // hop + 1
        if n <= 0:
            self.runs: list[tuple[float, float]] = []
            return
        idx = np.arange(n) * hop
        x2 = np.asarray(x, dtype=np.float64) ** 2
        cs = np.concatenate([[0.0], np.cumsum(x2)])
        db = 10.0 * np.log10((cs[idx + frame] - cs[idx]) / frame + 1e-12)
        floor = float(np.percentile(db, 5))
        silent = db < floor + margin_db
        hop_s = hop_ms / 1000.0
        runs: list[tuple[float, float]] = []
        k = 0
        while k < n:
            if not silent[k]:
                k += 1
                continue
            a = k
            while k < n and silent[k]:
                k += 1
            t0, t1 = a * hop_s, k * hop_s
            if t1 - t0 >= min_pause_s:
                runs.append((t0, t1))
        self.runs = runs
        self._starts = [r[0] for r in runs]

    def pause_count(self, a: float, b: float, min_pause_s: float = PAUSE_MIN_S) -> int:
        lo, hi = bisect_left(self._starts, a), bisect_right(self._starts, b)
        return sum(1 for t0, t1 in self.runs[lo:hi] if min(t1, b) - max(t0, a) >= min_pause_s)


# --- score --------------------------------------------------------------------
def dur_bonus(d: float, lo: float = DUR_MIN, hi: float = DUR_MAX, alvo: float = DUR_TARGET,
              sweet: float = DUR_SWEET_MAX) -> float:
    """Pico determinístico em `alvo`, cai até 0 em `sweet` e fica negativo até `hi`.

    Sem banda de campanha: 22 s → 30 s → 45 s → 60 s (a forma de sempre). Com a banda da campanha
    (`lo`, `hi`, `alvo`), o `sweet` é a metade do caminho alvo→máximo: MESMA FORMA, escala da campanha.
    """
    if d < lo:
        return -1.0 * (lo - d) / 5.0
    if d <= alvo:
        if alvo <= lo:                                 # pico no mínimo: desce desde `lo` (sem divisão por zero)
            return 1.0 - (d - lo) / (hi - lo)
        return (d - lo) / (alvo - lo)
    if d <= sweet:
        if sweet <= alvo:
            return 1.0
        return 1.0 - (d - alvo) / (sweet - alvo)
    if hi <= sweet:
        return 0.0
    return -0.3 * (d - sweet) / (hi - sweet)


def _alvo_sweet(dur_alvo: float | None, lo: float, hi: float) -> tuple[float, float]:
    """(alvo, sweet) do bônus de duração: com a campanha, o alvo é dela e o `sweet` fica no meio do
    caminho alvo→máximo (mesma forma da curva de sempre); sem campanha, as constantes locais."""
    if dur_alvo is None:
        return DUR_TARGET, min(DUR_SWEET_MAX, hi)
    alvo = min(max(float(dur_alvo), lo), hi)
    return alvo, min((alvo + hi) / 2.0, hi)


def _unit_features(text: str) -> dict[str, float]:
    from .heuristic import unit_features
    return unit_features(text)


def stable_id(idx: UnitIndex, i: int, j: int) -> str:
    """R10: id derivado do uid de início + hash curto do span (rank não entra)."""
    u0, u1 = idx.units[i], idx.units[j]
    h = hashlib.sha1(f"{u0.uid}|{u1.uid}|{u0.start:.3f}|{u1.end:.3f}".encode()).hexdigest()[:4]
    return f"m-{u0.uid}-{h}"


def _clean_line(txt: str, limit: int = 24) -> str:
    txt = re.sub(r"[^A-Za-z0-9' ]+", " ", txt).strip()
    txt = " ".join(txt.split()).upper()
    if len(txt) <= limit:
        return txt
    cut = txt[:limit + 1].rsplit(" ", 1)[0].strip()
    return (cut or txt[:limit]).rstrip(" ,.;:-")


def overlay_text(idx: UnitIndex, i: int, j: int, subjects: Sequence[str] = ()) -> list[str]:
    """R9: 2 linhas de tela, <= 24 caracteres, derivadas da fala (sem inventar fato)."""
    us = idx.units
    first_end = i
    while first_end < j and not ends_sentence(us[first_end]):
        first_end += 1
    text = " ".join(u.text for u in us[i:first_end + 1])
    names = [s for s in subjects if s and s.lower() in text.lower()]
    subject = names[0] if names else ""
    toks = [t for t in RE_TOKEN.findall(text) if t.lower() not in STOPWORDS and t.lower() not in subject.lower().split()]
    continue_toks = []
    if first_end < j:
        continue_toks = [t for t in RE_TOKEN.findall(us[first_end + 1].text) if t.lower() not in STOPWORDS]
    line1 = _clean_line(subject or " ".join(toks[:2]))
    rest = toks if not subject else toks
    line2 = _clean_line(" ".join(rest[:4]) if rest else " ".join(continue_toks[:4]))
    if not line2:
        line2 = _clean_line(" ".join(continue_toks[:4]))
    if not line1:
        line1 = _clean_line(" ".join((rest or continue_toks)[:2]))
    return [line1, line2] if line2 else [line1]


def title_text(idx: UnitIndex, i: int, j: int, subjects: Sequence[str] = ()) -> str:
    us = idx.units
    first_end = i
    while first_end < j and not ends_sentence(us[first_end]):
        first_end += 1
    txt = " ".join(u.text for u in us[i:first_end + 1]).strip()
    txt = re.sub(r"\s+", " ", txt)
    if len(txt) > 100:
        txt = txt[:97].rsplit(" ", 1)[0] + "..."
    return txt[:1].upper() + txt[1:] if txt else ""


def cta_question(beat: str, seed: str) -> str:
    opts = _CTA.get(beat, _CTA["outro"])
    return opts[int(hashlib.sha1(seed.encode()).hexdigest(), 16) % len(opts)]


def _best_hook(idx: UnitIndex, i: int, j: int) -> tuple[str, str]:
    from . import features
    us = idx.units
    start = us[i].start
    cands: list[tuple[float, int]] = []
    for k in range(i, j + 1):
        u = us[k]
        if u.start - start > HOOK_MAX_S:
            break
        if u.dur > HOOK_MAX_S:
            continue
        sc = features.hook_score(idx, k)
        if sc > 0:
            cands.append((sc, k))
    if cands:
        sc, k = max(cands)
        return us[k].text.strip(), us[k].uid
    return us[i].text.strip(), us[i].uid


def _overlaps_used(a: float, b: float, used: Sequence[tuple[float, float]], ratio: float = 0.35) -> bool:
    if b <= a:
        return False
    return any(min(b, u1) - max(a, u0) >= ratio * min(b - a, u1 - u0) for u0, u1 in used if min(b, u1) > max(a, u0))


# --- candidatos ---------------------------------------------------------------
def build_candidates(idx: UnitIndex, *, min_dur: float = DUR_MIN, max_dur: float = DUR_MAX,
                     t_min: float = 0.0, exclude: Sequence[tuple[float, float]] = (),
                     subjects: Sequence[str] = (), signals: dict[str, dict] | None = None,
                     used_ranges: Sequence[tuple[float, float]] = (), novelty: bool = False,
                     exclude_used: bool = False, vad: VAD | None = None,
                     dur_alvo: float | None = None,
                     reacao_weight: float | None = None) -> list[dict]:
    us = idx.units
    W = WEIGHTS
    alvo, sweet = _alvo_sweet(dur_alvo, min_dur, max_dur)
    feats = [_unit_features(u.text) for u in us]
    uscore = [sum(W[k] * v for k, v in f.items() if k in W) for f in feats]
    pre = [0.0]
    for s in uscore:
        pre.append(pre[-1] + s)
    pre_sp = [0]
    for f in feats:
        pre_sp.append(pre_sp[-1] + int(f["sponsor"] > 0))

    cands: list[dict] = []
    for i, j in iter_phrase_spans(idx, min_dur, max_dur, t_min, exclude):
        if pre_sp[j + 1] - pre_sp[i]:
            continue
        a, b = us[i].start, us[j].end
        d = b - a
        if _overlaps_used(a, b, used_ranges) and exclude_used:
            continue
        text = " ".join(u.text for u in us[i:j + 1])
        sc = (pre[j + 1] - pre[i]) / d * 30.0
        if i > 0 and us[i - 1].text.rstrip().endswith("?"):
            sc += W["after_question"]
        if RE_CONT.match(us[i].text):
            sc += W["continuation_start"]

        from . import features
        hook, hook_uid = _best_hook(idx, i, j)
        hook_val = min(max(features.hook_score(idx, idx.pos[hook_uid]) / 5.0, 0.0), 1.0)
        payoff_val = min(max(features.payoff_score(idx, j) / 5.0, 0.0), 1.0)
        early = " ".join(u.text for u in us[i:j + 1] if u.start - a <= HOOK_MAX_S)
        names = [s.lower() for s in subjects if s and s.strip()]
        subject_ok = any(n in early.lower() for n in names) if names else bool(RE_NAME.search(early))
        prof = min(len(RE_PROFANITY.findall(text)), 3) / 3.0
        sc += (W["hook"] * hook_val + W["payoff"] * payoff_val
               + W["subject"] * (1 if subject_ok else -1) + W["profanity"] * prof
               + W["dur"] * dur_bonus(d, lo=min_dur, hi=max_dur, alvo=alvo, sweet=sweet))

        marks = [signals[u.uid] for u in us[i:j + 1] if signals and u.uid in signals]
        exc = max((m.get("excitacao", 0.0) for m in marks), default=0.0)
        n_re = sum(1 for m in marks if m.get("reacao"))
        if marks and (exc > 0 or n_re):
            w_re = W["reacao"] if reacao_weight is None else reacao_weight
            sc += w_re * exc + W["reacao_cada"] * n_re
        reaction = bool(n_re or exc >= 0.6)
        if novelty and used_ranges:
            # desconta proporcionalmente ao trecho já usado (não esconde o material: ranqueia abaixo)
            ov = sum(max(0.0, min(b, u1) - max(a, u0)) for u0, u1 in used_ranges)
            sc += W["novelty"] * min(ov / d, 1.0)

        beat = classify_beat(text, reaction)
        pauses = vad.pause_count(a, b) if vad else 0
        wpm = len(text.split()) * 60.0 / max(d, 1e-6)
        cands.append({
            "i": i, "j": j, "start": a, "end": b, "dur": d, "text": text, "score": sc,
            "beat": beat, "hook": hook, "hook_uid": hook_uid, "hook_val": round(hook_val, 3),
            "payoff": round(payoff_val, 3), "subject_ok": bool(subject_ok),
            "profanity": round(prof, 3), "pauses": pauses, "wpm": round(wpm, 1),
            "reaction": reaction, "tokens": content_tokens(text), "tri": trigrams(text),
            "flags": [],
        })
    _calibrate_flags(cands)
    return cands


def _calibrate_flags(cands: list[dict]) -> None:
    """R7: flags por percentil do próprio corpus; nenhuma passa de ~35-40%."""
    if not cands:
        return
    pauses = sorted(c["pauses"] for c in cands)
    wpms = sorted(c["wpm"] for c in cands)
    p_cut = pauses[min(int(len(pauses) * 0.75), len(pauses) - 1)]
    w_cut = wpms[max(int(len(wpms) * 0.35) - 1, 0)]
    for c in cands:
        f = []
        if c["hook_val"] < 0.25:
            f.append("gancho_fraco")
        if not c["subject_ok"]:
            f.append("gancho_sem_sujeito")
        if c["payoff"] < 0.25:
            f.append("payoff_fraco")
        if c["profanity"]:
            f.append("palavrao")
        if c["pauses"] > 0 and c["pauses"] >= p_cut:
            f.append("pausas_demais")
        if c["wpm"] <= w_cut:
            f.append("wpm_baixo")
        c["flags"] = sorted(f)


# --- seleção ------------------------------------------------------------------
def _same_topic(a: dict, b: dict, distinctive: set[str]) -> bool:
    return a["beat"] == b["beat"] and bool((a["tokens"] & b["tokens"]) & distinctive)


def select(cands: list[dict], *, top: int | None = None, min_score: float = 0.0,
           max_per_beat: int = 3, max_per_beat_frac: float = 0.25, max_outro_frac: float = 0.15,
           block_s: float = 0.0) -> list[dict]:
    pool = [c for c in cands if c["score"] >= min_score]
    if not pool:
        return []
    df = Counter(t for c in pool for t in c["tokens"])
    limit_distinct = max(3, int(len(pool) * 0.02))
    distinctive = {t for t, n in df.items() if n <= limit_distinct}
    chosen: list[dict] = []
    order = sorted(pool, key=lambda x: -x["score"])
    # Com `top="all"` não existe teto absoluto de 3 por beat: manda o teto fracionário (25%),
    # senão 9 beats x 3 nunca chegam aos 100+ publicáveis do R2. Com top finito, vale o absoluto.
    abs_cap = max_per_beat if top is not None and top > 0 else len(pool)

    def overlaps(c: dict) -> bool:
        return any(c["i"] <= x["j"] and c["j"] >= x["i"] for x in chosen)

    def duplicate(c: dict) -> bool:
        # Texto quase idêntico: sempre. Mesmo beat + mesmo substantivo: só perto no tempo
        # (mesma piada/payoff). O substantivo pode voltar 20 min depois sem ser repetição.
        return any(jaccard(c["tri"], x["tri"]) > 0.6
                   or (abs(c["start"] - x["start"]) <= 180.0 and _same_topic(c, x, distinctive))
                   for x in chosen)

    def can(c: dict) -> bool:
        return (not overlaps(c)
                and sum(1 for x in chosen if x["beat"] == c["beat"]) < abs_cap
                and not duplicate(c))

    def cap_for(beat: str, total: int) -> int:
        if beat == "outro":
            return max(0, math.floor(max_outro_frac * total))
        return max(1, math.floor(max_per_beat_frac * total))

    # R5 + R3 juntos: em modo bloco, cada bloco escolhe até `per_block` momentos com no máximo
    # UM por beat (diversidade local). Isso garante cobertura e já limita cada beat a ~20% do total.
    if block_s > 0:
        blocks: dict[int, list[dict]] = {}
        for c in order:
            blocks.setdefault(int(((c["start"] + c["end"]) / 2) // block_s), []).append(c)
        per_block = 6
        if top is not None and top > 0 and blocks:
            per_block = max(1, math.ceil(top / len(blocks)))
        for _b, items in sorted(blocks.items()):
            local: Counter = Counter()
            picked = 0
            for c in items:                         # 1ª passada: um por beat
                if picked >= per_block:
                    break
                if local[c["beat"]] or not can(c):
                    continue
                chosen.append(c)
                local[c["beat"]] += 1
                picked += 1
            for c in items:                         # 2ª passada: completa o bloco (beats repetidos)
                if picked >= per_block:
                    break
                if c in chosen or not can(c):
                    continue
                chosen.append(c)
                picked += 1

    # Completa até o `top` (quando finito) por score global.
    limit = top if top is not None and top > 0 else len(pool)
    for c in order:
        if len(chosen) >= limit:
            break
        if c not in chosen and can(c):
            chosen.append(c)

    # Teto fracionário sobre um ALVO ESTÁVEL (o total antes dos cortes). Usar o total que
    # encolhe fazia cascata (104 -> 49); com alvo estável, corta o excedente e repõe com os
    # beats subrepresentados até voltar ao alvo, então count/target <= fração.
    target = len(chosen)
    if target and len({x["beat"] for x in chosen}) >= 4:
        def trim() -> None:
            for _ in range(300):
                total = len(chosen)
                counts = Counter(x["beat"] for x in chosen)
                over = [b for b, n in counts.items() if n > cap_for(b, total)]
                if not over:
                    return
                b = max(over, key=lambda k: counts[k] - cap_for(k, total))
                chosen.remove(min((x for x in chosen if x["beat"] == b), key=lambda x: x["score"]))

        trim()
        # Repõe com beats subrepresentados até o alvo. O teto cresce com o total, então um
        # candidato abaixo do teto no momento da inserção continua válido no fim.
        counts = Counter(x["beat"] for x in chosen)
        for c in order:
            if len(chosen) >= target:
                break
            if c in chosen or overlaps(c) or duplicate(c):
                continue
            if counts.get(c["beat"], 0) < cap_for(c["beat"], len(chosen) + 1):
                chosen.append(c)
                counts[c["beat"]] = counts.get(c["beat"], 0) + 1
        trim()

    chosen.sort(key=lambda x: -x["score"])
    return chosen


# --- cold open / momento ------------------------------------------------------
def _cold_parts(idx: UnitIndex, i: int, j: int) -> list[dict] | None:
    """R11: payoff (última unidade, se cabe nos 3,5 s) primeiro; corpo cronológico sem repetir unidade."""
    us = idx.units
    if j <= i or us[j].dur > HOOK_MAX_S - 0.1:
        return None
    hook = {"role": "hook", "u_start": us[j].uid, "u_end": us[j].uid}
    if j - 1 == i:
        return [hook, {"role": "payoff", "u_start": us[i].uid, "u_end": us[i].uid}]
    m = (i + (j - 1)) // 2
    body = [{"role": "setup", "u_start": us[i].uid, "u_end": us[m].uid}]
    if m + 1 <= j - 1:
        body.append({"role": "payoff", "u_start": us[m + 1].uid, "u_end": us[j - 1].uid})
    else:
        body[0]["role"] = "payoff"
    return [hook] + body


def to_moment(idx: UnitIndex, c: dict, rank: int, *, subjects: Sequence[str] = (),
              cold_open: bool = False) -> dict:
    i, j = c["i"], c["j"]
    cid = stable_id(idx, i, j)
    overlay = overlay_text(idx, i, j, subjects)
    title = title_text(idx, i, j, subjects)
    cta = cta_question(c["beat"], cid)
    reason = (f"beat={c['beat']}, dur={c['dur']:.0f}s, score={c['score']:.2f}"
              + (f", {c['pauses']} pausa(s)" if c["pauses"] else ""))
    flags = {"qualidade": {"flags": c["flags"], "hook_val": c["hook_val"], "payoff": c["payoff"],
                           "subject_ok": c["subject_ok"], "pauses": c["pauses"], "wpm": c["wpm"]}}
    parts = _cold_parts(idx, i, j) if cold_open else None
    if parts:
        m = make_moment(idx, cid, rank, idx.units[i].uid, idx.units[j].uid, c["score"],
                        idx.units[j].text.strip(), reason, c["beat"], flags, parts=parts,
                        overlay=overlay, title=title)
    else:
        m = make_moment(idx, cid, rank, idx.units[i].uid, idx.units[j].uid, c["score"],
                        c["hook"], reason, c["beat"], flags, overlay=overlay, title=title)
    m["cta_question"] = cta
    return m


def find_phrases(idx: UnitIndex, *, min_dur: float = DUR_MIN, max_dur: float = DUR_MAX, t_min: float = 0.0,
                 exclude: Sequence[tuple[float, float]] = (), top: int | None = None, min_score: float = 0.0,
                 subjects: Sequence[str] = (), signals: dict[str, dict] | None = None,
                 used_ranges: Sequence[tuple[float, float]] = (), novelty: bool = False,
                 exclude_used: bool = False, max_per_beat: int = 3, max_per_beat_frac: float = 0.25,
                 max_outro_frac: float = 0.15, block_s: float = 0.0, cold_open: bool = False,
                 wav: Path | None = None, vad: VAD | None = None,
                 dur_alvo: float | None = None,
                 reacao_weight: float | None = None) -> tuple[list[dict], dict]:
    """Mina a live inteira e devolve (momentos, métricas). Nenhum modelo, nenhuma rede.
    `dur_alvo` = alvo da banda da campanha (pico do bônus de duração); sem ele, a forma de sempre."""
    if vad is None and wav is not None and Path(wav).exists():
        try:
            vad = VAD(Path(wav))
        except (ValueError, OSError):
            vad = None
    cands = build_candidates(idx, min_dur=min_dur, max_dur=max_dur, t_min=t_min, exclude=exclude,
                             subjects=subjects, signals=signals, used_ranges=used_ranges,
                             novelty=novelty, exclude_used=exclude_used, vad=vad, dur_alvo=dur_alvo,
                             reacao_weight=reacao_weight)
    chosen = select(cands, top=top, min_score=min_score, max_per_beat=max_per_beat,
                    max_per_beat_frac=max_per_beat_frac, max_outro_frac=max_outro_frac, block_s=block_s)
    # R7: recalibra as flags no corpus ENTREGUE (não nos 8801 candidatos), senão uma flag
    # saturada por candidatos ruins ainda aparece em metade dos clipes escolhidos.
    _calibrate_flags(chosen)
    moments = [to_moment(idx, c, n, subjects=subjects, cold_open=cold_open)
               for n, c in enumerate(chosen, start=1)]
    durs = [c["dur"] for c in chosen]
    met = {
        "candidatos": len(cands), "selecionados": len(chosen),
        "duracao_mediana": round(median(durs), 2) if durs else 0.0,
        "beats": dict(Counter(c["beat"] for c in chosen)),
        "menor_score": round(min((c["score"] for c in chosen), default=0.0), 3),
        "vad": bool(vad), "cold_open": bool(cold_open),
    }
    return moments, met
