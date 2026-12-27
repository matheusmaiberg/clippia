"""Registro manual de resultado de viewer + relatorio deterministico (PRD momentos-emocao-feedback).

Sem ML, sem score: so agregacoes observaveis (n, media, mediana) de
stayed_to_watch/hold_3s por gate (lote/reserva), viewer_effect e context_ok,
calculadas a partir do registro. Entradas com amostra < MIN_SAMPLE sao
nomeadas em `amostra_insuficiente` e excluidas dos agregados (sinal, nao verdade).

Schema `retencao/1` (uma linha JSON por clipe publicado, JSONL):
  schema        str fixo "retencao/1"
  clip_id       str nao-vazio (momento/variante)
  versao        str nao-vazia (ex.: "C12")
  variante      str opcional
  gate          "lote" | "reserva"
  viewer_effect enum de core.viewer_promise.VIEWER_EFFECTS
  context_ok    bool ou {"ok": bool, "note": str} (normalizado por normalize_context_ok)
  stayed_to_watch / hold_3s  numero 0..100; ao menos um presente
  measured_at   data "YYYY-MM-DD"
  platform      str nao-vazia
  amostra       inteiro >= 0 (views/amostra da medicao)
  fonte         str nao-vazia (ex.: "analytics manual", proxy usado)

Arquivo canonico: <campanha>/.clippia/avaliacao/retencao.jsonl (Campaign.retencao,
irmao de rotulos.jsonl; fora de bruto/). Preenchimento e manual/importado.
"""
from __future__ import annotations

import json
import statistics
from datetime import date
from pathlib import Path
from typing import Any

from core.viewer_promise import VIEWER_EFFECTS, normalize_context_ok

SCHEMA = "retencao/1"
MIN_SAMPLE = 100

_REQUIRED = ("schema", "clip_id", "versao", "gate", "viewer_effect", "context_ok",
             "measured_at", "platform", "amostra", "fonte")
_OPTIONAL = ("variante", "stayed_to_watch", "hold_3s")
_KNOWN = frozenset(_REQUIRED + _OPTIONAL)
_METRICS = ("stayed_to_watch", "hold_3s")
_GATES = ("lote", "reserva")


def _num_ok(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 100


def validate_entry(entry: Any, idx: int) -> list[str]:
    """Erros nomeados de uma entrada (linha idx, 1-based na mensagem)."""
    base = f"linha {idx}"
    if not isinstance(entry, dict):
        return [f"{base}: entrada precisa ser objeto JSON"]
    erros: list[str] = []
    for k in sorted(set(entry) - _KNOWN):
        erros.append(f"{base}: campo desconhecido '{k}'")
    for k in _REQUIRED:
        if k not in entry or entry.get(k) is None or (isinstance(entry.get(k), str) and not entry[k].strip()):
            erros.append(f"{base}: campo obrigatório '{k}' ausente")
    if entry.get("schema") not in (None, SCHEMA):
        erros.append(f"{base}: schema '{entry.get('schema')}' != '{SCHEMA}'")
    if "gate" in entry and entry.get("gate") not in _GATES and entry.get("gate") is not None:
        erros.append(f"{base}: gate '{entry.get('gate')}' inválido (esperado lote|reserva)")
    if "viewer_effect" in entry and entry.get("viewer_effect") not in VIEWER_EFFECTS:
        if entry.get("viewer_effect") is not None:
            erros.append(f"{base}: viewer_effect '{entry.get('viewer_effect')}' fora do enum {list(VIEWER_EFFECTS)}")
    if "context_ok" in entry and entry.get("context_ok") is not None:
        if normalize_context_ok(entry.get("context_ok"))["ok"] is None:
            erros.append(f"{base}: context_ok inválido {entry.get('context_ok')!r} (bool ou {{ok: bool, note}})")
    for m in _METRICS:
        if m in entry and entry[m] is not None and not _num_ok(entry[m]):
            erros.append(f"{base}: {m}={entry[m]!r} precisa ser número 0..100")
    if not any(entry.get(m) is not None for m in _METRICS):
        erros.append(f"{base}: informe stayed_to_watch e/ou hold_3s")
    if "measured_at" in entry and entry.get("measured_at") is not None:
        try:
            date.fromisoformat(str(entry["measured_at"]).strip())
        except ValueError:
            erros.append(f"{base}: measured_at '{entry.get('measured_at')}' inválido (esperado YYYY-MM-DD)")
    if "amostra" in entry and entry.get("amostra") is not None:
        a = entry["amostra"]
        if isinstance(a, bool) or not isinstance(a, int) or a < 0:
            erros.append(f"{base}: amostra={a!r} precisa ser inteiro >= 0")
    return erros


def validate_registry(entries: list[dict]) -> list[str]:
    erros: list[str] = []
    for i, e in enumerate(entries, start=1):
        erros.extend(validate_entry(e, i))
    return erros


def load_registry(path: Path) -> list[dict]:
    """Le o JSONL do registro. Ausente -> [] (nunca erro). Linha malformada -> ValueError nomeando a linha."""
    path = Path(path)
    if not path.exists():
        return []
    out: list[dict] = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"linha {i}: JSON inválido ({exc.msg})") from exc
    return out


def _agg(entries: list[dict]) -> dict[str, Any]:
    agg: dict[str, Any] = {"n": len(entries)}
    for m in _METRICS:
        vals = [float(e[m]) for e in entries if e.get(m) is not None]
        agg[m] = {
            "n": len(vals),
            "media": round(statistics.fmean(vals), 2) if vals else None,
            "mediana": round(float(statistics.median(vals)), 2) if vals else None,
        }
    return agg


def _group(entries: list[dict], key) -> dict[str, Any]:
    grupos: dict[str, list[dict]] = {}
    for e in entries:
        grupos.setdefault(str(key(e)), []).append(e)
    return {k: _agg(v) for k, v in sorted(grupos.items())}


def build_report(entries: list[dict], *, min_sample: int = MIN_SAMPLE) -> dict[str, Any]:
    """Relatorio deterministico a partir do registro (valida antes; invalido -> ValueError)."""
    erros = validate_registry(entries)
    if erros:
        raise ValueError("registro inválido: " + "; ".join(erros))
    insuficientes = sorted((e for e in entries if e["amostra"] < min_sample), key=lambda e: str(e["clip_id"]))
    validos = [e for e in entries if e["amostra"] >= min_sample]
    return {
        "schema": SCHEMA,
        "n_total": len(entries),
        "n_validos": len(validos),
        "min_sample": min_sample,
        "amostra_insuficiente": [str(e["clip_id"]) for e in insuficientes],
        "por_gate": _group(validos, lambda e: e["gate"]),
        "por_viewer_effect": _group(validos, lambda e: e["viewer_effect"]),
        "por_context_ok": _group(validos, lambda e: str(normalize_context_ok(e["context_ok"])["ok"]).lower()),
    }


def _fmt(m: dict[str, Any]) -> str:
    if m["media"] is None:
        return "—"
    return f"{m['media']} / {m['mediana']} (n={m['n']})"


def render_report(report: dict[str, Any]) -> str:
    """Tabela Markdown deterministica (sem nenhum score agregado)."""
    lines = [
        f"# Retencao real x gate ({SCHEMA})",
        "",
        f"- registros: {report['n_total']} (validos: {report['n_validos']}, amostra minima: {report['min_sample']})",
    ]
    if report["amostra_insuficiente"]:
        lines.append(f"- amostra insuficiente (excluidos dos agregados): {', '.join(report['amostra_insuficiente'])}")
    if not report["n_total"]:
        lines.append("- sem registros")
        return "\n".join(lines) + "\n"
    for titulo, chave in (("Por gate (passou_gate)", "por_gate"),
                          ("Por viewer_effect", "por_viewer_effect"),
                          ("Por context_ok", "por_context_ok")):
        lines += ["", f"## {titulo}", "",
                  "| grupo | n | stayed_to_watch media / mediana | hold_3s media / mediana |",
                  "|---|---|---|---|"]
        for nome, agg in report[chave].items():
            lines.append(f"| {nome} | {agg['n']} | {_fmt(agg['stayed_to_watch'])} | {_fmt(agg['hold_3s'])} |")
    return "\n".join(lines) + "\n"
