"""Pós-revisão #5 — filhos das macros só recebem parâmetros que declaram (nome e unidade)."""
import itertools
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.registry import Registry
from factories.effects.core import compose

MACROS = ["macro.broll.smooth@1", "macro.emphasis.punch-hit@1"]


def _macro_dict(eff):
    return {"id": eff.id,
            "params": {p: {"type": d.type, "default": d.default, "enum": d.enum, "min": d.min, "max": d.max}
                       for p, d in eff.params.items()},
            "children": eff.children, "anchor": eff.anchor}


def _variantes(eff):
    """Todas as combinações de enum/bool (default nos demais): cobre todos os ramos `when`."""
    chaves, listas = [], []
    for p, d in eff.params.items():
        if d.enum:
            chaves.append(p); listas.append(list(d.enum))
        elif d.type == "bool":
            chaves.append(p); listas.append([True, False])
    for combo in itertools.product(*listas) if listas else [()]:
        yield dict(zip(chaves, combo))


class TestParamsDosFilhos(unittest.TestCase):
    def setUp(self):
        self.reg = Registry.discover()

    def test_todo_param_passado_ao_filho_e_declarado(self):
        for mid in MACROS:
            eff = self.reg.get(mid)
            for var in _variantes(eff):
                params = dict(var)
                if "asset" in eff.params:
                    params["asset"] = "asset:000000000001"
                atomicos, fs = compose.expand(_macro_dict(eff), params, registry=self.reg)
                self.assertEqual([f for f in fs if f["nivel"] == "ERRO"], [], (mid, var, fs))
                self.assertTrue(atomicos, (mid, var))
                for at in atomicos:
                    filho = self.reg.get(at.use)
                    for k in at.params:
                        self.assertIn(k, filho.params, f"{mid} passa '{k}' a {at.use}, que não o declara")

    def test_expand_acusa_param_nao_declarado_pelo_filho(self):
        macro = {"id": "macro.x@1", "params": {},
                 "children": [{"use": "video.transition.slide-in@1", "params": {"curve": 3}}]}
        _, fs = compose.expand(macro, {}, registry=self.reg)
        self.assertTrue(any(f["codigo"] == "fx_macro_param_filho_desconhecido" and f["nivel"] == "ERRO" for f in fs), fs)

    def test_ganho_do_whoosh_em_db(self):
        eff = self.reg.get("macro.broll.smooth@1")
        atomicos, _ = compose.expand(_macro_dict(eff), {"asset": "asset:000000000001"}, registry=self.reg)
        cue = [a for a in atomicos if a.use.startswith("audio.sfx.cue")][0]
        self.assertAlmostEqual(cue.params["gain_db"], -3.1, places=1)     # 0,7 linear = 20*log10(0,7) = -3,098 dB


if __name__ == "__main__":
    unittest.main()


class TestTipoDoInterlude(unittest.TestCase):
    """x-enum-from registry:motion.* do macro.interlude.ducked: type fora do catálogo é ERRO fx_param."""

    def setUp(self):
        self.reg = Registry.discover()
        self.eff = self.reg.get("macro.interlude.ducked@1")

    def _expand(self, tipo):
        return compose.expand_effect(self.eff, {"type": tipo, "type_params": {}}, registry=self.reg)

    def test_tipo_inexistente_e_erro(self):
        for ruim in ("confete", "video.broll.fullscreen@1"):
            _, fs = self._expand(ruim)
            self.assertTrue(any(f["codigo"] == "fx_param" and f["nivel"] == "ERRO" and f["campo"] == "params.type" for f in fs), (ruim, fs))

    def test_tipo_valido_passa(self):
        for ok in ("stat-counter",):
            atomicos, fs = self._expand(ok)
            self.assertEqual([f for f in fs if f["nivel"] == "ERRO"], [], (ok, fs))
