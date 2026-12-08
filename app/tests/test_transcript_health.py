"""T1.1: saúde da transcrição (lacunas de fala perdida, silêncio, repetições e gate)."""
from __future__ import annotations

import json
import math
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories import stages  # noqa: E402,F401  (registra o estágio `units`)
from core import transcript_health as th  # noqa: E402
from core.paths import Campaign  # noqa: E402


def _wav(path: Path, parts: list[tuple[float, float]], sr: int = 16000) -> None:
    """parts = [(segundos, amplitude)]; amplitude 0 = silêncio, >0 = tom 440 Hz."""
    frames = bytearray()
    for secs, amp in parts:
        n = int(round(secs * sr))
        for i in range(n):
            v = int(round(32767 * amp * math.sin(2 * math.pi * 440 * i / sr)))
            frames += struct.pack("<h", v)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(frames))


def _transcript(words: list[tuple[str, float, float]], duration: float) -> dict:
    return {"duration": duration,
            "segments": [{"start": words[0][1] if words else 0, "end": words[-1][2] if words else 0,
                          "text": " ".join(w[0] for w in words),
                          "words": [{"w": " " + w, "s": s, "e": e, "p": 0.9} for w, s, e in words]}]}


class SyntheticTests(unittest.TestCase):
    def _campaign(self, td: str) -> Campaign:
        root = Path(td)
        (root / "transcricao").mkdir()
        words = [(f"p{k}", float(k), k + 1.0) for k in range(20)]       # 20 s transcritos
        (root / "transcricao" / "ep.json").write_text(
            json.dumps(_transcript(words, 60.0)), encoding="utf-8")
        _wav(root / "transcricao" / "audio" / "ep.wav",
             [(20.0, 0.30), (15.0, 0.30), (25.0, 0.0)])                  # fala, fala não transcrita, silêncio
        return Campaign(root=root)

    def test_fala_perdida_vs_silencio(self):
        with tempfile.TemporaryDirectory() as td:
            h = th.load(self._campaign(td), "ep")
        self.assertEqual([(g["start"], g["end"], g["tipo"]) for g in h["gaps"]],
                         [(20.0, 35.0, "fala_perdida"), (35.0, 60.0, "silencio")])
        self.assertGreater(h["gaps"][0]["rms_db"], h["gaps"][1]["rms_db"] + 20)
        self.assertAlmostEqual(h["gaps"][0]["rms_db"], h["speech_db"], delta=1.0)
        self.assertEqual(h["fala_perdida_s"], 15.0)
        self.assertAlmostEqual(h["speech_ratio"], 0.75, places=3)
        self.assertEqual(h["gate"]["status"], "erro")
        self.assertEqual(h["gate"]["janelas"], [{"start": 20.0, "end": 35.0, "dur": 15.0}])

    def test_sem_wav_nao_inventa_classificacao(self):
        with tempfile.TemporaryDirectory() as td:
            c = self._campaign(td)
            (c.audio("ep")).unlink()
            h = th.load(c, "ep")
        self.assertTrue(all(g["tipo"] == "indefinido" for g in h["gaps"]))
        self.assertEqual(h["status"], "aviso")          # 40 s sem classificar = acima de 2 %
        self.assertIn("não classificadas", h["gate"]["motivos"][0])

    def test_cache_invalida_quando_a_transcricao_muda(self):
        with tempfile.TemporaryDirectory() as td:
            c = self._campaign(td)
            h1 = th.load(c, "ep")
            k1 = h1["source"]["key"]
            h2 = th.load(c, "ep")
            self.assertEqual(h2["source"]["key"], k1)
            p = c.transcript("ep")
            doc = json.loads(p.read_text(encoding="utf-8"))
            doc["duration"] = 61.0
            p.write_text(json.dumps(doc), encoding="utf-8")
            self.assertNotEqual(th.load(c, "ep")["source"]["key"], k1)


class RepetitionTests(unittest.TestCase):
    def test_alucinacao_entra_e_frase_curta_legitima_fica_fora(self):
        items = [
            {"uid": "u0129", "start": 379.3, "end": 380.7,
             "text": "David Benavidez, Zurdo Ramirez, Opeta, David Benavidez, Zurdo Ramirez, Opeta, David Benavidez,"},
            {"uid": "u0230", "start": 912.1, "end": 913.4, "text": "Oh got it got it got it."},
            {"uid": "u0001", "start": 0.0, "end": 2.0, "text": "texto normal sem repetição nenhuma aqui"},
        ]
        got = th.repetitions(items)
        self.assertEqual([r["id"] for r in got], ["u0129"])
        self.assertLess(got[0]["ratio"], 0.45)


class BenavidezTests(unittest.TestCase):
    def test_lacunas_e_gate_do_episodio_real(self):
        """Episódio real david-benavidez/benavidez — dados regenerados em 2026-12-07 com reparo de lacunas.
        Transcrição saudável: 1 gap de fala_perdida (23,8s), speech_ratio 0,984, sem repetições."""
        try:
            c = Campaign.find("david-benavidez")
            h = th.load(c, "benavidez")
        except SystemExit:
            self.skipTest("campanha david-benavidez não está nesta máquina")
        self.assertEqual(h["status"], "ok")
        self.assertEqual(len(h["gaps"]), 1)
        self.assertAlmostEqual(h["gaps"][0]["dur"], 23.8, delta=0.1)
        self.assertEqual(h["gaps"][0]["tipo"], "fala_perdida")
        self.assertAlmostEqual(h["fala_perdida_s"], 23.8, delta=0.1)
        self.assertAlmostEqual(h["speech_db"], -23.42, delta=0.05)
        self.assertAlmostEqual(h["speech_ratio"], 0.984, delta=0.002)
        self.assertEqual(h["repeticoes"], [])
        self.assertEqual(h["gate"]["status"], "ok")
        self.assertEqual(len(h["gate"]["janelas"]), 1)
        self.assertAlmostEqual(h["gate"]["janelas"][0]["start"], 639.5, delta=0.1)
        self.assertAlmostEqual(h["gate"]["janelas"][0]["end"], 663.3, delta=0.1)
        # Capítulo com menor speech_ratio agora é "His Next 3 Fights..." (0,687)
        worst = min(h["capitulos"], key=lambda c: c["speech_ratio"])
        self.assertEqual(worst["title"], "His Next 3 Fights: Opetaia, Usyk & Beterbiev")
        self.assertAlmostEqual(worst["speech_ratio"], 0.687, delta=0.005)


class SwarmGateTests(unittest.TestCase):
    def _campaign(self, td: str) -> Campaign:
        root = Path(td)
        (root / "transcricao").mkdir()
        words = [(f"p{k}", float(k), k + 1.0) for k in range(20)]
        (root / "transcricao" / "ep.json").write_text(json.dumps(_transcript(words, 60.0)), encoding="utf-8")
        _wav(root / "transcricao" / "audio" / "ep.wav", [(20.0, 0.30), (15.0, 0.30), (25.0, 0.0)])
        return Campaign(root=root)

    def test_run_graph_bloqueia_e_override_fica_no_run_json(self):
        import types
        from factories.agents.swarm import runner
        with tempfile.TemporaryDirectory() as td:
            c = self._campaign(td)
            run = c.runs / "20261207-000000_swarm"
            run.mkdir(parents=True)
            client = types.SimpleNamespace(cache_ns="", provider="nvidia",
                                           budget=types.SimpleNamespace(session=0))
            graph = {"schema": "swarm/1", "params": {}, "phases": []}
            with self.assertRaises(SystemExit) as ctx:
                runner.run_graph(c, "ep", run, graph, client, {}, {})
            self.assertIn("transcrição reprovada", str(ctx.exception))
            meta = json.loads((run / "run.json").read_text(encoding="utf-8"))
            self.assertTrue(meta["health"]["blocked"])
            self.assertFalse(meta["health"]["override"])

            res = runner.run_graph(c, "ep", run, graph, client, {}, {}, ignore_health=True)
            meta = json.loads((run / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(res["requests"], 0)
        self.assertTrue(meta["health"]["override"])
        self.assertFalse(meta["health"]["blocked"])


if __name__ == "__main__":
    unittest.main()
