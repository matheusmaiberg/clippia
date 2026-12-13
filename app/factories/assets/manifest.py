"""Biblioteca de elementos (músicas, sons, GIFs, imagens): pastas legíveis no PC + manifesto por conteúdo.

Layout local (livre para o usuário reorganizar):  content/assets/<pasta>/<categoria>/<arquivo>, com as pastas
`imagens/ sons/ musicas/ gifs/` legadas; no manifesto v2 (`assets/2`, chaves em inglês — ver `schema.py`) o tipo é
`image | sfx | music | gif`. Identidade = sha1 do conteúdo. Mover ou renomear arquivo não perde metadados; o `scan`
reencontra pelo hash. A chave futura no S3 é DERIVADA (`s3_key`), então subir para a nuvem não exige renomear nada:
    <pasta>/<sha1[:2]>/<sha1><ext>      +  manifesto.json na raiz do prefixo.

`_entrada/` é a caixa de entrada: o scan só avisa o que está lá; o item entra no manifesto depois de movido
para uma pasta de tipo.

Cada item carrega proveniência (license e ai_generated) porque a campanha proíbe vídeo gerado por IA.
`unknown`/None bloqueia o uso em clipe até alguém classificar (ver `usable`). Manifestos v1 (chaves em
português) ainda são lidos — `schema.normalize_item` converte na carga.
"""
from __future__ import annotations

import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from core.atomicio import read_json, write_json
from core.hashing import sha1_file
from . import meta as imgmeta
from . import schema as S

# pasta legada no disco -> tipo v2 no manifesto
FOLDERS: dict[str, set[str]] = {
    "musicas": {".mp3", ".wav", ".m4a", ".ogg", ".flac"},
    "sons": {".mp3", ".wav", ".m4a", ".ogg", ".flac"},
    "gifs": {".gif", ".webm", ".mp4"},
    "imagens": {".png", ".jpg", ".jpeg", ".webp"},
}
TYPES = FOLDERS  # apelido legado
LICENCAS = ("own", "free", "licensed", "campaign", "unknown")
INBOX = "_entrada"
MANIFEST = "manifesto.json"


def s3_key(folder: str, sha1: str, ext: str) -> str:
    return f"{folder}/{sha1[:2]}/{sha1}{ext}"


def probe(path: Path) -> dict[str, Any]:
    """Duração e dimensões via ffprobe; vazio se não houver ffprobe ou o arquivo não abrir."""
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
                           capture_output=True, text=True, timeout=30, encoding="utf-8")
        d = json.loads(r.stdout or "{}")
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return {}
    out: dict[str, Any] = {}
    dur = d.get("format", {}).get("duration")
    if dur and float(dur) > 0:
        out["duration_s"] = round(float(dur), 3)
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), None)
    if v and v.get("width"):
        out["width"], out["height"] = v["width"], v["height"]
    return out


def load(root: Path) -> dict[str, dict]:
    """Itens do manifesto normalizados para assets/2 (v1 é convertido aqui)."""
    f = root / MANIFEST
    if not f.exists():
        return {}
    raw = read_json(f)
    return {sha: S.normalize_item(it) for sha, it in (raw.get("items") or raw.get("itens") or {}).items()}


def save(root: Path, itens: dict[str, dict]) -> None:
    write_json(root / MANIFEST, {"schema": S.ASSETS, "updated": datetime.now().isoformat(timespec="seconds"),
                                 "items": {sha: S.normalize_item(it) for sha, it in itens.items()}}, indent=1)


def scan(root: Path, do_probe: bool = True) -> dict[str, Any]:
    """Atualiza o manifesto: novos arquivos, arquivos movidos, ausentes, duplicados. Nunca apaga item nem arquivo."""
    itens = load(root)
    by_path = {it["path"]: k for k, it in itens.items() if not it.get("missing")}
    seen: dict[str, str] = {}
    rep = {"novos": [], "movidos": [], "duplicados": [], "ausentes": [], "ignorados": [], "na_entrada": [], "total": 0}
    rep["na_entrada"] = [f.relative_to(root).as_posix() for f in sorted((root / INBOX).rglob("*")) if f.is_file()]
    for folder, exts in FOLDERS.items():
        for f in sorted((root / folder).rglob("*")):
            if not f.is_file():
                continue
            rel = f.relative_to(root).as_posix()
            if any(part.startswith("_") for part in Path(rel).parts[1:]):
                continue           # pastas _x (ex.: _preview) não entram no manifesto
            if f.name.endswith(".meta.json"):
                continue                           # manifesto visual da imagem (ver meta.py)
            if f.suffix.lower() not in exts:
                rep["ignorados"].append(rel)
                continue
            st = f.stat()
            old = itens.get(by_path.get(rel, ""), None)
            if old and old.get("bytes") == st.st_size and old.get("mtime_ns") == st.st_mtime_ns:
                sha = old["id"]                      # sem rehash: tamanho+mtime iguais
            else:
                sha = sha1_file(f)
            if sha in seen:
                rep["duplicados"].append((rel, seen[sha]))
                continue
            seen[sha] = rel
            parts = Path(rel).parts[1:-1]
            it = itens.get(sha)
            if it is None:
                it = {"id": sha, "type": S.TYPE.get(folder, folder), "tags": list(parts), "license": "unknown", "ai_generated": None,
                      "source": "", "notes": "", "added": datetime.now().isoformat(timespec="seconds")}
                if do_probe:
                    it.update(probe(f))
                rep["novos"].append(rel)
            elif it.get("path") != rel:
                rep["movidos"].append((it.get("path"), rel))
                it["tags"] = sorted(set(it.get("tags", [])) | set(parts))
            it.update({"path": rel, "name": f.name, "ext": f.suffix.lower(), "bytes": st.st_size, "mtime_ns": st.st_mtime_ns,
                       "s3_key": s3_key(folder, sha, f.suffix.lower()), "missing": False})
            sc = imgmeta.load(f) if S.type_of(it) == "image" else None
            if sc:                                   # o manifesto visual da imagem é a fonte de license/tags
                d = sc.get("defaults", {})
                if it.get("license") == "unknown" and d.get("license"):
                    it["license"] = d["license"]
                if it.get("ai_generated") is None and "ai_generated" in d:
                    it["ai_generated"] = d["ai_generated"]
                if not it.get("source") and sc.get("source"):
                    it["source"] = sc["source"].get("page", "")
                v = sc.get("visual")
                if v and not imgmeta.validate_visual(v):
                    it["tags"] = sorted(set(it.get("tags", [])) | set(v["tags"]))
            itens[sha] = it
    for sha, it in itens.items():
        if sha not in seen and not it.get("missing"):
            it["missing"] = True
            rep["ausentes"].append(it["path"])
    rep["total"] = sum(not it.get("missing") for it in itens.values())
    save(root, itens)
    return rep


def usable(it: dict) -> list[str]:
    """Motivos pelos quais o item NÃO pode entrar em clipe; lista vazia = liberado. Aceita item v1 ou v2."""
    it = S.normalize_item(it)
    why = []
    if it.get("missing"):
        why.append("arquivo ausente")
    if it.get("license") in (None, "unknown"):
        why.append("licença desconhecida")
    if it.get("ai_generated") is not False:
        why.append("não confirmado como não-IA" if it.get("ai_generated") is None else "gerado por IA (proibido)")
    return why


# --- P2: assets-index e assets-scan para sons ---

def scan_media_use_sounds(media_use_root: Path) -> list[dict]:
    """Importa sons do media-use (19 sons do Pixabay) para a biblioteca global.
    Retorna lista de itens para adicionar ao manifesto.
    Cada item: fonte=media-use/Pixabay, licenca=livre, ia_gerado=null (até revisão manual)."""
    from core.hashing import sha1_file
    from core.atomicio import read_json
    
    manifest_path = media_use_root / "audio" / "assets" / "sfx" / "manifest.json"
    if not manifest_path.exists():
        raise SystemExit(f"manifesto do media-use não encontrado: {manifest_path}")
    
    media_manifest = read_json(manifest_path)
    sounds = media_manifest.get("sounds", [])
    
    items = []
    for s in sounds:
        # Encontrar o arquivo real
        rel_path = s.get("path", "")
        if not rel_path:
            continue
        abs_path = media_use_root / rel_path
        if not abs_path.exists():
            # Tentar caminho relativo ao manifest.json
            abs_path = manifest_path.parent / rel_path
        if not abs_path.exists():
            print(f"  aviso: arquivo não encontrado: {rel_path}")
            continue
        
        sha1 = sha1_file(abs_path)
        items.append({
            "id": sha1,
            "type": "sfx",
            "tags": ["media-use", "pixabay", s.get("name", "")],
            "license": "free",
            "ai_generated": None,  # bloqueia até revisão manual via assets-check
            "source": "media-use/Pixabay",
            "notes": s.get("description", ""),
            "added": datetime.now().isoformat(timespec="seconds"),
            "path": f"sons/media-use/{abs_path.name}",
            "name": abs_path.name,
            "ext": abs_path.suffix.lower(),
            "bytes": abs_path.stat().st_size,
            "mtime_ns": abs_path.stat().st_mtime_ns,
            "s3_key": s3_key("sons", sha1, abs_path.suffix.lower()),
            "missing": False,
        })
    return items


def scan_synthesized_sounds(sfx_bus_module) -> list[dict]:
    """Importa sons sintetizados do sfx_bus.LIB/DB para a biblioteca global.
    Cada item: synth:<nome>, licenca=propria, ia_gerado=false."""
    from core.hashing import sha1_file
    from pathlib import Path
    import tempfile
    
    # O sfx_bus já tem a função synth_library que gera os arquivos
    # Vamos usar um diretório temporário para gerar e calcular SHA1
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        lib = sfx_bus_module.synth_library(tmp_path)
        
        items = []
        for name, f in lib.items():
            sha1 = sha1_file(f)
            items.append({
                "id": sha1,
                "type": "sfx",
                "tags": ["sintetizado", "ffmpeg", name],
                "license": "own",
                "ai_generated": False,
                "source": f"synth:{name}",
                "notes": f"Som sintetizado via ffmpeg lavfi: {sfx_bus_module.LIB[name]}",
                "added": datetime.now().isoformat(timespec="seconds"),
                "path": f"sons/sintetizados/{name}.wav",
                "name": f"{name}.wav",
                "ext": ".wav",
                "bytes": f.stat().st_size,
                "mtime_ns": f.stat().st_mtime_ns,
                "s3_key": s3_key("sons", sha1, ".wav"),
                "missing": False,
            })
        return items


def assets_index(campaign_root: Path) -> dict:
    """Gera/atualiza manifesto.json por episódio em assets/<ep>/_manifest/manifesto.json
    e lista duplicatas por sha1 (mesmo arquivo em episódios diferentes)."""
    from core.settings import load as settings
    from core.cliplayout import episode_manifest_dir
    
    s = settings()
    assets_root = campaign_root / s.paths.pastas["assets"]
    if not assets_root.exists():
        return {"episodios": {}, "duplicatas": []}
    
    # Coletar todos os assets por SHA1
    sha1_to_eps = {}
    episodios = {}
    
    for ep_dir in assets_root.iterdir():
        if not ep_dir.is_dir():
            continue
        episode = ep_dir.name
        manifest_dir = episode_manifest_dir(campaign_root, episode)
        manifest_path = manifest_dir / "manifesto.json"
        
        if manifest_path.exists():
            import json
            manifest = S.normalize_episode_manifest(json.loads(manifest_path.read_text(encoding="utf-8")))
        else:
            manifest = {"schema": S.EPISODE_ASSETS, "episode": episode, "items": {}}

        # Indexar por SHA1
        for sha1, item in manifest.get("items", {}).items():
            if sha1 not in sha1_to_eps:
                sha1_to_eps[sha1] = []
            sha1_to_eps[sha1].append(episode)
        
        episodios[episode] = manifest
    
    # Encontrar duplicatas
    duplicatas = []
    for sha1, eps in sha1_to_eps.items():
        if len(eps) > 1:
            duplicatas.append({"sha1": sha1, "episodios": eps})
    
    return {"episodios": episodios, "duplicatas": duplicatas}
