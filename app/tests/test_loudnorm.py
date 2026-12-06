import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import graph, recipe as R, render as RD  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402

REAL_STDERR = """size=N/A time=00:00:27.12 bitrate=N/A speed= 120x
[Parsed_loudnorm_9 @ 000001] 
{
\t"input_i" : "-19.59",
\t"input_tp" : "-4.04",
\t"input_lra" : "3.30",
\t"input_thresh" : "-29.59",
\t"output_i" : "-14.77",
\t"output_tp" : "-1.50",
\t"output_lra" : "2.90",
\t"output_thresh" : "-24.77",
\t"normalization_type" : "dynamic",
\t"target_offset" : "0.77"
}
"""


class ParseJson(unittest.TestCase):
    def test_json_de_varias_linhas(self):
        m = RD.parse_loudnorm_json(REAL_STDERR)
        self.assertEqual(m["input_i"], "-19.59")
        self.assertEqual(m["target_offset"], "0.77")
        self.assertEqual(set(m), set(RD.LN_KEYS))

    def test_sem_json_e_none(self):
        self.assertIsNone(RD.parse_loudnorm_json("size=N/A time=00:00:01\n"))

    def test_menos_inf_do_silencio_e_falha(self):
        self.assertIsNone(RD.parse_loudnorm_json(REAL_STDERR.replace('"-19.59"', '"-inf"')))

    def test_chave_ausente_e_falha(self):
        self.assertIsNone(RD.parse_loudnorm_json(REAL_STDERR.replace('"input_thresh"', '"outra"')))


class AudioPlan(unittest.TestCase):
    def _args(self, name="podcasts/simple-plus"):
        r = R.load(name)
        tl = Timeline([(10.0, 14.0), (20.0, 26.0)], r["speed"])
        sfx = [{**s, "file": "sfx.mp3"} for s in r["sfx"]]
        music = {"file": "m.mp3", "start_s": 3.0, "volume": 0.18, "fade_s": 1.5} if (r.get("music") or {}).get("enabled") else None
        return r, tl, sfx, music

    def test_so_audio_com_vn_e_json(self):
        r, tl, sfx, music = self._args()
        p = graph.audio_plan(r, tl, Path("src.mp4"), sfx, music)
        for proibido in ("[cv]", "scale=", "overlay", "ass=", "setpts=PTS-STARTPTS[v"):
            self.assertNotIn(proibido, p.filter)
        self.assertIn("concat=n=2:v=0:a=1", p.filter)
        self.assertIn("print_format=json", p.filter)
        self.assertTrue(all(a[0] == "-vn" for a in p.inputs[:2]))
        self.assertEqual(p.audio_label, "[aln]")

    def test_mesma_cadeia_de_audio_do_build(self):
        for name in ("podcasts/simple-plus", "podcasts/standard"):
            r, tl, sfx, music = self._args(name)
            kw = {"music": music} if music else {}
            full = graph.build(r, {}, tl, Path("src.mp4"), "x.ass", None, [], sfx, [], src_w=1920, src_h=1080, **kw)
            ap = graph.audio_plan(r, tl, Path("src.mp4"), sfx, music)
            marcadores = ("atempo", "amix", "sidechaincompress", "afade", "adelay")
            a = [ln for ln in full.filter.split(";\n") if any(m in ln for m in marcadores)]
            b = [ln for ln in ap.filter.split(";\n") if any(m in ln for m in marcadores)]
            self.assertEqual(a, b, name)

    def test_build_com_medidas_so_muda_a_linha_do_loudnorm(self):
        r, tl, sfx, music = self._args()
        kw = dict(src_w=1920, src_h=1080)
        base = graph.build(r, {}, tl, Path("s.mp4"), "x.ass", None, [], sfx, [], **kw)
        m = {"input_i": "-19.59", "input_tp": "-4.04", "input_lra": "3.30", "input_thresh": "-29.59", "target_offset": "0.59"}
        two = graph.build(r, {}, tl, Path("s.mp4"), "x.ass", None, [], sfx, [], loudnorm_measured=m, **kw)
        diff = [(x, y) for x, y in zip(base.filter.split(";\n"), two.filter.split(";\n")) if x != y]
        self.assertEqual(len(diff), 1)
        self.assertIn("measured_I=-19.59", diff[0][1])
        self.assertIn("linear=true", diff[0][1])
        self.assertEqual(len(base.filter.split(";\n")), len(two.filter.split(";\n")))


if __name__ == "__main__":
    unittest.main()
