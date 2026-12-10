"""Golden do comportamento ATUAL (F0 do workflow-desacoplado): camera.plan e camera_findings sem `cameras.json`.
Documenta o aviso "sem cameras.json" (falso para receitas com tracking, ver F2) e o silêncio do pré-voo. Sem ffmpeg, sem rede."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import camera, preflight  # noqa: E402


class PreflightCameraSemCamerasJson(unittest.TestCase):
    def test_plan_sem_arquivo_e_sem_roi_avisa_e_usa_cx_padrao(self):
        with tempfile.TemporaryDirectory() as d:
            cam_dir = Path(d)
            segs = [(10.0, 20.0), (30.0, 35.0)]
            wins, warns, new_segs = camera.plan(cam_dir / "src.mp4", segs, cam_dir, 960.0)
            self.assertEqual(wins, [])
            self.assertEqual(new_segs, segs)
            self.assertEqual(warns, [f"sem {cam_dir / 'cameras.json'}: usando cx padrão 960 em todo o clipe"])

    def test_camera_findings_sem_referencias_e_silencioso(self):
        self.assertEqual(preflight.camera_findings([(10.0, 20.0)], [], False), [])

    def test_camera_findings_com_arquivo_sem_janelas_avisa(self):
        fs = preflight.camera_findings([(10.0, 20.0)], [], True)
        self.assertEqual([(f["nivel"], f["codigo"]) for f in fs], [("AVISO", "sem_janela_camera")])

    def test_camera_findings_cobertura_parcial(self):
        fs = preflight.camera_findings([(10.0, 20.0)], [[10.0, 14.0, 960.0]], True)
        self.assertEqual(len(fs), 1)
        self.assertIn("40%", fs[0]["msg"])


if __name__ == "__main__":
    unittest.main()
