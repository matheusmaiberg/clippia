"""F0 (PRD broll-planejador): caracterização dos dois planejadores atuais lado a lado.

Planejador A = `broll_plan.pontos` (o do plano `broll.md`); B = `broll_slots.plan/select`
(o do pré-voo). Cada teste nomeia um eixo da matriz §7.2 do PRD e fixa a saída ATUAL dos
dois — a F2 troca B pelo planejador único e estes testes passam a fixar a semântica da matriz.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import broll_plan as BP, broll_slots as BS  # noqa: E402
from factories.edit.timeline import Timeline  # noqa: E402

R5 = {"broll": {"enabled": True, "cada_s": 5.0, "max_s": 2.0, "spacing_s": 3.0, "density_cap_s": 5.0}}
R17 = {"broll": {"enabled": True, "cada_s": 17.0, "max_s": 2.0, "spacing_s": 3.0, "density_cap_s": 5.0}}


def _words(spec):
    return [{"w": " " + t, "s": float(s), "e": float(s) + 0.4, "p": 1.0} for t, s in spec]


def _fala(n=40, termos=None):
    termos = termos or {}
    return _words([(termos.get(t, "blah"), t) for t in range(n)])


def _a(ws, recipe, spec=None, dur=40.0):
    return BP.pontos(ws, Timeline([(0, dur)]), recipe, spec or {}, {})


def _b(ws, recipe, spec=None, dur=40.0):
    return BS.plan(ws, Timeline([(0, dur)]), {}, recipe, spec or {})


CONCRETO = {4: "belt", 10: "knockout", 16: "champion", 22: "arena", 28: "gymnasium", 34: "trophy"}


class EixosAB(unittest.TestCase):
    def test_eixo_cada_5_vs_17(self):
        ws = _fala(termos=CONCRETO)
        a5, a17 = _a(ws, R5), _a(ws, R17)
        self.assertEqual(len(a5["pontos"]), 6)                      # cadência de 5 s ao longo de 40 s
        self.assertLess(len(a17["pontos"]), len(a5["pontos"]))      # cadência 17 espaça mais
        self.assertEqual(a17["pontos"][0]["palavra"], "knockout")   # A pontua pela palavra mais concreta da janela
        b5, b17 = _b(ws, R5), _b(ws, R17)
        self.assertTrue(any(c["tipo"] == "lacuna" for c in b5["slots"]))    # B só enxerga o léxico (belt/knockout/champion)
        self.assertEqual([c["termo"] for c in b5["slots"] if c["janela"]], ["belt", "knockout", "champion"])
        self.assertTrue(any(c["tipo"] == "lacuna" for c in b17["slots"]))

    def test_eixo_phases_hook_cold_open(self):
        ws = _fala(termos={2: "belt", 10: "knockout", 16: "champion", 22: "arena", 28: "gymnasium"})
        spec = {"phases": [{"role": "hook", "end": 8.0}]}
        a = _a(ws, R5, spec)
        self.assertIn("gancho até 8.0s deixa o 1º B-roll depois de 5s", a["avisos"][0])   # A conhece o cold open (e clampa, ver eixo gancho)
        self.assertLess(a["gancho_s"], 8.0)
        b = _b(ws, R5, spec)
        self.assertEqual(b["slots"][0]["janela"][0], 1.8)           # B ignora `phases`: slot dentro do cold open

    def test_eixo_spec_broll_manual_existente(self):
        ws = _fala(termos=CONCRETO)
        spec = {"broll": [{"file": "x.mp4", "start": 5.0, "end": 7.0, "src_start": 0}]}
        a = _a(ws, R5, spec)
        self.assertEqual(len(a["pontos"]), 6)                       # A ignora o B-roll manual do spec
        self.assertEqual(a["pontos"][0]["inicio"], 3.8)             # ...e planeja por cima (janela 3.8-5.8 encosta no manual)
        b = _b(ws, R5, spec)
        self.assertTrue(all(c["tipo"] == "lacuna" for c in b["slots"]))   # B conta o manual na cobertura/espaçamento

    def test_eixo_sem_palavra_concreta(self):
        ws = _words([(["the", "and", "you", "are"][t % 4], t) for t in range(40)])
        a = _a(ws, R5)
        self.assertGreaterEqual(len(a["pontos"]), 5)                # A usa a palavra menos ruim como âncora
        self.assertTrue(any("âncora fraca" in x for x in a["avisos"]))
        b = _b(ws, R5)
        self.assertTrue(all(c["tipo"] == "lacuna" for c in b["slots"]))   # B para na sentinela `lacuna`

    def test_eixo_gancho_maior_que_cadencia(self):
        ws = _fala(termos=CONCRETO)
        recipe = {"broll": dict(R5["broll"]), "hook": {"enabled": True, "start_s": 0.0, "duration_s": 8.0, "fade_out_ms": 0}}
        a = _a(ws, recipe)
        self.assertAlmostEqual(a["gancho_s"], 5.0 - 1.2 - 0.1)      # A clampa o gancho à cadência (teto cada-min-0.1)
        self.assertTrue(any("gancho até 8.0s" in x for x in a["avisos"]))
        self.assertGreaterEqual(a["pontos"][0]["inicio"], a["gancho_s"])
        b = _b(ws, recipe)
        self.assertTrue(all(c["tipo"] == "lacuna" for c in b["slots"]))   # B não clampa: sem candidato fora do gancho de 8 s na 1ª lacuna

    def test_eixo_density_cap_eh_soft_em_b_e_ignorado_em_a(self):
        ws = _fala(termos=CONCRETO)
        recipe = {"broll": {"enabled": True, "cada_s": 5.0, "max_s": 2.0, "spacing_s": 3.0, "density_cap_s": 20.0}}
        a = _a(ws, recipe)
        self.assertEqual(len(a["pontos"]), 6)                       # A ignora density_cap_s (cap de B seria 2)
        b = _b(ws, recipe)
        self.assertGreater(len([c for c in b["slots"] if c["janela"]]), 2)   # B: o cap só limita a fase de bônus, não a cobertura


class Q3Overrides(unittest.TestCase):
    """Hipótese R2 do PRD: reexecução carrega a receita com `spec.overrides` (make.py:517);
    o caminho novo via `spec_fn`/`montar_spec` não (:532 / montar.py:135)."""

    def test_q3_mecanismo_recipe_load_aplica_overrides_de_broll(self):
        from factories.edit import recipe as R
        base = R.load("podcasts/cheio/limpa")
        self.assertEqual(BS.params(base)["gap_max_s"], 5.0)
        com_ov = R.load("podcasts/cheio/limpa", {"broll": {"cada_s": 17.0}})
        self.assertEqual(BS.params(com_ov)["gap_max_s"], 17.0)      # o mecanismo existe: overrides mudam o `broll.enabled`/cadência efetivos

    def test_q3_spec_novo_nao_carrega_overrides(self):
        from tests.test_swarm_make_simple_plus import Base
        probe = Base(methodName="run")
        probe.setUpClass()
        try:
            probe.setUp()
            out, _ = probe.rodar()
            from core.cliplayout import read_spec
            spec = read_spec(Path(out[0]["spec"]))
            self.assertNotIn("overrides", spec)                     # spec fresco (montar_spec) nunca grava `overrides`
            md = Path(out[0]["broll_md"]).read_text(encoding="utf-8")
            self.assertIn("cadência: até 5 s", md)                   # cadência da receita base no caminho novo
        finally:
            probe.tearDown()
            probe.tearDownClass()


if __name__ == "__main__":
    unittest.main()
