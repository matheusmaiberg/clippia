"""Paralelismo do `workflow run`: highlights (ffmpeg local) ∥ bloco swarm (rede).

Módulo irmão do cli (que tem teto de linhas na guarda G97): só o par
thread+coleta de resultados. Falha de um lado NUNCA cancela o outro — o cmd_run
decide o exit code depois de juntar os dois resultados, e o erro de cada lado
fica nomeado na saída. Opt-in via flag `--parallel-highlights` (default off =
sequencial, comportamento histórico).
"""
from __future__ import annotations

import concurrent.futures


def par_ou_wrap(fn_highlights, fn_swarm) -> dict[str, int]:
    """Roda os dois em paralelo e devolve {nome: exit_code}; exceção vira exit 1 nomeado."""
    out: dict[str, int] = {}

    def _wrap(nome, fn):
        try:
            return nome, int(fn() or 0)
        except SystemExit as e:
            return nome, int(e.code) if isinstance(e.code, int) else 1
        except Exception as e:  # noqa: BLE001 - o par não pode morrer por um lado
            print(f"[paralelo] {nome} falhou: {type(e).__name__}: {e}")
            return nome, 1

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        futs = [ex.submit(_wrap, "highlights", fn_highlights), ex.submit(_wrap, "swarm", fn_swarm)]
        for fut in concurrent.futures.as_completed(futs):
            nome, rc = fut.result()
            out[nome] = rc
    return out


def rodar_par(a, c, ep: str, feitas: list, *, fases, pronta, argv, roda, mostra, fecha) -> bool:
    """Caminho paralelo do cmd_run, com tudo injetado (o cli não importa daqui além disto).

    True = tratou (highlights + bloco swarm rodaram juntos). False = não era o
    caso (flag off, highlights já pronta, nada do swarm pendente, ou --until
    antes de highlights) e o cmd_run segue o caminho sequencial histórico.
    Falha da highlights: fecha best-effort e SystemExit(rc) — paridade com o
    sequencial. Falha do swarm: SystemExit(rc) sem fecha — idem.
    """
    if not getattr(a, "parallel_highlights", False):
        return False
    hl = next((f for f in fases if f["nome"] == "highlights"), None)
    sw = [f for f in fases if f["nome"] in ("episode_map", "pool", "nota", "moments")]
    if hl is None or not sw:
        return False
    if any(not pronta(c, ep, f)[0] for f in fases[:fases.index(sw[0])]):
        return False  # upstream (download/captions/transcribe/units) primeiro: paralelo só com a transcrição pronta
    if pronta(c, ep, hl)[0] or not any(not pronta(c, ep, f)[0] for f in sw):
        return False
    ate = getattr(a, "until", "") or ""
    if ate and [f["nome"] for f in fases].index(ate) < [f["nome"] for f in fases].index("highlights"):
        return False

    def fn_swarm():
        for f in sw:
            if pronta(c, ep, f)[0]:
                continue
            rc = roda(argv(f, a, ep))
            if rc:
                return rc
            feitas.append(f["nome"])
        return 0

    res = par_ou_wrap(lambda: roda(argv(hl, a, ep)), fn_swarm)
    if res.get("highlights"):
        print(f"FALHOU em 'highlights' (exit {res['highlights']}); comando: {mostra(hl, a, ep)}")
        fecha(c, a, ep, feitas, "highlights")
        raise SystemExit(res["highlights"])
    if res.get("swarm"):
        print(f"FALHOU no bloco swarm em paralelo (exit {res['swarm']})")
        raise SystemExit(res["swarm"])
    feitas.append("highlights")
    return True
