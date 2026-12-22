"""T3 do PRD biblioteca-assets-editor-manual (RF5-RF8): assets-find --video (sobre a projeção,
caminho absoluto/--json), assets-stage (cópia p/ projeto do editor + folha + sidecar),
assets-adopt (registro explícito por sha1 fora de assets/) e pendente nomeado no check.

Arquivo novo (justificativa): cobre a superfície CLI do editor manual, fora do escopo de
test_assets_catalog.py (build/check/export) e de test_assets_find_domain.py (find de imagem);
tudo em tmp, nenhum build/stage/adopt real.
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import settings  # noqa: E402
from core.atomicio import read_json, write_json  # noqa: E402
from core.hashing import sha1_file  # noqa: E402
from factories.assets import catalog, cli as assets_cli  # noqa: E402

PASTAS = {"bruto": "bruto", "cortes": "cortes", "transcricao": "transcricao", "documentos": "documentos", "assets": "assets"}
INTERNAS = {"runs": "runs", "avaliacao": "avaliacao", "cameras": "cameras", "identidade": "identidade", "cache": "cache"}


def write_settings(root: Path, saida: Path, biblioteca: str = "", aliases: dict | None = None, domains: dict | None = None) -> None:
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
        "schema": "clippia/campaigns/1", "aliases": aliases or {}, **({"domains": domains} if domains else {}),
    }), encoding="utf-8")


@contextlib.contextmanager
def settings_root(pasta: Path):
    antigo = settings.SETTINGS_ROOT
    settings.SETTINGS_ROOT = Path(pasta)
    settings.reload()
    try:
        yield
    finally:
        settings.SETTINGS_ROOT = antigo
        settings.reload()


class Fx:
    """2 campanhas em tmp: jake-paul (vídeo KO rico, com folha, + treino) e luta (outro "nocaute")."""

    def __init__(self, tmp: Path):
        self.tmp = tmp
        self.lib = tmp / "content-assets"
        self.lib.mkdir(parents=True, exist_ok=True)
        self.saida = tmp / "Cortes"
        self.biblioteca = tmp / "biblioteca"
        self.catalogo = self.biblioteca / "_catalogo"
        self.sources = {"assets_root": self.lib, "saida": self.saida, "catalogo": self.catalogo}
        self.st = tmp / "settings"

        self.jake = self.saida / "podcast" / "double-coverage" / "jake-paul"
        self.luta = self.saida / "podcast" / "show" / "luta"

        ko, ko_sha, ko_item = self._video(self.jake, "ep001", "broll-ko.mp4", b"video-ko-jake", {
            "duration_s": 4.0, "width": 1080, "height": 1920,
            "title": "Sanchez KO no ringue", "video_id": "ko123456789",
            "source": {"site": "YouTube", "page": "https://www.youtube.com/watch?v=ko123456789"},
            "clip": {"requested": {"start_s": 1.0, "dur_s": 2.0}}, "credit": "Canal KO",
            "frames": "broll-ko.mp4.frames.jpg",
            "defaults": {"license": "free", "ai_generated": False},
            "visual": {"description": "Boxeador nocaute no ringue em câmera lenta",
                       "tags": ["nocaute", "ringue"], "domains": ["combat-sports"]},
        })
        self.ko, self.ko_sha = ko, ko_sha
        (self.jake / "assets" / "ep001" / "_manifest" / "broll-ko.mp4.frames.jpg").write_bytes(b"folha-ko")
        tr, tr_sha, tr_item = self._video(self.jake, "ep001", "treino.mp4", b"video-treino", {
            "duration_s": 2.0, "width": 1920, "height": 1080,
            "visual": {"description": "treino de sombra antes da luta", "tags": ["treino"]}})
        self._ep(self.jake, "ep001", {ko_sha: ko_item, tr_sha: tr_item})

        lu, lu_sha, lu_item = self._video(self.luta, "ep002", "vale-tudo.mp4", b"video-luta-ko", {
            "duration_s": 3.0, "width": 1920, "height": 1080,
            "visual": {"description": "nocaute na luta de vale tudo", "tags": ["vale-tudo"]}})
        self.lu_sha = lu_sha
        self._ep(self.luta, "ep002", {lu_sha: lu_item})

        write_settings(self.st, self.saida, biblioteca=self.biblioteca.as_posix(),
                       aliases={"jake-paul": "podcast/double-coverage/jake-paul", "luta": "podcast/show/luta"},
                       domains={"jake-paul": "combat-sports"})

    def _video(self, camp: Path, ep_nome: str, fname: str, dados: bytes, extra: dict):
        ep = camp / "assets" / ep_nome
        (ep / "broll").mkdir(parents=True, exist_ok=True)
        (ep / "_manifest").mkdir(parents=True, exist_ok=True)
        arq = ep / "broll" / fname
        arq.write_bytes(dados)
        sha = sha1_file(arq)
        item = {"file": fname, "sha1": sha, "used_in": [], **extra}
        return arq, sha, item

    def _ep(self, camp: Path, ep_nome: str, itens: dict) -> None:
        write_json(camp / "assets" / ep_nome / "_manifest" / "manifesto.json",
                   {"schema": "episode-assets/2", "episode": ep_nome, "items": itens})


@contextlib.contextmanager
def raiz_tmp(fx: Fx):
    old_cli, old_cat = assets_cli.ASSETS_ROOT, catalog.ASSETS_ROOT
    assets_cli.ASSETS_ROOT = fx.lib
    catalog.ASSETS_ROOT = fx.lib
    try:
        with settings_root(fx.st):
            yield
    finally:
        assets_cli.ASSETS_ROOT, catalog.ASSETS_ROOT = old_cli, old_cat


def _rodar(argv: list[str]) -> str:
    from cli import main as climain
    a = climain.build_parser().parse_args(argv)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        a.fn(a)
    return buf.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fx = Fx(Path(self._tmp.name))
        self._stack = ExitStack()
        self.addCleanup(self._stack.close)
        self._stack.enter_context(raiz_tmp(self.fx))
        catalog.build(self.fx.sources)


class VideoFindTests(Base):
    def test_busca_pt_acha_certo_primeiro_com_caminho_absoluto(self):
        out = _rodar(["assets-find", "nocaute", "--video"])
        linhas = [l for l in out.splitlines() if "broll-ko.mp4" in l or "vale-tudo.mp4" in l]
        self.assertTrue(linhas, out)
        self.assertIn("broll-ko.mp4", linhas[0])
        # o find imprime o path_abs guardado na projeção (raiz do tempdir sem resolve:
        # no runner Windows ele vem como RUNNER~1, diferente do resolve() longo)
        self.assertIn(self.fx.ko.as_posix(), out.replace("\\", "/"))
        self.assertTrue(Path(self.fx.ko.resolve().as_posix()).is_file())

    def test_json_parseia_chaves_e_caminho_existe(self):
        out = _rodar(["assets-find", "nocaute", "--video", "--json"])
        itens = json.loads(out)
        self.assertIsInstance(itens, list)
        self.assertTrue(itens)
        self.assertEqual(itens[0]["name"], "broll-ko.mp4")
        for k in ("sha1", "name", "path_abs", "duration_s", "orientation", "tags", "license", "ai_generated"):
            self.assertIn(k, itens[0])
        self.assertTrue(Path(itens[0]["path_abs"]).is_file())
        self.assertEqual(itens[0]["orientation"], "vertical")

    def test_campaign_filtra_por_segmento_do_path(self):
        out = _rodar(["assets-find", "nocaute", "--video", "--campaign", "jake-paul"])
        self.assertIn("broll-ko.mp4", out)
        self.assertNotIn("vale-tudo.mp4", out)

    def test_busca_pelo_nome_alias_da_copia_acha_o_item(self):
        # FIX2a (review final, N2): o corpus da busca inclui names/paths — termo que só
        # existe no nome da cópia alternativa (não-substring do canônico) acha o item,
        # tanto no find (projeção) quanto no stage (_item_busca_de).
        copia = self.fx.jake / "assets" / "ep001" / "broll" / "qzx-alias.mp4"
        copia.write_bytes(self.fx.ko.read_bytes())
        catalog.build(self.fx.sources)
        out = _rodar(["assets-find", "qzx", "--video"])
        self.assertIn("broll-ko.mp4", out)
        r = catalog.stage(self.fx.tmp / "projeto-alias", query="qzx", sources=self.fx.sources)
        self.assertEqual(r["sha1"], self.fx.ko_sha)

    def test_sem_video_nao_acha_video_e_sem_resultado_e_exit0(self):
        out = _rodar(["assets-find", "nocaute"])          # modo imagem intocado: vídeo não aparece
        self.assertNotIn("broll-ko.mp4", out)
        out2 = _rodar(["assets-find", "termo-que-nao-existe", "--video"])
        self.assertIn("0 resultado(s)", out2)
        self.assertEqual(json.loads(_rodar(["assets-find", "termo-que-nao-existe", "--video", "--json"])), [])


class StageTests(Base):
    def test_stage_sha_prefixo_copia_mp4_folha_e_sidecar_conferivel(self):
        dest = self.fx.tmp / "projeto"
        r = catalog.stage(dest, sha=self.fx.ko_sha[:8], sources=self.fx.sources)
        self.assertEqual(r["sha1"], self.fx.ko_sha)
        mp4 = dest / "broll-ko.mp4"
        self.assertTrue(mp4.is_file())
        self.assertEqual(sha1_file(mp4), self.fx.ko_sha)
        folha = dest / "broll-ko.mp4.frames.jpg"
        self.assertTrue(folha.is_file())
        self.assertEqual(folha.read_bytes(), b"folha-ko")
        sc = read_json(dest / "broll-ko.clippia.json")
        self.assertEqual(sc["sha1"], self.fx.ko_sha)
        self.assertEqual(sc["asset_id"], f"asset:{self.fx.ko_sha[:12]}")
        self.assertEqual(sc["arquivo"], "broll-ko.mp4")
        self.assertTrue(sc["origem_absoluto"].endswith("broll-ko.mp4"))
        self.assertEqual(sc["license"], "free")
        self.assertIs(sc["ai_generated"], False)
        self.assertEqual(sc["title"], "Sanchez KO no ringue")
        self.assertEqual(sc["manifesto"], "manifesto de episodio")
        # P6: visual mesclado do asset entra no .clippia.json do stage (aditivo)
        self.assertEqual(sc["visual"]["description"], "Boxeador nocaute no ringue em câmera lenta")
        self.assertEqual(sc["visual"]["tags"], ["nocaute", "ringue"])

    def test_stage_via_cli_imprime_caminhos_copiados(self):
        dest = self.fx.tmp / "projeto-cli"
        out = _rodar(["assets-stage", "--to", str(dest), "--sha", self.fx.ko_sha[:8]])
        self.assertIn("broll-ko.mp4", out)
        self.assertTrue((dest / "broll-ko.clippia.json").is_file())

    def test_stage_destino_ocupado_systemexit_e_nada_copiado(self):
        dest = self.fx.tmp / "projeto-ocupado"
        dest.mkdir(parents=True)
        (dest / "broll-ko.mp4").write_bytes(b"ocupado")
        with self.assertRaises(SystemExit):
            catalog.stage(dest, sha=self.fx.ko_sha[:8], sources=self.fx.sources)
        self.assertEqual((dest / "broll-ko.mp4").read_bytes(), b"ocupado")
        self.assertFalse((dest / "broll-ko.clippia.json").exists())
        self.assertFalse((dest / "broll-ko.mp4.frames.jpg").exists())

    def test_stage_sha_curto_ou_inexistente_systemexit(self):
        with self.assertRaises(SystemExit):
            catalog.stage(self.fx.tmp / "p1", sha=self.fx.ko_sha[:7], sources=self.fx.sources)
        with self.assertRaises(SystemExit):
            catalog.stage(self.fx.tmp / "p2", sha="00000000", sources=self.fx.sources)

    def test_stage_query_acha_melhor_e_topo_empatado_systemexit(self):
        dest = self.fx.tmp / "projeto-query"
        r = catalog.stage(dest, query="ringue", sources=self.fx.sources)
        self.assertEqual(r["sha1"], self.fx.ko_sha)
        # topo empatado: dois vídeos com a mesma descrição p/ o termo
        itens = {}
        for nome, dados in (("aaa-tie.mp4", b"tie-a"), ("bbb-tie.mp4", b"tie-b")):
            _p, sha, item = self.fx._video(self.fx.jake, "epTie", nome, dados, {
                "duration_s": 1.0, "visual": {"description": "coisa empate aqui", "tags": []}})
            itens[sha] = item
        self.fx._ep(self.fx.jake, "epTie", itens)
        with self.assertRaises(SystemExit) as cm:
            catalog.stage(self.fx.tmp / "projeto-tie", query="empate", sources=self.fx.sources)
        self.assertIn("--sha", str(cm.exception))


class AdoptTests(Base):
    def _externo(self) -> Path:
        fora = self.fx.tmp / "fora"
        fora.mkdir(parents=True, exist_ok=True)
        arq = fora / "abertura.mp4"
        arq.write_bytes(b"video-abertura")
        return arq

    def test_adopt_fora_de_assets_entra_no_build_como_sem_manifesto(self):
        arq = self._externo()
        sha = sha1_file(arq)
        r = catalog.adopt(arq, note="abertura do canal", sources=self.fx.sources)
        self.assertEqual(r["sha1"], sha)
        catalog.build(self.fx.sources)
        a = read_json(self.fx.catalogo / sha[:2] / f"{sha}.json")
        self.assertEqual(a["type"], "video")
        self.assertIn("sem manifesto", a["notes"])
        self.assertIn("abertura do canal", a["notes"])
        self.assertTrue(Path(a["path"]).is_file())
        self.assertIn("sem manifesto", (self.fx.catalogo / "index.md").read_text(encoding="utf-8"))
        # determinismo com adopt: dois builds byte-idênticos
        b1 = (self.fx.catalogo / "index.json").read_bytes()
        catalog.build(self.fx.sources)
        self.assertEqual((self.fx.catalogo / "index.json").read_bytes(), b1)

    def test_adopt_resgata_item_de_manifesto_sem_arquivo(self):
        # FIX1 (review final, ramo d): manifesto aponta p/ arquivo sumido, mas o mesmo sha1
        # é adotado (arquivo fora de assets/ existente) -> missing=False e visível no find.
        arq = self._externo()
        sha = sha1_file(arq)
        ep = self.fx.jake / "assets" / "epResgate"
        (ep / "broll").mkdir(parents=True, exist_ok=True)
        (ep / "_manifest").mkdir(parents=True, exist_ok=True)
        write_json(ep / "_manifest" / "manifesto.json", {
            "schema": "episode-assets/2", "episode": "epResgate",
            "items": {sha: {"file": "fantasma-adotavel.mp4", "sha1": sha, "duration_s": 1.0,
                             "used_in": []}}})   # fantasma-adotavel.mp4 NÃO é criado em disco
        catalog.adopt(arq, sources=self.fx.sources)
        catalog.build(self.fx.sources)
        a = read_json(self.fx.catalogo / sha[:2] / f"{sha}.json")
        self.assertFalse(a["missing"])
        proj = {it["sha1"]: it for it in catalog.projection(self.fx.sources)}
        self.assertIn(sha, proj)
        self.assertEqual(proj[sha]["caminho"].resolve(), arq.resolve())
        res = catalog.buscar_videos(list(proj.values()), "abertura")
        self.assertTrue(any(it["sha1"] == sha for _sc, it in res), res)

    def test_readopt_nao_duplica_e_mantem_adopted_at(self):
        arq = self._externo()
        catalog.adopt(arq, note="nota um", sources=self.fx.sources)
        reg = read_json(self.fx.biblioteca / "assets-adopted.json")
        self.assertEqual(reg["schema"], "assets-adopted/1")
        sha = sha1_file(arq)
        at1 = reg["items"][sha]["adopted_at"]
        catalog.adopt(arq, note="nota dois", sources=self.fx.sources)
        reg2 = read_json(self.fx.biblioteca / "assets-adopted.json")
        self.assertEqual(list(reg2["items"]), [sha])
        self.assertEqual(reg2["items"][sha]["adopted_at"], at1)
        self.assertEqual(reg2["items"][sha]["note"], "nota dois")

    def test_adopt_inexistente_ou_ext_invalida_systemexit(self):
        with self.assertRaises(SystemExit):
            catalog.adopt(self.fx.tmp / "nao-existe.mp4", sources=self.fx.sources)
        txt = self.fx.tmp / "fora" / "nota.txt"
        txt.parent.mkdir(parents=True, exist_ok=True)
        txt.write_bytes(b"texto")
        with self.assertRaises(SystemExit):
            catalog.adopt(txt, sources=self.fx.sources)

    def test_adopt_imagem_fora_de_assets_entra_como_image(self):
        fora = self.fx.tmp / "fora"
        fora.mkdir(parents=True, exist_ok=True)
        img = fora / "foto.png"
        img.write_bytes(b"\x89PNG-fake")
        sha = sha1_file(img)
        catalog.adopt(img, sources=self.fx.sources)
        catalog.build(self.fx.sources)
        a = read_json(self.fx.catalogo / sha[:2] / f"{sha}.json")
        self.assertEqual(a["type"], "image")
        self.assertIn("sem manifesto", a["notes"])

    def test_adopt_via_cli_refresca_catalogo(self):
        arq = self._externo()
        sha = sha1_file(arq)
        out = _rodar(["assets-adopt", str(arq), "--note", "abertura via cli"])
        self.assertIn(sha[:12], out)
        self.assertTrue((self.fx.catalogo / sha[:2] / f"{sha}.json").is_file())


class PendenteCheckTests(Base):
    def test_check_orfao_e_pendente_sem_erro(self):
        orfao = self.fx.jake / "assets" / "ep001" / "broll" / "orfa.mp4"
        orfao.write_bytes(b"video-orfa-check")
        sha = sha1_file(orfao)
        catalog.build(self.fx.sources)
        problemas = catalog.check(self.fx.sources)
        pend = [p for p in problemas if p.startswith("PENDENTE sem manifesto")]
        self.assertEqual(len(pend), 1, problemas)
        self.assertFalse(any(p.startswith("ERRO") and sha[:12] in p for p in problemas), problemas)

    def test_check_sem_pendencias_inalterado(self):
        self.assertEqual(catalog.check(self.fx.sources), [])

    def test_check_arquivo_inexistente_continua_erro(self):
        f = self.fx.catalogo / self.fx.ko_sha[:2] / f"{self.fx.ko_sha}.json"
        a = read_json(f)
        a["path"] = "inexistente/broll-ko.mp4"
        a["paths"] = ["inexistente/broll-ko.mp4"]   # FIX1: com paths[] válido, a cópia resgataria
        a["missing"] = False
        write_json(f, a)
        problemas = catalog.check(self.fx.sources)
        self.assertTrue(any(p.startswith("ERRO órfão") for p in problemas), problemas)

    def test_check_cli_lista_pendente_sem_derrubar_exit(self):
        orfao = self.fx.jake / "assets" / "ep001" / "broll" / "orfa.mp4"
        orfao.write_bytes(b"video-orfa-cli")
        catalog.build(self.fx.sources)
        out = _rodar(["assets-catalog", "check"])       # sem SystemExit
        self.assertIn("PENDENTE sem manifesto", out)
        self.assertIn("0 erro(s)", out)


if __name__ == "__main__":
    unittest.main()
