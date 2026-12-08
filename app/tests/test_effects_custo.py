"""Pós-revisão #8 — explain-order: custo (cost) no Effect, filhos de macros e overlays simultâneos (G7.7)."""
import json
import sys
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.registry import Registry
from factories.effects.core import custo

BROLL = "video.broll.fullscreen@1"


class TestCustoNoEffect(unittest.TestCase):
    def test_registry_guarda_cost(self):
        reg = Registry.discover()
        eff = reg.get(BROLL)
        self.assertEqual(eff.cost["extra_overlays"], 1)
        self.assertEqual(eff.to_dict()["cost"]["extra_overlays"], 1)
        self.assertEqual(reg.get("video.zoom.punch-in@1").cost["extra_overlays"], 0)


class TestPilha(unittest.TestCase):
    def setUp(self):
        self.reg = Registry.discover()

    def test_quatro_overlays_simultaneos_avisam(self):
        efeitos = [{"use": BROLL} for _ in range(4)]
        r = custo.pilha(efeitos, self.reg)
        self.assertEqual(r["total_overlays"], 4)
        self.assertEqual(r["pico_overlays"], 4)
        self.assertTrue(r["aviso"])

    def test_tres_overlays_nao_avisam(self):
        r = custo.pilha([{"use": BROLL} for _ in range(3)], self.reg)
        self.assertFalse(r["aviso"])

    def test_overlays_em_janelas_disjuntas_nao_sao_simultaneos(self):
        efeitos = [{"use": BROLL, "t0": 10.0 * i, "t1": 10.0 * i + 2} for i in range(4)]
        r = custo.pilha(efeitos, self.reg)
        self.assertEqual(r["total_overlays"], 4)
        self.assertEqual(r["pico_overlays"], 1)
        self.assertFalse(r["aviso"])

    def test_filhos_de_macro_entram_sem_dupla_contagem(self):
        r = custo.pilha([{"use": "macro.broll.smooth@1", "params": {"asset": "asset:000000000001"}}], self.reg)
        usos = [l["use"] for l in r["linhas"]]
        self.assertIn("video.broll.fullscreen@1", usos)
        self.assertIn("audio.sfx.cue@1", usos)
        self.assertEqual(r["total_overlays"], 1)            # o macro declara 1 e o filho broll declara 1: conta uma vez

    def test_quatro_macros_de_broll_avisam(self):
        efeitos = [{"use": "macro.broll.smooth@1", "params": {"asset": "asset:000000000001"}} for _ in range(4)]
        self.assertTrue(custo.pilha(efeitos, self.reg)["aviso"])

    def test_efeito_inexistente_vira_linha_ausente(self):
        r = custo.pilha([{"use": "nao.existe@1"}], self.reg)
        self.assertEqual(r["linhas"][0]["ausente"], True)


class TestCli(unittest.TestCase):
    def test_explain_order_recipe_arquivo_dispara_aviso(self):
        from factories.effects import cli
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "recipe.json"
            p.write_text(json.dumps({"effects": [{"use": BROLL} for _ in range(4)]}), encoding="utf-8")
            buf = StringIO()
            with redirect_stdout(buf):
                res = cli.cmd_explain_order(Namespace(recipe=str(p)))
        self.assertEqual(res["total_overlays"], 4)
        self.assertTrue(res["aviso"])
        self.assertIn("AVISO", buf.getvalue())
        self.assertIn("extra_overlays=1", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
