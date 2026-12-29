"""Entry point `clippia effects <subcomando>` — delega para módulos core da biblioteca de efeitos."""
from __future__ import annotations

import glob
import json
import re
import subprocess
import sys
from pathlib import Path

from core import cliargs, log as logevt
from core.atomicio import read_json, write_json, write_text
from core.cliplayout import artifact, clip_dir, iter_clip_folders, parse_clip_ref, read_spec, recipe_snapshot_files, scan_clips
from core.compliance import load_brands, text_findings
from core.paths import Campaign
from core.settings import load as settings
from core.schemas import SCHEMA_GATILHOS, check_schema

APP_ROOT = Path(__file__).resolve().parents[3]

EFFECTS_LIB = APP_ROOT / "app" / "factories" / "effects" / "lib"
INDEX_PATH = APP_ROOT / "app" / "factories" / "effects" / "index.compact.txt"

# Gatilhos por campanha (F9): leitura só de documentos/ da campanha; rascunho só em .clippia/runs/.
from factories.effects.core.triggers import (  # noqa: E402
    COD_SEM_GATILHOS,
    carregar_gatilhos,
    detect,
    validar_gatilhos,
)
from factories.effects.core.eval import (  # noqa: E402
    avaliar_com_faltou,
    avaliar_linha_base_com_candidatos,
    carregar_conjunto_cego,
    extrair_rotulos,
    keep_rate_multi,
    linha_base_prediz,
    montar_resultado,
    sobreposicao_cego_exemplos,
)
from factories.effects.agents.fx_selector import Selecionador, _ClienteFixo  # noqa: E402

RECEITA_PADRAO = "podcasts/standard-interludes"

# Limites do índice para LLM (G6.5 / G6.6).
INDEX_MAX_CHARS = 6000
INDEX_MAX_LINE = 160
INDEX_MAX_LINES = 40
SHOW_LLM_MAX_CHARS = 2500

# Sons sintetizados conhecidos (sfx_bus.LIB) — lista espelhada no build do sfx.cue.
# Mantida aqui para que o cli da effects nao precise importar factories.effects.lib (GG3: effects so importa core).
SFX_SYNTH_NAMES = {
    "thud", "pop", "slot_tick", "type_key", "tape_rip", "paper_slide",
    "marker", "flutter", "whoosh_curto", "whoosh_longo",
}


def _load_registry():
    from .core.registry import Registry
    return Registry.discover()


def _ler_effectos_brutos() -> list[dict]:
    """Lê todos os effect.json brutos (inclui efeitos que o registry ainda não parseia)."""
    out: list[dict] = []
    for path in sorted(EFFECTS_LIB.rglob("effect.json")):
        try:
            out.append(read_json(path))
        except Exception as e:
            logevt.step("effects.validate", f"falha ao ler {path}: {e}", nivel="ERROR")
    return out


# ---------------------------------------------------------------- list

def cmd_list(a) -> None:
    """Lista todos os efeitos descobertos (id@major, slot, domain, kind, ai_selectable, params)."""
    reg = _load_registry()
    dados = []
    for eid in sorted(reg.effects.keys()):
        eff = reg.effects[eid]
        dados.append({
            "id": eid,
            "slot": eff.slot,
            "domain": eff.domain,
            "kind": eff.kind,
            "ai_selectable": eff.ai_selectable,
            "params": list(eff.params.keys()),
        })
        print(f"{eid:38} slot={eff.slot:6} domain={eff.domain:6} kind={eff.kind:9} ai={eff.ai_selectable} params={len(eff.params)}")
    if getattr(a, "json", False):
        return {"efeitos": dados, "total": len(dados)}


# ---------------------------------------------------------------- show

def _resumo_param(pname: str, pdef) -> str:
    partes = [pname, pdef.type]
    if pdef.default is not None:
        partes.append(f"d={pdef.default}")
    if pdef.min is not None:
        partes.append(f"min={pdef.min}")
    if pdef.max is not None:
        partes.append(f"max={pdef.max}")
    if pdef.x_tempo:
        partes.append(f"x-tempo={pdef.x_tempo}")
    if pdef.x_fmt != "g":
        partes.append(f"x-fmt={pdef.x_fmt}")
    return " ".join(partes)


def cmd_show(a) -> None:
    """Mostra o effect.json resolvido de um efeito (id@major). Use --llm para detalhe compacto (≤ 2.500 chars, G6.6)."""
    reg = _load_registry()
    eff = reg.get(a.id)
    if not eff:
        raise SystemExit(f"efeito {a.id!r} não encontrado")

    if getattr(a, "llm", False):
        texto = _show_llm(eff)
        if len(texto) > SHOW_LLM_MAX_CHARS:
            texto = texto[:SHOW_LLM_MAX_CHARS - 1] + "…"
        print(texto)
        return {"id": eff.id, "chars": len(texto), "limite": SHOW_LLM_MAX_CHARS, "texto": texto}
    print(json.dumps(eff.to_dict(), ensure_ascii=False, indent=1))


def _show_llm(eff) -> str:
    """Detalhe compacto do efeito para consumo de modelo pequeno (G6.6)."""
    linhas: list[str] = []
    linhas.append(f"{eff.id} | slot={eff.slot} | domain={eff.domain} | kind={eff.kind} | ai_selectable={eff.ai_selectable} | status={eff.status}")
    if eff.params:
        linhas.append("Params: " + "; ".join(_resumo_param(k, v) for k, v in eff.params.items()))
    if eff.assets:
        linhas.append("Assets: " + "; ".join(f"{a.id}({a.kind}, obrigatório={a.required})" for a in eff.assets))
    if eff.host and (eff.host.family or eff.host.inject):
        linhas.append(f"Host: family={eff.host.family} inject={eff.host.inject}")
    sem = eff.semantics
    if sem:
        linhas.append("Semantica:")
        linhas.append(f"  intent: {sem.get('intent', '')}")
        linhas.append(f"  llm_summary: {sem.get('llm_summary', '')}")
        uw = sem.get("use_when") or []
        aw = sem.get("avoid_when") or []
        linhas.append(f"  use_when: {' | '.join(uw)}")
        linhas.append(f"  avoid_when: {' | '.join(aw)}")
        tr = sem.get("triggers") or {}
        det = tr.get("detectors") or []
        linhas.append(f"  triggers.detectors: {', '.join(det)}")
        td = sem.get("typical_dur_s")
        if td is not None:
            linhas.append(f"  typical_dur_s: {td}")
        den = sem.get("density")
        if den:
            linhas.append(f"  density: gap={den.get('min_gap_s','-')} max_per_min={den.get('max_per_min','-')}")
        ex = sem.get("examples") or []
        if ex:
            linhas.append(f"  examples: {len(ex)} (ex.: {ex[0].get('fala','')[:60]})")
        ce = sem.get("counter_examples") or []
        if ce:
            linhas.append(f"  counter_examples: {len(ce)}")
    temp = eff.temporal
    if temp:
        linhas.append(f"Temporal: max_dur_s={temp.get('max_dur_s','-')} min_gap_s={temp.get('min_gap_s','-')}")
    return "\n".join(linhas)


# ---------------------------------------------------------------- validate

def _schema_finding(eid: str, path: Path, err: Exception) -> dict:
    return {"nivel": "ERRO", "codigo": "fx_schema", "campo": "effect.json",
            "msg": f"{eid or path.name}: schema effect/1 inválido — {err}"}


def cmd_validate_effect(a) -> None:
    """Valida todos os effect.json contra schema effect/1 + semântica (G6.1–G6.4)."""
    erros: list[dict] = []
    avisos: list[dict] = []
    efeitos_validados = 0
    ai_selectaveis = 0

    for data in _ler_effectos_brutos():
        eid = data.get("id", "?")
        efeitos_validados += 1
        if bool(data.get("ai_selectable", False)):
            ai_selectaveis += 1

        # Schema effect/1 (checa o campo schema; contrato completo em effect-1.schema.json)
        try:
            check_schema(data, "effect/1", f"effect.json de {eid}")
        except Exception as e:
            erros.append(_schema_finding(eid, Path("<desconhecido>"), e))
            continue

        # Semântica (G6.2, G6.3, G6.4) — só para ai_selectable: true
        from .core.validate import validar_semanticas
        for f in validar_semanticas(data):
            if f["nivel"] == "ERRO":
                erros.append(f)
            else:
                avisos.append(f)

    logevt.step(f"effects.validate: validados {efeitos_validados} efeito(s), {ai_selectaveis} ai_selectable; {len(erros)} ERRO, {len(avisos)} AVISO")

    print(f"validate: {efeitos_validados} efeito(s), {ai_selectaveis} ai_selectable, {len(erros)} ERRO, {len(avisos)} AVISO")
    for f in erros:
        print(f"  ERRO [{f['codigo']}] {f['msg']}")
    for f in avisos:
        print(f"  AVISO [{f['codigo']}] {f['msg']}")
    if erros:
        raise SystemExit(1)
    return {"efeitos": efeitos_validados, "ai_selectable": ai_selectaveis, "erros": len(erros), "avisos": len(avisos), "status": "ok"}


# ---------------------------------------------------------------- index

def _gerar_indice_texto(reg) -> str:
    """Gera o índice compacto para LLM (uma linha por efeito que o LLM pode escolher: ai_selectable)."""
    linhas: list[str] = []
    linhas.append("# Índice de efeitos para LLM (effect/1) — gerado por `clippia effects index`.")
    linhas.append("# Formato: id@major | slot | domain | kind | ai_selectable | resumo (≤ 60 chars)")
    for eid in sorted(reg.effects.keys()):
        eff = reg.effects[eid]
        if not eff.ai_selectable:                  # estilo de receita/motor: o LLM não escolhe, então não gasta orçamento do índice
            continue
        resumo = (eff.description or eff.title or "").replace("\n", " ").strip()[:60]
        linhas.append(f"{eid} | slot={eff.slot} | domain={eff.domain} | kind={eff.kind or '-'} | ai={eff.ai_selectable} | {resumo}")
    return "\n".join(linhas) + "\n"


def _check_indice(texto: str) -> list[dict]:
    """Verifica limites do índice (G6.5): ≤ 6000 chars, ≤ 160 chars/linha, ≤ 40 linhas."""
    achados: list[dict] = []
    linhas = texto.split("\n")
    # Ignorar a linha vazia final gerada pelo split do \n terminal
    while linhas and linhas[-1] == "":
        linhas.pop()
    total_chars = len(texto)
    if total_chars > INDEX_MAX_CHARS:
        achados.append({"nivel": "ERRO", "codigo": "fx_index_grande",
                        "campo": "index.compact.txt",
                        "msg": f"índice com {total_chars} chars > {INDEX_MAX_CHARS} (G6.5)"})
    if len(linhas) > INDEX_MAX_LINES:
        achados.append({"nivel": "ERRO", "codigo": "fx_index_muitas_linhas",
                        "campo": "index.compact.txt",
                        "msg": f"índice com {len(linhas)} linhas > {INDEX_MAX_LINES} (G6.5)"})
    for i, linha in enumerate(linhas, 1):
        if len(linha) > INDEX_MAX_LINE:
            achados.append({"nivel": "ERRO", "codigo": "fx_index_linha_grande",
                            "campo": f"index.compact.txt:{i}",
                            "msg": f"linha {i} com {len(linha)} chars > {INDEX_MAX_LINE} (G6.5)"})
    return achados


def cmd_index(a) -> None:
    """Exporta o índice compacto dos efeitos para LLM (index.compact.txt). Com --check verifica os limites (G6.5)."""
    reg = _load_registry()
    texto = _gerar_indice_texto(reg)

    if getattr(a, "check", False):
        alvo = Path(a.output) if getattr(a, "output", None) else INDEX_PATH
        if not alvo.exists():
            raise SystemExit(f"índice não encontrado em {alvo}; rode `clippia effects index` primeiro")
        texto_check = alvo.read_text(encoding="utf-8")
        achados = _check_indice(texto_check)
        linhas = texto_check.split("\n")
        while linhas and linhas[-1] == "":
            linhas.pop()
        print(f"index --check: {len(linhas)} linha(s), {len(texto_check)} char(es), linha máx. {max((len(l) for l in linhas), default=0)}")
        for f in achados:
            print(f"  ERRO [{f['codigo']}] {f['msg']}")
        if achados:
            raise SystemExit(1)
        print("index --check: OK (dentro dos limites G6.5)")
        return {"ok": True, "chars": len(texto_check), "linhas": len(linhas), "max_linha": max((len(l) for l in linhas), default=0)}

    out_path = Path(a.output) if getattr(a, "output", None) else INDEX_PATH
    write_text(out_path, texto)
    print(texto, end="")
    return {"caminho": str(out_path), "chars": len(texto), "linhas": texto.count("\n")}


# ---------------------------------------------------------------- explain-order

def cmd_explain_order(a) -> None:
    """Explica a ordem dos slots (video + audio) conforme slots.json ↔ graph.py.

    Com --recipe, imprime a pilha de efeitos da receita (slot -> efeito) e soma
    o custo de overlays (extra_overlays), emitindo AVISO acima de 3 overlays
    simultaneos (G7.7).
    """
    from .core.slots import SlotMap

    if getattr(a, "recipe", None):
        from .core import custo
        reg = _load_registry()
        sm = SlotMap.load()
        # Ler o recipe.json diretamente (core.atomicio, permitido: effects so importa core); aceita caminho de arquivo.
        # Sem aplicar presets (simplificacao do explain-order); `effects` herda do pai quando a variante nao tem o bloco.
        rdir = APP_ROOT / "app" / "factories" / "edit" / "recipes"
        recipe_path = Path(a.recipe) if Path(a.recipe).is_file() else rdir / a.recipe / "recipe.json"
        try:
            r = read_json(recipe_path)
            if r.get("extends") and not r.get("effects"):
                r = {**read_json(rdir / r["extends"] / "recipe.json"), **{k: v for k, v in r.items() if k != "extends"}}
        except Exception:
            print(f"receita {a.recipe!r} nao encontrada em {recipe_path}")
            return {"receita": a.recipe, "erro": "nao encontrada"}
        efeitos = r.get("effects") or []
        print(f"=== Pilha de efeitos da receita {a.recipe} ===")
        if not efeitos:
            print("  (receita sem bloco `effects`: pilha legada nao listada; custo 0)")
        res = custo.pilha(efeitos, reg)
        for l in res["linhas"]:
            if l.get("ausente"):
                print(f"  (efeito nao encontrado no registry: {l['use']})")
                continue
            slot_obj = sm.get(l["slot"]) if l.get("slot") else None
            chain = slot_obj.chain_rank if slot_obj else "-"
            pre = "    +- " if l.get("macro") else "  "
            print(f"{pre}chain_rank={chain:>3} | {l['use']:38} | slot={l.get('slot') or '-'} | domain={l.get('domain') or '-'} | kind={l.get('kind')} | extra_overlays={l['overlays']}")
        print(f"\nCusto somado de overlays (extra_overlays): {res['total_overlays']}")
        print(f"Pico de overlays simultaneos: {res['pico_overlays']}")
        if res["aviso"]:
            print(f"  AVISO: mais de {custo.LIMITE_OVERLAYS} overlays simultaneos (custo elevado de render)")
        return {"receita": a.recipe, "total_overlays": res["total_overlays"],
                "pico_overlays": res["pico_overlays"], "aviso": res["aviso"]}

    sm = SlotMap.load()
    print("=== VIDEO ===")
    for s in sm.video_slots():
        hosts = ", ".join(s.hosts) if s.hosts else "(nenhum)"
        agg = f" aggregator={s.aggregator}" if s.aggregator else ""
        req = f" requires_layout={','.join(s.requires_layout)}" if s.requires_layout else ""
        print(f"  {s.chain_rank:3d} | {s.id:20} | input_rank={s.input_rank} | domain={s.domain:6} | cardinality={s.cardinality} | owner={s.owner}{agg}{req} | hosts=[{hosts}]")
        if s.nota:
            print(f"       NOTE: {s.nota}")
    print("\n=== AUDIO ===")
    for s in sm.audio_slots():
        hosts = ", ".join(s.hosts) if s.hosts else "(nenhum)"
        agg = f" aggregator={s.aggregator}" if s.aggregator else ""
        req = f" requires_layout={','.join(s.requires_layout)}" if s.requires_layout else ""
        print(f"  {s.chain_rank:3d} | {s.id:20} | input_rank={s.input_rank} | domain={s.domain:6} | cardinality={s.cardinality} | owner={s.owner}{agg}{req} | hosts=[{hosts}]")
        if s.nota:
            print(f"       NOTE: {s.nota}")


# ---------------------------------------------------------------- eval-effect

def cmd_eval_effect(a) -> None:
    """Avalia um efeito com parâmetros de teste (dry-run do build)."""
    reg = _load_registry()
    eff = reg.get(a.id)
    if not eff:
        raise SystemExit(f"efeito {a.id!r} não encontrado")
    params = json.loads(a.params) if a.params else {}
    from .core.contract import EffectContext, Fmt, AssetView
    from .core.timebase import Timeline
    # Contexto mínimo para dry-run
    ctx = EffectContext(
        canvas={"w": 1080, "h": 1920, "fps": 30, "source_w": 1920},
        tl=Timeline(segments=[(0.0, 10.0)], offsets=[0.0], speed=1.0, pre_dur=10.0, final_dur=10.0),
        domain=eff.domain,
        label="test",
        inputs={},
        upstream={},
        host_exprs={},
        fmt=Fmt({}),
        assets=AssetView(paths={}, sha1s={}),
    )
    out = eff.build(params, ctx)
    resultado = {
        "filters": out.filters,
        "inputs": out.inputs,
        "out_label": out.out,
        "exprs": out.exprs,
        "events": out.events,
        "findings": out.findings,
    }
    print(json.dumps(resultado, ensure_ascii=False, indent=1))
    return resultado


# ---------------------------------------------------------------- scan-sounds

def _recipe_sounds(recipe: dict) -> list[str]:
    """Extrai ids/caminhos de som de uma receita (sfx[] e music)."""
    sons: list[str] = []
    for s in recipe.get("sfx", []) or []:
        if isinstance(s, dict):
            for k in ("sound", "file"):
                v = s.get(k)
                if v:
                    sons.append(str(v))
        elif isinstance(s, str):
            sons.append(s)
    m = recipe.get("music")
    if isinstance(m, dict):
        for k in ("sound", "file"):
            v = m.get(k)
            if v:
                sons.append(str(v))
    elif isinstance(m, str):
        sons.append(m)
    return sons


def _classificar_som(som: str) -> tuple[str, str | None]:
    """Retorna (status, motivo). status: 'ok' | 'desconhecido' | 'pendente'."""
    if som.startswith("synth:"):
        nome = som.split(":", 1)[1]
        if nome in SFX_SYNTH_NAMES:
            return "ok", None
        return "desconhecido", f"sintetizado '{nome}' não está em sfx_bus.LIB"
    if som.startswith("asset:"):
        return "pendente", "asset:<sha1> depende de resolução por episódio"
    # caminho de arquivo legado: considerado conhecido (não se aplica ao D13)
    return "ok", None


def scan_sons_em_clipes(cortes_root: Path) -> tuple[dict[str, list[dict]], int, int, int]:
    """Varre os recipe.json de todos os clipes em `cortes_root`.

    Retorna (relatorio, total_desconhecidos, total_clipes, total_clipes_com_som).
    relatorio: {caminho_clipe: [{som, motivo, arquivo}], ...} apenas com sons desconhecidos.
    """
    relatorio: dict[str, list[dict]] = {}
    total_desconhecidos = 0
    total_clipes_com_som = 0

    for cr in scan_clips(cortes_root):
        sons_clipe: list[dict] = []
        # cliplayout: todos os snapshots (recipe.yaml novo + recipe.json/<rn>.recipe.json legados)
        recipe_paths = recipe_snapshot_files(cr.folder)

        tem_som = False
        for rp in recipe_paths:
            try:
                recipe = read_spec(rp)
            except Exception:
                continue
            for som in _recipe_sounds(recipe):
                tem_som = True
                status, motivo = _classificar_som(som)
                if status == "desconhecido":
                    total_desconhecidos += 1
                    sons_clipe.append({"som": som, "motivo": motivo, "arquivo": rp.name})
        if tem_som:
            total_clipes_com_som += 1
        if sons_clipe:
            relatorio[str(cr.folder)] = sons_clipe

    return relatorio, total_desconhecidos, len(list(scan_clips(cortes_root))), total_clipes_com_som


def _cmd_validate_sounds(campaign_alias: str) -> None:
    """Varre clipes de uma campanha e reporta sons desconhecidos (fx_som_desconhecido)."""
    try:
        c = Campaign.find(campaign_alias)
    except SystemExit as e:
        print(f"ERRO: {e}")
        raise SystemExit(1)

    relatorio, total_desconhecidos, total_clipes, total_clipes_com_som = scan_sons_em_clipes(c.root)

    print(f"== Varredura de sons — campanha {campaign_alias} ==")
    print(f"clipes varridos: {total_clipes}")
    print(f"clipes com som: {total_clipes_com_som}")
    print(f"sons desconhecidos: {total_desconhecidos}")
    if relatorio:
        print("\nSons desconhecidos por clipe:")
        for pasta, sons in relatorio.items():
            print(f"  {Path(pasta).name}:")
            for s in sons:
                print(f"    - {s['som']} ({s['motivo']}) em {s['arquivo']}")
    else:
        print("\nNenhum som desconhecido (D13: 0 achados -> pode passar a ERRO na F7).")

    if total_desconhecidos > 0:
        raise SystemExit(1)


def register(sub) -> None:
    sp = sub.add_parser("list", help="lista efeitos descobertos (id@major)")
    sp.set_defaults(fn=cmd_list)

    sp = sub.add_parser("show", help="mostra effect.json de um efeito")
    sp.set_defaults(fn=cmd_show)
    sp.add_argument("id", help="ex.: V10.scale@1")
    sp.add_argument("--llm", action="store_true", help="detalhe compacto para LLM (≤ 2.500 chars, G6.6)")

    sp = sub.add_parser("validate-effect", help="valida todos os effect.json contra schema + semântica")
    sp.set_defaults(fn=cmd_validate_effect)
    sp.add_argument("--all", action="store_true", help="validar todos os effect.json (padrão)")

    sp = sub.add_parser("index", help="exporta índice compacto dos efeitos para LLM (index.compact.txt)")
    sp.set_defaults(fn=cmd_index)
    sp.add_argument("--output", default="", help="caminho de saída (padrão: app/factories/effects/index.compact.txt)")
    sp.add_argument("--check", action="store_true", help="verifica limites do índice (≤ 6.000 chars, ≤ 160/linha, ≤ 40 linhas, G6.5)")

    sp = sub.add_parser("explain-order", help="explica ordem dos slots (video + audio)")
    sp.add_argument("--recipe", help="nome da receita para somar custo de overlays (G7.7)")
    sp.set_defaults(fn=cmd_explain_order)

    sp = sub.add_parser("eval-effect", help="avalia efeito com parâmetros de teste (dry-run)")
    sp.set_defaults(fn=cmd_eval_effect)
    sp.add_argument("id", help="ex.: V10.scale@1")
    sp.add_argument("--params", default="{}", help="JSON com parâmetros do efeito")

    sp = sub.add_parser("scan-sounds", help="varre sons nos clipes de uma campanha (--sounds --scan-clips --campaign C)")
    sp.set_defaults(fn=cmd_validate)
    sp.add_argument("--sounds", action="store_true", help="varrer sons referenciados nos clipes")
    sp.add_argument("--scan-clips", action="store_true", help="varrer clip.json/recipe.json dos clipes da campanha")
    sp.add_argument("--campaign", default="", help="apelido da campanha (settings/campaigns.yaml)")

    # ------------------------------------------------------------------ gatilhos-draft (F9)
    sp = sub.add_parser("gatilhos-draft", help="rascunho de documentos/gatilhos.yaml (IA :free, grava só em .clippia/runs/)")
    cliargs_add_campaign(sp)
    sp.add_argument("--episode", default=cliargs.DEFAULT_EPISODE, help="id do episódio")
    sp.add_argument("--from-legacy", default="", help="caminho do broll_lexico.json legado para migrar (determinístico, sem IA)")
    sp.add_argument("--deterministico", action="store_true", help="rascunho barato SEM IA: pessoas (sequências capitalizadas frequentes) e broll_eventos (léxico conhecido presente) derivados da transcrição; edite antes de aprovar")
    sp.add_argument("--if-needed", action="store_true", help="pula o rascunho se documentos/gatilhos.yaml já existe e é válido (0 chamadas de LLM)")
    sp.set_defaults(fn=cmd_gatilhos_draft)

    # ------------------------------------------------------------------ gatilhos-approve (F9)
    sp = sub.add_parser("gatilhos-approve", help="usuário aprova e grava documentos/gatilhos.yaml")
    cliargs_add_campaign(sp)
    sp.add_argument("--run", default="", help="id do run do rascunho (pasta em .clippia/runs/); vazio = run mais recente com gatilhos.rascunho.yaml")
    sp.add_argument("--replace", action="store_true", help="sobrescreve documentos/gatilhos.yaml existente")
    sp.set_defaults(fn=cmd_gatilhos_approve)

    # ------------------------------------------------------------------ gatilhos-show (F9)
    sp = sub.add_parser("gatilhos-show", help="mostra documentos/gatilhos.yaml vigente da campanha")
    cliargs_add_campaign(sp)
    sp.set_defaults(fn=cmd_gatilhos_show)

    # ------------------------------------------------------------------ swarm-fx (F9)
    sp = sub.add_parser("swarm-fx", help="rascunho de efeito por clipe (clip-ai-draft.json, ai_dash: true) + pré-voo --preflight-only, sem renderizar")
    cliargs_add_campaign(sp)
    sp.add_argument("--episode", default=cliargs.DEFAULT_EPISODE, help="id do episódio")
    sp.add_argument("--clip", required=True, help="id do clipe (ex.: C01)")
    sp.add_argument("--resposta-gravada", default="", help="resposta LLM gravada para replay determinístico (teste G9.11)")
    sp.set_defaults(fn=cmd_swarm_fx)

    # ------------------------------------------------------------------ eval-effects (F9 / G9.6-G9.7)
    sp = sub.add_parser("eval-effects", help="avalia gatilhos com rótulos de clip-review/1 + conjunto cego")
    cliargs_add_campaign(sp)
    sp.add_argument("--episode", default=cliargs.DEFAULT_EPISODE, help="id do episódio")
    sp.add_argument("--conjunto-cego", default="", help="caminho do conjunto cego anotado (JSONL)")
    sp.add_argument("--modelo", default="", help="id do modelo :free (ex.: openrouter/gpt-4o-mini:free); quando dado, roda a avaliação F10 (LLM vs linha de base)")
    sp.add_argument("--clipes", type=int, default=0, help="número de clipes a avaliar (0 = todos os rotulados)")
    sp.add_argument("--exemplos-semantica", default="", help="caminho JSON com exemplos de semantics.examples (teste de sobreposição G10.6)")
    sp.set_defaults(fn=cmd_eval_effects)


def cliargs_add_campaign(sp) -> None:
    sp.add_argument("--campaign", required=True, help="apelido da campanha (settings/campaigns.yaml)")


def cmd_validate(a) -> None:
    """`clippia effects validate [--sounds --scan-clips --campaign C]`."""
    if getattr(a, "sounds", False) and getattr(a, "scan_clips", False):
        _cmd_validate_sounds(a.campaign)
        return
    cmd_validate_effect(a)


# ========================================================================================
# Gatilhos por campanha (F9): rascunho -> aprovação -> exibição.
# Rascunho grava SÓ em .clippia/runs/ (nunca em documentos/). Aprovação é comando do usuário.
# ========================================================================================

def _monta_rascunho_de_legado(campanha: str, data: dict) -> str:
    """Converte o léxico legado (broll_lexico.json) num rascunho gatilhos/1.

    G9.4: 24 eventos + stoplist + convidado. Nenhum dado fica gravado em app/;
    o arquivo legado é apenas LIDO (ele será removido pelo usuário após a aprovação).
    """
    import yaml
    eventos = data.get("eventos") or {}
    broll_eventos = sorted(eventos.keys()) if isinstance(eventos, dict) else [str(x) for x in (eventos or [])]
    stop_cap = data.get("stop_capitalizadas") or []
    convidado = data.get("convidado") or []
    pessoas = []
    if convidado:
        nomes = [str(x) for x in convidado]
        pessoas.append({"nome": nomes[0], "alias": nomes})
    doc = {
        "schema": "gatilhos/1",
        "campanha": campanha,
        "versao": 1,
        "origem": "migracao_legado_broll_lexico",
        "busca": {
            "sufixo": "",
            "aliases": [str(x) for x in convidado],
        },
        "pessoas": pessoas,
        "broll_eventos": broll_eventos,
        "stoplist": [str(x) for x in stop_cap],
        "nota": "rascunho: preencha busca.sufixo (ex.: '<sufixo>') e o nome completo do convidado antes de aprovar",
    }
    return yaml.safe_dump(doc, allow_unicode=True, sort_keys=False) + "\n"


def _carregar_transcricao_palavras(c: Campaign, episode: str) -> list[dict]:
    """Lê as palavras com tempo da transcrição alinhada do episódio (sem importar factories.edit)."""
    from core.atomicio import read_json
    al = c.transcricao / f"{episode}.aligned.json"
    p = al if al.exists() else c.transcript(episode)
    data = read_json(p)
    return [w for s in data.get("segments", []) for w in s.get("words", [])]


def _gatilhos_aprovados_validos(c: Campaign) -> bool:
    """True se documentos/gatilhos.yaml existe, parseia e passa na validação (sem rede/LLM)."""
    import yaml
    destino = c.documento("gatilhos.yaml")
    if not destino.exists():
        return False
    try:
        dados = yaml.safe_load(destino.read_text(encoding="utf-8"))
    except Exception:
        return False
    return not validar_gatilhos(dados or {}, campanha_esperada=c.name)


def cmd_gatilhos_draft(a) -> None:
    """`clippia gatilhos-draft --campaign C [--episode E] [--from-legacy <arquivo>] [--if-needed]`."""
    import datetime
    import yaml

    c = Campaign.find(a.campaign)
    episode = c.episode_id(a.episode)
    # --if-needed: gatilhos são config de campanha, não pós-produção de clipe; já aprovados = nada a fazer.
    if getattr(a, "if_needed", False) and _gatilhos_aprovados_validos(c):
        print(f"gatilhos já aprovados em {c.documento('gatilhos.yaml')} (nada a fazer)")
        return {"run": "", "arquivo": "", "modo": "ja_aprovado"}

    if a.from_legacy:
        leg = Path(a.from_legacy)
        if not leg.exists():
            raise SystemExit(f"arquivo legado não encontrado: {a.from_legacy}")
        data = read_json(leg)
        rascunho = _monta_rascunho_de_legado(c.name, data)
        modo = "legado"
    elif getattr(a, "deterministico", False):
        rascunho = _rascunho_deterministico(c, episode)
        modo = "deterministico"
    else:
        # IA :free lê fontes.yaml, REGRAS.md e a transcrição e produz o rascunho.
        rascunho = _rascunho_ia(c, episode)
        modo = "ia"

    # Valida a estrutura (sem exigir aprovado ainda).
    try:
        dados = yaml.safe_load(rascunho)
    except Exception as e:
        raise SystemExit(f"rascunho gerado não é YAML válido: {e}")
    erros = validar_gatilhos(dados or {}, campanha_esperada=c.name)
    if erros:
        for e in erros:
            print(f"  ERRO [{e['codigo']}] {e['msg']}")
        raise SystemExit(1)

    # Run dir só depois de gerar+validar: falha de provider/modelo/IA não deixa pasta vazia em runs/.
    run_dir = c.new_run_dir("gatilhos-draft")
    caminho = run_dir / "gatilhos.rascunho.yaml"
    write_text(caminho, rascunho)
    logevt.step("gatilhos-draft", campanha=c.name, run=run_dir.name, modo=modo, arquivo=str(caminho))
    print(f"rascunho de gatilhos ({modo}) gravado em {caminho}")
    print("Edite o rascunho e aprovide com: clippia gatilhos-approve --campaign", c.name, f"--run {run_dir.name}")
    return {"run": run_dir.name, "arquivo": str(caminho), "modo": modo}


_STOP_NOME_PROPRIO = {"i", "the", "and", "but", "so", "yeah", "well", "like", "you", "he", "she", "it", "this", "that", "what", "when", "then", "now", "just", "really", "mr", "mrs", "ms", "dr"}


def _rascunho_deterministico(c: Campaign, episode: str) -> str:
    """Rascunho SEM IA (0 requisições, instantâneo): pessoas = sequências capitalizadas
    frequentes da transcrição (nome completo + primeiro nome único como alias), eventos =
    léxico filmável conhecido (`broll_lexico.json`) presente na fala. É rascunho editável:
    o usuário confere pessoas/eventos antes do `gatilhos-approve` (nunca aprova sozinho)."""
    import re as _re
    import yaml as _yaml
    try:
        palavras = _carregar_transcricao_palavras(c, episode)
    except Exception:
        palavras = []
    textos = [str(w.get("w", "")).strip() for w in palavras]
    limpos = [_re.sub(r"[^A-Za-zÀ-ÿ'’.-]", "", t) for t in textos]

    def _eh_nome(tok_limpo: str) -> bool:
        return bool(tok_limpo) and tok_limpo[:1].isupper() and len(tok_limpo) >= 2

    seq_freq: dict[str, int] = {}
    i = 0
    while i < len(limpos):
        if _eh_nome(limpos[i]) and limpos[i].lower().strip(".'’") not in _STOP_NOME_PROPRIO:
            j = i
            while j < len(limpos) and _eh_nome(limpos[j]):
                j += 1
            if j - i >= 2:
                nome = " ".join(limpos[i:j])
                if nome.split()[0].lower().strip(".'’") not in _STOP_NOME_PROPRIO:
                    seq_freq[nome] = seq_freq.get(nome, 0) + 1
            i = max(j, i + 1)
        else:
            i += 1
    seqs = [n for n, f in sorted(seq_freq.items(), key=lambda kv: (-kv[1], kv[0])) if f >= 2][:8]
    vistos_primeiros = {n.split()[0].lower() for n in seqs}
    single_freq: dict[str, int] = {}
    for k, t in enumerate(limpos):
        if not (_eh_nome(t) and len(t) >= 3 and t.lower().strip(".'’") not in _STOP_NOME_PROPRIO):
            continue
        prev = textos[k - 1] if k else ""
        if k == 0 or prev[-1:] in ".?!":
            continue  # capitalizado de início de frase não prova nome próprio
        if t.lower() in vistos_primeiros:
            continue
        single_freq[t] = single_freq.get(t, 0) + 1
    singles = [n for n, f in sorted(single_freq.items(), key=lambda kv: (-kv[1], kv[0])) if f >= 4][:5]
    pessoas = [{"nome": n, "alias": [n, n.split()[0]]} for n in seqs] + [{"nome": n, "alias": [n]} for n in singles]
    pessoas = pessoas[:10]
    try:
        lex_path = Path(__file__).resolve().parents[1] / "edit" / "broll_lexico.json"
        lex = read_json(lex_path) if lex_path.is_file() else {}
    except Exception:
        lex = {}
    fala_lower = " ".join(textos).lower()
    eventos = sorted(lex.get("eventos") or []) if isinstance(lex.get("eventos"), dict) else [str(x) for x in (lex.get("eventos") or [])]
    broll_eventos = [e for e in eventos if e.lower() in fala_lower]
    doc = {
        "schema": "gatilhos/1",
        "campanha": c.name,
        "versao": 1,
        "origem": "rascunho_deterministico_transcricao",
        "busca": {"sufixo": "", "aliases": [p["nome"] for p in pessoas]},
        "pessoas": pessoas,
        "broll_eventos": broll_eventos,
        "stoplist": [str(x) for x in (lex.get("stop_capitalizadas") or [])],
        "nota": "rascunho deterministico (sem IA): confira pessoas/broll_eventos na transcricao antes de aprovar",
    }
    return _yaml.safe_dump(doc, allow_unicode=True, sort_keys=False) + "\n"


def _rascunho_ia(c: Campaign, episode: str) -> str:
    """Rascunho produzido por IA :free (fonts.yaml + REGRAS.md + transcrição).

    Exige OPENROUTER_API_KEY e catálogo em cache. Sem chave, falha com mensagem clara.
    """
    import yaml
    from core.llm_setup import make_client
    from core.prompt_store import load as load_prompt

    # Teto rígido de entrada: fontes/regras inteiros faziam o modelo de raciocínio gastar
    # milhares de tokens "pensando" para devolver ~33 linhas (240 s / 8,6k completion).
    fontes = (c.documento("fontes.yaml")).read_text(encoding="utf-8") if (c.documento("fontes.yaml")).exists() else ""
    regras = (c.documento("regras")).read_text(encoding="utf-8") if (c.documento("regras")).exists() else ""
    fontes, regras = fontes[:3000], regras[:3000]
    palavras = _carregar_transcricao_palavras(c, episode)
    trecho = " | ".join(f"{w.get('w','')}" for w in palavras[:200])

    client, _catalog, _key = make_client(c, session_limit=50, provider="nvidia")
    client.run_id = f"gatilhos-draft-{c.name}"
    prompt = load_prompt("fx_selector")  # reusa o esquema de saída JSON do seletor
    system = (
        "Você produz um RASCANHO de documentos/gatilhos.yaml (schema gatilhos/1) para a campanha. "
        "Use SÓ o que consta de fontes.yaml, REGRAS.md e da transcrição. Não invente termos. "
        "Responda direto, sem raciocínio nem explicações: SOMENTE o YAML do rascunho (no máximo 40 linhas)."
    )
    usuario = (
        f"# CAMPANHA: {c.name}\n# EPISÓDIO: {episode}\n"
        f"# FONTES.YAML\n{fontes}\n\n# REGRAS.MD\n{regras}\n\n# TRANSCRIÇÃO (primeiras 200 palavras)\n{trecho}\n\n"
        "Gere: schema, campanha, busca (sufixo + aliases), pessoas (nome + alias), "
        "broll_eventos (frases filmáveis citadas), stoplist (palavras abstratas a evitar), numeros.limiar_choque."
    )
    # reasoning="off" (NVIDIA: enable_thinking=False) + teto de 900: sem isso o modelo
    # esgotava o `max_tokens` pensando, o cliente dobrava até 64k (escalation) e o draft
    # de ~33 linhas custava 240 s. Vazio com raciocínio off vira erro rápido, sem escalation.
    # Para 0 requisições, use `gatilhos-draft --deterministico`.
    res = client.complete(model="nvidia/nemotron-3.5-lightning-30b-a3b", prompt_id="fx_selector",
                          prompt_sha1="", system=system, user=usuario,
                          params={"temperature": 0.2, "max_tokens": 900, "reasoning": "off"}, expect_json=False)
    return res.text


def _ultimo_run_gatilhos(c: Campaign) -> str:
    """Run mais recente (por mtime do rascunho) com gatilhos.rascunho.yaml, ou '' se nenhum."""
    runs = c.runs
    if not runs.is_dir():
        return ""
    cands = []
    for d in runs.iterdir():
        f = d / "gatilhos.rascunho.yaml"
        if d.is_dir() and f.is_file():
            cands.append((f.stat().st_mtime, d.name))
    return max(cands)[1] if cands else ""


def cmd_gatilhos_approve(a) -> None:
    """`clippia gatilhos-approve --campaign C [--run <id>] [--replace]` (--run vazio = mais recente)."""
    import yaml

    c = Campaign.find(a.campaign)
    a.run = a.run or _ultimo_run_gatilhos(c)
    if not a.run:
        raise SystemExit(f"nenhum rascunho em {c.runs}/*/gatilhos.rascunho.yaml (rode clippia gatilhos-draft --campaign {c.name})")
    run_dir = c.runs / a.run
    rascunho_path = run_dir / "gatilhos.rascunho.yaml"
    if not rascunho_path.exists():
        raise SystemExit(f"rascunho não encontrado: {rascunho_path} (rode clippia gatilhos-draft --campaign {c.name})")

    texto = rascunho_path.read_text(encoding="utf-8")
    try:
        dados = yaml.safe_load(texto)
    except Exception as e:
        raise SystemExit(f"rascunho não é YAML válido: {e}")

    erros = validar_gatilhos(dados or {}, campanha_esperada=c.name)
    if erros:
        for e in erros:
            print(f"  ERRO [{e['codigo']}] {e['msg']}")
        raise SystemExit(1)

    destino = c.documento("gatilhos.yaml")
    if destino.exists() and not a.replace:
        raise SystemExit(f"{destino} já existe; use --replace para sobrescrever")
    if destino.exists():
        write_text(run_dir / "gatilhos.anterior.yaml", destino.read_text(encoding="utf-8"))
    write_text(destino, texto)
    logevt.step("gatilhos-approve", campanha=c.name, run=a.run, arquivo=str(destino))
    print(f"gatilhos aprovados em {destino} (schema {SCHEMA_GATILHOS})")


def cmd_gatilhos_show(a) -> None:
    """`clippia gatilhos-show` — mostra documentos/gatilhos.yaml vigente."""
    c = Campaign.find(a.campaign)
    destino = c.documento("gatilhos.yaml")
    if not destino.exists():
        print(f"Sem documentos/gatilhos.yaml aprovado (fx_sem_gatilhos) na campanha {c.name}.")
        print(f"  Rode: clippia gatilhos-draft --campaign {c.name}")
        raise SystemExit(1)
    print(destino.read_text(encoding="utf-8"))


# ========================================================================================
# swarm-fx (F9): clip-ai-draft.json (ai_draft: true) + pré-voo --preflight-only.
# ========================================================================================

def _cliente_llm(c: Campaign, resposta_gravada: str):
    if resposta_gravada:
        return _ClienteFixo([resposta_gravada])
    from core.llm_setup import make_client
    client, _catalog, _key = make_client(c, session_limit=50, provider="nvidia")
    client.run_id = f"swarm-fx-{c.name}"
    return client


def _rodar_preflight(c: Campaign, spec_path: Path, recipe: str, clip_folder: Path, cid: str) -> dict:
    """`clippia render --spec ... --recipe ... --campaign ... --preflight-only` (sem render)."""
    cmd = ["clippia", "render", "--campaign", c.name, "--spec", str(spec_path), "--recipe", recipe,
           "--preflight-only"]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=600,
                       cwd=str(Path(__file__).resolve().parents[3]))
    lines = [x.strip() for x in (p.stdout or "").splitlines() if "pré-voo" in x]
    return {"rc": p.returncode,
            "erros": [x for x in lines if "pré-voo ERRO" in x],
            "avisos": [x for x in lines if "pré-voo AVISO" in x],
            "preflight_md": str(clip_folder / settings().naming.clipes["metadados"] / "preflight.md")}


def cmd_swarm_fx(a) -> None:
    """`clippia swarm-fx --campaign C --clip REF [--episode E] [--resposta-gravada R]`."""
    from datetime import datetime

    c = Campaign.find(a.campaign)
    episode = c.episode_id(a.episode)
    cr = parse_clip_ref(c.root, a.clip)
    clip_folder = clip_dir(c, cr.folder.name)
    cid = f"C{cr.number:02d}"
    metadados = settings().naming.clipes["metadados"]
    meta_dir = clip_folder / metadados

    spec_path = None
    for nome in ("clip-ai-draft.json", "clip.yaml", "clip.json"):
        p = meta_dir / nome
        if p.exists():
            spec_path = p
            break
    if spec_path is None:
        # procurar em versoes versionadas (_fontes/a/, _fontes/b/, ...)
        for vdir in sorted(meta_dir.iterdir()):
            if not vdir.is_dir():
                continue
            for nome in ("clip-ai-draft.json", "clip.yaml", "clip.json"):
                p = vdir / nome
                if p.exists():
                    spec_path = p
                    break
            if spec_path:
                break
    if spec_path is None:
        raise SystemExit(f"{cid}: não há clip.yaml/clip.json nem clip-ai-draft.json em {meta_dir}")

    from core.cliplayout import read_spec as _rs_fx
    spec = _rs_fx(spec_path) if spec_path.name != "clip-ai-draft.json" else read_json(spec_path)
    recipe = spec.get("recipe", "")

    gatilhos = carregar_gatilhos(c.documento("gatilhos.yaml"))
    if gatilhos is None:
        print(f"fx_sem_gatilhos: {c.name} sem documentos/gatilhos.yaml; rode clippia gatilhos-draft --campaign {c.name}")
        raise SystemExit(1)

    palavras = _carregar_transcricao_palavras(c, episode)
    candidatos = detect(palavras, gatilhos)

    # Índice compacto (≤ 6.000 chars, G6.5/G9.10) + unidades.
    from factories.effects.core.registry import Registry
    reg = Registry.discover()
    index_texto = _gerar_indice_texto(reg)
    unidades = {f"u{i:04d}": str(w.get("w", "")) for i, w in enumerate(palavras)}

    client = _cliente_llm(c, a.resposta_gravada)
    sel = Selecionador(registry=reg, index_texto=index_texto, client=client)
    resultado = sel.selecionar(candidatos, unidades, resposta_gravada=a.resposta_gravada)

    efeitos = [{"id": d["id"], "use": d["use"], "anchor": d["anchor"], "params": d["params"],
                "porque": d["porque"], "origem": "ia"} for d in resultado["escolhas"]]
    draft = {
        "schema": "clip-ai-draft/1",
        "ai_draft": True,
        "campanha": c.name,
        "clip": cid,
        "episodio": episode,
        "efeitos": efeitos,
        "candidatos": candidatos,
        "descartes": resultado["descartes"],
        "reparo": resultado["reparo"],
        "tokens_passo1": resultado["tokens_passo1"],
        "criado_em": datetime.now().isoformat(timespec="seconds"),
        "origem": "clippia swarm-fx",
    }
    out_path = artifact(clip_folder, cid, "", "clip-ai-draft.json")
    write_json(out_path, draft, indent=1)

    pf = _rodar_preflight(c, spec_path, recipe, clip_folder, cid)
    logevt.step("swarm-fx", campanha=c.name, clip=cid, efeitos=len(efeitos), preflight_rc=pf["rc"])
    print(f"clip-ai-draft.json gravado em {out_path} ({len(efeitos)} efeito(s), ai_draft=true)")
    print(f"pré-voo --preflight-only: rc={pf['rc']} erros={len(pf['erros'])} avisos={len(pf['avisos'])}")
    print(f"  -> {pf['preflight_md']}")
    if pf["rc"] != 0 or pf["erros"]:
        print("  AVISO: pré-voo reportou ERRO — render bloqueado até corrigir")
    return {"clip": cid, "efeitos": len(efeitos), "preflight": pf}


# ========================================================================================
# eval-effects (F9 / G9.6-G9.7): rótulos de clip-review/1 + conjunto cego.
# ========================================================================================

def _coletar_revisoes(c: Campaign) -> list[dict]:
    """Lê todos os review.json (clip-review/1) dos clipes da campanha."""
    revisoes = []
    from core.cliplayout import iter_clip_folders
    for cr in iter_clip_folders(c.root):
        metadados = settings().naming.clipes["metadados"]
        for vdir in sorted((cr.folder / metadados).iterdir()) if (cr.folder / metadados).exists() else []:
            if not vdir.is_dir():
                continue
            rp = vdir / "review.json"
            if rp.exists():
                try:
                    revisoes.append(read_json(rp))
                except Exception:
                    pass
            rp2 = cr.folder / metadados / "review.json"
            if rp2.exists() and rp2 != rp:
                try:
                    revisoes.append(read_json(rp2))
                except Exception:
                    pass
    return revisoes


def cmd_eval_effects(a) -> None:
    """`clippia eval-effects --campaign C [--episode E] [--conjunto-cego <jsonl>] [--modelo <id>:free --clipes N]`."""
    from datetime import datetime

    # F10: LLM :free vs linha de base (G10.1-G10.9) quando --modelo é informado.
    if getattr(a, "modelo", None):
        return cmd_eval(a)

    c = Campaign.find(a.campaign)
    revisoes = _coletar_revisoes(c)

    positivos = 0
    negativos_dificeis = 0
    falsos_negativos = 0
    escolhidos = 0
    aceitos = 0
    rejeitados_validacao = 0

    for rev in revisoes:
        efeitos = rev.get("efeitos") or {}
        for _fx, rot in efeitos.items():
            escolhidos += 1
            if rot.get("rotulo") == "aceito":
                aceitos += 1
                positivos += 1
            elif rot.get("rotulo") == "rejeitado":
                negativos_dificeis += 1
        for _falta in rev.get("faltou") or []:
            falsos_negativos += 1

    total = escolhidos or 1
    alucinacao_apos_validacao = round((escolhidos - aceitos) / total, 4) if escolhidos else 0.0
    # Alucinação pré-validação: detetores que não viraram efeito aceito (proxy).
    alucinacao_antes_validacao = round(falsos_negativos / total, 4) if total else 0.0

    doc = {
        "schema": "fx-eval/1",
        "campanha": c.name,
        "revisoes": len(revisoes),
        "escolhidos": escolhidos,
        "aceitos": aceitos,
        "rejeitados": negativos_dificeis,
        "faltou": falsos_negativos,
        "alucinacao_apos_validacao": alucinacao_apos_validacao,
        "alucinacao_antes_validacao": alucinacao_antes_validacao,
        "precisao": round(aceitos / total, 4),
        "criado_em": datetime.now().isoformat(timespec="seconds"),
        "origem": "clippia eval-effects",
    }
    run_dir = c.new_run_dir("fx-eval")
    write_json(run_dir / "fx_eval.json", doc, indent=1)
    logevt.step("eval-effects", campanha=c.name, revisoes=len(revisoes),
                aluc_apos=alucinacao_apos_validacao, aluc_antes=alucinacao_antes_validacao)
    print(f"eval-effects: {escolhidos} efeito(s) avaliado(s), {aceitos} aceito(s), {negativos_dificeis} rejeitado(s)")
    print(f"  alucinação após validação: {alucinacao_apos_validacao} (G9.6: deve ser 0)")
    print(f"  alucinação antes da validação: {alucinacao_antes_validacao} (G9.7: ≤ 5%)")
    print(f"  -> {run_dir / 'fx_eval.json'}")
    return doc


# ========================================================================================
# eval (F10 / G10.1-G10.9): LLM :free vs linha de base, métricas por campanha.
# ========================================================================================

def _efeitos_ia_por_clip(c, cid: str) -> tuple[list[str], dict | None]:
    """Lê efeitos do clip-ai-draft.json (rascunho IA) e do clip.json (final).

    Retorna (efeitos_rascunho, final_dict). Nunca escreve em bruto/.
    """
    from core.cliplayout import artifact, clip_dir
    metadados = settings().naming.clipes["metadados"]
    cr = parse_clip_ref(c.root, cid)
    clip_folder = clip_dir(c, cr.folder.name)
    base_meta = clip_folder / metadados
    draft: dict | None = None
    final: dict | None = None
    search_dirs = [base_meta]
    if base_meta.exists():
        search_dirs += sorted([v for v in base_meta.iterdir() if v.is_dir()])
    from core.cliplayout import spec_path as _sp_fx2, read_spec as _rs_fx2
    for sd in search_dirs:
        dp = sd / "clip-ai-draft.json"
        fp = _sp_fx2(sd)
        if draft is None and dp.exists():
            try:
                draft = read_json(dp)
            except Exception:
                draft = {}
        if final is None and fp.exists():
            try:
                final = _rs_fx2(fp)
            except Exception:
                final = None
        if draft is not None and final is not None:
            break
    efeitos = [e.get("use") for e in ((draft or {}).get("efeitos") or []) if e.get("use")] if draft else []
    return efeitos, final


def _candidatos_detetores_por_clip(c, episode: str) -> dict[str, list[dict]]:
    """Reconstrói candidatos dos detectores determinísticos por clip (linha de base).

    Lê a transcrição alinhada e os gatilhos da campanha. Sem IA — só triggers.detect.
    """
    gatilhos = carregar_gatilhos(c.documento("gatilhos.yaml"))
    if gatilhos is None:
        return {}
    palavras = _carregar_transcricao_palavras(c, episode)
    out: dict[str, list[dict]] = {}
    # Uma entrada por clip (usamos o número do clip como chave). A transcrição é
    # do episódio; se houver vários clips do mesmo episódio, reusamos os mesmos
    # candidatos (aproximação aceitável para o proxy de linha de base).
    for cr in iter_clip_folders(c.root):
        cid = f"C{cr.number:02d}"
        out[cid] = detect(palavras, gatilhos)
    return out


def cmd_eval(a) -> None:
    """`clippia effects eval --modelo <id>:free --clipes <n> --campaign C`."""
    from datetime import datetime

    modelo = (a.modelo or "").strip()
    if not modelo.endswith(":free"):
        raise SystemExit(f"--modelo deve ser um id :free (OpenRouter), veio {modelo!r}")

    c = Campaign.find(a.campaign)
    revisoes = _coletar_revisoes(c)
    rotulos = extrair_rotulos(revisoes)

    # Clipes a avaliar (ordem pelo número)
    clips_ordenados = sorted({r.clip for r in rotulos}, key=lambda x: int(x[1:]) if x[1:].isdigit() else 0)
    if a.clipes and a.clipes > 0:
        clips_ordenados = clips_ordenados[: a.clipes]
    rotulos = [r for r in rotulos if r.clip in clips_ordenados]

    # Efeitos da IA (rascunho) e finais por clip -> keep_rate (G10.8)
    pares_keep: list[tuple[dict, dict]] = []
    efeitos_ia_por_clip: dict[str, list[str]] = {}
    for cid in clips_ordenados:
        efeitos, final = _efeitos_ia_por_clip(c, cid)
        efeitos_ia_por_clip[cid] = efeitos
        # rascunho sintético para keep_rate: reusa os efeitos do rascunho como "rascunho"
        rascunho = {"efeitos": [{"use": u} for u in efeitos]}
        if final is not None:
            pares_keep.append((rascunho, final))

    # Rótulos + faltou por clip
    faltou_por_clip: dict[str, list[dict]] = {}
    for rev in revisoes:
        faltou_por_clip[rev.get("clip", "")] = rev.get("faltou") or []
    faltou_filtrado = {clip: faltou_por_clip.get(clip, []) for clip in clips_ordenados}

    # Métricas LLM (G10.2, G10.3, G10.5)
    m_llm = avaliar_com_faltou(rotulos, faltou_filtrado)

    # Métricas linha de base: só detectores determinísticos (G10.4)
    candidatos_por_clip = _candidatos_detetores_por_clip(c, a.episode)
    cand_filtrado = {clip: candidatos_por_clip.get(clip, []) for clip in clips_ordenados}
    m_base = avaliar_linha_base_com_candidatos(rotulos, cand_filtrado, faltou_filtrado)

    # Alucinação (proxy G9.6/G9.7) a partir dos rótulos existentes
    total = m_llm.total_escolhidos or 1
    aluc_apos = round((m_llm.total_escolhidos - m_llm.total_aceitos) / total, 4)
    aluc_antes = round(m_llm.total_faltou / total, 4)

    # Keep rate (G10.8)
    kr = keep_rate_multi(pares_keep) if pares_keep else 0.0

    # Sobreposição conjunto cego x exemplos de semantics (G10.6)
    sobreposicao = 0
    trechos_cego: list = []
    if a.conjunto_cego:
        trechos_cego = carregar_conjunto_cego(a.conjunto_cego)
    exemplos_semantica: list[dict] = []
    if a.exemplos_semantica:
        try:
            dados = json.loads(Path(a.exemplos_semantica).read_text(encoding="utf-8"))
            if isinstance(dados, dict):
                exemplos_semantica = dados.get("examples") or dados.get("semantics", {}).get("examples") or []
            elif isinstance(dados, list):
                exemplos_semantica = dados
        except Exception:
            exemplos_semantica = []
    sov = sobreposicao_cego_exemplos(trechos_cego, exemplos_semantica)
    sobreposicao = sov["n_sobrepostos"]

    doc = {
        "schema": "fx-eval/1",
        "campanha": c.name,
        "modelo": modelo,
        "n_clipes": len(clips_ordenados),
        "n_campanhas": 1,
        "por_campanha": {c.name: {
            "tp": m_llm.tp, "fp": m_llm.fp, "fn": m_llm.fn,
            "total_escolhidos": m_llm.total_escolhidos,
            "total_aceitos": m_llm.total_aceitos,
            "total_rejeitados": m_llm.total_rejeitados,
            "total_faltou": m_llm.total_faltou,
            "precisao": m_llm.precisao,
            "cobertura": m_llm.cobertura,
            "f1": m_llm.f1,
        }},
        "agregado": {
            "tp": m_llm.tp, "fp": m_llm.fp, "fn": m_llm.fn,
            "precisao": m_llm.precisao,
            "cobertura": m_llm.cobertura,
            "f1": m_llm.f1,
        },
        "linha_base": {
            "tp": m_base.tp, "fp": m_base.fp, "fn": m_base.fn,
            "precisao": m_base.precisao,
            "cobertura": m_base.cobertura,
            "f1": m_base.f1,
        },
        "delta_f1_llm_menos_base": round(m_llm.f1 - m_base.f1, 4),
        "alucinacao_apos_validacao": aluc_apos,
        "alucinacao_antes_validacao": aluc_antes,
        "keep_rate": kr,
        "preflight_erro_pct": 0.0,
        "sobreposicao_cego_exemplos": sobreposicao,
        "clipes": clips_ordenados,
        "criado_em": datetime.now().isoformat(timespec="seconds"),
        "origem": "clippia effects eval",
    }
    run_dir = c.new_run_dir("fx-eval")
    write_json(run_dir / "fx_eval.json", doc, indent=1)
    logevt.step("eval", campanha=c.name, modelo=modelo, n_clipes=len(clips_ordenados),
                f1_llm=m_llm.f1, f1_base=m_base.f1, delta=doc["delta_f1_llm_menos_base"],
                keep_rate=kr, sobreposicao=sobreposicao)
    print(f"eval: {len(clips_ordenados)} clip(s), modelo {modelo}")
    print(f"  LLM: precisao={m_llm.precisao} cobertura={m_llm.cobertura} f1={m_llm.f1}")
    print(f"  linha de base: precisao={m_base.precisao} cobertura={m_base.cobertura} f1={m_base.f1}")
    print(f"  delta F1 (LLM - base) = {doc['delta_f1_llm_menos_base']} (G10.4: >= +0.05)")
    print(f"  keep_rate = {kr} (G10.8: >= 0.60)")
    print(f"  sobreposicao cego x exemplos = {sobreposicao} (G10.6: deve ser 0)")
    print(f"  -> {run_dir / 'fx_eval.json'}")
    return doc
