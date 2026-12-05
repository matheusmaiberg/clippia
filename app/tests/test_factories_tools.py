"""Factories transcribe, cutout e inspecao: só a parte pura (sem baixar modelo, sem rembg, sem faster-whisper)."""
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402

from core.paths import Campaign  # noqa: E402
from factories.cutout import cutout  # noqa: E402
from factories.inspecao.words import words_in_range  # noqa: E402
from factories.transcribe import cli as tcli  # noqa: E402
from factories.transcribe import transcribe as T  # noqa: E402

FACTORIES = Path(__file__).resolve().parents[1] / "factories"


def fake_seg(start, end, text, words):
    ws = [types.SimpleNamespace(word=w, start=s, end=e, probability=0.9) for w, s, e in words]
    return types.SimpleNamespace(start=start, end=end, text=text, words=ws)


class TestTranscribePuro(unittest.TestCase):
    def test_srt_timestamp(self):
        self.assertEqual(T.srt_ts(3661.5), "01:01:01,500")
        self.assertEqual(T.srt_ts(0), "00:00:00,000")

    def test_seg_to_dict_aplica_offset_e_arredonda(self):
        sg = fake_seg(1.0, 2.0, " oi ", [(" oi", 1.0, 1.5)])
        d = T.seg_to_dict(sg, 300.0)
        self.assertEqual(d["start"], 301.0)
        self.assertEqual(d["text"], "oi")
        self.assertEqual(d["words"][0], {"w": " oi", "s": 301.0, "e": 301.5, "p": 0.9})

    def test_blocos_cortam_no_silencio(self):
        sr = T.SR
        # 130 s de ruído com um silêncio perfeito em 60 s; bloco alvo = 60 s => corte cai no silêncio
        rng = np.random.default_rng(0)
        a = (rng.random(130 * sr).astype(np.float32) - 0.5) * 0.2
        a[int(55 * sr):int(65 * sr)] = 0.0
        cuts = T.block_cuts(a, block=60)
        self.assertEqual(cuts[0], 0.0)
        self.assertAlmostEqual(cuts[-1], 130.0, places=3)
        self.assertGreaterEqual(len(cuts), 3)
        self.assertTrue(55 <= cuts[1] <= 65, cuts)

    def test_um_bloco_quando_curto(self):
        a = np.zeros(10 * T.SR, dtype=np.float32)
        self.assertEqual(T.block_cuts(a, block=300), [0.0, 10.0])

    def test_merge_numera_e_escreve_atomico(self):
        with tempfile.TemporaryDirectory() as td:
            bd, out = Path(td) / "blocks", Path(td) / "out"
            bd.mkdir()
            for i, txt in enumerate(["b um", "b dois"]):
                T.write_atomic(bd / f"blk_{i:04d}.json", json.dumps({"block": i, "segments": [
                    {"start": i * 10.0, "end": i * 10.0 + 2, "text": txt, "words": []}]}))
            (bd / "lixo.json").write_text("{}", encoding="utf-8")        # só blk_*.json entram
            segs = T.merge_blocks(bd)
            self.assertEqual([s["id"] for s in segs], [0, 1])
            T.write_outputs(out, "episodio", segs, 20.0)
            doc = json.loads((out / "episodio.json").read_text(encoding="utf-8"))
            self.assertEqual(doc["duration"], 20.0)
            self.assertEqual(len(doc["segments"]), 2)
            srt = (out / "episodio.srt").read_text(encoding="utf-8")
            self.assertTrue(srt.startswith("1\n00:00:00,000 --> 00:00:02,000\nb um\n\n2\n00:00:10,000"))
            self.assertEqual((out / "episodio.txt").read_text(encoding="utf-8"), "[0|0.0] b um\n[1|10.0] b dois\n")
            self.assertEqual([p.name for p in out.glob("*.tmp")], [])      # nada de .tmp sobrando

    def test_load_wav_limit_e_formato(self):
        import wave
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "a.wav"
            with wave.open(str(p), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(T.SR)
                w.writeframes((np.ones(T.SR * 3, dtype=np.int16) * 16384).tobytes())
            self.assertAlmostEqual(len(T.load_wav(p)) / T.SR, 3.0)
            a = T.load_wav(p, limit=1.0)
            self.assertAlmostEqual(len(a) / T.SR, 1.0)
            self.assertAlmostEqual(float(a[0]), 0.5, places=3)
            p2 = Path(td) / "b.wav"
            with wave.open(str(p2), "wb") as w:
                w.setnchannels(2); w.setsampwidth(2); w.setframerate(T.SR)
                w.writeframes(b"\0\0" * 4)
            with self.assertRaises(SystemExit):
                T.load_wav(p2)

    def test_cli_limit_nao_sobrescreve_episodio(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as td:
            c = Campaign(root=Path(td))
            with patch("core.paths.Campaign.find", return_value=c):
                a = types.SimpleNamespace(wav="x.wav", out="saida", campaign="c", episode="episodio", name="", limit=20.0, tag=None)
                wav, out, bdir, name = tcli.resolve_paths(a)
                self.assertEqual(name, "teste_limit20")
                self.assertEqual(bdir.name, "blocks_limit20")
                a.limit = 0
                _, _, bdir, name = tcli.resolve_paths(a)
                self.assertEqual((name, bdir), ("episodio", None))


class TestFactoryContrato(unittest.TestCase):
    def test_factory_json_e_register(self):
        for nome in ("transcribe", "cutout", "inspecao"):
            d = json.loads((FACTORIES / nome / "factory.json").read_text(encoding="utf-8"))
            self.assertEqual(d["schema"], "factory/1")
            self.assertEqual(d["nome"], nome)
            for k in ("camada", "descricao", "entradas", "saidas", "versao"):
                self.assertIn(k, d)
            self.assertIn("def register(sub)", (FACTORIES / nome / "cli.py").read_text(encoding="utf-8"))


class TestCutoutPuro(unittest.TestCase):
    def test_caixa_e_nomes(self):
        from PIL import Image
        alpha = Image.new("L", (20, 10), 0)
        alpha.paste(255, (5, 2, 12, 8))
        self.assertEqual(cutout.crop_box(alpha), (5, 2, 12, 8))
        alpha2 = Image.new("L", (4, 4), 10)                 # abaixo do limiar: nada detectado
        self.assertIsNone(cutout.crop_box(alpha2))
        png, prev = cutout.output_paths(Path("x/foto.jpeg"), Path("saida"))
        self.assertEqual((png.name, prev.name, prev.parent.name), ("foto.png", "foto.jpg", "_preview"))
        self.assertNotIn("rembg", sys.modules)             # import preguiçoso: a suíte não carrega o modelo


class TestWords(unittest.TestCase):
    def test_intervalo_e_quebra_na_pontuacao(self):
        doc = {"segments": [{"words": [
            {"w": " Hi", "s": 0.0, "e": 0.2}, {"w": " there.", "s": 0.3, "e": 0.6},
            {"w": " Next", "s": 1.0, "e": 1.2}, {"w": " one", "s": 1.3, "e": 1.5}, {"w": " out", "s": 9.0, "e": 9.2}]}]}
        self.assertEqual(words_in_range(doc, 0.0, 2.0), ["Hi@0.00 there.@0.30", "Next@1.00 one@1.30"])
        self.assertEqual(words_in_range(doc, 50, 60), [])


if __name__ == "__main__":
    unittest.main()
