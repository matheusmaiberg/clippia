"""F11.6 / M1-M3 — correções das métricas do swarm.

Fixtures sintéticas em pasta temporária: ZERO rede e ZERO escrita em campanha real.
Cobre a banda nos layouts novo/legado (M1), o top-10 na mesma ordem do G11 (M2) e as
faixas de duração derivadas da campanha (M3).
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.atomicio import read_json, read_phase  # noqa: E402
from core.contracts import SCHEMA_UNITS, Unit, UnitIndex  # noqa: E402
from core.paths import Campaign  # noqa: E402
from factories.agents.swarm.agentes import metrics, topo  # noqa: E402
from factories.agents.swarm.cli import _ler_rotulos  # noqa: E402
from factories.stages.units import DEFAULTS as UNITS_DEFAULTS, build_units  # noqa: E402


CHAPTERS = [{"title": "tudo", "start": 0.0, "end": 1000.0}]
RUN_REAL = Path(r"C:\Users\mathe\Videos\Cortes\podcast\inside-deal\ryan-serhant")


def _idx(n: int = 12) -> UnitIndex:
    """Índice sintético; as unidades não precisam alinhar com a duração dos momentos."""
    units = [Unit(f"u{i:03d}", i, i, i * 10.0, (i + 1) * 10.0, "A clean hook")
             for i in range(n)]
    return UnitIndex(units)


def _write_phase(run: Path, pid: str, data: dict) -> None:
    run.mkdir(parents=True, exist_ok=True)
    (run / f"{pid}.phase.json").write_text(json.dumps({"data": data}), encoding="utf-8")


def _momento(mid: str, rank: int | None = None, nota: float = 8.0,
             retencao: float = 0.5, pos: int = 0) -> dict:
    m = {
        "id": mid,
        "u_start": "u000",
        "u_end": "u002",
        "start": float(pos * 100),
        "end": float(pos * 100 + 30),
        "dur": 30.0,
        "hook": "A clean hook",
        "flags": {"nota": nota, "retencao": retencao},
    }
    if rank is not None:
        m["rank"] = rank
    return m


class BandaLayoutTests(unittest.TestCase):
    """M1 — a banda do `metrics.json` vem da campanha, também no layout legado."""

    def _campanha(self, tmp: Path, layout: str) -> tuple[Campaign, Path]:
        root = tmp / "camp"
        root.mkdir(parents=True)
        if layout == "novo":
            config = root / ".clippia" / "campanha.json"
            config.parent.mkdir(parents=True)
            run = config.parent / "runs" / "R1"
        else:
            config = root / "campanha.json"
            run = root / "runs" / "R1"
        config.write_text(json.dumps({"dur_min": 25, "dur_max": 37, "dur_alvo": 30}), encoding="utf-8")
        run.mkdir(parents=True)
        c = Campaign(root=root)
        self.assertEqual(c.runs, run.parent)
        return c, run

    def test_banda_da_campanha_no_layout_legado_e_no_novo(self):
        for layout in ("legado", "novo"):
            with self.subTest(layout=layout), tempfile.TemporaryDirectory() as td:
                c, run = self._campanha(Path(td), layout)
                self.assertEqual(metrics.banda_duracao(run), (25.0, 37.0, 30.0))

                doc = metrics.compute(run, _idx(), CHAPTERS, c=c)
                self.assertEqual(doc["banda"], {"min": 25.0, "max": 37.0, "alvo": 30.0})

                # O fallback sem `c` também precisa reconhecer o layout legado.
                fallback = metrics.compute(run, _idx(), CHAPTERS)
                self.assertEqual(fallback["banda"], {"min": 25.0, "max": 37.0, "alvo": 30.0})

                metrics_path = run / "metrics.json"
                metrics_path.write_text(json.dumps(doc), encoding="utf-8")
                gravado = json.loads(metrics_path.read_text(encoding="utf-8"))
                self.assertEqual(gravado["banda"], {"min": 25.0, "max": 37.0, "alvo": 30.0})


class Top10IaTests(unittest.TestCase):
    """M2 — `top10_ia` é exatamente a lista avaliada pelo G11."""

    def _run(self, tmp: Path, momentos: list[dict], notas: dict[str, float]) -> Path:
        run = tmp / "run"
        run.mkdir(parents=True)
        (run / "moments.json").write_text(json.dumps({
            "schema": "moments/1", "episode": "ep1", "moments": momentos,
        }), encoding="utf-8")
        cands = [{"id": mid, "nota": nota, "sem_nota_ia": False}
                 for mid, nota in notas.items()]
        _write_phase(run, "nota", {"candidates": cands})
        return run

    def test_com_rank_usa_a_ordem_do_g11_e_nao_o_id(self):
        esperado = ["m112", "m842", "m021", "m899", "m761",
                    "m743", "m432", "m786", "m059", "m261"]
        extras = ["m391", "m297"]
        # A lista no arquivo pode vir embaralhada: com `rank`, o G11 manda.
        momentos = [_momento(mid, rank=rank, nota=8.0, pos=rank - 1)
                    for rank, mid in enumerate(esperado + extras, start=1)]
        momentos.reverse()
        notas = {m["id"]: 8.0 for m in momentos}
        with tempfile.TemporaryDirectory() as td:
            run = self._run(Path(td), momentos, notas)
            doc = metrics.compute(run, _idx(), CHAPTERS)

        self.assertEqual(doc["nota_rotulos"]["top10_ia"], esperado)
        self.assertEqual(doc["nota_rotulos"]["top10_ia"],
                         [m["id"] for m in doc["g11"]["momentos"]])
        self.assertNotEqual(doc["nota_rotulos"]["top10_ia"], sorted(esperado))

    def test_sem_rank_usa_nota_retencao_e_id_como_o_g11(self):
        por_id = {
            "mA": (9.0, 0.8), "mB": (9.0, 0.2), "mC": (9.0, 0.8),
            "mD": (8.0, 0.9), "mE": (8.0, 0.3), "mF": (8.0, 0.1),
            "mG": (7.0, 0.9), "mH": (7.0, 0.2), "mI": (6.0, 0.9),
            "mJ": (5.0, 0.9), "mK": (4.0, 0.9), "mL": (3.0, 0.9),
        }
        momentos = [_momento(mid, nota=nota, retencao=retencao, pos=i)
                    for i, (mid, (nota, retencao)) in enumerate(reversed(list(por_id.items())))]
        notas = {mid: nota for mid, (nota, _retencao) in por_id.items()}
        with tempfile.TemporaryDirectory() as td:
            run = self._run(Path(td), momentos, notas)
            doc = metrics.compute(run, _idx(), CHAPTERS)

        esperado = ["mA", "mC", "mB", "mD", "mE", "mF", "mG", "mH", "mI", "mJ"]
        self.assertEqual(doc["nota_rotulos"]["top10_ia"], esperado)
        self.assertEqual(doc["nota_rotulos"]["top10_ia"],
                         [m["id"] for m in topo._ordem_nota(momentos)[:topo.TOP_N]])
        self.assertEqual(doc["nota_rotulos"]["top10_ia"],
                         [m["id"] for m in doc["g11"]["momentos"]])


class DiversidadeBandaTests(unittest.TestCase):
    """M3 — com banda configurada, as faixas (e o D) vêm da campanha."""

    def _run(self, tmp: Path) -> Path:
        run = tmp / "run"
        cands = []
        for i, dur in enumerate((27.0, 31.0, 35.0)):
            cands.append({
                "id": f"m{i + 1:03d}",
                "dur": dur,
                "moment": {"start": i * 100.0, "end": i * 100.0 + dur,
                           "hook": "50 million dollars", "overlay": []},
            })
        _write_phase(run, "episode_map", {"people": [], "candidates": [], "stories": []})
        _write_phase(run, "pool", {"candidates": cands, "metrics": {"listados": len(cands)}})
        return run

    def test_sem_banda_configurada_o_diversity_e_o_banda_sao_o_golden(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            c = Campaign(root=tmp / "camp")
            c.root.mkdir()
            run = self._run(tmp)
            doc = metrics.compute(run, _idx(), CHAPTERS, c=c)

        esperado_diversity = ('{"D": 0.183, "H_cap": 0.0, "people": 0, '
                               '"hook_types": ["numero"], "hook_types_n": 1, '
                               '"dur_bands": {"25-35": 2, "35-50": 1, "50-60": 0}, '
                               '"dur_bands_ok": 2}')
        self.assertEqual(json.dumps(doc["diversity"], ensure_ascii=False), esperado_diversity)
        self.assertEqual(json.dumps(doc["banda"], ensure_ascii=False),
                         '{"min": 25.0, "max": 60.0, "alvo": 60.0}')

    def test_com_banda_configurada_as_faixas_e_o_d_vem_da_campanha(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            root = tmp / "camp"
            root.mkdir()
            (root / "campanha.json").write_text(
                json.dumps({"dur_min": 25, "dur_max": 37, "dur_alvo": 30}), encoding="utf-8")
            c = Campaign(root=root)
            run = self._run(tmp)
            doc = metrics.compute(run, _idx(), CHAPTERS, c=c)

        self.assertEqual(doc["banda"], {"min": 25.0, "max": 37.0, "alvo": 30.0})
        self.assertEqual(doc["diversity"]["dur_bands"],
                         {"25-29": 1, "29-33": 1, "33-37": 1})
        self.assertEqual(doc["diversity"]["dur_bands_ok"], 3)
        self.assertEqual(doc["diversity"]["D"], 0.25)


def _diferencas(a, b, caminho: str = "") -> list[str]:
    """Caminhos das chaves/valores diferentes entre dois JSON (listas contam como um valor)."""
    if type(a) is not type(b):
        return [caminho or "$"]
    if isinstance(a, dict):
        out: list[str] = []
        for k in sorted(set(a) | set(b)):
            p = f"{caminho}.{k}" if caminho else k
            if k not in a or k not in b:
                out.append(p)
            else:
                out.extend(_diferencas(a[k], b[k], p))
        return out
    return [] if a == b else [caminho or "$"]


@unittest.skipUnless(RUN_REAL.is_dir(), "run real de regressão não está disponível nesta máquina")
class RegressaoRunRealTests(unittest.TestCase):
    """Recalcula o run real em memória, sem gravar nada na campanha."""

    def test_a_regressao_muda_somente_o_top10_ia(self):
        from core import chapters as chapters_core

        c = Campaign(root=RUN_REAL)
        run = c.runs / "20261212-093804_swarm"
        episode = "ep1"
        transcript = read_json(c.transcript(episode))
        idx = UnitIndex.from_doc({
            "schema": SCHEMA_UNITS,
            "units": build_units(transcript, **UNITS_DEFAULTS),
        })
        ep_ph = read_phase(run, "episode_map") or {}
        itens = []
        for ch in (ep_ph.get("data") or {}).get("chapters") or []:
            a, b = ch.get("u_start"), ch.get("u_end")
            if a in idx.pos and b in idx.pos:
                itens.append({"title": ch.get("title"),
                              "start": idx.units[idx.pos[a]].start,
                              "end": idx.units[idx.pos[b]].end})
        chapters = chapters_core._norm(itens)
        gold_p = c.avaliacao / "gold.json"
        gold = read_json(gold_p) if gold_p.exists() else None
        rotulos, _avisos = _ler_rotulos(c.rotulos)
        health_p = c.interno / "transcript_health" / f"{episode}.json"
        health = read_json(health_p) if health_p.exists() else None

        atual = read_json(run / "metrics.json")
        recalculado = metrics.compute(run, idx, chapters, gold, rotulos=rotulos,
                                       health=health, c=c)

        self.assertEqual(recalculado["banda"], {"min": 25.0, "max": 60.0, "alvo": 60.0})
        self.assertEqual(recalculado["g11"]["passaram"], 6)
        self.assertEqual(recalculado["g11"]["por_check"]["fala_perdida"], 10)
        self.assertTrue(recalculado["g11"]["fala_perdida_medido"])
        self.assertEqual([f["id"] for f in recalculado["g11"]["falhas"]],
                         ["m842", "m899", "m786", "m059"])
        self.assertEqual(recalculado["nota_rotulos"]["top10_ia"],
                         ["m112", "m842", "m021", "m899", "m761",
                          "m743", "m432", "m786", "m059", "m261"])
        self.assertEqual(_diferencas(atual, recalculado),
                         ["funnel.pool.sinais", "g11.fala_perdida_medido", "nota_rotulos.top10_ia"])


if __name__ == "__main__":
    unittest.main()
