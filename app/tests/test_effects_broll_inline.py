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
        # PRD-3 RF6/F3: efeito presente com <2 filtros = ERRO nomeado, nunca fallback silencioso p/ inline.
        with self.assertRaises(SystemExit) as cm:
            self._run(_FakeEffect())
        self.assertIn("video.broll.fullscreen devolveu 1 filtro(s) (<2)", str(cm.exception))
        self.assertIn("sem fallback silencioso", str(cm.exception))


FULL = {"in_s": 0.12, "in_curve": 3, "blur_sigma": 28, "alpha_in_s": 0.06, "settle_scale": 1.04, "settle_s": 0.4}
FILE = "C:/b.mp4"


class ParidadeFiltro(unittest.TestCase):
    """PRD-3 F3: paridade efeito×inline medida (filtros). Igualdade trava os casos que hoje casam;
    as divergências conhecidas ficam nomeadas (issue F3) — se o efeito for corrigido, este teste
    acusa e o inline pode sair. Frames: divergência confirmada em experimento ffmpeg (report PRD-3)."""

    def _par(self, br, speed=1.0, item_speed=None, box=False):
        from factories.effects.core.contract import AssetView
        rec = {"canvas": {"w": 1080, "h": 1920, "fps": 30, "source_w": 1920}, "broll": dict(br)}
        if box:
            rec["framing"] = {"mask": {"enabled": True, "width": 900, "offset_y": 100}}
        tl = Timeline([(0.0, 40.0)], speed)
        b = {"file": FILE, "src_start": 5.0, "start": 4.4, "end": 6.4}
        if item_speed is not None:
            b["speed"] = item_speed
        graph.reset_registry()
        assets = AssetView(paths={FILE: Path(FILE)}, sha1s={})
        fg, inputs, _ = graph._broll_layer(rec, tl, [dict(b)], 3, "bg", assets=assets)
        bk = (900, 1124) if box else None
        bx0 = (1080 - 900) // 2 if box else 0
        by0 = (1920 - 1124) // 2 + 100 if box else 0
        lines, bi = graph._broll_inline(rec, tl, dict(b), 3, 1080, 1920, speed, graph.FPS_OUT, dict(br), "bg", 0, bk, bx0, by0)
        return fg, lines, inputs, bi

    def test_iguais_speed1_base_combo_fit_box_settle(self):
        for nome, kw in (("base", dict(br={})),
                         ("combo", dict(br=FULL)),
                         ("fit+combo", dict(br={**FULL, "fit": "fit"})),
                         ("box+combo", dict(br=FULL, box=True)),
                         ("settle sem in_s", dict(br={"in_s": 0.0, "settle_scale": 1.04, "settle_s": 0.4}))):
            with self.subTest(caso=nome):
                fg, lines, inputs, bi = self._par(**kw)
                self.assertEqual(fg, lines)
                self.assertEqual(inputs, bi)

    def test_paridade_speed_e_blur_alpha_issue_f3(self):
        """Issue #42 (C2): os casos que divergiam agora têm paridade verde efeito×inline (filtros+inputs)."""
        # speed≠1: efeito recebe `speed` pelo schema e divide o setpts como o inline.
        fg, lines, inputs, bi = self._par({}, speed=1.15)
        self.assertEqual(fg, lines)
        self.assertEqual(inputs, bi)
        self.assertIn("setpts=(PTS-STARTPTS)/1.15+", fg[0])
        # speed por item: fps do efeito = FPS_OUT/b_speed, como o inline.
        fg, lines, inputs, bi = self._par({}, item_speed=1.5)
        self.assertEqual(fg, lines)
        self.assertEqual(inputs, bi)
        self.assertIn("fps=20.000000", fg[0])
        # blur/alpha sem in_s: ambos ignoram (sem deslize não há blur/fade).
        fg, lines, inputs, bi = self._par({"in_s": 0.0, "blur_sigma": 28, "alpha_in_s": 0.06})
        self.assertEqual(fg, lines)
        self.assertEqual(inputs, bi)
        self.assertNotIn("gblur=", fg[0])

    def test_paridade_matriz_com_speed_item_fit_box_combo(self):
        """Issue #42 (C2): matriz cruzada speed global × speed por item × combo × fit × box."""
        for nome, kw in (("speed1.15+combo", dict(br=FULL, speed=1.15)),
                         ("speed1.15+combo+fit", dict(br={**FULL, "fit": "fit"}, speed=1.15)),
                         ("speed1.15+item0.85+combo+box", dict(br=FULL, speed=1.15, item_speed=0.85, box=True)),
                         ("item1.5+settle sem in_s", dict(br={"in_s": 0.0, "settle_scale": 1.04, "settle_s": 0.4},
                                                        speed=1.15, item_speed=1.5))):
            with self.subTest(caso=nome):
                fg, lines, inputs, bi = self._par(**kw)
                self.assertEqual(fg, lines)
                self.assertEqual(inputs, bi)


if __name__ == "__main__":
    unittest.main()
