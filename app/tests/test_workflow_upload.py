"""Guarda anti-drift: as constantes espelhadas em factories/workflow/upload.py
(que nao pode importar factories.campaign) devem ficar iguais as canonicas de
factories/campaign/contentrewards.py. Se a canonica mudar, este teste falha em
vez de o workflow omitir --wait/--interval explicitos em silencio."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.campaign import contentrewards as CRN  # noqa: E402
from factories.workflow import upload as UP  # noqa: E402


class TConstantesEspelhadas(unittest.TestCase):
    def test_espera_padrao_espelhada(self):
        self.assertEqual(UP.CR_ESPERA_PADRAO_S, 180)
        self.assertEqual(UP.CR_ESPERA_PADRAO_S, CRN.CR_ESPERA_PADRAO_S)

    def test_intervalo_padrao_espelhado(self):
        self.assertEqual(UP.CR_INTERVALO_PADRAO_S, 15)
        self.assertEqual(UP.CR_INTERVALO_PADRAO_S, CRN.CR_INTERVALO_PADRAO_S)


if __name__ == "__main__":
    unittest.main()
