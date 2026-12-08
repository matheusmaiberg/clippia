"""Rede de proteção do grafo: o filtro e as entradas de cada receita não mudam sem decisão explícita.
Fixture sintética, sem I/O e sem campanha. Regenerar de propósito: UPDATE_GOLDEN=1 clippia test (e revisar o diff)."""
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import graph, recipe as R  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402

GOLD = Path(__file__).parent / "golden" / "recipes"


def recipe_names() -> list[str]:
    return sorted(p.parent.relative_to(R.RECIPES_ROOT).as_posix() for p in R.RECIPES_ROOT.rglob("recipe.json"))


def fixture_plan(name: str) -> graph.Plan:
    r = R.load(name)
    tl = Timeline([(10.0, 14.0), (20.0, 26.0)], r["speed"])
    sw = int(r["canvas"].get("source_w") or 1920)
    kw: dict = {"src_w": sw, "src_h": round(sw * 9 / 16)}
    lay = r["layout"]["type"]
    pops = [{"file": "pop.png", "at": 1.0, "duration": 2.0, "side": "right", "height": 600, "y": 800}] if r["pop"].get("enabled") else []
    sfx = [{**s, "file": "sfx.mp3"} for s in r["sfx"]]
    if lay == "split":
        kw["photos"] = [{"file": "p1.jpg", "start": 1.0, "end": 3.0, "fit": "cover", "focus_x": 0.5, "focus_y": 0.5},
                        {"file": "p2.png", "start": 3.0, "end": 6.0, "fit": "cutout"}]
    if lay == "split-video":
        kw["vclips"] = [{"file": "v.mp4", "start": 1.0, "end": 4.0, "src_start": 30.0, "src_end": 33.0, "crop": [1280, 720, 0, 0]}]
    if r.get("overlay") or r.get("interludes"):
        kw["overlay"] = Path("ovl.webm")
    if (r.get("tracking") or {}).get("enabled"):
        kw["track"] = [[0.0, 900.0], [4.0, 950.0], [4.0, 1100.0], [10.0, 1050.0]]
    if (r.get("broll") or {}).get("enabled"):
        kw["broll"] = [{"file": "b.mp4", "src_start": 5.0, "start": 2.0, "end": 4.0}]
    if (r.get("music") or {}).get("enabled"):
        kw["music"] = {"file": "m.mp3", "start_s": 3.0, "volume": 0.18, "fade_s": 1.5}
    wm = Path("wm.png") if r["watermark"].get("file") else None
    return graph.build(r, {}, tl, Path("src.mp4"), "x.ass", wm, pops, sfx, [[10.0, 14.0, 900.0], [20.0, 26.0, 1000.0]], **kw)


def stress_plan(base: str, over: dict | None = None, speed: float | None = None, **kw) -> graph.Plan:
    """Plano sintético a partir de uma receita real, com as combinações que nenhuma receita cobre sozinha."""
    r = R.deep_merge(R.load(base), over or {})
    tl = Timeline([(10.0, 16.0), (30.0, 41.5), (50.0, 58.0)], speed or r["speed"])
    sw = int(r["canvas"].get("source_w") or 1920)
    args: dict = {"src_w": sw, "src_h": round(sw * 9 / 16),
                  "cameras": [[10.0, 16.0, 900.0], [30.0, 41.5, 1000.0], [50.0, 58.0, 860.0]],
                  "pops": [], "sfx": []}
    args.update(kw)
    wm = Path("wm.png") if r["watermark"].get("file") else None
    cameras = args.pop("cameras")
    pops = args.pop("pops")
    sfx = args.pop("sfx")
    return graph.build(r, {}, tl, Path("src.mp4"), "x.ass", wm, pops, sfx, cameras, **args)


PHOTOS = [{"file": "p1.jpg", "start": 1.0, "end": 3.0, "fit": "cover", "focus_x": 0.5, "focus_y": 0.5},
          {"file": "p2.png", "start": 3.0, "end": 6.0, "fit": "cutout"},
          {"file": "p3.jpg", "start": 6.0, "end": 9.0, "fit": "cover", "focus_x": 0.3, "focus_y": 0.7}]


def assert_golden(tc: unittest.TestCase, stem: str, plan: graph.Plan) -> None:
    f, i = GOLD / f"{stem}.filter.txt", GOLD / f"{stem}.inputs.json"
    inputs = json.dumps(plan.inputs, ensure_ascii=False, indent=1) + "\n"
    if os.environ.get("UPDATE_GOLDEN"):
        f.write_text(plan.filter, encoding="utf-8", newline="\n")
        i.write_text(inputs, encoding="utf-8", newline="\n")
    tc.assertTrue(f.exists(), f"sem golden para {stem}: rode UPDATE_GOLDEN=1")
    tc.assertEqual(plan.filter, f.read_text(encoding="utf-8"))
    tc.assertEqual(inputs, i.read_text(encoding="utf-8"))


class StressFixtures(unittest.TestCase):
    """Combinações que uma receita sozinha não cobre: atempo + B-roll + música + sfx, split com tracking,
    overlay com marca no centro e muitas câmeras. Congela a ordem das camadas do grafo."""

    def test_speed115_broll_music_sfx(self):
        plan = stress_plan("podcasts/simple/plus", speed=1.15,
                           broll=[{"file": "b.mp4", "src_start": 5.0, "start": 2.0, "end": 4.0}],
                           music={"file": "m.mp3", "start_s": 3.0, "volume": 0.18, "fade_s": 1.5},
                           sfx=[{"at_s": 0.4, "file": "sfx.mp3", "skip_s": 1.0, "volume": 0.6, "role": "riser"}])
        assert_golden(self, "_stress__speed115_broll_music_sfx", plan)

    def test_split_photos_track_pops(self):
        plan = stress_plan("podcasts/split", over={"pop": {"enabled": True}}, photos=PHOTOS,
                           track=[[0.0, 900.0], [4.0, 950.0], [4.0, 1100.0], [10.0, 1050.0]],
                           pops=[{"file": "pop.png", "at": 1.0, "duration": 2.0, "side": "right", "height": 600, "y": 800},
                                 {"file": "pop2.png", "at": 6.0, "duration": 1.5, "side": "left", "height": 420, "y": 700}])
        assert_golden(self, "_stress__split_photos_track_pops", plan)

    def test_overlay_watermark_center(self):
        plan = stress_plan("podcasts/interlude", overlay=Path("ovl.webm"),
                           music={"file": "m.mp3", "start_s": 0.0, "volume": 0.12, "fade_s": 1.0})
        assert_golden(self, "_stress__overlay_watermark_center", plan)

    def test_many_cameras(self):
        cams = [[float(t), float(t) + 2.0, 700.0 + (i % 5) * 90.0] for i, t in enumerate(range(0, 80, 2))]
        plan = stress_plan("podcasts/simple", cameras=cams[:40],
                           sfx=[{"at_s": 1.0, "file": "sfx.mp3", "skip_s": 0.0, "volume": 0.5, "role": "pop"}])
        assert_golden(self, "_stress__many_cameras", plan)


class AudioPlanSnapshots(unittest.TestCase):
    """A passada 1 do loudnorm (audio_plan) e a passada 2 (loudnorm_measured) não podem mudar sem decisão:
    é o que o render mede e o que ele entrega."""

    MEASURED = {"input_i": "-17.20", "input_tp": "-2.10", "input_lra": "9.40",
                "input_thresh": "-27.60", "target_offset": "0.20"}
    CASES = {
        "split": ("podcasts/split",
                  [{"at_s": 0.4, "file": "sfx.mp3", "skip_s": 1.0, "volume": 0.6, "role": "riser"}], None),
        "simple-plus": ("podcasts/simple/plus",
                        [{"at_s": 0.2, "file": "sfx.mp3", "skip_s": 0.5, "volume": 0.5, "role": "riser"}],
                        {"file": "m.mp3", "start_s": 3.0, "volume": 0.18, "fade_s": 1.5}),
    }

    def test_audio_plan_identico_ao_golden(self):
        for stem, (base, sfx, music) in self.CASES.items():
            with self.subTest(receita=base):
                r = R.load(base)
                tl = Timeline([(10.0, 14.0), (20.0, 26.0)], r["speed"])
                p = graph.audio_plan(r, tl, Path("src.mp4"), sfx, music)
                self.assertTrue(p.filter.endswith("[aln]") or p.filter.endswith("aresample=48000"), p.filter[-80:])
                self.assertIn("print_format=json", p.filter)
                self.assertTrue(all(i[0] == "-vn" for i in p.inputs[:2]), p.inputs[:2])
                assert_golden(self, f"_audio__{stem}", p)

    def test_loudnorm_medido_identico_ao_golden(self):
        plan = stress_plan("podcasts/split", photos=PHOTOS, loudnorm_measured=self.MEASURED)
        self.assertIn("measured_I=-17.20", plan.filter)
        self.assertIn("linear=true", plan.filter)
        assert_golden(self, "_measured__split", plan)
        plan2 = stress_plan("podcasts/simple/plus", loudnorm_measured=self.MEASURED,
                            music={"file": "m.mp3", "start_s": 0.0, "volume": 0.15, "fade_s": 1.0})
        assert_golden(self, "_measured__simple-plus", plan2)


class RecipeSnapshots(unittest.TestCase):
    def test_cada_receita_tem_filtro_e_entradas_identicos_ao_golden(self):
        names = recipe_names()
        self.assertGreaterEqual(len(names), 12)
        GOLD.mkdir(parents=True, exist_ok=True)
        for name in names:
            with self.subTest(receita=name):
                plan = fixture_plan(name)
                stem = name.replace("/", "__")
                f, i = GOLD / f"{stem}.filter.txt", GOLD / f"{stem}.inputs.json"
                inputs = json.dumps(plan.inputs, ensure_ascii=False, indent=1) + "\n"
                if os.environ.get("UPDATE_GOLDEN"):
                    f.write_text(plan.filter, encoding="utf-8", newline="\n")
                    i.write_text(inputs, encoding="utf-8", newline="\n")
                self.assertTrue(f.exists(), f"sem golden para {name}: rode UPDATE_GOLDEN=1")
                self.assertEqual(plan.filter, f.read_text(encoding="utf-8"))
                self.assertEqual(inputs, i.read_text(encoding="utf-8"))
                self.assertEqual(plan.audio_label, "[aln]" if "loudnorm" in plan.filter else plan.audio_label)

    def test_build_e_deterministico(self):
        a, b = fixture_plan("podcasts/split"), fixture_plan("podcasts/split")
        self.assertEqual(a.filter, b.filter)
        self.assertEqual(a.inputs, b.inputs)
        self.assertEqual(a.audio_label, b.audio_label)


if __name__ == "__main__":
    unittest.main()
