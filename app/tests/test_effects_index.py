"""Testes do índice compacto para LLM (G6.5, G6.6, G6.7).

G6.5: index.compact.txt ≤ 6.000 chars, ≤ 160 chars/linha, ≤ 40 linhas.
G6.6: show <id> --llm ≤ 2.500 chars.
G6.7: índice versionado == índice gerado.
"""
import sys
import unittest
from io import StringIO
from pathlib import Path

APP = Path(__file__).resolve().parents[2]  # raiz do repositório
sys.path.insert(0, str(APP / "app"))

from factories.effects.core.registry import Registry
from factories.effects import cli as effects_cli

INDEX_PATH = APP / "app" / "factories" / "effects" / "index.compact.txt"


class _Args:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class TestIndiceCompacto(unittest.TestCase):
    """G6.5: limites do índice gerado."""

    def test_indice_respeita_limites(self):
        reg = Registry.discover()
        texto = effects_cli._gerar_indice_texto(reg)
        linhas = [l for l in texto.split("\n") if l != ""]
        self.assertLessEqual(len(texto), effects_cli.INDEX_MAX_CHARS, texto)
        self.assertLessEqual(len(linhas), effects_cli.INDEX_MAX_LINES)
        max_linha = max((len(l) for l in linhas), default=0)
        self.assertLessEqual(max_linha, effects_cli.INDEX_MAX_LINE)

    def test_index_check_aprova_arquivo_gerado(self):
        """Rodar `clippia effects index` depois `--check` deve passar."""
        reg = Registry.discover()
        texto = effects_cli._gerar_indice_texto(reg)
        import tempfile, os
        tmp = Path(tempfile.mkdtemp()) / "index.compact.txt"
        tmp.write_text(texto, encoding="utf-8")
        achados = effects_cli._check_indice(tmp.read_text(encoding="utf-8"))
        self.assertEqual(achados, [], achados)


class TestIndexVersaoGerada(unittest.TestCase):
    """G6.7: o índice commitado (versionado) é igual ao gerado."""

    def test_index_commitado_igual_ao_gerado(self):
        reg = Registry.discover()
        gerado = effects_cli._gerar_indice_texto(reg)
        commitado = INDEX_PATH.read_text(encoding="utf-8")
        self.assertEqual(commitado, gerado,
                         "index.compact.txt desatualizado: rode `clippia effects index` e commit")


class TestShowLlm(unittest.TestCase):
    """G6.6: show <id> --llm ≤ 2.500 chars."""

    def test_show_llm_dentro_do_limite(self):
        reg = Registry.discover()
        for eid in sorted(reg.effects.keys()):
            texto = effects_cli._show_llm(reg.effects[eid])
            self.assertLessEqual(len(texto), effects_cli.SHOW_LLM_MAX_CHARS,
                                 f"{eid}: {len(texto)} chars > {effects_cli.SHOW_LLM_MAX_CHARS}")


class TestValidateCli(unittest.TestCase):
    """validate-effect: catálogo válido, 0 ERRO (G6.1)."""

    def test_validate_effect_zero_erros(self):
        buf = StringIO()
        old = sys.stdout
        sys.stdout = buf
        try:
            ret = effects_cli.cmd_validate_effect(_Args())
        finally:
            sys.stdout = old
        out = buf.getvalue()
        self.assertIn("0 ERRO", out, out)
        self.assertEqual(ret["erros"], 0)


if __name__ == "__main__":
    unittest.main()
