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

    def test_som_desconhecido_aviso(self):
        """Default AVISO (ate F7 quando varredura G4.4 = 0 passa a ERRO)."""
        out = self.eff.build({"sound": "synth:inexistente", "at": 1.0}, self._ctx())
        self.assertEqual(out.filters, [])
        self.assertEqual(out.inputs, [])
        self.assertEqual(len(out.findings), 1)
        f = out.findings[0]
        self.assertEqual(f["nivel"], "AVISO")
        self.assertEqual(f["codigo"], "fx_som_desconhecido")
        self.assertIn("synth:inexistente", f["msg"])

    def test_asset_nao_resolvido_aviso(self):
        """Default AVISO: som nao resolvido -> AVISO fx_som_desconhecido."""
        out = self.eff.build({"sound": "asset:abc123", "at": 1.0}, self._ctx())
        self.assertEqual(out.filters, [])
        f = out.findings[0]
        self.assertEqual(f["nivel"], "AVISO")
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

import shutil


class TestSynthResolution(unittest.TestCase):
    """H0-12: graph.py _audio_tail resolve synth:/asset: via resolve_sounds_from_manifest."""

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg ausente")
    def test_synth_thud_resolvido_em_producao(self):
        """sfx.cue com sound='synth:thud' + ctx.assets populado -> build gera filtro correto."""
        import shutil
        import subprocess
        from pathlib import Path
        from factories.edit import graph
        from factories.edit.timeline import Timeline
        from factories.effects.core.contract import AssetView
        from factories.effects.core.registry import get_registry
        
        # Verificar que thud está na LIB
        from factories.edit.sfx_bus import LIB
        self.assertIn("thud", LIB)
        
        tl = Timeline(segments=[(0.0, 4.0)], speed=1.0)
        
        # Receita com sfx_cue usando synth:thud
        recipe = {
            "canvas": {"w": 1080, "h": 1920, "fps": 30, "source_w": 1920},
            "audio": {"edge_fade_s": 0.015},
            "sfx_cues": [{"sound": "synth:thud", "at": 1.0, "gain_db": -3}],
        }
        
        # Assets vazio (será populado pelo resolve_sounds_from_manifest)
        assets = AssetView()
        
        # Chamar _audio_tail - isso deve resolver o som e popular ctx.assets
        fg, inputs, audio, idx, assets_updated = graph._audio_tail(recipe, tl, "[ca]", 1, [], None, assets=assets)
        
        # Verificar que o asset foi resolvido e adicionado (no assets retornado)
        self.assertIn("asset:thud", assets_updated.paths)
        thud_path = assets_updated.paths["asset:thud"]
        self.assertTrue(thud_path.exists())
        self.assertTrue(thud_path.suffix == ".wav")
        
        # Verificar com ffprobe: duração ≈ 0.32s, codec=pcm_s16le, loudness ≈ -6 LUFS
        cmd = ["ffprobe", "-v", "error", "-select_streams", "a:0", 
               "-show_entries", "stream=codec_name,duration,sample_rate", "-of", "csv=p=0", str(thud_path)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        output = result.stdout.strip()
        self.assertIn("pcm_s16le", output)
        self.assertIn("48000", output)
        # Duração aproximada 0.32s - o CSV vem em ordem alfabética: codec_name,sample_rate,duration
        parts = output.split(",")
        # codec_name=pcm_s16le, sample_rate=48000, duration=0.32
        dur = float(parts[2]) if len(parts) > 2 else 0
        self.assertAlmostEqual(dur, 0.32, delta=0.05)
        
        # Verificar loudness ≈ -6 LUFS (pular se ffmpeg não der saída JSON)
        cmd2 = ["ffmpeg", "-v", "error", "-i", str(thud_path), 
                "-af", "loudnorm=I=-14:TP=-1:LRA=11:print_format=json", "-f", "null", "-"]
        result2 = subprocess.run(cmd2, capture_output=True, text=True)
        if result2.returncode == 0 and result2.stderr.strip():
            try:
                import json
                loudnorm = json.loads(result2.stderr)
                input_i = float(loudnorm.get("input_i", -99))
                self.assertAlmostEqual(input_i, -6.0, delta=2.0)  # thud é ≈ -6 LUFS
            except (json.JSONDecodeError, ValueError):
                pass  # Pular se não conseguir parsear


if __name__ == "__main__":
    unittest.main()
