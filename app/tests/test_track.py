import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.vision import track as T  # noqa: E402

FPS = 24.0
P = T.params_of({"tracking": {"enabled": True}})


class Suavizacao(unittest.TestCase):
    def test_gauss_fase_zero_sem_atraso_e_sem_tremor(self):
        t = np.arange(0, 6, 1 / FPS)
        limpo = 100 * np.sin(2 * np.pi * 0.5 * t)
        ruido = limpo + np.random.default_rng(1).normal(0, 6, len(t))
        y = T.gauss_zero_phase(ruido, 0.33 * FPS)
        # o ruído (6 px) é cortado; sobra só a velocidade real da senoide, já atenuada pelo filtro (~0,6x)
        self.assertLess(np.percentile(np.abs(np.diff(y)), 95), 0.5 * np.percentile(np.abs(np.diff(ruido)), 95))
        self.assertLess(np.percentile(np.abs(np.diff(y)), 95), 8.5)
        lag = np.argmax(np.correlate(y - y.mean(), limpo - limpo.mean(), "full")) - (len(t) - 1)
        self.assertLessEqual(abs(int(lag)), 1)

    def test_hampel_remove_picos_de_um_frame(self):
        t = np.arange(0, 4, 1 / FPS)
        limpo = 50 * np.sin(t)
        x = limpo.copy()
        for i in (10, 30, 50, 70, 90):
            x[i] += 80
        y = T.hampel(x, 3, 3.0)
        self.assertLess(np.max(np.abs(y - limpo)), 15)

    def test_buraco_curto_interpola_e_longo_fica_nan(self):
        x = np.linspace(0, 100, 60)
        x[10:17] = np.nan      # 7 frames ≈ 0,29 s
        x[30:50] = np.nan      # 20 frames ≈ 0,83 s
        y, faltam = T.fill_gaps(x, int(0.5 * FPS))
        self.assertFalse(np.isnan(y[10:17]).any())
        self.assertTrue(np.isnan(y[30:50]).all())
        self.assertEqual(faltam, 20)

    def test_zona_morta_segura_ate_sair_da_faixa(self):
        x = np.array([0, 3, -4, 5, 20, 21], dtype=float)
        y = T.deadzone(x, 10)
        self.assertEqual(list(y[:4]), [0, 0, 0, 0])
        self.assertEqual(y[4], 10)

    def test_rdp_erro_limitado_e_poucas_chaves(self):
        t = np.arange(0, 25, 1 / FPS)
        x = 100 * np.sin(2 * np.pi * 0.2 * t)
        k = T.rdp(t, x, 2.0)
        self.assertLess(len(k), 0.25 * len(t))
        self.assertLessEqual(np.max(np.abs(x - np.interp(t, t[k], x[k]))), 2.0 + 1e-9)


class Blocos(unittest.TestCase):
    def _seg(self, xs, s0=10.0):
        ts = [round(s0 + i / FPS, 4) for i in range(len(xs))]
        faces = [[{"score": 0.9, "nx": x, "w": 200.0}] if x is not None else [] for x in xs]
        return {"t": ts, "faces": faces}

    def _run(self, xs, cuts=()):
        seg = self._seg(xs)
        return T.compute_keys([seg], [(10.0, 10.0 + len(xs) / FPS)], [0.0], FPS, 1920.0, 607.5, 960.0, P, [list(cuts)])

    def test_degrau_seco_no_corte(self):
        xs = [600.0] * 48 + [1200.0] * 48
        r = self._run(xs, cuts=[10.0 + 48 / FPS])
        self.assertEqual(len(r["blocos"]), 2)
        kt = [k for k in r["chaves"] if abs(k[0] - 2.0) < 0.05]
        self.assertTrue(any(abs(k[1] - 600) < 1 for k in kt) and any(abs(k[1] - 1200) < 1 for k in kt))

    def test_sem_rosto_cai_no_cx_da_camera_com_aviso(self):
        r = self._run([None] * 48)
        self.assertEqual(r["blocos"][0]["origem"], "padrao")
        self.assertTrue(any("tracking_sem_rosto" in a for a in r["avisos"]))
        self.assertTrue(all(abs(k[1] - 960) < 1 for k in r["chaves"]))

    def test_borda_clampa_na_janela(self):
        r = self._run([100.0] * 48)
        self.assertTrue(all(k[1] >= 607.5 / 2 - 1e-6 for k in r["chaves"]))
        self.assertTrue(any("tracking_borda" in a for a in r["avisos"]))

    def test_multirosto_fica_na_camera(self):
        seg = self._seg([700.0] * 48)
        seg["faces"] = [[{"score": 0.9, "nx": 700.0, "w": 200.0}, {"score": 0.9, "nx": 1400.0, "w": 190.0}] for _ in range(48)]
        r = T.compute_keys([seg], [(10.0, 12.0)], [0.0], FPS, 1920.0, 607.5, 960.0, P, [[]])
        self.assertEqual(r["blocos"][0]["origem"], "camera")
        self.assertTrue(any("tracking_multirosto" in a for a in r["avisos"]))

    def test_determinismo(self):
        xs = list(800 + 40 * np.sin(np.arange(96) / 9))
        self.assertEqual(self._run(xs), self._run(xs))


if __name__ == "__main__":
    unittest.main()
