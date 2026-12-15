"""Fix round 1 / Critical 1: `_resolve_inputs` do audit sem `--spec` (layout novo e legado)."""
import json
import shutil
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import yamlstrict as YS  # noqa: E402
from factories.audit import cli as AC  # noqa: E402

SPEC = {"schema": "clip/1", "id": "C01", "recipe": "podcasts/cheio", "segments": [[1.0, 3.0]]}


def _args():
    return Namespace(spec="", recipe="", preflight="", score="", clip="C01")


class ResolveInputsSemSpec(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(self.d, ignore_errors=True))
        self.c = SimpleNamespace(root=self.d)
        self.fontes = self.d / "_fontes"
        self.fontes.mkdir(parents=True)

    def test_layout_novo_clip_yaml_recipe_yaml(self):
        vdir = self.fontes / "a"
        vdir.mkdir()
        YS.write_canonical(vdir / "clip.yaml", SPEC)
        YS.write_canonical(vdir / "recipe.yaml", {"schema": "recipe/1", "name": "podcasts/cheio", "version": 1})
        sp, rp, _pf, _sc, rn = AC._resolve_inputs(self.c, _args(), self.fontes, dict(SPEC), spec_hint=vdir / "clip.yaml")
        self.assertEqual(Path(sp), vdir / "clip.yaml")
        self.assertEqual(Path(rp), vdir / "recipe.yaml")
        self.assertEqual(rn, "cheio")

    def test_legado_clip_json_recipe_json(self):
        (self.fontes / "cheio.clip.json").write_text(json.dumps(SPEC), encoding="utf-8")
        (self.fontes / "cheio.recipe.json").write_text(json.dumps({"name": "podcasts/cheio", "version": 1}), encoding="utf-8")
        sp, rp, _pf, _sc, rn = AC._resolve_inputs(self.c, _args(), self.fontes, dict(SPEC), spec_hint=None)
        self.assertEqual(Path(sp), self.fontes / "cheio.clip.json")
        self.assertEqual(Path(rp), self.fontes / "cheio.recipe.json")
        self.assertEqual(rn, "cheio")


if __name__ == "__main__":
    unittest.main()
