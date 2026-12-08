"""Testes da ponte motion (F8b): effect.json para os 9 tipos do motion/catalog.
Verifica: params == CATALOG[tipo].meta.params (0 divergências, G8.4),
catálogo não mutado (G8.5), backend hyperframes com motion_type = tipo.
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
import sys

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.registry import Registry
from factories.motion.interludes import CATALOG as MI_CATALOG


class TestMotionBridge(unittest.TestCase):

    def setUp(self):
        self.reg = Registry.discover()
        self.lib = APP / "factories" / "effects" / "lib" / "motion"

    def _motion_effect_ids(self):
        return sorted(eid for eid in self.reg.effects if eid.startswith("motion."))

    def test_nove_tipos_descobertos(self):
        """Existem 9 tipos de motion descobertos no registry."""
        ids = self._motion_effect_ids()
        self.assertEqual(len(ids), 9, f"esperados 9, encontrados {len(ids)}: {ids}")

    def test_params_match_catalog_meta_params(self):
        """G8.4: effect.json.params == CATALOG[tipo].meta.params para todos os 9 tipos."""
        divergencias = []
        for eid in self._motion_effect_ids():
            tipo = eid.split(".")[1].split("@")[0]  # ex.: motion.title-slam@1 -> title-slam
            eff = self.reg.effects[eid]
            ej_params = set(eff.params.keys())
            cat_params = set(MI_CATALOG[tipo]["meta"]["params"])
            faltando = cat_params - ej_params
            extras = ej_params - cat_params
            if faltando:
                divergencias.append(f"{eid}: faltando {faltando}")
            if extras:
                divergencias.append(f"{eid}: extras {extras}")
        self.assertEqual(divergencias, [], f"G8.4 divergências:\n" + "\n".join(divergencias))

    def test_backend_hyperframes_motion_type(self):
        """Cada efeito motion tem backend hyperframes com motion_type = tipo."""
        for eid in self._motion_effect_ids():
            tipo = eid.split(".")[1].split("@")[0]
            ej_path = self.lib / tipo / "effect.json"
            data = json.loads(ej_path.read_text(encoding="utf-8"))
            hf = data.get("backends", {}).get("hyperframes", {})
            self.assertEqual(hf.get("motion_type"), tipo, f"{eid}: motion_type não é {tipo}")

    def test_slot_v30_domain_final(self):
        """Todos os efeitos motion estão no slot V30, domínio final."""
        for eid in self._motion_effect_ids():
            eff = self.reg.effects[eid]
            self.assertEqual(eff.slot, "V30", f"{eid}: slot não é V30")
            self.assertEqual(eff.domain, "final", f"{eid}: domain não é final")
            self.assertEqual(eff.kind, "layer", f"{eid}: kind não é layer")

    def test_catalogo_nao_mutado(self):
        """G8.5: rg 'MI.CATALOG[.*] =|MI.CATALOG.pop' em app/factories/agents = 0."""
        agents = APP / "app" / "factories" / "agents"
        pattern = re.compile(r"MI\.CATALOG\[.*\]\s*=|MI\.CATALOG\.pop")
        achados = []
        for p in agents.rglob("*.py"):
            text = p.read_text(encoding="utf-8")
            for m in pattern.finditer(text):
                achados.append(f"{p}:{m.group()[:80]}")
        self.assertEqual(achados, [], f"G8.5 mutações encontradas:\n" + "\n".join(achados))


if __name__ == "__main__":
    unittest.main()
