import dataclasses
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import camera  # noqa: E402
from factories.vision import face  # noqa: E402


class FakeFrames:
    """Detector determinístico: devolve uma posição por faixa de tempo, sem MediaPipe."""

    def __init__(self, positions):
        self.positions = positions
        self.calls = 0

    def __call__(self, src, t, roi, source_w, source_h=None):
        self.calls += 1
        for (a, b), pos in self.positions.items():
            if a <= t < b:
                return pos
        return None


class VisionTrack(unittest.TestCase):
    def test_track_opens_windows_only_after_consecutive_samples(self):
        det = FakeFrames({(0.0, 1.0): (100.0, 200.0), (1.0, 3.01): (200.0, 200.0)})
        wins, samples, warns = face.track(
            Path("v.mp4"), [(0.0, 3.0)], (0.0, 0.0, 1.0, 1.0), 1280, 720,
            100.0, 200.0, step=0.5, threshold=24.0, min_samples=2, detect=det,
        )
        self.assertEqual(len(wins), 2)
        self.assertEqual(wins[0], [0.0, 1.0, 100.0, 200.0])
        self.assertEqual(wins[1][0], 1.0)
        self.assertEqual(wins[1][2:], [200.0, 200.0])
        self.assertTrue(all(w[0] < w[1] for w in wins))
        self.assertTrue(all(w[1] <= 3.0 + 1e-6 for w in wins))
        self.assertGreater(len(samples), 0)
        self.assertEqual(warns, [])

    def test_track_ignores_one_frame_noise(self):
        det = FakeFrames({(0.0, 1.0): (100.0, 200.0), (1.0, 1.5): (200.0, 200.0), (1.5, 3.0): (100.0, 200.0)})
        wins, _, _ = face.track(
            Path("v.mp4"), [(0.0, 3.0)], None, 1280, 720, 100.0, 200.0,
            step=0.5, threshold=24.0, min_samples=2, detect=det,
        )
        self.assertEqual(len(wins), 1)

    def test_track_warns_when_no_face(self):
        det = FakeFrames({})
        _, _, warns = face.track(
            Path("v.mp4"), [(0.0, 1.0)], None, 1280, 720, 100.0, 200.0,
            step=0.5, detect=det,
        )
        self.assertTrue(all("sem rosto" in w for w in warns))


class CameraInjection(unittest.TestCase):
    def test_plan_uses_injected_detector_instead_of_skin(self):
        calls = []

        def detect(src, t, roi, sw, sh):
            calls.append(t)
            return 123.0, 234.0

        segs = [(0.0, 4.0)]
        from unittest.mock import patch

        with patch.object(camera, "scene_cuts", lambda *a, **k: []):
            cams, warns, _ = camera.plan(
                Path("v.mp4"), segs, Path("sem-cameras"), 999, [],
                roi=(0.0, 0.0, 1.0, 1.0), source_w=1280, track_y=True,
                source_h=720, default_y=100, face_detect=detect,
            )
        self.assertTrue(calls)
        self.assertTrue(all(row[2] == 123 and row[3] == 234 for row in cams))
        self.assertEqual(warns, [])

    def test_plan_without_detector_uses_legacy_skin(self):
        from unittest.mock import patch

        with patch.object(camera, "scene_cuts", lambda *a, **k: []), \
             patch.object(camera, "face_box", side_effect=lambda *a, **k: (11.0, 22.0)) as fb:
            cams, _, _ = camera.plan(
                Path("v.mp4"), [(0.0, 1.0)], Path("sem-cameras"), 500, [],
                roi=(0.0, 0.0, 1.0, 1.0), source_w=1280, track_y=True, default_y=0,
            )
        self.assertTrue(fb.called)
        self.assertTrue(all(row[2:] == [11, 22] for row in cams))


class CameraReferenceDiagnostics(unittest.TestCase):
    def test_load_refs_buffer_vazio_explica_qual_referencia_falhou(self):
        with tempfile.TemporaryDirectory() as td:
            cam_dir = Path(td)
            (cam_dir / "cameras.json").write_text(json.dumps({"main": {"cx": 960, "ref": "bad.jpg"}}), encoding="utf-8")
            (cam_dir / "bad.jpg").write_bytes(b"not-a-frame")
            with patch.object(camera.subprocess, "run", return_value=SimpleNamespace(stdout=b"", stderr=b"")):
                with self.assertRaisesRegex(RuntimeError, "bad.jpg"):
                    camera.load_refs(cam_dir)


class TrackDocumentTests(unittest.TestCase):
    def _full(self):
        return {"schema": "track/1", "clip": "C01", "receita": "podcasts/standard", "fonte": "ep.mp4",
                "fonte_w": 1920, "fonte_h": 1080, "fps_fonte": 25.0, "janela_px": 607.5,
                "detector": "mediapipe-blaze-full", "modelo": "blaze_face_full_range.tflite",
                "params": {"enabled": True, "vmax_px_s": 96.0}, "chave": "abc123",
                "trechos": [[0, 10], [20, 35]], "chaves": [[0.0, 900.0, 0.1, 0.0], [5.0, 950.0, -0.2, 0.05]],
                "blocos": [{"de": 0.0, "ate": 22.5, "origem": "rosto"}, {"de": 22.5, "ate": 35.0, "origem": "rosto"}],
                "avisos": ["tracking_sem_rosto: bloco 1.00-2.00s fica em cx=960 (padrão)"],
                "metricas": {"blocos": 2, "deteccao": 0.9, "ec": 0.95}, "extra_futuro": {"x": [1, 2]}}

    def test_legado_minimo_parseia_e_defaults_vazios(self):
        from factories.vision.trackdoc import TrackDocument
        td = TrackDocument.from_dict({"chaves": [[0.0, 900.0, 0.0, 0.0]]})
        self.assertEqual(td.chaves, ((0.0, 900.0, 0.0, 0.0),))
        self.assertEqual(td.trechos, ())
        self.assertEqual(td.blocos, ())
        self.assertEqual(td.janela_px, 0.0)
        self.assertEqual(td.avisos, ())
        self.assertEqual(td.metricas, {})
        self.assertEqual(td.spans_duration_s, 0.0)
        self.assertEqual(td.cuts_concat(), [])
        self.assertIsNone(td.to_concat(1.0))

    def test_sem_chaves_erro_nomeado(self):
        from factories.vision.trackdoc import TrackDocument, TrackSemChavesError
        self.assertTrue(issubclass(TrackSemChavesError, ValueError))
        for doc in ({}, {"trechos": [[0, 10]]}, {"chaves": []}, {"chaves": None}):
            with self.assertRaisesRegex(ValueError, "trackdoc sem chaves"):
                TrackDocument.from_dict(doc)
            with self.assertRaises(TrackSemChavesError):
                TrackDocument.from_dict(doc)

    def test_cuts_concat_trechos_mais_blocos(self):
        from factories.vision.trackdoc import TrackDocument
        td = TrackDocument.from_dict(self._full())
        # emenda do trecho 2 em 10.0 + bloco de=22.5 (origem) -> 10 + (22.5-20) = 12.5
        self.assertEqual(td.cuts_concat(), [10.0, 12.5])
        self.assertEqual(td.spans_duration_s, 25.0)
        self.assertEqual(td.to_concat(22.5), 12.5)
        self.assertEqual(td.to_concat(0.0), 0.0)
        self.assertIsNone(td.to_concat(15.0))    # entre trechos
        self.assertIsNone(td.to_concat(99.0))    # fora de tudo

    def test_bloco_fora_dos_trechos_ignorado(self):
        from factories.vision.trackdoc import TrackDocument
        d = {"chaves": [[0.0, 1.0]], "trechos": [[0, 10]], "blocos": [{"de": 50.0}, {"de": 5.0}]}
        self.assertEqual(TrackDocument.from_dict(d).cuts_concat(), [5.0])

    def test_round_trip_preserva_campos_do_cache_e_extras(self):
        from factories.vision.trackdoc import TrackDocument
        d = self._full()
        self.assertEqual(TrackDocument.from_dict(d).to_dict(), d)
        minimo = {"chaves": [[0, 900, 0, 0]]}
        self.assertEqual(TrackDocument.from_dict(minimo).to_dict(), minimo)

    def test_round_trip_json_preserva_tipos_crus(self):
        # int->float drift mudaria os bytes do cache (1920 vs 1920.0); o round-trip é lossless.
        from factories.vision.trackdoc import TrackDocument
        d = {"schema": "track/1", "fonte_w": 1920, "fonte_h": 1080.0, "fps_fonte": 25,
             "janela_px": 607.5, "trechos": [[0, 10], [20.5, 35.0]],
             "chaves": [[0, 900, 0.1, 0.0], [5, 950.5, -0.2, 0.05]],
             "blocos": [{"de": 0, "ate": 5}], "metricas": {"blocos": 2, "deteccao": 0.9},
             "params": {"enabled": True, "vmax_px_s": 96}, "detector": "d", "modelo": "m",
             "chave": "k", "avisos": ["a"]}
        td = TrackDocument.from_dict(d)
        self.assertEqual(json.dumps(td.to_dict(), sort_keys=True), json.dumps(d, sort_keys=True))
        # campos parseados continuam normalizados (float/str), independentes do raw do to_dict
        self.assertEqual((td.fonte_w, td.fonte_h, td.fps_fonte, td.janela_px,
                          td.detector, td.modelo, td.chave),
                         (1920.0, 1080.0, 25.0, 607.5, "d", "m", "k"))
        self.assertEqual(td.chaves[0], (0.0, 900.0, 0.1, 0.0))
        out = td.to_dict()
        self.assertIsInstance(out["fonte_w"], int)          # 1920 continua int
        self.assertIsInstance(out["fonte_h"], float)        # 1080.0 continua float
        self.assertIsInstance(out["fps_fonte"], int)
        self.assertIsInstance(out["chaves"][0][0], int)     # chaves cruas também
        self.assertIsInstance(out["chaves"][0][2], float)
        self.assertIsInstance(out["blocos"][0]["de"], int)

    def test_round_trip_construcao_direta_usa_campos_canonicos(self):
        # Sem `from_dict` não há snapshot cru: `to_dict` serializa os campos de `_presentes`.
        from factories.vision.trackdoc import TrackDocument
        td = TrackDocument(chaves=((0.0, 900.0, 0.0, 0.0),), _presentes=frozenset({"chaves"}))
        self.assertEqual(td.to_dict(), {"chaves": [[0.0, 900.0, 0.0, 0.0]]})

    def test_allow_empty_round_trip_preserva_raw(self):
        from factories.vision.trackdoc import TrackDocument
        self.assertEqual(TrackDocument._from_dict_allow_empty({}).to_dict(), {})
        d = {"chaves": [], "fonte_w": 1920}
        self.assertEqual(TrackDocument._from_dict_allow_empty(d).to_dict(), d)

    def test_campo_numerico_malformado_levanta_valueerror_com_caminho(self):
        from factories.vision.trackdoc import TrackDocument
        with self.assertRaisesRegex(ValueError, r"chaves\[0\]\[0\]"):
            TrackDocument.from_dict({"chaves": [["abc", 900]]})
        with self.assertRaisesRegex(ValueError, r"fonte_w"):
            TrackDocument.from_dict({"chaves": [[0.0, 900.0]], "fonte_w": "1920px"})
        with self.assertRaisesRegex(ValueError, r"trechos\[0\]\[1\]"):
            TrackDocument.from_dict({"chaves": [[0.0, 900.0]], "trechos": [[0.0, "x"]]})
        with self.assertRaisesRegex(ValueError, r"blocos\[0\]\.de"):
            TrackDocument.from_dict({"chaves": [[0.0, 900.0]], "blocos": [{"de": "abc"}]})

    def test_views_saem_do_snapshot_e_to_dict_devolve_copia(self):
        from factories.vision.trackdoc import TrackDocument
        td = TrackDocument.from_dict(self._full())
        antes = td.cuts_concat()
        fora = td.to_dict()
        fora["blocos"][0]["de"] = 99.0
        fora["metricas"]["blocos"] = 99
        self.assertEqual(td.blocos[0]["de"], 0.0)          # mutar a cópia não toca o doc
        self.assertEqual(td.metricas["blocos"], 2)
        self.assertEqual(td.cuts_concat(), antes)
        td.blocos[0]["de"] = 99.0                           # mutação direta é fora do contrato
        td.metricas["blocos"] = 99
        self.assertEqual(td.cuts_concat(), antes)           # e não muda a view (snapshot)
        self.assertEqual(td.to_dict()["blocos"][0]["de"], 0.0)
        self.assertEqual(td.to_dict()["metricas"]["blocos"], 2)
        novo = dataclasses.replace(td, blocos=({"de": 27.0},))
        self.assertEqual(novo.cuts_concat(), [10.0, 17.0])   # replace recalcula, não herda cache

    def test_graph_keys_devolve_copia(self):
        from factories.vision.trackdoc import TrackDocument
        td = TrackDocument.from_dict(self._full())
        ks = td.graph_keys()
        ks[0][1] = -1.0
        ks.append([9.9, 9.9])
        self.assertEqual(td.chaves[0][1], 900.0)
        self.assertEqual(len(td.chaves), 2)
        self.assertEqual(td.graph_keys()[0], [0.0, 900.0, 0.1, 0.0])


if __name__ == "__main__":
    unittest.main()
