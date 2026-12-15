"""core.media_probe: ffprobe único + parser ebur128 Summary único."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.media_probe import measure_ebur128, parse_ebur128_summary, probe_duration, probe_video  # noqa: E402

EBUR128_STDERR = """[Parsed_ebur128_0 @ 0001] t: 1.0 TARGET:-23 LUFS    M: -31.0 S: -40.0 I: -38.5 LUFS LRA: 0.0 LUFS
[Parsed_ebur128_0 @ 0001] t: 2.0 TARGET:-23 LUFS    M: -25.0 S: -30.0 I: -30.0 LUFS LRA: 1.2 LUFS
[Parsed_ebur128_0 @ 0001] Summary:

  Integrated loudness:
    I:         -19.6 LUFS
    Threshold: -29.6 LUFS

  Loudness range:
    LRA:         3.3 LUFS
    Threshold: -39.2 LUFS
    LRA low:   -21.8 LUFS
    LRA high:  -18.5 LUFS

  True peak:
    Peak:       -3.2 dBFS
"""


class ParseEbur128Tests(unittest.TestCase):
    def test_le_integrado_nao_momentaneo(self):
        self.assertEqual(parse_ebur128_summary(EBUR128_STDERR), {"lufs_i": -19.6, "tp": -3.2})

    def test_sem_summary_nao_acha_momentaneo(self):
        txt = "[Parsed_ebur128] t: 1.0 I: -38.5 LUFS\n"
        self.assertEqual(parse_ebur128_summary(txt), {"lufs_i": None, "tp": None})

    def test_measure_via_ffmpeg_fake(self):
        fake = lambda cmd, **kw: SimpleNamespace(returncode=0, stdout="", stderr=EBUR128_STDERR)  # noqa: E731
        with mock.patch("core.media_probe.subprocess.run", side_effect=fake):
            self.assertEqual(measure_ebur128(Path("x.mp4")), {"lufs_i": -19.6, "tp": -3.2})

    def test_reference_loudness_e_integrado_correcao(self):
        """CORRECÇÃO nomeada: reference.loudness lia o último I: qualquer
        (momentâneo); agora lê o integrado do Summary."""
        from factories.reference.reference import loudness
        fake = lambda cmd, **kw: SimpleNamespace(returncode=0, stdout="", stderr=EBUR128_STDERR)  # noqa: E731
        with mock.patch("core.media_probe.subprocess.run", side_effect=fake):
            self.assertEqual(loudness(Path("v.mp4")), -19.6)
        sem_summary = lambda cmd, **kw: SimpleNamespace(  # noqa: E731
            returncode=0, stdout="", stderr="[x] I: -38.5 LUFS\n")
        with mock.patch("core.media_probe.subprocess.run", side_effect=sem_summary):
            self.assertIsNone(loudness(Path("v.mp4")))

    def test_wrappers_render_e_scorecard_mesmas_chaves(self):
        from factories.edit import render as RD
        from factories.edit.scorecard import measure_audio
        fake = lambda cmd, **kw: SimpleNamespace(returncode=0, stdout="", stderr=EBUR128_STDERR)  # noqa: E731
        with mock.patch("core.media_probe.subprocess.run", side_effect=fake):
            self.assertEqual(measure_audio(Path("x.mp4")), {"lufs_i": -19.6, "true_peak_db": -3.2})
            v = RD.verify_loudness(Path("x.mp4"), {"I": -19.6})
            self.assertEqual((v["lufs_i"], v["tp"], v["ok"]), (-19.6, -3.2, True))


class ProbeVideoDurationTests(unittest.TestCase):
    def _fake_json(self, payload):
        return lambda cmd, **kw: SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")  # noqa: E731

    def test_probe_video_e_opcoes(self):
        payload = {"streams": [{"width": 1920, "height": 1080, "r_frame_rate": "30000/1001", "start_time": "0.04"}],
                   "format": {"duration": "12.5"}}
        with mock.patch("core.media_probe.subprocess.run", side_effect=self._fake_json(payload)):
            self.assertEqual(probe_video(Path("v.mp4")), {"w": 1920, "h": 1080, "dur": 12.5})
            d = probe_video(Path("v.mp4"), with_fps=True, with_start=True)
            self.assertAlmostEqual(d["fps"], 30000 / 1001, places=6)
            self.assertEqual(d["start"], 0.04)

    def test_probe_duration_e_tolerante(self):
        fake = lambda cmd, **kw: SimpleNamespace(returncode=0, stdout="12.5\n", stderr="")  # noqa: E731
        with mock.patch("core.media_probe.subprocess.run", side_effect=fake):
            self.assertEqual(probe_duration(Path("a.mp4")), 12.5)
        with mock.patch("core.media_probe.subprocess.run", side_effect=OSError("sem ffprobe")):
            self.assertEqual(probe_video(Path("a.mp4"), tolerant=True), {})
            with self.assertRaises(OSError):
                probe_video(Path("a.mp4"))

    def test_manifest_tolerante_timeout30(self):
        from factories.assets.manifest import probe as manifest_probe
        with mock.patch("core.media_probe.subprocess.run", side_effect=OSError("x")) as run:
            self.assertEqual(manifest_probe(Path("a.mp4")), {})
        # timeout=30 repassado ao subprocesso
        payload = {"streams": [{"width": 640, "height": 360, "r_frame_rate": "30/1"}], "format": {"duration": "3.25"}}
        with mock.patch("core.media_probe.subprocess.run", side_effect=self._fake_json(payload)) as run:
            self.assertEqual(manifest_probe(Path("a.mp4")), {"duration_s": 3.25, "width": 640, "height": 360})
            self.assertEqual(run.call_args.kwargs.get("timeout"), 30)


if __name__ == "__main__":
    unittest.main()
