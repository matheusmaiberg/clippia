"""Contrato tipado do `track.json` (`track/1`): parser único + views derivadas.

Produtor (`vision/track.py`) continua montando o dict do cache; todo consumidor
(`edit/camera_plan`, `render.resolve_track`, CLI de vision) parseia UMA vez aqui.
A conversão tempo-de-origem -> tempo-concat mora SÓ aqui (`to_concat`/`cuts_concat`,
matemática idêntica à antiga função de cortes do `camera_plan.py`).
`to_dict()` faz round-trip lossless para docs vindos de `from_dict`/`_from_dict_allow_empty`
(valores crus do doc de entrada preservados; o formato em disco não muda, caches seguem
válidos). Em construção direta sem parse, `to_dict()` serializa os campos canônicos.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

_TIPADOS = ("trechos", "chaves", "blocos", "janela_px", "fonte_w", "fonte_h",
            "fps_fonte", "avisos", "metricas", "params", "detector", "modelo", "chave")


class TrackSemChavesError(ValueError):
    """`chaves` ausente/vazia no doc do track: erro nomeado e tipado (mensagem estável
    "trackdoc sem chaves"); as costuras o reconhecem pelo tipo, não pela string."""


def _num(value, where: str) -> float:
    """`float()` com o caminho do campo na mensagem: doc malformado falha cedo e localizável.
    `ValueError` malformado continua `ValueError`; entrada de tipo não numérico (`None`,
    objeto) tem o `TypeError` convertido no mesmo `ValueError` nomeado. Sem exceção nova."""
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"trackdoc: valor numérico inválido em {where}: {value!r}") from exc


@dataclass(frozen=True)
class TrackDocument:
    """Documento de tracking já parseado. Imutável na forma (tuplas); `blocos`/`metricas`/
    `params` são dicts crus preservados e SOMENTE LEITURA: mutá-los não é contrato e não
    altera as views — `cuts_concat`/`to_dict` saem de snapshots tirados no parse, e
    `graph_keys` devolve cópias.

    Parse é fail-fast: campo numérico malformado (ex.: `chaves=[["abc", 900]]` ou
    `blocos[].de`) levanta `ValueError` já no `from_dict`/`_from_dict_allow_empty` (e,
    portanto, no `__init__` do `CameraPlan` e em todos os consumidores do parse), com o
    caminho do campo na mensagem. `blocos[].de` entra na validação pelo snapshot de cortes,
    então a garantia vale também p/ a CLI de vision e o render sem face_anchor. Não existe
    modo lazy; o produtor (`vision/track.py`) escreve números válidos, então esse caminho
    é inalcançável a partir dele.
    """

    trechos: tuple[tuple[float, float], ...] = ()
    chaves: tuple[tuple[float, ...], ...] = ()
    blocos: tuple[dict, ...] = ()
    janela_px: float = 0.0
    fonte_w: float = 0.0
    fonte_h: float = 0.0
    fps_fonte: float = 0.0
    avisos: tuple[str, ...] = ()
    metricas: dict = field(default_factory=dict)
    params: dict = field(default_factory=dict)
    detector: str = ""
    modelo: str = ""
    chave: str = ""
    _extra: dict = field(default_factory=dict, compare=False, repr=False)
    _presentes: frozenset = field(default=frozenset(_TIPADOS), compare=False, repr=False)
    _raw: dict = field(default_factory=dict, compare=False, repr=False)
    # `init=False`: `dataclasses.replace` não herda o cache; o `__post_init__` recalcula.
    _cuts: tuple[float, ...] | None = field(default=None, init=False, compare=False, repr=False)

    def __post_init__(self) -> None:
        # Snapshot dos cortes no parse: mutação posterior dos dicts crus de `blocos` não
        # vaza para a view pública (contrato de somente leitura documentado acima).
        if self._cuts is None:
            object.__setattr__(self, "_cuts", tuple(self._cuts_live()))

    @classmethod
    def from_dict(cls, doc: dict) -> "TrackDocument":
        """Parse único do dict cru do `track.json`. Chave opcional ausente -> default vazio;
        `chaves` ausente/vazia -> TrackSemChavesError (ValueError nomeado; nada de KeyError).

        EAGER/FAIL-FAST: campo numérico malformado (ex.: `chaves=[["abc", 900]]`) levanta
        ValueError aqui, com o caminho do campo (`chaves[0][0]`) na mensagem. O parse nunca
        é adiado para o primeiro uso da view — quem chama (ex.: `CameraPlan`) falha cedo."""
        if not isinstance(doc, dict) or not doc.get("chaves"):
            raise TrackSemChavesError("trackdoc sem chaves")
        return cls._parse(doc)

    @classmethod
    def _from_dict_allow_empty(cls, doc: dict) -> "TrackDocument":
        """Parse tolerante p/ a fronteira do `CameraPlan`: doc `{}`/sem chaves degrada para
        documento vazio (plano neutro), preservando `trechos`/`blocos` p/ os cortes como hoje.
        Campo numérico malformado continua fail-fast (ValueError), igual ao `from_dict`."""
        if not isinstance(doc, dict):
            doc = {}
        return cls._parse(doc)

    @classmethod
    def _parse(cls, doc: dict) -> "TrackDocument":
        trechos = tuple((_num(a, f"trechos[{i}][0]"), _num(b, f"trechos[{i}][1]"))
                        for i, (a, b) in enumerate(doc.get("trechos") or []))
        chaves = tuple(tuple(_num(v, f"chaves[{i}][{j}]") for j, v in enumerate(k))
                       for i, k in enumerate(doc.get("chaves") or []))
        return cls(
            trechos=trechos,
            chaves=chaves,
            blocos=tuple(copy.deepcopy(b) for b in (doc.get("blocos") or [])),
            janela_px=_num(doc.get("janela_px") or 0, "janela_px"),
            fonte_w=_num(doc.get("fonte_w") or 0, "fonte_w"),
            fonte_h=_num(doc.get("fonte_h") or 0, "fonte_h"),
            fps_fonte=_num(doc.get("fps_fonte") or 0, "fps_fonte"),
            avisos=tuple(str(a) for a in (doc.get("avisos") or [])),
            metricas=copy.deepcopy(doc.get("metricas") or {}),
            params=copy.deepcopy(doc.get("params") or {}),
            detector=str(doc.get("detector") or ""),
            modelo=str(doc.get("modelo") or ""),
            chave=str(doc.get("chave") or ""),
            _extra={k: copy.deepcopy(v) for k, v in doc.items() if k not in _TIPADOS},
            _presentes=frozenset(k for k in _TIPADOS if k in doc),
            # Snapshot cru p/ `to_dict` (tipos originais; independente dos dicts parseados).
            _raw={k: copy.deepcopy(doc[k]) for k in _TIPADOS if k in doc},
        )

    # ---------------------------------------------------------------- views

    @property
    def spans_duration_s(self) -> float:
        """Soma das durações dos trechos (tempo concat total, pré-speed)."""
        return sum(b - a for a, b in self.trechos)

    def _spans(self):
        spans, acc = [], 0.0
        for a, b in self.trechos:
            spans.append((a, b, acc))
            acc += b - a
        return spans

    def to_concat(self, t_origem: float) -> float | None:
        """Tempo de origem -> tempo concatenado; fora de qualquer trecho -> None."""
        u = float(t_origem)
        return next((c0 + (u - a) for a, b, c0 in self._spans() if a - 1e-6 <= u <= b + 1e-6), None)

    def _cuts_live(self) -> list[float]:
        """Cálculo dos cortes a partir do estado do parse (usado 1× no `__post_init__`)."""
        cs = {round(c0, 3) for _, _, c0 in self._spans() if c0 > 0}
        for i, _bl in enumerate(self.blocos):
            _c = self.to_concat(_num((_bl or {}).get("de", 0), f"blocos[{i}].de"))
            if _c:
                cs.add(round(_c, 3))
        return sorted(cs)

    def cuts_concat(self) -> list[float]:
        """Instantes de troca de plano (tempo concat): emendas de trecho (início > 0) +
        fronteiras de bloco (`blocos[].de` em tempo de origem) dentro dos trechos.
        Cópia do snapshot do parse: mutar `blocos` depois não muda esta view. Sem snapshot
        (`_cuts is None`, ex. objeto sem `__post_init__`) calcula ao vivo em vez de []."""
        return list(self._cuts_live() if self._cuts is None else self._cuts)

    def graph_keys(self) -> list[list[float]]:
        """Cópia das chaves `[t, cx, nose_dx, nose_dy, ...]` p/ o grafo; mutar a lista
        devolvida não corrompe o documento."""
        return [list(k) for k in self.chaves]

    def to_dict(self) -> dict:
        """Round-trip LOSSLESS para docs de `from_dict`/`_from_dict_allow_empty`: devolve os
        valores CRUS DO DOC DE ENTRADA, com os tipos originais preservados (`fonte_w: 1920`
        continua int; `0.0` continua float) e todos os extras. `json.dumps(td.to_dict(),
        sort_keys=True)` == `json.dumps(doc, sort_keys=True)` (ordem de chaves pode variar).
        O dict devolvido é cópia: mutá-lo não afeta o documento, e mutações posteriores nos
        dicts públicos (`blocos`/`metricas`/`params`) não refletem aqui — é snapshot do parse.

        Construção direta sem parse (sem `_raw`) não tem doc de entrada: serializa os campos
        tipados presentes em `_presentes` no formato canônico (defaults quando não passados)."""
        out = copy.deepcopy(self._extra)
        if self._raw:
            out.update(copy.deepcopy(self._raw))
            return out
        p = self._presentes
        if "trechos" in p:
            out["trechos"] = [[float(a), float(b)] for a, b in self.trechos]
        if "chaves" in p:
            out["chaves"] = [list(k) for k in self.chaves]
        if "blocos" in p:
            out["blocos"] = copy.deepcopy(list(self.blocos))
        if "janela_px" in p:
            out["janela_px"] = self.janela_px
        if "fonte_w" in p:
            out["fonte_w"] = self.fonte_w
        if "fonte_h" in p:
            out["fonte_h"] = self.fonte_h
        if "fps_fonte" in p:
            out["fps_fonte"] = self.fps_fonte
        if "avisos" in p:
            out["avisos"] = list(self.avisos)
        if "metricas" in p:
            out["metricas"] = copy.deepcopy(self.metricas)
        if "params" in p:
            out["params"] = copy.deepcopy(self.params)
        if "detector" in p:
            out["detector"] = self.detector
        if "modelo" in p:
            out["modelo"] = self.modelo
        if "chave" in p:
            out["chave"] = self.chave
        return out
