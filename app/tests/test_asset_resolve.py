"""B2: resolve_asset / find_asset_by_sha1 resolvem pelo manifesto do episódio (assets/<ep>/broll + _manifest)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.cliplayout import (  # noqa: E402
    episode_assets_dir,
    find_asset_by_sha1,
    load_episode_manifest,
    resolve_asset,
    save_episode_manifest,
)

SHA_A = "a1b2c3d4e5f6" + "0" * 28
SHA_B = "a1b2c3d4e5f6" + "9" * 28      # mesmo prefixo de 12 chars de SHA_A (colisão forçada)
SHA_C = "ffeeddccbbaa" + "1" * 28


def add(root: Path, ep: str, sha: str, nome: str) -> Path:
    d = episode_assets_dir(root, ep)
    d.mkdir(parents=True, exist_ok=True)
    f = d / nome                       # nome SEM sha: é como o download-asset grava
    f.write_bytes(b"v")
    m = load_episode_manifest(root, ep)
    m["itens"][sha] = {"arquivo": nome, "sha1": sha}
    save_episode_manifest(root, ep, m)
    return f


class ResolveAssetManifesto(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "cortes").mkdir()

    def test_episodio_atual_por_sha12(self):
        f = add(self.root, "ep1", SHA_A, "vaca-xyz-3s.mp4")
        self.assertEqual(resolve_asset(self.root, "asset:" + SHA_A[:12], "ep1"), f)

    def test_sha1_completo(self):
        f = add(self.root, "ep1", SHA_A, "vaca-xyz-3s.mp4")
        self.assertEqual(resolve_asset(self.root, "asset:" + SHA_A, "ep1"), f)

    def test_outro_episodio(self):
        f = add(self.root, "ep2", SHA_C, "gato-abc-1s.mp4")
        self.assertEqual(resolve_asset(self.root, "asset:" + SHA_C[:12], "ep1"), f)

    def test_ausente_erro_claro(self):
        add(self.root, "ep1", SHA_A, "vaca-xyz-3s.mp4")
        with self.assertRaises(SystemExit) as cm:
            resolve_asset(self.root, "asset:deadbeef0000", "ep1")
        self.assertIn("deadbeef0000", str(cm.exception))

    def test_ambiguo_erro_claro(self):
        add(self.root, "ep1", SHA_A, "a.mp4")
        add(self.root, "ep1", SHA_B, "b.mp4")
        with self.assertRaises(SystemExit) as cm:
            resolve_asset(self.root, "asset:" + SHA_A[:12], "ep1")
        self.assertIn("ambíguo", str(cm.exception))
        # o sha completo desambigua
        self.assertEqual(resolve_asset(self.root, "asset:" + SHA_B, "ep1").name, "b.mp4")

    def test_item_do_manifesto_sem_arquivo_em_disco_nao_conta(self):
        f = add(self.root, "ep1", SHA_A, "a.mp4")
        f.unlink()
        with self.assertRaises(SystemExit):
            resolve_asset(self.root, "asset:" + SHA_A[:12], "ep1")

    def test_find_asset_by_sha1_usa_manifesto(self):
        f = add(self.root, "ep1", SHA_A, "vaca-xyz-3s.mp4")
        self.assertEqual(find_asset_by_sha1(self.root, SHA_A, "ep1"), f)
        self.assertIsNone(find_asset_by_sha1(self.root, SHA_C, "ep1"))


if __name__ == "__main__":
    unittest.main()
