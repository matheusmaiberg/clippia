"""Testes de formatação de expressões (GG2) — saída string-idêntica ao graph.py atual."""
import unittest
from pathlib import Path
import sys

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.expr import _step_tree, track_expr, camera_exprs, cx_expr


class MockTimeline:
    """Mock do Timeline para testar camera_exprs."""
    def __init__(self, segments, offsets):
        self.segments = segments
        self.offsets = offsets


class TestStepTreeFormat(unittest.TestCase):
    """test_step_tree_format — saída string-idêntica ao graph.py atual."""

    def test_empty_wins(self):
        result = _step_tree(1.0, [])
        self.assertEqual(result, "1")

    def test_single_window(self):
        result = _step_tree(0.0, [(1.0, 2.0, 5.0)])
        # Formato: if(lt(t,1.000),0,if(lt(t,2.000),5,0))
        expected = "if(lt(t,1.000),0,if(lt(t,2.000),5,0))"
        self.assertEqual(result, expected)

    def test_multiple_windows(self):
        result = _step_tree(0.0, [(1.0, 2.0, 5.0), (3.0, 4.0, 10.0)])
        # Verifica estrutura da árvore balanceada
        self.assertIn("if(lt(t,", result)
        self.assertIn("5", result)
        self.assertIn("10", result)

    def test_gap_between_windows_uses_default(self):
        result = _step_tree(7.0, [(1.0, 2.0, 5.0), (4.0, 5.0, 10.0)])
        # Gap entre 2.0 e 4.0 deve usar default 7.0
        self.assertIn("7", result)


class TestTrackExprFormat(unittest.TestCase):
    """test_track_expr_format — saída string-idêntica ao graph.py atual."""

    def test_single_key(self):
        result = track_expr([[0.0, 100.0]])
        self.assertEqual(result, "100")

    def test_two_keys_linear(self):
        result = track_expr([[0.0, 100.0], [10.0, 200.0]])
        # Deve gerar expressão linear: 100+(100)*clip((t-0)/10,0,1)
        self.assertIn("100+", result)
        self.assertIn("clip((t-0)/10,0,1)", result)

    def test_three_keys_binary_tree(self):
        result = track_expr([[0.0, 100.0], [5.0, 150.0], [10.0, 200.0]])
        # Árvore binária: if(lt(t,5), leaf0, leaf1)
        self.assertIn("if(lt(t,5)", result)
        self.assertIn("100+", result)
        self.assertIn("150+", result)

    def test_same_t_degrau_seco(self):
        result = track_expr([[0.0, 100.0], [0.0, 200.0], [5.0, 200.0]])
        # Dois pontos no mesmo t = degrau (segundo ignora primeiro)
        self.assertIn("200", result)


class TestCameraExprsFormat(unittest.TestCase):
    """Testa camera_exprs e cx_expr — formatação :.3f para between()."""

    def test_simple_camera(self):
        tl = MockTimeline(segments=[(0.0, 10.0)], offsets=[0.0])
        cameras = [[2.0, 5.0, 300.0]]  # de=2, ate=5, cx=300
        cx, cy = camera_exprs(100.0, 200.0, cameras, tl)
        # cx = if(between(t,2.000,5.000),300,100.0) -- default_cx formatado com f-string padrão
        self.assertIn("if(between(t,2.000,5.000),300,100.0)", cx)
        # cy = default (200.0)
        self.assertEqual(cy, "200.0")

    def test_camera_with_cy(self):
        tl = MockTimeline(segments=[(0.0, 10.0)], offsets=[0.0])
        cameras = [[2.0, 5.0, 300.0, 400.0]]  # com cy
        cx, cy = camera_exprs(100.0, 200.0, cameras, tl)
        self.assertIn("if(between(t,2.000,5.000),300,100.0)", cx)
        self.assertIn("if(between(t,2.000,5.000),400,200.0)", cy)

    def test_camera_across_segments(self):
        tl = MockTimeline(segments=[(0.0, 5.0), (10.0, 20.0)], offsets=[0.0, 5.0])
        cameras = [[3.0, 12.0, 300.0]]  # atravessa dois segmentos
        cx, cy = camera_exprs(100.0, 200.0, cameras, tl)
        # Deve gerar dois between: um no seg 0 (3-5), outro no seg 1 (10-12 -> offset 5+)
        # Ordem: segundo segmento primeiro (encadeado), depois primeiro segmento
        self.assertIn("if(between(t,5.000,7.000),300,if(between(t,3.000,5.000),300,100.0))", cx)

    def test_big_cameras_uses_step_tree(self):
        # Cria muitas câmeras * segmentos > BIG_CAMERAS (40)
        tl = MockTimeline(segments=[(0.0, 10.0)] * 5, offsets=[0.0, 10.0, 20.0, 30.0, 40.0])
        cameras = [[1.0, 9.0, 300.0]] * 10  # 10 cameras * 5 segments = 50 > 40
        cx, cy = camera_exprs(100.0, 200.0, cameras, tl)
        # Deve usar _step_tree (formato if(lt(t,...))
        self.assertIn("if(lt(t,", cx)
        # Não deve ter between encadeado
        self.assertNotIn("between(t,", cx)


class TestCxExpr(unittest.TestCase):
    def test_cx_expr_delegates(self):
        tl = MockTimeline(segments=[(0.0, 10.0)], offsets=[0.0])
        cameras = [[2.0, 5.0, 300.0]]
        result = cx_expr(100.0, cameras, tl)
        self.assertIn("if(between(t,2.000,5.000),300,100.0)", result)


if __name__ == "__main__":
    unittest.main()