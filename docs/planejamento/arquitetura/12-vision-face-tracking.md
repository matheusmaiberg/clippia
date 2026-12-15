> Fonte original: `app/ARCHITECTURE.md` (seções "Factory `vision` e rastreamento de webcam (2026-12-04)", "Face tracking (`track/1`)" e "Face tracking e cameras[]"), movido em 2026-12-14 na Trilha B do PRD `docs/prds/scraper-campanhas/prd.md` (ver `../00_contexto/mapa-arquitetura.md`). Lar canônico a partir daqui; o monolito guarda só ponteiros.

## Factory `vision` e rastreamento de webcam (2026-12-04)

`app/factories/vision/` substitui a máscara de pele de `edit/camera.py` por detecção de rosto local:
MediaPipe BlazeFace **full-range** (`models/blaze_face_full_range.tflite`, ~1,06 MB, CPU, sem rede, sem mídia
gerada). O modelo só devolve coordenadas — dentro da regra da campanha (item 12 do `REGRAS.md`).

- `clippia faces --campaign <c> --clip C## [--step 0.5] [--write]`: amostra o VOD, filtra rostos pela
  `framing.webcam_roi`, suaviza o centro com mediana móvel de 3 e grava `cortes/C##/_fontes/faceboxes.json`
  (contrato `faceboxes/1`: `janelas` `[t0,t1,cx,cy]`, `amostras`, `avisos`). `--write` copia as janelas para
  `clip.json.cameras`. Janelas < 2 s são fundidas na anterior (transição, não mudança de enquadramento).
- `edit/camera.plan(..., face_detect=...)`: injeta o detector no lugar de `face_box`/`face_cx`. As receitas
  `gaming/split-uefn` e `gaming/split-uefn-emiru` ligam com `"face_detect": "mediapipe"`; sem essa chave o
  caminho da pele continua (compat). Offsets recalibrados nas duas receitas: o centro do rosto real não é o
  centro do bloco de pele. ROI da Emiru corrigida para `[0, 0.20, 0.25, 0.80]` (a antiga começava em 0,42 e
  cortava o rosto).
- **Desempenho do grafo:** com `zoom.amount == 0`, `_split_top` recorta na fonte (`W/scale × video_h/scale`)
  e escala só a janela. Antes o ffmpeg upscalava o frame inteiro 4× (1920×1080 → 7680×4320 ≈ 33 MP/frame)
  e jogava 97% fora no crop. Com zoom > 0 o filtro antigo segue byte a byte (goldens intactos). Validação no
  frame real: MSE 1,6 e sem deslocamento; 2 s de VOD: 1,85 s → 1,05 s (~1,8×). O gargalo restante do render
  (25 s → 8–53 min) ainda inclui `work_fps=60`, `vstack`, overlay HyperFrames e `loudnorm`.

## Face tracking (`track/1`)
`clippia track --clip C##` (factory `vision`, `vision/track.py`) detecta o nariz por frame (MediaPipe BlazeFace local), suaviza offline (Hampel -> buracos -> Gauss de fase zero -> vmax -> zona morta -> clamp), reinicia a cada corte de plano e simplifica (RDP) em chaves `[t, cx]` gravadas em `cortes/C##/_fontes/<receita>.track.json` (+ `.track.png`, `.track-sheet.jpg`). `t` = linha concatenada pré-speed, `cx` = px da fonte (mesmo referencial de `camera_exprs`).
Receita liga com `tracking.enabled` (hoje só `podcasts/simple-plus`); o render reaproveita o `track.json` se a `chave` (fonte + trechos + parâmetros) bater, senão recalcula. Desligar num clipe: `overrides: {"tracking": {"enabled": false}}`. Cache bruto das detecções em `<campanha>/.clippia/cache/track/`.
`graph.track_expr` compila as chaves numa árvore binária de `if(lt(t,..))` (o ffmpeg quebra com ~98 `if` encadeados); `camera_exprs` usa a mesma ideia quando há > 40 janelas×trechos. O filtro vai ao ffmpeg por arquivo (`-/filter_complex <rn>.filter.txt`). Ordem do grafo: o recorte (com tracking) vem antes de B-roll, marca d'água, legenda. PRD: `docs/prds/face-tracking-prd.md`.

## Face tracking e cameras[]
Nos blocos sem rosto (`origem=padrao`) ou com 2+ rostos (`origem=camera`), a trajetória usa o `cx` da janela de `cameras[]` (convertida para a linha concatenada por `track.cameras_to_pre`) e, sem janela, o `framing.default_cx`. `cameras` entra na `chave` do `track.json`. Bloco < `tracking.min_bloco_s` (0,5 s) colado na borda de um trecho gera AVISO `tracking_plano_relampago` (sobra de outro plano no corte).
