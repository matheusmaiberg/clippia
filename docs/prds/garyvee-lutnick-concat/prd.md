# PRD — GaryVee × Howard Lutnick: 3 clips verticais no Concat (ep5)

**Arquivo:** `docs/prds/garyvee-lutnick-concat/prd.md`
**Status:** proposto, aguardando OK do usuário para editar o Concat
**Data:** 2026-12-23
**Documentos irmãos:** nenhum (`plano-implementacao.md`/`gates.md` ficam para depois do OK)
**Relação com PRDs anteriores:** continua a discussão Gemini (conversa `dc5779776252104e`, 44 momentos do ep5) e o swarm v4 (`moments.md`); não substitui `docs/prds/_template/prd.md`, só segue o cabeçalho dele.
**Escopo desta entrega:** só este PRD. Não altera o projeto Concat, não roda `tick`/`collect`, não baixa episódio novo. **[V]**

Legenda: **[V]** verificado no repositório/arquivos · **[H]** hipótese ou decisão a confirmar. Selos de revisão: `[Gemini-R1]` = correção da revisão crítica do Gemini à v2; `[Gemini-R2]` = apontamento novo após leitura do `moments.md` completo.

---

## 1. Problema

O projeto Concat `GaryVee Lutnick 001` foi montado a partir do topo automático do swarm Clippia v4 (44 momentos do ep5), mas esse topo premia rant de parenting/policia do host, enquanto o brief da campanha exige Howard protagonista, tom positivo/respeito/liderança e clip que faça sentido sozinho. Os 3 momentos explicitamente aprovados pela campanha ficaram fora das timelines. **[V]**

### 1.1 Estado atual

| Peça | Estado | Evidência |
|---|---|---|
| Projeto Concat | `C:\Users\mathe\Desktop\Concat\GaryVee Lutnick 001`, 1080×1920, 25fps, salvo e fechado (`notOpen`) | [V] estado fornecido |
| Timeline C1 (`tl1`) | 1 cut cru, media `m6` (`BkAVV7RiGwc.mp4` ep5), `sourceStart 805`, `dur 52` (= m006, 13:25) | [V] estado fornecido |
| Timeline C2 (`tl12`) | 1 cut cru, `sourceStart 770`, `dur 47` (= m652, 12:50) | [V] estado fornecido |
| Timeline C3 (`tl17`) | 1 cut cru, `sourceStart 143`, `dur 35` (= m204, 02:23) | [V] estado fornecido |
| Acabamento | sem legenda, título, efeito ou música em nenhuma timeline | [V] estado fornecido |
| Campanha | `C:\Users\mathe\Videos\Cortes\podcast\garyvee\howard-lutnick\` com `bruto/` (ep1–ep7), `documentos/` e `.clippia/` | [V] |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | C1=m006 é rant nostálgico do GaryVee/anos 80 (PSA das 22h), não Howard protagonista | [V] `REGRAS.md:50` Howard main talker; `moments.md` m006 motivo |
| P2 | C2=m652 tem tom cínico (“bubble baby”, “suck at work”), efeito indignação, `contexto_faltando` | [V] `REGRAS.md:62-69` direção positiva; `moments.md` m652 riscos |
| P3 | C3=m204 é anedota solta (irmão de 15 anos no campus) com `pronome_sem_referente`, `referente_ambiguo`, `contexto_faltando`, sem fecho | [V] `moments.md` m204 riscos/loop |
| P4 | Os 3 aprovados da campanha (5:10–5:42; 17:39–19:24; 49:35–50:21) estão fora das timelines | [V] `REGRAS.md:107-109` |
| P5 | `duracao_fora` no `moments.md` usa a banda interna do swarm (25–60s, aviso G11: 0/10 passaram nos 4 checks), mas o critério de aceite real é 30–90s do brief — misturar as duas réguas reprova o que a campanha aprova | [V] cabeçalho `moments.md` AVISO G11; `REGRAS.md:47,129` `[Gemini-R2]` |

## 2. Objetivos

| ID | Objetivo | Medida |
|---|---|---|
| O1 | Trocar C1/C2/C3 pelos momentos aprovados/aderentes ao brief, na ordem final do §7 | timelines re-mapeadas; nenhuma das 3 atuais mantida |
| O2 | Finalizar os 3 clips no fluxo Concat fases 1–9, com legenda EN palavra-a-palavra | export 1080×1920 25fps por timeline |
| O3 | Zero rejeição por regra da campanha | checklist binário do §9 zerado por clip |

## 3. Não-objetivos (YAGNI explícito)

- Não editar `.clippia/`, `bruto/` (somente leitura) nem `index.yaml` da prateleira (derivado). **[V]**
- Não rodar `scraper tick`/`collect`/`collect-org` nem baixar episódio novo nesta entrega. **[V]**
- Não usar vídeos fora dos 3 permitidos (GaryVee Pt1/Pt2/All-In). **[V]** `REGRAS.md:44,49,58-60`
- Não usar render legado do swarm (`clip`/`render` receitas) como entrega: a via é Concat manual → `cortes/00# titulo/` + `_fontes/post.yaml`. **[V]** (padrão do sistema)
- Não introduzir imagem, vídeo ou voz gerados por IA — inclusive B-roll. **[V]** `REGRAS.md:151` `[Gemini-R1]`
- Não forçar leitura positiva: se um momento aprovado não couber sem mudar sentido, trocar pelo reserva (§7), não “consertar” na edição. `REGRAS.md:78` proíbe forçar interpretação positiva / mudar sentido. **[V]**

## 4. Público e plataformas

- **Público:** espectador frio US/CA — no snapshot, só North America (CA/US) paga US$ 1,35/1k; demais países US$ 0,00. **[V]** `campanha.yaml` payout / `REGRAS.md:13-20`
- **Plataformas (escopo principal):** TikTok e Instagram Reels. **[V]** `REGRAS.md:48`
- **YouTube Shorts:** payout e analytics automáticos existem no snapshot (`REGRAS.md:18,142-143`), mas o brief manda postar em TikTok ou Instagram. Fica como **pergunta aberta Q1** (§12) — não presumir elegibilidade nem postar por padrão. **[H]**
- **Instagram:** paid-partnership label ligada + formulário de analytics com screenshot a cada clip; sem isso, sem payout. **[V]** `REGRAS.md:56,144-146`
- **TikTok/YouTube:** analytics automáticos, nada extra. **[V]** `REGRAS.md:142-143`

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | 3 timelines no Concat sobre o mesmo media `m6` (`BkAVV7RiGwc.mp4`, ep5 1920×1080, 57min09), 1080×1920, 25fps **[V]** |
| RF2 | Ordem final C1/C2/C3 da §6, com `sourceStart`/`dur` e cortes internos da §7 **[V]** |
| RF3 | Hook de tela legível no frame 0–1s em cada clip; layout dos exemplos: 9:16 cheio sem barras, crop no rosto do Howard, hook no topo em caixa branca, captions no meio inferior, name line `Howard Lutnick \| US Commerce Secretary` **[V]** `REGRAS.md:80` |
| RF4 | Legenda EN na tela inteira, palavra a palavra acendendo, via `captions_add` 1× + `clip_update` por bloco com `content`+`words`+`wordLooks` juntos **[V]** (skill concat) |
| RF5 | B-roll só via `clippia download-asset`, com manifesto por episódio; proibido yt-dlp solto para `assets/` **[V]** (AGENTS.md §3) |
| RF6 | Música calma ou nenhuma; proibido música triste/assustadora e edição “drama” rápida **[V]** `REGRAS.md:55` |
| RF7 | Entrega manual do Concat em `cortes/00# titulo/` + `_fontes/post.yaml` (`post/1`), depois `post-build → post-check → post-send → contentrewards-links` **[V]** `[Gemini-R1]` |
| RF8 | Pré-voo de conteúdo (`clip-preflight`) antes de renderizar/exportar; ERRO bloqueia — vale o `preflight.md`, não o exit code **[V]** `REGRAS.md:152` |

### 5.2 Não funcionais

- Comandos sempre via CLI `clippia` (nunca `py ... app/run.py`); saídas só nos caminhos de `settings/*.yaml` — nenhuma flag de CLI muda diretório de output. **[V]**
- Regras duras do repo: sem IA em mídia/voz, sem imagem negativa do convidado, texto de tela em inglês, segredos nunca impressos. **[V]**
- **IA nunca roda `clip-review` nem `gatilhos-approve` — só o usuário.** No Concat manual, o equivalente é o **OK humano explícito antes da fase 9** (ver §8 e §9 item 12). **[V]** `[Gemini-R1]`
- Escrita atômica e processos longos em background no pipeline (padrão do repo); no Concat, export serializado — **1 timeline por vez**. **[V]** `[Gemini-R1]`
- Estrutura do sistema citada neste PRD foi extraída do grafo (`graphify-out/graph.json`, 21.140 nós), não de memória — queries e funções no §11 (Anexo). **[V]**

## 6. Alternativas e escolha — seleção de momentos

### 6.1 Crítica: escolha atual (Clippia) × proposta (brief)

| Timeline | Atual no Concat | Veredito | Motivo objetivo |
|---|---|---|---|
| C1 | m006 (nota 8, 13:25–14:17, PSA 10pm) | **Descartar** | Único do lote sem riscos no gate automático — mas é rant do GaryVee sobre parenting; quebra “Howard protagonista” e tom positivo. **[V]** |
| C2 | m652 (nota 7, 12:50–13:37, “bubble baby”) | **Descartar** | Gancho forte, porém tom cínico/negativo (“suck at work”), efeito indignação, `contexto_faltando` — colide com o brief. **[V]** |
| C3 | m204 (nota 7, 02:23–02:58, irmão de 15 anos) | **Descartar** | Três flags de referência/contexto, promessa sem fecho, sem payoff de liderança/respeito para espectador frio. **[V]** |
| — | m442 (5:10–5:42, joy/cancer) | **C1** | Aprovado **[V]** `REGRAS.md:107`; autocontido; e é o **único momento do lote com efeito `admiracao`** (conferido: 1 ocorrência em 44 linhas) — exatamente o “clear positive reason to respect him” do brief. **[V]** `[Gemini-R2]` |
| — | m527 (49:35–50:21, hire everybody/Simba) | **C2** | Aprovado **[V]** `REGRAS.md:109`; payoff emocional de liderança/generosidade. Exige mitigar `contexto_faltando` do corte cru 49:11 (§7). |
| — | m581 (17:39–19:24, boss notes) | **C3, com gate** | Aprovado **[V]** `REGRAS.md:108`; 105s crus estouram os 90s — só entra se o corte da §7 fechar <90s sem mudar sentido (§7, gate em dois estágios). |
| — | m400 (08:53–09:52, cartas de beisebol) | **Reserva imediata** | Nota 6,5, arco completo/concreto, só `referente_ambiguo`; substitui C3 se o gate reprovar. **[V]** `moments.md` |
| — | m826 (31:22–32:21, cerveja/Bernie) | **Reserva secundária** | Com o `moments.md` completo, cai: meio de frase, gancho do documento não pago, `sem_payoff`. **[V]** `[Gemini-R2]` |

### 6.2 Ordem final (decisão)

> **C1 = m442 (5:10–5:42) → C2 = m527 (49:35–50:21) → C3 = m581 cortado (17:39–19:24 → 60–75s), com fallback C3 = m400.**

O re-julgamento do Gemini com o `moments.md` completo **não mudou a ordem** e nenhum outro dos 44 entra no top 3. **[V]** (conversa `dc5779776252104e`)

### 6.3 Critérios de seleção (nesta ordem de peso)

1. **Regra dura primeiro:** estar nos aprovados do `REGRAS.md` ou, fora deles, passar em todos os gates do §9. Momento da lista do-not-clip (§10) está fora independentemente de nota.
2. **Howard protagonista falando** a maior parte do clip. **[V]** `REGRAS.md:50`
3. **Sentido sozinho para espectador frio:** sem referente solto (`he/him/her/the firm`), sem conhecimento prévio exigido — é o que o `clip-preflight` cobra. **[V]**
4. **Payoff dentro da janela tocada:** a promessa do 1s se cumpre antes do fim; `sem_payoff` no `moments.md` é sinal de alerta, não detalhe.
5. **Duração 30–90s do brief** (não a banda interna 25–60s do swarm — §1.2/P5). **[V]**
6. **Tom positivo/respeito/liderança/generosidade**; efeito `admiracao` pesa a favor, `indignacao` contra nesta campanha. **[V]**

## 7. Solução escolhida

### 7.1 Insumos / fontes

- **Repo:** `C:\Users\mathe\Videos\clipping`, só via `clippia`. Scraper em `app/scraper` (collector/parser/writers/tick/collect/collect-org), `settings/scraper.yaml`, `settings/campaigns.yaml`, prateleira `data/campaigns/<uuid>/`, `graphify-out/` quando aplicável. **[V]**
- **Campanha:** `C:\Users\mathe\Videos\Cortes\podcast\garyvee\howard-lutnick\`
  - `bruto/` somente leitura: ep1 `raw.mp4`, ep2 `1CI_7tvnBsMrz8qAY1mlkPO6WPvMEYjoG.mp4`, ep3 `1IulT-AMB8NIMM3YV-GKBBgw4tSjTPSO2.mp4`, ep4 `1TjpvwbvTgL-iRV3VadU8_sWroT8aVDFS.mp4`, ep5 `BkAVV7RiGwc.mp4`, ep6 `PG74X8-tydY.mp4` (Pt2), ep7 `182ckTL2KBA.mp4` (All-In) — **[V]** `documentos/fontes.yaml` (schema `clippia/fontes/1`, `offset_s 0` em todos).
  - `documentos/fontes.yaml`, `documentos/campanha.yaml` + `campanha.md` (scraper `campaign/1`, capturado 2026-12-22T01:06:37−03:00; budget total US$ 7.000, gasto US$ 65,39, restante US$ 6.934,61; agência ClipUp Official; warnings `locale_ptbr`, `hashtags_missing`; shelf movida para `data/campaigns/0920f245-...`), `documentos/REGRAS.md`, `documentos/moments.md` (swarm v4, run `20261222-022941_swarm`, 44 momentos do ep5: 22 lote + 22 reserva).
  - **Transcrição canônica para timestamps de palavra:** `transcribe` (Whisper) → `units`/`words` do pipeline Clippia. **[V]** `[Gemini-R1]` O `transcricao/ep5.yt.json/.txt` (ASR do YouTube) entra só como conferência de texto; se for usado no `gerador_legenda.py`, conferir drift de tempo no bloco final antes de aplicar. **[H]** `[Gemini-R1]`
  - `.clippia/` é estado interno: não editar à mão. **[V]**

### 7.2 Janelas finais por timeline (media `m6` = ep5)

| Timeline | Momento | Janela | `sourceStart` | Duração tocada | Observação |
|---|---|---|---|---|---|
| C1 (`tl1`) | m442 joy/cancer | 05:10–05:42 (aprovada) | **310** | **32s** (estender até ~06:00 só se a frase fechar melhor) | Hook na frase-soco (“you don't die, you lose the joy of living”). Nota swarm 4 não reprova: o corte aprovado é mais curto que a janela crua 05:30–06:54 do `moments.md`. **[V]** |
| C2 (`tl12`) | m527 hire everybody | 49:35–50:21 (aprovada, parar às 50:21) | **2975** | **46s** | **Não** usar o cru 49:11–50:10 do `moments.md` (começa em “her/Delaware” sem referente, `contexto_faltando`). Abrir com hook textual desambiguador no frame 0–1s (ex.: “The day the firm became his” — validar contra a fala exata de 49:35, sem afirmar fato novo) e rodar o preflight nessa frase **antes** de baixar B-roll. **[V]** `[Gemini-R1]` |
| C3 (`tl17`) | m581 boss notes | 17:39–19:24 → corte interno | base **1059** (faixa até 1164) | **60–75s tocados** | Gate em dois estágios (abaixo). **[V]** `[Gemini-R1]` |

**Gate C3 em dois estágios** `[Gemini-R1]`**:**
1. Medir quanto cai cortando **apenas silêncios/vícios** (sem tocar em setup narrativo). Cortar setup não é cortar pausa — pode quebrar encadeamento e o sentido, e o preflight acusaria `contexto_faltando`.
2. Se ainda passar de 90s, **exigir aprovação humana explícita do trecho cortado antes da fase 3**; sem essa aprovação, acionar direto a troca **C3 → m400** (08:53–09:52, 59s) em vez de forçar jump cuts de conteúdo. Em qualquer hipótese, é proibido juntar palavras para formar frase nova ou mudar o sentido. **[V]** `REGRAS.md:54`

### 7.3 Estrutura das timelines no Concat

- Projeto `GaryVee Lutnick 001`, 1080×1920, 25fps, media único `m6`. Só mudam `sourceStart`/`dur`/cortes internos; a fonte não muda.
- `tl1`: 805/52 → **310/32** (+ ajuste de fecho). `tl12`: 770/47 → **2975/46**. `tl17`: 143/35 → faixa **1059–1164 com cortes internos** para 60–75s tocados.
- **Freeze/invalidação:** qualquer alteração nas fases 2–6 invalida as fases seguintes (não reutilizar B-roll/música/legenda de uma versão anterior do corte). **[V]** `[Gemini-R1]`
- Nu cru padrão `scale 1,8`; efeitos visuais **só via `videoEffects` + keyframe** — `filters` é áudio, nunca usar para vídeo. **[V]** `[Gemini-R1]`
- Fluxo seguro a cada edição: salvar → fechar → confirmar `notOpen`. Export **serializado** (1 timeline por vez).

### 7.4 Fases 1–9 (com os gates do sistema)

1. **Brief/modelo** — travar janelas do `REGRAS.md` (§7.2) e o layout (§5/RF3).
2. **Cortes + mapa** — aplicar `sourceStart`/`dur`/cortes internos (§7.2–7.3).
3. **B-roll** — só depois dos cortes aprovados; só via `clippia download-asset` + manifesto `_manifest/`; **validar no manifesto que é gravação/foto real — proibido stock marcado como AI-generated** (bancos gratuitos têm muito volume de IA). **[V]** `[Gemini-R1]`
4. **Música** — calma ou nenhuma; sem triste/assustadora, sem drama rápido. **[V]**
5. **Câmera** — crop vertical no rosto do Howard, sem barras pretas, sem UI sobre o rosto.
6. **Look** — correção discreta e consistente entre as 3 timelines.
7. **Elementos/títulos** — hook no topo (caixa branca estilo TikTok) legível em 0–1s + name line.
8. **Legendas** — `captions_add` 1× por timeline + `clip_update` por bloco (`content`+`words`+`wordLooks` juntos); repetir `captions_add` clona a lane (não repetir); patch parcial vira “Your text” (não usar). **[V]**
9. **Áudio/QA/export** — **OK humano explícito antes desta fase** (equivalente a `clip-review`/`gatilhos-approve`, que a IA nunca roda) + preflight final sem ERRO; depois exportar (serializado) para `cortes/00# titulo/` e gerar `_fontes/post.yaml`. **[V]** `[Gemini-R1]`

### 7.5 Legenda (`words` + `wordLooks`)

- Fonte dos tempos: `words` do pipeline (Whisper `transcribe` → `units`/`words`), preferida. **[V]** `[Gemini-R1]`
- Se o `gerador_legenda.py` for alimentado com `ep5.yt.json` (ASR YouTube), conferir **drift de tempo no bloco final** contra o áudio antes do `clip_update`. **[H]** `[Gemini-R1]`
- Estilo em `preferencias.md`/`gerador_legenda.py`; texto 100% EN; revisar ortografia/ASR sem mudar palavras do Howard (proibido recortar palavras para formar frase nova). **[V]**

### 7.6 B-roll, música e efeitos (só depois dos cuts)

- **B-roll:** somente `clippia download-asset` (URL/trecho no manifesto `assets/<ep>/_manifest/`, alimenta o catálogo); proibido baixar com yt-dlp direto para `assets/` (o link se perde; o `assets-catalog build` varre órfãos como rede de segurança, mas sem URL). **[V]** Validar origem real no manifesto (sem IA) — §7.4/fase 3. **[Gemini-R1]**
- **Música:** calma/neutra ou nenhuma, em volume baixo com ducking sob a voz; em C1 (tema câncer/mãe), sem música é o padrão seguro até Q2 responder. **[V/H]** `REGRAS.md:55`
- **Efeitos:** visuais só via `videoEffects`+keyframe; nada de “drama edit” rápido; `bruto/` intocado. **[V]**

### 7.7 Cadeia pós-Concat (submissão)

`post-build` (gera `_fontes/post.yaml`, schema `post/1`) → **`post-check` OK** → `post-send` (nunca às cegas; TikTok browser-first ∥ Postiz) → `contentrewards-links` (submissão/analytics da campanha). **[V]** `[Gemini-R1]`

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Rejeições por regra da campanha | **0** | aceite (§9) |
| Duração exportada | 30–90s nos 3 clips (C1 32s, C2 46s, C3 60–75s) | QA |
| Views válidas US/CA por clip | piso de 2.000 = US$ 2,70/clipe; tetos duros US$ 400/clipe e US$ 7.000 de campanha **[V]** | pós-publicação |
| Retenção 3s / completion | acompanhar (sem meta numérica inventada) e comparar C1×C2×C3 | pós-publicação **[H]** |

## 9. Critérios de aceite / QA

Checklist **binário por clip** — qualquer item falho reprova o clip (não existe “quase lá”):

1. Duração exportada entre 30–90s, medida no arquivo final.
2. Hook legível no frame 1s, no layout do §5/RF3 (topo, caixa branca).
3. Howard protagonista falando a maior parte do clip; name line presente.
4. Sem barras pretas; rosto do Howard fora das áreas de UI de TikTok/Reels.
5. Legenda EN completa, revisada contra a fala (sem erro de ASR, sem drift no último bloco).
6. **Sentido literal preservado:** cortes internos (sobretudo C3) conferidos palavra a palavra; nenhum `clip_update` com patch parcial (“Your text”).
7. `preflight.md` **sem ERRO** (ler o arquivo, não o exit code).
8. Áudio: **−14 LUFS integrado e true-peak ≤ −1,0 dBTP** (alvo binário interno provisório até Q4; música, se houver, não compete com a voz). **[H]** `[Gemini-R1]`
9. Sem frame preto/congelado; nenhum corte no meio de sílaba.
10. Entrega em `cortes/00# titulo/` + `_fontes/post.yaml` válido **e** cadeia `post-build → post-check OK → post-send → contentrewards-links` registrada. `[Gemini-R1]`
11. B-roll (se houver) rastreável no `_manifest/` como mídia real (nada marcado AI-generated; nada de yt-dlp solto). `[Gemini-R1]`
12. **OK humano explícito antes da fase 9** registrado — a IA não pula este gate no Concat manual. `[Gemini-R1]`
13. Pós-publicação: post mantido vivo por 30 dias **[H]** (prazo interno — o brief não fixa período; ver Q4); Instagram com label ON + formulário/screenshot enviados; TikTok/(YouTube, se Q1 confirmar) com analytics automáticos conferidos.

## 10. Regras da campanha e rejeições

Layout de payout (snapshot 2026-12-22): TikTok/Instagram/YouTube a US$ 1,35/1k “até”, clip US$ 2,70–400,00; North America (CA/US) US$ 1,35, demais países US$ 0,00 (no levantamento, Instagram só lista a faixa North America). **[V]**

**Rejeição imediata** **[V]** `REGRAS.md:127-137`: quebrar qualquer regra dos Do/Don'ts; clip <30s ou >90s; footage fora dos 3 vídeos; sem hook ou sem captions; vídeo editado por IA; clip que não faz sentido sozinho; edição que muda o que ele quis dizer; momento da lista do-not-clip; views bot/fake; Instagram sem formulário de analytics.

**Do-not-clip (tempos exatos)** **[V]** `REGRAS.md:119-126`: Part 1, 50:28–56:40 (história do 9/11); All-In 41:30–43:30 (Social Security/cheques e sogra); All-In 1:10:34–1:22:49 (Gold/Trump Card); All-In 1:35:00–1:36:32 (saúde/vacinas); qualquer momento em que ele ataque pessoa/partido/político nomeado; momentos em que GaryVee/hosts falem mais que Howard; não usar o título do All-In (“Exposes Washington's Biggest Lies”) nem framing similar no hook/caption.

**Direção de tom** **[V]** `REGRAS.md:62-78`: dar ao espectador um motivo positivo e claro para respeitar Howard (liderança, resiliência, generosidade, competência, compromisso com os outros). Proibido: enquadrar como vilão/bilionário sem coração/bully; setup “ele fez algo questionável, mas…”; liderar com acusação/escândalo nem para rebater; momentos dismissivo/arrogante/cru/indiferente; edição agressiva, música sinistra ou enquadramento “destroyed/humiliated/crushed”; transformar tragédia em dispositivo promocional; forçar interpretação positiva ou mudar sentido na edição.

## 11. Riscos

| # | Risco | S | P | S×P | Mitigação |
|---|---|---|---|---|---|
| R1 | `contexto_faltando`/`sem_payoff` em C2/C3 crus (swarm) reprova no preflight como espectador frio | 4 | 4 | 16 | Janelas aprovadas (§7.2), hook desambiguador em C2, preflight na frase exata antes do B-roll; gate C3 em dois estágios **[Gemini-R1]** |
| R2 | C3 não fecha <90s sem cortar setup (e mudar sentido) | 4 | 3 | 12 | Gate §7.2: pausa-only primeiro; sem aprovação humana do trecho, trocar para m400 |
| R3 | Banda errada: usar 25–60s do swarm como régua e rejeitar aprovado | 3 | 4 | 12 | §1.2/P5 e §6.3/5: aceite real é 30–90s do brief **[Gemini-R2]** |
| R4 | Tráfego fora de US/CA paga US$ 0 | 3 | 4 | 12 | Hook/copy/legenda 100% EN-US, postar em horário US/CA **[H]** |
| R5 | ASR do YouTube (`ep5.yt.json`) desalinhar `words`/`wordLooks` no Concat | 3 | 3 | 9 | Fonte canônica = Whisper `units`/`words`; se usar ASR, drift-check no bloco final (§7.5) **[Gemini-R1]** |
| R6 | B-roll de banco gratuito ser mídia gerada por IA (rejeição) | 4 | 3 | 12 | Validar origem real no `_manifest/`; proibido stock AI (§7.4/fase 3, §9 item 11) **[Gemini-R1]** |
| R7 | Ambiguidade de plataforma (YouTube no payout, brief em TikTok/Instagram) gerar postagem inelegível | 3 | 3 | 9 | Escopo principal TikTok/Instagram até Q1 (§4) |

## 12. Decisões, alternativas descartadas e perguntas em aberto

### Decisões

| # | Decisão | Alternativa descartada | Por quê |
|---|---|---|---|
| D1 | C1=m442, C2=m527, C3=m581 (fallback m400) | Manter C1/C2/C3 atuais do swarm (m006/m652/m204) | Topo do swarm viola protagonista/positividade; os 3 mantidos são os aprovados explícitos (§6) |
| D2 | C2 abre em 49:35 (janela aprovada), não em 49:11 | Usar a janela crua do `moments.md` (49:11–50:10) | O cru começa sem referente (“her/Delaware”); a aprovada abre no clímax com hook desambiguador |
| D3 | Aceite de duração = 30–90s do brief | Banda interna 25–60s do swarm (G11) | O brief é o contrato com a campanha; a banda do swarm é heurística interna (§1.2/P5) |
| D4 | Escopo principal TikTok/Instagram | Incluir YouTube Shorts desde já | Brief manda TikTok/Instagram; YouTube só após Q1 (§4) |

### Perguntas em aberto (só o que depende do usuário)

- **Q1.** YouTube Shorts entra no escopo (tracking automático do payout) ou fica só TikTok/Instagram como manda o brief? (Se entrar, confirmar elegibilidade do ep5 no painel antes de postar.)
- **Q2.** C1 (tema câncer/mãe): publicar sem música ou com cama ambiente neutra? (Brief proíbe música triste/assustadora — §7.4/fase 4.)
- **Q3.** C1 trava estritamente em 05:10–05:42 (32s) ou estende até ~06:00 (~50s) se a frase de fechamento ganhar peso?
- **Q4.** Os alvos deste PRD (−14 LUFS / TP ≤ −1,0 dBTP) e o prazo “post vivo 30 dias” são padrões internos nossos ou exigência da campanha? (Até responder, valem como provisórios binários — §9 itens 8 e 13.)
- **Q5.** O OK humano pré-fase-9 (§9 item 12) será registrado onde (formulário/checklist do projeto)? A regra é delegada aqui: sem esse OK, a exportação não acontece, mesmo no Concat manual.

---

## Anexo — mapa do sistema via graphify (fonte das funções citadas)

Comandos rodados em `C:\Users\mathe\Videos\clipping` (grafo com 21.140 nós) antes de montar o contexto enviado ao Gemini:

```
graphify query "pipeline download-episode transcribe units words find swarm moments nota_viral gate promessa viewer"
graphify query "scraper collect tick collect-org project decide BrowserProvider _construir_provider_live run_collect_orgs garantir_contexto"
graphify query "parse top_clips embedded metrics writers _top_clips_de _metric_values campanha.yaml atual.json"
graphify query "Concat captions_add clip_update words wordLooks legenda fases freeze invalidacao videoEffects"
graphify query "clip-preflight preflight.md post-build post.yaml post-check post-send contentrewards-links download-asset manifesto"
graphify explain "_construir_provider_live" | "_top_clips_de" | "run_collect_orgs"
```

Funções/módulos extraídos (nome — caminho:linha): `transcribe()` `app/factories/reference/reference.py:83`; `_units()` `app/factories/transcribe/repair.py:98`; `_words()` `app/factories/context/context.py:144`; `gate()`/`evaluate_opening()`/`infer_viewer_effect()` `app/core/viewer_promise.py:394/329/207`; `Gate`/`process()`/`_refit()` `app/factories/agents/swarm/agentes/pregate.py:35/282/311`; `_nota()` `agentes/topo.py:39`; `BrowserProvider` `app/scraper/ports.py:12`; `_construir_provider_live()` → `construir_provider_playwright():788`/`_construir_provider_edge():793` `app/factories/scraper/cli.py:761`; `construir_provider_edge()` `app/scraper/browser_edge.py:658`; `ContentRewardsCollector` `app/scraper/sources/contentrewards.py:202`; `run_tick()`/`run_collect_orgs()`/`coletar_campanhas_org()` `app/scraper/tick.py:752/871/940`; `plan_promotion()`/`apply_promotion()` `app/scraper/writers/promote.py:243/367`; `_top_clips_de()` → `TopClip` `app/scraper/parse/embedded.py:685/701`; `gerador_legenda.py` (`carregar_palavras():76`, `montar_blocos():296`, `word_looks():397`, `gerar():407`, `validar_plano():363`) em `.claude/skills/clipper/concat/scripts/`; fases/freeze em `.claude/skills/clipper/concat/SKILL.md:20` e `references/fases.md:49,58`; `preflight()` `app/factories/agents/swarm/make.py:117`; `episode_manifest()`/`check()` `app/factories/assets/catalog.py:1019/830`.
