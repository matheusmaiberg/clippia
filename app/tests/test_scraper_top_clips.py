"""Top clips públicos (``metrics.topClips`` do Flight RSC) → campanha/projeção.

O detalhe via API e o dehydrated público trazem só os 6 escalares; o objeto
rico vive nas strings ``self.__next_f.push`` do documento. Fixture sintética
minimizada no formato real (push RSC escapado + detalhe), sem rede/browser.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.models import Campaign  # noqa: E402
from scraper.parse.campaign import parse_campaign  # noqa: E402
from scraper.parse.embedded import extract_public_metrics, normalize_queries  # noqa: E402
from scraper.shelf import projecao_campanha, escrever_projecao  # noqa: E402

EXT = "4e8f7d3a-4582-4323-a4e9-56b8a5403ab5"
FUSO = timezone(timedelta(hours=-3))
AGORA = "2026-12-23T20:00:00-03:00"

CLIP_1 = {
    "rank": 1, "platform": "tiktok", "username": "isaiah-vovp",
    "totalViews": 53192, "submissionId": "cefcc26d-65f2-4705-9bd6-c672452c7b5b",
    "postUrl": "https://www.tiktok.com/@lootvana/video/7721139066795789582",
    "videoUrl": "https://cdn.contentrewards.com/downloaded-videos/034def5e-f17b-4145-b651-847ccf45136a/tiktok_7721139066795789582.mp4",
    "title": "clip um", "userId": "u1",
}
CLIP_2 = {
    "rank": 2, "platform": "youtube", "username": "sem-video",
    "totalViews": 1200, "submissionId": "s2",
    "postUrl": "https://www.youtube.com/watch?v=abc", "videoUrl": None,
}


def metrics_publico(**extra):
    base = {
        "approvedSubmissionCount": 126, "budgetProgressBps": 4700,
        "budgetSpentCents": 470000, "chartPoints": [], "creatorCount": 89,
        "exampleClips": [], "metricsUpdatedAt": "2026-12-23T23:48:05.000Z",
        "paidOutCents": 0, "totalViews": 1377788,
        "topClips": [dict(CLIP_2), dict(CLIP_1)],  # fora de ordem de propósito
        "topEarners": [
            {"rank": 1, "userId": "u1", "username": "isaiah-vovp",
             "earnedCents": 12124, "totalViews": 53192, "approvedSubmissionCount": 9},
            {"rank": 2, "userId": "u2", "username": None,
             "earnedCents": None, "totalViews": None, "approvedSubmissionCount": None},
        ],
    }
    base.update(extra)
    return base


def html_com_push(metrics) -> str:
    """Documento mínimo: metrics rico dentro de um push RSC escapado."""
    corpo = json.dumps({"metrics": metrics}, ensure_ascii=False)
    escapado = corpo.replace("\\", "\\\\").replace('"', '\\"')
    return (
        "<html><body><script>self.__next_f.push([1,\"" + escapado + "\"])</script>"
        "</body></html>"
    )


def detalhe(ext=EXT):
    return {
        "id": ext, "name": "TimTheTatMan Gaming", "status": "active",
        "description": "d", "organization": {"name": "Reach"},
        "metrics": {"creatorCount": 89, "budgetSpentCents": 470000,
                    "budgetProgressBps": 4700, "totalViews": 1377788},
        "configuration": {
            "budget": 1_000_000,
            "content": {"category": "Gaming"},
            "rules": {"caption": {"hashtags": ["Tim"]}},
            "payoutModel": [{"platform": "youtube", "rateCents": 100,
                             "minPayoutCents": 0, "maxPayoutCents": 5000}],
        },
    }


class ExtractPublicMetricsTests(unittest.TestCase):
    def test_extrair_do_push_rsc_escapado(self):
        pub = extract_public_metrics(html_com_push(metrics_publico()))
        self.assertEqual(pub.get("metricsUpdatedAt"), "2026-12-23T23:48:05.000Z")
        self.assertEqual(len(pub.get("topClips") or []), 2)

    def test_sem_push_retorna_vazio(self):
        self.assertEqual(extract_public_metrics("<html>sem flight</html>"), {})


class NormalizeTopClipsTests(unittest.TestCase):
    def test_ordena_views_desc_e_mapeia_campos_do_golden(self):
        avisos: list[str] = []
        p = normalize_queries(
            {"campaigns/public-metrics": [metrics_publico()]}, warnings=avisos)
        self.assertEqual([c.user for c in p.top_clips], ["isaiah-vovp", "sem-video"])
        topo = p.top_clips[0]
        self.assertEqual(
            (topo.rank, topo.platform, topo.views, topo.submission_id),
            (1, "tiktok", 53192, "cefcc26d-65f2-4705-9bd6-c672452c7b5b"))
        self.assertTrue(topo.video_cdn.endswith(".mp4"))
        self.assertIsNone(p.top_clips[1].video_cdn)
        # normalize_queries copia a lista do chamador: o aviso vive em p.warnings.
        self.assertIn("top_clips_payload_so_traz_2_itens_top10_ainda_indisponivel",
                      p.warnings)

    def test_leaderboard_so_com_usuario_e_em_centavos(self):
        p = normalize_queries({"campaigns/public-metrics": [metrics_publico()]})
        self.assertEqual(len(p.leaderboard), 1)  # linha username=null fora
        self.assertEqual(p.leaderboard[0].user, "isaiah-vovp")
        self.assertEqual(p.leaderboard[0].earned_cents, 12124)
        self.assertEqual(p.leaderboard[0].total_views, 53192)

    def test_sem_10_itens_o_aviso_some(self):
        itens = [dict(CLIP_1, rank=i + 1, totalViews=1000 - i) for i in range(10)]
        avisos: list[str] = []
        p = normalize_queries(
            {"campaigns/public-metrics": [metrics_publico(topClips=itens)]},
            warnings=avisos)
        self.assertEqual(len(p.top_clips), 10)
        self.assertFalse(any("top_clips_payload" in w for w in avisos))

    def test_payload_ausente_nao_quebra(self):
        p = normalize_queries({"campaigns/detail": [detalhe()]})
        self.assertEqual(p.top_clips, [])
        self.assertEqual(p.leaderboard, [])


class ParseEProjecaoTests(unittest.TestCase):
    def _campaign(self, queries):
        parsed = parse_campaign(
            queries, external_id=EXT, captured_at=AGORA,
            inner_text="Budget\n$4,700 / $10,000\n")
        return parsed

    def test_parse_campaign_traz_top_clips_e_warning(self):
        parsed = self._campaign({
            "campaigns/detail": [detalhe()],
            "campaigns/public-metrics": [metrics_publico()],
        })
        self.assertEqual(len(parsed.campaign.top_clips), 2)
        self.assertEqual(parsed.campaign.top_clips[0].user, "isaiah-vovp")
        self.assertIn("top_clips_payload_so_traz_2_itens_top10_ainda_indisponivel",
                      parsed.campaign.warnings)

    def test_projecao_yaml_no_formato_do_golden(self):
        parsed = self._campaign({
            "campaigns/detail": [detalhe()],
            "campaigns/public-metrics": [metrics_publico()],
        })
        texto = projecao_campanha(parsed.campaign)
        dados = yaml.safe_load(texto.split("\n", 1)[1])
        self.assertEqual(dados["top_clips"][0]["user"], "isaiah-vovp")
        self.assertEqual(dados["top_clips"][0]["views"], 53192)
        self.assertEqual(dados["top_clips"][0]["platform"], "tiktok")
        self.assertEqual(dados["top_clips"][0]["submission_id"],
                         "cefcc26d-65f2-4705-9bd6-c672452c7b5b")
        self.assertIsNone(dados["top_clips"][1]["video_cdn"])
        self.assertEqual(dados["leaderboard"][0]["earned_cents"], 12124)

    def test_sem_payload_chave_ausente_e_json_antigo_carrega(self):
        parsed = self._campaign({"campaigns/detail": [detalhe()]})
        self.assertEqual(parsed.campaign.top_clips, [])
        texto = projecao_campanha(parsed.campaign)
        dados = yaml.safe_load(texto.split("\n", 1)[1])
        self.assertNotIn("top_clips", dados)
        antigo = parsed.campaign.to_dict()
        antigo.pop("top_clips", None)
        antigo.pop("leaderboard", None)
        de22 = Campaign.from_dict(antigo)
        self.assertEqual(de22.top_clips, [])
        self.assertEqual(de22.leaderboard, [])

    def test_roundtrip_atual_e_limpo_de_float(self):
        parsed = self._campaign({
            "campaigns/detail": [detalhe()],
            "campaigns/public-metrics": [metrics_publico()],
        })
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            escrever_projecao(pasta, parsed.campaign)
            dados = yaml.safe_load((pasta / "campanha.yaml").read_text(encoding="utf-8"))
            self.assertEqual(dados["top_clips"][0]["views"], 53192)
        relido = Campaign.from_json(parsed.campaign.to_json())
        self.assertEqual(relido.top_clips[0].user, "isaiah-vovp")
        self.assertEqual(relido.leaderboard[0].earned_cents, 12124)


if __name__ == "__main__":
    unittest.main()
