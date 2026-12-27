"""Core de sheets cena-aware (core.sheets): seleção pura, ranking com frame_rgb fake,
manifesto sheet/1 e grade real via ffmpeg lavfi (skip sem ffmpeg)."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import sheets  # noqa: E402
from core.atomicio import read_json  # noqa: E402


class ShotsFromCuts(unittest.TestCase):
    def test_cortes_fora_de_faixa_e_duplicados(self):
        self.assertEqual(
            sheets.shots_from_cuts(10.0, [12.0, -3.0, 5.0, 5.0, 0.0, 10.0, 2.5]),
            [(0.0, 2.5), (2.5, 5.0), (5.0, 10.0)],
        )

    def test_sem_cortes_um_shot_so(self):
        self.assertEqual(sheets.shots_from_cuts(30.0, []), [(0.0, 30.0)])

    def test_duracao_invalida(self):
        self.assertEqual(sheets.shots_from_cuts(0.0, [1.0]), [])
        self.assertEqual(sheets.shots_from_cuts(-2.0, []), [])


class SelectFrames(unittest.TestCase):
    def test_meio_de_cada_shot_sem_relleno(self):
        picks = sheets.select_frames(30.0, [10.0, 20.0])
        self.assertEqual([(p.t, p.shot, p.score) for p in picks], [(5.0, 0, None), (15.0, 1, None), (25.0, 2, None)])

    def test_sem_cortes_vira_grelha_uniforme(self):
        picks = sheets.select_frames(40.0, [])
        ts = [p.t for p in picks]
        self.assertEqual(ts, sorted(ts))
        self.assertTrue(all(p.shot == 0 for p in picks))
        self.assertEqual(ts, [8.0, 16.0, 20.0, 28.0, 36.0])  # meio (20) + relleno de 8 a cada 8s nas bordas
        gaps = [b - a for a, b in zip(ts, ts[1:])]
        self.assertLessEqual(max(gaps), 8.0)

    def test_relleno_respeita_min_gap_perto_do_mid(self):
        # Sem cortes (49s): o relleno ancorado na esquerda pararia em 24.0, a 0,5s do mid 24.5.
        picks = sheets.select_frames(49.0, [])
        ts = [p.t for p in picks]
        self.assertIn(24.5, ts)       # mid preservado
        self.assertNotIn(24.0, ts)    # quase-duplicado descartado
        self.assertTrue(all(b - a >= 1.0 for a, b in zip(ts, ts[1:])))

    def test_shots_curtos_colapsam_por_min_gap(self):
        picks = sheets.select_frames(2.0, [0.4, 0.8, 1.2, 1.6])
        self.assertEqual([(p.t, p.shot) for p in picks], [(0.2, 0), (1.4, 3)])

    def test_relleno_em_vao_longo_entre_shots(self):
        picks = sheets.select_frames(60.0, [30.0])
        por_t = {p.t: p.shot for p in picks}
        self.assertEqual(por_t[23.0], 0)   # relleno dentro do shot 0
        self.assertEqual(por_t[31.0], 1)   # relleno dentro do shot 1
        self.assertEqual(por_t[39.0], 1)
        ts = [p.t for p in picks]
        self.assertEqual(ts, sorted(ts))
        self.assertLessEqual(max(b - a for a, b in zip(ts, ts[1:])), 12.0)

    def test_max_frames_respeitado(self):
        picks = sheets.select_frames(60.0, [30.0], max_frames=3)
        self.assertEqual(len(picks), 3)
        self.assertEqual([p.t for p in picks], sorted(p.t for p in picks))
        self.assertEqual(sheets.select_frames(60.0, [30.0], max_frames=0), [])

    def test_duracao_zero(self):
        self.assertEqual(sheets.select_frames(0.0, [1.0]), [])


class ShotScores(unittest.TestCase):
    def test_ordem_dos_scores_com_frame_fake(self):
        valores = {0.5: 0.0, 1.5: 10.0, 2.5: 30.0}

        def fake_rgb(src, t, w=320, h=180):
            return np.full((h, w, 3), valores[t], dtype=np.float32)

        picks = [sheets.FramePick(t, i) for i, t in enumerate((0.5, 1.5, 2.5))]
        original = sheets.frame_rgb
        try:
            sheets.frame_rgb = fake_rgb  # type: ignore[misc]
            scored = sheets.shot_scores(Path("video.mp4"), picks)
        finally:
            sheets.frame_rgb = original
        self.assertEqual([p.score for p in scored], [0.0, 10.0, 20.0])
        self.assertEqual([p.shot for p in scored], [0, 1, 2])  # ordem/t preservada
        self.assertIsNone(picks[1].score)  # entrada não é mutada

    def test_falha_de_extracao_nao_aborta_os_demais(self):
        def fake_rgb(src, t, w=320, h=180):
            if t == 1.5:
                raise RuntimeError("sem frame")
            return np.zeros((h, w, 3), dtype=np.float32)

        picks = [sheets.FramePick(t, i) for i, t in enumerate((0.5, 1.5, 2.5, 3.5))]
        original = sheets.frame_rgb
        try:
            sheets.frame_rgb = fake_rgb  # type: ignore[misc]
            scored = sheets.shot_scores(Path("video.mp4"), picks)
        finally:
            sheets.frame_rgb = original
        self.assertEqual(scored[0].score, 0.0)
        self.assertIsNone(scored[1].score)  # o pick que falhou
        self.assertIsNone(scored[2].score)  # predecessor sem frame
        self.assertEqual(scored[3].score, 0.0)  # os demais seguem pontuados

    def test_primeiro_pick_falha_nao_da_zero_ao_segundo(self):
        valores = {1.5: 10.0, 2.5: 30.0}

        def fake_rgb(src, t, w=320, h=180):
            if t == 0.5:
                raise RuntimeError("sem frame")
            return np.full((h, w, 3), valores[t], dtype=np.float32)

        picks = [sheets.FramePick(t, i) for i, t in enumerate((0.5, 1.5, 2.5))]
        original = sheets.frame_rgb
        try:
            sheets.frame_rgb = fake_rgb  # type: ignore[misc]
            scored = sheets.shot_scores(Path("video.mp4"), picks)
        finally:
            sheets.frame_rgb = original
        self.assertEqual([p.score for p in scored], [None, None, 20.0])


class Manifest(unittest.TestCase):
    def test_roundtrip_com_arredondos(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sheet_01.json"
            picks = [sheets.FramePick(1.23456, 2, 0.123456), sheets.FramePick(3.0, 3, None)]
            sheets.write_sheet_manifest(path, "video.mp4", 12.34567, picks)
            doc = read_json(path)
        self.assertEqual(doc["schema"], "sheet/1")
        self.assertEqual(doc["source"], "video.mp4")
        self.assertEqual(doc["duration_s"], 12.346)
        self.assertEqual(doc["frames"], [
            {"t": 1.235, "shot": 2, "score": 0.1235},
            {"t": 3.0, "shot": 3, "score": None},
        ])


class MakeSheet(unittest.TestCase):
    def test_runner_com_falha_limpa_temporarios(self):
        def runner_falho(cmd, **kw):
            return SimpleNamespace(returncode=1)

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "sheet.jpg"
            ok = sheets.make_sheet(Path("video.mp4"), out, [sheets.FramePick(0.5, 0)], runner=runner_falho)
            self.assertFalse(ok)
            self.assertFalse(out.exists())
            self.assertEqual(list(Path(tmp).glob("*")), [])  # nada de .tmp/tempdir sobrando

    def test_sem_picks_retorna_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "sheet.jpg"
            self.assertFalse(sheets.make_sheet(Path("video.mp4"), out, []))
            self.assertFalse(out.exists())

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg ausente")
    def test_integracao_lavfi_gera_jpeg(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "lavfi.mp4"
            r = subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=320x180:d=2:r=30", str(video)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            out = root / "sheet.jpg"
            picks = [sheets.FramePick(0.5, 0), sheets.FramePick(1.5, 1)]
            self.assertTrue(sheets.make_sheet(video, out, picks, cols=2))
            data = out.read_bytes()
            self.assertGreater(len(data), 0)
            self.assertEqual(data[:2], b"\xff\xd8")  # JPEG
            self.assertEqual(sorted(p.name for p in root.iterdir()), ["lavfi.mp4", "sheet.jpg"])

    def _lavfi(self, root: Path) -> Path:
        video = root / "lavfi.mp4"
        r = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=320x180:d=2:r=30", str(video)],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        return video

    def _runner_capturando(self, cmds: list):
        def runner(cmd, **kw):
            cmds.append(list(cmd))
            return subprocess.run(cmd, **kw)
        return runner

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg ausente")
    @unittest.skipUnless(Path("C:/Windows/Fonts/arial.ttf").is_file(), "arial.ttf ausente")
    def test_font_explicito_legivel_rotula_os_tiles(self):
        cmds: list = []
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = self._lavfi(root)
            out = root / "sheet.jpg"
            picks = [sheets.FramePick(0.5, 0), sheets.FramePick(1.5, 1)]
            ok = sheets.make_sheet(
                video, out, picks, cols=2,
                font="C:/Windows/Fonts/arial.ttf", runner=self._runner_capturando(cmds),
            )
            self.assertTrue(ok)
            self.assertEqual(out.read_bytes()[:2], b"\xff\xd8")  # JPEG
        partes = [p for cmd in cmds for p in cmd]
        self.assertTrue(any("drawtext=fontfile='C\\:/Windows/Fonts/arial.ttf'" in p for p in partes))

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg ausente")
    def test_font_explicito_ilegivel_degrada_para_sem_label(self):
        cmds: list = []
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = self._lavfi(root)
            out = root / "sheet.jpg"
            picks = [sheets.FramePick(0.5, 0), sheets.FramePick(1.5, 1)]
            ok = sheets.make_sheet(
                video, out, picks, cols=2,
                font=str(root / "fonte-inexistente.ttf"), runner=self._runner_capturando(cmds),
            )
            self.assertTrue(ok)  # fonte ilegível nunca falha a folha
            self.assertEqual(out.read_bytes()[:2], b"\xff\xd8")  # JPEG
        partes = [p for cmd in cmds for p in cmd]
        self.assertFalse(any("drawtext" in p for p in partes))  # sem label, sem cair no arial padrão


if __name__ == "__main__":
    unittest.main()
