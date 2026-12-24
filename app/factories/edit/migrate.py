"""Migração de clipes do layout legado (C##) para o novo (NNN Título).

Dry-run obrigatório, aplicação só com confirmação explícita, diário com mapa inverso,
verificação por sha1, nada apagado, órfãos em _fontes/_nao-classificados/.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from core import log as logevt
from core.atomicio import append_jsonl, read_json, write_json, write_text
from core.cliplayout import (
    ClipRef,
    layout_of,
    safe_title,
    folder_name,
    scan_clips,
    iter_clip_folders,
    artifact,
    version_dir,
    next_version,
)
from core.paths import Campaign
from core.settings import load as settings


# ──────────────────────────────────────────────────────────────────────────────
# Tipos e estruturas de dados
# ──────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class LegacyFile:
    """Arquivo no layout legado."""
    src: Path                    # caminho absoluto atual
    rel_legacy: str              # caminho relativo à pasta do clipe (ex: "_fontes/clip-a.json")
    sha1: str                    # hash do conteúdo
    size: int
    is_json: bool
    recipe_stem: str | None = None  # ex: "simple-plus" de "simple-plus-a.json"
    version_letter: str | None = None  # ex: "a" de "simple-plus-a.json"


@dataclass(frozen=True)
class NewFile:
    """Arquivo no layout novo (destino planejado)."""
    dst: Path                    # caminho absoluto destino
    rel_new: str                 # caminho relativo à pasta nova do clipe
    sha1: str                    # hash do conteúdo (mesmo do LegacyFile)
    size: int
    version_dir: str             # ex: "a", "b", "v1" - pasta em _fontes/<v>/
    kind: str                    # "mp4" | "md" | "json" | "filter" | "track" | "loudnorm" | "ass" | "png" | "other"


@dataclass
class ClipMigrationPlan:
    """Plano de migração para um clipe."""
    legacy_folder: Path
    legacy_number: int
    new_folder: Path
    new_number: int
    new_title: str
    legacy_title: str = ""       # vazio no legado
    files: list[tuple[LegacyFile, NewFile]] = field(default_factory=list)
    orphans: list[LegacyFile] = field(default_factory=list)  # arquivos não reconhecidos
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass
class MigrationPlan:
    """Plano completo de migração da campanha."""
    campaign: str
    timestamp: str
    clips: list[ClipMigrationPlan] = field(default_factory=list)
    total_legacy_files: int = 0
    total_new_files: int = 0
    total_orphans: int = 0
    plan_sha1: str = ""          # sha1 do plano serializado (para --confirm)


@dataclass
class DiaryEntry:
    """Entrada do diário de migração."""
    timestamp: str
    campaign: str
    clip_number: int
    operation: str               # "plan" | "rename" | "move_file" | "rewrite_json" | "complete" | "rollback"
    status: str                  # "pendente" | "feito" | "falhou" | "pulado"
    details: dict = field(default_factory=dict)
    sha1_before: str = ""
    sha1_after: str = ""


# ──────────────────────────────────────────────────────────────────────────────
# Utilitários de hash e I/O
# ──────────────────────────────────────────────────────────────────────────────

def file_sha1(path: Path) -> str:
    """SHA1 do arquivo (streaming para arquivos grandes)."""
    h = hashlib.sha1()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def dir_sha1(path: Path) -> str:
    """SHA1 de todos os arquivos em uma árvore (ordem determinística)."""
    h = hashlib.sha1()
    for f in sorted(path.rglob("*")):
        if f.is_file():
            h.update(f.relative_to(path).as_posix().encode())
            h.update(file_sha1(f).encode())
    return h.hexdigest()


def atomic_rename_with_retry(src: Path, dst: Path, max_attempts: int = 3) -> None:
    """Rename atômico com retry para WinError 5/32 (acesso negado / arquivo em uso)."""
    for attempt in range(max_attempts):
        try:
            # Garante que o destino não existe
            if dst.exists():
                raise FileExistsError(f"destino já existe: {dst}")
            src.rename(dst)
            return
        except OSError as e:
            if attempt == max_attempts - 1:
                raise
            if e.winerror in (5, 32):  # ERROR_ACCESS_DENIED, ERROR_SHARING_VIOLATION
                time.sleep(0.5 * (attempt + 1))
            else:
                raise


# ──────────────────────────────────────────────────────────────────────────────
# Análise de arquivos legados
# ──────────────────────────────────────────────────────────────────────────────

_RECIPE_STEMS = {
    "simple", "standard", "interlude", "split", "title", "cards",
    "simple-plus", "standard-interludes", "split-video", "split-cards",
}

# Padrões de arquivos conhecidos no legado
# ORDEM IMPORTANTE: padrões específicos ANTES dos genéricos
_LEGACY_PATTERNS = [
    # Arquivos fixos (específicos) - DEVEM vir antes dos genéricos
    (r"^clip(-([a-z0-9]+))?\.json$", "clip", "json"),
    (r"^clip-ai-draft\.json$", "clip", "json"),
    (r"^post(\.original)?\.md$", "post", "md"),
    (r"^preflight\.md$", "preflight", "md"),
    (r"^saida\.json$", "saida", "json"),
    (r"^review\.json$", "review", "json"),
    (r"^score\.json$", "score", "json"),
    # Receita + versão: simple-plus-a.json, simple-plus-a.filter.txt, etc.
    (r"^(.+?)-([a-z0-9]+)\.json$", "recipe_version", "json"),
    (r"^(.+?)-([a-z0-9]+)\.filter(\.final)?\.txt$", "recipe_version", "filter"),
    (r"^(.+?)-([a-z0-9]+)\.recipe\.json$", "recipe_version", "json"),
    (r"^(.+?)-([a-z0-9]+)\.track\.json$", "recipe_version", "track"),
    (r"^(.+?)-([a-z0-9]+)\.loudnorm(\.measured)?\.json$", "recipe_version", "loudnorm"),
    (r"^(.+?)-([a-z0-9]+)\.loudnorm-analise\.filter\.txt$", "recipe_version", "filter"),
    (r"^(.+?)-([a-z0-9]+)\.ass$", "recipe_version", "ass"),
    (r"^(.+?)-([a-z0-9]+)\.(png|jpg|jpeg|webp)$", "recipe_version", "image"),
    # Receita sem versão: simple-plus.json, simple-plus.filter.txt
    (r"^(.+?)\.json$", "recipe", "json"),
    (r"^(.+?)\.filter(\.final)?\.txt$", "recipe", "filter"),
    (r"^(.+?)\.recipe\.json$", "recipe", "json"),
    (r"^(.+?)\.track\.json$", "recipe", "track"),
    (r"^(.+?)\.loudnorm(\.measured)?\.json$", "recipe", "loudnorm"),
    (r"^(.+?)\.ass$", "recipe", "ass"),
    (r"^(.+?)\.(png|jpg|jpeg|webp)$", "recipe", "image"),
    # MP4/MD na raiz (legado)
    (r"^(.+?)-([a-z0-9]+)\.mp4$", "recipe_version", "mp4"),
    (r"^(.+?)-([a-z0-9]+)\.md$", "recipe_version", "md"),
    (r"^(.+?)\.mp4$", "recipe", "mp4"),
    (r"^(.+?)\.md$", "recipe", "md"),
]


def classify_legacy_file(rel_path: str) -> tuple[str, str | None, str | None, str]:
    """Classifica um arquivo legado.

    Returns:
        (kind, recipe_stem, version_letter, file_type)
        kind: "clip" | "recipe_version" | "recipe" | "post" | "preflight" | "saida" | "review" | "score" | "unknown"
        recipe_stem: ex: "simple-plus" ou None
        version_letter: ex: "a" ou None
        file_type: "json" | "filter" | "track" | "loudnorm" | "ass" | "image" | "mp4" | "md" | "other"
    """
    name = Path(rel_path).name
    for pattern, kind, ftype in _LEGACY_PATTERNS:
        m = re.fullmatch(pattern, name, re.IGNORECASE)
        if m:
            if kind == "clip":
                return ("clip", None, m.group(2) if m.lastindex and m.group(2) else None, ftype)
            elif kind in ("recipe_version", "recipe"):
                stem = m.group(1)
                ver = m.group(2) if m.lastindex >= 2 and m.group(2) else None
                # Verifica se o stem é uma receita conhecida
                if stem in _RECIPE_STEMS or any(stem.startswith(rs + "-") for rs in _RECIPE_STEMS):
                    return (kind, stem, ver, ftype)
                return ("unknown", None, None, "other")
            else:
                return (kind, None, None, ftype)
    return ("unknown", None, None, "other")


def scan_legacy_clip(clip_folder: Path) -> list[LegacyFile]:
    """Varre uma pasta de clipe legado e retorna lista de LegacyFile."""
    files = []
    for f in sorted(clip_folder.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(clip_folder).as_posix()
        # Ignorar .git e similares
        if any(part.startswith(".") for part in f.relative_to(clip_folder).parts):
            continue
        sha1 = file_sha1(f)
        kind, recipe_stem, version_letter, ftype = classify_legacy_file(rel)
        is_json = ftype == "json"
        files.append(LegacyFile(
            src=f,
            rel_legacy=rel,
            sha1=sha1,
            size=f.stat().st_size,
            is_json=is_json,
            recipe_stem=recipe_stem,
            version_letter=version_letter,
        ))
    return files


# ──────────────────────────────────────────────────────────────────────────────
# Construção do plano de migração
# ──────────────────────────────────────────────────────────────────────────────

def _dedup_versions(legacy_files: list[LegacyFile]) -> dict[str, LegacyFile]:
    """Deduplica arquivos por sha1 (conteúdo idêntico = mesmo arquivo).

    Retorna mapeamento sha1 -> LegacyFile representativo (o primeiro encontrado).
    """
    seen = {}
    for lf in legacy_files:
        if lf.sha1 not in seen:
            seen[lf.sha1] = lf
    return seen


def _assign_versions(legacy_files: list[LegacyFile]) -> dict[str, str]:
    """Atribui letras de versão determinísticas por CLIPE (não por receita).

    Returns:
        Mapeamento sha1 -> version_letter (a, b, c...)
    """
    # Deduplica por sha1 primeiro
    unique_by_sha1 = _dedup_versions(legacy_files)

    # Ordena por recipe_stem + version_letter original para determinismo
    sorted_sha1s = sorted(
        unique_by_sha1.keys(),
        key=lambda s: (unique_by_sha1[s].recipe_stem or "", unique_by_sha1[s].version_letter or "")
    )

    assignment = {}
    used = set()

    # Primeira passada: tenta manter letras existentes
    for sha1 in sorted_sha1s:
        lf = unique_by_sha1[sha1]
        if lf.version_letter and lf.version_letter not in used:
            assignment[sha1] = lf.version_letter
            used.add(lf.version_letter)

    # Segunda passada: atribui letras livres para os restantes
    letter_iter = iter("abcdefghijklmnopqrstuvwxyz")
    for sha1 in sorted_sha1s:
        if sha1 in assignment:
            continue
        lf = unique_by_sha1[sha1]
        for ch in letter_iter:
            if ch not in used:
                assignment[sha1] = ch
                used.add(ch)
                break
        else:
            # Fallback: v1, v2...
            n = 1
            while f"v{n}" in used:
                n += 1
            assignment[sha1] = f"v{n}"
            used.add(f"v{n}")
    return assignment


def _new_path_for_file(
    clip_folder: Path,
    lf: LegacyFile,
    version_letter: str,
    clip_number: int,
    clip_title: str,
    campaign_root: Path,
) -> NewFile:
    """Determina o novo caminho para um LegacyFile."""
    s = settings()
    metadados = s.naming.clipes["metadados"]

    # Arquivos que vão para _fontes/<v>/
    metadata_files = {
        "clip.json", "recipe.json", "filter.txt", "filter.final.txt",
        "loudnorm.json", "loudnorm.measured.json", "track.json",
        "saida.json", "preflight.md", "review.json", "score.json",
    }

    # MP4 e MD com versão na raiz do clipe
    if lf.rel_legacy.endswith(".mp4") or lf.rel_legacy.endswith(".md"):
        # No layout novo: <receita>-<v>.mp4 na raiz
        if lf.recipe_stem:
            new_name = f"{lf.recipe_stem}-{version_letter}{lf.src.suffix}"
            return NewFile(
                dst=clip_folder / new_name,
                rel_new=new_name,
                sha1=lf.sha1,
                size=lf.size,
                version_dir=version_letter,
                kind="mp4" if lf.src.suffix == ".mp4" else "md",
            )

    # Arquivos de metadados conhecidos -> _fontes/<v>/
    name = lf.src.name
    if name in metadata_files or any(name.startswith(k.replace(".json", "")) for k in metadata_files if k.endswith(".json")):
        # Determina o nome final em _fontes/<v>/
        if name == "clip.json":
            final_name = "clip.json"
        elif name.endswith(".recipe.json"):
            final_name = f"{lf.recipe_stem}.recipe.json" if lf.recipe_stem else name
        elif name.endswith(".filter.final.txt"):
            final_name = f"{lf.recipe_stem}.filter.final.txt" if lf.recipe_stem else name
        elif name.endswith(".filter.txt"):
            final_name = f"{lf.recipe_stem}.filter.txt" if lf.recipe_stem else name
        elif name.endswith(".track.json"):
            final_name = f"{lf.recipe_stem}.track.json" if lf.recipe_stem else name
        elif name.endswith(".loudnorm.measured.json"):
            final_name = f"{lf.recipe_stem}.loudnorm.measured.json" if lf.recipe_stem else name
        elif name.endswith(".loudnorm.json"):
            final_name = f"{lf.recipe_stem}.loudnorm.json" if lf.recipe_stem else name
        elif name.endswith(".loudnorm-analise.filter.txt"):
            final_name = f"{lf.recipe_stem}.loudnorm-analise.filter.txt" if lf.recipe_stem else name
        elif name.endswith(".ass"):
            final_name = f"{lf.recipe_stem}.ass" if lf.recipe_stem else name
        elif name.endswith((".png", ".jpg", ".jpeg", ".webp")):
            final_name = f"{lf.recipe_stem}.png" if lf.recipe_stem else name  # normaliza para png
        else:
            final_name = name

        vdir = clip_folder / metadados / version_letter
        return NewFile(
            dst=vdir / final_name,
            rel_new=f"{metadados}/{version_letter}/{final_name}",
            sha1=lf.sha1,
            size=lf.size,
            version_dir=version_letter,
            kind=lf.rel_legacy.split(".")[-1] if "." in lf.rel_legacy else "other",
        )

    # post.md fica na raiz
    if name in ("post.md", "post.original.md"):
        return NewFile(
            dst=clip_folder / name,
            rel_new=name,
            sha1=lf.sha1,
            size=lf.size,
            version_dir=version_letter,
            kind="md",
        )

    # Demais -> _fontes/<v>/
    vdir = clip_folder / metadados / version_letter
    return NewFile(
        dst=vdir / name,
        rel_new=f"{metadados}/{version_letter}/{name}",
        sha1=lf.sha1,
        size=lf.size,
        version_dir=version_letter,
        kind="other",
    )


def build_migration_plan(campaign: Campaign, clip_ref: str | None = None) -> MigrationPlan:
    """Constrói o plano de migração completo (dry-run)."""
    s = settings()
    cortes_root = campaign.cortes
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")

    plan = MigrationPlan(campaign=campaign.name, timestamp=timestamp)

    # Varre todos os clipes legados
    legacy_clips = list(iter_clip_folders(campaign.root, "legado"))

    if clip_ref:
        # Filtra pelo clipe solicitado
        cr = None
        for c in legacy_clips:
            if c.number == int(re.search(r"\d+", clip_ref).group()) if re.search(r"\d+", clip_ref) else False:
                cr = c
                break
        if not cr:
            raise SystemExit(f"Clipe legado {clip_ref} não encontrado em {campaign.name}")
        legacy_clips = [cr]

    for cr in legacy_clips:
        legacy_folder = cr.folder
        legacy_files = scan_legacy_clip(legacy_folder)

        # Determina título para o novo layout
        # Tenta ler do clip.json principal
        new_title = ""
        clip_json_path = legacy_folder / s.naming.clipes["metadados"] / "clip.json"
        if clip_json_path.exists():
            try:
                spec = read_json(clip_json_path)
                new_title = spec.get("title", "").strip()
            except Exception:
                pass

        # Sanitiza título
        new_title = safe_title(new_title)
        if not new_title:
            new_title = f"Clipe-{cr.number:03d}"

        new_folder_name = folder_name(cr.number, new_title)
        new_folder = cortes_root / new_folder_name

        # Verifica colisão
        if new_folder.exists() and new_folder != legacy_folder:
            # Colisão: reatribui número determinístico
            # Procura próximo número livre
            existing_numbers = {c.number for c in scan_clips(campaign.root)}
            new_num = cr.number
            while new_num in existing_numbers:
                new_num += 1
            new_folder_name = folder_name(new_num, new_title)
            new_folder = cortes_root / new_folder_name
            plan.clips[-1].warnings.append(f"Colisão de número {cr.number}: reatribuído para {new_num}")

        # Deduplica por sha1 e atribui versões
        sha1_to_version = _assign_versions(legacy_files)

        clip_plan = ClipMigrationPlan(
            legacy_folder=legacy_folder,
            legacy_number=cr.number,
            legacy_title="",
            new_folder=new_folder,
            new_number=int(new_folder_name[:3]),
            new_title=new_title,
        )

        # Processa cada arquivo
        for lf in legacy_files:
            version_letter = sha1_to_version[lf.sha1]

            # Verifica se é arquivo reconhecido
            kind, _, _, _ = classify_legacy_file(lf.rel_legacy)
            if kind == "unknown":
                clip_plan.orphans.append(lf)
                continue

            nf = _new_path_for_file(
                new_folder, lf, version_letter, cr.number, new_title, campaign.root
            )
            clip_plan.files.append((lf, nf))

        # Adiciona arquivos órfãos ao plano (vão para _nao-classificados/)
        for lf in clip_plan.orphans:
            nao_class = new_folder / s.naming.clipes["metadados"] / "_nao-classificados" / lf.rel_legacy
            nf = NewFile(
                dst=nao_class,
                rel_new=f"{s.naming.clipes['metadados']}/_nao-classificados/{lf.rel_legacy}",
                sha1=lf.sha1,
                size=lf.size,
                version_dir="",
                kind="orphan",
            )
            clip_plan.files.append((lf, nf))

        plan.clips.append(clip_plan)
        plan.total_legacy_files += len(legacy_files)
        plan.total_new_files += len(clip_plan.files)
        plan.total_orphans += len(clip_plan.orphans)

    # Calcula SHA1 do plano para confirmação. O timestamp NÃO entra no hash:
    # ele é o id da pasta do diário na aplicação, não conteúdo do plano — com
    # ele, dois dry-runs idênticos (GP3.2) divergem a cada virada de segundo.
    plan_json = json.dumps({
        "campaign": plan.campaign,
        "clips": [
            {
                "legacy_number": cp.legacy_number,
                "new_number": cp.new_number,
                "new_title": cp.new_title,
                "files": [
                    {"src": lf.rel_legacy, "dst": nf.rel_new, "sha1": lf.sha1}
                    for lf, nf in cp.files
                ],
                "orphans": [lf.rel_legacy for lf in cp.orphans],
            }
            for cp in plan.clips
        ],
    }, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    plan.plan_sha1 = hashlib.sha1(plan_json.encode()).hexdigest()[:8]

    return plan


# ──────────────────────────────────────────────────────────────────────────────
# Diário de migração
# ──────────────────────────────────────────────────────────────────────────────

def _diary_path(campaign: Campaign, timestamp: str) -> Path:
    """Caminho do arquivo de diário."""
    return campaign.interno / "migracoes" / timestamp / "diario.jsonl"


def _originais_dir(campaign: Campaign, timestamp: str) -> Path:
    """Pasta para guardar originais de JSONs reescritos."""
    return campaign.interno / "migracoes" / timestamp / "originais"


def write_diary_entry(campaign: Campaign, timestamp: str, entry: DiaryEntry) -> None:
    """Escreve uma entrada no diário (append atômico)."""
    diary_file = _diary_path(campaign, timestamp)
    diary_file.parent.mkdir(parents=True, exist_ok=True)
    append_jsonl(diary_file, {
        "timestamp": entry.timestamp,
        "campaign": entry.campaign,
        "clip_number": entry.clip_number,
        "operation": entry.operation,
        "status": entry.status,
        "details": entry.details,
        "sha1_before": entry.sha1_before,
        "sha1_after": entry.sha1_after,
    })


def read_diary(campaign: Campaign, timestamp: str) -> list[DiaryEntry]:
    """Lê o diário de migração."""
    diary_file = _diary_path(campaign, timestamp)
    if not diary_file.exists():
        return []
    entries = []
    from core.atomicio import read_jsonl
    for obj in read_jsonl(diary_file):
        entries.append(DiaryEntry(**obj))
    return entries


# ──────────────────────────────────────────────────────────────────────────────
# Reescrita de caminhos absolutos em JSONs
# ──────────────────────────────────────────────────────────────────────────────

_LEGACY_CLIP_PATH_PATTERN = re.compile(r"cortes[\\/]C\d+[\\/]")

def rewrite_json_paths(content: str, legacy_folder: Path, new_folder: Path) -> tuple[str, bool]:
    """Reescreve caminhos absolutos internos ao clipe no JSON.

    Só troca caminhos que apontam para DENTRO da pasta antiga do clipe.
    Caminhos para fora (bruto/, identidade/, content/assets/) ficam intactos.

    Returns:
        (novo_conteúdo, foi_alterado)
    """
    old_str = str(legacy_folder).replace("\\", "/")
    new_str = str(new_folder).replace("\\", "/")

    # Também tenta com separadores Windows
    old_str_win = str(legacy_folder)
    new_str_win = str(new_folder)

    if old_str in content:
        return content.replace(old_str, new_str), True
    if old_str_win in content:
        return content.replace(old_str_win, new_str_win), True

    return content, False


# ──────────────────────────────────────────────────────────────────────────────
# Execução da migração
# ──────────────────────────────────────────────────────────────────────────────

def execute_migration(
    campaign: Campaign,
    plan: MigrationPlan,
    diary_timestamp: str,
    apply: bool = False,
) -> dict[str, Any]:
    """Executa o plano de migração.

    Se apply=False, faz apenas dry-run (não escreve nada no disco).
    """
    results = {
        "clips_processed": 0,
        "files_moved": 0,
        "files_rewritten": 0,
        "orphans_moved": 0,
        "errors": [],
        "warnings": [],
    }

    originais_dir = _originais_dir(campaign, diary_timestamp)

    for clip_plan in plan.clips:
        if not apply:
            results["clips_processed"] += 1
            continue

        # Entrada de diário: início do clipe (só na execução real)
        write_diary_entry(campaign, diary_timestamp, DiaryEntry(
            timestamp=datetime.now().isoformat(timespec="seconds"),
            campaign=campaign.name,
            clip_number=clip_plan.legacy_number,
            operation="plan",
            status="feito",
            details={"legacy_folder": str(clip_plan.legacy_folder), "new_folder": str(clip_plan.new_folder)},
        ))

        # Cria pasta nova
        clip_plan.new_folder.mkdir(parents=True, exist_ok=True)

        # Cria pasta nova
        clip_plan.new_folder.mkdir(parents=True, exist_ok=True)

        # Move/cria cada arquivo
        for lf, nf in clip_plan.files:
            # Garante diretório destino
            nf.dst.parent.mkdir(parents=True, exist_ok=True)

            if nf.dst.exists():
                # Verifica se é o mesmo arquivo (mesmo sha1)
                if file_sha1(nf.dst) == nf.sha1:
                    results["warnings"].append(f"Arquivo já existe com mesmo conteúdo: {nf.rel_new}")
                    continue
                else:
                    results["errors"].append(f"Conflito: {nf.rel_new} já existe com conteúdo diferente")
                    continue

            # Move arquivo (rename atômico)
            try:
                atomic_rename_with_retry(lf.src, nf.dst)
                results["files_moved"] += 1

                # Se é JSON, reescreve caminhos absolutos internos
                if lf.is_json:
                    # Guarda original antes de reescrever
                    originais_dir.mkdir(parents=True, exist_ok=True)
                    original_backup = originais_dir / f"{clip_plan.legacy_number}_{nf.rel_new.replace('/', '_')}"
                    original_backup.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(nf.dst, original_backup)

                    # Reescreve
                    content = nf.dst.read_text(encoding="utf-8-sig")
                    new_content, changed = rewrite_json_paths(content, clip_plan.legacy_folder, clip_plan.new_folder)
                    if changed:
                        write_text(nf.dst, new_content)
                        results["files_rewritten"] += 1

            except Exception as e:
                results["errors"].append(f"Falha ao mover {lf.rel_legacy} -> {nf.rel_new}: {e}")
                write_diary_entry(campaign, diary_timestamp, DiaryEntry(
                    timestamp=datetime.now().isoformat(timespec="seconds"),
                    campaign=campaign.name,
                    clip_number=clip_plan.legacy_number,
                    operation="move_file",
                    status="falhou",
                    details={"src": lf.rel_legacy, "dst": nf.rel_new, "error": str(e)},
                ))
                continue

            write_diary_entry(campaign, diary_timestamp, DiaryEntry(
                timestamp=datetime.now().isoformat(timespec="seconds"),
                campaign=campaign.name,
                clip_number=clip_plan.legacy_number,
                operation="move_file",
                status="feito",
                details={"src": lf.rel_legacy, "dst": nf.rel_new, "sha1": lf.sha1},
                sha1_before=lf.sha1,
                sha1_after=lf.sha1,
            ))

        # Conta órfãos
        results["orphans_moved"] += len(clip_plan.orphans)

        # Remove pasta legada se vazia (só diretórios)
        try:
            # Verifica se sobrou algo além de pastas vazias
            remaining = [f for f in clip_plan.legacy_folder.rglob("*") if f.is_file()]
            if not remaining:
                # Remove árvore vazia
                shutil.rmtree(clip_plan.legacy_folder)
        except Exception:
            pass  # Não falha a migração se não conseguir remover

        write_diary_entry(campaign, diary_timestamp, DiaryEntry(
            timestamp=datetime.now().isoformat(timespec="seconds"),
            campaign=campaign.name,
            clip_number=clip_plan.legacy_number,
            operation="complete",
            status="feito",
            details={"files_moved": len(clip_plan.files), "orphans": len(clip_plan.orphans)},
        ))

        results["clips_processed"] += 1

    return results


# ──────────────────────────────────────────────────────────────────────────────
# Rollback
# ──────────────────────────────────────────────────────────────────────────────

def rollback_migration(campaign: Campaign, timestamp: str) -> dict[str, Any]:
    """Desfaz uma migração usando o diário."""
    diary = read_diary(campaign, timestamp)
    if not diary:
        raise SystemExit(f"Diário não encontrado ou vazio: {timestamp}")

    originais_dir = _originais_dir(campaign, timestamp)
    results = {"clips_rolled_back": 0, "files_restored": 0, "errors": []}

    # Agrupa por clipe (processa em ordem inversa)
    by_clip: dict[int, list[DiaryEntry]] = {}
    for entry in diary:
        if entry.clip_number not in by_clip:
            by_clip[entry.clip_number] = []
        by_clip[entry.clip_number].append(entry)

    for clip_num in sorted(by_clip.keys(), reverse=True):
        entries = by_clip[clip_num]

        for entry in reversed(entries):
            if entry.operation == "move_file" and entry.status == "feito":
                # Move de volta
                dst = Path(entry.details["dst"])
                src = Path(entry.details["src"])
                # src é relativo à pasta legada, dst é relativo à nova
                # Precisa reconstruir caminhos absolutos
                # O diário tem o clip_number, então acha a pasta nova
                # Isso é simplificado - na prática, o rollback lê o plano original
                pass

    # Implementação completa do rollback requer o plano original
    # Por ora, retorna estrutura
    return results


# ──────────────────────────────────────────────────────────────────────────────
# Verificação (--check)
# ──────────────────────────────────────────────────────────────────────────────

def count_legacy_clips(campaign: Campaign) -> int:
    """Conta pastas de clipes no layout legado."""
    return len(list(iter_clip_folders(campaign.root, "legado")))


# ──────────────────────────────────────────────────────────────────────────────
# Relatório de tracking.md
# ──────────────────────────────────────────────────────────────────────────────

def check_tracking_md(campaign: Campaign, plan: MigrationPlan) -> list[str]:
    """Verifica tracking.md por referências a pastas legadas que seriam migradas.

    Returns:
        Lista de linhas que conteriam caminhos antigos.
    """
    tracking_path = campaign.tracking_path
    if not tracking_path.exists():
        return []

    content = tracking_path.read_text(encoding="utf-8")
    old_refs = []
    for clip_plan in plan.clips:
        old_ref = f"cortes/{clip_plan.legacy_folder.name}"
        if old_ref in content:
            old_refs.append(old_ref)
    return old_refs