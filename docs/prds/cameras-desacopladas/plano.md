# Câmeras desacopladas — diagnóstico + plano (SUBAGENTE B, regime de hold)

Status: **diagnóstico e plano apenas. Nada implementado, nada renderizado/editado fora deste arquivo. Aguardando OK do usuário.**
Data: 2026-12-15 · Campanha de evidência: `guillaume-dulude` ep1 (`Cortes\podcast\guillaume-dulude\dr-guillaume-dulude\bruto\raw.mp4`, 1920×1080@25, 7056 s, só leitura) · Receita dos C01–C04: `podcasts/janela-elegante` (tracking ligado, `framing.default_cx=960`, **sem `webcam_roi`**).

---

## 1. Pipeline atual (mapa com arquivo:linha)

| Etapa | Onde | O que faz |
|---|---|---|
| Detecção por frame (tracking) | `app/factories/vision/face.py:43-59` `faces()`; `track.py:388-414` `detect_segment` | MediaPipe BlazeFace full-range local; ffmpeg reduz p/ **640×360** e roda **todos os frames** do trecho (25 fps); devolve score/box/nariz (kp[2]) em px da fonte. `MIN_SCORE=0.3` no motor (`face.py:16`), `min_score=0.5` nos params do track (`track.py:25-30`). |
| Detecção esparsa (faces/autocam) | `face.py:70-90` `detect_center`; `face.py:93-170` `track` | 1 frame a cada **0,5 s** via `camera.frame_rgb` (seek ffmpeg por amostra), **1 rosto só** por amostra: `prefer`=centro anterior (mais próximo) ou maior score×área (`face.py:85-89`). Mediana de 3, mudança só vira janela após 2 amostras ≥24 px (`face.py:148-157`), janelas <2 s fundidas (`face.py:159-168`). |
| Comando `faces` | `vision/cli.py:31-109` | Exige ROI: `--roi` ou `framing.webcam_roi`, senão `SystemExit` (`cli.py:64-66`) — elegante não tem ROI ⇒ comando manual do erro do autocam **falha igual** sem `--roi` explícito. Com `--write`, grava em `spec["cameras"]` (`cli.py:96-102`). |
| `autocam` (build/render) | `vision/autocam.py:30-69`; ganchos `edit/montar.py:189-198` e `edit/cli.py:179-195` | Se tracking ligado e `spec.cameras==[]` (e sem `--no-camera`), roda o `face.track` esparso sobre os trechos finais e **regrava o spec** com as janelas. Falha só se **nenhum** rosto em todas as amostras (`autocam.py:65-68`). ROI=self `None` aqui (`autocam.py:44`) — diferente do CLI. |
| `cameras_to_pre` + blocos | `track.py:225-240,243-321` | Converte `spec.cameras` [de,ate,cx] (tempo de origem) p/ linha concatenada. Por bloco (split por `scene_cuts` + saltos, `track.py:278`): detecção <50% ⇒ `padrao`; multirosto >30% dos frames (2+ rostos com largura ≥60% do maior, `track.py:150-159,282-289`) ⇒ `camera` — ambos usam cx da janela de `spec.cameras` ou `default_cx=960`. Avisos `tracking_sem_rosto/multirosto/plano_relampago` (`track.py:289,298-301`; relâmpago = bloco <0,5 s colado na borda do trecho). |
| Gate do render | `edit/render.py:1075-1081` | Soma duração dos blocos cujo aviso casa `... fica em cx=... (padrão)`; >1,5 s sem `overrides.tracking_sem_rosto_ok` ⇒ `SystemExit`. **Bloco com janela presente ("da câmera") nunca conta** — mesmo se a janela aponta a pessoa errada. O texto do erro diz "cameras.json" mas quem manda é `spec.cameras`. |
| `camera.plan` (legado) | `edit/camera.py:219-314`; chamado em `montar.py:158-169` | Sem `cameras.json` e sem ROI e com tracking ⇒ retorna `[]` em silêncio (`camera.py:237-240`). Com refs: classifica plano por thumb vs refs de `cameras.json` (`camera.py:95-105`, `load_refs:71-92`). `sem_janela_camera` no pré-voo é AVISO (`preflight.py:503-523`). |
| `cameras.json` da campanha | leitores: `camera.py` (refs/logo), `edit/helpers.py:161,192` (nomes/logo), `swarm/agentes/{speakers,pregate,visual_planner}.py`, `motion/cli.py:53-55`, `render.py:570-571` (photo-collage) | **Ninguém usa `cameras.json` p/ decidir cx do tracking**: ele só alimenta `camera.plan` (que com tracking+sem ROI é no-op) e checks de logo/narrador. Na guillaume o arquivo **não existe** (verificado). |
| Cache | `track.py:420-423,444-463` | Cache bruto de detecção por hash `(fonte path/tam/mtime, trechos exatos, detector, 640×360)` em `.clippia/cache/track/`; `track.json` invalida por chave com params+`spec.cameras`+`default_cx`. Mesmo plano em clipes diferentes = detecção refeita (hash é do trecho do clipe, não do episódio). |
| Framing | `track.py:440-442` | `janela_px = fonte_h × canvas_w/canvas_h`; fallback `default_cx` da receita (960 elegante). |

## 2. Medição (samples do ep1, só leitura, em temp — nada escrito em Cortes)

Método: `face.faces` sobre frames extraídos, passo 0,5 s, comparando 640×360 (como produção), 1280×720, 1920×1080, metades em tile e `min_score` 0,1/0,2/0,5; `scene_cuts` thr=0,08 (o do tracking); e `autocam.detectar_janelas` sem escrever.

**Estrutura do episódio (o fato central):** os planos alternam *close* de 1 pessoa (rosto ≈330–345 px na fonte, cx ≈1010–1150) e *wide* de 2 pessoas (rostos ≈130–144 px, cx ≈420–490 **e** ≈1440–1560). Quase todo trecho de clipe mistura os dois.

| Trecho | Shots (scene_cuts) | Detecção @640 (≥1 rosto / multi comparável) | Largura mediana do rosto (fonte) | Score mediano |
|---|---|---|---|---|
| Wide 2012–2018 (C01, cx manual 1530) | wide 2012–2014,9 + close 2014,9–2018 | 100% / 100% no wide, 0% no close | 136 px (wide), 339 px (close) | 0,80 |
| Wide 1640–1670 | wide 1640–1645,1 + close 1645,1–1670 | 100% / 100% e 0% | 130 / 339 px | 0,82 |
| C03 1483–1497 | close 1483–1487,6 + wide 1487,6–1497 | 100% / 0% e 100% | 336 / 138 px | 0,77 |
| Close 2986–3020 (C04) | close + **wide 2999,8–3006,1** + close | 100% / 20% multi no trecho inteiro (100% só no shot wide do meio) | 330–345 / 144 px | 0,82 |
| C02 108–162 | 9 shots alternando | 100% em todos; multi 100% nos 3 shots wide | 328–342 / 129–134 px | 0,82 |

- **Resolução/threshold não mudam nada:** 1280 e 1920 dão os mesmos 100% com mesmos cx (±3 px); tile em metades idem; baixar `min_score` p/ 0,1 idem (scores reais 0,73–0,89). Custo só de detecção @640: 0,008–0,04 s/frame; via autocam (ffmpeg seek por amostra): ≈0,29 s/amostra (34 s de trecho = 20,1 s → episódio inteiro esparso ≈ 55–70 min se ingênuo; batelada estilo `detect_segment` reduz muito).
- **cx detectado vs manual:** wide da direita detectado 1444–1464 vs manual C01 **1530** (Δ≈70–85 px; caixa-centro vs nariz/escolha de enquadramento — a janela 9:16/4:5 tem ~608–864 px de largura, então Δ80 não tira a pessoa, mas o manual **não** é reproduzível pelo detector); close C03: manual 1020 vs mediana detectada 1032 (Δ12, ótimo); close C04: manual 1150 único p/ janela longa vs detectado oscilando 964–1149 (o rosto anda; janela constante manual é compromisso, não medição).
- **O que o autocam gera hoje (sem escrever):** 2012,5–2018,3 → `[[2012.5–2014.9, cx=1459],[2014.9–2018.3, cx=1052]]` (acerto por sorte de score); 2986–3020 → 8 janelas, incluindo `3000–3008 cx=420` — **a pessoa da esquerda no shot wide, enquanto todos os closes do trecho são a pessoa da direita (~1050–1110)**; 1640–1670 → 7 janelas fragmentadas num único close (churn ≥24 px). Avisos: **zero** em todos — ele “sucede” mesmo quando troca de pessoa.
- Falsos positivos: **nenhum** observado nos samples (nunca >2 caixas, nunca caixa fora das 2 pessoas). Falsos negativos de “≥1 rosto”: **nenhum** nos samples.

## 3. Causas-raiz ranqueadas (com evidência)

1. **Ambiguidade de identidade no wide (causa nº 1, confirmada).** O detector acha as 2 pessoas 100% do tempo; o problema é *qual* cx usar. O track desiste p/ `spec.cameras`/`default_cx=960` (centro entre as duas, cx=960 não é nenhuma) e o autocam colapsa p/ 1 rosto por amostra via `prefer` (vizinho anterior; empate inicial ~500 px p/ cada lado de 960). Resultado: ou centro vazio, ou pessoa errada em silêncio — e o gate não vê o segundo caso (janela presente ⇒ `(padrão)` não aparece ⇒ não conta).
2. **Autocam `faces`-style é o detector errado p/ wide.** Ele foi desenhado p/ webcam 1 rosto (`face.detect_center`). Não tem scene-cuts (fronteira só após 2 amostras ⇒ erro de borda 0,5–1,5 s), funde shots <2 s, fragmenta close com threshold 24 px, e só falha se forem **zero** rostos no trecho inteiro — sucesso falso é o modo normal de falha. A avaliação crítica: o autocam **piorou** o estado em relação ao manual nomeado, porque troca “ERRO pedindo janela” por “janela errada aceita”.
3. **Cortes de câmera dentro do trecho + bordas.** `track.py` já fatia por `scene_cuts`, mas o autocam não; e trecho terminando 0,04 s dentro do plano seguinte gera bloco-relâmpago (`track.py:298`) — o remédio hoje é recuar a borda do trecho (manual). Sem plano de shots por episódio, cada clipe redescobre as fronteiras (e erra de um jeito).
4. **Sem artefato por episódio / sem reuso.** Detecção é por hash do trecho do clipe (`track.py:454`, `face.track` nem cache tem): N clipes no mesmo episódio re-detectam os mesmos shots, e cada spec carrega suas janelas à mão. `cameras.json` legado não resolve: ninguém o lê p/ tracking e ele é por campanha, não por episódio/shot.
5. **Inconsistências de CLI/ROI.** Elegante sem `webcam_roi`: `faces` exige `--roi` (`cli.py:66`), autocam passa `None`, `camera.plan` desliga em silêncio com tracking. O comando manual sugerido no erro do autocam falha do mesmo jeito. (Não é a causa dos C01–C04, mas quebra o caminho manual de emergência.)
6. **Refutadas nestes samples:** rosto pequeno demais a 640 (130 px fonte = 43 px @640 detecta a 0,75+), perfil, threshold 0,5 e upscale/tile (ganhos zero medidos). Podem existir em outros trechos do episódio (não medidos), mas **não** explicam C01–C03. Detector dedicato p/ wide via upscale está **fora** do MVP por evidência.

## 4. Plano de desacoplamento — câmera como artefato por episódio

Desenho: gerar **1× por episódio** um plano de shots reutilizável; spec/track consomem por referência; override humano pontual continua possível e vence; o gate continua barrando wide não resolvido (agora também identidade errada **conhecida**).

### 4.1 Artefato proposto `cameras-shots/1`
`<campanha>/cameras/<episode>.shots.json` (pasta `cameras` já existe como `Campaign.cameras`; artefato durável, não `.clippia/`):
```json
{"schema":"cameras-shots/1","episode":"ep1","fonte":".../raw.mp4","fonte_sha1/size/mtime":[...],
 "detector":"mediapipe-blaze-full","amostra_s":0.5,"gerado_em":"...",
 "shots":[{"t0":2012.0,"t1":2014.88,"tipo":"wide","rostos":[{"cx":459,"w":136},{"cx":1455,"w":132}],"n":5},
           {"t0":2014.88,"t1":2018.0,"tipo":"close","rostos":[{"cx":1056,"w":339}],"n":6}]}
```
Clusters de rosto por shot (mediana por posição; assentos de podcast são estáveis — esquerda ~450, direita ~1450). Sem rostos no shot ⇒ `rostos:[]` explícito (não inventa).

### 4.2 Resolução (ordem de precedência, do mais específico ao fallback)
1. `spec.cameras` explícita (legado/manual — compatibilidade total, §5);
2. **override por trecho no spec** (novo, mínimo: `cameras_override: [[de,ate,cx],...]` ou reutilizar `spec.cameras` quando autoral — a desenhar na F1);
3. `shots.json` + **falante do trecho**: cluster do falante quando houver rótulo por unidade (`swarm`/`episode_map` já tem `narrator` por unidade — `speakers.py`), identidade mapeada close↔wide por matching de thumb/cor do crop de rosto (mesma técnica de `camera.load_refs/classify`, sem IA) ou, na falta, cluster mais próximo do rosto do shot close adjacente;
4. fallback atual (`default_cx`) **com aviso `(padrão)`** ⇒ gate barra como hoje. Wide sem falante resolvido **nunca** vira janela silenciosa.

### 4.3 Fases (MVP mínimo viável)
- **F0 — gerador do plano (offline, sem tocar render):** novo `app/factories/vision/episode_cameras.py`: `scene_cuts` no episódio (batelada ffmpeg) + detecção batelada a 2 fps (reusar o pipe de `detect_segment`, não seek por frame) + clusterização por shot ⇒ `cameras-shots/1`. Comando novo `clippia cameras-plan --campaign guillaume-dulude --episode ep1` (dry-run default imprime resumo; escrita só com `--write`... desenho: comando dedicado já escreve o artefato, que é o produto dele). Custo-alvo medido no piloto de 1                                episódio (estimativa: 14 mil frames @2fps × ~0,015 s ≈ 3–4 min single-thread; validar).
- **F1 — consumo no track:** `track.py`: resolver novo `shots_to_pre(shots, segments, offsets, speaker_of)` ao lado de `cameras_to_pre` (manter a antiga p/ compat); bloco wide/close usa cx do cluster resolvido; avisos ganham fonte (`da câmera shots/ep1#2012.0`, `padrão`, `override`); `chave` do `track.json` inclui hash do `shots.json` (hoje já inclui `cams`). `montar.py:189` e `cli.py:179`: autocam antigo só roda se **não** houver `shots.json` do episódio (e com `--no-camera` intacto).
- **F2 — gate e pré-voo honestos:** `render.py:1077-1081`: contar também bloco wide cuja fonte seja `padrão` (já conta) **e** exigir que janela vinda de shots/autocam declare pessoa/fonte; texto do erro para de citar `cameras.json`. `preflight.py`: `sem_janela_camera` passa a checar cobertura do `shots.json` (trecho sem shot coberto = AVISO nomeado). `faces --roi` default full-frame `0,0,1,1` quando a receita não tem `webcam_roi` (fim da inconsistência §3.5) — ou erro com o `--roi` exato.
- **F3 — identidade falante↔cluster:** matching close↔wide por thumb do crop (reuso `camera.py`) + leitura de `narrator` por unidade quando existir; sem isso, wide sem override cai no fallback barrado (comportamento atual, mas nomeado). É a fase que fecha o “zero leitura manual de frames” p/ clipe novo; F0–F2 sozinhas já eliminam a redetecção por clipe e o autocam errado.

Fora do MVP (só se F0 medir diferente): detector dedicado/upscale p/ wide (evidência §2 diz desnecessário), embeddings de face, diarização nova.

### 4.4 Arquivos a tocar (proposta — nenhum tocado)
Novos: `app/factories/vision/episode_cameras.py`, schema `cameras-shots/1` (em `edit/schemas/` ou junto à factory vision, a decidir na F1). Alterações: `vision/track.py` (resolver+chave), `vision/autocam.py` (shim: virar consumidor do plano, manter `detectar_janelas` como fallback legado), `vision/cli.py` (comando novo + ROI default), `edit/montar.py:189`, `edit/cli.py:179`, `edit/render.py:1075-1081`, `edit/preflight.py:503-523`, `core/paths.py` (caminho do artefato por episódio), testes.

### 4.5 Compatibilidade com C01–C04 já renderizados
Total por construção: `spec.cameras` existente tem precedência máxima (§4.2.1) e a chave do `track.json` já inclui `cams` — spec antigo sem `shots.json` produz o mesmo `track.json`. Nenhuma migração dos specs C01–C04; re-render só muda se o usuário gerar `shots.json` **e** remover/limpar `spec.cameras`. O artefato é aditivo (arquivo novo em `cameras/<ep>.shots.json`, hoje inexistente na guillaume).

### 4.6 Testes de regressão (todos antes de render real)
- Unitários existentes que **não podem quebrar**: `test_track.py` (sem_rosto→cx da câmera vira cx do cluster resolvido quando há shots; sem shots continua `(padrão)`), `test_pipeline_automatico.py` (autocam/`--no-camera`), `test_preflight_camera.py`, `test_vision.py`, `test_parts.py::sem_janela_camera`.
- Novos: gerador com detector injetado (shots wide/close sintéticos, shot sem rosto `[]`, fronteira de corte ≤ amostra); `shots_to_pre` recorta trecho no meio do shot e emenda dois trechos; precedência override > shots > padrão; chave muda quando `shots.json` muda; gate barra wide sem falante resolvido >1,5 s e **não** barra wide resolvido com fonte nomeada; golden dos samples reais (2012–2018 e 2986–3020) em teste de leitura-only com vídeo sintético pequeno (não o ep1).
- Aceitação manual (sem render): `clippia cameras-plan` no ep1 só-leitura + relatório de cobertura dos trechos C01–C04 contra os cx manuais atuais.

### 4.7 Critérios de aceite mensuráveis
1. Nos 5 samples medidos: detecção ≥1 rosto ≥95% por shot (hoje 100%) e **zero** shot wide com janela única silenciosa sem fonte/pessoa declarada.
2. Fronteira de janela vs `scene_cut` real ≤0,5 s (passo da amostra) nos samples (hoje autocam erra 0,5–1,5 s).
3. Clipe novo em trecho já coberto pelo `shots.json`: **zero** leitura manual de frames e zero redetecção (1 geração/episódio); `track.json` reutiliza o plano.
4. Gate: wide não resolvido >1,5 s continua `SystemExit` (teste §4.6); wide resolvido errado-conhecido (pessoa trocada) aparece como fonte errada no aviso, nunca como sucesso mudo.
5. Custo de geração do plano do ep1 ≤10 min (piloto F0 mede; se estourar, batelada/2 fps é o ajuste, não upscale).

### 4.8 Riscos
- **Identidade close↔wide por thumb** pode falhar com zoom/luz — mitigação: é só F3; sem confiança, cai no barrado nomeado, nunca adivinha.
- **Assentos móveis** (participante novo no meio) quebram cluster por posição — clusters são por shot, não globais; matching é por shot adjacente.
- **Plano desatualizar** se o bruto for substituído: chave inclui size/mtime (mesmo regime do cache atual) e o comando regenera.
- Tocar `autocam` pode reabrir o beco do C01 (`faces/track` sem `saida.json`) — por isso F1 mantém o fallback legado e precedência do spec; nenhum caminho atual é removido.

## 5. O que foi feito / não feito nesta sessão
Feito: leitura do pipeline (§1), medição nos 5 trechos e sweeps (§2, scripts em `%TEMP%\opencode`, repo limpo), este plano. **Não feito (hold respeitado):** nenhum código, spec, receita ou artefato em Cortes; nenhum render/post/download; `autocam` avaliado criticamente mas não alterado.
Pendência: decisão do usuário sobre F0–F3 e sobre onde mora o schema do `cameras-shots/1` (proposta: junto à factory `vision`).
