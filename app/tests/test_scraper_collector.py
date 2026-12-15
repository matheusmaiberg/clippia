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
    """BrowserProvider offline: serve HTML/texto/links fixos e registra chamadas."""

    def __init__(self, *, html: str = "", text: str = "", links=None):
        self._html = html
        self._text = text
        self._links = list(links or [])
        self.navigated: list[str] = []
        self.text_waits: list = []
        self.html_calls = 0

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
        return self._html


class Locator:
    def __init__(self, root: Path):
        self.root = root

    def locate(self, reference: str) -> Path:
        return self.root


def make_collector(provider, root: Path, captured: str = "2026-12-14T02:11:14-03:00"):
    vault = SnapshotVault(Locator(root))
    moment = datetime.fromisoformat(captured)
    collector = ContentRewardsCollector(provider, vault, clock=lambda: moment)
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
        collector2, _ = make_collector(bad, self.root, captured="2026-12-14T03:00:00-03:00")
        with self.assertRaises(CollectionError) as ctx:
            collector2.collect("ryan-serhant", RYAN_URL)
        self.assertEqual(ctx.exception.code, "payload_ausente")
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
        provider = FakeProvider(html="<html><body>Entrar</body></html>", text="Entrar")
        collector, vault = make_collector(provider, self.root)
        with self.assertRaises(CollectionError) as ctx:
            collector.collect("ryan-serhant", RYAN_URL)
        self.assertEqual(ctx.exception.code, "condicao_nao_atingida")
        self.assertFalse((vault.root("ryan-serhant") / "atual.json").exists())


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
