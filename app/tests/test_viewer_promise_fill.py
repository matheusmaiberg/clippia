"""Preenchimento do contrato da promessa: parse LLM + fallback deterministico (Task 4)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.viewer_promise import (  # noqa: E402
    VIEWER_EFFECTS,
    extract_contract_fields,
    fallback_contract,
    gate,
    infer_viewer_effect,
    normalize_context_ok,
)


class NormalizeContextOkTolerance(unittest.TestCase):
    def test_string_bool_pt_en(self):
        self.assertEqual(normalize_context_ok("true")["ok"], True)
        self.assertEqual(normalize_context_ok("false")["ok"], False)
        self.assertEqual(normalize_context_ok("sim")["ok"], True)
        self.assertEqual(normalize_context_ok("nao")["ok"], False)
        self.assertEqual(normalize_context_ok("não")["ok"], False)

    def test_dict_with_string_ok(self):
        self.assertEqual(normalize_context_ok({"ok": "true", "note": "x"}), {"ok": True, "note": "x"})
        self.assertEqual(normalize_context_ok({"ok": "false", "note": "y"}), {"ok": False, "note": "y"})


class ExtractContractFields(unittest.TestCase):
    def test_extracts_valid_fields(self):
        raw = {
            "viewer_effect": "tensao",
            "promise_1s": "Mike Tyson reveals the bet",
            "payoff_proof": "u010 admits the bet",
            "context_ok": True,
            "context_note": "",
            "hook": "ignored",
        }
        out = extract_contract_fields(raw)
        self.assertEqual(out["viewer_effect"], "tensao")
        self.assertEqual(out["promise_1s"], "Mike Tyson reveals the bet")
        self.assertEqual(out["payoff_proof"], "u010 admits the bet")
        self.assertEqual(out["context_ok"], {"ok": True, "note": ""})

    def test_ignores_invalid_effect_and_missing(self):
        out = extract_contract_fields({"viewer_effect": "viral", "promise_1s": "  "})
        self.assertNotIn("viewer_effect", out)
        self.assertNotIn("promise_1s", out)

    def test_tolerates_context_ok_string(self):
        out = extract_contract_fields({"context_ok": "false", "context_note": "sem nome"})
        self.assertEqual(out["context_ok"]["ok"], False)
        self.assertEqual(out["context_note"], "sem nome")

    def test_context_note_from_context_dict(self):
        out = extract_contract_fields({"context_ok": {"ok": False, "note": "falta quem"}})
        self.assertEqual(out["context_ok"]["ok"], False)
        self.assertEqual(out["context_note"], "falta quem")

    def test_non_dict_returns_empty(self):
        self.assertEqual(extract_contract_fields(None), {})
        self.assertEqual(extract_contract_fields("x"), {})

    def test_backward_compat_old_llm_without_fields(self):
        # resposta antiga do LLM (sem campos de contrato) -> nada extraido
        raw = {"id": "m001", "hook": "x", "nota_viral": 7.0, "motivo": "ok", "riscos": []}
        self.assertEqual(extract_contract_fields(raw), {})


class FallbackContract(unittest.TestCase):
    def test_fills_missing_fields_from_hook_and_payoff(self):
        m = {"hook": "Mike Tyson reveals the $10,000 bet", "category": "historia"}
        out = fallback_contract(m, opening_text=m["hook"], payoff_text="Tyson admits he lost the bet")
        self.assertEqual(out["viewer_effect"], "curiosidade")
        self.assertEqual(out["promise_1s"], m["hook"])
        self.assertIn("lost the bet", out["payoff_proof"])
        self.assertIs(out["context_ok"]["ok"], True)
        self.assertIn("fallback", out["context_ok"]["note"])

    def test_does_not_overwrite_valid_llm_fields(self):
        m = {
            "hook": "This is something",
            "category": "historia",
            "viewer_effect": "surpresa",
            "promise_1s": "Tyson revela aposta secreta",
            "payoff_proof": "u050 admite a aposta",
            "context_ok": {"ok": False, "note": "falta nome do apostador"},
        }
        out = fallback_contract(m, opening_text=m["hook"], payoff_text="payoff")
        self.assertEqual(out["viewer_effect"], "surpresa")
        self.assertEqual(out["promise_1s"], "Tyson revela aposta secreta")
        self.assertEqual(out["payoff_proof"], "u050 admite a aposta")
        self.assertIs(out["context_ok"]["ok"], False)
        self.assertEqual(out["context_ok"]["note"], "falta nome do apostador")

    def test_context_risk_forces_context_false(self):
        m = {"hook": "Mike Tyson reveals the $10,000 bet", "category": "historia"}
        risks = [{"code": "referente_ambiguo", "detail": "he"}]
        out = fallback_contract(m, opening_text=m["hook"], payoff_text="payoff", code_risks=risks)
        self.assertIs(out["context_ok"]["ok"], False)
        self.assertIn("referente_ambiguo", out["context_ok"]["note"])

    def test_contexto_faltando_risk_forces_false(self):
        m = {"hook": "Mike Tyson reveals the $10,000 bet", "category": "historia"}
        risks = [{"code": "contexto_faltando", "detail": "falta contexto"}]
        out = fallback_contract(m, opening_text=m["hook"], payoff_text="payoff", code_risks=risks)
        self.assertIs(out["context_ok"]["ok"], False)

    def test_invalid_effect_is_replaced(self):
        m = {"hook": "Mike Tyson reveals the bet", "viewer_effect": "viral"}
        out = fallback_contract(m, opening_text=m["hook"], payoff_text="payoff")
        self.assertIn(out["viewer_effect"], VIEWER_EFFECTS)

    def test_fallback_makes_contract_valid_and_gate_evaluable(self):
        m = {"hook": "Mike Tyson reveals the $10,000 bet he lost", "category": "historia",
             "overlay": ["MIKE TYSON"]}
        out = fallback_contract(m, opening_text=m["hook"], payoff_text="Tyson admits he lost the bet", overlay_text="MIKE TYSON")
        res = gate(out, opening_text=m["hook"], payoff_text="Tyson admits he lost the bet", overlay_text="MIKE TYSON")
        self.assertEqual(res["status"], "pass")
        self.assertEqual(res["contract_errors"], [])

    def test_vague_opening_still_reserved_after_fallback(self):
        m = {"hook": "This is something they could do", "category": "historia"}
        out = fallback_contract(m, opening_text=m["hook"], payoff_text="they do something")
        res = gate(out, opening_text=m["hook"], payoff_text="they do something")
        self.assertEqual(res["status"], "reserva")
        self.assertEqual(res["contract_errors"], [])  # contrato preenchido, mas abertura vaga
        self.assertTrue(any("promessa_" in r for r in res["reasons"]))

    def test_false_context_ok_without_note_gets_note(self):
        m = {"hook": "Mike Tyson reveals the bet", "context_ok": False, "promise_1s": "x", "payoff_proof": "y", "viewer_effect": "curiosidade"}
        out = fallback_contract(m, opening_text=m["hook"], payoff_text="p")
        self.assertIs(out["context_ok"]["ok"], False)
        self.assertTrue(out["context_ok"]["note"])  # nota preenchida => contrato nao fica invalido


class InferViewerEffect(unittest.TestCase):
    def test_known_categories(self):
        self.assertEqual(infer_viewer_effect("historia"), "curiosidade")
        self.assertEqual(infer_viewer_effect("reacao"), "surpresa")
        self.assertEqual(infer_viewer_effect("humor"), "alivio")
        self.assertEqual(infer_viewer_effect("frase"), "admiracao")

    def test_unknown_defaults_curiosidade(self):
        self.assertEqual(infer_viewer_effect(""), "curiosidade")
        self.assertEqual(infer_viewer_effect("outro"), "curiosidade")


if __name__ == "__main__":
    unittest.main()
