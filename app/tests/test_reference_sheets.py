"""reference.contact_sheets cena-aware: integração lavfi (cortes duros conhecidos +
fallback estático, skip sem ffmpeg) e remapeamento por janela com core fake."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.atomicio import read_json  # noqa: E402
from factories.reference import reference as ref  # noqa: E402


def _ffmpeg(args: list[str]) -> None:
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", *args], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise AssertionError(r.stderr)


def _video_tres_cores(path: Path) -> None:
    # red/white/blue a cada 2 s: lumas bem distintas (o `scene` do ffmpeg é luma-based;
    # red->green, com luma quase igual, escaparia da detecção).
    _ffmpeg([
        "-f", "lavfi", "-i", "color=c=red:s=320x180:d=2:r=30",
        "-f", "lavfi", "-i", "color=c=white:s=320x180:d=2:r=30",
        "-f", "lavfi", "-i", "color=c=blue:s=320x180:d=2:r=30",
        "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]", "-map", "[v]", str(path),
    ])


def _video_estatico(path: Path) -> None:
    _ffmpeg(["-f", "lavfi", "-i", "color=c=red:s=320x180:d=4:r=30", str(path)])


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg ausente")
class ContactSheetsIntegracao(unittest.TestCase):
    def test_tres_cores_manifesto_cita_shot_certo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "cores.mp4"
            _video_tres_cores(video)
            out = root / "frames"
            self.assertEqual(ref.contact_sheets(video, out), ["sheet_01.jpg"])
            jpg = out / "sheet_01.jpg"
            self.assertTrue(jpg.is_file())
            self.assertGreater(jpg.stat().st_size, 0)
            self.assertEqual(jpg.read_bytes()[:2], b"\xff\xd8")  # JPEG
            self.assertEqual(sorted(p.name for p in out.iterdir()), ["sheet_01.jpg", "sheet_01.json"])

            doc = read_json(out / "sheet_01.json")
            self.assertEqual(doc["schema"], "sheet/1")
            self.assertEqual(doc["source"], "cores.mp4")
            self.assertEqual(doc["duration_s"], 6.0)
            shots = [(0.0, 2.0), (2.0, 4.0), (4.0, 6.0)]  # cortes duros conhecidos do lavfi
            frames = doc["frames"]
            self.assertEqual([f["shot"] for f in frames], [0, 1, 2])
            for f in frames:
                a, b = shots[f["shot"]]
                self.assertTrue(a <= f["t"] < b, f)
                self.assertIsNone(f["score"])

    def test_estatico_fallback_uniforme_e_limpa_pares_antigos(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "estatico.mp4"
            _video_estatico(video)
            out = root / "frames"
            out.mkdir()
            (out / "sheet_07.jpg").write_bytes(b"velho")
            (out / "sheet_07.json").write_text("{}", encoding="utf-8")

            self.assertEqual(ref.contact_sheets(video, out), ["sheet_01.jpg"])
            self.assertFalse((out / "sheet_07.jpg").exists())
            self.assertFalse((out / "sheet_07.json").exists())
            self.assertTrue((out / "sheet_01.jpg").is_file())

            doc = read_json(out / "sheet_01.json")
            self.assertEqual(doc["schema"], "sheet/1")
            self.assertTrue(doc["frames"])
            self.assertTrue(all(f["shot"] == 0 for f in doc["frames"]))
            self.assertTrue(all(0.0 <= f["t"] < doc["duration_s"] for f in doc["frames"]))


class ContactSheetsJanelas(unittest.TestCase):
    def test_cortes_relativos_e_pick_absoluto_global(self):
        chamadas = {"cuts": 0, "sheets": [], "manifestos": []}

        def fake_cuts(video, thr=ref.SCENE_THR):
            chamadas["cuts"] += 1
            return [2.0, 4.0, 8.0]

        def fake_make_sheet(video, out, picks, *, cols, tile_w, labels):
            chamadas["sheets"].append((Path(out).name, [(p.t, p.shot) for p in picks], cols, tile_w, labels))
            Path(out).touch()
            return True

        def fake_manifest(path, source, duration, picks):
            chamadas["manifestos"].append((Path(path).name, source, duration, [(p.t, p.shot) for p in picks]))

        original = (ref.probe, ref.scene_cuts, ref.make_sheet, ref.write_sheet_manifest)
        try:
            ref.probe = lambda video: {"w": 320, "h": 180, "fps": 30.0, "dur": 12.0}
            ref.scene_cuts = fake_cuts
            ref.make_sheet = fake_make_sheet
            ref.write_sheet_manifest = fake_manifest
            with tempfile.TemporaryDirectory() as tmp:
                got = ref.contact_sheets(Path("video.mp4"), Path(tmp), window_s=6.0, every_s=2.0)
        finally:
            ref.probe, ref.scene_cuts, ref.make_sheet, ref.write_sheet_manifest = original

        self.assertEqual(got, ["sheet_01.jpg", "sheet_02.jpg"])
        self.assertEqual(chamadas["cuts"], 1)  # vídeo inteiro, uma vez só
        # Janela 2: cortes relativos [2.0] (global 8.0); mids absolutos 7/10,
        # remapeados para t absoluto e shot global (cortes globais 2/4/8).
        self.assertEqual(chamadas["sheets"], [
            ("sheet_01.jpg", [(1.0, 0), (3.0, 1), (5.0, 2)], 3, 640, True),
            ("sheet_02.jpg", [(7.0, 2), (10.0, 3)], 3, 640, True),
        ])
        self.assertEqual(chamadas["manifestos"], [
            ("sheet_01.json", "video.mp4", 12.0, [(1.0, 0), (3.0, 1), (5.0, 2)]),
            ("sheet_02.json", "video.mp4", 12.0, [(7.0, 2), (10.0, 3)]),
        ])

    def test_janela_falha_levanta_systemexit_e_apaga_parcial(self):
        def fake_make_sheet(video, out, picks, *, cols, tile_w, labels):
            Path(out).touch()  # parcial deixado para trás pela janela que falhou
            return False

        original = (ref.probe, ref.scene_cuts, ref.make_sheet, ref.write_sheet_manifest)
        try:
            ref.probe = lambda video: {"w": 320, "h": 180, "fps": 30.0, "dur": 12.0}
            ref.scene_cuts = lambda video, thr=ref.SCENE_THR: []
            ref.make_sheet = fake_make_sheet
            ref.write_sheet_manifest = lambda *a, **kw: self.fail("manifesto nao sai de janela falha")
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                with self.assertRaises(SystemExit) as cm:
                    ref.contact_sheets(Path("video.mp4"), out)
                self.assertIn("janela 1", str(cm.exception))
                self.assertIn("sheet_01.jpg", str(cm.exception))
                self.assertFalse((out / "sheet_01.jpg").exists())
                self.assertFalse((out / "sheet_01.json").exists())
        finally:
            ref.probe, ref.scene_cuts, ref.make_sheet, ref.write_sheet_manifest = original


if __name__ == "__main__":
    unittest.main()
