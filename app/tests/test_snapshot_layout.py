"""Snapshot sem bypass: paridade de layouts em core.cliplayout.

Ordem antiga de `achar_recipe` (congelada aqui como expectativa):
[<rn>.recipe.json flat, recipe.yaml flat, <v>/recipe.yaml, <v>/<rn>.recipe.json,
 <v>/<base>.recipe.json (versão dobrada)] — primeiro existente vence.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import yamlstrict as YS  # noqa: E402
from core.cliplayout import recipe_snapshot_files, recipe_snapshot_path, spec_recipe_pairs, version_dirs  # noqa: E402
from factories.edit.helpers import achar_recipe  # noqa: E402


class RecipeSnapshotPathParidade(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fontes = Path(self._tmp.name) / "_fontes"
        self.fontes.mkdir(parents=True)

    def _tocar(self, rel):
        p = self.fontes / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("{}", encoding="utf-8")
        return p

    def test_ordem_antiga_preservada(self):
        # legado flat vence yaml flat; yaml da versão vence legado da versão
        flat_leg = self._tocar("split-b.recipe.json")
        self._tocar("recipe.yaml")
        self.assertEqual(recipe_snapshot_path(self.fontes, "split-b"), flat_leg)
        self.assertEqual(achar_recipe(self.fontes, "split-b"), flat_leg)

        v_yaml = self._tocar("b/recipe.yaml")
        self._tocar("b/split-b.recipe.json")
        self.assertEqual(recipe_snapshot_path(self.fontes, "split-b"), flat_leg)  # flat legado ainda primeiro

    def test_versao_dobrada_e_sem_match(self):
        dobrada = self._tocar("a/simple-plus-a.recipe.json")
        self.assertEqual(recipe_snapshot_path(self.fontes, "simple-plus-a-a"), dobrada)
        self.assertFalse(recipe_snapshot_path(self.fontes, "nada-c").exists())

    def test_sem_rn_comportamento_atual(self):
        y = self._tocar("recipe.yaml")
        self._tocar("x.recipe.json")
        self.assertEqual(recipe_snapshot_path(self.fontes), y)


class LayoutsParidade(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.clip = Path(self._tmp.name) / "C01"
        self.fontes = self.clip / "_fontes"
        self.fontes.mkdir(parents=True)

    def test_novo_legado_misto(self):
        (self.fontes / "a").mkdir()
        YS.write_canonical(self.fontes / "a" / "clip.yaml", {"schema": "clip/1"})
        YS.write_canonical(self.fontes / "a" / "recipe.yaml", {"schema": "recipe/1"})
        (self.fontes / "cheio.clip.json").write_text("{}", encoding="utf-8")
        (self.fontes / "cheio.recipe.json").write_text("{}", encoding="utf-8")

        vdirs = version_dirs(self.clip)
        self.assertEqual([p.name for p in vdirs], ["a", "_fontes"])

        pairs = {(str(s), str(r), rn) for s, r, rn in spec_recipe_pairs(self.clip)}
        self.assertIn((str(self.fontes / "a" / "clip.yaml"), str(self.fontes / "a" / "recipe.yaml"), ""), pairs)
        self.assertIn((str(self.fontes / "cheio.clip.json"), str(self.fontes / "cheio.recipe.json"), "cheio"), pairs)

        files = {p.name for p in recipe_snapshot_files(self.clip)}
        self.assertEqual(files, {"recipe.yaml", "cheio.recipe.json"})


class EffectsVeRecipeYamlIntencional(unittest.TestCase):
    """MUDANÇA INTENCIONAL: scan_sons enxerga recipe.yaml (antes: zero sons silencioso)."""

    def test_recipe_yaml_aparece_na_varredura(self):
        from factories.effects.cli import scan_sons_em_clipes
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()  # 8.3 curto no CI Windows x caminho longo do scan
            vdir = root / "cortes" / "C01" / "_fontes" / "a"
            vdir.mkdir(parents=True)
            YS.write_canonical(vdir / "recipe.yaml", {"sfx": [{"sound": "synth:boom-inexistente"}]})
            relatorio, desconhecidos, total_clipes, total_com_som = scan_sons_em_clipes(root)
            self.assertEqual(total_clipes, 1)
            self.assertEqual(total_com_som, 1)
            self.assertEqual(desconhecidos, 1)
            self.assertIn("synth:boom-inexistente", relatorio[str(root / "cortes" / "C01")][0]["som"])


if __name__ == "__main__":
    unittest.main()
