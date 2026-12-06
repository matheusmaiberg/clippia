import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import preflight  # noqa: E402

ON = {"broll": {"enabled": True}}


class BrollTrava(unittest.TestCase):
    def test_sem_broll_e_erro(self):
        f = preflight.broll_findings({}, ON, 40.0)
        self.assertEqual([(x["nivel"], x["codigo"]) for x in f], [("ERRO", "broll_obrigatorio")])

    def test_densidade_a_cada_15s(self):
        b = [{"start": 5}]
        self.assertEqual([x["codigo"] for x in preflight.broll_findings({"broll": b}, ON, 15.0)], [])
        self.assertEqual([x["codigo"] for x in preflight.broll_findings({"broll": b}, ON, 16.0)], ["broll_densidade"])
        self.assertEqual(preflight.broll_findings({"broll": b * 4}, ON, 50.0), [])

    def test_receita_sem_broll_nao_checa(self):
        self.assertEqual(preflight.broll_findings({}, {"broll": {"enabled": False}}, 50.0), [])
        self.assertEqual(preflight.broll_findings({}, {}, 50.0), [])


if __name__ == "__main__":
    unittest.main()
