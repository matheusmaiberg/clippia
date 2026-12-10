"""G2 (G-DEDUP): dedup entre runs, estabilidade, determinismo e ligação com clipes."""
from __future__ import annotations

import json
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.paths import Campaign  # noqa: E402
from factories.context import momentos  # noqa: E402
from factories.context.leitores import clipes as porta_clipes  # noqa: E402
from factories.context.leitores import runs as porta_runs  # noqa: E402
from factories.context.leitores.rejeicoes import RejeicoesValor  # noqa: E402
from factories.context.leitores.runs import RegistroMomento  # noqa: E402
from factories.context.momentos import LigacaoClipe  # noqa: E402
from fixtures.context import build  # noqa: E402


def reg(
    run: str,
    mid: str,
    start: float | None,
    end: float | None,
    *,
    episode: str = "ep1",
    units: str = "u",
    votes: int = 0,
    verdict: str = "",
    prioridade: int = 4,
    title: str = "",
) -> RegistroMomento:
    return RegistroMomento(
        run=run,
        id=mid,
        moment_id=mid,
        episode=episode,
        start=start,
        end=end,
        u_start="",
        u_end="",
        parts=(),
        title=title,
        hook="",
        category="",
        votes=votes,
        verdict=verdict,
        retention=None,
        units_sha1=units,
        stage="critic",
        prioridade=prioridade,
    )


def membros(grupo) -> list[str]:
    return [f"{m.run}/{m.id}" for m in grupo.membros]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def campanha(self, nome: str, builder) -> Campaign:
        return Campaign(builder(self.tmp / nome))


class TestDedup(unittest.TestCase):
    def test_g2_1_duplicata_exata_entre_runs(self):
        grupos = momentos.agrupar(
            [
                reg("20260102-000002_swarm", "k009", 100.0, 160.0),
                reg("20260101-000001_swarm", "k001", 100.0, 160.0),
            ]
        )
        self.assertEqual(len(grupos), 1)
        self.assertEqual(len(grupos[0].membros), 2)
        self.assertEqual(grupos[0].ancora, "20260101-000001_swarm/k001")
        self.assertEqual(grupos[0].apelido, "M01")

    def test_g2_2_contido(self):
        self.assertEqual(momentos.sobreposicao(100.0, 160.0, 110.0, 150.0), 1.0)
        grupos = momentos.agrupar(
            [reg("r1", "a", 100.0, 160.0), reg("r2", "b", 110.0, 150.0)]
        )
        self.assertEqual(len(grupos), 1)

    def test_g2_3_borda_do_limiar(self):
        self.assertAlmostEqual(momentos.sobreposicao(0.0, 100.0, 41.0, 141.0), 0.59)
        self.assertAlmostEqual(momentos.sobreposicao(0.0, 100.0, 40.0, 140.0), 0.60)
        fora = momentos.agrupar([reg("r1", "a", 0.0, 100.0), reg("r2", "b", 41.0, 141.0)])
        dentro = momentos.agrupar([reg("r1", "a", 0.0, 100.0), reg("r2", "b", 40.0, 140.0)])
        self.assertEqual(len(fora), 2)
        self.assertEqual(len(dentro), 1)

    def test_g2_4_cadeia_sem_transitividade(self):
        a, b, c = reg("r1", "a", 0.0, 100.0), reg("r2", "b", 30.0, 130.0), reg("r3", "c", 60.0, 160.0)
        self.assertAlmostEqual(momentos.sobreposicao(0.0, 100.0, 30.0, 130.0), 0.7)
        self.assertAlmostEqual(momentos.sobreposicao(30.0, 130.0, 60.0, 160.0), 0.7)
        self.assertAlmostEqual(momentos.sobreposicao(0.0, 100.0, 60.0, 160.0), 0.4)
        grupos = momentos.agrupar([a, b, c])
        self.assertEqual(len(grupos), 2)
        self.assertEqual(membros(grupos[0]), ["r1/a", "r2/b"])
        self.assertEqual(membros(grupos[1]), ["r3/c"])

    def test_sem_span_valido_nao_funde(self):
        grupos = momentos.agrupar(
            [reg("r1", "a", None, None), reg("r2", "b", None, None), reg("r3", "c", 0.0, 0.0)]
        )
        self.assertEqual(len(grupos), 3)

    def test_limiar_customizado(self):
        registros = [reg("r1", "a", 0.0, 100.0), reg("r2", "b", 41.0, 141.0)]
        self.assertEqual(len(momentos.agrupar(registros, limiar=0.5)), 1)
        self.assertEqual(momentos.LIMIAR_DEDUP, 0.6)
        self.assertEqual(momentos.LIMIAR_CLIPE, 0.5)


class TestFixtures(Base):
    def test_g2_5_episodios_diferentes_mesmos_segundos(self):
        c = self.campanha("N2", build.campanha_duas_lives)
        registros = porta_runs.ler(c, ("epa", "epb")).valor.registros
        self.assertEqual(len(registros), 2)
        grupos = momentos.agrupar(registros)
        self.assertEqual(len(grupos), 2)
        self.assertEqual({g.episode for g in grupos}, {"epa", "epb"})

    def test_g2_6_transcricao_diferente_mesmos_segundos(self):
        c = self.campanha("V", build.campanha_units)
        registros = porta_runs.ler(c, ("ep1",)).valor.registros
        self.assertEqual({r.units_sha1 for r in registros}, {"a" * 40, "sem-cache"})
        grupos = momentos.agrupar(registros)
        self.assertEqual(len(grupos), 1)
        self.assertEqual(len(grupos[0].membros), 2)


class TestB15(Base):
    def setUp(self):
        super().setUp()
        self.c = self.campanha("B15", build.campanha_b15)
        self.valor_runs = porta_runs.ler(self.c, ("ep1",)).valor
        self.grupos = momentos.agrupar(self.valor_runs.registros)

    def test_medidas_da_fixture(self):
        self.assertEqual(len(self.valor_runs.runs), 13)
        self.assertEqual(
            self.valor_runs.por_classe,
            {
                "aprovado": 1,
                "com_make": 1,
                "no_portao": 1,
                "sem_candidatos": 2,
                "so_finder": 1,
                "so_mapa": 5,
                "vazio": 2,
            },
        )
        self.assertEqual(len(self.valor_runs.registros), 49)
        self.assertEqual(len(self.grupos), 19)
        self.assertEqual(sum(len(g.membros) for g in self.grupos), 49)

    def test_g2_7_estabilidade_por_prefixo(self):
        todos = self.valor_runs.registros
        completo = {g.ancora: g for g in self.grupos}
        nomes = [r.nome for r in self.valor_runs.runs]
        for k in range(1, len(nomes) + 1):
            prefixo = [r for r in todos if r.run in set(nomes[:k])]
            for g in momentos.agrupar(prefixo):
                with self.subTest(k=k, ancora=g.ancora):
                    cheio = completo[g.ancora]
                    self.assertEqual(g.apelido, cheio.apelido)
                    self.assertEqual(g.membros, cheio.membros[: len(g.membros)])

    def test_g2_8_determinismo_com_entrada_embaralhada(self):
        def serializado(registros) -> str:
            return json.dumps(
                [g.como_dict() for g in momentos.agrupar(registros)],
                ensure_ascii=False,
                sort_keys=True,
            )

        esperado = serializado(self.valor_runs.registros)
        rng = random.Random(42)
        for i in range(20):
            bagunca = list(self.valor_runs.registros)
            rng.shuffle(bagunca)
            with self.subTest(embaralhamento=i):
                self.assertEqual(serializado(bagunca), esperado)

    def test_g2_10_ligacao_clipe_momento(self):
        valor_clipes = porta_clipes.ler(self.c).valor
        self.assertEqual(len(valor_clipes.clipes), 15)
        ligacoes = momentos.ligar_clipes(self.grupos, valor_clipes.clipes)
        self.assertEqual(len(ligacoes.por_clipe), 15)  # 15/15 ligados
        usados = [g for g in self.grupos if ligacoes.de(g)]
        self.assertEqual(len(usados), 13)
        self.assertEqual(len(self.grupos) - len(usados), 6)  # livres
        pares = [g for g in self.grupos if len(ligacoes.de(g)) == 2]
        self.assertEqual(len(pares), 2)
        avisos = momentos.avisos_ligacao(self.grupos, ligacoes)
        self.assertEqual(len(avisos), 2)
        self.assertTrue(all(a.codigo == "momento_em_2_clipes" for a in avisos))
        for g in pares:
            self.assertEqual(momentos.estado(g, clipes=ligacoes.de(g)).startswith("usado: "), True)
        for g in self.grupos:
            if not ligacoes.de(g):
                self.assertEqual(momentos.estado(g), "livre")


class TestEstado(unittest.TestCase):
    def setUp(self):
        self.grupo = momentos.agrupar([reg("r1", "k001", 100.0, 160.0, title="Momento")])[0]

    def test_usado(self):
        lig = LigacaoClipe(numero=8, titulo="t", cobertura=1.0)
        self.assertEqual(momentos.estado(self.grupo, clipes=(lig,)), "usado: 008")

    def test_rejeitado_usuario_pelo_portao(self):
        aprovacao = {"schema": "swarm_approval/1", "ids": ["outro"]}
        self.assertEqual(momentos.estado(self.grupo, aprovacao=aprovacao), "rejeitado_usuario")
        self.assertEqual(momentos.estado(self.grupo, aprovacao={"ids": ["k001"]}), "livre")
        self.assertEqual(momentos.estado(self.grupo, aprovacao={"ids": None}), "livre")

    def test_rejeitado_usuario_por_rotulo(self):
        rej = RejeicoesValor(rotulos=({"clip": "C01", "nota": 0, "inicio": 100.0, "fim": 160.0},), erros=(), exclusoes=())
        self.assertEqual(momentos.estado(self.grupo, rej), "rejeitado_usuario")
        ok = RejeicoesValor(rotulos=({"clip": "C01", "nota": 1, "inicio": 100.0, "fim": 160.0},), erros=(), exclusoes=())
        self.assertEqual(momentos.estado(self.grupo, ok), "livre")

    def test_rejeitado_usuario_por_review_editorial(self):
        lig = LigacaoClipe(numero=8, titulo="t", cobertura=1.0, estado="rejeitado", motivos=("gancho",))
        self.assertEqual(momentos.estado(self.grupo, clipes=(lig,)), "rejeitado_usuario")
        tecnico = LigacaoClipe(numero=8, titulo="t", cobertura=1.0, estado="rejeitado", motivos=("audio",))
        self.assertEqual(momentos.estado(self.grupo, clipes=(tecnico,)), "usado: 008")

    def test_excluido(self):
        rej = RejeicoesValor(rotulos=(), erros=(), exclusoes=({"start": 100.0, "end": 160.0, "motivo": "promo"},))
        self.assertEqual(momentos.estado(self.grupo, rej), "excluido")
        erros = RejeicoesValor(rotulos=(), erros=({"inicio": 100.0, "fim": 160.0, "motivo": "x"},), exclusoes=())
        self.assertEqual(momentos.estado(self.grupo, erros), "excluido")
        parcial = RejeicoesValor(rotulos=(), erros=(), exclusoes=({"start": 100.0, "end": 110.0},))
        self.assertEqual(momentos.estado(self.grupo, parcial), "livre")

    def test_rejeitado_ia_e_livre(self):
        rejeitado = momentos.agrupar([reg("r1", "a", 100.0, 160.0, verdict="rejeitado")])[0]
        self.assertEqual(momentos.estado(rejeitado), "rejeitado_ia")
        misto = momentos.agrupar(
            [reg("r1", "a", 100.0, 160.0, verdict="rejeitado"), reg("r2", "b", 100.0, 160.0, verdict="aprovado")]
        )[0]
        self.assertEqual(momentos.estado(misto), "livre")
        self.assertEqual(momentos.estado(self.grupo), "livre")


class TestAgregados(unittest.TestCase):
    def test_votos_titulo_e_runs(self):
        grupos = momentos.agrupar(
            [
                reg("r1", "a", 100.0, 160.0, votes=1),
                reg("r2", "b", 100.0, 160.0, votes=5, title="Título"),
                reg("r3", "c", 100.0, 160.0, votes=3),
            ]
        )
        g = grupos[0]
        self.assertEqual(g.votos, 5)
        self.assertEqual(g.titulo, "Título")
        self.assertEqual(g.runs, ("r1", "r2", "r3"))
        self.assertEqual(g.start, 100.0)
        self.assertEqual(g.end, 160.0)


if __name__ == "__main__":
    unittest.main()
