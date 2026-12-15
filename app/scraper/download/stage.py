"""Stage opt-in de download de episódios (F5, RF5/RF12): plano → apply → rollback.

Protocolo de dados do usuário (gate G5):
- ``plan_downloads`` é puro/leitura: entradas ordenadas por (kind, id) com
  URL de origem sanitizada, destino ``bruto/<Episode.file>`` e ação
  ``download|skip_existe``; ``plan_sha1`` é o sha1 do JSON canônico do plano
  (sem timestamp/run-id: o mesmo plano sai igual no dry-run 2×).
- ``apply_downloads`` recusa com ZERO chamadas de adapter e ZERO escrita
  (nem journal) se ``confirm_sha1`` não bate com o plano — e reconfere o
  sha1 recalculado das entradas, então plano adulterado entre o dry-run e
  o apply também é recusado. Destino existente vira ``skip`` com o sha1 do
  arquivo atual (nunca sobrescreve; é o que faz a retomada pular o que já
  baixou). Cada download grava num ``.tmp`` no mesmo diretório, é conferido
  (tamanho+sha1) e publicado com fsync+rename não-sobrescrevente. Falha de
  um episódio vira ``failed:<code>`` na entrada dele e não derruba os demais.
- Diário em ``<root>/.clippia/scraper/runs/<run_id>/manifesto.json`` criado
  ANTES do primeiro download e reescrito atomicamente a cada entrada:
  guarda plano + resultados + lista ``criados`` (só arquivos que o run
  publicou). ``rollback_downloads`` apaga SÓ esses, com caminho validado
  estritamente sob ``bruto/`` e sha1 ainda igual ao registrado; pré-existente
  ou divergente fica preservado e nomeado no resultado. O journal fica
  (diário), como no ``scraper project`` da F3.
"""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Mapping, Sequence

from ..models import Episode, canonical_json
from ..parse.episodes import sanitize_url
from ..ports import DownloadError, DownloadRef, Downloader
from ..vault import _atomic_write, _safe_id

class DownloadConfirmError(ValueError):
    """Confirmação divergente do plano: recusa antes de adapter/journal."""

    code = "confirm_divergente"

    def __init__(self, message: str):
        super().__init__(message)


@dataclass(frozen=True)
class DownloadPlanEntry:
    kind: str
    video_id: str
    url: str  # sanitizada ("" = irresolúvel a partir do id, ex.: dropbox antigo)
    dest: str  # posix relativo à raiz: "bruto/<Episode.file>"
    action: str  # "download" | "skip_existe" (no momento do plano)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class DownloadPlan:
    entries: tuple[DownloadPlanEntry, ...]
    plan_sha1: str

    @property
    def sha1(self) -> str:
        return self.plan_sha1

    def to_dict(self) -> dict:
        return {
            "entries": [e.to_dict() for e in self.entries],
            "plan_sha1": self.plan_sha1,
        }


@dataclass(frozen=True)
class DownloadEntryResult:
    kind: str
    video_id: str
    dest: str
    status: str  # "ok" | "skip" | "failed:<code>"
    sha1: str = ""
    bytes: int = 0
    # Cauda sanitizada do erro do adapter (ex.: stderr do yt-dlp truncado):
    # sem isto a falha vira só ``failed:yt_dlp_falhou`` e ninguém diagnostica
    # (rodada guillaume: ep2 EeSQL7M7Ps0 mudo). Vai no manifesto do run.
    detalhe: str = ""


def _detalhe_de_erro(exc: BaseException) -> str:
    """Cauda do erro do adapter p/ o manifesto: ≤400 chars, whitespace colapsado.

    Pares ``chave=valor`` (query/credencial em URL de erro) mascarados; a
    mensagem do ``DownloadError`` já traz a cauda do stderr do yt-dlp.
    """
    import re

    texto = re.sub(r"\S+=\S+", "[mascarado]", " ".join(str(exc).split()))
    return texto[-400:].strip()


@dataclass(frozen=True)
class DownloadApplyResult:
    run_id: str
    plan_sha1: str
    entries: tuple[DownloadEntryResult, ...]
    journal_path: Path


@dataclass(frozen=True)
class DownloadRollbackResult:
    run_id: str
    removidos: tuple[str, ...] = ()
    ausentes: tuple[str, ...] = ()
    preservados: tuple[str, ...] = ()


def _plan_sha1(entries: Sequence[DownloadPlanEntry]) -> str:
    corpo = canonical_json({"entries": [e.to_dict() for e in entries]})
    return hashlib.sha1(corpo.encode("utf-8")).hexdigest()


def _url_origem(episode: Episode) -> str:
    """URL sanitizada declarada, ou a canônica reconstruível do id."""
    if episode.url:
        return sanitize_url(episode.url)
    if episode.kind == "youtube" and episode.video_id:
        return f"https://www.youtube.com/watch?v={episode.video_id}"
    if episode.kind == "drive" and episode.video_id:
        return f"https://drive.google.com/file/d/{episode.video_id}/view"
    return ""


def _arquivo_episodio(episode: Episode) -> str:
    """Nome de arquivo do episódio: nome puro, nunca caminho."""
    nome = episode.file or (f"{episode.video_id}.mp4" if episode.video_id else "")
    p = Path(nome)
    if (
        not nome or nome in {".", ".."} or p.name != nome or p.is_absolute()
        or p.drive or ".." in p.parts or "/" in nome or "\\" in nome
    ):
        raise ValueError(
            f"arquivo_episodio_invalido:{episode.kind}:{episode.video_id}:{nome!r}"
        )
    return nome


def plan_downloads(root: Path | str, episodes: Sequence[Episode]) -> DownloadPlan:
    """Plano determinístico (só leitura: não cria diretório nem journal)."""
    raiz = Path(root)
    vistos: set[tuple[str, str]] = set()
    entradas: list[DownloadPlanEntry] = []
    for episode in episodes:
        if not episode.kind or not episode.video_id:
            continue  # mesmo corte de merge_episode_refs/writers: sem dono, sem plano
        chave = (episode.kind, episode.video_id)
        if chave in vistos:
            continue
        vistos.add(chave)
        dest = f"bruto/{_arquivo_episodio(episode)}"
        acao = "skip_existe" if (raiz / dest).is_file() else "download"
        entradas.append(DownloadPlanEntry(
            kind=episode.kind, video_id=episode.video_id,
            url=_url_origem(episode), dest=dest, action=acao,
        ))
    entradas.sort(key=lambda e: (e.kind, e.video_id))
    plano_entries = tuple(entradas)
    return DownloadPlan(entries=plano_entries, plan_sha1=_plan_sha1(plano_entries))


def _sha1_arquivo(path: Path) -> str:
    hasher = hashlib.sha1()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def _dest_rel_valido(dest: object) -> bool:
    """Destinos do plano/manifesto são exatamente ``bruto/<nome-puro>``."""
    if not isinstance(dest, str) or not dest:
        return False
    p = Path(dest)
    return (
        len(p.parts) == 2 and p.parts[0] == "bruto"
        and p.name == p.parts[1] and p.name not in {".", ".."}
        and not p.is_absolute() and not p.drive and ".." not in p.parts
        and "/" not in p.parts[1] and "\\" not in p.parts[1]
    )


def _limpar_tmp(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _aplicar_entrada(
    root: Path, entry: DownloadPlanEntry,
    adapters: Mapping[str, Downloader], run_id: str,
) -> DownloadEntryResult:
    base = DownloadEntryResult(kind=entry.kind, video_id=entry.video_id,
                               dest=entry.dest, status="")
    if not _dest_rel_valido(entry.dest):
        return DownloadEntryResult(entry.kind, entry.video_id, entry.dest,
                                   "failed:destino_invalido")
    dest_path = root / entry.dest
    if dest_path.is_file():
        return DownloadEntryResult(entry.kind, entry.video_id, entry.dest, "skip",
                                   sha1=_sha1_arquivo(dest_path),
                                   bytes=dest_path.stat().st_size)
    adapter = adapters.get(entry.kind)
    if adapter is None:
        return DownloadEntryResult(entry.kind, entry.video_id, entry.dest,
                                   "failed:adapter_ausente")
    if not entry.url:
        return DownloadEntryResult(entry.kind, entry.video_id, entry.dest,
                                   "failed:sem_url")
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    dest_tmp = dest_path.parent / f".{dest_path.name}.dl-{run_id}.tmp"
    try:
        res = adapter.download(
            DownloadRef(kind=entry.kind, video_id=entry.video_id, url=entry.url),
            dest_tmp,
        )
    except DownloadError as exc:
        _limpar_tmp(dest_tmp)
        return DownloadEntryResult(entry.kind, entry.video_id, entry.dest,
                                   f"failed:{exc.code}",
                                   detalhe=_detalhe_de_erro(exc))
    except Exception as exc:
        _limpar_tmp(dest_tmp)
        # Exceção genérica: só o NOME do tipo — a mensagem pode carregar
        # segredo/caminho e nunca vaza p/ o manifesto (garantia F5 pinada
        # em teste). A cauda diagnosticável vem do DownloadError nomeado.
        return DownloadEntryResult(entry.kind, entry.video_id, entry.dest,
                                   "failed:erro_inesperado",
                                   detalhe=type(exc).__name__)
    if not dest_tmp.is_file():
        return DownloadEntryResult(entry.kind, entry.video_id, entry.dest,
                                   "failed:adapter_sem_arquivo")
    conferido = _sha1_arquivo(dest_tmp)
    tamanho = dest_tmp.stat().st_size
    if conferido != res.sha1 or tamanho != res.bytes:
        _limpar_tmp(dest_tmp)
        return DownloadEntryResult(entry.kind, entry.video_id, entry.dest,
                                   "failed:sha1_divergente")
    try:
        fd = os.open(dest_tmp, os.O_RDWR)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        os.rename(dest_tmp, dest_path)  # no Windows, falha se o destino existe
    except FileExistsError:
        _limpar_tmp(dest_tmp)
        return DownloadEntryResult(entry.kind, entry.video_id, entry.dest, "skip",
                                   sha1=_sha1_arquivo(dest_path),
                                   bytes=dest_path.stat().st_size)
    except OSError:
        _limpar_tmp(dest_tmp)
        return DownloadEntryResult(entry.kind, entry.video_id, entry.dest,
                                   "failed:erro_escrita")
    return DownloadEntryResult(entry.kind, entry.video_id, entry.dest, "ok",
                               sha1=conferido, bytes=tamanho)


def _gravar_manifesto(journal: Path, manifesto: dict) -> None:
    _atomic_write(
        journal / "manifesto.json",
        canonical_json(manifesto).encode("utf-8"),
        replace=True,
    )


def apply_downloads(
    root: Path | str,
    plan: DownloadPlan,
    *,
    confirm_sha1: str,
    adapters: Mapping[str, Downloader],
    run_id: str | None = None,
) -> DownloadApplyResult:
    """Aplica o plano confirmado; recusa total (0 adapter, 0 escrita) se divergir."""
    if not confirm_sha1 or confirm_sha1 != plan.plan_sha1:
        raise DownloadConfirmError(
            "confirm_divergente: --confirm não bate com o plan_sha1 do plano "
            f"({plan.plan_sha1}); refaça o dry-run e confirme o plano lido"
        )
    if _plan_sha1(plan.entries) != plan.plan_sha1:
        raise DownloadConfirmError(
            "confirm_divergente: entradas do plano não conferem com o "
            "plan_sha1; plano adulterado entre o dry-run e o apply"
        )
    raiz = Path(root)
    run_id = _safe_id(run_id) if run_id else (
        f"{datetime.now().astimezone():%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}"
    )
    journal = raiz / ".clippia" / "scraper" / "runs" / run_id
    try:
        journal.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        raise ValueError(f"run_ja_existe:{run_id} em {journal}") from exc
    manifesto: dict = {
        "run_id": run_id,
        "criado_em": datetime.now().astimezone().isoformat(timespec="seconds"),
        "plan_sha1": plan.plan_sha1,
        "plano": plan.to_dict(),
        "criados": [],
        "resultados": [],
    }
    _gravar_manifesto(journal, manifesto)  # diário ANTES do primeiro download

    resultados: list[DownloadEntryResult] = []
    for entry in plan.entries:
        resultado = _aplicar_entrada(raiz, entry, adapters, run_id)
        resultados.append(resultado)
        manifesto["resultados"].append(asdict(resultado))
        if resultado.status == "ok":
            manifesto["criados"].append({
                "dest": resultado.dest, "sha1": resultado.sha1,
                "bytes": resultado.bytes, "kind": resultado.kind,
                "video_id": resultado.video_id,
            })
        _gravar_manifesto(journal, manifesto)
    return DownloadApplyResult(run_id=run_id, plan_sha1=plan.plan_sha1,
                               entries=tuple(resultados), journal_path=journal)


def rollback_downloads(root: Path | str, run_id: str) -> DownloadRollbackResult:
    """Apaga SÓ os arquivos que o run criou (manifesto), sob ``bruto/``."""
    raiz = Path(root)
    try:
        run_id_seguro = _safe_id(run_id or "")
    except ValueError as exc:
        raise ValueError(f"run_id_invalido:{run_id!r}") from exc
    journal = raiz / ".clippia" / "scraper" / "runs" / run_id_seguro
    manifesto_p = journal / "manifesto.json"
    if not manifesto_p.is_file():
        raise ValueError(f"run_nao_encontrado:{run_id_seguro} em {journal.parent}")
    try:
        manifesto = json.loads(manifesto_p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"manifesto_ilegivel:{manifesto_p}: {exc}") from exc
    criados = manifesto.get("criados") if isinstance(manifesto, dict) else None
    if not isinstance(criados, list):
        raise ValueError(f"manifesto_sem_criados:{manifesto_p}")
    # Pré-validação inteira: manifesto adulterado não apaga nada.
    for item in criados:
        dest = item.get("dest") if isinstance(item, dict) else None
        sha1_reg = item.get("sha1") if isinstance(item, dict) else None
        if not _dest_rel_valido(dest):
            raise ValueError(
                f"rollback_destino_invalido:{dest!r}; nada foi removido"
            )
        if not isinstance(sha1_reg, str) or len(sha1_reg) != 40:
            raise ValueError(
                f"rollback_manifesto_invalido: sha1 ausente p/ {dest!r}; "
                "nada foi removido"
            )
    removidos: list[str] = []
    ausentes: list[str] = []
    preservados: list[str] = []
    for item in criados:
        dest = item["dest"]
        alvo = raiz / dest
        if not alvo.is_file():
            ausentes.append(dest)
            continue
        if _sha1_arquivo(alvo) != item["sha1"]:
            preservados.append(dest)  # divergiu do run: não é mais só do run
            continue
        try:
            alvo.unlink()
        except OSError as exc:
            raise ValueError(f"rollback_falha_remocao:{dest}: {exc}") from exc
        removidos.append(dest)
    bruto = raiz / "bruto"
    if bruto.is_dir():
        for tmp in bruto.glob(f".*.dl-{run_id_seguro}.tmp"):
            _limpar_tmp(tmp)
    return DownloadRollbackResult(run_id=run_id_seguro, removidos=tuple(removidos),
                                  ausentes=tuple(ausentes),
                                  preservados=tuple(preservados))
