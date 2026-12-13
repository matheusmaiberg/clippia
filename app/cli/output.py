"""Saída do CLI em três modos: normal (padrão), compacto e json.

O modo compacto captura o stdout do comando, guarda o texto completo em
`.cache/clippia/<comando>.log` e imprime só um resumo curto + o caminho do log.
Assim um agente não precisa ler centenas de linhas de progresso para ver o
resultado, mas nada se perde: o log completo continua disponível.

O modo json devolve um único objeto com o mesmo resumo (`--json`).
"""
from __future__ import annotations

import io
import json
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from core import log as clog
from core.atomicio import write_text
from core.paths import PROJECT_ROOT

MODOS = ("normal", "compacto", "json")
_modo = "normal"
_LOG_DIR = PROJECT_ROOT / ".cache" / "clippia"


def set_modo(modo: str) -> None:
    """Chamado por cli.main depois de extrair as flags globais do argv."""
    global _modo
    if modo not in MODOS:
        raise ValueError(f"modo de saída inválido: {modo!r}")
    _modo = modo


def modo() -> str:
    return _modo


class _Captura(io.StringIO):
    """StringIO com a interface mínima de stdout que os comandos usam."""

    encoding = "utf-8"
    errors = "strict"

    def reconfigure(self, **_: Any) -> None:
        pass

    def isatty(self) -> bool:
        return False


def caminho_log(cmd: str) -> Path:
    # Processos no mesmo segundo não compartilham .log/.jsonl nem o .tmp atômico.
    return _LOG_DIR / f"{cmd}-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}.log"


def resumo(texto: str, status: str, max_linhas: int = 6, max_chars: int = 700, largura: int = 140) -> list[str]:
    """Resultado primeiro:ERRO/AVISO/OK/caminhos, depois começo/fim, depois linhas de topo."""
    linhas = [l.rstrip() for l in texto.splitlines() if l.strip()]
    if not linhas:
        return [f"{cmd_rotulo(status)}: sem saída de texto"]

    def prioridade(i: int, linha: str) -> int:
        s = linha.strip()
        if re.match(r"^(ERRO|FALHA|AVISO|OK\b|ok\b|TOTAL\b|MERGE OK|->|log:|pronto|portão|render:|benchmark)", s, re.I):
            return 0
        if i == 0:
            return 1
        if i == len(linhas) - 1:
            return 2
        return 3 if not linha[:1].isspace() else 4

    inds = sorted(range(len(linhas)), key=lambda i: (prioridade(i, linhas[i]), i))[:max_linhas]
    out: list[str] = []
    for i in sorted(inds):
        linha = linhas[i]
        if len(linha) > largura:
            linha = linha[:largura - 1].rstrip() + "…"
        if sum(len(x) + 1 for x in out) + len(linha) > max_chars:
            break
        out.append(linha)
    if len(linhas) > len(out):
        out.append(f"… {len(linhas)} linhas no total (completo no log)")
    return out


def cmd_rotulo(status: str) -> str:
    return {"ok": "ok", "erro": "ERRO"}.get(status, status or "ok")


def executar(cmd: str, fn: Callable[[Any], Any], args: Any) -> None:
    """Roda `fn(args)` no modo atual, com logger centralizado sempre ativo.

    O logger grava `.cache/clippia/<cmd>-<ts>.jsonl` com STEP/INFO/WARN/ERROR/ARQUIVO/METRICA/FIM.
    No modo normal ele também ecoa no stdout; em compacto/json os eventos ficam só no jsonl.
    """
    log_path = caminho_log(cmd)
    jsonl = log_path.with_suffix(".jsonl")
    if modo() == "normal":
        with clog.command_log(cmd, jsonl, echo=True):
            try:
                fn(args)
            except SystemExit as e:
                codigo = e.code if isinstance(e.code, int) else (0 if e.code in (None, 0, "") else 1)
                clog.finish("erro" if codigo != 0 else "ok")
                raise
            except BaseException:
                clog.finish("erro")
                raise
        return

    real = sys.stdout
    cap = _Captura()
    sys.stdout = cap
    status, codigo, dados = "ok", None, None
    with clog.command_log(cmd, jsonl):
        try:
            ret = fn(args)
            dados = ret if isinstance(ret, dict) else None
        except SystemExit as e:
            codigo = e.code if isinstance(e.code, int) else (0 if e.code in (None, 0, "") else 1)
            status = "ok" if codigo == 0 else "erro"
            # SystemExit("motivo") não passa por print: preserva o diagnóstico no JSON/log.
            if codigo and not isinstance(e.code, int) and str(e) and str(e) not in cap.getvalue():
                print(str(e))
        except BaseException:
            sys.stdout = real
            write_text(log_path, cap.getvalue())
            clog.finish("erro")
            _emitir(cmd, status="erro", linhas=resumo(cap.getvalue(), "erro"), total=len(cap.getvalue().splitlines()), log=log_path, jsonl=jsonl)
            raise
        finally:
            sys.stdout = real
        clog.finish(status)

    write_text(log_path, cap.getvalue())
    linhas = resumo(cap.getvalue(), status)
    _emitir(cmd, status=status, linhas=linhas, total=len([l for l in cap.getvalue().splitlines() if l.strip()]), log=log_path, jsonl=jsonl, dados=dados)
    if codigo is not None and codigo != 0:
        raise SystemExit(codigo)


def _emitir(cmd: str, status: str, linhas: list[str], total: int, log: Path, jsonl: Path, dados: dict | None = None) -> None:
    if modo() == "json":
        obj = {"comando": cmd, "status": status, "linhas": total, "resumo": linhas,
               "log": str(log), "log_jsonl": str(jsonl)}
        if dados is not None:
            obj["dados"] = dados
        print(json.dumps(obj, ensure_ascii=False, default=str))
        return
    try:
        rel = log.relative_to(PROJECT_ROOT).as_posix()
        relj = jsonl.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        rel, relj = str(log), str(jsonl)
    print(f"{cmd}: {cmd_rotulo(status)} — {total} linha(s)")
    for linha in linhas:
        print("  " + linha)
    print(f"-> log: {rel} · eventos: {relj}")
