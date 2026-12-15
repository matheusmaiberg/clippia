"""Nível avançado (dividido/papel): resolução de tempos, compliance do plano, HTML determinístico/offline, sfx e composição no grafo."""
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.motion import elements as E  # noqa: E402
from factories.edit import advanced, graph, preflight, recipe as R, sfx_bus  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402


def W(txt: str, step: float = 0.3) -> list[dict]:
    return [{"w": " " + w, "s": i * step, "e": i * step + step * 0.8, "p": 1} for i, w in enumerate(txt.split())]


PLAN = {"schema": "visual_plan/1", "caption_fixes": {"plays": "planes"},
        "scenes": [{"id": "s1", "from": "start"}, {"id": "s2", "from_say": "never balled"}],
        "items": [{"id": "a", "scene": "s1", "el": "mesa_papel", "layer": "under", "at": "start", "box": [0, 0, 1080, 1920]},
                  {"id": "b", "scene": "s1", "el": "carimbo", "layer": "under", "say": "balling", "align": "land", "box": [100, 1300, 700, 1500], "text": "NEVER", "params": {"rot": -8},
                   "motion": {"enter": "stamp_slam"}, "sfx": [{"on": "enter", "som": "thud"}]},
                  {"id": "c", "scene": "s2", "el": "etiqueta_texto", "layer": "over", "say": "never balled", "box": [40, 700, 620, 840], "text": "SHANNON BRIGGS|CHAMP"}]}


class Resolve(unittest.TestCase):
    def setUp(self):
        self.words = W("they think they balling but they never balled and done")
        self.tl = Timeline([(0, 3.0)], 1.0)

    def test_anchors_quantized_and_land(self):
        r = advanced.resolve(PLAN, self.words, self.tl)
        b = next(i for i in r["items"] if i["id"] == "b")
        self.assertAlmostEqual(b["t_land"], round(0.9 * 30) / 30, places=3)             # palavra 'balling' começa em 0,9 s
        self.assertAlmostEqual(b["t_in"], b["t_land"] - 0.12, places=1)                 # stamp_slam dura 0,12 s antes de pousar
        self.assertTrue(all(abs(i["t_in"] * 30 - round(i["t_in"] * 30)) < 1e-6 for i in r["items"]))   # quadro inteiro de 30 fps
        self.assertEqual([s["id"] for s in r["scenes"]], ["s1", "s2"])
        self.assertEqual(r["frames"], round(r["dur"] * 30))
        self.assertTrue(any(e["som"] == "thud" for e in r["sfx"]))
        self.assertEqual(r["warnings"], [])

    def test_missing_anchor_warns_and_uses_t_ref(self):
        plan = {**PLAN, "items": PLAN["items"] + [{"id": "z", "scene": "s1", "el": "carimbo", "layer": "under", "say": "inexistente", "t_ref": 1.5, "box": [0, 0, 10, 10], "text": "X"}]}
        r = advanced.resolve(plan, self.words, self.tl)
        self.assertTrue(r["warnings"])
        self.assertAlmostEqual(next(i for i in r["items"] if i["id"] == "z")["t_in"], 1.4, places=1)

    def test_validate_blocks_brand_ai_and_animated_real_person(self):
        bad = {**PLAN, "items": [{**PLAN["items"][1], "text": "UFC LEGEND"}, {**PLAN["items"][2], "text": "MADE BY AI"},
                                  {**PLAN["items"][1], "id": "p", "pessoa_real": True, "motion": {"enter": "stamp_slam"}}]}
        codes = {f["codigo"] for f in advanced.validate(bad, advanced.resolve(bad, self.words, self.tl)) if f["nivel"] == "ERRO"}
        self.assertEqual(codes, {"marca_no_texto", "menciona_ia", "pessoa_real_animada"})
        self.assertEqual([f for f in advanced.validate(PLAN, advanced.resolve(PLAN, self.words, self.tl)) if f["nivel"] == "ERRO"], [])

    def test_caption_fixes_only_text(self):
        out = advanced.apply_caption_fixes([{"w": " private", "s": 0, "e": 1}, {"w": " plays,", "s": 1, "e": 2}], {"plays": "planes"})
        self.assertEqual(out[1]["w"], " planes,")
        self.assertEqual((out[1]["s"], out[1]["e"]), (1, 2))


class Html(unittest.TestCase):
    def test_html_is_offline_deterministic_and_valid_contract(self):
        words, tl = W("they think they balling but they never balled and done"), Timeline([(0, 3.0)], 1.0)
        r = advanced.resolve(PLAN, words, tl)
        h1, h2 = advanced.build_html(r, {}), advanced.build_html(r, {})
        self.assertEqual(h1, h2)
        self.assertNotRegex(h1, r"Math\.random|Date\.now|https?://(?!www\.w3\.org)|setTimeout|repeat:\s*-1")
        self.assertIn('data-composition-id="main"', h1)
        self.assertIn("window.__timelines[\"main\"]=tl", h1)
        self.assertEqual(h1.count('class="clip" id="e_b"'), 1)
        self.assertNotRegex(h1, r'tween\([^)]*visibility')                              # contrato: nunca animar visibility em .clip

    def test_torn_and_quantize(self):
        self.assertEqual(E.torn("k", 100, 50), E.torn("k", 100, 50))
        self.assertNotEqual(E.torn("k", 100, 50), E.torn("j", 100, 50))
        self.assertAlmostEqual(E.q(1.01), 1.0, places=3)


class Sfx(unittest.TestCase):
    def test_bus_places_events_and_limits_peak(self):
        with tempfile.TemporaryDirectory() as d:
            lib = sfx_bus.synth_library(Path(d) / "lib")
            self.assertEqual(set(lib), set(sfx_bus.LIB))
            r = sfx_bus.build_bus([{"t": 0.5, "som": "thud"}, {"t": 1.0, "som": "pop", "ganho_db": 6}], 2.0, lib, Path(d) / "bus.wav")
            self.assertEqual(r["eventos"], 2)
            self.assertLessEqual(r["peak_dbfs"], -11.9)


class Compose(unittest.TestCase):
    def test_overlay_enters_graph_below_watermark_and_at_30fps(self):
        rec = R.load("podcasts/dividido/papel")
        tl = Timeline([(10, 14), (20, 26)], rec["speed"])
        plan = graph.build(rec, {}, tl, Path("s.mp4"), "x.ass", Path("wm.png"), [], [], [], None, None, Path("ov.webm"))
        f = plan.filter
        self.assertIn("fps=26.086957", f)                                               # 30 / 1,15: cada quadro do overlay = 1 quadro de saída
        self.assertIn("setpts=(PTS-STARTPTS)*1.15", f)
        self.assertLess(f.index("overlay=0:0:format=auto:eof_action=pass"), f.index("[wm]overlay"))
        self.assertIn(["-c:v", "libvpx-vp9", "-i", "ov.webm"], plan.inputs)             # decoder com alfa ANTES do -i
        plain = graph.build(R.load("podcasts/dividido/cartoes"), {}, tl, Path("s.mp4"), "x.ass", Path("wm.png"), [], [], [])
        self.assertNotIn("libvpx", " ".join(" ".join(a) for a in plain.inputs))        # nível básico intocado

    def test_face_projection_and_cover_rules(self):
        rec = R.load("podcasts/dividido/papel")
        box = preflight.project_face([0.78, 0.10, 0.88, 0.42], 1470.0, rec)
        self.assertTrue(0 <= box[0] < box[2] <= 1080 and 0 <= box[1] < box[3] <= 960)
        tl = Timeline([(0, 5.0)], 1.0)
        res = {"dur": 5.0, "items": [{"id": "x", "el": "etiqueta_texto", "layer": "over", "box": [int(box[0]), int(box[1]), int(box[2]) + 10, int(box[3]) + 10], "t_in": 0.0, "t_out": 2.0}]}
        spec = {"cameras": [[0, 5.0, 1470.0]]}
        cfg = {"wide": {"cx": 1470, "face_box": [0.78, 0.10, 0.88, 0.42]}}
        codes = {f["codigo"] for f in preflight.advanced_findings(res, spec, tl, cfg, rec, {"marca_dagua": [20, 100, 350, 275]})}
        self.assertIn("elemento_cobre_rosto", codes)


if __name__ == "__main__":
    unittest.main()
