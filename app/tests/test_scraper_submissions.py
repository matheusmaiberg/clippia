"""F9: envios/metricas do CR (/c/submissions) sobre BrowserProvider fake.

HTML montado de fixtures sintéticas no shape do recon de 2026-12-14
(``submissions/counts/clip`` + ``submissions/feed/pending/newest/clip`` com
pages/entries, valores string, ids pessoais contaminantes que nunca podem
ser persistidos). Nenhum browser/rede real.
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scraper.sources.submissions import (  # noqa: E402
    COUNTS_QUERY_KEY,
    FEED_QUERY_KEY,
    canonical_status,
    parse_submissions,
)
from scraper.submissions_sync import (  # noqa: E402
    PrintMetricError,
    engagement_pct,
    register_print_metric,
    summarize_campaign_metrics,
    sync_submissions,
)

CAMP_A = "11111111-1111-4111-8111-111111111111"
CAMP_B = "22222222-2222-4222-8222-222222222222"
SUB_IG = "33333333-3333-4333-8333-333333333301"
SUB_B = "33333333-3333-4333-8333-333333333302"
SUB_VAZIO = "33333333-3333-4333-8333-333333333303"
SUB_DEL = "33333333-3333-4333-8333-333333333304"
SUB_APROV = "33333333-3333-4333-8333-333333333305"
SUB_TT = "33333333-3333-4333-8333-333333333306"
FUSO = timezone(timedelta(hours=-3))
TS1 = datetime(2026, 12, 14, 12, 0, 0, tzinfo=FUSO)
CONTAMINANTES = ("AUTOR-NAO-PERSISTIR", "USER-NAO-PERSISTIR",
                 "ORG-NAO-PERSISTIR", "REF-NAO-PERSISTIR")


def make_entry(sub_id, campaign_id=CAMP_A, *, platform="instagram", views="1349",
               likes="13", comments="0", shares="2", status="pending",
               deleted=False, threshold="10000", post_id="post-1", duration="30"):
    host = "instagram.com/reel" if platform == "instagram" else "tiktok.com/@fake/video"
    return {
        "id": sub_id,
        "campaignId": campaign_id,
        "campaignName": "Campanha Fake",
        "cpmTerms": {
            "rateCents": "125", "minPayoutCents": "250", "maxPayoutCents": "40000",
            "viewsAtCap": "500000", "viewsToMinimum": threshold,
            "recurringOpen": "false",
        },
        "createdAt": "2026-12-10T12:00:00-03:00",
        "reviewStatus": "tracking",
        "status": status,
        "isDeleted": deleted,
        "socialMediaPost": {
            "platform": platform,
            "postUrl": f"https://{host}/{post_id}",
            "postId": post_id,
            "postedAt": "2026-12-11T12:00:00-03:00",
            "durationSeconds": duration,
            "views": views, "likes": likes, "comments": comments, "shares": shares,
            "title": "clip fake",
            "thumbnailUrl": "https://cdn.fake/thumb.jpg",
            "videoUrl": "https://cdn.fake/clip.mp4",
            "status": "active",
            "authorId": "AUTOR-NAO-PERSISTIR",
        },
        "userId": "USER-NAO-PERSISTIR",
        "organizationId": "ORG-NAO-PERSISTIR",
        "referenceId": "REF-NAO-PERSISTIR",
    }


def _query_script(key: str, data) -> str:
    query = {"queryKey": [key, {"scope": "clip"}], "state": {"data": data, "status": "success"}}
    payload = json.dumps(query, ensure_ascii=False, separators=(",", ":"))
    return f'<script type="application/json">{payload}</script>'


def html_docs(pages, counts=None) -> str:
    scripts = []
    if counts is not None:
        scripts.append(_query_script(COUNTS_QUERY_KEY, counts))
    feed = {"pages": [{"entries": list(page)} for page in pages]}
    scripts.append(_query_script(FEED_QUERY_KEY, feed))
    return "<html><body>" + "".join(scripts) + "</body></html>"


def counts_padrao():
    return {"approved": 1, "deleted": 1, "pending": 3, "rejected": 1}  # total 6


def paginas_padrao():
    """2 páginas: A/ig, B/tiktok, A/vazio; página 2 repete SUB_IG conflitante."""
    pagina1 = [
        make_entry(SUB_IG, post_id="reel1"),
        make_entry(SUB_B, CAMP_B, platform="tiktok", post_id="tt1"),
        make_entry(SUB_VAZIO, views="", likes="", comments="", shares="", threshold=""),
    ]
    pagina2 = [
        make_entry(SUB_IG, views="9999"),  # duplicata entre páginas: a 1ª vence
        make_entry(SUB_DEL, deleted=True, status="pending"),
        make_entry(SUB_APROV, views="12000", likes="100", comments="20", status="approved"),
        make_entry(SUB_TT, platform="tiktok", views="500", post_id="tt2"),
    ]
    return [pagina1, pagina2]


class FakeProvider:
    """BrowserProvider offline: HTML/texto fixos, chamadas registradas."""

    def __init__(self, *, html: str = "", text: str = "Submissions\nEnvios"):
        self._html = html
        self._text = text
        self.navigated: list[str] = []
        self.text_waits: list = []

    def navigate(self, url: str, *, timeout_ms: int = 30_000) -> None:
        self.navigated.append(url)

    def inner_text(self, selector: str = "body") -> str:
        return self._text

    def links(self, selector: str = "a") -> list[dict[str, str]]:
        return []

    def wait_for(self, selector: str, *, timeout_ms: int = 30_000) -> None:
        return None

    def wait_for_text(self, text, *, timeout_ms: int = 30_000) -> None:
        self.text_waits.append(text)
        candidates = (text,) if isinstance(text, str) else tuple(text)
        if not any(c in self._text for c in candidates):
            raise TimeoutError(f"texto nao apareceu: {text}")

    def html(self, selector: str = "body") -> str:
        return self._html


class Relogio:
    def __init__(self, moment=TS1):
        self.moment = moment

    def __call__(self):
        return self.moment


def ler_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


class ParseSubmissionsTests(unittest.TestCase):
    def test_extracao_dedupe_counts_e_campos_sem_ids_pessoais(self):
        ext = parse_submissions(html_docs(paginas_padrao(), counts_padrao()))
        ids = [r.submission_id for r in ext.records]
        self.assertEqual(ids, [SUB_IG, SUB_B, SUB_VAZIO, SUB_DEL, SUB_APROV, SUB_TT])

        rec = ext.records[0]  # 1ª ocorrência vence a duplicata conflitante
        self.assertEqual(rec.views, 1349)
        self.assertIn(f"submission_duplicada:{SUB_IG}", ext.warnings)
        self.assertEqual(rec.campaign_id, CAMP_A)
        self.assertEqual(rec.post_id, "reel1")
        self.assertEqual(rec.platform, "instagram")
        self.assertEqual(rec.post_url, "https://instagram.com/reel/reel1")
        self.assertEqual(rec.posted_at, "2026-12-11T12:00:00-03:00")
        self.assertEqual(rec.created_at, "2026-12-10T12:00:00-03:00")
        self.assertEqual((rec.status_raw, rec.status), ("pending", "pending"))
        self.assertEqual((rec.likes, rec.comments, rec.shares, rec.duration_seconds),
                         (13, 0, 2, 30))
        self.assertEqual(rec.cpm_terms.views_to_minimum, 10000)
        self.assertEqual(rec.cpm_terms.rate_cents, 125)

        vazio = ext.records[2]  # string vazia/ausente = None, nunca 0
        self.assertIsNone(vazio.views)
        self.assertIsNone(vazio.likes)
        self.assertIsNone(vazio.cpm_terms.views_to_minimum)

        self.assertEqual(
            (ext.counts.approved, ext.counts.deleted, ext.counts.pending, ext.counts.rejected),
            (1, 1, 3, 1),
        )
        self.assertEqual(ext.counts.total, 6)
        # feed pending completo: 3 pendings extraídos == counts.pending (3)
        self.assertFalse(ext.pagination_partial)

        for contaminante in CONTAMINANTES:
            self.assertNotIn(contaminante, repr(ext.records))

    def test_pagination_partial_quando_falta_um_pending(self):
        # counts.pending=3, só 2 pendings extraídos -> parcial nomeado.
        pages = [[make_entry(SUB_IG), make_entry(SUB_B, CAMP_B)]]
        ext = parse_submissions(html_docs(pages, counts_padrao()))
        self.assertEqual(ext.counts.pending, 3)
        self.assertTrue(ext.pagination_partial)

    def test_pagination_partial_false_com_feed_pending_completo_menor_que_total(self):
        # Recon: total 62 > teto pending 54 com feed completo não é parcial.
        counts = {"approved": 5, "deleted": 2, "pending": 2, "rejected": 1}  # total 10
        pages = [[make_entry(SUB_IG), make_entry(SUB_B, CAMP_B)]]
        ext = parse_submissions(html_docs(pages, counts))
        self.assertEqual(ext.counts.total, 10)
        self.assertEqual(ext.counts.pending, 2)
        self.assertFalse(ext.pagination_partial)

    def test_pagination_partial_false_quando_total_bate_com_extraidos(self):
        counts = {"approved": 0, "deleted": 0, "pending": 2, "rejected": 0}
        pages = [[make_entry(SUB_IG), make_entry(SUB_B, CAMP_B)]]
        ext = parse_submissions(html_docs(pages, counts))
        self.assertFalse(ext.pagination_partial)

    def test_counts_pending_ausente_warning_especifico_sem_flag(self):
        # counts sem a chave pending: não inventar comparação.
        counts = {"approved": 1, "deleted": 0, "rejected": 0}
        ext = parse_submissions(html_docs([[make_entry(SUB_IG)]], counts))
        self.assertIsNone(ext.counts.pending)
        self.assertFalse(ext.pagination_partial)
        self.assertIn("counts_pending_ausente", ext.warnings)

    def test_pagina_de_feed_sem_entries_vira_warning(self):
        # monta o documento direto: pages com 1 página malformada
        feed = {"pages": [{"entries": [make_entry(SUB_IG)]}, {"semEntries": []}]}
        scripts = [
            _query_script(COUNTS_QUERY_KEY, {"approved": 0, "deleted": 0, "pending": 1, "rejected": 0}),
            _query_script(FEED_QUERY_KEY, feed),
        ]
        ext = parse_submissions("<html><body>" + "".join(scripts) + "</body></html>")
        self.assertEqual([r.submission_id for r in ext.records], [SUB_IG])
        self.assertIn("feed_pagina_sem_entries", ext.warnings)

    def test_sem_counts_query_counts_none_e_sem_partial(self):
        ext = parse_submissions(html_docs([[make_entry(SUB_IG)]]))
        self.assertIsNone(ext.counts)
        self.assertFalse(ext.pagination_partial)
        self.assertIn("counts_ausente", ext.warnings)
        self.assertIn("counts_pending_ausente", ext.warnings)

    def test_status_canonico_deleted_prevalece_e_desconhecido_nao_vira_pending(self):
        self.assertEqual(canonical_status("pending"), "pending")
        self.assertEqual(canonical_status("approved", is_deleted=True), "deleted")
        self.assertEqual(canonical_status("tracking"), "unknown")
        self.assertEqual(canonical_status(""), "unknown")
        self.assertEqual(canonical_status(None), "unknown")
        ext = parse_submissions(
            html_docs([[make_entry(SUB_DEL, deleted=True, status="approved")]])
        )
        self.assertEqual(ext.records[0].status, "deleted")
        self.assertEqual(ext.records[0].status_raw, "approved")

    def test_engagement_e_mvr_calculados_a_mao(self):
        # Exemplo do dispatch: views 1349, likes 13, comments 0, threshold 10000.
        self.assertEqual(engagement_pct(1349, 13, 0), 0.96)
        self.assertIsNone(engagement_pct(0, 13, 0))
        self.assertIsNone(engagement_pct(None, 13, 0))
        self.assertIsNone(engagement_pct(100, None, 0))
        self.assertEqual(engagement_pct(500, 5, 5), 2.0)


class SyncSubmissionsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "campanha"
        self.relogio = Relogio()

    def _sync(self, pages, counts=None, **kw):
        provider = FakeProvider(html=html_docs(pages, counts))
        return sync_submissions(provider, self.root, campaign_id=CAMP_A,
                                clock=self.relogio), provider

    def _envios(self):
        return ler_jsonl(self.root / ".clippia" / "scraper" / "envios.jsonl")

    def _metricas(self, sub_id):
        return ler_jsonl(self.root / ".clippia" / "scraper" / "metricas" / f"{sub_id}.jsonl")

    def test_primeiro_sync_filtra_campanha_e_grava_linhas(self):
        resultado, provider = self._sync(paginas_padrao(), counts_padrao())
        self.assertEqual(provider.navigated, ["https://contentrewards.com/c/submissions"])
        self.assertIn(("Submissions", "Envios"), provider.text_waits)
        self.assertEqual(resultado.campaign_id, CAMP_A)
        self.assertEqual(resultado.records_extracted, 6)
        self.assertEqual(resultado.records_filtered, 5)  # SUB_B é de outra campanha

        envios = self._envios()
        self.assertEqual([e["submission_id"] for e in envios],
                         [SUB_IG, SUB_VAZIO, SUB_DEL, SUB_APROV, SUB_TT])
        self.assertEqual(envios[0]["status"], "pending")
        self.assertEqual(envios[2]["status"], "deleted")

        linha = self._metricas(SUB_IG)
        self.assertEqual(len(linha), 1)
        m = linha[0]
        self.assertEqual((m["views"], m["likes"], m["comments"]), (1349, 13, 0))
        self.assertEqual(m["mvr_threshold"], 10000)
        self.assertIs(m["mvr_hit"], False)
        self.assertEqual(m["engagement_pct"], 0.96)
        self.assertEqual(m["origin"], "cr-embedded")
        self.assertEqual(m["status"], "pending")
        self.assertEqual(m["platform"], "instagram")

        vazia = self._metricas(SUB_VAZIO)[0]
        self.assertIsNone(vazia["views"])
        self.assertIsNone(vazia["mvr_threshold"])
        self.assertIsNone(vazia["mvr_hit"])
        self.assertIsNone(vazia["engagement_pct"])

        aprovado = self._metricas(SUB_APROV)[0]
        self.assertIs(aprovado["mvr_hit"], True)

        texto_tudo = "".join(
            p.read_text(encoding="utf-8")
            for p in (self.root / ".clippia" / "scraper").rglob("*.jsonl")
        )
        for contaminante in CONTAMINANTES:
            self.assertNotIn(contaminante, texto_tudo)
        self.assertNotIn(SUB_B, texto_tudo)

    def test_segundo_sync_sem_mudanca_zero_linhas_novas(self):
        self._sync(paginas_padrao(), counts_padrao())
        resultado2, _ = self._sync(paginas_padrao(), counts_padrao())
        self.assertEqual(resultado2.envios_appended, 0)
        self.assertEqual(resultado2.metricas_appended, 0)
        self.assertEqual(len(self._envios()), 5)
        self.assertEqual(len(self._metricas(SUB_IG)), 1)

    def test_mudanca_de_views_gera_uma_linha_nova(self):
        self._sync(paginas_padrao(), counts_padrao())
        self.relogio.moment = TS1 + timedelta(hours=1)
        pages = paginas_padrao()
        pages[0][0] = make_entry(SUB_IG, views="2000")
        pages[1][0] = make_entry(SUB_IG, views="2000")  # duplicata coerente
        resultado, _ = self._sync(pages, counts_padrao())
        self.assertEqual(resultado.envios_appended, 1)
        self.assertEqual(resultado.metricas_appended, 1)
        linhas = self._metricas(SUB_IG)
        self.assertEqual(len(linhas), 2)
        self.assertEqual(linhas[-1]["views"], 2000)
        self.assertEqual(len(self._metricas(SUB_APROV)), 1)  # inalterado não duplica

    def test_extracao_vazia_com_counts_positivos_nao_escreve_nem_apaga(self):
        self._sync(paginas_padrao(), counts_padrao())
        envios_path = self.root / ".clippia" / "scraper" / "envios.jsonl"
        antes = envios_path.read_bytes()
        counts = {"approved": 0, "deleted": 0, "pending": 9, "rejected": 0}
        resultado, _ = self._sync([[]], counts)
        self.assertIn("extracao_vazia_counts_positivos", resultado.warnings)
        self.assertEqual(resultado.envios_appended, 0)
        self.assertEqual(resultado.metricas_appended, 0)
        self.assertEqual(envios_path.read_bytes(), antes)

    def test_id_com_traversal_eh_pulado_sem_escrever_fora(self):
        pages = [[make_entry("../fora"), make_entry(SUB_IG)]]
        resultado, _ = self._sync(pages, {"approved": 0, "deleted": 0, "pending": 2, "rejected": 0})
        self.assertTrue(any(w.startswith("submission_id_invalido") for w in resultado.warnings))
        self.assertEqual([e["submission_id"] for e in self._envios()], [SUB_IG])
        self.assertFalse((self.root / ".clippia" / "fora.jsonl").exists())


PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"fake-png-f9"


class PrintMetricTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.root = self.base / "campanha"
        self.src = self.base / "print.png"
        self.src.write_bytes(PNG_BYTES)

    def test_print_copia_e_anexa_linha_origin_print(self):
        resultado = register_print_metric(
            self.root, "C001", self.src, views=1500, likes=20, comments=5,
            status="approved", confirmed=True, submission_id=SUB_IG,
            platform="instagram", post_url="https://instagram.com/reel/reel1",
            clock=Relogio(),
        )
        dest = self.root / "cortes" / "C001" / "metricas" / "20261214T120000.png"
        self.assertTrue(dest.is_file())
        self.assertEqual(dest.read_bytes(), PNG_BYTES)
        self.assertEqual(resultado.evidence, "cortes/C001/metricas/20261214T120000.png")

        linhas = ler_jsonl(self.root / ".clippia" / "scraper" / "metricas" / f"{SUB_IG}.jsonl")
        self.assertEqual(len(linhas), 1)
        linha = linhas[0]
        self.assertEqual(linha["origin"], "print")
        self.assertEqual(linha["evidence"], "cortes/C001/metricas/20261214T120000.png")
        self.assertEqual(linha["clip_ref"], "C001")
        self.assertEqual((linha["views"], linha["likes"], linha["comments"]), (1500, 20, 5))
        self.assertEqual(linha["engagement_pct"], 1.67)
        self.assertEqual(linha["status"], "approved")

    def test_print_sem_confirmacao_recusa_sem_escrever(self):
        with self.assertRaises(PrintMetricError) as ctx:
            register_print_metric(self.root, "C001", self.src, views=1, likes=0,
                                  comments=0, status="pending", confirmed=False)
        self.assertEqual(ctx.exception.code, "print_nao_confirmado")
        self.assertFalse((self.root / "cortes").exists())
        self.assertFalse((self.root / ".clippia").exists())

    def test_print_nao_imagem_recusa_por_magic(self):
        falso = self.base / "print-falso.png"
        falso.write_bytes(b"texto puro, nao e imagem")
        with self.assertRaises(PrintMetricError) as ctx:
            register_print_metric(self.root, "C001", falso, views=1, likes=0,
                                  comments=0, status="pending", confirmed=True)
        self.assertEqual(ctx.exception.code, "print_nao_imagem")

    def test_clip_ref_com_traversal_recusado(self):
        for ref in ("../C001", "C001/../../fora", "C001/x", "/absoluto", ".."):
            with self.subTest(ref=ref):
                with self.assertRaises(PrintMetricError) as ctx:
                    register_print_metric(self.root, ref, self.src, views=1, likes=0,
                                          comments=0, status="pending", confirmed=True)
                self.assertEqual(ctx.exception.code, "clip_ref_invalido")
        self.assertFalse((self.base / "fora").exists())


class SummaryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "campanha"

    def test_resumo_contagens_views_mvr_e_missing_print(self):
        provider = FakeProvider(html=html_docs(paginas_padrao(), counts_padrao()))
        sync_submissions(provider, self.root, campaign_id=CAMP_A, clock=Relogio())

        antes = summarize_campaign_metrics(self.root)
        self.assertEqual(antes.counts_by_status, {"pending": 3, "deleted": 1, "approved": 1})
        self.assertEqual(antes.latest_views[SUB_APROV], 12000)
        self.assertEqual(antes.latest_views[SUB_IG], 1349)
        self.assertEqual(antes.mvr_hits, [SUB_APROV])
        # instagram sem print (deleted fora por ruling); tiktok nunca entra.
        self.assertEqual(sorted(antes.missing_print), sorted([SUB_IG, SUB_VAZIO, SUB_APROV]))

        src = Path(self._tmp.name) / "p.png"
        src.write_bytes(PNG_BYTES)
        register_print_metric(self.root, "C001", src, views=1400, likes=13, comments=0,
                              status="pending", confirmed=True, submission_id=SUB_IG,
                              platform="instagram", clock=Relogio())
        depois = summarize_campaign_metrics(self.root)
        self.assertNotIn(SUB_IG, depois.missing_print)
        # Important 1: print por último não apaga o estado CR no resumo.
        self.assertEqual(depois.latest_views[SUB_IG], 1349)  # CR, não os 1400 do print
        self.assertEqual(depois.latest_metrics[SUB_IG]["origin"], "print")
        self.assertEqual(depois.latest_metrics[SUB_IG]["views"], 1400)

        # Hit de MVR do CR sobrevive a print posterior com views baixas.
        register_print_metric(self.root, "C002", src, views=10, likes=0, comments=0,
                              status="approved", confirmed=True, submission_id=SUB_APROV,
                              platform="instagram", clock=Relogio())
        final = summarize_campaign_metrics(self.root)
        self.assertEqual(final.mvr_hits, [SUB_APROV])
        self.assertEqual(final.latest_views[SUB_APROV], 12000)
        self.assertEqual(final.latest_metrics[SUB_APROV]["origin"], "print")
        self.assertEqual(final.latest_metrics[SUB_APROV]["views"], 10)

    def test_resumo_sem_arquivos_devolve_vazio(self):
        resumo = summarize_campaign_metrics(self.root)
        self.assertEqual(resumo.counts_by_status, {})
        self.assertEqual(resumo.latest_views, {})
        self.assertEqual(resumo.mvr_hits, [])
        self.assertEqual(resumo.missing_print, [])
        self.assertEqual(resumo.submissions_total, 0)


class CliMetricsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.root = self.base / "campanha"
        (self.root / "documentos").mkdir(parents=True)

    def _args(self, **kw):
        base = dict(campaign="campanha-fake", campaign_id=None, print=None,
                    clip_ref=None, views=None, likes=None, comments=None,
                    status=None, confirmed=False, submission_id=None,
                    platform=None, post_url=None)
        base.update(kw)
        return SimpleNamespace(**base)

    def _rodar(self, args, **kw):
        from core.paths import Campaign as CoreCampaign
        from factories.scraper import cli

        saida = io.StringIO()
        with mock.patch.object(
            CoreCampaign, "find", classmethod(lambda cls, name: SimpleNamespace(root=self.root))
        ), redirect_stdout(saida):
            retorno = cli.cmd_metrics(args, **kw)
        return retorno, saida.getvalue()

    def test_registro_do_subcomando_metrics(self):
        from cli.main import build_parser

        parser = build_parser()
        args = parser.parse_args(
            ["scraper", "metrics", "--campaign", "x", "--campaign-id", CAMP_A]
        )
        self.assertEqual(args.scraper_cmd, "metrics")
        self.assertEqual(args.campaign_id, CAMP_A)
        self.assertTrue(callable(args.fn))

    def test_cli_sync_le_external_id_do_campanha_yaml(self):
        (self.root / "documentos" / "campanha.yaml").write_text(
            f"external_id: {CAMP_A}\ntitle: Fake\n", encoding="utf-8"
        )
        provider = FakeProvider(html=html_docs(paginas_padrao(), counts_padrao()))
        retorno, saida = self._rodar(self._args(), provider=provider, clock=Relogio())
        self.assertEqual(retorno["campaign_id"], CAMP_A)
        self.assertEqual(retorno["resumo"]["counts_by_status"]["pending"], 3)
        self.assertIn("scraper metrics", saida)
        self.assertTrue((self.root / ".clippia" / "scraper" / "envios.jsonl").is_file())

    def test_cli_sync_sem_external_id_nem_flag_exige_flag(self):
        provider = FakeProvider(html=html_docs(paginas_padrao(), counts_padrao()))
        with self.assertRaises(SystemExit) as ctx:
            self._rodar(self._args(), provider=provider)
        self.assertIn("--campaign-id", str(ctx.exception))
        self.assertEqual(provider.navigated, [])

    def test_cli_print_intake_sem_browser(self):
        src = self.base / "shot.png"
        src.write_bytes(PNG_BYTES)
        retorno, saida = self._rodar(
            self._args(**{"print": str(src)}, clip_ref="C002", views=10, likes=1,
                        comments=0, status="pending", confirmed=True,
                        submission_id=SUB_IG)
        )
        self.assertEqual(retorno["origin"], "print")
        self.assertTrue(retorno["evidence"].startswith("cortes/C002/metricas/"))
        self.assertIn("origin=print", saida)

    def test_cli_print_sem_confirmed_recusa(self):
        src = self.base / "shot.png"
        src.write_bytes(PNG_BYTES)
        with self.assertRaises(SystemExit) as ctx:
            self._rodar(
                self._args(**{"print": str(src)}, clip_ref="C002", views=10,
                            likes=1, comments=0, status="pending")
            )
        self.assertIn("print_nao_confirmado", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
