"""Pós-revisão #6 — som padrão das macros resolve (sem ERRO D13 fx_som_desconhecido)."""
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.registry import Registry
from factories.effects.core import compose
from factories.effects.core.contract import AssetView, EffectContext, Fmt

MACROS = ["macro.broll.smooth@1", "macro.emphasis.punch-hit@1"]


def _macro_dict(eff):
    return {"id": eff.id,
            "params": {p: {"type": d.type, "default": d.default, "enum": d.enum, "min": d.min, "max": d.max}
                       for p, d in eff.params.items()},
            "children": eff.children, "anchor": eff.anchor}


class TestSomPadraoResolve(unittest.TestCase):
    def setUp(self):
        self.reg = Registry.discover()

    def test_defaults_das_macros_sao_ids_de_som_conhecidos(self):
        from factories.effects.lib.audio.sfx.cue.build import _som_conhecido
        for mid, p in (("macro.broll.smooth@1", "whoosh_sound"), ("macro.emphasis.punch-hit@1", "sound")):
            padrao = self.reg.get(mid).params[p].default
            self.assertTrue(_som_conhecido(padrao, AssetView()), f"{mid}.{p} default {padrao!r} não resolve")

    def test_macro_com_params_padrao_nao_gera_erro_de_som(self):
        for mid in MACROS:
            eff = self.reg.get(mid)
            params = {"asset": "asset:000000000001"} if "asset" in eff.params else {}
            atomicos, _ = compose.expand(_macro_dict(eff), params, registry=self.reg)
            for at in atomicos:
                if not at.use.startswith("audio.sfx.cue"):
                    continue
                filho = self.reg.get(at.use)
                ps = dict(at.params); ps.setdefault("at", 2.0)
                ctx = EffectContext(canvas={}, tl=None, domain="final", label="A20", inputs={}, upstream={},
                                    host_exprs={}, fmt=Fmt({}),
                                    assets=AssetView(paths={"synth:thud": Path("synth.wav")}))
                out = filho.build(ps, ctx)
                self.assertEqual([f for f in out.findings if f["nivel"] == "ERRO"], [], (mid, out.findings))


if __name__ == "__main__":
    unittest.main()
