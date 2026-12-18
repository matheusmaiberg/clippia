"""Contrato de `swarm.cli._fail` (bugfix PLE0704): SystemExit deve propagar, não virar RuntimeError."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.agents.swarm import cli  # noqa: E402


class FailTests(unittest.TestCase):
    def test_fail_propagates_system_exit_code(self):
        with self.assertRaises(SystemExit) as ctx:
            cli._fail(SystemExit(2), "k")
        self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
