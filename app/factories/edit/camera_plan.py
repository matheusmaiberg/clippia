"""CameraPlan ├║nico: dono de cortes de c├ómera, zoom por tempo, pontos de rosto e chaves de crop.

Constru├¡do 1├ù por render a partir de (receita, timeline, track_doc) e consumido pelo grafo
(express├úo de zoom + freeze do crop) e pela legenda (pontos de ├óncora com `half` escalado +
`cuts` p/ split de grupo). `faceplace.py` ├® s├│ um wrapper fino sobre este m├│dulo.

Cortes de c├ómera (tempo concatenado pr├®-speed), por preced├¬ncia:
1. track_doc presente: emendas dos trechos + fronteiras de bloco (`blocos[].de`, tempo de origem);
2. sem doc, com chaves do grafo: emendas do `tl` + descontinuidades das chaves (mesmo `t` ou salto de `cx`);
3. sem doc/chaves, com c├ómeras: emendas do `tl` + in├¡cios das janelas de c├ómera;
4. resto: s├│ as emendas do `tl`.

Sem declara├º├úo de `video.zoom.cut-alternate` na receita, `zoom_expr()` reproduz byte-a-byte a
express├úo legada de intro-settle (GG2: goldens inalterados) e os pontos de rosto voltam a ter 3
elementos, como antes.
"""
from __future__ import annotations

import importlib
import re

from factories.vision.trackdoc import TrackDocument, TrackSemChavesError

CUT_ZOOM_PREFIX = "video.zoom.cut-alternate"
FREEZE_WINDOW_S = 0.25    # congela o centro do crop durante a rampa do zoom (s├│ com cut-alternate declarado)
FREEZE_BLEND_S = 0.3      # retomada suave p/ a express├úo do track depois da janela


# ---------------------------------------------------------------- geometria da receita
# (movido do faceplace: mesma fonte da janela mascarada p/ legenda e crop)

def mask_shift_px(recipe: dict) -> float:
    """Deslocamento do rosto no frame final (px da janela): positivo = rosto mais ├á esquerda
    (a janela do crop anda para a direita). Knob vive no face_anchor; `framing.mask.face_shift_px`
    ├® o fallback legado. No modo gaze quem desloca ├® `crop_keys` ÔÇö este vale s├│ no fixed."""
    fa = (recipe.get("captions") or {}).get("face_anchor") or {}
    if fa.get("shift_px") is not None:
        return float(fa["shift_px"])
    return float(((recipe.get("framing") or {}).get("mask") or {}).get("face_shift_px") or 0)


def grid_lines(recipe: dict) -> tuple[list[float], list[float]]:
    """Linhas da grade (colunas = fra├º├úo do canvas; linhas = fra├º├úo da altura da janela).
    Dado da receita (`face_anchor.grid_cols/grid_rows`) ÔÇö aumentar a grade ├® estender as listas."""
    knobs = ((recipe.get("captions") or {}).get("face_anchor") or {})
    cols = [float(x) for x in (knobs.get("grid_cols") or [0.2, 0.35, 0.5, 0.65, 0.8])]
    rows = [float(x) for x in (knobs.get("grid_rows") or [0.12, 0.26, 0.4, 0.54, 0.68])]
    return cols, rows


def face_lines(recipe: dict) -> list[float]:
    """Linhas onde o ROSTO senta no modo gaze (fra├º├úo do canvas) ÔÇö internas de prop├│sito:
    as extremas da grade de ├óncoras jogam a cabe├ºa para fora da janela."""
    knobs = ((recipe.get("captions") or {}).get("face_anchor") or {})
    return [float(x) for x in (knobs.get("face_lines") or [0.32, 0.5, 0.68])]


def _gaze_line(keys: list, t: float, idx: int, lines: list[float], window_s: float = 1.5) -> float:
    """Linha da grade pelo sinal do desvio do nariz (coluna `idx` da chave) numa janela de ┬▒`window_s`:
    desvio positivo -> primeira linha; negativo -> ├║ltima; sem sinal -> a mais perto do centro.
    (Olhar p/ a direita p├Áe o rosto na primeira coluna: o espa├ºo livre fica para onde ele olha.
    Janela curta (`vote_window_s` menor) troca de lado mais r├ípido ap├│s um corte de c├ómera.)"""
    votes = 0
    for k in keys:
        if abs(k[0] - t) <= window_s and len(k) > idx:
            votes += 1 if k[idx] > 0.05 else (-1 if k[idx] < -0.05 else 0)
    if votes > 0:
        return lines[0]
    if votes < 0:
        return lines[-1]
    return min(lines, key=lambda f: abs(f - 0.5))


def window_rect(recipe: dict) -> tuple[int, int, int, int]:
    """(left, top, w, h) da janela mascarada no canvas final, da receita (mask/canvas)."""
    cv = recipe.get("canvas") or {}
    W, H = int(cv.get("w", 1080)), int(cv.get("h", 1920))
    mask = (recipe.get("framing") or {}).get("mask") or {}
    w = int(mask.get("width") or W)
    m = re.match(r"(\d+):(\d+)", str(mask.get("aspect") or ""))
    h = int(round(w * int(m.group(2)) / int(m.group(1)))) if m else H
    top = int(round((H - h) / 2 + float(mask.get("offset_y") or 0)))
    return (W - w) // 2, top, w, h


# ---------------------------------------------------------------- cortes de c├ómera

def _normalize_track(track_doc: dict | TrackDocument | None) -> TrackDocument | None:
    """Fronteira ├║nica do plano: dict cru | TrackDocument | None -> TrackDocument | None
    (parse 1├ù; o resto do m├│dulo s├│ conhece views). Doc `{}`/sem chaves degrada p/ documento
    vazio ÔÇö como hoje, onde o comportamento j├í era neutro (├óncora/crop None, cortes s├│ de
    trechos/blocos se houver). Erro de parse com chaves presentes N├âO ├® engolido: campo
    num├®rico malformado levanta `ValueError` j├í aqui (fail-fast, caminho do campo na
    mensagem), como o resto do pipeline."""
    if track_doc is None or isinstance(track_doc, TrackDocument):
        return track_doc
    if not isinstance(track_doc, dict):
        raise TypeError(f"track_doc inesperado: {type(track_doc).__name__} (esperado dict, TrackDocument ou None)")
    try:
        return TrackDocument.from_dict(track_doc)
    except TrackSemChavesError:
        return TrackDocument._from_dict_allow_empty(track_doc)


def _cuts_from_keys(keys: list, tl) -> list[float]:
    """Cortes p/ quem s├│ tem as chaves do grafo: emendas de segmento +
    descontinuidades do track (mesmo t = degrau seco; salto de cx em <=0,5 s = troca de plano)."""
    cuts: list[float] = []
    acc = 0.0
    for a, b in (tl.segments[:-1] if tl else []):
        acc += b - a
        cuts.append(acc)
    ks = keys or []
    for k0, k1 in zip(ks, ks[1:]):
        if k1[0] <= k0[0] or (k1[0] - k0[0] <= 0.5 and abs(k1[1] - k0[1]) > 120):
            cuts.append(float(k1[0]))
    return sorted({round(c, 3) for c in cuts if c > 0})


def _cuts_from_cameras(cameras: list, tl) -> list[float]:
    """Cortes das fronteiras de janelas `cameras` ([de, ate, cx] origem) em tempo concat."""
    cuts: list[float] = []
    spans, acc = [], 0.0
    for a, b in (tl.segments if tl else []):
        spans.append((a, b, acc))
        acc += b - a
    cuts += [c0 for _, _, c0 in spans if c0 > 0]
    for w in cameras or []:
        u = float(w[0])
        hit = next((c0 + (u - a) for a, b, c0 in spans if a - 1e-6 <= u <= b + 1e-6), None)
        if hit:
            cuts.append(hit)
    return sorted({round(c, 3) for c in cuts if c > 0})


def _tl_splice_cuts(tl) -> list[float]:
    """S├│ as emendas de segmento do `tl` (tempo concat)."""
    cs, acc = [], 0.0
    for a, b in (tl.segments[:-1] if tl else []):
        acc += b - a
        cs.append(round(acc, 3))
    return [c for c in cs if c > 0]


def resolve_vote_window_s(recipe: dict) -> float:
    """Janela (s) do voto de gaze, resolvida 1├ù: `tracking.vote_window_s` >
    legado `captions.face_anchor.vote_window_s` (specs vivos, ex. C06) > default 1.5."""
    trk = (recipe.get("tracking") or {}).get("vote_window_s")
    if trk is not None:
        return float(trk)
    fa = ((recipe.get("captions") or {}).get("face_anchor") or {}).get("vote_window_s")
    return float(fa) if fa is not None else 1.5


def _cut_zoom_decl(recipe: dict) -> dict | None:
    """Params de `video.zoom.cut-alternate` declarados em recipe.effects; None se ausente."""
    for item in recipe.get("effects") or []:
        if isinstance(item, dict) and str(item.get("use") or "").startswith(CUT_ZOOM_PREFIX):
            return item.get("params") or {}
    return None


def _cx_at(keys: list, t: float) -> float:
    """cx interpolado das chaves do track em `t` (clamp nas pontas)."""
    if not keys:
        return 0.0
    if t <= keys[0][0]:
        return float(keys[0][1])
    for k0, k1 in zip(keys, keys[1:]):
        if k0[0] <= t <= k1[0]:
            if k1[0] == k0[0]:
                return float(k1[1])
            return float(k0[1]) + (float(k1[1]) - float(k0[1])) * (t - k0[0]) / (k1[0] - k0[0])
    return float(keys[-1][1])


class CameraPlan:
    """Plano de c├ómera do render: cortes + zoom por tempo + pontos de rosto + chaves de crop.

    `tl` pode ser None quando s├│ a geometria do rosto interessa (wrapper do faceplace, cujas
    assinaturas p├║blicas n├úo recebem timeline): a├¡ os cortes v├¬m dos trechos do doc e `end_s`
    ├® a soma deles. `cameras`/`track_keys` s├úo os insumos alternativos p/ os cortes quando
    n├úo h├í track_doc (chamadas diretas ao grafo/testes).

    `track_doc` ├® parseado EAGER no construtor (`_normalize_track`): doc com campo num├®rico
    malformado levanta `ValueError` em `CameraPlan(...)`/`build`, n├úo no primeiro uso. ├ë o
    contrato fail-fast do `TrackDocument`; n├úo h├í degrada├º├úo lazy.
    """

    def __init__(self, recipe: dict, tl=None, track_doc: dict | TrackDocument | None = None, *,
                 cameras: list | None = None, track_keys: list | None = None):
        self.recipe = recipe
        self.tl = tl
        self.track = _normalize_track(track_doc)
        self.zoom_decl = _cut_zoom_decl(recipe)
        self.vote_window_s = resolve_vote_window_s(recipe)
        if self.track is not None:
            self.cuts = self.track.cuts_concat()
        elif track_keys:
            self.cuts = _cuts_from_keys(track_keys, tl)
        elif cameras:
            self.cuts = _cuts_from_cameras(cameras, tl)
        else:
            self.cuts = _tl_splice_cuts(tl)
        if tl is not None:
            self.end_s = float(tl.pre_dur)
        else:
            self.end_s = self.track.spans_duration_s if self.track is not None else 0.0
        self._zfn = None
        if self.zoom_decl is not None:
            decl = self.zoom_decl
            self.z_amount = float(decl.get("amount", 0.12))
            self.z_push_s = float(decl.get("push_s", 0) or 0)
            _cmod = importlib.import_module("factories.effects.lib.video.zoom.cut-alternate.build")
            self.z_start_zoomed = _cmod.parse_start_zoomed(decl.get("start_zoomed", True))
            self._zfn = _cmod.zoom_factor_at

    @classmethod
    def build(cls, recipe: dict, tl=None, track_doc: dict | TrackDocument | None = None, *,
              cameras: list | None = None, track_keys: list | None = None) -> "CameraPlan":
        """Monta o plano 1├ù a partir de (receita, timeline, track_doc)."""
        return cls(recipe, tl, track_doc, cameras=cameras, track_keys=track_keys)

    # ---------------------------------------------------------------- zoom

    def zoom_factor_at(self, t: float) -> float:
        """Fator do zoom alternado em `t` (tempo concat): fonte ├║nica = build do efeito.
        Sem declara├º├úo, 1.0 (├® o fator que a legenda usa p/ escalar o `half`)."""
        if self._zfn is None:
            return 1.0
        return float(self._zfn(self.cuts, self.z_amount, self.z_start_zoomed,
                               self.z_push_s, self.end_s, t))

    def intro_expr(self) -> str:
        """Expressão legada do intro-settle (ex-`graph._get_zoom_factor_expr`), byte-idêntica:
        `recipe.zoom.duration` está em domínio FINAL, mas o código antigo usava
        duration * speed na expressão PRE — replicado passando duration_s já multiplicado,
        com host_expr = "1" p/ obter só o fator (GG2)."""
        from factories.effects.api import AssetView, EffectContext, Fmt, get_registry

        reg = get_registry()
        cv = self.recipe["canvas"]
        zm = self.recipe.get("zoom", {"amount": 0, "duration": 1.5})
        amount = zm.get("amount", 0)
        duration = zm.get("duration", 1.5)
        tl = self.tl
        if amount == 0 or tl is None:   # sem timeline (wrapper) n├úo h├í dom├¡nio p/ o intro-settle: fator neutro
            return "1"
        modifier_effect = reg.get("video.zoom.intro-settle@1")
        if not modifier_effect:
            dur_with_speed = duration * tl.speed
            return f"(1+{amount}*pow(1-min(t/{dur_with_speed:.3f},1),2))"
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
            host_exprs={"scale_factor": "1"},
            fmt=Fmt(fmt_map=mod_fmt_map),
            assets=AssetView(),
        )
        mod_params = {
            "amount": amount,
            "duration_s": duration * tl.speed,  # replica o legado p/ GG2
            "curve": 2,
        }
        mod_out = modifier_effect.build(mod_params, mod_ctx)
        return mod_out.exprs.get("scale_factor", "1")

    def zoom_expr(self) -> str:
        """Express├úo ffmpeg completa do fator de zoom: intro-settle legado ├ù zoom alternado
        por corte (quando declarado). Sem declara├º├úo, ├® s├│ o intro legado (GG2)."""
        intro_expr = self.intro_expr()
        if self.zoom_decl is None:
            return intro_expr
        from factories.effects.api import AssetView, EffectContext, Fmt, get_registry

        eff = get_registry().get("video.zoom.cut-alternate@1")
        if not eff:
            return intro_expr
        decl = self.zoom_decl
        cz_ctx = EffectContext(
            canvas=self.recipe["canvas"], tl=self.tl, domain="pre", label="V10", inputs={}, upstream={},
            host_exprs={"scale_factor": "1"},
            fmt=Fmt(fmt_map={"amount": ".4f", "in_s": ".4f"}), assets=AssetView(),
        )
        cz_out = eff.build({
            "amount": decl.get("amount", 0.12),
            "push_s": decl.get("push_s", 0),
            "start_zoomed": decl.get("start_zoomed", True),
            "cuts": list(self.cuts),
            "end_s": self.end_s,
        }, cz_ctx)
        factor = cz_out.exprs.get("scale_cut_zoom")
        if not factor:
            return intro_expr
        return factor if intro_expr == "1" else f"({intro_expr})*({factor})"

    # ---------------------------------------------------------------- crop

    def crop_keys(self) -> list[list[float]] | None:
        """Chaves `[t, cx]` ajustadas para o crop do grafo (modo gaze): o centro do crop anda de
        modo que o rosto caia no ter├ºo do lado do olhar. Sem gaze/dado de nariz -> chaves originais.
        O grafo n├úo sabe nada disto: recebe as chaves j├í ajustadas como sempre recebeu."""
        recipe = self.recipe
        raw = self.track.graph_keys() if self.track is not None else []
        janela = float(self.track.janela_px or 0) if self.track is not None else 0.0
        knobs = ((recipe.get("captions") or {}).get("face_anchor") or {})
        if not raw or not janela or knobs.get("face_side", "fixed") != "gaze" or not any(len(k) > 2 for k in raw):
            return [[float(k[0]), float(k[1])] for k in raw] or None
        cv = recipe.get("canvas") or {}
        W = int(cv.get("w", 1080))
        _l, _t, mask_w, _h = window_rect(recipe)
        scale = float(mask_w) / janela
        flines = face_lines(recipe)
        _half = float(knobs.get("face_half_px", 190))
        vote_w = self.vote_window_s
        fonte_w = float((self.track.fonte_w if self.track is not None else 0) or cv.get("source_w") or 0)
        out = []
        for k in raw:
            t, cx = float(k[0]), float(k[1])
            fx_t = min(max(W * _gaze_line(raw, t, 2, flines, vote_w), _l + _half), _l + mask_w - _half)
            delta_src = (W / 2 - fx_t) / scale
            adj = cx + delta_src
            if fonte_w:
                adj = min(max(adj, janela / 2), fonte_w - janela / 2)
            out.append([t, round(adj, 2)])
        return out

    def freeze_cx_expr(self, cx_expr: str, keys: list | None = None,
                       window_s: float = FREEZE_WINDOW_S, blend_s: float = FREEZE_BLEND_S) -> str:
        """Congela o centro do crop durante a rampa do zoom em cada corte e retoma suave:
        em [corte, corte+window_s] vale o cx do corte; depois, lerp de volta ├á express├úo do track.
        S├│ com cut-alternate declarado; `keys` s├úo as chaves que o grafo efetivamente usa
        (j├í ajustadas no gaze) ÔÇö sem elas, as chaves cruas do doc."""
        if self.zoom_decl is None or not self.cuts:
            return cx_expr
        ks = keys if keys is not None else (self.track.graph_keys() if self.track is not None else [])
        if not ks:   # sem chaves efetivas n├úo h├í valor p/ congelar (nunca zerar o centro do crop)
            return cx_expr
        expr = cx_expr
        for c in self.cuts:
            v = _cx_at(ks, c)
            expr = (f"if(lt(t,{c:.3f}),{expr},if(lt(t,{c + window_s:.3f}),{v:g},"
                    f"{v:g}+(({expr})-{v:g})*clip((t-{c + window_s:.3f})/{blend_s:g},0,1)))")
        return expr

    # ---------------------------------------------------------------- rosto p/ legenda

    def face_points(self) -> list[tuple[float, float, float]] | None:
        """Centros do rosto por chave do track, j├í no frame final: `(t, fx, fy)` ÔÇö ou
        `(t, fx, fy, half)` com o `half` escalado pelo zoom quando cut-alternate declarado.

        O crop centra a janela no `cx` da chave, ent├úo o rosto fica no centro da janela
        deslocado pelo `face_shift_px`; o desvio da mediana das chaves (movimento entre
        planos) entra com clamp (`dev_clamp_px`, default 120) para a ├óncora n├úo vagar.
        Sem `cy` no track: `fy` = knob `y` (absoluto) ou `top + y_frac * altura da janela`.
        Smoothing (`smooth_s`) ├® m├®dia m├│vel por-span: nunca atravessa fronteira de bloco.
        """
        recipe = self.recipe
        raw = self.track.graph_keys() if self.track is not None else []
        janela = float(self.track.janela_px or 0) if self.track is not None else 0.0
        if not raw or not janela:
            return None
        knobs = ((recipe.get("captions") or {}).get("face_anchor") or {})
        cv = recipe.get("canvas") or {}
        W = int(cv.get("w", 1080))
        _left, top, mask_w, win_h = window_rect(recipe)
        cxs = sorted(float(k[1]) for k in raw)
        med = cxs[len(cxs) // 2] if len(cxs) % 2 else 0.5 * (cxs[len(cxs) // 2 - 1] + cxs[len(cxs) // 2])
        scale = float(mask_w) / janela
        clamp = float(knobs.get("dev_clamp_px", 120))
        fy = float(knobs["y"]) if knobs.get("y") is not None else top + float(knobs.get("y_frac", 0.16)) * win_h
        gaze = knobs.get("face_side", "fixed") == "gaze" and any(len(k) > 2 for k in raw)
        vote_w = self.vote_window_s
        _cols, rows = grid_lines(recipe)
        flines = face_lines(recipe)
        tem_dy = any(len(k) > 3 for k in raw)
        _wl, _wt, win_w, _wh = window_rect(recipe)
        _half = float(knobs.get("face_half_px", 190))
        fx_min, fx_max = _wl + _half, _wl + win_w - _half   # rosto inteiro dentro da janela, mesmo na linha externa
        out = []
        for k in raw:
            t, cx = float(k[0]), float(k[1])
            if gaze:
                fx = min(max(W * _gaze_line(raw, t, 2, flines, vote_w), fx_min), fx_max)
                fy_k = top + win_h * _gaze_line(raw, t, 3, rows, vote_w) if tem_dy else fy
            else:
                dev = max(-clamp, min(clamp, (cx - med) * scale))
                fx = W / 2 - mask_shift_px(recipe) + dev
                fy_k = fy
            _mode = knobs.get("anchor_point") or ("nose" if knobs.get("nose_center") else "center")
            if _mode == "nose" and len(k) > 2:   # ├óncora no nariz: centro do rosto + desvio do olhar
                fx += float(k[2]) * 2 * float(knobs.get("face_half_px", 190))
            elif _mode == "midpoint" and len(k) > 4:   # ponto m├®dio olhos<->nariz (colunas 4/5 da chave)
                fx += float(k[4]) * 2 * float(knobs.get("face_half_px", 190))
                fy_k += float(k[5]) * 2 * float(knobs.get("face_half_px", 190)) * 1.25
                _fh = float((self.track.fonte_h if self.track is not None else 0) or 0)
                if len(k) > 6 and _fh:   # altura real do ponto m├®dio na fonte -> frame final (via janela do crop)
                    _ch = janela * win_h / mask_w / _fh
                    _frac = min(max((float(k[6]) / _fh - (1 - _ch) / 2) / _ch, 0.0), 1.0)
                    fy_k = top + _frac * win_h
            fx = min(max(fx, 160.0), float(W) - 160.0)
            if self.zoom_decl is not None:
                out.append((t, fx, fy_k, _half * self.zoom_factor_at(t)))
            else:
                out.append((t, fx, fy_k))
        smooth_s = float(knobs.get("smooth_s", 0) or 0)
        if smooth_s > 0 and len(out) > 2:
            half = smooth_s / 2
            cuts = self.cuts

            def _same_span(t0: float, t1: float) -> bool:
                lo, hi = min(t0, t1), max(t0, t1)
                return not any(lo < c <= hi for c in cuts)

            sm = []
            for p0 in out:
                pts = [p for p in out if abs(p[0] - p0[0]) <= half and _same_span(p0[0], p[0])]
                sm.append((p0[0], *[sum(p[i] for p in pts) / len(pts) for i in range(1, len(p0))]))
            out = sm
        return out

    def anchor(self) -> dict | None:
        """Dict pronto para `captions.events(face_anchor=...)`; None sem track utiliz├ível.
        `cuts` (tempo concat) e o `half` por ponto (4┬║ elemento, com zoom declarado) viajam
        junto: a legenda s├│ agrupa/posiciona, sem saber nada de zoom."""
        pts = self.face_points()
        if not pts:
            return None
        recipe = self.recipe
        cap = recipe.get("captions") or {}
        knobs = cap.get("face_anchor") or {}
        return {"points": pts, "cuts": list(self.cuts), "half_px": int(knobs.get("face_half_px", 190)),
                "gap_px": int(knobs.get("gap_px", 36)), "side": knobs.get("side", "auto"),
                "canvas_w": int((recipe.get("canvas") or {}).get("w", 1080)),
                "canvas_h": int((recipe.get("canvas") or {}).get("h", 1920)),
                "margin_l": 40, "margin_r": int(cap.get("margin_r", 40))}
