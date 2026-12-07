# PRD — Face tracking (enquadramento 9:16 que segue o rosto)

**Arquivo:** `docs/prds/face-tracking-prd.md`  
**Status:** v0 e v1 implementados (verificado no código em 2026-12-06: `app/factories/vision/track.py` contrato `track/1`, comando `clippia track`, `edit/graph.py::track_expr`, `tracking` ligado só em `podcasts/simple/plus`, testes `test_track.py`/`test_graph_track.py`); v2 (reuso em split/standard, preset "calmo") pendente. Estado vigente: seção "Face tracking" de `app/ARCHITECTURE.md`.  
**Objetivo:** O recorte 9:16 tirado de uma fonte 16:9 acompanha o rosto (nariz) do falante quadro a quadro, sem tremer e sem enjoar, como no CapCut. Entra primeiro como opção `tracking.enabled` da receita lab `podcasts/simple-plus`; depois vira peça reutilizável pelas outras receitas (incluindo a metade de cima dos layouts split).

Legenda das marcações: **[V]** = *verificado* (evidência: arquivo:linha ou medição feita para este PRD); **[H]** = *hipótese* (precisa ser confirmada na implementação).

---

## 1. Problema, objetivo e não-objetivos

### 1.1 Problema
- Hoje o enquadramento é **por janela de câmera**, não por frame. `camera_exprs()` monta um `if(between(t,..))` aninhado por janela `[de, ate, cx(, cy)]` (`app/factories/edit/graph.py:23-37`) e o layout standard recorta com `crop=W:H:x='clip((cx)*iw/sw-W/2,0,iw-W)'` (`graph.py:176-177`). **[V]**
- As janelas vêm de `camera.plan` (scene detect + miniatura de referência, sem OpenCV — `app/factories/edit/camera.py:1`, `:193`) ou de `clippia faces` (MediaPipe BlazeFace amostrado a cada `--step` 0,5 s, mediana de 3 amostras, janela nova só com deslocamento ≥ 24 px, janelas < 2 s fundidas — `app/factories/vision/face.py:90-167`). Ou seja: o quadro **salta** de uma posição fixa para outra; ele não acompanha o movimento da cabeça. **[V]**
- No C01 (david-benavidez) o problema é pior: `clip.json.cameras` está **vazio** (`cortes/C01/_fontes/clip.json`), então o render usa `framing.default_cx = 960` fixo (`recipes/podcasts/simple-plus/recipe.json`). Medição: o nariz do David fica no **terço central do quadro em só 11,3 % dos frames**; distância mediana nariz↔centro = 137 px da fonte, máx. 295 px (o recorte tem 607,5 px de largura na fonte). **[V — medição §3.1]**
- O usuário só consegue esse efeito hoje no CapCut (fora do pipeline, sem reprodutibilidade). É o diferencial mais pedido.

### 1.2 Objetivo
1. Gerar, de forma **determinística e em cache**, uma trajetória `cx(t)` por frame a partir da detecção local de rosto (sem LLM, sem rede, sem gerar imagem).
2. Suavizar essa trajetória para que o movimento pareça operador de câmera, não tremor de detector.
3. Fazer o `graph.py` consumir a trajetória sem estourar limites do ffmpeg e sem custo de render relevante.
4. Ligar na `podcasts/simple-plus` via `tracking.enabled`; desligado = comportamento atual, byte a byte.

### 1.3 Não-objetivos da v1 (YAGNI explícito)
| Fora da v1 | Por quê | Quando |
|---|---|---|
| Seguir **quem fala** em plano aberto com 2+ pessoas (diarização + boca) | C01 tem 0 frames com 2 rostos; custo alto, ganho incerto | v2, se aparecer caso real |
| Tracking **vertical** (`cy`) no standard | Standard escala a fonte para altura cheia (1080→1920): não há folga vertical (`graph.py:176-177`, `y='(ih-H)/2'`) **[V]** | v2 só no split (`_split_top` tem `cy`, `graph.py:59-63`) |
| Zoom dinâmico / punch-in seguindo o rosto | Outra feature; muda tamanho da janela | depois |
| Layouts split / split-video / split-cards | Reuso; o contrato da v1 já serve, falta ligar `_split_top` | v2 |
| Reenquadrar B-roll | B-roll entra em tela cheia **depois** de `[bg]` (`graph.py:182-186`); não é afetado **[V]** | nunca |
| Modelos maiores (FaceMesh/FaceLandmarker, insightface) | BlazeFace já detectou 100 % no C01, inclusive com óculos escuros; FaceLandmarker exige baixar `.task` (rede); insightface não instalado **[V]** | só se a taxa cair em outra fonte |
| Fonte vertical (9:16 nativa) | Não há o que recortar na horizontal | nunca (desliga com AVISO) |
| UI de ajuste manual de trajetória | LosslessCut/CapCut não editam isso; o ajuste é por parâmetro | depois, se pedirem |

---

## 2. Requisitos

### 2.1 Funcionais
| ID | Requisito |
|---|---|
| RF1 | `tracking.enabled=true` na receita faz o render usar a trajetória por frame no lugar de `camera_exprs` para o `x` do layout standard. `false` (padrão das outras receitas) = filtro idêntico ao atual. |
| RF2 | A trajetória é calculada em **tempo de origem** e convertida para a linha concatenada pré-`speed` com `Timeline.to_pre` (`app/factories/edit/timeline.py:17-22`). O `crop` roda antes do `setpts=PTS/speed` (`graph.py:220-222`), então **`speed` não exige tratamento especial** **[V]**. |
| RF3 | **Troca de plano = corte seco do quadro.** A trajetória é dividida em *blocos* (troca de plano detectada OU emenda de trecho do clip.json); suavização, interpolação e limite de velocidade **reiniciam** em cada bloco. Nunca deslizar o quadro através de um corte. |
| RF4 | **Sem rosto**: buraco ≤ `max_buraco_s` (0,5 s) é interpolado linearmente entre vizinhos detectados; buraco maior usa o `cx` da janela de câmera existente (`clip.json.cameras`), e na falta dela `framing.default_cx`; gera AVISO com o intervalo. Bloco inteiro sem rosto = posição fixa (câmera/padrão), sem movimento. |
| RF5 | **Rosto parcial / óculos escuros / perfil / mão na frente**: detecção com `score < min_score` (0,5) vira buraco (RF4). Saltos isolados são removidos por filtro de outlier (Hampel) antes da suavização. |
| RF6 | **Mais de um rosto no quadro**: dentro do bloco segue **uma identidade** — a 1ª escolha é o rosto de maior `score × área` nos primeiros 0,5 s; depois, o mais próximo da posição anterior (mesma lógica de `prefer` em `face.py:82-84`). Se ≥ 2 rostos comparáveis (área ≥ 60 % do maior) em > 30 % do bloco, o bloco **não é rastreado**: usa o `cx` da câmera e gera AVISO `tracking_multirosto`. |
| RF7 | **Bordas**: `cx` é limitado a `[w/2, sw − w/2]` (w = largura da janela na fonte; 607,5 px em 1080p standard **[V]**). O `clip()` da expressão continua como guarda final. Se o alvo ficar colado na borda > 1 s, AVISO `tracking_borda`. |
| RF8 | Relação com `cameras[]`: com tracking ligado, `cameras` deixa de mandar no `x` mas continua sendo **fallback** (RF4/RF6) e continua valendo para o pré-voo de logo enquanto a v2 não mover o pré-voo para a trajetória. |
| RF9 | Saída da trajetória em `cortes/C##/_fontes/<receita>.track.json` (ao lado do `.filter.txt`/`.clip.json` da mesma saída); cache de detecções brutas em `.clippia/cache/track/`. Nenhuma flag muda esses caminhos (vêm de `settings/paths.yaml` e `settings/naming.yaml`). |
| RF10 | Comando de inspeção `clippia track --campaign <c> --clip C## [--recipe ...] [--episode ...]`: calcula/atualiza a trajetória e grava o gráfico e a contact sheet de validação (§6.3). O render calcula sozinho se a trajetória estiver ausente ou desatualizada (mesmo código, mesmo cache). |

### 2.2 Não-funcionais
| ID | Requisito | Alvo | Base |
|---|---|---|---|
| RNF1 | Jitter (velocidade do quadro, px **do vídeo final**/frame, por bloco) | p95 ≤ 8; máx ≤ 16 | medido 7,5 / 11,4 com a suavização recomendada **[V §3.1]** |
| RNF2 | Aceleração (px de saída/frame²) — o que dá sensação de "tranco" | p95 ≤ 1,5 | medido 0,72 **[V]** |
| RNF3 | Enquadramento: nariz dentro do terço central horizontal do quadro | ≥ 95 % dos frames com rosto | medido 100 % **[V]** |
| RNF4 | Custo de cálculo da trajetória (decodificar + detectar) | ≤ 0,5× a duração do clipe nesta máquina | medido 0,22× (5,9 s para 27,1 s) **[V]** |
| RNF5 | Sobrecusto de render com tracking vs. sem | ≤ +15 % | medido +5 a +12 % **[V §4.1]** |
| RNF6 | Determinismo | mesma fonte + trechos + parâmetros ⇒ `track.json` idêntico byte a byte | MediaPipe CPU/XNNPACK é determinístico na mesma máquina **[H]** — testar 2 execuções |
| RNF7 | Escrita | atômica (`core/atomicio.write_json`, `.tmp` + rename) | padrão do projeto **[V]** |
| RNF8 | Sem mídia gerada por IA | o modelo só devolve coordenadas | igual a `vision/factory.json` **[V]** |

---

## 3. Algoritmo de trajetória

### 3.1 Evidência medida no C01 (protótipo descartável, scratchpad)
Fonte `bruto/raw.mp4`: **1920×1080, VP9, 23,976 fps** **[V ffprobe]**. Trechos `[177.2-180.68] [169.05-177.2] [180.68-193.285] [201.67-204.53]` = 27,1 s, **654 frames, todos analisados** (sem amostragem).

**Planos.** Trocas detectadas com `ffmpeg select='gt(scene,0.08)'` em 168–205,5 s: **169,00 · 173,42 · 180,64 · 201,62 · 204,25 s** **[V]**. No clipe isso vira **5 planos distintos e 7 blocos** (plano × trecho):

| Bloco (ordem final) | Origem | Plano | Quem | Nariz x (px fonte) |
|---|---|---|---|---|
| 1 | 177,20–180,64 | David (3/4, óculos escuros) | David | 766–865 (junto com bloco 4) |
| 2 | 180,64–180,68 | David, outro enquadramento | **1 frame** (sobra do corte) | — |
| 3 | 169,05–173,42 | Mystic Zach (boné vermelho, frontal) | Zach | 969–1138 |
| 4 | 173,42–177,20 | David | David | 766–865 |
| 5 | 180,68–193,285 | David, enquadramento 2 | David | 665–860 (amplitude 195) |
| 6 | 201,67–204,25 | David | David | 707–830 |
| 7 | 204,25–204,53 | Zach | **0,28 s** no fim | 849–900 |

Achados colaterais (não são do tracking, mas o pré-voo deveria pegar): o trecho 1 termina **1 frame depois** de um corte de plano (flash de 40 ms) e o clipe termina com **0,28 s** de um plano novo. **[V]**

**Detecção BlazeFace full range** (o mesmo `.tflite` de `app/factories/vision/models/`, `min_detection_confidence=0.3`):

| Métrica | 640×360 | 320×180 |
|---|---|---|
| Frames com rosto | **654/654 (100 %)** em todos os planos | 100 % |
| Score mediano por plano | 0,77–0,90 (David de óculos escuros: 0,81–0,84) | 0,79–0,90 |
| Score mínimo | 0,41 (174,8 s: luva cobrindo o rosto) | 0,41 |
| Frames com 2+ rostos | 0 | 0 |
| Tempo do detector | **7,3 ms/frame** | 6,8 ms/frame |
| Tempo total (ffmpeg decode + detecção) | **5,9 s para 27,1 s** | 5,5 s |
| Largura do rosto | ~350 px (58 % da janela de 607,5 px) | ~348 px |

Conclusão **[V]**: óculos escuros não são problema para o BlazeFace nesta fonte; 320×180 já basta para rosto em plano médio (rosto grande); a decodificação domina, não o modelo.

**Ruído bruto do nariz.** Velocidade frame a frame (px de saída = px fonte × 1,778): mediana 4,6, **p95 25, máx. 141** **[V]**. Os maiores saltos têm duas causas, ambas conferidas no frame:
- 188,77 s: virada de cabeça (frontal → 3/4): o nariz anda 80 px num frame enquanto a cabeça quase não se desloca (a caixa anda 66). O ponto do nariz é **sensível a guinada (yaw)**. **[V — frames extraídos]**
- 174,97 s: luva sobre o rosto, score 0,41–0,51, pontos-chave instáveis (−68 px). **[V]**

**Comparação de suavizações** (todas reiniciando por bloco; métricas de saída):

| Estratégia | Vel. med / p95 / máx (px saída/frame) | Acel. p95 | Nariz no terço central | Erro nariz↔centro med/p95 (px fonte) |
|---|---|---|---|---|
| Fixo `cx=960` (C01 hoje) | 0 / 0 / 0 | 0 | **11,3 %** | 137 / 223 |
| Estático por bloco (mediana) | 0 / 0 / 0 | 0 | 97,7 % | 18 / 82 |
| Bruto (nariz) | 4,6 / 25,2 / 140,6 | 27,2 | 100 % | 0 / 0 |
| One-Euro causal (min_cutoff 0,3, β 0,004) | 2,2 / 16,0 / 60,1 | 6,6 | 100 % | 6 / 20 |
| Zona morta 40 px + vmax 6 px/frame (causal) | 0 / 10,7 / 10,7 | **6,2** (arranques bruscos) | 99,7 % | 25 / 45 |
| **Hampel + Gauss σ=0,33 s (fase zero)** | **1,7 / 7,5 / 11,4** | **0,72** | **100 %** | 7 / 30 |
| Hampel + Gauss σ=0,5 s | 1,5 / 4,9 / 6,4 | 0,40 | 100 % | 9 / 39 |
| Hampel + Gauss 0,33 s, alvo 50 % nariz + 50 % caixa | 1,6 / 7,1 / 10,6 | 0,66 | 100 % | 18 / 52 |

### 3.2 Detector — recomendação
| Opção | Prós | Contras | Veredito |
|---|---|---|---|
| **MediaPipe FaceDetector (BlazeFace full range)** — já no repo | modelo local versionado (`face.py:14`), 6 pontos-chave **incluindo a ponta do nariz** (índice 2), 7 ms/frame, 100 % no C01 com óculos escuros | ponto do nariz grosseiro e sensível a yaw | **Escolhido** |
| FaceMesh / FaceLandmarker (478 pontos) | nariz preciso | `mediapipe 1.3.0` instalado **não tem** `mp.solutions` (FaceMesh legado) **[V]**; FaceLandmarker exige baixar `face_landmarker.task` (rede); mais lento **[H]** | não na v1 |
| insightface / SCRFD via onnxruntime | robusto a perfil | não instalado; modelo extra | só se BlazeFace falhar em outra fonte |
| Máscara de pele (`camera.face_box`) | sem modelo | mede blob de pele, não rosto; ruim com mãos/braço | não |

Detecção em **todo frame da fonte**, decodificando a 640×360 (folga para rostos menores em planos abertos de outras fontes; custo quase igual ao de 320×180). Amostrar 1 a cada N frames é parâmetro (`amostra_fps`), mas o padrão é 0 = todos: o custo já é 0,22× e amostrar esconde viradas de cabeça.

**Alvo = ponta do nariz** (pedido explícito do usuário), com o yaw resolvido pela suavização (o salto de 80 px em 188,77 s some no Gauss). O alvo `misto` (nariz+caixa) só piorou o enquadramento (erro p95 52 vs 30) e fica como parâmetro, não como padrão.

### 3.3 Suavização — recomendação
O render é **offline**: temos o futuro da trajetória. Por isso o filtro certo é **não causal / fase zero** — o "lookahead" vem de graça, sem atraso. Filtros causais (One-Euro, EMA, Kalman) foram feitos para tempo real e pagam com atraso ou ultrapassagem; zona morta causal gera arranque brusco (acel. p95 6,2).

Pipeline por bloco, nesta ordem:
1. **Seleção de identidade** (RF6) e descarte de `score < 0,5`.
2. **Hampel** (janela ±3 frames, 3 desvios MAD): troca outliers pela mediana local (luva, falso positivo de 1 frame).
3. **Preencher buracos** (RF4): linear até 0,5 s; acima disso, fallback câmera/padrão.
4. **Gauss de fase zero** σ = **0,33 s** (≈ 8 frames a 24 fps), borda replicada (`edge`), sem atravessar o corte.
5. **Limite de velocidade** 4 px fonte/frame ≈ **96 px fonte/s** (≈ 7 px de saída/frame) — rede de segurança para saltos residuais.
6. **Zona morta** (histerese): padrão **0** (desligada); parâmetro para o modo "câmera calma" (pergunta em aberto §9).
7. **Clamp** às bordas (RF7).
8. **Simplificação Ramer–Douglas–Peucker** com ε = **2 px fonte**: a trajetória vira pontos-chave lineares por trechos. Medido: 654 frames → **72 chaves** (ε=2) ou 46 (ε=4); erro máx. ≤ ε **[V]**.

Parâmetros iniciais: `sigma_s 0.33`, `hampel {janela: 3, n: 3}`, `vmax_px_s 96`, `zona_morta_px 0`, `rdp_eps_px 2`, `min_score 0.5`, `max_buraco_s 0.5`. Kalman (velocidade constante + RTS smoother) daria resultado parecido ao Gauss com mais parâmetros para errar — YAGNI.

### 3.4 Quem seguir (política v1)
- Um plano = um falante dominante (o caso do C01 e da maioria dos podcasts com câmera por pessoa) → segue o rosto dominante do bloco.
- Plano aberto com 2+ rostos comparáveis → **não rastreia** (RF6): fica no `cx` da janela de câmera. Seguro e sem ping-pong; diarização fica para a v2.
- Troca de plano é detectada pela mesma técnica de `camera.scene_cuts` (`camera.py:153`, ffmpeg `scene`) — reaproveitar a função, com limiar 0,08 (no C01, 0,25 perdeu o corte de reenquadramento de 180,64 s) **[V]**. Salto do centro do rosto > 25 % da largura da fonte entre frames consecutivos também abre bloco novo (rede para cortes que o `scene` não pega) **[H]**.

---

## 4. Integração no render

### 4.1 Mecanismo ffmpeg — comparação
Bench real: trecho de 12,6 s do C01, `scale` para 3414×1920 + `crop 1080:1920` + libx264 veryfast crf 20 **[V]**:

| Mecanismo | Resultado medido | Prós | Contras | Veredito |
|---|---|---|---|---|
| `cx` constante (referência) | 4,2 s | — | não segue | base |
| **Expressão linear por trechos (chaves RDP)** em `crop x` | **4,4–4,7 s** (81 chaves, 3,7 KB) | zero arquivo extra; cabe no `graph.py` como string (igual a `camera_exprs`); testável sem ffmpeg; funciona no `_split_top` igual | `if()` aninhado em cadeia tem **limite de profundidade ~97** no ffmpeg 9.1 **[V — busca binária: 97 ok, 98 falha]** | **Escolhido, como árvore balanceada** |
| `if()` por frame (303 valores) | **falha**: `Missing ')' or too many args` | — | estoura o limite de aninhamento; O(n) por frame | descartado |
| `sendcmd=f=track.cmd` + `crop x` por comando | 4,4 s | crop aceita comando `x` (flag `T`) **[V]**; fiel por frame | 2ª fonte da verdade fora do filtro; caminho com `C:` precisa escape (o render roda com `cwd=_fontes`, `render.py:727`, então nome relativo funciona **[H]**); com mais de um `crop` no grafo exige nomear instâncias; difícil de testar | plano B |
| `zmq` | não medido | controle ao vivo | servidor/porta para um job offline; não determinístico | descartado |
| Pré-render do recorte em OpenCV/numpy | não medido | controle total (subpixel, rotação) | codifica duas vezes (perda + tempo), arquivo intermediário grande, sincronismo de áudio, foge do grafo único | descartado |
| `geq` / `lut` | não medido | — | por pixel: ordens de grandeza mais lento **[H]** | descartado |
| `overlay` de pontos | — | útil só para depurar | não recorta | só no debug (§6.3) |

**Recomendação:** chaves RDP → expressão linear por trechos compilada como **árvore binária balanceada de `if(lt(t,t_meio), esquerda, direita)`**: profundidade `ceil(log2 n)` (≈ 8 para 160 chaves de um clipe de 60 s; ≈ 10 para 1000), avaliação O(log n) por frame. Cortes de bloco viram dois pontos-chave no mesmo instante (`t` e `t+0,001`), ou seja, degrau seco.

Duas correções de infraestrutura vêm junto:
1. **Filtro por arquivo**: hoje o render passa o filtro inteiro como argumento (`render.py:716`, `"-filter_complex", filter_text`). No Windows a linha de comando tem limite de 32 767 caracteres (limite do `CreateProcess`) **[H de impacto]**; com trajetória longa + legendas + fotos isso pode estourar. Trocar para `-/filter_complex <rn>.filter.txt` — sintaxe testada e funcionando no ffmpeg 9.1 deste PC **[V — usada no bench]**. O arquivo já é gravado (`render.py:710`).
2. **Bug latente**: `camera_exprs` usa a mesma cadeia de `if()` (`graph.py:28-36`); com > ~95 janelas×trechos o render quebra. Passar a usar o mesmo compilador balanceado resolve os dois.

### 4.2 Contratos

**Receita** (`recipes/podcasts/simple-plus/recipe.json`, bloco novo; nas demais receitas o bloco ausente = desligado):
```json
"tracking": {
  "enabled": true,
  "detector": "mediapipe-blaze-full",
  "alvo": "nariz",
  "amostra_fps": 0,
  "min_score": 0.5,
  "max_buraco_s": 0.5,
  "outlier": {"janela": 3, "n": 3.0},
  "suavizacao": {"tipo": "gauss", "sigma_s": 0.33},
  "vmax_px_s": 96,
  "zona_morta_px": 0,
  "rdp_eps_px": 2.0,
  "corte_scene": 0.08,
  "multirosto": "camera"
}
```

**Spec (clip.json)**: nenhuma chave obrigatória. Desligar num clipe específico: `"tracking": {"enabled": false}` aplicado por cima da receita via `recipe.load(name, overrides)`/`deep_merge` (`app/factories/edit/recipe.py:14-25`) **[V a função; H o encanamento de overrides a partir do spec — conferir em `render.py`]**.

**Trajetória** `cortes/C##/_fontes/<receita>.track.json` (`schema: track/1`):
```json
{
  "schema": "track/1",
  "clip": "C01", "receita": "podcasts/simple-plus",
  "fonte": "bruto/raw.mp4", "fonte_id": "<tamanho>-<mtime>",
  "fps_fonte": 23.976, "janela_px": 607.5,
  "detector": "mediapipe-blaze-full", "modelo": "blaze_face_full_range.tflite",
  "params": { "...cópia de recipe.tracking..." },
  "chave": "<sha1 de fonte_id + segments + params + detector>",
  "blocos": [{"de": 177.2, "ate": 180.64, "origem": "rosto", "deteccao": 1.0, "score_med": 0.84}],
  "chaves": [[0.000, 812.4], [0.417, 815.0]],
  "metricas": {"deteccao": 1.0, "vel_p95_out": 7.5, "vel_max_out": 11.4, "acel_p95_out": 0.72, "terco_central": 1.0},
  "avisos": []
}
```
`chaves` = `[t na linha concatenada pré-speed, cx em px da fonte]` — o mesmo referencial de `camera_exprs` (`graph.py:31-34`), então o graph não converte nada. `origem` ∈ `rosto | camera | padrao`.

**Cache bruto** `.clippia/cache/track/<sha1>.json` (detecções por frame: `t, score, caixa, nariz`), chave = fonte + trecho + detector + resolução de amostragem. Mudar só a suavização **não** redetecta.

**Graph**: `build(..., track: list[list[float]] | None = None)`. Com `track`, o layout standard usa `cx = track_expr(track)` no lugar do `cx` de `camera_exprs`; o resto do grafo não muda. Nova função pura `track_expr(keys) -> str` (árvore balanceada). v2: `_split_top` recebe o mesmo `cx` (e um `cy` opcional).

**Comando**: `clippia track` na factory `vision` (já tem MediaPipe, modelo e o contrato `faceboxes/1`), não extensão do `clippia faces`: `faces` gera **janelas** para `cameras[]` (contrato diferente, continua útil para gaming/webcam).

---

## 5. Arquitetura / arquivos a tocar

| Arquivo | Mudança | Fase |
|---|---|---|
| `app/factories/vision/track.py` (novo) | detecção por frame com cache, blocos por corte, identidade, Hampel, buracos, Gauss, vmax, zona morta, clamp, RDP, métricas; funções puras separadas do I/O | v0 |
| `app/factories/vision/face.py` | expor os pontos-chave (nariz) em `faces()` (`face.py:43-56` hoje devolve só caixa) | v0 |
| `app/factories/vision/cli.py` | registrar `track` (`--clip`, `--recipe`, `--episode`; sem flag de diretório) | v0 |
| `app/factories/vision/factory.json` | `comandos += ["track"]`, `saidas += ["cortes/C##/_fontes/<receita>.track.json"]` | v0 |
| `app/factories/edit/camera.py` | reaproveitar `scene_cuts` (`:153`) com limiar parametrizável | v0 |
| `app/factories/edit/graph.py` | `track_expr()` (árvore balanceada); `camera_exprs` passa a usar o mesmo compilador; `build(..., track=)` no standard | v1 |
| `app/factories/edit/render.py` | se `recipe.tracking.enabled`: carrega/valida (`chave`) ou recalcula `<rn>.track.json`; passa `track` ao `graph.build` (`:673`); troca `-filter_complex` por `-/filter_complex` (`:716`); AVISOs do tracking em `warns` | v1 |
| `app/factories/edit/preflight.py` | `camera_findings` (`:384`) não acusa `sem_janela_camera` quando há tracking; AVISO para bloco < 0,2 s (flash de plano) | v1 |
| `app/factories/edit/recipes/podcasts/simple-plus/recipe.json` | bloco `tracking` (§4.2), `enabled: true` | v1 |
| `app/ARCHITECTURE.md` | contrato `track/1` e ordem do grafo | v1 |
| `app/tests/test_track.py`, `app/tests/test_graph_track.py` (novos) | §6 | v0/v1 |
| `app/factories/edit/graph.py::_split_top`, `preflight.py::crop_window/logo_findings` | tracking no split; pré-voo de logo sobre a trajetória (mín./máx. de `cx` por bloco) | v2 |

Obs.: `graph.py` e `render.py` têm mudanças **não commitadas** (B-roll/música da simple-plus) no momento deste PRD **[V git status]** — a v1 começa depois desse commit.

---

## 6. Testes e critérios de aceite

### 6.1 Unitários (sem MediaPipe, sem vídeo) — `clippia test`
| Teste | Entrada sintética | Aceite |
|---|---|---|
| suavização fase zero | senoide 0,5 Hz amplitude 100 px + ruído gaussiano σ 6 px | vel p95 ≤ 4,5 px fonte/frame; atraso de fase ≤ 1 frame (correlação cruzada) |
| outliers | mesma + 5 picos de ±80 px de 1 frame | nenhum pico sobrevive (> 15 px do sinal limpo) |
| reset no corte | degrau de 400 px num limite de bloco | a trajetória salta no frame do corte; nenhum frame intermediário |
| buracos | 0,3 s e 1,2 s sem detecção | 0,3 s interpolado; 1,2 s = `cx` da câmera + AVISO |
| multirosto | 2 identidades alternando | bloco marcado `origem=camera` + AVISO `tracking_multirosto` |
| bordas | alvo em x=100 | `cx` ≥ `janela/2` + AVISO `tracking_borda` |
| RDP | trajetória suave de 600 frames | erro máx. ≤ ε; nº de chaves < 25 % dos frames |
| determinismo | mesma entrada 2× | JSON idêntico |

### 6.2 Graph (texto, sem ffmpeg; mais 1 teste com ffmpeg)
- `track_expr` com 1, 2, 97, 98, 1000 chaves: profundidade de `if(` ≤ `ceil(log2 n)+1`; avaliada num avaliador Python mínimo (`if`, `lt`) nos tempos de amostra = `np.interp` ± 0,01 px.
- `build(..., track=None)` gera filtro **idêntico** ao atual (regressão contra `test_graph_split_top.py`/snapshots).
- `build(..., track=keys)` no standard: o `crop x` contém a árvore; o `cx` de câmeras não aparece.
- Integração ffmpeg (marcado lento): vídeo `lavfi` 1920×1080 com quadrado branco percorrendo uma trajetória conhecida → render com `track_expr` → posição do quadrado no frame de saída dentro de ± 2 px do centro em todos os frames.
- Limite de profundidade: teste que documenta a falha com 98 `if()` encadeados (sentinela, para saber se o ffmpeg mudar).

### 6.3 Validação visual (gerada por `clippia track`)
- `_fontes/<rn>.track.png`: gráfico `x(t)` bruto (pontos), suavizado (linha) e janela de recorte (faixa), linhas verticais nos cortes, cor por `origem`.
- `_fontes/<rn>.track-sheet.jpg`: contact sheet 1 frame/s **da fonte 16:9** com o retângulo do recorte, o nariz detectado e o rastro dos últimos 0,5 s desenhados (OpenCV) — mostra na hora se o quadro seguiu a pessoa certa.
- A/B no C01: `simple-plus` com tracking e sem tracking (via versões `clip-a`/`clip-b` que já existem em `_fontes/`), avaliação cega do usuário no celular.

### 6.4 Critérios de aceite (C01, v1)
1. `clippia track --campaign david-benavidez --clip C01` termina em ≤ 14 s e grava `track.json`, `.png` e `.jpg`.
2. Métricas do `track.json`: detecção ≥ 95 % por bloco com rosto; nariz no terço central ≥ 95 %; vel. p95 ≤ 8 e máx. ≤ 16 px de saída/frame; acel. p95 ≤ 1,5.
3. 7 blocos, com degrau seco em cada corte (conferido no `.png`).
4. Render da `simple-plus` com tracking: ≤ +15 % de tempo vs. sem tracking; `ffmpeg` sai 0; `clip-score` sem regressão.
5. Mesmo comando 2× ⇒ `track.json` idêntico.
6. `clippia test` verde; `track=None` não muda nenhum filtro existente.
7. Usuário prefere a versão com tracking no A/B (decisão final é dele).

---

## 7. Riscos e mitigação (pre-mortem + red team)

*"Três semanas depois, o tracking foi desligado. Por quê?"*

| # | Como falhou | Prob. | Mitigação |
|---|---|---|---|
| R1 | **Câmera "boiando"/enjoativa**: o quadro nunca para (vel. mediana 1,7 px/frame — sempre em leve deriva) | média | `zona_morta_px` como histerese + preset "calmo" em A/B; σ maior (0,5 s: p95 4,9); decisão do usuário (§9) |
| R2 | **Balança quando ele vira a cabeça** (nariz sensível a yaw; 80 px num frame em 188,77 s) **[V]** | alta sem filtro | Hampel + Gauss (medido: some); `alvo: misto` disponível |
| R3 | **Quadro desliza através do corte** e "nada" meio segundo no plano novo | alta se esquecer | reset por bloco (RF3) + teste de degrau (§6.1) |
| R4 | **Segue a pessoa errada** em plano aberto / pula entre dois rostos | baixa no C01 (0 frames multirosto), alta em outras fontes **[H]** | identidade por proximidade; multirosto ⇒ câmera fixa + AVISO; contact sheet com rastro |
| R5 | **Limite de 97 `if()`** quebra clipe longo **[V]** | certa com cadeia | árvore balanceada; teste-sentinela |
| R6 | **Linha de comando do Windows estoura** (32 767 chars) com filtro grande **[H]** | média | `-/filter_complex arquivo` (testado) |
| R7 | **Custo** em lote (10 clipes × 60 s ≈ 2–3 min de detecção) | baixa | cache bruto por trecho; detecção a 640×360; reuso entre receitas |
| R8 | **Fonte com zoom/punch-in do host** (edited.mp4): rosto muda de tamanho dentro do plano; scene detect não corta zoom gradual | média | janela tem tamanho fixo (só `x` muda) — ok; Gauss absorve; AVISO se largura do rosto variar > 50 % no bloco **[H]** |
| R9 | **Fonte vertical**: não há o que seguir | — | tracking desliga com AVISO (como o render já barra split vertical, `render.py:667-672` **[V]**) |
| R10 | **Rosto colado na borda**: o recorte bate no `clip()` e o rosto fica descentrado | baixa (C01: cx sempre entre 665 e 1138, limites 304–1616 **[V]**) | AVISO `tracking_borda`; nada de "zoom para compensar" na v1 |
| R11 | **Pré-voo de logo mente**: `logo_findings` usa `cx` das câmeras (`preflight.py:167-175`) e o tracking mostra outra área | média | v1: AVISO "logo não verificado sob tracking"; v2: checar mín./máx. de `cx` por bloco |
| R12 | **Determinismo quebra** entre máquinas/versões do MediaPipe | baixa | `modelo` e versão no `track.json`; cache invalida por `chave` |
| R13 | **Flash de 1 frame / sobra de 0,28 s** (achado no C01) parece erro do tracking | certa no C01 **[V]** | AVISO de bloco < 0,2 s no pré-voo; é corte, não tracking |

Blue team (por que vale): no C01 o ganho é grande e barato — de 11 % para 100 % do nariz no terço central, +5–12 % de render, 6 s de cálculo. Mesmo o "estático por bloco" (97,7 %) já resolveria quase tudo do C01; o tracking é o que dá o efeito "câmera viva" do CapCut que o usuário pediu.

---

## 8. Plano de fases (80/20)

| Fase | Entrega verificável | Esforço | Arquivos |
|---|---|---|---|
| **v0 — trajetória + gráfico** | `clippia track` no C01 grava `track.json` + `.png` + contact sheet; métricas do §6.4 item 2 atendidas; testes do §6.1 verdes. Nada no render. | **M** | `vision/track.py`, `vision/face.py`, `vision/cli.py`, `vision/factory.json`, `edit/camera.py`, `tests/test_track.py` |
| **v1 — simple-plus** | `simple-plus` com `tracking.enabled` renderiza o C01 com o quadro seguindo o rosto; A/B com/sem; `-/filter_complex`; `camera_exprs` sem limite de 97; critérios §6.4 completos; pré-voo ciente do tracking. | **M** | `edit/graph.py`, `edit/render.py`, `edit/preflight.py`, `recipes/podcasts/simple-plus/recipe.json`, `tests/test_graph_track.py`, `app/ARCHITECTURE.md` |
| **v2 — reuso** | tracking em `_split_top` (x e y) para split/split-video/split-cards; ligar em `standard`/`simple`; pré-voo de logo sobre a trajetória; preset "calmo"; (opcional) falante ativo via diarização em plano aberto. | **G** | `edit/graph.py::_split_top`, `edit/preflight.py`, receitas, `vision/track.py` |

Ordem de ataque dentro da v0: funções puras + testes sintéticos primeiro (barato, pega R2/R3/R5), depois o I/O de vídeo.

---

## 9. Perguntas em aberto (decisão do usuário)

1. **Estilo de movimento**: "segue sempre" (Gauss 0,33 s — o quadro está quase sempre andando um pouco) ou "câmera calma" (segura parada e só desliza quando o rosto sai de uma zona morta)? Qual dos dois é o efeito do CapCut que você usa? Proposta: v1 entrega os dois no C01 em A/B.
2. **Alvo**: nariz literal (mais vivo, reage a virada de cabeça) ou centro do rosto (mais estável)? O padrão proposto é o nariz suavizado.
3. **Plano aberto com 2+ pessoas**: congelar no `cx` da câmera (seguro, v1) ou vale investir na v2 em seguir quem fala?
4. **Render calcula a trajetória sozinho** quando ela falta (recomendado, com cache) ou exige rodar `clippia track` antes e revisar a contact sheet?
