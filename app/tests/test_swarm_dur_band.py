"""F11.5/F11.6 — banda de duração POR CAMPANHA (RF23-RF26) e alvos do usuário (B4/B5).

Fixtures sintéticas, ZERO rede, ZERO escrita em campanha. Cobre:
  (a) sem config → banda (25, 60, 60) e `dur_pref` igual à fórmula antiga;
  (b) `dur_pref` com pico: alvo no meio (30) → sobe até 30 e desce;
  (c) config sintética (25–37, alvo 30) → `banda_dur` devolve isso;
  (d) config inválida → erro claro;
  (e) `find_moments` sem parâmetro novo = resultado idêntico ao de hoje (golden);
  (f) `find_moments` com alvo 30 prefere ~30 s ao de 45 s;
  (g) prompt: com config diz a banda da campanha (25/37), sem config diz 25/60;
  (h) fingerprint muda quando a banda muda;
  (i) G11 check (d) usa a banda da campanha;
  (j) rev. 2: `fit`/`pregate` ajustam pela banda, a estimativa conta a janela da campanha e o `metrics` mostra a banda.
  (k) F11.6 B4/B5: alvos do usuário dentro da banda vencem; fora são limitados com aviso; alvo no piso não deixa folga.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core import campaign_cfg, prompt_store  # noqa: E402
from core.contracts import DUR_MAX, DUR_MIN, HOOK_MAX_S, HOOK_TOL_S, Unit, UnitIndex, make_moment, validate_moment  # noqa: E402
from core.paths import Campaign  # noqa: E402
from factories.agents.swarm.agentes import fit, metrics, pregate, topo  # noqa: E402
from factories.agents.swarm.agentes.common import Ctx  # noqa: E402
from factories.moments import heuristic  # noqa: E402


# -------------------------------------------------------------------------------------------------- fixtures
def _campanha(tmp: Path, config: dict | None) -> Campaign:
    """Campanha sintética: `campanha.json` na raiz (sem config = contrato global)."""
    root = tmp / "camp"
    root.mkdir(parents=True, exist_ok=True)
    if config is not None:
        (root / "campanha.json").write_text(json.dumps(config), encoding="utf-8")
    return Campaign(root=root)


def _dur_pref_antiga(dur: float, lo: float = DUR_MIN, hi: float = DUR_MAX) -> float:
    """A fórmula de antes da F11.5 (monótona, clamp 0..1)."""
    return min(max((dur - lo) / (hi - lo), 0.0), 1.0)


TEXTOS_GOLDEN = [
    "This is the first story of the night and it starts right now.",
    "We paid three thousand dollars for that car last year.",
    "He called me in the middle of the night about the deal.",
    "Nobody believed what happened in that room that night.",
    "The price went up twice in a single month.",
    "I remember the first time I saw that building downtown.",
    "They offered me the job and I said no right away.",
    "We lost everything in one afternoon and had to start over.",
    "The contract was on the table and the ink was already dry.",
    "That was the worst mistake of my entire career so far.",
    "He showed up with the money and nobody said a word.",
    "I thought it was a joke until the numbers came out.",
    "The lawyer said we had thirty days to decide everything.",
    "We bought it for half the price and fixed it ourselves.",
    "Nobody knew what was about to happen next door.",
    "The invoice arrived on a friday and nobody was around.",
]


def _indice_golden() -> UnitIndex:
    """Índice sintético determinístico (para o golden de `find_moments`): 48 unidades (~4 min)."""
    units: list[Unit] = []
    t = 0.0
    for i in range(48):
        texto = TEXTOS_GOLDEN[i % len(TEXTOS_GOLDEN)]
        dur = 4.0 + (i % 3)          # 4, 5, 6 s
        units.append(Unit(f"u{i:04d}", i, i, t, t + dur, texto))
        t += dur
    return UnitIndex(units)


TEXTO_NEUTRO = "This is a plain line about money and work."      # 10 palavras, 5 s -> wpm igual em toda janela


def _indice_neutro(n: int = 9, dur_unidade: float = 5.0) -> UnitIndex:
    """Unidades idênticas: a ÚNICA diferença entre as janelas é a duração (testa o `dur_bonus`)."""
    units: list[Unit] = []
    for i in range(n):
        start = i * dur_unidade
        units.append(Unit(f"u{i:04d}", i, i, start, start + dur_unidade, TEXTO_NEUTRO))
    return UnitIndex(units)


def _momentos_g11(idx: UnitIndex, dur: float, n: int = 10) -> list[dict]:
    """Momentos contíguos de `dur` segundos cada, em ordem decrescente de nota."""
    out: list[dict] = []
    for i in range(n):
        u = idx.units[i]
        u2 = idx.units[i + 1]
        out.append({
            "id": f"m{i + 1:03d}", "rank": i + 1,
            "u_start": u.uid, "u_end": u2.uid, "start": u.start, "end": u2.end,
            "dur": dur, "score": 0.5, "hook": u.text,
            "flags": {"nota": 10.0 - i / 10.0, "retencao": 0.5},
        })
    return out


def _saude_g11() -> dict:
    """Saúde com lacuna classificada (fala perdida MEDIDA), fora das janelas do top-10."""
    return {"gaps": [{"tipo": "fala_perdida", "start": 9000.0, "end": 9001.0, "dur": 1.0}],
            "gate": {"janelas": []}}


# -------------------------------------------------------------------------------------------------- (a) (c) (d) banda
class BandaDurTests(unittest.TestCase):
    def test_sem_config_devolve_o_contrato_global(self):
        with tempfile.TemporaryDirectory() as td:
            c = _campanha(Path(td), None)
            self.assertEqual(campaign_cfg.banda_dur(c), (25.0, 60.0, 60.0))
            self.assertFalse(campaign_cfg.banda_configurada(c))

    def test_config_sintetica_25_37_alvo_30(self):
        with tempfile.TemporaryDirectory() as td:
            c = _campanha(Path(td), {"dur_min": 25, "dur_max": 37, "dur_alvo": 30})
            self.assertEqual(campaign_cfg.banda_dur(c), (25.0, 37.0, 30.0))
            self.assertTrue(campaign_cfg.banda_configurada(c))

    def test_alvo_ausente_vale_o_maximo(self):
        with tempfile.TemporaryDirectory() as td:
            c = _campanha(Path(td), {"dur_min": 25, "dur_max": 37})
            self.assertEqual(campaign_cfg.banda_dur(c), (25.0, 37.0, 37.0))

    def test_config_invalida_min_maior_ou_igual_max(self):
        with tempfile.TemporaryDirectory() as td:
            c = _campanha(Path(td), {"dur_min": 40, "dur_max": 37})
            with self.assertRaises(SystemExit) as e:
                campaign_cfg.banda_dur(c)
            self.assertIn("dur_min", str(e.exception))
            self.assertIn("dur_max", str(e.exception))

    def test_config_invalida_alvo_fora_da_faixa(self):
        with tempfile.TemporaryDirectory() as td:
            c = _campanha(Path(td), {"dur_min": 25, "dur_max": 37, "dur_alvo": 45})
            with self.assertRaises(SystemExit) as e:
                campaign_cfg.banda_dur(c)
            self.assertIn("dur_alvo", str(e.exception))

    def test_config_invalida_valor_nao_numerico(self):
        with tempfile.TemporaryDirectory() as td:
            c = _campanha(Path(td), {"dur_min": "vinte e cinco", "dur_max": 37})
            with self.assertRaises(SystemExit) as e:
                campaign_cfg.banda_dur(c)
            self.assertIn("dur_min", str(e.exception))


# -------------------------------------------------------------------------------------------------- (a) (b) dur_pref
class DurPrefTests(unittest.TestCase):
    def test_sem_alvo_igual_a_formula_antiga(self):
        for dur in (0.0, 10.0, 24.9, 25.0, 30.0, 42.5, 60.0, 60.1, 90.0):
            with self.subTest(dur=dur):
                self.assertEqual(heuristic.dur_pref(dur), _dur_pref_antiga(dur))

    def test_alvo_no_meio_sobe_ate_o_alvo_e_desce(self):
        pref = lambda d: heuristic.dur_pref(d, 25.0, 60.0, 30.0)      # noqa: E731
        self.assertEqual(pref(25.0), 0.0)
        self.assertEqual(pref(30.0), 1.0)
        self.assertAlmostEqual(pref(45.0), 0.5, places=9)
        self.assertEqual(pref(60.0), 0.0)
        self.assertEqual(pref(10.0), 0.0)          # fora da banda
        self.assertEqual(pref(70.0), 0.0)          # fora da banda
        self.assertGreater(pref(28.0), pref(26.0))
        self.assertGreater(pref(35.0), pref(50.0))

    def test_alvo_no_minimo_nao_divide_por_zero(self):
        self.assertEqual(heuristic.dur_pref(25.0, 25.0, 60.0, 25.0), 1.0)
        self.assertAlmostEqual(heuristic.dur_pref(42.5, 25.0, 60.0, 25.0), 0.5, places=9)


# -------------------------------------------------------------------------------------------------- (e) (f) heurística
GOLDEN_FIND_MOMENTS = [
    # (id, u_start, u_end, score, dur, gancho) — gerado com o código ANTES da F11.5 (sem parâmetro novo);
    # score +2,5 desde a heurística v4 (bônus de desenvolvimento uniforme nestas janelas de 60 s).
    ("m001", "u0032", "u0043", 3.947, 60.0, "This is the first story of the night and it starts right now."),
    ("m002", "u0000", "u0011", 3.947, 60.0, "This is the first story of the night and it starts right now."),
    ("m003", "u0016", "u0027", 3.947, 60.0, "This is the first story of the night and it starts right now."),
]


class FindMomentsBandTests(unittest.TestCase):
    def test_sem_parametro_novo_o_resultado_e_igual_ao_de_hoje(self):
        idx = _indice_golden()
        ms = heuristic.find_moments(idx, min_dur=25.0, max_dur=60.0, top=5)
        obtido = [(m["id"], m["u_start"], m["u_end"], m["score"], m["dur"], m["hook"]) for m in ms]
        self.assertEqual(obtido, GOLDEN_FIND_MOMENTS)

    def test_band_s_resgata_faixa_sem_pick(self):   # RF8: 1200 s em 2 bandas de 600 s; top=1 cobre só a 1ª
        units, t = [], 0.0
        for i in range(240):
            units.append(Unit(f"u{i:04d}", i, i, t, t + 5.0, "This is the first story of the night and it starts right now."))
            t += 5.0
        idx = UnitIndex(units)
        sem = heuristic.find_moments(idx, min_dur=25.0, max_dur=60.0, top=1)
        self.assertEqual(len(sem), 1)
        com = heuristic.find_moments(idx, min_dur=25.0, max_dur=60.0, top=1, band_s=600.0)
        self.assertEqual(len(com), 2)                                   # 1 global + 1 resgate da 2ª faixa
        self.assertEqual((com[0]["u_start"], com[0]["u_end"]), (sem[0]["u_start"], sem[0]["u_end"]))
        self.assertEqual(int(com[1]["start"] // 600), 1)                # o resgate começa na faixa descoberta
        self.assertTrue(com[1]["end"] <= com[0]["start"] or com[1]["start"] >= com[0]["end"])   # não-sobreposto

    def test_com_alvo_30_prefere_30s_ao_de_45s(self):
        idx = _indice_neutro()
        padrao = heuristic.find_moments(idx, min_dur=25.0, max_dur=60.0, top=1)
        com_alvo = heuristic.find_moments(idx, min_dur=25.0, max_dur=60.0, dur_alvo=30.0, top=1)
        self.assertEqual(len(padrao), 1)
        self.assertEqual(len(com_alvo), 1)
        self.assertAlmostEqual(padrao[0]["dur"], 45.0, places=3)        # sem alvo: o topo da banda vence
        self.assertAlmostEqual(com_alvo[0]["dur"], 30.0, places=3)      # alvo 30: o pico é 30 s
        self.assertGreater(com_alvo[0]["score"], padrao[0]["score"])


# -------------------------------------------------------------------------------------------------- (g) (h) prompt
class PromptBandTests(unittest.TestCase):
    def test_prompt_sem_config_diz_25_60(self):
        with tempfile.TemporaryDirectory() as td:
            c = _campanha(Path(td), None)
            texto = prompt_store.load("nota").render(c=c)
            self.assertIn("25 a 60 s", texto)
            self.assertNotIn("25 a 37 s", texto)

    def test_prompt_com_config_diz_a_banda_da_campanha(self):
        with tempfile.TemporaryDirectory() as td:
            c = _campanha(Path(td), {"dur_min": 25, "dur_max": 37, "dur_alvo": 30})
            texto = prompt_store.load("nota").render(c=c)
            self.assertIn("25 a 37 s", texto)
            self.assertNotIn("25 a 60 s", texto)
            self.assertEqual(prompt_store.global_vars(c)["DUR_MIN"], "25")
            self.assertEqual(prompt_store.global_vars(c)["DUR_MAX"], "37")

    def test_fingerprint_muda_quando_a_banda_muda(self):
        with tempfile.TemporaryDirectory() as td:
            sem = _campanha(Path(td) / "a", None)
            com = _campanha(Path(td) / "b", {"dur_min": 25, "dur_max": 37, "dur_alvo": 30})
            self.assertNotEqual(prompt_store.globals_fingerprint(sem), prompt_store.globals_fingerprint(com))
            self.assertNotEqual(prompt_store.globals_fingerprint(), prompt_store.globals_fingerprint(com))

    def test_a_banda_entra_nos_params_da_fase(self):
        """`dur_band` nos params entra no fingerprint da fase (mudar a config invalida o cache)."""
        from factories.agents.swarm import runner
        graph = {"params": {}, "phases": [{"id": "x", "agent": "pool", "params": {}}]}
        with tempfile.TemporaryDirectory() as td:
            c = _campanha(Path(td), {"dur_min": 25, "dur_max": 37, "dur_alvo": 30})
            p = runner._params(graph, graph["phases"][0], c)
            self.assertEqual(p["dur_band"], [25.0, 37.0, 30.0])


# -------------------------------------------------------------------------------------------------- pool (RF25)
class _CtxPool:
    """Contexto do pool sem palavras alinhadas e sem rede."""

    def __init__(self, idx: UnitIndex, params: dict):
        from factories.agents.swarm.agentes.common import Ctx
        self._ctx = Ctx(c=object(), idx=idx, units_key="unidades", episode="ep1", client=object(),
                        catalog={}, routing={}, params=params,
                        inputs={"episode_map": {"stories": []}}, run_dir=None)

    def __getattr__(self, nome):
        return getattr(self._ctx, nome)

    def words(self) -> list[dict]:
        return []


class PoolBandTests(unittest.TestCase):
    def test_pool_usa_a_banda_da_campanha_na_heuristica(self):
        from unittest import mock
        from factories.agents.swarm.agentes import pool
        from core import transcript_health

        idx = _indice_neutro()
        ctx = _CtxPool(idx, {"_chapters": [{"title": "tudo", "start": 0.0, "end": 300.0}], "t_min": 0.0,
                            "fit_enabled": True, "retention": {}, "dur_band": [25.0, 37.0, 30.0]})
        with mock.patch.object(pool.heuristic, "find_moments", return_value=[]) as fm, \
                mock.patch.object(pool.pregate, "Gate"), \
                mock.patch.object(pool.retention, "retention", return_value={"score": 0.0, "components": {}}), \
                mock.patch.object(pool.evidence, "heat_levels", return_value=[]), \
                mock.patch.object(pool.evidence, "exclude_ranges", return_value=[]), \
                mock.patch.object(pool, "objective_risks", return_value=[]), \
                mock.patch.object(pool.nota, "code_risks", return_value=[]), \
                mock.patch.object(pool.nota, "pregate_risks", return_value=[]), \
                mock.patch.object(transcript_health, "load", return_value=None):
            pool.run(ctx)
        self.assertEqual(fm.call_args.kwargs["min_dur"], 25.0)
        self.assertEqual(fm.call_args.kwargs["max_dur"], 37.0)
        self.assertEqual(fm.call_args.kwargs["dur_alvo"], 30.0)

    def test_risco_duracao_fora_usa_a_banda_da_campanha(self):
        from unittest import mock
        from factories.agents.swarm.agentes import pool
        from core.contracts import make_moment

        idx = _indice_neutro()
        m = make_moment(idx, "m001", 1, "u0000", "u0005", 0.5, TEXTO_NEUTRO, "motivo")      # 30 s
        ctx = _CtxPool(idx, {"_chapters": [], "t_min": 0.0, "dur_band": [25.0, 37.0, 30.0]})
        with mock.patch.object(pool.evidence, "exclude_ranges", return_value=[]):
            dentro = pool.objective_risks(ctx, m)
            m2 = make_moment(idx, "m002", 2, "u0000", "u0008", 0.5, TEXTO_NEUTRO, "motivo")  # 45 s
            fora = pool.objective_risks(ctx, m2)
        self.assertNotIn("duracao_fora", [r["code"] for r in dentro])
        self.assertIn("duracao_fora", [r["code"] for r in fora])


# -------------------------------------------------------------------------------------------------- (i) G11
class G11BandTests(unittest.TestCase):
    def _idx(self, dur: float) -> UnitIndex:
        units = [Unit(f"u{i:04d}", i, i, i * 100.0, i * 100.0 + dur, f"Clean hook number {i}")
                 for i in range(12)]
        return UnitIndex(units)

    def test_check_d_usa_a_banda_da_campanha(self):
        idx = self._idx(45.0)
        ms = _momentos_g11(idx, 45.0)
        padrao = topo.avaliar(ms, idx, _saude_g11())
        self.assertEqual(padrao["por_check"]["duracao"], 10)         # banda global: 45 s passa
        self.assertEqual(padrao["banda"], [25.0, 60.0])

        campanha = topo.avaliar(ms, idx, _saude_g11(), banda=(25.0, 37.0))
        self.assertEqual(campanha["por_check"]["duracao"], 0)        # banda 25–37: 45 s cai
        self.assertEqual(campanha["passaram"], 0)
        self.assertEqual(campanha["banda"], [25.0, 37.0])
        motivo = campanha["falhas"][0]["motivos"]["duracao"]
        self.assertIn("45,0 s", motivo)
        self.assertIn("25,0", motivo)
        self.assertIn("37,0", motivo)

    def test_banda_da_campanha_muda_o_veredito(self):
        idx = self._idx(30.0)
        ms = _momentos_g11(idx, 30.0)
        campanha = topo.avaliar(ms, idx, _saude_g11(), banda=(25.0, 37.0))
        self.assertEqual(campanha["por_check"]["duracao"], 10)
        self.assertTrue(campanha["passa"])


# -------------------------------------------------------------------------------------------------- (j) rev. 2: fit / pregate
TEXTO_FIT = "The inventory report shows a steady increase across every quarter of the year."
HOOK_FIT = "A three million dollar deal closed on Friday in the downtown office."
PAYOFF_FIT = "The three million dollar contract was signed in the same office that Friday."


def _indice_fit() -> UnitIndex:
    """Cena do `fit`: 20 unidades de 5 s (gancho de 3 s em u0011, payoff de 7 s em u0019)."""
    duracoes = [5.0] * 20
    duracoes[11] = 3.0
    duracoes[19] = 7.0
    textos = [TEXTO_FIT] * 20
    textos[11] = HOOK_FIT
    textos[19] = PAYOFF_FIT
    units, t = [], 0.0
    for i, d in enumerate(duracoes):
        units.append(Unit(f"u{i:04d}", i, i, t, t + d, textos[i]))
        t += d
    return UnitIndex(units)


def _momento_45s(idx: UnitIndex) -> dict:
    """Momento montado de 45 s: gancho (3 s) + setup (35 s) + payoff (7 s)."""
    parts = [{"role": "hook", "u_start": "u0011", "u_end": "u0011"},
             {"role": "setup", "u_start": "u0012", "u_end": "u0018"},
             {"role": "payoff", "u_start": "u0019", "u_end": "u0019"}]
    return make_moment(idx, "m002", 2, "u0012", "u0019", 0.5, HOOK_FIT, "motivo", "historia", parts=parts)


# GOLDEN do `fit` (capturado com o código ANTES da rev. 2): cena com "nobody" (negação -> as unidades do setup
# são protegidas e não podem ser cortadas) e o momento CURTO de 23 s, que o fit estica até 58 s.
def _texto_golden(i: int) -> str:
    return (f"A 3 million dollar invoice number {i} arrived on Friday and nobody in the office "
            f"called the client back that week.")


def _indice_fit_golden() -> UnitIndex:
    duracoes = [5.0] * 20
    duracoes[11] = 3.0
    duracoes[19] = 7.0
    textos = [_texto_golden(i) for i in range(20)]
    textos[11] = "The 3 million dollar car was paid in cash that day."
    textos[10] = "The 3 million dollar deal closed on Friday and the first payment cleared the same week."
    textos[19] = "The 3 million dollar contract closed on Friday and the first payment cleared the bank that same week."
    units, t = [], 0.0
    for i, d in enumerate(duracoes):
        units.append(Unit(f"u{i:04d}", i, i, t, t + d, textos[i]))
        t += d
    return UnitIndex(units)


def _momento_curto_23s(idx: UnitIndex) -> dict:
    """Momento montado de 23 s: gancho (3 s) + setup (15 s) + payoff (5 s)."""
    parts = [{"role": "hook", "u_start": "u0011", "u_end": "u0011"},
             {"role": "setup", "u_start": "u0007", "u_end": "u0009"},
             {"role": "payoff", "u_start": "u0010", "u_end": "u0010"}]
    return make_moment(idx, "m001", 1, "u0007", "u0010", 0.5, idx.units[11].text, "motivo", "historia", parts=parts)


class FitBandTests(unittest.TestCase):
    def test_fit_com_banda_encurta_o_45s_para_dentro_da_banda(self):
        """Banda 25–37 (alvo 30): o momento de 45 s é ENCORTADO para dentro da banda (não esticado até 58 s)."""
        idx = _indice_fit()
        m = _momento_45s(idx)
        self.assertEqual(m["dur"], 45.0)
        out, info = fit.fit_parts(idx, m, None, None, None, [], 0.0, banda=(25.0, 37.0, 30.0))
        self.assertEqual(info["estado"], "ajustado")
        self.assertIsNotNone(out)
        self.assertGreaterEqual(out["dur"], 25.0)
        self.assertLessEqual(out["dur"], 37.0)
        self.assertNotEqual(out["dur"], 58.0)                       # o topo da banda GLOBAL não vale aqui
        self.assertEqual(validate_moment(out, idx, 25.0, 37.0, HOOK_MAX_S + HOOK_TOL_S), [])

    def test_fit_sem_banda_e_o_de_hoje(self):
        """Sem banda = contrato global: os números e o resultado são os de antes (golden)."""
        idx = _indice_fit_golden()
        curto = _momento_curto_23s(idx)
        self.assertEqual(curto["dur"], 23.0)
        out, info = fit.fit_parts(idx, curto, None, None, None, [], 0.0)
        self.assertEqual(info["estado"], "ajustado")
        self.assertEqual(out["dur"], 58.0)                          # estica até o topo da banda global
        self.assertEqual(out["u_start"], "u0000")
        self.assertEqual(out["u_end"], "u0011")
        longo = _momento_45s(idx)
        out2, info2 = fit.fit_parts(idx, longo, None, None, None, [], 0.0)
        self.assertEqual(info2["estado"], "dentro")                # 45 s está dentro de 25–60: não mexe
        self.assertEqual(out2["dur"], 45.0)
        self.assertEqual(info2["acoes"], [])


class FitUserTargetsTests(unittest.TestCase):
    """F11.6 B4/B5: os alvos do usuário respeitam a banda como limite duro."""

    def test_sem_banda_e_sem_cfg_os_alvos_sao_o_golden(self):
        esperado = {"target_max": 59.5, "target_min": 26.0, "stretch_to": 58.0}
        self.assertEqual({k: fit.DEFAULTS[k] for k in esperado}, esperado)
        self.assertEqual(fit.cfg_banda((25, 60, 60)), esperado)
        self.assertEqual(fit._cfg_alvos(None, None), esperado)

    def test_valor_do_usuario_dentro_da_banda_manda(self):
        from unittest import mock

        pedido = {"target_max": 35.0, "target_min": 28.0, "stretch_to": 31.0}
        self.assertEqual(fit._cfg_alvos(pedido, (25, 37, 30)), pedido)

        idx = _indice_fit()
        m = _momento_45s(idx)
        with mock.patch.object(fit, "shorten", return_value=(None, {"motivo": "teste"})) as shorten:
            fit.fit_parts(idx, m, None, pedido, None, [], 0.0, banda=(25, 37, 30))
        usado = shorten.call_args.args[3]
        self.assertEqual(usado["target_max"], 35.0)
        self.assertEqual(usado["target_min"], 28.0)
        self.assertEqual(usado["stretch_to"], 31.0)

    def test_valor_fora_da_banda_e_limitado_e_avisa(self):
        from core import log as clog

        idx = _indice_fit()
        m = _momento_45s(idx)
        with tempfile.TemporaryDirectory() as td:
            log_path = Path(td) / "fit.jsonl"
            with clog.command_log("test", log_path):
                fit.fit_parts(idx, m, None, {"target_max": 70, "target_min": 10, "stretch_to": 70},
                              None, [], 0.0, banda=(25, 37, 30))
            eventos = [json.loads(linha) for linha in log_path.read_text(encoding="utf-8").splitlines()]
        avisos = [e for e in eventos if e.get("level") == "WARN" and e.get("codigo") == "fit_alvo_limitado"]
        self.assertEqual(len(avisos), 3)
        por_campo = {e["campo"]: e for e in avisos}
        self.assertEqual(por_campo["target_max"]["valor_pedido"], 70)
        self.assertEqual(por_campo["target_max"]["valor_aplicado"], 37)
        self.assertEqual(por_campo["target_min"]["valor_pedido"], 10)
        self.assertEqual(por_campo["target_min"]["valor_aplicado"], 25)
        self.assertEqual(por_campo["stretch_to"]["valor_pedido"], 70)
        self.assertEqual(por_campo["stretch_to"]["valor_aplicado"], 37)
        self.assertIn("70", por_campo["target_max"]["msg"])
        self.assertIn("37", por_campo["target_max"]["msg"])

    def test_banda_com_alvo_no_piso_nao_deixa_folga(self):
        cfg = fit.cfg_banda((25, 37, 25))
        self.assertEqual(cfg["target_min"], 25)
        self.assertEqual(cfg["target_max"], 36.5)
        self.assertLessEqual(cfg["target_min"], cfg["target_max"])

    def test_banda_com_alvo_no_meio_preserva_a_folga_de_1s(self):
        cfg = fit.cfg_banda((25, 37, 30))
        self.assertEqual(cfg["target_min"], 26)
        self.assertEqual(cfg["target_max"], 36.5)
        self.assertEqual(cfg["stretch_to"], 30)


class PregateBandTests(unittest.TestCase):
    def test_refit_decide_pela_banda_da_campanha(self):
        """O pré-portão reajusta pela banda: com 25–37 o 45 s é encurtado; sem banda (25–60) fica como está."""
        idx = _indice_fit()
        m = _momento_45s(idx)
        with tempfile.TemporaryDirectory() as td:
            c = _campanha(Path(td), {"dur_min": 25, "dur_max": 37, "dur_alvo": 30})
            com = Ctx(c, idx, "unidades", "ep1", None, {}, {}, {"t_min": 0.0, "dur_band": [25.0, 37.0, 30.0], "fit": {}, "retention": {}})
            out = pregate.Gate(com, [], [])._refit(m, None)
            sem = Ctx(c, idx, "unidades", "ep1", None, {}, {}, {"t_min": 0.0, "fit": {}, "retention": {}})
            out2 = pregate.Gate(sem, [], [])._refit(m, None)
        self.assertIsNotNone(out)
        self.assertLessEqual(out["dur"], 37.0)
        self.assertGreaterEqual(out["dur"], 25.0)
        self.assertEqual(out2["dur"], 45.0)                          # banda global: 45 s está dentro -> não mexe


# -------------------------------------------------------------------------------------------------- (j) rev. 2: dimensionamento
def _tok(s: str) -> int:
    """A mesma conta de tokens da estimativa (~4 caracteres por token)."""
    return max(1, len(s) // 4)


class DimensionamentoBandTests(unittest.TestCase):
    def test_estimativa_sem_banda_igual_a_de_hoje_e_com_banda_usa_a_janela(self):
        """Sem banda: a estimativa é a de hoje (prompt cru). Com banda: a conta usa o prompt RENDERIZADO
        com os números da campanha, e a estimativa mostra a janela usada."""
        from factories.agents.models import router
        from factories.agents.swarm import dimensionamento as dm, replay, runner

        fx = replay.load()
        idx = UnitIndex.from_doc(fx["units"])
        g, r = runner.load_graph(), router.load_routing()
        with tempfile.TemporaryDirectory() as td:
            c_sem = replay._campaign(Path(td) / "sem", fx)
            est_sem = dm.estimate(c_sem, idx, replay.EPISODE, g, r, 0.0)
            c_com = replay._campaign(Path(td) / "com", fx)
            (Path(td) / "com" / "campanha.json").write_text(json.dumps({"dur_min": 25, "dur_max": 37, "dur_alvo": 30}), encoding="utf-8")
            est_com = dm.estimate(c_com, idx, replay.EPISODE, g, r, 0.0)
            por_sem = {f["fase"]: f for f in est_sem["fases"]}
            por_com = {f["fase"]: f for f in est_com["fases"]}
            dim = est_sem["dimensionamento"]
            lote = dm.lote_nota(dim)
            # sem banda: a conta é a de hoje (o texto cru do prompt)
            self.assertEqual(por_sem["nota"]["entrada_tok_por_chamada"], _tok(prompt_store.load("nota").text) + dm.BRIEF_TOK + lote * dm.MOMENTO_IN_TOK)
            self.assertNotIn("banda", est_sem)
            # com banda: a conta usa o prompt RENDERIZADO com a janela da campanha
            self.assertEqual(por_com["nota"]["entrada_tok_por_chamada"], _tok(prompt_store.load("nota").render(c=c_com)) + dm.BRIEF_TOK + lote * dm.MOMENTO_IN_TOK)
            self.assertEqual(est_com["banda"], {"min": 25.0, "max": 37.0, "alvo": 30.0})
            self.assertIn("banda de duração: 25–37 s (alvo 30 s)", dm.report(est_com))


# -------------------------------------------------------------------------------------------------- (j) rev. 2: metrics
class MetricsBandTests(unittest.TestCase):
    def test_report_mostra_a_banda_da_campanha(self):
        """O `swarm metrics` mostra a banda usada (a da campanha; sem config, a global)."""
        idx = _indice_neutro()
        with tempfile.TemporaryDirectory() as td:
            raiz = Path(td) / "camp"
            raiz.mkdir(parents=True)
            (raiz / "campanha.json").write_text(json.dumps({"dur_min": 25, "dur_max": 37, "dur_alvo": 30}), encoding="utf-8")
            c = Campaign(root=raiz)
            run = c.runs / "20261212-000001_swarm"
            run.mkdir(parents=True)
            doc = metrics.compute(run, idx, [{"title": "tudo", "start": 0.0, "end": 1000.0}])
            md = metrics.report_md(doc)
            self.assertEqual(doc["banda"], {"min": 25.0, "max": 37.0, "alvo": 30.0})
            self.assertIn("banda de duração: 25–37 s (alvo 30 s)", md)
        with tempfile.TemporaryDirectory() as td:
            raiz = Path(td) / "camp"
            raiz.mkdir(parents=True)
            c = Campaign(root=raiz)
            run = c.runs / "20261212-000002_swarm"
            run.mkdir(parents=True)
            doc = metrics.compute(run, idx, [{"title": "tudo", "start": 0.0, "end": 1000.0}])
            md = metrics.report_md(doc)
            self.assertEqual(doc["banda"], {"min": 25.0, "max": 60.0, "alvo": 60.0})
            self.assertIn("banda de duração: 25–60 s (alvo 60 s)", md)


if __name__ == "__main__":
    unittest.main()
