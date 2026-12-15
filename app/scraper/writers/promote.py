"""Promoção da prateleira p/ campanha real (F11, RF22/§7.12.4): mover com plano.

``plan_promotion`` é leitura pura e determinística: o ``plan_sha1`` é o
sha1 do JSON canônico (``models.canonical_json``) das entradas
``{origem, destino, sha1 dos bytes de origem, kind}`` ordenadas pela
origem. ``apply_promotion`` re-planeja do disco e só escreve se o sha1
reconfirmado for o do plano que o usuário leu (``--confirm``); divergiu —
confirm errado ou fonte alterada — recusa com zero escrita.

Mapa de transformação (adaptado ao layout REAL que a F10 grava na pasta):

- ``.clippia/scraper/**`` -> mesmo lugar no destino, verbatim;
- ``campanha.yaml`` (projeção) -> ``documentos/campanha.yaml`` com o bloco
  ``shelf_decision{external_id, decided_at, moved_at, de}`` anexado
  (``de`` = caminho absoluto resolvido da pasta de origem na prateleira);
- ``capa.<ext>`` (raiz) -> ``identidade/capa.<ext>``;
- ``decisao.yaml`` (raiz) -> ``.clippia/scraper/decisao.yaml``;
- ``metrics.yaml`` (raiz, se existir) -> ``.clippia/scraper/metrics.yaml``;
- todo o resto da pasta (``brief.txt``, extras do usuário) -> verbatim
  p/ o mesmo caminho relativo na raiz do destino.

Arquivos transitórios nunca entram no plano (nem no backup/rollback):
locks do vault (``*.lock``, ex. ``historico.jsonl.lock`` do
``append_jsonl_atomic``) e temporários de escrita atômica
(``<nome>.<pid>.<uuid>.tmp`` do ``_atomic_write``; padrão ``.tmp-<rand>``).

Journal: ``shelf_root/runs/promote-<run_id>/`` com backup dos bytes-fonte
(espelho em ``backup/<origem>``) + ``manifesto.json``, gravados ANTES de
qualquer escrita no destino. Sucesso só remove a pasta da prateleira após
verificar o sha1 de cada destino contra os bytes esperados (verbatim =
origem; projeção = render com o mesmo ``moved_at``). ``rollback_promotion``
remove os destinos criados, restaura a pasta byte a byte do backup, tira a
linha do ``promovidas.jsonl`` e regenera o índice.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from ..models import Campaign, canonical_json
from ..shelf import GERADO_PREFIX, ShelfError, pasta_da_campanha
from ..vault import _atomic_write, append_jsonl_atomic

SCHEMA_MANIFesto = "clippia/scraper/promote-run/1"
_RUN_ID_SEGURO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$")
_CAPA_RE = re.compile(r"^capa\.[A-Za-z0-9]+$")


class PromoteError(RuntimeError):
    """Falha nomeada da promoção; ``code`` é estável para log/testes.

    Falhas de IO depois que o journal existe carregam ``run_id``/
    ``journal_path`` p/ a CLI nomear o run sem traceback.
    """

    def __init__(self, code: str, message: str = "", *,
                 run_id: str | None = None, journal_path: Path | None = None):
        super().__init__(message or code)
        self.code = code
        self.run_id = run_id
        self.journal_path = journal_path


def _sha1(dados: bytes) -> str:
    return hashlib.sha1(dados).hexdigest()


def _rel_posix(path: Path, base: Path) -> str:
    return path.relative_to(base).as_posix()


@dataclass(frozen=True)
class PromoteEntry:
    """Um arquivo origem->destino; ``sha1`` é o dos bytes da ORIGEM."""

    origem: str
    destino: str
    sha1: str
    kind: str  # verbatim | projecao

    def to_dict(self) -> dict[str, Any]:
        return {"origem": self.origem, "destino": self.destino,
                "sha1": self.sha1, "kind": self.kind}


@dataclass(frozen=True)
class PromotePlan:
    external_id: str
    shelf_root: Path
    source: Path
    dest_root: Path
    entries: tuple[PromoteEntry, ...]
    plan_sha1: str
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "external_id": self.external_id,
            "origem": str(self.source),
            "destino": str(self.dest_root),
            "plan_sha1": self.plan_sha1,
            "entradas": [e.to_dict() for e in self.entries],
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True)
class PromoteResult:
    run_id: str
    external_id: str
    source: Path
    dest_root: Path
    plan_sha1: str
    entries: tuple[PromoteEntry, ...]
    moved_at: str
    journal_path: Path
    index_changed: bool = False
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "external_id": self.external_id,
            "origem": str(self.source),
            "destino": str(self.dest_root),
            "plan_sha1": self.plan_sha1,
            "moved_at": self.moved_at,
            "journal": str(self.journal_path),
            "index_changed": self.index_changed,
            "warnings": list(self.warnings),
            "entradas": [e.to_dict() for e in self.entries],
        }


@dataclass(frozen=True)
class RollbackResult:
    run_id: str
    external_id: str
    restaurados: tuple[str, ...] = ()
    removidos: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {"run_id": self.run_id, "external_id": self.external_id,
                "restaurados": list(self.restaurados),
                "removidos": list(self.removidos),
                "warnings": list(self.warnings)}


def _eh_transitorio(rel: str) -> bool:
    """Lock/tmp do vault nunca vira entrada de promoção (plano/backup/rollback).

    Espelha os padrões reais do código: ``vault._atomic_write`` grava
    ``<nome>.<pid>.<uuid>.tmp`` (sufixo ``.tmp``) e ``append_jsonl_atomic``
    trava em ``<nome>.lock``; o padrão ``.tmp-<rand>`` (dir de download) é
    excluído por componente. Qualquer componente temporário exclui o arquivo.
    """
    for parte in rel.split("/"):
        if parte.endswith((".lock", ".tmp")) or ".tmp-" in parte:
            return True
    return False


def _destino_de(rel: str) -> tuple[str, str]:
    """(destino, kind) de um caminho relativo posix da pasta da prateleira."""
    if rel == "campanha.yaml":
        return "documentos/campanha.yaml", "projecao"
    if rel.startswith(".clippia/scraper/"):
        return rel, "verbatim"
    if _CAPA_RE.fullmatch(rel):
        return f"identidade/{rel}", "verbatim"
    if rel == "decisao.yaml":
        return ".clippia/scraper/decisao.yaml", "verbatim"
    if rel == "metrics.yaml":
        return ".clippia/scraper/metrics.yaml", "verbatim"
    return rel, "verbatim"


def _ler_decisao(pasta: Path) -> dict[str, Any]:
    """Decisão da pasta p/ o bloco; ausente = {} (decided_at None), ilegível = recusa."""
    caminho = pasta / "decisao.yaml"
    if not caminho.is_file():
        return {}
    try:
        import yaml

        dados = yaml.safe_load(caminho.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise PromoteError("decisao_ilegivel", f"decisao.yaml ilegível em {pasta}: {exc}") from exc
    if dados is None:
        return {}
    if not isinstance(dados, dict):
        raise PromoteError("decisao_ilegivel", f"decisao.yaml não é um mapa em {pasta}")
    return dados


def _validar_projecao(pasta: Path) -> dict[str, Any] | None:
    """campanha.yaml presente deve parsear como mapa; ausente = None (sem entrada)."""
    caminho = pasta / "campanha.yaml"
    if not caminho.is_file():
        return None
    try:
        import yaml

        dados = yaml.safe_load(caminho.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise PromoteError("projecao_ilegivel", f"campanha.yaml ilegível em {pasta}: {exc}") from exc
    if not isinstance(dados, dict):
        raise PromoteError("projecao_ilegivel", f"campanha.yaml não é um mapa em {pasta}")
    return dados


def _validar_destino(source: Path, dest_root: Path) -> bool:
    """Recusa destino não-vazio/inválido; devolve se já existia como dir vazio."""
    dest = dest_root.resolve()
    origem = source.resolve()
    if dest == origem or dest.is_relative_to(origem) or origem.is_relative_to(dest):
        raise PromoteError("destino_invalido",
                           f"destino dentro da origem (ou origem dentro dele): {dest_root}")
    for ancestral in [dest, *dest.parents]:
        if ancestral.exists():
            if not ancestral.is_dir():
                raise PromoteError("destino_invalido",
                                   f"ancestral do destino não é pasta: {ancestral}")
            break
    if dest_root.exists():
        if not dest_root.is_dir():
            raise PromoteError("destino_nao_vazio", f"destino existe e não é pasta: {dest_root}")
        if any(dest_root.iterdir()):
            raise PromoteError("destino_nao_vazio", f"destino não-vazio já existe: {dest_root}")
        return True
    return False


def plan_promotion(shelf_root: Path | str, external_id: str,
                   dest_root: Path | str) -> PromotePlan:
    """Plano determinístico e sem escrita da promoção de uma pasta.

    Valida a pasta (atual canônico parseável e com o id do nome) e o destino
    (não-vazio existente recusa já no plano). Zero escrita em disco.
    """
    raiz = Path(shelf_root).resolve()
    try:
        pasta = pasta_da_campanha(raiz, external_id)
    except ShelfError as exc:
        raise PromoteError(exc.code, str(exc)) from exc
    if not pasta.is_dir():
        raise PromoteError("pasta_ausente", f"pasta da prateleira ausente: {pasta}")
    atual_path = pasta / ".clippia" / "scraper" / "atual.json"
    if not atual_path.is_file():
        raise PromoteError("atual_ausente", f"atual.json ausente em {pasta}")
    try:
        campaign = Campaign.from_json(atual_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise PromoteError("atual_ilegivel", f"atual.json ilegível em {pasta}: {exc}") from exc
    if campaign.external_id.strip() != pasta.name:
        raise PromoteError(
            "external_id_divergente",
            f"atual.json external_id={campaign.external_id!r} != pasta {pasta.name!r}")
    _ler_decisao(pasta)
    _validar_projecao(pasta)
    destino_path = Path(dest_root)
    _validar_destino(pasta, destino_path)

    entradas: list[PromoteEntry] = []
    vistos_destino: dict[str, str] = {}
    for arquivo in sorted((p for p in pasta.rglob("*") if p.is_file()),
                          key=lambda p: _rel_posix(p, pasta)):
        rel = _rel_posix(arquivo, pasta)
        if _eh_transitorio(rel):
            continue
        destino, kind = _destino_de(rel)
        if destino in vistos_destino:
            raise PromoteError(
                "destino_duplicado",
                f"{rel} e {vistos_destino[destino]} caem no mesmo destino: {destino}")
        vistos_destino[destino] = rel
        entradas.append(PromoteEntry(
            origem=rel, destino=destino, sha1=_sha1(arquivo.read_bytes()), kind=kind))
    canonico = canonical_json([e.to_dict() for e in entradas])
    return PromotePlan(
        external_id=pasta.name, shelf_root=raiz, source=pasta,
        dest_root=destino_path.resolve(), entries=tuple(entradas),
        plan_sha1=_sha1(canonico.encode("utf-8")))


def _render_projecao(origem_bytes: bytes, *, external_id: str,
                     decided_at: Any, moved_at: str, de: str) -> bytes:
    import yaml

    texto = origem_bytes.decode("utf-8-sig")
    dados = yaml.safe_load(texto)
    if not isinstance(dados, dict):
        raise PromoteError("projecao_ilegivel", "campanha.yaml não é um mapa")
    dados["shelf_decision"] = {
        "external_id": external_id,
        "decided_at": decided_at,
        "moved_at": moved_at,
        "de": de,
    }
    corpo = yaml.safe_dump(dados, sort_keys=False, allow_unicode=True)
    cabeca = ""
    primeira = texto.splitlines()[0] if texto.splitlines() else ""
    if primeira.startswith(GERADO_PREFIX):
        cabeca = primeira + "\n"
    return f"{cabeca}{corpo}".encode("utf-8")


def _bytes_esperados(entry: PromoteEntry, *, fonte_bytes: dict[str, bytes],
                     external_id: str, decided_at: Any, moved_at: str, de: str) -> bytes:
    dados = fonte_bytes[entry.origem]
    if entry.kind == "projecao":
        return _render_projecao(dados, external_id=external_id,
                                decided_at=decided_at, moved_at=moved_at, de=de)
    return dados


def _podar_destino(dest_root: Path, esperados: list[tuple[str, str]]) -> None:
    """Remove SÓ os arquivos que ESTE run criou no destino (sha conferido).

    ``esperados`` = [(destino_rel, sha1 esperado)]; arquivo com sha
    divergente (terceiro plantado/editado na janela) fica intacto. Dirs
    que ficarem vazios sobem até ``dest_root`` — nunca o próprio
    ``dest_root`` nem conteúdo alheio.
    """
    pais: list[Path] = []
    for destino, sha1_esperado in esperados:
        alvo = dest_root / destino
        try:
            if alvo.is_file() and _sha1(alvo.read_bytes()) == sha1_esperado:
                alvo.unlink()
                for pai in alvo.parents:
                    if pai == dest_root or not pai.is_relative_to(dest_root):
                        break
                    pais.append(pai)
        except OSError:
            continue
    for pai in sorted(set(pais), key=lambda p: len(p.parts), reverse=True):
        try:
            pai.rmdir()
        except OSError:
            pass


def _gravar_manifesto(journal: Path, manifesto: dict[str, Any]) -> None:
    dados = (json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    _atomic_write(journal / "manifesto.json", dados, replace=True)


def _regenerar_indice(shelf_root: Path) -> tuple[bool, str | None]:
    from .index import write_index

    try:
        return write_index(shelf_root).changed, None
    except Exception as exc:
        return False, f"indice_falhou:{type(exc).__name__}"


def apply_promotion(shelf_root: Path | str, external_id: str, dest_root: Path | str,
                    *, confirm_sha1: str,
                    clock: Callable[[], datetime] | None = None) -> PromoteResult:
    """Executa a promoção SOMENTE se ``confirm_sha1`` for o plano atual.

    Re-planeja do disco na hora: confirm divergente (errado ou fonte
    alterada desde o plano lido) e destino não-vazio recusam com zero
    escrita. Journal+backup antes de tocar o destino; a pasta da prateleira
    só sai depois da verificação sha1 de cada destino — falha no meio
    desfaz o destino criado e mantém a origem intacta.
    """
    relogio = clock or (lambda: datetime.now().astimezone())
    agora = relogio()
    moved_at = agora.isoformat(timespec="seconds")
    plan = plan_promotion(shelf_root, external_id, dest_root)
    if not confirm_sha1 or confirm_sha1.strip() != plan.plan_sha1:
        raise PromoteError(
            "confirm_divergente",
            f"--confirm não confere com o plano atual ({plan.plan_sha1}); nada foi escrito")
    decisao = _ler_decisao(plan.source)
    decided_at = decisao.get("decided_at")
    de = plan.source.resolve().as_posix()
    dest_existed_empty = _validar_destino(plan.source, plan.dest_root)

    run_id = f"{agora:%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:8]}"
    journal = plan.shelf_root / "runs" / f"promote-{run_id}"
    dirs_vazios = sorted(
        _rel_posix(p, plan.source) for p in plan.source.rglob("*")
        if p.is_dir() and not any(p.iterdir()))
    manifesto: dict[str, Any] = {
        "schema": SCHEMA_MANIFesto,
        "run_id": run_id,
        "created_at": moved_at,
        "external_id": plan.external_id,
        "shelf_root": str(plan.shelf_root),
        "source": str(plan.source),
        "dest_root": str(plan.dest_root),
        "dest_existed_empty": dest_existed_empty,
        "plan_sha1": plan.plan_sha1,
        "moved_at": moved_at,
        "decided_at": decided_at,
        "dirs_vazios": dirs_vazios,
        "entradas": [e.to_dict() for e in plan.entries],
        "status": "em_andamento",
    }
    fontes: dict[str, bytes] = {}

    def _esperados_do_run() -> list[tuple[str, str]]:
        esperados: list[tuple[str, str]] = []
        for entry in plan.entries:
            if entry.origem not in fontes:
                continue
            try:
                dados = _bytes_esperados(
                    entry, fonte_bytes=fontes, external_id=plan.external_id,
                    decided_at=decided_at, moved_at=moved_at, de=de)
            except Exception:
                continue
            esperados.append((entry.destino, _sha1(dados)))
        return esperados

    def _marcar_falhou() -> None:
        manifesto["status"] = "falhou"
        try:
            _gravar_manifesto(journal, manifesto)
        except Exception:
            pass

    try:
        # Journal + manifesto em_andamento ANTES do backup: qualquer falha
        # daqui em diante deixa rastro nomeado (status falhou + run_id).
        journal.mkdir(parents=True, exist_ok=False)
        _gravar_manifesto(journal, manifesto)
        for entry in plan.entries:
            dados = (plan.source / entry.origem).read_bytes()
            if _sha1(dados) != entry.sha1:
                raise PromoteError(
                    "fonte_alterada",
                    f"fonte mudou durante o apply: {entry.origem}; nada removido")
            fontes[entry.origem] = dados
            backup = journal / "backup" / entry.origem
            backup.parent.mkdir(parents=True, exist_ok=True)
            backup.write_bytes(dados)
        for entry in plan.entries:
            esperados = _bytes_esperados(
                entry, fonte_bytes=fontes, external_id=plan.external_id,
                decided_at=decided_at, moved_at=moved_at, de=de)
            _atomic_write(plan.dest_root / entry.destino, esperados, replace=False)
        divergentes = []
        for entry in plan.entries:
            esperados = _bytes_esperados(
                entry, fonte_bytes=fontes, external_id=plan.external_id,
                decided_at=decided_at, moved_at=moved_at, de=de)
            destino_path = plan.dest_root / entry.destino
            if not destino_path.is_file() or _sha1(destino_path.read_bytes()) != _sha1(esperados):
                divergentes.append(entry.destino)
        if divergentes:
            raise PromoteError(
                "verificacao_falhou",
                f"sha1 do destino diverge do esperado: {', '.join(divergentes)}")
        append_jsonl_atomic(plan.shelf_root / "promovidas.jsonl", {
            "external_id": plan.external_id,
            "destino_relativo": plan.dest_root.as_posix(),
            "destino": plan.dest_root.as_posix(),
            "ts": moved_at,
            "run_id": run_id,
        })
        shutil.rmtree(plan.source)
    except PromoteError as exc:
        _podar_destino(plan.dest_root, _esperados_do_run())
        _marcar_falhou()
        exc.run_id = run_id
        exc.journal_path = journal
        raise
    except Exception as exc:
        _podar_destino(plan.dest_root, _esperados_do_run())
        _marcar_falhou()
        raise PromoteError(
            "falha_io",
            f"falha de IO no apply (run_id={run_id} journal={journal}): {exc}",
            run_id=run_id, journal_path=journal) from exc
    except BaseException:
        _podar_destino(plan.dest_root, _esperados_do_run())
        _marcar_falhou()
        raise

    mudou, aviso_indice = _regenerar_indice(plan.shelf_root)
    manifesto["status"] = "aplicado"
    try:
        _gravar_manifesto(journal, manifesto)
    except OSError:
        pass
    warnings = (aviso_indice,) if aviso_indice else ()
    return PromoteResult(
        run_id=run_id, external_id=plan.external_id, source=plan.source,
        dest_root=plan.dest_root, plan_sha1=plan.plan_sha1, entries=plan.entries,
        moved_at=moved_at, journal_path=journal, index_changed=mudou,
        warnings=warnings)


def _rel_seguro(valor: Any) -> str:
    if not isinstance(valor, str) or not valor.strip():
        raise PromoteError("journal_invalido", f"caminho inválido no manifesto: {valor!r}")
    caminho = Path(valor)
    if caminho.is_absolute() or ".." in caminho.parts:
        raise PromoteError("journal_invalido", f"caminho inválido no manifesto: {valor!r}")
    return caminho.as_posix()


def _sem_linha_do_run(caminho: Path, run_id: str) -> None:
    """Tira do promovidas.jsonl as linhas deste run (rewrites atômico; vazio = apaga)."""
    if not caminho.is_file():
        return
    mantidas: list[str] = []
    for linha in caminho.read_text(encoding="utf-8-sig").splitlines():
        if linha.strip():
            try:
                registro = json.loads(linha)
            except ValueError:
                registro = None
            if isinstance(registro, dict) and registro.get("run_id") == run_id:
                continue
        mantidas.append(linha)
    if mantidas:
        _atomic_write(caminho, ("\n".join(mantidas) + "\n").encode("utf-8"), replace=True)
    else:
        caminho.unlink()


def rollback_promotion(shelf_root: Path | str, run_id: str) -> RollbackResult:
    """Desfaz uma promoção pelo journal: dest criado fora, pasta restaurada.

    Pré-validação inteira antes de tocar em qualquer coisa: manifesto que
    já está ``rollback`` recusa (``rollback_ja_aplicado``); entradas e
    backups conferem por sha1; cada destino existente confere o sha1
    esperado do manifesto (editado pós-apply = ``destino_divergente``,
    nada apagado); o destino não tem arquivo fora do manifesto e a pasta
    da prateleira, se existir, não tem arquivo fora do backup.
    """
    if not isinstance(run_id, str) or not _RUN_ID_SEGURO.fullmatch(run_id) or run_id in {".", ".."}:
        raise PromoteError("journal_invalido", f"run_id inválido: {run_id!r}")
    raiz = Path(shelf_root).resolve()
    journal = raiz / "runs" / f"promote-{run_id}"
    manifesto_path = journal / "manifesto.json"
    if not manifesto_path.is_file():
        raise PromoteError("journal_invalido", f"journal não encontrado: {journal}")
    try:
        manifesto = json.loads(manifesto_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise PromoteError("journal_invalido", f"manifesto ilegível ({manifesto_path}): {exc}") from exc
    if not isinstance(manifesto, dict):
        raise PromoteError("journal_invalido", f"manifesto não é um objeto: {manifesto_path}")
    if manifesto.get("status") == "rollback":
        raise PromoteError(
            "rollback_ja_aplicado",
            f"run {run_id} já sofreu rollback; segundo rollback recusado (zero escrita)")
    entradas_raw = manifesto.get("entradas")
    source_raw, dest_raw = manifesto.get("source"), manifesto.get("dest_root")
    if not isinstance(entradas_raw, list) or not source_raw or not dest_raw:
        raise PromoteError("journal_invalido", "manifesto sem entradas/source/dest_root")
    source = Path(str(source_raw)).resolve()
    dest_root = Path(str(dest_raw)).resolve()
    if dest_root == source or dest_root.is_relative_to(source) or source.is_relative_to(dest_root):
        raise PromoteError("journal_invalido", "manifesto com destino dentro da origem")
    entradas: list[PromoteEntry] = []
    for bruto in entradas_raw:
        if not isinstance(bruto, dict):
            raise PromoteError("journal_invalido", f"entrada inválida no manifesto: {bruto!r}")
        entradas.append(PromoteEntry(
            origem=_rel_seguro(bruto.get("origem")), destino=_rel_seguro(bruto.get("destino")),
            sha1=str(bruto.get("sha1") or ""), kind=str(bruto.get("kind") or "")))
    for entry in entradas:
        backup = journal / "backup" / entry.origem
        if not backup.is_file() or _sha1(backup.read_bytes()) != entry.sha1:
            raise PromoteError("journal_invalido",
                               f"backup ausente/divergente p/ {entry.origem} em {journal}")
    destinos_do_run = {e.destino for e in entradas}
    if dest_root.is_dir():
        extras = sorted(
            _rel_posix(p, dest_root) for p in dest_root.rglob("*") if p.is_file()
            if _rel_posix(p, dest_root) not in destinos_do_run)
        if extras:
            raise PromoteError(
                "destino_divergente",
                f"destino tem arquivo fora do run (rollback recusado): {', '.join(extras)}")
    # Sha1 de cada destino existente contra o esperado do manifesto
    # (verbatim = backup; projeção = render com moved_at/decided_at/de do
    # manifesto): edição pós-apply no destino recusa o rollback inteiro.
    if dest_root.is_dir():
        fontes_backup = {e.origem: (journal / "backup" / e.origem).read_bytes()
                         for e in entradas}
        for entry in entradas:
            alvo = dest_root / entry.destino
            if not alvo.is_file():
                continue
            esperado = _bytes_esperados(
                entry, fonte_bytes=fontes_backup,
                external_id=str(manifesto.get("external_id") or source.name),
                decided_at=manifesto.get("decided_at"),
                moved_at=str(manifesto.get("moved_at") or ""),
                de=source.resolve().as_posix())
            if _sha1(alvo.read_bytes()) != _sha1(esperado):
                raise PromoteError(
                    "destino_divergente",
                    f"destino editado pós-apply diverge do manifesto: {entry.destino} "
                    "(rollback recusado, nada apagado)")
    origens_do_run = {e.origem for e in entradas}
    if source.is_dir():
        extras_origem = sorted(
            _rel_posix(p, source) for p in source.rglob("*") if p.is_file()
            if _rel_posix(p, source) not in origens_do_run)
        if extras_origem:
            raise PromoteError(
                "origem_divergente",
                f"pasta da prateleira tem arquivo fora do backup: {', '.join(extras_origem)}")

    removidos: list[str] = []
    for entry in reversed(entradas):
        alvo = dest_root / entry.destino
        if alvo.is_file():
            alvo.unlink()
            removidos.append(entry.destino)
    # Poda dirs vazios do destino criado pelo run, subindo até dest_root.
    if dest_root.is_dir():
        for dirpath, _dirnames, _filenames in [
                (p, None, None) for p in sorted(
                    (d for d in dest_root.rglob("*") if d.is_dir()),
                    key=lambda d: len(d.parts), reverse=True)]:
            try:
                dirpath.rmdir()
            except OSError:
                pass
        try:
            dest_root.rmdir()
        except OSError:
            pass
        if manifesto.get("dest_existed_empty"):
            dest_root.mkdir(parents=True, exist_ok=True)
    restaurados: list[str] = []
    for entry in entradas:
        dados = (journal / "backup" / entry.origem).read_bytes()
        _atomic_write(source / entry.origem, dados, replace=True)
        restaurados.append(entry.origem)
    for rel in manifesto.get("dirs_vazios") or []:
        if isinstance(rel, str) and ".." not in Path(rel).parts and not Path(rel).is_absolute():
            (source / rel).mkdir(parents=True, exist_ok=True)
    _sem_linha_do_run(raiz / "promovidas.jsonl", run_id)
    _regenerar_indice(raiz)
    manifesto["status"] = "rollback"
    try:
        _gravar_manifesto(journal, manifesto)
    except OSError:
        pass
    return RollbackResult(
        run_id=run_id, external_id=str(manifesto.get("external_id") or source.name),
        restaurados=tuple(restaurados), removidos=tuple(removidos))
