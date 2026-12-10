"""Rate limiter (headers x-ratelimit-*) e integração com LLMClient/NVIDIA: transporte falso, 0 rede, sleep injetado."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.llm_budget import Budget  # noqa: E402
from core.llm_client import LLMClient  # noqa: E402
from core.rate_limiter import make_rate_limiter  # noqa: E402

CATALOG = {"nvidia/model-x": {"id": "nvidia/model-x", "pricing": {"prompt": "0", "completion": "0"}, "supported_parameters": []}}


def ok_body(txt='{"a": 1}'):
    return json.dumps({"choices": [{"message": {"content": txt}}], "model": "nvidia/model-x", "usage": {"total_tokens": 3}}).encode()


class TestLimiter(unittest.TestCase):
    def setUp(self):
        self.sleeps = []
        self.rl = make_rate_limiter("nvidia", threshold=2, jitter_range=(0, 0), sleep_fn=self.sleeps.append)

    def test_sem_headers_nao_trava(self):
        for _ in range(5):
            self.rl.before_request()
            self.rl.after_response({})                 # NVIDIA sem x-ratelimit-*: nunca esperar
        self.assertEqual(self.sleeps, [])
        self.assertFalse(self.rl.is_waiting())

    def test_headers_validos_pausa_no_limiar(self):
        self.rl.after_response({"x-ratelimit-remaining-requests": "4", "x-ratelimit-reset": "30"})
        self.rl.before_request()                       # 4 -> 3
        self.rl.before_request()                       # 3 -> 2
        self.assertEqual(self.sleeps, [])
        self.rl.before_request()                       # tokens=2 <= threshold: espera o refill
        self.assertEqual(len(self.sleeps), 1)
        self.assertTrue(28 <= self.sleeps[0] <= 31)

    def test_reset_como_timestamp_unix(self):
        self.rl.after_response({"x-ratelimit-remaining-requests": "10", "x-ratelimit-reset": str(int(time.time()) + 20)})
        self.assertTrue(18 <= self.rl.snapshot().reset_in_seconds <= 21)

    def test_headers_lixo_nao_travam(self):
        self.rl.after_response({"x-ratelimit-remaining-requests": "abc", "x-ratelimit-reset": "xx"})
        self.rl.before_request()
        self.assertEqual(self.sleeps, [])

    def test_reset_manual(self):
        self.rl.after_response({"x-ratelimit-remaining-requests": "1", "x-ratelimit-reset": "30"})
        self.rl.reset()
        self.rl.before_request()
        self.assertEqual(self.sleeps, [])


class TestClientNvidia(unittest.TestCase):
    def mk(self, transport, rl=None, **kw):
        d = tempfile.mkdtemp()
        return LLMClient(Path(d), CATALOG, api_key="nvapi-" + "x" * 40, base_url="https://integrate.api.nvidia.com/v1", transport=transport,
                         budget=Budget(Path(d), session_limit=50, rpm=1000), sleep=lambda s: None, only_free=False, provider="nvidia",
                         rate_limiter=rl, **kw)

    def call(self, c):
        return c.complete(model="nvidia/model-x", prompt_id="t", prompt_sha1="0", system="s", user="u", use_cache=False)

    def test_nvidia_nao_exige_free_nem_manda_campo_provider(self):
        seen = []

        def tr(method, url, headers, body, timeout):
            seen.append((url, json.loads(body)))
            return 200, {}, ok_body()
        r = self.call(self.mk(tr))
        self.assertEqual(r.data, {"a": 1})
        self.assertTrue(seen[0][0].startswith("https://integrate.api.nvidia.com"))
        self.assertNotIn("provider", seen[0][1])

    def test_429_com_retry_e_limiter_alimentado(self):
        sleeps, calls = [], []
        rl = make_rate_limiter("nvidia", jitter_range=(0, 0), sleep_fn=sleeps.append)

        def tr(method, url, headers, body, timeout):
            calls.append(1)
            if len(calls) == 1:
                return 429, {"Retry-After": "1", "x-ratelimit-remaining-requests": "30", "x-ratelimit-reset": "10"}, b'{"error": {"message": "slow down"}}'
            return 200, {"x-ratelimit-remaining-requests": "29", "x-ratelimit-reset": "9"}, ok_body()
        c = self.mk(tr, rl)
        r = self.call(c)
        self.assertEqual((r.requests_rede, len(calls)), (2, 2))
        self.assertEqual(rl.snapshot().capacity, 29)

    def test_chave_nunca_vaza_no_erro(self):
        def tr(method, url, headers, body, timeout):
            return 500, {}, b"boom nvapi-" + b"x" * 40
        c = self.mk(tr, max_retries=0)
        with self.assertRaises(Exception) as cm:
            self.call(c)
        self.assertNotIn("x" * 40, str(cm.exception))


class TestCadeiaEnxuta(unittest.TestCase):
    """F8.2: timeout 120 s, cadeia de no máximo 2 modelos, sem passada temperature=0, 1 reparo, circuit breaker só em memória."""

    def mk(self, transport, d=None):
        d = d or tempfile.mkdtemp()
        cat = {m: {"id": m, "pricing": {"prompt": "0", "completion": "0"}, "supported_parameters": []} for m in ("nvidia/a", "nvidia/b", "nvidia/c")}
        return LLMClient(Path(d), cat, api_key="nvapi-" + "x" * 40, transport=transport, budget=Budget(Path(d), session_limit=50, rpm=1000),
                         sleep=lambda s: None, only_free=False, provider="nvidia", max_retries=0)

    def test_timeout_padrao_120(self):
        import inspect
        from core import llm_setup
        self.assertEqual(inspect.signature(llm_setup.make_client).parameters["timeout"].default, 120.0)
        self.assertEqual(self.mk(lambda *a: (200, {}, ok_body())).timeout, 120.0)

    def test_no_maximo_2_modelos_e_sem_passada_temperature_0(self):
        vistos = []

        def tr(method, url, headers, body, timeout):
            doc = json.loads(body)
            vistos.append((doc["model"], doc.get("temperature")))
            return 500, {}, b'{"error": {"message": "boom"}}'
        c = self.mk(tr)
        with self.assertRaises(Exception):
            c.complete_chain(["nvidia/a", "nvidia/b", "nvidia/c"], prompt_id="t", prompt_sha1="0", system="s", user="u", use_cache=False)
        self.assertEqual([m for m, _ in vistos], ["nvidia/a", "nvidia/b"])                 # 2 modelos, uma passada só
        self.assertNotIn(0, [t for _, t in vistos])

    def test_um_reparo_so(self):
        from core import llm_client
        self.assertEqual(llm_client.MAX_REPAIRS, 1)
        chamadas = []

        def tr(method, url, headers, body, timeout):
            chamadas.append(1)
            return 200, {}, ok_body("nao e json")
        c = self.mk(tr)
        with self.assertRaises(Exception):
            c.complete(model="nvidia/a", prompt_id="t", prompt_sha1="0", system="s", user="u", use_cache=False)
        self.assertEqual(len(chamadas), 2)                                                   # 1 chamada + 1 reparo

    def test_circuit_breaker_nao_grava_em_disco(self):
        d = tempfile.mkdtemp()
        c = self.mk(lambda *a: (500, {}, b"{}"), d)
        for _ in range(3):
            with self.assertRaises(Exception):
                c.complete(model="nvidia/a", prompt_id="t", prompt_sha1="0", system="s", user="u", use_cache=False)
        self.assertFalse(c._check_circuit_breaker("nvidia/a"))                               # banido na memória
        self.assertEqual(list(Path(d).rglob("circuit_breaker*")), [])                        # nada em disco


if __name__ == "__main__":
    unittest.main()
