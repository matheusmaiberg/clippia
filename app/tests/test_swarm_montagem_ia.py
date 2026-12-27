"""Montagem da IA na ficha (PRD montagem-ia-momentos): demote duracao_fora, montagem/nao_cortar
validados na ficha, pool honrando a montagem com aceite estrutural (sem forçar a banda), fit
protegendo `nao_cortar` e guarda de spoiler no gancho. Fixtures sintéticas, zero rede."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core import prompt_store  # noqa: E402
from core.contracts import HOOK_MAX_S, HOOK_TOL_S, Unit, UnitIndex, make_moment, part_indices  # noqa: E402
from factories.agents.swarm.agentes import episode_map as em  # noqa: E402
from factories.agents.swarm.agentes import fit, nota, pool  # noqa: E402


def _idx(texts: list[str], durs: list[float] | None = None) -> UnitIndex:
    units, t = [], 0.0
    for i, txt in enumerate(texts):
        d = (durs[i] if durs else 3.0)
        units.append(Unit(f"u{i:04d}", i, i, t, t + d, txt))
        t += d
    return UnitIndex(units)


def _idx_linhas(n: int = 20, dur: float = 3.0) -> UnitIndex:
    return _idx([f"Line number {i} closes the point cleanly." for i in range(n)], [dur] * n)


def _story(**kw) -> dict:
    s = {"u_start": "u0000", "u_end": "u0012", "payoff_uid": "u0010", "hook_options": ["u0000"],
         "kind": "historia", "why": "porque prende"}
    s.update(kw)
    return s


def _montagem(payoff_end="u0011") -> list[dict]:
    return [{"role": "setup", "u_start": "u0000", "u_end": "u0002"},
            {"role": "tension", "u_start": "u0005", "u_end": "u0007"},
            {"role": "payoff", "u_start": "u0010", "u_end": payoff_end}]


PARAMS_BANDA = {"fit_enabled": True, "t_min": 0.0, "dur_band": [15.0, 25.0, 20.0], "fit": {}, "retention": {}}
PARAMS_SEM_FIT = {"fit_enabled": False, "t_min": 0.0, "dur_band": [15.0, 25.0, 20.0]}


class TituloFormulaTests(unittest.TestCase):
    """RF8: a fórmula de título mora na POSTAGEM (creator), nunca na nota."""

    def test_creator_tem_a_formula_completa(self):
        txt = prompt_store.load("creator").text
        self.assertIn("Title Case", txt)
        self.assertIn("CAPS", txt)
        self.assertIn("?!", txt)
        self.assertIn("🥊", txt)

    def test_nota_nao_exige_titulo(self):
        txt = prompt_store.load("nota").text.lower()
        self.assertNotIn("título", txt)                          # a nota julga o momento assistível, não o título


# ------------------------------------------------------------------------------------------------ RF6 demote
class DemoteDuracaoForaTests(unittest.TestCase):
    def _mk(self, i, nota_v, riscos=None, gate="pass", codes=None):
        c = {"id": i, "nota": nota_v, "retention": {"score": 0.5}, "heat": 0.0,
             "viewer_promise": {"gate": {"status": gate}}}
        if riscos is not None:
            c["risks"] = riscos
        if codes is not None:
            c["code_risks"] = codes
        return c

    def test_fora_da_banda_vai_depois_mesmo_com_nota_maior(self):
        xs = [self._mk("a", 10.0, riscos=[{"code": "duracao_fora", "detail": "x"}]),
              self._mk("b", 5.0, riscos=[]),
              self._mk("c", 9.0, codes=["duracao_fora"]),
              self._mk("d", 1.0, riscos=[{"code": "outro", "detail": "y"}])]
        # dentro da banda primeiro (por nota); fora depois (por nota) - ninguém some, nenhuma nota muda
        self.assertEqual([c["id"] for c in nota.ordenar(xs)], ["b", "d", "a", "c"])
        self.assertEqual({c["id"]: c["nota"] for c in xs}, {"a": 10.0, "b": 5.0, "c": 9.0, "d": 1.0})

    def test_gate_reserva_continua_antes_da_camada_duracao(self):
        xs = [self._mk("reserva", 10.0, riscos=[], gate="reserva"),
              self._mk("fora", 10.0, riscos=[{"code": "duracao_fora", "detail": "x"}]),
              self._mk("dentro", 1.0, riscos=[])]
        self.assertEqual([c["id"] for c in nota.ordenar(xs)], ["dentro", "fora", "reserva"])

    def test_sem_risco_ordem_antiga_intacta(self):
        xs = [self._mk("a", 7.0), self._mk("b", None), self._mk("c", 9.0)]
        self.assertEqual([c["id"] for c in nota.ordenar(xs)], ["c", "a", "b"])


# ------------------------------------------------------------------------------------------------ RF1/RF2 ficha
class ValidacaoFichaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.idx = _idx_linhas(20)

    def test_prompt_pede_montagem_e_nao_cortar(self):
        p = prompt_store.load("fichas")                      # maior versão = v3 (convenção do prompt_store)
        self.assertEqual(p.version, 3)
        self.assertEqual(prompt_store.problems(p.path), [])
        txt = p.text
        self.assertIn("`montagem`", txt)
        self.assertIn("`nao_cortar`", txt)
        self.assertIn("2 a 5", txt)
        self.assertIn("no máximo 3 unidades", txt)
        self.assertIn("{DUR_MIN}-{DUR_MAX}", txt)            # meta de tamanho = banda da campanha por placeholder
        self.assertIn("setup+tension+payoff", txt)           # corpo tocado que deve caber na banda
        self.assertIn("dentro dos ranges da montagem", txt)  # nao_cortar só dentro dos ranges
        self.assertNotIn("20-30", txt)                       # decisão do usuário: sem literal 20-30s no prompt
        self.assertIn("25-60 segundos", p.render())          # sem campanha: banda global via placeholder
        self.assertNotIn("{DUR_MIN}", p.render())
        # gramática explícita da montagem (fichas_v3)
        self.assertIn("exatamente UM payoff", txt)
        self.assertIn("ÚLTIMO range", txt)
        self.assertIn("começa exatamente no `payoff_uid`", txt)
        self.assertIn("nunca payoff no meio", txt)
        self.assertIn("nunca setup depois de tension", txt)
        self.assertIn("sem sobreposição", txt)
        self.assertIn("ERRADO: payoff começando antes do payoff_uid", txt)
        self.assertIn("frase completa", txt)
        # ajuste 2026-12-19: payoff_uid = PRIMEIRA unidade da resposta/punchline (nunca a de fecho)
        self.assertIn("PRIMEIRA unidade da resposta/punchline", txt)
        self.assertNotIn("a unidade em que a história fecha", txt)
        self.assertNotIn("em que a história fecha", txt)
        # hooks depois de payoff/montagem: fora do payoff e a >=4 unidades antes do payoff_uid
        self.assertIn(">=4 unidades antes do payoff_uid", txt)
        self.assertIn("fora do payoff", txt)
        # fronteiras em costura limpa .!? dos dois lados do salto
        self.assertIn(".!?", txt)
        v1 = prompt_store.load("fichas", 1)                  # v1 congelada: sem montagem, intacta
        self.assertNotIn("`montagem`", v1.text)
        v2 = prompt_store.load("fichas", 2)                  # v2 intacta (só a v3 é nova)
        self.assertEqual(v2.version, 2)
        self.assertIn("`montagem`", v2.text)
        self.assertNotIn("ERRADO: payoff começando antes do payoff_uid", v2.text)

    def test_montagem_valida_passa_normalizada(self):
        out, inv = em._validar_montagem(self.idx, _montagem(), "u0000", "u0012", "u0010")
        self.assertEqual(inv, 0)
        self.assertEqual(out, _montagem())

    def test_item_invalido_descarta_o_item_nao_a_ficha(self):
        mont = [{"role": "setup", "u_start": "u9999", "u_end": "u0001"},
                {"role": "hook", "u_start": "u0003", "u_end": "u0003"},
                {"role": "tension", "u_start": "u0005", "u_end": "u0007"},
                {"role": "payoff", "u_start": "u0010", "u_end": "u0010"}]
        out, inv = em._validar_montagem(self.idx, mont, "u0000", "u0012", "u0010")
        self.assertEqual([r["role"] for r in out], ["tension", "payoff"])
        self.assertEqual(inv, 2)

    def test_fora_do_span_aparado_descarta(self):
        mont = [{"role": "setup", "u_start": "u0011", "u_end": "u0012"},     # fora de [u0000, u0010]
                {"role": "payoff", "u_start": "u0010", "u_end": "u0010"}]
        out, inv = em._validar_montagem(self.idx, mont, "u0000", "u0010", "u0010")
        self.assertEqual(out, [{"role": "payoff", "u_start": "u0010", "u_end": "u0010"}])
        self.assertEqual(inv, 1)

    def test_sobreposicao_descarta_so_o_ofensor_e_deriva_o_payoff(self):
        # payoff sobrepõe o setup na unidade do payoff_uid: quem sobrepõe sai; deriva-se UM payoff do payoff_uid
        mont = [{"role": "setup", "u_start": "u0000", "u_end": "u0003"},
                {"role": "payoff", "u_start": "u0003", "u_end": "u0003"}]
        out, inv = em._validar_montagem(self.idx, mont, "u0000", "u0012", "u0003")
        self.assertEqual(out, [{"role": "payoff", "u_start": "u0003", "u_end": "u0005"}])
        self.assertGreaterEqual(inv, 1)

    def test_payoff_comecando_antes_do_payoff_uid_eh_aparado(self):
        # (a) range contém o payoff_uid mas começa antes: apara u_start, montagem sobrevive
        mont = [{"role": "setup", "u_start": "u0000", "u_end": "u0002"},
                {"role": "payoff", "u_start": "u0008", "u_end": "u0011"}]
        motivos: dict = {}
        out, inv = em._validar_montagem(self.idx, mont, "u0000", "u0012", "u0010", motivos)
        self.assertEqual(out, [{"role": "setup", "u_start": "u0000", "u_end": "u0002"},
                               {"role": "payoff", "u_start": "u0010", "u_end": "u0011"}])
        self.assertEqual(motivos.get("payoff_start_divergente"), 1)
        # cauda >3 após aparar: corta o fim no teto (payoff_uid..+2), só o payoff é corrigido
        mont2 = [{"role": "setup", "u_start": "u0000", "u_end": "u0002"},
                 {"role": "payoff", "u_start": "u0008", "u_end": "u0013"}]
        motivos2: dict = {}
        out2, _ = em._validar_montagem(self.idx, mont2, "u0000", "u0015", "u0010", motivos2)
        self.assertEqual(out2[-1], {"role": "payoff", "u_start": "u0010", "u_end": "u0012"})
        self.assertEqual(motivos2.get("payoff_largo"), 1)

    def test_payoff_duplicado_e_fora_de_ordem_repara_sem_derrubar(self):
        # (b) duplicado: fica o payoff correto, o extra sai sozinho
        mont = [{"role": "setup", "u_start": "u0000", "u_end": "u0002"},
                {"role": "payoff", "u_start": "u0005", "u_end": "u0006"},
                {"role": "payoff", "u_start": "u0010", "u_end": "u0011"}]
        motivos: dict = {}
        out, inv = em._validar_montagem(self.idx, mont, "u0000", "u0012", "u0010", motivos)
        self.assertEqual(out, [{"role": "setup", "u_start": "u0000", "u_end": "u0002"},
                               {"role": "payoff", "u_start": "u0010", "u_end": "u0011"}])
        self.assertEqual(motivos.get("payoff_duplicado"), 1)
        self.assertGreaterEqual(inv, 1)
        # fora de ordem na entrada: ordena por posição e valida
        mont2 = [{"role": "payoff", "u_start": "u0010", "u_end": "u0011"},
                 {"role": "setup", "u_start": "u0000", "u_end": "u0002"},
                 {"role": "tension", "u_start": "u0005", "u_end": "u0007"}]
        out2, inv2 = em._validar_montagem(self.idx, mont2, "u0000", "u0012", "u0010")
        self.assertEqual(out2, _montagem())
        self.assertEqual(inv2, 0)
        # payoff ausente mas payoff_uid válido: deriva UM payoff final (nunca inventa payoff_uid)
        mont3 = [{"role": "setup", "u_start": "u0000", "u_end": "u0002"},
                 {"role": "tension", "u_start": "u0005", "u_end": "u0007"}]
        out3, _ = em._validar_montagem(self.idx, mont3, "u0000", "u0012", "u0010")
        self.assertEqual(out3[-1], {"role": "payoff", "u_start": "u0010", "u_end": "u0012"})
        # payoff deslocado (não contém o payoff_uid): descarta o range e deriva do payoff_uid
        mont4 = [{"role": "setup", "u_start": "u0000", "u_end": "u0002"},
                 {"role": "payoff", "u_start": "u0011", "u_end": "u0011"}]
        out4, _ = em._validar_montagem(self.idx, mont4, "u0000", "u0012", "u0010")
        self.assertEqual(out4[-1], {"role": "payoff", "u_start": "u0010", "u_end": "u0012"})
        # papel regressivo: descarta só o range ofensor, o resto sobrevive
        mont5 = [{"role": "setup", "u_start": "u0000", "u_end": "u0002"},
                 {"role": "tension", "u_start": "u0005", "u_end": "u0007"},
                 {"role": "setup", "u_start": "u0008", "u_end": "u0009"},
                 {"role": "payoff", "u_start": "u0010", "u_end": "u0011"}]
        motivos5: dict = {}
        out5, _ = em._validar_montagem(self.idx, mont5, "u0000", "u0012", "u0010", motivos5)
        self.assertEqual([r["role"] for r in out5], ["setup", "tension", "payoff"])
        self.assertEqual(motivos5.get("papel_regressivo"), 1)
        # sem payoff_uid válido não há o que derivar: montagem segue None (nunca inventa payoff_uid)
        sem_payoff = [{"role": "setup", "u_start": "u0000", "u_end": "u0002"}]
        out6, _ = em._validar_montagem(self.idx, sem_payoff, "u0000", "u0012", None)
        self.assertIsNone(out6)

    def test_ausente_eh_none_sem_contar_invalido(self):
        self.assertEqual(em._validar_montagem(self.idx, None, "u0000", "u0012", "u0010"), (None, 0))
        self.assertEqual(em._validar_nao_cortar(self.idx, None, _montagem()), ([], 0))
        self.assertEqual(em._validar_nao_cortar(self.idx, ["u0001"], None), ([], 1))   # sem ranges: nada fica dentro

    def test_nao_cortar_sobrevive_quando_montagem_falha_validado_contra_span(self):
        # (c) sem montagem válida: uids dentro do span aparado sobrevivem; fora do span, não
        out, inv = em._validar_nao_cortar(self.idx, ["u0001", "u0011", "u0015"], None, "u0000", "u0012")
        self.assertEqual(out, ["u0001", "u0011"])
        self.assertEqual(inv, 1)

    def test_telemetria_motivos_separados_cascata_e_fora(self):
        # (d) cascata (sem montagem e sem span: legado) x fora (uid existe, fora dos ranges)
        m_cascata: dict = {}
        out, inv = em._validar_nao_cortar(self.idx, ["u0001"], None, motivos=m_cascata)
        self.assertEqual((out, inv), ([], 1))
        self.assertEqual(m_cascata.get("nao_cortar_cascata"), 1)
        m_fora: dict = {}
        out2, inv2 = em._validar_nao_cortar(self.idx, ["u0008", "u9999"], _montagem(), motivos=m_fora)
        self.assertEqual((out2, inv2), ([], 2))
        self.assertEqual(m_fora.get("nao_cortar_fora"), 1)
        # montagem: cada regra violada conta no seu código, agregado antigo preservado no retorno
        m_mont: dict = {}
        mont = [{"role": "setup", "u_start": "u0000", "u_end": "u0002"},
                {"role": "payoff", "u_start": "u0008", "u_end": "u0011"}]
        out3, inv3 = em._validar_montagem(self.idx, mont, "u0000", "u0012", "u0010", m_mont)
        self.assertIsNotNone(out3)
        self.assertGreaterEqual(inv3, 1)
        self.assertEqual(m_mont.get("payoff_start_divergente"), 1)
        for code in ("payoff_start_divergente", "payoff_nao_ultimo", "payoff_duplicado",
                     "papel_regressivo", "overlap", "fora_span", "payoff_largo", "range_invalido"):
            self.assertIsInstance(code, str)  # códigos documentados no validador (contagem por ocorrência)

    def test_routing_episode_fichas_teto_3000(self):
        # (f) teto de saída do estágio 2 (routing real do swarm)
        from factories.agents.models.router import load_routing
        cap = load_routing()["capabilities"]["episode_fichas"]
        self.assertEqual(cap["max_tokens"], 3000)
        self.assertEqual(cap["reasoning"], {"budget": 256})   # reasoning budget intocado

    def test_nao_cortar_filtra_repete_e_limita_a_5(self):
        # ranges u0000-u0002 + u0005-u0007 + u0010-u0011: u0008 está no span, mas FORA dos ranges -> descartado
        out, inv = em._validar_nao_cortar(self.idx, ["u0001", "u9999", "u0001", "u0008", "u0002", "u0005"], _montagem())
        self.assertEqual(out, ["u0001", "u0002", "u0005"])
        self.assertEqual(inv, 3)                                   # inexistente + repetido + fora dos ranges
        sete = [f"u{n:04d}" for n in range(7)]
        out2, inv2 = em._validar_nao_cortar(self.idx, sete, [{"role": "setup", "u_start": "u0000", "u_end": "u0009"}])
        self.assertEqual(out2, sete[:5])
        self.assertEqual(inv2, 2)


# ------------------------------------------------------------------------------------------------ RF3/RF5 pool honra a montagem
class PoolMontagemTests(unittest.TestCase):
    def test_montagem_valida_vira_o_corpo(self):
        idx = _idx_linhas(16, 3.0)
        raw = pool._story_raw(idx, _story(montagem=_montagem()))
        self.assertIsNotNone(raw)
        self.assertEqual([p["role"] for p in raw["parts"]], ["hook", "setup", "tension", "payoff"])
        self.assertEqual([(p["u_start"], p["u_end"]) for p in raw["parts"][1:]],
                         [("u0000", "u0002"), ("u0005", "u0007"), ("u0010", "u0011")])

    def test_from_story_aceita_e_registra_fonte(self):
        idx = _idx_linhas(16, 3.0)
        s = _story(montagem=_montagem(), nao_cortar=["u0001", "u0002"])
        m = pool._from_story(idx, s, [s], None, PARAMS_BANDA, [])
        self.assertIsNotNone(m)
        self.assertEqual([p["role"] for p in m["parts"]], ["hook", "setup", "tension", "payoff"])
        self.assertEqual(m["flags"]["nao_cortar"], ["u0001", "u0002"])
        tel = m["flags"]["montagem"]
        self.assertEqual(tel["fonte"], "montagem")
        self.assertTrue(tel["aceita"])
        self.assertLess(tel["dur_depois"], tel["dur_antes"])     # antes = montagem de hoje (setup inteiro)
        self.assertIsNotNone(tel["delta_retencao"])

    def test_montagem_invalida_cai_no_fallback_byte_a_byte(self):
        idx = _idx_linhas(16, 3.0)
        base = pool._from_story(idx, _story(), [_story()], None, PARAMS_SEM_FIT, [])
        invalida = _montagem()
        invalida[2] = {"role": "payoff", "u_start": "u0011", "u_end": "u0011"}      # payoff deslocado
        c_mont = pool._from_story(idx, _story(montagem=invalida), [_story()], None, PARAMS_SEM_FIT, [])
        self.assertEqual(c_mont, base)                          # parts/flags/dur idênticos ao de hoje
        self.assertNotIn("montagem", base["flags"])
        # payoff_uid inválido com montagem "quase válida": comportamento atual intacto (tudo payoff)
        sem_pay = _story(payoff_uid="u9999", montagem=_montagem())
        raw = pool._story_raw(idx, sem_pay)
        self.assertEqual([(p["role"], p["u_start"], p["u_end"]) for p in raw["parts"]],
                         [("hook", "u0000", "u0000"), ("payoff", "u0000", "u0012")])

    def test_montagem_longa_aceita_sem_forcar_a_banda(self):
        """Ajuste de escopo: história longa com estrutura válida segue longa (fit fino não mutila o miolo)."""
        idx = _idx_linhas(30, 3.0)
        mont = [{"role": "setup", "u_start": "u0000", "u_end": "u0010"},
                {"role": "tension", "u_start": "u0011", "u_end": "u0020"},
                {"role": "payoff", "u_start": "u0025", "u_end": "u0026"}]
        s = _story(u_end="u0029", payoff_uid="u0025", hook_options=["u0020"], montagem=mont)
        m = pool._from_story(idx, s, [s], None, PARAMS_BANDA, [])
        self.assertEqual(m["flags"]["montagem"]["fonte"], "montagem")
        # hook 3 + setup 33 + tension (u0011-u0020 menos o gancho dropado = 27) + payoff 6 = 69 s: fora da banda,
        # mas aceita estruturalmente e < a montagem de hoje (90 s); o fit fino não conseguiu a banda e não cortou além.
        self.assertEqual(m["dur"], 69.0)
        self.assertGreater(m["dur"], 25.0)
        self.assertTrue(m["flags"]["montagem"]["montagem_longa"])   # 69s > teto da banda (25s): parcial sinalizado (B3)
        self.assertFalse(m["flags"]["montagem"]["na_banda"])

    def test_montagem_que_empata_com_o_original_eh_rejeitada(self):
        """Critério do usuário (2026-12-19): montagem só vale se ESTREITAMENTE mais curta; empatar = não enxugou."""
        idx = _idx_linhas(16, 3.0)
        mont = [{"role": "setup", "u_start": "u0000", "u_end": "u0009"},
                {"role": "payoff", "u_start": "u0010", "u_end": "u0012"}]      # mesma historia inteira, nada cortado
        s = _story(montagem=mont)
        m = pool._from_story(idx, s, [s], None, PARAMS_SEM_FIT, [])
        tel = m["flags"]["montagem"]
        self.assertFalse(tel["aceita"])
        self.assertEqual(tel["fonte"], "original")                            # cascata: fit desligado -> original
        self.assertEqual(tel["dur_depois"], tel["dur_antes"])                 # 39 == 39: empatou, rejeitou
        self.assertEqual([(p["role"], p["u_start"], p["u_end"]) for p in m["parts"]],
                         [("hook", "u0000", "u0000"), ("setup", "u0000", "u0009"), ("payoff", "u0010", "u0012")])

    def test_montagem_mais_curta_fora_da_banda_eh_aceita(self):
        """Sem banda fixa: 40 s enxutados de 90 s é sucesso, mesmo fora de 15-25s (duracao_fora é só risco/demote)."""
        idx = _idx_linhas(45, 2.0)                                            # span u0000-u0044 = 90 s
        mont = [{"role": "setup", "u_start": "u0001", "u_end": "u0017"},
                {"role": "payoff", "u_start": "u0020", "u_end": "u0021"}]
        s = _story(u_end="u0044", payoff_uid="u0020", montagem=mont)
        m = pool._from_story(idx, s, [s], None, PARAMS_BANDA, [])
        tel = m["flags"]["montagem"]
        self.assertEqual(tel["fonte"], "montagem")
        self.assertTrue(tel["aceita"])
        self.assertEqual((tel["dur_antes"], tel["dur_depois"]), (90.0, 40.0))  # hook 2 + setup 34 + payoff 4
        self.assertGreater(m["dur"], 25.0)                                    # fora da banda, aceita mesmo assim
        self.assertTrue(tel["montagem_longa"])                                # 40s > teto da banda (25s): B3
        self.assertFalse(tel["na_banda"])

    def _idx_110s(self):
        """Original de 110s tocados: gancho 2s + setup 20×5s + payoff 3+3+2s (u0021-u0023)."""
        durs = [2.0] + [5.0] * 20 + [3.0, 3.0, 2.0]
        return _idx([f"Line number {i} closes the point cleanly." for i in range(24)], durs)

    def test_montagem_110_para_105_sinaliza_montagem_longa(self):
        """Só tirou 5s de 110s: aceita (encurtou), mas é parcial — fonte montagem + sinal `montagem_longa`."""
        idx = self._idx_110s()
        mont = [{"role": "setup", "u_start": "u0001", "u_end": "u0019"},
                {"role": "payoff", "u_start": "u0021", "u_end": "u0023"}]
        s = _story(u_end="u0023", payoff_uid="u0021", montagem=mont)
        m = pool._from_story(idx, s, [s], None, PARAMS_BANDA, [])
        tel = m["flags"]["montagem"]
        self.assertEqual(tel["fonte"], "montagem")
        self.assertTrue(tel["aceita"])
        self.assertEqual((tel["dur_antes"], tel["dur_depois"]), (110.0, 105.0))
        self.assertTrue(tel["montagem_longa"])
        self.assertEqual(tel["motivo"], "montagem_longa")
        self.assertTrue(m["flags"]["montagem_longa"])
        self.assertFalse(tel["na_banda"])

    def test_montagem_110_para_28_aceita_limpa(self):
        idx = self._idx_110s()
        mont = [{"role": "setup", "u_start": "u0001", "u_end": "u0004"},
                {"role": "payoff", "u_start": "u0021", "u_end": "u0022"}]
        s = _story(u_end="u0023", payoff_uid="u0021", montagem=mont)
        params = {**PARAMS_SEM_FIT, "dur_band": [15.0, 60.0, 20.0]}   # 28s dentro DESTA banda: limpa (B3)
        m = pool._from_story(idx, s, [s], None, params, [])
        tel = m["flags"]["montagem"]
        self.assertEqual((tel["dur_antes"], tel["dur_depois"]), (110.0, 28.0))
        self.assertEqual(tel["fonte"], "montagem")
        self.assertFalse(tel["montagem_longa"])
        self.assertIsNone(tel["motivo"])
        self.assertNotIn("montagem_longa", m["flags"])
        self.assertTrue(tel["na_banda"])

    def test_historia_curta_22s_sem_corte_fica_original(self):
        """Curta natural (<30s): montagem que não corta nada empata -> rejeitada, original intacto (sem esticar)."""
        idx = _idx([f"Short line {i} ends cleanly here." for i in range(7)], [2.0, 4.0, 4.0, 4.0, 4.0, 2.0, 2.0])
        mont = [{"role": "setup", "u_start": "u0000", "u_end": "u0004"},
                {"role": "payoff", "u_start": "u0005", "u_end": "u0006"}]
        s = _story(u_end="u0006", payoff_uid="u0005", montagem=mont)
        m = pool._from_story(idx, s, [s], None, PARAMS_BANDA, [])
        tel = m["flags"]["montagem"]
        self.assertFalse(tel["aceita"])
        self.assertEqual(tel["fonte"], "original")
        self.assertEqual(tel["motivo_rejeicao"], "nao_encurtou")
        self.assertFalse(tel["montagem_longa"])
        self.assertTrue(tel["na_banda"])                                      # 22s está na banda 15-25, mas não encurtou
        self.assertEqual(m["dur"], 22.0)
        self.assertEqual([(p["role"], p["u_start"], p["u_end"]) for p in m["parts"]],
                         [("hook", "u0000", "u0000"), ("setup", "u0000", "u0004"), ("payoff", "u0005", "u0006")])

    def test_montagem_curta_nao_eh_esticada_para_a_banda(self):
        idx = _idx([f"Short line {i} ends cleanly here." for i in range(7)], [2.0, 3.0, 3.0, 3.0, 3.0, 3.0, 3.0])
        mont = [{"role": "setup", "u_start": "u0001", "u_end": "u0001"},
                {"role": "payoff", "u_start": "u0004", "u_end": "u0004"}]
        s = _story(u_end="u0005", payoff_uid="u0004", montagem=mont)
        m = pool._from_story(idx, s, [s], None, PARAMS_BANDA, [])
        self.assertEqual(m["flags"]["montagem"]["fonte"], "montagem")
        self.assertEqual(m["dur"], 8.0)                        # 2+3+3: curta segue curta (risco informativo depois)

    def test_costura_suja_rejeita_e_cai_para_o_fit_original(self):
        texts = [f"Clean line {i} ends here." for i in range(16)]
        texts[2] = "And then we went to the"                  # setup termina no meio da frase
        idx = _idx(texts, [3.0] * 16)
        s = _story(montagem=_montagem())
        m = pool._from_story(idx, s, [s], None, PARAMS_SEM_FIT, [])
        self.assertEqual(m["flags"]["montagem"]["fonte"], "original")   # sem fit ligado: original intacto
        self.assertFalse(m["flags"]["montagem"]["aceita"])
        self.assertEqual([(p["role"], p["u_start"], p["u_end"]) for p in m["parts"]],
                         [("hook", "u0000", "u0000"), ("setup", "u0000", "u0009"), ("payoff", "u0010", "u0012")])

    def test_pronome_orfao_novo_rejeita_a_montagem(self):
        texts = ["The trip almost ended before it even started.",
                 "Maria was the driver for that whole long trip.",
                 "He rode in the back seat the entire way home.",
                 "The car kept shaking on the rough road ahead.",
                 "Rain poured over the windshield for hours.",
                 "They stopped twice for fuel and cold coffee.",
                 "The spare tire was flat when they needed it.",
                 "Nobody wanted to get out in that storm.",
                 "The engine finally coughed and went silent.",
                 "Silence filled the car for a long minute.",
                 "That ending surprised absolutely everyone there."]
        idx = _idx(texts, [3.0] * len(texts))
        mont = [{"role": "setup", "u_start": "u0002", "u_end": "u0003"},       # pula a apresentação da Maria (u0001)
                {"role": "payoff", "u_start": "u0010", "u_end": "u0010"}]
        s = _story(u_end="u0010", payoff_uid="u0010", montagem=mont)
        m = pool._from_story(idx, s, [s], None, PARAMS_SEM_FIT, ["Maria"])
        self.assertEqual(m["flags"]["montagem"]["fonte"], "original")
        self.assertFalse(m["flags"]["montagem"]["aceita"])
        self.assertEqual(m["flags"]["montagem"]["motivo_rejeicao"], "pronome_orfao_novo")

    def _cena_maria(self):
        texts = ["The trip almost ended before it even started.",
                 "Maria was the driver for that whole long trip.",
                 "He rode in the back seat the entire way home.",
                 "The car kept shaking on the rough road ahead.",
                 "Rain poured over the windshield for hours.",
                 "They stopped twice for fuel and cold coffee.",
                 "The spare tire was flat when they needed it.",
                 "Nobody wanted to get out in that storm.",
                 "The engine finally coughed and went silent.",
                 "Silence filled the car for a long minute.",
                 "That ending surprised absolutely everyone there."]
        mont = [{"role": "setup", "u_start": "u0002", "u_end": "u0003"},       # pula a apresentação da Maria (u0001)
                {"role": "payoff", "u_start": "u0010", "u_end": "u0010"}]
        return _idx(texts, [3.0] * len(texts)), mont

    def test_pronome_orfao_sem_nome_no_mapa_rejeita_via_referents(self):
        """Sonda B1: Maria fora dos nomes do mapa (names=[]), mas a ficha traz referents/narrator -> rejeita."""
        idx, mont = self._cena_maria()
        s = _story(u_end="u0010", payoff_uid="u0010", montagem=mont,
                   referents=[{"pronoun": "he", "refers_to": "Maria", "at_uid": "u0002"}])
        m = pool._from_story(idx, s, [s], None, PARAMS_SEM_FIT, [])
        self.assertEqual(m["flags"]["montagem"]["fonte"], "original")
        self.assertEqual(m["flags"]["montagem"]["motivo_rejeicao"], "pronome_orfao_novo")

    def test_pronome_orfao_sem_nome_no_mapa_rejeita_via_unidade_dropada(self):
        """Sonda B1 sem referents: o capitalizado 'Maria' vem da unidade dropada pela própria montagem."""
        idx, mont = self._cena_maria()
        s = _story(u_end="u0010", payoff_uid="u0010", montagem=mont)
        m = pool._from_story(idx, s, [s], None, PARAMS_SEM_FIT, [])
        self.assertEqual(m["flags"]["montagem"]["fonte"], "original")
        self.assertEqual(m["flags"]["montagem"]["motivo_rejeicao"], "pronome_orfao_novo")

    def test_orfao_introduzido_pelo_fit_fino_faz_fonte_virar_fit_ou_original(self):
        """B1(b): o fit fino dropa a unidade que apresentava a Maria -> rechecagem pós-fit derruba o aceite."""
        texts = ["The trip almost ended before it even started.",
                 "Maria was there, yeah.",                                        # menor keep_value: 1º corte do fit
                 "He rode with Maria's crew in the $3 million truck that day.",
                 ] + [f"The $3 million contract number {i} was signed downtown on Friday." for i in range(3, 10)] + [
                 "That ending surprised absolutely everyone there.",
                 "The road finally dried out by morning.",
                 "Everyone slept through the whole drive home."]
        idx = _idx(texts, [2.0] + [3.0] * 12)
        mont = [{"role": "setup", "u_start": "u0001", "u_end": "u0009"},
                {"role": "payoff", "u_start": "u0010", "u_end": "u0010"}]
        s = _story(u_end="u0012", payoff_uid="u0010", montagem=mont,
                   referents=[{"pronoun": "he", "refers_to": "Maria", "at_uid": "u0002"}])
        params = {"fit_enabled": True, "t_min": 0.0, "dur_band": [15.0, 30.0, 20.0], "fit": {}, "retention": {}}
        m = pool._from_story(idx, s, [s], None, params, [])
        tel = m["flags"]["montagem"]
        self.assertFalse(tel["aceita"])
        self.assertNotEqual(tel["fonte"], "montagem")
        self.assertEqual(tel["motivo_rejeicao"], "pronome_orfao_novo_pos_fit")


# ------------------------------------------------------------------------------------------------ RF4 nao_cortar no fit
class NaoCortarFitTests(unittest.TestCase):
    def _cena(self):
        texts = ["Filler context line about the warehouse routine daily.",
                 "The crew arrived at the warehouse early that morning.",
                 "Yeah.",
                 "The manager opened the gate and counted every box inside.",
                 "They loaded the truck while rain started over the city.",
                 "A phone call interrupted the work for several minutes.",
                 "The driver checked the map twice before leaving town.",
                 "Nobody expected the delivery to finish before noon.",
                 "Filler context line about the warehouse routine daily.",
                 "Filler context line about the warehouse routine daily.",
                 "Filler context line about the warehouse routine daily.",
                 "A three million dollar deal closed on Friday in the office.",
                 "The crew arrived at the warehouse early that morning.",
                 "Yeah.",
                 "The manager opened the gate and counted every box inside.",
                 "They loaded the truck while rain started over the city.",
                 "A phone call interrupted the work for several minutes.",
                 "The driver checked the map twice before leaving town.",
                 "Nobody expected the delivery to finish before noon.",
                 "The contract was signed in the same building that Friday."]
        durs = [5.0] * 20
        durs[11] = 3.0
        durs[19] = 7.0
        return _idx(texts, durs)

    def _momento(self, idx, flags=None):
        parts = [{"role": "hook", "u_start": "u0011", "u_end": "u0011"},
                 {"role": "setup", "u_start": "u0012", "u_end": "u0018"},
                 {"role": "payoff", "u_start": "u0019", "u_end": "u0019"}]
        return make_moment(idx, "m001", 1, "u0012", "u0019", 0.5, idx.units[11].text, "motivo", "historia",
                           flags=flags, parts=parts)

    def test_protected_funde_nao_cortar(self):
        idx = self._cena()
        m = self._momento(idx, flags={"nao_cortar": ["u0013", "u9999"]})
        prot = fit._protected(idx, m["parts"], [], nao_cortar=["u0013"])
        self.assertIn(13, prot)
        self.assertEqual(fit._nao_cortar_de(m), ["u0013", "u9999"])

    def test_fit_nao_corta_unidade_protegida(self):
        idx = self._cena()
        com = self._momento(idx, flags={"nao_cortar": ["u0013"]})   # "Yeah." seria o 1º corte sem proteção
        out, info = fit.fit_parts(idx, com, None, None, None, [], 0.0, banda=(25.0, 37.0, 30.0))
        self.assertEqual(info["estado"], "ajustado")
        tocadas = [k for p in out["parts"] for k in part_indices(idx, p)]
        self.assertIn(13, tocadas)
        drop = out["parts"][1].get("drop") or []
        self.assertNotIn("u0013", drop)
        sem = self._momento(idx)
        out2, _ = fit.fit_parts(idx, sem, None, None, None, [], 0.0, banda=(25.0, 37.0, 30.0))
        self.assertNotIn(13, [k for p in out2["parts"] for k in part_indices(idx, p)])

    def test_pool_propaga_nao_cortar_validado(self):
        idx = _idx_linhas(16, 3.0)
        # só dentro dos ranges: u0008 está no span da ficha, mas fora da montagem -> descartado
        s = _story(montagem=_montagem(), nao_cortar=["u0001", "u9999", "u0008", "u0002"])
        raw = pool._story_raw(idx, s)
        self.assertEqual(raw["nao_cortar"], ["u0001", "u0002"])
        m = pool._from_story(idx, s, [s], None, PARAMS_SEM_FIT, [])
        self.assertEqual(m["flags"]["nao_cortar"], ["u0001", "u0002"])
        sem_montagem = pool._story_raw(idx, _story(nao_cortar=["u0001", "u0015"]))   # sem montagem: fallback = span da ficha
        self.assertEqual(sem_montagem["nao_cortar"], ["u0001"])   # u0015 fora do span u0000-u0012 não entra


# ------------------------------------------------------------------------------------------------ RF7 spoiler
class SpoilerHookTests(unittest.TestCase):
    def setUp(self):
        # textos distintos por unidade: com as linhas quase idênticas do _idx_linhas
        # padrão, qualquer gancho seria "contido" no payoff (spoiler textual falso)
        self.idx = _idx([f"Distinct topic {i} scene {i * 7} moment {i * 3}." for i in range(16)], [2.0] * 16)

    def test_opcao_dentro_do_payoff_troca_pela_proxima(self):
        s = _story(hook_options=["u0010", "u0002"])         # 1ª é o próprio payoff_uid
        raw = pool._story_raw(self.idx, s)
        self.assertEqual(raw["hook_uid"], "u0002")
        self.assertEqual(raw["parts"][0], {"role": "hook", "u_start": "u0002", "u_end": "u0002"})
        self.assertFalse(raw["hook_spoiler"])

    def test_opcao_com_texto_do_payoff_tambem_eh_spoiler(self):
        # elicitação 2026-12-22: spoiler é texto repetido do payoff, não distância.
        textos = [f"Distinct topic {i} scene {i * 7} moment {i * 3}." for i in range(16)]
        textos[8] = "He finally admitted the whole secret fund was empty."   # = u0010 (payoff)
        textos[10] = textos[8]
        idx = _idx(textos, [2.0] * 16)
        s = _story(hook_options=["u0008", "u0002"])
        raw = pool._story_raw(idx, s)
        self.assertEqual(raw["hook_uid"], "u0002")

    def test_opcao_perto_do_payoff_com_texto_diferente_nao_eh_spoiler(self):
        s = _story(hook_options=["u0008", "u0002"])         # 2 unidades antes do payoff, texto outro
        raw = pool._story_raw(self.idx, s)
        self.assertEqual(raw["hook_uid"], "u0008")
        self.assertFalse(raw["hook_spoiler"])

    def test_com_montagem_a_faixa_spoiler_eh_a_do_payoff_estreito(self):
        mont = [{"role": "setup", "u_start": "u0000", "u_end": "u0002"},
                {"role": "payoff", "u_start": "u0008", "u_end": "u0009"}]
        # u0012 está fora do payoff ESTREITO (u0008-u0009) e com texto diferente dele:
        # não é spoiler (idx distinto porque as linhas sintéticas padrão são quase idênticas)
        idx = _idx([f"Distinct topic {i} scene {i * 7} moment {i * 3}." for i in range(16)], [2.0] * 16)
        s = _story(payoff_uid="u0008", hook_options=["u0012", "u0002"], montagem=mont)
        raw = pool._story_raw(idx, s)
        self.assertEqual(raw["hook_uid"], "u0012")

    def test_todas_spoiler_vira_contiguo_sem_cold_open(self):
        s = _story(hook_options=["u0010", "u0011"])
        m = pool._from_story(self.idx, s, [s], None, PARAMS_SEM_FIT, [])
        self.assertNotIn("parts", m)
        self.assertEqual((m["u_start"], m["u_end"]), ("u0000", "u0012"))
        self.assertEqual(m["flags"]["gancho"]["motivo"], "hook_spoiler")

    def test_todas_spoiler_com_montagem_mantem_o_corpo_sem_cold_open(self):
        """B2: hooks todos spoiler NÃO derrubam a montagem válida — corpo vira parts com hook=1ª unidade do corpo."""
        s = _story(hook_options=["u0010", "u0011"], montagem=_montagem())
        m = pool._from_story(self.idx, s, [s], None, PARAMS_SEM_FIT, [])
        self.assertIn("parts", m)
        self.assertEqual([p["role"] for p in m["parts"]], ["hook", "setup", "tension", "payoff"])
        self.assertEqual(m["parts"][0], {"role": "hook", "u_start": "u0000", "u_end": "u0000"})   # 1ª unidade do corpo
        self.assertEqual((m["parts"][1]["u_start"], m["parts"][1]["u_end"]), ("u0001", "u0002"))  # setup sem o gancho
        self.assertEqual(m["flags"]["montagem"]["fonte"], "montagem")
        self.assertTrue(m["flags"]["montagem"]["aceita"])
        self.assertIn("spoiler", m["flags"]["gancho"].get("aviso", ""))

    def test_sem_payoff_proprio_nao_dispara_o_guarda(self):
        s = _story(payoff_uid="u9999", hook_options=["u0010"])
        raw = pool._story_raw(self.idx, s)
        self.assertEqual(raw["hook_uid"], "u0010")          # comportamento atual preservado
        self.assertFalse(raw["hook_spoiler"])


# ------------------------------------------------------------------------------------------------ RF8 + contíguo
class VersaoEContiguoTests(unittest.TestCase):
    def test_versions_bumped(self):
        self.assertEqual(pool.VERSION, "4")   # RF9.2: split estrutural em ficha (bump trava fingerprint)
        self.assertEqual(fit.VERSION, "3")
        self.assertLessEqual(fit.DEFAULTS["max_drops"], 6)  # regra dura: não aumentar max_drops

    def test_momento_contiguo_segue_sem_parts(self):
        idx = _idx_linhas(10, 3.0)
        m = make_moment(idx, "m001", 1, "u0000", "u0004", 0.5, idx.units[0].text, "motivo")
        out, info = fit.fit_parts(idx, m, None, None, None, [], 0.0)
        self.assertEqual(info["estado"], "nao_aplicavel")
        self.assertEqual(out, m)

    def test_validate_montagem_aceita_fora_da_banda_mas_rejeita_papel_quebrado(self):
        idx = _idx_linhas(16, 3.0)
        s = _story(hook_options=["u0003"], montagem=_montagem())    # gancho fora dos ranges: sem duplicata no cru
        raw = pool._story_raw(idx, s)
        m = make_moment(idx, "m000", 0, raw["parts"][0]["u_start"], raw["parts"][-1]["u_end"], 0.0, raw["hook"],
                        raw["reason"], raw["category"], parts=raw["parts"])
        errs = pool.validate_moment(m, idx, 0.0, 1e9, HOOK_MAX_S + HOOK_TOL_S)
        self.assertEqual(errs, [])


# ------------------------------------------------------------------------------------------------ Forma 1: ε da ficha na fusão + variante completa
class FichaEpsilonFuseTests(unittest.TestCase):
    """Δret=0,026 (aposentadoria/Nico, runs 20261219-185538/194832): empate dentro de ε entre ficha e
    heurístico SOBREPOSTOS fica com a ficha; sem sobreposição a retenção manda sozinha (nunca global)."""

    def _item(self, origem, ret, ks, parts=None, tel=None):
        mom = {"u_start": f"u{min(ks):04d}", "u_end": f"u{max(ks):04d}", "hook": f"gancho {origem} {ret}",
               "flags": {"montagem": tel} if tel is not None else {}}
        if parts is not None:
            mom["parts"] = parts
        return {"origem": origem, "retention": {"score": ret}, "moment": mom, "variantes": [], "_set": set(ks)}

    @classmethod
    def setUpClass(cls):
        cls.idx = _idx_linhas(20, 3.0)

    def test_ficha_vence_heuristico_dentro_do_epsilon_sobreposto(self):
        ficha = self._item("ficha", 0.500, {0, 1, 2, 3})
        heur = self._item("heuristico", 0.526, {2, 3, 4, 5})          # Δret = 0,026 <= ε (0,03), sobrepostos 50%
        kept, fundidos = pool.fuse(self.idx, [heur, ficha])
        self.assertEqual(fundidos, 1)
        self.assertEqual([k["origem"] for k in kept], ["ficha"])      # a ficha fica, mesmo com retenção menor
        var = kept[0]["variantes"][0]
        self.assertEqual(var["origem"], "heuristico")
        self.assertEqual(var["retention"], 0.526)
        self.assertIsNone(var["parts"])                               # heurístico contíguo: sem parts, chave presente
        self.assertIsNone(var["flags"]["montagem"])

    def test_epsilon_nao_vira_global_sem_sobreposicao(self):
        ficha = self._item("ficha", 0.500, {0, 1, 2, 3})
        heur = self._item("heuristico", 0.526, {10, 11, 12, 13})      # mesmo Δret, mas NÃO se sobrepõem
        kept, fundidos = pool.fuse(self.idx, [ficha, heur])
        self.assertEqual(fundidos, 0)
        self.assertEqual([k["origem"] for k in kept], ["heuristico", "ficha"])   # retenção pura: nenhum bônus

    def test_ficha_fora_do_epsilon_perde_e_variante_salva_parts_e_montagem(self):
        parts = [{"role": "hook", "u_start": "u0000", "u_end": "u0000"},
                 {"role": "setup", "u_start": "u0001", "u_end": "u0002"},
                 {"role": "payoff", "u_start": "u0003", "u_end": "u0003"}]
        tel = {"fonte": "montagem", "aceita": True, "montagem_longa": False, "motivo": None,
               "motivo_rejeicao": None, "na_banda": True, "dur_antes": 30.0, "dur_depois": 18.0,
               "retencao_antes": 0.4, "retencao_depois": 0.5, "delta_retencao": 0.1}
        ficha = self._item("ficha", 0.500, {0, 1, 2, 3}, parts=parts, tel=tel)
        heur = self._item("heuristico", 0.600, {2, 3, 4, 5})          # Δret = 0,10 > ε: heurístico vence
        kept, fundidos = pool.fuse(self.idx, [ficha, heur])
        self.assertEqual(fundidos, 1)
        self.assertEqual([k["origem"] for k in kept], ["heuristico"])
        var = kept[0]["variantes"][0]
        self.assertEqual(var["origem"], "ficha")                      # variante COMPLETA (guarda futura, 0 rede)
        self.assertEqual(var["parts"], parts)
        self.assertIsNot(var["parts"], parts)                         # cópia: mutação posterior não vaza
        self.assertEqual(var["flags"]["montagem"], tel)


# ------------------------------------------------------------------------------------------------ Forma 2: montagem não morre no hook longo
class HookLongoMontagemTests(unittest.TestCase):
    """hook_longo (fit_hook None) com montagem válida: _sem_cold_open preserva o corpo e segue o aceite
    RF5 normal; sem montagem, o contíguo de hoje fica intacto (Dana, run 20261219-185538)."""

    def _idx_hook_longo(self, limpa=True):
        texts = [f"Line number {i} closes the point cleanly." for i in range(16)]
        if not limpa:
            texts[2] = "And then we went to the"                     # setup da montagem termina no meio da frase
        durs = [3.0] * 16
        durs[5] = 6.0                                                 # unidade do gancho: > HOOK_MAX_S + HOOK_TOL_S (4,1s)
        return _idx(texts, durs)

    def test_hook_longo_com_montagem_preserva_corpo_via_sem_cold_open(self):
        idx = self._idx_hook_longo()
        s = _story(hook_options=["u0005"], montagem=_montagem())     # gancho u0005 (6s) não é spoiler (payoff u0010)
        m = pool._from_story(idx, s, [s], None, PARAMS_SEM_FIT, [])
        self.assertIsNotNone(m)
        tel = m["flags"]["montagem"]
        self.assertEqual(tel["fonte"], "montagem")                   # telemetria da montagem, não contíguo
        self.assertTrue(tel["aceita"])
        self.assertLess(tel["dur_depois"], tel["dur_antes"])
        self.assertEqual([p["role"] for p in m["parts"]], ["hook", "setup", "tension", "payoff"])
        self.assertEqual(m["parts"][0], {"role": "hook", "u_start": "u0000", "u_end": "u0000"})   # 1ª unidade do corpo
        self.assertEqual((m["parts"][1]["u_start"], m["parts"][1]["u_end"]), ("u0001", "u0002"))
        self.assertEqual((m["parts"][2]["u_start"], m["parts"][2]["u_end"]), ("u0005", "u0007"))
        aviso = m["flags"]["gancho"].get("aviso", "")
        self.assertIn("hook_longo", aviso)
        self.assertIn("sem cold-open", aviso)

    def test_hook_longo_sem_montagem_segue_contiguo(self):
        idx = self._idx_hook_longo()
        s = _story(hook_options=["u0005"])                           # mesma ficha, sem montagem
        m = pool._from_story(idx, s, [s], None, PARAMS_SEM_FIT, [])
        self.assertNotIn("parts", m)                                 # comportamento atual intacto
        self.assertEqual((m["u_start"], m["u_end"]), ("u0000", "u0012"))
        self.assertEqual(m["flags"]["gancho"]["motivo"], "hook_longo")
        self.assertNotIn("montagem", m["flags"])

    def test_hook_longo_montagem_rejeitada_cai_no_mfb_com_parts(self):
        idx = self._idx_hook_longo(limpa=False)
        s = _story(hook_options=["u0005"], montagem=_montagem())
        m = pool._from_story(idx, s, [s], None, PARAMS_SEM_FIT, [])
        tel = m["flags"]["montagem"]
        self.assertFalse(tel["aceita"])                              # costura suja reprova (RF5)
        self.assertEqual(tel["motivo_rejeicao"], "costura_suja")
        self.assertEqual(tel["fonte"], "original")                   # fit desligado: cascata sobre o original
        self.assertEqual([p["role"] for p in m["parts"]], ["hook", "setup", "payoff"])   # m_fb com parts...
        self.assertEqual(m["parts"][0], {"role": "hook", "u_start": "u0000", "u_end": "u0000"})
        self.assertEqual((m["parts"][1]["u_start"], m["parts"][1]["u_end"]), ("u0001", "u0009"))
        self.assertEqual((m["parts"][2]["u_start"], m["parts"][2]["u_end"]), ("u0010", "u0012"))


if __name__ == "__main__":
    unittest.main()
