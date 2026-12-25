"""Lacuna: falha objetiva de um momento do modelo (unidade repetida, gancho longo, fora da faixa) é consertada por código ou vira risco; nunca descarta. ZERO rede."""
from __future__ import annotations

import sys
import tempfile
import types
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.contracts import Unit, UnitIndex, part_indices  # noqa: E402
from factories.agents.models import router  # noqa: E402
from factories.agents.swarm import replay, runner  # noqa: E402
from factories.agents.swarm.agentes import pool  # noqa: E402
from factories.agents.swarm.agentes.common import Ctx  # noqa: E402

A, B = 216.0, 291.0                                          # pedaço u0100..u0123 do replay


def _p(role, a, b, **kw):
    return {"role": role, "u_start": f"u{a:04d}", "u_end": f"u{b:04d}", **kw}


class ReparoLacuna(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._t = tempfile.TemporaryDirectory(prefix="reparo-")
        fx = replay.load()
        c = replay._campaign(Path(cls._t.name), fx)
        cls.idx = UnitIndex.from_doc(fx["units"])
        cls.ctx = Ctx(c, cls.idx, "replay", replay.EPISODE, None, {}, router.load_routing(), replay._params(runner.load_graph(), "pool", c))

    @classmethod
    def tearDownClass(cls):
        cls._t.cleanup()

    def _gap(self, raws, a=A, b=B):
        return pool._ingest_gap(self.ctx, raws, a, b, [], None, [])

    def _idx_sintetico(self, textos_durs):
        """Unidades sintéticas contíguas: (texto, duração) -> idx começando em 0s."""
        units, t = [], 0.0
        for i, (txt, d) in enumerate(textos_durs):
            units.append(Unit(f"u{i:04d}", i, i, t, t + d, txt))
            t += d
        return UnitIndex(units)

    def _momento_contiguo(self, idx, a, b, hook=None):
        return {"u_start": idx.units[a].uid, "u_end": idx.units[b].uid,
                "start": idx.units[a].start, "end": idx.units[b].end,
                "dur": round(idx.units[b].end - idx.units[a].start, 3),
                "hook": hook if hook is not None else idx.units[a].text.strip(),
                "reason": "x", "category": "historia", "title": "T", "flags": {}, "overlay": []}

    def test_unidade_repetida_entre_partes_vira_drop(self):
        r = {"parts": [_p("hook", 102, 102), _p("setup", 100, 107), _p("payoff", 108, 112)], "hook": "And I've always been big.", "reason": "x", "category": "historia", "title": "T"}
        ms, _ = self._gap([r])
        self.assertEqual(len(ms), 1)
        ks = [k for p in ms[0]["parts"] for k in part_indices(self.idx, p)]
        self.assertEqual(len(ks), len(set(ks)))
        self.assertIn("reparo_lacuna", ms[0]["flags"])

    def test_hook_longo_vira_momento_continuo_nunca_some(self):
        r = {"parts": [_p("hook", 103, 104), _p("setup", 105, 108), _p("payoff", 109, 112)], "hook": "You know, even when I was 15 years old", "reason": "x", "category": "historia", "title": "T"}
        ms, _ = self._gap([r])
        self.assertEqual(len(ms), 1)
        self.assertNotIn("parts", ms[0])
        self.assertTrue(ms[0]["flags"]["gancho"]["aviso"])

    def test_fora_da_faixa_e_aparado(self):
        r = {"parts": [_p("hook", 102, 102), _p("setup", 103, 112), _p("payoff", 113, 116)], "hook": "And I've always been big.", "reason": "x", "category": "historia", "title": "T"}
        ms, _ = self._gap([r], 216.0, 260.0)
        self.assertEqual(len(ms), 1)
        for p in ms[0]["parts"]:
            for k in part_indices(self.idx, p):
                self.assertLessEqual(self.idx.units[k].end, 260.0 + 1e-6)

    def test_contiguo_fora_da_faixa_e_aparado(self):
        r = {"u_start": "u0100", "u_end": "u0116", "hook": "x", "reason": "", "category": "historia", "title": "T"}
        ms, _ = self._gap([r], 216.0, 260.0)
        self.assertEqual(len(ms), 1)
        self.assertLessEqual(ms[0]["end"], 260.0 + 1e-6)

    def test_so_sem_unidade_valida_fica_de_fora(self):
        ms, st = self._gap([{"u_start": "u9998", "u_end": "u9999", "hook": "x"}, "lixo"])
        self.assertEqual(ms, [])
        self.assertEqual(st["sem_unidade"], 2)

    def test_sete_validos_trunca_em_cinco_e_conta_dois(self):
        # L2 (só observabilidade): o teto `out[:5]` continua; o que passou dele vira stats["truncados"]
        raws = [{"u_start": f"u{100 + i:04d}", "u_end": f"u{112 + i:04d}",
                 "hook": self.idx.units[100 + i].text, "reason": "", "category": "historia", "title": "T"} for i in range(7)]
        ms, st = self._gap(raws)
        self.assertEqual(len(ms), 5)
        self.assertEqual(st["truncados"], 2)

    def test_sem_truncamento_contador_zera(self):
        _ms, st = self._gap([{"u_start": "u0100", "u_end": "u0112", "hook": "So I was I looked like a nine year old.", "reason": "", "category": "historia", "title": "T"}])
        self.assertEqual(st["truncados"], 0)

    def test_ask_gap_propaga_truncados_e_pool_expoe_nas_metricas(self):
        import types as _t
        from tests.test_swarm_pool import _rodar
        raws = [{"u_start": f"u{100 + i:04d}", "u_end": f"u{112 + i:04d}",
                 "hook": self.idx.units[100 + i].text, "reason": "", "category": "historia", "title": "T"} for i in range(7)]
        ctx = _t.SimpleNamespace(c=self.ctx.c, idx=self.idx, params=self.ctx.params, episode=replay.EPISODE,
                                 ask=lambda *a, **k: _t.SimpleNamespace(data={"moments": raws}))
        gap = {"title": "Cap", "ch_idx": 0, "ch_id": "c01", "start": A, "end": B}
        dentro, erro, trunc = pool._ask_gap(ctx, gap, A, B, "texto", {}, [], None, [])
        self.assertIsNone(erro)
        self.assertEqual((len(dentro), trunc), (5, 2))
        doc, _cl, _idx = _rodar(params={"_chapters": [{"title": "tudo", "start": 0.0, "end": 1484.0}]})
        self.assertEqual(doc["metrics"]["lacuna_truncados"], 0)   # sem lacuna de LLM: chave presente, zero honesto

    def test_momento_valido_sai_sem_reparo(self):
        r = {"u_start": "u0100", "u_end": "u0112", "hook": "So I was I looked like a nine year old.", "reason": "", "category": "historia", "title": "T"}
        ms, st = self._gap([r])
        self.assertEqual((len(ms), st["reparados"], st["anotados"]), (1, 0, 0))
        self.assertNotIn("reparo_lacuna", ms[0].get("flags") or {})

    # ---- RF9: split do resgate contíguo + trilha ----

    def test_split_contiguo_92s_vira_beats_na_banda(self):
        # 19 unidades de 5 s = 95 s, todas fechando em frase: 2 beats ~45-50 s (banda 25-60)
        idx = self._idx_sintetico([(f"Frase numero {i} do episodio.", 5.0) for i in range(19)])
        m = self._momento_contiguo(idx, 0, 18)
        beats = pool._split_contiguo(idx, m, 25.0, 60.0)
        self.assertGreaterEqual(len(beats), 2)
        for b in beats:
            self.assertTrue(25.0 <= b["dur"] <= 60.0, b["dur"])
            self.assertIn("split_resgate", b["flags"])
            self.assertNotIn("parts", b)
        # beats contíguos, sem lacuna nem sobreposição, cobrindo o bloco
        self.assertEqual(beats[0]["u_start"], "u0000")
        self.assertEqual(beats[-1]["u_end"], "u0018")
        for ant, prox in zip(beats, beats[1:]):
            self.assertEqual(ant["end"], prox["start"])
        # beats depois do 1º ganham gancho literal da 1ª unidade (pré-portão não derruba)
        for b in beats[1:]:
            ini = idx.pos[b["u_start"]]
            self.assertEqual(b["hook"], idx.units[ini].text.strip())

    def test_split_contexto_insuficiente_devolve_bloco_como_arco(self):
        # cada unidade é 1 frase de 5 s; bloco de 95 s com fronteiras a cada 5 s:
        # com hi=60 o greedy antigo cortaria em 60+35 (cauda < lo=25? não: 35 ok) — aqui hi=30/lo=25:
        # 30 s por beat cabem exatos; o caso sem solução é fronteira única no meio -> fallback arco.
        idx = self._idx_sintetico([("Uma frase longa continua falando", 5.0)] * 9
                                  + [("Fecha a frase longa aqui.", 5.0)]
                                  + [("Outra frase longa continua", 5.0)] * 9)
        m = self._momento_contiguo(idx, 0, 18)
        beats = pool._split_contiguo(idx, m, 25.0, 60.0)
        self.assertEqual(len(beats), 1)
        self.assertIs(beats[0], m)

    def test_split_sem_fronteira_de_frase_devolve_bloco_inteiro(self):
        idx = self._idx_sintetico([("fala sem ponto final nenhum continua", 5.0)] * 19)
        m = self._momento_contiguo(idx, 0, 18)
        beats = pool._split_contiguo(idx, m, 25.0, 60.0)
        self.assertEqual(len(beats), 1)
        self.assertIs(beats[0], m)

    def test_split_beat0_com_hook_do_pai_fora_da_faixa_ganha_hook_literal(self):
        # RF9 fix (revisão): hook do pai válido no bloco inteiro mas FORA do beat 0 ->
        # beat 0 nasce com hook literal da 1ª unidade (validate_moment limpo).
        from core.contracts import validate_moment
        idx = self._idx_sintetico([(f"Frase numero {i} do episodio.", 5.0) for i in range(19)])
        pai = self._momento_contiguo(idx, 0, 18, hook=idx.units[15].text.strip())
        beats = pool._split_contiguo(idx, pai, 25.0, 60.0)
        self.assertGreaterEqual(len(beats), 2)
        for b in beats:
            erros = [e for e in validate_moment(b, idx, 25.0, 60.0, 8.0) if "literal" in e]
            self.assertEqual(erros, [], b["u_start"])   # hook literal válido no beat (duração já provada acima)
        # beat 0 (sem a unidade 15) NÃO herda o hook órfão do pai; o beat que a contém o mantém
        self.assertNotEqual(beats[0]["hook"], pai["hook"])
        contem15 = [b for b in beats if idx.pos[b["u_start"]] <= 15 <= idx.pos[b["u_end"]]]
        self.assertEqual(contem15[0]["hook"], pai["hook"])

    def test_split_particao_inviavel_com_fronteira_final_presente(self):
        # fronteira final (j) fecha em frase, mas nenhuma partição cabe em [25,60]:
        # fronteiras em 9 (45s) e 18 (95s): 45 ok, resto 50 ok -> viável; inviável = fronteira só no fim.
        idx = self._idx_sintetico([("fala longa sem fechar", 5.0)] * 18 + [("fecha aqui.", 5.0)])
        m = self._momento_contiguo(idx, 0, 18)
        beats = pool._split_contiguo(idx, m, 25.0, 60.0)
        self.assertEqual(len(beats), 1)
        self.assertIs(beats[0], m)

    def test_split_respeita_parts_e_banda(self):
        idx = self._idx_sintetico([(f"Frase {i}.", 5.0) for i in range(19)])
        m = self._momento_contiguo(idx, 0, 18)
        m["parts"] = [{"role": "hook", "u_start": "u0000", "u_end": "u0000"},
                      {"role": "payoff", "u_start": "u0001", "u_end": "u0018"}]
        self.assertEqual(pool._split_contiguo(idx, m, 25.0, 60.0), [m])
        curto = self._momento_contiguo(idx, 0, 9)   # 50 s <= hi: intacto
        self.assertEqual(pool._split_contiguo(idx, curto, 25.0, 60.0), [curto])

    def test_trilha_classifica_pela_duracao_tocada_e_banda(self):
        idx = self._idx_sintetico([(f"Frase {i}.", 5.0) for i in range(30)])
        self.assertEqual(pool._trilha(idx, self._momento_contiguo(idx, 0, 9)), "shorts")    # 50 s
        self.assertEqual(pool._trilha(idx, self._momento_contiguo(idx, 0, 18)), "arco")     # 95 s
        self.assertEqual(pool._trilha(idx, self._momento_contiguo(idx, 0, 3)), "curto")     # 20 s < lo
        # montado: duração TOCADA (parts), não o span — hook+payoff curtos dentro de span longo = shorts
        mont = self._momento_contiguo(idx, 0, 29)
        mont["parts"] = [{"role": "hook", "u_start": "u0000", "u_end": "u0000"},
                         {"role": "payoff", "u_start": "u0028", "u_end": "u0029"}]
        self.assertEqual(pool._trilha(idx, mont), "curto")   # tocada 17 s < lo=25 (banda default)
        # banda explícita manda; dur declarada incoerente NÃO vence o span (fix revisão)
        incoerente = self._momento_contiguo(idx, 0, 18)
        incoerente["dur"] = 30.0                       # span real 95 s > hi
        self.assertEqual(pool._trilha(idx, incoerente), "arco")
        self.assertEqual(pool._trilha(idx, self._momento_contiguo(idx, 0, 9), (12.0, 25.0)), "arco")  # 50 s > 25
        sem_dur = {k: v for k, v in self._momento_contiguo(idx, 0, 9).items() if k != "dur"}
        self.assertEqual(pool._trilha(idx, sem_dur), "shorts")

    def test_ingest_gap_split_no_resgate_contiguo_longo(self):
        # integração RF9: bloco contíguo de 95 s vindo da lacuna vira beats sinalizados; stats contam a saída
        idx = self._idx_sintetico([(f"Frase numero {i} do episodio.", 5.0) for i in range(19)])
        ctx = types.SimpleNamespace(idx=idx, params={"t_min": 0.0, "dur_band": [25.0, 60.0, 60.0]})
        raw = {"u_start": "u0000", "u_end": "u0018", "hook": "Frase numero 0 do episodio.",
               "reason": "", "category": "historia", "title": "T"}
        ms, _st = pool._ingest_gap(ctx, [raw], 0.0, 95.0, [], None, [])
        self.assertGreaterEqual(len(ms), 2)
        for b in ms:
            self.assertTrue(25.0 <= b["dur"] <= 60.0, b["dur"])
            self.assertIn("split_resgate", b["flags"])


if __name__ == "__main__":
    unittest.main()
