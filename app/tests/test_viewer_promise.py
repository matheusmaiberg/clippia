"""Contrato + avaliacao deterministica da promessa do viewer (PRD momentos-promessa-viewer, Fase 1)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.viewer_promise import (  # noqa: E402
    REQUIRED_FIELDS,
    VIEWER_EFFECTS,
    evaluate_opening,
    gate,
    normalize_context_ok,
    validate_contract,
)


def _valid_contract(**overrides):
    data = {
        "viewer_effect": "curiosidade",
        "promise_1s": "Mike Tyson reveals the $10,000 bet he lost",
        "payoff_proof": "00:45 Mike admits the bet and the amount",
        "context_ok": True,
    }
    data.update(overrides)
    return data


class ContractShape(unittest.TestCase):
    def test_effects_are_closed_enum(self):
        self.assertEqual(
            VIEWER_EFFECTS,
            ("curiosidade", "tensao", "surpresa", "admiracao", "indignacao", "empatia", "alivio"),
        )

    def test_required_fields_stable(self):
        self.assertEqual(REQUIRED_FIELDS, ("viewer_effect", "promise_1s", "payoff_proof", "context_ok"))

    def test_valid_contract_has_no_errors(self):
        self.assertEqual(validate_contract(_valid_contract()), [])

    def test_missing_or_empty_fields_are_reported(self):
        errs = validate_contract({})
        joined = " | ".join(errs)
        for field in REQUIRED_FIELDS:
            self.assertIn(field, joined)

    def test_invalid_effect_rejected(self):
        errs = validate_contract(_valid_contract(viewer_effect="viral"))
        self.assertTrue(any("viewer_effect" in e for e in errs))

    def test_context_ok_accepts_bool_and_object(self):
        self.assertEqual(validate_contract(_valid_contract(context_ok=True)), [])
        self.assertEqual(validate_contract(_valid_contract(context_ok=False, )), [
            "context_ok=false exige nota explicando o que falta",
        ])
        self.assertEqual(validate_contract(_valid_contract(context_ok={"ok": True, "note": ""})), [])
        self.assertEqual(validate_contract(_valid_contract(context_ok={"ok": False, "note": "falta dizer quem e o coach"})), [])

    def test_context_ok_normalizes_shapes(self):
        self.assertEqual(normalize_context_ok(True), {"ok": True, "note": ""})
        self.assertEqual(normalize_context_ok({"ok": False, "note": "x"}), {"ok": False, "note": "x"})
        self.assertEqual(normalize_context_ok("nope"), {"ok": None, "note": "nope"})
        self.assertEqual(normalize_context_ok(None), {"ok": None, "note": ""})


class OpeningEvaluation(unittest.TestCase):
    def _codes(self, *args, **kwargs):
        return [f["codigo"] for f in evaluate_opening(*args, **kwargs)]

    def test_pronome_orfao_sem_referente(self):
        codes = self._codes("His coach told him to stop")
        self.assertIn("promessa_pronome_orfao", codes)

    def test_deictico_sem_referente_exemplo_prd(self):
        codes = self._codes("This is something they could do")
        self.assertIn("promessa_deictico_sem_referente", codes)
        self.assertIn("promessa_pronome_orfao", codes)

    def test_saudacao_e_cta_de_host(self):
        self.assertIn("promessa_abertura_host", self._codes("Welcome back to the show guys"))
        self.assertIn("promessa_cta", self._codes("Subscribe for more and hit the bell"))

    def test_sem_ancora_concreta_e_vago(self):
        codes = self._codes("This is crazy")
        self.assertIn("promessa_sem_ancora_concreta", codes)

    def test_abertura_vazia(self):
        out = evaluate_opening("")
        self.assertEqual([f["codigo"] for f in out], ["promessa_abertura_vazia"])
        self.assertEqual(out[0]["nivel"], "ERRO")

    def test_concreta_com_nome_e_acao_passa_sem_erro(self):
        out = evaluate_opening("Mike Tyson reveals the $10,000 bet he lost")
        erros = [f for f in out if f["nivel"] == "ERRO"]
        self.assertEqual(erros, [])

    def test_overlay_nomeia_sujeito_e_remove_orfao(self):
        out = evaluate_opening("His coach told him to stop", overlay_text="MIKE TYSON / COACH ROONEY")
        self.assertNotIn("promessa_pronome_orfao", [f["codigo"] for f in out])
        self.assertNotIn("promessa_sem_ancora_concreta", [f["codigo"] for f in out])

    def test_overlay_all_caps_deictico_ainda_e_vago(self):
        # Overlay em maiusculas nao pode virar "ancora" so por ser maiuscula.
        codes = self._codes("This is something they could do", overlay_text="THIS IS SOMETHING")
        self.assertIn("promessa_deictico_sem_referente", codes)

    def test_payoff_alignment_aviso_quando_nao_alinha(self):
        out = evaluate_opening(
            "Mike Tyson talks about dinner plans",
            payoff_text="Foreman knocked Ali down in round eight",
        )
        self.assertIn("promessa_nao_alinha_payoff", [f["codigo"] for f in out])
        self.assertTrue(all(f["nivel"] == "AVISO" for f in out if f["codigo"] == "promessa_nao_alinha_payoff"))

    def test_payoff_alignment_ok_quando_compartilha_conteudo(self):
        out = evaluate_opening(
            "Mike Tyson lost a $10,000 bet",
            payoff_text="Tyson admits he lost the bet and paid $10,000",
        )
        self.assertNotIn("promessa_nao_alinha_payoff", [f["codigo"] for f in out])

    def test_findings_have_preflight_shape(self):
        for f in evaluate_opening("This is something they could do"):
            self.assertEqual(set(f.keys()), {"nivel", "codigo", "t", "msg"})
            self.assertIn(f["nivel"], {"ERRO", "AVISO"})
            self.assertIsInstance(f["t"], float)
            self.assertTrue(f["codigo"])
            self.assertTrue(f["msg"])

    def test_sujeito_generico_nao_passa_como_ancora(self):
        for text in ("Everything changed", "People are crazy", "Money changes everything", "Life is hard"):
            codes = self._codes(text)
            self.assertIn("promessa_sem_ancora_concreta", codes, text)

    def test_nome_proprio_no_inicio_ainda_ancora(self):
        out = evaluate_opening("Tyson walked in and shocked everyone")
        self.assertNotIn("promessa_sem_ancora_concreta", [f["codigo"] for f in out])

    def test_overlay_hype_generico_nao_ancora_deictico(self):
        codes = self._codes("This is something they could do", overlay_text="CRAZY MOMENT")
        self.assertIn("promessa_deictico_sem_referente", codes)
        self.assertIn("promessa_pronome_orfao", codes)

    def test_overlay_hype_generico_variantes(self):
        for overlay in ("BIG FIGHT TONIGHT", "CHAMPIONSHIP BELT", "MUST WATCH MOMENT"):
            codes = self._codes("This is something they could do", overlay_text=overlay)
            self.assertIn("promessa_sem_ancora_concreta", codes, overlay)

    def test_overlay_hype_fora_da_blocklist_ainda_nao_ancora(self):
        # Evidencia de entidade exige 2+ tokens nao-genericos (nao basta 1 token hype + 1 comum).
        for overlay in ("HUGE UPSET", "EPIC SHOWDOWN", "INSANE COMEBACK", "SHOCKING TWIST", "GAME CHANGER"):
            codes = self._codes("This is something they could do", overlay_text=overlay)
            self.assertIn("promessa_sem_ancora_concreta", codes, overlay)
            self.assertIn("promessa_deictico_sem_referente", codes, overlay)

    def test_overlay_entidade_real_continua_ancorando(self):
        codes = self._codes("His coach told him to stop", overlay_text="GEORGE FOREMAN / COACH ROONEY")
        self.assertNotIn("promessa_pronome_orfao", codes)
        self.assertNotIn("promessa_sem_ancora_concreta", codes)


class Gate(unittest.TestCase):
    def test_gate_passes_for_complete_concrete_contract(self):
        res = gate(
            _valid_contract(),
            opening_text="Mike Tyson reveals the $10,000 bet he lost",
            payoff_text="Tyson admits he lost the bet and paid $10,000",
            overlay_text="MIKE TYSON / $10,000 BET",
        )
        self.assertEqual(res["status"], "pass")
        self.assertEqual(res["reasons"], [])
        self.assertEqual(res["contract_errors"], [])

    def test_gate_reserva_when_contract_missing(self):
        res = gate({}, opening_text="Mike Tyson reveals the $10,000 bet he lost")
        self.assertEqual(res["status"], "reserva")
        self.assertTrue(res["contract_errors"])
        self.assertTrue(res["reasons"])

    def test_gate_reserva_when_context_not_ok(self):
        res = gate(
            _valid_contract(context_ok={"ok": False, "note": "falta dizer quem e o coach"}),
            opening_text="Mike Tyson reveals the $10,000 bet he lost",
            payoff_text="Tyson admits he lost the bet and paid $10,000",
        )
        self.assertEqual(res["status"], "reserva")
        self.assertFalse(res["contract_errors"])  # contrato preenchido, mas gate falha pelo contexto

    def test_gate_reserva_when_opening_not_concrete(self):
        res = gate(
            _valid_contract(promise_1s="They could do something big"),
            opening_text="This is something they could do",
            payoff_text="Someone does a thing",
        )
        self.assertEqual(res["status"], "reserva")
        self.assertTrue(any("promessa_" in r for r in res["reasons"]))

    def test_gate_result_is_json_serializable(self):
        res = gate(_valid_contract(), opening_text="Mike Tyson reveals the $10,000 bet he lost")
        dumped = json.dumps(res, ensure_ascii=False)
        self.assertIn('"status"', dumped)

    def test_gate_usa_promise_1s_quando_opening_text_omitido(self):
        res = gate(_valid_contract(promise_1s="This is something they could do"))
        self.assertEqual(res["status"], "reserva")
        self.assertTrue(any("promessa_" in r for r in res["reasons"]))

    def test_gate_promise_1s_concreta_passa_sem_opening_text(self):
        res = gate(_valid_contract(promise_1s="Mike Tyson reveals the $10,000 bet he lost"))
        self.assertEqual(res["status"], "pass")
        self.assertEqual(res["reasons"], [])

    def test_gate_falha_quando_promise_1s_vaga_mesmo_com_opening_concreto(self):
        # PRD: gate avalia promise_1s; opening_text concreto nao mascara promise_1s vaga.
        res = gate(
            _valid_contract(promise_1s="This is something they could do"),
            opening_text="Mike Tyson reveals the $10,000 bet he lost",
        )
        self.assertEqual(res["status"], "reserva")
        self.assertTrue(any("promessa_" in r for r in res["reasons"]))

    def test_gate_avalia_opening_text_tambem_quando_presente(self):
        # opening_text ruim tambem falha (avalia ambos).
        res = gate(
            _valid_contract(promise_1s="Mike Tyson reveals the $10,000 bet he lost"),
            opening_text="This is something they could do",
        )
        self.assertEqual(res["status"], "reserva")
        self.assertTrue(any("promessa_" in r for r in res["reasons"]))


if __name__ == "__main__":
    unittest.main()
