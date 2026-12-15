"""F6: arte do Windows (writers/windows_folder.py) + CLI --folder-art.

Gate G6.2/G6.3: folder.ico válido com 256px, desktop.ini na raiz, capa em
identidade/ com largura >= 640 (menor/inválida = erro nomeado, zero escrita).
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.writers.windows_folder import (  # noqa: E402
    WindowsFolderError,
    validate_cover,
    write_windows_folder,
)

GOLDEN = Path(__file__).resolve().parent / "golden" / "scraper"
RYAN_URL = "https://contentrewards.com/c/campaigns/0c325871-d6b5-48e5-a19b-1f8f75a4839c"
CAPTURED = "2026-12-14T12:00:00-03:00"


def make_cover(fmt="JPEG", size=(800, 600), cor=(200, 30, 30)):
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", size, cor).save(buf, format=fmt)
    return buf.getvalue()


def parse_ico(data: bytes):
    """[(largura, altura)] do diretório ICO; byte 0 = 256."""
    reservado = int.from_bytes(data[0:2], "little")
    tipo = int.from_bytes(data[2:4], "little")
    qtd = int.from_bytes(data[4:6], "little")
    entradas = []
    for i in range(qtd):
        off = 6 + i * 16
        w = data[off] or 256
        h = data[off + 1] or 256
        entradas.append((w, h))
    return reservado, tipo, entradas


class AttrRunnerFake:
    def __init__(self, rc=0, exc=None):
        self.calls = []
        self._rc, self._exc = rc, exc

    def __call__(self, cmd, **kw):
        self.calls.append(list(cmd))
        if self._exc is not None:
            raise self._exc
        return SimpleNamespace(returncode=self._rc, stdout="", stderr="sem attrib")


def sha1_arvore(root: Path):
    if not root.exists():
        return {}
    return {
        p.relative_to(root).as_posix(): hashlib.sha1(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


class WindowsFolderTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "campanha"
        self.root.mkdir(parents=True)

    def test_jpeg_gera_capa_ico_ini_e_attrib(self):
        cover = make_cover("JPEG")
        runner = AttrRunnerFake()
        res = write_windows_folder(self.root, cover, attr_runner=runner)

        capa = self.root / "identidade" / "capa.jpg"
        self.assertEqual(capa.read_bytes(), cover)
        self.assertEqual(res.capa_path, capa)
        self.assertEqual(res.largura, 800)

        reservado, tipo, entradas = parse_ico((self.root / "folder.ico").read_bytes())
        self.assertEqual((reservado, tipo), (0, 1))
        self.assertEqual(max(w for w, _ in entradas), 256)
        self.assertIn((16, 16), [(w, h) for w, h in entradas])

        ini = (self.root / "desktop.ini").read_text(encoding="utf-8")
        self.assertIn("[.ShellClassInfo]", ini)
        self.assertIn("IconResource=folder.ico,0", ini)
        self.assertIn("[ViewState]", ini)
        self.assertIn("Generic", ini)

        self.assertEqual(
            {Path(c[-1]).name for c in runner.calls}, {"folder.ico", "desktop.ini"}
        )
        for cmd in runner.calls:
            self.assertEqual(cmd[:3], ["attrib", "+h", "+s"])
        self.assertEqual(
            sorted(res.changed),
            ["desktop.ini", "folder.ico", "identidade/capa.jpg"],
        )
        self.assertEqual(res.warnings, [])

    def test_png_e_webp_por_magic(self):
        write_windows_folder(self.root, make_cover("PNG"), attr_runner=AttrRunnerFake())
        self.assertTrue((self.root / "identidade" / "capa.png").is_file())
        res = write_windows_folder(self.root, make_cover("WEBP"), attr_runner=AttrRunnerFake())
        self.assertTrue((self.root / "identidade" / "capa.webp").is_file())
        # Fix round 1 (Important 1): capa de outra extensão é PRESERVADA.
        self.assertTrue((self.root / "identidade" / "capa.png").is_file())
        self.assertIn("capa_antiga_preservada:png", res.warnings)
        self.assertFalse((self.root / "identidade" / "capa.jpg").exists())

    def test_troca_extensao_preserva_capa_manual_e_da_geracao_anterior(self):
        # Fix round 1 (Important 1): nome capa.* não prova proveniência — o
        # writer nunca unlinka capa de outra extensão, manual ou gerada.
        (self.root / "identidade").mkdir()
        sentinela = b"manual-jpg-nao-apagar"
        (self.root / "identidade" / "capa.jpg").write_bytes(sentinela)
        png = make_cover("PNG", cor=(0, 0, 200))
        res = write_windows_folder(self.root, png, attr_runner=AttrRunnerFake())
        self.assertEqual((self.root / "identidade" / "capa.jpg").read_bytes(), sentinela)
        self.assertEqual((self.root / "identidade" / "capa.png").read_bytes(), png)
        self.assertIn("capa_antiga_preservada:jpg", res.warnings)
        self.assertNotIn("identidade/capa.jpg", res.changed)

        # Troca entre duas gerações do próprio writer também preserva a anterior
        # (e mesma extensão segue o fluxo normal: capa.jpg é regravada).
        jpg = make_cover("JPEG", cor=(0, 200, 0))
        res2 = write_windows_folder(self.root, jpg, attr_runner=AttrRunnerFake())
        self.assertEqual((self.root / "identidade" / "capa.jpg").read_bytes(), jpg)
        self.assertEqual((self.root / "identidade" / "capa.png").read_bytes(), png)
        self.assertIn("capa_antiga_preservada:png", res2.warnings)

    def test_validate_cover_pura_sem_escrever(self):
        # Fix round 1 (Important 2): validação pura reutilizável pelo CLI.
        val = validate_cover(make_cover("PNG"))
        self.assertEqual((val.ext, val.largura, val.altura), ("png", 800, 600))
        self.assertTrue(val.ico_bytes)
        with self.assertRaises(WindowsFolderError) as ctx:
            validate_cover(make_cover(size=(320, 240)))
        self.assertEqual(ctx.exception.code, "capa_muito_pequena")
        self.assertEqual(sha1_arvore(self.root), {})

    def test_menor_que_640_recusa_sem_escrever(self):
        antes = sha1_arvore(self.root)
        with self.assertRaises(WindowsFolderError) as ctx:
            write_windows_folder(self.root, make_cover(size=(320, 240)), attr_runner=AttrRunnerFake())
        self.assertEqual(ctx.exception.code, "capa_muito_pequena")
        self.assertEqual(sha1_arvore(self.root), antes)

    def test_invalida_e_formato_desconhecido_recusam_sem_escrever(self):
        antes = sha1_arvore(self.root)
        lixo_png = b"\x89PNG\r\n\x1a\n" + b"lixo" * 10
        with self.assertRaises(WindowsFolderError) as ctx:
            write_windows_folder(self.root, lixo_png, attr_runner=AttrRunnerFake())
        self.assertEqual(ctx.exception.code, "capa_invalida")

        gif = make_cover("GIF")
        with self.assertRaises(WindowsFolderError) as ctx2:
            write_windows_folder(self.root, gif, attr_runner=AttrRunnerFake())
        self.assertEqual(ctx2.exception.code, "capa_formato_nao_suportado")
        self.assertEqual(sha1_arvore(self.root), antes)

    def test_desabilitado_zero_escrita_sem_warning(self):
        res = write_windows_folder(
            self.root, make_cover(), enabled=False, attr_runner=AttrRunnerFake()
        )
        self.assertEqual(res.changed, [])
        self.assertEqual(res.warnings, [])
        self.assertEqual(sha1_arvore(self.root), {})

    def test_cover_none_zero_escrita_com_warning_nomeado(self):
        res = write_windows_folder(self.root, None, attr_runner=AttrRunnerFake())
        self.assertEqual(res.changed, [])
        self.assertEqual(res.warnings, ["capa_ausente"])
        self.assertEqual(sha1_arvore(self.root), {})

    def test_idempotente_mesmos_bytes_changed_vazio_e_arquivos_intactos(self):
        cover = make_cover("JPEG")
        runner = AttrRunnerFake()
        write_windows_folder(self.root, cover, attr_runner=runner)
        depois1 = sha1_arvore(self.root)
        chamadas1 = len(runner.calls)
        res2 = write_windows_folder(self.root, cover, attr_runner=runner)
        self.assertEqual(res2.changed, [])
        self.assertEqual(sha1_arvore(self.root), depois1)
        self.assertEqual(len(runner.calls), chamadas1)

    def test_falha_do_attrib_vira_warning_nao_erro(self):
        res = write_windows_folder(
            self.root, make_cover(), attr_runner=AttrRunnerFake(rc=1)
        )
        self.assertTrue((self.root / "folder.ico").is_file())
        self.assertEqual(sorted(res.warnings), ["attrib_falhou:desktop.ini", "attrib_falhou:folder.ico"])

        res2_root = Path(self._tmp.name) / "outra"
        res2_root.mkdir()
        res2 = write_windows_folder(
            res2_root, make_cover(), attr_runner=AttrRunnerFake(exc=OSError("sem attrib"))
        )
        self.assertEqual(len(res2.warnings), 2)


class CliFolderArtTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.root = self.base / "campanha"
        (self.root / "documentos").mkdir(parents=True)
        self.cover = self.base / "capa-origem.jpg"
        self.cover.write_bytes(make_cover("JPEG"))
        self.snapshot = self._snapshot()

    def _snapshot(self):
        fixture = json.loads((GOLDEN / "2026-12-14T021114_queries.json").read_text(encoding="utf-8"))
        queries = {k: [v] for k, v in fixture["queries"].items()}
        snap = {
            "queries": queries,
            "inner_text": "Orçamento\n$3.362 / $5.000\n",
            "links": [],
            "url": RYAN_URL,
            "captured_at": CAPTURED,
        }
        p = self.base / "snapshot.json"
        p.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
        return p

    def _executar(self, dry_run=False, cover_file="padrao", attr_runner=None):
        from core.paths import Campaign as CoreCampaign
        from factories.scraper import cli

        saida = io.StringIO()
        args = SimpleNamespace(
            campaign="ryan-serhant",
            snapshot=str(self.snapshot),
            dry_run=dry_run,
            rollback=None,
            postiz=False,
            folder_art=True,
            cover_file=str(self.cover) if cover_file == "padrao" else cover_file,
        )
        with mock.patch.object(
            CoreCampaign, "find", classmethod(lambda cls, name: SimpleNamespace(root=self.root, influenciador=""))
        ), redirect_stdout(saida):
            retorno = cli.cmd_project(args, attr_runner=attr_runner or AttrRunnerFake())
        return retorno, saida.getvalue()

    def test_folder_art_aplica_writer_na_pasta_da_campanha(self):
        retorno, texto = self._executar(attr_runner=AttrRunnerFake())
        self.assertTrue((self.root / "identidade" / "capa.jpg").is_file())
        self.assertTrue((self.root / "folder.ico").is_file())
        self.assertTrue((self.root / "desktop.ini").is_file())
        art = retorno["folder_art"]
        self.assertIn("identidade/capa.jpg", art["changed"])
        self.assertTrue(art["sha1"])
        self.assertEqual(art["largura"], 800)
        self.assertIn("folder-art", texto)

    def test_folder_art_dry_run_desliga_a_arte(self):
        antes = sha1_arvore(self.root)
        retorno, _ = self._executar(dry_run=True)
        self.assertEqual(sha1_arvore(self.root), antes)
        self.assertIsNone(retorno["folder_art"])

    def test_folder_art_sem_cover_file_systemexit_nomeado_sem_escrever(self):
        antes = sha1_arvore(self.root)
        with self.assertRaises(SystemExit) as ctx:
            self._executar(cover_file=None)
        self.assertIn("--cover-file", str(ctx.exception))
        self.assertEqual(sha1_arvore(self.root), antes)
        self.assertFalse((self.root / ".clippia" / "scraper" / "runs").exists())

    def test_folder_art_capa_invalida_ou_pequena_zero_escrita_antes_do_journal(self):
        # Fix round 1 (Important 2): a capa é lida+validada antes do journal e
        # dos writers — inclusive em dry-run; falha = zero escrita na campanha.
        casos = [
            ("pequena", make_cover(size=(320, 240)), "capa_muito_pequena"),
            ("invalida", b"\x89PNG\r\n\x1a\n" + b"lixo" * 10, "capa_invalida"),
        ]
        for nome, dados, code in casos:
            for dry_run in (False, True):
                with self.subTest(nome=nome, dry_run=dry_run):
                    self.cover.write_bytes(dados)
                    antes = sha1_arvore(self.root)
                    with self.assertRaises(SystemExit) as ctx:
                        self._executar(dry_run=dry_run, cover_file=str(self.cover))
                    self.assertIn(code, str(ctx.exception))
                    self.assertEqual(sha1_arvore(self.root), antes)
                    self.assertFalse((self.root / ".clippia").exists())

    def test_folder_art_cover_file_inexistente_systemexit_nomeado(self):
        antes = sha1_arvore(self.root)
        with self.assertRaises(SystemExit) as ctx:
            self._executar(cover_file=str(self.base / "nao-existe.jpg"))
        self.assertIn("--cover-file", str(ctx.exception))
        self.assertEqual(sha1_arvore(self.root), antes)


if __name__ == "__main__":
    unittest.main()
