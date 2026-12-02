"""Tipos de interlúdio DECLARATIVOS escritos por IA: contrato `interlude-template/1` (JSON em motion/catalog_ai/<tipo>.json), somados ao CATALOG sem executar código Python gerado por modelo.

Um template é DADO: html/css/js com placeholders `{{param}}`, `{{ID}}`, `{{T0}}`, `{{DUR}}` e `{{C_TINTA|C_PAPEL|C_ACENTO|C_ALERTA|C_AZUL|C_CIANO}}` (cores do pack).
O CÓDIGO (este módulo) o valida e o monta; o JS só roda dentro do HyperFrames (Chromium do render) e, antes, numa sonda `node:vm` sem rede/arquivos que grava as chamadas de `tl`.
  lint()        achados ERRO/AVISO estáticos: schema, tamanhos, placeholders, tokens proibidos, tags/CSS/fontes, texto A-Z + compliance, zonas (marca d'água, faixa de legenda), fixture `proof`.
  probe_js()    sonda node: o JS roda com `tl`/`gsap` falsos; confere que só há tweens/sets em tempos absolutos dentro de [T0, T0+DUR], seletor com o ID, sem repeat infinito.
  make_build()  template -> função build(pid, params, t0, dur) com o mesmo contrato dos tipos do catálogo (dict html/css/js/cues).
  check_params() valida os parâmetros de um item do clip.json contra a declaração do template.
Zonas (tela 1080x1920): marca d'água do podcast [20,100,350,275] (composta DEPOIS do overlay: nada de texto ali) e faixa da legenda y 1180-1460 (nenhum texto de interlúdio ali).
"""
from __future__ import annotations

import html as _html
import json
import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path

from .catalog._common import BASE_CSS, PACK, plate, transitions

SCHEMA = "interlude-template/1"
HERE = Path(__file__).parent
DIR = HERE / "catalog_ai"
BUILTIN = ("title-slam", "map-hop", "speech-bubbles", "lower-card")
FONTS_OK = {"archivo black", "inter", "caveat", "sans-serif", "serif", "monospace"}
COLOR_KEYS = ("tinta", "papel", "acento", "alerta", "azul", "ciano")
BG_OK = {**{k: PACK[k] for k in COLOR_KEYS}, "kraft": "#9c7a4f"}
HEX_OK = {v.lower() for v in BG_OK.values()} | {"#fff", "#ffffff", "#000", "#000000"}
SOUNDS = ("thud", "pop", "slot_tick", "type_key", "tape_rip", "paper_slide", "marker", "flutter", "whoosh_curto", "whoosh_longo")
WATERMARK = (20, 100, 350, 275)          # x0, y0, x1, y1
CAPTION_BAND = (0, 1180, 1080, 1460)
MAX_LEN = {"html": 6000, "css": 5000, "js": 7000}
TAGS_OK = {"div", "span", "b", "i", "br", "svg", "g", "path", "circle", "ellipse", "rect", "line", "polygon", "polyline", "defs", "text", "tspan", "lineargradient", "radialgradient", "stop", "clippath"}
NAME_RX = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+){0,3}$")
LABEL_OK = re.compile(r"[A-Z0-9 .,'!?&×x-]*")
PH = re.compile(r"\{\{\s*([A-Za-z0-9_]+)\s*\}\}")
RESERVED = {"ID", "T0", "DUR"} | {f"C_{k.upper()}" for k in COLOR_KEYS}
PARAM_NAME = re.compile(r"^[a-z][a-z0-9_]{0,15}$")
FORBID = {
    "js": [r"\bDate\b", r"Math\s*\.\s*random", r"repeat\s*:\s*(-|Infinity|Number)", r"\bfetch\b", r"XMLHttpRequest", r"https?\b", r":\s*//", r"\beval\b", r"\bFunction\b", r"\bimport\b", r"\brequire\b",
           r"setTimeout", r"setInterval", r"requestAnimationFrame", r"innerHTML", r"outerHTML", r"innerText", r"insertAdjacent", r"document\s*\.\s*(?!getElementById\b)", r"<\s*script", r"<\s*link",
           r"\bwindow\b", r"localStorage", r"sessionStorage", r"\bcookie\b", r"\blocation\b", r"\bconstructor\b", r"__proto__", r"\bWorker\b", r"WebSocket", r"globalThis", r"\bprocess\b",
           r"\bwith\s*\(", r"\.src\b", r"\bon(Update|Complete|Start|Repeat|Reverse)\b", r"\btl\s*\.\s*(add|play|pause|timeScale|repeat|yoyo|eventCallback|progress|seek)\b", r"\burl\s*\(", r"\bnew\s+\w*Observer"],
    "html": [r"<\s*(script|link|iframe|img|video|audio|object|embed|style|canvas|form|input|button|a)\b", r"\bsrc\s*=", r"href\s*=", r"\bon\w+\s*=", r"url\s*\((?!\s*['\"]?#)", r"https?\b", r"javascript:", r"data:", r"@import"],
    "css": [r"url\s*\((?!\s*['\"]?#)", r"@import", r"@font-face", r"@keyframes", r"\banimation\b", r"\btransition\b", r"expression\s*\(", r"behavior", r"https?\b", r"filter\s*:\s*url", r"\bmix-blend-mode\b", r"\bbackdrop-filter\b"],
}
SEC_KEYS = {"schema", "name", "version", "descricao", "dur_s", "area", "bg", "entrada", "saida", "grao", "params", "html", "css", "js", "cues", "textos_de_tela", "proof", "autor"}


def _f(nivel, codigo, msg):
    return {"nivel": nivel, "codigo": codigo, "msg": msg}


# ------------------------------------------------------------------ carga
def load_file(f: Path) -> dict:
    return json.loads(f.read_text(encoding="utf-8"))


def load_all(d: Path | None = None) -> tuple[dict[str, dict], list[str]]:
    """-> ({nome: template}, erros de carga). Arquivo ilegível/sem schema é ignorado (e listado); a validação completa é do `lint`."""
    out, errs = {}, []
    for f in sorted((d or DIR).glob("*.json")):
        try:
            t = load_file(f)
            if t.get("schema") != SCHEMA or t.get("name") != f.stem or t["name"] in BUILTIN:
                raise ValueError("schema/name inválido ou colide com tipo do catálogo")
            out[t["name"]] = t
        except Exception as e:
            errs.append(f"{f.name}: {type(e).__name__}: {e}")
    return out, errs


# ------------------------------------------------------------------ parâmetros
def param_defaults(tpl: dict) -> dict:
    return {k: v.get("default") for k, v in tpl.get("params", {}).items()}


def check_params(tpl: dict, params: dict, where: str = "") -> list[str]:
    """Erros (texto) dos parâmetros de um item: faltando, desconhecido, tipo, limites, charset."""
    errs, spec = [], tpl.get("params", {})
    for k in params:
        if k not in spec:
            errs.append(f"{where}parâmetro desconhecido «{k}» (válidos: {', '.join(spec) or 'nenhum'})")
    for k, s in spec.items():
        v = params.get(k, s.get("default"))
        t = s.get("type")
        if v is None:
            errs.append(f"{where}falta o parâmetro «{k}»")
        elif t == "text":
            if not isinstance(v, str) or not v.strip():
                errs.append(f"{where}«{k}» deve ser texto não vazio")
            elif len(v) > s.get("max", 20):
                errs.append(f"{where}«{k}» tem {len(v)} caracteres (máx. {s.get('max', 20)})")
            elif not LABEL_OK.fullmatch(v.upper()):
                errs.append(f"{where}«{k}»: «{v}» fora de A-Z/0-9/pontuação simples (inglês)")
        elif t == "int":
            if isinstance(v, bool) or not isinstance(v, int) or not s.get("min", 0) <= v <= s.get("max", 99):
                errs.append(f"{where}«{k}» deve ser inteiro em {s.get('min', 0)}..{s.get('max', 99)}")
        elif t == "enum":
            if v not in s.get("values", []):
                errs.append(f"{where}«{k}» deve ser um de {s.get('values')}")
        elif t == "color":
            if v not in COLOR_KEYS:
                errs.append(f"{where}«{k}» deve ser uma cor do pack: {', '.join(COLOR_KEYS)}")
    return errs


def _subst(src: str, vals: dict, kind: str, tpl: dict) -> str:
    def one(m):
        k = m.group(1)
        v = vals[k]
        s = tpl.get("params", {}).get(k, {})
        t = s.get("type")
        if k in RESERVED or t in ("int", "enum", "color"):
            return str(v)
        v = str(v).upper()
        if kind == "html":
            return _html.escape(v, quote=True)
        if kind == "js":
            return json.dumps(v, ensure_ascii=False)[1:-1].replace("'", "\\'")
        return ""
    return PH.sub(one, src)


def values_for(tpl: dict, params: dict, pid: str, t0: float, dur: float) -> dict:
    vals = {**param_defaults(tpl), **params}
    for k, s in tpl.get("params", {}).items():
        if s.get("type") == "color":
            vals[k] = PACK[vals[k] if vals[k] in COLOR_KEYS else s.get("default", "tinta")]
    vals.update({"ID": pid, "T0": f"{t0:.4f}", "DUR": f"{dur:.4f}"})
    vals.update({f"C_{k.upper()}": PACK[k] for k in COLOR_KEYS})
    return vals


def fill(tpl: dict, params: dict, pid: str, t0: float, dur: float) -> dict:
    vals = values_for(tpl, params, pid, t0, dur)
    return {k: _subst(tpl.get(k, ""), vals, k, tpl) for k in ("html", "css", "js")}


# ------------------------------------------------------------------ montagem (contrato dos tipos do catálogo)
def make_build(tpl: dict):
    area = tpl.get("area", "full")

    def build(pid: str, p: dict, t0: float, dur: float) -> dict:
        g = fill(tpl, p, pid, t0, dur)
        css = g["css"]
        if "caveat" in css.lower():
            css = ("@font-face{font-family:'Caveat';src:url('assets/fonts/Caveat-700-latin.woff2') format('woff2');font-weight:700}") + css
        pre = f"var T0={t0:.4f},DUR={dur:.4f},ID={json.dumps(pid)};"
        if area == "overlay":
            html = f'<div class="clip scene" id="{pid}" data-start="{t0:.4f}" data-duration="{dur:.4f}" data-track-index="2">{g["html"]}</div>'
            js = pre + g["js"]
        else:
            inner = ('<div class="grain"></div>' if tpl.get("grao", True) else "") + g["html"]
            html = plate(pid, BG_OK.get(tpl.get("bg", "kraft"), BG_OK["kraft"]), inner, t0, dur)
            js = pre + transitions(pid, t0, dur, tpl.get("entrada", "baixo"), tpl.get("saida", "esq")) + g["js"]
        cues = [{"t": t0 + float(c["at"]), "som": c["som"], **({"ganho_db": c["ganho_db"]} if "ganho_db" in c else {})} for c in tpl.get("cues", [])]
        return {"html": html, "css": css, "js": js, "cues": cues}
    return build


def catalog_entry(tpl: dict) -> dict:
    pr = tpl.get("proof", {})
    return {"meta": {"version": tpl["version"], "dur_s": list(tpl["dur_s"]), "params": list(tpl.get("params", {})), "textos_de_tela": list(tpl.get("textos_de_tela", [])),
                     "descricao": tpl.get("descricao", ""), "overlay": tpl.get("area") == "overlay", "ai": True, "area": tpl.get("area", "full")},
            "build": make_build(tpl), "proof": pr, "template": tpl}


# ------------------------------------------------------------------ análise de geometria (zonas)
class _Parse(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.els: list[dict] = []
        self.stack: list[int] = []
        self.bad_tags: set[str] = set()

    def handle_starttag(self, tag, attrs):
        if tag not in TAGS_OK:
            self.bad_tags.add(tag)
        a = dict(attrs)
        st = {}
        for decl in (a.get("style") or "").split(";"):
            if ":" in decl:
                k, v = decl.split(":", 1)
                st[k.strip().lower()] = v.strip()
        self.els.append({"tag": tag, "id": a.get("id", ""), "cls": (a.get("class") or "").split(), "style": st, "parent": self.stack[-1] if self.stack else None, "text": False})
        if tag not in ("br",):
            self.stack.append(len(self.els) - 1)

    def handle_endtag(self, tag):
        if self.stack and self.els[self.stack[-1]]["tag"] == tag:
            self.stack.pop()

    def handle_data(self, data):
        if data.strip() and self.stack:
            self.els[self.stack[-1]]["text"] = True


def _px(v):
    m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)(px)?\s*", v or "")
    return float(m.group(1)) if m else None


def _rules(css: str) -> list[tuple[str, dict]]:
    out = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        d = {}
        for decl in body.split(";"):
            if ":" in decl:
                k, v = decl.split(":", 1)
                d[k.strip().lower()] = v.strip()
        for s in sel.split(","):
            out.append((s.strip(), d))
    return out


def _match(sel: str, el: dict, els: list[dict]) -> bool:
    last = sel.split()[-1] if sel.split() else ""
    last = re.sub(r"::?[\w-]+(\(.*?\))?", "", last)
    if not last or any(c in last for c in "[>+~*"):
        return False
    m = re.fullmatch(r"([a-z0-9]*)((?:[.#][\w-]+)*)", last)
    if not m:
        return False
    tag, rest = m.groups()
    if tag and tag != el["tag"]:
        return False
    for t in re.findall(r"[.#][\w-]+", rest):
        if t[0] == "#" and t[1:] != el["id"]:
            return False
        if t[0] == "." and t[1:] not in el["cls"]:
            return False
    return True


def text_rects(html: str, css: str) -> tuple[list[dict], list[str]]:
    """Elementos com TEXTO PRÓPRIO e retângulo resolvível por CSS (position:absolute + left/top em px; filhos sem posição herdam o retângulo do pai).
    -> (retângulos, nomes de texto sem posição verificável)."""
    p = _Parse()
    p.feed(html)
    rules = _rules(BASE_CSS + css)
    rects: dict[int, tuple[tuple[float, float, float, float], bool]] = {}
    out, unknown = [], []
    for i, el in enumerate(p.els):
        d = {}
        for sel, dd in rules:
            if _match(sel, el, p.els):
                d.update(dd)
        d.update(el["style"])
        par, pres = rects[el["parent"]] if el["parent"] is not None else ((0.0, 0.0, 1080.0, 1920.0), False)
        fs = _px(d.get("font-size", "")) or 40
        cur = (par, pres)
        if d.get("position") == "absolute":
            L, T, W, H = _px(d.get("left")), _px(d.get("top")), _px(d.get("width")), _px(d.get("height"))
            R, B = _px(d.get("right")), _px(d.get("bottom"))
            pw, ph = par[2] - par[0], par[3] - par[1]
            if d.get("inset") in ("0", "0px"):
                L = T = R = B = 0.0
            if L is None and R is not None and W is not None:
                L = pw - R - W
            if T is None and B is not None and H is not None:
                T = ph - B - H
            if W is None and L is not None and R is not None:
                W = pw - L - R
            if H is None and T is not None and B is not None:
                H = ph - T - B
            if H is None:
                H = fs * 1.2
            if W is None and L is not None:
                W = max(pw - L, 0) if d.get("text-align") == "center" else fs * 0.62 * 12
            cur = ((par[0] + L, par[1] + T, par[0] + L + W, par[1] + T + H), True) if None not in (L, T, W, H) else (par, False)
        rects[i] = cur
        if el["text"]:
            name = el["id"] or ".".join(el["cls"]) or el["tag"]
            (out.append({"el": name, "rect": cur[0]}) if cur[1] else unknown.append(name))
    return out, unknown


def _hit(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def zone_findings(tpl: dict, params: dict) -> list[dict]:
    g = fill(tpl, params, "pz", 0.0, float(tpl["dur_s"][1]))
    rects, unknown = text_rects(g["html"], g["css"])
    fs = []
    for r in rects:
        if _hit(r["rect"], WATERMARK):
            fs.append(_f("ERRO", "texto_na_marca_dagua", f"elemento de texto «{r['el']}» ocupa {tuple(int(x) for x in r['rect'])}, dentro da zona da marca d'água {WATERMARK}"))
        if _hit(r["rect"], CAPTION_BAND):
            fs.append(_f("ERRO", "texto_na_faixa_de_legenda", f"elemento de texto «{r['el']}» ocupa y {int(r['rect'][1])}-{int(r['rect'][3])}, dentro da faixa da legenda y {CAPTION_BAND[1]}-{CAPTION_BAND[3]}"))
    if unknown:
        fs.append(_f("AVISO", "posicao_nao_verificada", f"texto sem posição absoluta em px verificável ({', '.join(unknown[:4])}); use position:absolute com left/top/width/height em px"))
    return fs


# ------------------------------------------------------------------ lint estático
def _texts_of(html: str) -> list[str]:
    html = PH.sub("X", re.sub(r"<[^>]+>", "\u0001", html))
    return [t.strip() for t in html.split("\u0001") if t.strip() and t.strip() != "X"]


def lint(tpl: dict, brands: list[str] | None = None, norm=None, text_findings=None, deep: bool = True) -> list[dict]:
    """Achados do template. `text_findings`/`brands` são injetados (a motion nunca importa a edit). deep=False: só o que é barato e imprescindível (usado no pré-voo)."""
    F: list[dict] = []
    E = lambda c, m: F.append(_f("ERRO", c, m))   # noqa: E731
    W = lambda c, m: F.append(_f("AVISO", c, m))  # noqa: E731
    if not isinstance(tpl, dict) or tpl.get("schema") != SCHEMA:
        return [_f("ERRO", "schema", f"schema deve ser «{SCHEMA}»")]
    name = tpl.get("name", "")
    if not isinstance(name, str) or not NAME_RX.fullmatch(name) or name in BUILTIN:
        E("nome", f"name «{name}» inválido (kebab minúsculo, até 4 partes, e fora de {', '.join(BUILTIN)})")
    extra = set(tpl) - SEC_KEYS
    if extra:
        W("campos_extra", f"campos ignorados: {sorted(extra)}")
    if not isinstance(tpl.get("version"), int):
        E("version", "version deve ser inteiro")
    d = tpl.get("dur_s")
    if not (isinstance(d, list) and len(d) == 2 and all(isinstance(x, (int, float)) for x in d) and 0.8 <= d[0] < d[1] <= 2.5):
        E("dur_s", "dur_s deve ser [min, max] com 0.8 <= min < max <= 2.5 (limite da receita: 2,5 s por interlúdio)")
        return F
    if tpl.get("area", "full") not in ("full", "overlay"):
        E("area", "area deve ser 'full' ou 'overlay'")
    if tpl.get("area", "full") == "full" and tpl.get("bg", "kraft") not in BG_OK:
        E("bg", f"bg deve ser um de {sorted(BG_OK)} (placa de tom médio: o logo preto e branco da marca d'água não pode sumir)")
    if tpl.get("entrada", "baixo") not in ("baixo", "dir", "esq") or tpl.get("saida", "esq") not in ("esq", "cima", "baixo"):
        E("transicao", "entrada em baixo|dir|esq e saida em esq|cima|baixo")
    # --- params
    ps = tpl.get("params", {})
    if not isinstance(ps, dict) or len(ps) > 8:
        E("params", "params deve ser objeto com até 8 parâmetros")
        return F
    for k, s in ps.items():
        if not PARAM_NAME.fullmatch(k) or k in RESERVED or not isinstance(s, dict):
            E("params", f"parâmetro «{k}» inválido (minúsculo/underscore, <= 16 letras, não reservado)")
            continue
        t = s.get("type")
        if t not in ("text", "int", "enum", "color"):
            E("params", f"«{k}»: type deve ser text|int|enum|color")
        elif t == "text" and not (isinstance(s.get("max"), int) and 1 <= s["max"] <= 40):
            E("params", f"«{k}»: text exige max (1..40)")
        elif t == "enum" and not (isinstance(s.get("values"), list) and s["values"] and all(isinstance(v, str) and re.fullmatch(r"[a-z0-9_-]{1,16}", v) for v in s["values"])):
            E("params", f"«{k}»: enum exige values (minúsculas/dígitos/-/_, <= 16)")
        elif t == "int" and not all(isinstance(s.get(x), int) for x in ("min", "max")):
            E("params", f"«{k}»: int exige min e max inteiros")
        if "default" not in s:
            E("params", f"«{k}» sem default")
        else:
            F += [_f("ERRO", "params_default", e) for e in check_params({"params": {k: s}}, {})]
    # --- tamanho, placeholders, tokens
    for sec in ("html", "css", "js"):
        src = tpl.get(sec)
        if not isinstance(src, str) or not src.strip():
            if sec != "css":
                E(sec, f"{sec} ausente")
            continue
        if len(src) > MAX_LEN[sec]:
            E("tamanho", f"{sec} com {len(src)} caracteres (máx. {MAX_LEN[sec]})")
        for ph in set(PH.findall(src)):
            if ph not in ps and ph not in RESERVED:
                E("placeholder", f"{sec}: {{{{{ph}}}}} desconhecido (use os params declarados, ID, T0, DUR, C_*)")
            elif ph in ps and ps[ph].get("type") == "text" and sec == "css":
                E("placeholder", f"{sec}: texto {{{{{ph}}}}} não pode ir no CSS")
        for rx in FORBID[sec]:
            m = re.search(rx, src, re.I if sec != "js" else 0)
            if m:
                E("token_proibido", f"{sec}: «{m.group(0)}» é proibido (casa com /{rx}/)")
    if any(f["nivel"] == "ERRO" for f in F):
        return F
    # --- html/css/fontes/cores
    p = _Parse()
    p.feed(tpl["html"])
    if p.bad_tags:
        E("tag", f"tags fora da lista: {sorted(p.bad_tags)} (permitidas: {sorted(TAGS_OK)})")
    if not re.search(r"\{\{ID\}\}", tpl["html"]):
        E("id", "o html deve usar ids com {{ID}} (ex.: id=\"{{ID}}-titulo\")")
    for sel, _ in _rules(PH.sub(lambda m: "@@" + m.group(1) + "@@", tpl.get("css", ""))):
        if "@@ID@@" not in sel:
            E("css_escopo", f"seletor «{sel[:50]}» sem {{{{ID}}}} (todo seletor deve começar com #{{{{ID}}}})")
    blob = tpl.get("css", "") + " " + tpl["html"]
    fams = [f for decl in re.findall(r"font-family\s*:\s*([^;}]+)", blob) for f in decl.split(",")]
    fams += [n for decl in re.findall(r"(?<![-\w])font\s*:\s*([^;}]+)", blob) for n in re.findall(r"['\"]([^'\"]+)['\"]", decl)]
    for f in fams:
        f = f.strip().strip("'\" ").lower()
        if f and f not in FONTS_OK:
            E("fonte", f"fonte «{f}» fora de 'Archivo Black', 'Inter', 'Caveat'")
    for h in set(re.findall(r"#[0-9a-fA-F]{3,8}\b", tpl.get("css", "") + " " + tpl["html"])):
        if h.lower() not in HEX_OK:
            W("cor_fora_do_pack", f"cor {h} fora do pack (use {{{{C_*}}}} ou {sorted(HEX_OK)[:4]}...)")
    # --- textos
    lits = _texts_of(tpl["html"])
    brands = brands or []
    for t in lits:
        if not LABEL_OK.fullmatch(t.upper()):
            E("texto", f"texto literal «{t}» fora de A-Z/0-9/pontuação (inglês, sem japonês)")
    if text_findings:
        texts = {f"literal{i}": t for i, t in enumerate(lits)}
        pr = tpl.get("proof", {}).get("params", {})
        texts.update({f"proof.{k}": str(v) for k, v in pr.items() if isinstance(v, str)})
        texts.update({f"default.{k}": str(s.get("default")) for k, s in ps.items() if s.get("type") == "text"})
        F += [_f(f["nivel"], f["codigo"], f["msg"]) for f in text_findings(texts, set(texts), brands) if f["nivel"] == "ERRO"]
    ban = ("rising_sun", "kanji", "kana", "torii", "geisha", "kimono", "flag", "heart", "lips")
    if any(b in (tpl["html"] + tpl.get("css", "") + tpl["js"] + json.dumps(tpl.get("proof", {}))).lower() for b in ban):
        E("motivo_proibido", f"template cita motivo proibido ({', '.join(ban)})")
    # --- cues
    for c in tpl.get("cues", []):
        if not isinstance(c, dict) or c.get("som") not in SOUNDS or not isinstance(c.get("at"), (int, float)) or not 0 <= c["at"] <= d[1] or not isinstance(c.get("ganho_db", 0), (int, float)):
            E("cue", f"cue inválido {c}: som em {SOUNDS}, at em 0..{d[1]}")
    if len(tpl.get("cues", [])) > 6:
        E("cue", "no máximo 6 cues")
    tdt = tpl.get("textos_de_tela", [])
    if not isinstance(tdt, list) or any(x not in ps or ps[x].get("type") != "text" for x in tdt):
        E("textos_de_tela", "textos_de_tela deve listar parâmetros do tipo text")
    # --- proof
    pr = tpl.get("proof")
    if not isinstance(pr, dict) or not isinstance(pr.get("params"), dict) or not isinstance(pr.get("dur"), (int, float)) or not isinstance(pr.get("at"), list) or len(pr["at"]) < 2:
        E("proof", "proof = {dur, params, at:[t1,t2,...]} (>= 2 instantes)")
        return F
    if not d[0] <= pr["dur"] <= d[1] or any(not isinstance(t, (int, float)) or not 0 <= t <= pr["dur"] for t in pr["at"]):
        E("proof", f"proof.dur deve estar em {d} e proof.at dentro de 0..dur")
    F += [_f("ERRO", "proof_params", e) for e in check_params(tpl, pr["params"], "proof: ")]
    tx = [(k, s) for k, s in ps.items() if s.get("type") == "text"]
    if tx and not any(len(str(pr["params"].get(k, ""))) >= 0.7 * s["max"] for k, s in tx):
        E("proof_curta", "a fixture proof deve usar, em ao menos um texto, ~70% ou mais do máximo permitido (pior caso de layout)")
    if any(pr["params"].get(k) == s.get("default") for k, s in ps.items() if s.get("type") == "text"):
        W("proof_igual_default", "proof reusa o texto default: a fixture deveria ter parâmetros DIFERENTES dos de uso (prova de reuso)")
    if not any(f["nivel"] == "ERRO" for f in F):
        F += zone_findings(tpl, pr["params"])
    return F


# ------------------------------------------------------------------ sonda do JS (node:vm, sem rede nem arquivos)
PROBE_JS = r"""
const vm=require('vm');let raw='';process.stdin.on('data',d=>raw+=d).on('end',()=>{
const inp=JSON.parse(raw);const calls=[];const errs=[];
function rec(m,pi,vi){return function(){const a=Array.from(arguments);const vars=a[vi]||{};
 calls.push({m:m,sel:typeof a[0]==='string'?a[0]:null,pos:a[pi],dur:vars&&typeof vars.duration==='number'?vars.duration:(m==='set'?0:0.5),repeat:vars&&vars.repeat,keys:Object.keys(vars||{}),ease:vars&&vars.ease||null});return tl;}}
const tl={to:rec('to',2,1),from:rec('from',2,1),fromTo:rec('fromTo',3,2),set:rec('set',2,1),call:function(fn,p,pos){calls.push({m:'call',sel:null,pos:pos,dur:0,repeat:0,keys:[],ease:null});return tl;}};
const gsap={set:function(sel,v){calls.push({m:'gset',sel:typeof sel==='string'?sel:null,pos:0,dur:0,repeat:0,keys:Object.keys(v||{}),ease:null});},
 to:function(){errs.push('gsap.to fora da timeline');},from:function(){errs.push('gsap.from fora da timeline');},fromTo:function(){errs.push('gsap.fromTo fora da timeline');},timeline:function(){errs.push('gsap.timeline');},utils:{random:function(){errs.push('gsap.utils.random');return 0;}}};
const el={style:{},textContent:''};
const ctx={tl:tl,gsap:gsap,document:{getElementById:function(){return el;}},Math:Math,JSON:JSON,parseInt:parseInt,parseFloat:parseFloat,Number:Number,String:String,Array:Array,Object:Object};
let ok=true,error='';
try{vm.runInNewContext('(function(){'+inp.js+'})()',ctx,{timeout:1500});}catch(e){ok=false;error=String(e&&e.message||e).slice(0,200);}
process.stdout.write(JSON.stringify({ok:ok,error:error,errs:errs,calls:calls}));});
"""


def probe_js(tpl: dict, params: dict, t0: float = 10.0) -> list[dict]:
    """Roda o JS preenchido (ID 'pp', T0=10) com tl/gsap falsos e confere tempos/seletores. -> achados."""
    dur = float(tpl["dur_s"][1])
    g = fill(tpl, params, "pp", t0, dur)
    pre = f"var T0={t0:.4f},DUR={dur:.4f},ID=\"pp\";"
    try:
        r = subprocess.run(["node", "-e", PROBE_JS], input=json.dumps({"js": pre + g["js"]}), capture_output=True, text=True, timeout=20, encoding="utf-8")
        d = json.loads(r.stdout)
    except Exception as e:
        return [_f("AVISO", "sonda_js", f"sonda node indisponível ({type(e).__name__}); só a validação estática valeu")]
    F = []
    if not d["ok"]:
        F.append(_f("ERRO", "js_quebra", f"o JS lançou exceção na sonda: {d['error']}"))
    F += [_f("ERRO", "js_gsap", e) for e in d["errs"]]
    calls = d["calls"]
    if d["ok"] and not [c for c in calls if c["m"] in ("to", "from", "fromTo")]:
        F.append(_f("ERRO", "js_sem_tween", "nenhum tl.to/from/fromTo: um interlúdio precisa se mover"))
    for c in calls:
        if c["m"] == "gset":
            continue
        if c["m"] != "gset" and c["sel"] is not None and "pp" not in c["sel"]:
            F.append(_f("ERRO", "js_seletor", f"tl.{c['m']}(\"{c['sel']}\") fora do escopo: todo seletor deve conter o ID do interlúdio ({{{{ID}}}})"))
        pos = c["pos"]
        if not isinstance(pos, (int, float)):
            F.append(_f("ERRO", "js_posicao", f"tl.{c['m']}(\"{c['sel']}\") sem posição numérica absoluta (último argumento = T0+x)"))
            continue
        if pos < t0 - 1e-3 or pos > t0 + dur + 1e-3:
            F.append(_f("ERRO", "js_fora_da_janela", f"tl.{c['m']}(\"{c['sel']}\") em {pos - t0:+.2f}s do T0, fora de 0..{dur:.2f}s (use T0+x)"))
        elif c["m"] in ("to", "from", "fromTo") and pos + c["dur"] > t0 + dur + 0.05:
            F.append(_f("ERRO", "js_estoura", f"tl.{c['m']}(\"{c['sel']}\") termina em {pos + c['dur'] - t0:.2f}s, depois do fim do interlúdio ({dur:.2f}s)"))
        rp = c.get("repeat")
        if rp is not None and (not isinstance(rp, (int, float)) or rp < 0 or rp > 8):
            F.append(_f("ERRO", "js_repeat", f"repeat inválido ({rp}); use 0..8 finito"))
    F.append({"nivel": "INFO", "codigo": "sonda", "msg": "ok", "n_tweens": len([c for c in calls if c["m"] in ("to", "from", "fromTo")]),
              "props": sorted({k for c in calls for k in c.get("keys", [])}), "eases": sorted({c.get("ease") for c in calls if isinstance(c.get("ease"), str)})})
    return F
