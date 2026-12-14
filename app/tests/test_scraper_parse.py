"""Parser offline: amostras mínimas derivadas do YAML golden, sem HTML inventado."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.parse import ALLOWED_QUERY_KEYS, extract_queries, parse_payload  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden" / "scraper"
CAMPAIGN_ID = "0c325871-d6b5-48e5-a19b-1f8f75a4839c"


def query(key: str, data, *, segmented: bool = False) -> dict:
    query_key = key.split("/") if segmented else [key]
    query_key.append({"campaignId": CAMPAIGN_ID})
    return {"queryKey": query_key, "state": {"data": data, "status": "success"}}


def detail_data() -> dict:
    """Somente campos presentes em payload_exact/payload_completo do YAML."""
    return {
        "id": CAMPAIGN_ID,
        "name": "Theinsidedeal X Ryan Serhant Clipping",
        "description": "Texto com } e ] dentro de string não pode quebrar o balanceamento.",
        "budgetCents": 500000,
        "metrics": {
            "approvedSubmissionCount": 222,
            "budgetProgressBps": 6710,
            "budgetSpentCents": 335489,
            "creatorCount": 120,
            "paidOutCents": 0,
            "totalViews": 2769696,
        },
        "payoutModel": {
            "type": "cpm",
            "base": [
                {"platform": "tiktok", "rateCents": 0, "minPayoutCents": 250, "maxPayoutCents": 40000},
                {"platform": "instagram", "rateCents": 125, "minPayoutCents": 250, "maxPayoutCents": 40000},
                {"platform": "youtube", "rateCents": 0, "minPayoutCents": 250, "maxPayoutCents": 40000},
            ],
            "tiers": [
                {
                    "label": "Tier 1",
                    "countries": ["CA", "US", "AU", "GB"],
                    "overrides": [
                        {"platform": "tiktok", "rateCents": 125},
                        {"platform": "youtube", "rateCents": 125},
                    ],
                }
            ],
        },
    }


def all_queries() -> list[dict]:
    return [
        query("campaigns/detail", detail_data(), segmented=True),
        query("campaign-intake/status", {"status": "open", "creatorMaxReached": False}),
        query("payout-terms/mine", {"timing": {"model": "cpm", "scope": "new_submissions"}}),
        query(
            "submissions/summary/campaign",
            {"campaignId": CAMPAIGN_ID, "submissionCount": 1, "approvedCount": 0, "nonRejectedCount": 1},
        ),
        query("campaign-disclaimer", {}),
        query("organizations/public-profile", {"stats": {"campaignsLaunched": 19}}),
        query("campaigns/discover-card", {"budgetCents": 500000, "budgetProgressBps": 6709}),
        query("private/nao-permitida", {"secret": "nao-deve-ser-extraido"}),
    ]


def html_raw() -> str:
    scripts = []
    for item in all_queries():
        payload = json.dumps(item, ensure_ascii=False, separators=(",", ":"))
        scripts.append(f'<script type="application/json">{payload}</script>')
    return "<html><body>" + "".join(scripts) + "</body></html>"


def html_escaped_rsc() -> str:
    scripts = []
    for item in all_queries():
        payload = json.dumps(item, ensure_ascii=False, separators=(",", ":"))
        js_string = json.dumps(payload, ensure_ascii=False)
        scripts.append(f"<script>self.__next_f.push([1,{js_string}])</script>")
    return "<html><body>" + "".join(scripts) + "</body></html>"


class ExtractionTests(unittest.TestCase):
    def test_html_cru_e_rsc_escapado_extraem_os_mesmos_dados(self):
        raw = extract_queries(html_raw())
        escaped = extract_queries(html_escaped_rsc())
        self.assertEqual(raw, escaped)
        self.assertEqual(tuple(raw), ALLOWED_QUERY_KEYS)
        self.assertEqual(raw["campaigns/detail"][0]["budgetCents"], 500000)
        self.assertEqual(raw["campaign-disclaimer"], [{}])
        self.assertEqual(raw["submissions/summary/campaign"][0]["submissionCount"], 1)
        self.assertNotIn("private/nao-permitida", raw)
        self.assertNotIn("nao-deve-ser-extraido", repr(raw))

    def test_janela_limitada_nao_varre_objeto_sem_fim(self):
        result = extract_queries(html_raw(), max_window_chars=64)
        self.assertEqual(result["campaigns/detail"], [])
        with self.assertRaises(ValueError):
            extract_queries(html_raw(), max_window_chars=8)


class NormalizationTests(unittest.TestCase):
    def test_budget_payout_e_metrics_batem_com_valores_exatos_do_yaml(self):
        parsed = parse_payload(html_escaped_rsc())
        self.assertIsNotNone(parsed.budget)
        self.assertEqual(parsed.budget.spent_cents, 335489)
        self.assertEqual(parsed.budget.total_cents, 500000)
        self.assertEqual(parsed.budget.remaining_cents, 164511)
        self.assertEqual(parsed.metrics["approved_submission_count"], 222)
        self.assertEqual(parsed.metrics["budget_progress_bps"], 6710)
        self.assertEqual(parsed.metrics["budget_spent_cents"], 335489)
        self.assertEqual(parsed.metrics["creator_count"], 120)
        self.assertEqual(parsed.metrics["paid_out_cents"], 0)
        self.assertEqual(parsed.metrics["total_views"], 2769696)

        self.assertEqual([row.platform for row in parsed.payout], ["tiktok", "instagram", "youtube"])
        for row in parsed.payout:
            with self.subTest(platform=row.platform):
                self.assertEqual(row.cpm_cents, 125)
                self.assertEqual(row.min_clip_cents, 250)
                self.assertEqual(row.max_clip_cents, 40000)
                self.assertEqual(row.cpm_mode, "ate")
                self.assertEqual(row.by_country[0].countries, ["CA", "US", "AU", "UK"])
                self.assertEqual(row.by_country[0].cpm_cents, 125)

    def test_fixture_real_de_queries_corrigida_extraida_e_normalizada(self):
        raw = (GOLDEN / "2026-12-14T021114_queries.json").read_text(encoding="utf-8")
        fixture = json.loads(raw)
        self.assertTrue(set(fixture["queries"]).issubset(set(ALLOWED_QUERY_KEYS)))
        for forbidden in ("ouid=", "user/me", "identity-accounts"):
            self.assertNotIn(forbidden, raw)

        scripts = []
        for key in ALLOWED_QUERY_KEYS:
            if key in fixture["queries"]:
                payload = json.dumps(query(key, fixture["queries"][key]), ensure_ascii=False)
                scripts.append(f"<script>{payload}</script>")
        parsed = parse_payload("<html>" + "".join(scripts) + "</html>")

        self.assertIsNotNone(parsed.budget)
        self.assertEqual(parsed.budget.spent_cents, 336230)
        self.assertEqual(parsed.budget.total_cents, 500000)
        self.assertEqual(parsed.budget.remaining_cents, 163770)
        self.assertEqual(parsed.metrics["budget_progress_bps"], 6725)
        self.assertEqual(parsed.metrics["budget_spent_cents"], 336230)
        self.assertEqual(parsed.metrics["total_views"], 2775312)

        self.assertEqual([row.platform for row in parsed.payout], ["tiktok", "instagram", "youtube"])
        por_plataforma = {row.platform: row for row in parsed.payout}
        for row in parsed.payout:
            self.assertEqual(row.cpm_cents, 125)
            self.assertEqual(row.min_clip_cents, 250)
            self.assertEqual(row.max_clip_cents, 40000)
        tiktok = por_plataforma["tiktok"]
        self.assertEqual(
            [(c.tier, c.countries, c.cpm_cents) for c in tiktok.by_country],
            [
                ("Tier 1", ["CA", "US", "AU", "UK"], 125),
                ("outros", [], 0),
            ],
        )
        self.assertEqual(por_plataforma["instagram"].by_country[0].tier, "Tier 1")

    def test_fixture_seed_foi_copiada_e_valores_esperados_vem_do_yaml(self):
        seed_text = (GOLDEN / "2026-12-14T004311_0c325871.json").read_text(encoding="utf-8")
        seed = json.loads(seed_text)
        yaml_text = (GOLDEN / "campanha.yaml").read_text(encoding="utf-8")
        brief = (GOLDEN / "2026-12-14T004311_brief.txt").read_text(encoding="utf-8")
        self.assertNotIn("ouid=", seed_text)
        self.assertEqual(seed["budget_observed"], {"spent_usd": 3354, "total_usd": 5000, "remaining_usd": 1646})
        self.assertEqual(seed["briefing_hashtags"], ["TheInsideDeal", "SamSchneider"])
        self.assertIn("budget_spent_cents: 335489", yaml_text)
        self.assertIn("total_views: 2769696", yaml_text)
        self.assertIn("rate_cents: 125", yaml_text)
        self.assertIn("https://youtu.be/5nNJtvwZYPo", brief)


if __name__ == "__main__":
    unittest.main()
