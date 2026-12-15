"""F6: canais Postiz sugeridos (CliPostizReader + suggest_channels + collector + CLI --postiz).

Gate G6.1: sugestão sem escrever `postiz` em campanha.json; grupo errado ou
plataforma ambígua = warning nomeado e zero chute.
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.models import Campaign, Channels  # noqa: E402
from scraper.sources.postiz import (  # noqa: E402
    CliPostizReader,
    PostizUnavailable,
    suggest_channels,
)

GOLDEN = Path(__file__).resolve().parent / "golden" / "scraper"
RYAN_ID = "0c325871-d6b5-48e5-a19b-1f8f75a4839c"
RYAN_URL = f"https://contentrewards.com/c/campaigns/{RYAN_ID}"
SEAN_ID = "4ea59b0e-dce1-4e30-bec6-f80164410c89"
SEAN_URL = f"https://contentrewards.com/c/campaigns/{SEAN_ID}"
CAPTURED = "2026-12-14T12:00:00-03:00"

GRUPOS = [
    {"id": "cust-1", "name": "Double Coverage"},
    {"id": "cust-2", "name": "Games"},
]


def integracoes_padrao():
    return [
        {"id": "tt1", "identifier": "tiktok", "disabled": False},
        {"id": "ig1", "identifier": "instagram", "disabled": False},
        {"id": "yt1", "identifier": "youtube", "disabled": False},
        {"id": "yt-off", "identifier": "youtube", "disabled": True},
    ]


def make_campaign(paid=("tiktok", "instagram", "youtube")):
    return Campaign(
        source="contentrewards",
        external_id=RYAN_ID,
        url=RYAN_URL,
        title="Teste X Influenciador",
        captured_at=CAPTURED,
        channels=Channels(paid_platforms=list(paid)),
    )


class FakeReader:
    """PostizReader fake: registra chamadas; pode explodir num método."""

    def __init__(self, grupos=None, integracoes=None, *, explode_em=None):
        self._grupos = [dict(g) for g in (grupos if grupos is not None else GRUPOS)]
        self._integracoes = [
            dict(i) for i in (integracoes if integracoes is not None else integracoes_padrao())
        ]
        self._explode_em = explode_em
        self.chamadas_groups = 0
        self.chamadas_list: list = []

    def list_groups(self):
        self.chamadas_groups += 1
        if self._explode_em == "groups":
            raise PostizUnavailable("postiz_timeout", "demorou")
        return [dict(g) for g in self._grupos]

    def list_integrations(self, group_id=None):
        self.chamadas_list.append(group_id)
        if self._explode_em == "list":
            raise RuntimeError("boom")
        return [dict(i) for i in self._integracoes]


class CliReaderTests(unittest.TestCase):
    def _runner(self, respostas, registro):
        def run(cmd, **kw):
            registro.append((list(cmd), dict(kw)))
            chave = next(a for a in cmd if a.startswith("integrations:"))
            saida, rc = respostas[chave]
            return SimpleNamespace(returncode=rc, stdout=saida, stderr="erro fake" if rc else "")

        return run

    def test_groups_comando_e_normalizacao(self):
        # exe="postiz-fake" (fora do PATH): sem o shim .cmd real da máquina,
        # que _comando transformaria em node+index.js como no postsend.
        registro = []
        runner = self._runner(
            {"integrations:groups": ("📦 grupos\n" + json.dumps(GRUPOS) + "\nrodape", 0)},
            registro,
        )
        reader = CliPostizReader(runner=runner, exe="postiz-fake")
        grupos = reader.list_groups()
        self.assertEqual(grupos, GRUPOS)
        cmd, kw = registro[0]
        self.assertEqual(cmd, ["postiz-fake", "integrations:groups"])
        self.assertTrue(kw.get("capture_output"))

    def test_list_com_group_e_sem_group(self):
        registro = []
        runner = self._runner({"integrations:list": (json.dumps(integracoes_padrao()), 0)}, registro)
        reader = CliPostizReader(runner=runner, exe="postiz-fake")
        self.assertEqual(len(reader.list_integrations("cust-1")), 4)
        self.assertEqual(registro[0][0], ["postiz-fake", "integrations:list", "--group", "cust-1"])
        reader.list_integrations()
        self.assertEqual(registro[1][0], ["postiz-fake", "integrations:list"])

    def test_rc_nao_zero_vira_erro_nomeado(self):
        reader = CliPostizReader(
            runner=lambda cmd, **kw: SimpleNamespace(returncode=3, stdout="{}", stderr="falhou")
        )
        with self.assertRaises(PostizUnavailable) as ctx:
            reader.list_groups()
        self.assertEqual(ctx.exception.code, "postiz_falha_3")

    def test_binario_ausente_e_timeout_viram_erro_nomeado(self):
        def sem_binario(cmd, **kw):
            raise FileNotFoundError("postiz")

        with self.assertRaises(PostizUnavailable) as ctx1:
            CliPostizReader(runner=sem_binario).list_groups()
        self.assertEqual(ctx1.exception.code, "postiz_binario_ausente")

        def lento(cmd, **kw):
            raise TimeoutError("estourou")

        with self.assertRaises(PostizUnavailable) as ctx2:
            CliPostizReader(runner=lento).list_groups()
        self.assertEqual(ctx2.exception.code, "postiz_timeout")

    def test_sem_json_e_json_nao_lista_viram_erro_nomeado(self):
        sem_json = CliPostizReader(
            runner=lambda cmd, **kw: SimpleNamespace(returncode=0, stdout="nada aqui", stderr="")
        )
        with self.assertRaises(PostizUnavailable) as ctx:
            sem_json.list_groups()
        self.assertEqual(ctx.exception.code, "postiz_saida_invalida")

        nao_lista = CliPostizReader(
            runner=lambda cmd, **kw: SimpleNamespace(returncode=0, stdout='{"id": 1}', stderr="")
        )
        with self.assertRaises(PostizUnavailable) as ctx2:
            nao_lista.list_groups()
        self.assertEqual(ctx2.exception.code, "postiz_saida_invalida")


class SuggestChannelsTests(unittest.TestCase):
    def test_grupo_por_id_exato(self):
        reader = FakeReader()
        res = suggest_channels(
            make_campaign(), {"postiz": {"group": "cust-1"}}, reader, influenciador="Outro"
        )
        self.assertEqual(res.group_id, "cust-1")
        self.assertEqual(reader.chamadas_list, ["cust-1"])
        self.assertEqual(
            [(s.platform, s.integration_id, s.origin) for s in res.suggestions],
            [("tiktok", "tt1", "postiz:groups"), ("instagram", "ig1", "postiz:groups"), ("youtube", "yt1", "postiz:groups")],
        )
        self.assertEqual(res.warnings, [])

    def test_grupo_por_nome_normalizado(self):
        res = suggest_channels(
            make_campaign(paid=("tiktok",)), {"postiz": {"group": "double-coverage"}}, FakeReader()
        )
        self.assertEqual(res.group_id, "cust-1")
        self.assertEqual(len(res.suggestions), 1)

    def test_fallback_nome_do_influenciador(self):
        res = suggest_channels(make_campaign(paid=("tiktok",)), {}, FakeReader(), influenciador="Games")
        self.assertEqual(res.group_id, "cust-2")
        self.assertEqual(res.suggestions[0].integration_id, "tt1")

    def test_grupo_ausente_zero_sugestoes_sem_listar_integracoes(self):
        reader = FakeReader()
        res = suggest_channels(
            make_campaign(), {"postiz": {"group": "Inexistente"}}, reader, influenciador="Double Coverage"
        )
        self.assertEqual(res.suggestions, [])
        self.assertEqual(res.warnings, ["canais_grupo_nao_encontrado"])
        self.assertEqual(reader.chamadas_list, [])

    def test_grupo_ambiguo_zero_sugestoes(self):
        reader = FakeReader(
            grupos=[{"id": "a", "name": "Games"}, {"id": "b", "name": "games"}]
        )
        res = suggest_channels(make_campaign(), {}, reader, influenciador="GAMES")
        self.assertEqual(res.suggestions, [])
        self.assertEqual(res.warnings, ["canais_grupo_ambiguo"])
        self.assertEqual(reader.chamadas_list, [])

    def test_sem_fonte_de_grupo_nao_chama_reader(self):
        reader = FakeReader()
        res = suggest_channels(make_campaign(), None, reader)
        self.assertEqual(res.suggestions, [])
        self.assertEqual(res.warnings, ["canais_grupo_sem_fonte"])
        self.assertEqual(reader.chamadas_groups, 0)

    def test_plataforma_ausente_warning_nomeado(self):
        res = suggest_channels(
            make_campaign(paid=("x",)), {"postiz": {"group": "cust-1"}}, FakeReader()
        )
        self.assertEqual(res.suggestions, [])
        self.assertEqual(res.warnings, ["integracao_ausente:x"])

    def test_plataforma_ambigua_warning_nomeado(self):
        integracoes = integracoes_padrao() + [
            {"id": "tt2", "identifier": "tiktok", "disabled": False}
        ]
        res = suggest_channels(
            make_campaign(paid=("tiktok", "instagram")),
            {"postiz": {"group": "cust-1"}},
            FakeReader(integracoes=integracoes),
        )
        self.assertEqual([s.platform for s in res.suggestions], ["instagram"])
        self.assertEqual(res.warnings, ["integracao_ambigua:tiktok"])

    def test_desabilitada_fora_da_contagem(self):
        # youtube tem 1 ligada (yt1) + 1 desligada (yt-off): ok, sem ambiguidade.
        res = suggest_channels(
            make_campaign(paid=("youtube",)), {"postiz": {"group": "cust-1"}}, FakeReader()
        )
        self.assertEqual([s.integration_id for s in res.suggestions], ["yt1"])
        self.assertEqual(res.warnings, [])
        # só desligada -> ausente.
        res2 = suggest_channels(
            make_campaign(paid=("youtube",)),
            {"postiz": {"group": "cust-1"}},
            FakeReader(integracoes=[{"id": "yt-off", "identifier": "youtube", "disabled": True}]),
        )
        self.assertEqual(res2.suggestions, [])
        self.assertEqual(res2.warnings, ["integracao_ausente:youtube"])

    def test_sem_plataformas_pagas_zero_sem_chamar_reader(self):
        reader = FakeReader()
        res = suggest_channels(
            make_campaign(paid=()), {"postiz": {"group": "cust-1"}}, reader
        )
        self.assertEqual(res.suggestions, [])
        self.assertEqual(res.warnings, [])
        self.assertEqual(reader.chamadas_groups, 0)

    def test_nunca_escreve_nem_muta_campaign_ou_cfg(self):
        campaign = make_campaign()
        cfg = {"postiz": {"group": "cust-1"}, "outra": [1, 2]}
        cfg_antes = json.loads(json.dumps(cfg))
        res = suggest_channels(campaign, cfg, FakeReader(), influenciador="Games")
        self.assertEqual(cfg, cfg_antes)
        self.assertEqual(campaign.channels.suggested, [])
        self.assertEqual(len(res.suggestions), 3)


# --- collector com reader fake -------------------------------------------------

def load_queries(name):
    return json.loads((GOLDEN / name).read_text(encoding="utf-8"))["queries"]


def html_from_queries(queries, campaign_id):
    scripts = []
    for key, data in queries.items():
        query = {
            "queryKey": [key, {"campaignId": campaign_id}],
            "state": {"data": data, "status": "success"},
        }
        payload = json.dumps(query, ensure_ascii=False, separators=(",", ":"))
        scripts.append(f'<script type="application/json">{payload}</script>')
    return "<html><body>" + "".join(scripts) + "</body></html>"


class FakeProvider:
    def __init__(self, html="", text=""):
        self._html, self._text = html, text

    def navigate(self, url, *, timeout_ms=30_000):
        pass

    def inner_text(self, selector="body"):
        return self._text

    def links(self, selector="a"):
        return []

    def wait_for(self, selector, *, timeout_ms=30_000):
        pass

    def wait_for_text(self, text, *, timeout_ms=30_000):
        candidates = (text,) if isinstance(text, str) else tuple(text)
        if not any(c in self._text for c in candidates):
            raise TimeoutError("sem texto")

    def html(self, selector="body"):
        return self._html


class Locator:
    def __init__(self, root):
        self.root = root

    def locate(self, reference):
        return self.root


SEAN_INNER = "$5,000 Double Coverage x Sean O'Malley\nBudget\n$542 / $5,000\nLaunched 3 days ago\n"
SEAN_PLATAS = ("tiktok", "instagram", "youtube", "x")


class CollectorChannelsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "campanha"
        self.reader = FakeReader(
            grupos=[{"id": "g1", "name": "Sean O'Malley"}],
            integracoes=[
                {"id": f"{p}-id", "identifier": p, "disabled": False} for p in SEAN_PLATAS
            ],
        )

    def _collect(self, reader, **kw):
        from scraper.sources.contentrewards import ContentRewardsCollector
        from scraper.vault import SnapshotVault

        provider = FakeProvider(
            html=html_from_queries(load_queries("sean-2026-12-14T040546_queries.json"), SEAN_ID),
            text=SEAN_INNER,
        )
        vault = SnapshotVault(Locator(self.root))
        moment = datetime.fromisoformat("2026-12-14T04:05:46-03:00")
        collector = ContentRewardsCollector(
            provider, vault, clock=lambda: moment, postiz_reader=reader, **kw
        )
        return collector.collect("sean-omalley", SEAN_ID), vault

    def test_sugestoes_no_atual_sem_escrever_campanha_json(self):
        result, vault = self._collect(self.reader, influenciador="Sean O'Malley")
        atual = json.loads((vault.root("sean-omalley") / "atual.json").read_text(encoding="utf-8"))
        sugeridos = atual["channels"]["suggested"]
        self.assertEqual(
            {(s["platform"], s["integration_id"], s["origin"]) for s in sugeridos},
            {(p, f"{p}-id", "postiz:groups") for p in SEAN_PLATAS},
        )
        self.assertFalse((self.root / ".clippia" / "campanha.json").exists())

    def test_falha_do_reader_vira_warning_sem_derrubar_coleta(self):
        reader = FakeReader(grupos=[{"id": "g1", "name": "Sean"}], explode_em="list")
        result, vault = self._collect(
            reader, postiz_cfg={"postiz": {"group": "g1"}}
        )
        self.assertEqual(result.campaign.channels.suggested, [])
        self.assertTrue(any(w.startswith("canais_falha:") for w in result.warnings), result.warnings)
        atual = json.loads((vault.root("sean-omalley") / "atual.json").read_text(encoding="utf-8"))
        self.assertEqual(atual["channels"]["suggested"], [])
        self.assertTrue(any(w.startswith("canais_falha:") for w in atual["warnings"]))

    def test_grupo_nao_encontrado_vira_warning_canais(self):
        result, _ = self._collect(self.reader, influenciador="Marca Errada")
        self.assertEqual(result.campaign.channels.suggested, [])
        self.assertIn("canais_grupo_nao_encontrado", result.warnings)


# --- CLI `scraper project --postiz` --------------------------------------------

class CliPostizTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.root = self.base / "campanha"
        (self.root / "documentos").mkdir(parents=True)
        cfg = self.root / ".clippia" / "campanha.json"
        cfg.parent.mkdir(parents=True)
        cfg.write_text(
            json.dumps({"hashtags_base": [], "postiz": {"group": "g1"}}) + "\n", encoding="utf-8"
        )
        self.snapshot = self._snapshot()

    def _snapshot(self):
        fixture = json.loads((GOLDEN / "2026-12-14T021114_queries.json").read_text(encoding="utf-8"))
        queries = {k: [v] for k, v in fixture["queries"].items()}
        snap = {
            "queries": queries,
            "inner_text": "Orçamento\n$3.362 / $5.000\n",
            "links": [],
            "url": RYAN_URL,
            "captured_at": CAPTURED,
        }
        p = self.base / "snapshot.json"
        p.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
        return p

    def _reader_para_snapshot(self):
        from factories.scraper.cli import _campanha_do_snapshot, _carregar_snapshot

        snap = _carregar_snapshot(str(self.snapshot))
        paid = _campanha_do_snapshot(snap, "teste").channels.paid_platforms
        return FakeReader(
            grupos=[{"id": "g1", "name": "Qualquer"}],
            integracoes=[
                {"id": f"{p}-id", "identifier": p, "disabled": False} for p in paid
            ],
        ), paid

    def _executar(self, reader, dry_run=False):
        from core.paths import Campaign as CoreCampaign
        from factories.scraper import cli

        saida = io.StringIO()
        args = SimpleNamespace(
            campaign="ryan-serhant",
            snapshot=str(self.snapshot),
            dry_run=dry_run,
            rollback=None,
            postiz=True,
            folder_art=False,
            cover_file=None,
        )
        with mock.patch.object(
            CoreCampaign, "find", classmethod(lambda cls, name: SimpleNamespace(root=self.root, influenciador=""))
        ), redirect_stdout(saida):
            retorno = cli.cmd_project(args, postiz_reader=reader)
        return retorno, saida.getvalue()

    def test_postiz_imprime_e_retorna_sugestoes_sem_tocar_postiz(self):
        reader, paid = self._reader_para_snapshot()
        cfg_antes = (self.root / ".clippia" / "campanha.json").read_bytes()
        retorno, texto = self._executar(reader)
        self.assertEqual([s["platform"] for s in retorno["canais_sugeridos"]], paid)
        self.assertEqual(retorno["canais_warnings"], [])
        for p in paid:
            self.assertIn(p, texto)
        cfg = json.loads((self.root / ".clippia" / "campanha.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["postiz"], {"group": "g1"})
        self.assertNotEqual(cfg_antes, b"")  # sanidade; conteúdo semântico acima

    def test_postiz_dry_run_le_reader_e_zero_escrita(self):
        reader, paid = self._reader_para_snapshot()
        antes = {
            p.relative_to(self.root).as_posix(): hashlib.sha1(p.read_bytes()).hexdigest()
            for p in sorted(self.root.rglob("*")) if p.is_file()
        }
        retorno, _ = self._executar(reader, dry_run=True)
        depois = {
            p.relative_to(self.root).as_posix(): hashlib.sha1(p.read_bytes()).hexdigest()
            for p in sorted(self.root.rglob("*")) if p.is_file()
        }
        self.assertEqual(antes, depois)
        self.assertEqual(len(retorno["canais_sugeridos"]), len(paid))
        self.assertGreater(reader.chamadas_groups, 0)

    def test_postiz_falha_do_reader_vira_warning_no_relatorio(self):
        retorno, texto = self._executar(FakeReader(explode_em="groups"))
        self.assertTrue(any(w.startswith("canais_falha:") for w in retorno["canais_warnings"]))
        self.assertIn("canais_falha:", texto)


if __name__ == "__main__":
    unittest.main()
