# AGENTS.md — Roteamento ICM docs/planejamento/
> **Como usar:** Agente frio lê este arquivo → sabe em ≤2 reads onde ir para qualquer tarefa. Máx 60 linhas. Sem conteúdo, só ponteiros. **Regra de tokens:** leia o `.resumo.md`/índice ANTES do original; abra o original só com `Read offset/limit` na seção indicada. **Atualização ICM:** mudou comportamento/contrato/fluxo/comando? atualize o doc NN dono (`arquitetura/README.md` = índice e regra). **Edição de clipe novo = Concat via skill `concat` (caminho principal); fábrica/receitas = legado opcional congelado** — ver `../prds/apoio-ao-editor/prd.md` (D1).
## Digests (arquivos > 40 KB — nunca ler inteiros)
| Original | Leia antes |
|---|---|
| `docs/planejamento/_legacy/ARCHITECTURE.md` (10,0 KB, 110 linhas, **legado** — só ponteiros) | `arquitetura/README.md` (seção → doc NN) + `00_contexto/mapa-arquitetura.md` (seção → lar novo) + `00_contexto/architecture.indice.md` (seção → linhas do ponteiro) |
| `06_swarm/plano-openrouter-multifase.md` (94,1 KB) + `07_avancado/plano-avancado-clipe.md` (69,8 KB) | `06_swarm/plano-openrouter-multifase.resumo.md` + `07_avancado/plano-avancado-clipe.resumo.md` |
| `04_edicao/processo-replicavel-A.md` / `-B.md` (46,2/40,9 KB) | `04_edicao/processo-replicavel-A.resumo.md` / `-B.resumo.md` |
| `docs/prds/*.md` (~170 KB); `_archive/` (`nome-prd.md`, superado), `_inventory/` (`ICM-1A-inventory.md`, `ICM-1B-proposal.md`) | `docs/prds/prds.resumo.md`; **Histórico, fora do caminho de leitura**: não ler para tarefa corrente; caminhos citados lá podem estar velhos |
## Por Tarefa (onde vou para X)
| Tarefa | Pasta / Arquivo | O que tem |
|---|---|---|
| Entender pipeline geral | `00_contexto/CONTEXT.md` | Inputs, processo macro, outputs, checks transversais |
| Descobrir campanha nova / scrapar / baixar episódio-fonte | `../prds/scraper-campanhas/prd.md` + `00_contexto/CONTEXT.md` (seção Inputs) | Bootstrap automático (`app/scraper/`): snapshot, campanha, fontes, download, canais, capa; mapa da quebra do monolito em `00_contexto/mapa-arquitetura.md`, lar dos temas em `arquitetura/` (scraper: `arquitetura/22-scraper-e-descoberta-de-campanha.md`) |
| Coletar URL avulsa / aprovar / projetar campanha nova (`scraper collect/decide/promote/project`) | `arquitetura/23-manual-operacional-agente.md` §1 (+ `arquitetura/22-scraper-e-descoberta-de-campanha.md`) | collect com bypass de discover + CPM desconhecido ≠ abaixo do piso; decide com `--destino tipo/influenciador/campanha`; promote/project (fontes.yaml, REGRAS, `campanha.json`: `marca_dagua`, `postiz.group/platforms`, template `clip`); alias em `settings/campaigns.yaml` |
| Bot Discord / servidor de consulta de clipes (prateleira publicada, créditos, deploy) | `arquitetura/25-bot-discord-e-servidor-consulta.md` (+ PRD `../prds/bot-discord/prd.md`) | Coleta intocada no Windows (22/23 §1); servidor só lê cópia read-only via sync+heartbeat: 1 container (Coolify/Docker, discord.py, SQLite WAL), débito só com clips ≥1, cripto manual aprovado pelo operador, dead-man's switch no heartbeat |
| Postar clipe (Postiz grupo/plataformas; TikTok direto no Studio) | `arquitetura/23-manual-operacional-agente.md` §2 (+ `arquitetura/21-seo-postagem.md`) | `post-build` (fonte `post.yaml`, `--refresh` se stale) → `post-check` limpo → `post-send --confirm` (`--platforms` explícito é o caminho provado) → TikTok via browser (app Postiz não aprovado) → conferir `releaseURL` em `postiz posts:list` |
| Submeter no Content Rewards (<30 min) | `arquitetura/23-manual-operacional-agente.md` §2 | `scraper submit --campaign --url` existe mas falhou na guillaume (campo não achado) — caminho manual browser comprovado ("Enviar clipe" → textbox do link → "Li os requisitos" → conferir "Clipe enviado" por plataforma) |
| Medir/conferir clipe pronto (`clip-score`, `post-check`, frames) | `arquitetura/23-manual-operacional-agente.md` §3.4 | frames via ffmpeg `-ss` (guest em tela × host, hook legível, legenda sem colisão); TP>0 ⇒ override `audio.loudnorm.TP -3` no spec + nova versão |
| Manual operacional do agente novo canal/campanha (ponta a ponta) | `arquitetura/23-manual-operacional-agente.md` | Boot de sessão, coleta→transcribe→swarm→clip→post→CR, armadilhas pagas, gates do usuário, tempos medidos (guillaume) e comandos verificados × VERIFICAR |
| Criar/configurar contas da marca, aquecer e projeto Concat da campanha | `arquitetura/24-contas-da-marca-aquecimento-e-projeto-concat.md` (+ `23` §1) | Perfil browse dedicado + pareamento, FB/YT/X/IG/Google passo a passo com armadilhas, aquecimento legítimo (sem engajamento falso), conexão Content Rewards sem conta errada, bin do Concat; evidência kazlic 2026-12-29, sem segredos |
| Extrair cuts de episódio | `01_extracao/CONTEXT.md` | Transcrição 1×, sinais, LLM top-30 IDs, snap/padding, C## |
| Exportar para LosslessCut/DaVinci/CapCut | `02_exportacao/CONTEXT.md` | Pivô JSON → CSV/.llc/OTIO/FCPXML/SRT/draft_content.json |
| Definir/atualizar estilo da campanha | `03_estilo/CONTEXT.md` | Estudo referência → guia-de-estilo.md (medianas + qualitativo) |
| Estilo pessoal do editor (Concat, brainrot, manchetes, comentários) | `../../clipper/README.md` | `estilo-edicao.md` (execução) + `retencao-brainrot.md` (sinais/manchetes/share); títulos seguem `03_estilo/titulos-cadeia-de-pensamento.md` |
| Editar clipe (preflight → render → audit → score) | `04_edicao/CONTEXT.md` | 4 passos, recipe.json, preflight.md, clip-audit, clip-score. **Caminho principal p/ clipe novo = Concat (skill `concat`); fábrica acima é o legado** — `../prds/apoio-ao-editor/prd.md` |
| Postagem/SEO do clipe (`post.yaml`, `post-build`/`post-check`, `swarm post`) | `arquitetura/21-seo-postagem.md` | fonte única `_fontes/post.yaml` (post/1); `post.md` derivado; `post-seo` alias deprecado |
| Usar/criar interlúdio reutilizável | `05_interludios/catalogo.md` | 5 tipos + `tipos/*.md` (stat-counter, quote-torn, photo-collage, headline-stack, timeline-ruler) |
| Rodar o fluxo de ponta a ponta / saber o próximo passo | `arquitetura/06-principios-e-portas.md` (seção "Orquestrador `clippia workflow`") + `../prds/workflow-desacoplado/prd.md` | `clippia workflow status`; fases em `app/factories/workflow/fases.json`; regra de nome `<id>.phase.json`; porta `edit/api.py`. Reduzir minutos humanos por vídeo: `../prds/workflow-eficiencia/plano-implementacao.md`. **Testar campanha real até `moments.md`, registrar bug do workflow, pegar item da fila de subagentes: `../prds/workflow-eficiencia/workflow-vivo.md`** (protocolo de rodada, bugs `WV-xx`, fila `V-xx` por faixa de arquivo, cronômetro, PRs abertos) |
| Rodar/entender swarm (Swarm v4: nota → `documentos/moments.md`) | `06_swarm/CONTEXT.md` | episode_map → pool → nota → moments; `swarm make --ids` (simple-plus + `broll.md`), `post`, `visual-plan` |
| Advanced-papel (N3, C23+) | `07_avancado/CONTEXT.md` | Style pack papel-meio-tom, 3 camadas, 28 elementos, 18 beats, A/B split-cards |
| Usar ffmpeg-skill / remocn / hyperframes-cli | `08_ferramentas/CONTEXT.md` | Adapters, recipe.json engine, paridade SSIM, fallback internal |
| Integrar branch feature | `09_branches/impact-index.md` | Matriz branch × arquivos/contratos; `objects/`, `verbs/` |
| Workflow dev+use (CI, worktree, release) | `10_workflow/CONTEXT.md` | Main protegido, feature=stages, worktree isolado, tags release |
| Criar receita nova | `04_edicao/CONTEXT.md` + `arquitetura/01-factory-e-comandos.md` (seção "Convenção de factory") + `arquitetura/19-receitas-podcast-e-regras.md` (seção "Receitas de podcast") | `clippia recipe <nome>` mostra a resolvida |
| Validar links / grafo / índice | `_tools/links.py --graph`, `_tools/indice_check.py`, `_tools/viz.py`, `_tools/index.py` | 0 broken links; linhas do `architecture.indice.md` batem com o original |
| Biblioteca de efeitos (criar/usar efeito) | `../prds/effects-library/prd.resumo.md` | `clippia effects index`; plano/gates na mesma pasta; IA nunca roda `clip-review`/`gatilhos-approve` |
| Economia de tokens / manutenção ICM | `../prds/icm-economia-tokens-prd.md` | Baseline, requisitos R1-R9, check anti-envelhecimento |
## Por Papel ICM (onde estão os arquivos)
| Papel | Onde procurar |
|---|---|
| **Contract** (inputs/processo/outputs/check obrigatórios) | `00_contexto/`, `01_extracao/`, `02_exportacao/`, `04_edicao/`, `07_avancado/`, `09_branches/`, `10_workflow/` |
| **Factory** (receitas, padrões, heurísticas, planos estáveis) | `01_extracao/`, `04_edicao/`, `05_interludios/`, `06_swarm/`, `07_avancado/`, `08_ferramentas/` |
| **Product** (snapshots execução, benchmarks, catálogos gerados) | `05_interludios/`, `06_swarm/`, `07_avancado/` |
| **Catalog** (roteamento, índices) | `AGENTS.md` (este), `00_contexto/CONTEXT.md`, `_tools/index.py` |
## Referência Rápida — Arquivos-chave por Stage
| Stage | Contract (CONTEXT.md) | Factories Principais | Products |
|---|---|---|---|
| 00 Contexto | `00_contexto/CONTEXT.md` | `elicitacao-fluxo-video.md`, `elicitacao-campanha-emiru.md` | `../prds/unified-reformulation-prd.md`, `mvr-reach-emiru.md` |
| 01 Extração | `01_extracao/CONTEXT.md` | `selecao-heuristica-ia.md`, `padroes-retencao.md`, `elicitacao-selecao-cards.md` | `auditoria-erros-selecao.md` |
| 02 Exportação | `02_exportacao/CONTEXT.md` | `02-exportacao-editores.md` | — |
| 03 Estilo | `03_estilo/CONTEXT.md` | `metas.json`, `marcas_bloqueadas.json`, `guia-de-estilo.md` | — |
| 04 Edição | `04_edicao/CONTEXT.md` | `fluxo-edicao-assistida.md`, `processo-replicavel-A.md`, `processo-replicavel-B.md`, `plano-editor-factory-estilos.md` | — |
| 05 Interlúdios | `05_interludios/CONTEXT.md` | `catalogo.md` + `tipos/*.md`, `plano-interludios-motion-c14.md` | `interludios-swarm-C24.md` |
| 06 Swarm | `06_swarm/CONTEXT.md` | `plano-openrouter-multifase.md`, `elicitacao-swarm-utilidade.md`, `selecao-heuristica-ia.md` | `openrouter-modelos-free.md`, `benchmark-swarm.md` |
| 07 Avançado | `07_avancado/CONTEXT.md` | `plano-avancado-clipe.md`, `camera-facetracking-webcam.md` | `plano-avancado-C24.md` |
| 08 Ferramentas / 09 Branches / 10 Workflow | `08_ferramentas/CONTEXT.md`, `09_branches/CONTEXT.md`, `10_workflow/CONTEXT.md` | `ffmpeg-skill.md`, `remocn.md`, `hyperframes-cli.md` / `objects/*.md`, `verbs/*.md` / `impact-index.md` | — / — / — |
