"""F1 do PRD asset-library-catalog: raiz nova (BIBLIOTECA_ROOT), catálogo por sha1 (build/check/export),
porta api.py só-imports e registro do comando assets-catalog."""
from __future__ import annotations

import ast
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

APP = Path(__file__).resolve().parents[1]

from core import settings  # noqa: E402
from core.atomicio import read_json, write_json  # noqa: E402
from core.hashing import sha1_file  # noqa: E402
from core.paths import ASSETS_ROOT  # noqa: E402
from factories.assets import api, catalog, manifest, meta  # noqa: E402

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


@contextmanager
def settings_root(pasta: Path):
    """Troca SETTINGS_ROOT e recarrega; restaura SEMPRE no finally (mesmo padrão de test_core.py)."""
    antigo = settings.SETTINGS_ROOT
    settings.SETTINGS_ROOT = Path(pasta)
    settings.reload()
    try:
        yield
    finally:
        settings.SETTINGS_ROOT = antigo
        settings.reload()


def _visual(domains=None) -> dict:
    """Bloco visual image-meta/2 válido (meta.validate_visual == []) — domains opcional."""
    v = {"description": "boxer celebrating", "how_to_use": "", "do_not_use": "", "pairs_with": [],
         "hook_lines": [], "objects": ["belt"], "tags": ["boxing", "knockout"], "scene": "ring",
         "framing": "close-up", "people": ["Mike Tyson"], "people_count": 1, "focus": {"x": 0.5, "y": 0.4},
         "text_in_image": [], "energy": "high", "tone": ["triumphant"], "color": "color", "sensitive": "",
         "read_by": "teste 2026-12-12"}
    if domains:
        v["domains"] = domains
        v["not_for"] = ["business"]
    return v


class Fixture:
    """Biblioteca tmp (global + sidecars) + raiz de saída tmp (manifesto de episódio + resto legado) + catálogo tmp."""

    def __init__(self, tmp: Path):
        self.tmp = tmp
        self.lib = tmp / "content-assets"
        self.saida = tmp / "Cortes"
        self.biblioteca = tmp / "biblioteca"
        self.catalogo = self.biblioteca / "_catalogo"
        self.sources = {"assets_root": self.lib, "saida": self.saida, "catalogo": self.catalogo}

        # global: 1 imagem COM domains no sidecar, 1 imagem SEM domains (pendente), 1 sfx com domains no item
        self.img1 = self._img("imagens/pessoas/tyson/tyson-win.jpg", b"img-tyson-win", "img1_sha", domains=["combat-sports", "sports"])
        self.img2 = self._img("imagens/pessoas/tyson/tyson-portrait.jpg", b"img-tyson-portrait", "img2_sha")  # sem domains
        sfx = self.lib / "sons" / "ambiente" / "clock.mp3"
        sfx.parent.mkdir(parents=True, exist_ok=True)
        sfx.write_bytes(b"sfx-clock")
        self.sfx_sha = sha1_file(sfx)
        write_json(self.lib / "manifesto.json", {
            "schema": "assets/2", "updated": "2026-12-12T04:00:00",
            "items": {
                self.img1_sha: {"id": self.img1_sha, "type": "image", "path": self.img1.relative_to(self.lib).as_posix(),
                                "name": self.img1.name, "ext": ".jpg", "bytes": self.img1.stat().st_size,
                                "s3_key": f"imagens/{self.img1_sha[:2]}/{self.img1_sha}.jpg", "license": "free",
                                "ai_generated": False, "source": "https://commons.wikimedia.org/x", "tags": ["boxing"],
                                "missing": False},
                self.img2_sha: {"id": self.img2_sha, "type": "image", "path": self.img2.relative_to(self.lib).as_posix(),
                                "name": self.img2.name, "ext": ".jpg", "bytes": self.img2.stat().st_size,
                                "license": "free", "ai_generated": False, "tags": ["portrait"], "missing": False},
                self.sfx_sha: {"id": self.sfx_sha, "type": "sfx", "path": "sons/ambiente/clock.mp3", "name": "clock.mp3",
                               "ext": ".mp3", "bytes": sfx.stat().st_size, "license": "free", "ai_generated": False,
                               "tags": ["ambiente"], "domains": ["music"], "not_for": ["gaming"], "missing": False},
            }})

        # campanha com manifesto de episódio (layout novo) + resto legado (cortes/assets/_manifest)
        self.camp = self.saida / "podcast" / "show" / "camp"
        (self.camp / "cortes").mkdir(parents=True, exist_ok=True)
        ep = self.camp / "assets" / "ep001"
        (ep / "broll").mkdir(parents=True, exist_ok=True)
        (ep / "_manifest").mkdir(parents=True, exist_ok=True)
        self.vid = ep / "broll" / "broll1.mp4"
        self.vid.write_bytes(b"video-broll-1")
        self.vid_sha = sha1_file(self.vid)
        write_json(ep / "_manifest" / "manifesto.json", {
            "schema": "episode-assets/1", "episode": "ep001",
            "itens": {self.vid_sha: {"arquivo": "broll1.mp4", "sha1": self.vid_sha, "dur_s": 5.0,
                                     "w": 1080, "h": 1920, "usado_em": ["001 Clip Um"]}}})
        leg_dir = self.camp / "cortes" / "assets"
        (leg_dir / "_manifest").mkdir(parents=True, exist_ok=True)
        self.leg = leg_dir / "legacy.webm"
        self.leg.write_bytes(b"video-legacy-1")
        self.leg_sha = sha1_file(self.leg)
        write_json(leg_dir / "_manifest" / "manifesto.json", {
            "schema": "episode-assets/1", "episode": "",
            "itens": {self.leg_sha: {"arquivo": "legacy.webm", "sha1": self.leg_sha, "dur_s": 3.0,
                                     "usado_em": ["002 Legado"]}}})

    def _img(self, rel: str, data: bytes, attr: str, domains=None) -> Path:
        p = self.lib / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        sha = sha1_file(p)
        write_json(Path(str(p) + ".meta.json"), {
            "schema": "image-meta/2",
            "source": {"site": "Wikimedia Commons", "page": "https://commons.wikimedia.org/x", "title": p.stem,
                       "license": "Public domain", "author": "", "description": "", "date": ""},
            "file": {"width": 1600, "height": 900, "aspect": 1.778},
            "defaults": {"license": "free", "ai_generated": False},
            "visual": _visual(domains)})
        setattr(self, attr, sha)
        return p


class CatalogBuildTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fx = Fixture(Path(self._tmp.name))

    def test_build_gera_um_json_por_sha1_mais_index(self):
        r = catalog.build(self.fx.sources)
        self.assertEqual(r["itens"], 5)  # 2 imagens + 1 sfx (global) + 1 vídeo de episódio + 1 resto legado
        self.assertEqual(r["itens"], len(list(self.fx.catalogo.glob("*/*.json"))))  # 1 JSON por sha1 (index.json fica na raiz)
        for sha in (self.fx.img1_sha, self.fx.img2_sha, self.fx.sfx_sha, self.fx.vid_sha, self.fx.leg_sha):
            f = self.fx.catalogo / sha[:2] / f"{sha}.json"
            self.assertTrue(f.is_file(), f)
            a = read_json(f)
            self.assertEqual(a["schema"], "asset/1")
            self.assertEqual(a["id"], sha)
        # contrato: visual do sidecar entrou; domains do item (sfx) no nível do item; used_in do episódio
        a1 = read_json(self.fx.catalogo / self.fx.img1_sha[:2] / f"{self.fx.img1_sha}.json")
        self.assertEqual(a1["visual"]["tags"], ["boxing", "knockout"])
        self.assertEqual(a1["domains"], ["combat-sports", "sports"])
        self.assertEqual(a1["not_for"], ["business"])
        asfx = read_json(self.fx.catalogo / self.fx.sfx_sha[:2] / f"{self.fx.sfx_sha}.json")
        self.assertEqual(asfx["domains"], ["music"])
        self.assertEqual(asfx["not_for"], ["gaming"])
        self.assertNotIn("visual", asfx)
        av = read_json(self.fx.catalogo / self.fx.vid_sha[:2] / f"{self.fx.vid_sha}.json")
        self.assertEqual(av["type"], "video")
        self.assertEqual(av["used_in"], ["podcast/show/camp:001 Clip Um"])
        self.assertEqual(av["path"], "podcast/show/camp/assets/ep001/broll/broll1.mp4")
        self.assertEqual(av["duration_s"], 5.0)
        # índice catalog-index/1 com os campos de filtro
        idx = read_json(self.fx.catalogo / "index.json")
        self.assertEqual(idx["schema"], "catalog-index/1")
        self.assertEqual(len(idx["items"]), 5)
        it = idx["items"][self.fx.vid_sha]
        for k in ("type", "path", "license", "ai_generated", "tags", "domains", "missing"):
            self.assertIn(k, it)
        self.assertEqual(it["type"], "video")
        self.assertFalse(it["missing"])

    def test_build_deterministico_dois_builds_mesmos_bytes(self):
        catalog.build(self.fx.sources)
        b1 = (self.fx.catalogo / "index.json").read_bytes()
        a1 = (self.fx.catalogo / self.fx.vid_sha[:2] / f"{self.fx.vid_sha}.json").read_bytes()
        catalog.build(self.fx.sources)
        b2 = (self.fx.catalogo / "index.json").read_bytes()
        a2 = (self.fx.catalogo / self.fx.vid_sha[:2] / f"{self.fx.vid_sha}.json").read_bytes()
        self.assertEqual(b1, b2)
        self.assertEqual(a1, a2)

    def test_build_nao_grava_dentro_de_content(self):
        with self.assertRaises(SystemExit):
            catalog.build({"assets_root": self.fx.lib, "saida": self.fx.saida,
                           "catalogo": ASSETS_ROOT / "_catalogo"})
        self.assertFalse((ASSETS_ROOT / "_catalogo").exists())


class CatalogWalkPruneTests(unittest.TestCase):
    """G2 (performance): o walk de _manifestos_episodio poda diretórios ocultos/internos —
    manifesto dentro de .clippia (ou _pasta) NÃO entra no build, e o build segue determinístico."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fx = Fixture(Path(self._tmp.name))

    def _manifesto_em(self, rel_manifesto: str, nome_arq: str, dados: bytes) -> str:
        """Cria <saida>/<rel_manifesto>/manifesto.json + o arquivo do item; devolve o sha1 do item."""
        mdir = self.fx.saida / rel_manifesto
        mdir.mkdir(parents=True)
        arq = mdir.parent / nome_arq
        arq.write_bytes(dados)
        sha = sha1_file(arq)
        write_json(mdir / "manifesto.json", {
            "schema": "episode-assets/1", "episode": mdir.parent.name,
            "itens": {sha: {"arquivo": nome_arq, "sha1": sha, "usado_em": ["000 Oculto"]}}})
        return sha

    def test_walk_poda_pasta_oculta(self):
        # .clippia/assets/oculto/_manifest/manifesto.json casaria com o padrão **/assets/*/_manifest/...
        sha = self._manifesto_em(".clippia/assets/oculto/_manifest", "oculto.mp4", b"video-oculto")
        encontrados = catalog._manifestos_episodio(self.fx.saida)
        self.assertEqual(len(encontrados), 2)              # só os 2 da fixture (episódio + legado)
        self.assertFalse(any(".clippia" in f.relative_to(self.fx.saida).parts for f in encontrados))
        r = catalog.build(self.fx.sources)
        self.assertEqual(r["itens"], 5)                     # o oculto NÃO entrou
        idx = read_json(self.fx.catalogo / "index.json")
        self.assertNotIn(sha, idx["items"])

    def test_walk_poda_pasta_underscore(self):
        # _interno/assets/oculto/_manifest/... : dir _x (que não é o _manifest) é podado no walk
        sha = self._manifesto_em("_interno/assets/oculto/_manifest", "oculto2.mp4", b"video-oculto-2")
        r = catalog.build(self.fx.sources)
        self.assertEqual(r["itens"], 5)
        idx = read_json(self.fx.catalogo / "index.json")
        self.assertNotIn(sha, idx["items"])

    def test_build_deterministico_e_check_ok_com_pasta_oculta(self):
        self._manifesto_em(".clippia/assets/oculto/_manifest", "oculto.mp4", b"video-oculto")
        catalog.build(self.fx.sources)
        b1 = (self.fx.catalogo / "index.json").read_bytes()
        catalog.build(self.fx.sources)
        b2 = (self.fx.catalogo / "index.json").read_bytes()
        self.assertEqual(b1, b2)
        erros = [p for p in catalog.check(self.fx.sources) if p.startswith("ERRO")]
        self.assertEqual(erros, [])


class CatalogCheckTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fx = Fixture(Path(self._tmp.name))
        catalog.build(self.fx.sources)

    def test_check_sem_erros_com_tudo_certo(self):
        erros = [p for p in catalog.check(self.fx.sources) if p.startswith("ERRO")]
        self.assertEqual(erros, [])

    def test_check_detecta_orfao(self):
        (self.fx.lib / "sons" / "ambiente" / "clock.mp3").unlink()
        problemas = catalog.check(self.fx.sources)
        self.assertTrue(any(p.startswith("ERRO órfão") and self.fx.sfx_sha[:12] in p for p in problemas), problemas)

    def test_check_detecta_sha1_errado(self):
        img = self.fx.img1
        img.write_bytes(img.read_bytes() + b"mudou")
        problemas = catalog.check(self.fx.sources)
        self.assertTrue(any("sha1" in p and p.startswith("ERRO") for p in problemas), problemas)

    def test_check_lista_pendente_de_domains_sem_ser_erro(self):
        problemas = catalog.check(self.fx.sources)
        pend = [p for p in problemas if p.startswith("PENDENTE domains")]
        self.assertEqual(len(pend), 1)
        self.assertIn(self.fx.img2.relative_to(self.fx.lib).as_posix(), pend[0])
        self.assertFalse(any(p.startswith("ERRO") for p in problemas))


class CatalogExportTests(unittest.TestCase):
    def test_export_gera_episode_assets_2_valido(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            fx = Fixture(tmp)
            st = tmp / "settings"
            write_settings(st, fx.saida, biblioteca=fx.biblioteca.as_posix(), aliases={"camp": "podcast/show/camp"})
            with settings_root(st):
                catalog.build(fx.sources)
                r = catalog.export("camp")
                self.assertEqual(r["campaign"], "podcast/show/camp")
                self.assertEqual(r["episodios"], {"ep001": 1})
                from core.cliplayout import load_episode_manifest
                from core.paths import Campaign
                m = load_episode_manifest(Campaign.find("camp").root, "ep001")
                self.assertEqual(m["schema"], "episode-assets/2")
                it = m["items"][fx.vid_sha]
                self.assertEqual(it["used_in"], ["001 Clip Um"])  # prefixo da campanha removido
                self.assertEqual(it["file"], "broll1.mp4")
                self.assertEqual(it["duration_s"], 5.0)


class CatalogIndexReadTests(unittest.TestCase):
    """F3: leitura do índice (load_index/itens_biblioteca) — base/visual nos itens, stale/ausente -> None."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fx = Fixture(Path(self._tmp.name))
        catalog.build(self.fx.sources)

    def test_itens_do_indice_com_base_e_visual(self):
        idx = catalog.load_index(self.fx.sources)
        self.assertIsNotNone(idx)
        self.assertEqual(idx["schema"], "catalog-index/1")
        it = idx["items"][self.fx.img1_sha]
        self.assertEqual(it["base"], "assets_root")
        self.assertEqual(it["visual"]["tags"], ["boxing", "knockout"])
        self.assertEqual(it["domains"], ["combat-sports", "sports"])
        # itens de episódio/legado marcam base "saida"
        self.assertEqual(idx["items"][self.fx.vid_sha]["base"], "saida")
        self.assertEqual(idx["items"][self.fx.leg_sha]["base"], "saida")

    def test_itens_biblioteca_somente_base_assets_root(self):
        idx = catalog.load_index(self.fx.sources)
        bib = catalog.itens_biblioteca(idx)
        self.assertEqual(sorted(bib), sorted([self.fx.img1_sha, self.fx.img2_sha, self.fx.sfx_sha]))

    def test_load_index_ausente_ou_stale_retorna_none(self):
        import os
        os.rename(self.fx.catalogo, self.fx.biblioteca / "_catalogo_off")
        try:
            self.assertIsNone(catalog.load_index(self.fx.sources))
        finally:
            os.rename(self.fx.biblioteca / "_catalogo_off", self.fx.catalogo)
        # manifesto re-salvo DEPOIS do build (updated maior) -> stale
        mf = read_json(self.fx.lib / "manifesto.json")
        mf["updated"] = "2026-12-12T23:59:59"
        write_json(self.fx.lib / "manifesto.json", mf)
        self.assertIsNone(catalog.load_index(self.fx.sources))
        catalog.build(self.fx.sources)
        self.assertIsNotNone(catalog.load_index(self.fx.sources))

    def test_load_index_invalido_retorna_none(self):
        (self.fx.catalogo / "index.json").write_text("{nao e json", encoding="utf-8")
        self.assertIsNone(catalog.load_index(self.fx.sources))


class PathsTests(unittest.TestCase):
    def test_biblioteca_preenchida_resolve_raiz_nova(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            st = tmp / "settings"
            write_settings(st, tmp / "Cortes", biblioteca=(tmp / "biblioteca").as_posix())
            with settings_root(st):
                from core import paths
                self.assertEqual(paths.BIBLIOTECA_ROOT, tmp / "biblioteca")
                self.assertEqual(paths.biblioteca_root(), tmp / "biblioteca")
                d = paths.catalogo_root(create=True)
                self.assertTrue(d.is_dir())
                self.assertEqual(d, tmp / "biblioteca" / "_catalogo")

    def test_biblioteca_vazia_cai_no_fallback_content_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp) / "settings"
            write_settings(st, Path(tmp) / "Cortes", biblioteca="")
            with settings_root(st):
                from core import paths
                self.assertEqual(paths.BIBLIOTECA_ROOT, ASSETS_ROOT)
                self.assertEqual(paths.biblioteca_root(), ASSETS_ROOT)
                # nunca cria pasta dentro de content/ (somente leitura)
                with self.assertRaises(SystemExit):
                    paths.catalogo_root(create=True)
                self.assertFalse((ASSETS_ROOT / "_catalogo").exists())

    def test_settings_aceita_biblioteca_preenchida_e_valor_invalido_e_erro(self):
        import yaml
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            st = tmp / "settings"
            write_settings(st, tmp / "Cortes", biblioteca=(tmp / "biblioteca").as_posix())
            with settings_root(st):
                self.assertEqual(settings.load().paths.biblioteca, tmp / "biblioteca")
            (st / "paths.yaml").write_text(yaml.safe_dump({
                "schema": "clippia/paths/1",
                "roots": {"saida": (tmp / "Cortes").as_posix(), "legado": "content", "biblioteca": 123},
                "pastas": dict(PASTAS), "interno": ".clippia", "internas": dict(INTERNAS)}), encoding="utf-8")
            antigo = settings.SETTINGS_ROOT
            settings.SETTINGS_ROOT = st
            try:
                with self.assertRaises(SystemExit):
                    settings.reload()
            finally:
                settings.SETTINGS_ROOT = antigo
                settings.reload()


class ApiPortaTests(unittest.TestCase):
    def test_api_so_tem_imports(self):
        """Espelho do guarda de edit/api.py: <= 40 linhas, 0 def/class/lambda."""
        p = APP / "factories" / "assets" / "api.py"
        src = p.read_text(encoding="utf-8")
        self.assertLessEqual(len(src.splitlines()), 40)
        ruins = [n for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda))]
        self.assertEqual(ruins, [])

    def test_api_reexporta_a_superficie_publica(self):
        self.assertIs(api.build, catalog.build)
        self.assertIs(api.check, catalog.check)
        self.assertIs(api.export, catalog.export)
        self.assertIs(api.migrate_plan, catalog.migrate_plan)
        self.assertIs(api.plan_sha1, catalog.plan_sha1)
        self.assertIs(api.migrate_apply, catalog.migrate_apply)
        self.assertIs(api.migrate_rollback, catalog.migrate_rollback)
        self.assertIs(api.fetch, __import__("factories.assets.commons", fromlist=["fetch"]).fetch)
        self.assertIs(api.run, __import__("factories.assets.describe", fromlist=["run"]).run)
        self.assertIs(api.load, manifest.load)
        self.assertIs(api.save, manifest.save)
        self.assertIs(api.scan, manifest.scan)
        self.assertIs(api.usable, manifest.usable)
        self.assertIs(api.assets_index, manifest.assets_index)
        self.assertIs(api.meta_load, meta.load)
        self.assertIs(api.meta_save, meta.save)
        self.assertIs(api.validate_visual, meta.validate_visual)
        self.assertIs(api.find, meta.find)
        self.assertIs(api.score, meta.score)
        self.assertIs(api.pending, meta.pending)
        self.assertEqual(api.REQUIRED, meta.REQUIRED)


class CliRegistroTests(unittest.TestCase):
    def test_assets_catalog_registrado_com_subcomandos(self):
        import argparse
        from cli import main as climain
        p = climain.build_parser()
        sub = next(a for a in p._actions if isinstance(a, argparse._SubParsersAction))
        self.assertIn("assets-catalog", sub.choices)
        ac = sub.choices["assets-catalog"]
        acsub = next(a for a in ac._actions if isinstance(a, argparse._SubParsersAction))
        self.assertEqual(set(acsub.choices), {"build", "check", "export", "migrate"})
        export = acsub.choices["export"]
        self.assertTrue(any(getattr(a, "dest", "") == "campaign" and getattr(a, "required", False) for a in export._actions))
        migrate = acsub.choices["migrate"]
        dests = {getattr(a, "dest", "") for a in migrate._actions}
        self.assertTrue({"apply", "confirm", "rollback"} <= dests)


if __name__ == "__main__":
    unittest.main()
