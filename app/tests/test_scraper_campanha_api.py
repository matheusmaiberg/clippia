"""Coleta de UMA campanha só via API autenticada (sem HTML/DOM).

Provider fake roteia por URL: detalhe, envios por aba e pool/me.
Nenhum browser/rede real; YAML sempre em diretório temporário do teste.
"""
from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import yaml  # noqa: E402

from scraper.campanha_api import (  # noqa: E402
    CampanhaApiError,
    coletar_campanha,
    extrair_campaign_id,
)
from scraper.sources.browser_browse import BrowseProviderError  # noqa: E402

CAMP_A = "43c7d7af-dc09-44cd-a88a-72dfc9d61a30"
CAMP_B = "a3402d4f-c615-4805-b5b4-b00fa3572d99"
TS = datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)

DETALHE = {
    "id": CAMP_A,
    "name": "Guilherme Fake",
    "status": "active",
    "organization": {"name": "Agencia Fake"},
    "configuration": {"content": {"category": "Podcast"}},
    "metrics": {"budgetCents": 1000000, "budgetSpentCents": 1000, "creatorCount": 3},
    "payoutModel": {},
    "referenceMaterial": [],
}


def _entry(sub_id, campaign_id, status="pending"):
    return {"id": sub_id, "campaignId": campaign_id, "status": status}


class FakeProvider:
    def __init__(self):
        self.navegadas = []
        self.buscas = []
        self.fechado = False

    def navigate(self, url, *, timeout_ms=30_000):
        self.navegadas.append(url)

    def fetch_json(self, url):
        self.buscas.append(url)
        if "/api/campaign/campaigns/" in url:
            return {"success": True, "data": dict(DETALHE)}
        if "/api/submission/submissions?" in url:
            status = parse_qs(urlparse(url).query)["status"][0]
            if status == "pending":
                return {"data": [_entry("s1", CAMP_A), _entry("s2", CAMP_B)]}
            if status == "approved":
                return {"data": [_entry("s3", CAMP_A, "approved")]}
            return {"data": []}
        if "/api/submission/pools/" in url:
            return {"success": True, "data": {"poolId": "p1", "campaignId": CAMP_A}}
        raise AssertionError(f"URL inesperada: {url}")

    def close(self):
        self.fechado = True


class ColetarCampanhaTests(unittest.TestCase):
    def test_caminho_feliz_monta_yaml_parseado_da_api(self):
        prov = FakeProvider()
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "campanha.yaml"
            res = coletar_campanha(
                CAMP_A, out=out, provider=prov, clock=lambda: TS)
            self.assertTrue(out.is_file())
            dados = yaml.safe_load(out.read_text(encoding="utf-8"))
            self.assertEqual(dados["schema"], "clippia/scraper/campaign/1")
            self.assertEqual(dados["external_id"], CAMP_A)
            self.assertEqual(dados["title"], "Guilherme Fake")
            self.assertNotIn("_bruto_api", dados)
            self.assertEqual(res.bytes, out.stat().st_size)
            self.assertGreater(res.bytes, 0)
        # Navega 1x só p/ origem/sessão; detalhe sempre via API.
        self.assertEqual(
            prov.navegadas,
            [f"https://contentrewards.com/c/campaigns/{CAMP_A}"])
        self.assertIn(
            f"https://contentrewards.com/api/campaign/campaigns/{CAMP_A}",
            prov.buscas)
        self.assertTrue(prov.fechado)

    def test_browse_desconectado_recusa_nomeada_sem_escrever(self):
        def factory():
            raise BrowseProviderError(
                "provider_indisponivel", "provider_indisponivel: extensão browse não conectada")

        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "nao.yaml"
            with self.assertRaises(CampanhaApiError) as ctx:
                coletar_campanha(
                    CAMP_A, out=out, provider_factory=factory, clock=lambda: TS)
            self.assertEqual(ctx.exception.code, "provider_indisponivel")
            self.assertFalse(out.exists())

    def test_envios_filtrados_pela_campanha_e_completo_anexa_bruto(self):
        prov = FakeProvider()
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "campanha.yaml"
            res = coletar_campanha(
                CAMP_A, out=out, provider=prov, completo=True, clock=lambda: TS)
            dados = yaml.safe_load(out.read_text(encoding="utf-8"))
            bruto = dados["_bruto_api"]
            self.assertEqual(bruto["detail"]["id"], CAMP_A)
            self.assertEqual(
                [e["id"] for e in bruto["envios"]["pending"]], ["s1"])
            self.assertEqual(
                [e["id"] for e in bruto["envios"]["approved"]], ["s3"])
            self.assertEqual(bruto["envios"]["rejected"], [])
            self.assertEqual(bruto["pool"]["poolId"], "p1")
            self.assertEqual(
                res.contagens, {"pending": 1, "approved": 1, "rejected": 0})

    def test_sem_envios_sem_pool_nao_busca_essas_rotas(self):
        prov = FakeProvider()
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "campanha.yaml"
            res = coletar_campanha(
                CAMP_A, out=out, provider=prov, envios=False, pool=False,
                clock=lambda: TS)
            self.assertEqual(res.contagens, {})
            self.assertFalse(any("/api/submission/" in u for u in prov.buscas))

    def test_extrair_id_de_url_e_invalido(self):
        self.assertEqual(
            extrair_campaign_id(f"https://contentrewards.com/c/campaigns/{CAMP_B}?x=1"),
            CAMP_B)
        with self.assertRaises(CampanhaApiError) as ctx:
            extrair_campaign_id("sem-id")
        self.assertEqual(ctx.exception.code, "campaign_id_invalido")


if __name__ == "__main__":
    unittest.main()
