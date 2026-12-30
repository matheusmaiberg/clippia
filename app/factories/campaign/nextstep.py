"""Dono único do próximo comando exato da família post.

`proximo_passo(campanha, state_dir, *, clip, platform, agora_iso)` lê os
estados vivos pelos donos únicos — `postjob.coletar_posts_publicados` +
`postjob.load_job` — e o relógio do `postflow`
(`restantes_s`/`faltam_s`/`dentro_janela`/`deadline_de`), e devolve
`{"texto", "comando", "estado"}`: o comando exato que a IA roda em
seguida, nunca um palpite entre comandos. Puro: zero escrita em
`state_dir`, zero rede.

Decisão (nesta ordem, por clipe/plataforma): sem candidato publicado e
sem job -> `sem_post` (começa pelo `post-job`); job com fase pendente ->
`fase_pendente` (primeira plataforma da fila paga, `ORDEM_PLATAFORMAS`
respeitando `tiktok_exists` via `montar_fila`, com fase não-done);
verify done + submit pendente -> `scheduled` (antes do `submit_at`,
texto nomeia o instante), `due` (dentro da janela) ou `expired`
(comando com `--force-expired`, aceite explícito nomeado — nunca
default silencioso); tudo submitted -> `concluido` sem comando.
Facebook nunca é sugerido como etapa de postagem, mesmo aceito nos
comandos de submit. Jobs legados sem `submit_at`/`tentativas`/
`submit_intent` fluem via `.get` (due imediato, sem KeyError).

Os comandos só chamam `imprimir_proximo_passo(...)` por último — nenhum
monta string de próximo passo por conta própria.
"""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

from factories.campaign import postflow as PF
from factories.campaign import postjob as PJ


def _nome_campanha(campanha) -> str:
    """Apelido p/ o comando: string direta, `.campaign` de namespace, ou
    `.name`/`.root` do objeto Campaign."""
    if isinstance(campanha, str):
        return campanha.strip()
    v = getattr(campanha, "campaign", None)
    if isinstance(v, str) and v.strip():
        return v.strip()
    try:
        v = getattr(campanha, "name", None)
    except Exception:
        v = None
    if isinstance(v, str) and v.strip():
        return v.strip()
    root = getattr(campanha, "root", None)
    if root:
        return Path(root).name
    return str(campanha or "")


def _resolver_perfil(campanha, nome: str) -> dict:
    """Perfil via dono único `postflow.resolver_perfil` (molde do
    submitqueue); qualquer falha de resolução = {} fail-safe."""
    try:
        a = SimpleNamespace(campaign=nome)
        alvo = campanha if not isinstance(campanha, str) else SimpleNamespace(root=None)
        return PF.resolver_perfil(a, alvo) or {}
    except (Exception, SystemExit):
        return {}


def _norm_clip(raw) -> str:
    txt = str(raw or "").strip().upper()
    if not txt:
        return ""
    m = re.fullmatch(r"C?(\d+)", txt)
    return f"C{int(m.group(1)):03d}" if m else txt


def _fila_paga(perfil: dict) -> list[str]:
    """Fila paga do perfil via `montar_fila` (respeita `tiktok_exists`);
    perfil vazio/falha = `ORDEM_PLATAFORMAS` inteira (nunca facebook)."""
    try:
        fila = [s["plataforma"] for s in PF.montar_fila(perfil or {}, None)]
    except (Exception, SystemExit):
        fila = []
    return fila or list(PF.ORDEM_PLATAFORMAS)


def _fase_done(plat: dict, phase: str) -> bool:
    estado = ((plat.get("phases") or {}).get(phase) or {}).get("state")
    return estado in PJ.VERIFY_STATES


def _primeira_fase_pendente(plat: dict) -> str | None:
    for ph in PJ.PHASES:
        if not _fase_done(plat, ph):
            return ph
    return None


def _job_ou_none(state_dir: Path, clip: str) -> dict | None:
    """`load_job` só quando o arquivo existe (load_job devolveria um job
    novo vazio p/ clipe inexistente — isso apagaria a distinção sem_job)."""
    if not PJ.job_path(state_dir, clip).is_file():
        return None
    try:
        return PJ.load_job(state_dir, clip)
    except (Exception, SystemExit):
        return None


def _submitted(plat: dict, row: dict) -> bool:
    if _fase_done(plat, "submit"):
        return True
    if str(plat.get("status") or "").strip().lower() == "submitted":
        return True
    return str((row or {}).get("fase_submit") or "") == "done"


def _clips_de_jobs(state_dir: Path) -> set[str]:
    try:
        if not state_dir.is_dir():
            return set()
        return {p.parent.name.upper() for p in state_dir.rglob("job.json")}
    except OSError:
        return set()


def _comando_submit(nome: str, clip_f: str, plat_f: str, expired: bool) -> str:
    cmd = f"clippia submit-queue --campaign {nome}"
    if clip_f:
        cmd += f" --clip {clip_f}"
    if plat_f:
        cmd += f" --platform {plat_f}"
    cmd += " --submit"
    if expired:
        cmd += " --force-expired"
    return cmd


def proximo_passo(campanha, state_dir, *, clip=None, platform=None, agora_iso="") -> dict:
    """{"texto", "comando", "estado"} do próximo passo exato. Puro."""
    nome = _nome_campanha(campanha)
    clip_f = _norm_clip(clip)
    plat_f = str(platform or "").strip().lower()
    agora = PF._agora(agora_iso)
    perfil = _resolver_perfil(campanha, nome)
    fila = _fila_paga(perfil)
    base = Path(state_dir) if state_dir else Path(".")

    try:
        rows = PJ.coletar_posts_publicados(base, perfil)
    except (Exception, SystemExit):
        rows = []
    rows_by = {(str(r.get("clip") or "").upper(), str(r.get("platform") or "").lower()): r
               for r in rows if isinstance(r, dict)}

    if clip_f:
        clips = [clip_f]
    else:
        clips = sorted({c for (c, _p) in rows_by} | _clips_de_jobs(base))

    viu_submitted = False
    for clip_c in clips:
        job = _job_ou_none(base, clip_c)
        rows_clip = {pl: row for (c, pl), row in rows_by.items() if c == clip_c}
        if job is None and not rows_clip:
            continue

        if job is None:
            # só índice/post-state: sem job não há fases provadas — o
            # próximo passo é o post-job redescobrir/resumir.
            for pl in [p for p in PF.ORDEM_PLATAFORMAS if p in rows_clip]:
                if plat_f and pl != plat_f:
                    continue
                if _submitted({}, rows_clip[pl]):
                    viu_submitted = True
                    continue
                return {"texto": f"{pl}/{clip_c}: fase discover pendente",
                        "comando": (f"clippia post-job --campaign {nome} --clip {clip_c} "
                                    f"--platform {pl} --phase discover"),
                        "estado": "fase_pendente"}
            continue

        job_plats = job.get("platforms") or {}
        if plat_f:
            # filtro de plataforma só casa job que tem a plataforma (job
            # vazio = ainda sem plataformas: a fase inicial dela é o passo)
            if plat_f in fila and (plat_f in job_plats or not job_plats):
                relevantes = [plat_f]
            else:
                relevantes = []
        else:
            presentes = [p for p in PF.ORDEM_PLATAFORMAS if p in job_plats and p in fila]
            if presentes:
                relevantes = presentes
            elif job_plats:
                relevantes = []  # só plataformas fora da fila paga (ex.: facebook)
            else:
                relevantes = list(fila)

        for pl in relevantes:
            plat = job_plats.get(pl) or {}
            row = rows_clip.get(pl) or {}
            if _submitted(plat, row):
                viu_submitted = True
                continue
            fase = _primeira_fase_pendente(plat)
            if fase is None:
                viu_submitted = True
                continue
            if fase != "submit":
                return {"texto": f"{pl}/{clip_c}: fase {fase} pendente",
                        "comando": (f"clippia post-job --campaign {nome} --clip {clip_c} "
                                    f"--platform {pl} --phase {fase}"),
                        "estado": "fase_pendente"}
            # verify done + submit pendente: relógio do postflow.
            published_at = str(plat.get("published_at") or plat.get("uploaded_at")
                               or row.get("published_at") or "")
            submit_at = str(plat.get("submit_at") or row.get("submit_at") or "")
            faltam = PF.faltam_s(submit_at, agora) if submit_at else None
            restantes = PF.restantes_s(published_at, agora) if published_at else None
            if faltam is not None and faltam > 0:
                estado = "scheduled"
                texto = f"{pl}/{clip_c}: submit agendado — aguarde até {submit_at}"
                expired = False
            elif restantes is not None and restantes < 0:
                estado = "expired"
                deadline = PF.deadline_de(published_at)
                prazo = f" (deadline {deadline})" if deadline else ""
                texto = (f"{pl}/{clip_c}: janela do CR expirada{prazo}; submeter fora da "
                         "janela exige aceite explícito via --force-expired "
                         "(nunca default silencioso)")
                expired = True
            else:
                estado = "due"
                janela = ("dentro da janela do CR" if PF.dentro_janela(published_at, agora)
                          else "pronto para submeter")
                texto = f"{pl}/{clip_c}: submit devido ({janela}); rode o comando para submeter"
                if submit_at:
                    texto += f" (submit_at {submit_at})"
                expired = False
            return {"texto": texto,
                    "comando": _comando_submit(nome, clip_f, plat_f, expired),
                    "estado": estado}

    if viu_submitted:
        return {"texto": "tudo submitted; nada a postar/submeter",
                "comando": "", "estado": "concluido"}

    rotulo = clip_f or "<C##>"
    return {"texto": f"sem post/job para {rotulo}; comece pelo post-job",
            "comando": f"clippia post-job --campaign {nome} --clip {rotulo}",
            "estado": "sem_post"}


def imprimir_proximo_passo(campanha, state_dir=None, *, clip=None, platform=None,
                           agora_iso="", dados: dict | None = None,
                           resultado: dict | None = None) -> dict:
    """Imprime `proximo passo: ...` por último e devolve o resultado.

    Com comando executável agora: `proximo passo: <comando>`. Sem comando
    executável agora (scheduled/concluido): `proximo passo: <texto>` —
    no scheduled o texto nomeia o instante e o comando vai entre
    parênteses (`(rode: <comando>)`). Aceita `resultado` já calculado
    (dict de `proximo_passo`) p/ não reler o estado; `dados` (dict|None)
    recebe `dados["proximo_passo"]` com o sufixo impresso."""
    r = resultado
    if not (isinstance(r, dict) and {"texto", "comando", "estado"} <= set(r)):
        if isinstance(campanha, dict) and state_dir is None \
                and {"texto", "comando", "estado"} <= set(campanha):
            r = campanha
        else:
            r = proximo_passo(campanha, state_dir, clip=clip, platform=platform,
                              agora_iso=agora_iso)
    texto = str(r.get("texto") or "")
    comando = str(r.get("comando") or "")
    estado = str(r.get("estado") or "")
    if estado == "scheduled" and comando:
        sufixo = f"{texto} (rode: {comando})"
    elif comando:
        sufixo = comando
    else:
        sufixo = texto
    print(f"proximo passo: {sufixo}")
    if dados is not None:
        dados["proximo_passo"] = sufixo
    return r
