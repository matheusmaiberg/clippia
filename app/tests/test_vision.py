import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import camera  # noqa: E402
from factories.vision import face  # noqa: E402


class FakeFrames:
    """Detector determinístico: devolve uma posição por faixa de tempo, sem MediaPipe."""

    def __init__(self, positions):
        self.positions = positions
        self.calls = 0

    def __call__(self, src, t, roi, source_w, source_h=None):
        self.calls += 1
        for (a, b), pos in self.positions.items():
            if a <= t < b:
                return pos
        return None


class VisionTrack(unittest.TestCase):
    def test_track_opens_windows_only_after_consecutive_samples(self):
        det = FakeFrames({(0.0, 1.0): (100.0, 200.0), (1.0, 3.01): (200.0, 200.0)})
        wins, samples, warns = face.track(
            Path("v.mp4"), [(0.0, 3.0)], (0.0, 0.0, 1.0, 1.0), 1280, 720,
            100.0, 200.0, step=0.5, threshold=24.0, min_samples=2, detect=det,
        )
        self.assertEqual(len(wins), 2)
        self.assertEqual(wins[0], [0.0, 1.0, 100.0, 200.0])
        self.assertEqual(wins[1][0], 1.0)
        self.assertEqual(wins[1][2:], [200.0, 200.0])
        self.assertTrue(all(w[0] < w[1] for w in wins))
        self.assertTrue(all(w[1] <= 3.0 + 1e-6 for w in wins))
        self.assertGreater(len(samples), 0)
        self.assertEqual(warns, [])

    def test_track_ignores_one_frame_noise(self):
        det = FakeFrames({(0.0, 1.0): (100.0, 200.0), (1.0, 1.5): (200.0, 200.0), (1.5, 3.0): (100.0, 200.0)})
        wins, _, _ = face.track(
            Path("v.mp4"), [(0.0, 3.0)], None, 1280, 720, 100.0, 200.0,
            step=0.5, threshold=24.0, min_samples=2, detect=det,
        )
        self.assertEqual(len(wins), 1)

    def test_track_warns_when_no_face(self):
        det = FakeFrames({})
        _, _, warns = face.track(
            Path("v.mp4"), [(0.0, 1.0)], None, 1280, 720, 100.0, 200.0,
            step=0.5, detect=det,
        )
        self.assertTrue(all("sem rosto" in w for w in warns))


class CameraInjection(unittest.TestCase):
    def test_plan_uses_injected_detector_instead_of_skin(self):
        calls = []

        def detect(src, t, roi, sw, sh):
            calls.append(t)
            return 123.0, 234.0

        segs = [(0.0, 4.0)]
        from unittest.mock import patch

        with patch.object(camera, "scene_cuts", lambda *a, **k: []):
            cams, warns, _ = camera.plan(
                Path("v.mp4"), segs, Path("sem-cameras"), 999, [],
                roi=(0.0, 0.0, 1.0, 1.0), source_w=1280, track_y=True,
                source_h=720, default_y=100, face_detect=detect,
            )
        self.assertTrue(calls)
        self.assertTrue(all(row[2] == 123 and row[3] == 234 for row in cams))
        self.assertEqual(warns, [])

    def test_plan_without_detector_uses_legacy_skin(self):
        from unittest.mock import patch

        with patch.object(camera, "scene_cuts", lambda *a, **k: []), \
             patch.object(camera, "face_box", side_effect=lambda *a, **k: (11.0, 22.0)) as fb:
            cams, _, _ = camera.plan(
                Path("v.mp4"), [(0.0, 1.0)], Path("sem-cameras"), 500, [],
                roi=(0.0, 0.0, 1.0, 1.0), source_w=1280, track_y=True, default_y=0,
            )
        self.assertTrue(fb.called)
        self.assertTrue(all(row[2:] == [11, 22] for row in cams))


class CameraReferenceDiagnostics(unittest.TestCase):
    def test_load_refs_buffer_vazio_explica_qual_referencia_falhou(self):
        with tempfile.TemporaryDirectory() as td:
            cam_dir = Path(td)
            (cam_dir / "cameras.json").write_text(json.dumps({"main": {"cx": 960, "ref": "bad.jpg"}}), encoding="utf-8")
            (cam_dir / "bad.jpg").write_bytes(b"not-a-frame")
            with patch.object(camera.subprocess, "run", return_value=SimpleNamespace(stdout=b"", stderr=b"")):
                with self.assertRaisesRegex(RuntimeError, "bad.jpg"):
                    camera.load_refs(cam_dir)


if __name__ == "__main__":
    unittest.main()
