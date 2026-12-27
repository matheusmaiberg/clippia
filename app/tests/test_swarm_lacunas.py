"""Testes da F3 (swarm-simplificacao): lacunas por capítulo (1 chamada cada); falha vira anotação; nada é removido."""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.llm_client import LLMResult  # noqa: E402
from factories.agents.swarm.agentes import pool  # noqa: E402
from tests.test_swarm_pool import MODELO, _rodar, _SemRede  # noqa: E402

RE_CAP = re.compile(r"^## Capítulo (\d+) «.*?» \((\d+)–(\d+)s\)", re.M)
RE_UNIT = re.compile(r"^\[(u\d+) \| (\d+)\]", re.M)


class TransporteLacuna:
    """Devolve 1 momento válido por capítulo pedido (monta partes hook/payoff com as unidades do texto do prompt)."""
    only_free = True
    budget = None

    def __init__(self, idx, falha_em=(), vazio_em=()):
        self.idx, self.n, self.users = idx, 0, []
        self.falha_em, self.vazio_em = set(falha_em), set(vazio_em)

    def complete_chain(self, models, **kw):
        self.n += 1
        user = kw["user"]
        self.users.append(user)
        cap, a, b = RE_CAP.search(user).groups()
        if int(cap) in self.falha_em:
            raise RuntimeError("modelo caiu")
        if int(cap) in self.vazio_em:
            return LLMResult("{}", {"moments": [{"parts": [{"role": "hook", "u_start": "u9999", "u_end": "u9999"}, {"role": "payoff", "u_start": "u9998", "u_end": "u9999"}]}]}, models[0], "fake"), []
        uids = [u for u, t in RE_UNIT.findall(user)]
        us = [self.idx.units[self.idx.pos[u]] for u in uids]
        h = next(u for u in us if u.dur <= 3.0)
        fim = us[0]
        for u in us:
            if u.end - us[0].start <= 55:
                fim = u
        mom = {"parts": [{"role": "hook", "u_start": h.uid, "u_end": h.uid}, {"role": "payoff", "u_start": us[0].uid, "u_end": fim.uid}],
               "hook_uid": h.uid, "title": "t", "reason": "r", "category": "historia", "overlay": []}
        return LLMResult("{}", {"moments": [mom]}, models[0], "fake"), []


def _idx():
    from factories.agents.swarm import replay
    from core.contracts import UnitIndex
    return UnitIndex.from_doc(replay.load()["units"])


class LacunasTests(unittest.TestCase):
    def test_lacuna_uma_chamada_por_capitulo(self):
        t = TransporteLacuna(_idx())
        doc, _, _ = _rodar(client=t)
        self.assertEqual(len(doc["lacunas"]), 2)
        self.assertEqual(t.n, len(doc["lacunas"]))
        self.assertEqual(doc["metrics"]["requisicoes"], t.n)

    def test_cobertura_com_lacunas(self):                   # G3.5
        t = TransporteLacuna(_idx())
        doc, _, _ = _rodar(client=t)
        self.assertGreaterEqual(doc["metrics"]["capitulos_cobertos"], 17)
        self.assertEqual(doc["metrics"]["removidos"], 0)
        origens = {c["origem"] for c in doc["candidates"]}
        self.assertIn("lacuna_llm", origens)
        self.assertEqual(doc["lacunas_sem_ia"], [])

    def test_lacuna_falha_vira_anotacao(self):
        t = TransporteLacuna(_idx(), falha_em=(6, 12))
        doc, _, _ = _rodar(client=t)
        self.assertEqual(sorted(x["ch_id"] for x in doc["lacunas_sem_ia"]), ["c06", "c12"])
        self.assertTrue(all(x["motivo"] and x["faixa"] for x in doc["lacunas_sem_ia"]))
        self.assertEqual(doc["status"], "parcial")
        self.assertEqual(doc["metrics"]["janelas_falhas"], 2)
        sem_lacuna = {c["id"] for c in doc["candidates"] if c["origem"] != "lacuna_llm"}
        self.assertEqual(len(sem_lacuna), len(doc["candidates"]))          # momentos do código intactos
        self.assertGreaterEqual(len(doc["candidates"]), 20)
        self.assertEqual(doc["metrics"]["removidos"], 0)

    def test_resposta_invalida_vira_anotacao(self):
        t = TransporteLacuna(_idx(), vazio_em=(12,))
        doc, _, _ = _rodar(client=t)
        self.assertIn("c12", [x["ch_id"] for x in doc["lacunas_sem_ia"]])

    def test_sem_lacuna_zero_requisicao(self):               # G3.3 / G2.5: um capítulo só cobre tudo
        t = _SemRede()
        doc, _, idx = _rodar(client=t, params={"_chapters": [{"title": "tudo", "start": 0.0, "end": 1484.0}]})
        self.assertEqual(doc["lacunas"], [])
        self.assertEqual(t.n, 0)
        self.assertEqual(doc["metrics"]["requisicoes"], 0)

    def test_plano_de_requisicoes_lacunas(self):
        class Orc:
            def restantes(self):
                return 1
        t = TransporteLacuna(_idx())
        t.budget = Orc()
        with self.assertRaises(SystemExit) as cm:
            _rodar(client=t)
        self.assertIn("previstas 2", str(cm.exception))
        self.assertEqual(t.n, 0)                            # parou antes da rede

    def test_capitulo_grande_vai_em_duas_metades(self):
        idx = _idx()
        ch = {"start": 0.0, "end": float(idx.units[-1].end)}
        antes = pool.MAX_INPUT_TOKENS
        try:
            pool.MAX_INPUT_TOKENS = 500
            partes = pool.gap_chunks(idx, ch, 0.0)
        finally:
            pool.MAX_INPUT_TOKENS = antes
        self.assertEqual(len(partes), 2)
        self.assertEqual(len(pool.gap_chunks(idx, ch, 0.0)), 2)  # episódio inteiro passa de 4 000 tokens

    # ---- RF8: lacuna temporal (deserto dentro de capítulo coberto) ----

    class _CtxFake:
        def __init__(self, idx, t_min=0.0):
            self.idx, self.params = idx, {"t_min": t_min}

    def _idx_fala(self, n_b01=60, n_b10=60, dur=5.0):
        """120 units de 5 s (600 s): bloco 0-300 s + bloco 300-600 s, sem fala entre eles não — o
        deserto é por AUSÊNCIA de candidates, não de fala: unidades contínuas de 0 a 600 s."""
        from core.contracts import Unit, UnitIndex
        units, t = [], 0.0
        for i in range(n_b01 + n_b10):
            units.append(Unit(f"u{i:04d}", i, i, t, t + dur, "fala qualquer do episódio aqui."))
            t += dur
        return UnitIndex(units)

    def _cand(self, idx, a_s, b_s):
        us = [u for u in idx.units if a_s <= u.start and u.end <= b_s]
        return {"ch_id": "c01", "moment": {"u_start": us[0].uid, "u_end": us[-1].uid, "start": us[0].start, "end": us[-1].end}}

    def test_temporal_dispara_em_deserto_de_180s_de_fala(self):
        idx = self._idx_fala()
        ctx = self._CtxFake(idx)
        chs = [{"title": "tudo", "start": 0.0, "end": 600.0}]
        gaps = pool.find_temporal_gaps(ctx, chs, [self._cand(idx, 0, 420)], [])
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0]["gap_tipo"], "temporal")
        self.assertEqual((round(gaps[0]["start"]), round(gaps[0]["end"])), (420, 600))
        self.assertGreaterEqual(gaps[0]["fala_s"], 180.0)

    def test_temporal_nao_dispara_abaixo_de_180s_nem_com_tudo_coberto(self):
        idx = self._idx_fala()
        ctx = self._CtxFake(idx)
        chs = [{"title": "tudo", "start": 0.0, "end": 600.0}]
        self.assertEqual(pool.find_temporal_gaps(ctx, chs, [self._cand(idx, 0, 430)], []), [])   # 170 s de fala
        self.assertEqual(pool.find_temporal_gaps(ctx, chs, [self._cand(idx, 0, 600)], []), [])   # coberto

    def test_temporal_nao_duplica_lacuna_de_capitulo(self):
        idx = self._idx_fala()
        ctx = self._CtxFake(idx)
        chs = [{"title": "tudo", "start": 0.0, "end": 600.0}]
        ja = [{"ch_idx": 0, "ch_id": "c01", "title": "tudo", "start": 0.0, "end": 600.0, "fala_s": 600.0}]
        self.assertEqual(pool.find_temporal_gaps(ctx, chs, [self._cand(idx, 0, 420)], ja), [])

    def test_temporal_respeita_t_min_e_atribui_capitulo_majoritario(self):
        idx = self._idx_fala()
        chs = [{"title": "a", "start": 0.0, "end": 300.0}, {"title": "b", "start": 300.0, "end": 600.0}]
        gaps = pool.find_temporal_gaps(self._CtxFake(idx, t_min=500.0), chs, [self._cand(idx, 0, 300)], [])
        self.assertEqual(gaps, [])          # descoberto 300-600, mas fala >= t_min (500) = 100 s < 180 s
        gaps2 = pool.find_temporal_gaps(self._CtxFake(idx), chs, [self._cand(idx, 0, 300)], [])
        self.assertEqual(len(gaps2), 1)
        self.assertEqual(gaps2[0]["ch_id"], "c02")   # deserto inteiro dentro do 2º capítulo
        self.assertEqual(gaps2[0]["ch_idx"], 1)

    def test_temporal_subtrai_range_de_capitulo_e_preserva_cauda(self):   # fix revisão: subtrair, não descartar
        idx = self._idx_fala()
        ctx = self._CtxFake(idx)
        chs = [{"title": "a", "start": 0.0, "end": 300.0}, {"title": "b", "start": 300.0, "end": 600.0}]
        ja = [{"ch_idx": 0, "ch_id": "c01", "title": "a", "start": 0.0, "end": 300.0, "fala_s": 300.0}]
        gaps = pool.find_temporal_gaps(ctx, chs, [], ja)   # descoberto 0-600; capítulo cobre 0-300; cauda 300-600 fica
        self.assertEqual(len(gaps), 1)
        self.assertEqual((round(gaps[0]["start"]), round(gaps[0]["end"])), (300, 600))
        self.assertEqual(gaps[0]["ch_id"], "c02")

    def test_temporal_teto_registra_excedente_sem_abortar(self):   # fix revisão: teto/prioridade no run()
        # integração: com o teto zerado, toda lacuna temporal existente (se houver deserto) vira
        # lacunas_sem_ia "teto de lacunas temporais" sem abortar o pool nem gastar requisição.
        antes = pool.GAP_TEMPORAL_MAX_PEDIDOS
        try:
            pool.GAP_TEMPORAL_MAX_PEDIDOS = 0
            doc, _, _ = _rodar(client=TransporteLacuna(_idx()))
        finally:
            pool.GAP_TEMPORAL_MAX_PEDIDOS = antes
        self.assertEqual(doc["metrics"]["removidos"], 0)                       # pool não abortou
        teto = [x for x in doc["lacunas_sem_ia"] if x["motivo"] == "teto de lacunas temporais"]
        for x in teto:
            self.assertEqual(x["gap_tipo"], "temporal")
        lac_temp = [g for g in doc["lacunas"] if g.get("gap_tipo") == "temporal"]
        self.assertEqual(len(teto), len(lac_temp))                             # teto=0: todos os temporais registrados

    def test_codigo_antigo_fora(self):
        base = APP / "factories" / "agents" / "swarm" / "agentes"
        self.assertFalse((base / "moment_finder.py").exists())
        self.assertFalse((base / "candidate_pool.py").exists())
        import json
        g = json.loads((APP / "factories" / "agents" / "swarm" / "swarm.json").read_text(encoding="utf-8"))
        ids = {p["id"] for p in g["phases"]}
        self.assertFalse({"moment_finder", "candidate_pool"} & ids)


if __name__ == "__main__":
    unittest.main()
