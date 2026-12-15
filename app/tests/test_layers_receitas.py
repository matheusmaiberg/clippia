"""F1 do PRD receitas-yaml-camadas: receitas em YAML com `layers:` declaradas (gate G1)."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import recipe as R  # noqa: E402

ORDEM = ["layout", "broll", "grade", "overlays", "texto", "marca", "audio", "encode"]


def _nomes():
    return R.recipe_names()


class LayersDeclaradas(unittest.TestCase):
    def test_toda_receita_e_yaml_sem_json(self):
        nomes = _nomes()
        self.assertGreaterEqual(len(nomes), 16)   # 15 trackeadas + podcasts/janela-elegante
        for n in nomes:
            with self.subTest(receita=n):
                self.assertTrue((R.RECIPES_ROOT / n / "recipe.yaml").is_file(), n)
                self.assertFalse((R.RECIPES_ROOT / n / "recipe.json").exists(), n)

    def test_toda_receita_resolvida_declara_layers_validas(self):
        for n in _nomes():
            with self.subTest(receita=n):
                r = R.load(n)
                self.assertIn("layers", r, n)
                ids = [c["id"] for c in r["layers"]]
                self.assertEqual(ids, sorted(ids, key=ORDEM.index), n)
                self.assertEqual(len(ids), len(set(ids)), n)
                self.assertIn("layout", ids)
                self.assertIn("texto", ids)
                # camada declara o mesmo que os blocos (sem segunda fonte de verdade)
                self.assertEqual(r["layers"], R.derive_layers(r), n)

    def test_grade_acima_de_broll_quando_ambas(self):
        r = R.load("podcasts/janela-escura")
        ids = [c["id"] for c in r["layers"]]
        self.assertLess(ids.index("broll"), ids.index("grade"))

    def test_receita_sem_layers_continua_carregando(self):
        base = R.load("podcasts/cheio")
        base.pop("layers", None)
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(d, ignore_errors=True))
        p = d / "podcasts" / "cheio"
        p.mkdir(parents=True)
        (p / "recipe.json").write_text(json.dumps(base), encoding="utf-8")
        old = R.RECIPES_ROOT
        try:
            R.RECIPES_ROOT = d
            self.assertNotIn("layers", R.load("podcasts/cheio"))
        finally:
            R.RECIPES_ROOT = old

    def _tmp_cheio(self, mut) -> Path:
        base = R.load("podcasts/cheio")
        mut(base)
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(d, ignore_errors=True))
        p = d / "podcasts" / "cheio"
        p.mkdir(parents=True)
        (p / "recipe.json").write_text(json.dumps(base), encoding="utf-8")
        return d

    def test_camada_duplicada_fora_de_ordem_e_divergente_sao_erro(self):
        casos = {
            "duplicada": lambda r: r["layers"].append(dict(r["layers"][0])),
            "fora_de_ordem": lambda r: r.__setitem__("layers", [r["layers"][1], r["layers"][0]] + r["layers"][2:]),
            "divergente_sem_bloco": lambda r: r["layers"].insert(1, {"id": "broll", "params": {"enabled": True}}),
            "divergente_params": lambda r: [c["params"].__setitem__("type", "dividido") for c in r["layers"] if c["id"] == "layout"],
        }
        for nome, mut in casos.items():
            with self.subTest(caso=nome):
                d = self._tmp_cheio(mut)
                old = R.RECIPES_ROOT
                try:
                    R.RECIPES_ROOT = d
                    with self.assertRaises(SystemExit) as cm:
                        R.load("podcasts/cheio")
                    self.assertIn("layers", str(cm.exception))
                finally:
                    R.RECIPES_ROOT = old


if __name__ == "__main__":
    unittest.main()
