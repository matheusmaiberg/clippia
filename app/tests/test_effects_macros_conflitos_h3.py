"""H3 — comportamento dos conflitos C/D/G da revisão, com registry real e o helper do pré-voo."""
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.edit import helpers
from factories.effects.core import conflicts as CF
from factories.effects.core.compose import expand_effect
from factories.effects.core.registry import Registry

SM, PUNCH, INTER = "macro.broll.smooth@1", "macro.emphasis.punch-hit@1", "macro.interlude.ducked@1"
IP = {"type": "stat-counter", "type_params": {"from": 1, "to": 4, "label": "ROUNDS"}}
ASSET = {"asset": "asset:000000000001"}


def _cods(fs):
    return [f["codigo"] for f in fs]


class TestH3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = Registry.discover()

    def _fs(self, effects, recipe=None):
        # mesmo caminho do pré-voo
        return helpers._fx_conflitos({"effects": effects}, recipe or {}, self.reg)

    def test_macro_interlude_expande_sem_achados(self):
        eff = self.reg.get(INTER)
        atom, fs = expand_effect(eff, dict(IP), registry=self.reg)
        self.assertEqual(fs, [])
        self.assertEqual([a.use for a in atom], ["motion.stat-counter@1", "audio.music.duck-window@1"])
        dur = {a.use: a.anchor["dur"] for a in atom}
        self.assertEqual(set(dur.values()), {2.0})
        duck = next(a for a in atom if a.use.startswith("audio.music"))
        self.assertEqual(duck.params["gain_db"], -9)   # param direto, sem aritmética no macro

    def test_interlude_tipo_ausente_e_duracao_fora_do_limite(self):
        self.assertIn("fx_param", _cods(self._fs([{"id": "i", "use": INTER, "t0": 2.0, "params": {}}])))
        self.assertTrue(any(f["codigo"] == "fx_param" for f in
                            self._fs([{"id": "i", "use": INTER, "t0": 2.0, "params": {**IP, "dur_s": 9}}])))

    def test_C_punch_sob_broll_smooth(self):
        fs = self._fs([{"id": "b", "use": SM, "t0": 2.0, "params": ASSET},
                       {"id": "p", "use": PUNCH, "t0": 2.5, "params": {}}])
        self.assertIn("fx_punch_sob_broll", _cods(fs))
        self.assertTrue(any(f["codigo"] == "fx_punch_sob_broll" and f["nivel"] == "ERRO" for f in fs))
        longe = self._fs([{"id": "b", "use": SM, "t0": 2.0, "params": ASSET},
                          {"id": "p", "use": PUNCH, "t0": 12.0, "params": {}}])
        self.assertNotIn("fx_punch_sob_broll", _cods(longe))

    def test_D_zoom_punch_in_atomico_em_t0_dentro_do_broll(self):
        fs = self._fs([{"id": "b", "use": SM, "t0": 2.0, "params": ASSET},
                       {"id": "z", "use": "video.zoom.punch-in@1", "t0": 2.0, "params": {}}])
        achados = [f for f in fs if f["codigo"] == "fx_conflito_sobreposicao_temporal"]
        self.assertEqual(len(achados), 1, fs)             # ida e volta do par = um achado
        fora = self._fs([{"id": "b", "use": SM, "t0": 2.0, "params": ASSET},
                         {"id": "z", "use": "video.zoom.punch-in@1", "t0": 9.0, "params": {}}])
        self.assertEqual(fora, [])

    def test_G_interludio_mais_title_slam_avulso_nao_e_overlay_duplo(self):
        """Ambos são V30 (mesma página HyperFrames, PRD §7.2); D14 trata só de overlay.engine + interludes."""
        fs = self._fs([{"id": "i", "use": INTER, "t0": 2.0, "params": IP},
                       {"id": "t", "use": "motion.title-slam@1", "t0": 8.0,
                        "params": {"name": "A", "sub": "b", "stamp": "c"}}])
        self.assertNotIn("fx_overlay_duplo", _cods(fs))

    def test_dois_interludios_nao_dao_overlay_duplo_mas_gap_curto_sim(self):
        longe = self._fs([{"id": "i", "use": INTER, "t0": 2.0, "params": IP},
                          {"id": "j", "use": INTER, "t0": 9.0, "params": IP}])
        self.assertEqual(longe, [])
        perto = self._fs([{"id": "i", "use": INTER, "t0": 2.0, "params": IP},
                          {"id": "j", "use": INTER, "t0": 4.5, "params": IP}])
        self.assertNotIn("fx_overlay_duplo", _cods(perto))
        self.assertIn("fx_conflito_min_gap_s", _cods(perto))

    def test_D14_overlay_engine_com_interludio_macro_continua_erro(self):
        fs = self._fs([{"id": "i", "use": INTER, "t0": 2.0, "params": IP}], {"overlay": {"engine": "hf"}})
        self.assertEqual(_cods(fs).count("fx_overlay_duplo"), 1)
        self.assertNotIn("fx_overlay_duplo", _cods(self._fs([{"id": "i", "use": INTER, "t0": 2.0, "params": IP}])))


    def test_alvos_distintos_do_mesmo_efeito_sao_achados_separados(self):
        ativos = [
            {"id": "a@1", "instance": "a", "t0": 1.0, "t1": 5.0,
             "conflicts": [{"id": "b@1", "regra": "sobreposicao_temporal", "nivel": "ERRO"},
                           {"id": "c@1", "regra": "sobreposicao_temporal", "nivel": "ERRO"}]},
            {"id": "b@1", "instance": "b", "t0": 2.0, "t1": 3.0},
            {"id": "c@1", "instance": "c", "t0": 2.0, "t1": 3.0},
        ]
        self.assertEqual(len(CF._conflitos_filho_macro(ativos)), 2)

    def test_mesma_regra_niveis_distintos_o_mais_severo_vence(self):
        for ordem in ((("AVISO", "ERRO")), (("ERRO", "AVISO"))):
            ativos = [
                {"id": "a@1", "instance": "a", "t0": 1.0, "t1": 5.0,
                 "conflicts": [{"id": "b@1", "regra": "sobreposicao_temporal", "nivel": n} for n in ordem]},
                {"id": "b@1", "instance": "b", "t0": 2.0, "t1": 3.0},
            ]
            fs = CF._conflitos_filho_macro(ativos)
            self.assertEqual([f["nivel"] for f in fs], ["ERRO"])


if __name__ == "__main__":
    unittest.main()
