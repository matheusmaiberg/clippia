"""Scorecard, cartões, guardas de compliance e gate do gancho (elicitação 2026-11-30): só lógica pura, sem render."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import cards, compliance, graph, preflight, recipe as R, scorecard  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402


def W(txt: str, step: float = 0.3, t0: float = 0.0) -> list[dict]:
    return [{"w": " " + w, "s": t0 + i * step, "e": t0 + i * step + step * 0.8, "p": 1} for i, w in enumerate(txt.split())]


class ScoreMetrics(unittest.TestCase):
    def test_wpm_pauses_first_word(self):
        ws = scorecard.played_words(W("a b c d e f g h i j"), Timeline([(0, 3)], 1.0))
        self.assertEqual(len(ws), 10)
        self.assertGreater(scorecard.wpm(ws), 150)
        gap = [{"w": "x", "s": 0.0, "e": 0.2}, {"w": "y", "s": 0.9, "e": 1.1}, {"w": "z", "s": 1.15, "e": 1.3}]
        self.assertEqual(scorecard.pauses(gap), [0.7])

    def test_speed_maps_words_to_final_time(self):
        ws = scorecard.played_words(W("one two three", step=0.5), Timeline([(0, 2)], 2.0))
        self.assertAlmostEqual(ws[1]["s"], 0.25, places=2)

    def test_hook_features_on_real_openings(self):
        reg = {"shannon-briggs": {"nomes": ["shannon briggs", "briggs"]}}
        weak = scorecard.hook_features("I was opening a gym in Brownsville", [], reg)
        strong = scorecard.hook_features("I heard you took out like 10 huge dudes", [], reg)
        self.assertNotIn("numero", weak)
        self.assertIn("numero", strong)
        self.assertIn("citacao", scorecard.hook_features("and she looked at me and she was like never", [], reg))
        self.assertIn("sujeito_falado", scorecard.hook_features("Shannon Briggs said no", [], reg))

    def test_visual_gaps_use_render_plan_not_scene_detection(self):
        tl = Timeline([(0, 30)], 1.0)
        ev = scorecard.visual_events({"cameras": [[10, 12, 750]]}, tl, [(5.0, "cartao"), (5.1, "cartao"), (20.0, "cartao")])
        self.assertEqual([e["t"] for e in ev], [0.0, 5.0, 10.0, 20.0])         # 5.1 colapsa em 5.0
        self.assertEqual(scorecard.gaps(ev, 30.0), (10.0, 7.5))

    def test_grade_levels(self):
        metas = {"first_word_s": {"max": 0.3, "sev": "erro"}, "lufs_i": {"alvo": -14, "tol": 1, "sev": "aviso"}, "wpm": {"min": 160, "max": 330}}
        res = {r["metrica"]: r["status"] for r in scorecard.grade({"first_word_s": 0.5, "lufs_i": -22.7, "wpm": 300}, metas)}
        self.assertEqual(res, {"first_word_s": "erro", "lufs_i": "aviso", "wpm": "ok"})


class HookGate(unittest.TestCase):
    REG = {"shannon-briggs": {"nomes": ["shannon briggs", "briggs"]}}

    def test_weak_opening_is_flagged_and_strong_passes(self):
        weak = preflight.hook_findings(W("I was opening a gym in Brownsville and then"), [], self.REG)
        self.assertIn("gancho_fraco", {f["codigo"] for f in weak})
        self.assertIn("gancho_sem_sujeito", {f["codigo"] for f in weak})
        ok = preflight.hook_findings(W("I heard you took out like 10 huge dudes"), ["SHANNON BRIGGS", "10 VS 1"], self.REG)
        self.assertEqual([f["codigo"] for f in ok if f["nivel"] == "ERRO"], [])
        self.assertNotIn("gancho_fraco", {f["codigo"] for f in ok})
        self.assertTrue(all(f["nivel"] == "AVISO" for f in weak + ok))             # nunca bloqueia: sem dado de views


class Compliance(unittest.TestCase):
    def test_ai_and_brand_and_japanese(self):
        brands = ["Acme", "UFC"]
        f = compliance.text_findings({"title": "Made by AI", "overlay": "UFC LEGEND", "cards": "ok"}, {"overlay", "cards"}, brands)
        self.assertEqual({x["codigo"] for x in f}, {"menciona_ia", "marca_no_texto"})
        self.assertEqual(compliance.text_findings({"title": "He fought in the UFC"}, set(), brands), [])     # título pode citar; tela não
        self.assertEqual([x["codigo"] for x in compliance.text_findings({"title": "日本"}, set(), brands)], ["japones"])
        self.assertFalse(compliance.has_ai_term("He said it again"))

    def test_cta_rules(self):
        self.assertEqual(compliance.cta_errors("Would you let your partner travel alone?"), [])
        self.assertTrue(compliance.cta_errors("Comment YES and I send you the link"))
        self.assertTrue(compliance.cta_errors("No question mark here"))


class CardsContract(unittest.TestCase):
    ITEMS = [{"kind": "card", "eyebrow": "SHANNON BRIGGS", "title": "K-1 IN JAPAN"},
             {"kind": "quote", "say": "please have him", "eyebrow": "FANS", "title": "CAN WE PLEASE HAVE HIM?"},
             {"kind": "counter", "say": "third", "eyebrow": "TRIPS", "from": 1, "to": 3}]

    def test_valid_contract_and_rules(self):
        self.assertEqual(cards.validate_items(self.ITEMS, ["UFC"]), [])
        bad = [{"kind": "card", "eyebrow": "THIS EYEBROW IS FAR TOO LONG", "title": "UFC CHAMP"}, {"kind": "card", "title": "x"}]
        errs = " | ".join(cards.validate_items(bad, ["UFC"]))
        self.assertIn("eyebrow", errs)
        self.assertIn("marca bloqueada", errs)
        self.assertIn("sem 'say'", errs)
        self.assertIn("IA", " | ".join(cards.validate_items([{"kind": "card", "title": "AI EDIT"}], [])))

    def test_resolve_times_and_literal_quote(self):
        words = W("can we please have him and then third time", step=0.5)
        tl = Timeline([(0, 5)], 1.0)
        find = lambda ws, say, segs, occ=1: 1.0 if say == "please have him" else (3.5 if say == "third" else None)    # noqa: E731
        cs, errs = cards.resolve(self.ITEMS, words, tl, find, 0.1)
        self.assertEqual(errs, [])
        self.assertEqual([round(c["start"], 2) for c in cs], [0.0, 0.9, 3.4])
        self.assertEqual(cs[-1]["end"], 5.0)
        self.assertTrue(cards.quote_ok("CAN WE PLEASE HAVE HIM?", "yo, can we please have him?"))
        self.assertFalse(cards.quote_ok("NEVER WITHOUT ME", "you're never coming here again without me"))
        _, errs = cards.resolve(self.ITEMS, words, tl, lambda *a, **k: None, 0.1)
        self.assertTrue(errs)

    def test_ass_events_and_graph(self):
        cs = [{"kind": "card", "eyebrow": "A", "title": "FIRST ONE", "start": 0.0, "end": 3.0},
              {"kind": "counter", "eyebrow": "TRIPS", "title": "", "from": 1, "to": 3, "start": 3.0, "end": 6.0}]
        ev = cards.ass_events(cs, 1.15)
        self.assertTrue(any(",CardBox," in e and "\\p1" in e for e in ev))
        self.assertEqual(sum(",CardNum," in e for e in ev), 3)                       # 1, 2, 3
        self.assertTrue(ev[0].startswith("Dialogue: 0,0:00:00.00,0:00:03.45"))      # 3.0 s finais x 1.15 (linha pré-aceleração)
        r = R.load("podcasts/dividido/cartoes")
        tl = Timeline([(10, 14), (20, 26)], r["speed"])
        plan = graph.build(r, {}, tl, Path("s.mp4"), "x.ass", Path("wm.png"), [], [], [])
        self.assertIn("vstack=inputs=2[bg]", plan.filter)
        self.assertNotIn("-loop", sum(plan.inputs, []))                              # sem foto/vídeo: só trechos + marca
        self.assertEqual(plan.audio_label, "[aln]")

    def test_loudnorm_in_all_recipes(self):
        for name in ("standard", "split", "split-video", "split-cards", "dark-motivation"):
            self.assertEqual(R.load(f"podcasts/{name}")["audio"]["loudnorm"]["I"], -14)


if __name__ == "__main__":
    unittest.main()
