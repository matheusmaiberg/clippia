"""Backup de visão NVIDIA: o catálogo cru (`model_type=vlm` / `context_window`) precisa virar
`input_modalities` com `image` pro Qwen entrar como modelo de visão utilizável, e o caminho de
descrição precisa cair pro backup quando o principal volta 503 de screening — sem mascarar erro
de chave/permission (401/403) nem gravar descrição falsa. Contratos:

1. `fetch_nvidia` com payload cru vlm -> entrada com modalities text+image e ctx do payload.
2. `describe.describe_image_with_fallback`: 503 no principal -> tenta o backup UMA vez e devolve
   o bloco dele; sucesso do principal não chama o backup; 401 no principal propaga sem backup.
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import llm_catalog  # noqa: E402
from factories.assets import describe  # noqa: E402

QWEN = "qwen/qwen4-35b-a3b"
RAW_VLM = [
    {"id": QWEN, "object": "model", "created": 735790403, "owned_by": "qwen",
     "model_type": "vlm", "context_window": 1048576, "supports_tools": True,
     "supports_structured_output": True, "supports_thinking": False},
    {"id": "moonshotai/kimi-k3.1-pro", "object": "model", "created": 735790403, "owned_by": "moonshotai",
     "model_type": "vlm", "context_window": 1048576, "supports_tools": True,
     "supports_structured_output": True, "supports_thinking": False},
    {"id": "google/gemma-3-12b-it", "object": "model", "created": 735790403, "owned_by": "google"},
    {"id": "nvidia/nemotron-3.5-super-vl-120b-a12b", "object": "model", "created": 735790403, "owned_by": "nvidia"},
]


def _transport(payload):
    def t(method, url, headers, body, timeout):
        assert method == "GET"
        return 200, {}, json.dumps({"object": "list", "data": payload}).encode()
    return t


class CatalogVlmTests(unittest.TestCase):
    def test_fetch_nvidia_promove_vlm_pra_imagem_e_ctx(self):
        cat = llm_catalog.fetch_nvidia(_transport(RAW_VLM), api_key="nvapi-fake")
        q = cat[QWEN]
        self.assertIn("image", q["input_modalities"])
        self.assertIn("text", q["input_modalities"])
        self.assertEqual(q["context_length"], 1048576)
        self.assertIn("image", cat["moonshotai/kimi-k3.1-pro"]["input_modalities"])
        # sem model_type: continua texto-only (não inventa visão)
        self.assertEqual(cat["google/gemma-3-12b-it"]["input_modalities"], ["text"])
        # builtin com imagem preserva modalidade mesmo sem model_type no payload
        self.assertIn("image", cat["nvidia/nemotron-3.5-super-vl-120b-a12b"]["input_modalities"])
        self.assertEqual(describe.BACKUP_MODEL, QWEN)


class _Prompt:
    id = "asset_describe"
    version = 3
    sha1 = "abc"

    def render(self, FILE_NAME="x.png"):
        return "descreva"


class _FakeClient:
    """Falha com HTTP 503 no modelo principal; responde JSON válido no backup."""

    def __init__(self):
        self.calls = []

    def complete(self, *, model, prompt_id, prompt_sha1, system, user, params=None, images=None, use_cache=True, **kw):
        self.calls.append(model)
        if model == describe.DEFAULT_MODEL:
            from core.llm_client import LLMHTTPError
            exc = LLMHTTPError(503, "content safety screening is temporarily unavailable")
            exc.requests_rede = 4
            raise exc
        from core.llm_client import LLMResult
        visual = {
            "description": "Two men arguing at a desk in a TV studio",
            "how_to_use": "Use as b-roll for the argument beat",
            "do_not_use": "Not for fight footage",
            "pairs_with": [], "hook_lines": [], "objects": ["desk", "microphones"],
            "tags": ["interview", "argument", "studio"], "scene": "studio",
            "framing": "half-body", "people": [], "people_count": None,
            "focus": {"x": 0.5, "y": 0.5}, "text_in_image": [], "energy": "high",
            "tone": ["tense"], "color": "color", "sensitive": "", "read_by": "",
            "domains": [], "not_for": [],
        }
        return LLMResult(text=json.dumps(visual), data=None, model=model, requests_rede=1, requests_total=1)


class _OkClient:
    def complete(self, *, model, prompt_id, prompt_sha1, system, user, params=None, images=None, use_cache=True, **kw):
        from tests.test_assets_describe import VISUAL
        from core.llm_client import LLMResult
        return LLMResult(text=json.dumps(VISUAL), data=None, model=model, requests_rede=1, requests_total=1)


class FallbackTests(unittest.TestCase):
    def test_503_cai_pro_backup_e_grava_read_by_do_backup(self):
        client = _FakeClient()
        bloco, err, reqs = describe.describe_image_with_fallback(
            client, b"\xff\xd8fake", model=describe.DEFAULT_MODEL,
            prompt=_Prompt(), today="2026-12-21")
        self.assertIsNone(err)
        self.assertIsNotNone(bloco)
        self.assertEqual(bloco["read_by"], f"{QWEN} 2026-12-21")
        self.assertEqual(client.calls, [describe.DEFAULT_MODEL, QWEN])
        self.assertGreaterEqual(reqs, 1)

    def test_sucesso_do_principal_nao_chama_backup(self):
        bloco, err, _reqs = describe.describe_image_with_fallback(
            _OkClient(), b"\xff\xd8fake", model=describe.DEFAULT_MODEL,
            prompt=_Prompt(), today="2026-12-21")
        self.assertIsNone(err)
        self.assertEqual(bloco["read_by"], f"{describe.DEFAULT_MODEL} 2026-12-21")

    def test_401_propaga_sem_tentar_backup(self):
        class C401:
            def complete(self, **kw):
                raise RuntimeError("HTTP 401: invalid api key")
        with self.assertRaises(RuntimeError):
            describe.describe_image_with_fallback(
                C401(), b"\xff\xd8fake", model=describe.DEFAULT_MODEL,
                prompt=_Prompt(), today="2026-12-21")

    def test_breaker_503_sem_screening_tambem_cai_pro_backup(self):
        class CBreaker:
            def __init__(self):
                self.calls = []

            def complete(self, *, model, **kw):
                self.calls.append(model)
                if model == describe.DEFAULT_MODEL:
                    from core.llm_client import LLMHTTPError
                    exc = LLMHTTPError(503, "modelo banido pelo circuit breaker (3 falhas consecutivas)")
                    exc.requests_rede = 1
                    raise exc
                return _FakeClient().complete(model=model, **kw)
        client = CBreaker()
        bloco, err, reqs = describe.describe_image_with_fallback(
            client, b"\xff\xd8fake", model=describe.DEFAULT_MODEL,
            prompt=_Prompt(), today="2026-12-21")
        self.assertIsNone(err)
        self.assertEqual(bloco["read_by"], f"{QWEN} 2026-12-21")
        self.assertEqual(client.calls, [describe.DEFAULT_MODEL, QWEN])
        self.assertEqual(reqs, 2)

    def test_modelo_customizado_nao_troca_pro_backup(self):
        class C503:
            def complete(self, **kw):
                raise RuntimeError("HTTP 503: temporarily unavailable")
        with self.assertRaises(RuntimeError):
            describe.describe_image_with_fallback(
                C503(), b"\xff\xd8fake", model="algum/outro-vlm",
                prompt=_Prompt(), today="2026-12-21")

    def test_make_client_mescla_backup_em_catalogo_velho(self):
        import tempfile
        from pathlib import Path as _P
        with tempfile.TemporaryDirectory() as td:
            cache = _P(td)
            velho = {describe.DEFAULT_MODEL: {
                "id": describe.DEFAULT_MODEL, "input_modalities": ["text", "image"],
                "output_modalities": ["text"], "pricing": {"prompt": 0.0001, "completion": 0.0001}}}
            llm_catalog.nvidia_save(cache, velho, "2026-01-01T00:00:00Z")
            import os
            os.environ.setdefault("NVIDIA_API_KEY", "nvapi-" + "x" * 40)
            _client, catalog, _key = describe.make_client(describe.DEFAULT_MODEL, cache=cache)
            self.assertIn("image", catalog[QWEN]["input_modalities"])


if __name__ == "__main__":
    unittest.main()
