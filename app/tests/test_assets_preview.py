"""assets-preview/-exclude/-list (garimpo passo 0): excluido sai sem rede/download,
ID novo cria pasta+cheat+linha pendente (yt-dlp/thumb/ffmpeg mockados, tudo em tmp),
exclude apaga a pasta e e idempotente sem duplicar linha, e as 4 linhas reais do
indice research-previews sobrevivem intactas (leitura somente)."""
import base64
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.assets import preview  # noqa: E402
from factories.assets import cli as assets_cli  # noqa: E402

ID_NOVO = "ABCDEFGHIJK"
ID_EXCLUIDO = "jpAXJpj2FsM"


def mhtml_falso(partes: list[bytes]) -> bytes:
    blocos = ["MIME-Version: 1.0", 'Content-Type: multipart/related; boundary="B"', ""]
    blocos += ["--B", "Content-Type: text/html", "", "<html></html>"]
    for i, dados in enumerate(partes):
        blocos += ["--B", "Content-Type: image/webp", "Content-Transfer-Encoding: base64",
                   f"Content-Location: https://i.ytimg.com/sb/x/storyboard3_L2/M{i}.jpg", "",
                   base64.b64encode(dados).decode()]
    blocos.append("--B--")
    return ("\r\n".join(blocos) + "\r\n").encode()


class Fakes:
    """Transporte falso: thumb via opener, yt-dlp e ffmpeg via runner (assinatura subprocess.run)."""

    def __init__(self):
        self.thumbs: list[str] = []
        self.cmds: list[list[str]] = []

    def opener(self, url: str) -> bytes:
        self.thumbs.append(url)
        return b"\xff\xd8\xffthumb-fake"

    def runner(self, cmd, **kw):
        self.cmds.append(list(cmd))
        if cmd[0] == "yt-dlp":
            template = cmd[cmd.index("-o") + 1]
            destino = Path(template.replace("%(ext)s", "mhtml"))
            destino.write_bytes(mhtml_falso([b"RIFF-fake-peca-0", b"RIFF-fake-peca-1"]))
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        if cmd[0] == "ffmpeg":
            Path(cmd[-1]).write_bytes(b"\xff\xd8\xffcheat-fake")
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        raise AssertionError(f"comando inesperado: {cmd[0]}")


class TestAssetsPreview(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.broll = Path(self.tmp.name) / "broll"
        self.p = mock.patch.dict(os.environ, {"BROLL_ROOT": str(self.broll)})
        self.p.start()
        self.addCleanup(self.p.stop)
        self.fakes = Fakes()

    def pasta(self, vid: str) -> Path:
        return preview.preview_dir() / vid

    def linhas(self) -> list[dict]:
        return [json.loads(l) for l in preview.index_path().read_text(encoding="utf-8").splitlines() if l.strip()]

    def test_a_excluido_zero_download(self):
        preview._upsert(ID_EXCLUIDO, preview._nova_entrada(
            ID_EXCLUIDO, "https://www.youtube.com/shorts/" + ID_EXCLUIDO,
            "mae aplaudindo (S4 C3)", "excluido", "legenda amarela queimada"))

        def proibido(*a, **kw):
            raise AssertionError("rede/download tentado para ID excluido")

        r = preview.inspecionar(ID_EXCLUIDO, opener=proibido, runner=proibido)
        self.assertEqual((r["veredito"], r["motivo"], r["linha"]),
                         ("excluido", "legenda amarela queimada", 1))
        self.assertFalse(self.pasta(ID_EXCLUIDO).exists())

        buf = io.StringIO()
        with redirect_stdout(buf):
            assets_cli.cmd_assets_preview(SimpleNamespace(alvo=ID_EXCLUIDO, concept=""))
        self.assertEqual(buf.getvalue().strip(),
                         f"EXCLUIDO {ID_EXCLUIDO}: legenda amarela queimada (index.jsonl:1)")

    def test_b_id_novo_cria_pasta_cheat_e_linha_pendente(self):
        r = preview.inspecionar("https://www.youtube.com/shorts/" + ID_NOVO, conceito="noiva",
                                opener=self.fakes.opener, runner=self.fakes.runner)
        pasta = self.pasta(ID_NOVO)
        self.assertEqual(r["veredito"], "pendente")
        self.assertEqual(r["pasta"], str(pasta))
        self.assertTrue((pasta / "thumb.jpg").is_file() and (pasta / "thumb.jpg").stat().st_size > 0)
        self.assertEqual((pasta / "storyboard.webp").read_bytes(), b"RIFF-fake-peca-0")
        self.assertTrue((pasta / "cheat.jpg").is_file())
        # so os 3 arquivos do contrato ficam na pasta (staging do sb0 some)
        self.assertEqual(sorted(x.name for x in pasta.iterdir()),
                         ["cheat.jpg", "storyboard.webp", "thumb.jpg"])
        linhas = self.linhas()
        self.assertEqual(len(linhas), 1)
        self.assertEqual((linhas[0]["video_id"], linhas[0]["veredito"], linhas[0]["conceito"]),
                         (ID_NOVO, "pendente", "noiva"))
        # video NUNCA baixado: so thumb (maxresdefault) + yt-dlp -f sb0 + ffmpeg do cheat
        self.assertEqual(self.fakes.thumbs, [f"https://i.ytimg.com/vi/{ID_NOVO}/maxresdefault.jpg"])
        self.assertEqual([c[0] for c in self.fakes.cmds], ["yt-dlp", "ffmpeg"])
        self.assertEqual(self.fakes.cmds[0][1:3], ["-f", "sb0"])
        # ja inspecionado: reaproveita a pasta sem nova rede
        fakes2 = Fakes()
        r2 = preview.inspecionar(ID_NOVO, opener=fakes2.opener, runner=fakes2.runner)
        self.assertEqual((r2["veredito"], r2["pasta"]), ("pendente", str(pasta)))
        self.assertEqual((fakes2.thumbs, fakes2.cmds), ([], []))

    def test_c_exclude_apaga_pasta_e_idempotente_sem_duplicar(self):
        preview.inspecionar(ID_NOVO, conceito="noiva", opener=self.fakes.opener, runner=self.fakes.runner)
        r = preview.excluir(ID_NOVO, "texto na tela")
        self.assertFalse(r["ja_excluido"])
        self.assertFalse(self.pasta(ID_NOVO).exists())
        linhas = self.linhas()
        self.assertEqual(len(linhas), 1)
        self.assertEqual((linhas[0]["veredito"], linhas[0]["motivo"]), ("excluido", "texto na tela"))
        r2 = preview.excluir(ID_NOVO, "motivo diferente")
        self.assertTrue(r2["ja_excluido"])
        linhas = self.linhas()
        self.assertEqual(len(linhas), 1)  # sem duplicar; motivo original preservado
        self.assertEqual(linhas[0]["motivo"], "texto na tela")

    def test_list_filtra_por_conceito(self):
        preview.inspecionar(ID_NOVO, conceito="noiva", opener=self.fakes.opener, runner=self.fakes.runner)
        preview.excluir(ID_EXCLUIDO, "logo TikTok")
        self.assertEqual([e["video_id"] for e in preview.listar()], [ID_NOVO, ID_EXCLUIDO])
        self.assertEqual([e["video_id"] for e in preview.listar(conceito="NOIVA")], [ID_NOVO])
        self.assertEqual(preview.listar(conceito="inexistente"), [])

    def test_preserva_bytes_e_crlf_das_linhas_nao_tocadas(self):
        """Upsert (append e update) nao pode reescrever as outras linhas: bytes e
        terminador CRLF do arquivo ficam intactos (gate do indice real)."""
        preview.preview_dir().mkdir(parents=True, exist_ok=True)
        original = (json.dumps(preview._nova_entrada(ID_EXCLUIDO, "u", "c", "excluido", "m"),
                               ensure_ascii=False) + "\r\n").encode("utf-8")
        preview.index_path().write_bytes(original)
        preview._upsert(ID_NOVO, preview._nova_entrada(ID_NOVO, "u2", "noiva", "pendente"))
        raw = preview.index_path().read_bytes()
        self.assertTrue(raw.startswith(original))
        self.assertEqual(raw.count(b"\r\n"), 2)
        preview._upsert(ID_NOVO, preview._nova_entrada(ID_NOVO, "u2", "noiva", "excluido", "x"))
        raw2 = preview.index_path().read_bytes()
        self.assertTrue(raw2.startswith(original))
        self.assertEqual(len(raw2.splitlines()), 2)

    def test_d_quatro_linhas_reais_intactas(self):
        """Leitura somente do indice vivo (helper padrao, BROLL_ROOT fora): as 4
        exclusoes reais do spike/garimpo seguem byte a byte no arquivo."""
        env = {k: v for k, v in os.environ.items() if k != "BROLL_ROOT"}
        with mock.patch.dict(os.environ, env, clear=True):
            path, brutas, entradas = preview.ler_indice()
        if not path.is_file():
            self.skipTest(f"indice real ausente neste ambiente: {path}")
        # as 4 linhas reais seguem intactas no topo do indice (novas linhas depois
        # delas nao ferem o gate; o que vale e o conteudo/ordem das primeiras 4)
        self.assertGreaterEqual(len(brutas), 4)
        self.assertEqual([e["video_id"] for _i, e in entradas[:4]],
                         ["jpAXJpj2FsM", "pSCFW0ySgXE", "SWkMYO9V_-k", "CgkFnggeWrQ"])
        self.assertTrue(all(e["veredito"] == "excluido" for _i, e in entradas[:4]))
        self.assertEqual([e["motivo"] for _i, e in entradas[:4]], [
            "legenda amarela queimada + watermark (preview spike 2026-12-23)",
            "logo TikTok + @usuario queimados (preview spike 2026-12-23)",
            "logo/marca na tela (garimpo C3 2026-12-23)",
            "watermark (garimpo C3 2026-12-23)"])
        for bruta, (_i, e) in zip(brutas[:4], entradas[:4]):   # linha crua = json da entrada
            self.assertEqual(json.loads(bruta)["video_id"], e["video_id"])


if __name__ == "__main__":
    unittest.main()
