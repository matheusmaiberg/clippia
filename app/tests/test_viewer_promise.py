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


class PairAnchorCalibration(unittest.TestCase):
    """T5 (calibracao pos A/B): ancora bloqueia so quando NENHUM texto ancora."""

    def test_hook_sem_ancora_mas_promise_ancorada_passa(self):
        # m180/m483 pattern: hook 1a pessoa sem nome, promise LLM nomeia sujeito.
        res = gate(
            _valid_contract(promise_1s="Tyson ficou surdo e venceu todas as probabilidades"),
            opening_text="I became deaf. I beat all the odds.",
            payoff_text="Tyson admits he lost hearing and still won",
        )
        self.assertEqual(res["status"], "pass")
        self.assertFalse(any("promessa_sem_ancora_concreta" in r for r in res["reasons"]))
        # observabilidade: finding de ancora vira AVISO, nao ERRO bloqueante
        avisos = [f for f in res["findings"] if f["codigo"] == "promessa_sem_ancora_concreta"]
        self.assertTrue(avisos)
        self.assertTrue(all(f["nivel"] == "AVISO" for f in avisos))

    def test_promise_sem_ancora_mas_hook_ancorado_passa(self):
        # m899 pattern: hook nomeia Pernell, promise LLM reescreveu sem nome/numero.
        res = gate(
            _valid_contract(promise_1s="O que fazer contra um lutador com seiscentas lutas?"),
            opening_text="Look at Pernell, he got like six hundred fights.",
            payoff_text="Pernell had six hundred fights",
        )
        self.assertEqual(res["status"], "pass")
        self.assertFalse(any("promessa_sem_ancora_concreta" in r for r in res["reasons"]))

    def test_ambos_sem_ancora_continua_bloqueando(self):
        res = gate(
            _valid_contract(promise_1s="When I go back and watch you as a young man"),
            opening_text="When I go back and watch you as a young man",
        )
        self.assertEqual(res["status"], "reserva")
        self.assertTrue(any("promessa_sem_ancora_concreta" in r for r in res["reasons"]))

    def test_deictico_continua_bloqueando_mesmo_com_promise_ancorada(self):
        # m241 pattern: promise tem Tyson (ancora), mas hook e deictico.
        res = gate(
            _valid_contract(promise_1s="Tyson viu algo que o mundo precisa ver"),
            opening_text="And well, I said, the world has to see this.",
        )
        self.assertEqual(res["status"], "reserva")
        self.assertTrue(any("promessa_deictico_sem_referente" in r for r in res["reasons"]))
        self.assertFalse(any("promessa_sem_ancora_concreta" in r for r in res["reasons"]))

    def test_pronome_orfao_continua_bloqueando_mesmo_com_promise_ancorada(self):
        res = gate(
            _valid_contract(promise_1s="Tyson revelou o segredo do treinador"),
            opening_text="His coach told him to stop",
        )
        self.assertEqual(res["status"], "reserva")
        self.assertTrue(any("promessa_pronome_orfao" in r for r in res["reasons"]))

    def test_host_continua_bloqueando_mesmo_com_ancora(self):
        # m526: tem numero/entidade no texto, mas e abertura de host.
        res = gate(
            _valid_contract(promise_1s="Apresentacao do episodio 16 do Double Coverage com Mike Tyson"),
            opening_text="Welcome back to episode 16 of Double Coverage.",
            payoff_text="Mike Tyson joins the show",
        )
        self.assertEqual(res["status"], "reserva")
        self.assertTrue(any("promessa_abertura_host" in r for r in res["reasons"]))

    def test_deictico_e_pronome_continuam_bloqueando_sem_ancora_no_par(self):
        # m260: this + they + sem ancora no par -> reserva.
        res = gate(
            _valid_contract(promise_1s="As criancas podem lidar sozinhas com bullying e dificuldades."),
            opening_text="This is something that they could do without anybody helping them.",
            payoff_text="Kids can handle bullying on their own",
        )
        self.assertEqual(res["status"], "reserva")
        self.assertIn("promessa_deictico_sem_referente", [f["codigo"] for f in res["findings"] if f["nivel"] == "ERRO"])
        self.assertIn("promessa_pronome_orfao", [f["codigo"] for f in res["findings"] if f["nivel"] == "ERRO"])
        self.assertIn("promessa_sem_ancora_concreta", [f["codigo"] for f in res["findings"] if f["nivel"] == "ERRO"])

    def test_contexto_faltando_continua_bloqueando(self):
        # m364/m239 pattern: contexto faltando domina.
        res = gate(
            _valid_contract(
                promise_1s="A luta de Tyson no Congo sera no mesmo lugar do historico combate de Ali",
                context_ok={"ok": False, "note": "falta explicar Rumble in the Jungle para viewer frio"},
            ),
            opening_text="And how cool is it it's going to be the same place as the Rumble in the jungle?",
            payoff_text="They discuss the Congo fight venue",
        )
        self.assertEqual(res["status"], "reserva")
        self.assertEqual(res["contract_errors"], [])

    def test_m409_style_ainda_passa(self):
        res = gate(
            _valid_contract(
                viewer_effect="admiracao",
                promise_1s="Tyson procura um ninguem que queira ser alguem pelo boxe",
                payoff_proof="Tyson explains he wants hungry fighters",
                context_ok=True,
            ),
            opening_text="I'm looking for somebody, I'm looking for a nobody that wants to be somebody.",
            payoff_text="looking for somebody hungry to be somebody in boxing",
        )
        self.assertEqual(res["status"], "pass")


class ContextoEReferenciaCalibracao(unittest.TestCase):
    """T5: contexto_ok sem nota (LLM) e suavizado so com evidencia; refs pessoais bloqueiam."""

    def test_referencia_pessoal_bloqueia_mesmo_com_ancora(self):
        # m239 pattern: "your daughter Malam..." tem nome, mas depende de contexto pessoal.
        res = gate(
            _valid_contract(
                promise_1s="A filha de Tyson, Malam, e uma grande jogadora de tenis",
                context_ok={"ok": False, "note": "context_ok=false (sem nota do LLM)"},
            ),
            opening_text="Yeah yeah your daughter Malam, she's a great tennis player",
            payoff_text="they talk about Malam playing tennis",
        )
        self.assertEqual(res["status"], "reserva")
        self.assertTrue(any("promessa_referencia_pessoal" in r for r in res["reasons"]))

    def test_referencia_same_place_bloqueia(self):
        # m364 pattern: "same place as..." depende de contexto historico.
        res = gate(
            _valid_contract(
                promise_1s="A luta de Tyson no Congo sera no mesmo lugar do historico combate de Ali",
                context_ok={"ok": False, "note": "context_ok=false (sem nota do LLM)"},
            ),
            opening_text="And how cool is it it's going to be the same place as the Rumble in the jungle?",
            payoff_text="They discuss the Congo fight venue",
        )
        self.assertEqual(res["status"], "reserva")
        self.assertTrue(any("promessa_referencia_contextual" in r for r in res["reasons"]))

    def test_contexto_sem_nota_nao_suaviza_confessional_vago_mesmo_com_emocao(self):
        # Calibracao fina (PRD §12): emocao forte + confessional 1a pessoa nao bastam;
        # contexto placeholder exige ancora forte no texto percebido (abertura/overlay).
        # Caso m651-like: promise nomeia Tyson, hook e confessional vago sem entidade/numero.
        res = gate(
            _valid_contract(
                viewer_effect="admiracao",
                promise_1s="Tyson tinha tanto orgulho que parou de roubar depois de comecar a boxear",
                payoff_proof="Tyson admits he stopped robbing after boxing",
                context_ok={"ok": False, "note": "context_ok=false (sem nota do LLM)"},
            ),
            opening_text="I had too much pride to go out there and work.",
            payoff_text="Tyson says he stopped stealing when he started boxing",
        )
        self.assertEqual(res["status"], "reserva")
        avisos = [f for f in res["findings"] if f["codigo"] == "contexto_faltando_sem_nota"]
        self.assertTrue(avisos)
        self.assertEqual(avisos[0]["nivel"], "AVISO")
        self.assertIn("evidencia insuficiente", avisos[0]["msg"])

    def test_contexto_sem_nota_nao_suaviza_curiosidade_confessional(self):
        # Ramo curiosidade+1a pessoa (PRD §12): sem ancora forte percebida -> reserva.
        res = gate(
            _valid_contract(
                viewer_effect="curiosidade",
                promise_1s="Tyson revela um segredo sobre o treino no Congo",
                payoff_proof="Tyson reveals the training secret",
                context_ok={"ok": False, "note": "context_ok=false (sem nota do LLM)"},
            ),
            opening_text="I figured out everything by myself at home.",
            payoff_text="Tyson reveals the training secret",
        )
        self.assertEqual(res["status"], "reserva")

    def test_contexto_sem_nota_suaviza_com_ancora_forte_na_abertura(self):
        # Nome proprio + numero na abertura percebida sustentam o softening (curiosidade inclusive).
        res = gate(
            _valid_contract(
                viewer_effect="curiosidade",
                promise_1s="George Foreman venceu Ali em 1974 no Zaire",
                payoff_proof="Foreman lost to Ali in 1974",
                context_ok={"ok": False, "note": "context_ok=false (sem nota do LLM)"},
            ),
            opening_text="I met George Foreman back in 1974.",
            payoff_text="Foreman fought Ali in 1974",
        )
        self.assertEqual(res["status"], "pass")
        self.assertTrue(any(f["codigo"] == "contexto_faltando_sem_nota" and f["nivel"] == "AVISO" for f in res["findings"]))

    def test_contexto_sem_nota_suaviza_com_ancora_forte_no_overlay(self):
        # Overlay nomeia a entidade (texto de tela percebido pelo viewer) -> softening ok.
        res = gate(
            _valid_contract(
                viewer_effect="curiosidade",
                promise_1s="Um segredo de treino muda tudo para o lutador",
                payoff_proof="the fighter reveals the secret training",
                context_ok={"ok": False, "note": "context_ok=false (sem nota do LLM)"},
            ),
            opening_text="I figured something out that nobody expected.",
            payoff_text="secret training revealed by the fighter",
            overlay_text="GEORGE FOREMAN / ZAIRE 1974",
        )
        self.assertEqual(res["status"], "pass")

    def test_contexto_sem_nota_nao_suaviza_com_duas_contracoes(self):
        # Regressao (review round 1): par de apostrofos de contracoes ASCII
        # ("don't" + "he'd") NAO e ancora forte — o regex QUOTED antigo casava
        # "'t know what he'" e salvava hook confessional vago no placeholder.
        res = gate(
            _valid_contract(
                viewer_effect="curiosidade",
                promise_1s="Tyson revela o plano de luta para o combate",
                payoff_proof="Tyson reveals the fight plan",
                context_ok={"ok": False, "note": "context_ok=false (sem nota do LLM)"},
            ),
            opening_text="I don't know what he'd say now.",
            payoff_text="Tyson reveals the fight plan",
        )
        self.assertEqual(res["status"], "reserva")
        self.assertFalse(res["reasons"])  # sem ERRO: cai no placeholder, nao em clareza

    def test_contexto_sem_nota_suaviza_com_numero_no_hook(self):
        # m253-like: numero no hook e ancora concreta suficiente.
        res = gate(
            _valid_contract(
                viewer_effect="curiosidade",
                promise_1s="Alguem derrotou Trevor Burbick em 1986",
                payoff_proof="Trevor Burbick lost in 1986",
                context_ok={"ok": False, "note": "context_ok=false (sem nota do LLM)"},
            ),
            opening_text="When in 1986, he defeated Trevor Burbick.",
            payoff_text="Trevor Burbick was defeated in 1986",
        )
        self.assertEqual(res["status"], "pass")

    def test_contexto_sem_nota_nao_suaviza_sem_sinal_de_clareza(self):
        # Sem emocao forte, sem numero/acronimo, sem 1a pessoa -> reserva.
        res = gate(
            _valid_contract(
                viewer_effect="curiosidade",
                promise_1s="Team Tyson vai enfrentar times do mundo inteiro",
                payoff_proof="Team Tyson fights the world",
                context_ok={"ok": False, "note": "context_ok=false (sem nota do LLM)"},
            ),
            opening_text="Team Tyson versus the world.",
            payoff_text="Team Tyson versus the world tournament",
        )
        self.assertEqual(res["status"], "reserva")

    def test_contexto_com_nota_real_continua_bloqueando(self):
        res = gate(
            _valid_contract(
                viewer_effect="admiracao",
                promise_1s="Tyson fala da luta historica no Congo",
                payoff_proof="Tyson talks about Congo fight",
                context_ok={"ok": False, "note": "falta explicar Rumble in the Jungle para viewer frio"},
            ),
            opening_text="And how cool is it it's going to be the same place as the Rumble in the jungle?",
            payoff_text="They discuss the venue",
        )
        self.assertEqual(res["status"], "reserva")

    def test_contexto_com_risco_deterministico_continua_bloqueando(self):
        res = gate(
            _valid_contract(
                viewer_effect="curiosidade",
                promise_1s="Roberto Duran ligou porque ouviu o que eu estava fazendo.",
                payoff_proof="Duran called after hearing about it",
                context_ok={"ok": False, "note": "fallback: risco pronome_sem_referente"},
            ),
            opening_text="Roberto Duran had called me because he heard about what I was doing.",
            payoff_text="Roberto Duran called me about what I was doing",
        )
        self.assertEqual(res["status"], "reserva")


if __name__ == "__main__":
    unittest.main()
