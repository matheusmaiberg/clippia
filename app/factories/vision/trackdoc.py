"""Contrato tipado do `track.json` (`track/1`): parser único + views derivadas.

Produtor (`vision/track.py`) continua montando o dict do cache; todo consumidor
(`edit/camera_plan`, `render.resolve_track`, CLI de vision) parseia UMA vez aqui.
A conversão tempo-de-origem -> tempo-concat mora SÓ aqui (`to_concat`/`cuts_concat`,
matemática idêntica à antiga função de cortes do `camera_plan.py`).
`to_dict()` faz round-trip: o formato em disco não muda (caches seguem válidos).
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

_TIPADOS = ("trechos", "chaves", "blocos", "janela_px", "fonte_w", "fonte_h",
            "fps_fonte", "avisos", "metricas", "params", "detector", "modelo", "chave")


class TrackSemChavesError(ValueError):
    """`chaves` ausente/vazia no doc do track: erro nomeado e tipado (mensagem estável
    "trackdoc sem chaves"); as costuras o reconhecem pelo tipo, não pela string."""


@dataclass(frozen=True)
class TrackDocument:
    """Documento de tracking já parseado. Imutável na forma (tuplas); `blocos`/`metricas`/
    `params` são dicts crus preservados (cópias do doc de origem)."""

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

    @classmethod
    def from_dict(cls, doc: dict) -> "TrackDocument":
        """Parse único do dict cru do `track.json`. Chave opcional ausente -> default vazio;
        `chaves` ausente/vazia -> TrackSemChavesError (ValueError nomeado; nada de KeyError)."""
        if not isinstance(doc, dict) or not doc.get("chaves"):
            raise TrackSemChavesError("trackdoc sem chaves")
        return cls._parse(doc)

    @classmethod
    def _from_dict_allow_empty(cls, doc: dict) -> "TrackDocument":
        """Parse tolerante p/ a fronteira do `CameraPlan`: doc `{}`/sem chaves degrada para
        documento vazio (plano neutro), preservando `trechos`/`blocos` p/ os cortes como hoje."""
        if not isinstance(doc, dict):
            doc = {}
        return cls._parse(doc)

    @classmethod
    def _parse(cls, doc: dict) -> "TrackDocument":
        return cls(
            trechos=tuple((float(a), float(b)) for a, b in (doc.get("trechos") or [])),
            chaves=tuple(tuple(float(v) for v in k) for k in (doc.get("chaves") or [])),
            blocos=tuple(copy.deepcopy(b) for b in (doc.get("blocos") or [])),
            janela_px=float(doc.get("janela_px") or 0),
            fonte_w=float(doc.get("fonte_w") or 0),
            fonte_h=float(doc.get("fonte_h") or 0),
            fps_fonte=float(doc.get("fps_fonte") or 0),
            avisos=tuple(str(a) for a in (doc.get("avisos") or [])),
            metricas=copy.deepcopy(doc.get("metricas") or {}),
            params=copy.deepcopy(doc.get("params") or {}),
            detector=str(doc.get("detector") or ""),
            modelo=str(doc.get("modelo") or ""),
            chave=str(doc.get("chave") or ""),
            _extra={k: copy.deepcopy(v) for k, v in doc.items() if k not in _TIPADOS},
            _presentes=frozenset(k for k in _TIPADOS if k in doc),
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

    def cuts_concat(self) -> list[float]:
        """Instantes de troca de plano (tempo concat): emendas de trecho (início > 0) +
        fronteiras de bloco (`blocos[].de` em tempo de origem) dentro dos trechos."""
        cs = {round(c0, 3) for _, _, c0 in self._spans() if c0 > 0}
        for _bl in self.blocos:
            _c = self.to_concat(float((_bl or {}).get("de", 0)))
            if _c:
                cs.add(round(_c, 3))
        return sorted(cs)

    def graph_keys(self) -> list[list[float]]:
        """Cópia das chaves `[t, cx, nose_dx, nose_dy, ...]` p/ o grafo; mutar a lista
        devolvida não corrompe o documento."""
        return [list(k) for k in self.chaves]

    def to_dict(self) -> dict:
        """Round-trip do dict do cache: campos tipados presentes no doc original (serializados
        de volta como listas/valores) + todos os extras preservados, valores idênticos."""
        out = copy.deepcopy(self._extra)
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
