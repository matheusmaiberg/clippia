"""Testes do episode_map em DOIS estágios (PRD swarm-simplificacao rev. 6): mapa (1 chamada) + fichas por janela (paralelo); fixtures Benavidez, ZERO rede."""
from __future__ import annotations

import sys
import tempfile
import types
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.contracts import UnitIndex  # noqa: E402
from factories.agents.models import router  # noqa: E402
from factories.agents.swarm import replay, runner  # noqa: E402
from factories.agents.swarm.agentes import episode_map as em  # noqa: E402
from factories.agents.swarm.agentes.common import Ctx  # noqa: E402


class _Budget:
    def __init__(self, restam):
        self.restam, self.session, self.daily_limit = restam, 0, 1000

    def restantes(self):
        return self.restam

    def used_today(self):
        return 0


class _Falha(replay.ReplayClient):
    """Replay que falha (como um timeout de leitura) nos prompts cujo texto contém algum `quebrar`."""
    quebrar: tuple = ()
    budget_obj = None

    def complete_chain(self, models, **kw):
        if any(q in (kw.get("user") or "") or q == kw.get("prompt_id", "")[:len(q)] for q in self.quebrar):
            with self._lock:
                self.calls.append({"prompt": "FALHA", "model": models[0]})
            raise RuntimeError("HTTP 0: The read operation timed out")
        return super().complete_chain(models, **kw)


def _rodar(quebrar=(), restam=None, **params):
    fx = replay.load()
    with tempfile.TemporaryDirectory(prefix="em-test-") as td:
        c = replay._campaign(Path(td), fx)
        idx = UnitIndex.from_doc(fx["units"])
        catalog = replay._catalog(fx)
        client = _Falha(fx["llm"], catalog)
        client.quebrar = tuple(quebrar)
        if restam is not None:
            client.budget = _Budget(restam)
        p = {**replay._params(runner.load_graph(), "episode_map", c), "check_speakers": False, **params}
        ctx = Ctx(c, idx, "replay", replay.EPISODE, client, catalog, router.load_routing(), p)
        try:
            return em.run(ctx), client, idx, fx
        except BaseException as e:           # noqa: BLE001  (o teste inspeciona o erro e as chamadas)
            return e, client, idx, fx


class DoisEstagios(unittest.TestCase):
    def test_mapa_e_fichas_felizes_contagem_de_chamadas(self):
        out, cl, _idx, fx = _rodar()
        self.assertIsInstance(out, dict)
        ch = [x["prompt"] for x in cl.calls]
        self.assertEqual(ch.count("episode_map"), 1)                   # 1 chamada de mapa
        self.assertEqual(ch.count("fichas"), 6)                        # 1 por janela (6 janelas no Benavidez)
        self.assertEqual(out["metrics"]["requisicoes"], 7)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["fichas_sem_ia"], [])
        self.assertEqual(out["schema"], "episode_map/3")
        self.assertEqual(len(out["stories"]), len(fx["episode_map"]["stories"]))        # 19 fichas cruas -> 18 (1 duplicada na borda removida)
        self.assertEqual(out["descartes"]["fichas_borda_removidas"], 1)
        self.assertIn("montagens_invalidas", out["descartes"])          # agregado antigo preservado
        self.assertIn("nao_cortar_invalidos", out["descartes"])
        self.assertIsInstance(out["descartes"]["montagem_motivos"], dict)   # telemetria por regra violada
        self.assertIsInstance(out["descartes"]["nao_cortar_motivos"], dict)
        self.assertEqual([s["id"] for s in out["stories"]], [f"s{k + 1:02d}" for k in range(len(out["stories"]))])
        self.assertEqual(out["chapters"], fx["episode_map"]["chapters"])
        self.assertEqual(len(out["candidates"]), len(out["stories"]))

    def test_uma_janela_falha_vira_parcial_sem_derrubar(self):
        out, cl, _idx, fx = _rodar(quebrar=("## Janela 3 de",))
        self.assertIsInstance(out, dict, f"a fase não pode cair por uma janela: {out!r}")
        self.assertEqual(out["status"], "parcial")
        self.assertEqual(out["metrics"]["janelas_falhas"], 1)
        self.assertEqual(out["fichas_sem_ia"][0]["janela"], 3)
        self.assertIn("timed out", out["fichas_sem_ia"][0]["motivo"])
        self.assertEqual(len(out["stories"]), len(fx["episode_map"]["stories"]) - 2)    # a janela 3 tinha 3 fichas cruas; 1 é a duplicada na borda (a janela 2 a mantém)
        self.assertEqual(runner.classificar_fase(out), ("parcial", 1))

    def test_falha_total_do_mapa_e_erro_claro_sem_fichas(self):
        out, cl, _idx, _fx = _rodar(quebrar=("episode_map",))
        self.assertIsInstance(out, RuntimeError)
        self.assertEqual([x["prompt"] for x in cl.calls], ["FALHA"])                    # nenhuma chamada de fichas depois

    def test_orcamento_insuficiente_aborta_antes_da_rede(self):
        out, cl, _idx, _fx = _rodar(restam=2)
        self.assertIsInstance(out, SystemExit)
        self.assertIn("orçamento insuficiente", str(out))
        self.assertEqual(cl.calls, [])                                                  # nenhuma requisição

    def test_orcamento_so_do_mapa_aborta_antes_das_fichas(self):
        # cabe a estimativa pelo YouTube (20 capítulos) mas não as 6 janelas do mapa? aqui basta: restam 1 -> aborta na estimativa, sem rede
        out, cl, _idx, _fx = _rodar(restam=1)
        self.assertIsInstance(out, SystemExit)
        self.assertEqual(cl.calls, [])

    def test_orcamento_exato_roda(self):
        out, cl, _idx, _fx = _rodar(restam=7)
        self.assertIsInstance(out, dict)
        self.assertEqual(len(cl.calls), 7)


class Fusao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.idx = UnitIndex.from_doc(replay.load()["units"])

    def _f(self, a, b):
        return {"u_start": f"u{a:04d}", "u_end": f"u{b:04d}"}

    def test_borda_duplicada_fica_a_maior_e_ordena(self):
        raw = [(1, self._f(100, 135)), (0, self._f(95, 125)), (0, self._f(10, 30)), (1, self._f(200, 220))]
        out, rem = em.merge_fichas(self.idx, raw)
        self.assertEqual(rem, 1)
        self.assertEqual([(f["u_start"], f["u_end"]) for f in out], [("u0010", "u0030"), ("u0100", "u0135"), ("u0200", "u0220")])    # fica a maior (100-135), em ordem

    def test_mesma_janela_nao_funde(self):
        out, rem = em.merge_fichas(self.idx, [(0, self._f(10, 30)), (0, self._f(12, 28))])
        self.assertEqual((len(out), rem), (2, 0))

    def test_sobreposicao_abaixo_de_50_mantem_as_duas(self):
        out, rem = em.merge_fichas(self.idx, [(0, self._f(10, 30)), (1, self._f(28, 60))])
        self.assertEqual((len(out), rem), (2, 0))

    def test_ficha_invalida_nao_derruba_a_fusao(self):
        out, rem = em.merge_fichas(self.idx, [(0, {"u_start": "u9999", "u_end": "u9999"}), (0, self._f(10, 30))])
        self.assertEqual(len(out), 2)                                                    # a inválida segue para o `run` contar/descartar


class Janelas(unittest.TestCase):
    def test_agrupa_capitulos_curtos_e_parte_os_longos(self):
        chs = [{"title": f"c{k}", "start": k * 60.0, "end": (k + 1) * 60.0} for k in range(10)] + [{"title": "longo", "start": 600.0, "end": 1500.0}]
        w = em.plan_windows(chs, 1500.0)
        self.assertEqual(w[0]["a"], 0.0)
        self.assertEqual(w[-1]["b"], 1500.0)
        for a, b in zip(w, w[1:]):
            self.assertEqual(a["b"], b["a"])                                             # contíguas: nada do episódio fica sem janela
        for x in w:
            self.assertLessEqual(x["b"] - x["a"], 360 * 1.25 + 1)
        self.assertEqual(w[0]["titulos"], ["c0", "c1", "c2", "c3"])                       # 4 x 60 s = 240 s fecha a janela

    def test_benavidez_tem_6_janelas(self):
        fx = replay.load()
        idx = UnitIndex.from_doc(fx["units"])
        w = em.plan_windows(em._chapters_seconds(idx, fx["episode_map"]["chapters"]), idx.units[-1].end)
        self.assertEqual(len(w), 6)


class BordaJanelaTests(unittest.TestCase):
    """L1 (só observabilidade): ficha válida que cruza a borda ESTENDIDA da janela é descartada CONTADA
    em `descartes.fichas_fora_da_janela` — contador distinto de `fichas_borda_removidas` (dedupe na fusão)."""

    def test_ficha_cruzando_a_borda_eh_contada_e_nao_aceita(self):
        fx = replay.load()
        with tempfile.TemporaryDirectory(prefix="em-borda-") as td:
            c = replay._campaign(Path(td), fx)
            idx = UnitIndex.from_doc(fx["units"])
            dentro = {"u_start": idx.units[112].uid, "u_end": idx.units[114].uid}
            cruzando = {"u_start": idx.units[0].uid, "u_end": idx.units[113].uid}
            invalida = {"u_start": "u9998", "u_end": "u9999"}
            ctx = types.SimpleNamespace(
                c=c, idx=idx, episode=replay.EPISODE,
                params={**replay._params(runner.load_graph(), "episode_map", c), "check_speakers": False},
                ask=lambda *a, **k: types.SimpleNamespace(data={"stories": [dentro, cruzando, invalida]}))
            mp = {"chapters": [], "people": [], "brands": [], "tone": ""}
            w = {"a": idx.units[110].start, "b": idx.units[115].end, "titulos": ["x"]}
            fs, erro, _n, fora = em._ask_window(ctx, mp, 0, 1, w, 0.0, [])
        self.assertIsNone(erro)
        self.assertEqual(fs, [dentro])                            # semântica intacta: cruzante NÃO entra
        self.assertEqual(fora, 1)                                 # ...mas agora conta (inválida não é borda)

    def test_run_expoe_o_contador_nos_descartes(self):
        out, _cl, _idx, _fx = _rodar()
        self.assertIsInstance(out, dict)
        # replay Benavidez: 6 janelas; nenhuma ficha cruza a borda estendida das próprias janelas → contador presente e zerado (asserção real, não só tipo)
        self.assertIn("fichas_fora_da_janela", out["descartes"])
        self.assertEqual(out["descartes"]["fichas_fora_da_janela"], 0)
        for k in ("fichas_invalidas", "fichas_aparadas_regiao_bloqueada", "ganchos_invalidos"):
            self.assertIn(k, out["descartes"])


if __name__ == "__main__":
    unittest.main()
