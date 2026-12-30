"""`clippia submit-tray`: ícone na bandeja do Windows p/ a fila única.

Substitui o polling agendado (que piscava uma janela CMD a cada 2min):
um processo `pythonw` (sem console) mostra o ícone na bandeja e roda, a
cada 2min, o MESMO dono único da fila (`submitqueue.cmd_submit_queue_todas`
com `--all-campaigns --submit`). Nenhuma regra mora aqui: crash-safety,
lock, intent, teto e adoção continuam sendo da fila; o tray só dispara,
captura a saída p/ o log (pythonw não tem stdout) e exibe o estado.

Fechar pelo menu (Sair) = para o loop e fecha o ícone, estilo Discord.
`pystray` é import preguiçoso (só no ícone): este módulo importa e o
modo `--once` roda sem a lib instalada.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from factories.campaign import submitqueue as SQ

INTERVALO_PADRAO_S = 120


@dataclass
class EstadoTray:
    """Estado exibível do tray (tooltip/menu). Nunca é fonte de verdade:
    a fila vive em disco; aqui só o resumo do último ciclo."""
    pausado: bool = False
    ciclos: int = 0
    erros: int = 0
    ultimo_em: str = ""
    ultimo_resultado: str = "ainda sem ciclo"
    proximo_submit: str = ""

    def resumo(self) -> str:
        """1 linha p/ tooltip do ícone."""
        rot = f"Clippia SubmitTray: {self.ultimo_resultado}"
        if self.pausado:
            rot += " (PAUSADO)"
        rot += f"; último ciclo {self.ultimo_em or '-'}"
        rot += f"; próximo envio {self.proximo_submit or '-'}"
        rot += f"; ciclos {self.ciclos}"
        return rot

    def status_texto(self) -> str:
        """Multi-linha p/ o item Status do menu."""
        return "\n".join([
            f"Estado: {'pausado' if self.pausado else 'rodando'}",
            f"Último ciclo: {self.ultimo_em or '-'}",
            f"Resultado: {self.ultimo_resultado}",
            f"Próximo envio agendado: {self.proximo_submit or '-'}",
            f"Ciclos: {self.ciclos} (erros {self.erros})",
        ])


def montar_args() -> argparse.Namespace:
    """Namespace equivalente a `submit-queue --all-campaigns --submit`
    (relógio real resolvido pela fila a cada ciclo)."""
    return argparse.Namespace(
        campaign="", all_campaigns=True, clip="", platform="",
        submit=True, force_expired=False, at="", state_dir="",
        browser="auto", browser_id="", headless=False, cr_cdp_url="")


def _gravar_bloco(log_path, agora_iso: str, texto: str) -> None:
    p = Path(log_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if texto and not texto.endswith("\n"):
        texto += "\n"
    with p.open("a", encoding="utf-8") as fh:
        fh.write(f"\n=== ciclo {agora_iso} ===\n{texto}")


def executar_ciclo(estado: EstadoTray, runner, log_path,
                   agora_iso: str = "") -> dict:
    """Roda 1 ciclo da fila capturando a saída p/ o log; atualiza o estado.

    Runner que levanta `Exception` vira `{"erro": "Tipo: msg"}` nomeado;
    `SystemExit` AGREGADO da fila (destino) usa o `.dados` que ele carrega
    (itens já processados não se perdem). Nada propaga: o loop continua e
    a fila stateless retoma no próximo ciclo."""
    agora = SQ._agora_iso(str(agora_iso or ""))
    buf = io.StringIO()
    erro_txt = ""
    try:
        with contextlib.redirect_stdout(buf):
            dados = runner(montar_args())
    except SystemExit as exc:
        dados = getattr(exc, "dados", None) or {"falhas": [str(exc)], "fila": []}
        erro_txt = f"SystemExit: {exc}"
    except Exception as exc:  # isolamento do ciclo: loga nomeado e segue
        erro_txt = f"{type(exc).__name__}: {exc}"
        dados = {"erro": erro_txt, "falhas": [erro_txt], "fila": []}
    if not isinstance(dados, dict):
        dados = {"falhas": [f"resultado inesperado do runner: {type(dados).__name__}"],
                 "fila": []}
        erro_txt = erro_txt or "resultado_inesperado_do_runner"
    estado.ciclos += 1
    if erro_txt:
        estado.erros += 1
    if dados.get("erro"):
        estado.ultimo_resultado = str(dados["erro"])
    elif dados.get("falhas"):
        estado.ultimo_resultado = f"falhas: {len(dados['falhas'])} nomeada(s) — ver log"
    else:
        estado.ultimo_resultado = "ok"
    agendados = [str(e.get("submit_at"))
                 for e in (dados.get("fila") or [])
                 if e.get("estado") == "scheduled" and e.get("submit_at")]
    estado.proximo_submit = min(agendados) if agendados else ""
    estado.ultimo_em = agora
    texto = buf.getvalue()
    if erro_txt and erro_txt not in texto:
        texto += f"ERRO {erro_txt}\n"
    _gravar_bloco(log_path, agora, texto)
    return dados


def _esperar_padrao(parar: threading.Event, rodar: threading.Event):
    def esperar(segundos: float) -> str:
        fim = time.monotonic() + max(0.0, float(segundos))
        while True:
            if parar.is_set():
                return "parar"
            if rodar.is_set():
                rodar.clear()
                return "rodar"
            restante = fim - time.monotonic()
            if restante <= 0:
                return "timeout"
            parar.wait(min(1.0, restante))
    return esperar


def loop_tray(estado: EstadoTray, runner, log_path, *,
              intervalo_s: float = INTERVALO_PADRAO_S, esperar_fn=None,
              parar_evento: threading.Event | None = None,
              rodar_evento: threading.Event | None = None) -> int:
    """Loop do tray: ciclo (se não pausado) -> espera -> repete.

    `esperar_fn(segundos)` retorna "parar"|"rodar"|"timeout"; default
    espera fatiada nos eventos (Sair/Rodar agora acordam na hora).
    Ciclo pausado é pulado com 1 linha no log. Retorna ciclos executados."""
    parar = parar_evento or threading.Event()
    rodar = rodar_evento or threading.Event()
    esperar = esperar_fn or _esperar_padrao(parar, rodar)
    executados = 0
    while True:
        if esperar_fn is None and parar.is_set():
            break
        if estado.pausado:
            _gravar_bloco(log_path, SQ._agora_iso(""),
                          "PAUSADO: ciclo pulado (retome pelo menu do ícone)\n")
        else:
            executar_ciclo(estado, runner, log_path)
            executados += 1
        if esperar(float(intervalo_s)) == "parar":
            break
    return executados


def icone_imagem(pausado: bool = False):
    """Imagem do ícone 64x64 (PIL): fundo escuro, "C" claro; ponto laranja
    no canto quando pausado."""
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([4, 4, 59, 59], radius=14,
                        fill=(24, 28, 36, 255), outline=(255, 255, 255, 120),
                        width=2)
    try:
        fonte = ImageFont.load_default(size=30)
    except (TypeError, OSError):
        fonte = ImageFont.load_default()
    d.text((32, 34), "C", font=fonte, fill=(255, 255, 255, 255), anchor="mm")
    if pausado:
        d.ellipse([45, 7, 59, 21], fill=(255, 165, 0, 255))
    return img


def caminho_log() -> Path:
    """`<repo>/.cache/clippia/submit-tray.log` (raiz = parents[3], molde
    `contentrewards.perfil_padrao`)."""
    return Path(__file__).resolve().parents[3] / ".cache" / "clippia" / "submit-tray.log"


def caminho_lock() -> Path:
    """`<repo>/.clippia/submit-tray.lock` (instância única do tray)."""
    return Path(__file__).resolve().parents[3] / ".clippia" / "submit-tray.lock"


def _runner_padrao(ns):
    # Dono único da fila única é o corpo `_cmd_submit_queue_todas` de
    # submitqueue (o `cmd_submit_queue` público só despacha p/ ele com
    # --all-campaigns); usar o privado entre factories irmãs tem precedente
    # (postsend importa `submitqueue._add_args`).
    return SQ._cmd_submit_queue_todas(ns)


def _adquirir_lock_tray(lock_path):
    """Trava NÃO-bloqueante de instância única do tray (molde da fila):
    `msvcrt.locking` LK_NBLCK no Windows / `fcntl.flock` LOCK_EX|LOCK_NB
    no POSIX. Ocupado = SystemExit nomeado `submit_tray_lock` (o `main`
    loga e sai 2, sem ícone). Morte do processo libera sozinha."""
    path = Path(lock_path)
    fh = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(path, "a+b")
        fh.seek(0)
        if not fh.read(1):
            fh.write(b"\0")
            fh.flush()
        fh.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        if fh is not None:
            try:
                fh.close()
            except OSError:
                pass
        raise SystemExit(
            f"submit_tray_lock: outra instancia do tray ativa em {path}; "
            f"nada iniciado [{exc}]") from exc
    return fh


def _liberar_lock_tray(fh) -> None:
    if fh is None:
        return
    try:
        try:
            fh.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
    finally:
        try:
            fh.close()
        except OSError:
            pass


def _criar_icone(estado: EstadoTray, parar: threading.Event,
                 rodar: threading.Event, log_path):
    """Monta o `pystray.Icon` com o menu. Os callbacks só setam eventos/
    estado (o runner roda sempre na thread do loop): Rodar agora acorda o
    loop; Pausar/Retomar troca estado+imagem+tooltip; Abrir log abre o
    arquivo; Sair acorda o loop, para o ícone e fecha tudo."""
    import pystray

    def _atualizar(icon):
        icon.icon = icone_imagem(estado.pausado)
        icon.title = estado.resumo()
        try:
            icon.update_menu()
        except Exception:
            pass

    def _rodar_agora(icon, item):
        rodar.set()

    def _pausar(icon, item):
        estado.pausado = not estado.pausado
        _atualizar(icon)

    def _abrir_log(icon, item):
        try:
            os.startfile(str(Path(log_path)))
        except Exception:
            pass

    def _sair(icon, item):
        parar.set()
        rodar.set()
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem(lambda item: estado.status_texto(), None, enabled=False),
        pystray.MenuItem("Rodar agora", _rodar_agora),
        pystray.MenuItem(lambda item: "Retomar" if estado.pausado else "Pausar",
                         _pausar),
        pystray.MenuItem("Abrir log", _abrir_log),
        pystray.MenuItem("Sair", _sair),
    )
    return pystray.Icon("clippia-submit", icone_imagem(estado.pausado),
                        title=estado.resumo(), menu=menu)


def _iniciar_loop(estado: EstadoTray, runner, log_path, intervalo_s: float,
                  parar: threading.Event, rodar: threading.Event):
    """Thread daemon do loop; devolve (thread, estado) p/ o `main`."""
    th = threading.Thread(
        target=loop_tray, daemon=True,
        args=(estado, runner, Path(log_path)),
        kwargs={"intervalo_s": float(intervalo_s),
                "parar_evento": parar, "rodar_evento": rodar})
    th.start()
    return th, estado


def _montar_icone(estado: EstadoTray, runner, log_path, intervalo_s: float,
                  parar: threading.Event, rodar: threading.Event):
    """Cria o ícone (via `_criar_icone` injetável em teste) e sobe o loop."""
    icon = _criar_icone(estado, parar, rodar, log_path)
    thread, est = _iniciar_loop(estado, runner, log_path, intervalo_s,
                                parar, rodar)
    eventos = {"parar": parar, "rodar": rodar}
    return icon, thread, est, eventos


def _rodar_tray(estado: EstadoTray, runner, log_path, intervalo_s: float) -> int:
    """Ícone + loop na thread: `icon.run()` bloqueia até Sair; ao sair,
    acorda o loop e espera a thread encerrar antes de devolver."""
    parar, rodar = threading.Event(), threading.Event()
    icon, thread, _est, _eventos = _montar_icone(
        estado, runner, log_path, intervalo_s, parar, rodar)
    try:
        icon.run()
    finally:
        parar.set()
        rodar.set()
        thread.join(timeout=10)
    return 0


def main(argv=None, *, runner=None) -> int:
    """`--once`: 1 ciclo e sai (smoke, sem pystray). Sem `--once`: ícone."""
    p = argparse.ArgumentParser(prog="clippia submit-tray")
    p.add_argument("--once", action="store_true",
                   help="roda um ciclo da fila, imprime o resumo e sai (sem ícone)")
    p.add_argument("--interval-min", type=int, default=2,
                   help="minutos entre ciclos no loop do tray (default 2)")
    args = p.parse_args(argv)
    estado = EstadoTray()
    fn = runner or _runner_padrao
    if args.once:
        executar_ciclo(estado, fn, caminho_log())
        print(estado.resumo())
        return 0
    lock_path, log_path = caminho_lock(), caminho_log()
    try:
        lock_fh = _adquirir_lock_tray(lock_path)
    except SystemExit as exc:
        _gravar_bloco(log_path, SQ._agora_iso(""), f"ERRO {exc}\n")
        return 2
    try:
        return _rodar_tray(estado, fn, log_path, args.interval_min * 60)
    finally:
        _liberar_lock_tray(lock_fh)


if __name__ == "__main__":
    raise SystemExit(main())
