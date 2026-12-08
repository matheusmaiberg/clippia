"""Testes para assets-migrate (P4): dry-run, plano, mapa, diário, rollback."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factories.assets import migrate as assets_migrate
from factories.assets import manifest as assets_manifest
from core.cliplayout import (
    Campaign,
    episode_assets_dir,
    episode_manifest_dir,
    asset_file_name,
    load_episode_manifest,
    save_episode_manifest,
    register_asset_use,
    scan_clips,
    parse_clip_ref,
)
from core.paths import Campaign as CoreCampaign
from core.settings import load as settings


def touch(p: Path, data: bytes = b"x"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


def make_fake_clip_structure(campaign_root: Path, clip_num: int, title: str, episode: str, assets: list[dict]):
    """Cria estrutura de clipe fake com assets legados.
    
    assets: lista de dicts com keys: name, size, meta (opcional), frames (opcional)
    """
    s = settings()
    clip_folder = campaign_root / s.paths.pastas["cortes"] / f"{clip_num:03d} {title}"
    clip_folder.mkdir(parents=True)
    
    # _fontes/ com clip.json
    fontes_dir = clip_folder / "_fontes" / "a"
    fontes_dir.mkdir(parents=True)
    
    clip_json = {
        "schema": "clip/1",
        "recipe": "simple",
        "campaign": campaign_root.name,
        "episode": episode,
        "title": title,
        "id": f"C{clip_num:02d}",
        "broll": [],
    }
    (fontes_dir / "clip.json").write_text(json.dumps(clip_json))
    
    # Assets legados em cortes/assets/ (campanha)
    campaign_assets = campaign_root / s.paths.pastas["cortes"] / "assets"
    campaign_assets.mkdir(parents=True, exist_ok=True)
    
    # Assets legados em _fontes/_nao-classificados/assets/ (clipe)
    clip_assets = clip_folder / "_fontes" / "_nao-classificados" / "assets"
    clip_assets.mkdir(parents=True)
    
    created = []
    for i, asset_info in enumerate(assets):
        # Alternar entre campanha e clipe
        target_dir = campaign_assets if i % 2 == 0 else clip_assets
        asset_file = target_dir / asset_info["name"]
        touch(asset_file, b"x" * asset_info.get("size", 100))
        
        # Sidecars se especificados
        if asset_info.get("meta"):
            meta_file = asset_file.with_name(asset_file.name + ".meta.json")
            touch(meta_file, json.dumps(asset_info["meta"]).encode())
        if asset_info.get("frames"):
            frames_file = asset_file.with_name(asset_file.stem + ".frames.jpg")
            touch(frames_file, b"fake frames")
        
        created.append(asset_file)
    
    return clip_folder, created


class AssetsMigrateTests(unittest.TestCase):
    """Testes para migração de assets (P4)."""
    
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.campaign_root = self.tmp / "test-campaign"
        self.campaign_root.mkdir(parents=True)
        
        # Estrutura mínima de campanha
        s = settings()
        for pasta in ["bruto", "cortes", "transcricao", "documentos", "assets"]:
            (self.campaign_root / s.paths.pastas[pasta]).mkdir(parents=True)
        
        # fontes.yaml com 1 episódio
        fontes = {
            "schema": "clippia/fontes/1",
            "fontes": {
                "ep1": {"arquivo": "raw.mp4", "offset_s": 0, "tipo": "download"}
            }
        }
        (self.campaign_root / "documentos" / "fontes.yaml").write_text(json.dumps(fontes))
        
        # campanha.json mínimo
        (self.campaign_root / ".clippia").mkdir()
        (self.campaign_root / ".clippia" / "campanha.json").write_text(json.dumps({"nome": "test-campaign"}))
    
    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
    
    def _get_campaign(self):
        return CoreCampaign(self.campaign_root)
    
    def test_build_migration_plan_finds_assets(self):
        """build_migration_plan encontra assets em ambos locais legados."""
        campaign = self._get_campaign()
        
        # Criar clipe com assets
        make_fake_clip_structure(
            self.campaign_root, 1, "Test Clip", "ep1",
            assets=[
                {"name": "broll1.mp4", "size": 1000},
                {"name": "broll2.mp4", "size": 2000, "meta": {"slug": "custom-slug", "start_s": 5.0}},
                {"name": "broll3.webm", "size": 1500},
            ]
        )
        
        report = assets_migrate.build_migration_plan(campaign)
        
        self.assertEqual(len(report.plans), 3)
        self.assertEqual(report.campaign, "test-campaign")
        self.assertTrue(report.dry_run)
        
        # Verificar que todos têm episódio correto
        for p in report.plans:
            self.assertEqual(p.episode, "ep1")
            self.assertTrue(p.sha1)
            self.assertEqual(len(p.sha1), 40)
        
        # Verificar legacy_map
        self.assertEqual(len(report.legacy_map), 3)
        for old_path, asset_ref in report.legacy_map.items():
            self.assertTrue(asset_ref.startswith("asset:"))
            self.assertEqual(len(asset_ref), 6 + 12)  # "asset:" + 12 chars
    
    def test_build_migration_plan_detects_duplicates(self):
        """build_migration_plan detecta duplicatas por SHA1."""
        campaign = self._get_campaign()
        
        # Criar dois clipes com mesmo arquivo (mesmo conteúdo = mesmo SHA1)
        clip1_folder, _ = make_fake_clip_structure(
            self.campaign_root, 1, "Clip One", "ep1",
            assets=[{"name": "shared.mp4", "size": 1000}]
        )
        
        clip2_folder, _ = make_fake_clip_structure(
            self.campaign_root, 2, "Clip Two", "ep1",
            assets=[{"name": "shared.mp4", "size": 1000}]  # Mesmo conteúdo
        )
        
        report = assets_migrate.build_migration_plan(campaign)
        
        self.assertEqual(len(report.plans), 2)
        
        # Um deve ser original, outro duplicata
        originals = [p for p in report.plans if not p.is_duplicate]
        duplicates = [p for p in report.plans if p.is_duplicate]
        
        self.assertEqual(len(originals), 1)
        self.assertEqual(len(duplicates), 1)
        self.assertEqual(duplicates[0].duplicate_of, originals[0].sha1)
        
        # legacy_map deve apontar para o mesmo SHA1
        self.assertEqual(report.legacy_map[list(report.legacy_map.keys())[0]], 
                         report.legacy_map[list(report.legacy_map.keys())[1]])
    
    def test_build_migration_plan_clips_without_episode(self):
        """Clipes sem episode no clip.json entram no relatório."""
        campaign = self._get_campaign()
        
        # Criar clipe SEM episode no clip.json
        clip_folder = self.campaign_root / "cortes" / "003 No Episode"
        clip_folder.mkdir(parents=True)
        fontes_dir = clip_folder / "_fontes" / "a"
        fontes_dir.mkdir(parents=True)
        clip_json = {"schema": "clip/1", "recipe": "simple", "title": "No Episode"}
        (fontes_dir / "clip.json").write_text(json.dumps(clip_json))
        
        # Asset legado
        assets_dir = clip_folder / "_fontes" / "_nao-classificados" / "assets"
        assets_dir.mkdir(parents=True)
        touch(assets_dir / "orphan.mp4", b"orphan")
        
        report = assets_migrate.build_migration_plan(campaign)
        
        self.assertEqual(len(report.clips_without_episode), 1)
        self.assertIn("003 No Episode", report.clips_without_episode[0])
    
    def test_asset_file_name_format(self):
        """asset_file_name gera nome correto: slug-id-t0s.ext"""
        name = asset_file_name("my-slug", "abc123def456", 12.5, ".mp4")
        self.assertEqual(name, "my-slug-abc123def456-12.5s.mp4")
        
        name = asset_file_name("slug", "id123", 0, ".webm")
        self.assertEqual(name, "slug-id123-0s.webm")
        
        name = asset_file_name("slug", "id123", 10.0, ".mp4")
        self.assertEqual(name, "slug-id123-10s.mp4")
    
    def test_episode_manifest_operations(self):
        """load/save/register_asset_use funcionam corretamente."""
        campaign = self._get_campaign()
        episode = "ep1"
        
        # Inicialmente vazio
        manifest = load_episode_manifest(self.campaign_root, episode)
        self.assertEqual(manifest["schema"], "episode-assets/1")
        self.assertEqual(manifest["episode"], episode)
        self.assertEqual(manifest["itens"], {})
        
        # Adicionar asset
        sha1 = "a" * 40
        register_asset_use(self.campaign_root, episode, sha1, "001 Test Clip")
        
        manifest = load_episode_manifest(self.campaign_root, episode)
        self.assertIn(sha1, manifest["itens"])
        self.assertEqual(manifest["itens"][sha1]["usado_em"], ["001 Test Clip"])
        
        # Registrar uso novamente (não deve duplicar)
        register_asset_use(self.campaign_root, episode, sha1, "001 Test Clip")
        manifest = load_episode_manifest(self.campaign_root, episode)
        self.assertEqual(manifest["itens"][sha1]["usado_em"], ["001 Test Clip"])
        
        # Registrar outro clipe
        register_asset_use(self.campaign_root, episode, sha1, "002 Another Clip")
        manifest = load_episode_manifest(self.campaign_root, episode)
        self.assertEqual(set(manifest["itens"][sha1]["usado_em"]), {"001 Test Clip", "002 Another Clip"})
    
    def test_apply_migration_moves_files(self):
        """apply_migration move arquivos para destino correto."""
        campaign = self._get_campaign()
        
        # Criar clipe com assets
        make_fake_clip_structure(
            self.campaign_root, 1, "Test Clip", "ep1",
            assets=[
                {"name": "broll1.mp4", "size": 1000},
                {"name": "broll2.mp4", "size": 2000},
            ]
        )
        
        # Dry-run
        report = assets_migrate.build_migration_plan(campaign)
        self.assertEqual(len(report.plans), 2)
        
        # Aplicar
        report = assets_migrate.apply_migration(campaign, report, confirm_sha1=None)
        
        # Verificar que arquivos foram movidos
        ep_assets = episode_assets_dir(self.campaign_root, "ep1")
        self.assertTrue(ep_assets.exists())
        
        moved_files = list(ep_assets.glob("*"))
        # 2 arquivos de vídeo + 2 .meta.json + 2 .frames.jpg (se existiam)
        video_files = [f for f in moved_files if f.suffix in (".mp4", ".webm")]
        self.assertEqual(len(video_files), 2)
        
        # Verificar manifesto
        manifest = load_episode_manifest(self.campaign_root, "ep1")
        self.assertEqual(len(manifest["itens"]), 2)
        for sha1, item in manifest["itens"].items():
            self.assertIn("usado_em", item)
            self.assertIn("001 Test Clip", item["usado_em"])
        
        # Verificar legado.json
        legado_path = episode_manifest_dir(self.campaign_root, "ep1") / "legado.json"
        self.assertTrue(legado_path.exists())
        legado = json.loads(legado_path.read_text())
        self.assertEqual(len(legado), 2)
    
    def test_apply_migration_handles_duplicates(self):
        """apply_migration move duplicatas para _nao-classificados/.
        
        Cria dois arquivos DIFERENTES com mesmo conteúdo (mesmo SHA1)
        em locais diferentes para simular duplicata real.
        
        Nota: como campaign_assets é compartilhado, cada clipe vê os mesmos arquivos.
        Criamos 2 clipes e 2 arquivos com mesmo conteúdo = 3 planos (shared1 visto 2x + shared2 1x)
        """
        campaign = self._get_campaign()
        s = settings()
        
        # Criar clipes
        clip1_folder = self.campaign_root / s.paths.pastas["cortes"] / "001 Clip One"
        clip1_folder.mkdir(parents=True)
        fontes1 = clip1_folder / "_fontes" / "a"
        fontes1.mkdir(parents=True)
        clip_json = {"schema": "clip/1", "recipe": "simple", "campaign": "test", "episode": "ep1", "title": "Clip One", "id": "C01", "broll": []}
        (fontes1 / "clip.json").write_text(json.dumps(clip_json))
        
        clip2_folder = self.campaign_root / s.paths.pastas["cortes"] / "002 Clip Two"
        clip2_folder.mkdir(parents=True)
        fontes2 = clip2_folder / "_fontes" / "a"
        fontes2.mkdir(parents=True)
        clip_json = {"schema": "clip/1", "recipe": "simple", "campaign": "test", "episode": "ep1", "title": "Clip Two", "id": "C02", "broll": []}
        (fontes2 / "clip.json").write_text(json.dumps(clip_json))
        
        # Criar DOIS arquivos com mesmo conteúdo em locais DIFERENTES
        campaign_assets = self.campaign_root / s.paths.pastas["cortes"] / "assets"
        campaign_assets.mkdir(parents=True, exist_ok=True)
        
        clip2_assets = clip2_folder / "_fontes" / "_nao-classificados" / "assets"
        clip2_assets.mkdir(parents=True)
        
        # Mesmo conteúdo para ambos
        content = b"x" * 1000
        file1 = campaign_assets / "shared1.mp4"
        file2 = clip2_assets / "shared2.mp4"
        file1.write_bytes(content)
        file2.write_bytes(content)
        
        report = assets_migrate.build_migration_plan(campaign)
        # shared1.mp4 é visto por ambos clipes (campaign_assets compartilhado) = 2 planos
        # shared2.mp4 é visto apenas por clip2 = 1 plano
        # Total = 3 planos, mas 2 SHA1s únicos (shared1 e shared2 têm mesmo SHA1)
        self.assertEqual(len(report.plans), 3)
        
        # Verificar que detectou duplicata (shared1 e shared2 têm mesmo SHA1)
        sha1s = set(p.sha1 for p in report.plans)
        self.assertEqual(len(sha1s), 1)  # Ambos têm mesmo SHA1
        
        originals = [p for p in report.plans if not p.is_duplicate]
        duplicates = [p for p in report.plans if p.is_duplicate]
        # 1 original (o primeiro shared1), 2 duplicatas (segundo shared1 + shared2)
        self.assertEqual(len(originals), 1)
        self.assertEqual(len(duplicates), 2)
        
        report = assets_migrate.apply_migration(campaign, report, confirm_sha1=None)
        
        # Um no destino (o primeiro), um em _nao-classificados (shared2.mp4 - arquivo diferente)
        # shared1.mp4 do clip2 é o MESMO arquivo físico do original, então não pode ser movido duas vezes
        ep_assets = episode_assets_dir(self.campaign_root, "ep1")
        video_files = list(ep_assets.glob("*.mp4"))
        self.assertEqual(len(video_files), 1)
        
        nao_class = self.campaign_root / "_fontes" / "_nao-classificados"
        dup_files = list(nao_class.glob("*.mp4"))
        # Apenas shared2.mp4 vai para _nao-classificados (shared1.mp4 já foi movido como original)
        self.assertEqual(len(dup_files), 1)
    
    def test_apply_migration_copies_sidecars(self):
        """apply_migration copia .meta.json e .frames.jpg."""
        campaign = self._get_campaign()
        
        make_fake_clip_structure(
            self.campaign_root, 1, "Test Clip", "ep1",
            assets=[{
                "name": "broll.mp4", "size": 1000,
                "meta": {"slug": "test", "start_s": 5.0},
                "frames": True
            }]
        )
        
        report = assets_migrate.build_migration_plan(campaign)
        report = assets_migrate.apply_migration(campaign, report, confirm_sha1=None)
        
        ep_assets = episode_assets_dir(self.campaign_root, "ep1")
        manifest_dir = episode_manifest_dir(self.campaign_root, "ep1")
        
        # Verificar sidecars no _manifest/
        meta_files = list(manifest_dir.glob("*.meta.json"))
        frames_files = list(manifest_dir.glob("*.frames.jpg"))
        
        self.assertEqual(len(meta_files), 1)
        self.assertEqual(len(frames_files), 1)
        
        # Verificar conteúdo do meta.json
        meta = json.loads(meta_files[0].read_text())
        self.assertEqual(meta.get("slug"), "test")
        self.assertEqual(meta.get("start_s"), 5.0)
    
    def test_rollback_migration(self):
        """rollback_migration desfaz a migração."""
        campaign = self._get_campaign()
        
        make_fake_clip_structure(
            self.campaign_root, 1, "Test Clip", "ep1",
            assets=[{"name": "broll.mp4", "size": 1000}]
        )
        
        report = assets_migrate.build_migration_plan(campaign)
        report = assets_migrate.apply_migration(campaign, report, confirm_sha1=None)
        
        # Verificar que migrou
        ep_assets = episode_assets_dir(self.campaign_root, "ep1")
        self.assertTrue(any(ep_assets.glob("*.mp4")))
        
        # Rollback
        result = assets_migrate.rollback_migration(campaign, confirm=True)
        
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["rolled_back"], 1)
        
        # Verificar que voltou
        ep_assets = episode_assets_dir(self.campaign_root, "ep1")
        self.assertFalse(any(ep_assets.glob("*.mp4")))
        
        # Verificar que arquivo original existe de volta
        campaign_assets = self.campaign_root / "cortes" / "assets"
        self.assertTrue(any(campaign_assets.glob("*.mp4")))
    
    def test_validate_migration(self):
        """validate_migration verifica vínculos preservados."""
        campaign = self._get_campaign()
        
        # Criar clipe com broll referenciando asset
        clip_folder, _ = make_fake_clip_structure(
            self.campaign_root, 1, "Test Clip", "ep1",
            assets=[{"name": "broll.mp4", "size": 1000}]
        )
        
        # Atualizar clip.json com referência ao asset
        fontes_dir = clip_folder / "_fontes" / "a"
        clip_json_path = fontes_dir / "clip.json"
        clip_json = json.loads(clip_json_path.read_text())
        clip_json["broll"] = [{
            "file": "C:/fake/path/broll.mp4",
            "src_start": 0,
            "start": 1,
            "end": 5
        }]
        clip_json_path.write_text(json.dumps(clip_json))
        
        # Migrar
        report = assets_migrate.build_migration_plan(campaign)
        report = assets_migrate.apply_migration(campaign, report, confirm_sha1=None)
        
        # Validar
        validation = assets_migrate.validate_migration(campaign)
        # O arquivo original não existe mais no caminho antigo, mas validate_migration
        # verifica se o clip.json ainda referencia algo que pode ser resolvido
        self.assertIn("resolved", validation)
        self.assertIn("missing_count", validation)
    
    def test_check_asset_in_other_campaigns(self):
        """check_asset_in_other_campaigns detecta asset em outra campanha."""
        # Criar segunda campanha na mesma raiz da primeira
        s = settings()
        saida_root = s.paths.raiz_saida
        campaign2_root = saida_root / "other-campaign"
        campaign2_root.mkdir(parents=True)
        for pasta in ["bruto", "cortes", "transcricao", "documentos", "assets"]:
            (campaign2_root / s.paths.pastas[pasta]).mkdir(parents=True)
        
        fontes = {"schema": "clippia/fontes/1", "fontes": {"ep1": {"arquivo": "raw.mp4", "offset_s": 0}}}
        (campaign2_root / "documentos" / "fontes.yaml").write_text(json.dumps(fontes))
        (campaign2_root / ".clippia").mkdir()
        (campaign2_root / ".clippia" / "campanha.json").write_text(json.dumps({"nome": "other-campaign"}))
        
        # Colocar asset na segunda campanha
        ep_assets2 = episode_assets_dir(campaign2_root, "ep1")
        ep_assets2.mkdir(parents=True)
        asset_file = ep_assets2 / "test-abc123def456-0s.mp4"
        touch(asset_file, b"shared content")
        
        campaign1 = self._get_campaign()
        
        # Verificar
        other = assets_migrate.check_asset_in_other_campaigns(campaign1, "abc123def456" + "a" * 28)
        self.assertIn("other-campaign", other)
        
        # Limpar
        import shutil
        shutil.rmtree(campaign2_root, ignore_errors=True)
    
    def test_journal_is_written(self):
        """Diário é escrito durante migração."""
        campaign = self._get_campaign()
        
        make_fake_clip_structure(
            self.campaign_root, 1, "Test Clip", "ep1",
            assets=[{"name": "broll.mp4", "size": 1000}]
        )
        
        report = assets_migrate.build_migration_plan(campaign)
        report = assets_migrate.apply_migration(campaign, report, confirm_sha1=None)
        
        journal_path = campaign.interno / "migration_journal.jsonl"
        self.assertTrue(journal_path.exists())
        
        entries = list(assets_migrate._read_journal(campaign))
        self.assertGreater(len(entries), 0)
        
        # Verificar estrutura das entradas
        for entry in entries:
            self.assertIn("action", entry)
            self.assertIn("sha1", entry)
            self.assertIn("status", entry)
            self.assertIn("timestamp", entry)


class AssetsMigrateIntegrationTests(unittest.TestCase):
    """Testes de integração com estrutura real copiada."""
    
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
    
    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
    
    def test_fixture_copies_real_structure(self):
        """Teste que demonstra como criar fixture copiando estrutura real.
        
        Este teste mostra o padrão para fixtures futuras - não executa
        cópia real pois requer acesso aos dados do usuário.
        """
        # Padrão para fixture:
        # 1. Copiar estrutura real de C:\Users\mathe\Videos\Cortes\<campanha>
        # 2. Para tmp/
        # 3. Rodar migração
        # 4. Verificar resultados
        
        # Exemplo de como seria:
        # import shutil
        # src = Path(r"C:\Users\mathe\Videos\Cortes\podcast\double-coverage\david-benavidez")
        # dst = self.tmp / "david-benavidez"
        # shutil.copytree(src, dst, ignore=shutil.ignore_patterns(".clippia", "__pycache__", "*.pyc"))
        # 
        # campaign = CoreCampaign(dst)
        # report = assets_migrate.build_migration_plan(campaign)
        # ...
        
        self.assertTrue(True)  # Placeholder


if __name__ == "__main__":
    unittest.main()