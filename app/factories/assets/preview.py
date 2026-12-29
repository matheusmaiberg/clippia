"""Passo 0 do garimpo de B-roll (skill clippia, referencias/garimpo-broll.md):
cache de previews em `<broll>/.metadata/research-previews/` (fonte unica
`core.paths.broll_subdir`, raiz `roots.broll`/`BROLL_ROOT`).

Estrutura: `index.jsonl` (1 linha/ID: video_id,url,titulo,conceito,veredito,
motivo,asset_sha12,baixado_em) + `<video_id>/{thumb.jpg,storyboard.webp,cheat.jpg}`.
O video NUNCA e baixado aqui: so thumb (maxresdefault->hqdefault) e storyboard
sb0 (yt-dlp `-f sb0`; o sb0 real vem como .mhtml com fragmentos image/webp
embutidos, extraidos para storyboard.webp + tiles do cheat.jpg via ffmpeg).

Sem SQLite nesta rodada (garimpo §10: arquivo basta); o formato do indice aceita
a migracao depois. Escrita do indice e atomica (`.tmp`+rename via
`core.atomicio.write_text`); linhas nao tocadas ficam byte a byte intocadas.
"""
from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
import tempfile
import urllib.request
from datetime import datetime
from email import policy
from email.parser import BytesParser
from pathlib import Path
from typing import Callable

from core.atomicio import write_bytes, write_text
from core.paths import broll_subdir

PREVIEW_SUBDIR = "research-previews"
INDEX_NOME = "index.jsonl"
VEREDITOS = ("pendente", "aprovado", "excluido")

_ID_RE = re.compile(r"^(?P<id>[A-Za-z0-9_-]{6,20})$")
_URL_ID_RE = re.compile(r"(?:v=|shorts/|youtu\.be/|embed/)([A-Za-z0-9_-]{6,20})")


def preview_dir(br: Path | None = None) -> Path:
    """`<broll>/.metadata/research-previews/` via helper vivo (broll_subdir)."""
    d = broll_subdir(PREVIEW_SUBDIR, br)
    if d is None:
        raise SystemExit("broll inativo (roots.broll vazio e BROLL_ROOT ausente); "
                         "research-previews exige a raiz global de B-roll configurada")
    return d


def index_path(br: Path | None = None) -> Path:
    return preview_dir(br) / INDEX_NOME


def parse_video_id(alvo: str) -> str:
    """ID cru (11 chars usuais) ou URL (watch/shorts/youtu.be/embed) -> video_id."""
    v = str(alvo or "").strip()
    m = _ID_RE.match(v)
    if m:
        return m.group("id")
    m = _URL_ID_RE.search(v)
    if m:
        return m.group(1)
    raise SystemExit(f"ID/URL invalido: {alvo!r} (informe o video_id ou a URL do YouTube)")


def url_canonica(alvo: str, video_id: str) -> str:
    v = str(alvo or "").strip()
    return v if "://" in v else f"https://www.youtube.com/shorts/{video_id}"


def _linha(entry: dict) -> str:
    ordem = ("video_id", "url", "titulo", "conceito", "veredito", "motivo",
             "asset_sha12", "baixado_em")
    d = {k: entry.get(k) for k in ordem}
    for k, val in entry.items():           # chaves futuras preservadas, sem duplicar
        d.setdefault(k, val)
    return json.dumps(d, ensure_ascii=False)


def ler_indice(br: Path | None = None) -> tuple[Path, list[str], list[tuple[int, dict]]]:
    """(caminho, linhas cruas sem \\n, [(lineno 1-based, entry)]); ultima linha vence."""
    p = index_path(br)
    if not p.is_file():
        return p, [], []
    brutas = p.read_text(encoding="utf-8-sig").splitlines()
    entradas: list[tuple[int, dict]] = []
    for i, bruta in enumerate(brutas, start=1):
        if not bruta.strip():
            continue
        entradas.append((i, json.loads(bruta)))
    return p, brutas, entradas


def buscar(video_id: str, br: Path | None = None) -> tuple[dict | None, int | None]:
    """Entry vigente (ultima linha) + numero da linha, ou (None, None)."""
    _p, _brutas, entradas = ler_indice(br)
    achado, linha = None, None
    for i, entry in entradas:
        if str(entry.get("video_id") or "") == video_id:
            achado, linha = entry, i
    return achado, linha


def _gravar_linhas(path: Path, brutas: list[str]) -> None:
    """So p/ arquivo novo (sem linhas previas a preservar byte a byte)."""
    write_text(path, "".join(f"{l}\n" for l in brutas))


def _nova_entrada(video_id: str, url: str, conceito: str, veredito: str, motivo: str = "") -> dict:
    return {"video_id": video_id, "url": url, "titulo": "", "conceito": conceito or "",
            "veredito": veredito, "motivo": motivo or "", "asset_sha12": None,
            "baixado_em": datetime.now().isoformat(timespec="seconds")}


def _upsert(video_id: str, entry: dict, br: Path | None = None) -> int:
    """Grava/atualiza a linha do ID sem duplicar; demais linhas byte a byte (inclusive
    o terminador CRLF/LF original do arquivo). Devolve a linha (1-based)."""
    p, _brutas, entradas = ler_indice(br)
    alvo = None
    for i, e in entradas:
        if str(e.get("video_id") or "") == video_id:
            alvo = i
    if not p.is_file():
        _gravar_linhas(p, [_linha(entry)])
        return 1
    raw = p.read_bytes()
    termo = b"\r\n" if b"\r\n" in raw else b"\n"
    linhas = raw.splitlines(keepends=True)
    nova = (_linha(entry).encode("utf-8") + termo)
    if alvo is None:
        if raw and not raw.endswith(b"\n"):
            linhas.append(termo)
        linhas.append(nova)
        write_bytes(p, b"".join(linhas))
        return len([l for l in linhas if l.strip()])
    linhas[alvo - 1] = nova
    write_bytes(p, b"".join(linhas))
    return alvo


def _pasta_id(video_id: str, br: Path | None = None) -> Path:
    return preview_dir(br) / video_id


def _apagar_pasta(video_id: str, br: Path | None = None) -> bool:
    """Apaga `research-previews/<id>/` inteira; guarda de caminho (nunca fora da raiz)."""
    pasta = _pasta_id(video_id, br)
    if not pasta.exists():
        return False
    raiz = preview_dir(br).resolve()
    if pasta.resolve().parent != raiz or pasta.name != video_id:
        raise SystemExit(f"recusa apagar fora de research-previews: {pasta}")
    shutil.rmtree(pasta)
    return True


def _abrir(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Clippia preview)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def baixar_thumb(video_id: str, dest: Path, opener: Callable[[str], bytes] = _abrir) -> str:
    """thumb.jpg: maxresdefault, fallback hqdefault. Devolve a URL que respondeu."""
    erros = []
    for nome in ("maxresdefault", "hqdefault"):
        url = f"https://i.ytimg.com/vi/{video_id}/{nome}.jpg"
        try:
            dados = opener(url)
        except Exception as e:                     # HTTPError/URLError/timeout: literal
            erros.append(f"{nome}: {e}")
            continue
        if not dados or not dados.startswith(b"\xff\xd8"):
            erros.append(f"{nome}: resposta nao-JPEG ({len(dados or b'')} bytes)")
            continue
        write_bytes(Path(dest), dados)
        return url
    raise RuntimeError("thumb nao baixou (" + "; ".join(erros) + ")")


def extrair_partes_mhtml(mhtml: Path, dest_dir: Path) -> list[Path]:
    """Fragmentos image/* do .mhtml do sb0 -> `<dest_dir>/part-<n>.webp` (ordem do arquivo)."""
    msg = BytesParser(policy=policy.default).parsebytes(Path(mhtml).read_bytes())
    partes = []
    Path(dest_dir).mkdir(parents=True, exist_ok=True)
    for part in msg.walk():
        if not part.get_content_type().startswith("image/"):
            continue
        dados = part.get_payload(decode=True)
        if not dados:
            continue
        destino = Path(dest_dir) / f"part-{len(partes)}.webp"
        write_bytes(destino, dados)
        partes.append(destino)
    return partes


def baixar_storyboard(url: str, dest_dir: Path, runner: Callable = subprocess.run) -> list[Path]:
    """yt-dlp `-f sb0` (sem o video) -> partes WebP extraidas do .mhtml, em dest_dir."""
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    template = str(dest_dir / "storyboard.%(ext)s")
    r = runner(["yt-dlp", "-f", "sb0", "-o", template, url], capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        detalhe = (r.stderr or r.stdout or "").strip()
        raise RuntimeError(f"yt-dlp sb0 falhou (exit {r.returncode}): {detalhe}")
    mhtmls = sorted(dest_dir.glob("storyboard.*"))
    if not mhtmls:
        detalhe = (r.stdout or "").strip()[-300:]
        raise RuntimeError(f"yt-dlp sb0 nao gerou storyboard: {detalhe}")
    return extrair_partes_mhtml(mhtmls[0], dest_dir)


def _dimensoes_imagem(imagem: Path) -> tuple[int, int] | None:
    """(largura, altura) do header WebP/PNG/JPEG, sem subprocesso; None se ilegivel.

    So leitura de bytes (stdlib): permite detectar tile vertical sem gastar um
    comando do `runner` injetado -- chamadas fake de teste e folhas reais seguem
    o mesmo caminho de montagem.
    """
    try:
        dados = Path(imagem).read_bytes()
    except OSError:
        return None
    try:
        if dados[:8] == b"\x89PNG\r\n\x1a\n" and len(dados) >= 24:          # IHDR
            return int.from_bytes(dados[16:20], "big"), int.from_bytes(dados[20:24], "big")
        if dados[:4] == b"RIFF" and dados[8:12] == b"WEBP" and len(dados) >= 30:
            tipo = dados[12:16]
            if tipo == b"VP8X":
                return (int.from_bytes(dados[24:27], "little") + 1,
                        int.from_bytes(dados[27:30], "little") + 1)
            if tipo == b"VP8L" and len(dados) >= 25:
                v = int.from_bytes(dados[21:25], "little")
                return (v & 0x3FFF) + 1, ((v >> 14) & 0x3FFF) + 1
            if tipo == b"VP8 ":
                return (int.from_bytes(dados[26:28], "little") & 0x3FFF,
                        int.from_bytes(dados[28:30], "little") & 0x3FFF)
            return None
        if dados[:2] == b"\xff\xd8":                                        # JPEG: SOFn
            i = 2
            while i + 9 < len(dados):
                if dados[i] != 0xFF:
                    i += 1
                    continue
                marcador = dados[i + 1]
                if marcador in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                                0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    return (int.from_bytes(dados[i + 7:i + 9], "big"),
                            int.from_bytes(dados[i + 5:i + 7], "big"))
                if marcador == 0x01 or 0xD0 <= marcador <= 0xD9:
                    i += 2
                    continue
                tamanho = int.from_bytes(dados[i + 2:i + 4], "big")
                if tamanho < 2:
                    return None
                i += 2 + tamanho
    except (IndexError, ValueError, OverflowError):
        return None
    return None


def _colunas_grade(n: int, largura: int, altura: int) -> int:
    """Colunas p/ grade de tiles verticais: menor desvio de aspecto quadrado da
    folha inteira, penalizando celula vazia (pad preto so na ultima linha)."""
    if n <= 1 or largura <= 0 or altura <= 0:
        return 1
    melhor, melhor_score = 1, math.inf
    for cols in range(1, n + 1):
        linhas = -(-n // cols)
        vazias = cols * linhas - n
        aspecto = (cols * largura) / (linhas * altura)
        score = abs(math.log(aspecto)) + 0.5 * vazias
        if score < melhor_score:
            melhor, melhor_score = cols, score
    return melhor


def _montar_grade(partes: list[Path], cheat: Path, runner: Callable, cols: int,
                  tile_w: int = 720) -> bool:
    """Grade hstack/vstack das partes escaladas p/ `tile_w` de largura (sem distorcer).

    Linha final incompleta e completada com `pad` ate a largura cheia -- a unica
    area preta e a celula vazia do fim, nunca barras entre tiles.
    """
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for p in partes:
        cmd += ["-i", str(p)]
    # hstack/vstack exigem a dimensao cruzada igual: cada parte e ajustada a
    # celula (tile_w x altura da 1a parte) SEM distorcer (fit + pad centrado);
    # parte homogenea encaixa exata, so o slide final menor ganha pad.
    dimensoes = _dimensoes_imagem(Path(partes[0]))
    if dimensoes and dimensoes[0] > 0:
        tile_h = max(2, round(tile_w * dimensoes[1] / dimensoes[0] / 2) * 2)
        filtros = [f"[{i}:v]scale={tile_w}:{tile_h}:force_original_aspect_ratio=decrease,"
                   f"pad={tile_w}:{tile_h}:(ow-iw)/2:(oh-ih)/2:black[v{i}]"
                   for i in range(len(partes))]
    else:
        filtros = [f"[{i}:v]scale={tile_w}:-2[v{i}]" for i in range(len(partes))]
    rotulos_linha: list[str] = []
    for r in range(-(-len(partes) // cols)):
        pedaco = list(range(r * cols, min((r + 1) * cols, len(partes))))
        if len(pedaco) == 1:
            rotulo = f"v{pedaco[0]}"
        else:
            rotulo = f"g{r}"
            filtros.append("".join(f"[v{i}]" for i in pedaco) + f"hstack=inputs={len(pedaco)}[{rotulo}]")
        if len(pedaco) < cols:                       # ultima linha: completa a largura
            filtros.append(f"[{rotulo}]pad={cols * tile_w}:ih:0:0:black[g{r}p]")
            rotulo = f"g{r}p"
        rotulos_linha.append(rotulo)
    if len(rotulos_linha) == 1:
        saida = rotulos_linha[0]
    else:
        filtros.append("".join(f"[{l}]" for l in rotulos_linha)
                       + f"vstack=inputs={len(rotulos_linha)}[out]")
        saida = "out"
    cmd += ["-filter_complex", ";".join(filtros), "-map", f"[{saida}]",
            "-frames:v", "1", "-q:v", "3", str(cheat)]
    r = runner(cmd, capture_output=True, text=True, timeout=120)
    return r.returncode == 0 and cheat.exists()


def montar_cheat(partes: list[Path], cheat: Path, runner: Callable = subprocess.run) -> bool:
    """cheat.jpg = grade das folhas sb0 via ffmpeg (padrao das folhas .frames.jpg:
    `scale` + empilhamento; 1 folha vira jpg escalado, N folhas empilham na vertical).
    Tile vertical (Shorts 9:16): grade em colunas calculada pela razao -- empilhar
    N sprites verticais em coluna unica (`vstack` a 720 px) gera tira 720xN*1296
    ilegivel p/ a visao; horizontal/desconhecido mantem o `vstack` legado."""
    if not partes:
        return False
    cheat = Path(cheat)
    if len(partes) == 1:
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(partes[0]),
               "-vf", "scale=1000:-2", "-frames:v", "1", "-q:v", "3", str(cheat)]
    else:
        dimensoes = _dimensoes_imagem(Path(partes[0]))
        if dimensoes and dimensoes[0] < dimensoes[1]:
            cols = _colunas_grade(len(partes), *dimensoes)
            if cols > 1 and _montar_grade(partes, cheat, runner, cols):
                return True          # grade falhou: cai no vstack legado abaixo
        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        for p in partes:
            cmd += ["-i", str(p)]
        filtros = ";".join(f"[{i}:v]scale=720:-2[v{i}]" for i in range(len(partes)))
        cmd += ["-filter_complex", f"{filtros};{''.join(f'[v{i}]' for i in range(len(partes)))}vstack=inputs={len(partes)}[out]",
                "-map", "[out]", "-frames:v", "1", "-q:v", "3", str(cheat)]
    r = runner(cmd, capture_output=True, text=True, timeout=120)
    return r.returncode == 0 and cheat.exists()


def inspecionar(alvo: str, conceito: str = "", *, br: Path | None = None,
                opener: Callable[[str], bytes] = _abrir, runner: Callable = subprocess.run) -> dict:
    """Core de `assets-preview`. Devolve dict p/ o CLI (e p/ `--json` global via dados)."""
    vid = parse_video_id(alvo)
    entry, linha = buscar(vid, br)
    pasta = _pasta_id(vid, br)
    if entry is not None and entry.get("veredito") == "excluido":
        return {"video_id": vid, "veredito": "excluido", "motivo": entry.get("motivo") or "",
                "linha": linha, "pasta": None, "cheat": None}
    if entry is not None and entry.get("veredito") in ("pendente", "aprovado"):
        return {"video_id": vid, "veredito": entry.get("veredito"),
                "motivo": entry.get("motivo") or "", "linha": linha,
                "pasta": str(pasta), "cheat": str(pasta / "cheat.jpg") if (pasta / "cheat.jpg").exists() else None}
    # ID novo: baixa SO thumb + storyboard sb0 -> pasta do ID; video nunca baixa.
    url = url_canonica(alvo, vid)
    pasta.mkdir(parents=True, exist_ok=True)
    try:
        baixar_thumb(vid, pasta / "thumb.jpg", opener=opener)
        with tempfile.TemporaryDirectory(dir=pasta) as td:
            partes = baixar_storyboard(url, Path(td), runner=runner)
            if not partes:
                raise RuntimeError("storyboard sb0 sem fragmentos de imagem")
            shutil.copyfile(partes[0], pasta / "storyboard.webp")
            if not montar_cheat(partes, pasta / "cheat.jpg", runner=runner):
                raise RuntimeError("ffmpeg falhou ao montar cheat.jpg das folhas do storyboard")
    except Exception as e:
        shutil.rmtree(pasta, ignore_errors=True)   # sem linha falsa, sem pasta pela metade
        raise SystemExit(f"assets-preview {vid}: {e}; nada gravado no indice") from e
    nova = _nova_entrada(vid, url, conceito, "pendente")
    linha_nova = _upsert(vid, nova, br)
    return {"video_id": vid, "veredito": "pendente", "motivo": "", "linha": linha_nova,
            "pasta": str(pasta), "cheat": str(pasta / "cheat.jpg")}


def excluir(alvo: str, motivo: str, *, br: Path | None = None) -> dict:
    """Core de `assets-preview-exclude`: linha vira `excluido` + pasta apagada. Idempotente."""
    vid = parse_video_id(alvo)
    entry, _linha_atual = buscar(vid, br)
    if entry is not None and entry.get("veredito") == "excluido":
        _apagar_pasta(vid, br)
        return {"video_id": vid, "veredito": "excluido", "ja_excluido": True,
                "motivo": entry.get("motivo") or "", "pasta_apagada": True}
    if entry is None:
        nova = _nova_entrada(vid, url_canonica(alvo, vid), "", "excluido", motivo or "")
    else:
        nova = dict(entry)
        nova["veredito"] = "excluido"
        nova["motivo"] = motivo or ""
    _upsert(vid, nova, br)
    apagou = _apagar_pasta(vid, br)
    return {"video_id": vid, "veredito": "excluido", "ja_excluido": False,
            "motivo": nova.get("motivo") or "", "pasta_apagada": apagou}


def listar(conceito: str = "", *, br: Path | None = None) -> list[dict]:
    """Indice dedupado (ultima linha vence), filtro opcional por conceito."""
    _p, _brutas, entradas = ler_indice(br)
    por_id: dict[str, tuple[int, dict]] = {}
    for i, e in entradas:
        vid = str(e.get("video_id") or "")
        if vid:
            por_id[vid] = (i, e)
    out = []
    for vid, (i, e) in sorted(por_id.items(), key=lambda kv: kv[1][0]):
        if conceito and conceito.lower() not in str(e.get("conceito") or "").lower():
            continue
        out.append({"video_id": vid, "veredito": e.get("veredito") or "",
                    "motivo": e.get("motivo") or "", "conceito": e.get("conceito") or "",
                    "linha": i})
    return out
