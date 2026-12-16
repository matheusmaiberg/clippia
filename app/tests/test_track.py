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

    def test_chaves_carregam_nose_dx(self):
        # rosto em cx=950 (largura 200) com nariz em nx=1000 (dx +0.25); ny=100 vs cy=90 (h 200): dy +0.05
        # olhos em ex=980/ey=95: midpoint ((980+1000)/2=990, (95+100)/2=97.5) -> adx +0.20, ady +0.0375
        ts = [round(10.0 + i / FPS, 4) for i in range(48)]
        faces = [[{"score": 0.9, "nx": 1000.0, "ny": 100.0, "ex": 980.0, "ey": 95.0, "cx": 950.0, "cy": 90.0, "w": 200.0, "h": 200.0}] for _ in ts]
        r = T.compute_keys([{"t": ts, "faces": faces}], [(10.0, 10.0 + len(ts) / FPS)], [0.0], FPS, 1920.0, 607.5, 960.0, P, [[]])
        self.assertTrue(r["chaves"])
        self.assertTrue(all(len(k) == 7 for k in r["chaves"]))
        self.assertTrue(all(abs(k[2] - 0.25) < 0.05 for k in r["chaves"]))
        self.assertTrue(all(abs(k[3] - 0.05) < 0.05 for k in r["chaves"]))
        self.assertTrue(all(abs(k[4] - 0.20) < 0.05 for k in r["chaves"]))
        self.assertTrue(all(abs(k[5] - 0.0375) < 0.05 for k in r["chaves"]))
        self.assertTrue(all(abs(k[6] - 97.5) < 0.2 for k in r["chaves"]))   # altura do ponto médio olhos<->nariz (px da fonte)

    def test_degrau_seco_no_corte(self):
        xs = [600.0] * 48 + [1200.0] * 48
        r = self._run(xs, cuts=[10.0 + 48 / FPS])
        self.assertEqual(len(r["blocos"]), 2)
        kt = [k for k in r["chaves"] if abs(k[0] - 2.0) < 0.05]
        self.assertTrue(any(abs(k[1] - 600) < 1 for k in kt) and any(abs(k[1] - 1200) < 1 for k in kt))

    def test_sem_rosto_sem_camera_cai_no_cx_padrao_com_aviso(self):
        r = self._run([None] * 48)
        self.assertEqual(r["blocos"][0]["origem"], "padrao")
        self.assertTrue(any("tracking_sem_rosto" in a and "(padrão)" in a for a in r["avisos"]))
        self.assertTrue(all(abs(k[1] - 960) < 1 for k in r["chaves"]))

    def test_sem_rosto_usa_o_cx_da_janela_de_camera(self):
        seg = self._seg([None] * 48)
        cams = T.cameras_to_pre([[10.0, 12.0, 1300.0]], [(10.0, 12.0)], [0.0])
        r = T.compute_keys([seg], [(10.0, 12.0)], [0.0], FPS, 1920.0, 607.5, 960.0, P, [[]], cameras_pre=cams)
        self.assertTrue(all(abs(k[1] - 1300) < 1 for k in r["chaves"]))
        self.assertTrue(any("(da câmera)" in a for a in r["avisos"]))

    def test_multirosto_e_por_bloco_plano_fechado_no_mesmo_trecho_segue_o_rosto(self):
        """Trecho com plano aberto (2 rostos) e depois fechado (1 rosto): só o aberto vai para a câmera; o fechado segue o rosto."""
        ts = [round(10.0 + i / FPS, 4) for i in range(96)]
        faces = [[{"score": 0.9, "nx": 400.0, "w": 120.0}, {"score": 0.9, "nx": 1660.0, "w": 114.0}] for _ in range(48)] +                 [[{"score": 0.9, "nx": 1172.0, "w": 354.0}] for _ in range(48)]
        cams = T.cameras_to_pre([[10.0, 14.0, 1664.0]], [(10.0, 14.0)], [0.0])
        r = T.compute_keys([{"t": ts, "faces": faces}], [(10.0, 14.0)], [0.0], FPS, 1920.0, 607.5, 960.0, P, [[10.0 + 48 / FPS]], cameras_pre=cams)
        self.assertEqual([b["origem"] for b in r["blocos"]], ["camera", "rosto"])
        self.assertTrue(any(abs(k[1] - 1172) < 5 for k in r["chaves"] if k[0] > 2.1))

    def test_cameras_to_pre_converte_para_a_linha_concatenada(self):
        out = T.cameras_to_pre([[20.0, 24.0, 1000.0]], [(10.0, 14.0), (20.0, 26.0)], [0.0, 4.0])
        self.assertEqual(out, [(4.0, 8.0, 1000.0)])

    def test_plano_relampago_na_borda_do_trecho(self):
        xs = [800.0] * 96 + [1200.0] * 6                    # 0,25 s do outro plano colado no fim
        seg = self._seg(xs)
        corte = 10.0 + 96 / FPS
        r = T.compute_keys([seg], [(10.0, 10.0 + len(xs) / FPS)], [0.0], FPS, 1920.0, 607.5, 960.0, P, [[corte]])
        self.assertTrue(any("tracking_plano_relampago" in a for a in r["avisos"]))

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

    def test_degrau_de_bloco_nao_entra_na_vel_max(self):
        r = self._run([600.0] * 48 + [1200.0] * 48, cuts=[10.0 + 48 / FPS])
        self.assertLess(r["metricas"]["vel_max_px_fonte"], 5.0)

    def test_degrau_no_meio_do_frame_do_corte(self):
        r = self._run([600.0] * 48 + [1200.0] * 48, cuts=[10.0 + 48 / FPS])
        t_corte = 48 / FPS                                   # frame 48 é o 1º do novo plano
        self.assertTrue(any(abs(k[0] - (t_corte - 0.5 / FPS)) < 1e-3 and abs(k[1] - 1200) < 1 for k in r["chaves"]))
        self.assertTrue(any(abs(k[0] - (t_corte - 0.5 / FPS)) < 1e-3 and abs(k[1] - 600) < 1 for k in r["chaves"]))

    def test_costura_usa_a_duracao_real_do_trecho_nao_a_nominal(self):
        seg1, seg2 = self._seg([800.0] * 50, s0=10.0), self._seg([800.0] * 50 + [1200.0] * 48, s0=20.0)   # trecho 1: 50 frames (nominal 48)
        r = T.compute_keys([seg1, seg2], [(10.0, 10.0 + 48 / FPS), (20.0, 20.0 + 98 / FPS)], [0.0, 48 / FPS], FPS, 1920.0, 607.5, 960.0, P,
                           [[], [20.0 + 50 / FPS]])
        ts = [k[0] for k in r["chaves"]]
        self.assertEqual(ts, sorted(ts))
        corte = 50 / FPS + 50 / FPS - 0.5 / FPS               # offset real do trecho 2 (50 frames) + frame 50 do trecho 2, meio frame antes
        self.assertTrue(any(abs(k[0] - corte) < 1e-3 and abs(k[1] - 1200) < 1 for k in r["chaves"]))

    def test_corte_com_pts_da_cena_levemente_acima_do_frame_cai_no_frame_certo(self):
        xs = [600.0] * 48 + [1200.0] * 48
        c = 10.0 + 48 / FPS + 0.00003                         # pts do ffmpeg com 6 casas vs ts arredondado em 4
        r = self._run(xs, cuts=[c])
        self.assertEqual([b["ate"] for b in r["blocos"]][0], round(10.0 + 48 / FPS, 3))

    def test_ec_alto_com_rosto_centrado_e_baixo_com_rosto_fora(self):
        r = self._run([960.0] * 48)
        self.assertEqual(r["metricas"]["ec"], 1.0)
        self.assertIn("erro_corte", r["metricas"]["ec_por_causa"])

    def test_falso_positivo_caixa_estatica_larga_e_descartada(self):
        seg = self._seg([800.0] * 48)
        for i, f in enumerate(seg["faces"]):
            f.append({"score": 0.95, "nx": 300.0 + (40 if i % 2 else -300) * (i % 5), "w": 600.0})   # logo grande e instável
        r = T.compute_keys([seg], [(10.0, 12.0)], [0.0], FPS, 1920.0, 607.5, 960.0, P, [[]])
        self.assertEqual(r["blocos"][0]["origem"], "rosto")
        self.assertGreater(r["metricas"]["ec_por_causa"]["falso_positivo"], 0)
        self.assertTrue(all(abs(k[1] - 800) < 5 for k in r["chaves"]))

    def test_determinismo(self):
        xs = list(800 + 40 * np.sin(np.arange(96) / 9))
        self.assertEqual(self._run(xs), self._run(xs))


if __name__ == "__main__":
    unittest.main()
