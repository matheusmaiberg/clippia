"""Entry point `clippia effects <subcomando>` — delega para módulos core da biblioteca de efeitos."""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

from core import log as logevt
from core.atomicio import read_json, write_text
from core.paths import Campaign
from core.cliplayout import scan_clips
from core.schemas import check_schema

APP_ROOT = Path(__file__).resolve().parents[3]

EFFECTS_LIB = APP_ROOT / "app" / "factories" / "effects" / "lib"
INDEX_PATH = APP_ROOT / "app" / "factories" / "effects" / "index.compact.txt"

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
    """Gera o índice compacto para LLM (uma linha por efeito)."""
    linhas: list[str] = []
    linhas.append("# Índice de efeitos para LLM (effect/1) — gerado por `clippia effects index`.")
    linhas.append("# Formato: id@major | slot | domain | kind | ai_selectable | resumo (≤ 60 chars)")
    for eid in sorted(reg.effects.keys()):
        eff = reg.effects[eid]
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
        reg = _load_registry()
        sm = SlotMap.load()
        # Ler o recipe.json diretamente (core.atomicio, permitido: effects so importa core).
        # Sem aplicar extends/presets (simplificacao do explain-order).
        recipe_path = APP_ROOT / "app" / "factories" / "edit" / "recipes" / a.recipe / "recipe.json"
        try:
            r = read_json(recipe_path)
        except Exception:
            print(f"receita {a.recipe!r} nao encontrada em {recipe_path}")
            return {"receita": a.recipe, "erro": "nao encontrada"}
        efeitos = r.get("effects") or []
        print(f"=== Pilha de efeitos da receita {a.recipe} ===")
        total_overlays = 0
        for fx in efeitos:
            use = fx.get("use")
            if not use:
                continue
            eff = reg.get(use)
            if not eff:
                print(f"  (efeito nao encontrado no registry: {use})")
                continue
            slot_obj = sm.get(eff.slot) if eff.slot else None
            chain = slot_obj.chain_rank if slot_obj else "-"
            cost = (eff.to_dict().get("cost") or {})
            overlays = int(cost.get("extra_overlays") or 0)
            total_overlays += overlays
            print(f"  chain_rank={chain:>3} | {use:38} | slot={eff.slot or '-'} | domain={eff.domain or '-'} | kind={eff.kind} | extra_overlays={overlays}")
        print(f"\nCusto somado de overlays (extra_overlays): {total_overlays}")
        if total_overlays > 3:
            print("  AVISO: mais de 3 overlays simultaneos (custo elevado de render)")
        return {"receita": a.recipe, "total_overlays": total_overlays,
                "aviso": total_overlays > 3}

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
        recipe_paths: list[Path] = []
        fontes = cr.folder / "_fontes"
        if fontes.is_dir():
            # Layout novo: _fontes/<v>/recipe.json
            for vdir in sorted(fontes.iterdir()):
                if vdir.is_dir():
                    rp = vdir / "recipe.json"
                    if rp.exists():
                        recipe_paths.append(rp)
            # Legado: _fontes/recipe.json e <rn>.recipe.json
            rp = fontes / "recipe.json"
            if rp.exists():
                recipe_paths.append(rp)
            for rp in fontes.glob("*.recipe.json"):
                recipe_paths.append(rp)
        seen: set[Path] = set()
        recipe_paths = [p for p in recipe_paths if not (p in seen or seen.add(p))]

        tem_som = False
        for rp in recipe_paths:
            try:
                recipe = read_json(rp)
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


def cmd_validate(a) -> None:
    """`clippia effects validate [--sounds --scan-clips --campaign C]`."""
    if getattr(a, "sounds", False) and getattr(a, "scan_clips", False):
        _cmd_validate_sounds(a.campaign)
        return
    cmd_validate_effect(a)
