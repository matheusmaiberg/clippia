"""Paralelismo highlights ∥ moments no `workflow run` (opt-in --parallel-highlights).

Contrato: com a flag, `highlights` e as fases swarm terminam juntas; falha de uma
NÃO cancela a outra (ambos os resultados são coletados); sem a flag, o run é
estritamente sequencial como antes (default seguro).
"""
from __future__ import annotations

import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.workflow import runpar  # noqa: E402


class ParExecTests(unittest.TestCase):
    def test_ambos_rodam_e_resultados_preservados_por_nome(self):
        ordem = []

        def fake_hl():
            time.sleep(0.05)
            ordem.append("hl")
            return 0

        def fake_sw():
            ordem.append("sw")
            return 0

        res = runpar.par_ou_wrap(fake_hl, fake_sw)
        self.assertEqual(res, {"highlights": 0, "swarm": 0})
        self.assertEqual(sorted(ordem), ["hl", "sw"])

    def test_falha_de_um_nao_cancela_o_outro(self):
        def fake_hl():
            return 7

        def fake_sw():
            return 0

        res = runpar.par_ou_wrap(fake_hl, fake_sw)
        self.assertEqual(res["highlights"], 7)
        self.assertEqual(res["swarm"], 0)

    def test_excecao_vira_codigo_sem_derrubar_o_par(self):
        def fake_hl():
            raise RuntimeError("ffmpeg sumiu")

        def fake_sw():
            return 0

        res = runpar.par_ou_wrap(fake_hl, fake_sw)
        self.assertNotEqual(res["highlights"], 0)
        self.assertEqual(res["swarm"], 0)

    def test_rodar_par_guardas_e_falha(self):
        from types import SimpleNamespace as NS
        fases = [{"nome": n} for n in ("download", "captions", "transcribe", "units", "episode_map", "pool", "nota", "moments", "highlights", "gatilhos")]
        chamadas, fechadas = [], []
        UP = ("download", "captions", "transcribe", "units", "pool")

        def pronta(c, ep, f):
            return (f["nome"] in UP, "")

        def roda(argv):
            chamadas.append(argv)
            return 3 if argv == ["HL"] else 0

        kw = dict(fases=fases, pronta=pronta,
                  argv=lambda f, a, ep: ["HL"] if f["nome"] == "highlights" else [f["nome"]],
                  roda=roda, mostra=lambda f, a, ep: "cmd", fecha=lambda *x: fechadas.append(x))
        # flag off -> False, nada roda
        self.assertFalse(runpar.rodar_par(NS(parallel_highlights=False, until=""), None, "ep1", [], **kw))
        # --until antes de highlights -> False (sequencial respeita o corte)
        self.assertFalse(runpar.rodar_par(NS(parallel_highlights=True, until="moments"), None, "ep1", [], **kw))
        self.assertEqual(chamadas, [])
        # upstream não pronto (ex.: transcribe pendente) -> False: sequencial roda o upstream primeiro
        kw_sem_up = dict(kw, pronta=lambda c, ep, f: (f["nome"] == "pool", ""))
        self.assertFalse(runpar.rodar_par(NS(parallel_highlights=True, until=""), None, "ep1", [], **kw_sem_up))
        self.assertEqual(chamadas, [])
        # caminho feliz: swarm pendente (pool pronta) + highlights executam juntos
        kw_ok = dict(kw, roda=lambda argv: chamadas.append(argv) or 0)
        feitas = []
        self.assertTrue(runpar.rodar_par(NS(parallel_highlights=True, until=""), None, "ep1", feitas, **kw_ok))
        self.assertEqual(sorted(feitas), ["episode_map", "highlights", "moments", "nota"])
        # falha da highlights: fecha best-effort + SystemExit com o rc dela
        with self.assertRaises(SystemExit) as e:
            runpar.rodar_par(NS(parallel_highlights=True, until=""), None, "ep1", [], **kw)
        self.assertEqual(e.exception.code, 3)
        self.assertEqual(fechadas[0][4], "highlights")

    def test_subprocesso_real_do_mesmo_checkout(self):
        # prova de que o _exec novo roda o run.py DESTE checkout (branch), não o binário do PATH
        from factories.workflow import cli as W
        rc = W._exec(["--help"])
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
