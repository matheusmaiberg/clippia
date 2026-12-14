"""Testes de varredura de sons (G4.4): clippia scan-sounds --sounds --scan-clips --campaign C."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.cli import _recipe_sounds, _classificar_som, scan_sons_em_clipes


class TestRecipeSounds(unittest.TestCase):
    """Extracao de sons de uma receita (sfx[] e music)."""

    def test_extrai_sfx_e_music(self):
        recipe = {
            "sfx": [
                {"sound": "synth:thud", "at": 1.0},
                {"file": "{assets}/sons/riser/x.mp3"},
                "synth:pop",
            ],
            "music": {"sound": "asset:abcd1234", "start_s": 0},
        }
        sons = _recipe_sounds(recipe)
        self.assertIn("synth:thud", sons)
        self.assertIn("{assets}/sons/riser/x.mp3", sons)
        self.assertIn("synth:pop", sons)
        self.assertIn("asset:abcd1234", sons)

    def test_sem_som(self):
        self.assertEqual(_recipe_sounds({}), [])
        self.assertEqual(_recipe_sounds({"sfx": [], "music": {}}), [])


class TestClassificarSom(unittest.TestCase):
    """Classificacao de som (ok / desconhecido / pendente)."""

    def test_synth_conhecido(self):
        status, motivo = _classificar_som("synth:thud")
        self.assertEqual(status, "ok")
        self.assertIsNone(motivo)

    def test_synth_desconhecido(self):
        status, motivo = _classificar_som("synth:inexistente")
        self.assertEqual(status, "desconhecido")
        self.assertIn("sfx_bus.LIB", motivo)

    def test_asset_pendente(self):
        status, motivo = _classificar_som("asset:abcd1234")
        self.assertEqual(status, "pendente")

    def test_caminho_legado_ok(self):
        status, motivo = _classificar_som("{assets}/sons/riser/x.mp3")
        self.assertEqual(status, "ok")


class TestScanSonsEmClipes(unittest.TestCase):
    """Varredura de sons nos clipes de uma campanha (fixture tmp)."""

    def setUp(self):
        # .resolve(): caminho curto 8.3 no Windows do CI (RUNNER~1) x caminho longo
        # devolvido pelo scan.
        self.tmp = Path(tempfile.mkdtemp(prefix="scan_sons_")).resolve()
        self.campaign_root = self.tmp / "campanha"
        self.cortes = self.campaign_root / "cortes"
        self.cortes.mkdir(parents=True)

    def _gravar_recipe(self, clip_dir: Path, recipe: dict, versao: str = "a") -> Path:
        fontes = clip_dir / "_fontes" / versao
        fontes.mkdir(parents=True, exist_ok=True)
        rp = fontes / "recipe.json"
        rp.write_text(json.dumps(recipe, ensure_ascii=False), encoding="utf-8")
        return rp

    def test_desconhecido_por_clipe(self):
        # C01: tem sintetizado conhecido (thud) + desconhecido (boom)
        c01 = self.cortes / "C01"
        self._gravar_recipe(c01, {
            "sfx": [{"sound": "synth:thud", "at": 1.0},
                    {"sound": "synth:boom", "at": 2.0}]
        })
        # C02: sem sons desconhecidos (apenas conhecido + caminho legado)
        c02 = self.cortes / "C02"
        self._gravar_recipe(c02, {
            "sfx": [{"sound": "synth:pop", "at": 0.5},
                    {"file": "{assets}/sons/riser/x.mp3"}]
        })

        relatorio, total_desconhecidos, total_clipes, total_com_som = scan_sons_em_clipes(self.campaign_root)

        self.assertEqual(total_clipes, 2)
        self.assertEqual(total_desconhecidos, 1)
        self.assertEqual(total_com_som, 2)
        self.assertIn(str(c01), relatorio)
        self.assertNotIn(str(c02), relatorio)
        sons_c01 = relatorio[str(c01)]
        self.assertEqual(len(sons_c01), 1)
        self.assertEqual(sons_c01[0]["som"], "synth:boom")
        self.assertIn("sfx_bus.LIB", sons_c01[0]["motivo"])

    def test_sem_desconhecidos(self):
        c01 = self.cortes / "C01"
        self._gravar_recipe(c01, {"sfx": [{"sound": "synth:thud", "at": 1.0}]})
        relatorio, total_desconhecidos, *_ = scan_sons_em_clipes(self.campaign_root)
        self.assertEqual(total_desconhecidos, 0)
        self.assertEqual(relatorio, {})

    def test_sem_cortes(self):
        raiz_vazia = self.tmp / "sem_cortes"
        raiz_vazia.mkdir()
        relatorio, total_desconhecidos, total_clipes, *_ = scan_sons_em_clipes(raiz_vazia)
        self.assertEqual(total_clipes, 0)
        self.assertEqual(total_desconhecidos, 0)
        self.assertEqual(relatorio, {})


if __name__ == "__main__":
    unittest.main()
