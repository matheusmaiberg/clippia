"""PENDENCIAS.md por versão (`_fontes/<v>/PENDENCIAS.md`): o que falta após o make para revisão humana.

Determinístico, derivado (re-gerável) de: spec efetivo (clip.yaml + broll efetivo, mesma noção de
broll_plan/spec_efetivo) + broll.md + achados do preflight.md + receita/campanha + post.yaml.
Sem LLM. Não altera spec/segments/parts/receita/paths.
"""
from __future__ import annotations

import re
from pathlib import Path

from core.atomicio import write_text
from core.cliplayout import read_spec, spec_path, version_dir
from core.paths import Campaign
from core.policy import FilePolicy

from . import broll_diag, broll_plan, camera, recipe as recipe_mod
from . import post as post_contract, post_io
from .preflight import categoria as _categoria_preflight


NOME = "pendencias.md"  # nome canônico em disco (minúsculo, como broll.md/preflight.md)


def caminho(clip_folder: Path, version: str, *, spec_path_in: Path | None = None) -> Path:
    """`_fontes/<v>/pendencias.md` ao lado do spec da versão (ou layout resolvido por version_dir)."""
    if spec_path_in is not None:
        return Path(spec_path_in).parent / NOME
    return version_dir(clip_folder, version) / NOME


def parse_preflight_md(text: str) -> list[dict]:
    """Extrai achados da seção 'Achados determinísticos' do preflight.md (formato de preflight.to_markdown).
    Tolera ausência de categoria e formato legado; ignora 'nenhum achado determinístico'."""
    achados: list[dict] = []
    in_section = False
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw.startswith("## "):
            in_section = raw.strip() == "## Achados determinísticos"
            continue
        if not in_section:
            continue
        m = re.match(
            r"^- \*\*(?P<nivel>ERRO|AVISO|INFO)\*\* `(?P<codigo>[^`]+)`(?: \[(?P<categoria>[^\]]+)\])?"
            r" \((?P<t>[-0-9.]+)s\): (?P<msg>.*)$",
            raw.strip(),
        )
        if m:
            a = {
                "nivel": m.group("nivel"),
                "codigo": m.group("codigo"),
                "categoria": m.group("categoria") or _categoria_preflight(m.group("codigo")),
                "t": float(m.group("t")),
                "msg": m.group("msg"),
            }
            achados.append(a)
    return achados


def _ler_preflight(p: Path | None) -> tuple[list[dict], str | None]:
    if p is None or not Path(p).is_file():
        return [], None
    txt = Path(p).read_text(encoding="utf-8", errors="replace")
    return parse_preflight_md(txt), str(p)


def _existe_broll(nome: str, c: Campaign, clip_dir: Path, episodio: str) -> bool:
    try:
        from .render import resolve_broll_file
        return resolve_broll_file(nome, c, clip_dir, episodio).exists()
    except (Exception, SystemExit):
        return False


def _camera_estado(spec: dict, recipe: dict, c: Campaign | None) -> dict:
    precisa_refs = not (recipe.get("framing") or {}).get("webcam_roi") and not (recipe.get("tracking") or {}).get("enabled")
    falt_cam = list(spec.get("camera_refs_faltantes") or [])
    if not falt_cam and precisa_refs and c is not None and not spec.get("cameras"):
        # mesmo sinal barato do preflight (exists(), sem ffmpeg)
        falt_cam = camera.refs_faltantes(c.cameras)
    sem_janelas = not spec.get("cameras")
    decisoes_no_camera = bool(spec.get("no_camera")) or spec.get("camera_decision") == "no_camera"
    bloqueada = bool(falt_cam) and precisa_refs and sem_janelas and not decisoes_no_camera
    if not precisa_refs:
        decisao_explicita, aplicavel, motivo = True, False, "nao_aplicavel_receita"
    elif decisoes_no_camera:
        decisao_explicita, aplicavel, motivo = True, True, "no_camera_explicito"
    elif spec.get("cameras") and not falt_cam:
        decisao_explicita, aplicavel, motivo = True, True, "janelas_presentes"
    elif spec.get("cameras"):
        # janelas presentes = plano/decisão de câmera existe; refs faltantes (se houver) é AVISO, não bloqueia render
        decisao_explicita, aplicavel, motivo = True, True, ("janelas_presentes_mas_refs_faltantes" if falt_cam else "janelas_presentes")
    elif falt_cam:
        decisao_explicita, aplicavel, motivo = False, True, "refs_faltantes_sem_decisao"
    else:
        # sem janelas, sem refs faltantes declaradas: ambíguo sem evidência positiva
        decisao_explicita, aplicavel, motivo = False, True, "sem_janelas_sem_decisao"
    return {
        "aplicavel": aplicavel,
        "precisa_refs": precisa_refs,
        "decisao_explicita": decisao_explicita,
        "camera_decision": spec.get("camera_decision"),
        "no_camera": bool(spec.get("no_camera")),
        "refs_faltantes": falt_cam,
        "tem_janelas": bool(spec.get("cameras")),
        "bloqueada": bloqueada,
        "motivo": motivo,
    }


def _broll_estado(spec: dict, recipe: dict, clip_folder: Path, broll_md: Path | None, c: Campaign | None,
                  preflight_achados: list[dict] | None = None) -> dict:
    enabled = bool((recipe.get("broll") or {}).get("enabled"))
    episodio = str(spec.get("episode") or "")
    out = {
        "enabled": enabled,
        "fonte": str(broll_md) if broll_md and Path(broll_md).is_file() else None,
        "existe_plano": False,
        "rows": [],
        "contagem": {"ok": 0, "pendente": 0, "sem_material": 0},
        "achados_plano": [],
        "arquivos_esperados_pendentes": [],
        "spec_tem_broll": bool(spec.get("broll")),
        "diagnostico": None,
    }
    if not enabled:
        return out
    if broll_md is None or not Path(broll_md).is_file():
        return out
    existe = (lambda nome: _existe_broll(nome, c, clip_folder, episodio)) if c is not None else None
    plano = broll_plan.carregar(Path(broll_md), existe)
    out["existe_plano"] = bool(plano.get("existe"))
    rows = list(plano.get("rows") or [])
    out["achados_plano"] = list(plano.get("achados") or [])

    # Diagnostico por slot (PRD broll-integracao-fluxo Fase 1): cruza broll.md x manifesto/arquivo x preflight.
    try:
        diag = broll_diag.diagnosticar_slots(
            c=c, clip_folder=clip_folder, spec=spec, rows=rows, preflight_achados=preflight_achados)
        out["diagnostico"] = {
            "schema": diag.get("schema"),
            "resumo": diag.get("resumo"),
            "slots": diag.get("slots"),
        }
    except Exception:
        # diagnostico nao pode quebrar geracao de PENDENCIAS
        out["diagnostico"] = None

    diag_por_n = {s.get("n"): s for s in ((out.get("diagnostico") or {}).get("slots") or [])}
    resumo = []
    for r in rows:
        st = r.get("status")
        if st in out["contagem"]:
            out["contagem"][st] += 1
        slot_diag = diag_por_n.get(r.get("n")) or {}
        item = {
            "n": r.get("n"),
            "status": st,
            "inicio": r.get("inicio"),
            "fim": r.get("fim"),
            "arquivo": r.get("arquivo"),
            "palavra": r.get("palavra"),
            "busca": r.get("busca"),
            "linha": r.get("linha"),
            "classificacao": slot_diag.get("classificacao"),
            "motivo": slot_diag.get("motivo"),
            "evidencia": slot_diag.get("evidencia"),
            "confirmado": slot_diag.get("confirmado"),
            "candidatos": slot_diag.get("candidatos") or [],
            "proxima_acao": slot_diag.get("proxima_acao"),
        }
        resumo.append(item)
        # "arquivo esperado": para pendente, o arquivo que falta/preencher (o declarado, ou -)
        if st == "pendente":
            out["arquivos_esperados_pendentes"].append(item)
        elif st == "ok" and r.get("arquivo") and existe is not None and not existe(str(r.get("arquivo"))):
            # ok mas arquivo ausente: carregar() ja acusa broll_pendente; refletir aqui tambem
            out["arquivos_esperados_pendentes"].append({**item, "motivo": "ok_sem_arquivo"})
    out["rows"] = resumo
    return out

def _post_estado(spec: dict, clip_folder: Path) -> dict:
    post = None
    erro = None
    existe_arquivo = post_io.post_path(clip_folder).is_file()
    try:
        post = post_io.load_post(clip_folder)
    except SystemExit as e:
        erro = str(e)
    existe = post is not None or existe_arquivo
    stale = []
    if post is not None:
        try:
            stale = list(post_contract.stale(post, spec))
        except Exception as e:
            # post existente mas inválido para comparação: tratar como pendência (não marcar ok)
            erro = f"post_invalido_ao_comparar: {type(e).__name__}: {e}"
            stale = [{"nivel": "ERRO", "codigo": "post_stale", "caminho": "$.base",
                      "msg": f"post.yaml existe mas não pôde ser comparado ao spec vigente: {e}"}]
    elif existe_arquivo and erro:
        stale = [{"nivel": "ERRO", "codigo": "post_stale", "caminho": "$",
                  "msg": f"post.yaml existe mas está inválido/ilegível: {erro}"}]
    stale_codes = [f.get("codigo") for f in stale if isinstance(f, dict)]
    base = (post or {}).get("base") or {}
    return {
        "existe": existe,
        "stale": bool(stale),
        "stale_achados": stale,
        "stale_codigos": stale_codes,
        "versao_base": base.get("versao"),
        "clip_json_base": base.get("clip_json"),
        "origem": ((post or {}).get("origem") or {}).get("gerado_por"),
        "erro": erro,
        "fonte": str(post_io.post_path(clip_folder)),
    }


def _hook_payoff_estado(achados_preflight: list[dict]) -> dict:
    hits = [a for a in achados_preflight if a.get("codigo") == "hook_sem_payoff"]
    return {"aviso_presente": bool(hits), "achados": hits}


def _proxima_acao(gate: dict, estado: dict) -> str:
    """Ação determinística única (primeiro bloqueio relevante)."""
    if not estado["preflight"]["existe"]:
        return "rodar_preflight"  # sem preflight não dá para afirmar gate
    # Prioridade: mecânico bloqueante (broll/câmera) > demais erros de preflight > post stale > revisão.
    checks = {ch["id"]: ch for ch in gate.get("checks", [])}
    broll = estado["broll"]
    if not checks.get("broll_sem_pendencia_bloqueante", {}).get("ok", True):
        return "resolver_broll"
    cam = estado["camera"]
    if not checks.get("camera_decisao_explicita", {}).get("ok", True):
        return "definir_camera"
    if not checks.get("preflight_sem_erro", {}).get("ok", True):
        return "corrigir_preflight"
    if not checks.get("post_nao_stale", {}).get("ok", True):
        return "atualizar_post"
    if estado["preflight"].get("avisos"):
        return "revisao_humana"  # sem ERRO, mas há avisos (inclui hook_sem_payoff etc.)
    return "revisao_humana"


def gerar(*, c: Campaign, clip_folder: Path, version: str = "", spec_path_in: Path | None = None,
          broll_md: Path | None = None, preflight_md: Path | None = None, recipe_obj: dict | None = None) -> dict:
    """Calcula o relatório de pendências (dict) para uma versão. Não escreve nada."""
    clip_folder = Path(clip_folder)
    if spec_path_in is not None:
        sp = Path(spec_path_in)
        vdir = sp.parent
    else:
        vdir = version_dir(clip_folder, version)
        sp = spec_path(vdir)
    if not sp.is_file():
        raise SystemExit(f"spec não encontrado para pendências: {sp}")
    spec = read_spec(sp)
    recipe_nome = spec.get("recipe")
    if recipe_obj:
        rec = recipe_obj
    elif recipe_nome:
        rec = recipe_mod.load(recipe_nome, spec.get("overrides"))
    else:
        raise SystemExit(f"spec sem campo recipe para pendências: {sp}")

    # broll: artefato da versão (ao lado do spec)
    if broll_md is None:
        cand = vdir / broll_plan.NOME
        broll_md = cand if cand.is_file() else None
    # preflight: ao lado do spec
    if preflight_md is None:
        cand = sp.parent / "preflight.md"
        preflight_md = cand if cand.is_file() else None

    achados_pf, pf_fonte = _ler_preflight(preflight_md)
    erros = [a for a in achados_pf if a.get("nivel") == "ERRO"]
    avisos = [a for a in achados_pf if a.get("nivel") == "AVISO"]

    broll = _broll_estado(spec, rec, clip_folder, broll_md, c, preflight_achados=achados_pf)
    # bloqueios de broll visíveis no preflight (códigos nomeados pelo PRD / trava)
    broll_block_codes = {"broll_pendente", "broll_obrigatorio", "broll_lacuna", "broll_plano_invalido"}
    broll["bloqueios_preflight"] = [a for a in erros if a.get("codigo") in broll_block_codes]
    broll["erros_preflight_broll"] = [a for a in erros if str(a.get("codigo", "")).startswith("broll_")]

    cam = _camera_estado(spec, rec, c)
    hook = _hook_payoff_estado(achados_pf)
    post = _post_estado(spec, clip_folder)

    preflight_estado = {
        "existe": pf_fonte is not None,
        "fonte": pf_fonte,
        "erros": erros,
        "avisos": avisos,
    }

    v_label = version or ("" if vdir.parent == clip_folder else vdir.name)
    estado = {
        "schema": "pendencias/1",
        "clip": clip_folder.name,
        "version": v_label,
        "spec": str(sp),
        "recipe": rec.get("name") or spec.get("recipe"),
        "fontes": {
            "spec": str(sp),
            "broll_md": str(broll_md) if broll_md and Path(broll_md).is_file() else None,
            "preflight_md": pf_fonte,
            "post_yaml": post["fonte"],
            "receita": rec.get("name") or spec.get("recipe"),
        },
        "preflight": preflight_estado,
        "broll": broll,
        "camera": cam,
        "hook_payoff": hook,
        "post": post,
    }

    # Gate (checklist derivado) — sem aprovar conteúdo.
    gate = _gate(estado)
    estado["status"] = gate["status"]
    estado["gate"] = gate
    estado["proxima_acao"] = _proxima_acao(gate, estado)
    return estado


def _gate(estado: dict) -> dict:
    broll = estado["broll"]
    cam = estado["camera"]
    post = estado["post"]
    preflight_sem_erro = estado["preflight"]["existe"] and len(estado["preflight"]["erros"]) == 0

    # B-roll bloqueante: códigos do PRD. Só se aplica quando broll está habilitado na receita.
    broll_bloqueante = []
    if broll["enabled"]:
        broll_bloqueante = list(broll.get("bloqueios_preflight") or [])
        # plano inválido (carregar()): bloqueio determinístico vindo do plano
        if not broll_bloqueante:
            for a in (broll.get("achados_plano") or []):
                if a.get("codigo") == "broll_plano_invalido":
                    broll_bloqueante.append({"nivel": "ERRO", "codigo": "broll_plano_invalido", "t": 0.0,
                                             "msg": a.get("msg", "broll.md inválido"), "fonte": "broll.md"})
                    break
        # sem preflight, ainda assim sinaliza pendência do plano (fonte: broll.md)
        if broll.get("arquivos_esperados_pendentes") and not any(a.get("codigo") == "broll_pendente" for a in broll_bloqueante):
            # representa o bloqueio determinístico vindo do plano (mesmo código/fonte de carregar())
            for it in broll.get("arquivos_esperados_pendentes") or []:
                motivo = it.get("motivo")
                if it.get("status") == "pendente" or motivo == "ok_sem_arquivo":
                    msg = (f"ponto {it.get('n')} ({it.get('inicio')}-{it.get('fim')}s, \"{it.get('palavra')}\") pendente"
                           if it.get("status") == "pendente"
                           else f"ponto {it.get('n')} ({it.get('inicio')}s): status ok mas o arquivo {it.get('arquivo')!r} não existe")
                    broll_bloqueante.append({"nivel": "ERRO", "codigo": "broll_pendente", "t": it.get("inicio", 0.0),
                                             "msg": msg, "fonte": "broll.md"})
                    break
        # receita pede broll mas não há plano nem broll no spec: mesmo bloqueio que preflight (broll_obrigatorio)
        if (not broll.get("existe_plano")) and not broll.get("spec_tem_broll") and not broll_bloqueante:
            broll_bloqueante.append({"nivel": "ERRO", "codigo": "broll_obrigatorio", "t": 0.0,
                                     "msg": "receita com broll habilitado sem broll.md e sem broll no spec", "fonte": "broll.md/spec"})
        # plano existe mas não há nenhum item utilizável (só sem_material/vazio) e nenhum pendente: broll_obrigatorio
        if (broll.get("existe_plano") and broll["contagem"]["ok"] == 0 and broll["contagem"]["pendente"] == 0
                and not broll.get("spec_tem_broll") and not broll_bloqueante):
            broll_bloqueante.append({"nivel": "ERRO", "codigo": "broll_obrigatorio", "t": 0.0,
                                     "msg": "nenhum B-roll utilizável no plano (somente sem_material/sem ok)", "fonte": "broll.md"})
    broll_ok = (not broll["enabled"]) or (len(broll_bloqueante) == 0)

    camera_ok = (not cam["aplicavel"]) or (cam["decisao_explicita"] and not cam["bloqueada"])
    post_ok = (not post["existe"]) or (not post["stale"])

    checks = [
        {"id": "preflight_sem_erro", "ok": preflight_sem_erro,
         "motivo": "ok" if preflight_sem_erro else ("preflight_ausente" if not estado["preflight"]["existe"] else f"{len(estado['preflight']['erros'])} ERRO(s)"),
         "fonte": estado["preflight"]["fonte"] or "preflight.md (ausente)"},
        {"id": "broll_sem_pendencia_bloqueante", "ok": broll_ok,
         "motivo": "ok" if broll_ok else "bloqueios: " + ", ".join(sorted({a.get('codigo', '?') for a in broll_bloqueante})),
         "fonte": broll.get("fonte") or "broll.md"},
        {"id": "camera_decisao_explicita", "ok": camera_ok,
         "motivo": "ok" if camera_ok else cam.get("motivo", "camera_pendente"),
         "fonte": "spec+receita+cameras.json"},
        {"id": "post_nao_stale", "ok": post_ok,
         "motivo": "ok" if post_ok else "post_stale",
         "fonte": post.get("fonte")},
    ]
    pronto = all(ch["ok"] for ch in checks)
    motivos = [ch["id"] + ":" + ch["motivo"] for ch in checks if not ch["ok"]]
    return {"pronto_para_revisao_humana": pronto, "status": "pronto_para_revisao_humana" if pronto else "pendente",
            "motivos": motivos, "checks": checks}


def _fmt_achado(a: dict) -> str:
    cat = a.get("categoria") or _categoria_preflight(a.get("codigo", ""))
    fonte = a.get("fonte") or "preflight.md"
    t = a.get("t")
    t_s = f" ({float(t):.1f}s)" if isinstance(t, (int, float)) else ""
    return f"- **{a.get('nivel', '?')}** `{a.get('codigo', '?')}` [{cat}]{t_s}: {a.get('msg', '')} (fonte: {fonte})"


def render_md(estado: dict) -> str:
    g = estado["gate"]
    linhas = []
    linhas.append(f"# PENDENCIAS — {estado.get('clip', '?')} v{estado.get('version', '?')}")
    linhas.append("")
    linhas.append(f"- status: **{estado.get('status')}**")
    linhas.append(f"- pronto_para_revisao_humana: **{'sim' if g.get('pronto_para_revisao_humana') else 'nao'}**")
    linhas.append(f"- proxima_acao: `{estado.get('proxima_acao')}`")
    linhas.append(f"- spec: `{estado.get('spec')}`")
    linhas.append(f"- recipe: `{estado.get('recipe')}`")
    linhas.append("")

    linhas.append("## Gate (checklist derivado; nao aprova conteudo)")
    for ch in g.get("checks", []):
        mark = "x" if ch.get("ok") else " "
        linhas.append(f"- [{mark}] `{ch['id']}`: {ch.get('motivo')} (fonte: {ch.get('fonte')})")
    if g.get("motivos"):
        linhas.append(f"- bloqueios: {', '.join(g['motivos'])}")
    linhas.append("")

    pf = estado["preflight"]
    linhas.append("## Erros de preflight")
    linhas.append(f"- fonte: `{pf.get('fonte') or 'preflight.md (ausente)'}`")
    if not pf.get("existe"):
        linhas.append("- (preflight ausente: rode o preflight para gerar achados estruturados)")
    erros = pf.get("erros") or []
    avisos = pf.get("avisos") or []
    if pf.get("existe") and not erros and not avisos:
        linhas.append("- nenhum achado")
    if erros:
        linhas.append("- erros:")
        for a in erros:
            aa = dict(a)
            aa.setdefault("fonte", "preflight.md")
            linhas.append(_fmt_achado(aa))
    if avisos:
        linhas.append("- avisos:")
        for a in avisos:
            aa = dict(a)
            aa.setdefault("fonte", "preflight.md")
            linhas.append(_fmt_achado(aa))
    linhas.append("")

    b = estado["broll"]
    linhas.append("## B-roll")
    linhas.append(f"- enabled: {'sim' if b.get('enabled') else 'nao'}")
    linhas.append(f"- fonte: `{b.get('fonte') or 'broll.md (ausente)'}`")
    cont = b.get("contagem") or {}
    linhas.append(f"- contagem: ok={cont.get('ok', 0)} pendente={cont.get('pendente', 0)} sem_material={cont.get('sem_material', 0)}")
    diag = b.get("diagnostico") or {}
    dres = diag.get("resumo") or {}
    if dres:
        linhas.append(
            "- diagnostico_slots: " + " ".join(
                f"{k}={dres.get(k, 0)}" for k in ("ok_limpo", "logo_nao_conferido", "pendente", "asset_faltando", "nao_revisado", "nao_confirmado", "ia", "sensivel", "total")
            ) + " (fonte: broll.md+manifesto+preflight)"
        )
    if b.get("enabled") and not b.get("existe_plano"):
        linhas.append("- (plano broll.md ausente)")
    rows = b.get("rows") or []
    if rows:
        linhas.append("- linhas:")
        for r in rows:
            arq = r.get("arquivo") or "—"
            cls = r.get("classificacao") or "-"
            motivo = r.get("motivo") or ""
            evid = r.get("evidencia") or {}
            extra = f" classificacao={cls}"
            if motivo:
                extra += f" motivo={motivo!r}"
            if evid.get("frames_jpg"):
                extra += f" frames={evid['frames_jpg']!r}"
            if evid.get("credit"):
                extra += f" credit={evid['credit']!r}"
            if r.get("proxima_acao"):
                extra += f" proxima_acao={r['proxima_acao']!r}"
            linhas.append(
                f"  - n={r.get('n')} status={r.get('status')} inicio={r.get('inicio')} fim={r.get('fim')} "
                f"palavra=\"{r.get('palavra', '')}\" busca=\"{r.get('busca', '')}\" arquivo_esperado={arq}{extra} (fonte: broll.md)"
            )
    bloqueios = b.get("bloqueios_preflight") or []
    if bloqueios:
        linhas.append("- bloqueios_preflight_broll:")
        for a in bloqueios:
            aa = dict(a)
            aa.setdefault("fonte", "preflight.md")
            linhas.append(_fmt_achado(aa))
    linhas.append("")

    cam = estado["camera"]
    linhas.append("## Camera")
    linhas.append(f"- aplicavel: {'sim' if cam.get('aplicavel') else 'nao'}")
    linhas.append(f"- decisao_explicita: {'sim' if cam.get('decisao_explicita') else 'nao'}")
    linhas.append(f"- camera_decision: `{cam.get('camera_decision')}`")
    linhas.append(f"- no_camera: {'sim' if cam.get('no_camera') else 'nao'}")
    linhas.append(f"- tem_janelas: {'sim' if cam.get('tem_janelas') else 'nao'}")
    linhas.append(f"- refs_faltantes: {', '.join(cam.get('refs_faltantes') or []) or '(nenhuma)'}")
    linhas.append(f"- bloqueada_render: {'sim' if cam.get('bloqueada') else 'nao'}")
    linhas.append(f"- motivo: `{cam.get('motivo')}` (fonte: spec+receita+cameras.json)")
    linhas.append("")

    hook = estado["hook_payoff"]
    linhas.append("## Hook / Payoff")
    linhas.append(f"- hook_sem_payoff_aviso: {'sim' if hook.get('aviso_presente') else 'nao'}")
    if hook.get("achados"):
        for a in hook["achados"]:
            aa = dict(a)
            aa.setdefault("fonte", "preflight.md")
            linhas.append(_fmt_achado(aa))
    else:
        linhas.append("- (sem aviso hook_sem_payoff no preflight)" + ("; preflight ausente" if not estado["preflight"]["existe"] else ""))
    linhas.append("")

    post = estado["post"]
    linhas.append("## Post")
    linhas.append(f"- existe: {'sim' if post.get('existe') else 'nao'}")
    linhas.append(f"- stale: {'sim' if post.get('stale') else 'nao'}")
    linhas.append(f"- versao_base: `{post.get('versao_base')}`")
    linhas.append(f"- clip_json_base: `{post.get('clip_json_base')}`")
    linhas.append(f"- origem: `{post.get('origem')}`")
    linhas.append(f"- fonte: `{post.get('fonte')}`")
    if post.get("erro"):
        linhas.append(f"- erro: {post.get('erro')} (fonte: post.yaml)")
    for a in post.get("stale_achados") or []:
        if isinstance(a, dict):
            linhas.append(f"- **{a.get('nivel', 'AVISO')}** `{a.get('codigo', 'post_stale')}`: {a.get('msg', '')} (fonte: post.yaml+spec)")
    if not post.get("existe"):
        linhas.append("- observacao: post.yaml ausente = ok para montagem; pendencia apenas se for postar")
    linhas.append("")

    linhas.append("## Proxima acao")
    acao = estado.get("proxima_acao")
    linhas.append(f"- proxima_acao: `{acao}`")
    dicas = {
        "rodar_preflight": "Rode o preflight (ex.: `clippia render --campaign <c> --spec <spec> --recipe <r> --preflight-only`) para gerar achados estruturados.",
        "resolver_broll": "Preencha o broll.md (arquivo/src_start/status=ok) quando o asset existir; sem material: marque sem_material. Depois regenere as pendências/preflight.",
        "definir_camera": "Defina camera explicitamente: forneça refs de camera e/ou monte com decisao no_camera gravada no spec (conforme politica da campanha).",
        "corrigir_preflight": "Corrija os ERROs do preflight acima; depois rode preflight novamente.",
        "atualizar_post": "Atualize o post (ex.: `clippia post-build --campaign <c> --clip <C##> --refresh` ou ajuste o post.yaml).",
        "revisao_humana": "Sem bloqueio mecânico detectado. Revisao humana/QA e decisao de postar ficam com o usuario.",
    }
    linhas.append(f"- detalhe: {dicas.get(acao, 'Verificar pendencias acima.')}")
    linhas.append("")
    return "\n".join(linhas)


def write_pendencias(estado: dict, clip_folder: Path, version: str = "", *, spec_path_in: Path | None = None) -> Path:
    p = caminho(clip_folder, version, spec_path_in=spec_path_in)
    p.parent.mkdir(parents=True, exist_ok=True)
    write_text(p, render_md(estado))
    return p


def gerar_e_gravar(*, c: Campaign, clip_folder: Path, version: str = "", spec_path_in: Path | None = None,
                   broll_md: Path | None = None, preflight_md: Path | None = None, recipe_obj: dict | None = None) -> dict:
    estado = gerar(c=c, clip_folder=clip_folder, version=version, spec_path_in=spec_path_in,
                   broll_md=broll_md, preflight_md=preflight_md, recipe_obj=recipe_obj)
    out = write_pendencias(estado, clip_folder, version, spec_path_in=Path(estado["spec"]))
    estado["pendencias_md"] = str(out)
    return estado


def _parse_broll_rows(broll_md: Path | None) -> tuple[list[dict] | None, str | None]:
    """(rows, erro). None rows = sem plano/ausente."""
    if broll_md is None or not Path(broll_md).is_file():
        return None, None
    try:
        raw = Path(broll_md).read_text(encoding="utf-8")
        _, rows = broll_plan.parse_doc(raw)
        return rows, None
    except broll_plan.PlanoInvalido as e:
        return None, str(e)
    except OSError as e:
        return None, f"ilegivel: {e}"


def _write_broll_rows(broll_md: Path, rows: list[dict]) -> None:
    """Reescreve a tabela do broll.md preservando o cabecalho livre. Atomico."""
    raw = Path(broll_md).read_text(encoding="utf-8")
    header, _ = broll_plan.parse_doc(raw)
    Path(broll_md).parent.mkdir(parents=True, exist_ok=True)
    write_text(Path(broll_md), broll_plan.render(rows, header))


def _ler_hook_rewrite(vdir: Path) -> dict | None:
    """Sidecar de autorizacao explicita para reescrita de hook (Fase 2).
    Formato: hook_rewrite.yaml|yml|json com {authorized: true, hook: ["..."]}.
    Retorna dict normalizado ou None (ausente). Nunca levanta."""
    for nome in ("hook_rewrite.yaml", "hook_rewrite.yml", "hook_rewrite.json"):
        p = vdir / nome
        if not p.is_file():
            continue
        try:
            if p.suffix == ".json":
                import json as _json
                data = _json.loads(p.read_text(encoding="utf-8"))
            else:
                from core import yamlstrict
                data = yamlstrict.load_file(p)
        except Exception as e:
            return {"_erro": f"ilegivel: {p.name}: {type(e).__name__}", "_fonte": str(p)}
        if not isinstance(data, dict):
            return {"_erro": f"formato invalido (esperado mapa): {p.name}", "_fonte": str(p)}
        return {**data, "_fonte": str(p)}
    return None


def _write_spec_file(sp: Path, spec: dict) -> None:
    """Escreve spec preservando formato (yaml/json). Atomico via atomicio."""
    if Path(sp).suffix == ".yaml":
        from core.yamlstrict import write_canonical
        write_canonical(Path(sp), spec)
    else:
        from core.atomicio import write_json
        write_json(Path(sp), spec, indent=1)


def _resumo_execucao(resultado: dict) -> dict:
    acoes = (resultado.get("plano") or {}).get("acoes") or []
    aplicadas = resultado.get("aplicadas") or []
    puladas = resultado.get("puladas") or []
    return {
        "total_acoes": len(acoes),
        "aplicaveis": sum(1 for a in acoes if a.get("status") == "aplicavel"),
        "aplicadas": len([a for a in aplicadas if a.get("execucao") == "aplicado"]),
        "dry_run_aplicaveis": len([a for a in aplicadas if a.get("execucao") == "dry_run"]),
        "pendentes": sum(1 for a in acoes if a.get("status") == "pendente"),
        "ignoradas": sum(1 for a in acoes if a.get("status") == "ignorado"),
        "erros": len(resultado.get("erros") or []),
    }


def planejar_execucao(*, c: Campaign, clip_folder: Path, version: str = "", spec_path_in: Path | None = None,
                      broll_md: Path | None = None, preflight_md: Path | None = None, recipe_obj: dict | None = None) -> dict:
    """Planeja (dry-run) a 1 passada mecanica da Fase 2. Nao escreve nada.

    Acoes permitidas (whitelist):
      - broll: preencher linha pendente quando arquivo+src_start ja existem e o gate do
        broll_diag passa como ok_limpo (arquivo existe/localizado, manifesto/read_by/ai/sensitive/src
        coerentes E confirmacao humana registrada). Nao baixa, nao escolhe fonte nova, nao inventa
        visual/read_by nem confirmacao humana (Task 6: nao_confirmado fica pendente nomeado).
      - camera: normalizar camera_decision="no_camera" (+ no_camera/refs coerentes) no spec SOMENTE
        quando a decisao ja esta explicitamente tomada no proprio spec (no_camera==true ou
        camera_decision=="no_camera"). Nunca decide sozinho.
      - hook_payoff: aplicar reescrita textual do hook SOMENTE quando existe sidecar explicito
        hook_rewrite.(yaml|yml|json) com authorized=true e hook=[...]; sem tocar
        segments/parts/timing/receita/paths. Sem evidencia segura => pendente.
    """
    clip_folder = Path(clip_folder)
    estado = gerar(c=c, clip_folder=clip_folder, version=version, spec_path_in=spec_path_in,
                   broll_md=broll_md, preflight_md=preflight_md, recipe_obj=recipe_obj)
    sp = Path(estado["spec"])
    vdir = sp.parent
    spec = read_spec(sp)
    episode = str(spec.get("episode") or "")
    if episode:
        try:
            episode = c.episode_id(episode)
        except Exception:
            pass

    # --- B-roll
    broll_md_res = Path(estado["fontes"]["broll_md"]) if estado["fontes"].get("broll_md") else (vdir / broll_plan.NOME)
    broll_acoes: list[dict] = []
    rows, broll_erro = _parse_broll_rows(broll_md_res)
    if rows is None:
        if broll_erro:
            broll_acoes.append({"tipo": "broll", "status": "pendente", "motivo": f"broll.md ilegivel: {broll_erro}",
                                "evidencia": {"fonte": str(broll_md_res)}})
        # sem plano: nada a preencher (gate/pendencias ja acusa)
    else:
        for r in rows:
            n = r.get("n")
            if r.get("status") != "pendente":
                continue
            arquivo = r.get("arquivo")
            src_start = r.get("src_start")
            base_ev = {"n": n, "inicio": r.get("inicio"), "fim": r.get("fim"), "palavra": r.get("palavra"),
                       "arquivo": arquivo, "src_start": src_start, "fonte": str(broll_md_res)}
            if not arquivo or src_start is None:
                broll_acoes.append({"tipo": "broll", "status": "pendente",
                                    "motivo": "linha pendente sem arquivo/src_start preenchidos (sem evidencia de asset localizado)",
                                    "evidencia": base_ev})
                continue
            hipot = {**r, "status": "ok"}
            diag = broll_diag.diagnosticar_slot(hipot, c=c, clip_folder=clip_folder, episode=episode,
                                                preflight_achados=(estado.get("preflight", {}).get("erros", []) + estado.get("preflight", {}).get("avisos", [])))
            checks = diag.get("checks") or {}
            gate_ok = diag.get("classificacao") == "ok_limpo"
            ev = {**base_ev, "classificacao_simulada": diag.get("classificacao"), "motivo_diag": diag.get("motivo"),
                  "checks": checks, "arquivo_resolvido": diag.get("arquivo_resolvido"),
                  "manifesto": (diag.get("evidencia") or {}).get("manifesto"),
                  "frames_jpg": (diag.get("evidencia") or {}).get("frames_jpg")}
            if gate_ok:
                broll_acoes.append({"tipo": "broll", "status": "aplicavel", "motivo": "asset localizado e gate automatico + confirmacao humana ok; preencher status=ok",
                                    "evidencia": ev, "antes": {"status": "pendente", "arquivo": arquivo, "src_start": src_start},
                                    "depois": {"status": "ok", "arquivo": arquivo, "src_start": float(src_start)}})
            else:
                broll_acoes.append({"tipo": "broll", "status": "pendente",
                                    "motivo": f"gate nao passou: {diag.get('classificacao')} - {diag.get('motivo')}",
                                    "evidencia": ev})

    # --- Camera
    cam_acoes: list[dict] = []
    cam = estado.get("camera") or {}
    decisoes_no_camera = bool(spec.get("no_camera")) or spec.get("camera_decision") == "no_camera"
    if decisoes_no_camera:
        alvo = {"camera_decision": "no_camera", "no_camera": True}
        refs = list(spec.get("camera_refs_faltantes") or [])
        if not refs:
            try:
                refs = camera.refs_faltantes(c.cameras)
            except Exception:
                refs = []
        alvo["camera_refs_faltantes"] = refs
        antes = {k: spec.get(k) for k in ("camera_decision", "no_camera", "camera_refs_faltantes")}
        depois = alvo
        if antes.get("camera_decision") != "no_camera" or antes.get("no_camera") is not True or "camera_refs_faltantes" not in spec:
            cam_acoes.append({"tipo": "camera", "status": "aplicavel",
                              "motivo": "decisao no_camera ja explicita no spec; normalizar campos coerentes",
                              "evidencia": {"fonte": str(sp), "sinal_explicito": "spec.no_camera/spec.camera_decision", "motivo_gate": cam.get("motivo")},
                              "antes": antes, "depois": depois})
        else:
            cam_acoes.append({"tipo": "camera", "status": "ignorado",
                              "motivo": "camera_decision=no_camera ja coerente no spec",
                              "evidencia": {"fonte": str(sp), "motivo_gate": cam.get("motivo")}, "antes": antes, "depois": depois})
    else:
        cam_acoes.append({"tipo": "camera", "status": "pendente",
                          "motivo": "sem decisao explicita de no_camera no spec (nunca decidir sozinho)",
                          "evidencia": {"fonte": str(sp), "camera_decision": spec.get("camera_decision"), "no_camera": bool(spec.get("no_camera")),
                                        "refs_faltantes": cam.get("refs_faltantes", []), "motivo_gate": cam.get("motivo")}})

    # --- Hook payoff
    hook_acoes: list[dict] = []
    hook = estado.get("hook_payoff") or {}
    if hook.get("aviso_presente"):
        sidecar = _ler_hook_rewrite(vdir)
        antes_hook = spec.get("hook")
        base_ev = {"fonte": str(sp), "aviso": "hook_sem_payoff", "hook_atual": antes_hook,
                   "sidecar": (sidecar or {}).get("_fonte")}
        if sidecar is None:
            hook_acoes.append({"tipo": "hook_payoff", "status": "pendente",
                               "motivo": "hook_sem_payoff presente, mas sem sidecar de autorizacao (hook_rewrite.yaml/json) - sem evidencia segura",
                               "evidencia": base_ev})
        elif sidecar.get("_erro"):
            hook_acoes.append({"tipo": "hook_payoff", "status": "pendente",
                               "motivo": f"sidecar de hook_rewrite invalido: {sidecar.get('_erro')}",
                               "evidencia": base_ev})
        elif sidecar.get("authorized") is not True:
            hook_acoes.append({"tipo": "hook_payoff", "status": "pendente",
                               "motivo": "hook_rewrite existe mas authorized!=true (autorizacao explicita ausente)",
                               "evidencia": {**base_ev, "authorized": sidecar.get("authorized")}})
        else:
            novo_hook = sidecar.get("hook")
            if not isinstance(novo_hook, list) or not novo_hook or not all(isinstance(x, str) and x.strip() for x in novo_hook):
                hook_acoes.append({"tipo": "hook_payoff", "status": "pendente",
                                   "motivo": "hook_rewrite.authorized=true, mas hook invalido (esperado lista de strings nao-vazias)",
                                   "evidencia": {**base_ev, "hook_novo": novo_hook}})
            elif novo_hook == antes_hook:
                hook_acoes.append({"tipo": "hook_payoff", "status": "ignorado",
                                   "motivo": "hook_rewrite autorizado, mas hook e identico ao atual (sem mudanca minima)",
                                   "evidencia": {**base_ev, "hook_novo": novo_hook}, "antes": {"hook": antes_hook}, "depois": {"hook": novo_hook}})
            else:
                hook_acoes.append({"tipo": "hook_payoff", "status": "aplicavel",
                                   "motivo": "reescrita textual de hook autorizada por sidecar explicito (fluxo); aplicar so spec.hook",
                                   "evidencia": {**base_ev, "hook_novo": novo_hook, "authorized": True},
                                   "antes": {"hook": antes_hook}, "depois": {"hook": list(novo_hook)}})
    else:
        hook_acoes.append({"tipo": "hook_payoff", "status": "ignorado",
                          "motivo": "sem aviso hook_sem_payoff no preflight",
                          "evidencia": {"fonte": str(sp)}})

    acoes = broll_acoes + cam_acoes + hook_acoes
    resumo = {
        "aplicaveis": sum(1 for a in acoes if a.get("status") == "aplicavel"),
        "pendentes": sum(1 for a in acoes if a.get("status") == "pendente"),
        "ignoradas": sum(1 for a in acoes if a.get("status") == "ignorado"),
    }
    return {
        "schema": "pendencias_execucao/1",
        "clip": clip_folder.name,
        "version": estado.get("version"),
        "spec": str(sp),
        "broll_md": str(broll_md_res) if Path(broll_md_res).is_file() else estado["fontes"].get("broll_md"),
        "preflight_md": estado["fontes"].get("preflight_md"),
        "estado_antes": estado,
        "acoes": acoes,
        "resumo": resumo,
    }


def aplicar_execucao(*, c: Campaign, clip_folder: Path, version: str = "", spec_path_in: Path | None = None,
                     broll_md: Path | None = None, preflight_md: Path | None = None, recipe_obj: dict | None = None,
                     dry_run: bool = True) -> dict:
    """Executa a 1 passada mecanica (Fase 2). dry_run=True: so lista (sem escrita).
    Quando dry_run=False, aplica apenas acoes whitelisted com evidencia segura e depois regenera PENDENCIAS.md.
    Retorna relatorio antes/depois."""
    plano = planejar_execucao(c=c, clip_folder=clip_folder, version=version, spec_path_in=spec_path_in,
                              broll_md=broll_md, preflight_md=preflight_md, recipe_obj=recipe_obj)
    acoes = plano.get("acoes") or []
    aplicaveis = [a for a in acoes if a.get("status") == "aplicavel"]
    resultado = {
        "schema": "pendencias_execucao/1",
        "dry_run": bool(dry_run),
        "clip": plano.get("clip"),
        "version": plano.get("version"),
        "spec": plano.get("spec"),
        "broll_md": plano.get("broll_md"),
        "plano": plano,
        "aplicadas": [],
        "puladas": [],
        "erros": [],
    }

    if dry_run:
        for a in acoes:
            (resultado["aplicadas"] if a.get("status") == "aplicavel" else resultado["puladas"]).append(
                {**a, "execucao": "dry_run"})
        resultado["estado_depois"] = None
        resultado["pendencias_md"] = (plano.get("estado_antes") or {}).get("pendencias_md") or str(caminho(
            Path(clip_folder), version, spec_path_in=Path(plano["spec"]) if plano.get("spec") else spec_path_in))
        resultado["resumo"] = _resumo_execucao(resultado)
        return resultado

    # --- aplicar B-roll (escrita atomica via write_text do arquivo completo)
    broll_aplicar = [a for a in aplicaveis if a.get("tipo") == "broll"]
    if broll_aplicar:
        broll_path = Path(plano["broll_md"]) if plano.get("broll_md") else (Path(plano["spec"]).parent / broll_plan.NOME)
        rows, err = _parse_broll_rows(broll_path)
        if err or rows is None:
            for a in broll_aplicar:
                resultado["erros"].append({**a, "execucao": "erro", "erro": err or "broll.md ausente"})
        else:
            def _num_eq(a, b) -> bool:
                if a is None and b is None:
                    return True
                if a is None or b is None:
                    return False
                try:
                    return abs(float(a) - float(b)) <= 1e-6
                except Exception:
                    return False

            by_n = {a["evidencia"]["n"]: a for a in broll_aplicar if (a.get("evidencia") or {}).get("n") is not None}
            handled: set[int] = set()
            mudou = False
            for r in rows:
                a = by_n.get(r.get("n"))
                if not a or id(a) in handled:
                    continue
                handled.add(id(a))
                if r.get("status") != "pendente":
                    resultado["puladas"].append({**a, "execucao": "pulado", "motivo": "linha nao esta mais pendente"})
                    continue
                ev = a.get("evidencia") or {}
                same_src = _num_eq(r.get("src_start"), ev.get("src_start"))
                same_slot = _num_eq(r.get("inicio"), ev.get("inicio")) and _num_eq(r.get("fim"), ev.get("fim"))
                if r.get("arquivo") != ev.get("arquivo") or not same_src or not same_slot:
                    resultado["puladas"].append({**a, "execucao": "pulado", "motivo": "linha mudou desde o planejamento (arquivo/src_start/inicio/fim diferentes)"})
                    continue
                r["status"] = "ok"
                mudou = True
                resultado["aplicadas"].append({**a, "execucao": "aplicado", "arquivo_alvo": str(broll_path)})
            for a in broll_aplicar:
                if id(a) not in handled:
                    ev = a.get("evidencia") or {}
                    resultado["erros"].append({**a, "execucao": "erro", "erro": f"linha n={ev.get('n')!r} nao encontrada/confundida no broll.md no momento da aplicacao"})
            if mudou:
                _write_broll_rows(broll_path, rows)

    # --- aplicar camera (somente se decisao explicita no spec; normalizacao coerente)
    cam_aplicar = [a for a in aplicaveis if a.get("tipo") == "camera"]
    if cam_aplicar:
        sp = Path(plano["spec"])
        spec = read_spec(sp)
        spec_antes = {k: spec.get(k) for k in ("camera_decision", "no_camera", "camera_refs_faltantes")}
        decisoes_no_camera = bool(spec.get("no_camera")) or spec.get("camera_decision") == "no_camera"
        for a in cam_aplicar:
            if not decisoes_no_camera:
                resultado["puladas"].append({**a, "execucao": "pulado", "motivo": "decisao no_camera nao esta explicita no spec no momento da aplicacao"})
                continue
            refs = list(spec.get("camera_refs_faltantes") or [])
            if not refs:
                try:
                    refs = camera.refs_faltantes(c.cameras)
                except Exception:
                    refs = []
            spec["camera_decision"] = "no_camera"
            spec["no_camera"] = True
            spec["camera_refs_faltantes"] = refs
            resultado["aplicadas"].append({**a, "execucao": "aplicado", "arquivo_alvo": str(sp),
                                           "antes_real": spec_antes,
                                           "depois_real": {k: spec.get(k) for k in ("camera_decision", "no_camera", "camera_refs_faltantes")}})
        spec_depois = {k: spec.get(k) for k in ("camera_decision", "no_camera", "camera_refs_faltantes")}
        if spec_depois != spec_antes:
            _write_spec_file(sp, spec)

    # --- aplicar hook payoff (somente sidecar autorizado)
    hook_aplicar = [a for a in aplicaveis if a.get("tipo") == "hook_payoff"]
    if hook_aplicar:
        sp = Path(plano["spec"])
        spec = read_spec(sp)
        for a in hook_aplicar:
            sidecar = _ler_hook_rewrite(Path(sp).parent)
            if sidecar is None or sidecar.get("authorized") is not True:
                resultado["puladas"].append({**a, "execucao": "pulado", "motivo": "autorizacao explicita ausente no momento da aplicacao"})
                continue
            novo_hook = sidecar.get("hook")
            if not isinstance(novo_hook, list) or not novo_hook or not all(isinstance(x, str) and x.strip() for x in novo_hook):
                resultado["puladas"].append({**a, "execucao": "pulado", "motivo": "hook_rewrite invalido no momento da aplicacao"})
                continue
            antes_hook = spec.get("hook")
            if novo_hook == antes_hook:
                resultado["puladas"].append({**a, "execucao": "pulado", "motivo": "hook ja igual ao autorizado"})
                continue
            spec["hook"] = list(novo_hook)
            _write_spec_file(sp, spec)
            resultado["aplicadas"].append({**a, "execucao": "aplicado", "arquivo_alvo": str(sp),
                                           "antes_real": {"hook": antes_hook}, "depois_real": {"hook": list(novo_hook)},
                                           "observacao": "somente spec.hook alterado; confirmar no preflight que hook_sem_payoff foi resolvido"})

    # acoes nao aplicaveis: registrar
    for a in acoes:
        if a.get("status") != "aplicavel":
            resultado["puladas"].append({**a, "execucao": "nao_aplicado"})

    # regenera PENDENCIAS apos escrita
    estado_depois = gerar_e_gravar(c=c, clip_folder=Path(clip_folder), version=version,
                                   spec_path_in=Path(plano["spec"]) if plano.get("spec") else spec_path_in,
                                   broll_md=broll_md, preflight_md=preflight_md, recipe_obj=recipe_obj)
    resultado["estado_depois"] = estado_depois
    resultado["pendencias_md"] = estado_depois.get("pendencias_md")
    resultado["resumo"] = _resumo_execucao(resultado)
    return resultado
