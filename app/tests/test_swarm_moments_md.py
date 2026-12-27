"""Testes da F5 (swarm-simplificacao): `documentos/moments.md` por campanha (PRD §7.3), `--episode all`, escrita atômica. 0 rede."""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core import settings  # noqa: E402
from core.atomicio import write_json  # noqa: E402
from core.contracts import UnitIndex  # noqa: E402
from core.paths import Campaign  # noqa: E402
from factories.agents.models import router  # noqa: E402
from factories.agents.swarm import cli, replay, runner  # noqa: E402
from factories.agents.swarm.agentes import moments_md  # noqa: E402
from factories.agents.swarm.agentes.common import Ctx  # noqa: E402
from tests.test_swarm_nota import TransporteEixos, TransporteNota, _pool_doc, _rodar_nota  # noqa: E402
from tests.test_swarm_pool import MODELO  # noqa: E402

LINHA = re.compile(r"^\| \d+ \|")


def _m(i, nota, ini, fim, ret=0.5, **kw):
    return {"id": f"m{i:03d}", "rank": i, "start": ini, "end": fim, "title": kw.get("title", f"t{i}"), "hook": "h",
            "flags": {"nota": nota, "motivo": kw.get("motivo", "porque"), "riscos": kw.get("riscos", []), "origem": "ficha", "retencao": ret}}


def _run(c, name, ep, moms, lacunas=None, removidos=0, health=None):
    d = c.runs / name
    d.mkdir(parents=True, exist_ok=True)
    write_json(d / "moments.json", {"schema": "moments/1", "episode": ep, "moments": moms})
    write_json(d / "run.json", {"run": name, "episode": ep, "health": health})
    write_json(d / "nota.json", {"data": {"model": "nvidia/x", "metrics": {"removidos": removidos}}, "phase": "nota"})
    if lacunas:
        write_json(d / "pool.json", {"data": {"lacunas_sem_ia": lacunas}, "phase": "pool"})
    return d


def _cels(linha):
    return [x.strip() for x in linha.strip().strip("|").split("|")]


class MdBase(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(prefix="momd-")
        self.addCleanup(self._td.cleanup)
        self.root = Path(self._td.name)
        (self.root / settings.load().paths.pastas["documentos"]).mkdir(parents=True)
        self.c = Campaign(root=self.root)

    def md(self):
        return moments_md.caminho(self.c).read_text(encoding="utf-8")

    def linhas(self):
        return [l for l in self.md().splitlines() if LINHA.match(l)]


class MdTests(MdBase):
    def test_md_uma_linha_por_momento(self):
        _run(self.c, "20261201-000001_swarm", "ep1", [_m(1, 5, 10, 40), _m(2, None, 50, 90), _m(3, 8, 100, 130)])
        moments_md.regerar(self.c)
        self.assertEqual(len(self.linhas()), 3)
        self.assertIn("Total: 3 momentos · 0 removidos · 1 sem nota da IA · 0 lacuna sem IA", self.md())

    def test_md_ordenado_nota_desc_nulos_no_fim(self):
        # run legado (sem `rank` no moments/1): fallback histórico nota desc, nulos no fim
        moms = [_m(1, 5, 10, 40), _m(2, None, 50, 90), _m(3, 8, 100, 130, ret=0.1), _m(4, 8, 140, 170, ret=0.9)]
        for m in moms:
            m.pop("rank", None)
        _run(self.c, "20261201-000001_swarm", "ep1", moms)
        moments_md.regerar(self.c)
        self.assertEqual([_cels(l)[1] for l in self.linhas()], ["m004", "m003", "m001", "m002"])

    def test_md_respeita_rank_quando_nota_inverte(self):
        # ordem da nota manda: rank 1 dentro da banda (nota menor) antes do rank 2 `duracao_fora` (nota maior)
        dentro = _m(1, 5, 10, 40)
        fora = _m(2, 9, 50, 58, riscos=["duracao_fora"])
        _run(self.c, "20261201-000001_swarm", "ep1", [fora, dentro])  # entrada invertida: quem ordena é o rank
        moments_md.regerar(self.c)
        self.assertEqual([_cels(l)[1] for l in self.linhas()], ["m001", "m002"])
        self.assertNotIn("calor do YouTube", self.md())
        self.assertIn("duracao_fora", self.md().splitlines()[2])  # cabeçalho descreve a ordem real (gate/banda → nota → desempates)

    def test_md_colunas_sem_vazio(self):
        _run(self.c, "20261201-000001_swarm", "ep1", [_m(1, None, 10, 40, title="", motivo=""), _m(2, 7, 50, 90, motivo="a | b", riscos=["x", "y"])])
        moments_md.regerar(self.c)
        for l in self.linhas():
            cels = _cels(l)
            self.assertEqual(len(cels), 18, l)  # +lore_dep (RF3) e +contexto_ficha (item 1) no fim das colunas de promessa
            self.assertTrue(all(cels), l)
        header = [l for l in self.md().splitlines() if l.startswith("| # |")][0]
        cols = _cels(header)
        self.assertEqual(cols[:11], list(moments_md.BASE_COLUNAS))
        self.assertEqual(cols[11:], list(moments_md.PROMESSA_COLUNAS))
        # valores base preservados nas mesmas posi??es
        rows = [_cels(l) for l in self.linhas()]
        by_id = {r[cols.index("id")]: r for r in rows}
        self.assertEqual(by_id["m001"][cols.index("nota")], "—")
        self.assertEqual(by_id["m001"][cols.index("origem")], "ficha")
        self.assertEqual(by_id["m002"][cols.index("nota")], "7")
        self.assertEqual(by_id["m002"][cols.index("motivo")], "a / b")
        self.assertEqual(by_id["m002"][cols.index("origem")], "ficha")

    def test_md_run_legado_sem_trilha_omite_linha_rf9(self):
        _run(self.c, "20261201-000001_swarm", "ep1", [_m(1, 5, 10, 40)])
        moments_md.regerar(self.c)
        self.assertNotIn("Trilhas (RF9", self.md())

    def test_md_trilha_e_split_resgate_rf9(self):
        # RF9: trilha/split_resgate sobrevivem ao rebuild (flags do moments/1); run legado sem eles vira `—`.
        m1 = _m(1, 5, 10, 40)
        m1["flags"]["trilha"] = "shorts"
        m1["flags"]["split_resgate"] = "beat 1/2 do bloco contíguo de 95.0s"
        m2 = _m(2, 6, 50, 140)
        m2["flags"]["trilha"] = "arco"
        _run(self.c, "20261201-000001_swarm", "ep1", [m1, m2])
        moments_md.regerar(self.c)
        texto = self.md()
        self.assertIn("shorts", texto)
        self.assertIn("arco", texto)
        self.assertIn("beat 1/2", texto)

    def test_contexto_ficha_coluna_no_fim_trunca_e_ausente_eh_travessao(self):
        # Item 1: `context_missing` da ficha em coluna NOVA no fim (eixo separado de `contexto`/`context_ok`)
        longo = "Viewer needs to know " + "detalhe " * 40
        m1 = _m(1, 5, 10, 40)
        m1["context_missing"] = longo
        m2 = _m(2, 6, 50, 90)                                     # ausente: nunca inventar
        m3 = _m(3, 7, 100, 130)
        m3["flags"]["context_missing"] = "só via flags"           # leitura tolerante às duas casas
        _run(self.c, "20261201-000001_swarm", "ep1", [m1, m2, m3])
        moments_md.regerar(self.c)
        header = [l for l in self.md().splitlines() if l.startswith("| # |")][0]
        cols = _cels(header)
        self.assertEqual(cols[-1], "contexto_ficha")
        self.assertEqual(cols[-2], "lore_dep")                    # append no FIM: posições antigas intactas
        rows = {_cels(l)[1]: _cels(l) for l in self.linhas()}
        cel1 = rows["m001"][cols.index("contexto_ficha")]
        self.assertTrue(cel1.startswith("Viewer needs to know"))
        self.assertLessEqual(len(cel1), 120)
        self.assertEqual(rows["m002"][cols.index("contexto_ficha")], "—")
        self.assertEqual(rows["m003"][cols.index("contexto_ficha")], "só via flags")

    def test_nota_eixos_propagam_para_flags_e_legado_nao_ganha_chave(self):
        # RF10a/I8 vigia: conjunto completo de eixos viaja item da nota -> flags do moments/1;
        # payload legado (só nota_viral) NÃO ganha a chave (ausente ≠ inventar eixo).
        from tests.test_swarm_nota import EixosRF10Tests

        fx = replay.load()
        idx = UnitIndex.from_doc(fx["units"])
        params = replay._params(runner.load_graph(), "moments", self.c)
        inputs = {"episode_map": fx["episode_map"], "pool": _pool_doc(),
                  "nota": _rodar_nota(_pool_doc(), TransporteEixos({"hook": 9, "emocao": 6, "payoff": 3}, entrega=True))}
        ctx = Ctx(self.c, idx, "replay", replay.EPISODE, None,
                  replay._catalog({"llm": {("x", MODELO): 1}}), router.load_routing(), params, inputs=inputs)
        out = moments_md.run(ctx)
        doc = out["_files"]["moments.json"]          # runner grava o moments/1 num arquivo irmão
        flags = [m["flags"] for m in doc["moments"]]
        self.assertTrue(flags)
        self.assertTrue(all(f.get("nota_eixos") == {"hook": 9.0, "emocao": 6.0, "payoff": 3.0, "entrega_a_resolucao": True} for f in flags))
        # legado: sem eixos no item da nota -> flags sem a chave
        inputs2 = {"episode_map": fx["episode_map"], "pool": _pool_doc(),
                   "nota": _rodar_nota(_pool_doc(), TransporteNota())}
        ctx2 = Ctx(self.c, idx, "replay", replay.EPISODE, None,
                   replay._catalog({"llm": {("x", MODELO): 1}}), router.load_routing(), params, inputs=inputs2)
        out2 = moments_md.run(ctx2)
        doc2 = out2["_files"]["moments.json"]
        self.assertTrue(all("nota_eixos" not in m["flags"] for m in doc2["moments"]))

    def test_loop_score_so_na_celula_do_moments_md(self):
        # Item 2: sufixo `· score X` SÓ na célula do moments.md (nunca em `loop.resumo()`, que vaza p/ o prompt)
        base = {"tipo": "pergunta", "abre_s": 2.0, "fecha_s": 31.0, "fecha_tipo": "marcador",
                "fecha_dentro": True, "spoiler": False, "aninhado": False, "final_aberto": False}
        m1 = _m(1, 5, 10, 40)
        m1["flags"]["medidas"] = {"loop": {**base, "score": 1.0}}
        m2 = _m(2, 6, 50, 90)
        m2["flags"]["medidas"] = {"loop": {**base, "fecha_tipo": "payoff", "score": 0.5}}
        m3 = _m(3, 7, 100, 130)
        m3["flags"]["medidas"] = {"loop": dict(base)}             # run legado sem score: omite o sufixo
        _run(self.c, "20261201-000001_swarm", "ep1", [m1, m2, m3])
        moments_md.regerar(self.c)
        header = [l for l in self.md().splitlines() if l.startswith("| # |")][0]
        cols = _cels(header)
        rows = {_cels(l)[1]: _cels(l) for l in self.linhas()}
        self.assertEqual(rows["m001"][cols.index("loop")], "2s→31s pergunta · score 1")
        self.assertIn("score 0.5", rows["m002"][cols.index("loop")])
        self.assertNotIn("score", rows["m003"][cols.index("loop")])

    def test_multi_episodio_intercala_por_rank_eh_decisao(self):
        # Item 3b: `_ordem` é rank-major global: rank 1 de cada episódio antes do rank 2 de qualquer um
        # (decisão explícita — topo de cada episódio primeiro p/ escolha), mesmo com nota maior no rank 2.
        a1, a2 = _m(1, 5, 10, 40), _m(2, 10, 50, 90)
        b1, b2 = _m(1, 9, 20, 60), _m(2, 1, 70, 110)
        a1["id"], a2["id"], b1["id"], b2["id"] = "a001", "a002", "b001", "b002"
        _run(self.c, "20261201-000001_swarm", "ep1", [a1, a2])
        _run(self.c, "20261201-000002_swarm", "ep2", [b1, b2])
        moments_md.regerar(self.c)
        self.assertEqual([_cels(l)[1] for l in self.linhas()], ["b001", "a001", "a002", "b002"])

    def test_md_mmss_bate_com_segundos(self):
        moms = [_m(1, 5, 356.4, 397.2), _m(2, 4, 3725.0, 3790.0)]
        _run(self.c, "20261201-000001_swarm", "ep1", moms)
        moments_md.regerar(self.c)
        for l, m in zip(self.linhas(), moms):
            cels = _cels(l)
            for txt, seg in ((cels[4], m["start"]), (cels[5], m["end"])):
                p = [int(x) for x in txt.split(":")]
                total = p[0] * 60 + p[1] if len(p) == 2 else p[0] * 3600 + p[1] * 60 + p[2]
                self.assertLessEqual(abs(total - seg), 0.5)
        self.assertIn("1:02:05", self.md())

    def test_md_nao_sobrescreve_arquivo_do_usuario(self):
        p = moments_md.caminho(self.c)
        p.write_text("# minhas notas\n", encoding="utf-8")
        antes = hashlib.sha1(p.read_bytes()).hexdigest()
        _run(self.c, "20261201-000001_swarm", "ep1", [_m(1, 5, 10, 40)])
        with self.assertRaises(SystemExit) as cm:
            moments_md.regerar(self.c)
        self.assertIn("ERRO", str(cm.exception.code))
        self.assertEqual(hashlib.sha1(p.read_bytes()).hexdigest(), antes)

    def test_md_sobrescreve_o_proprio(self):
        _run(self.c, "20261201-000001_swarm", "ep1", [_m(1, 5, 10, 40)])
        moments_md.regerar(self.c)
        _run(self.c, "20261201-000002_swarm", "ep1", [_m(1, 5, 10, 40), _m(2, 6, 50, 80)])
        moments_md.regerar(self.c)
        self.assertEqual(len(self.linhas()), 2)

    def test_md_junta_episodios(self):
        _run(self.c, "20261201-000001_swarm", "ep1", [_m(1, 5, 10, 40)])
        _run(self.c, "20261201-000002_swarm", "ep1", [_m(1, 6, 10, 40), _m(2, 2, 50, 90)])        # run mais novo do ep1 vence
        _run(self.c, "20261201-000003_swarm", "ep2", [_m(1, 9, 20, 60)], lacunas=[{"ch_id": "c07", "capitulo": "X", "faixa": [940, 997], "motivo": "timeout"}])
        moments_md.regerar(self.c)
        L = self.linhas()
        self.assertEqual(len(L), 3)
        self.assertEqual(_cels(L[0])[3], "ep2")
        self.assertIn("ep1 (run 20261201-000002_swarm), ep2 (run 20261201-000003_swarm)", self.md())
        self.assertIn("## Lacunas", self.md())
        self.assertIn("15:40-16:37", self.md())

    def test_episode_all_falha_parcial(self):
        _run(self.c, "20261201-000003_swarm", "ep2", [_m(1, 9, 20, 60)])
        a = argparse.Namespace(run=None, episode="all")

        def fake(b):
            if b.episode == "ep1":
                raise SystemExit("transcrição ausente")
        with mock.patch.object(cli.sources, "ids", return_value=("ep1", "ep2")), mock.patch.object(cli, "cmd_run", side_effect=fake):
            with self.assertRaises(SystemExit) as cm:
                cli.cmd_run_all(a, self.c)
        self.assertEqual(cm.exception.code, cli.EXIT_ERROR)
        self.assertIn("ERRO episódio ep1: transcrição ausente", self.md())
        self.assertEqual(len(self.linhas()), 1)

    def test_duas_lives_sem_episode_para(self):
        a = argparse.Namespace(campaign="x", episode="episodio", session_limit=1)
        with mock.patch.object(cli.sources, "ids", return_value=("ep1", "ep2")), mock.patch.object(Campaign, "find", return_value=self.c), \
                mock.patch.object(Campaign, "episode_id", return_value="episodio"):
            with self.assertRaises(SystemExit) as cm:
                cli.cmd_run(a)
        self.assertEqual(cm.exception.code, cli.EXIT_VALIDATION)

    def test_caminho_vem_do_settings(self):
        self.assertEqual(moments_md.caminho(self.c), self.c.documentos / "moments.md")
        base = settings.load()
        novo = dataclasses.replace(base, naming=dataclasses.replace(base.naming, documentos={**base.naming.documentos, "moments": "outro.md"}))
        with mock.patch.object(settings, "load", return_value=novo):
            self.assertEqual(moments_md.caminho(self.c).name, "outro.md")
        self.assertEqual(settings.load().naming.documentos["moments"], "moments.md")
        self.assertIn('moments: "moments.md"', (settings.SETTINGS_ROOT / "naming.yaml").read_text(encoding="utf-8"))

    def test_atomico_falha_no_meio(self):
        _run(self.c, "20261201-000001_swarm", "ep1", [_m(1, 5, 10, 40)])
        moments_md.regerar(self.c)
        p = moments_md.caminho(self.c)
        antes = p.read_bytes()
        _run(self.c, "20261201-000002_swarm", "ep1", [_m(1, 5, 10, 40), _m(2, 6, 50, 80)])
        with mock.patch.object(moments_md.os, "replace", side_effect=OSError("disco")):
            with self.assertRaises(OSError):
                moments_md.regerar(self.c)
        self.assertEqual(p.read_bytes(), antes)
        self.assertEqual(list(p.parent.glob("*.tmp")), [])


class MdFixtureTests(MdBase):
    def test_pipeline_replay_listados_e_tempos(self):
        pool = _pool_doc()
        fx = replay.load()
        idx = UnitIndex.from_doc(fx["units"])
        nota = _rodar_nota(pool, TransporteNota())
        run_dir = self.c.runs / "20261201-000001_swarm"
        run_dir.mkdir(parents=True)
        write_json(run_dir / "run.json", {"run": run_dir.name, "episode": replay.EPISODE})
        c = replay._campaign(self.root, fx)
        params = replay._params(runner.load_graph(), "moments", c)
        ctx = Ctx(c, idx, "replay", replay.EPISODE, TransporteNota(), replay._catalog({"llm": {("x", MODELO): 1}}), router.load_routing(), params,
                  inputs={"pool": pool, "nota": nota}, run_dir=run_dir)
        out = moments_md.run(ctx)
        doc = out["_files"]["moments.json"]
        self.assertEqual(len(self.linhas()), nota["metrics"]["listados"])
        self.assertIn(f"Total: {nota['metrics']['listados']} momentos", self.md())
        for l, m in zip(self.linhas(), sorted(doc["moments"], key=moments_md._ordem)):
            cels = _cels(l)
            self.assertEqual(len(cels), len(moments_md.COLUNAS) + 1)   # + coluna `loop` (medidas computadas na nota, default do grafo)
            self.assertEqual(cels[1], m["id"])
            p = [int(x) for x in cels[4].split(":")]
            self.assertLessEqual(abs(p[-2] * 60 + p[-1] + (p[0] * 3600 if len(p) == 3 else 0) - m["start"]), 0.5)


if __name__ == "__main__":
    unittest.main()
