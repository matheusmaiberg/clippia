"""Entry point `clippia effects <subcomando>` — delega para módulos core da biblioteca de efeitos."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from core import log as logevt
from core.atomicio import read_json
from core.paths import Campaign
from core.cliplayout import scan_clips

APP_ROOT = Path(__file__).resolve().parents[3]

# Sons sintetizados conhecidos (sfx_bus.LIB) — lista espelhada no build do sfx.cue.
# Mantida aqui para que o cli da effects nao precise importar factories.effects.lib (GG3: effects so importa core).
SFX_SYNTH_NAMES = {
    "thud", "pop", "slot_tick", "type_key", "tape_rip", "paper_slide",
    "marker", "flutter", "whoosh_curto", "whoosh_longo",
}


def _load_registry():
    from .core.registry import Registry
    return Registry.discover()


def cmd_list(a) -> None:
    """Lista todos os efeitos descobertos (id@major)."""
    reg = _load_registry()
    for eid in sorted(reg.effects.keys()):
        eff = reg.effects[eid]
        print(f"{eid:30} slot={eff.slot:8} domain={eff.domain:6} params={len(eff.params)}")


def cmd_show(a) -> None:
    """Mostra o effect.json resolvido de um efeito (id@major)."""
    reg = _load_registry()
    eff = reg.get(a.id)
    if not eff:
        raise SystemExit(f"efeito {a.id!r} não encontrado")
    print(json.dumps(eff.to_dict(), ensure_ascii=False, indent=1))


def cmd_validate_effect(a) -> None:
    """Valida todos os effect.json contra o schema effect/1."""
    reg = _load_registry()
    ok = 0
    errs = []
    for eid, eff in reg.effects.items():
        for f in eff.validation_findings:
            if f["nivel"] == "ERRO":
                errs.append(f"{eid}: {f['msg']}")
            else:
                print(f"  AVISO {eid}: {f['msg']}")
        ok += 1
    print(f"validate: {ok} efeito(s), {len(errs)} ERRO")
    for e in errs:
        print(f"  ERRO {e}")
    if errs:
        raise SystemExit(1)


def cmd_index(a) -> None:
    """Exporta índice JSON dos efeitos (para consumo externo)."""
    reg = _load_registry()
    out = {eid: {"slot": eff.slot, "domain": eff.domain, "params": list(eff.params.keys()), "version": eff.version} for eid, eff in reg.effects.items()}
    if a.output:
        Path(a.output).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        print(json.dumps(out, ensure_ascii=False, indent=1))


def cmd_explain_order(a) -> None:
    """Explica a ordem dos slots (video + audio) conforme slots.json ↔ graph.py."""
    from .core.slots import SlotMap
    sm = SlotMap.load()
    print("=== VIDEO ===")
    for s in sm.video_slots():
        hosts = ", ".join(s.hosts) if s.hosts else "(nenhum)"
        agg = f" aggregator={s.aggregator}" if s.aggregator else ""
        req = " requires_layout" if s.requires_layout else ""
        print(f"  {s.chain_rank:3d} | {s.id:20} | input_rank={s.input_rank} | domain={s.domain:6} | cardinality={s.cardinality} | owner={s.owner}{agg}{req} | hosts=[{hosts}]")
        if s.nota:
            print(f"       NOTE: {s.nota}")
    print("\n=== AUDIO ===")
    for s in sm.audio_slots():
        hosts = ", ".join(s.hosts) if s.hosts else "(nenhum)"
        agg = f" aggregator={s.aggregator}" if s.aggregator else ""
        req = " requires_layout" if s.requires_layout else ""
        print(f"  {s.chain_rank:3d} | {s.id:20} | input_rank={s.input_rank} | domain={s.domain:6} | cardinality={s.cardinality} | owner={s.owner}{agg}{req} | hosts=[{hosts}]")
        if s.nota:
            print(f"       NOTE: {s.nota}")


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
    print(json.dumps({
        "filters": out.filters,
        "inputs": out.inputs,
        "out_label": out.out,
        "exprs": out.exprs,
        "events": out.events,
        "findings": out.findings,
    }, ensure_ascii=False, indent=1))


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


def cmd_validate(a) -> None:
    """`clippia effects validate [--sounds --scan-clips --campaign C]`."""
    if getattr(a, "sounds", False) and getattr(a, "scan_clips", False):
        _cmd_validate_sounds(a.campaign)
        return
    cmd_validate_effect(a)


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

    sp = sub.add_parser("validate-effect", help="valida todos os effect.json contra schema")
    sp.set_defaults(fn=cmd_validate_effect)

    sp = sub.add_parser("index", help="exporta índice JSON dos efeitos")
    sp.set_defaults(fn=cmd_index)
    sp.add_argument("--output", default="", help="arquivo de saída (padrão: stdout)")

    sp = sub.add_parser("explain-order", help="explica ordem dos slots (video + audio)")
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