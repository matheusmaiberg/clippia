"""Pós-revisão #2 — B-roll inline do graph.py (fallback sem registry)."""
import unittest
from pathlib import Path
import sys

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.edit import graph
from factories.edit.timeline import Timeline


class TestBrollInline(unittest.TestCase):
    def test_inline_devolve_duas_linhas_separadas(self):
        tl = Timeline(segments=[(0.0, 10.0)], speed=1.0)
        b = {"file": "x.mp4", "src_start": 0.0, "start": 2.0, "end": 3.5}
        br = {"in_s": 0.12, "in_curve": 3}
        lines, bi = graph._broll_inline({}, tl, b, 3, 1080, 1920, 1.0, 30, br, "bg", 0)
        self.assertIsInstance(lines, list)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].endswith("[br0]"))
        self.assertTrue(lines[1].startswith("[bg][br0]overlay="))
        self.assertTrue(lines[1].endswith("[bo0]"))
        for l in lines:
            self.assertNotIn("][br0][bg]", l)
        self.assertEqual(bi[0][-2:], ["-i", "x.mp4"])


class _FakeReg:
    def __init__(self, effect):
        self._e = effect

    def get(self, _id):
        return self._e


class _FakeEffect:
    def build(self, params, ctx):
        from factories.effects.core.contract import FxOut
        return FxOut(filters=["scale=1080:1920"], inputs=[], out="", findings=[])


class TestBrollLayerFallback(unittest.TestCase):
    def _run(self, effect):
        recipe = {"canvas": {"w": 1080, "h": 1920, "source_w": 1920}, "broll": {"in_s": 0.12}}
        tl = Timeline(segments=[(0.0, 10.0)], speed=1.0)
        broll = [{"file": "C:/x.mp4", "src_start": 0.0, "start": 2.0, "end": 3.5}]
        orig = graph.Registry.discover
        graph.Registry.discover = staticmethod(lambda *a, **k: _FakeReg(effect))
        graph.reset_registry()
        try:
            return graph._broll_layer(recipe, tl, broll, 3, "bg")
        finally:
            graph.Registry.discover = orig
            graph.reset_registry()

    def _assert_ok(self, fg, last):
        self.assertEqual(len(fg), 2, fg)
        self.assertEqual(last, "bo0")
        for l in fg:
            self.assertEqual(l.count("overlay="), 1 if "overlay=" in l else 0)
        self.assertNotIn("[br0][bg]", ";".join(fg))

    def test_sem_efeito_no_registry(self):
        fg, bi, last = self._run(None)
        self._assert_ok(fg, last)

    def test_efeito_com_menos_de_dois_filtros(self):
        fg, bi, last = self._run(_FakeEffect())
        self._assert_ok(fg, last)


if __name__ == "__main__":
    unittest.main()
