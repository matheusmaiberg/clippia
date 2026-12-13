"""Gancho dos 3 s: os nomes de `policy.falantes` contam como sujeito (regressão do caso C22/Ryan Serhant)."""
from types import SimpleNamespace
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import preflight, scorecard  # noqa: E402


def W(txt: str, step: float = 0.3, t0: float = 0.0) -> list[dict]:
    return [{"w": " " + w, "s": t0 + i * step, "e": t0 + i * step + step * 0.8, "p": 1} for i, w in enumerate(txt.split())]


FALA = "I have to pay you to not work."
TELA = ["RYAN SERHANT", "ON BEING A BOSS"]
POLICY = SimpleNamespace(falantes=("RYAN SERHANT",))


class GanchoSujeito(unittest.TestCase):
    def test_tela_nomeia_convidado_da_policy_sem_gancho_sem_sujeito(self):
        fs = preflight.hook_findings(W(FALA), TELA, {}, policy=POLICY)
        self.assertNotIn("gancho_sem_sujeito", {f["codigo"] for f in fs})
        self.assertIn("sujeito_tela", scorecard.hook_features(FALA + " " + " ".join(TELA[:2]), TELA, {}, policy=POLICY))

    def test_sem_tela_e_sem_policy_continua_acusando(self):
        fs = preflight.hook_findings(W(FALA), [], {})
        self.assertIn("gancho_sem_sujeito", {f["codigo"] for f in fs})

    def test_nome_da_policy_na_fala_conta_como_sujeito_falado(self):
        self.assertIn("sujeito_falado", scorecard.hook_features("Ryan Serhant said yes", [], {}, policy=POLICY))
        fs = preflight.hook_findings(W("Ryan Serhant said yes"), [], {}, policy=POLICY)
        self.assertNotIn("gancho_sem_sujeito", {f["codigo"] for f in fs})


if __name__ == "__main__":
    unittest.main()
