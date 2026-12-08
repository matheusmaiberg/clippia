"""Testes de audio F4 (G4.1-G4.3):
- audio.edge.segment-fade: 3 modos (fade_in, fade_out, ambos)
- audio.sfx.cue: synth conhecido, asset conhecido, som desconhecido -> AVISO fx_som_desconhecido
- audio.music.bed-ducked: trilha com ducking
"""
import unittest
from pathlib import Path
import sys

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.registry import Registry
from factories.effects.core.contract import EffectContext, Fmt, AssetView


def _ctx(fmt_map=None, assets=None, tl=None, domain="final", label="A30"):
    from factories.edit.timeline import Timeline
    return EffectContext(
        canvas={"w": 1080, "h": 1920, "fps": 30, "source_w": 1920},
        tl=tl or Timeline(segments=[(0.0, 10.0)], speed=1.0),
        domain=domain, label=label,
        inputs={}, upstream={}, host_exprs={},
        fmt=Fmt(fmt_map=fmt_map or {}),
        assets=assets or AssetView(),
    )


class TestSegmentFade(unittest.TestCase):
    """G4.1: audio.edge.segment-fade — 3 modos de fade (dominio pre)."""

    def setUp(self):
        self.eff = Registry.discover().get("audio.edge.segment-fade@1")
        self.assertIsNotNone(self.eff)
        self.ctx = _ctx({"fade_in_s": ".3f", "fade_out_s": ".3f", "duration_s": ".3f"}, domain="pre", label="A10")

    def _fade(self, fade_in_s, fade_out_s, duration_s):
        return self.eff.build({"fade_in_s": fade_in_s, "fade_out_s": fade_out_s, "duration_s": duration_s}, self.ctx)

    def test_somente_fade_in(self):
        out = self._fade(0.3, 0.0, 4.0)
        self.assertEqual(out.filters, ["afade=t=in:st=0:d=0.300,afade=t=out:st=4.000:d=0.000"])

    def test_somente_fade_out(self):
        out = self._fade(0.0, 0.5, 4.0)
        self.assertEqual(out.filters, ["afade=t=in:st=0:d=0.000,afade=t=out:st=3.500:d=0.500"])

    def test_fade_in_e_out(self):
        out = self._fade(0.015, 0.015, 4.0)
        self.assertEqual(out.filters, ["afade=t=in:st=0:d=0.015,afade=t=out:st=3.985:d=0.015"])


class TestSfxCue(unittest.TestCase):
    """G4.2/G4.3: audio.sfx.cue — synth/asset conhecidos, desconhecido -> AVISO."""

    def setUp(self):
        self.eff = Registry.discover().get("audio.sfx.cue@1")
        self.assertIsNotNone(self.eff)
        self.fmt_map = {"gain_db": "g", "skip_s": ".3f"}

    def _ctx(self, assets=None, domain="final", label="A20"):
        return _ctx(self.fmt_map, assets=assets, domain=domain, label=label)

    def test_synth_conhecido(self):
        assets = AssetView(paths={"synth:thud": Path("cache/synth/thud.wav")}, sha1s={"synth:thud": "abc"})
        out = self.eff.build({"sound": "synth:thud", "at": 1.0, "gain_db": -4, "skip_s": 0.0}, self._ctx(assets))
        self.assertEqual(len(out.filters), 1)
        self.assertIn("atrim=start=0.000", out.filters[0])
        self.assertIn("adelay=1000|1000|1000", out.filters[0])
        self.assertIn("volume=0.630957", out.filters[0])  # -4 dB -> ~0.63 linear
        self.assertEqual(out.out, "[asfx]")
        self.assertEqual(out.inputs, [["-i", "cache/synth/thud.wav"]])

    def test_asset_conhecido(self):
        assets = AssetView(paths={"asset:abcd1234": Path("sons/abcd1234.wav")}, sha1s={"asset:abcd1234": "abcd1234"})
        out = self.eff.build({"sound": "asset:abcd1234", "at": 0.5}, self._ctx(assets))
        self.assertEqual(len(out.filters), 1)
        self.assertIn("adelay=500|500|500", out.filters[0])
        self.assertIn("volume=1", out.filters[0])

    def test_som_desconhecido_erro(self):
        """D13 (apos varredura G4.4 = 0): som desconhecido -> ERRO fx_som_desconhecido."""
        out = self.eff.build({"sound": "synth:inexistente", "at": 1.0}, self._ctx())
        self.assertEqual(out.filters, [])
        self.assertEqual(out.inputs, [])
        self.assertEqual(len(out.findings), 1)
        f = out.findings[0]
        self.assertEqual(f["nivel"], "ERRO")
        self.assertEqual(f["codigo"], "fx_som_desconhecido")
        self.assertIn("synth:inexistente", f["msg"])

    def test_asset_nao_resolvido_erro(self):
        """D13: som nao resolvido -> ERRO fx_som_desconhecido."""
        out = self.eff.build({"sound": "asset:abc123", "at": 1.0}, self._ctx())
        self.assertEqual(out.filters, [])
        f = out.findings[0]
        self.assertEqual(f["nivel"], "ERRO")
        self.assertEqual(f["codigo"], "fx_som_desconhecido")


class TestBedDucked(unittest.TestCase):
    """audio.music.bed-ducked: trilha com ducking (dominio final)."""

    def setUp(self):
        self.eff = Registry.discover().get("audio.music.bed-ducked@1")
        self.assertIsNotNone(self.eff)
        self.fmt_map = {"gain_db": "g", "duck_db": "g", "attack_s": ".3f", "release_s": ".3f", "start_s": ".3f"}

    def _ctx(self, assets=None):
        return _ctx(self.fmt_map, assets=assets, domain="final", label="A30")

    def test_trilha_com_duck(self):
        assets = AssetView(paths={"asset:aaaa0000": Path("sons/bed.mp3")}, sha1s={"asset:aaaa0000": "aaaa0000"})
        out = self.eff.build({
            "file": "asset:aaaa0000", "start_s": 3.0, "gain_db": -12, "duck_db": -9,
            "attack_s": 0.015, "release_s": 0.45,
        }, self._ctx(assets))
        self.assertEqual(len(out.filters), 2)
        self.assertIn("atrim=start=3.000", out.filters[0])
        self.assertIn("volume=0.251", out.filters[0])   # -12 dB -> linear
        self.assertIn("afade=t=in:st=0:d=1.0", out.filters[0])
        self.assertIn("sidechaincompress=threshold=0.354813:ratio=10", out.filters[1])   # duck_db=-9 dB -> linear
        self.assertIn("attack=15.000", out.filters[1])                                     # 0.015 s -> 15 ms
        self.assertIn("release=450.000", out.filters[1])                                   # 0.45 s -> 450 ms
        self.assertEqual(out.inputs, [["-i", "sons/bed.mp3"]])


# AssetView.replace_assets nao existe no contract; adicionamos um helper de teste
def _replace_assets(self, assets: AssetView) -> AssetView:
    return AssetView(paths=dict(assets.paths), sha1s=dict(assets.sha1s))


AssetView.replace_assets = _replace_assets


if __name__ == "__main__":
    unittest.main()
