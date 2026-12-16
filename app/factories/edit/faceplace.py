"""Geometria única do rosto no frame final.

Converte as chaves do tracking (`[t, cx, nose_dx, nose_dy]` em px da fonte, linha pré-speed) +
receita (máscara/shift/canvas/grade) em centros `(t, fx, fy)` nas coordenadas finais do ASS.
Folha pura (sem I/O): `captions.py` só decide lado/encaixe do texto a partir daqui, e o render
passa ao grafo as chaves de crop já ajustadas — mesma fonte dos dois lados, sem duplicar geometria.
A grade (`grid_cols`/`grid_rows` da receita) é só dado: mais linhas = listas maiores, zero código.
"""
from __future__ import annotations

import re


def mask_shift_px(recipe: dict) -> float:
    """Deslocamento do rosto no frame final (px da janela): positivo = rosto mais à esquerda
    (a janela do crop anda para a direita). Knob vive no face_anchor; `framing.mask.face_shift_px`
    é o fallback legado. No modo gaze quem desloca é `adjust_crop_keys` — este vale só no fixed."""
    fa = (recipe.get("captions") or {}).get("face_anchor") or {}
    if fa.get("shift_px") is not None:
        return float(fa["shift_px"])
    return float(((recipe.get("framing") or {}).get("mask") or {}).get("face_shift_px") or 0)


def grid_lines(recipe: dict) -> tuple[list[float], list[float]]:
    """Linhas da grade (colunas = fração do canvas; linhas = fração da altura da janela).
    Dado da receita (`face_anchor.grid_cols/grid_rows`) — aumentar a grade é estender as listas."""
    knobs = ((recipe.get("captions") or {}).get("face_anchor") or {})
    cols = [float(x) for x in (knobs.get("grid_cols") or [0.2, 0.35, 0.5, 0.65, 0.8])]
    rows = [float(x) for x in (knobs.get("grid_rows") or [0.12, 0.26, 0.4, 0.54, 0.68])]
    return cols, rows


def face_lines(recipe: dict) -> list[float]:
    """Linhas onde o ROSTO senta no modo gaze (fração do canvas) — internas de propósito:
    as extremas da grade de âncoras jogam a cabeça para fora da janela."""
    knobs = ((recipe.get("captions") or {}).get("face_anchor") or {})
    return [float(x) for x in (knobs.get("face_lines") or [0.32, 0.5, 0.68])]


def _gaze_line(keys: list, t: float, idx: int, lines: list[float]) -> float:
    """Linha da grade pelo sinal do desvio do nariz (coluna `idx` da chave) numa janela de ±1,5 s:
    desvio positivo -> primeira linha; negativo -> última; sem sinal -> a mais perto do centro.
    (Olhar p/ a direita põe o rosto na primeira coluna: o espaço livre fica para onde ele olha.)"""
    votes = 0
    for k in keys:
        if abs(k[0] - t) <= 1.5 and len(k) > idx:
            votes += 1 if k[idx] > 0.05 else (-1 if k[idx] < -0.05 else 0)
    if votes > 0:
        return lines[0]
    if votes < 0:
        return lines[-1]
    return min(lines, key=lambda f: abs(f - 0.5))


def window_rect(recipe: dict) -> tuple[int, int, int, int]:
    """(left, top, w, h) da janela mascarada no canvas final, da receita (mask/canvas)."""
    cv = recipe.get("canvas") or {}
    W, H = int(cv.get("w", 1080)), int(cv.get("h", 1920))
    mask = (recipe.get("framing") or {}).get("mask") or {}
    w = int(mask.get("width") or W)
    m = re.match(r"(\d+):(\d+)", str(mask.get("aspect") or ""))
    h = int(round(w * int(m.group(2)) / int(m.group(1)))) if m else H
    top = int(round((H - h) / 2 + float(mask.get("offset_y") or 0)))
    return (W - w) // 2, top, w, h


def face_centers(doc: dict | None, recipe: dict) -> list[tuple[float, float, float]] | None:
    """Centros do rosto por chave do track, já no frame final.

    O crop centra a janela no `cx` da chave, então o rosto fica no centro da janela
    deslocado pelo `face_shift_px`; o desvio da mediana das chaves (movimento entre
    planos) entra com clamp (`dev_clamp_px`, default 120) para a âncora não vagar.
    Sem `cy` no track: `fy` = knob `y` (absoluto) ou `top + y_frac * altura da janela`.
    """
    raw = [list(k) for k in ((doc or {}).get("chaves") or [])]
    janela = float((doc or {}).get("janela_px") or 0)
    if not raw or not janela:
        return None
    knobs = ((recipe.get("captions") or {}).get("face_anchor") or {})
    cv = recipe.get("canvas") or {}
    W = int(cv.get("w", 1080))
    _left, top, mask_w, win_h = window_rect(recipe)
    cxs = sorted(float(k[1]) for k in raw)
    med = cxs[len(cxs) // 2] if len(cxs) % 2 else 0.5 * (cxs[len(cxs) // 2 - 1] + cxs[len(cxs) // 2])
    scale = float(mask_w) / janela
    clamp = float(knobs.get("dev_clamp_px", 120))
    fy = float(knobs["y"]) if knobs.get("y") is not None else top + float(knobs.get("y_frac", 0.16)) * win_h
    gaze = knobs.get("face_side", "fixed") == "gaze" and any(len(k) > 2 for k in raw)
    cols, rows = grid_lines(recipe)
    flines = face_lines(recipe)
    tem_dy = any(len(k) > 3 for k in raw)
    _wl, _wt, win_w, _wh = window_rect(recipe)
    _half = float(knobs.get("face_half_px", 190))
    fx_min, fx_max = _wl + _half, _wl + win_w - _half   # rosto inteiro dentro da janela, mesmo na linha externa
    out = []
    for k in raw:
        t, cx = float(k[0]), float(k[1])
        if gaze:
            fx = min(max(W * _gaze_line(raw, t, 2, flines), fx_min), fx_max)
            fy_k = top + win_h * _gaze_line(raw, t, 3, rows) if tem_dy else fy
        else:
            dev = max(-clamp, min(clamp, (cx - med) * scale))
            fx = W / 2 - mask_shift_px(recipe) + dev
            fy_k = fy
        _mode = knobs.get("anchor_point") or ("nose" if knobs.get("nose_center") else "center")
        if _mode == "nose" and len(k) > 2:   # âncora no nariz: centro do rosto + desvio do olhar
            fx += float(k[2]) * 2 * float(knobs.get("face_half_px", 190))
        elif _mode == "midpoint" and len(k) > 4:   # ponto médio olhos<->nariz (colunas 4/5 da chave)
            fx += float(k[4]) * 2 * float(knobs.get("face_half_px", 190))
            fy_k += float(k[5]) * 2 * float(knobs.get("face_half_px", 190)) * 1.25
            _fh = float((doc or {}).get("fonte_h") or 0)
            if len(k) > 6 and _fh:   # altura real do ponto médio na fonte -> frame final (via janela do crop)
                _ch = janela * win_h / mask_w / _fh
                _frac = min(max((float(k[6]) / _fh - (1 - _ch) / 2) / _ch, 0.0), 1.0)
                fy_k = top + _frac * win_h
        fx = min(max(fx, 160.0), float(W) - 160.0)
        out.append((t, fx, fy_k))
    return out


def adjust_crop_keys(doc: dict | None, recipe: dict) -> list[list[float]] | None:
    """Chaves `[t, cx]` ajustadas para o crop do grafo (modo gaze): o centro do crop anda de
    modo que o rosto caia no terço do lado do olhar. Sem gaze/dado de nariz -> chaves originais.
    O grafo não sabe nada disto: recebe as chaves já ajustadas como sempre recebeu."""
    raw = [list(k) for k in ((doc or {}).get("chaves") or [])]
    janela = float((doc or {}).get("janela_px") or 0)
    knobs = ((recipe.get("captions") or {}).get("face_anchor") or {})
    if not raw or not janela or knobs.get("face_side", "fixed") != "gaze" or not any(len(k) > 2 for k in raw):
        return [[float(k[0]), float(k[1])] for k in raw] or None
    cv = recipe.get("canvas") or {}
    W = int(cv.get("w", 1080))
    _l, _t, mask_w, _h = window_rect(recipe)
    scale = float(mask_w) / janela
    flines = face_lines(recipe)
    _half = float(knobs.get("face_half_px", 190))
    fonte_w = float((doc or {}).get("fonte_w") or cv.get("source_w") or 0)
    out = []
    for k in raw:
        t, cx = float(k[0]), float(k[1])
        fx_t = min(max(W * _gaze_line(raw, t, 2, flines), _l + _half), _l + mask_w - _half)
        delta_src = (W / 2 - fx_t) / scale
        adj = cx + delta_src
        if fonte_w:
            adj = min(max(adj, janela / 2), fonte_w - janela / 2)
        out.append([t, round(adj, 2)])
    return out


def anchor(doc: dict | None, recipe: dict) -> dict | None:
    """Dict pronto para `captions.events(face_anchor=...)`; None sem track utilizável."""
    pts = face_centers(doc, recipe)
    if not pts:
        return None
    cap = recipe.get("captions") or {}
    knobs = cap.get("face_anchor") or {}
    return {"points": pts, "half_px": int(knobs.get("face_half_px", 190)),
            "gap_px": int(knobs.get("gap_px", 36)), "side": knobs.get("side", "auto"),
            "canvas_w": int((recipe.get("canvas") or {}).get("w", 1080)),
            "canvas_h": int((recipe.get("canvas") or {}).get("h", 1920)),
            "margin_l": 40, "margin_r": int(cap.get("margin_r", 40))}
