"""F8 (swarm-simplificacao): G8.3 capacidade do `routing.json` sem referência no código = órfã; G8.6 só a nota recebe o REGRAS.md."""
from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.agents.swarm.agentes import common  # noqa: E402


class CapacidadesOrfas(unittest.TestCase):
    def test_toda_capacidade_tem_referencia_no_codigo(self):
        caps = json.loads((APP / "factories" / "agents" / "models" / "routing.json").read_text(encoding="utf-8"))["capabilities"]
        fontes = {p: p.read_text(encoding="utf-8", errors="ignore") for p in APP.rglob("*.py")
                  if p.name != "test_routing_orfas.py" and "tests" not in p.relative_to(APP).parts}
        orfas = [k for k in caps if not any(re.search(rf"[\"']{re.escape(k)}[\"']", t) for t in fontes.values())]
        self.assertEqual(orfas, [], f"capacidades sem referência em app/**/*.py: {orfas}")


class RegrasSoNaNota(unittest.TestCase):
    def _ctx(self, regras: str):
        class Cliente:
            def __init__(s):
                s.users = []

            def complete_chain(s, chain, **kw):
                s.users.append(kw["user"])
                return SimpleNamespace(model="m", served_by="m", cached=False, cache_origin="", cache_latency_s=0.0, latency_s=0.0), []
        cl = Cliente()
        ctx = common.Ctx.__new__(common.Ctx)
        ctx.c, ctx.client, ctx.calls, ctx.models = SimpleNamespace(), cl, [], []
        ctx.routing = {"capabilities": {k: {} for k in ("critic_cold_viewer", "episode_map", "moments_window", "broll_plan", "creator")}}
        return ctx, cl

    def test_so_a_nota_recebe_regras(self):
        for cap, esperado in (("critic_cold_viewer", True), ("episode_map", False), ("moments_window", False), ("broll_plan", False), ("creator", False)):
            ctx, cl = self._ctx("REGRAS-DA-CAMPANHA")
            cfg = {"perfil": "p", "imagem_negativa_criterio": ""}
            with mock.patch.object(common.campaign_cfg, "load", return_value=cfg), mock.patch.object(common.campaign_cfg, "regras_text", return_value="REGRAS-DA-CAMPANHA"), \
                    mock.patch.object(common.prompt_store, "load", return_value=SimpleNamespace(id="x", version=1, sha1="s", render=lambda **v: "sys")):
                ctx.ask(cap, "x", "usuario", lambda d: None, models=["m"])
            self.assertEqual("REGRAS-DA-CAMPANHA" in cl.users[0], esperado, cap)


if __name__ == "__main__":
    unittest.main()
