"""reference.contact_sheets cena-aware: integração lavfi (cortes duros conhecidos +
fallback estático, skip sem ffmpeg) e remapeamento por janela com core fake."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.atomicio import read_json  # noqa: E402
from core.sheets import FramePick  # noqa: E402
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


def _video_estatico_longa_com_cortes(path: Path) -> None:
    # 30 s de vermelho parado (relleno+mid estáticos, score 0) e dois cortes duros no fim.
    _ffmpeg([
        "-f", "lavfi", "-i", "color=c=red:s=320x180:d=30:r=30",
        "-f", "lavfi", "-i", "color=c=white:s=320x180:d=2:r=30",
        "-f", "lavfi", "-i", "color=c=blue:s=320x180:d=2:r=30",
        "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]", "-map", "[v]", str(path),
    ])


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

    def test_manifesto_falha_levanta_systemexit_e_apaga_par(self):
        def fake_make_sheet(video, out, picks, *, cols, tile_w, labels):
            Path(out).touch()
            return True

        def fake_manifest(path, source, duration, picks):
            Path(path).write_text("parcial", encoding="utf-8")
            raise OSError("disco cheio")

        original = (ref.probe, ref.scene_cuts, ref.make_sheet, ref.write_sheet_manifest)
        try:
            ref.probe = lambda video: {"w": 320, "h": 180, "fps": 30.0, "dur": 12.0}
            ref.scene_cuts = lambda video, thr=ref.SCENE_THR: []
            ref.make_sheet = fake_make_sheet
            ref.write_sheet_manifest = fake_manifest
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                with self.assertRaises(SystemExit) as cm:
                    ref.contact_sheets(Path("video.mp4"), out)
                self.assertIn("contact_sheets", str(cm.exception))
                self.assertFalse((out / "sheet_01.jpg").exists())
                self.assertFalse((out / "sheet_01.json").exists())
        finally:
            ref.probe, ref.scene_cuts, ref.make_sheet, ref.write_sheet_manifest = original


class HighlightsSheetFake(unittest.TestCase):
    def test_topk_desempate_por_t_e_ordem_cronologica(self):
        chamadas = {"sheet": None, "scores": None}
        notas = {5.0: 50.0, 15.0: 30.0, 25.0: 30.0, 35.0: 5.0}

        def fake_scores(video, picks):
            chamadas["scores"] = [(p.t, p.shot) for p in picks]
            return [FramePick(p.t, p.shot, notas[p.t]) for p in picks]

        def fake_make_sheet(video, out, picks, *, cols, tile_w, labels):
            chamadas["sheet"] = (Path(out).name, [(p.t, p.shot) for p in picks], cols, tile_w, labels)
            Path(out).touch()
            return True

        original = (ref.probe, ref.scene_cuts, ref.shot_scores, ref.make_sheet)
        try:
            ref.probe = lambda video: {"w": 320, "h": 180, "fps": 30.0, "dur": 40.0}
            ref.scene_cuts = lambda video, thr=ref.SCENE_THR: [10.0, 20.0, 30.0]
            ref.shot_scores = fake_scores
            ref.make_sheet = fake_make_sheet
            with tempfile.TemporaryDirectory() as tmp:
                got = ref.highlights_sheet(Path("ep.mp4"), Path(tmp), top_k=2)
                doc = read_json(Path(tmp) / "highlights.json")
        finally:
            ref.probe, ref.scene_cuts, ref.shot_scores, ref.make_sheet = original

        # select_frames real sobre os cortes fake: mids dos 4 planos.
        self.assertEqual(chamadas["scores"], [(5.0, 0), (15.0, 1), (25.0, 2), (35.0, 3)])
        # Top-2: maior score (5s/50) e, no empate 30, o mais cedo (15s) — grade cronológica.
        self.assertEqual(chamadas["sheet"], ("highlights.jpg", [(5.0, 0), (15.0, 1)], 4, 360, True))
        self.assertTrue(got["sheet"].endswith("highlights.jpg"))
        self.assertTrue(got["manifest"].endswith("highlights.json"))
        self.assertEqual((got["n_picks"], got["n_selected"], got["duration_s"]), (4, 2, 40.0))

        self.assertEqual(doc["schema"], "sheet/1")
        self.assertEqual(doc["source"], "ep.mp4")
        self.assertEqual(doc["duration_s"], 40.0)
        self.assertEqual([f["t"] for f in doc["frames"]], [5.0, 15.0, 25.0, 35.0])
        self.assertEqual([f["score"] for f in doc["frames"]], [50.0, 30.0, 30.0, 5.0])
        self.assertEqual([f["selected"] for f in doc["frames"]], [True, True, False, False])
        self.assertEqual(sum(f["selected"] for f in doc["frames"]), 2)

    def test_per_minute_seleciona_melhor_por_bucket(self):
        # dur=120s, per_minute=2 -> buckets de 30s. Os scores sao atribuidos depois de
        # capturar os picks reais do select_frames (o relleno muda a lista).
        capturados = {"sheet": None, "picks": None}

        def fake_scores(video, picks):
            capturados["picks"] = [(p.t, p.shot) for p in picks]
            buckets = {}
            for t, _shot in capturados["picks"]:
                buckets.setdefault(int(t // 30), []).append(t)
            notas = {}
            for b, ts in buckets.items():
                ts = sorted(ts)
                if b == 0:
                    for t in ts:
                        notas[t] = 10.0
                    notas[ts[-1]] = 99.0      # maior score no ultimo do bucket 0
                elif b == 1:
                    for t in ts:
                        notas[t] = 1.0        # empate total -> vence o mais cedo
                elif b == 2:
                    for t in ts:
                        notas[t] = None       # sem score -> vence o mais cedo
                else:
                    for t in ts:
                        notas[t] = 5.0
                    notas[ts[0]] = 1.0        # maior score no meio do ultimo bucket
            return [FramePick(t, shot, notas[t]) for t, shot in capturados["picks"]]

        def fake_make_sheet(video, out, picks, *, cols, tile_w, labels):
            capturados["sheet"] = [(p.t, p.shot) for p in picks]
            Path(out).touch()
            return True

        original = (ref.probe, ref.scene_cuts, ref.shot_scores, ref.make_sheet)
        try:
            ref.probe = lambda video: {"w": 320, "h": 180, "fps": 30.0, "dur": 120.0}
            ref.scene_cuts = lambda video, thr=ref.SCENE_THR: [30.0, 60.0, 90.0]
            ref.shot_scores = fake_scores
            ref.make_sheet = fake_make_sheet
            with tempfile.TemporaryDirectory() as tmp:
                got = ref.highlights_sheet(Path("ep.mp4"), Path(tmp), per_minute=2)
                doc = read_json(Path(tmp) / "highlights.json")
        finally:
            ref.probe, ref.scene_cuts, ref.shot_scores, ref.make_sheet = original

        picks = capturados["picks"]
        buckets = {}
        for t, shot in picks:
            buckets.setdefault(int(t // 30), []).append((t, shot))
        esperado = []
        for b in sorted(buckets):
            ts = sorted(buckets[b])
            if b == 0:
                esperado.append(ts[-1])
            elif b in (1, 2):
                esperado.append(ts[0])
            if b == 3:
                esperado.append(ts[1] if len(ts) > 1 else ts[0])
        # Ordem cronologica na grade, 1 por bucket ocupado.
        self.assertEqual(capturados["sheet"], esperado)
        self.assertEqual(got["n_selected"], len(esperado))
        self.assertEqual(got["per_minute"], 2.0)
        self.assertEqual(got["bucket_s"], 30.0)
        self.assertEqual(sum(f["selected"] for f in doc["frames"]), len(esperado))

    def test_per_minute_duracao_menor_que_bucket_seleciona_um(self):
        def fake_make_sheet(video, out, picks, *, cols, tile_w, labels):
            Path(out).touch()
            return True

        original = (ref.probe, ref.scene_cuts, ref.shot_scores, ref.make_sheet)
        try:
            ref.probe = lambda video: {"w": 320, "h": 180, "fps": 30.0, "dur": 20.0}
            ref.scene_cuts = lambda video, thr=ref.SCENE_THR: []
            ref.shot_scores = lambda video, picks: [FramePick(p.t, p.shot, float(p.t)) for p in picks]
            ref.make_sheet = fake_make_sheet
            with tempfile.TemporaryDirectory() as tmp:
                got = ref.highlights_sheet(Path("ep.mp4"), Path(tmp), per_minute=2)
                doc = read_json(Path(tmp) / "highlights.json")
        finally:
            ref.probe, ref.scene_cuts, ref.shot_scores, ref.make_sheet = original

        self.assertEqual(got["n_selected"], 1)
        self.assertEqual(sum(f["selected"] for f in doc["frames"]), 1)

    def test_per_minute_invalido_levanta_systemexit_nomeado(self):
        for invalido in (0, -1, 0.0, float("nan"), float("inf"), "dois"):
            with self.subTest(per_minute=invalido):
                with tempfile.TemporaryDirectory() as tmp:
                    with self.assertRaises(SystemExit) as cm:
                        ref.highlights_sheet(Path("video.mp4"), Path(tmp), per_minute=invalido)
                    self.assertIn("per_minute invalido", str(cm.exception))

    def test_per_minute_padrao_mantem_topk(self):
        chamadas = {"sheet": None}
        notas = {5.0: 50.0, 15.0: 30.0, 25.0: 30.0, 35.0: 5.0}

        def fake_scores(video, picks):
            return [FramePick(p.t, p.shot, notas[p.t]) for p in picks]

        def fake_make_sheet(video, out, picks, *, cols, tile_w, labels):
            chamadas["sheet"] = [(p.t, p.shot) for p in picks]
            Path(out).touch()
            return True

        original = (ref.probe, ref.scene_cuts, ref.shot_scores, ref.make_sheet)
        try:
            ref.probe = lambda video: {"w": 320, "h": 180, "fps": 30.0, "dur": 40.0}
            ref.scene_cuts = lambda video, thr=ref.SCENE_THR: [10.0, 20.0, 30.0]
            ref.shot_scores = fake_scores
            ref.make_sheet = fake_make_sheet
            with tempfile.TemporaryDirectory() as tmp:
                got = ref.highlights_sheet(Path("ep.mp4"), Path(tmp), top_k=2)
        finally:
            ref.probe, ref.scene_cuts, ref.shot_scores, ref.make_sheet = original

        self.assertEqual(chamadas["sheet"], [(5.0, 0), (15.0, 1)])
        self.assertIsNone(got["per_minute"])
        self.assertIsNone(got["bucket_s"])

    def test_make_sheet_falha_levanta_systemexit_e_apaga_parcial(self):
        def fake_make_sheet(video, out, picks, *, cols, tile_w, labels):
            Path(out).touch()
            return False

        original = (ref.probe, ref.scene_cuts, ref.shot_scores, ref.make_sheet)
        try:
            ref.probe = lambda video: {"w": 320, "h": 180, "fps": 30.0, "dur": 12.0}
            ref.scene_cuts = lambda video, thr=ref.SCENE_THR: []
            ref.shot_scores = lambda video, picks: [FramePick(p.t, p.shot, 0.0) for p in picks]
            ref.make_sheet = fake_make_sheet
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                (out / "highlights.jpg").write_bytes(b"velho")
                (out / "highlights.json").write_text("{}", encoding="utf-8")
                with self.assertRaises(SystemExit) as cm:
                    ref.highlights_sheet(Path("video.mp4"), out)
                self.assertIn("highlights_sheet", str(cm.exception))
                self.assertIn("highlights.jpg", str(cm.exception))
                self.assertFalse((out / "highlights.jpg").exists())
                self.assertFalse((out / "highlights.json").exists())
        finally:
            ref.probe, ref.scene_cuts, ref.shot_scores, ref.make_sheet = original

    def test_manifesto_malformado_levanta_systemexit(self):
        def fake_manifest(path, source, duration, picks):
            Path(path).write_text('{"schema": "sheet/1", "frames": "quebrado"}', encoding="utf-8")

        def fake_make_sheet(video, out, picks, *, cols, tile_w, labels):
            Path(out).touch()
            return True

        original = (ref.probe, ref.scene_cuts, ref.shot_scores, ref.make_sheet, ref.write_sheet_manifest)
        try:
            ref.probe = lambda video: {"w": 320, "h": 180, "fps": 30.0, "dur": 12.0}
            ref.scene_cuts = lambda video, thr=ref.SCENE_THR: []
            ref.shot_scores = lambda video, picks: [FramePick(p.t, p.shot, 1.0) for p in picks]
            ref.make_sheet = fake_make_sheet
            ref.write_sheet_manifest = fake_manifest
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                with self.assertRaises(SystemExit) as cm:
                    ref.highlights_sheet(Path("video.mp4"), out)
                self.assertIn("manifesto invalido", str(cm.exception))
                # Metade do par não fica de pé: jpg bom sem manifesto válido também sai.
                self.assertFalse((out / "highlights.jpg").exists())
                self.assertFalse((out / "highlights.json").exists())
        finally:
            ref.probe, ref.scene_cuts, ref.shot_scores, ref.make_sheet, ref.write_sheet_manifest = original

    def test_escrita_do_manifesto_falha_levanta_systemexit_e_apaga_par(self):
        def fake_make_sheet(video, out, picks, *, cols, tile_w, labels):
            Path(out).touch()
            return True

        def fake_manifest(path, source, duration, picks):
            Path(path).write_text("parcial", encoding="utf-8")
            raise OSError("disco cheio")

        original = (ref.probe, ref.scene_cuts, ref.shot_scores, ref.make_sheet, ref.write_sheet_manifest)
        try:
            ref.probe = lambda video: {"w": 320, "h": 180, "fps": 30.0, "dur": 12.0}
            ref.scene_cuts = lambda video, thr=ref.SCENE_THR: []
            ref.shot_scores = lambda video, picks: [FramePick(p.t, p.shot, 1.0) for p in picks]
            ref.make_sheet = fake_make_sheet
            ref.write_sheet_manifest = fake_manifest
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                with self.assertRaises(SystemExit) as cm:
                    ref.highlights_sheet(Path("video.mp4"), out)
                self.assertIn("highlights_sheet", str(cm.exception))
                self.assertFalse((out / "highlights.jpg").exists())
                self.assertFalse((out / "highlights.json").exists())
        finally:
            ref.probe, ref.scene_cuts, ref.shot_scores, ref.make_sheet, ref.write_sheet_manifest = original

    def test_top_k_infinito_levanta_systemexit_nomeado(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit) as cm:
                ref.highlights_sheet(Path("video.mp4"), Path(tmp), top_k=float("inf"))
            self.assertIn("top_k invalido", str(cm.exception))

    def test_manifesto_fora_de_ordem_levanta_systemexit_e_apaga_par(self):
        def fake_manifest(path, source, duration, picks):
            frames = [{"t": p.t, "shot": p.shot, "score": p.score} for p in reversed(list(picks))]
            Path(path).write_text(json.dumps({"schema": "sheet/1", "frames": frames}), encoding="utf-8")

        def fake_make_sheet(video, out, picks, *, cols, tile_w, labels):
            Path(out).touch()
            return True

        original = (ref.probe, ref.scene_cuts, ref.shot_scores, ref.make_sheet, ref.write_sheet_manifest)
        try:
            ref.probe = lambda video: {"w": 320, "h": 180, "fps": 30.0, "dur": 12.0}
            ref.scene_cuts = lambda video, thr=ref.SCENE_THR: [4.0, 8.0]
            ref.shot_scores = lambda video, picks: [FramePick(p.t, p.shot, 1.0) for p in picks]
            ref.make_sheet = fake_make_sheet
            ref.write_sheet_manifest = fake_manifest
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                with self.assertRaises(SystemExit) as cm:
                    ref.highlights_sheet(Path("video.mp4"), out)
                self.assertIn("manifesto invalido", str(cm.exception))
                self.assertIn("fora de ordem", str(cm.exception))
                self.assertFalse((out / "highlights.jpg").exists())
                self.assertFalse((out / "highlights.json").exists())
        finally:
            ref.probe, ref.scene_cuts, ref.shot_scores, ref.make_sheet, ref.write_sheet_manifest = original


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg ausente")
class HighlightsSheetIntegracao(unittest.TestCase):
    def test_cortes_reais_rankeiam_acima_do_estatico(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "ep.mp4"
            _video_estatico_longa_com_cortes(video)
            out = root / "high"
            got = ref.highlights_sheet(video, out, top_k=2)

            jpg = out / "highlights.jpg"
            self.assertTrue(jpg.is_file())
            self.assertEqual(jpg.read_bytes()[:2], b"\xff\xd8")  # JPEG
            self.assertEqual(sorted(p.name for p in out.iterdir()), ["highlights.jpg", "highlights.json"])
            self.assertEqual(got["n_selected"], 2)
            self.assertEqual(got["duration_s"], 34.0)
            self.assertTrue(Path(got["sheet"]).is_file())
            self.assertTrue(Path(got["manifest"]).is_file())

            doc = read_json(out / "highlights.json")
            self.assertEqual(doc["schema"], "sheet/1")
            self.assertEqual(got["n_picks"], len(doc["frames"]))
            selecionados = [f for f in doc["frames"] if f["selected"]]
            self.assertEqual([f["t"] for f in selecionados], [31.0, 33.0])  # mids branco/azul pós-corte
            self.assertEqual(sum(f["selected"] for f in doc["frames"]), 2)
            estaticos = [f for f in doc["frames"] if f["t"] < 30.0]
            self.assertTrue(estaticos)
            self.assertTrue(all(not f["selected"] and f["score"] == 0.0 for f in estaticos))
            self.assertTrue(all(f["score"] > 0.0 for f in selecionados))


if __name__ == "__main__":
    unittest.main()
