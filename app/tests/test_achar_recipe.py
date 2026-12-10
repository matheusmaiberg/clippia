import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factories.edit.helpers import achar_recipe  # noqa: E402


class AcharRecipe(unittest.TestCase):
    def test_layout_novo_com_versao_dobrada_e_legado(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d)
            (f / "a").mkdir()
            novo = f / "a" / "simple-plus-a.recipe.json"
            novo.write_text("{}")
            self.assertEqual(achar_recipe(f, "simple-plus-a-a"), novo)
            leg = f / "split-b.recipe.json"
            leg.write_text("{}")
            self.assertEqual(achar_recipe(f, "split-b"), leg)
            self.assertFalse(achar_recipe(f, "nada-c").exists())


if __name__ == "__main__":
    unittest.main()
