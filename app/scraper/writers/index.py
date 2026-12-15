"""Índice derivado da prateleira (RF21): ``index.yaml`` 1 linha por pasta viva.

Nunca é fonte de verdade — nasce do canônico ``atual.json`` de cada pasta
(``ShelfFolder.campanha`` é derivado dele em `shelf.ler_pastas`; o
``campanha.yaml`` em disco é só render) + ``decisao.yaml`` + ``historico.jsonl``
e é regenerado pelo tick (manutenção local, mesmo sem sessão). Escrita só
quando os bytes mudam, então tick repetido sem mudança de pasta produz sha1
estável.

Ordenação fixa (testada): candidatas primeiro, aprovadas depois, rejeitadas
por último; dentro do grupo: orçamento restante desc (None por último), CPM
máx desc (None por último), ``external_id`` crescente.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping, Sequence

from ..shelf import ShelfFolder
from ..vault import _atomic_write

INDICE_HEADER = "# Gerado: scraper campaign/1 (índice derivado da prateleira — não editar)"
_RANK_DECISAO = {"candidata": 0, "aprovada": 1, "rejeitada": 2}


def _int_or_none(valor: Any) -> int | None:
    if isinstance(valor, bool) or valor is None:
        return None
    if isinstance(valor, int):
        return valor
    if isinstance(valor, str) and valor.strip().lstrip("-").isdigit():
        return int(valor.strip())
    return None


def _momento(valor: Any) -> datetime | None:
    if not isinstance(valor, str) or not valor.strip():
        return None
    texto = valor.strip()
    try:
        momento = datetime.fromisoformat(texto[:-1] + "+00:00" if texto.endswith("Z") else texto)
    except ValueError:
        return None
    if momento.tzinfo is None:
        momento = momento.astimezone()
    return momento


def _cpm_max(campanha: Mapping[str, Any]) -> int | None:
    explicito = _int_or_none(campanha.get("cpm_max_rate_cents"))
    if explicito is not None:
        return explicito
    candidatos: list[int] = []
    payout = campanha.get("payout")
    if isinstance(payout, list):
        for row in payout:
            if isinstance(row, Mapping):
                valor = _int_or_none(row.get("cpm_cents"))
                if valor is not None:
                    candidatos.append(valor)
                for pais in row.get("by_country") or []:
                    if isinstance(pais, Mapping):
                        valor_pais = _int_or_none(pais.get("cpm_cents"))
                        if valor_pais is not None:
                            candidatos.append(valor_pais)
    return max(candidatos) if candidatos else None


def _restante(campanha: Mapping[str, Any]) -> int | None:
    budget = campanha.get("budget")
    if not isinstance(budget, Mapping):
        return None
    restante = _int_or_none(budget.get("remaining_cents"))
    if restante is not None:
        return restante
    total = _int_or_none(budget.get("total_cents"))
    gasto = _int_or_none(budget.get("spent_cents"))
    return total - gasto if total is not None and gasto is not None else None


def _progresso(campanha: Mapping[str, Any]) -> int | None:
    explicito = _int_or_none(campanha.get("budget_progress_bps"))
    if explicito is not None:
        return explicito
    budget = campanha.get("budget")
    if not isinstance(budget, Mapping):
        return None
    total = _int_or_none(budget.get("total_cents"))
    gasto = _int_or_none(budget.get("spent_cents"))
    if total is None or gasto is None or total <= 0:
        return None
    return gasto * 10_000 // total


def entrada_indice(folder: ShelfFolder, *, stale_after_hours: float, now: datetime) -> dict[str, Any]:
    """Uma linha RF21 derivada de uma pasta viva legível."""
    campanha = folder.campanha
    decisao = str(folder.decisao.get("status") or "candidata")
    ultimo = _momento(folder.last_ok_at)
    if ultimo is None:
        stale = True  # sem coleta OK conhecida = a mais stale possível
    else:
        referencia = now if now.tzinfo is not None else now.astimezone()
        stale = (referencia - ultimo).total_seconds() > float(stale_after_hours) * 3600
    agency = campanha.get("agency")
    return {
        "external_id": folder.external_id,
        "title": str(campanha.get("title") or ""),
        "agency": str(agency.get("name") or "") if isinstance(agency, Mapping) else str(agency or ""),
        "category": str(campanha.get("category") or ""),
        "cpm_max_cents": _cpm_max(campanha),
        "budget_remaining_cents": _restante(campanha),
        "budget_progress_bps": _progresso(campanha),
        "participants": _int_or_none(campanha.get("participants")) or 0,
        "status": str(campanha.get("status") or ""),
        "decision": decisao,
        "pronta_para_promover": decisao == "aprovada",
        "captured_at": campanha.get("captured_at") if isinstance(campanha.get("captured_at"), str) else None,
        "last_ok_at": folder.last_ok_at,
        "stale": stale,
    }


def _chave_ordenacao(entrada: Mapping[str, Any]) -> tuple:
    rank = _RANK_DECISAO.get(str(entrada.get("decision")), 0)
    restante = entrada.get("budget_remaining_cents")
    cpm = entrada.get("cpm_max_cents")
    return (
        rank,
        0 if restante is not None else 1,
        -(restante or 0),
        0 if cpm is not None else 1,
        -(cpm or 0),
        str(entrada.get("external_id") or ""),
    )


def render_index(folders: Sequence[ShelfFolder], *, stale_after_hours: float, now: datetime) -> str:
    """Texto completo do ``index.yaml`` (cabeçalho + lista ordenada)."""
    import yaml

    entradas = [entrada_indice(f, stale_after_hours=stale_after_hours, now=now) for f in folders]
    entradas.sort(key=_chave_ordenacao)
    corpo = yaml.safe_dump({"campanhas": entradas}, sort_keys=False, allow_unicode=True)
    return f"{INDICE_HEADER}\n{corpo}"


@dataclass(frozen=True)
class IndexResult:
    path: Path
    changed: bool


def write_index(
    shelf_root: Path | str,
    folders: Sequence[ShelfFolder] | None = None,
    *,
    stale_after_hours: float = 3.0,
    now: datetime | None = None,
    dry_run: bool = False,
) -> IndexResult:
    """Escreve ``index.yaml`` só se os bytes mudam (dry-run = plano, zero disco).

    Sem ``folders`` explícitos, relê a prateleira com ``shelf.ler_pastas``.
    """
    raiz = Path(shelf_root)
    if folders is None:
        from ..shelf import ler_pastas

        folders, _ = ler_pastas(raiz)
    texto = render_index(folders, stale_after_hours=stale_after_hours,
                         now=now or datetime.now().astimezone())
    caminho = raiz / "index.yaml"
    dados = texto.encode("utf-8")
    if caminho.is_file() and caminho.read_bytes() == dados:
        return IndexResult(path=caminho, changed=False)
    if not dry_run:
        _atomic_write(caminho, dados, replace=True)
    return IndexResult(path=caminho, changed=True)
