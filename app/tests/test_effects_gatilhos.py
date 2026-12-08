"""Testes dos gatilhos por campanha (F9 / G9.3, G9.4).

  - gatilhos-draft --from-legacy: rascunho com 24 eventos + stoplist + convidado,
    gravado SÓ em .clippia/runs/ (G9.3).
  - gatilhos-approve: grava documentos/gatilhos.yaml; sem --replace não sobrescreve (G9.3).
  - gatilhos-show: mostra gatilhos vigentes.
"""
import sys
import tempfile
import unittest
from pathlib import Path
from argparse import Namespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import settings
from core.paths import Campaign
from factories.effects.core.triggers import carregar_gatilhos
import factories.effects.cli as CLI

LEGADO = Path(__file__).resolve().parents[1] / "factories" / "edit" / "broll_lexico.json"


def _monta_campanha(tmp: Path, nome: str = "meu-camp") -> Path:
    """Cria settings + campanha em tmp e devolve a raiz da campanha."""
    s = tmp / "settings"
    s.mkdir(parents=True, exist_ok=True)
    saida = str(tmp / "saida").replace("\\", "/")
    (s / "paths.yaml").write_text(
        "roots:\n  saida: \"" + saida + "\"\n  legado: \"content\"\n  biblioteca: \"\"\n"
        "pastas:\n  bruto: \"bruto\"\n  cortes: \"cortes\"\n  transcricao: \"transcricao\"\n  documentos: \"documentos\"\n  assets: \"assets\"\n"
        "interno: \".clippia\"\ninternas:\n  runs: \"runs\"\n  avaliacao: \"avaliacao\"\n  cameras: \"cameras\"\n  identidade: \"identidade\"\n  cache: \"cache\"\n",
        encoding="utf-8",
    )
    (s / "naming.yaml").write_text(
        "fontes:\n  download: \"raw.mp4\"\n  exportado: \"edited.mp4\"\n"
        "clipes:\n  prefixo: \"C\"\n  metadados: \"_fontes\"\n  assets: \"assets\"\n  manifesto: \"_manifest\"\n"
        "documentos:\n  regras: \"REGRAS.md\"\n  fontes: \"fontes.yaml\"\n",
        encoding="utf-8",
    )
    (s / "campaigns.yaml").write_text(
        "aliases:\n  " + nome + ": \"x/" + nome + "\"\n", encoding="utf-8",
    )
    antigo = settings.SETTINGS_ROOT
    settings.SETTINGS_ROOT = s
    settings.reload()
    camp = tmp / "saida" / "x" / nome
    (camp / "documentos").mkdir(parents=True, exist_ok=True)
    (camp / "cortes").mkdir(parents=True, exist_ok=True)
    (camp / ".clippia" / "runs").mkdir(parents=True, exist_ok=True)
    return camp, antigo


class TestDraftLegado(unittest.TestCase):
    """G9.4: migração do léxico legado."""

    def test_from_legacy_rascunho_em_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp, antigo = _monta_campanha(Path(tmp))
            try:
                CLI.cmd_gatilhos_draft(Namespace(
                    campaign="meu-camp", episode="episodio",
                    from_legacy=str(LEGADO)))
                runs = list((camp / ".clippia" / "runs").iterdir())
                self.assertTrue(runs, "nenhum run criado em .clippia/runs")
                rascunho = runs[-1] / "gatilhos.rascunho.yaml"
                self.assertTrue(rascunho.exists(), f"rascunho não gravado em {rascunho}")
                texto = rascunho.read_text(encoding="utf-8")
                self.assertIn("schema: gatilhos/1", texto)
                self.assertIn("campanha: meu-camp", texto)
                # 24 eventos do legado
                import yaml
                dados = yaml.safe_load(texto)
                self.assertEqual(len(dados.get("broll_eventos", [])), 24, dados.get("broll_eventos"))
                # stoplist + convidado
                self.assertGreaterEqual(len(dados.get("stoplist", [])), 1)
                self.assertGreaterEqual(len(dados.get("pessoas", [])), 1)
                # nada escrito em documentos/
                self.assertFalse((camp / "documentos" / "gatilhos.yaml").exists())
            finally:
                settings.SETTINGS_ROOT = antigo
                settings.reload()

    def test_rascunho_so_em_runs_nunca_documentos(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp, antigo = _monta_campanha(Path(tmp))
            try:
                CLI.cmd_gatilhos_draft(Namespace(
                    campaign="meu-camp", episode="episodio",
                    from_legacy=str(LEGADO)))
                self.assertFalse((camp / "documentos" / "gatilhos.yaml").exists())
                self.assertTrue(any(p.name.endswith("_gatilhos-draft") for p in (camp / ".clippia" / "runs").iterdir()))
            finally:
                settings.SETTINGS_ROOT = antigo
                settings.reload()


class TestApprove(unittest.TestCase):
    """G9.3: aprovação é comando do usuário; não sobrescreve sem --replace."""

    def test_approve_grava_documentos(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp, antigo = _monta_campanha(Path(tmp))
            try:
                # cria rascunho
                CLI.cmd_gatilhos_draft(Namespace(
                    campaign="meu-camp", episode="episodio",
                    from_legacy=str(LEGADO)))
                run = sorted((camp / ".clippia" / "runs").iterdir())[-1].name
                CLI.cmd_gatilhos_approve(Namespace(campaign="meu-camp", run=run, replace=False))
                alvo = camp / "documentos" / "gatilhos.yaml"
                self.assertTrue(alvo.exists(), "documentos/gatilhos.yaml não gravado")
                dados = carregar_gatilhos(alvo)
                self.assertIsNotNone(dados)
                self.assertEqual(dados.campanha, "meu-camp")
            finally:
                settings.SETTINGS_ROOT = antigo
                settings.reload()

    def test_approve_sem_replace_nao_sobrescreve(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp, antigo = _monta_campanha(Path(tmp))
            try:
                CLI.cmd_gatilhos_draft(Namespace(
                    campaign="meu-camp", episode="episodio",
                    from_legacy=str(LEGADO)))
                run = sorted((camp / ".clippia" / "runs").iterdir())[-1].name
                CLI.cmd_gatilhos_approve(Namespace(campaign="meu-camp", run=run, replace=False))
                alvo = camp / "documentos" / "gatilhos.yaml"
                conteudo_antes = alvo.read_text(encoding="utf-8")
                # tenta de novo sem --replace -> deve recusar
                with self.assertRaises(SystemExit):
                    CLI.cmd_gatilhos_approve(Namespace(campaign="meu-camp", run=run, replace=False))
                self.assertEqual(alvo.read_text(encoding="utf-8"), conteudo_antes)
                # com --replace sobrescreve
                CLI.cmd_gatilhos_approve(Namespace(campaign="meu-camp", run=run, replace=True))
                self.assertEqual(alvo.read_text(encoding="utf-8"), conteudo_antes)
                # anterior preservado em runs
                anteriores = list((camp / ".clippia" / "runs").glob("**/gatilhos.anterior.yaml"))
                self.assertTrue(anteriores, "gatilhos.anterior.yaml não gravado")
            finally:
                settings.SETTINGS_ROOT = antigo
                settings.reload()


class TestShow(unittest.TestCase):
    def test_show_sem_gatilhos_reporta_fx_sem_gatilhos(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp, antigo = _monta_campanha(Path(tmp))
            try:
                # não deve gravar nada nem crashar
                try:
                    CLI.cmd_gatilhos_show(Namespace(campaign="meu-camp"))
                except SystemExit:
                    pass  # SystemExit(1) esperado quando não há gatilhos
                self.assertFalse((camp / "documentos" / "gatilhos.yaml").exists())
            finally:
                settings.SETTINGS_ROOT = antigo
                settings.reload()

    def test_show_mostra_gatilhos_aprovados(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp, antigo = _monta_campanha(Path(tmp))
            try:
                CLI.cmd_gatilhos_draft(Namespace(
                    campaign="meu-camp", episode="episodio",
                    from_legacy=str(LEGADO)))
                run = sorted((camp / ".clippia" / "runs").iterdir())[-1].name
                CLI.cmd_gatilhos_approve(Namespace(campaign="meu-camp", run=run, replace=False))
                # show não deve levantar
                CLI.cmd_gatilhos_show(Namespace(campaign="meu-camp"))
            finally:
                settings.SETTINGS_ROOT = antigo
                settings.reload()


if __name__ == "__main__":
    unittest.main()
