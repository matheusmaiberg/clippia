"""PRÉ-PORTÃO de código (0 requisição), logo depois da votação e ANTES do crítico: o que o código já sabe detectar não precisa gastar crítico/árbitro nem chegar
ao `rules_reviewer` só para ser bloqueado (caso Briggs: 6 de 6 pacotes bloqueados por pronome ou logo; Caleb: link/CTA do host dentro do payoff).

Detecta, no roteiro TOCADO de cada candidato:
  pronome_sem_dono      he/him/she/her nos primeiros ~12 s sem pessoa nomeada antes (fala, texto de tela ou nomes do mapa; vale para qualquer campanha)
  referente_ambiguo     as regras do pré-voo (`edit/preflight`) com o registro de pessoas
  abertura_host_cta     fala de abertura do host ("welcome back", "my guest today"), pedido de inscrição/link/cupom (CTA)
  patrocinio            marca de patrocínio (motor heurístico + pré-voo)
  logo_no_quadro        (só se a campanha define `logo_boxes` em cameras/cameras.json) câmera com logo dentro da janela da receita `split`
  apresentador_ausente  (só se campanha.json `exige_apresentador`) o apresentador (p.ex. CALEB) fala em < `apresentador_min_share` das unidades com falante conhecido (ANOTAÇÃO)
  anuncio_inteiro       >= 50% das unidades tocadas são patrocínio (descarta: objetivo)
e CONSERTA o que der, registrando cada ação: trocar o gancho por opção da ficha (`hook_options` das fichas que o clipe toca), cortar unidades iniciais, cortar a
unidade ofensora (`drop` do motor de edição), pôr o nome da pessoa no texto de tela (overlay) quando o pronome é da ficha. Depois reajusta a duração (`fit`).
REGRA DO USUÁRIO (2026-12-01): a SELEÇÃO não filtra por risco. O que não tem conserto vira ANOTAÇÃO de risco (`pregate.anotacoes`: código, unidade, correção sugerida) que segue
até o critic.gate.md; o usuário decide. Só descarta falha OBJETIVA: toca faixa excluída/antes do t_min (exclusoes.json) ou o clipe inteiro é anúncio. `imagem_negativa` não é checada aqui.
Cada campanha é independente: nenhuma lista de nomes ou câmera do Briggs mora aqui.
"""
from __future__ import annotations

import copy
import re

from core import campaign_cfg
from core.atomicio import read_json
from core.contracts import DUR_MAX, DUR_MIN, HOOK_MAX_S, HOOK_TOL_S, part_indices, parts_duration, validate_moment

from factories.moments import heuristic

from . import evidence, fit, hook, speakers
from .common import played

PRON = re.compile(r"\b(?:he|him|his|she|her|hers)\b", re.I)
HOST_OPEN = re.compile(
    r"\b(?:welcome (?:back )?to|what'?s (?:up|going on) (?:everybody|everyone|guys|y'?all)|on today'?s (?:show|episode)|today on the show|my guest (?:today|is)|"
    r"our guest (?:today|is)|i'?m your host|you'?re watching|this is the .{0,30}(?:show|podcast|channel)|it'?s .{1,25} here\b|(?:thanks|thank you) for (?:watching|tuning))", re.I)
CTA = re.compile(
    r"\b(?:subscribe|smash (?:that|the) (?:like|button)|hit (?:the )?(?:like|bell)|like (?:and|&) subscribe|link (?:is )?(?:in|below)|in the (?:description|comments)|"
    r"check (?:it )?out at|use (?:the )?(?:code|promo)|promo code|click (?:the )?link|patreon|(?:apply|sign up) (?:at|on|to)|go to [\w.-]{3,30}\.(?:com|net|org|co)|"
    r"(?:visit|head to) [\w.-]{3,30}\.(?:com|net|org|co)|dot com)\b", re.I)
MAX_ITER = 4
LEAD_TRIES = 3


class Gate:
    """Configuração e estado (câmeras em cache) do pré-portão de UMA campanha."""

    def __init__(self, ctx, stories: list[dict], names: list[str]):
        self.ctx, self.idx, self.stories, self.names = ctx, ctx.idx, stories or [], [n.lower() for n in names]
        self.cfg = campaign_cfg.load(ctx.c)
        self.t_min = float(ctx.params.get("t_min", 0.0))
        self.excl = evidence.exclude_ranges(ctx.c)
        cams = ctx.c.cameras / "cameras.json"
        self.cams = read_json(cams) if cams.exists() else {}
        self.logo_cams = {k for k, v in self.cams.items() if v.get("logo_boxes") and v.get("kind") != "ad"}
        self.exige = bool(self.cfg.get("exige_apresentador")) and bool(self.cfg.get("apresentador"))
        self.apres = str(self.cfg.get("apresentador") or "").upper()
        self.min_share = float(self.cfg.get("apresentador_min_share") or 0.2)
        self.recipe = None
        self.track: dict[str, str] = {}
        self.stats: dict[str, int] = {}

    # ------------------------------------------------------------- câmeras
    def _cam(self, ks: list[int]) -> dict[str, str]:
        if not (self.logo_cams or self.exige):
            return {}
        uids = [self.idx.units[k].uid for k in ks]
        got = speakers.camera_track(self.ctx.c, self.idx, self.ctx.units_key, uids)
        self.track.update(got)
        return got

    def _logo_cam_hit(self, cid: str) -> list[str]:
        cfg = self.cams.get(cid) or {}
        if not cfg.get("logo_boxes"):
            return []
        try:
            if self.recipe is None:
                from factories.edit import recipe as R
                self.recipe = R.load("podcasts/split")
            from factories.edit import preflight
            x0, y0, x1, y1 = preflight.crop_window(self.recipe, float(cfg["cx"]))
        except Exception:
            return [lg.get("nome", "logo") for lg in cfg["logo_boxes"]]           # sem receita para medir: conservador, a câmera inteira conta
        return [lg.get("nome", "logo") for lg in cfg["logo_boxes"] if x0 < lg["box"][2] and lg["box"][0] < x1 and y0 < lg["box"][3] and lg["box"][1] < y1]

    # ------------------------------------------------------------- detecção
    def story_refs(self, m: dict) -> list[dict]:
        ks = played(self.idx, m)
        if not ks:
            return []
        lo, hi = min(ks), max(ks)
        return [s for s in self.stories if self.idx.pos[s["u_start"]] <= hi and self.idx.pos[s["u_end"]] >= lo]

    def named(self, text: str, overlay: list[str]) -> bool:
        t = (text + " " + " ".join(overlay or [])).lower()
        return any(re.search(r"\b" + re.escape(n) + r"\b", t) for n in self.names)

    def detect(self, m: dict) -> list[dict]:
        idx, out = self.idx, []
        ks = played(idx, m)
        us = [idx.units[k] for k in ks]
        hk_ks = set(part_indices(idx, m["parts"][0])) if m.get("parts") and m["parts"][0].get("role") == "hook" else set()
        t, seen_pron, before = 0.0, False, ""
        for k, u in zip(ks, us):
            if PRON.search(u.text) and t <= 12.0 and not seen_pron:
                intra = u.text[:PRON.search(u.text).start()]
                if not self.named(before + " " + intra, m.get("overlay") or []):
                    out.append({"code": "pronome_sem_dono", "uids": [u.uid], "detail": f"«{u.text[:70]}»: pronome sem pessoa nomeada antes (fala ou texto de tela)"})
                seen_pron = True
            elif PRON.search(u.text):
                seen_pron = True
            before += " " + u.text
            t += u.dur
        body = [k for k in ks if k not in hk_ks]
        lead = [k for k in body[:3]]
        tail = [k for k in body[-2:]]
        ho = [idx.units[k].uid for k in ks if (HOST_OPEN.search(idx.units[k].text) and (k in hk_ks or k in lead or k in tail)) or (CTA.search(idx.units[k].text))]
        if ho:
            out.append({"code": "abertura_host_cta", "uids": list(dict.fromkeys(ho)), "detail": "fala de abertura do host / CTA / link: " + "; ".join(f"«{idx.units[idx.pos[u]].text[:50]}»" for u in ho[:2])})
        sp = [u.uid for u in us if heuristic.unit_features(u.text).get("sponsor")]
        if sp and len(set(sp)) >= 0.5 * max(len(us), 1):
            out.append({"code": "anuncio_inteiro", "uids": list(dict.fromkeys(sp)), "detail": f"{len(set(sp))} de {len(us)} unidades são patrocínio"})
        elif sp:
            out.append({"code": "patrocinio", "uids": list(dict.fromkeys(sp)), "detail": f"patrocínio em {len(set(sp))} unidade(s)"})
        try:
            from . import critic
            for r in critic.preflight_risks(idx, m):
                if r["code"] == "referente_ambiguo":
                    out.append({"code": "referente_ambiguo", "uids": [], "detail": r["detail"]})
                elif r["code"] == "patrocinio" and not sp:
                    out.append({"code": "patrocinio", "uids": [], "detail": r["detail"]})
        except Exception:
            pass
        if self.logo_cams or self.exige:
            tr = self._cam(ks)
            if self.logo_cams and tr:
                bad = [u.uid for u in us if tr.get(u.uid) in self.logo_cams and self._logo_cam_hit(tr[u.uid])]
                if bad:
                    out.append({"code": "logo_no_quadro", "uids": bad, "detail": f"logo de terceiros no quadro em {len(bad)} unidade(s) (cameras.json logo_boxes)"})
            if self.exige and tr:
                tot, hit = 0.0, 0.0
                for u in us:
                    sp_ = speakers.speaker_of(tr.get(u.uid, "?"), self.cams)
                    if sp_ not in ("?", "AD", "WIDE"):
                        tot += u.dur
                        hit += u.dur if sp_ == self.apres else 0.0
                if tot >= 6.0 and hit / tot < self.min_share:
                    out.append({"code": "apresentador_ausente", "uids": [], "detail": f"{self.apres} em câmera em {hit / tot:.0%} do falante conhecido (mín. {self.min_share:.0%})"})
                elif tot < 6.0:
                    self.stats["apresentador_nao_verificado"] = self.stats.get("apresentador_nao_verificado", 0) + 1
        return out

    # ------------------------------------------------------------- reconstrução do momento
    def rebuild(self, m: dict, parts: list[dict], hook_uid: str | None = None, overlay: list[str] | None = None) -> dict | None:
        idx = self.idx
        try:
            ks = [k for p in parts for k in part_indices(idx, p)]
            if not ks:
                return None
            out = dict(m)
            out["parts"] = parts
            out["u_start"], out["u_end"] = idx.units[min(ks)].uid, idx.units[max(ks)].uid
            out["start"], out["end"] = round(idx.units[min(ks)].start, 3), round(idx.units[max(ks)].end, 3)
            out["dur"] = round(parts_duration(idx, parts), 3)
            if hook_uid:
                hk = part_indices(idx, parts[0])
                out["hook_uid"] = hook_uid
                out["hook"] = hook._phrase(idx, hk[0], hk[-1], None)
            if overlay is not None:
                out["overlay"] = overlay
            return out if not validate_moment(out, idx, 0.0, 1e9, HOOK_MAX_S + HOOK_TOL_S) else None
        except (KeyError, ValueError, TypeError, IndexError):
            return None

    def drop_units(self, m: dict, uids: list[str]) -> dict | None:
        idx = self.idx
        if not m.get("parts") or not uids:
            return None
        parts, kill = copy.deepcopy(m["parts"]), {idx.pos[u] for u in uids if u in idx.pos}
        hk0 = set(part_indices(idx, parts[0])) if parts[0].get("role") == "hook" else set()
        if kill & hk0:
            return None                                              # gancho se resolve trocando o gancho, não cortando
        out = []
        for p in parts:
            ks = part_indices(idx, p)
            mine = [idx.units[k].uid for k in ks if k in kill]
            if mine:
                if len(mine) == len(ks):
                    if p.get("role") in ("hook", "payoff"):
                        return None
                    continue
                p["drop"] = sorted(set(p.get("drop") or []) | set(mine), key=lambda u: idx.pos[u])
            out.append(p)
        return self.rebuild(m, out)

    def swap_hook(self, m: dict, new_uid: str) -> dict | None:
        idx = self.idx
        parts = copy.deepcopy(m.get("parts") or [])
        if not parts or parts[0].get("role") != "hook" or new_uid not in idx.pos:
            return None
        old = set(part_indices(idx, parts[0]))
        new_k = idx.pos[new_uid]
        if new_k in old:
            return None
        for p in parts[1:]:
            if p.get("drop"):
                p["drop"] = [u for u in p["drop"] if idx.pos[u] not in old]
                if not p["drop"]:
                    p.pop("drop")
        for p in parts[1:]:
            i, j = idx.span(p["u_start"], p["u_end"])
            if i <= new_k <= j and new_k in part_indices(idx, p):
                ks = part_indices(idx, p)
                if len(ks) == 1:
                    if p.get("role") == "payoff":
                        return None
                    parts.remove(p)
                else:
                    p["drop"] = sorted(set(p.get("drop") or []) | {new_uid}, key=lambda u: idx.pos[u])
                break
        parts[0] = {"role": "hook", "u_start": new_uid, "u_end": new_uid}
        return self.rebuild(m, parts, hook_uid=new_uid)

    def alts(self, m: dict) -> list[str]:
        from .moment_finder import story_alts
        return [u for u in story_alts(self.idx, self.stories, m) if u != m.get("hook_uid")]

    # ------------------------------------------------------------- consertos
    def _clean_of(self, m: dict, code: str) -> bool:
        return not any(f["code"] == code for f in self.detect(m))

    def fix(self, m: dict, f: dict) -> tuple[dict | None, str]:
        idx, code = self.idx, f["code"]
        hook_uid = m.get("hook_uid")
        if code in ("abertura_host_cta", "patrocinio") and f["uids"]:
            if len(set(f["uids"])) > 3 and code == "patrocinio":
                return None, "patrocínio longo demais para cortar: conferir no portão"
            cur = m
            if hook_uid in f["uids"]:
                for a in self.alts(cur):
                    if a in f["uids"]:
                        continue
                    n = self.swap_hook(cur, a)
                    if n is not None:
                        cur = n
                        break
                else:
                    return None, "gancho é a própria fala do host/patrocínio e não há opção da ficha"
            rest = [u for u in f["uids"] if u != cur.get("hook_uid") and u in {idx.units[k].uid for k in played(idx, cur)}]
            if rest:
                cur = self.drop_units(cur, rest)
                if cur is None:
                    return None, "cortar a unidade esvaziaria uma parte essencial"
            return cur, f"cortou {', '.join(f['uids'][:4])}" + (f"; gancho trocado por {cur.get('hook_uid')}" if cur.get("hook_uid") != hook_uid else "")
        if code == "logo_no_quadro":
            if len(set(f["uids"])) > 0.3 * max(len(played(idx, m)), 1):
                return None, "logo em mais de 30% das unidades"
            n = self.drop_units(m, list(dict.fromkeys(f["uids"])))
            return (n, f"cortou {len(set(f['uids']))} unidade(s) com logo") if n else (None, "não deu para cortar as unidades com logo")
        if code in ("pronome_sem_dono", "referente_ambiguo"):
            first = [idx.units[k].uid for k in played(idx, m) if k not in set(part_indices(idx, m["parts"][0]))][:LEAD_TRIES] if m.get("parts") else []
            tries: list[tuple[str, dict | None]] = []
            for n_drop in range(1, LEAD_TRIES + 1):                  # 1) cortar unidades iniciais do corpo
                tries.append((f"cortou as {n_drop} unidade(s) iniciais do corpo", self.drop_units(m, first[:n_drop]) if len(first) >= n_drop else None))
            for a in self.alts(m)[:3]:                              # 2) gancho por opção da ficha, sozinho e depois cortando início
                base = self.swap_hook(m, a)
                tries.append((f"gancho trocado por {a}", base))
                if base is not None:
                    f2 = [idx.units[k].uid for k in played(idx, base) if k not in set(part_indices(idx, base["parts"][0]))][:2]
                    for n_drop in (1, 2):
                        if len(f2) >= n_drop:
                            tries.append((f"gancho trocado por {a} + cortou {n_drop} inicial(is)", self.drop_units(base, f2[:n_drop])))
            for desc, cand in tries:
                if cand is not None and self._clean_of(cand, code):
                    return cand, desc
            if code == "pronome_sem_dono":                            # 3) nome da pessoa no texto de tela (ficha: referents)
                for s in self.story_refs(m):
                    for r in s.get("referents") or []:
                        nm = re.sub(r"[^A-Za-z0-9 .'-]", "", str(r.get("refers_to", ""))).strip().upper()
                        if nm and nm != "?" and len(nm) <= 24 and re.match(PRON, str(r.get("pronoun", "he"))):
                            parts = m.get("parts") or [{"role": "clip", "u_start": m["u_start"], "u_end": m["u_end"]}]
                            n = self.rebuild(m, parts, overlay=[nm])
                            if n is not None and self._clean_of(n, code):
                                return n, f"texto de tela com o nome «{nm}» (ficha {s['id']})"
            return None, "sem conserto (cortar início/trocar gancho/nome na tela não resolveram)"
        return None, "sem conserto automático"

    # ------------------------------------------------------------- um candidato
    def process(self, m: dict, words) -> tuple[dict | None, dict]:
        """-> (momento consertado | None só por falha OBJETIVA, info{estado: limpo|consertado|anotado|descartado, acoes[], anotacoes[]}). Nunca descarta por risco."""
        acoes, notes, giveup = [], [], set()
        found = self.detect(m)
        achados0 = [f["code"] for f in found]
        cur = m
        if any(f["code"] == "anuncio_inteiro" for f in found):
            f = next(f for f in found if f["code"] == "anuncio_inteiro")
            return None, {"estado": "descartado", "motivo": "anuncio_inteiro", "detalhe": f["detail"], "achados": achados0, "acoes": []}
        for _ in range(MAX_ITER + 2):
            todo = [f for f in found if f["code"] not in giveup]
            if not todo:
                break
            f = todo[0]
            n, how = self.fix(cur, f)
            n = self._refit(n, words) if n is not None else None
            if n is None:
                giveup.add(f["code"])
                notes.append({"code": f["code"], "uid": (f["uids"] or [None])[0], "detalhe": f["detail"][:200], "correcao_sugerida": how if how and "sem conserto" not in how else _sugestao(f)})
                continue
            acoes.append({"achado": f["code"], "acao": how, "dur": n.get("dur")})
            cur, found = n, self.detect(n)
        for f in found:                                           # o que sobrou depois dos consertos = anotação (não há veto)
            if not any(x["code"] == f["code"] for x in notes):
                notes.append({"code": f["code"], "uid": (f["uids"] or [None])[0], "detalhe": f["detail"][:200], "correcao_sugerida": _sugestao(f)})
        if evidence.touches_blocked(self.idx, played(self.idx, cur), self.t_min, self.excl):
            return None, {"estado": "descartado", "motivo": "faixa_excluida", "detalhe": "toca região bloqueada (antes do t_min ou faixa de exclusoes.json)", "achados": achados0, "acoes": acoes}
        return cur, {"estado": "anotado" if notes else ("consertado" if acoes else "limpo"), "achados": achados0, "acoes": acoes, "anotacoes": notes}

    def _refit(self, m: dict, words) -> dict | None:
        d = m.get("dur") or parts_duration(self.idx, m["parts"])
        if DUR_MIN <= d <= DUR_MAX:
            return m
        fm, info = fit.fit_parts(self.idx, m, words, self.ctx.params.get("fit"), self.ctx.params.get("retention"), self.names, self.t_min)
        return fm if fm is not None and info.get("estado") in ("ajustado", "dentro") else None


def _sugestao(f: dict) -> str:
    return {"pronome_sem_dono": "pôr o nome da pessoa no texto de tela ou cortar/trocar o início", "referente_ambiguo": "trazer a fala que diz quem é quem ou usar uma só pessoa",
            "abertura_host_cta": "cortar a fala do host/CTA " + ", ".join(f.get("uids", [])[:3]), "patrocinio": "cortar o trecho de patrocínio " + ", ".join(f.get("uids", [])[:3]),
            "logo_no_quadro": "cortar as unidades " + ", ".join(f.get("uids", [])[:3]) + " ou usar outra câmera/receita", "apresentador_ausente": "conferir se o apresentador precisa aparecer"
            }.get(f["code"], "conferir no portão")


def apply_adjust(g: Gate, m: dict, adj: dict) -> tuple[dict, dict]:
    """Ajuste ESTRUTURADO do árbitro (critic/3: `adjust_struct`): {trocar_gancho_por: uID, cortar_inicio: [uID], cortar_fim: [uID]}; só IDs de unidades do clipe/da ficha,
    nunca fala nova. -> (momento, relatório). Passo inválido é ignorado e registrado."""
    rep, cur = {"aplicados": [], "ignorados": []}, m
    if adj.get("trocar_gancho_por"):
        n = g.swap_hook(cur, adj["trocar_gancho_por"])
        if n is not None:
            cur = n
            rep["aplicados"].append(f"gancho -> {adj['trocar_gancho_por']}")
        else:
            rep["ignorados"].append(f"gancho {adj['trocar_gancho_por']} inválido")
    for key in ("cortar_inicio", "cortar_fim"):
        us = [u for u in adj.get(key) or [] if isinstance(u, str)]
        if us:
            n = g.drop_units(cur, us)
            if n is not None:
                cur = n
                rep["aplicados"].append(f"{key}: {', '.join(us)}")
            else:
                rep["ignorados"].append(f"{key}: {', '.join(us)} não pôde ser cortado")
    return cur, rep


def parse_adjust(raw, idx, m: dict, alts: list[str]) -> dict:
    """Valida o `ajuste` do árbitro: IDs existentes; trocar_gancho_por só entre as opções da ficha; cortes só de unidades tocadas (não do gancho)."""
    if not isinstance(raw, dict):
        return {}
    ks = {idx.units[k].uid for k in played(idx, m)}
    hk = {idx.units[k].uid for k in part_indices(idx, m["parts"][0])} if m.get("parts") and m["parts"][0].get("role") == "hook" else set()
    out = {}
    g = raw.get("trocar_gancho_por")
    if isinstance(g, str) and g in alts:
        out["trocar_gancho_por"] = g
    for key in ("cortar_inicio", "cortar_fim"):
        us = [u for u in raw.get(key) or [] if isinstance(u, str) and u in ks and u not in hk]
        if us:
            out[key] = us[:4]
    return out
