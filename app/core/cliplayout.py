"""Porta única de caminhos de clipes.

Centraliza TODO acesso a pastas de clipes. Fora deste módulo, zero `c.cortes /`
e zero `re.fullmatch(r"C\\d+")`. O layout legado (`C01/`) continua funcionando;
o novo (`001 Título/`) é lido e escrito por esta porta.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable
import hashlib
import json
import re
import shutil
import time
import warnings

from core.paths import (ASSETS_ROOT, Campaign, broll_para_campanha, broll_root,
                        broll_subdir, slug_broll)
from core.settings import load as _settings


@dataclass(frozen=True)
class ClipRef:
    campaign_root: Path      # raiz da campanha (<raiz>/<influenciador>/<campanha>/)
    number: int              # 1, 2, 3...
    title: str               # título limpo (sem prefixo, sem caracteres proibidos)
    layout: str              # "novo" | "legado"
    folder: Path             # pasta real do clipe (existente ou onde será criado)


def parse_clip_ref(campaign_root: Path, ref: str) -> ClipRef:
    """
    Aceita: "C01", "c1", "1", "001", "001 Título", caminho absoluto da pasta,
            pasta legada "C01".
    Regras:
    - 2 pastas com mesmo número = ERRO clipe_ambiguo
    - Pasta sem prefixo numérico = ignorada com AVISO (não conta)
    - "001 Título" e "001" resolvem para o mesmo número
    - Gerador NUNCA emite hífen (layout novo = "001 Título")
    """
    s = _settings()
    cortes_root = campaign_root / s.paths.pastas["cortes"]

    # 1) Caminho absoluto ou relativo de pasta existente
    p = Path(ref)
    if p.is_absolute() or ("/" in ref or "\\" in ref):
        if p.exists() and p.is_dir():
            return _from_existing_folder(cortes_root, p)
        # caminho que não existe ainda: tentar inferir número/título do último componente
        nome = p.name
    else:
        nome = ref.strip()

    # 2) Referência direta: C01, c1, 1, 001, "001 Título"
    m = re.fullmatch(r"[Cc]?(\d{1,4})(?:\s+(.+))?$", nome)
    if m:
        number = int(m.group(1))
        title = (m.group(2) or "").strip()
        return _resolve_by_number(cortes_root, number, title)

    # 3) Não reconhecido
    raise SystemExit(f"referência de clipe inválida: {ref!r} (use C01, 1, 001, '001 Título' ou caminho da pasta)")


def _from_existing_folder(cortes_root: Path, folder: Path) -> ClipRef:
    """Constrói ClipRef a partir de uma pasta que já existe."""
    folder = folder.resolve()
    try:
        folder.relative_to(cortes_root.resolve())
    except ValueError:
        raise SystemExit(f"pasta {folder} não está dentro de {cortes_root}")

    layout = layout_of(folder)
    if not layout:
        raise SystemExit(f"pasta {folder.name} não é um clipe válido (padrão não reconhecido)")

    # Extrair número do nome da pasta
    m = re.match(r"^(?:C|0*)?(\d+)", folder.name)
    if not m:
        raise SystemExit(f"pasta {folder.name} não tem prefixo numérico válido")
    number = int(m.group(1))

    # Título: para layout novo, remove prefixo "NNN "; para legado, vazio
    if layout == "novo":
        title = folder.name[len(m.group(0)):].strip()
    else:
        title = ""

    return ClipRef(
        campaign_root=cortes_root.parent,
        number=number,
        title=title,
        layout=layout,
        folder=folder,
    )


def _resolve_by_number(cortes_root: Path, number: int, title_hint: str = "") -> ClipRef:
    """Resolve número para pasta existente ou onde será criada."""
    if not cortes_root.exists():
        # Pasta de cortes não existe ainda: será criada no layout novo
        folder_name_ = folder_name(number, title_hint)
        return ClipRef(
            campaign_root=cortes_root.parent,
            number=number,
            title=safe_title(title_hint) if title_hint else "",
            layout="novo",
            folder=cortes_root / folder_name_,
        )

    # Procurar pastas existentes com este número
    matches = []
    for d in cortes_root.iterdir():
        if not d.is_dir():
            continue
        m = re.match(r"^(?:C|0*)?(\d+)", d.name)
        if m and int(m.group(1)) == number:
            matches.append(d)

    if len(matches) == 1:
        # Encontrou exatamente uma
        return _from_existing_folder(cortes_root, matches[0])

    if len(matches) >= 2:
        # Ambiguidade: duas pastas com mesmo número
        raise SystemExit(
            f"clipe_ambiguo: {len(matches)} pastas com número {number:03d} em {cortes_root}: "
            + ", ".join(d.name for d in matches)
        )

    # Nenhuma pasta com este número: criar nova no layout novo
    folder_name_ = folder_name(number, title_hint)
    return ClipRef(
        campaign_root=cortes_root.parent,
        number=number,
        title=safe_title(title_hint) if title_hint else "",
        layout="novo",
        folder=cortes_root / folder_name_,
    )


def clip_dir(c: Campaign, ref: str) -> Path:
    """Pasta do clipe (criada se layout novo e não existe)."""
    cr = parse_clip_ref(c.root, ref)
    if cr.layout == "novo":
        cr.folder.mkdir(parents=True, exist_ok=True)
    return cr.folder


def remove_empty_clip_folder(folder: Path) -> bool:
    """Rollback de tentativa falida: remove `folder` SÓ se ele não tem nenhum arquivo
    (só subpastas vazias, de baixo para cima) e o nome é padrão de clipe reconhecido.
    Pasta com qualquer conteúdo nunca é tocada. Devolve True se removeu."""
    folder = Path(folder)
    if not folder.is_dir() or not layout_of(folder):
        return False
    try:
        if any(p.is_file() for p in folder.rglob("*")):
            return False
        for sub in sorted((p for p in folder.rglob("*") if p.is_dir()),
                          key=lambda p: len(p.parts), reverse=True):
            sub.rmdir()
        folder.rmdir()
        return True
    except OSError:
        return False


def layout_of(folder: Path) -> str:
    """Retorna "novo" se pasta tem padrão NNN Título, "legado" se C##, "" se não é clipe."""
    name = folder.name
    # Novo: 3 dígitos + espaço + título (sem hífen); NNN puro também é novo
    # (folder_name sem título gera "002" — sem isto a pasta vazia de uma tentativa
    # falida envenenava o id para sempre: `_resolve_by_number` achava a pasta e
    # `_from_existing_folder` a rejeitava como "não é um clipe válido").
    if re.match(r"^\d{3}(?: .+)?$", name):
        return "novo"
    # Legado: C seguido de dígitos
    if re.match(r"^C\d+$", name):
        return "legado"
    return ""


def version_dir(clip_folder: Path, version: str) -> Path:
    """_fontes/<v>/ para layout novo; _fontes/ para legado."""
    layout = layout_of(clip_folder)
    s = _settings()
    metadados = s.naming.clipes["metadados"]
    if layout == "novo":
        v = (version or "").strip()
        if not v:
            v = "a"
        return clip_folder / metadados / v
    return clip_folder / metadados


SPEC_YAML = "clip.yaml"
SPEC_JSON = "clip.json"
RECIPE_YAML = "recipe.yaml"


def spec_path(vdir: Path) -> Path:
    """Resolver único do spec de uma versão: `clip.yaml` (novo) OU `clip.json` legado.

    Sem nenhum dos dois, devolve `clip.yaml` (alvo de escrita nova)."""
    vdir = Path(vdir)
    for nome in (SPEC_YAML, SPEC_JSON):
        p = vdir / nome
        if p.is_file():
            return p
    return vdir / SPEC_YAML


def has_spec(vdir: Path) -> bool:
    vdir = Path(vdir)
    return (vdir / SPEC_YAML).is_file() or (vdir / SPEC_JSON).is_file()


def spec_files(root: Path) -> list[Path]:
    """Todos os specs sob `root` (clip.yaml novo + clip.json legado), ordenados."""
    root = Path(root)
    if not root.is_dir():
        return []
    return sorted([p for p in root.rglob(SPEC_YAML)] + [p for p in root.rglob(SPEC_JSON)])


def read_spec(path: Path) -> dict:
    """Lê spec em YAML (estrito) ou JSON legado conforme a extensão. Erro vira SystemExit nomeado."""
    from core import yamlstrict as YS
    try:
        data = YS.load_file(Path(path))
    except YS.StrictYamlError as e:
        raise SystemExit(str(e)) from e
    if not isinstance(data, dict):
        raise SystemExit(f"{path}: $: spec precisa ser um objeto, veio {type(data).__name__}")
    return data


def recipe_snapshot_path(vdir: Path, rn: str | None = None) -> Path:
    """Receita congelada da versão: `recipe.yaml` (novo) ou `<rn>.recipe.json` legado (primeiro, ordenado).

    Com ``rn`` (nome do artefato, ex.: ``split-video-a``), cobre os candidatos
    históricos de `helpers.achar_recipe` na MESMA ordem: `<rn>.recipe.json`
    flat, `recipe.yaml` flat, e na subpasta da versão `<v>`: `recipe.yaml`,
    `<rn>.recipe.json` e o nome com versão dobrada (`<base>.recipe.json`).
    Sem nenhum, devolve o primeiro candidato (alvo de escrita nova).
    """
    vdir = Path(vdir)
    if rn:
        ver = rn.rsplit("-", 1)[-1] if re.search(r"-[a-z]$", rn) else ""
        cands = [vdir / f"{rn}.recipe.json", vdir / RECIPE_YAML]
        if ver:
            cands += [vdir / ver / RECIPE_YAML, vdir / ver / f"{rn}.recipe.json"]
            if rn.endswith(f"-{ver}-{ver}"):
                cands.append(vdir / ver / f"{rn[:-len(ver) - 1]}.recipe.json")
        return next((x for x in cands if x.is_file()), cands[0])
    novo = vdir / RECIPE_YAML
    if novo.is_file():
        return novo
    legacy = sorted(vdir.glob("*.recipe.json"))
    return legacy[0] if legacy else novo


def version_dirs(folder: Path) -> list[Path]:
    """Diretórios de versão de um clipe: subpastas de `_fontes/<v>/` (ordenadas)
    + o próprio `_fontes/` flat por último (layout legado). [] sem `_fontes/`."""
    folder = Path(folder)
    fontes = folder / _settings().naming.clipes["metadados"]
    if not fontes.is_dir():
        return []
    subs = sorted((p for p in fontes.iterdir() if p.is_dir()), key=lambda p: p.name)
    return [*subs, fontes]


def spec_recipe_pairs(folder: Path) -> list[tuple[Path, Path, str]]:
    """``(spec, receita, rn)`` de todos os pares spec+receita do clipe.

    Layouts novo/legado/misto, via `version_dirs`: por diretório, primeiro os
    legados `<rn>.recipe.json` (ordenados; spec `<rn>.clip.json` no flat ou o
    spec da versão nas subpastas) e depois o snapshot `recipe.yaml` (rn ""
    — quem chama deriva do spec, como o audit sempre fez).
    """
    folder = Path(folder)
    fontes = folder / _settings().naming.clipes["metadados"]
    pairs: list[tuple[Path, Path, str]] = []
    for base in version_dirs(folder):
        for rp in sorted(base.glob("*.recipe.json")):
            rn = rp.name[: -len(".recipe.json")]
            sp = base / f"{rn}.clip.json" if base == fontes else spec_path(base)
            if sp.is_file():
                pairs.append((sp, rp, rn))
        rp_novo = base / RECIPE_YAML
        if rp_novo.is_file():
            sp_novo = spec_path(base)
            if sp_novo.is_file():
                pairs.append((sp_novo, rp_novo, ""))
    return pairs


def recipe_snapshot_files(folder: Path) -> list[Path]:
    """Todas as receitas congeladas do clipe (snapshot YAML novo + legados),
    por diretório de versão. Inclui o `recipe.json` puro legado."""
    out: list[Path] = []
    seen: set[Path] = set()
    for base in version_dirs(folder):
        for nome in (RECIPE_YAML, "recipe.json"):
            p = base / nome
            if p.is_file() and p not in seen:
                seen.add(p)
                out.append(p)
        for rp in sorted(base.glob("*.recipe.json")):
            if rp not in seen:
                seen.add(rp)
                out.append(rp)
    return out


def read_recipe_snapshot(vdir: Path) -> dict | None:
    """Receita resolvida congelada da versão (YAML novo ou JSON legado); None se não existe."""
    p = recipe_snapshot_path(vdir)
    if not p.is_file():
        return None
    return read_spec(p)


def spec_sha1(path: Path) -> str:
    """Sha de auditoria do spec (`clip_json_sha1`): YAML novo = sha1 dos bytes canônicos;
    JSON legado = sha1 dos bytes do arquivo (como sempre foi)."""
    path = Path(path)
    if path.suffix.lower() in (".yaml", ".yml"):
        from core import yamlstrict as YS
        return YS.canonical_sha1(read_spec(path))
    from core.hashing import sha1_file
    return sha1_file(path)


def _record(clip_folder: Path, vdir: Path) -> tuple[Path, dict, Path | None] | None:
    """``(spec, saida, MP4 na raiz)`` de UMA versão ``_fontes/<v>/``; None sem spec/saida legível.

    O spec é `clip.yaml` (novo) ou `clip.json` legado, resolvido por `spec_path`."""
    sp = spec_path(vdir)
    saida_path = vdir / "saida.json"
    if not sp.is_file() or not saida_path.is_file():
        return None
    try:
        saida = json.loads(saida_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    mp4 = None
    raw_mp4 = Path(str(saida.get("mp4") or ""))
    if raw_mp4.is_file() and raw_mp4.parent.resolve() == clip_folder.resolve():
        mp4 = raw_mp4
    recipe = str(saida.get("recipe") or "")
    if mp4 is None and recipe:
        candidate = clip_folder / f"{Path(recipe).name}.mp4"
        if candidate.is_file():
            mp4 = candidate
    return (sp, saida, mp4)


def version_clip(clip_folder: Path, version: str) -> tuple[Path, dict, Path | None] | None:
    """``(spec, saida, MP4 na raiz)`` da versão pedida (``_fontes/<version>/``); None se ela não tem spec+saida."""
    if layout_of(clip_folder) != "novo":
        return None
    v = (version or "").strip()
    if not v or "/" in v or "\\" in v or ".." in Path(v).parts:
        return None
    fontes = clip_folder / _settings().naming.clipes["metadados"]
    return _record(clip_folder, fontes / v)


def sole_version_spec(clip_folder: Path) -> Path | None:
    """Spec único sob `_fontes/<v>/` quando NÃO há registro promovido/`saida.json`.

    Spec persistido antes do 1º render (ex.: `clip --preflight-only`) ainda não
    tem `saida.json`, então `promoted_clip`/`version_clip` são invisíveis a ele
    — beco circular p/ `faces`/`track` (rodada guillaume-dulude). Se houver
    exatamente UMA versão com spec, é ela; 0 ou 2+ = None (nunca adivinhar)."""
    if layout_of(clip_folder) != "novo":
        return None
    fontes = clip_folder / _settings().naming.clipes["metadados"]
    if not fontes.is_dir():
        return None
    achados = [spec_path(vdir) for vdir in sorted((p for p in fontes.iterdir() if p.is_dir()), key=lambda p: p.name)
               if has_spec(vdir)]
    return achados[0] if len(achados) == 1 else None


def versoes_spec_sem_saida(clip_folder: Path) -> list[Path]:
    """Candidatos a spec órfão (dry-run de limpeza, RODADA 9-E): diretórios
    `_fontes/<v>/` (letra ou vN) com spec (`clip.yaml|json`) mas SEM `saida.json`
    — build/`--preflight-only` que nunca renderizou. NÃO inclui a versão única
    sem-promoção (`sole_version_spec`, fluxo faces/track pré-render) nem legado
    direto em `_fontes/`. Só LISTA candidatos; apagar é decisão/ comando futuro
    (ver PRD guillaume §Rodada 9-E: reter promovida + mais recente sem-saida)."""
    if layout_of(clip_folder) != "novo":
        return []
    fontes = clip_folder / _settings().naming.clipes["metadados"]
    if not fontes.is_dir():
        return []
    achados = [vdir for vdir in sorted((p for p in fontes.iterdir() if p.is_dir()), key=lambda p: p.name)
               if (re.fullmatch(r"[a-z]", vdir.name) or re.fullmatch(r"v\d+", vdir.name))
               and has_spec(vdir) and not (vdir / "saida.json").is_file()]
    if len(achados) == 1 and promoted_clip(clip_folder) is None and not any(
            (fontes / v.name / "saida.json").is_file() for v in [achados[0]]):
        # Sem nenhuma versão renderizada, o spec único é o fluxo pré-render legítimo.
        if not any((p / "saida.json").is_file() for p in fontes.iterdir() if p.is_dir()):
            return []
    return achados


def promoted_clip(clip_folder: Path) -> tuple[Path, dict, Path | None] | None:
    """Versão efetivamente promovida: ``(clip.json, saida, MP4 na raiz)``.

    O ``saida.json`` liga spec, receita e MP4; o arquivo na raiz decide quando há
    várias promoções históricas. Sem metadados suficientes devolve None para o
    chamador manter seu fallback legado (nunca escolhe outra versão por mtime).
    """
    if layout_of(clip_folder) != "novo":
        return None
    fontes = clip_folder / _settings().naming.clipes["metadados"]
    records: list[tuple[Path, dict, Path | None]] = []
    for vdir in sorted((p for p in fontes.iterdir() if p.is_dir()), key=lambda p: p.name) if fontes.is_dir() else []:
        rec = _record(clip_folder, vdir)
        if rec is not None:
            records.append(rec)
    promoted = [r for r in records if r[2] is not None]
    if not promoted:
        promoted = [r for r in records if r[1].get("promovida") is True]
    if not promoted and len(records) == 1:
        promoted = records
    if not promoted:
        return None
    # Mais de uma receita pode ter saída promovida: usa a promoção mais recente,
    # mantendo spec/texto/MP4 da MESMA versão em vez de misturar artefatos.
    return max(promoted, key=lambda r: (str(r[1].get("promoted_at") or ""), r[0].parent.name))


def artifact(clip_folder: Path, ref: str, version: str, name: str) -> Path:
    """
    Nomes fixos novos (layout novo):
      <receita>-<v>.mp4, <receita>-<v>.md, post.md  -> raiz do clipe
      clip.json, <receita>-<v>.recipe.json, <receita>-<v>.filter.txt,
      <receita>-<v>.filter.final.txt, <receita>-<v>.loudnorm.json,
      <receita>-<v>.loudnorm.measured.json, <receita>-<v>.track.json,
      saida.json, preflight.md, review.json, score.json, broll.md  -> _fontes/<v>/
    Nomes legados (<rn>.<ext>): mantidos para leitura.
    """
    layout = layout_of(clip_folder)
    s = _settings()
    metadados = s.naming.clipes["metadados"]

    # Arquivos que SEMPRE vão para _fontes/<v>/ no layout novo
    METADATA_FILES = {
        "clip.json", "clip.yaml", "recipe.json", "recipe.yaml", "filter.txt", "filter.final.txt",
        "loudnorm.json", "loudnorm.measured.json", "track.json",
        "saida.json", "preflight.md", "review.json", "score.json", "broll.md"
    }
    
    # Para layout novo
    if layout == "novo":
        # post.md sempre na raiz
        if name == "post.md":
            return clip_folder / name
        # Arquivos de metadados conhecidos vão para _fontes/<v>/
        if name in METADATA_FILES:
            return version_dir(clip_folder, version) / name
        # MP4 e MD com prefixo de receita (ex: simple-a.mp4, simple-a.md) -> raiz
        # Padrão: <receita>-<v>.<ext> ou <receita>.<ext>
        if name.endswith(".mp4") or name.endswith(".md"):
            # Se tem versão no nome (ex: simple-a.mp4) ou é um nome de receita conhecido
            # Heurística: se contém hífen seguido de letra/dígito antes da extensão, é versão de receita
            import re
            if re.match(r".+-[a-z0-9]+\.(mp4|md)$", name) or name in ("simple.md", "interlude.md", "split.md"):
                return clip_folder / name
            # Caso contrário, vai para _fontes (ex: preflight.md já pego acima)
            return version_dir(clip_folder, version) / name
        # Demais vão em _fontes/<version>/
        return version_dir(clip_folder, version) / name

    # Layout legado: mp4/md na raiz, resto em _fontes/ (o plano de B-roll é metadado)
    if name == "broll.md":
        return clip_folder / metadados / name
    if name.endswith(".mp4") or name.endswith(".md"):
        return clip_folder / name
    return clip_folder / metadados / name


def campaign_root_of(clip_folder: Path) -> Path:
    """Raiz da campanha de uma pasta de clipe: sobe até o ancestral `cortes/` (settings) e volta um nível."""
    clip_folder = Path(clip_folder)
    cortes = _settings().paths.pastas["cortes"]
    for anc in [clip_folder, *clip_folder.parents]:
        if anc.name == cortes:
            return anc.parent
    return clip_folder.parent.parent


def interno_dir(campaign_root: Path) -> Path:
    """`<campanha>/.clippia/` (nome vem de settings/paths.yaml: `interno`)."""
    return Path(campaign_root) / _settings().paths.interno


def mp4_cache_dir(campaign_root: Path) -> Path:
    """Onde moram MP4s rebaixados recuperáveis por sha1: `<campanha>/.clippia/cache/mp4/` (sem TTL)."""
    return interno_dir(campaign_root) / _settings().paths.internas["cache"] / "mp4"


def render_cache_dir(campaign_root: Path, clip_folder: Path, version: str) -> Path:
    """Intermediários efêmeros de UMA versão: `<campanha>/.clippia/cache/render/<clipe>/<v>/` (com TTL)."""
    return interno_dir(campaign_root) / _settings().paths.internas["cache"] / "render" / Path(clip_folder).name / (version or "a")


def move_mp4_to_cache(src: Path, campaign_root: Path) -> tuple[str, str]:
    """Move (não copia) `src` para `mp4_cache_dir/<sha1>.mp4`; devolve (sha1, caminho relativo à campanha).

    Se o destino já existe (mesmo sha1 = mesmo conteúdo), só apaga a origem (dedupe).
    Fallback entre volumes: cópia + unlink.
    """
    from core.hashing import sha1_file
    src = Path(src)
    sha1 = sha1_file(src)
    dst_dir = mp4_cache_dir(campaign_root)
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / f"{sha1}.mp4"
    if dst.exists():
        src.unlink()
    else:
        try:
            shutil.move(str(src), str(dst))
        except OSError:
            shutil.copy2(str(src), str(dst))
            src.unlink()
    return sha1, dst.relative_to(Path(campaign_root)).as_posix()


def collect_asset_refs(spec: dict) -> list[str]:
    """Refs de assets referenciados no spec (broll/fotos/música/preroll/pops...), na ordem em que aparecem."""
    refs: list[str] = []

    def add(v: object) -> None:
        if isinstance(v, str) and v and v not in refs:
            refs.append(v)

    def walk(x: object) -> None:
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("file", "video", "voice") and isinstance(v, str):
                    add(v)
                elif k == "pick" and isinstance(v, dict) and v.get("q"):
                    add("pick:" + str(v["q"]))
                else:
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(spec)
    return refs


def asset_digests(spec: dict, resolve: Callable[[str], Path | None] | None = None) -> list[str]:
    """Sha1 de cada asset referenciado no spec; ref não resolvível entra como `ref:<texto>` (identidade honesta)."""
    from core.hashing import sha1_file
    out: list[str] = []
    for ref in collect_asset_refs(spec):
        p = None
        if resolve is not None:
            try:
                p = resolve(ref)
            except (Exception, SystemExit):
                p = None
        if p is not None and Path(p).is_file():
            out.append(f"{ref}={sha1_file(Path(p))}")
        else:
            out.append(f"ref:{ref}")
    return sorted(out)


_ENGINE_MARKER_CACHE: str | None = None


def engine_marker() -> str:
    """Marcador de versão do motor de render p/ a identidade: sha1[:12] dos bytes de
    `captions.py`+`graph.py` (o que desenha legenda/grafo; encode já entra via bloco).
    Sem ele, um fix de captions.py gerava spec "idêntico" e a guarda de identidade
    BARRava o re-render que corrigiria o clipe (rodada guillaume R4-1). Comentário
    nesses arquivos também muda o marcador — direção segura: libera re-render, nunca
    reaproveita MP4 velho como se fosse novo. Cache por processo (leitura 1x)."""
    global _ENGINE_MARKER_CACHE
    if _ENGINE_MARKER_CACHE is None:
        raiz_edit = Path(__file__).resolve().parents[1] / "factories" / "edit"
        partes = []
        for nome in ("captions.py", "graph.py"):
            p = raiz_edit / nome
            partes.append(p.read_bytes() if p.is_file() else nome.encode("utf-8"))
        _ENGINE_MARKER_CACHE = hashlib.sha1(b"\0".join(partes)).hexdigest()[:12]
    return _ENGINE_MARKER_CACHE


def content_hash(spec: dict, recipe_name: str, recipe_version: object, digests: list[str], encode: dict | None = None,
                 engine: str | None = None) -> str:
    """Chave de identidade (B-lite): hash canônico do spec efetivo + receita (nome/versão/encode) + digests dos assets.
    O bloco `encode` (preset/crf) entra no hash: troca só-de-encode gera versão nova em vez de ser barrada como idêntica.
    `engine` (default: `engine_marker()` dos arquivos do motor) entra igual: fix de
    captions/graph muda o hash e libera re-render em vez de barrar como idêntico."""
    material = {
        "spec": spec,
        "recipe": [str(recipe_name or ""), str(recipe_version if recipe_version is not None else "")],
        "encode": dict(encode or {}),
        "engine": str(engine if engine is not None else engine_marker()),
        "assets": list(digests),
    }
    blob = json.dumps(material, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def find_identical_version(clip_folder: Path, novo_hash: str, resolve: Callable[[str], Path | None] | None = None) -> tuple[str, str] | None:
    """Versão existente com o mesmo `content_hash` (guardado no saida.json ou recomputado do legado).

    Devolve (versão, caminho do MP4 dela para a mensagem) ou None. Legado sem `content_hash`
    no saida é recomputado de `_fontes/<v>/clip.json` + receita congelada (`<rn>.recipe.json`) + assets.
    """
    if layout_of(clip_folder) != "novo":
        return None
    fontes = clip_folder / _settings().naming.clipes["metadados"]
    if not fontes.is_dir():
        return None
    for vdir in sorted((p for p in fontes.iterdir() if p.is_dir()), key=lambda p: p.name):
        saida_path = vdir / "saida.json"
        saida: dict = {}
        if saida_path.is_file():
            try:
                saida = json.loads(saida_path.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                saida = {}
        # Compat: vale o hash guardado OU o recomputado (snapshot traz o encode da época) —
        # assim versão antiga com hash pré-encode continua casando se o encode não mudou,
        # e deixa de casar (re-render permitido) quando o encode mudou.
        candidatos = {str(saida.get("content_hash") or "")}
        cj = spec_path(vdir)
        if cj.is_file():
            try:
                spec_old = read_spec(cj)
            except (OSError, ValueError, SystemExit):
                spec_old = None
            if spec_old is not None:
                rec_name, rec_ver = str(saida.get("recipe") or spec_old.get("recipe") or ""), ""
                rec = read_recipe_snapshot(vdir)
                enc_old = None
                if rec:
                    rec_name, rec_ver = str(rec.get("name") or rec_name), rec.get("version")
                    enc_old = rec.get("encode")
                candidatos.add(content_hash(spec_old, rec_name, rec_ver, asset_digests(spec_old, resolve), enc_old))
        if novo_hash not in candidatos:
            continue
        mp4_disp = ""
        raw = Path(str(saida.get("mp4") or ""))
        if raw.is_file():
            mp4_disp = str(raw)
        if not mp4_disp:
            cands = sorted(vdir.glob("*.mp4")) + sorted(clip_folder.glob(f"*{vdir.name}*.mp4"))
            mp4_disp = str(cands[0]) if cands else str(vdir)
        return vdir.name, mp4_disp
    return None


def limpar_cache_render(campaign_root: Path, dias: int | None = None) -> int:
    """TTL SÓ do cache efêmero de render (`.clippia/cache/render/<clipe>/<v>/`): apaga versões velhas por mtime.

    Varredura barata e tolerante a falha (nunca levanta). Devolve quantas versões foram removidas.
    NUNCA toca `cortes/` nem o cache de MP4s rebaixados.
    """
    try:
        if dias is None:
            dias = int(_settings().paths.cache_render_dias)
        base = interno_dir(campaign_root) / _settings().paths.internas["cache"] / "render"
        if not base.is_dir() or dias < 0:
            return 0
        corte = time.time() - dias * 86400
        removidos = 0
        for clip_d in base.iterdir():
            if not clip_d.is_dir():
                continue
            for v_d in list(clip_d.iterdir()):
                try:
                    if not v_d.is_dir():
                        continue
                    mt = v_d.stat().st_mtime
                    for f in v_d.iterdir():
                        try:
                            mt = max(mt, f.stat().st_mtime)
                        except OSError:
                            pass
                    if mt < corte:
                        shutil.rmtree(v_d, ignore_errors=True)
                        if not v_d.exists():
                            removidos += 1
                except OSError:
                    continue
            try:
                if clip_d.exists() and not any(clip_d.iterdir()):
                    clip_d.rmdir()
            except OSError:
                pass
        return removidos
    except Exception:
        return 0


def next_version(clip_folder: Path, recipe_stem: str) -> str:
    """Letra única por CLIPE (não por receita). Layout novo: a, b, c...; legado: mantém letra por receita para compat.

    Layout novo conta também os diretórios `_fontes/<v>/` existentes: reutilizar letra que já tem
    pasta é proibido (spec persistido sem render ainda não tem mp4/md na raiz).
    """
    layout = layout_of(clip_folder)
    if layout == "novo":
        # Procura todas as versões existentes no clipe (qualquer receita)
        used = set()
        used_v = set()
        for f in clip_folder.glob("*-*.mp4"):
            m = re.fullmatch(r".+-([a-z])\.mp4", f.name)
            if m:
                used.add(m.group(1))
        for f in clip_folder.glob("*-*.md"):
            m = re.fullmatch(r".+-([a-z])\.md", f.name)
            if m:
                used.add(m.group(1))
        fontes = clip_folder / _settings().naming.clipes["metadados"]
        if fontes.is_dir():
            for d in fontes.iterdir():
                if not d.is_dir():
                    continue
                if re.fullmatch(r"[a-z]", d.name):
                    used.add(d.name)
                else:
                    m = re.fullmatch(r"v(\d+)", d.name)
                    if m:
                        used_v.add(int(m.group(1)))
        for ch in "abcdefghijklmnopqrstuvwxyz":
            if ch not in used:
                return ch
        # Fallback: v1, v2...
        n = 1
        while True:
            if n not in used_v and not any(f.name.endswith(f"-v{n}.mp4") or f.name.endswith(f"-v{n}.md") for f in clip_folder.glob("*-v*.mp4")):
                return f"v{n}"
            n += 1

    # Legado: por stem da receita
    used = set()
    for f in clip_folder.glob(f"{recipe_stem}-*.mp4"):
        m = re.fullmatch(rf"{re.escape(recipe_stem)}-([a-z0-9]+)\.mp4", f.name)
        if m:
            used.add(m.group(1))
    for ch in "abcdefghijklmnopqrstuvwxyz":
        if ch not in used:
            return ch
    n = 1
    while True:
        if f"{recipe_stem}-v{n}.mp4" not in [f.name for f in clip_folder.glob(f"{recipe_stem}-v*.mp4")]:
            return f"v{n}"
        n += 1


def safe_title(raw: str) -> str:
    """Título válido no Windows: ≤ 60 chars, sem <>:"/\\|?*, sem ponto/espaço final, reservados (CON, PRN...) -> _"""
    if not raw:
        return ""
    # Remover caracteres proibidos no Windows
    cleaned = re.sub(r'[<>:"|?*]', "", raw)
    # Substituir barra e contrabarra por espaço
    cleaned = cleaned.replace("/", " ").replace("\\", " ")
    # Normalizar espaços
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    # Remover ponto e espaço no final
    cleaned = cleaned.rstrip(". ")
    # Nomes reservados do Windows
    reserved = {"CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
                "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9"}
    upper = cleaned.upper()
    if upper in reserved or any(upper.startswith(r + ".") for r in reserved):
        cleaned = "_" + cleaned + "_"
    # Truncar a 60 chars
    if len(cleaned) > 60:
        cleaned = cleaned[:60].rstrip()
    return cleaned


def folder_name(number: int, title: str) -> str:
    """Formato novo: '{num:03d} {titulo}' (SEM hífen)."""
    t = safe_title(title)
    if not t:
        return f"{number:03d}"
    return f"{number:03d} {t}"


def _broll_candidatos(br: Path | None, sha_key: str, arquivo: str) -> list[Path]:
    """Caminhos-candidatos do original na raiz global: nome do item, `<sha12>-<nome>`
    e o nome puro — o original é a fonte da verdade; o nome do item pode ser o
    legado sem sha12 (manifesto antigo) ou já o global com sha12 (manifesto novo)."""
    if br is None or not arquivo:
        return []
    nome = Path(str(arquivo)).name
    return [br / nome, br / f"{str(sha_key)[:12]}-{nome}"]


def _asset_in_episode(campaign_root: Path, episode: str, sha: str) -> Path | None:
    """Asset do episódio cujo sha1 (chave do manifesto) começa com `sha`.

    Fonte: manifesto (legado mesclado com o global de `.metadata/manifests/`) ->
    items[<sha1>]["file"]. Ordem: original na raiz global de B-roll primeiro
    (fonte da verdade), depois a cópia legada em `episode_assets_dir` (fallback
    de leitura p/ baselines/projetos staged). Fallback: arquivo com o sha no nome
    (legado/migrado). Mais de um sha1 distinto com o mesmo prefixo = ambíguo
    (SystemExit); nenhum = None.
    """
    adir = episode_assets_dir(campaign_root, episode)
    br = broll_para_campanha(campaign_root)
    hits: dict[str, Path] = {}
    for key, item in load_episode_manifest(campaign_root, episode).get("items", {}).items():
        if not str(key).lower().startswith(sha):
            continue
        arq = (item or {}).get("file")
        if not arq:
            continue
        achado = next((p for p in _broll_candidatos(br, str(key), str(arq)) if p.is_file()), None)
        if achado is None and (adir / arq).is_file():
            achado = adir / arq
        if achado is not None:
            hits[str(key)] = achado
    if not hits:
        for base in ([adir] + ([br] if br is not None else [])):
            if base.is_dir():
                for f in sorted(base.glob("*")):
                    if f.is_file() and (f.stem.startswith(sha) or sha in f.name):
                        hits[f.name] = f
                if hits:
                    break
    if len(hits) > 1:
        raise SystemExit(f"asset {sha!r} ambíguo no episódio {episode!r} ({len(hits)} candidatos: "
                         f"{', '.join(sorted(p.name for p in hits.values()))}); use mais caracteres do sha1")
    return next(iter(hits.values()), None)


def _asset_in_biblioteca(biblioteca: Path, sha: str) -> Path | None:
    """Resolve pelo catálogo (path da mídia), nunca devolve o JSON do próprio catálogo."""
    s = _settings()
    index_path = biblioteca / "_catalogo" / "index.json"
    if index_path.is_file():
        try:
            index = json.loads(index_path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            index = {}
        hits = {str(k): v for k, v in (index.get("items") or {}).items() if str(k).lower().startswith(sha)}
        if len(hits) > 1:
            raise SystemExit(f"asset {sha!r} ambíguo no catálogo global; use mais caracteres do sha1")
        if hits:
            raw = str((next(iter(hits.values())) or {}).get("path") or "")
            if raw:
                p = Path(raw)
                candidates = [p] if p.is_absolute() else [s.paths.raiz_saida / p, ASSETS_ROOT / p, biblioteca / p]
                found = next((f for f in candidates if f.is_file() and f.suffix.lower() != ".json"), None)
                if found:
                    return found
    # Raiz global de B-roll: originais `<sha12>-<nome>` na raiz (não recursivo;
    # `.metadata/` nunca é mídia). Vale mesmo quando biblioteca != broll_root.
    br = broll_root()
    if br is not None and br.is_dir():
        for f in sorted(br.glob("*")):
            if (f.is_file() and f.suffix.lower() != ".json"
                    and (f.stem.startswith(sha) or sha in f.name)):
                return f
    # Legado sem catálogo: só mídia cujo nome contém o sha; metadados não são asset reproduzível.
    for f in biblioteca.rglob("*"):
        if (f.is_file() and f.suffix.lower() != ".json" and "_catalogo" not in f.parts
                and (f.stem.startswith(sha) or sha in f.name)):
            return f
    return None


def episodios_globais(campaign_root: Path, br: Path | None = None) -> list[str]:
    """Episódios com manifesto global (`.metadata/manifests/<campanha>-<ep>.json`)
    desta campanha (pasta da campanha). Leitura tolerante: sem broll = []."""
    br = br if br is not None else broll_para_campanha(campaign_root)
    if br is None:
        return []
    man_dir = broll_subdir("manifests", br)
    if man_dir is None or not man_dir.is_dir():
        return []
    pref = slug_broll(Path(campaign_root).name) + "-"
    out: list[str] = []
    for mf in sorted(man_dir.glob("*.json")):
        stem = mf.stem
        if stem.startswith(pref):
            ep = stem[len(pref):]
            if ep and ep not in out:
                out.append(ep)
    return out


def resolve_asset(campaign_root: Path, ref: str, episode: str = "") -> Path:
    """Resolve asset:<sha1[:12]> ou nome simples legado -> caminho real.
    Ordem: episódio atual -> outros episódios da campanha -> biblioteca global (settings/paths.yaml roots.biblioteca).
    """
    s = _settings()
    cortes_root = campaign_root / s.paths.pastas["cortes"]
    assets_root = campaign_root / s.paths.pastas["assets"]

    # asset:<sha1[:12]> (ou sha1 completo): pelo manifesto de cada episódio (assets/<ep>/_manifest/manifesto.json)
    if ref.startswith("asset:"):
        sha = ref[6:].strip().lower()
        if not sha:
            raise SystemExit("asset: sem sha1 (use asset:<sha1[:12]>)")
        # 1) Episódio atual
        if episode:
            found = _asset_in_episode(campaign_root, episode, sha)
            if found:
                return found
        # 2) Outros episódios da campanha (legado + só-globais, sem pasta legada)
        eps_conhecidos: list[str] = []
        if assets_root.is_dir():
            eps_conhecidos += [d.name for d in sorted(assets_root.iterdir()) if d.is_dir()]
        eps_conhecidos += episodios_globais(campaign_root)
        for ep_nome in dict.fromkeys(eps_conhecidos):
            if ep_nome == episode:
                continue
            found = _asset_in_episode(campaign_root, ep_nome, sha)
            if found:
                return found
        # 3) Raiz global de B-roll da campanha (originais `<sha12>-<nome>`).
        br = broll_para_campanha(campaign_root)
        if br is not None:
            found = _asset_in_biblioteca(br, sha)
            if found:
                return found
        # 4) Biblioteca global: o catálogo aponta para a mídia; seu JSON nunca vai ao ffprobe.
        biblioteca = s.paths.biblioteca
        if biblioteca:
            found = _asset_in_biblioteca(biblioteca, sha)
            if found:
                return found
        raise SystemExit(f"asset {sha!r} não encontrado na campanha nem na biblioteca global")

    # Nome simples legado: procurar em assets/ dos clipes (legado)
    for clip_dir in cortes_root.glob("*"):
        if not clip_dir.is_dir():
            continue
        assets_dir = clip_dir / s.naming.clipes["assets"]
        for f in assets_dir.glob("*"):
            if f.is_file() and (f.name == ref or f.stem == ref):
                return f

    # Biblioteca global
    biblioteca = s.paths.biblioteca
    if biblioteca:
        for f in biblioteca.rglob("*"):
            if f.is_file() and f.suffix.lower() != ".json" and (f.name == ref or f.stem == ref):
                return f

    raise SystemExit(f"asset {ref!r} não encontrado")


def scan_clips(campaign_root: Path) -> list[ClipRef]:
    """Varre cortes/ e retorna ClipRefs ordenados por número (ignora pastas sem prefixo numérico com aviso)."""
    s = _settings()
    cortes_root = campaign_root / s.paths.pastas["cortes"]
    if not cortes_root.exists():
        return []

    clips = []
    for d in sorted(cortes_root.iterdir()):
        if not d.is_dir() or d.name.startswith("_"):
            continue  # convenção interna (_arquivo etc.): ignora silenciosamente, sem ruído a cada scan
        layout = layout_of(d)
        if not layout:
            warnings.warn(f"pasta ignorada (sem prefixo numérico): {d.name}", UserWarning, stacklevel=2)
            continue
        clips.append(_from_existing_folder(cortes_root, d))

    clips.sort(key=lambda c: c.number)
    return clips


def iter_clip_folders(campaign_root: Path, layout: str | None = None):
    """Itera pastas de clipes, opcionalmente filtrando por layout ('novo' | 'legado')."""
    s = _settings()
    cortes_root = campaign_root / s.paths.pastas["cortes"]
    if not cortes_root.exists():
        return
    for d in sorted(cortes_root.iterdir()):
        if not d.is_dir() or d.name.startswith("_"):
            continue  # convenção interna (_arquivo etc.): silencioso, como em scan_clips
        l = layout_of(d)
        if layout and l != layout:
            continue
        if not l:
            warnings.warn(f"pasta ignorada (sem prefixo numérico): {d.name}", UserWarning, stacklevel=2)
            continue
        yield _from_existing_folder(cortes_root, d)


def is_valid_clip_ref(ref: str) -> bool:
    """Verifica se a string é uma referência de clipe válida (formato C01, c1, 1, 001, '001 Título', etc.).
    Não verifica se a pasta existe - apenas o formato da string."""
    if not ref or not isinstance(ref, str):
        return False
    v = ref.strip()
    if not v:
        return False
    # Padrões aceitos: C01, c1, 1, 001, "001 Título"
    # Não aceita caminhos com separadores
    if "/" in v or "\\" in v:
        return False
    # Regex para C01, c1, 1, 001, "001 Título"
    if re.fullmatch(r"[Cc]?\d{1,4}(?:\s+.+)?$", v):
        return True
    return False


def parse_clip_number(ref: str) -> int | None:
    """Extrai o número do clipe de uma referência válida. Retorna None se inválido."""
    if not is_valid_clip_ref(ref):
        return None
    m = re.fullmatch(r"[Cc]?(\d{1,4})(?:\s+.+)?$", ref.strip())
    if m:
        return int(m.group(1))
    return None


# --- Novas funções para layout novo (P2) ---

def episode_assets_dir(campaign_root: Path, episode: str) -> Path:
    """Pasta de assets do episódio: <campanha>/assets/<ep>/broll/"""
    s = _settings()
    return campaign_root / s.paths.pastas["assets"] / episode / "broll"


def episode_manifest_dir(campaign_root: Path, episode: str) -> Path:
    """Pasta do manifesto LEGADO do episódio: <campanha>/assets/<ep>/_manifest/.

    Mantido como caminho de LEITURA (fallback p/ baselines e fixtures): a escrita
    nova é o manifesto global em `.metadata/manifests/` (ver `episode_manifest_path`)."""
    s = _settings()
    return campaign_root / s.paths.pastas["assets"] / episode / "_manifest"


def legacy_episode_manifest_path(campaign_root: Path, episode: str) -> Path:
    """`manifesto.json` legado do episódio (somente leitura/fallback)."""
    return episode_manifest_dir(campaign_root, episode) / "manifesto.json"


def global_episode_manifest_path(campaign_root: Path, episode: str,
                                 br: Path | None = None) -> Path | None:
    """Manifesto global do episódio: `.metadata/manifests/<campanha>-<episodio>.json`
    (campanha = nome da pasta da campanha). None quando o broll está inativo p/ ela."""
    br = br if br is not None else broll_para_campanha(campaign_root)
    if br is None:
        return None
    man_dir = broll_subdir("manifests", br)
    if man_dir is None:
        return None
    nome = f"{slug_broll(Path(campaign_root).name)}-{slug_broll(episode)}.json"
    return man_dir / nome


def episode_manifest_path(campaign_root: Path, episode: str) -> Path:
    """Caminho PRIMÁRIO (escrita) do manifesto do episódio: o global quando o
    broll está ativo para a campanha, senão o legado (fixtures/testes isolados)."""
    p = global_episode_manifest_path(campaign_root, episode)
    return p if p is not None else legacy_episode_manifest_path(campaign_root, episode)


def asset_file_name(slug: str, video_id: str, start_s: float, ext: str) -> str:
    """Nome do arquivo de asset: <slug>-<id>-<t0>s.<ext>"""
    return f"{slug}-{video_id}-{start_s:g}s{ext}"


def _le_manifesto_normalizado(path: Path | None) -> dict | None:
    if path is None or not Path(path).is_file():
        return None
    from core import asset_schema as AS
    try:
        return AS.normalize_episode_manifest(json.loads(Path(path).read_text(encoding="utf-8-sig")))
    except (OSError, ValueError):
        return None


def load_episode_manifest(campaign_root: Path, episode: str) -> dict:
    """Carrega o manifesto do episódio normalizado (episode-assets/2), MESCLANDO
    legado (`assets/<ep>/_manifest/manifesto.json`, fallback de leitura) com o
    global (`.metadata/manifests/<campanha>-<ep>.json`) quando o broll está ativo:
    item do global vence por sha1, `used_in` é a união (legado primeiro) e nenhum
    item dos dois lados se perde. Sem nenhum dos dois: manifesto vazio do episódio."""
    from core import asset_schema as AS
    legado = _le_manifesto_normalizado(legacy_episode_manifest_path(campaign_root, episode))
    glob = _le_manifesto_normalizado(global_episode_manifest_path(campaign_root, episode))
    if glob is None:
        return legado if legado is not None else {"schema": AS.EPISODE_ASSETS, "episode": episode, "items": {}}
    if legado is None:
        return glob
    items: dict = dict(legado.get("items") or {})
    for sha, it in (glob.get("items") or {}).items():
        if sha in items:
            fundido = {**(items[sha] or {}), **(it or {})}
            union = list((items[sha] or {}).get("used_in") or [])
            for ref in (it or {}).get("used_in") or []:
                if ref not in union:
                    union.append(ref)
            fundido["used_in"] = union
            items[sha] = fundido
        else:
            items[sha] = it
    out = {"schema": AS.EPISODE_ASSETS,
           "episode": glob.get("episode") or legado.get("episode") or episode,
           "updated": max(str(glob.get("updated") or ""), str(legado.get("updated") or "")),
           "items": items}
    camp = glob.get("campaign") or legado.get("campaign")
    if camp:
        out["campaign"] = camp
    return out


def save_episode_manifest(campaign_root: Path, episode: str, manifest: dict) -> None:
    """Salva o manifesto do episódio em episode-assets/2 (chaves em inglês).

    Escrita SOMENTE no caminho primário (`episode_manifest_path`): o global
    `.metadata/manifests/<campanha>-<ep>.json` quando o broll está ativo para a
    campanha (carimbando `campaign` = caminho relativo à raiz de saída quando
    possível, senão o nome da pasta); o legado apenas nas fixtures isoladas
    (broll inativo). Carimba `updated` (agora): o `load_index` do catálogo
    compara o `updated` do índice com o das fontes e trata fonte mais nova como
    stale (fallback visível)."""
    from core.atomicio import write_json
    from core import asset_schema as AS
    manifest = {**(manifest or {}), "updated": datetime.now().isoformat(timespec="seconds")}
    manifest_path = episode_manifest_path(campaign_root, episode)
    if manifest_path.parent.name == "manifests":
        if not manifest.get("campaign"):
            camp = Path(campaign_root).name
            try:
                s = _settings()
                alvo = Path(campaign_root).resolve()
                for r in (s.paths.raiz_saida, s.paths.raiz_legado):
                    if alvo.is_relative_to(Path(r).resolve()):
                        camp = alvo.relative_to(Path(r).resolve()).as_posix()
                        break
            except (OSError, RuntimeError, ValueError, AttributeError):
                pass
            manifest = {**manifest, "campaign": camp}
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(manifest_path, AS.normalize_episode_manifest(manifest), indent=1)


def register_asset_use(campaign_root: Path, episode: str, asset_sha1: str, clip_ref: str) -> None:
    """Registra que um asset foi usado em um clipe (atualiza used_in no manifesto)."""
    manifest = load_episode_manifest(campaign_root, episode)
    if asset_sha1 not in manifest["items"]:
        manifest["items"][asset_sha1] = {"sha1": asset_sha1, "used_in": []}
    if clip_ref not in manifest["items"][asset_sha1]["used_in"]:
        manifest["items"][asset_sha1]["used_in"].append(clip_ref)
    save_episode_manifest(campaign_root, episode, manifest)


def find_asset_by_sha1(campaign_root: Path, sha1: str, episode: str = "") -> Path | None:
    """Procura asset por SHA1: episódio atual -> outros episódios -> biblioteca global.
    
    O nome do arquivo usa apenas os primeiros 12 chars do SHA1 (formato: slug-<sha1[:12]>-t0s.ext).
    """
    s = _settings()
    assets_root = campaign_root / s.paths.pastas["assets"]
    sha1_short = sha1[:12]  # Nomes de arquivo usam apenas 12 chars

    # 0) Manifesto dos episódios (episódio atual primeiro): o arquivo baixado não leva o sha no nome
    eps = ([episode] if episode else []) + ([d.name for d in sorted(assets_root.iterdir())
                                             if d.is_dir() and d.name != episode] if assets_root.is_dir() else []) \
        + [e for e in episodios_globais(campaign_root) if e != episode]
    for ep in eps:
        found = _asset_in_episode(campaign_root, ep, sha1.lower())
        if found:
            return found

    # 1) Episódio atual
    if episode:
        for f in (assets_root / episode).rglob("*"):
            if f.is_file() and (sha1_short in f.name or f.stem.startswith(sha1_short)):
                return f

    # 2) Outros episódios
    for ep_dir in assets_root.iterdir():
        if not ep_dir.is_dir() or ep_dir.name == episode:
            continue
        for f in ep_dir.rglob("*"):
            if f.is_file() and (sha1_short in f.name or f.stem.startswith(sha1_short)):
                return f

    # 3) Raiz global de B-roll (original `<sha12>-<nome>`)
    br = broll_para_campanha(campaign_root)
    if br is not None and br.is_dir():
        for f in sorted(br.glob("*")):
            if f.is_file() and f.suffix.lower() != ".json" and (sha1_short in f.name or f.stem.startswith(sha1_short)):
                return f

    # 4) Biblioteca global
    biblioteca = s.paths.biblioteca
    if biblioteca:
        for f in biblioteca.rglob("*"):
            if f.is_file() and (sha1_short in f.name or f.stem.startswith(sha1_short)):
                return f

    return None


# ──────────────────────────────────────────────────────────────────────────────
# Helpers para migração (P3)
# ──────────────────────────────────────────────────────────────────────────────

def parse_legacy_clip_ref(campaign_root: Path, ref: str) -> ClipRef | None:
    """Tenta resolver uma referência como pasta legada (C##).

    Returns ClipRef se encontrar pasta legada correspondente, None caso contrário.
    Não levanta erro - usado para verificação.
    """
    s = _settings()
    cortes_root = campaign_root / s.paths.pastas["cortes"]

    # Tenta como número simples
    m = re.fullmatch(r"[Cc]?(\d{1,4})", ref.strip())
    if m:
        number = int(m.group(1))
        for d in cortes_root.iterdir():
            if not d.is_dir():
                continue
            if re.fullmatch(rf"^C{number:02d}$", d.name, re.IGNORECASE):
                return _from_existing_folder(cortes_root, d)
    return None


def build_new_clip_path(campaign_root: Path, number: int, title: str) -> Path:
    """Constrói o caminho da pasta nova para um clipe (NNN Título)."""
    s = _settings()
    cortes_root = campaign_root / s.paths.pastas["cortes"]
    folder_name_ = folder_name(number, title)
    return cortes_root / folder_name_


def legacy_clip_files(clip_folder: Path) -> list[Path]:
    """Lista todos os arquivos de um clipe legado (recursivo, ignora pastas ocultas)."""
    files = []
    for f in clip_folder.rglob("*"):
        if f.is_file() and not any(part.startswith(".") for part in f.relative_to(clip_folder).parts):
            files.append(f)
    return sorted(files)


def new_clip_version_dir(clip_folder: Path, version: str) -> Path:
    """Pasta _fontes/<v>/ para layout novo."""
    s = _settings()
    metadados = s.naming.clipes["metadados"]
    return clip_folder / metadados / version


def migrate_legacy_to_new_paths(
    legacy_folder: Path,
    new_folder: Path,
    file_mapping: dict[str, str],  # rel_legacy -> rel_new
) -> dict[str, Path]:
    """Gera mapeamento de caminhos absolutos: src_absoluto -> dst_absoluto."""
    mapping = {}
    for rel_legacy, rel_new in file_mapping.items():
        src = legacy_folder / rel_legacy
        dst = new_folder / rel_new
        mapping[str(src)] = dst
    return mapping