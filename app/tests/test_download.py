import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.download import asset, episode, ytdlp  # noqa: E402


def fake_runner(calls, info=None, fail=False):
    """Simula o yt-dlp: grava dl.mp4 e dl.info.json na pasta do -o."""
    def run(cmd, **kw):
        calls.append(cmd)
        if cmd[0] != "yt-dlp":
            return SimpleNamespace(returncode=1, stdout="", stderr="sem ffmpeg no teste")
        if fail:
            return SimpleNamespace(returncode=1, stdout="", stderr="HTTP 403")
        out = Path(cmd[cmd.index("-o") + 1])
        d = out.parent
        (d / "dl.mp4").write_bytes(b"video")
        (d / "dl.info.json").write_text(json.dumps(info or {"title": "Cejudo Sparring!", "id": "abc123", "channel": "Canal", "webpage_url": "https://y/abc123", "extractor_key": "Youtube"}), encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    return run


class FakeCampaign:
    def __init__(self, root: Path):
        self.root = root
        self.cortes = root / "cortes"
        self.bruto = root / "bruto"
        self.cortes.mkdir(); self.bruto.mkdir()


class Comando(unittest.TestCase):
    def test_secao_exata_e_so_video(self):
        cmd = ytdlp.build_command(ytdlp.Request("u", video_only=True, section=(20, 22)), "o")
        self.assertIn("*20-22", cmd)
        self.assertIn("--force-keyframes-at-cuts", cmd)
        self.assertNotIn("--merge-output-format", cmd)
        self.assertNotIn("+ba", " ".join(cmd))
        self.assertEqual(cmd[cmd.index("-S") + 1], "res:1080")              # lado menor: vertical 1080x1920 não cai para 608x1080
        self.assertNotIn("height<=", " ".join(cmd))
        ep = ytdlp.build_command(ytdlp.Request("u"), "o")
        self.assertIn("--merge-output-format", ep)


class Folha(unittest.TestCase):
    def test_grade_sem_faixa_preta(self):
        self.assertEqual(asset.sheet_grid(2.0), (2, 1, 2))
        self.assertEqual(asset.sheet_grid(4.0), (4, 1, 4))
        self.assertEqual(asset.sheet_grid(8.4), (6, 2, 8))
        self.assertEqual(asset.sheet_grid(99), (6, 4, 24))
        self.assertEqual(asset.sheet_grid(None), (6, 4, 24))
        self.assertEqual(asset.sheet_grid(0.2), (1, 1, 1))


class Adaptador(unittest.TestCase):
    def test_entrega_sem_sobrescrever_e_limpa_tmp(self):
        d = Path(tempfile.mkdtemp())
        calls = []
        r = ytdlp.YtDlp(fake_runner(calls)).fetch(ytdlp.Request("u"), d, "alvo")
        self.assertEqual(r.file, d / "alvo.mp4")
        self.assertEqual(r.info["id"], "abc123")
        self.assertEqual([p.name for p in d.iterdir()], ["alvo.mp4"])           # sem .tmp-*
        with self.assertRaises(SystemExit):
            ytdlp.YtDlp(fake_runner(calls)).fetch(ytdlp.Request("u"), d, "alvo")
        self.assertEqual([p.name for p in d.iterdir()], ["alvo.mp4"])           # a falha também limpa

    def test_falha_do_yt_dlp_limpa_tmp(self):
        d = Path(tempfile.mkdtemp())
        with self.assertRaises(SystemExit):
            ytdlp.YtDlp(fake_runner([], fail=True)).fetch(ytdlp.Request("u"), d, "x")
        self.assertEqual(list(d.iterdir()), [])


class Asset(unittest.TestCase):
    def test_clip_so_id(self):
        for ruim in ("../x", "C1/..", ""):
            with self.assertRaises(SystemExit):
                asset.validar_clip(ruim)
        # Novos formatos aceitos: C02, c01, 1, 001, "001 Título"
        self.assertEqual(asset.validar_clip("C02"), "C02")
        self.assertEqual(asset.validar_clip("c01"), "c01")  # lowercase agora é aceito
        self.assertEqual(asset.validar_clip("1"), "1")      # número simples
        self.assertEqual(asset.validar_clip("001"), "001")  # zero-padded

    def test_download_gera_video_sidecar_nulo_e_limita_dur(self):
        c = FakeCampaign(Path(tempfile.mkdtemp()))
        calls = []
        dl = ytdlp.YtDlp(fake_runner(calls))
        with self.assertRaises(SystemExit):
            asset.download_asset(c, "C02", "u", 0, 99, dl=dl, runner=fake_runner(calls))
        from core.cliplayout import clip_dir
        clip_folder = clip_dir(c, "2 Teste")  # novo layout: 002 Teste
        r = asset.download_asset(c, "2 Teste", "https://y/abc123", 20, 4, "Cejudo treinando", dl=dl, runner=fake_runner(calls))
        self.assertEqual(r["arquivo"].name, "cejudo-sparring-abc123-20s.mp4")
        self.assertEqual(r["arquivo"].parent, clip_folder / "assets")
        self.assertEqual(r["sidecar"].parent, clip_folder / "assets" / "_manifest")          # assets/ só com vídeos
        self.assertEqual(r["sheet"].parent, clip_folder / "assets" / "_manifest")
        self.assertEqual(sorted(p.name for p in r["arquivo"].parent.iterdir() if p.is_file()), [r["arquivo"].name])
        m = json.loads(r["sidecar"].read_text(encoding="utf-8"))
        self.assertEqual((m["schema"], m["defaults"]["licenca"], m["fonte"]["canal"]), ("video-meta/1", "terceiros", "Canal"))
        self.assertIsNone(m["visual"]["logos"])
        self.assertIsNone(m["defaults"]["ia_gerado"])
        self.assertEqual(m["visual"]["lido_por"], "")
        self.assertEqual(len(m["tecnico"]["sha1"]), 40)
        with self.assertRaises(SystemExit):                                      # mesmo asset de novo: não sobrescreve
            asset.download_asset(c, "C02", "https://y/abc123", 20, 4, dl=dl, runner=fake_runner(calls))


class Episodio(unittest.TestCase):
    def test_nome_so_arquivo_e_vai_para_bruto(self):
        for ruim in ("../x.mp4", "a/b.mp4", "C:\\x.mp4"):
            with self.assertRaises(SystemExit):
                episode.validar_arquivo(ruim)
        c = FakeCampaign(Path(tempfile.mkdtemp()))
        r = episode.download_episode(c, "u", "live2.mp4", dl=ytdlp.YtDlp(fake_runner([])))
        self.assertEqual(r["arquivo"], c.bruto / "live2.mp4")


if __name__ == "__main__":
    unittest.main()
