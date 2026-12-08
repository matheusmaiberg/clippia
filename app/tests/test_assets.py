"""Testes para assets-index e assets-scan (sons do media-use e sintetizados)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.assets import manifest as assets_manifest
from factories.assets import meta as assets_meta
from core.settings import load as settings
from core.paths import ASSETS_ROOT, PROJECT_ROOT


def touch(p: Path, data: bytes):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


class AssetsIndexTests(unittest.TestCase):
    """Testes para assets-index: manifesto por episódio e duplicatas."""
    
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.campaign_root = self.tmp
        # Estrutura: campanha/assets/ep1/broll/, campanha/assets/ep2/broll/
        for ep in ["ep1", "ep2"]:
            (self.campaign_root / "assets" / ep / "broll").mkdir(parents=True)
            (self.campaign_root / "assets" / ep / "_manifest").mkdir(parents=True)
    
    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)
    
    def test_assets_index_generates_manifest_per_episode(self):
        """assets_index gera manifesto.json por episódio."""
        # Criar manifesto para ep1
        manifest1 = {
            "schema": "episode-assets/1",
            "episode": "ep1",
            "itens": {
                "sha1abc": {"arquivo": "a.mp4", "sha1": "sha1abc", "usado_em": ["001 Teste"]},
                "sha1def": {"arquivo": "b.mp4", "sha1": "sha1def", "usado_em": []}
            }
        }
        (self.campaign_root / "assets" / "ep1" / "_manifest" / "manifesto.json").write_text(json.dumps(manifest1))
        
        # Criar manifesto para ep2
        manifest2 = {
            "schema": "episode-assets/1",
            "episode": "ep2",
            "itens": {
                "sha1ghi": {"arquivo": "c.mp4", "sha1": "sha1ghi", "usado_em": ["002 Outro"]}
            }
        }
        (self.campaign_root / "assets" / "ep2" / "_manifest" / "manifesto.json").write_text(json.dumps(manifest2))
        
        result = assets_manifest.assets_index(self.campaign_root)
        
        self.assertEqual(len(result["episodios"]), 2)
        self.assertIn("ep1", result["episodios"])
        self.assertIn("ep2", result["episodios"])
        self.assertEqual(len(result["episodios"]["ep1"]["itens"]), 2)
        self.assertEqual(len(result["episodios"]["ep2"]["itens"]), 1)
        self.assertEqual(len(result["duplicatas"]), 0)
    
    def test_assets_index_finds_duplicates(self):
        """assets_index encontra duplicatas (mesmo SHA1 em episódios diferentes)."""
        # Mesmo SHA1 em ep1 e ep2
        manifest1 = {
            "schema": "episode-assets/1",
            "episode": "ep1",
            "itens": {
                "sha1abc": {"arquivo": "a.mp4", "sha1": "sha1abc", "usado_em": ["001 Teste"]}
            }
        }
        (self.campaign_root / "assets" / "ep1" / "_manifest" / "manifesto.json").write_text(json.dumps(manifest1))
        
        manifest2 = {
            "schema": "episode-assets/1",
            "episode": "ep2",
            "itens": {
                "sha1abc": {"arquivo": "a.mp4", "sha1": "sha1abc", "usado_em": ["002 Outro"]}
            }
        }
        (self.campaign_root / "assets" / "ep2" / "_manifest" / "manifesto.json").write_text(json.dumps(manifest2))
        
        result = assets_manifest.assets_index(self.campaign_root)
        
        self.assertEqual(len(result["duplicatas"]), 1)
        dup = result["duplicatas"][0]
        self.assertEqual(dup["sha1"], "sha1abc")
        self.assertEqual(set(dup["episodios"]), {"ep1", "ep2"})


class MediaUseSoundsTests(unittest.TestCase):
    """Testes para importação de sons do media-use (19 sons Pixabay)."""
    
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        # Simular estrutura do media-use
        self.media_use_root = self.tmp / ".claude" / "skills" / "media-use"
        self.media_use_audio = self.media_use_root / "audio" / "assets" / "sfx"
        self.media_use_audio.mkdir(parents=True)
        
        # Criar alguns arquivos de som fake e manifesto
        (self.media_use_audio / "thud.wav").write_bytes(b"fake thud")
        (self.media_use_audio / "pop.wav").write_bytes(b"fake pop")
        (self.media_use_audio / "whoosh.wav").write_bytes(b"fake whoosh")
        
        manifest = {
            "sounds": [
                {"name": "thud", "path": "thud.wav", "description": "Thud sound"},
                {"name": "pop", "path": "pop.wav", "description": "Pop sound"},
                {"name": "whoosh", "path": "whoosh.wav", "description": "Whoosh sound"}
            ]
        }
        (self.media_use_audio / "manifest.json").write_text(json.dumps(manifest))
    
    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)
    
    def test_scan_media_use_sounds(self):
        """scan_media_use_sounds importa sons do media-use com metadados corretos."""
        items = assets_manifest.scan_media_use_sounds(self.media_use_root)
        
        self.assertEqual(len(items), 3)
        for item in items:
            self.assertEqual(item["tipo"], "sons")
            self.assertEqual(item["licenca"], "livre")
            self.assertIsNone(item["ia_gerado"])  # null até revisão manual
            self.assertEqual(item["fonte"], "media-use/Pixabay")
            self.assertIn("media-use", item["tags"])
            self.assertIn("pixabay", item["tags"])
            self.assertEqual(len(item["id"]), 40)  # SHA1
            self.assertTrue(item["path"].startswith("sons/media-use/"))


class SynthesizedSoundsTests(unittest.TestCase):
    """Testes para importação de sons sintetizados (sfx_bus)."""
    
    def test_scan_synthesized_sounds(self):
        """scan_synthesized_sounds importa sons do sfx_bus com fonte synth:<nome>."""
        # Mock do sfx_bus
        class MockSfxBus:
            LIB = {
                "thud": "expr1",
                "pop": "expr2"
            }
            DB = {"thud": -6, "pop": -16}
            
            @staticmethod
            def synth_library(dest):
                dest.mkdir(parents=True, exist_ok=True)
                out = {}
                for name, expr in MockSfxBus.LIB.items():
                    f = dest / f"{name}.wav"
                    f.write_bytes(b"fake " + name.encode())
                    out[name] = f
                return out
        
        items = assets_manifest.scan_synthesized_sounds(MockSfxBus)
        
        self.assertEqual(len(items), 2)
        for item in items:
            self.assertEqual(item["tipo"], "sons")
            self.assertEqual(item["licenca"], "propria")
            self.assertEqual(item["ia_gerado"], False)
            self.assertTrue(item["fonte"].startswith("synth:"))
            self.assertIn(item["fonte"], ["synth:thud", "synth:pop"])
            self.assertEqual(len(item["id"]), 40)  # SHA1


class AssetsScanWithImportsTests(unittest.TestCase):
    """Testes de integração: assets-scan com --import-media-use e --import-synth."""
    
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        # Configurar ASSETS_ROOT temporário
        self.assets_root = self.tmp / "content" / "assets"
        self.assets_root.mkdir(parents=True)
        (self.assets_root / "sons").mkdir()
        (self.assets_root / "_entrada").mkdir()
        
        # Mock media-use
        self.media_use_root = self.tmp / ".claude" / "skills" / "media-use"
        self.media_use_audio = self.media_use_root / "audio" / "assets" / "sfx"
        self.media_use_audio.mkdir(parents=True)
        (self.media_use_audio / "thud.wav").write_bytes(b"fake thud")
        manifest = {"sounds": [{"name": "thud", "path": "thud.wav", "description": "Thud"}]}
        (self.media_use_audio / "manifest.json").write_text(json.dumps(manifest))
    
    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)
    
    def test_assets_scan_imports_media_use(self):
        """assets-scan --import-media-use adiciona sons à biblioteca global."""
        # Simular o que o comando faz
        itens = assets_manifest.load(self.assets_root)
        new_sounds = assets_manifest.scan_media_use_sounds(self.media_use_root)
        
        added = 0
        for s in new_sounds:
            if s["id"] not in itens:
                itens[s["id"]] = s
                added += 1
        
        assets_manifest.save(self.assets_root, itens)
        
        # Verificar
        self.assertEqual(added, 1)
        reloaded = assets_manifest.load(self.assets_root)
        self.assertEqual(len(reloaded), 1)
        item = list(reloaded.values())[0]
        self.assertEqual(item["licenca"], "livre")
        self.assertIsNone(item["ia_gerado"])
        self.assertEqual(item["fonte"], "media-use/Pixabay")
    
    def test_assets_scan_imports_synth(self):
        """assets-scan --import-synth adiciona sons sintetizados à biblioteca global."""
        class MockSfxBus:
            LIB = {"thud": "expr1"}
            @staticmethod
            def synth_library(dest):
                dest.mkdir(parents=True, exist_ok=True)
                f = dest / "thud.wav"
                f.write_bytes(b"fake")
                return {"thud": f}
        
        itens = assets_manifest.load(self.assets_root)
        synth_sounds = assets_manifest.scan_synthesized_sounds(MockSfxBus)
        
        added = 0
        for s in synth_sounds:
            if s["id"] not in itens:
                itens[s["id"]] = s
                added += 1
        
        assets_manifest.save(self.assets_root, itens)
        
        self.assertEqual(added, 1)
        reloaded = assets_manifest.load(self.assets_root)
        item = list(reloaded.values())[0]
        self.assertEqual(item["licenca"], "propria")
        self.assertEqual(item["ia_gerado"], False)
        self.assertEqual(item["fonte"], "synth:thud")


class AssetsCheckBlocksUnknownAI(unittest.TestCase):
    """Testes para assets-check: bloqueia ia_gerado: null até revisão manual."""
    
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.assets_root = self.tmp / "content" / "assets"
        self.assets_root.mkdir(parents=True)
    
    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)
    
    def test_usable_blocks_ia_gerado_null(self):
        """ia_gerado: null bloqueia uso (precisa revisão manual)."""
        item = {
            "tipo": "sons",
            "path": "sons/test.wav",
            "licenca": "livre",
            "ia_gerado": None,  # null = não confirmado
            "contem_logo": False,
            "ausente": False
        }
        why = assets_manifest.usable(item)
        self.assertIn("não confirmado como não-IA", why)
    
    def test_usable_blocks_ia_gerado_true(self):
        """ia_gerado: true bloqueia (gerado por IA proibido)."""
        item = {
            "tipo": "sons",
            "path": "sons/test.wav",
            "licenca": "livre",
            "ia_gerado": True,
            "contem_logo": False,
            "ausente": False
        }
        why = assets_manifest.usable(item)
        self.assertIn("gerado por IA (proibido)", why)
    
    def test_usable_allows_ia_gerado_false(self):
        """ia_gerado: false permite uso."""
        item = {
            "tipo": "sons",
            "path": "sons/test.wav",
            "licenca": "livre",
            "ia_gerado": False,
            "contem_logo": False,
            "ausente": False
        }
        why = assets_manifest.usable(item)
        self.assertEqual(why, [])


if __name__ == "__main__":
    unittest.main()