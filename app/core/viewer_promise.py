"""Contrato da promessa do viewer (1s) + avaliacao deterministica pura.

Sem I/O, sem LLM. Define o shape serializavel do PRD momentos-promessa-viewer
(viewer_effect/promise_1s/payoff_proof/context_ok) e heuristicas minimas de
promessa concreta no texto de abertura. Retorna achados no formato do preflight
({nivel,codigo,t,msg}) para encaixe futuro sem acoplamento.
"""
from __future__ import annotations

import re
from typing import Any

VIEWER_EFFECTS = (
    "curiosidade",
    "tensao",
    "surpresa",
    "admiracao",
    "indignacao",
    "empatia",
    "alivio",
)

REQUIRED_FIELDS = ("viewer_effect", "promise_1s", "payoff_proof", "context_ok")

# Abertura que nao promete nada concreto ao viewer frio (saudacao/CTA/setup de host).
HOST_GREETING = re.compile(
    r"\b(?:welcome(?:\s+back)?\s+to|what'?s\s+(?:up|going\s+on)(?:\s+(?:everybody|everyone|guys|y'?all))?|"
    r"hey\s+(?:everybody|everyone|guys|y'?all)|(?:good\s+)?(?:morning|afternoon|evening)\s+(?:everybody|everyone|guys|y'?all)|"
    r"on\s+today'?s\s+(?:show|episode|podcast)|today\s+on\s+the\s+show|my\s+guest\s+(?:today\s+)?is|"
    r"our\s+guest\s+(?:today\s+)?is|i'?m\s+your\s+host|you'?re\s+watching|thanks\s+for\s+(?:watching|tuning|joining))\b",
    re.I,
)
CTA = re.compile(
    r"\b(?:subscribe|like\s+and\s+subscribe|hit\s+(?:the\s+)?(?:like|bell|button)|smash\s+(?:that\s+)?(?:like\s+)?button|"
    r"link\s+in\s+(?:bio|description|comments)|comment\s+below|leave\s+a\s+comment|follow\s+me|follow\s+us|"
    r"check\s+out\s+(?:my|our|the)|use\s+code|promo\s+code)\b",
    re.I,
)

# Deicticos/pronomes que, sem ancora concreta, deixam o viewer sem referente.
PRONOUNS = re.compile(r"\b(?:he|him|his|she|her|hers|they|them|their|theirs)\b", re.I)
DEICTIC_START = re.compile(r"^(?:this|that|these|those|it)\b", re.I)
DEICTIC_THIS_THAT = re.compile(r"\b(?:this|that|these|those)\b", re.I)

# Ancora concreta minima: numero, nome proprio (Maiuscula no meio), aspas.
NUMBER = re.compile(r"\b\d[\d,.:]*\b")
QUOTED = re.compile(r"[\"'][^\"'']{2,}[\"']")
# Palavra capitalizada que nao abre a frase (heuristica de nome proprio / entidade).
MID_CAP = re.compile(r"(?<!^)(?<![.!?]\s)(?<![|]\s)\b[A-Z][a-z]{2,}\b")

_STOP = frozenset({
    "the", "a", "an", "and", "or", "but", "if", "then", "so", "to", "of", "in", "on", "at", "for", "with", "by",
    "from", "into", "after", "before", "about", "over", "was", "is", "are", "were", "be", "been", "it", "its",
    "this", "that", "these", "those", "i", "you", "he", "she", "we", "they", "my", "your", "his", "her", "our",
    "their", "me", "him", "them", "us", "do", "does", "did", "have", "has", "had", "will", "would", "can", "could",
    "should", "just", "very", "really", "not", "no", "up", "out", "when", "what", "how", "why", "who", "all",
    "one", "two", "three", "get", "got", "go", "went", "said", "say", "says", "thing", "something", "anything",
    "someone", "somebody", "everyone", "everybody", "nobody", "guy", "guys", "stuff",
    "o", "a", "os", "as", "um", "uma", "de", "do", "da", "em", "no", "na", "e", "ou", "mas", "se", "que", "com",
    "por", "para", "ele", "ela", "eles", "elas", "eu", "nos", "nao", "não", "foi", "era", "ser", "isso", "isto",
    "aquilo", "esse", "essa", "este", "esta", "algo", "alguem", "ninguém", "coisa",
})

# Sujeitos genericos/vagos: capitalizados no inicio de frase, mas nao sao ancora concreta.
_GENERIC_SUBJECTS = frozenset({
    "everything", "something", "nothing", "anything", "everyone", "everybody", "someone", "somebody",
    "nobody", "anybody", "people", "person", "man", "woman", "men", "women", "kid", "kids", "child", "children",
    "money", "life", "things", "stuff", "time", "world", "love", "hate", "fear", "truth", "lies",
    "story", "video", "moment", "day", "night", "year", "years", "week", "month",
    "way", "place", "idea", "reason", "problem", "question", "answer",
    "work", "job", "home", "house", "school", "game", "show", "news",
    "history", "future", "science", "nature", "power", "change", "changes",
    "everywhere",
})

# Palavras de overlay/hype que nao nomeiam entidade concreta por si so.
_OVERLAY_GENERIC = frozenset({
    "crazy", "insane", "wild", "shocking", "unbelievable", "amazing", "incredible", "epic", "horrible", "terrible",
    "moment", "moments", "story", "stories", "video", "clip", "scene", "part",
    "fight", "knockout", "match", "game", "round", "title", "belt", "championship", "champion",
    "big", "huge", "best", "worst", "most", "real", "true", "full", "new", "old",
    "tonight", "today", "tomorrow", "yesterday", "finally", "never", "always",
    "must", "watch", "look", "wait", "seen", "breaking", "exclusive", "secret", "revealed",
    "top", "bottom", "first", "last", "only", "whole", "entire",
    "coach", "king", "boss", "legend", "goat",
    "upset", "showdown", "comeback", "twist", "changer", "drama", "battle", "war", "beef",
    "reaction", "responds", "response", "exposed", "destroyed", "ended", "wins", "loses",
})


def _content_tokens(text: str) -> set[str]:
    out: set[str] = set()
    for tok in re.findall(r"[a-zà-ÿ0-9][a-zà-ÿ0-9'\-]*", str(text).lower()):
        tok = tok.strip("'-")
        if not tok or tok in _STOP or (len(tok) < 3 and not tok.isdigit()):
            continue
        out.add(tok)
    return out


def _name_like(token: str) -> bool:
    """Token que pode funcionar como ancora de sujeito (nome/entidade), nao deictico."""
    t = token.strip("'\"-")
    return len(t) >= 4 and t.lower() not in _STOP


def _has_concrete_anchor(text: str, overlay_text: str = "") -> bool:
    blob = f"{text} {overlay_text}".strip()
    if not blob:
        return False
    if NUMBER.search(blob) or QUOTED.search(blob):
        return True
    # Nome proprio no meio do texto (entidade).
    if MID_CAP.search(text):
        return True
    # Overlay muitas vezes traz o sujeito em CAIXA ALTA (ex.: "GEORGE FOREMAN").
    # Aceita so quando ha evidencia de entidade real: 2+ tokens nome-like na mesma linha
    # e pelo menos 2 nao-genericos/hype. "HUGE UPSET" (1 generico + 1 comum) nao ancora.
    for line in str(overlay_text).splitlines():
        toks = [w for w in re.findall(r"[A-Za-zÀ-ÿ']+", line) if len(w) >= 3]
        name_like = [w for w in toks if w[0].isupper() and _name_like(w)]
        non_generic = [w for w in name_like if w.lower() not in _OVERLAY_GENERIC]
        if len(name_like) >= 2 and len(non_generic) >= 2:
            return True
    # Nome proprio no inicio do texto tambem conta (ex.: "Tyson said..." / "Mike Tyson...").
    words = re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'\-]*", text)
    if len(words) >= 2 and words[0][0].isupper() and words[1][0].isupper() and _name_like(words[0]) and _name_like(words[1]):
        return True
    if words and words[0][0].isupper() and _name_like(words[0]) and words[0].lower() not in _GENERIC_SUBJECTS:
        # Primeira palavra capitalizada pode ser nome (ex.: "Tyson walked in...").
        # So aceita quando nao e sujeito generico e ha sinal de frase concreta (acao em minusculas depois).
        rest = words[1:]
        if any(w[0].islower() for w in rest):
            return True
    return False


def normalize_context_ok(value: Any) -> dict[str, Any]:
    """Normaliza context_ok para {"ok": bool|None, "note": str}."""
    if isinstance(value, dict):
        ok = value.get("ok")
        if not isinstance(ok, bool):
            ok = None
        note = value.get("note")
        return {"ok": ok, "note": "" if note is None else str(note)}
    if isinstance(value, bool):
        return {"ok": value, "note": ""}
    return {"ok": None, "note": "" if value is None else str(value)}


def validate_contract(data: dict[str, Any]) -> list[str]:
    """Erros de shape/obrigatoriedade do contrato. Vazio = contrato preenchido."""
    errs: list[str] = []
    if not isinstance(data, dict):
        return ["contrato precisa ser um objeto"]

    effect = data.get("viewer_effect")
    if effect not in VIEWER_EFFECTS:
        errs.append(f"viewer_effect invalido: {effect!r}")

    promise = data.get("promise_1s")
    if not isinstance(promise, str) or not promise.strip():
        errs.append("promise_1s ausente ou vazia")

    payoff = data.get("payoff_proof")
    if not isinstance(payoff, str) or not payoff.strip():
        errs.append("payoff_proof ausente ou vazio")

    if "context_ok" not in data:
        errs.append("context_ok ausente")
    else:
        ctx = normalize_context_ok(data.get("context_ok"))
        if ctx["ok"] is None:
            errs.append("context_ok precisa ser bool (ou {ok: bool, note: ...})")
        elif ctx["ok"] is False and not ctx["note"].strip():
            errs.append("context_ok=false exige nota explicando o que falta")

    return errs


def evaluate_opening(text: str, *, payoff_text: str = "", overlay_text: str = "") -> list[dict[str, Any]]:
    """Achados deterministicos de clareza da promessa no 1s.

    Nao usa LLM nem I/O. Nao substitui o preflight completo (que tem registry/script):
    cobre as heuristicas minimas do PRD sobre o texto de abertura percebido.
    """
    text = str(text or "").strip()
    overlay_text = str(overlay_text or "").strip()
    payoff_text = str(payoff_text or "").strip()
    out: list[dict[str, Any]] = []
    if not text and not overlay_text:
        return [{"nivel": "ERRO", "codigo": "promessa_abertura_vazia", "t": 0.0,
                 "msg": "abertura vazia: o viewer nao recebe promessa no 1s"}]

    combined = " ".join(x for x in (text, overlay_text) if x).strip()
    anchor = _has_concrete_anchor(text, overlay_text)

    if HOST_GREETING.search(text):
        out.append({"nivel": "ERRO", "codigo": "promessa_abertura_host", "t": 0.0,
                    "msg": f"abertura de host/saudacao: \"{text[:80]}\""})

    if CTA.search(text):
        out.append({"nivel": "ERRO", "codigo": "promessa_cta", "t": 0.0,
                    "msg": f"CTA na abertura: \"{text[:80]}\""})

    pron = PRONOUNS.search(text)
    deictic_start = DEICTIC_START.search(text)
    deictic_any = DEICTIC_THIS_THAT.search(text)
    if pron and not anchor:
        out.append({"nivel": "ERRO", "codigo": "promessa_pronome_orfao", "t": 0.0,
                    "msg": f"pronome '{pron.group(0).lower()}' sem referente concreto na abertura: \"{text[:80]}\""})

    # "This/that/it ..." sem ancora concreta: deictico vazio (ex.: "This is something they could do").
    # Evita duplicar quando o deictico inicial ja foi capturado.
    if deictic_start and not anchor:
        out.append({"nivel": "ERRO", "codigo": "promessa_deictico_sem_referente", "t": 0.0,
                    "msg": f"abertura com '{deictic_start.group(0).lower()}' sem referente concreto: \"{text[:80]}\""})
    elif deictic_any and not anchor and not pron:
        out.append({"nivel": "ERRO", "codigo": "promessa_deictico_sem_referente", "t": 0.0,
                    "msg": f"'{deictic_any.group(0).lower()}' sem referente concreto na abertura: \"{text[:80]}\""})

    if not anchor:
        out.append({"nivel": "ERRO", "codigo": "promessa_sem_ancora_concreta", "t": 0.0,
                    "msg": f"abertura sem entidade/numero/ancora concreta: \"{combined[:80]}\""})

    if payoff_text:
        hook_toks = _content_tokens(combined)
        payoff_toks = _content_tokens(payoff_text)
        if hook_toks and payoff_toks and not (hook_toks & payoff_toks):
            out.append({"nivel": "AVISO", "codigo": "promessa_nao_alinha_payoff", "t": 0.0,
                        "msg": f"abertura nao compartilha palavra de conteudo com o payoff: \"{text[:60]}\" -> \"{payoff_text[:60]}\""})

    return out


def gate(data: dict[str, Any], *, opening_text: str = "", payoff_text: str = "", overlay_text: str = "") -> dict[str, Any]:
    """Decisao deterministica: passa gate ou vai para reserva.

    Regra do PRD: passa quando promise_1s e concreta E payoff_proof existe E context_ok ok.
    Avalia `promise_1s` do contrato (quando presente) e, se fornecido, tambem `opening_text`.
    Falha se qualquer texto avaliado violar heuristica de concretude.
    """
    contract_errors = validate_contract(data)
    promise_text = str(data.get("promise_1s") or "").strip() if isinstance(data, dict) else ""
    opening = str(opening_text or "").strip()

    texts_to_eval: list[tuple[str, str]] = []
    if promise_text:
        texts_to_eval.append(("promise_1s", promise_text))
    if opening and opening != promise_text:
        texts_to_eval.append(("opening_text", opening))
    if not texts_to_eval:
        texts_to_eval.append(("opening_text", ""))

    findings: list[dict[str, Any]] = []
    reasons: list[str] = list(contract_errors)
    seen: set[tuple[str, str]] = set()
    for _source, txt in texts_to_eval:
        for f in evaluate_opening(txt, payoff_text=payoff_text, overlay_text=overlay_text):
            key = (str(f.get("codigo", "")), str(f.get("msg", "")))
            if key in seen:
                continue
            seen.add(key)
            findings.append(f)
            if f["nivel"] == "ERRO":
                reasons.append(f"{f['codigo']}: {f['msg']}")

    ctx = normalize_context_ok(data.get("context_ok") if isinstance(data, dict) else None)
    status = "pass" if not reasons and ctx["ok"] is True else "reserva"
    return {
        "status": status,
        "reasons": reasons,
        "findings": findings,
        "contract_errors": contract_errors,
    }
