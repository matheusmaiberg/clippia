import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import jsonschema_lite as JL  # noqa: E402
from factories.edit import recipe as R, validar as V  # noqa: E402

OBSOLETOS = {"$.steps", "$.framing.anchor_y_src"}


def _clip() -> dict:
    return {"schema": "clip/1", "recipe": "podcasts/simple-plus", "segments": [[10.0, 14.0], [20.0, 26.0]], "cameras": [[10.0, 14.0, 900.0]],
            "hook": ["A", "B"], "broll": [{"file": "b.mp4", "start": 2.0, "end": 4.0, "src_start": 5.0}]}


def _por_caminho(findings):
    return {(f["caminho"], f["codigo"]) for f in findings}


class Receitas(unittest.TestCase):
    def test_as_receitas_validam_sem_erro_e_so_com_os_obsoletos_conhecidos(self):
        nomes = sorted(p.parent.relative_to(R.RECIPES_ROOT).as_posix() for p in R.RECIPES_ROOT.rglob("recipe.json"))
        self.assertGreaterEqual(len(nomes), 12)
        for n in nomes:
            with self.subTest(receita=n):
                fs = V.validate_recipe(R.load(n))
                self.assertEqual([f for f in fs if f["nivel"] == "ERRO"], [])
                self.assertTrue({f["caminho"] for f in fs} <= OBSOLETOS, fs)

    def test_clip_valido_nao_tem_achado(self):
        self.assertEqual(V.validate_clip(_clip()), [])


class ErrosPlantados(unittest.TestCase):
    def _un(self, mut):
        s = _clip()
        mut(s)
        return _por_caminho(V.validate_clip(s))

    def test_campo_desconhecido_com_sugestao(self):
        fs = V.validate_clip({**_clip(), "brol": []})
        f = [x for x in fs if x["caminho"] == "$.brol"][0]
        self.assertEqual((f["codigo"], f["nivel"]), ("schema_campo_desconhecido", "AVISO"))
        self.assertIn("broll", f["msg"])

    def test_override_com_chave_errada(self):
        s = {**_clip(), "overrides": {"tracking": {"enable": True}}}
        self.assertIn(("$.overrides.tracking.enable", "schema_campo_desconhecido"), _por_caminho(V.validate_clip(s)))

    def test_tipo_errado(self):
        self.assertIn(("$.broll[0].end", "schema_tipo"), self._un(lambda s: s["broll"][0].update(end="4")))

    def test_obrigatorio_ausente(self):
        self.assertIn(("$.segments", "schema_obrigatorio"), self._un(lambda s: s.pop("segments")))

    def test_etiqueta_errada(self):
        self.assertIn(("$.schema", "schema_etiqueta"), self._un(lambda s: s.update(schema="clip/2")))

    def test_valor_fora_do_enum_na_receita(self):
        r = R.load("podcasts/simple-plus")
        r["layout"]["type"] = "splitt"
        self.assertIn(("$.layout.type", "schema_valor"), _por_caminho(V.validate_recipe(r)))

    def test_camera_com_dois_numeros(self):
        self.assertIn(("$.cameras[0]", "schema_valor"), self._un(lambda s: s.update(cameras=[[1.0, 2.0]])))

    def test_campo_obsoleto_e_aviso(self):
        r = R.load("podcasts/simple-plus")
        r["steps"] = []
        f = [x for x in V.validate_recipe(r) if x["caminho"] == "$.steps"][0]
        self.assertEqual((f["codigo"], f["nivel"]), ("campo_obsoleto", "AVISO"))

    def test_cor_de_legenda_invalida(self):
        r = R.load("podcasts/simple-plus")
        r["captions"]["color_cycle"] = ["FFFFFF", "verde"]
        self.assertIn(("$.captions.color_cycle[1]", "schema_valor"), _por_caminho(V.validate_recipe(r)))


class Validador(unittest.TestCase):
    def test_bool_nao_e_numero(self):
        fs = JL.validate(True, {"type": "number"})
        self.assertEqual(fs[0]["codigo"], "schema_tipo")

    def test_concorda_com_jsonschema_se_instalado(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema não instalado")
        sch = V._schema("clip-1")
        for mut in (lambda s: s.pop("segments"), lambda s: s.update(schema="clip/2"), lambda s: s["broll"][0].update(end="4")):
            s = _clip()
            mut(s)
            erros_mine = {f["caminho"] for f in V.validate_clip(s) if f["nivel"] == "ERRO"}
            erros_ref = {"$" + "".join(f"[{p}]" if isinstance(p, int) else f".{p}" for p in e.absolute_path)
                         for e in jsonschema.Draft202012Validator(sch).iter_errors(s)
                         if e.validator != "additionalProperties"}
            self.assertTrue(bool(erros_mine) == bool(erros_ref))


class ComprimentoDeTexto(unittest.TestCase):
    """minLength/maxLength (post-json F1, G1.1): conta code points, como `len()` do Python."""
    SCH = {"type": "string", "minLength": 2, "maxLength": 100}

    def test_101_reprova_e_100_passa(self):
        self.assertEqual(JL.validate("a" * 100, self.SCH), [])
        fs = JL.validate("a" * 101, self.SCH)
        self.assertEqual([(f["nivel"], f["codigo"]) for f in fs], [("ERRO", "schema_valor")])

    def test_minimo(self):
        self.assertEqual(JL.validate("ab", self.SCH), [])
        fs = JL.validate("a", self.SCH)
        self.assertEqual([(f["nivel"], f["codigo"]) for f in fs], [("ERRO", "schema_valor")])

    def test_so_vale_para_string(self):
        self.assertEqual(JL.validate(12345, {"maxLength": 2}), [])
        self.assertEqual(JL.validate(["a", "b", "c"], {"maxLength": 2}), [])

    def test_emoji_conta_um_code_point(self):
        self.assertEqual(JL.validate("\U0001F94A" * 3, {"type": "string", "maxLength": 3}), [])


class PadraoComoEcma(unittest.TestCase):
    r"""`$` do schema só casa no fim do texto (ECMA); o `$` do Python também casa antes de um \n final e deixaria 'ab\n' passar."""

    def test_lf_final_nao_passa_em_padrao_ancorado(self):
        sch = {"type": "string", "pattern": "^[a-z]+$"}
        self.assertEqual(JL.validate("ab", sch), [])
        self.assertEqual([f["codigo"] for f in JL.validate("ab\n", sch)], ["schema_valor"])

    def test_padrao_de_uma_linha(self):
        sch = {"type": "string", "pattern": r"^[^\r\n]*$"}
        self.assertEqual(JL.validate("uma linha", sch), [])
        for ruim in ("a\nb", "a\rb", "a\n", "a\r\n"):
            self.assertEqual([f["codigo"] for f in JL.validate(ruim, sch)], ["schema_valor"], repr(ruim))

    def test_cifrao_em_classe_e_escapado_ficam_como_estao(self):
        self.assertEqual(JL._ecma(r"^[$a]+\$$"), r"^[$a]+\$\Z")
        self.assertEqual(JL.validate("a$", {"type": "string", "pattern": r"^[$a]+\$$"}), [])

    def test_alternancia_com_cifrao(self):
        sch = {"type": "string", "pattern": "^$|:free$"}
        self.assertEqual(JL.validate("", sch), [])
        self.assertEqual(JL.validate("x:free", sch), [])
        self.assertEqual([f["codigo"] for f in JL.validate("x:free\n", sch)], ["schema_valor"])


if __name__ == "__main__":
    unittest.main()
