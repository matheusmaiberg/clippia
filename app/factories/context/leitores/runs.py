"""Porta `runs`: `.clippia/runs/*/` (swarm e legado) -> classificação + registros de momento.

Adaptadores por `schema`; schema desconhecido vira AVISO `formato_desconhecido`,
nunca quebra. Nada é escrito (cache/units só é lido).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from core.hashing import sha1_file
from core.paths import Campaign

from .base import Aviso, Leitura, aviso, falha, ler_json, ok

SCHEMAS = (
    "swarm_phase/1",
    "swarm_phase/2",
    "swarm_run/1",
    "swarm_approval/1",
    "swarm_make/1",
    "swarm_make_mass/1",
    "moments/1",
)
_SCHEMAS_FASE = {"swarm_phase/1", "swarm_phase/2"}
_ARQUIVOS_CONHECIDOS = {
    "run.json",
    "episode_map.json",
    "moment_finder.json",
    "candidate_pool.json",
    "critic.json",
    "critic.approved.json",
    "fit.json",
    "moments.json",
    "resultado.json",
    "compliance_check.json",
    "creator.json",
    "creator_ids.json",
    "metrics.json",
    "rules_reviewer.json",
    "visual_check.json",
}
# Só estes têm schema fixo do contexto; os auxiliares são lidos sem filtro.
_ARQUIVOS_COM_SCHEMA = {
    "run.json",
    "episode_map.json",
    "moment_finder.json",
    "candidate_pool.json",
    "critic.json",
    "critic.approved.json",
    "fit.json",
    "moments.json",
    "resultado.json",
}


@dataclass(frozen=True)
class Parte:
    role: str
    u_start: str
    u_end: str


@dataclass(frozen=True)
class RegistroMomento:
    run: str
    id: str
    moment_id: str
    episode: str
    start: float | None
    end: float | None
    u_start: str
    u_end: str
    parts: tuple[Parte, ...]
    title: str
    hook: str
    category: str
    votes: int
    verdict: str
    retention: float | None
    units_sha1: str
    stage: str
    prioridade: int


@dataclass(frozen=True)
class RunInfo:
    nome: str
    schema: str
    episode: str
    units_sha1: str
    units_source_sha1: str
    transcricao_velha: bool | None
    classe: str
    arquivos: tuple[str, ...]
    portao_aprovado: bool
    avisos: tuple[Aviso, ...]
    # `ids` do `critic.approved.json` válido; None = todos aprovados (ou sem portão).
    ids_aprovados: tuple[str, ...] | None = None


@dataclass(frozen=True)
class RunsValor:
    runs: tuple[RunInfo, ...]
    registros: tuple[RegistroMomento, ...]
    aprovacoes: tuple[tuple[str, str], ...]

    @property
    def por_classe(self) -> dict[str, int]:
        contagem: dict[str, int] = {}
        for r in self.runs:
            contagem[r.classe] = contagem.get(r.classe, 0) + 1
        return dict(sorted(contagem.items()))


def _num(valor) -> float | None:
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def _parts(momento: dict) -> tuple[Parte, ...]:
    saida: list[Parte] = []
    for p in momento.get("parts") or ():
        if isinstance(p, dict):
            saida.append(
                Parte(
                    role=str(p.get("role") or ""),
                    u_start=str(p.get("u_start") or ""),
                    u_end=str(p.get("u_end") or ""),
                )
            )
    return tuple(saida)


def _registro(
    *,
    run: str,
    mid: str,
    momento: dict,
    episode: str,
    units: str,
    stage: str,
    prioridade: int,
    votes=0,
    verdict="",
    retention=None,
) -> RegistroMomento:
    return RegistroMomento(
        run=run,
        id=str(mid),
        moment_id=str(momento.get("id") or mid),
        episode=episode,
        start=_num(momento.get("start")),
        end=_num(momento.get("end")),
        u_start=str(momento.get("u_start") or ""),
        u_end=str(momento.get("u_end") or ""),
        parts=_parts(momento),
        title=str(momento.get("title") or ""),
        hook=str(momento.get("hook") or ""),
        category=str(momento.get("category") or ""),
        votes=int(votes or 0),
        verdict=str(verdict or ""),
        retention=_num(retention),
        units_sha1=units,
        stage=stage,
        prioridade=prioridade,
    )


def _candidatos(dados: dict, *, stage: str, prioridade: int, run: str, episode: str, units: str):
    """Registros dos `candidates` (critic/fit/candidate_pool) ou `clusters` (finder/pool)."""
    for chave in ("candidates", "clusters"):
        for item in dados.get(chave) or ():
            if not isinstance(item, dict):
                continue
            momento = item.get("moment") if isinstance(item.get("moment"), dict) else item
            if not isinstance(momento, dict):
                continue
            mid = item.get("id") or momento.get("id") or ""
            ret = item.get("retention")
            if isinstance(ret, dict):
                ret = ret.get("score")
            yield _registro(
                run=run,
                mid=str(mid),
                momento=momento,
                episode=episode,
                units=units,
                stage=stage,
                prioridade=prioridade,
                votes=item.get("votes", momento.get("votes", 0)),
                verdict=item.get("verdict") or item.get("verdict_do_arbitro") or item.get("critic_verdict") or "",
                retention=ret,
            )


def _transcricoes(t: Path) -> list[Path]:
    """Só `<ep>.json` e `<ep>.vN.json`: fora ficam aligned/progress/repair/yt_meta."""
    if not t.is_dir():
        return []
    return [p for p in sorted(t.glob("*.json")) if re.fullmatch(r"[^.]+\.json|[^.]+\.v\d+\.json", p.name)]


def _sha_das_transcricoes(campanha: Campaign) -> dict[str, str]:
    """sha1 do arquivo de transcrição -> id do episódio (para inferir o episódio do run)."""
    mapa: dict[str, str] = {}
    for p in _transcricoes(campanha.transcricao):
        try:
            sha = sha1_file(p)
        except OSError:
            continue
        mapa.setdefault(sha, p.stem.split(".")[0])
    return mapa


def _sha_atual_por_episodio(campanha: Campaign) -> dict[str, str]:
    """sha1 de `<ep>.json` (o vigente). Versões `.vN` e `.aligned` não entram."""
    mapa: dict[str, str] = {}
    for p in _transcricoes(campanha.transcricao):
        if p.stem.count("."):
            continue
        try:
            mapa.setdefault(p.stem, sha1_file(p))
        except OSError:
            continue
    return mapa


def _units_source(campanha: Campaign) -> dict[str, str]:
    raiz = campanha.cache / "units"
    if not raiz.is_dir():
        return {}
    mapa: dict[str, str] = {}
    for p in sorted(raiz.glob("*.json")):
        leitura = ler_json(p, ("units/1",))
        if not leitura.ok:
            continue
        dados = leitura.valor or {}
        stage = dados.get("_stage") or {}
        chave = str(stage.get("key") or p.stem)
        fonte = str(dados.get("source_sha1") or "")
        if fonte:
            mapa[chave] = fonte
    return mapa


def _episodio(
    run_json: dict,
    units: str,
    ep_por_sha: dict[str, str],
    units_source: dict[str, str],
    episodios: tuple[str, ...],
) -> tuple[str, Aviso | None]:
    ep = str(run_json.get("episode") or "")
    if ep:
        return ep, None
    fonte = units_source.get(units, "")
    if fonte and fonte in ep_por_sha:
        return ep_por_sha[fonte], None
    if len(episodios) == 1:
        return episodios[0], aviso("run_episodio_inferido", "", "run sem run.json: episódio inferido por ser a única live")
    return "", None


def _aprovacao(run_dir: Path) -> tuple[bool, str | None, tuple[str, ...] | None]:
    """Aprovação válida = `critic.approved.json` com data_sha1 igual ao do critic.json.

    Terceiro valor: `ids` do arquivo (None = todos aprovados).
    """
    aprov = ler_json(run_dir / "critic.approved.json", ("swarm_approval/1",))
    if not aprov.ok:
        return False, None, None
    critic = ler_json(run_dir / "critic.json", _SCHEMAS_FASE)
    if not critic.ok:
        return False, None, None
    a = str((aprov.valor or {}).get("data_sha1") or "")
    c = str((critic.valor or {}).get("data_sha1") or "")
    if not (a and c and a == c):
        return False, None, None
    ids = (aprov.valor or {}).get("ids")
    return True, a or None, tuple(str(i) for i in ids) if isinstance(ids, list) else None


def _classe(files: set[str], aprovado: bool, dados_por_arquivo: dict[str, dict]) -> str:
    if not files:
        return "vazio"
    if "resultado.json" in files:
        return "com_make"
    if "critic.approved.json" in files and aprovado:
        return "aprovado"
    if "critic.json" in files:
        return "no_portao"
    if "moments.json" in files and (dados_por_arquivo.get("moments.json") or {}).get("schema") == "moments/1":
        metodo = ((dados_por_arquivo.get("moments.json") or {}).get("method") or {}).get("name")
        return "legado_llm" if metodo == "llm" else "legado_find"
    if "candidate_pool.json" in files or "moment_finder.json" in files or "fit.json" in files:
        total = 0
        for nome in ("candidate_pool.json", "moment_finder.json", "fit.json"):
            dados = dados_por_arquivo.get(nome) or {}
            data = dados.get("data") if isinstance(dados.get("data"), dict) else dados
            total += len((data or {}).get("candidates") or ()) + len((data or {}).get("clusters") or ())
        return "sem_candidatos" if total == 0 else "so_finder"
    if "episode_map.json" in files:
        return "so_mapa"
    return "desconhecido"


def _moments_sobrescrito(p: Path) -> bool:
    """P3: `moments.json` final é o envelope da fase (`{"ids": [...]}`), sem `moments`."""
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return False
    if not isinstance(d, dict):
        return False
    return "ids" in d and not d.get("moments")


def ler(campanha: Campaign, episodios: tuple[str, ...] = ()) -> Leitura[RunsValor]:
    raiz = campanha.runs
    if not raiz.exists():
        return ok(RunsValor((), (), ()), ())
    if not raiz.is_dir():
        return falha("ausente", raiz, "runs não é uma pasta")

    ep_por_sha = _sha_das_transcricoes(campanha)
    ep_atual = _sha_atual_por_episodio(campanha)
    units_source = _units_source(campanha)
    runs: list[RunInfo] = []
    registros: dict[str, RegistroMomento] = {}
    aprovacoes: list[tuple[str, str]] = []
    schemas_vistos: list[str] = []
    algum_aceito = False
    avisos_globais: list[Aviso] = []

    for run_dir in sorted(p for p in raiz.iterdir() if p.is_dir()):
        nome = run_dir.name
        files = {p.name for p in run_dir.iterdir() if p.is_file()}
        dados: dict[str, dict] = {}
        avisos: list[Aviso] = []
        # P3: a fase `moments` grava o envelope no mesmo `moments.json` -> só ids.
        if "moments.json" in files and _moments_sobrescrito(run_dir / "moments.json"):
            avisos.append(
                aviso(
                    "moments_json_sobrescrito",
                    run_dir,
                    "moments.json só tem ids (fase `moments` grava por cima)",
                )
            )
            files.discard("moments.json")
        for arq in sorted(files & _ARQUIVOS_CONHECIDOS):
            leitura = ler_json(run_dir / arq, SCHEMAS if arq in _ARQUIVOS_COM_SCHEMA else ())
            if leitura.schemas_vistos:
                schemas_vistos.extend(leitura.schemas_vistos)
            if leitura.ok:
                algum_aceito = True
                dados[arq] = leitura.valor or {}
            else:
                avisos.extend(leitura.avisos)

        run_json = dados.get("run.json") or {}
        units = str(run_json.get("units_sha1") or "")
        if not units:
            for chave in ("critic.json", "fit.json", "candidate_pool.json", "moment_finder.json", "episode_map.json", "moments.json"):
                if chave in dados:
                    units = str(dados[chave].get("units_sha1") or "")
                    if units:
                        break
        if not units:
            units = str((dados.get("moments.json") or {}).get("units_sha1") or "")

        episode, aviso_ep = _episodio(run_json, units, ep_por_sha, units_source, episodios)
        if aviso_ep:
            avisos.append(aviso_ep)

        units_fonte = units_source.get(units, "")
        atual = ep_atual.get(episode, "")
        if not units_fonte:
            velha: bool | None = None
            avisos.append(aviso("units_nao_verificavel", run_dir, "cache de units ausente; não dá para comparar com a transcrição atual"))
        elif not atual:
            velha = None
        else:
            velha = units_fonte != atual

        aprovado, data_sha1, ids_aprovados = _aprovacao(run_dir)
        if aprovado and data_sha1:
            aprovacoes.append((nome, data_sha1))

        # P3: moments.json sobrescrito pelo envelope da fase (só tem ids).
        momentos_arq = dados.get("moments.json") or {}
        if momentos_arq.get("schema") in _SCHEMAS_FASE and momentos_arq.get("phase") == "moments":
            avisos.append(aviso("moments_json_sobrescrito", run_dir / "moments.json", "moments.json só tem ids (envelope da fase por cima do assemble)"))

        classe = _classe(files, aprovado, dados)

        # Registros: estágio mais avançado por id (critic > fit > legado/pool > finder).
        do_run: dict[str, RegistroMomento] = {}

        def _add(reg: RegistroMomento) -> None:
            atual = do_run.get(reg.id)
            if atual is None or reg.prioridade > atual.prioridade:
                do_run[reg.id] = reg

        if "critic.json" in dados:
            for reg in _candidatos(dados["critic.json"].get("data") or {}, stage="critic", prioridade=4, run=nome, episode=episode, units=units):
                _add(reg)
        if "fit.json" in dados:
            for reg in _candidatos(dados["fit.json"].get("data") or {}, stage="fit", prioridade=3, run=nome, episode=episode, units=units):
                _add(reg)
        if "candidate_pool.json" in dados:
            for reg in _candidatos(dados["candidate_pool.json"].get("data") or {}, stage="candidate_pool", prioridade=2, run=nome, episode=episode, units=units):
                _add(reg)
        if "moment_finder.json" in dados:
            for reg in _candidatos(dados["moment_finder.json"].get("data") or {}, stage="finder", prioridade=1, run=nome, episode=episode, units=units):
                _add(reg)
        if "moments.json" in dados:
            legado = dados["moments.json"]
            if legado.get("schema") == "moments/1":
                ep_legado = str(legado.get("episode") or episode)
                if ep_legado in ("", "episodio") and len(episodios) == 1:
                    ep_legado = episodios[0]
                for momento in legado.get("moments") or ():
                    if not isinstance(momento, dict):
                        continue
                    mid = momento.get("id") or ""
                    _add(
                        _registro(
                            run=nome,
                            mid=str(mid),
                            momento=momento,
                            episode=ep_legado,
                            units=str(legado.get("units_sha1") or units),
                            stage="legado",
                            prioridade=2,
                            votes=momento.get("votes", 0),
                            verdict=momento.get("verdict", ""),
                            retention="",
                        )
                    )

        for reg in do_run.values():
            registros[f"{nome}/{reg.id}"] = reg

        runs.append(
            RunInfo(
                nome=nome,
                schema=str(run_json.get("schema") or (dados.get("moments.json") or {}).get("schema") or ""),
                episode=episode,
                units_sha1=units,
                units_source_sha1=units_fonte,
                transcricao_velha=velha,
                classe=classe,
                arquivos=tuple(sorted(files)),
                portao_aprovado=aprovado,
                avisos=tuple(avisos),
                ids_aprovados=ids_aprovados,
            )
        )
        # Avisos do run também são avisos da porta: o modelo precisa deles.
        avisos_globais.extend(avisos)

    if not algum_aceito and schemas_vistos:
        return Leitura(
            False,
            None,
            tuple(sorted(set(schemas_vistos))),
            (aviso("formato_desconhecido", raiz, "nenhum arquivo de run com schema conhecido"),),
        )

    ordenados = tuple(registros[k] for k in sorted(registros))
    return ok(RunsValor(tuple(runs), ordenados, tuple(aprovacoes)), tuple(sorted(set(schemas_vistos))), tuple(avisos_globais))
