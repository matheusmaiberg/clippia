"""Motor de eventos de áudio (gritos e reações): funções puras e fiação na heurística — sem arquivo, rede ou modelo."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.contracts import Unit, UnitIndex  # noqa: E402
from factories.moments import heuristic, signals  # noqa: E402

SR = signals.SR


def _speech(dur: float, amp: float = 0.1, f: float = 200.0, noise: float = 0.004) -> np.ndarray:
    t = np.arange(int(SR * dur)) / SR
    x = amp * np.sin(2 * np.pi * f * t) + noise * np.sin(2 * np.pi * 3000.0 * t)
    return x.astype(np.float32)


def _burst(dur: float, amp: float = 0.9, f: float = 2500.0) -> np.ndarray:
    t = np.arange(int(SR * dur)) / SR
    return (amp * np.sin(2 * np.pi * f * t)).astype(np.float32)


def _clip() -> tuple[np.ndarray, list[tuple[str, float, float]]]:
    """3 unidades de 3 s: u0000 fala; u0001 fala + berro agudo no fim; u0002 fala."""
    x = np.concatenate([_speech(3.0), _speech(2.0), _burst(1.0), _speech(3.0)])
    units = [("u0000", 0.0, 3.0), ("u0001", 3.0, 6.0), ("u0002", 6.0, 9.0)]
    return x, units


class TestAnalyze(unittest.TestCase):
    def test_grito_detectado_no_burst(self):
        x, units = _clip()
        doc = signals.analyze(x, SR, units)
        self.assertEqual(doc["schema"], "signals/1")
        m0 = doc["unidades"]["u0000"]
        m1 = doc["unidades"]["u0001"]
        m2 = doc["unidades"]["u0002"]
        self.assertGreater(m1["pico_db"], 10.0)
        self.assertTrue(m1["grito"])
        self.assertTrue(m1["reacao"])
        self.assertGreater(m1["excitacao"], 0.6)
        self.assertFalse(m0["grito"])
        self.assertFalse(m2["grito"])
        self.assertLess(m0["excitacao"], 0.3)
        self.assertEqual(doc["resumo"]["n_grito"], 1)

    def test_unidade_sem_frames_nao_inventa(self):
        x, units = _clip()
        doc = signals.analyze(x, SR, units + [("u0099", 100.0, 101.0)])
        m = doc["unidades"]["u0099"]
        self.assertFalse(m["grito"])
        self.assertFalse(m["reacao"])
        self.assertEqual(m["excitacao"], 0.0)

    def test_limiar_gs_db_configuravel(self):
        x, units = _clip()
        assert not signals.analyze(x, SR, units, {"gs_db": 40.0})["unidades"]["u0001"]["grito"]

    def test_works_only_with_seams_shape(self):
        # o doc é serializável em JSON (vai direto pra cache)
        import json
        x, units = _clip()
        json.dumps(signals.analyze(x, SR, units))


def _idx() -> UnitIndex:
    texts = ["Emiru found a secret game mode!", "Look at this map it is crazy", "We can build anything here",
             "ExtraEmily picked the weird skin", "This is actually hilarious", "Wait until you see the ending",
             "I did not expect that at all", "That was the best part by far", "Oh my god look at this",
             "And then everything changed", "What a ridiculous finish", "That is the whole story thanks"]
    units, t = [], 0.0
    for k, txt in enumerate(texts):
        units.append(Unit(f"u{k:04d}", k * 10, k * 10 + len(txt.split()), t, t + 3.0, txt))
        t += 3.1
    return UnitIndex(units)


class TestHeuristicWiring(unittest.TestCase):
    def test_reacao_sobe_score_e_vira_categoria(self):
        idx = _idx()
        base = heuristic.find_moments(idx, min_dur=20, max_dur=30, top=1, subjects=["EMIRU"])[0]
        sig = {u.uid: {"excitacao": 0.0, "grito": False, "reacao": False} for u in idx.units}
        sig["u0000"] = {"excitacao": 1.0, "grito": True, "reacao": True}
        sig["u0001"] = {"excitacao": 0.8, "grito": True, "reacao": True}
        boosted = heuristic.find_moments(idx, min_dur=20, max_dur=30, top=1, subjects=["EMIRU"], signals=sig)[0]
        self.assertGreater(boosted["score"], base["score"])
        self.assertEqual(boosted["category"], "reacao")
        self.assertIn("reacao", boosted["reason"])
        self.assertIn("reacao", boosted["flags"]["qualidade"])

    def test_sem_sinais_nao_muda_nada(self):
        idx = _idx()
        a = heuristic.find_moments(idx, min_dur=20, max_dur=30, top=3, subjects=["EMIRU"])
        b = heuristic.find_moments(idx, min_dur=20, max_dur=30, top=3, subjects=["EMIRU"], signals=None)
        self.assertEqual([m["score"] for m in a], [m["score"] for m in b])


if __name__ == "__main__":
    unittest.main()
