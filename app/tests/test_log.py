"""Logger centralizado: eventos por comando, redação de segredos e no-op sem contexto."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import log as clog  # noqa: E402


class TestLog(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Path(self.tmp.name) / "clip.jsonl"

    def le(self):
        return [json.loads(x) for x in self.p.read_text(encoding="utf-8").splitlines()]

    def test_eventos_e_fechamento(self):
        with clog.command_log("clip", self.p):
            clog.step("spec montado", clip="C02", trechos=3)
            clog.warn("corte em fala", codigo="emenda_em_fala")
            clog.metric("dur_s", 41.7)
            clog.artifact("cuts/C02/clip.json")
        rs = self.le()
        self.assertEqual([r["level"] for r in rs], ["STEP", "WARN", "METRICA", "ARQUIVO", "FIM"])
        self.assertEqual(rs[-1]["status"], "ok")
        self.assertTrue(all(r["cmd"] == "clip" and "ts" in r and "t_s" in r for r in rs))
        self.assertEqual(rs[1]["codigo"], "emenda_em_fala")
        self.assertEqual(rs[2]["valor"], 41.7)

    def test_redacao_de_segredos(self):
        with clog.command_log("llm", self.p):
            clog.info("chamada", OPENROUTER_API_KEY="sk-abc123", texto="Authorization: Bearer xyz")
        rs = self.le()
        self.assertEqual(rs[0]["OPENROUTER_API_KEY"], "***")
        self.assertNotIn("xyz", json.dumps(rs))
        self.assertIn("Authorization=***", rs[0]["texto"])

    def test_sem_contexto_e_no_op(self):
        clog.step("nada", x=1)          # não levanta
        clog.finish("ok")
        self.assertFalse(self.p.exists())

    def test_fim_explicito_nao_duplica(self):
        with clog.command_log("clip", self.p):
            clog.step("a")
            clog.finish("erro")
        rs = self.le()
        self.assertEqual(sum(r["level"] == "FIM" for r in rs), 1)
        self.assertEqual(rs[-1]["status"], "erro")


if __name__ == "__main__":
    unittest.main()
