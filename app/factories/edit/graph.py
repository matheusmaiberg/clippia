"""Monta o filter_complex do ffmpeg e a lista de entradas a partir de (receita, clip). Sem I/O: só texto, fácil de testar.

Ordem fixa do grafo (não é plugin livre): concat -> layout (standard: zoom+crop 9:16 | split: vídeo em cima + fotos embaixo | split-video: vídeo em cima + trechos de vídeo embaixo | split-cards: vídeo em cima + cartões ASS embaixo)
-> B-roll (cortes de vídeo externo, opcional) -> marca d'água -> pops -> barra -> legenda/hook/cartões -> velocidade -> sfx -> música com ducking (opcional) -> loudnorm (entrega). Velocidade vem no fim para legenda, zoom, hook e barra acelerarem juntos sem dessincronizar.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from factories.effects.core.registry import Registry, get_registry, reset_registry  # noqa: F401  (reset_registry: para testes)
from factories.effects.core.contract import EffectContext, Fmt, AssetView, FxOut
from factories.effects.core.conflicts import mesclar_achados
from .timeline import Timeline
from .broll_resolve import erro_contrato_graph

FPS_OUT = 30


def _assunto_som(sound: str) -> str:
    """Id canônico de um som (`synth:x`/`asset:y` ficam inteiros): `synth:zz` e `asset:zz` são sons distintos."""
    return sound


def _merge_findings(target: list[dict] | None, novos: list[dict] | None, *, assunto: str | None = None) -> None:
    """Anexa achados com a MESMA identidade usada em `mesclar_achados`: som repetido vira um, sons distintos coexistem.
    `assunto` marca o som (id completo: `synth:x`/`asset:y`), para que a identidade não dependa do texto da mensagem."""
    if target is None or not novos:
        return
    norm: list[dict] = []
    for f in novos:
        f = dict(f)
        if f.get("codigo") == "fx_som_desconhecido":
            f.setdefault("campo", "sound")
            if assunto is not None:
                f["valor"] = assunto
        norm.append(f)
    target[:] = mesclar_achados(target, norm)


def _get_zoom_factor_expr(recipe: dict, tl: Timeline) -> str:
    """Obtém a expressão do fator de zoom do modifier video.zoom.intro-settle.
    
    Para compatibilidade com golden tests (GG2), replica o comportamento legado:
    - O recipe.zoom.duration está em domínio FINAL, mas o código antigo usava
      duration * speed na expressão PRE. Replicamos isso passando duration_s
      já multiplicado por speed para o modifier.
    - Usa host_expr = "1" para obter apenas o fator de zoom (sem base_scale).
    """
    reg = get_registry()
    
    cv = recipe["canvas"]
    zm = recipe.get("zoom", {"amount": 0, "duration": 1.5})
    amount = zm.get("amount", 0)
    duration = zm.get("duration", 1.5)
    
    # Se amount == 0, não há zoom
    if amount == 0:
        return "1"
    
    # Build video.zoom.intro-settle modifier com host_expr = "1"
    modifier_effect = reg.get("video.zoom.intro-settle@1")
    if not modifier_effect:
        # Fallback: aplica zoom inline (comportamento legado)
        dur_with_speed = duration * tl.speed
        return f"(1+{amount}*pow(1-min(t/{dur_with_speed:.3f},1),2))"
    
    # Formatter para modifier (x-fmt do effect.json)
    mod_fmt_map = {
        "amount": "g",
        "duration_s": ".3f",
    }
    mod_ctx = EffectContext(
        canvas=cv,
        tl=tl,
        domain="pre",
        label="V10",
        inputs={},
        upstream={},
        host_exprs={"scale_factor": "1"},  # host_expr = 1 para obter só o zoom factor
        fmt=Fmt(fmt_map=mod_fmt_map),
        assets=AssetView(),
    )
    
    # IMPORTANTE: Para compatibilidade golden (GG2), passamos duration_s = duration * speed
    mod_params = {
        "amount": amount,
        "duration_s": duration * tl.speed,  # Replica bug legado para GG2
        "curve": 2,
    }
    mod_out = modifier_effect.build(mod_params, mod_ctx)
    
    return mod_out.exprs.get("scale_factor", "1")


def _get_scale_factor_expr(recipe: dict, tl: Timeline, layout_type: str) -> str:
    """Obtém a expressão scale_factor completa (base_scale * zoom_factor).
    
    Para GG2 (golden byte-idêntico), replica a estrutura exata do código antigo:
    - Standard: scale_factor = (H*sw/sh) * zoom_factor  -> usado como iw * scale_factor
    - Split: scale_factor = (sw*scale) * zoom_factor  -> usado como iw * scale_factor
    Mas para o golden, o scale filter deve ter a expressão inline exata.
    """
    cv = recipe["canvas"]
    ly = recipe.get("layout", {})
    zm = recipe.get("zoom", {"amount": 0, "duration": 1.5})
    amount = zm.get("amount", 0)
    
    # Obter zoom factor do modifier
    zoom_factor_expr = _get_zoom_factor_expr(recipe, tl)
    
    # Se amount == 0, zoom_factor = "1"
    if amount == 0:
        zoom_factor_expr = "1"
    
    # Só o split usa esta expressão (o standard monta o scale inline em _pipe_layout para o golden GG2):
    # scale_factor = ly["scale"] * zoom_factor
    scale = ly.get("scale", 1.0)
    return f"{scale}*{zoom_factor_expr}"


@dataclass
class Plan:
    filter: str
    inputs: list[list[str]] = field(default_factory=list)   # argumentos de -i na ordem dos índices
    audio_label: str = "[ca]"
    findings: list[dict] = field(default_factory=list)      # achados (AVISO/ERRO) surgidos ao montar o plano


def track_expr(keys: list[list[float]]) -> str:
    """Chaves `[t, cx]` (t na linha concatenada pré-speed, cx em px da fonte) -> expressão linear por trechos em `t`.
    Árvore BINÁRIA de `if(lt(t,..))`: profundidade log2(n) (o ffmpeg quebra com ~98 `if` encadeados) e avaliação O(log n) por frame.
    Dois pontos no mesmo `t` = degrau seco (corte de plano). Fora do intervalo das chaves, segura o valor da ponta."""
    segs = [(a[0], b[0], a[1], b[1]) for a, b in zip(keys, keys[1:]) if b[0] > a[0]]
    if not segs:
        return f"{keys[0][1]:g}" if keys else "0"

    def leaf(sg) -> str:
        t0, t1, x0, x1 = sg
        return f"{x0:g}+({x1 - x0:g})*clip((t-{t0:g})/{t1 - t0:g},0,1)" if x1 != x0 else f"{x0:g}"

    def node(lo: int, hi: int) -> str:
        if hi - lo == 1:
            return leaf(segs[lo])
        m = (lo + hi) // 2
        return f"if(lt(t,{segs[m][0]:g}),{node(lo, m)},{node(m, hi)})"

    return node(0, len(segs))


def _step_tree(default: float, wins: list[tuple[float, float, float]]) -> str:
    """Valor constante por janela `(t0, t1, v)` (disjuntas, ordenadas) em árvore balanceada; fora das janelas = `default`."""
    pts: list[tuple[float, float, float]] = []
    prev = None
    for t0, t1, v in wins:
        if prev is not None and t0 > prev:
            pts.append((prev, t0, default))
        pts.append((t0, t1, v))
        prev = t1

    def node(lo: int, hi: int) -> str:
        if hi - lo == 1:
            return f"{pts[lo][2]:g}"
        m = (lo + hi) // 2
        return f"if(lt(t,{pts[m][0]:.3f}),{node(lo, m)},{node(m, hi)})"

    if not pts:
        return f"{default:g}"
    return f"if(lt(t,{pts[0][0]:.3f}),{default:g},if(lt(t,{pts[-1][1]:.3f}),{node(0, len(pts))},{default:g}))"


BIG_CAMERAS = 40    # acima disso o `if` encadeado de `camera_exprs` chega perto do limite de ~97 níveis do ffmpeg: usa a árvore balanceada


def camera_exprs(default_cx: float, default_cy: float, cameras: list[list[float]], tl: Timeline) -> tuple[str, str]:
    """Centro x/y por plano: if() aninhado, tempos convertidos de origem para a linha concatenada.
    Aceita janelas `[de, ate, cx]` (y fica no padrão) e `[de, ate, cx, cy]` (y segue o rosto, motor de áudio/câmera)."""
    cx = f"{default_cx}"
    cy = f"{default_cy}"
    if len(cameras) * len(tl.segments) > BIG_CAMERAS:
        wx: list[tuple[float, float, float]] = []
        wy: list[tuple[float, float, float]] = []
        for row in cameras:
            for (s0, s1), off in zip(tl.segments, tl.offsets):
                lo, hi = max(row[0], s0), min(row[1], s1)
                if lo < hi:
                    wx.append((lo - s0 + off, hi - s0 + off, float(row[2])))
                    if len(row) > 3:
                        wy.append((lo - s0 + off, hi - s0 + off, float(row[3])))
        wx.sort()
        wy.sort()
        return _step_tree(float(default_cx), wx), _step_tree(float(default_cy), wy)
    for row in cameras:
        i0, i1, c = row[0], row[1], row[2]
        y = row[3] if len(row) > 3 else None
        for (s0, s1), off in zip(tl.segments, tl.offsets):
            lo, hi = max(i0, s0), min(i1, s1)
            if lo < hi:
                cx = f"if(between(t,{lo - s0 + off:.3f},{hi - s0 + off:.3f}),{c:g},{cx})"
                if y is not None:
                    cy = f"if(between(t,{lo - s0 + off:.3f},{hi - s0 + off:.3f}),{y:g},{cy})"
    return cx, cy


def cx_expr(default_cx: float, cameras: list[list[float]], tl: Timeline) -> str:
    """Só o x (compat). Ver `camera_exprs`."""
    return camera_exprs(default_cx, 0.0, cameras, tl)[0]


def _split_top(recipe: dict, tl: Timeline, cx: str, cy: str) -> list[str]:
    """Metade de CIMA dos layouts split e split-video: o podcast (1080 x video_h) com zoom-out inicial; sai em [vtop].

    Sem zoom, o caminho antigo escalava o frame INTEIRO por `layout.scale` (4x -> 7680x4320, ~33 MP/frame)
    e só depois recortava 1080x858: ~97% do trabalho era descartado. Aqui o recorte acontece na fonte
    (W/scale x video_h/scale) e só a janela é escalada. As expressões cx/cy continuam em pixels da origem,
    avaliadas por frame, então o seguimento de câmera por janela segue idêntico."""
    cv, ly = recipe["canvas"], recipe["layout"]
    W, vh = cv["w"], ly["video_h"]
    zm = recipe["zoom"]
    sc, sh, sw = ly["scale"], ly["src_h"], cv["source_w"]
    
    # Obter scale_factor do sistema de efeitos (V10 + modifier)
    # Para split, o layout_type é "split"
    scale_factor_expr = _get_scale_factor_expr(recipe, tl, "split")
    
    # Otimização: se amount == 0, usa crop na fonte antes de scale (G3.2)
    amount = zm.get("amount", 0)
    if amount == 0:
        cw = max(2, min(int(sw), int(W / sc / 2) * 2))
        ch = max(2, min(int(sh), int(vh / sc / 2) * 2))
        return [f"[cv]crop={cw}:{ch}:x='clip(({cx})-{cw // 2},0,{sw - cw})':"
                f"y='clip(({cy})-{ch // 2},0,{sh - ch})',scale={W}:{vh},setsar=1[vtop]"]
    
    # Com zoom: usa scale_factor_expr na escala
    # scale_factor_expr já inclui o base_scale (ly["scale"]) e o zoom
    return [f"[cv]scale=w='trunc({sw}*{scale_factor_expr}/2)*2':h='trunc({sh}*{scale_factor_expr}/2)*2':eval=frame,"
            f"crop={W}:{vh}:x='clip(({cx})*iw/{sw}-{W // 2},0,iw-{W})':y='clip(({cy})*ih/{sh}-{vh // 2},0,ih-{vh})',setsar=1[vtop]"]


def _split_video_layout(recipe: dict, tl: Timeline, cx: str, cy: str, vclips: list[dict], pidx0: int) -> tuple[list[str], list[list[str]]]:
    """Layout split-video: podcast em cima, TRECHOS DE VÍDEO externo embaixo (corte seco entre eles, sem áudio da fonte).
    Cada trecho: `-ss src_start` (corte exato, recodifica) -> crop (w,h,x,y da FONTE) -> 1080 x (1920-video_h). Roda em `work_fps` (a luta a 60 fps não picota)
    e o setpts=PTS/speed do fim do grafo acelera tudo junto com o podcast: a duração na fonte é a da vaga na linha concatenada (pre_dur)."""
    cv, ly, speed = recipe["canvas"], recipe["layout"], tl.speed
    W, H, vh = cv["w"], cv["h"], ly["video_h"]
    ph_h, wf = H - vh, ly["work_fps"]
    fg = _split_top(recipe, tl, cx, cy) + [f"color=c={ly.get('bg') or 'black'}:s={W}x{ph_h}:d={tl.pre_dur:.3f}:r={wf}[pb0]"]
    inputs: list[list[str]] = []
    for k, v in enumerate(vclips):
        s, e = v["start"] * speed, v["end"] * speed
        cw, ch, x0, y0 = v["crop"]
        inputs.append(["-ss", f"{v['src_start']:.3f}", "-t", f"{e - s + 0.3:.3f}", "-i", v["file"]])
        pi = pidx0 + k
        fg.append(f"[{pi}:v]trim=duration={e - s:.4f},crop={cw}:{ch}:{x0}:{y0},scale={W}:{ph_h}:flags=lanczos,setsar=1,"
                  f"fps={wf},setpts=PTS-STARTPTS+{s:.4f}/TB[ph{k}]")
        fg.append(f"[pb{k}][ph{k}]overlay=x=0:y=0:enable='between(t,{s:.4f},{e:.4f})':eof_action=pass:format=auto[pb{k + 1}]")
    fg.append(f"[vtop][pb{len(vclips)}]vstack=inputs=2[bg]")
    return fg, inputs


def _split_cards_layout(recipe: dict, tl: Timeline, cx: str, cy: str) -> list[str]:
    """Layout split-cards: podcast em cima; embaixo só o fundo liso (os cartões são eventos do ASS, desenhados por cima)."""
    cv, ly = recipe["canvas"], recipe["layout"]
    return _split_top(recipe, tl, cx, cy) + [f"color=c={ly.get('bg') or 'black'}:s={cv['w']}x{cv['h'] - ly['video_h']}:d={tl.pre_dur:.3f}[pb0]", "[vtop][pb0]vstack=inputs=2[bg]"]


def _split_layout(recipe: dict, tl: Timeline, cx: str, cy: str, photos: list[dict], pidx0: int) -> tuple[list[str], list[list[str]]]:
    """Layout split: vídeo (1080 x video_h) em cima, fotos (1080 x 1920-video_h) embaixo; fotos trocam por corte seco."""
    cv, ly, speed = recipe["canvas"], recipe["layout"], tl.speed
    W, H, vh = cv["w"], cv["h"], ly["video_h"]
    ph_h, zoom = H - vh, ly["photo_zoom"]
    fg = _split_top(recipe, tl, cx, cy) + [f"color=c={ly['photo_bg']}:s={W}x{ph_h}:d={tl.pre_dur:.3f}[pb0]"]
    inputs: list[list[str]] = []
    for k, p in enumerate(photos):
        s, e = p["start"] * speed, p["end"] * speed
        f = f"((1+{zoom}*clip((t-{s:.3f})/{max(e - s, 0.001):.3f},0,1))/(1+{zoom}))"
        zoomed = f"scale=w='trunc(iw*{f}/2)*2':h='trunc(ih*{f}/2)*2':eval=frame"
        inputs.append(["-loop", "1", "-framerate", str(cv["fps"]), "-t", f"{tl.pre_dur + 1:.3f}", "-i", p["file"]])
        pi = pidx0 + k
        if p["fit"] == "cutout":
            fg.append(f"[{pi}:v]scale=-2:{int(ly['cutout_h'] * (1 + zoom))},format=rgba,{zoomed}[ph{k}]")
            pos = f"x='(W-w)/2':y='H-{ly['cutout_bottom']}-h'"
        else:
            fg.append(f"[{pi}:v]scale={int(W * (1 + zoom)) + 2}:{int(ph_h * (1 + zoom)) + 2}:force_original_aspect_ratio=increase,{zoomed},"
                      f"crop={W}:{ph_h}:x='clip({p.get('focus_x', 0.5)}*iw-{W // 2},0,iw-{W})':y='clip({p.get('focus_y', 0.5)}*ih-{ph_h // 2},0,ih-{ph_h})'[ph{k}]")
            pos = "x=0:y=0"
        fg.append(f"[pb{k}][ph{k}]overlay={pos}:enable='between(t,{s:.3f},{e:.3f})':shortest=1:format=auto[pb{k + 1}]")
    fg.append(f"[vtop][pb{len(photos)}]vstack=inputs=2[bg]")
    return fg, inputs


def _broll_effect_from_effects(reg: Registry, efeitos: list | None) -> "object | None":
    """Efeito de B-roll declarado em `recipe["effects"]` (`use == video.broll.fullscreen@N` ou macro que o contém).

    Devolve o `Effect` atômico a usar; `None` quando não há entrada (o chamador cai no caminho atual).
    Só a IDENTIDADE do efeito vem daqui: params/formatos continuam derivados de `recipe["broll"]` e do item `b`.
    """
    def _fullscreen(eff, depth: int = 0):
        if eff.base_id == "video.broll.fullscreen":
            return eff.id
        if eff.kind == "macro" and depth < 3:
            for child in eff.children or []:
                if not isinstance(child, dict):
                    continue
                sub = reg.get(str(child.get("use") or ""))
                if sub is None:
                    continue
                achado = _fullscreen(sub, depth + 1)
                if achado:
                    return achado
        return None

    for item in efeitos or []:
        if not isinstance(item, dict):
            continue
        use = str(item.get("use") or "")
        if not use:
            continue
        eff = reg.get(use)
        if eff is None:
            continue
        eid = _fullscreen(eff)
        if eid:
            return reg.get(eid)
    return None


def _broll_layer(recipe: dict, tl: Timeline, broll: list[dict], b0: int, last: str,
                 assets: AssetView = AssetView()) -> tuple[list[str], list[list[str]], str]:
    """B-roll: trechos de vídeo externo em TELA CHEIA por cima do podcast (o áudio do podcast segue; o áudio do B-roll é descartado).
    Tempos `start`/`end` são do vídeo FINAL; `src_start` é o ponto de entrada no arquivo. Fica abaixo de marca d'água, legenda e hook.
    Usa o efeito video.broll.fullscreen via Registry; a cadeia inline só roda se o efeito NÃO for
    descoberto (registry indisponível). Efeito presente devolvendo <2 filtros = ERRO nomeado (PRD-3
    RF6/F3) — nunca fallback silencioso. A remoção do inline aguarda paridade efeito×inline em
    speed≠1 (setpts/fps) e blur/alpha sem in_s: divergência medida em filtros+frames (issue F3 do
    report do PRD-3), por isso o inline NÃO foi removido.
    """
    cv, speed = recipe["canvas"], tl.speed
    W, H = cv["w"], cv["h"]
    fg: list[str] = []

    reg = get_registry()
    broll_effect = _broll_effect_from_effects(reg, recipe.get("effects")) or reg.get("video.broll.fullscreen")

    # Contexto do efeito (slot V20, domínio pre; tempos start/end já em final)
    broll_fmt_map = {
        "asset": "g",
        "src_start": ".3f",
        "start": ".4f",
        "end": ".4f",
        "in_s": ".4f",
        "in_curve": "g",
        "blur_sigma": "g",
        "settle_scale": ".4f",
        "settle_s": ".4f",
        "alpha_in_s": ".4f",
    }
    broll_ctx = EffectContext(
        canvas={"w": W, "h": H, "fps": FPS_OUT / speed, "source_w": cv.get("source_w", W)},
        tl=tl,
        domain="pre",
        label="V20",
        inputs={},
        upstream={},
        host_exprs={},
        fmt=Fmt(fmt_map=broll_fmt_map),
        assets=assets,
    )

    # Moldura 4:5 do host: o broll nasce recortado para dentro da janela (não em tela cheia);
    # a moldura em si é reaplicada por cima do compósito em _pipe_video_slots (slot Overlay).
    _mask_cfg = (recipe.get("framing") or {}).get("mask") or {}
    box = _mask_box(recipe) if _mask_cfg.get("enabled") else None
    bx0 = (W - box[0]) // 2 if box else 0
    by0 = ((H - box[1]) // 2 + int(_mask_cfg.get("offset_y", 0))) if box else 0

    broll_inputs: list[list[str]] = []
    br = recipe.get("broll", {})
    for k, b in enumerate(broll):
        erro_contrato = erro_contrato_graph(b.get("file", ""))     # RF5: ao graph só chega file absoluto resolvido
        if erro_contrato:
            raise SystemExit(f"ERRO: {erro_contrato}")
        input_index = b0 + k
        if broll_effect is not None:
            b_speed = float(b.get("speed", speed))
            s = b["start"] * b_speed          # domínio final (pós-speed)
            e = b["end"] * b_speed            # domínio final (pós-speed)
            T = float(br.get("in_s", 0.0)) * speed
            curve = int(br.get("in_curve", 2))
            sigma = float(br.get("blur_sigma", 0.0))
            settle = float(br.get("settle_scale", 1.0))
            ain = float(br.get("alpha_in_s", 0.0)) * speed
            Z = float(br.get("settle_s", 0.4)) * speed

            params: dict = {
                "asset": b["file"],
                "src_start": float(b["src_start"]),
                "start": s,
                "end": e,
            }
            if box:
                params.update({"target_w": box[0], "target_h": box[1], "x0": bx0, "y0": by0})
            if br.get("fit"):
                params["fit"] = br["fit"]
            if "speed" in b:
                params["speed"] = b_speed
            if T > 0:
                params["in_s"] = T
                params["in_curve"] = curve
            if sigma > 0:
                params["blur_sigma"] = sigma
            if settle > 1.0:
                params["settle_scale"] = settle
                params["settle_s"] = Z
            if ain > 0:
                params["alpha_in_s"] = ain

            fx_out = broll_effect.build(params, broll_ctx)
            if fx_out.findings:
                for f in fx_out.findings:
                    if f.get("nivel") == "ERRO":
                        raise SystemExit(f"broll.fullscreen effect build failed: {f.get('msg')}")
            if len(fx_out.filters) < 2:
                raise SystemExit(f"ERRO: efeito video.broll.fullscreen devolveu {len(fx_out.filters)} filtro(s) (<2) "
                                 f"para o B-roll {k} ({b.get('file')}): build inválido do efeito, sem fallback silencioso (PRD-3 RF6)")
            fg.append(f"[{input_index}:v]{fx_out.filters[0]}[br{k}]")
            fg.append(f"[{last}][br{k}]{fx_out.filters[1]}[bo{k}]")
            last = f"bo{k}"
            broll_inputs += fx_out.inputs
        else:
            lines, bi = _broll_inline(recipe, tl, b, input_index, W, H, speed, FPS_OUT, br, last, k, box, bx0, by0)
            fg.extend(lines)
            broll_inputs += bi
            last = f"bo{k}"
    return fg, broll_inputs, last


def _broll_inline(recipe: dict, tl: Timeline, b: dict, input_index: int, W: int, H: int,
                  speed: float, fps_out: int, br: dict, last: str, k: int,
                  box: tuple[int, int] | None = None, bx0: int = 0, by0: int = 0) -> tuple[list[str], list[list[str]]]:
    """Cadeia inline do B-roll (fallback quando o efeito Registry não está disponível).
    Retorna DUAS linhas de filtro (preparo `[brK]` e overlay `[boK]`; o chamador junta com `;`) e a entrada -i, sem tocar na lista global de inputs.
    """
    b_speed = float(b.get("speed", speed))
    s, e = b["start"] * b_speed, b["end"] * b_speed
    bi = [["-ss", f"{b['src_start']:.3f}", "-t", f"{e - s + 0.3:.3f}", "-i", b["file"]]]
    T = float(br.get("in_s", 0.0)) * speed
    curve = int(br.get("in_curve", 2))
    sigma, settle, ain = float(br.get("blur_sigma", 0)), float(br.get("settle_scale", 1.0)), float(br.get("alpha_in_s", 0)) * speed
    TW, TH = box if box else (W, H)
    if str(br.get("fit") or "fill") == "fit":
        fit_chain = (f"scale={TW}:{TH}:force_original_aspect_ratio=decrease:flags=lanczos,"
                     f"pad={TW}:{TH}:(ow-iw)/2:(oh-ih)/2:black,setsar=1")
    else:
        fit_chain = (f"scale={TW}:{TH}:force_original_aspect_ratio=increase:flags=lanczos,"
                     f"crop={TW}:{TH},setsar=1")
    chain = f"[{input_index}:v]trim=duration={e - s:.4f},{fit_chain},fps={fps_out / b_speed:.6f},setpts={'(PTS-STARTPTS)/%g' % b_speed if b_speed != 1 else 'PTS-STARTPTS'}+{s:.4f}/TB"
    if settle > 1.0:
        Z = float(br.get("settle_s", 0.4)) * speed
        chain += f",scale=w='trunc({TW}*(1+{settle - 1:.4f}*pow(1-clip((t-{s:.4f})/{Z:.4f},0,1),3))/2)*2':h=-2:eval=frame:flags=bicubic,crop={TW}:{TH}"
    if T > 0 and (sigma > 0 or ain > 0):
        chain += ",format=yuva420p"
        if sigma > 0:
            chain += f",gblur=sigma={sigma:g}:sigmaV=0:steps=2:enable='between(t,{s:.4f},{s + 0.6 * T:.4f})'"
        if ain > 0:
            chain += f",fade=t=in:st={s:.4f}:d={ain:.4f}:alpha=1"
    chain += f"[br{k}]"
    if T > 0:
        x = f"{bx0}+(W-{bx0})*pow(1-clip((t-{s:.4f})/{T:.4f},0,1),{curve})" if bx0 else f"W*pow(1-clip((t-{s:.4f})/{T:.4f},0,1),{curve})"
    else:
        x = f"{bx0}" if bx0 else "0"
    ov = f"[{last}][br{k}]overlay=x='{x}':y={by0}:enable='between(t,{s:.4f},{e:.4f})':eof_action=pass:format=auto[bo{k}]"
    return [chain, ov], bi


def _seg_audio_line(i: int, L: float, au: dict) -> str:
    """Áudio de um trecho: zera o PTS e faz fade curto nas bordas (sem estalo na emenda)."""
    return f"[{i}:a]asetpts=PTS-STARTPTS,afade=t=in:d={au['edge_fade_s']},afade=t=out:st={L - au['edge_fade_s']:.3f}:d={au['edge_fade_s']}[a{i}]"


def _efx_ctx(recipe: dict, tl: Timeline, label: str, domain: str, fmt_map: dict[str, str],
             assets: AssetView) -> EffectContext:
    """Contexto mínimo para chamar um efeito de áudio via registry."""
    return EffectContext(
        canvas=recipe.get("canvas", {}),
        tl=tl,
        domain=domain,
        label=label,
        inputs={},
        upstream={},
        host_exprs={},
        fmt=Fmt(fmt_map=fmt_map),
        assets=assets,
    )


def _audio_tail(recipe: dict, tl: Timeline, audio: str, idx: int, sfx: list[dict], music: dict | None,
                measured: dict | None = None, analyze: bool = False,
                assets: AssetView = AssetView(), findings_out: list[dict] | None = None) -> tuple[list[str], list[list[str]], str, int, AssetView]:
    """Cadeia de áudio depois do concat/atempo: sfx (amix) -> música com ducking -> loudnorm. Única fonte da ordem semântica do áudio
    (sfx em tempo FINAL depois do atempo; sidechain sobre voz+sfx; loudnorm por último). Usada pelo `build` e pelo `audio_plan`.

    Chama os efeitos de áudio da biblioteca (audio.edge.segment-fade, audio.sfx.cue, audio.music.bed-ducked)
    quando a receita traz os dados no formato novo; o formato legado (_seg_audio_line / music inline) segue
    intacto para preservar o golden (GG2).
    
    Resolve sons `synth:`/`asset:` do manifesto ANTES de chamar os efeitos, populando ctx.assets.
    """
    from .sfx_bus import resolve_sounds_from_manifest
    from types import SimpleNamespace
    
    assets = assets or AssetView()
    fg: list[str] = []
    inputs: list[list[str]] = []
    au = recipe.get("audio", {})
    
    # --- Resolver sons do manifesto (synth: / asset:) ANTES de chamar efeitos ---
    # Só resolver se o asset NÃO estiver já no ctx.assets (testes já populam ctx.assets)
    sound_names: list[str] = []
    sound_keys: list[str] = []  # Chaves completas (synth:name, asset:sha1)
    for cue in recipe.get("sfx_cues", []) or []:
        sound = cue.get("sound", "")
        if sound.startswith("synth:") or sound.startswith("asset:"):
            name = sound.split(":", 1)[1]
            if sound not in assets.paths and name not in assets.paths:
                sound_names.append(name)
                sound_keys.append(sound)
    music_bed = recipe.get("music_bed")
    if isinstance(music_bed, dict):
        file_id = music_bed.get("file", "")
        if file_id.startswith("asset:"):
            name = file_id.split(":", 1)[1]
            if file_id not in assets.paths and name not in assets.paths:
                sound_names.append(name)
                sound_keys.append(file_id)
    
    if sound_names:
        resolved, findings = resolve_sounds_from_manifest(sound_keys)
        _merge_findings(findings_out, findings)
        # AssetView é frozen; criar cópia mutável para uso interno
        assets_dict = {"paths": dict(assets.paths), "sha1s": dict(assets.sha1s)}
        assets = SimpleNamespace(**assets_dict, get_path=lambda k: assets_dict["paths"].get(k), get_sha1=lambda k: assets_dict["sha1s"].get(k))
        # Popular ctx.assets com os sons resolvidos, usando a chave completa (synth:name, asset:sha1)
        for name, path in resolved.items():
            # Encontrar a chave correspondente
            key = None
            for sk in sound_keys:
                if sk.split(":", 1)[1] == name:
                    key = sk
                    break
            if key:
                assets.paths[key] = path
                assets.sha1s[key] = name
            # Também adicionar como asset:name para compatibilidade
            assets.paths[f"asset:{name}"] = path
            assets.sha1s[f"asset:{name}"] = name

    # --- audio.edge.segment-fade (slot A10, domínio pre) ---
    # Só ativa quando a receita traz edge_fade no formato novo (dict). O formato legado
    # (edge_fade_s float) segue por _seg_audio_line e não duplica o fade.
    edge_fade = au.get("edge_fade")
    if isinstance(edge_fade, dict):
        ef = get_registry().get("audio.edge.segment-fade@1")
        if ef:
            ef_params = {
                "fade_in_s": edge_fade.get("fade_in_s", au.get("edge_fade_s", 0.015)),
                "fade_out_s": edge_fade.get("fade_out_s", au.get("edge_fade_s", 0.015)),
                "duration_s": edge_fade.get("duration_s", tl.final_dur),
            }
            ef_ctx = _efx_ctx(recipe, tl, "A10", "pre", {
                "fade_in_s": ".3f", "fade_out_s": ".3f", "duration_s": ".3f",
            }, assets)
            ef_out = ef.build(ef_params, ef_ctx)
            if ef_out.findings:
                for f in ef_out.findings:
                    if f.get("nivel") == "ERRO":
                        raise SystemExit(f"segment-fade effect build failed: {f.get('msg')}")
            if ef_out.filters:
                fg.append(f"{audio}{ef_out.filters[0]}[aedge]")
                audio = "[aedge]"

    # --- audio.voice.process (slot A15, domínio pre) ---
    # Voice Processing: HPF, EQ low/presence boost, Compressor
    voice_proc = recipe.get("voice_process") or {}
    if voice_proc.get("enabled", False):
        vp = get_registry().get("audio.voice.process@1")
        if vp:
            vp_params = {
                "highpass_hz": voice_proc.get("highpass_hz", 80),
                "low_boost_hz": voice_proc.get("low_boost_hz", 120),
                "low_boost_db": voice_proc.get("low_boost_db", 3),
                "presence_boost_hz": voice_proc.get("presence_boost_hz", 4000),
                "presence_boost_db": voice_proc.get("presence_boost_db", 2),
                "compressor_ratio": voice_proc.get("compressor_ratio", 3),
                "compressor_threshold_db": voice_proc.get("compressor_threshold_db", -18),
                "compressor_attack_ms": voice_proc.get("compressor_attack_ms", 10),
                "compressor_release_ms": voice_proc.get("compressor_release_ms", 100),
                "compressor_makeup_db": voice_proc.get("compressor_makeup_db", 0),
            }
            vp_ctx = _efx_ctx(recipe, tl, "A15", "pre", {
                "highpass_hz": "g",
                "low_boost_hz": "g",
                "low_boost_db": ".2f",
                "presence_boost_hz": "g",
                "presence_boost_db": ".2f",
                "compressor_ratio": ".2f",
                "compressor_threshold_db": ".2f",
                "compressor_attack_ms": ".2f",
                "compressor_release_ms": ".2f",
                "compressor_makeup_db": ".2f",
            }, assets)
            vp_out = vp.build(vp_params, vp_ctx)
            if vp_out.findings:
                for f in vp_out.findings:
                    if f.get("nivel") == "ERRO":
                        raise SystemExit(f"voice.process effect build failed: {f.get('msg')}")
            if vp_out.filters:
                fg.append(f"{audio}{vp_out.filters[0]}[avoice]")
                audio = "[avoice]"

    for sk, s in enumerate(sfx):
        ms = int(float(s["at_s"]) * 1000)
        inputs.append(["-i", s["file"]])
        fg.append(f"[{idx}:a]atrim=start={float(s['skip_s'])},asetpts=PTS-STARTPTS,volume={float(s['volume'])},adelay={ms}|{ms}[sx{sk}]")
        fg.append(f"{audio}[sx{sk}]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[am{sk}]")
        audio = f"[am{sk}]"
        idx += 1

    # --- audio.sfx.cue (slot A20, domínio final) ---
    # Só ativa com cues no formato novo (recipe["sfx_cues"]). O formato legado (sfx com
    # volume linear) segue pelo loop acima e não duplica.
    for cue in recipe.get("sfx_cues", []) or []:
        s_cue = get_registry().get("audio.sfx.cue@1")
        if not s_cue:
            continue
        cue_ctx = _efx_ctx(recipe, tl, "A20", "final", {
            "gain_db": "g", "skip_s": ".3f",
        }, assets)
        cue_out = s_cue.build(cue, cue_ctx)
        _merge_findings(findings_out, cue_out.findings, assunto=_assunto_som(str(cue.get("sound", ""))))
        if cue_out.findings:
            for f in cue_out.findings:
                if f.get("nivel") == "ERRO":
                    raise SystemExit(f"sfx.cue effect build failed: {f.get('msg')}")
        if cue_out.filters and cue_out.inputs:
            # a cadeia do efeito age sobre a ENTRADA do som ([idx:a]); depois o som é mixado na voz
            fg.append(f"[{idx}:a]{cue_out.filters[0]}[cs{idx}]")
            fg.append(f"{audio}[cs{idx}]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[ac{idx}]")
            audio = f"[ac{idx}]"
            inputs += cue_out.inputs
            idx += 1

    if music:                                               # trilha sob a voz: sidechain (a voz abaixa a trilha), fade in/out, mixada antes do loudnorm
        inputs.append(["-ss", f"{float(music.get('start_s', 0)):.3f}", "-i", music["file"]])
        fd, vol = float(music.get("fade_s", 1.5)), float(music.get("volume", 0.18))
        fg.append(f"{audio}asplit=2[mv][mk]")
        fg.append(f"[{idx}:a]aresample=48000,atrim=duration={tl.final_dur:.3f},asetpts=PTS-STARTPTS,volume={vol},"
                  f"afade=t=in:d={fd},afade=t=out:st={max(tl.final_dur - fd, 0):.3f}:d={fd}[mus]")
        fg.append("[mus][mk]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=450:makeup=1[mdk]")
        fg.append("[mv][mdk]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[mx]")
        audio = "[mx]"
        idx += 1

    # --- audio.music.bed-ducked (slot A30, domínio final) ---
    # Só ativa com music_bed no formato novo (recipe["music_bed"]). O formato legado
    # (music inline com sidechain) segue acima e não duplica.
    music_bed = recipe.get("music_bed")
    if isinstance(music_bed, dict):
        file_id = str(music_bed.get("file", ""))
        plain = bool(file_id) and not file_id.startswith(("asset:", "synth:"))
        if plain and not assets.get_path(file_id):
            # Caminho simples precisa ter sido resolvido pelo render (assets.paths); sem ele, aviso — nunca silenciar.
            _merge_findings(findings_out, [{
                "nivel": "AVISO", "codigo": "fx_asset_ausente", "campo": "file",
                "msg": f"trilha nao resolvida: {file_id}",
            }], assunto=file_id)
        else:
            m_bed = get_registry().get("audio.music.bed-ducked@1")
            if m_bed:
                bed_ctx = _efx_ctx(recipe, tl, "A30", "final", {
                    "gain_db": "g", "duck_db": "g", "attack_s": ".3f", "release_s": ".3f", "start_s": ".3f",
                }, assets)
                bed_out = m_bed.build(music_bed, bed_ctx)
                _merge_findings(findings_out, bed_out.findings, assunto=file_id)
                if bed_out.findings:
                    for f in bed_out.findings:
                        if f.get("nivel") == "ERRO":
                            raise SystemExit(f"bed-ducked effect build failed: {f.get('msg')}")
                if bed_out.filters and bed_out.inputs:
                    # filters[0] = cadeia da TRILHA (atrim+volume+fade), aplicada à entrada [idx:a];
                    # filters[1] = sidechaincompress. A voz (+sfx) é dividida: uma cópia vai à mixagem final, a outra é a
                    # chave do sidechain (a voz comprime a trilha, nunca o contrário). Cada rótulo é consumido uma só vez.
                    fg.append(f"{audio}asplit=2[bv{idx}][bk{idx}]")
                    fg.append(f"[{idx}:a]{bed_out.filters[0]}[abed{idx}]")
                    fg.append(f"[abed{idx}][bk{idx}]{bed_out.filters[1]}[bdk{idx}]")
                    fg.append(f"[bv{idx}][bdk{idx}]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[amx{idx}]")
                    audio = f"[amx{idx}]"
                    inputs += bed_out.inputs
                    idx += 1

    ea = float((recipe.get("end_fade") or {}).get("audio_s", 0) or 0)
    if ea > 0:                                              # sai junto com o fade para o preto
        fg.append(f"{audio}afade=t=out:st={max(tl.final_dur - ea, 0):.3f}:d={ea:.3f}[aend]")
        audio = "[aend]"

    ln = recipe["audio"].get("loudnorm")
    if ln:                                                  # volume de entrega: o loudnorm sobe o áudio para o alvo e limita o pico; aresample porque ele sai a 192 kHz
        # Determinar modo baseado nos parâmetros legados
        if analyze:
            mode = "analyze"
        elif measured is not None:
            mode = "linear"
        else:
            mode = "one_pass"
        
        # Preparar parâmetros para o efeito
        effect_params = {
            "I": ln["I"],
            "TP": ln["TP"],
            "LRA": ln["LRA"],
            "mode": mode,
        }
        
        # Adicionar measured_* para modo linear (passada 2)
        # Passar valores brutos (strings) para preservar precisão original (compatibilidade golden)
        if mode == "linear" and measured:
            effect_params.update({
                "measured_I": measured["input_i"],
                "measured_TP": measured["input_tp"],
                "measured_LRA": measured["input_lra"],
                "measured_thresh": measured["input_thresh"],
                "offset": measured["target_offset"],
            })
        
        # Criar contexto mínimo para o efeito (slot A90.loudness = domain final)
        # O efeito só precisa do Fmt para formatação numérica
        # Usar "g" para I, TP, LRA (conforme x-fmt do effect.json) para compatibilidade golden
        fmt_map = {
            "I": "g", "TP": "g", "LRA": "g",
            "measured_I": ".1f", "measured_TP": ".1f", "measured_LRA": ".1f",
            "measured_thresh": ".1f", "offset": ".1f",
        }
        ctx = EffectContext(
            canvas={},  # não usado pelo loudnorm
            tl=tl,
            domain="final",
            label="A90",
            inputs={},
            upstream={},
            host_exprs={},
            fmt=Fmt(fmt_map=fmt_map),
            assets=AssetView(),
        )
        
        # Chamar o efeito via registry (sempre disponível)
        effect = get_registry().get("audio.loudness.loudnorm@1")
        fx_out = effect.build(effect_params, ctx)
        if fx_out.findings:
            for finding in fx_out.findings:
                if finding.get("nivel") == "ERRO":
                    raise SystemExit(f"loudnorm effect build failed: {finding.get('msg')}")
        fg.append(f"{audio}{fx_out.filters[0]}[aln]")
        audio = "[aln]"
    # Converter assets mutável de volta para AssetView imutável
    if isinstance(assets, SimpleNamespace):
        assets = AssetView(paths=assets.paths, sha1s=assets.sha1s)
    return fg, inputs, audio, idx, assets


def audio_plan(recipe: dict, tl: Timeline, src: Path, sfx: list[dict], music: dict | None = None,
               *, assets: AssetView | None = None) -> Plan:
    """Grafo SÓ de áudio para a passada 1 do loudnorm (mede, não escreve): sem vídeo, sem marca, sem ASS. A cadeia é a mesma do `build`
    (mesmas funções), então o que se mede é o que será entregue. Entradas com `-vn` antes de cada `-i`."""
    au, speed = recipe["audio"], tl.speed
    fg: list[str] = []
    inputs: list[list[str]] = []
    findings: list[dict] = []
    for i, (s0, s1) in enumerate(tl.segments):
        inputs.append(["-vn", "-ss", f"{s0:.3f}", "-t", f"{s1 - s0:.3f}", "-i", str(src)])
        fg.append(_seg_audio_line(i, s1 - s0, au))
    n = len(tl.segments)
    fg.append("".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[ca]")
    audio = "[ca]"
    if speed != 1.0:
        fg.append(f"[ca]atempo={speed}[cas]")
        audio = "[cas]"
    lines, extra, audio, _, _ = _audio_tail(recipe, tl, audio, n, sfx, music, analyze=True,
                                             assets=assets or AssetView(), findings_out=findings)
    return Plan(";\n".join(fg + lines), inputs + extra, audio, findings)


def _color_grade_filter(recipe: dict, tl: Timeline, assets: AssetView | None) -> str | None:
    """Cadeia FFmpeg do efeito video.color.grade@1 (slot V5) a partir de `recipe.color_grade`; None se desligado."""
    cfg = recipe.get("color_grade") or {}
    if not cfg.get("enabled", False):
        return None
    cg = get_registry().get("video.color.grade@1")
    if not cg:
        return None
    chaves = ("contrast", "highlights", "shadows", "whites", "blacks", "temperature", "tint", "saturation",
              "vibrance", "sharpen", "vignette_intensity", "vignette_softness")
    params = {k: cfg.get(k, 0) for k in chaves}
    params["lut_file"] = cfg.get("lut_file", "")
    out = cg.build(params, _efx_ctx(recipe, tl, "V15", "pre", {k: ".2f" for k in chaves}, assets))
    for f in out.findings or []:
        if f.get("nivel") == "ERRO":
            raise SystemExit(f"color.grade effect build failed: {f.get('msg')}")
    return out.filters[0] if out.filters else None


def _mask_box(recipe: dict) -> tuple[int, int]:
    """(largura, altura) da janela 4:5: `framing.mask.width` (padrão = canvas inteiro), altura = largura*5/4."""
    cfg = (recipe.get("framing") or {}).get("mask") or {}
    w = int(cfg.get("width", recipe["canvas"]["w"])) // 2 * 2
    return w, int(w * 5 / 4) // 2 * 2


def _mask_frame_lines(recipe: dict, tl: Timeline, assets: AssetView | None) -> list[str] | None:
    """Linhas do efeito video.mask.rounded@1 ([mv] -> [bg]) a partir de `recipe.framing.mask`; None se desligado."""
    cfg = (recipe.get("framing") or {}).get("mask") or {}
    if not cfg.get("enabled", False):
        return None
    ef = get_registry().get("video.mask.rounded@1")
    if not ef:
        raise SystemExit("efeito video.mask.rounded@1 ausente da biblioteca (framing.mask.enabled=true)")
    ao = cfg.get("animate_open") or {}
    box_w, box_h = _mask_box(recipe)
    params = {"target_width": box_w, "target_height": box_h,
              "corner_radius": int(cfg.get("corner_radius", 42)),
              "enabled_open": bool(ao.get("enabled", False)),
              "anim_duration": float(ao.get("duration_s", 0.5)),
              "bg_color": str((recipe.get("layout") or {}).get("bg") or "black"),   # knob layout.bg; sem declarar = preto (legado)
              "bars_top": False, "offset_y": int(cfg.get("offset_y", 0))}   # barras de abertura reaplicadas por cima da grade/moldura (_curtain_lines)
    params["start_height"] = int(ao.get("start_height", round(box_w * 9 / 16 / 2) * 2))   # 16:9 da largura da janela
    out = ef.build(params, _efx_ctx(recipe, tl, "V10", "pre", {}, assets))
    for f in out.findings or []:
        if f.get("nivel") == "ERRO":
            raise SystemExit(f"mask.rounded effect build failed: {f.get('msg')}")
    return list(out.filters)


def _frame_overlay_lines(recipe: dict, tl: Timeline) -> list[str]:
    """Moldura superior em canvas cheio: preto opaco fora da janela arredondada, transparente dentro.
    Reaplicada por cima do compósito (podcast + broll já recortado na janela + grade) para as barras
    e os cantos sobreviverem aos overlays — mesma geometria de `_mask_box`/`_mask_frame_lines`."""
    cv = recipe["canvas"]
    W, H = int(cv["w"]), int(cv["h"])
    fps = cv.get("fps", FPS_OUT)
    bw, bh = _mask_box(recipe)
    x0, y0 = (W - bw) // 2, (H - bh) // 2 + int(((recipe.get("framing") or {}).get("mask") or {}).get("offset_y", 0))
    r = int(((recipe.get("framing") or {}).get("mask") or {}).get("corner_radius", 42))
    dist = (f"hypot(max(max({r}-(X-{x0})-0.5,X+0.5-({x0 + bw - r})),0),"
            f"max(max({r}-(Y-{y0})-0.5,Y+0.5-({y0 + bh - r})),0))")
    bg = str((recipe.get("layout") or {}).get("bg") or "black")
    lum_bg = 235 if bg.strip().lower() in ("white", "0xffffff", "0xfff", "#ffffff") else 16
    return [f"color=c={bg}:s={W}x{H}:r={fps}:d=0.04,format=yuva420p,"
            f"geq=lum='{lum_bg}':cb='128':cr='128':a='255*gt({dist},{r})',loop=loop=-1:size=1:start=0[frk]"]


def _curtain_lines(recipe: dict, tl: Timeline) -> list[str]:
    """Barras da cortina de abertura no topo da pilha (depois de grade + moldura, antes de marca/texto).
    Mesma geometria do efeito de máscara (barras de `bar` px que deslizam para fora da janela), com
    easing smootherstep (derivada zero nas duas pontas) no lugar do easeOutQuad anterior."""
    cv = recipe["canvas"]
    W, H = int(cv["w"]), int(cv["h"])
    fps = cv.get("fps", FPS_OUT)
    bw, bh = _mask_box(recipe)
    cfg = (recipe.get("framing") or {}).get("mask") or {}
    x0, y0 = (W - bw) // 2, (H - bh) // 2 + int(cfg.get("offset_y", 0))
    ao = cfg.get("animate_open") or {}
    if not ao.get("enabled", False):
        return []
    d = float(ao.get("duration_s", 0.5))
    start_h = int(ao.get("start_height", round(bw * 9 / 16 / 2) * 2))
    bar = (bh - start_h) // 2
    if bar <= 0 or d <= 0:
        return []
    u = f"min(t/{d:.3f},1)"
    e = f"({u}*{u}*{u}*({u}*(6*{u}-15)+10))"   # smootherstep: arranca e pousa macio
    bg = str((recipe.get("layout") or {}).get("bg") or "black")
    return [
        f"color=c={bg}:s={bw}x{bar}:r={fps}:d={d + 0.1:.3f}[ct]",
        f"[{ 'LAST' }][ct]overlay=x={x0}:y='{y0}-{bar}*{e}':eof_action=repeat:enable='lt(t,{d + 0.05:.3f})':format=auto[cur1]",
        f"color=c={bg}:s={bw}x{bar}:r={fps}:d={d + 0.1:.3f}[cb]",
        f"[cur1][cb]overlay=x={x0}:y='{y0 + bh - bar}+{bar}*{e}':eof_action=repeat:enable='lt(t,{d + 0.05:.3f})':format=auto[cur2]",
    ]


def _framed_window(recipe: dict, tl: Timeline, cx: str, sw: int, sh: int, zoom_factor_expr: str,
                   grade: str | None, frame: list[str]) -> list[str]:
    """Hospedeiro da moldura 4:5: zoom + recorte da janela + cor -> [mv]; o efeito de máscara leva [mv] a [bg].
    O recorte vem ANTES de qualquer custo por pixel e a escala parte da altura da janela (não do canvas 9:16)."""
    box_w, box_h = _mask_box(recipe)
    zm = recipe.get("zoom") or {}
    if zm.get("mode") == "ken-burns":                  # zoom contínuo 100% -> `to` ao longo do clipe inteiro
        to = float(zm.get("to", 1 + float(zm.get("amount", 0.08))))
        zoom_factor_expr = f"(1+{to - 1:.4f}*min(t/{max(tl.pre_dur, 0.1):.3f},1))"
    sc_w = f"trunc({box_h}*{sw}/{sh}*{zoom_factor_expr}/2)*2"
    sc_h = f"trunc({box_h}*{zoom_factor_expr}/2)*2"
    crop_x = f"clip(({cx})*iw/{sw}-{box_w // 2},0,iw-{box_w})"
    chain = f"[cv]scale=w='{sc_w}':h='{sc_h}':eval=frame,crop={box_w}:{box_h}:x='{crop_x}':y='(ih-{box_h})/2',setsar=1"
    if grade:
        chain += "," + grade
    return [chain + ",format=yuv420p[mv]"] + frame


def _pipe_layout(recipe: dict, tl: Timeline, cx: str, cy: str,
                 sw: int, sh: int, W: int, H: int,
                 photos: list[dict] | None, vclips: list[dict] | None,
                 watermark: Path | None, grade: str | None = None,
                 frame: list[str] | None = None) -> tuple[list[str], list[list[str]]]:
    """Slots V10 (layout) — replica do graph.py original para GG2.
    Retorna (fg_additions, photo_inputs). `grade`/`frame`: só no layout com moldura 4:5 (efeitos de cor e de máscara)."""
    layout = recipe.get("layout", {"type": "standard"})["type"]
    if layout not in ("standard", "split", "split-video", "split-cards", "split-stage"):
        raise SystemExit(f"layout desconhecido: {layout}")
    fg: list[str] = []
    n = len(tl.segments)
    wm = 1 if watermark else 0
    if layout in ("split-cards", "split-stage"):
        fg += _split_cards_layout(recipe, tl, cx, cy)
        photo_inputs: list[list[str]] = []
    elif layout == "split-video":
        if not vclips:
            raise SystemExit("layout split-video exige ao menos um trecho de vídeo (split_videos no clip.json)")
        lay_fg, photo_inputs = _split_video_layout(recipe, tl, cx, cy, vclips, n + wm)
        fg += lay_fg
    elif layout == "split":
        if not photos:
            raise SystemExit("layout split exige ao menos uma foto (split_images no clip.json)")
        lay_fg, photo_inputs = _split_layout(recipe, tl, cx, cy, photos, n + wm)
        fg += lay_fg
    else:
        # Standard layout: replicar template antigo byte-a-byte para GG2
        cv = recipe["canvas"]
        zoom_factor_expr = _get_zoom_factor_expr(recipe, tl)

        if frame:
            fg += _framed_window(recipe, tl, cx, sw, sh, zoom_factor_expr, grade, frame)
            photo_inputs = []
        else:
            # Original standard layout (9:16 full)
            fg.append(
                f"[cv]scale=w='trunc({cv['h']}*{sw}/{sh}*{zoom_factor_expr}/2)*2':"
                f"h='trunc({cv['h']}*{zoom_factor_expr}/2)*2':eval=frame,"
                f"crop={W}:{H}:x='clip(({cx})*iw/{sw}-{W // 2},0,iw-{W})':y='(ih-{H})/2',setsar=1[bg]"
            )
            photo_inputs = []
    return fg, photo_inputs


def _pipe_broll(recipe: dict, tl: Timeline, broll: list[dict],
                n: int, watermark: Path | None, n_photo: int,
                last: str) -> tuple[list[str], list[list[str]], str]:
    """Slot V20 — B-roll em tela cheia (só layout standard). Retorna (fg, broll_inputs, last)."""
    if not broll:
        return [], [], last
    if recipe.get("layout", {"type": "standard"})["type"] != "standard":
        raise SystemExit("B-roll em tela cheia só no layout standard")
    wm = 1 if watermark else 0
    b0 = n + wm + n_photo
    broll_assets = AssetView(paths={b["file"]: Path(b["file"]) for b in broll}, sha1s={})
    b_fg, broll_inputs, last = _broll_layer(recipe, tl, broll, b0, last, assets=broll_assets)
    return b_fg, broll_inputs, last


def _pipe_overlay(recipe: dict, tl: Timeline, overlay: Path | None,
                  speed: float, n: int, watermark: Path | None,
                  n_photo: int, n_broll: int,
                  last: str) -> tuple[list[str], str]:
    """Slot V30 — overlay HyperFrames (vem antes da marca d'água).
    Retorna (fg_additions, last). Não adiciona entrada -i (feito em build)."""
    if not overlay:
        return [], last
    b0 = n + (1 if watermark else 0) + n_photo
    ov_i = b0 + n_broll
    fg: list[str] = []
    fg.append(f"[{last}]fps={FPS_OUT / speed:.6f}[bgf]")
    fg.append(f"[{ov_i}:v]format=rgba,setpts=(PTS-STARTPTS)*{speed}[ovr]")
    fg.append("[bgf][ovr]overlay=0:0:format=auto:eof_action=pass[bgo]")
    return fg, "bgo"


def _pipe_video_slots(fg: list[str], inputs: list[list[str]], last: str, idx: int,
                      recipe: dict, tl: Timeline, cx: str, cy: str, sw: int, sh: int,
                      W: int, H: int, photos: list[dict] | None, vclips: list[dict] | None,
                      watermark: Path | None, overlay: Path | None, broll: list[dict] | None,
                      pops: list[dict], speed: float, ass_name: str,
                      assets: AssetView | None = None) -> tuple[list[str], list[list[str]], str, int]:
    """Slots V10→V80 — replica do graph.py original para GG2."""
    # V10 layout
    grade = _color_grade_filter(recipe, tl, assets)
    frame = _mask_frame_lines(recipe, tl, assets)
    # grade NÃO entra no layout (antes: dentro da janela 4:5 ou logo após o layout, sempre antes do broll):
    # aplicada uma vez só DEPOIS dos inserts, para a grade ficar por cima do conteúdo e do broll.
    lay_fg, photo_inputs = _pipe_layout(recipe, tl, cx, cy, sw, sh, W, H, photos, vclips, watermark, None, frame)
    fg += lay_fg

    # V20 broll
    broll = broll or []
    br_fg, br_inputs, last = _pipe_broll(recipe, tl, broll, len(tl.segments), watermark, len(photo_inputs), last)
    fg += br_fg

    # V5 color_grade por cima de tudo que é conteúdo (podcast + broll); marca d'água, overlay,
    # pops e legenda vêm depois e ficam limpos. Sem broll, a cadeia é idêntica à anterior.
    if grade:
        fg.append(f"[{last}]{grade}[v5]")
        last = "v5"

    # Moldura por cima: barras pretas + cantos arredondados reaplicados sobre o compósito
    # (só com moldura + broll; sem broll a moldura do layout já basta e a saída não muda).
    if frame and broll:
        fg += _frame_overlay_lines(recipe, tl)
        fg.append(f"[{last}][frk]overlay=0:0:format=auto:shortest=1[vf]")
        last = "vf"

    # Cortina de abertura por cima de tudo que é imagem (logo abaixo de marca/texto):
    # as barras saíram do estágio da máscara (bars_top=False) e voltam aqui, com smootherstep.
    if frame:
        cur = _curtain_lines(recipe, tl)
        if cur:
            fg += [ln.replace("[LAST]", f"[{last}]") for ln in cur]
            last = "cur2"
    # V30 overlay (fg apenas; entrada -i adicionada abaixo)
    ov_fg, last = _pipe_overlay(recipe, tl, overlay, speed, len(tl.segments), watermark, len(photo_inputs), len(br_inputs), last)
    fg += ov_fg
    # V40 marca d'água — fator global 0.9 sobre o tamanho da receita (ponto único de dimensionamento)
    if watermark:
        inputs.append(["-i", str(watermark)])
        wmc = recipe.get("watermark", {})
        if wmc.get("position") in ("bottom-center", "top-center"):
            op = float(wmc.get("opacity", 1.0))
            fg.append(f"[{idx}:v]scale={int(int(wmc['width']) * 0.9)}:-1,format=rgba" + (f",colorchannelmixer=aa={op:.2f}" if op < 1 else "") + "[wm]")
            if wmc.get("position") == "top-center":
                fg.append(f"[{last}][wm]overlay=x='(main_w-overlay_w)/2':y={int(wmc.get('margin_top', 0))}:format=auto[o1]")
            else:
                fg.append(f"[{last}][wm]overlay=x='(main_w-overlay_w)/2':y='main_h-overlay_h-{int(wmc.get('margin_bottom', 0))}':format=auto[o1]")
        else:
            fg.append(f"[{idx}:v]scale={int(W * 0.9)}:{int(H * 0.9)},format=rgba[wm]")
            fg.append(f"[{last}][wm]overlay=x='(main_w-overlay_w)/2':y='(main_h-overlay_h)/2':format=auto[o1]")
        last, idx = "o1", idx + 1
    inputs += photo_inputs + br_inputs
    idx += len(photo_inputs) + len(br_inputs)
    if overlay:
        inputs.append(["-c:v", "libvpx-vp9", "-i", str(overlay)]); idx += 1
    # V50 pops
    pp = recipe["pop"]
    if pops and not pp.get("enabled", True):
        raise SystemExit("esta receita desliga o pop (pop.enabled=false), mas o clip.json traz pops/triggers")
    for pk, p in enumerate(pops):
        ps, pd = p["at"] * speed, p["duration"] * speed
        T, e = pp["slide_s"] * speed, ps + pd
        k = f"(1-pow(1-min(clip((t-{ps:.3f})/{T:.3f},0,1),clip(({e:.3f}-t)/{T:.3f},0,1)),2))"
        x = f"W-(w+{pp['margin']})*{k}" if p["side"] == "right" else f"-w+(w+{pp['margin']})*{k}"
        inputs.append(["-loop", "1", "-t", f"{tl.pre_dur + 1:.3f}", "-i", p["file"]])
        fg.append(f"[{idx}:v]scale=-2:{int(p['height'])},format=rgba[pk{pk}]")
        fg.append(f"[{last}][pk{pk}]overlay=x='{x}':y={int(p['y'])}:enable='between(t,{ps:.3f},{e:.3f})':shortest=1:format=auto[op{pk}]")
        last, idx = f"op{pk}", idx + 1
    # V60 progress bar
    pb = recipe["progress_bar"]
    if pb["enabled"]:
        fg.append(f"color=c=white@0.95:s={W}x{pb['height']}:d={tl.pre_dur:.3f},format=rgba[bar]")
        fg.append(f"[{last}][bar]overlay=x='-w+w*t/{tl.pre_dur:.3f}':y={pb['y']}:format=auto[o2]")
        last = "o2"
    # fade para o preto no fim do clipe (recipe.end_fade.video_s)
    ef = float((recipe.get("end_fade") or {}).get("video_s", 0) or 0)
    if ef > 0:
        fg.append(f"[{last}]fade=t=out:st={max(tl.pre_dur - ef, 0):.3f}:d={ef:.3f}[vfade]")
        last = "vfade"
    # V70 ASS + V80 speed
    if speed != 1.0:
        fg.append(f"[{last}]ass={ass_name}[vo]")
        fg.append(f"[vo]setpts=PTS/{speed}[v]")
        fg.append(f"[ca]atempo={speed}[cas]")
    else:
        fg.append(f"[{last}]ass={ass_name}[v]")
    return fg, inputs, last, idx


def build(recipe: dict, clip: dict, tl: Timeline, src: Path, ass_name: str, watermark: Path | None,
          pops: list[dict], sfx: list[dict], cameras: list[list[float]], photos: list[dict] | None = None,
          vclips: list[dict] | None = None, overlay: Path | None = None,
          src_w: int | None = None, src_h: int | None = None,
          broll: list[dict] | None = None, music: dict | None = None, track: list[list[float]] | None = None,
          loudnorm_measured: dict | None = None, *, assets: AssetView | None = None) -> Plan:
    """Constrói o filter_complex delegando a Registry + efeitos (slots V10→V80, A10→A40)."""
    cv, zm, speed, au = recipe["canvas"], recipe["zoom"], tl.speed, recipe["audio"]; W, H = cv["w"], cv["h"]
    sw = src_w if src_w else cv["source_w"]; sh = src_h if src_h else round(sw * 9 / 16)
    cx, cy = camera_exprs(recipe["framing"]["default_cx"], float(recipe.get("layout", {}).get("anchor_y_src", 0.0) or 0.0), cameras, tl)
    if track: cx = track_expr(track)
    n = len(tl.segments)
    findings: list[dict] = []
    fg, inputs, last, idx = [], [], "bg", n
    for i, (s0, s1) in enumerate(tl.segments):
        L = s1 - s0; inputs.append(["-ss", f"{s0:.3f}", "-t", f"{L:.3f}", "-i", str(src)])
        fg.append(f"[{i}:v]setpts=PTS-STARTPTS[v{i}]"); fg.append(_seg_audio_line(i, L, au))
    fg.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[cv][ca]")
    fg, inputs, last, idx = _pipe_video_slots(fg, inputs, last, idx, recipe, tl, cx, cy, sw, sh, W, H, photos, vclips, watermark, overlay, broll, pops, speed, ass_name, assets=assets or AssetView())
    audio = "[cas]" if speed != 1.0 else "[ca]"
    tail, tail_inputs, audio, idx, _ = _audio_tail(recipe, tl, audio, idx, sfx, music, measured=loudnorm_measured,
                                                   assets=assets or AssetView(), findings_out=findings)
    fg += tail; inputs += tail_inputs
    return Plan(";\n".join(fg), inputs, audio, findings)
