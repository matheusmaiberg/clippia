"""F11.1: riscos determinísticos de transcrição por momento. Fixtures sintéticas, 0 rede."""
from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.contracts import Unit, UnitIndex  # noqa: E402
from factories.agents.swarm.agentes import pool, transcricao  # noqa: E402
from factories.agents.swarm.agentes.common import RISK_CODES  # noqa: E402


def _fixture(rows: list[tuple[str, float, float]], durations: list[list[float]] | None = None) -> tuple[UnitIndex, list[dict]]:
    """Unidades e palavras plana no mesmo índice `w0`/`w1` das unidades."""
    units: list[Unit] = []
    words: list[dict] = []
    for n, (text, start, end) in enumerate(rows):
        tokens = text.split()
        w0 = len(words)
        ds = (durations[n] if durations else [0.2] * len(tokens))
        for i, token in enumerate(tokens):
            dur = ds[i] if i < len(ds) else 0.2
            s = start + i * 0.2
            words.append({"w": token, "s": s, "e": s + dur, "p": 1.0})
        units.append(Unit(f"u{n:04d}", w0, w0 + max(1, len(tokens)) - 1, start, end, text))
    return UnitIndex(units), words


def _momento(idx: UnitIndex, hook: str, parts: list[dict] | None = None) -> dict:
    m = {"id": "m001", "rank": 1, "u_start": idx.units[0].uid, "u_end": idx.units[-1].uid,
         "start": idx.units[0].start, "end": idx.units[-1].end, "score": 0.0, "hook": hook,
         "reason": "", "category": "outro", "flags": {}}
    if parts:
        m["parts"] = parts
    return m


def _codigos(risks: list[dict]) -> list[str]:
    return [r["code"] for r in risks]


class _Gate:
    policy = None

    def process(self, m: dict, words):
        return m, {"estado": "limpo", "acoes": [], "anotacoes": []}


class TranscricaoTests(unittest.TestCase):
    def test_rotulo_asr_sem_tempo_vira_legenda_corrompida(self):
        texto = "Trenton Larkin So even though you had planned to do it"
        idx, words = _fixture([(texto, 358.65, 366.29)], [[0.0, 0.0] + [0.2] * 9])
        risks = transcricao.riscos(_momento(idx, "Trenton Larkin"), idx, words=words)
        self.assertIn("legenda_corrompida", _codigos(risks))
        detail = next(r["detail"] for r in risks if r["code"] == "legenda_corrompida")
        self.assertIn("358,7–366,3 s", detail)
        self.assertIn("Trenton Larkin", detail)

    def test_rotulo_com_palavras_ocupando_tempo_nao_dispara(self):
        texto = "Trenton Larkin So even though you had planned to do it"
        idx, words = _fixture([(texto, 358.65, 366.29)], [[0.2, 0.2] + [0.2] * 9])
        self.assertNotIn("legenda_corrompida", _codigos(transcricao.riscos(_momento(idx, "Trenton Larkin"), idx, words=words)))

    def test_repeticao_com_interjeicao_nao_vira_legenda_corrompida(self):
        texto = "Yeah. Yeah. 100%. What's your favorite part of your job?"
        idx, words = _fixture([(texto, 2046.68, 2050.4)], [[0.0, 0.0] + [0.2] * 7])
        self.assertNotIn("legenda_corrompida", _codigos(transcricao.riscos(_momento(idx, texto), idx, words=words)))

    def test_oh_god_nao_vira_legenda_corrompida(self):
        texto = "Oh God, what a way to start this."
        idx, words = _fixture([(texto, 92.17, 93.57)], [[1.4, 0.0] + [0.2] * 6])
        self.assertNotIn("legenda_corrompida", _codigos(transcricao.riscos(_momento(idx, texto), idx, words=words)))

    def test_credito_repetido_em_duas_unidades_vira_credito_bumper(self):
        idx, words = _fixture([
            ("Ryan Serhant ,Sam Schneider ,Inside Deal", 589.77, 591.17),
            (",Sam Schneider ,Inside Deal ,SERHANT", 1523.72, 1534.1),
        ])
        m = _momento(idx, "Ryan Serhant")
        risks = transcricao.riscos(m, idx, words=words)
        self.assertIn("credito_bumper", _codigos(risks))
        detail = next(r["detail"] for r in risks if r["code"] == "credito_bumper")
        self.assertIn("589,8–591,2 s", detail)
        self.assertIn("Sam Schneider", detail)

    def test_credito_que_aparece_so_uma_unidade_nao_entra(self):
        texto = "Wired, Fox, The Boston Globe"
        idx, words = _fixture([(texto, 2113.78, 2120.76)])
        self.assertNotIn("credito_bumper", _codigos(transcricao.riscos(_momento(idx, texto), idx, words=words)))

    def test_gancho_fora_da_janela_no_momento_contiguo(self):
        idx, words = _fixture([("A clean opening line.", 0.0, 30.0)])
        m = _momento(idx, "A hook spoken somewhere else.")
        self.assertIn("gancho_fora_da_janela", _codigos(transcricao.riscos(m, idx, words=words)))

    def test_gancho_fora_da_janela_no_momento_montado(self):
        idx, words = _fixture([("Opening line.", 0.0, 5.0), ("Setup line.", 10.0, 20.0), ("Payoff line.", 25.0, 35.0)])
        parts = [{"role": "hook", "u_start": "u0000", "u_end": "u0000"},
                 {"role": "setup", "u_start": "u0001", "u_end": "u0001"},
                 {"role": "payoff", "u_start": "u0002", "u_end": "u0002"}]
        m = _momento(idx, "A hook spoken somewhere else.", parts)
        risks = transcricao.riscos(m, idx, words=words)
        self.assertIn("gancho_fora_da_janela", _codigos(risks))

    def test_fala_perdida_traz_segundos_e_percentual(self):
        idx, words = _fixture([("A clean opening line.", 0.0, 30.0)])
        health = {"gaps": [{"tipo": "fala_perdida", "start": 10.0, "end": 20.0, "dur": 10.0}],
                  "gate": {"janelas": [{"start": 10.0, "end": 20.0, "dur": 10.0}]}}
        m = _momento(idx, "A clean opening line.")
        risks = transcricao.riscos(m, idx, health=health, words=words)
        self.assertIn("fala_perdida", _codigos(risks))
        detail = next(r["detail"] for r in risks if r["code"] == "fala_perdida")
        self.assertIn("10,0 s", detail)
        self.assertIn("33,3%", detail)
        self.assertIn("10,0–20,0 s", detail)

    def test_fala_perdida_prefere_gaps_ao_fallback_do_gate(self):
        """F11.6 / B2: `gaps` classificados mandam; as janelas do gate são só a reserva."""
        idx, words = _fixture([("A clean opening line.", 0.0, 30.0)])
        health = {"gaps": [{"tipo": "fala_perdida", "start": 10.0, "end": 20.0, "dur": 10.0}],
                  "gate": {"janelas": [{"start": 0.0, "end": 1.0, "dur": 1.0}]}}
        m = _momento(idx, "A clean opening line.")
        self.assertEqual(transcricao.fala_perdida_na_janela(m, idx, health), (10.0, 100.0 * 10.0 / 30.0))
        risks = transcricao.riscos_fala_perdida(m, idx, health)
        self.assertEqual(_codigos(risks), ["fala_perdida"])
        self.assertIn("10,0 s", risks[0]["detail"])
        self.assertIn("33,3%", risks[0]["detail"])

    def test_fala_perdida_nao_medida_sem_saude(self):
        """F11.6 / A1: sem saúde = None (não medido), nunca 0 % e nunca aprovado."""
        idx, words = _fixture([("A clean opening line.", 0.0, 30.0)])
        m = _momento(idx, "A clean opening line.")
        self.assertIsNone(transcricao.fala_perdida_na_janela(m, idx, None))
        self.assertFalse(transcricao.fala_perdida_medido(None))
        self.assertIn("ausente", transcricao.motivo_fala_perdida_nao_medida(None))
        # sem medição não se anota risco de fala perdida (o AVISO do G11 é que avisa)
        self.assertEqual(transcricao.riscos_fala_perdida(m, idx, None), [])

    def test_fala_perdida_nao_medida_sem_lacunas_classificadas(self):
        """Sem o wav, as lacunas são `indefinido`: não dá para separar fala perdida de silêncio."""
        idx, words = _fixture([("A clean opening line.", 0.0, 30.0)])
        m = _momento(idx, "A clean opening line.")
        health = {"gaps": [{"tipo": "indefinido", "start": 10.0, "end": 20.0, "dur": 10.0}]}
        self.assertIsNone(transcricao.fala_perdida_na_janela(m, idx, health))
        self.assertFalse(transcricao.fala_perdida_medido(health))
        self.assertEqual(transcricao.riscos_fala_perdida(m, idx, health), [])

    def test_saude_com_lacuna_classificada_mede_a_fala_perdida(self):
        idx, words = _fixture([("A clean opening line.", 0.0, 30.0)])
        m = _momento(idx, "A clean opening line.")
        health = {"gaps": [{"tipo": "fala_perdida", "start": 500.0, "end": 501.0, "dur": 1.0}]}
        self.assertTrue(transcricao.fala_perdida_medido(health))
        self.assertEqual(transcricao.fala_perdida_na_janela(m, idx, health), (0.0, 0.0))
        self.assertEqual(transcricao.motivo_fala_perdida_nao_medida(health), "")

    def test_saude_classificada_sem_fala_perdida_é_0_por_cento_medido(self):
        """Com o wav lido, 'nenhuma lacuna de fala perdida' é 0 % MEDIDO (não é n/a)."""
        idx, words = _fixture([("A clean opening line.", 0.0, 30.0)])
        m = _momento(idx, "A clean opening line.")
        health = {"gaps": [{"tipo": "silencio", "start": 500.0, "end": 501.0, "dur": 1.0}],
                  "source": {"wav": "transcricao/audio/ep1.wav"}}
        self.assertTrue(transcricao.fala_perdida_medido(health))
        self.assertEqual(transcricao.fala_perdida_na_janela(m, idx, health), (0.0, 0.0))

    def test_saude_sem_lacunas_e_sem_wav_nao_e_medida(self):
        """Sem wav e sem lacuna nenhuma, o documento é inconclusivo: 0 % seria mentira."""
        idx, words = _fixture([("A clean opening line.", 0.0, 30.0)])
        m = _momento(idx, "A clean opening line.")
        health = {"gaps": [], "source": {"wav": ""}}
        self.assertFalse(transcricao.fala_perdida_medido(health))
        self.assertIsNone(transcricao.fala_perdida_na_janela(m, idx, health))

    def test_momento_limpo_nao_gera_risco_novo(self):
        idx, words = _fixture([("A clean opening line with enough words.", 0.0, 30.0)])
        m = _momento(idx, "A clean opening line with enough words.")
        self.assertEqual(transcricao.riscos(m, idx, words=words), [])

    def test_todos_os_codigos_novos_estao_no_taxonomia(self):
        for code in ("fala_perdida", "legenda_corrompida", "credito_bumper", "gancho_fora_da_janela"):
            self.assertIn(code, RISK_CODES)


class IntegracaoPoolTests(unittest.TestCase):
    def test_pool_leva_risco_novo_para_code_risks(self):
        texto = "Trenton Larkin So even though you had planned to do it"
        idx, words = _fixture([(texto, 358.65, 366.29)], [[0.0, 0.0] + [0.2] * 9])
        m = _momento(idx, "Trenton Larkin")
        ctx = types.SimpleNamespace(idx=idx, c=object(), params={})
        with (mock.patch.object(pool.nota, "code_risks", return_value=[]),
              mock.patch.object(pool.nota, "pregate_risks", return_value=[]),
              mock.patch.object(pool.evidence, "exclude_ranges", return_value=[]),
              mock.patch.object(pool.evidence, "touches_blocked", return_value=None)):
            item = pool._item(ctx, _Gate(), "heuristico", m, words, pool.retention.DEFAULT_CFG, [], 1.0, None)
        self.assertIn("legenda_corrompida", [r["code"] for r in item["code_risks"]])
        self.assertTrue(all(r.get("source") == "codigo" for r in item["code_risks"]))


if __name__ == "__main__":
    unittest.main()
