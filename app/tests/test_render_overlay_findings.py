"""Findings do resolver de overlay precisam virar texto no relatório.

`resolved["warnings"]` é lista de strings; antes os dicts de finding entravam
crus e o relatório imprimia `overlay: {'codigo': ...}`.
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


class TestFindingText(unittest.TestCase):
    def test_formata_codigo_e_msg(self):
        self.assertEqual(
            render.finding_text({"codigo": "fx_som_desconhecido", "nivel": "AVISO", "msg": "som X"}),
            "[fx_som_desconhecido] som X")
        self.assertEqual(render.finding_text({"msg": "sem codigo"}), "[aviso] sem codigo")
        self.assertEqual(render.finding_text({"campo": "sound", "msg": "x"}), "[sound] x")


class TestMakeOverlayWarnings(unittest.TestCase):
    def test_warnings_do_overlay_sao_texto(self):
        finding = {"codigo": "fx_som_desconhecido", "nivel": "AVISO", "msg": "som X"}
        resolved = {"frames": 30, "items": [], "scenes": [], "sfx": [{"som": "x"}], "warnings": [], "moves": []}
        adv = SimpleNamespace(
            HF_VERSION="0",
            FPS=30,
            resolve=lambda plan, words, tl: resolved,
            validate=lambda plan, res: [],
            build_html=lambda res, sprites: ("<html></html>", []),
            write_project=lambda proj, html, sprites: None,
            run=lambda proj, **kw: {"overlay": "ovl.webm"},
        )
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(render, "advanced", adv), \
                mock.patch.object(render.sfx_bus, "resolve_sounds_from_manifest", return_value=({}, [finding])), \
                mock.patch.object(render.sfx_bus, "build_bus", return_value={"file": "bus.wav"}):
            root = Path(tmp)
            c = SimpleNamespace(cache_dir=root / "cache")
            recipe = {"overlay": {"pack": "p", "engine": "hyperframes"}}
            spec = {"id": "C01", "visual_plan": {"x": 1}}
            _, _, info = render.make_overlay(
                c, spec, recipe, [], Timeline(segments=[(0.0, 1.0)]), root / "fontes", "rn", root / "src.mp4")

        self.assertEqual(info["avisos"], ["[fx_som_desconhecido] som X"])
        self.assertTrue(all(isinstance(w, str) for w in info["avisos"]), info["avisos"])

    def test_warnings_none_nao_estoura(self):
        """`advanced.resolve` pode devolver warnings=None; o extend deve tratar como lista vazia."""
        finding = {"codigo": "fx_som_desconhecido", "nivel": "AVISO", "msg": "som X"}
        resolved = {"frames": 30, "items": [], "scenes": [], "sfx": [{"som": "x"}], "warnings": None, "moves": []}
        adv = SimpleNamespace(
            HF_VERSION="0",
            FPS=30,
            resolve=lambda plan, words, tl: resolved,
            validate=lambda plan, res: [],
            build_html=lambda res, sprites: ("<html></html>", []),
            write_project=lambda proj, html, sprites: None,
            run=lambda proj, **kw: {"overlay": "ovl.webm"},
        )
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(render, "advanced", adv), \
                mock.patch.object(render.sfx_bus, "resolve_sounds_from_manifest", return_value=({}, [finding])), \
                mock.patch.object(render.sfx_bus, "build_bus", return_value={"file": "bus.wav"}):
            root = Path(tmp)
            c = SimpleNamespace(cache_dir=root / "cache")
            recipe = {"overlay": {"pack": "p", "engine": "hyperframes"}}
            spec = {"id": "C01", "visual_plan": {"x": 1}}
            _, _, info = render.make_overlay(
                c, spec, recipe, [], Timeline(segments=[(0.0, 1.0)]), root / "fontes", "rn", root / "src.mp4")

        self.assertEqual(info["avisos"], ["[fx_som_desconhecido] som X"])


if __name__ == "__main__":
    unittest.main()


class TestValidateWarningsNulo(unittest.TestCase):
    def test_validate_aceita_warnings_none(self):
        """Risco 4: `advanced.validate` lê `warnings` antes da normalização do make_overlay; None não pode quebrar."""
        from factories.edit import advanced
        self.assertEqual(advanced.validate({"items": []}, {"items": [], "scenes": [], "warnings": None, "dur": 1.0}), [])
