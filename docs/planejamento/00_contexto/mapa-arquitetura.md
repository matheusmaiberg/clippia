# Mapa de desacoplamento — `app/ARCHITECTURE.md` → `arquitetura/` (Trilha B)

Objetivo: aposentar o monolito em documentos por tema em [`../arquitetura/`](../arquitetura/README.md), um lar por fato. **Move físico concluído na F7 (2026-12-14):** o monolito vive hoje em `docs/planejamento/_legacy/ARCHITECTURE.md` como **só-ponteiros** (conferido por `indice_check.py`); fato novo nasce no lar novo (`arquitetura/NN-*.md`), nunca no monolito.

PRD: [`../../prds/scraper-campanhas/prd.md`](../../prds/scraper-campanhas/prd.md) §7.11 · Plano: F7 · Índice de linhas: [`architecture.indice.md`](architecture.indice.md) (regenerar a cada fatia; check `python -I docs/planejamento/_tools/indice_check.py`).

## Status

| Doc destino | Seções do monolito (linhas em 2026-12-14) | Estágio ICM que consome | Status |
|---|---|---|---|
| `arquitetura/01-factory-e-comandos.md` | Abertura · Convenção de factory | 00_contexto | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/02-ia-provedor-e-cliente.md` | IA passo 1 | 06_swarm | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/03-swarm.md` | Swarm v4 | 06_swarm | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/04-sinais-de-audio.md` | Motor de áudio | 01_extracao | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/05-transcricao-saude-e-reparo.md` | Saúde da transcrição · Reparo das lacunas · Capítulos/legenda do YouTube (2026-12-19) | 01_extracao | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/06-principios-e-portas.md` | Princípios (+ fontes de config) | 00_contexto / 10_workflow | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/07-arvore-do-app.md` | Árvore do app (FINAL) | 00_contexto | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/08-momentos-e-prevoo.md` | Momentos MONTADOS · Pré-voo · Auditoria | 01_extracao / 04_edicao | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/09-emendas-e-fabrica-de-edicao.md` | Corte dentro da frase · Fábrica de edição | 04_edicao | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/10-fluxo-edicao-assistida.md` | Fluxo de edição assistida | 04_edicao | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/11-nivel-avancado-e-receitas-de-video.md` | advanced-papel · split-video · gaming/split-uefn | 04_edicao / 07_avancado | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/12-vision-face-tracking.md` | Factory vision · track/1 · cameras[] | 07_avancado | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/13-logger.md` | Logger centralizado | 00_contexto | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/14-layout-de-campanhas-vigente.md` | Reorganização de pastas (vigente) | 00_contexto | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/15-layout-legado.md` | Layout padrão (LEGADO) · Dados fora do app (LEGADO) | — (histórico) | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/16-biblioteca-de-elementos.md` | Biblioteca de elementos | 00_contexto | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/17-pipeline-alvo-e-entrada-de-metodos.md` | Pipeline alvo · Regra de entrada · Riscos | 00_contexto | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/18-interludios-e-phases.md` | Interlúdios de motion · Fases narrativas | 05_interludios | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/19-receitas-podcast-e-regras.md` | Receitas de podcast · Regras de receita | 04_edicao | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/20-presets-e-camadas.md` | Presets e camadas | 04_edicao | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/21-seo-postagem.md` | IA SEO creator_v3/swarm post | 06_swarm | **movido em 2026-12-14** (monolito = ponteiro) |
| `arquitetura/22-scraper-e-descoberta-de-campanha.md` | (novo) bootstrap/scrape — PRD scraper-campanhas | 00_contexto | **ponteiro** (nasce apontando p/ PRD §7.12 + `app/scraper/README.md`) |
| `arquitetura/23-manual-operacional-agente.md` | (novo, 2026-12-15) manual operacional ponta a ponta coleta→submit CR, com tempos medidos da guillaume | 00_contexto / 10_workflow | **criado** (checklist executável; VERIFICAR marcados no texto) |
| `arquitetura/24-contas-da-marca-aquecimento-e-projeto-concat.md` | (novo, 2026-12-29) contas da marca do zero + aquecimento legítimo + conexão CR + projeto Concat da campanha (evidência kazlic) | 00_contexto / 10_workflow | **criado** (runbook replicável; sem segredos) |
| `arquitetura/25-bot-discord-e-servidor-consulta.md` | (novo, 2026-12-29) bot Discord read-only sobre prateleira publicada (Coolify/Docker, SQLite, cripto manual) — PRD `bot-discord` | scraper (22) / 00_contexto | **proposto** (nasce com o PRD; atualizar na implementação T1–T5) |

## Regras por fatia

1. Texto íntegro para `arquitetura/NN-*.md` (cabeçalho com origem); no monolito, título + ponteiro de 1 linha.
2. No mesmo passo: regenerar `architecture.indice.md`, rodar `indice_check.py` + `links.py --graph`, atualizar status aqui e no `arquitetura/README.md`.
3. Quem cita a seção pelo nome (ex.: `AGENTS.md` raiz → "Receitas de podcast") passa a apontar para o lar novo na mesma fatia.
4. Seções LEGADO (`15`) movem por último e nascem marcadas LEGADO — nunca voltam ao caminho de leitura.

## Correções de config do ICM junto da 1ª fatia (2026-12-14)

- `00_contexto/CONTEXT.md`: caminho de campanha ganhou o segmento `<tipo>` (`Cortes/<tipo>/<influenciador>/<campanha>/`, conforme `settings/paths.yaml`).
- Roteador `../AGENTS.md`: linha nova "Descobrir campanha nova / scrapar / baixar fonte" (antes a tarefa não tinha dono no ICM) e digest do monolito com o tamanho real.
- `04_edicao/CONTEXT.md`: receitas de podcast apontam para `arquitetura/19-…` em vez do índice do monolito.
