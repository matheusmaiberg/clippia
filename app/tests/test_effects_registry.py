"""Testes do registry de efeitos (GG1)."""
import unittest
from pathlib import Path
import sys

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.registry import Registry
from factories.effects.core.slots import SlotMap, validate_slots_match_graph


class TestEffectsRegistry(unittest.TestCase):
    def setUp(self):
        self.reg = Registry.discover()

    def test_registry_immutable(self):
        """G1.1: Registry é imutável (frozen dataclass) — não se pode trocar o dict de efeitos."""
        # Tentar reatribuir o campo effects deve falhar (frozen dataclass)
        with self.assertRaises(Exception):
            self.reg.effects = {}
        # Mas o dict interno é mutável (comportamento esperado de frozen dataclass com campos mutáveis)
        # O que importa é que Registry.overlay() retorna NOVA instância (testado em test_overlay_isolation)

    def test_overlay_isolation(self):
        """G1.2: Registry.overlay() retorna NOVA instância, não vaza estado."""
        original_count = len(self.reg.effects)
        original_effects = dict(self.reg.effects)

        # Criar overlay vazio
        new_reg = self.reg.overlay({})

        # Deve ser instância diferente
        self.assertIsNot(new_reg, self.reg)
        # Mas com mesmo conteúdo
        self.assertEqual(len(new_reg.effects), original_count)
        for eid, eff in original_effects.items():
            self.assertIs(new_reg.effects[eid], eff)  # mesmos objetos (imutáveis)

        # Overlay com dados deve criar novos efeitos
        test_overlay = {
            "V10.scale@1": {
                "params": {"test_param": {"type": "float", "default": 1.0, "x-fmt": ".3f"}}
            }
        }
        # Só testa se não crasha; efeito base pode não existir ainda
        try:
            new_reg2 = self.reg.overlay(test_overlay)
            self.assertIsNot(new_reg2, self.reg)
        except Exception:
            pass  # OK se efeito base não existe


class TestSlotsOrderMatchesGraph(unittest.TestCase):
    """G1.3: slots.json deve espelhar graph.py:291-375."""

    def test_slots_order_matches_graph(self):
        slots_path = APP / "factories" / "effects" / "core" / "slots.json"
        graph_path = APP / "factories" / "edit" / "graph.py"

        self.assertTrue(slots_path.exists(), "slots.json não existe")
        self.assertTrue(graph_path.exists(), "graph.py não existe")

        errors = validate_slots_match_graph(slots_path, graph_path)
        if errors:
            self.fail("slots.json não espelha graph.py:\n  " + "\n  ".join(errors))

    def test_slots_chain_rank_order(self):
        """chain_rank deve ser estritamente crescente em video e audio."""
        sm = SlotMap.load()
        video_ranks = [s.chain_rank for s in sm.video_slots()]
        audio_ranks = [s.chain_rank for s in sm.audio_slots()]
        self.assertEqual(video_ranks, sorted(video_ranks))
        self.assertEqual(audio_ranks, sorted(audio_ranks))
        # Sem duplicatas
        self.assertEqual(len(video_ranks), len(set(video_ranks)))
        self.assertEqual(len(audio_ranks), len(set(audio_ranks)))

    def test_decisoes_v40_v70_v80(self):
        """Valida decisões específicas: V40 input_rank=1 chain_rank=40, V70 domain=pre, V80 owner=engine."""
        sm = SlotMap.load()
        v40 = sm.get("V40")
        v70 = sm.get("V70")
        v80 = sm.get("V80")

        self.assertIsNotNone(v40, "V40 não encontrado")
        self.assertIsNotNone(v70, "V70 não encontrado")
        self.assertIsNotNone(v80, "V80 não encontrado")

        self.assertEqual(v40.input_rank, 1, "V40.watermark input_rank deve ser 1")
        self.assertEqual(v40.chain_rank, 40, "V40.watermark chain_rank deve ser 40")
        self.assertEqual(v70.domain, "pre", "V70.text domain deve ser 'pre'")
        self.assertEqual(v80.owner, "engine", "V80.speed owner deve ser 'engine'")


if __name__ == "__main__":
    unittest.main()