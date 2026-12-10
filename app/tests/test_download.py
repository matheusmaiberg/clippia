import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.download import asset, episode, ytdlp  # noqa: E402
from core.cliplayout import clip_dir, parse_clip_ref
from core.settings import load as settings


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
        self.documentos = root / "documentos"
        self.cortes.mkdir(); self.bruto.mkdir(); self.documentos.mkdir()
        # fontes.yaml com um episódio
        (self.documentos / "fontes.yaml").write_text("fontes:\n  ep1:\n    arquivo: raw.mp4\n    offset_s: 0\n    tipo: download\n")
        # assets folder at campaign root (para download-asset por episódio)
        (root / "assets").mkdir(parents=True, exist_ok=True)


class Comando(unittest.TestCase):
    def test_secao_exata_e_so_video(self):
        cmd = ytdlp.build_command(ytdlp.Request("u", video_only=True, section=(20, 22)), "o")
        self.assertIn("*20-22", cmd)
        self.assertIn("--force-keyframes-at-cuts", cmd)
        self.assertNotIn("--merge-output-format", cmd)
        self.assertNotIn("+ba", " ".join(cmd))
        self.assertEqual(cmd[cmd.index("-S") + 1], "res:1080")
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
        self.assertEqual([p.name for p in d.iterdir()], ["alvo.mp4"])
        with self.assertRaises(SystemExit):
            ytdlp.YtDlp(fake_runner(calls)).fetch(ytdlp.Request("u"), d, "alvo")
        self.assertEqual([p.name for p in d.iterdir()], ["alvo.mp4"])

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
        self.assertEqual(asset.validar_clip("c01"), "c01")
        self.assertEqual(asset.validar_clip("1"), "1")
        self.assertEqual(asset.validar_clip("001"), "001")

    def test_download_asset_clip_inexistente_nao_cria_pasta(self):
        """B6: --clip que não existe = SystemExit claro, sem criar pasta vazia em cortes/."""
        c = FakeCampaign(Path(tempfile.mkdtemp()))
        antes = sorted(p.name for p in c.cortes.iterdir())
        for ref in ("7", "007 Fantasma"):
            with self.assertRaises(SystemExit) as cm:
                asset.download_asset(c, ref, "https://y/abc123", 20, 4, "x", dl=ytdlp.YtDlp(fake_runner([])), runner=fake_runner([]))
            self.assertIn("não existe", str(cm.exception))
        self.assertEqual(sorted(p.name for p in c.cortes.iterdir()), antes)

    def test_download_asset_per_episode_structure(self):
        """download-asset grava em assets/<ep>/broll/ + _manifest/ + atualiza manifesto do episódio."""
        c = FakeCampaign(Path(tempfile.mkdtemp()))
        calls = []
        dl = ytdlp.YtDlp(fake_runner(calls))
        
        # Criar clipe no layout novo com episode="ep1"
        clip_folder = clip_dir(c, "1 Teste")
        metadados = settings().naming.clipes["metadados"]
        meta_dir = clip_folder / metadados
        meta_dir.mkdir(parents=True)
        # clip.json com episode
        clip_json = meta_dir / "clip.json"
        clip_json.write_text(json.dumps({
            "schema": "clip/1",
            "id": "C01",
            "episode": "ep1",
            "recipe": "simple",
            "segments": [[0, 10]]
        }))
        
        # Baixar asset
        r = asset.download_asset(c, "1 Teste", "https://y/abc123", 20, 4, "Cejudo treinando", dl=dl, runner=fake_runner(calls))
        
        # Verificar estrutura por episódio
        self.assertEqual(r["arquivo"].name, "cejudo-sparring-abc123-20s.mp4")
        # Usar Path para comparação independente de separador de SO
        self.assertTrue(r["arquivo"].relative_to(c.root).parts[0] == "assets")
        self.assertTrue(r["arquivo"].relative_to(c.root).parts[1] == "ep1")
        self.assertTrue(r["arquivo"].relative_to(c.root).parts[2] == "broll")
        self.assertTrue(r["sidecar"].relative_to(c.root).parts[0] == "assets")
        self.assertTrue(r["sidecar"].relative_to(c.root).parts[1] == "ep1")
        self.assertTrue(r["sidecar"].relative_to(c.root).parts[2] == "_manifest")
        self.assertTrue(r["sheet"].relative_to(c.root).parts[0] == "assets")
        self.assertTrue(r["sheet"].relative_to(c.root).parts[1] == "ep1")
        self.assertTrue(r["sheet"].relative_to(c.root).parts[2] == "_manifest")
        
        # Verificar sidecar
        m = json.loads(r["sidecar"].read_text(encoding="utf-8"))
        self.assertEqual((m["schema"], m["defaults"]["licenca"], m["fonte"]["canal"]), ("video-meta/1", "terceiros", "Canal"))
        self.assertIsNone(m["visual"]["logos"])
        self.assertIsNone(m["defaults"]["ia_gerado"])
        self.assertEqual(m["visual"]["lido_por"], "")
        self.assertEqual(len(m["tecnico"]["sha1"]), 40)
        
        # Verificar manifesto do episódio
        manifest_dir = r["sidecar"].parent
        manifesto_path = manifest_dir / "manifesto.json"
        self.assertTrue(manifesto_path.exists())
        manifesto = json.loads(manifesto_path.read_text(encoding="utf-8"))
        self.assertEqual(manifesto["episode"], "ep1")
        self.assertIn(r["sha1"], manifesto["itens"])
        item = manifesto["itens"][r["sha1"]]
        self.assertEqual(item["arquivo"], r["arquivo"].name)
        self.assertEqual(item["usado_em"], ["001 Teste"])  # clip_ref registrado
        
        # Mesmo asset de novo: não sobrescreve
        with self.assertRaises(SystemExit):
            asset.download_asset(c, "1 Teste", "https://y/abc123", 20, 4, dl=dl, runner=fake_runner(calls))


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