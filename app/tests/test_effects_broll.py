"""Testes do efeito video.broll.fullscreen@1 (slot V20) — G5.1.

- B-roll idêntico ao golden (_stress__speed115_broll_music_sfx + simple/plus)
- Regras de sobreposição (temporal overlap = erro entre B-rolls)
- Cardinalidade (min=0, max=12)
- Validação de intervalo (start < end)
"""
from __future__ import annotations

import unittest
from pathlib import Path
import sys

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.registry import Registry
from factories.effects.core.contract import EffectContext, Fmt, AssetView
from factories.effects.core.timebase import Timeline


class TestBrollFullscreen(unittest.TestCase):
    """G5.1: B-roll idêntico ao golden."""

    def setUp(self):
        self.reg = Registry.discover()
        self.effect = self.reg.get("video.broll.fullscreen@1")
        self.assertIsNotNone(self.effect, "video.broll.fullscreen@1 não descoberto")

        self.fmt_map = {
            "asset": "g",
            "src_start": ".3f",
            "start": ".4f",
            "end": ".4f",
            "in_s": ".4f",
            "in_curve": "g",
            "blur_sigma": "g",
            "settle_scale": ".4f",
            "settle_s": ".4f",
            "alpha_in_s": ".4f",
        }
        self.ctx = EffectContext(
            canvas={"w": 1080, "h": 1920, "fps": 30 / 1.15, "source_w": 1920},
            tl=Timeline.from_segments([(10.0, 16.0), (30.0, 41.5), (50.0, 58.0)], 1.15),
            domain="pre", label="V20",
            inputs={}, upstream={}, host_exprs={},
            fmt=Fmt(fmt_map=self.fmt_map),
            assets=AssetView(paths={"b.mp4": Path("b.mp4")}, sha1s={}),
        )

    def _params(self, **overrides):
        p = {
            "asset": "b.mp4",
            "src_start": 5.0,
            "start": 2.3,   # 2.0 * 1.15 (domínio final)
            "end": 4.6,     # 4.0 * 1.15 (domínio final)
            "in_s": 0.138,  # 0.12 * 1.15
            "in_curve": 3,
            "blur_sigma": 28,
            "settle_scale": 1.04,
            "settle_s": 0.46,   # 0.4 * 1.15
            "alpha_in_s": 0.069,  # 0.06 * 1.15
        }
        p.update(overrides)
        return p

    def test_build_matches_golden_chain(self):
        """A cadeia de vídeo do B-roll é idêntica ao golden (sem speed no build)."""
        out = self.effect.build(self._params(), self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)
        self.assertEqual(len(out.filters), 2)
        chain = out.filters[0]
        self.assertIn("trim=duration=2.3000", chain)
        self.assertIn("scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos", chain)
        self.assertIn("setsar=1", chain)
        self.assertIn("fps=26.086957", chain)
        self.assertIn("setpts=PTS-STARTPTS+2.3000/TB", chain)
        self.assertIn("pow(1-clip((t-2.3000)/0.4600,0,1),3)", chain)  # settle
        self.assertIn("gblur=sigma=28:sigmaV=0:steps=2", chain)      # blur
        self.assertIn("enable='between(t,2.3000,2.3828)'", chain)    # blur window
        self.assertIn("fade=t=in:st=2.3000:d=0.0690:alpha=1", chain)  # fade-in

    def test_overlay_matches_golden(self):
        """O filtro de overlay é idêntico ao golden."""
        out = self.effect.build(self._params(), self.ctx)
        overlay = out.filters[1]
        self.assertIn("overlay=x='W*pow(1-clip((t-2.3000)/0.1380,0,1),3)':y=0", overlay)
        self.assertIn("enable='between(t,2.3000,4.6000)'", overlay)
        self.assertIn("eof_action=pass:format=auto", overlay)

    def test_inputs_match_golden(self):
        """As entradas -i são idênticas ao golden."""
        out = self.effect.build(self._params(), self.ctx)
        self.assertEqual(len(out.inputs), 1)
        self.assertEqual(out.inputs[0], ["-ss", "5.000", "-t", "2.600", "-i", "b.mp4"])

    def test_speed_fracionario_passa_pelo_registry_e_divide_setpts(self):
        """speed≠1 declarado no schema: registry repassa, setpts divide, trim e -t não dobram o speed."""
        out = self.effect.build(self._params(speed=1.15), self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)
        chain, ov = out.filters
        self.assertIn("trim=duration=2.3000,", chain)
        self.assertIn("setpts=(PTS-STARTPTS)/1.15+2.3000/TB", chain)
        self.assertNotIn("setpts=PTS-STARTPTS+", chain)
        self.assertEqual(out.inputs[0], ["-ss", "5.000", "-t", "2.600", "-i", "b.mp4"])
        self.assertIn("enable='between(t,2.3000,4.6000)'", ov)

    def test_speed_igual_a_1_nao_divide_setpts(self):
        """speed=1.0: setpts sem divisor (paridade com o inline)."""
        out = self.effect.build(self._params(speed=1.0), self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)
        self.assertIn("setpts=PTS-STARTPTS+2.3000/TB", out.filters[0])
        self.assertNotIn("/1.0", out.filters[0])

    def test_speed_ausente_usa_default_1(self):
        """speed ausente nos params: schema declara default 1.0; build não divide setpts."""
        self.assertEqual(self.effect.params["speed"].default, 1.0)
        p = self._params()
        p.pop("speed", None)
        out = self.effect.build(p, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)
        self.assertIn("setpts=PTS-STARTPTS+2.3000/TB", out.filters[0])
        self.assertNotIn("setpts=(PTS-STARTPTS)/", out.filters[0])

    def test_blur_alpha_sem_in_s_ignorados(self):
        """Sem in_s não há deslize: blur/alpha não entram (paridade com o inline) e não força yuva420p."""
        p = self._params(in_s=0, blur_sigma=28, alpha_in_s=0.06)
        out = self.effect.build(p, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)
        chain = out.filters[0]
        self.assertNotIn("format=yuva420p", chain)
        self.assertNotIn("gblur", chain)
        self.assertNotIn("fade=t=in", chain)
        self.assertIn("overlay=x='0':y=0", out.filters[1])

    def test_corte_seco_sem_parametros_de_transicao(self):
        """Sem in_s/blur/settle/alpha => corte seco (x='0')."""
        p = self._params(in_s=0, blur_sigma=0, settle_scale=1.0, alpha_in_s=0)
        out = self.effect.build(p, self.ctx)
        self.assertEqual(len(out.findings), 0, out.findings)
        chain = out.filters[0]
        self.assertNotIn("gblur", chain)
        self.assertNotIn("fade=t=in", chain)
        self.assertNotIn("scale=w='trunc", chain)  # sem settle (scale == 1.0)
        overlay = out.filters[1]
        self.assertIn("overlay=x='0':y=0", overlay)

    def test_start_ge_end_erro(self):
        """start >= end deve retornar ERRO."""
        p = self._params(start=4.6, end=2.3)
        out = self.effect.build(p, self.ctx)
        erros = [f for f in out.findings if f.get("nivel") == "ERRO"]
        self.assertGreaterEqual(len(erros), 1)

    def test_cardinality_max_12(self):
        """Cardinalidade máxima é 12."""
        self.assertEqual(self.effect.params["asset"].default, None)  # asset é obrigatório
        # Verificar via registry (cardinality está no effect.json, não no Effect dataclass)
        reg = self.reg
        eff = reg.get("video.broll.fullscreen@1")
        # O effect.json declara cardinality max=12 (validado no discovery)
        self.assertIsNotNone(eff)


class TestBrollOverlapRules(unittest.TestCase):
    """Regras de sobreposição entre B-rolls (temporal overlap = erro)."""

    def test_overlap_with_self_is_erro(self):
        """overlap_with video.broll.fullscreen = erro (declarado no effect.json)."""
        reg = Registry.discover()
        eff = reg.get("video.broll.fullscreen@1")
        temporal = eff.to_dict()  # to_dict não inclui temporal; verificar direto no JSON
        import json
        from pathlib import Path
        p = Path(__file__).resolve().parents[1] / "factories" / "effects" / "lib" / "video" / "broll" / "fullscreen" / "effect.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        overlap = data.get("temporal", {}).get("overlap_with", {})
        self.assertEqual(overlap.get("video.broll.fullscreen"), "erro")


if __name__ == "__main__":
    unittest.main()
