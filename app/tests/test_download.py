import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock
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
        self.transcricao = root / "transcricao"
        self.cortes.mkdir(); self.bruto.mkdir(); self.documentos.mkdir(); self.transcricao.mkdir()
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

    def test_js_runtime_node_quando_node_existe(self):
        # Sem JS runtime o yt-dlp atual fica só com storyboard (formatos somem);
        # com node no PATH ele resolve os challenges do player.
        with mock.patch.object(ytdlp.shutil, "which", return_value=r"C:\node\node.exe"):
            cmd = ytdlp.build_command(ytdlp.Request("u"), "o")
        self.assertEqual(cmd[cmd.index("--js-runtimes") + 1], "node")

    def test_sem_node_sem_js_runtime(self):
        with mock.patch.object(ytdlp.shutil, "which", return_value=None):
            cmd = ytdlp.build_command(ytdlp.Request("u"), "o")
        self.assertNotIn("--js-runtimes", cmd)


class Folha(unittest.TestCase):
    def test_grade_sem_faixa_preta(self):
        # P4 (elicitação 8): alvo ~12 quadros, grade <=4x3; <=4s a 1fps, acima fps=12/duração
        self.assertEqual(asset.sheet_grid(2.0), (2, 1, 2, 1.0))
        self.assertEqual(asset.sheet_grid(4.0), (4, 1, 4, 1.0))
        cols, rows, n, fps = asset.sheet_grid(8.4)
        self.assertEqual((cols, rows, n), (4, 3, 12))
        self.assertAlmostEqual(fps, 12 / 8.4)
        cols, rows, n, fps = asset.sheet_grid(99)
        self.assertEqual((cols, rows, n), (4, 3, 12))
        self.assertAlmostEqual(fps, 12 / 99)
        self.assertEqual(asset.sheet_grid(None), (4, 3, 12, 1.0))
        self.assertEqual(asset.sheet_grid(0.2), (1, 1, 1, 1.0))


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

    def test_env_do_yt_dlp_sem_proxy(self):
        # Proxy do ambiente faz o player API do YouTube responder 403 e só
        # sobrar storyboard ("Requested format is not available").
        d = Path(tempfile.mkdtemp())
        seen = {}
        base = fake_runner([])

        def run(cmd, **kw):
            seen.update(kw)
            return base(cmd, **kw)

        with mock.patch.dict(os.environ, {"HTTP_PROXY": "http://127.0.0.1:1",
                                          "HTTPS_PROXY": "http://127.0.0.1:1"}):
            ytdlp.YtDlp(run).fetch(ytdlp.Request("u"), d, "alvo")
        env = seen.get("env") or {}
        self.assertNotIn("HTTP_PROXY", env)
        self.assertNotIn("HTTPS_PROXY", env)
        self.assertIn("PATH", env)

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
        
        # Baixar asset (--no-describe explícito: este teste cobre estrutura, não visão)
        r = asset.download_asset(c, "1 Teste", "https://y/abc123", 20, 4, "Cejudo treinando", dl=dl, runner=fake_runner(calls), describe=False)
        
        # Verificar estrutura por episódio
        self.assertEqual(r["arquivo"].name, "cejudo-sparring-abc123-20s.mp4")
        # Usar Path para comparação independente de separador de SO
        self.assertTrue(r["arquivo"].relative_to(c.root).parts[0] == "assets")
        self.assertTrue(r["arquivo"].relative_to(c.root).parts[1] == "ep1")
        self.assertTrue(r["arquivo"].relative_to(c.root).parts[2] == "broll")
        self.assertTrue(r["manifest"].relative_to(c.root).parts[0] == "assets")
        self.assertTrue(r["manifest"].relative_to(c.root).parts[1] == "ep1")
        self.assertTrue(r["manifest"].relative_to(c.root).parts[2] == "_manifest")
        self.assertTrue(r["sheet"].relative_to(c.root).parts[0] == "assets")
        self.assertTrue(r["sheet"].relative_to(c.root).parts[1] == "ep1")
        self.assertTrue(r["sheet"].relative_to(c.root).parts[2] == "_manifest")
        
        # Verificar metadados no item do manifesto (video-meta/2, chaves em inglês; sem sidecar)
        manifesto = json.loads((r["manifest"]).read_text(encoding="utf-8"))
        item = manifesto["items"][r["sha1"]]
        self.assertEqual((manifesto["schema"], item["defaults"]["license"], item["source"]["channel"]), ("episode-assets/2", "third-party", "Canal"))
        self.assertNotIn("logos", item["visual"])
        self.assertEqual(item["defaults"]["ai_generated"], False)
        self.assertEqual(item["visual"]["read_by"], "")
        self.assertEqual(item["describe_status"], "pending")
        self.assertEqual(len(item["technical"]["sha1"]), 40)

        # Verificar manifesto do episódio (episode-assets/2, chaves em inglês)
        manifest_dir = r["manifest"].parent
        manifesto_path = manifest_dir / "manifesto.json"
        self.assertTrue(manifesto_path.exists())
        manifesto = json.loads(manifesto_path.read_text(encoding="utf-8"))
        self.assertEqual(manifesto["episode"], "ep1")
        self.assertIn(r["sha1"], manifesto["items"])
        item = manifesto["items"][r["sha1"]]
        self.assertEqual(item["file"], r["arquivo"].name)
        self.assertEqual(item["used_in"], ["001 Teste"])  # clip_ref registrado
        
        # Mesmo asset de novo: não sobrescreve
        with self.assertRaises(SystemExit):
            asset.download_asset(c, "1 Teste", "https://y/abc123", 20, 4, dl=dl, runner=fake_runner(calls), describe=False)

    def test_episode_vem_de_clip_yaml_quando_nao_ha_clip_json(self):
        """jake-paul vive de clip.yaml: sem nenhum clip.json, o episódio vem do yaml (fim do stub)."""
        c = FakeCampaign(Path(tempfile.mkdtemp()))
        clip_folder = clip_dir(c, "1 Teste")
        meta_dir = clip_folder / settings().naming.clipes["metadados"] / "a"
        meta_dir.mkdir(parents=True)
        (meta_dir / "clip.yaml").write_text(
            "schema: clip/1\nid: C001\nepisode: ep002\nrecipe: podcasts/simple-plus\n", encoding="utf-8")
        self.assertEqual(
            asset._episode_do_clip(clip_folder, clip_folder / settings().naming.clipes["metadados"]), "ep002")
        r = asset.download_asset(c, "1 Teste", "https://y/abc123", 20, 4, "nota",
                                 dl=ytdlp.YtDlp(fake_runner([])), runner=fake_runner([]), describe=False)
        self.assertEqual(r["episode"], "ep002")
        self.assertTrue(r["manifest"].exists())

    def test_retry_pendente_redescreve_folha_preservada_sem_baixar_de_novo(self):
        """P6/BEC0: item pendente existente + retry = redescreve a folha preservada (sem yt-dlp
        novo e sem morrer no 'já existe'); descrito/válido continua reuso sem rede (testes acima)."""
        c = campanha_com_clip(Path(tempfile.mkdtemp()))
        calls = []
        run = fake_runner_com_folha(calls)
        dl = ytdlp.YtDlp(run)
        with self.assertRaises(SystemExit):    # 1ª: visão falha -> pendente preservado
            asset.download_asset(c, "1 Teste", "https://y/abc123", 20, 2, "nota", dl=dl, runner=run,
                                 describer=lambda f: (None, "HTTP 503 content safety screening unavailable"))
        yt_dlpantes = sum(1 for cmd in calls if cmd[0] == "yt-dlp")
        folhas_chamadas = []

        def bom(folha):
            folhas_chamadas.append(folha)
            return dict(VISUAL, read_by="fake-vision 2026-12-12"), None

        r = asset.download_asset(c, "1 Teste", "https://y/abc123", 20, 2, "nota", dl=dl, runner=run,
                                 describer=bom)
        self.assertTrue(r["descrito"])
        self.assertTrue(r["reutilizado"])
        self.assertEqual(len(folhas_chamadas), 1)                       # redescreveu a folha
        self.assertEqual(sum(1 for cmd in calls if cmd[0] == "yt-dlp"), yt_dlpantes)  # sem baixar de novo
        man = json.loads(r["manifest"].read_text(encoding="utf-8"))
        item = man["items"][r["sha1"]]
        self.assertEqual(item["describe_status"], "described")
        self.assertEqual(item["describe_error"], "")
        self.assertEqual(item["visual"]["description"], VISUAL["description"])


class Episodio(unittest.TestCase):
    def test_nome_so_arquivo_e_vai_para_bruto(self):
        ruins = ["../x.mp4", "a/b.mp4"]
        if sys.platform == "win32":
            # Letra de unidade só é inválida no Windows; no POSIX "C:\x.mp4"
            # é um nome de arquivo comum e não deve ser rejeitado.
            ruins.append("C:\\x.mp4")
        for ruim in ruins:
            with self.assertRaises(SystemExit):
                episode.validar_arquivo(ruim)
        c = FakeCampaign(Path(tempfile.mkdtemp()))
        r = episode.download_episode(c, "u", "live2.mp4", dl=ytdlp.YtDlp(fake_runner([])))
        self.assertEqual(r["arquivo"], c.bruto / "live2.mp4")

    def test_episodio_persiste_yt_meta_com_capitulos(self):
        c = FakeCampaign(Path(tempfile.mkdtemp()))
        info = {"title": "Cejudo Sparring!", "id": "abc123", "channel": "Canal", "duration": 2132,
                "chapters": [{"title": "Intro", "start_time": 0, "end_time": 121, "extra": "x"},
                             {"title": "Retirement", "start_time": 385, "end_time": 423}]}
        r = episode.download_episode(c, "u", "live2.mp4", dl=ytdlp.YtDlp(fake_runner([], info=info)))
        self.assertEqual(r["capitulos"], 2)
        self.assertEqual(r["meta"], c.transcricao / "yt_meta.json")
        self.assertIsNone(r["meta_erro"])
        meta = json.loads((c.transcricao / "yt_meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["duration"], 2132)
        self.assertEqual(meta["chapters"][0], {"title": "Intro", "start_time": 0, "end_time": 121})
        self.assertEqual(meta["heatmap"], [])


FOLHA = b"\xff\xd8\xff" + b"\x33" * 64


def fake_runner_com_folha(calls, folha=FOLHA):
    """yt-dlp fake + ffmpeg fake que grava a folha de quadros com bytes fixos (mesmo sha1 entre downloads)."""
    def run(cmd, **kw):
        calls.append(cmd)
        if cmd[0] == "yt-dlp":
            out = Path(cmd[cmd.index("-o") + 1])
            d = out.parent
            (d / "dl.mp4").write_bytes(b"video")
            (d / "dl.info.json").write_text(json.dumps({"title": "Cejudo Sparring!", "id": "abc123", "channel": "Canal",
                                                         "webpage_url": "https://y/abc123", "extractor_key": "Youtube"}), encoding="utf-8")
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        if cmd[0] == "ffmpeg":
            Path(str(cmd[-1])).write_bytes(folha)
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return SimpleNamespace(returncode=1, stdout="", stderr="sem comando no teste")
    return run


def add_clip(c, ref: str, episode: str):
    """Cria o clipe `ref` na campanha fake com clip.json apontando para `episode`."""
    clip_folder = clip_dir(c, ref)
    metadados = settings().naming.clipes["metadados"]
    meta_dir = clip_folder / metadados
    meta_dir.mkdir(parents=True)
    (meta_dir / "clip.json").write_text(json.dumps({
        "schema": "clip/1", "id": "C01", "episode": episode, "recipe": "simple", "segments": [[0, 10]],
    }), encoding="utf-8")
    return clip_folder


def campanha_com_clip(root: Path, ref="1 Teste", episode="ep1"):
    """Campanha fake com um clipe pronto para download-asset."""
    c = FakeCampaign(root)
    add_clip(c, ref, episode)
    return c


VISUAL = {
    "description": "Fighter holding the belts inside the ring",
    "how_to_use": "Victory b-roll for a championship moment",
    "do_not_use": "",
    "pairs_with": ["crowd"],
    "hook_lines": ["NEW CHAMPION"],
    "objects": ["belts", "gloves"],
    "tags": ["victory", "belts", "champion", "ring"],
    "scene": "ring",
    "framing": "half-body",
    "people": ["The Fighter"],
    "people_count": 1,
    "focus": {"x": 0.5, "y": 0.4},
    "text_in_image": [],
    "energy": "high",
    "tone": ["intense"],
    "color": "color",
    "sensitive": "",
    "read_by": "",
}


def fake_describer(chamadas, bloco=None, err=None, exc=None):
    """Describer fake no protocolo `folha -> (bloco visual v2, erro)`; registra as folhas chamadas."""
    def d(folha):
        chamadas.append(folha)
        if exc is not None:
            raise exc
        return (dict(VISUAL, read_by="fake-vision 2026-12-12") if bloco is None else bloco), err
    return d


class DescribeVisao(unittest.TestCase):
    """download-asset descreve a folha de quadros por visão e grava `visual` no item do manifesto
    (episode-assets/2). Visão OBRIGATÓRIA por padrão (2026-12-20): sem --no-describe, falha = erro
    SystemExit com retry via assets-describe-episode; --no-describe aceita pendente explícito."""

    def test_describe_ligado_grava_visual_e_preserva_blocos(self):
        c = campanha_com_clip(Path(tempfile.mkdtemp()))
        chamadas = []
        r = asset.download_asset(c, "1 Teste", "https://y/abc123", 20, 4, "nota do usuario",
                                 dl=ytdlp.YtDlp(fake_runner([])), runner=fake_runner_com_folha([]),
                                 describer=fake_describer(chamadas))
        self.assertEqual(chamadas, [r["sheet"]])
        self.assertTrue(r["descrito"])
        self.assertEqual(r["aviso"], "")
        manifesto = json.loads(r["manifest"].read_text(encoding="utf-8"))
        item = manifesto["items"][r["sha1"]]
        self.assertEqual(item["schema"] if "schema" in item else manifesto["schema"], "episode-assets/2")
        v = item["visual"]
        self.assertEqual(v["description"], "Fighter holding the belts inside the ring")
        self.assertIn("victory", v["tags"])
        self.assertEqual(v["scene"], "ring")
        self.assertEqual(v["read_by"], "fake-vision 2026-12-12")
        self.assertEqual(item["describe_status"], "described")
        # merge preserva source/clip/technical/defaults/credit; ai_generated agora é False (download = footage real)
        self.assertEqual(item["source"]["channel"], "Canal")
        self.assertEqual(item["source"]["page"], "https://y/abc123")
        self.assertEqual(item["clip"]["requested"], {"start_s": 20, "dur_s": 4})
        self.assertEqual(item["technical"]["sha1"], r["sha1"])
        self.assertEqual(item["defaults"], {"license": "third-party", "ai_generated": False})
        self.assertIn("Cejudo Sparring", item["credit"])

    def test_falha_da_visao_sem_no_describe_e_erro_pendente_explicito(self):
        """Obrigatório: falha de visão (exceção OU erro do describer) sem --no-describe NÃO
        retorna sucesso — SystemExit acionável, arquivo+folha preservados, item pendente
        explícito (describe_status=pending, visual sem read_by/tags, nota NÃO é description)."""
        c = campanha_com_clip(Path(tempfile.mkdtemp()))
        chamadas = []
        casos = [
            (20, fake_describer(chamadas, exc=RuntimeError("rede caiu com nvapi-" + "k" * 40)), "rede caiu"),
            (40, fake_describer(chamadas, err="resposta sem JSON válido"), "sem JSON"),
            (60, fake_describer(chamadas, bloco={"description": "x"}), "visual inválido"),
        ]
        for start, desc, trecho in casos:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), self.assertRaises(SystemExit) as cm:
                asset.download_asset(c, "1 Teste", "https://y/abc123", start, 4, "nota digitada",
                                     dl=ytdlp.YtDlp(fake_runner([])), runner=fake_runner_com_folha([]),
                                     describer=desc)
            msg = str(cm.exception)
            self.assertIn("SEM descrição por visão", msg)
            self.assertIn("assets-describe-episode", msg)          # caminho de retry rastreável
            self.assertIn("--no-describe", msg)
            self.assertIn(trecho, msg + buf.getvalue())
            if start == 20:
                self.assertNotIn("nvapi-" + "k" * 40, msg + buf.getvalue())  # mask() limpou a chave
                self.assertIn("***", msg + buf.getvalue())
            manifesto_path = c.root / "assets" / "ep1" / "_manifest" / "manifesto.json"
            manifesto = json.loads(manifesto_path.read_text(encoding="utf-8"))
            pend = [it for it in manifesto["items"].values()
                    if it.get("file") == f"cejudo-sparring-abc123-{start}s.mp4"]
            self.assertEqual(len(pend), 1, manifesto)
            item = pend[0]
            self.assertEqual(item["describe_status"], "pending")
            self.assertEqual(item["visual"]["read_by"], "")
            self.assertEqual(item["visual"]["tags"], [])
            self.assertEqual(item["visual"]["description"], "")    # nota NÃO virou descrição
            self.assertEqual(item["defaults"]["ai_generated"], False)
            self.assertTrue((c.root / "assets" / "ep1" / "broll" / item["file"]).exists())
            self.assertTrue((manifesto_path.parent / item["frames"]).exists())
        self.assertEqual(len(chamadas), 3)

    def test_describe_false_nao_chama_describer(self):
        """--no-describe (bypass explícito): o describer nem é chamado, o comando SUCede e o item
        fica pendente explícito (describe_status=pending, visual vazio/sem read_by)."""
        c = campanha_com_clip(Path(tempfile.mkdtemp()))
        chamadas = []
        r = asset.download_asset(c, "1 Teste", "https://y/abc123", 20, 4, "nota digitada",
                                 dl=ytdlp.YtDlp(fake_runner([])), runner=fake_runner_com_folha([]),
                                 describer=fake_describer(chamadas), describe=False)
        self.assertEqual(chamadas, [])
        self.assertTrue(r["sheet"].exists())
        self.assertFalse(r["descrito"])
        self.assertEqual(r["aviso"], "")
        manifesto = json.loads(r["manifest"].read_text(encoding="utf-8"))
        item = manifesto["items"][r["sha1"]]
        self.assertEqual(item["describe_status"], "pending")
        self.assertEqual(item["visual"]["read_by"], "")
        self.assertEqual(item["visual"]["description"], "")

    def test_parser_tem_flag_no_describe(self):
        import argparse
        from factories.download import cli as download_cli
        p = argparse.ArgumentParser()
        sub = p.add_subparsers(dest="cmd")
        download_cli.register(sub)
        base = ["download-asset", "--campaign", "x", "--clip", "1", "--url", "u", "--start", "0", "--dur", "2"]
        self.assertFalse(p.parse_args(base).no_describe)     # padrão = describer ligado
        self.assertTrue(p.parse_args(base + ["--no-describe"]).no_describe)

    def test_sem_folha_sem_no_describe_e_erro_pendente(self):
        """Sheet falhou (ffmpeg returncode != 0): sem folha não há visão — erro obrigatório com
        item pendente explícito (nunca sucesso silencioso)."""
        c = campanha_com_clip(Path(tempfile.mkdtemp()))
        chamadas = []
        with self.assertRaises(SystemExit) as cm:
            asset.download_asset(c, "1 Teste", "https://y/abc123", 20, 4,
                                 dl=ytdlp.YtDlp(fake_runner([])), runner=fake_runner([]),   # ffmpeg falha
                                 describer=fake_describer(chamadas))
        self.assertIn("folha de quadros não gerada", str(cm.exception))
        self.assertEqual(chamadas, [])
        manifesto_path = c.root / "assets" / "ep1" / "_manifest" / "manifesto.json"
        manifesto = json.loads(manifesto_path.read_text(encoding="utf-8"))
        self.assertEqual(len(manifesto["items"]), 1)
        item = next(iter(manifesto["items"].values()))
        self.assertEqual(item["describe_status"], "pending")
        self.assertEqual(item["visual"]["read_by"], "")

    def test_cache_por_sha1_da_folha_gasta_uma_rede_so(self):
        """Cache real (LLMClient com transport fake): mesma folha (sha1 igual) no 2º download = 0 requisições novas."""
        from core import prompt_store
        from core.llm_budget import Budget
        from core.llm_client import LLMClient
        from factories.assets import describe as D
        root = Path(tempfile.mkdtemp())
        c = campanha_com_clip(root)
        add_clip(c, "2 Outro", "ep2")     # outro episódio: mesmo url/start -> mesmo nome de folha e mesmos bytes
        cache = root / "llm"
        modelo = D.DEFAULT_MODEL
        catalog = {modelo: {"id": modelo, "pricing": {"prompt": 0.0001, "completion": 0.0001},
                            "input_modalities": ["text", "image"], "output_modalities": ["text"], "supported_parameters": []}}
        chamadas = {"n": 0}

        def transport(method, url, headers, body, timeout):
            chamadas["n"] += 1
            doc = {"choices": [{"message": {"content": json.dumps(VISUAL)}, "finish_reason": "stop"}], "model": modelo,
                   "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30}}
            return 200, {}, json.dumps(doc).encode()

        client = LLMClient(cache, catalog, api_key="nvapi-" + "x" * 40, base_url="https://integrate.api.nvidia.com/v1",
                           transport=transport, budget=Budget(cache, session_limit=50, rpm=1000),
                           sleep=lambda s: None, only_free=False, provider="nvidia", max_retries=0)
        prompt = prompt_store.load(D.PROMPT_ID)
        rede = {"n": 0}

        def describer(folha):
            bloco, err, reqs = D.describe_image(client, folha, model=modelo, prompt=prompt, today="2026-12-12")
            rede["n"] += reqs
            return bloco, err

        runner = fake_runner_com_folha([])     # bytes fixos -> mesma folha (mesmo nome e sha1) nos dois downloads
        r1 = asset.download_asset(c, "1 Teste", "https://y/abc123", 20, 4, dl=ytdlp.YtDlp(fake_runner([])), runner=runner, describer=describer)
        r2 = asset.download_asset(c, "2 Outro", "https://y/abc123", 20, 4, dl=ytdlp.YtDlp(fake_runner([])), runner=runner, describer=describer)
        self.assertEqual(r1["sheet"].name, r2["sheet"].name)
        self.assertEqual(chamadas["n"], 1)     # 2ª folha idêntica (sha1 em params image_sha1) bate no cache L1: transport nem foi chamado
        self.assertEqual(rede["n"], 1)
        for r in (r1, r2):
            self.assertTrue(r["descrito"])
            manifesto = json.loads(r["manifest"].read_text(encoding="utf-8"))
            item = manifesto["items"][r["sha1"]]
            self.assertEqual(item["visual"]["scene"], "ring")
            self.assertEqual(item["visual"]["read_by"], f"{modelo} 2026-12-12")


class DownloadAlimentaProjecao(unittest.TestCase):
    """F3 (RF5/G3): download concluído atualiza a projeção do catálogo SOZINHO — o item aparece
    no índice do catálogo e em `build_index` na mesma execução, sem rebuild manual."""

    def test_download_aparece_na_projecao_e_no_reuso(self):
        from factories.edit import broll_reuse as RU
        from tests.test_assets_catalog import settings_root, write_settings

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            saida = root / "Cortes"
            camp_root = saida / "podcast" / "show" / "camp"
            settings_dir = root / "settings"
            write_settings(settings_dir, saida, biblioteca=(root / "biblioteca").as_posix())
            with settings_root(settings_dir):
                camp_root.mkdir(parents=True)
                c = campanha_com_clip(camp_root)
                r = asset.download_asset(c, "1 Teste", "https://y/abc123", 20, 4, "Cejudo treinando ring",
                                         dl=ytdlp.YtDlp(fake_runner([])), runner=fake_runner_com_folha([]),
                                         describer=fake_describer([]))
                # projeção atualizada pelo próprio download: index.json do catálogo tmp já tem o sha1
                index_path = root / "biblioteca" / "_catalogo" / "index.json"
                self.assertTrue(index_path.is_file(), "download não atualizou o catálogo")
                indice_cat = json.loads(index_path.read_text(encoding="utf-8"))
                self.assertIn(r["sha1"], indice_cat["items"])
                # e o reuso enxerga o item na mesma execução, sem rebuild manual
                idx = RU.build_index(camp_root)
                self.assertIn(r["arquivo"].name, [i["nome"] for i in idx])
                # nenhum arquivo de mídia foi movido: segue em assets/ep1/broll/
                self.assertTrue(r["arquivo"].is_file())

    def test_legado_dispara_refresh_da_projecao(self):
        """Fix I1: campanha sob roots.legado também atualiza a projeção (guarda por roots())."""
        from tests.test_assets_catalog import settings_root, write_settings
        import yaml

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            saida = root / "Cortes"
            legado = root / "legado"
            camp_root = legado / "podcast" / "show" / "camp"
            settings_dir = root / "settings"
            write_settings(settings_dir, saida, biblioteca=(root / "biblioteca").as_posix())
            p = settings_dir / "paths.yaml"
            d = yaml.safe_load(p.read_text(encoding="utf-8"))
            d["roots"]["legado"] = legado.as_posix()
            p.write_text(yaml.safe_dump(d), encoding="utf-8")
            with settings_root(settings_dir):
                camp_root.mkdir(parents=True)
                c = campanha_com_clip(camp_root)
                r = asset.download_asset(c, "1 Teste", "https://y/abc123", 20, 4, "nota",
                                         dl=ytdlp.YtDlp(fake_runner([])), runner=fake_runner_com_folha([]),
                                         describer=fake_describer([]))
                self.assertTrue(r["catalogo_atualizado"])
                self.assertTrue((root / "biblioteca" / "_catalogo" / "index.json").is_file())

    def test_fora_das_raizes_avisa_nomeado(self):
        """Fix I2: fora de roots() o download NÃO toca a biblioteca real, mas avisa nomeado (nunca silêncio)."""
        c = campanha_com_clip(Path(tempfile.mkdtemp()))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            r = asset.download_asset(c, "1 Teste", "https://y/abc123", 20, 4, "nota",
                                     dl=ytdlp.YtDlp(fake_runner([])), runner=fake_runner([]), describe=False)
        self.assertFalse(r["catalogo_atualizado"])
        self.assertIn("projeção do catálogo", buf.getvalue())


if __name__ == "__main__":
    unittest.main()