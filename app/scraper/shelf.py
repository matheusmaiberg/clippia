"""Layout por pasta da prateleira (RF18/§7.12.1): projeção, decisão, capa, leitura.

A pasta da prateleira é uma raiz de campanha comum para o vault
(``.clippia/scraper/atual.json`` é a fonte única da máquina e da leitura —
fix round 1). Este módulo é
dono de: ``campanha.yaml`` (render regenerável/projeção humana derivada,
cabeçalho ``Gerado:``, nunca lida de volta como verdade), ``decisao.yaml`` (do usuário — nasce
``candidata`` e o automático NUNCA sobrescreve), ``brief.txt`` e ``capa.<ext>``
(extensão pelo magic dos bytes). Escrita atômica e idempotente; leitura
tolerante: pasta quebrada vira warning nomeado e fica fora do índice.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .models import Campaign
from .vault import _atomic_write

GERADO_PREFIX = "# Gerado: scraper campaign/1 "
STATUS_VALIDOS = ("candidata", "aprovada", "rejeitada")
_EXTS_CAPA = ("jpg", "png", "webp")
_ID_SEGURO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$")


class ShelfError(RuntimeError):
    """Falha nomeada da prateleira; ``code`` é estável para log/testes."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


def validar_external_id(external_id: Any) -> str:
    """Id é nome de pasta, nunca caminho: ``..``/separador/vazio = erro nomeado."""
    valor = external_id.strip() if isinstance(external_id, str) else ""
    if not valor or valor in {".", ".."} or not _ID_SEGURO.fullmatch(valor):
        raise ShelfError("external_id_invalido", f"external_id inválido p/ pasta: {external_id!r}")
    return valor


def pasta_da_campanha(shelf_root: Path | str, external_id: str) -> Path:
    """``<prateleira>/<external_id>`` validado estritamente sob a raiz."""
    raiz = Path(shelf_root).resolve()
    pasta = raiz / validar_external_id(external_id)
    if pasta.parent != raiz:  # defesa em profundidade além da regex do id
        raise ShelfError("external_id_invalido", f"pasta fora da prateleira: {external_id!r}")
    return pasta


def _sniff_ext_dados(data: bytes) -> str | None:
    """Extensão pelo magic real dos bytes (jpeg/png/webp); None = não suportado."""
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def _progresso_bps(gasto: int, total: int) -> int | None:
    return gasto * 10_000 // total if total > 0 else None


def projecao_campanha(
    campaign: Campaign,
    *,
    cpm_max_rate_cents: int | None = None,
    budget_progress_bps: int | None = None,
    resurrected_from: str | None = None,
) -> str:
    """Texto determinístico de ``campanha.yaml`` a partir do ``Campaign``.

    CPM/progresso canônicos vêm do chamador (``CollectResult`` do parser);
    quando ausentes, caem para o máximo do payout já normalizado e para o
    cálculo inteiro gasto/total — mesma semântica do parser, nunca chute.
    """
    import yaml

    if cpm_max_rate_cents is None:
        cpm_max_rate_cents = getattr(campaign, "cpm_max_rate_cents", None)
    if cpm_max_rate_cents is None and campaign.payout:
        candidatos = [row.cpm_cents for row in campaign.payout]
        candidatos += [pais.cpm_cents for row in campaign.payout for pais in row.by_country]
        cpm_max_rate_cents = max(candidatos) if candidatos else None
    if budget_progress_bps is None:
        budget_progress_bps = _progresso_bps(
            campaign.budget.spent_cents, campaign.budget.total_cents)
    dados: dict[str, Any] = {
        "schema": campaign.schema,
        "external_id": campaign.external_id,
        "title": campaign.title,
        "url": campaign.url,
        "status": campaign.status,
        "category": campaign.category,
        "agency": campaign.agency.to_dict(),
        "participants": campaign.participants,
        "launched_text": campaign.launched_text,
        "budget": campaign.budget.to_dict(),
        "budget_progress_bps": budget_progress_bps,
        "cpm_max_rate_cents": cpm_max_rate_cents,
        "payout": [row.to_dict() for row in campaign.payout],
        "briefing": campaign.briefing.to_dict(),
        "materials": [m.to_dict() for m in campaign.materials],
        "cover": campaign.cover.to_dict(),
        "episodes": [e.to_dict() for e in campaign.episodes],
        "captured_at": campaign.captured_at,
        "warnings": list(campaign.warnings),
    }
    # Top clips públicos: formato do golden (rank/platform/user/views/
    # submission_id/post/video_cdn, ordenado por views desc no parser).
    # Sem payload a chave fica ausente — projeção antiga byte-idêntica.
    if getattr(campaign, "top_clips", None):
        dados["top_clips"] = [c.to_dict() for c in campaign.top_clips]
    if getattr(campaign, "leaderboard", None):
        dados["leaderboard"] = [e.to_dict() for e in campaign.leaderboard]
    if resurrected_from:
        dados["resurrected_from"] = resurrected_from
    corpo = yaml.safe_dump(dados, sort_keys=False, allow_unicode=True)
    return f"{GERADO_PREFIX}{campaign.captured_at}\n{corpo}"


@dataclass(frozen=True)
class ShelfWriteResult:
    path: Path
    changed: bool


def _escrever_se_mudou(path: Path, dados: bytes, *, dry_run: bool) -> ShelfWriteResult:
    if path.is_file() and path.read_bytes() == dados:
        return ShelfWriteResult(path=path, changed=False)
    if not dry_run:
        _atomic_write(path, dados, replace=True)
    return ShelfWriteResult(path=path, changed=True)


def escrever_projecao(
    pasta: Path | str,
    campaign: Campaign,
    *,
    cpm_max_rate_cents: int | None = None,
    budget_progress_bps: int | None = None,
    resurrected_from: str | None = None,
    dry_run: bool = False,
) -> ShelfWriteResult:
    """Grava ``campanha.yaml`` (só se os bytes mudam); dry-run = plano, zero disco."""
    texto = projecao_campanha(
        campaign, cpm_max_rate_cents=cpm_max_rate_cents,
        budget_progress_bps=budget_progress_bps, resurrected_from=resurrected_from)
    return _escrever_se_mudou(Path(pasta) / "campanha.yaml", texto.encode("utf-8"), dry_run=dry_run)


def decisao_inicial() -> dict[str, Any]:
    return {"status": "candidata", "destino": None, "decided_at": None, "reason": None}


@dataclass(frozen=True)
class DecisaoResult:
    path: Path
    created: bool


def garantir_decisao(pasta: Path | str, *, dry_run: bool = False) -> DecisaoResult:
    """Cria ``decisao.yaml`` inicial SÓ se ausente; existente nunca é tocado."""
    import yaml

    caminho = Path(pasta) / "decisao.yaml"
    if caminho.exists() and not caminho.is_file():
        # Mesma guarda de ``aplicar_decisao``: diretório (ou não-arquivo)
        # com o nome não pode ser lido como ausente por ``is_file()`` —
        # a escrita crua explodiria no ``os.replace``.
        raise ShelfError(
            "decisao_ilegivel", f"decisao.yaml não é arquivo em {caminho}: nada foi escrito")
    if caminho.is_file():
        return DecisaoResult(path=caminho, created=False)
    if not dry_run:
        texto = yaml.safe_dump(decisao_inicial(), sort_keys=False, allow_unicode=True)
        _atomic_write(caminho, texto.encode("utf-8"), replace=True)
    return DecisaoResult(path=caminho, created=True)


@dataclass(frozen=True)
class DecisaoAplicada:
    path: Path
    changed: bool
    created: bool
    decisao: dict[str, Any]


def aplicar_decisao(
    pasta: Path | str,
    status: str,
    *,
    destino: dict[str, Any] | None = None,
    decided_at: str | None = None,
    dry_run: bool = False,
) -> DecisaoAplicada:
    """F2: registra ``status`` (aprovada/rejeitada) em ``decisao.yaml``.

    Idempotente: mesma decisão (e mesmo ``destino``, quando passado) =
    arquivo byte-idêntico, ``decided_at`` preservado, zero escrita.
    Decisão nova atualiza só ``status``/``decided_at`` (+ ``destino``
    quando passado), preservando ``reason`` e demais campos manuais.
    Ausente = nasce já com a decisão. Escrita atômica existente.
    """
    import yaml
    from datetime import datetime

    novo_status = str(status or "").strip().lower()
    if novo_status not in STATUS_VALIDOS or novo_status == "candidata":
        raise ShelfError(
            "decisao_status_invalido",
            f"status de decisão inválido p/ decide: {status!r} (use aprovada/rejeitada)",
        )
    caminho = Path(pasta) / "decisao.yaml"
    if caminho.exists() and not caminho.is_file():
        # Diretório (ou não-arquivo) com o nome: ``is_file()`` sozinho leria
        # como ausente e o ``os.replace`` da escrita crua explodiria (fix F2).
        raise ShelfError(
            "decisao_ilegivel", f"decisao.yaml não é arquivo em {caminho}: nada foi escrito")
    criado = not caminho.is_file()
    if criado:
        atual: dict[str, Any] = decisao_inicial()
    else:
        bruto, erro = _ler_yaml(Path(pasta), "decisao.yaml")
        if erro is not None or not isinstance(bruto, dict):
            raise ShelfError(
                "decisao_ilegivel", f"decisao.yaml ilegível em {caminho}: nada foi escrito")
        atual = {**decisao_inicial(), **bruto}
    destino_final = dict(destino) if destino is not None else atual.get("destino")
    if (
        not criado
        and str(atual.get("status") or "").strip().lower() == novo_status
        and (destino is None or atual.get("destino") == destino_final)
    ):
        return DecisaoAplicada(path=caminho, changed=False, created=False, decisao=dict(atual))
    nova = dict(atual)
    nova["status"] = novo_status
    nova["destino"] = destino_final
    nova["decided_at"] = decided_at or datetime.now().astimezone().isoformat(timespec="seconds")
    if not dry_run:
        texto = yaml.safe_dump(nova, sort_keys=False, allow_unicode=True)
        _atomic_write(caminho, texto.encode("utf-8"), replace=True)
    return DecisaoAplicada(path=caminho, changed=True, created=criado, decisao=nova)


@dataclass(frozen=True)
class BriefResult:
    path: Path
    changed: bool
    warnings: list[str] = field(default_factory=list)


def escrever_brief(pasta: Path | str, textos: Sequence[str], *, dry_run: bool = False) -> BriefResult:
    """``brief.txt`` = textos dos briefs buscados; sem brief nada é apagado."""
    caminho = Path(pasta) / "brief.txt"
    partes = [t.strip() for t in textos if t and t.strip()]
    if not partes:
        return BriefResult(path=caminho, changed=False, warnings=["brief_ausente"])
    dados = ("\n\n".join(partes) + "\n").encode("utf-8")
    resultado = _escrever_se_mudou(caminho, dados, dry_run=dry_run)
    return BriefResult(path=caminho, changed=resultado.changed)


@dataclass(frozen=True)
class CapaResult:
    path: Path | None = None
    changed: bool = False
    fetched: bool = False
    warnings: list[str] = field(default_factory=list)


_URL_COM_QUERY_RE = re.compile(r"(https?://[^\s?'\"]+)\?[^\s'\"]*")
_TEXTO_SIMPLES_RE = re.compile(r"[^\w\s.,:;/_()@%+\-]")


def _mensagem_capa_saneada(exc: BaseException) -> str:
    """Mensagem da falha de capa em texto simples, sem query de URL/segredo.

    A query string de qualquer URL some inteira (``?ouid=...`` nunca entra
    no warning), controles e sinais fora de texto simples são removidos,
    espaços colapsam e o resultado trunca em ~200 chars.
    """
    texto = _URL_COM_QUERY_RE.sub(r"\1", str(exc))
    texto = re.sub(r"\S+=\S+", " ", texto)  # resto de query/segredo fora de URL
    texto = _TEXTO_SIMPLES_RE.sub(" ", texto)
    texto = " ".join(texto.split())
    return texto[:200].strip()


def capa_existente(pasta: Path | str) -> Path | None:
    """Primeiro ``capa.<ext gerenciada>`` presente na pasta, se houver."""
    for ext in _EXTS_CAPA:
        caminho = Path(pasta) / f"capa.{ext}"
        if caminho.is_file():
            return caminho
    return None


def atualizar_capa(
    pasta: Path | str,
    cover_url: str,
    fetcher: Any | None,
    *,
    url_anterior: str = "",
    dry_run: bool = False,
) -> CapaResult:
    """Baixa a capa via fetcher injetável só quando o banner muda ou falta arquivo.

    Falha de fetch/formato = warning nomeado e a capa anterior fica intacta
    (a pasta nasce/atualiza sem capa, e o próximo refresh tenta de novo).
    Troca de extensão remove o ``capa.*`` gerenciado antigo após gravar o novo.
    """
    destino_pasta = Path(pasta)
    existente = capa_existente(destino_pasta)
    if not cover_url:
        return CapaResult(path=existente, warnings=["capa_url_ausente"])
    if existente is not None and url_anterior == cover_url:
        return CapaResult(path=existente)
    if fetcher is None:
        return CapaResult(path=existente, warnings=["capa_fetcher_ausente"])
    if dry_run:
        return CapaResult(path=existente, changed=True)
    try:
        resposta = fetcher.get(cover_url)
    except Exception as exc:
        codigo = str(getattr(exc, "code", "") or type(exc).__name__)
        mensagem = _mensagem_capa_saneada(exc)
        aviso = f"capa_fetch_falhou:{codigo}"
        if mensagem and mensagem != codigo:
            aviso = f"{aviso}:{mensagem}"
        return CapaResult(path=existente, warnings=[aviso])
    if getattr(resposta, "status", None) != 200:
        return CapaResult(
            path=existente,
            warnings=[f"capa_fetch_falhou:http_{getattr(resposta, 'status', 'sem_status')}"])
    dados = bytes(resposta.body)
    ext = _sniff_ext_dados(dados)
    if ext is None:
        return CapaResult(path=existente, warnings=["capa_formato_nao_suportado"])
    caminho = destino_pasta / f"capa.{ext}"
    if existente is not None and existente == caminho and existente.read_bytes() == dados:
        return CapaResult(path=caminho, fetched=True)
    _atomic_write(caminho, dados, replace=True)
    for antiga_ext in _EXTS_CAPA:
        if antiga_ext == ext:
            continue
        antiga = destino_pasta / f"capa.{antiga_ext}"
        if antiga.is_file():
            antiga.unlink()
    return CapaResult(path=caminho, changed=True, fetched=True)


@dataclass(frozen=True)
class ShelfFolder:
    """Uma pasta viva legível: canônico do `atual.json` + decisão + último ok.

    `campaign` é o `Campaign` do atual (fonte única, §7.12.1); `campanha` é o
    dict derivado dele via projeção — `campanha.yaml` em disco é só o render
    regenerável desse dict, nunca lido de volta como verdade (fix round 1).
    """

    external_id: str
    pasta: Path
    campanha: dict[str, Any]
    decisao: dict[str, Any]
    campaign: Campaign
    last_ok_at: str | None = None
    warnings: tuple[str, ...] = ()


def ultimo_ok_at(pasta: Path | str, campanha: Mapping[str, Any] | None = None) -> str | None:
    """Último ``captured_at`` parseável do ``historico.jsonl``; sem histórico = None.

    ``None`` é a mais stale possível (ordem de refresh e flag ``stale`` do
    índice): a projeção ``campanha.yaml`` não é o registro de coleta OK.
    """
    historico = Path(pasta) / ".clippia" / "scraper" / "historico.jsonl"
    if historico.is_file():
        try:
            linhas = historico.read_text(encoding="utf-8-sig").splitlines()
        except OSError:
            linhas = []
        for linha in reversed(linhas):
            if not linha.strip():
                continue
            try:
                registro = json.loads(linha)
            except ValueError:
                continue
            if isinstance(registro, Mapping):
                valor = registro.get("captured_at") or registro.get("last_ok_at")
                if isinstance(valor, str) and valor.strip():
                    return valor.strip()
    return None


def _ler_yaml(pasta: Path, nome: str) -> tuple[Any, str | None]:
    caminho = pasta / nome
    if not caminho.is_file():
        return None, "ausente"
    try:
        import yaml

        return yaml.safe_load(caminho.read_text(encoding="utf-8-sig")), None
    except Exception:
        return None, "ilegivel"


def ler_pastas(shelf_root: Path | str) -> tuple[list[ShelfFolder], list[str]]:
    """Lê as pastas vivas tolerando quebra: warning nomeado, fora da lista.

    A fonte é o canônico ``.clippia/scraper/atual.json`` (``Campaign.from_dict``,
    fix round 1): ausente/ilegível ou com ``external_id`` divergente do nome da
    pasta = ``pasta_quebrada``. ``campanha.yaml`` NÃO é lido aqui — é render
    regenerável do canônico (a manutenção local do tick o regenera quando
    ausente/divergente em bytes). Quebra também: ``decisao.yaml`` presente mas
    ilegível/não-mapa/status fora de ``candidata|aprovada|rejeitada``.
    ``decisao.yaml`` ausente = default ``candidata`` + warning (continua viva).
    ``runs/`` e pastas ocultas não são campanhas.
    """
    import yaml

    raiz = Path(shelf_root)
    pastas: list[ShelfFolder] = []
    warnings: list[str] = []
    if not raiz.is_dir():
        return pastas, warnings
    for entrada in sorted(raiz.iterdir(), key=lambda p: p.name):
        if not entrada.is_dir() or entrada.name == "runs" or entrada.name.startswith("."):
            continue
        nome = entrada.name
        atual_path = entrada / ".clippia" / "scraper" / "atual.json"
        if not atual_path.is_file():
            warnings.append(f"pasta_quebrada:{nome}:atual_ausente")
            continue
        try:
            campaign = Campaign.from_json(atual_path.read_text(encoding="utf-8-sig"))
        except Exception:
            warnings.append(f"pasta_quebrada:{nome}:atual_ilegivel")
            continue
        if campaign.external_id.strip() != nome:
            warnings.append(f"pasta_quebrada:{nome}:external_id_divergente")
            continue
        campanha = yaml.safe_load(projecao_campanha(campaign))
        if not isinstance(campanha, dict):  # projeção é nossa: nunca deve acontecer
            campanha = campaign.to_dict()
        avisos_pasta: list[str] = []
        decisao_path = entrada / "decisao.yaml"
        if not decisao_path.is_file():
            decisao: dict[str, Any] = decisao_inicial()
            avisos_pasta.append(f"decisao_ausente:{nome}")
        else:
            decisao_raw, erro_dec = _ler_yaml(entrada, "decisao.yaml")
            if erro_dec is not None or not isinstance(decisao_raw, dict):
                warnings.append(f"pasta_quebrada:{nome}:decisao_{erro_dec or 'invalida'}")
                continue
            status = str(decisao_raw.get("status") or "").strip().lower()
            if status not in STATUS_VALIDOS:
                warnings.append(f"pasta_quebrada:{nome}:decisao_status_invalido")
                continue
            decisao = dict(decisao_raw)
            decisao["status"] = status
        pastas.append(ShelfFolder(
            external_id=nome,
            pasta=entrada,
            campanha=campanha,
            decisao=decisao,
            campaign=campaign,
            last_ok_at=ultimo_ok_at(entrada, campanha),
            warnings=tuple(avisos_pasta),
        ))
        warnings.extend(avisos_pasta)
    return pastas, warnings


def ler_registros_jsonl(caminho: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Linhas JSONL tolerantes: linha ruim vira warning nomeado, nunca exceção."""
    registros: list[dict[str, Any]] = []
    warnings: list[str] = []
    if not caminho.is_file():
        return registros, warnings
    try:
        linhas = caminho.read_text(encoding="utf-8-sig").splitlines()
    except OSError as exc:
        return registros, [f"registro_ilegivel:{caminho.name}:{type(exc).__name__}"]
    for numero, linha in enumerate(linhas, start=1):
        if not linha.strip():
            continue
        try:
            valor = json.loads(linha)
        except ValueError:
            warnings.append(f"registro_ilegivel:{caminho.name}:{numero}")
            continue
        if isinstance(valor, dict):
            registros.append(valor)
        else:
            warnings.append(f"registro_ilegivel:{caminho.name}:{numero}")
    return registros, warnings


def sha256_texto(texto: str) -> str:
    """Hash estável p/ guardar/comparar brief sem reler como verdade."""
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()
