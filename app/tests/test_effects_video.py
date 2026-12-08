"""Testes dos efeitos de vídeo restantes (F8a): layouts, framing, overlays, texto ASS.
Verifica build puro, parâmetros x-fmt, slot, domain e kind de cada efeito.
"""
from __future__ import annotations

import unittest
from pathlib import Path
import sys

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.registry import Registry
from factories.effects.core.contract import EffectContext, Fmt, AssetView


class TestVideoEffects(unittest.TestCase):
    """Cada efeito de vídeo produz build válido com slot/corretos."""

    def setUp(self):
        self.reg = Registry.discover()
        from factories.effects.core.timebase import Timeline
        tl = Timeline.from_segments([(10.0, 14.0), (20.0, 26.0)], 1.0)
        self.ctx = EffectContext(
            canvas={"w": 1080, "h": 1920, "fps": 30, "source_w": 1920},
            tl=tl, domain="pre", label="V10",
            inputs={}, upstream={}, host_exprs={"scale_factor": "1.0"},
            fmt=Fmt(fmt_map={}),
            assets=AssetView(),
        )

    def _get(self, eid: str):
        eff = self.reg.get(eid)
        self.assertIsNotNone(eff, f"{eid} não descoberto no registry")
        return eff

    # --- Layouts (V10, filter) ---
    def test_layout_standard(self):
        eff = self._get("V10.layout-standard@1")
        self.assertEqual(eff.slot, "V10")
        self.assertEqual(eff.kind, "filter")
        self.assertEqual(eff.domain, "pre")
        out = eff.build({}, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)
        self.assertEqual(out.out, "[bg]")

    def test_layout_split(self):
        eff = self._get("V10.layout-split@1")
        self.assertEqual(eff.slot, "V10")
        self.assertEqual(eff.kind, "filter")
        out = eff.build({}, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)
        self.assertEqual(out.out, "[vtop]")

    def test_layout_split_video(self):
        eff = self._get("V10.layout-split-video@1")
        self.assertEqual(eff.slot, "V10")
        self.assertEqual(eff.kind, "filter")
        out = eff.build({"n_vclips": 0}, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)
        self.assertEqual(out.out, "[bg]")

    def test_layout_split_cards(self):
        eff = self._get("V10.layout-split-cards@1")
        self.assertEqual(eff.slot, "V10")
        self.assertEqual(eff.kind, "filter")
        out = eff.build({}, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)
        self.assertEqual(out.out, "[bg]")

    # --- Framing (V10, modifier) ---
    def test_framing_camera_windows(self):
        eff = self._get("V10.framing-camera-windows@1")
        self.assertEqual(eff.slot, "V10")
        self.assertEqual(eff.kind, "modifier")
        out = eff.build({"cameras": "[[0,4,900],[4,8,1000]]"}, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)
        self.assertIn("cx_expr", out.exprs)
        self.assertIn("cy_expr", out.exprs)

    def test_framing_face_track(self):
        eff = self._get("V10.framing-face-track@1")
        self.assertEqual(eff.slot, "V10")
        self.assertEqual(eff.kind, "modifier")
        out = eff.build({"track": "[[0,900],[4,1000]]"}, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)
        self.assertIn("cx_expr", out.exprs)

    # --- Overlays (V40/V50/V60, layer) ---
    def test_overlay_watermark(self):
        eff = self._get("V40.overlay-watermark@1")
        self.assertEqual(eff.slot, "V40")
        self.assertEqual(eff.kind, "layer")
        self.assertEqual(eff.domain, "final")
        ctx = EffectContext(
            canvas={"w": 1080, "h": 1920, "fps": 30, "source_w": 1920},
            tl=None, domain="final", label="V40",
            inputs={}, upstream={}, host_exprs={},
            fmt=Fmt(fmt_map={}),
            assets=AssetView(paths={"wm.png": Path("wm.png")}, sha1s={}),
        )
        out = eff.build({"file": "wm.png", "position": "bottom-center", "width": 318, "margin_bottom": 160}, ctx)
        self.assertEqual(len(out.findings), 0, out.findings)

    def test_overlay_pop_slide(self):
        eff = self._get("V50.overlay-pop-slide@1")
        self.assertEqual(eff.slot, "V50")
        self.assertEqual(eff.kind, "layer")
        self.assertEqual(eff.domain, "final")
        from factories.effects.core.timebase import Timeline
        tl = Timeline.from_segments([(10.0, 14.0), (20.0, 26.0)], 1.0)
        ctx = EffectContext(
            canvas={"w": 1080, "h": 1920, "fps": 30, "source_w": 1920},
            tl=tl, domain="final", label="V50",
            inputs={}, upstream={}, host_exprs={},
            fmt=Fmt(fmt_map={}),
            assets=AssetView(paths={"pop.png": Path("pop.png")}, sha1s={}),
        )
        out = eff.build({"file": "pop.png", "at": 1.0, "duration": 2.0, "side": "right", "height": 600, "y": 800, "margin": 40, "slide_s": 0.3}, ctx)
        self.assertEqual(len(out.findings), 0, out.findings)

    def test_overlay_progress_bar(self):
        eff = self._get("V60.overlay-progress-bar@1")
        self.assertEqual(eff.slot, "V60")
        self.assertEqual(eff.kind, "layer")
        self.assertEqual(eff.domain, "pre")
        out = eff.build({"enabled": True, "height": 10, "y": 940, "color": "white@0.95", "pre_dur": 10.0}, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)

    # --- Texto ASS (V70, layer) ---
    def test_ass_render(self):
        eff = self._get("V70.text-ass-render@1")
        self.assertEqual(eff.slot, "V70")
        self.assertEqual(eff.kind, "layer")
        self.assertEqual(eff.domain, "pre")
        out = eff.build({"ass_file": "x.ass"}, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)
        self.assertEqual(out.out, "[v]")

    def test_captions_word_highlight(self):
        eff = self._get("V70.text-captions-word-highlight@1")
        self.assertEqual(eff.slot, "V70")
        self.assertEqual(eff.kind, "layer")
        out = eff.build({"ass_file": "captions.ass", "style": "limpa-1p"}, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)

    def test_hook_two_line(self):
        eff = self._get("V70.text-hook-two-line@1")
        self.assertEqual(eff.slot, "V70")
        self.assertEqual(eff.kind, "layer")
        out = eff.build({"ass_file": "hook.ass", "line1": "HOOK LINE 1", "line2": "HOOK LINE 2"}, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)

    def test_cards_lower_ass(self):
        eff = self._get("V70.text-cards-lower-ass@1")
        self.assertEqual(eff.slot, "V70")
        self.assertEqual(eff.kind, "layer")
        out = eff.build({"ass_file": "card.ass", "kind": "card", "eyebrow": "LABEL", "title": "TITLE"}, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)

    # --- Speed (V80, filter, owner=engine) ---
    def test_video_speed(self):
        eff = self._get("V80.video-speed@1")
        self.assertEqual(eff.slot, "V80")
        self.assertEqual(eff.kind, "filter")
        self.assertEqual(eff.domain, "pre")
        out = eff.build({"factor": 1.15}, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)
        self.assertEqual(out.filters, [])


if __name__ == "__main__":
    unittest.main()
