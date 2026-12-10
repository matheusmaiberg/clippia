"""Log central das chamadas LLM: UM evento por chamada (também em threads), tokens separados, cache, erro/timeout e resumo por fase/modelo no FIM. Cliente falso, 0 rede."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import log as clog  # noqa: E402
from core.llm_budget import Budget  # noqa: E402
from core.llm_client import LLMClient  # noqa: E402

M1, M2 = "nvidia/model-x", "nvidia/model-y"
CATALOG = {m: {"id": m, "pricing": {"prompt": "0", "completion": "0"}, "supported_parameters": []} for m in (M1, M2)}


def _body(model, pt, ct):
    return json.dumps({"choices": [{"message": {"content": '{"ok": 1}'}}], "model": model,
                       "usage": {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": pt + ct}}).encode()


class LogLLM(unittest.TestCase):
    def _cliente(self, transport):
        d = tempfile.mkdtemp()
        return LLMClient(Path(d), CATALOG, api_key="nvapi-" + "x" * 40, base_url="https://integrate.api.nvidia.com/v1", transport=transport,
                         budget=Budget(Path(d), session_limit=50, rpm=1000), sleep=lambda s: None, only_free=False, provider="nvidia", max_retries=0)

    def _eventos(self, path):
        return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines()]

    def test_todas_as_chamadas_em_threads_logam_com_tokens_separados(self):
        def tr(method, url, headers, body, timeout):
            return 200, {}, _body(json.loads(body)["model"], 100, 25)
        cl = self._cliente(tr)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "swarm.jsonl"
            with clog.command_log("swarm", path):
                with clog.fase("nota"):
                    with ThreadPoolExecutor(max_workers=3) as ex:
                        futs = [clog.submit(ex, cl.complete_chain, [M1], prompt_id=f"nota_v1", prompt_sha1="0", system="s", user=f"u{i}") for i in range(6)]
                        [f.result() for f in futs]
                    cl.complete_chain([M1], prompt_id="nota_v1", prompt_sha1="0", system="s", user="u0")       # repetida: cache
            ev = self._eventos(path)
        calls = [e for e in ev if e["msg"] == "llm_call"]
        self.assertEqual(len(calls), 7)
        for e in calls:
            self.assertEqual((e["model"], e["prompt_id"], e["fase"]), (M1, "nota_v1", "nota"))
            self.assertEqual((e["prompt_tokens"], e["completion_tokens"], e["total_tokens"]), (100, 25, 125))
            self.assertIn("latency_s", e)
            self.assertEqual(e["tentativa"], 1)
        self.assertEqual(sum(1 for e in calls if e["cache_hit"]), 1)
        fim = next(e for e in ev if e["level"] == "FIM")
        self.assertEqual((fim["llm_chamadas"], fim["llm_cache_hits"], fim["llm_erros"], fim["llm_total_tokens"]), (7, 1, 0, 875))
        resumo = [e for e in ev if e["msg"].startswith("llm resumo")]
        self.assertEqual(len(resumo), 1)
        self.assertEqual((resumo[0]["fase"], resumo[0]["model"], resumo[0]["chamadas"], resumo[0]["prompt_tokens"]), ("nota", M1, 7, 700))
        self.assertLess(ev.index(resumo[0]), ev.index(fim))

    def test_sem_submit_o_contexto_se_perde_na_thread(self):
        """Documenta o bug da G10: `ex.submit` cru não leva o logger para a thread."""
        cl = self._cliente(lambda *a: (200, {}, _body(M1, 1, 1)))
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "x.jsonl"
            with clog.command_log("swarm", path):
                with ThreadPoolExecutor(max_workers=1) as ex:
                    ex.submit(cl.complete_chain, [M1], prompt_id="p_v1", prompt_sha1="0", system="s", user="u").result()
            ev = self._eventos(path)
        self.assertFalse([e for e in ev if e["msg"] == "llm_call"])

    def test_erro_timeout_e_fallback_com_tentativa(self):
        def tr(method, url, headers, body, timeout):
            if json.loads(body)["model"] == M1:
                raise TimeoutError("timed out")
            return 200, {}, _body(M2, 10, 5)
        cl = self._cliente(tr)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "x.jsonl"
            with clog.command_log("swarm", path):
                with clog.fase("pool"):
                    res, trail = cl.complete_chain([M1, M2], prompt_id="moment_finder_v4", prompt_sha1="0", system="s", user="u")
            ev = self._eventos(path)
        self.assertEqual(res.model, M2)
        err = next(e for e in ev if e["level"] == "ERROR")
        self.assertEqual((err["model"], err["tentativa"], err["timeout"]), (M1, 1, True))
        ok = next(e for e in ev if e["msg"] == "llm_call")
        self.assertEqual((ok["model"], ok["tentativa"], ok["total_tokens"]), (M2, 2, 15))
        fim = next(e for e in ev if e["level"] == "FIM")
        self.assertEqual((fim["llm_chamadas"], fim["llm_erros"]), (2, 1))

    def test_contadores_de_tokens_nao_sao_mascarados(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "x.jsonl"
            with clog.command_log("t", path) as lg:
                lg.event("INFO", "x", prompt_tokens=5, api_key="abc")
            e = self._eventos(path)[0]
        self.assertEqual((e["prompt_tokens"], e["api_key"]), (5, "***"))


if __name__ == "__main__":
    unittest.main()
