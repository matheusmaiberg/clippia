"""Portas do scraper: somente contratos, sem adaptadores ou dependências externas."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Mapping, Protocol, Sequence

if TYPE_CHECKING:
    from .models import Campaign


class BrowserProvider(Protocol):
    """Operações mínimas de leitura numa página já autenticada."""

    def navigate(self, url: str, *, timeout_ms: int = 30_000) -> None:
        """Navega uma única vez; bot-check/2FA é responsabilidade do adaptador sinalizar."""
        ...

    def inner_text(self, selector: str = "body") -> str:
        """Devolve o texto renderizado do seletor."""
        ...

    def links(self, selector: str = "a") -> list[dict[str, str]]:
        """Devolve links como ``{"href": ..., "text": ...}``."""
        ...

    def wait_for(self, selector: str, *, timeout_ms: int = 30_000) -> None:
        """Espera por condição, nunca por retry cego em loop."""
        ...

    def html(self, selector: str = "body") -> str:
        """Devolve o HTML renderizado do seletor (inclui RSC/React Query embutido)."""
        ...

    def fetch_json(self, url: str, payload: Mapping[str, Any] | None = None) -> Any:
        """GET JSON (``payload=None``) ou POST JSON (``payload`` dict) na sessão logada.

        Devolve o objeto já parseado (dict/list). É a porta da descoberta live
        (F10 fix round 1): o HTML inicial da listagem não traz os payloads dos
        cards — eles vêm da API de busca do CR, na mesma sessão do browser.
        """
        ...

    def wait_for_text(self, text: str | Sequence[str], *, timeout_ms: int = 30_000) -> None:
        """Espera um texto ficar visível; sequência = qualquer um satisfaz.

        Fix round 1 (Important 3): ``str`` continua aceito (compatível);
        sequência permite condição bilíngue (ex.: ``("Orçamento", "Budget")``)
        sem queimar o timeout inteiro na página no outro locale. No timeout
        o adaptador levanta ``TimeoutError``.
        """
        ...


@dataclass(frozen=True)
class FetchResponse:
    """Resposta transportável pela porta HTTP, sem expor cliente concreto."""

    status: int
    body: bytes
    headers: Mapping[str, str] = field(default_factory=dict)

    def text(self, encoding: str = "utf-8") -> str:
        return self.body.decode(encoding)


class Fetcher(Protocol):
    """HTTP simples para briefs e materiais; não contém cookies implícitos do browser."""

    def get(
        self,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        timeout_s: int = 30,
    ) -> FetchResponse:
        ...


class PostizReader(Protocol):
    """Leitura de canais; deliberadamente não oferece operação de publicação."""

    def list_groups(self) -> list[dict[str, Any]]:
        ...

    def list_integrations(self, group_id: str | None = None) -> list[dict[str, Any]]:
        ...


class CampaignLocator(Protocol):
    """Resolve a raiz da campanha fora do núcleo (settings + domínio do consumidor)."""

    def locate(self, reference: str) -> Path:
        """Retorna só a raiz; o vault acrescenta exclusivamente ``.clippia/scraper``."""
        ...


class SnapshotStore(Protocol):
    """Persistência usada pelo pipeline futuro, sem conhecer ``CampaignLocator``."""

    def write_snapshot(
        self, campaign: str, snapshot_id: str, snapshot: Mapping[str, Any]
    ) -> Path:
        ...

    def write_current(self, campaign: str, current: Campaign | Mapping[str, Any]) -> Path:
        ...

    def append_history(self, campaign: str, entry: Campaign | Mapping[str, Any]) -> Path:
        ...

    def write_run(self, campaign: str, run_id: str, run: Mapping[str, Any]) -> Path:
        ...


class DownloadError(RuntimeError):
    """Falha nomeada de adaptador de download; ``code`` é estável p/ o stage."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


@dataclass(frozen=True)
class DownloadRef:
    """O que baixar: ``kind`` + id, e a URL de origem sanitizada quando há."""

    kind: str
    video_id: str
    url: str = ""


@dataclass(frozen=True)
class DownloadResult:
    """Resumo do arquivo que o adaptador gravou em ``dest_tmp``."""

    bytes: int
    sha1: str


class Downloader(Protocol):
    """Baixa ``ref`` gravando em ``dest_tmp`` (arquivo temporário do stage).

    O adaptador nunca publica no destino final: quem chama renomeia,
    fsynca e registra sha1 — pré-existente jamais é sobrescrito ali.
    Falha levanta ``DownloadError`` com ``code`` nomeado.
    """

    def download(self, ref: DownloadRef, dest_tmp: Path) -> DownloadResult:
        ...


class CredentialProvider(Protocol):
    """RF13: credenciais ficam em memória e nunca entram em snapshots ou diários."""

    def get(self, item_id: str) -> Mapping[str, str]:
        """Busca um item por id; vault travado deve virar handoff no adaptador."""
        ...

    def get_totp(self, item_id: str) -> str:
        """Busca TOTP por id sem registrá-lo em log."""
        ...
