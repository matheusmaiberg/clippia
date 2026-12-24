"""assets-describe: descreve imagens da biblioteca com modelo de visão (cliente LLM fake injetado / cliente real com transport fake)
e grava o bloco `visual` (image-meta/2, inglês) no sidecar `<img>.meta.json`. Falha individual nunca derruba o lote."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.hashing import sha1_bytes  # noqa: E402
from core.llm_budget import Budget  # noqa: E402
from core.llm_client import LLMClient, LLMResult  # noqa: E402
from factories.assets import describe  # noqa: E402
from factories.assets import meta as assets_meta  # noqa: E402

MODEL = describe.DEFAULT_MODEL
PNG = bytes([0x89]) + b"PNG" + b"\x00" * 32
JPG = b"\xff\xd8\xff" + b"\x11" * 32

VISUAL = {
    "description": "Fighter holding the belts inside the ring",
    "how_to_use": "Victory b-roll for a championship moment",
    "do_not_use": "Not for a sad or quiet moment",
    "pairs_with": ["crowd", "confetti"],
    "hook_lines": ["NEW CHAMPION"],
    "objects": ["belts", "gloves"],
    "tags": ["victory", "belts", "champion", "ring"],
    "scene": "ring",
    "framing": "half-body",
    "people": ["The Fighter"],
    "people_count": 1,
    "focus": {"x": 0.5, "y": 0.4},
    "text_in_image": [],
    "energy": "high",
    "tone": ["intense", "triumphant"],
    "color": "color",
    "sensitive": "",
    "read_by": "",
    "domains": ["combat-sports", "sports"],
    "not_for": ["business", "finance"],
}


class FakeClient:
    """Cliente LLM fake: responde por sha1 da imagem (params["image_sha1"]); grava todas as chamadas."""

    def __init__(self, por_sha: dict | None = None):
        self.por_sha = por_sha or {}
        self.calls = []

    def complete(self, *, model, prompt_id, prompt_sha1, system, user, params=None, images=None, use_cache=True, **kw):
        sha = (params or {}).get("image_sha1")
        self.calls.append({"model": model, "prompt_id": prompt_id, "prompt_sha1": prompt_sha1, "image_sha1": sha,
                           "n_images": len(images or []), "use_cache": use_cache, "params": dict(params or {})})
        r = self.por_sha.get(sha)
        if r is None:
            raise AssertionError(f"sha1 inesperado: {sha}")
        if isinstance(r, Exception):
            raise r
        return LLMResult(text=r, data=None, model=model, requests_rede=1, requests_total=1)


class DescribeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def img(self, rel: str, data: bytes = PNG) -> Path:
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        return p

    def sha(self, p: Path) -> str:
        return sha1_bytes(p.read_bytes())

    def fake_ok(self, *paths: Path) -> FakeClient:
        return FakeClient({self.sha(p): json.dumps(VISUAL) for p in paths})

    def test_descreve_e_grava_v2_valido(self):
        a = self.img("imagens/pessoas/a.png")
        b = self.img("imagens/fundos/b.jpg", JPG)
        fake = self.fake_ok(a, b)
        res = describe.run(root=self.root, client=fake, model=MODEL, today="2026-12-12", log=lambda *x: None)
        self.assertEqual((res["descritas"], res["ja_estavam"], len(res["erros"]), res["requisicoes_rede"]), (2, 0, 0, 2))
        self.assertEqual(res["total"], 2)
        for p in (a, b):
            side = assets_meta.load(p)
            self.assertEqual(side["schema"], "image-meta/2")
            v = side["visual"]
            self.assertEqual(assets_meta.validate_visual(v), [])
            self.assertEqual(v["scene"], "ring")
            self.assertEqual(v["read_by"], f"{MODEL} 2026-12-12")
            self.assertEqual(v["focus"], {"x": 0.5, "y": 0.4})
        # chamada certa: prompt do arquivo, cache ligado, sha1 da imagem nos params (entra na key do cache), bytes da imagem
        c = fake.calls[0]
        self.assertEqual(c["prompt_id"], "asset_describe_v3")   # P4: prompt v3 vigente
        self.assertTrue(c["use_cache"])
        self.assertEqual({x["image_sha1"] for x in fake.calls}, {self.sha(a), self.sha(b)})
        self.assertEqual(c["params"]["image_sha1"], c["image_sha1"])   # sha1 da imagem entra nos params (key do cache)
        self.assertEqual(c["n_images"], 1)

    def test_re_roda_pula_validas_e_nao_chama_llm(self):
        a = self.img("imagens/pessoas/a.png")
        b = self.img("imagens/fundos/b.jpg", JPG)
        describe.run(root=self.root, client=self.fake_ok(a, b), log=lambda *x: None)
        fake2 = self.fake_ok(a, b)
        res = describe.run(root=self.root, client=fake2, log=lambda *x: None)
        self.assertEqual((res["descritas"], res["ja_estavam"], len(res["erros"])), (0, 2, 0))
        self.assertEqual(fake2.calls, [])          # 0 chamadas novas: já estavam válidas

    def test_cache_real_re_roda_com_force_tem_0_requisicoes(self):
        """Cliente real com transport fake: 2ª rodada (--force) bate no cache L1 por image_sha1 e gasta 0 requisição."""
        a = self.img("imagens/pessoas/a.png")
        cache = self.root / "llm"
        catalog = {MODEL: {"id": MODEL, "pricing": {"prompt": 0.0001, "completion": 0.0001},
                           "input_modalities": ["text", "image"], "output_modalities": ["text"], "supported_parameters": []}}
        chamadas = {"n": 0}

        def transport(method, url, headers, body, timeout):
            chamadas["n"] += 1
            doc = {"choices": [{"message": {"content": json.dumps(VISUAL)}, "finish_reason": "stop"}], "model": MODEL,
                   "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30}}
            return 200, {}, json.dumps(doc).encode()

        def cliente():
            return LLMClient(cache, catalog, api_key="nvapi-" + "x" * 40, base_url="https://integrate.api.nvidia.com/v1",
                             transport=transport, budget=Budget(cache, session_limit=50, rpm=1000),
                             sleep=lambda s: None, only_free=False, provider="nvidia", max_retries=0)

        r1 = describe.run(root=self.root, client=cliente(), force=True, log=lambda *x: None)
        self.assertEqual((r1["descritas"], r1["requisicoes_rede"]), (1, 1))
        self.assertEqual(chamadas["n"], 1)
        r2 = describe.run(root=self.root, client=cliente(), force=True, log=lambda *x: None)
        self.assertEqual((r2["descritas"], r2["requisicoes_rede"]), (1, 0))     # cache hit: 0 requisição nova
        self.assertEqual(chamadas["n"], 1)                                      # transport nem foi chamado
        self.assertEqual(assets_meta.validate_visual(assets_meta.load(a)["visual"]), [])

    def test_resposta_invalida_nao_grava_e_nao_quebra_o_lote(self):
        a = self.img("imagens/pessoas/a.png")
        b = self.img("imagens/fundos/b.jpg", JPG)
        ruim = dict(VISUAL, scene="arena")                    # scene fora do enum
        fake = FakeClient({self.sha(a): json.dumps(ruim), self.sha(b): json.dumps(VISUAL)})
        res = describe.run(root=self.root, client=fake, log=lambda *x: None)
        self.assertEqual((res["descritas"], len(res["erros"])), (1, 1))
        self.assertIn("imagens/pessoas/a.png", res["erros"][0][0])
        self.assertIn("scene", res["erros"][0][1])
        self.assertTrue(describe.sem_visual(a))               # nada gravado na inválida
        self.assertEqual(assets_meta.validate_visual(assets_meta.load(b)["visual"]), [])

    def test_resposta_sem_json_conta_erro_e_segue(self):
        a = self.img("imagens/pessoas/a.png")
        b = self.img("imagens/fundos/b.jpg", JPG)
        fake = FakeClient({self.sha(a): "sorry, I cannot help", self.sha(b): json.dumps(VISUAL)})
        res = describe.run(root=self.root, client=fake, log=lambda *x: None)
        self.assertEqual((res["descritas"], len(res["erros"])), (1, 1))
        self.assertIn("sem JSON", res["erros"][0][1])
        self.assertTrue(describe.sem_visual(a))

    def test_erro_de_rede_conta_erro_e_segue_sem_vazar_chave(self):
        a = self.img("imagens/pessoas/a.png")
        b = self.img("imagens/fundos/b.jpg", JPG)
        chave = "nvapi-" + "k" * 40
        fake = FakeClient({self.sha(a): RuntimeError(f"rede caiu com a chave {chave}"),
                           self.sha(b): json.dumps(VISUAL)})
        res = describe.run(root=self.root, client=fake, log=lambda *x: None)
        self.assertEqual((res["descritas"], len(res["erros"])), (1, 1))
        self.assertNotIn(chave, res["erros"][0][1])           # mask() limpou a chave do erro
        self.assertIn("***", res["erros"][0][1])
        self.assertEqual(assets_meta.validate_visual(assets_meta.load(b)["visual"]), [])

    def test_pending_pula_validas(self):
        a = self.img("imagens/pessoas/a.png")
        b = self.img("imagens/fundos/b.jpg", JPG)
        assets_meta.save(a, {"defaults": {"license": "free", "ai_generated": False}, "visual": {**VISUAL, "read_by": "x 2026-01-01"}})
        # manifesto lista as duas; meta.pending só deixa a b
        itens = {}
        for p, rel in ((a, "imagens/pessoas/a.png"), (b, "imagens/fundos/b.jpg")):
            s = self.sha(p)
            itens[s] = {"id": s, "type": "image", "path": rel, "name": p.name, "ext": p.suffix, "missing": False,
                        "license": "free", "ai_generated": False}
        (self.root / "manifesto.json").write_text(json.dumps({"schema": "assets/2", "items": itens}), encoding="utf-8")
        fake = self.fake_ok(b)
        res = describe.run(root=self.root, client=fake, pending_only=True, log=lambda *x: None)
        self.assertEqual((res["descritas"], res["ja_estavam"], res["total"]), (1, 0, 1))
        self.assertEqual([c["image_sha1"] for c in fake.calls], [self.sha(b)])
        self.assertFalse(describe.sem_visual(a))              # a continua válida e intocada

    def test_force_redescreve_valida(self):
        a = self.img("imagens/pessoas/a.png")
        assets_meta.save(a, {"visual": {**VISUAL, "read_by": "modelo-velho 2026-01-01"}})
        fake = self.fake_ok(a)
        res = describe.run(root=self.root, client=fake, force=True, today="2026-12-12", log=lambda *x: None)
        self.assertEqual((res["descritas"], res["ja_estavam"]), (1, 0))
        self.assertEqual(len(fake.calls), 1)
        v = assets_meta.load(a)["visual"]
        self.assertEqual(v["read_by"], f"{MODEL} 2026-12-12")

    def test_folder_filtra_por_prefixo(self):
        a = self.img("imagens/pessoas/a.png")
        self.img("imagens/fundos/b.jpg", JPG)
        fake = self.fake_ok(a)
        res = describe.run(root=self.root, folder="pessoas", client=fake, log=lambda *x: None)
        self.assertEqual((res["total"], res["descritas"]), (1, 1))
        res2 = describe.run(root=self.root, folder="imagens/fundos", client=self.fake_ok(a), log=lambda *x: None)
        self.assertEqual(res2["total"], 1)
        with self.assertRaises(SystemExit):
            describe.run(root=self.root, folder="../..", client=fake, log=lambda *x: None)

    def test_limit_corta_o_lote(self):
        imgs = [self.img(f"imagens/pessoas/p{i}.png") for i in range(3)]
        fake = self.fake_ok(*imgs)
        res = describe.run(root=self.root, limit=2, client=fake, log=lambda *x: None)
        self.assertEqual((res["total"], res["descritas"], len(fake.calls)), (2, 2, 2))

    def test_grava_preservando_source_e_defaults(self):
        a = self.img("imagens/pessoas/a.png")
        raw = {"schema": "image-meta/2",
               "source": {"site": "Wikimedia Commons", "page": "https://x", "title": "T", "license": "cc0",
                          "author": "Autor", "description": "d", "date": "2021-01-01"},
               "file": {"width": 1600, "height": 1132, "aspect": 1.41},
               "defaults": {"license": "free", "ai_generated": False}}
        assets_meta.sidecar(a).write_text(json.dumps(raw), encoding="utf-8")
        describe.run(root=self.root, client=self.fake_ok(a), log=lambda *x: None)
        side = assets_meta.load(a)
        self.assertEqual(side["defaults"], {"license": "free", "ai_generated": False})
        self.assertEqual(side["source"]["site"], "Wikimedia Commons")
        self.assertEqual(side["file"]["width"], 1600)
        self.assertEqual(assets_meta.validate_visual(side["visual"]), [])

    def test_recortes_e_pastas_underscore_nao_entram(self):
        self.img("imagens/pessoas/recortes/r.png")
        self.img("imagens/_preview/p.png")
        a = self.img("imagens/pessoas/a.png")
        res = describe.run(root=self.root, client=self.fake_ok(a), log=lambda *x: None)
        self.assertEqual(res["total"], 1)

    def test_prompt_v3_e_o_usado(self):
        # P4: v3 segmenta a folha por tempo (grade+windows); imagem única continua 1 segmento
        from core import prompt_store
        p = prompt_store.load(describe.PROMPT_ID, describe.PROMPT_VERSION)
        self.assertEqual((p.id, p.version, p.path.name), ("asset_describe", 3, "asset_describe_v3.md"))
        self.assertEqual(prompt_store.problems(p.path), [])
        self.assertIn('"domains"', p.text)
        self.assertIn('"not_for"', p.text)
        a = self.img("imagens/pessoas/a.png")
        fake = self.fake_ok(a)
        describe.run(root=self.root, client=fake, log=lambda *x: None)
        c = fake.calls[0]
        self.assertEqual(c["prompt_id"], "asset_describe_v3")   # P4: v3 (segmentação por tempo na folha)
        self.assertEqual(c["prompt_sha1"], p.sha1)

    def test_resposta_com_domains_invalidos_e_filtrada(self):
        a = self.img("imagens/pessoas/a.png")
        resp = {**VISUAL, "domains": ["combat-sports", "bogus-domain", "Sports"], "not_for": ["business", "finance", 7]}
        fake = FakeClient({self.sha(a): json.dumps(resp)})
        res = describe.run(root=self.root, client=fake, log=lambda *x: None)
        self.assertEqual((res["descritas"], len(res["erros"])), (1, 0))
        v = assets_meta.load(a)["visual"]
        self.assertEqual(v["domains"], ["combat-sports", "sports"])     # fora do enum descartado; case normalizado
        self.assertEqual(v["not_for"], ["business", "finance"])          # não-string descartado
        self.assertEqual(assets_meta.validate_visual(v), [])


class ExtractVisualTests(unittest.TestCase):
    def test_json_puro_cercado_e_embrulhado(self):
        self.assertEqual(describe.extract_visual(json.dumps(VISUAL))["scene"], "ring")
        self.assertEqual(describe.extract_visual("```json\n" + json.dumps(VISUAL) + "\n```")["scene"], "ring")
        self.assertEqual(describe.extract_visual('texto antes {"visual": ' + json.dumps(VISUAL) + '} depois')["scene"], "ring")
        self.assertEqual(describe.extract_visual('aqui vai: ' + json.dumps(VISUAL) + ' fim')["tags"][0], "victory")

    def test_lixo_nao_e_json(self):
        self.assertIsNone(describe.extract_visual("não consigo"))
        self.assertIsNone(describe.extract_visual(""))
        self.assertIsNone(describe.extract_visual("[1, 2, 3]"))


if __name__ == "__main__":
    unittest.main()
