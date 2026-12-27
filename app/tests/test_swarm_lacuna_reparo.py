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
        # RF9.1: pontuação esparsa (só no meio) NÃO é fronteira utilizável p/ o bloco inteiro
        # (última unidade aberta) — cai p/ chunk e divide; o fallback arco é sem_particao_dp
        # (ver test_split_sem_particao_em_chunk_devolve_bloco_com_flag).
        idx = self._idx_sintetico([("Uma frase longa continua falando", 5.0)] * 9
                                  + [("Fecha a frase longa aqui.", 5.0)]
                                  + [("Outra frase longa continua", 5.0)] * 9)
        m = self._momento_contiguo(idx, 0, 18)
        beats = pool._split_contiguo(idx, m, 25.0, 60.0)
        self.assertGreaterEqual(len(beats), 2)
        for b in beats:
            self.assertTrue(25.0 <= b["dur"] <= 60.0, b["dur"])
            self.assertEqual(b["flags"].get("split_fronteira"), "chunk")

    def test_split_sem_pontuacao_usa_fronteira_de_unidade(self):
        # RF9.1: transcrição de plataforma (~12s/unidade, zero [.?!]) -> fronteira de unidade (chunk)
        idx = self._idx_sintetico([(f"chunk de legenda numero {i} sem pontuacao", 12.0) for i in range(8)])
        m = self._momento_contiguo(idx, 0, 7)   # 96 s, sem ponto final em nenhuma unidade
        beats = pool._split_contiguo(idx, m, 25.0, 60.0)
        self.assertGreaterEqual(len(beats), 2)
        for b in beats:
            self.assertTrue(25.0 <= b["dur"] <= 60.0, b["dur"])
            self.assertEqual(b["flags"].get("split_fronteira"), "chunk")
            self.assertIn("split_resgate", b["flags"])
            self.assertEqual(b["flags"].get("parent_span"), [m["u_start"], m["u_end"]])
        self.assertEqual(beats[0]["u_start"], "u0000")
        self.assertEqual(beats[-1]["u_end"], "u0007")
        for ant, prox in zip(beats, beats[1:]):
            self.assertEqual(ant["end"], prox["start"])

    def test_split_pai_fora_da_fusao_quando_vira_beat(self):
        # pai arco NÃO entra na fusão quando dividido: beats ficam, pai só vira metadado.
        idx = self._idx_sintetico([(f"chunk numero {i} sem pontuacao", 12.0) for i in range(8)])
        pai = self._momento_contiguo(idx, 0, 7)
        beats = pool._split_contiguo(idx, pai, 25.0, 60.0)
        self.assertGreaterEqual(len(beats), 2)
        # o pai não aparece como momento candidato separado
        self.assertNotIn(pai["u_start"], [b["u_start"] for b in beats if b is not beats[0]])
        for b in beats:
            self.assertEqual(b["flags"].get("parent_span"), [pai["u_start"], pai["u_end"]])

    def test_split_sem_particao_em_chunk_devolve_bloco_com_flag(self):
        # unidade única de 70s: nem chunk salva (beat > hi) -> fallback arco sinalizado
        idx = self._idx_sintetico([("uma unidade gigante sem pontuacao nenhuma aqui", 70.0),
                                   ("outra unidade gigante continua sem fechar", 70.0)])
        m = self._momento_contiguo(idx, 0, 1)   # 140 s, 2 unidades de 70 s
        beats = pool._split_contiguo(idx, m, 25.0, 60.0)
        self.assertEqual(len(beats), 1)
        self.assertIs(beats[0], m)
        self.assertEqual(m["flags"].get("split_resgate"), "sem_particao_dp")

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
        # RF9.1 (Important 2): frase inviável (só o fecho final) NÃO bloqueia mais —
        # cai em chunk e divide. O fallback arco é quando NEM chunk particiona
        # (ver test_split_sem_particao_em_chunk_devolve_bloco_com_flag).
        idx = self._idx_sintetico([("fala longa sem fechar", 5.0)] * 18 + [("fecha aqui.", 5.0)])
        m = self._momento_contiguo(idx, 0, 18)
        beats = pool._split_contiguo(idx, m, 25.0, 60.0)
        self.assertGreaterEqual(len(beats), 2)
        for b in beats:
            self.assertEqual(b["flags"].get("split_fronteira"), "chunk")

    def test_split_dp_minimo_de_beats_chunk_240s(self):
        # revisão RF9.1 (Important 1): reconstrução não pode ser gulosa no piso da banda —
        # 240s em chunks de 12s tem partição em 4-5 beats; gulosa incharia >5 e cairia em arco.
        idx = self._idx_sintetico([(f"chunk numero {i} sem pontuacao", 12.0) for i in range(20)])
        m = self._momento_contiguo(idx, 0, 19)   # 240 s
        beats = pool._split_contiguo(idx, m, 25.0, 60.0)
        self.assertLessEqual(len(beats), 5)
        self.assertGreaterEqual(len(beats), 2)
        for b in beats:
            self.assertTrue(25.0 <= b["dur"] <= 60.0, b["dur"])
            self.assertEqual(b["flags"].get("split_fronteira"), "chunk")
        self.assertEqual(beats[0]["u_start"], "u0000")
        self.assertEqual(beats[-1]["u_end"], "u0019")

    def test_split_frase_esparsa_com_fecho_cai_em_chunk(self):
        # revisão RF9.1 (Important 2): ponto só na última unidade não pode bloquear o chunk.
        idx = self._idx_sintetico([("fala longa sem fechar parte", 5.0)] * 18 + [("fecha aqui.", 5.0)])
        m = self._momento_contiguo(idx, 0, 18)
        beats = pool._split_contiguo(idx, m, 25.0, 60.0)
        self.assertGreaterEqual(len(beats), 2)
        for b in beats:
            self.assertTrue(25.0 <= b["dur"] <= 60.0, b["dur"])
            self.assertEqual(b["flags"].get("split_fronteira"), "chunk")

    def test_split_pai_fora_passando_por_ingest_e_fuse(self):
        # revisão RF9.1 (Minor 3): prova o pai-fora pelo caminho real (ingest + fuse), não só a flag.
        idx = self._idx_sintetico([(f"chunk numero {i} sem pontuacao", 12.0) for i in range(8)])
        ctx = types.SimpleNamespace(idx=idx, params={"t_min": 0.0, "dur_band": [25.0, 60.0, 60.0]})
        raw = {"u_start": "u0000", "u_end": "u0007", "hook": "chunk numero 0 sem pontuacao",
               "reason": "", "category": "historia", "title": "T"}
        ms, _st = pool._ingest_gap(ctx, [raw], 0.0, 96.0, [], None, [])
        self.assertGreaterEqual(len(ms), 2)
        itens = [{"origem": "lacuna_llm", "moment": b, "retention": {"score": 0.5},
                  "code_risks": [], "pregate": {"anotacoes": [], "acoes": []}, "variantes": [],
                  "_set": set(range(idx.pos[b["u_start"]], idx.pos[b["u_end"]] + 1))} for b in ms]
        kept, fundidos = pool.fuse(idx, itens)
        self.assertEqual(fundidos, 0)                       # beats disjuntos: nada funde entre si
        self.assertEqual(len(kept), len(ms))
        # e o pai (span inteiro) NÃO está entre os mantidos como candidato próprio
        spans = {(it["moment"]["u_start"], it["moment"]["u_end"]) for it in kept}
        self.assertNotIn(("u0000", "u0007"), spans)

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

    def test_ingest_gap_teto_conta_raws_nao_beats(self):
        # regressão do reteste Howard (RF9.1): 5 raws longos divididos NÃO podem perder o
        # último bloco pelo teto de saída — o teto de 5 conta raws, beats são a saída.
        idx = self._idx_sintetico([(f"chunk numero {i} sem pontuacao final", 12.0) for i in range(200)])
        ctx = types.SimpleNamespace(idx=idx, params={"t_min": 0.0, "dur_band": [25.0, 60.0, 60.0]})
        raws = []
        for k in range(5):   # 5 blocos de 96 s (8 chunks) = 5 raws; divididos dariam 10+ beats
            a, b = k * 8, k * 8 + 7
            raws.append({"u_start": idx.units[a].uid, "u_end": idx.units[b].uid,
                         "hook": idx.units[a].text.strip(), "reason": "", "category": "historia", "title": "T"})
        ms, st = pool._ingest_gap(ctx, raws, 0.0, 480.0, [], None, [])
        # todos os 5 blocos presentes (cada um vira 2 beats): último bloco NÃO pode sumir
        finais = {b["u_end"] for b in ms}
        self.assertIn(idx.units[39].uid, finais)
        self.assertEqual(st["truncados"], 0)
        for b in ms:
            self.assertTrue(25.0 <= b["dur"] <= 60.0, b["dur"])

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


class SplitEstruturalFichaTests(unittest.TestCase):
    """RF9.2: bloco contíguo de FICHA acima da banda divide como o do resgate (fronteira estrutural,
    não o rótulo de origem). Com parts ou dentro da banda, NÃO divide."""

    def _idx_sintetico(self, textos_durs):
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

    def test_ficha_contigua_longa_divide_em_beats(self):
        # 8 chunks de 12s sem pontuação (plataforma) = 96s > hi=60 -> 2 beats chunk em [25,60]
        idx = self._idx_sintetico([(f"chunk numero {i} sem pontuacao final", 12.0) for i in range(8)])
        m = self._momento_contiguo(idx, 0, 7)
        beats = pool._split_contiguo(idx, m, 25.0, 60.0)   # fronteira estrutural reutilizada (RF9.2)
        self.assertGreaterEqual(len(beats), 2)
        for b in beats:
            self.assertTrue(25.0 <= b["dur"] <= 60.0, b["dur"])
            self.assertEqual(b["flags"].get("parent_span"), [idx.units[0].uid, idx.units[7].uid])
        # pai fora: nenhum beat cobre o span inteiro
        self.assertFalse(any(b["u_start"] == idx.units[0].uid and b["u_end"] == idx.units[7].uid for b in beats))

    def test_ficha_com_parts_nao_divide_via_expansao(self):
        # I4 vigia: guarda de parts testada NO helper de expansão (não só no _split_contiguo).
        idx = self._idx_sintetico([("frase um.", 12.0)] * 8)
        m = self._momento_contiguo(idx, 0, 7)
        m["parts"] = [{"role": "setup", "u_start": idx.units[0].uid, "u_end": idx.units[3].uid},
                      {"role": "payoff", "u_start": idx.units[4].uid, "u_end": idx.units[7].uid}]
        expandido, meta = pool._expandir_split_estrutural(idx, [("ficha", m)], 25.0, 60.0)
        self.assertEqual(len(expandido), 1)
        self.assertIs(expandido[0][1], m)
        self.assertEqual(meta["split_tentativas_ficha"], 0)

    def test_expansao_de_ficha_no_pool(self):
        # RF9.2 no helper de expansão: contíguo longo (ficha) -> beats; curto -> intacto; heurístico >hi NÃO entra (I/M1).
        idx = self._idx_sintetico([(f"chunk numero {i} sem pontuacao final", 12.0) for i in range(16)])
        longo = self._momento_contiguo(idx, 0, 7)          # 96s
        curto = self._momento_contiguo(idx, 8, 11)         # 48s (dentro da banda)
        heur = self._momento_contiguo(idx, 12, 15)         # 48s... usar span longo p/ heurístico:
        heur = self._momento_contiguo(idx, 8, 15)          # 96s com origem heurístico
        expandido, meta = pool._expandir_split_estrutural(idx, [("ficha", longo), ("ficha", curto), ("heuristico", heur)], 25.0, 60.0)
        self.assertEqual(len(expandido), 4)                # 2 beats (ficha longa) + curto + heurístico intacto
        self.assertEqual(meta, {"split_tentativas_ficha": 1, "split_sem_particao_ficha": 0})
        beats = [mm for _o, mm in expandido if str((mm.get("flags") or {}).get("split_resgate") or "").startswith("beat ")]
        self.assertEqual(len(beats), 2)
        for b in beats:
            self.assertTrue(25.0 <= b["dur"] <= 60.0, b["dur"])
            self.assertEqual(b["flags"].get("parent_span"), [idx.units[0].uid, idx.units[7].uid])

    def test_sem_particao_conta_na_meta(self):
        # I1/I4: span sem partição em [lo,hi] -> bloco mantido com flag + contador sem_particao (nunca some).
        idx = self._idx_sintetico([("chunk unico gigante sem pontuacao", 90.0), ("resto", 5.0)])
        m = self._momento_contiguo(idx, 0, 1)              # 95s: chunk de 90s não cabe em [25,60]
        expandido, meta = pool._expandir_split_estrutural(idx, [("ficha", m)], 25.0, 60.0)
        self.assertEqual(len(expandido), 1)
        self.assertEqual((expandido[0][1].get("flags") or {}).get("split_resgate"), "sem_particao_dp")
        self.assertEqual(meta["split_sem_particao_ficha"], 1)

    def test_banda_curta_jake_variavel(self):
        # I3 vigia: caso motivador — banda [15,25] com chunks variáveis de plataforma (~8-14s).
        durs = [11.0, 9.0, 13.0, 10.0, 12.0, 8.0, 14.0, 10.0]   # 8 chunks, total 87s
        idx = self._idx_sintetico([(f"falando {i} sem pontuacao", d) for i, d in enumerate(durs)])
        m = self._momento_contiguo(idx, 0, 7)
        expandido, meta = pool._expandir_split_estrutural(idx, [("ficha", m)], 15.0, 25.0)
        beats = [mm for _o, mm in expandido if str((mm.get("flags") or {}).get("split_resgate") or "").startswith("beat ")]
        self.assertGreaterEqual(len(beats), 2)
        for b in beats:
            self.assertTrue(15.0 <= b["dur"] <= 25.0, b["dur"])
        # cobertura exata do pai (sem buraco p/ find_gaps)
        self.assertEqual(expandido[0][1]["u_start"], idx.units[0].uid)
        self.assertEqual(expandido[-1][1]["u_end"], idx.units[7].uid)

    def test_variante_preserva_proveniencia_split(self):
        # I2 vigia: beat absorvido na fusão mantém split_resgate/split_fronteira/parent_span na variante.
        idx = self._idx_sintetico([(f"chunk {i} sobreposto aqui", 12.0) for i in range(8)])
        def _it(m, origem, ret):
            return {"origem": origem, "moment": m, "pregate": {}, "retention": {"score": ret},
                    "code_risks": [], "dur": m["dur"], "heat": None, "variantes": [], "_set": pool._played_set(idx, m)}
        pai = self._momento_contiguo(idx, 0, 7)
        beats = pool._split_contiguo(idx, pai, 25.0, 60.0)
        self.assertGreaterEqual(len(beats), 2)
        heur = self._momento_contiguo(idx, 0, 3)           # sobrepõe o beat 1 (mesmo _set)
        # heurístico com retenção bem maior absorve o beat (Δret > FICHA_FUSE_EPS: sem subida da ficha)
        kept, fund = pool.fuse(idx, [_it(beats[0], "ficha", 0.1), _it(heur, "heuristico", 0.9)])
        self.assertEqual(fund, 1)
        absorvidas = [v for k in kept for v in k["variantes"] if v["origem"] == "ficha"]
        self.assertEqual(len(absorvidas), 1)               # o BEAT virou variante do heurístico
        vf = absorvidas[0]["flags"]
        self.assertTrue(str(vf.get("split_resgate") or "").startswith("beat "), vf)
        self.assertEqual(vf.get("parent_span"), [idx.units[0].uid, idx.units[7].uid])

    def test_pool_run_ficha_longa_vira_beats(self):
        # I4 vigia: ponta a ponta pelo pool.run — story longa contígua de ficha -> beats origem ficha,
        # pai ausente, métrica split_beats_ficha presente. (infra _rodar/mutate de test_swarm_pool)
        from tests.test_swarm_pool import _rodar, _SemRede
        fx = replay.load()
        idx = UnitIndex.from_doc(fx["units"])
        # story sintética sobre unidades reais contíguas longas: u0000..u0040 cobre >> hi=60
        # (unidades do replay têm ~2s; o span verificado abaixo garante >60s antes de rodar).
        # hook_options=[payoff] -> hook_spoiler -> fallback CONTÍGUO sem parts (o caso-alvo do RF9.2;
        # com hook válido a ficha ganha parts e corretamente NÃO divide).
        def muta(mp):
            mp["stories"] = [{"u_start": "u0000", "u_end": "u0040", "payoff_uid": "u0040",
                              "hook_options": ["u0040"], "reason": "historia longa", "category": "historia",
                              "title": "Longa", "context_missing": ""}]
        self.assertGreater(idx.units[40].end - idx.units[0].start, 60.0)
        doc, _c, _i = _rodar(mutate=muta, client=_SemRede())
        met = doc["metrics"]
        self.assertGreaterEqual(met["split_tentativas_ficha"], 1)
        self.assertGreaterEqual(met["split_beats_ficha"], 1)
        beats = [c for c in doc["candidates"] if c["origem"] == "ficha"
                 and str((c["moment"].get("flags") or {}).get("split_resgate") or "").startswith("beat ")]
        self.assertTrue(beats)
        for b in beats:
            self.assertLessEqual(b["dur"], 60.0)
        # pai (span inteiro u0000..u0040 como candidato ficha) não está na lista
        self.assertFalse(any(c["origem"] == "ficha" and c["moment"]["u_start"] == "u0000"
                             and c["moment"]["u_end"] == "u0040" and not c["moment"].get("parts")
                             for c in doc["candidates"]))


if __name__ == "__main__":
    unittest.main()
