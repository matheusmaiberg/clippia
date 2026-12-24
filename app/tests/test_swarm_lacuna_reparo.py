"""Lacuna: falha objetiva de um momento do modelo (unidade repetida, gancho longo, fora da faixa) é consertada por código ou vira risco; nunca descarta. ZERO rede."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.contracts import UnitIndex, part_indices  # noqa: E402
from factories.agents.models import router  # noqa: E402
from factories.agents.swarm import replay, runner  # noqa: E402
from factories.agents.swarm.agentes import pool  # noqa: E402
from factories.agents.swarm.agentes.common import Ctx  # noqa: E402

A, B = 216.0, 291.0                                          # pedaço u0100..u0123 do replay


def _p(role, a, b, **kw):
    return {"role": role, "u_start": f"u{a:04d}", "u_end": f"u{b:04d}", **kw}


class ReparoLacuna(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._t = tempfile.TemporaryDirectory(prefix="reparo-")
        fx = replay.load()
        c = replay._campaign(Path(cls._t.name), fx)
        cls.idx = UnitIndex.from_doc(fx["units"])
        cls.ctx = Ctx(c, cls.idx, "replay", replay.EPISODE, None, {}, router.load_routing(), replay._params(runner.load_graph(), "pool", c))

    @classmethod
    def tearDownClass(cls):
        cls._t.cleanup()

    def _gap(self, raws, a=A, b=B):
        return pool._ingest_gap(self.ctx, raws, a, b, [], None, [])

    def test_unidade_repetida_entre_partes_vira_drop(self):
        r = {"parts": [_p("hook", 102, 102), _p("setup", 100, 107), _p("payoff", 108, 112)], "hook": "And I've always been big.", "reason": "x", "category": "historia", "title": "T"}
        ms, _ = self._gap([r])
        self.assertEqual(len(ms), 1)
        ks = [k for p in ms[0]["parts"] for k in part_indices(self.idx, p)]
        self.assertEqual(len(ks), len(set(ks)))
        self.assertIn("reparo_lacuna", ms[0]["flags"])

    def test_hook_longo_vira_momento_continuo_nunca_some(self):
        r = {"parts": [_p("hook", 103, 104), _p("setup", 105, 108), _p("payoff", 109, 112)], "hook": "You know, even when I was 15 years old", "reason": "x", "category": "historia", "title": "T"}
        ms, _ = self._gap([r])
        self.assertEqual(len(ms), 1)
        self.assertNotIn("parts", ms[0])
        self.assertTrue(ms[0]["flags"]["gancho"]["aviso"])

    def test_fora_da_faixa_e_aparado(self):
        r = {"parts": [_p("hook", 102, 102), _p("setup", 103, 112), _p("payoff", 113, 116)], "hook": "And I've always been big.", "reason": "x", "category": "historia", "title": "T"}
        ms, _ = self._gap([r], 216.0, 260.0)
        self.assertEqual(len(ms), 1)
        for p in ms[0]["parts"]:
            for k in part_indices(self.idx, p):
                self.assertLessEqual(self.idx.units[k].end, 260.0 + 1e-6)

    def test_contiguo_fora_da_faixa_e_aparado(self):
        r = {"u_start": "u0100", "u_end": "u0116", "hook": "x", "reason": "", "category": "historia", "title": "T"}
        ms, _ = self._gap([r], 216.0, 260.0)
        self.assertEqual(len(ms), 1)
        self.assertLessEqual(ms[0]["end"], 260.0 + 1e-6)

    def test_so_sem_unidade_valida_fica_de_fora(self):
        ms, st = self._gap([{"u_start": "u9998", "u_end": "u9999", "hook": "x"}, "lixo"])
        self.assertEqual(ms, [])
        self.assertEqual(st["sem_unidade"], 2)

    def test_sete_validos_trunca_em_cinco_e_conta_dois(self):
        # L2 (só observabilidade): o teto `out[:5]` continua; o que passou dele vira stats["truncados"]
        raws = [{"u_start": f"u{100 + i:04d}", "u_end": f"u{112 + i:04d}",
                 "hook": self.idx.units[100 + i].text, "reason": "", "category": "historia", "title": "T"} for i in range(7)]
        ms, st = self._gap(raws)
        self.assertEqual(len(ms), 5)
        self.assertEqual(st["truncados"], 2)

    def test_sem_truncamento_contador_zera(self):
        _ms, st = self._gap([{"u_start": "u0100", "u_end": "u0112", "hook": "So I was I looked like a nine year old.", "reason": "", "category": "historia", "title": "T"}])
        self.assertEqual(st["truncados"], 0)

    def test_ask_gap_propaga_truncados_e_pool_expoe_nas_metricas(self):
        import types as _t
        from tests.test_swarm_pool import _rodar
        raws = [{"u_start": f"u{100 + i:04d}", "u_end": f"u{112 + i:04d}",
                 "hook": self.idx.units[100 + i].text, "reason": "", "category": "historia", "title": "T"} for i in range(7)]
        ctx = _t.SimpleNamespace(c=self.ctx.c, idx=self.idx, params=self.ctx.params, episode=replay.EPISODE,
                                 ask=lambda *a, **k: _t.SimpleNamespace(data={"moments": raws}))
        gap = {"title": "Cap", "ch_idx": 0, "ch_id": "c01", "start": A, "end": B}
        dentro, erro, trunc = pool._ask_gap(ctx, gap, A, B, "texto", {}, [], None, [])
        self.assertIsNone(erro)
        self.assertEqual((len(dentro), trunc), (5, 2))
        doc, _cl, _idx = _rodar(params={"_chapters": [{"title": "tudo", "start": 0.0, "end": 1484.0}]})
        self.assertEqual(doc["metrics"]["lacuna_truncados"], 0)   # sem lacuna de LLM: chave presente, zero honesto

    def test_momento_valido_sai_sem_reparo(self):
        r = {"u_start": "u0100", "u_end": "u0112", "hook": "So I was I looked like a nine year old.", "reason": "", "category": "historia", "title": "T"}
        ms, st = self._gap([r])
        self.assertEqual((len(ms), st["reparados"], st["anotados"]), (1, 0, 0))
        self.assertNotIn("reparo_lacuna", ms[0].get("flags") or {})


if __name__ == "__main__":
    unittest.main()
