"""Preflight: sinal de promessa/viewer (AVISO por padrão, não bloqueia)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import preflight  # noqa: E402


class ViewerPromisePreflight(unittest.TestCase):
    def test_abertura_vaga_vira_aviso(self):
        spec = {"hook": ["This is something crazy"]}
        script = [
            {"t": 0.0, "speaker": "?", "text": "This is something they could do.", "words": []},
            {"t": 2.0, "speaker": "?", "text": "He said it was wild.", "words": []},
        ]
        fs = preflight.viewer_promise_findings(spec, script, hook_text="This is something they could do.")
        self.assertTrue(fs)
        self.assertTrue(all(f["nivel"] == "AVISO" for f in fs))
        codigos = {f["codigo"] for f in fs}
        self.assertTrue(codigos & {"promessa_sem_ancora_concreta", "promessa_deictico_sem_referente", "promessa_pronome_orfao"})

    def test_abertura_concreta_nao_gera_aviso(self):
        spec = {"hook": ["Mike Tyson bit Evander Holyfield's ear"]}
        script = [
            {"t": 0.0, "speaker": "A", "text": "Mike Tyson bit Evander Holyfield's ear in the third round.", "words": []},
            {"t": 4.0, "speaker": "A", "text": "The fight stopped right there.", "words": []},
        ]
        fs = preflight.viewer_promise_findings(spec, script, hook_text="Mike Tyson bit Evander Holyfield's ear in the third round.")
        codigos = {f["codigo"] for f in fs}
        self.assertFalse(codigos & {"promessa_sem_ancora_concreta", "promessa_pronome_orfao", "promessa_deictico_sem_referente", "promessa_abertura_host", "promessa_cta", "promessa_abertura_vazia"})

    def test_host_abertura_vira_aviso_nao_erro(self):
        spec = {"hook": ["Welcome back to the show"]}
        script = [{"t": 0.0, "speaker": "HOST", "text": "Welcome back to the show today.", "words": []}]
        fs = preflight.viewer_promise_findings(spec, script, hook_text="Welcome back to the show today.")
        self.assertTrue(any(f["codigo"] == "promessa_abertura_host" for f in fs))
        self.assertTrue(all(f["nivel"] == "AVISO" for f in fs))

    def test_sem_abertura_nem_overlay_nao_quebra(self):
        self.assertEqual(preflight.viewer_promise_findings({"hook": []}, [], hook_text=""), [])

    def test_overlay_usado_como_fallback(self):
        spec = {"hook": ["This is crazy"]}
        script = [{"t": 0.0, "speaker": "A", "text": "ok", "words": []}]
        fs = preflight.viewer_promise_findings(spec, script, hook_text="")
        self.assertIsInstance(fs, list)


if __name__ == "__main__":
    unittest.main()
