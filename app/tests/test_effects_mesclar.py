"""Pós-revisão #9 — mesclar_achados não pode colapsar achados distintos do mesmo código."""
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.effects.core.conflicts import mesclar_achados, validar_conflitos


class TestMesclar(unittest.TestCase):
    def test_dois_sons_desconhecidos_distintos_coexistem(self):
        novos = validar_conflitos([], {}, None, som_desconhecidos=[
            {"campo": "sound", "msg": "som nao encontrado: boom"},
            {"campo": "sound", "msg": "som nao encontrado: zap"},
        ])
        m = mesclar_achados([], novos)
        self.assertEqual(len(m), 2)
        self.assertEqual(len(mesclar_achados(m, novos)), 2)       # idempotente

    def test_mesmo_achado_repetido_colapsa_no_mais_severo(self):
        a = {"nivel": "AVISO", "codigo": "fx_som_desconhecido", "campo": "sound", "msg": "som nao encontrado: boom"}
        b = {"nivel": "ERRO", "codigo": "fx_som_desconhecido", "campo": "sound", "msg": "som nao encontrado: boom"}
        m = mesclar_achados([a], [b])
        self.assertEqual(len(m), 1)
        self.assertEqual(m[0]["nivel"], "ERRO")

    def test_origens_diferentes_nao_colapsam(self):
        base = {"nivel": "ERRO", "codigo": "fx_x", "campo": "sound", "msg": "m"}
        m = mesclar_achados([], [{**base, "origin": {"macro": "a", "instance": "1"}},
                                 {**base, "origin": {"macro": "a", "instance": "2"}}])
        self.assertEqual(len(m), 2)

    def test_mesmo_codigo_e_campo_com_msg_diferente_mais_severo_vence(self):
        # contrato antigo (test_effects_conflicts): sem `valor`/origem, a mensagem de um nível diferente não cria um 2o achado
        m = mesclar_achados([{"nivel": "AVISO", "codigo": "c", "campo": "x", "msg": "aviso"}],
                            [{"nivel": "ERRO", "codigo": "c", "campo": "x", "msg": "erro"}])
        self.assertEqual(len(m), 1)
        self.assertEqual(m[0]["nivel"], "ERRO")


if __name__ == "__main__":
    unittest.main()
