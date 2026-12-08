"""Pós-revisão #3 — conflitos entre efeitos ativos (registry carrega `conflicts`, ids com @versão, alvo ativo, min_gap por pares)."""
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.registry import Registry
from factories.effects.core import conflicts as CF

PUNCH = "macro.emphasis.punch-hit@1"


def _erro(fs, codigo):
    return [f for f in fs if f["codigo"] == codigo and f["nivel"] == "ERRO"]


class TestRegistryCarregaConflicts(unittest.TestCase):
    def test_conflicts_do_effect_json(self):
        reg = Registry.discover()
        eff = reg.get(PUNCH)
        self.assertTrue(eff.conflicts)
        codigos = {c.get("codigo") for c in eff.conflicts}
        self.assertIn("fx_punch_sob_broll", codigos)
        self.assertEqual(reg.get("video.broll.fullscreen@1").conflicts[0]["id"], "video.zoom.punch-in")
        self.assertIn("conflicts", eff.to_dict())


class TestMatching(unittest.TestCase):
    def test_id_com_versao_casa_com_id_sem_versao(self):
        ativos = [
            {"id": PUNCH, "t0": 2.0, "t1": 3.0,
             "conflicts": [{"id": "video.broll.fullscreen", "regra": "sobreposicao_temporal",
                            "nivel": "ERRO", "codigo": "fx_punch_sob_broll"}]},
            {"id": "video.broll.fullscreen@1", "t0": 1.5, "t1": 3.0},
        ]
        self.assertEqual(len(_erro(CF.validar_conflitos(ativos, {}), "fx_punch_sob_broll")), 1)

    def test_alvo_ausente_nao_dispara(self):
        ativos = [{"id": PUNCH, "t0": 2.0, "t1": 3.0,
                   "conflicts": [{"id": "video.broll.fullscreen", "regra": "sobreposicao_temporal",
                                  "nivel": "ERRO", "codigo": "fx_punch_sob_broll"},
                                 {"id": "macro.algo.inexistente", "regra": "fonte_unica", "nivel": "ERRO"}]}]
        self.assertEqual(CF.validar_conflitos(ativos, {}), [])

    def test_sem_sobreposicao_nao_dispara(self):
        ativos = [
            {"id": PUNCH, "t0": 10.0, "t1": 11.0,
             "conflicts": [{"id": "video.broll.fullscreen", "regra": "sobreposicao_temporal",
                            "nivel": "ERRO", "codigo": "fx_punch_sob_broll"}]},
            {"id": "video.broll.fullscreen@1", "t0": 1.5, "t1": 3.0},
        ]
        self.assertEqual(CF.validar_conflitos(ativos, {}), [])

    def test_slot_alvo_casa_com_slot_ativo(self):
        ativos = [
            {"id": "macro.interlude.ducked@1", "slot": None,
             "conflicts": [{"slot": "V30.overlay", "regra": "fonte_unica", "nivel": "ERRO", "codigo": "fx_overlay_duplo"}]},
            {"id": "overlay.hf@1", "slot": "V30"},
        ]
        self.assertEqual(len(_erro(CF.validar_conflitos(ativos, {}), "fx_overlay_duplo")), 1)
        self.assertEqual(CF.validar_conflitos(ativos[:1], {}), [])

    def test_min_gap_uma_instancia_nao_dispara(self):
        ativos = [{"id": PUNCH, "t0": 2.0, "t1": 3.0,
                   "conflicts": [{"id": "macro.emphasis.punch-hit", "regra": "min_gap_s", "valor": 6.0, "nivel": "ERRO"}]}]
        self.assertEqual(CF.validar_conflitos(ativos, {}), [])

    def test_min_gap_duas_instancias(self):
        c = [{"id": "macro.emphasis.punch-hit", "regra": "min_gap_s", "valor": 6.0, "nivel": "ERRO"}]
        perto = [{"id": PUNCH, "instance": "a", "t0": 2.0, "t1": 3.0, "conflicts": c},
                 {"id": PUNCH, "instance": "b", "t0": 6.0, "t1": 7.0, "conflicts": c}]
        fs = CF.validar_conflitos(perto, {})
        self.assertEqual(len(_erro(fs, "fx_conflito_min_gap_s")), 1, fs)   # um achado por par, não um por lado
        longe = [{"id": PUNCH, "instance": "a", "t0": 2.0, "t1": 3.0, "conflicts": c},
                 {"id": PUNCH, "instance": "b", "t0": 12.0, "t1": 13.0, "conflicts": c}]
        self.assertEqual(CF.validar_conflitos(longe, {}), [])


class TestClipReal(unittest.TestCase):
    """fx_punch_sob_broll dispara de fato com o registry real (clip/1 com effects + broll)."""

    def _fs(self, spec):
        ativos = CF.ativos_do_clip(spec, Registry.discover())
        return CF.validar_conflitos(ativos, {})

    def test_punch_sob_broll_dispara(self):
        spec = {"broll": [{"file": "x.mp4", "src_start": 0, "start": 1.5, "end": 3.0}],
                "effects": [{"id": "fx02", "use": PUNCH, "t0": 2.0, "params": {"intensity": "forte"}}]}
        fs = self._fs(spec)
        e = _erro(fs, "fx_punch_sob_broll")
        self.assertEqual(len(e), 1, fs)
        self.assertEqual(e[0]["origin"]["instance"], "fx02")

    def test_sem_broll_nao_dispara(self):
        spec = {"effects": [{"id": "fx02", "use": PUNCH, "t0": 2.0, "params": {"intensity": "forte"}}]}
        self.assertEqual(self._fs(spec), [])

    def test_broll_longe_nao_dispara(self):
        spec = {"broll": [{"file": "x.mp4", "src_start": 0, "start": 20.0, "end": 21.5}],
                "effects": [{"id": "fx02", "use": PUNCH, "t0": 2.0, "params": {}}]}
        self.assertEqual(self._fs(spec), [])

    def test_dois_punch_a_menos_de_6s(self):
        spec = {"effects": [{"id": "fx01", "use": PUNCH, "t0": 2.0, "params": {}},
                            {"id": "fx02", "use": PUNCH, "t0": 5.0, "params": {}}]}
        self.assertEqual(len(_erro(self._fs(spec), "fx_conflito_min_gap_s")), 1)

    def test_um_punch_sozinho_limpo(self):
        spec = {"effects": [{"id": "fx01", "use": PUNCH, "t0": 2.0, "params": {}}]}
        self.assertEqual(self._fs(spec), [])


class TestPreflightWiring(unittest.TestCase):
    def test_helper_do_preflight_reporta_punch_sob_broll(self):
        from factories.edit import helpers
        spec = {"broll": [{"file": "x.mp4", "src_start": 0, "start": 1.5, "end": 3.0}],
                "effects": [{"id": "fx02", "use": PUNCH, "t0": 2.0, "params": {}}]}
        fs = helpers._fx_conflitos(spec, {})
        self.assertTrue(any(f["codigo"] == "fx_punch_sob_broll" and f["nivel"] == "ERRO" and "t" in f for f in fs), fs)

    def test_helper_overlay_duplo_unica_fonte(self):
        from factories.edit import helpers
        fs = helpers._fx_conflitos({"interludes": [{"x": 1}]}, {"overlay": {"engine": "hf"}})
        self.assertEqual([f["codigo"] for f in fs].count("fx_overlay_duplo"), 1)


class TestMacroExpansaoFindings(unittest.TestCase):
    """H0-4: macro com param obrigatório ausente reporta fx_param no pré-voo."""

    def _fs(self, spec):
        from factories.effects.core.registry import Registry
        from factories.effects.core import conflicts as CF
        ativos = CF.ativos_do_clip(spec, Registry.discover())
        return CF.validar_conflitos(ativos, {})

    def test_interlude_ducked_sem_type_gera_fx_param(self):
        """macro.interlude.ducked sem 'type' obrigatório -> ERRO fx_param."""
        spec = {"effects": [{"id": "fx01", "use": "macro.interlude.ducked@1", "t0": 2.0, "params": {}}]}
        fs = self._fs(spec)
        erros = [f for f in fs if f["codigo"] == "fx_param" and f["nivel"] == "ERRO"]
        self.assertTrue(erros, fs)
        # O erro deve ter origin.macro
        self.assertTrue(any(f.get("origin", {}).get("macro") == "macro.interlude.ducked@1" for f in erros), erros)


if __name__ == "__main__":
    unittest.main()
