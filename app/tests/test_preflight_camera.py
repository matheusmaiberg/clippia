"""Golden da F0 atualizado pela F2 (workflow-desacoplado): camera.plan e camera_findings sem `cameras.json`.
Receita com tracking não ganha aviso falso; o pré-voo declara o que não verificou. Sem ffmpeg, sem rede."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.edit import camera, preflight  # noqa: E402


class PreflightCameraSemCamerasJson(unittest.TestCase):
    def test_g23_plan_sem_arquivo_sem_roi_sem_tracking_avisa_e_usa_cx_padrao(self):
        with tempfile.TemporaryDirectory() as d:
            cam_dir = Path(d)
            segs = [(10.0, 20.0), (30.0, 35.0)]
            wins, warns, new_segs = camera.plan(cam_dir / "src.mp4", segs, cam_dir, 960.0)
            self.assertEqual(wins, [])
            self.assertEqual(new_segs, segs)
            self.assertEqual(warns, [f"sem {cam_dir / 'cameras.json'}: usando cx padrão 960 em todo o clipe"])

    def test_g21_plan_com_tracking_sem_arquivo_nao_avisa(self):
        with tempfile.TemporaryDirectory() as d:
            segs = [(10.0, 20.0)]
            wins, warns, new_segs = camera.plan(Path(d) / "src.mp4", segs, Path(d), 960.0, tracking=True)
            self.assertEqual((wins, warns, new_segs), ([], [], segs))
            self.assertFalse(any("sem cameras.json" in w or "cameras.json" in w for w in warns))

    def test_g22_markdown_sem_cameras_tem_secao_nao_verificado(self):
        md = preflight.to_markdown({}, [], [], [], 10.0, nao_verificado=preflight.NAO_VERIFICADO_SEM_CAMERAS)
        sec = md.split("## Não verificado:")[1].split("\n## ")[0]
        linhas = [x for x in sec.splitlines() if x.startswith("- ")]
        self.assertEqual(len(linhas), 3)
        for k in ("logo", "narrador", "janelas de câmera"):
            self.assertTrue(any(x.startswith(f"- {k}:") for x in linhas), k)

    def test_g24_markdown_com_cameras_sem_secao(self):
        self.assertNotIn("Não verificado", preflight.to_markdown({}, [], [], [], 10.0))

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
