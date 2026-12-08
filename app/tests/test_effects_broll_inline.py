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


if __name__ == "__main__":
    unittest.main()
