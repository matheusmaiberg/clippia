"""Build do efeito video.broll.fullscreen@1 — layer, slot V20 (domínio pre).

Produz: overlay de vídeo em tela cheia por 1,2 a 2 s, com entrada deslizante
(opcional), assentamento de escala (settle), desfoque horizontal durante o
deslize e fade-in de alfa. O swoosh de áudio é um evento separado no
adaptador de legado (não está aqui).

Build puro: sem I/O/rede/relógio. Tempos de timeline já no domínio do slot (start/end
em pre, pós-speed do item; src_start em asset). `speed` é a taxa de reprodução da
fonte por item (default = speed do timeline) e entra só no divisor do setpts; o host
entrega start/end, fps do ctx e trim já convertidos por item.

O índice do input ffmpeg e o label de entrada anterior são providos pelo
graph.py (que monta a conexão [last][brN]overlay...[boN]). Este efeito retorna
a cadeia de vídeo e o filtro de overlay sem labels de entrada/saída.
"""
from __future__ import annotations

from factories.effects.core.contract import EffectContext, FxOut

DEFAULT_IN_CURVE = 2
DEFAULT_SETTLE_SCALE = 1.0
DEFAULT_SETTLE_S = 0.4


def _fmt(ctx: EffectContext, name: str, value) -> str:
    return ctx.fmt.fmt(name, float(value))


def build(params: dict, ctx: EffectContext) -> FxOut:
    asset = params["asset"]
    start = float(params["start"])      # domínio final (pós-speed), já convertido
    end = float(params["end"])          # domínio final (pós-speed), já convertido
    src_start = float(params.get("src_start", 0.0))   # domínio asset
    speed = float(params.get("speed", 1.0))           # aceleracao da reproducao da fonte

    # Parâmetros de transição (opcionais, defaults desligados = corte seco)
    in_s = float(params.get("in_s", 0.0))
    in_curve = int(params.get("in_curve", DEFAULT_IN_CURVE))
    blur_sigma = float(params.get("blur_sigma", 0.0))
    settle_scale = float(params.get("settle_scale", DEFAULT_SETTLE_SCALE))
    settle_s = float(params.get("settle_s", DEFAULT_SETTLE_S))
    alpha_in_s = float(params.get("alpha_in_s", 0.0))

    # Duracao interna para o -t do input (só uso interno, sem validacao de range)
    dur = end - start

    # Validação de intervalo (start < end). Duracao 1.2-2.0s eh validada na
    # camada de pre-voo/validate (que conhece o speed global do timeline).
    if start >= end:
        return FxOut(
            filters=[],
            inputs=[],
            out="",
            findings=[{
                "nivel": "ERRO",
                "msg": f"start >= end ({start:.4f} >= {end:.4f})",
                "campo": "start",
                "codigo": "fx_broll_intervalo_invalido",
            }],
        )

    # Resolver caminho do asset (resolvido pelo registry em ctx.assets). Só tira o prefixo `asset:` —
    # split genérico em `:` quebraria path Windows absoluto (`C:/…`) se a 1ª lookup falhar (PRD-3 P5/RF5).
    asset_id = asset[len("asset:"):] if asset.startswith("asset:") else asset
    asset_path = ctx.assets.get_path(asset) or ctx.assets.get_path(asset_id)
    if asset_path is None:
        return FxOut(
            filters=[],
            inputs=[],
            out="",
            findings=[{
                "nivel": "ERRO",
                "msg": f"asset nao resolvido: {asset}",
                "campo": "asset",
                "codigo": "fx_asset_nao_resolvido",
            }],
        )

    cv = ctx.canvas
    W = cv["w"]
    H = cv["h"]
    # Janela-alvo opcional (moldura 4:5 do host): o broll é recortado para target_w x target_h
    # e pousa em (x0, y0) no canvas, em vez de encher a tela. Sem os params, tela cheia (default).
    TW = int(params.get("target_w") or W)
    TH = int(params.get("target_h") or H)
    X0 = int(params.get("x0") or 0)
    Y0 = int(params.get("y0") or 0)
    fps = cv["fps"]   # ja convertido pelo graph.py por item (FPS_OUT / b_speed)

    # Cadeia de vídeo do B-roll (sem label de entrada; o graph.py adiciona [{i}:v])
    dur_f = format(dur, ".4f")
    start_f = _fmt(ctx, "start", start)
    end_f = _fmt(ctx, "end", end)
    src_start_f = _fmt(ctx, "src_start", src_start)
    fps_f = format(fps, ".6f")

    if str(params.get("fit") or "fill") == "fit":
        # fit: asset inteiro dentro da caixa-alvo (sem crop lateral), centrada sobre fundo preto
        chain = (
            f"trim=duration={dur_f},"
            f"scale={TW}:{TH}:force_original_aspect_ratio=decrease:flags=lanczos,"
            f"pad={TW}:{TH}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,"
            f"fps={fps_f},"
            f"setpts={'(PTS-STARTPTS)/%g' % speed if speed != 1 else 'PTS-STARTPTS'}+{start_f}/TB"
        )
    else:
        chain = (
            f"trim=duration={dur_f},"
            f"scale={TW}:{TH}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={TW}:{TH},setsar=1,"
            f"fps={fps_f},"
            f"setpts={'(PTS-STARTPTS)/%g' % speed if speed != 1 else 'PTS-STARTPTS'}+{start_f}/TB"
        )

    # Assentamento de escala: comeca ampliado e converge para 1.0
    if settle_scale > 1.0:
        settle_minus_1 = settle_scale - 1.0
        settle_s_f = _fmt(ctx, "settle_s", settle_s)
        settle_diff_f = _fmt(ctx, "settle_scale", settle_minus_1)
        chain += (
            f",scale=w='trunc({TW}*(1+{settle_diff_f}"
            f"*pow(1-clip((t-{start_f})/{settle_s_f},0,1),3))/2)*2'"
            f":h=-2:eval=frame:flags=bicubic,crop={TW}:{TH}"
        )

    # Desfoque horizontal so durante o deslize + fade-in de alfa. Sem in_s nao ha
    # deslize: paridade com o inline (graph.py) ignora blur/alpha e nao forca yuva420p.
    if in_s > 0 and (blur_sigma > 0 or alpha_in_s > 0):
        chain += ",format=yuva420p"
        if blur_sigma > 0:
            blur_end = start + 0.6 * in_s
            chain += (
                f",gblur=sigma={_fmt(ctx, 'blur_sigma', blur_sigma)}"
                f":sigmaV=0:steps=2:"
                f"enable='between(t,{start_f},{format(blur_end, '.4f')})'"
            )
        if alpha_in_s > 0:
            alpha_in_f = _fmt(ctx, "alpha_in_s", alpha_in_s)
            chain += f",fade=t=in:st={start_f}:d={alpha_in_f}:alpha=1"

    # Filtro de overlay (sem prefixo de entrada; o graph.py adiciona [last][brN])
    if in_s > 0:
        in_s_f = _fmt(ctx, "in_s", in_s)
        x = f"{X0}+(W-{X0})*pow(1-clip((t-{start_f})/{in_s_f},0,1),{in_curve})" if X0 else f"W*pow(1-clip((t-{start_f})/{in_s_f},0,1),{in_curve})"
    else:
        x = f"{X0}" if X0 else "0"
    overlay = (
        f"overlay=x='{x}':y={Y0}:"
        f"enable='between(t,{start_f},{end_f})':"
        f"eof_action=pass:format=auto"
    )

    return FxOut(
        filters=[chain, overlay],
        # start/end ja vem multiplicados pelo speed do item (dominio pre), como no inline;
        # o -t do input usa a mesma duracao do trim (sem multiplicar por speed de novo).
        inputs=[["-ss", src_start_f, "-t", format(end - start + 0.3, ".3f"), "-i", asset_path.as_posix()]],
        out="[br]",
    )
