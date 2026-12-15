"""Rodada guillaume: doctor avisa de git fsmonitor--daemon acumulados (puro, sem depender da máquina)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.doctor.cli import (  # noqa: E402
    FSMONITOR_IDADE_MIN_S,
    FSMONITOR_LIMITE,
    _cmd_fsmonitor_fix,
    avaliar_fsmonitor,
    selecionar_orfaos_fsmonitor,
)


class FsmonitorTests(unittest.TestCase):
    def test_acima_do_limite_avisa_com_contagem(self):
        nivel, msg = avaliar_fsmonitor(1176)
        self.assertEqual(nivel, "AVISO")
        self.assertIn("1176", msg)
        self.assertIn("fsmonitor--daemon", msg)

    def test_abaixo_do_limite_e_ok(self):
        for n in (0, 1, FSMONITOR_LIMITE):
            nivel, msg = avaliar_fsmonitor(n)
            self.assertEqual(nivel, "OK", (n, msg))
            self.assertIn(str(n), msg)

    def test_limiar_estrito_maior_que_20(self):
        self.assertEqual(avaliar_fsmonitor(FSMONITOR_LIMITE + 1)[0], "AVISO")


class SelecaoOrfaosTests(unittest.TestCase):
    """Rodada guillaume F: seleção pura p/ `doctor --fix` (dry-run por padrão)."""

    AGORA = 1_800_000_000.0

    def proc(self, pid, ppid, idade_s):
        return {"pid": pid, "ppid": ppid, "criado_ts": self.AGORA - idade_s}

    def test_seleciona_so_antigo_com_pai_morto(self):
        procs = [
            self.proc(10, 999, FSMONITOR_IDADE_MIN_S + 60),   # órfão antigo -> seleciona
            self.proc(11, 999, 60),                            # órfão jovem -> não
            self.proc(12, 10, FSMONITOR_IDADE_MIN_S + 60),     # pai vivo (pid 10) -> não
            self.proc(13, 0, FSMONITOR_IDADE_MIN_S),           # sem pai, idade mínima -> seleciona
        ]
        sel = selecionar_orfaos_fsmonitor(procs, self.AGORA)
        self.assertEqual([p["pid"] for p in sel], [10, 13])

    def test_fix_dry_run_lista_sem_parar_e_apply_para_selecionados(self):
        import io
        from argparse import Namespace
        from contextlib import redirect_stdout

        import time

        agora_real = time.time()
        procs = [{"pid": 10, "ppid": 999,
                  "criado_ts": agora_real - (FSMONITOR_IDADE_MIN_S + 60)},
                 {"pid": 11, "ppid": 999, "criado_ts": agora_real - 30}]
        parados = []
        with redirect_stdout(io.StringIO()):
            _cmd_fsmonitor_fix(Namespace(apply=False),
                               listar=lambda: procs, parar=parados.append)
        self.assertEqual(parados, [])
        with redirect_stdout(io.StringIO()) as out:
            _cmd_fsmonitor_fix(Namespace(apply=True),
                               listar=lambda: procs, parar=parados.append)
        self.assertEqual(parados, [10])
        self.assertIn("parados: 1", out.getvalue())


if __name__ == "__main__":
    unittest.main()
