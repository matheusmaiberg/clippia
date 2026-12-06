import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import captions as C, recipe as R  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402


class Presets(unittest.TestCase):
    def test_simple_plus_expande_presets(self):
        r = R.load("podcasts/simple-plus")
        self.assertEqual(r["tracking"]["preset"], "agil")
        self.assertEqual(r["tracking"]["suavizacao"]["sigma_s"], 0.08)
        self.assertEqual(r["captions"]["words_per_group"], 1)
        self.assertEqual(r["captions"]["case"], "lower")

    def test_override_do_clipe_vence_o_preset(self):
        r = R.load("podcasts/simple-plus", {"tracking": {"preset": "agressiva"}, "captions": {"size": 80}})
        self.assertEqual(r["tracking"]["suavizacao"]["sigma_s"], 0.04)
        self.assertEqual(r["tracking"]["vmax_px_s"], 700)
        self.assertEqual(r["captions"]["size"], 80)
        self.assertEqual(r["captions"]["font"], "Montserrat-Alt1 SemBd")

    def test_preset_desconhecido_e_erro_com_lista(self):
        with self.assertRaises(SystemExit) as e:
            R.load("podcasts/simple-plus", {"captions": {"preset": "nao-existe"}})
        self.assertIn("limpa-1p", str(e.exception))

    def test_receita_sem_preset_nao_muda(self):
        r = R.load("podcasts/simple")
        self.assertNotIn("preset", r["captions"])
        self.assertEqual(r["captions"]["font"], "Arial Black")


class CaptionPreset(unittest.TestCase):
    def _words(self, txt):
        return [{"w": w, "s": i * 0.4, "e": i * 0.4 + 0.3} for i, w in enumerate(txt.split())]

    def test_uma_palavra_minuscula_com_rodizio_de_cor(self):
        r = R.load("podcasts/simple-plus")
        tl = Timeline([(0.0, 4.0)], 1.0)
        ev = C.events(self._words("Hello World Again Friend Fifth"), tl, r["captions"])
        textos = [t for _, _, t in ev]
        self.assertEqual(len(ev), 5)
        puro = [re.sub(r"\{[^}]*\}", "", t) for t in textos]
        self.assertEqual(puro, ["hello", "world", "again", "friend", "fifth"])
        self.assertIn(r"{\c&HFFFFFF&}hello", textos[0])
        self.assertIn(r"{\c&H6BE82E&}world", textos[1])          # verde 2EE86B em BGR
        self.assertIn(r"{\c&HFFD47C&}again", textos[2])          # azul claro 7CD4FF em BGR
        self.assertIn(r"{\c&H00E6FF&}friend", textos[3])         # amarelo FFE600 em BGR
        self.assertIn(r"{\c&HFFFFFF&}fifth", textos[4])          # o rodízio volta ao branco

    def test_classica_continua_maiuscula_com_amarelo(self):
        r = R.load("podcasts/simple")
        tl = Timeline([(0.0, 4.0)], 1.0)
        ev = C.events(self._words("hello world"), tl, r["captions"])
        self.assertTrue(any("HELLO" in t and C.YEL in t for _, _, t in ev))

    def test_cor_invalida_e_erro(self):
        with self.assertRaises(SystemExit):
            C.ass_color("zzz")


if __name__ == "__main__":
    unittest.main()
