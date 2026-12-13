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


class CampaignDomainsTests(unittest.TestCase):
    """Mapa opcional `domains:` em campaigns.yaml (schema clippia/campaigns/1, aditivo): valida contra o
    enum DOMAINS (core.asset_schema) e default 'general' (sem filtro)."""

    def _swap(self, campaigns_yaml: str):
        """Troca SETTINGS_ROOT por um settings tmp (restauração registrada ANTES de qualquer reload)."""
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
            "clipes: {prefixo: C, metadados: _fontes, assets: assets, manifesto: _manifest}\n"
            "documentos: {regras: REGRAS.md, fontes: fontes.yaml}\n", encoding="utf-8")
        (root / "campaigns.yaml").write_text(campaigns_yaml, encoding="utf-8")
        antigo = settings.SETTINGS_ROOT
        settings.SETTINGS_ROOT = root
        self.addCleanup(self._restore, antigo)          # registrado antes do reload (pode levantar SystemExit)
        settings.reload()

    def _restore(self, antigo):
        settings.SETTINGS_ROOT = antigo
        settings.reload()

    def test_campaigns_yaml_real_tem_domains_validos(self):
        s = settings.load()
        self.assertEqual(s.campaigns.domains.get("financial-audit"), "finance")
        self.assertEqual(s.campaigns.domains.get("shannon-briggs"), "combat-sports")
        self.assertEqual(settings.campaign_domain("fortnite-creative"), "gaming")
        self.assertEqual(settings.campaign_domain("puffco"), "general")       # sem declaração
        self.assertEqual(settings.campaign_domain("apelido-que-nao-existe"), "general")

    def test_domains_ausente_ou_vazio_e_mapa_vazio(self):
        self._swap("schema: clippia/campaigns/1\naliases: {camp: a/b}\n")
        self.assertEqual(settings.load().campaigns.domains, {})
        self.assertEqual(settings.campaign_domain("camp"), "general")

    def test_domains_fora_do_enum_e_erro_duro(self):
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
            "clipes: {prefixo: C, metadados: _fontes, assets: assets, manifesto: _manifest}\n"
            "documentos: {regras: REGRAS.md, fontes: fontes.yaml}\n", encoding="utf-8")
        (root / "campaigns.yaml").write_text(
            "schema: clippia/campaigns/1\naliases: {camp: a/b}\ndomains: {camp: vekjo}\n", encoding="utf-8")
        antigo = settings.SETTINGS_ROOT
        settings.SETTINGS_ROOT = root
        self.addCleanup(self._restore, antigo)
        with self.assertRaises(SystemExit):
            settings.reload()

    def test_domains_por_caminho_resolvido(self):
        self._swap("schema: clippia/campaigns/1\naliases: {camp: Podcast/Show/Camp}\ndomains: {camp: business}\n")
        self.assertEqual(settings.campaign_domain("camp"), "business")
        self.assertEqual(settings.campaign_domain("podcast/show/camp"), "business")
        self.assertEqual(settings.campaign_domain("outra/coisa"), "general")


if __name__ == "__main__":
    unittest.main()
