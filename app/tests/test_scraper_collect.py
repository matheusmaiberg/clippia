"""Rodada guillaume P3: `scraper collect <url>` — coleta explícita p/ a prateleira.

URL explícita do usuário = intenção: sem filtro RF20 (nem CPM abaixo do piso,
nem teto de pastas). Dedupe: pasta existente => `ja_existente`, zero escrita
e zero navegação. Provider/fetcher fakes, nenhum browser/rede real.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.scraper.cli import cmd_collect  # noqa: E402
from scraper.config import ScraperConfig  # noqa: E402
from scraper.ports import FetchResponse  # noqa: E402
from scraper.tick import run_collect_url  # noqa: E402

BASE = "https://contentrewards.com"
FUSO = timezone(timedelta(hours=-3))
AGORA = datetime(2026, 12, 15, 3, 18, 45, tzinfo=FUSO)
EXT = "43c7d7af-dc09-44cd-a88a-72dfc9d61a30"  # guillaume (rodada real)
CAPA_URL = "https://crusercontent.com/org/campaigns/thumbnails/capa.png"
CAPA_BYTES = b"\x89PNG\r\n\x1a\nfake-png-da-capa"


def relogio():
    return AGORA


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


def payload_detalhe(*, cpm=10):
    """Detalhe embedded; CPM 10¢ < piso de qualquer config — RF20 barraria."""
    return {
        "id": EXT,
        "name": "Dr. Guillaume Dulude - Psychology Clipping",
        "status": "active",
        "banner": CAPA_URL,
        "description": "Descrição pública",
        "organization": {"name": "Agência Teste"},
        "contentCategories": [{"name": "Entertainment"}],
        "metrics": {"creatorCount": 7},
        "configuration": {
            "budget": 1_050_000,
            "content": {"category": "Entertainment", "description": "Descrição pública"},
            "rules": {"caption": {"hashtags": ["DuludeClips"]}, "source": {"links": []}},
            "payoutModel": [
                {"platform": "youtube", "rateCents": cpm,
                 "minPayoutCents": 750, "maxPayoutCents": 50_000}
            ],
        },
    }


class FakeProvider:
    """BrowserProvider offline mínimo: detalhe embutido no HTML, sem fetch_json."""

    def __init__(self, dados):
        self._html = html_queries([("campaigns/detail", dados)])
        self._texto = f"{dados['name']}\nBudget\n$0 / $10,500\n"
        self.navigated: list[str] = []

    def navigate(self, url: str, *, timeout_ms: int = 30_000) -> None:
        self.navigated.append(url)

    def wait_for(self, selector: str, *, timeout_ms: int = 30_000) -> None:
        return None

    def wait_for_text(self, text, *, timeout_ms: int = 30_000) -> None:
        candidatos = (text,) if isinstance(text, str) else tuple(text)
        if not any(c in self._texto for c in candidatos):
            raise TimeoutError(f"texto não apareceu: {text}")

    def html(self, selector: str = "body") -> str:
        return self._html

    def inner_text(self, selector: str = "body") -> str:
        return self._texto

    def links(self, selector: str = "a") -> list[dict[str, str]]:
        return []


class FakeFetcher:
    def __init__(self):
        self.chamadas: list[str] = []

    def get(self, url, *, headers=None, timeout_s: int = 30) -> FetchResponse:
        self.chamadas.append(url)
        if url == CAPA_URL:
            return FetchResponse(status=200, body=CAPA_BYTES)
        return FetchResponse(status=404, body=b"nao encontrado")


def arvore(root: Path) -> dict[str, str]:
    import hashlib

    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[p.relative_to(root).as_posix()] = hashlib.sha1(p.read_bytes()).hexdigest()
    return out


class CollectUrlTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.raiz = Path(self._tmp.name) / "campaigns"
        self.raiz.mkdir(parents=True)
        self.url = f"{BASE}/c/campaigns/{EXT}"

    def coletar(self, provider, fetcher):
        return run_collect_url(
            self.raiz, self.url, config=ScraperConfig(),
            provider=provider, fetcher=fetcher, clock=relogio)

    def test_escreve_pasta_completa_mesmo_com_cpm_abaixo_do_piso(self):
        provider = FakeProvider(payload_detalhe(cpm=10))
        res = self.coletar(provider, FakeFetcher())
        self.assertEqual(res["status"], "coletada")
        self.assertEqual(res["external_id"], EXT)
        pasta = self.raiz / EXT
        self.assertTrue(pasta.is_dir())
        # vault: snapshot imutável + atual + histórico
        snaps = sorted((pasta / ".clippia" / "scraper" / "snapshots").glob("*.json"))
        self.assertEqual(len(snaps), 1)
        self.assertTrue((pasta / ".clippia" / "scraper" / "atual.json").is_file())
        historico = (pasta / ".clippia" / "scraper" / "historico.jsonl").read_text(encoding="utf-8")
        self.assertIn("2026-12-15T031845_43c7d7af", historico)  # raw_ref do snapshot
        # projeção + decisão candidata + capa
        projecao = yaml.safe_load((pasta / "campanha.yaml").read_text(encoding="utf-8"))
        self.assertEqual(projecao["external_id"], EXT)
        decisao = yaml.safe_load((pasta / "decisao.yaml").read_text(encoding="utf-8"))
        self.assertEqual(decisao["status"], "candidata")
        self.assertEqual((pasta / "capa.png").read_bytes(), CAPA_BYTES)
        # index regenerado com o id (G7)
        indice = (self.raiz / "index.yaml").read_text(encoding="utf-8")
        self.assertIn(EXT, indice)

    def test_segunda_coleta_mesma_url_nao_duplica_nem_navega(self):
        provider = FakeProvider(payload_detalhe())
        self.coletar(provider, FakeFetcher())
        antes = arvore(self.raiz)
        navegacoes = list(provider.navigated)
        res = self.coletar(provider, FakeFetcher())
        self.assertEqual(res["status"], "ja_existente")
        self.assertEqual(provider.navigated, navegacoes)  # zero navegação
        self.assertEqual(arvore(self.raiz), antes)       # zero escrita

    def test_cmd_collect_dedupe_antes_de_montar_provider(self):
        provider = FakeProvider(payload_detalhe())
        args = Namespace(url=self.url, dry_run=False)
        with redirect_stdout(StringIO()):
            res = cmd_collect(args, provider=provider, fetcher=FakeFetcher(),
                              shelf_root=self.raiz, clock=relogio)
        self.assertEqual(res["status"], "coletada")

        def fabrica_explosiva(config):  # dedupe nem monta provider
            raise AssertionError("provider não devia ser montado no dedupe")

        with redirect_stdout(StringIO()):
            res2 = cmd_collect(args, provider_factory=fabrica_explosiva,
                               shelf_root=self.raiz, clock=relogio)
        self.assertEqual(res2["status"], "ja_existente")

    def test_target_invalido_recusa_sem_escrever(self):
        with self.assertRaises(ValueError):
            run_collect_url(self.raiz, "https://example.com/sem-uuid",
                            provider=FakeProvider(payload_detalhe()),
                            fetcher=FakeFetcher(), clock=relogio)
        self.assertEqual(list(self.raiz.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
