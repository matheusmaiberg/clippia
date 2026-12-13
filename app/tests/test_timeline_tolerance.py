"""Regressão: uma única tolerância de borda decide se a palavra pertence ao trecho (Timeline x pré-voo).

Caso real: palavra que começa 10 ms antes do corte (jitter do Whisper) entrava no roteiro do pré-voo,
mas `Timeline.to_pre` não mapeava seu tempo e a linha aparecia com `0.0`.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import preflight  # noqa: E402
from factories.edit.timeline import Timeline, WORD_EDGE_EPS, clamp_src_to_segment, word_in_segment  # noqa: E402


def W(spec):
    """spec = [(texto, inicio, fim, p)] -> palavras no formato do Whisper."""
    return [{"w": " " + t, "s": s, "e": e, "p": p} for t, s, e, p in spec]


class RotearTolerancia(unittest.TestCase):
    def setUp(self):
        # 1º trecho 0-5 s, 2º trecho 10-12 s: o mapeamento do 2º começa em 5.0 s finais.
        self.segs = [(0.0, 5.0), (10.0, 12.0)]
        self.tl = Timeline(self.segs, 1.0)
        self.words = W([
            ("First.", 0.5, 0.9, 1.0),          # dentro do 1º trecho
            ("cut", 7.0, 7.3, 1.0),             # inteiramente no trecho cortado (5-10 s)
            ("Before.", 9.99, 10.3, 1.0),       # 10 ms antes do início do 2º trecho (jitter)
        ])

    def _script_texts(self):
        return [(ln["t"], ln["text"]) for ln in preflight.build_script({"cameras": []}, self.words, self.tl)]

    def test_palavra_10ms_antes_do_corte_usa_o_inicio_do_trecho(self):
        script = preflight.build_script({"cameras": []}, self.words, self.tl)
        before = next(ln for ln in script if "Before." in ln["text"])
        self.assertEqual(before["t"], 5.0)                       # início do 2º trecho, não 0.0
        self.assertNotEqual(before["t"], 0.0)
        self.assertEqual(self.tl.to_final(9.99), 4.99)           # to_pre aceita o jitter de 10 ms

    def test_palavra_do_trecho_cortado_fica_fora_do_roteiro(self):
        textos = " ".join(t for _, t in self._script_texts())
        self.assertNotIn("cut", textos)
        self.assertNotIn(1, preflight.played_words(self.words, self.segs))

    def test_to_final_e_build_script_concordam_na_inclusao(self):
        included = {w["w"].strip() for ln in preflight.build_script({"cameras": []}, self.words, self.tl) for w in ln["words"]}
        self.assertEqual(included, {"First.", "Before."})
        self.assertIsNotNone(self.tl.to_final(9.99))             # aceita -> incluída
        self.assertIsNone(self.tl.to_final(7.0))                 # cortada -> excluída
        # o teste do clamp confirma que a linha cai no início do trecho, não antes dele
        self.assertEqual(clamp_src_to_segment(9.99, 10.0), 10.0)
        self.assertTrue(word_in_segment(self.words[2], 10.0, 12.0))
        self.assertFalse(word_in_segment(self.words[1], 10.0, 12.0))


class CorteEmPalavraIncerta(unittest.TestCase):
    def setUp(self):
        self.segs = [(10.0, 14.0), (20.0, 26.0)]                  # emenda em 14 s -> 20 s
        self.tl = Timeline(self.segs, 1.0)

    def _codigos(self, words):
        return {f["codigo"] for f in preflight.structural_findings([], self.segs, words, self.tl.final_dur)}

    def test_palavra_inteiramente_tocada_na_borda_nao_acusa(self):
        # "I" (p=0.5) começa 0.01 s antes do 2º trecho e é tocada quase inteira: falso-positivo antigo.
        words = W([("Fala", 12.0, 12.4, 1.0), ("I", 19.99, 20.37, 0.5)])
        self.assertNotIn("corte_em_palavra_incerta", self._codigos(words))

    def test_palavra_realmente_cortada_ao_meio_acusa(self):
        words = W([("entrei", 19.90, 20.40, 1.0)])                # 0.10 s no trecho cortado: cortada ao meio
        self.assertIn("corte_em_palavra_incerta", self._codigos(words))

    def test_palavra_cortada_no_fim_do_trecho_anterior_acusa(self):
        words = W([("fim", 13.70, 14.20, 1.0)])                   # termina 0.20 s depois do corte (14 s)
        self.assertIn("corte_em_palavra_incerta", self._codigos(words))

    def test_tolerancia_e_a_constante_unica(self):
        self.assertAlmostEqual(WORD_EDGE_EPS, 0.02)


if __name__ == "__main__":
    unittest.main()
