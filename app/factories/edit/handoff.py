"""Handoff semi-pronto: traduz spec+palavras+receita num pacote normalizado
para editores (cortes na ordem final, legenda SRT, b-roll em tempos finais).
Núcleo puro, sem I/O — writers ficam em handoff_formats.py; probes/validação
contra a mídia real ficam em handoff_gate.py; decisão de receita em handoff_recipe.py."""
from __future__ import annotations

from pathlib import Path

from factories.edit.timeline import Timeline, word_in_segment
from factories.transcribe.transcribe import srt_ts

MAX_WORDS = 7
MAX_CHARS = 42


def _mmss(s: float) -> str:
    s = max(0.0, float(s))
    return f"{int(s) // 60:02d}:{int(s) % 60:02d}"


def validar_v1(spec: dict, recipe: dict) -> None:
    """Guardas da v1 do handoff: fora do coberto, recusa nomeando o campo (nunca gerar torto em silêncio)."""
    speed = float(recipe.get("speed", 1.0) or 1.0)
    if speed != 1.0:
        raise SystemExit(f"handoff v1 não cobre velocidade != 1.0 (receita: {speed}); "
                         "renderize pela receita ou gere o handoff de uma receita em velocidade 1.0")
    if spec.get("preroll"):
        raise SystemExit("handoff v1 não cobre preroll declarado no spec; remova o preroll ou renderize pela receita")
    if spec.get("interludes"):
        raise SystemExit("handoff v1 não cobre interlúdios declarados no spec; renderize pela receita")


def _hooks(spec: dict) -> list[str]:
    """hook legado pode ser string "a|b" (variantes) ou lista — nunca explodir string em caracteres."""
    hook = spec.get("hook") or []
    if isinstance(hook, str):
        return [h.strip() for h in hook.split("|") if h.strip()]
    return [str(h).strip() for h in hook if str(h).strip()]


def _validar_segmentos(spec: dict) -> list[tuple[float, float]]:
    segs = [(float(a), float(b)) for a, b in (spec.get("segments") or [])]
    if not segs:
        raise SystemExit("handoff: spec sem segmentos — nada para montar")
    for i, (a, b) in enumerate(segs, 1):
        if not b > a:
            raise SystemExit(f"handoff: trecho {i} inválido (origem {a}-{b}s): fim precisa ser maior que o início")
    return segs


def _validar_broll(spec: dict, final_dur: float) -> list[dict]:
    itens = list(spec.get("broll") or [])
    prev_end = 0.0
    for i, b in enumerate(itens, 1):
        start, end = float(b.get("start", 0.0)), float(b.get("end", 0.0))
        src_start = float(b.get("src_start", 0) or 0)
        if not (0.0 <= start < end <= final_dur):
            raise SystemExit(f"handoff: B-roll {i} fora da faixa ({start}-{end}s; timeline 0-{final_dur:.3f}s)")
        if src_start < 0:
            raise SystemExit(f"handoff: B-roll {i} com src_start negativo ({src_start}s)")
        if start < prev_end:
            raise SystemExit(f"handoff: B-roll {i} sobreposto ao anterior (começa em {start}s, anterior termina em {prev_end:.3f}s)")
        prev_end = end
    return itens


def _limites_legenda(recipe: dict) -> tuple[int, int]:
    cap = recipe.get("captions") or {}
    try:
        max_words = int(cap.get("words_per_group") or MAX_WORDS)
    except (TypeError, ValueError):
        max_words = MAX_WORDS
    try:
        max_chars = int(cap.get("max_chars") or MAX_CHARS)
    except (TypeError, ValueError):
        max_chars = MAX_CHARS
    return (max_words if max_words > 0 else MAX_WORDS,
            max_chars if max_chars > 0 else MAX_CHARS)


_NAO_TRANSFERIDOS = ("framing", "layout", "audio", "music", "overlay", "interludes", "tracking")


def _captions(words: list[dict], segs: list[tuple[float, float]], tl: Timeline,
              limites: tuple[int, int] = (MAX_WORDS, MAX_CHARS)) -> list[dict]:
    max_words, max_chars = limites
    """Palavras dos trechos -> legendas simples nos tempos finais (sem tags ASS do captions.events)."""
    out = []
    for (a, b), off in zip(tl.segments, tl.offsets):
        f_start, f_end = off, off + (b - a)
        cur: list[tuple[float, float, str]] = []

        def flush():
            if not cur:
                return
            t0 = max(cur[0][0], f_start)
            t1 = min(max(cur[-1][1], t0 + 0.1), f_end)
            out.append({"t0": round(t0, 3), "t1": round(t1, 3),
                        "texto": " ".join(t for _, _, t in cur)})
            cur.clear()

        for w in words:
            if not word_in_segment(w, a, b):
                continue
            txt = str(w.get("w", "")).strip()
            if not txt:
                continue
            if cur and (len(cur) >= max_words
                        or sum(len(t) for _, _, t in cur) + len(cur) + len(txt) > max_chars):
                flush()
            # Conversão POR TRECHO (nunca a busca global do Timeline): trecho repetido
            # na origem precisa mapear para a SUA faixa final, não para a primeira.
            tf0 = off + (float(w["s"]) - a)
            tf1 = off + (min(float(w["e"]), b) - a)
            cur.append((tf0, tf1, txt))
            if txt[-1:] in ".?!":
                flush()
        flush()
    return out


def montar_pacote(spec: dict, words: list[dict], recipe: dict,
                  music_file: str | None = None, avisos: tuple[str, ...] = ()) -> dict:
    """Spec montado + palavras + receita resolvida -> pacote do handoff (ver plano, Task 1)."""
    validar_v1(spec, recipe)
    segs = _validar_segmentos(spec)
    tl = Timeline(segs, 1.0)
    broll_itens = _validar_broll(spec, tl.final_dur)
    pm_segs = ((spec.get("parts_map") or {}).get("segments") or [])
    segments = []
    for i, ((a, b), off) in enumerate(zip(tl.segments, tl.offsets)):
        unidades = []
        if i < len(pm_segs) and isinstance(pm_segs[i], dict):
            unidades = pm_segs[i].get("unidades") or []
        nome = f"{_mmss(a)}-{_mmss(b)}"
        if unidades:
            nome += f" · {unidades[0]}-{unidades[-1]}"
        segments.append({"ordem": i, "origem_s": [a, b],
                         "final_s": [off, off + (b - a)], "nome": nome})
    return {
        "clip_id": str(spec.get("id") or ""),
        "title": str(spec.get("title") or ""),
        "hook": _hooks(spec),
        "source": str(spec.get("source") or ""),
        "segments": segments,
        "captions": _captions(words or [], segs, tl, _limites_legenda(recipe)),
        "broll": [{"file": str(b.get("file", "")), "start": float(b.get("start", 0.0)),
                   "end": float(b.get("end", 0.0)), "src_start": float(b.get("src_start", 0) or 0)}
                  for b in broll_itens],
        "music_file": music_file,
        "avisos": list(avisos),
        "fps": float((recipe.get("canvas") or {}).get("fps", 30)),
        "canvas_w": int((recipe.get("canvas") or {}).get("w", 0) or 0),
        "canvas_h": int((recipe.get("canvas") or {}).get("h", 0) or 0),
        "nao_transferidos": [k for k in _NAO_TRANSFERIDOS if recipe.get(k)],
    }


def render_srt(captions: list[dict]) -> str:
    return "".join(f"{i + 1}\n{srt_ts(c['t0'])} --> {srt_ts(c['t1'])}\n{c['texto']}\n\n"
                   for i, c in enumerate(captions))


def roteiro_md(pacote: dict, arquivos: list[str]) -> str:
    """Roteiro-procedimento do pacote: o que abrir, em que ordem, e o que conferir."""
    linhas = [f"# Handoff {pacote['clip_id']} — roteiro", "",
              f"Título: {pacote['title'] or '(sem título no spec)'}", ""]
    w, h = int(pacote.get("canvas_w") or 0), int(pacote.get("canvas_h") or 0)
    fps = float(pacote.get("fps") or 30)
    linhas += ["## Perfil do projeto", ""]
    if w and h:
        linhas.append(f"- Projeto alvo: {w}x{h} @ {fps:g} fps — crie/configure o projeto "
                      "com esse perfil ANTES de importar (o .fcpxml nasce landscape por padrão do adapter; "
                      "não confie no perfil sugerido pelo arquivo)")
    else:
        linhas.append(f"- Projeto alvo: (canvas não declarado na receita) @ {fps:g} fps")
    linhas += ["", "## Procedimento no editor", "",
               "1. Abra o `.otio` (Kdenlive >= 25.04 importa nativo; caminhos são absolutos — "
               "se mover a campanha de pasta/drive, regenere o handoff ou religue a mídia)",
               "2. Confira cortes/ordem contra a tabela abaixo; agrupe V1+A1 de cada trecho antes de trimar",
               "3. Importe `legendas.srt` na trilha de legenda (tempos já finais)",
               "4. Layout/split, título, mix e export — acabamento manual",
               "5. Preencha `## Resultado` (um re-run do handoff preserva esta seção)"]
    if pacote.get("nao_transferidos"):
        linhas += ["", "## Não transferido (faça na mão)", "",
                   "- " + ", ".join(pacote["nao_transferidos"]) +
                   " da receita não entram no pacote"]
    if pacote.get("hook"):
        linhas += ["", "Hook (texto de tela sugerido no spec):", ""]
        linhas += [f"- {h}" for h in pacote["hook"]]
    linhas += ["## Trechos (ordem final)", "",
               "| # | Origem | Final | Nome |", "|---|---|---|---|"]
    for s in pacote["segments"]:
        linhas.append(f"| {s['ordem'] + 1} | {_mmss(s['origem_s'][0])}-{_mmss(s['origem_s'][1])} "
                      f"| {s['final_s'][0]:.1f}-{s['final_s'][1]:.1f}s | {s['nome']} |")
    linhas += ["", "## B-roll", ""]
    if pacote["broll"]:
        linhas += [f"- `{b['file']}` em {b['start']:.1f}-{b['end']:.1f}s "
                   f"(começa em {b['src_start']:.1f}s do arquivo)" for b in pacote["broll"]]
    else:
        linhas.append("- (nenhum)")
    if pacote.get("source"):
        linhas += ["", "## Mídia", "", f"- fonte: `{pacote['source']}`"]
    linhas += ["", "## Música", ""]
    if pacote.get("music_file"):
        linhas += [f"- `{pacote['music_file']}` — resolvida, mas fora dos projetos "
                   "(só referência; coloque a trilha na mão no editor)"]
    else:
        linhas.append("- (nenhuma)")
    avisos = list(pacote.get("avisos") or [])
    avisos.append("o .fcpxml não é gateado em nenhum editor ainda — trate-o como cópia de "
                  "compatibilidade; o caminho provado é o .otio")
    linhas += ["", "## Avisos", ""] + [f"- {a}" for a in avisos]
    linhas += ["", "## Arquivos gerados", ""] + [f"- `{a}`" for a in arquivos]
    linhas += ["", "## Checklist por formato", "",
               "Para cada arquivo abaixo: abriu sem erro? tempos batem com o áudio? "
               "legenda/b-roll posicionados? algum caminho quebrado?", ""]
    linhas += [f"- [ ] {a} — abriu / tempos / trilhas / caminhos" for a in arquivos]
    linhas += ["", "## Resultado", "",
               "(preencher após abrir os formatos: qual manteve cortes, legenda, b-roll e tempos?)", ""]
    return "\n".join(linhas)
