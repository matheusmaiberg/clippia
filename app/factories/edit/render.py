"""clip.json + receita -> <receita>-<v>.mp4 na pasta do clipe; intermediários na pasta de metadados configurada.

Layout da pasta do clipe (raiz só com o que vai para fora):
    <clipe>/<receita>-<v>.mp4               (um MP4 promovido por receita: dá para renderizar várias receitas do mesmo clipe)
    <clipe>/_fontes/<v>/clip.json          conteúdo (compartilhado entre receitas)
    <clipe>/_fontes/<v>/<receita>.recipe.json  cópia da receita usada (reprodutível mesmo se a receita mudar depois)
    <clipe>/_fontes/<v>/<receita>.ass  <receita>.filter.txt
    <clipe>/_fontes/<v>/loudnorm.json, loudnorm.measured.json, track.json, saida.json,
                               preflight.md, review.json, score.json
    <clipe>/post.md  -> um por clipe (não por versão), só o pacote SEO
Nunca escreve na pasta bruto/.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

import json
import re
import shutil
import subprocess
import time
from pathlib import Path

from core import log as logevt, sources
from core.atomicio import read_json, write_json, write_text
from core.naming import output_stem
from core.paths import Campaign
from core.policy import FilePolicy
from core.settings import load as settings

from . import advanced, captions, cards as cards_mod, compliance, contact_sheet as contact_mod, graph, post, post_io, recipe as recipe_mod, resolve, scorecard, sfx_bus, title_overlay
from .timeline import Timeline
from .broll_resolve import resolve_broll_file, resolver as _resolver_broll, spec_efetivo as _spec_efetivo_broll  # noqa: F401  (migrado p/ broll_resolve no PRD-3; re-export p/ chamadores legados)
from factories.effects.core.conflicts import mesclar_achados

if TYPE_CHECKING:
    from factories.vision.api import TrackDocument

from core.cliplayout import (
    artifact, asset_digests, campaign_root_of, content_hash, find_identical_version, limpar_cache_render,
    move_mp4_to_cache, next_version, render_cache_dir, version_dir, layout_of, safe_title, folder_name,
    load_episode_manifest, save_episode_manifest, register_asset_use
)


TP_LIMIT = -1.0           # teto de pico verdadeiro do MP4 entregue (o AAC depois do loudnorm pode passar ~0,1 dB do TP do filtro)
LN_KEYS = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")


def _validar_spec_freeze(spec: dict) -> None:
    """Validação estrita (clip/1) do spec completo montado, ANTES de gravar o congelado.

    Última porteira do freeze: montagem (edit clip/swarm make) já valida na origem; aqui o
    spec efetivo (pós-congelamentos do render) é revalidado — chave desconhecida/obrigatório
    ausente = ERRO nomeado, nada é gravado."""
    from .helpers import validar_spec_estrito
    validar_spec_estrito(spec)


def parse_loudnorm_json(stderr: str) -> dict | None:
    """O loudnorm imprime o JSON em VÁRIAS linhas (`{` ... `}`) no stderr: pega o último bloco e valida as chaves. `-inf` (silêncio) = inválido."""
    lines = stderr.splitlines()
    ends = [i for i, ln in enumerate(lines) if ln.strip() == "}"]
    if not ends:
        return None
    end = ends[-1]
    start = max((i for i in range(end) if lines[i].strip() == "{"), default=None)
    if start is None:
        return None
    try:
        m = json.loads("\n".join(lines[start:end + 1]))
        vals = {k: float(m[k]) for k in LN_KEYS}
    except (json.JSONDecodeError, KeyError, ValueError, TypeError):
        return None
    if any(v != v or abs(v) == float("inf") for v in vals.values()):
        return None
    return {k: m[k] for k in LN_KEYS}


def _merge_findings(target: list[dict] | None, novos: list[dict] | None) -> None:
    """Mescla achados pela mesma identidade de `conflicts.mesclar_achados` (som repetido vira um)."""
    if target is None or not novos:
        return
    target[:] = mesclar_achados(target, list(novos))


def resolve_bed_assets(recipe: dict, c: Campaign) -> tuple["graph.AssetView | None", list[dict]]:
    """Fonte única da resolução de `music_bed` com caminho simples (render e pré-voo chamam isto)."""
    mb = recipe.get("music_bed")
    if not isinstance(mb, dict):
        return None, []
    file_id = str(mb.get("file", ""))
    if not file_id or file_id.startswith(("asset:", "synth:")):
        return None, []
    bed_file = recipe_mod.resolve_path(file_id, c)
    if bed_file.exists():
        return graph.AssetView(paths={file_id: bed_file}), []
    return None, [{"nivel": "AVISO", "codigo": "fx_asset_ausente", "campo": "file",
                   "msg": f"trilha nao resolvida: {file_id}"}]


def audio_findings(recipe: dict, tl, c: Campaign) -> list[dict]:
    """Achados de `sfx_cues`/`music_bed` pelo MESMO caminho do render (`graph.audio_plan`): o pré-voo lê o que o render vai ler."""
    out_sfx: list[dict] = []
    for s in recipe.get("sfx") or []:                        # rodada guillaume: SFX da receita ausente só estourava no render
        bruto = s.get("file") if isinstance(s, dict) else None
        if not bruto:
            continue
        try:
            resolvido = recipe_mod.resolve_path(str(bruto), c)
        except (Exception, SystemExit) as exc:               # SystemExit/OSError nomeados, nunca silencioso
            out_sfx.append({"nivel": "ERRO", "codigo": "sfx_ausente", "t": 0.0,
                            "msg": f"sfx da receita não resolvido: {bruto} ({exc})"})
            continue
        if not Path(resolvido).exists():
            out_sfx.append({"nivel": "ERRO", "codigo": "sfx_ausente", "t": 0.0,
                            "msg": f"sfx da receita ausente: {resolvido} (declarado como {bruto})"})
    if not (recipe.get("sfx_cues") or isinstance(recipe.get("music_bed"), dict)):
        return out_sfx
    assets, out = resolve_bed_assets(recipe, c)
    out = out_sfx + out
    try:
        ap = graph.audio_plan(recipe, tl, Path("fonte.mp4"), [], None, assets=assets)
        _merge_findings(out, ap.findings)
    except SystemExit as e:
        out.append({"nivel": "ERRO", "codigo": "fx_audio_invalido", "msg": str(e)})
    return out


def measure_loudness(recipe: dict, tl, src: Path, sfx: list[dict], music: dict | None, fonts: Path, rn: str,
                     timeout: float = 120.0, *, findings_out: list[dict] | None = None,
                     assets: graph.AssetView | None = None) -> tuple[dict | None, str]:
    """Passada 1 do loudnorm: grafo SÓ de áudio (`graph.audio_plan`), por arquivo, mede sem escrever. -> (medidas, "") ou (None, motivo).
    Falha NUNCA é calada: o chamador registra o motivo e avisa; o render segue com 1 passada."""
    if not recipe.get("audio", {}).get("loudnorm"):
        return None, ""
    ap = graph.audio_plan(recipe, tl, src, sfx, music, assets=assets)
    _merge_findings(findings_out, ap.findings)
    fname = f"{rn}.loudnorm-analise.filter.txt"
    write_text(fonts / fname, ap.filter)
    cmd = ["ffmpeg", "-hide_banner", "-nostats"]
    for a in ap.inputs:
        cmd += a
    cmd += ["-/filter_complex", fname, "-map", ap.audio_label, "-f", "null", "-"]
    logevt.step("loudnorm passada 1: análise", target=rn)
    try:
        r = subprocess.run(cmd, cwd=str(fonts), capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, f"timeout de {timeout:.0f}s na análise"
    except OSError as e:
        return None, f"ffmpeg não executou: {e}"
    if r.returncode != 0:
        return None, f"ffmpeg saiu com código {r.returncode} na análise"
    m = parse_loudnorm_json(r.stderr)
    if m is None:
        return None, "JSON do loudnorm ausente ou inválido (silêncio?)"
    logevt.step("loudnorm passada 1: OK", input_i=m["input_i"], input_tp=m["input_tp"], target_offset=m["target_offset"])
    return m, ""


def verify_loudness(mp4: Path, ln: dict, tol_lufs: float = 0.3) -> dict:
    """Mede o MP4 entregue (ebur128 com pico). -> {lufs_i, tp, ok, aviso?}. Quando o linear não fecha (pico), o loudnorm volta ao modo dinâmico: aqui se vê."""
    from core.media_probe import measure_ebur128
    try:
        medido = measure_ebur128(mp4, timeout=120)
    except (subprocess.TimeoutExpired, OSError) as e:
        return {"ok": None, "aviso": f"verificação de volume falhou: {e}"}
    if medido["lufs_i"] is None:
        return {"ok": None, "aviso": "verificação de volume: saída do ebur128 não reconhecida"}
    out = {"lufs_i": medido["lufs_i"], "tp": medido["tp"]}
    out["ok"] = abs(out["lufs_i"] - float(ln["I"])) <= tol_lufs and (out["tp"] is None or out["tp"] <= TP_LIMIT)
    if not out["ok"]:
        out["aviso"] = f"[lufs_fora_do_alvo] {out['lufs_i']} LUFS / {out['tp']} dBTP (alvo {ln['I']} ±{tol_lufs}, TP ≤ {TP_LIMIT})"
    return out


def next_clip_id(c: Campaign) -> str:
    """Próximo id livre: C01, C02, ... O id é do SEGMENTO (o mesmo do julgamento cego) e vira a pasta cuts/C##; o nome descritivo fica no
    clip.json. Considera pastas em cuts/ e ids já usados em runs/blind_*/chave.json, para nunca colidir."""
    import json
    from core.cliplayout import scan_clips, is_valid_clip_ref, parse_clip_number
    nums = [cr.number for cr in scan_clips(c.root)]
    for k in (c.runs).glob("blind_*/chave.json"):
        nums += [parse_clip_number(i) for i in json.loads(k.read_text(encoding="utf-8"))["itens"] if is_valid_clip_ref(i)]
    return f"C{max(nums, default=0) + 1:02d}"


def short_name(recipe_name: str) -> str:
    """Compat: nome curto da receita. Use `core.naming.output_stem` para nome de saída."""
    from core.naming import short_name as _short_name

    return _short_name(recipe_name)


def find_source(c: Campaign, spec: dict) -> Path:
    """Fonte do clipe: `sources` quando o spec não declara uma; se declara, só dentro de bruto/."""
    if spec.get("source"):
        p = Path(spec["source"])
        p = (p if p.is_absolute() else c.root / p).resolve()
        try:
            p.relative_to(c.bruto.resolve())
        except ValueError:
            raise SystemExit(f"source {p} fora de {c.bruto}: use --episode <id> ou declare a live em fontes.yaml")
        return p
    return sources.caminho(c, spec.get("episode", ""))


def resolve_pops(spec: dict, recipe: dict, words: list[dict], tl: Timeline, c: Campaign) -> tuple[list[dict], list[str]]:
    base, warns, pops = recipe["pop"], [], []
    for p in spec.get("pops", []):
        w_ = check_asset(recipe_mod.resolve_path(p["file"], c))
        warns += [w_] if w_ else []
        pops.append({"file": str(recipe_mod.resolve_path(p["file"], c)), "at": p["at"], "duration": p.get("duration", base["duration_s"]),
                     "side": p.get("side", base["side"]), "height": p.get("height", base["height"]), "y": p.get("y", base["y"])})
    lo, hi = min(a for a, _ in tl.segments), max(b for _, b in tl.segments)
    for t in spec.get("triggers", []):
        src_t = resolve.find_phrase_played(words, t["say"], tl.segments)
        w_ = check_asset(recipe_mod.resolve_path(t["file"], c))
        warns += [w_] if w_ else []
        fin = None if src_t is None else tl.to_final(src_t)
        if fin is None:
            warns.append(f"trigger '{t['say']}' não encontrado nos trechos; pop ignorado")
            continue
        pops.append({"file": str(recipe_mod.resolve_path(t["file"], c)), "at": max(0.0, fin - t.get("lead_s", base["lead_s"])),
                     "duration": t.get("duration", base["duration_s"]), "side": t.get("side", base["side"]),
                     "height": t.get("height", base["height"]), "y": t.get("y", base["y"])})
    return pops, warns


def check_asset(path: Path) -> str | None:
    """Se o arquivo está na biblioteca, exige que o manifesto o libere (licença e IA). Devolve aviso se estiver fora dela."""
    from factories.assets import api
    from core.paths import ASSETS_ROOT
    try:
        rel = path.resolve().relative_to(ASSETS_ROOT.resolve()).as_posix()
    except ValueError:
        return f"{path.name} fora de content/assets/: sem checagem de licença/IA"
    item = next((it for it in api.manifest.load(ASSETS_ROOT).values() if it.get("path") == rel), None)
    if item is None:
        raise SystemExit(f"{rel} não está no manifesto (rode assets-scan e classifique)")
    why = api.manifest.usable(item)
    if why:
        raise SystemExit(f"asset bloqueado {rel}: {'; '.join(why)}")
    return None


def resolve_photos(spec: dict, recipe: dict, words: list[dict], tl: Timeline, c: Campaign) -> tuple[list[dict], list[str]]:
    """split_images -> janelas [start,end) em segundos do vídeo FINAL. 1ª foto começa em 0; as demais, na frase dita (corte seco).
    Foto com menos de min_hold_s é descartada com aviso; gatilho não encontrado idem."""
    imgs, warns = spec.get("split_images", []), []
    if recipe.get("layout", {}).get("type") != "split":
        return [], warns
    if not imgs and recipe["layout"].get("auto_photos"):
        from factories.assets import api
        from core.paths import ASSETS_ROOT
        from . import people
        if "split_auto" not in spec:                              # congela: biblioteca nova não muda clipe já feito
            spec["split_auto"], spec["split_auto_warnings"] = people.plan_photos_da_campanha(
                c, words, tl, recipe["layout"], spec.get("hook", []))        # mesma fonte do pré-voo (registro filtrado pelos gatilhos)
        warns += spec.get("split_auto_warnings", [])
        out_auto = []
        for p in spec["split_auto"]:
            f = recipe_mod.resolve_path(p["file"], c)
            w_ = check_asset(f)
            warns += [w_] if w_ else []
            out_auto.append({**p, "file": str(f)})
        return out_auto, warns
    min_hold = recipe["layout"]["min_hold_s"]
    lo, hi = min(a for a, _ in tl.segments), max(b for _, b in tl.segments)      # trechos podem estar fora de ordem (cold open)
    starts = []
    from factories.assets import api
    from core.paths import ASSETS_ROOT
    used: set[str] = set()
    for k, im in enumerate(imgs):
        if "pick" in im:                              # escolha determinística pelos manifestos visuais (sem LLM)
            pk = im["pick"]
            res = api.meta.find(ASSETS_ROOT, api.manifest.load(ASSETS_ROOT), api.meta.terms(" ".join(pk["q"])), folder=pk.get("folder", ""),
                             exclude=used, limit=1)
            if not res or res[0][0] <= 0:
                warns.append(f"split_images[{k}] pick {pk['q']}: nenhuma imagem liberada combina; ignorada")
                continue
            _, rel, m = res[0]
            focus = m["visual"]["focus"]
            im = {**im, "file": str(ASSETS_ROOT / rel), "fit": "cover", "focus_x": focus["x"], "focus_y": focus["y"]}
            used.add(rel)
        f = recipe_mod.resolve_path(im["file"], c)
        w = check_asset(f)
        warns += [w] if w else []
        if k == 0 or not im.get("say"):
            at = 0.0
        else:
            src_t = resolve.find_phrase_played(words, im["say"], tl.segments, im.get("occurrence", 1))
            at = None if src_t is None else tl.to_final(src_t)
            if at is None:
                warns.append(f"split_images[{k}] '{im['say']}' não encontrado: foto ignorada")
                continue
        starts.append((at, {"file": str(f), "fit": im.get("fit", "cover"), "focus_x": im.get("focus_x", 0.5), "focus_y": im.get("focus_y", 0.5)}))
    starts.sort(key=lambda x: x[0])
    out: list[dict] = []
    for k, (at, d) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else tl.final_dur
        if end - at < min_hold and out:
            warns.append(f"foto {Path(d['file']).name} em {at:.1f}s dura {end - at:.1f}s (< {min_hold}s): descartada")
            out[-1]["end"] = end
            continue
        out.append({**d, "start": at, "end": end})
    return out, warns


def probe_video(path: Path) -> dict:
    """Largura, altura e duração do vídeo externo (ffprobe) — core.media_probe."""
    from core.media_probe import probe_video as _probe_video
    return _probe_video(path)


def probe_dur(path: Path) -> float:
    """Duração (s) de qualquer mídia, vídeo ou só áudio (ffprobe) — core.media_probe."""
    from core.media_probe import probe_duration
    return probe_duration(path)


def prepend_preroll(c: Campaign, spec: dict, recipe: dict, wm: Path | None, body: Path, out: Path, fonts: Path, rn: str,
                    clip_dir: Path | None = None) -> None:
    """Pré-roll = `[vídeo trimado + voz opcional + marca d'água] | corpo` por corte seco (concat), DEPOIS do render do corpo:
    legenda, B-roll, riser, trilha e loudnorm do corpo continuam nos tempos de sempre. O áudio do vídeo do pré-roll é descartado."""
    pr = spec["preroll"]
    v = resolve_broll_file(pr["video"], c, clip_dir, spec.get("episode", ""))
    d, st = float(pr["dur_s"]), float(pr.get("start_s", 0))
    W, H, fps = recipe["canvas"]["w"], recipe["canvas"]["h"], recipe["canvas"]["fps"]
    enc = recipe["encode"]
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(v)]
    n = 1
    if pr.get("voice"):
        cmd += ["-i", pr["voice"]]; vi = n; n += 1
    else:
        vi = None
    cmd += ["-i", str(body)]
    bi = n; n += 1
    fg = [f"[0:v]trim=start={st}:duration={d},setpts=PTS-STARTPTS,scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={fps},format=yuv420p[pv0]"]
    last = "pv0"
    if wm is not None:
        wmc = recipe.get("watermark", {})
        cmd += ["-i", str(wm)]
        wi = n; n += 1
        fg.append(f"[{wi}:v]scale={int(wmc['width'])}:-1,format=rgba[wm]")
        fg.append(f"[pv0][wm]overlay=x='(main_w-overlay_w)/2':y='main_h-overlay_h-{int(wmc.get('margin_bottom', 0))}':format=auto[pv]")
        last = "pv"
    if vi is not None:
        fg.append(f"[{vi}:a]aresample=48000,aformat=channel_layouts=stereo,volume={float(pr.get('voice_volume', 1.0))},apad,atrim=0:{d},afade=t=out:st={max(d - 0.15, 0):.3f}:d=0.15[pa]")
    else:
        fg.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{d}[pa]")
    fg.append(f"[{bi}:a]aresample=48000,aformat=channel_layouts=stereo[ba]")
    fg.append(f"[{last}][pa][{bi}:v][ba]concat=n=2:v=1:a=1[v][a]")
    write_text(fonts / f"{rn}.preroll.filter.txt", (";" + chr(10)).join(fg))
    cmd += ["-/filter_complex", f"{rn}.preroll.filter.txt", "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", enc["preset"], "-crf", str(enc["crf"]),
            "-pix_fmt", "yuv420p", "-r", str(fps), "-c:a", "aac", "-b:a", enc["audio_bitrate"], "-movflags", "+faststart", str(out)]
    rc = subprocess.call(cmd, cwd=str(fonts))
    if rc != 0:
        raise SystemExit(f"ffmpeg do pré-roll saiu com código {rc}")


def auto_split_videos(spec: dict, recipe: dict) -> dict | None:
    """Receita `split-uefn`: a metade de baixo usa o MESMO VOD do clipe (crop medido do exemplo).
    Preenche `split_videos/1` quando o spec não traz a colagem manual."""
    ly = recipe["layout"]
    crop = ly.get("bottom_crop")
    if not crop or not spec.get("source") or not spec.get("segments"):
        return None
    return {"source": {"file": spec["source"], "rights": "own", "credit": "VOD da campanha (29/11)", "logo_boxes": []},
            "items": [{"src_start": float(spec["segments"][0][0]), "crop": [int(v) for v in crop],
                       "subject": "gameplay", "evidence": "gameplay do mesmo VOD, sem webcam", "r9": "ok"}]}


def resolve_video_clips(spec: dict, recipe: dict, words: list[dict], tl: Timeline, c: Campaign) -> tuple[list[dict], dict, list[str]]:
    """split_videos -> trechos [start,end) em segundos do vídeo FINAL. O 1º começa em 0 (a metade de baixo nunca começa parada em imagem);
    os demais entram `lead_s` antes da 1ª palavra de `say` (corte seco). -> (trechos, info da fonte, avisos). Erro duro (SystemExit): fonte
    ausente, recorte fora da fonte ou fora da proporção da vaga, trecho além do fim da fonte, `say` não encontrado, nenhum trecho."""
    sv, ly, warns = spec.get("split_videos"), recipe["layout"], []
    if not sv or not sv.get("items"):
        sv = auto_split_videos(spec, recipe)
        if sv:
            spec["split_videos"] = sv
            logevt.step("split_videos preenchido automaticamente", fonte=sv["source"]["file"], crop=sv["items"][0]["crop"])
    if not sv or not sv.get("items"):
        raise SystemExit("receita split-video exige split_videos.items no clip.json (ver app/ARCHITECTURE.md, contrato split_videos/1)")
    src = sv["source"]
    f = Path(src["file"])
    f = f if f.is_absolute() else c.root / f
    if not f.exists():
        raise SystemExit(f"split_videos.source.file ausente: {f}")
    pr = probe_video(f)
    if len(sv["items"]) > ly["max_clips"]:
        raise SystemExit(f"{len(sv['items'])} trechos (máx. {ly['max_clips']}): vira colagem")
    W, PH = recipe["canvas"]["w"], recipe["canvas"]["h"] - ly["video_h"]
    starts = []
    for k, it in enumerate(sv["items"]):
        cw, ch, x0, y0 = it["crop"]
        if x0 < 0 or y0 < 0 or x0 + cw > pr["w"] or y0 + ch > pr["h"]:
            raise SystemExit(f"split_videos.items[{k}].crop {it['crop']} sai da fonte {pr['w']}x{pr['h']}")
        if abs(cw / ch - W / PH) > ly["aspect_tol"] * (W / PH):
            raise SystemExit(f"split_videos.items[{k}].crop {cw}x{ch} não tem a proporção da vaga {W}x{PH} (±{ly['aspect_tol']:.0%}): ficaria esticado")
        if k == 0:
            at = 0.0
        elif not it.get("say"):
            raise SystemExit(f"split_videos.items[{k}] sem 'say': só o 1º trecho começa em 0")
        else:
            src_t = resolve.find_phrase_played(words, it["say"], tl.segments, it.get("occurrence", 1))
            fin = None if src_t is None else tl.to_final(src_t)
            if fin is None:
                raise SystemExit(f"split_videos.items[{k}] say '{it['say']}' não encontrado nos trechos tocados")
            at = max(0.0, fin - ly["lead_s"])
        starts.append((at, it))
    if any(b[0] <= a[0] for a, b in zip(starts, starts[1:])):
        raise SystemExit("split_videos.items fora de ordem de reprodução (os 'say' precisam crescer no tempo)")
    out = []
    for k, (at, it) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else tl.final_dur
        need = (end - at) * tl.speed
        if it["src_start"] < 0 or it["src_start"] + need > pr["dur"] + 0.05:
            raise SystemExit(f"split_videos.items[{k}]: {it['src_start']:.2f}+{need:.2f}s passa do fim da fonte ({pr['dur']:.1f}s)")
        out.append({"start": at, "end": end, "file": str(f), "src_start": float(it["src_start"]), "crop": [int(v) for v in it["crop"]],
                    "subject": it.get("subject", ""), "evidence": it.get("evidence", ""), "r9": it.get("r9", ""), "say": it.get("say", ""),
                    "src_end": round(it["src_start"] + need, 3), "upscale": round(W / it["crop"][0], 2)})
    info = {"file": str(f), "w": pr["w"], "h": pr["h"], "dur": pr["dur"], "rights": src.get("rights", ""), "credit": src.get("credit", ""),
            "logo_boxes": src.get("logo_boxes", [])}
    return out, info, warns


def cards_cfg(recipe: dict) -> tuple[dict | None, bool]:
    """Config dos cartões da receita -> (cfg, overlay?). split-cards: cartão cheio na metade de baixo; `overlay_cards` (standard-cards): cartão por cima do vídeo cheio."""
    ly = recipe.get("layout", {})
    if ly.get("type") == "split-cards":
        return ly, False
    oc = recipe.get("overlay_cards")
    return (oc, True) if oc and oc.get("enabled") else (None, False)


def resolve_cards(spec: dict, recipe: dict, words: list[dict], tl: Timeline, c: Campaign | None = None) -> tuple[list[dict], list[str]]:
    """split_cards -> cartões [start,end) em segundos do vídeo FINAL. Erro duro: contrato inválido, `say` não encontrado, citação que não é fala literal do clipe.
    Avisos: cartão curto (< min_card_s) ou longo (> max_card_s)."""
    sc, (ly, _ov), warns = spec.get("split_cards"), cards_cfg(recipe), []
    if ly is None:
        raise SystemExit("esta receita não desenha cartões (split-cards ou overlay_cards)")
    items = (sc or {}).get("items", [])
    errs = cards_mod.validate_items(items, compliance.load_brands(campaign=c))
    if len(items) > ly["max_cards"]:
        errs.append(f"{len(items)} cartões (máx. {ly['max_cards']})")
    if errs:
        raise SystemExit("split_cards inválido: " + "; ".join(errs))
    cs, errs = cards_mod.resolve(items, words, tl, resolve.find_phrase_played, ly["lead_s"])
    if errs:
        raise SystemExit("split_cards: " + "; ".join(errs))
    played = " ".join(w["w"] for w in scorecard.played_words(words, tl))
    for k, c in enumerate(cs):
        if c["kind"] == "quote" and not cards_mod.quote_ok(c["title"], played):
            raise SystemExit(f"split_cards.items[{k}] citação «{c['title']}» não é fala literal do clipe (card_citacao_inexistente)")
        d = c["end"] - c["start"]
        if d < ly["min_card_s"]:
            warns.append(f"cartão {k} dura {d:.1f}s (< {ly['min_card_s']}s)")
        if d > ly["max_card_s"]:
            warns.append(f"cartão {k} dura {d:.1f}s (> {ly['max_card_s']}s)")
    return cs, warns


def finding_text(f: dict) -> str:
    """Achado (dict) -> linha legível do relatório: `[codigo] msg`. Sem código, usa o campo."""
    codigo = f.get("codigo") or f.get("campo") or "aviso"
    msg = str(f.get("msg", "")).strip()
    return f"[{codigo}] {msg}".rstrip()


def make_overlay(c: Campaign, spec: dict, recipe: dict, words: list[dict], tl: Timeline, fonts: Path, rn: str, src: Path) -> tuple[Path | None, list[dict], dict]:
    """Nível avançado: visual_plan -> tempos -> sprites -> sons -> projeto HyperFrames -> overlay.webm. -> (overlay|None, sfx extra para o grafo, info). Falha do motor = None (palco liso)."""
    ocfg, plan = recipe["overlay"], spec.get("visual_plan")
    if not plan:
        raise SystemExit("receita avançada exige visual_plan no clip.json")
    resolved = advanced.resolve(plan, words, tl)
    errs = [f for f in advanced.validate(plan, resolved) if f["nivel"] == "ERRO"]
    if errs:
        raise SystemExit("visual_plan inválido: " + "; ".join(f["msg"] for f in errs))
    proj = c.cache_dir / "hf" / f"{spec['id']}-{rn}"
    sprites, sp_src = {}, {}
    for name, sp in ocfg.get("sprites", {}).items():
        f = advanced.bake_sprite(src, sp["t_src"], tuple(sp["crop"]), proj / "_bake" / f"{name}.png")
        sp_src[name], sprites[name] = f, f"assets/sprites/{name}.png"
    html = advanced.build_html(resolved, sprites)
    advanced.write_project(proj, html, sp_src)
    # Resolver sons do manifesto global
    sfx_names = list({e["som"] for e in resolved["sfx"]})
    lib, findings = sfx_bus.resolve_sounds_from_manifest(sfx_names)
    warnings = resolved.get("warnings") or []
    if findings:
        warnings.extend(finding_text(f) for f in findings)
    resolved["warnings"] = warnings
    bus = sfx_bus.build_bus(resolved["sfx"], tl.final_dur, lib, fonts / f"{rn}.sfxbus.wav")
    info = {"schema": "overlay/1", "engine": f"hyperframes@{advanced.HF_VERSION}", "pack": ocfg["pack"], "frames": resolved["frames"], "itens": len(resolved["items"]),
            "cenas": [s["id"] for s in resolved["scenes"]], "sfx": bus, "avisos": resolved["warnings"]}
    write_json(fonts / f"{rn}.motion.json", {"schema": "motion/1", "fps": advanced.FPS, "frames": resolved["frames"], "items": [
        {"id": i["id"], "el": i["el"], "layer": i["layer"], "t_in": i["t_in"], "t_out": i["t_out"], "t_land": i["t_land"], "box": i.get("box"), "text": i.get("text", "")} for i in resolved["items"]],
        "moves": [{"id": m["id"], "t": m["t"]} for m in resolved["moves"]], "sfx": resolved["sfx"]}, indent=1)
    try:
        info.update(advanced.run(proj, do_check=True, workers=ocfg.get("workers", 2), timeout=ocfg.get("timeout_s", 1500)))
        ovl = Path(info["overlay"])
        info["nivel_entregue"] = "N3"
    except Exception as e:                                  # motor falhou: sai com palco liso (um nível abaixo), nunca sem MP4
        info.update({"nivel_entregue": "N2-palco-liso", "erro": str(e)[-300:]})
        ovl = None
    write_json(fonts / f"{rn}.overlay.json", info, indent=1)
    return ovl, [{"role": "bus", "file": bus["file"], "at_s": 0.0, "volume": 1.0, "skip_s": 0.0}], info


def make_title_overlay(c: Campaign, spec: dict, recipe: dict, tl: Timeline, fonts: Path, rn: str) -> tuple[Path | None, dict]:
    """Pacote `uefn-title`: título persistente em HyperFrames, desacoplado do visual_plan avançado."""
    lines = spec.get("hook") or []
    if not isinstance(lines, list) or not lines:
        raise SystemExit("overlay uefn-title exige `hook` como lista de 1-2 linhas no clip.json")
    proj = c.cache_dir / "hf" / f"{spec['id']}-{rn}-title"
    info = title_overlay.make(proj, [str(x) for x in lines[:2]], tl.final_dur)
    write_json(fonts / f"{rn}.overlay.json", info, indent=1)
    ovl = Path(info["overlay"]) if info.get("overlay") and not info.get("errors") else None
    return ovl, info


def trim_cards(cs: list[dict], wins: list[dict], min_s: float = 1.0) -> tuple[list[dict], list[str]]:
    """Cartão ASS nunca fica por cima de interlúdio (o ASS vem depois do overlay): começo dentro da janela -> começa quando ela acaba; fim dentro -> termina onde ela começa; < min_s -> cai."""
    out, warns = [], []
    for c_ in cs:
        s0, e0 = c_["start"], c_["end"]
        for w in wins:
            if w["t0"] <= s0 < w["t1"]:
                s0 = w["t1"]
            elif s0 < w["t0"] < e0:
                e0 = w["t0"]
        if (s0, e0) != (c_["start"], c_["end"]):
            warns.append(f"[card_em_interludio] cartão «{c_['title'] or c_['eyebrow']}» ajustado {c_['start']:.1f}-{c_['end']:.1f}s -> {s0:.1f}-{e0:.1f}s" if e0 - s0 >= min_s else f"[card_em_interludio] cartão «{c_['title'] or c_['eyebrow']}» descartado (cairia sob interlúdio)")
        if e0 - s0 >= min_s:
            out.append({**c_, "start": s0, "end": e0})
    return out, warns


def interlude_windows(spec: dict, recipe: dict, words: list[dict], tl: Timeline, c: Campaign | None = None) -> tuple[list[dict], list[dict], dict]:
    """interludes/1 -> (janelas em segundos do FINAL, achados do pré-voo, plano com limites da receita). Vazio quando a receita ou o clip não usam interlúdios."""
    plan = spec.get("interludes")
    if not plan or not recipe.get("interludes"):
        return [], [], {}
    from factories.motion import interludes as MI
    plan = {**plan, "limits": {**recipe["interludes"], **plan.get("limits", {})}}
    wins, fs = MI.resolve(plan, words, tl, resolve.find_phrase_played)
    played = " ".join(w["w"] for w in scorecard.played_words(words, tl))
    from . import people
    fs += MI.validate(wins, plan, tl, played, compliance.load_brands(campaign=c), lambda t: " ".join(people.tok(t)), compliance.text_findings)
    return wins, fs, plan


def validate_interludes(c: Campaign | None, spec: dict, recipe: dict | None = None, recipe_name: str | None = None,
                        words: list[dict] | None = None, tl: Timeline | None = None) -> tuple[list[dict], list[dict], dict]:
    """Porta ÚNICA da validação de interlúdios: pré-voo (helpers._preflight) e render chamam isto.
    Sem `recipe`, carrega `recipe_name` (ou spec['recipe']) com os overrides do spec — a mesma resolução do render."""
    if recipe is None:
        from . import recipe as recipe_mod
        from core.policy import campaign_defaults, merge_recipe_overrides
        defaults = campaign_defaults(c) if c is not None else {}
        recipe = recipe_mod.load(recipe_name or spec["recipe"], merge_recipe_overrides(defaults, spec.get("overrides")))
    if words is None:
        words = resolve.load_words(c, spec.get("episode", "episodio"))
    if tl is None:
        tl = Timeline([tuple(s) for s in spec["segments"]], recipe["speed"])
    return interlude_windows(spec, recipe, words, tl, c)


def camera_face_boxes(c: Campaign) -> dict:
    """{ref: face_box} de cameras/cameras.json (recorte automático do rosto no photo-collage)."""
    f = c.cameras / "cameras.json"
    return {k.lower(): v["face_box"] for k, v in read_json(f).items() if isinstance(v, dict) and v.get("face_box")} if f.exists() else {}


def make_interludes(c: Campaign, spec: dict, recipe: dict, wins: list[dict], tl: Timeline, fonts: Path, rn: str, src: Path | None = None) -> tuple[Path | None, list[dict], dict]:
    """Janelas -> projeto HyperFrames -> overlay.webm + barramento de sons. Falha do motor = None (o clipe sai como standard puro; nunca sem MP4).
    photo-collage: o recorte em meio-tom sai do vídeo de origem `src` (só lido)."""
    from factories.motion import interludes as MI
    from core.paths import ASSETS_ROOT
    proj = c.cache_dir / "hf" / f"{spec['id']}-{rn}"
    wins, assets, awarns = MI.prepare_assets(wins, src, proj, camera_face_boxes(c))
    html, cues = MI.build_html(wins, tl.final_dur)
    MI.write_project(proj, html, assets)
    key = MI.cache_key(html, assets)
    cached = c.cache_dir / "interludes" / f"{key}.webm"
    # Resolver sons do manifesto global
    sfx_names = list({e["som"] for e in cues})
    lib, findings = sfx_bus.resolve_sounds_from_manifest(sfx_names)
    if findings:
        awarns = list(awarns) + list(findings)
    bus = sfx_bus.build_bus(cues, tl.final_dur, lib, fonts / f"{rn}.sfxbus.wav")
    info = {"schema": "interludes-run/1", "engine": f"hyperframes@{MI.HF_VERSION}", "janelas": [{"id": w["id"], "type": w["type"], "t0": w["t0"], "t1": w["t1"]} for w in wins], "sfx": bus}
    if assets or awarns:
        info.update({"sprites": sorted(assets), "avisos": awarns})
    try:
        if cached.exists():                                   # mesmo HTML/HF/GSAP/fonte = mesmo overlay: render pulado
            info.update({"overlay": str(cached), "cache": "hit", "wall_s": 0.0})
        else:
            info.update(MI.run(proj, do_check=True, workers=recipe["interludes"].get("workers", 2), timeout=recipe["interludes"].get("timeout_s", 1500)))
            cached.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(info["overlay"], cached)
            info.update({"overlay": str(cached), "cache": "miss"})
        ovl, info["nivel_entregue"] = Path(info["overlay"]), "N2"
    except Exception as e:
        info.update({"nivel_entregue": "N1-sem-interludios", "erro": str(e)[-300:]})
        ovl = None
    write_json(fonts / f"{rn}.interludes.json", {k: v for k, v in info.items() if k != "check_tail"}, indent=1)
    return ovl, [{"role": "bus", "file": bus["file"], "at_s": 0.0, "volume": 1.0, "skip_s": 0.0}], info


def credits_for(files: list[Path]) -> list[str]:
    """Linhas de crédito dos assets cuja licença exige atribuição (CC BY etc.); domínio público/CC0 não geram linha."""
    from factories.assets import api
    out, seen = [], set()
    for f in files:
        m = api.meta.load(f)
        if m is None and f.parent.name == "recortes":                 # recorte herda a fonte da foto original
            m = next((api.meta.load(o) for o in f.parent.parent.glob(f.stem + ".*") if o.suffix.lower() in (".jpg", ".png") and api.meta.load(o)), None)
        src = (m or {}).get("source") or {}
        lic = src.get("license", "")
        if not lic or re.match(r"^(public domain|pd\b|pd-|cc0)", lic, re.I):
            continue
        line = f"Photo: {src.get('author') or 'unknown'} / {src.get('site', 'Wikimedia Commons')} / {lic} ({src.get('page', '')})"
        if line not in seen:
            seen.add(line); out.append(line)
    return out


def creditos_for(spec: dict, *, foto_files: list[Path], pop_files: list[Path], broll_files: list[Path],
                 vsrc_credit: str | None) -> list[dict]:
    """Créditos estruturados do `post/1` (`creditos[]`): foto/pop reusam `credits_for` (mesma omissão de
    PD/CC0/sem licença e mesmo formato de linha) com `licenca` do sidecar; broll lê primeiro o `credito`
    do sidecar do manifesto do episódio e, sem ele, o sidecar do arquivo resolvido do mesmo jeito;
    `vsrc_credit` vira o item de vídeo. Dedup por `texto` na lista toda.
    Entradas aceitam `Path` ou o dict resolvido (`{"file": ...}`, como `photos`/`pops` do render)."""
    from factories.assets import api
    out: list[dict] = []
    seen: set[str] = set()

    def _add(item: dict) -> None:
        if item["texto"] not in seen:
            seen.add(item["texto"]); out.append(item)

    def _path_of(entry) -> Path:
        return Path(entry["file"]) if isinstance(entry, dict) else Path(entry)

    def _fonte(f: Path) -> tuple[str, dict]:
        m = api.meta.load(f)
        if m is None and f.parent.name == "recortes":                 # mesma herança de foto-mãe do `credits_for`
            m = next((api.meta.load(o) for o in f.parent.parent.glob(f.stem + ".*") if o.suffix.lower() in (".jpg", ".png") and api.meta.load(o)), None)
        src = (m or {}).get("source") or {}
        return src.get("license", ""), src

    def _sem_licenca(lic: str) -> bool:
        return not lic or bool(re.match(r"^(public domain|pd\b|pd-|cc0)", lic, re.I))

    for files in (foto_files, pop_files):                              # texto/omissão vêm do `credits_for`; aqui só a licença de cada linha
        paths = [_path_of(f) for f in (files or [])]
        linhas = credits_for(paths)
        if not linhas:
            continue
        lic_por_linha: dict[str, str] = {}
        for f in paths:
            lic, src = _fonte(f)
            if _sem_licenca(lic):
                continue
            linha = f"Photo: {src.get('author') or 'unknown'} / {src.get('site', 'Wikimedia Commons')} / {lic} ({src.get('page', '')})"
            lic_por_linha.setdefault(linha, lic)
        for linha in linhas:
            item: dict = {"texto": linha, "tipo": "foto"}
            if lic_por_linha.get(linha):
                item["licenca"] = lic_por_linha[linha]
            _add(item)
    for entry in (broll_files or []):
        f = _path_of(entry)
        if f.parent.name == "broll":                                   # episódio: assets/<ep>/broll/<arq> + _manifest/<arq>.meta.json (video-meta/1)
            sidecar = f.parent.parent / "_manifest" / (f.name + ".meta.json")
            if sidecar.is_file():
                try:
                    m = read_json(sidecar)
                except (OSError, ValueError):
                    m = None                                           # sidecar ilegível: sem crédito do episódio → fallback abaixo (nunca derruba o render)
                m = m if isinstance(m, dict) else {}
                defaults = m.get("defaults") if isinstance(m.get("defaults"), dict) else {}
                credito = str(m.get("credito") or "").strip()
                licenca = str(defaults.get("licenca") or "").strip()
                if credito and not (licenca and re.match(r"^(public domain|pd\b|pd-|cc0)", licenca, re.I)):
                    item_b: dict = {"texto": credito, "tipo": "broll"}
                    if licenca:
                        item_b["licenca"] = licenca
                    _add(item_b)
                    continue                                           # sem crédito do episódio utilizável: cai para o fallback abaixo
        lic, src = _fonte(f)                                           # fallback: sidecar do arquivo resolvido, como nas fotos
        if _sem_licenca(lic):
            continue
        texto = f"B-roll: {src.get('author') or 'unknown'} / {src.get('site', 'Wikimedia Commons')} / {lic} ({src.get('page', '')})"
        _add({"texto": texto, "tipo": "broll", "licenca": lic})
    if vsrc_credit:
        _add({"texto": f"Video: {vsrc_credit}", "tipo": "video"})
    return out


def output_root(p: Path) -> Path:
    """Pasta de saída do clipe: sobe enquanto o último componente for a pasta de metadados configurada.

    Nunca passa da pasta `cortes` (nome vem de settings/paths.yaml): o MP4 fica
    sempre em cortes/<id>/, nunca dentro de <metadados>/ nem na raiz da campanha.
    """
    p = Path(p)
    meta = settings().naming.clipes["metadados"]
    cortes = settings().paths.pastas["cortes"]
    while p.name == meta and p.name != cortes:
        p = p.parent
    return p


def promoted_paths(out_dir: Path, rname_full: str, version: str) -> Path:
    """Caminho do MP4 promovido na raiz do clipe: `<receita>-<v>.mp4` (a versão entra uma
    única vez). Não há mais `.md` por versão: o texto de postagem vive só no `post.md`."""
    return out_dir / f"{output_stem(rname_full, version)}.mp4"


def previous_version_in(out_dir: Path, rname_full: str, skip: str = "") -> str:
    """Versão já promovida na raiz para a receita (letra ou vN), ignorando `skip`; "" se não há.

    O regex parte do stem SEM versão: o nome promovido já traz a versão (`simple-plus-a.mp4`).
    """
    base = output_stem(rname_full, "")
    for f in sorted(out_dir.glob(f"{base}-*.mp4")):
        m = re.fullmatch(rf"{re.escape(base)}-(?:([a-z])|v(\d+))\.mp4", f.name)
        if not m:
            continue
        v = m.group(1) or f"v{m.group(2)}"
        if v != skip:
            return v
    return ""


def demote_previous(out_dir: Path, rname_full: str, previous_version: str, campaign_root: Path | None = None) -> dict | None:
    """Rebaixa a versão anterior promovida: MP4 -> cache recuperável por sha1, .md -> `_fontes/<v>/`.

    O MP4 sai da raiz para `.clippia/cache/mp4/<mp4_sha1>.mp4` (mover, não copiar; dedupe por sha1,
    sem TTL) para ficar exatamente 1 MP4 promovido visível na raiz. Devolve
    `{previous_version, previous_mp4_sha1, previous_mp4_cache}` para o `saida.json` da promovente (ou None).
    """
    if not previous_version:
        return None
    stem = output_stem(rname_full, previous_version)
    old_vdir = version_dir(out_dir, previous_version)
    old_vdir.mkdir(parents=True, exist_ok=True)
    info: dict = {"previous_version": previous_version, "previous_mp4_sha1": "", "previous_mp4_cache": ""}
    src_mp4 = out_dir / f"{stem}.mp4"
    if src_mp4.exists():
        sha1, rel = move_mp4_to_cache(src_mp4, campaign_root or campaign_root_of(out_dir))
        info["previous_mp4_sha1"], info["previous_mp4_cache"] = sha1, rel
    src_md = out_dir / f"{stem}.md"
    if src_md.exists():
        dst = old_vdir / src_md.name
        if dst.exists():                           # já há uma cópia em _fontes/<v>/: não sobrescreve, guarda ao lado
            dst = old_vdir / f"{src_md.stem}.anterior{src_md.suffix}"
        src_md.replace(dst)
    return info


def resolve_track(c: Campaign, spec: dict, recipe: dict, tl, src: Path, work: Path, rn: str, legacy_dir: Path | None = None) -> tuple[list[list[float]] | None, list[str], "TrackDocument | None"]:
    """Face tracking (`recipe.tracking.enabled`): carrega/valida/recalcula `<rn>.track.json` e devolve as chaves `[t, cx]` do graph.
    O track.json é efêmero de trabalho (`work`, cache de render); se só existir o legado flat em
    `_fontes/`, ele é semeado uma vez para `work` (fallback de leitura, sem cópia dupla permanente).
    Desligar num clipe: `"overrides": {"tracking": {"enabled": false}}` no clip.json."""
    if not recipe.get("tracking", {}).get("enabled"):
        return None, [], None
    from factories.vision.api import track as T
    target = work / f"{rn}.track.json"
    if not target.exists() and legacy_dir is not None:
        legacy = legacy_dir / f"{rn}.track.json"
        if legacy.is_file():
            try:
                shutil.copy2(str(legacy), str(target))
            except OSError:
                target = legacy
    doc = T.track_for_clip(c, spec, recipe, src, tl, target)
    from factories.vision.api import TrackDocument, TrackSemChavesError
    # `chaves` ausente segue erro (nomeado, era KeyError); lista vazia degrada como hoje.
    try:
        _td = TrackDocument.from_dict(doc)
    except TrackSemChavesError:
        if "chaves" not in doc:
            raise
        _td = TrackDocument._from_dict_allow_empty(doc)
    m = _td.metricas
    logevt.step("face tracking", blocos=m.get("blocos"), chaves=len(_td.chaves), deteccao=m.get("deteccao"), terco_central=m.get("terco_central"), ec=m.get("ec"))
    return _td.graph_keys(), [f"[{a.split(':')[0]}] {a.split(':', 1)[1].strip()}" if ":" in a else a for a in _td.avisos], _td


def trim_alpha(src: Path, dst: Path) -> Path:
    """Recorta o PNG pelo retângulo do canal alfa (sem margem transparente). Derivado: vai para _fontes, o original em identidade/ não é tocado."""
    from PIL import Image
    im = Image.open(src).convert("RGBA")
    box = im.getchannel("A").getbbox()
    if box is None:
        raise SystemExit(f"logo sem pixels visíveis (alfa vazio): {src}")
    im.crop(box).save(dst)
    return dst


def resolve_extras(spec: dict, recipe: dict, tl, c: Campaign, clip_dir: Path | None = None, broll_md: Path | None = None) -> tuple[list[dict], dict | None, list[str]]:
    """B-roll (`spec.broll`) e trilha (`spec.music`): só valem se a receita liga (`broll.enabled` / `music.enabled`); senão viram aviso e são ignorados.
    Arquivos de B-roll e trilha são externos (nunca gerados por IA); caminhos aceitam {assets}/{identity} ou absolutos."""
    warns: list[str] = []
    broll: list[dict] = []
    # Precedência única (PRD-3 RF2/RF4): spec_efetivo decide spec × plano; resolver resolve os arquivos
    # para absolutos devolvendo achados — aqui (modo render) ERRO vira raise; teto/grid/overlap/swoosh
    # seguem neste chamador. Plano da versão (`_fontes/<v>/broll.md`): só em memória, o clip.json não muda.
    plano_items = None
    if broll_md is not None and recipe.get("broll", {}).get("enabled"):
        from . import broll_plan
        def _existe(nome: str) -> bool:
            try:
                return resolve_broll_file(nome, c, clip_dir, spec.get("episode", "")).exists()
            except SystemExit:
                return False
        plano = broll_plan.carregar(broll_md, _existe)
        if plano["existe"]:
            spec_ef, _ = _spec_efetivo_broll(spec, plano["items"])
            if spec_ef is not spec:                                      # plano venceu: inválido aborta (manual autoral ignora o .md, como antes)
                inv = [f["msg"] for f in plano["achados"] if f["codigo"] == "broll_plano_invalido"]
                if inv:
                    raise SystemExit(inv[0])
            plano_items = plano["items"]
            spec = spec_ef
    if spec.get("broll") and recipe.get("broll", {}).get("enabled"):
        itens, achados_res = _resolver_broll(
            spec["broll"], resolve=lambda n: resolve_broll_file(n, c, clip_dir, spec.get("episode", "")))
        erros_res = [f["msg"] for f in achados_res if f.get("nivel") == "ERRO"]
        if erros_res:
            raise SystemExit(erros_res[0])
        spec = {**spec, "broll": itens}
    if spec.get("broll"):
        if not recipe.get("broll", {}).get("enabled"):
            warns.append(f"receita {recipe.get('name')} não liga broll: {len(spec['broll'])} B-roll(s) do clip.json ignorados")
            logevt.warn("brolls ignorados pela receita", codigo="broll_ignorado_receita",
                        qtd=len(spec["broll"]), receita=recipe.get("name"))
        else:
            from . import broll_resolve as _BR                        # teto ÚNICO: params(recipe) (PRD-3 F0b/F1), sem literal próprio
            max_s = float(_BR.params(recipe)["max_s"])
            for b in spec["broll"]:
                f = Path(b["file"])        # já absoluto: resolver (acima) resolveu; re-resolver quebraria nome simples→absoluto e c=None
                if not f.exists():
                    raise SystemExit(f"B-roll ausente: {f}")
                if not (0 <= b["start"] < b["end"] <= tl.final_dur + 1e-6):
                    raise SystemExit(f"B-roll {b['start']}-{b['end']} fora do vídeo final (0-{tl.final_dur:.1f}s)")
                if b["end"] - b["start"] > max_s + 0.05:                 # +tolerância do pré-voo, para quem chama `render` sem passar por ele
                    raise SystemExit(f"B-roll {b['start']}-{b['end']} dura {b['end'] - b['start']:.2f}s; o teto é {max_s:g} s")
                fps = recipe["canvas"]["fps"]                           # início/fim no grid de quadros: a mesma entrada vira a mesma animação em qualquer clipe
                s0, e0 = round(b["start"] * fps) / fps, min(round(b["end"] * fps) / fps, tl.final_dur)
                broll.append({**b, "start": s0, "end": e0, "file": str(f), "src_start": float(b.get("src_start", 0))})
            broll.sort(key=lambda b: b["start"])
            logevt.step("brolls resolvidos", codigo="broll_resolvidos", qtd=len(broll),
                        intervalos=[f"{b['start']}-{b['end']}s" for b in broll],
                        arquivos=[Path(b["file"]).name for b in broll])
            sw = recipe["broll"].get("swoosh")
            if sw:                                                    # swoosh na entrada de cada B-roll (o pico do som cai no fim do deslize)
                f = recipe_mod.resolve_path(sw, c)
                if not f.exists():
                    raise SystemExit(f"swoosh ausente: {f}")
                for b in broll:
                    b["sfx"] = {"role": "swoosh", "file": str(f), "at_s": max(0.0, b["start"] - float(recipe["broll"].get("swoosh_lead_s", 0.15))),
                                "volume": float(recipe["broll"].get("swoosh_volume", 0.7)), "skip_s": 0.0}
            for a, b in zip(broll, broll[1:]):
                if b["start"] < a["end"]:
                    raise SystemExit(f"B-rolls sobrepostos: {a['start']}-{a['end']} e {b['start']}-{b['end']}")
    music = None
    rm = recipe.get("music") or {}
    spec_music = spec.get("music") or ({"file": rm["file"]} if rm.get("enabled") and rm.get("file") else None)   # trilha padrão da receita
    if spec_music:
        if not rm.get("enabled"):
            warns.append(f"receita {recipe.get('name')} não liga music: trilha do clip.json ignorada")
        else:
            f = recipe_mod.resolve_path(spec_music["file"], c)
            if not f.exists():
                raise SystemExit(f"trilha ausente: {f}")
            music = {**recipe["music"], **spec_music, "file": str(f)}
    return broll, music, warns


def gerar_falas_txt(segments: list[list[float]], words: list[dict], dst: Path,
                    inicio_margem: float = 0.02, fim_margem: float = 0.1) -> Path | None:
    """Escreve `falas.txt` com o texto falado do clipe: um bloco por segmento (palavras cuja
    janela [s, e] fica dentro do segmento com margem de 0.02s no início e 0.1s no fim),
    blocos juntados com "\n". Retorna o caminho gravado ou None se não houver texto."""
    blocos: list[str] = []
    for start, end in segments:
        s0 = float(start) - inicio_margem
        e1 = float(end) + fim_margem
        parte = " ".join(w["w"] for w in words if s0 <= w["s"] and w["e"] <= e1).strip()
        if parte:
            blocos.append(parte)
    if not blocos:
        return None
    write_text(dst, "\n".join(blocos))
    return dst


def render(c: Campaign, spec: dict, out_dir: Path, recipe_name: str | None = None, dry: bool = False, version: str = "", broll_md: Path | None = None,
           contact_sheet: bool = False, contact_out: Path | None = None, *, promote: bool = True, slot_dir: Path | None = None, cache_version: str | None = None) -> dict:
    """Renderiza um clipe no layout novo.

    Novo layout (P2):
    - Pasta do clipe: `NNN Título/` (congelada no primeiro render)
    - Versão: `_fontes/<v>/` onde `<v>` = letra única por clipe (a, b, c...)
    - Arquivos em `_fontes/<v>/` com nomes fixos
    - Promoção para raiz após render bem-sucedido: `<receita>-<v>.mp4`, `post.md`
    - `saida.json` registra: version, recipe, mp4_sha1, clip_json_sha1, content_hash, promoted_at,
      previous_version, previous_mp4_sha1, previous_mp4_cache (anterior rebaixada no cache por sha1)
    - Intermediários efêmeros (`.ass`, filtros, track, corpo, score) moram em
      `.clippia/cache/render/<clipe>/<v>/` (com TTL); duráveis ficam em `_fontes/<v>/`.

    Slot de teste (`slot_dir`): render explícito em `_fontes/_tests/<id>/`, sem promoção para raiz,
    sem demote de versão canônica e sem post.yaml/post.md. `cache_version` isola o cache efêmero.
    """
    # Verificar se é layout novo ou legado
    root = output_root(out_dir)
    if root != out_dir:
        logevt.warn("saída dentro da pasta de metadados: usando a pasta do clipe", codigo="out_dir_fontes",
                    de=str(out_dir), para=str(root))
        out_dir = root
    
    layout = layout_of(out_dir)

    # TTL oportunista SÓ do cache efêmero de render (.clippia/cache/render/): barato, tolerante,
    # logado em 1 linha; nunca bloqueia o comando nem toca cortes/ ou cache/mp4.
    _camp_root = getattr(c, "root", None) or campaign_root_of(out_dir)
    _limpos = limpar_cache_render(_camp_root)
    if _limpos:
        logevt.info(f"cache render: {_limpos} versão(ões) efêmera(s) expirada(s) removida(s) "
                    f"(TTL {settings().paths.cache_render_dias}d em .clippia/cache/render)")

    rname_full = recipe_name or spec["recipe"]
    from core.policy import merge_recipe_overrides
    policy = FilePolicy().load(c)
    recipe = recipe_mod.load(rname_full, merge_recipe_overrides(policy.defaults, spec.get("overrides")))
    if contact_sheet:                                                     # prova visual: nem análise nem filtro de loudnorm
        recipe = {**recipe, "audio": {**recipe["audio"], "loudnorm": None}}
    from . import validar
    schema_erros, schema_avisos = validar.split(validar.validate_clip(spec) + validar.validate_recipe(recipe))
    if schema_erros:                                                      # contrato quebrado: falha aqui, com o caminho do campo, não no meio do ffmpeg
        raise SystemExit("contrato inválido (clip.json/receita): " + "; ".join(validar.fmt(f) for f in schema_erros))
    # Alocação de versão CEDO (antes de qualquer intermediário): a letra nova já nasce contando
    # os diretórios `_fontes/<v>/` existentes e a guarda de identidade roda antes de escrever
    # qualquer coisa ou encodar. (cmd_clip passa a versão do _persistir_spec para não realocar.)
    if not version:
        version = next_version(out_dir, output_stem(rname_full, ""))
    rn = output_stem(rname_full, version)                                  # simple, simple-v1, interlude-v1...

    def _resolver_ref(ref: str) -> Path:
        return resolve_broll_file(ref, c, output_root(out_dir), spec.get("episode", ""))

    def _hash_atual() -> str:
        return content_hash(spec, recipe.get("name") or rname_full, recipe.get("version"),
                            asset_digests(spec, _resolver_ref), recipe.get("encode"))

    def _barrar_identica(rotulo: str) -> str:
        h = _hash_atual()
        hit = find_identical_version(out_dir, h, _resolver_ref) if layout == "novo" else None
        if hit:
            hv, hmp4 = hit
            raise SystemExit(f"versão idêntica já existe ({rotulo}): {out_dir.name} {hv} ({hmp4}) — mesmo "
                             f"spec+receita+assets (content_hash). Reaproveite essa versão; nada foi criado nem re-encodado.")
        return h

    spec_content_hash = "" if (dry or contact_sheet) else _barrar_identica("guarda de identidade")
    segs = [tuple(s) for s in spec["segments"]]
    for x, (a0, a1) in enumerate(segs):                      # mesmo tempo de origem tocado duas vezes tornaria triggers/fotos ambíguos
        for b0, b1 in segs[x + 1:]:
            if a0 < b1 and b0 < a1:
                raise SystemExit(f"trechos {a0:.2f}-{a1:.2f} e {b0:.2f}-{b1:.2f} se sobrepõem na origem (unidade repetida?)")
    tl = Timeline(segs, recipe["speed"])
    words = resolve.load_words(c, spec.get("episode", "episodio"))
    src = find_source(c, spec)
    fonts = out_dir / settings().naming.clipes["metadados"]
    fonts.mkdir(parents=True, exist_ok=True)
    # Partição durável/efêmero: intermediários de trabalho (.ass, filtros, logo cortado,
    # track, corpo, análise de loudnorm) vivem no cache efêmero da versão — layout novo;
    # legado segue no flat `_fontes/` (compat). Duráveis continuam em `_fontes/<v>/`.
    _cache_ver = cache_version or version
    work = render_cache_dir(_camp_root, out_dir, _cache_ver) if layout == "novo" else fonts
    work.mkdir(parents=True, exist_ok=True)

    cr = recipe["cut_rules"]
    warns = [validar.fmt(f) for f in schema_avisos]
    if not (cr["min_total_s"] <= tl.final_dur <= cr["max_total_s"]):
        warns.append(f"duração final {tl.final_dur:.1f}s fora de [{cr['min_total_s']}, {cr['max_total_s']}]")
    wm_path = recipe_mod.resolve_path(recipe["watermark"]["file"], c) if recipe["watermark"].get("file") else None
    if policy.marca_dagua == "nenhuma":
        wm = None  # campanha sem logo: não exige marca d'água
    elif wm_path is None or not wm_path.exists():
        raise SystemExit(f"marca d'água ausente ({wm_path}): a campanha reprova clipe sem ela")
    else:
        wm = wm_path
        if recipe["watermark"].get("crop_alpha"):                         # corta a margem transparente do logo (o enquadramento do PNG não vira área vazia na tela)
            wm = trim_alpha(wm_path, work / f"{rn}.logo.png")
    sfx = [{**s, "file": str(recipe_mod.resolve_path(s["file"], c))} for s in spec.get("sfx", recipe["sfx"])]
    for s in sfx:
        if not Path(s["file"]).exists():
            raise SystemExit(f"sfx ausente: {s['file']}")
    pops, w2 = resolve_pops(spec, recipe, words, tl, c)
    warns += w2
    if recipe["pop"].get("enabled", True) and spec.get("auto_people", recipe["pop"].get("auto_people", False)):
        from factories.assets import api
        from core.paths import ASSETS_ROOT
        from . import people
        if "people_pops" not in spec:                              # congela: biblioteca nova não muda clipe já feito
            skip = set()
            for x in list(spec.get("pops", [])) + list(spec.get("triggers", [])):
                try:
                    skip.add(recipe_mod.resolve_path(x["file"], c).resolve().relative_to(ASSETS_ROOT.resolve()).as_posix())
                except ValueError:
                    pass
            spec["people_pops"], spec["people_warnings"] = people.plan_pops_da_campanha(
                c, words, tl, recipe["pop"], skip, [(p["at"], p["at"] + p["duration"]) for p in pops],
                overlay=spec.get("hook", []))
        warns += spec.get("people_warnings", [])
        for p in spec["people_pops"]:
            w_ = check_asset(recipe_mod.resolve_path(p["file"], c))
            warns += [w_] if w_ else []
            pops.append({**p, "file": str(recipe_mod.resolve_path(p["file"], c))})
    if pops and not recipe["pop"].get("enabled", True):
        warns.append(f"receita {rn} desliga o pop: {len(pops)} pop(s) do clip.json ignorados")
        pops = []
    for p in pops:
        if not Path(p["file"]).exists():
            raise SystemExit(f"pop ausente: {p['file']}")

    photos, w3 = resolve_photos(spec, recipe, words, tl, c)
    warns += w3
    vclips, vsrc = [], {}
    if recipe.get("layout", {}).get("type") == "split-video":
        vclips, vsrc, w4 = resolve_video_clips(spec, recipe, words, tl, c)
        warns += w4
    cs = []
    iwins, ifs, _ = validate_interludes(c, spec, recipe=recipe, words=words, tl=tl)
    cwins: list[dict] = []
    if any(f["nivel"] == "ERRO" for f in ifs):
        raise SystemExit("interlúdios inválidos: " + "; ".join(f"[{f['codigo']}] {f['msg']}" for f in ifs if f["nivel"] == "ERRO"))
    warns += [f"[{f['codigo']}] {f['msg']}" for f in ifs]
    ccfg, cov = cards_cfg(recipe)
    if ccfg and spec.get("split_cards"):
        cs, w5 = resolve_cards(spec, recipe, words, tl, c)
        warns += w5
        cs, wtrim = trim_cards(cs, iwins)
        warns += wtrim
        if recipe.get("interludes", {}).get("cards_motion"):          # cartão de motion nunca fica na tela mais que max_card_s (um card de 20 s vira papel de parede)
            mx = float(ccfg.get("max_card_s", 5.0))
            for c_ in cs:
                if c_["end"] - c_["start"] > mx + 1e-6:
                    warns.append(f"[card_longo] cartão «{c_['title'] or c_['eyebrow']}» encurtado {c_['end'] - c_['start']:.1f}s -> {mx:.1f}s")
                    c_["end"] = c_["start"] + mx
        if recipe.get("interludes", {}).get("cards_motion"):         # cartão vira overlay de motion (mesmo idioma visual dos interlúdios) em vez de ASS
            for k, c_ in enumerate(cs):
                cwins.append({"id": f"c{k}", "type": "lower-card@1", "t0": c_["start"], "t1": c_["end"], "dur": c_["end"] - c_["start"],
                              "params": {k2: c_[k2] for k2 in ("kind", "eyebrow", "title", "from", "to") if k2 in c_}})
            cs = []
    ass_name = f"{rn}.ass"
    vpl = spec.get("visual_plan") or {}
    fixes = vpl.get("caption_fixes", {}) if recipe.get("overlay") else {}
    words_cap = advanced.apply_caption_fixes(words, fixes)
    trk, wtrk, track_doc = resolve_track(c, spec, recipe, tl, src, work, rn, legacy_dir=fonts)
    face_anchor = None
    camera_plan = None
    _fa = (recipe.get("captions") or {}).get("face_anchor") or {}
    if _fa.get("enabled") and track_doc is not None:
        from .camera_plan import CameraPlan
        camera_plan = CameraPlan.build(recipe, tl, track_doc)   # plano único do render: legenda + crop + zoom
        face_anchor = camera_plan.anchor()
        _adj = camera_plan.crop_keys()   # modo gaze: o crop recebe as chaves já deslocadas
        if _adj:
            trk = _adj
    write_text(work / ass_name, captions.build_ass(words_cap, tl, recipe, spec.get("hook", []),
                                                   cards_mod.style_lines(recipe["captions"]["font"]) if cs else None,
                                                   cards_mod.ass_events(cs, tl.speed, recipe["canvas"]["w"], ccfg["card_top"], ccfg["card_h"], cov) if cs else None,
                                                   vpl.get("caption_cards") or [], face_anchor=face_anchor))
    ovl, ometa = None, {}
    eng = recipe.get("overlay", {}).get("engine")
    if eng == "hyperframes":
        ovl, bus_sfx, ometa = make_overlay(c, spec, recipe, words, tl, work, rn, src)
        sfx = sfx + bus_sfx
        warns += [f"overlay: {a}" for a in ometa.get("avisos", [])] + ([f"overlay caiu para {ometa['nivel_entregue']}: {ometa.get('erro', '')[:120]}"] if ometa.get("nivel_entregue") != "N3" else [])
    elif eng == "hyperframes-title":
        try:
            ovl, ometa = make_title_overlay(c, spec, recipe, tl, work, rn)
            logevt.step("overlay de título", pack=ometa.get("pack"), cache=ometa.get("cache"),
                        dur_s=ometa.get("dur"), linhas=ometa.get("linhas"))
        except Exception as e:
            ometa = {"erro": str(e)[:200]}
            warns.append(f"overlay título caiu: {ometa['erro']}")
    if iwins or cwins:
        ovl, bus_sfx, ometa = make_interludes(c, spec, recipe, sorted(iwins + cwins, key=lambda w: w["t0"]), tl, work, rn, src)
        sfx = sfx + bus_sfx
        warns += [f"interlúdios: {finding_text(a) if isinstance(a, dict) else a}" for a in (ometa.get("avisos") or [])]
        if ometa.get("nivel_entregue") != "N2":
            warns.append(f"interlúdios caíram para {ometa['nivel_entregue']}: {ometa.get('erro', '')[:120]}")
    broll, music, wx = resolve_extras(spec, recipe, tl, c, output_root(out_dir), broll_md)
    warns += wx
    warns += wtrk
    blocos_sem_rosto = [re.search(r"\[tracking_(?:multirosto|sem_rosto)\] bloco ([\d.]+)-([\d.]+)s fica em cx=[\d.]+ \(padrão\)", w) for w in wtrk]
    sem_rosto = sum(float(m[2]) - float(m[1]) for m in blocos_sem_rosto if m)
    if sem_rosto > 1.5 and not (spec.get("overrides") or {}).get("tracking_sem_rosto_ok"):
        raise SystemExit(f"[tracking_sem_rosto] {sem_rosto:.1f}s do corte sem rosto detectável e sem janela de câmera em cameras.json: o quadro 9:16 cai no centro (cx padrão). Rode o plano de câmeras (cameras.json da campanha) ou "
                         f"tire o trecho do clipe; se for aceitável, marque \"overrides\": {{\"tracking_sem_rosto_ok\": true}} no clip.json. Avisos: {wtrk[:3]}")
    sfx = sfx + [b["sfx"] for b in broll if "sfx" in b]
    pr = probe_video(src)
    if "split" in recipe.get("name", "").lower() and pr["w"] < pr["h"]:
        raise SystemExit(
            f"ERRO: A receita {recipe.get('name')!r} espera um vídeo-fonte horizontal (16:9, source_w > source_h), "
            f"mas a fonte fornecida é vertical (9:16, {pr['w']}x{pr['h']}). "
            f"Use uma receita vertical (ex.: podcasts/cheio/titulo ou simples)."
        )
    
    # Versão já alocada no início (antes dos intermediários); aqui só materializa a pasta durável.
    vdir = Path(slot_dir) if slot_dir else version_dir(out_dir, version)
    vdir.mkdir(parents=True, exist_ok=True)

    # `music_bed` com caminho simples: resolve no render (asset:/synth: continuam no manifesto).
    bed_assets, bed_findings = resolve_bed_assets(recipe, c)
    for f in bed_findings:
        warns.append(finding_text(f))

    plan_findings: list[dict] = []

    def _flush_plan_findings() -> None:
        for f in plan_findings:
            t = finding_text(f)
            if t not in warns:
                warns.append(t)

    def make_plan(measured: dict | None = None) -> "graph.Plan":
        plan = graph.build(recipe, spec, tl, src, ass_name, wm, pops, sfx, spec.get("cameras", []), photos, vclips, ovl,
                           src_w=pr["w"], src_h=pr["h"], broll=broll, music=music, track=trk, loudnorm_measured=measured,
                           assets=bed_assets, track_doc=track_doc, camera_plan=camera_plan)
        _merge_findings(plan_findings, plan.findings)
        return plan

    plan = make_plan()
    _flush_plan_findings()
    write_text(work / f"{rn}.filter.txt", plan.filter)                          # plano de 1 passada, UMA vez só, no efêmero (é o que os snapshots comparam)

    # Guarda de identidade nº2: com o spec efetivo final (pós-congelamentos), antes de gravar/encodar.
    if layout == "novo" and not dry and not contact_sheet:
        spec_content_hash = _barrar_identica("guarda de identidade (spec efetivo)")

    _validar_spec_freeze(spec)

    # Escrever arquivos duráveis em _fontes/<v>/ com nomes fixos (layout novo)
    if layout == "novo":
        # clip.yaml canônico + recipe.yaml resolvida congelada (PRD receitas-yaml-camadas §7.4)
        from core.yamlstrict import write_canonical
        write_canonical(vdir / "clip.yaml", spec)
        write_canonical(vdir / "recipe.yaml", recipe)
    else:
        # Legado: nomes com prefixo da receita
        write_json(vdir / ("clip.json" if not version else f"clip-{version}.json"), spec, indent=1)
        write_json(vdir / f"{rn}.clip.json", spec, indent=1)                      # o conteúdo EXATO desta saída (versões de receitas diferentes não se sobrescrevem)
        write_json(vdir / f"{rn}.recipe.json", recipe, indent=1)

    # falas.txt — texto falado do clipe (um bloco por segmento, juntado com "\n")
    # Novo layout: raiz do clipe (cortes/C##/falas.txt). Legado/slot de teste: _fontes/<v>/falas.txt.
    _falas_na_raiz = (layout == "novo" and not slot_dir)
    falas_dst = (output_root(out_dir) if _falas_na_raiz else vdir) / "falas.txt"
    falas_path = gerar_falas_txt(spec["segments"], words, falas_dst)
    if falas_path:
        logevt.step("falas.txt gravado", target=str(falas_path))

    enc, mp4 = recipe["encode"], ((vdir / f"{rn}.mp4").resolve() if slot_dir else (out_dir / f"{rn}.mp4").resolve())
    body_mp4 = work / f"{rn}.corpo.mp4"
    ln = recipe.get("audio", {}).get("loudnorm")
    info = {"photos": [(round(p["start"], 2), round(p["end"], 2), Path(p["file"]).name) for p in photos], "recipe": rname_full, "mp4": str(mp4), "final_dur": tl.final_dur, "warnings": warns, "pops": len(pops),
            "videos": [(round(v["start"], 2), round(v["end"], 2), v["src_start"], v["src_end"]) for v in vclips],
            "cards": [(round(c["start"], 2), round(c["end"], 2), c["kind"], c["title"] or c["eyebrow"]) for c in cs], "overlay": ometa}
    logevt.step("grafo pronto", receita=rname_full, dur_s=round(tl.final_dur, 2),
                trechos=len(segs), videos=len(vclips), overlay=bool(ovl), seco=bool(dry))
    if dry:                                                                    # dry-run não mede nada (a análise decodifica áudio da fonte)
        return info
    if contact_sheet:
        contact = contact_out or (vdir / "contact.jpg")
        frames = contact_mod.generate(plan, work, contact, tl.final_dur, broll, recipe["canvas"]["fps"])
        contact_mod.save_metadata(contact, spec, recipe, broll_md, frames)
        if music:
            warns.append("prova visual não confere música nem sincronia; confira o áudio no clip-review")
        info.update(mp4=None, contact_sheet=str(contact), contact_frames=frames, cache=False)
        logevt.artifact(contact)
        return info
    filter_name, measured = f"{rn}.filter.txt", None
    if ln:                                                                     # loudnorm de 2 passadas: mede só o áudio e re-monta o filtro com measured_* (linear)
        measured, motivo = measure_loudness(recipe, tl, src, sfx, music, work, rn,
                                            findings_out=plan_findings, assets=bed_assets)
        if measured:
            plan = make_plan(measured)
            _flush_plan_findings()
            filter_name = f"{rn}.filter.final.txt"
            write_text(work / filter_name, plan.filter)
            write_json(vdir / f"{rn}.loudnorm.json", {"medido": measured, "alvo": ln}, indent=1)
            logevt.step("loudnorm 2 passadas: filtro final", target=mp4.name)
        else:
            warns.append(f"[ln_fallback] loudnorm em 1 passada: {motivo}")
            logevt.warn("loudnorm: fallback para 1 passada", codigo="ln_fallback", motivo=motivo, target=mp4.name)
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-stats", "-y"]
    for a in plan.inputs:
        cmd += a
    cmd += ["-/filter_complex", filter_name,                                   # filtro por ARQUIVO (cwd=_fontes): a linha de comando do Windows estoura em ~32 mil caracteres
            "-map", "[v]", "-map", plan.audio_label, "-c:v", "libx264",
            "-preset", enc["preset"], "-crf", str(enc["crf"]), "-pix_fmt", "yuv420p", "-r", str(recipe["canvas"]["fps"]),
            "-c:a", "aac", "-b:a", enc["audio_bitrate"], "-movflags", "+faststart", str(body_mp4 if spec.get("preroll") else mp4)]
    t0 = time.perf_counter()
    try:
        rc = subprocess.call(cmd, cwd=str(work))
        if rc != 0:
            raise SystemExit(f"ffmpeg saiu com código {rc}")
        if spec.get("preroll"):
            prepend_preroll(c, spec, recipe, wm, body_mp4, mp4, work, rn, output_root(out_dir))
            info["final_dur"] = tl.final_dur + float(spec["preroll"]["dur_s"])
    finally:
        # P0-b: o `.corpo.mp4` nunca fica órfão — consumido pelo prepend no sucesso,
        # apagado na falha do ffmpeg/prepend (nada silencioso fica para trás).
        try:
            if body_mp4.exists():
                body_mp4.unlink()
        except OSError:
            pass
    logevt.artifact(mp4, wall_s=round(time.perf_counter() - t0, 1))
    if ln:                                                                     # confere o que saiu (o linear volta ao dinâmico se o pico não deixa fechar)
        vl = verify_loudness(mp4, ln)
        write_json(vdir / f"{rn}.loudnorm.json", {"medido": measured, "alvo": ln, "entregue": vl}, indent=1)
        info["loudnorm"] = vl
        if vl.get("aviso"):
            warns.append(vl["aviso"])
            logevt.warn("volume fora do alvo", codigo="lufs_fora_do_alvo", **{k: vl.get(k) for k in ("lufs_i", "tp")})
    
    # Calcular SHA1s para saida.json
    from core.hashing import sha1_file
    from core.cliplayout import spec_path as _spec_path, spec_sha1 as _spec_sha1
    mp4_sha1 = sha1_file(mp4)
    clip_json_path = _spec_path(vdir)
    clip_json_sha1 = _spec_sha1(clip_json_path) if clip_json_path.exists() else ""

    def _post_no_render(spec_path: Path) -> None:
        """`_fontes/post.yaml` (um por clipe) + `post.md` derivado (F3); nunca derruba o render.

        Existente nunca é sobrescrito (`ensure` só cria); achado vira warning
        `[post_stale]`/`[post_invalido]` e `.md` manual (sem cabeçalho válido)
        fica intacto com `[post_md_manual]`."""
        try:
            creditos = creditos_for(spec, foto_files=[Path(p["file"]) for p in photos],
                                    pop_files=[Path(p["file"]) for p in pops],
                                    broll_files=[Path(b["file"]) for b in broll],
                                    vsrc_credit=vsrc.get("credit"))
            post_do_clipe, _criado, achados = post_io.ensure(c, out_dir, spec, version, spec_path, policy, words, creditos)
        except SystemExit as e:
            warns.append(f"[post_invalido] {e}")
            return
        except Exception as e:
            warns.append(f"[post_invalido] {type(e).__name__}: {e}")
            return
        for f in achados or []:
            cod = str(f.get("codigo") or "post")
            prefixo = "post_invalido" if cod == "post_invalido" else "post_stale" if cod.startswith("post_stale") else cod
            caminho, msg = f.get("caminho") or "", f.get("msg") or ""
            warns.append(f"[{prefixo}] {caminho}: {msg}" if caminho else f"[{prefixo}] {msg}")
        if post_do_clipe is None or any(f.get("codigo") == "post_invalido" for f in (achados or [])):
            return
        try:
            r = post_io.write_md(out_dir, post_do_clipe)
        except Exception as e:
            warns.append(f"[post_invalido] post.md derivado nao gravado: {type(e).__name__}: {e}")
            return
        if not r.get("escrito") and r.get("motivo") == "post_md_manual":
            warns.append(f"[post_md_manual] post.md manual (sem cabecalho valido) nao foi tocado: {out_dir / 'post.md'}")

    # Promoção para raiz (layout novo): move <receita>-<v>.mp4 para raiz do clipe; post.yaml/post.md derivados logo após o saida.json
    if layout == "novo" and promote and not slot_dir:
        # Rebaixa a anterior: MP4 -> cache recuperável por sha1 (sem TTL); o `.md` por
        # versão legado (renders antigos) -> _fontes/<v>/, para sair da raiz.
        # Invariante: exatamente 1 MP4 promovido visível na raiz a partir daqui.
        previous_version = previous_version_in(out_dir, rname_full, skip=version)
        demote_info = demote_previous(out_dir, rname_full, previous_version, campaign_root=_camp_root) or {}

        # Promover nova versão para raiz (a versão já entra no stem: não concatenar de novo)
        promoted_mp4 = promoted_paths(out_dir, rname_full, version)
        if mp4.resolve() != promoted_mp4.resolve():
            shutil.move(str(mp4), str(promoted_mp4))

        # post.yaml/post.md (F3): depois do saida.json, via `_post_no_render` abaixo

        # Escrever saida.json em _fontes/<v>/
        from datetime import datetime
        saida = {
            "schema": "saida/1",
            "version": version,
            "recipe": rn,
            "mp4_sha1": mp4_sha1,
            "clip_json_sha1": clip_json_sha1,
            "spec": clip_json_path.name,
            "content_hash": spec_content_hash,
            "promoted_at": datetime.now().isoformat(timespec="seconds"),
            "previous_version": previous_version,
            "previous_mp4_sha1": demote_info.get("previous_mp4_sha1", ""),
            "previous_mp4_cache": demote_info.get("previous_mp4_cache", ""),
            "layout": "novo"
        }
        write_json(vdir / "saida.json", saida, indent=1)
        _post_no_render(clip_json_path)

        # Atualizar info com caminhos promovidos
        info["mp4"] = str(promoted_mp4)
        info["promoted"] = True
        info["version"] = version
        info["previous_version"] = previous_version
        info["previous_mp4_sha1"] = demote_info.get("previous_mp4_sha1", "")
        info["previous_mp4_cache"] = demote_info.get("previous_mp4_cache", "")
        info["content_hash"] = spec_content_hash
        info["mp4_sha1"] = mp4_sha1
    elif (layout == "novo" and not promote) or slot_dir:
        # Render NÃO promovido (slot de teste / explícito): sem demote, sem promoção para raiz, sem post.
        from datetime import datetime
        saida = {
            "schema": "saida/1",
            "version": version,
            "recipe": rn,
            "mp4_sha1": mp4_sha1,
            "clip_json_sha1": clip_json_sha1,
            "spec": clip_json_path.name,
            "content_hash": spec_content_hash,
            "promoted": False,
            "slot": "test",
            "rendered_at": datetime.now().isoformat(timespec="seconds"),
            "layout": layout or "novo"
        }
        write_json(vdir / "saida.json", saida, indent=1)
        info["mp4"] = str(mp4)
        info["promoted"] = False
        info["version"] = version
        info["content_hash"] = spec_content_hash
        info["mp4_sha1"] = mp4_sha1
        info["slot"] = "test"
    else:
        # Legado: arquivos já estão na raiz; créditos vivem no post.yaml (F3), não mais em `<rn>.creditos.txt`
        legado_spec = vdir / ("clip.json" if not version else f"clip-{version}.json")
        _post_no_render(legado_spec if legado_spec.exists() else clip_json_path)
        info["mp4_sha1"] = mp4_sha1
    
    info["wall_s"] = round(time.perf_counter() - t0, 1)
    
    # Registrar uso de assets (B-roll) no manifesto do episódio
    if layout == "novo" and spec.get("broll"):
        episode = spec.get("episode", "")
        if episode:
            for b in spec["broll"]:
                # Tentar encontrar o asset pelo SHA1 no manifesto do episódio
                # O asset foi baixado via download-asset que já registrou no manifesto
                pass  # O download-asset já faz o registro via --clip
    
    return info