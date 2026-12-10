"""Momentos: dedup entre runs, identidade estável e ligação com clipes (PRD §7.4).

Módulo **puro**: nada de disco, relógio ou `core.paths`. As estruturas de entrada
são as das portas (`RegistroMomento`, `ClipeInfo`, `RejeicoesValor`), lidas por
atributo para não arrastar I/O para cá.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Sequence

from .leitores.base import Aviso, aviso
from .leitores.runs import RegistroMomento

# PRD §7.4.3 [M]: grupos únicos por limiar (segundos, ligação completa) —
# Benavidez 0,4/0,5/0,6/0,7/0,8 -> 19/19/19/20/21; shannon 27/27/27/27/30.
# 0,6 é o topo do patamar estável: separa mais sem quebrar duplicata real.
LIMIAR_DEDUP = 0.6
# PRD §7.4.5 [M]: |seg ∩ momento| / |seg| >= 0,5 ligou 15/15 clipes do Benavidez
# (10 com 1,0; mínimo 0,62 no 007). Não confundir com o limiar de dedup.
LIMIAR_CLIPE = 0.5
# Motivos de review que significam rejeição editorial do usuário (§7.4.5).
MOTIVOS_REJEICAO_USUARIO = frozenset({"compreensao", "gancho", "corte_emenda"})


@dataclass(frozen=True)
class Grupo:
    """Grupo de registros duplicados. `membros[0]` é a âncora (§7.4.4)."""

    ancora: str
    apelido: str
    episode: str
    membros: tuple[RegistroMomento, ...]

    @property
    def registro(self) -> RegistroMomento:
        return self.membros[0]

    @property
    def start(self) -> float | None:
        return self.registro.start

    @property
    def end(self) -> float | None:
        return self.registro.end

    @property
    def titulo(self) -> str:
        for m in self.membros:
            if m.title:
                return m.title
        return ""

    @property
    def votos(self) -> int:
        return max((m.votes for m in self.membros), default=0)

    @property
    def retention(self) -> float | None:
        valores = [m.retention for m in self.membros if m.retention is not None]
        return max(valores) if valores else None

    @property
    def runs(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(m.run for m in self.membros))

    @property
    def units_sha1(self) -> str:
        return self.registro.units_sha1

    def como_dict(self) -> dict[str, Any]:
        """Forma serializável e determinística (usada nos testes de dedup)."""
        return {
            "ancora": self.ancora,
            "apelido": self.apelido,
            "episode": self.episode,
            "start": self.start,
            "end": self.end,
            "titulo": self.titulo,
            "votos": self.votos,
            "membros": [f"{m.run}/{m.id}" for m in self.membros],
            "runs": list(self.runs),
        }


@dataclass(frozen=True)
class LigacaoClipe:
    numero: int
    titulo: str
    cobertura: float
    estado: str = ""
    motivos: tuple[str, ...] = ()


@dataclass(frozen=True)
class Ligacoes:
    """`por_momento`: âncora -> clipes (por número). `por_clipe`: número -> âncora."""

    por_momento: dict[str, tuple[LigacaoClipe, ...]]
    por_clipe: dict[int, str]

    def de(self, grupo: Grupo) -> tuple[LigacaoClipe, ...]:
        return self.por_momento.get(grupo.ancora, ())


def _valido(start: float | None, end: float | None) -> bool:
    return start is not None and end is not None and end > start


def sobreposicao(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    """`|A ∩ B| / min(|A|, |B|)` em segundos (§7.4.3). 0 se não toca."""
    inter = min(a_end, b_end) - max(a_start, b_start)
    if inter <= 0:
        return 0.0
    denominador = min(a_end - a_start, b_end - b_start)
    if denominador <= 0:
        return 0.0
    return inter / denominador


def cobertura(seg_start: float, seg_end: float, m_start: float, m_end: float) -> float:
    """`|seg ∩ momento| / |seg|` — quanto do segmento do clipe cai no momento (§7.4.5)."""
    duracao = seg_end - seg_start
    if duracao <= 0:
        return 0.0
    inter = min(seg_end, m_end) - max(seg_start, m_start)
    return max(0.0, inter) / duracao


def _chave(reg: RegistroMomento) -> tuple:
    # Ordem cronológica: run, estágio mais avançado primeiro, id (§7.4.3).
    # Os dois últimos campos só desempatam entradas patológicas com a mesma chave.
    return (reg.run, -reg.prioridade, reg.id, reg.moment_id, reg.start or 0.0, reg.end or 0.0)


def agrupar(registros: Iterable[RegistroMomento], limiar: float = LIMIAR_DEDUP) -> list[Grupo]:
    """Ligação **completa**: entra no 1º grupo cujo overlap com **todos** os membros é >= limiar.

    Só dentro do mesmo episódio e sempre em **segundos** (unidades mudam com a
    transcrição; segundos do vídeo não). Registros sem span válido não são
    comparáveis: abrem grupo próprio e não atraem ninguém.
    """
    membros: list[list[RegistroMomento]] = []
    for reg in sorted(registros, key=_chave):
        destino: int | None = None
        if _valido(reg.start, reg.end):
            for i, ms in enumerate(membros):
                if ms[0].episode != reg.episode:
                    continue
                comparaveis = [m for m in ms if _valido(m.start, m.end)]
                if not comparaveis:
                    continue
                if all(sobreposicao(m.start, m.end, reg.start, reg.end) >= limiar for m in comparaveis):
                    destino = i
                    break
        if destino is None:
            membros.append([reg])
        else:
            membros[destino].append(reg)
    return [
        Grupo(
            ancora=f"{ms[0].run}/{ms[0].id}",
            apelido=f"M{i + 1:02d}",
            episode=ms[0].episode,
            membros=tuple(ms),
        )
        for i, ms in enumerate(membros)
    ]


def ligar_clipes(
    grupos: Sequence[Grupo],
    clipes: Iterable[Any],
    minimo: float = LIMIAR_CLIPE,
) -> Ligacoes:
    """Liga cada clipe ao 1º momento cuja cobertura de algum segmento é >= `minimo`."""
    por_momento: dict[str, list[LigacaoClipe]] = {}
    por_clipe: dict[int, str] = {}
    for clipe in sorted(clipes, key=lambda c: c.numero):
        segmentos = tuple(s for s in (clipe.segments or ()) if _valido(s[0], s[1]))
        if not segmentos:
            continue
        melhor: tuple[Grupo, float] | None = None
        for grupo in grupos:
            if not _valido(grupo.start, grupo.end):
                continue
            cob = max(cobertura(s[0], s[1], grupo.start, grupo.end) for s in segmentos)
            if cob >= minimo and (melhor is None or cob > melhor[1]):
                melhor = (grupo, cob)
        if melhor is None:
            continue
        grupo, cob = melhor
        ligacao = LigacaoClipe(
            numero=clipe.numero,
            titulo=str(getattr(clipe, "titulo", "") or ""),
            cobertura=cob,
            estado=str(getattr(clipe, "estado", "") or ""),
            motivos=tuple(getattr(clipe, "motivos", ()) or ()),
        )
        por_momento.setdefault(grupo.ancora, []).append(ligacao)
        por_clipe[clipe.numero] = grupo.ancora
    return Ligacoes(
        por_momento={k: tuple(sorted(v, key=lambda c: c.numero)) for k, v in sorted(por_momento.items())},
        por_clipe=dict(sorted(por_clipe.items())),
    )


def avisos_ligacao(grupos: Sequence[Grupo], ligacoes: Ligacoes) -> tuple[Aviso, ...]:
    """`momento_em_2_clipes` (§7.4.5): o mesmo momento virou 2+ clipes."""
    saida: list[Aviso] = []
    for grupo in grupos:
        clipes = ligacoes.de(grupo)
        if len(clipes) >= 2:
            numeros = ", ".join(f"{c.numero:03d}" for c in clipes)
            saida.append(
                aviso(
                    "momento_em_2_clipes",
                    grupo.ancora,
                    f"{grupo.apelido} usado nos clipes {numeros}",
                )
            )
    return tuple(saida)


def _span(d: Any) -> tuple[float | None, float | None]:
    """Aceita `inicio/fim` (rotulos/erros) e `start/end` (exclusoes)."""
    if not isinstance(d, dict):
        return None, None

    def num(*chaves: str) -> float | None:
        for chave in chaves:
            try:
                if d.get(chave) is not None:
                    return float(d[chave])
            except (TypeError, ValueError):
                return None
        return None

    return num("inicio", "start"), num("fim", "end")


def _cobre_momento(grupo: Grupo, d: Any, minimo: float) -> bool:
    if not _valido(grupo.start, grupo.end):
        return False
    inicio, fim = _span(d)
    if not _valido(inicio, fim):
        return False
    # Trecho de rejeição/exclusão: mede quanto do **momento** ele cobre.
    return cobertura(grupo.start, grupo.end, inicio, fim) >= minimo


def estado(
    grupo: Grupo,
    rejeicoes: Any = None,
    clipes: Sequence[LigacaoClipe] = (),
    *,
    aprovacao: Any = None,
    minimo: float = LIMIAR_CLIPE,
) -> str:
    """Estado do momento (§7.4.5), na prioridade da tabela.

    `aprovacao`: o `critic.approved.json` **válido** do run da âncora (dict) ou
    `None` quando não há aprovação válida. `ids: None` no arquivo = todos
    aprovados (mesma convenção de `swarm.runner.write_approval`).
    """
    # Review editorial no clipe que usou o momento vale mais que "usado": sem
    # isto a regra seria inalcançável (a tabela do PRD lista `usado` primeiro).
    for clipe in clipes:
        if clipe.estado == "rejeitado" and MOTIVOS_REJEICAO_USUARIO.intersection(clipe.motivos):
            return "rejeitado_usuario"

    if clipes:
        numeros = ", ".join(f"{c.numero:03d}" for c in clipes)
        return f"usado: {numeros}"

    if aprovacao is not None:
        ids = aprovacao.get("ids") if isinstance(aprovacao, dict) else None
        if ids is not None and grupo.registro.id not in set(ids):
            return "rejeitado_usuario"

    if rejeicoes is not None:
        for rotulo in getattr(rejeicoes, "rotulos", ()) or ():
            if isinstance(rotulo, dict) and rotulo.get("nota") == 0 and _cobre_momento(grupo, rotulo, minimo):
                return "rejeitado_usuario"
        for range_ in getattr(rejeicoes, "exclusoes", ()) or ():
            if _cobre_momento(grupo, range_, minimo):
                return "excluido"
        for erro in getattr(rejeicoes, "erros", ()) or ():
            if _cobre_momento(grupo, erro, minimo):
                return "excluido"

    if grupo.membros and all(m.verdict == "rejeitado" for m in grupo.membros):
        return "rejeitado_ia"
    return "livre"
