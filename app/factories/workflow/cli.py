"""`workflow`: status/run/phase/make sobre `fases.json`. Chama cada fase como subprocesso do MESMO checkout (sys.executable + app/run.py); fase manual só imprime o comando."""
from __future__ import annotations
import json, subprocess, sys
from pathlib import Path
_RUNPY = Path(__file__).resolve().parents[2] / "run.py"
BLOQUEADOS = {"clip-review", "gatilhos-approve", "render"}      # nunca executados
PLACEHOLDERS = {"{campaign}", "{episode}", "{ids}"}
def _fases() -> list[dict]:
    return json.loads(Path(__file__).with_name("fases.json").read_text(encoding="utf-8"))["fases"]
def _campanha(a):
    """(Campaign, episódio efetivo); 2+ lives sem --episode: Campaign.episode_id para (regra existente)."""
    from core.paths import Campaign
    c = Campaign.find(a.campaign)
    return c, c.episode_id(a.episode)
def _ep_do_run(run: Path) -> str:
    try:
        return str(json.loads((run / "run.json").read_text(encoding="utf-8")).get("episode") or "")
    except (OSError, ValueError, AttributeError):
        return ""
def _achados(c, ep: str, padrao: str) -> list[Path]:
    pasta, _, resto = padrao.replace("{ep}", ep).partition("/")
    achados = list(getattr(c, pasta).glob(resto))
    swarm = pasta == "runs" and resto.startswith("*_swarm/")            # run de outro episódio (ou sem episódio gravado) não conta
    return [p for p in achados if _ep_do_run(p.parent) == ep] if swarm else achados
def _pronta(c, ep: str, f: dict) -> tuple[bool, str]:
    """Pronta = todos os `gera` existem e não são mais velhos que os `precisa`; `gera` vazio = não detectável = não pronta.
    `gera`/`precisa` como lista de listas = QUALQUER grupo serve (ex.: transcrição de plataforma OU Whisper)."""
    if not f["gera"]:
        return False, "pronta não detectável (tratada como não pronta)"
    def _grupos(padroes):
        return [any(_achados(c, ep, g) for g in grupo) if isinstance(grupo, list) else bool(_achados(c, ep, grupo))
                for grupo in padroes]
    if not all(_grupos(f["gera"])):
        return False, "artefato ausente"
    entradas = [] if f.get("sem_frescor") else [p for grupo in f["precisa"] for g in (grupo if isinstance(grupo, list) else [grupo])
                for p in _achados(c, ep, g)]
    saidas = [p for grupo in f["gera"] for g in (grupo if isinstance(grupo, list) else [grupo]) for p in _achados(c, ep, g)]
    freshness = [max(p.stat().st_mtime for p in _achados(c, ep, g)) for grupo in f["gera"]  # grupo QUALQUER: só a 1ª alternativa existente
                 for g in (grupo if isinstance(grupo, list) else [grupo]) if _achados(c, ep, g)][:1]
    ent_relevantes = [p for p in entradas if p not in saidas]
    if entradas and freshness and min(freshness) < max((p.stat().st_mtime for p in (ent_relevantes or entradas)), default=0):
        return False, "desatualizada (entrada mais nova que a saída)"
    return True, "artefato existe"
def _argv(f: dict, a, ep: str, ids: str = "", render: bool = False) -> list[str]:
    valores = {"{campaign}": a.campaign, "{episode}": ep, "{ids}": ids}
    out: list[str] = []
    for t in f["comando"]:
        if t not in PLACEHOLDERS:
            out.append(t)
        elif valores[t]:
            out.append(valores[t])
        elif out and out[-1].startswith("--"):
            out.pop()                                                    # valor vazio: some junto com a flag
    return [t for t in out if t != "--render" or render]
def _seguro(argv: list[str], render: bool) -> None:
    if argv[0] in BLOQUEADOS or ("--render" in argv and not render):
        raise SystemExit(f"workflow: recusado `{argv[0]}` (passo humano ou render sem --render)")
def _exec(argv: list[str]) -> int:
    """Subprocesso real (injetável via `EXEC`) do checkout em execução — nunca o binário `clippia` do PATH, que pode apontar para outro checkout (quebra E2E de branch pré-merge)."""
    p = subprocess.Popen([sys.executable, str(_RUNPY), *argv], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    for linha in p.stdout:
        print("  | " + linha.rstrip())
    return p.wait()
EXEC = _exec
def _roda(argv: list[str], render: bool = False) -> int:
    _seguro(argv, render); print("$ clippia " + " ".join(argv)); rc = EXEC(argv); print(f"-> exit {rc}"); return rc
def _mostra(f: dict, a, ep: str) -> str:
    return "clippia " + " ".join(_argv(f, a, ep, getattr(a, "ids", "") or "<ids>", True))
def _linhas(a) -> tuple[list[dict], str]:
    c, ep = _campanha(a)
    out = []
    for f in _fases():
        ok, porque = _pronta(c, ep, f)
        out.append({"fase": f["nome"], "estado": "pronta" if ok else ("manual" if f["manual"] else "falta"), "porque": porque,
                    "manual": f["manual"], "motivo": f["motivo"], "comando": _mostra(f, a, ep)})
    return out, ep
def _para_manual(f: dict, cmd: str) -> None:
    print(f"PARA em '{f['nome']}' (manual): {f['motivo']}\n  comando que falta: {cmd}")
def cmd_status(a) -> dict:
    from . import doctor, pendencias_status
    linhas, ep = _linhas(a)
    c = _campanha(a)[0]; achados = doctor.verificar(c, ep); pends = pendencias_status.gate(c)
    print(f"=== workflow status (episódio {ep}) ===\n  Caminho principal: {json.loads(Path(__file__).with_name('fases.json').read_text(encoding='utf-8')).get('nota', '')}")  # declaracao do ramo principal (Concat, aceite (c))
    for l in linhas:
        print(f"  [{l['estado']:<6}] {l['fase']:<12}" + ("" if l["estado"] == "pronta" else f" — {l['motivo'] if l['manual'] else l['porque']}"))
    for d in achados: print(f"  [doctor] {d['codigo']}: {d.get('arquivos') or ''} — {d.get('acao', '')}")
    for p in pends: print(f"  [pendencias] {p['clip']}: pronto pra revisão humana: {p['veredito']} — {p['motivo']} (ver {p['arquivo']})")
    prox = next((l for l in linhas if l["estado"] != "pronta"), None)
    print("próximo: " + (prox["comando"] + (" (manual)" if prox["manual"] else "") if prox else "nada falta")); return {"episodio": ep, "fases": linhas, "proximo": prox and prox["fase"], "doctor": achados, "pendencias": pends}
def _fecha_run(c, a, ep: str, feitas: list, parou_em: str) -> dict:
    """Saídas do cmd_run (manual/until/fim): handoff best-effort SEMPRE, depois o retorno."""
    from . import handoff as _H; _H.hook_best_effort(c, ep, _linhas(a)[0]); return {"executadas": feitas, "parou_em": parou_em}
def cmd_run(a) -> dict:
    c, ep = _campanha(a)
    a.until and _fase(a.until); feitas = []
    from . import runpar as _RP
    _RP.rodar_par(a, c, ep, feitas, fases=_fases(), pronta=_pronta, argv=_argv, roda=_roda, mostra=_mostra, fecha=_fecha_run)  # pré-roda highlights∥swarm; o laço abaixo confere as prontas e para na manual
    for f in _fases():
        if _pronta(c, ep, f)[0]:
            print(f"[pronta] {f['nome']}")
        elif f["manual"]:
            _para_manual(f, _mostra(f, a, ep)); return _fecha_run(c, a, ep, feitas, f["nome"])
        else:
            f["gera"] or print(f"AVISO {f['nome']}: pronta não detectável; roda de novo (cacheada)")
            rc = _roda(_argv(f, a, ep))
            if rc and f["nome"] == "captions": print("AVISO captions falhou (plataforma não entregou); Whisper (transcribe) é a reserva e roda a seguir")
            elif rc: print(f"FALHOU em '{f['nome']}' (exit {rc}); comando: {_mostra(f, a, ep)}"); raise SystemExit(rc)
            else: feitas.append(f["nome"])
        if f["nome"] == a.until:
            break
    return _fecha_run(c, a, ep, feitas, "")
def _fase(nome: str) -> dict:
    f = next((x for x in _fases() if x["nome"] == nome), None)
    if f is None: raise SystemExit(f"fase {nome!r} desconhecida. Fases: {', '.join(x['nome'] for x in _fases())}")
    return f
def _unica(f: dict, a, ep: str, ids: str = "", render: bool = False, extra: tuple = ()) -> dict:
    rc = _roda(_argv(f, a, ep, ids, render) + list(extra), render)
    if rc: raise SystemExit(rc)
    return {"executadas": [f["nome"]], "parou_em": ""}
def cmd_phase(a) -> dict:
    _, ep = _campanha(a); f = _fase(a.nome)
    if f["manual"]: _para_manual(f, _mostra(f, a, ep)); return {"executadas": [], "parou_em": f["nome"]}
    return _unica(f, a, ep)
def cmd_make(a) -> dict:
    _, ep = _campanha(a); return _unica(_fase("render" if a.render else "clip_json"), a, ep, a.ids, a.render, ("--no-camera",) if getattr(a, "no_camera", False) else ())
def cmd_upload(a) -> dict:
    from .upload import argv_upload; rc = _roda(argv_upload(a))
    if rc: raise SystemExit(rc)
    return {"executadas": ["post-upload"], "parou_em": ""}
def cmd_handoff_ep(a) -> dict:
    """`clippia handoff-ep`: gera documentos/handoff-<ep>.md (inglês) e devolve dados estruturados."""
    from . import handoff as H
    c, ep = _campanha(a); linhas, _ = _linhas(a); dados = H.coletar(c, ep, linhas); out = H.gerar(c, ep, linhas)
    print(f"handoff ({ep}): {out}")
    return {"handoff": str(out), "episodio": ep, "fases": dados["fases"], "config": dados["engines"], "artefatos": dados["artefatos"]}
def register(sub) -> None:
    from core.cliargs import DEFAULT_EPISODE
    from .upload import register_args as _upload_args; ws = sub.add_parser("workflow", help="orquestrador: status | run [--until FASE] | phase <nome> | make --ids ...").add_subparsers(dest="wcmd", required=True)
    cmds = {"status": (cmd_status, "pronto/falta/manual por fase e o próximo comando"),
            "run": (cmd_run, "executa as fases não prontas e não manuais; para na manual ou falha"),
            "phase": (cmd_phase, "roda uma fase (manual: só imprime o comando)"),
            "make": (cmd_make, "LEGADO (recipes/swarm make, sob demanda explícita): swarm make --ids; render só com --render. Caminho principal de clipe novo = Concat."),
            "upload": (cmd_upload, "cola de postagem: post-check + dry-run; sem --confirm para; com --confirm envia e coleta releaseURL"),
            "handoff-ep": (cmd_handoff_ep, "gera documentos/handoff-<ep>.md (inglês)")}
    sps = {}
    for nome, (fn, ajuda) in cmds.items():
        sp = sps[nome] = ws.add_parser(nome, help=ajuda)
        sp.add_argument("--campaign", default=""); sp.add_argument("--episode", default=DEFAULT_EPISODE, help="obrigatório se a campanha tem 2+ lives (repassado)"); sp.set_defaults(fn=fn)
    sps["run"].add_argument("--until", default="", help="para depois desta fase"); sps["run"].add_argument("--parallel-highlights", action="store_true", help="highlights (ffmpeg) em paralelo com o bloco swarm (rede); falha de um não cancela o outro"); sps["phase"].add_argument("nome"); sps["make"].add_argument("--ids", required=True, help="ids de documentos/moments.md (m101,m203)")
    sps["make"].add_argument("--render", action="store_true", help="renderiza se o pré-voo não tiver ERRO"); sps["make"].add_argument("--no-camera", action="store_true", help="repassa --no-camera ao swarm make"); _upload_args(sps)
