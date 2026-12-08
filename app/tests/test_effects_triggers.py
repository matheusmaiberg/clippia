"""Testes da camada de intenção — detectores determinísticos (PRD §9 / G9.1).

Regras:
  - detect(transcricao, gatilhos) -> candidatos {detector, unit, word, termo, forca}.
  - Sem gatilhos.yaml aprovado (gatilhos=None) -> []  (G9.1: fx_sem_gatilhos).
  - Nenhum dado de campanha embutido em triggers.py (G9.2).
"""
import re
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.effects.core.triggers import (
    carregar_gatilhos, detect, DETECTORES, COD_SEM_GATILHOS,
)


def palavras(espec):
    """[{"w": "palavra", "s": inicio, "e": fim, "u": "u####"}, ...]"""
    out = []
    for i, (w, s, e) in enumerate(espec):
        out.append({"w": w, "s": s, "e": e, "u": f"u{i:04d}"})
    return out


class TestSemGatilhosNadaDispara(unittest.TestCase):
    """G9.1: sem gatilhos.yaml aprovado, nenhum candidato semântico."""

    def test_gatilhos_none_retorna_vazio(self):
        ws = palavras([("weigh", 1.0, 1.2), ("in", 1.2, 1.4)])
        self.assertEqual(detect(ws, None), [])

    def test_arquivo_inexistente_retorna_none(self):
        self.assertIsNone(carregar_gatilhos(Path("nao_existe.yaml")))


class TestDetetores(unittest.TestCase):
    """Detetores funcionam apenas com dados do gatilhos.yaml."""

    def _gatilhos(self, **sobrepoe):
        from factories.effects.core.triggers import Gatilhos
        base = dict(
            campanha="david-benavidez", versao=1,
            busca_sufixo="boxing", busca_aliases=["benavidez", "david"],
            pessoas=[{"nome": "David Benavidez", "alias": ["Benavidez", "David"]}],
            broll_eventos=["weigh in", "MGM", "Phoenix"],
            stoplist={"respeito", "legado", "mentalidade"},
            limiar_choque=1000000,
            desligados=set(),
        )
        base.update(sobrepoe)
        return Gatilhos(**base)

    def test_lexicon_broll_eventos(self):
        g = self._gatilhos()
        ws = palavras([("weigh", 10.0, 10.2), ("in", 10.2, 10.4), ("bla", 20.0, 20.2)])
        cands = detect(ws, g)
        lex = [c for c in cands if c["detector"] == "lexicon:broll_eventos"]
        self.assertEqual(len(lex), 1)
        self.assertEqual(lex[0]["word"], "weigh")
        self.assertEqual(lex[0]["termo"], "weigh in")
        self.assertEqual(lex[0]["unit"], "u0000")
        self.assertIn("forca", lex[0])

    def test_person_first_mention(self):
        g = self._gatilhos()
        ws = palavras([("oi", 0.0, 0.2), ("david", 5.0, 5.2), ("benavidez", 5.2, 5.4),
                       ("david", 20.0, 20.2), ("benavidez", 20.2, 20.4)])
        cands = detect(ws, g)
        p1 = [c for c in cands if c["detector"] == "person_first_mention"]
        self.assertEqual(len(p1), 1)  # só a 1ª menção
        self.assertEqual(p1[0]["word"], "david")
        self.assertEqual(p1[0]["termo"], "David Benavidez")

    def test_proper_noun_sequence_fora_do_convidado(self):
        g = self._gatilhos()
        ws = palavras([("Canelo", 3.0, 3.2), ("Alvarez", 3.2, 3.4)])
        cands = detect(ws, g)
        pns = [c for c in cands if c["detector"] == "proper_noun_sequence"]
        self.assertEqual(len(pns), 1)
        self.assertEqual(pns[0]["termo"], "Canelo Alvarez")

    def test_proper_noun_sequence_ignora_convidado(self):
        g = self._gatilhos()
        ws = palavras([("david", 3.0, 3.2), ("benavidez", 3.2, 3.4)])
        cands = detect(ws, g)
        pns = [c for c in cands if c["detector"] == "proper_noun_sequence"]
        self.assertEqual(len(pns), 0)

    def test_number_shock(self):
        g = self._gatilhos()
        ws = palavras([("um", 0.0, 0.2), ("milh\u00e3o", 1.0, 1.2), ("dois", 2.0, 2.2), ("mil", 2.2, 2.4)])
        cands = detect(ws, g)
        ns = [c for c in cands if c["detector"] == "number_shock"]
        # "dois mil" = 2000 < 1_000_000 -> nao dispara; "um milhao" nao e numero parseavel direto
        self.assertEqual(len(ns), 0)

    def test_number_shock_acima_limiar(self):
        g = self._gatilhos()
        ws = palavras([("onze", 0.0, 0.2), ("milh\u00e3o", 1.0, 1.2), ("duzentos", 2.0, 2.2)])
        cands = detect(ws, g)
        # numeros por extenso nao parseiam; so numeros arábicos
        self.assertEqual(len([c for c in cands if c["detector"] == "number_shock"]), 0)

    def test_number_with_unit(self):
        g = self._gatilhos()
        ws = palavras([("ele", 0.0, 0.2), ("pesava", 1.0, 1.2), ("110", 2.0, 2.2), ("kg", 2.2, 2.4)])
        cands = detect(ws, g)
        nu = [c for c in cands if c["detector"] == "number_with_unit"]
        self.assertEqual(len(nu), 1)
        self.assertEqual(nu[0]["termo"], "110 kg")

    def test_emphasis_word(self):
        g = self._gatilhos()
        ws = palavras([("ele", 0.0, 0.2), ("DIZ", 1.0, 1.2), ("que", 2.0, 2.2)])
        cands = detect(ws, g)
        ew = [c for c in cands if c["detector"] == "emphasis_word"]
        self.assertEqual(len(ew), 1)
        self.assertEqual(ew[0]["word"], "DIZ")

    def test_quote_literal(self):
        g = self._gatilhos()
        ws = palavras([('ele', 0.0, 0.2), ('disse', 1.0, 1.2), ('"ola"', 2.0, 2.2)])
        cands = detect(ws, g)
        ql = [c for c in cands if c["detector"] == "quote_literal"]
        self.assertEqual(len(ql), 1)

    def test_candidatos_tem_campos_obrigatorios(self):
        g = self._gatilhos()
        ws = palavras([("weigh", 10.0, 10.2), ("in", 10.2, 10.4)])
        cands = detect(ws, g)
        for c in cands:
            self.assertIn("detector", c)
            self.assertIn("unit", c)
            self.assertIn("word", c)
            self.assertIn("termo", c)
            self.assertIn("forca", c)
            self.assertIsInstance(c["forca"], (int, float))

    def test_detetores_desligados(self):
        g = self._gatilhos(desligados={"lexicon:broll_eventos"})
        ws = palavras([("weigh", 10.0, 10.2), ("in", 10.2, 10.4)])
        cands = detect(ws, g)
        self.assertEqual([c for c in cands if c["detector"] == "lexicon:broll_eventos"], [])


class TestSemDadoEmbutido(unittest.TestCase):
    """G9.2: triggers.py não contém dado de campanha."""

    def test_nao_contem_termos_de_campanha(self):
        texto = Path(__file__).resolve().parents[1] / "factories" / "effects" / "core" / "triggers.py"
        fonte = texto.read_text(encoding="utf-8")
        for termo in ("Benavidez", "boxing", "hyperbaric"):
            self.assertNotIn(termo, fonte, f"triggers.py embute dado de campanha: {termo}")


class TestVocabularioDetetores(unittest.TestCase):
    """Os detetores implementados batem com o vocabulário fechado (G6.3)."""

    def test_detetores_validos(self):
        esperados = {
            "person_first_mention", "proper_noun_sequence", "visual_event", "emphasis_word",
            "audio_peak", "number_shock", "number_with_unit", "place_name", "quote_literal",
            "topic_shift",
        }
        self.assertEqual(set(DETECTORES), esperados)


if __name__ == "__main__":
    unittest.main()
