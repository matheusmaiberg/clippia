"""SEO determinístico por clipe (R12): título, descrição, tags, miniatura e comentário fixado."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import seo  # noqa: E402


class Policy:
    hashtags_base = ("#gaming", "#fortnite", "#shorts", "#clips", "#stream")


WORDS = [{"w": w, "s": k * 0.5, "e": k * 0.5 + 0.4}
         for k, w in enumerate(
             "Emiru pulled a legendary item and the whole chat exploded . She bought the "
             "upgrade for twenty dollars and won the match .".split())]
SPEC = {"id": "C01", "segments": [(0.0, WORDS[-1]["e"])],
        "title": "The luckiest pull of the stream",
        "cta_question": "Would you chase this pull too?"}


class TestCompose(unittest.TestCase):
    def test_campos_validos(self):
        out = seo.compose(SPEC, WORDS, policy=Policy(), brands=[])
        self.assertEqual(out["title"], "The luckiest pull of the stream")
        self.assertIn("legendary", out["source_text"])
        self.assertTrue(5 <= len(out["tags"]) <= 8)
        self.assertEqual(out["pinned_comment"], "Would you chase this pull too?")
        self.assertEqual(out["findings"], [])

    def test_titulo_longo_e_truncado(self):
        spec = {**SPEC, "title": "word " * 40}
        out = seo.compose(spec, WORDS, policy=Policy(), brands=[])
        self.assertLessEqual(len(out["title"]), 100)
        self.assertFalse([f for f in out["findings"] if f["codigo"] == "titulo_longo"])

    def test_marca_e_ia_saem_do_texto(self):
        spec = {**SPEC, "title": "Fortnite AI generated moment"}
        out = seo.compose(spec, WORDS, policy=Policy(), brands=["Fortnite"])
        self.assertNotIn("fortnite", out["title"].lower())
        self.assertNotIn("AI", out["title"])
        self.assertNotIn("generated", out["title"])

    def test_cta_invalido_cai_no_padrao(self):
        spec = {**SPEC, "cta_question": "comment below and follow me"}
        out = seo.compose(spec, WORDS, policy=Policy(), brands=[])
        self.assertTrue(out["pinned_comment"].endswith("?"))
        self.assertFalse([f for f in out["findings"] if f["codigo"] == "cta"])

    def test_render_md_tem_todas_as_secoes(self):
        out = seo.compose(SPEC, WORDS, policy=Policy(), brands=[])
        md = seo.render_md(SPEC, out)
        for secao in ("## Título", "## Descrição", "## Hashtags", "## Tags", "## Miniatura",
                      "## Comentário fixado"):
            self.assertIn(secao, md)


class TestSeoBoxe(unittest.TestCase):
    """Clipe de boxe não herda tags de gaming/stream, e a descrição não repete o título nem frases."""

    class PolicyBoxe:
        hashtags_base = ("#DoubleCoverage", "#DavidBenavidez")

    WORDS = [{"w": w, "s": k * 0.5, "e": k * 0.5 + 0.4}
             for k, w in enumerate("Henry Cejudo sparred me at eleven . Henry Cejudo sparred me at eleven . That showed us hard work .".split())]
    SPEC = {"id": "C01", "segments": [(0.0, WORDS[-1]["e"])], "title": "Henry Cejudo sparred me at eleven",
            "tags": ["HenryCejudo", "Boxing"]}

    def test_sem_tags_de_gaming_ou_stream(self):
        out = seo.compose(self.SPEC, self.WORDS, policy=self.PolicyBoxe(), brands=[])
        low = [t.lower() for t in out["tags"]]
        self.assertNotIn("gaming", low)
        self.assertNotIn("stream", low)
        self.assertIn("henrycejudo", low)
        self.assertEqual(low[0], "doublecoverage")

    def test_descricao_sem_titulo_nem_frase_repetida(self):
        out = seo.compose(self.SPEC, self.WORDS, policy=self.PolicyBoxe(), brands=[])
        corpo = out["description"].split(chr(10) * 2)[0]
        self.assertNotIn("sparred me at eleven", corpo.lower())
        self.assertIn("hard work", corpo.lower())


if __name__ == "__main__":
    unittest.main()
