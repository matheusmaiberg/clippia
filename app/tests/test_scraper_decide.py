"""F2/D2: `clippia scraper decide` mínimo — idempotente, só tmp.

Semeia pastas mínimas da prateleira em temp (só `decisao.yaml` quando
existe); nunca a prateleira real nem `Cortes/`.
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FUSO = timezone(timedelta(hours=-3))
T1 = datetime(2026, 12, 14, 15, 0, 0, tzinfo=FUSO)
T2 = datetime(2026, 12, 14, 16, 30, 0, tzinfo=FUSO)
DESTINO = {"tipo": "podcast", "influenciador": "inside-deal", "campanha": "ryan-serhant"}
DESTINO_TEXTO = "podcast/inside-deal/ryan-serhant"


def arvore_hash(root: Path) -> dict[str, str]:
    out = {}
    if not root.exists():
        return out
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[p.relative_to(root).as_posix()] = hashlib.sha1(p.read_bytes()).hexdigest()
    return out


class DecideTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.shelf = self.base / "campaigns"
        self.shelf.mkdir()
        self.ext = "00000001-0000-4000-8000-000000000001"
        self.pasta = self.shelf / self.ext
        self.pasta.mkdir()

    def args(self, **kw):
        base = dict(external_id=self.ext, decisao="aprovar", destino=None, dry_run=False)
        base.update(kw)
        return SimpleNamespace(**base)

    def semear_decisao(self, **kw):
        dados = {"status": "candidata", "destino": None, "decided_at": None, "reason": None}
        dados.update(kw)
        (self.pasta / "decisao.yaml").write_text(
            yaml.safe_dump(dados, sort_keys=False, allow_unicode=True), encoding="utf-8")
        return self.pasta / "decisao.yaml"

    def rodar(self, a, **kw):
        from factories.scraper import cli
        from scraper.config import ScraperConfig

        kw.setdefault("config", ScraperConfig())
        with redirect_stdout(io.StringIO()):
            return cli.cmd_decide(a, shelf_root=self.shelf, **kw)

    def semear_lock(self, criado_em):
        runs = self.shelf / "runs"
        runs.mkdir(exist_ok=True)
        lock = runs / ".tick.lock"
        lock.write_text(json.dumps({
            "token": "outro-processo", "run_id": "outro",
            "created_at": criado_em.isoformat(timespec="seconds"),
        }), encoding="utf-8")
        return lock

    def test_idempotencia_sha1_e_decided_at_preservado(self):
        caminho = self.semear_decisao()
        r1 = self.rodar(self.args(), clock=lambda: T1)
        self.assertTrue(r1["changed"])
        sha1 = hashlib.sha1(caminho.read_bytes()).hexdigest()
        lido1 = yaml.safe_load(caminho.read_text(encoding="utf-8"))
        r2 = self.rodar(self.args(), clock=lambda: T2)
        self.assertFalse(r2["changed"])
        self.assertEqual(hashlib.sha1(caminho.read_bytes()).hexdigest(), sha1)
        lido2 = yaml.safe_load(caminho.read_text(encoding="utf-8"))
        self.assertEqual(lido2["decided_at"], lido1["decided_at"])
        self.assertEqual(lido2["decided_at"], T1.isoformat(timespec="seconds"))
        self.assertEqual(lido2["status"], "aprovada")

    def test_aprovar_com_destino_depois_rejeitar_preserva_destino_e_reason(self):
        caminho = self.semear_decisao(reason="motivo manual")
        self.rodar(self.args(destino=DESTINO_TEXTO), clock=lambda: T1)
        r = self.rodar(self.args(decisao="rejeitar"), clock=lambda: T2)
        self.assertTrue(r["changed"])
        lido = yaml.safe_load(caminho.read_text(encoding="utf-8"))
        self.assertEqual(lido["status"], "rejeitada")
        self.assertEqual(lido["destino"], DESTINO)
        self.assertEqual(lido["reason"], "motivo manual")
        self.assertEqual(lido["decided_at"], T2.isoformat(timespec="seconds"))

    def test_sem_decisao_yaml_cria_ja_com_decisao(self):
        r = self.rodar(self.args(decisao="rejeitar"), clock=lambda: T1)
        self.assertTrue(r["created"])
        lido = yaml.safe_load((self.pasta / "decisao.yaml").read_text(encoding="utf-8"))
        self.assertEqual(lido["status"], "rejeitada")
        self.assertEqual(lido["decided_at"], T1.isoformat(timespec="seconds"))

    def test_pasta_inexistente_erro_nomeado_zero_escrita(self):
        antes = arvore_hash(self.shelf)
        with self.assertRaises(SystemExit) as ctx:
            self.rodar(self.args(external_id="nao-existe-123"), clock=lambda: T1)
        self.assertIn("pasta_inexistente", str(ctx.exception))
        self.assertEqual(arvore_hash(self.shelf), antes)

    def test_destino_invalido_erro_nomeado_zero_escrita(self):
        self.semear_decisao()
        antes = arvore_hash(self.shelf)
        for invalido in ("podcast/../ryan", "podcast//ryan", "podcast/inside", "a/b/c/d"):
            with self.assertRaises(SystemExit, msg=invalido):
                self.rodar(self.args(destino=invalido), clock=lambda: T1)
            self.assertEqual(arvore_hash(self.shelf), antes)

    def test_dry_run_zero_escrita_hash_antes_depois(self):
        caminho = self.semear_decisao()
        antes = arvore_hash(self.shelf)
        r = self.rodar(self.args(dry_run=True), clock=lambda: T1)
        self.assertTrue(r["dry_run"])
        self.assertTrue(r["changed"])  # mudaria, sem escrever
        self.assertEqual(arvore_hash(self.shelf), antes)
        lido = yaml.safe_load(caminho.read_text(encoding="utf-8"))
        self.assertEqual(lido["status"], "candidata")

    def test_dry_run_sem_arquivo_nao_cria(self):
        antes = arvore_hash(self.shelf)
        r = self.rodar(self.args(dry_run=True), clock=lambda: T1)
        self.assertTrue(r["created"])
        self.assertEqual(arvore_hash(self.shelf), antes)
        self.assertFalse((self.pasta / "decisao.yaml").exists())

    def test_destino_vazio_erro_nomeado_zero_escrita(self):
        # Fix F2 round 2 (1): `--destino ""` não pode ser engolido como
        # "sem destino" — o parser entrega "" e o erro é nomeado.
        from cli.main import build_parser

        self.semear_decisao()
        antes = arvore_hash(self.shelf)
        args = build_parser().parse_args(
            ["scraper", "decide", self.ext, "aprovar", "--destino", ""])
        self.assertEqual(args.destino, "")
        with self.assertRaises(SystemExit) as ctx:
            self.rodar(args, clock=lambda: T1)
        self.assertIn("destino_invalido", str(ctx.exception))
        self.assertEqual(arvore_hash(self.shelf), antes)

    def test_destino_so_espacos_erro_nomeado_zero_escrita(self):
        # Hardening F2 round 3 (1): `--destino " / / "` tem 3 segmentos,
        # mas todos vazios após strip — cai em ``_segmento_destino`` e a
        # mensagem precisa carregar o token ``destino_invalido`` como os
        # demais ramos de ``_destino_de_texto``.
        self.semear_decisao()
        antes = arvore_hash(self.shelf)
        with self.assertRaises(SystemExit) as ctx:
            self.rodar(self.args(destino=" / / "), clock=lambda: T1)
        self.assertIn("destino_invalido", str(ctx.exception))
        self.assertEqual(arvore_hash(self.shelf), antes)

    def test_garantir_decisao_diretorio_no_lugar_erro_nomeado(self):
        # Hardening F2 round 3 (2): mesma guarda de ``aplicar_decisao``
        # em ``garantir_decisao`` — diretório no lugar de ``decisao.yaml``
        # = ``ShelfError decisao_ilegivel``, diretório intacto. Comportamento
        # normal inalterado: ausente cria, existente nunca é tocado.
        from scraper.shelf import ShelfError, garantir_decisao

        pasta = self.shelf / "outra-pasta"
        pasta.mkdir()
        criado = garantir_decisao(pasta)
        self.assertTrue(criado.created)
        lido = yaml.safe_load((pasta / "decisao.yaml").read_text(encoding="utf-8"))
        self.assertEqual(lido["status"], "candidata")
        de_novo = garantir_decisao(pasta)
        self.assertFalse(de_novo.created)
        (pasta / "decisao.yaml").unlink()
        (pasta / "decisao.yaml").mkdir()
        with self.assertRaises(ShelfError) as ctx:
            garantir_decisao(pasta)
        self.assertEqual(ctx.exception.code, "decisao_ilegivel")
        self.assertTrue((pasta / "decisao.yaml").is_dir())
        self.assertEqual(list((pasta / "decisao.yaml").iterdir()), [])

    def test_oserror_na_carga_da_config_vira_falha_io_sem_traceback(self):
        # Hardening F2 round 3 (3): ``OSError`` da carga da config do
        # cadeado (``load_scraper_config``) vira ``falha_io`` nomeado,
        # mesmo padrão da escrita — antes vazava cru (só
        # ``ScraperConfigError`` era capturado).
        from unittest import mock

        import scraper.config as config_mod

        self.semear_decisao()
        antes = arvore_hash(self.shelf)
        with mock.patch.object(config_mod, "load_scraper_config",
                               side_effect=OSError("disco cheio simulado")):
            with self.assertRaises(SystemExit) as ctx:
                self.rodar(self.args(), clock=lambda: T1, config=None)
        self.assertIn("falha_io", str(ctx.exception))
        self.assertEqual(arvore_hash(self.shelf), antes)

    def test_decisao_yaml_como_diretorio_erro_nomeado_sem_traceback(self):
        # Fix F2 round 2 (2): decisao.yaml como diretório era lido como
        # ausente (is_file) e explodia cru no os.replace; agora é erro
        # nomeado (SystemExit), zero escrita.
        (self.pasta / "decisao.yaml").mkdir()
        antes = arvore_hash(self.shelf)
        with self.assertRaises(SystemExit) as ctx:
            self.rodar(self.args(), clock=lambda: T1)
        self.assertIn("decisao_ilegivel", str(ctx.exception))
        self.assertTrue((self.pasta / "decisao.yaml").is_dir())
        self.assertEqual(list((self.pasta / "decisao.yaml").iterdir()), [])
        self.assertEqual(arvore_hash(self.shelf), antes)

    def test_oserror_na_escrita_vira_falha_io_sem_traceback(self):
        # Fix F2 round 2 (2): OSError cru da escrita nunca vaza traceback;
        # CLI sai com `falha_io` nomeado (padrão do promote).
        from unittest import mock

        import scraper.shelf as shelf_mod

        self.semear_decisao()
        antes = arvore_hash(self.shelf)
        with mock.patch.object(shelf_mod, "aplicar_decisao",
                               side_effect=OSError("disco cheio simulado")):
            with self.assertRaises(SystemExit) as ctx:
                self.rodar(self.args(), clock=lambda: T1)
        self.assertIn("falha_io", str(ctx.exception))
        self.assertEqual(arvore_hash(self.shelf), antes)

    def test_lock_fresco_tick_em_execucao_zero_escrita(self):
        # Fix F2 round 2 (3): cadeado fresco do tick bloqueia o decide
        # com erro nomeado, sem esperar. Lock velho = takeover (prossegue).
        self.semear_decisao()
        self.semear_lock(T1)
        antes = arvore_hash(self.shelf)
        with self.assertRaises(SystemExit) as ctx:
            self.rodar(self.args(), clock=lambda: T1)
        self.assertIn("tick_em_execucao", str(ctx.exception))
        self.assertEqual(arvore_hash(self.shelf), antes)

    def test_lock_velho_takeover_decide_prossegue(self):
        self.semear_decisao()
        lock = self.semear_lock(T1 - timedelta(hours=10))
        r = self.rodar(self.args(), clock=lambda: T1)
        self.assertTrue(r["changed"])
        lido = yaml.safe_load((self.pasta / "decisao.yaml").read_text(encoding="utf-8"))
        self.assertEqual(lido["status"], "aprovada")
        # Decide respeita/toma-over o cadeado velho, mas não o adquire:
        # o arquivo do run morto fica como estava.
        self.assertTrue(lock.is_file())

    def test_registro_do_subcomando_decide(self):
        from cli.main import build_parser

        args = build_parser().parse_args(
            ["scraper", "decide", self.ext, "aprovar", "--destino", DESTINO_TEXTO])
        self.assertEqual(args.scraper_cmd, "decide")
        self.assertEqual((args.external_id, args.decisao, args.destino),
                         (self.ext, "aprovar", DESTINO_TEXTO))
        self.assertFalse(args.dry_run)
        self.assertTrue(callable(args.fn))
        args2 = build_parser().parse_args(
            ["scraper", "decide", self.ext, "rejeitar", "--dry-run"])
        self.assertEqual((args2.decisao, args2.dry_run), ("rejeitar", True))


if __name__ == "__main__":
    unittest.main()
