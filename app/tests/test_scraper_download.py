"""F5 do scraper: porta/adaptadores de download + stage (plano/apply/rollback).

Nenhum download real: runner do yt-dlp, opener HTTP e adaptadores do stage
são fakes que escrevem bytes conhecidos em tmp. Gates G5.1–G5.6 pinados.
"""
import hashlib
import io
import json
import sys
import tempfile
import unittest
from dataclasses import replace
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scraper.download.drive import DriveDownloader  # noqa: E402
from scraper.download.dropbox import DropboxDownloader  # noqa: E402
from scraper.download.stage import (  # noqa: E402
    DownloadConfirmError,
    apply_downloads,
    plan_downloads,
    rollback_downloads,
)
from scraper.download.youtube import YoutubeDownloader  # noqa: E402
from scraper.models import Campaign, Episode, canonical_json  # noqa: E402
from scraper.parse.episodes import extract_episode_refs, merge_episode_refs  # noqa: E402
from scraper.ports import DownloadError, DownloadRef, DownloadResult  # noqa: E402

YT = "5nNJtvwZYPo"


def sha1(b: bytes) -> str:
    return hashlib.sha1(b).hexdigest()


def arvore(root: Path, *, excluir_runs: bool = False) -> dict[str, str]:
    """Relativo posix -> sha1 dos bytes; com excluir_runs ignora o diário de runs."""
    out: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if excluir_runs and rel.startswith(".clippia/scraper/runs/"):
            continue
        out[rel] = sha1(p.read_bytes())
    return out


class FakeDownloader:
    """Adaptador do stage: grava payload conhecido ou levanta o erro dado."""

    def __init__(self, comportamento=None):
        # comportamento: {(kind, video_id): bytes | Exception}
        self.comportamento = comportamento or {}
        self.calls: list[tuple[str, str, str]] = []

    def download(self, ref: DownloadRef, dest_tmp: Path) -> DownloadResult:
        self.calls.append((ref.kind, ref.video_id, ref.url))
        acao = self.comportamento.get((ref.kind, ref.video_id), b"payload")
        if isinstance(acao, Exception):
            raise acao
        Path(dest_tmp).write_bytes(acao)
        return DownloadResult(bytes=len(acao), sha1=sha1(acao))


def ep(kind="youtube", video_id=YT, file="raw.mp4", url=""):
    return Episode(kind=kind, video_id=video_id, file=file, origin="gdoc", url=url)


class PlanoTests(unittest.TestCase):
    def test_g51_g52_dry_run_nao_escreve_nem_cria_dir_e_sha1_estavel(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "campanha"
            root.mkdir()
            episodios = [
                ep("youtube", "bBBBBBBBBBB", "bBBBBBBBBBB.mp4"),
                ep("drive", "aA-drive-123", "aA-drive-123.mp4"),
                ep("dropbox", "cC-drop-456", "cC-drop-456.mp4",
                   "https://www.dropbox.com/scl/fi/cC-drop-456/nome.mp4"),
            ]
            antes = arvore(root)
            p1 = plan_downloads(root, episodios)
            p2 = plan_downloads(root, episodios)
            self.assertEqual(arvore(root), antes)  # G5.1: zero escrita
            self.assertFalse((root / ".clippia").exists())  # nem journal no dry-run
            self.assertEqual(p1.plan_sha1, p2.plan_sha1)  # G5.2
            # sha1 é o do JSON canônico das entradas
            esperado = sha1(canonical_json(
                {"entries": [e.to_dict() for e in p1.entries]}
            ).encode("utf-8"))
            self.assertEqual(p1.plan_sha1, esperado)
            self.assertEqual(p1.sha1, p1.plan_sha1)
            # ordenadas por kind/id; destinos sob bruto/<Episode.file>
            self.assertEqual(
                [(e.kind, e.video_id) for e in p1.entries],
                [("drive", "aA-drive-123"), ("dropbox", "cC-drop-456"),
                 ("youtube", "bBBBBBBBBBB")],
            )
            self.assertEqual(
                [e.dest for e in p1.entries],
                ["bruto/aA-drive-123.mp4", "bruto/cC-drop-456.mp4", "bruto/bBBBBBBBBBB.mp4"],
            )
            self.assertTrue(all(e.action == "download" for e in p1.entries))

    def test_plano_url_canonica_sem_url_e_sanitiza_a_fornecida(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "campanha"
            root.mkdir()
            episodios = [
                ep("youtube", YT, "raw.mp4"),
                ep("drive", "driveId12345", "driveId12345.mp4"),
                ep("dropbox", "dropId123", "dropId123.mp4",
                   "https://www.dropbox.com/scl/fi/dropId123/nome final.mp4"
                   "?rlkey=SEGREDO&dl=0#frag"),
                ep("youtube", "aAAAAAAAAAA", "aAAAAAAAAAA.mp4",
                   f"https://www.youtube.com/watch?v=aAAAAAAAAAA&si=SEGREDO&t=9s"),
            ]
            urls = {(e.kind, e.video_id): e.url for e in plan_downloads(root, episodios).entries}
            self.assertEqual(urls[("youtube", YT)], f"https://www.youtube.com/watch?v={YT}")
            self.assertEqual(
                urls[("drive", "driveId12345")],
                "https://drive.google.com/file/d/driveId12345/view",
            )
            # Dropbox: path completo preservado, token/fragmento fora
            self.assertIn("/scl/fi/dropId123/", urls[("dropbox", "dropId123")])
            self.assertNotIn("SEGREDO", urls[("dropbox", "dropId123")])
            self.assertNotIn("frag", urls[("dropbox", "dropId123")])
            self.assertNotIn("SEGREDO", urls[("youtube", "aAAAAAAAAAA")])
            self.assertIn("t=9s", urls[("youtube", "aAAAAAAAAAA")])

    def test_plano_destino_existente_vira_skip_existe(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "campanha"
            (root / "bruto").mkdir(parents=True)
            (root / "bruto" / "raw.mp4").write_bytes(b"ja-existe")
            plan = plan_downloads(root, [ep(), ep("drive", "d1d1d1d1", "d1d1d1d1.mp4")])
            por_id = {e.video_id: e.action for e in plan.entries}
            self.assertEqual(por_id[YT], "skip_existe")
            self.assertEqual(por_id["d1d1d1d1"], "download")

    def test_plano_arquivo_invalido_recusa_nomeado(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "campanha"
            root.mkdir()
            with self.assertRaises(ValueError) as ctx:
                plan_downloads(root, [ep(file="../fora.mp4")])
            self.assertIn("arquivo_episodio_invalido", str(ctx.exception))


class ApplyTests(unittest.TestCase):
    def test_g53_confirm_errado_ou_vazio_recusa_zero_chamadas_zero_escrita(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "campanha"
            root.mkdir()
            plan = plan_downloads(root, [ep()])
            fake = FakeDownloader()
            antes = arvore(root)
            for confirm in ("0" * 40, ""):
                with self.assertRaises(DownloadConfirmError):
                    apply_downloads(root, plan, confirm_sha1=confirm,
                                    adapters={"youtube": fake})
            self.assertEqual(fake.calls, [])  # 0 chamadas de adapter
            self.assertEqual(arvore(root), antes)  # 0 escrita (nem journal)
            self.assertFalse((root / ".clippia").exists())

    def test_plano_adulterado_em_memoria_recusa_sem_adapter_nem_journal(self):
        # Fix round 1 (Important): entradas trocadas mantendo o plan_sha1 antigo
        # — o confirm bate com o CAMPO, mas o sha1 recalculado das entradas
        # diverge (stage.py:274), então nem adapter nem journal podem acontecer.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "campanha"
            root.mkdir()
            plan = plan_downloads(root, [ep()])
            adulterado = replace(
                plan, entries=(replace(plan.entries[0], dest="bruto/x.mp4"),)
            )
            self.assertEqual(adulterado.plan_sha1, plan.plan_sha1)  # campo intacto
            fake = FakeDownloader()
            antes = arvore(root)
            with self.assertRaises(DownloadConfirmError):
                apply_downloads(root, adulterado, confirm_sha1=plan.plan_sha1,
                                adapters={"youtube": fake})
            self.assertEqual(fake.calls, [])
            self.assertEqual(arvore(root), antes)
            self.assertFalse((root / ".clippia").exists())

    def test_g54_existente_preservado_byte_a_byte_e_skip_com_sha1(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "campanha"
            (root / "bruto").mkdir(parents=True)
            (root / "bruto" / "raw.mp4").write_bytes(b"intocado")
            episodios = [ep(), ep("drive", "driveId12345", "driveId12345.mp4")]
            plan = plan_downloads(root, episodios)
            fake = FakeDownloader({("drive", "driveId12345"): b"drive-bytes"})
            res = apply_downloads(root, plan, confirm_sha1=plan.plan_sha1,
                                  adapters={"youtube": fake, "drive": fake})
            self.assertEqual((root / "bruto" / "raw.mp4").read_bytes(), b"intocado")
            status = {r.video_id: r.status for r in res.entries}
            self.assertEqual(status[YT], "skip")
            self.assertEqual(status["driveId12345"], "ok")
            shas = {r.video_id: r.sha1 for r in res.entries}
            self.assertEqual(shas[YT], sha1(b"intocado"))  # sha1 do existente
            # adapter só foi chamado para o que faltava
            self.assertEqual([c[1] for c in fake.calls], ["driveId12345"])

    def test_apply_ok_sem_residuo_tmp_e_manifesto_com_plano_e_criados(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "campanha"
            root.mkdir()
            plan = plan_downloads(root, [ep()])
            fake = FakeDownloader({("youtube", YT): b"video-novo"})
            res = apply_downloads(root, plan, confirm_sha1=plan.plan_sha1,
                                  adapters={"youtube": fake})
            self.assertEqual((root / "bruto" / "raw.mp4").read_bytes(), b"video-novo")
            self.assertEqual([p.name for p in (root / "bruto").iterdir()], ["raw.mp4"])
            manifesto = json.loads(
                (res.journal_path / "manifesto.json").read_text(encoding="utf-8"))
            self.assertEqual(manifesto["plan_sha1"], plan.plan_sha1)
            self.assertEqual(manifesto["plano"]["entries"][0]["dest"], "bruto/raw.mp4")
            self.assertEqual(
                [(c["dest"], c["sha1"]) for c in manifesto["criados"]],
                [("bruto/raw.mp4", sha1(b"video-novo"))],
            )

    def test_g56_falha_no_meio_retomada_pula_concluidos_e_completa(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "campanha"
            root.mkdir()
            episodios = [
                ep("youtube", "aAAAAAAAAAA", "aAAAAAAAAAA.mp4"),
                ep("youtube", "bBBBBBBBBBB", "bBBBBBBBBBB.mp4"),
                ep("youtube", "cCCCCCCCCCC", "cCCCCCCCCCC.mp4"),
            ]
            plan = plan_downloads(root, episodios)
            fake1 = FakeDownloader({
                ("youtube", "aAAAAAAAAAA"): b"aaa",
                ("youtube", "bBBBBBBBBBB"): DownloadError("http_403", "403"),
                ("youtube", "cCCCCCCCCCC"): b"ccc",
            })
            res1 = apply_downloads(root, plan, confirm_sha1=plan.plan_sha1,
                                   adapters={"youtube": fake1})
            status1 = [(r.video_id, r.status) for r in res1.entries]
            self.assertEqual(status1, [
                ("aAAAAAAAAAA", "ok"),
                ("bBBBBBBBBBB", "failed:http_403"),
                ("cCCCCCCCCCC", "ok"),
            ])
            # journal do run 1 lista só os 2 criados (rollback cirúrgico)
            manifesto1 = json.loads(
                (res1.journal_path / "manifesto.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifesto1["criados"]), 2)

            # retomada: plano novo (concluídos viram skip_existe), adapter são
            plan2 = plan_downloads(root, episodios)
            fake2 = FakeDownloader({("youtube", "bBBBBBBBBBB"): b"bbb"})
            res2 = apply_downloads(root, plan2, confirm_sha1=plan2.plan_sha1,
                                   adapters={"youtube": fake2})
            self.assertEqual([c[1] for c in fake2.calls], ["bBBBBBBBBBB"])
            status2 = {r.video_id: r.status for r in res2.entries}
            self.assertEqual(status2, {
                "aAAAAAAAAAA": "skip", "bBBBBBBBBBB": "ok", "cCCCCCCCCCC": "skip",
            })
            self.assertEqual((root / "bruto" / "bBBBBBBBBBB.mp4").read_bytes(), b"bbb")
            self.assertEqual((root / "bruto" / "aAAAAAAAAAA.mp4").read_bytes(), b"aaa")

    def test_excecao_generica_vira_failed_nomeado_sem_vazar_mensagem(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "campanha"
            root.mkdir()
            episodios = [ep("youtube", "aAAAAAAAAAA", "aAAAAAAAAAA.mp4"),
                         ep("youtube", "bBBBBBBBBBB", "bBBBBBBBBBB.mp4")]
            plan = plan_downloads(root, episodios)
            fake = FakeDownloader({
                ("youtube", "aAAAAAAAAAA"): RuntimeError("boom-SEGREDO"),
                ("youtube", "bBBBBBBBBBB"): b"bbb",
            })
            res = apply_downloads(root, plan, confirm_sha1=plan.plan_sha1,
                                  adapters={"youtube": fake})
            status = {r.video_id: r.status for r in res.entries}
            self.assertEqual(status["aAAAAAAAAAA"], "failed:erro_inesperado")
            self.assertEqual(status["bBBBBBBBBBB"], "ok")
            manifesto_txt = (res.journal_path / "manifesto.json").read_text(encoding="utf-8")
            self.assertNotIn("SEGREDO", manifesto_txt)


class RollbackTests(unittest.TestCase):
    def _apply_com_preexistente(self, root: Path):
        (root / "bruto").mkdir(parents=True, exist_ok=True)
        (root / "bruto" / "raw.mp4").write_bytes(b"pre-existente")
        episodios = [ep(), ep("youtube", "bBBBBBBBBBB", "bBBBBBBBBBB.mp4")]
        plan = plan_downloads(root, episodios)
        fake = FakeDownloader({("youtube", "bBBBBBBBBBB"): b"novo"})
        res = apply_downloads(root, plan, confirm_sha1=plan.plan_sha1,
                              adapters={"youtube": fake})
        return plan, res

    def test_g55_apply_rollback_arvore_identica_exceto_runs_e_mesmo_plano(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "campanha"
            root.mkdir()
            (root / "bruto").mkdir()
            (root / "bruto" / "raw.mp4").write_bytes(b"pre-existente")
            antes = arvore(root, excluir_runs=True)
            plan, res = self._apply_com_preexistente(root)
            self.assertTrue((root / "bruto" / "bBBBBBBBBBB.mp4").is_file())
            rb = rollback_downloads(root, res.run_id)
            self.assertEqual(rb.removidos, ("bruto/bBBBBBBBBBB.mp4",))
            self.assertEqual(arvore(root, excluir_runs=True), antes)  # G5.5
            self.assertEqual((root / "bruto" / "raw.mp4").read_bytes(), b"pre-existente")
            # reaplicar (replan) gera o mesmo plano de antes do apply
            episodios = [ep(), ep("youtube", "bBBBBBBBBBB", "bBBBBBBBBBB.mp4")]
            self.assertEqual(plan_downloads(root, episodios).plan_sha1, plan.plan_sha1)

    def test_rollback_manifesto_adulterado_preserva_preexistente_sem_match_sha1(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "campanha"
            root.mkdir()
            _, res = self._apply_com_preexistente(root)
            mp = res.journal_path / "manifesto.json"
            manifesto = json.loads(mp.read_text(encoding="utf-8"))
            manifesto["criados"].append(
                {"dest": "bruto/raw.mp4", "sha1": "0" * 40, "bytes": 1,
                 "kind": "youtube", "video_id": YT})
            mp.write_text(json.dumps(manifesto), encoding="utf-8")
            rb = rollback_downloads(root, res.run_id)
            self.assertEqual((root / "bruto" / "raw.mp4").read_bytes(), b"pre-existente")
            self.assertIn("bruto/raw.mp4", rb.preservados)
            self.assertFalse((root / "bruto" / "bBBBBBBBBBB.mp4").exists())

    def test_rollback_caminho_fora_de_bruto_recusa_sem_apagar_nada(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "campanha"
            root.mkdir()
            _, res = self._apply_com_preexistente(root)
            mp = res.journal_path / "manifesto.json"
            manifesto = json.loads(mp.read_text(encoding="utf-8"))
            manifesto["criados"].append(
                {"dest": "documentos/fontes.yaml", "sha1": "0" * 40, "bytes": 0,
                 "kind": "youtube", "video_id": "x"})
            mp.write_text(json.dumps(manifesto), encoding="utf-8")
            with self.assertRaises(ValueError) as ctx:
                rollback_downloads(root, res.run_id)
            self.assertIn("rollback_destino_invalido", str(ctx.exception))
            self.assertTrue((root / "bruto" / "bBBBBBBBBBB.mp4").is_file())

    def test_rollback_run_inexistente_erro_nomeado(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "campanha"
            root.mkdir()
            with self.assertRaises(ValueError) as ctx:
                rollback_downloads(root, "20260101T000000-morto")
            self.assertIn("run_nao_encontrado", str(ctx.exception))


class FakeRunnerYtDlp:
    def __init__(self, payload=b"fake-mp4", returncode=0, stderr=""):
        self.payload = payload
        self.returncode = returncode
        self.stderr = stderr
        self.cmds: list[list[str]] = []

    def __call__(self, cmd, **kwargs):
        self.cmds.append(cmd)
        if self.returncode == 0:
            template = cmd[cmd.index("-o") + 1]
            alvo = template.replace("%(ext)s", "mp4")
            Path(alvo).write_bytes(self.payload)
            Path(template.replace("%(ext)s", "info.json")).write_text("{}", encoding="utf-8")
        return SimpleNamespace(returncode=self.returncode, stdout="", stderr=self.stderr)


class YoutubeAdapterTests(unittest.TestCase):
    def test_fake_runner_escreve_mp4_formato_e_sha1(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "saida.tmp"
            runner = FakeRunnerYtDlp(b"fake-mp4")
            dl = YoutubeDownloader(runner=runner)
            res = dl.download(DownloadRef(kind="youtube", video_id=YT, url=""), dest)
            self.assertEqual(dest.read_bytes(), b"fake-mp4")
            self.assertEqual((res.bytes, res.sha1), (len(b"fake-mp4"), sha1(b"fake-mp4")))
            cmd = runner.cmds[0]
            self.assertEqual(cmd[0], "yt-dlp")
            self.assertEqual(cmd[cmd.index("-f") + 1], "bv*+ba/b")
            self.assertEqual(cmd[cmd.index("--merge-output-format") + 1], "mp4")
            self.assertEqual(cmd[-1], f"https://www.youtube.com/watch?v={YT}")
            # nenhuma pasta temporária sobrou ao lado do destino
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["saida.tmp"])

    def test_js_runtime_node_e_env_sem_proxy(self):
        # Regressão Howard Lutnick: com proxy do ambiente o player API dá 403
        # e o yt-dlp só enxerga storyboard; node resolve os JS challenges.
        import os

        seen = {}

        class Runner(FakeRunnerYtDlp):
            def __call__(self, cmd, **kwargs):
                seen.update(kwargs)
                return super().__call__(cmd, **kwargs)

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "saida.tmp"
            runner = Runner()
            dl = YoutubeDownloader(runner=runner)
            with mock.patch("scraper.download.youtube.shutil.which",
                            return_value=r"C:\node\node.exe"), \
                    mock.patch.dict(os.environ, {"HTTP_PROXY": "http://127.0.0.1:1"}):
                dl.download(DownloadRef(kind="youtube", video_id=YT, url=""), dest)
            cmd = runner.cmds[0]
            self.assertEqual(cmd[cmd.index("--js-runtimes") + 1], "node")
            self.assertNotIn("HTTP_PROXY", seen.get("env") or {})

    def test_url_fornecida_tem_precedencia_sobre_canonica(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "saida.tmp"
            runner = FakeRunnerYtDlp()
            dl = YoutubeDownloader(runner=runner)
            dl.download(DownloadRef("youtube", YT, f"https://youtu.be/{YT}?t=5"), dest)
            self.assertEqual(runner.cmds[0][-1], f"https://youtu.be/{YT}?t=5")

    def test_falha_timeout_e_ausente_viram_erros_nomeados(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "saida.tmp"
            dl = YoutubeDownloader(runner=FakeRunnerYtDlp(returncode=2, stderr="ERROR: privado"))
            with self.assertRaises(DownloadError) as ctx:
                dl.download(DownloadRef("youtube", YT, ""), dest)
            self.assertEqual(ctx.exception.code, "yt_dlp_falhou")
            self.assertNotIn("Traceback", str(ctx.exception))

            def runner_timeout(cmd, **kw):
                import subprocess as _sp
                raise _sp.TimeoutExpired(cmd, kw.get("timeout", 0))

            dl2 = YoutubeDownloader(runner=runner_timeout)
            with self.assertRaises(DownloadError) as ctx2:
                dl2.download(DownloadRef("youtube", YT, ""), dest)
            self.assertEqual(ctx2.exception.code, "yt_dlp_timeout")

            def runner_ausente(cmd, **kw):
                raise FileNotFoundError("yt-dlp")

            dl3 = YoutubeDownloader(runner=runner_ausente)
            with self.assertRaises(DownloadError) as ctx3:
                dl3.download(DownloadRef("youtube", YT, ""), dest)
            self.assertEqual(ctx3.exception.code, "yt_dlp_ausente")
            self.assertFalse(dest.exists())


class FakeResp:
    def __init__(self, body: bytes, headers=None, status=200):
        self._buf = io.BytesIO(body)
        self.headers = headers or {}
        self.status = status

    def read(self, size=-1):
        return self._buf.read(size)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    """opener(url, timeout=) -> FakeResp; respostas por URL exata ou fila."""

    def __init__(self, respostas):
        self.respostas = list(respostas)  # lista de FakeResp, em ordem
        self.urls: list[str] = []

    def __call__(self, url, timeout=None):
        self.urls.append(url)
        return self.respostas.pop(0)


class DriveDropboxAdapterTests(unittest.TestCase):
    def test_drive_direto_url_uc_export_e_stream(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "saida.tmp"
            opener = FakeOpener([FakeResp(b"drive-bytes", {"Content-Type": "video/mp4"})])
            res = DriveDownloader(opener=opener).download(
                DownloadRef("drive", "driveId12345", ""), dest)
            self.assertIn("uc?export=download", opener.urls[0])
            self.assertIn("id=driveId12345", opener.urls[0])
            self.assertEqual(dest.read_bytes(), b"drive-bytes")
            self.assertEqual((res.bytes, res.sha1), (len(b"drive-bytes"), sha1(b"drive-bytes")))

    def test_drive_confirmacao_grande_pega_token_e_baixa_segundo(self):
        html = (
            '<html><form id="download-form" action="https://drive.usercontent.google.com/download" method="post">'
            '<input type="hidden" name="id" value="driveId12345">'
            '<input type="hidden" name="export" value="download">'
            '<input type="hidden" name="confirm" value="tok123">'
            "</form></html>"
        ).encode()
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "saida.tmp"
            opener = FakeOpener([
                FakeResp(html, {"Content-Type": "text/html; charset=utf-8"}),
                FakeResp(b"arquivo-grande", {"Content-Type": "video/mp4"}),
            ])
            res = DriveDownloader(opener=opener).download(
                DownloadRef("drive", "driveId12345", ""), dest)
            self.assertEqual(len(opener.urls), 2)
            self.assertIn("confirm=tok123", opener.urls[1])
            self.assertIn("id=driveId12345", opener.urls[1])
            self.assertEqual(dest.read_bytes(), b"arquivo-grande")
            self.assertEqual(res.sha1, sha1(b"arquivo-grande"))

    def test_drive_http_erro_e_html_sem_token_sao_erros_nomeados(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "saida.tmp"
            dl = DriveDownloader(opener=FakeOpener([FakeResp(b"no", {}, status=403)]))
            with self.assertRaises(DownloadError) as ctx:
                dl.download(DownloadRef("drive", "driveId12345", ""), dest)
            self.assertEqual(ctx.exception.code, "http_403")
            dl2 = DriveDownloader(opener=FakeOpener([
                FakeResp(b"<html>login</html>", {"Content-Type": "text/html"})]))
            with self.assertRaises(DownloadError) as ctx2:
                dl2.download(DownloadRef("drive", "driveId12345", ""), dest)
            self.assertEqual(ctx2.exception.code, "drive_confirmacao_ausente")

    def test_drive_segunda_resposta_html_tambem_recusa(self):
        html = (
            '<form><input type="hidden" name="id" value="driveId12345">'
            '<input type="hidden" name="confirm" value="tok123"></form>'
        ).encode()
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "saida.tmp"
            opener = FakeOpener([
                FakeResp(html, {"Content-Type": "text/html"}),
                FakeResp(b"<html>confirm de novo</html>", {"Content-Type": "text/html"}),
            ])
            with self.assertRaises(DownloadError) as ctx:
                DriveDownloader(opener=opener).download(
                    DownloadRef("drive", "driveId12345", ""), dest)
            self.assertEqual(ctx.exception.code, "drive_confirmacao_ausente")

    def test_dropbox_dl1_preserva_path_e_sem_url_falha_sem_chamar_opener(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "saida.tmp"
            opener = FakeOpener([FakeResp(b"drop-bytes", {"Content-Type": "video/mp4"})])
            url = "https://www.dropbox.com/scl/fi/abc123/meu%20video.mp4?dl=0"
            res = DropboxDownloader(opener=opener).download(
                DownloadRef("dropbox", "abc123", url), dest)
            self.assertTrue(opener.urls[0].startswith(
                "https://www.dropbox.com/scl/fi/abc123/meu%20video.mp4"))
            self.assertIn("dl=1", opener.urls[0])
            self.assertNotIn("dl=0", opener.urls[0])
            self.assertEqual(res.sha1, sha1(b"drop-bytes"))

            opener2 = FakeOpener([])
            with self.assertRaises(DownloadError) as ctx:
                DropboxDownloader(opener=opener2).download(
                    DownloadRef("dropbox", "abc123", ""), dest)
            self.assertEqual(ctx.exception.code, "sem_url")
            self.assertEqual(opener2.urls, [])


class EpisodeUrlTests(unittest.TestCase):
    def test_extractor_popula_url_sanitizada_sem_token(self):
        texto = (
            f"ep https://www.youtube.com/watch?v={YT}&si=SEGREDO&t=9s fim\n"
            "drop https://www.dropbox.com/scl/fi/dropId123/meu-video.mp4?rlkey=SEGREDO&st=XYZ"
        )
        eps = extract_episode_refs(texto, origin="gdoc")
        por_kind = {e.kind: e for e in eps}
        self.assertNotIn("SEGREDO", por_kind["youtube"].url)
        self.assertIn(f"v={YT}", por_kind["youtube"].url)
        self.assertEqual(
            por_kind["dropbox"].url,
            "https://www.dropbox.com/scl/fi/dropId123/meu-video.mp4",
        )

    def test_merge_preserva_url_e_modelo_legado_sem_url_carrega_vazio(self):
        merged = merge_episode_refs([[ep(url="https://youtu.be/x")]])
        self.assertEqual(merged[0].url, "https://youtu.be/x")
        legado = Campaign.from_dict({
            "source": "contentrewards", "external_id": "11111111-1111-1111-1111-111111111111",
            "url": "https://contentrewards.com/c/campaigns/x", "title": "t",
            "captured_at": "2026-01-01T00:00:00-03:00",
            "episodes": [{"kind": "dropbox", "video_id": "abc", "file": "raw.mp4"}],
        })
        self.assertEqual(legado.episodes[0].url, "")


class DownloadDetalheTests(unittest.TestCase):
    """Rodada guillaume: falha do yt-dlp grava a cauda do stderr no manifesto."""

    def test_falha_grava_detalhe_sanitizado_no_manifesto(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "campanha"
            root.mkdir()
            erro = DownloadError(
                "yt_dlp_falhou",
                "yt-dlp falhou (código 1): ERROR: unable to download video data: "
                "HTTP Error 403: Forbidden sig=SEGREDO123 clique bloqueado")
            fake = FakeDownloader({("youtube", YT): erro})
            plan = plan_downloads(root, [ep()])
            res = apply_downloads(root, plan, confirm_sha1=plan.plan_sha1,
                                  adapters={"youtube": fake})
            self.assertEqual(res.entries[0].status, "failed:yt_dlp_falhou")
            self.assertIn("HTTP Error 403", res.entries[0].detalhe)
            self.assertNotIn("SEGREDO123", res.entries[0].detalhe)
            manifesto = json.loads(
                (res.journal_path / "manifesto.json").read_text(encoding="utf-8"))
            detalhe = manifesto["resultados"][0]["detalhe"]
            self.assertIn("Forbidden", detalhe)
            self.assertNotIn("SEGREDO123", detalhe)


class CliDownloadTests(unittest.TestCase):
    def _snapshot(self, pasta: Path) -> Path:
        golden = Path(__file__).resolve().parent / "golden" / "scraper"
        fixture = json.loads(
            (golden / "2026-12-14T021114_queries.json").read_text(encoding="utf-8"))
        queries = {k: [v] for k, v in fixture["queries"].items()}
        snap = {
            "queries": queries,
            "inner_text": "Theinsidedeal X Ryan Serhant Clipping\nOrçamento\n$3.362 / $5.000\n",
            "links": [],
            "url": "https://contentrewards.com/c/campaigns/"
                   "0c325871-d6b5-48e5-a19b-1f8f75a4839c",
            "captured_at": "2026-12-14T02:11:14-03:00",
            "briefs": [{
                "origin": "gdoc", "source_url": "https://docs.google.com/document/d/x/edit",
                "sha256": "0" * 64,
                "text": f"video: https://www.youtube.com/watch?v={YT} ok",
            }],
        }
        p = pasta / "snapshot.json"
        p.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
        return p

    def _cmd(self, root: Path, *, snapshot=None, confirm=None, rollback=None):
        from core.paths import Campaign as CoreCampaign
        from factories.scraper import cli

        args = SimpleNamespace(campaign="ryan-serhant",
                               snapshot=str(snapshot) if snapshot else "",
                               confirm=confirm, rollback=rollback)
        saida = io.StringIO()
        with mock.patch.object(
            CoreCampaign, "find", classmethod(lambda cls, name: SimpleNamespace(root=root))
        ), redirect_stdout(saida):
            retorno = cli.cmd_download(args)
        return retorno, saida.getvalue()

    def test_cli_dry_run_imprime_plano_sem_escrever(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "campanha"
            root.mkdir()
            snapshot = self._snapshot(base)
            antes = arvore(root)
            saida, texto = self._cmd(root, snapshot=snapshot)
            self.assertTrue(saida["dry_run"])
            self.assertEqual(len(saida["plan_sha1"]), 40)
            self.assertIn(saida["plan_sha1"], texto)
            self.assertIn("bruto/raw.mp4", texto)
            self.assertEqual(arvore(root), antes)
            self.assertFalse((root / ".clippia").exists())

    def test_cli_confirm_errado_recusa_sem_escrever(self):
        from factories.scraper import cli  # noqa: F401  (import só p/ erro claro se quebrar)

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "campanha"
            root.mkdir()
            snapshot = self._snapshot(base)
            antes = arvore(root)
            with self.assertRaises(SystemExit):
                self._cmd(root, snapshot=snapshot, confirm="0" * 40)
            self.assertEqual(arvore(root), antes)
            self.assertFalse((root / ".clippia").exists())

    def test_cli_rollback_remove_so_criados_do_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "campanha"
            root.mkdir()
            plan = plan_downloads(root, [ep()])
            fake = FakeDownloader({("youtube", YT): b"via-cli"})
            res = apply_downloads(root, plan, confirm_sha1=plan.plan_sha1,
                                  adapters={"youtube": fake})
            self.assertTrue((root / "bruto" / "raw.mp4").is_file())
            saida, _ = self._cmd(root, rollback=res.run_id)
            self.assertEqual(saida["rollback"], res.run_id)
            self.assertFalse((root / "bruto" / "raw.mp4").exists())

    def test_cli_register_expoe_download_com_confirm_e_rollback(self):
        import argparse

        from factories.scraper.cli import register

        parser = argparse.ArgumentParser()
        sub = parser.add_subparsers()
        register(sub)
        args = parser.parse_args(
            ["scraper", "download", "--campaign", "x", "--snapshot", "s.json",
             "--confirm", "abc", "--rollback", "r1"])
        self.assertTrue(callable(args.fn))
        self.assertEqual((args.confirm, args.rollback), ("abc", "r1"))


if __name__ == "__main__":
    unittest.main()
