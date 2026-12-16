"""F0/F2 (PRD broll-planejador): os 5 eixos da matriz §7.2, agora sobre o planejador único.

A F0 fixou a divergência A (`broll_plan.pontos`) × B (`broll_slots.plan/select`); a F2 removeu B
e estes testes fixam, por eixo, a semântica escolhida na matriz (base A + `existing`/`density_cap`
de B + `repeat_penalty`). A suíte `test_broll_planner` cobre os primitivos e casos extras.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import broll_planner as PL  # noqa: E402
from factories.edit import broll_slots as BS  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402

R5 = {"broll": {"enabled": True, "cada_s": 5.0, "max_s": 2.0, "spacing_s": 3.0, "density_cap_s": 5.0}}
R17 = {"broll": {"enabled": True, "cada_s": 17.0, "max_s": 2.0, "spacing_s": 3.0, "density_cap_s": 5.0}}


def _words(spec):
    return [{"w": " " + t, "s": float(s), "e": float(s) + 0.4, "p": 1.0} for t, s in spec]


def _fala(n=40, termos=None):
    termos = termos or {}
    return _words([(termos.get(t, "blah"), t) for t in range(n)])


def _p(ws, recipe, spec=None, dur=40.0):
    return PL.planejar(ws, Timeline([(0, dur)]), recipe, spec or {}, {})


CONCRETO = {4: "belt", 10: "knockout", 16: "champion", 22: "arena", 28: "gymnasium", 34: "trophy"}


class MatrizUnificada(unittest.TestCase):
    def test_eixo_cada_5_vs_17(self):
        ws = _fala(termos=CONCRETO)
        r5, r17 = _p(ws, R5), _p(ws, R17)
        self.assertEqual(len(r5["pontos"]), 6)                      # cadência de 5 s ao longo de 40 s
        self.assertEqual(len(r17["pontos"]), 3)                     # cadência 17 espaça mais
        self.assertEqual(r17["pontos"][0]["palavra"], "knockout")   # palavra mais concreta da janela

    def test_eixo_phases_hook_cold_open(self):
        ws = _fala(termos={2: "belt", 10: "knockout", 16: "champion", 22: "arena", 28: "gymnasium"})
        r = _p(ws, R5, {"phases": [{"role": "hook", "end": 8.0}]})
        self.assertIn("gancho até 8.0s deixa o 1º B-roll depois de 5s", r["avisos"][0])   # vence A: cold open é zona proibida
        self.assertLess(r["gancho_s"], 8.0)                         # ...com o clamp da cadência
        self.assertGreaterEqual(r["pontos"][0]["inicio"], r["gancho_s"])

    def test_eixo_spec_broll_manual_existente(self):
        ws = _fala(termos=CONCRETO)
        r = _p(ws, R5, {"broll": [{"file": "x.mp4", "start": 5.0, "end": 7.0, "src_start": 0}]})
        for p in r["pontos"]:                                       # vence B: não planeja por cima do manual
            self.assertFalse(p["inicio"] < 7.0 and 5.0 < p["fim"], p)
        self.assertEqual(r["existentes"], [(5.0, 7.0)])

    def test_eixo_sem_palavra_concreta(self):
        ws = _words([(["the", "and", "you", "are"][t % 4], t) for t in range(40)])
        r = _p(ws, R5)
        self.assertGreaterEqual(len(r["pontos"]), 5)                # vence A: âncora fraca vira ponto...
        self.assertTrue(any("âncora fraca" in x for x in r["avisos"]))   # ...com aviso (a sentinela `lacuna` morreu)

    def test_eixo_gancho_maior_que_cadencia(self):
        ws = _fala(termos=CONCRETO)
        recipe = {"broll": dict(R5["broll"]), "hook": {"enabled": True, "start_s": 0.0, "duration_s": 8.0, "fade_out_ms": 0}}
        r = _p(ws, recipe)
        self.assertAlmostEqual(r["gancho_s"], 5.0 - 1.2 - 0.1)      # clamp de A mantido
        self.assertTrue(any("gancho até 8.0s" in x for x in r["avisos"]))
        self.assertGreaterEqual(r["pontos"][0]["inicio"], r["gancho_s"])

    def test_eixo_repeat_penalty_desempata_a_repeticao(self):
        ws = _fala(termos={5: "Jose", 6: "Benavidez", 15: "champion", 19: "Jose", 20: "Benavidez"})
        reg = {"jose": {"nomes": ["Jose Benavidez"]}}
        base = {"cada_s": 18.0, "max_s": 2.0, "spacing_s": 3.0, "density_cap_s": 5.0}
        r0 = PL.planejar(ws, Timeline([(0, 40)]), {"broll": {**base, "repeat_penalty": 0.0}}, {}, reg)
        self.assertEqual(r0["pontos"][1]["palavra"], "Jose")        # sem penalidade, repete a pessoa
        r1 = PL.planejar(ws, Timeline([(0, 40)]), {"broll": base}, {}, reg)
        self.assertEqual(r1["pontos"][1]["palavra"], "champion")    # penalidade de 20 tira a repetição da janela

    def test_eixo_density_cap_teto_duro(self):
        ws = _fala(termos=CONCRETO)
        recipe = {"broll": {"enabled": True, "cada_s": 5.0, "max_s": 2.0, "spacing_s": 3.0, "density_cap_s": 20.0}}
        r = _p(ws, recipe)
        self.assertEqual(len(r["pontos"]), 2)                       # vence B, agora duro: floor(40/20)=2 (na F0 era soft/ignorado)
        self.assertTrue(any("density_cap_s" in x for x in r["avisos"]))


class Q3Overrides(unittest.TestCase):
    """Hipótese R2 do PRD: reexecução carrega a receita com `spec.overrides` (make.py:517);
    o caminho novo via `spec_fn`/`montar_spec` não (:532 / montar.py:135)."""

    def test_q3_mecanismo_recipe_load_aplica_overrides_de_broll(self):
        from factories.edit import recipe as R
        base = R.load("podcasts/cheio/limpa")
        self.assertEqual(BS.params(base)["gap_max_s"], 5.0)
        com_ov = R.load("podcasts/cheio/limpa", {"broll": {"cada_s": 17.0}})
        self.assertEqual(BS.params(com_ov)["gap_max_s"], 17.0)      # o mecanismo existe: overrides mudam a cadência efetiva

    def test_q3_spec_novo_nao_carrega_overrides(self):
        from tests.test_swarm_make_simple_plus import Base
        probe = Base(methodName="run")
        probe.setUpClass()
        try:
            probe.setUp()
            out, _ = probe.rodar()
            from core.cliplayout import read_spec
            spec = read_spec(Path(out[0]["spec"]))
            self.assertNotIn("overrides", spec)                     # spec fresco (montar_spec) nunca grava `overrides` ⇒ os caminhos não divergem em produção
            md = Path(out[0]["broll_md"]).read_text(encoding="utf-8")
            self.assertIn("cadência: até 5 s", md)                   # cadência da receita base no caminho novo
        finally:
            probe.tearDown()
            probe.tearDownClass()


if __name__ == "__main__":
    unittest.main()
