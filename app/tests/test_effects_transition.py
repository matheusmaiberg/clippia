"""Testes dos efeitos de transição video.transition.{slide-in,settle,fade-out}@1.

- Cada transição produz a expressão esperada (host expression)
- Host é video.broll.fullscreen (slot V20)
"""
from __future__ import annotations

import unittest
from pathlib import Path
import sys

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.registry import Registry
from factories.effects.core.contract import EffectContext, Fmt, AssetView


class TestTransitions(unittest.TestCase):
    """As 3 transições produzem expressões corretas para o host B-roll."""

    def setUp(self):
        self.reg = Registry.discover()
        self.fmt_map = {
            "in_s": ".4f", "in_curve": "g", "blur_sigma": "g", "alpha_in_s": ".4f",
            "scale": ".4f", "settle_s": ".4f", "out_s": ".4f",
        }
        self.ctx = EffectContext(
            canvas={"w": 1080, "h": 1920, "fps": 30, "source_w": 1920},
            tl=None, domain="pre", label="V20",
            inputs={}, upstream={}, host_exprs={},
            fmt=Fmt(fmt_map=self.fmt_map),
            assets=AssetView(),
        )

    def test_slide_in_expressions(self):
        """slide-in produz alpha_in, blur_sigma e slide_x."""
        eff = self.reg.get("video.transition.slide-in@1")
        self.assertIsNotNone(eff)
        out = eff.build({
            "in_s": 0.12, "in_curve": 3, "blur_sigma": 28, "alpha_in_s": 0.06,
        }, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)
        self.assertIn("alpha_in", out.exprs)
        self.assertIn("blur_sigma", out.exprs)
        self.assertIn("slide_x", out.exprs)
        # alpha_in: rampa de 0 a 1 durante alpha_in_s
        self.assertEqual(out.exprs["alpha_in"], "if(lt(t,0.0600),t/0.0600,1)")
        # blur_sigma: sigma ativo durante 60% do deslize
        self.assertEqual(out.exprs["blur_sigma"], "if(lt(t,0.0720),28,0)")
        # slide_x: deslize da direita
        self.assertEqual(out.exprs["slide_x"], "W*pow(1-clip(t/0.1200,0,1),3)")
        # Host deve ser video.broll.fullscreen
        self.assertEqual(eff.host.family, "video.broll.fullscreen")

    def test_settle_expression(self):
        """settle produz scale que converge para 1.0."""
        eff = self.reg.get("video.transition.settle@1")
        self.assertIsNotNone(eff)
        out = eff.build({"scale": 1.04, "settle_s": 0.4}, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)
        self.assertIn("scale_settle", out.exprs)
        # 1 + (1.04-1) * pow(1 - clip(t/0.4,0,1), 3)
        self.assertEqual(out.exprs["scale_settle"], "1+0.0400*pow(1-clip(t/0.4000,0,1),3)")
        self.assertEqual(eff.host.family, "video.broll.fullscreen")

    def test_fade_out_expression(self):
        """fade-out produz expressão de fade to black com placeholder END."""
        eff = self.reg.get("video.transition.fade-out@1")
        self.assertIsNotNone(eff)
        out = eff.build({"out_s": 0.15}, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)
        self.assertIn("fade_out", out.exprs)
        # if(lt(t,END-0.1500),1,(END-t)/0.1500)
        self.assertEqual(out.exprs["fade_out"], "if(lt(t,END-0.1500),1,(END-t)/0.1500)")
        self.assertEqual(eff.host.family, "video.broll.fullscreen")

    def test_transitions_are_modifiers_in_slot_v20(self):
        """Todas as 3 transições estão no slot V20 (host video.broll.fullscreen)."""
        for tid in ["video.transition.slide-in@1", "video.transition.settle@1", "video.transition.fade-out@1"]:
            eff = self.reg.get(tid)
            self.assertIsNotNone(eff, f"{tid} não descoberto")
            self.assertEqual(eff.slot, "V20")
            self.assertEqual(eff.domain, "pre")
            self.assertEqual(eff.host.family, "video.broll.fullscreen")


if __name__ == "__main__":
    unittest.main()
