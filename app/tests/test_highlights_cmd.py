"""Comando `highlights`: resolve o vídeo do episódio em bruto/ (ambíguo = erro nomeado) e grava o par em transcricao/audio/."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from factories.reference import reference as RF


class _CampFake:
    def __init__(self, root: Path, ep: str = "ep1", n_lives: int = 2):
        self.root = root
        self.bruto = root / "bruto"
        self.transcricao = root / "transcricao"
        self._ep = ep
        self._n = n_lives

    def episode_id(self, episode: str = "") -> str:
        return self._ep

    def n_lives(self) -> int:
        return self._n


class EpisodeVideoTests(unittest.TestCase):
    def test_unico_video_e_resolvido(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = _CampFake(Path(tmp))
            c.bruto.mkdir(parents=True)
            (c.bruto / "raw.mp4").touch()
            self.assertEqual(RF.episode_video(c), c.bruto / "raw.mp4")

    def test_dois_videos_e_erro_nomeando_candidatos(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = _CampFake(Path(tmp))
            c.bruto.mkdir(parents=True)
            (c.bruto / "raw.mp4").touch()
            (c.bruto / "outro.mp4").touch()
            with self.assertRaises(SystemExit) as cm:
                RF.episode_video(c)
            self.assertIn("raw.mp4", str(cm.exception))
            self.assertIn("outro.mp4", str(cm.exception))

    def test_nenhum_video_e_erro_nomeado(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = _CampFake(Path(tmp))
            c.bruto.mkdir(parents=True)
            with self.assertRaises(SystemExit) as cm:
                RF.episode_video(c)
            self.assertIn("nenhum vídeo", str(cm.exception))


class HighlightsCmdTests(unittest.TestCase):
    def _rodar(self, c, *, per_minute_arg, top_k_arg, eng_pm, eng_topk):
        chamadas = {}

        def fake_sheet(video, out_dir, top_k=24, per_minute=None):
            chamadas["video"] = video
            chamadas["out_dir"] = Path(out_dir)
            chamadas["top_k"] = top_k
            chamadas["per_minute"] = per_minute
            Path(out_dir).mkdir(parents=True, exist_ok=True)
            (Path(out_dir) / "highlights.jpg").write_bytes(b"\xff\xd8fake")
            (Path(out_dir) / "highlights.json").write_text('{"schema": "sheet/1", "frames": []}', encoding="utf-8")
            return {"sheet": str(Path(out_dir) / "highlights.jpg"), "manifest": str(Path(out_dir) / "highlights.json"),
                    "n_picks": 0, "n_selected": 0, "duration_s": 100.0,
                    "per_minute": per_minute, "bucket_s": None}

        original = (RF.highlights_sheet, RF.Campaign.find)
        from core import sources as _sources
        orig_sources_load = _sources.load
        try:
            _sources.load = lambda camp: [object()] * c.n_lives()  # type: ignore[assignment]
            RF.highlights_sheet = fake_sheet
            RF.Campaign.find = staticmethod(lambda name: c)  # type: ignore[attr-defined]
            # settings fake
            import core.settings as st
            orig_load = st.load
            class _E:  # noqa: D401 - fake mínimo
                pass
            fake_eng = _E()
            fake_eng.sheets_per_minute = eng_pm
            fake_eng.sheets_top_k = eng_topk
            class _S:
                engines = fake_eng
            st.load = lambda: _S()  # type: ignore[assignment]
            try:
                a = type("A", (), {"campaign": "kazlic", "episode": "ep1",
                                   "per_minute": per_minute_arg, "top_k": top_k_arg})()
                got = RF.cmd_highlights(a)
            finally:
                st.load = orig_load  # type: ignore[assignment]
        finally:
            _sources.load = orig_sources_load  # type: ignore[assignment]
            RF.highlights_sheet, RF.Campaign.find = original  # type: ignore[attr-defined]
        return got, chamadas

    def test_settings_vencem_quando_cli_omite(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "bruto").mkdir()
            (Path(tmp) / "bruto" / "raw.mp4").touch()
            c = _CampFake(Path(tmp), n_lives=2)
            got, chamadas = self._rodar(c, per_minute_arg=None, top_k_arg=None, eng_pm=2.0, eng_topk=24)
            self.assertEqual(chamadas["per_minute"], 2.0)
            audio = Path(tmp) / "transcricao" / "audio"
            self.assertTrue((audio / "highlights-ep1.jpg").is_file())
            self.assertTrue((audio / "highlights-ep1.json").is_file())
            self.assertEqual(got["sheet"], str(audio / "highlights-ep1.jpg"))

    def test_cli_vence_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "bruto").mkdir()
            (Path(tmp) / "bruto" / "raw.mp4").touch()
            c = _CampFake(Path(tmp), n_lives=1)
            got, chamadas = self._rodar(c, per_minute_arg=4.0, top_k_arg=10, eng_pm=2.0, eng_topk=24)
            self.assertEqual(chamadas["per_minute"], 4.0)
            self.assertEqual(chamadas["top_k"], 10)
            audio = Path(tmp) / "transcricao" / "audio"
            self.assertTrue((audio / "highlights-ep1.jpg").is_file())  # sempre nome por episódio

    def test_per_minute_invalido_da_cli_e_erro_nomeado(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "bruto").mkdir()
            (Path(tmp) / "bruto" / "raw.mp4").touch()
            c = _CampFake(Path(tmp))
            with self.assertRaises(SystemExit) as cm:
                self._rodar(c, per_minute_arg=0.0, top_k_arg=None, eng_pm=2.0, eng_topk=24)
            self.assertIn("per_minute invalido", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
