# Ideia para o futuro — face tracking da webcam no tempo

Status: **registrada, não implementada**. Data: 2026-12-03.
Contexto: campanha `fortnite-creative` (Emiru / ExtraEmily), receita `gaming/split-uefn`.
Relacionado: `docs/planejamento/elicitacao-campanha-emiru.md` (P6) e o plano de câmera
discutido depois da primeira renderização do C01.

## Objetivo

Que as mudanças de posição/tamanho da **webcam** (o inset da streamer no canto do
frame) sejam detectadas automaticamente **antes** de montar o corte, e que o crop
da metade de cima acompanhe a webcam — sem depender de cadastro manual de `cx` nem
de o `scene_cuts` do ffmpeg enxergar a mudança.

## Estado atual (o que já existe)

- `camera.plan` (`app/factories/edit/camera.py`) divide o trecho por `scene_cuts`
  (`ffmpeg select='gt(scene,0.25)'`) e classifica cada tomada comparando um thumb
  do **frame inteiro** com as refs de `cameras/cameras.json`.
- O plano devolve **só `cx`**: `[[de, ate, cx], ...]`.
- O grafo usa apenas `cx` para o crop de cima e mantém `anchor_y_src`/escala fixos
  (`_split_top` em `app/factories/edit/graph.py`). Logo, só há deslocamento
  **horizontal**; não há noção de altura/tamanho da webcam.
- No `gaming/split-uefn`, `framing.default_cx = 1155` foi calibrado para o centro
  da **caixa** da webcam no frame de 1280 de largura (`canvas.source_w = 1280`,
  `layout.scale = 4.5`, `video_h = 858`).

## Por que o caminho atual não pega as mudanças

1. **A webcam ocupa pouca área do frame.** Uma mudança de altura/posição não gera
   `scene cut` em `thr=0.25`; então `camera.plan` nunca abre uma nova janela.
2. **Comparação de frame inteiro não serve num jogo.** O gameplay domina o RMSE e a
   cena do jogo muda o tempo todo — a classificação por refs falha (medido: distância
   ~69 para as duas refs, acima de `max_dist=40`).
3. **O rosto não é o centro da caixa.** O crop foi calibrado pelo centro da caixa da
   webcam, não pelo rosto. Usar o centro do rosto cru desloca o crop e corta a borda
   direita da webcam.

## Evidência medida (experimento, 2026-12-03)

Detecção de pele em YCbCr (regra clássica), frame reescalado para 320x180,
ROI normalizada do canto superior direito `[0.78, 0.0, 1.0, 0.62]`:

| amostra | rosto detectado (cx na origem, largura 1280) | observação |
|---|---|---|
| ref `extraemily.jpg` | `1124` | caixa do rosto `(1060,164)-(1176,388)` |
| `extraemily_corte.mp4` 441–475 s | `1110–1144` | janela do C01 |
| `extraemily_corte.mp4` 240–3600 s | `1103–1152` | estável, área ~640–700 px (baixa res.) |
| ref `emiru.jpg` | `None` | nenhum bloco de pele na ROI |

- `cameras.json` usa `cx = 1155` (centro da caixa). O rosto fica **~31 px à esquerda**
  do centro da caixa → `face_offset_x ≈ +31`.
- Amostrando `cy` do rosto no tempo (240→3600 s), ele anda ~100 px na vertical
  (cy ~241 → ~342), com altura do bloco ~210–250 px. **Não** confirmei ainda o
  "altura mudando ~3x" citado; esse número precisa ser medido no trecho exato.

## Proposta — webcam tracker no tempo

Pipeline determinístico, sem LLM e sem dependência nova (ffmpeg + numpy):

1. **Amostrar a ROI ao longo do trecho**, a cada ~0,5–1 s (não só nos `scene_cuts`).
2. Em cada amostra, achar o **maior bloco de pele** dentro da ROI
   (`skin_mask` + maior componente conexo). Se a área for pequena demais, marcar
   como "sem rosto" e não arriscar.
3. Converter o bloco para a **caixa da webcam** usando o offset calibrado da ref
   (`cx_caixa = cx_rosto + face_offset_x`; idealmente derivar o offset por câmera a
   partir da própria ref, não fixar no código).
4. **Emitir janelas** (`[t0, t1, x, y, w, h]`) quando a caixa deslocar além de um
   limiar (ex.: ≥24 px na horizontal ou ≥24 px na vertical) por pelo menos 2
   amostras seguidas (evita ruído de 1 frame).
5. Alimentar o `clip.json` com esse plano e o grafo recortar a metade de cima pela
   caixa da janela vigente.

### Contrato sugerido

- `clip.json` → `cameras` evolui de `[[de, ate, cx]]` para janelas com caixa
  completa. Para não quebrar o que existe, aceitar os dois formatos:
  - legado: `[de, ate, cx]` (só horizontal, comportamento atual);
  - novo: `{"de", "ate", "cx", "cy", "w", "h"}` ou `[de, ate, x, y, w, h]`.
- `graph._split_top` passa a usar a caixa da janela vigente no `t` (via `if(...)`
  aninhado, como já faz `cx_expr`), com fallback para `anchor_y_src`/escala da receita.

### Configuração na receita (opt-in, não afeta podcasts)

```json
"framing": {
  "default_cx": 1155,
  "anchor_y_src": 320,
  "src_h": 720,
  "webcam_roi": [0.78, 0.0, 1.0, 0.62],
  "face_offset_x": 31
}
```

`webcam_roi` ausente = comportamento atual (refs + `scene_cuts`).

## Mudanças de código necessárias (quando for implementar)

- `app/factories/edit/camera.py`: `skin_mask`, maior componente conexo (sem scipy,
  BFS em numpy puro), `face_box`, tracker `plan_boxes(...)`; `plan` aceita `roi` e
  `source_w` e mantém o caminho antigo quando `roi` é `None`.
- `app/factories/edit/graph.py`: `_split_top` lê a caixa da janela vigente (novo
  formato) e recorta x/y/w/h; manter `cx` legado funcionando.
- `app/factories/edit/cli.py` e `swarm/agentes/creator.py`: passar
  `recipe["framing"].get("webcam_roi")` / `canvas.source_w` para o `plan`.
- `app/factories/edit/recipes/gaming/split-uefn/recipe.json`: `webcam_roi` +
  `face_offset_x`.
- `preflight.py`: `camera_findings` aceitar o formato novo de janela.
- Testes: `skin_mask`/maior bloco com arrays sintéticos; tracker com fixture pequena;
  golden do filtro do grafo para os dois formatos de janela.

## Riscos e critérios

- **Falso positivo de pele no gameplay** (deserto, personagem): mitigar exigindo
  área mínima, formato plausível (bloco compacto) e estabilidade temporal; se não
  bater, cair no `default_cx` com AVISO (não erro).
- **Rosto fora da ROI** (webcam em outra posição): a ROI é por campanha; se a webcam
  muda de canto, a ROI precisa cobrir as posições possíveis (ou ser múltipla).
- **Custo**: 1 ffmpeg por amostra (~0,2 s) + BFS em ~57k px; para 60 s a 0,5 s são
  ~120 amostras — medir antes de ligar por padrão.
- **Sem IA gerada**: detecção de pele/rosto para LOCALIZAR não gera imagem; continua
  dentro da regra da campanha (que proíbe mídia gerada por IA).
- Regra dura: `raw/` só leitura; nada de cache fora de `.cache/`.

## Fora de escopo por agora

- Modelo real de face detection (OpenCV/ONNX): evita dependência nova; a heurística
  de pele foi suficiente na amostra medida.
- Seguir a webcam em tempo real dentro do render: o tracker roda antes e grava o
  plano no `clip.json` (determinístico e reproduzível).
- Reescrever o `camera.plan` dos podcasts: a flag é opt-in por receita.

## Passo intermediário já decidido (atalho)

Existe uma versão curta aprovada pelo usuário: **face→cx por shot** (detecta o rosto
no meio de cada tomada do `scene_cuts`, aplica o offset e usa só `cx`). Ela melhora o
enquadramento horizontal, mas **não** captura mudanças de altura/tamanho que não
geram corte de cena — que é justamente o que este documento propõe resolver depois.