"""Download do episódio (fonte da campanha) para `bruto/`, pela mesma porta usada nos assets. Só roda por pedido explícito do usuário.

Nome: `settings/naming.yaml -> fontes.download` (raw.mp4) por padrão; `--arquivo` troca só o NOME (nunca pasta). Não sobrescreve.
Não edita `documentos/fontes.yaml`: imprime o trecho para o usuário colar.
Persiste o recorte do info.json em transcricao/yt_meta.json (capítulos/duração já vêm do yt-dlp; sem isso os consumidores de capítulos caem no fallback de janelas fixas).
"""
from __future__ import annotations

from pathlib import Path

from core.paths import Campaign
from core.settings import load as settings

from .ytdlp import Downloader, Request, YtDlp


def validar_arquivo(nome: str) -> str:
    p = Path(nome)
    if not nome or p.name != nome or p.is_absolute() or p.drive or ".." in p.parts:
        raise SystemExit(f"--arquivo {nome!r} inválido: use só o nome do arquivo (ele sempre cai em bruto/)")
    return p.stem


def download_episode(c: Campaign, url: str, arquivo: str = "", dl: Downloader | None = None, max_res: int = 1080) -> dict:
    stem = validar_arquivo(arquivo) if arquivo else Path(settings().naming.fontes["download"]).stem
    res = (dl or YtDlp()).fetch(Request(url, max_res=max_res), c.bruto, stem)
    meta, meta_erro = None, None
    if res.info:
        try:
            from core import chapters
            meta = chapters.write_meta(c, res.info)
        except Exception as exc:  # metadado é auxiliar: o download já entregue não falha por ele
            meta_erro = str(exc)
    return {"arquivo": res.file, "titulo": res.info.get("title", ""), "id": res.info.get("id", ""),
            "canal": res.info.get("channel") or res.info.get("uploader", ""),
            "meta": meta, "capitulos": len(res.info.get("chapters") or []), "meta_erro": meta_erro}
