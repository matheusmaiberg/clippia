"""Testes da F4 (swarm-simplificacao): só nota, sem veredito/árbitro/portão. Lote que falha não remove momento."""
from __future__ import annotations

import contextlib
import io
import re
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.contracts import UnitIndex  # noqa: E402
from core.llm_budget import BudgetExceeded  # noqa: E402
from core import prompt_store  # noqa: E402
from core.llm_client import LLMResult  # noqa: E402
from factories.agents.models import router  # noqa: E402
from factories.agents.swarm import replay, runner  # noqa: E402
from factories.agents.swarm.agentes import nota  # noqa: E402
from factories.agents.swarm.agentes.common import Ctx  # noqa: E402
from tests.test_swarm_pool import MODELO, _SemRede, _rodar  # noqa: E402

RE_ID = re.compile(r"^## (\S+)\s*$", re.M)   # RF7: cabeçalho cego é só "## {id}" (sem origem/categoria)
UM_CAPITULO = {"_chapters": [{"title": "tudo", "start": 0.0, "end": 1484.0}]}      # sem lacuna: o pool não chama modelo


class TransporteNota:
    only_free = True
    budget = None

    def __init__(self, falha_lotes=(), omitir=()):
        self.n, self.falha_lotes, self.omitir = 0, set(falha_lotes), set(omitir)
        self.batches: list[list[str]] = []

    def complete_chain(self, models, **kw):
        self.n += 1
        ids = RE_ID.findall(kw["user"])
        self.batches.append(ids)
        if len(self.batches) in self.falha_lotes:
            raise RuntimeError("modelo caiu")
        revs = [{"id": i, "nota_viral": float((sum(map(ord, i)) % 100) / 10), "motivo": "m", "riscos": [{"code": "contexto_faltando", "detail": "x"}]}
                for i in ids if i not in self.omitir]
        return LLMResult("{}", {"reviews": revs}, models[0], "fake"), []


class TransportePorIds(TransporteNota):
    """Falha por CONTEÚDO do lote (tupla de ids), não por ordem de chamada — determinístico sob concorrência.
    `falhar`: RuntimeError; `budget_em`: BudgetExceeded; `invalidar`: devolve nota_viral não numérica nesses ids;
    `responder_estranho`: lotes (tuplas de ids) respondidos só com ids inventados."""

    def __init__(self, falhar=(), budget_em=(), invalidar=(), responder_estranho=()):
        super().__init__()
        self.falhar = {tuple(x) for x in falhar}
        self.budget_em = {tuple(x) for x in budget_em}
        self.invalidar = set(invalidar)
        self.responder_estranho = {tuple(x) for x in responder_estranho}
        self._lock = threading.Lock()

    def complete_chain(self, models, **kw):
        ids = RE_ID.findall(kw["user"])
        with self._lock:
            self.n += 1
            self.batches.append(ids)
        if tuple(ids) in self.budget_em:
            raise BudgetExceeded("orçamento estourou")
        if tuple(ids) in self.falhar:
            raise RuntimeError("modelo caiu")
        if tuple(ids) in self.responder_estranho:
            revs = [{"id": f"estranho{k}", "nota_viral": 5.0, "motivo": "m", "riscos": []} for k in range(len(ids))]
            return LLMResult("{}", {"reviews": revs}, models[0], "fake"), []
        revs = [{"id": i, "nota_viral": ("oito" if i in self.invalidar else float((sum(map(ord, i)) % 100) / 10)),
                 "motivo": "m", "riscos": [{"code": "contexto_faltando", "detail": "x"}]} for i in ids]
        return LLMResult("{}", {"reviews": revs}, models[0], "fake"), []


def _pool_doc():
    doc, _, _ = _rodar(client=_SemRede(), params=UM_CAPITULO)
    return doc


def _rodar_nota(pool_doc, client):
    fx = replay.load()
    with tempfile.TemporaryDirectory(prefix="nota-test-") as td:
        c = replay._campaign(Path(td), fx)
        idx = UnitIndex.from_doc(fx["units"])
        params = replay._params(runner.load_graph(), "nota", c)
        ctx = Ctx(c, idx, "replay", replay.EPISODE, client, replay._catalog({"llm": {("x", MODELO): 1}}), router.load_routing(), params,
                  inputs={"episode_map": fx["episode_map"], "pool": pool_doc})
        return nota.run(ctx)


class NotaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pool = _pool_doc()

    def test_nota_sem_veredito(self):
        t = TransporteNota()
        doc = _rodar_nota(self.pool, t)
        self.assertEqual(doc["schema"], "nota/1")
        for c in doc["candidates"]:
            self.assertNotIn("verdict", c)
            self.assertNotIn("adjust_struct", c)
            self.assertIsNotNone(c["nota"])
            self.assertFalse(c["sem_nota_ia"])
        self.assertEqual(doc["metrics"]["removidos"], 0)
        self.assertEqual(len(doc["candidates"]), len(self.pool["candidates"]))

    def test_codigo_sem_arbitro_nem_portao(self):
        proibidos = re.compile(r"aggravate|verdict_do_arbitro|soft_gate|bloqueia_render")
        base = APP / "factories" / "agents" / "swarm"
        achados = []
        for p in base.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix in (".py", ".json", ".md"):
                if proibidos.search(p.read_text(encoding="utf-8", errors="replace")):
                    achados.append(str(p.relative_to(base)))
        self.assertEqual(achados, [])

    def _lotes(self):
        ids = [c["id"] for c in self.pool["candidates"]]
        return [tuple(ids[i:i + 10]) for i in range(0, len(ids), 10)]

    def test_nota_lote_falha_uma_vez_recupera_no_bisect(self):
        t = TransporteNota(falha_lotes=(2,))
        doc = _rodar_nota(self.pool, t)
        self.assertEqual(len(doc["candidates"]), len(self.pool["candidates"]))
        self.assertEqual(len(t.batches), 5)                # 3 lotes + 2 sub-lotes do que falhou
        self.assertTrue(all(c["nota"] is not None and not c["sem_nota_ia"] for c in doc["candidates"]))
        self.assertEqual(doc["status"], "ok")
        self.assertEqual(doc["lotes_falhos"], [])
        self.assertEqual(doc["metrics"]["janelas_falhas"], 0)

    def test_nota_bisect_recupera_lote_de_10(self):
        lote1 = self._lotes()[0]
        self.assertEqual(len(lote1), 10)
        t = TransportePorIds(falhar=(lote1,))
        doc = _rodar_nota(self.pool, t)
        self.assertEqual({tuple(b) for b in t.batches}, {*self._lotes(), lote1[:5], lote1[5:]})
        por_id = {c["id"]: c for c in doc["candidates"]}
        self.assertTrue(all(por_id[i]["nota"] is not None and not por_id[i]["sem_nota_ia"] for i in lote1))
        self.assertEqual(doc["status"], "ok")
        self.assertEqual(doc["lotes_falhos"], [])

    def test_nota_sub_lote_falha_de_novo_mantem_sem_nota(self):
        lote1 = self._lotes()[0]
        t = TransportePorIds(falhar=(lote1, lote1[:5]))
        doc = _rodar_nota(self.pool, t)
        self.assertEqual(len(doc["candidates"]), len(self.pool["candidates"]))   # ninguém é removido
        por_id = {c["id"]: c for c in doc["candidates"]}
        sem = [i for i in lote1[:5] if por_id[i]["nota"] is None]
        self.assertEqual(set(sem), set(lote1[:5]))                                # só o sub-lote que falhou de novo
        self.assertTrue(all(por_id[i]["sem_nota_ia"] for i in lote1[:5]))
        self.assertTrue(all(por_id[i]["nota"] is not None for i in lote1[5:]))
        self.assertEqual(doc["status"], "parcial")
        self.assertEqual(doc["metrics"]["sem_nota_ia"], 5)
        self.assertEqual(doc["metrics"]["janelas_falhas"], 1)
        self.assertEqual(len(doc["lotes_falhos"]), 1)
        self.assertEqual(doc["lotes_falhos"][0]["lote"], 1)
        self.assertEqual(doc["lotes_falhos"][0]["ids"], list(lote1[:5]))
        self.assertTrue(doc["lotes_falhos"][0]["motivo"].startswith("RuntimeError"))
        # nulos no fim dentro de cada bucket (gate x duracao_fora): ordenacao = gate, camada duracao_fora, nota/nulos
        buckets = {}
        for c in doc["candidates"]:
            k = (((c.get("viewer_promise") or {}).get("gate") or {}).get("status"), nota._duracao_fora(c))
            buckets.setdefault(k, []).append(c["nota"] is None)
        for k, vals in buckets.items():
            self.assertEqual(vals, sorted(vals), k)

    def test_nota_bissect_nao_engole_budget_exceeded(self):
        lote1 = self._lotes()[0]
        t = TransportePorIds(budget_em=(lote1,))                       # estoura já na 1ª passada: nenhum sub-lote é perguntado
        with self.assertRaises(BudgetExceeded):
            _rodar_nota(self.pool, t)
        self.assertEqual({tuple(b) for b in t.batches}, set(self._lotes()))
        t2 = TransportePorIds(falhar=(lote1,), budget_em=(lote1[:5],))  # estoura no sub-lote: sobe do mesmo jeito
        with self.assertRaises(BudgetExceeded):
            _rodar_nota(self.pool, t2)
        self.assertEqual({tuple(b) for b in t2.batches}, {*self._lotes(), lote1[:5], lote1[5:]})

    def test_nota_caminho_feliz_mesmas_chamadas(self):
        t = TransportePorIds()
        doc = _rodar_nota(self.pool, t)
        self.assertEqual({tuple(b) for b in t.batches}, set(self._lotes()))
        self.assertEqual(len(t.batches), len(self._lotes()))
        self.assertTrue(all(c["nota"] is not None and not c["sem_nota_ia"] for c in doc["candidates"]))
        self.assertEqual(doc["status"], "ok")

    # validação frouxa: >= 1 review válido aceita o lote; inválido descartado vira sem_nota_ia (não derruba o lote)
    def test_validacao_frouxa_item_a_item(self):
        bom = {"id": "a", "nota_viral": 7}
        ruins = [{"id": "b", "nota_viral": "oito"}, "lixo", {"id": "c", "nota_viral": True}, {"id": "d", "nota_viral": 99}]
        self.assertIsNone(nota._validate_reviews({"reviews": [bom, *ruins]}))
        self.assertIsNotNone(nota._validate_reviews({"reviews": ruins}))
        self.assertIsNotNone(nota._validate_reviews({"reviews": []}))
        self.assertIsNotNone(nota._validate_reviews({}))
        self.assertIsNotNone(nota._validate_reviews("não é dict"))
        self.assertTrue(nota._review_valido({"nota_viral": 0}))
        self.assertTrue(nota._review_valido({"nota_viral": 10}))
        self.assertFalse(nota._review_valido({"nota_viral": -0.1}))
        self.assertFalse(nota._review_valido({"nota_viral": float("nan")}))

    def test_nota_item_invalido_vira_sem_nota_sem_derrubar_lote(self):
        alvo = self.pool["candidates"][0]["id"]
        t = TransportePorIds(invalidar=(alvo,))
        doc = _rodar_nota(self.pool, t)
        por_id = {c["id"]: c for c in doc["candidates"]}
        self.assertIsNone(por_id[alvo]["nota"])
        self.assertTrue(por_id[alvo]["sem_nota_ia"])
        self.assertEqual(doc["metrics"]["sem_nota_ia"], 1)
        self.assertEqual(len(t.batches), len(self._lotes()))           # sem bisect: não houve exceção
        self.assertEqual(doc["lotes_falhos"], [])

    # lote todo com ids estranhos: pós-filtro vazio é falha da chamada — bisecta (nunca ok silencioso com 0 notas)
    def test_nota_ids_estranhos_disparam_bisect_e_recuperam(self):
        lote1 = self._lotes()[0]
        t = TransportePorIds(responder_estranho=(lote1,))
        doc = _rodar_nota(self.pool, t)
        self.assertEqual({tuple(b) for b in t.batches}, {*self._lotes(), lote1[:5], lote1[5:]})   # bisect acionado
        por_id = {c["id"]: c for c in doc["candidates"]}
        self.assertTrue(all(por_id[i]["nota"] is not None and not por_id[i]["sem_nota_ia"] for i in lote1))
        self.assertEqual(doc["status"], "ok")

    def test_nota_ids_estranhos_persistentes_viram_sem_nota_com_registro(self):
        lote1 = self._lotes()[0]
        t = TransportePorIds(responder_estranho=(lote1, lote1[:5], lote1[5:]))
        doc = _rodar_nota(self.pool, t)
        self.assertEqual(len(doc["candidates"]), len(self.pool["candidates"]))
        por_id = {c["id"]: c for c in doc["candidates"]}
        self.assertTrue(all(por_id[i]["nota"] is None and por_id[i]["sem_nota_ia"] for i in lote1))
        self.assertEqual(doc["status"], "parcial")                      # nunca ok silencioso com 0 notas do lote
        self.assertEqual(doc["metrics"]["sem_nota_ia"], 10)
        self.assertEqual(doc["metrics"]["janelas_falhas"], 2)
        self.assertEqual([f["ids"] for f in doc["lotes_falhos"]], [list(lote1[:5]), list(lote1[5:])])
        self.assertTrue(all(f["lote"] == 1 and f["motivo"].startswith("ValueError") for f in doc["lotes_falhos"]))

    def test_versao_da_fase_bumpada(self):
        self.assertEqual(nota.VERSION, "6")                             # RF10a: eixos agregados no código; entra no fingerprint (run reusado não repete nota_viral do modelo)

    def test_nota_omitida_pelo_modelo_vira_sem_nota(self):
        alvo = self.pool["candidates"][0]["id"]
        doc = _rodar_nota(self.pool, TransporteNota(omitir=(alvo,)))
        c = next(x for x in doc["candidates"] if x["id"] == alvo)
        self.assertIsNone(c["nota"])
        self.assertTrue(c["sem_nota_ia"])

    def test_nota_ordem_e_desempate(self):
        def mk(i, n, r, h):
            return {"id": i, "nota": n, "retention": {"score": r}, "heat": h}
        xs = [mk("a", 7.0, 0.5, 0.1), mk("b", None, 0.9, 0.9), mk("c", 9.0, 0.2, 0.0), mk("d", 7.0, 0.8, 0.0), mk("e", 7.0, 0.8, 0.5), mk("f", None, 0.1, 0.0)]
        self.assertEqual([c["id"] for c in nota.ordenar(xs)], ["c", "e", "d", "a", "b", "f"])
        self.assertEqual([c["id"] for c in nota.ordenar(xs, ["heat"])], ["c", "e", "a", "d", "b", "f"])

    def test_nota_chamadas_25_momentos(self):                           # G4.6: 25 momentos = 3 chamadas
        cands = list(self.pool["candidates"])
        k = 0
        while len(cands) < 25:
            c = dict(cands[k])
            c["id"] = f"x{k:03d}"
            cands.append(c)
            k += 1
        t = TransporteNota()
        doc = _rodar_nota({**self.pool, "candidates": cands[:25]}, t)
        self.assertEqual(t.n, 3)
        self.assertEqual(len(doc["candidates"]), 25)

    def test_riscos_de_codigo_entram_sempre(self):
        doc = _rodar_nota(self.pool, TransporteNota())
        por_id = {c["id"]: c for c in self.pool["candidates"]}
        for c in doc["candidates"]:
            codigo = [r for r in c["risks"] if r.get("source") == "codigo"]
            self.assertEqual(len(codigo), len(por_id[c["id"]]["code_risks"]))

    def test_plano_de_requisicoes_para_antes_da_rede(self):
        class Orc:
            def restantes(self):
                return 1
        t = TransporteNota()
        t.budget = Orc()
        with self.assertRaises(SystemExit):
            _rodar_nota(self.pool, t)
        self.assertEqual(t.n, 0)


class TransporteComLore(TransporteNota):
    """Devolve `lore_dep` fixo (0/1/2) ou ausente, para provar preservação no item da nota."""

    def __init__(self, lore_dep="AUSENTE"):
        super().__init__()
        self.lore_dep = lore_dep

    def complete_chain(self, models, **kw):
        ids = RE_ID.findall(kw["user"])
        revs = []
        for i in ids:
            r = {"id": i, "nota_viral": 9.0, "motivo": "m", "riscos": []}
            if self.lore_dep != "AUSENTE":
                r["lore_dep"] = self.lore_dep
            revs.append(r)
        return LLMResult("{}", {"reviews": revs}, models[0], "fake"), []


class AncoraETLoreTests(unittest.TestCase):
    """RF2-f1 (âncora 0–2) + RF3 fase 1 (`lore_dep` separado de `context_ok`, sem gate)."""

    def test_ancora_0_2_nao_pune_meio_de_frase(self):
        txt = prompt_store.load("nota").text
        self.assertNotIn("começa no meio da frase", txt)          # âncora antiga sai (2 ocorrências)
        self.assertIn("nunca entrega", txt)                       # truncado sem entrega = 0–2
        self.assertIn("não se entende sozinho", txt)
        self.assertIn("9–10", txt)                                # meio de frase com entrega segue elegível

    def test_prompt_declara_lore_dep_separado_de_context_ok(self):
        txt = prompt_store.load("nota").text
        self.assertIn("lore_dep", txt)
        self.assertIn("0=circula sem conhecer ninguém", txt)     # definição do eixo (universalidade)
        self.assertIn("só importa para quem já conhece", txt)    # 2 = depende de lore prévio
        self.assertIn("context_ok", txt)                          # compreensão continua campo separado

    def test_normaliza_lore_dep_tolerante(self):
        self.assertEqual(nota._lore_dep(0), 0)
        self.assertEqual(nota._lore_dep(1), 1)
        self.assertEqual(nota._lore_dep(2), 2)
        self.assertEqual(nota._lore_dep(2.0), 2)
        self.assertEqual(nota._lore_dep("2"), 2)
        self.assertIsNone(nota._lore_dep(3))
        self.assertIsNone(nota._lore_dep(-1))
        self.assertIsNone(nota._lore_dep(True))                   # bool não é nota
        self.assertIsNone(nota._lore_dep(None))
        self.assertIsNone(nota._lore_dep("alto"))

    @classmethod
    def setUpClass(cls):
        cls.pool = _pool_doc()

    def test_lore_dep_preservado_e_sem_reserva(self):
        pool = {"candidates": [dict(self.pool["candidates"][0])]}
        doc = _rodar_nota(pool, TransporteComLore(2))
        self.assertEqual(len(doc["candidates"]), 1)               # nunca reservado/removido por lore_dep
        c = doc["candidates"][0]
        self.assertEqual(c["lore_dep"], 2)
        self.assertEqual(c["nota"], 9.0)
        self.assertEqual(c["moment"]["lore_dep"], 2)
        self.assertIn("lore_dep", prompt_store.load("nota").text)

    def test_lore_dep_ausente_eh_nao_avaliado_nunca_zero(self):
        pool = {"candidates": [dict(self.pool["candidates"][0])]}
        doc = _rodar_nota(pool, TransporteComLore())
        c = doc["candidates"][0]
        self.assertNotIn("lore_dep", c)                           # ausente = não avaliado (nunca presume 0)
        self.assertNotIn("lore_dep", c["moment"])

    def test_lore_dep_invalido_vira_ausente(self):
        pool = {"candidates": [dict(self.pool["candidates"][0])]}
        doc = _rodar_nota(pool, TransporteComLore(7))
        c = doc["candidates"][0]
        self.assertNotIn("lore_dep", c)
        self.assertIsNotNone(c["nota"])                           # lote não queima por campo extra inválido


class CandidateTextNovoTests(unittest.TestCase):
    """RF3/RF5a/RF8: `context_missing` da ficha, detail de retenção (WPM/maior pausa) e `title` entram no
    texto do candidato SÓ quando existem — sem dado, o texto sai idêntico ao de antes (fallback honesto)."""

    @classmethod
    def setUpClass(cls):
        cls.fx = replay.load()
        cls.idx = UnitIndex.from_doc(cls.fx["units"])

    def _ctx_c(self, **moment_extra):
        import copy
        pool = _pool_doc()
        c = copy.deepcopy(pool["candidates"][0])
        c["moment"].update(moment_extra)
        ctx = Ctx(None, self.idx, "replay", replay.EPISODE, None, {}, router.load_routing(), {})
        return ctx, c

    def test_context_missing_presente_entra_e_ausente_nao(self):
        ctx, c = self._ctx_c(context_missing="Viewer needs to know GGG is Gennady Golovkin.")
        self.assertIn("contexto que falta", nota.candidate_text(ctx, c))
        self.assertIn("Viewer needs to know GGG is Gennady Golovkin.", nota.candidate_text(ctx, c))
        ctx2, c2 = self._ctx_c()
        c2["moment"].pop("context_missing", None)
        self.assertNotIn("contexto que falta", nota.candidate_text(ctx2, c2))

    def test_context_missing_da_ficha_chega_ao_candidato_via_pool(self):
        """Blocker B2: RF3 precisa atravessar pool real, não só um momento injetado à mão."""
        from factories.agents.swarm.agentes import pool

        textos = [c["moment"].get("context_missing") for c in _pool_doc()["candidates"] if c["moment"].get("context_missing")]
        story = {"u_start": "u0000", "u_end": "u0005", "payoff_uid": "u0005",
                 "hook_options": ["u0000"], "context_missing": "Viewer needs to know Golovkin is GGG."}
        raw = pool._story_raw(self.idx, story)
        self.assertIsNotNone(raw)
        self.assertEqual(raw.get("context_missing"), story["context_missing"])
        self.assertTrue(textos, "pool real do replay devia propagar context_missing de alguma ficha")

    def test_tags_calor_e_pausa_fora_do_prompt_cego(self):   # RF7 fix pós-revisão: tags de score filtradas
        ctx, c = self._ctx_c()
        txt = nota.candidate_text(ctx, c)
        self.assertNotIn("calor", txt)
        self.assertNotIn("pausa ", txt)
        self.assertNotIn("heat", txt.lower())

    def test_detail_nao_entra_no_prompt_cego(self):   # RF7: retention/detail fora do prompt do critic
        ctx, c = self._ctx_c()
        txt = nota.candidate_text(ctx, c)
        det = c["retention"]["detail"]
        self.assertNotIn("ritmo", txt)
        self.assertNotIn(f"{det['wpm']:.0f} WPM", txt)
        self.assertNotIn("maior pausa", txt)
        self.assertNotIn("retenção", txt)

    def test_title_quando_existir_e_ausente_nao_inventa(self):
        ctx, c = self._ctx_c(title="How Hard Did He Hit Him?! KNOCKED OUT")
        self.assertIn("título: How Hard Did He Hit Him?! KNOCKED OUT", nota.candidate_text(ctx, c))
        ctx2, c2 = self._ctx_c()
        c2["moment"].pop("title", None)
        self.assertNotIn("título:", nota.candidate_text(ctx2, c2))

    def test_sem_detail_sem_contexto_sem_title_o_texto_eh_o_legado(self):
        """Fallback honesto: sem detail/context_missing/title, nada da RF3/RF5a/RF8 entra no texto."""
        from tests.test_swarm_medidas import _legado_candidate_text
        ctx, c = self._ctx_c()
        c["retention"] = {"score": c["retention"]["score"], "components": c["retention"]["components"]}
        c["moment"].pop("context_missing", None)
        c["moment"].pop("title", None)
        txt = nota.candidate_text(ctx, c)
        self.assertNotIn("ritmo", txt)
        self.assertNotIn("contexto que falta", txt)
        self.assertNotIn("título:", txt)
        self.assertEqual(txt, _legado_candidate_text(ctx, c))  # espelho comportamental atual, não prova vs origin/main


class NaoMedicaoTests(unittest.TestCase):
    """L3 pós-auditoria: exceção engolida não finge zero — pré-voo e retenção viram marcador de não-medição."""

    def test_preflight_que_falha_vira_marcador_nao_medida(self):
        from factories.edit.api import people, preflight
        fx = replay.load()
        idx = UnitIndex.from_doc(fx["units"])
        m = {"u_start": "u0000", "u_end": "u0002", "overlay": []}
        with mock.patch.object(people, "load_registry", return_value={}), \
                mock.patch.object(preflight, "findings", side_effect=RuntimeError("boom preflight")):
            out = nota.preflight_risks(idx, m)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["code"], "preflight_nao_medida")
        self.assertIn("RuntimeError", out[0]["detail"])
        self.assertIn("boom preflight", out[0]["detail"])
        self.assertEqual(out[0]["source"], "codigo")

    def test_preflight_ok_sem_achado_continua_sem_marcador(self):
        from factories.edit.api import people, preflight
        fx = replay.load()
        idx = UnitIndex.from_doc(fx["units"])
        m = {"u_start": "u0000", "u_end": "u0002", "overlay": []}
        with mock.patch.object(people, "load_registry", return_value={}), \
                mock.patch.object(preflight, "findings", return_value=[]):
            self.assertEqual(nota.preflight_risks(idx, m), [])

    def test_pregate_preserva_o_marcador_de_nao_medicao(self):
        """M2: o caminho secundário (pregate.detect) também expõe preflight_nao_medida, e pregate_risks não o rebaixa para 'outro'."""
        from factories.agents.swarm.agentes import pregate
        fx = replay.load()
        idx = UnitIndex.from_doc(fx["units"])
        m = {"u_start": "u0000", "u_end": "u0002", "overlay": []}
        gate = object.__new__(pregate.Gate)          # detect só usa idx/names/policy/logo_cams/exige
        gate.idx, gate.policy, gate.names, gate.stories = idx, None, [], []
        gate.logo_cams, gate.exige = set(), False
        with mock.patch.object(nota, "preflight_risks",
                               return_value=[{"code": "preflight_nao_medida", "detail": "RuntimeError: boom"}]):
            achados = gate.detect(m)
        self.assertIn("preflight_nao_medida", [a["code"] for a in achados])
        riscos = nota.pregate_risks({"pregate": {"anotacoes": [{"code": "preflight_nao_medida", "detalhe": "x"}]}})
        self.assertEqual(riscos[0]["code"], "preflight_nao_medida")

    def test_retencao_none_fora_do_prompt_cego_e_ordena_como_zero(self):
        import copy
        fx = replay.load()
        idx = UnitIndex.from_doc(fx["units"])
        ctx = Ctx(None, idx, "replay", replay.EPISODE, None, {}, router.load_routing(), {})
        c = copy.deepcopy(_pool_doc()["candidates"][0])
        c["retention"] = {"score": None, "components": {}}
        txt = nota.candidate_text(ctx, c)
        self.assertNotIn("não medida", txt)        # RF7 cego: retention (None ou não) não vai ao prompt
        self.assertNotIn("retenção", txt)
        xs = [{"id": "a", "nota": 7.0, "retention": {"score": None}, "heat": 0.9},
              {"id": "b", "nota": 7.0, "retention": {"score": 0.1}, "heat": 0.0}]
        self.assertEqual([x["id"] for x in nota.ordenar(xs, ["retention", "heat"])], ["b", "a"])


class ReacaoTests(unittest.TestCase):
    """RF4 (sem detector novo, sem falante): âncora de reação acústica + `reacao` como desempate reusando
    `sinais.excitacao_max` do pool. NUNCA afirma dono da reação (motor anônimo)."""

    def test_ancora_de_reacao_sem_atribuir_dono(self):
        txt = prompt_store.load("nota").text
        self.assertIn("reação acústica", txt.lower())
        self.assertIn("não afirma quem reagiu", txt.lower())     # dono NÃO se afirma sem trilha visual
        self.assertNotIn("o host reagiu", txt.lower())
        self.assertNotIn("o apresentador reagiu", txt.lower())

    def test_reacao_desempata_por_excitacao(self):
        def mk(i, nota_v, ret, exc):
            return {"id": i, "nota": nota_v, "retention": {"score": ret}, "heat": 0.0,
                    "sinais": {"medido": True, "excitacao_max": exc}}
        xs = [mk("b", 8.0, 0.5, 0.1), mk("a", 8.0, 0.5, 0.9)]
        self.assertEqual([c["id"] for c in nota.ordenar(xs, ["retention", "reacao", "heat"])], ["a", "b"])

    def test_sem_sinais_ordem_identica(self):
        def mk(i, nota_v, ret, h):
            return {"id": i, "nota": nota_v, "retention": {"score": ret}, "heat": h}
        xs = [mk("a", 7.0, 0.5, 0.1), mk("b", None, 0.9, 0.9), mk("c", 9.0, 0.2, 0.0),
              mk("d", 7.0, 0.8, 0.0), mk("e", 7.0, 0.8, 0.5), mk("f", None, 0.1, 0.0)]
        com = [c["id"] for c in nota.ordenar(xs, ["retention", "loop", "reacao", "heat"])]
        sem = [c["id"] for c in nota.ordenar(xs, ["retention", "heat"])]
        self.assertEqual(com, sem)                                # sem sinais/medidas: ordem de sempre


class AprovarTests(unittest.TestCase):
    def test_approve_avisa_portao_removido(self):
        from factories.agents.swarm import cli
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            r = cli.cmd_approve(types.SimpleNamespace(phase="critic", ids="", campaign="x", run="", episode=""))
        self.assertIsNone(r)                                            # sem SystemExit: exit 0
        self.assertIn("swarm make --ids", out.getvalue())
        self.assertIn("moments.md", out.getvalue())


class TransporteEixos(TransporteNota):
    """RF10a: devolve eixos hook/emocao/payoff (+entrega_a_resolucao) por id; `legada` opcional."""

    def __init__(self, eixos, entrega="AUSENTE", legada="AUSENTE"):
        super().__init__()
        self.eixos, self.entrega, self.legada = eixos, entrega, legada

    def complete_chain(self, models, **kw):
        ids = RE_ID.findall(kw["user"])
        revs = []
        for i in ids:
            r = {"id": i, "motivo": "m", "riscos": [], **(self.eixos or {})}
            if self.entrega != "AUSENTE":
                r["entrega_a_resolucao"] = self.entrega
            if self.legada != "AUSENTE":
                r["nota_viral"] = self.legada
            revs.append(r)
        return LLMResult("{}", {"reviews": revs}, models[0], "fake"), []


class EixosRF10Tests(unittest.TestCase):
    """RF10(a): nota derivada dos eixos absolutos no código (média), fallback legado, sem teto por binário."""

    def test_eixo_tolerante(self):
        self.assertEqual(nota._eixo(7), 7.0)
        self.assertEqual(nota._eixo(7.5), 7.5)
        self.assertEqual(nota._eixo("7.5"), 7.5)
        self.assertEqual(nota._eixo(0), 0.0)
        self.assertEqual(nota._eixo(10), 10.0)
        self.assertIsNone(nota._eixo(True))
        self.assertIsNone(nota._eixo(11))
        self.assertIsNone(nota._eixo(-1))
        self.assertIsNone(nota._eixo("oito"))
        self.assertIsNone(nota._eixo(None))
        self.assertIsNone(nota._eixo(float("nan")))

    def test_review_valido_com_eixos_sem_nota_viral(self):
        ok = {"id": "a", "hook": 9, "emocao": 6, "payoff": 3}
        self.assertTrue(nota._review_valido(ok))
        self.assertIsNone(nota._validate_reviews({"reviews": [ok]}))
        self.assertFalse(nota._review_valido({"id": "a", "hook": 9, "emocao": 6}))     # parcial sem legada não presta
        self.assertFalse(nota._review_valido({"id": "a", "motivo": "m"}))

    def test_nota_final_media_dos_eixos_vence_legada(self):
        rv = {"nota_viral": 2.0, "hook": 9, "emocao": 6, "payoff": 3}
        self.assertEqual(nota._nota_final(rv), 6.0)
        self.assertEqual(nota._nota_eixos(rv), {"hook": 9.0, "emocao": 6.0, "payoff": 3.0})

    def test_nota_final_parcial_cai_na_legada(self):
        rv = {"nota_viral": 5.0, "hook": 9}
        self.assertEqual(nota._nota_final(rv), 5.0)
        self.assertEqual(nota._nota_eixos(rv), {})                                     # I1: parcial não persiste

    def test_prompt_v5_sem_cota_relativa_com_eixos(self):
        p = prompt_store.load("nota")
        self.assertEqual(p.version, 5)
        self.assertEqual(p.path.name, "nota_v5.md")
        self.assertEqual(prompt_store.problems(p.path), [])
        txt = p.text
        self.assertNotIn("Não concentre", txt)                                          # cota por lote fora (mecanismo m951)
        self.assertNotIn("reveja: provavelmente não cabe", txt)
        self.assertNotIn("reserve 5–6", txt)
        for campo in ("hook", "emocao", "payoff", "entrega_a_resolucao"):
            self.assertIn(campo, txt)
        self.assertIn("{MEDIDAS}", txt)
        self.assertIn("{DUR_RULE}", txt)
        self.assertNotIn("título", txt.lower())                                         # trava de test_swarm_montagem_ia mantida
        # I4 vigia: a instrução de independência é a alma do desenho — pinada, não só a ausência da cota.
        self.assertIn("Não existe cota", txt)
        self.assertIn("independente e absoluta", txt)
        self.assertIn("como se fosse o único da chamada", txt)
        self.assertNotIn("é raro e merecido", txt)                                      # paráfrase da cota não volta
        self.assertNotIn("provavelmente não cabe", txt)
        # I5 vigia (decisão a): sem teto de banda no prompt — eixos são medição pura; demotion é do código.
        self.assertNotIn("nenhum eixo passa de 4", txt)
        self.assertIn("julgue os eixos pela qualidade do clipe mesmo assim", txt)
        self.assertIn("não o texto do gancho", txt)                                     # desambiguação hook numérico × texto

    @classmethod
    def setUpClass(cls):
        cls.pool = _pool_doc()

    def _um(self, transporte):
        pool = {"candidates": [dict(self.pool["candidates"][0])]}
        return _rodar_nota(pool, transporte)["candidates"][0]

    def test_eixos_completos_derivam_nota_e_preservam_item_e_momento(self):
        hook_texto = self.pool["candidates"][0]["moment"]["hook"]
        c = self._um(TransporteEixos({"hook": 9, "emocao": 6, "payoff": 3}, entrega=True))
        self.assertEqual(c["nota"], 6.0)
        self.assertFalse(c["sem_nota_ia"])
        self.assertEqual(c["nota_eixos"], {"hook": 9.0, "emocao": 6.0, "payoff": 3.0, "entrega_a_resolucao": True})
        self.assertEqual(c["moment"]["nota_eixos"], c["nota_eixos"])
        self.assertEqual(c["moment"]["hook"], hook_texto)                               # eixo NÃO sobrescreve o texto do gancho

    def test_entrega_a_resolucao_nao_aplica_teto(self):
        c = self._um(TransporteEixos({"hook": 9, "emocao": 9, "payoff": 9}, entrega=True))
        self.assertEqual(c["nota"], 9.0)                                                # binário=true não derruba (sem gate)

    def test_eixo_parcial_sem_legada_vira_sem_nota_sem_persistir(self):
        c = self._um(TransporteEixos({"hook": 9}, legada="AUSENTE"))
        # review parcial sem nota legada é inválido -> descartado; momento segue sem nota (nunca inventa)
        self.assertIsNone(c["nota"])
        self.assertTrue(c["sem_nota_ia"])
        self.assertNotIn("nota_eixos", c)

    def test_eixo_parcial_com_legada_usa_legada_sem_persistir_parcial(self):
        # I1 vigia: parcial+legada NÃO coexistem no artefato — só o conjunto completo persiste em nota_eixos.
        c = self._um(TransporteEixos({"hook": 9}, legada=5.0))
        self.assertEqual(c["nota"], 5.0)
        self.assertNotIn("nota_eixos", c)
        self.assertEqual(nota._nota_eixos({"hook": 9, "nota_viral": 5.0}), {})

    def test_entrega_nao_bool_descartada_e_arredondamento(self):
        # I6 vigia: "true"/1 NÃO são bool -> campo descartado silenciosamente (seguro); média arredonda em 2 casas.
        self.assertEqual(nota._nota_eixos({"hook": 9, "emocao": 9, "payoff": 9, "entrega_a_resolucao": "true"}),
                         {"hook": 9.0, "emocao": 9.0, "payoff": 9.0})
        self.assertEqual(nota._nota_eixos({"hook": 9, "emocao": 9, "payoff": 9, "entrega_a_resolucao": 1}),
                         {"hook": 9.0, "emocao": 9.0, "payoff": 9.0})
        self.assertEqual(nota._nota_final({"hook": 8, "emocao": 9, "payoff": 9}), 8.67)  # 26/3
        self.assertIsNone(nota._nota_final({"nota_viral": "7"}))                        # legada string rejeitada (eixo string aceito — assimetria travada)

    def test_lote_inteiro_so_eixos_sem_legada(self):
        # RED5 vigia: pool inteiro respondido só com eixos (nenhuma nota_viral legada).
        t = TransporteEixos({"hook": 9, "emocao": 6, "payoff": 3})
        doc = _rodar_nota(self.pool, t)
        self.assertEqual(len(doc["candidates"]), len(self.pool["candidates"]))
        self.assertTrue(all(c["nota"] == 6.0 and not c["sem_nota_ia"] for c in doc["candidates"]))
        self.assertTrue(all(c.get("nota_eixos") == {"hook": 9.0, "emocao": 6.0, "payoff": 3.0} for c in doc["candidates"]))


if __name__ == "__main__":
    unittest.main()
