"""F7 (workflow-desacoplado): guarda de orçamento por fase. Sem rede (replay e transporte falso).
G7.1: toda fase do grafo com `capability` consome `client.budget`; estourar o `session-limit` vira `BudgetExceeded` (nunca resultado vazio gravado).
G7.2: comportamento ATUAL do contador diante de falha de rede (ver `test_g72_*`)."""
from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.llm_budget import Budget, BudgetExceeded  # noqa: E402
from core.llm_client import LLMClient, LLMError  # noqa: E402
from factories.agents.models import router  # noqa: E402
from factories.agents.swarm import replay, runner  # noqa: E402


class ReplayContado(replay.ReplayClient):
    """Replay que passa pelo orçamento REAL a cada chamada, como `LLMClient._post` faz por tentativa (`budget.charge()`)."""

    def complete_chain(self, models, **kw):
        self.budget.charge()
        return super().complete_chain(models, **kw)


def _grafo() -> dict:
    g = runner.load_graph()
    g["params"]["check_speakers"] = False
    return g


def _rodar(root: Path, limite: int):
    fx = replay.load()
    c = replay._campaign(root, fx)
    client = ReplayContado(fx["llm"], replay._catalog(fx))
    client.budget = Budget(root / "llm", session_limit=limite, daily_limit=10 ** 6, rpm=10 ** 6)
    run = c.runs / "20261210-000000_swarm"
    run.mkdir(parents=True)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        try:
            res = runner.run_graph(c, replay.EPISODE, run, _grafo(), client, client.catalog, router.load_routing())
        except (BudgetExceeded, SystemExit) as e:
            return run, None, client, e
    return run, res, client, None


class OrcamentoPorFase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._t = tempfile.TemporaryDirectory(prefix="orc-")
        cls.rd, cls.res, cls.client, exc = _rodar(Path(cls._t.name), 10 ** 6)
        assert exc is None
        cls.fases = [p for p in _grafo()["phases"] if p.get("capability")]
        cls.gastos = {p["id"]: runner.read_phase(cls.rd, p["id"])["requests"] for p in _grafo()["phases"] if runner.read_phase(cls.rd, p["id"])}

    @classmethod
    def tearDownClass(cls):
        cls._t.cleanup()

    def test_ha_fases_com_capability(self):
        self.assertGreaterEqual(len(self.fases), 3)

    def test_g71_toda_fase_com_capability_consome_o_orcamento(self):
        for p in self.fases:
            self.assertGreater(self.gastos.get(p["id"], 0), 0, f"fase {p['id']} (capability {p['capability']}) não consumiu client.budget")
        self.assertEqual(self.res["requests"], sum(self.gastos.values()))
        self.assertEqual(self.client.budget.session, self.res["requests"])

    def test_g71_fase_sem_capability_nao_consome(self):
        for p in _grafo()["phases"]:
            if not p.get("capability"):
                self.assertEqual(self.gastos.get(p["id"], 0), 0, p["id"])

    def test_g71_estourar_em_cada_fase_para_com_erro_e_nao_grava_a_fase(self):
        """Dois cortes por fase: limite = gasto até a fase anterior (nada cabe) e limite = gasto + (gasto da fase - 1) (falta 1 requisição).
        Os agentes pré-checam e param com SystemExit 'orçamento insuficiente' antes de gastar; se passar do pré-cheque, `BudgetExceeded` sobe do cliente.
        Nunca vira resultado: a fase estourada e as seguintes não gravam nada."""
        ordem = [p["id"] for p in _grafo()["phases"]]
        for p in self.fases:
            antes = sum(self.gastos.get(i, 0) for i in ordem[:ordem.index(p["id"])])
            for limite in (antes, antes + self.gastos[p["id"]] - 1):
                with self.subTest(fase=p["id"], limite=limite):
                    with tempfile.TemporaryDirectory(prefix="orc-lim-") as d:
                        run, res, client, exc = _rodar(Path(d), limite)
                        self.assertIsNone(res, "estourar o limite não pode virar resultado do grafo")
                        self.assertIsInstance(exc, (BudgetExceeded, SystemExit))
                        self.assertTrue("orçamento" in str(exc), str(exc))
                        self.assertLessEqual(client.budget.session, limite)
                        self.assertIsNone(runner.read_phase(run, p["id"]), "fase estourada gravou resultado (vazio)")
                        for i in ordem[ordem.index(p["id"]) + 1:]:
                            self.assertIsNone(runner.read_phase(run, i), f"fase {i} rodou depois do estouro")

    def test_g71_session_limit_1_estoura_na_primeira_fase_com_capability(self):
        with tempfile.TemporaryDirectory(prefix="orc-1-") as d:
            run, res, client, exc = _rodar(Path(d), 1)
            self.assertIsNone(res)
            self.assertIsInstance(exc, (BudgetExceeded, SystemExit))
            self.assertEqual(client.budget.session, 0)


class FalhaDeRede(unittest.TestCase):
    M = "nvidia/model-x:free"
    CATALOG = {M: {"id": M, "pricing": {"prompt": "0", "completion": "0"}, "supported_parameters": [], "output_modalities": ["text"]}}

    def _cliente(self, limite, transport):
        d = tempfile.mkdtemp(prefix="orc-rede-")
        return LLMClient(Path(d), self.CATALOG, api_key="nvapi-" + "x" * 40, transport=transport, sleep=lambda s: None, max_retries=0, only_free=False,
                         budget=Budget(Path(d), session_limit=limite, daily_limit=10 ** 6, rpm=10 ** 6))

    def _chamar(self, cl, n=1):
        return cl.complete_chain([self.M], prompt_id="x_v1", prompt_sha1="0", system="s", user=f"u{n}")

    def test_g72_falha_de_rede_comportamento_atual_cada_tentativa_consome(self):
        """ATENÇÃO (divergência do texto do gate): `LLMClient._post` chama `budget.charge()` ANTES do transporte, por tentativa,
        inclusive quando a rede falha (docstring: 'cada tentativa de rede conta'). Este teste fixa o comportamento de hoje."""
        chamadas = []

        def tr(method, url, headers, body, timeout):
            chamadas.append(1)
            raise urllib.error.URLError("sem rede")
        cl = self._cliente(5, tr)
        with self.assertRaises(LLMError):
            self._chamar(cl)
        self.assertEqual((len(chamadas), cl.budget.session), (1, 1))
        self.assertEqual(cl.budget.used_today(), 1)

    def test_g72_estouro_e_antes_da_rede_e_nao_vira_llmerror(self):
        chamadas = []

        def tr(method, url, headers, body, timeout):
            chamadas.append(1)
            raise urllib.error.URLError("sem rede")
        cl = self._cliente(1, tr)
        with self.assertRaises(LLMError):
            self._chamar(cl, 1)
        with self.assertRaises(BudgetExceeded):                               # 2ª: estoura sem tocar a rede
            self._chamar(cl, 2)
        self.assertEqual((len(chamadas), cl.budget.session), (1, 1))


if __name__ == "__main__":
    unittest.main()
