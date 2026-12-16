"""Legenda ASS + hook. Modos por receita: frase com highlight (palavra falada em amarelo/rodízio) ou
`kinetic` (frase se monta palavra a palavra com pop e ênfase permanente); layout `stack`
(horizontal|vertical|arc, com rotação por frase via `stack_cycle`) e posição ao lado do rosto
via `face_anchor` (geometria em `faceplace.py`). Sem eventos sobrepostos, exceto o arco (acumula)."""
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


def ass_style_color(hex_rgb: str) -> str:
    """'RRGGBB' -> valor ASS de estilo (&H00BBGGRR)."""
    h = hex_rgb.lstrip("#")
    if len(h) != 6:
        raise SystemExit(f"cor de legenda inválida: {hex_rgb!r} (use RRGGBB)")
    return "&H00" + h[4:6] + h[2:4] + h[0:2]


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


def _kinetic_events(g: list[dict], g_end: float, cap: dict, kin: dict, base_c: str, joiner: str = " ",
                    word_tags: list[str] | None = None) -> list[tuple[float, float, str]]:
    """Frase se montando palavra a palavra (estilo keyword-caption): o evento j mostra só as
    palavras 0..j, a palavra nova entra com pop (`\\t` escala) e a palavra de ênfase fica
    permanentemente na fonte/cor de ênfase (reset só quando ela não é a última do evento)."""
    rule = kin.get("emphasis_rule", "longest")
    emph = -1
    if rule == "last" and g:
        emph = len(g) - 1
    elif rule == "longest":
        for i, w in enumerate(g):
            if len(w["w"]) >= 4 and (emph < 0 or len(w["w"]) > len(g[emph]["w"])):
                emph = i
    font = kin.get("emphasis_font") or cap["font"]
    color = ass_color(kin.get("emphasis_color") or "E5322D").strip("{}")  # miolo da tag (sem chaves) p/ compor o bloco único
    pop = int(kin.get("pop_ms", 120) or 0)
    reset = rf"{{\fn{cap['font']}\b1\i0}}" + base_c
    if word_tags:
        # Arco: um evento por palavra na sua posição (libass só honra o 1º \pos do evento);
        # cada palavra fica até o fim do grupo — o arco se acumula visualmente.
        out = []
        for k, w in enumerate(g):
            tags = ""
            if k == emph:
                tags += rf"\fn{font}\i1{color}"
            if pop > 0:
                tags += rf"\t(0,{pop},\fscx60\fscy60)"
            seg = word_tags[k] + (("{" + tags + "}" + w["w"]) if tags else w["w"])
            out.append((w["s"], max(g_end, w["s"] + 0.1), seg))
        return out
    out = []
    for j in range(len(g)):
        t0 = g[j]["s"]
        t1 = g[j + 1]["s"] if j + 1 < len(g) else g_end
        parts = []
        for k, w in enumerate(g[:j + 1]):
            tags = ""
            if k == emph:
                tags += rf"\fn{font}\i1{color}"
            if k == j and pop > 0:
                tags += rf"\t(0,{pop},\fscx60\fscy60)"
            seg = ("{" + tags + "}" + w["w"]) if tags else w["w"]
            if k == emph and k < j:
                seg += reset
            parts.append(seg)
        out.append((t0, max(t1, t0 + 0.1), joiner.join(parts)))
    return out


def _face_tag(t: float, est_w: float, cap: dict, anchor: dict) -> str:
    """Tag `\\pos`+`\\an` ao lado do rosto para o grupo que começa em `t`; "" se não cabe em nenhum lado.
    `anchor` vem de `faceplace.anchor` (pontos `(t, fx, fy)` já no frame final);
    `est_w` = largura estimada do bloco (horizontal: texto todo; vertical: maior palavra)."""
    fx, fy, half_at = _anchor_at(anchor, t)
    half, gap = (half_at or anchor["half_px"]), anchor["gap_px"]
    right_x, left_x = fx + half + gap, fx - half - gap
    fits_r = right_x + est_w <= anchor["canvas_w"] - anchor["margin_r"]
    fits_l = left_x - est_w >= anchor["margin_l"]
    side = anchor.get("side", "auto")
    if side == "right" and fits_r:
        return rf"{{\pos({right_x:.0f},{fy:.0f})\an4}}"
    if side == "left" and fits_l:
        return rf"{{\pos({left_x:.0f},{fy:.0f})\an6}}"
    if fits_r:
        return rf"{{\pos({right_x:.0f},{fy:.0f})\an4}}"
    if fits_l:
        return rf"{{\pos({left_x:.0f},{fy:.0f})\an6}}"
    return ""


def _anchor_at(anchor: dict, t: float) -> tuple[float, float, float | None]:
    """(fx, fy, half_px do ponto|None) — half por ponto existe quando o zoom alternado está ativo."""
    pts = anchor["points"]
    fx, fy = pts[0][1], pts[0][2]
    half = pts[0][3] if len(pts[0]) > 3 else None
    for p in pts:
        if p[0] <= t:
            fx, fy = p[1], p[2]
            half = p[3] if len(p) > 3 else None
        else:
            break
    return fx, fy, half


def _layout_group(g: list[dict], cap: dict, face_anchor: dict | None, stack: str) -> tuple[str, str, list[str] | None]:
    """Estágio de layout (separado da animação `_kinetic_events` e do agrupamento):
    devolve (joiner, tag de grupo, tags por palavra|None). `stack` é resolvido pelo chamador
    (knob `stack`/`stack_cycle`); `arc` distribui as palavras num arco leve ao redor da âncora
    (posição por palavra, sem contorno real do rosto) e cai para vertical se não couber."""
    vertical = stack == "vertical"
    joiner = r"\N" if vertical else " "
    if not face_anchor:
        return joiner, "", None
    size = float(cap.get("size", 44))
    if stack == "arc":
        import math
        fx, fy, half_at = _anchor_at(face_anchor, g[0]["s"])
        R = (half_at or face_anchor["half_px"]) + face_anchor["gap_px"]   # raio até a borda da palavra (letra-guia), não ao centro
        step = math.radians(float(cap.get("arc_step_deg", 14)))
        n = len(g)
        widths = [len(w["w"]) * size * 0.62 for w in g]
        def _pts(center_deg: float) -> list[tuple[float, float]]:
            # ordem de leitura de cima p/ baixo nos dois lados: no esquerdo o passo inverte o sinal
            a0 = math.radians(center_deg)
            sinal = 1 if center_deg == 0 else -1
            return [(fx + R * math.cos(a0 + sinal * (k - (n - 1) / 2) * step),
                     fy + R * math.sin(a0 + sinal * (k - (n - 1) / 2) * step)) for k in range(n)]
        def _fits(pts: list[tuple[float, float]], centro: float) -> bool:
            cw, ch = face_anchor["canvas_w"], face_anchor.get("canvas_h", 1920)
            for (x, y), wdt in zip(pts, widths):
                lo = x if centro == 0 else x - wdt     # palavra nasce na letra-guia e estende p/ fora
                hi = x + wdt if centro == 0 else x
                if lo < face_anchor["margin_l"] or hi > cw - face_anchor["margin_r"] or not (40 <= y <= ch - 40):
                    return False
            return True
        side = face_anchor.get("side", "auto")
        ordem = [0.0, 180.0] if side != "left" else [180.0, 0.0]
        for centro in ordem:
            pts = _pts(centro)
            if _fits(pts, centro):
                ali = 4 if centro == 0 else 6   # \an4: 1ª letra na âncora; \an6: última letra na âncora
                return " ", "", [rf"{{\pos({x:.0f},{y:.0f})\an{ali}}}" for x, y in pts]
        vertical = True  # não coube em arco: cai para a coluna vertical
    chars = max((len(w["w"]) for w in g), default=0) if vertical else len(" ".join(w["w"] for w in g))
    return joiner, _face_tag(g[0]["s"], chars * size * 0.62, cap, face_anchor), None


def events(words: list[dict], tl: Timeline, cap: dict, caption_cards: list[dict] | None = None,
           face_anchor: dict | None = None) -> list[tuple[float, float, str]]:
    if not cap.get("enabled", True):
        return []
    ev: list[tuple[float, float, str]] = []
    arc_ev: list[tuple[float, float, str]] = []   # eventos de arco se sobrepõem por desenho (acumulam até o fim do grupo)
    case = cap.get("case", "upper")
    cards = [(float(c["start_s"]) * tl.speed, float(c["end_s"]) * tl.speed) for c in (caption_cards or [])]
    cycle = [ass_color(c) for c in cap.get("color_cycle", [])]       # cor por grupo, em rodízio ao longo do clipe
    base_c = ass_color(cap["color"]) if cap.get("color") else WHT    # reset pós-destaque na cor base da legenda (default branco)
    gi = 0
    for (s0, s1), off in zip(tl.segments, tl.offsets):
        ws = [dict(w=clean(w["w"], case), p=w["w"].strip()[-1:] in ".?!", s=w["s"] - s0 + off, e=min(w["e"], s1) - s0 + off)
              for w in words if w["s"] >= s0 - 0.02 and w["s"] < s1 - 0.01 and w["e"] <= s1 + 0.1 and clean(w["w"], case)]   # palavra que começa depois do corte não toca: sem legenda
        ws = [w for w in ws if not any(c0 < w["e"] and w["s"] < c1 for c0, c1 in cards)]   # janela de cartão de legenda: a fala é substituída pelo texto do cartão
        groups, cur = [], []
        for w in ws:
            if cur and face_anchor:
                fx0, fy0, _h0 = _anchor_at(face_anchor, cur[-1]["s"])
                fx1, fy1, _h1 = _anchor_at(face_anchor, w["s"])
                _cuts = face_anchor.get("cuts") or []
                if abs(fx1 - fx0) > 120 or abs(fy1 - fy0) > 120 or any(cur[-1]["s"] < c <= w["s"] for c in _cuts):
                    groups.append(cur); cur = []   # corte de câmera no meio do grupo: reancora no plano novo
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
            kin = cap.get("kinetic") or {}
            _cyc = cap.get("stack_cycle") or []
            eff_stack = _cyc[gi % len(_cyc)] if _cyc else (cap.get("stack") or ("vertical" if face_anchor else "horizontal"))
            if eff_stack == "arc" and not kin.get("enabled"):            # arco é position por palavra: só existe no reveal
                eff_stack = "vertical" if face_anchor else "horizontal"
            gi += 1
            joiner, tag, word_tags = _layout_group(g, cap, face_anchor, eff_stack)
            if kin.get("enabled"):                                       # kinetic vence highlight/cycle quando ligado
                destino = arc_ev if word_tags else ev
                destino.extend((a, b, tag + txt) for a, b, txt in _kinetic_events(g, g_end, cap, kin, base_c, joiner=joiner, word_tags=word_tags))
                continue
            if not cap["highlight"]:
                body = joiner.join(w["w"] for w in g)
                ev.append((g[0]["s"], g_end, tag + ((hi + body + base_c) if cycle else body)))
                continue
            for j in range(len(g)):
                t0 = g[0]["s"] if j == 0 else g[j]["s"]
                t1 = g[j + 1]["s"] if j + 1 < len(g) else g_end
                txt = joiner.join((hi + w["w"] + base_c) if k == j else w["w"] for k, w in enumerate(g))
                ev.append((t0, max(t1, t0 + 0.1), tag + txt))
    return sorted(no_overlap(ev, cap["min_event_s"]) + arc_ev, key=lambda e: e[0])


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
              extra_events: list[str] | None = None, caption_cards: list[dict] | None = None, face_anchor: dict | None = None) -> str:
    cap, hk, cv = recipe["captions"], recipe["hook"], recipe["canvas"]
    lines = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {cv['w']}", f"PlayResY: {cv['h']}", "WrapStyle: 2", "",
             "[V4+ Styles]",
             "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
             f"Style: Cap,{cap['font']},{cap['size']},{ass_style_color(cap.get('color') or 'FFFFFF')},{ass_style_color(cap.get('color') or 'FFFFFF')},{ass_style_color(cap.get('outline_color') or '000000')},&H{cap.get('back_alpha', '64')}000000,-1,0,0,0,100,100,0,0,1,{cap['outline']},{cap['shadow']},{cap.get('align', 2)},40,{cap.get('margin_r', 40)},{cap['margin_v']},1",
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
        if hk.get("eyebrow") or hk.get("line2_font"):
            # Manchete elegível: eyebrow opcional + L1 bold branco + L2 serifada dourada
            # itálica (vale pelo line2_font da receita, mesmo sem eyebrow), topo à esquerda.
            def _esc(s: str) -> str:
                return str(s).replace("\\", "").replace("{", "").replace("}", "")

            eye = _esc(hk.get("eyebrow") or "")
            if eye:                                   # YAML 100%: eyebrow presente declara cor+tam.; sem default mágico (cinza 969696/28 saiu do código)
                falt = [k for k in ("eyebrow_color", "eyebrow_size") if hk.get(k) in (None, "")]
                if falt:
                    raise SystemExit("hook elegante incompleto: declare " + ", ".join(f"hook.{k}" for k in falt) + " na receita/overrides")
            eye_c = ass_color(hk.get("eyebrow_color") or "FFFFFF")          # bloco {\c&H..&} solto, nunca aninhado (branco só quando eye="" e o segmento é descartado)
            dot_c = ass_color(hk.get("eyebrow_dot_color") or hk.get("line2_color") or hk.get("eyebrow_color") or "FFFFFF")
            dot = ""
            if eye[:1] == "•":
                dot, eye = dot_c + "•", eye[1:]
            if hk.get("eyebrow_spacing"):                                # N thin spaces (U+2009) entre letras = letterspacing
                eye = ("\u2009" * int(hk["eyebrow_spacing"])).join(list(eye))
            eye_seg = rf"{{\fs{int(hk.get('eyebrow_size') or 0)}\b0\i0}}" + dot + eye_c + eye
            l1_c = ass_color(hk.get("line1_color") or "FFFFFF")          # knob hook.line1_color (default branco = comportamento legado)
            l1_seg = rf"{{\fn{hk.get('line1_font', hk.get('font', cap['font']))}\fs{int(hk.get('line1_size', hk['size']))}\b1\i0}}" + l1_c + _esc(htxt[0])
            gap = rf"\N{{\fs{int(hk['eyebrow_gap_size'])}}}" if hk.get("eyebrow_gap_size") else ""
            txt = fade + (eye_seg + gap + r"\N" if eye else "") + l1_seg
            if len(htxt) > 1:
                ital = r"\i1" if hk.get("line2_italic", True) else r"\i0"   # itálico é o desenho do ramo elegante; line2_italic=false desliga
                if hk.get("line2_font") and not hk.get("line2_color"):     # fonte elegante declarada SEM cor: erro nomeado, nunca o YEL mágico
                    raise SystemExit("hook.line2_color ausente: receita com line2_font declara a cor da L2 na receita/overrides")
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
    for t0, t1, txt in events(words, tl, cap, caption_cards, face_anchor=face_anchor):
        lines.append(f"Dialogue: 0,{ts(t0)},{ts(t1)},Cap,,0,0,0,,{txt}")
    return "\n".join(lines) + "\n"
