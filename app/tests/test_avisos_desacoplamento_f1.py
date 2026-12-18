"""Fase 1 (contrato/adapters) do PRD avisos-regras-desacoplamento.

Valida round-trip no-op dos adapters e o registro mínimo de metadados.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.findings import (  # noqa: E402
    Finding,
    from_post_dict,
    from_preflight_dict,
    from_swarm_risk,
    rule_meta,
    to_post_dict,
    to_preflight_dict,
    to_swarm_risk,
)


class AdapterRoundTrip(unittest.TestCase):
    def test_preflight_round_trip_preserva_campos(self):
        original = {"nivel": "ERRO", "codigo": "pronome_sem_referente", "t": 1.2, "msg": "x"}
        rt = to_preflight_dict(from_preflight_dict(original))
        self.assertEqual(rt, original)

    def test_preflight_round_trip_preserva_categoria_quando_presente(self):
        original = {"nivel": "AVISO", "codigo": "sem_janela_camera", "t": 0.0, "msg": "m", "categoria": "estrutural"}
        rt = to_preflight_dict(from_preflight_dict(original))
        self.assertEqual(rt, original)

    def test_preflight_round_trip_preserva_chaves_extras(self):
        original = {"nivel": "AVISO", "codigo": "x", "t": 0.0, "msg": "m", "extra": 42}
        rt = to_preflight_dict(from_preflight_dict(original))
        self.assertEqual(rt["extra"], 42)

    def test_post_round_trip_preserva_campos(self):
        original = {"nivel": "ERRO", "codigo": "post_stale", "caminho": "$.base", "msg": "mudou"}
        rt = to_post_dict(from_post_dict(original))
        self.assertEqual(rt, original)

    def test_swarm_risk_round_trip_preserva_formato(self):
        original = {"code": "gancho_duplicado", "detail": "mesmo gancho", "source": "codigo"}
        rt = to_swarm_risk(from_swarm_risk(original))
        self.assertEqual(rt, original)

    def test_preflight_para_swarm_risk_equivale_ao_mapeamento_manual(self):
        # Nota.preflight_risks fazia: {"code": f["codigo"], "detail": f["msg"], "source": "codigo"}
        f = {"nivel": "ERRO", "codigo": "referente_ambiguo", "t": 3.0, "msg": "ambíguo"}
        self.assertEqual(
            to_swarm_risk(from_preflight_dict(f, domain="preflight")),
            {"code": "referente_ambiguo", "detail": "ambíguo", "source": "codigo"},
        )

    def test_post_para_swarm_risk_equivale_ao_mapeamento_manual(self):
        # shape post (caminho): adapter post preserva o mapeamento manual.
        x = {"nivel": "ERRO", "codigo": "menciona_ia", "caminho": "$.titulo", "msg": "citou IA"}
        self.assertEqual(
            to_swarm_risk(from_post_dict(x, domain="compliance")),
            {"code": "menciona_ia", "detail": "citou IA", "source": "codigo"},
        )

    def test_text_findings_preflight_shape_para_swarm_risk(self):
        # code_risks() consome compliance.text_findings() (shape preflight: t/msg, sem caminho).
        x = {"nivel": "ERRO", "codigo": "menciona_ia", "t": 0.0, "msg": "overlay: 'AI' cita IA/'generated' (regra 11)"}
        self.assertEqual(
            to_swarm_risk(from_preflight_dict(x, domain="compliance")),
            {"code": "menciona_ia", "detail": "overlay: 'AI' cita IA/'generated' (regra 11)", "source": "codigo"},
        )


class Registry(unittest.TestCase):
    def test_metadados_conhecidos(self):
        self.assertEqual(rule_meta("post_stale")["severity"], "ERRO")
        self.assertEqual(rule_meta("post_stale_trechos")["severity"], "AVISO")
        self.assertEqual(rule_meta("sem_janela_camera")["categoria"], "estrutural")
        self.assertEqual(rule_meta("gancho_duplicado")["domain"], "swarm")

    def test_desconhecido_nao_inventa(self):
        self.assertEqual(rule_meta("codigo_novo_desconhecido"), {})

    def test_rule_id_default(self):
        f = Finding(code="x", severity="AVISO", message="m", domain="preflight")
        self.assertEqual(f.rule_id, "preflight.x")
        g = Finding(code="x", severity="AVISO", message="m")
        self.assertEqual(g.rule_id, "x")


if __name__ == "__main__":
    unittest.main()
