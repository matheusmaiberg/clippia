# CONTEXT.md — Advanced-Papel N3 (07_avancado)

## Inputs
- `cortes/C##/_fontes/clip-*.json` — spec do clipe
- `app/factories/edit/recipes/podcasts/advanced-papel/recipe.json` — receita N3 (engine: hyperframes, stages 10 fatias)
- `docs/planejamento/03_estilo/guia-de-estilo.md` — shelf (medianas + qualitativo)
- `docs/planejamento/05_interludios/catalogo.md` + `tipos/*.md` — interlúdios v2 (stat-counter, quote-torn, photo-collage, headline-stack, timeline-ruler)
- `plano-avancado-clipe.resumo.md` — digest do plano de 71 KB (arquitetura 3 camadas, 10 fatias, 28 elementos); abra o original só na seção indicada lá. Receita vigente: `split/papel` (apelido `advanced-papel`), estado em `../arquitetura/11-nivel-avancado-e-receitas-de-video.md`, seção "Nível avançado: `advanced-papel`"
- `docs/planejamento/07_avancado/plano-avancado-clipe.beats.json` — 18 beats estruturados
- `docs/planejamento/07_avancado/plano-avancado-C24.md` — plano execução laboratório C24 (storyboard 16 itens, riscos, decisões)

## Processo
1. **Style Pack Papel-Meio-Tom**: 28 elementos (folha rasgada, etiqueta, carimbo, fita, risco de caneta, `on2`), placa com papel texturizado, faixa kraft em cima (atrás marca d'água, tom médio) e outra embaixo
2. **3 Camadas** (render ordem):
   - **Under**: papel base + textura + faixas kraft
   - **Podcast**: vídeo fonte (crop 9:16, face tracking se disponível)
   - **Over**: interlúdios + cartões + elementos motion (28 elementos do style pack)
3. **10 Fatias** (pipeline `advanced.py` → adapter hyperframes):
   - Fatia 1-3: setup, under, podcast
   - Fatia 4-7: interlúdios (até 3 por clipe, 2.5s cada, ≤30% clipe, podcast visível ≥60%)
   - Fatia 8-9: cartões gancho/payoff, elementos decorativos
   - Fatia 10: loudnorm 2-pass (-14 LUFS, -1.5 dBTP), export WebM/MP4
4. **18 Beats** (do `plano-avancado-clipe.beats.json`): estrutura narrativa fixa (gancho → contexto → desenvolvimento → clímax → payoff → CTA)
5. **A/B contra split-cards**: mesmo momento, duas receitas; métricas: retenção, clip-score, compliance
6. **Face Tracking (opt-in, futura)**: `camera-facetracking-webcam.md` — proposta webcam, opt-in por receita, riscos (privacidade, CPU, precisão)

## Outputs
- `cortes/C##/advanced-papel.mp4` — clipe N3 renderizado (HyperFrames + style pack)
- `cortes/C##/advanced-papel.md` — metadados (beats, interlúdios usados, SSIM vs golden)
- `cortes/C##/_fontes/advanced-papel.hf` — projeto HyperFrames fonte
- `docs/planejamento/07_avancado/plano-avancado-C24.md` — registro execução C24 (Product)

## Check
- **SSIM ≥ 0.99** vs golden C23 (clipe `advanced-papel` anterior)
- `clippia render --preflight-only` → 0 ERRO (pré-voo 7 perguntas + validações interlúdio)
- `clip-score` ≥ baseline da campanha (lufs_i -14±1, wpm 160-330, hook_features_min ≥1; `dur_s` 20-45 é meta de estilo, só aviso; janela oficial 25-60 s)
- `hyperframes check` rc 0 no projeto `.hf`
- 3 camadas renderizam na ordem correta (under → podcast → over)
- Podcast visível ≥ 60% do clipe (medição por frames)
- Interlúdios ≤ 30% do clipe, ≤ 2.5s cada, ≤ 3 por clipe
- `python docs/planejamento/_tools/links.py --graph` → links válidos para receita, beats, style pack, interlúdios

## Próximas Stages
- **Ferramentas**: [08_ferramentas](../08_ferramentas/CONTEXT.md) — adapters hyperframes-cli para advanced-papel
- **Branches**: [09_branches](../09_branches/CONTEXT.md) — System Map para merge controlado
- **Workflow**: [10_workflow](../10_workflow/CONTEXT.md) — main protegido, worktree isolado, tags release