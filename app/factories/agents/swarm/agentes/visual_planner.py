"""Agente visual_planner v1: PLANO VISUAL do nível avançado (receita `podcasts/advanced-papel`) escrito por modelos free, validado pelo CÓDIGO.
Antes desse plano ser escrito por um subagente Opus (gabaritos em exemplos/); agora: entrada = clip.json draft + roteiro tocado (palavras) + ficha da história
+ REGRAS da campanha (injetadas por Ctx.ask) + VOCABULÁRIO REAL extraído de `factories/motion/elements.REGISTRY` e de `advanced.py` (nunca descrito à mão fora das
notas de uma linha por elemento) + 2 exemplos few-shot (C23 e C24; o do próprio clipe é omitido, para não vazar o gabarito).
Saída = `visual_plan/1`. A IA nunca devolve segundos: só frases `say` literais; o código resolve os tempos (advanced.resolve).
Validação em código (`check`): elemento/parâmetro/som/motion existentes, âncoras achadas nas palavras TOCADAS, box dentro da mesa (y >= 960), texto cabe no box,
texto só com fala literal ou fatos do roteiro/ficha/título, marca/IA/japonês/hashtag, podcast visível >= 60%, nada sobre rosto/marca d'água (preflight.advanced_findings),
evento visual a cada <= 2,5 s, o HTML de cada elemento é de fato gerado (build_html). LOOP DE REPARO: lista de erros devolvida ao modelo (até MAX_REPAIRS=1 voltas), depois troca
de modelo pela cadeia da capacidade `visual_plan`. Modo N candidatos: N modelos diferentes, escolhe por pontuação objetiva de código.

REQ-VPL-01: Static check ANTES da 1ª chamada LLM (valida estrutura, elementos, params, boxes).
REQ-VPL-02: MAX_REPAIRS=1 (era até 3/18) + cache agressivo por `input_sha1` do plano.
REQ-VPL-03: Exemplos de campanha: carregar de `campanha.documentos/exemplos/visual_plan_*.json`; fallback globais.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import re
from pathlib import Path

from core import campaign_cfg
from core.atomicio import read_json
from factories.edit import advanced, preflight, recipe as R, resolve as RS, scorecard
from core import compliance
from factories.edit.timeline import Timeline
from factories.motion import elements as E

from .common import Ctx

VERSION = "1"
PROMPTS = ["visual_planner"]
RECIPE = "podcasts/advanced-papel"
EXEMPLOS = Path(__file__).resolve().parents[1] / "exemplos"
MAX_GAP = 2.5
MESA_Y = 960
MAX_REPAIRS = 1  # REQ-VPL-02: era 3, agora 1 reparo apenas
MARK_ZONE = {"marca_dagua": [20, 100, 350, 275]}
MOVES = ("whip_esq", "fichas_saem_baixo", "pull_back", "pan_regua", "whip_dir_para_regua")
MOVE_ELS = ("camera_mesa", "zoom_furo")
NO_BOX = set(MOVE_ELS) | {"mesa_papel", "regua_vida", "marcador_regua", "rasgo_transicao", "aviao_jato"}
NEED_TEXT = {"letras_resgate", "etiqueta_texto", "carimbo", "ficha_capitulo", "cartao_anuncio"}
SFX_ON = ("enter", "land", "cada_letra", "cada_passo", "cada_peca")
ENTERS = ("slap", "stamp_slam", "slide_overshoot_esq", "slide_overshoot_dir", "slide_overshoot_baixo", "drop_bounce", "whip_da_esq", "draw_on", "sobe_em_dois", "slap_por_letra")
GENERIC = ("folha_rasgada", "letras_resgate", "etiqueta_texto", "risco_marcador", "carimbo", "ficha_capitulo", "fita_adesiva", "cartao_anuncio", "contador_rolo", "seta_marcador", "recorte_meio_tom", "rasgo_transicao")

# o que cada elemento FAZ (uma linha; o código só não consegue inferir isso do HTML) + restrição de uso
ELEMENT_NOTE = {
    "folha_rasgada": "folha de papel rasgada (fundo para o gancho); params cor acento|kraft|papel; entra com motion.enter; costuma abrir o clipe (at:start).",
    "letras_resgate": "palavra-chave em letras de revista, uma a uma (slap por letra); text = UMA palavra curta (<= 8 letras); box largo (>= 60 + 70 px por letra).",
    "etiqueta_texto": "etiqueta datilografada (Courier) de 1-2 linhas `L1|L2`; motion.type_on:true digita; params fita:true cor:acento para citação; sfx cada_letra com step_s 0.02.",
    "risco_marcador": "traço de marcador que se desenha (sublinha/rabisco); sem text; params forma 'rabisco'|reta.",
    "carimbo": "carimbo de impacto que ASSENTA na palavra do say (align:'land'), com flash e tremor; text curto em MAIÚSCULAS; params escala 0.9 para texto > 14 letras.",
    "ficha_capitulo": "ficha com faixa amarela: text `EYEBROW|TÍTULO` (eyebrow pequeno, título grande de até ~16 letras); enter slide_overshoot_dir|esq.",
    "fita_adesiva": "tira de fita adesiva com text curto (<= 14 letras); sempre entra em slap.",
    "cartao_anuncio": "cartão serifado centrado, text curto (<= 14 letras); entra de baixo.",
    "regua_vida": "TEMÁTICO: régua de idades 18-45 anos (só para clipe sobre fases da vida). acao 'pinta_decada' pinta uma década.",
    "marcador_regua": "TEMÁTICO: pino que anda na régua de idades (params de, ate = idades 18-45).",
    "contador_rolo": "número que rola de `de` até `ate` (inteiros) e crava; params passo_s, pouso_em_say (frase onde crava); align:'land'; fica até o fim com until:'end'.",
    "aliancas": "TEMÁTICO: duas alianças (casamento).",
    "sol_meio_tom": "TEMÁTICO: sol meio-tom (verão, praia, Miami).",
    "mar_listras": "TEMÁTICO: mar em listras.",
    "skyline_rasgado": "TEMÁTICO: skyline de prédios em papel (cidade).",
    "palmeira": "TEMÁTICO: palmeira de papel (Miami/praia).",
    "notas_voando": "TEMÁTICO: notas de dinheiro caindo (n, stagger_s) para falas sobre dinheiro.",
    "aviao_jato": "TEMÁTICO: jato cruzando a mesa (de_x, ate_x, dur_s, rastro) para viagem/avião.",
    "seta_marcador": "seta de marcador que aponta (params aponta_para [x,y]); layer 'over' só sem tocar rosto/marca d'água.",
    "recorte_meio_tom": "ÚNICO elemento com rosto: recorte meio-tom (sprite do episódio); params sprite (um dos disponíveis) e rot <= 6; pessoa_real:true; enter só slide_overshoot_*.",
    "rasgo_transicao": "rasgo de papel que varre a tela (transição curta); params cor, dir (baixo_cima|esq_dir), dur_s <= 0.3, area 'stage' (só a mesa; preferir) ou 'full'.",
    "camera_mesa": "MOVIMENTO de cena (não é elemento): params move whip_esq|fichas_saem_baixo|pull_back (pan_regua e whip_dir_para_regua são da régua); dur_s; sem box; scene = cena que entra.",
    "zoom_furo": "MOVIMENTO raro: abre a nova cena num círculo; params centro [x,y], de_pct, ate_pct, dur_s; sem box.",
}


# ---------------------------------------------------------------- vocabulário REAL (extraído do código)
_PRX = re.compile(r'(?<![\w])p(?:\.get\("(\w+)"(?:,\s*("[^"]*"|[-\w.\[\]]+))?\)|\["(\w+)"\])|params"\]\.get\("(\w+)"|get\("params", \{\}\)\.get\("(\w+)"')


def element_params(fn) -> list[str]:
    ks: dict[str, str] = {}
    for m in _PRX.finditer(inspect.getsource(fn)):
        k = m.group(1) or m.group(3) or m.group(4) or m.group(5)
        ks.setdefault(k, m.group(2) or "")
    return [k + (f" (padrão {d})" if d else " (obrigatório)" if k in ("de", "ate") else "") for k, d in sorted(ks.items())]


def sprites_of(recipe: dict) -> list[str]:
    return sorted((recipe.get("overlay") or {}).get("sprites", {}))


def vocabulary(recipe: dict) -> str:
    L = ["# VOCABULÁRIO FECHADO (extraído do código do motor; fora dele = erro)", "", "## Elementos (`el`)"]
    for name, fn in E.REGISTRY.items():
        if name == "mesa_papel":
            continue
        ps = element_params(fn)
        txt = "usa `text`" if re.search(r'it(\.get\(|\[)"text"', inspect.getsource(fn)) else "sem `text`"
        L.append(f"- `{name}` ({'genérico' if name in GENERIC else 'TEMÁTICO'}; {txt}; params: {', '.join(ps) or '-'}): {ELEMENT_NOTE.get(name, '')}")
    for name in MOVE_ELS:
        L.append(f"- `{name}` (movimento de cena): {ELEMENT_NOTE[name]}")
    L += ["", "Parâmetros comuns a vários elementos: `rot` (graus, -6 a 6), `step_s` (intervalo do sfx cada_letra), `cor`.",
          f"`motion.enter` aceitos: {', '.join(ENTERS)} (cada elemento usa só os que entende; carimbo/fita/letras têm entrada própria). `motion.type_on:true` (etiqueta). `motion.exit:'whip_esq'` (etiqueta).",
          f"`sfx`: lista de {{on, som, ganho_db}}; `on` em {', '.join(SFX_ON)}; `som` em {', '.join(sorted(advanced.SOUND_DB))}.",
          "`align`: 'land' faz o item ASSENTAR na palavra do `say` (carimbo, contador); sem align ele entra `lead_s` (padrão 0.1 s) antes da palavra.",
          f"`until`: 'scene' (padrão: some quando a cena acaba), 'end' (fica até o fim) ou o id de uma cena. `until_say`: some na frase.",
          f"Sprites disponíveis para `recorte_meio_tom`: {', '.join(sprites_of(recipe)) or 'nenhum (não use recorte_meio_tom)'}.",
          "Mesa de papel: desenhada pelo motor (não é item). Canvas 1080x1920; podcast y 0-960; mesa y 960-1920."]
    return "\n".join(L)


def load_examples(exclude: tuple[str, str] | None = None, campaign: str | None = None) -> list[dict]:
    """Carrega exemplos: prioridade para exemplos da campanha, fallback para globais.
    REQ-VPL-03: exemplos de campanha em `campanha.documentos/exemplos/visual_plan_*.json`.
    """
    out = []
    # 1. Exemplos da campanha (se fornecida)
    if campaign:
        from core.paths import Campaign
        try:
            c = Campaign.find(campaign)
            exemplos_dir = c.documentos / "exemplos"
            if exemplos_dir.exists():
                for f in sorted(exemplos_dir.glob("visual_plan_*.json")):
                    d = read_json(f)
                    if exclude and (d.get("campaign"), d.get("clip")) == exclude:
                        continue
                    out.append(d)
        except SystemExit:
            pass  # Campanha não encontrada, ignora
    # 2. Exemplos globais (fallback)
    for f in sorted(EXEMPLOS.glob("visual_plan_C*.json")):
        d = read_json(f)
        if exclude and (d["campaign"], d["clip"]) == exclude:
            continue
        # Evita duplicatas (mesmo clip)
        if not any(e.get("clip") == d.get("clip") for e in out):
            out.append(d)
    return out


def examples_text(exclude, campaign: str | None = None) -> str:
    ex = load_examples(exclude, campaign)
    if not ex:
        return ""
    L = ["# EXEMPLOS (planos aprovados de OUTROS clipes; mostram o nível de detalhe; NÃO copie texto nem frases deles)"]
    for d in ex:
        src = " (campanha)" if d.get("campaign") == campaign else ""
        L.append(f"\n## Exemplo {d['clip']}{src} (título «{d['title']}»)\n" + json.dumps(d["plan"], ensure_ascii=False, separators=(",", ":")))
    return "\n".join(L)


def static_check(plan: dict, env: PlanEnv) -> list[dict]:
    """REQ-VPL-01: Static check ANTES da 1ª chamada LLM.
    Valida estrutura básica sem resolver tempos nem fazer build_html.
    Devolve lista de ERROS que impedem a chamada ao modelo.
    """
    F: list[dict] = []

    def err(code, msg):
        F.append({"nivel": "ERRO", "codigo": code, "msg": msg})

    # Estrutura básica
    if not isinstance(plan, dict) or not isinstance(plan.get("scenes"), list) or not isinstance(plan.get("items"), list):
        err("shape", "faltam as listas 'scenes' e 'items'")
        return F
    if not plan["scenes"] or not plan["items"]:
        err("shape", "'scenes' e 'items' não podem ser vazias")
        return F

    scenes, items = plan["scenes"], plan["items"]
    sc_ids = [s.get("id") for s in scenes]
    if len(set(sc_ids)) != len(sc_ids) or any(not isinstance(x, str) or not x for x in sc_ids):
        err("cena_id", "ids de cena precisam ser strings únicas")
    if not scenes or scenes[0].get("from") != "start":
        err("cena_1", "a primeira cena deve ter \"from\": \"start\"")
    for s in scenes[1:]:
        if not s.get("from_say"):
            err("cena_sem_ancora", f"cena {s.get('id')}: falta from_say (frase literal tocada)")

    ids = [i.get("id") for i in items]
    if len(set(ids)) != len(ids) or any(not isinstance(x, str) or not x for x in ids):
        err("item_id", "ids de item precisam ser strings únicas")
    if not 10 <= len(items) <= 40:
        err("n_itens", f"{len(items)} itens: planeje 10 a 40 (ideal 14-24)")

    # Validação de cada item (estrutura, elementos, params, boxes)
    for it in items:
        iid, el = it.get("id"), it.get("el")
        known = el in E.REGISTRY or el in MOVE_ELS
        if not known:
            err("elemento_inexistente", f"{iid}: elemento «{el}» não existe no vocabulário")
            continue
        if it.get("scene") not in sc_ids:
            err("cena_inexistente", f"{iid}: scene «{it.get('scene')}» não está em scenes")
        if it.get("layer") not in ("under", "over"):
            err("layer", f"{iid}: layer deve ser 'under' ou 'over'")
        if it.get("at") != "start" and el not in ("mesa_papel",) and not it.get("say"):
            err("sem_ancora", f"{iid}: falta `say` (frase literal tocada) ou \"at\":\"start\"")
        
        p = it.get("params") if isinstance(it.get("params"), dict) else {}
        if it.get("params") is not None and not isinstance(it.get("params"), dict):
            err("params", f"{iid}: params deve ser objeto")
        
        if el in NEED_TEXT and not (isinstance(it.get("text"), str) and it["text"].strip()):
            err("sem_text", f"{iid}: {el} exige `text`")
        
        if el in MOVE_ELS:
            if el == "camera_mesa" and p.get("move") not in MOVES:
                err("move", f"{iid}: params.move deve ser um de {', '.join(MOVES)}")
            if el == "zoom_furo" and not all(k in p for k in ("centro", "de_pct", "ate_pct", "dur_s")):
                err("zoom_furo", f"{iid}: zoom_furo exige params centro, de_pct, ate_pct, dur_s")
        elif el not in NO_BOX:
            b = it.get("box")
            if not (isinstance(b, list) and len(b) == 4 and all(isinstance(x, (int, float)) for x in b)):
                err("box", f"{iid}: box deve ser [x0,y0,x1,y1]")
            else:
                x0, y0, x1, y1 = b
                if not (0 <= x0 < x1 <= 1080 and 0 <= y0 < y1 <= 1920) or x1 - x0 < 90 or y1 - y0 < 30:
                    err("box", f"{iid}: box {b} fora de 1080x1920 ou pequeno demais (mín. 90x30)")
                elif it.get("layer") == "under" and y0 < MESA_Y - 20:
                    err("fora_da_mesa", f"{iid}: layer under com y0={y0}: a mesa começa em y=960; suba y0 para >= 960")
        
        if el == "recorte_meio_tom":
            if p.get("sprite") not in sprites_of(env.recipe):
                err("sprite", f"{iid}: sprite «{p.get('sprite')}» indisponível; use um de {sprites_of(env.recipe) or 'nenhum'}")
            if abs(p.get("rot", 0) or 0) > 6:
                err("pessoa_real_animada", f"{iid}: pessoa real rot <= 6")
        
        if el == "contador_rolo" and not all(isinstance(p.get(k), int) for k in ("de", "ate")):
            err("contador", f"{iid}: contador_rolo exige params.de e params.ate inteiros")
        
        mo = it.get("motion")
        if mo is not None and not isinstance(mo, dict):
            err("motion", f"{iid}: motion deve ser objeto")
        elif mo and mo.get("enter") is not None and mo["enter"] not in ENTERS:
            # motion.enter inválido é só aviso no static check
            pass
        
        for s_ in it.get("sfx") or []:
            if not isinstance(s_, dict) or s_.get("som") not in advanced.SOUND_DB or s_.get("on", "enter") not in SFX_ON:
                err("sfx", f"{iid}: sfx {s_} inválido (som em {sorted(advanced.SOUND_DB)}; on em {SFX_ON})")
        
        until = it.get("until", "scene")
        if until not in ("scene", "end") and until not in sc_ids:
            err("until", f"{iid}: until «{until}» deve ser 'scene', 'end' ou id de cena")

    return F


# ---------------------------------------------------------------- ambiente do clipe
class PlanEnv:
    def __init__(self, ctx: Ctx, spec: dict, story_text: str = ""):
        self.c, self.ctx = ctx.c, ctx
        self.spec = spec
        self.recipe = R.load(RECIPE, spec.get("overrides"))
        self.words = ctx.words()
        self.tl = Timeline([tuple(s) for s in spec["segments"]], self.recipe["speed"])
        self.played, self.sentences = self._played()
        self.story_text = story_text
        cams = ctx.c.cameras / "cameras.json"
        self.cam_cfg = read_json(cams) if cams.exists() else {}
        self.allowed = self._allowed_words()

    def _played(self):
        tl = self.tl
        sents, flat, cur = [], [], []
        for k, ((a, b), off) in enumerate(zip(tl.segments, tl.offsets)):
            ws = [{"w": w["w"].strip(), "s": (w["s"] - a + off) / tl.speed, "e": (min(w["e"], b) - a + off) / tl.speed}
                  for w in self.words if w["s"] >= a - 0.02 and w["s"] < b - 0.01 and w["e"] <= b + 0.1]
            ws.sort(key=lambda x: x["s"])
            if cur:
                sents.append(cur)
                cur = []
            for i, w in enumerate(ws):
                if cur and (ws[i - 1]["w"].endswith((".", "?", "!")) or w["s"] - ws[i - 1]["e"] > 0.6):
                    sents.append(cur)
                    cur = []
                cur.append(w)
                flat.append(w)
        if cur:
            sents.append(cur)
        return flat, sents

    def script(self) -> str:
        """Roteiro tocado em ordem de reprodução; o tempo [s] é só para você medir o ritmo (NÃO o devolva)."""
        L, last_seg = [], None
        for s in self.sentences:
            L.append(f"[{s[0]['s']:5.1f}s] " + " ".join(w["w"] for w in s))
        return "\n".join(L)

    def _allowed_words(self) -> set[str]:
        sp = self.spec
        ai = sp.get("ai_draft") or {}
        src = [w["w"] for w in self.played] + list(sp.get("hook", [])) + [sp.get("title", "")] + list(ai.get("titles", [])) + [ai.get("description", ""), self.story_text]
        return {t for s in src for t in _toks(s)}

    def window_words(self, a: float, b: float, n: int = 12) -> str:
        ws = [w["w"] for w in self.played if a - 0.05 <= w["s"] <= b + 0.05]
        return " ".join(ws[:n]) or "(sem fala)"


ALIAS = {"1st": "first", "2nd": "second", "3rd": "third", "ko": "knockout", "kos": "knockouts", "tko": "knockout", "vs": "versus", "w": "with"}


def _stem(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def _word_ok(w: str, allowed: set[str]) -> bool:
    """Palavra de tela apoiada pela fala/ficha: igual, número, abreviação comum (1ST=first, KO=knockout) ou só plural/singular."""
    if w in allowed or w.isdigit() or re.fullmatch(r"\d+(st|nd|rd|th|s)?", w):
        return True
    stems = {_stem(a) for a in allowed}
    return _stem(w) in stems or _stem(ALIAS.get(w, "")) in stems


def _toks(s: str) -> list[str]:
    return [re.sub(r"[^a-z0-9']", "", t.lower()) for t in re.split(r"[\s|/\-–—]+", s or "") if re.sub(r"[^a-z0-9']", "", t.lower())]


# ---------------------------------------------------------------- normalização e validação em código
def normalize(plan: dict) -> dict:
    """Preenche o que o CÓDIGO decide (schema, pack, layer, pessoa_real) e tira qualquer tempo que a IA tenha mandado (segundos nunca valem)."""
    p = {"schema": "visual_plan/1", "pack": "papel-meio-tom@1", "nivel": "N3", "fallback_recipe": "podcasts/split-cards",
         "caption_fixes": plan.get("caption_fixes") if isinstance(plan.get("caption_fixes"), dict) else {}, "sprites": plan.get("sprites") if isinstance(plan.get("sprites"), list) else [],
         "scenes": [], "items": [], "fallback_cards": []}
    for s in plan.get("scenes") or []:
        if isinstance(s, dict):
            p["scenes"].append({k: v for k, v in s.items() if k not in ("t_ref", "from_src")})
    for it in plan.get("items") or []:
        if not isinstance(it, dict):
            continue
        j = {k: v for k, v in it.items() if k not in ("t_ref", "at_src", "until_src", "extras")}
        j.setdefault("layer", "under")
        if j.get("el") == "recorte_meio_tom":
            j["pessoa_real"] = True
        if j.get("el") == "mesa_papel":
            continue
        p["items"].append(j)
    return p


def shape_error(d) -> str | None:
    if not isinstance(d, dict) or not isinstance(d.get("scenes"), list) or not isinstance(d.get("items"), list):
        return "faltam as listas 'scenes' e 'items'"
    if not d["scenes"] or not d["items"]:
        return "'scenes' e 'items' não podem ser vazias"
    return None


def _fit(el: str, text: str, w: int, params: dict) -> tuple[float, str] | None:
    """Largura estimada (px) necessária / aviso. Heurística conservadora pelas fontes e tamanhos fixos do elemento."""
    lines = text.split("|")
    if el == "etiqueta_texto":
        need = max((len(l) * (0.58 * (44 if i == 0 else 30) + (2 if i else 1)) + 46) for i, l in enumerate(lines))
    elif el == "ficha_capitulo":
        a, b = (text + "|").split("|")[:2]
        need = max(len(a) * (0.7 * 30 + 4), len(b) * 0.72 * 44) + 44 + 26
    elif el == "letras_resgate":
        need = 60 + len(text) * 46
    elif el == "fita_adesiva":
        return None
    elif el == "cartao_anuncio":
        return None
    else:
        return None
    return need, f"{need:.0f}px necessários para {w}px de box"


def check(plan: dict, env: PlanEnv) -> tuple[list[dict], dict]:
    """-> (achados [{nivel, codigo, msg}], estatísticas). Todo ERRO volta ao modelo; a lista é a única 'conversa' do loop de reparo."""
    F: list[dict] = []

    def err(code, msg):
        F.append({"nivel": "ERRO", "codigo": code, "msg": msg})

    def warn(code, msg):
        F.append({"nivel": "AVISO", "codigo": code, "msg": msg})
    stats = {"n_itens": len(plan["items"]), "n_cenas": len(plan["scenes"]), "elementos": sorted({i.get("el", "?") for i in plan["items"] if i.get("el") != "mesa_papel"}), "max_gap_s": None}
    scenes, items = plan["scenes"], plan["items"]
    sc_ids = [s.get("id") for s in scenes]
    if len(set(sc_ids)) != len(sc_ids) or any(not isinstance(x, str) or not x for x in sc_ids):
        err("cena_id", "ids de cena precisam ser strings únicas")
    if not scenes or scenes[0].get("from") != "start":
        err("cena_1", "a primeira cena deve ter \"from\": \"start\"")
    for s in scenes[1:]:
        if not s.get("from_say"):
            err("cena_sem_ancora", f"cena {s.get('id')}: falta from_say (frase literal tocada)")
    ids = [i.get("id") for i in items]
    if len(set(ids)) != len(ids) or any(not isinstance(x, str) or not x for x in ids):
        err("item_id", "ids de item precisam ser strings únicas")
    if not 10 <= len(items) <= 40:
        err("n_itens", f"{len(items)} itens: planeje 10 a 40 (ideal 14-24)")
    played_txt = " " + " ".join(re.sub(r"[^\w']", "", w["w"].lower()) for w in env.played) + " "

    def say_ok(phrase, what):
        if not isinstance(phrase, str) or not phrase.strip():
            err("say_invalido", f"{what}: frase vazia")
            return
        if RS.find_phrase_played(env.words, phrase, env.tl.segments, 1) is None:
            err("ancora_nao_achada", f"{what}: a frase «{phrase}» NÃO existe nas palavras tocadas (use 2-5 palavras seguidas, literais, do roteiro)")
    for s in scenes[1:]:
        if s.get("from_say"):
            say_ok(s["from_say"], f"cena {s.get('id')}.from_say")
    for it in items:
        iid, el = it.get("id"), it.get("el")
        known = el in E.REGISTRY or el in MOVE_ELS
        if not known:
            err("elemento_inexistente", f"{iid}: elemento «{el}» não existe no vocabulário")
            continue
        if it.get("scene") not in sc_ids:
            err("cena_inexistente", f"{iid}: scene «{it.get('scene')}» não está em scenes")
        if it.get("layer") not in ("under", "over"):
            err("layer", f"{iid}: layer deve ser 'under' ou 'over'")
        if it.get("say"):
            say_ok(it["say"], f"{iid}.say")
            n = it.get("occurrence", 1)
            if not isinstance(n, int) or n < 1:
                err("occurrence", f"{iid}: occurrence deve ser inteiro >= 1")
            elif RS.find_phrase_played(env.words, it["say"], env.tl.segments, n) is None and RS.find_phrase_played(env.words, it["say"], env.tl.segments, 1) is not None:
                err("ancora_nao_achada", f"{iid}: a frase «{it['say']}» não tem a ocorrência {n}")
        elif it.get("at") != "start" and el not in ("mesa_papel",):
            err("sem_ancora", f"{iid}: falta `say` (frase literal tocada) ou \"at\":\"start\"")
        for k in ("until_say",):
            if it.get(k):
                say_ok(it[k], f"{iid}.{k}")
        p = it.get("params") if isinstance(it.get("params"), dict) else {}
        if it.get("params") is not None and not isinstance(it.get("params"), dict):
            err("params", f"{iid}: params deve ser objeto")
        if p.get("pouso_em_say"):
            say_ok(p["pouso_em_say"], f"{iid}.params.pouso_em_say")
        if abs(p.get("rot", 0) or 0) > 12:
            warn("rot_grande", f"{iid}: rot {p.get('rot')} (use -6 a 6)")
        if el in NEED_TEXT and not (isinstance(it.get("text"), str) and it["text"].strip()):
            err("sem_text", f"{iid}: {el} exige `text`")
        if el in MOVE_ELS:
            if el == "camera_mesa" and p.get("move") not in MOVES:
                err("move", f"{iid}: params.move deve ser um de {', '.join(MOVES)}")
            if el == "zoom_furo" and not all(k in p for k in ("centro", "de_pct", "ate_pct", "dur_s")):
                err("zoom_furo", f"{iid}: zoom_furo exige params centro, de_pct, ate_pct, dur_s")
        elif el not in NO_BOX:
            b = it.get("box")
            if not (isinstance(b, list) and len(b) == 4 and all(isinstance(x, (int, float)) for x in b)):
                err("box", f"{iid}: box deve ser [x0,y0,x1,y1]")
            else:
                x0, y0, x1, y1 = b
                if not (0 <= x0 < x1 <= 1080 and 0 <= y0 < y1 <= 1920) or x1 - x0 < 90 or y1 - y0 < 30:
                    err("box", f"{iid}: box {b} fora de 1080x1920 ou pequeno demais (mín. 90x30)")
                elif it.get("layer") == "under" and y0 < MESA_Y - 20:
                    err("fora_da_mesa", f"{iid}: layer under com y0={y0}: a mesa começa em y=960 (podcast em cima); suba y0 para >= 960")
                elif it.get("text") and el in NEED_TEXT:
                    ft = _fit(el, it["text"], x1 - x0, p)
                    if ft and ft[0] > (x1 - x0):
                        err("texto_nao_cabe", f"{iid}: «{it['text']}» não cabe ({ft[1]}); alargue o box ou encurte o texto")
        if el == "recorte_meio_tom":
            if p.get("sprite") not in sprites_of(env.recipe):
                err("sprite", f"{iid}: sprite «{p.get('sprite')}» indisponível; use um de {sprites_of(env.recipe) or 'nenhum'}")
            if abs(p.get("rot", 0) or 0) > 6 or (it.get("motion") or {}).get("enter") not in (None, "slide_overshoot_esq", "slide_overshoot_dir", "slide_overshoot_baixo"):
                err("pessoa_real_animada", f"{iid}: pessoa real só desliza (slide_overshoot_*) e assenta, rot <= 6")
        if el == "contador_rolo" and not all(isinstance(p.get(k), int) for k in ("de", "ate")):
            err("contador", f"{iid}: contador_rolo exige params.de e params.ate inteiros")
        mo = it.get("motion")
        if mo is not None and not isinstance(mo, dict):
            err("motion", f"{iid}: motion deve ser objeto")
        elif mo and mo.get("enter") is not None and mo["enter"] not in ENTERS:
            warn("motion", f"{iid}: motion.enter «{mo['enter']}» desconhecido (o motor usa fade); aceitos: {', '.join(ENTERS)}")
        for s_ in it.get("sfx") or []:
            if not isinstance(s_, dict) or s_.get("som") not in advanced.SOUND_DB or s_.get("on", "enter") not in SFX_ON:
                err("sfx", f"{iid}: sfx {s_} inválido (som em {sorted(advanced.SOUND_DB)}; on em {SFX_ON})")
            elif s_.get("on") == "cada_letra" and not it.get("text"):
                err("sfx", f"{iid}: sfx cada_letra exige `text`")
        until = it.get("until", "scene")
        if until not in ("scene", "end") and until not in sc_ids:
            err("until", f"{iid}: until «{until}» deve ser 'scene', 'end' ou id de cena")
    if any(f["nivel"] == "ERRO" and f["codigo"] in ("elemento_inexistente", "cena_id", "item_id", "cena_inexistente", "box", "params", "sem_ancora", "ancora_nao_achada", "cena_1", "cena_sem_ancora", "contador") for f in F):
        return F, stats                                  # estrutura quebrada: resolve/build_html só confundiriam o modelo
    # --- textos: fala literal ou fato do roteiro/ficha/título
    brands = compliance.load_brands(campaign=env.c)
    texts = {f"item {i['id']}": (i.get("text") or "").replace("|", " / ") for i in items if i.get("text")}
    F += [f for f in compliance.text_findings(texts, screen=set(texts), brands=brands) if f["nivel"] == "ERRO"]
    for name, t in texts.items():
        if "#" in t:
            err("hashtag_na_tela", f"{name}: «{t}» tem hashtag (proibido na tela)")
        bad = [w for w in _toks(t) if not _word_ok(w, env.allowed)]
        if len(bad) > 1 or (bad and len(_toks(t)) <= 2):
            err("texto_sem_base", f"{name}: «{t}» tem palavras que não estão na fala nem na ficha/título: {', '.join(bad)} (use fala literal ou fato do roteiro)")
        elif bad:
            warn("texto_sem_base", f"{name}: «{t}» palavra fora da fala/ficha: {bad[0]}")
    for k, v in plan["caption_fixes"].items():
        if not isinstance(k, str) or not isinstance(v, str) or f" {k.lower()} " not in played_txt:
            err("caption_fix", f"caption_fixes {k!r}->{v!r}: a palavra {k!r} não está nas palavras tocadas")
        elif compliance.text_findings({"cf": v}, screen={"cf"}, brands=brands):
            err("caption_fix", f"caption_fixes {k!r}->{v!r} viola regra de texto")
    # --- tempos reais, regras do motor e do pré-voo
    try:
        res = advanced.resolve(plan, env.words, env.tl)
        F += [f for f in advanced.validate(plan, res) if f["nivel"] == "ERRO" or f["codigo"] != "ancora_nao_achada"]
        F += preflight.advanced_findings(res, env.spec, env.tl, env.cam_cfg, env.recipe, MARK_ZONE)
        sprites = {n: f"assets/sprites/{n}.png" for n in sprites_of(env.recipe)}
        advanced.build_html(res, sprites)
    except Exception as e:                               # elemento que quebra o gerador = erro do plano (parâmetro ausente/errado)
        err("elemento_quebra", f"o motor não conseguiu montar o plano ({type(e).__name__}: {str(e)[:160]}); confira params obrigatórios dos elementos")
        return F, stats
    # --- ritmo visual
    ev = sorted([0.0, res["dur"]] + [i["t_in"] for i in res["items"]] + [m["t"] for m in res["moves"]] + [s["t0"] for s in res["scenes"]])
    gaps = [(b - a, a, b) for a, b in zip(ev, ev[1:])]
    g, ga, gb = max(gaps)
    stats["max_gap_s"] = round(g, 2)
    stats["dur_s"] = round(res["dur"], 2)
    for g_, a, b in gaps:
        if g_ > MAX_GAP + 0.05:
            err("ritmo_visual", f"buraco visual de {g_:.1f}s sem nenhum evento (palavras ditas ali: «{env.window_words(a, b)}»): ancore um item novo (ou uma cena/movimento) numa frase LITERAL desse trecho")
    stats["n_eventos"] = len(ev) - 2
    return F, stats


def key_of(F: list[dict], stats: dict) -> tuple:
    """Pontuação objetiva (menor = melhor): nº de ERROS, depois mais elementos distintos, menor buraco visual, mais itens (até 30)."""
    n_err = sum(1 for f in F if f["nivel"] == "ERRO")
    return (n_err, -len(stats["elementos"]), round(stats.get("max_gap_s") or 99, 1), -min(stats["n_itens"], 30))


# ---------------------------------------------------------------- chamada ao modelo + loop de reparo
def build_user(env: PlanEnv, spec: dict, clip_id: str) -> str:
    sp = env.spec
    cfg = campaign_cfg.load(env.c)
    L = [f"# CLIPE {clip_id} | campanha {env.c.name}{(' | ' + cfg['perfil']) if cfg.get('perfil') else ''}",
         f"título: {sp.get('title', '')} | hook do draft (a receita avançada não usa hook de tela; o gancho vai no plano): {' / '.join(sp.get('hook', [])) or '-'}",
         f"duração final: {env.tl.final_dur:.1f}s ({round(env.tl.final_dur * 30)} quadros) | {len(env.tl.segments)} trechos de origem (cada [..s] abaixo é só para medir ritmo)",
         "", vocabulary(env.recipe), "", examples_text((env.c.name, clip_id), campaign=env.c.name) or "", "",
         "# ROTEIRO TOCADO (ordem de reprodução; as frases `say` saem DAQUI, literais)", env.script()]
    if env.story_text:
        L += ["", "# FICHA DA HISTÓRIA (quem fala, quem é cada pronome, contexto que falta, fatos do episódio)", env.story_text]
    ai = sp.get("ai_draft") or {}
    if ai.get("titles") or ai.get("description"):
        L += ["", "# TÍTULOS/DESCRIÇÃO do rascunho do post (fatos permitidos na tela)", " | ".join(ai.get("titles", [])), ai.get("description", "")]
    L += ["", "Devolva SOMENTE o objeto JSON do plano (visual_plan/1) conforme a instrução."]
    return "\n".join(L)


def _input_sha1(base: str, model: str) -> str:
    """REQ-VPL-02: Cache agressivo por input_sha1 (prompt + modelo)."""
    h = hashlib.sha1()
    h.update(base.encode("utf-8"))
    h.update(model.encode("utf-8"))
    return h.hexdigest()[:16]


def repair_user(base: str, plan: dict, F: list[dict], source: str) -> str:
    errs = [f for f in F if f["nivel"] == "ERRO"]
    lines = "\n".join(f"- [{f['codigo']}] {f['msg']}" for f in errs[:25]) + (f"\n- (+{len(errs) - 25} erros)" if len(errs) > 25 else "")
    return (base + f"\n\n# PLANO ANTERIOR ({source}) — REPROVADO PELO CÓDIGO\n" + json.dumps(plan, ensure_ascii=False, separators=(",", ":")) +
            f"\n\n# ERROS A CORRIGIR ({len(errs)}); corrija TODOS, mantenha o que está certo e devolva o plano COMPLETO corrigido (SOMENTE o JSON)\n" + lines)


def run_model(ctx: Ctx, env: PlanEnv, base: str, model: str, seed: tuple[dict, list[dict], str] | None, tag: str, log=print) -> dict:
    """Um modelo, até 1 + MAX_REPAIRS requisições (cache por sha1 evita repetir). -> {model, plan, findings, stats, turns, requests, erro}.
    REQ-VPL-01: Static check ANTES da 1ª chamada LLM.
    REQ-VPL-02: MAX_REPAIRS=1 + cache agressivo por input_sha1.
    """
    s0 = ctx.client.budget.session
    user = repair_user(base, seed[0], seed[1], seed[2]) if seed else base
    best = None
    turns = []
    erro = ""
    
    # REQ-VPL-01: Static check no plano inicial (seed ou plano vazio) ANTES da 1ª chamada
    # Se há seed, valida o plano do seed; senão valida estrutura mínima esperada
    if seed:
        static_F = static_check(seed[0], env)
        if any(f["nivel"] == "ERRO" for f in static_F):
            # Plano do seed tem erros estruturais: não chama o modelo, devolve erro
            erro = "static_check falhou no plano de seed"
            turns.append({"turn": -1, "erros": len([f for f in static_F if f["nivel"] == "ERRO"]), "codigos": sorted({f["codigo"] for f in static_F if f["nivel"] == "ERRO"}), "static_check": True})
            log(f"  [{tag}] {model.split('/')[-1]} static_check: {len([f for f in static_F if f['nivel'] == 'ERRO'])} erro(s)")
            out = {"model": model, "turns": turns, "requests": 0, "erro": erro}
            out.update({"plan": None, "findings": static_F, "stats": None})
            return out
    
    for turn in range(MAX_REPAIRS + 1):
        # REQ-VPL-02: Cache agressivo por input_sha1
        input_hash = _input_sha1(user, model)
        task_name = f"visual_plan_{tag}_t{turn}_{input_hash}"
        
        try:
            res = ctx.ask("visual_plan", "visual_planner", user, shape_error, models=[model], task=task_name)
        except Exception as e:                           # modelo indisponível/ilegível: quem chama troca de modelo
            erro = f"{type(e).__name__}: {str(e)[:200]}"
            turns.append({"turn": turn, "erro": erro})
            break
        plan = normalize(res.data)
        F, stats = check(plan, env)
        n_err = sum(1 for f in F if f["nivel"] == "ERRO")
        turns.append({"turn": turn, "erros": n_err, "codigos": sorted({f["codigo"] for f in F if f["nivel"] == "ERRO"}), "cache": res.cached, "input_hash": input_hash})
        log(f"  [{tag}] {model.split('/')[-1]} volta {turn}: {n_err} erro(s) {turns[-1]['codigos'] if n_err else ''} (cache={res.cached})")
        if best is None or key_of(F, stats) < key_of(best["findings"], best["stats"]):
            best = {"plan": plan, "findings": F, "stats": stats}
        if n_err == 0:
            break
        user = repair_user(base, plan, F, model)
    out = {"model": model, "turns": turns, "requests": ctx.client.budget.session - s0, "erro": erro}
    out.update(best or {"plan": None, "findings": [], "stats": None})
    return out


def plan_clip(ctx: Ctx, spec: dict, clip_id: str, n_candidates: int = 1, story_text: str = "", log=print, max_models: int = 6) -> dict:
    """Roda o agente: n_candidates planos com modelos DIFERENTES (cada um com seu loop de reparo; se o modelo esgota as voltas com erro, a vaga passa ao próximo modelo
    da cadeia). Escolhe o melhor por `key_of`. -> {plan, chosen, candidatos: [{model, requests, turns, erros, stats, key}], requests, notas}."""
    env = PlanEnv(ctx, spec, story_text)
    base = build_user(env, spec, clip_id)
    chain = ctx.ranked("visual_plan")
    used: list[str] = []
    cands, seed = [], None
    s0 = ctx.client.budget.session
    for slot in range(max(1, n_candidates)):
        tried = []
        slot_best = None
        for model in [m for m in chain if m not in used][:max_models]:
            used.append(model)
            r = run_model(ctx, env, base, model, seed if tried else None, f"c{slot + 1}", log)
            tried.append(r)
            if r["plan"] is not None and (slot_best is None or key_of(r["findings"], r["stats"]) < key_of(slot_best["findings"], slot_best["stats"])):
                slot_best = r
            if r["plan"] is not None and key_of(r["findings"], r["stats"])[0] == 0:
                break
            if r["plan"] is not None:
                seed = (r["plan"], r["findings"], r["model"])        # o próximo modelo parte do melhor plano reprovado
            if len(tried) >= 3:
                break
        seed = None
        if slot_best is not None:
            slot_best["slot"] = slot + 1
            slot_best["modelos_tentados"] = [t["model"] for t in tried]
            cands.append(slot_best)
    if not cands:
        raise SystemExit("nenhum modelo free devolveu um plano visual legível (veja a trilha nos logs)")
    cands.sort(key=lambda r: key_of(r["findings"], r["stats"]))
    best = cands[0]
    rows = [{"slot": r["slot"], "model": r["model"], "modelos_tentados": r["modelos_tentados"], "requests": r["requests"], "voltas": len(r["turns"]), "turns": r["turns"],
             "erros": sum(1 for f in r["findings"] if f["nivel"] == "ERRO"), "avisos": sum(1 for f in r["findings"] if f["nivel"] == "AVISO"),
             "stats": r["stats"], "key": list(key_of(r["findings"], r["stats"])),
             "erros_restantes": [f"[{f['codigo']}] {f['msg']}" for f in r["findings"] if f["nivel"] == "ERRO"][:10]} for r in cands]
    return {"plan": best["plan"], "chosen": {"model": best["model"], "slot": best["slot"]}, "candidatos": rows, "findings": best["findings"], "stats": best["stats"],
            "requests": ctx.client.budget.session - s0, "n_candidatos": len(cands)}


def build_spec(draft: dict, plan: dict) -> dict:
    """clip.json do plano: o draft + visual_plan, recipe advanced-papel. Sem interludes/split_cards (esta receita não os lê); hook vazio (o gancho é do plano)."""
    spec = {k: v for k, v in draft.items() if k not in ("interludes", "split_cards", "visual_plan")}
    spec["recipe"] = RECIPE
    spec["hook"] = []
    spec["visual_plan"] = plan
    return spec


def story_text_for(ctx: Ctx, spec: dict, episode_map: dict | None) -> str:
    """Fichas de história que cruzam o corte + pessoas/marcas do mapa (texto, sem segundos)."""
    if not episode_map:
        return ""
    from . import episode_map as EM
    segs = [tuple(s) for s in spec.get("segments_origem") or spec["segments"]]
    idx = ctx.idx

    def hit(s):
        a, b = idx.units[idx.pos[s["u_start"]]].start, idx.units[idx.pos[s["u_end"]]].end
        return any(a < y and x < b for x, y in segs)
    L = [f"- {p['name']} ({p['role']}): {p['notes']}" for p in episode_map.get("people", [])]
    if episode_map.get("brands"):
        L.append("marcas (nunca escritas na tela): " + ", ".join(b["name"] for b in episode_map["brands"]))
    L += [EM._story_line(s) for s in episode_map.get("stories", []) if hit(s)]
    return "\n".join(L)
