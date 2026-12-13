"""F4 do PRD asset-library-catalog (gate G4): migrate e export como migração de dados do usuário.

Obrigatórios do gate: (1) dry-run não escreve (hash/mtime de tudo inalterado); (2) --apply sem
--confirm ou com confirm errado -> erro e nada escrito, com o certo aplica; (3) journal com mapa
inverso e rollback restaura byte a byte; (4) verificação por sha1 (arquivo existe com o mesmo sha1)
e nada apagado (arquivos antes == depois + backups). + export real regenerando episode-assets/2 lido
por load_episode_manifest.

Tudo em tmp dirs — NUNCA caminhos reais.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import settings  # noqa: E402
from core.atomicio import read_json, write_json  # noqa: E402
from core.hashing import sha1_file  # noqa: E402
from factories.assets import catalog, cli as assets_cli  # noqa: E402

PASTAS = {"bruto": "bruto", "cortes": "cortes", "transcricao": "transcricao", "documentos": "documentos", "assets": "assets"}
INTERNAS = {"runs": "runs", "avaliacao": "avaliacao", "cameras": "cameras", "identidade": "identidade", "cache": "cache"}


def write_settings(root: Path, saida: Path, biblioteca: str = "", aliases: dict | None = None) -> None:
    """Escreve os 3 YAMLs em `root` para isolar settings.SETTINGS_ROOT num teste."""
    import yaml
    root.mkdir(parents=True, exist_ok=True)
    (root / "paths.yaml").write_text(yaml.safe_dump({
        "schema": "clippia/paths/1",
        "roots": {"saida": Path(saida).as_posix(), "legado": "content", "biblioteca": biblioteca},
        "pastas": dict(PASTAS), "interno": ".clippia", "internas": dict(INTERNAS),
    }), encoding="utf-8")
    (root / "naming.yaml").write_text(yaml.safe_dump({
        "schema": "clippia/naming/1",
        "fontes": {"download": "raw.mp4", "exportado": "edited.mp4"},
        "clipes": {"prefixo": "C", "metadados": "_fontes", "assets": "assets", "manifesto": "_manifest"},
        "documentos": {"regras": "REGRAS.md", "fontes": "fontes.yaml"},
    }), encoding="utf-8")
    (root / "campaigns.yaml").write_text(yaml.safe_dump({
        "schema": "clippia/campaigns/1", "aliases": aliases or {},
    }), encoding="utf-8")


class Fx:
    """Tmp: biblioteca global mínima (1 sfx) + campanha com episódio (v1 pt) + resto legado (v1 pt)."""

    def __init__(self, tmp: Path):
        self.tmp = tmp
        self.lib = tmp / "lib"
        self.saida = tmp / "Cortes"
        self.biblioteca = tmp / "biblioteca"
        self.catalogo = self.biblioteca / "_catalogo"
        self.sources = {"assets_root": self.lib, "saida": self.saida, "catalogo": self.catalogo}
        self.st = tmp / "settings"

        sfx = self.lib / "sons" / "clock.mp3"
        sfx.parent.mkdir(parents=True, exist_ok=True)
        sfx.write_bytes(b"sfx-clock")
        self.sfx_sha = sha1_file(sfx)
        write_json(self.lib / "manifesto.json", {
            "schema": "assets/2", "updated": "2026-12-12T04:00:00",
            "items": {self.sfx_sha: {"id": self.sfx_sha, "type": "sfx", "path": "sons/clock.mp3",
                                     "name": "clock.mp3", "ext": ".mp3", "license": "free",
                                     "ai_generated": False, "tags": ["ambiente"], "missing": False}}})

        self.camp = self.saida / "podcast" / "show" / "camp"
        (self.camp / "cortes").mkdir(parents=True, exist_ok=True)
        ep = self.camp / "assets" / "ep001"
        (ep / "broll").mkdir(parents=True, exist_ok=True)
        (ep / "_manifest").mkdir(parents=True, exist_ok=True)
        self.vid = ep / "broll" / "broll1.mp4"
        self.vid.write_bytes(b"video-broll-1")
        self.vid_sha = sha1_file(self.vid)
        self.man_ep = ep / "_manifest" / "manifesto.json"
        write_json(self.man_ep, {
            "schema": "episode-assets/1", "episode": "ep001",
            "itens": {self.vid_sha: {"arquivo": "broll1.mp4", "sha1": self.vid_sha, "dur_s": 5.0,
                                     "w": 1080, "h": 1920, "usado_em": ["001 Clip Um"]}}})

        leg_dir = self.camp / "cortes" / "assets"
        (leg_dir / "_manifest").mkdir(parents=True, exist_ok=True)
        self.leg = leg_dir / "legacy.webm"
        self.leg.write_bytes(b"video-legacy-1")
        self.leg_sha = sha1_file(self.leg)
        self.man_leg = leg_dir / "_manifest" / "manifesto.json"
        write_json(self.man_leg, {
            "schema": "episode-assets/1", "episode": "",
            "itens": {self.leg_sha: {"arquivo": "legacy.webm", "sha1": self.leg_sha, "dur_s": 3.0,
                                     "usado_em": ["002 Legado"]}}})

        write_settings(self.st, self.saida, biblioteca=self.biblioteca.as_posix(),
                       aliases={"camp": "podcast/show/camp"})


def snapshot(root: Path) -> dict[str, tuple[str, int]]:
    """{rel: (sha1, mtime_ns)} de TODOS os arquivos sob root — prova de que nada mudou."""
    out = {}
    for f in sorted(Path(root).rglob("*")):
        if f.is_file():
            out[f.relative_to(root).as_posix()] = (sha1_file(f), f.stat().st_mtime_ns)
    return out


def fileset(root: Path) -> set[str]:
    return {f.relative_to(root).as_posix() for f in Path(root).rglob("*") if f.is_file()}


class MigrateBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fx = Fx(Path(self._tmp.name))
        antigo = settings.SETTINGS_ROOT
        settings.SETTINGS_ROOT = self.fx.st
        settings.reload()
        def _restaura():
            settings.SETTINGS_ROOT = antigo
            settings.reload()
        self.addCleanup(_restaura)


class MigrateDryRunTests(MigrateBase):
    """G4 item 1: dry-run não escreve nada (hash/mtime de tudo inalterado)."""

    def test_dry_run_nao_escreve_nada_e_sha1_deterministico(self):
        antes = snapshot(self.fx.tmp)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            assets_cli.cmd_assets_catalog_migrate(argparse.Namespace(apply=False, confirm="", rollback=""))
        saida = buf.getvalue()
        self.assertIn("DRY-RUN", saida)
        self.assertIn("sha1 do plano:", saida)
        depois = snapshot(self.fx.tmp)
        self.assertEqual(antes, depois)  # 0 arquivos alterados (hash E mtime)
        # plano determinístico: duas execuções -> mesmo sha1
        p1 = catalog.migrate_plan(self.fx.sources)
        p2 = catalog.migrate_plan(self.fx.sources)
        self.assertEqual(catalog.plan_sha1(p1), catalog.plan_sha1(p2))
        self.assertEqual(p1["schema"], catalog.PLAN_SCHEMA)
        self.assertEqual(len(p1["exports"]), 2)          # episódio + resto legado
        self.assertEqual(len(p1["entradas"]), 2)         # broll1 + legacy
        self.assertEqual({e["sha1"] for e in p1["entradas"]}, {self.fx.vid_sha, self.fx.leg_sha})
        self.assertTrue(all(e["acao"] == "criar" for e in p1["entradas"]))  # catálogo ainda não existe
        self.assertEqual(snapshot(self.fx.tmp), antes)   # migrate_plan também não escreveu


class MigrateApplyConfirmTests(MigrateBase):
    """G4 item 2: --apply sem --confirm ou com confirm errado -> erro e nada escrito; certo -> aplica."""

    def test_apply_sem_confirm_ou_errado_nao_escreve_e_certo_aplica(self):
        antes = snapshot(self.fx.tmp)
        # sem confirm (função e CLI)
        with self.assertRaises(SystemExit):
            catalog.migrate_apply("", self.fx.sources)
        with self.assertRaises(SystemExit):
            assets_cli.cmd_assets_catalog_migrate(argparse.Namespace(apply=True, confirm="", rollback=""))
        # confirm errado (40 hex válido, mas não é o sha1 do plano)
        with self.assertRaises(SystemExit):
            catalog.migrate_apply("0" * 40, self.fx.sources)
        with self.assertRaises(SystemExit):
            assets_cli.cmd_assets_catalog_migrate(argparse.Namespace(apply=True, confirm="0" * 40, rollback=""))
        self.assertEqual(snapshot(self.fx.tmp), antes)   # nada escrito
        # confirm certo -> aplica
        sha = catalog.plan_sha1(catalog.migrate_plan(self.fx.sources))
        r = catalog.migrate_apply(sha, self.fx.sources)
        self.assertEqual(r["plano_sha1"], sha)
        self.assertEqual(r["entradas"], 2)
        self.assertEqual(r["exports"], 2)
        self.assertEqual(r["verificacao"]["falhas"], [])
        self.assertEqual(r["verificacao"]["check_erros"], [])
        self.assertTrue(Path(r["journal"]).is_file())
        # manifestos viraram export v2 e continuam legíveis
        from core.cliplayout import load_episode_manifest
        from core.paths import Campaign
        m = load_episode_manifest(Campaign.find("camp").root, "ep001")
        self.assertEqual(m["schema"], "episode-assets/2")
        self.assertEqual(m["items"][self.fx.vid_sha]["used_in"], ["001 Clip Um"])  # prefixo removido
        self.assertEqual(read_json(self.fx.man_ep)["schema"], "episode-assets/2")
        self.assertEqual(read_json(self.fx.man_leg)["schema"], "episode-assets/2")


class MigrateJournalRollbackTests(MigrateBase):
    """G4 item 3: journal com mapa inverso; rollback restaura byte a byte."""

    def test_journal_mapa_inverso_e_rollback_restaura_byte_a_byte(self):
        catalog.build(self.fx.sources)                   # catálogo já existe -> entradas "atualizar" + backup
        antes_bytes = {rel: (self.fx.tmp / rel).read_bytes() for rel in fileset(self.fx.tmp)}
        antes = snapshot(self.fx.tmp)
        sha = catalog.plan_sha1(catalog.migrate_plan(self.fx.sources))
        self.assertTrue(all(e["acao"] == "atualizar" for e in catalog.migrate_plan(self.fx.sources)["entradas"]))
        r = catalog.migrate_apply(sha, self.fx.sources)
        j = read_json(Path(r["journal"]))
        self.assertEqual(j["schema"], catalog.JOURNAL_SCHEMA)
        self.assertEqual(j["plano_sha1"], sha)
        self.assertEqual(j["comando"], "migrate")
        self.assertTrue(j["arquivos"])
        for e in j["arquivos"]:
            self.assertIn("arquivo", e)
            if e.get("backup"):
                bak = Path(e["backup"])
                self.assertTrue(bak.is_file(), bak)
                self.assertEqual(sha1_file(bak), e["sha1_antes"])
            else:
                self.assertTrue(e.get("criado"))
        # rollback restaura byte a byte
        rb = catalog.migrate_rollback(r["journal"], self.fx.sources)
        self.assertEqual(rb["erros"], [])
        self.assertGreater(rb["restaurados"], 0)
        depois = fileset(self.fx.tmp)
        backups = {rel for rel in depois if rel.startswith("biblioteca/_catalogo/_backup/")}
        journal_rel = Path(r["journal"]).relative_to(self.fx.tmp).as_posix()
        # nada apagado: antes == depois + backups + journal
        self.assertEqual(depois, set(antes_bytes) | backups | {journal_rel})
        for rel, b in antes_bytes.items():
            self.assertEqual((self.fx.tmp / rel).read_bytes(), b, rel)   # byte a byte
        # manifesto voltou a ser v1 (original)
        self.assertEqual(read_json(self.fx.man_ep)["schema"], "episode-assets/1")
        # rollback de journal fora do catálogo é recusado
        with self.assertRaises(SystemExit):
            catalog.migrate_rollback(self.fx.tmp / "fora.journal.json", self.fx.sources)


class MigrateVerificacaoTests(MigrateBase):
    """G4 item 4: após apply, cada arquivo referenciado existe com o sha1 esperado; check = 0 ERRO;
    lista de arquivos antes == depois + backups (nada apagado)."""

    def test_verificacao_por_sha1_e_nada_apagado(self):
        catalog.build(self.fx.sources)
        antes = fileset(self.fx.tmp)
        sha = catalog.plan_sha1(catalog.migrate_plan(self.fx.sources))
        r = catalog.migrate_apply(sha, self.fx.sources)
        j = read_json(Path(r["journal"]))
        for e in j["arquivos"]:
            arq = Path(e["arquivo"])
            self.assertTrue(arq.is_file(), arq)                       # existe
            self.assertEqual(sha1_file(arq), e["sha1_depois"])         # mesmo sha1 gravado
            if e.get("backup"):
                self.assertEqual(sha1_file(Path(e["backup"])), e["sha1_antes"])
        self.assertEqual([p for p in catalog.check(self.fx.sources) if p.startswith("ERRO")], [])
        depois = fileset(self.fx.tmp)
        backups = {rel for rel in depois if rel.startswith("biblioteca/_catalogo/_backup/")}
        journal_rel = Path(r["journal"]).relative_to(self.fx.tmp).as_posix()
        self.assertTrue(antes <= depois)                               # nada apagado
        self.assertEqual(depois - antes, backups | {journal_rel})      # só backups + journal novos
        # rollback devolve o estado inicial (arquivos criados pelo apply somem)
        rb = catalog.migrate_rollback(r["journal"], self.fx.sources)
        self.assertEqual(rb["erros"], [])
        final = fileset(self.fx.tmp)
        self.assertEqual(final, antes | backups | {journal_rel})


class ExportRealTests(MigrateBase):
    """F4.1: export real em tmp regenerando episode-assets/2 lido por load_episode_manifest,
    com journal/backup do original antes de gravar."""

    def test_export_regenera_v2_lido_por_load_episode_manifest_com_backup(self):
        catalog.build(self.fx.sources)
        original = self.fx.man_ep.read_bytes()
        r = catalog.export("camp")
        self.assertEqual(r["campaign"], "podcast/show/camp")
        self.assertEqual(r["episodios"], {"ep001": 1})
        # journal + backup do original
        self.assertIn("journal", r)
        j = read_json(Path(r["journal"]))
        self.assertEqual(j["comando"], "export")
        self.assertEqual(len(j["arquivos"]), 1)
        e = j["arquivos"][0]
        self.assertEqual(Path(e["arquivo"]), self.fx.man_ep)
        from core.hashing import sha1_bytes
        self.assertEqual(sha1_file(Path(e["backup"])), sha1_bytes(original))  # backup = original
        self.assertEqual(Path(e["backup"]).read_bytes(), original)    # byte a byte
        self.assertEqual(e["sha1_depois"], sha1_file(self.fx.man_ep))
        # manifesto no disco virou v2 e load_episode_manifest continua lendo
        from core.cliplayout import load_episode_manifest
        from core.paths import Campaign
        m = load_episode_manifest(Campaign.find("camp").root, "ep001")
        self.assertEqual(m["schema"], "episode-assets/2")
        it = m["items"][self.fx.vid_sha]
        self.assertEqual(it["used_in"], ["001 Clip Um"])               # prefixo da campanha removido
        self.assertEqual(it["file"], "broll1.mp4")
        self.assertEqual(it["duration_s"], 5.0)
        self.assertEqual(read_json(self.fx.man_ep)["schema"], "episode-assets/2")
        # rollback do journal de export restaura o original
        rb = catalog.migrate_rollback(r["journal"], self.fx.sources)
        self.assertEqual(rb["erros"], [])
        self.assertEqual(self.fx.man_ep.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
