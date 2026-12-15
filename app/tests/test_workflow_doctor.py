"""Fix round 1 / Important 1: doctor do workflow resolve a receita do swarm no disco."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.workflow import doctor  # noqa: E402


class DoctorReceita(unittest.TestCase):
    def test_receita_do_swarm_existe_no_disco(self):
        achados = doctor.verificar(SimpleNamespace(cameras=None), "ep1")
        codigos = [a["codigo"] for a in achados]
        self.assertNotIn("receita_irresoluvel", codigos)


if __name__ == "__main__":
    unittest.main()
