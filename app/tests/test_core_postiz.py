"""Transporte Postiz único (core.postiz): JSON tolerante e resolve_group puro."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.postiz import extract_json, norm, matching_groups, resolve_group  # noqa: E402

GRUPOS = [
    {"id": "cust-1", "name": "Double Coverage"},
    {"id": "cust-2", "name": "Games"},
    {"id": "cust-3", "name": "double coverage"},
]


class ExtractJsonTests(unittest.TestCase):
    def test_lixo_antes_e_depois_do_json(self):
        """CORRECÇÃO nomeada: texto DEPOIS do JSON não quebra mais (raw_decode)."""
        self.assertEqual(extract_json("📦 cab\n" + json.dumps(GRUPOS) + "\nrodapé qualquer"), GRUPOS)
        self.assertEqual(extract_json('{"a": 1} resto'), {"a": 1})

    def test_sem_json_levanta_value_error(self):
        with self.assertRaises(ValueError):
            extract_json("nada aqui")
        with self.assertRaises(ValueError):
            extract_json("{quebrado")

    def test_lado_postsend_tolera_e_lado_scraper_tolera(self):
        from factories.campaign.postsend import _json
        from scraper.sources.postiz import CliPostizReader
        txt = "cab\n" + json.dumps(GRUPOS) + "\nlixo depois"
        self.assertEqual(_json(txt), GRUPOS)
        reader = CliPostizReader(
            runner=lambda cmd, **kw: SimpleNamespace(returncode=0, stdout=txt, stderr=""),
            exe="postiz-fake",
        )
        self.assertEqual(reader.list_groups(), GRUPOS)


class ResolveGroupTests(unittest.TestCase):
    def test_por_id_exato_e_por_nome_normalizado(self):
        self.assertEqual(resolve_group(GRUPOS, "cust-2", ""), ("cust-2", None))
        self.assertEqual(resolve_group(GRUPOS, "games", ""), ("cust-2", None))
        self.assertEqual(resolve_group(GRUPOS, "", "Games"), ("cust-2", None))

    def test_codigos(self):
        self.assertEqual(resolve_group(GRUPOS, "", ""), ("", "sem_fonte"))
        self.assertEqual(resolve_group(GRUPOS, "Inexistente", ""), ("", "nao_encontrado"))
        self.assertEqual(resolve_group(GRUPOS, "", "Ninguém"), ("", "nao_encontrado"))
        self.assertEqual(resolve_group(GRUPOS, "Double Coverage", ""), ("", "ambiguo"))
        self.assertEqual([g["id"] for g in matching_groups(GRUPOS, "Double Coverage", "")], ["cust-1", "cust-3"])

    def test_norm_e_ambos_os_lados(self):
        self.assertEqual(norm("Double-Coverage!"), "doublecoverage")
        from factories.campaign.postsend import _norm as ps_norm
        from scraper.sources.postiz import _norm as sc_norm
        self.assertIs(ps_norm, norm)
        self.assertIs(sc_norm, norm)


if __name__ == "__main__":
    unittest.main()
