"""F0 do PRD receitas-yaml-camadas: loader estrito dual-read (gate G0)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import yamlstrict as Y  # noqa: E402
from factories.edit import recipe as R  # noqa: E402


class LoaderEstrito(unittest.TestCase):
    def test_chave_duplicada_yaml_e_erro_nomeado(self):
        with self.assertRaises(Y.StrictYamlError) as cm:
            Y.loads("schema: recipe/1\nschema: recipe/1\n", source="recipe.yaml")
        msg = str(cm.exception)
        self.assertIn("recipe.yaml", msg)
        self.assertIn("$.schema", msg)

    def test_chave_duplicada_json_e_erro(self):
        with self.assertRaises(Y.StrictYamlError):
            Y.loads_json('{"schema": "clip/1", "schema": "clip/1"}', source="clip.json")

    def test_ancora_alias_e_merge_rejeitados(self):
        for txt in ("a: &x 1\nb: *x\n", "base: &b\n  x: 1\nfilho:\n  <<: *b\n"):
            with self.subTest(txt=txt):
                with self.assertRaises(Y.StrictYamlError):
                    Y.loads(txt, source="r.yaml")

    def test_texto_nao_string_poe_aspas(self):
        for txt, campo in (("title: on\n", "$.title"), ("hook: 1:20\n", "$.hook"),
                           ("cta_question: yes\n", "$.cta_question")):
            with self.subTest(txt=txt):
                with self.assertRaises(Y.StrictYamlError) as cm:
                    Y.loads(txt, source="clip.yaml")
                self.assertIn(campo, str(cm.exception))
                self.assertIn("aspas", str(cm.exception))

    def test_tags_nao_string_rejeita(self):
        with self.assertRaises(Y.StrictYamlError) as cm:
            Y.loads("tags:\n  - 123\n", source="clip.yaml")
        self.assertIn("$.tags[0]", str(cm.exception))

    def test_campos_sha1_de_post_nao_cai_na_regua_de_texto(self):
        # `base.campos_sha1` do post/1 é mapa {campo: hash12}: as chaves `hashtags`/`tags`/`hook`
        # colidem com TEXT_*_KEYS por desenho e carregam strings (hash), não listas de texto.
        txt = ("base:\n  campos_sha1:\n    hashtags: 1b5437b2a2ad\n    tags: abc123def456\n"
               "    hook: 0123456789ab\n    title: fedcba987654\n")
        dados = Y.loads(txt, source="post.yaml")
        self.assertEqual(dados["base"]["campos_sha1"]["hashtags"], "1b5437b2a2ad")
        # Controle: as mesmas chaves FORA de `campos_sha1` seguem na régua (nem `base` é isento).
        for ruim in ('hashtags: "abc"\n', 'base:\n  hashtags: "abc"\n', "hook: 0123456789ab\n"):
            with self.subTest(txt=ruim):
                with self.assertRaises(Y.StrictYamlError):
                    Y.loads(ruim, source="clip.yaml")

    def test_dump_canonico_estavel_e_sem_ancora(self):
        obj = {"b": [1, 2], "a": "x: y # z"}
        txt = Y.canonical_dumps(obj)
        self.assertEqual(Y.loads(txt), obj)
        self.assertEqual(txt, Y.canonical_dumps(obj))
        self.assertNotIn("\r", txt)
        self.assertTrue(txt.endswith("\n"))

    def test_sha_canonico_independe_da_ordem_digitada(self):
        a = Y.canonical_sha1({"x": 1, "y": [2, 3]})
        b = Y.canonical_sha1({"y": [2, 3], "x": 1})
        self.assertEqual(a, b)
        self.assertEqual(len(a), 40)


class ReceitaDualRead(unittest.TestCase):
    def _tmp_root(self, files: dict[str, str]) -> Path:
        import tempfile
        d = Path(tempfile.mkdtemp())
        for rel, content in files.items():
            p = d / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8", newline="\n")
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        return d

    def test_paridade_yaml_json_resolve_igual(self):
        import json
        base = R._read("podcasts/cheio") if (R.RECIPES_ROOT / "podcasts/cheio/recipe.yaml").exists() \
            else R._read("podcasts/cheio")
        root = self._tmp_root({
            "podcasts/cheio/recipe.yaml": Y.canonical_dumps(base),
            "podcasts/cheio/recipe.json": json.dumps(base),
        })
        yaml_root = self._tmp_root({"podcasts/cheio/recipe.yaml": Y.canonical_dumps(base)})
        json_root = self._tmp_root({"podcasts/cheio/recipe.json": json.dumps(base)})
        old = R.RECIPES_ROOT
        try:
            R.RECIPES_ROOT = yaml_root
            a = R.load("podcasts/cheio")
            R.RECIPES_ROOT = json_root
            b = R.load("podcasts/cheio")
        finally:
            R.RECIPES_ROOT = old
        self.assertEqual(a, b)

    def test_campo_desconhecido_e_obrigatorio_ausente_na_carga(self):
        import json
        base = dict(R._read("podcasts/cheio"))
        bad_unknown = dict(base, chave_inventada=1)
        bad_missing = {k: v for k, v in base.items() if k != "canvas"}
        for nome, dados in (("desconhecido", bad_unknown), ("obrigatorio", bad_missing)):
            with self.subTest(nome=nome):
                root = self._tmp_root({"podcasts/cheio/recipe.json": json.dumps(dados)})
                old = R.RECIPES_ROOT
                try:
                    R.RECIPES_ROOT = root
                    with self.assertRaises(SystemExit) as cm:
                        R.load("podcasts/cheio")
                finally:
                    R.RECIPES_ROOT = old
                self.assertIn("$", str(cm.exception))

    def test_tipo_errado_na_carga(self):
        import json
        base = dict(R._read("podcasts/cheio"))
        base["speed"] = "lento"
        root = self._tmp_root({"podcasts/cheio/recipe.json": json.dumps(base)})
        old = R.RECIPES_ROOT
        try:
            R.RECIPES_ROOT = root
            with self.assertRaises(SystemExit):
                R.load("podcasts/cheio")
        finally:
            R.RECIPES_ROOT = old

    def test_yaml_preferido_quando_existe(self):
        base = dict(R._read("podcasts/cheio"))
        base["version"] = 99
        root = self._tmp_root({
            "podcasts/cheio/recipe.yaml": Y.canonical_dumps(base),
            "podcasts/cheio/recipe.json": '{"schema": "recipe/1"}',
        })
        old = R.RECIPES_ROOT
        try:
            R.RECIPES_ROOT = root
            self.assertEqual(R.load("podcasts/cheio")["version"], 99)
        finally:
            R.RECIPES_ROOT = old


if __name__ == "__main__":
    unittest.main()
