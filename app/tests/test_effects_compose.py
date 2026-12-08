"""Testes de compose.expand (macros) — PRD §8.1, gates G7.1-G7.4.

Cobre: expansao de macros (bind/when/at), origem rastreavel, ciclo,
profundidade > 2, when invalido e bind ausente.
"""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.compose import expand, expand_effect, MacroExpandError
from factories.effects.core.registry import Registry


class TestComposeExpand(unittest.TestCase):
    """Expansao de macros reais via registry (compose.expand / expand_effect)."""

    def setUp(self):
        self.reg = Registry.discover()

    def test_broll_smooth_expande_4_atomicos(self):
        """macro.broll.smooth@1 expande broll + slide-in + settle + sfx (fade-out filtrado por when)."""
        eff = self.reg.get("macro.broll.smooth@1")
        self.assertEqual(eff.kind, "macro")
        atomicos, findings = expand_effect(eff, {
            "asset": "asset:000000000001", "dur_s": 1.5, "entry": "slide", "whoosh": True,
        })
        self.assertEqual(findings, [], findings)
        usos = [a.use for a in atomicos]
        self.assertIn("video.broll.fullscreen@1", usos)
        self.assertIn("video.transition.slide-in@1", usos)
        self.assertIn("video.transition.settle@1", usos)
        self.assertIn("audio.sfx.cue@1", usos)
        self.assertNotIn("video.transition.fade-out@1", usos)  # exit=cut -> filtrado por when

    def test_broll_slow_origin_rastreavel(self):
        """G7.4: cada atomico tem origin.macro apontando o macro de origem."""
        eff = self.reg.get("macro.broll.smooth@1")
        atomicos, _ = expand_effect(eff, {"asset": "asset:x", "dur_s": 1.5})
        for a in atomicos:
            self.assertEqual(a.origin["macro"], "macro.broll.smooth@1")
            self.assertEqual(a.origin["instance"], "macro.broll.smooth@1")

    def test_punch_hit_leve_vs_forte(self):
        """when por igualdade: intensity=leve usa amount=0.1; forte usa 0.18+in_s=0.05."""
        eff = self.reg.get("macro.emphasis.punch-hit@1")
        a_leve, _ = expand_effect(eff, {"intensity": "leve", "sound": "thud"})
        usos_leve = {a.use: a.params for a in a_leve}
        self.assertEqual(usos_leve["video.zoom.punch-in@1"]["amount"], 0.1)
        self.assertNotIn("in_s", usos_leve["video.zoom.punch-in@1"])

        a_forte, _ = expand_effect(eff, {"intensity": "forte", "sound": "pop"})
        usos_forte = {a.use: a.params for a in a_forte}
        self.assertEqual(usos_forte["video.zoom.punch-in@1"]["amount"], 0.18)
        self.assertEqual(usos_forte["video.zoom.punch-in@1"]["in_s"], 0.05)
        # sfx bind resolve $sound
        self.assertEqual(usos_forte["audio.sfx.cue@1"]["sound"], "pop")
        self.assertEqual(usos_forte["audio.sfx.cue@1"]["gain_db"], -4)

    def test_interlude_ducked_bind_type(self):
        """motion.$type@1 resolve $type no `use` e $type_params em bind.params."""
        eff = self.reg.get("macro.interlude.ducked@1")
        atomicos, _ = expand_effect(eff, {
            "type": "stat-counter", "type_params": {"from": 1, "to": 4},
            "dur_s": 2.0, "duck_db": -9,
        })
        usos = {a.use: a.params for a in atomicos}
        self.assertEqual(usos["motion.stat-counter@1"], {"params": {"from": 1, "to": 4}})
        self.assertEqual(usos["audio.music.duck-window@1"]["gain_db"], -9)
        # dur do `at` resolvido via bind (valor bruto, float 2.0)
        self.assertEqual(atomicos[0].anchor["dur"], 2.0)

    def test_when_invalido_param_desconhecido(self):
        """when referenciando parametro inexistente = fx_when_invalido ERRO."""
        macro = {
            "id": "macro.teste@1", "params": {"x": {"type": "string", "default": "a"}},
            "children": [{"use": "video.broll.fullscreen@1", "when": {"inexistente": "x"}}],
        }
        atomicos, findings = expand(macro, {})
        self.assertEqual(atomicos, [])
        self.assertTrue(any(f["codigo"] == "fx_when_invalido" and f["nivel"] == "ERRO" for f in findings), findings)

    def test_bind_param_ausente(self):
        """bind referenciando parametro sem default e sem valor na instancia = fx_when_invalido ERRO."""
        macro = {
            "id": "macro.teste@1", "params": {"obrig": {"type": "string"}},
            "children": [{"use": "audio.sfx.cue@1", "bind": {"sound": "$obrig"}}],
        }
        atomicos, findings = expand(macro, {})
        self.assertEqual(atomicos, [])
        self.assertTrue(any(f["codigo"] == "fx_when_invalido" for f in findings), findings)

    def test_quando_desabilitado_por_when(self):
        """when nao satisfeito -> child nao entra na expansao."""
        macro = {
            "id": "macro.teste@1", "params": {"modo": {"type": "string", "default": "off"}},
            "children": [
                {"use": "video.broll.fullscreen@1", "when": {"modo": "on"}},
                {"use": "audio.sfx.cue@1", "when": {"modo": "off"}},
            ],
        }
        atomicos, _ = expand(macro, {})
        usos = [a.use for a in atomicos]
        self.assertNotIn("video.broll.fullscreen@1", usos)
        self.assertIn("audio.sfx.cue@1", usos)


class TestComposeCicloProfundidade(unittest.TestCase):
    """Ciclo e profundidade (PRD §8.1): ciclo = fx_macro_ciclo; >2 = fx_macro_profundidade."""

    def _macro(self, mid, children):
        return {"id": mid, "params": {}, "children": children}

    def _child(self, use, when=None, bind=None, at=None):
        c = {"use": use}
        if when is not None:
            c["when"] = when
        if bind is not None:
            c["bind"] = bind
        if at is not None:
            c["at"] = at
        return c

    def _reg_macros(self, **macros):
        """Registry fake que retorna os macros informados; qualquer outro id
        vira um efeito nao-macro (layer) se estiver na lista, senao None."""
        nao_macros = {"video.broll.fullscreen@1": "layer", "audio.sfx.cue@1": "event"}

        class Reg:
            def get(self, use):
                if use in macros:
                    m = macros[use]
                    return SimpleNamespace(kind="macro", id=m["id"], children=m["children"],
                                           params={}, anchor=None)
                if use in nao_macros:
                    return SimpleNamespace(kind=nao_macros[use], id=use, children=[], params={},
                                           anchor=None, host=None)
                return None
        return Reg()

    def test_ciclo_macro(self):
        """A -> B -> A = fx_macro_ciclo ERRO."""
        a = self._macro("macro.a@1", [self._child("macro.b@1")])
        b = self._macro("macro.b@1", [self._child("macro.a@1")])
        atomicos, findings = expand(a, {}, registry=self._reg_macros(
            **{"macro.a@1": a, "macro.b@1": b}))
        self.assertEqual(atomicos, [])
        self.assertTrue(any(f["codigo"] == "fx_macro_ciclo" and f["nivel"] == "ERRO" for f in findings), findings)

    def test_profundidade_2_ok(self):
        """A(0) -> B(1) -> video.broll.fullscreen (nao-macro) = OK, profundidade <= 2."""
        b = self._macro("macro.b@1", [self._child("video.broll.fullscreen@1")])
        a = self._macro("macro.a@1", [self._child("macro.b@1")])
        atomicos, findings = expand(a, {}, registry=self._reg_macros(
            **{"macro.a@1": a, "macro.b@1": b}))
        self.assertEqual(findings, [], findings)
        self.assertEqual(len(atomicos), 1)
        self.assertEqual(atomicos[0].use, "video.broll.fullscreen@1")
        self.assertEqual(atomicos[0].origin["macro"], "macro.b@1")

    def test_profundidade_3_erro(self):
        """A(0)->B(1)->C(2 macro)->D(3 macro) = fx_macro_profundidade ERRO ao tentar expandir D."""
        d = self._macro("macro.d@1", [self._child("video.broll.fullscreen@1")])
        c = self._macro("macro.c@1", [self._child("macro.d@1")])
        b = self._macro("macro.b@1", [self._child("macro.c@1")])
        a = self._macro("macro.a@1", [self._child("macro.b@1")])
        atomicos, findings = expand(a, {}, registry=self._reg_macros(
            **{"macro.a@1": a, "macro.b@1": b, "macro.c@1": c, "macro.d@1": d}))
        self.assertEqual(atomicos, [])
        self.assertTrue(any(f["codigo"] == "fx_macro_profundidade" and f["nivel"] == "ERRO" for f in findings), findings)


if __name__ == "__main__":
    unittest.main()
