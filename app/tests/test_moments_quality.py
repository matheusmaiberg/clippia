"""Heurística v2: gancho literal, sujeito, payoff, ritmo e feedback de erros — sem IA."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.contracts import Unit, UnitIndex, validate_moments_doc, make_moments_doc  # noqa: E402
from factories.moments import heuristic  # noqa: E402


def idx(subject=True, profanity=False, pause=False):
    texts = ["Emiru found a secret game mode!" if subject else "They found a secret game mode!",
             "Look at this map it is crazy", "We can build anything here",
             "ExtraEmily picked the weird skin", "This is actually hilarious",
             "Wait until you see the ending", "I did not expect that at all",
             "That was the best part by far", "Oh my god look at this",
             "And then everything changed", "What a ridiculous finish",
             "That is the whole story thanks"]
    if profanity:
        texts[2] = "This is so fucking blind I finally saw it"
    units, t = [], 0.0
    for k, txt in enumerate(texts):
        if pause and k == 4:
            t += 0.6
        units.append(Unit(f"u{k:04d}", k * 10, k * 10 + len(txt.split()), t, t + 3.0, txt))
        t += 3.1
    return UnitIndex(units)


class TestQualidade(unittest.TestCase):
    def test_gancho_literal_e_sujeito(self):
        q = heuristic.window_quality(idx(), 0, 5, ["EMIRU", "EXTRAEMILY"])
        self.assertTrue(q["subject_ok"])
        self.assertTrue(q["hook_val"] > 0)
        self.assertIn(q["hook"], " ".join(u.text for u in idx().units[0:6]))
        self.assertEqual(q["hook_uid"], "u0000")

    def test_sem_sujeito_palavao_e_pausa(self):
        q = heuristic.window_quality(idx(subject=False, profanity=True, pause=True), 0, 5, ["EMIRU"])
        self.assertIn("gancho_sem_sujeito", q["flags"])
        self.assertIn("palavrao", q["flags"])
        self.assertIn("pausas_demais", q["flags"])


class TestDesenvolvimento(unittest.TestCase):
    def test_miolo_entre_gancho_e_payoff(self):
        q = heuristic.window_quality(idx(), 0, 5, ["EMIRU"])
        self.assertGreaterEqual(q["desenvolvimento_s"], 3.0)
        self.assertGreater(q["desenvolvimento"], 0)
        self.assertNotIn("sem_desenvolvimento", q["flags"])
        self.assertEqual(q["payoff_uid"], "u0005")

    def test_sem_miolo_marca_sem_desenvolvimento(self):
        q = heuristic.window_quality(idx(), 0, 1, ["EMIRU"])
        self.assertEqual(q["desenvolvimento_s"], 0.0)
        self.assertIn("sem_desenvolvimento", q["flags"])

    def test_momento_top_tem_as_tres_partes(self):
        ms = heuristic.find_moments(idx(), min_dur=15, max_dur=25, dur_alvo=20, top=3, subjects=["EMIRU"])
        self.assertTrue(ms)
        for m in ms:
            self.assertTrue(15 <= m["dur"] <= 25)
            q = m["flags"]["qualidade"]
            self.assertGreaterEqual(q["desenvolvimento_s"], 3.0)
            self.assertNotIn("sem_desenvolvimento", q["flags"])


class TestFeedback(unittest.TestCase):
    def test_normaliza_jsonl(self):
        rows = [{"feedback": {"bloqueio": True, "bloquear_uids": ["u0000"],
                              "bloquear_trechos": [[0, 10]], "penalizar_codigos": ["palavrao"]}},
                {"feedback": {"bloqueio": False, "penalizar_codigos": ["gancho_sem_sujeito"]}}]
        fb = heuristic.normalize_feedback(rows)
        self.assertTrue(fb["bloqueio"])
        self.assertEqual(fb["bloquear_uids"], {"u0000"})
        self.assertEqual(fb["penalizar_codigos"], {"palavrao", "gancho_sem_sujeito"})
        self.assertEqual(fb["n"], 2)

    def test_bloqueio_remove_momento_e_penalidade_cai_score(self):
        base = heuristic.find_moments(idx(), min_dur=12, max_dur=30, top=3, subjects=["EMIRU"])
        self.assertTrue(base)
        self.assertEqual(validate_moments_doc(make_moments_doc("e", "k", {"name": "h"}, base),
                                              idx(), 12, 30), [])
        bloqueio = {"bloqueio": True, "bloquear_uids": [u.uid for u in idx().units]}
        self.assertEqual(heuristic.find_moments(idx(), min_dur=12, max_dur=30, top=3,
                                                subjects=["EMIRU"], feedback=bloqueio), [])
        pen = {"bloqueio": False, "penalizar_codigos": ["gancho_fraco", "payoff_fraco", "wpm_baixo"]}
        p = heuristic.find_moments(idx(), min_dur=12, max_dur=30, top=1, subjects=["EMIRU"], feedback=pen)
        self.assertTrue(p)
        self.assertLessEqual(p[0]["score"], base[0]["score"])


if __name__ == "__main__":
    unittest.main()
