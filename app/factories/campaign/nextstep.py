"""Dono único do próximo comando exato da família post.

`proximo_passo(campanha, state_dir, *, clip, platform, agora_iso, perfil)`
lê os estados vivos pelos donos únicos — `postjob.coletar_posts_publicados`
+ `postjob.load_job` — e decide o relógio pelo dono único
`submitqueue.classificar_item` (due/scheduled/expired/invalido, mesma
aritmética da fila). Puro: zero escrita em `state_dir`, zero rede.

Escopo único de fila (job e índice): plataformas = fila paga resolvida
(`postflow.montar_fila` do perfil — respeita `tiktok_exists`; perfil
vazio/falha = `ORDEM_PLATAFORMAS`, nunca facebook) ∩ universo conhecido
do clipe (`job.platforms` ∪ linhas do índice). Clipe conhecido =
job.json existe ou índice tem linha do clipe. `concluido` só quando
toda plataforma do escopo está submitted.

Prioridade entre candidatos (executável antes de não-executável):
`fase_pendente` > `due` > `scheduled` > `expired` > `invalido`;
dentro do mesmo nível, primeiro da fila/clipe ordenado. Um submit
scheduled não esconde um upload executável em outra plataforma/clipe.

Estados:
- sem job e sem candidato publicado → `sem_post`:
  `clippia post-job --campaign <c> --clip <C##>` (clip dado ou literal).
- clipe conhecido mas escopo vazio (job só com plataforma fora da fila
  paga, ex.: só facebook) → `sem_fila`, sem comando (nada executável
  na fila paga; descrito honestamente no texto).
- fase pendente → `fase_pendente`:
  `clippia post-job --campaign <c> --clip <C#> --platform <p> --phase <fase>`.
- verify done + submit pendente (relógio canônico):
  `scheduled` antes do `submit_at` (texto `aguarde até <submit_at>`),
  `due` dentro da janela, `expired` fora da janela (comando termina
  `--submit --force-expired`, aceite explícito nomeado no texto);
  comando de submit sempre item-específico
  (`--clip <C#> --platform <p>` do item identificado).
  `invalido` (published_at/submit_at ilegível): texto nomeia a causa
  (`published_at_invalido`/`submit_at_invalido`) e o comando é só a
  listagem (`clippia submit-queue --campaign <c>`, nunca `--submit` que
  a fila bloquearia).
- tudo do escopo submitted → `concluido` sem comando.

Jobs legados sem `submit_at`/`tentativas`/`submit_intent` fluem via
`.get` (relógio canônico trata submit_at vazio como due imediato).

Os comandos só chamam `imprimir_proximo_passo(...)` por último — nenhum
monta string de próximo passo por conta própria.
"""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

from factories.campaign import postflow as PF
from factories.campaign import postjob as PJ
from factories.campaign import submitqueue as SQ

# Prioridade de candidatos: executável primeiro, não-executável por último.
_TIER = {"fase_pendente": 0, "due": 1, "scheduled": 2, "expired": 3, "invalido": 4}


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


def _comando_submit(nome: str, clip_item: str, plat_item: str, expired: bool) -> str:
    """Comando do item identificado (nunca o dos parâmetros do chamador)."""
    cmd = (f"clippia submit-queue --campaign {nome} --clip {clip_item} "
           f"--platform {plat_item} --submit")
    return cmd + " --force-expired" if expired else cmd


def _sem_post(nome: str, clip_f: str) -> dict:
    rotulo = clip_f or "<C##>"
    return {"texto": f"sem post/job para {rotulo}; comece pelo post-job",
            "comando": f"clippia post-job --campaign {nome} --clip {rotulo}",
            "estado": "sem_post"}


def proximo_passo(campanha, state_dir, *, clip=None, platform=None, agora_iso="",
                  perfil=None) -> dict:
    """{"texto", "comando", "estado"} do próximo passo exato. Puro.

    `perfil` opcional (molde submitqueue): dict já resolvido dispensa a
    resolução via settings; None = resolve pelo dono único ({} fail-safe
    em falha)."""
    nome = _nome_campanha(campanha)
    clip_f = _norm_clip(clip)
    plat_f = str(platform or "").strip().lower()
    agora = PF._agora(agora_iso)
    perfil_r = perfil if perfil is not None else _resolver_perfil(campanha, nome)
    if not isinstance(perfil_r, dict):
        perfil_r = {}
    fila = _fila_paga(perfil_r)

    # state_dir vazio = sem estado (sem_post direto; nunca varrer o cwd).
    base = Path(state_dir) if str(state_dir or "").strip() else None
    if base is None:
        return _sem_post(nome, clip_f)

    try:
        rows = PJ.coletar_posts_publicados(base, perfil_r)
    except (Exception, SystemExit):
        rows = []
    rows_by = {(str(r.get("clip") or "").upper(), str(r.get("platform") or "").lower()): r
               for r in rows if isinstance(r, dict)}

    if clip_f:
        clips = [clip_f]
    else:
        clips = sorted({c for (c, _p) in rows_by} | _clips_de_jobs(base))

    candidatos: list[tuple[int, int, dict]] = []
    seq = 0
    viu_submitted = False
    viu_conhecido = False
    for clip_c in clips:
        job = _job_ou_none(base, clip_c)
        rows_clip = {pl: row for (c, pl), row in rows_by.items() if c == clip_c}
        if job is None and not rows_clip:
            continue
        viu_conhecido = True
        job_plats = (job.get("platforms") or {}) if job else {}
        # Escopo único: fila paga resolvida ∩ universo conhecido do clipe.
        universo = {str(p).strip().lower() for p in job_plats} | set(rows_clip)
        escopo = [p for p in fila if p in universo]
        if plat_f:
            escopo = [p for p in escopo if p == plat_f]

        for pl in escopo:
            seq += 1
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
                cand = {"texto": f"{pl}/{clip_c}: fase {fase} pendente",
                        "comando": (f"clippia post-job --campaign {nome} --clip {clip_c} "
                                    f"--platform {pl} --phase {fase}"),
                        "estado": "fase_pendente"}
                candidatos.append((_TIER[cand["estado"]], seq, cand))
                continue
            # verify done + submit pendente: relógio canônico do submitqueue.
            published_at = str(plat.get("published_at") or plat.get("uploaded_at")
                               or row.get("published_at") or "")
            submit_at = str(plat.get("submit_at") or row.get("submit_at") or "")
            estado = SQ.classificar_item(published_at, submit_at, agora)["estado"]
            if estado == "invalido":
                if PF._dt(published_at) is None:
                    causa = (f"published_at_invalido: {published_at!r} não é ISO legível "
                             "(submit bloqueado; corrija o estado)")
                else:
                    causa = (f"submit_at_invalido: {submit_at!r} não é ISO legível "
                             "(submit bloqueado; corrija o estado)")
                cand = {"texto": f"{pl}/{clip_c}: {causa}",
                        "comando": f"clippia submit-queue --campaign {nome}",
                        "estado": estado}
            elif estado == "scheduled":
                cand = {"texto": f"{pl}/{clip_c}: submit agendado — aguarde até {submit_at}",
                        "comando": _comando_submit(nome, clip_c, pl, expired=False),
                        "estado": estado}
            elif estado == "expired":
                deadline = PF.deadline_de(published_at)
                prazo = f" (deadline {deadline})" if deadline else ""
                cand = {"texto": (f"{pl}/{clip_c}: janela do CR expirada{prazo}; submeter "
                                  "fora da janela exige aceite explícito via --force-expired "
                                  "(nunca default silencioso)"),
                        "comando": _comando_submit(nome, clip_c, pl, expired=True),
                        "estado": estado}
            else:  # due
                janela = ("dentro da janela do CR" if PF.dentro_janela(published_at, agora)
                          else "pronto para submeter")
                texto = f"{pl}/{clip_c}: submit devido ({janela}); rode o comando para submeter"
                if submit_at:
                    texto += f" (submit_at {submit_at})"
                cand = {"texto": texto,
                        "comando": _comando_submit(nome, clip_c, pl, expired=False),
                        "estado": estado}
            candidatos.append((_TIER[estado], seq, cand))

    if candidatos:
        candidatos.sort(key=lambda t: (t[0], t[1]))
        return candidatos[0][2]
    if viu_submitted:
        return {"texto": "tudo submitted; nada a postar/submeter",
                "comando": "", "estado": "concluido"}
    if viu_conhecido:
        rotulo = clip_f or "<C##>"
        return {"texto": (f"job/publicado de {rotulo} existe, mas nenhuma plataforma da "
                          "fila paga está no escopo (conhecido fora da fila paga); "
                          "nada executável na fila paga"),
                "comando": "", "estado": "sem_fila"}
    return _sem_post(nome, clip_f)


def imprimir_proximo_passo(campanha, state_dir=None, *, clip=None, platform=None,
                           agora_iso="", dados: dict | None = None,
                           resultado: dict | None = None, perfil=None) -> dict:
    """Imprime `proximo passo: ...` por último e devolve o resultado.

    Com comando executável agora: `proximo passo: <comando>`. Sem comando
    executável agora (scheduled/expired-concluido): `proximo passo:
    <texto>` — no scheduled o texto nomeia o instante e no expired o
    aceite explícito, ambos com o comando entre parênteses
    (`(rode: <comando>)`). Aceita `resultado` já calculado (dict de
    `proximo_passo`) p/ não reler o estado; `dados` (dict|None) recebe
    `dados["proximo_passo"]` com o sufixo impresso (texto+comando quando
    houver texto)."""
    r = resultado
    if not (isinstance(r, dict) and {"texto", "comando", "estado"} <= set(r)):
        if isinstance(campanha, dict) and state_dir is None \
                and {"texto", "comando", "estado"} <= set(campanha):
            r = campanha
        else:
            r = proximo_passo(campanha, state_dir, clip=clip, platform=platform,
                              agora_iso=agora_iso, perfil=perfil)
    texto = str(r.get("texto") or "")
    comando = str(r.get("comando") or "")
    estado = str(r.get("estado") or "")
    if estado in ("scheduled", "expired") and comando:
        sufixo = f"{texto} (rode: {comando})"
    elif comando:
        sufixo = comando
    else:
        sufixo = texto
    print(f"proximo passo: {sufixo}")
    if dados is not None:
        dados["proximo_passo"] = sufixo
    return r
