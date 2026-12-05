"""settings/*.yaml é a fonte única de caminhos — sem opção de CLI para sobrescrever."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core import settings


class SettingsTests(unittest.TestCase):
    def test_le_raizes_e_pastas(self):
        s = settings.load()
        self.assertEqual(s.paths.raiz_saida.name, "Cortes")
        self.assertEqual(s.paths.pastas["bruto"], "bruto")
        self.assertEqual(s.paths.pastas["cortes"], "cortes")
        self.assertEqual(s.paths.interno, ".clippia")
        self.assertEqual(s.naming.fontes["download"], "raw.mp4")
        self.assertEqual(s.naming.fontes["exportado"], "edited.mp4")

    def test_arquivo_ausente_e_erro_duro(self):
        antigo = settings.SETTINGS_ROOT
        try:
            with tempfile.TemporaryDirectory() as tmp:
                settings.SETTINGS_ROOT = Path(tmp)
                with self.assertRaises(SystemExit):
                    settings.reload()
        finally:
            settings.SETTINGS_ROOT = antigo
            settings.reload()

    def test_campo_obrigatorio_invalido_e_erro_duro(self):
        antigo = settings.SETTINGS_ROOT
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "naming.yaml").write_text("fontes: {}\n", encoding="utf-8")
                (root / "campaigns.yaml").write_text("aliases: {}\n", encoding="utf-8")
                (root / "paths.yaml").write_text("roots: {}\n", encoding="utf-8")
                settings.SETTINGS_ROOT = root
                with self.assertRaises(SystemExit):
                    settings.reload()
        finally:
            settings.SETTINGS_ROOT = antigo
            settings.reload()


if __name__ == "__main__":
    unittest.main()
