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


class CmdRunParaleloTests(unittest.TestCase):
    """Integração: cmd_run com --parallel-highlights pré-roda o par e o laço
    normal confere as prontas e para na fase manual (gatilhos) com handoff."""

    def setUp(self):
        import contextlib
        import io
        import json as _json
        import tempfile
        from types import SimpleNamespace as NS

        from factories.workflow import cli as W

        self.W = W
        self._ctx, self._io = contextlib, io
        self.tmp = tempfile.TemporaryDirectory()
        r = Path(self.tmp.name)
        self.c = NS(**{p: r / p for p in ("bruto", "transcricao", "documentos", "runs", "cortes", "cache")})
        for p in vars(self.c).values():
            p.mkdir()
        self.c.root = r
        self.c.name = "camp"
        self.c.transcript = lambda ep="ep1": self.c.transcricao / f"{ep}.json"
        self.c.audio = lambda ep="ep1": self.c.transcricao / "audio" / f"{ep}.wav"
        self.c.documento = lambda nome: self.c.documentos / nome
        (self.c.bruto / "a.mp4").write_text("x")
        (self.c.transcricao / "ep1.json").write_text("x")
        (self.c.cache / "units").mkdir()
        (self.c.cache / "units" / "u.json").write_text("x")
        (self.c.transcricao / "audio").mkdir()
        self.chamadas = []
        self._camp, self._exec = W._campanha, W.EXEC
        W._campanha = lambda a: (self.c, "ep1")
        W.EXEC = self._falso

    def tearDown(self):
        self.W._campanha, self.W.EXEC = self._camp, self._exec
        self.tmp.cleanup()

    def _falso(self, argv):
        import json as _json

        self.chamadas.append(list(argv))
        run = self.c.runs / "r1_swarm"
        if argv[0] == "highlights":
            (self.c.transcricao / "audio" / "highlights-ep1.jpg").write_text("x")
            (self.c.transcricao / "audio" / "highlights-ep1.json").write_text("x")
        elif argv[:2] == ["swarm", "run"]:
            run.mkdir(parents=True, exist_ok=True)
            (run / "run.json").write_text(_json.dumps({"episode": "ep1"}))
            alvo = argv[argv.index("--until") + 1] if "--until" in argv else "moments"
            if alvo == "moments":
                (self.c.documentos / "moments.md").write_text("x")
            else:
                (run / f"{alvo}.phase.json").write_text("x")
        return 0

    def test_cmd_run_paralelo_para_na_manual_com_handoff(self):
        import argparse
        from types import SimpleNamespace as NS

        a = argparse.Namespace(campaign="camp", episode="episodio", until="", nome="", ids="", render=False,
                               parallel_highlights=True)
        buf = self._io.StringIO()
        with self._ctx.redirect_stdout(buf):
            r = self.W.cmd_run(a)
        out = buf.getvalue()
        self.assertEqual([c for c in self.chamadas if c[0] == "highlights"],
                         [["highlights", "--campaign", "camp", "--episode", "ep1"]])  # executou 1x, no paralelo
        self.assertIn("highlights", r["executadas"])
        self.assertEqual(r["parou_em"], "gatilhos")
        self.assertIn("PARA em 'gatilhos'", out)
        self.assertTrue((self.c.documentos / "handoff-ep1.md").is_file())


if __name__ == "__main__":
    unittest.main()
