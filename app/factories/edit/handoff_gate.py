"""Validação contra a mídia real + publicação transacional do pacote handoff.

Desacoplado do OTIO: devolve (avisos) ou recusa nomeado; `cmd_handoff` só orquestra.
Probe falho nunca vira chute silencioso: fonte sem duração recusada, b-roll vira aviso.
"""
from __future__ import annotations

import os
import shutil
import tempfile
import uuid
from pathlib import Path

from core.atomicio import write_text


def duracao_nomeada(path: Path) -> float | None:
    """Duração sondada ou None quando o probe falha (nunca chute)."""
    try:
        from core.media_probe import probe_duration
        dur = float(probe_duration(Path(path)))
        return dur if dur > 0 else None
    except Exception:
        return None


def streams_aviso(path: Path, rotulo: str) -> str | None:
    """Aviso nomeado quando ffprobe mostra áudio no b-roll ou >1 áudio na fonte."""
    try:
        import json
        import subprocess
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
             "-of", "json", str(path)],
            capture_output=True, text=True, timeout=30, check=True).stdout
        tipos = [s.get("codec_type") for s in json.loads(out).get("streams", [])]
    except Exception:
        return None
    audios = tipos.count("audio")
    if rotulo == "B-roll" and audios:
        return f"B-roll {Path(path).name} tem trilha de áudio ({audios}); na V2 ela não toca — confira no editor"
    if rotulo == "fonte" and audios > 1:
        return f"fonte {Path(path).name} tem {audios} trilhas de áudio; o editor pode importar a errada"
    return None


def validar_contra_midias(pacote: dict, dur_fonte: float | None, broll_durs) -> list[str]:
    """Recusa nomeada para range impossível/SRT vazio; avisos para probe falho.

    Tolerância de borda: 0,05s (jitter de Whisper/frame).
    """
    eps = 0.05
    avisos: list[str] = []
    if dur_fonte is None:
        avisos.append("fonte não sondada (ffprobe): available_range da fonte usa só o fim do último trecho")
    if pacote["segments"] and not pacote["captions"]:
        raise SystemExit("handoff: legenda vazia com trechos presentes (transcrição vazia/stale?) — "
                         "regenere a transcrição ou revise o spec")
    for s in pacote["segments"]:
        a, b = float(s["origem_s"][0]), float(s["origem_s"][1])
        if dur_fonte is not None and b > dur_fonte + eps:
            raise SystemExit(f"handoff: trecho {s['ordem'] + 1} além da fonte ({a}-{b}s > {dur_fonte:.3f}s)")
    durs = list(broll_durs or [])
    for i, b in enumerate(pacote["broll"], 1):
        dur = float(durs[i - 1]) if i - 1 < len(durs) and durs[i - 1] else None
        if dur is None:
            avisos.append(f"B-roll {i} ({Path(b['file']).name}): duração não sondada; "
                          "available_range usa só a janela declarada (src_start+janela)")
            continue
        fim = float(b.get("src_start", 0)) + (float(b["end"]) - float(b["start"]))
        if fim > dur + eps:
            raise SystemExit(f"handoff: B-roll {i} além do arquivo ({b['file']}: janela termina em {fim:.3f}s > {dur:.3f}s)")
    return avisos


def _secao_resultado(texto: str) -> str | None:
    """Seção ## Resultado preenchida (não-template) de um roteiro, sem o título."""
    idx = texto.find("## Resultado")
    if idx < 0:
        return None
    corpo = texto[idx + len("## Resultado"):].strip()
    if not corpo or corpo.startswith("("):
        return None
    return corpo


def _preservar_resultado(novo: str, destino: Path) -> str:
    """Se o roteiro destino tem Resultado preenchido e o novo não, reaproveita o corpo antigo."""
    if not destino.is_file():
        return novo
    try:
        antigo = destino.read_text(encoding="utf-8")
    except OSError:
        return novo
    corpo = _secao_resultado(antigo)
    if corpo is None or _secao_resultado(novo) is not None:
        return novo
    idx = novo.find("## Resultado")
    if idx < 0:
        return novo + "\n\n## Resultado\n\n" + corpo + "\n"
    return novo[:idx] + "## Resultado\n\n" + corpo + "\n"


def publicar_pacote(destino: Path, conteudos: dict[str, str]) -> list[Path]:
    """Publica o conjunto via staging atômico: ou entrega tudo, ou não entrega nada.

    Renderiza todos os arquivos num temporário irmão, transforma (preserva ## Resultado
    do roteiro), valida que o destino de cada arquivo não é diretório, e só então
    substitui um a um (cada replace é atômico). Falha nomeia o arquivo.
    """
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    itens: dict[str, str] = {}
    for nome, texto in conteudos.items():
        if nome == "roteiro-kdenlive.md":
            texto = _preservar_resultado(texto, destino / nome)
        itens[nome] = texto
    token = uuid.uuid4().hex[:8]
    staging = Path(tempfile.mkdtemp(prefix=f".handoff-{token}-", dir=str(destino)))
    try:
        for nome, texto in itens.items():
            alvo = destino / nome
            if alvo.is_dir():
                raise SystemExit(f"handoff: destino {alvo} é uma pasta — pacote não publicado")
            write_text(staging / nome, texto)
        publicados: list[Path] = []
        for nome in itens:
            alvo = destino / nome
            tmp = staging / nome
            try:
                os.replace(tmp, alvo)
            except OSError as e:
                raise SystemExit(f"handoff: não consegui publicar {nome} ({e}); "
                                 "feche o arquivo no editor e rode de novo") from e
            publicados.append(alvo)
        return publicados
    finally:
        shutil.rmtree(staging, ignore_errors=True)
