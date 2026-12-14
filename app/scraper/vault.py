"""Vault por campanha com snapshots imutáveis e publicação atômica."""
from __future__ import annotations

import contextlib
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any, Iterator, Mapping

from .models import Campaign, canonical_json
from .ports import CampaignLocator

_ID_SEGURO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$")


def _safe_id(value: str) -> str:
    """Ids são nomes, nunca caminhos; impede sair do vault por ``..``/separador."""
    if value.endswith(".json"):
        value = value[:-5]
    if not _ID_SEGURO.fullmatch(value) or value in {".", ".."}:
        raise ValueError(f"id de artefato inválido: {value!r}")
    return value


def _atomic_write(path: Path, data: bytes, *, replace: bool) -> None:
    """Grava ao lado e publica atomicamente, sem deixar JSON parcial no destino.

    No Windows, ``rename`` falha se o destino imutável já existe. Em POSIX,
    hard-link + unlink oferece a mesma garantia de criar sem sobrescrever.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    try:
        with tmp.open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if replace:
            os.replace(tmp, path)
        elif os.name == "nt":
            os.rename(tmp, path)
        else:
            os.link(tmp, path)
            tmp.unlink()
    finally:
        if tmp.exists():
            tmp.unlink()


def _bytes_json(document: Any) -> bytes:
    return canonical_json(document).encode("utf-8")


@contextlib.contextmanager
def _interprocess_lock(lock_path: Path) -> Iterator[None]:
    """Lock de arquivo entre processos (byte-range), liberado ao fechar o fd.

    Necessário no Windows: o ``O_APPEND`` do CRT do Python não garante
    seek-para-o-fim a cada escrita entre processos. O lock protege apenas a
    escrita única da linha; em POSIX ele é redundante ao ``O_APPEND``.
    """
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(
        lock_path,
        os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0),
        0o666,
    )
    locked = False
    try:
        if os.name == "nt":
            import msvcrt

            if os.fstat(fd).st_size == 0:
                os.lseek(fd, 0, os.SEEK_SET)
                os.write(fd, b"0")
            deadline = time.monotonic() + 30.0
            while True:
                try:
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    locked = True
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"tempo esgotado no lock {lock_path}") from None
                    time.sleep(0.002)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX)
            locked = True
        yield
    finally:
        try:
            if locked and os.name == "nt":
                import msvcrt

                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            elif locked:
                import fcntl

                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def append_jsonl_atomic(path: Path, entry: Any) -> Path:
    """Anexa 1 linha JSONL via ``O_APPEND`` sob lock interprocesso (F11).

    Mesmo protocolo de ``SnapshotVault.append_history`` (uma escrita única +
    ``fsync``, porque o ``O_APPEND`` do CRT no Windows não é atômico entre
    processos) — reutilizado por ``descartadas.jsonl``/``promovidas.jsonl``
    da prateleira, que moram na raiz e não sob uma campanha.
    """
    line = _bytes_json(entry) + b"\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with _interprocess_lock(path.with_name(path.name + ".lock")):
        fd = os.open(
            path,
            os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0),
            0o666,
        )
        try:
            written = os.write(fd, line)
            if written != len(line):
                raise OSError(f"escrita parcial em {path}: {written}/{len(line)} bytes")
            os.fsync(fd)
        finally:
            os.close(fd)
    return path


class SnapshotVault:
    """Implementa ``SnapshotStore`` usando apenas a raiz devolvida pela porta."""

    def __init__(self, locator: CampaignLocator):
        self._locator = locator

    def root(self, campaign: str) -> Path:
        campaign_root = Path(self._locator.locate(campaign))
        return campaign_root / ".clippia" / "scraper"

    def snapshot_path(self, campaign: str, snapshot_id: str) -> Path:
        return self.root(campaign) / "snapshots" / f"{_safe_id(snapshot_id)}.json"

    def run_path(self, campaign: str, run_id: str) -> Path:
        return self.root(campaign) / "runs" / f"{_safe_id(run_id)}.json"

    def write_snapshot(
        self, campaign: str, snapshot_id: str, snapshot: Mapping[str, Any]
    ) -> Path:
        path = self.snapshot_path(campaign, snapshot_id)
        _atomic_write(path, _bytes_json(snapshot), replace=False)
        return path

    def write_current(self, campaign: str, current: Campaign | Mapping[str, Any]) -> Path:
        path = self.root(campaign) / "atual.json"
        _atomic_write(path, _bytes_json(current), replace=True)
        return path

    def append_history(self, campaign: str, entry: Campaign | Mapping[str, Any]) -> Path:
        """Acrescenta uma linha via ``O_APPEND``: uma escrita + ``fsync``.

        Sem reler/rewrite do arquivo. A escrita única fica sob lock
        interprocesso porque o ``O_APPEND`` do CRT no Windows não é atômico
        entre processos; em POSIX o lock é apenas redundante.
        """
        path = self.root(campaign) / "historico.jsonl"
        if isinstance(entry, Campaign):
            entry = {
                "budget": entry.budget.to_dict(),
                "captured_at": entry.captured_at,
                "participants": entry.participants,
                "raw_ref": entry.raw_ref,
                "status": entry.status,
            }
        return append_jsonl_atomic(path, entry)

    def write_run(self, campaign: str, run_id: str, run: Mapping[str, Any]) -> Path:
        """Atualiza o diário do mesmo run atomicamente; não toca outros run-ids."""
        path = self.run_path(campaign, run_id)
        _atomic_write(path, _bytes_json(run), replace=True)
        return path
