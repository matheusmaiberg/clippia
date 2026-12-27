"""EP novo automático: `transcribe` sem wav extrai o áudio da fonte declarada.

Sem isto, todo EP fresco morria no item 1 (wav não encontrado era passo
manual). Com fonte ilegível ou ffmpeg falhando, vale o erro nomeado original.
"""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import sources  # noqa: E402
from core.paths import Campaign  # noqa: E402
from factories.transcribe import cli as TCLI  # noqa: E402


class _CampFake:
    def episode_id(self, ep: str = "") -> str:
        return ep or "ep1"


class ExtracaoWavTests(unittest.TestCase):
    def _args(self):
        return SimpleNamespace(campaign="camp-fake", episode="ep1")

    def test_extraiu_da_fonte_declarada(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "raw.mp4"
            video.write_bytes(b"fake")
            wav = root / "transcricao" / "audio" / "ep1.wav"
            argv_seen = []

            def fake_run(argv, **kw):
                argv_seen.extend(argv)
                Path(argv[-1]).parent.mkdir(parents=True, exist_ok=True)
                Path(argv[-1]).write_bytes(b"wav")
                return subprocess.CompletedProcess(argv, 0, "", "")

            fonte = SimpleNamespace(arquivo=video)
            with mock.patch.object(Campaign, "find", return_value=_CampFake()), \
                    mock.patch.object(sources, "escolher", return_value=fonte), \
                    mock.patch("subprocess.run", side_effect=fake_run):
                ok = TCLI._extrair_wav_do_episodio(self._args(), wav)
            self.assertTrue(ok)
            self.assertTrue(wav.is_file())
            self.assertIn("-vn", argv_seen)
            self.assertIn("pcm_s16le", argv_seen)
            self.assertIn(str(video), argv_seen)

    def test_sem_fonte_legivel_retorna_false_sem_chamar_ffmpeg(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "audio" / "ep1.wav"
            with mock.patch.object(Campaign, "find", return_value=_CampFake()), \
                    mock.patch.object(sources, "escolher", side_effect=SystemExit("sem fontes")), \
                    mock.patch("subprocess.run") as run:
                ok = TCLI._extrair_wav_do_episodio(self._args(), wav)
            self.assertFalse(ok)
            run.assert_not_called()

    def test_ffmpeg_falhou_retorna_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "raw.mp4"
            video.write_bytes(b"fake")
            wav = root / "audio" / "ep1.wav"
            fonte = SimpleNamespace(arquivo=video)
            with mock.patch.object(Campaign, "find", return_value=_CampFake()), \
                    mock.patch.object(sources, "escolher", return_value=fonte), \
                    mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 1, "", "boom")):
                ok = TCLI._extrair_wav_do_episodio(self._args(), wav)
            self.assertFalse(ok)


if __name__ == "__main__":
    unittest.main()
