"""Medidas desacopladas (PRD swarm-simplificacao rev. 7) e a medida `loop`: unidades sintéticas, golden no replay do Benavidez,
"sem medidas = saída idêntica" (nota e moments.md), `--set` dos limites e `--estimar`. ZERO rede."""
from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core import prompt_store  # noqa: E402
from core.atomicio import read_json  # noqa: E402
from core.contracts import Unit, UnitIndex  # noqa: E402
from core.paths import ASSETS_ROOT  # noqa: E402
from factories.agents.models import router  # noqa: E402
from factories.agents.swarm import dimensionamento as dm, replay, runner  # noqa: E402
from factories.agents.swarm.agentes import evidence, medidas, moments_md, nota  # noqa: E402
from factories.agents.swarm.agentes.common import Ctx, script_lines  # noqa: E402
from factories.agents.swarm.agentes.medidas import loop  # noqa: E402
from tests.test_swarm_e2e import _grafo, rodar_grafo  # noqa: E402
from tests.test_swarm_moments_md import _m  # noqa: E402
from tests.test_swarm_nota import TransporteNota, _pool_doc  # noqa: E402
from tests.test_swarm_pool import MODELO  # noqa: E402

Q = "So why did he walk away from it?"          # pergunta
FILL = "He kept on doing the same old routine for years."
PAY = "Turns out he was completely broke at the time."


def idx_de(unid: list[tuple[float, str]]) -> UnitIndex:
    """Unidades sintéticas contíguas: [(duração, texto)] -> u0000, u0001..."""
    t, us = 0.0, []
    for i, (d, txt) in enumerate(unid):
        us.append(Unit(uid=f"u{i:04d}", w0=i * 10, w1=i * 10 + 9, start=t, end=t + d, text=txt))
        t += d
    return UnitIndex(us)


def parte(role, a, b=None, **kw):
    return {"role": role, "u_start": f"u{a:04d}", "u_end": f"u{(a if b is None else b):04d}", **kw}


def momento(partes):
    return {"u_start": partes[0]["u_start"], "u_end": partes[-1]["u_end"], "parts": partes}


class LoopSintetico(unittest.TestCase):
    def test_abre_cedo_fecha_dentro_do_vao(self):
        idx = idx_de([(2.0, Q), (6.0, FILL), (6.0, FILL), (4.0, FILL), (4.0, FILL), (5.0, PAY)])
        d = loop.medir(idx, momento([parte("hook", 0), parte("setup", 1, 4), parte("payoff", 5)]))
        # passo 2: abre_s é sub-unidade ("?" no token 7/8 da unidade de 2s -> 1.8s); fecha idem (token 0 -> 22.0s)
        self.assertEqual((d["abre_s"], d["fecha_s"], d["vao_s"], d["tipo"]), (1.8, 22.0, 20.2, "pergunta"))
        self.assertTrue(d["abre_ok"] and d["vao_ok"] and d["fecha_dentro"])
        self.assertFalse(d["spoiler"] or d["aninhado"] or d["final_aberto"])
        self.assertEqual(loop.resumo(d), "2s→22s pergunta")

    def test_abre_tarde(self):
        idx = idx_de([(3.0, "He walked into the room."), (4.0, FILL), (3.0, Q), (10.0, FILL), (5.0, PAY)])
        d = loop.medir(idx, momento([parte("hook", 0), parte("setup", 1, 3), parte("payoff", 4)]))
        self.assertEqual(d["abre_s"], 9.6)  # 7.0 (início da unidade) + 7/8 de 3s (posição do "?")
        self.assertFalse(d["abre_ok"])
        self.assertNotIn("abre tarde", loop.resumo(d))  # resumo cru: sem veredito de limiar não calibrado

    def test_vao_curto_e_vao_longo(self):
        curto = loop.medir(idx_de([(2.0, Q), (2.0, FILL), (5.0, PAY)]), momento([parte("hook", 0), parte("setup", 1), parte("payoff", 2)]))
        self.assertEqual((curto["vao_s"], curto["vao_lado"], curto["vao_ok"]), (2.2, "curto", False))  # abre sub-unidade 1.8s
        self.assertNotIn("vão curto", loop.resumo(curto))
        longo = loop.medir(idx_de([(2.0, Q), (30.0, FILL), (30.0, FILL), (5.0, PAY)]), momento([parte("hook", 0), parte("setup", 1, 2), parte("payoff", 3)]))
        self.assertEqual((longo["vao_lado"], longo["vao_ok"]), ("longo", False))
        self.assertNotIn("vão longo", loop.resumo(longo))

    def test_spoiler_gancho_igual_perto_ou_dentro_do_payoff(self):
        base = [(3.0, "Filler zero here."), (4.0, "Filler one here."), (3.0, "Filler two here."), (3.0, "Filler three."), (3.0, "Filler four."), (3.0, "Filler five."),
                (3.0, "Filler six."), (3.0, PAY), (3.0, "And that was it.")]
        idx = idx_de(base)
        # gancho = 1ª unidade do payoff (u7), cold open com `drop` na parte payoff
        igual = loop.medir(idx, momento([parte("hook", 7), parte("setup", 0, 6), parte("payoff", 7, 8, drop=["u0007"])]))
        self.assertTrue(igual["spoiler"])
        # a 3 unidades do payoff mas com texto diferente: distância NÃO é spoiler (elicitação 2026-12-22)
        perto = loop.medir(idx, momento([parte("hook", 4), parte("setup", 0, 6, drop=["u0004"]), parte("payoff", 7, 8)]))
        self.assertFalse(perto["spoiler"])
        self.assertNotIn("SPOILER", loop.resumo(perto))
        # gancho a 4 unidades: não é spoiler
        longe = loop.medir(idx, momento([parte("hook", 3), parte("setup", 0, 6, drop=["u0003"]), parte("payoff", 7, 8)]))
        self.assertFalse(longe["spoiler"])

    def test_aninhado_pergunta_dentro_da_pergunta(self):
        idx = idx_de([(2.0, Q), (6.0, FILL), (4.0, "And what did the coach say about that?"), (8.0, FILL), (5.0, PAY)])
        d = loop.medir(idx, momento([parte("hook", 0), parte("setup", 1, 3), parte("payoff", 4)]))
        self.assertTrue(d["aninhado"])
        self.assertIn("aninhado", loop.resumo(d))

    def test_sem_payoff_nem_fecho(self):
        contiguo = loop.medir(idx_de([(3.0, Q), (10.0, FILL), (10.0, FILL)]), {"u_start": "u0000", "u_end": "u0002"})
        self.assertEqual((contiguo["tipo"], contiguo["fecha_s"], contiguo["fecha_dentro"], contiguo["spoiler"]), ("pergunta", None, False, None))
        self.assertIn("sem fecho", loop.resumo(contiguo))
        plano = loop.medir(idx_de([(3.0, "He sat down."), (10.0, FILL)]), {"u_start": "u0000", "u_end": "u0001"})
        self.assertEqual((plano["tipo"], plano["abre_s"]), ("nenhum", None))
        self.assertEqual(loop.resumo(plano), "sem abertura")

    def test_marcadores_em_ingles_promessa_misterio_numero_conflito(self):
        for txt, tipo in (("You won't believe what happened next.", "promessa"), ("The thing is, nobody knew why.", "promessa"),
                          ("Nobody knew the real reason.", "misterio"), ("He made 50 million dollars.", "numero"), ("It was good, but he never came back.", "conflito")):
            d = loop.medir(idx_de([(3.0, txt), (10.0, FILL)]), {"u_start": "u0000", "u_end": "u0001"})
            self.assertEqual(d["tipo"], tipo, txt)

    def test_final_aberto_e_informativo(self):
        idx = idx_de([(2.0, Q), (10.0, FILL), (5.0, PAY), (4.0, "And you know what the next one was?")])
        d = loop.medir(idx, momento([parte("hook", 0), parte("setup", 1), parte("payoff", 2, 3)]))
        self.assertTrue(d["final_aberto"])
        self.assertTrue(d["fecha_dentro"])

    def test_limites_configuraveis(self):
        idx = idx_de([(3.0, "He walked into the room."), (4.0, FILL), (3.0, Q), (10.0, FILL), (5.0, PAY)])
        m = momento([parte("hook", 0), parte("setup", 1, 3), parte("payoff", 4)])
        self.assertFalse(loop.medir(idx, m)["abre_ok"])
        self.assertTrue(loop.medir(idx, m, {"loop_abre_max_s": 10.0})["abre_ok"])  # abre sub-unidade = 9.6s
        self.assertEqual(loop.medir(idx, m, {"loop_vao_max_s": 10.0})["vao_lado"], "longo")

    # ── Elicitação 2026-12-22, passo 1: fecha honesto + spoiler textual + caveat ──

    def test_spoiler_textual_hook_repete_payoff_longe(self):
        idx = idx_de([(3.0, PAY), (4.0, FILL), (4.0, FILL), (4.0, FILL), (4.0, FILL), (4.0, FILL), (5.0, PAY)])
        d = loop.medir(idx, momento([parte("hook", 0), parte("setup", 1, 5), parte("payoff", 6)]))
        self.assertTrue(d["spoiler"])

    def test_spoiler_sem_payoff_e_nao_medido(self):
        d = loop.medir(idx_de([(3.0, Q), (10.0, FILL)]), {"u_start": "u0000", "u_end": "u0001"})
        self.assertIsNone(d["spoiler"])

    def test_spoiler_nao_marca_loop_curto_legitimo(self):
        idx = idx_de([(2.0, Q), (3.0, FILL), (3.0, FILL), (5.0, PAY)])
        d = loop.medir(idx, momento([parte("hook", 0), parte("setup", 1, 2), parte("payoff", 3)]))
        self.assertFalse(d["spoiler"])

    def test_fecho_marcador_so_dentro_do_payoff(self):
        # "Turns out" no setup NÃO fecha: o fecho marcador só conta dentro do payoff.
        idx = idx_de([(2.0, Q), (6.0, "Turns out the gym opened at four in the morning."), (6.0, FILL), (5.0, PAY)])
        d = loop.medir(idx, momento([parte("hook", 0), parte("setup", 1, 2), parte("payoff", 3)]))
        self.assertEqual(d["fecha_tipo"], "marcador")
        self.assertEqual(d["fecha_s"], 14.0)  # marcador no token 0 da unidade do payoff -> início dela

    def test_fecho_estrutural_payoff_rotulado(self):
        idx = idx_de([(2.0, Q), (6.0, FILL), (5.0, "He opened the door and saw the empty room.")])
        d = loop.medir(idx, momento([parte("hook", 0), parte("setup", 1), parte("payoff", 2)]))
        self.assertTrue(d["fecha_dentro"])
        self.assertEqual(d["fecha_tipo"], "payoff")
        self.assertIn("→payoff", loop.resumo(d))

    # ── Elicitação 2026-12-22, passo 2: tempo sub-unidade ──

    def test_subunidade_pergunta_no_fim_da_unidade_longa(self):
        # Unidade de 12s (típica de caption de plataforma) com a pergunta só no fim:
        # abre_s tem de refletir a posição do marcador, não o início da unidade.
        longa = ("He kept talking about the old days and the weather and nothing else "
                 "for a long while and finally why did he quit")
        idx = idx_de([(12.0, longa + "?"), (10.0, FILL), (5.0, PAY)])
        d = loop.medir(idx, momento([parte("hook", 0), parte("setup", 1), parte("payoff", 2)]))
        self.assertGreaterEqual(d["abre_s"], 8.0)
        self.assertFalse(d["abre_ok"])

    def test_mesma_unidade_pergunta_e_resposta_fecha(self):
        # ? e marcador de fecho ("Turns out") na MESMA unidade longa: fecha dentro dela,
        # com vão sub-unidade (o índice antigo exigia fecho em unidade posterior).
        idx = idx_de([(10.0, "So what happened? Turns out he just walked out the door."), (10.0, FILL)])
        d = loop.medir(idx, {"u_start": "u0000", "u_end": "u0001"})
        self.assertTrue(d["fecha_dentro"])
        self.assertIsNotNone(d["vao_s"])
        self.assertLess(d["vao_s"], 10.0)

    # ── Elicitação 2026-12-22, passo 3: marcadores podados/ampliados + guardas ──

    def test_numero_ano_sozinho_nao_abre(self):
        d = loop.medir(idx_de([(3.0, "Back in 2019 he was training every day."), (10.0, FILL)]),
                       {"u_start": "u0000", "u_end": "u0001"})
        self.assertNotEqual(d["tipo"], "numero")

    def test_you_know_what_filler_nao_e_promessa(self):
        d = loop.medir(idx_de([(3.0, "You know what I mean, it was a long winter."), (10.0, FILL)]),
                       {"u_start": "u0000", "u_end": "u0001"})
        self.assertEqual(d["tipo"], "nenhum")

    def test_numero_por_extenso_abre(self):
        d = loop.medir(idx_de([(3.0, "He won two million dollars that night."), (10.0, FILL)]),
                       {"u_start": "u0000", "u_end": "u0001"})
        self.assertEqual(d["tipo"], "numero")

    def test_watch_what_sem_interrogacao_abre(self):
        d = loop.medir(idx_de([(3.0, "Watch what he does when the bell rings."), (10.0, FILL)]),
                       {"u_start": "u0000", "u_end": "u0001"})
        self.assertEqual(d["tipo"], "promessa")

    def test_wh_sem_interrogacao_abre(self):
        d = loop.medir(idx_de([(3.0, "Everybody asked why did he quit that day."), (10.0, FILL)]),
                       {"u_start": "u0000", "u_end": "u0001"})
        self.assertEqual(d["tipo"], "promessa")

    def test_conflito_fora_do_inicio_nao_abre(self):
        unid = [(3.0, FILL)] * 5 + [(3.0, "It was good, but he never came back.")]
        d = loop.medir(idx_de(unid), {"u_start": "u0000", "u_end": "u0005"})
        self.assertEqual(d["tipo"], "nenhum")

    def test_conflito_idioma_but_also_nao_abre(self):
        d = loop.medir(idx_de([(3.0, "He was tired but also hungry that day."), (10.0, FILL)]),
                       {"u_start": "u0000", "u_end": "u0001"})
        self.assertEqual(d["tipo"], "nenhum")

    def test_conflito_abre_ok_nao_medido(self):
        d = loop.medir(idx_de([(3.0, "It was good, but he never came back."), (10.0, FILL)]),
                       {"u_start": "u0000", "u_end": "u0001"})
        self.assertEqual(d["tipo"], "conflito")
        self.assertIsNone(d["abre_ok"])  # contraste fraco: sem veredito de tempo

    def test_aninhado_numero_e_sem_fecho(self):
        idx = idx_de([(2.0, Q), (6.0, "He had just earned 50 million dollars that week."), (8.0, FILL)])
        d = loop.medir(idx, {"u_start": "u0000", "u_end": "u0002"})
        self.assertTrue(d["aninhado"])
        self.assertFalse(d["fecha_dentro"])

    def test_final_aberto_truncado_sem_pontuacao(self):
        idx = idx_de([(2.0, Q), (10.0, FILL), (5.0, PAY), (4.0, "But then he opened the door and saw")])
        d = loop.medir(idx, momento([parte("hook", 0), parte("setup", 1), parte("payoff", 2, 3)]))
        self.assertTrue(d["final_aberto"])

    # ── PRD banda curta, RF6: score honesto + vão proporcional (nunca gate) ──

    def test_score_marcador_um_payoff_meio_sem_fecho_e_spoiler_zero(self):
        marcado = loop.medir(idx_de([(2.0, Q), (6.0, FILL), (5.0, PAY)]), momento([parte("hook", 0), parte("setup", 1), parte("payoff", 2)]))
        self.assertEqual(marcado["fecha_tipo"], "marcador")
        self.assertEqual(marcado["score"], 1.0)
        estrutural = loop.medir(idx_de([(2.0, Q), (6.0, FILL), (5.0, "He opened the door and saw the empty room.")]),
                                momento([parte("hook", 0), parte("setup", 1), parte("payoff", 2)]))
        self.assertEqual(estrutural["fecha_tipo"], "payoff")
        self.assertEqual(estrutural["score"], 0.5)
        aberto = loop.medir(idx_de([(3.0, Q), (10.0, FILL)]), {"u_start": "u0000", "u_end": "u0001"})
        self.assertEqual(aberto["score"], 0.0)
        sp = loop.medir(idx_de([(3.0, PAY), (4.0, FILL), (5.0, PAY)]), momento([parte("hook", 0), parte("setup", 1), parte("payoff", 2)]))
        self.assertTrue(sp["spoiler"])
        self.assertEqual(sp["score"], 0.0)

    def test_vao_min_efetivo_proporcional_em_clipe_curto(self):
        d = loop.medir(idx_de([(2.0, Q), (7.0, FILL), (5.0, PAY)]), momento([parte("hook", 0), parte("setup", 1), parte("payoff", 2)]))
        self.assertEqual(d["vao_min_efetivo_s"], round(0.35 * 14.0, 1))     # clip de 14s: min(8, 0,35*14)
        self.assertLess(d["vao_min_efetivo_s"], 8.0)
        self.assertGreaterEqual(d["vao_s"], d["vao_min_efetivo_s"])
        self.assertTrue(d["vao_ok"])
        longo = loop.medir(idx_de([(2.0, Q), (20.0, FILL), (5.0, PAY)]), momento([parte("hook", 0), parte("setup", 1), parte("payoff", 2)]))
        self.assertEqual(longo["vao_min_efetivo_s"], 8.0)                   # dur>=~23s: volta o lim_considerado


class PaceHiTests(unittest.TestCase):
    """RF5b: pace_hi=250 efetivo SÓ via params/cfg do run; default global INTOCADO (290)."""

    def _idx_248wpm(self) -> UnitIndex:
        # ~248 WPM: 6,5s com 27 palavras
        txt = " ".join([f"word{i}" for i in range(27)])
        return idx_de([(6.5, txt)])
        # pragma: no cover

    def test_pace_hi_250_sobrado_248wpm(self):
        from factories.agents.swarm.agentes.retention import retention
        idx = self._idx_248wpm()
        m = {"u_start": "u0000", "u_end": "u0000"}
        com250 = retention(idx, m, None, {"pace_hi": 250})["components"]["pace"]
        padrao = retention(idx, m, None, None)["components"]["pace"]
        swarm = runner.load_graph()
        self.assertGreaterEqual(com250, 0.9)          # ~0,97 com pace_hi=250
        self.assertLess(padrao, 0.7)                  # ~0,58 com o default 290 (intocado)
        self.assertNotIn("pace_hi", swarm.get("params", {}).get("retention", {}),
                         "pace_hi=250 é param de piloto/campanha, nunca default global do swarm.json (blocker B1)")


class BrollTests(unittest.TestCase):
    """RF7: medida `broll` só-anota — conta âncoras do léxico DA CAMPANHA (gatilhos.yaml). Sem léxico = ausente."""

    def test_conta_ancoras_do_trecho_tocado(self):
        from factories.agents.swarm.agentes.medidas import broll
        idx = idx_de([(3.0, "He wore 16oz gloves that night."), (10.0, "Knocked me out cold in the ring.")])
        d = broll.medir(idx, {"u_start": "u0000", "u_end": "u0001"}, {"broll_lexico": ["16oz gloves", "knocked me out"]})
        self.assertEqual(d["hits"], 2)
        self.assertEqual(sorted(d["ancoras"]), ["16oz gloves", "knocked me out"])
        self.assertIn("2", broll.resumo(d))

    def test_sem_lexico_medida_ausente(self):
        from factories.agents.swarm.agentes.medidas import broll
        idx = idx_de([(3.0, "He wore 16oz gloves that night.")])
        self.assertIsNone(broll.medir(idx, {"u_start": "u0000", "u_end": "u0000"}, {}))
        self.assertIsNone(broll.medir(idx, {"u_start": "u0000", "u_end": "u0000"}, {"broll_lexico": []}))

    def test_default_continua_so_loop_e_registro_tem_broll(self):
        self.assertEqual(dm.resolve(None)["medidas"], ["loop"])
        self.assertIn("broll", medidas.REGISTRO)

    def test_run_com_broll_grava_hits_e_sem_gatilhos_nada(self):
        idx = idx_de([(3.0, "He wore 16oz gloves that night."), (10.0, "Knocked me out cold.")])
        pool = {"candidates": [{"id": "m001", "moment": {"u_start": "u0000", "u_end": "u0001"}}]}
        caminhos = []
        def fake_carregar(caminho):
            caminhos.append(str(caminho))
            class G:
                broll_eventos = ["16oz gloves", "knocked me out"]
            return G()
        from unittest import mock
        with tempfile.TemporaryDirectory() as td:
            # campanha sintética mínima: só documento() importa (gatilhos.yaml carregado via mock)
            class FakeCamp:
                def documento(self, nome):
                    return Path(td) / nome
            ctx = Ctx(FakeCamp(), idx, "replay", replay.EPISODE, None, {}, router.load_routing(), {"dimensionamento": {"medidas": ["broll"]}}, inputs={"pool": pool})
            import factories.effects.api as fxapi
            with mock.patch.object(fxapi, "carregar_gatilhos", side_effect=fake_carregar):
                data = medidas.run(ctx)
        self.assertEqual(data["medidas"], ["broll"])
        self.assertEqual(data["por_momento"]["m001"]["broll"]["hits"], 2)
        self.assertTrue(any(p.endswith("gatilhos.yaml") for p in caminhos))


    def test_moments_md_expoe_coluna_broll(self):
        ms = [_m(1, 8, 10, 40)]
        ms[0]["flags"]["medidas"] = {"broll": {"hits": 2, "ancoras": ["16oz gloves", "knocked me out"]}}
        md = moments_md.render({"ep1": {"moments": {"moments": ms}, "pool": None, "nota_metrics": {}, "model": "m", "health": None}}, "camp", {"ep1": "r1"})
        cab = next(l for l in md.splitlines() if l.startswith("| # |"))
        self.assertIn("| broll |", cab)                        # coluna genérica por medida presente (sem refactor)
        l1 = next(l for l in md.splitlines() if "| m001 |" in l)
        self.assertIn("16oz gloves", l1)


class LoopDesempateTests(unittest.TestCase):
    """RF6: loop é o 2º desempate (após retention, antes de reacao/heat) — sem medidas a ordem é a de sempre."""

    def test_loop_desempata_entre_nota_e_retention_iguais(self):
        def mk(i, nota_v, ret, loop_score, exc=0.0):
            c = {"id": i, "nota": nota_v, "retention": {"score": ret}, "heat": 0.0,
                 "sinais": {"excitacao_max": exc}}
            if loop_score is not None:
                c["medidas"] = {"loop": {"score": loop_score}}
            return c
        xs = [mk("b", 8.0, 0.5, 0.5), mk("a", 8.0, 0.5, 1.0)]
        self.assertEqual([c["id"] for c in nota.ordenar(xs, ["retention", "loop", "reacao", "heat"])], ["a", "b"])
        # RF9: loop alto NÃO remove nem reserva ninguém
        self.assertEqual(len(xs), 2)

    def test_sem_medidas_a_ordem_eh_a_de_sempre(self):
        xs = [{"id": "a", "nota": 7.0, "retention": {"score": 0.5}, "heat": 0.1},
              {"id": "b", "nota": None, "retention": {"score": 0.9}, "heat": 0.9},
              {"id": "c", "nota": 9.0, "retention": {"score": 0.2}, "heat": 0.0},
              {"id": "d", "nota": 7.0, "retention": {"score": 0.8}, "heat": 0.0},
              {"id": "e", "nota": 7.0, "retention": {"score": 0.8}, "heat": 0.5},
              {"id": "f", "nota": None, "retention": {"score": 0.1}, "heat": 0.0}]
        self.assertEqual([c["id"] for c in nota.ordenar(xs, ["retention", "loop", "reacao", "heat"])],
                         [c["id"] for c in nota.ordenar(xs, ["retention", "heat"])])


class DocstringsMedidasTests(unittest.TestCase):
    """Item 3 pós-auditoria: a docstring não pode negar o desempate que o código já faz."""

    def test_loop_docstring_reflete_desempate(self):
        self.assertNotIn("nunca filtra nem reordena", loop.__doc__)
        self.assertIn("desempate", loop.__doc__)
        self.assertIn("nunca filtra nem remove", loop.__doc__)

    def test_medidas_docstring_reflete_desempate(self):
        self.assertNotIn("nada filtra nem reordena", medidas.__doc__)
        self.assertNotIn("a nota só LÊ", medidas.__doc__)
        self.assertIn("desempate", medidas.__doc__)


class LoopSinteticoCont(unittest.TestCase):
    def test_resumo_sem_vereditos_de_limiar_e_frase_caveat(self):
        idx = idx_de([(3.0, "He walked into the room."), (4.0, FILL), (3.0, Q), (10.0, FILL), (5.0, PAY)])
        d = loop.medir(idx, momento([parte("hook", 0), parte("setup", 1, 3), parte("payoff", 4)]))
        r = loop.resumo(d)
        self.assertNotIn("abre tarde", r)
        self.assertNotIn("vão", r)
        self.assertIn("proxy estrutural por regex", loop.FRASE_NOTA)


# Regenerado em 2026-12-22 (elicitação passos 1-3): guarda de spoiler do pool vira TEXTUAL (sai a
# distância ≤3 unidades), então o conjunto muda (voltam m370/m783/m809; saem m016/m266/m624/m893);
# tempos sub-unidade por token; resumo sem vereditos de limiar, com "→payoff"; marcadores podados
# (ano solto, "you know what" filler) e ampliados (wh sem "?", "watch what…", número por extenso) e
# `conflito` restrito às unidades iniciais — por isso m096/m426/m522/m697 viram "sem abertura".
# Só rodar de novo se pool ou loop mudarem.
GOLDEN_LOOP = {
    "m030": "9s→29s pergunta →payoff", "m064": "3s→? promessa · sem fecho · aninhado",
    "m096": "sem abertura", "m101": "2s→12s promessa →payoff",
    "m129": "8s→32s pergunta →payoff · aninhado", "m174": "4s→21s pergunta →payoff · aninhado",
    "m370": "22s→49s pergunta →payoff · aninhado", "m389": "16s→? promessa · sem fecho · aninhado",
    "m413": "16s→28s pergunta →payoff", "m426": "sem abertura",
    "m522": "sem abertura", "m660": "11s→72s pergunta →payoff · aninhado",
    "m667": "4s→? pergunta · sem fecho · aninhado", "m697": "sem abertura",
    "m699": "9s→? conflito · sem fecho", "m701": "1s→? pergunta · sem fecho",
    "m708": "7s→? pergunta · sem fecho · aninhado", "m752": "21s→? promessa · sem fecho · final aberto",
    "m782": "9s→68s misterio →payoff · SPOILER · aninhado", "m783": "0s→6s pergunta →payoff · final aberto",
    "m809": "10s→19s pergunta →payoff", "m997": "3s→35s pergunta · aninhado",
}


class FaseEGolden(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = replay.load()
        cls.idx = UnitIndex.from_doc(cls.fx["units"])
        cls.pool = _pool_doc()

    def _ctx(self, td, params_extra=None, **inputs):
        c = replay._campaign(Path(td), self.fx)
        p = {**replay._params(runner.load_graph(), "nota", c), **(params_extra or {})}
        return c, Ctx(c, self.idx, "replay", replay.EPISODE, None, replay._catalog({"llm": {("x", MODELO): 1}}), router.load_routing(), p, inputs=inputs)

    # Lê a biblioteca legada de assets (content/assets), dado local não versionado: em checkout limpo (CI) é pulado.
    @unittest.skipUnless(ASSETS_ROOT.is_dir(), "assets locais ausentes (content/assets)")
    def test_golden_loop_no_replay_do_benavidez(self):
        got = {c["id"]: loop.resumo(loop.medir(self.idx, c["moment"])) for c in self.pool["candidates"]}
        self.assertEqual(got, GOLDEN_LOOP)

    def test_fase_roda_as_medidas_listadas_e_grava_por_id(self):
        with tempfile.TemporaryDirectory() as td:
            _, ctx = self._ctx(td, pool=self.pool)
            data = medidas.run(ctx)
        self.assertEqual(data["medidas"], ["loop"])
        self.assertEqual(set(data["por_momento"]), {c["id"] for c in self.pool["candidates"]})
        self.assertEqual(data["_files"]["medidas.json"]["por_momento"], data["por_momento"])
        self.assertEqual(data["limites"], {"loop_abre_max_s": 5.0, "loop_vao_min_s": 8.0, "loop_vao_max_s": 40.0})

    def test_medidas_vazio_nao_mede_nada(self):
        with tempfile.TemporaryDirectory() as td:
            c = replay._campaign(Path(td), self.fx)
            p = replay._params(runner.load_graph(), "nota", c)
            p["dimensionamento"] = dm.resolve(p["dimensionamento"], {"medidas": "nenhuma"})
            data = medidas.run(Ctx(c, self.idx, "replay", replay.EPISODE, None, {}, {}, p, inputs={"pool": self.pool}))
        self.assertEqual((data["medidas"], data["por_momento"]), ([], {}))


def _legado_candidate_text(ctx, c):
    """Cópia CONGELADA de `nota.candidate_text` de antes das medidas: referência da prova byte a byte.

    DESVIO (PRD swarm-banda-curta, RF5a): esta cópia passou a espelhar `nota.candidate_text` ATUAL
    (detail/title/context_missing quando presentes), então já NÃO prova byte a byte contra `origin/main`
    para candidatos reais (todos trazem detail). Serve só como espelho comportamental; os testes
    dedicados em CandidateTextNovoTests provam a ausência condicional e devem ser lidos com `NotIn("ritmo")`."""
    m, idx = c["moment"], ctx.idx
    r = c.get("retention") or {}
    hk = (m.get("flags") or {}).get("gancho") or {}
    L = [f"## {c['id']} | origem {c.get('origem', '-')} | categoria {m.get('category', '-')}",
         f"medidas do código (não discuta segundos): duração {m.get('dur', m['end'] - m['start']):.0f}s | gancho {hk.get('hook_s', '?')}s{' (' + hk['aviso'] + ')' if hk.get('aviso') else ''} | "
         f"retenção {r.get('score', '?')} (componentes {r.get('components', {})}) | heat do YouTube {c.get('heat') if c.get('heat') is not None else 'sem dado'}",
         f"hook: «{m['hook']}»", f"texto de tela: {' / '.join(m.get('overlay') or []) or '-'}",
         f"origem do momento: {m.get('reason', '')}"]
    det = r.get("detail") or {}
    if det.get("wpm") is not None and det.get("maior_pausa_s") is not None:
        L[1] += f" | ritmo {float(det['wpm']):.0f} WPM (maior pausa {float(det['maior_pausa_s']):.2f}s)"
    if m.get("title"):
        L.append(f"título: {m['title']}")
    if m.get("context_missing"):
        L.append(f"contexto que falta (ficha): {m['context_missing']}")
    pg = c.get("pregate") or {}
    if pg.get("acoes"):
        L.append("o pré-portão de código JÁ consertou: " + "; ".join(f"{a['achado']}: {a['acao']}" for a in pg["acoes"]))
    if pg.get("anotacoes"):
        L.append("anotações do pré-portão (sem conserto automático; são INFORMAÇÃO): " + "; ".join(f"{a['code']}" + (f" em {a['uid']}" if a.get("uid") else "") + f" ({a['detalhe'][:80]})" for a in pg["anotacoes"]))
    i = idx.pos[m["u_start"]]
    L.append("contexto ANTERIOR à história (o espectador NÃO ouve):")
    L += [f"  [{u.uid}] {u.text}" for u in idx.units[max(i - 3, 0):i]]
    L += ["ROTEIRO (ordem de reprodução):"] + [f"  {s}" for s in script_lines(idx, m, tags=evidence.tags(idx, ctx.c, ctx.episode))]
    return "\n".join(L)


class Gravador(TransporteNota):
    """TransporteNota que guarda system e user de cada chamada."""
    def __init__(self):
        super().__init__()
        self.systems, self.users = [], []

    def complete_chain(self, models, **kw):
        self.systems.append(kw["system"])
        self.users.append(kw["user"])
        return super().complete_chain(models, **kw)


class SemMedidasIdentico(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = replay.load()
        cls.idx = UnitIndex.from_doc(cls.fx["units"])
        cls.pool = _pool_doc()
        cls.por = {c["id"]: {"loop": loop.medir(cls.idx, c["moment"])} for c in cls.pool["candidates"]}

    def _nota(self, com_medidas=True, **extra):
        cl = Gravador()
        with tempfile.TemporaryDirectory() as td:
            c = replay._campaign(Path(td), self.fx)
            p = replay._params(runner.load_graph(), "nota", c)
            if not com_medidas:                                            # sem medidas = dimensionamento desligado (a nota não recebe mais input `medidas`)
                p["dimensionamento"] = dm.resolve(p["dimensionamento"], {"medidas": "nenhuma"})
            ctx = Ctx(c, self.idx, "replay", replay.EPISODE, cl, replay._catalog({"llm": {("x", MODELO): 1}}), router.load_routing(), p,
                      inputs={"episode_map": self.fx["episode_map"], "pool": self.pool, **extra})
            legado = [_legado_candidate_text(ctx, cd) for cd in self.pool["candidates"]]
            doc = nota.run(ctx)
        return doc, cl, legado

    def test_candidate_text_sem_medidas_e_byte_a_byte_o_de_antes(self):
        _, _, legado = self._nota()
        with tempfile.TemporaryDirectory() as td:
            c = replay._campaign(Path(td), self.fx)
            ctx = Ctx(c, self.idx, "replay", replay.EPISODE, None, {}, router.load_routing(), {})
            novo = [nota.candidate_text(ctx, cd) for cd in self.pool["candidates"]]
        self.assertEqual(novo, legado)

    def test_nota_sem_medidas_sai_identica_a_si_mesma(self):
        a, ca, _ = self._nota(com_medidas=False)
        b, cb, _ = self._nota(com_medidas=False)
        for k in ("candidates", "metrics", "n_candidatos", "status"):
            if k != "metrics":
                self.assertEqual(a[k], b[k], k)
        self.assertEqual((sorted(ca.systems), sorted(ca.users)), (sorted(cb.systems), sorted(cb.users)))      # lotes em paralelo: ordem de chegada varia
        self.assertNotIn("{MEDIDAS}", ca.systems[0])
        self.assertNotIn("spoiler", ca.systems[0].lower())

    def test_com_medidas_uma_linha_por_momento_e_frase_na_ancora_sem_mudar_a_nota(self):
        a, ca, _ = self._nota(com_medidas=False)
        b, cb, _ = self._nota()                                    # medidas computadas dentro da nota (default loop)
        self.assertEqual([(x["id"], x["nota"]) for x in a["candidates"]], [(x["id"], x["nota"]) for x in b["candidates"]])     # nada reordena nem filtra
        # RF6 (PRD banda curta): o score do loop viaja no item p/ desempate — mas continua FORA do `moment`
        # (a nota é a dona do medidas.json, via _files; moments_md deriva as flags do item, não de input próprio).
        self.assertEqual(b["candidates"][0]["medidas"], self.por[b["candidates"][0]["id"]])     # cômputo interno = o que a fase produzia
        self.assertIn("medidas", b["candidates"][0])
        self.assertIn("score", b["candidates"][0]["medidas"]["loop"])
        self.assertNotIn("medidas", b["candidates"][0]["moment"])
        linhas = [l for u in cb.users for l in u.splitlines() if l.startswith("medidas: ")]
        self.assertEqual(len(linhas), len(self.pool["candidates"]))
        self.assertTrue(all(l.startswith("medidas: loop: ") for l in linhas))
        self.assertIn("proxy estrutural por regex", cb.systems[0])
        sem = [re.sub(r"^medidas: .*\n", "", u, flags=re.M) for u in cb.users]
        self.assertEqual(sorted(sem), sorted(ca.users))                                  # a única diferença no user é a linha `medidas:` (lotes em paralelo: ordem varia)
        self.assertEqual(cb.systems[0].replace(medidas.frase_nota({"x": {"loop": {}}}), ""), ca.systems[0])

    def test_prompt_nota_declara_o_placeholder(self):
        p = prompt_store.load("nota")
        self.assertIn("{MEDIDAS}", p.text)
        self.assertRegex(p.path.read_text(encoding="utf-8"), r"(?m)^inputs: .*\bMEDIDAS\b")

    def _docs(self, com):
        ms = [_m(1, 8, 10, 40), _m(2, 5, 50, 90)]
        if com:
            ms[0]["flags"]["medidas"] = {"loop": {**loop.medir(idx_de([(2.0, Q), (10.0, FILL), (5.0, PAY)]), momento([parte("hook", 0), parte("setup", 1), parte("payoff", 2)])), "spoiler": True}}
        return {"ep1": {"moments": {"moments": ms}, "pool": None, "nota_metrics": {}, "model": "m", "health": None}}

    def test_moments_md_sem_medidas_colunas_de_sempre(self):
        md = moments_md.render(self._docs(False), "camp", {"ep1": "r1"})
        cab = next(l for l in md.splitlines() if l.startswith("| # |"))
        self.assertEqual(cab, "| " + " | ".join(moments_md.COLUNAS) + " |")
        self.assertNotIn("Medidas do código", md)
        for l in md.splitlines():
            if re.match(r"^\| \d+ \|", l):
                self.assertEqual(len(l.strip().strip("|").split("|")), len(moments_md.COLUNAS))

    def test_moments_md_com_medidas_uma_coluna_por_medida(self):
        md = moments_md.render(self._docs(True), "camp", {"ep1": "r1"})
        cab = next(l for l in md.splitlines() if l.startswith("| # |"))
        self.assertEqual([x.strip() for x in cab.strip("|").split("|")],
                         list(moments_md.BASE_COLUNAS[:-1]) + ["loop", "origem"] + list(moments_md.PROMESSA_COLUNAS))
        l1 = next(l for l in md.splitlines() if "| m001 |" in l)
        l2 = next(l for l in md.splitlines() if "| m002 |" in l)
        self.assertIn("2s→", l1)  # abre sub-unidade (passo 2): "?" no token 7/8 da 1ª unidade de 2s
        self.assertIn("SPOILER", l1)
        self.assertEqual([x.strip() for x in l2.strip("|").split("|")][-2], moments_md.SEM)        # momento sem a medida: traço
        self.assertEqual([x.strip() for x in l1.strip("|").split("|")][1], "m001")                # ordem da nota intacta


class FimAFim(unittest.TestCase):
    def _rodar(self, graph=None, set_=None):
        t = tempfile.TemporaryDirectory(prefix="medidas-e2e-")
        self.addCleanup(t.cleanup)
        c, run, res = rodar_grafo(Path(t.name), graph, set_)
        self.assertIsNone(res["stopped"], res)
        md = moments_md.caminho(c).read_text(encoding="utf-8").replace(c.name, "CAMP")
        return c, run, md

    def test_grafo_sem_fase_medidas_e_medidas_nenhuma(self):
        self.assertNotIn("medidas", [p["id"] for p in _grafo()["phases"]])                 # sem fase própria: a nota computa
        _, run_vazio, md_vazio = self._rodar(set_={"medidas": "nenhuma"})
        _, run_com, md_com = self._rodar()
        self.assertFalse((run_vazio / "medidas.json").exists())                            # nenhuma: nada gravado
        self.assertTrue((run_com / "medidas.json").exists())                               # loop: gravado pela nota (_files)
        ids = lambda r: [m["id"] for m in read_json(r / "moments.json")["moments"]]       # noqa: E731
        self.assertEqual(ids(run_vazio), ids(run_com))                                     # as medidas não reordenam nada
        self.assertIn("| loop |", md_com)
        self.assertNotIn("| loop |", md_vazio)
        self.assertEqual(len([l for l in md_com.splitlines() if re.match(r"^\| \d+ \|", l)]), len(ids(run_com)))

    def test_set_dos_limites_chega_ao_medidas_json(self):
        _, run, _ = self._rodar(set_={"loop_abre_max_s": "2", "loop_vao_min_s": "5", "loop_vao_max_s": "30"})
        self.assertEqual(read_json(run / "medidas.json")["limites"], {"loop_abre_max_s": 2.0, "loop_vao_min_s": 5.0, "loop_vao_max_s": 30.0})
        self.assertEqual(read_json(run / "run.json")["dimensionamento"]["loop_vao_max_s"], 30.0)


class SetEEstimar(unittest.TestCase):
    def test_set_dos_limites_e_validacao(self):
        d = dm.resolve(None, dm.parse_set(["loop_abre_max_s=3", "loop_vao_max_s=30,5", "medidas=nenhuma"]))
        self.assertEqual((d["loop_abre_max_s"], d["loop_vao_max_s"], d["medidas"]), (3.0, 30.5, []))
        self.assertEqual(dm.resolve(None, dm.parse_set(["medidas=loop"]))["medidas"], ["loop"])
        for ruim in (["loop_vao_min_s=50"], ["loop_abre_max_s=abc"], ["loop_abre_max_s=0"], ["medidas=xpto"]):
            with self.assertRaises(SystemExit, msg=ruim):
                dm.resolve(None, dm.parse_set(ruim))

    def test_defaults_sao_hipoteses_documentadas(self):
        d = dm.resolve(None)
        self.assertEqual((d["medidas"], d["loop_abre_max_s"], d["loop_vao_min_s"], d["loop_vao_max_s"]), (["loop"], 5.0, 8.0, 40.0))
        self.assertIn("HIPÓTESE", Path(dm.__file__).read_text(encoding="utf-8"))

    def test_estimar_nao_muda_a_contagem_de_chamadas(self):
        fx = replay.load()
        with tempfile.TemporaryDirectory(prefix="med-est-") as td:
            c = replay._campaign(Path(td), fx)
            idx = UnitIndex.from_doc(fx["units"])
            g, r = runner.load_graph(), router.load_routing()
            com = dm.estimate(c, idx, replay.EPISODE, g, r, 0.0)
            sem = dm.estimate(c, idx, replay.EPISODE, g, r, 0.0, {"medidas": "nenhuma"})
        self.assertEqual([(f["fase"], f["chamadas"]) for f in com["fases"]], [(f["fase"], f["chamadas"]) for f in sem["fases"]])
        self.assertEqual(com["total"]["chamadas"], sem["total"]["chamadas"])
        self.assertNotIn("medidas", [f["fase"] for f in com["fases"]])


if __name__ == "__main__":
    unittest.main()
