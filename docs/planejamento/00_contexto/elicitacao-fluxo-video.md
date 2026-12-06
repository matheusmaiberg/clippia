# Elicitação: o fluxo de edição dos vídeos de @matheusgobb1 aplicado ao pipeline Double Coverage

Data: 2026-11-30 · Autor: subagente Opus (só planejamento; quem implementa é o agente principal) · Métodos: Red Team vs Blue Team, Pre-mortem (Hindsight), Stakeholder Round Table, Tree of Thoughts.

- **Artefato:** as duas referências em `referencias/` (`fluxo-claude-edicao-4-passos`, 60 s; `ia-editou-video-fitfolio`, 33 s), lidas pela transcrição, `analise.md` e as 4 contact sheets; e o pipeline atual (`app/`, receitas, pré-voo, `cuts/`, `avaliacao/publicados.csv`).
- **Objetivo:** aumentar a chance de um clipe do Double Coverage x Shannon Briggs passar de **10.000 views** (regra 8), transformando as lições em **componentes determinísticos e versionados** (receitas, contratos, comandos, pré-voo, métricas), não em memória de conversa.

---

## 1. Linha de base medida (antes de qualquer lição)

Medido nesta sessão com as MESMAS funções do `ref-analyze` (`factories/reference.py`: `scene_cuts`, `loudness`, `transcribe` small), saída só no scratchpad, nada gravado no projeto.

| clipe | s | cortes duros/min | mudanças suaves/min | palavras/min | pausas >= 350 ms | LUFS | 3 primeiros segundos | views (publicados.csv) |
|---|---|---|---|---|---|---|---|---|
| C01/standard-a | 29,6 | 2,0 | 18,3 | 338 | 1 | **-23,5** | "I was opening a gym in Brownsville, Brooklyn…" | 607 (versão postada) |
| C01/split-a | 29,6 | 6,1 | 10,1 | 338 | 1 | -23,5 | idem | 0 (título sensacionalista, layout split: A/B confundido) |
| C03/standard | 35,2 | 6,8 | 17,1 | 263 | 5 | **-23,6** | "I heard you took out like 10 huge dudes. Man," | 574 (versão v4, pré-receitas) |
| C22/split-video-a | 31,8 | 3,8 | 79,2 | 349 | 0 | -22,7 | "I was number fifth[y]. I'm sure you looked up to him…" | não postado |
| C22/split-video-b (HyperFrames) | 31,8 | 5,7 | 90,6 | 349 | 0 | -22,7 | idem | não postado |
| **Referências (mediana)** | 33–60 | 7,2 | 16,6 | 226 | 0–8 | **-18,7** | afirmação provocativa | — |

O que esses números dizem (verificado):
1. **Nossos clipes são 4 a 6 dB mais baixos** que as referências (-22,7 a -23,6 contra -17,6/-19,8 LUFS). Nenhuma receita normaliza loudness.
2. **Fala já é mais densa que a deles** (263–349 contra 213–239 palavras/min, efeito do 1,15x). "Fala densa" NÃO é algo que falta; o risco agora é o oposto (compreensão). Idiomas diferentes (pt x en): comparação só indicativa.
3. **"Mudanças suaves/min" não serve para os nossos clipes split-video:** 79–91/min é movimento da luta na metade de baixo, não troca de gráfico. A métrica por detecção de cena é inválida para layouts com vídeo em movimento; para os nossos clipes o ritmo visual tem que vir do **plano de render** (eventos conhecidos), não do ffmpeg.
4. **O melhor resultado até hoje é ~600 views** (2 clipes). Nenhum chegou a 10% da meta. Com n=4 posts e um A/B confundido (C01 mudou layout E título), não há dado para dizer o que move views.
5. O primeiro clipe com 607 views abre com setup ("I was opening a gym in Brownsville"), não com uma afirmação que provoca.

---

## 2. Lições dos vídeos (evidência × hipótese)

"Visto" = está na contact sheet (tempo absoluto do vídeo). "Medido" = `analise.json`. "Hipótese" = dedução minha, sem dado.

| # | Lição | Evidência | Status | Transfere para nós? |
|---|---|---|---|---|
| L1 | **Gancho < 3 s com afirmação que provoca** ("Eu não editei nenhum segundo desse vídeo"; "Todo mundo tá editando vídeo com o Claude, mas ninguém te ensina como") | Medido: fala começa em 0,0 s nos dois; texto dos 3 s em `analise.md` | Verificado (que eles fazem); efeito em views = hipótese | **Sim**: regra + métrica de gancho no pré-voo e no prompt do LLM |
| L2 | **Rótulos numerados na tela**: eyebrow pequeno na cor de acento + título branco ("01 configuração", "Passo 1 Referência", "O teste / Quem editou?", "Seu turno / Comente IA") | Visto: fluxo 0:10, 0:18, 0:48; fitfolio 0:02–0:06, 0:12–0:26, 0:32 | Verificado | **Sim, adaptado**: não temos "passos", mas temos **contexto** ("SHANNON BRIGGS / fought George Foreman") e **números da história** ("50 OF 51", "10 GUYS") |
| L3 | **Um gráfico por frase**: cada frase ganha um cartão que a ilustra literalmente (pasta "Editor de Vídeo" quando diz a pasta; hub com 4 ferramentas quando as cita; moldura "REC" quando diz "a única coisa que eu tô fazendo é gravar") | Visto: fluxo 0:12–0:16, 0:30–0:36; fitfolio 0:22 (REC), 0:18–0:20 (contador) | Verificado | **Sim**: é o que o nosso `split` tenta com fotos, mas sem foto (C14, C15) cai em foto genérica. Cartão de texto/número resolve sem asset e sem logo |
| L4 | **Troca visual a cada ~2–4 s** (fitfolio: mediana 2,04 s, 14,5 cortes duros/min; fluxo: quase sem corte duro, a variação vem dos gráficos) | Medido + visto | Verificado | **Sim**: meta de "intervalo máximo sem mudança visual", medida pelo plano de render |
| L5 | **Contador animado** (0 → 239 palavras/min; "57.769" usuários) | Visto: fitfolio 0:18 ("0") e 0:20 ("239"), 0:06 | Verificado | **Sim**: números ditos pelo convidado viram contador (já provado no `labs/hf-teste`: selo "NO. 50 / 51") |
| L6 | **Acento de cor único** (laranja/coral) sobre fundo quase preto, tipografia sem serifa fina, cartões de borda fina arredondada | Visto nas 4 sheets | Verificado (a cor exata é hipótese, ~#E8553D) | **Princípio sim, cor não**: usar o acento da NOSSA legenda (amarelo da receita). Não copiar a identidade deles |
| L7 | **Layout**: gráfico em cima, rosto embaixo; fitfolio alterna rosto em tela cheia (gancho, 0:08–0:10, 0:22, 0:28) com split | Visto | Verificado | Parcial: nosso split já é "conteúdo em cima, ilustração embaixo" (invertido). Alternar layout = esforço G, fica de fora agora |
| L8 | **Legenda 1 palavra por vez**, branca, fina, sem contorno, entre gráfico e rosto | Visto (todas as sheets); e o próprio "guia de estilo" mostrado na tela: "legenda 1 palavra por vez · fonte SF Pro fina · cortes a cada 2 s" (fluxo 0:48) | Verificado | Não agora: a nossa (Arial Black 96, 2 palavras, amarelo) foi aprovada pelo usuário. Só via A/B |
| L9 | **Guia de estilo é um objeto, não um texto**: a tela mostra chaves e valores ("legenda: 1 palavra por vez", "cortes: a cada 2 s") | Visto: fluxo 0:48 | Verificado | **Sim**: `docs/estilo/metas.json` consumido pelo scorecard e pelas receitas |
| L10 | **Storyboard antes do render, com comentário do usuário** ("deixa o gancho mais rápido" sobre a miniatura da cena 1) | Visto: fluxo 0:52–0:54; dito em 0:51 | Verificado | **Sim**: estender o `preflight.md` com linha do tempo visual + folha de miniaturas de rascunho |
| L11 | **Recapitulação no fim**: um quadro com os 4 passos lado a lado | Visto: fluxo 0:58 | Verificado | Hipótese de valor (loop/rewatch). Para clipe de 30 s de história, o payoff já fecha; fica de fora |
| L12 | **CTA que pede comentário com palavra-chave** ("Comente edit/IA que eu te mando"), com mock de DM | Visto + transcrição (fluxo 0:56, fitfolio 0:31) | Verificado (que fazem); efeito = hipótese (comentário pesa no algoritmo) | **Adaptado**: pergunta de opinião na descrição/comentário fixado. "Comente X que eu te mando" NÃO: não temos o que mandar e vira isca de engajamento (regra 10) |
| L13 | **Metalinguagem/prova**: "inclusive essa legenda que você tá lendo" + selo "construído com IA"; a prova é o próprio vídeo | Transcrição fitfolio 0:29; visto 0:06 | Verificado | **NÃO**: regra 11 proíbe vídeo gerado por IA; qualquer rótulo "AI" no clipe convida rejeição. Vira guarda: `menciona_ia` = ERRO |
| L14 | **Abertura com prova social** (parede de miniaturas de outros criadores "Everyone is editing with Claude") | Visto: fluxo 0:00 | Verificado | **NÃO**: material de terceiros com marcas |
| L15 | **Humano só grava; IA faz referência → análise → roteiro → edição** (lista de 5 passos com "IA"/"Você") | Visto: fitfolio 0:04 | Verificado | Já é o nosso modelo (humano aprova pré-voo e julgamento cego). Reforça: o humano decide em **um** ponto (storyboard), não em vários |
| L16 | Fala sem pausa longa (0 pausas >= 350 ms no fitfolio) | Medido | Verificado | Já temos (C22: 0 pausas). Manter como métrica, não como trabalho |

**Ressalva de gênero (importante):** as duas referências são tutoriais de tecnologia, em português, de um rosto falando para a câmera. Nós cortamos podcast esportivo de terceiros em inglês. As metas numéricas deles (226 palavras/min, 7,2 cortes/min, -18,7 LUFS) **não podem virar ERRO** nos nossos clipes; só AVISO até existirem 3 referências do nosso gênero (ver item 8 do plano).

---

## 3. Métodos aplicados

### 3.1 Red Team vs Blue Team (sobre a proposta "trazer o fluxo dos vídeos para o pipeline")

| Ataque (Red) | Defesa/ajuste (Blue) |
|---|---|
| R1. O gargalo das views não é edição: os 2 clipes que entregaram pararam em ~600 com edições diferentes; pode ser conta, horário, nicho (regras 4–5). Motion novo não muda isso. | B1. Aceito em parte. Por isso o plano começa por **medir e registrar** (scorecard + log de publicação) e por **gancho/escolha do momento**, que valem em qualquer conta. Motion pesado (HyperFrames) vai para o fim. |
| R2. As metas vêm de 2 vídeos em português de outro gênero; otimizar para elas é otimizar para o vídeo errado. | B2. Metas viram `metas.json` com `fonte` e `severidade`; tudo que vem dessas referências é AVISO. Rotina para 3–5 referências do nosso gênero (clip channels em inglês). |
| R3. "Mudanças visuais/min" via detecção de cena mede a luta se mexendo (C22: 79–91/min). Um scorecard com essa métrica premia ruído. | B3. Ritmo visual dos NOSSOS clipes sai do **plano de render** (troca de câmera, de foto/vídeo/cartão, texto de tela). Detecção de cena só para referências e como dado auxiliar por região (metade de cima). |
| R4. Cartões de texto e contadores feitos por código podem ser lidos pelo aprovador como "conteúdo gerado por IA" (regra 11). | B4. Cartão de texto com fonte e fundo sólido é gráfico de edição, como legenda; sem imagem gerada, sem voz, sem a palavra "AI". Guarda `menciona_ia` no pré-voo e no `.md`. Primeira vez: pedir ao usuário para confirmar com o suporte da Reach (pendência). |
| R5. CTA de comentário pode cair em "inflar engajamento" (regra 10). | B5. Só pergunta de opinião sobre o conteúdo, sem prêmio, sem "comente X que eu mando", sem pedir like/follow. Validação no contrato. |
| R6. Loudnorm muda o golden da `standard` e pode clipar a voz com o riser. | B6. Subir `version` da receita, golden novo de propósito, `TP <= -1,5 dBTP`; medir no scorecard. |
| R7. HyperFrames custa ~2m18 por 31,7 s (≈4,4x tempo real) e depende de Chrome sem tela; numa CPU de 4 núcleos isso trava o lote. | B7. ASS primeiro (cartão, contador, eyebrow cabem em ASS com `\p`, `\fad`, `\move`); HyperFrames só como motor opcional declarado na receita, depois que o A/B mostrar que o cartão ajuda. |
| R8. Gancho "provocativo" pode virar distorção do que o convidado disse (regra 9) e cold open fora de contexto. | B8. O gancho continua sendo fala literal (contrato `moments/1`: hook literal <= 3,5 s); a regra só **mede** se os 3 s têm sujeito + tensão; não reescreve fala. `ressalva_cortada` continua valendo. |

### 3.2 Pre-mortem (Hindsight): "é 15/12/2026, implementamos tudo e nenhum clipe passou de 1.000 views. Por quê?"
1. **"Se ao menos tivéssemos registrado o que mudou em cada post…"**: postamos 6 clipes com receitas, títulos e horários diferentes ao mesmo tempo; não dá para saber o que funcionou. → Log de publicação com versão da receita, scorecard e UMA variável por teste.
2. **"Se ao menos o gancho dissesse sobre quem é"**: os clipes abriam com "I was number 50" / "I was opening a gym"; o espectador frio não sabe quem é o Briggs (ele não é o Tyson). → Os 3 s precisam de sujeito (nome falado OU cartão "SHANNON BRIGGS / ex-campeão") + tensão.
3. **"Se ao menos o som estivesse no nível do feed"**: -23 LUFS num feed a ~-14; o dedo passa antes de a voz "chegar". (Hipótese de efeito; o déficit de 4–6 dB é medido.)
4. **"Gastamos a semana no HyperFrames"** e entregamos 1 clipe em vez de 6. Volume de posts também é alavanca. → Motion pesado por último; o caminho padrão continua barato.
5. **"O cartão da metade de baixo dizia 'AI EDITED'" / tinha um logo da UFC** → reprovado. → Guardas `menciona_ia` e lista de marcas em texto de tela.
6. **"Escolhemos o momento pela métrica, não pela história"**: o scorecard deu verde a um trecho morno. → Scorecard é condição necessária, não suficiente; o julgamento cego do usuário continua mandando (princípio 6 do ARCHITECTURE).

### 3.3 Stakeholder Round Table
| Persona | Quer | Conflita com |
|---|---|---|
| **Dono do projeto/clipper** | Mais clipes por dia, menos idas e vindas, saber por que um clipe deu 600 e outro 0 | Engenheiro (motion pesado) e Compliance (bloqueios) |
| **Espectador de Shorts** (EUA, esportes) | Entender em 1 s quem é e por que importa; som alto e claro; algo mudando na tela; payoff rápido | Fala a 338 palavras/min pode ser demais (hipótese); gancho com setup perde ele |
| **Compliance da campanha** | Marca d'água visível, só logo Double Coverage, inglês, sem IA, sem imagem negativa, `#DoubleCoverage`, link em 30 min | Cartões com nomes de marca (UFC, [patrocinador], HBO), CTA isca, rótulo "AI", fotos genéricas fora de contexto |
| **Engenheiro de pipeline** | Contratos validados, testes, determinismo, sem I/O em `graph.py`, render barato em CPU | Ideias que exigem Chrome/Node no caminho padrão; métricas que não dá para testar |

Síntese: **(a)** todos ganham com cartão de contexto nos 3 s (espectador entende, compliance valida texto, engenheiro faz em ASS, dono resolve clipes sem foto); **(b)** todos ganham com loudnorm e scorecard; **(c)** HyperFrames só agrada ao dono depois de provar valor: fica opcional; **(d)** o espectador e o compliance concordam em vetar metalinguagem de IA e isca de comentário.

### 3.4 Tree of Thoughts (onde cada ideia entra no pipeline)
Ramos: Descoberta (`moments`/prompt LLM) → Pré-voo (`preflight.py`) → Receita/render (`recipe.json`, `graph.py`, `captions.py`) → Post (`post.py`, `.md`) → Medição (scorecard, `publicados.csv`).

| Ideia | Descoberta | Pré-voo | Receita/render | Post | Medição | Melhor caminho |
|---|---|---|---|---|---|---|
| Gancho provocativo < 3 s | likely (prompt v2 pede hook com sujeito+tensão) | **sure** (regra determinística) | impossible (render não muda fala) | — | sure (feature do scorecard) | pré-voo + prompt + scorecard |
| Rótulo/cartão de contexto | — | sure (checar que existe e cita quem é) | **sure** (ASS) / likely (HF) | — | sure | receita via contrato `split_cards/1` |
| Um gráfico por frase | likely (LLM sugere cartões por frase) | sure (cartão sem `say`) | **sure** (ASS) | — | sure (intervalo visual pelo plano) | contrato + receita; LLM só sugere texto |
| Contador de número | sure (regex de numeral no roteiro) | sure | sure (ASS em passos) / sure (HF, provado) | — | — | ASS; HF opcional |
| Loudness | — | — | **sure** (`loudnorm`) | — | sure | receita |
| CTA de comentário | — | sure (validação) | impossible/indesejado (não temos voz) | **sure** | sure (registrar) | `.md` do post |
| Storyboard | — | **sure** (linha do tempo no `preflight.md`) | likely (rascunho 360p para miniaturas) | — | — | pré-voo + rascunho |
| Guia como dado | — | sure | likely (parâmetros de legenda) | — | **sure** | `metas.json` → scorecard primeiro, receitas depois |
| Alternar layout rosto/split | — | — | likely, esforço G (reescrever grafo) | — | — | fora agora |
| Legenda branca fina 1 palavra | — | — | sure (receita nova) | — | — | só como A/B futuro |

---

## 4. Problemas e oportunidades consolidados

| # | Problema / oportunidade | Evidência | V/H | Impacto | Esforço | Método |
|---|---|---|---|---|---|---|
| 1 | Não medimos nossos clipes contra meta nenhuma; o aprendizado fica na conversa | `ref-analyze` só roda em `referencias/`; números da seção 1 foram feitos à mão | V | Alto | M | Pre-mortem 1, Round Table |
| 2 | Loudness 4–6 dB abaixo das referências; nenhuma normalização | -22,7 a -23,6 LUFS medidos; receitas sem `loudnorm` | V (déficit) / H (efeito) | Alto | P | Red/Blue R6, Pre-mortem 3 |
| 3 | Gancho abre com setup, sem sujeito nem tensão | C01 "I was opening a gym…" (607 views); C22 "I was number 50" | V (texto) / H (efeito) | Alto | P | Pre-mortem 2, ToT |
| 4 | Metas vêm de 2 vídeos de outro gênero/idioma | `guia-de-estilo.md`: 2 refs pt, tutorial | V | Médio (risco de otimizar errado) | P | Red R2 |
| 5 | Métrica de mudança visual por cena é inválida para split-video | 79–91/min no C22 | V | Médio | P (usar plano) | Red R3 |
| 6 | Clipes sem famoso com foto ficam com foto genérica (relevância fraca) | `people.plan_photos` cai em `fallback_q`; não há fotos do Briggs nem de Japão/UFC em `assets/` | V | Alto (bloqueia candidatos bons: C14, C15) | M | ToT (cartões) |
| 7 | Sem CTA de comentário no post | `post.make_md` não tem pergunta | V | Médio (H) | P | Lição L12 |
| 8 | Risco de compliance novo: rótulo "AI", isca de comentário, marca em texto de tela | Regras 10, 11, 12; L13 | V (regras) | Alto (uma infração = banimento) | P | Red R4/R5, Pre-mortem 5 |
| 9 | Storyboard só textual; o usuário não vê a sequência visual antes do render | `preflight.md` do C22 lista falas e vídeos, sem linha do tempo visual nem miniaturas | V | Médio | P (texto) / M (miniaturas) | L10 |
| 10 | A/B confundido e log de publicação sem versão/score | `publicados.csv` C01 split: "muda layout E título" | V | Alto para aprender | P | Pre-mortem 1 |
| 11 | Fala a 263–349 palavras/min (1,15x) | Medido | V (número) / H (prejudica?) | Incerto | P (só medir) | Round Table (espectador) |
| 12 | HyperFrames caro no caminho padrão | 2m18 para 31,7 s em CPU (labs) | V | Baixo agora | G | Red R7 |

---

## 5. Plano 80/20 (ordem de execução)

Regra geral para todos os itens: comentários em português, funções puras testáveis, sem I/O em `graph.py`, escrita atômica (`factories.core.atomicio`), contratos com `schema` versionado, comando registrado em `factories/cli.py` + docstring, suíte inteira verde (`py -3.12 -I app/run.py test`), seção curta no `app/ARCHITECTURE.md`. Clipes já entregues não são sobrescritos: tudo sai em versão nova (`-c`, `-d`…).

### Item 1 · Scorecard do clipe (`clip-score`) — esforço **M** · impacto alto
- **Arquivos:** novo `app/editing/scorecard.py` (funções puras: `wpm`, `pauses`, `hook_features`, `visual_events`, `grade`); reaproveitar `factories/reference.py` (`probe`, `loudness`, `transcribe`) sem duplicar; `factories/cli.py` (comando `clip-score`); `app/tests/test_scorecard.py`.
- **Contrato:** `cuts/C##/_fontes/<receita>[-v].score.json`, `schema: "clipscore/1"`:
  `{clip, receita, versao, dur_s, first_word_s, wpm, pauses_ge_350ms, lufs_i, true_peak_db, hook_text_3s, hook_features: [...], visual_events: [{t, tipo}], visual_gap_max_s, visual_gap_median_s, metas: "metas.json sha1", resultado: [{metrica, valor, meta, status: ok|aviso|erro}]}`.
  Ritmo visual vem do **plano de render** (troca de câmera do `camera.py`, trocas de foto/vídeo/cartão do `clip.json`, entrada de texto de tela), nunca do `scene` do ffmpeg. Fala e LUFS vêm do **MP4 final** (o que o espectador ouve). Transcrição do MP4 final opcional (`--transcribe`); sem ela, palavras = alinhadas e mapeadas pela `Timeline` (zero custo).
- **Comando:** `py -3.12 -I -X utf8 app/run.py clip-score --clip C22 --recipe split-video --version a [--transcribe]`; com `--all` percorre `cuts/*/` e imprime tabela.
- **Também:** o `.md` do post ganha um bloco "Scorecard" (só leitura humana).
- **Aceitação (medível):** (1) em `C01/standard-a`, `C03/standard`, `C22/split-video-a` reproduz LUFS da seção 1 com tolerância ±0,5 LU e palavras/min ±8% (com `--transcribe`); (2) `visual_gap_max_s` do C22 split-video-a ≤ 4,2 s (trechos de 3–4 s listados no `preflight.md`); (3) testes unitários: `wpm` e `pauses` com palavras sintéticas, `hook_features` com 6 frases-exemplo, `visual_events` com timeline sintética; (4) roda em < 15 s por clipe sem `--transcribe`.

### Item 2 · Guia de estilo como dado (`metas.json`) — esforço **P** · impacto médio (destrava o 1)
- **Arquivos:** `factories/reference.py::style_guide` passa a gravar também `docs/estilo/metas.json`; overrides manuais em `docs/estilo/metas.campanha.json` (não regerado).
- **Contrato** `schema: "style-targets/1"`: `{fonte: {refs: [...], genero: "tutorial-pt" | "podcast-clip-en"}, metas: {first_word_s: {max: 0.3, sev: "erro"}, lufs_i: {alvo: -14, tol: 1.0, sev: "aviso"}, true_peak_db: {max: -1.0, sev: "erro"}, visual_gap_max_s: {max: 4.0, sev: "aviso"}, wpm: {min: 160, max: 330, sev: "aviso"}, pauses_ge_350ms: {max: 3, sev: "aviso"}, dur_s: {min: 20, max: 45, sev: "aviso"}, hook_features_min: {min: 1, sev: "aviso"}}}`. Regra: meta derivada de referência de outro gênero nunca passa de `aviso`.
- **Aceitação:** `ref-style` regenera `metas.json` sem tocar a seção qualitativa do guia; `clip-score` grava o sha1 do `metas.json` usado; teste: override da campanha vence a mediana.

### Item 3 · Loudness na receita — esforço **P** · impacto alto (déficit medido; efeito hipótese)
- **Arquivos:** `recipes/podcasts/{standard,split,split-video}/recipe.json` (chave nova `audio.loudnorm: {I: -14, TP: -1.5, LRA: 11}` + `version` +1); `editing/graph.py` (anexa `loudnorm` no fim da cadeia de áudio, parâmetros só da receita); se fizer 2 passadas, a medição fica em `render.py` (I/O) e entra no grafo como parâmetro (`measured_I`…). Golden da `standard` atualizado de propósito.
- **Aceitação:** render novo do C22 (`split-video-c`) com scorecard `lufs_i` em -14 ±1 e `true_peak_db` ≤ -1,0; teste golden novo; ouvir o início (riser + voz) e anotar se clipou.

### Item 4 · Gate do gancho (pré-voo + prompt) — esforço **P** · impacto alto
- **Arquivos:** `editing/preflight.py` (novo `hook_findings(script, overlay, registry)`), reaproveitando os candidatos H de `factories/moments/features.py`; `moments/prompts/moments_v1.md` → `moments_v2.md` (versão nova, a v1 fica) pedindo hook com **sujeito + tensão**.
- **Regras (determinísticas, nos 3 s finais do roteiro tocado):** `hook_features` = {número, nome de famoso do `_pessoas.json`, superlativo/extremo ("never", "hardest", "every time"), conflito/negação, citação direta ("she said, you're never…"), pergunta}. AVISO `gancho_fraco` se zero features ou se abre com marcador de setup (`^(so|and|i was|we kind of|then)\b`). AVISO `gancho_sem_sujeito` se nem a fala nem o texto de tela dizem quem é o assunto (nome do convidado/famoso).
- **Aceitação:** teste com os roteiros reais: C01 ("I was opening a gym in Brownsville") → `gancho_fraco`; C03 ("I heard you took out like 10 huge dudes") → passa (número + extremo); C22 ("I was number 50") → passa em feature (número) mas acusa `gancho_sem_sujeito` só se o texto de tela não nomear (tem "GEORGE FOREMAN" → passa). Nunca ERRO (sem dado de views para justificar bloqueio).

### Item 5 · CTA de comentário + guardas de compliance no post — esforço **P** · impacto médio (alto no risco)
- **Arquivos:** `editing/post.py` (bloco "Comentário fixado" e pergunta na descrição), `recipe.json` (`post.cta.enabled`), contrato do `clip.json` ganha `cta_question` (opcional); `editing/preflight.py` (guardas).
- **Validação:** `cta_question` em inglês ASCII, termina com "?", <= 90 caracteres, sem "comment X", "send you", "like", "follow", "giveaway". Guarda nova **ERRO `menciona_ia`** se título, overlay, cartões ou CTA contêm `\b(AI|A\.I\.|IA|generated|ChatGPT|Claude)\b`; **ERRO `marca_no_texto`** se texto de tela contém marca da lista (`[patrocinador], HBO, Budweiser, UFC, ...` em `docs/estilo/marcas_bloqueadas.json`; o nome pode ser FALADO, não escrito na tela). AVISO `sem_cta`.
- **Aceitação:** testes unitários das 3 guardas; `.md` gerado do C22 contém a pergunta, `#DoubleCoverage` e nenhum termo proibido.

### Item 6 · Storyboard antes do render — esforço **P** (texto) + **M** (miniaturas)
- **Arquivos:** `editing/preflight.py::to_markdown` ganha "Linha do tempo visual" (uma linha por evento: t, metade de cima = câmera/plano, metade de baixo = foto/vídeo/cartão, texto de tela, legenda do momento, sfx) e o resumo do scorecard previsto (itens 1–2, sem render). Opcional `--storyboard`: render de rascunho 360p `ultrafast` só para extrair 1 quadro por evento e montar `_fontes/<receita>[-v].storyboard.jpg` (mesma função de contact sheet do `reference.py`, parametrizada por tempos).
- **Aceitação:** `preflight.md` do C22 lista os 8 trechos da metade de baixo com tempos idênticos aos da seção "Vídeos da metade de baixo"; o rascunho custa < 25% do tempo do render final (medir e anotar).

### Item 7 · Cartões "um gráfico por frase" na metade de baixo (`split_cards/1`) — esforço **M** · impacto alto (libera momentos sem foto)
- **Arquivos:** nova receita `recipes/podcasts/split-cards/recipe.json` (autônoma, compartilha só `graph._split_top`, como a `split-video`); `editing/cards.py` (puro: cartões → eventos ASS com `\p` para o cartão arredondado, eyebrow na cor de acento da receita, título branco, `\fad` de entrada/saída, contador em passos de 1 frame); validação em `core/contracts.py` ou no próprio `cards.py`; achados em `preflight.py`.
- **Contrato (no clip.json):**
  ```
  "split_cards": {"items": [
    {"say": null, "kind": "card", "eyebrow": "SHANNON BRIGGS", "title": "EX-HEAVYWEIGHT CHAMP"},     # o 1º começa em 0 s e diz QUEM é
    {"say": "third, fourth and fifth time", "kind": "counter", "eyebrow": "TRIPS TO JAPAN", "from": 1, "to": 5},
    {"say": "you're never coming here again", "kind": "quote", "title": "\"NEVER WITHOUT ME.\"", "eyebrow": "HIS WIFE"}
  ]}
  ```
  Regras: inglês, eyebrow <= 18 e título <= 28 caracteres, sem japonês (`[぀-ヿ一-鿿]`), sem marca bloqueada, sem termo de IA; cada cartão 2–5 s (o próximo `say` encerra); 1º cartão em 0 s nomeia o assunto; citação só de fala literal que toca no clipe (busca no roteiro, como o `say`).
- **Pré-voo:** ERRO `card_say_nao_encontrado`, `card_citacao_inexistente`, `cards_sem_sujeito`; AVISO `card_curto`/`card_longo`.
- **Aceitação:** C14 (item 10) renderizado com `visual_gap_max_s` <= 4 s e mediana <= 3 s pelo scorecard; zero ERRO no pré-voo; quadros extraídos em 0,5 s e em cada troca de cartão conferidos (marca d'água visível, legenda não colide com o cartão, nada de logo); testes de validação e de geração de eventos ASS (sem render).
- **Fallback:** se o cartão em ASS ficar feio na conferência de quadros, o mesmo contrato alimenta o item 9 (HyperFrames) sem mudar o clip.json.

### Item 8 · Log de publicação que ensina + rotina de referências do nosso gênero — esforço **P**
- **Arquivos:** `avaliacao/publicados.csv` ganha colunas `receita_versao, score_json, hook_features, cta, hora_post, variavel_testada` (linhas antigas ficam em branco); `.claude/skills/estudo-de-referencia/SKILL.md` ganha checklist: 3–5 refs de **clip channels de podcast esportivo em inglês**, dedupe pelo `id` do `info.json` antes do download, gênero no `analise.json`.
- **Regra de teste:** um post = uma variável diferente do controle (layout OU título OU gancho, nunca dois). Ler views em D+1 e D+7.
- **Aceitação:** `clip-score --all` cruza com `publicados.csv` e imprime views ao lado do score; `ref-add` com URL de id já existente avisa e não baixa.

### Item 9 · HyperFrames como motor opcional da receita — esforço **G** · DEPOIS do A/B do item 7
- **Arquivos:** promover `labs/hf-teste/build_overlay.py` a `editing/overlay_hf.py`, chave `overlay: {engine: "ass" | "hyperframes", template: "..."}` na receita; render HF → WebM alpha → composição ffmpeg (`-c:v libvpx-vp9` antes do `-i` do overlay, como provado); se Chrome/npx falhar, cai no ASS com AVISO.
- **Gatilho para fazer:** o item 7 em ASS foi postado e o usuário julgou o visual fraco nos quadros, ou um A/B mostrou ganho. Custo medido hoje: ~4,4x tempo real (2m18 para 31,7 s).

### Item 10 · Teste com um NOVO corte do podcast (prova ponta a ponta)
**Candidato principal: C14 "Japão: a esposa nunca mais deixou ele ir sozinho"** (episódio 25:13–26:06 aprox.).
- Por quê: único momento ainda **não usado** em `cuts/` que tem **nota 2 do usuário** no julgamento cego (`runs/blind_20261130-010448`, C14, 25:36.6–26:06.5) **e** está no topo do LLM montado (`runs/20261130-025309_llm`, m002, 1513–1565 s, score 0,9, "WHAT HAPPENED IN JAPAN / WITH HIS WIFE THERE"). História de humor com escalada e payoff claro ("she never let me go back to Japan by myself"). Não tem famoso nomeado nem foto em `assets/` → hoje o `split` cairia em foto genérica de boxe: é **exatamente** o caso que o item 7 resolve.
- **Alternativa:** C15 + m006 "o empresário dele recusou comprar a UFC nos anos 90" (27:07–28:11, nota 2, score 0,5). Riscos maiores: "UFC" no texto de tela vira `marca_no_texto` (só pode ser falado), nomes que o Whisper pode ter errado ("Marowitz" = Meyrowitz), payoff de arrependimento (checar regra 9).
- **Descartados:** C05 (nota 2, mas é lista biográfica sem gancho), m001 Foreman power (o recorte cru levou 0 no cego como C16), C10 Lennox (nota 1, já há muito Foreman/Tyson nos clipes).

**Roteiro do teste (o agente principal executa, em ordem):**
1. `clip --id C14 --name "japan-wife-never-alone" --units ... --hook "..." --title "..." --preflight-only` com cold open candidato: a fala da esposa "you're never coming here again without me" (<= 3,5 s, literal) e depois setup (2 viagens sozinho → levou ela → as mulheres pediam ele) → payoff "never let me go back to Japan by myself". Ler como espectador frio (`/clip-preflight`): o "she" do cold open tem dono? (sem o cartão "HIS WIFE", NÃO tem → o cartão 1 resolve ou o setup tem que vir antes).
2. Conferir regra 9 e regra 13: nada em japonês na tela/legenda/título; o trecho "how the women were / can we please have him" é humor do convidado sobre ele mesmo, não imagem negativa; se o usuário achar que é, cortar essa frase.
3. Render em **duas versões** (mesmo título, mesmo gancho; variável única = metade de baixo): `split-a` (fotos automáticas, deve acusar `foto_generica`) e `split-cards-a` (item 7). Loudnorm (item 3) ligado nas duas.
4. `clip-score --clip C14 --all-versions` e extração de quadros (0,5 s, cada troca, último segundo).

**Critérios de sucesso medidos pelo scorecard (C14, split-cards-a):**
| métrica | meta | severidade |
|---|---|---|
| pré-voo | 0 ERRO; `gancho_fraco` e `gancho_sem_sujeito` ausentes | bloqueia |
| `first_word_s` | <= 0,3 s | bloqueia |
| `hook_features` (3 s) | >= 1 (citação direta + "never") | aviso |
| `visual_gap_max_s` / mediana | <= 4,0 s / <= 3,0 s | aviso |
| `lufs_i` / `true_peak_db` | -14 ±1 / <= -1,0 | aviso / bloqueia |
| `dur_s` | 25–45 s | aviso |
| `pauses_ge_350ms` | <= 3 | aviso |
| `wpm` | registrar (esperado ~260–340 a 1,15x); aviso se > 330 | aviso |
| `.md` | `#DoubleCoverage`, pergunta CTA válida (ex.: "Would you let your partner travel alone?"), 0 termo de IA/marca | bloqueia |
| quadros | marca d'água visível em todos; nenhum logo; cartão não cobre legenda | bloqueia (humano) |
| custo | tempo de render e tamanho do MP4 anotados no `.md` | registro |

**Critério de resultado (depois de postar, honesto):** 1 clipe não prova nada estatisticamente. Registrar em `publicados.csv` com `variavel_testada = "metade de baixo: cards"`. Sinal útil: D+7 >= 900 views (1,5x a mediana atual de ~590). Meta da campanha: 10.000.

---

## 6. O que ficou de fora (e por quê)
- **Legenda branca fina 1 palavra (L8):** a atual foi aprovada pelo usuário; trocar sem A/B é gosto, não evidência. Entra como receita de teste depois do item 8.
- **Alternar layout rosto em tela cheia ↔ split (L7):** reescreve o grafo (G) e o efeito é hipótese.
- **Recap no fim (L11):** clipe de história fecha no payoff; recap alonga.
- **Rótulo "gerado por IA", metalinguagem e "comente X que eu te mando" (L12/L13):** conflito direto com regras 10 e 11; viram guardas, não recurso.
- **Parede de miniaturas de prova social (L14):** material de terceiros com logos (regra 12).
- **Mudar a velocidade 1,15x:** a fala está acima das referências (medido), mas o efeito é hipótese e a `standard` a 1,15x foi aprovada. Só medir (item 1) e testar um dia como variável única. Observação: o `AGENTS.md` diz "sem áudio acelerado (atempo)" no contexto da transcrição; as receitas usam 1,15x no render. Vale o usuário confirmar que não há contradição.
- **Seleção automática de trechos de vídeo externo e HyperFrames no caminho padrão:** custo alto em CPU sem prova de ganho (item 9 tem gatilho explícito).

## 7. Pendências que exigem decisão do usuário
1. **Confirmar com o suporte da Reach** que cartões de texto/contadores feitos por código (sem imagem/voz geradas) não contam como "vídeo gerado por IA" (regra 11). Até lá, nenhum texto com "AI" e nada de metalinguagem.
2. **Alvo de loudness:** -14 LUFS (padrão de plataforma, hipótese) ou -16 (mais conservador). Muda o golden da `standard`.
3. **Escolher 3–5 vídeos de referência do nosso gênero** (clip channels de podcast esportivo em inglês) para substituir as metas do tutorial em português.
4. **C14 como teste:** aprovar o momento e se a fala "how the women were / can we please have him" fica (regra 9).
5. **Pergunta de CTA:** aceitar CTA de opinião no post (descrição/comentário fixado) e o tom.
6. Nada foi instalado nem apagado. Nenhum pacote novo é necessário para os itens 1–8 (ffmpeg, faster-whisper e numpy já existem); item 9 usa o HyperFrames via npx já liberado.

## 8. Ordem resumida e custo
| ordem | item | esforço | depende de |
|---|---|---|---|
| 1 | Scorecard `clip-score` | M | — |
| 2 | `metas.json` | P | 1 |
| 3 | Loudnorm nas receitas | P | (medir com 1) |
| 4 | Gate do gancho + prompt v2 | P | — |
| 5 | CTA + guardas `menciona_ia` / `marca_no_texto` | P | — |
| 6 | Storyboard (texto; miniaturas opcionais) | P/M | 1 |
| 7 | Receita `split-cards` (`split_cards/1`) | M | 5 |
| 8 | Log de publicação + refs do gênero | P | 1 |
| 10 | Teste C14 ponta a ponta | M | 1–7 |
| 9 | HyperFrames opcional | G | resultado do 10 |
