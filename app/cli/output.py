"""Saída do CLI em três modos: normal (padrão), compacto e json.

O modo compacto captura o stdout do comando, acrescenta o texto completo ao
único log legível rolante `.cache/clippia/ultimas-1000.log` (no máximo as
últimas 1000 linhas, entre comandos) e imprime só um resumo curto + o caminho
do log. Assim um agente não precisa ler centenas de linhas de progresso para
ver o resultado. O `.jsonl` de eventos por comando continua como artefato de
máquina (ver `core/log.py`).

O modo json devolve um único objeto com o mesmo resumo (`--json`).
"""
from __future__ import annotations

import io
import json
import os
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from core import log as clog
from core.paths import PROJECT_ROOT

MODOS = ("normal", "compacto", "json")
_modo = "normal"
_LOG_DIR = PROJECT_ROOT / ".cache" / "clippia"
LOG_ROLLING = "ultimas-1000.log"
LOG_MAX_LINHAS = 1000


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


def caminho_rolling() -> Path:
    """O único log legível por humanos: rolante, com no máximo as últimas 1000 linhas."""
    return _LOG_DIR / LOG_ROLLING


def caminho_log(cmd: str = "") -> Path:
    """Compat: o papel de `log` do resumo agora é o arquivo rolante único (não muda por comando)."""
    return caminho_rolling()


def caminho_jsonl(cmd: str) -> Path:
    # Processos no mesmo segundo não compartilham .jsonl nem o .tmp atômico.
    return _LOG_DIR / f"{cmd}-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}.jsonl"


def _acrescentar_rolling(cmd: str, texto: str) -> Path:
    """Append das linhas do comando ao rolling + trim para as últimas 1000, escrita atômica.

    UTF-8 com BOM (`utf-8-sig`): o PowerShell lê os acentos certos com e sem `-Encoding UTF8`.
    Limitação: comandos concorrentes fazem read-modify-write e o último rename vence
    (linhas do outro podem se perder), mas o arquivo nunca corrompe nem passa de 1000 linhas.
    """
    path = caminho_rolling()
    path.parent.mkdir(parents=True, exist_ok=True)
    antigas = path.read_text(encoding="utf-8-sig", errors="replace").splitlines() if path.exists() else []
    novas = [f"--- {cmd} {datetime.now().isoformat(timespec='seconds')} ---", *texto.splitlines()]
    linhas = (antigas + novas)[-LOG_MAX_LINHAS:]
    if len(linhas) > LOG_MAX_LINHAS:  # defensivo: o slice acima já garante, mas o teto é contrato
        linhas = linhas[-LOG_MAX_LINHAS:]
    conteudo = "\n".join(l.lstrip("\ufeff") for l in linhas) + "\n"
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_text(conteudo, encoding="utf-8-sig", newline="\n")
    os.replace(tmp, path)
    return path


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
    Em compacto/json, o stdout capturado vai para o único log rolante
    `.cache/clippia/ultimas-1000.log` (≤1000 linhas). No modo normal ele também
    ecoa no stdout; em compacto/json os eventos ficam só no jsonl.
    """
    log_path = caminho_log(cmd)
    jsonl = caminho_jsonl(cmd)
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
            dados = getattr(e, "dados", None) if isinstance(getattr(e, "dados", None), dict) else dados
            # SystemExit("motivo") não passa por print: preserva o diagnóstico no JSON/log.
            if codigo and not isinstance(e.code, int) and str(e) and str(e) not in cap.getvalue():
                print(str(e))
        except BaseException:
            sys.stdout = real
            _acrescentar_rolling(cmd, cap.getvalue())
            clog.finish("erro")
            _emitir(cmd, status="erro", linhas=resumo(cap.getvalue(), "erro"), total=len(cap.getvalue().splitlines()), log=log_path, jsonl=jsonl)
            raise
        finally:
            sys.stdout = real
        clog.finish(status)

    _acrescentar_rolling(cmd, cap.getvalue())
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
