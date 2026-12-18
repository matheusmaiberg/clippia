"""Variantes A/B de hook/1º segundo (clip-variants/1).

MVP (Fase 1): valida + expande defaults+delta e gera spec/preflight por variante
em slot de teste NÃO promovido (`_fontes/_tests/<variant-id>/`). Sem render, sem
promoção, sem mexer em receita/grafo de render.

Regra central: mesmo payoff; só 1º segundo/hook (e metadados de hipótese) mudam.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from core import jsonschema_lite as JL, log as logevt, yamlstrict
from core.cliplayout import campaign_root_of, move_mp4_to_cache, parse_clip_ref
from core.hashing import sha1_bytes, sha1_file
from core.paths import Campaign
from factories.edit.timeline import Timeline

SCHEMA_NAME = "clip-variants-1"
SCHEMA_TAG = "clip-variants/1"
_SEG_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*$")


@dataclass(frozen=True)
class ExpandedVariant:
    id: str
    goal: str
    hook: list[str]
    first_second: list[tuple[float, float]]
    payoff_segments: list[tuple[float, float]]
    segments: list[tuple[float, float]]  # first_second + payoff_segments
    title: str
    caption: str
    notes: str


def _schema() -> dict:
    from .validar import _schema as _load
    return _load(SCHEMA_NAME)


def load(path: Path) -> dict:
    try:
        data = yamlstrict.load_file(path)
    except yamlstrict.StrictYamlError as e:
        raise SystemExit(str(e)) from e
    if not isinstance(data, dict):
        raise SystemExit(f"{path}: $: variants precisa ser um objeto, veio {type(data).__name__}")
    return data


def _err(path: str, msg: str) -> dict:
    return {"nivel": "ERRO", "codigo": "variants_invalido", "caminho": path, "msg": msg}


def _warn(path: str, codigo: str, msg: str) -> dict:
    return {"nivel": "AVISO", "codigo": codigo, "caminho": path, "msg": msg}


def _parse_segments(raw: object, caminho: str) -> list[tuple[float, float]]:
    """Parseia lista de 'inicio-fim' (s). Valida formato, intervalo e não-sobreposição."""
    if not isinstance(raw, list):
        raise ValueError(f"{caminho}: precisa ser lista de segmentos 'inicio-fim', veio {type(raw).__name__}")
    out: list[tuple[float, float]] = []
    for i, item in enumerate(raw):
        if not isinstance(item, str):
            raise ValueError(f"{caminho}[{i}]: segmento precisa ser string 'inicio-fim', veio {type(item).__name__}")
        m = _SEG_RE.match(item)
        if not m:
            raise ValueError(f"{caminho}[{i}]: segmento inválido {item!r} (use 'inicio-fim' em segundos)")
        a, b = float(m.group(1)), float(m.group(2))
        if not (a >= 0.0 and b > a):
            raise ValueError(f"{caminho}[{i}]: segmento inválido {item!r} (exige inicio >= 0 e fim > inicio)")
        out.append((round(a, 3), round(b, 3)))
    for i in range(1, len(out)):
        if out[i][0] < out[i - 1][1] - 0.001:
            raise ValueError(
                f"{caminho}[{i}]: sobrepõe o segmento anterior ({_fmt_seg(out[i-1])} vs {_fmt_seg(out[i])})"
            )
    return out


def _fmt_seg(seg: tuple[float, float]) -> str:
    a, b = seg

    def _n(x: float) -> str:
        s = f"{x:.3f}".rstrip("0").rstrip(".")
        return s or "0"

    return f"{_n(a)}-{_n(b)}"


def _final_to_source(tl: Timeline, t_final: float) -> float | None:
    t_pre = t_final * tl.speed
    for (a, b), off in zip(tl.segments, tl.offsets):
        dur = b - a
        if -1e-6 <= t_pre - off <= dur + 1e-6:
            src = a + max(0.0, min(dur, t_pre - off))
            return max(a, min(b, src))
    return None


def _same_payoff_segment(src0: float, src1: float, payoff_segments: list[tuple[float, float]], eps: float = 0.05) -> bool:
    return any(a - eps <= src0 and src1 <= b + eps for a, b in payoff_segments)


def validate(doc: dict, *, path: str = "$") -> list[dict]:
    """Valida schema + semântica de clip-variants/1. Retorna achados (ERRO/AVISO)."""
    out = JL.validate(doc, _schema(), path=path, unknown_level="ERRO")
    if not isinstance(doc, dict):
        return out

    # IDs únicos
    seen: set[str] = set()
    for i, v in enumerate(doc.get("variants") or []):
        if not isinstance(v, dict):
            continue
        vid = str(v.get("id", ""))
        if vid in seen:
            out.append(_err(f"{path}.variants[{i}].id", f"{path}.variants[{i}].id: id duplicado {vid!r}"))
        seen.add(vid)

    clip_id = str(doc.get("clip_id") or "")
    if clip_id and not re.fullmatch(r"C\d+", clip_id):
        out.append(_err(f"{path}.clip_id", f"{path}.clip_id: use formato C## (ex.: C009), veio {clip_id!r}"))

    winner = doc.get("winner")
    if isinstance(winner, str) and winner and winner not in seen:
        out.append(_err(f"{path}.winner", f"{path}.winner: {winner!r} não existe em variants[].id"))

    defaults = doc.get("defaults") if isinstance(doc.get("defaults"), dict) else {}
    payoff_raw = defaults.get("payoff_segments")
    payoff: list[tuple[float, float]] = []
    if isinstance(payoff_raw, list):
        try:
            payoff = _parse_segments(payoff_raw, f"{path}.defaults.payoff_segments")
        except ValueError as e:
            out.append(_err(f"{path}.defaults.payoff_segments", str(e)))
        if len(payoff_raw) == 0:
            out.append(_err(f"{path}.defaults.payoff_segments", f"{path}.defaults.payoff_segments: precisa de >= 1 segmento"))

    for i, v in enumerate(doc.get("variants") or []):
        if not isinstance(v, dict):
            continue
        base = f"{path}.variants[{i}]"
        # variante não pode declarar payoff_segments/segments próprios (regra MVP / delta mínimo)
        if "payoff_segments" in v:
            out.append(_err(f"{base}.payoff_segments", f"{base}.payoff_segments: variante não pode ter payoff_segments (payoff é só em defaults)"))
        if "segments" in v:
            out.append(_err(f"{base}.segments", f"{base}.segments: use first_second (delta) + defaults.payoff_segments; não declare segments completo na variante"))

        fs_raw = v.get("first_second")
        first_second: list[tuple[float, float]] = []
        if isinstance(fs_raw, list):
            try:
                first_second = _parse_segments(fs_raw, f"{base}.first_second")
            except ValueError as e:
                out.append(_err(f"{base}.first_second", str(e)))

        for j, h in enumerate(v.get("hook") or []):
            if isinstance(h, str) and not h.strip():
                out.append(_err(f"{base}.hook[{j}]", f"{base}.hook[{j}]: hook não pode ser vazio"))

        if first_second:
            total_fs = sum(b - a for a, b in first_second)
            if total_fs > 3.5:
                out.append(_warn(f"{base}.first_second", "first_second_longo",
                                 f"{base}.first_second: abertura com {total_fs:.2f}s (> 3.5s alvo do 1º segundo); revise se o hook carrega rápido"))
            if payoff and first_second[0][0] >= payoff[-1][1] - 0.001:
                out.append(_warn(f"{base}.first_second", "first_second_apos_payoff",
                                 f"{base}.first_second: abertura começa depois do fim do payoff ({_fmt_seg(first_second[0])} >= {_fmt_seg(payoff[-1])}); esperado antes do payoff"))
            for fs in first_second:
                for ps in payoff:
                    if fs[0] < ps[1] - 0.001 and ps[0] < fs[1] - 0.001:
                        out.append(_err(f"{base}.first_second", f"{base}.first_second: sobrepõe payoff ({_fmt_seg(fs)} vs {_fmt_seg(ps)})"))

        for k in v.keys():
            if k not in {"id", "goal", "hook", "first_second", "notes"}:
                if k in {"payoff_segments", "segments"}:
                    continue  # já reportado com mensagem específica acima
                out.append(_err(f"{base}.{k}", f"{base}.{k}: campo não permitido na variante MVP (delta só: hook, first_second, goal, notes)"))
    return out


def validate_strict(doc: dict, *, path: str = "$", source: str = "variants.yaml") -> list[dict]:
    achados = validate(doc, path=path)
    erros = [f for f in achados if f.get("nivel") == "ERRO"]
    if erros:
        msgs = "; ".join(f"{source}:{f.get('caminho', '$')}: {f.get('msg', '')}" for f in erros)
        raise SystemExit(f"variants inválido ({SCHEMA_TAG}): {msgs}")
    return achados


def expand(doc: dict) -> list[ExpandedVariant]:
    """Expansão determinística: segments = first_second + payoff_segments."""
    defaults = doc["defaults"]
    payoff = _parse_segments(defaults["payoff_segments"], "$.defaults.payoff_segments")
    title = str(defaults.get("title") or "")
    caption = str(defaults.get("caption") or "")
    out: list[ExpandedVariant] = []
    for v in doc["variants"]:
        first_second = _parse_segments(v["first_second"], f"$.variants[{v['id']}].first_second")
        segments = list(first_second) + list(payoff)
        out.append(ExpandedVariant(
            id=str(v["id"]),
            goal=str(v.get("goal") or ""),
            hook=[str(h) for h in v.get("hook") or []],
            first_second=first_second,
            payoff_segments=list(payoff),
            segments=segments,
            title=title,
            caption=caption,
            notes=str(v.get("notes") or ""),
        ))
    return out


def remap_brolls_conservador(spec_novo: dict, spec_antigo: dict | None, payoff_segments: list[tuple[float, float]], speed: float) -> tuple[list[dict], list[dict]]:
    """Filtra brolls herdados: mantém só os que mapeiam INTEIRAMENTE para UM segmento de payoff e remapeia timestamps.

    Regra conservadora (MVP, PRD clip-variants): abertura não herdada cegamente;
    broll do payoff herdado só quando o mapeamento origem->timeline nova é confiável.
    B-roll que cruza fronteira abertura/payoff, cruza gap entre segmentos de payoff,
    ou não pode ser mapeado com confiança é descartado.
    """
    brolls = list(spec_novo.get("broll") or [])
    if not brolls:
        return [], []
    avisos: list[dict] = []
    if spec_antigo is None:
        for b in brolls:
            avisos.append({"nivel": "AVISO", "codigo": "broll_variante_drop",
                           "t": 0.0, "msg": f"B-roll herdado removido da variante (sem spec antigo para remapear): {b.get('file', '?')} @ {b.get('start')}-{b.get('end')}"})
        return [], avisos

    old_segs = [tuple(map(float, s)) for s in (spec_antigo.get("segments") or []) if isinstance(s, (list, tuple)) and len(s) >= 2]
    new_segs = [tuple(map(float, s)) for s in (spec_novo.get("segments") or []) if isinstance(s, (list, tuple)) and len(s) >= 2]
    if not old_segs or not new_segs:
        for b in brolls:
            avisos.append({"nivel": "AVISO", "codigo": "broll_variante_drop",
                           "t": 0.0, "msg": f"B-roll herdado removido da variante (segments ausentes para remapear): {b.get('file', '?')}"})
        return [], avisos

    tl_old = Timeline(old_segs, speed)
    tl_new = Timeline(new_segs, speed)
    mantidos: list[dict] = []
    for b in brolls:
        if not isinstance(b, dict):
            continue
        try:
            s0 = float(b.get("start", 0))
            s1 = float(b.get("end", 0))
        except Exception:
            avisos.append({"nivel": "AVISO", "codigo": "broll_variante_drop",
                           "t": 0.0, "msg": f"B-roll herdado removido da variante (start/end inválido): {b!r}"})
            continue
        src0 = _final_to_source(tl_old, s0)
        src1 = _final_to_source(tl_old, s1)
        if src0 is None or src1 is None or src1 <= src0:
            avisos.append({"nivel": "AVISO", "codigo": "broll_variante_drop",
                           "t": 0.0, "msg": f"B-roll herdado removido da variante (não mapeou para origem): {b.get('file', '?')} @ {s0}-{s1}"})
            continue
        if not _same_payoff_segment(src0, src1, payoff_segments):
            avisos.append({"nivel": "AVISO", "codigo": "broll_variante_abertura_drop",
                           "t": 0.0, "msg": f"B-roll da abertura/fora do payoff não herdado na variante (regra conservadora): {b.get('file', '?')} origem {src0:.2f}-{src1:.2f}s"})
            continue
        n0 = tl_new.to_final(src0)
        n1 = tl_new.to_final(src1)
        if n0 is None or n1 is None or n1 <= n0:
            avisos.append({"nivel": "AVISO", "codigo": "broll_variante_drop",
                           "t": 0.0, "msg": f"B-roll do payoff não remapeado para a timeline da variante (descartado): {b.get('file', '?')} origem {src0:.2f}-{src1:.2f}s"})
            continue
        nb = dict(b)
        nb["start"] = round(n0, 4)
        nb["end"] = round(n1, 4)
        mantidos.append(nb)
    mantidos.sort(key=lambda x: (float(x.get("start", 0)), float(x.get("end", 0))))
    return mantidos, avisos


def _find_existing_spec_com_broll(clip_folder: Path) -> dict | None:
    from core.cliplayout import read_spec, spec_path
    if not clip_folder.is_dir():
        return None
    fontes = clip_folder / "_fontes"
    for vdir in sorted(fontes.glob("*")) if fontes.is_dir() else []:
        if not vdir.is_dir() or vdir.name == "_tests":
            continue
        sp = spec_path(vdir)
        if sp.is_file():
            try:
                spec = read_spec(sp)
            except Exception:
                continue
            if spec.get("broll"):
                return spec
    for cand in [fontes / "clip.json"] + sorted(clip_folder.glob("*.clip.json")):
        if cand.is_file():
            try:
                spec = read_spec(cand)
            except Exception:
                continue
            if spec.get("broll"):
                return spec
    return None


def _slot_dir(clip_folder: Path, variant_id: str) -> Path:
    # Slot de teste NÃO promovido. Fica sob _fontes/_tests/<id>/ (PRD).
    # Não colocar spec/saida/recipe diretamente em _fontes/_tests/.
    from core.settings import load as _settings
    meta = _settings().naming.clipes["metadados"]
    safe = str(variant_id).strip()
    if not safe or safe in {".", ".."} or "/" in safe or "\\" in safe:
        raise SystemExit(f"id de variante inválido para slot: {variant_id!r}")
    reservado = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
    if safe.lower() in reservado:
        raise SystemExit(f"id de variante inválido para slot (nome reservado): {variant_id!r}")
    return clip_folder / meta / "_tests" / safe


def _cache_slot_mp4s(slot: Path, campaign_root: Path) -> list[dict]:
    """Antes de sobrescrever slot de teste, move MP4s existentes para cache por sha1 (sem apagar versão entregue)."""
    moved: list[dict] = []
    if not slot.is_dir():
        return moved
    for mp4 in sorted(slot.glob("*.mp4")):
        sha1, cache_rel = move_mp4_to_cache(mp4, campaign_root)
        moved.append({"mp4": mp4.name, "sha1": sha1, "cache": cache_rel})
    return moved


def _write_spec(slot: Path, spec: dict) -> Path:
    dst = slot / "clip.yaml"
    yamlstrict.write_canonical(dst, spec)
    return dst


def _spec_sha1(spec: dict) -> str:
    from core.yamlstrict import canonical_bytes
    return sha1_bytes(canonical_bytes(spec))


def _build_args(c: Campaign, doc: dict, ev: ExpandedVariant):
    return SimpleNamespace(
        episode=doc["episode"],
        recipe=doc["recipe"],
        segs=",".join(_fmt_seg(s) for s in ev.segments),
        units="",
        moment="",
        run="",
        no_camera=False,
        no_snap=False,
        say=[],
        hook="|".join(ev.hook),
        title=ev.title,
        id=doc["clip_id"],
        name=doc["name"],
        version=ev.id,
        cards="",
        cta="",
        # preroll defaults (sem preroll)
        preroll_video="",
        preroll_voice="",
        preroll_dur=3.0,
        preroll_start=0.0,
        preroll_volume=1.0,
        preroll_says="",
        preroll_guest="",
        preroll_topic="",
        preroll_voice_ia=True,
    )


def _run_preflight(c: Campaign, spec: dict, recipe: dict, words: list[dict], clip_folder: Path, slot: Path) -> dict:
    """Roda preflight no slot e captura o resultado sem matar o lote."""
    from factories.edit.helpers import _preflight
    from core.policy import FilePolicy
    # strict=True: exit code 1 quando há ERROs no preflight (o .md já foi gravado).
    # O lote não é abortado; o status fica no trace para o operador ler o preflight.md.
    a = SimpleNamespace(preflight_only=True, strict=True, ignore_preflight=False, ignore_broll=False)
    policy = FilePolicy().load(c)
    broll_md = None
    cand = slot / "broll.md"
    if cand.is_file():
        broll_md = cand
    try:
        _preflight(c, spec, recipe, words, clip_folder, a, policy=policy, broll_md=broll_md, spec_dir=slot)
        return {"status": "ok", "exit_code": 0, "msg": ""}
    except SystemExit as e:
        code = e.code
        if code is None:
            code = 0
        if isinstance(code, int):
            return {"status": "ok" if code == 0 else "erros_preflight", "exit_code": code, "msg": ""}
        return {"status": "erro", "exit_code": 1, "msg": str(code)}
    except Exception as e:
        return {"status": "erro", "exit_code": 1, "msg": f"{type(e).__name__}: {e}"}


def _resolve_clip_folder(c: Campaign, clip_id: str) -> Path:
    ref = parse_clip_ref(c.root, clip_id)
    folder = ref.folder
    if not folder.is_dir():
        raise SystemExit(f"pasta do clipe não encontrada: {folder} (clip_id={clip_id})")
    return folder


def gerar_specs_preflight(c: Campaign, doc: dict, variants_path: Path, *, clip_folder: Path | None = None) -> dict:
    """Valida, expande e gera spec+preflight por variante em slot de teste (_fontes/_tests/<id>/).

    Não renderiza. Não promove. Não sobrescreve versão entregue.
    """
    from factories.edit.montar import montar_spec

    achados = validate_strict(doc, source=str(variants_path))
    avisos = [f for f in achados if f.get("nivel") == "AVISO"]

    doc_camp = str(doc.get("campaign") or "").strip().lower()
    camp_name = c.name.strip().lower()
    # aceita nome curto (canônico, como spec guarda) ou alias/sufixo que termina no nome
    if doc_camp != camp_name and not doc_camp.endswith("/" + camp_name):
        raise SystemExit(f"campaign do variants ({doc.get('campaign')!r}) não bate com a campanha resolvida ({c.name!r})")

    # Episódio precisa resolver (respeita regra de 2+ lives)
    ep = c.episode_id(str(doc.get("episode") or ""))

    clip_id = str(doc["clip_id"])
    if clip_folder is None:
        clip_folder = _resolve_clip_folder(c, clip_id)
    if not clip_folder.is_dir():
        raise SystemExit(f"pasta do clipe não encontrada: {clip_folder} (clip_id={clip_id})")
    from core.cliplayout import layout_of
    if layout_of(clip_folder) == "legado":
        raise SystemExit(f"clip {clip_id} está em layout legado ({clip_folder.name}): slot de teste de variantes requer layout novo (NNN Título). Migre o clipe antes.")
    if layout_of(clip_folder) != "novo":
        raise SystemExit(f"clip {clip_id} não está em layout novo reconhecido ({clip_folder}): slot de teste de variantes requer layout novo")

    # Garante que o clip_id do doc resolve para a mesma pasta.
    resolved = parse_clip_ref(c.root, clip_id)
    if resolved.folder.resolve() != clip_folder.resolve():
        raise SystemExit(f"clip_id do variants ({clip_id}) resolveu para pasta diferente do alvo: {resolved.folder} != {clip_folder}")

    camp_root = campaign_root_of(clip_folder)
    expanded = expand(doc)
    payoff_segments = expanded[0].payoff_segments if expanded else []
    old_spec_broll = _find_existing_spec_com_broll(clip_folder)

    resultados = []
    for ev in expanded:
        slot = _slot_dir(clip_folder, ev.id)
        a = _build_args(c, {**doc, "episode": ep}, ev)
        mp4_cache: list[dict] = []
        try:
            spec, recipe, words, warns = montar_spec(c, a, momento=None)
            # Regra conservadora de B-roll (PRD): abertura não herdada cegamente; payoff herdado só com remapeamento confiável.
            brolls_filtrados, broll_avisos = remap_brolls_conservador(spec, old_spec_broll, ev.payoff_segments, float(recipe.get("speed", 1.0) or 1.0))
            if spec.get("broll"):
                if brolls_filtrados:
                    spec["broll"] = brolls_filtrados
                else:
                    spec.pop("broll", None)
            warns = list(warns) + [x["msg"] for x in broll_avisos]
            if doc.get("moment") and not spec.get("moment_id"):
                spec["moment_id"] = str(doc["moment"])
            from factories.edit.helpers import validar_spec_estrito
            validar_spec_estrito(spec)

            slot.mkdir(parents=True, exist_ok=True)
            mp4_cache = _cache_slot_mp4s(slot, camp_root)

            # Rastreio (não entra no spec: clip/1 é estrito)
            spec_sha = _spec_sha1(spec)
            spec_path = _write_spec(slot, spec)

            preflight = _run_preflight(c, spec, recipe, words, clip_folder, slot)
            preflight_path = slot / "preflight.md"
        except Exception as e:
            msg = str(e) if isinstance(e, SystemExit) else f"{type(e).__name__}: {e}"
            resultados.append({
                "id": ev.id,
                "goal": ev.goal,
                "hook": ev.hook,
                "first_second": [_fmt_seg(s) for s in ev.first_second],
                "payoff_segments": [_fmt_seg(s) for s in ev.payoff_segments],
                "segments": [_fmt_seg(s) for s in ev.segments],
                "title": ev.title,
                "caption": ev.caption,
                "notes": ev.notes,
                "slot": str(slot),
                "spec_path": "",
                "spec_sha1": "",
                "preflight_path": "",
                "preflight": {"status": "erro", "exit_code": 1, "msg": msg},
                "mp4_cache": mp4_cache,
                "broll_avisos": [],
                "montar_avisos": [],
                "erro": msg,
            })
            continue

        resultados.append({
            "id": ev.id,
            "goal": ev.goal,
            "hook": ev.hook,
            "first_second": [_fmt_seg(s) for s in ev.first_second],
            "payoff_segments": [_fmt_seg(s) for s in ev.payoff_segments],
            "segments": [_fmt_seg(s) for s in ev.segments],
            "title": ev.title,
            "caption": ev.caption,
            "notes": ev.notes,
            "slot": str(slot),
            "spec_path": str(spec_path),
            "spec_sha1": spec_sha,
            "preflight_path": str(preflight_path),
            "preflight": preflight,
            "mp4_cache": mp4_cache,
            "broll_avisos": [x["msg"] for x in broll_avisos],
            "montar_avisos": [str(w) for w in warns],
        })

    trace = {
        "schema": "clip-variants-trace/1",
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
        "variants_file": str(variants_path),
        "variants_sha1": sha1_file(variants_path) if Path(variants_path).is_file() else "",
        "campaign": c.name,
        "episode": ep,
        "clip_id": clip_id,
        "clip_folder": str(clip_folder),
        "recipe": str(doc.get("recipe") or ""),
        "moment": str(doc.get("moment") or ""),
        "defaults": {
            "title": str(doc.get("defaults", {}).get("title") or ""),
            "caption": str(doc.get("defaults", {}).get("caption") or ""),
            "payoff_segments": [_fmt_seg(s) for s in payoff_segments],
        },
        "regra": "mesmo payoff; delta só hook+first_second; slots de teste não promovidos",
        "resultados": resultados,
        "avisos": [f.get("msg", "") for f in avisos],
    }

    from core.settings import load as _settings
    from core.atomicio import write_json
    meta = _settings().naming.clipes["metadados"]
    trace_path = clip_folder / meta / "_tests" / "trace.json"
    # sobrescrita do trace é ok (é derivado do lote); não é versão entregue.
    write_json(trace_path, trace, indent=2)
    trace["trace_path"] = str(trace_path)
    return trace
