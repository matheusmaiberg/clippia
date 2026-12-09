"""Cache de sons `synth:` fica fora de ASSETS_ROOT (biblioteca é só leitura)."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from unittest import mock

from factories.edit import sfx_bus


class TestSynthCache(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg ausente")
    def test_sintetiza_no_cache_pedido_sem_tocar_a_biblioteca(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_assets = root / "assets"
            cache = root / "cache"
            fake_assets.mkdir()
            with mock.patch.object(sfx_bus, "ASSETS_ROOT", fake_assets):
                out, findings = sfx_bus.resolve_sounds_from_manifest(["thud"], cache_dir=cache)

            self.assertEqual(findings, [])
            self.assertEqual(out["thud"], cache / "thud.wav")
            self.assertTrue((cache / "thud.wav").exists())
            self.assertFalse((fake_assets / "sons" / "_synth_cache").exists())


if __name__ == "__main__":
    unittest.main()
