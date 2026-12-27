"""Integra??o swarm (pool/nota/moments_md): campos da promessa do viewer e gate lote/reserva."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.contracts import UnitIndex  # noqa: E402
from core.atomicio import write_json  # noqa: E402
from core.paths import Campaign  # noqa: E402
from factories.agents.models import router  # noqa: E402
from factories.agents.swarm import replay, runner  # noqa: E402
from factories.agents.swarm.agentes import moments_md, nota, pool  # noqa: E402
from factories.agents.swarm.agentes.common import Ctx  # noqa: E402
from tests.test_swarm_nota import TransporteNota, _pool_doc, _rodar_nota  # noqa: E402
from tests.test_swarm_pool import MODELO, _SemRede  # noqa: E402

UM_CAPITULO = {"_chapters": [{"title": "tudo", "start": 0.0, "end": 1484.0}]}


def _rodar_pool(params=None):
    fx = replay.load()
    with tempfile.TemporaryDirectory(prefix="vp-pool-") as td:
        c = replay._campaign(Path(td), fx)
        idx = UnitIndex.from_doc(fx["units"])
        graph = runner.load_graph()
        p = {**replay._params(graph, "pool", c), **(params or {})}
        client = _SemRede()
        catalog = replay._catalog({"llm": {("x", MODELO): 1}})
        ctx = Ctx(c, idx, "replay", replay.EPISODE, client, catalog, router.load_routing(), p,
                  inputs={"episode_map": fx["episode_map"]})
        return pool.run(ctx), idx


def _idx():
    fx = replay.load()
    return UnitIndex.from_doc(fx["units"])


def _m(i, nota_val, ini, fim, ret=0.5, **kw):
    flags = {"nota": nota_val, "motivo": kw.get("motivo", "porque"), "riscos": kw.get("riscos", []),
             "origem": "ficha", "retencao": ret}
    if "viewer_promise" in kw:
        flags["viewer_promise"] = kw["viewer_promise"]
    m = {"id": f"m{i:03d}", "rank": i, "start": ini, "end": fim,
         "title": kw.get("title", f"t{i}"), "hook": kw.get("hook", "h"), "flags": flags}
    for k in ("viewer_effect", "promise_1s", "payoff_proof", "context_ok", "context_note"):
        if k in kw:
            m[k] = kw[k]
    return m


def _run(c, name, ep, moms, health=None):
    d = c.runs / name
    d.mkdir(parents=True, exist_ok=True)
    write_json(d / "moments.json", {"schema": "moments/1", "episode": ep, "moments": moms})
    write_json(d / "run.json", {"run": name, "episode": ep, "health": health})
    write_json(d / "nota.json", {"data": {"model": "nvidia/x", "metrics": {"removidos": 0}}, "phase": "nota"})
    return d


class PoolViewerPromiseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.idx = _rodar_pool(UM_CAPITULO)

    def test_pool_expoe_viewer_promise_com_shape(self):
        cands = self.doc["candidates"]
        self.assertGreater(len(cands), 0)
        for c in cands:
            vp = c.get("viewer_promise")
            self.assertIsInstance(vp, dict)
            for k in ("viewer_effect", "promise_1s", "payoff_proof", "context_ok", "context_note", "gate"):
                self.assertIn(k, vp)
            gate = vp["gate"]
            self.assertIn(gate["status"], ("pass", "reserva"))
            self.assertIs(gate["pass"], gate["status"] == "pass")
            self.assertIsInstance(gate["reason_codes"], list)
            self.assertIsInstance(gate["reasons"], list)

    def test_pool_sem_contrato_llm_preenche_por_fallback_e_nao_remove(self):
        # momentos sem contrato LLM (legado) recebem fallback deterministico: nao somem
        # e nao ficam mais presos em contrato_invalido.
        self.assertEqual(self.doc["metrics"]["removidos"], 0)
        for c in self.doc["candidates"]:
            vp = c["viewer_promise"]
            self.assertIn(vp["gate"]["status"], ("pass", "reserva"))
            self.assertNotIn("contrato_invalido", vp["gate"]["reason_codes"])
            self.assertIn(vp.get("viewer_effect"), ("curiosidade", "tensao", "surpresa", "admiracao", "indignacao", "empatia", "alivio"))
            self.assertTrue(str(vp.get("promise_1s") or "").strip())
            self.assertTrue(str(vp.get("payoff_proof") or "").strip())
            self.assertIn(vp.get("context_ok"), (True, False))

    def test_pool_hook_vago_fica_em_reserva(self):
        # gancho de host/sauda??o ? flagrado pela heur?stica determin?stica
        idx = self.idx
        m = {"hook": "Welcome back to the show guys", "start": 10.0, "end": 40.0,
             "u_start": idx.units[0].uid, "u_end": idx.units[10].uid, "overlay": [],
             "viewer_effect": "curiosidade", "promise_1s": "Welcome back to the show guys",
             "payoff_proof": "payout", "context_ok": True}
        vp = pool.viewer_promise(idx, m)
        self.assertEqual(vp["gate"]["status"], "reserva")
        self.assertIn("promessa_abertura_host", vp["gate"]["reason_codes"])

    def test_pool_hook_concreto_com_contrato_passa(self):
        idx = self.idx
        m = {"hook": "Mike Tyson reveals the $10,000 bet he lost", "start": 10.0, "end": 40.0,
             "u_start": idx.units[0].uid, "u_end": idx.units[min(10, len(idx.units)-1)].uid,
             "overlay": ["MIKE TYSON"],
             "viewer_effect": "curiosidade",
             "promise_1s": "Mike Tyson reveals the $10,000 bet he lost",
             "payoff_proof": "Tyson admits the bet at 00:45",
             "context_ok": True}
        vp = pool.viewer_promise(idx, m)
        self.assertEqual(vp["gate"]["status"], "pass")
        self.assertEqual(vp["gate"]["reason_codes"], [])
        self.assertTrue(vp["gate"]["pass"])

    def test_pool_gate_emite_warnings_via_decide(self):
        # Avisos do gate (avisos F2) sao emitidos via core.findings.decide():
        # o AVISO contexto_faltando_sem_nota nao se perde na borda do pool.
        idx = self.idx
        m = {"hook": "I had too much pride to go out there and work.", "start": 10.0, "end": 40.0,
             "u_start": idx.units[0].uid, "u_end": idx.units[min(10, len(idx.units)-1)].uid,
             "overlay": [],
             "viewer_effect": "admiracao",
             "promise_1s": "Tyson tinha tanto orgulho que parou de roubar depois de comecar a boxear",
             "payoff_proof": "Tyson admits he stopped robbing after boxing",
             "context_ok": False}
        vp = pool.viewer_promise(idx, m)
        self.assertEqual(vp["gate"]["status"], "reserva")
        warnings = vp["gate"]["warnings"]
        self.assertTrue(any(
            w["codigo"] == "contexto_faltando_sem_nota" and w["nivel"] == "AVISO" and "msg" in w
            for w in warnings))


class NotaViewerPromiseTests(unittest.TestCase):
    def test_nota_preserva_viewer_promise(self):
        pool_doc = _pool_doc()
        # injeta viewer_promise em um candidato para garantir passagem
        pool_doc["candidates"][0]["viewer_promise"] = {
            "viewer_effect": "curiosidade", "promise_1s": "x", "payoff_proof": "y",
            "context_ok": True, "context_note": "",
            "gate": {"pass": True, "status": "pass", "reason_codes": [], "reasons": []},
        }
        doc = _rodar_nota(pool_doc, TransporteNota())
        got = next(c for c in doc["candidates"] if c["id"] == pool_doc["candidates"][0]["id"])
        self.assertEqual(got["viewer_promise"]["gate"]["status"], "pass")

    def test_ordenar_lote_antes_de_reserva(self):
        def mk(i, n, st):
            return {"id": i, "nota": n, "retention": {"score": 0.5}, "heat": 0.0,
                    "viewer_promise": {"gate": {"status": st}}}
        xs = [mk("a", 9.0, "reserva"), mk("b", 5.0, "pass"), mk("c", 8.0, "pass"), mk("d", 10.0, "reserva")]
        self.assertEqual([c["id"] for c in nota.ordenar(xs)], ["c", "b", "d", "a"])

    def test_ordenar_sem_gate_mantem_ordem_por_nota(self):
        # compat: sem viewer_promise, ordena??o por nota como antes
        xs = [{"id": "a", "nota": 7.0, "retention": {"score": 0.5}, "heat": 0.1},
              {"id": "b", "nota": None, "retention": {"score": 0.9}, "heat": 0.9},
              {"id": "c", "nota": 9.0, "retention": {"score": 0.2}, "heat": 0.0}]
        self.assertEqual([c["id"] for c in nota.ordenar(xs)], ["c", "a", "b"])


class MomentsMdViewerPromiseTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(prefix="mdvp-")
        self.addCleanup(self._td.cleanup)
        self.root = Path(self._td.name)
        # carrega settings/naming para criar estrutura
        (self.root / "documentos").mkdir(parents=True)
        self.c = Campaign(root=self.root)

    def md(self):
        return moments_md.caminho(self.c).read_text(encoding="utf-8")

    def linhas(self):
        import re
        return [l for l in self.md().splitlines() if re.match(r"^\| \d+ \|", l)]

    def cels(self, linha):
        return [x.strip() for x in linha.strip().strip("|").split("|")]

    def test_md_separa_lote_e_reserva_e_expoe_campos(self):
        vp_pass = {"viewer_effect": "curiosidade", "promise_1s": "Mike Tyson reveals the bet",
                   "payoff_proof": "00:45 admits bet", "context_ok": True, "context_note": "",
                   "gate": {"pass": True, "status": "pass", "reason_codes": [], "reasons": []}}
        vp_res = {"viewer_effect": "curiosidade", "promise_1s": "This is something",
                  "payoff_proof": "", "context_ok": False, "context_note": "sem sujeito",
                  "gate": {"pass": False, "status": "reserva", "reason_codes": ["contrato_invalido"], "reasons": ["contrato_invalido"]}}
        _run(self.c, "20261201-000001_swarm", "ep1", [
            _m(1, 9.0, 10, 40, viewer_promise=vp_pass, hook="Mike Tyson reveals the bet"),
            _m(2, 8.0, 50, 90, viewer_promise=vp_res, hook="This is something"),
        ])
        moments_md.regerar(self.c)
        md = self.md()
        self.assertIn("## Lote (passou gate)", md)
        self.assertIn("## Reserva", md)
        self.assertIn("Gate promessa viewer: 1 lote (passou) | 1 reserva.", md)
        # lote vem antes de reserva no arquivo
        self.assertLess(md.index("## Lote (passou gate)"), md.index("## Reserva"))
        linhas = self.linhas()
        self.assertEqual(len(linhas), 2)
        # primeira linha (lote) ? m001
        self.assertEqual(self.cels(linhas[0])[1], "m001")
        self.assertEqual(self.cels(linhas[0])[11], "curiosidade")
        self.assertIn("lote", self.cels(linhas[0])[15])
        # segunda (reserva) ? m002
        self.assertEqual(self.cels(linhas[1])[1], "m002")
        self.assertIn("reserva", self.cels(linhas[1])[15])

    def test_md_sem_gate_mantem_tabela_unica_legado(self):
        moms = [_m(1, 5, 10, 40), _m(2, 8, 50, 90)]
        for m in moms:
            m.pop("rank", None)  # run legado sem rank: vale o fallback nota desc (o _m carimba rank=i como momento novo)
        _run(self.c, "20261201-000001_swarm", "ep1", moms)
        moments_md.regerar(self.c)
        md = self.md()
        self.assertNotIn("## Lote (passou gate)", md)
        self.assertNotIn("## Reserva (n?o passou gate)", md)
        # ainda tem uma ?nica tabela com 2 linhas
        self.assertEqual(len(self.linhas()), 2)
        # ordem por nota desc preservada
        self.assertEqual([self.cels(l)[1] for l in self.linhas()], ["m002", "m001"])

    def test_md_misto_gate_e_legado_sem_gate(self):
        vp_pass = {"viewer_effect": "curiosidade", "promise_1s": "Mike Tyson reveals the bet",
                   "payoff_proof": "00:45 admits bet", "context_ok": True, "context_note": "",
                   "gate": {"pass": True, "status": "pass", "reason_codes": [], "reasons": []}}
        # m001: avaliado (pass, nota menor) | m002: legado sem gate (nota maior) -> n?o promove legado
        _run(self.c, "20261201-000001_swarm", "ep1", [
            _m(1, 5.0, 10, 40, viewer_promise=vp_pass, hook="Mike Tyson reveals the bet"),
            _m(2, 9.0, 50, 90, hook="Legacy moment without gate"),
        ])
        moments_md.regerar(self.c)
        md = self.md()
        self.assertIn("## Lote (passou gate)", md)
        self.assertIn("## Reserva", md)
        self.assertIn("1 lote (passou) | 1 reserva.", md)
        self.assertIn("1 sem avalia??o; tratado como reserva.", md)
        linhas = self.linhas()
        self.assertEqual(len(linhas), 2)  # nada deletado
        ids = [self.cels(l)[1] for l in linhas]
        self.assertEqual(ids, ["m001", "m002"])  # lote primeiro; legado sem gate n?o ? promovido
        by_id = {self.cels(l)[1]: self.cels(l) for l in linhas}
        self.assertIn("lote", by_id["m001"][15])
        self.assertEqual(by_id["m002"][15], "—")  # sem gate avaliado

    def test_run_persiste_viewer_promise_nos_flags(self):
        # fluxo real: pool -> nota -> moments_md.run persiste viewer_promise no moments.json
        pool_doc = _pool_doc()
        fx = replay.load()
        idx = UnitIndex.from_doc(fx["units"])
        nota_doc = _rodar_nota(pool_doc, TransporteNota())
        run_dir = self.c.runs / "20261201-000001_swarm"
        run_dir.mkdir(parents=True)
        write_json(run_dir / "run.json", {"run": run_dir.name, "episode": replay.EPISODE})
        c = replay._campaign(self.root, fx)
        params = replay._params(runner.load_graph(), "moments", c)
        ctx = Ctx(c, idx, "replay", replay.EPISODE, TransporteNota(), replay._catalog({"llm": {("x", MODELO): 1}}),
                  router.load_routing(), params, inputs={"pool": pool_doc, "nota": nota_doc}, run_dir=run_dir)
        out = moments_md.run(ctx)
        doc = out["_files"]["moments.json"]
        self.assertGreater(len(doc["moments"]), 0)
        for m in doc["moments"]:
            vp = (m.get("flags") or {}).get("viewer_promise")
            self.assertIsInstance(vp, dict)
            self.assertIn("gate", vp)
            self.assertIn(vp["gate"]["status"], ("pass", "reserva"))
        # n?o apagou campos existentes
        for m in doc["moments"]:
            self.assertIn("id", m)
            self.assertIn("hook", m)
            self.assertIn("flags", m)
            self.assertIn("nota", m["flags"])


    def test_run_propaga_campos_viewer_promise_no_topo_do_momento(self):
        fx = replay.load()
        idx = UnitIndex.from_doc(fx["units"])
        c = replay._campaign(self.root, fx)
        pool_doc = _pool_doc()
        # injeta contrato preenchido no primeiro candidato (sem os campos no momento)
        cand = pool_doc["candidates"][0]
        cand["viewer_promise"] = {
            "viewer_effect": "curiosidade",
            "promise_1s": "Mike Tyson reveals the bet",
            "payoff_proof": "00:45 admits bet",
            "context_ok": True,
            "context_note": "ok",
            "gate": {"pass": True, "status": "pass", "reason_codes": [], "reasons": []},
        }
        # garante que o momento n?o tinha os campos (para testar propaga??o)
        for k in ("viewer_effect", "promise_1s", "payoff_proof", "context_ok", "context_note"):
            cand["moment"].pop(k, None)
        nota_doc = _rodar_nota(pool_doc, TransporteNota())
        run_dir = self.c.runs / "20261201-000002_swarm"
        run_dir.mkdir(parents=True)
        write_json(run_dir / "run.json", {"run": run_dir.name, "episode": replay.EPISODE})
        params = replay._params(runner.load_graph(), "moments", c)
        ctx = Ctx(c, idx, "replay", replay.EPISODE, TransporteNota(), replay._catalog({"llm": {("x", MODELO): 1}}),
                  router.load_routing(), params, inputs={"pool": pool_doc, "nota": nota_doc}, run_dir=run_dir)
        out = moments_md.run(ctx)
        doc = out["_files"]["moments.json"]
        alvo = next(m for m in doc["moments"] if m["id"] == cand["id"])
        vp = alvo["flags"]["viewer_promise"]
        self.assertEqual(vp["viewer_effect"], "curiosidade")
        self.assertEqual(vp["gate"]["status"], "pass")
        # propaga??o top-level (quando ausente no momento)
        self.assertEqual(alvo["viewer_effect"], "curiosidade")
        self.assertEqual(alvo["promise_1s"], "Mike Tyson reveals the bet")
        self.assertEqual(alvo["payoff_proof"], "00:45 admits bet")
        self.assertEqual(alvo["context_ok"], True)
        self.assertEqual(alvo["context_note"], "ok")


class PoolFallbackContractTests(unittest.TestCase):
    def test_pool_preenche_contrato_por_fallback(self):
        doc, _idx = _rodar_pool(UM_CAPITULO)
        self.assertGreater(len(doc["candidates"]), 0)
        for c in doc["candidates"]:
            vp = c["viewer_promise"]
            # fallback preencheu o contrato: nao deve mais sobrar contrato_invalido
            self.assertNotIn("contrato_invalido", vp["gate"]["reason_codes"])
            self.assertIn(vp["viewer_effect"], ("curiosidade", "tensao", "surpresa", "admiracao", "indignacao", "empatia", "alivio"))
            self.assertTrue(str(vp["promise_1s"] or "").strip())
            self.assertTrue(str(vp["payoff_proof"] or "").strip())
            self.assertIn(vp["context_ok"], (True, False))

    def test_pool_preserva_contrato_llm_quando_presente(self):
        idx = _idx()
        m = {"hook": "Mike Tyson reveals the $10,000 bet he lost", "start": 10.0, "end": 40.0,
             "u_start": idx.units[0].uid, "u_end": idx.units[min(10, len(idx.units)-1)].uid,
             "overlay": ["MIKE TYSON"], "category": "historia",
             "viewer_effect": "tensao",
             "promise_1s": "Tyson confessa aposta de 10 mil",
             "payoff_proof": "u010 admite a perda",
             "context_ok": {"ok": True, "note": "contexto completo"}}
        vp = pool.viewer_promise(idx, m)
        self.assertEqual(vp["viewer_effect"], "tensao")
        self.assertEqual(vp["promise_1s"], "Tyson confessa aposta de 10 mil")
        self.assertEqual(vp["payoff_proof"], "u010 admite a perda")
        self.assertIs(vp["context_ok"], True)

    def test_pool_fallback_contexto_faltando_por_risco(self):
        idx = _idx()
        m = {"hook": "Mike Tyson reveals the $10,000 bet he lost", "start": 10.0, "end": 40.0,
             "u_start": idx.units[0].uid, "u_end": idx.units[min(10, len(idx.units)-1)].uid,
             "overlay": ["MIKE TYSON"], "category": "historia"}
        vp = pool.viewer_promise(idx, m, code_risks=[{"code": "contexto_faltando", "detail": "sem contexto"}])
        self.assertEqual(vp["gate"]["status"], "reserva")
        self.assertIs(vp["context_ok"], False)
        self.assertNotIn("contrato_invalido", vp["gate"]["reason_codes"])


class NotaMergeContractTests(unittest.TestCase):
    def test_nota_mescla_contrato_llm_no_momento_e_recalcula_gate(self):
        pool_doc = _pool_doc()
        # candidato sem contrato no momento (fallback do pool ja preenche viewer_promise)
        alvo = pool_doc["candidates"][0]
        for k in ("viewer_effect", "promise_1s", "payoff_proof", "context_ok", "context_note"):
            alvo["moment"].pop(k, None)
        # hook concreto para o gate avaliar opening_text + promise_1s de forma deterministica
        alvo["moment"]["hook"] = "Mike Tyson reveals the $10,000 bet he lost"
        alvo["moment"]["overlay"] = ["MIKE TYSON"]
        alvo["code_risks"] = []

        class TransporteComContrato(TransporteNota):
            def complete_chain(self, models, **kw):
                self.n += 1
                import re
                ids = re.findall(r"^## (\S+)\s*$", kw["user"], re.M)   # RF7: cabeçalho cego "## {id}"
                self.batches.append(ids)
                revs = []
                for i in ids:
                    rev = {"id": i, "nota_viral": 8.0, "motivo": "ok", "riscos": []}
                    if i == alvo["id"]:
                        rev.update({
                            "viewer_effect": "tensao",
                            "promise_1s": "Mike Tyson reveals the $10,000 bet he lost",
                            "payoff_proof": "Tyson admits he lost the bet",
                            "context_ok": True,
                            "context_note": "",
                        })
                    revs.append(rev)
                from core.llm_client import LLMResult
                return LLMResult("{}", {"reviews": revs}, models[0], "fake"), []

        doc = _rodar_nota(pool_doc, TransporteComContrato())
        got = next(c for c in doc["candidates"] if c["id"] == alvo["id"])
        self.assertEqual(got["viewer_promise"]["viewer_effect"], "tensao")
        self.assertEqual(got["viewer_promise"]["promise_1s"], "Mike Tyson reveals the $10,000 bet he lost")
        self.assertEqual(got["viewer_promise"]["gate"]["status"], "pass")
        # momento tambem recebeu os campos (propaga para moments_md)
        self.assertEqual(got["moment"]["viewer_effect"], "tensao")

    def test_nota_sem_contrato_llm_mantem_fallback(self):
        pool_doc = _pool_doc()
        doc = _rodar_nota(pool_doc, TransporteNota())
        for c in doc["candidates"]:
            vp = c.get("viewer_promise")
            self.assertIsInstance(vp, dict)
            # sem contrato do LLM, fallback do pool permanece (sem quebrar)
            self.assertNotIn("contrato_invalido", vp["gate"]["reason_codes"])


class IngestContractParseTests(unittest.TestCase):
    def _janela(self, idx):
        from factories.moments import features
        for start in range(0, len(idx.units) - 10):
            ks = list(range(start, start + 10))
            if any(features.RE_SPONSOR.search(idx.units[k].text) for k in ks):
                continue
            return idx.units[start].uid, idx.units[start + 10].uid, idx.units[start].text[:60]
        self.fail("fixture sem janela limpa")

    def test_ingest_preserva_campos_de_contrato(self):
        from factories.moments import llm as mllm
        fx = replay.load()
        idx = UnitIndex.from_doc(fx["units"])
        us, ue, hook = self._janela(idx)
        raw = [{
            "u_start": us, "u_end": ue,
            "hook": hook, "reason": "r", "category": "historia",
            "viewer_effect": "tensao",
            "promise_1s": "Tyson reveals a secret bet",
            "payoff_proof": f"{ue} admite a aposta",
            "context_ok": True,
            "context_note": "",
        }]
        kept, stats = mllm.ingest(idx, raw, t_min=0.0, min_dur=0.0, max_dur=99999.0, top=5)
        self.assertTrue(kept, stats)
        m = kept[0]
        self.assertEqual(m["viewer_effect"], "tensao")
        self.assertEqual(m["promise_1s"], "Tyson reveals a secret bet")
        self.assertEqual(m["payoff_proof"], f"{ue} admite a aposta")
        self.assertEqual(m["context_ok"], {"ok": True, "note": ""})

    def test_ingest_sem_contrato_continua_funcionando(self):
        from factories.moments import llm as mllm
        fx = replay.load()
        idx = UnitIndex.from_doc(fx["units"])
        us, ue, hook = self._janela(idx)
        raw = [{"u_start": us, "u_end": ue, "hook": hook, "reason": "r", "category": "historia"}]
        kept, stats = mllm.ingest(idx, raw, t_min=0.0, min_dur=0.0, max_dur=99999.0, top=5)
        self.assertTrue(kept, stats)
        m = kept[0]
        # sem campos LLM: chaves de contrato nao aparecem (fallback fica a cargo do pool)
        self.assertNotIn("viewer_effect", m)


if __name__ == "__main__":
    unittest.main()
