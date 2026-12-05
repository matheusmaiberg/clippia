"""Fase 1 do plano editor+factory: stylepack como fonte da verdade da paleta e variáveis do HyperFrames.
Sem render, sem rede, sem tocar na campanha."""
import json
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.motion import elements as E  # noqa: E402
from factories.motion import interludes as MI  # noqa: E402
from factories.motion import styles as S  # noqa: E402


class TestStylepack(unittest.TestCase):
    def test_paleta_vem_do_json(self):
        pal = S.palette()
        raw = json.loads((APP / "factories/motion/styles/papel-meio-tom/style.json").read_text(encoding="utf-8"))["paleta"]
        self.assertEqual(pal, {c: raw[c] for c in S.CORES})
        self.assertEqual((E.INK, E.PAPER, E.YEL, E.KRAFT, E.WHITE),
                         (pal["tinta"], pal["papel"], pal["acento"], pal["kraft"], pal["branco"]))

    def test_root_css_e_declaracoes(self):
        self.assertIn("--cor-acento:#FFE600", S.root_css())
        dec = json.loads(S.declarations())
        self.assertEqual([d["id"] for d in dec], [f"cor-{c}" for c in S.CORES])
        self.assertTrue(all(d["type"] == "color" for d in dec))
        self.assertEqual(dec[2]["default"], "#FFE600")

    def test_variaveis_com_fallback(self):
        self.assertEqual(E.V_YEL, "var(--cor-acento,#FFE600)")
        self.assertIn("var(--cor-papel,", E.PAPER_CSS)


class TestHTML(unittest.TestCase):
    def test_tipo_v2_declara_variaveis_e_usa_var(self):
        win = {"id": "i1", "type": "stat-counter@1", "t0": 0.5, "dur": 2.0,
               "params": {"from": 12, "to": 31, "label": "KNOCKOUTS", "unit": "KOs", "stamp": "RECORD"}}
        html, _ = MI.build_html([win], 3.0)
        self.assertIn("data-composition-variables=", html)
        self.assertIn("var(--cor-acento", html)
        self.assertIn("var(--cor-tinta", html)
        self.assertIn("var(--cor-kraft", html)

    def test_tipo_antigo_nao_muda(self):
        win = {"id": "i1", "type": "title-slam@1", "t0": 0.5, "dur": 2.0,
               "params": {"name": "A B", "sub": "SUB", "stamp": "STAMP"}}
        html, _ = MI.build_html([win], 3.0)
        self.assertNotIn("data-composition-variables=", html)
        self.assertNotIn("--cor-", html)


if __name__ == "__main__":
    unittest.main()
