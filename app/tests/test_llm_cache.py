"""Chave do cache LLM inclui o sha1 de cada imagem (vision): imagens diferentes = keys diferentes = cache miss;
mesmos bytes = hit; sem imagens = MESMA key da fórmula antiga (sem invalidar cache em disco). Transporte falso, 0 rede."""
from __future__ import annotations

import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import llm_cache  # noqa: E402
from core.hashing import sha1_bytes, sha1_json  # noqa: E402
from core.llm_budget import Budget  # noqa: E402
from core.llm_client import LLMClient  # noqa: E402

MODEL = "nvidia/model-x"
CATALOG = {MODEL: {"id": MODEL, "pricing": {"prompt": "0", "completion": "0"}, "supported_parameters": []}}
IMG_A, IMG_B = b"\x89PNG-foto-aaaa", b"\x89PNG-foto-bbbb"


class KeyTests(unittest.TestCase):
    def test_sem_imagens_key_igual_a_formula_antiga(self):
        """Compatibilidade: sem imagens (ou image_sha1s vazio/None) o hash é exatamente o de antes — cache em disco continua válido."""
        params = {"expect_json": False, "temperature": 0.2, "max_tokens": 100}
        antiga = sha1_json({"model": MODEL, "prompt_id": "p_v1", "prompt_sha1": "abc",
                            "input": "s u", "params": params})  # "s\n\nu" normaliza para "s u"
        k = llm_cache.key(MODEL, "p_v1", "abc", "s\n\nu", params)
        self.assertEqual(k, antiga)
        self.assertEqual(llm_cache.key(MODEL, "p_v1", "abc", "s\n\nu", params, None), antiga)
        self.assertEqual(llm_cache.key(MODEL, "p_v1", "abc", "s\n\nu", params, []), antiga)

    def test_imagens_diferentes_keys_diferentes_mesma_imagem_mesma_key(self):
        base = dict(model=MODEL, prompt_id="vision_check_v1", prompt_sha1="abc", entrada="descreva a imagem", params={})
        k_sem = llm_cache.key(**base)
        k_a = llm_cache.key(**base, image_sha1s=[sha1_bytes(IMG_A)])
        k_b = llm_cache.key(**base, image_sha1s=[sha1_bytes(IMG_B)])
        self.assertNotEqual(k_a, k_b)                       # imagens diferentes -> keys diferentes
        self.assertNotEqual(k_a, k_sem)                     # com imagem != sem imagem
        self.assertEqual(k_a, llm_cache.key(**base, image_sha1s=[sha1_bytes(IMG_A)]))  # mesmos bytes -> mesma key
        # ordem das imagens importa (o payload muda de ordem)
        k_ab = llm_cache.key(**base, image_sha1s=[sha1_bytes(IMG_A), sha1_bytes(IMG_B)])
        k_ba = llm_cache.key(**base, image_sha1s=[sha1_bytes(IMG_B), sha1_bytes(IMG_A)])
        self.assertNotEqual(k_ab, k_ba)
        self.assertNotEqual(k_ab, k_a)


def _cliente(transport, d: str) -> LLMClient:
    return LLMClient(Path(d), CATALOG, api_key="nvapi-" + "x" * 40, base_url="https://integrate.api.nvidia.com/v1",
                     transport=transport, budget=Budget(Path(d), session_limit=100, rpm=1000),
                     sleep=lambda s: None, only_free=False, provider="nvidia", max_retries=0)


def _transport_visao(calls: list) -> object:
    """Devolve o sha1 da primeira imagem do payload: dá para saber de QUAL imagem veio a resposta."""
    def tr(method, url, headers, body, timeout):
        calls.append(body)
        content = json.loads(body)["messages"][1]["content"]
        imgs = [p["image_url"]["url"] for p in content if isinstance(p, dict) and p.get("type") == "image_url"]
        sha = sha1_bytes(base64.b64decode(imgs[0].split("base64,", 1)[1])) if imgs else "sem-imagem"
        return 200, {}, json.dumps({"choices": [{"message": {"content": sha}}], "model": MODEL,
                                   "usage": {"total_tokens": 1}}).encode()
    return tr


class CacheImagensTests(unittest.TestCase):
    def test_imagens_diferentes_miss_e_mesma_imagem_hit(self):
        with tempfile.TemporaryDirectory() as td:
            calls = []
            cl = _cliente(_transport_visao(calls), td)
            kw = dict(model=MODEL, prompt_id="vision_check_v1", prompt_sha1="abc", system="s", user="descreva", expect_json=False)
            r1 = cl.complete(**kw, images=[IMG_A])
            r2 = cl.complete(**kw, images=[IMG_B])          # mesma prompt+params, outra imagem: NÃO pode reaproveitar r1
            r3 = cl.complete(**kw, images=[IMG_A])          # mesma imagem de r1: cache hit
            r4 = cl.complete(**kw)                          # sem imagem: chave própria (a antiga), 1ª vez = rede
            r5 = cl.complete(**kw)                          # sem imagem de novo: hit
        self.assertEqual(len(calls), 3)                     # r3 e r5 foram hits
        self.assertEqual((r1.cached, r2.cached, r3.cached, r4.cached, r5.cached), (False, False, True, False, True))
        self.assertEqual((r1.requests_rede, r2.requests_rede, r3.requests_rede, r4.requests_rede, r5.requests_rede), (1, 1, 0, 1, 0))
        self.assertEqual((r1.text, r2.text, r3.text), (sha1_bytes(IMG_A), sha1_bytes(IMG_B), sha1_bytes(IMG_A)))
        self.assertEqual(r4.text, "sem-imagem")

    def test_ordem_das_imagens_tambem_separa_o_cache(self):
        with tempfile.TemporaryDirectory() as td:
            calls = []
            cl = _cliente(_transport_visao(calls), td)
            kw = dict(model=MODEL, prompt_id="vision_check_v1", prompt_sha1="abc", system="s", user="descreva", expect_json=False)
            cl.complete(**kw, images=[IMG_A, IMG_B])
            cl.complete(**kw, images=[IMG_B, IMG_A])
            cl.complete(**kw, images=[IMG_A, IMG_B])
        self.assertEqual(len(calls), 2)                     # a 3ª (mesma ordem) foi hit


if __name__ == "__main__":
    unittest.main()
