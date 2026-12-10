"""G4: modelo `context/1`, schema, renderers puros, goldens em bytes e tokens."""
from __future__ import annotations

import ast
import json
import math
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import jsonschema_lite as JL  # noqa: E402
from core.paths import Campaign  # noqa: E402
from factories.context import modelo, render  # noqa: E402
from factories.context import avaliador  # noqa: E402
from fixtures.context import build  # noqa: E402

SCHEMA_PATH = APP / "factories" / "context" / "schemas" / "context-1.schema.json"
GOLDEN = APP / "tests" / "golden" / "context"
CONTEXT1_FIXTURE = APP / "tests" / "fixtures" / "context" / "context1.json"


def tokens(texto: str) -> int:
    """Convenção do projeto: ceil(bytes_utf8 / 3,5) (§7.11)."""
    return math.ceil(len(texto.encode("utf-8")) / 3.5)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def campanha(self, nome: str, builder) -> Campaign:
        return Campaign(builder(self.tmp / nome))


class TestModelo(Base):
    def test_g4_3_schema_sem_erro(self):
        c = self.campanha("N1", build.campanha_nova)
        m = modelo.montar(c)
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        achados = JL.validate(m, schema, unknown_level="ERRO")
        self.assertEqual([a for a in achados if a["nivel"] == "ERRO"], [], achados)

    def test_g4_5_dados_ate_e_maior_iso_lido(self):
        c = self.campanha("N1", build.campanha_nova)
        m = modelo.montar(c)
        # review do clip 2 (2026-02-04) é o maior ISO plantado na fixture
        self.assertEqual(m["dados_ate"], "2026-02-04T00:00:00")
        self.assertRegex(m["entradas_sha1"], r"^[0-9a-f]{40}$")

    def test_g4_2_sem_relogio_dois_valores_iguais(self):
        c = self.campanha("N1", build.campanha_nova)
        m1 = modelo.montar(c)
        m2 = modelo.montar(c)
        self.assertEqual(m1, m2)
        for nome, func in render.RENDERERS.items():
            with self.subTest(arquivo=nome):
                self.assertEqual(func(m1), func(m2))
                self.assertEqual(func(m1), func(m1))  # mesma entrada -> mesma string

    def test_modelo_nao_escreve(self):
        c = self.campanha("N1", build.campanha_nova)
        antes = sorted(p.relative_to(c.root).as_posix() for p in c.root.rglob("*") if p.is_file())
        modelo.montar(c)
        depois = sorted(p.relative_to(c.root).as_posix() for p in c.root.rglob("*") if p.is_file())
        self.assertEqual(antes, depois)

    def test_g3_2_etapa_extra_aparece_no_checklist(self):
        dados = yaml.safe_load((APP / "factories" / "context" / "etapas.yaml").read_text(encoding="utf-8"))
        dados["etapas"].append(
            {
                "id": "teste_extra",
                "nivel": "episodio",
                "rotulo": "etapa de teste",
                "ok": {"fato": "ep.{e}.alinhado", "igual": True},
                "bloqueia": False,
                "quem": "ia",
                "proximo": "clippia words 0 1 --campaign {c}",
            }
        )
        p = self.tmp / "etapas.yaml"
        p.write_text(yaml.safe_dump(dados, allow_unicode=True, sort_keys=False), encoding="utf-8")
        etapas = avaliador.carregar(p)
        c = self.campanha("N1", build.campanha_nova)
        m = modelo.montar(c, etapas=etapas)
        md = render.checklist(m)
        self.assertIn("teste_extra", md)
        self.assertEqual(
            m["episodios"][0]["comandos"]["teste_extra"], f"clippia words 0 1 --campaign {c.name}"
        )

    def test_g4_4_tokens_b15(self):
        c = self.campanha("B15", build.campanha_b15)
        m = modelo.montar(c)
        self.assertLessEqual(tokens(render.checklist(m)), 2500)
        self.assertLessEqual(tokens(render.moments(m)), 2000)

    def test_g4_4_tokens_60_clipes(self):
        c = self.campanha("C60", build.campanha_60)
        m = modelo.montar(c)
        self.assertEqual(len(m["clipes"]), 60)
        self.assertLessEqual(tokens(render.checklist(m)), 4000)
        self.assertLessEqual(tokens(render.moments(m)), 2000)


class TestGolden(unittest.TestCase):
    def test_g4_1_golden_em_bytes(self):
        m = json.loads(CONTEXT1_FIXTURE.read_text(encoding="utf-8"))
        for nome, func in render.RENDERERS.items():
            with self.subTest(arquivo=nome):
                esperado = (GOLDEN / nome).read_bytes()
                obtido = func(m).encode("utf-8")
                self.assertEqual(obtido, esperado)

    def test_render_nao_importa_io_ou_portas(self):
        arvore = ast.parse((APP / "factories" / "context" / "render.py").read_text(encoding="utf-8"))
        imports: set[str] = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                imports.update(a.name for a in no.names)
            elif isinstance(no, ast.ImportFrom) and no.module:
                imports.add(no.module)
        proibidos = {"os", "pathlib", "core.paths", "core.cliplayout"}
        for i in imports:
            self.assertFalse(i.startswith("factories.context.leitores"), i)
            self.assertNotIn(i, proibidos, i)

    def test_sem_relogio_nem_no_modelo_nem_no_render(self):
        """Nenhum `now()`/`time` no caminho do modelo: `dados_ate` vem dos dados lidos."""
        for nome in ("modelo.py", "render.py"):
            arvore = ast.parse((APP / "factories" / "context" / nome).read_text(encoding="utf-8"))
            for no in ast.walk(arvore):
                if isinstance(no, ast.Import):
                    for a in no.names:
                        self.assertNotEqual(a.name, "time", nome)
                if isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute):
                    self.assertNotEqual(no.func.attr, "now", f"{nome} usa relógio")


if __name__ == "__main__":
    unittest.main()
