import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import phases as PH  # noqa: E402
from factories.edit import preflight  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402


def ph(*spec):
    t, out = 0.0, []
    for role, dur in spec:
        out.append({"role": role, "start": t, "end": t + dur})
        t += dur
    return out


class Validator(unittest.TestCase):
    def test_valid_with_and_without_twist(self):
        self.assertEqual(PH.validate_phases(ph(("hook", 3), ("setup", 5), ("tension", 6), ("twist", 4), ("payoff", 4)), 22), [])
        self.assertEqual(PH.validate_phases(ph(("hook", 3), ("tension", 6), ("payoff", 4)), 13), [])

    def test_order_errors(self):
        self.assertTrue(PH.validate_phases(ph(("hook", 3), ("twist", 4), ("tension", 6), ("payoff", 4)), 17))   # twist antes da tension
        self.assertTrue(PH.validate_phases(ph(("hook", 3), ("payoff", 4), ("twist", 4)), 11))                    # twist depois do payoff
        self.assertTrue(PH.validate_phases(ph(("hook", 3), ("twist", 2), ("twist", 2), ("payoff", 4)), 11))      # dois twists
        self.assertTrue(PH.validate_phases(ph(("setup", 3), ("hook", 3), ("payoff", 4)), 10))                    # 1ª não é hook

    def test_time_errors(self):
        self.assertTrue(PH.validate_phases([{"role": "hook", "start": 0, "end": 3}, {"role": "payoff", "start": 2, "end": 6}], 6))   # sobrepõe
        self.assertTrue(PH.validate_phases(ph(("hook", 3), ("payoff", 4)), 5))                                                         # passa do clipe
        self.assertTrue(PH.validate_phases([{"role": "hook", "start": 0}, {"role": "payoff", "start": 3, "end": 5}], 5))               # sem end

    def test_from_parts(self):
        got = PH.phases_from_parts([{"role": "hook"}, {"role": "payoff"}], [(0.0, 3.0), (3.0, 9.5)])
        self.assertEqual(got, [{"role": "hook", "start": 0.0, "end": 3.0}, {"role": "payoff", "start": 3.0, "end": 9.5}])


def words_for(text, gap_after=None):
    ws, t = [], 0.0
    for w in text.split():
        ws.append({"w": " " + w, "s": t, "e": t + 0.4, "p": 1}); t += 0.5
    if gap_after:                                    # fala que continua na origem depois do corte
        for w in gap_after.split():
            ws.append({"w": " " + w, "s": t + 0.05, "e": t + 0.45, "p": 1}); t += 0.5
    return ws


class Narrative(unittest.TestCase):
    def run_pf(self, text, segs, spec=None, continues=None, n_played=None, dur=None):
        ws = words_for(text, continues)
        played = ws[:n_played] if n_played else ws[:len(text.split())]
        end = played[-1]["e"]
        tl = Timeline([(0.0, end)], 1.0)
        script = preflight.build_script({"cameras": [[0.0, end, 960.0]]}, ws, tl)
        return preflight.narrative_findings(spec or {}, script, segs, ws, dur or end)

    def codes(self, fs, nivel=None):
        return {f["codigo"] for f in fs if nivel in (None, f["nivel"])}

    def test_c01_regression_ends_on_so_comma(self):
        fs = self.run_pf("He said it was crazy. So,", [(2173.0, 2176.0), (2180.0, 2184.0), (2184.4, 2207.0), (2218.0, 2222.0)], continues="we went")
        self.assertIn("final_incompleto", self.codes(fs, "ERRO"))
        self.assertTrue({"sem_fases", "sem_cold_open"} <= self.codes(fs, "AVISO"))

    def test_c14_passes_with_phases_and_cold_open(self):
        spec = {"phases": ph(("hook", 3.2), ("setup", 4.0), ("tension", 4.0), ("twist", 5.0), ("payoff", 4.0))}
        fs = self.run_pf("Never let me go back to Japan by myself, man.", [(1556.0, 1559.9), (1513.7, 1520.0)], spec, dur=20.2)
        self.assertEqual(self.codes(fs, "ERRO"), set())
        self.assertNotIn("sem_fases", self.codes(fs))

    def test_long_hook_is_error(self):
        spec = {"phases": ph(("hook", 6.0), ("payoff", 6.0))}
        self.assertIn("contexto_antes_do_gancho", self.codes(self.run_pf("It ended there.", [(10.0, 20.0)], spec, dur=12.0), "ERRO"))

    def test_invalid_declared_phases_block(self):
        spec = {"phases": ph(("hook", 3.0), ("twist", 3.0), ("tension", 3.0), ("payoff", 3.0))}
        self.assertIn("fases_invalidas", self.codes(self.run_pf("It ended there.", [(10.0, 20.0)], spec, dur=12.0), "ERRO"))

    _HOOK_PAYOFF_TEXT = ("He just wants to sell and sell and sell and win and build the whole company every single day now. "
                         "There's a lot of very sad, poor, famous people everywhere around here today.")

    def test_hook_sem_payoff_avisa_quando_hook_nao_referencia_o_final(self):
        spec = {"hook": ["Ryan Serhant", "fame doesn't pay the bills"],
                "phases": ph(("hook", 3), ("setup", 3), ("tension", 3), ("payoff", 6))}
        fs = self.run_pf(self._HOOK_PAYOFF_TEXT, [(10.0, 20.0)], spec, dur=15.0)
        self.assertIn("hook_sem_payoff", self.codes(fs, "AVISO"))
        self.assertNotIn("hook_sem_payoff", self.codes(fs, "ERRO"))

    def test_hook_com_palavra_do_payoff_limpa(self):
        spec = {"hook": ["Ryan Serhant", "fame doesn't pay — sad, poor, famous"],
                "phases": ph(("hook", 3), ("setup", 3), ("tension", 3), ("payoff", 6))}
        fs = self.run_pf(self._HOOK_PAYOFF_TEXT, [(10.0, 20.0)], spec, dur=15.0)
        self.assertNotIn("hook_sem_payoff", self.codes(fs))

    def test_sem_hook_de_tela_sem_aviso_de_payoff(self):
        fs = self.run_pf("It ended there. Everything finished cleanly today.", [(10.0, 20.0)], {}, dur=9.0)
        self.assertNotIn("hook_sem_payoff", self.codes(fs))

    def test_complete_final_without_punctuation_when_speech_stops_is_ok(self):
        fs = self.run_pf("It ended there", [(10.0, 20.0)])
        self.assertNotIn("final_incompleto", self.codes(fs))


class FromParts(unittest.TestCase):
    def test_phases_for_parts_cover_final_duration_and_validate(self):
        from factories.edit import recipe as R, resolve
        from tests.test_parts import make, parts
        idx, ws = make()
        cr = R.load("podcasts/standard")["cut_rules"]
        ps = parts()
        got = resolve.phases_for_parts(idx, ws, ps, cr, 24.0)
        self.assertEqual([g["role"] for g in got], [p["role"] for p in ps])
        self.assertAlmostEqual(got[-1]["end"], 24.0, places=2)
        self.assertEqual(PH.validate_phases(got, 24.0), [])


if __name__ == "__main__":
    unittest.main()
