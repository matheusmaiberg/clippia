"""Exceção de TTS por campanha: apenas pré-roll declarado, nunca acima de 5 s."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.paths import Campaign  # noqa: E402
from core.policy import FilePolicy, preroll_tts_limit  # noqa: E402
from factories.edit import preflight  # noqa: E402


ALLOW = "- ✅ **TTS de pré-roll permitido** apenas no início do clipe (0s) e com duração máxima de 5s"


class PrerollPolicyTests(unittest.TestCase):
    def test_parser_exige_regra_explicita_e_aplica_teto_absoluto(self):
        self.assertEqual(preroll_tts_limit(ALLOW), 5.0)
        self.assertEqual(preroll_tts_limit(ALLOW.replace("5s", "10s")), 5.0)
        self.assertEqual(preroll_tts_limit(ALLOW.replace("5s", "3,5s")), 3.5)
        self.assertEqual(preroll_tts_limit("Nenhuma voz gerada por IA"), 0.0)
        self.assertEqual(preroll_tts_limit("TTS de pré-roll permitido"), 0.0)

    def test_file_policy_expoe_limite_das_regras(self):
        with tempfile.TemporaryDirectory() as td:
            c = Campaign(Path(td))
            rules = c.documento("REGRAS.md")
            rules.parent.mkdir(parents=True, exist_ok=True)
            rules.write_text(ALLOW, encoding="utf-8")
            self.assertEqual(FilePolicy().load(c).preroll_tts_max_s, 5.0)

    def test_preflight_permite_so_pre_roll_dentro_do_limite(self):
        with tempfile.TemporaryDirectory() as td:
            video = Path(td) / "pre.mp4"
            voice = Path(td) / "voice.mp3"
            video.write_bytes(b"v")
            voice.write_bytes(b"a")

            def findings(dur, voice_ia=True):
                spec = {"preroll": {"video": str(video), "dur_s": dur, "voice": str(voice), "voice_ia": voice_ia}}
                return preflight.preroll_findings(spec, lambda _n: video, lambda _p: 10.0, tts_max_s=5.0)

            self.assertNotIn("preroll_voz_ia", {f["codigo"] for f in findings(3.0)})
            self.assertNotIn("preroll_voz_ia", {f["codigo"] for f in findings(5.0)})
            over = [f for f in findings(5.1) if f["codigo"] == "preroll_voz_ia"]
            self.assertEqual([f["nivel"] for f in over], ["ERRO"])
            self.assertNotIn("preroll_voz_ia", {f["codigo"] for f in findings(3.0, voice_ia=False)})
            denied = preflight.preroll_findings(
                {"preroll": {"video": str(video), "dur_s": 3.0, "voice": str(voice), "voice_ia": True}},
                lambda _n: video, lambda _p: 10.0,
            )
            self.assertIn("preroll_voz_ia", {f["codigo"] for f in denied if f["nivel"] == "ERRO"})


if __name__ == "__main__":
    unittest.main()
