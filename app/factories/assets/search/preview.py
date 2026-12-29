"""Preview por folha de candidato externo (clip.cafe): frames baratos -> veredito de visao.

Nasce o corte ANTES do download final: 4 frames em 0/25/50/75% (do mp4Url, que aceita
seek — spike S1/S2) + poster, enfileirados como `cheat.jpg` no padrao do garimpo.
A visao julga conceito/texto/logo e escolhe a janela de 4-6 s. Preview reprovado por
texto/logo grava `excluido` na denylist (mesmo `index.jsonl`) e apaga a pasta.
Preview NAO aprova: a folha do asset baixado continua sendo o portao final.
"""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from core.atomicio import write_text
from .candidates import Candidate

PROMPT_ID = "asset_preview_verdict"


@dataclass
class Verdict:
    blocked: bool = False
    motivo: str = ""
    best_window: tuple[float, float] | None = None
    concept_visible: bool = False
    text_in_image: list | None = None
    logo_visible: bool = False
    sensitive: str = ""
    raw: dict | None = None
    sheet: Path | None = None


def _clamp_window(window, duration_s) -> tuple[float, float]:
    """Janela 4-6 s clampada nas bordas do clipe; clipe curto (<6 s) -> clipe inteiro."""
    try:
        a, b = float(window[0]), float(window[1])
    except Exception:
        a, b = 0.0, 5.0
    dur = float(duration_s) if duration_s else None
    if dur is None or dur <= 0:
        return (max(0.0, a), max(b, a + 4.0))
    if dur <= 6.0:
        return (0.0, dur)
    a = min(max(0.0, a), dur - 4.0)
    if b > dur:                    # janela estourou a borda: ancora no fim
        b = dur
        a = max(0.0, b - 6.0)
    elif b - a > 6.0:
        b = a + 6.0
    if b - a < 4.0:
        b = min(dur, a + 4.0)
    return (round(a, 2), round(b, 2))


def _tile_stamp(dur_s: float, pct: int) -> str:
    """Timestamp hh:mm:ss.mmm do tile (mesmo padrao de asset.sheet: drawtext pts:hms)."""
    t = dur_s * pct / 100.0 if dur_s else 0.0
    h = int(t // 3600); m = int((t % 3600) // 60); s = t % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}"


def _fonte_drawtext() -> str | None:
    for cand in (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf"):
        if Path(cand).is_file():
            return cand.replace("\\", "/")
    return None


def _sheet_cmds(candidate: Candidate, pasta: Path) -> list[list[str]]:
    """Comandos ffmpeg de 1 frame cada, com timestamp queimado por tile (create/subprocess injetavel)."""
    url = candidate.media_url or candidate.hls_url
    cmds = []
    dur = float(candidate.duration_s or 0)
    fonte = _fonte_drawtext()
    for i, pct in enumerate((0, 25, 50, 75)):
        ss = dur * pct / 100.0 if dur else 0.0
        tile = pasta / f"tile-{i}.jpg"
        vf = "scale=-2:400"
        if fonte:
            vf += (rf",drawtext=fontfile='{fonte.replace(':', r'\:')}':text='{_tile_stamp(dur, pct)}'"
                   f":x=6:y=6:fontsize=28:fontcolor=yellow:box=1:boxcolor=black@0.6")
        cmds.append(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{ss:g}", "-i", url,
                     "-frames:v", "1", "-vf", vf, "-q:v", "5", str(tile)])
    return cmds


def _montar_sheet(pasta: Path, runner: Callable) -> Path | None:
    tiles = sorted(pasta.glob("tile-*.jpg"))
    if not tiles:
        return None
    cheat = pasta / "cheat.jpg"
    if len(tiles) == 1:
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(tiles[0]),
               "-vf", "scale=1000:-2", "-frames:v", "1", "-q:v", "3", str(cheat)]
    else:
        # Tile vertical (9:16): mesma grade do cheat sb0 -- `vstack` de tiles
        # altos vira tira ilegivel; horizontal/desconhecido segue o legado abaixo.
        from ..preview import _colunas_grade, _dimensoes_imagem, _montar_grade
        dimensoes = _dimensoes_imagem(tiles[0])
        if dimensoes and dimensoes[0] < dimensoes[1]:
            cols = _colunas_grade(len(tiles), *dimensoes)
            if cols > 1 and _montar_grade(tiles, cheat, runner, cols):
                return cheat          # grade falhou: cai no vstack legado abaixo
        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        for t in tiles:
            cmd += ["-i", str(t)]
        filtros = ";".join(f"[{i}:v]scale=720:-2[v{i}]" for i in range(len(tiles)))
        cmd += ["-filter_complex",
                f"{filtros};{''.join(f'[v{i}]' for i in range(len(tiles)))}vstack=inputs={len(tiles)}[out]",
                "-map", "[out]", "-frames:v", "1", "-q:v", "3", str(cheat)]
    r = runner(cmd, capture_output=True, text=True, timeout=120)
    return cheat if (r.returncode == 0 and cheat.exists()) else None


def default_verdict(sheet: Path, conceito: str) -> tuple[dict | None, str | None]:
    """Folha -> (veredito bruto, erro) via visao NVIDIA (prompt asset_preview_verdict),
    com UMA troca pro modelo backup quando o padrao volta 503 de screening (mesma regra
    do describe_image_with_fallback)."""
    from core import prompt_store
    from .. import describe as assets_describe
    prompt = prompt_store.load(PROMPT_ID)
    client, _cat, _chave = assets_describe.make_client(assets_describe.DEFAULT_MODEL)

    def _call(model: str):
        return client.complete(
            model=model,
            prompt_id=f"{prompt.id}_v{prompt.version}", prompt_sha1=prompt.sha1,
            system="", user=prompt.render(CONCEPT=conceito, FILE_NAME=sheet.name),
            params={"temperature": 0.1}, images=[sheet.read_bytes()], use_cache=True)

    try:
        res = _call(assets_describe.DEFAULT_MODEL)
    except Exception as e:
        if not assets_describe._eh_503_screening(e):
            raise
        try:
            from core import log as clog
            clog.warn(f"preview: fallback {assets_describe.BACKUP_MODEL} apos 503 de "
                      f"{assets_describe.DEFAULT_MODEL}", model=assets_describe.BACKUP_MODEL,
                      principal=assets_describe.DEFAULT_MODEL)
        except Exception:
            pass
        res = _call(assets_describe.BACKUP_MODEL)
    try:
        from core.llm_client import parse_json_loose
        d = parse_json_loose(res.text or "")
    except Exception:
        return None, f"resposta sem JSON valido: {str(getattr(res, 'text', ''))[:120]!r}"
    return d if isinstance(d, dict) else None, None


def _root(br_root: Path | None) -> Path:
    """Raiz de research-previews de UMA fonte so (busca, preview e download leem daqui).

    br_root explicito (fixture) manda; sem ele, a raiz real do broll. Nao passa por
    preview.preview_dir(br): com BROLL_ROOT no ambiente ele ignora `br` e devolveria
    a raiz real mesmo p/ uma fixture tmp (denylist vazando entre testes e producao)."""
    if br_root is not None:
        if br_root.name == "research-previews":
            return br_root
        if (br_root / ".metadata").exists():
            return br_root / ".metadata" / "research-previews"
        return br_root / "research-previews"
    from core.paths import broll_root as _broll_root
    br = _broll_root()
    if br is None:
        raise SystemExit("broll inativo (roots.broll vazio e BROLL_ROOT ausente); "
                         "research-previews exige a raiz global de B-roll configurada")
    return Path(br) / ".metadata" / "research-previews"


def _denylist(root: Path, cand: Candidate, conceito: str, motivo: str) -> None:
    """Append da linha `excluido` (a ultima linha vence; indice e append-only no garimpo)."""
    entry = {"video_id": cand.ref, "url": cand.page_url, "titulo": cand.title,
             "conceito": conceito or "", "veredito": "excluido", "motivo": motivo,
             "asset_sha12": None, "baixado_em": datetime.now().isoformat(timespec="seconds"),
             "source": cand.provider}
    root.mkdir(parents=True, exist_ok=True)
    idx = root / "index.jsonl"
    ordem = ("video_id", "url", "titulo", "conceito", "veredito", "motivo", "asset_sha12", "baixado_em", "source")
    linha = json.dumps({k: entry.get(k) for k in ordem}, ensure_ascii=False)
    write_text(idx, (idx.read_text(encoding="utf-8") if idx.exists() else "") + linha + "\n")


def _index_entry(root: Path, vid: str) -> dict | None:
    """Ultima linha do indice p/ `vid` (regra do garimpo), lida DIRETAMENTE de `root`.

    Nao usa preview.buscar: ele resolve via preview_dir(br), que com BROLL_ROOT no
    ambiente ignora `br` e leria a biblioteca real (vazaria entre testes/smoke)."""
    idx = root / "index.jsonl"
    if not idx.is_file():
        return None
    achado = None
    for linha in idx.read_text(encoding="utf-8-sig").splitlines():
        if not linha.strip():
            continue
        try:
            e = json.loads(linha)
        except Exception:
            continue
        if str(e.get("video_id") or "") == vid:
            achado = e
    return achado


def _is_excluded(root: Path, cand: Candidate) -> tuple[bool, str]:
    """Denylist antes da rede: ultima linha vence (regras do garimpo)."""
    entry = _index_entry(root, cand.ref)
    if entry is not None and entry.get("veredito") == "excluido":
        return True, str(entry.get("motivo") or "sem motivo registrado")
    return False, ""


def _verdict_cache(pasta: Path, conceito: str, candidate: Candidate) -> Verdict | None:
    """Veredito cacheado valido p/ este candidato+conceito (folha presente)."""
    vp = pasta / "verdict.json"
    if not vp.is_file() or not (pasta / "cheat.jpg").is_file():
        return None
    try:
        bruto = json.loads(vp.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(bruto, dict) or str(bruto.get("_concept") or "") != conceito:
        return None
    v = Verdict(
        concept_visible=bool(bruto.get("concept_visible")),
        text_in_image=[str(t) for t in (bruto.get("text_in_image") or [])],
        logo_visible=bool(bruto.get("logo_visible")),
        sensitive=str(bruto.get("sensitive") or ""),
        raw={k: val for k, val in bruto.items() if k != "_concept"},
        sheet=pasta / "cheat.jpg",
    )
    v.best_window = _clamp_window(bruto.get("best_window") or (0.0, 5.0), candidate.duration_s)
    if v.text_in_image:
        v.blocked, v.motivo = True, f"texto queimado no preview: {v.text_in_image[0]!r}"
    elif v.logo_visible:
        v.blocked, v.motivo = True, "logo/marca visivel no preview"
    elif not v.concept_visible:
        v.blocked, v.motivo = True, f"conceito nao visivel no preview: {conceito!r}"
    return v


def preview_candidate(candidate: Candidate, conceito: str, *, br_root: Path | None = None,
                      runner: Callable = subprocess.run, describer: Callable | None = None,
                      anchor_window=None) -> Verdict:
    """Gera a folha barata e julga. Texto/logo -> denylist; conceito invisivel so aborta
    este download (sem denylist permanente: o conceito e relativo a este slot)."""
    if not conceito or not str(conceito).strip():
        raise SystemExit("preview: conceito vazio — passe --concept (ou a query da busca)")
    root = _root(br_root)
    # Denylist antes de qualquer rede (critério de aceite: excluido nem gera preview).
    excl, motivo_excl = _is_excluded(root, candidate)
    if excl:
        raise SystemExit(f"preview {candidate.ref}: candidato na denylist (excluido: {motivo_excl}); "
                         "nada gerado/baixado")
    pasta = root / f"{candidate.provider}-{candidate.id}"
    # Cache por candidato+conceito: re-baixar o mesmo candidato nao paga frames+visao de novo.
    cached = _verdict_cache(pasta, conceito, candidate)
    if cached is not None:
        return cached
    pasta.mkdir(parents=True, exist_ok=True)
    ok = True
    for cmd in _sheet_cmds(candidate, pasta):
        r = runner(cmd, capture_output=True, text=True, timeout=30)
        ok = ok and r.returncode == 0
        if r.returncode != 0:
            break
    sheet = _montar_sheet(pasta, runner) if ok else None
    if sheet is None:
        raise SystemExit(f"preview {candidate.ref}: nao consegui gerar a folha barata "
                         f"(midia inacessivel?); nada baixado")
    fn = describer or default_verdict
    try:
        bruto, erro = fn(sheet, conceito)
    except SystemExit:
        raise
    except Exception as e:                     # visão fora (503 screening/rede): nomeado, nada baixado
        raise SystemExit(f"preview {candidate.ref}: visao falhou ({e}); nada baixado "
                         f"(folha em {sheet})") from e
    if erro or not isinstance(bruto, dict):
        raise SystemExit(f"preview {candidate.ref}: visao nao devolveu veredito ({erro}); nada baixado")
    v = Verdict(
        concept_visible=bool(bruto.get("concept_visible")),
        text_in_image=[str(t) for t in (bruto.get("text_in_image") or [])],
        logo_visible=bool(bruto.get("logo_visible")),
        sensitive=str(bruto.get("sensitive") or ""),
        raw=bruto, sheet=sheet,
    )
    v.best_window = _clamp_window(bruto.get("best_window") or (0.0, 5.0), candidate.duration_s)
    # Ancora de fala (hit dialog) e a janela preferida quando o veredito nao bloqueia:
    # a fala e o sinal mais forte de onde o momento acontece (PRD §8.5.2).
    if anchor_window is not None and not v.text_in_image and not v.logo_visible:
        try:
            aa, bb = float(anchor_window[0]), float(anchor_window[1])
            if bb > aa:
                v.best_window = _clamp_window((aa, bb), candidate.duration_s)
        except Exception:
            pass
    if v.text_in_image:
        v.blocked, v.motivo = True, f"texto queimado no preview: {v.text_in_image[0]!r}"
    elif v.logo_visible:
        v.blocked, v.motivo = True, "logo/marca visivel no preview"
    elif not v.concept_visible:
        # Conceito invisivel NESTE download/conceito: aborta so este, sem denylist
        # permanente (o candidato pode servir p/ outro conceito).
        v.blocked, v.motivo = True, f"conceito nao visivel no preview: {conceito!r}"
    # veredito bruto p/ auditoria + cache (mesma pasta; escrita atomica via write_text)
    gravavel = dict(bruto)
    gravavel["_concept"] = conceito
    write_text(pasta / "verdict.json", json.dumps(gravavel, ensure_ascii=False, indent=1))
    if v.text_in_image or v.logo_visible:
        # Texto/logo: denylist permanente do candidato (garimpo) + pasta apagada.
        _denylist(root, candidate, conceito, v.motivo)
        import shutil
        shutil.rmtree(pasta, ignore_errors=True)
    return v
