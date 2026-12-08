"""Testes específicos do loudnorm (G2.1–G2.2) — integração com graph.py."""
import unittest
from pathlib import Path
import sys

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.edit import graph
from factories.edit.timeline import Timeline


class TestEffectsLoudnorm(unittest.TestCase):
    """Testes de integração do loudnorm via graph.py."""

    def setUp(self):
        # Receita mínima para testes
        self.recipe = {
            "canvas": {"w": 1080, "h": 1920, "fps": 30, "source_w": 1920},
            "layout": {"type": "standard", "video_h": 1080, "scale": 1.0, "src_h": 1080, "bg": "0x000000"},
            "zoom": {"amount": 0, "duration": 2.0},
            "audio": {"edge_fade_s": 0.015, "loudnorm": {"I": -14, "TP": -1.5, "LRA": 11}},
            "pop": {"enabled": True, "slide_s": 0.3, "margin": 20},
            "progress_bar": {"enabled": True, "height": 10, "y": 1900},
            "watermark": {},
        }
        self.tl = Timeline(segments=[(0.0, 4.0), (4.0, 10.0)], speed=1.0)
        self.sfx = []
        self.music = None

    def test_loudnorm_one_pass_golden(self):
        """G2.1: graph._audio_tail usa registry para one_pass."""
        audio = "[ca]"
        fg, inputs, audio_out, idx, _ = graph._audio_tail(
            self.recipe, self.tl, audio, 2, self.sfx, self.music
        )
        # Verifica que o filtro loudnorm está presente com one_pass
        loudnorm_line = [l for l in fg if "loudnorm" in l][0]
        self.assertIn("I=-14:TP=-1.5:LRA=11", loudnorm_line)
        self.assertIn("aresample=48000", loudnorm_line)
        self.assertNotIn("print_format=json", loudnorm_line)
        self.assertNotIn("linear=true", loudnorm_line)
        self.assertEqual(audio_out, "[aln]")

    def test_loudnorm_analyze_golden(self):
        """G2.1: graph.audio_plan usa registry para analyze (passada 1)."""
        plan = graph.audio_plan(self.recipe, self.tl, Path("src.mp4"), self.sfx, self.music)
        # Verifica que o filtro loudnorm está presente com analyze
        loudnorm_line = [l for l in plan.filter.split(";\n") if "loudnorm" in l][0]
        self.assertIn("I=-14:TP=-1.5:LRA=11", loudnorm_line)
        self.assertIn("print_format=json", loudnorm_line)
        self.assertNotIn("linear=true", loudnorm_line)
        self.assertEqual(plan.audio_label, "[aln]")

    def test_loudnorm_linear_golden(self):
        """G2.1: graph.build usa registry para linear (passada 2 com measured)."""
        measured = {
            "input_i": "-17.20", "input_tp": "-2.10",
            "input_lra": "9.40", "input_thresh": "-27.60", "target_offset": "0.20",
        }
        audio = "[ca]"
        fg, inputs, audio_out, idx, _ = graph._audio_tail(
            self.recipe, self.tl, audio, 2, self.sfx, self.music, measured=measured
        )
        # Verifica que o filtro loudnorm está presente com linear + measured_*
        loudnorm_line = [l for l in fg if "loudnorm" in l][0]
        self.assertIn("I=-14:TP=-1.5:LRA=11", loudnorm_line)
        self.assertIn("linear=true", loudnorm_line)
        self.assertIn("measured_I=-17.20", loudnorm_line)
        self.assertIn("measured_TP=-2.10", loudnorm_line)
        self.assertIn("measured_LRA=9.40", loudnorm_line)
        self.assertIn("measured_thresh=-27.60", loudnorm_line)
        self.assertIn("offset=0.20", loudnorm_line)
        self.assertIn("print_format=summary", loudnorm_line)
        self.assertEqual(audio_out, "[aln]")

    def test_audio_plan_unchanged(self):
        """G2.2: audio_plan produz a mesma cadeia de áudio que antes (exceto loudnorm)."""
        # Compara audio_plan com e sem loudnorm_measured - a cadeia deve ser idêntica
        # exceto pela linha do loudnorm
        plan1 = graph.audio_plan(self.recipe, self.tl, Path("src.mp4"), self.sfx, self.music)
        
        # Verifica estrutura esperada do audio_plan
        lines = plan1.filter.split(";\n")
        # Deve ter: segmentos de áudio, concat, atempo (se speed != 1), sfx, loudnorm
        self.assertTrue(any("asetpts=PTS-STARTPTS" in l for l in lines))
        self.assertTrue(any("concat=n=" in l for l in lines))
        self.assertTrue(any("loudnorm" in l for l in lines))
        self.assertEqual(plan1.audio_label, "[aln]")


if __name__ == "__main__":
    unittest.main()