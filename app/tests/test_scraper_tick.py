"""F10: prateleira multi-campanhas + tick horário (só fakes/fixtures).

FakeProvider serve discover/detalhes por URL; FakeFetcher serve brief/capa.
Nenhum navegador ou rede real. Cenários pinam §7.12: filtro RF20 com motivos,
dedupe nos 3 registros, ressurreição, refresh oldest-first com teto próprio,
cadeado, sessão indisponível, dry-run zero escrita e índice RF21.
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.config import ScraperConfig, ScraperConfigError, load_scraper_config  # noqa: E402
from scraper.models import Agency, Budget, Campaign, Payout  # noqa: E402
from scraper.ports import FetchResponse  # noqa: E402
from scraper.sources.discover import coletar_discover  # noqa: E402
from scraper.tick import _Campos, _faltam_campos, _motivo_filtro, run_tick  # noqa: E402

BASE = "https://contentrewards.com"
FUSO = timezone(timedelta(hours=-3))
AGORA = datetime(2026, 12, 14, 2, 0, 0, tzinfo=FUSO)

RYAN = "0c325871-d6b5-48e5-a19b-1f8f75a4839c"   # passa (CPM 125¢)
SEAN = "4ea59b0e-dce1-4e30-bec6-f80164410c89"   # CPM 75¢ < piso 100¢
MATCH = "9c1e5a0e-0000-4000-8000-000000000001"
DOC_URL = "https://docs.google.com/document/d/DOCBRIEF123/edit"
EXPORT_URL = "https://docs.google.com/document/d/DOCBRIEF123/export?format=txt"
CAPA_URL = "https://crusercontent.com/org/campaigns/thumbnails/capa.png"
CAPA_BYTES = b"\x89PNG\r\n\x1a\nfake-png-da-capa-f10"
BRIEF_TEXTO = "Brief público F10 watch https://youtube.com/watch?v=5nNJtvwZYPo agora"


def uid(n: int) -> str:
    return f"{n:08d}-0000-4000-8000-{n:012d}"


def url_canonica(external_id: str) -> str:
    return f"{BASE}/c/campaigns/{external_id}"


def payload(external_id, titulo, *, cpm=125, total=500_000, spent=100_000,
            status="active", banner=CAPA_URL, progresso=None, com_doc=True,
            com_payout=True, com_orcamento=True):
    """Detail/discover-card no shape dos goldens F2 (configuração/metrics)."""
    dados = {
        "id": external_id,
        "name": titulo,
        "status": status,
        "banner": banner,
        "description": "Descrição pública",
        "organization": {"name": "Agência Teste"},
        "contentCategories": [{"name": "Podcast"}],
        "metrics": {"creatorCount": 42},
        "configuration": {
            "content": {"category": "Podcast", "description": "Descrição pública"},
            "rules": {"caption": {"hashtags": ["PodcastClip"]}, "source": {"links": []}},
        },
    }
    if com_orcamento:
        dados["configuration"]["budget"] = total
        dados["metrics"]["budgetSpentCents"] = spent
        if progresso is not None:
            dados["metrics"]["budgetProgressBps"] = progresso
    if com_payout:
        dados["configuration"]["payoutModel"] = [
            {"platform": "instagram", "rateCents": cpm,
             "minPayoutCents": 750, "maxPayoutCents": 50_000}
        ]
    if com_doc:
        dados["referenceMaterial"] = [{"name": "Brief", "url": DOC_URL}]
    return dados


def html_queries(pares) -> str:
    scripts = []
    for chave, data in pares:
        consulta = {
            "queryKey": [chave, {"campaignId": data.get("id", "")}],
            "state": {"data": data, "status": "success"},
        }
        corpo = json.dumps(consulta, ensure_ascii=False, separators=(",", ":"))
        scripts.append(f'<script type="application/json">{corpo}</script>')
    return "<html><body>" + "".join(scripts) + "</body></html>"


class Relogio:
    def __init__(self, moment=AGORA):
        self.moment = moment

    def __call__(self):
        return self.moment

    def avancar(self, **kw):
        self.moment = self.moment + timedelta(**kw)


API_DISCOVER = "https://contentrewards.com/api/campaign/campaigns/discover/search"


class FakeProvider:
    """BrowserProvider offline por URL: discover + API de busca + detalhes."""

    def __init__(self, *, discover_html="", discover_links=None, paginas=None,
                 api_results=None, api_erro=None):
        self._discover = (discover_html, "Discover\nCampaigns\nPodcast", list(discover_links or []))
        self._paginas = dict(paginas or {})
        self._api_results = api_results
        self._api_erro = api_erro
        self.navigated: list[str] = []
        self.fetch_calls: list[tuple[str, object]] = []

    def fetch_json(self, url, payload=None):
        self.fetch_calls.append((url, payload))
        if self._api_erro is not None:
            raise self._api_erro
        if self._api_results is None:
            raise RuntimeError("fetch_json fake sem resultados configurados")
        return {"data": {"results": self._api_results, "alternatives": [],
                         "intent": {}, "snapshotAt": "2026-12-14T00:00:00Z"}}

    def _atual(self):
        url = self.navigated[-1] if self.navigated else ""
        if "/c/discover" in url:
            return self._discover
        if url not in self._paginas:
            raise RuntimeError(f"página fake ausente: {url}")
        return self._paginas[url]

    def navigate(self, url: str, *, timeout_ms: int = 30_000) -> None:
        self.navigated.append(url)

    def inner_text(self, selector: str = "body") -> str:
        return self._atual()[1]

    def links(self, selector: str = "a") -> list[dict[str, str]]:
        return [dict(link) for link in self._atual()[2]]

    def wait_for(self, selector: str, *, timeout_ms: int = 30_000) -> None:
        return None

    def wait_for_text(self, text, *, timeout_ms: int = 30_000) -> None:
        candidatos = (text,) if isinstance(text, str) else tuple(text)
        if not any(c in self._atual()[1] for c in candidatos):
            raise TimeoutError(f"texto não apareceu: {text}")

    def html(self, selector: str = "body") -> str:
        return self._atual()[0]


class FakeFetcher:
    """Fetcher offline por URL exata; bytes conhecidos, chamadas registradas."""

    def __init__(self, rotas=None):
        self._rotas = dict(rotas or {})
        self.chamadas: list[str] = []

    def get(self, url, *, headers=None, timeout_s: int = 30) -> FetchResponse:
        self.chamadas.append(url)
        valor = self._rotas.get(url)
        if valor is None:
            return FetchResponse(status=404, body=b"nao encontrado")
        if isinstance(valor, FetchResponse):
            return valor
        if isinstance(valor, str):
            valor = valor.encode("utf-8")
        return FetchResponse(status=200, body=valor)


def pagina_detalhe(dados, *, titulo_texto=None):
    html = html_queries([("campaigns/detail", dados)])
    titulo = titulo_texto or dados.get('name', 'Campanha')
    # Sem orçamento no payload, o texto também não pode inventar o par gasto/total
    # (o parser F2 lê o par da tela como fallback — aqui o cenário é ausência real).
    tem_orcamento = "budget" in (dados.get("configuration") or {})
    linha = "\nBudget\n$1,000 / $5,000" if tem_orcamento else ""
    return (html, f"{titulo}{linha}\n", [])


def link_card(external_id, titulo, *, agrupado=False):
    href = url_canonica(external_id)
    if agrupado:
        href = f"{href}?group&match={MATCH}"
    return {"href": href, "text": titulo}


def montar_provider(cards, detalhes, *, api_erro=None):
    """cards: lista de (id, payload_card, agrupado). detalhes: {id: payload}.

    Por padrão a descoberta vai pela API (resultados com o payload do card);
    `api_erro` força o fallback embedded/link (único caminho com agrupado).
    """
    pares = [("campaigns/discover-card", card[1]) for card in cards]
    links = [link_card(cid, card[1].get("name", ""), agrupado=card[2]) for card in cards
             for cid in [card[0]]]
    paginas = {url_canonica(cid): pagina_detalhe(dados) for cid, dados in detalhes.items()}
    resultados_api = [{"campaign": card[1], "evidence": {}, "unverifiedConstraints": []}
                      for card in cards]
    return FakeProvider(discover_html=html_queries(pares), discover_links=links,
                        paginas=paginas, api_results=resultados_api, api_erro=api_erro)


def fetcher_padrao():
    return FakeFetcher({EXPORT_URL: BRIEF_TEXTO, CAPA_URL: CAPA_BYTES})


def semear_pasta(root: Path, external_id: str, *, titulo="Campanha",
                 restante=100_000, cpm=150, progresso=5000, decisao="candidata",
                 ultimo_ok=None, total=500_000):
    pasta = root / external_id
    (pasta / ".clippia" / "scraper").mkdir(parents=True, exist_ok=True)
    gasto = total - restante
    capturado = ultimo_ok or "2026-12-14T00:00:00-03:00"
    canonica = Campaign(
        source="contentrewards", external_id=external_id, url=url_canonica(external_id),
        title=titulo, captured_at=capturado, agency=Agency(name="Agência Teste"),
        status="active", category="Podcast", participants=10,
        payout=[Payout(platform="instagram", cpm_cents=cpm)],
        budget=Budget(spent_cents=gasto, total_cents=total),
    )
    (pasta / ".clippia" / "scraper" / "atual.json").write_text(
        canonica.to_json(), encoding="utf-8")
    projecao = {
        "schema": "clippia/scraper/campaign/1",
        "external_id": external_id,
        "title": titulo,
        "url": url_canonica(external_id),
        "status": "active",
        "category": "Podcast",
        "agency": {"name": "Agência Teste", "slug": "", "campaigns_launched": 0},
        "participants": 10,
        "budget": {"spent_cents": gasto, "total_cents": total, "remaining_cents": restante},
        "budget_progress_bps": progresso,
        "cpm_max_rate_cents": cpm,
        "captured_at": ultimo_ok or "2026-12-14T00:00:00-03:00",
    }
    (pasta / "campanha.yaml").write_text(
        "# Gerado: scraper campaign/1 2026-12-14T00:00:00-03:00\n"
        + yaml.safe_dump(projecao, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    (pasta / "decisao.yaml").write_text(
        yaml.safe_dump({"status": decisao, "destino": None, "decided_at": None,
                        "reason": None}, sort_keys=False),
        encoding="utf-8",
    )
    if ultimo_ok:
        historico = pasta / ".clippia" / "scraper" / "historico.jsonl"
        historico.write_text(json.dumps({"captured_at": ultimo_ok}) + "\n", encoding="utf-8")
    return pasta


def arvore_hash(root: Path) -> dict[str, str]:
    out = {}
    if not root.exists():
        return out
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[p.relative_to(root).as_posix()] = hashlib.sha1(p.read_bytes()).hexdigest()
    return out


class ConfigTests(unittest.TestCase):
    def test_arquivo_ausente_usa_defaults_do_7_12_1(self):
        cfg = load_scraper_config(Path("inexistente/scraper.yaml"))
        self.assertEqual(cfg, ScraperConfig())
        self.assertEqual(cfg.searches, ("podcast",))
        self.assertEqual((cfg.cpm_max_min_cents, cfg.budget_remaining_min_cents,
                          cfg.budget_progress_max_bps, cfg.status_in),
                         (100, 50_000, 9000, ("active",)))
        self.assertEqual((cfg.budget_total_min_cents, cfg.budget_total_max_cents),
                         (500_000, 10_000_000))
        self.assertEqual((cfg.max_new_folders_per_run, cfg.max_detail_fetches_per_run,
                          cfg.max_refresh_fetches_per_run, cfg.stale_after_hours),
                         (10, 20, 30, 3))

    def test_settings_do_repo_carregam_e_paths_tem_prateleira(self):
        raiz = Path(__file__).resolve().parents[2]
        cfg = load_scraper_config(raiz / "settings" / "scraper.yaml")
        self.assertEqual(cfg.cpm_max_min_cents, 100)
        self.assertEqual((cfg.budget_total_min_cents, cfg.budget_total_max_cents),
                         (500_000, 10_000_000))
        self.assertEqual(cfg.searches, ("podcast", "gaming", "business"))
        paths = yaml.safe_load((raiz / "settings" / "paths.yaml").read_text(encoding="utf-8"))
        self.assertEqual(paths["roots"]["prateleira"], "data/campaigns")

    def test_validacao_nomeada_tipo_e_faixa(self):
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "scraper.yaml"
            casos = [
                ({"filters": {"cpm_max_min_cents": "cem"}}, "cpm_max_min_cents"),
                ({"filters": {"budget_progress_max_bps": 10001}}, "budget_progress_max_bps"),
                ({"filters": {"budget_remaining_min_cents": -1}}, "budget_remaining_min_cents"),
                ({"filters": {"budget_total_min_cents": -1}}, "filters.budget_total_min_cents"),
                ({"filters": {"budget_total_max_cents": "cem"}}, "filters.budget_total_max_cents"),
                ({"filters": {"budget_total_max_cents": 1.5}}, "filters.budget_total_max_cents"),
                ({"filters": {"budget_total_min_cents": True}}, "filters.budget_total_min_cents"),
                ({"filters": {"budget_total_min_cents": 600_000,
                               "budget_total_max_cents": 500_000}},
                 "filters.budget_total_min_cents"),
                ({"discover": {"searches": [{"sem_term": 1}]}}, "searches"),
                ({"discover": {"max_refresh_fetches_per_run": 1.5}}, "max_refresh_fetches_per_run"),
                ({"tick": {"stale_after_hours": 0}}, "stale_after_hours"),
                ({"schema": "outro/1"}, "schema"),
            ]
            for dados, campo in casos:
                caminho.write_text(yaml.safe_dump(dados), encoding="utf-8")
                with self.assertRaises(ScraperConfigError) as ctx:
                    load_scraper_config(caminho)
                self.assertIn(campo, str(ctx.exception))

    def test_faixa_orcamento_total_zero_valida_e_invalida_nao_toca_arquivo(self):
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "scraper.yaml"
            caminho.write_text(yaml.safe_dump({"filters": {
                "budget_total_min_cents": 0, "budget_total_max_cents": 0}}), encoding="utf-8")
            cfg = load_scraper_config(caminho)
            self.assertEqual((cfg.budget_total_min_cents, cfg.budget_total_max_cents), (0, 0))
            caminho.write_text(yaml.safe_dump({"filters": {
                "budget_total_min_cents": 10, "budget_total_max_cents": 9}}), encoding="utf-8")
            antes = caminho.read_bytes()
            with self.assertRaises(ScraperConfigError) as ctx:
                load_scraper_config(caminho)
            self.assertIn("filters.budget_total_min_cents", str(ctx.exception))
            self.assertEqual(caminho.read_bytes(), antes)  # loader puro: zero escrita


class DiscoverTests(unittest.TestCase):
    def test_todas_as_entradas_casadas_com_links_e_agrupado_sem_numeros(self):
        ryan_card = payload(RYAN, "Ryan Like", cpm=125)
        sean_card = payload(SEAN, "Sean Like", cpm=75)
        g1 = uid(101)
        grupo_card = payload(g1, "Grupo", cpm=999, total=9_999_999, spent=1)
        provider = FakeProvider(
            discover_html=html_queries([
                ("campaigns/discover-card", ryan_card),
                ("campaigns/discover-card", sean_card),
                ("campaigns/discover-card", grupo_card),
            ]),
            discover_links=[
                link_card(RYAN, "Ryan Like"),
                link_card(SEAN, "Sean Like"),
                link_card(g1, "Grupo", agrupado=True),
            ],
        )
        listing = coletar_discover(provider, "podcast")
        self.assertEqual(provider.navigated, [f"{BASE}/c/discover?q=podcast"])
        cards = {c.external_id: c for c in listing.cards}
        self.assertEqual(set(cards), {RYAN, SEAN, g1})
        self.assertEqual(cards[RYAN].cpm_max_rate_cents, 125)
        self.assertEqual(cards[RYAN].budget_remaining_cents, 400_000)
        self.assertEqual(cards[RYAN].budget_progress_bps, 2000)
        self.assertEqual(cards[RYAN].status, "active")
        self.assertEqual(cards[SEAN].cpm_max_rate_cents, 75)
        # agrupado: números do grupo NUNCA viram campos do card
        self.assertTrue(cards[g1].grouped)
        self.assertIsNone(cards[g1].cpm_max_rate_cents)
        self.assertIsNone(cards[g1].budget_total_cents)
        self.assertIn("group_match_divergente", cards[g1].warnings)
        # sem api_results o fake faz fetch_json falhar: caminho embedded é o fallback nomeado
        self.assertIn("discover_fallback_embedded", listing.warnings)

    def test_api_primaria_mapeia_results_pelos_campos_canonicos(self):
        # Shape do recon ao vivo: budgetCents/cpmMaxRateCents no topo, metrics aninhado.
        sean_api = {
            "id": SEAN, "name": "Sean Like", "status": "active",
            "banner": CAPA_URL, "budgetCents": 500_000, "cpmMaxRateCents": 75,
            "cpmMinRateCents": 75,
            "metrics": {"budgetSpentCents": 54_200, "budgetProgressBps": 1084,
                        "creatorCount": 7},
            "organizationName": "Agência", "payoutType": "cpm",
        }
        ryan_api = payload(RYAN, "Ryan Like", cpm=125)
        provider = FakeProvider(api_results=[
            {"campaign": sean_api, "evidence": {}, "unverifiedConstraints": []},
            {"campaign": ryan_api, "evidence": {}, "unverifiedConstraints": []},
            {"sem_campaign": True},
        ])
        listing = coletar_discover(provider, "podcast")
        self.assertEqual(provider.navigated, [f"{BASE}/c/discover?q=podcast"])
        self.assertEqual(len(provider.fetch_calls), 1)
        url_api, corpo = provider.fetch_calls[0]
        self.assertEqual(url_api, API_DISCOVER)
        self.assertEqual(corpo["query"], "podcast")
        self.assertEqual(set(corpo["presets"]),
                         {"categories", "contentTags", "numeric", "payoutTypes", "platforms"})
        cards = {c.external_id: c for c in listing.cards}
        self.assertEqual(set(cards), {RYAN, SEAN})
        self.assertEqual(cards[SEAN].cpm_max_rate_cents, 75)
        self.assertEqual(cards[SEAN].budget_total_cents, 500_000)
        self.assertEqual(cards[SEAN].budget_remaining_cents, 445_800)
        self.assertEqual(cards[SEAN].budget_progress_bps, 1084)
        self.assertEqual(cards[SEAN].status, "active")
        self.assertFalse(cards[SEAN].grouped)
        self.assertIn("discover_resultado_sem_campaign", listing.warnings)

    def test_sem_fetch_json_usa_fallback_embedded(self):
        class SemFetchJson(FakeProvider):
            fetch_json = None

        ryan_card = payload(RYAN, "Ryan Like", cpm=125)
        provider = SemFetchJson(
            discover_html=html_queries([("campaigns/discover-card", ryan_card)]),
            discover_links=[link_card(RYAN, "Ryan Like")],
        )
        listing = coletar_discover(provider, "podcast")
        self.assertEqual([c.external_id for c in listing.cards], [RYAN])
        self.assertIn("discover_fallback_embedded", listing.warnings)

    def test_sem_api_e_sem_cards_embedded_falha_nomeada(self):
        from scraper.sources.discover import DiscoverUnavailable

        provider = FakeProvider(discover_html="<html><body>Discover Campaigns</body></html>",
                                api_erro=RuntimeError("api fora do ar"))
        with self.assertRaises(DiscoverUnavailable) as ctx:
            coletar_discover(provider, "podcast")
        self.assertEqual(ctx.exception.code, "discover_indisponivel")


class MotivoFiltroOrcamentoTotalTests(unittest.TestCase):
    """Faixa $5k–$100k inclusiva, logo após ``budget_missing`` (antes do status)."""

    def campos(self, total, *, spent=100_000, restante=None, **kw):
        if restante is None and total is not None and spent is not None:
            restante = total - spent
        base = dict(
            cpm_max_rate_cents=125, budget_total_cents=total, budget_spent_cents=spent,
            budget_remaining_cents=restante,
            budget_progress_bps=2000, status="active")
        base.update(kw)
        return _Campos(**base)

    def test_fronteiras_inclusivas_e_fora_da_faixa(self):
        cfg = ScraperConfig()
        self.assertEqual((cfg.budget_total_min_cents, cfg.budget_total_max_cents),
                         (500_000, 10_000_000))
        casos = [
            (499_999, "orcamento_total_fora_da_faixa"),
            (500_000, None),          # $5.000 exatos passam
            (10_000_000, None),       # $100.000 exatos passam
            (10_000_001, "orcamento_total_fora_da_faixa"),
        ]
        for total, esperado in casos:
            with self.subTest(total=total):
                self.assertEqual(_motivo_filtro(self.campos(total), cfg), esperado)

    def test_budget_missing_precede_faixa_e_faixa_precede_status(self):
        cfg = ScraperConfig()
        self.assertEqual(_motivo_filtro(self.campos(None), cfg), "budget_missing")
        self.assertEqual(_motivo_filtro(self.campos(0, spent=0), cfg), "budget_missing")
        # total fora da faixa mas gasto ausente: missing continua mandando
        self.assertEqual(_motivo_filtro(self.campos(499_999, spent=None, restante=None), cfg),
                         "budget_missing")
        # total fora da faixa + paused: faixa é checada antes do status
        self.assertEqual(_motivo_filtro(self.campos(499_999, status="paused"), cfg),
                         "orcamento_total_fora_da_faixa")

    def test_cpm_desconhecido_nao_eh_abaixo_do_piso(self):
        """Rodada guillaume P1: payload real sem CPM (None) ou 0 = desconhecido.

        Passa pelos demais filtros (restante/progresso) e só então vira
        ``cpm_desconhecido``; CPM real abaixo do piso continua barrando.
        """
        cfg = ScraperConfig()  # piso CPM default >= 100¢ nos casos abaixo
        self.assertEqual(_motivo_filtro(self.campos(500_000, cpm_max_rate_cents=None), cfg),
                         "cpm_desconhecido")
        self.assertEqual(_motivo_filtro(self.campos(500_000, cpm_max_rate_cents=0), cfg),
                         "cpm_desconhecido")
        self.assertEqual(_motivo_filtro(self.campos(500_000, cpm_max_rate_cents=50), cfg),
                         "cpm_abaixo_piso")
        # CPM 0/ausente força o detalhe (só ele pode provar um CPM)
        self.assertTrue(_faltam_campos(self.campos(500_000, cpm_max_rate_cents=0)))
        self.assertTrue(_faltam_campos(self.campos(500_000, cpm_max_rate_cents=None)))
        self.assertFalse(_faltam_campos(self.campos(500_000, cpm_max_rate_cents=125)))
        # desconhecido não fura a fila: restante baixo continua barrando antes
        self.assertEqual(
            _motivo_filtro(self.campos(500_000, spent=499_000, restante=1_000,
                                       cpm_max_rate_cents=None), cfg),
            "orcamento_restante_baixo")

    def test_faixa_vem_da_config_nao_constante_hardcoded(self):
        cfg = replace(ScraperConfig(), budget_total_min_cents=600_000,
                      budget_total_max_cents=700_000)
        self.assertEqual(_motivo_filtro(self.campos(500_000), cfg),
                         "orcamento_total_fora_da_faixa")
        self.assertIsNone(_motivo_filtro(self.campos(650_000), cfg))
        self.assertEqual(_motivo_filtro(self.campos(750_000), cfg),
                         "orcamento_total_fora_da_faixa")


class TickTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "campaigns"
        self.root.mkdir(parents=True)
        self.relogio = Relogio()

    def rodar(self, provider=None, fetcher=None, config=None, dry_run=False):
        return run_tick(self.root, config or ScraperConfig(),
                        provider=provider, fetcher=fetcher,
                        clock=self.relogio, dry_run=dry_run)

    def test_criacao_de_pasta_completa(self):
        ryan_card = payload(RYAN, "Ryan Like", cpm=125)
        ryan_detalhe = payload(RYAN, "Ryan Like", cpm=125)
        provider = montar_provider([(RYAN, ryan_card, False)], {RYAN: ryan_detalhe})
        resultado = self.rodar(provider=provider, fetcher=fetcher_padrao())
        self.assertEqual(resultado.status, "ok")
        self.assertEqual(resultado.counters["created"], 1)
        pasta = self.root / RYAN
        campanha_yaml = (pasta / "campanha.yaml").read_text(encoding="utf-8")
        self.assertTrue(campanha_yaml.splitlines()[0].startswith("# Gerado:"))
        projecao = yaml.safe_load(campanha_yaml)
        self.assertEqual(projecao["external_id"], RYAN)
        self.assertEqual(projecao["cpm_max_rate_cents"], 125)
        decisao = yaml.safe_load((pasta / "decisao.yaml").read_text(encoding="utf-8"))
        self.assertEqual(decisao["status"], "candidata")
        atual = pasta / ".clippia" / "scraper" / "atual.json"
        self.assertEqual(Campaign.from_json(atual.read_text(encoding="utf-8")).external_id, RYAN)
        historico = (pasta / ".clippia" / "scraper" / "historico.jsonl").read_text(encoding="utf-8")
        self.assertEqual(len(historico.strip().splitlines()), 1)
        self.assertTrue((pasta / "brief.txt").read_text(encoding="utf-8").startswith("Brief público"))
        self.assertEqual((pasta / "capa.png").read_bytes(), CAPA_BYTES)
        indice = yaml.safe_load((self.root / "index.yaml").read_text(encoding="utf-8"))
        self.assertEqual([c["external_id"] for c in indice["campanhas"]], [RYAN])
        self.assertEqual(list(self.root.rglob("*.mp4")), [])

    def test_filtro_com_motivos_sem_pasta(self):
        ids = {nome: uid(200 + i) for i, nome in enumerate(
            ["sean", "restante", "progresso", "status", "sem_orcamento",
             "abaixo_piso_total", "acima_teto_total"])}
        cards, detalhes = [], {}
        specs = [
            ("sean", payload(ids["sean"], "Sean", cpm=75)),
            ("restante", payload(ids["restante"], "Restante", total=500_000, spent=490_000)),
            ("progresso", payload(ids["progresso"], "Progresso", total=1_000_000, spent=950_000)),
            ("status", payload(ids["status"], "Status", status="paused")),
            ("sem_orcamento", payload(ids["sem_orcamento"], "Sem Orcamento", com_orcamento=False)),
            ("abaixo_piso_total", payload(ids["abaixo_piso_total"], "Abaixo", total=499_999)),
            ("acima_teto_total", payload(ids["acima_teto_total"], "Acima", total=10_000_001)),
        ]
        for nome, dados in specs:
            cards.append((ids[nome], dados, False))
            detalhes[ids[nome]] = dados
        provider = montar_provider(cards, detalhes)
        resultado = self.rodar(provider=provider, fetcher=fetcher_padrao())
        self.assertEqual(resultado.counters["created"], 0)
        self.assertEqual(resultado.counters["cpm_abaixo_piso"], 1)
        self.assertEqual(resultado.counters["orcamento_restante_baixo"], 1)
        self.assertEqual(resultado.counters["progresso_alto"], 1)
        self.assertEqual(resultado.counters["status_inativo"], 1)
        self.assertEqual(resultado.counters["budget_missing"], 1)
        self.assertEqual(resultado.counters["orcamento_total_fora_da_faixa"], 2)
        for external_id in ids.values():
            self.assertFalse((self.root / external_id).exists())

    def test_dedupe_tombstone_pula_sem_detalhe_e_ressurreicao_marca(self):
        (self.root / "descartadas.jsonl").write_text(json.dumps({
            "external_id": RYAN, "budget_total_cents": 500_000,
            "ts": "2026-12-01T00:00:00-03:00", "reason": "rejeitada_usuario",
        }) + "\n", encoding="utf-8")
        ryan = payload(RYAN, "Ryan Like", total=500_000)
        provider = montar_provider([(RYAN, ryan, False)], {RYAN: ryan})
        resultado = self.rodar(provider=provider, fetcher=fetcher_padrao())
        self.assertEqual(resultado.counters["skip_tombstone"], 1)
        self.assertEqual(resultado.counters["created"], 0)
        self.assertNotIn(url_canonica(RYAN), provider.navigated)
        # ressurreição: total do card maior que o tombstone
        (self.root / "descartadas.jsonl").write_text(json.dumps({
            "external_id": RYAN, "budget_total_cents": 400_000,
            "ts": "2026-12-01T00:00:00-03:00", "reason": "encerrada_status",
        }) + "\n", encoding="utf-8")
        provider2 = montar_provider([(RYAN, ryan, False)], {RYAN: ryan})
        self.relogio.avancar(hours=1)
        resultado2 = self.rodar(provider=provider2, fetcher=fetcher_padrao())
        self.assertEqual(resultado2.counters["resurrected"], 1)
        projecao = yaml.safe_load((self.root / RYAN / "campanha.yaml").read_text(encoding="utf-8"))
        self.assertEqual(projecao["resurrected_from"], "2026-12-01T00:00:00-03:00")

    def test_promovida_nunca_recria(self):
        (self.root / "promovidas.jsonl").write_text(
            json.dumps({"external_id": RYAN, "destino_relativo": "podcast/x/y",
                        "ts": "2026-12-10T00:00:00-03:00"}) + "\n", encoding="utf-8")
        ryan = payload(RYAN, "Ryan Like")
        provider = montar_provider([(RYAN, ryan, False)], {RYAN: ryan})
        resultado = self.rodar(provider=provider, fetcher=fetcher_padrao())
        self.assertEqual(resultado.counters["skip_promovida"], 1)
        self.assertFalse((self.root / RYAN).exists())
        self.assertNotIn(url_canonica(RYAN), provider.navigated)

    def test_agrupado_exige_detalhe_e_filtra_pelo_detalhe(self):
        gid = uid(301)
        card_grupo_bom = payload(gid, "Agrupado", cpm=999)  # números do grupo: lixo p/ filtro
        detalhe_ruim = payload(gid, "Agrupado", cpm=75)
        falha_api = RuntimeError("api indisponivel no fake")
        provider = montar_provider([(gid, card_grupo_bom, True)], {gid: detalhe_ruim},
                                   api_erro=falha_api)
        resultado = self.rodar(provider=provider, fetcher=fetcher_padrao())
        self.assertIn("discover_fallback_embedded", resultado.warnings)
        self.assertEqual(resultado.counters["group_match_divergente"], 1)
        self.assertEqual(resultado.counters["cpm_abaixo_piso"], 1)
        self.assertEqual(resultado.counters["created"], 0)
        self.assertIn(url_canonica(gid), provider.navigated)
        # detalhe bom ressuscita a decisão: grupo com números péssimos cria pasta
        gid2 = uid(302)
        provider2 = montar_provider(
            [(gid2, payload(gid2, "Agrupado 2", cpm=1, com_orcamento=False), True)],
            {gid2: payload(gid2, "Agrupado 2", cpm=125)},
            api_erro=RuntimeError("api indisponivel no fake"),
        )
        self.relogio.avancar(hours=1)
        resultado2 = self.rodar(provider=provider2, fetcher=fetcher_padrao())
        self.assertEqual(resultado2.counters["created"], 1)
        self.assertTrue((self.root / gid2 / "campanha.yaml").is_file())

    def test_refresh_oldest_first_com_teto_e_fora_aprovada(self):
        rapida = AGORA - timedelta(hours=10)
        ids = [uid(401), uid(402), uid(403)]
        semear_pasta(self.root, ids[0], ultimo_ok="2026-12-13T10:00:00-03:00")
        semear_pasta(self.root, ids[1], ultimo_ok="2026-12-13T20:00:00-03:00")
        semear_pasta(self.root, ids[2], ultimo_ok="2026-12-13T23:00:00-03:00")
        aprovada = uid(404)
        semear_pasta(self.root, aprovada, decisao="aprovada",
                     ultimo_ok="2026-12-12T00:00:00-03:00")
        detalhes = {cid: payload(cid, f"C{cid[:4]}", spent=200_000) for cid in ids + [aprovada]}
        provider = FakeProvider(paginas={
            url_canonica(cid): pagina_detalhe(dados) for cid, dados in detalhes.items()
        })
        cfg = replace(ScraperConfig(), max_refresh_fetches_per_run=2, searches=())
        resultado = self.rodar(provider=provider, fetcher=fetcher_padrao(), config=cfg)
        self.assertEqual(resultado.refreshed, ids[:2])
        self.assertEqual(provider.navigated, [url_canonica(ids[0]), url_canonica(ids[1])])
        historico3 = self.root / ids[2] / ".clippia" / "scraper" / "historico.jsonl"
        self.assertEqual(len(historico3.read_text(encoding="utf-8").strip().splitlines()), 1)
        historico_aprov = self.root / aprovada / ".clippia" / "scraper" / "historico.jsonl"
        self.assertEqual(len(historico_aprov.read_text(encoding="utf-8").strip().splitlines()), 1)
        self.assertEqual(rapida.utcoffset(), FUSO.utcoffset(rapida))

    def test_refresh_nao_filtra_orcamento_total_fora_da_faixa(self):
        # Filtro $5k–$100k é só descoberta/criação: pasta viva abaixo do piso
        # segue refreshada (e não expurgada) pelo detalhe novo.
        cid = uid(405)
        semear_pasta(self.root, cid, total=100_000, restante=90_000,
                     ultimo_ok="2026-12-13T00:00:00-03:00")
        dados = payload(cid, "Refresh Abaixo Piso", total=100_000, spent=10_000)
        provider = FakeProvider(paginas={url_canonica(cid): pagina_detalhe(dados)})
        cfg = replace(ScraperConfig(), searches=())
        resultado = self.rodar(provider=provider, fetcher=fetcher_padrao(), config=cfg)
        self.assertEqual(resultado.refreshed, [cid])
        self.assertEqual(resultado.counters["orcamento_total_fora_da_faixa"], 0)
        self.assertTrue((self.root / cid / "campanha.yaml").is_file())
        atual = json.loads((self.root / cid / ".clippia" / "scraper" / "atual.json")
                           .read_text(encoding="utf-8"))
        self.assertEqual(atual["budget"]["total_cents"], 100_000)

    def test_multiplas_buscas_dedupe_mesmo_card(self):
        ryan = payload(RYAN, "Ryan Like")
        provider = montar_provider([(RYAN, ryan, False)], {RYAN: ryan})
        cfg = replace(ScraperConfig(), searches=("podcast", "gaming", "business"))
        resultado = self.rodar(provider=provider, fetcher=fetcher_padrao(), config=cfg)
        self.assertEqual(resultado.counters["discovered"], 3)
        self.assertEqual(resultado.counters["created"], 1)
        self.assertEqual(resultado.counters["detail_fetches"], 1)
        self.assertEqual(resultado.created, [RYAN])

    def test_lock_fresco_pula_e_lock_velho_assume(self):
        runs = self.root / "runs"
        runs.mkdir()
        lock = runs / ".tick.lock"
        lock.write_text(json.dumps({
            "token": "outro-processo", "run_id": "x",
            "created_at": AGORA.isoformat(timespec="seconds"),
        }), encoding="utf-8")
        antes = arvore_hash(self.root)
        provider = montar_provider([], {})
        resultado = self.rodar(provider=provider, fetcher=fetcher_padrao())
        self.assertEqual(resultado.status, "skipped_locked")
        self.assertEqual(provider.navigated, [])
        depois = arvore_hash(self.root)
        novas = {k: v for k, v in depois.items() if antes.get(k) != v}
        self.assertEqual([k for k in novas if not k.startswith("runs/")], [])
        # lock velho (> teto) é assumido
        velho = AGORA - timedelta(hours=10)
        lock.write_text(json.dumps({
            "token": "processo-morto", "run_id": "y",
            "created_at": velho.isoformat(timespec="seconds"),
        }), encoding="utf-8")
        resultado2 = self.rodar(provider=montar_provider([], {}), fetcher=fetcher_padrao())
        self.assertEqual(resultado2.status, "ok")
        self.assertTrue(resultado2.lock_takeover)
        self.assertFalse(lock.exists())

    def test_sem_sessao_manutencao_local_roda_e_coleta_pula(self):
        pasta = semear_pasta(self.root, RYAN, ultimo_ok="2026-12-13T00:00:00-03:00")
        (pasta / "decisao.yaml").write_text(
            "status: aprovada\ndestino: null\ndecided_at: null\nreason: null\n", encoding="utf-8")
        resultado = self.rodar(provider=None, fetcher=None)
        self.assertEqual(resultado.status, "skipped_browser_unavailable")
        self.assertEqual(resultado.counters["skipped_browser_unavailable"], 1)
        indice = (self.root / "index.yaml").read_text(encoding="utf-8")
        self.assertIn(RYAN, indice)

    def test_dry_run_zero_escrita(self):
        semear_pasta(self.root, SEAN, ultimo_ok="2026-12-13T00:00:00-03:00")
        (self.root / "index.yaml").write_text("# Gerado: scraper\ncampanhas: []\n", encoding="utf-8")
        ryan = payload(RYAN, "Ryan Like")
        provider = montar_provider([(RYAN, ryan, False)], {RYAN: ryan, SEAN: payload(SEAN, "Sean", spent=200_000)})
        antes = arvore_hash(self.root)
        resultado = self.rodar(provider=provider, fetcher=fetcher_padrao(), dry_run=True)
        self.assertEqual(resultado.status, "dry_run")
        self.assertEqual(resultado.counters["created"], 1)
        self.assertEqual(arvore_hash(self.root), antes)
        self.assertFalse((self.root / "runs" / ".tick.lock").exists())

    def test_dois_ticks_sem_duplicar_e_motivos_estaveis(self):
        cfg = replace(ScraperConfig(), max_refresh_fetches_per_run=0)
        ryan = payload(RYAN, "Ryan Like")
        sean = payload(SEAN, "Sean Like", cpm=75)
        provider = montar_provider(
            [(RYAN, ryan, False), (SEAN, sean, False)], {RYAN: ryan, SEAN: sean})
        r1 = self.rodar(provider=provider, fetcher=fetcher_padrao(), config=cfg)
        indice1 = hashlib.sha1((self.root / "index.yaml").read_bytes()).hexdigest()
        self.relogio.avancar(hours=1)
        r2 = self.rodar(provider=provider, fetcher=fetcher_padrao(), config=cfg)
        indice2 = hashlib.sha1((self.root / "index.yaml").read_bytes()).hexdigest()
        self.assertEqual((r1.counters["created"], r1.counters["cpm_abaixo_piso"]), (1, 1))
        self.assertEqual((r2.counters["created"], r2.counters["cpm_abaixo_piso"],
                          r2.counters["skip_existente"]), (0, 1, 1))
        self.assertEqual(indice1, indice2)
        self.assertEqual(list(self.root.rglob("*.mp4")), [])


    def test_lock_com_criacao_futura_distante_e_assumido(self):
        runs = self.root / "runs"
        runs.mkdir()
        futuro = AGORA + timedelta(hours=10)
        (runs / ".tick.lock").write_text(json.dumps({
            "token": "relogio-louco", "run_id": "z",
            "created_at": futuro.isoformat(timespec="seconds"),
        }), encoding="utf-8")
        resultado = self.rodar(provider=None, fetcher=None)
        self.assertTrue(resultado.lock_takeover)
        self.assertEqual(resultado.status, "skipped_browser_unavailable")

    def test_takeover_perdido_para_lock_fresco_simultaneo(self):
        import scraper.tick as tick_mod
        from scraper.vault import _atomic_write as escrita_real

        runs = self.root / "runs"
        runs.mkdir()
        velho = AGORA - timedelta(hours=10)
        lock = runs / ".tick.lock"
        lock.write_text(json.dumps({
            "token": "processo-morto", "run_id": "morto",
            "created_at": velho.isoformat(timespec="seconds"),
        }), encoding="utf-8")

        def gravar_com_corrida(path, dados, *, replace):
            if not replace:
                # concorrente assume primeiro: grava lock fresco e o nosso
                # create-exclusive precisa perder
                concorrente = json.dumps({
                    "token": "concorrente", "run_id": "concorrente",
                    "created_at": AGORA.isoformat(timespec="seconds"),
                }).encode("utf-8")
                escrita_real(path, concorrente, replace=True)
                raise FileExistsError("lock criado pelo concorrente")
            return escrita_real(path, dados, replace=replace)

        with mock.patch.object(tick_mod, "_atomic_write", gravar_com_corrida):
            resultado = self.rodar(provider=None, fetcher=None)
        self.assertEqual(resultado.status, "skipped_locked")
        self.assertFalse(resultado.lock_takeover)
        dono = json.loads(lock.read_text(encoding="utf-8"))
        self.assertEqual(dono["token"], "concorrente")

    def test_tombstone_sem_total_nunca_recria(self):
        casos = [
            (RYAN, {"external_id": RYAN, "ts": "2026-12-01T00:00:00-03:00",
                    "reason": "rejeitada_usuario"}),
            (SEAN, {"external_id": SEAN, "budget_total_cents": "abc",
                    "ts": "2026-12-01T00:00:00-03:00", "reason": "encerrada_status"}),
        ]
        for external_id, linha in casos:
            with self.subTest(external_id=external_id):
                (self.root / "descartadas.jsonl").write_text(
                    json.dumps(linha) + "\n", encoding="utf-8")
                dados = payload(external_id, "Card Bom", total=900_000)
                provider = montar_provider([(external_id, dados, False)],
                                           {external_id: dados})
                resultado = self.rodar(provider=provider, fetcher=fetcher_padrao())
                self.assertEqual(resultado.counters["skip_tombstone"], 1)
                self.assertEqual(resultado.counters["created"], 0)
                self.assertEqual(resultado.counters["resurrected"], 0)
                self.assertFalse((self.root / external_id).exists())
                self.assertNotIn(url_canonica(external_id), provider.navigated)
                self.relogio.avancar(hours=1)

    def test_descoberta_sem_api_e_sem_embedded_falha_nomeada_no_run(self):
        provider = FakeProvider(
            discover_html="<html><body>Discover Campaigns</body></html>",
            api_erro=RuntimeError("api fora do ar"),
        )
        resultado = self.rodar(provider=provider, fetcher=fetcher_padrao())
        self.assertEqual(resultado.counters["discovered"], 0)
        self.assertTrue(any("coleta_falhou:discover:discover_indisponivel" in w
                            for w in resultado.warnings))

    def test_persistencia_que_falha_nao_deixa_pasta_parcial(self):
        from scraper.vault import SnapshotVault

        ryan = payload(RYAN, "Ryan Like")
        provider = montar_provider([(RYAN, ryan, False)], {RYAN: ryan})
        with mock.patch.object(SnapshotVault, "write_snapshot",
                               side_effect=OSError("disco cheio simulado")):
            resultado = self.rodar(provider=provider, fetcher=fetcher_padrao())
        self.assertEqual(resultado.counters["created"], 0)
        self.assertEqual(resultado.counters["coleta_falhou"], 1)
        self.assertFalse((self.root / RYAN).exists())

    def test_refresh_com_persistencia_falha_mantem_ultimo_estado_bom(self):
        from scraper.vault import SnapshotVault

        pasta = semear_pasta(self.root, SEAN, ultimo_ok="2026-12-13T00:00:00-03:00")
        atual = pasta / ".clippia" / "scraper" / "atual.json"
        antes = atual.read_bytes()
        provider = FakeProvider(paginas={url_canonica(SEAN): pagina_detalhe(payload(SEAN, "Sean"))})
        cfg = replace(ScraperConfig(), searches=())
        with mock.patch.object(SnapshotVault, "write_snapshot",
                               side_effect=OSError("disco cheio simulado")):
            resultado = self.rodar(provider=provider, fetcher=fetcher_padrao(), config=cfg)
        self.assertEqual(resultado.counters["refresh_failed"], 1)
        self.assertEqual(atual.read_bytes(), antes)

    def test_refresh_com_decisao_yaml_diretorio_vira_warning_nomeado(self):
        # Hardening F2 round 3 (2): ``garantir_decisao`` agora levanta
        # ``ShelfError decisao_ilegivel`` quando ``decisao.yaml`` é um
        # diretório (antes: ``PermissionError`` cru na escrita). No tick
        # esse caminho já é limpo — ``_persistir_coleta`` é chamado sob
        # ``except Exception`` e ``_codigo`` nomeia o ``code``: vira
        # warning ``coleta_falhou:<id>:decisao_ilegivel``, sem subir cru.
        pasta = semear_pasta(self.root, SEAN, ultimo_ok="2026-12-13T00:00:00-03:00")
        (pasta / "decisao.yaml").unlink()
        (pasta / "decisao.yaml").mkdir()
        provider = FakeProvider(paginas={url_canonica(SEAN): pagina_detalhe(payload(SEAN, "Sean"))})
        cfg = replace(ScraperConfig(), searches=())
        resultado = self.rodar(provider=provider, fetcher=fetcher_padrao(), config=cfg)
        self.assertEqual(resultado.counters["refresh_failed"], 1)
        self.assertIn(f"coleta_falhou:{SEAN}:decisao_ilegivel", resultado.warnings)
        self.assertTrue((pasta / "decisao.yaml").is_dir())
        self.assertEqual(list((pasta / "decisao.yaml").iterdir()), [])


class ShelfEIndiceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "campaigns"
        self.root.mkdir(parents=True)

    def test_indice_ordenado_stale_e_idempotente(self):
        from scraper.writers.index import write_index

        cand_alta, cand_baixa = uid(501), uid(502)
        aprovada, rejeitada = uid(503), uid(504)
        sem_historico = uid(505)
        semear_pasta(self.root, cand_baixa, restante=60_000, ultimo_ok="2026-12-14T01:00:00-03:00")
        semear_pasta(self.root, cand_alta, restante=300_000, ultimo_ok="2026-12-14T01:00:00-03:00")
        semear_pasta(self.root, aprovada, restante=999_000, decisao="aprovada",
                     ultimo_ok="2026-12-14T01:00:00-03:00")
        semear_pasta(self.root, rejeitada, restante=999_000, decisao="rejeitada",
                     ultimo_ok="2026-12-10T01:00:00-03:00")
        semear_pasta(self.root, sem_historico, restante=200_000)
        r1 = run_tick(self.root, ScraperConfig(), provider=None, clock=Relogio())
        self.assertEqual(r1.status, "skipped_browser_unavailable")
        bytes1 = (self.root / "index.yaml").read_bytes()
        r2 = write_index(self.root, stale_after_hours=3, now=AGORA)
        self.assertFalse(r2.changed)
        self.assertEqual((self.root / "index.yaml").read_bytes(), bytes1)
        indice = yaml.safe_load(bytes1.decode("utf-8"))
        ordem = [c["external_id"] for c in indice["campanhas"]]
        # F11: rejeitada é expurgada na manutenção local do tick (sai do índice);
        # a ordem histórica das demais (candidatas -> aprovada) fica pinada.
        self.assertEqual(ordem, [cand_alta, sem_historico, cand_baixa, aprovada])
        self.assertFalse((self.root / rejeitada).exists())
        self.assertIn(rejeitada, (self.root / "descartadas.jsonl").read_text(encoding="utf-8"))
        por_id = {c["external_id"]: c for c in indice["campanhas"]}
        self.assertTrue(por_id[sem_historico]["stale"])
        self.assertFalse(por_id[cand_alta]["stale"])
        self.assertTrue(por_id[aprovada]["pronta_para_promover"])
        self.assertEqual(por_id[cand_alta]["cpm_max_cents"], 150)
        self.assertEqual(por_id[cand_alta]["decision"], "candidata")

    def test_pasta_quebrada_warning_fora_do_indice(self):
        quebrada = self.root / uid(601)
        quebrada.mkdir(parents=True)
        (quebrada / "campanha.yaml").write_text("external_id: [não fecha\n", encoding="utf-8")
        resultado = run_tick(self.root, ScraperConfig(), provider=None, clock=Relogio())
        self.assertTrue(any("pasta_quebrada" in w for w in resultado.warnings))
        indice = (self.root / "index.yaml").read_text(encoding="utf-8")
        self.assertNotIn(uid(601), indice)

    def test_atual_ilegivel_e_pasta_quebrada_fora_do_indice(self):
        pasta = semear_pasta(self.root, RYAN, ultimo_ok="2026-12-13T00:00:00-03:00")
        (pasta / ".clippia" / "scraper" / "atual.json").write_text("{quebrado", encoding="utf-8")
        resultado = run_tick(self.root, ScraperConfig(), provider=None, clock=Relogio())
        self.assertTrue(any(f"pasta_quebrada:{RYAN}:atual_ilegivel" in w
                            for w in resultado.warnings))
        self.assertNotIn(RYAN, (self.root / "index.yaml").read_text(encoding="utf-8"))

    def test_projecao_editada_indice_usa_atual_e_manutencao_regenera(self):
        pasta = semear_pasta(self.root, RYAN, titulo="Título Do Atual",
                             restante=123_456, ultimo_ok="2026-12-13T00:00:00-03:00")
        projecao_path = pasta / "campanha.yaml"
        editada = yaml.safe_load(projecao_path.read_text(encoding="utf-8"))
        editada["title"] = "Título Falso Editado"
        editada["cpm_max_rate_cents"] = 999
        editada["budget"]["remaining_cents"] = 999_999
        projecao_path.write_text(yaml.safe_dump(editada, allow_unicode=True), encoding="utf-8")
        resultado = run_tick(self.root, ScraperConfig(), provider=None, clock=Relogio())
        self.assertEqual(resultado.status, "skipped_browser_unavailable")
        indice = yaml.safe_load((self.root / "index.yaml").read_text(encoding="utf-8"))
        entrada = indice["campanhas"][0]
        self.assertEqual(entrada["title"], "Título Do Atual")
        self.assertEqual(entrada["budget_remaining_cents"], 123_456)
        self.assertEqual(entrada["cpm_max_cents"], 150)
        regenerada = yaml.safe_load(projecao_path.read_text(encoding="utf-8"))
        self.assertEqual(regenerada["title"], "Título Do Atual")
        self.assertEqual(regenerada["budget"]["remaining_cents"], 123_456)

    def test_decisao_nunca_sobrescrita_e_id_patologico_recusado(self):
        from scraper.shelf import ShelfError, garantir_decisao, validar_external_id

        pasta = semear_pasta(self.root, RYAN)
        custom = "status: aprovada\ndestino: null\ndecided_at: null\nreason: uso meu\n"
        (pasta / "decisao.yaml").write_text(custom, encoding="utf-8")
        resultado = garantir_decisao(pasta)
        self.assertFalse(resultado.created)
        self.assertEqual((pasta / "decisao.yaml").read_text(encoding="utf-8"), custom)
        for patologico in ("../fora", "a/b", "..", "", "a\\b"):
            with self.assertRaises(ShelfError):
                validar_external_id(patologico)


class CliTickTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "campaigns"
        self.root.mkdir(parents=True)

    def test_registro_do_subcomando_tick(self):
        from cli.main import build_parser

        args = build_parser().parse_args(["scraper", "tick", "--dry-run"])
        self.assertEqual(args.scraper_cmd, "tick")
        self.assertTrue(args.dry_run)
        self.assertTrue(callable(args.fn))

    def test_cmd_tick_sem_provider_so_faz_parte_local(self):
        from factories.scraper import cli

        semear_pasta(self.root, RYAN, ultimo_ok="2026-12-13T00:00:00-03:00")
        args = SimpleNamespace(dry_run=False)
        saida = io.StringIO()
        with redirect_stdout(saida):
            # F1: sem injeção, o caminho normal tentaria o Edge real (CDP);
            # costura de teste devolve None = degradação pré-F1 preservada.
            retorno = cli.cmd_tick(args, shelf_root=self.root, clock=Relogio(),
                                   provider_factory=lambda config: None)
        self.assertEqual(retorno["status"], "skipped_browser_unavailable")
        self.assertIn("tick", saida.getvalue())
        self.assertTrue((self.root / "index.yaml").is_file())

    def test_cmd_tick_com_provider_fake_cria_pasta(self):
        from factories.scraper import cli

        ryan = payload(RYAN, "Ryan Like")
        provider = montar_provider([(RYAN, ryan, False)], {RYAN: ryan})
        args = SimpleNamespace(dry_run=False)
        saida = io.StringIO()
        with redirect_stdout(saida):
            retorno = cli.cmd_tick(args, shelf_root=self.root, clock=Relogio(),
                                   provider=provider, fetcher=fetcher_padrao())
        self.assertEqual(retorno["status"], "ok")
        self.assertTrue((self.root / RYAN / "campanha.yaml").is_file())

    def test_cmd_tick_resumo_humano_mostra_orcamento_total_fora_da_faixa(self):
        # Fix round 1: o resumo humano lista os mesmos motivos do JSON do run.
        from factories.scraper import cli

        ryan = payload(RYAN, "Ryan Like", total=499_999)
        provider = montar_provider([(RYAN, ryan, False)], {RYAN: ryan})
        args = SimpleNamespace(dry_run=False)
        saida = io.StringIO()
        with redirect_stdout(saida):
            retorno = cli.cmd_tick(args, shelf_root=self.root, clock=Relogio(),
                                   provider=provider, fetcher=fetcher_padrao())
        self.assertEqual(retorno["counters"]["orcamento_total_fora_da_faixa"], 1)
        self.assertIn("orcamento_total_fora_da_faixa=1", saida.getvalue())
        self.assertFalse((self.root / RYAN).exists())


if __name__ == "__main__":
    unittest.main()
