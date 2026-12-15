"""Comando `doctor`: verifica ambiente antes de iniciar qualquer fluxo."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from datetime import datetime


def _tem(cmd: str) -> bool:
    return shutil.which(cmd) is not None


FSMONITOR_LIMITE = 20


def avaliar_fsmonitor(n: int) -> tuple[str, str]:
    """Formato da checagem (puro, testável sem a máquina): (nivel, mensagem)."""
    if n > FSMONITOR_LIMITE:
        return "AVISO", (f"git fsmonitor--daemon: {n} processos (> {FSMONITOR_LIMITE}) — "
                         "daemons órfãos comem RAM/commit e já quebraram transcrição (rodada guillaume: "
                         "1.176 = 43,6 GB); limpe com `clippia doctor --fix` (dry-run) "
                         "ou `git fsmonitor--daemon stop` nos repos parados")
    return "OK", f"git fsmonitor--daemon: {n} processos"


FSMONITOR_IDADE_MIN_S = 3600  # 1 h: daemon mais novo que isso pode estar servindo repo ativo


def selecionar_orfaos_fsmonitor(processos, agora_ts: float,
                                idade_minima_s: int = FSMONITOR_IDADE_MIN_S) -> list[dict]:
    """Seleção pura dos daemons paráveis (rodada guillaume P10/F).

    Critério (todos juntos): command line de fsmonitor--daemon (já filtrado
    na listagem), idade >= ``idade_minima_s`` e pai morto/fora da lista
    (daemon destacado cujo processo-pai não existe mais). Daemon jovem ou
    com pai vivo nunca é selecionado — o git respawna o daemon na próxima
    operação no repo, então parar os antigos é recuperação, não perda.
    Entrada: dicts ``{pid, ppid, criado_ts}`` (epoch s).
    """
    vivos = {int(p["pid"]) for p in processos if isinstance(p, dict) and p.get("pid")}
    selecionados = []
    for p in processos:
        if not isinstance(p, dict) or not p.get("pid"):
            continue
        idade = agora_ts - float(p.get("criado_ts") or agora_ts)
        ppid = int(p.get("ppid") or 0)
        if idade >= idade_minima_s and (ppid == 0 or ppid not in vivos or ppid == int(p["pid"])):
            selecionados.append(p)
    return selecionados


def _listar_fsmonitor() -> list[dict] | None:
    """Lista `{pid, ppid, criado_ts}` dos daemons via CIM; sem PowerShell = None."""
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_Process -Filter \"Name='git.exe'\" | "
             "Where-Object {$_.CommandLine -like '*fsmonitor--daemon*'} | "
             "Select-Object ProcessId,ParentProcessId,CreationDate | ConvertTo-Json -Compress)"],
            capture_output=True, text=True, timeout=20)
        bruto = (r.stdout or "").strip()
        if not bruto:
            return []
        dados = json.loads(bruto)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if isinstance(dados, dict):
        dados = [dados]
    if not isinstance(dados, list):
        return None
    out = []
    for item in dados:
        if not isinstance(item, dict):
            continue
        criado = item.get("CreationDate")
        ts = None
        if isinstance(criado, (int, float)):
            ts = float(criado)
        elif isinstance(criado, str):
            try:
                ts = datetime.fromisoformat(criado.replace("Z", "+00:00")).timestamp()
            except ValueError:
                ts = None
        out.append({"pid": int(item.get("ProcessId") or 0),
                    "ppid": int(item.get("ParentProcessId") or 0),
                    "criado_ts": ts})
    return out


def _parar_pid(pid: int) -> None:
    """Para UM daemon selecionado (Stop-Process); falha vira erro nomeado."""
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command", f"Stop-Process -Id {int(pid)} -Force"],
        capture_output=True, text=True, timeout=20)
    if r.returncode != 0:
        raise RuntimeError(f"Stop-Process -Id {pid} falhou (código {r.returncode})")


def _contar_fsmonitor_daemons() -> int | None:
    """Conta `git.exe ... fsmonitor--daemon` via CIM; sem PowerShell/sem git = None (não inventa)."""
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_Process -Filter \"Name='git.exe'\" | "
             "Where-Object {$_.CommandLine -like '*fsmonitor--daemon*'}).Count"],
            capture_output=True, text=True, timeout=15)
        return int((r.stdout or "").strip().splitlines()[-1])
    except (OSError, ValueError, subprocess.SubprocessError, IndexError):
        return None


def _env_ok() -> tuple[bool, str]:
    """Confirma OPENROUTER_API_KEY definida (sem imprimir o valor)."""
    v = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENROUTER_API_KEY_WIN")
    if not v:
        return False, "nao definida"
    return True, "definida (valor oculto)"


def _cmd_fsmonitor_fix(a, *, listar=None, parar=None) -> None:
    """`doctor --fix`: órfãos antigos do fsmonitor (dry-run por padrão).

    Lista os selecionados por ``selecionar_orfaos_fsmonitor`` e só para com
    ``--apply`` (um ``Stop-Process`` por pid, erro nomeado isolado por pid).
    ``listar``/``parar`` injetáveis são costura de teste, não flag.
    """
    processos = (listar or _listar_fsmonitor)()
    if processos is None:
        print("=== clippia doctor --fix ===")
        print("  [AVISO] nao foi possivel listar os daemons (PowerShell indisponivel); nada foi parado")
        return
    agora = time.time()
    selecionados = selecionar_orfaos_fsmonitor(processos, agora)
    print("=== clippia doctor --fix (fsmonitor) ===")
    print(f"  daemons fsmonitor: {len(processos)} | orfaos antigos selecionados: {len(selecionados)}")
    for p in selecionados:
        idade_h = (agora - float(p.get("criado_ts") or agora)) / 3600
        print(f"  pid={p['pid']} ppid={p.get('ppid')} idade={idade_h:.1f}h")
    if not selecionados:
        print("  nada a parar.")
        return
    if not getattr(a, "apply", False):
        print("  [dry-run] nada foi parado; repita com --apply para encerrar os listados acima.")
        return
    parar_fn = parar or _parar_pid
    parados, falhas = [], []
    for p in selecionados:
        try:
            parar_fn(int(p["pid"]))
            parados.append(int(p["pid"]))
        except Exception as exc:  # um pid ruim não derruba os demais
            falhas.append(f"pid={p['pid']}: {exc}")
    print(f"  parados: {len(parados)} {parados if parados else ''}")
    for f in falhas:
        print(f"  [AVISO] {f}")


def cmd_doctor(a) -> None:
    if getattr(a, "fix", False):
        _cmd_fsmonitor_fix(a)
        return
    problemas: list[str] = []
    ok: list[str] = []
    avisos: list[str] = []

    ffmpeg = _tem("ffmpeg")
    ytdlp = _tem("yt-dlp")
    chave, chave_status = _env_ok()

    if ffmpeg:
        ok.append("ffmpeg: instalado")
    else:
        problemas.append("ffmpeg: nao encontrado (instale ffmpeg e adicione ao PATH)")

    if ytdlp:
        ok.append("yt-dlp: instalado")
    else:
        problemas.append("yt-dlp: nao encontrado (instale yt-dlp e adicione ao PATH)")

    if chave:
        ok.append(f"OPENROUTER_API_KEY: {chave_status}")
    else:
        problemas.append("OPENROUTER_API_KEY: nao definida (defina como env global Windows ou VSCode settings)")

    n_fsm = _contar_fsmonitor_daemons()
    if n_fsm is not None:
        nivel_fsm, msg_fsm = avaliar_fsmonitor(n_fsm)
        (avisos if nivel_fsm == "AVISO" else ok).append(msg_fsm)

    campanha = getattr(a, "campaign", "") or ""
    if campanha:
        try:
            from core.paths import Campaign
            from core import transcript_health
            from factories import stages  # noqa: F401  (registra units)
            c = Campaign.find(campanha)
            h = transcript_health.load(c, c.episode_id(getattr(a, "episode", "")))
            if h is None:
                problemas.append(f"transcricao de {c.name}: ainda nao existe")
            elif h.get("status") == "erro":
                problemas.append(f"transcricao de {c.name}: {transcript_health.resumo(h)}")
            else:
                ok.append(f"transcricao de {c.name}: {transcript_health.resumo(h)}")
        except (SystemExit, ValueError, OSError) as e:
            avisos.append(f"transcricao: nao foi possivel avaliar ({e})")

    print("=== clippia doctor ===")
    for o in ok:
        print(f"  [OK] {o}")
    for p in problemas:
        print(f"  [FALHA] {p}")
    for w in avisos:
        print(f"  [AVISO] {w}")
    print()
    if problemas:
        print("Corrija as falhas acima antes de usar comandos de IA ou renderizacao.")
        raise SystemExit(1)
    print("Ambiente OK. Pode seguir.")


def register(sub) -> None:
    sp = sub.add_parser("doctor", help="verifica ambiente: ffmpeg, yt-dlp, OPENROUTER_API_KEY e transcrição")
    sp.add_argument("--campaign", default="", help="apelido da campanha para checar a transcrição (opcional)")
    sp.add_argument("--episode", default="", help="id do episódio (obrigatório se a campanha tem 2+ lives)")
    sp.add_argument("--fix", action="store_true",
                    help="manutenção do fsmonitor: lista daemons órfãos antigos (dry-run; pare com --apply)")
    sp.add_argument("--apply", action="store_true",
                    help="com --fix: encerra de fato os daemons listados (sem --fix, ignorado)")
    sp.set_defaults(fn=cmd_doctor)
