"""`clippia --help` completo: nenhum comando registrado some do índice.

Contrato: todo comando descoberto pelo registry (exceto o núcleo `test`,
que tem linha própria) aparece no índice do help raiz — incluindo os antes
ocultos (transcribe/units/download-episode/...) e os novos
(highlights/handoff-ep). Se um comando novo for registrado e esquecido no
help, este teste quebra.
"""
from __future__ import annotations

import unittest

from cli import main as climain
from cli import registry


class HelpCompletoTests(unittest.TestCase):
    def test_todos_registrados_aparecem_no_indice(self):
        p = climain.build_parser()
        help_text = p.format_help()
        registrados = set()
        import argparse as _ap
        probe = _ap.ArgumentParser()
        sub = probe.add_subparsers()
        donos = {}
        registry.register_all(sub, dict(climain.NUCLEO))
        registrados = set(sub.choices) | {"test"}  # núcleo da NUCLEO é só "test"
        for cmd in sorted(registrados):
            with self.subTest(cmd=cmd):
                self.assertIn(f"  {cmd}", help_text)

    def test_ocultos_estao_vazios(self):
        self.assertEqual(climain.OCULTOS, set())

    def test_comandos_novos_visiveis(self):
        p = climain.build_parser()
        help_text = p.format_help()
        for cmd in ("highlights", "transcribe", "units", "download-episode"):
            self.assertIn(f"  {cmd}", help_text)
        # handoff-ep é subcomando de workflow: visível no --help do workflow
        import contextlib, io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                p.parse_args(["workflow", "--help"])
            except SystemExit:
                pass
        self.assertIn("handoff-ep", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
