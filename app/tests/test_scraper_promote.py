"""F11: promoção (mover) + expurgo/tombstone da prateleira (só tmp).

Semeia pastas no layout REAL da F10 (atual.json canônico + campanha.yaml
projeção via shelf.projecao_campanha + decisao.yaml + capa/brief/metrics)
numa prateleira temporária; destino de promoção também em tmp — nunca
Cortes/ nem a prateleira real.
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
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.models import Agency, Budget, Campaign, Payout  # noqa: E402
from scraper.shelf import projecao_campanha  # noqa: E402

FUSO = timezone(timedelta(hours=-3))
AGORA = datetime(2026, 12, 14, 15, 0, 0, tzinfo=FUSO)
TS_AGORA = AGORA.isoformat(timespec="seconds")
CAPA_BYTES = b"\x89PNG\r\n\x1a\nfake-png-capa-f11"


def relogio_fixo():
    return AGORA


def uid(n: int) -> str:
    return f"{n:08d}-0000-4000-8000-{n:012d}"


def arvore_hash(root: Path) -> dict[str, str]:
    out = {}
    if not root.exists():
        return out
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[p.relative_to(root).as_posix()] = hashlib.sha1(p.read_bytes()).hexdigest()
    return out


def semear(root: Path, external_id: str, *, nome_pasta: str | None = None,
           titulo="Campanha Teste", status_campanha="active",
           total=500_000, spent=100_000, decidido_status="candidata",
           destino=None, ultimo_ok="2026-12-14T00:00:00-03:00",
           historico=None, com_capa=True, com_brief=True, com_metrics=True,
           extras=None) -> Path:
    """Pasta no layout F10 real; historico = lista de dicts (captured_at/status/budget)."""
    pasta = root / (nome_pasta or external_id)
    scraper_dir = pasta / ".clippia" / "scraper"
    scraper_dir.mkdir(parents=True, exist_ok=True)
    capturado = ultimo_ok
    canonica = Campaign(
        source="contentrewards", external_id=external_id,
        url=f"https://contentrewards.com/c/campaigns/{external_id}",
        title=titulo, captured_at=capturado, agency=Agency(name="Agência Teste"),
        status=status_campanha, category="Podcast", participants=10,
        payout=[Payout(platform="instagram", cpm_cents=150)],
        budget=Budget(spent_cents=spent, total_cents=total),
    )
    (scraper_dir / "atual.json").write_text(canonica.to_json(), encoding="utf-8")
    (pasta / "campanha.yaml").write_text(projecao_campanha(canonica), encoding="utf-8")
    (pasta / "decisao.yaml").write_text(yaml.safe_dump(
        {"status": decidido_status, "destino": destino,
         "decided_at": "2026-12-14T10:00:00-03:00", "reason": None},
        sort_keys=False, allow_unicode=True), encoding="utf-8")
    linhas = historico if historico is not None else [{"captured_at": capturado}]
    (scraper_dir / "historico.jsonl").write_text(
        "".join(json.dumps(linha) + "\n" for linha in linhas), encoding="utf-8")
    (scraper_dir / "snapshots").mkdir(parents=True, exist_ok=True)
    (scraper_dir / "snapshots" / "snap-1.json").write_text(
        json.dumps({"query": "campaigns/detail"}) + "\n", encoding="utf-8")
    if com_capa:
        (pasta / "capa.png").write_bytes(CAPA_BYTES)
    if com_brief:
        (pasta / "brief.txt").write_text("Brief público F11\n", encoding="utf-8")
    if com_metrics:
        (pasta / "metrics.yaml").write_text("views: 42\n", encoding="utf-8")
    for rel, conteudo in (extras or {}).items():
        caminho = pasta / rel
        caminho.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(conteudo, bytes):
            caminho.write_bytes(conteudo)
        else:
            caminho.write_text(conteudo, encoding="utf-8")
    return pasta


def obs_encerrada(ts: str, *, status="ended", total=500_000, spent=500_000):
    return {"captured_at": ts, "status": status,
            "budget": {"spent_cents": spent, "total_cents": total,
                       "remaining_cents": total - spent}}


DESTINO = {"tipo": "podcast", "influenciador": "inside-deal", "campanha": "ryan-serhant"}


class PromoteTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.shelf = self.base / "campaigns"
        self.shelf.mkdir()
        self.saida = self.base / "Cortes"
        self.saida.mkdir()
        self.dest = self.saida / "podcast" / "inside-deal" / "ryan-serhant"
        self.ext = uid(1)

    def plano(self):
        from scraper.writers.promote import plan_promotion

        return plan_promotion(self.shelf, self.ext, self.dest)

    def test_plano_deterministico_mapa_e_zero_escrita(self):
        semear(self.shelf, self.ext, decidido_status="aprovada", destino=DESTINO,
               extras={"nota.txt": "extra meu\n", "pasta_extra/x.txt": "x\n"})
        antes_shelf = arvore_hash(self.shelf)
        antes_saida = arvore_hash(self.saida)
        p1 = self.plano()
        p2 = self.plano()
        self.assertEqual(p1.plan_sha1, p2.plan_sha1)
        self.assertEqual(len(p1.plan_sha1), 40)
        mapa = {e.origem: e.destino for e in p1.entries}
        self.assertEqual(mapa[".clippia/scraper/atual.json"],
                         ".clippia/scraper/atual.json")
        self.assertEqual(mapa[".clippia/scraper/snapshots/snap-1.json"],
                         ".clippia/scraper/snapshots/snap-1.json")
        self.assertEqual(mapa["campanha.yaml"], "documentos/campanha.yaml")
        self.assertEqual(mapa["capa.png"], "identidade/capa.png")
        self.assertEqual(mapa["decisao.yaml"], ".clippia/scraper/decisao.yaml")
        self.assertEqual(mapa["metrics.yaml"], ".clippia/scraper/metrics.yaml")
        self.assertEqual(mapa["brief.txt"], "brief.txt")  # extra verbatim na raiz
        self.assertEqual(mapa["nota.txt"], "nota.txt")
        self.assertEqual(mapa["pasta_extra/x.txt"], "pasta_extra/x.txt")
        for e in p1.entries:
            origem = self.shelf / self.ext / e.origem
            self.assertEqual(e.sha1, hashlib.sha1(origem.read_bytes()).hexdigest())
        self.assertEqual(arvore_hash(self.shelf), antes_shelf)
        self.assertEqual(arvore_hash(self.saida), antes_saida)
        self.assertFalse(self.dest.exists())

    def test_plano_exclui_lock_e_tmp_e_apply_nao_copia(self):
        # Minor final: lock/tmp transitórios do vault fora do plano e do apply.
        from scraper.writers.promote import apply_promotion

        pasta = semear(self.shelf, self.ext, decidido_status="aprovada", destino=DESTINO,
                       extras={".clippia/scraper/historico.jsonl.lock": "lock\n",
                               "x.tmp": "tmp\n",
                               ".tmp-deadbeef": "tmp2\n"})
        plano = self.plano()
        origens = {e.origem for e in plano.entries}
        self.assertNotIn(".clippia/scraper/historico.jsonl.lock", origens)
        self.assertNotIn("x.tmp", origens)
        self.assertNotIn(".tmp-deadbeef", origens)
        self.assertIn(".clippia/scraper/historico.jsonl", origens)
        resultado = apply_promotion(self.shelf, self.ext, self.dest,
                                    confirm_sha1=plano.plan_sha1, clock=relogio_fixo)
        self.assertEqual(resultado.plan_sha1, plano.plan_sha1)
        nomes_dest = {p.relative_to(self.dest).as_posix()
                      for p in self.dest.rglob("*") if p.is_file()}
        self.assertNotIn(".clippia/scraper/historico.jsonl.lock", nomes_dest)
        self.assertNotIn("x.tmp", nomes_dest)
        self.assertNotIn(".tmp-deadbeef", nomes_dest)
        self.assertTrue((self.dest / ".clippia" / "scraper" / "historico.jsonl").is_file())
        self.assertFalse(pasta.exists())

    def test_confirm_errado_recusa_zero_escrita(self):
        from scraper.writers.promote import PromoteError, apply_promotion

        semear(self.shelf, self.ext, decidido_status="aprovada", destino=DESTINO)
        antes = arvore_hash(self.shelf)
        with self.assertRaises(PromoteError) as ctx:
            apply_promotion(self.shelf, self.ext, self.dest,
                            confirm_sha1="0" * 40, clock=relogio_fixo)
        self.assertEqual(ctx.exception.code, "confirm_divergente")
        self.assertEqual(arvore_hash(self.shelf), antes)
        self.assertFalse(self.dest.exists())

    def test_fonte_alterada_pos_plano_recusa(self):
        from scraper.writers.promote import PromoteError, apply_promotion

        pasta = semear(self.shelf, self.ext, decidido_status="aprovada", destino=DESTINO)
        plano = self.plano()
        (pasta / "brief.txt").write_text("brief editado depois do plano\n", encoding="utf-8")
        with self.assertRaises(PromoteError) as ctx:
            apply_promotion(self.shelf, self.ext, self.dest,
                            confirm_sha1=plano.plan_sha1, clock=relogio_fixo)
        self.assertEqual(ctx.exception.code, "confirm_divergente")
        self.assertFalse(self.dest.exists())
        self.assertEqual((pasta / "brief.txt").read_text(encoding="utf-8"),
                         "brief editado depois do plano\n")

    def test_destino_nao_vazio_recusa_no_plano_e_no_apply(self):
        from scraper.writers.promote import PromoteError, apply_promotion

        semear(self.shelf, self.ext, decidido_status="aprovada", destino=DESTINO)
        self.dest.mkdir(parents=True)
        (self.dest / "ja-existe.txt").write_text("não mexer\n", encoding="utf-8")
        antes = arvore_hash(self.shelf)
        with self.assertRaises(PromoteError) as ctx:
            self.plano()
        self.assertEqual(ctx.exception.code, "destino_nao_vazio")
        with self.assertRaises(PromoteError) as ctx2:
            apply_promotion(self.shelf, self.ext, self.dest,
                            confirm_sha1="qualquer", clock=relogio_fixo)
        self.assertEqual(ctx2.exception.code, "destino_nao_vazio")
        self.assertEqual((self.dest / "ja-existe.txt").read_text(encoding="utf-8"), "não mexer\n")
        self.assertEqual(arvore_hash(self.shelf), antes)

    def test_plano_recusa_destino_com_ancestral_arquivo(self):
        from scraper.writers.promote import PromoteError, plan_promotion

        semear(self.shelf, self.ext, decidido_status="aprovada", destino=DESTINO)
        bloqueio = self.saida / "bloqueio"
        bloqueio.write_text("sou arquivo\n", encoding="utf-8")
        with self.assertRaises(PromoteError) as ctx:
            plan_promotion(self.shelf, self.ext, bloqueio / "filho")
        self.assertEqual(ctx.exception.code, "destino_invalido")

    def test_plano_recusa_id_divergente_do_atual(self):
        from scraper.writers.promote import PromoteError

        semear(self.shelf, self.ext, nome_pasta=uid(99),
               decidido_status="aprovada", destino=DESTINO)
        # pasta uid(99) com atual.external_id == self.ext (divergente do nome)
        from scraper.writers.promote import plan_promotion

        with self.assertRaises(PromoteError) as ctx:
            plan_promotion(self.shelf, uid(99), self.dest)
        self.assertEqual(ctx.exception.code, "external_id_divergente")

    def test_apply_confere_mapa_inteiro_e_remove_pasta(self):
        from scraper.tick import run_tick
        from scraper.writers.promote import apply_promotion

        pasta = semear(self.shelf, self.ext, decidido_status="aprovada", destino=DESTINO,
                       extras={"nota.txt": "extra meu\n"})
        outra = uid(2)
        semear(self.shelf, outra)
        run_tick(self.shelf, provider=None, clock=relogio_fixo)
        originais = {p.relative_to(pasta).as_posix(): p.read_bytes()
                     for p in sorted(pasta.rglob("*")) if p.is_file()}
        plano = self.plano()
        resultado = apply_promotion(self.shelf, self.ext, self.dest,
                                    confirm_sha1=plano.plan_sha1, clock=relogio_fixo)
        self.assertEqual(resultado.plan_sha1, plano.plan_sha1)
        self.assertTrue(resultado.run_id)
        # verbatim: destino sha1 == origem, byte a byte
        for e in plano.entries:
            if e.kind != "verbatim":
                continue
            self.assertEqual((self.dest / e.destino).read_bytes(),
                             originais[e.origem], e.destino)
        # projeção transformada: conteúdo preservado + shelf_decision
        projetada = yaml.safe_load(
            (self.dest / "documentos" / "campanha.yaml").read_text(encoding="utf-8"))
        self.assertEqual(projetada["external_id"], self.ext)
        bloco = projetada["shelf_decision"]
        self.assertEqual(bloco["external_id"], self.ext)
        self.assertEqual(bloco["decided_at"], "2026-12-14T10:00:00-03:00")
        self.assertEqual(bloco["moved_at"], TS_AGORA)
        self.assertIn(self.ext, bloco["de"])
        # destino final da pasta da prateleira
        self.assertFalse(pasta.exists())
        self.assertTrue((self.dest / "identidade" / "capa.png").is_file())
        promovidas = [json.loads(l) for l in
                      (self.shelf / "promovidas.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        self.assertEqual(len(promovidas), 1)
        self.assertEqual(promovidas[0]["external_id"], self.ext)
        self.assertEqual(promovidas[0]["run_id"], resultado.run_id)
        self.assertEqual(promovidas[0]["ts"], TS_AGORA)
        indice = (self.shelf / "index.yaml").read_text(encoding="utf-8")
        self.assertNotIn(self.ext, indice)
        self.assertIn(outra, indice)
        journal = self.shelf / "runs" / f"promote-{resultado.run_id}" / "manifesto.json"
        self.assertTrue(journal.is_file())

    def test_rollback_restaura_byte_a_byte_e_remove_dest(self):
        from scraper.writers.promote import apply_promotion, rollback_promotion

        pasta = semear(self.shelf, self.ext, decidido_status="aprovada", destino=DESTINO,
                       extras={"nota.txt": "extra meu\n"})
        arvore_antes = arvore_hash(pasta)
        plano = self.plano()
        resultado = apply_promotion(self.shelf, self.ext, self.dest,
                                    confirm_sha1=plano.plan_sha1, clock=relogio_fixo)
        self.assertFalse(pasta.exists())
        volta = rollback_promotion(self.shelf, resultado.run_id)
        self.assertEqual(volta.run_id, resultado.run_id)
        self.assertEqual(arvore_hash(pasta), arvore_antes)
        self.assertFalse(self.dest.exists())
        caminho_promovidas = self.shelf / "promovidas.jsonl"
        promovidas = caminho_promovidas.read_text(encoding="utf-8") if caminho_promovidas.is_file() else ""
        self.assertNotIn(resultado.run_id, promovidas)
        indice = (self.shelf / "index.yaml").read_text(encoding="utf-8")
        self.assertIn(self.ext, indice)

    def test_rollback_recusa_destino_com_arquivo_fora_do_run(self):
        from scraper.writers.promote import PromoteError, apply_promotion, rollback_promotion

        pasta = semear(self.shelf, self.ext, decidido_status="aprovada", destino=DESTINO)
        plano = self.plano()
        resultado = apply_promotion(self.shelf, self.ext, self.dest,
                                    confirm_sha1=plano.plan_sha1, clock=relogio_fixo)
        (self.dest / "arquivo-do-usuario.txt").write_text("não apagar\n", encoding="utf-8")
        with self.assertRaises(PromoteError) as ctx:
            rollback_promotion(self.shelf, resultado.run_id)
        self.assertEqual(ctx.exception.code, "destino_divergente")
        self.assertEqual((self.dest / "arquivo-do-usuario.txt").read_text(encoding="utf-8"),
                         "não apagar\n")
        self.assertFalse(pasta.exists())

    def test_rollback_recria_destino_vazio_preexistente(self):
        from scraper.writers.promote import apply_promotion, rollback_promotion

        semear(self.shelf, self.ext, decidido_status="aprovada", destino=DESTINO)
        self.dest.mkdir(parents=True)  # existia vazio antes do apply
        plano = self.plano()
        resultado = apply_promotion(self.shelf, self.ext, self.dest,
                                    confirm_sha1=plano.plan_sha1, clock=relogio_fixo)
        rollback_promotion(self.shelf, resultado.run_id)
        self.assertTrue(self.dest.is_dir())
        self.assertEqual(list(self.dest.iterdir()), [])

    def test_falha_no_backup_vira_falhou_nomeado_sem_tocar_destino(self):
        # Fix round 1 (I2): journal+manifesto existem antes do backup; IO cru
        # vira PromoteError falha_io com run_id/journal + manifesto falhou.
        import scraper.writers.promote as promote_mod
        from scraper.writers.promote import PromoteError, apply_promotion

        pasta = semear(self.shelf, self.ext, decidido_status="aprovada", destino=DESTINO)
        antes = arvore_hash(pasta)
        plano = self.plano()
        real_write_bytes = Path.write_bytes

        def falhar_backup(self_path, data):
            if "promote-" in str(self_path) and "backup" in str(self_path):
                raise OSError("disco cheio simulado")
            return real_write_bytes(self_path, data)

        with mock.patch.object(Path, "write_bytes", falhar_backup):
            with self.assertRaises(PromoteError) as ctx:
                apply_promotion(self.shelf, self.ext, self.dest,
                                confirm_sha1=plano.plan_sha1, clock=relogio_fixo)
        exc = ctx.exception
        self.assertEqual(exc.code, "falha_io")
        self.assertTrue(exc.run_id)
        manifesto = json.loads(
            (self.shelf / "runs" / f"promote-{exc.run_id}" / "manifesto.json")
            .read_text(encoding="utf-8"))
        self.assertEqual(manifesto["status"], "falhou")
        self.assertFalse(self.dest.exists())
        self.assertEqual(arvore_hash(pasta), antes)
        _ = promote_mod

    def test_falha_no_append_promovidas_vira_falhou_e_cli_sem_traceback(self):
        # Fix round 1 (I2): append falhou -> destino podado, origem intacta,
        # manifesto falhou; CLI imprime código+run_id+journal (SystemExit).
        import scraper.writers.promote as promote_mod
        from factories.scraper import cli
        from scraper.writers.promote import PromoteError, apply_promotion

        pasta = semear(self.shelf, self.ext, decidido_status="aprovada", destino=DESTINO)
        antes = arvore_hash(pasta)
        plano = self.plano()
        with mock.patch.object(promote_mod, "append_jsonl_atomic",
                               side_effect=OSError("travado simulado")):
            with self.assertRaises(PromoteError) as ctx:
                apply_promotion(self.shelf, self.ext, self.dest,
                                confirm_sha1=plano.plan_sha1, clock=relogio_fixo)
        self.assertEqual(ctx.exception.code, "falha_io")
        self.assertTrue(ctx.exception.run_id)
        manifesto = json.loads(
            (ctx.exception.journal_path / "manifesto.json").read_text(encoding="utf-8"))
        self.assertEqual(manifesto["status"], "falhou")
        self.assertFalse((self.dest / "brief.txt").exists())
        self.assertEqual(arvore_hash(pasta), antes)
        self.assertFalse((self.shelf / "promovidas.jsonl").exists())
        # CLI: mesmo ponto de falha vira SystemExit nomeado, sem traceback
        plano2 = self.plano()
        with mock.patch.object(promote_mod, "append_jsonl_atomic",
                               side_effect=OSError("travado simulado")):
            with redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as ctx_cli:
                    cli.cmd_promote(SimpleNamespace(
                        external_id=self.ext, confirm=plano2.plan_sha1, rollback=None),
                        shelf_root=self.shelf, saida_root=self.saida, clock=relogio_fixo)
        msg = str(ctx_cli.exception)
        self.assertIn("falha_io", msg)
        self.assertIn("run_id=", msg)
        self.assertIn("journal=", msg)
        self.assertEqual(arvore_hash(pasta), antes)

    def test_falha_na_copia_preserva_arquivo_de_terceiro_no_destino(self):
        # Fix round 1 (I5): a poda do caminho de falha remove só os arquivos
        # do run (sha conferido); arquivo plantado na janela fica intacto.
        import scraper.writers.promote as promote_mod
        from scraper.writers.promote import PromoteError, apply_promotion

        pasta = semear(self.shelf, self.ext, decidido_status="aprovada", destino=DESTINO)
        antes = arvore_hash(pasta)
        plano = self.plano()
        real_atomic = promote_mod._atomic_write
        estado = {"copias": 0}

        def copiar_com_falha(path, dados, *, replace):
            if Path(path).resolve().is_relative_to(self.dest.resolve()):
                estado["copias"] += 1
                if estado["copias"] == 1:
                    real_atomic(path, dados, replace=replace)
                    self.dest.mkdir(parents=True, exist_ok=True)
                    (self.dest / "terceiro.txt").write_text("não era do run\n", encoding="utf-8")
                    return
                raise OSError("falha injetada na cópia")
            return real_atomic(path, dados, replace=replace)

        with mock.patch.object(promote_mod, "_atomic_write", copiar_com_falha):
            with self.assertRaises(PromoteError) as ctx:
                apply_promotion(self.shelf, self.ext, self.dest,
                                confirm_sha1=plano.plan_sha1, clock=relogio_fixo)
        self.assertEqual(ctx.exception.code, "falha_io")
        self.assertEqual((self.dest / "terceiro.txt").read_text(encoding="utf-8"),
                         "não era do run\n")
        self.assertFalse((self.dest / ".clippia" / "scraper" / "atual.json").exists())
        self.assertTrue(self.dest.is_dir())  # dest_root nunca é removido pela poda
        self.assertEqual(arvore_hash(pasta), antes)

    def test_rollback_duplo_recusa_e_preserva_edicao_pos_rollback(self):
        # Fix round 1 (I3): manifesto já rollback -> 2ª recusa nomeada.
        from scraper.writers.promote import PromoteError, apply_promotion, rollback_promotion

        pasta = semear(self.shelf, self.ext, decidido_status="aprovada", destino=DESTINO)
        plano = self.plano()
        resultado = apply_promotion(self.shelf, self.ext, self.dest,
                                    confirm_sha1=plano.plan_sha1, clock=relogio_fixo)
        rollback_promotion(self.shelf, resultado.run_id)
        (pasta / "brief.txt").write_text("edição pós-rollback\n", encoding="utf-8")
        with self.assertRaises(PromoteError) as ctx:
            rollback_promotion(self.shelf, resultado.run_id)
        self.assertEqual(ctx.exception.code, "rollback_ja_aplicado")
        self.assertEqual((pasta / "brief.txt").read_text(encoding="utf-8"),
                         "edição pós-rollback\n")
        self.assertFalse(self.dest.exists())

    def test_rollback_recusa_destino_editado_pos_apply(self):
        # Fix round 1 (I3): sha1 do destino diverge do manifesto -> recusa
        # total; o editado fica intacto e a pasta não é restaurada.
        from scraper.writers.promote import PromoteError, apply_promotion, rollback_promotion

        pasta = semear(self.shelf, self.ext, decidido_status="aprovada", destino=DESTINO)
        plano = self.plano()
        resultado = apply_promotion(self.shelf, self.ext, self.dest,
                                    confirm_sha1=plano.plan_sha1, clock=relogio_fixo)
        (self.dest / "brief.txt").write_text("editado depois do apply\n", encoding="utf-8")
        with self.assertRaises(PromoteError) as ctx:
            rollback_promotion(self.shelf, resultado.run_id)
        self.assertEqual(ctx.exception.code, "destino_divergente")
        self.assertEqual((self.dest / "brief.txt").read_text(encoding="utf-8"),
                         "editado depois do apply\n")
        self.assertFalse(pasta.exists())

    def test_rollback_run_inexistente_recusa_nomeado(self):
        from scraper.writers.promote import PromoteError, rollback_promotion

        with self.assertRaises(PromoteError) as ctx:
            rollback_promotion(self.shelf, "run-que-nao-existe")
        self.assertEqual(ctx.exception.code, "journal_invalido")


class PurgeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.shelf = self.base / "campaigns"
        self.shelf.mkdir()

    def test_rejeitada_apaga_com_tombstone_e_manifesto_aprovada_intacta(self):
        from scraper.writers.purge import purge_decided

        rej, aprov, cand = uid(11), uid(12), uid(13)
        pasta_rej = semear(self.shelf, rej, decidido_status="rejeitada", total=700_000, spent=123_456)
        sha_decisao_rej = hashlib.sha1((pasta_rej / "decisao.yaml").read_bytes()).hexdigest()
        pasta_aprov = semear(self.shelf, aprov, decidido_status="aprovada")
        pasta_cand = semear(self.shelf, cand)
        fora = semear(self.base, uid(14), decidido_status="rejeitada")
        arvore_aprov = arvore_hash(pasta_aprov)
        resultado = purge_decided(self.shelf, clock=relogio_fixo)
        self.assertEqual(list(resultado.removidas), [rej])
        self.assertFalse((self.shelf / rej).exists())
        self.assertEqual(arvore_hash(pasta_aprov), arvore_aprov)
        self.assertTrue(pasta_cand.is_dir())
        self.assertTrue(fora.is_dir())  # fora da raiz: nunca tocada
        self.assertEqual(len(resultado.tombstones), 1)
        tomb = resultado.tombstones[0]
        self.assertEqual(tomb["external_id"], rej)
        self.assertEqual(tomb["source"], "contentrewards")
        self.assertEqual(tomb["reason"], "rejeitada_usuario")
        self.assertEqual(tomb["budget_total_cents"], 700_000)
        self.assertEqual(tomb["budget_spent_cents"], 123_456)
        self.assertEqual(tomb["ts"], TS_AGORA)
        self.assertEqual(tomb["run_id"], resultado.run_id)
        linhas = (self.shelf / "descartadas.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual([json.loads(l) for l in linhas if l.strip()], [tomb])
        self.assertIsNotNone(resultado.manifest_path)
        manifesto = json.loads(resultado.manifest_path.read_text(encoding="utf-8"))
        alvo = manifesto["alvos"][0]
        self.assertEqual(alvo["external_id"], rej)
        hashes = {a["caminho"]: a["sha1"] for a in alvo["arquivos"]}
        self.assertEqual(hashes["decisao.yaml"], sha_decisao_rej)
        self.assertIn(".clippia/scraper/atual.json", hashes)

    def test_aprovada_encerrada_intocada(self):
        from scraper.writers.purge import purge_decided

        ext = uid(21)
        ts1, ts2 = "2026-12-13T00:00:00-03:00", "2026-12-14T00:00:00-03:00"
        pasta = semear(self.shelf, ext, decidido_status="aprovada",
                       status_campanha="ended", spent=500_000,
                       historico=[obs_encerrada(ts1), obs_encerrada(ts2)])
        arvore = arvore_hash(pasta)
        resultado = purge_decided(self.shelf, clock=relogio_fixo)
        self.assertEqual(list(resultado.removidas), [])
        self.assertEqual(arvore_hash(pasta), arvore)
        self.assertFalse((self.shelf / "descartadas.jsonl").exists())

    def test_encerrada_uma_vez_nao_apaga_duas_apaga(self):
        from scraper.writers.purge import purge_decided

        ts1, ts2 = "2026-12-13T00:00:00-03:00", "2026-12-14T00:00:00-03:00"
        uma = uid(22)
        semear(self.shelf, uma, status_campanha="ended", spent=500_000,
               ultimo_ok=ts2, historico=[obs_encerrada(ts2)])  # mesma coleta do atual
        duas = uid(23)
        semear(self.shelf, duas, status_campanha="ended", spent=100_000,
               ultimo_ok=ts2, historico=[obs_encerrada(ts1), obs_encerrada(ts2)])
        resultado = purge_decided(self.shelf, clock=relogio_fixo)
        self.assertEqual(list(resultado.removidas), [duas])
        self.assertTrue((self.shelf / uma).is_dir())
        self.assertFalse((self.shelf / duas).exists())
        tomb = resultado.tombstones[0]
        self.assertEqual(tomb["reason"], "encerrada_status")
        self.assertEqual(tomb["budget_total_cents"], 500_000)
        self.assertEqual(tomb["budget_spent_cents"], 100_000)

    def test_encerrada_sem_orcamento_apaga_com_reason(self):
        from scraper.writers.purge import purge_decided

        ts1, ts2 = "2026-12-13T00:00:00-03:00", "2026-12-14T00:00:00-03:00"
        ext = uid(24)
        semear(self.shelf, ext, status_campanha="active", spent=500_000,
               ultimo_ok=ts2,
               historico=[obs_encerrada(ts1, status="active"), obs_encerrada(ts2, status="active")])
        resultado = purge_decided(self.shelf, clock=relogio_fixo)
        self.assertEqual(list(resultado.removidas), [ext])
        self.assertEqual(resultado.tombstones[0]["reason"], "encerrada_sem_orcamento")

    def test_encerrada_nao_consecutiva_nao_apaga(self):
        from scraper.writers.purge import purge_decided

        ts1, ts2, ts3 = ("2026-12-12T00:00:00-03:00", "2026-12-13T00:00:00-03:00",
                         "2026-12-14T00:00:00-03:00")
        ext = uid(25)
        ativa = {"captured_at": ts2, "status": "active",
                 "budget": {"spent_cents": 100_000, "total_cents": 500_000,
                            "remaining_cents": 400_000}}
        semear(self.shelf, ext, status_campanha="ended", spent=500_000, ultimo_ok=ts3,
               historico=[obs_encerrada(ts1), ativa])
        resultado = purge_decided(self.shelf, clock=relogio_fixo)
        self.assertEqual(list(resultado.removidas), [])
        self.assertTrue((self.shelf / ext).is_dir())

    def test_id_divergente_recusa_so_ela_e_purga_as_validas(self):
        # Fix round 1 (I1): §7.12.5 recusa SÓ a divergente; a quebrada não
        # bloqueia o expurgo das válidas para sempre.
        from scraper.writers.purge import purge_decided

        divergente = semear(self.shelf, uid(31), nome_pasta=uid(32),
                            decidido_status="rejeitada")
        valida = semear(self.shelf, uid(33), decidido_status="rejeitada")
        antes_div = arvore_hash(divergente)
        resultado = purge_decided(self.shelf, clock=relogio_fixo)
        self.assertIn(f"purge_refused:{uid(32)}:external_id_divergente",
                      list(resultado.recusadas))
        self.assertEqual(list(resultado.removidas), [uid(33)])
        self.assertEqual(arvore_hash(divergente), antes_div)
        self.assertFalse((self.shelf / uid(33)).exists())
        tombstones = (self.shelf / "descartadas.jsonl").read_text(encoding="utf-8")
        self.assertIn(uid(33), tombstones)
        self.assertNotIn(uid(32), tombstones)

    def test_dry_run_nao_apaga_nem_tombstone_nem_manifesto(self):
        from scraper.writers.purge import purge_decided

        semear(self.shelf, uid(41), decidido_status="rejeitada")
        antes = arvore_hash(self.shelf)
        resultado = purge_decided(self.shelf, dry_run=True, clock=relogio_fixo)
        self.assertTrue(resultado.dry_run)
        self.assertEqual(list(resultado.removidas), [uid(41)])
        self.assertEqual(arvore_hash(self.shelf), antes)


class TickPurgeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.shelf = Path(self._tmp.name) / "campaigns"
        self.shelf.mkdir()

    def test_tick_sem_provider_purga_rejeitada_e_sai_do_indice(self):
        from scraper.config import ScraperConfig
        from scraper.tick import run_tick

        rej, cand = uid(51), uid(52)
        semear(self.shelf, rej, decidido_status="rejeitada")
        semear(self.shelf, cand)
        resultado = run_tick(self.shelf, ScraperConfig(), provider=None, clock=relogio_fixo)
        self.assertEqual(resultado.status, "skipped_browser_unavailable")
        self.assertEqual(resultado.counters["purged"], 1)
        self.assertFalse((self.shelf / rej).exists())
        self.assertTrue((self.shelf / cand).is_dir())
        indice = (self.shelf / "index.yaml").read_text(encoding="utf-8")
        self.assertNotIn(rej, indice)
        self.assertIn(cand, indice)
        tombstones = (self.shelf / "descartadas.jsonl").read_text(encoding="utf-8")
        self.assertIn(rej, tombstones)

    def test_tick_nao_recria_purgada_na_descoberta_do_mesmo_run(self):
        from scraper.config import ScraperConfig
        from scraper.tick import run_tick

        try:
            from test_scraper_tick import fetcher_padrao, montar_provider, payload
        except ImportError:  # roda como pacote tests.* a partir de app/
            from tests.test_scraper_tick import fetcher_padrao, montar_provider, payload

        rej = uid(54)
        semear(self.shelf, rej, decidido_status="rejeitada")
        dados = payload(rej, "Campanha Rejeitada")
        provider = montar_provider([(rej, dados, False)], {rej: dados})
        resultado = run_tick(self.shelf, ScraperConfig(), provider=provider,
                             fetcher=fetcher_padrao(), clock=relogio_fixo)
        self.assertEqual(resultado.counters["purged"], 1)
        self.assertEqual(resultado.counters["created"], 0)
        self.assertGreaterEqual(resultado.counters["skip_tombstone"], 1)
        self.assertFalse((self.shelf / rej).exists())

    def test_tick_purge_falha_num_alvo_outros_purgam_e_nao_recria(self):
        # Fix round 1 (I4): rmtree falha num alvo -> purge_falhou nomeado sem
        # tombstone p/ ele, os demais purgam; o tick re-deriva as pastas e
        # NÃO recria pasta alguma (nem a purgada, nem zumbi da falhada).
        import shutil

        import scraper.writers.purge as purge_mod
        from scraper.config import ScraperConfig
        from scraper.tick import run_tick

        ok_id, falho_id = uid(55), uid(56)
        semear(self.shelf, ok_id, decidido_status="rejeitada")
        pasta_falha = semear(self.shelf, falho_id, decidido_status="rejeitada")
        antes_falha = arvore_hash(pasta_falha)
        real_rmtree = shutil.rmtree

        def rmtree_falhando(path, *args, **kwargs):
            if Path(path).name == falho_id:
                raise OSError("arquivo travado simulado")
            return real_rmtree(path, *args, **kwargs)

        with mock.patch.object(purge_mod.shutil, "rmtree", rmtree_falhando):
            resultado = run_tick(self.shelf, ScraperConfig(), provider=None,
                                 clock=relogio_fixo)
        self.assertEqual(resultado.counters["purged"], 1)
        self.assertEqual(resultado.counters["purge_falhou"], 1)
        self.assertTrue(any(w.startswith(f"purge_falhou:{falho_id}:")
                            for w in resultado.warnings))
        self.assertFalse((self.shelf / ok_id).exists())
        # A falhada segue com os MESMOS arquivos (a manutenção pode regenerar
        # a projeção dela, como em qualquer pasta viva — o que não pode é
        # nascer arquivo novo nem sumir arquivo: nada de pasta zumbi/parcial).
        depois_falha = arvore_hash(pasta_falha)
        self.assertEqual(set(depois_falha), set(antes_falha))
        for rel in ("brief.txt", ".clippia/scraper/atual.json", "decisao.yaml"):
            self.assertEqual(depois_falha[rel], antes_falha[rel], rel)
        tombstones = (self.shelf / "descartadas.jsonl").read_text(encoding="utf-8")
        self.assertIn(ok_id, tombstones)
        self.assertNotIn(falho_id, tombstones)
        indice = (self.shelf / "index.yaml").read_text(encoding="utf-8")
        self.assertNotIn(ok_id, indice)
        self.assertIn(falho_id, indice)

    def test_tick_dry_run_nao_purga(self):
        from scraper.config import ScraperConfig
        from scraper.tick import run_tick

        rej = uid(53)
        semear(self.shelf, rej, decidido_status="rejeitada")
        (self.shelf / "index.yaml").write_text("# Gerado: scraper\ncampanhas: []\n", encoding="utf-8")
        antes = arvore_hash(self.shelf)
        resultado = run_tick(self.shelf, ScraperConfig(), provider=None,
                             clock=relogio_fixo, dry_run=True)
        self.assertEqual(resultado.status, "dry_run")
        self.assertEqual(resultado.counters["purged"], 1)
        self.assertEqual(arvore_hash(self.shelf), antes)
        self.assertFalse((self.shelf / "descartadas.jsonl").exists())


class CliPromoteTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.shelf = self.base / "campaigns"
        self.shelf.mkdir()
        self.saida = self.base / "Cortes"
        self.saida.mkdir()
        self.ext = uid(61)

    def args(self, **kw):
        base = dict(external_id=self.ext, confirm=None, rollback=None)
        base.update(kw)
        return SimpleNamespace(**base)

    def test_registro_do_subcomando_promote(self):
        from cli.main import build_parser

        args = build_parser().parse_args(["scraper", "promote", self.ext])
        self.assertEqual(args.scraper_cmd, "promote")
        self.assertEqual(args.external_id, self.ext)
        self.assertTrue(callable(args.fn))
        args2 = build_parser().parse_args(
            ["scraper", "promote", self.ext, "--confirm", "abc", "--rollback", "run1"])
        self.assertEqual((args2.confirm, args2.rollback), ("abc", "run1"))

    def test_sem_confirm_so_imprime_plano_zero_escrita(self):
        from factories.scraper import cli

        semear(self.shelf, self.ext, decidido_status="aprovada", destino=DESTINO)
        antes = arvore_hash(self.shelf)
        saida = io.StringIO()
        with redirect_stdout(saida):
            retorno = cli.cmd_promote(self.args(), shelf_root=self.shelf,
                                      saida_root=self.saida, clock=relogio_fixo)
        self.assertTrue(retorno["dry_run"])
        self.assertEqual(len(retorno["plan_sha1"]), 40)
        self.assertIn(retorno["plan_sha1"], saida.getvalue())
        self.assertEqual(arvore_hash(self.shelf), antes)
        self.assertFalse((self.saida / "podcast" / "inside-deal" / "ryan-serhant").exists())

    def test_sem_destino_nao_aprovada_recusa_antes_de_escrever(self):
        from factories.scraper import cli

        semear(self.shelf, self.ext, decidido_status="aprovada", destino=None)
        antes = arvore_hash(self.shelf)
        with self.assertRaises(SystemExit) as ctx:
            cli.cmd_promote(self.args(), shelf_root=self.shelf, saida_root=self.saida)
        self.assertIn("destino", str(ctx.exception))
        self.assertEqual(arvore_hash(self.shelf), antes)

    def test_com_confirm_move_e_rollback_pela_cli(self):
        from factories.scraper import cli

        pasta = semear(self.shelf, self.ext, decidido_status="aprovada", destino=DESTINO)
        arvore_antes = arvore_hash(pasta)
        saida = io.StringIO()
        with redirect_stdout(saida):
            plano = cli.cmd_promote(self.args(), shelf_root=self.shelf,
                                    saida_root=self.saida, clock=relogio_fixo)
        dest = self.saida / "podcast" / "inside-deal" / "ryan-serhant"
        with redirect_stdout(io.StringIO()):
            feito = cli.cmd_promote(self.args(confirm=plano["plan_sha1"]),
                                    shelf_root=self.shelf, saida_root=self.saida,
                                    clock=relogio_fixo)
        self.assertTrue((dest / "documentos" / "campanha.yaml").is_file())
        self.assertFalse(pasta.exists())
        with redirect_stdout(io.StringIO()):
            cli.cmd_promote(self.args(rollback=feito["run_id"]),
                            shelf_root=self.shelf, saida_root=self.saida, clock=relogio_fixo)
        self.assertEqual(arvore_hash(pasta), arvore_antes)
        self.assertFalse(dest.exists())


if __name__ == "__main__":
    unittest.main()
