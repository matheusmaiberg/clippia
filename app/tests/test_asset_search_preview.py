"""Preview clip.cafe: folha barata -> veredito de visao -> janela ou blocked+denylist."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.assets.search import preview as sprev  # noqa: E402
from factories.assets.search.candidates import Candidate  # noqa: E402

CAND = Candidate(provider="clipcafe", id="111", slug="man-walking-rain",
                 media_url="https://clip.cafe/videos/man-walking-rain.mp4",
                 duration_s=40, source_title="Some Movie", title="Man walking")


def fake_runner_ok(cmd, capture_output=True, text=True, timeout=120):
    class R:
        returncode = 0
        stderr = ""
    out = Path(cmd[-1])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(b"\xff\xd8fake-jpeg")
    return R()


def fake_verdict(**kw):
    base = {"concept_visible": True, "text_in_image": [], "logo_visible": False,
            "sensitive": "", "best_window": [8.0, 12.5]}
    base.update(kw)
    return base


class TestPreview(unittest.TestCase):
    def test_aprovado_devolve_janela(self):
        with tempfile.TemporaryDirectory() as td:
            br = Path(td)
            v = sprev.preview_candidate(CAND, "man walking away in the rain", br_root=br,
                                        runner=fake_runner_ok,
                                        describer=lambda sheet, conceito: (fake_verdict(), None))
            self.assertFalse(v.blocked)
            self.assertEqual(v.best_window, (8.0, 12.5))
            self.assertTrue((br / "research-previews" / "clipcafe-111" / "cheat.jpg").is_file())

    def test_texto_visivel_bloqueia_e_exclui(self):
        with tempfile.TemporaryDirectory() as td:
            br = Path(td)
            v = sprev.preview_candidate(CAND, "man walking away in the rain", br_root=br,
                                        runner=fake_runner_ok,
                                        describer=lambda sheet, conceito: (fake_verdict(text_in_image=["SUBTITLE"]), None))
            self.assertTrue(v.blocked)
            idx = (br / "research-previews" / "index.jsonl").read_text(encoding="utf-8")
            e = json.loads(idx.strip().splitlines()[-1])
            self.assertEqual(e["veredito"], "excluido")
            self.assertEqual(e["video_id"], "clipcafe:111")
            self.assertFalse((br / "research-previews" / "clipcafe-111").exists())

    def test_janela_clampada_nas_bordas(self):
        w = sprev._clamp_window((-5.0, 999.0), 40)
        self.assertEqual(w, (34.0, 40.0))   # estourou a borda -> ancora no fim (6 s)
        w2 = sprev._clamp_window((38.0, 41.0), 40)
        self.assertTrue(w2[0] >= 0 and w2[1] <= 40)


if __name__ == "__main__":
    unittest.main()
