"""Testes da F11.2: gancho repetido vira risco nos dois lados, `dur` tocada e `score` do código."""
from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core import transcript_health  # noqa: E402
from core.contracts import Unit, UnitIndex, make_moment, parts_duration  # noqa: E402
from factories.agents.swarm.agentes import moments_md, pool  # noqa: E402
from factories.agents.swarm.agentes.common import RISK_CODES, Ctx  # noqa: E402


def _indice(textos: list[str]) -> UnitIndex:
    """Unidades de 10 s, com texto controlado para os ganchos."""
    unidades = []
    for k, texto in enumerate(textos):
        inicio = float(k * 10)
        unidades.append(Unit(f"u{k:04d}", 0, 0, inicio, inicio + 10.0, texto))
    return UnitIndex(unidades)


def _par(gancho1: str, gancho2: str):
    """Dois momentos contíguos, sem sobreposição, com os ganchos pedidos."""
    textos = ["filler"] * 15
    for k in range(3):
        textos[k] = gancho1
    for k in range(10, 13):
        textos[k] = gancho2
    idx = _indice(textos)
    momentos = [
        make_moment(idx, "m000", 0, "u0000", "u0002", 0.4, gancho1, "primeiro"),
        make_moment(idx, "m000", 0, "u0010", "u0012", 0.8, gancho2, "segundo"),
    ]
    return idx, momentos


class _Portao:
    """Pré-portão neutro: o teste mede só o risco de gancho duplicado."""
    policy = None

    def process(self, m: dict, words: list[dict]):
        return m, {"estado": "ok", "acoes": [], "anotacoes": []}


class _Ctx(Ctx):
    """Contexto do pool sem palavras alinhadas e sem rede."""
    def words(self) -> list[dict]:
        return []


def _rodar_pool(idx: UnitIndex, momentos: list[dict]) -> dict:
    ctx = _Ctx(c=object(), idx=idx, units_key="unidades", episode="ep1", client=object(), catalog={}, routing={},
               params={"_chapters": [{"title": "tudo", "start": 0.0, "end": 300.0}], "t_min": 0.0,
                       "fit_enabled": True, "retention": {}},
               inputs={"episode_map": {"stories": []}}, run_dir=None)
    with mock.patch.object(pool.heuristic, "find_moments", return_value=momentos), \
            mock.patch.object(pool.pregate, "Gate", return_value=_Portao()), \
            mock.patch.object(pool.retention, "retention", side_effect=lambda _idx, m, _words, _cfg: {"score": float(m.get("score") or 0.0), "components": {}}), \
            mock.patch.object(pool.evidence, "heat_levels", return_value=[]), \
            mock.patch.object(pool.evidence, "exclude_ranges", return_value=[]), \
            mock.patch.object(pool, "objective_risks", return_value=[]), \
            mock.patch.object(pool.nota, "code_risks", return_value=[]), \
            mock.patch.object(pool.nota, "pregate_risks", return_value=[]), \
            mock.patch.object(transcript_health, "load", return_value=None):
        return pool.run(ctx)


def _risco(c: dict) -> dict:
    return next(r for r in c["code_risks"] if r["code"] == "gancho_duplicado")


class GanchoDuplicadoTests(unittest.TestCase):
    def test_mesmo_gancho_anota_os_dois_sem_fundir(self):
        idx, momentos = _par("I said, I'm the Mr.", "I said, I'm the Mr.")
        doc = _rodar_pool(idx, momentos)

        self.assertEqual(len(doc["candidates"]), 2)
        self.assertEqual(doc["metrics"]["fundidos"], 0)
        self.assertEqual(doc["metrics"]["removidos"], 0)
        self.assertIn("gancho_duplicado", RISK_CODES)
        primeiro, segundo = doc["candidates"]
        self.assertIn(segundo["id"], _risco(primeiro)["detail"])
        self.assertIn(primeiro["id"], _risco(segundo)["detail"])
        self.assertEqual(_risco(primeiro)["source"], "codigo")
        self.assertEqual(_risco(segundo)["source"], "codigo")

    def test_gancho_contido_em_80_por_cento_dos_tokens_anota_os_dois(self):
        idx, momentos = _par("I said, I'm the Mr.", "Well, I said, I'm the Mr. today")
        doc = _rodar_pool(idx, momentos)

        self.assertEqual(len(doc["candidates"]), 2)
        self.assertEqual(doc["metrics"]["fundidos"], 0)
        self.assertEqual(doc["metrics"]["removidos"], 0)
        primeiro, segundo = doc["candidates"]
        self.assertIn(segundo["id"], _risco(primeiro)["detail"])
        self.assertIn(primeiro["id"], _risco(segundo)["detail"])

    def test_ganchos_diferentes_nao_geram_risco(self):
        idx, momentos = _par("First hook", "Second hook")
        doc = _rodar_pool(idx, momentos)

        self.assertEqual(len(doc["candidates"]), 2)
        self.assertEqual(doc["metrics"]["removidos"], 0)
        for c in doc["candidates"]:
            self.assertNotIn("gancho_duplicado", [r["code"] for r in c["code_risks"]])

    def test_gancho_com_tokens_fora_de_ordem_nao_e_par(self):
        """Crédito do programa x fala: mesmos tokens, ordem diferente -> não é duplicata (ordem importa)."""
        idx, momentos = _par(
            ",Sam Schneider ,Inside Deal ,SERHANT He goes by coin because there's only allowed to be one Ryan at our company.",
            "Ryan Serhant ,Sam Schneider ,Inside Deal",
        )
        doc = _rodar_pool(idx, momentos)

        self.assertEqual(len(doc["candidates"]), 2)
        self.assertEqual(doc["metrics"]["fundidos"], 0)
        for c in doc["candidates"]:
            self.assertNotIn("gancho_duplicado", [r["code"] for r in c["code_risks"]])

    def test_gancho_curto_repetido_fica_fora_da_regra(self):
        """Piso de HOOK_TOKEN_MINIMO (3 tokens): 'Yes'/'Right now' repetido é ruído, não duplicata."""
        for gancho in ("Yes", "Right now"):
            with self.subTest(gancho=gancho):
                idx, momentos = _par(gancho, gancho)
                doc = _rodar_pool(idx, momentos)

                self.assertEqual(len(doc["candidates"]), 2)
                self.assertEqual(doc["metrics"]["fundidos"], 0)
                for c in doc["candidates"]:
                    self.assertNotIn("gancho_duplicado", [r["code"] for r in c["code_risks"]])


class DuracaoTests(unittest.TestCase):
    def test_dur_presente_e_correta_no_contiguo_e_no_montado(self):
        idx = _indice(["zero", "one", "two", "three"])
        contiguo = make_moment(idx, "m001", 1, "u0000", "u0002", 0.5, "one", "motivo")
        self.assertIn("dur", contiguo)
        self.assertAlmostEqual(contiguo["dur"], idx.units[2].end - idx.units[0].start, places=3)

        partes = [
            {"role": "hook", "u_start": "u0000", "u_end": "u0000"},
            {"role": "setup", "u_start": "u0001", "u_end": "u0002"},
            {"role": "payoff", "u_start": "u0003", "u_end": "u0003"},
        ]
        montado = make_moment(idx, "m002", 2, "u0000", "u0003", 0.5, "zero", "motivo", parts=partes)
        self.assertIn("dur", montado)
        self.assertAlmostEqual(montado["dur"], parts_duration(idx, partes), places=3)


class ScoreTests(unittest.TestCase):
    def test_score_e_retencao_e_a_nota_continua_na_flag(self):
        idx = _indice(["one", "two", "three"])
        m1 = make_moment(idx, "m001", 1, "u0000", "u0002", 0.73, "one", "motivo")
        m2 = make_moment(idx, "m002", 2, "u0000", "u0002", 0.61, "one", "motivo")
        m2.pop("score")
        nota = {
            "candidates": [
                {"id": "m001", "nota": 8.0, "motivo": "bom", "sem_nota_ia": False, "origem": "ficha",
                 "retention": {"score": 0.73}, "risks": [], "moment": m1},
                {"id": "m002", "nota": 5.0, "motivo": "medio", "sem_nota_ia": False, "origem": "ficha",
                 "retention": {"score": 0.61}, "risks": [], "moment": m2},
            ]
        }
        ctx = types.SimpleNamespace(
            inputs={"nota": nota}, params={"t_min": 0.0}, episode="ep1", units_key="unidades", idx=idx, run_dir=None,
            c=types.SimpleNamespace(transcript=lambda _episode: Path("ep1.json")),
        )

        saida = moments_md.run(ctx)
        por_id = {m["id"]: m for m in saida["_files"]["moments.json"]["moments"]}
        self.assertAlmostEqual(por_id["m001"]["score"], 0.73, places=4)
        self.assertNotEqual(por_id["m001"]["score"], 0.8)
        self.assertEqual(por_id["m001"]["flags"]["nota"], 8.0)
        self.assertAlmostEqual(por_id["m002"]["score"], 0.61, places=4)
        self.assertEqual(por_id["m002"]["flags"]["nota"], 5.0)

    def test_moments_md_mostra_duracao_tocada(self):
        idx = _indice(["one", "two", "three"])
        m = make_moment(idx, "m001", 1, "u0000", "u0002", 0.5, "one", "motivo")
        m.update(start=100.0, end=175.0, dur=12.0)
        m["flags"] = {"nota": 7.0, "riscos": []}
        md = moments_md.render({"ep1": {"moments": {"moments": [m]}, "pool": None,
                                       "nota_metrics": {"removidos": 0}, "model": "nvidia/test", "health": None}},
                                "campanha", {"ep1": "run1"})

        linha = next(l for l in md.splitlines() if l.startswith("| 1 |"))
        celulas = [c.strip() for c in linha.strip().strip("|").split("|")]
        self.assertEqual(celulas[6], "12 s")
        self.assertIn("Início–fim = janela da história; dur = duração tocada pelo clipe.", md)


if __name__ == "__main__":
    unittest.main()
