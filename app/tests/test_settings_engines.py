"""settings/engines.yaml: defaults das engines (Whisper/sheets) — ausente tolerado, malformado é erro nomeado."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from core import settings


class EnginesSettingsTests(unittest.TestCase):
    def _swap(self, engines_yaml: str | None):
        """Troca SETTINGS_ROOT por um settings tmp mínimo válido (+ engines opcional)."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "paths.yaml").write_text(
            "roots: {saida: 'C:/x', legado: 'C:/y', biblioteca: ''}\n"
            "pastas: {bruto: bruto, cortes: cortes, transcricao: transcricao, documentos: documentos}\n"
            "interno: .clippia\ninternas: {runs: runs, avaliacao: avaliacao, cameras: cameras, identidade: identidade, cache: cache}\n",
            encoding="utf-8")
        (root / "naming.yaml").write_text(
            "fontes: {download: raw.mp4, exportado: edited.mp4}\n"
            "clipes: {prefixo: x, metadados: m, assets: a, manifesto: n}\n"
            "documentos: {regras: r, fontes: f}\n",
            encoding="utf-8")
        (root / "campaigns.yaml").write_text("aliases: {}\n", encoding="utf-8")
        if engines_yaml is not None:
            (root / "engines.yaml").write_text(engines_yaml, encoding="utf-8")
        antigo = settings.SETTINGS_ROOT
        settings.SETTINGS_ROOT = root

        def restore():
            settings.SETTINGS_ROOT = antigo
            settings.reload()

        self.addCleanup(restore)
        return settings.reload()

    def test_arquivo_ausente_usa_defaults_atuais(self):
        s = self._swap(None)
        self.assertEqual(s.engines.whisper_model, "medium.en")
        self.assertEqual(s.engines.whisper_threads, 4)
        self.assertEqual(s.engines.whisper_block_s, 300.0)
        self.assertIsNone(s.engines.sheets_per_minute)
        self.assertEqual(s.engines.sheets_top_k, 24)

    def test_valores_personalizados_sao_lidos(self):
        s = self._swap(
            "schema: clippia/engines/1\n"
            "whisper: {model: large-v3, threads: 8, block_s: 240}\n"
            "sheets: {highlights_per_minute: 2, highlights_top_k: 30}\n")
        self.assertEqual(s.engines.whisper_model, "large-v3")
        self.assertEqual(s.engines.whisper_threads, 8)
        self.assertEqual(s.engines.whisper_block_s, 240.0)
        self.assertEqual(s.engines.sheets_per_minute, 2.0)
        self.assertEqual(s.engines.sheets_top_k, 30)

    def test_parcial_mistura_defaults(self):
        s = self._swap("schema: clippia/engines/1\nwhisper: {threads: 2}\n")
        self.assertEqual(s.engines.whisper_threads, 2)
        self.assertEqual(s.engines.whisper_model, "medium.en")
        self.assertEqual(s.engines.sheets_top_k, 24)

    def test_tipo_errado_e_erro_nomeado(self):
        with self.assertRaises(SystemExit) as cm:
            self._swap("schema: clippia/engines/1\nwhisper: {threads: muitas}\n")
        self.assertIn("engines", str(cm.exception))

    def test_per_minute_zero_e_erro_nomeado(self):
        with self.assertRaises(SystemExit) as cm:
            self._swap("schema: clippia/engines/1\nsheets: {highlights_per_minute: 0}\n")
        self.assertIn("engines", str(cm.exception))
        self.assertIn("highlights_per_minute", str(cm.exception))

    def test_topo_nao_mapa_e_erro_nomeado(self):
        with self.assertRaises(SystemExit) as cm:
            self._swap("- so uma lista\n")
        self.assertIn("engines", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
