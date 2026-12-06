import re
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import graph, recipe as R  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402


def _eval(expr: str, t: float) -> float:
    """Avaliador mínimo das expressões do ffmpeg usadas aqui (if, lt, clip, between)."""
    e = re.sub(r"\b(if|lt|clip|between)\(", r"_\1(", expr)
    env = {"t": t, "_if": lambda c, a, b: a if c else b, "_lt": lambda a, b: a < b,
           "_clip": lambda v, lo, hi: min(max(v, lo), hi), "_between": lambda v, a, b: a <= v <= b}
    return eval(e, {"__builtins__": {}}, env)


def _depth(expr: str) -> int:
    d = m = 0
    for ch in expr:
        d += ch == "("
        d -= ch == ")"
        m = max(m, d)
    return m


class TrackExpr(unittest.TestCase):
    def test_interpola_como_np_interp(self):
        keys = [[0.0, 800.0], [2.0, 900.0], [2.0, 1200.0], [5.0, 1000.0]]
        e = graph.track_expr(keys)
        for t in (0.0, 0.7, 1.99, 2.0, 3.3, 5.0, 6.0):
            ref = np.interp(t, [0, 2, 5], [800, 900, 1000]) if t < 2 else np.interp(t, [2, 5], [1200, 1000])
            self.assertAlmostEqual(_eval(e, t), float(ref), places=2)

    def test_profundidade_logaritmica(self):
        for n in (1, 2, 97, 98, 1000):
            keys = [[i * 0.04, 800 + (i % 7)] for i in range(n + 1)]
            e = graph.track_expr(keys)
            self.assertLessEqual(e.count("if(") and max(_depth_if(e), 0), int(np.ceil(np.log2(n + 1))) + 2)

    def test_uma_chave_vira_constante(self):
        self.assertEqual(graph.track_expr([[0.0, 640.0]]), "640")


def _depth_if(expr: str) -> int:
    """Profundidade de if() aninhados (não de parênteses)."""
    d = m = 0
    i = 0
    stack = []
    while i < len(expr):
        if expr.startswith("if(", i):
            stack.append(1)
            d += 1
            m = max(m, d)
            i += 3
            continue
        if expr[i] == "(":
            stack.append(0)
        elif expr[i] == ")":
            d -= stack.pop()
        i += 1
    return m


class BuildTrack(unittest.TestCase):
    def _build(self, **kw):
        r = R.load("podcasts/simple-plus")
        tl = Timeline([(0.0, 10.0)], r["speed"])
        return graph.build(r, {}, tl, Path("s.mp4"), "x.ass", None, [], [], [], src_w=1920, src_h=1080, **kw)

    def test_sem_track_nao_muda_o_filtro(self):
        self.assertEqual(self._build().filter, self._build(track=None).filter)

    def test_com_track_o_crop_usa_a_arvore(self):
        p = self._build(track=[[0.0, 800.0], [5.0, 900.0], [10.0, 850.0]])
        self.assertIn("lt(t,", p.filter)
        self.assertIn("crop=1080:1920:x='clip((", p.filter)

    def test_muitas_janelas_de_camera_nao_estouram_o_limite_do_ffmpeg(self):
        r = R.load("podcasts/simple-plus")
        tl = Timeline([(0.0, 300.0)], 1.0)
        cams = [[i * 2.0, i * 2.0 + 2.0, 700 + i] for i in range(120)]
        cx, _ = graph.camera_exprs(960, 0.0, cams, tl)
        self.assertLessEqual(_depth_if(cx), 12)
        self.assertAlmostEqual(_eval(cx, 41.0), 720.0)
        self.assertAlmostEqual(_eval(cx, 999.0), 960.0)


if __name__ == "__main__":
    unittest.main()
