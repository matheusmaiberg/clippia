"""T1.2: reparo das lacunas de fala perdida (planejamento, merge, preview e --apply)."""
from __future__ import annotations

import json
import math
import struct
import sys
import tempfile
import types
import unittest
import wave
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.paths import Campaign  # noqa: E402
from factories.transcribe import repair  # noqa: E402


def _wav(path: Path, parts: list[tuple[float, float]], sr: int = 16000) -> None:
    frames = bytearray()
    for secs, amp in parts:
        for i in range(int(round(secs * sr))):
            frames += struct.pack("<h", int(round(32767 * amp * math.sin(2 * math.pi * 440 * i / sr))))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(frames))


def _seg(a: float, b: float, text: str, words: list[dict] | None = None) -> dict:
    return {"start": a, "end": b, "text": text,
            "words": words if words is not None else [{"w": " " + text, "s": a, "e": b, "p": 0.9}]}


def _words(a: float, b: float, n: int, prefix: str = "w") -> list[dict]:
    step = (b - a) / n
    return [{"w": f" {prefix}{k}", "s": round(a + k * step, 3), "e": round(a + (k + 1) * step, 3), "p": 0.9}
            for k in range(n)]


class PlanTests(unittest.TestCase):
    def test_padding_nao_corta_segmento_e_funde_janelas(self):
        doc = {"duration": 80, "segments": [
            _seg(0, 10, "A"), _seg(20, 25, "B"), _seg(32, 36, "C"), _seg(60, 70, "D")]}
        health = {"gaps": [
            {"start": 25, "end": 32, "dur": 7, "tipo": "fala_perdida"},
            {"start": 31, "end": 33, "dur": 2, "tipo": "silencio"},        # ignorada
            {"start": 40, "end": 46, "dur": 6, "tipo": "fala_perdida"}]}
        got = repair.plan(doc, health, total=80, pad=2)
        # 23-34 encosta em B (20) e C (36) -> 20-36; 38-48 fica separada
        self.assertEqual([(w["start"], w["end"]) for w in got], [(20.0, 36.0), (38.0, 48.0)])

    def test_merge_remove_so_quem_toca_a_janela(self):
        doc = {"duration": 80, "segments": [_seg(0, 10, "A"), _seg(20, 25, "B"), _seg(60, 70, "C")]}
        novos = [_seg(25, 30, "N1"), _seg(30, 35, "N2")]
        out = repair.merge(doc, [{"start": 20, "end": 36, "dur": 16}], novos)
        self.assertEqual([s["text"] for s in out["segments"]], ["A", "N1", "N2", "C"])
        self.assertEqual([s["id"] for s in out["segments"]], [0, 1, 2, 3])
        self.assertEqual(out["segments"][0]["words"], doc["segments"][0]["words"])
        self.assertEqual(doc["segments"][1]["text"], "B")                  # entrada não é mutada


class RunTests(unittest.TestCase):
    def _setup(self, td: str) -> tuple[Campaign, Path, Path]:
        root = Path(td)
        (root / "transcricao").mkdir()
        segs = [_seg(float(k), k + 1.0, f"p{k}", _words(k, k + 1.0, 1, "p")) for k in range(20)]
        doc = {"duration": 60.0, "segments": segs}
        (root / "transcricao" / "ep.json").write_text(json.dumps(doc), encoding="utf-8")
        _wav(root / "transcricao" / "audio" / "ep.wav", [(20.0, 0.30), (15.0, 0.30), (25.0, 0.0)])
        c = Campaign(root=root)
        return c, c.transcript("ep"), c.audio("ep")

    @staticmethod
    def _fake(wav, windows, **kw):
        # contexto 15-20 + 60 palavras em 20-35 (4 palavras/s)
        return [_seg(15, 20, "contexto", _words(15, 20, 5, "p")),
                _seg(20, 35, "fala recuperada", _words(20, 35, 60, "n"))]

    def test_preview_nao_toca_na_transcricao_e_mostra_gate(self):
        with tempfile.TemporaryDirectory() as td:
            c, src, wav = self._setup(td)
            original = src.read_text(encoding="utf-8")
            r = repair.run(c, wav, c.transcricao, "ep", transcribe_fn=self._fake)
            self.assertEqual(r["windows"], 1)
            self.assertEqual((r["antes"]["status"], r["depois"]["status"]), ("erro", "ok"))
            self.assertEqual(r["depois"]["fala_perdida_s"], 0.0)
            self.assertEqual(r["recuperado_s"], 15.0)
            self.assertAlmostEqual(r["gaps"][0]["words_s"], 4.0, places=2)
            preview = json.loads(Path(r["preview"]).read_text(encoding="utf-8"))
            self.assertEqual(preview["schema"], "transcript_repair/1")
            self.assertEqual(preview["params"]["beam_size"], 5)
            self.assertFalse(preview["params"]["vad_filter"])
            self.assertFalse(preview["params"]["condition_on_previous_text"])
            self.assertEqual(src.read_text(encoding="utf-8"), original)
            self.assertFalse((c.transcricao / "ep.v1.json").exists())

    def test_apply_faz_backup_e_reescreve_json_srt_txt(self):
        with tempfile.TemporaryDirectory() as td:
            c, src, wav = self._setup(td)
            original = json.loads(src.read_text(encoding="utf-8"))
            r = repair.run(c, wav, c.transcricao, "ep", transcribe_fn=self._fake, apply=True)
            novo = json.loads(src.read_text(encoding="utf-8"))
            backup = json.loads(Path(r["backup"]).read_text(encoding="utf-8"))
            self.assertEqual(backup, original)
            self.assertTrue((c.transcricao / "ep.srt").exists())
            self.assertIn("fala recuperada", (c.transcricao / "ep.txt").read_text(encoding="utf-8"))
        self.assertEqual(novo["duration"], 60.0)
        self.assertEqual([s["id"] for s in novo["segments"]], list(range(len(novo["segments"]))))
        self.assertIn("fala recuperada", " ".join(s["text"] for s in novo["segments"]))
        # a última palavra do reparo (35 s) é a última coberta; 35-60 era silêncio e continua sem texto
        self.assertAlmostEqual(max(w["e"] for s in novo["segments"] for w in s["words"]), 35.0, places=2)

    def test_sem_lacuna_nao_chama_transcritor(self):
        with tempfile.TemporaryDirectory() as td:
            c = Campaign(root=Path(td))
            (c.transcricao).mkdir(parents=True)
            (c.transcricao / "ok.json").write_text(json.dumps({"duration": 10, "segments": [
                _seg(0, 10, "tudo transcrito", _words(0, 10, 20))]}), encoding="utf-8")
            _wav(c.audio("ok"), [(10.0, 0.30)])

            def nunca(*a, **k):
                raise AssertionError("não deveria transcrever")
            r = repair.run(c, c.audio("ok"), c.transcricao, "ok", transcribe_fn=nunca)
        self.assertEqual(r["windows"], 0)


class ResolvePathsTests(unittest.TestCase):
    def test_episodio_default_vira_a_unica_live(self):
        from factories.transcribe import cli
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "documentos").mkdir()
            (root / "documentos" / "fontes.yaml").write_text(
                "fontes:\n  benavidez:\n    arquivo: raw.mp4\n", encoding="utf-8")
            c = Campaign(root=root)
            a = types.SimpleNamespace(campaign="x", episode="episodio", name="", tag="", wav="", limit=0)
            with mock.patch("core.paths.Campaign.find", return_value=c):
                wav, out, bdir, name = cli.resolve_paths(a)
        self.assertEqual(name, "benavidez")
        self.assertEqual(wav.name, "benavidez.wav")
        self.assertEqual(out, c.transcricao)


if __name__ == "__main__":
    unittest.main()
