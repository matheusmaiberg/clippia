"""Expurgo da prateleira (F11, RF22/§7.12.5): apagar pasta + tombstone.

Alvos (nunca pasta ``aprovada``):

- ``decisao.status == rejeitada`` (decisão do usuário; vale na manutenção
  local do tick, mesmo sem sessão);
- encerrada confirmada: a observação atual (``atual.json``) E a observação
  anterior distinta do ``historico.jsonl`` encerradas — ``status`` não-vazio
  e ``!= active``, ou restante ``<= 0``, ou progresso ``>= 10000`` bps.
  Observações são as entradas do histórico em ordem + o atual, deduplicadas
  por ``captured_at`` (o atual repete a última entrada do histórico quando
  a coleta persiste os dois); menos de 2 observações distintas encerradas
  em sequência = não apaga (proteção contra payload parcial).

Validação por alvo antes de qualquer delete (caminho estrito sob a raiz,
id do atual == nome da pasta, decisão legível): divergente nomeia
``purge_refused:<id>:<motivo>``, fica intacta e NÃO bloqueia os demais
alvos (§7.12.5). Manifesto pré-delete em ``runs/purge-<run_id>.json``
(inventário + sha1 de cada arquivo dos alvos válidos); por alvo, o
``rmtree`` vem primeiro e a linha em ``descartadas.jsonl`` (append atômico
do vault) só depois do delete bem-sucedido — falha no meio vira
``purge_falhou:<id>:<code>`` nomeado, sem tombstone, e os demais alvos
seguem. Irreversível por desenho (D12): não há rollback de purge.
``dry_run=True`` é só o plano: zero escrita (nem manifesto, nem tombstone).
"""
from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from ..models import Campaign
from ..shelf import pasta_da_campanha
from ..vault import _atomic_write, append_jsonl_atomic

SCHEMA_MANIFesto = "clippia/scraper/purge-run/1"


def _sha1(dados: bytes) -> str:
    return hashlib.sha1(dados).hexdigest()


def _agora(clock: Callable[[], datetime] | None) -> datetime:
    return (clock or (lambda: datetime.now().astimezone()))()


@dataclass(frozen=True)
class PurgeResult:
    run_id: str
    ts: str
    dry_run: bool = False
    removidas: tuple[str, ...] = ()
    tombstones: tuple[dict[str, Any], ...] = ()
    recusadas: tuple[str, ...] = ()
    falhas: tuple[str, ...] = ()
    manifest_path: Path | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id, "ts": self.ts, "dry_run": self.dry_run,
            "removidas": list(self.removidas),
            "tombstones": [dict(t) for t in self.tombstones],
            "recusadas": list(self.recusadas),
            "falhas": list(self.falhas),
            "manifest": str(self.manifest_path) if self.manifest_path else None,
        }


def _inteiro(valor: Any) -> int | None:
    if isinstance(valor, bool) or valor is None:
        return None
    if isinstance(valor, int):
        return valor
    if isinstance(valor, str) and valor.strip().lstrip("-").isdigit():
        return int(valor.strip())
    return None


@dataclass(frozen=True)
class _Observacao:
    captured_at: str | None
    status: str | None
    total: int | None
    spent: int | None
    remaining: int | None

    @property
    def progress_bps(self) -> int | None:
        if self.total is None or self.spent is None or self.total <= 0:
            return None
        return self.spent * 10_000 // self.total

    def encerrada(self) -> bool:
        if self.status and self.status != "active":
            return True
        if self.remaining is not None and self.remaining <= 0:
            return True
        return self.progress_bps is not None and self.progress_bps >= 10_000

    def reason(self) -> str:
        if self.status and self.status != "active":
            return "encerrada_status"
        return "encerrada_sem_orcamento"


def _observacao_de(registro: dict[str, Any]) -> _Observacao:
    budget = registro.get("budget") if isinstance(registro.get("budget"), dict) else {}
    total = _inteiro(budget.get("total_cents"))
    spent = _inteiro(budget.get("spent_cents"))
    remaining = _inteiro(budget.get("remaining_cents"))
    if remaining is None and total is not None and spent is not None:
        remaining = total - spent
    status_raw = registro.get("status")
    ts_raw = registro.get("captured_at")
    return _Observacao(
        captured_at=ts_raw.strip() if isinstance(ts_raw, str) and ts_raw.strip() else None,
        status=status_raw.strip().lower() if isinstance(status_raw, str) and status_raw.strip() else None,
        total=total, spent=spent, remaining=remaining)


def _ultimas_duas_encerradas(atual: _Observacao, historico: list[_Observacao]) -> bool:
    """Sequência distinta (por captured_at) termina em 2 encerradas consecutivas."""
    sequencia: list[_Observacao] = []
    vistos: set[str] = set()
    for obs in [*historico, atual]:
        chave = obs.captured_at or f"__obs_{len(sequencia)}"
        if chave in vistos:
            continue
        vistos.add(chave)
        sequencia.append(obs)
    if len(sequencia) < 2:
        return False
    return sequencia[-2].encerrada() and sequencia[-1].encerrada()


def _ler_decisao(pasta: Path) -> tuple[dict[str, Any] | None, str | None]:
    """(decisão, erro). Ausente = default candidata da F10, sem erro."""
    caminho = pasta / "decisao.yaml"
    if not caminho.is_file():
        return {"status": "candidata"}, None
    try:
        import yaml

        dados = yaml.safe_load(caminho.read_text(encoding="utf-8-sig"))
    except Exception:
        return None, "decisao_ilegivel"
    if not isinstance(dados, dict):
        return None, "decisao_ilegivel"
    status = str(dados.get("status") or "").strip().lower()
    if status not in ("candidata", "aprovada", "rejeitada"):
        return None, "decisao_status_invalido"
    dados = dict(dados)
    dados["status"] = status
    return dados, None


def _ler_historico(pasta: Path) -> list[_Observacao]:
    caminho = pasta / ".clippia" / "scraper" / "historico.jsonl"
    if not caminho.is_file():
        return []
    observacoes: list[_Observacao] = []
    try:
        linhas = caminho.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return []
    for linha in linhas:
        if not linha.strip():
            continue
        try:
            registro = json.loads(linha)
        except ValueError:
            continue
        if isinstance(registro, dict):
            observacoes.append(_observacao_de(registro))
    return observacoes


@dataclass(frozen=True)
class _Alvo:
    external_id: str
    pasta: Path
    reason: str
    campaign: Campaign


def purge_decided(shelf_root: Path | str, *, dry_run: bool = False,
                  clock: Callable[[], datetime] | None = None) -> PurgeResult:
    """Apaga (ou, em dry-run, só lista) as pastas decididas da prateleira.

    Validação por alvo antes de qualquer delete: divergente vira
    ``purge_refused:<id>:<motivo>`` no resultado, fica intacta e não
    bloqueia os alvos válidos. Falha de IO no delete de um alvo vira
    ``purge_falhou:<id>:<code>`` (sem tombstone p/ ele) e os demais
    seguem. Ver a docstring do módulo p/ a regra.
    """
    raiz = Path(shelf_root).resolve()
    agora = _agora(clock)
    ts = agora.isoformat(timespec="seconds")
    run_id = f"{agora:%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}"
    recusadas: list[str] = []
    alvos: list[_Alvo] = []

    if raiz.is_dir():
        for entrada in sorted(raiz.iterdir(), key=lambda p: p.name):
            if not entrada.is_dir() or entrada.name == "runs" or entrada.name.startswith("."):
                continue
            nome = entrada.name
            decisao, erro_decisao = _ler_decisao(entrada)
            status_decisao = decisao.get("status") if decisao else None
            atual_path = entrada / ".clippia" / "scraper" / "atual.json"
            campaign: Campaign | None = None
            erro_atual: str | None = None
            if atual_path.is_file():
                try:
                    campaign = Campaign.from_json(atual_path.read_text(encoding="utf-8-sig"))
                except Exception:
                    erro_atual = "atual_ilegivel"
            else:
                erro_atual = "atual_ausente"
            atual_obs = _observacao_de(campaign.to_dict()) if campaign else None
            encerrada = (
                atual_obs is not None
                and _ultimas_duas_encerradas(atual_obs, _ler_historico(entrada)))
            alvo_rejeitada = status_decisao == "rejeitada"
            if not alvo_rejeitada and not encerrada:
                continue
            if status_decisao == "aprovada":
                continue  # aprovada nunca é expurgada, mesmo encerrada
            # --- validação do alvo (antes de QUALQUER delete) ---
            if entrada.is_symlink():
                recusadas.append(f"purge_refused:{nome}:caminho_simbolico")
                continue
            if erro_decisao:
                recusadas.append(f"purge_refused:{nome}:{erro_decisao}")
                continue
            try:
                pasta = pasta_da_campanha(raiz, nome)
            except Exception:
                recusadas.append(f"purge_refused:{nome}:external_id_invalido")
                continue
            if pasta.resolve().parent != raiz or pasta.resolve() == raiz:
                recusadas.append(f"purge_refused:{nome}:fora_da_raiz")
                continue
            if erro_atual:
                recusadas.append(f"purge_refused:{nome}:{erro_atual}")
                continue
            assert campaign is not None and atual_obs is not None
            if campaign.external_id.strip() != nome:
                recusadas.append(f"purge_refused:{nome}:external_id_divergente")
                continue
            reason = "rejeitada_usuario" if alvo_rejeitada else atual_obs.reason()
            alvos.append(_Alvo(external_id=nome, pasta=pasta, reason=reason,
                               campaign=campaign))

    tombstones = tuple(
        {
            "external_id": alvo.external_id,
            "source": alvo.campaign.source,
            "reason": alvo.reason,
            "budget_total_cents": alvo.campaign.budget.total_cents,
            "budget_spent_cents": alvo.campaign.budget.spent_cents,
            "ts": ts,
            "run_id": run_id,
        }
        for alvo in alvos)
    if dry_run or not alvos:
        return PurgeResult(run_id=run_id, ts=ts, dry_run=dry_run,
                           removidas=tuple(a.external_id for a in alvos),
                           tombstones=tombstones, recusadas=tuple(recusadas),
                           manifest_path=None)

    manifesto = {
        "schema": SCHEMA_MANIFesto,
        "run_id": run_id,
        "ts": ts,
        "alvos": [
            {
                "external_id": alvo.external_id,
                "reason": alvo.reason,
                "budget_total_cents": alvo.campaign.budget.total_cents,
                "budget_spent_cents": alvo.campaign.budget.spent_cents,
                "arquivos": [
                    {"caminho": p.relative_to(alvo.pasta).as_posix(),
                     "sha1": _sha1(p.read_bytes()), "bytes": p.stat().st_size}
                    for p in sorted(alvo.pasta.rglob("*"), key=lambda x: x.as_posix())
                    if p.is_file()
                ],
            }
            for alvo in alvos
        ],
    }
    manifest_path = raiz / "runs" / f"purge-{run_id}.json"
    _atomic_write(manifest_path,
                  (json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
                  replace=True)

    removidas: list[str] = []
    tombstones_ok: list[dict[str, Any]] = []
    falhas: list[str] = []
    for alvo, tombstone in zip(alvos, tombstones):
        try:
            shutil.rmtree(alvo.pasta)
        except OSError as exc:
            codigo = str(getattr(exc, "code", "") or type(exc).__name__)
            falhas.append(f"purge_falhou:{alvo.external_id}:{codigo}")
            continue
        try:
            append_jsonl_atomic(raiz / "descartadas.jsonl", tombstone)
        except OSError as exc:
            codigo = str(getattr(exc, "code", "") or type(exc).__name__)
            falhas.append(f"purge_falhou:{alvo.external_id}:{codigo}")
            continue
        removidas.append(alvo.external_id)
        tombstones_ok.append(tombstone)
    return PurgeResult(run_id=run_id, ts=ts, dry_run=False,
                       removidas=tuple(removidas),
                       tombstones=tuple(tombstones_ok),
                       recusadas=tuple(recusadas), falhas=tuple(falhas),
                       manifest_path=manifest_path)
