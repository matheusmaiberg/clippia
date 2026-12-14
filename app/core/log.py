"""Logger centralizado do Clippia — eventos estruturados por comando.

Todo comando executado por `cli.output.executar` abre um `.jsonl` em
`.cache/clippia/<comando>-<timestamp>.jsonl`; o stdout legível por humanos vai
para o único log rolante `.cache/clippia/ultimas-1000.log` (ver `cli/output.py`). As factories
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
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from .atomicio import append_jsonl, write_text

_SECRETO_CHAVE = re.compile(r"(?i)api[_-]?key|token|secret|password|senha|authorization|credential")
_SECRETO_TEXTO = re.compile(r"(?i)\b(api[_-]?key|token|secret|password|senha|authorization|credential)\s*[:=]\s*(?:bearer\s+)?\S+")
_current: contextvars.ContextVar["Logger | None"] = contextvars.ContextVar("clippia_logger", default=None)
_fase: contextvars.ContextVar[str] = contextvars.ContextVar("clippia_fase", default="")


class Logger:
    def __init__(self, cmd: str, path: Path, echo: bool = False) -> None:
        self.cmd, self.path, self.echo = cmd, Path(path), echo
        self.t0 = time.perf_counter()
        self.n = 0
        self._lock = threading.RLock()                       # as chamadas LLM rodam em threads: contagem e escrita não podem se misturar
        self.llm: dict[tuple[str, str], dict] = {}           # (fase, modelo) -> acumulado das chamadas LLM (resumo no FIM)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def event(self, level: str, msg: str, *, echo: bool | None = None, **ctx: Any) -> None:
        with self._lock:
            self._event(level, msg, echo=echo, **ctx)

    def _event(self, level: str, msg: str, *, echo: bool | None = None, **ctx: Any) -> None:
        self.n += 1
        def redact(s: str) -> str:
            return _SECRETO_TEXTO.sub(lambda m: m.group(1) + "=***", s)

        seguros: dict[str, Any] = {}
        for k, v in ctx.items():
            if v is None:
                continue
            if _SECRETO_CHAVE.search(k) and not k.endswith("_tokens"):          # contadores (prompt_tokens...) não são segredo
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

    def llm_call(self, *, model: str, prompt_id: str, latency_s: float, cache_hit: bool = False, tentativa: int = 1, usage: dict | None = None,
                 requisicoes: int = 0, erro: str = "", timeout: bool = False) -> None:
        """UM evento por chamada LLM (sucesso, cache ou falha) com tokens separados; acumula por (fase, modelo) para o resumo do FIM."""
        u = usage or {}
        pt, ct, tt = int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0), int(u.get("total_tokens") or 0)
        fase = _fase.get()
        campos = dict(fase=fase or None, model=model, prompt_id=prompt_id, prompt_tokens=pt, completion_tokens=ct, total_tokens=tt or pt + ct,
                      latency_s=round(float(latency_s), 3), cache_hit=bool(cache_hit), tentativa=int(tentativa), requisicoes=int(requisicoes))
        with self._lock:
            a = self.llm.setdefault((fase, model), {"chamadas": 0, "cache_hits": 0, "erros": 0, "timeouts": 0, "requisicoes": 0,
                                                    "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "latency_s": 0.0})
            a["chamadas"] += 1
            a["cache_hits"] += bool(cache_hit)
            a["erros"] += bool(erro)
            a["timeouts"] += bool(timeout)
            a["requisicoes"] += int(requisicoes)
            a["prompt_tokens"] += pt
            a["completion_tokens"] += ct
            a["total_tokens"] += tt or pt + ct
            a["latency_s"] = round(a["latency_s"] + float(latency_s), 3)
            if erro:
                self._event("ERROR", "llm_call falhou", erro=erro[:300], timeout=bool(timeout), **campos)
            else:
                self._event("METRICA", "llm_call", valor=tt or pt + ct, **campos)

    def resumo_llm(self) -> list[dict]:
        return [{"fase": f or "-", "model": m, **v} for (f, m), v in sorted(self.llm.items())]

    def finish(self, status: str, **ctx: Any) -> None:
        # sem eventos anteriores, o FIM é só o fechamento silencioso do comando (mantém o stdout limpo)
        rows = self.resumo_llm()
        for r in rows:
            self.event("INFO", f"llm resumo {r['fase']} / {r['model']}", **{k: v for k, v in r.items() if k not in ("fase", "model")}, fase=r["fase"], model=r["model"])
        if rows:
            ctx = {"llm_chamadas": sum(r["chamadas"] for r in rows), "llm_cache_hits": sum(r["cache_hits"] for r in rows), "llm_erros": sum(r["erros"] for r in rows),
                   "llm_prompt_tokens": sum(r["prompt_tokens"] for r in rows), "llm_completion_tokens": sum(r["completion_tokens"] for r in rows),
                   "llm_total_tokens": sum(r["total_tokens"] for r in rows), **ctx}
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


@contextmanager
def fase(nome: str):
    """Marca a fase em curso: as chamadas LLM feitas dentro (inclusive nas threads criadas por `submit`) entram no resumo por fase/modelo."""
    token = _fase.set(nome)
    try:
        yield
    finally:
        _fase.reset(token)


def submit(ex, fn, *args, **kwargs):
    """`ex.submit` que leva o contexto do logger (ContextVar) para a thread: sem isto, o log das chamadas em paralelo se perde.
    Uma cópia do contexto POR chamada (um mesmo contexto não pode ser entrado por duas threads ao mesmo tempo)."""
    return ex.submit(contextvars.copy_context().run, fn, *args, **kwargs)


def llm_call(**kw: Any) -> None:
    if lg := current():
        lg.llm_call(**kw)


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
