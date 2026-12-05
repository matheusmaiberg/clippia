"""Logger centralizado do Clippia — eventos estruturados por comando.

Todo comando executado por `cli.output.executar` abre um `.jsonl` em
`.cache/clippia/<comando>-<timestamp>.jsonl`, irmão do `.log` de stdout. As factories
podem chamar `log.step/info/warn/error/artifact/metric` sem receber nada: o contexto é
um ContextVar, então não é preciso passar logger por todas as assinaturas.

Regras:
- Nunca registra segredos: chaves com key/token/secret/password/authorization são
  mascara­das, e o mesmo padrão é aplicado ao texto livre.
- Não muda contratos: é diagnóstico somente; `--json`/`--compact` continuam iguais,
  com o campo extra `log_jsonl` apontando para os eventos.
- Sem contexto (chamada direta de factory em teste), as funções são no-op.
"""
from __future__ import annotations

import contextvars
import json
import re
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from .atomicio import append_jsonl, write_text

_SECRETO_CHAVE = re.compile(r"(?i)api[_-]?key|token|secret|password|senha|authorization|credential")
_SECRETO_TEXTO = re.compile(r"(?i)\b(api[_-]?key|token|secret|password|senha|authorization|credential)\s*[:=]\s*(?:bearer\s+)?\S+")
_current: contextvars.ContextVar["Logger | None"] = contextvars.ContextVar("clippia_logger", default=None)


class Logger:
    def __init__(self, cmd: str, path: Path, echo: bool = False) -> None:
        self.cmd, self.path, self.echo = cmd, Path(path), echo
        self.t0 = time.perf_counter()
        self.n = 0
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def event(self, level: str, msg: str, *, echo: bool | None = None, **ctx: Any) -> None:
        self.n += 1
        def redact(s: str) -> str:
            return _SECRETO_TEXTO.sub(lambda m: m.group(1) + "=***", s)

        seguros: dict[str, Any] = {}
        for k, v in ctx.items():
            if v is None:
                continue
            if _SECRETO_CHAVE.search(k):
                seguros[k] = "***"
            elif isinstance(v, str):
                seguros[k] = redact(v)
            else:
                seguros[k] = v
        rec = {"n": self.n, "ts": datetime.now().isoformat(timespec="milliseconds"), "cmd": self.cmd,
               "t_s": round(time.perf_counter() - self.t0, 3), "level": level, "msg": redact(str(msg)), **seguros}
        append_jsonl(self.path, rec)
        if (self.echo if echo is None else echo):
            extras = " ".join(f"{k}={v}" for k, v in seguros.items())
            print(f"[{rec['t_s']:6.2f}s {level:<5}] {rec['msg']}" + (f"  {extras}" if extras else ""), flush=True)

    def step(self, msg: str, **ctx: Any) -> None:
        self.event("STEP", msg, **ctx)

    def info(self, msg: str, **ctx: Any) -> None:
        self.event("INFO", msg, **ctx)

    def warn(self, msg: str, codigo: str = "", **ctx: Any) -> None:
        self.event("WARN", msg, codigo=codigo or None, **ctx)

    def error(self, msg: str, codigo: str = "", **ctx: Any) -> None:
        self.event("ERROR", msg, codigo=codigo or None, **ctx)

    def ok(self, msg: str, **ctx: Any) -> None:
        self.event("OK", msg, **ctx)

    def artifact(self, path: str | Path, **ctx: Any) -> None:
        self.event("ARQUIVO", str(path), **ctx)

    def metric(self, nome: str, valor: Any, **ctx: Any) -> None:
        self.event("METRICA", nome, valor=valor, **ctx)

    def finish(self, status: str, **ctx: Any) -> None:
        # sem eventos anteriores, o FIM é só o fechamento silencioso do comando (mantém o stdout limpo)
        self.event("FIM", f"{self.cmd}: {status}", echo=self.n > 1, status=status, eventos=self.n,
                   wall_s=round(time.perf_counter() - self.t0, 3), **ctx)


@contextmanager
def command_log(cmd: str, path: Path, echo: bool = False):
    """Abre o contexto de log de um comando. Fecha com `finish('ok'|'erro')` automaticamente
    se o chamado terminar sem chamar `finish`."""
    lg = Logger(cmd, path, echo)
    token = _current.set(lg)
    try:
        yield lg
    finally:
        if not any(r.get("level") == "FIM" for r in _eventos(lg)):
            lg.finish("ok")
        _current.reset(token)


def _eventos(lg: Logger) -> list[dict]:
    if not lg.path.exists():
        return []
    out = []
    for line in lg.path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def current() -> Logger | None:
    return _current.get()


def step(msg: str, **ctx: Any) -> None:
    if lg := current():
        lg.step(msg, **ctx)


def info(msg: str, **ctx: Any) -> None:
    if lg := current():
        lg.info(msg, **ctx)


def warn(msg: str, codigo: str = "", **ctx: Any) -> None:
    if lg := current():
        lg.warn(msg, codigo, **ctx)


def error(msg: str, codigo: str = "", **ctx: Any) -> None:
    if lg := current():
        lg.error(msg, codigo, **ctx)


def ok(msg: str, **ctx: Any) -> None:
    if lg := current():
        lg.ok(msg, **ctx)


def artifact(path: str | Path, **ctx: Any) -> None:
    if lg := current():
        lg.artifact(path, **ctx)


def metric(nome: str, valor: Any, **ctx: Any) -> None:
    if lg := current():
        lg.metric(nome, valor, **ctx)


def finish(status: str, **ctx: Any) -> None:
    if lg := current():
        lg.finish(status, **ctx)
