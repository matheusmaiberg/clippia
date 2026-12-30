"""settings/*.yaml é a fonte única de caminhos — sem opção de CLI para sobrescrever."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import settings  # noqa: E402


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


class PostizWorkspacesTests(unittest.TestCase):
    """Mapa opcional `postiz_workspaces:` (grupo -> workspace Postiz próprio, email padronizado
    `<grupo>@gmail.com` + env da chave + @ TikTok esperado). Ausente = legado (credencial global)."""

    def _swap(self, campaigns_yaml: str):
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
        self.addCleanup(self._restore, antigo)
        settings.reload()

    def _restore(self, antigo):
        settings.SETTINGS_ROOT = antigo
        settings.reload()

    def test_workspace_valido_parseia_e_normaliza_username(self):
        self._swap(
            "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
            "postiz_workspaces:\n"
            "  business:\n"
            "    email: clippia-business@gmail.com\n"
            "    api_key_env: POSTIZ_API_KEY_BUSINESS\n"
            "    tiktok_username: '@ContaX'\n")
        ws = settings.postiz_workspace("Business")
        self.assertEqual(ws["email"], "clippia-business@gmail.com")
        self.assertEqual(ws["api_key_env"], "POSTIZ_API_KEY_BUSINESS")
        self.assertEqual(ws["tiktok_username"], "contax")  # sem @, minúsculo
        self.assertEqual(settings.postiz_workspace("grupo-que-nao-existe"), {})

    def test_sem_postiz_workspaces_e_mapa_vazio(self):
        self._swap("schema: clippia/campaigns/1\naliases: {camp: a/b}\n")
        self.assertEqual(settings.load().campaigns.postiz_workspaces, {})
        self.assertEqual(settings.postiz_workspace("business"), {})

    def test_email_fora_do_padrao_gmail_e_erro_duro(self):
        with self.assertRaises(SystemExit):
            self._swap(
                "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
                "postiz_workspaces:\n"
                "  business: {email: clippia-business@outlook.com, api_key_env: POSTIZ_API_KEY_BUSINESS}\n")

    def test_sem_api_key_env_e_erro_duro(self):
        with self.assertRaises(SystemExit):
            self._swap(
                "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
                "postiz_workspaces:\n"
                "  business: {email: clippia-business@gmail.com}\n")

    def test_email_divergente_do_grupo_e_erro_duro(self):
        with self.assertRaises(SystemExit):
            self._swap(
                "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
                "postiz_workspaces:\n"
                "  business: {email: clippia-outro@gmail.com, api_key_env: POSTIZ_API_KEY_BUSINESS}\n")

    def test_api_key_env_global_e_erro_duro(self):
        with self.assertRaises(SystemExit):
            self._swap(
                "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
                "postiz_workspaces:\n"
                "  business: {email: clippia-business@gmail.com, api_key_env: POSTIZ_API_KEY}\n")

    def test_tiktok_username_invalido_e_erro_duro(self):
        with self.assertRaises(SystemExit):
            self._swap(
                "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
                "postiz_workspaces:\n"
                "  business: {email: clippia-business@gmail.com, api_key_env: POSTIZ_API_KEY_BUSINESS,\n"
                "             tiktok_username: 'conta com espaco'}\n")

    def test_grupo_duplicado_normalizado_e_erro_duro(self):
        with self.assertRaises(SystemExit):
            self._swap(
                "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
                "postiz_workspaces:\n"
                "  business: {email: clippia-business@gmail.com, api_key_env: POSTIZ_API_KEY_BUSINESS}\n"
                "  Business: {email: clippia-business@gmail.com, api_key_env: POSTIZ_API_KEY_BUSINESS2}\n")

    def test_workspace_com_tiktok_browser_parseia(self):
        self._swap(
            "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
            "postiz_workspaces:\n"
            "  business:\n"
            "    email: clippia-business@gmail.com\n"
            "    api_key_env: POSTIZ_API_KEY_BUSINESS\n"
            "    tiktok_username: '@ContaX'\n"
            "    tiktok_browser: double-coverage\n")
        ws = settings.postiz_workspace("business")
        self.assertEqual(ws["tiktok_browser"], "double-coverage")

    def test_tiktok_browser_invalido_e_erro_duro(self):
        with self.assertRaises(SystemExit):
            self._swap(
                "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
                "postiz_workspaces:\n"
                "  business: {email: clippia-business@gmail.com, api_key_env: POSTIZ_API_KEY_BUSINESS,\n"
                "             tiktok_browser: 'browser com espaco'}\n")

    def test_tiktok_browsers_parseia_e_normaliza(self):
        self._swap(
            "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
            "tiktok_browsers:\n"
            "  double-coverage:\n"
            "    browser: double-coverage\n"
            "    tiktok_username: '@TherealCastClipps'\n")
        cfg = settings.tiktok_browser_do_grupo("Double Coverage")
        self.assertEqual(cfg["browser"], "double-coverage")
        self.assertEqual(cfg["tiktok_username"], "therealcastclipps")
        self.assertEqual(settings.tiktok_browser_do_grupo("grupo-que-nao-existe"), {})

    def test_tiktok_browsers_sem_browser_e_erro_duro(self):
        with self.assertRaises(SystemExit):
            self._swap(
                "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
                "tiktok_browsers:\n"
                "  double-coverage: {tiktok_username: '@contax'}\n")

    def test_tiktok_browsers_campo_desconhecido_e_erro_duro(self):
        with self.assertRaises(SystemExit):
            self._swap(
                "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
                "tiktok_browsers:\n"
                "  double-coverage: {browser: double-coverage, surpresa: x}\n")

    def test_yaml_real_declara_double_coverage_sem_ativar_workspace(self):
        # Sem workspace Postiz do grupo (env ausente não pode virar erro de credencial):
        # só o mapa de browser/trava do autoposter está ativo.
        self.assertNotIn("double-coverage", settings.load().campaigns.postiz_workspaces)
        cfg = settings.tiktok_browser_do_grupo("double-coverage")
        self.assertEqual(cfg["browser"], "double-coverage")
        self.assertEqual(cfg["tiktok_username"], "therealcastclipps")

    def test_yaml_real_declara_kazlic_tiktok_sem_workspace(self):
        # Chave kazlic = influenciador (pasta da campanha); o grupo Postiz
        # é games, então a trava resolve pelo 3º candidato no autoposter.
        self.assertNotIn("kazlic", settings.load().campaigns.postiz_workspaces)
        cfg = settings.tiktok_browser_do_grupo("kazlic")
        self.assertEqual(cfg["browser"], "clippia-kazlic-gmail-com")
        self.assertEqual(cfg["tiktok_username"], "kazliccmindset")

    def test_x_browsers_parseia_e_normaliza(self):
        self._swap(
            "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
            "x_browsers:\n"
            "  double-coverage:\n"
            "    browser: double-coverage\n"
            "    x_username: '@MailDoubleCov'\n")
        cfg = settings.x_browser_do_grupo("Double Coverage")
        self.assertEqual(cfg["browser"], "double-coverage")
        self.assertEqual(cfg["x_username"], "maildoublecov")
        self.assertEqual(settings.x_browser_do_grupo("grupo-que-nao-existe"), {})

    def test_x_browsers_sem_browser_e_erro_duro(self):
        with self.assertRaises(SystemExit):
            self._swap(
                "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
                "x_browsers:\n"
                "  double-coverage: {x_username: '@maildoublecov'}\n")

    def test_x_browsers_campo_desconhecido_e_erro_duro(self):
        with self.assertRaises(SystemExit):
            self._swap(
                "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
                "x_browsers:\n"
                "  double-coverage: {browser: double-coverage, surpresa: x}\n")

    def test_youtube_browsers_parseia_canal_id_e_handle(self):
        self._swap(
            "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
            "youtube_browsers:\n"
            "  kazlic:\n"
            "    browser: clippia-kazlic-gmail-com\n"
            "    youtube_channel: UCLijIMWUmdfxCEMORxZpv_g\n"
            "  outro:\n"
            "    browser: outro-browser\n"
            "    youtube_channel: '@KazliccMindset'\n")
        cfg = settings.youtube_browser_do_grupo("Kazlic")
        self.assertEqual(cfg["browser"], "clippia-kazlic-gmail-com")
        self.assertEqual(cfg["youtube_channel"], "UCLijIMWUmdfxCEMORxZpv_g")
        cfg2 = settings.youtube_browser_do_grupo("outro")
        self.assertEqual(cfg2["youtube_channel"], "kazliccmindset")
        self.assertEqual(settings.youtube_browser_do_grupo("grupo-que-nao-existe"), {})

    def test_youtube_browsers_sem_browser_e_erro_duro(self):
        with self.assertRaises(SystemExit):
            self._swap(
                "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
                "youtube_browsers:\n"
                "  k: {youtube_channel: '@KazliccMindset'}\n")

    def test_youtube_browsers_campo_desconhecido_e_erro_duro(self):
        with self.assertRaises(SystemExit):
            self._swap(
                "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
                "youtube_browsers:\n"
                "  k: {browser: b, surpresa: x}\n")

    def test_yaml_real_nao_ativa_workspace_business(self):
        # Sem workspace criado/enviado ainda, business segue no legado (credencial global).
        self.assertNotIn("business", settings.load().campaigns.postiz_workspaces)


class PostingProfilesSubmitDelayTests(unittest.TestCase):
    """`submit_delay_min` do perfil de postagem: default 20 explícito no item,
    int 0..25 (margem dentro da janela de 30min do CR); fora disso = erro nomeado."""

    def _swap(self, campaigns_yaml: str):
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
        self.addCleanup(self._restore, antigo)
        settings.reload()

    def _restore(self, antigo):
        settings.SETTINGS_ROOT = antigo
        settings.reload()

    def _yaml(self, extra: str = "") -> str:
        return (
            "schema: clippia/campaigns/1\naliases: {camp: a/b}\n"
            "posting_profiles:\n"
            "  camp:\n"
            "    browser: b1\n"
            "    cr_browser: b2\n" + extra)

    def test_default_20_quando_ausente(self):
        self._swap(self._yaml())
        self.assertEqual(settings.posting_profile("camp")["submit_delay_min"], 20)

    def test_explicito_25_ok(self):
        self._swap(self._yaml("    submit_delay_min: 25\n"))
        self.assertEqual(settings.posting_profile("camp")["submit_delay_min"], 25)

    def test_explicito_0_ok(self):
        self._swap(self._yaml("    submit_delay_min: 0\n"))
        self.assertEqual(settings.posting_profile("camp")["submit_delay_min"], 0)

    def test_26_e_erro_nomeado(self):
        with self.assertRaises(SystemExit) as cm:
            self._swap(self._yaml("    submit_delay_min: 26\n"))
        self.assertIn("submit_delay_min", str(cm.exception))

    def test_menos_1_e_erro_nomeado(self):
        with self.assertRaises(SystemExit) as cm:
            self._swap(self._yaml("    submit_delay_min: -1\n"))
        self.assertIn("submit_delay_min", str(cm.exception))

    def test_nao_int_e_erro_nomeado(self):
        with self.assertRaises(SystemExit) as cm:
            self._swap(self._yaml("    submit_delay_min: '20'\n"))
        self.assertIn("submit_delay_min", str(cm.exception))

    def test_float_e_erro_nomeado(self):
        with self.assertRaises(SystemExit) as cm:
            self._swap(self._yaml("    submit_delay_min: 20.5\n"))
        self.assertIn("submit_delay_min", str(cm.exception))

    def test_kazlic_yaml_real_parseia_20(self):
        # settings/campaigns.yaml real declara submit_delay_min: 20 para kazlic.
        self.assertEqual(settings.posting_profile("kazlic")["submit_delay_min"], 20)

    # --- knobs do submit endurecido: submit_lock / submit_max_attempts ---
    def test_submit_lock_default_true_quando_ausente(self):
        self._swap(self._yaml())
        self.assertIs(settings.posting_profile("camp")["submit_lock"], True)

    def test_submit_lock_explicito_ok(self):
        self._swap(self._yaml("    submit_lock: false\n"))
        self.assertIs(settings.posting_profile("camp")["submit_lock"], False)
        self._swap(self._yaml("    submit_lock: true\n"))
        self.assertIs(settings.posting_profile("camp")["submit_lock"], True)

    def test_submit_lock_tipo_errado_e_erro_nomeado(self):
        with self.assertRaises(SystemExit) as cm:
            self._swap(self._yaml("    submit_lock: 'true'\n"))
        self.assertIn("submit_lock deve ser", str(cm.exception))

    def test_submit_lock_int_e_erro_nomeado(self):
        with self.assertRaises(SystemExit) as cm:
            self._swap(self._yaml("    submit_lock: 1\n"))
        self.assertIn("submit_lock deve ser", str(cm.exception))

    def test_submit_max_attempts_default_3_quando_ausente(self):
        self._swap(self._yaml())
        self.assertEqual(settings.posting_profile("camp")["submit_max_attempts"], 3)

    def test_submit_max_attempts_limites_1_e_10_ok(self):
        self._swap(self._yaml("    submit_max_attempts: 1\n"))
        self.assertEqual(settings.posting_profile("camp")["submit_max_attempts"], 1)
        self._swap(self._yaml("    submit_max_attempts: 10\n"))
        self.assertEqual(settings.posting_profile("camp")["submit_max_attempts"], 10)

    def test_submit_max_attempts_zero_e_erro_nomeado(self):
        with self.assertRaises(SystemExit) as cm:
            self._swap(self._yaml("    submit_max_attempts: 0\n"))
        self.assertIn("submit_max_attempts deve ser", str(cm.exception))

    def test_submit_max_attempts_11_e_erro_nomeado(self):
        with self.assertRaises(SystemExit) as cm:
            self._swap(self._yaml("    submit_max_attempts: 11\n"))
        self.assertIn("submit_max_attempts deve ser", str(cm.exception))

    def test_submit_max_attempts_tipo_errado_e_erro_nomeado(self):
        with self.assertRaises(SystemExit) as cm:
            self._swap(self._yaml("    submit_max_attempts: '3'\n"))
        self.assertIn("submit_max_attempts deve ser", str(cm.exception))

    def test_submit_max_attempts_bool_e_erro_nomeado(self):
        # bool é subclasse de int em Python: type is int rejeita true/false.
        with self.assertRaises(SystemExit) as cm:
            self._swap(self._yaml("    submit_max_attempts: true\n"))
        self.assertIn("submit_max_attempts deve ser", str(cm.exception))

    def test_kazlic_yaml_real_declara_submit_lock_e_max_attempts(self):
        # settings/campaigns.yaml real declara os dois knobs para kazlic.
        perfil = settings.posting_profile("kazlic")
        self.assertIs(perfil["submit_lock"], True)
        self.assertEqual(perfil["submit_max_attempts"], 3)


if __name__ == "__main__":
    unittest.main()
