"""3 raízes de podcast (simple, interlude, split) + variantes de 1 nível; nomes antigos continuam valendo."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import naming  # noqa: E402
from factories.edit import recipe as R  # noqa: E402


class Familias(unittest.TestCase):
    def test_todo_apelido_aponta_para_uma_receita_que_existe(self):
        for old, new in naming.RECIPE_ALIASES.items():
            with self.subTest(old=old):
                self.assertTrue(R.recipe_file(new).exists())
                self.assertEqual(R.load(old)["name"], new)
                self.assertEqual(R.load(new)["name"], new)

    def test_nome_antigo_e_novo_resolvem_igual(self):
        for old, new in naming.RECIPE_ALIASES.items():
            self.assertEqual(R.load(old), R.load(new))

    def test_raizes_sao_completas_e_variantes_estendem_a_raiz(self):
        raizes = {"podcasts/cheio", "podcasts/interludio", "podcasts/dividido", "podcasts/janela-escura", "podcasts/janela-elegante", "podcasts/luxury"}
        for d in sorted(set(R.RECIPES_ROOT.joinpath("podcasts").rglob("recipe.yaml")) | set(R.RECIPES_ROOT.joinpath("podcasts").rglob("recipe.json"))):
            nome = d.parent.relative_to(R.RECIPES_ROOT).as_posix()
            bruto = R._read(nome)
            if nome in raizes:
                self.assertNotIn("extends", bruto, nome)
            else:
                self.assertEqual(bruto["extends"], nome.rsplit("/", 1)[0], nome)
                self.assertIn(bruto["extends"], raizes)

    def test_remove_tira_chave_da_mae(self):
        self.assertIn("interludes", R.load("podcasts/interludio"))
        self.assertNotIn("interludes", R.load("podcasts/interludio/simples"))
        self.assertNotIn("auto_photos", R.load("podcasts/dividido/video")["layout"])

    def test_variante_de_variante_e_erro(self):
        import json, tempfile, shutil
        d = R.RECIPES_ROOT / "podcasts" / "cheio" / "titulo" / "x"
        try:
            d.mkdir()
            (d / "recipe.json").write_text(json.dumps({"schema": "recipe/1", "extends": "podcasts/cheio/titulo"}), encoding="utf-8")
            with self.assertRaises(SystemExit):
                R.load("podcasts/cheio/titulo/x")
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_extends_so_na_raiz_direta(self):
        import json, shutil
        d = R.RECIPES_ROOT / "podcasts" / "dividido" / "x"
        try:
            d.mkdir()
            (d / "recipe.json").write_text(json.dumps({"schema": "recipe/1", "extends": "podcasts/cheio"}), encoding="utf-8")
            with self.assertRaises(SystemExit):
                R.load("podcasts/dividido/x")
        finally:
            shutil.rmtree(d, ignore_errors=True)


class NomesDeSaida(unittest.TestCase):
    def test_mp4_mantem_o_nome_de_hoje(self):
        casos = {"podcasts/simple-title": "cheio-titulo", "podcasts/cheio/titulo": "cheio-titulo", "podcasts/simple-plus": "cheio-limpa",
                 "podcasts/split-cards": "dividido-cartoes", "podcasts/split-video": "dividido-video", "podcasts/cheio": "cheio", "podcasts/dividido": "dividido",
                 "podcasts/standard-interludes": "interludio", "podcasts/interludio": "interludio", "gaming/split-uefn": "gameplay"}
        for rec, stem in casos.items():
            self.assertEqual(naming.output_stem(rec), stem, rec)

    def test_versoes(self):
        self.assertEqual(naming.output_stem("podcasts/simple-title", "a"), "cheio-titulo-a")
        self.assertEqual(naming.output_stem("podcasts/standard-interludes", "v1"), "interludio-v1")
        self.assertEqual(naming.output_stem("podcasts/dividido", "3"), "dividido-v3")

    def test_standard_nao_colide_mais_com_simple(self):
        self.assertNotEqual(naming.output_stem("podcasts/standard", "v1"), naming.output_stem("podcasts/cheio", "v1"))


if __name__ == "__main__":
    unittest.main()
