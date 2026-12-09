"""Propagação e dedupe de findings da cadeia de áudio (cue/bed/resolver)."""
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.edit import graph
from factories.edit.timeline import Timeline
from factories.effects.core.contract import AssetView


def _recipe(**extra):
    r = {
        "canvas": {"w": 1080, "h": 1920, "fps": 30, "source_w": 1920},
        "audio": {"edge_fade_s": 0.015},
    }
    r.update(extra)
    return r


class TestAudioFindings(unittest.TestCase):
    def setUp(self):
        self.tl = Timeline(segments=[(0.0, 6.0)], speed=1.0)

    def _tail(self, cues):
        findings = []
        graph._audio_tail(_recipe(sfx_cues=cues), self.tl, "[ca]", 1, [], None,
                          assets=AssetView(), findings_out=findings)
        return findings

    def test_dois_sons_desconhecidos_distintos(self):
        findings = self._tail([{"sound": "synth:naoexiste", "at": 1.0},
                               {"sound": "synth:outro", "at": 2.0}])
        self.assertEqual(len(findings), 2, findings)
        self.assertTrue(all(f["codigo"] == "fx_som_desconhecido" for f in findings))
        self.assertEqual({f["valor"] for f in findings}, {"synth:naoexiste", "synth:outro"})

    def test_mesmo_som_repetido_um_finding(self):
        findings = self._tail([{"sound": "synth:naoexiste", "at": 1.0},
                               {"sound": "synth:naoexiste", "at": 2.0}])
        self.assertEqual(len(findings), 1, findings)
        self.assertEqual(findings[0]["codigo"], "fx_som_desconhecido")

    def test_synth_e_asset_com_mesmo_sufixo_coexistem(self):
        """`synth:zz` e `asset:zz` são sons distintos: a identidade do achado é o id completo."""
        findings = self._tail([{"sound": "synth:zz", "at": 1.0},
                               {"sound": "asset:zz", "at": 2.0}])
        self.assertEqual(len(findings), 2, findings)
        self.assertEqual({f["valor"] for f in findings}, {"synth:zz", "asset:zz"})

    def test_aviso_nao_vira_excecao(self):
        r = _recipe(sfx_cues=[{"sound": "synth:naoexiste", "at": 1.0}])
        findings = []
        fg, inputs, audio, idx, _ = graph._audio_tail(r, self.tl, "[ca]", 1, [], None,
                                                      assets=AssetView(), findings_out=findings)
        self.assertTrue(findings)
        self.assertEqual(inputs, [])
        self.assertEqual(idx, 1)
        self.assertEqual(audio, "[ca]")


if __name__ == "__main__":
    unittest.main()
