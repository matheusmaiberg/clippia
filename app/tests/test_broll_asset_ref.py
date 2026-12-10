"""B1: `file: "asset:<sha12>"` no clip.json resolve pelo manifesto (render e pré-voo usam resolve_broll_file)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.cliplayout import episode_assets_dir, load_episode_manifest, save_episode_manifest  # noqa: E402
from core.paths import Campaign  # noqa: E402
from factories.edit.render import resolve_broll_file  # noqa: E402

SHA = "0123456789ab" + "c" * 28


class ResolveBrollFile(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "cortes").mkdir()
        self.c = Campaign(self.root)
        d = episode_assets_dir(self.root, "ep1")
        d.mkdir(parents=True)
        self.f = d / "vaca-xyz-3s.mp4"
        self.f.write_bytes(b"v")
        m = load_episode_manifest(self.root, "ep1")
        m["itens"][SHA] = {"arquivo": self.f.name, "sha1": SHA}
        save_episode_manifest(self.root, "ep1", m)
        self.clip = self.root / "cortes" / "001 Teste"
        self.clip.mkdir()

    def test_asset_sha12_resolve_pelo_manifesto(self):
        self.assertEqual(resolve_broll_file("asset:" + SHA[:12], self.c, self.clip, "ep1"), self.f)

    def test_asset_inexistente_erro(self):
        with self.assertRaises(SystemExit):
            resolve_broll_file("asset:ffffffffffff", self.c, self.clip, "ep1")

    def test_absoluto_continua_valendo(self):
        self.assertEqual(resolve_broll_file(str(self.f), self.c, self.clip, "ep1"), self.f)

    def test_nome_simples_continua_em_assets_do_clipe(self):
        p = resolve_broll_file("x.mp4", self.c, self.clip, "ep1")
        self.assertEqual(p.parent.parent, self.clip)
        self.assertEqual(p.name, "x.mp4")


if __name__ == "__main__":
    unittest.main()
