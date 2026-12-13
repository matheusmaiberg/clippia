"""F3 do PRD asset-library-catalog: `assets-find`/`assets-check` lendo `_catalogo/index.json` (modo duplo,
0 aberturas de sidecar com índice válido; fallback = mesmo resultado) + filtro de domínio
(--domain/--campaign/--all-domains, Q5) e o mesmo filtro no pick do split (people) e no broll_reuse."""
from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import settings  # noqa: E402
from core.atomicio import read_json, write_json  # noqa: E402
from core.hashing import sha1_file  # noqa: E402
from factories.assets import catalog, cli as assets_cli, manifest, meta  # noqa: E402
from factories.edit import people  # noqa: E402

PASTAS = {"bruto": "bruto", "cortes": "cortes", "transcricao": "transcricao", "documentos": "documentos", "assets": "assets"}
INTERNAS = {"runs": "runs", "avaliacao": "avaliacao", "cameras": "cameras", "identidade": "identidade", "cache": "cache"}


def write_settings(root: Path, saida: Path, biblioteca: str = "", aliases: dict | None = None, domains: dict | None = None) -> None:
    """Escreve os 3 YAMLs em `root` para isolar settings.SETTINGS_ROOT num teste (schema clippia/campaigns/1)."""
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
    """Troca SETTINGS_ROOT e recarrega; restaura SEMPRE no finally (mesmo padrão de test_assets_catalog.py)."""
    antigo = settings.SETTINGS_ROOT
    settings.SETTINGS_ROOT = Path(pasta)
    settings.reload()
    try:
        yield
    finally:
        settings.SETTINGS_ROOT = antigo
        settings.reload()


def _visual(tags: list[str], description: str, domains: list[str] | None = None, not_for: list[str] | None = None) -> dict:
    """Bloco visual image-meta/2 válido (meta.validate_visual == [])."""
    v = {"description": description, "how_to_use": "", "do_not_use": "", "pairs_with": [],
         "hook_lines": [], "objects": [], "tags": tags, "scene": "ring", "framing": "close-up",
         "people": [], "people_count": 1, "focus": {"x": 0.5, "y": 0.4}, "text_in_image": [],
         "energy": "high", "tone": ["triumphant"], "color": "color", "sensitive": "", "read_by": "teste 2026-12-12"}
    if domains is not None:
        v["domains"] = domains
    if not_for is not None:
        v["not_for"] = not_for
    return v


class Fixture:
    """Biblioteca tmp com 5 imagens (boxe combat-sports/not_for business-finance-gaming, finance, sem domains,
    sem domains + not_for business, recorte de pessoa) + manifesto global + catálogo tmp + campanha `camp`."""

    def __init__(self, tmp: Path):
        self.tmp = tmp
        self.lib = tmp / "content-assets"
        self.saida = tmp / "Cortes"
        self.biblioteca = tmp / "biblioteca"
        self.catalogo = self.biblioteca / "_catalogo"
        self.sources = {"assets_root": self.lib, "saida": self.saida, "catalogo": self.catalogo}
        self.st = tmp / "settings"

        self.boxe = self._img("imagens/pessoas/tyson/tyson-knockout.jpg", b"img-boxe", "boxe",
                              tags=["boxing", "knockout"], description="boxer knocking out the opponent",
                              domains=["combat-sports", "sports"], not_for=["business", "finance", "gaming"])
        self.recorte = self._img("imagens/pessoas/tyson/recortes/solo.png", b"img-recorte", "recorte",
                                 tags=["boxing", "portrait"], description="boxer portrait cutout",
                                 domains=["combat-sports"], not_for=["business"])
        self.money = self._img("imagens/negocios/money.jpg", b"img-money", "money",
                               tags=["money", "cash", "finance"], description="cash on a table",
                               domains=["finance"])
        self.crowd = self._img("imagens/geral/crowd.jpg", b"img-crowd", "crowd",
                               tags=["crowd", "people"], description="crowd at an event", domains=[])
        self.secret = self._img("imagens/geral/secret.jpg", b"img-secret", "secret",
                                tags=["secret", "deal"], description="secret deal", domains=[], not_for=["business"])

        itens = {}
        for attr in ("boxe", "recorte", "money", "crowd", "secret"):
            sha = getattr(self, attr + "_sha")
            rel = getattr(self, attr).relative_to(self.lib).as_posix()
            itens[sha] = {"id": sha, "type": "image", "path": rel, "name": Path(rel).name, "ext": Path(rel).suffix,
                          "bytes": getattr(self, attr).stat().st_size, "license": "free", "ai_generated": False,
                          "source": "https://commons.wikimedia.org/x", "tags": ["x"], "missing": False}
        write_json(self.lib / "manifesto.json", {"schema": "assets/2", "updated": "2026-12-12T04:00:00", "items": itens})

        # campanhas sob a raiz de saída: `camp` (business) e `luta` (combat-sports) em campaigns.yaml
        self.camp = self.saida / "podcast" / "show" / "camp"
        self.luta = self.saida / "podcast" / "show" / "luta"
        (self.camp / "bruto").mkdir(parents=True, exist_ok=True)
        (self.luta / "bruto").mkdir(parents=True, exist_ok=True)
        write_settings(self.st, self.saida, biblioteca=self.biblioteca.as_posix(),
                       aliases={"camp": "podcast/show/camp", "luta": "podcast/show/luta"},
                       domains={"camp": "business", "luta": "combat-sports"})

    def _img(self, rel: str, data: bytes, attr: str, tags, description, domains=None, not_for=None) -> Path:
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
            "visual": _visual(tags, description, domains, not_for)})
        setattr(self, attr + "_sha", sha)
        return p


@contextlib.contextmanager
def _raiz_tmp(fx: Fixture):
    """Aponta ASSETS_ROOT (cli e catalog) para a biblioteca tmp e troca o SETTINGS_ROOT — restaura sempre."""
    old_cli, old_cat = assets_cli.ASSETS_ROOT, catalog.ASSETS_ROOT
    assets_cli.ASSETS_ROOT = fx.lib
    catalog.ASSETS_ROOT = fx.lib
    try:
        with settings_root(fx.st):
            yield
    finally:
        assets_cli.ASSETS_ROOT, catalog.ASSETS_ROOT = old_cli, old_cat


def _rodar_find(argv: list[str]) -> str:
    """Roda `assets-find <argv>` pelo parser real do CLI e devolve o stdout."""
    from cli import main as climain
    a = climain.build_parser().parse_args(["assets-find", *argv])
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assets_cli.cmd_assets_find(a)
    return buf.getvalue()


@contextlib.contextmanager
def _contar_sidecars():
    """Conta aberturas de sidecar (*.meta.json) via Path.read_text durante o bloco."""
    estado = {"n": 0}
    orig = Path.read_text

    def patched(self, *a, **k):
        if self.name.endswith(".meta.json"):
            estado["n"] += 1
        return orig(self, *a, **k)

    Path.read_text = patched
    try:
        yield estado
    finally:
        Path.read_text = orig


class FindPeloIndiceTests(unittest.TestCase):
    """G3: com índice presente e válido, find/check fazem 0 aberturas de sidecar; sem índice, mesmo resultado."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fx = Fixture(Path(self._tmp.name))
        catalog.build(self.fx.sources)

    def test_indice_tem_base_e_visual(self):
        idx = catalog.load_index(self.fx.sources)
        self.assertIsNotNone(idx)
        it = idx["items"][self.fx.boxe_sha]
        self.assertEqual(it["base"], "assets_root")
        self.assertEqual(it["visual"]["tags"], ["boxing", "knockout"])
        self.assertEqual(it["domains"], ["combat-sports", "sports"])
        self.assertEqual(it["not_for"], ["business", "finance", "gaming"])

    def test_find_pelo_indice_zero_sidecar(self):
        with _raiz_tmp(self.fx), _contar_sidecars() as c:
            res = meta.find(self.fx.lib, manifest.load(self.fx.lib), meta.terms("knockout"))
        self.assertEqual(c["n"], 0)                                   # índice presente: 0 aberturas de sidecar
        self.assertEqual(res[0][1], self.fx.boxe.relative_to(self.fx.lib).as_posix())   # boxe primeiro (score > 0)
        self.assertEqual(len(res), 4)                                 # 4 imagens (recorte não entra no find)

    def test_check_pelo_indice_zero_sidecar(self):
        with _raiz_tmp(self.fx), _contar_sidecars() as c:
            from cli import main as climain
            a = climain.build_parser().parse_args(["assets-check"])
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                assets_cli.cmd_assets_check(a)
        self.assertEqual(c["n"], 0)
        self.assertIn("5/5 liberados", buf.getvalue())

    def test_fallback_sem_indice_mesmo_resultado(self):
        with _raiz_tmp(self.fx):
            com_indice = [(round(sc, 6), rel) for sc, rel, _ in
                          meta.find(self.fx.lib, manifest.load(self.fx.lib), meta.terms("knockout boxing"))]
            os.rename(self.fx.catalogo, self.fx.biblioteca / "_catalogo_off")
            try:
                self.assertIsNone(catalog.load_index())          # sem índice -> None
                with _contar_sidecars() as c:
                    sem_indice = [(round(sc, 6), rel) for sc, rel, _ in
                                  meta.find(self.fx.lib, manifest.load(self.fx.lib), meta.terms("knockout boxing"))]
            finally:
                os.rename(self.fx.biblioteca / "_catalogo_off", self.fx.catalogo)
        self.assertGreater(c["n"], 0)                           # fallback abre sidecar
        self.assertEqual(com_indice, sem_indice)

    def test_indice_stale_cai_no_fallback(self):
        # fonte mais nova que o índice (manifesto re-salvo depois do build) -> load_index None
        mf = read_json(self.fx.lib / "manifesto.json")
        mf["updated"] = "2026-12-12T09:00:00"
        write_json(self.fx.lib / "manifesto.json", mf)
        self.assertIsNone(catalog.load_index(self.fx.sources))
        catalog.build(self.fx.sources)                          # rebuild -> índice fresco de novo
        self.assertIsNotNone(catalog.load_index(self.fx.sources))


class FindFiltroDominioTests(unittest.TestCase):
    """G3/O3: foto de boxe (combat-sports, not_for business/finance/gaming) x campanha business (Q2/Q5)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fx = Fixture(Path(self._tmp.name))
        catalog.build(self.fx.sources)

    def test_campanha_business_find_knockout_zero(self):
        with _raiz_tmp(self.fx):
            out = _rodar_find(["knockout", "--campaign", "camp", "--folder", "imagens/pessoas"])
        self.assertIn("0 resultado(s)", out)
        self.assertNotIn("tyson-knockout", out)

    def test_all_domains_retorna_a_foto(self):
        with _raiz_tmp(self.fx):
            out = _rodar_find(["knockout", "--campaign", "camp", "--all-domains", "--folder", "imagens/pessoas"])
        self.assertIn("1 resultado(s)", out)
        self.assertIn("tyson-knockout.jpg", out)

    def test_domain_combat_sports_retorna(self):
        with _raiz_tmp(self.fx):
            out = _rodar_find(["knockout", "--domain", "combat-sports", "--folder", "imagens/pessoas"])
        self.assertIn("1 resultado(s)", out)
        self.assertIn("tyson-knockout.jpg", out)

    def test_sem_campanha_sem_flag_general_sem_filtro(self):
        with _raiz_tmp(self.fx):
            out = _rodar_find(["knockout", "--folder", "imagens/pessoas"])
        self.assertIn("1 resultado(s)", out)                    # Q5: general = sem filtro
        self.assertIn("tyson-knockout.jpg", out)

    def test_finance_nao_aparece_em_campanha_business_q2(self):
        with _raiz_tmp(self.fx):
            out_b = _rodar_find(["money", "cash", "--campaign", "camp", "--folder", "imagens/negocios"])
            out_all = _rodar_find(["money", "cash", "--all-domains", "--folder", "imagens/negocios"])
        self.assertIn("0 resultado(s)", out_b)
        self.assertNotIn("money.jpg", out_b)
        self.assertIn("1 resultado(s)", out_all)
        self.assertIn("money.jpg", out_all)

    def test_sem_domains_serve_pra_tudo_mas_not_for_bloqueia(self):
        with _raiz_tmp(self.fx):
            crowd = _rodar_find(["crowd", "--campaign", "camp", "--folder", "imagens/geral"])
            secret_b = _rodar_find(["secret", "--campaign", "camp", "--folder", "imagens/geral"])
            secret_g = _rodar_find(["secret", "--domain", "gaming", "--folder", "imagens/geral"])
        self.assertIn("crowd.jpg", crowd)                        # domains vazio -> serve pra tudo
        self.assertNotIn("secret.jpg", secret_b)                 # not_for bate -> bloqueia
        self.assertIn("secret.jpg", secret_g)                    # outro domínio -> passa

    def test_dominio_da_campanha_pelo_caminho(self):
        with _raiz_tmp(self.fx):
            from core.paths import Campaign
            c = Campaign.find("camp")
            self.assertEqual(people.dominio_da_campanha(c), "business")
            self.assertEqual(settings.campaign_domain("camp"), "business")
            self.assertEqual(settings.campaign_domain("desconhecida"), "general")


class PickSplitFiltroDominioTests(unittest.TestCase):
    """G3: o pick do split (people.pop_image/cover_images) aplica o mesmo filtro de domínio."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.fx = Fixture(Path(self._tmp.name))
        catalog.build(self.fx.sources)
        self.itens = manifest.load(self.fx.lib)
        self.person = {"pasta": "imagens/pessoas/tyson"}

    def test_cover_images_filtra_por_dominio(self):
        boxe_rel = self.fx.boxe.relative_to(self.fx.lib).as_posix()
        self.assertEqual(people.cover_images(self.person, self.itens, self.fx.lib, domain="business"), [])
        self.assertEqual(people.cover_images(self.person, self.itens, self.fx.lib, domain="combat-sports"), [boxe_rel])
        self.assertEqual(people.cover_images(self.person, self.itens, self.fx.lib), [boxe_rel])   # default general

    def test_pop_image_filtra_por_dominio(self):
        rec_rel = self.fx.recorte.relative_to(self.fx.lib).as_posix()
        self.assertIsNone(people.pop_image(self.person, self.itens, self.fx.lib, domain="business"))
        self.assertEqual(people.pop_image(self.person, self.itens, self.fx.lib, domain="combat-sports"), rec_rel)

    def test_plan_photos_fallback_find_com_dominio(self):
        # sem famoso com foto no domínio ativo, o fallback genérico (find) também respeita o filtro
        from factories.edit.timeline import Timeline
        tl = Timeline([(0.0, 4.0)], 1.0)
        layout = {"min_hold_s": 2.5, "max_hold_s": 8.0, "fallback_q": ["knockout", "boxing"]}
        reg = {"tyson": {"nomes": ["Tyson"], "pasta": "imagens/pessoas/tyson"}}
        words = [{"w": w, "s": t, "e": t + 0.3} for t, w in enumerate(["hello", "world"])]
        # domínio business: a foto do Tyson (combat-sports, not_for business) não entra -> fallback também filtra -> 0
        ph, warns = people.plan_photos(words, tl, reg, self.itens, layout, root=self.fx.lib, domain="business")
        self.assertEqual(ph, [])
        self.assertTrue(any("receita standard" in w for w in warns))
        # domínio combat-sports: entra a foto dele
        ph2, _ = people.plan_photos(words, tl, reg, self.itens, layout, root=self.fx.lib, domain="combat-sports")
        self.assertTrue(any("tyson-knockout.jpg" in p["file"] for p in ph2))

    def test_plan_photos_da_campanha_aplica_dominio_da_campanha(self):
        """G3: plan_photos_da_campanha filtra os itens pelo domínio declarado da campanha (contexto do clipe)."""
        from core.paths import Campaign
        from factories.edit.timeline import Timeline
        reg_path = self.fx.lib / "imagens" / "pessoas" / "_pessoas.json"
        write_json(reg_path, {"pessoas": {"tyson": {"nomes": ["Mike Tyson", "Tyson"], "pasta": "imagens/pessoas/tyson"}}})
        old_root, old_reg = people.ASSETS_ROOT, people.REGISTRY
        people.ASSETS_ROOT, people.REGISTRY = self.fx.lib, reg_path
        self.addCleanup(setattr, people, "ASSETS_ROOT", old_root)
        self.addCleanup(setattr, people, "REGISTRY", old_reg)
        tl = Timeline([(0.0, 4.0)], 1.0)
        words = [{"w": " " + w, "s": i * 0.5, "e": i * 0.5 + 0.4} for i, w in enumerate("mike tyson spoke today".split())]
        layout = {"min_hold_s": 2.5, "max_hold_s": 8.0, "fallback_q": ["knockout", "boxing"]}
        with _raiz_tmp(self.fx):
            c_business = Campaign.find("camp")
            ph, _ = people.plan_photos_da_campanha(c_business, words, tl, layout)
            self.assertEqual(ph, [])                                   # business: foto de boxe bloqueada (not_for)
            c_luta = Campaign.find("luta")
            ph2, _ = people.plan_photos_da_campanha(c_luta, words, tl, layout)
            self.assertTrue(any("tyson-knockout.jpg" in p["file"] for p in ph2))   # combat-sports: entra


if __name__ == "__main__":
    unittest.main()
