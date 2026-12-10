# CONTEXT.md — Swarm v4: nota, `moments.md` e `simple-plus` (06_swarm)

O swarm lê o episódio, acha **todos** os momentos com potencial, dá uma **nota** a cada um e entrega a lista ordenada em `documentos/moments.md`. Nada é vetado, votado ou aprovado por IA: o usuário escolhe os ids; os escolhidos saem em `simple-plus` com B-roll a cada ~5 s de fala.
Fonte de verdade: `app/ARCHITECTURE.md` (seções "IA - passo 1" e "Swarm v4"; linhas no índice `../00_contexto/architecture.indice.md`) e o PRD `docs/prds/swarm-simplificacao/`.

## Inputs
- `<campanha>/transcricao/<episodio>.json` (units) e `yt_meta.json` (capítulos do YouTube); `documentos/fontes.yaml` (episódios) e `REGRAS.md` (só a nota lê).
- `app/factories/agents/models/routing.json` — capacidade -> modelos (NVIDIA direto por padrão; OpenRouter só `:free`).
- `docs/planejamento/05_interludios/catalogo.md` + `tipos/*.md` — catálogo dos interlúdios (a motion/receita `standard-interludes` o usa; o comando `swarm interludes` foi removido em 2026-12-10).

## Como rodar (comandos sempre `clippia <comando> --compact`)
0. Atalho: `clippia workflow status --campaign <c>` mostra o próximo passo; `workflow run` faz as fases automáticas até `moments.md` e para. Os passos abaixo são o que ele chama por baixo.
1. `clippia swarm run --campaign <c> --episode <e|all> [--new [--fresh]]` → grafo `episode_map → pool → nota → moments`; escreve `runs/<data>_swarm/` e `<campanha>/documentos/moments.md`. Falha total = exit ≠ 0; falha parcial vira anotação.
2. O usuário lê `documentos/moments.md` (todos os momentos, nota desc, riscos só anotados) e escolhe os ids.
3. `clippia swarm make --campaign <c> --ids m003,m007 [--episode <e|all>]` → `clip.json` em `podcasts/simple/plus` + `cortes/<NNN Título>/_fontes/<v>/broll.md` (1 chamada por clipe). Sem material o render não roda (`broll_pendente`/`broll_lacuna`); `--ignore-broll` só por decisão do usuário.
4. Pré-voo (`/clip-preflight`, `clippia render --preflight-only`) → render só com OK do usuário → `clip-score`.
5. Comandos por clipe mantidos: `swarm post` (SEO), `swarm visual-plan`, `swarm visual`, `swarm make --recipes`.
6. Sem rede: `clippia swarm replay` (fixtures congeladas do Benavidez), `clippia swarm metrics`, `clippia swarm doctor`, `clippia llm-budget`.
- Artefatos: `.clippia/runs/<data>_swarm/<fase>.phase.json` (`swarm_phase/2`; runs antigos `<fase>.json`/`<fase>_fase.json` ainda são lidos por `core.atomicio.read_phase`, retomável por `input_sha1`), `moments.json` (`moments/1`) → `clippia clip --run <data>_swarm --moment m001`.
- Rascunho da IA ainda exige `/clip-preflight` e OK do usuário antes de renderizar. Custo = requisições (`--session-limit`), não US$.

## Processo (grafo `swarm.json`, 4 fases)
1. **episode_map** — 1 chamada: capítulos, pessoas, marcas, tom, candidatos (+ fichas com `--with-stories`).
2. **pool** — momentos por código (fichas + heurístico, fusão, pré-portão, IDs `m###` estáveis, nunca remove) + 1 chamada por capítulo sem momento (lacunas).
3. **nota** — espectador frio em lotes de 10: `nota_viral` 0-10, motivo e riscos; ordena por nota (nulos no fim). Sem veredito.
4. **moments** — sem LLM: `moments.json` + `documentos/moments.md` (todos os episódios; nunca sobrescreve arquivo do usuário).

## Roteador de modelos
- Por **capacidade** (`routing.json`), nunca por id fixo no código: `episode_map`, `moments_window`, `critic_cold_viewer`, `broll_plan`, `creator`, `visual_plan`, `vision_check`, `interlude_*`.
- Cadeia de no máximo 2 modelos por chamada, 1 reparo de JSON, timeout 120 s; modelos e limites mudam: `clippia llm-models-refresh --provider nvidia` e `clippia doctor`/`swarm doctor` mostram o estado.
- Orçamento por requisição (`llm_budget`: diário por campanha + sessão + 20 req/min); o plano de requisições é conferido antes da rede.

## Outputs
- `<campanha>/documentos/moments.md` — lista única, todos os momentos, nota desc (arquivo gerado pelo swarm).
- `cortes/<NNN Título>/_fontes/<v>/clip.json` + `broll.md` + `preflight.md` — clipe `simple-plus` e plano de B-roll por versão.
- `cortes/<NNN Título>/post.md` e `<clip>.post.json` — pacote de postagem (`swarm post`).
- `cortes/<NNN Título>/<receita>.mp4` — só depois do OK do usuário.

## Check
- `clippia test` verde (inclui `test_swarm_contrato_comandos.py`, `test_routing_orfas.py`); `clippia swarm replay --json` → exit 0, 0 requisição.
- `clippia prompts-check --compact` → 0 ERRO.
- `python docs/planejamento/_tools/links.py --graph` → 0 link quebrado; `python -I docs/planejamento/_tools/indice_check.py` → exit 0.
- `benchmark-swarm.md` é histórico (o `swarm benchmark` saiu na F8; a medição agora é `swarm metrics` + `swarm replay`).

## Próximas Stages
- **Advanced**: [07_avancado](../07_avancado/CONTEXT.md) — advanced-papel N3, style pack papel-meio-tom
- **Ferramentas**: [08_ferramentas](../08_ferramentas/CONTEXT.md) — adapters ffmpeg-skill, remocn, hyperframes-cli
- **Branches**: [09_branches](../09_branches/CONTEXT.md) — System Map para merge controlado
