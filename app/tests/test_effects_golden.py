"""Golden tests para efeitos (G2.1) — compara saída do efeito com golden byte-idêntico."""
import unittest
from pathlib import Path
import sys

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.registry import Registry
from factories.effects.core.contract import EffectContext, Fmt, AssetView


class TestEffectsGolden(unittest.TestCase):
    """Testes de golden para efeitos migrados — G2.1."""

    def setUp(self):
        self.reg = Registry.discover()
        self.effect = self.reg.get("audio.loudness.loudnorm@1")
        self.assertIsNotNone(self.effect, "Efeito audio.loudness.loudnorm@1 não encontrado no registry")

        self.fmt_map = {
            "I": "g", "TP": "g", "LRA": "g",
            "measured_I": ".1f", "measured_TP": ".1f", "measured_LRA": ".1f",
            "measured_thresh": ".1f", "offset": ".1f",
        }
        self.ctx = EffectContext(
            canvas={}, tl=None,
            domain="final", label="A90",
            inputs={}, upstream={}, host_exprs={},
            fmt=Fmt(fmt_map=self.fmt_map),
            assets=AssetView(),
        )
        self.golden_dir = APP / "tests" / "golden" / "effects"

    def _load_golden(self, name: str) -> str:
        """Carrega arquivo golden."""
        path = self.golden_dir / f"audio.loudness.loudnorm.{name}.filter.txt"
        self.assertTrue(path.exists(), f"Golden não encontrado: {path}")
        return path.read_text(encoding="utf-8").strip()

    def test_loudnorm_one_pass_golden(self):
        """G2.1: one_pass mode produz filtro idêntico ao golden."""
        params = {"I": -14, "TP": -1.5, "LRA": 11, "mode": "one_pass"}
        result = self.effect.build(params, self.ctx)
        self.assertEqual(len(result.filters), 1)
        self.assertEqual(result.filters[0], self._load_golden("one_pass"))

    def test_loudnorm_analyze_golden(self):
        """G2.1: analyze mode produz filtro idêntico ao golden."""
        params = {"I": -14, "TP": -1.5, "LRA": 11, "mode": "analyze"}
        result = self.effect.build(params, self.ctx)
        self.assertEqual(len(result.filters), 1)
        self.assertEqual(result.filters[0], self._load_golden("analyze"))

    def test_loudnorm_linear_golden(self):
        """G2.1: linear mode produz filtro idêntico ao golden."""
        params = {
            "I": -14, "TP": -1.5, "LRA": 11, "mode": "linear",
            "measured_I": "-16.5", "measured_TP": "-2.1",
            "measured_LRA": "8.5", "measured_thresh": "-28.3", "offset": "2.5",
        }
        result = self.effect.build(params, self.ctx)
        self.assertEqual(len(result.filters), 1)
        self.assertEqual(result.filters[0], self._load_golden("linear"))


if __name__ == "__main__":
    unittest.main()