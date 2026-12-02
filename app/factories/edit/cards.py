"""Cartões da metade de baixo (receita `split-cards`, contrato `split_cards/1`): um cartão por ideia, trocando a cada 2-5 s, desenhados em ASS
(retângulo arredondado + rótulo pequeno em amarelo + título branco, ou contador animado). Sem imagem de terceiros, sem foto, sem logo.

    "split_cards": {"items": [
      {"kind": "card",    "eyebrow": "SHANNON BRIGGS", "title": "K-1 IN JAPAN"},                       # o 1º não tem say: começa em 0 s e diz QUEM é
      {"kind": "quote",   "say": "can we please have him", "eyebrow": "JAPANESE FANS", "title": "CAN WE PLEASE HAVE HIM?"},
      {"kind": "counter", "say": "third, fourth", "eyebrow": "TRIPS WITH HER", "from": 1, "to": 3}
    ]}

Puro (sem I/O): validação, resolução dos tempos pelo `say` (mesma busca de `render.resolve_video_clips`) e geração dos eventos ASS.
`quote` só vale com fala LITERAL do clipe: o título (sem pontuação, sem caixa) precisa estar no roteiro tocado.
"""
from __future__ import annotations

import re

from . import compliance, people
from .timeline import Timeline

EYEBROW_MAX, TITLE_MAX, QUOTE_MAX = 18, 28, 36
MIN_CARD_S, MAX_CARD_S = 2.0, 5.0
KINDS = ("card", "quote", "counter")
ACCENT = r"&H0000E6FF&"           # amarelo da legenda (BGR)
BOX_FILL, WHITE = r"&H00141414&", r"&H00FFFFFF&"


def tidy(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def validate_items(items: list[dict], blocked_brands: list[str]) -> list[str]:
    """Erros de contrato (lista vazia = ok). Regras: inglês, tamanhos, sem japonês, sem termo de IA (regra 11), sem marca na tela (regra 12)."""
    errs: list[str] = []
    if not items:
        return ["split_cards.items vazio"]
    brands = re.compile(r"\b(?:" + "|".join(re.escape(b) for b in blocked_brands) + r")\b", re.I) if blocked_brands else None
    for k, it in enumerate(items):
        kind = it.get("kind")
        if kind not in KINDS:
            errs.append(f"items[{k}].kind '{kind}' (use {KINDS})"); continue
        if k > 0 and not it.get("say"):
            errs.append(f"items[{k}] sem 'say'")
        ey, ti = tidy(it.get("eyebrow", "")), tidy(it.get("title", ""))
        if len(ey) > EYEBROW_MAX:
            errs.append(f"items[{k}].eyebrow {len(ey)} > {EYEBROW_MAX} caracteres")
        if kind != "counter" and not ti:
            errs.append(f"items[{k}] sem title")
        if len(ti) > (QUOTE_MAX if kind == "quote" else TITLE_MAX):
            errs.append(f"items[{k}].title {len(ti)} > {QUOTE_MAX if kind == 'quote' else TITLE_MAX} caracteres")
        if kind == "counter" and not all(isinstance(it.get(x), int) for x in ("from", "to")):
            errs.append(f"items[{k}] counter exige from/to inteiros")
        if kind == "counter" and isinstance(it.get("from"), int) and isinstance(it.get("to"), int) and abs(it["to"] - it["from"]) > 30:
            errs.append(f"items[{k}] counter com mais de 30 passos")
        for field, txt in (("eyebrow", ey), ("title", ti)):
            if compliance.JAPANESE.search(txt):
                errs.append(f"items[{k}].{field} tem japonês (regra: legenda/texto em inglês)")
            if compliance.has_ai_term(txt):
                errs.append(f"items[{k}].{field} cita IA/'generated' (regra 11)")
            if brands and brands.search(txt):
                errs.append(f"items[{k}].{field} escreve marca bloqueada (regra 12): {brands.search(txt).group(0)}")
    return errs


def resolve(items: list[dict], words: list[dict], tl: Timeline, find_phrase, lead_s: float = 0.1) -> tuple[list[dict], list[str]]:
    """items -> cartões com [start, end) em segundos do vídeo FINAL. -> (cartões, erros duros). `find_phrase(words, say, segments, occurrence)` = resolve.find_phrase_played."""
    errs: list[str] = []
    starts = []
    for k, it in enumerate(items):
        if k == 0 and not it.get("say"):                     # 1º cartão sem say começa em 0 s; com say (receita com interlúdios) espera a fala
            starts.append((0.0, it)); continue
        src_t = find_phrase(words, it["say"], tl.segments, it.get("occurrence", 1))
        fin = None if src_t is None else tl.to_final(src_t)
        if fin is None:
            errs.append(f"items[{k}] say '{it['say']}' não encontrado nos trechos tocados"); continue
        starts.append((max(0.0, fin - lead_s), it))
    if any(b[0] <= a[0] for a, b in zip(starts, starts[1:])):
        errs.append("split_cards.items fora de ordem de reprodução (os 'say' precisam crescer no tempo)")
    out = []
    for k, (at, it) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else tl.final_dur
        out.append({**it, "start": at, "end": end, "eyebrow": tidy(it.get("eyebrow", "")), "title": tidy(it.get("title", ""))})
    return out, errs


def quote_ok(title: str, played_text: str) -> bool:
    """A citação precisa estar LITERALMENTE na fala tocada (ignora caixa e pontuação)."""
    norm = lambda s: " ".join(people.tok(s))             # noqa: E731
    return norm(title) in norm(played_text)


def _rrect(x0: int, y0: int, x1: int, y1: int, r: int) -> str:
    return (f"m {x0 + r} {y0} l {x1 - r} {y0} b {x1} {y0} {x1} {y0} {x1} {y0 + r} l {x1} {y1 - r} b {x1} {y1} {x1} {y1} {x1 - r} {y1} "
            f"l {x0 + r} {y1} b {x0} {y1} {x0} {y1} {x0} {y1 - r} l {x0} {y0 + r} b {x0} {y0} {x0} {y0} {x0 + r} {y0}")


def _wrap(title: str, per_line: int = 14) -> str:
    if len(title) <= per_line:
        return title
    words, best = title.split(" "), None
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        cand = (max(len(a), len(b)), a, b)
        best = cand if best is None or cand < best else best
    return best[1] + r"\N" + best[2] if best else title


def ts(t: float) -> str:
    t = max(0.0, t)
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02}:{s:05.2f}"


def style_lines(font: str) -> list[str]:
    c = lambda s: s.rstrip("&")                           # noqa: E731  (cor de estilo ASS: &HAABBGGRR, sem & final)
    base = "&H00000000,&H00000000,-1,0,0,0,100,100,{sp},0,1,{ol},0,5,0,0,0,1"
    return [f"Style: CardEy,{font},46,{c(ACCENT)},{c(ACCENT)}," + base.format(sp=6, ol=0),
            f"Style: CardTi,{font},86,{c(WHITE)},{c(WHITE)}," + base.format(sp=0, ol=0),
            f"Style: CardNum,{font},250,{c(WHITE)},{c(WHITE)}," + base.format(sp=0, ol=0),
            f"Style: CardBox,{font},40,{c(BOX_FILL)},{c(BOX_FILL)}," + base.format(sp=0, ol=0)]


def ass_events(cards: list[dict], speed: float, canvas_w: int = 1080, top: int = 1160, height: int = 560, overlay: bool = False) -> list[str]:
    """Dialogue do ASS (tempos na linha PRÉ-aceleração: final x speed). Cartão = caixa arredondada + rótulo + título (ou contador em passos)."""
    cx, x0, x1 = canvas_w // 2, (90 if overlay else 70), canvas_w - (90 if overlay else 70)
    # overlay = cartão por cima do vídeo cheio (receita standard-cards): caixa translúcida e textos menores; senão, cartão cheio da metade de baixo
    fs_ey, fs_ti, fs_num, a_box = (r"\fs38", r"\fs66", r"\fs160", r"\1a&H70&\3a&H20&") if overlay else ("", "", "", "")
    y_ey, y_ti = (top + 48, top + int(height * 0.64)) if overlay else (top + 90, top + height // 2 + 40)
    rad = 30 if overlay else 44
    out = []
    for c in cards:
        s, e = c["start"] * speed, c["end"] * speed
        fade = r"\fad(140,140)"
        box = f"{{\\an7\\pos(0,0)\\p1\\1c{BOX_FILL}\\3c{ACCENT}\\bord5\\shad0{a_box}{fade}}}{_rrect(x0, top, x1, top + height, rad)}{{\\p0}}"
        out.append(f"Dialogue: 0,{ts(s)},{ts(e)},CardBox,,0,0,0,,{box}")
        if c["eyebrow"]:
            out.append(f"Dialogue: 0,{ts(s)},{ts(e)},CardEy,,0,0,0,,{{\\an5\\pos({cx},{y_ey}){fs_ey}{fade}}}{c['eyebrow']}")
        mid = y_ti
        if c["kind"] == "counter":
            n0, n1 = c["from"], c["to"]
            vals = list(range(n0, n1 + 1)) if n1 >= n0 else list(range(n0, n1 - 1, -1))
            span = min(1.0 * speed, (e - s) * 0.5)
            step = span / max(len(vals), 1)
            for i, v in enumerate(vals):
                t0 = s + i * step
                t1 = s + (i + 1) * step if i + 1 < len(vals) else e
                out.append(f"Dialogue: 0,{ts(t0)},{ts(t1)},CardNum,,0,0,0,,{{\\an5\\pos({cx},{mid + 20}){fs_num}\\c{ACCENT}}}{v}")
        else:
            title = c["title"].upper()
            title = f"“{title}”" if c["kind"] == "quote" else title
            out.append(f"Dialogue: 0,{ts(s)},{ts(e)},CardTi,,0,0,0,,{{\\an5\\pos({cx},{mid}){fs_ti}{fade}}}{_wrap(title, (19 if overlay else 13) if c['kind'] == 'quote' else (20 if overlay else 14))}")
    return out
