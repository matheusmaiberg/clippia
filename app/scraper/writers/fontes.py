"""Mescla de episódios em ``documentos/fontes.yaml`` por id de vídeo (RF7).

Episódio existente fica intacto; episódio novo (``kind`` youtube, drive ou dropbox — fix round 1/I3b)
entra como próximo ``epN`` (max+1) com ``raw.mp4`` para o primeiro da
campanha e ``<video_id>.mp4`` para os seguintes, ``offset_s: 0``,
``tipo: download`` só no ``raw.mp4`` (ep1; ep2+ sem ``tipo`` — o loader
``core/sources.load`` só enforça o canônico de ``settings/naming.yaml``
quando ``tipo`` casa um nome canônico) e o ``video_id`` gravado na
entrada — o loader lê só ``arquivo``/``offset_s``/``tipo`` por episódio,
então a chave extra é tolerada e é o sinal que deduplica na 2ª execução
(``Episode.file=""`` não basta: foi o Critical do fix round 1 da F3).

Presença se decide por três sinais: ``video_id`` já gravado numa entrada,
``arquivo`` igual ao planejado (``raw.mp4``/``<video_id>.mp4``) ou a
``Episode.file``. Entrada legada sem ``video_id`` apontando para ``raw.mp4``
(o ``ep1`` curado da Ryan) conta como presente para o primeiro episódio
elegível do run — sem nenhum sinal, ela seria indistinguível de um vídeo novo.

Arquivo existente nunca é re-dumpado: os bytes (comentários inclusos) são
preservados e o bloco do ``epN`` novo é inserido ao fim do bloco ``fontes:``
(antes da próxima chave top-level ou no EOF), validado com ``safe_load``
contra o esperado antes de escrever. Estrutura não reconhecida (fluxo,
ausência do bloco etc.) vira erro nomeado, sem escrita. Sem episódio novo,
nada é reescrito.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

import yaml

from ..models import Episode
from ..vault import _atomic_write

FONTES_SCHEMA = "clippia/fontes/1"
_KINDS = {"youtube", "drive", "dropbox"}
_EP_RE = re.compile(r"^ep(\d+)$")
_FONTES_BLOCO_RE = re.compile(r"^fontes:\s*(#.*)?$")
_TOPO_RE = re.compile(r"^[^ \t#][^:\n]*:")


@dataclass(frozen=True)
class FontesMergeResult:
    path: Path
    added: dict[str, str]
    skipped: list[str]
    created: bool
    changed: bool
    # Fix round 1 (I3b): kind não suportado entra em skipped COM warning
    # nomeado aqui — nunca silêncio.
    warnings: list[str] = field(default_factory=list)


def _arquivo_planejado(video_id: str, *, primeiro: bool) -> str:
    return "raw.mp4" if primeiro else f"{video_id}.mp4"


def _presente(fontes: dict, episode: Episode, *, primeiro_do_run: bool) -> bool:
    """Três sinais: video_id gravado, arquivo planejado ou Episode.file (fix round 1)."""
    candidatos = {f"{episode.video_id}.mp4"}
    if episode.file:
        candidatos.add(episode.file)
    for raw in fontes.values():
        if not isinstance(raw, dict):
            continue
        gravado = raw.get("video_id")
        if gravado == episode.video_id:
            return True
        arquivo = str(raw.get("arquivo") or "")
        if arquivo in candidatos:
            return True
        # Legado sem video_id (ep1 curado -> raw.mp4): é o 1º episódio do run.
        if primeiro_do_run and arquivo == "raw.mp4" and not gravado:
            return True
    return False


def _bloco_ep(ep_id: str, entry: dict, eol: str) -> str:
    dump = yaml.safe_dump(
        {ep_id: entry}, allow_unicode=True, sort_keys=False, default_flow_style=False
    )
    return "".join(f"  {linha}{eol}" for linha in dump.splitlines())


def _inserir_episodios(texto: str, novos: list[tuple[str, dict]], esperado: dict) -> str:
    """Insere os blocos `epN` no fim do bloco `fontes:` preservando o resto byte a byte (I2)."""
    linhas = texto.splitlines(keepends=True)
    idx_fontes = None
    for i, linha in enumerate(linhas):
        corpo = linha.rstrip("\r\n")
        if _FONTES_BLOCO_RE.match(corpo):
            idx_fontes = i
            break
        if corpo.startswith("fontes:"):
            raise ValueError(
                "fontes.yaml: bloco 'fontes:' em formato não reconhecido "
                f"(fluxo/inline?) na linha {i + 1}; nada foi escrito"
            )
    if idx_fontes is None:
        raise ValueError(
            "fontes.yaml: sem bloco 'fontes:' em formato de bloco; nada foi escrito"
        )
    fim = len(linhas)
    for j in range(idx_fontes + 1, len(linhas)):
        corpo = linhas[j].rstrip("\r\n")
        if corpo and _TOPO_RE.match(corpo):
            fim = j
            break
    eol = "\r\n" if "\r\n" in texto else "\n"
    antes = "".join(linhas[:fim])
    depois = "".join(linhas[fim:])
    if antes and not antes.endswith(("\n", "\r")):
        antes += eol
    bloco = "".join(_bloco_ep(ep_id, entry, eol) for ep_id, entry in novos)
    resultado = antes + bloco + depois
    if esperado.get("schema") == FONTES_SCHEMA and not re.search(
        r"^schema:", resultado, flags=re.MULTILINE
    ):
        resultado = f"schema: {FONTES_SCHEMA}{eol}" + resultado
    try:
        carregado = yaml.safe_load(resultado)
    except yaml.YAMLError as exc:
        raise ValueError(
            f"fontes.yaml: inserção gerou YAML inválido ({exc}); nada foi escrito"
        ) from exc
    if carregado != esperado:
        raise ValueError(
            "fontes.yaml: inserção não validou contra o esperado; nada foi escrito"
        )
    return resultado


def merge_fontes(
    campaign_root: Path | str,
    episodes: Sequence[Episode],
    *,
    dry_run: bool = False,
) -> FontesMergeResult:
    """Mescla ``episodes`` (youtube/drive/dropbox) em ``documentos/fontes.yaml``.

    Com ``dry_run=True`` devolve o plano (validado) sem escrever nada. Sem
    episódio novo e com arquivo existente, o arquivo não é reescrito
    (``changed=False``) — bytes e comentários ficam intactos.
    """
    root = Path(campaign_root)
    path = root / "documentos" / "fontes.yaml"
    created = not path.is_file()

    texto_original = ""
    if created:
        dados: dict = {"schema": FONTES_SCHEMA, "fontes": {}}
    else:
        try:
            texto_original = path.read_bytes().decode("utf-8")
            dados = yaml.safe_load(texto_original) or {}
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
            raise ValueError(f"fontes.yaml ilegível, nada foi escrito: {path}: {exc}") from exc
        if not isinstance(dados, dict):
            raise ValueError(f"fontes.yaml deve ser um mapa: {path}")
        schema = dados.get("schema")
        if schema is not None and schema != FONTES_SCHEMA:
            raise ValueError(f"fontes.yaml: schema inesperado {schema!r} (esperado {FONTES_SCHEMA!r}); nada foi escrito")
        if schema is None:
            dados = {"schema": FONTES_SCHEMA, **dados}

    fontes_orig = dados.get("fontes") or {}
    if not isinstance(fontes_orig, dict):
        raise ValueError(
            f"fontes.yaml: 'fontes' deve ser um mapa em bloco; nada foi escrito: {fontes_orig!r}"
        )
    for chave, raw in fontes_orig.items():
        if not isinstance(raw, dict):
            raise ValueError(f"fontes.yaml: entrada {chave!r} deve ser um mapa")

    fontes = {k: dict(v) for k, v in fontes_orig.items()}
    numeros = [int(m.group(1)) for k in fontes if (m := _EP_RE.match(str(k)))]
    proximo = (max(numeros) + 1) if numeros else 1
    tinha_fontes = bool(fontes_orig)

    added: dict[str, str] = {}
    skipped: list[str] = []
    warnings: list[str] = []
    novos: list[tuple[str, dict]] = []
    vistos: set[str] = set()
    primeiro_do_run = True
    for episode in episodes:
        if not episode.video_id:
            continue
        if episode.kind not in _KINDS:
            # Fix round 1 (I3b): kind não suportado = skipped + warning nomeado.
            if episode.video_id not in vistos:
                vistos.add(episode.video_id)
                skipped.append(episode.video_id)
                warnings.append(
                    f"episode_kind_nao_suportado:{episode.kind}:{episode.video_id}"
                )
            continue
        if episode.video_id in vistos:
            continue
        vistos.add(episode.video_id)
        if _presente(fontes, episode, primeiro_do_run=primeiro_do_run):
            skipped.append(episode.video_id)
            primeiro_do_run = False
            continue
        primeiro_do_run = False
        ep_id = f"ep{proximo}"
        proximo += 1
        primeiro_da_campanha = not tinha_fontes and not added
        arquivo = _arquivo_planejado(episode.video_id, primeiro=primeiro_da_campanha)
        # C1: tipo=download só no raw.mp4 canônico (ep1); ep2+ sem a chave
        # (ausente = loader não enforça canônico; presente enforçaria raw.mp4).
        entry: dict = {"arquivo": arquivo, "offset_s": 0}
        if primeiro_da_campanha:
            entry["tipo"] = "download"
        entry["video_id"] = episode.video_id
        fontes[ep_id] = entry
        novos.append((ep_id, entry))
        added[ep_id] = episode.video_id

    changed = created or bool(novos)
    if changed and not dry_run:
        if created:
            dados["fontes"] = fontes
            texto = yaml.safe_dump(
                dados, allow_unicode=True, sort_keys=False, default_flow_style=False
            )
        else:
            esperado = copy.deepcopy(dados)
            esperado["fontes"] = fontes
            texto = _inserir_episodios(texto_original, novos, esperado)
        _atomic_write(path, texto.encode("utf-8"), replace=True)
    elif changed and dry_run and not created:
        # Valida a inserção mesmo no plano: dry-run que não inseriria é erro nomeado.
        esperado = copy.deepcopy(dados)
        esperado["fontes"] = fontes
        _inserir_episodios(texto_original, novos, esperado)
    return FontesMergeResult(
        path=path, added=added, skipped=skipped, created=created, changed=changed,
        warnings=warnings,
    )
