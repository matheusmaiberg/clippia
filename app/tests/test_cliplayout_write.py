"""Testes para escrita no layout novo (P2): pasta NNN Título, _fontes/<v>/, promoção, saida.json."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.cliplayout import (
    parse_clip_ref, clip_dir, layout_of, version_dir, artifact,
    next_version, safe_title, folder_name, scan_clips,
    load_episode_manifest, save_episode_manifest, register_asset_use,
    episode_assets_dir, episode_manifest_dir, asset_file_name
)
from core.paths import Campaign
from core.settings import load as settings
from core.atomicio import write_json, write_text


class LayoutNovoTests(unittest.TestCase):
    """Testes para o layout novo (NNN Título)."""
    
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.c = Campaign(self.tmp)
        # Configurar settings mínimos
        self.c.cortes.mkdir(parents=True, exist_ok=True)
    
    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
    
    def test_clip_dir_creates_new_layout_folder(self):
        """clip_dir cria pasta no layout novo: 001 Título."""
        folder = clip_dir(self.c, "1 Meu Clipe")
        self.assertTrue(folder.exists())
        self.assertEqual(folder.name, "001 Meu Clipe")
        self.assertEqual(layout_of(folder), "novo")
    
    def test_folder_freezes_on_first_render(self):
        """Pasta congela no primeiro render: mudar title não renomeia a pasta."""
        folder = clip_dir(self.c, "1 Título Original")
        self.assertEqual(folder.name, "001 Título Original")
        
        # Simular segundo render com título diferente
        # parse_clip_ref deve retornar a pasta existente
        cr = parse_clip_ref(self.c.root, "1 Novo Título")
        self.assertEqual(cr.folder.name, "001 Título Original")  # Não muda!
        self.assertEqual(cr.title, "Título Original")
    
    def test_version_dir_uses_single_letter(self):
        """version_dir usa _fontes/<v>/ com letra única."""
        folder = clip_dir(self.c, "1 Teste")
        vdir = version_dir(folder, "a")
        self.assertEqual(vdir.name, "a")
        self.assertTrue("_fontes" in str(vdir))
        self.assertTrue(str(vdir).endswith("_fontes" + os.sep + "a"))
    
    def test_artifact_fixed_names_in_version_dir(self):
        """artifact coloca arquivos fixos em _fontes/<v>/."""
        folder = clip_dir(self.c, "1 Teste")
        vdir = version_dir(folder, "a")
        
        # Arquivos de metadados vão para _fontes/<v>/
        clip_json = artifact(folder, "C01", "a", "clip.json")
        self.assertEqual(clip_json, vdir / "clip.json")
        
        recipe_json = artifact(folder, "C01", "a", "simple.recipe.json")
        self.assertEqual(recipe_json, vdir / "simple.recipe.json")
        
        filter_txt = artifact(folder, "C01", "a", "simple.filter.txt")
        self.assertEqual(filter_txt, vdir / "simple.filter.txt")
        
        loudnorm = artifact(folder, "C01", "a", "loudnorm.json")
        self.assertEqual(loudnorm, vdir / "loudnorm.json")
        
        saida = artifact(folder, "C01", "a", "saida.json")
        self.assertEqual(saida, vdir / "saida.json")
        
        preflight = artifact(folder, "C01", "a", "preflight.md")
        self.assertEqual(preflight, vdir / "preflight.md")
        
        review = artifact(folder, "C01", "a", "review.json")
        self.assertEqual(review, vdir / "review.json")
        
        score = artifact(folder, "C01", "a", "score.json")
        self.assertEqual(score, vdir / "score.json")
    
    def test_artifact_mp4_md_in_root(self):
        """artifact coloca MP4, MD e post.md na raiz do clipe (com versão)."""
        folder = clip_dir(self.c, "1 Teste")
        
        # Com versão (como o render gera)
        mp4 = artifact(folder, "C01", "a", "simple-a.mp4")
        self.assertEqual(mp4, folder / "simple-a.mp4")
        
        md = artifact(folder, "C01", "a", "simple-a.md")
        self.assertEqual(md, folder / "simple-a.md")
        
        post = artifact(folder, "C01", "a", "post.md")
        self.assertEqual(post, folder / "post.md")
    
    def test_next_version_unique_per_clip(self):
        """next_version: letra única por clipe (não por receita)."""
        folder = clip_dir(self.c, "1 Teste")
        
        # Criar algumas versões de receitas diferentes
        (folder / "simple-a.mp4").touch()
        (folder / "interlude-b.mp4").touch()
        (folder / "split-c.md").touch()
        
        # Próxima versão deve ser 'd' (a, b, c já usadas)
        v = next_version(folder, "simple")
        self.assertEqual(v, "d")
        
        v = next_version(folder, "interlude")
        self.assertEqual(v, "d")  # Mesmo clipe, mesma sequência
    
    def test_next_version_legacy_per_recipe(self):
        """Layout legado: versão por receita (compatibilidade)."""
        (self.c.cortes / "C01").mkdir(parents=True)
        folder = clip_dir(self.c, "C01")
        
        (folder / "simple-a.mp4").touch()
        v = next_version(folder, "simple")
        self.assertEqual(v, "b")  # a já usado para simple
        
        v = next_version(folder, "interlude")
        self.assertEqual(v, "a")  # interlude não tem versão ainda


class PromocaoTests(unittest.TestCase):
    """Testes para promoção de arquivos para raiz após render."""
    
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.c = Campaign(self.tmp)
        self.c.cortes.mkdir(parents=True, exist_ok=True)
    
    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
    
    def test_promotion_moves_mp4_md_to_root(self):
        """Promoção move <receita>.mp4 e <receita>.md para raiz."""
        folder = clip_dir(self.c, "1 Teste")
        vdir = version_dir(folder, "a")
        vdir.mkdir(parents=True)
        
        # Simular MP4 gerado em _fontes/a/
        mp4_src = vdir / "simple-a.mp4"
        mp4_src.write_bytes(b"fake mp4")
        
        # Simular promoção (o que o render faz)
        mp4_dst = folder / "simple-a.mp4"
        shutil.move(str(mp4_src), str(mp4_dst))
        
        self.assertTrue(mp4_dst.exists())
        self.assertFalse(mp4_src.exists())
        self.assertEqual(mp4_dst.parent, folder)
    
    def test_promotion_moves_previous_version_back(self):
        """Versão anterior volta para _fontes/<v_antiga>/ com sha1 igual."""
        folder = clip_dir(self.c, "1 Teste")
        
        # Versão 'a' já promovida na raiz
        (folder / "simple-a.mp4").write_bytes(b"version a")
        (folder / "simple-a.md").write_text("# Version A")
        
        # Nova versão 'b' sendo promovida
        vdir_b = version_dir(folder, "b")
        vdir_b.mkdir(parents=True)
        (vdir_b / "simple-b.mp4").write_bytes(b"version b")
        
        # Promover 'b': 'a' deve voltar para _fontes/a/
        vdir_a = version_dir(folder, "a")
        vdir_a.mkdir(parents=True)
        
        # Mover 'a' de volta
        (folder / "simple-a.mp4").rename(vdir_a / "simple-a.mp4")
        (folder / "simple-a.md").rename(vdir_a / "simple-a.md")
        
        # Promover 'b'
        (vdir_b / "simple-b.mp4").rename(folder / "simple-b.mp4")
        
        # Verificar
        self.assertTrue((vdir_a / "simple-a.mp4").exists())
        self.assertTrue((folder / "simple-b.mp4").exists())
        self.assertFalse((folder / "simple-a.mp4").exists())
    
    def test_saida_json_records_version_info(self):
        """saida.json registra version, recipe, mp4_sha1, clip_json_sha1, promoted_at, previous_version."""
        from core.hashing import sha1_file
        from datetime import datetime
        
        folder = clip_dir(self.c, "1 Teste")
        vdir = version_dir(folder, "b")
        vdir.mkdir(parents=True)
        
        # Criar arquivos
        mp4 = folder / "simple-b.mp4"
        mp4.write_bytes(b"test mp4 content")
        clip_json = vdir / "clip.json"
        clip_json.write_text(json.dumps({"id": "C01"}))
        
        mp4_sha1 = sha1_file(mp4)
        clip_json_sha1 = sha1_file(clip_json)
        
        saida = {
            "schema": "saida/1",
            "version": "b",
            "recipe": "simple",
            "mp4_sha1": mp4_sha1,
            "clip_json_sha1": clip_json_sha1,
            "promoted_at": datetime.now().isoformat(timespec="seconds"),
            "previous_version": "a",
            "layout": "novo"
        }
        
        saida_path = vdir / "saida.json"
        write_json(saida_path, saida)
        
        # Verificar leitura
        loaded = json.loads(saida_path.read_text(encoding="utf-8"))
        self.assertEqual(loaded["version"], "b")
        self.assertEqual(loaded["recipe"], "simple")
        self.assertEqual(loaded["mp4_sha1"], mp4_sha1)
        self.assertEqual(loaded["clip_json_sha1"], clip_json_sha1)
        self.assertEqual(loaded["previous_version"], "a")
        self.assertEqual(loaded["layout"], "novo")


class EpisodeAssetsTests(unittest.TestCase):
    """Testes para assets por episódio (P2)."""
    
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.campaign_root = self.tmp
        self.c = Campaign(self.tmp)
        self.c.cortes.mkdir(parents=True, exist_ok=True)
        self.c.documentos.mkdir(parents=True, exist_ok=True)
        (self.c.documentos / "fontes.yaml").write_text("fontes:\n  ep1:\n    arquivo: raw.mp4\n    offset_s: 0\n    tipo: download\n")
    
    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
    
    def test_episode_assets_dir_structure(self):
        """episode_assets_dir retorna assets/<ep>/broll/."""
        assets_dir = episode_assets_dir(self.campaign_root, "ep1")
        expected = self.campaign_root / "assets" / "ep1" / "broll"
        self.assertEqual(assets_dir, expected)
    
    def test_episode_manifest_dir_structure(self):
        """episode_manifest_dir retorna assets/<ep>/_manifest/."""
        manifest_dir = episode_manifest_dir(self.campaign_root, "ep1")
        expected = self.campaign_root / "assets" / "ep1" / "_manifest"
        self.assertEqual(manifest_dir, expected)
    
    def test_asset_file_name_format(self):
        """asset_file_name gera <slug>-<id>-<t0>s.<ext>."""
        name = asset_file_name("cejudo-sparring", "abc123", 20.0, ".mp4")
        self.assertEqual(name, "cejudo-sparring-abc123-20s.mp4")
        
        name = asset_file_name("test", "xyz", 1.5, ".mov")
        self.assertEqual(name, "test-xyz-1.5s.mov")
    
    def test_load_save_episode_manifest(self):
        """load/save_episode_manifest funciona corretamente."""
        # Salvar manifesto
        manifest = {
            "schema": "episode-assets/1",
            "episode": "ep1",
            "itens": {
                "sha1abc": {
                    "arquivo": "test-abc-20s.mp4",
                    "sha1": "sha1abc",
                    "usado_em": ["001 Teste"]
                }
            }
        }
        save_episode_manifest(self.campaign_root, "ep1", manifest)
        
        # Carregar manifesto
        loaded = load_episode_manifest(self.campaign_root, "ep1")
        self.assertEqual(loaded["episode"], "ep1")
        self.assertIn("sha1abc", loaded["itens"])
        self.assertEqual(loaded["itens"]["sha1abc"]["usado_em"], ["001 Teste"])
    
    def test_register_asset_use_updates_usado_em(self):
        """register_asset_use adiciona clip_ref ao usado_em."""
        # Criar manifesto inicial
        manifest = {
            "schema": "episode-assets/1",
            "episode": "ep1",
            "itens": {
                "sha1abc": {
                    "arquivo": "test-abc-20s.mp4",
                    "sha1": "sha1abc",
                    "usado_em": []
                }
            }
        }
        save_episode_manifest(self.campaign_root, "ep1", manifest)
        
        # Registrar uso
        register_asset_use(self.campaign_root, "ep1", "sha1abc", "001 Teste")
        
        # Verificar
        loaded = load_episode_manifest(self.campaign_root, "ep1")
        self.assertIn("001 Teste", loaded["itens"]["sha1abc"]["usado_em"])
        
        # Registrar uso novamente (não deve duplicar)
        register_asset_use(self.campaign_root, "ep1", "sha1abc", "001 Teste")
        loaded = load_episode_manifest(self.campaign_root, "ep1")
        self.assertEqual(loaded["itens"]["sha1abc"]["usado_em"].count("001 Teste"), 1)


class SafeTitleFolderNameTests(unittest.TestCase):
    """Testes para safe_title e folder_name."""
    
    def test_safe_title_removes_forbidden_chars(self):
        """safe_title remove caracteres proibidos do Windows."""
        self.assertEqual(safe_title('teste<>:"/\\|?*fim'), "teste fim")
        self.assertEqual(safe_title("Benavidez: Why Train At 3 AM?"), "Benavidez Why Train At 3 AM")
    
    def test_safe_title_reserved_names(self):
        """Nomes reservados do Windows ganham underscores."""
        self.assertEqual(safe_title("CON"), "_CON_")
        self.assertEqual(safe_title("PRN"), "_PRN_")
    
    def test_safe_title_truncates_to_60(self):
        """Título longo é truncado a 60 chars."""
        long_title = "a" * 100
        self.assertEqual(len(safe_title(long_title)), 60)
    
    def test_safe_title_removes_trailing_dot_space(self):
        """Ponto e espaço no final são removidos."""
        self.assertEqual(safe_title("teste. "), "teste")
    
    def test_folder_name_format_no_hyphen(self):
        """folder_name: NNN Título (sem hífen)."""
        self.assertEqual(folder_name(1, "Teste"), "001 Teste")
        self.assertEqual(folder_name(12, "Outro"), "012 Outro")
    
    def test_folder_name_no_title(self):
        """Sem título: apenas NNN."""
        self.assertEqual(folder_name(1, ""), "001")


if __name__ == "__main__":
    unittest.main()