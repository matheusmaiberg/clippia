"""Agente interlude_designer v1: interlúdios de motion de UM clipe, com TIPOS NOVOS de animação inventados por modelos free e validados/renderizados pelo CÓDIGO.

  A. PLANEJADOR   lê roteiro + ficha da história + catálogo e propõe 4-6 itens (interlúdios e/ou lower-cards) ancorados em frases `say` (nunca segundos), escolhendo
                  tipos do catálogo OU pedindo TIPO NOVO (nome, intenção visual, parâmetros). N candidatos com modelos DIFERENTES; escolha por nota de código.
  B. DESIGNER     para cada tipo novo, 3 modelos DIFERENTES escrevem o template `interlude-template/1` (JSON declarativo; nada de código Python de modelo). O código faz lint,
                  sonda o JS (node:vm), renderiza stills (HyperFrames) e roda `hyperframes check`; um modelo com VISÃO critica JPEGs (legibilidade, sobreposição, zona da marca d'água).
                  Até 3 rodadas de reparo guiadas por (erros do código + crítica visual). Escolha por nota objetiva: 0 erros, stills ok, graves da crítica, contraste, variedade.
  C. MONTAGEM     grava `clip-i-swarm.json` (draft + interludes/1 + split_cards + hook), roda o pré-voo e repara os ERROS (modelo; depois, por código).
Tipos aceitos viram `motion/catalog_ai/<tipo>.json` (somados ao CATALOG); os recusados ficam em `runs/<run>/interludes_swarm/recusados/`. TUDO por chamada é registrado em
`runs/<run>/interludes_swarm.json` (modelo, tarefa, requisições, aceitou/recusou e por quê). Respeita os limites da receita (<= 2,5 s cada, <= 30% do clipe, podcast >= 60%,
gancho 0-2,5 s e payoff protegidos). O texto de tela só usa fala/ficha/título; citação só literal. Nada gerado por IA vai para o vídeo: o que modelo escreve é HTML/GSAP declarativo, revisado por código.
"""
from __future__ import annotations

import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from core.atomicio import read_json, write_json
from core.paths import PROJECT_ROOT

from factories.edit import people, recipe as R, scorecard
from core import compliance
from factories.edit import render as RD
from factories.edit.timeline import Timeline
from factories.motion import ai_proof, ai_templates as AT, interludes as MI
from factories.motion.catalog import map_hop

from . import creator, visual_planner as VP
from .common import Ctx

VERSION = "1"
PROMPTS = ["interlude_planner", "interlude_designer", "interlude_critic"]
RECIPE = "podcasts/standard-interludes"
OUT_NAME = "clip-i-swarm"
def builtin_doc() -> dict[str, str]:
    """Documentação dos tipos ESCRITOS À MÃO, gerada do META de cada um (descricao + dur_s + params_doc): tipo novo no CATALOG aparece sozinho para o planejador.
    Fica de fora o que não é interlúdio de tela cheia (`overlay`, ex.: lower-card, documentado em CARD_DOC) e os tipos de IA (listados à parte)."""
    out = {}
    for name, e in MI.CATALOG.items():
        m = e.get("meta", {})
        if m.get("ai") or m.get("overlay") or m.get("stub"):
            continue
        pd = m.get("params_doc") or {k: "?" for k in m.get("params", [])}
        extra = (" Lugares: " + ", ".join(sorted(map_hop.PLACES)) + ".") if name == "map-hop" else ""
        real = " PESSOA REAL: só desliza e assenta; nada além disso." if m.get("pessoa_real") else ""
        out[name] = f"{m.get('descricao', '')} ({m['dur_s'][0]}-{m['dur_s'][1]} s). params: " + json.dumps(pd, ensure_ascii=False) + extra + real
    return out
CARD_DOC = 'lower_cards: cartão pequeno no terço de baixo (não conta como interlúdio): {"kind":"counter","say":..,"eyebrow":"ETIQUETA","from":3,"to":5} | {"kind":"card","say":..,"eyebrow":..,"title":..} | {"kind":"quote","say":..,"eyebrow":..,"title":"FALA LITERAL"}'
MAX_REPAIRS_PLAN = 2
DESIGN_ROUNDS = 3
SLOT_STYLE = ["Estilo da sua variante: TIPOGRÁFICO e cinético (letras que batem, carimbos, números), poucos elementos grandes.",
              "Estilo da sua variante: GRÁFICO (formas SVG, linhas que se desenham, medidores, réguas) com tipografia de apoio.",
              "Estilo da sua variante: PAPEL/COLAGEM (tiras, rasgos, selos, fita) com ritmo de impacto e respiro."]


# ---------------------------------------------------------------- registro por chamada
class Ledger:
    def __init__(self, client):
        self.client, self.rows, self._lock = client, [], threading.Lock()

    def add(self, **kw) -> dict:
        with self._lock:
            row = {"n": len(self.rows) + 1, "quando": datetime.now().isoformat(timespec="seconds"), **kw}
            self.rows.append(row)
            return row

    def by(self, key: str) -> dict:
        out: dict = {}
        for r in self.rows:
            k = r.get(key) or "-"
            out[k] = out.get(k, 0) + int(r.get("requisicoes") or 0)
        return out


def res_trail(ctx: Ctx, res) -> list[dict]:
    for call in reversed(ctx.calls):
        if call.get("model") == res.model and call.get("served_by") == res.served_by:
            return call["trail"]
    return []


def ask_json(ctx: Ctx, led: Ledger, capability: str, prompt_id: str, user: str, validate, model_chain: list[str], *, fase: str, task: str, tipo: str = "", slot=None, rodada=None,
             images=None) -> tuple[dict | None, dict]:
    """Uma chamada (com cadeia de fallback entre os modelos de `model_chain`). Nunca lança por falha de modelo: devolve (None, linha do registro)."""
    s0 = ctx.client.budget.session
    row = {"fase": fase, "tarefa": task, "tipo": tipo, "slot": slot, "rodada": rodada, "modelo_pedido": model_chain[0] if model_chain else None}
    try:
        res = ctx.ask(capability, prompt_id, user, validate, models=model_chain, task=task, images=images)
        row.update({"modelo": res.model, "cache": res.cached, "resultado": "ok", "trilha": [t for t in (res_trail(ctx, res))]})
        row["requisicoes"] = res.requests + sum(max(int(t.get("requisicoes") or 0), 0) for t in row["trilha"] if not t.get("ok"))
        data = res.data
    except Exception as e:
        from core.llm_budget import BudgetExceeded
        if isinstance(e, BudgetExceeded):
            raise
        row.update({"modelo": None, "resultado": "falhou", "erro": f"{type(e).__name__}: {str(e)[:240]}"})
        data = None
    row.setdefault("requisicoes", ctx.client.budget.session - s0)      # falha: estimativa pela sessao (com threads pode incluir chamadas vizinhas)
    return data, led.add(**row)


# ---------------------------------------------------------------- ambiente do clipe (receita standard-interludes)
class IEnv:
    """Tempo do clipe final + palavras tocadas + vocabulário permitido na tela. Compatível com `creator.clean_cards/clean_hook`."""

    def __init__(self, ctx: Ctx, spec: dict, story_text: str):
        self.c, self.ctx, self.spec, self.story_text = ctx.c, ctx, spec, story_text
        self.recipe = R.load(RECIPE, spec.get("overrides"))
        self.words = ctx.words()
        self.tl = Timeline([tuple(s) for s in spec["segments"]], self.recipe["speed"])
        self.played_list, self.sentences = VP.PlanEnv._played(self)
        self.played = " ".join(w["w"] for w in scorecard.played_words(self.words, self.tl))
        ai = spec.get("ai_draft") or {}
        src = [w["w"] for w in self.played_list] + list(spec.get("hook", [])) + [spec.get("title", "")] + list(ai.get("titles", [])) + [ai.get("description", ""), story_text]
        self.allowed = {t for s in src for t in VP._toks(s)}
        lim = (spec.get("interludes") or {}).get("limits", {})
        self.payoff = lim.get("payoff_window") or [round(self.tl.final_dur - 1.5, 2), round(self.tl.final_dur, 2)]
        self.brands = compliance.load_brands(campaign=self.c)
        self.norm = lambda t: " ".join(people.tok(t))                                  # noqa: E731

    def payoff_window(self):
        return self.payoff

    def script(self) -> str:
        return "\n".join(f"[{s[0]['s']:5.1f}s] " + " ".join(w["w"] for w in s) for s in self.sentences)

    def phrase_at(self, a: float, b: float) -> str:
        return " ".join(w["w"] for w in self.played_list if a - 0.05 <= w["s"] <= b + 0.05)

    def text_findings(self, fields: dict, screen: set) -> list[dict]:
        return compliance.text_findings(fields, screen, self.brands)


# ---------------------------------------------------------------- A. PLANEJADOR
def catalog_doc(extra: dict[str, dict] | None = None) -> str:
    L = ["# CATÁLOGO ATUAL (tipos que já existem)", ""]
    for k, v in builtin_doc().items():
        L.append(f"- `{k}`: {v}")
    for name, e in MI.CATALOG.items():
        if e["meta"].get("ai"):
            t = e["template"]
            L.append(f"- `{name}` (IA, {t.get('area')}, {t['dur_s'][0]}-{t['dur_s'][1]} s): {t.get('descricao', '')} params: " + json.dumps({k: {x: y for x, y in s.items() if x != 'default'} for k, s in t.get('params', {}).items()}, ensure_ascii=False))
    for name, t in (extra or {}).items():
        L.append(f"- `{name}` (IA aceito nesta sessão): {t.get('descricao', '')}")
    L += ["", CARD_DOC]
    return "\n".join(L)


PEDIDO_EXTRA = "Total de 4-6 itens."
MAX_INTERLUDES = None                     # rodada em massa: (min, max) de INTERLÚDIOS por clipe, exigido pelo código (lower_cards à parte)


def plan_user(env: IEnv, clip_id: str, n_new: int, story: str, extra_types: dict | None = None) -> str:
    sp, fd = env.spec, env.tl.final_dur
    lim = env.recipe["interludes"]
    pw = env.payoff
    L = [f"# CLIPE {clip_id} | campanha {env.c.name} | duração final {fd:.1f} s", f"título: {sp.get('title', '')} | gancho (texto de tela) do rascunho: {' / '.join(sp.get('hook', [])) or '-'}",
         "", f"## JANELAS: nada antes de {lim['hook_protect_s']} s; payoff protegido de {pw[0]} s a {pw[1]} s (fala do payoff: «{env.phrase_at(pw[0] - 0.3, pw[1])}»); interlúdios somam <= {int(lim['max_share'] * 100)}% = {lim['max_share'] * fd:.1f} s; "
         f"cada um <= {lim['max_each_s']} s; >= {lim['min_gap_s']} s entre eles.", "",
         f"## PEDIDO: proponha {n_new} TIPO(S) NOVO(S) de animação (no mínimo) em `novos_tipos`, cada um usado em pelo menos 1 interlúdio; some tipos do catálogo se ajudarem. {PEDIDO_EXTRA}", "",
         catalog_doc(extra_types), "", "# ROTEIRO TOCADO (ordem de reprodução; os `say` saem DAQUI, literais; o [tempo] é só para você medir o ritmo, NÃO o devolva)", env.script()]
    if story:
        L += ["", "# FICHA DA HISTÓRIA (quem fala, contexto, fatos do episódio; fatos permitidos na tela)", story]
    ai = sp.get("ai_draft") or {}
    if ai.get("titles") or ai.get("description"):
        L += ["", "# TÍTULOS/DESCRIÇÃO do post (fatos permitidos na tela)", " | ".join(ai.get("titles", [])), ai.get("description", "")]
    L += ["", "Devolva SOMENTE o objeto JSON do plano."]
    return "\n".join(L)


def plan_shape(d) -> str | None:
    if not isinstance(d, dict) or not isinstance(d.get("interludes"), list) or not d["interludes"]:
        return "faltam o objeto JSON e a lista não vazia 'interludes'"
    return None


def _spec_from_novo(n: dict) -> dict:
    """Declaração do plano (`novos_tipos[]`) -> pseudo-template só com `params` (para check_params e conformidade do designer)."""
    ps = {}
    for p in n.get("params") or []:
        if not isinstance(p, dict) or not isinstance(p.get("nome"), str):
            continue
        s = {"type": p.get("tipo")}
        if p.get("tipo") == "text":
            s["max"] = p.get("max")
        elif p.get("tipo") == "int":
            s.update(min=p.get("min"), max=p.get("max"))
        elif p.get("tipo") == "enum":
            s["values"] = p.get("values")
        s["default"] = p.get("exemplo")
        ps[p["nome"]] = s
    return {"params": ps}


def check_novo(n, known: set[str]) -> list[str]:
    errs = []
    if not isinstance(n, dict):
        return ["novos_tipos: item não é objeto"]
    nm = str(n.get("nome", ""))
    if not AT.NAME_RX.fullmatch(nm) or nm in AT.BUILTIN or nm in known:
        errs.append(f"tipo novo «{nm}»: nome inválido ou já existe (kebab-case, até 4 partes, fora de {', '.join(sorted(known | set(AT.BUILTIN)))})")
    if n.get("area") not in ("full", "overlay"):
        errs.append(f"tipo novo «{nm}»: area deve ser full|overlay")
    d = n.get("dur_s")
    if not (isinstance(d, list) and len(d) == 2 and all(isinstance(x, (int, float)) for x in d) and 1.0 <= d[0] < d[1] <= 2.5):
        errs.append(f"tipo novo «{nm}»: dur_s deve ser [min, max] com 1.0 <= min < max <= 2.5")
    ps = n.get("params")
    if not isinstance(ps, list) or not 1 <= len(ps) <= 5:
        errs.append(f"tipo novo «{nm}»: params deve ter de 1 a 5 itens")
        return errs
    for p in ps:
        if not isinstance(p, dict) or not AT.PARAM_NAME.fullmatch(str(p.get("nome", ""))) or p.get("tipo") not in ("text", "int", "enum"):
            errs.append(f"tipo novo «{nm}»: parâmetro inválido {p} (nome minúsculo, tipo text|int|enum)")
        elif p["tipo"] == "text" and not (isinstance(p.get("max"), int) and 8 <= p["max"] <= 30):
            errs.append(f"tipo novo «{nm}»: texto «{p['nome']}» precisa de max entre 8 e 30")
        elif p["tipo"] == "enum" and not (isinstance(p.get("values"), list) and p["values"] and all(re.fullmatch(r"[a-z0-9_-]{1,16}", str(v)) for v in p["values"])):
            errs.append(f"tipo novo «{nm}»: enum «{p['nome']}» precisa de values em minusculas/digitos/-/_ (ate 16 letras)")
        elif p["tipo"] == "int" and not all(isinstance(p.get(k), int) for k in ("min", "max")):
            errs.append(f"tipo novo «{nm}»: int «{p['nome']}» precisa de min e max inteiros")
    if not errs:
        errs += [f"tipo novo «{nm}»: exemplo inválido: {e}" for e in AT.check_params(_spec_from_novo(n), {})]
    if not str(n.get("descricao", "")).strip() or not str(n.get("intencao", "")).strip():
        errs.append(f"tipo novo «{nm}»: faltam intencao e descricao")
    return errs


def _stub(n: dict) -> dict:
    d = n["dur_s"]
    return {"meta": {"version": 1, "dur_s": [float(d[0]), float(d[1])], "params": [p["nome"] for p in n["params"]], "textos_de_tela": [], "descricao": n.get("descricao", ""), "stub": True}, "build": None, "proof": {}}


def check_plan(env: IEnv, plan, n_new: int, accepted: dict | None = None, final: bool = False) -> tuple[list[dict], dict, dict]:
    """-> (achados [{codigo,msg}], estatísticas, itens limpos {interludes, cards, hook, novos}). Reaproveita a MESMA validação do render (render.interlude_windows)."""
    F: list[dict] = []
    err = lambda c, m: F.append({"codigo": c, "msg": m})        # noqa: E731
    clean = {"interludes": [], "cards": [], "hook": [], "novos": {}}
    stats = {"n_interludes": 0, "n_cards": 0, "tipos": [], "novos_usados": [], "share_s": 0.0}
    shp = plan_shape(plan)
    if shp:
        return [{"codigo": "formato", "msg": shp}], stats, clean
    accepted = accepted or {}
    known = {k for k, e in MI.CATALOG.items()} | set(accepted)
    novos = {}
    for n in plan.get("novos_tipos") or []:
        for p_ in (n.get("params") or []) if isinstance(n, dict) else []:
            if isinstance(p_, dict) and p_.get("tipo") == "enum" and isinstance(p_.get("values"), list):
                p_["values"] = [str(v).strip().lower() for v in p_["values"]]
                if isinstance(p_.get("exemplo"), str):
                    p_["exemplo"] = p_["exemplo"].strip().lower()
        e = check_novo(n, known)
        for x in e:
            err("tipo_novo", x)
        if not e:
            novos[n["nome"]] = n
    if not final and len(novos) < n_new:
        err("poucos_tipos_novos", f"pedi {n_new} tipo(s) novo(s) válidos em `novos_tipos` e vieram {len(novos)}")
    stubs = []
    try:
        for nm, n in novos.items():
            if nm not in MI.CATALOG:
                MI.CATALOG[nm] = _stub(n)
                stubs.append(nm)
        items, used = [], []
        for k, it in enumerate(plan["interludes"], 1):
            iid = f"i{k}"
            if not isinstance(it, dict):
                err("item", f"{iid}: não é objeto")
                continue
            t, p = str(it.get("tipo", "")), it.get("params") if isinstance(it.get("params"), dict) else {}
            if not str(it.get("start_say", "")).strip():
                err("sem_say", f"{iid}: falta start_say (frase literal do roteiro)")
                continue
            if t not in MI.CATALOG and t not in novos and t != "lower-card":
                err("tipo_desconhecido", f"{iid}: tipo «{t}» não existe nem foi declarado em novos_tipos (existentes: {', '.join(MI.CATALOG)})")
                continue
            if t == "lower-card":
                err("tipo_desconhecido", f"{iid}: lower-card vai em `lower_cards`, não em `interludes`")
                continue
            sp_ = _spec_from_novo(novos[t])["params"] if t in novos else (MI.CATALOG[t]["template"].get("params", {}) if MI.CATALOG.get(t, {}).get("meta", {}).get("ai") else None)
            p = {k2: (v.strip().upper() if isinstance(v, str) and k2 != "quote_say" and (sp_ is None or sp_.get(k2, {}).get("type") == "text") else v) for k2, v in p.items()}
            if t == "title-slam" and not all(isinstance(p.get(k2), str) and p.get(k2) for k2 in ("name", "sub", "stamp")):
                err("params", f"{iid}: title-slam exige name, sub e stamp")
            elif t == "title-slam" and any(len(p[k2]) > creator.LIM["title-slam"][k2] for k2 in ("name", "sub", "stamp")):
                err("params", f"{iid}: title-slam: name <= 22, sub <= 28, stamp <= 18 caracteres")
            elif t == "speech-bubbles":
                bs = [b for b in p.get("bubbles", []) if isinstance(b, dict) and isinstance(b.get("text"), str)]
                if not bs:
                    err("params", f"{iid}: speech-bubbles exige bubbles [{{text, quote_say?}}]")
                else:
                    p["bubbles"] = [{k2: (v.strip().upper() if k2 == "text" else v) for k2, v in b.items()} for b in bs][:3]
                    for b in p["bubbles"]:
                        if b.get("quote_say") and cards_ok(env, b["quote_say"]):
                            b["text"] = str(b["quote_say"]).strip().upper()
                    if len(str(p.get("tag", ""))) > 14:
                        err("params", f"{iid}: tag com mais de 14 caracteres")
            elif t == "quote-torn" and p.get("quote_say") and cards_ok(env, p["quote_say"]):
                p["quote"] = str(p["quote_say"]).strip().upper()          # a citação na tela é a fala literal (o validador confere de novo)
            elif t == "map-hop" and not all(str(p.get(k2, "")).upper() in map_hop.PLACES for k2 in ("from", "to")):
                err("params", f"{iid}: map-hop exige from/to em {sorted(map_hop.PLACES)}")
            elif t in novos:
                for pn, ps_ in _spec_from_novo(novos[t])["params"].items():
                    if ps_.get("type") == "enum" and isinstance(p.get(pn), str):
                        p[pn] = p[pn].strip().lower()
                for e in AT.check_params(_spec_from_novo(novos[t]), p, f"{iid} ({t}): "):
                    err("params", e)
            elif MI.CATALOG.get(t, {}).get("meta", {}).get("ai"):
                for e in AT.check_params(MI.CATALOG[t]["template"], p, f"{iid} ({t}): "):
                    err("params", e)
            end = {"say": str(it["end_say"]).strip(), "lead_s": 0.06} if it.get("end_say") else {"dur_s": float(it["dur_s"]) if isinstance(it.get("dur_s"), (int, float)) else 2.0}
            items.append({"id": iid, "type": f"{t}@1", "start": {"say": str(it["start_say"]).strip(), "lead_s": 0.1}, "end": end, "params": p, "_porque": str(it.get("porque", ""))[:200]})
            used.append(t)
        # texto de tela só com fala/ficha/título (fatos do roteiro)
        for it in items:
            for k2, v in it["params"].items():
                sub_key = {"bubbles": "text", "lines": "text", "marks": "label"}.get(k2)
                vs = [v] if isinstance(v, str) else [b.get(sub_key, "") for b in v if isinstance(b, dict)] if sub_key and isinstance(v, list) else []
                for s in vs:
                    bad = [w for w in VP._toks(s) if not VP._word_ok(w, env.allowed)] if not re.fullmatch(r"[!?.\s]*", s) else []
                    if bad and (len(bad) > 1 or len(VP._toks(s)) <= 2):
                        err("texto_sem_base", f"{it['id']}.{k2}: «{s}» tem palavras que não estão na fala, na ficha nem no título: {', '.join(bad)}")
        spec = {"interludes": {"schema": "interludes/1", "pack": "registry-basico@1", "limits": {"payoff_window": env.payoff}, "items": [{k2: v for k2, v in i.items() if k2 != "_porque"} for i in items]}}
        wins, fs, _ = RD.interlude_windows(spec, env.recipe, env.words, env.tl, env.c)
        for f in fs:
            if f["nivel"] == "ERRO":
                err(f["codigo"], f["msg"])
        stats["share_s"] = round(sum(w["dur"] for w in wins), 2)
        clean["interludes"] = items
    finally:
        for nm in stubs:
            MI.CATALOG.pop(nm, None)
    cards, drops = creator.clean_cards(plan.get("lower_cards"), env) if plan.get("lower_cards") else ([], [])
    for d in drops:
        err("card_descartado", f"lower-card «{d['texto']}»: {d['motivo']}")
    clean["cards"] = cards
    if plan.get("hook_text"):
        hk, hd = creator.clean_hook(plan["hook_text"])
        for d in hd:
            err("hook", f"hook_text: {d['motivo']}")
        clean["hook"] = hk
    stats.update(n_interludes=len(clean["interludes"]), n_cards=len(cards), tipos=[i["type"].split("@")[0] for i in clean["interludes"]])
    stats["novos_usados"] = sorted({t for t in stats["tipos"] if t in novos})
    clean["novos"] = novos
    n_items = stats["n_interludes"] + stats["n_cards"]
    if MAX_INTERLUDES and stats["n_interludes"] > MAX_INTERLUDES[1]:
        err("quantidade", f"{stats['n_interludes']} interlúdios: no máximo {MAX_INTERLUDES[1]} (corte os menos fortes)")
    if not final and MAX_INTERLUDES:
        if stats["n_interludes"] < MAX_INTERLUDES[0]:
            err("quantidade", f"{stats['n_interludes']} interlúdio(s): quero {MAX_INTERLUDES[0]} a {MAX_INTERLUDES[1]}")
    elif not final:
        if not 4 <= n_items <= 6 or stats["n_interludes"] < 3:
            err("quantidade", f"{stats['n_interludes']} interlúdio(s) + {stats['n_cards']} lower-card(s): quero 4 a 6 itens com pelo menos 3 interlúdios")
        unused = [nm for nm in novos if nm not in stats["novos_usados"]]
        if unused:
            err("tipo_novo_sem_uso", f"tipo(s) novo(s) declarado(s) e não usado(s): {unused}")
    for a, b in zip(stats["tipos"], stats["tipos"][1:]):
        if a == b:
            F.append({"codigo": "tipo_repetido", "msg": f"mesmo tipo «{a}» em dois interlúdios seguidos", "aviso": True})
    return F, stats, clean


def cards_ok(env: IEnv, q: str) -> bool:
    from factories.edit import cards as cards_mod
    return bool(cards_mod.quote_ok(q, env.played))


def plan_key(F: list[dict], stats: dict, n_new: int) -> tuple:
    n_err = sum(1 for f in F if not f.get("aviso"))
    return (n_err, -min(len(stats.get("novos_usados", [])), n_new), -len(set(stats.get("tipos", []))), -min(stats.get("n_interludes", 0) + stats.get("n_cards", 0), 6))


def repair_plan_user(base: str, plan: dict, F: list[dict]) -> str:
    errs = [f for f in F if not f.get("aviso")]
    return (base + "\n\n# PLANO ANTERIOR — REPROVADO PELO CÓDIGO\n" + json.dumps(plan, ensure_ascii=False, separators=(",", ":")) +
            f"\n\n# ERROS A CORRIGIR ({len(errs)}); corrija TODOS, mantenha o que está certo e devolva o plano COMPLETO corrigido (SOMENTE o JSON)\n" +
            "\n".join(f"- [{f['codigo']}] {f['msg']}" for f in errs[:25]))


def plan_candidates(ctx: Ctx, led: Ledger, env: IEnv, clip_id: str, story: str, n_cand: int, n_new: int, log=print) -> dict:
    """n_cand planos em PARALELO (threads; o Budget respeita o limite por minuto), um modelo diferente por candidato, cada um com seu loop de reparo por erros de código."""
    base = plan_user(env, clip_id, n_new, story)
    chain = ctx.ranked("interlude_plan")
    n_cand = max(1, min(n_cand, len(chain)))
    firsts = chain[:n_cand]

    def one(slot: int) -> dict | None:
        model = firsts[slot]
        user, best = base, None
        for turn in range(MAX_REPAIRS_PLAN + 1):
            data, row = ask_json(ctx, led, "interlude_plan", "interlude_planner", user, plan_shape, [model] + chain[n_cand:n_cand + 1], fase="planejador", task=f"plano_c{slot + 1}_t{turn}", slot=slot + 1, rodada=turn)
            if data is None:
                log(f"  [plano c{slot + 1}] {model.split('/')[-1]} falhou: {row.get('erro', '')[:100]}")
                break
            F, stats, clean = check_plan(env, data, n_new)
            row["erros_codigo"] = [f"[{f['codigo']}] {f['msg']}"[:200] for f in F if not f.get("aviso")][:8]
            log(f"  [plano c{slot + 1}] {(row.get('modelo') or model).split('/')[-1]} volta {turn}: {len(row['erros_codigo'])} erro(s) | tipos {stats['tipos']} | novos {stats['novos_usados']}")
            if best is None or plan_key(F, stats, n_new) < plan_key(best["F"], best["stats"], n_new):
                best = {"plan": data, "F": F, "stats": stats, "clean": clean, "modelo": row.get("modelo") or model, "slot": slot + 1, "voltas": turn + 1}
            if not row["erros_codigo"]:
                break
            user = repair_plan_user(base, data, F)
        return best

    with ThreadPoolExecutor(max_workers=n_cand) as ex:
        cands = [r for r in ex.map(one, range(n_cand)) if r]
    if not cands:
        raise SystemExit("nenhum modelo free devolveu um plano de interludios legivel (veja interludes_swarm.json)")
    cands.sort(key=lambda r: plan_key(r["F"], r["stats"], n_new))
    for i, r in enumerate(cands):
        for row in led.rows:
            if row["fase"] == "planejador" and row.get("slot") == r["slot"] and row.get("rodada") == r["voltas"] - 1:
                row["aceitou"] = i == 0
                row["motivo"] = f"chave de codigo {list(plan_key(r['F'], r['stats'], n_new))}" + (" (ESCOLHIDO)" if i == 0 else " (perdeu para o candidato escolhido)")
    return {"chosen": cands[0], "candidatos": cands}


# ---------------------------------------------------------------- B. DESIGNER (best-of-3 + crítica visual + reparo)
def design_user(novo: dict, items: list[dict], slot: int, env: IEnv) -> str:
    usos = [{"say": i["start"]["say"], "dur_s": i["end"].get("dur_s", 2.0), "params": i["params"]} for i in items if i["type"].split("@")[0] == novo["nome"]]
    return "\n".join([
        f"# PEDIDO: tipo novo `{novo['nome']}`", f"- area: {novo['area']} | dur_s: {novo['dur_s']} | intenção: {novo['intencao']}", f"- descrição visual pedida pelo diretor: {novo['descricao']}",
        "- parâmetros OBRIGATÓRIOS (nomes/tipos/limites exatos; você pode acrescentar outros): " + json.dumps(novo["params"], ensure_ascii=False),
        f"- uso real no clipe (valores que o layout precisa comportar; sua fixture `proof` deve ser DIFERENTE e no pior caso de tamanho): {json.dumps(usos, ensure_ascii=False)}",
        f"- tema do clipe: {env.spec.get('title', '')} (boxe, podcast de entrevista; tom de Shorts: rápido, forte, legível)", "", SLOT_STYLE[slot % len(SLOT_STYLE)], "",
        "Escreva o template `interlude-template/1` (SOMENTE o JSON)."])


def tpl_shape(d) -> str | None:
    if not isinstance(d, dict) or not all(isinstance(d.get(k), str) for k in ("html", "js")) or not isinstance(d.get("params"), dict):
        return "faltam html (texto), js (texto) e params (objeto) no objeto do template"
    return None


def normalize_tpl(d: dict, novo: dict, model: str) -> dict:
    t = dict(d)
    t.update(schema=AT.SCHEMA, name=novo["nome"], version=1)
    t.setdefault("area", novo["area"])
    t["area"] = novo["area"]                                       # área e duração são do PEDIDO (o plano as validou)
    t["dur_s"] = list(novo["dur_s"])
    t.setdefault("css", "")
    t["autor"] = model
    return t


def conform(tpl: dict, novo: dict) -> list[dict]:
    """Os params do plano existem no template, com o mesmo tipo e limites que cobrem o pedido."""
    F = []
    for p in novo["params"]:
        s = tpl.get("params", {}).get(p["nome"])
        if not isinstance(s, dict) or s.get("type") != p["tipo"]:
            F.append({"nivel": "ERRO", "codigo": "contrato_params", "msg": f"o parâmetro pedido «{p['nome']}» ({p['tipo']}) não existe no template com esse tipo"})
        elif p["tipo"] == "text" and s.get("max", 0) < p["max"]:
            F.append({"nivel": "ERRO", "codigo": "contrato_params", "msg": f"«{p['nome']}»: max do template ({s.get('max')}) menor que o pedido ({p['max']})"})
        elif p["tipo"] == "int" and not (s.get("min", 0) <= p["min"] and s.get("max", 0) >= p["max"]):
            F.append({"nivel": "ERRO", "codigo": "contrato_params", "msg": f"«{p['nome']}»: faixa int do template não cobre {p['min']}..{p['max']}"})
        elif p["tipo"] == "enum" and not set(p["values"]) <= set(s.get("values", [])):
            F.append({"nivel": "ERRO", "codigo": "contrato_params", "msg": f"«{p['nome']}»: enum do template não cobre {p['values']}"})
    return F


def critic_shape(d) -> str | None:
    if not isinstance(d, dict) or not isinstance(d.get("nota"), (int, float)) or d.get("veredito") not in ("ok", "ajustar") or not isinstance(d.get("problemas"), list):
        return "faltam nota (número), veredito (ok|ajustar) e problemas (lista)"
    for p in d["problemas"]:
        if not isinstance(p, dict) or p.get("gravidade") not in ("alta", "media", "baixa"):
            return "cada problema precisa de codigo e gravidade alta|media|baixa"
    return None


def critique(ctx: Ctx, led: Ledger, tpl: dict, res: dict, designer: str, slot: int, rodada: int) -> dict | None:
    """Crítica VISUAL (JPEGs de quadros compostos). Modelo diferente do designer sempre que possível."""
    if not res.get("composites"):
        return None
    chain = ctx.ranked("interlude_critic")
    chain = [m for m in chain if m != designer] + [m for m in chain if m == designer]
    imgs = [Path(p).read_bytes() for p in res["composites"]]
    at = tpl["proof"]["at"][:len(imgs)]
    user = (f"Animação `{tpl['name']}` ({tpl.get('descricao', '')}), área {tpl.get('area')}. {len(imgs)} quadros em ordem, nos instantes {', '.join(f'{t:g}s' for t in at)} da animação (duração {tpl['proof']['dur']} s). "
            f"Medidas do código: {json.dumps(res.get('metricas', {}))}.")
    data, row = ask_json(ctx, led, "interlude_critic", "interlude_critic", user, critic_shape, chain[:2], fase="critico_visao", task=f"critica_{tpl['name']}_s{slot}_r{rodada}", tipo=tpl["name"], slot=slot, rodada=rodada, images=imgs)
    if data is None:
        return {"falhou": True, "erro": row.get("erro", ""), "modelo": None}
    data["modelo"] = row.get("modelo")
    return data


def cand_key(r: dict) -> tuple:
    p, cr = r["prova"], r.get("critica") or {}
    n_err = len(p["erros"]) + len(r["conforme"])
    graves = sum(1 for x in cr.get("problemas", []) if x.get("gravidade") == "alta")
    m = p.get("metricas", {})
    var = min(p.get("sonda", {}).get("n_tweens", 0) + len(p.get("sonda", {}).get("props", [])) + len(p.get("sonda", {}).get("eases", [])), 30)
    return (n_err, 0 if p["stills"] else 1, graves, -round(m.get("contraste", 0), 1), -var, -(cr.get("nota") or 0))


def accepted_ok(r: dict) -> tuple[bool, str]:
    p, cr = r["prova"], r.get("critica") or {}
    if p["erros"] or r["conforme"]:
        return False, f"{len(p['erros']) + len(r['conforme'])} erro(s) de código restantes: " + "; ".join(f"[{f['codigo']}]" for f in (p['erros'] + r['conforme'])[:4])
    if not p["stills"]:
        return False, "sem stills renderizados"
    if cr and not cr.get("falhou"):
        graves = [x for x in cr.get("problemas", []) if x.get("gravidade") == "alta"]
        if graves:
            return False, f"crítica visual com {len(graves)} problema(s) grave(s): " + "; ".join(f"{x.get('codigo')}: {str(x.get('detalhe', ''))[:70]}" for x in graves[:2])
        if (cr.get("nota") or 0) < 5:
            return False, f"nota visual {cr.get('nota')} < 5 ({str(cr.get('resumo', ''))[:100]})"
        return True, f"0 erros de código, nota visual {cr.get('nota')}"
    return True, "0 erros de código; crítica visual indisponível (aceito só pelo código)"


def repair_tpl_user(base: str, tpl: dict, r: dict) -> str:
    p, cr = r["prova"], r.get("critica") or {}
    errs = [f"[{f['codigo']}] {f['msg']}" for f in p["erros"] + r["conforme"]]
    avs = [f"[{f['codigo']}] {f['msg']}" for f in p["avisos"] if f["codigo"] in ("zona_marca_contraste", "baixo_contraste", "hf_canvas_overflow", "hf_outside_safe_zone", "posicao_nao_verificada")]
    L = [base, "", "# SEU TEMPLATE ANTERIOR (reprovado)", json.dumps({k: v for k, v in tpl.items() if k != "autor"}, ensure_ascii=False, separators=(",", ":")), "", f"# ERROS DO CÓDIGO ({len(errs)}) — corrija TODOS"]
    L += [f"- {e}" for e in errs[:20]] or ["- nenhum"]
    if avs:
        L += ["", "# AVISOS do código (melhore se der)"] + [f"- {a}" for a in avs[:6]]
    if p.get("metricas"):
        L += ["", f"# MEDIDAS: {json.dumps(p['metricas'])}"]
    if cr and not cr.get("falhou"):
        L += ["", f"# CRÍTICA VISUAL (modelo {cr.get('modelo')}; nota {cr.get('nota')}/10, veredito {cr.get('veredito')}) — leve a sério"]
        L += [f"- [{x.get('gravidade')}] {x.get('codigo')}: {x.get('detalhe')} -> {x.get('correcao')}" for x in cr.get("problemas", [])[:8]] or ["- sem problemas apontados"]
        L.append(f"resumo: {cr.get('resumo', '')}")
    L += ["", "Devolva o template COMPLETO corrigido (SOMENTE o JSON), mantendo o que já está bom."]
    return "\n".join(L)


def design_slot(ctx: Ctx, led: Ledger, env: IEnv, novo: dict, items: list[dict], slot: int, models: list[str], work: Path, sem: threading.Semaphore, log) -> dict:
    """Fluxo rapido: escreve -> codigo prova; ERRO duro de codigo = reparo so por codigo (ate 3x); com o codigo limpo, UMA critica visual e UM reparo guiado por ela
    (o resultado do reparo e conferido so pelo codigo, sem 2a critica visual)."""
    base = design_user(novo, items, slot, env)
    tag = f"{novo['nome']}[{slot + 1}]"
    best, user, hist = None, base, []
    model = models[0]
    code_fixes, critiqued, fixed_visual = 0, False, False
    for rodada in range(7):
        data, row = ask_json(ctx, led, "interlude_design", "interlude_designer", user, tpl_shape, models, fase="designer", task=f"design_{novo['nome']}_s{slot + 1}_r{rodada}", tipo=novo["nome"], slot=slot + 1, rodada=rodada)
        if data is None:
            hist.append({"rodada": rodada, "erro": row.get("erro")})
            log(f"  [{tag}] r{rodada} designer falhou: {row.get('erro', '')[:100]}")
            break
        model = row.get("modelo") or model
        tpl = normalize_tpl(data, novo, model)
        with sem:
            prova = ai_proof.prove(tpl, work / f"s{slot + 1}-r{rodada}", brands=env.brands, norm=env.norm, text_findings=compliance.text_findings, base=BASES.get("base"), watermark=BASES.get("wm"))
        conforme = conform(tpl, novo)
        r = {"tpl": tpl, "prova": prova, "conforme": conforme, "modelo": model, "slot": slot + 1, "rodada": rodada, "critica": None, "critica_previa": best.get("critica_previa") if best else None}
        hard = bool(prova["erros"] or conforme or not prova["stills"])
        if not hard and not critiqued:
            r["critica"] = critique(ctx, led, tpl, prova, model, slot + 1, rodada)
            critiqued = True
            r["critica_previa"] = r["critica"]
        row["erros_codigo"] = [f"[{f['codigo']}] {f['msg']}"[:180] for f in prova["erros"] + conforme][:8]
        row["nota_visual"] = (r["critica"] or {}).get("nota")
        cr = r["critica"]
        needs_fix = bool(cr and not cr.get("falhou") and (any(x.get("gravidade") == "alta" for x in cr.get("problemas", [])) or (cr.get("nota") or 10) < 6))
        okc, why = accepted_ok(r) if not (needs_fix and not fixed_visual) else (False, "critica visual pede 1 reparo: " + "; ".join(f"{x.get('codigo')}" for x in (cr or {}).get("problemas", [])[:3]))
        if fixed_visual and not hard:
            okc, why = True, "0 erros de codigo apos o reparo guiado pela critica visual (reparo nao reconferido por visao)"
        row["aceitou"], row["motivo"] = okc, why
        hist.append({"rodada": rodada, "erros": len(prova["erros"]) + len(conforme), "nota": row["nota_visual"], "ok": okc})
        log(f"  [{tag}] {model.split('/')[-1]} r{rodada}: {len(prova['erros']) + len(conforme)} erro(s) | nota visual {row['nota_visual']} | {'OK' if okc else why[:90]}")
        if best is None or cand_key(r) < cand_key(best):
            best = r
        if okc:
            break
        if hard:
            code_fixes += 1
            if code_fixes > 3:
                break
        elif needs_fix and not fixed_visual:
            fixed_visual = True
        else:
            break
        user = repair_tpl_user(base, tpl, r)
    return {"slot": slot + 1, "modelo": model, "best": best, "hist": hist}


BASES: dict = {}


def design_type(ctx: Ctx, led: Ledger, env: IEnv, novo: dict, items: list[dict], work: Path, n_slots: int = 2, log=print) -> dict:
    """Best-of-N com N modelos de vendors DIFERENTES (ordem da capacidade `interlude_design`, 1 por vendor primeiro). -> {aceito, tpl, candidatos, motivo}."""
    chain = ctx.ranked("interlude_design")
    by_vendor: dict[str, list[str]] = {}
    for m in chain:
        by_vendor.setdefault(m.split("/")[0] + ("-" + m.split("/")[1].split("-")[0] if m.startswith("google") else ""), []).append(m)
    primaries = [v[0] for v in by_vendor.values()]
    rest = [m for m in chain if m not in primaries]
    slots = []
    for k in range(n_slots):
        first = primaries[k % len(primaries)]
        slots.append([first] + [m for m in primaries + rest if m != first][:2])
    sem = threading.Semaphore(2)
    with ThreadPoolExecutor(max_workers=n_slots) as ex:
        futs = [ex.submit(design_slot, ctx, led, env, novo, items, k, slots[k], work, sem, log) for k in range(n_slots)]
        outs = [f.result() for f in futs]
    outs = [o for o in outs if o["best"]]
    if not outs:
        return {"aceito": False, "tpl": None, "candidatos": [], "motivo": "nenhum modelo devolveu um template legível"}
    outs.sort(key=lambda o: cand_key(o["best"]))
    win = outs[0]["best"]
    okc, why = accepted_ok(win)
    for i, o in enumerate(outs):
        for row in led.rows:
            if row["fase"] == "designer" and row.get("tipo") == novo["nome"] and row.get("slot") == o["slot"] and row.get("rodada") == o["best"]["rodada"]:
                row["escolhido_best_of_3"] = i == 0
    return {"aceito": okc, "tpl": win["tpl"], "win": win, "motivo": why, "candidatos": [{"slot": o["slot"], "modelo": o["modelo"], "rodadas": o["hist"], "chave": list(cand_key(o["best"])),
                                                                                       "sheet": o["best"]["prova"].get("sheet"), "erros": [f"[{f['codigo']}] {f['msg']}" for f in o["best"]["prova"]["erros"] + o["best"]["conforme"]][:6],
                                                                                       "critica": {k: (o["best"]["critica"] or {}).get(k) for k in ("modelo", "nota", "veredito", "resumo", "problemas")} if o["best"]["critica"] else None} for o in outs]}


# ---------------------------------------------------------------- C. MONTAGEM
def split_cards_of(cards: list[dict]) -> dict:
    return {"schema": "split_cards/1", "items": cards}


def build_spec(draft: dict, clean: dict, env: IEnv, meta: dict, hook: list[str] | None = None) -> dict:
    spec = {k: v for k, v in draft.items() if k not in ("interludes", "split_cards", "visual_plan")}
    spec["recipe"] = RECIPE
    if hook or clean.get("hook"):
        spec["hook"] = hook or clean["hook"]
    spec["interludes"] = {"schema": "interludes/1", "pack": "registry-basico@1", "limits": {"payoff_window": env.payoff},
                          "items": [{k: v for k, v in i.items() if not k.startswith("_")} for i in clean["interludes"]]}
    if clean["cards"]:
        spec["split_cards"] = split_cards_of(clean["cards"])
    spec["ai_interludes"] = meta
    return spec


def save_accepted(c, name: str, tpl: dict) -> Path:
    f = AT.DIR / f"{name}.json"
    write_json(f, {k: v for k, v in tpl.items()}, indent=1)
    return f


def register_accepted(tpl: dict) -> None:
    MI.AI_TEMPLATES[tpl["name"]] = tpl
    MI.CATALOG[tpl["name"]] = AT.catalog_entry(tpl)


def drop_items_by_errors(clean: dict, errs: list[str]) -> list[str]:
    """Fallback de código: tira os itens citados nas mensagens (`i3:`); erro global (excesso/podcast visível) tira o último. -> ids removidos."""
    ids = {m for e in errs for m in re.findall(r"\b(i\d+)\b", e)}
    gone = []
    keep = []
    for it in clean["interludes"]:
        (gone.append(it["id"]) if it["id"] in ids else keep.append(it))
    if not gone and clean["interludes"]:
        gone.append(keep.pop()["id"])
    clean["interludes"] = keep
    for n, it in enumerate(keep, 1):
        it["id"] = f"i{n}"
    return gone


def run_clip(ctx: Ctx, clip_id: str, *, candidates: int = 3, new_types: int = 3, run_dir: Path | None = None, log=print, draft_path: Path | None = None, out_name: str = OUT_NAME) -> dict:
    """O agente inteiro para um clipe. Grava tipos aceitos em catalog_ai/, o spec `clip-i-swarm.json` e o registro `interludes_swarm.json`. -> resumo."""
    import time
    from core import log as clog
    clog.step("iniciando interlude_designer")
    t0 = time.perf_counter()
    from .. import make
    c, run_dir = ctx.c, run_dir or ctx.run_dir
    t_start = datetime.now()
    s0 = ctx.client.budget.session
    led = Ledger(ctx.client)
    draft_path = draft_path or make.find_draft(c, clip_id)
    draft = read_json(draft_path)
    emap = make.load_episode_map(c, run_dir)
    story = VP.story_text_for(ctx, draft, emap)
    env = IEnv(ctx, draft, story)
    out_dir = run_dir / "interludes_swarm"
    out_dir.mkdir(parents=True, exist_ok=True)
    work_root = c.cache_dir / "interlude-swarm" / clip_id
    BASES["base"] = ai_proof.make_base(c, c.cache_dir / "interlude-proof" / "_base.png")
    BASES["wm"] = ai_proof.watermark_for(c)
    log(f"== {clip_id}: {env.tl.final_dur:.1f} s | payoff {env.payoff} | pedido: {candidates} plano(s), {new_types} tipo(s) novo(s) ==")
    # ---- A
    pl = plan_candidates(ctx, led, env, clip_id, story, candidates, new_types, log)
    chosen = pl["chosen"]
    plan, clean = chosen["plan"], chosen["clean"]
    log(f"plano escolhido: slot {chosen['slot']} ({chosen['modelo']}) | {len([f for f in chosen['F'] if not f.get('aviso')])} erro(s) | tipos {chosen['stats']['tipos']} | novos {list(clean['novos'])}")
    # ---- B
    tipos = {}
    todo = list(clean["novos"].items())[:new_types]
    for nome, novo in todo:
        log(f"-- tipo novo `{nome}` ({novo['area']}, {novo['dur_s']}): {novo['intencao'][:90]}")
    with ThreadPoolExecutor(max_workers=max(1, len(todo))) as ex:      # tipos em paralelo (o limite por minuto e o semaforo de render seguram o ritmo)
        designs = list(ex.map(lambda nv: design_type(ctx, led, env, nv[1], clean["interludes"], work_root / nv[0], 2, log), todo))
    for (nome, novo), d in zip(todo, designs):
        d["novo"] = novo
        tipos[nome] = d
        if d["aceito"]:
            f = save_accepted(c, nome, d["tpl"])
            register_accepted(d["tpl"])
            d["arquivo"] = str(f)
            if d["win"]["prova"].get("sheet"):
                import shutil
                shutil.copyfile(d["win"]["prova"]["sheet"], out_dir / f"{nome}-sheet.jpg")
                d["sheet_copia"] = str(out_dir / f"{nome}-sheet.jpg")
            log(f"   ACEITO `{nome}`: {d['motivo']}")
        else:
            rec = out_dir / "recusados"
            rec.mkdir(exist_ok=True)
            if d["tpl"]:
                write_json(rec / f"{nome}.json", d["tpl"], indent=1)
                if d["win"]["prova"].get("sheet"):
                    import shutil
                    shutil.copyfile(d["win"]["prova"]["sheet"], rec / f"{nome}-sheet.jpg")
            log(f"   RECUSADO `{nome}`: {d['motivo']}")
    # ---- C: itens com tipo recusado saem; revalida o conjunto com os tipos que existem de fato
    refused = {n for n, d in tipos.items() if not d["aceito"]} | {n for n in clean["novos"] if n not in tipos}
    cur_plan = {**plan, "interludes": [it for it in plan["interludes"] if str(it.get("tipo")) not in refused], "novos_tipos": []}
    cur_plan["lower_cards"] = plan.get("lower_cards")
    F, stats, clean2 = check_plan(env, cur_plan, 0, {n: d["tpl"] for n, d in tipos.items() if d["aceito"]}, final=True)
    dropped_log = [f"item com tipo recusado {sorted(refused)}: {len(plan['interludes']) - len(cur_plan['interludes'])} removido(s)"] if refused else []
    pf = None
    meta = {"run": run_dir.name, "gerado": datetime.now().isoformat(timespec="seconds"), "tipos_novos_aceitos": [n for n, d in tipos.items() if d["aceito"]], "tipos_novos_recusados": sorted(refused),
            "aviso": "interlúdios/animações escritos por modelos free e validados/renderizados por código; ninguém assistiu ao clipe: rode /clip-preflight e assista antes de entregar. LAB (regra 11 da Reach)."}
    for volta in range(MAX_REPAIRS_PLAN + 3):
        errs = [f"[{f['codigo']}] {f['msg']}" for f in F if not f.get("aviso")]
        if not errs:
            spec = build_spec(draft, clean2, env, meta, chosen["clean"].get("hook") or None)
            spec_path = make.fontes(c, clip_id) / f"{out_name}.json"
            write_json(spec_path, spec, indent=1)
            pf = make.preflight(c, spec_path, RECIPE, run_dir / "make" / clip_id)
            errs = pf["erros"]
            log(f"pré-voo (volta {volta}): {len(pf['erros'])} ERRO, {len(pf['avisos'])} AVISO")
            led.add(fase="montagem", tarefa=f"preflight_v{volta}", modelo=None, requisicoes=0, resultado="ok" if not errs else "erros", erros_codigo=errs[:6])
            if not errs:
                break
        # reparo: 1ª tentativa pelo planejador (modelo), depois por código
        if volta < MAX_REPAIRS_PLAN:
            base = plan_user(env, clip_id, 0, story, {n: d["tpl"] for n, d in tipos.items() if d["aceito"]}) + "\n\n(NÃO peça tipos novos agora: use só os tipos do catálogo e os já aceitos.)"
            user = repair_plan_user(base, {**cur_plan, "lower_cards": cur_plan.get("lower_cards"), "interludes": [{"tipo": i["type"].split("@")[0], "start_say": i["start"]["say"], "dur_s": i["end"].get("dur_s", 2.0), "params": i["params"]} for i in clean2["interludes"]]},
                                    [{"codigo": "preflight", "msg": e} for e in errs])
            data, row = ask_json(ctx, led, "interlude_plan", "interlude_planner", user, plan_shape, ctx.ranked("interlude_plan")[:2], fase="reparo_plano", task=f"reparo_montagem_v{volta}")
            if data is not None:
                cur_plan = {**data, "novos_tipos": []}
                F, stats, clean2 = check_plan(env, cur_plan, 0, {n: d["tpl"] for n, d in tipos.items() if d["aceito"]}, final=True)
                row["erros_codigo"] = [f"[{f['codigo']}] {f['msg']}"[:160] for f in F if not f.get("aviso")][:6]
                row["aceitou"] = not row["erros_codigo"]
                row["motivo"] = "plano reparado passa na validação" if row["aceitou"] else "ainda com erros"
                continue
        gone = drop_items_by_errors(clean2, errs)
        dropped_log.append(f"código removeu {gone} por: {'; '.join(errs)[:200]}")
        cur_plan = {**cur_plan, "interludes": [{"tipo": i["type"].split("@")[0], "start_say": i["start"]["say"], "dur_s": i["end"].get("dur_s", 2.0), "params": i["params"]} for i in clean2["interludes"]]}
        F, stats, clean2 = check_plan(env, cur_plan, 0, {n: d["tpl"] for n, d in tipos.items() if d["aceito"]}, final=True)
    final_ok = pf is not None and not pf["erros"]
    # ---- relatório
    req = ctx.client.budget.session - s0
    doc = {"schema": "interludes_swarm/1", "clip": clip_id, "campanha": c.name, "run": run_dir.name, "gerado": datetime.now().isoformat(timespec="seconds"), "wall_s": round((datetime.now() - t_start).total_seconds()),
           "pedido": {"candidatos": candidates, "tipos_novos": new_types}, "requisicoes_total": req, "requisicoes_por_modelo": led.by("modelo"), "requisicoes_por_fase": led.by("fase"),
           "plano": {"escolhido": {"slot": chosen["slot"], "modelo": chosen["modelo"], "plano": plan, "stats": chosen["stats"], "erros": [f"[{f['codigo']}] {f['msg']}" for f in chosen["F"] if not f.get("aviso")]},
                     "candidatos": [{"slot": r["slot"], "modelo": r["modelo"], "voltas": r["voltas"], "stats": r["stats"], "chave": list(plan_key(r["F"], r["stats"], new_types)),
                                     "erros": [f"[{f['codigo']}] {f['msg']}" for f in r["F"] if not f.get("aviso")][:8]} for r in pl["candidatos"]]},
           "tipos_novos": {n: {"pedido": d["novo"], "aceito": d["aceito"], "motivo": d["motivo"], "arquivo": d.get("arquivo"), "sheet": d.get("sheet_copia") or (d["win"]["prova"].get("sheet") if d.get("win") else None),
                              "candidatos": d["candidatos"]} for n, d in tipos.items()},
           "montagem": {"itens": [{"id": i["id"], "tipo": i["type"], "say": i["start"]["say"], "fim": i["end"], "params": i["params"]} for i in clean2["interludes"]], "cards": clean2["cards"], "hook": (build_spec(draft, clean2, env, meta, chosen["clean"].get("hook") or None))["hook"],
                        "removidos": dropped_log, "preflight": pf, "ok": final_ok, "spec": str(make.fontes(c, clip_id) / f"{out_name}.json")},
           "chamadas": led.rows}
    write_json(run_dir / "interludes_swarm.json", doc, indent=1)
    dt = time.perf_counter() - t0
    clog.step(f"interlude_designer concluído: {clip_id} - {'OK' if final_ok else 'FALHOU'}")
    clog.metric("phase_duration_s", round(dt, 3), phase="interlude_designer", clip=clip_id, ok=final_ok)
    return doc


# ---------------------------------------------------------------- render local + score + visão (sem tokens, exceto 1 requisição de visão)
def post_render(ctx: Ctx, clip_id: str, run_dir: Path, version: str = "c", log=print, out_name: str = OUT_NAME) -> dict:
    """render do spec `clip-i-swarm.json` (espera outro render ativo), clip-score e conferência por miniaturas (visual_check + sheets JPEG para olhar)."""
    import time
    from .. import make
    from . import visual_check
    c = ctx.c
    spec_path = make.fontes(c, clip_id) / f"{out_name}.json"
    for _ in range(90):
        busy = make._render_busy()
        if not busy:
            break
        log(f"  aguardando outro render terminar ({busy}) ...")
        time.sleep(20)
    rd = make.render(c, spec_path, RECIPE, version, clip_id)
    out = {"render": rd}
    if not rd["ok"]:
        return out
    out["score"] = make.score(c, clip_id, rd["rn"])
    mp4 = Path(rd["mp4"])
    thumbs = visual_check.extract_frames(mp4, 10, 360)
    tdir = run_dir / "interludes_swarm" / "miniaturas"
    tdir.mkdir(parents=True, exist_ok=True)
    paths = []
    for k, (t, jpg) in enumerate(thumbs):
        p = tdir / f"{clip_id}-{rd['rn']}-{k:02d}-{t:g}s.jpg"
        p.write_bytes(jpg)
        paths.append(p)
    out["miniaturas"] = [str(ai_proof.sheet(paths[:5], tdir / f"{clip_id}-{rd['rn']}-sheet-a.jpg", 360)), str(ai_proof.sheet(paths[5:], tdir / f"{clip_id}-{rd['rn']}-sheet-b.jpg", 360))]
    try:
        d = visual_check.check_video(ctx, mp4, 10)
        write_json(run_dir / f"visual_check_{clip_id}_{rd['rn']}.json", d, indent=1)
        out["visual_check"] = {"modelo": d["model"], "veredito": d["overall"]["verdict"], "achados": [f"{x['code']}: {x['detail']}" for x in d["achados"]], "resumo": d["overall"].get("summary", "")}
    except Exception as e:
        out["visual_check"] = {"falhou": f"{type(e).__name__}: {str(e)[:200]}"}
    return out


# ---------------------------------------------------------------- fase do grafo (opcional)
def run(ctx: Ctx) -> dict:
    """Fase `interludes` (opcional, depois do creator): roda o agente nos rascunhos do creator (`params.clips`, padrão: o primeiro). Retorna só o resumo; o registro completo vai a interludes_swarm.json."""
    crt = ctx.inputs["creator"]
    want = ctx.params.get("clips") or [d["segment_id"] for d in crt.get("drafts", [])][:int(ctx.params.get("max_clips", 1))]
    outs = []
    for cid in want:
        d = run_clip(ctx, cid, candidates=int(ctx.params.get("candidates", 3)), new_types=int(ctx.params.get("new_types", 0)), run_dir=ctx.run_dir)
        outs.append({"clip": cid, "ok": d["montagem"]["ok"], "requisicoes": d["requisicoes_total"], "aceitos": [n for n, t in d["tipos_novos"].items() if t["aceito"]],
                     "recusados": [n for n, t in d["tipos_novos"].items() if not t["aceito"]], "spec": d["montagem"]["spec"]})
    return {"schema": "interlude_designer_phase/1", "clips": outs}
