"""Interlúdios de motion sobre o vídeo STANDARD: contrato `interludes/1` no clip.json -> janelas em segundos do vídeo FINAL -> HyperFrames (overlay WebM com alfa) + sons.

  resolve()    âncoras (`seam`, `say`+lead_s, `at_src`) + fim (`say` ou `dur_s`) -> janelas quantizadas em 30 fps. PURO. O áudio nunca para: interlúdio é imagem por cima da fala.
  validate()   achados do pré-voo (ERRO bloqueia o render): âncora, duração, gancho/payoff protegidos, podcast visível >= 60%, texto de tela (marca/IA/japonês), rótulo A-Z, quote literal.
  build_html() janelas -> index.html (1080x1920, fundo transparente, uma cena `.clip` por interlúdio). PURO.
  run()        grava o projeto, roda `check` e `render --format webm` (sem telemetria) e devolve o overlay.
Nada gerado por IA: HTML/SVG/GSAP determinísticos; o mapa é geometria pública (Natural Earth). Pessoa real nunca é desenhada nem animada.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import ai_templates
from . import styles as S
from .catalog import headline_stack, lower_card, map_hop, photo_collage, quote_torn, speech_bubbles, stat_counter, timeline_ruler, title_slam
from .catalog import _papel
from .catalog._common import BASE_CSS

FPS = 30
HF_VERSION = "0.10.2"
HERE = Path(__file__).parent
CATALOG = {"title-slam": {"meta": {**title_slam.META}, "build": title_slam.build, "proof": title_slam.PROOF},
           "map-hop": {"meta": {**map_hop.META}, "build": map_hop.build, "proof": map_hop.PROOF},
           "speech-bubbles": {"meta": {**speech_bubbles.META}, "build": speech_bubbles.build, "proof": speech_bubbles.PROOF},
           "lower-card": {"meta": {**lower_card.META}, "build": lower_card.build, "proof": lower_card.PROOF}}
# catálogo v2 (papel-meio-tom, peças do elements.py): cada tipo tem `check` (validação própria do pré-voo)
for _name, _mod in (("stat-counter", stat_counter), ("quote-torn", quote_torn), ("photo-collage", photo_collage), ("headline-stack", headline_stack), ("timeline-ruler", timeline_ruler)):
    CATALOG[_name] = {"meta": {**_mod.META}, "build": _mod.build, "proof": _mod.PROOF, "check": _mod.check}
BUILTIN_TYPES = tuple(CATALOG)
AI_TEMPLATES, AI_LOAD_ERRORS = ai_templates.load_all()          # tipos DECLARATIVOS escritos por IA (catalog_ai/*.json, contrato interlude-template/1): dados, nunca código
for _n, _t in list(AI_TEMPLATES.items()):
    if _n in BUILTIN_TYPES:                                     # template de IA nunca substitui um tipo escrito à mão
        AI_LOAD_ERRORS.append(f"{_n}: nome de tipo do catálogo escrito à mão; template ignorado")
        AI_TEMPLATES.pop(_n)
        continue
    CATALOG[_n] = ai_templates.catalog_entry(_t)
LABEL_OK = re.compile(r"[A-Z0-9 .,'!?&×x-]*")
BANNED_MOTIFS = ("rising_sun", "kanji", "kana", "torii", "geisha", "kimono", "flag", "heart", "lips")


def q(t: float) -> float:
    return round(t * FPS) / FPS


def _seams(tl) -> list[float]:
    return [(o + (b - a)) / tl.speed for (a, b), o in zip(tl.segments, tl.offsets)][:-1]


def _start(spec: dict, words, tl, find_phrase) -> tuple[float | None, str]:
    if "seam" in spec:
        s = _seams(tl)
        return (s[spec["seam"]] if 0 <= spec["seam"] < len(s) else None), f"emenda {spec['seam']}"
    if "say" in spec:
        src = find_phrase(words, spec["say"], tl.segments, spec.get("occurrence", 1))
        t = None if src is None else tl.to_final(src)
        return (None if t is None else t - spec.get("lead_s", 0.1)), f"say '{spec['say']}'"
    if "at_src" in spec:
        t = tl.to_final(spec["at_src"])
        return t, f"origem {spec['at_src']}"
    return None, "sem âncora"


def resolve(plan: dict, words: list[dict], tl, find_phrase) -> tuple[list[dict], list[dict]]:
    """-> (janelas [{id,type,t0,t1,dur,params,...}], achados). Janela sem âncora achada vira ERRO `interludio_sem_ancora`."""
    out, fs = [], []
    for it in plan.get("items", []):
        t0, how = _start(it["start"], words, tl, find_phrase)
        if t0 is None:
            fs.append({"nivel": "ERRO", "codigo": "interludio_sem_ancora", "t": 0.0, "msg": f"{it['id']}: âncora {how} não achada nos trechos tocados"})
            continue
        e = it.get("end", {})
        if "dur_s" in e:
            t1 = t0 + e["dur_s"]
        else:
            t1, _ = _start(e, words, tl, find_phrase)
            if t1 is None:
                fs.append({"nivel": "ERRO", "codigo": "interludio_sem_ancora", "t": t0, "msg": f"{it['id']}: fim '{e}' não achado"})
                continue
        t0, t1 = q(max(t0, 0.0)), q(min(t1, tl.final_dur))
        w = {**it, "t0": t0, "t1": t1, "dur": q(t1 - t0)}
        fs += _inner_anchors(w, words, tl, find_phrase)
        out.append(w)
    out.sort(key=lambda w: w["t0"])
    return out, fs


def _inner_anchors(w: dict, words, tl, find_phrase) -> list[dict]:
    """Âncoras DENTRO de um interlúdio (catálogo v2): `lines[].say` (headline-stack) vira `_t` (s desde o início da janela); `photo_say` (photo-collage) vira
    `t_src` (segundos de ORIGEM do quadro). Não muda o plano de entrada: a janela recebe params novos."""
    p, fs = w.get("params", {}), []
    if not isinstance(p, dict):
        return fs
    if isinstance(p.get("lines"), list) and any(isinstance(x, dict) and x.get("say") for x in p["lines"]):
        lines = []
        for k, x in enumerate(p["lines"]):
            if isinstance(x, dict) and x.get("say"):
                src = find_phrase(words, x["say"], tl.segments, x.get("occurrence", 1))
                t = None if src is None else tl.to_final(src)
                if t is None:
                    fs.append({"nivel": "ERRO", "codigo": "interludio_sem_ancora", "t": w["t0"], "msg": f"{w['id']}.lines[{k}]: say '{x['say']}' não achado nos trechos tocados"})
                    lines.append(x)
                    continue
                rel = q(t - 0.06 - w["t0"])
                if -0.25 <= rel < 0.1:                                  # dita junto com a abertura da janela: entra no primeiro tempo útil
                    rel = 0.1
                if not 0.0 <= rel <= w["dur"] - 0.35:
                    fs.append({"nivel": "AVISO", "codigo": "interludio_linha_fora", "t": w["t0"], "msg": f"{w['id']}.lines[{k}]: '{x['say']}' cai em {rel:+.2f}s da janela; linha entra no ritmo padrão"})
                    lines.append(x)
                    continue
                lines.append({**x, "_t": rel})
            else:
                lines.append(x)
        w["params"] = p = {**p, "lines": lines}
    if p.get("photo_say") and p.get("t_src") is None:
        src = find_phrase(words, p["photo_say"], tl.segments, p.get("photo_occurrence", 1))
        if src is None:
            fs.append({"nivel": "ERRO", "codigo": "interludio_sem_ancora", "t": w["t0"], "msg": f"{w['id']}: photo_say '{p['photo_say']}' não achado nos trechos tocados"})
        else:
            w["params"] = {**p, "t_src": round(src + 0.35, 3)}
    return fs


def validate(wins: list[dict], plan: dict, tl, played: str, brands: list[str], norm, text_findings) -> list[dict]:
    """Achados do pré-voo dos interlúdios. `played` = fala tocada (para o `quote_say`); `norm` = normalizador de texto (people.tok); `text_findings` = compliance.text_findings (injetados: a motion nunca importa a edit)."""
    cfg, fs, dur = plan.get("limits", {}), [], tl.final_dur
    max_each, max_share, min_vis, gap = cfg.get("max_each_s", 2.5), cfg.get("max_share", 0.30), cfg.get("podcast_visible_min", 0.60), cfg.get("min_gap_s", 3.0)
    hook_end, payoff = cfg.get("hook_protect_s", 2.5), cfg.get("payoff_window", [])
    total = 0.0
    for w in wins:
        t = w["type"].split("@")[0]
        total += w["dur"]
        if t not in CATALOG:
            fs.append({"nivel": "ERRO", "codigo": "interludio_tipo", "t": w["t0"], "msg": f"{w['id']}: tipo '{w['type']}' fora do catálogo ({', '.join(CATALOG)})"})
            continue
        lo, hi = CATALOG[t]["meta"]["dur_s"]
        if w["dur"] > max_each + 1e-6:
            fs.append({"nivel": "ERRO", "codigo": "interludio_longo", "t": w["t0"], "msg": f"{w['id']}: {w['dur']:.2f}s > {max_each}s"})
        elif not (lo - 1e-6 <= w["dur"] <= hi + 1e-6):
            fs.append({"nivel": "AVISO", "codigo": "interludio_duracao", "t": w["t0"], "msg": f"{w['id']}: {w['dur']:.2f}s fora de {lo}-{hi}s do tipo {t}"})
        if w["t0"] < hook_end - 1e-6:
            fs.append({"nivel": "ERRO", "codigo": "interludio_cobre_gancho", "t": w["t0"], "msg": f"{w['id']} começa em {w['t0']:.2f}s, dentro do gancho (0-{hook_end}s)"})
        if payoff and w["t0"] < payoff[1] and w["t1"] > payoff[0]:
            fs.append({"nivel": "ERRO", "codigo": "interludio_cobre_payoff", "t": w["t0"], "msg": f"{w['id']} ({w['t0']:.1f}-{w['t1']:.1f}s) cobre o payoff {payoff[0]:.1f}-{payoff[1]:.1f}s"})
        params = w.get("params", {})
        texts = {f"{w['id']}.{k}": str(v) for k, v in params.items() if isinstance(v, str)}
        for i, b_ in enumerate(params.get("bubbles", [])):
            texts[f"{w['id']}.bubbles[{i}]"] = b_.get("text", "")
            if b_.get("quote_say") and (norm(b_["quote_say"]) not in norm(played) or norm(b_.get("text", "")) != norm(b_["quote_say"])):
                fs.append({"nivel": "ERRO", "codigo": "quote_nao_literal", "t": w["t0"], "msg": f"{w['id']}: balão «{b_.get('text', '')}» não é fala literal do clipe"})
        if isinstance(params.get("counter"), dict):
            texts[f"{w['id']}.counter"] = str(params["counter"].get("label", ""))
        if CATALOG[t].get("check"):                                 # catálogo v2: tamanhos, faixas, fala literal, pessoa real só desliza
            tx, f2 = CATALOG[t]["check"](w["id"], params, w["t0"], {"played": played, "norm": norm, "limits": cfg})
            texts.update(tx)
            fs += f2
        fs += [{**f, "t": w["t0"]} for f in text_findings(texts, set(texts), brands)]
        for k, v in texts.items():
            if not LABEL_OK.fullmatch(v.upper()):
                fs.append({"nivel": "ERRO", "codigo": "rotulo_nao_ingles", "t": w["t0"], "msg": f"{k}: «{v}» fora de A-Z/0-9/pontuação (tudo em inglês, sem japonês)"})
        if CATALOG[t]["meta"].get("ai"):
            tpl = CATALOG[t]["template"]
            fs += [{"nivel": "ERRO", "codigo": "interludio_param", "t": w["t0"], "msg": f"{w['id']}: {e}"} for e in ai_templates.check_params(tpl, params)]
            fs += [{"nivel": f["nivel"], "codigo": "template_" + f["codigo"], "t": w["t0"], "msg": f"{w['id']} ({t}): {f['msg']}"} for f in ai_templates.lint(tpl, brands, norm, text_findings) if f["nivel"] == "ERRO"]
        if t == "map-hop":
            for k in ("from", "to"):
                if str(params.get(k, "")).upper() not in map_hop.PLACES:
                    fs.append({"nivel": "ERRO", "codigo": "interludio_lugar", "t": w["t0"], "msg": f"{w['id']}: lugar '{params.get(k)}' fora de {sorted(map_hop.PLACES)}"})
        if any(m in json.dumps(params).lower() for m in BANNED_MOTIFS):
            fs.append({"nivel": "ERRO", "codigo": "motivo_proibido", "t": w["t0"], "msg": f"{w['id']}: params citam motivo proibido ({', '.join(BANNED_MOTIFS)})"})
    for a, b in zip(wins, wins[1:]):
        if b["t0"] < a["t1"] - 1e-6:
            fs.append({"nivel": "ERRO", "codigo": "interludio_sobreposto", "t": b["t0"], "msg": f"{a['id']} e {b['id']} se sobrepõem"})
        elif b["t0"] - a["t1"] < gap:
            fs.append({"nivel": "AVISO", "codigo": "interludio_colado", "t": b["t0"], "msg": f"{a['id']}→{b['id']}: {b['t0'] - a['t1']:.1f}s entre interlúdios (< {gap}s)"})
    if dur and total / dur > max_share + 1e-6:
        fs.append({"nivel": "ERRO", "codigo": "interludio_excesso", "t": 0.0, "msg": f"interlúdios somam {total:.1f}s = {100 * total / dur:.0f}% do clipe (máx. {100 * max_share:.0f}%)"})
    if dur and (dur - total) / dur < min_vis - 1e-6:
        fs.append({"nivel": "ERRO", "codigo": "podcast_visivel_min", "t": 0.0, "msg": f"podcast visível {100 * (dur - total) / dur:.0f}% < {100 * min_vis:.0f}%"})
    return fs


def build_html(wins: list[dict], dur: float) -> tuple[str, list[dict]]:
    """Janelas -> (index.html, cues de som em segundos do FINAL). Cada interlúdio vira uma cena `.clip` com transições de entrada e saída."""
    css, html, fns, js, cues = BASE_CSS, "", "", "", []
    papel = False
    for w in wins:
        t = w["type"].split("@")[0]
        g = CATALOG[t]["build"](w["id"], w.get("params", {}), w["t0"], w["dur"])
        css += g["css"]
        html += g["html"]
        fns += g.get("fn", "")
        js += "(function(){" + g["js"] + "})();"
        cues += g["cues"]
        papel = papel or bool(g.get("papel"))
    if papel:                                     # catálogo v2: fontes do sistema, textura de papel e `on2` (só quando usado: o HTML dos tipos antigos não muda)
        css += _papel.HEAD_CSS
        fns = _papel.ON2_JS + fns
    var_attrs = ' data-composition-variables=\'' + S.declarations() + '\'' if papel else ''   # só nos tipos v2: HTML dos antigos não muda (cache)
    page = f"""<!doctype html>
<html lang="en"{var_attrs}><head><meta charset="UTF-8"/><meta name="viewport" content="width=1080, height=1920"/>
<script src="assets/vendor/gsap.min.js"></script>
<style>*{{margin:0;padding:0;box-sizing:border-box}}html,body{{width:1080px;height:1920px;overflow:hidden;background:transparent}}
#root{{position:relative;width:1080px;height:1920px;background:transparent;overflow:hidden}}
{css}</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{dur + 0.05:.4f}" data-width="1080" data-height="1920">{html}</div>
<script>
window.__timelines=window.__timelines||{{}};
const tl=gsap.timeline({{paused:true}});
{fns}
{js}
window.__timelines["main"]=tl;tl.seek(0);
</script></body></html>
"""
    return page, sorted(cues, key=lambda c: c["t"])


# ------------------------------------------------------------------ projeto HyperFrames e render
WIN_FONTS = Path(r"C:\Windows\Fonts")


def _sys_fonts(html: str) -> list[Path]:
    """Fontes do sistema que o HTML referencia (catálogo v2: ArialBlack, ImpactF, GeorgiaB, CourierB)."""
    return [WIN_FONTS / fn for fn in _papel.FONTS if f"assets/fonts/{fn}" in html]


def prepare_assets(wins: list[dict], video: Path | None, work: Path, face_boxes: dict | None = None) -> tuple[list[dict], dict[str, Path], list[str]]:
    """photo-collage: assa o recorte em meio-tom do quadro do PRÓPRIO episódio (o vídeo só é lido) e põe `sprite_file` nos params.
    -> (janelas com sprite, {caminho publicado: arquivo local}, avisos). Nome do sprite = sha1(vídeo, t_src, crop): params iguais = mesmo arquivo (cache)."""
    import hashlib
    from . import sprite
    out, assets, warns = [], {}, []
    for w in wins:
        p = w.get("params", {})
        if w["type"].split("@")[0] != "photo-collage" or p.get("sprite_file"):
            out.append(w)
            continue
        if video is None or p.get("t_src") is None:
            warns.append(f"{w['id']}: photo-collage sem vídeo de origem ou sem t_src: moldura sai vazia")
            out.append(w)
            continue
        crop = p.get("crop")
        if not crop:
            fb = (face_boxes or {}).get(str(p.get("ref", "")).lower())
            crop = sprite.auto_crop(fb, photo_collage.PHOTO_ASPECT) if fb else sprite.DEFAULT_CROP
            if not fb:
                warns.append(f"{w['id']}: sem crop e sem face_box para ref '{p.get('ref')}': recorte central padrão")
        name = hashlib.sha1(f"{Path(video).name}|{float(p['t_src']):.3f}|{[round(float(x), 4) for x in crop]}|{sprite.VERSION}".encode()).hexdigest()[:16]
        f = work / "_bake" / f"{name}.png"
        if not f.exists():
            sprite.bake(Path(video), float(p["t_src"]), crop, f)
        rel = f"assets/sprites/{name}.png"
        assets[rel] = f
        out.append({**w, "params": {**p, "crop": list(crop), "sprite_file": rel}})
    return out, assets, warns


def write_project(proj: Path, html: str, assets: dict[str, Path] | None = None) -> None:
    (proj / "assets" / "fonts").mkdir(parents=True, exist_ok=True)
    (proj / "assets" / "vendor").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(HERE / "assets" / "vendor" / "gsap.min.js", proj / "assets" / "vendor" / "gsap.min.js")
    shutil.copyfile(HERE / "assets" / "fonts" / "Caveat-700-latin.woff2", proj / "assets" / "fonts" / "Caveat-700-latin.woff2")
    for f in _sys_fonts(html):
        shutil.copyfile(f, proj / "assets" / "fonts" / f.name)
    for rel, src in (assets or {}).items():
        (proj / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, proj / rel)
    (proj / "index.html").write_text(html, encoding="utf-8")
    (proj / "hyperframes.json").write_text(json.dumps({"$schema": "https://hyperframes.heygen.com/schema/hyperframes.json", "paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"}}, indent=2), encoding="utf-8")
    (proj / "package.json").write_text(json.dumps({"name": proj.name, "private": True, "type": "module"}, indent=2), encoding="utf-8")


def hf(proj: Path, args: list[str], timeout: int) -> subprocess.CompletedProcess:
    env = {**os.environ, "HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1"}
    return subprocess.run(["npx", "--yes", f"hyperframes@{HF_VERSION}", *args], cwd=proj, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, shell=(os.name == "nt"))


def run(proj: Path, do_check: bool = True, workers: int = 2, timeout: int = 1500) -> dict:
    info: dict = {"check_rc": None}
    if do_check:
        r = hf(proj, ["check", "--json"], 600)
        info["check_rc"] = r.returncode
        info["check_tail"] = (r.stdout or r.stderr)[-500:]
    out = proj / "renders" / "overlay.webm"
    out.parent.mkdir(exist_ok=True)
    t0 = time.perf_counter()
    r = hf(proj, ["render", "--format", "webm", "--fps", str(FPS), "--workers", str(workers), "--quiet", "-o", str(out)], timeout)
    info["wall_s"] = round(time.perf_counter() - t0, 1)
    if r.returncode != 0 or not out.exists():
        raise RuntimeError("render do HyperFrames falhou: " + (r.stderr or r.stdout)[-400:])
    info.update({"overlay": str(out), "bytes": out.stat().st_size})
    return info


def cache_key(html: str, assets: dict[str, Path] | None = None) -> str:
    """sha1 do que determina o pixel: HTML da composição + versão do HyperFrames + GSAP + fonte (+ fontes do sistema e sprites quando o HTML os usa).
    Mesmo HTML e mesmos bytes = mesmo overlay (render pulado). Sem assets extras, a chave é a mesma de antes do catálogo v2."""
    import hashlib
    h = hashlib.sha1(html.encode("utf-8"))
    h.update(HF_VERSION.encode())
    for f in (HERE / "assets" / "vendor" / "gsap.min.js", HERE / "assets" / "fonts" / "Caveat-700-latin.woff2"):
        h.update(f.read_bytes())
    for f in _sys_fonts(html):
        h.update(f.read_bytes())
    for rel in sorted(assets or {}):
        h.update(rel.encode())
        h.update(Path(assets[rel]).read_bytes())
    return h.hexdigest()


def snapshot(proj: Path, times: list[float], out: Path, timeout: int = 300) -> list[Path]:
    r = hf(proj, ["snapshot", "--at", ",".join(f"{t:g}" for t in times), "--no-end", "-o", str(out)], timeout)
    if r.returncode != 0:
        raise RuntimeError("snapshot falhou: " + (r.stderr or r.stdout)[-300:])
    return sorted(out.glob("frame-*.png"))
