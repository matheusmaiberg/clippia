"""Fix round 1 / Important 2: freeze do render valida o spec estrito antes de gravar."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import render as RD  # noqa: E402

SPEC_OK = {"schema": "clip/1", "id": "C01", "recipe": "podcasts/cheio", "segments": [[1.0, 2.0]]}


class FreezeValidacao(unittest.TestCase):
    def test_spec_valido_passa(self):
        RD._validar_spec_freeze(dict(SPEC_OK))

    def test_chave_desconhecida_bloqueia_o_freeze(self):
        with self.assertRaises(SystemExit) as cm:
            RD._validar_spec_freeze({**SPEC_OK, "chave_inventada": 1})
        self.assertIn("$.chave_inventada", str(cm.exception))

    def test_obrigatorio_ausente_bloqueia_o_freeze(self):
        spec = {k: v for k, v in SPEC_OK.items() if k != "segments"}
        with self.assertRaises(SystemExit) as cm:
            RD._validar_spec_freeze(spec)
        self.assertIn("$.segments", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
