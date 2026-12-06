# CONTEXT.md — Shelf Swarm 10 Fases (06_swarm)

## Inputs
- `.clippia/campanha.json` → `swarm` — configuração do swarm por campanha (modelos, fatias, budget)
- `cortes/C##/_fontes/moments.json` — momentos selecionados (schema `moments/1`)
- `cortes/C##/_fontes/clip-*.json` — specs dos clipes
- `docs/planejamento/03_estilo/guia-de-estilo.md` — shelf (medianas + qualitativo)
- `docs/planejamento/05_interludios/catalogo.md` + `tipos/*.md` — catálogo interlúdios
- `docs/planejamento/06_swarm/openrouter-modelos-free.md` — catálogo 10 modelos free (snapshot 2026-12-02)
- `docs/planejamento/06_swarm/plano-openrouter-multifase.md` — 17 factories em 5 camadas, roteador free, 12 fatias

## Processo (10 fases, contratos `swarm/1`)
1. **episode_map** — mapeia episódio: falantes, tópicos, estrutura, ganchos candidatos
2. **finder** — seleção heurística → subagente → crítica → moments → portão humano (ref: `selecao-heuristica-ia.md` em `01_extracao/`)
3. **critic** — revisão fria dos moments: gancho, clareza, retenção, compliance, imagem negativa
4. **fit** — encaixa moments em receitas (`split`, `split-cards`, `standard-interludes`, `advanced-papel`)
5. **creator** — gera `recipe.json` + `preflight.md` (storyboard) por clipe
6. **rules_review** — valida regras duras da campanha (marcas, duração, hashtags, imagem negativa)
7. **visual_check** — pré-voo visual: `hyperframes check`, `clip-preflight` 7 perguntas espectador frio
8. **visual_planner** — planeja motion/overlay: interlúdios, cartões, timeline, style pack papel-meio-tom
9. **make** — render via adapters (ffmpeg-skill, remocn, hyperframes-cli) → MP4
10. **post** — clip-audit, clip-score, metadados, prepara assets para publicação

## Roteador de Modelos (OpenRouter :free)
- Cada fase usa modelo otimizado: `episode_map` → `qwen2.5-72b-instruct:free`, `finder` → `llama-3.3-70b-instruct:free`, `critic` → `nemotron-3-ultra:free`, `creator` → `deepseek-r1:free`, etc.
- Roteador em `plano-openrouter-multifase.md` (17 factories, 5 camadas, 12 fatias, benchmark 33 chamadas)
- Budget por campanha em `.clippia/campanha.json` → `swarm.budget_usd`

## Outputs
- `cortes/C##/_fontes/swarm-run.json` — registro da execução (fases, modelos, tokens, custos)
- `cortes/C##/_fontes/preflight.md` — storyboard validado (fase creator + visual_check)
- `cortes/C##/<receita>.mp4` — clipe renderizado (fase make)
- `cortes/C##/_fontes/clip-audit.md` + `clip-score.json` — pós-render (fase post)
- `docs/planejamento/06_swarm/benchmark-swarm.md` — gabarito prata, 3 runs, métricas, inconsistências (Product)

## Check
- `swarm-run` completa 10 fases sem erro; `swarm-status` mostra progresso
- `benchmark-swarm.md` reproduzível: 3 runs, métricas batem (latência, custo, qualidade)
- Roteador escolhe modelo certo por tarefa (ver `plano-openrouter-multifase.md` tabela)
- `clippia render --preflight-only` em clipe do swarm → 0 ERRO
- `clip-score` ≥ threshold; `clip-audit` 0 ERRO
- `python docs/planejamento/_tools/links.py --graph` → links válidos entre fases, modelos, catálogo
- `selecao-heuristica-ia.md` (em `01_extracao/`) referenciado cruzado no CONTEXT.md

## Próximas Stages
- **Advanced**: [07_avancado](../07_avancado/CONTEXT.md) — advanced-papel N3, style pack papel-meio-tom
- **Ferramentas**: [08_ferramentas](../08_ferramentas/CONTEXT.md) — adapters ffmpeg-skill, remocn, hyperframes-cli
- **Branches**: [09_branches](../09_branches/CONTEXT.md) — System Map para merge controlado