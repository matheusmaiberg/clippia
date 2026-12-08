"""Pós-revisão #10 — registry em cache no nível de módulo (get_registry/reset_registry): um discover por processo, não um por cue."""
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.edit import graph
from factories.edit.timeline import Timeline
from factories.effects.core import registry as R
from factories.effects.core.contract import AssetView


class _Contador:
    def __init__(self):
        self.n = 0
        self.orig = R.Registry.discover.__func__

    def __enter__(self):
        outer = self

        def contado(cls, *a, **k):
            outer.n += 1
            return outer.orig(cls, *a, **k)
        R.Registry.discover = classmethod(contado)
        R.reset_registry()
        return self

    def __exit__(self, *exc):
        R.Registry.discover = classmethod(self.orig)
        R.reset_registry()


class TestCache(unittest.TestCase):
    def test_get_registry_devolve_a_mesma_instancia(self):
        R.reset_registry()
        a = R.get_registry()
        self.assertIs(a, R.get_registry())
        R.reset_registry()
        self.assertIsNot(a, R.get_registry())

    def test_reexportado_no_graph(self):
        self.assertIs(graph.get_registry, R.get_registry)
        self.assertIs(graph.reset_registry, R.reset_registry)

    def test_cadeia_de_audio_com_varios_cues_descobre_uma_vez(self):
        recipe = {"canvas": {"w": 1080, "h": 1920}, "audio": {"edge_fade_s": 0.015, "loudnorm": {"I": -14, "TP": -1.5, "LRA": 11}},
                  "sfx_cues": [{"sound": "synth:thud", "at": float(i)} for i in range(1, 6)],
                  "music_bed": {"file": "asset:aaaaaaaaaaaa", "start_s": 0.0}}
        assets = AssetView(paths={"synth:thud": Path("t.wav"), "asset:aaaaaaaaaaaa": Path("m.wav")})
        tl = Timeline([(0.0, 8.0)], 1.0)
        with _Contador() as c:
            graph._audio_tail(recipe, tl, "[ca]", 1, [], None, assets=assets)
            graph._audio_tail(recipe, tl, "[ca]", 1, [], None, assets=assets)
        self.assertEqual(c.n, 1, f"Registry.discover() chamado {c.n}x")


if __name__ == "__main__":
    unittest.main()
