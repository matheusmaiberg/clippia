"""Gera `documentos/contexto-<ep>.md` a partir da transcrição completa.

Pós-transcrição automático (hook em `transcribe/cli.py`): IA primeiro, fallback
determinístico. Best-effort: falha NUNCA quebra a transcrição.
Fonte: transcricao/<ep>.txt (preferido) ou <ep>.json (segmentos). NÃO usa falas.txt.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from core.atomicio import read_json, write_text
from core.paths import Campaign

SCHEMA = "context/1"
PROMPT_ID = "context_episode_v1"
DEFAULT_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
MAX_TRANSCRIPT_CHARS = 120_000  # cap defensivo para prompt


def context_path(c: Campaign, episode: str = "") -> Path:
    ep = c.episode_id(episode)
    return c.documentos / f"contexto-{ep}.md"


def _fmt_ts(seconds: float) -> str:
    s = max(0, int(round(float(seconds))))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def _fmt_range(a: float, b: float) -> str:
    return f"{_fmt_ts(a)}-{_fmt_ts(b)}"


def _load_json_transcript(c: Campaign, ep: str) -> dict | None:
    p = c.transcricao / f"{ep}.json"
    if not p.exists():
        # fallback: some campaigns use transcript() path
        p2 = c.transcript(ep)
        p = p2 if p2.exists() else p
    if not p.exists():
        return None
    try:
        obj = read_json(p)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _segments_from_json(obj: dict | None) -> list[dict]:
    if not obj:
        return []
    raw = obj.get("segments") or []
    out = []
    for i, s in enumerate(raw):
        if not isinstance(s, dict):
            continue
        text = str(s.get("text") or "").strip()
        if not text:
            continue
        out.append({
            "id": s.get("id", i),
            "start": float(s.get("start", 0.0) or 0.0),
            "end": float(s.get("end", 0.0) or 0.0),
            "text": text,
        })
    return out


def _text_from_segments(segments: list[dict]) -> str:
    lines = []
    for s in segments:
        lines.append(f"[{s['id']}|{s['start']:.1f}] {s['text']}")
    return "\n".join(lines)


def load_source(c: Campaign, episode: str = "") -> dict:
    """Carrega fonte da transcrição. Prefere .txt; fallback .json segmentos."""
    ep = c.episode_id(episode)
    txt_path = c.transcricao / f"{ep}.txt"
    json_obj = _load_json_transcript(c, ep)
    segments = _segments_from_json(json_obj)
    duration = float((json_obj or {}).get("duration") or (segments[-1]["end"] if segments else 0.0) or 0.0)

    if txt_path.exists():
        text = txt_path.read_text(encoding="utf-8", errors="replace").strip()
        source = str(txt_path.relative_to(c.root)).replace("\\", "/")
        if not text and segments:
            text = _text_from_segments(segments)
            source = str((c.transcricao / f"{ep}.json").relative_to(c.root)).replace("\\", "/")
    elif segments:
        text = _text_from_segments(segments)
        source = str((c.transcricao / f"{ep}.json").relative_to(c.root)).replace("\\", "/")
    else:
        raise FileNotFoundError(
            f"transcrição não encontrada para {ep}: esperado {txt_path} ou {c.transcricao / f'{ep}.json'}"
        )

    return {
        "episode": ep,
        "text": text,
        "source": source,
        "segments": segments,
        "duration": duration,
    }


def load_episode_map(c: Campaign, episode: str = "") -> dict | None:
    """Lê episode_map.json se existir (opcional, só enriquecimento)."""
    ep = c.episode_id(episode)
    candidates = [
        c.runs / "episode_map.json",
        c.cache_dir / "episode_map.json",
        c.interno / "episode_map.json",
    ]
    # also look for recent run dirs
    try:
        if c.runs.exists():
            for p in sorted(c.runs.glob("*/episode_map.json"), reverse=True):
                candidates.append(p)
    except Exception:
        pass
    for p in candidates:
        if p.exists():
            try:
                obj = read_json(p)
                if isinstance(obj, dict) and obj.get("chapters"):
                    return obj
            except Exception:
                continue
    return None

_STOP = {
    "the","and","that","this","with","you","for","was","are","but","have","not","they","what","from","all","just","like","about","when","your","his","her","she",
    "him","them","one","out","who","get","had","how","our","their","been","did","its","can","said","into","would","there","then","more","some","really","know",
    "yeah","okay","right","going","got","well","dont","dont","it's","i'm","i've","we're","that's","he's","she's","you're","can't","didn't","doesn't","ain't",
    "um","uh","oh","gonna","wanna","porque","para","com","uma","que","isso","como","mas","mais","muito","quando","aqui","isso","essa","esse","esta","este",
    "dele","dela","eles","elas","nao","não","sim","por","dos","das","foi","ser","tem","tinha","vou","vai","era","sao","são","acho","cara","tipo","entao","então",
}


def _words(text: str) -> list[str]:
    return re.findall(r"[A-Za-zÀ-ÿ0-9']{2,}", text or "")


def _norm_word(w: str) -> str:
    return w.lower().strip("'")


def _is_name_token(w: str) -> bool:
    return bool(re.match(r"^[A-ZÀ-Ý][a-zà-ÿ]+(?:'[A-Za-z]+)?$", w))


def _extract_names(segments: list[dict], episode_map: dict | None, limit: int = 30) -> list[dict]:
    names: list[dict] = []
    seen: set[str] = set()

    def add(nome: str, papel: str = "", notas: str = ""):
        key = nome.strip().lower()
        if not key or key in seen:
            return
        seen.add(key)
        names.append({"nome": nome.strip(), "papel": papel, "notas": notas})

    if episode_map:
        for p in (episode_map.get("people") or []):
            if isinstance(p, dict) and p.get("name"):
                add(str(p["name"]), str(p.get("role") or ""), str(p.get("notes") or "")[:180])
        for b in (episode_map.get("brands") or []):
            if isinstance(b, dict) and b.get("name"):
                add(str(b["name"]), "marca", "citada no episódio (confirmar contexto)")

    counts: dict[str, int] = {}
    display: dict[str, str] = {}
    for s in segments:
        tokens = re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'.-]*", s.get("text") or "")
        i = 0
        while i < len(tokens):
            t = tokens[i]
            if _is_name_token(t):
                # capture up to 3-word capitalized name
                parts = [t]
                j = i + 1
                while j < len(tokens) and len(parts) < 3 and _is_name_token(tokens[j]):
                    parts.append(tokens[j]); j += 1
                if len(parts) >= 2:
                    name = " ".join(parts)
                    k = name.lower()
                    counts[k] = counts.get(k, 0) + 1
                    display.setdefault(k, name)
                    i = j
                    continue
                # single token: count but only keep if repeated and not sentence-start-noise
                k = t.lower()
                counts[k] = counts.get(k, 0) + 1
                display.setdefault(k, t)
            i += 1

    # keep frequent names not already added
    for k, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        if n < 2:
            continue
        nome = display[k]
        if nome.lower() in {"i", "the", "a", "and", "but", "he", "she", "it", "we", "they", "you"}:
            continue
        add(nome, "", f"mencionado {n}x na transcrição (heurística)")
        if len(names) >= limit:
            break
    return names[:limit]


def _chunk_topics(segments: list[dict], episode_map: dict | None, duration: float) -> list[dict]:
    if not segments:
        return []
    # Prefer episode_map chapters when available (no duplication of full map; just a summary view)
    chapters = (episode_map or {}).get("chapters") if isinstance(episode_map, dict) else None
    if isinstance(chapters, list) and chapters:
        topics = []
        for i, ch in enumerate(chapters, 1):
            if not isinstance(ch, dict):
                continue
            start = float(ch.get("start", 0.0) or 0.0)
            end = float(ch.get("end", 0.0) or 0.0)
            # derive text window from segments
            window = [s for s in segments if s["end"] >= start - 1 and s["start"] <= end + 1]
            resumo = _window_summary(window) or str(ch.get("summary") or "")[:220]
            titulo = str(ch.get("title") or f"Tópico {i}").strip()[:90]
            termos = _topic_terms(window)
            topics.append({
                "titulo": titulo,
                "faixa": _fmt_range(start, end) if end > start else _fmt_ts(start),
                "inicio_s": round(start, 2),
                "fim_s": round(end, 2),
                "resumo": resumo,
                "termos": termos,
            })
        if topics:
            return topics

    # Fallback: 5-minute windows
    window_s = 300.0
    topics = []
    t = 0.0
    end_limit = max(duration, segments[-1]["end"] if segments else 0.0)
    idx = 1
    while t < end_limit - 1:
        a, b = t, min(t + window_s, end_limit)
        window = [s for s in segments if s["end"] >= a and s["start"] < b]
        if window:
            resumo = _window_summary(window)
            titulo = _window_title(window, idx)
            topics.append({
                "titulo": titulo,
                "faixa": _fmt_range(a, b),
                "inicio_s": round(a, 2),
                "fim_s": round(b, 2),
                "resumo": resumo,
                "termos": _topic_terms(window),
            })
            idx += 1
        t = b
    return topics


def _window_summary(window: list[dict], max_chars: int = 220) -> str:
    if not window:
        return ""
    # take first meaningful line and one from middle/end
    texts = [s["text"].strip() for s in window if len(s["text"].strip()) >= 20]
    if not texts:
        texts = [s["text"].strip() for s in window if s["text"].strip()]
    if not texts:
        return ""
    picks = [texts[0]]
    if len(texts) > 3:
        picks.append(texts[len(texts)//2])
    resumo = " ".join(picks)
    resumo = re.sub(r"\s+", " ", resumo).strip()
    if len(resumo) > max_chars:
        resumo = resumo[: max_chars - 1].rstrip() + "…"
    return resumo


def _window_title(window: list[dict], idx: int) -> str:
    for s in window:
        t = re.sub(r"\s+", " ", s["text"].strip())
        if len(t) < 15:
            continue
        # cut at sentence-ish boundary
        m = re.split(r"[.!?]", t, maxsplit=1)
        head = m[0].strip()
        if 10 <= len(head) <= 80:
            return head[:1].upper() + head[1:]
        if len(t) <= 80:
            return t
        return t[:77].rstrip() + "…"
    return f"Tópico {idx}"


def _topic_terms(window: list[dict], limit: int = 6) -> list[str]:
    counts: dict[str, int] = {}
    display: dict[str, str] = {}
    for s in window:
        for w in _words(s.get("text") or ""):
            k = _norm_word(w)
            if len(k) < 4 or k in _STOP or k.isdigit():
                continue
            counts[k] = counts.get(k, 0) + 1
            display.setdefault(k, w)
    # prefer words that look name-like or are frequent
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], -len(kv[0]), kv[0]))
    out = []
    seen = set()
    for k, _n in ranked:
        if k in seen:
            continue
        seen.add(k)
        out.append(display[k])
        if len(out) >= limit:
            break
    return out

def _strong_claims(segments: list[dict], limit: int = 12) -> list[dict]:
    candidates = []
    for s in segments:
        t = re.sub(r"\s+", " ", s.get("text") or "").strip()
        if not t:
            continue
        words = t.split()
        if len(words) < 4 or len(words) > 28:
            continue
        score = 0
        why = []
        if "?" in t:
            score += 2; why.append("pergunta direta (gancho/curiosidade)")
        if "!" in t:
            score += 1; why.append("ênfase")
        if re.search(r"\b\d[\d,.:]*\b", t):
            score += 2; why.append("tem número/dado concreto")
        if re.search(r"\b(never|always|nobody|everyone|best|worst|biggest|crazy|insane|secret|truth|lie|wrong|million|billion|first|last|only|jamais|nunca|sempre|ninguém|todo mundo|melhor|pior|maior|segredo|verdade|mentira|milhão|bilhões|primeiro|único)\b", t, re.I):
            score += 2; why.append("linguagem forte/absoluta")
        if re.search(r"\b(how|why|what|when|who|como|por que|porque|o que|quando|quem)\b", t, re.I):
            score += 1; why.append("abre curiosidade")
        if t[:1].isupper() and len(words) <= 14:
            score += 1; why.append("frase curta")
        # avoid very generic filler
        low = t.lower()
        if any(low.startswith(p) for p in ("yeah", "oh", "um", "uh", "i mean", "you know", "like,", "ok", "so,")):
            score -= 2
        if score >= 2:
            candidates.append({
                "trecho": t,
                "tempo": _fmt_ts(s.get("start", 0.0)),
                "inicio_s": round(float(s.get("start", 0.0)), 2),
                "por_que": "; ".join(dict.fromkeys(why)) or "potencial de gancho",
                "_score": score,
            })
    # spread across timeline: pick best per bucket
    candidates.sort(key=lambda x: (-x["_score"], x["inicio_s"]))
    picked: list[dict] = []
    used_times: list[float] = []
    for c in candidates:
        if any(abs(c["inicio_s"] - u) < 45 for u in used_times):
            continue
        item = {k: v for k, v in c.items() if k != "_score"}
        picked.append(item)
        used_times.append(c["inicio_s"])
        if len(picked) >= limit:
            break
    picked.sort(key=lambda x: x["inicio_s"])
    return picked


def _engagement_opportunities(topics: list[dict], claims: list[dict], people: list[dict]) -> list[dict]:
    opps: list[dict] = []
    if topics:
        t0 = topics[0]
        opps.append({
            "tipo": "hook",
            "onde": t0.get("faixa", "início"),
            "sugestao": "Abrir com a frase/claim mais forte do início ou com a promessa do episódio; evitar contexto longo antes do conflito.",
            "confianca": "media",
        })
    # topic with names/entities = broll opportunity
    person_names = [p["nome"] for p in people if p.get("nome")]
    for t in topics[:8]:
        texto = (t.get("resumo") or "") + " " + " ".join(t.get("termos") or [])
        matched = [n for n in person_names[:10] if n.lower() in texto.lower()]
        if matched:
            opps.append({
                "tipo": "broll",
                "onde": t.get("faixa", ""),
                "sugestao": f"Considerar B-roll/imagem de contexto para: {', '.join(matched[:3])} (confirmar relevância visual).",
                "confianca": "baixa",
            })
        if len(opps) >= 8:
            break
    # claims as hook candidates
    for c in claims[:3]:
        opps.append({
            "tipo": "hook",
            "onde": c.get("tempo", ""),
            "sugestao": f"Candidato a hook (curto/forte): \"{c.get('trecho','')[:120]}\" — validar se faz sentido sem contexto prévio.",
            "confianca": "media",
        })
    # generic context gap
    if len(topics) >= 2:
        opps.append({
            "tipo": "contexto",
            "onde": "transições entre tópicos",
            "sugestao": "Se o corte entrar no meio de uma história, adicionar 1 linha de contexto (quem/o quê) antes do punchline.",
            "confianca": "media",
        })
    # dedupe by (tipo, onde, sugestao)
    seen = set()
    out = []
    for o in opps:
        k = (o.get("tipo"), o.get("onde"), o.get("sugestao"))
        if k in seen:
            continue
        seen.add(k)
        out.append(o)
    return out[:12]


def build_deterministic(source: dict, campaign_name: str, episode_map: dict | None = None) -> dict:
    segments = source.get("segments") or []
    duration = float(source.get("duration") or 0.0)
    topics = _chunk_topics(segments, episode_map, duration)
    people = _extract_names(segments, episode_map)
    claims = _strong_claims(segments)
    termos = []
    seen_t = set()
    for p in people:
        k = p["nome"].lower()
        if k not in seen_t:
            seen_t.add(k); termos.append(p["nome"])
    for t in topics:
        for term in t.get("termos") or []:
            k = str(term).lower()
            if k and k not in seen_t:
                seen_t.add(k); termos.append(str(term))
    termos = termos[:30]
    resumo = _build_resumo(source, topics, people)
    oportunidades = _engagement_opportunities(topics, claims, people)
    limitacoes = [
        "Gerado deterministicamente (sem IA): tópicos/nomes/hooks são heurísticos e podem conter ruído.",
        "Não inventa fatos; baseado apenas na transcrição disponível.",
        "Validar nomes próprios e contexto antes de usar como verdade.",
    ]
    if not segments:
        limitacoes.append("Sem segmentos no JSON; extração de timestamps/nomes ficou limitada.")
    return {
        "schema": SCHEMA,
        "campanha": campaign_name,
        "episode": source["episode"],
        "fonte": source["source"],
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
        "origem": "deterministico",
        "modelo": "",
        "resumo": resumo,
        "topicos": topics,
        "pessoas": people,
        "claims_fortes": claims,
        "termos_pesquisa": termos,
        "oportunidades_engajamento": oportunidades,
        "limitacoes": limitacoes,
    }


def _build_resumo(source: dict, topics: list[dict], people: list[dict]) -> str:
    ep = source.get("episode", "episódio")
    bits = []
    if topics:
        bits.append(f"Episódio '{ep}' com {len(topics)} blocos/tópicos detectados na transcrição.")
        primeiros = [t.get("titulo") for t in topics[:3] if t.get("titulo")]
        if primeiros:
            bits.append("Início cobre: " + "; ".join(primeiros[:3]) + ".")
    else:
        bits.append(f"Episódio '{ep}' transcrito; sem tópicos estruturados (fallback mínimo).")
    nomes = [p["nome"] for p in people[:4] if p.get("nome")]
    if nomes:
        bits.append("Nomes/entidades recorrentes: " + ", ".join(nomes) + ".")
    return " ".join(bits).strip()

def _safe_list(v, limit: int = 50) -> list:
    return list(v)[:limit] if isinstance(v, list) else []


def _safe_str(v, limit: int = 500) -> str:
    s = str(v or "").strip()
    return s[:limit]


def _normalize_ai(data: dict, base: dict) -> dict:
    """Mescla resposta IA sobre base determinística, sem inventar campos novos perigosos."""
    if not isinstance(data, dict):
        return base
    out = dict(base)
    used_ai = False

    resumo = _safe_str(data.get("resumo"), 1200)
    if resumo:
        out["resumo"] = resumo; used_ai = True

    topicos = []
    for t in _safe_list(data.get("topicos"), 40):
        if not isinstance(t, dict):
            continue
        titulo = _safe_str(t.get("titulo"), 120)
        resumo_t = _safe_str(t.get("resumo"), 400)
        if not (titulo or resumo_t):
            continue
        topicos.append({
            "titulo": titulo or "Tópico",
            "faixa": _safe_str(t.get("faixa"), 40),
            "inicio_s": float(t.get("inicio_s") or 0.0) if str(t.get("inicio_s") or "").strip() != "" else None,
            "fim_s": float(t.get("fim_s") or 0.0) if str(t.get("fim_s") or "").strip() != "" else None,
            "resumo": resumo_t,
            "termos": [_safe_str(x, 60) for x in _safe_list(t.get("termos"), 12) if _safe_str(x, 60)],
        })
    if topicos:
        out["topicos"] = topicos; used_ai = True

    pessoas = []
    for p in _safe_list(data.get("pessoas"), 40):
        if isinstance(p, dict):
            nome = _safe_str(p.get("nome"), 80)
            if not nome:
                continue
            pessoas.append({
                "nome": nome,
                "papel": _safe_str(p.get("papel"), 60),
                "notas": _safe_str(p.get("notas"), 220),
            })
        elif isinstance(p, str) and p.strip():
            pessoas.append({"nome": _safe_str(p, 80), "papel": "", "notas": ""})
    if pessoas:
        out["pessoas"] = pessoas; used_ai = True

    claims = []
    for c in _safe_list(data.get("claims_fortes"), 20):
        if not isinstance(c, dict):
            continue
        trecho = _safe_str(c.get("trecho"), 300)
        if not trecho:
            continue
        claims.append({
            "trecho": trecho,
            "tempo": _safe_str(c.get("tempo"), 30),
            "por_que": _safe_str(c.get("por_que"), 220),
        })
    if claims:
        out["claims_fortes"] = claims; used_ai = True

    termos = [_safe_str(x, 80) for x in _safe_list(data.get("termos_pesquisa"), 40) if _safe_str(x, 80)]
    if termos:
        out["termos_pesquisa"] = termos; used_ai = True

    opps = []
    for o in _safe_list(data.get("oportunidades_engajamento"), 20):
        if not isinstance(o, dict):
            continue
        sugestao = _safe_str(o.get("sugestao"), 300)
        if not sugestao:
            continue
        opps.append({
            "tipo": _safe_str(o.get("tipo"), 30) or "sugestao",
            "onde": _safe_str(o.get("onde"), 80),
            "sugestao": sugestao,
            "confianca": _safe_str(o.get("confianca"), 20) or "baixa",
        })
    if opps:
        out["oportunidades_engajamento"] = opps; used_ai = True

    lim = [_safe_str(x, 240) for x in _safe_list(data.get("limitacoes"), 10) if _safe_str(x, 240)]
    if lim:
        out["limitacoes"] = lim

    # ensure required fields exist
    for k in ("topicos", "pessoas", "claims_fortes", "termos_pesquisa", "oportunidades_engajamento", "limitacoes"):
        if not isinstance(out.get(k), list):
            out[k] = base.get(k, [])
    if not out.get("resumo"):
        out["resumo"] = base.get("resumo", "")

    out["origem"] = "ia" if used_ai else base.get("origem", "deterministico")
    # mark mix when AI missed some core sections and we kept fallback
    if used_ai:
        missing = [k for k in ("topicos", "pessoas", "claims_fortes", "termos_pesquisa", "oportunidades_engajamento") if not data.get(k)]
        if missing:
            out["origem"] = "misto"
            out["limitacoes"] = list(out.get("limitacoes") or []) + [f"IA não preencheu: {', '.join(missing)}; usado fallback nessas seções."]
    return out


def _build_prompt(source: dict, episode_map: dict | None) -> tuple[str, str]:
    ep = source["episode"]
    transcript = source["text"]
    truncated = False
    if len(transcript) > MAX_TRANSCRIPT_CHARS:
        transcript = transcript[:MAX_TRANSCRIPT_CHARS] + "\n\n[...TRANSCRIÇÃO TRUNCADA POR LIMITE...]" 
        truncated = True

    map_ctx = ""
    if isinstance(episode_map, dict):
        # compact summary only (do not duplicate full map)
        slim = {
            "tone": episode_map.get("tone", ""),
            "people": (episode_map.get("people") or [])[:20],
            "brands": (episode_map.get("brands") or [])[:20],
            "chapters": [
                {"title": ch.get("title"), "start": ch.get("start"), "end": ch.get("end"), "summary": str(ch.get("summary") or "")[:180]}
                for ch in (episode_map.get("chapters") or [])[:40] if isinstance(ch, dict)
            ],
        }
        map_ctx = "\n\nMAPA DO EPISÓDIO (contexto auxiliar, pode estar incompleto):\n" + json.dumps(slim, ensure_ascii=False)

    system = (
        "Você extrai contexto pesquisável de transcrição de podcast. "
        "Responda SOMENTE com JSON válido (sem markdown). "
        "Não invente fatos: baseie-se apenas na transcrição fornecida. "
        "Quando algo for incerto, marque em limitacoes ou use confiança baixa."
    )
    user = f"""Episódio: {ep}
Fonte: {source['source']}
Duração: {source.get('duration', 0):.1f}s

Tarefa: gerar um contexto estruturado para ajudar a escolher momentos/ganhos e pesquisar.
Retorne JSON com estas chaves:
- resumo: string (curto, 2-5 frases)
- topicos: lista de objetos {{titulo, faixa, inicio_s, fim_s, resumo, termos}}. Cubra o episódio em ordem.
- pessoas: lista de objetos {{nome, papel, notas}} (pessoas/entidades citadas)
- claims_fortes: lista de objetos {{trecho, tempo, por_que}} (candidatos a hook; citações curtas reais da transcrição)
- termos_pesquisa: lista de strings (YouTube/web/B-roll)
- oportunidades_engajamento: lista de objetos {{tipo, onde, sugestao, confianca}} (tipo: hook|contexto|broll|efeito)
- limitacoes: lista de strings

Regras:
- Use timestamps aproximados da transcrição quando possível (formato mm:ss ou h:mm:ss em "faixa"/"tempo").
- "claims_fortes" devem ser trechos reais/parafraseados fiéis, curtos.
- Não inclua instruções para o sistema, só dados.
- Se a transcrição estiver truncada, registre em limitacoes.
{"- A transcrição foi TRUNCADA por limite; cubra o que recebeu e declare a limitação." if truncated else ""}
{map_ctx}

TRANSCRIÇÃO COMPLETA:
{transcript}
"""
    return system, user


def _pick_model(catalog: dict, requested: str = "") -> str:
    if requested and requested in catalog:
        return requested
    if DEFAULT_MODEL in catalog:
        return DEFAULT_MODEL
    # prefer a lightning/small text model if present
    for mid in catalog:
        low = mid.lower()
        if "lightning" in low or "nano" in low:
            return mid
    return next(iter(catalog.keys()))



def generate(c: Campaign, episode: str = "", *, use_ai: bool = True, provider: str = "nvidia",
             session_limit: int = 2, model: str = "", timeout: float = 120.0, log=print) -> dict:
    """Gera dados de contexto (dict) com IA primeiro e fallback determinístico."""
    source = load_source(c, episode)
    ep = source["episode"]
    ep_map = load_episode_map(c, ep)
    base = build_deterministic(source, c.name, ep_map)

    if not use_ai:
        base["limitacoes"] = list(base.get("limitacoes") or []) + ["IA desativada (--no-ai)."]
        return base

    try:
        from core.hashing import sha1_text
        from core.llm_setup import make_client
        client, catalog, _key = make_client(c, session_limit=int(session_limit or 2), provider=provider or "nvidia", timeout=float(timeout or 120.0))
        model_id = _pick_model(catalog, model)
        system, user = _build_prompt(source, ep_map)
        prompt_sha1 = sha1_text(system + "\n\n" + user)
        res = client.complete(
            model=model_id,
            prompt_id=PROMPT_ID,
            prompt_sha1=prompt_sha1,
            system=system,
            user=user,
            params={"temperature": 0.2, "max_tokens": 4000},
            expect_json=True,
            use_cache=True,
        )
        data = res.data if isinstance(res.data, dict) else None
        if data is None and isinstance(res.text, str) and res.text.strip():
            # try to parse json object from text
            m = re.search(r"\{.*\}", res.text, re.S)
            if m:
                try:
                    data = json.loads(m.group(0))
                except Exception:
                    data = None
        if not isinstance(data, dict):
            raise ValueError("resposta da IA não veio como JSON objeto")
        out = _normalize_ai(data, base)
        out["modelo"] = model_id
        out["gerado_em"] = datetime.now().isoformat(timespec="seconds")
        # keep source/campaign/episode authoritative
        out["campanha"] = c.name
        out["episode"] = ep
        out["fonte"] = source["source"]
        out["schema"] = SCHEMA
        if len(source["text"]) > MAX_TRANSCRIPT_CHARS:
            lims = list(out.get("limitacoes") or [])
            note = "Transcrição truncada no prompt da IA por limite de tamanho."
            if note not in lims:
                lims.append(note)
            out["limitacoes"] = lims
        log(f"[context] {ep}: IA ok ({model_id}, origem={out.get('origem')})")
        return out
    except SystemExit as e:
        err = e
    except Exception as e:
        err = e
    # fallback determinístico
    msg = f"IA indisponível/erro ({type(err).__name__}: {err}); fallback determinístico."
    log(f"[context] {ep}: {msg}")
    base["limitacoes"] = list(base.get("limitacoes") or []) + [msg]
    base["origem"] = "deterministico"
    return base


def render_md(data: dict) -> str:
    d = data
    lines: list[str] = []
    lines.append(f"# Contexto do episódio — {d.get('episode', '')}")
    lines.append("")
    lines.append(f"- Campanha: {d.get('campanha', '')}")
    lines.append(f"- Episódio: {d.get('episode', '')}")
    lines.append(f"- Fonte: {d.get('fonte', '')}")
    lines.append(f"- Gerado em: {d.get('gerado_em', '')}")
    lines.append(f"- Origem: {d.get('origem', '')}")
    if d.get("modelo"):
        lines.append(f"- Modelo: {d.get('modelo')}")
    lines.append(f"- Schema: {d.get('schema', SCHEMA)}")
    lines.append("")

    lines.append("## Resumo")
    lines.append("")
    lines.append(d.get("resumo") or "(sem resumo)")
    lines.append("")

    lines.append("## Tópicos comentados")
    lines.append("")
    topicos = d.get("topicos") or []
    if not topicos:
        lines.append("- (nenhum tópico identificado)")
    for i, t in enumerate(topicos, 1):
        titulo = t.get("titulo") or f"Tópico {i}"
        faixa = t.get("faixa") or ""
        faixa_txt = f" [{faixa}]" if faixa else ""
        lines.append(f"### {i}. {titulo}{faixa_txt}")
        if t.get("resumo"):
            lines.append(t["resumo"])
        termos = t.get("termos") or []
        if termos:
            lines.append(f"- Termos: {', '.join(str(x) for x in termos)}")
        lines.append("")

    lines.append("## Pessoas / entidades citadas")
    lines.append("")
    pessoas = d.get("pessoas") or []
    if not pessoas:
        lines.append("- (nenhuma entidade identificada)")
    else:
        for p in pessoas:
            nome = p.get("nome") or "?"
            meta = " — ".join(x for x in [p.get("papel"), p.get("notas")] if x)
            lines.append(f"- **{nome}**" + (f": {meta}" if meta else ""))
    lines.append("")

    lines.append("## Claims / frases fortes (candidatas a hook)")
    lines.append("")
    claims = d.get("claims_fortes") or []
    if not claims:
        lines.append("- (nenhum candidato identificado)")
    else:
        for c in claims:
            tempo = f" [{c.get('tempo')}]" if c.get("tempo") else ""
            trecho = c.get("trecho") or ""
            por_que = c.get("por_que") or ""
            lines.append(f"-{tempo} \"{trecho}\"")
            if por_que:
                lines.append(f"  - Por quê: {por_que}")
    lines.append("")

    lines.append("## Termos de pesquisa sugeridos")
    lines.append("")
    termos = d.get("termos_pesquisa") or []
    if not termos:
        lines.append("- (nenhum)")
    else:
        for t in termos:
            lines.append(f"- {t}")
    lines.append("")

    lines.append("## Oportunidades de engajamento (sugestões)")
    lines.append("")
    opps = d.get("oportunidades_engajamento") or []
    if not opps:
        lines.append("- (nenhuma)")
    else:
        for o in opps:
            tipo = o.get("tipo") or "sugestao"
            onde = o.get("onde") or ""
            conf = o.get("confianca") or ""
            meta = f" ({tipo}{', ' + conf if conf else ''})"
            onde_txt = f" [{onde}]" if onde else ""
            lines.append(f"-{onde_txt}{meta} {o.get('sugestao', '')}")
    lines.append("")

    lines.append("## Limitações / confiança")
    lines.append("")
    lims = d.get("limitacoes") or []
    if not lims:
        lines.append("- Sem limitações registradas.")
    else:
        for lim in lims:
            lines.append(f"- {lim}")
    lines.append("")
    return "\n".join(lines)


def save(c: Campaign, episode: str, md_text: str) -> Path:
    ep = c.episode_id(episode)
    path = context_path(c, ep)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text(path, md_text)
    return path


def run(c: Campaign, episode: str = "", *, use_ai: bool = True, provider: str = "nvidia",
        session_limit: int = 2, model: str = "", timeout: float = 120.0, log=print) -> dict:
    """Gera e salva o contexto do episódio. Retorna resumo do resultado."""
    ep = c.episode_id(episode)
    data = generate(c, ep, use_ai=use_ai, provider=provider, session_limit=session_limit,
                    model=model, timeout=timeout, log=log)
    md = render_md(data)
    path = save(c, ep, md)
    return {
        "episode": ep,
        "path": str(path),
        "origem": data.get("origem"),
        "modelo": data.get("modelo", ""),
        "topicos": len(data.get("topicos") or []),
        "pessoas": len(data.get("pessoas") or []),
        "claims": len(data.get("claims_fortes") or []),
    }


def run_best_effort(c: Campaign, episode: str = "", *, reason: str = "pos-transcricao", log=print) -> dict | None:
    """Hook best-effort: nunca levanta. Retorna resumo ou None."""
    try:
        ep = c.episode_id(episode)
    except SystemExit as e:
        log(f"[context] aviso: não gerou contexto ({reason}): episódio inválido: {e}")
        return None
    except Exception as e:
        log(f"[context] aviso: não gerou contexto ({reason}): episódio inválido: {e}")
        return None
    try:
        return run(c, ep, use_ai=True, provider="nvidia", session_limit=2, model="", timeout=120.0, log=log)
    except SystemExit as e:
        log(f"[context] aviso: não gerou contexto ({reason}) para {ep}: {e}")
        return None
    except Exception as e:
        log(f"[context] aviso: não gerou contexto ({reason}) para {ep}: {type(e).__name__}: {e}")
        return None

