"""Testes de validação semântica de effect/1 (G6.2, G6.3, G6.4).

Códigos esperados:
  fx_sem_semantica        ai_selectable=true sem bloco semantics completo
  fx_detector             triggers.detectors com tipo inválido ou lista de termos
  fx_semantica_divergente cruzamento semantics x contrato não confere
  fx_param                parâmetro inválido (inclui x-enum-from)
"""
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.validate import validar_semanticas, validar_x_enum_from
from factories.effects.core.registry import Registry


def _sem(**overrides) -> dict:
    base = {
        "intent": "Mostrar a coisa nomeada em tela cheia por 1.2-2s.",
        "llm_summary": "B-roll tela cheia na coisa concreta nomeada",
        "use_when": ["o falante nomeia um objeto", "primeira menção de uma pessoa"],
        "avoid_when": ["no gancho", "palavra abstrata"],
        "triggers": {"detectors": ["lexicon:broll_eventos", "person_first_mention"]},
        "typical_dur_s": [1.2, 2.0],
        "density": {"min_gap_s": 4.0, "max_per_min": 8},
        "examples": [
            {"fala": "I sleep in a hyperbaric chamber", "ancora": "hyperbaric", "decisao": "usar"},
            {"fala": "when I fought Tyson", "ancora": "Tyson", "decisao": "usar"},
        ],
        "counter_examples": [{"fala": "it's all about respect", "decisao": "não usar"}],
    }
    base.update(overrides)
    return base


def _eff(ai_selectable=True, sem=None, temporal=None, **extra) -> dict:
    e = {
        "schema": "effect/1",
        "id": "video.broll.fullscreen@1",
        "version": "1.0.0",
        "slot": "V20",
        "domain": "pre",
        "kind": "layer",
        "ai_selectable": ai_selectable,
        "params": {},
    }
    if sem is not None:
        e["semantics"] = sem
    if temporal is not None:
        e["temporal"] = temporal
    e.update(extra)
    return e


class TestSemanticosObrigatorios(unittest.TestCase):
    """G6.2: semântica completa para ai_selectable=true."""

    def test_nao_ai_selectable_sem_semantica_eh_ok(self):
        """Infraestrutura (ai_selectable=false) não precisa de semantics."""
        self.assertEqual(validar_semanticas(_eff(ai_selectable=False)), [])

    def test_sem_bloco_semantica(self):
        self.assertEqual(
            [f["codigo"] for f in validar_semanticas(_eff(sem=None))],
            ["fx_sem_semantica"],
        )

    def test_intent_vazio(self):
        fs = validar_semanticas(_eff(sem=_sem(intent="")))
        self.assertIn("fx_sem_semantica", [f["codigo"] for f in fs])

    def test_llm_summary_vazio(self):
        fs = validar_semanticas(_eff(sem=_sem(llm_summary="")))
        self.assertIn("fx_sem_semantica", [f["codigo"] for f in fs])

    def test_use_menor_que_2(self):
        fs = validar_semanticas(_eff(sem=_sem(use_when=["só um"])))
        self.assertIn("fx_sem_semantica", [f["codigo"] for f in fs])

    def test_avoid_menor_que_2(self):
        fs = validar_semanticas(_eff(sem=_sem(avoid_when=["só um"])))
        self.assertIn("fx_sem_semantica", [f["codigo"] for f in fs])

    def test_examples_menor_que_2(self):
        fs = validar_semanticas(_eff(sem=_sem(examples=[{"fala": "x", "decisao": "usar"}])))
        self.assertIn("fx_sem_semantica", [f["codigo"] for f in fs])

    def test_counter_examples_menor_que_1(self):
        fs = validar_semanticas(_eff(sem=_sem(counter_examples=[])))
        self.assertIn("fx_sem_semantica", [f["codigo"] for f in fs])

    def test_typical_dur_vazio(self):
        fs = validar_semanticas(_eff(sem=_sem(typical_dur_s=None)))
        self.assertIn("fx_sem_semantica", [f["codigo"] for f in fs])

    def test_density_vazio(self):
        fs = validar_semanticas(_eff(sem=_sem(density=None)))
        self.assertIn("fx_sem_semantica", [f["codigo"] for f in fs])

    def test_detectors_menor_que_1(self):
        fs = validar_semanticas(_eff(sem=_sem(triggers={"detectors": []})))
        self.assertIn("fx_sem_semantica", [f["codigo"] for f in fs])

    def test_broll_fullscreen_passa(self):
        """O efeito já no catálogo deve validar com 0 achados."""
        import json
        p = APP / "factories" / "effects" / "lib" / "video" / "broll" / "fullscreen" / "effect.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual(validar_semanticas(data), [], validar_semanticas(data))


class TestDetectorSomenteTipo(unittest.TestCase):
    """G6.3: triggers só com tipos de detector, nunca lista de termos."""

    def test_detector_invalido(self):
        fs = validar_semanticas(_eff(sem=_sem(triggers={"detectors": ["boxing", "Benavidez"]})))
        codigos = [f["codigo"] for f in fs]
        self.assertIn("fx_detector", codigos)

    def test_detector_lexicon_valido(self):
        fs = validar_semanticas(_eff(sem=_sem(triggers={"detectors": ["lexicon:broll_eventos"]})))
        self.assertEqual([f["codigo"] for f in fs if f["codigo"] == "fx_detector"], [])

    def test_detectores_validos_mistos(self):
        fs = validar_semanticas(_eff(sem=_sem(triggers={"detectors": ["lexicon:x", "emphasis_word", "audio_peak"]})))
        self.assertEqual([f["codigo"] for f in fs if f["codigo"] == "fx_detector"], [])

    def test_lista_de_termos_fora_de_detectors_nao_eh_erro(self):
        """speech_patterns é metadado informativo, não detetor."""
        sem = _sem()
        sem["triggers"] = {"detectors": ["emphasis_word"], "speech_patterns": ["boxing", "Benavidez"]}
        fs = validar_semanticas(_eff(sem=sem))
        self.assertEqual([f["codigo"] for f in fs if f["codigo"] == "fx_detector"], [])


class TestCruzamentoContrato(unittest.TestCase):
    """G6.4: validação cruzada semantics x contrato."""

    def test_llm_summary_divergente_do_intent(self):
        fs = validar_semanticas(_eff(sem=_sem(
            intent="Mostrar a coisa nomeada em tela cheia por 1.2-2s.",
            llm_summary="Normalizar o volume de entrega para -14 LUFS",
        )))
        self.assertIn("fx_semantica_divergente", [f["codigo"] for f in fs])

    def test_typical_dur_excede_temporal_max_dur(self):
        sem = _sem(typical_dur_s=[5.0, 6.0])
        fs = validar_semanticas(_eff(sem=sem, temporal={"max_dur_s": 2.0}))
        self.assertIn("fx_semantica_divergente", [f["codigo"] for f in fs])

    def test_typical_dur_dentro_do_temporal_eh_ok(self):
        sem = _sem(typical_dur_s=[1.2, 2.0])
        fs = validar_semanticas(_eff(sem=sem, temporal={"max_dur_s": 2.0}))
        self.assertEqual([f["codigo"] for f in fs if f["codigo"] == "fx_semantica_divergente"], [])


class TestXEnumFrom(unittest.TestCase):
    """H0-11: validar_params_macro valida x-enum-from registry:motion.*."""

    def setUp(self):
        self.registry = Registry.discover()

    def test_interlude_type_valido_existe_no_registry(self):
        """motion.stat-counter existe -> OK."""
        pdef = {"x-enum-from": "registry:motion.*"}
        fs = validar_x_enum_from(self.registry, pdef, "motion.stat-counter@1", "type", "macro.interlude.ducked@1")
        self.assertEqual(fs, [])

    def test_interlude_type_inexistente_erro(self):
        """motion.inexistente não existe -> ERRO fx_param."""
        pdef = {"x-enum-from": "registry:motion.*"}
        fs = validar_x_enum_from(self.registry, pdef, "motion.inexistente@1", "type", "macro.interlude.ducked@1")
        self.assertEqual(len(fs), 1)
        self.assertEqual(fs[0]["codigo"], "fx_param")
        self.assertEqual(fs[0]["nivel"], "ERRO")
        self.assertIn("motion.inexistente", fs[0]["msg"])

    def test_interlude_type_prefixo_nao_motion_erro(self):
        """video.broll.fullscreen não casa com motion.* -> ERRO."""
        pdef = {"x-enum-from": "registry:motion.*"}
        fs = validar_x_enum_from(self.registry, pdef, "video.broll.fullscreen@1", "type", "macro.interlude.ducked@1")
        self.assertEqual(len(fs), 1)
        self.assertEqual(fs[0]["codigo"], "fx_param")
        self.assertEqual(fs[0]["nivel"], "ERRO")


if __name__ == "__main__":
    unittest.main()
