"""Fase 0.4: manifesto do run, semântica de `exec` (fresh/cache_hit/mixed) e migração de caminhos."""
from __future__ import annotations

import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core import llm_cache  # noqa: E402
from core.llm_client import LLMClient  # noqa: E402
from core.llm_setup import cache_dirs  # noqa: E402
from factories.agents.swarm import runner  # noqa: E402

MODEL = "vendor/model-x:free"


class CacheOriginTests(unittest.TestCase):
    def test_cache_hit_devolve_origem_e_custo_original(self):
        with tempfile.TemporaryDirectory() as td:
            cache = Path(td) / "llm"
            catalog = {MODEL: {"id": MODEL, "pricing": {"prompt": 0, "completion": 0}, "output_modalities": ["text"]}}
            kw = {"model": MODEL, "prompt_id": "p_v1", "prompt_sha1": "abc", "system": "s", "user": "u",
                  "params": {"temperature": 0.2, "max_tokens": 100}, "expect_json": False}
            k = llm_cache.key(MODEL, "p_v1", "abc", "s\n\nu", {"expect_json": False, "temperature": 0.2, "max_tokens": 100})
            llm_cache.put(cache, k, {"schema": "llm_cache/1", "text": "ok", "data": None, "model": MODEL,
                                     "served_by": MODEL, "usage": {}, "latency_s": 517.0,
                                     "origin_run": "20261206-012041_swarm", "origin_ts": "2026-12-06T01:20:41"})
            client = LLMClient(cache, catalog, api_key="", only_free=True, provider="openrouter")
            r = client.complete(**kw)
        self.assertTrue(r.cached)
        self.assertEqual(r.requests_rede, 0)
        self.assertEqual(r.cache_origin, "20261206-012041_swarm@2026-12-06T01:20")
        self.assertEqual(r.cache_latency_s, 517.0)

    def test_cache_antigo_sem_origem_nao_inventa_custo(self):
        with tempfile.TemporaryDirectory() as td:
            cache = Path(td) / "llm"
            catalog = {MODEL: {"id": MODEL, "pricing": {"prompt": 0, "completion": 0}, "output_modalities": ["text"]}}
            k = llm_cache.key(MODEL, "p_v1", "abc", "s\n\nu", {"expect_json": False})
            llm_cache.put(cache, k, {"text": "ok", "model": MODEL, "served_by": MODEL, "usage": {}})
            client = LLMClient(cache, catalog, api_key="", only_free=True, provider="openrouter")
            r = client.complete(model=MODEL, prompt_id="p_v1", prompt_sha1="abc", system="s", user="u",
                                params=None, expect_json=False)
        self.assertTrue(r.cached)
        self.assertEqual((r.cache_origin, r.cache_latency_s), ("", 0.0))


class ExecSemanticsTests(unittest.TestCase):
    def test_phase_v1_e_desconhecida_mas_deduz_cache(self):
        ex = runner.phase_exec({"schema": "swarm_phase/1", "requests": 0, "wall_s": 0.9,
                                "calls": [{"cache": True}, {"cache": False}]})
        self.assertEqual((ex["exec"], ex["net_requests"], ex["cache_hits"], ex["wall_s_real"]),
                         ("desconhecido", 0, 1, 0.9))

    def test_phase_v2_usa_exec_gravado(self):
        ex = runner.phase_exec({"schema": "swarm_phase/2", "exec": {"exec": "cache_hit", "net_requests": 0,
                                "cache_hits": 3, "wall_s_real": 0.9, "wall_s_origin": 517.0,
                                "origin": "20261206-012041_swarm@2026-12-06T01:20"}})
        self.assertEqual(ex["exec"], "cache_hit")
        self.assertEqual(ex["wall_s_origin"], 517.0)
        self.assertEqual(ex["origin"], "20261206-012041_swarm@2026-12-06T01:20")

    def test_exec_summary_fresh_cache_hit_mixed(self):
        hit = {"cache": True, "cache_origin": "r@t", "cache_latency_s": 300.0}
        hit2 = {"cache": True, "cache_origin": "r@t", "cache_latency_s": 217.0}
        self.assertEqual(runner.exec_summary([hit, hit2], 0, 0.4)["exec"], "cache_hit")
        self.assertEqual(runner.exec_summary([hit, hit2], 0, 0.4)["wall_s_origin"], 517.0)
        self.assertEqual(runner.exec_summary([hit, hit2], 0, 0.4)["origin"], "r@t")
        self.assertEqual(runner.exec_summary([], 4, 10.0)["exec"], "fresh")
        self.assertEqual(runner.exec_summary([hit], 2, 8.0)["exec"], "mixed")
        self.assertEqual(runner.exec_summary([], 0, 0.0)["exec"], "vazio")


class RunMetaTests(unittest.TestCase):
    def test_run_json_guarda_parentesco_e_preserva_created(self):
        with tempfile.TemporaryDirectory() as td:
            run = Path(td) / "runs" / "20261207-010101_swarm"
            run.mkdir(parents=True)
            c = types.SimpleNamespace(name="campanha-x")
            graph = {"schema": "swarm/1", "params": {"top": 28}, "phases": []}
            client = types.SimpleNamespace(cache_ns="", provider="nvidia")
            d1 = runner.write_run_meta(run, c, "benavidez", graph, "u123", client)
            d2 = runner.write_run_meta(run, c, "benavidez", graph, "u123", client, parent_run="20261206-012102_swarm")
            on_disk = json.loads((run / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(d1["schema"], "swarm_run/1")
        self.assertEqual(on_disk["run"], "20261207-010101_swarm")
        self.assertEqual(on_disk["episode"], "benavidez")
        self.assertEqual(on_disk["parent_run"], "20261206-012102_swarm")
        self.assertEqual(on_disk["created"], d1["created"])
        self.assertEqual(on_disk["units_sha1"], "u123")
        self.assertEqual(d2["params"], {"top": 28})

    def test_fresh_so_muda_o_namespace_do_l1(self):
        c = types.SimpleNamespace(cache_dir=Path("/tmp/campanha-cache"))
        base, base2 = cache_dirs(c)
        ns, base3 = cache_dirs(c, "20261207-010101_swarm")
        self.assertEqual(base, base2)
        self.assertEqual(base, base3)
        self.assertEqual(ns, base / "ns-20261207-010101_swarm")


class MigratePathsTests(unittest.TestCase):
    def test_dry_run_nao_escreve_e_apply_reescreve(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "campanha"
            run = root / "runs" / "r1"
            run.mkdir(parents=True)
            f = run / "creator.json"
            doc = {"data": {"drafts": [{"spec": str(root / "cortes" / "C10" / "x.json"),
                                         "preflight_md": str(root / "documentos" / "REGRAS.md")}]},
                            "antigo": "C:/Users/old/Videos/Cortes/camp/cortes/C11/_fontes/y.json",
                            "url": "https://exemplo/y.json", "rel": "cortes/C10/x.json"}
            f.write_text(json.dumps(doc), encoding="utf-8")
            c = types.SimpleNamespace(name="campanha", root=root, runs=root / "runs")

            dry = runner.migrate_paths(c, run, apply=False)
            self.assertEqual(len(dry), 3)
            self.assertEqual(json.loads(f.read_text(encoding="utf-8")), doc)

            runner.migrate_paths(c, run, apply=True)
            novo = json.loads(f.read_text(encoding="utf-8"))
        self.assertEqual(novo["data"]["drafts"][0]["spec"], "cortes/C10/x.json")
        self.assertEqual(novo["data"]["drafts"][0]["preflight_md"], "documentos/REGRAS.md")
        self.assertEqual(novo["antigo"], "cortes/C11/_fontes/y.json")
        self.assertEqual(novo["url"], "https://exemplo/y.json")
        self.assertEqual(novo["rel"], "cortes/C10/x.json")


if __name__ == "__main__":
    unittest.main()
