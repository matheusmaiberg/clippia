"""Contratos das três regras replicadas: a porta e o dono têm de dar a mesma resposta.

A factory `context` não importa os donos; este teste importa os dois lados e
compara na mesma fixture. Se o dono mudar a regra, o teste quebra.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.paths import Campaign  # noqa: E402
from factories.agents.swarm import runner  # noqa: E402
from factories.campaign import tracking as campaign_tracking  # noqa: E402
from factories.context.leitores import review as porta_review  # noqa: E402
from factories.context.leitores import runs as porta_runs  # noqa: E402
from factories.context.leitores import tracking as porta_tracking  # noqa: E402
from factories.edit import review as edit_review  # noqa: E402
from fixtures.context import build  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def campanha(self, nome: str, builder) -> Campaign:
        return Campaign(builder(self.tmp / nome))


class TestPortao(Base):
    """Porta `runs` x `swarm.runner.approval` (data_sha1 preso à fase)."""

    def test_n1_e_l1(self):
        for nome, builder in (("N1", build.campanha_nova), ("L1", build.campanha_legada)):
            c = self.campanha(nome, builder)
            valor = porta_runs.ler(c, ("ep1",)).valor
            for run in valor.runs:
                with self.subTest(fixture=nome, run=run.nome):
                    dono = runner.approval(c.runs / run.nome, "critic")
                    self.assertEqual(run.portao_aprovado, dono is not None)

    def test_aprovacao_antiga_nao_vale(self):
        c = self.campanha("N1", build.campanha_nova)
        p = c.runs / "20260101-000001_swarm" / "critic.approved.json"
        p.write_text(p.read_text(encoding="utf-8").replace('"d1"', '"outro"'), encoding="utf-8")
        valor = porta_runs.ler(c, ("ep1",)).valor
        run = next(r for r in valor.runs if r.nome == "20260101-000001_swarm")
        self.assertFalse(run.portao_aprovado)
        self.assertIsNone(runner.approval(c.runs / run.nome, "critic"))


class TestReview(Base):
    """Porta `review` x `edit.review.gerar_revisoes` (estado e desatualizado)."""

    def test_n1(self):
        c = self.campanha("N1", build.campanha_nova)
        dono = {e["clip"]: e["estado"] for e in edit_review.gerar_revisoes(c)}
        porta = {f"C{r.clip_numero:02d}": r.estado for r in porta_review.ler(c).valor.reviews}
        self.assertEqual(porta, dono)
        self.assertEqual(porta["C02"], "desatualizado")

    def test_l1(self):
        c = self.campanha("L1", build.campanha_legada)
        dono = {e["clip"]: e["estado"] for e in edit_review.gerar_revisoes(c)}
        porta = {f"C{r.clip_numero:02d}": r.estado for r in porta_review.ler(c).valor.reviews}
        self.assertEqual(porta, dono)


class TestTracking(Base):
    """Porta `tracking` x `campaign.tracking.TrackingFile` (posted por clipe/plataforma)."""

    def _dono(self, c: Campaign) -> set[tuple[str, str]]:
        dados = campaign_tracking.TrackingFile(c).load()
        return {
            (clip.clip_id, pub.plataforma)
            for clip in dados.clips
            for pub in clip.publicacoes
            if pub.status == "posted"
        }

    def _porta(self, c: Campaign) -> set[tuple[str, str]]:
        return {(p.clip_id, p.plataforma) for p in porta_tracking.ler(c).valor.posts if p.status == "posted"}

    def test_n1(self):
        c = self.campanha("N1", build.campanha_nova)
        self.assertEqual(self._porta(c), self._dono(c))

    def test_l1(self):
        c = self.campanha("L1", build.campanha_legada)
        self.assertEqual(self._porta(c), self._dono(c))
        self.assertEqual(self._porta(c), {("C01", "tiktok")})

    def test_tres_status(self):
        c = self.campanha("N1", build.campanha_nova)
        p = c.documento("tracking.md")
        p.write_text(
            p.read_text(encoding="utf-8").replace("| tiktok | posted |", "| instagram | planned |")
            + "## C01 — Um\n\n| Plataforma | Status | URL Post | Data/Hora Post (ISO 8601) | Views | Earnings (USD) | Seq | Cloud URL | Obs |\n"
            "|---|---|---|---|---|---|---|---|---|\n"
            "| youtube | scheduled | https://exemplo/2 | 2026-02-06T10:00-03:00 | 0 | 0.00 | 1 |  |  |\n"
            "| x | posted | https://exemplo/3 | 2026-02-06T11:00-03:00 | 0 | 0.00 | 1 |  |  |\n",
            encoding="utf-8",
        )
        self.assertEqual(self._porta(c), self._dono(c))


if __name__ == "__main__":
    unittest.main()
