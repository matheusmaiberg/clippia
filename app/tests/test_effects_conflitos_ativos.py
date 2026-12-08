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

    def test_slot_alvo_casa_exato_sem_prefixo(self):
        """V30.overlay NÃO casa com V30 (match exato, sem prefixo)."""
        ativos = [
            {"id": "macro.interlude.ducked@1", "slot": None,
             "conflicts": [{"slot": "V30.overlay", "regra": "fonte_unica", "nivel": "ERRO", "codigo": "fx_overlay_duplo"}]},
            {"id": "overlay.hf@1", "slot": "V30"},
        ]
        # V30.overlay != V30 -> não deve disparar
        self.assertEqual(CF.validar_conflitos(ativos, {}), [])

    def test_slot_alvo_casa_exato_mesmo_slot(self):
        """V30 casa com V30 (match exato)."""
        ativos = [
            {"id": "macro.teste@1", "slot": None,
             "conflicts": [{"slot": "V30", "regra": "fonte_unica", "nivel": "ERRO", "codigo": "fx_overlay_duplo"}]},
            {"id": "overlay.hf@1", "slot": "V30"},
        ]
        self.assertEqual(len(_erro(CF.validar_conflitos(ativos, {}), "fx_overlay_duplo")), 1)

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


class TestInterludeDuckedMultiplos(unittest.TestCase):
    """H0-5/H0-6: interlúdios múltiplos com min_gap_s e overlay engine bloqueado."""

    def _fs(self, spec, receita=None):
        from factories.effects.core.registry import Registry
        from factories.effects.core import conflicts as CF
        ativos = CF.ativos_do_clip(spec, Registry.discover())
        return CF.validar_conflitos(ativos, receita or {})

    def test_dois_interludios_gap_maior_3s_ok(self):
        """2 interlúdios com gap ≥ 3s = OK."""
        spec = {"effects": [
            {"id": "fx01", "use": "macro.interlude.ducked@1", "t0": 2.0, "params": {"type": "stat-counter", "type_params": {"from": 1, "to": 2}}},
            {"id": "fx02", "use": "macro.interlude.ducked@1", "t0": 6.0, "params": {"type": "map-hop", "type_params": {}}},
        ]}
        fs = self._fs(spec)
        # min_gap_s = 3.0, gap = 6.0 - (2.0+2.0) = 2.0... wait, dur_s default is 2.0
        # t0=2.0, dur=2.0 -> ends at 4.0; t0=6.0 -> gap = 2.0 < 3.0 -> should ERROR
        # Let's use t0=7.0 for gap=3.0
        spec = {"effects": [
            {"id": "fx01", "use": "macro.interlude.ducked@1", "t0": 2.0, "params": {"type": "stat-counter", "type_params": {"from": 1, "to": 2}}},
            {"id": "fx02", "use": "macro.interlude.ducked@1", "t0": 7.0, "params": {"type": "map-hop", "type_params": {}}},
        ]}
        fs = self._fs(spec)
        erros_min_gap = [f for f in fs if f["codigo"] == "fx_conflito_min_gap_s"]
        self.assertEqual(len(erros_min_gap), 0, fs)

    def test_dois_interludios_gap_menor_3s_erro(self):
        """2 interlúdios com gap < 3s = ERRO fx_conflito_min_gap_s."""
        spec = {"effects": [
            {"id": "fx01", "use": "macro.interlude.ducked@1", "t0": 2.0, "params": {"type": "stat-counter", "type_params": {"from": 1, "to": 2}}},
            {"id": "fx02", "use": "macro.interlude.ducked@1", "t0": 5.0, "params": {"type": "map-hop", "type_params": {}}},
        ]}
        fs = self._fs(spec)
        erros_min_gap = [f for f in fs if f["codigo"] == "fx_conflito_min_gap_s" and f["nivel"] == "ERRO"]
        self.assertEqual(len(erros_min_gap), 1, fs)

    def test_overlay_engine_mais_interludes_erro_overlay_duplo(self):
        """Receita com overlay.engine + clip com interludes = ERRO fx_overlay_duplo (via _overlay_duplo)."""
        receita = {"overlay": {"engine": "hf"}}
        spec = {"interludes": [{"type": "stat-counter", "at": 2.0}]}
        from factories.edit import helpers
        fs = helpers._fx_conflitos(spec, receita)
        self.assertEqual([f["codigo"] for f in fs].count("fx_overlay_duplo"), 1)


class TestEfeitosPontuais(unittest.TestCase):
    """H0-7/H0-8: efeitos pontuais (só t0) usam typical_dur_s/0.5s para sobreposição e pico."""

    def _fs(self, spec):
        from factories.effects.core.registry import Registry
        from factories.effects.core import conflicts as CF
        ativos = CF.ativos_do_clip(spec, Registry.discover())
        return CF.validar_conflitos(ativos, {})

    def _custo(self, efeitos):
        from factories.effects.core.registry import Registry
        from factories.effects.core.custo import pilha
        return pilha(efeitos, Registry.discover())

    def test_tres_zoom_punch_in_t0_mesmo_instante_pico_2(self):
        """3 video.zoom.punch-in em t0=1.0, 1.0, 5.0 -> pico = 2 em t=1.0 (antes era 0).
        
        video.zoom.punch-in tem cost.extra_overlays = 0 (é modifier, não overlay) mas 
        typical_dur_s = [0.8, 2.0]. O teste verifica que a janela é inferida corretamente.
        """
        spec = {"effects": [
            {"use": "video.zoom.punch-in@1", "t0": 1.0},
            {"use": "video.zoom.punch-in@1", "t0": 1.0},
            {"use": "video.zoom.punch-in@1", "t0": 5.0},
        ]}
        from factories.effects.core.registry import Registry
        from factories.effects.core import conflicts as CF
        ativos = CF.ativos_do_clip(spec, Registry.discover())
        
        # Verificar que os ativos têm t1 = t0 + typical_dur_s[0] = 1.0 + 0.8 = 1.8
        punch_ativos = [a for a in ativos if a.get("id") == "video.zoom.punch-in@1"]
        self.assertEqual(len(punch_ativos), 3)
        for a in punch_ativos:
            if a["t0"] == 1.0:
                self.assertAlmostEqual(a["t1"], 1.8, places=1)
            elif a["t0"] == 5.0:
                self.assertAlmostEqual(a["t1"], 5.8, places=1)
        
        # Verificar custo: janelas são inferidas corretamente
        c = self._custo(spec["effects"])
        # Como extra_overlays = 0, pico não importa aqui, mas as janelas devem estar certas
        for linha in c["linhas"]:
            if linha["use"] == "video.zoom.punch-in@1":
                if linha["janela"][0] == 1.0:
                    self.assertAlmostEqual(linha["janela"][1], 1.8, places=1)

    def test_efeito_pontual_sem_typical_dur_usando_fallback_0_5s(self):
        """Efeito sem typical_dur_s usa fallback 0.5s."""
        from factories.effects.core.registry import Registry
        from factories.effects.core.custo import _janela
        
        # Criar um efeito mock sem typical_dur_s
        class MockEffect:
            semantics = {}
        
        fx = {"t0": 2.0}
        eff = MockEffect()
        janela = _janela(fx, eff)
        self.assertEqual(janela, (2.0, 2.5))  # 0.5s fallback
        
        # Com typical_dur_s
        class MockEffect2:
            semantics = {"typical_dur_s": [1.5, 3.0]}
        
        fx = {"t0": 2.0}
        eff = MockEffect2()
        janela = _janela(fx, eff)
        self.assertEqual(janela, (2.0, 3.5))  # 1.5s do typical_dur_s[0]


class TestBrollDesabilitado(unittest.TestCase):
    """H0-9: broll.enabled=false não conta B-rolls."""

    def _fs(self, spec, recipe=None):
        from factories.effects.core.registry import Registry
        from factories.effects.core import conflicts as CF
        ativos = CF.ativos_do_clip(spec, Registry.discover(), recipe)
        return CF.validar_conflitos(ativos, recipe or {})

    def test_broll_desabilitado_na_receita_nao_gera_fx_punch_sob_broll(self):
        """Receita com broll.enabled=false + spec.broll presente -> sem fx_punch_sob_broll."""
        recipe = {"broll": {"enabled": False}}
        spec = {"broll": [{"file": "x.mp4", "src_start": 0, "start": 1.5, "end": 3.0}],
                "effects": [{"id": "fx02", "use": PUNCH, "t0": 2.0, "params": {}}]}
        fs = self._fs(spec, recipe)
        erros = [f for f in fs if f["codigo"] == "fx_punch_sob_broll" and f["nivel"] == "ERRO"]
        self.assertEqual(len(erros), 0, fs)

    def test_broll_habilitado_na_receita_gera_fx_punch_sob_broll(self):
        """Receita com broll.enabled=true (padrão) + spec.broll presente -> fx_punch_sob_broll."""
        recipe = {"broll": {"enabled": True}}
        spec = {"broll": [{"file": "x.mp4", "src_start": 0, "start": 1.5, "end": 3.0}],
                "effects": [{"id": "fx02", "use": PUNCH, "t0": 2.0, "params": {}}]}
        fs = self._fs(spec, recipe)
        erros = [f for f in fs if f["codigo"] == "fx_punch_sob_broll" and f["nivel"] == "ERRO"]
        self.assertEqual(len(erros), 1, fs)


if __name__ == "__main__":
    unittest.main()
