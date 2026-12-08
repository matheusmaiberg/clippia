"""Expressões ffmpeg — CÓPIA BYTE-A-BYTE de graph.py:44-95.
Formatação numérica IDÊNTICA (GG2): :g, :.3f, etc. Funções puras, sem estado.
Não alterar formatação — testes comparam string a string com graph.py atual.
"""
from __future__ import annotations

from typing import Any


def _step_tree(default: float, wins: list[tuple[float, float, float]]) -> str:
    """Valor constante por janela `(t0, t1, v)` (disjuntas, ordenadas) em árvore balanceada; fora das janelas = `default`."""
    pts: list[tuple[float, float, float]] = []
    prev = None
    for t0, t1, v in wins:
        if prev is not None and t0 > prev:
            pts.append((prev, t0, default))
        pts.append((t0, t1, v))
        prev = t1

    def node(lo: int, hi: int) -> str:
        if hi - lo == 1:
            return f"{pts[lo][2]:g}"
        m = (lo + hi) // 2
        return f"if(lt(t,{pts[m][0]:.3f}),{node(lo, m)},{node(m, hi)})"

    if not pts:
        return f"{default:g}"
    return f"if(lt(t,{pts[0][0]:.3f}),{default:g},if(lt(t,{pts[-1][1]:.3f}),{node(0, len(pts))},{default:g}))"


def track_expr(keys: list[list[float]]) -> str:
    """Chaves `[t, cx]` (t na linha concatenada pré-speed, cx em px da fonte) -> expressão linear por trechos em `t`.
    Árvore BINÁRIA de `if(lt(t,..))`: profundidade log2(n) (o ffmpeg quebra com ~98 `if` encadeados) e avaliação O(log n) por frame.
    Dois pontos no mesmo `t` = degrau seco (corte de plano). Fora do intervalo das chaves, segura o valor da ponta."""
    segs = [(a[0], b[0], a[1], b[1]) for a, b in zip(keys, keys[1:]) if b[0] > a[0]]
    if not segs:
        return f"{keys[0][1]:g}" if keys else "0"

    def leaf(sg) -> str:
        t0, t1, x0, x1 = sg
        return f"{x0:g}+({x1 - x0:g})*clip((t-{t0:g})/{t1 - t0:g},0,1)" if x1 != x0 else f"{x0:g}"

    def node(lo: int, hi: int) -> str:
        if hi - lo == 1:
            return leaf(segs[lo])
        m = (lo + hi) // 2
        return f"if(lt(t,{segs[m][0]:g}),{node(lo, m)},{node(m, hi)})"

    return node(0, len(segs))


BIG_CAMERAS = 40    # acima disso o `if` encadeado de `camera_exprs` chega perto do limite de ~97 níveis do ffmpeg: usa a árvore balanceada


def camera_exprs(default_cx: float, default_cy: float, cameras: list[list[float]], tl: Any) -> tuple[str, str]:
    """Centro x/y por plano: if() aninhado, tempos convertidos de origem para a linha concatenada.
    Aceita janelas `[de, ate, cx]` (y fica no padrão) e `[de, ate, cx, cy]` (y segue o rosto, motor de áudio/câmera)."""
    cx = f"{default_cx}"
    cy = f"{default_cy}"
    if len(cameras) * len(tl.segments) > BIG_CAMERAS:
        wx: list[tuple[float, float, float]] = []
        wy: list[tuple[float, float, float]] = []
        for row in cameras:
            for (s0, s1), off in zip(tl.segments, tl.offsets):
                lo, hi = max(row[0], s0), min(row[1], s1)
                if lo < hi:
                    wx.append((lo - s0 + off, hi - s0 + off, float(row[2])))
                    if len(row) > 3:
                        wy.append((lo - s0 + off, hi - s0 + off, float(row[3])))
        wx.sort()
        wy.sort()
        return _step_tree(float(default_cx), wx), _step_tree(float(default_cy), wy)
    for row in cameras:
        i0, i1, c = row[0], row[1], row[2]
        y = row[3] if len(row) > 3 else None
        for (s0, s1), off in zip(tl.segments, tl.offsets):
            lo, hi = max(i0, s0), min(i1, s1)
            if lo < hi:
                cx = f"if(between(t,{lo - s0 + off:.3f},{hi - s0 + off:.3f}),{c:g},{cx})"
                if y is not None:
                    cy = f"if(between(t,{lo - s0 + off:.3f},{hi - s0 + off:.3f}),{y:g},{cy})"
    return cx, cy


def cx_expr(default_cx: float, cameras: list[list[float]], tl: Any) -> str:
    """Só o x (compat). Ver `camera_exprs`."""
    return camera_exprs(default_cx, 0.0, cameras, tl)[0]