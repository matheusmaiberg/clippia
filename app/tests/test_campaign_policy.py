"""Caracterização dos defaults atuais de campanha, antes de trocá-los por policy.

Estes testes documentam o comportamento que queremos MUDAR; cada mudança posterior
atualiza o teste correspondente no mesmo commit. Nenhum teste depende de rede, ffmpeg,
Whisper, OpenRouter ou de campanha local específica.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.edit import post  # noqa: E402


RECIPE = {"speed": 1.0, "post": {"base_tags": ["DoubleCoverage"], "title_max": 100}}
SPEC = {"id": "C01", "nome": "teste", "title": "Test title", "hook": [], "tags": ["fortnite"], "segments": [(0.0, 10.0)]}


class Characterization(unittest.TestCase):
    def test_hashtags_herdam_base_tags_da_receita(self):
        # HOJE: vaza DoubleCoverage de outra campanha. DEPOIS: vem da policy da campanha.
        self.assertEqual(post.hashtags(SPEC, RECIPE), "#DoubleCoverage #fortnite")

    def test_checklist_tem_regras_do_double_coverage(self):
        md = post.make_md(SPEC, RECIPE, "split", 10.0, [(0.0, 10.0)])
        self.assertIn("`#DoubleCoverage` na legenda", md)
        self.assertIn("Marca d'água do podcast visível", md)


if __name__ == "__main__":
    unittest.main()
