"""F1: contrato campaign/1, replay determinístico e vault atômico/imutável."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.models import (  # noqa: E402
    Agency,
    Briefing,
    Budget,
    Campaign,
    ChannelSuggestion,
    Channels,
    Cover,
    Episode,
    Locked,
    Material,
    Payout,
    PayoutCountry,
    canonical_json,
)
from scraper.vault import SnapshotVault  # noqa: E402


class Locator:
    def __init__(self, root: Path):
        self.root = root
        self.references: list[str] = []

    def locate(self, reference: str) -> Path:
        self.references.append(reference)
        return self.root


def campaign(captured_at: str = "2026-12-14T00:43:11-03:00") -> Campaign:
    return Campaign(
        source="contentrewards",
        external_id="0c325871-d6b5-48e5-a19b-1f8f75a4839c",
        url="https://contentrewards.com/c/campaigns/0c325871-d6b5-48e5-a19b-1f8f75a4839c",
        title="Theinsidedeal X Ryan Serhant Clipping",
        captured_at=captured_at,
        agency=Agency(name="ClipUp Official", slug="clipup-official", campaigns_launched=19),
        status="aceitando",
        category="Business Podcast",
        participants=120,
        launched_text="Lançada há 1 semana",
        payout=[
            Payout(
                platform="tiktok",
                cpm_cents=125,
                cpm_mode="ate",
                min_clip_cents=250,
                max_clip_cents=40000,
                by_country=[
                    PayoutCountry(
                        tier="Tier 1",
                        countries=["CA", "US", "AU", "UK"],
                        cpm_cents=125,
                    ),
                    PayoutCountry(tier="outros", cpm_cents=0),
                ],
            )
        ],
        budget=Budget(
            spent_cents=335489,
            total_cents=500000,
            remaining_cents=164511,
        ),
        briefing=Briefing(
            description="Get paid clipping…",
            caption_hashtags=["TheInsideDeal", "SamSchneider"],
        ),
        materials=[Material(type="gdoc", title="Google Doc", url="https://docs.google.com/document/d/1jxwAkUt/edit")],
        cover=Cover(url="https://crusercontent.com/capa.webp", path="identidade/capa.webp"),
        episodes=[
            Episode(
                kind="youtube",
                video_id="5nNJtvwZYPo",
                title="How Ryan Serhant Converts…",
                duration_text="51:14",
                file="raw.mp4",
                origin="gdoc",
            )
        ],
        channels=Channels(
            paid_platforms=["tiktok", "instagram", "youtube"],
            suggested=[ChannelSuggestion(platform="tiktok", integration_id="integracao-teste")],
            confirmed=None,
        ),
        locked=Locked(materials=0, rules=0),
        warnings=[],
        raw_ref=".clippia/scraper/snapshots/2026-12-14T004311_0c325871.json",
        locale="pt-BR",
        parser_version=1,
    )


def sha1(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()


class ModelTests(unittest.TestCase):
    def test_round_trip_e_json_canonico_sem_float(self):
        original = campaign()
        encoded = original.to_json()
        self.assertEqual(encoded, canonical_json(original.to_dict()))
        self.assertNotIn('": ', encoded)
        self.assertNotIn(', "', encoded)
        self.assertIn('"cpm_cents":125', encoded)
        self.assertIn('"spent_cents":335489', encoded)
        self.assertIn("Lançada", encoded)
        self.assertEqual(Campaign.from_json(encoded), original)
        self.assertEqual(Campaign.from_json(encoded).to_json(), encoded)
        with self.assertRaises(TypeError):
            canonical_json({"cpm_cents": 1.25})

    def test_leitura_compatível_com_usd_do_exemplo_do_prd(self):
        original = campaign()
        encoded = original.to_json().replace('"cpm_cents":125', '"cpm_usd":1.25')
        self.assertEqual(Campaign.from_json(encoded), original)


class VaultTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.campaign_root = Path(self._tmp.name) / "campanha"
        self.locator = Locator(self.campaign_root)
        self.vault = SnapshotVault(self.locator)

    def test_atual_duas_escritas_tem_mesmo_sha1(self):
        model = campaign()
        first = self.vault.write_current("ryan-serhant", model)
        first_hash = sha1(first)
        first_bytes = first.read_bytes()
        second = self.vault.write_current("ryan-serhant", campaign())
        self.assertEqual(first, second)
        self.assertEqual(sha1(second), first_hash)
        self.assertEqual(second.read_bytes(), first_bytes)
        self.assertEqual(first.parent, self.campaign_root / ".clippia" / "scraper")
        self.assertFalse((self.campaign_root / "bruto").exists())
        self.assertFalse((self.campaign_root / "content").exists())

    def test_snapshot_imutavel_e_sem_tmp(self):
        path = self.vault.write_snapshot(
            "ryan-serhant",
            "2026-12-14T004311_0c325871",
            {"schema": "clippia/scraper/snapshot/1", "title": "primeiro"},
        )
        before = path.read_bytes()
        with self.assertRaises(FileExistsError):
            self.vault.write_snapshot(
                "ryan-serhant",
                "2026-12-14T004311_0c325871",
                {"schema": "clippia/scraper/snapshot/1", "title": "sobrescrita"},
            )
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(path.parent.glob("*.tmp")), [])

    def test_falha_no_replace_preserva_atual_anterior_e_limpa_tmp(self):
        path = self.vault.write_current("ryan-serhant", campaign())
        before = path.read_bytes()
        changed = campaign("2026-12-14T01:00:00-03:00")
        with mock.patch("scraper.vault.os.replace", side_effect=OSError("falha plantada")):
            with self.assertRaises(OSError):
                self.vault.write_current("ryan-serhant", changed)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(path.parent.glob("*.tmp")), [])

    def test_historico_append_only_e_run_no_caminho_proprio(self):
        history = self.vault.append_history("ryan-serhant", campaign())
        first_line = history.read_bytes()
        self.vault.append_history(
            "ryan-serhant",
            {"captured_at": "2026-12-15T00:00:00-03:00", "participants": 121, "status": "aceitando"},
        )
        lines = history.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(history.read_bytes().startswith(first_line), True)
        self.assertEqual(json.loads(lines[0])["budget"]["spent_cents"], 335489)
        self.assertEqual(json.loads(lines[1])["participants"], 121)

        run = self.vault.write_run("ryan-serhant", "run-001", {"status": "ok", "segredo": None})
        self.assertEqual(run.parent.name, "runs")
        self.assertEqual(json.loads(run.read_text(encoding="utf-8"))["status"], "ok")
        self.assertEqual(list(self.vault.root("ryan-serhant").rglob("*.tmp")), [])

    def test_historico_concorrencia_interprocesso_sem_perda(self):
        processos = 3
        appends_por_processo = 20
        app_dir = Path(__file__).resolve().parents[1]
        codigo = textwrap.dedent(
            """
            import sys
            from pathlib import Path

            sys.path.insert(0, sys.argv[1])
            from scraper.vault import SnapshotVault

            class Locator:
                def __init__(self, root):
                    self.root = Path(root)

                def locate(self, reference):
                    return self.root

            vault = SnapshotVault(Locator(sys.argv[2]))
            indice = int(sys.argv[3])
            total = int(sys.argv[4])
            for seq in range(total):
                vault.append_history(
                    "ryan-serhant",
                    {"payload": f"proc{indice}-seq{seq:02d}", "processo": indice, "sequencia": seq},
                )
            """
        )
        filhos = [
            subprocess.Popen(
                [sys.executable, "-c", codigo, str(app_dir), str(self.campaign_root), str(i), str(appends_por_processo)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for i in range(processos)
        ]
        for filho in filhos:
            _, stderr = filho.communicate()
            self.assertEqual(filho.returncode, 0, stderr)

        history = self.vault.root("ryan-serhant") / "historico.jsonl"
        linhas = history.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(linhas), processos * appends_por_processo)
        payloads = set()
        for linha in linhas:
            payloads.add(json.loads(linha)["payload"])
        esperado = {
            f"proc{p}-seq{s:02d}"
            for p in range(processos)
            for s in range(appends_por_processo)
        }
        self.assertEqual(payloads, esperado)

    def test_id_nao_pode_ser_caminho(self):
        for bad in ("../fora", "pasta/fora", "pasta\\fora", "..", ""):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.vault.write_snapshot("ryan-serhant", bad, {"x": 1})
        self.assertFalse((self.campaign_root.parent / "fora.json").exists())


if __name__ == "__main__":
    unittest.main()
