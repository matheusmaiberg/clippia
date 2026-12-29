"""Tick horário da prateleira (RF19/§7.12.2): cadeado, manutenção local,
refresh de candidatas, descoberta+filtro RF20+criação, índice e log do run.

Ordem de cada run: (1) cadeado em ``runs/.tick.lock`` (token do run; velho
pelo teto configurado é assumido); (2) manutenção local SEMPRE — valida as
pastas, aplica o expurgo F11 das decididas (rejeitada do usuário e
encerrada em 2 observações; pasta aprovada nunca é expurgada) e regenera o
índice se mudou, mesmo sem sessão; promoção continua passo explícito
separado (§7.12.4), nunca automática no tick; (3) sem provider navegável,
pula só a coleta
(``skipped_browser_unavailable`` nos contadores, sai 0); (4) refresh das
candidatas, a mais stale primeiro, teto próprio; (5) descoberta por termo,
dedupe nos 3 registros (pastas vivas, ``descartadas.jsonl`` tombstone,
``promovidas.jsonl``), filtro RF20, criação; (6) índice; (7) log do run.

Toda coleta passa pelo SnapshotStore em memória e só é persistida no vault
depois de aprovada pelo filtro (card reprovado não deixa pasta órfã).
``--dry-run`` é zero escrita em tudo (nem cadeado, nem índice, nem pastas):
a simulação nunca persiste. Provider e fetcher são injetados (precedente
postiz/fetcher) — não há adaptador live no repo.
"""
from __future__ import annotations

import json
import shutil
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from .config import ScraperConfig
from .models import Campaign, canonical_json
from .ports import BrowserProvider, Fetcher
from .shelf import (
    ShelfError,
    ShelfFolder,
    atualizar_capa,
    escrever_brief,
    escrever_projecao,
    garantir_decisao,
    ler_pastas,
    ler_registros_jsonl,
    pasta_da_campanha,
)
from .sources.contentrewards import (
    ContentRewardsCollector,
    CollectResult,
    canonical_campaign_url,
    external_id_from_url,
    mensagem_alvo_whop,
    whop_campaign_id,
)
from .sources.discover import DiscoverCard, coletar_discover
from .sources.org import coletar_campanhas_org, resolver_org_target
from core.ids import new_run_id
from core.timeparse import lock_fresh

from .vault import SnapshotVault, _atomic_write
from .writers.index import _momento, write_index
from .writers.purge import purge_decided

_SCHEMA_RUN = "clippia/scraper/tick-run/1"

CONTADORES_INICIAIS = (
    "discovered", "created", "resurrected", "refreshed", "refresh_failed",
    "coleta_falhou", "detail_fetches", "refresh_fetches",
    "skip_existente", "skip_promovida", "skip_tombstone",
    "teto_detalhe_excedido", "teto_novas_pastas_excedido",
    "group_match_divergente",
    "cpm_abaixo_piso", "cpm_desconhecido", "orcamento_restante_baixo", "progresso_alto",
    "status_inativo", "budget_missing", "orcamento_total_fora_da_faixa",
    "purged", "purge_refused", "purge_falhou",
    "skipped_locked", "skipped_browser_unavailable",
)


@dataclass
class TickResult:
    run_id: str
    status: str  # ok | skipped_locked | skipped_browser_unavailable | dry_run
    counters: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    created: list[str] = field(default_factory=list)
    refreshed: list[str] = field(default_factory=list)
    purged: list[str] = field(default_factory=list)
    index_changed: bool = False
    lock_takeover: bool = False
    dry_run: bool = False
    run_log_path: Path | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "status": self.status,
            "counters": dict(self.counters),
            "warnings": list(self.warnings),
            "created": list(self.created),
            "refreshed": list(self.refreshed),
            "purged": list(self.purged),
            "index_changed": self.index_changed,
            "lock_takeover": self.lock_takeover,
            "dry_run": self.dry_run,
            "run_log": str(self.run_log_path) if self.run_log_path else None,
        }


@dataclass(frozen=True)
class _Campos:
    cpm_max_rate_cents: int | None = None
    budget_total_cents: int | None = None
    budget_spent_cents: int | None = None
    budget_remaining_cents: int | None = None
    budget_progress_bps: int | None = None
    status: str | None = None


def _progresso(spent: int | None, total: int | None, payload: int | None) -> int | None:
    if payload is not None:
        return payload
    if spent is not None and total is not None and total > 0:
        return spent * 10_000 // total
    return None


def _campos_do_card(card: DiscoverCard) -> _Campos:
    return _Campos(
        cpm_max_rate_cents=card.cpm_max_rate_cents,
        budget_total_cents=card.budget_total_cents,
        budget_spent_cents=card.budget_spent_cents,
        budget_remaining_cents=card.budget_remaining_cents,
        budget_progress_bps=_progresso(
            card.budget_spent_cents, card.budget_total_cents, card.budget_progress_bps),
        status=card.status,
    )


def _campos_do_resultado(resultado: CollectResult) -> _Campos:
    camp = resultado.campaign
    total = camp.budget.total_cents
    spent = camp.budget.spent_cents
    return _Campos(
        cpm_max_rate_cents=resultado.cpm_max_rate_cents,
        budget_total_cents=total,
        budget_spent_cents=spent,
        budget_remaining_cents=total - spent,
        budget_progress_bps=_progresso(spent, total, resultado.budget_progress_bps),
        status=camp.status or None,
    )


def _faltam_campos(campos: _Campos) -> bool:
    """Campo que o filtro precisa e não tem: só detalhe decide (nunca chute).

    CPM 0 conta como ausente (rodada guillaume P1): payload real sem campo
    de CPM (sem cpmMaxRateCents/terms/payout com rate) parseia ``None`` e
    card sintético pode trazer 0 — nos dois casos só o detalhe pode provar
    um CPM; 0 nunca é "abaixo do piso" comprovado.
    """
    return (
        campos.cpm_max_rate_cents is None
        or campos.cpm_max_rate_cents == 0
        or campos.budget_total_cents is None
        or campos.budget_spent_cents is None
        or campos.status is None
    )


def _motivo_filtro(campos: _Campos, config: ScraperConfig) -> str | None:
    """RF20 na ordem nomeada; None = passou. Total ausente/zero é
    ``budget_missing`` e falha antes de qualquer leitura de progresso; em
    seguida a faixa inclusiva de orçamento total (só descoberta/criação —
    o refresh de pasta viva nem chama este filtro)."""
    if (campos.budget_total_cents is None or campos.budget_total_cents == 0
            or campos.budget_spent_cents is None or campos.budget_remaining_cents is None):
        return "budget_missing"
    if (campos.budget_total_cents < config.budget_total_min_cents
            or campos.budget_total_cents > config.budget_total_max_cents):
        return "orcamento_total_fora_da_faixa"
    if campos.status not in config.status_in:
        return "status_inativo"
    cpm_desconhecido = campos.cpm_max_rate_cents is None or campos.cpm_max_rate_cents == 0
    if not cpm_desconhecido and campos.cpm_max_rate_cents < config.cpm_max_min_cents:
        return "cpm_abaixo_piso"
    if campos.budget_remaining_cents < config.budget_remaining_min_cents:
        return "orcamento_restante_baixo"
    if (campos.budget_progress_bps is not None
            and campos.budget_progress_bps > config.budget_progress_max_bps):
        return "progresso_alto"
    if cpm_desconhecido:
        # CPM desconhecido pós-detalhe (P1, rodada guillaume): ausente/0 não
        # é piso furado comprovado — os demais filtros já passaram. O
        # chamador conta ``cpm_desconhecido`` e deixa a campanha entrar
        # como candidata (triagem humana na prateleira); só CPM real
        # abaixo do piso barra.
        return "cpm_desconhecido"
    return None


@dataclass(frozen=True)
class _ColetaFeita:
    """CollectResult + o snapshot cru capturado em memória p/ persistir depois."""

    resultado: CollectResult
    snapshot_id: str
    snapshot: Any


class _ShelfLocator:
    """CampaignLocator da prateleira: external_id -> pasta validada sob a raiz."""

    def __init__(self, shelf_root: Path):
        self._root = shelf_root

    def locate(self, reference: str) -> Path:
        return pasta_da_campanha(self._root, reference)


class _MemoryStore:
    """SnapshotStore em memória: a coleta nunca toca disco antes do filtro.

    O collector persiste snapshot/atual/histórico ao coletar; na prateleira,
    porém, card reprovado pelo detalhe não pode deixar pasta (filtro antes da
    pasta, RF20). Por isso TODA coleta do tick passa por aqui — dry-run ou
    não — e só vira escrita real (``_gravar_vault``) depois de aprovada.
    """

    def __init__(self):
        self.snapshots: dict[tuple[str, str], Any] = {}
        self.current: dict[str, Any] = {}
        self.history: list[Any] = []

    def _mem(self, campaign: str, nome: str) -> Path:
        return Path(campaign) / nome

    def write_snapshot(self, campaign, snapshot_id, snapshot):
        self.snapshots[(campaign, snapshot_id)] = snapshot
        return self._mem(campaign, f"snapshots/{snapshot_id}.json")

    def write_current(self, campaign, current):
        self.current[campaign] = current
        return self._mem(campaign, "atual.json")

    def append_history(self, campaign, entry):
        self.history.append(entry)
        return self._mem(campaign, "historico.jsonl")

    def write_run(self, campaign, run_id, run):
        return self._mem(campaign, f"runs/{run_id}.json")


def _codigo(exc: BaseException) -> str:
    code = str(getattr(exc, "code", "") or "")
    if code:
        return code
    # ValueError nomeado da org ("org_invalido: …" de resolver_org_target) —
    # o código estável é o prefixo antes dos dois-pontos.
    texto = str(exc)
    if texto.startswith("org_invalido:"):
        return "org_invalido"
    return type(exc).__name__


def _aviso_coleta(external_id: str, exc: BaseException) -> str:
    """``coleta_falhou:<id>:<codigo>`` estável; diagnóstico vai depois de ``|``.

    O código segue sendo só ``_codigo(exc)`` (prefixo idêntico ao de hoje);
    o resumo só-nomes/contagens que a coleta anexou (``exc.diagnostic``,
    ex.: ``payload_ausente``) entra no restante do mesmo warning — campo
    que o tick já registra — sem código novo por card.
    """
    base = f"coleta_falhou:{external_id}:{_codigo(exc)}"
    diagnostico = str(getattr(exc, "diagnostic", "") or "")
    return f"{base}|{diagnostico}" if diagnostico else base


def caminho_lock(shelf_root: Path | str) -> Path:
    """Caminho do cadeado do tick na prateleira (fonte única do nome)."""
    return Path(shelf_root) / "runs" / ".tick.lock"


def ler_lock(shelf_root: Path | str) -> tuple[str, datetime | None] | None:
    """``(token, criado)`` do cadeado; ``None`` = sem cadeado. Extraído de
    ``_Tick._ler_lock`` (mesma leitura) p/ o ``decide`` respeitar o cadeado
    sem instanciar um ``_Tick`` (F2 fix round 2)."""
    caminho = caminho_lock(shelf_root)
    if not caminho.is_file():
        return None
    token, criado = "", None
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8-sig"))
        if isinstance(dados, Mapping):
            token = str(dados.get("token") or "")
            criado = _momento(dados.get("created_at"))
    except (OSError, ValueError):
        pass
    if criado is None:
        try:
            criado = datetime.fromtimestamp(caminho.stat().st_mtime).astimezone()
        except OSError:
            criado = None
    return token, criado


def lock_fresco(shelf_root: Path | str, config: ScraperConfig,
                clock: Callable[[], datetime]) -> bool:
    """True = cadeado de outro run dentro do teto (não atropela)."""
    lido = ler_lock(shelf_root)
    if lido is None:
        return False
    _, criado = lido
    # Janela simétrica (core.timeparse.lock_fresh): criado None/ilegível =
    # fresco (conservador); futuro distante também expira.
    return lock_fresh(criado, clock(), config.lock_max_age_hours)


def _total_do_tombstone(registro: Mapping[str, Any]) -> int | None:
    valor = registro.get("budget_total_cents")
    if isinstance(valor, int) and not isinstance(valor, bool):
        return valor
    budget = registro.get("budget")
    if isinstance(budget, Mapping):
        total = budget.get("total_cents")
        if isinstance(total, int) and not isinstance(total, bool):
            return total
    return None


class _Tick:
    def __init__(self, shelf_root: Path, config: ScraperConfig, *,
                 provider: BrowserProvider | None, fetcher: Fetcher | None,
                 clock: Callable[[], datetime], dry_run: bool, run_id: str,
                 started_at: datetime):
        self.root = shelf_root
        self.config = config
        self.provider = provider
        self.fetcher = fetcher
        self.clock = clock
        self.dry_run = dry_run
        self.started_at = started_at
        self.result = TickResult(
            run_id=run_id, status="ok",
            counters={nome: 0 for nome in CONTADORES_INICIAIS},
            dry_run=dry_run)
        self.vivas: dict[str, ShelfFolder] = {}
        self.tombstones: dict[str, dict[str, Any]] = {}
        self.promovidas: set[str] = set()
        self.detail_fetches = 0
        self.new_folders = 0
        self._mem = _MemoryStore()
        self._vault = SnapshotVault(_ShelfLocator(shelf_root))
        self.collector = (
            ContentRewardsCollector(provider, self._mem, clock=clock, fetcher=fetcher)
            if provider is not None else None
        )

    # -- cadeado ------------------------------------------------------------
    def _lock_path(self) -> Path:
        return caminho_lock(self.root)

    def _ler_lock(self) -> tuple[str, datetime | None] | None:
        return ler_lock(self.root)

    def _lock_fresco(self) -> bool:
        return lock_fresco(self.root, self.config, self.clock)

    def _adquirir_lock(self) -> bool:
        """True = pode rodar. Fresco de outro = False (run pulada, sai 0).

        Aquisição e takeover são sempre por criação exclusiva (`replace=False`):
        o takeover remove o stale e grava sem sobrescrever — dois runs que
        assumem ao mesmo tempo não rodam juntos, quem perder relê o lock
        fresco do vencedor e sai `skipped_locked` (fix round 1).
        """
        caminho = self._lock_path()
        if caminho.is_file():
            if self._lock_fresco():
                return False
            lido = self._ler_lock()
            if not lido or not lido[0]:
                self.result.warnings.append("lock_ilegivel_assumido")
            if self.dry_run:
                self.result.lock_takeover = True
                return True
            try:
                caminho.unlink()
            except FileNotFoundError:
                pass  # outro run já removeu o stale; a criação exclusiva decide
            except OSError:
                return False
            try:
                self._gravar_lock(caminho, replace=False)
            except OSError:
                if self._lock_fresco():
                    return False  # perdeu a corrida p/ um lock fresco: pula
                self.result.warnings.append("lock_takeover_falhou")
                return False  # conservador: o próximo tick tenta de novo
            self.result.lock_takeover = True
            return True
        if self.dry_run:
            return True
        try:
            # Criação exclusiva: dois ticks que passam da checagem juntos não
            # escrevem os dois — o segundo enxerga o lock fresco e pula.
            self._gravar_lock(caminho, replace=False)
        except OSError:
            if self._lock_fresco():
                return False
            self.result.warnings.append("lock_criacao_falhou")
            return False
        return True

    def _gravar_lock(self, caminho: Path, *, replace: bool) -> None:
        dados = canonical_json({
            "created_at": self.clock().isoformat(timespec="seconds"),
            "run_id": self.result.run_id,
            "token": self.result.run_id,
        }).encode("utf-8")
        _atomic_write(caminho, dados, replace=replace)

    def _liberar_lock(self) -> None:
        if self.dry_run:
            return
        lido = self._ler_lock()
        if lido is not None and lido[0] == self.result.run_id:
            try:
                self._lock_path().unlink()
            except OSError:
                pass

    # -- registros ----------------------------------------------------------
    def _carregar_registros(self) -> None:
        tombstones, avisos = ler_registros_jsonl(self.root / "descartadas.jsonl")
        self.result.warnings.extend(avisos)
        for registro in tombstones:
            external_id = registro.get("external_id")
            if isinstance(external_id, str) and external_id.strip():
                self.tombstones[external_id.strip()] = registro  # última linha vence
        promovidas, avisos_p = ler_registros_jsonl(self.root / "promovidas.jsonl")
        self.result.warnings.extend(avisos_p)
        for registro in promovidas:
            external_id = registro.get("external_id")
            if isinstance(external_id, str) and external_id.strip():
                self.promovidas.add(external_id.strip())

    # -- coleta -------------------------------------------------------------
    def _coletar(self, external_id: str, url: str, *, contar_detalhe: bool = False) -> "_ColetaFeita":
        """Coleta em memória (zero disco); persistência é passo separado."""
        if contar_detalhe:
            self.detail_fetches += 1
            self.result.counters["detail_fetches"] += 1
        assert self.collector is not None
        antes = set(self._mem.snapshots)
        resultado = self.collector.collect(external_id, url)
        novas = [k for k in self._mem.snapshots if k not in antes and k[0] == external_id]
        snapshot_id, snapshot = novas[-1][1], self._mem.snapshots[novas[-1]]
        return _ColetaFeita(resultado=resultado, snapshot_id=snapshot_id, snapshot=snapshot)

    def _persistir_coleta(self, pasta: Path, coleta: "_ColetaFeita", *,
                          url_anterior: str = "", resurrected_from: str | None = None) -> None:
        resultado = coleta.resultado
        if not self.dry_run:
            external_id = resultado.campaign.external_id
            self._vault.write_snapshot(external_id, coleta.snapshot_id, coleta.snapshot)
            self._vault.write_current(external_id, resultado.campaign)
            self._vault.append_history(external_id, resultado.campaign)
        escrever_projecao(
            pasta, resultado.campaign,
            cpm_max_rate_cents=resultado.cpm_max_rate_cents,
            budget_progress_bps=resultado.budget_progress_bps,
            resurrected_from=resurrected_from, dry_run=self.dry_run)
        garantir_decisao(pasta, dry_run=self.dry_run)
        if resultado.briefs:
            escrever_brief(pasta, [b.text for b in resultado.briefs], dry_run=self.dry_run)
        capa = atualizar_capa(
            pasta, resultado.campaign.cover.url, self.fetcher,
            url_anterior=url_anterior, dry_run=self.dry_run)
        for aviso in capa.warnings:
            self.result.warnings.append(f"capa:{resultado.campaign.external_id}:{aviso}")

    # -- refresh ------------------------------------------------------------
    def _refresh(self, folders: list[ShelfFolder]) -> None:
        candidatas = [f for f in folders if f.decisao.get("status") == "candidata"]
        epoch = datetime(1, 1, 1, tzinfo=timezone.utc)
        candidatas.sort(key=lambda f: (_momento(f.last_ok_at) or epoch, f.external_id))
        teto = self.config.max_refresh_fetches_per_run
        for folder in candidatas[:teto]:
            self.result.counters["refresh_fetches"] += 1
            # URL/capa vêm do Campaign do atual.json (fonte única) — nunca da projeção.
            url = folder.campaign.url or canonical_campaign_url(folder.external_id)
            url_anterior = folder.campaign.cover.url
            try:
                coleta = self._coletar(folder.external_id, url)
                self._persistir_coleta(
                    folder.pasta, coleta, url_anterior=url_anterior,
                    resurrected_from=folder.campanha.get("resurrected_from")
                    if isinstance(folder.campanha.get("resurrected_from"), str) else None)
            except Exception as exc:
                # Coleta/persistência falhou: o último estado bom fica intacto
                # (a coleta foi em memória; nada foi publicado pela metade além
                # do que o vault já gravou atomicamente, se algo gravou).
                self.result.counters["refresh_failed"] += 1
                self.result.warnings.append(_aviso_coleta(folder.external_id, exc))
                continue
            self.result.counters["refreshed"] += 1
            self.result.refreshed.append(folder.external_id)

    # -- descoberta ---------------------------------------------------------
    def _descoberta(self) -> bool:
        """True se a sessão caiu na listagem (coleta pulada, manutenção valeu)."""
        vistos: set[str] = set()
        for term in self.config.searches:
            try:
                assert self.provider is not None
                listing = coletar_discover(self.provider, term)
            except Exception as exc:
                self.result.warnings.append(_aviso_coleta("discover", exc))
                return True
            self.result.warnings.extend(listing.warnings)
            for card in listing.cards:
                self.result.counters["discovered"] += 1
                if card.external_id in vistos:
                    continue
                vistos.add(card.external_id)
                self._processar_card(card)
        return False

    def _processar_card(self, card: DiscoverCard) -> None:
        external_id = card.external_id
        contadores = self.result.counters
        if card.grouped:
            contadores["group_match_divergente"] += 1
        try:
            pasta = pasta_da_campanha(self.root, external_id)
        except ShelfError as exc:
            self.result.warnings.append(f"{exc.code}:{external_id}")
            return
        if external_id in self.vivas or pasta.is_dir():
            # viva legível, quebrada ou criada neste run: nunca recria por cima
            contadores["skip_existente"] += 1
            return
        if external_id in self.promovidas:
            contadores["skip_promovida"] += 1
            return
        tombstone = self.tombstones.get(external_id)
        total_tombstone = _total_do_tombstone(tombstone) if tombstone else None
        if tombstone is not None and total_tombstone is None:
            # RF23 fail-closed (fix round 1): sem total legível no tombstone não
            # há como provar orçamento maior — nunca ressuscita, nem gasta detalhe.
            contadores["skip_tombstone"] += 1
            return
        campos_card = _campos_do_card(card)
        # Tombstone por card simples: total do card decide sem gastar detalhe.
        if (tombstone is not None and not card.grouped
                and campos_card.budget_total_cents is not None
                and total_tombstone is not None
                and campos_card.budget_total_cents <= total_tombstone):
            contadores["skip_tombstone"] += 1
            return
        if self.new_folders >= self.config.max_new_folders_per_run:
            contadores["teto_novas_pastas_excedido"] += 1
            return

        coleta: _ColetaFeita | None = None
        campos = campos_card
        precisa_detalhe = card.grouped or _faltam_campos(campos_card)
        if not precisa_detalhe:
            motivo = _motivo_filtro(campos_card, self.config)
            if motivo is not None:
                contadores[motivo] += 1
                return
            precisa_detalhe = True  # detalhe da criação (conta no teto de descoberta)
        if precisa_detalhe:
            if self.detail_fetches >= self.config.max_detail_fetches_per_run:
                contadores["teto_detalhe_excedido"] += 1
                return
            try:
                coleta = self._coletar(external_id, card.url, contar_detalhe=True)
            except Exception as exc:
                contadores["coleta_falhou"] += 1
                self.result.warnings.append(_aviso_coleta(external_id, exc))
                return
            campos = _campos_do_resultado(coleta.resultado)
        # Tombstone confirmado pelo detalhe (agrupado/totais refeitos aqui).
        if tombstone is not None and total_tombstone is not None:
            total_detalhe = campos.budget_total_cents
            if total_detalhe is None or total_detalhe <= total_tombstone:
                if total_detalhe is not None:
                    contadores["skip_tombstone"] += 1
                    return
        motivo = _motivo_filtro(campos, self.config)
        if motivo == "cpm_desconhecido":
            # P1: desconhecido ≠ reprovado — conta à parte e segue p/ criação
            # como candidata (os demais filtros já passaram acima).
            contadores["cpm_desconhecido"] += 1
        elif motivo is not None:
            contadores[motivo] += 1
            return
        assert coleta is not None
        resurrect = None
        if tombstone is not None:
            ts = tombstone.get("ts")
            resurrect = ts if isinstance(ts, str) and ts.strip() else None
            contadores["resurrected"] += 1
        try:
            self._persistir_coleta(pasta, coleta, resurrected_from=resurrect)
        except Exception as exc:
            contadores["coleta_falhou"] += 1
            self.result.warnings.append(_aviso_coleta(external_id, exc))
            if not self.dry_run:
                # Pasta parcial criada NESTE run não fica: sem projeção/decisão
                # ela viraria quebrada eterna (dedupe por is_dir bloquearia a
                # recriação no tick seguinte). Apaga só o que este run criou.
                shutil.rmtree(pasta, ignore_errors=True)
            return
        self.new_folders += 1
        contadores["created"] += 1
        self.result.created.append(external_id)
        self.vivas[external_id] = ShelfFolder(
            external_id=external_id, pasta=pasta,
            campanha={}, decisao={"status": "candidata"},
            campaign=coleta.resultado.campaign)

    # -- expurgo F11 (manutenção local) ---------------------------------------
    def _expurgar(self, folders: list[ShelfFolder]) -> list[ShelfFolder]:
        """Purge das decididas antes do índice; dry-run só relata (zero escrita).

        Roda na manutenção local (passo 2): a rejeitada do usuário nunca
        espera sessão, e a encerrada lê observações já persistidas pelo
        vault. Expurgada (ou planejada, em dry-run) sai das listas do run —
        sem isso a manutenção da projeção recriaria a pasta apagada.
        """
        try:
            resultado = purge_decided(self.root, dry_run=self.dry_run, clock=self.clock)
        except Exception as exc:
            self.result.warnings.append(f"purge_falhou:{_codigo(exc)}")
            return folders
        self.result.warnings.extend(resultado.recusadas)
        self.result.warnings.extend(resultado.falhas)
        self.result.counters["purge_falhou"] += len(resultado.falhas)
        # Tombstone deste run entra no dict em memória: sem isso a descoberta
        # do MESMO tick recriaria a pasta recém-expurgada como candidata.
        for tombstone in resultado.tombstones:
            external_id = tombstone.get("external_id")
            if isinstance(external_id, str) and external_id.strip():
                self.tombstones[external_id.strip()] = dict(tombstone)
        self.result.counters["purged"] += len(resultado.removidas)
        self.result.counters["purge_refused"] += len(resultado.recusadas)
        self.result.purged.extend(resultado.removidas)
        if self.dry_run:
            if not resultado.removidas:
                return folders
            purgadas = set(resultado.removidas)
            return [f for f in folders if f.external_id not in purgadas]
        # Re-deriva do disco: pasta purgada (ou parcial de um purge que
        # falhou) nunca volta pela lista velha — sem isto a manutenção de
        # projeções recriaria a pasta só com campanha.yaml (zombie).
        novas, avisos = ler_pastas(self.root)
        for aviso in avisos:
            if aviso not in self.result.warnings:
                self.result.warnings.append(aviso)
        return novas

    # -- manutenção da projeção ----------------------------------------------
    def _manutencao_projecoes(self, folders: list[ShelfFolder]) -> None:
        """Regenera `campanha.yaml` a partir do atual quando ausente/divergente.

        A projeção é render do canônico (fix round 1): editada à mão ou
        apagada, a manutenção local (sempre, mesmo sem sessão) a repõe dos
        bytes do `Campaign` — `resurrected_from` existente é preservado.
        """
        import yaml

        for folder in folders:
            resurrect = None
            caminho = folder.pasta / "campanha.yaml"
            if caminho.is_file():
                try:
                    dados = yaml.safe_load(caminho.read_text(encoding="utf-8-sig"))
                except Exception:
                    dados = None
                if isinstance(dados, Mapping) and isinstance(dados.get("resurrected_from"), str):
                    resurrect = dados["resurrected_from"]
            try:
                escrever_projecao(
                    folder.pasta, folder.campaign,
                    resurrected_from=resurrect, dry_run=self.dry_run)
            except Exception as exc:
                self.result.warnings.append(
                    f"projecao_falhou:{folder.external_id}:{_codigo(exc)}")

    # -- índice / log ---------------------------------------------------------
    def _regenerar_indice(self) -> None:
        folders, avisos = ler_pastas(self.root)
        for aviso in avisos:
            if aviso not in self.result.warnings:
                self.result.warnings.append(aviso)
        indice = write_index(
            self.root, folders, stale_after_hours=self.config.stale_after_hours,
            now=self.clock(), dry_run=self.dry_run)
        self.result.index_changed = indice.changed

    def _escrever_log(self) -> None:
        caminho = self.root / "runs" / f"{self.result.run_id}.json"
        documento = {
            "schema": _SCHEMA_RUN,
            **self.result.to_dict(),
            "run_log": None,
            "started_at": self.started_at.isoformat(timespec="seconds"),
            "dry_run": self.dry_run,
        }
        _atomic_write(caminho, (canonical_json(documento) + "\n").encode("utf-8"), replace=True)
        self.result.run_log_path = caminho

    # -- run ------------------------------------------------------------------
    def executar(self) -> TickResult:
        if not self._adquirir_lock():
            self.result.status = "skipped_locked"
            self.result.counters["skipped_locked"] = 1
            if not self.dry_run:
                self._escrever_log()
            return self.result
        try:
            folders, avisos = ler_pastas(self.root)
            self.result.warnings.extend(avisos)
            self.vivas = {f.external_id: f for f in folders}
            self._carregar_registros()
            folders = self._expurgar(folders)
            self.vivas = {f.external_id: f for f in folders}
            self._manutencao_projecoes(folders)
            if self.provider is None:
                self.result.status = "dry_run" if self.dry_run else "skipped_browser_unavailable"
                self.result.counters["skipped_browser_unavailable"] = 1
                self._regenerar_indice()
                if not self.dry_run:
                    self._escrever_log()
                return self.result
            self._refresh(folders)
            sessao_caiu = self._descoberta()
            if sessao_caiu and not self.result.refreshed and self.detail_fetches == 0:
                self.result.counters["skipped_browser_unavailable"] = 1
                if not self.dry_run:
                    self.result.status = "skipped_browser_unavailable"
            if self.dry_run:
                self.result.status = "dry_run"
            self._regenerar_indice()
            if not self.dry_run:
                self._escrever_log()
            return self.result
        finally:
            self._liberar_lock()


def run_tick(
    shelf_root: Path | str,
    config: ScraperConfig | None = None,
    *,
    provider: BrowserProvider | None = None,
    fetcher: Fetcher | None = None,
    clock: Callable[[], datetime] | None = None,
    dry_run: bool = False,
) -> TickResult:
    """Executa um tick completo (§7.12.2) e devolve contadores + listas.

    ``provider=None`` = sessão indisponível: manutenção local roda, coleta
    pula, run sai ``skipped_browser_unavailable``. ``dry_run=True`` não
    escreve nada (nem cadeado) e simula criação/refresh sobre store em memória.
    """
    moment_clock = clock or (lambda: datetime.now().astimezone())
    agora = moment_clock()
    run_id = new_run_id(agora)
    tick = _Tick(Path(shelf_root), config or ScraperConfig(), provider=provider,
                 fetcher=fetcher, clock=moment_clock, dry_run=dry_run, run_id=run_id,
                 started_at=agora)
    return tick.executar()


def external_id_do_target(target: str) -> str:
    """UUID do target (URL CR ou id puro); Whop = erro nomeado com o caminho certo; sem UUID = erro nomeado, zero escrita."""
    texto = str(target or "").strip()
    if whop_campaign_id(texto):
        raise ValueError(mensagem_alvo_whop(texto))
    achado = external_id_from_url(texto) or external_id_from_url(f"/c/campaigns/{texto}")
    if achado is None:
        raise ValueError(f"target_invalido: sem UUID de campanha (URL CR ou id puro): {target!r}")
    return validar_id(achado)


def validar_id(external_id: str) -> str:
    """Valida o id como nome de pasta da prateleira (erro nomeado do shelf)."""
    from .shelf import validar_external_id

    return validar_external_id(external_id)


def run_collect_url(
    shelf_root: Path | str,
    target: str,
    *,
    config: ScraperConfig | None = None,
    provider: BrowserProvider,
    fetcher: Fetcher | None = None,
    clock: Callable[[], datetime] | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Coleta de UMA URL explícita do usuário p/ a prateleira (P3, rodada guillaume).

    URL colada pelo humano é intenção explícita: NÃO passa pelo filtro RF20
    de descoberta (nem CPM, nem teto de pastas novas) — o ``_Tick`` é usado
    só como motor de coleta/persistência (vault snapshot/atual/histórico,
    projeção ``campanha.yaml``, ``decisao.yaml`` candidata, brief, capa) e o
    índice é regenerado ao fim. Dedupe: pasta já existente ⇒ relatório
    ``ja_existente`` com **zero escrita e zero navegação** (nem o provider é
    tocado). Sem cadeado do tick: a escrita é pontual/atômica por arquivo
    (mesma superfície do ``decide``); um tick concorrente pode regenerar o
    índice por cima, sem corromper a pasta criada aqui.
    """
    raiz = Path(shelf_root)
    external_id = external_id_do_target(target)
    pasta = pasta_da_campanha(raiz, external_id)
    if pasta.is_dir():
        return {
            "external_id": external_id,
            "status": "ja_existente",
            "pasta": str(pasta),
            "dry_run": dry_run,
            "index_changed": False,
            "warnings": [],
        }
    moment_clock = clock or (lambda: datetime.now().astimezone())
    agora = moment_clock()
    tick = _Tick(raiz, config or ScraperConfig(), provider=provider, fetcher=fetcher,
                 clock=moment_clock, dry_run=dry_run,
                 run_id=f"collect-{agora:%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}",
                 started_at=agora)
    coleta = tick._coletar(external_id, canonical_campaign_url(external_id))
    try:
        tick._persistir_coleta(pasta, coleta)
    except Exception:
        if not dry_run:
            shutil.rmtree(pasta, ignore_errors=True)  # parcial deste collect não fica
        raise
    if not dry_run:
        tick._regenerar_indice()
    resultado = coleta.resultado
    return {
        "external_id": external_id,
        "status": "dry_run" if dry_run else "coletada",
        "pasta": str(pasta),
        "titulo": resultado.campaign.title,
        "snapshot_ref": resultado.snapshot_ref,
        "snapshot_path": str(resultado.snapshot_path),
        "dry_run": dry_run,
        "index_changed": tick.result.index_changed,
        "warnings": list(tick.result.warnings) + list(resultado.warnings),
    }


def _rotulo_da_pasta(pasta: Path) -> tuple[str, str, str, str]:
    """(título, status, agência, slug da agência) do atual.json; ilegível = ("","","","")."""
    atual = pasta / ".clippia" / "scraper" / "atual.json"
    if not atual.is_file():
        return "", "", "", ""
    try:
        campaign = Campaign.from_json(atual.read_text(encoding="utf-8-sig"))
    except Exception:
        return "", "", "", ""
    agency = campaign.agency
    return (
        campaign.title or "", campaign.status or "",
        str(getattr(agency, "name", "") or ""), str(getattr(agency, "slug", "") or ""),
    )


def run_collect_orgs(
    shelf_root: Path | str,
    targets: Sequence[str],
    *,
    config: ScraperConfig | None = None,
    provider: BrowserProvider,
    fetcher: Fetcher | None = None,
    clock: Callable[[], datetime] | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Baixa TODAS as campanhas de uma ou mais organizações p/ a prateleira.

    Irmã do ``run_collect_url`` em escala de organização: slug/URL explícito
    é intenção do usuário, então NÃO há filtro RF20 (orçamento/CPM/status)
    nem tetos da descoberta (pastas/detalhe/refresh) — toda campanha listada
    na página/API da org entra, ativa ou pausada. Cada campanha cai no MESMO
    pipeline do collect individual (``_Tick._coletar`` em memória +
    ``_persistir_coleta``: vault snapshot/atual/histórico, projeção
    ``campanha.yaml``, ``decisao.yaml`` candidata — mesma convenção do
    collect p/ o expurgo F11 — brief, capa), com UM motor só p/ as N
    campanhas e índice regenerado uma vez ao fim. Dedupe: pasta existente
    ⇒ ``ja_existente`` com zero escrita naquela campanha; falha numa
    campanha (ou na listagem de uma org) é nomeada no relatório e NÃO
    aborta as demais. Sem cadeado do tick (mesma superfície atômica do
    collect). ``targets`` vazio aqui = erro nomeado (a lista de
    ``settings/scraper.yaml`` é resolvida pelo CLI, não por este motor).
    """
    raiz = Path(shelf_root)
    brutos = [str(t).strip() for t in targets if str(t).strip()]
    if not brutos:
        raise ValueError(
            "collect_org_sem_alvos: nenhum slug/URL de organização "
            "(passe argumentos ou configure collect_org.organizations em settings/scraper.yaml)")
    moment_clock = clock or (lambda: datetime.now().astimezone())
    agora = moment_clock()
    tick = _Tick(raiz, config or ScraperConfig(), provider=provider, fetcher=fetcher,
                 clock=moment_clock, dry_run=dry_run,
                 run_id=f"collect-org-{agora:%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}",
                 started_at=agora)

    resolvidas: list[tuple[str, str]] = []
    vistos_slug: set[str] = set()
    orgs_relatorio: list[dict[str, Any]] = []
    for bruto in brutos:
        try:
            slug, url = resolver_org_target(bruto)
        except ValueError as exc:
            orgs_relatorio.append({
                "slug": "", "url": "", "organization_id": None, "source": "",
                "public_total": None, "campaigns_launched": None,
                "total_encontradas": 0, "criadas": 0, "ja_existentes": 0,
                "falhas": [{"external_id": "", "titulo": bruto, "erro": _codigo(exc)}],
                "campanhas": [], "warnings": [str(exc)],
            })
            continue
        if slug in vistos_slug:
            continue  # mesma org repetida na chamada: baixa uma vez só
        vistos_slug.add(slug)
        resolvidas.append((slug, url))

    for slug, url in resolvidas:
        relatorio: dict[str, Any] = {
            "slug": slug, "url": url, "organization_id": None, "source": "",
            "public_total": None, "campaigns_launched": None,
            "total_encontradas": 0, "criadas": 0, "ja_existentes": 0,
            "falhas": [], "campanhas": [], "warnings": [],
        }
        orgs_relatorio.append(relatorio)
        try:
            listing = coletar_campanhas_org(provider, url)
        except Exception as exc:
            detalhe = str(getattr(exc, "diagnostic", "") or "") or str(exc)
            relatorio["falhas"].append(
                {"external_id": "", "titulo": slug, "erro": _codigo(exc)})
            relatorio["warnings"].append(
                f"org_falhou:{slug}:{_codigo(exc)}|{detalhe[:300]}")
            continue
        relatorio["organization_id"] = listing.organization_id
        relatorio["source"] = listing.source
        relatorio["public_total"] = listing.public_total
        relatorio["campaigns_launched"] = listing.campaigns_launched
        relatorio["warnings"].extend(listing.warnings)
        relatorio["total_encontradas"] = len(listing.refs)
        for ref in listing.refs:
            entrada: dict[str, Any] = {
                "external_id": ref.external_id, "titulo": ref.title,
                "status": ref.status or "", "agency": "", "agency_slug": "",
                "resultado": "", "erro": "",
            }
            try:
                pasta = pasta_da_campanha(raiz, ref.external_id)
            except Exception as exc:
                entrada["resultado"] = "falha"
                entrada["erro"] = _codigo(exc)
                relatorio["falhas"].append({
                    "external_id": ref.external_id, "titulo": ref.title,
                    "erro": _codigo(exc)})
                continue
            if pasta.is_dir():
                titulo, status, agency, agency_slug = _rotulo_da_pasta(pasta)
                entrada.update(titulo=titulo or ref.title, status=status or ref.status or "",
                               agency=agency, agency_slug=agency_slug,
                               resultado="ja_existente")
                relatorio["ja_existentes"] += 1
                relatorio["campanhas"].append(entrada)
                continue
            try:
                coleta = tick._coletar(ref.external_id, ref.url)
                tick._persistir_coleta(pasta, coleta)
            except Exception as exc:
                if not dry_run:
                    shutil.rmtree(pasta, ignore_errors=True)  # parcial desta campanha não fica
                entrada["resultado"] = "falha"
                entrada["erro"] = _codigo(exc)
                relatorio["falhas"].append({
                    "external_id": ref.external_id, "titulo": ref.title,
                    "erro": _codigo(exc)})
                relatorio["warnings"].append(_aviso_coleta(ref.external_id, exc))
                relatorio["campanhas"].append(entrada)
                continue
            campaign = coleta.resultado.campaign
            entrada.update(
                titulo=campaign.title or ref.title,
                status=campaign.status or ref.status or "",
                agency=str(getattr(campaign.agency, "name", "") or ""),
                agency_slug=str(getattr(campaign.agency, "slug", "") or ""),
                resultado="dry_run" if dry_run else "coletada",
            )
            relatorio["criadas"] += 1
            relatorio["campanhas"].append(entrada)

    if not dry_run:
        tick._regenerar_indice()
    total_falhas = sum(len(o["falhas"]) for o in orgs_relatorio)
    return {
        "status": "dry_run" if dry_run else ("com_falhas" if total_falhas else "ok"),
        "dry_run": dry_run,
        "index_changed": tick.result.index_changed,
        "total_encontradas": sum(o["total_encontradas"] for o in orgs_relatorio),
        "total_criadas": sum(o["criadas"] for o in orgs_relatorio),
        "total_ja_existentes": sum(o["ja_existentes"] for o in orgs_relatorio),
        "total_falhas": total_falhas,
        "organizations": orgs_relatorio,
        "warnings": list(tick.result.warnings),
    }
