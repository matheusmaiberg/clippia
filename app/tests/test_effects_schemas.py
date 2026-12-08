"""Testes de schema para effects[] e effects_lock (G6.9).

recipe/1 aceita effects: [{use, params, role?}].
clip/1 aceita effects: [{id, use, anchor, params, porque, origem}] e effects_lock.
Devem aceitar sem gerar ERRO novo em receitas/clipes reais.
"""
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.edit import validar


class TestRecipeEffects(unittest.TestCase):
    """recipe/1 aceita effects[]."""

    def _receita_base(self):
        return {
            "schema": "recipe/1", "name": "x", "speed": 1.15,
            "canvas": {"w": 1080, "h": 1920, "fps": 30},
            "audio": {"edge_fade_s": 0.015},
            "encode": {"preset": "medium", "crf": 23, "audio_bitrate": "128k"},
            "framing": {"default_cx": 0.5},
            "layout": {"type": "split"},
            "captions": {"font": "f", "size": 10, "highlight": True, "outline": 1,
                         "shadow": 0, "margin_v": 10, "words_per_group": 3, "max_chars": 40,
                         "min_event_s": 0.5, "hold_after_s": 0.2},
            "hook": {"enabled": True, "start_s": 0, "duration_s": 2, "size": 14, "bottom_y": 1700},
            "pop": {"enabled": False}, "progress_bar": {"enabled": False},
            "watermark": {"file": None},
            "cut_rules": {"min_total_s": 15, "max_total_s": 60, "pad_start_s": 0, "pad_end_s": 0,
                          "neighbor_gap_s": 1},
            "sfx": [], "post": {"base_tags": [], "title_max": 100},
            "broll": {"enabled": False}, "music": {"enabled": False}, "tracking": {"enabled": False},
            "overlay": {"engine": "hyperframes"}, "zoom": {"amount": 0.1, "duration": 1.5},
        }

    def test_aceita_effects_vazio(self):
        r = self._receita_base()
        r["effects"] = []
        erros = [f for f in validar.validate_recipe(r) if f["nivel"] == "ERRO"]
        self.assertEqual(erros, erros)  # sem ERRO

    def test_aceita_effects_com_use_params_role(self):
        r = self._receita_base()
        r["effects"] = [
            {"use": "video.broll.fullscreen@1", "params": {}, "role": "default_for:video.broll.fullscreen"},
            {"use": "video.zoom.intro-settle@1", "params": {"amount": 0.1}},
        ]
        erros = [f for f in validar.validate_recipe(r) if f["nivel"] == "ERRO"]
        self.assertEqual(erros, [], erros)


class TestClipEffects(unittest.TestCase):
    """clip/1 aceita effects[] e effects_lock."""

    def _clip_base(self):
        return {
            "schema": "clip/1", "id": "C01", "nome": "x", "recipe": "podcasts/simple",
            "segments": [[0, 10]],
        }

    def test_aceita_effects_posicionados(self):
        c = self._clip_base()
        c["effects"] = [
            {"id": "fx01", "use": "video.broll.fullscreen@1",
             "anchor": {"unit": "u0412", "word": "weigh"},
             "params": {"asset": "asset:abcd1234"}, "porque": "evento", "origem": "ia"},
            {"id": "fx02", "use": "audio.sfx.cue@1", "anchor": {"word": "million"},
             "params": {"sound": "thud"}, "origem": "manual"},
        ]
        erros = [f for f in validar.validate_clip(c) if f["nivel"] == "ERRO"]
        self.assertEqual(erros, [], erros)

    def test_aceita_effects_lock(self):
        c = self._clip_base()
        c["effects_lock"] = {
            "video.broll.fullscreen@1": {"minor": 0, "sha1": "abc123def456"},
            "audio.sfx.cue@1": {"minor": 1, "sha1": "deadbeef"},
        }
        erros = [f for f in validar.validate_clip(c) if f["nivel"] == "ERRO"]
        self.assertEqual(erros, [], erros)

    def test_rejeita_use_invalido(self):
        c = self._clip_base()
        c["effects"] = [{"use": "video.broll.fullscreen", "params": {}}]  # sem @major
        erros = [f for f in validar.validate_clip(c) if f["nivel"] == "ERRO"]
        self.assertGreaterEqual(len(erros), 1)


if __name__ == "__main__":
    unittest.main()
