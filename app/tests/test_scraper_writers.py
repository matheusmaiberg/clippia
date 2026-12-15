"""F3: writers de mescla (campanha.json/fontes) + projeções (campanha.md/REGRAS.md) + CLI `scraper project`.

Gates G3: mescla idempotente (sha1 estável na 2ª execução), REGRAS.md curado
intacto com REGRAS.scraper.md ao lado, dry-run sem escrever nada.
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import yaml  # noqa: E402

from scraper.models import (  # noqa: E402
    Budget,
    Briefing,
    Campaign,
    Episode,
    Material,
    Payout,
)

CAPTURED = "2026-12-14T12:00:00-03:00"
RYAN_URL = "https://contentrewards.com/c/campaigns/0c325871-d6b5-48e5-a19b-1f8f75a4839c"

# Fixture Ryan real (texto copiado; o teste nunca escreve na pasta real).
RYAN_FONTES_TEXT = """schema: clippia/fontes/1

# Episódio: How Ryan Serhant Converts 12M Followers Into $1B in Home Sales Every 18 Days
# Canal: Inside Deal Podcast — YouTube 5nNJtvwZYPo (51:14)
fontes:
  ep1:
    arquivo: raw.mp4
    offset_s: 0
    tipo: download
"""

RYAN_CAMPANHA_JSON = {
    "nome": "ryan-serhant",
    "perfil": "The Inside Deal (Inside Deal Podcast)",
    "hashtags_base": ["TheInsideDeal"],
    "injetar_regras": True,
    "postiz": {"group": "grupo-1", "platforms": ["instagram"]},
}


def sha1_arvore(root: Path) -> dict[str, str]:
    root = Path(root)
    if not root.exists():
        return {}
    return {
        p.relative_to(root).as_posix(): hashlib.sha1(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def campanha_base(**kw) -> Campaign:
    dados = dict(
        source="contentrewards",
        external_id="0c325871-d6b5-48e5-a19b-1f8f75a4839c",
        url=RYAN_URL,
        title="Theinsidedeal X Ryan Serhant Clipping",
        captured_at=CAPTURED,
        status="active",
        participants=120,
        payout=[Payout(platform="instagram", cpm_cents=125, min_clip_cents=250, max_clip_cents=40000)],
        budget=Budget(spent_cents=336230, total_cents=500000),
        briefing=Briefing(
            description="Get paid clipping",
            caption_hashtags=["TheInsideDeal", "SamSchneider"],
        ),
        materials=[
            Material(
                type="gdoc",
                title="Google Doc",
                url="https://docs.google.com/document/d/abc/edit",
            )
        ],
        episodes=[
            Episode(
                kind="youtube",
                video_id="5nNJtvwZYPo",
                title="How Ryan Serhant Converts…",
                file="raw.mp4",
                origin="gdoc",
            )
        ],
    )
    dados.update(kw)
    return Campaign(**dados)


class CampanhaJsonTests(unittest.TestCase):
    def setUp(self):
        from scraper.writers.campanha_json import merge_hashtags

        self.merge_hashtags = merge_hashtags
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "campanha"
        self.root.mkdir()

    def _seed(self, dados: dict) -> Path:
        p = self.root / ".clippia" / "campanha.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return p

    def test_arquivo_ausente_cria_minimo(self):
        res = self.merge_hashtags(self.root, ["#TheInsideDeal", "SamSchneider", "TheInsideDeal"])
        self.assertTrue(res.created)
        self.assertTrue(res.changed)
        self.assertEqual(res.added, ["TheInsideDeal", "SamSchneider"])
        final = json.loads(res.path.read_text(encoding="utf-8"))
        self.assertEqual(final, {"hashtags_base": ["TheInsideDeal", "SamSchneider"]})

    def test_uniao_preserva_existentes_postiz_e_outras_chaves(self):
        p = self._seed(dict(RYAN_CAMPANHA_JSON))
        res = self.merge_hashtags(self.root, ["#NovaTag", "TheInsideDeal", " "])
        self.assertFalse(res.created)
        self.assertEqual(res.added, ["NovaTag"])
        self.assertEqual(res.hashtags, ["TheInsideDeal", "NovaTag"])
        final = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual(final["postiz"], RYAN_CAMPANHA_JSON["postiz"])
        self.assertEqual(final["perfil"], RYAN_CAMPANHA_JSON["perfil"])
        self.assertTrue(final["injetar_regras"])

    def test_idempotente_segunda_execucao_sha1_igual(self):
        self._seed(dict(RYAN_CAMPANHA_JSON))
        self.merge_hashtags(self.root, ["SamSchneider"])
        sha1_depois = sha1_arvore(self.root)
        res2 = self.merge_hashtags(self.root, ["SamSchneider"])
        self.assertFalse(res2.changed)
        self.assertEqual(res2.added, [])
        self.assertEqual(sha1_arvore(self.root), sha1_depois)

    def test_i5_existentes_verbatim_sem_novidade_bytes_intactos(self):
        # RF6: existentes ["#Tag", "Tag"] não são reescritos (nem dedupados,
        # nem sem o #) quando nenhuma candidata nova entra.
        p = self._seed(
            {
                "nome": "ryan-serhant",
                "hashtags_base": ["#Tag", "Tag"],
                "postiz": {"group": "g1", "platforms": ["instagram"]},
            }
        )
        antes = p.read_bytes()
        res = self.merge_hashtags(self.root, ["Tag", "#Tag", " "])
        self.assertEqual(res.added, [])
        self.assertFalse(res.changed)
        self.assertEqual(res.hashtags, ["#Tag", "Tag"])
        self.assertEqual(p.read_bytes(), antes)
        # Com novidade, verbatim existentes + nova normalizada ao final.
        res2 = self.merge_hashtags(self.root, ["#Nova"])
        self.assertEqual(res2.added, ["Nova"])
        final = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual(final["hashtags_base"], ["#Tag", "Tag", "Nova"])
        self.assertEqual(final["postiz"], {"group": "g1", "platforms": ["instagram"]})

    def test_seed_marca_dagua_en_e_pt_preserva_chaves(self):
        # Rodada guillaume: brief EN/PT proibindo logo semeia nenhuma só se ausente.
        from scraper.writers.campanha_json import brief_proibe_marca, seed_marca_dagua

        for texto in ("No logos or watermarks on screen.", "Sem logo ou marca d'água na tela."):
            self.assertTrue(brief_proibe_marca(texto), texto)
        self.assertFalse(brief_proibe_marca("Use o logo da campanha no fim."))
        p = self._seed({"hashtags_base": ["X"], "postiz": {"group": "g"}})
        res = seed_marca_dagua(self.root, "No watermarks on screen please.")
        self.assertTrue(res.semeada)
        final = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual(final["marca_dagua"], "nenhuma")
        self.assertEqual(final["hashtags_base"], ["X"])
        self.assertEqual(final["postiz"], {"group": "g"})
        # Valor curado nunca é sobrescrito; sem proibição, nada muda.
        self._seed({"marca_dagua": "arquivo", "hashtags_base": []})
        res2 = seed_marca_dagua(self.root, "Sem marca d'água na tela.")
        self.assertFalse(res2.semeada)
        self.assertEqual(json.loads(p.read_text(encoding="utf-8"))["marca_dagua"], "arquivo")
        antes = p.read_bytes()
        self.assertFalse(seed_marca_dagua(self.root, "Texto qualquer.").semeada)
        self.assertEqual(p.read_bytes(), antes)

    def test_hashtags_base_invalida_recusa_sem_tocar(self):
        p = self._seed({"hashtags_base": "não-é-lista", "postiz": {"group": "g"}})
        antes = p.read_bytes()
        with self.assertRaises(ValueError):
            self.merge_hashtags(self.root, ["Nova"])
        self.assertEqual(p.read_bytes(), antes)


class FontesTests(unittest.TestCase):
    def setUp(self):
        from scraper.writers.fontes import merge_fontes

        self.merge_fontes = merge_fontes
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "campanha"
        (self.root / "documentos").mkdir(parents=True)

    def _seed_ryan(self, extra: str = "") -> Path:
        p = self.root / "documentos" / "fontes.yaml"
        p.write_text(RYAN_FONTES_TEXT + extra, encoding="utf-8")
        return p

    def _load(self, p: Path) -> dict:
        return yaml.safe_load(p.read_text(encoding="utf-8"))

    def test_sem_duplicar_episodio_existente_da_ryan(self):
        p = self._seed_ryan()
        antes = p.read_bytes()
        res = self.merge_fontes(self.root, campanha_base().episodes)
        self.assertEqual(res.added, {})
        self.assertEqual(res.skipped, ["5nNJtvwZYPo"])
        self.assertFalse(res.changed)
        self.assertEqual(p.read_bytes(), antes)  # existente intacto, byte a byte
        dados = self._load(p)
        self.assertEqual(dados["schema"], "clippia/fontes/1")
        self.assertEqual(
            dados["fontes"]["ep1"],
            {"arquivo": "raw.mp4", "offset_s": 0, "tipo": "download"},
        )

    def test_episodio_novo_entra_como_ep2_e_preserva_demais_chaves(self):
        p = self._seed_ryan("nota: mantida\n")
        episodios = campanha_base().episodes + [
            Episode(kind="youtube", video_id="abcDEF12345", title="Novo episódio")
        ]
        res = self.merge_fontes(self.root, episodios)
        self.assertEqual(res.added, {"ep2": "abcDEF12345"})
        self.assertEqual(res.skipped, ["5nNJtvwZYPo"])
        dados = self._load(p)
        self.assertEqual(dados["schema"], "clippia/fontes/1")
        self.assertEqual(dados["nota"], "mantida")
        self.assertEqual(dados["fontes"]["ep1"]["arquivo"], "raw.mp4")
        # C1: ep2+ sem `tipo` (loader enforçaria raw.mp4 se download presente).
        self.assertEqual(
            dados["fontes"]["ep2"],
            {
                "arquivo": "abcDEF12345.mp4",
                "offset_s": 0,
                "video_id": "abcDEF12345",
            },
        )
        self.assertNotIn("tipo", dados["fontes"]["ep2"])

    def test_arquivo_ausente_cria_com_raw_no_primeiro(self):
        episodios = [
            Episode(kind="youtube", video_id="primeiroId01"),
            Episode(kind="drive", video_id="driveFileId02"),
        ]
        res = self.merge_fontes(self.root, episodios)
        self.assertTrue(res.created)
        self.assertEqual(res.added, {"ep1": "primeiroId01", "ep2": "driveFileId02"})
        dados = self._load(res.path)
        self.assertEqual(dados["schema"], "clippia/fontes/1")
        self.assertEqual(dados["fontes"]["ep1"]["arquivo"], "raw.mp4")
        self.assertEqual(dados["fontes"]["ep1"]["tipo"], "download")
        self.assertEqual(dados["fontes"]["ep2"]["arquivo"], "driveFileId02.mp4")
        self.assertNotIn("tipo", dados["fontes"]["ep2"])  # C1

    def test_c1_dois_episodios_aceitos_pelo_loader_core(self):
        # C1 (final review): merge multi-episódio não pode gerar fontes.yaml
        # que o core.sources.load rejeita (ep2 download -> raw.mp4). O import
        # de core é só no teste; o pacote scraper segue sem importar core.
        from core.paths import Campaign as CoreCampaign
        from core.sources import load as load_fontes_core

        (self.root / "bruto").mkdir(exist_ok=True)
        episodios = [
            Episode(kind="youtube", video_id="primeiroId01"),
            Episode(kind="youtube", video_id="segundoId02"),
        ]
        res = self.merge_fontes(self.root, episodios)
        self.assertEqual(res.added, {"ep1": "primeiroId01", "ep2": "segundoId02"})
        dados = self._load(res.path)
        self.assertEqual(dados["fontes"]["ep1"]["tipo"], "download")
        self.assertNotIn("tipo", dados["fontes"]["ep2"])
        fontes = load_fontes_core(CoreCampaign(self.root))
        self.assertEqual(
            [(f.id, f.arquivo.name, f.offset_s, f.tipo) for f in fontes],
            [
                ("ep1", "raw.mp4", 0.0, "download"),
                ("ep2", "segundoId02.mp4", 0.0, ""),
            ],
        )

    def test_dropbox_entra_como_episodio_mesclavel(self):
        # Fix round 1 (I3b): kind dropbox mescla com o mesmo naming/tipo da F3.
        episodios = [Episode(kind="dropbox", video_id="dropboxId123456")]
        res = self.merge_fontes(self.root, episodios)
        self.assertEqual(res.added, {"ep1": "dropboxId123456"})
        self.assertEqual(res.skipped, [])
        dados = self._load(res.path)
        self.assertEqual(
            dados["fontes"]["ep1"],
            {
                "arquivo": "raw.mp4",
                "offset_s": 0,
                "tipo": "download",
                "video_id": "dropboxId123456",
            },
        )
        res2 = self.merge_fontes(self.root, episodios)
        self.assertEqual(res2.added, {})
        self.assertEqual(res2.skipped, ["dropboxId123456"])
        self.assertFalse(res2.changed)

    def test_kind_desconhecido_skip_com_warning_nomeado(self):
        # Fix round 1 (I3b): kind não suportado nunca some em silêncio.
        episodios = [
            Episode(kind="vimeo", video_id="vimeoId12345"),
            Episode(kind="youtube", video_id="abcDEF12345"),
        ]
        res = self.merge_fontes(self.root, episodios)
        self.assertEqual(res.added, {"ep1": "abcDEF12345"})
        self.assertEqual(res.skipped, ["vimeoId12345"])
        self.assertEqual(
            res.warnings, ["episode_kind_nao_suportado:vimeo:vimeoId12345"]
        )
        dados = self._load(res.path)
        self.assertEqual(list(dados["fontes"]), ["ep1"])
        self.assertEqual(dados["fontes"]["ep1"]["video_id"], "abcDEF12345")

    def test_idempotente_segunda_execucao_sha1_igual(self):
        p = self._seed_ryan()
        episodios = [Episode(kind="youtube", video_id="abcDEF12345")]
        self.merge_fontes(self.root, episodios)
        sha1_depois = sha1_arvore(self.root)
        res2 = self.merge_fontes(self.root, episodios)
        self.assertFalse(res2.changed)
        self.assertEqual(res2.skipped, ["abcDEF12345"])
        self.assertEqual(hashlib.sha1(p.read_bytes()).hexdigest(), sha1_depois["documentos/fontes.yaml"])

    def test_critical_file_vazio_grava_video_id_e_2x_sem_duplicar(self):
        # Episode.file="" (default do modelo): o video_id gravado na entrada
        # nova é o sinal que impede a duplicação na 2ª execução.
        episodios = [Episode(kind="youtube", video_id="vidUm1234567")]
        self.assertEqual(episodios[0].file, "")
        res1 = self.merge_fontes(self.root, episodios)
        self.assertEqual(res1.added, {"ep1": "vidUm1234567"})
        dados = self._load(res1.path)
        self.assertEqual(dados["fontes"]["ep1"]["arquivo"], "raw.mp4")
        self.assertEqual(dados["fontes"]["ep1"]["video_id"], "vidUm1234567")
        res2 = self.merge_fontes(self.root, episodios)
        self.assertEqual(res2.added, {})
        self.assertEqual(res2.skipped, ["vidUm1234567"])
        self.assertFalse(res2.changed)
        self.assertEqual(len(self._load(res1.path)["fontes"]), 1)

    def test_critical_ryan_legada_sem_video_id_e_file_vazio_sem_duplicar(self):
        p = self._seed_ryan()
        antes = p.read_bytes()
        episodios = [Episode(kind="youtube", video_id="5nNJtvwZYPo")]
        res = self.merge_fontes(self.root, episodios)
        self.assertEqual(res.added, {})
        self.assertEqual(res.skipped, ["5nNJtvwZYPo"])
        self.assertEqual(p.read_bytes(), antes)

    def test_i2_insercao_preserva_comentarios_e_bytes_existentes(self):
        p = self._seed_ryan("nota: mantida\n")
        episodios = [
            Episode(kind="youtube", video_id="5nNJtvwZYPo"),
            Episode(kind="youtube", video_id="novoId98765"),
        ]
        res = self.merge_fontes(self.root, episodios)
        self.assertEqual(res.added, {"ep2": "novoId98765"})
        texto = p.read_text(encoding="utf-8")
        self.assertIn("# Episódio: How Ryan Serhant Converts", texto)
        self.assertIn("# Canal: Inside Deal Podcast", texto)
        self.assertIn("  ep1:\n    arquivo: raw.mp4\n    offset_s: 0\n    tipo: download\n", texto)
        self.assertTrue(texto.endswith("nota: mantida\n"))
        dados = self._load(p)
        self.assertEqual(dados["fontes"]["ep1"]["arquivo"], "raw.mp4")
        self.assertEqual(dados["fontes"]["ep2"]["video_id"], "novoId98765")
        self.assertEqual(dados["nota"], "mantida")
        depois1 = p.read_bytes()
        res2 = self.merge_fontes(self.root, episodios)
        self.assertFalse(res2.changed)
        self.assertEqual(p.read_bytes(), depois1)  # 2ª execução byte-idêntica

    def test_i2_estrutura_fluxo_recusa_sem_tocar(self):
        p = self.root / "documentos" / "fontes.yaml"
        p.write_text(
            "schema: clippia/fontes/1\n"
            "fontes: {ep1: {arquivo: raw.mp4, offset_s: 0, tipo: download}}\n",
            encoding="utf-8",
        )
        antes = p.read_bytes()
        episodios = [
            Episode(kind="youtube", video_id="5nNJtvwZYPo"),
            Episode(kind="youtube", video_id="novoId98765"),
        ]
        with self.assertRaises(ValueError):
            self.merge_fontes(self.root, episodios)
        self.assertEqual(p.read_bytes(), antes)


class RegrasMdTests(unittest.TestCase):
    def setUp(self):
        from scraper.writers.regras_md import write_projections

        self.write_projections = write_projections
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "campanha"
        (self.root / "documentos").mkdir(parents=True)
        self.campaign = campanha_base()

    def test_campanha_md_sempre_regeneravel_com_cabecalho(self):
        res = self.write_projections(self.root, self.campaign)
        texto = res.campanha_path.read_text(encoding="utf-8")
        self.assertTrue(texto.startswith(f"<!-- Gerado: scraper campaign/1 {CAPTURED} -->"))
        for trecho in (
            "Theinsidedeal X Ryan Serhant Clipping",
            "active",
            "US$ 5,000.00",
            "instagram",
            "#TheInsideDeal",
            "5nNJtvwZYPo",
            RYAN_URL,
        ):
            self.assertIn(trecho, texto)
        # Segunda coleta regenera por cima (é derivado, sem guarda).
        self.campaign.title = "Título novo"
        res2 = self.write_projections(self.root, self.campaign)
        self.assertTrue(res2.campanha_changed)
        self.assertIn("Título novo", res2.campanha_path.read_text(encoding="utf-8"))

    def test_regras_ausente_cria_com_brief_e_bloco_fixo(self):
        res = self.write_projections(self.root, self.campaign, brief_text="Brief recebido da página.")
        self.assertEqual(res.regras_mode, "created")
        self.assertEqual(res.regras_path.name, "REGRAS.md")
        texto = res.regras_path.read_text(encoding="utf-8")
        self.assertTrue(texto.startswith(f"<!-- Gerado: scraper campaign/1 {CAPTURED} -->"))
        self.assertIn("Brief recebido da página.", texto)
        self.assertIn("#TheInsideDeal", texto)
        self.assertIn("em inglês", texto)
        self.assertIn("gerados por IA", texto)
        self.assertIn("Pré-voo", texto)

    def test_brief_text_do_snapshot_primeiro_com_conteudo(self):
        from factories.scraper.cli import _brief_text_do_snapshot

        self.assertEqual(_brief_text_do_snapshot({"briefs": [{"text": "  "}, {"text": "Brief do gdoc."}]}),
                         "Brief do gdoc.")
        self.assertIsNone(_brief_text_do_snapshot({"briefs": []}))
        self.assertIsNone(_brief_text_do_snapshot({}))
        self.assertIsNone(_brief_text_do_snapshot({"briefs": [{"sem_texto": 1}]}))

    def test_payout_sem_taxa_no_snapshot_nao_imprime_usd_zero(self):
        from scraper.models import Payout
        from scraper.writers.regras_md import render_regras_md

        self.campaign.payout = [Payout(platform="youtube", cpm_cents=0)]
        texto = render_regras_md(self.campaign)
        self.assertIn("youtube: taxa não confirmada no snapshot", texto)
        self.assertNotIn("US$ 0.00 por 1K", texto)

    def test_regras_gerado_e_atualizado_na_mesma_pagina(self):
        res1 = self.write_projections(self.root, self.campaign)
        self.campaign.title = "Outro título"
        res2 = self.write_projections(self.root, self.campaign)
        self.assertEqual(res2.regras_mode, "updated")
        self.assertEqual(res2.regras_path, res1.regras_path)
        self.assertIn("Outro título", res2.regras_path.read_text(encoding="utf-8"))

    def test_g32_regras_curado_intacto_e_sidecar_gerado(self):
        curado = self.root / "documentos" / "REGRAS.md"
        curado.write_text("# REGRAS curado à mão\n\nNão tocar.\n", encoding="utf-8")
        antes = curado.read_bytes()
        res = self.write_projections(self.root, self.campaign)
        self.assertEqual(curado.read_bytes(), antes)
        self.assertEqual(res.regras_mode, "sidecar")
        self.assertEqual(res.regras_path.name, "REGRAS.scraper.md")
        self.assertTrue(res.regras_path.is_file())
        self.assertTrue(
            res.regras_path.read_text(encoding="utf-8").startswith(
                f"<!-- Gerado: scraper campaign/1 {CAPTURED} -->"
            )
        )
        self.assertTrue(any("REGRAS.scraper.md" in w for w in res.warnings), res.warnings)

    def test_i1_sidecar_editado_preservado_e_sufixo_gerado(self):
        curado = self.root / "documentos" / "REGRAS.md"
        curado.write_text("# REGRAS curado à mão\n", encoding="utf-8")
        res1 = self.write_projections(self.root, self.campaign)
        sidecar = res1.regras_path
        conteudo_gerado = sidecar.read_bytes()
        editado = conteudo_gerado + b"\nminha anotacao manual\n"
        sidecar.write_bytes(editado)

        res2 = self.write_projections(self.root, self.campaign)
        self.assertEqual(sidecar.read_bytes(), editado)  # edição nunca some
        self.assertNotEqual(res2.regras_path, sidecar)
        self.assertTrue(res2.regras_path.name.startswith("REGRAS.scraper-"), res2.regras_path.name)
        self.assertTrue(res2.regras_path.name.endswith(".md"))
        self.assertEqual(res2.regras_path.read_bytes(), conteudo_gerado)
        self.assertTrue(any("sidecar" in w.lower() and "divergente" in w.lower() for w in res2.warnings), res2.warnings)

        res3 = self.write_projections(self.root, self.campaign)
        self.assertEqual(res3.regras_path, res2.regras_path)
        self.assertFalse(res3.regras_changed)
        self.assertEqual(sidecar.read_bytes(), editado)


class DryRunTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "campanha"
        (self.root / "documentos").mkdir(parents=True)
        (self.root / "documentos" / "fontes.yaml").write_text(RYAN_FONTES_TEXT, encoding="utf-8")
        cfg = self.root / ".clippia" / "campanha.json"
        cfg.parent.mkdir(parents=True)
        cfg.write_text(json.dumps(RYAN_CAMPANHA_JSON, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (self.root / "documentos" / "REGRAS.md").write_text("# curado\n", encoding="utf-8")

    def test_g33_dry_run_nao_escreve_nada(self):
        from scraper.writers.campanha_json import merge_hashtags
        from scraper.writers.fontes import merge_fontes
        from scraper.writers.regras_md import write_projections

        antes = sha1_arvore(self.root)
        campaign = campanha_base(
            episodes=campaign_episodes_novos(),
        )
        r1 = merge_hashtags(self.root, campaign.briefing.caption_hashtags, dry_run=True)
        r2 = merge_fontes(self.root, campaign.episodes, dry_run=True)
        r3 = write_projections(self.root, campaign, dry_run=True)
        self.assertEqual(sha1_arvore(self.root), antes)
        self.assertEqual(r1.added, ["SamSchneider"])  # plano, não escrita
        self.assertEqual(r2.added, {"ep2": "abcDEF12345"})
        self.assertEqual(r3.regras_mode, "sidecar")
        self.assertTrue(any("REGRAS.scraper.md" in w for w in r3.warnings))

    def test_dry_run_em_raiz_vazia_nao_cria_diretorio(self):
        from scraper.writers.campanha_json import merge_hashtags

        vazia = Path(self._tmp.name) / "nao-existe"
        res = merge_hashtags(vazia, ["Tag"], dry_run=True)
        self.assertTrue(res.created)
        self.assertFalse(vazia.exists())


def campaign_episodes_novos() -> list[Episode]:
    return [
        Episode(kind="youtube", video_id="5nNJtvwZYPo", file="raw.mp4"),
        Episode(kind="youtube", video_id="abcDEF12345"),
    ]


class IdempotenciaCompletaTests(unittest.TestCase):
    def test_g31_tres_writers_duas_vezes_sha1_estavel(self):
        from scraper.writers.campanha_json import merge_hashtags
        from scraper.writers.fontes import merge_fontes
        from scraper.writers.regras_md import write_projections

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "campanha"
            (root / "documentos").mkdir(parents=True)
            (root / "documentos" / "fontes.yaml").write_text(RYAN_FONTES_TEXT, encoding="utf-8")
            cfg = root / ".clippia" / "campanha.json"
            cfg.parent.mkdir(parents=True)
            cfg.write_text(json.dumps(RYAN_CAMPANHA_JSON, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            campaign = campanha_base(episodes=campaign_episodes_novos())

            def rodar():
                merge_hashtags(root, campaign.briefing.caption_hashtags)
                merge_fontes(root, campaign.episodes)
                write_projections(root, campaign)

            rodar()
            depois1 = sha1_arvore(root)
            rodar()
            self.assertEqual(sha1_arvore(root), depois1)


class CliRegistroTests(unittest.TestCase):
    def test_comando_scraper_project_registrado(self):
        from cli.main import build_parser

        parser = build_parser()
        self.assertIn("scraper", parser._subparsers._group_actions[0].choices)
        args = parser.parse_args(
            ["scraper", "project", "--campaign", "ryan-serhant", "--snapshot", "s.json", "--dry-run"]
        )
        self.assertEqual(args.cmd, "scraper")
        self.assertEqual(args.scraper_cmd, "project")
        self.assertEqual(args.campaign, "ryan-serhant")
        self.assertEqual(args.snapshot, "s.json")
        self.assertTrue(args.dry_run)
        self.assertTrue(callable(args.fn))


class CliProjectTests(unittest.TestCase):
    """cmd_project com Campaign.find trocado por uma raiz temporária (nunca a real)."""

    def _snapshot(self, pasta: Path) -> Path:
        golden = Path(__file__).resolve().parent / "golden" / "scraper"
        fixture = json.loads((golden / "2026-12-14T021114_queries.json").read_text(encoding="utf-8"))
        queries = {k: [v] for k, v in fixture["queries"].items()}
        snap = {
            "queries": queries,
            "inner_text": "Theinsidedeal X Ryan Serhant Clipping\nOrçamento\n$3.362 / $5.000\n",
            "links": [],
            "url": RYAN_URL,
            "captured_at": CAPTURED,
        }
        p = pasta / "snapshot.json"
        p.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
        return p

    def _executar(self, root: Path, snapshot, dry_run: bool = False, rollback=None):
        from core.paths import Campaign as CoreCampaign
        from factories.scraper import cli

        saida = io.StringIO()
        args = SimpleNamespace(
            campaign="ryan-serhant",
            snapshot=str(snapshot) if snapshot else "",
            dry_run=dry_run,
            rollback=rollback,
        )
        with mock.patch.object(
            CoreCampaign, "find", classmethod(lambda cls, name: SimpleNamespace(root=root))
        ), redirect_stdout(saida):
            retorno = cli.cmd_project(args)
        return retorno, saida.getvalue()

    def _rodar(self, root: Path, snapshot: Path, dry_run: bool) -> dict:
        retorno, _ = self._executar(root, snapshot, dry_run=dry_run)
        return retorno

    def test_snapshot_com_queries_objeto_unico_tambem_funciona(self):
        # O golden cru guarda um objeto por query; o snapshot do collector,
        # listas. O shim aceita os dois formatos em vez de virar warnings.
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "campanha"
            (root / "documentos").mkdir(parents=True)
            golden = Path(__file__).resolve().parent / "golden" / "scraper"
            fixture = json.loads((golden / "2026-12-14T021114_queries.json").read_text(encoding="utf-8"))
            snap = {
                "queries": fixture["queries"],
                "inner_text": "Orçamento\n$3.362 / $5.000\n",
                "links": [],
                "url": RYAN_URL,
                "captured_at": CAPTURED,
            }
            snapshot = base / "snapshot-objeto.json"
            snapshot.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
            saida = self._rodar(root, snapshot, dry_run=False)
            self.assertEqual(saida["hashtags_adicionadas"], ["TheInsideDeal", "SamSchneider"])

    def test_dry_run_zero_escrita_e_apply_projeta(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "campanha"
            (root / "documentos").mkdir(parents=True)
            (root / "bruto").mkdir()
            snapshot = self._snapshot(base)

            antes = sha1_arvore(root)
            saida = self._rodar(root, snapshot, dry_run=True)
            self.assertTrue(saida["dry_run"])
            self.assertEqual(sha1_arvore(root), antes)
            self.assertFalse((root / ".clippia" / "scraper" / "runs").exists())  # dry-run não cria journal

            saida2 = self._rodar(root, snapshot, dry_run=False)
            self.assertEqual(saida2["hashtags_adicionadas"], ["TheInsideDeal", "SamSchneider"])
            self.assertTrue((root / "documentos" / "REGRAS.md").is_file())
            self.assertTrue((root / "documentos" / "campanha.md").is_file())
            cfg = json.loads((root / ".clippia" / "campanha.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg["hashtags_base"], ["TheInsideDeal", "SamSchneider"])

    def test_i1_snapshot_com_briefs_popula_fontes_via_cli(self):
        # Fix round 1 (I1): replay com snapshot.briefs precisa alimentar
        # parse_campaign(episodes=...) — senão merge_fontes recebe [].
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "campanha"
            (root / "documentos").mkdir(parents=True)
            snapshot = self._snapshot(base)
            snap = json.loads(snapshot.read_text(encoding="utf-8"))
            golden = Path(__file__).resolve().parent / "golden" / "scraper"
            brief = (golden / "2026-12-14T004311_brief.txt").read_text(encoding="utf-8")
            snap["briefs"] = [
                {
                    "origin": "gdoc",
                    "source_url": "https://docs.google.com/document/d/"
                    "1jxwAkUtRsSvCMgxImRMNbHHTWz09fdYb/edit",
                    "sha256": "0" * 64,
                    "text": brief,
                }
            ]
            snapshot.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
            saida = self._rodar(root, snapshot, dry_run=False)
            self.assertIn("5nNJtvwZYPo", saida["fontes_adicionados"].values())
            dados = yaml.safe_load(
                (root / "documentos" / "fontes.yaml").read_text(encoding="utf-8")
            )
            gravados = {e.get("video_id") for e in dados["fontes"].values()}
            self.assertIn("5nNJtvwZYPo", gravados)
            self.assertIn("1glTrGbI_bcBmnQ1nrG937jTjr_9hycmW", gravados)

    def test_i4_snapshot_escalar_e_lista_com_nao_dict_recusam(self):
        from factories.scraper.cli import _carregar_snapshot

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for nome, consultas in (
                ("escalar", {"campaigns/detail": 42}),
                ("lista-ruim", {"campaigns/detail": [42]}),
            ):
                snap = base / f"{nome}.json"
                snap.write_text(
                    json.dumps({"queries": consultas, "captured_at": CAPTURED}),
                    encoding="utf-8",
                )
                with self.assertRaises(SystemExit) as ctx:
                    _carregar_snapshot(str(snap))
                self.assertIn("queries", str(ctx.exception))

    def test_snapshot_lista_com_null_filtra_none(self):
        # Rodada guillaume: submissions/summary/campaign=[null] não pode rejeitar o snapshot.
        from factories.scraper.cli import _carregar_snapshot

        with tempfile.TemporaryDirectory() as tmp:
            snap = Path(tmp) / "snap.json"
            snap.write_text(json.dumps({
                "queries": {
                    "submissions/summary/campaign": [None],
                    "campaigns/detail": [None, {"id": "x"}],
                    "vazia": [None, None],
                },
                "captured_at": CAPTURED,
            }), encoding="utf-8")
            dados = _carregar_snapshot(str(snap))
            self.assertEqual(dados["queries"]["submissions/summary/campaign"], [])
            self.assertEqual(dados["queries"]["campaigns/detail"], [{"id": "x"}])
            self.assertEqual(dados["queries"]["vazia"], [])

    def test_i4_warnings_parse_impressos_no_relatorio(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "campanha"
            (root / "documentos").mkdir(parents=True)
            snapshot = self._snapshot(base)
            saida, texto = self._executar(root, snapshot, dry_run=False)
            self.assertTrue(saida["warnings_parse"], "fixture deveria gerar algum warning de parse")
            for codigo in saida["warnings_parse"]:
                self.assertIn(codigo, texto)

    def test_i3_apply_e_rollback_restauram_arvore(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "campanha"
            (root / "documentos").mkdir(parents=True)
            (root / "bruto").mkdir()
            (root / "documentos" / "fontes.yaml").write_text(RYAN_FONTES_TEXT, encoding="utf-8")
            (root / "documentos" / "REGRAS.md").write_text("# curado\n", encoding="utf-8")
            cfg = root / ".clippia" / "campanha.json"
            cfg.parent.mkdir(parents=True)
            cfg.write_text(json.dumps(RYAN_CAMPANHA_JSON, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            snapshot = self._snapshot(base)
            antes = {
                k: v for k, v in sha1_arvore(root).items()
                if not k.startswith(".clippia/scraper/runs/")
            }

            aplicada, _ = self._executar(root, snapshot, dry_run=False)
            run_id = aplicada.get("run_id")
            self.assertTrue(run_id, aplicada)
            journal = root / ".clippia" / "scraper" / "runs" / run_id
            self.assertTrue((journal / "manifesto.json").is_file())

            revertida, texto = self._executar(root, None, rollback=run_id)
            self.assertEqual(revertida["rollback"], run_id)
            self.assertIn(run_id, texto)
            depois = {
                k: v for k, v in sha1_arvore(root).items()
                if not k.startswith(".clippia/scraper/runs/")
            }
            self.assertEqual(depois, antes)

    def test_i3_rollback_inexistente_erro_nomeado_sem_escrita(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "campanha"
            (root / "documentos").mkdir(parents=True)
            (root / "documentos" / "fontes.yaml").write_text(RYAN_FONTES_TEXT, encoding="utf-8")
            antes = sha1_arvore(root)
            with self.assertRaises(SystemExit) as ctx:
                self._executar(root, None, rollback="run-que-nao-existe")
            self.assertIn("run-que-nao-existe", str(ctx.exception))
            self.assertEqual(sha1_arvore(root), antes)


if __name__ == "__main__":
    unittest.main()
