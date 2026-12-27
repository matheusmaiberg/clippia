"""`scraper collect-org`: TODAS as campanhas de uma ou mais organizações.

Org explícita = intenção (irmã do collect de UMA URL): sem filtro RF20
(CPM/orçamento/status) nem tetos da descoberta; pasta existente =
`ja_existente`, zero escrita; falha numa campanha não aborta as demais.
Fonte primária = API paginada por cursor da org; links = fallback nomeado.
Provider/fetcher fakes, nenhum browser/rede real.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.scraper.cli import cmd_collect_org  # noqa: E402
from scraper.config import ScraperConfig, load_scraper_config  # noqa: E402
from scraper.ports import FetchResponse  # noqa: E402
from scraper.sources.org import (  # noqa: E402
    coletar_campanhas_org,
    extrair_organization_id,
    extrair_public_total,
    resolver_org_target,
)
from scraper.tick import run_collect_orgs  # noqa: E402

BASE = "https://contentrewards.com"
FUSO = timezone(timedelta(hours=-3))
AGORA = datetime(2026, 12, 15, 3, 18, 45, tzinfo=FUSO)

ORG_A = "aaaaaaaa-1111-4111-8111-111111111111"
ORG_B = "bbbbbbbb-2222-4222-8222-222222222222"
A1 = "a1111111-1111-4111-8111-111111111111"
A2 = "a2222222-2222-4222-8222-222222222222"
A3 = "a3333333-3333-4333-8333-333333333333"  # navegação explode (falha individual)
A4 = "a4444444-4444-4444-8444-444444444444"  # só no link (fora da API)
B1 = "b1111111-1111-4111-8111-111111111111"
B2 = "b2222222-2222-4222-8222-222222222222"


def relogio():
    return AGORA


def html_queries(pares) -> str:
    scripts = []
    for chave, data in pares:
        consulta = {"queryKey": [chave, {"campaignId": data.get("id", "")}],
                    "state": {"data": data, "status": "success"}}
        corpo = json.dumps(consulta, ensure_ascii=False, separators=(",", ":"))
        scripts.append(f'<script type="application/json">{corpo}</script>')
    return "<html><body>" + "".join(scripts) + "</body></html>"


def payload_detalhe(ext, nome, *, status="active", cpm=10, budget=1_050_000, org="Alpha"):
    """Detalhe embedded; defaults reprovados pelo RF20 (CPM 10¢, status varia)."""
    return {
        "id": ext, "name": nome, "status": status,
        "description": "Descrição pública",
        "organization": {"name": org, "slug": org.lower()},
        "metrics": {"creatorCount": 3},
        "configuration": {
            "budget": budget,
            "content": {"category": "Gaming", "description": "Descrição pública"},
            "rules": {"caption": {"hashtags": ["ClipAlpha"]}, "source": {"links": []}},
            "payoutModel": [{"platform": "youtube", "rateCents": cpm,
                             "minPayoutCents": 0, "maxPayoutCents": 50_000}],
        },
    }


DETALHES = {
    A1: payload_detalhe(A1, "Alpha Um", status="active", cpm=10),
    A2: payload_detalhe(A2, "Alpha Dois", status="paused", cpm=5_000, budget=100_000),
    A3: payload_detalhe(A3, "Alpha Três", status="active"),
    A4: payload_detalhe(A4, "Alpha Quatro (só link)", status="active"),
    B1: payload_detalhe(B1, "Beta Um", status="active", org="Beta"),
    B2: payload_detalhe(B2, "Beta Dois", status="paused", org="Beta"),
}

API_ORGS = {
    ORG_A: [
        {"id": A1, "name": "Alpha Um", "status": "active"},
        {"id": A2, "name": "Alpha Dois", "status": "paused"},
        {"id": A3, "name": "Alpha Três", "status": "active"},
    ],
    ORG_B: [
        {"id": B1, "name": "Beta Um", "status": "active"},
        {"id": B2, "name": "Beta Dois", "status": "paused"},
    ],
}
ORGS_POR_SLUG = {"alpha": ORG_A, "beta": ORG_B}  # gamma: sem organizationId no HTML


def html_org(slug, org_id, *, escapado=False):
    """Fragmento RSC da página da org (handle→organizationId na mesma janela)."""
    decoy = '{"handle":"zzz-outra","organizationId":"99999999-9999-4999-8999-999999999999"}'
    if escapado:
        corpo = (
            '{\\"campaignsLaunched\\":7,\\"handle\\":\\"' + slug +
            '\\",\\"hasBanner\\":false,\\"organizationId\\":\\"' + org_id + '\\"}'
        )
        return f"<html><body><script>{decoy}{corpo}</script></body></html>"
    corpo = (f'{{"campaignsLaunched":7,"handle":"{slug}","hasBanner":false,'
             f'"organizationId":"{org_id}"}}')
    return f"<html><body><script>{decoy}{corpo}</script></body></html>"


class FakeHttp(Exception):
    def __init__(self, code="browser_http_404"):
        super().__init__(code)
        self.code = code


class FakeProvider:
    """BrowserProvider offline: página da org (HTML/links) + API paginada (teto 2/pág)."""

    def __init__(self, *, api_falha=False):
        self._api_falha = api_falha
        self.atual = ""
        self.navigated: list[str] = []
        self._html_por_campanha = {
            ext: html_queries([("campaigns/detail", dados)]) for ext, dados in DETALHES.items()
        }

    # -- navegação/texto ------------------------------------------------------
    def navigate(self, url: str, *, timeout_ms: int = 30_000) -> None:
        self.navigated.append(url)
        if f"/c/campaigns/{A3}" in url:
            raise FakeHttp("browser_navegacao_falhou")
        self.atual = url

    def wait_for(self, selector: str, *, timeout_ms: int = 30_000) -> None:
        return None

    def wait_for_text(self, text, *, timeout_ms: int = 30_000) -> None:
        candidatos = (text,) if isinstance(text, str) else tuple(text)
        texto = self.inner_text()
        if not any(c in texto for c in candidatos):
            raise TimeoutError(f"texto não apareceu: {text}")

    def _slug_atual(self):
        partes = [p for p in urlparse(self.atual).path.split("/") if p]
        return partes[-1].lower() if partes else ""

    def _campanha_atual(self):
        for ext in DETALHES:
            if f"/c/campaigns/{ext}" in self.atual:
                return ext
        return None

    def html(self, selector: str = "body") -> str:
        ext = self._campanha_atual()
        if ext:
            return self._html_por_campanha[ext]
        slug = self._slug_atual()
        if slug in ORGS_POR_SLUG:
            return html_org(slug, ORGS_POR_SLUG[slug])
        if slug == "gamma":
            return "<html><body>sem fragmento de org</body></html>"
        return "<html><body>vazia</body></html>"

    def inner_text(self, selector: str = "body") -> str:
        ext = self._campanha_atual()
        if ext:
            return f"{DETALHES[ext]['name']}\nBudget\n$0\n"
        slug = self._slug_atual()
        if slug == "alpha":
            return "Alpha\nCampanhas lançadas\nShowing 3 of 4 public campaigns\nAlpha Um\n"
        if slug == "beta":
            return "Beta\nCampanhas\nBeta Um\n"
        if slug == "gamma":
            return "Gamma\nCampanhas\nAlpha Quatro (só link)\n"
        return ""

    def links(self, selector: str = "a") -> list[dict[str, str]]:
        slug = self._slug_atual()
        if slug == "alpha":
            return [
                {"href": f"{BASE}/c/campaigns/{A1}", "text": "Alpha · hoje Alpha Um $0 /$5K 0 $1/1K"},
                {"href": f"{BASE}/c/campaigns/{A1}", "text": "Alpha Um"},
                {"href": f"{BASE}/c/campaigns/{A2}", "text": "Alpha · 1d Alpha Dois $0 /$1K 0 $1/1K"},
                {"href": f"{BASE}/c/campaigns/{A4}", "text": "Alpha Quatro (só link)"},
                {"href": f"{BASE}/c/campaigns", "text": "Campanhas"},
            ]
        if slug == "beta":
            return [
                {"href": f"{BASE}/c/campaigns/{B1}", "text": "Beta · hoje Beta Um"},
                {"href": f"{BASE}/c/campaigns/{B2}", "text": "Beta Dois"},
            ]
        if slug == "gamma":
            return [{"href": f"{BASE}/c/campaigns/{A4}", "text": "Alpha Quatro (só link)"}]
        return []

    # -- API --------------------------------------------------------------------
    def fetch_json(self, url: str, payload=None):
        if self._api_falha:
            raise FakeHttp("browser_http_500")
        qs = parse_qs(urlparse(url).query)
        org_id = (qs.get("organizationId") or [""])[0]
        if "/api/campaign/campaigns?" in url and org_id in API_ORGS:
            itens = API_ORGS[org_id]
            offset = int((qs.get("cursor") or ["0"])[0])
            pagina = itens[offset:offset + 2]  # teto de página do fake: 2
            prox = offset + 2
            return {
                "data": pagina,
                "pagination": {"nextCursor": str(prox) if prox < len(itens) else None},
                "success": True,
            }
        raise FakeHttp("browser_http_404")


class FakeFetcher:
    def get(self, url, *, headers=None, timeout_s: int = 30) -> FetchResponse:
        return FetchResponse(status=404, body=b"nao encontrado")


def arvore(root: Path) -> dict[str, str]:
    import hashlib

    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[p.relative_to(root).as_posix()] = hashlib.sha1(p.read_bytes()).hexdigest()
    return out


class ResolverOrgTests(unittest.TestCase):
    def test_slug_puro_url_e_forma_c(self):
        self.assertEqual(resolver_org_target("reach"), ("reach", f"{BASE}/reach"))
        self.assertEqual(resolver_org_target("https://contentrewards.com/reach"),
                         ("reach", f"{BASE}/reach"))
        self.assertEqual(resolver_org_target(f"{BASE}/c/reach"), ("reach", f"{BASE}/reach"))
        self.assertEqual(resolver_org_target("/Reach/"), ("reach", f"{BASE}/reach"))

    def test_invalidos_recusados(self):
        for alvo in ("", f"{BASE}/c/campaigns/{A1}", "https://example.com/reach",
                     "../reach", "reach/extra", "com espaço"):
            with self.assertRaises(ValueError, msg=alvo):
                resolver_org_target(alvo)

    def test_extrair_org_id_cru_e_escapado_sem_cair_no_decoy(self):
        self.assertEqual(extrair_organization_id(html_org("alpha", ORG_A), "alpha"), ORG_A)
        self.assertEqual(
            extrair_organization_id(html_org("alpha", ORG_A, escapado=True), "alpha"), ORG_A)
        self.assertIsNone(extrair_organization_id(html_org("alpha", ORG_A), "beta"))
        self.assertEqual(extrair_public_total("Showing 80 of 108 public campaigns."), 108)
        self.assertIsNone(extrair_public_total("sem total aqui"))


class ColetarCampanhasOrgTests(unittest.TestCase):
    def test_api_paginada_dedup_e_org_id_do_html(self):
        prov = FakeProvider()
        listing = coletar_campanhas_org(prov, "alpha")
        self.assertEqual(listing.source, "api")
        self.assertEqual(listing.organization_id, ORG_A)
        self.assertEqual(listing.public_total, 4)
        self.assertEqual(listing.campaigns_launched, 7)
        self.assertEqual([r.external_id for r in listing.refs], [A1, A2, A3])
        self.assertEqual(listing.refs[1].status, "paused")
        # A4 está nos links mas fora da API: com API ok, não entra na lista.
        self.assertNotIn(A4, [r.external_id for r in listing.refs])
        self.assertTrue(any("org_links_fora_da_api:1" in w for w in listing.warnings))

    def test_fallback_links_quando_api_falha(self):
        prov = FakeProvider(api_falha=True)
        listing = coletar_campanhas_org(prov, f"{BASE}/alpha")
        self.assertEqual(listing.source, "links")
        self.assertEqual([r.external_id for r in listing.refs], [A1, A2, A4])
        self.assertIn("org_fallback_links", listing.warnings)

    def test_fallback_links_sem_organization_id_no_html(self):
        listing = coletar_campanhas_org(FakeProvider(), "gamma")
        self.assertEqual(listing.source, "links")
        self.assertEqual([r.external_id for r in listing.refs], [A4])

    def test_org_sem_nada_levanta_nomeado(self):
        # Relógio falso: o poll do SSR não dorme de verdade em teste.
        relogio_falso = {"t": 0.0}

        def avancar(_segundos):
            relogio_falso["t"] += 1.0

        with self.assertRaises(Exception) as ctx:
            coletar_campanhas_org(FakeProvider(), "desconhecida",
                                  monotonic=lambda: relogio_falso["t"], sleep=avancar)
        self.assertEqual(getattr(ctx.exception, "code", ""), "org_indisponivel")


class CollectOrgsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.raiz = Path(self._tmp.name) / "campaigns"
        self.raiz.mkdir(parents=True)

    def coletar(self, provider, alvos, *, config=None, dry_run=False):
        return run_collect_orgs(
            self.raiz, alvos, config=config or ScraperConfig(),
            provider=provider, fetcher=FakeFetcher(), clock=relogio, dry_run=dry_run)

    def test_multiplas_orgs_sem_rf20_sem_tetos_e_falha_continua(self):
        # Tetos mínimos + CPM 10¢ (A1) + pausada/orçamento $1k (A2): RF20 barraria
        # e os tetos cortariam — collect-org explícito baixa tudo mesmo assim.
        config = ScraperConfig(max_new_folders_per_run=1, max_detail_fetches_per_run=1,
                               max_refresh_fetches_per_run=1)
        resultado = self.coletar(FakeProvider(), ["alpha", "beta"], config=config)
        self.assertEqual(resultado["status"], "com_falhas")
        self.assertEqual(resultado["total_encontradas"], 5)
        self.assertEqual(resultado["total_criadas"], 4)
        self.assertEqual(resultado["total_ja_existentes"], 0)
        self.assertEqual(resultado["total_falhas"], 1)
        orgs = {o["slug"]: o for o in resultado["organizations"]}
        self.assertEqual((orgs["alpha"]["criadas"], orgs["beta"]["criadas"]), (2, 2))
        self.assertEqual(orgs["alpha"]["falhas"][0]["external_id"], A3)
        self.assertIn("browser_navegacao_falhou", orgs["alpha"]["falhas"][0]["erro"])
        for ext in (A1, A2, B1, B2):
            pasta = self.raiz / ext
            self.assertTrue((pasta / ".clippia" / "scraper" / "atual.json").is_file(), ext)
            decisao = yaml.safe_load((pasta / "decisao.yaml").read_text(encoding="utf-8"))
            self.assertEqual(decisao["status"], "candidata", ext)
        projecao = yaml.safe_load((self.raiz / A2 / "campanha.yaml").read_text(encoding="utf-8"))
        self.assertEqual(projecao["status"], "paused")
        indice = yaml.safe_load((self.raiz / "index.yaml").read_text(encoding="utf-8"))
        self.assertEqual({c["external_id"] for c in indice["campanhas"]}, {A1, A2, B1, B2})

    def test_repete_chamada_tudo_ja_existente_zero_escrita(self):
        prov = FakeProvider()
        self.coletar(prov, ["alpha", "beta"])
        antes = arvore(self.raiz)
        resultado = self.coletar(prov, ["https://contentrewards.com/alpha", "beta", "beta"])
        self.assertEqual(resultado["total_encontradas"], 5)
        self.assertEqual(resultado["total_criadas"], 0)
        self.assertEqual(resultado["total_ja_existentes"], 4)
        self.assertEqual(resultado["total_falhas"], 1)  # A3 segue falhando, sem abortar
        self.assertEqual(len(resultado["organizations"]), 2)  # beta repetida dedupada
        self.assertEqual(arvore(self.raiz), antes)

    def test_dry_run_nao_escreve_nada(self):
        resultado = self.coletar(FakeProvider(), ["beta"], dry_run=True)
        self.assertTrue(resultado["dry_run"])
        self.assertEqual(resultado["total_criadas"], 2)
        self.assertEqual(list(self.raiz.iterdir()), [])

    def test_sem_alvos_e_org_invalida_nomeados(self):
        with self.assertRaises(ValueError):
            self.coletar(FakeProvider(), [])
        resultado = self.coletar(FakeProvider(), [f"{BASE}/c/campaigns/{A1}", "beta"])
        org_invalida = resultado["organizations"][0]
        self.assertEqual(org_invalida["falhas"][0]["erro"], "org_invalido")
        self.assertEqual(resultado["total_criadas"], 2)  # beta seguiu mesmo assim


class CmdCollectOrgTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.raiz = Path(self._tmp.name) / "campaigns"
        self.raiz.mkdir(parents=True)

    def test_cmd_multiplas_orgs(self):
        args = Namespace(orgs=["alpha", "https://contentrewards.com/beta"], dry_run=False)
        with redirect_stdout(StringIO()):
            res = cmd_collect_org(args, provider=FakeProvider(), fetcher=FakeFetcher(),
                                  shelf_root=self.raiz, clock=relogio)
        self.assertEqual(res["total_encontradas"], 5)
        self.assertEqual(res["total_criadas"], 4)
        self.assertFalse(res["origem_lista_config"])
        self.assertEqual([o["slug"] for o in res["organizations"]], ["alpha", "beta"])

    def test_cmd_sem_argumentos_usa_lista_do_settings(self):
        cfg = Path(self._tmp.name) / "scraper.yaml"
        cfg.write_text(
            "schema: clippia/scraper-config/1\n"
            "collect_org:\n  organizations:\n    - slug: beta\n",
            encoding="utf-8")
        self.assertEqual(load_scraper_config(cfg).collect_organizations, ("beta",))
        args = Namespace(orgs=[], dry_run=False)
        with redirect_stdout(StringIO()) as saida:
            res = cmd_collect_org(args, provider=FakeProvider(), fetcher=FakeFetcher(),
                                  shelf_root=self.raiz, config_path=cfg, clock=relogio)
        self.assertTrue(res["origem_lista_config"])
        self.assertEqual(res["total_criadas"], 2)
        self.assertIn("org beta [api", saida.getvalue())

    def test_cmd_sem_argumentos_sem_lista_recusa(self):
        cfg = Path(self._tmp.name) / "scraper.yaml"
        cfg.write_text("schema: clippia/scraper-config/1\n", encoding="utf-8")
        with self.assertRaises(SystemExit):
            cmd_collect_org(Namespace(orgs=[], dry_run=False),
                            provider=FakeProvider(), fetcher=FakeFetcher(),
                            shelf_root=self.raiz, config_path=cfg, clock=relogio)

    def test_cmd_slug_invalido_recusa_antes_do_provider(self):
        def fabrica_explosiva(config):
            raise AssertionError("provider não devia ser montado com slug inválido")

        with self.assertRaises(SystemExit):
            cmd_collect_org(Namespace(orgs=[f"{BASE}/c/campaigns/{A1}"], dry_run=False),
                            provider_factory=fabrica_explosiva,
                            shelf_root=self.raiz, clock=relogio)


if __name__ == "__main__":
    unittest.main()
