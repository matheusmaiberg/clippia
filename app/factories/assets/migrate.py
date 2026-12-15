"""Migração de assets legados por episódio (P4).

Migra assets de `<clipe>/assets/` e `<clipe>/_fontes/_nao-classificados/assets/`
para `assets/<ep>/broll/` com sidecar e manifesto, legado.json (caminho antigo -> id),
duplicatas por sha1 juntadas (extras em `_fontes/_nao-classificados/`).

O episódio vem de `clip.json.episode`; clipe sem episódio = fica e entra no relatório.
"""
from __future__ import annotations

import json
import shutil
import warnings
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from core.atomicio import read_json, write_json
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
    find_asset_by_sha1,
    resolve_asset,
)
from core.hashing import sha1_file
from core.paths import Campaign as CoreCampaign


# ──────────────────────────────────────────────────────────────────────────────
# Estruturas de dados
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class AssetMigrationPlan:
    """Plano de migração de um asset."""
    old_path: Path                    # Caminho antigo do arquivo
    new_path: Path                    # Caminho novo (destino final)
    sha1: str                         # SHA1 completo do arquivo
    episode: str                      # Episódio de destino
    clip_ref: str                     # Referência do clipe (ex: "001 Título")
    slug: str                         # Slug para nome do arquivo
    start_s: float = 0.0              # Timestamp inicial (para nome do arquivo)
    is_duplicate: bool = False        # True se já existe asset com mesmo SHA1
    duplicate_of: str | None = None   # SHA1 do asset original (se duplicata)
    legacy_meta_path: Path | None = None  # Caminho do .meta.json legado
    legacy_frames_path: Path | None = None  # Caminho do .frames.jpg legado


@dataclass
class MigrationReport:
    """Relatório completo da migração."""
    campaign: str
    timestamp: str
    dry_run: bool
    plans: list[AssetMigrationPlan] = field(default_factory=list)
    clips_without_episode: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    legacy_map: dict[str, str] = field(default_factory=dict)  # old_path -> asset:<sha1[:12]>
    
    def to_dict(self) -> dict:
        return {
            "campaign": self.campaign,
            "timestamp": self.timestamp,
            "dry_run": self.dry_run,
            "total_assets": len(self.plans),
            "clips_without_episode": self.clips_without_episode,
            "errors": self.errors,
            "plans": [
                {
                    "old_path": str(p.old_path),
                    "new_path": str(p.new_path),
                    "sha1": p.sha1,
                    "sha1_short": p.sha1[:12],
                    "episode": p.episode,
                    "clip_ref": p.clip_ref,
                    "slug": p.slug,
                    "start_s": p.start_s,
                    "is_duplicate": p.is_duplicate,
                    "duplicate_of": p.duplicate_of,
                    "legacy_meta_path": str(p.legacy_meta_path) if p.legacy_meta_path else None,
                    "legacy_frames_path": str(p.legacy_frames_path) if p.legacy_frames_path else None,
                }
                for p in self.plans
            ],
            "legacy_map": self.legacy_map,
        }


# ──────────────────────────────────────────────────────────────────────────────
# Utilitários
# ──────────────────────────────────────────────────────────────────────────────

def _slugify(text: str) -> str:
    """Gera slug seguro para nome de arquivo."""
    import re
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s-]+", "-", text)
    return text[:60] or "asset"


def _find_legacy_asset_dirs(campaign_root: Path, clip_folder: Path) -> list[Path]:
    """Encontra pastas de assets legados para um clipe.
    
    Inclui:
    1) campanha/cortes/assets/ (legado campanha - assets compartilhados)
    2) <clip>/_fontes/_nao-classificados/assets/ (legado clipe)
    """
    from core.settings import load as settings
    s = settings()
    assets_dirs = []
    
    # 1) campanha/cortes/assets/ (legado campanha)
    campaign_assets = campaign_root / s.paths.pastas["cortes"] / "assets"
    if campaign_assets.exists() and campaign_assets.is_dir():
        assets_dirs.append(campaign_assets)
    
    # 2) <clip>/_fontes/_nao-classificados/assets/ (legado clipe)
    nao_class = clip_folder / "_fontes" / "_nao-classificados" / "assets"
    if nao_class.exists() and nao_class.is_dir():
        assets_dirs.append(nao_class)
    
    return assets_dirs


def _collect_asset_files(assets_dir: Path) -> list[Path]:
    """Coleta arquivos de asset (ignora .meta.json e .frames.jpg)."""
    files = []
    for f in assets_dir.rglob("*"):
        if f.is_file() and not f.name.endswith(".meta.json") and not f.name.endswith(".frames.jpg"):
            # Ignorar arquivos ocultos e pastas que começam com _
            rel_parts = f.relative_to(assets_dir).parts
            if not any(part.startswith(".") or part.startswith("_") for part in rel_parts[:-1]):
                files.append(f)
    return sorted(files)


def _find_sidecar_files(asset_file: Path) -> tuple[Path | None, Path | None]:
    """Encontra `<arquivo>.meta.json` e `<arquivo>.frames.jpg` ao lado do asset ou em `<pasta>/_manifest/` (legado real)."""
    def achar(sufixo: str) -> Path | None:
        for d in (asset_file.parent, asset_file.parent / "_manifest"):
            cand = d / (asset_file.name + sufixo)
            if cand.exists():
                return cand
        return None
    return achar(".meta.json"), achar(".frames.jpg")


def _extract_clip_episode(clip_folder: Path) -> str | None:
    """Extrai o episódio do spec (clip.yaml/clip.json) do clipe."""
    fontes_dir = clip_folder / "_fontes"
    if not fontes_dir.exists():
        return None
    from core.cliplayout import read_spec as _rs_mig, spec_files as _sf_mig
    for clip_json in _sf_mig(fontes_dir):
        try:
            data = _rs_mig(clip_json)
            episode = data.get("episode")
            if episode:
                return str(episode)
        except Exception:
            continue
    return None


def _extract_clip_ref(clip_folder: Path, campaign_root: Path) -> str:
    """Extrai a referência do clipe (número + título)."""
    try:
        cr = parse_clip_ref(campaign_root, clip_folder.name)
        return f"{cr.number:03d} {cr.title}" if cr.title else f"{cr.number:03d}"
    except Exception:
        return clip_folder.name


def _extract_asset_metadata(asset_file: Path, clip_ref: str) -> dict:
    """Extrai metadados do asset (slug, start_s) do .meta.json se existir."""
    meta_path = _find_sidecar_files(asset_file)[0]
    if meta_path:
        try:
            meta = read_json(meta_path)
            # O meta.json pode ter informações de timestamp
            slug = meta.get("slug") or _slugify(asset_file.stem)
            start_s = float(meta.get("start_s", 0.0))
            return {"slug": slug, "start_s": start_s}
        except Exception:
            pass
    # Fallback: usar nome do arquivo
    slug = _slugify(asset_file.stem)
    return {"slug": slug, "start_s": 0.0}


# ──────────────────────────────────────────────────────────────────────────────
# Dry-run: construir plano
# ──────────────────────────────────────────────────────────────────────────────

def build_migration_plan(campaign: CoreCampaign, episode_filter: str | None = None) -> MigrationReport:
    """Constrói o plano de migração (dry-run)."""
    report = MigrationReport(
        campaign=campaign.name,
        timestamp=datetime.now().isoformat(timespec="seconds"),
        dry_run=True,
    )
    
    # Coletar todos os clipes
    clips = scan_clips(campaign.root)
    
    # Mapear SHA1 -> primeiro plano (para detectar duplicatas)
    sha1_to_plan: dict[str, AssetMigrationPlan] = {}
    
    for clip in clips:
        clip_episode = _extract_clip_episode(clip.folder)
        
        # Filtrar por episódio se especificado
        if episode_filter and clip_episode and clip_episode != episode_filter:
            continue
        
        if not clip_episode:
            report.clips_without_episode.append(_extract_clip_ref(clip.folder, campaign.root))
            continue
        
        clip_ref = _extract_clip_ref(clip.folder, campaign.root)
        
        # Encontrar pastas de assets legados
        for assets_dir in _find_legacy_asset_dirs(campaign.root, clip.folder):
            for asset_file in _collect_asset_files(assets_dir):
                try:
                    sha1 = sha1_file(asset_file)
                except Exception as e:
                    report.errors.append(f"Erro calculando SHA1 de {asset_file}: {e}")
                    continue
                
                meta = _extract_asset_metadata(asset_file, clip_ref)
                legacy_meta, legacy_frames = _find_sidecar_files(asset_file)
                
                # Determinar destino
                ep_assets_dir = episode_assets_dir(campaign.root, clip_episode)
                new_filename = asset_file_name(
                    slug=meta["slug"],
                    video_id=sha1[:12],
                    start_s=meta["start_s"],
                    ext=asset_file.suffix
                )
                new_path = ep_assets_dir / new_filename
                
                # Verificar duplicata
                is_duplicate = sha1 in sha1_to_plan
                duplicate_of = sha1 if is_duplicate else None
                
                plan = AssetMigrationPlan(
                    old_path=asset_file,
                    new_path=new_path,
                    sha1=sha1,
                    episode=clip_episode,
                    clip_ref=clip_ref,
                    slug=meta["slug"],
                    start_s=meta["start_s"],
                    is_duplicate=is_duplicate,
                    duplicate_of=duplicate_of,
                    legacy_meta_path=legacy_meta,
                    legacy_frames_path=legacy_frames,
                )
                
                report.plans.append(plan)
                
                if not is_duplicate:
                    sha1_to_plan[sha1] = plan
                else:
                    # Atualizar legacy_map para apontar para o original
                    pass
    
    # Construir legacy_map (caminho antigo -> asset:<sha1[:12]>)
    # Usar tupla (caminho, clip_ref) como chave para evitar colisão
    for plan in report.plans:
        old_rel = plan.old_path.relative_to(campaign.root).as_posix()
        key = f"{old_rel}#{plan.clip_ref}"
        # Se for duplicata, apontar para o SHA1 do original
        target_sha1 = plan.duplicate_of if plan.is_duplicate else plan.sha1
        report.legacy_map[key] = f"asset:{target_sha1[:12]}"
    
    return report


# ──────────────────────────────────────────────────────────────────────────────
# Diário de operações (journal)
# ──────────────────────────────────────────────────────────────────────────────

JOURNAL_FILE = "migration_journal.jsonl"

def _journal_path(campaign: CoreCampaign) -> Path:
    return campaign.interno / JOURNAL_FILE


def _append_journal(campaign: CoreCampaign, entry: dict) -> None:
    """Adiciona entrada ao diário (JSONL atômico)."""
    from core.atomicio import append_jsonl
    entry["timestamp"] = datetime.now().isoformat(timespec="seconds")
    append_jsonl(_journal_path(campaign), entry)


def _read_journal(campaign: CoreCampaign) -> list[dict]:
    """Lê o diário completo."""
    from core.atomicio import read_jsonl
    path = _journal_path(campaign)
    if not path.exists():
        return []
    return list(read_jsonl(path))


# ──────────────────────────────────────────────────────────────────────────────
# Aplicar migração
# ──────────────────────────────────────────────────────────────────────────────

def _atomic_move_with_retry(src: Path, dst: Path, max_retries: int = 3) -> bool:
    """Move atômico com retentativas para WinError 5/32 (arquivo em uso)."""
    import time
    import errno
    
    dst.parent.mkdir(parents=True, exist_ok=True)
    
    for attempt in range(max_retries):
        try:
            # Usar copy + remove para cross-device safety
            shutil.copy2(src, dst)
            src.unlink()
            return True
        except (OSError, PermissionError) as e:
            if attempt == max_retries - 1:
                raise
            if e.errno in (errno.EACCES, errno.EPERM, 5, 32):  # WinError 5/32
                time.sleep(0.5 * (attempt + 1))
                continue
            raise
    return False


def _validate_full_sha1(sha1: str) -> str:
    """Valida que a string é um SHA1 completo (40 chars hex).
    
    Returns:
        O SHA1 validado (lowercase).
    
    Raises:
        SystemExit: Se não for SHA1 válido de 40 chars.
    """
    if not sha1:
        raise SystemExit("--confirm requer SHA1 completo (40 caracteres hex)")
    if len(sha1) != 40:
        raise SystemExit(f"--confirm exige SHA1 completo (40 chars); recebido {len(sha1)} chars: {sha1!r}")
    try:
        int(sha1, 16)
    except ValueError:
        raise SystemExit(f"--confirm exige SHA1 hex válido; recebido: {sha1!r}")
    return sha1.lower()


def apply_migration(
    campaign: CoreCampaign,
    report: MigrationReport,
    confirm_sha1: str | None = None,
) -> MigrationReport:
    """Aplica o plano de migração.
    
    Args:
        campaign: Campanha alvo
        report: Relatório do dry-run
        confirm_sha1: SHA1 completo (40 chars hex) para confirmar. Se None, aplica todos.
    
    Returns:
        Relatório atualizado com dry_run=False
    """
    if report.dry_run:
        report.dry_run = False
        report.timestamp = datetime.now().isoformat(timespec="seconds")
    
    # Validar e filtrar planos a aplicar
    if confirm_sha1:
        confirm_sha1 = _validate_full_sha1(confirm_sha1)
        plans_to_apply = [p for p in report.plans if p.sha1 == confirm_sha1]
        if not plans_to_apply:
            raise SystemExit(f"Nenhum asset encontrado com SHA1 {confirm_sha1!r}")
    else:
        plans_to_apply = report.plans
    
    # Agrupar por SHA1 para lidar com duplicatas
    sha1_groups: dict[str, list[AssetMigrationPlan]] = {}
    for plan in plans_to_apply:
        if plan.sha1 not in sha1_groups:
            sha1_groups[plan.sha1] = []
        sha1_groups[plan.sha1].append(plan)
    
    nao_classificados_root = campaign.root / "_fontes" / "_nao-classificados"
    nao_classificados_root.mkdir(parents=True, exist_ok=True)
    
    for sha1, plans in sha1_groups.items():
        # O primeiro plano é o "original", os outros são duplicatas
        original = plans[0]
        duplicates = plans[1:]
        
        # 1) Mover o original para o destino final (se ainda não foi movido)
        _append_journal(campaign, {
            "action": "move",
            "sha1": sha1,
            "src": str(original.old_path),
            "dst": str(original.new_path),
            "status": "started",
        })
        
        try:
            # Só mover se o arquivo ainda existe no local original
            if original.old_path.exists():
                _atomic_move_with_retry(original.old_path, original.new_path)
            
            # Copiar sidecars para _manifest/
            manifest_dir = episode_manifest_dir(campaign.root, original.episode)
            manifest_dir.mkdir(parents=True, exist_ok=True)
            
            if original.legacy_meta_path and original.legacy_meta_path.exists():
                new_meta = manifest_dir / (original.new_path.name + ".meta.json")
                shutil.copy2(original.legacy_meta_path, new_meta)
            
            if original.legacy_frames_path and original.legacy_frames_path.exists():
                new_frames = manifest_dir / (original.new_path.name + ".frames.jpg")
                shutil.copy2(original.legacy_frames_path, new_frames)
            
            # Atualizar manifesto do episódio
            manifest = load_episode_manifest(campaign.root, original.episode)
            if sha1 not in manifest["items"]:
                manifest["items"][sha1] = {
                    "file": original.new_path.name,
                    "sha1": sha1,
                    "slug": original.slug,
                    "start_s": original.start_s,
                    "used_in": [],
                    "migrated_at": datetime.now().isoformat(timespec="seconds"),
                    "origem_legada": str(original.old_path.relative_to(campaign.root)),
                }
            # Registrar uso no clipe PARA TODOS os planos (original + duplicatas)
            for plan in plans:
                if plan.clip_ref not in manifest["items"][sha1]["used_in"]:
                    manifest["items"][sha1]["used_in"].append(plan.clip_ref)
            save_episode_manifest(campaign.root, original.episode, manifest)
            
            _append_journal(campaign, {
                "action": "move",
                "sha1": sha1,
                "src": str(original.old_path),
                "dst": str(original.new_path),
                "status": "completed",
            })
            
        except Exception as e:
            _append_journal(campaign, {
                "action": "move",
                "sha1": sha1,
                "src": str(original.old_path),
                "dst": str(original.new_path),
                "status": "failed",
                "error": str(e),
            })
            raise
        
        # 2) Mover duplicatas para _nao-classificados/ (se arquivo ainda existe)
        for dup in duplicates:
            dup_dst = nao_classificados_root / dup.old_path.name
            # Se já existe, adicionar sufixo
            counter = 1
            while dup_dst.exists():
                dup_dst = nao_classificados_root / f"{dup.old_path.stem}_{counter}{dup.old_path.suffix}"
                counter += 1
            
            _append_journal(campaign, {
                "action": "move_duplicate",
                "sha1": sha1,
                "src": str(dup.old_path),
                "dst": str(dup_dst),
                "original_sha1": sha1,
                "status": "started",
            })
            
            try:
                # Só mover se o arquivo ainda existe (não foi movido como original)
                if dup.old_path.exists():
                    _atomic_move_with_retry(dup.old_path, dup_dst)
                
                # Copiar sidecars das duplicatas também
                if dup.legacy_meta_path and dup.legacy_meta_path.exists():
                    new_meta = dup_dst.with_name(dup_dst.name + ".meta.json")
                    shutil.copy2(dup.legacy_meta_path, new_meta)
                
                if dup.legacy_frames_path and dup.legacy_frames_path.exists():
                    new_frames = dup_dst.with_name(dup_dst.name + ".frames.jpg")
                    shutil.copy2(dup.legacy_frames_path, new_frames)
                
                _append_journal(campaign, {
                    "action": "move_duplicate",
                    "sha1": sha1,
                    "src": str(dup.old_path),
                    "dst": str(dup_dst),
                    "original_sha1": sha1,
                    "status": "completed",
                })
                
            except Exception as e:
                _append_journal(campaign, {
                    "action": "move_duplicate",
                    "sha1": sha1,
                    "src": str(dup.old_path),
                    "dst": str(dup_dst),
                    "original_sha1": sha1,
                    "status": "failed",
                    "error": str(e),
                })
                raise
    
    # 3) Salvar legado.json no episódio
    for episode in set(p.episode for p in report.plans):
        legado_path = episode_manifest_dir(campaign.root, episode) / "legado.json"
        legado_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Filtrar legacy_map apenas para este episódio
        # Chave formato: "cortes/assets/file.mp4#clip_ref"
        ep_legacy_map = {}
        for k, v in report.legacy_map.items():
            # Verificar se a chave pertence a um plano deste episódio
            for plan in report.plans:
                if plan.episode == episode:
                    plan_key = f"{plan.old_path.relative_to(campaign.root).as_posix()}#{plan.clip_ref}"
                    if k == plan_key:
                        ep_legacy_map[k] = v
                        break
        
        # Carregar existente se houver
        existing = {}
        if legado_path.exists():
            try:
                existing = read_json(legado_path)
            except Exception:
                pass
        
        # Mesclar (novas entradas prevalecem)
        merged = {**existing, **ep_legacy_map}
        write_json(legado_path, merged, indent=1)
    
    return report


# ──────────────────────────────────────────────────────────────────────────────
# Rollback
# ──────────────────────────────────────────────────────────────────────────────

def rollback_migration(campaign: CoreCampaign, confirm: bool = False) -> dict:
    """Desfaz a última migração usando o diário.
    
    Args:
        campaign: Campanha alvo
        confirm: Deve ser True para confirmar (segurança)
    
    Returns:
        Resumo do rollback
    """
    if not confirm:
        raise SystemExit("Rollback requer confirmação explícita: passe --confirm")
    
    journal = _read_journal(campaign)
    if not journal:
        return {"status": "nothing_to_rollback", "entries": 0}
    
    # Coletar SHA1s que serão revertidos para limpar legado.json
    reverted_sha1s = set()
    for entry in reversed(journal):
        if entry.get("status") == "completed" and entry.get("action") in ("move", "move_duplicate"):
            reverted_sha1s.add(entry.get("sha1"))
    
    # Processar em ordem reversa
    rolled_back = 0
    errors = []
    
    for entry in reversed(journal):
        if entry.get("status") != "completed":
            continue
        
        action = entry.get("action")
        src = Path(entry["src"])
        dst = Path(entry["dst"])
        
        try:
            if action == "move":
                # Mover de volta para o original
                if dst.exists():
                    src.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(dst), str(src))
                    # Mover sidecars de volta
                    meta_dst = dst.with_name(dst.name + ".meta.json")
                    frames_dst = dst.with_name(dst.name + ".frames.jpg")
                    if meta_dst.exists():
                        shutil.move(str(meta_dst), str(src.with_name(src.name + ".meta.json")))
                    if frames_dst.exists():
                        shutil.move(str(frames_dst), str(src.with_name(src.name + ".frames.jpg")))
                    rolled_back += 1
            
            elif action == "move_duplicate":
                # Mover duplicata de volta
                if dst.exists():
                    src.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(dst), str(src))
                    # Sidecars
                    meta_dst = dst.with_name(dst.name + ".meta.json")
                    frames_dst = dst.with_name(dst.name + ".frames.jpg")
                    if meta_dst.exists():
                        shutil.move(str(meta_dst), str(src.with_name(src.name + ".meta.json")))
                    if frames_dst.exists():
                        shutil.move(str(frames_dst), str(src.with_name(src.name + ".frames.jpg")))
                    rolled_back += 1
        
        except Exception as e:
            errors.append(f"Erro no rollback de {dst}: {e}")
    
    # Limpar legado.json dos SHA1s revertidos
    if reverted_sha1s:
        from core.cliplayout import episode_manifest_dir
        for episode_dir in (campaign.root / "assets").iterdir():
            if not episode_dir.is_dir():
                continue
            legado_path = episode_manifest_dir(campaign.root, episode_dir.name) / "legado.json"
            if legado_path.exists():
                try:
                    legado = read_json(legado_path)
                    # Remover entradas que apontam para SHA1s revertidos
                    # Formato: "cortes/assets/file.mp4#clip_ref": "asset:<sha1[:12]>"
                    keys_to_remove = []
                    for key, value in legado.items():
                        for sha1 in reverted_sha1s:
                            if value == f"asset:{sha1[:12]}":
                                keys_to_remove.append(key)
                                break
                    for key in keys_to_remove:
                        del legado[key]
                    write_json(legado_path, legado, indent=1)
                except Exception as e:
                    errors.append(f"Erro limpando legado.json de {episode_dir.name}: {e}")
    
    # Limpar diário após rollback bem-sucedido
    journal_path = _journal_path(campaign)
    if journal_path.exists():
        journal_path.unlink()
    
    return {"status": "completed", "rolled_back": rolled_back, "errors": errors}


# ──────────────────────────────────────────────────────────────────────────────
# Validação pós-migração (GP4.2)
# ──────────────────────────────────────────────────────────────────────────────

def validate_migration(campaign: CoreCampaign) -> dict:
    """Valida que todos os clip.json resolvem seus B-rolls via asset:<sha1> (GP4.2).
    
    NÃO reescreve clip.json — apenas valida se a referência resolve.
    """
    clips = scan_clips(campaign.root)
    missing = []
    resolved = 0
    
    for clip in clips:
        fontes_dir = clip.folder / "_fontes"
        if not fontes_dir.exists():
            continue
        
        from core.cliplayout import read_spec as _rs_mig2, spec_files as _sf_mig2
        for clip_json_path in _sf_mig2(fontes_dir):
            try:
                data = _rs_mig2(clip_json_path)
                clip_ref = _extract_clip_ref(clip.folder, campaign.root)
                episode = data.get("episode")
                
                for broll in data.get("broll", []):
                    broll_file_str = broll.get("file", "")
                    if not broll_file_str:
                        continue
                    
                    # Se é referência asset:<sha1>, tentar resolver via cliplayout
                    if broll_file_str.startswith("asset:"):
                        sha1 = broll_file_str[6:].strip()
                        # Usar find_asset_by_sha1 que busca: episódio -> outros episódios -> biblioteca global
                        found = find_asset_by_sha1(campaign.root, sha1, episode or "")
                        if found and found.exists():
                            resolved += 1
                        else:
                            missing.append({
                                "clip": clip_json_path.name,
                                "clip_ref": clip_ref,
                                "missing_file": broll_file_str,
                                "episode": episode,
                            })
                    else:
                        # Caminho absoluto/relativo: tentar resolver via resolve_asset
                        # (que já busca episódio -> outros -> global)
                        try:
                            found = resolve_asset(campaign.root, broll_file_str, episode or "")
                            if found and found.exists():
                                resolved += 1
                            else:
                                missing.append({
                                    "clip": clip_json_path.name,
                                    "clip_ref": clip_ref,
                                    "missing_file": broll_file_str,
                                    "episode": episode,
                                })
                        except SystemExit:
                            missing.append({
                                "clip": clip_json_path.name,
                                "clip_ref": clip_ref,
                                "missing_file": broll_file_str,
                                "episode": episode,
                            })
                        except Exception as e:
                            # Não engolir exceções silenciosamente - registrar como erro de validação
                            missing.append({
                                "clip": clip_json_path.name,
                                "clip_ref": clip_ref,
                                "missing_file": f"ERRO ao validar: {e}",
                                "episode": episode,
                            })
            except Exception as e:
                # Erro ao ler/processar clip.json - registrar como erro de validação
                missing.append({
                    "clip": clip_json_path.name,
                    "clip_ref": clip_ref if 'clip_ref' in locals() else "unknown",
                    "missing_file": f"ERRO ao processar clip.json: {e}",
                    "episode": episode if 'episode' in locals() else None,
                })
    
    return {
        "resolved": resolved,
        "missing": missing,
        "missing_count": len(missing),
        "pass": len(missing) == 0,
    }


# ──────────────────────────────────────────────────────────────────────────────
# Verificação de asset em outra campanha (GP4.4)
# ──────────────────────────────────────────────────────────────────────────────

def check_asset_in_other_campaigns(campaign: CoreCampaign, sha1: str, extra_roots: list[Path] | None = None) -> list[str]:
    """Verifica se um asset (por SHA1) existe em outra campanha.
    Retorna lista de nomes de campanhas onde foi encontrado.
    
    Args:
        campaign: Campanha base (não será verificada)
        sha1: SHA1 completo do asset
        extra_roots: Raízes adicionais para buscar (para testes). Padrão: roots() do settings.
    """
    from core.paths import roots
    from core.settings import load as settings
    
    s = settings()
    other_campaigns = []
    sha1_short = sha1[:12]  # Nomes de arquivo usam apenas os primeiros 12 chars
    
    search_roots = list(roots())
    if extra_roots:
        search_roots.extend(extra_roots)
    
    for root in search_roots:
        if root == campaign.root:
            continue
        if not root.exists():
            continue
        for camp_dir in root.iterdir():
            if not camp_dir.is_dir():
                continue
            # Pular pastas que não são campanhas (ex: Assets no nível raiz)
            if camp_dir.name.lower() in ("assets", ".clippia", "bruto", "cortes", "transcricao", "documentos"):
                continue
            # Verificar se tem estrutura de campanha (pastas obrigatórias)
            try:
                # Usar o caminho diretamente em vez de CoreCampaign.find (que busca em roots globais)
                other_camp = CoreCampaign(camp_dir)
                # Procurar asset
                assets_root = other_camp.root / s.paths.pastas["assets"]
                if assets_root.exists():
                    for f in assets_root.rglob("*"):
                        if f.is_file() and (sha1_short in f.name or f.stem.startswith(sha1_short)):
                            other_campaigns.append(other_camp.name)
                            break
            except Exception:
                continue
    
    return list(set(other_campaigns))

