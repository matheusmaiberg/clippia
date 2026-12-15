"""F2 do PRD receitas-yaml-camadas: specs novos em clip.yaml + snapshot + resolver único (gate G2)."""
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import cliplayout as CP  # noqa: E402
from core import yamlstrict as YS  # noqa: E402


def _spec(**kw):
    base = {"schema": "clip/1", "id": "C01", "recipe": "podcasts/simple", "segments": [[1.0, 3.0]]}
    base.update(kw)
    return base


class ResolverUnico(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(self.d, ignore_errors=True))
        self.vdir = self.d / "_fontes" / "a"
        self.vdir.mkdir(parents=True)

    def test_spec_path_prefere_yaml_e_cai_para_json(self):
        self.assertEqual(CP.spec_path(self.vdir), self.vdir / "clip.yaml")   # alvo de escrita nova
        (self.vdir / "clip.json").write_text(json.dumps(_spec()), encoding="utf-8")
        self.assertEqual(CP.spec_path(self.vdir), self.vdir / "clip.json")   # legado
        YS.write_canonical(self.vdir / "clip.yaml", _spec())
        self.assertEqual(CP.spec_path(self.vdir), self.vdir / "clip.yaml")   # novo vence

    def test_read_spec_dois_formatos(self):
        (self.vdir / "clip.json").write_text(json.dumps(_spec()), encoding="utf-8")
        self.assertEqual(CP.read_spec(self.vdir / "clip.json"), _spec())
        YS.write_canonical(self.vdir / "clip.yaml", _spec())
        self.assertEqual(CP.read_spec(self.vdir / "clip.yaml"), _spec())

    def test_sha_novo_e_canonico_legado_e_bytes(self):
        # YAML digitado com ordem/espaçamento diferentes -> sha canônico estável, != sha dos bytes
        (self.vdir / "clip.yaml").write_text("segments:\n- [1.0, 3.0]\nschema: clip/1\nrecipe: podcasts/simple\nid: C01\n",
                                             encoding="utf-8", newline="\n")
        esperado = YS.canonical_sha1(_spec())
        self.assertEqual(CP.spec_sha1(self.vdir / "clip.yaml"), esperado)
        self.assertNotEqual(CP.spec_sha1(self.vdir / "clip.yaml"),
                            hashlib.sha1((self.vdir / "clip.yaml").read_bytes()).hexdigest())
        (self.vdir / "clip.json").write_text(json.dumps(_spec(), indent=1), encoding="utf-8")
        self.assertEqual(CP.spec_sha1(self.vdir / "clip.json"),
                         hashlib.sha1((self.vdir / "clip.json").read_bytes()).hexdigest())

    def _pasta_nova(self, nome_spec, spec_writer, num="001"):
        folder = self.d / f"{num} Titulo"
        vdir = folder / "_fontes" / "a"
        vdir.mkdir(parents=True)
        spec_writer(vdir)
        (vdir / "saida.json").write_text(json.dumps({"recipe": "simple", "mp4": str(folder / "simple-a.mp4")}),
                                         encoding="utf-8")
        (folder / "simple-a.mp4").write_bytes(b"x")
        return folder

    def test_promoted_e_version_clip_aceitam_yaml_e_json_legado(self):
        f_yaml = self._pasta_nova("clip.yaml", lambda v: YS.write_canonical(v / "clip.yaml", _spec()))
        rec = CP.promoted_clip(f_yaml)
        self.assertIsNotNone(rec)
        self.assertEqual(rec[0].name, "clip.yaml")
        self.assertEqual(CP.version_clip(f_yaml, "a")[0].name, "clip.yaml")
        f_json = self._pasta_nova("clip.json", lambda v: (v / "clip.json").write_text(json.dumps(_spec()), encoding="utf-8"), num="002")
        rec = CP.promoted_clip(f_json)
        self.assertEqual(rec[0].name, "clip.json")
        self.assertEqual(CP.version_clip(f_json, "a")[0].name, "clip.json")

    def test_recipe_snapshot_yaml_e_legado(self):
        YS.write_canonical(self.vdir / "recipe.yaml", {"name": "podcasts/simple", "version": 3})
        self.assertEqual(CP.read_recipe_snapshot(self.vdir)["version"], 3)
        (self.vdir / "recipe.yaml").unlink()
        (self.vdir / "simple.recipe.json").write_text(json.dumps({"name": "podcasts/simple", "version": 2}), encoding="utf-8")
        self.assertEqual(CP.read_recipe_snapshot(self.vdir)["version"], 2)


class PersistirSpec(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(self.d, ignore_errors=True))
        self.folder = self.d / "001 Titulo"
        self.folder.mkdir(parents=True)
        self.c = SimpleNamespace(root=self.d)

    def test_layout_novo_grava_clip_yaml_canonico(self):
        from factories.edit.helpers import _persistir_spec
        p = _persistir_spec(self.c, _spec(), self.folder, "", recipe_name="podcasts/simple", recipe_version=1)
        self.assertEqual(p.name, "clip.yaml")
        self.assertEqual(p, self.folder / "_fontes" / "a" / "clip.yaml")
        self.assertEqual(CP.read_spec(p), _spec())
        self.assertEqual(p.read_bytes(), YS.canonical_bytes(_spec()))

    def test_spec_invalido_bloqueia_na_montagem(self):
        from factories.edit.helpers import validar_spec_estrito
        with self.assertRaises(SystemExit) as cm:
            validar_spec_estrito(_spec(chave_inventada=1))
        self.assertIn("$.chave_inventada", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
