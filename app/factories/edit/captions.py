"""Legenda ASS palavra a palavra + hook. Regras: 2 palavras por vez, sempre em uma linha (sem eventos sobrepostos
e grupo limitado por largura), palavra falada em amarelo."""
from __future__ import annotations

from .timeline import Timeline

YEL, WHT = r"{\c&H0000FFFF&}", r"{\c&H00FFFFFF&}"


def clean(t: str) -> str:
    t = t.strip().upper()
    t = t.replace(",", "").replace(".", "")
    # Remove caracteres que podem quebrar o libass no .ass
    t = t.replace("\\", "").replace("{", "").replace("}", "")
    t = "".join(ch for ch in t if ord(ch) >= 32)  # remove caracteres de controle
    return t


def ts(t: float) -> str:
    t = max(0.0, t)
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02}:{s:05.2f}"


def events(words: list[dict], tl: Timeline, cap: dict) -> list[tuple[float, float, str]]:
    if not cap.get("enabled", True):
        return []
    ev: list[tuple[float, float, str]] = []
    for (s0, s1), off in zip(tl.segments, tl.offsets):
        ws = [dict(w=clean(w["w"]), p=w["w"].strip()[-1:] in ".?!", s=w["s"] - s0 + off, e=min(w["e"], s1) - s0 + off)
              for w in words if w["s"] >= s0 - 0.02 and w["s"] < s1 - 0.01 and w["e"] <= s1 + 0.1 and clean(w["w"])]   # palavra que começa depois do corte não toca: sem legenda
        groups, cur = [], []
        for w in ws:
            if cur and len(cur[0]["w"]) + len(w["w"]) + 1 > cap["max_chars"]:
                groups.append(cur); cur = []
            cur.append(w)
            if len(cur) == cap["words_per_group"] or w["p"]:
                groups.append(cur); cur = []
        if cur:
            groups.append(cur)
        seg_end = off + (s1 - s0)
        for i, g in enumerate(groups):
            g_end = groups[i + 1][0]["s"] if i + 1 < len(groups) else seg_end
            g_end = min(g_end, g[-1]["e"] + cap["hold_after_s"], seg_end)
            if not cap["highlight"]:
                ev.append((g[0]["s"], g_end, " ".join(w["w"] for w in g)))
                continue
            for j in range(len(g)):
                t0 = g[0]["s"] if j == 0 else g[j]["s"]
                t1 = g[j + 1]["s"] if j + 1 < len(g) else g_end
                txt = " ".join((YEL + w["w"] + WHT) if k == j else w["w"] for k, w in enumerate(g))
                ev.append((t0, max(t1, t0 + 0.1), txt))
    return no_overlap(ev, cap["min_event_s"])


def no_overlap(ev: list[tuple[float, float, str]], min_s: float) -> list[tuple[float, float, str]]:
    """libass empilha eventos simultâneos em 2 linhas: força sequência estrita."""
    ev = sorted(ev, key=lambda e: e[0])
    fixed: list[tuple[float, float, str]] = []
    prev_end = 0.0
    for t0, t1, txt in ev:
        t0 = max(t0, prev_end)
        t1 = max(t1, t0 + min_s)
        if fixed and fixed[-1][1] > t0:
            fixed[-1] = (fixed[-1][0], t0, fixed[-1][2])
        fixed.append((t0, t1, txt))
        prev_end = t1
    return [e for e in fixed if e[1] - e[0] > 0.02]


def build_ass(words: list[dict], tl: Timeline, recipe: dict, hook: list[str], extra_styles: list[str] | None = None,
              extra_events: list[str] | None = None) -> str:
    cap, hk, cv = recipe["captions"], recipe["hook"], recipe["canvas"]
    lines = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {cv['w']}", f"PlayResY: {cv['h']}", "WrapStyle: 2", "",
             "[V4+ Styles]",
             "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
             f"Style: Cap,{cap['font']},{cap['size']},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,{cap['outline']},{cap['shadow']},{cap.get('align', 2)},40,{cap.get('margin_r', 40)},{cap['margin_v']},1",
             f"Style: Hook,{cap['font']},{hk['size']},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,{cap['outline']},{cap['shadow']},2,40,40,{cv['h'] - hk['bottom_y']},1",
             "", "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]
    if extra_styles:                                     # cartões etc.: estilos entram junto dos demais, eventos ANTES da legenda (desenham por baixo)
        lines[lines.index("[Events]") - 1:lines.index("[Events]") - 1] = extra_styles
    if hk["enabled"] and hook:
        txt = rf"{{\fad({hk['fade_in_ms']},{hk['fade_out_ms']})}}" + hook[0] + (r"\N" + YEL + hook[1] if len(hook) > 1 else "")
        # tempos do ASS correm na linha pré-aceleração: o hook dura hook.duration_s no vídeo FINAL
        lines.append(f"Dialogue: 1,{ts(hk['start_s'])},{ts(hk['duration_s'] * tl.speed)},Hook,,0,0,0,,{txt}")
    lines += extra_events or []
    for t0, t1, txt in events(words, tl, cap):
        lines.append(f"Dialogue: 0,{ts(t0)},{ts(t1)},Cap,,0,0,0,,{txt}")
    return "\n".join(lines) + "\n"
