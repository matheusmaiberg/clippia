# Validação do PRD `timeline-remotion-prd.md` (v0.1)

**Revisor:** Opus, só leitura · **Data:** 2026-12-06 · **Escopo:** PRD contra o código real do Clippia (`app/`), `AGENTS.md`, `app/ARCHITECTURE.md`, skills instaladas e licença do Remotion.
**Legenda:** [V] verificado (arquivo:linha, comando ou fonte citada) · [H] hipótese/estimativa não medida.

---

## 0. Veredito (5 linhas)

1. **Não migrar o render para Remotion.** O PRD parte de premissas falsas: o sistema **não** usa Remotion hoje (usa HyperFrames) [V], e a "representação única e declarativa" **já existe**: `clip.json` (conteúdo) + `recipe.json` (formato), copiados por saída em `_fontes/` [V].
2. O problema real, **controle de camadas**, vem de uma coisa concreta: a ordem das camadas está fixada no código (`graph.py:3-4`, `build()` 195-309), não declarada em dados, e a validação dos JSON confere só a etiqueta `schema` [V].
3. **Recomendação mais barata:** (a) schema estrutural de verdade para `clip/1` e `recipe/1` (campo desconhecido = erro, caminho do campo no erro); (b) `layers[]` com `z` explícito na receita, que o `graph.py` ordena em vez de seguir a ordem fixa; (c) consertar o loudnorm de 2 passadas, que hoje **nunca roda** [V]. Custo: dias, não semanas.
4. **Híbrido só se surgir uma necessidade visual que o ASS e o HyperFrames não cubram:** Remotion (ou o próprio HyperFrames, que já está integrado) gera **só** a camada de overlay em WebM com alfa por cima do vídeo-base do FFmpeg. Áudio, cortes, crop/face tracking e loudnorm continuam no FFmpeg.
5. O render no Chromium custaria **~10–20x** o tempo atual por clipe, numa CPU de 4 núcleos sem GPU (o HyperFrames, que já roda aqui, mede 7x o tempo real só para o overlay) [V/H, ver §4].

---

## 1. O que já existe e o PRD ignora

| Capacidade do PRD | Já existe? | Evidência |
|---|---|---|
| Representação declarativa da edição | **Sim**, em dois níveis: receita = formato, clip.json = conteúdo | [V] `ARCHITECTURE.md:236` ("Receita = formato; clip.json = conteúdo"); `render.py:1-8`, `render.py:690-692` (grava `clip.json`, `<rn>.clip.json`, `<rn>.recipe.json`: "reprodutível mesmo se a receita mudar depois") |
| JSON como pivô | Sim, é decisão fixa | [V] `AGENTS.md:48` ("pivô é JSON próprio (EDL/CSV não são)") |
| Contratos versionados | Sim, mas **só a etiqueta** | [V] `core/schemas.py:7-21` (`recipe/1`, `clip/1`, `moments/1`, `track/1`…); `check_schema()` em `schemas.py:24-30` compara só `doc["schema"]`. `recipe.load` faz `deep_merge` sem validar (`recipe.py:14-24`): chave errada em `overrides` passa calada |
| Render determinístico/reprodutível | Sim, com teste golden | [V] `ARCHITECTURE.md:252` (filtro idêntico byte a byte; re-render com SSIM 1.0); `graph.py:1` ("Sem I/O: só texto, fácil de testar") |
| Probe de assets (RF2) | Parcial | [V] `render.probe_video` (`render.py:229`); `check_asset` checa licença/IA/logo no manifesto (`render.py:149`) |
| Transcrição por palavra (RF6) | **Sim, melhor que o PRD pede** | [V] `resolve.load_words` (`resolve.py:18-23`): alinhamento forçado (`<ep>.aligned.json`, ~20 ms) com fallback para o Whisper; legenda ASS por grupos de palavras (`captions.build_ass`, `render.py:653`) |
| IA com cache por hash (RF4) | **Sim** | [V] `core/llm_cache.py:1-30` (sha1 de modelo+prompt+entrada+parâmetros, em disco) |
| IA devolve momentos | Sim, e com regra **mais segura** que a do PRD | [V] `ARCHITECTURE.md:132` ("IDs, nunca segundos"); `contracts.validate_moments_doc` (`contracts.py:206`). O PRD pede "início, fim" em segundos, o que viola o princípio 2 |
| Erros antes do render (objetivo 4) | Sim, em boa parte | [V] pré-voo `preflight.py` com ERRO que bloqueia (`ARCHITECTURE.md:182-195`); erros duros no render: trechos sobrepostos na origem (`render.py:566-570`), B-roll fora do vídeo ou sobreposto (`render.py:528-542`), asset ausente (`render.py:589-619`) |
| Ducking + loudness (RF10, "fase 3") | **Já existe** | [V] sidechaincompress `graph.py:295-304`; loudnorm -14 LUFS em todas as receitas (`ARCHITECTURE.md:262`, `graph.py:305-308`) |
| Overlay animado/motion | Sim, HyperFrames → WebM com alfa | [V] `graph.py:248-252`; `advanced.py:287`, `motion/interludes.py:280` (`npx hyperframes@HF_VERSION render --format webm`) |
| Face tracking / crop animado | Em implementação, já no grafo | [V] `vision/track.py:1-6` (contrato `track/1`); `graph.track_expr` (`graph.py:23-41`), usado em `graph.py:207-208` |
| Componentes RemoCN | Geradores `.tsx` em Python **sem uso** | [V] `app/factories/edit/adapters/remocn/` (generator, registry, 9 componentes); nenhum import fora do próprio pacote (grep de `adapters.remocn`/`get_generator`) |
| Adapter das FFmpeg Skills | Existe, **fora do caminho de produção** | [V] `adapters/ffmpeg_skill.py`, usado só por `tests/parity_test_ffmpeg_skill.py`. Chama `"python3"` (`ffmpeg_skill.py:15`); no Windows isso pode cair no alias da Microsoft Store [H] |

### 1.1 Bug confirmado: loudnorm de 2 passadas nunca roda
[V] `render.py:49`: `["ffmpeg", "-hide_banner", "-vn"] + plan.inputs + [...]`. Como `plan.inputs` é `list[list[str]]` (`graph.py:19`), o `subprocess.run` recebe listas dentro da lista e dá `TypeError: expected str, bytes or os.PathLike object, not list` (reproduzido no Python 3.12). O `except Exception` (`render.py:60`) engole o erro: sai o aviso `ln_analysis_error` e todo render cai para 1 passada (`render.py:720-721`).
Mesmo achatando a lista, a análise continuaria quebrada [H forte, não executado]:
- `-vn` antes dos `-i` só vale para a 1ª entrada, e o filtro usa `[0:v]`;
- o grafo de análise ainda tem a cadeia de vídeo (`[v]` sem saída mapeada), o que dá erro de saída não conectada;
- o filtro vai inline na linha de comando, que estoura o limite de ~32 mil caracteres do Windows, justamente o motivo de `render.py:729` usar `-/filter_complex <arquivo>`.

Efeito prático: os clipes saem a -14,5 a -15,1 LUFS em vez de -14 (`ARCHITECTURE.md:271,287`) [V]. A correção cabe numa tarefa pequena e não depende de migração nenhuma.

### 1.2 Onde mora a dor de camadas [V]
- **Ordem fixa no código:** `bg → B-roll (176-192) → overlay HyperFrames (248-252) → marca d'água (253-257) → pops (266-274) → barra (275-279) → ASS: legenda+hook+cartões (280-287)`.
- O ASS é uma camada só, sempre por cima, e por isso precisou de remendo: `trim_cards` existe porque "Cartão ASS nunca fica por cima de interlúdio (o ASS vem depois do overlay)" (`render.py:388-389`). É exatamente o sintoma "z implícito".
- Restrições de combinação viram `SystemExit` no grafo: "B-roll em tela cheia só no layout standard" (`graph.py:243-244`).
- O face tracking **substitui** a câmera inteira, embora o comentário diga outra coisa: `if track: cx = track_expr(track)` (`graph.py:207-208`) descarta o `cameras[]`, mas o comentário afirma "cameras[] só vale onde não há trajetória". É inconsistência de documentação ou de comportamento, e é o tipo de coisa que um campo explícito resolveria.

### 1.3 Contradição do projeto (fora do PRD, mas relevante)
[V] `AGENTS.md:48` diz "Sem atempo", mas `graph.py:283` usa `atempo` quando `speed != 1`, e `recipes/podcasts/standard/recipe.json:12` tem `speed: 1.15`. Uma das duas precisa mudar.

---

## 2. Comparação campo a campo: `clip.json` + `recipe.json` × `timeline.json` do PRD

| Aspecto | Hoje (clip+recipe) | PRD (timeline.json) | Quem ganha |
|---|---|---|---|
| Unidade de tempo | Segundos float; trechos em tempo da **origem** (`segments`), extras em tempo do **vídeo final** (`broll.start/end`, `pops.at`), track em tempo pré-speed (`graph.py:24`) [V] | Frames inteiros na composição | Hoje, para áudio: emendas são encaixadas em vales de silêncio com ±120 ms de busca (`ARCHITECTURE.md:220`), e quantizar em 33 ms move o corte para dentro da fala. O PRD acerta em **um único referencial** documentado por campo. |
| Referencial | 3 referenciais misturados (origem, pré-speed, final), convertidos por `Timeline` (`timeline.py`) [V] | Um só (posição final) | PRD na ideia; o custo é reescrever toda a resolução por âncoras de fala (`say`) |
| Ordem de camadas | Implícita no código (§1.2) | `z` explícito, empate é erro | **PRD**. É o ganho real e cabe no sistema atual |
| Assets | Caminho com macros `{assets}`/`{identity}` ou absoluto (`resolve_extras`, `render.py:525`) [V] | Catálogo por ID | PRD (dedupe, probe uma vez, manifesto); ganho pequeno |
| Validação | Só a etiqueta `schema` + checagens espalhadas no render [V] | Schema estrutural, campo desconhecido é erro | **PRD**. Barato de trazer |
| Conteúdo × formato | Separados (receita reutilizável entre clipes) [V] | Tudo num arquivo | **Hoje**. O caso de uso 5 do PRD ("reaproveitar timeline como modelo") é exatamente o que a receita já faz |
| Âncoras semânticas | Gatilhos por frase dita (`say`), fotos e pops por fala, cartões por citação literal [V `ARCHITECTURE.md:247-249,269`] | Ausente: só `from/dur` | **Hoje**. Sem âncoras, mexer num corte desalinha tudo à mão |
| Speed | `recipe.speed` aplicado no fim, todas as camadas juntas (`graph.py:3-4`) [V] | Ausente | Hoje |
| Câmera/crop animado | `cameras[]` + `track` → expressões por frame | Ausente | Hoje |
| Pré-voo/compliance | Integrado (ERRO bloqueia) [V] | Ausente | Hoje |

Conclusão: o `timeline.json` do PRD tem **3 coisas** que faltam ao atual: `z` explícito, schema estrutural e referencial único. Perde **6**: âncoras por fala, separação receita/conteúdo, speed, crop animado, pré-voo e tempo sub-frame para os cortes de áudio. O caminho certo é levar as 3 para o formato atual, não trocar de formato.

---

## 3. Remotion / RemoCN / HyperFrames / FFmpeg Skills: o que está instalado

- **Remotion:** **não instalado** no projeto. Não há `package.json` no repositório nem `node_modules/remotion`, e `npm ls -g` não lista Remotion [V]. A skill `remocn` existe só globalmente (`~/.claude/skills/remocn/SKILL.md`) [V]. A frase do PRD "monta o resultado com FFmpeg e Remotion" está **errada**: o motor de motion é HyperFrames via `npx` [V `advanced.py:287`].
- **HyperFrames:** é o motor em uso, com versão fixa (`HF_VERSION`), sem telemetria, render WebM com alfa e `--workers` [V `advanced.py:7,287,304`; `ARCHITECTURE.md:284`]. Ele já entrega o que o PRD quer do Remotion para overlays: HTML/JS declarativo, animação por frame, preview.
- **ffmpeg-skill:** **kajisho5 v4.40.8** (`~/.claude/skills/ffmpeg-skill/package.json`) [V].
  - `render.py` com `project.json`: clips `in/out/speed`, `transition`, `captions`, `graphics`, `overlays`, `audio.duck` [V `render.py --help`]. **Não tem** `z` explícito, crop animado por chave, âncoras por fala nem pré-voo. Não consegue expressar o grafo atual (split, câmeras, tracking, interlúdios) [V pelo help; H quanto a extensões não documentadas].
  - `caption.py --transcribe` gera **SRT** (`--write-srt`) e usa os tempos por palavra só internamente, para o karaokê (`caption.py:63,1688`, `whisper_word_timings`). Não exporta JSON por palavra [V]. É irrelevante aqui, porque o projeto já tem alinhamento forçado (`resolve.py:18-23`).
- **Licença do Remotion:** grátis para "an individual", "a for-profit organization with up to 3 employees", sem fins lucrativos, ou em avaliação. Empresa com fins lucrativos acima de 3 funcionários precisa de Company License [V, `github.com/remotion-dev/remotion/blob/main/LICENSE.md`, consultado em 2026-12-06]. **Criador solo, uso comercial: permitido.** Risco [H]: se o trabalho for feito para uma agência/campanha (Reach) e virar operação com mais de 3 pessoas, reavaliar.

---

## 4. Tempo de render (ordem de grandeza)

- **Hoje:** ffmpeg puro, 15–25 s por clipe de ~27 s (dado do usuário); medidos 18 s (C23), 21 s (C14 standard-cards) e 54 s (C14 split-cards) [V `ARCHITECTURE.md:271,274,287`].
- **Âncora real de Chromium nesta máquina:** HyperFrames, só overlay transparente, 27,9 s / 838 quadros = **195 s de render (7x o tempo real)** + ~60 s de check [V `ARCHITECTURE.md:287`]. CPU de 4 núcleos sem GPU [V `ARCHITECTURE.md:138`].
- **Estimativa para Remotion compondo tudo** (vídeo-fonte 1080x1920 decodificado por frame via `OffthreadVideo` + legenda + overlays): **~3–8 min por clipe de 27 s**, ou seja **~10–20x o atual** [H, não medi; o custo do Chromium por frame com vídeo de fundo tende a ser igual ou maior que o do overlay transparente já medido]. Preview em baixa resolução reduz, mas não muda a ordem de grandeza.
- Não montei protótipo: instalar Remotion (~centenas de MB de dependências + Chrome Headless Shell) para confirmar uma diferença de uma ordem de grandeza não muda a decisão. Se o usuário quiser o número exato, o gate H0 em §8 faz isso no scratchpad.

---

## 5. Regras do projeto que o PRD viola ou ignora

| Regra | Violação no PRD | Evidência |
|---|---|---|
| Caminhos só em `settings/*.yaml`; saída só em `cortes/C##/<receita>.mp4` | `videos/projeto-x/{timeline.json, assets/, cache/, out/}` cria uma árvore paralela | [V] `AGENTS.md` §2-§3; `render.output_root` (`render.py:489`) |
| `bruto/` só leitura; estado interno em `.clippia/` | "Normalizar todo asset" escreveria cópias; só seria aceitável em `.clippia/cache` | [V] `AGENTS.md` §3 |
| IDs, nunca segundos, na saída da IA | RF4 pede "início, fim" | [V] `ARCHITECTURE.md:132`; `AGENTS.md` §6.3 |
| Pré-voo antes de render | Ausente no ciclo analisar→montar→validar→renderizar | [V] `AGENTS.md` §4 |
| Texto de tela em inglês, sem marca, sem IA, sem japonês | `"text": "Olha isso"` no exemplo; `validate` sem compliance | [V] `AGENTS.md` §1, §5; `compliance.py` |
| Sem vídeo/imagem/voz gerados por IA | Componentes React são código, então **não** violam (mesmo caso do HyperFrames). `@remotion/random` com seed é OK | [V] coerente com `advanced.py` (motion em código) |
| `-14 LUFS` em toda receita | PRD empurra loudness para a fase 3 | [V] `AGENTS.md` §5 |
| Swarm: rascunho da IA exige pré-voo + OK do usuário | Objetivo 3 ("IA gera o timeline inicial") sem gate humano | [V] `AGENTS.md` §4 |

---

## 6. Tabela por seção do PRD

| Seção | Parecer | Justificativa | Evidência |
|---|---|---|---|
| Contexto e problema | **Viável com ajustes** | A causa raiz ("não existe representação declarativa") está errada. Existe; o que falta é z explícito e validação estrutural | §1, §2 [V] |
| Objetivos 1–4 | Viável com ajustes | 1 e 4 já estão parcialmente atendidos; 2 é mais fácil de garantir com ffmpeg (golden byte a byte) do que com Chromium; 3 precisa do gate humano | [V] `ARCHITECTURE.md:252`, `AGENTS.md` §4 |
| Não-objetivos | Viável | "Fica Python" é coerente com o projeto | — |
| Casos de uso 1–5 | Viável, já atendidos | 1 = `find`/swarm; 2 = editar `clip.json` + `--preflight-only`; 3 = `clippia render`; 4: trocar a legenda não refaz análise (cache), mas re-renderiza o clipe todo (~20 s, aceitável); 5 = receita | [V] |
| Escopo do MVP (3 tracks) | **Não viável como menor escopo** | Três tracks são regressão: o atual tem layout, B-roll, overlay, marca, pops, barra, ASS, sfx, música e tracking. Um MVP Remotion com 3 tracks não substitui nenhuma receita em produção | `graph.py:195-309` [V] |
| Arquitetura: render Remotion | **Não viável** neste ambiente/volume | 10–20x mais lento [H], reescreve o grafo inteiro, joga fora goldens e paridade | §4 |
| Arquitetura: FFmpeg "só apoio" via Skills | Não viável | As Skills não expressam o grafo atual; o adapter nem roda em produção | §3 [V] |
| Unidade em frames | **Viável com ajustes** | Frames de 30 fps para camadas visuais, sim. Cortes de áudio e trechos de origem, não: precisam de segundos (fonte 23,976/24 fps, snap de silêncio sub-frame) | `ARCHITECTURE.md:220,282` [V] |
| Estrutura `videos/projeto-x/` | **Não viável** | Viola `settings/*.yaml` e `cortes/C##/` | §5 [V] |
| Integração RemoCN | Viável só no híbrido | Canvas padrão 1280x720, precisa testar em 1080x1920; os geradores Python já existem e não são usados | `adapters/remocn/` [V] |
| Integração FFmpeg Skills | Viável com ajustes | Útil para `check.py`/`loudness.py` como QA pós-render; não como motor | [V] v4.40.8 |
| Schema `timeline.json` | Viável com ajustes | Bom modelo para `z`, IDs e "campo desconhecido = erro"; falta `speed`, âncora `say`, crop/track, referencial explícito por campo | §2 |
| RF1 | **Viável, prioridade 1** | Trazer para `clip/1` e `recipe/1` | `schemas.py:24` [V] |
| RF2 | Viável, quase pronto | `probe_video` existe; falta checar `declarado × real` antes do grafo | `render.py:229` [V] |
| RF3 normalizar tudo | **Não viável como regra** | A fonte é live de horas (dezenas de GB ao normalizar [H]); o grafo já resolve fps por `fps=`. Normalizar só assets externos pequenos (B-roll, trilha) com VFR detectado | `graph.py:187,299` [V] |
| RF4 | Já existe | Com IDs, não segundos | `llm_cache.py` [V] |
| RF5 | Já existe | `segments_from_parts` / `clip --moment` | `ARCHITECTURE.md:177` [V] |
| RF6 | Já existe (melhor) | Alinhamento forçado ~20 ms | `resolve.py:18-23` [V] |
| RF7 | Não viável (ver arquitetura) | — | §4 |
| RF8 preview | Viável com ajustes | Não existe preview hoje (só `--dry`/`--preflight-only`) [V `edit/cli.py:290-297`]. Preview ffmpeg barato: `-preset ultrafast`, escala 540x960, sem loudnorm | [H] no ganho |
| RF9 migração | Viável, fase posterior | Já há `version` nas receitas | `recipe.json` `"version": 1` [V] |
| RF10 | Já existe | Ducking + loudnorm | `graph.py:295-308` [V]; 2 passadas quebradas (§1.1) |
| RNF determinismo | Viável **só no ffmpeg** | Chromium não é bit a bit entre versões/drivers; o aceite tem de usar SSIM ≥ limiar, não igualdade | [H] |
| Riscos 1–10 | Viável com ajustes | Faltam: lentidão do Chromium (tratada só como "preview"), sidechain inexistente no Remotion, quebra dos goldens, ordem de speed | §7 |
| Critérios de aceite | Viável com ajustes | "≤1 frame áudio×legenda" é bom e mensurável com `clip-score`; "frames equivalentes" precisa de métrica (SSIM ≥ 0,99) | `scorecard.py` [V] |

---

## 7. Requisitos ausentes, vagos ou contraditórios

1. **Frames × segundos com fps mista** [V]: a fonte é 23,976/24 fps e a saída 30 (`ARCHITECTURE.md:282`). O PRD não diz em que fps `trim` é contado (do asset ou da composição). A quantização em 33 ms quebra o snap acústico de ±120 ms com critério de vale de silêncio (`ARCHITECTURE.md:220-228`). **Ajuste:** segundos (float) para áudio e trechos de origem; frames só para eventos visuais na linha final.
2. **"Mesmo JSON = mesmo vídeo" com Chromium** [H]: fontes, rasterização e versão do Chrome variam. Precisa de versão fixa do navegador e aceite por SSIM, não por hash.
3. **Áudio/sidechain no Remotion** [H, conhecimento da API]: o Remotion só tem volume por clipe (inclusive por frame), sem sidechain nem loudnorm. Ducking teria de ser um envelope pré-calculado ou mix no FFmpeg depois. **Ajuste:** áudio sempre no FFmpeg; Remotion, se entrar, renderiza mudo.
4. **Speed global** ausente (a `standard` usa 1,15x) [V].
5. **Âncoras por fala** (`say`) ausentes: sem elas, mexer num trecho desalinha legenda, pop e foto à mão [V].
6. **Z-order com regras de não sobreposição**: o PRD diz "empate é erro", mas o caso real é semântico (cartão não pode cobrir interlúdio nem rosto, elemento não pode cobrir a marca d'água). Isso já está no pré-voo (`elemento_cobre_rosto`, `cobre_marca_dagua`, `ARCHITECTURE.md:285`) [V]. `z` explícito não substitui essas guardas.
7. **Legenda por palavra**: o PRD não define agrupamento (palavras por grupo, `max_chars`, destaque, `hold_after_s`), que já está na receita (`simple-plus/recipe.json` `captions`) [V].
8. **B-roll com recorte de rosto**: B-roll em tela cheia cobre o falante; o pré-voo de rosto vale para overlays, mas o PRD não trata cobertura de rosto nem a regra "imagem negativa do convidado" [V `AGENTS.md` §1].
9. **Transições** fora do MVP, mas o projeto já usa entrada deslizante + swoosh (`graph.py:188-190`, `render.py:532-539`) [V]: o MVP do PRD regrediria.
10. **Crop animado / face tracking** ausente do schema (§9).
11. **Multi-episódio**: `--episode` obrigatório com 2 lives (`AGENTS.md` §3) não aparece no PRD [V].
12. **Contradição interna do PRD:** "FFmpeg só apoio" + "evita filter_complex gigante" × "ducking e loudness com FFmpeg Skills", o que mantém o FFmpeg no caminho crítico do áudio de qualquer forma.

---

## 8. O MVP é o menor escopo? Não. MVPs propostos

### MVP-A (recomendado): sem Remotion, 3–5 dias [H]
1. **Consertar `_loudnorm_two_pass`**: achatar `plan.inputs`, gerar um filtro de análise só de áudio (cortar a cadeia de vídeo ou mapear `[v]` para `-f null`), passar o filtro por arquivo (`-/filter_complex`). Gate: log `loudnorm 2 passadas: filtro atualizado` e `clip-score` dando -14,0 ±0,3 LUFS em C14/C23.
2. **Schema estrutural** para `clip/1` e `recipe/1` (JSON Schema em `app/schemas/*.json`, validado com stdlib ou `jsonschema`): campo desconhecido = ERRO com caminho (`$.broll[2].end`), inclusive em `overrides`. Gate: todos os `_fontes/*.clip.json` e receitas existentes validam ou geram uma lista explícita de exceções; teste em `app/tests/`.
3. **`layers` com z explícito na receita**, por exemplo `"layers": [{"id":"bg","z":0},{"id":"broll","z":10},{"id":"overlay","z":20},{"id":"watermark","z":30},{"id":"pops","z":40},{"id":"bar","z":50},{"id":"ass","z":60}]`. O `graph.build` ordena as camadas por `z` (empate = erro). Sem `layers`, vale a ordem atual. Gate: goldens `standard` e `c14_split_cards` byte-idênticos sem `layers`; um teste com ordem invertida (ex.: marca acima do ASS) produz o filtro esperado.
4. **`clippia validate`/dump do plano**: imprime a pilha de camadas resolvida por janela de tempo (o que está visível em t, em que z), para depurar sem renderizar. Isso entrega o "prever e depurar" do PRD.
5. **Preview barato** (`--preview`: 540x960, `ultrafast`, sem loudnorm). Gate: ≤ 40% do tempo do render final [H].

### MVP-B (híbrido, só se o MVP-A não bastar)
Remotion **ou** HyperFrames (já integrado; preferir este para não manter dois motores Chromium) gera **só** overlay/legenda animada em WebM com alfa no tempo final a 30 fps. O FFmpeg segue com base, crop/tracking, B-roll, áudio, speed e loudnorm, pelo mesmo caminho do `overlay` atual (`graph.py:248-252`). Remotion só se aparecer um componente RemoCN sem equivalente no HyperFrames e que o usuário queira de fato.

### MVP do PRD (Remotion renderiza tudo): não recomendado
Custa reescrever o grafo, perde goldens, fica 10–20x mais lento [H] e não resolve nada que o MVP-A não resolva.

---

## 9. Face tracking × timeline.json/Remotion

- **Hoje** [V]: `track/1` → chaves `[t, cx]` → árvore binária de `if(lt(t,…))` com profundidade log2(n), para não estourar o limite de ~98 `if` do ffmpeg (`graph.py:23-41`). Já existe, é determinístico, tem cache e roda dentro do grafo sem custo de Chromium.
- **No Remotion**, o crop animado por frame seria trivial (`interpolate` sobre as chaves) e eliminaria a ginástica das expressões do ffmpeg. **Isso é argumento a favor do Remotion na ergonomia, mas não na decisão:** o problema das expressões já foi resolvido (árvore balanceada), e o custo de levar o vídeo-base ao Chromium é a parte cara (§4).
- **O PRD atrapalha** se for seguido agora: o schema dele não tem `track`/crop, e mudar o motor no meio da implementação do tracking invalida o PRD de face tracking (`docs/prds/face-tracking-prd.md` §4.1 escolheu o mecanismo ffmpeg).
- **O que ajuda:** a ideia de referencial único. As chaves do tracking estão em tempo pré-speed (`graph.py:24`), o B-roll em tempo final e os trechos em tempo de origem. O schema do MVP-A deve **documentar o referencial de cada campo** (`t_ref: "origem" | "pre" | "final"`).
- Observação [V]: com `track`, `cameras[]` é descartado por inteiro (`graph.py:207-208`), ao contrário do comentário. Decidir se o tracking vale só dentro das janelas sem câmera fixa ou em tudo, e alinhar comentário e código.

---

## 10. Respostas às 14 perguntas abertas

1. **Pydantic → JSON Schema ou Zod duplicado?** Sem Remotion, nenhum dos dois: JSON Schema como fonte única em arquivo (`app/schemas/clip-1.json`), validado no Python. Se o híbrido entrar, gerar os tipos TS a partir do mesmo JSON Schema (`json-schema-to-typescript`) em vez de manter Zod à mão [H]. Pydantic adiciona dependência a um núcleo que hoje é quase só stdlib [V `core/`].
2. **Remotion dá conta do volume?** Ordem de grandeza de 3–8 min por clipe de 27 s [H]. Falta saber do usuário quantos clipes por semana e quantas receitas por clipe (hoje se renderizam várias receitas do mesmo clipe: `render.py:4`).
3. **Local ou servidor?** Local (Windows 11, 4 núcleos, sem GPU) [V]. Servidor (Lambda) tem custo e leva assets licenciados para fora: **pergunta ao usuário** se isso é aceitável.
4. **Licença:** sim para criador solo ou empresa com até 3 funcionários [V LICENSE.md, 2026-12-06]. **Pergunta ao usuário:** o trabalho é faturado por uma empresa com mais de 3 pessoas?
5. **JSON da IA é confiável?** Já é validado: IDs de unidade, `validate_moments_doc`, `llm.ingest` descarta o malformado e conta [V `contracts.py:147-206`, `ARCHITECTURE.md:174`]. Manter IDs, nunca segundos.
6. **Só vertical?** Hoje todas as receitas são 1080x1920 [V `recipe.json` `canvas`]. **Pergunta ao usuário.**
7. **Normalizar todo asset?** Não. Só B-roll/trilha externos com VFR ou sample rate fora do padrão, em cache sob `.clippia/`. A fonte, nunca (horas de vídeo, disco [H]); o grafo já força `fps` [V].
8. **O que reaproveitar?** Tudo: `timeline.py`, `resolve.py`, `captions.py`, `graph.py`, `preflight.py`, `seams.py`, `sfx_bus.py`, `track.py`, `llm_cache.py`, motion/HyperFrames. Descartar: o adapter `ffmpeg_skill.py` como motor (deixar só para QA) e os geradores RemoCN sem uso, se o híbrido não vier.
9. **3 tracks é o menor escopo que resolve camadas?** Não (§8). O menor é `z` explícito + schema + dump de camadas no `graph.py`.
10. **Qual FFmpeg Skill?** kajisho5 `ffmpeg-skill` v4.40.8 [V].
11. **`project.json` expressa as camadas?** Não: sem z, sem crop por chave, sem âncora, sem split/interlúdio [V help]. Não unificar.
12. **RemoCN em 1080x1920?** Não testado; o padrão é 1280x720 (citado no próprio PRD). Só testar se o híbrido for aprovado, um componente por vez, com screenshot nos quadros-chave [H].
13. **`caption.py --transcribe` exporta tempo por palavra?** Não: exporta SRT; os tempos por palavra ficam internos para o karaokê [V `caption.py:63,1688`]. Irrelevante, porque `aligned.json` já tem isso.
14. **Quais componentes RemoCN no MVP?** Nenhum no MVP-A. No híbrido: no máximo 1 (por exemplo, legenda animada, se o ASS não alcançar o estilo desejado), validado com `remocn.dev/llms-components.txt` + teste de props + quadro de controle. **Pergunta ao usuário:** que efeito visual concreto hoje é impossível com ASS/HyperFrames?

---

## 11. Plano de fases com gates mensuráveis

| Fase | Entrega | Gate (mensurável) |
|---|---|---|
| **F0, conserto** | `_loudnorm_two_pass` funcional; resolver a contradição `atempo` × AGENTS; alinhar comentário e código do `track` × `cameras` | `clip-score` de C14 e C23: -14,0 ±0,3 LUFS, TP ≤ -1,0; goldens intactos fora da linha do loudnorm |
| **F1, schema** | JSON Schema de `clip/1`, `recipe/1`, `track/1`; `clippia validate --clip C##`; referencial (`origem/pre/final`) documentado por campo | 100% dos clip.json/recipes atuais validam ou ficam listados; 5 erros plantados (campo desconhecido, B-roll fora do vídeo, z duplicado, asset ausente, tipo errado) pegos no `validate`, não no render |
| **F2, camadas** | `recipe.layers[].z` + ordenação no `graph.py` + dump da pilha por tempo | Goldens byte-idênticos sem `layers`; teste com z invertido; o caso do `trim_cards` resolvido por z/guarda em vez de remendo |
| **F3, preview** | `--preview` barato | Preview ≤ 40% do tempo do render final em C14 |
| **H0, opcional (só com pedido do usuário)** | Protótipo **no scratchpad**: Remotion renderiza um overlay de legenda animada de 27 s em WebM com alfa, comparado ao HyperFrames | Tempo, tamanho e qualidade lado a lado. Só avança se Remotion ≤ 1,5x o HyperFrames **e** entregar um efeito que o usuário pediu e o HyperFrames não faz |
| **H1, opcional** | Overlay Remotion pela mesma porta de `overlay` em `graph.py:248-252` | Mesma base de tempo do HyperFrames (`ARCHITECTURE.md:282`); pré-voo `elemento_cobre_rosto`/`cobre_marca_dagua` passando |

Nada disso muda caminhos: saída continua em `cortes/C##/<receita>.mp4`, metadados em `_fontes/`, cache em `.clippia/`.

---

## 12. Perguntas que dependem do usuário

1. Qual problema de camada concreto aconteceu? (clipe, o que ficou por cima/por baixo de quê). Sem isso, o F2 é desenho às cegas.
2. Que efeito visual hoje é impossível com ASS + HyperFrames e motivou o Remotion?
3. Volume: clipes por semana e receitas por clipe. Qual tempo de render por clipe é aceitável?
4. O trabalho é faturado por empresa com mais de 3 pessoas (licença Remotion)?
5. Precisa de saída horizontal?
6. O render sai do PC local algum dia (servidor/nuvem)?
