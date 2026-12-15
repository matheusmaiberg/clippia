"""F4: briefs externos (gdoc/webtext) + extração de episódios (gate G4)."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.models import Campaign, Episode  # noqa: E402
from scraper.parse.campaign import parse_campaign  # noqa: E402
from scraper.parse.episodes import (  # noqa: E402
    extract_episode_refs,
    merge_episode_refs,
    sanitize_url,
    sanitize_urls_in_text,
)
from scraper.ports import FetchResponse  # noqa: E402
from scraper.sources.contentrewards import ContentRewardsCollector  # noqa: E402
from scraper.sources.gdoc import (  # noqa: E402
    GdocUnavailable,
    doc_id_from_url,
    export_url,
    fetch_gdoc_text,
)
from scraper.sources.webtext import WebtextUnavailable, fetch_webtext, strip_html  # noqa: E402
from scraper.vault import SnapshotVault  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden" / "scraper"
RYAN_ID = "0c325871-d6b5-48e5-a19b-1f8f75a4839c"
SEAN_ID = "4ea59b0e-dce1-4e30-bec6-f80164410c89"
RYAN_URL = f"https://contentrewards.com/c/campaigns/{RYAN_ID}"
SEAN_URL = f"https://contentrewards.com/c/campaigns/{SEAN_ID}"
DOC_ID = "1jxwAkUtRsSvCMgxImRMNbHHTWz09fdYb"
DOC_URL = f"https://docs.google.com/document/d/{DOC_ID}/edit?usp=sharing"
DRIVE_ID = "1glTrGbI_bcBmnQ1nrG937jTjr_9hycmW"
INNER_PT = (
    "Theinsidedeal X Ryan Serhant Clipping\nClipUp Official\nBusiness Podcast\n"
    "Lançada há 1 semana\nOrçamento\n$3.362 / $5.000\nAté $1,25 por 1K\n"
)
INNER_EN = (
    "$5,000 Double Coverage x Sean O'Malley\nReach\nBudget\n$542 / $5,000\n"
    "Launched 3 days ago\nCaption must include #DoubleCoverage\n"
)


class FakeFetcher:
    """Fetcher offline: rotas url->FetchResponse, registra pedidos, 404 default."""

    def __init__(self, routes=None, *, exc=None):
        self.routes = dict(routes or {})
        self.exc = exc
        self.requested: list[str] = []

    def get(self, url, *, headers=None, timeout_s=30):
        self.requested.append(url)
        if self.exc is not None:
            raise self.exc
        return self.routes.get(url, FetchResponse(404, b"not found"))


class FakeProvider:
    """BrowserProvider offline (mesmo contrato dos testes F2 do collector)."""

    def __init__(self, *, html: str = "", text: str = "", links=None):
        self._html = html
        self._text = text
        self._links = list(links or [])
        self.navigated: list[str] = []

    def navigate(self, url: str, *, timeout_ms: int = 30_000) -> None:
        self.navigated.append(url)

    def inner_text(self, selector: str = "body") -> str:
        return self._text

    def links(self, selector: str = "a") -> list[dict[str, str]]:
        return [dict(link) for link in self._links]

    def wait_for(self, selector: str, *, timeout_ms: int = 30_000) -> None:
        return None

    def wait_for_text(self, text, *, timeout_ms: int = 30_000) -> None:
        candidates = (text,) if isinstance(text, str) else tuple(text)
        if not any(c in self._text for c in candidates):
            raise TimeoutError(f"texto não apareceu: {text}")

    def html(self, selector: str = "body") -> str:
        return self._html


class Locator:
    def __init__(self, root: Path):
        self.root = root

    def locate(self, reference: str) -> Path:
        return self.root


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


def make_collector(provider, root: Path, fetcher=None, captured: str = "2026-12-14T02:11:14-03:00"):
    vault = SnapshotVault(Locator(root))
    moment = datetime.fromisoformat(captured)
    collector = ContentRewardsCollector(provider, vault, clock=lambda: moment, fetcher=fetcher)
    return collector, vault


class SanitizeTests(unittest.TestCase):
    def test_remove_token_like_preservando_o_resto(self):
        self.assertEqual(
            sanitize_url("https://www.dropbox.com/scl/fi/x/f.mp4?rlkey=zzz&dl=0&st=tok"),
            "https://www.dropbox.com/scl/fi/x/f.mp4?dl=0",
        )
        self.assertEqual(
            sanitize_url("https://youtu.be/5nNJtvwZYPo?si=abc"),
            "https://youtu.be/5nNJtvwZYPo",
        )
        self.assertEqual(
            sanitize_url("https://www.youtube.com/watch?v=5nNJtvwZYPo&si=abc&t=1"),
            "https://www.youtube.com/watch?v=5nNJtvwZYPo&t=1",
        )
        self.assertEqual(
            sanitize_url("https://example.com/?ouid=1&RLKEY=2&keep=3"),
            "https://example.com/?keep=3",
        )

    def test_remove_token_like_por_padrao_no_nome_do_parametro(self):
        # Fix round 1 (I2): além da lista fechada, casa token|auth|sig|key|
        # secret|session|credential no nome do parâmetro (case-insensitive).
        for url in (
            "https://ex.com/p?token=segredo&x=1",
            "https://ex.com/p?access_token=segredo&x=1",
            "https://ex.com/p?sig=segredo&x=1",
            "https://ex.com/p?key=segredo&x=1",
            "https://ex.com/p?client_secret=segredo&x=1",
            "https://ex.com/p?sessionid=segredo&x=1",
            "https://ex.com/p?credentials=segredo&x=1",
            "https://ex.com/p?auth_token=segredo&x=1",
            "https://ex.com/p?TOKEN=segredo&x=1",
            "https://ex.com/p?monkey=1&x=2",
        ):
            limpa = sanitize_url(url)
            self.assertNotIn("segredo", limpa, url)
            self.assertTrue(limpa.endswith("?x=1") or limpa.endswith("?x=2"), url)

    def test_remove_fragmento_e_userinfo_da_url(self):
        # Fix round 1 (I2): fragmento e userinfo nunca sobrevivem à reconstrução.
        self.assertEqual(
            sanitize_url("https://ex.com/p?x=1#access_token=segredo"),
            "https://ex.com/p?x=1",
        )
        self.assertEqual(
            sanitize_url("https://user:pass@ex.com/p?x=1"),
            "https://ex.com/p?x=1",
        )
        self.assertEqual(
            sanitize_url("https://user:pass@ex.com:8443/p#frag"),
            "https://ex.com:8443/p",
        )
        texto = sanitize_urls_in_text(
            "veja https://user:pass@ex.com/p?token=segredo#access_token=x fim"
        )
        self.assertNotIn("pass", texto)
        self.assertNotIn("segredo", texto)
        self.assertNotIn("access_token", texto)

    def test_sanitize_urls_em_texto_preserva_pontuacao_final(self):
        texto = "veja https://youtu.be/5nNJtvwZYPo?si=abc. fim"
        self.assertEqual(
            sanitize_urls_in_text(texto),
            "veja https://youtu.be/5nNJtvwZYPo. fim",
        )


class EpisodeRefTests(unittest.TestCase):
    def test_brief_real_ryan_detecta_youtube_e_drive_sem_pasta(self):
        brief = (GOLDEN / "2026-12-14T004311_brief.txt").read_text(encoding="utf-8")
        eps = extract_episode_refs(brief, origin="gdoc")
        self.assertEqual(
            [(e.kind, e.video_id, e.file, e.origin) for e in eps],
            [
                ("youtube", "5nNJtvwZYPo", "raw.mp4", "gdoc"),
                ("drive", DRIVE_ID, f"{DRIVE_ID}.mp4", "gdoc"),
            ],
        )
        self.assertTrue(all(e.title == "" and e.duration_text == "" for e in eps))

    def test_youtube_watch_shorts_e_short_id_invalido_nao_trunca(self):
        texto = (
            "a https://www.youtube.com/watch?v=5nNJtvwZYPo&t=42s\n"
            "b https://www.youtube.com/shorts/AAAAAAAAAAA\n"
            "c https://youtu.be/CCCCCCCCCCCC\n"  # 12 chars: não trunca p/ 11
            "d https://www.youtube.com/watch?v=curto\n"
            "e solto 5nNJtvwZYPo sem URL\n"
        )
        eps = extract_episode_refs(texto, origin="rules_page")
        self.assertEqual(
            [(e.kind, e.video_id) for e in eps],
            [("youtube", "5nNJtvwZYPo"), ("youtube", "AAAAAAAAAAA")],
        )

    def test_dedupe_kind_id_na_ordem_do_texto(self):
        texto = (
            "https://youtu.be/5nNJtvwZYPo?si=x https://www.youtube.com/watch?v=5nNJtvwZYPo "
            "https://drive.google.com/file/d/1glTrGbI_bcBmnQ1nrG937jTjr_9hycmW/view "
            "https://drive.google.com/file/d/1glTrGbI_bcBmnQ1nrG937jTjr_9hycmW/view?usp=sharing"
        )
        eps = extract_episode_refs(texto, origin="gdoc")
        self.assertEqual([e.video_id for e in eps], ["5nNJtvwZYPo", DRIVE_ID])

    def test_dropbox_scl_titulo_limpo_do_arquivo(self):
        texto = (
            "https://www.dropbox.com/scl/fi/5pmp8cuycl7abrz8kk43y/"
            "Only-10-of-Reality-Is-Physical_001_1080p.mp4?dl=0&rlkey=segredo"
        )
        (ep,) = extract_episode_refs(texto, origin="gdoc")
        self.assertEqual(ep.kind, "dropbox")
        self.assertEqual(ep.video_id, "5pmp8cuycl7abrz8kk43y")
        self.assertEqual(ep.title, "Only 10 of Reality Is Physical 001 1080p")
        self.assertEqual(ep.file, "raw.mp4")

    def test_texto_sem_link_e_regras_sean_sem_episodio_fantasma(self):
        self.assertEqual(extract_episode_refs("texto qualquer, sem link nenhum", origin="gdoc"), [])
        self.assertEqual(extract_episode_refs("", origin="gdoc"), [])
        sean = (GOLDEN / "sean-regras-bruto.txt").read_text(encoding="utf-8")
        self.assertIn("Mystic Zach", sean)  # fixture saneada, texto real de regras
        self.assertEqual(extract_episode_refs(sean, origin="rules_page"), [])

    def test_merge_replaneja_arquivos_globalmente(self):
        g1 = extract_episode_refs("https://youtu.be/AAAAAAAAAAA", origin="gdoc")
        g2 = extract_episode_refs(
            "https://youtu.be/AAAAAAAAAAA https://youtu.be/BBBBBBBBBBB", origin="rules_page"
        )
        merged = merge_episode_refs([g1, g2])
        self.assertEqual(
            [(e.video_id, e.file) for e in merged],
            [("AAAAAAAAAAA", "raw.mp4"), ("BBBBBBBBBBB", "BBBBBBBBBBB.mp4")],
        )


class GdocTests(unittest.TestCase):
    def test_doc_id_e_url_de_export(self):
        self.assertEqual(doc_id_from_url(DOC_URL), DOC_ID)
        self.assertIsNone(doc_id_from_url("https://example.com/foo"))
        self.assertIsNone(doc_id_from_url(""))
        self.assertEqual(
            export_url(DOC_ID),
            f"https://docs.google.com/document/d/{DOC_ID}/export?format=txt",
        )

    def test_fetch_ok_usa_url_de_export(self):
        fetcher = FakeFetcher({export_url(DOC_ID): FetchResponse(200, "Olá brief".encode("utf-8"))})
        self.assertEqual(fetch_gdoc_text(DOC_URL, fetcher), "Olá brief")
        self.assertEqual(fetcher.requested, [export_url(DOC_ID)])

    def test_falhas_sao_erros_nomeados(self):
        casos = [
            (FakeFetcher({export_url(DOC_ID): FetchResponse(404, b"no")}), "gdoc_http_404"),
            (FakeFetcher({export_url(DOC_ID): FetchResponse(200, b"  \n")}), "gdoc_vazio"),
            (
                FakeFetcher({export_url(DOC_ID): FetchResponse(200, b"<html>Sign in</html>")}),
                "gdoc_login_ou_html",
            ),
            (FakeFetcher({}, exc=RuntimeError("boom")), "gdoc_falha_fetch"),
        ]
        for fetcher, code in casos:
            with self.assertRaises(GdocUnavailable) as ctx:
                fetch_gdoc_text(DOC_URL, fetcher)
            self.assertEqual(ctx.exception.code, code)
        fetcher = FakeFetcher()
        with self.assertRaises(GdocUnavailable) as ctx:
            fetch_gdoc_text("https://example.com/sem-doc", fetcher)
        self.assertEqual(ctx.exception.code, "gdoc_url_invalida")
        self.assertEqual(fetcher.requested, [])


HTML_SAMPLE = (
    "<html><head><title>TituloHead</title><style>.x{color:red}</style>"
    "<script>var segredo=1;</script></head><body><h1>Regras</h1>"
    '<p>Use <a href="https://youtu.be/5nNJtvwZYPo?si=abc">o episodio</a> completo.</p>'
    "<p>Sem IA.</p></body></html>"
)


class WebtextTests(unittest.TestCase):
    def test_strip_ignora_script_style_head_e_mantem_href(self):
        texto = strip_html(HTML_SAMPLE)
        self.assertNotIn("segredo", texto)
        self.assertNotIn("color:red", texto)
        self.assertNotIn("TituloHead", texto)
        self.assertIn("Regras", texto)
        self.assertIn("https://youtu.be/5nNJtvwZYPo?si=abc", texto)
        self.assertIn("Sem IA.", texto)

    def test_fetch_ok_e_falhas_nomeadas(self):
        url = "https://reachclipping.com/SeanOMalley"
        fetcher = FakeFetcher({url: FetchResponse(200, HTML_SAMPLE.encode("utf-8"))})
        self.assertIn("Regras", fetch_webtext(url, fetcher))
        self.assertEqual(fetcher.requested, [url])
        with self.assertRaises(WebtextUnavailable) as ctx:
            fetch_webtext(url, FakeFetcher())
        self.assertEqual(ctx.exception.code, "webtext_http_404")
        vazio = FakeFetcher({url: FetchResponse(200, b"<html><body><script>x</script></body></html>")})
        with self.assertRaises(WebtextUnavailable) as ctx:
            fetch_webtext(url, vazio)
        self.assertEqual(ctx.exception.code, "webtext_vazio")
        with self.assertRaises(WebtextUnavailable) as ctx:
            fetch_webtext(url, FakeFetcher(exc=RuntimeError("boom")))
        self.assertEqual(ctx.exception.code, "webtext_falha_fetch")


class ParseCampaignEpisodesTests(unittest.TestCase):
    def test_parse_campaign_aceita_episodios_opcionais(self):
        queries = {k: [v] for k, v in load_queries("2026-12-14T021114_queries.json").items()}
        brief = (GOLDEN / "2026-12-14T004311_brief.txt").read_text(encoding="utf-8")
        eps = extract_episode_refs(brief, origin="gdoc")
        parsed = parse_campaign(
            queries, external_id=RYAN_ID, url=RYAN_URL, captured_at="2026-12-14T02:11:14-03:00",
            inner_text=INNER_PT, episodes=eps,
        )
        self.assertEqual([e.video_id for e in parsed.campaign.episodes], ["5nNJtvwZYPo", DRIVE_ID])
        sem = parse_campaign(
            queries, external_id=RYAN_ID, url=RYAN_URL, captured_at="2026-12-14T02:11:14-03:00",
            inner_text=INNER_PT,
        )
        self.assertEqual(sem.campaign.episodes, [])

    def _gurudev_queries(self):
        fixture = json.loads(
            (GOLDEN / "gurudev-2026-12-14_queries.json").read_text(encoding="utf-8")
        )
        return fixture, {"campaigns/detail": [fixture["queries"]["campaigns/detail"]]}

    def test_gurudev_colhe_dropbox_de_rules_source_links(self):
        # Fix round 1 (I3a): links de configuration.rules.source.links viram
        # episódios com origin="payload_rules".
        fixture, queries = self._gurudev_queries()
        parsed = parse_campaign(
            queries, external_id=fixture["campaign_id"],
            captured_at="2026-12-14T04:11:00-03:00", inner_text="Budget",
        )
        eps = parsed.campaign.episodes
        ids = ["5pmp8cuycl7abrz8kk43y", "o9ru794pu8bksvo99mfwx", "k9mfil09yvflbwxy6jkh6"]
        self.assertEqual(
            [(e.kind, e.video_id, e.origin) for e in eps],
            [("dropbox", i, "payload_rules") for i in ids],
        )
        self.assertEqual(
            [e.file for e in eps],
            ["raw.mp4", f"{ids[1]}.mp4", f"{ids[2]}.mp4"],
        )

    def test_payload_rules_mescla_com_recebidos_recebidos_primeiro(self):
        fixture, queries = self._gurudev_queries()
        recebidos = [
            Episode(kind="youtube", video_id="5nNJtvwZYPo", file="raw.mp4", origin="gdoc"),
            Episode(kind="dropbox", video_id="5pmp8cuycl7abrz8kk43y", origin="gdoc"),
        ]
        parsed = parse_campaign(
            queries, external_id=fixture["campaign_id"],
            captured_at="2026-12-14T04:11:00-03:00", inner_text="Budget",
            episodes=recebidos,
        )
        # recebidos primeiro (dedupe: o dropbox repetido do payload sai);
        # file replanejado sobre a lista mesclada.
        self.assertEqual(
            [(e.video_id, e.origin, e.file) for e in parsed.campaign.episodes],
            [
                ("5nNJtvwZYPo", "gdoc", "raw.mp4"),
                ("5pmp8cuycl7abrz8kk43y", "gdoc", "5pmp8cuycl7abrz8kk43y.mp4"),
                ("o9ru794pu8bksvo99mfwx", "payload_rules", "o9ru794pu8bksvo99mfwx.mp4"),
                ("k9mfil09yvflbwxy6jkh6", "payload_rules", "k9mfil09yvflbwxy6jkh6.mp4"),
            ],
        )


class CollectorBriefsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "campanha"

    def _ryan_provider(self):
        seed = json.loads((GOLDEN / "2026-12-14T004311_0c325871.json").read_text(encoding="utf-8"))
        return FakeProvider(
            html=html_from_queries(load_queries("2026-12-14T021114_queries.json"), RYAN_ID, escaped=True),
            text=INNER_PT,
            links=seed["links"],
        )

    def test_ryan_com_fetcher_popula_episodios_gdoc_e_snapshot_sanitizado(self):
        brief_bytes = (GOLDEN / "2026-12-14T004311_brief.txt").read_bytes()
        fetcher = FakeFetcher({export_url(DOC_ID): FetchResponse(200, brief_bytes)})
        collector, vault = make_collector(self._ryan_provider(), self.root, fetcher=fetcher)
        result = collector.collect("ryan-serhant", RYAN_URL)

        self.assertEqual(fetcher.requested, [export_url(DOC_ID)])
        self.assertEqual(
            [(e.kind, e.video_id, e.file, e.origin) for e in result.campaign.episodes],
            [
                ("youtube", "5nNJtvwZYPo", "raw.mp4", "gdoc"),
                ("drive", DRIVE_ID, f"{DRIVE_ID}.mp4", "gdoc"),
            ],
        )
        self.assertEqual(len(result.briefs), 1)
        brief = result.briefs[0]
        self.assertEqual(brief.origin, "gdoc")
        self.assertNotIn("si=lVne", brief.text)
        self.assertEqual(
            brief.sha256, hashlib.sha256(brief.text.encode("utf-8")).hexdigest()
        )
        self.assertNotIn("brief_fetch_failed:docs.google.com", result.warnings)
        snapshot_text = result.snapshot_path.read_text(encoding="utf-8")
        self.assertNotIn("si=lVne", snapshot_text)
        self.assertIn('"briefs"', snapshot_text)
        atual = vault.root("ryan-serhant") / "atual.json"
        self.assertEqual(Campaign.from_json(atual.read_text(encoding="utf-8")), result.campaign)

    def test_fetcher_falhando_coleta_sobrevive_com_warning_nomeado(self):
        collector, _ = make_collector(self._ryan_provider(), self.root, fetcher=FakeFetcher())
        result = collector.collect("ryan-serhant", RYAN_URL)
        self.assertEqual(result.campaign.episodes, [])
        self.assertEqual(result.briefs, ())
        self.assertIn("brief_fetch_failed:docs.google.com", result.warnings)
        self.assertIn("brief_fetch_failed:docs.google.com", result.campaign.warnings)

    def test_sem_fetcher_sem_mudanca_e_brief_sem_episodio_avisa(self):
        collector, _ = make_collector(self._ryan_provider(), self.root)
        result = collector.collect("ryan-serhant", RYAN_URL)
        self.assertEqual(result.campaign.episodes, [])
        self.assertEqual(result.briefs, ())

        fetcher = FakeFetcher({export_url(DOC_ID): FetchResponse(200, "sem links aqui".encode())})
        collector2, _ = make_collector(
            self._ryan_provider(), self.root, fetcher=fetcher, captured="2026-12-14T03:00:00-03:00"
        )
        # snapshot 2 tem id novo pelo relógio; a coleta é a mesma Ryan
        result2 = collector2.collect("ryan-serhant", RYAN_URL)
        self.assertEqual(result2.campaign.episodes, [])
        self.assertIn("episodes_missing", result2.warnings)

    def test_sean_pagina_de_regras_via_webtext_popula_episodios(self):
        links = [
            {"href": "https://reachclipping.com/SeanOMalley", "text": "Rules & Requirements (Reach)"},
        ]
        provider = FakeProvider(
            html=html_from_queries(load_queries("sean-2026-12-14T040546_queries.json"), SEAN_ID, escaped=False),
            text=INNER_EN,
            links=links,
        )
        fetcher = FakeFetcher(
            {"https://reachclipping.com/SeanOMalley": FetchResponse(200, HTML_SAMPLE.encode("utf-8"))}
        )
        collector, _ = make_collector(
            provider, self.root, fetcher=fetcher, captured="2026-12-14T04:05:46-03:00"
        )
        result = collector.collect("sean-omalley", SEAN_ID)
        self.assertEqual(
            [(e.kind, e.video_id, e.origin) for e in result.campaign.episodes],
            [("youtube", "5nNJtvwZYPo", "rules_page")],
        )
        self.assertEqual([b.origin for b in result.briefs], ["rules_page"])

    def _sean_provider(self, links, text=INNER_EN):
        return FakeProvider(
            html=html_from_queries(load_queries("sean-2026-12-14T040546_queries.json"), SEAN_ID, escaped=False),
            text=text,
            links=links,
        )

    def test_brief_com_token_fragmento_userinfo_nao_vaza(self):
        # Fix round 1 (I2): token/fragmento/userinfo dentro do texto do brief
        # não entram no FetchedBrief nem no snapshot; episódio continua saindo.
        html_token = (
            "<html><body><p>episodio "
            '<a href="https://user:pass@www.youtube.com/watch?v=5nNJtvwZYPo&token=segredo#access_token=x">completo</a>'
            "</p></body></html>"
        ).encode("utf-8")
        rules_url = "https://reachclipping.com/SeanOMalley"
        fetcher = FakeFetcher({rules_url: FetchResponse(200, html_token)})
        collector, _ = make_collector(
            self._sean_provider([{"href": rules_url, "text": "Rules & Requirements"}]),
            self.root, fetcher=fetcher, captured="2026-12-14T04:05:46-03:00",
        )
        result = collector.collect("sean-omalley", SEAN_ID)
        self.assertEqual(
            [(e.video_id, e.origin) for e in result.campaign.episodes],
            [("5nNJtvwZYPo", "rules_page")],
        )
        brief = result.briefs[0]
        for proibido in ("segredo", "user:pass@", "access_token"):
            self.assertNotIn(proibido, brief.text)
            self.assertNotIn(proibido, brief.source_url)
        snapshot_text = result.snapshot_path.read_text(encoding="utf-8")
        for proibido in ("token=segredo", "access_token=x", "user:pass@"):
            self.assertNotIn(proibido, snapshot_text)

    def test_http_e_host_privado_nunca_chegam_ao_fetcher(self):
        # Fix round 1 (I4): só https público é buscado; privado/loopback é
        # bloqueado na seleção (nem tentativa, logo sem brief_fetch_failed).
        links = [
            {"href": "http://reachclipping.com/SeanOMalley", "text": "Rules & Requirements"},
            {"href": "https://192.168.1.50/rules", "text": "Rules"},
            {"href": "https://10.0.0.9/rules", "text": "Rules"},
            {"href": "https://172.16.0.9/rules", "text": "Rules"},
            {"href": "https://127.0.0.1/rules", "text": "Rules"},
            {"href": "https://localhost/rules", "text": "Rules"},
            {"href": "https://[::1]/rules", "text": "Rules"},
            {"href": "https://0.0.0.0/rules", "text": "Rules"},
        ]
        fetcher = FakeFetcher()
        collector, _ = make_collector(
            self._sean_provider(links), self.root, fetcher=fetcher,
            captured="2026-12-14T04:05:46-03:00",
        )
        result = collector.collect("sean-omalley", SEAN_ID)
        self.assertEqual(fetcher.requested, [])
        self.assertEqual(result.briefs, ())
        self.assertEqual(result.campaign.episodes, [])
        self.assertFalse(any(w.startswith("brief_fetch_failed") for w in result.warnings))

    def test_url_regras_so_no_corpo_do_inner_text_dispara_fetch(self):
        # Fix round 1 (I4): URL citada no corpo (sem material/link) com hint
        # rules no entorno (±120 chars) vira candidata rules_page.
        rules_url = "https://reachclipping.com/SeanOMalley"
        provider = self._sean_provider(
            [], text=INNER_EN + f"\nRead the rules here: {rules_url} please read everything first\n"
        )
        fetcher = FakeFetcher({rules_url: FetchResponse(200, HTML_SAMPLE.encode("utf-8"))})
        collector, _ = make_collector(
            provider, self.root, fetcher=fetcher, captured="2026-12-14T04:05:46-03:00"
        )
        result = collector.collect("sean-omalley", SEAN_ID)
        self.assertEqual(fetcher.requested, [rules_url])
        self.assertEqual(
            [(e.video_id, e.origin) for e in result.campaign.episodes],
            [("5nNJtvwZYPo", "rules_page")],
        )

    def test_url_regras_no_path_do_corpo_dispara_fetch(self):
        rules_url = "https://example.com/campaign/requirements"
        provider = self._sean_provider([], text=INNER_EN + f"\nDetalhes: {rules_url}\n")
        fetcher = FakeFetcher({rules_url: FetchResponse(200, HTML_SAMPLE.encode("utf-8"))})
        collector, _ = make_collector(
            provider, self.root, fetcher=fetcher, captured="2026-12-14T04:05:46-03:00"
        )
        result = collector.collect("sean-omalley", SEAN_ID)
        self.assertEqual(fetcher.requested, [rules_url])
        self.assertEqual([b.origin for b in result.briefs], ["rules_page"])

    def test_warning_fetch_usa_hostname_sem_porta_nem_userinfo(self):
        # Fix round 1 (I2+I4): brief_fetch_failed:<hostname> (não netloc) —
        # porta/userinfo da URL nunca entram no warning.
        link = "https://user:pass@reachclipping.com:8443/SeanOMalley"
        collector, _ = make_collector(
            self._sean_provider([{"href": link, "text": "Rules & Requirements"}]),
            self.root, fetcher=FakeFetcher(), captured="2026-12-14T04:05:46-03:00",
        )
        result = collector.collect("sean-omalley", SEAN_ID)
        self.assertIn("brief_fetch_failed:reachclipping.com", result.warnings)
        for w in result.warnings:
            self.assertNotIn("8443", w)
            self.assertNotIn("user:pass@", w)

    def _gurudev_provider(self):
        fixture = json.loads(
            (GOLDEN / "gurudev-2026-12-14_queries.json").read_text(encoding="utf-8")
        )
        provider = FakeProvider(
            html=html_from_queries(
                fixture["queries"], "cfdca3fe-26df-4679-bae7-7ed4542a2703", escaped=False
            ),
            text=INNER_EN,
            links=[],
        )
        return provider

    def test_gurudev_live_preserva_payload_rules_e_bate_com_replay(self):
        # Fix round 2: collect() com fetcher não pode apagar os payload_rules
        # que o parse colheu (atual.json live == replay do snapshot gravado).
        ids = ["5pmp8cuycl7abrz8kk43y", "o9ru794pu8bksvo99mfwx", "k9mfil09yvflbwxy6jkh6"]
        collector, vault = make_collector(
            self._gurudev_provider(), self.root, fetcher=FakeFetcher()
        )
        result = collector.collect(
            "gurudev", "https://contentrewards.com/c/campaigns/cfdca3fe-26df-4679-bae7-7ed4542a2703"
        )
        self.assertEqual(
            [(e.kind, e.video_id, e.origin) for e in result.campaign.episodes],
            [("dropbox", i, "payload_rules") for i in ids],
        )
        atual = vault.root("gurudev") / "atual.json"
        self.assertEqual(Campaign.from_json(atual.read_text(encoding="utf-8")), result.campaign)

        snap = json.loads(result.snapshot_path.read_text(encoding="utf-8"))
        replay = parse_campaign(
            snap["queries"],
            external_id=snap["external_id"],
            url=snap["url"],
            captured_at=snap["captured_at"],
            inner_text=snap["inner_text"],
            links=snap["links"],
        )
        self.assertEqual(
            [(e.kind, e.video_id) for e in replay.campaign.episodes],
            [(e.kind, e.video_id) for e in result.campaign.episodes],
        )

    def test_gurudev_live_mescla_brief_recebido_primeiro_com_payload(self):
        # Brief buscado entra como episodes= (recebido primeiro); payload_rules
        # completa a lista sem ser apagado nem duplicado.
        doc_id = "1WPCdPZrWpFZnH6qLTIvf8e58va5yDl3qLfaztFlYgpo"
        fetcher = FakeFetcher(
            {export_url(doc_id): FetchResponse(200, "episodio https://youtu.be/5nNJtvwZYPo".encode())}
        )
        collector, _ = make_collector(
            self._gurudev_provider(), self.root, fetcher=fetcher
        )
        result = collector.collect(
            "gurudev", "https://contentrewards.com/c/campaigns/cfdca3fe-26df-4679-bae7-7ed4542a2703"
        )
        self.assertEqual(
            [(e.kind, e.video_id, e.origin, e.file) for e in result.campaign.episodes],
            [
                ("youtube", "5nNJtvwZYPo", "gdoc", "raw.mp4"),
                ("dropbox", "5pmp8cuycl7abrz8kk43y", "payload_rules", "5pmp8cuycl7abrz8kk43y.mp4"),
                ("dropbox", "o9ru794pu8bksvo99mfwx", "payload_rules", "o9ru794pu8bksvo99mfwx.mp4"),
                ("dropbox", "k9mfil09yvflbwxy6jkh6", "payload_rules", "k9mfil09yvflbwxy6jkh6.mp4"),
            ],
        )


if __name__ == "__main__":
    unittest.main()
