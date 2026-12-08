"""Pós-revisão #7 — compose.expand valida os params do chamador e propaga âncora/offset em macros aninhadas."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.compose import expand, expand_effect
from factories.effects.core.registry import Registry

ASSET = "asset:000000000001"


def _codigos(fs):
    return {f["codigo"] for f in fs}


class TestParamsDoChamador(unittest.TestCase):
    def setUp(self):
        self.reg = Registry.discover()
        self.eff = self.reg.get("macro.broll.smooth@1")

    def _exp(self, params):
        return expand_effect(self.eff, params, registry=self.reg)

    def test_params_validos_sem_achado(self):
        at, fs = self._exp({"asset": ASSET, "dur_s": 1.5, "entry": "slide"})
        self.assertEqual(fs, [])
        self.assertTrue(at)

    def test_acima_do_maximo(self):
        at, fs = self._exp({"asset": ASSET, "dur_s": 10})
        self.assertIn("fx_param", _codigos(fs))
        self.assertEqual(at, [])
        self.assertTrue(all(f["nivel"] == "ERRO" for f in fs))

    def test_abaixo_do_minimo(self):
        _, fs = self._exp({"asset": ASSET, "dur_s": 0.5})
        self.assertIn("fx_param", _codigos(fs))

    def test_enum_invalido_nao_descarta_filhos_em_silencio(self):
        at, fs = self._exp({"asset": ASSET, "entry": "slid"})
        self.assertIn("fx_param", _codigos(fs))
        self.assertEqual(at, [])                      # nada de macro "parcial": o erro é o resultado

    def test_tipo_errado(self):
        _, fs = self._exp({"asset": ASSET, "dur_s": "2"})
        self.assertIn("fx_param", _codigos(fs))
        _, fs = self._exp({"asset": ASSET, "whoosh": "sim"})
        self.assertIn("fx_param", _codigos(fs))

    def test_nome_desconhecido(self):
        _, fs = self._exp({"asset": ASSET, "duracao": 1.5})
        self.assertIn("fx_param_desconhecido", _codigos(fs))

    def test_obrigatorio_ausente(self):
        _, fs = self._exp({"dur_s": 1.5})
        self.assertTrue(any(f["codigo"] == "fx_param" and "asset" in f["msg"] for f in fs), fs)

    def test_when_com_valor_fora_do_enum_e_erro(self):
        macro = {"id": "macro.x@1",
                 "params": {"entry": {"type": "string", "enum": ["slide", "cut"], "default": "slide"}},
                 "children": [{"use": "video.transition.settle@1", "when": {"entry": "slde"}}]}
        _, fs = expand(macro, {}, registry=self.reg)
        self.assertIn("fx_when_invalido", _codigos(fs))


class TestAninhado(unittest.TestCase):
    """Macro dentro de macro: o `at` do pai (âncora, offset, dur) é propagado aos atômicos do sub-macro."""

    def setUp(self):
        self.real = Registry.discover()
        sub = NS(kind="macro", id="macro.sub@1",
                 params={},
                 children=[
                     {"use": "video.transition.settle@1", "at": {"anchor": "start", "offset_s": 0.5}},
                     {"use": "video.transition.fade-out@1", "at": {"anchor": "start", "offset_s": 0.0, "dur": 0.3}},
                 ],
                 anchor={"type": "word"})
        outer = self

        class Reg:
            def get(self, use):
                return sub if use == "macro.sub@1" else outer.real.get(use)
        self.reg = Reg()

    def test_offset_e_dur_do_pai_chegam_aos_atomicos(self):
        macro = {"id": "macro.pai@1", "params": {}, "children": [
            {"use": "macro.sub@1", "at": {"anchor": "start", "offset_s": 2.0, "dur": 1.5}}]}
        at, fs = expand(macro, {}, registry=self.reg)
        self.assertEqual(fs, [], fs)
        por_uso = {a.use: a for a in at}
        settle, fade = por_uso["video.transition.settle@1"], por_uso["video.transition.fade-out@1"]
        self.assertEqual(settle.anchor["anchor"], "start")
        self.assertAlmostEqual(settle.anchor["offset_s"], 2.5)         # 2.0 do pai + 0.5 próprio
        self.assertAlmostEqual(settle.anchor["dur"], 1.5)              # herdou a dur do pai
        self.assertAlmostEqual(fade.anchor["offset_s"], 2.0)
        self.assertAlmostEqual(fade.anchor["dur"], 0.3)                # dur própria vence
        self.assertEqual(fade.origin["macro"], "macro.sub@1")

    def test_pai_sem_at_nao_altera_o_sub(self):
        macro = {"id": "macro.pai@1", "params": {}, "children": [{"use": "macro.sub@1"}]}
        at, fs = expand(macro, {}, registry=self.reg)
        por_uso = {a.use: a for a in at}
        self.assertAlmostEqual(por_uso["video.transition.settle@1"].anchor["offset_s"], 0.5)


if __name__ == "__main__":
    unittest.main()
