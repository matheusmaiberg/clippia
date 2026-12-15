"""F2: ContentRewardsCollector sobre BrowserProvider fake + vault real em temp."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.models import Campaign  # noqa: E402
from scraper.sources.contentrewards import (  # noqa: E402
    CollectionError,
    ContentRewardsCollector,
    DiscoverCard,
)
from scraper.vault import SnapshotVault  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden" / "scraper"
RYAN_ID = "0c325871-d6b5-48e5-a19b-1f8f75a4839c"
SEAN_ID = "4ea59b0e-dce1-4e30-bec6-f80164410c89"
RYAN_URL = f"https://contentrewards.com/c/campaigns/{RYAN_ID}"
SEAN_URL = f"https://contentrewards.com/c/campaigns/{SEAN_ID}"
FUSO = timezone(timedelta(hours=-3))
MATCH_ID = "9c1e5a0e-0000-4000-8000-000000000001"

# Amostras de innerText derivadas das fixtures golden (seed Ryan / yaml Sean).
INNER_PT = (
    "Theinsidedeal X Ryan Serhant Clipping\nClipUp Official\nBusiness Podcast\n"
    "Lançada há 1 semana\nOrçamento\n$3.362 / $5.000\nAté $1,25 por 1K\n"
    "Caption must include #TheInsideDeal, #SamSchneider\n"
)
INNER_EN = (
    "$5,000 Double Coverage x Sean O'Malley\nReach\nBudget\n$542 / $5,000\n"
    "Launched 3 days ago\nCaption must include #DoubleCoverage\n"
)


def load_queries(name: str) -> dict:
    return json.loads((GOLDEN / name).read_text(encoding="utf-8"))["queries"]


def html_from_queries(queries: dict, campaign_id: str, *, escaped: bool) -> str:
    scripts = []
    for key, data in queries.items():
        query = {
            "queryKey": [key, {"campaignId": campaign_id}],
            "state": {"data": data, "status": "success"},
        }
        payload = json.dumps(query, ensure_ascii=False, separators=(",", ":"))
        if escaped:
            scripts.append(
                f"<script>self.__next_f.push([1,{json.dumps(payload, ensure_ascii=False)}])</script>"
            )
        else:
            scripts.append(f'<script type="application/json">{payload}</script>')
    return "<html><body>" + "".join(scripts) + "</body></html>"


class FakeProvider:
    """BrowserProvider offline: serve HTML/texto/links fixos e registra chamadas.

    ``html_seq`` serve snapshots em sequência (o último repete): modela o
    payload RSC entrando no HTML DEPOIS do wait_for_text (smoke 2026-12-15).
    """

    def __init__(self, *, html: str = "", text: str = "", links=None, html_seq=None,
                 api_detalhe=None, api_erro=None):
        self._html = html
        self._seq = list(html_seq or [])
        self._text = text
        self._links = list(links or [])
        # Fonte real do detalhe (recon 2026-12-15): GET da API via fetch_json.
        # Sem fixture configurada, levanta como um provider sem a rota — o
        # collector cai para o embedded como antes (testes F2 intactos).
        self._api_detalhe = api_detalhe
        self._api_erro = api_erro
        self.navigated: list[str] = []
        self.text_waits: list = []
        self.html_calls = 0
        self.fetch_calls: list[tuple[str, object]] = []

    def fetch_json(self, url, payload=None):
        self.fetch_calls.append((url, payload))
        if self._api_erro is not None:
            raise self._api_erro
        if self._api_detalhe is None:
            raise RuntimeError("fetch_json fake sem detalhe configurado")
        return self._api_detalhe

    def navigate(self, url: str, *, timeout_ms: int = 30_000) -> None:
        self.navigated.append(url)

    def inner_text(self, selector: str = "body") -> str:
        return self._text

    def links(self, selector: str = "a") -> list[dict[str, str]]:
        return [dict(link) for link in self._links]

    def wait_for(self, selector: str, *, timeout_ms: int = 30_000) -> None:
        if selector == "body" and not self._text and not self._html:
            raise TimeoutError("body ausente")

    def wait_for_text(self, text, *, timeout_ms: int = 30_000) -> None:
        self.text_waits.append(text)
        candidates = (text,) if isinstance(text, str) else tuple(text)
        if not any(candidate in self._text for candidate in candidates):
            raise TimeoutError(f"texto não apareceu: {text}")

    def html(self, selector: str = "body") -> str:
        self.html_calls += 1
        if self._seq:
            return self._seq[min(self.html_calls - 1, len(self._seq) - 1)]
        return self._html


class RelogioMono:
    """monotonic/sleep falsos: o relógio só anda pelo sleep pedido (sem sono real)."""

    def __init__(self):
        self.agora = 0.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.agora

    def sleep(self, segundos: float) -> None:
        self.sleeps.append(segundos)
        self.agora += segundos


class Locator:
    def __init__(self, root: Path):
        self.root = root

    def locate(self, reference: str) -> Path:
        return self.root


def make_collector(provider, root: Path, captured: str = "2026-12-14T02:11:14-03:00", **kw):
    vault = SnapshotVault(Locator(root))
    moment = datetime.fromisoformat(captured)
    collector = ContentRewardsCollector(provider, vault, clock=lambda: moment, **kw)
    return collector, vault


class CollectTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "campanha"

    def test_ryan_html_escapado_grava_snapshot_e_atual(self):
        seed = json.loads((GOLDEN / "2026-12-14T004311_0c325871.json").read_text(encoding="utf-8"))
        provider = FakeProvider(
            html=html_from_queries(load_queries("2026-12-14T021114_queries.json"), RYAN_ID, escaped=True),
            text=INNER_PT,
            links=seed["links"],
        )
        collector, vault = make_collector(provider, self.root)
        result = collector.collect("ryan-serhant", RYAN_URL)

        self.assertEqual(provider.navigated, [RYAN_URL])
        campaign = result.campaign
        self.assertEqual((campaign.budget.spent_cents, campaign.budget.total_cents), (336230, 500000))
        self.assertEqual(campaign.participants, 120)
        ig = {row.platform: row for row in campaign.payout}["instagram"]
        self.assertEqual(ig.cpm_cents, 125)
        self.assertEqual(ig.by_country[0].tier, "Tier 1")
        self.assertEqual(campaign.briefing.caption_hashtags, ["TheInsideDeal", "SamSchneider"])
        self.assertIn("locale_ptbr", result.warnings)
        self.assertEqual(result.budget_progress_bps, 6725)
        self.assertEqual(result.cpm_max_rate_cents, 125)

        self.assertEqual(result.snapshot_ref, ".clippia/scraper/snapshots/2026-12-14T021114_0c325871.json")
        self.assertTrue(result.snapshot_path.exists())
        snapshot = json.loads(result.snapshot_path.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["queries"]["campaigns/detail"][0]["configuration"]["budget"], 500000)
        self.assertNotIn("ouid", result.snapshot_path.read_text(encoding="utf-8"))
        atual = vault.root("ryan-serhant") / "atual.json"
        self.assertTrue(atual.exists())
        self.assertEqual(Campaign.from_json(atual.read_text(encoding="utf-8")), campaign)
        historico = vault.root("ryan-serhant") / "historico.jsonl"
        self.assertEqual(len(historico.read_text(encoding="utf-8").splitlines()), 1)

    def test_sean_html_cru_por_id_e_links_de_capa_e_material(self):
        links = [
            {
                "href": "https://crusercontent.com/fe520411-733d-5812-a383-b56f9575d049/campaigns/thumbnails/adc319ba-166c-4b49-96d0-c95b543bd678.webp",
                "text": "Capa",
            },
            {
                "href": "https://crusercontent.com/organizations/fe520411-733d-5812-a383-b56f9575d049/campaigns/references/images/9d44d651-ceef-40e7-996e-755a39229e61.webp",
                "text": "DC PNG.png",
            },
            {"href": "https://reachclipping.com/SeanOMalley", "text": "Rules & Requirements (Reach)"},
        ]
        provider = FakeProvider(
            html=html_from_queries(load_queries("sean-2026-12-14T040546_queries.json"), SEAN_ID, escaped=False),
            text=INNER_EN,
            links=links,
        )
        collector, _ = make_collector(provider, self.root, captured="2026-12-14T04:05:46-03:00")
        result = collector.collect("sean-omalley", SEAN_ID)

        self.assertEqual(provider.navigated, [SEAN_URL])
        self.assertIn(("Orçamento", "Budget"), provider.text_waits)  # qualquer-um pt/en
        payout = {row.platform: row for row in result.campaign.payout}
        self.assertEqual(list(payout), ["tiktok", "instagram", "youtube", "x"])
        for row in payout.values():
            self.assertEqual((row.cpm_cents, row.min_clip_cents), (75, 750))
        summary = result.submissions_summary
        self.assertIsNotNone(summary)
        self.assertEqual((summary.submission_count, summary.approved_count), (7, 0))
        self.assertTrue(result.campaign.cover.url.endswith("thumbnails/adc319ba-166c-4b49-96d0-c95b543bd678.webp"))
        self.assertEqual([m.title for m in result.campaign.materials], ["DC PNG.png"])
        self.assertNotIn("locale_ptbr", result.warnings)

    def test_url_group_match_navega_url_canonica_e_avisa(self):
        provider = FakeProvider(
            html=html_from_queries(load_queries("2026-12-14T021114_queries.json"), RYAN_ID, escaped=True),
            text=INNER_PT,
        )
        collector, _ = make_collector(provider, self.root)
        result = collector.collect("ryan-serhant", f"{RYAN_URL}?group&match={MATCH_ID}")
        self.assertEqual(provider.navigated, [RYAN_URL])
        self.assertEqual(result.campaign.external_id, RYAN_ID)
        self.assertIn("group_match_divergente", result.warnings)

    def test_payload_ausente_nao_sobrescreve_atual(self):
        # Fix round 1 (Important 2): a preservação de um atual.json BOM é a
        # constraint load-bearing — pré-popular com coleta boa real e pinar
        # o hash intacto após o payload_ausente (não só ausência em tmp novo).
        good = FakeProvider(
            html=html_from_queries(load_queries("2026-12-14T021114_queries.json"), RYAN_ID, escaped=True),
            text=INNER_PT,
        )
        collector, vault = make_collector(good, self.root)
        collector.collect("ryan-serhant", RYAN_URL)
        atual = vault.root("ryan-serhant") / "atual.json"
        before_hash = hashlib.sha1(atual.read_bytes()).hexdigest()
        snapshots_before = sorted((vault.root("ryan-serhant") / "snapshots").glob("*.json"))
        self.assertEqual(len(snapshots_before), 1)

        bad = FakeProvider(
            html="<html><body>Orçamento budgetCents sem payload estruturado</body></html>",
            text="Orçamento",
        )
        relogio = RelogioMono()
        collector2, _ = make_collector(
            bad, self.root, captured="2026-12-14T03:00:00-03:00",
            timeout_ms=700, monotonic=relogio, sleep=relogio.sleep,
        )
        with self.assertRaises(CollectionError) as ctx:
            collector2.collect("ryan-serhant", RYAN_URL)
        self.assertEqual(ctx.exception.code, "payload_ausente")
        # Diagnóstico só nomes/contagens: sem o texto cru do HTML.
        self.assertIn("anchors_queryKey=0", str(ctx.exception))
        self.assertNotIn("sem payload estruturado", str(ctx.exception))
        self.assertEqual(hashlib.sha1(atual.read_bytes()).hexdigest(), before_hash)
        self.assertEqual(
            sorted((vault.root("ryan-serhant") / "snapshots").glob("*.json")), snapshots_before
        )

    def test_pagina_en_budget_atinge_condicao_sem_probe(self):
        # Fix round 1 (Important 3): página en satisfaz a espera por "Budget"
        # na primeira chamada — sem timeout pt-BR nem probe extra de HTML.
        provider = FakeProvider(
            html=html_from_queries(load_queries("sean-2026-12-14T040546_queries.json"), SEAN_ID, escaped=False),
            text=INNER_EN,  # tem "Budget", não tem "Orçamento"
        )
        collector, _ = make_collector(provider, self.root, captured="2026-12-14T04:05:46-03:00")
        result = collector.collect("sean-omalley", SEAN_ID)
        self.assertEqual(provider.text_waits, [("Orçamento", "Budget")])
        self.assertEqual(provider.html_calls, 1)  # só a leitura do documento, sem probe
        self.assertEqual(result.campaign.external_id, SEAN_ID)

    def test_links_com_ouid_sao_sanitizados_antes_do_snapshot(self):
        seed = json.loads((GOLDEN / "2026-12-14T004311_0c325871.json").read_text(encoding="utf-8"))
        links = seed["links"] + [
            {"href": "https://crusercontent.com/org/img.webp?ouid=viewer-secret-123", "text": "Img"}
        ]
        provider = FakeProvider(
            html=html_from_queries(load_queries("2026-12-14T021114_queries.json"), RYAN_ID, escaped=True),
            text=INNER_PT,
            links=links,
        )
        collector, _ = make_collector(provider, self.root)
        result = collector.collect("ryan-serhant", RYAN_URL)
        snapshot_text = result.snapshot_path.read_text(encoding="utf-8")
        self.assertNotIn("viewer-secret-123", snapshot_text)
        self.assertNotIn("ouid=", snapshot_text)
        self.assertIn("https://crusercontent.com/org/img.webp", [m.url for m in result.campaign.materials])

    def test_sem_condicao_nem_payload_falha_nomeada_sem_escrever(self):
        # (d) sessão/bot segue nomeado ANTES do poll: probe único de HTML,
        # nenhum sleep de poll, nenhuma escrita.
        relogio = RelogioMono()
        provider = FakeProvider(html="<html><body>Entrar</body></html>", text="Entrar")
        collector, vault = make_collector(
            provider, self.root, timeout_ms=700, monotonic=relogio, sleep=relogio.sleep)
        with self.assertRaises(CollectionError) as ctx:
            collector.collect("ryan-serhant", RYAN_URL)
        self.assertEqual(ctx.exception.code, "condicao_nao_atingida")
        self.assertEqual(provider.html_calls, 1)  # só o probe
        self.assertEqual(relogio.sleeps, [])
        self.assertFalse((vault.root("ryan-serhant") / "atual.json").exists())

    def test_payload_so_na_terceira_captura_coleta_ok(self):
        # (a) o texto passa na hora, mas o payload só entra na 3ª leitura
        # do HTML: o poll acha sem declarar payload_ausente.
        relogio = RelogioMono()
        bom = html_from_queries(load_queries("2026-12-14T021114_queries.json"), RYAN_ID, escaped=True)
        vazio = "<html><body>Orçamento $3.362 / $5.000</body></html>"
        provider = FakeProvider(html_seq=[vazio, vazio, bom], text=INNER_PT)
        collector, _ = make_collector(
            provider, self.root, timeout_ms=5_000, monotonic=relogio, sleep=relogio.sleep)
        result = collector.collect("ryan-serhant", RYAN_URL)
        self.assertEqual(result.campaign.external_id, RYAN_ID)
        self.assertEqual(provider.html_calls, 3)
        self.assertEqual(len(relogio.sleeps), 2)

    def test_payload_vazio_nao_para_poll_e_so_vazio_da_payload_ausente(self):
        # Stub RSC {"data": {}} nas duas chaves -> [{}] não é payload: o
        # poll não para no vazio (sucessão no real na 3ª leitura) e, se só
        # o vazio aparecer, payload_ausente após o deadline como hoje
        # (sem sobrescrever o atual bom — ruling F2).
        relogio = RelogioMono()
        bom = html_from_queries(load_queries("2026-12-14T021114_queries.json"), RYAN_ID, escaped=True)
        vazio = html_from_queries(
            {"campaigns/detail": {}, "campaigns/discover-card": {}}, RYAN_ID, escaped=True
        )
        provider = FakeProvider(html_seq=[vazio, vazio, bom], text=INNER_PT)
        collector, vault = make_collector(
            provider, self.root, timeout_ms=5_000, monotonic=relogio, sleep=relogio.sleep)
        result = collector.collect("ryan-serhant", RYAN_URL)
        self.assertEqual(result.campaign.external_id, RYAN_ID)
        self.assertEqual(provider.html_calls, 3)
        self.assertEqual(len(relogio.sleeps), 2)

        atual = vault.root("ryan-serhant") / "atual.json"
        before_hash = hashlib.sha1(atual.read_bytes()).hexdigest()
        relogio2 = RelogioMono()
        so_vazio = FakeProvider(html=vazio, text=INNER_PT)
        collector2, _ = make_collector(
            so_vazio, self.root, captured="2026-12-14T03:00:00-03:00",
            timeout_ms=700, monotonic=relogio2, sleep=relogio2.sleep)
        with self.assertRaises(CollectionError) as ctx:
            collector2.collect("ryan-serhant", RYAN_URL)
        self.assertEqual(ctx.exception.code, "payload_ausente")
        self.assertEqual(len(relogio2.sleeps), 2)  # 0ms -> 350 -> 700: estourou
        self.assertEqual(hashlib.sha1(atual.read_bytes()).hexdigest(), before_hash)

    def test_payload_nunca_aparece_falha_com_diagnostico_apos_deadline(self):
        # (b) nunca aparece: payload_ausente após o deadline (relógio falso,
        # 700ms), com contagens/warnings — e sem segredo/HTML cru na mensagem.
        relogio = RelogioMono()
        sem_data = (
            '<html><body>Orçamento ouid=viewer-secret-123'
            '<script>{"queryKey":["campaigns/detail",{}],"state":{}}</script>'
            "</body></html>"
        )
        provider = FakeProvider(html=sem_data, text=INNER_PT)
        collector, vault = make_collector(
            provider, self.root, timeout_ms=700, monotonic=relogio, sleep=relogio.sleep)
        with self.assertRaises(CollectionError) as ctx:
            collector.collect("ryan-serhant", RYAN_URL)
        exc = ctx.exception
        self.assertEqual(exc.code, "payload_ausente")
        self.assertIn("anchors_queryKey=1", exc.diagnostic)
        self.assertIn("campaigns/detail", exc.diagnostic)
        self.assertIn("query_sem_data", exc.diagnostic)
        self.assertIn(exc.diagnostic, str(exc))
        self.assertNotIn("viewer-secret-123", str(exc))
        self.assertNotIn("viewer-secret-123", exc.diagnostic)
        self.assertEqual(len(relogio.sleeps), 2)  # 0ms -> 350 -> 700: estourou
        self.assertFalse((vault.root("ryan-serhant") / "atual.json").exists())

    def _resposta_api_detalhe_ryan(self):
        # Formato NOVO descoberto no recon (sintético: fixture golden Ryan
        # embrulhada no envelope {success, data} da API — nada cru da sessão).
        detalhe = load_queries("2026-12-14T021114_queries.json")["campaigns/detail"]
        return {"success": True, "data": detalhe}

    def test_detalhe_via_api_quando_embedded_so_tem_companheiras(self):
        # Recon 2026-12-15: o HTML dos ids falhos só traz queries companheiras
        # (sem detail/card embutido); o detalhe parseável vem da API. Sucesso
        # via API com UMA leitura de HTML (companheiras), sem poll.
        companheiras = html_from_queries(
            {"campaign-intake/status": {"joined": False},
             "campaign-disclaimer": {"text": "Aviso"}},
            RYAN_ID, escaped=True)
        provider = FakeProvider(
            html=companheiras, text=INNER_PT,
            api_detalhe=self._resposta_api_detalhe_ryan())
        collector, vault = make_collector(provider, self.root)
        result = collector.collect("ryan-serhant", RYAN_URL)

        self.assertEqual(
            provider.fetch_calls,
            [(f"https://contentrewards.com/api/campaign/campaigns/{RYAN_ID}", None)])
        self.assertEqual(provider.html_calls, 1)  # companheiras: sem poll
        campaign = result.campaign
        self.assertEqual((campaign.budget.spent_cents, campaign.budget.total_cents), (336230, 500000))
        self.assertEqual(result.cpm_max_rate_cents, 125)
        self.assertNotIn("campaign_detail_ausente_usando_discover_card", result.warnings)
        snapshot = json.loads(result.snapshot_path.read_text(encoding="utf-8"))
        self.assertEqual(
            snapshot["queries"]["campaigns/detail"][0]["id"], RYAN_ID)
        self.assertIn("campaign-intake/status", snapshot["queries"])
        self.assertTrue((vault.root("ryan-serhant") / "atual.json").exists())

    def test_api_detalhe_falhou_cai_para_poll_embedded(self):
        # API fora (código nomeado) não derruba a coleta: o poll embedded
        # atual segue como fallback e acha o payload na 2ª leitura.
        class ErroApi(RuntimeError):
            code = "browser_http_500"

        relogio = RelogioMono()
        bom = html_from_queries(
            load_queries("2026-12-14T021114_queries.json"), RYAN_ID, escaped=True)
        vazio = "<html><body>Orçamento $3.362 / $5.000</body></html>"
        provider = FakeProvider(
            html_seq=[vazio, bom], text=INNER_PT, api_erro=ErroApi("HTTP 500"))
        collector, _ = make_collector(
            provider, self.root, timeout_ms=5_000, monotonic=relogio, sleep=relogio.sleep)
        result = collector.collect("ryan-serhant", RYAN_URL)
        self.assertEqual(result.campaign.external_id, RYAN_ID)
        self.assertEqual(len(provider.fetch_calls), 1)
        self.assertEqual(provider.html_calls, 2)
        self.assertEqual(len(relogio.sleeps), 1)

    def test_api_forma_invalida_e_embedded_vazio_da_payload_ausente(self):
        # Resposta com forma do discover/search (data.results, sem id de
        # detalhe) NÃO é aceita como detalhe; embedded vazio -> o mesmo
        # payload_ausente nomeado, agora com o desfecho da API no diagnóstico.
        relogio = RelogioMono()
        forma_search = {"success": True, "data": {"results": [{"campaign": {"id": RYAN_ID}}]}}
        provider = FakeProvider(
            html="<html><body>Orçamento</body></html>", text=INNER_PT,
            api_detalhe=forma_search)
        collector, vault = make_collector(
            provider, self.root, timeout_ms=700, monotonic=relogio, sleep=relogio.sleep)
        with self.assertRaises(CollectionError) as ctx:
            collector.collect("ryan-serhant", RYAN_URL)
        self.assertEqual(ctx.exception.code, "payload_ausente")
        self.assertIn("api_detalhe=forma_invalida", ctx.exception.diagnostic)
        self.assertFalse((vault.root("ryan-serhant") / "atual.json").exists())

    def test_api_detalhe_guarda_exige_configuration_e_metrics_nao_vazios(self):
        # Guarda apertada (unidade): completo (id+cfg+metrics não-vazios)
        # aceito; sem configuration, configuration vazio, metrics vazio ou
        # id divergente recusados; sem id, o par cfg+metrics não-vazios vale.
        from scraper.sources.contentrewards import _detalhe_api_valido

        completo = {"id": RYAN_ID, "configuration": {"budget": 1},
                    "metrics": {"budgetSpentCents": 1}}
        self.assertTrue(_detalhe_api_valido(completo, RYAN_ID))
        self.assertTrue(_detalhe_api_valido(
            {"configuration": {"budget": 1}, "metrics": {"m": 1}}, RYAN_ID))
        self.assertFalse(_detalhe_api_valido(
            {"id": RYAN_ID, "cpmMaxRateCents": 125, "metrics": {"m": 1}}, RYAN_ID))
        self.assertFalse(_detalhe_api_valido(
            {"id": RYAN_ID, "configuration": {}, "metrics": {"m": 1}}, RYAN_ID))
        self.assertFalse(_detalhe_api_valido(
            {"id": RYAN_ID, "configuration": {"b": 1}, "metrics": {}}, RYAN_ID))
        self.assertFalse(_detalhe_api_valido(
            {**completo, "id": SEAN_ID}, RYAN_ID))
        self.assertFalse(_detalhe_api_valido(
            {"configuration": {}, "metrics": {"m": 1}}, RYAN_ID))

    def test_api_detalhe_raso_ou_cfg_vazio_cai_para_poll_embedded(self):
        # Payload raso da API (id certo + metrics, sem configuration) e
        # configuration vazia NÃO suprem o detalhe: cai p/ o poll embedded
        # e o sucesso/budget vêm do embedded (2ª leitura), não do raso.
        casos = {
            "raso_sem_configuration": {
                "id": RYAN_ID, "cpmMaxRateCents": 125,
                "metrics": {"budgetSpentCents": 1}},
            "configuration_vazia": {
                "id": RYAN_ID, "configuration": {}, "cpmMaxRateCents": 125,
                "metrics": {"budgetSpentCents": 1}},
        }
        bom = html_from_queries(
            load_queries("2026-12-14T021114_queries.json"), RYAN_ID, escaped=True)
        vazio = "<html><body>Orçamento $3.362 / $5.000</body></html>"
        for nome, dados in casos.items():
            with self.subTest(caso=nome):
                relogio = RelogioMono()
                provider = FakeProvider(
                    html_seq=[vazio, bom], text=INNER_PT,
                    api_detalhe={"success": True, "data": dados})
                collector, vault = make_collector(
                    provider, self.root / nome, timeout_ms=5_000,
                    monotonic=relogio, sleep=relogio.sleep)
                result = collector.collect("ryan-serhant", RYAN_URL)
                self.assertEqual(result.campaign.external_id, RYAN_ID)
                self.assertEqual(len(provider.fetch_calls), 1)
                self.assertEqual(provider.html_calls, 2)  # poll embedded, sem atalho
                self.assertEqual(len(relogio.sleeps), 1)
                # Budget do embedded (o raso não tem total p/ dar 500000):
                self.assertEqual(
                    (result.campaign.budget.spent_cents,
                     result.campaign.budget.total_cents), (336230, 500000))
                self.assertTrue(
                    (vault.root("ryan-serhant") / "atual.json").exists())

    def test_fallback_discover_card_e_cpm_explicito_persistido(self):
        # (c) só discover-card (sem detail): coleta vale pelo fallback, e o
        # CPM explícito do payload (payout vazio) persiste no atual.json —
        # é o caminho que o índice relê (CPM null do smoke 2026-12-15).
        card = {
            "id": RYAN_ID,
            "name": "Cartão Sem Detalhe",
            "status": "active",
            "cpmMaxRateCents": 125,
            "organization": {"name": "Agência Teste"},
            "contentCategories": [{"name": "Podcast"}],
            "metrics": {"creatorCount": 42, "budgetSpentCents": 100_000},
            "configuration": {
                "budget": 500_000,
                "content": {"category": "Podcast", "description": "Descrição pública"},
                "rules": {"caption": {"hashtags": []}, "source": {"links": []}},
            },
        }
        provider = FakeProvider(
            html=html_from_queries({"campaigns/discover-card": card}, RYAN_ID, escaped=False),
            text=INNER_PT,
        )
        collector, vault = make_collector(provider, self.root)
        result = collector.collect("ryan-serhant", RYAN_URL)
        self.assertIn("campaign_detail_ausente_usando_discover_card", result.warnings)
        self.assertEqual(result.campaign.payout, [])
        self.assertEqual(result.cpm_max_rate_cents, 125)
        atual = json.loads((vault.root("ryan-serhant") / "atual.json").read_text(encoding="utf-8"))
        self.assertEqual(atual["cpm_max_rate_cents"], 125)
        relido = Campaign.from_json((vault.root("ryan-serhant") / "atual.json").read_text(encoding="utf-8"))
        self.assertEqual(relido.cpm_max_rate_cents, 125)
        from scraper.shelf import projecao_campanha
        import yaml
        proj = yaml.safe_load(projecao_campanha(relido))
        self.assertEqual(proj["cpm_max_rate_cents"], 125)

    def test_diagnostico_no_warning_do_tick_sem_trocar_codigo(self):
        # Item 2: _codigo segue só exc.code (payload_ausente estável);
        # o diagnóstico entra no restante do warning coleta_falhou:<id>:<code>.
        from scraper.tick import _aviso_coleta, _codigo

        exc = CollectionError(
            "payload_ausente", "msg", diagnostic="anchors_queryKey=0;warnings=-")
        self.assertEqual(_codigo(exc), "payload_ausente")
        aviso = _aviso_coleta(RYAN_ID, exc)
        self.assertTrue(aviso.startswith(f"coleta_falhou:{RYAN_ID}:payload_ausente|"))
        self.assertIn("anchors_queryKey=0", aviso)
        exc2 = CollectionError("condicao_nao_atingida", "msg")
        self.assertEqual(_aviso_coleta(RYAN_ID, exc2), f"coleta_falhou:{RYAN_ID}:condicao_nao_atingida")

    def test_capa_falhou_inclui_mensagem_saneada_sem_query(self):
        # Item 3: warning de capa ganha a mensagem saneada (sem query/segredo,
        # truncada), mesmo comportamento: pasta sem capa, refresh tenta de novo.
        from scraper.shelf import atualizar_capa, capa_existente

        class FetcherQuebrado:
            def get(self, url):
                raise RuntimeError(
                    "HTTP 403 for https://crusercontent.com/x/capa.webp?ouid=viewer-secret-123 "
                    + "detalhe " * 60)

        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            resultado = atualizar_capa(pasta, "https://crusercontent.com/x/capa.webp?ouid=segredo", FetcherQuebrado())
            self.assertEqual(len(resultado.warnings), 1)
            aviso = resultado.warnings[0]
            self.assertTrue(aviso.startswith("capa_fetch_falhou:RuntimeError:"))
            self.assertNotIn("viewer-secret-123", aviso)
            self.assertNotIn("ouid=", aviso)
            self.assertIn("https://crusercontent.com/x/capa.webp", aviso)
            self.assertLessEqual(len(aviso.split(":", 2)[2]), 200)
            self.assertIsNone(capa_existente(pasta))


class DiscoverTests(unittest.TestCase):
    def test_cards_dedupe_por_uuid_ignorando_match(self):
        u1 = "11111111-1111-4111-8111-111111111111"
        u2 = "22222222-2222-4222-8222-222222222222"
        links = [
            {"href": f"https://contentrewards.com/c/campaigns/{u1}", "text": "Podcast A"},
            {"href": f"https://contentrewards.com/c/campaigns/{u1}?group&match={MATCH_ID}", "text": "Podcast A grupo"},
            {"href": f"https://contentrewards.com/c/campaigns/{u2}?group&match={MATCH_ID}", "text": "Podcast B"},
            {"href": f"https://contentrewards.com/c/campaigns/{u2}", "text": "Podcast B"},
            {"href": "https://contentrewards.com/clipup-official", "text": "ClipUp Official"},
        ]
        provider = FakeProvider(html="<html><body>Discover</body></html>", text="Discover", links=links)
        with tempfile.TemporaryDirectory() as tmp:
            collector, _ = make_collector(provider, Path(tmp))
            cards = collector.collect_discover("https://contentrewards.com/discover?search=podcast")

        self.assertEqual([c.external_id for c in cards], [u1, u2])
        self.assertTrue(all(isinstance(c, DiscoverCard) for c in cards))
        self.assertFalse(any(isinstance(c, Campaign) for c in cards))
        self.assertEqual((cards[0].grouped, cards[0].match_id, cards[0].title), (False, None, "Podcast A"))
        self.assertEqual((cards[1].grouped, cards[1].match_id), (True, MATCH_ID))
        self.assertEqual(cards[1].url, f"https://contentrewards.com/c/campaigns/{u2}")


if __name__ == "__main__":
    unittest.main()
