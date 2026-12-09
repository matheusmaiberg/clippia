"""make_interludes não pode estourar quando o resolver de sons devolve avisos.

Regressão: `info` era lido antes de existir (UnboundLocalError) e `info["avisos"]`
era descartado pela reatribuição seguinte. O achado do resolver precisa aparecer
em `info["avisos"]`.
"""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from factories.edit import render
from factories.edit.timeline import Timeline


class TestMakeInterludesFindings(unittest.TestCase):
    def test_finding_do_resolver_entra_em_avisos_sem_excecao(self):
        from factories.motion import interludes as MI

        finding = {"codigo": "fx_som_desconhecido", "nivel": "AVISO", "msg": "som X"}
        wins = [{"id": "i0", "type": "stat-counter", "t0": 0.0, "t1": 2.0}]
        spec = {"id": "C01"}
        recipe = {"interludes": {"workers": 1, "timeout_s": 10}}
        tl = Timeline(segments=[(0.0, 6.0)], speed=1.0)

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(MI, "prepare_assets", return_value=(wins, {}, [])), \
                mock.patch.object(MI, "build_html", return_value=("<html></html>", [{"som": "x"}])), \
                mock.patch.object(MI, "write_project"), \
                mock.patch.object(MI, "cache_key", return_value="k"), \
                mock.patch.object(MI, "run", side_effect=AssertionError("não deveria renderizar (cache hit)")), \
                mock.patch.object(render, "camera_face_boxes", return_value={}), \
                mock.patch.object(render.sfx_bus, "resolve_sounds_from_manifest", return_value=({}, [finding])), \
                mock.patch.object(render.sfx_bus, "build_bus", return_value={"file": "bus.wav"}):
            root = Path(tmp)
            c = SimpleNamespace(cache_dir=root / "cache")
            cached = c.cache_dir / "interludes" / "k.webm"
            cached.parent.mkdir(parents=True)
            cached.write_bytes(b"webm")

            ovl, sfx, info = render.make_interludes(
                c, spec, recipe, wins, tl, root / "fontes", "rn", src=None)

        self.assertEqual(ovl, cached)
        self.assertIn(finding, info["avisos"])
        self.assertEqual(info["avisos"], [finding])
        self.assertEqual(sfx[0]["file"], "bus.wav")


if __name__ == "__main__":
    unittest.main()
