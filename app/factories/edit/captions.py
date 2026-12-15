"""Legenda ASS palavra a palavra + hook. Regras: 2 palavras por vez, sempre em uma linha (sem eventos sobrepostos
e grupo limitado por largura), palavra falada em amarelo."""
from __future__ import annotations

from .timeline import Timeline

YEL, WHT = r"{\c&H0000FFFF&}", r"{\c&H00FFFFFF&}"


CASES = {"upper": str.upper, "lower": str.lower, "asis": str}


def ass_color(hex_rgb: str) -> str:
    """'RRGGBB' -> tag ASS de cor primária (&HBBGGRR&)."""
    h = hex_rgb.lstrip("#")
    if len(h) != 6:
        raise SystemExit(f"cor de legenda inválida: {hex_rgb!r} (use RRGGBB)")
    return r"{\c&H" + h[4:6] + h[2:4] + h[0:2] + "&}"


def clean(t: str, case: str = "upper") -> str:
    if case not in CASES:
        raise SystemExit(f"captions.case inválido: {case!r} (upper, lower, asis)")
    t = CASES[case](t.strip())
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


def events(words: list[dict], tl: Timeline, cap: dict, caption_cards: list[dict] | None = None) -> list[tuple[float, float, str]]:
    if not cap.get("enabled", True):
        return []
    ev: list[tuple[float, float, str]] = []
    case = cap.get("case", "upper")
    cards = [(float(c["start_s"]) * tl.speed, float(c["end_s"]) * tl.speed) for c in (caption_cards or [])]
    cycle = [ass_color(c) for c in cap.get("color_cycle", [])]       # cor por grupo, em rodízio ao longo do clipe
    gi = 0
    for (s0, s1), off in zip(tl.segments, tl.offsets):
        ws = [dict(w=clean(w["w"], case), p=w["w"].strip()[-1:] in ".?!", s=w["s"] - s0 + off, e=min(w["e"], s1) - s0 + off)
              for w in words if w["s"] >= s0 - 0.02 and w["s"] < s1 - 0.01 and w["e"] <= s1 + 0.1 and clean(w["w"], case)]   # palavra que começa depois do corte não toca: sem legenda
        ws = [w for w in ws if not any(c0 < w["e"] and w["s"] < c1 for c0, c1 in cards)]   # janela de cartão de legenda: a fala é substituída pelo texto do cartão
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
            hi = cycle[gi % len(cycle)] if cycle else YEL                # cor do grupo (rodízio) ou o amarelo clássico
            gi += 1
            if not cap["highlight"]:
                body = " ".join(w["w"] for w in g)
                ev.append((g[0]["s"], g_end, (hi + body + WHT) if cycle else body))
                continue
            for j in range(len(g)):
                t0 = g[0]["s"] if j == 0 else g[j]["s"]
                t1 = g[j + 1]["s"] if j + 1 < len(g) else g_end
                txt = " ".join((hi + w["w"] + WHT) if k == j else w["w"] for k, w in enumerate(g))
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
              extra_events: list[str] | None = None, caption_cards: list[dict] | None = None) -> str:
    cap, hk, cv = recipe["captions"], recipe["hook"], recipe["canvas"]
    lines = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {cv['w']}", f"PlayResY: {cv['h']}", "WrapStyle: 2", "",
             "[V4+ Styles]",
             "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
             f"Style: Cap,{cap['font']},{cap['size']},&H00FFFFFF,&H00FFFFFF,&H00000000,&H{cap.get('back_alpha', '64')}000000,-1,0,0,0,100,100,0,0,1,{cap['outline']},{cap['shadow']},{cap.get('align', 2)},40,{cap.get('margin_r', 40)},{cap['margin_v']},1",
             f"Style: Hook,{hk.get('font', cap['font'])},{hk['size']},&H00FFFFFF,&H00FFFFFF,&H00000000,&H{cap.get('back_alpha', '64')}000000,-1,0,0,0,100,100,0,0,1,{cap['outline']},{hk.get('shadow', cap.get('shadow', 0))},{int(hk.get('align', 2))},{int(hk.get('margin_l', 40))},{int(hk.get('margin_r', 40))},{int(hk['top_y']) if hk.get('align') in (7, 8, 9) and hk.get('top_y') is not None else cv['h'] - hk['bottom_y']},1",
             "", "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]
    if extra_styles:                                     # cartões etc.: estilos entram junto dos demais, eventos ANTES da legenda (desenham por baixo)
        lines[lines.index("[Events]") - 1:lines.index("[Events]") - 1] = extra_styles
    if hk["enabled"] and hook:
        # Ponto único da caixa do hook de tela: `hook.case` da receita — "upper" força
        # maiúsculas; "asis" (default, inclusive sem a chave) preserva o texto como
        # autorado no spec (spec já maiúsculo continua maiúsculo; frase normal idem).
        htxt = [str(h).upper() if hk.get("case") == "upper" else str(h) for h in hook]
        fade = rf"{{\fad({hk['fade_in_ms']},{hk['fade_out_ms']})}}"
        if hk.get("eyebrow"):
            # Manchete elegível em 3 linhas estilosas (eyebrow + L1 bold branco + L2 serifada
            # dourada itálica), área do topo alinhada à esquerda: overrides ASS por trecho.
            def _esc(s: str) -> str:
                return str(s).replace("\\", "").replace("{", "").replace("}", "")

            eye = _esc(hk["eyebrow"])
            eye_c = ass_color(hk.get("eyebrow_color", "969696"))          # bloco {\c&H..&} solto, nunca aninhado
            dot_c = ass_color(hk.get("eyebrow_dot_color", hk.get("line2_color", "F8CD43")))
            dot = ""
            if eye[:1] == "•":
                dot, eye = dot_c + "•", eye[1:]
            if hk.get("eyebrow_spacing"):                                # N thin spaces (U+2009) entre letras = letterspacing
                eye = ("\u2009" * int(hk["eyebrow_spacing"])).join(list(eye))
            eye_seg = rf"{{\fs{int(hk.get('eyebrow_size', 28))}\b0\i0}}" + dot + eye_c + eye
            l1_seg = rf"{{\fn{hk.get('line1_font', hk.get('font', cap['font']))}\fs{int(hk.get('line1_size', hk['size']))}\b1\i0\c&H00FFFFFF&}}{_esc(htxt[0])}"
            gap = rf"\N{{\fs{int(hk['eyebrow_gap_size'])}}}" if hk.get("eyebrow_gap_size") else ""
            txt = fade + eye_seg + gap + r"\N" + l1_seg
            if len(htxt) > 1:
                ital = r"\i1" if hk.get("line2_italic", True) else r"\i0"
                l2_c = ass_color(hk["line2_color"]) if hk.get("line2_color") else YEL
                txt += rf"\N{{\fn{hk.get('line2_font', hk.get('font', cap['font']))}\fs{int(hk.get('line2_size', hk['size']))}\b0{ital}}}" + l2_c + _esc(htxt[1])
        else:
            # hook de 1 linha usa a cor de destaque (a 2ª linha, quando existe, é a amarela)
            first = htxt[0] if len(htxt) > 1 else YEL + htxt[0]
            txt = fade + first + (r"\N" + YEL + htxt[1] if len(htxt) > 1 else "")
        # tempos do ASS correm na linha pré-aceleração: o hook dura hook.duration_s no vídeo FINAL
        lines.append(f"Dialogue: 1,{ts(hk['start_s'])},{ts(hk['duration_s'] * tl.speed)},Hook,,0,0,0,,{txt}")
    lines += extra_events or []
    for c in caption_cards or []:                       # texto exato no cartão (sem `clean`: preserva caixa e pontuação)
        lines.append(f"Dialogue: 0,{ts(float(c['start_s']) * tl.speed)},{ts(float(c['end_s']) * tl.speed)},Cap,,0,0,0,,{c['text']}")
    for t0, t1, txt in events(words, tl, cap, caption_cards):
        lines.append(f"Dialogue: 0,{ts(t0)},{ts(t1)},Cap,,0,0,0,,{txt}")
    return "\n".join(lines) + "\n"
