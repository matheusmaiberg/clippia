"""Portas de leitura da factory `context`: 4 casos × 10 portas (G1.1).

Cada porta tem um teste de caso bom, schema desconhecido, arquivo corrompido e
arquivo ausente. Nenhum caso pode levantar; schema desconhecido vira `ok=False`
com aviso `formato_desconhecido`.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.paths import Campaign  # noqa: E402
from factories.context.leitores import (  # noqa: E402
    assets,
    clipes,
    config,
    fontes,
    post,
    rejeicoes,
    review,
    runs,
    tracking,
    transcricao,
)
from fixtures.context import build  # noqa: E402

PORTAS = ("fontes", "transcricao", "runs", "clipes", "review", "post", "tracking", "assets", "rejeicoes", "config")

PORTAS_LER = {
    "fontes": fontes.ler,
    "transcricao": lambda c: transcricao.ler(c, "ep1"),
    "runs": lambda c: runs.ler(c, ("ep1",)),
    "clipes": clipes.ler,
    "review": review.ler,
    "post": post.ler,
    "tracking": tracking.ler,
    "assets": assets.ler,
    "rejeicoes": rejeicoes.ler,
    "config": config.ler,
}

# Arquivo que a porta lê primeiro em cada caso. `None` = a porta aceita ausência.
ALVO = {
    "fontes": lambda c: c.documento("fontes.yaml"),
    "transcricao": lambda c: c.interno / "transcript_health" / "ep1.json",
    "runs": lambda c: c.interno / "runs" / "20260101-000001_swarm" / "run.json",
    "clipes": lambda c: c.cortes / "001 Clip Um" / "_fontes" / "b" / "clip.json",
    "review": lambda c: c.cortes / "001 Clip Um" / "_fontes" / "b" / "review.json",
    "post": lambda c: c.cortes / "001 Clip Um" / "_fontes" / "b" / "post.json",
    "tracking": lambda c: c.documento("tracking.md"),
    "assets": lambda c: c.root / "assets" / "ep1" / "_manifest" / "manifesto.json",
    "rejeicoes": lambda c: c.interno / "exclusoes.json",
    "config": lambda c: c.interno / "campanha.json",
}

SCHEMA_DESCONHECIDO = {
    "fontes": "fontes/9",
    "transcricao": "transcript_health/9",
    "runs": "swarm_run/9",
    "clipes": "clip/9",
    "review": "clip-review/9",
    "post": "post/9",
    "tracking": "tracking/9",
    "assets": "episode-assets/9",
    "rejeicoes": "exclusoes/9",
    "config": "campanha/9",
}


def _campanha(root: Path) -> Campaign:
    return Campaign(root)


def _hash_arvore(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[p.relative_to(root).as_posix()] = hashlib.sha1(p.read_bytes()).hexdigest()
    return out


class BaseFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def nova(self) -> Campaign:
        return _campanha(build.campanha_nova(self.tmp / "N1"))

    def vazia(self) -> Campaign:
        root = self.tmp / "vazia"
        root.mkdir(parents=True, exist_ok=True)
        return _campanha(root)

    def _trocar_schema(self, c: Campaign, porta: str) -> None:
        p = ALVO[porta](c)
        schema = SCHEMA_DESCONHECIDO[porta]
        if porta == "fontes":
            texto = p.read_text(encoding="utf-8")
            p.write_text(f"schema: {schema}\n" + texto, encoding="utf-8")
            return
        d = json.loads(p.read_text(encoding="utf-8"))
        d["schema"] = schema
        p.write_text(json.dumps(d), encoding="utf-8")


class TestBom(BaseFixture):
    """Caso bom: a porta aceita a fixture N1."""

    def test_bom_fontes(self):
        self.assertTrue(fontes.ler(self.nova()).ok)

    def test_bom_transcricao(self):
        self.assertTrue(transcricao.ler(self.nova(), "ep1").ok)

    def test_bom_runs(self):
        self.assertTrue(runs.ler(self.nova(), ("ep1",)).ok)

    def test_bom_clipes(self):
        self.assertTrue(clipes.ler(self.nova()).ok)

    def test_bom_review(self):
        self.assertTrue(review.ler(self.nova()).ok)

    def test_bom_post(self):
        self.assertTrue(post.ler(self.nova()).ok)

    def test_bom_tracking(self):
        self.assertTrue(tracking.ler(self.nova()).ok)

    def test_bom_assets(self):
        self.assertTrue(assets.ler(self.nova()).ok)

    def test_bom_rejeicoes(self):
        self.assertTrue(rejeicoes.ler(self.nova()).ok)

    def test_bom_config(self):
        self.assertTrue(config.ler(self.nova()).ok)


class TestAusente(BaseFixture):
    """Caso ausente: campanha vazia, nenhuma porta levanta."""

    def test_ausente_fontes(self):
        leitura = fontes.ler(self.vazia())
        self.assertTrue(leitura.ok)
        self.assertTrue(any(a.codigo == "sem_fontes_yaml" for a in leitura.avisos))

    def test_ausente_transcricao(self):
        leitura = transcricao.ler(self.vazia(), "ep1")
        self.assertFalse(leitura.ok)
        self.assertEqual(leitura.avisos[0].codigo, "ausente")

    def test_ausente_runs(self):
        leitura = runs.ler(self.vazia())
        self.assertTrue(leitura.ok)
        self.assertEqual(leitura.valor.runs, ())

    def test_ausente_clipes(self):
        leitura = clipes.ler(self.vazia())
        self.assertTrue(leitura.ok)
        self.assertEqual(leitura.valor.clipes, ())

    def test_ausente_review(self):
        leitura = review.ler(self.vazia())
        self.assertTrue(leitura.ok)
        self.assertEqual(leitura.valor.reviews, ())

    def test_ausente_post(self):
        leitura = post.ler(self.vazia())
        self.assertTrue(leitura.ok)
        self.assertEqual(leitura.valor.posts, ())

    def test_ausente_tracking(self):
        leitura = tracking.ler(self.vazia())
        self.assertTrue(leitura.ok)
        self.assertEqual(leitura.valor.posts, ())

    def test_ausente_assets(self):
        leitura = assets.ler(self.vazia())
        self.assertTrue(leitura.ok)
        self.assertEqual(leitura.valor.assets, ())

    def test_ausente_rejeicoes(self):
        leitura = rejeicoes.ler(self.vazia())
        self.assertTrue(leitura.ok)
        self.assertEqual(leitura.valor.rotulos, ())

    def test_ausente_config(self):
        leitura = config.ler(self.vazia())
        self.assertTrue(leitura.ok)
        self.assertFalse(leitura.valor.sinais_ativado)


class TestSchemaDesconhecido(BaseFixture):
    """Caso schema desconhecido: `ok=False` + aviso com o schema lido."""

    def _assert_unknown(self, leitura, schema):
        self.assertFalse(leitura.ok)
        self.assertTrue(any(a.codigo == "formato_desconhecido" for a in leitura.avisos), leitura.avisos)
        self.assertIn(schema, leitura.schemas_vistos)

    def test_schema_desconhecido_fontes(self):
        c = self.nova()
        self._trocar_schema(c, "fontes")
        self._assert_unknown(fontes.ler(c), "fontes/9")

    def test_schema_desconhecido_transcricao(self):
        c = self.nova()
        self._trocar_schema(c, "transcricao")
        self._assert_unknown(transcricao.ler(c, "ep1"), "transcript_health/9")

    def test_schema_desconhecido_runs(self):
        root = self.tmp / "runs_desconhecido"
        (root / ".clippia" / "runs" / "r1").mkdir(parents=True)
        (root / ".clippia" / "runs" / "r1" / "run.json").write_text('{"schema": "swarm_run/9"}', encoding="utf-8")
        self._assert_unknown(runs.ler(_campanha(root)), "swarm_run/9")

    def test_schema_desconhecido_clipes(self):
        root = self.tmp / "clipes_desconhecido"
        d = root / "cortes" / "001 X" / "_fontes" / "a"
        d.mkdir(parents=True)
        (d / "clip.json").write_text('{"schema": "clip/9"}', encoding="utf-8")
        self._assert_unknown(clipes.ler(_campanha(root)), "clip/9")

    def test_schema_desconhecido_review(self):
        root = self.tmp / "review_desconhecido"
        d = root / "cortes" / "001 X" / "_fontes" / "a"
        d.mkdir(parents=True)
        (d / "review.json").write_text('{"schema": "clip-review/9"}', encoding="utf-8")
        self._assert_unknown(review.ler(_campanha(root)), "clip-review/9")

    def test_schema_desconhecido_post(self):
        root = self.tmp / "post_desconhecido"
        d = root / "cortes" / "001 X" / "_fontes" / "a"
        d.mkdir(parents=True)
        (d / "post.json").write_text('{"schema": "post/9"}', encoding="utf-8")
        self._assert_unknown(post.ler(_campanha(root)), "post/9")

    def test_schema_desconhecido_tracking(self):
        root = self.tmp / "tracking_desconhecido"
        (root / "documentos").mkdir(parents=True)
        (root / "documentos" / "tracking.md").write_text("---\nschema: tracking/9\n---\n", encoding="utf-8")
        self._assert_unknown(tracking.ler(_campanha(root)), "tracking/9")

    def test_schema_desconhecido_assets(self):
        root = self.tmp / "assets_desconhecido"
        d = root / "assets" / "ep1" / "_manifest"
        d.mkdir(parents=True)
        (d / "manifesto.json").write_text('{"schema": "episode-assets/9"}', encoding="utf-8")
        self._assert_unknown(assets.ler(_campanha(root)), "episode-assets/9")

    def test_schema_desconhecido_rejeicoes(self):
        root = self.tmp / "rejeicoes_desconhecido"
        (root / ".clippia").mkdir(parents=True)
        (root / ".clippia" / "exclusoes.json").write_text('{"schema": "exclusoes/9"}', encoding="utf-8")
        self._assert_unknown(rejeicoes.ler(_campanha(root)), "exclusoes/9")

    def test_schema_desconhecido_config(self):
        root = self.tmp / "config_desconhecido"
        (root / ".clippia").mkdir(parents=True)
        (root / ".clippia" / "campanha.json").write_text('{"schema": "campanha/9"}', encoding="utf-8")
        self._assert_unknown(config.ler(_campanha(root)), "campanha/9")


class TestCorrompido(BaseFixture):
    """Caso corrompido: JSON inválido nunca levanta."""

    def _corromper(self, porta: str):
        c = self.nova()
        ALVO[porta](c).write_text("{isto não é json", encoding="utf-8")
        leitura = PORTAS_LER[porta](c)
        self.assertIsInstance(leitura.ok, bool)

    def test_corrompido_fontes(self):
        self._corromper("fontes")

    def test_corrompido_transcricao(self):
        self._corromper("transcricao")

    def test_corrompido_runs(self):
        self._corromper("runs")

    def test_corrompido_clipes(self):
        self._corromper("clipes")

    def test_corrompido_review(self):
        self._corromper("review")

    def test_corrompido_post(self):
        self._corromper("post")

    def test_corrompido_tracking(self):
        self._corromper("tracking")

    def test_corrompido_assets(self):
        self._corromper("assets")

    def test_corrompido_rejeicoes(self):
        self._corromper("rejeicoes")

    def test_corrompido_config(self):
        self._corromper("config")


class TestConteudo(BaseFixture):
    """Conteúdo derivado das fixtures (além do 4 × 10)."""

    def test_conteudo_da_n1(self):
        c = self.nova()
        self.assertEqual(fontes.ler(c).valor.ids, ("ep1",))
        self.assertTrue(transcricao.ler(c, "ep1").valor.tem_json)
        self.assertEqual(transcricao.ler(c, "ep1").valor.health_status, "ok")

        r = runs.ler(c, ("ep1",)).valor
        self.assertEqual({x.classe for x in r.runs}, {"aprovado", "so_finder", "so_mapa"})
        self.assertEqual(r.por_classe, {"aprovado": 1, "so_finder": 1, "so_mapa": 1})
        self.assertTrue(r.aprovacoes)
        self.assertEqual(len(r.registros), 2)

        cl = clipes.ler(c).valor
        self.assertEqual([x.numero for x in cl.clipes], [1, 2, 3, 4])
        self.assertEqual(cl.clipes[0].estado, "aprovado")
        self.assertEqual(cl.clipes[1].estado, "desatualizado")
        self.assertTrue(cl.clipes[2].final_por_mtime)
        self.assertEqual(cl.clipes[3].estado, "rascunho_ia")
        self.assertEqual(cl.clipes[3].segments, ((200.0, 220.0),))
        self.assertEqual(cl.clipes[0].segments, ((100.0, 160.0),))
        self.assertEqual(cl.clipes[0].final.version, "b")

        self.assertEqual(review.ler(c).valor.reviews[0].estado, "aprovado")
        self.assertTrue(post.ler(c).valor.posts[0].post_ok)
        self.assertTrue(any(p.clip_id == "C03" and p.status == "posted" for p in tracking.ler(c).valor.posts))
        self.assertEqual(len(assets.ler(c).valor.assets), 1)
        self.assertTrue(assets.ler(c).valor.assets[0].tem_meta)
        self.assertEqual(assets.ler(c).valor.assets[0].usado_em_clip, (1,))
        self.assertEqual(len(rejeicoes.ler(c).valor.rotulos), 1)
        self.assertEqual(len(rejeicoes.ler(c).valor.exclusoes), 1)
        self.assertTrue(config.ler(c).valor.sinais_ativado)

    def test_duas_lives(self):
        c = _campanha(build.campanha_duas_lives(self.tmp / "N2"))
        v = fontes.ler(c).valor
        self.assertEqual(v.ids, ("epa", "epb"))
        self.assertTrue(all(f.existe for f in v.fontes))

    def test_legado(self):
        c = _campanha(build.campanha_legada(self.tmp / "L1"))
        cl = clipes.ler(c).valor
        self.assertEqual(len(cl.clipes), 1)
        self.assertEqual(cl.clipes[0].layout, "legado")
        self.assertEqual(cl.clipes[0].numero, 1)
        r = runs.ler(c, ("ep1",)).valor
        self.assertEqual(r.runs[0].classe, "legado_find")
        self.assertEqual(len(r.registros), 1)
        self.assertEqual(len(tracking.ler(c).valor.posts), 1)
        self.assertTrue(tracking.ler(c).valor.tem_legado_csv)


class TestNaoEscreve(BaseFixture):
    def test_hash_da_arvore_identico(self):
        c = self.nova()
        antes = _hash_arvore(c.root)
        for ler in PORTAS_LER.values():
            ler(c)
        self.assertEqual(_hash_arvore(c.root), antes)


class TestUnits(BaseFixture):
    def test_run_velho_e_cache_ausente(self):
        c = _campanha(build.campanha_units(self.tmp / "V"))
        valor = runs.ler(c, ("ep1",)).valor
        por_nome = {r.nome: r for r in valor.runs}
        self.assertTrue(por_nome["20260101-000001_swarm"].transcricao_velha)
        self.assertIsNone(por_nome["20260102-000002_swarm"].transcricao_velha)
        avisos = [a.codigo for a in por_nome["20260102-000002_swarm"].avisos]
        self.assertIn("units_nao_verificavel", avisos)


class TestOrdenado(BaseFixture):
    def _invertido(self):
        real_iterdir = Path.iterdir
        real_glob = Path.glob

        def iterdir(p):
            return iter(sorted(real_iterdir(p), key=lambda x: x.name, reverse=True))

        def glob(p, pattern):
            return iter(sorted(real_glob(p, pattern), key=lambda x: str(x), reverse=True))

        return mock.patch.multiple(Path, iterdir=iterdir, glob=glob)

    def test_mesma_saida_com_diretorio_embaralhado(self):
        c = self.nova()
        antes_runs = [(r.nome, r.classe, r.episode) for r in runs.ler(c, ("ep1",)).valor.runs]
        antes_clipes = [(x.numero, x.estado) for x in clipes.ler(c).valor.clipes]
        antes_posts = [(p.clip_id, p.status) for p in tracking.ler(c).valor.posts]
        with self._invertido():
            depois_runs = [(r.nome, r.classe, r.episode) for r in runs.ler(c, ("ep1",)).valor.runs]
            depois_clipes = [(x.numero, x.estado) for x in clipes.ler(c).valor.clipes]
            depois_posts = [(p.clip_id, p.status) for p in tracking.ler(c).valor.posts]
        self.assertEqual(antes_runs, depois_runs)
        self.assertEqual(antes_clipes, depois_clipes)
        self.assertEqual(antes_posts, depois_posts)


if __name__ == "__main__":
    unittest.main()
