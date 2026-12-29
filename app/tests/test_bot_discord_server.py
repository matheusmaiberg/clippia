"""PRD bot-discord T1-T3: shelf defensivo, ledger (debito/aprovacao) e payloads do bot."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.scraper.server.bot import (  # noqa: E402
    age_label,
    build_result_payload,
    campaign_options,
    free_eligible,
    heartbeat_stale,
)
from factories.scraper.server.db import FREE_TOTAL, Ledger  # noqa: E402
from factories.scraper.server.shelf import CampaignEntry, Clip, load_shelf  # noqa: E402


def _atual(slug: str, n_clips: int, warnings=None, titulo: str = "Campanha X") -> dict:
    clips = [
        {
            "rank": str(i + 1),
            "platform": "tiktok" if i % 2 else "x",
            "post": f"https://example.com/{i}",
            "user": f"user{i}",
            "title": f"clip {i}",
            "views": "1000",
        }
        for i in range(n_clips)
    ]
    return {
        "external_id": slug,
        "title": titulo,
        "url": f"https://contentrewards.com/c/campaigns/{slug}",
        "captured_at": "2026-12-29T10:00:00+00:00",
        "warnings": warnings or [],
        "top_clips": clips,
    }


class TestShelf(unittest.TestCase):
    def test_layout_publicado_e_leitura_defensiva(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "slug-a").mkdir()
            (root / "slug-a" / "atual.json").write_text(
                json.dumps(_atual("slug-a", 3, ["episodes_missing", "top_clips_payload_so_traz_3_itens_top10_ainda_indisponivel"])),
                encoding="utf-8",
            )
            (root / "slug-zero").mkdir()
            (root / "slug-zero" / "atual.json").write_text(json.dumps(_atual("slug-zero", 0)), encoding="utf-8")
            (root / "slug-quebrado").mkdir()
            (root / "slug-quebrado" / "atual.json").write_text("{invalido", encoding="utf-8")

            idx = load_shelf(root)
            self.assertEqual(len(idx), 2)
            self.assertEqual(len(idx.errors), 1)
            avail = idx.available()
            self.assertEqual([e.slug for e in avail], ["slug-a"])
            self.assertEqual(avail[0].clips_count, 3)
            self.assertEqual(avail[0].captured_at, "2026-12-29T10:00:00+00:00")
            self.assertEqual(len(avail[0].clips_by_platform("tiktok")), 1)

    def test_layout_local_aninhado(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            pasta = root / "slug-b" / ".clippia" / "scraper"
            pasta.mkdir(parents=True)
            (pasta / "atual.json").write_text(json.dumps(_atual("slug-b", 1)), encoding="utf-8")
            idx = load_shelf(root)
            self.assertEqual([e.slug for e in idx.available()], ["slug-b"])


class TestLedger(unittest.TestCase):
    def test_consume_gratis_depois_pago_e_esgota(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            led = Ledger(Path(td) / "bot.db")
            uid = 42
            for _ in range(FREE_TOTAL):
                self.assertEqual(led.consume(uid), "free")
            self.assertIsNone(led.consume(uid))
            led.add_credits(uid, 2)
            self.assertEqual(led.consume(uid), "paid")
            self.assertEqual(led.credits(uid), 1)
            self.assertEqual(led.consume(uid), "paid")
            self.assertIsNone(led.consume(uid))

    def test_aprovacao_idempotente_e_tx_unico(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            led = Ledger(Path(td) / "bot.db")
            self.assertTrue(led.register_payment("txabc", 7, 10, 12))
            self.assertFalse(led.register_payment("txabc", 7, 10, 12))  # replay
            self.assertEqual(len(led.pending_payments()), 1)
            self.assertTrue(led.approve_payment("txabc"))
            self.assertFalse(led.approve_payment("txabc"))  # duplo clique nao credita de novo
            self.assertEqual(led.credits(7), 12)
            self.assertEqual(led.pending_payments(), [])

    def test_thread_id_persiste(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            led = Ledger(Path(td) / "bot.db")
            self.assertIsNone(led.thread_id(9))
            led.set_thread_id(9, 123456)
            self.assertEqual(led.thread_id(9), 123456)


class TestPayload(unittest.TestCase):
    def _entry(self, n: int = 7) -> CampaignEntry:
        clips = tuple(
            Clip(rank=str(i + 1), platform="x", post=f"https://x.com/{i}", user="u", title=f"t{i}", views="10")
            for i in range(n)
        )
        return CampaignEntry(
            slug="s1",
            title="Campanha Y",
            url="https://contentrewards.com/c/campaigns/s1",
            captured_at="2026-12-29T05:00:00+00:00",
            warnings=("episodes_missing", "top_clips_payload_so_traz_7_itens_top10_ainda_indisponivel"),
            clips=clips,
        )

    def test_paginacao_e_avisos_humanizados(self) -> None:
        now = datetime(2026, 12, 29, 10, tzinfo=timezone.utc)
        p = build_result_payload(self._entry(), page=1, per_page=3, now=now)
        self.assertEqual(p["pages"], 3)
        self.assertEqual(p["page"], 1)
        self.assertIn("https://x.com/3", p["body"])
        self.assertNotIn("https://x.com/0", p["body"])
        self.assertTrue(any("só 7 clips" in w for w in p["warnings"]))
        self.assertTrue(any("Episódios" in w for w in p["warnings"]))
        self.assertEqual(age_label("2026-12-29T05:00:00+00:00", now), "atualizada há 5h")

    def test_options_paginadas_25(self) -> None:
        entries = [
            CampaignEntry(slug=f"s{i}", title=f"T{i}", url="", captured_at="", warnings=(), clips=(Clip("1", "x", "p", "u", "t", "1"),))
            for i in range(30)
        ]
        self.assertEqual(len(campaign_options(entries, 0)), 25)
        self.assertEqual(len(campaign_options(entries, 1)), 5)

    def test_free_eligible_so_nas_gratis(self) -> None:
        self.assertTrue(free_eligible(account_age_days=20, has_required_role=False, min_days=15, required_role_id=None))
        self.assertFalse(free_eligible(account_age_days=3, has_required_role=True, min_days=15, required_role_id=None))
        self.assertFalse(free_eligible(account_age_days=60, has_required_role=False, min_days=15, required_role_id=99))
        self.assertTrue(free_eligible(account_age_days=60, has_required_role=True, min_days=15, required_role_id=99))

    def test_heartbeat_stale(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            now = datetime(2026, 12, 29, 12, tzinfo=timezone.utc)
            self.assertTrue(heartbeat_stale(root, now))  # sem heartbeat = stale
            (root / "heartbeat.json").write_text(
                json.dumps({"ts": "2026-12-29T11:00:00+00:00", "browser_ok": True}), encoding="utf-8"
            )
            self.assertFalse(heartbeat_stale(root, now))
            (root / "heartbeat.json").write_text(
                json.dumps({"ts": "2026-12-29T11:00:00+00:00", "browser_ok": False}), encoding="utf-8"
            )
            self.assertTrue(heartbeat_stale(root, now))


if __name__ == "__main__":
    unittest.main()
