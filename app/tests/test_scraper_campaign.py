"""F2: normalização queries+texto+links -> Campaign (campaign/1), Ryan e Sean reais."""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.parse.campaign import map_status, parse_campaign  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden" / "scraper"
RYAN_ID = "0c325871-d6b5-48e5-a19b-1f8f75a4839c"
SEAN_ID = "4ea59b0e-dce1-4e30-bec6-f80164410c89"
RYAN_URL = f"https://contentrewards.com/c/campaigns/{RYAN_ID}"
SEAN_URL = f"https://contentrewards.com/c/campaigns/{SEAN_ID}"
CAPTURED = "2026-12-14T02:11:14-03:00"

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
    fixture = json.loads((GOLDEN / name).read_text(encoding="utf-8"))
    return fixture["queries"]


def as_lists(queries: dict) -> dict:
    return {key: [value] for key, value in queries.items()}


class RyanTests(unittest.TestCase):
    def setUp(self):
        self.queries = as_lists(load_queries("2026-12-14T021114_queries.json"))
        seed = json.loads((GOLDEN / "2026-12-14T004311_0c325871.json").read_text(encoding="utf-8"))
        self.links = seed["links"]
        self.parsed = parse_campaign(
            self.queries,
            external_id=RYAN_ID,
            url=RYAN_URL,
            captured_at=CAPTURED,
            raw_ref=".clippia/scraper/snapshots/2026-12-14T021114_0c325871.json",
            inner_text=INNER_PT,
            links=self.links,
        )
        self.campaign = self.parsed.campaign

    def test_identidade_status_e_agencia(self):
        c = self.campaign
        self.assertEqual(c.external_id, RYAN_ID)
        self.assertEqual(c.url, RYAN_URL)
        self.assertEqual(c.title, "Theinsidedeal X Ryan Serhant Clipping")
        self.assertEqual(c.status, "active")
        self.assertEqual(c.category, "Business Podcast")
        self.assertEqual(c.participants, 120)
        self.assertEqual(c.agency.name, "ClipUp Official")
        self.assertEqual(c.agency.slug, "clipup-official")
        self.assertEqual(c.agency.campaigns_launched, 19)
        self.assertEqual(c.locale, "pt-BR")
        self.assertEqual(c.launched_text, "Lançada há 1 semana")

    def test_budget_do_payload_vence_texto_arredondado(self):
        b = self.campaign.budget
        self.assertEqual((b.spent_cents, b.total_cents, b.remaining_cents), (336230, 500000, 163770))
        self.assertEqual(self.parsed.budget_progress_bps, 6725)
        self.assertEqual(self.parsed.cpm_max_rate_cents, 125)

    def test_payout_ig_tier1_e_hashtags(self):
        payout = {row.platform: row for row in self.campaign.payout}
        self.assertEqual(list(payout), ["tiktok", "instagram", "youtube"])
        ig = payout["instagram"]
        self.assertEqual((ig.cpm_cents, ig.min_clip_cents, ig.max_clip_cents), (125, 250, 40000))
        self.assertEqual(ig.cpm_mode, "ate")
        self.assertEqual(
            [(x.tier, x.countries, x.cpm_cents) for x in payout["tiktok"].by_country],
            [("Tier 1", ["CA", "US", "AU", "UK"], 125), ("outros", [], 0)],
        )
        self.assertEqual(
            self.campaign.briefing.caption_hashtags, ["TheInsideDeal", "SamSchneider"]
        )
        self.assertTrue(self.campaign.briefing.description.startswith("Get paid clipping"))
        self.assertEqual(self.campaign.channels.paid_platforms, ["tiktok", "instagram", "youtube"])

    def test_materiais_relativos_ganham_host_e_capa_do_banner(self):
        materials = self.campaign.materials
        self.assertEqual(len(materials), 4)
        self.assertEqual(materials[0].type, "gdoc")
        self.assertTrue(materials[0].url.startswith("https://docs.google.com/"))
        for material in materials[1:]:
            self.assertEqual(material.type, "image")
            self.assertTrue(material.url.startswith("https://crusercontent.com/organizations/"))
        self.assertTrue(self.campaign.cover.url.endswith("thumbnails/21fee8c8-7f1f-432b-99a0-b7db2d590f1b.webp"))

    def test_summary_e_warnings(self):
        summary = self.parsed.submissions_summary
        self.assertIsNotNone(summary)
        self.assertEqual(
            (summary.submission_count, summary.approved_count, summary.non_rejected_count), (1, 0, 1)
        )
        self.assertIn("locale_ptbr", self.campaign.warnings)
        self.assertNotIn("group_match_divergente", self.campaign.warnings)
        self.assertNotIn("detail_missing", self.campaign.warnings)


class SeanTests(unittest.TestCase):
    def setUp(self):
        self.queries = as_lists(load_queries("sean-2026-12-14T040546_queries.json"))
        self.parsed = parse_campaign(
            self.queries,
            external_id=SEAN_ID,
            url=SEAN_URL,
            captured_at="2026-12-14T04:05:46-03:00",
            inner_text=INNER_EN,
        )
        self.campaign = self.parsed.campaign

    def test_payout_75_nas_quatro_e_minimo_750(self):
        payout = {row.platform: row for row in self.campaign.payout}
        self.assertEqual(list(payout), ["tiktok", "instagram", "youtube", "x"])
        for row in payout.values():
            self.assertEqual((row.cpm_cents, row.min_clip_cents, row.max_clip_cents), (75, 750, 25000))
        self.assertEqual(self.parsed.cpm_max_rate_cents, 75)
        self.assertEqual(self.campaign.channels.paid_platforms, ["tiktok", "instagram", "youtube", "x"])

    def test_budget_summary_e_hashtag_de_guidelines(self):
        b = self.campaign.budget
        self.assertEqual((b.spent_cents, b.total_cents, b.remaining_cents), (54205, 500000, 445795))
        self.assertEqual(self.parsed.budget_progress_bps, 1084)
        summary = self.parsed.submissions_summary
        self.assertIsNotNone(summary)
        self.assertEqual(
            (summary.submission_count, summary.approved_count, summary.non_rejected_count), (7, 0, 7)
        )
        self.assertEqual(self.campaign.briefing.caption_hashtags, ["DoubleCoverage"])
        self.assertEqual(self.campaign.participants, 13)
        self.assertEqual(self.campaign.agency.name, "Reach")
        self.assertEqual(self.campaign.agency.campaigns_launched, 125)
        self.assertNotIn("locale_ptbr", self.campaign.warnings)

    def test_sem_fonte_vira_vazio_com_warning(self):
        self.assertEqual(self.campaign.category, "")
        self.assertIn("category_missing", self.campaign.warnings)
        self.assertEqual(self.campaign.cover.url, "")
        self.assertIn("cover_missing", self.campaign.warnings)
        self.assertEqual(self.campaign.materials, [])
        self.assertIn("materials_missing", self.campaign.warnings)


class EdgeCaseTests(unittest.TestCase):
    def test_status_canonico(self):
        self.assertEqual(map_status("active"), "active")
        self.assertEqual(map_status("paused"), "paused")
        self.assertEqual(map_status("ended"), "ended")
        self.assertEqual(map_status("completed"), "ended")
        self.assertEqual(map_status(None), "unknown")
        self.assertEqual(map_status("weird"), "unknown")

    def test_url_com_group_match_gera_warning_e_url_canonica(self):
        queries = as_lists(load_queries("2026-12-14T021114_queries.json"))
        parsed = parse_campaign(
            queries,
            external_id=RYAN_ID,
            url=f"{RYAN_URL}?group&match=9c1e5a0e-0000-4000-8000-000000000001",
            captured_at=CAPTURED,
            inner_text=INNER_PT,
        )
        self.assertIn("group_match_divergente", parsed.campaign.warnings)
        self.assertEqual(parsed.campaign.url, RYAN_URL)

    def test_detail_ausente_usa_discover_card_com_warning(self):
        card = {
            "id": RYAN_ID,
            "name": "Card Ryan",
            "status": "active",
            "budgetCents": 500000,
            "metrics": {"budgetSpentCents": 1000, "creatorCount": 3},
        }
        parsed = parse_campaign(
            {"campaigns/discover-card": [card]},
            external_id=RYAN_ID,
            url=RYAN_URL,
            captured_at=CAPTURED,
        )
        self.assertIn("detail_missing", parsed.campaign.warnings)
        self.assertEqual(parsed.campaign.budget.spent_cents, 1000)

    def test_progresso_calculado_e_cpm_max_explicito(self):
        queries = as_lists(load_queries("2026-12-14T021114_queries.json"))
        detail = queries["campaigns/detail"][0]
        del detail["metrics"]["budgetProgressBps"]
        detail["cpmMaxRateCents"] = 999
        parsed = parse_campaign(
            queries, external_id=RYAN_ID, url=RYAN_URL, captured_at=CAPTURED, inner_text=""
        )
        self.assertEqual(parsed.budget_progress_bps, 6724)
        self.assertEqual(parsed.cpm_max_rate_cents, 999)

    def test_budget_total_ausente_warning_e_fallback_de_texto(self):
        queries = as_lists(load_queries("sean-2026-12-14T040546_queries.json"))
        detail = queries["campaigns/detail"][0]
        detail.pop("budget", None)
        sem_texto = parse_campaign(
            queries, external_id=SEAN_ID, url=SEAN_URL, captured_at=CAPTURED, inner_text=""
        )
        # Ruling F2: bps veio do payload (observado), mas total ausente segue
        # sendo budget_missing — nunca tratar como progresso-gap silencioso.
        self.assertEqual(sem_texto.budget_progress_bps, 1084)
        self.assertIn("budget_missing", sem_texto.campaign.warnings)

        queries2 = copy.deepcopy(as_lists(load_queries("sean-2026-12-14T040546_queries.json")))
        queries2["campaigns/detail"][0].pop("budget", None)
        queries2["campaigns/detail"][0]["metrics"].pop("budgetProgressBps", None)
        com_texto = parse_campaign(
            queries2, external_id=SEAN_ID, url=SEAN_URL, captured_at=CAPTURED, inner_text=INNER_EN
        )
        self.assertEqual(com_texto.campaign.budget.total_cents, 500000)
        self.assertEqual(com_texto.campaign.budget.spent_cents, 54205)
        self.assertEqual(com_texto.budget_progress_bps, 1084)

    def test_locale_neutro_gera_locale_missing(self):
        # Fix round 1 (Important 1): sem sinal de locale, o fallback pt-BR do
        # modelo não pode ser silencioso — snapshot pode gravar None.
        queries = as_lists(load_queries("sean-2026-12-14T040546_queries.json"))
        parsed = parse_campaign(
            queries, external_id=SEAN_ID, url=SEAN_URL, captured_at=CAPTURED, inner_text="12345"
        )
        self.assertIn("locale_missing", parsed.campaign.warnings)
        self.assertNotIn("locale_ptbr", parsed.campaign.warnings)
        self.assertEqual(parsed.campaign.locale, "pt-BR")  # default do modelo, agora nomeado

    def test_fallback_de_texto_recebe_locale_detectado(self):
        # Fix round 1 (Important 1 / R4): $1.250 ambíguo — com locale en
        # propagado é decimal (125¢); sem propagar viraria milhar (125000¢).
        en_queries = as_lists(load_queries("sean-2026-12-14T040546_queries.json"))
        detail = en_queries["campaigns/detail"][0]
        detail.pop("budget", None)
        detail["metrics"].pop("budgetSpentCents", None)
        detail["metrics"].pop("budgetProgressBps", None)
        parsed_en = parse_campaign(
            en_queries,
            external_id=SEAN_ID,
            url=SEAN_URL,
            captured_at=CAPTURED,
            inner_text="Budget\n$1.250 / $5,000",
        )
        self.assertEqual(parsed_en.campaign.budget.spent_cents, 125)
        self.assertEqual(parsed_en.campaign.budget.total_cents, 500000)
        self.assertIn("budget_from_text", parsed_en.campaign.warnings)
        self.assertNotIn("locale_missing", parsed_en.campaign.warnings)

        pt_queries = copy.deepcopy(as_lists(load_queries("sean-2026-12-14T040546_queries.json")))
        pt_detail = pt_queries["campaigns/detail"][0]
        pt_detail.pop("budget", None)
        pt_detail["metrics"].pop("budgetSpentCents", None)
        pt_detail["metrics"].pop("budgetProgressBps", None)
        parsed_pt = parse_campaign(
            pt_queries,
            external_id=SEAN_ID,
            url=SEAN_URL,
            captured_at=CAPTURED,
            inner_text="Orçamento\n$10,100 / $5.000",
        )
        self.assertEqual(parsed_pt.campaign.budget.spent_cents, 1010)
        self.assertEqual(parsed_pt.campaign.budget.total_cents, 500000)


if __name__ == "__main__":
    unittest.main()
