# app — arquitetura

Fábrica de clipes reutilizável entre campanhas. **O `app/` é a casa de tudo**: não existe `scripts/`. Ferramenta nova nasce aqui como
**factory** (`app/factories/<nome>/` com `factory.json` contrato `factory/1` + `cli.py` com `register(sub)` + código) e vira comando do `app/run.py` sozinha (descoberta automática).
Primeira rodada (2026-11-30): descoberta de momentos **só por texto**, sem edição.

## Convenção de factory (desacoplagem em 3 passos: TODOS FEITOS)
- **Factory** = pasta `app/factories/<nome>/` com `factory.json` (contrato `factory/1`, definido e validado em `cli/factory_contract.py`), `cli.py` com
  `def register(sub)` e o código. Funções puras separadas da E/S, para testar sem modelo/rede.
  Campos de `factory.json`: `schema:"factory/1"`, `nome` (= nome da pasta), `camada`, `descricao`, `entradas`, `saidas`, `versao` e `comandos` (os subcomandos que o `register` cria).
- **Passo 1 (FEITO):** `scripts/` eliminado; `transcribe`, `cutout` e `words` viraram factories; `make_clip.py`/`rank_candidates.py` apagados.
- **Passo 2 (FEITO):** `run.py` fino -> `cli/main.py`; `cli/registry.py` DESCOBRE `factories/*/cli.py` (lista as pastas com `factory.json`, importa
  `factories.<nome>.cli`, chama `register(sub)`). Sem lista manual. Falha com mensagem clara se: pasta com `cli.py` sem `factory.json` (ou o inverso), JSON fora do
  contrato, dois comandos com o mesmo nome (o erro diz as duas factories), ou `register` criar comandos diferentes dos declarados em `comandos`.
  O antigo `factories/cli.py` de 600 linhas foi quebrado: cada `cmd_*` e seu subparser moraram na factory dona, sem mudar nome, argumento nem saída.
- **Passo 3 (FEITO):** `factories/core/` virou `app/core/`; os pacotes `editing/` e `factories/clipping/` viraram UMA factory, `factories/edit/` (motor + comandos + `recipes/` + `styles/`);
  `factories/moments/prompts/` virou `app/prompts/`. Shims removidos (`factories/cli.py`, reexport de `factories/reference/__init__.py`); não há mais caminho antigo.
  Prova: o `--help` de cada subcomando ficou byte-idêntico; só a ORDEM dos comandos no `--help` geral mudou (a pasta `clipping` virou `edit`, e a ordem é alfabética por factory:
  `cutout` agora vem antes de `clip`). `clip-score`, `words` e `render --preflight-only` deram o mesmo resultado; receitas, vendor do GSAP e o prompt têm sha1 idêntico ao de antes.
- **Dependências entre camadas (a lei):** `cli -> factories -> core`. O `core/` não importa `factories` nem `cli`; uma factory nunca importa o `cli.py` de outra (nem a camada `cli/`);
  importar código de domínio de outra factory (ex.: `factories.assets.manifest`) é permitido. Guardado por `tests/test_arquitetura.py` (varre os imports por AST, inclusive os preguiçosos).
  Consequência: `core.units_index.units_for` exige o estágio `units` já registrado; quem chama faz `from factories import stages  # noqa` (a CLI já importa todas as factories antes).
- **Adicionar uma factory nova (3 passos):** (1) criar `app/factories/<nome>/` (+ `__init__.py` se tiver código); (2) `factory.json` com os campos acima e a lista de `comandos`;
  (3) `cli.py` com `register(sub)` criando os subparsers (`sub.add_parser("comando")`; `core.cliargs.add_campaign_args(sp)` dá `--campaign/--episode`) e
  `sp.set_defaults(fn=cmd_x)`. Nada mais: o comando aparece em `app/run.py --help`.
- **Helpers compartilhados:** `core/units_index.units_for(c, episode)` (unidades cacheadas do episódio, usado por moments, eval, stages e edit) e `core/cliargs.add_campaign_args`.
  Ficam no `core/` para que nenhuma factory dependa da camada de CLI. `test` é comando do núcleo (`cli/main.py`).
- **Decisão `units`/`align`:** continuam na factory `stages/` (que guarda o código dos dois estágios); `stages/cli.py` registra os 2 comandos.
- **Onde vivem os dados:** prompts em `app/prompts/` (`<nome>_v<N>.md`; hoje só `moments_v1.md`, carregado por `factories/moments/llm.py`); receitas em
  `app/factories/edit/recipes/<tipo>/<nome>/recipe.json`; estilos visuais e o GSAP embutido em `app/factories/motion/styles/` (`_vendor/gsap.min.js`); goldens de teste em `app/tests/golden/`.
- **Próxima fase (swarm de IA via OpenRouter, `docs/planejamento/06_swarm/plano-openrouter-multifase.md`):** cada agente entra como factory em `app/factories/agents/<nome>/`
  (mesmo contrato `factory/1`) e seus prompts em `app/prompts/` (o `prompt_store` nasce lá). Nenhum prompt inline no código.

### Comandos por factory
| factory | comandos | código |
|---|---|---|
| `moments` | find, llm-prepare, llm-ingest, signals | `moments/cli.py` (+ `signals.py`: motor de áudio) |
| `eval` | eval, blind, score | `eval/cli.py` |
| `stages` | units, align | `stages/cli.py` |
| `assets` / `download` | assets-scan, assets-check, assets-find, assets-fetch / download-episode, download-asset | `assets/cli.py` / `download/` (porta `Downloader` + adaptador yt-dlp; episódio em `bruto/`, asset em `cortes/C##/assets/` com sidecar `video-meta/1` e folha de quadros) |
| `reference` | ref-add, ref-analyze, ref-style | `reference/cli.py` + `reference/reference.py` |
| `edit` | clip, render, seams, clip-score, post-seo | `edit/cli.py` (+ `helpers.py`: pré-voo e scorecard; o motor e os dados na mesma pasta) |
| `audit` | clip-audit | `audit/cli.py` + `audit/audit.py` (agrega pré-voo/score/spec em `errors/1`) |
| `transcribe` / `cutout` / `inspecao` | transcribe / cutout / words | `<nome>/cli.py` |
| `agents/models` | llm-models-refresh, llm-ping, prompts-check, llm-budget, llm-task-smoke | `factories/agents/models/` (grupo `agents`: subpasta = factory, módulo `factories.agents.<nome>`) |
| `agents/swarm` | swarm-run, swarm-status, swarm-approve, swarm-visual, swarm-benchmark | `factories/agents/swarm/` (runner de fases, `swarm.json`, agentes em `agentes/`) |
| núcleo (`cli/main.py`) | test | sem factory |

## IA (OpenRouter, SÓ modelos gratuitos) - passo 1 (2026-11-30)
- **Camadas:** `core/llm_client.py` (transporte urllib, transporte injetável, retry/backoff 429/5xx, `mask` da chave, saída JSON com 1 reparo), `core/llm_catalog.py` (catálogo público, regra "gratuito"),
  `core/llm_budget.py`, `core/llm_cache.py`, `core/prompt_store.py`; a factory `factories/agents/models/` traz o roteador (`router.py` + `routing.json`, `routing/1`) e os comandos.
  `cli/factory_contract.GRUPOS = ("agents",)`: pasta-grupo sem factory.json; cada subpasta é uma factory (nome = subpasta, import `factories.agents.<nome>`).
- **Só gratuito:** modelo precisa ter id `:free`, pricing prompt/completion == 0 no catálogo em cache e saída só texto; senão `NotFreeModel` ANTES de qualquer rede (catálogo ausente também recusa).
- **Ordem de cada chamada:** gratuito? -> cache (`<campanha>/.cache/llm/<sha1>.json`; chave = modelo + prompt_id + sha1 do prompt + entrada normalizada + parâmetros; hit = 0 requisição) -> chave -> orçamento
  (`budget.json` atômico: 1000/dia, sessão 150 por padrão `--session-limit`, 20 req/min; cada tentativa de rede conta) -> POST com `provider.data_collection="deny"` (`OPENROUTER_DATA_COLLECTION=allow` libera).
  O arquivo de cache grava `latency_s`, `origin_run` e `origin_ts`; no hit, `LLMResult.cache_origin`/`cache_latency_s` dizem de qual run e quanto a chamada custou originalmente (cache antigo sem esses campos aparece como origem desconhecida, nunca inventa custo).
- **Chave:** `OPENROUTER_API_KEY` do ambiente ou do `.env` (lido só pelo código, uma variável); nunca em log/erro/cache. Só texto sai da máquina.
- **Roteador:** `pick(capability, catalog, exclude)` puro; pula modelo que sumiu/ficou pago/gera mídia/sem `tools`; Nemotron (NVIDIA) primeiro nas capacidades de tools e JSON, depois os demais free.
- **Prompts:** `prompt_store.load(id)` (frontmatter id/version/task/inputs/output_schema; `moments_v1.md` fica sem frontmatter, metadados em `app/prompts/index.json`); `prompts-check` valida e avisa de prompt embutido em código.
- **Limite conhecido:** modelos `:free` exigem provedores que podem treinar com os prompts; com `data_collection=deny` (ou a opção de privacidade da conta em https://openrouter.ai/settings/privacy) o OpenRouter devolve 404 "No endpoints found matching your data policy".

## IA - passo 2: orquestrador do swarm + camada de análise (2026-11-30)
- **Runner** (`factories/agents/swarm/runner.py`, grafo `swarm.json` = `swarm/1`): fase -> agente (módulo em `agentes/`: `VERSION`, `PROMPTS`, `run(ctx)`) -> capacidade do roteador -> entradas -> `gate` opcional.
  Cada fase grava `runs/<data>_swarm/<fase>.json` (`swarm_phase/2`, atômico): `input_sha1` (agente+versão+sha1 dos prompts+params+units+saídas das entradas), `data_sha1`, modelos usados, `calls` (prompt, sha1, modelo, trilha de fallback, `cache_origin`), `requests`, `wall_s`, `exec` (`fresh|cache_hit|mixed|vazio` + `net_requests`, `cache_hits`, `wall_s_real`, `wall_s_origin`, `origin`) e `data`. Leitor aceita `swarm_phase/1` (run antigo: `exec` desconhecido, cache deduzido dos `calls`).
  `runs/<run>/run.json` (`swarm_run/1`) guarda campanha, episódio, `units_sha1`, sha1 do grafo, provider, `cache_ns`, `fresh` e `parent_run` (o run anterior quando `--new`).
  **Retomável:** `input_sha1` igual = fase pulada (0 requisição); mudou = refaz a fase e as seguintes (o cache por sha1 do cliente ainda evita requisição repetida).
  **Semântica de run/cache:** `swarm run` retoma o último run com fase; `--new` cria run novo e refaz as fases (chamadas iguais são `cache_hit`); `--new --fresh` usa namespace novo `cache/llm/ns-<run>/` para medir custo real (nada é apagado; catálogo e budget continuam na base); `--run R` retoma R e é exclusivo com `--new`.
  **Resumo honesto:** o fim do run imprime `execução real: N req / T s · reaproveitado: M chamadas (≈ X s originais) · fases puladas: K`; se nada rodou, avisa em vez de fingir sucesso. `swarm status` mostra o `exec` de cada fase (e a origem/custo do cache hit). `swarm migrate-paths --run R [--apply]` reescreve caminhos absolutos antigos para relativos (dry-run por padrão).
  **Portão humano:** fase com `gate: true` grava `<fase>.gate.md` e PARA; dependentes só rodam após `swarm-approve <fase> [--ids k001,...]` (`<fase>.approved.json`, preso ao `data_sha1`: refazer a fase invalida a aprovação).
  `core/llm_setup.make_client` monta o cliente (timeout 300 s para o episódio inteiro). Custo = requisições (`--session-limit`).
- **Fases:** `episode_map` (capacidade `episode_map`, 1 chamada com as ~800 unidades; capítulos, pessoas, marcas, tom, candidatos amplos) -> `moment_finder` (os 3 primeiros modelos distintos de `moments_discover`, cada um com fallback próprio que nunca cai em outro votante;
  cada voto passa por `moments.llm.ingest` = mesma validação do método C; consenso por sobreposição >= 50% das unidades tocadas; `votes` = nº de modelos) -> `critic` (rodada 1: crítico frio = 2º modelo, revisa todos numa chamada; rodada 2: árbitro = 3º modelo decide `aprovado|ajustar|rejeitado`;
  riscos nos códigos do pré-voo: referente_ambiguo, pronome_sem_referente, imagem_negativa, marca_no_texto, patrocinio... + riscos que o código detecta via `compliance.text_findings`) -> PORTÃO -> `assemble` (sem LLM).
- **Artefatos:** `episode_map/1`, `finder/1` (voters, clusters com `votes`, `members`, `moment` moments/1), `critic/1` (candidates com verdict/justification/risks/adjust). **Saída final `runs/<data>_swarm/moments.json` = `moments/1`** (flags: swarm_cluster, votes, n_voters, verdict, riscos, ajuste), então `clip --run <data>_swarm --moment m001` -> pré-voo -> render funciona sem mudança. A IA só devolve IDs de unidade; segundos são do código.
- **Pendente (passo 3):** textos/títulos/cartões, revisão de regras, visão pós-render, benchmark de modelos, ajuste automático dos `ajustar`.

## IA - passo 2b: swarm v2 (2026-11-30, a partir de `docs/planejamento/06_swarm/elicitacao-swarm-utilidade.md`)
- **Duração ÚNICA:** fonte = `core/contracts.DUR_MIN/DUR_MAX` (25-60 s), `HOOK_MAX_S` (3,5 s) e `dur_pref`. `core/prompt_store` injeta `{DUR_MIN}`, `{DUR_MAX}`, `{HOOK_MAX}` e `{DUR_RULE}` (parágrafo único de `prompts/dur_rule_v1.md`) em QUALQUER prompt (variáveis globais, não precisam constar em `inputs`);
  episode_map, moment_finder, critic e arbiter (todos v2) dizem a mesma janela e a mesma prioridade para ~60 s ("só se a retenção se mantém"). Segundos são checados só pelo código; mudou a janela/regra -> `globals_fingerprint()` refaz as fases. `moments_v1.md` (método C, sha1 congelado) ainda tem o "25 a 45" antigo.
- **Gancho por ID** (`agentes/hook.py`): a IA devolve `hook_uid` (+ `hook_words` opcional, índices de palavra); o código monta a parte `hook`, recorta a frase literal (do texto das unidades) e aplica o limite: mantém / recorta janela de unidades / troca por opção de gancho da ficha / mantém com AVISO se até `HOOK_MAX_S + HOOK_TOL_S` (0,6 s; `flags.gancho.aviso`) / descarta (`hook_longo`). Some `hook_nao_literal`. Recorte DENTRO de uma unidade exigiria `parts` com palavra inicial/final (não existe; pendente).
- **Retenção por código** (`agentes/retention.py`, função pura, 0 requisição): nota 0-1 = pace, pauses, fillers, hook_density, hook_size, payoff (pesos e `min_score` em `swarm.json` -> `params.retention`). O bônus `dur_weight * dur_pref(dur)` no `rank_eff` do cluster só vale se nota >= `min_score`; a nota e os componentes vão em `cluster.retention` e no gate. As faixas de pace são hipótese até haver correlação com o julgamento cego.
- **episode_map v2 = fichas** (`episode_map/2`, `stories[]`): narrador, `referents`, `context_missing`, `hook_options` (IDs), `payoff_uid`, `risks` (códigos do pré-voo). Conferência em código: IDs dentro da faixa; nome da pessoa no texto de `first_uid` (corrige/zera); ganchos faltantes preenchidos pelo código; **narrador x câmera** (`agentes/speakers.py`: câmera ativa no meio das unidades amostradas via `edit/camera.classify`, cache `.cache/swarm/speakers_<sha1>.json`; `narrator_check.status` ok|inconsistente|nao_verificado; inconsistente aparece no `brief()` como «CONFERIR»). `brief()` (fichas, não resumos) é o contexto fixo de finder, crítico e árbitro.
- **Árbitro forte + regra dura** (`agentes/critic.py`): capacidade própria `swarm_arbiter` no `routing.json` (nemotron-3-ultra-550b primeiro); o crítico usa outro modelo. Risco detectado pelo código (`compliance.text_findings`: marca_no_texto/japones/menciona_ia; regras do pré-voo sobre o roteiro: pronome_sem_referente/referente_ambiguo/patrocinio) nunca sai da lista (`merge_risks`) e impede `aprovado` (`aggravate`: piso `ajustar`; o árbitro só pode subir). Auditoria em `critic.regra_dura`.
- **Paralelo:** votantes do moment_finder em `ThreadPoolExecutor`; `core/llm_budget.Budget.charge` ganhou lock (contador de sessão/dia e janela de 20 req/min são compartilhados); fallbacks dos votantes são rotacionados para não colidir.
- Artefatos novos: `finder/2` (`metrics`: votos recebidos/válidos, descartes, `dur_candidatos`), `critic/2` (`dur`, `retention`, `code_risks`, `riscos_restaurados`). `moments.json` ganha `flags.retencao` e `flags.gancho`.

## IA - passo 3: criação, revisão, visão e benchmark (2026-11-30)
Grafo (`swarm.json`): `episode_map -> moment_finder (+fit embutido) -> critic -> [PORTÃO] -> moments` e, em paralelo ao portão, `critic -> fit -> creator -> rules_reviewer -> (visual_check opcional)`.
- **Soft gate** (`runner.py`): fase com `soft_gate: ["critic"]` roda SEM aprovação em modo PROVISÓRIO (lista de trabalho = vereditos aprovado/ajustar; `provisional: true` na saída; `agentes/common.selected`). Aprovado o portão, a fase refaz (chamadas LLM iguais saem do cache). `optional: true` só roda com `swarm-run --with <fase>`. O runner não para mais no portão: pula as fases bloqueadas (`moments`) e segue nas soft. `moments` continua exigindo `swarm-approve critic`.
- **`fit` (código puro, 0 req; `agentes/fit.py`)**: ajusta duração a 25-60 s. Longo: corta (`drop` da parte) unidades de baixo valor (muleta, repetição, sem gancho), nunca hook/payoff, negação/ressalva, nem a 1ª menção de cada pessoa do mapa; 1ª passada só em emenda limpa (frase fecha em ponto), 2ª relaxa e avisa; máx. 6 cortes. Curto: estende com vizinhas coerentes (sem pausa > 1,5 s, sem patrocínio, história <= 120 s), escolhendo o passo que mantém a retenção; depois do mínimo só estica se a nota NÃO cai. Registra `acoes` (unidade, motivo, retenção antes/depois), passa por `validate_moment`. É chamado no `moment_finder` ANTES do `ingest` (`prepare`; param `fit_enabled`), de modo que o que antes era descartado por duração vira candidato, e como fase `fit` sobre a lista de trabalho.
- **`creator`** (`agentes/creator.py`, prompt `creator_v1`, capacidade `creator`): 1 requisição para todos. Pacote por candidato: 3 títulos, descrição, tags (+ `CampaignPolicy.hashtags_base`), `cta_question`, texto de gancho, plano `split_cards/1` + `interludes/1` (tipos do catálogo motion; âncoras por `say`, nunca segundos). O código valida com `compliance.text_findings/cta_errors`, `cards.validate_items/resolve/quote_ok` e `render.interlude_windows` (a MESMA validação do render: podcast visível >= 60%, gancho e payoff livres, rótulos A-Z, quote literal), e descarta o que reprovar (`descartes` com motivo). Os melhores viram rascunho `cortes/C##/_fontes/clip-ai-draft.json` (C## do julgamento cego que cobre o momento, senão o próximo livre) e passam por `render --spec ... --recipe podcasts/standard-interludes --preflight-only` (nada é renderizado; o roteiro do pré-voo vai para `runs/<run>/creator_preflight/C##/`); só entram em `drafts` os sem ERRO. Saída `creator/1`.
- **`rules_reviewer`** (prompt `rules_reviewer_v1`, capacidade `rules_review`): 1 requisição; devolve achados (referente ambíguo, imagem negativa, marca, patrocínio, pronome sem referente, contexto faltando) que se SOMAM aos do código (riscos de código do critic + ERRO/AVISO do pré-voo do rascunho). REGRA DURA no código (`merge`): achados de código entram primeiro e nunca saem; o `bloqueia_render` vem só do código; achado da IA vira `REVISAR`, nunca ERRO. Saída `rules_review/1` com a prova (`codigo_preservado`).
- **`visual_check`** (prompt `visual_check_v1`, capacidade `vision_check`, atrás de flag): `ffmpeg` extrai ~10 JPEG de 540 px; SÓ imagens vão ao modelo free com `input_modalities` contendo `image` (o roteador filtra por `req.input_modalities`; `LLMClient.complete(images=[...])` recusa modelo sem imagem, cache inclui o sha1 dos quadros). Saída booleana validada por quadro + `overall`; os achados são calculados pelo código a partir dos booleanos. Comando avulso `swarm-visual [--video mp4]` (padrão C14 standard-interludes-b); fase opcional `--with visual_check`.
- **`swarm-benchmark`** (`benchmark.py`, 0 req): cobertura da prata (item >= t_min tocado por candidato), rótulos (nota média, nota 2 achados), duração, votos válidos, tempo e requisições por fase, para os runs do swarm (clusters, critic, aprovados, pós-fit), heurístico e COMBINAÇÃO; lista inconsistências prata x rótulos sem escolher lado; evidência por modelo para o roteador. Grava `runs/<run>/benchmark.json` e `docs/planejamento/06_swarm/benchmark-swarm.md`.
- Contratos novos: `fit/1`, `creator/1`, `rules_review/1`, `visual_check/1`, `swarm_benchmark/1`. Prompts novos: `creator_v1`, `rules_reviewer_v1`, `visual_check_v1`. Roteador: capacidades `creator`, `rules_review`; `vision_check` agora exige entrada `image` e a ordem é nemotron-3.5-super-vl, gemma-4-31b (medido em 2026-11-30: gemma deu HTTP 429 após 4 tentativas, nemotron respondeu de primeira; 1 amostra, revisar). Rascunhos: o C## do candidato fica em `runs/<run>/creator_ids.json` (re-rodar reutiliza). Achado real do pré-voo nos rascunhos `standard-interludes`: `logo_no_quadro` (quando a campanha define `logo_boxes`) reprova qualquer clipe com o Zach ou a câmera wide no quadro; só clipes enquadrados no Briggs (como o C14) passam. Isso é a regra do projeto (standard só sem logo), não defeito do creator.

## IA - passo 4: `visual_planner` e `swarm-make` (2026-12-01; o criativo do nível avançado sai do Claude e vai para os modelos free)
- **`visual_planner`** (`swarm/agentes/visual_planner.py`, prompt `visual_planner_v1`, capacidade `visual_plan` do `routing.json`: nemotron-3-ultra-550b, super-vl, lightning, demais free). Entrada: clip.json draft + roteiro tocado (palavras na ordem de reprodução, com o tempo só como medida de ritmo) + ficha da história (`episode_map`) + REGRAS da campanha (injetadas por `Ctx.ask`; cada campanha é independente) + **vocabulário extraído por código** de `motion/elements.REGISTRY` (nomes, params, padrões por regex no fonte) e de `advanced.py` (sons, entradas, `on`) + sprites da receita + 2 exemplos few-shot (`swarm/exemplos/visual_plan_C23|C24.json`, planos do Opus compactados; o exemplo do PRÓPRIO clipe é omitido para não vazar o gabarito). Saída: `visual_plan/1`; a IA nunca devolve segundos (só `say` literal; `t_ref/at_src/until_src` são removidos por `normalize`).
- **Validação em código (`visual_planner.check`)**: elemento/param/som/motion do vocabulário, `say`/`from_say`/`until_say`/`pouso_em_say` achados nas palavras TOCADAS (`resolve.find_phrase_played`), box na mesa (y0 >= 960 para `under`), texto cabe no box (heurística por fonte), texto só com fala literal/fato da ficha/título (com abreviações 1ST/KO e plural), marca/IA/japonês/hashtag (`compliance` com as marcas da campanha), `advanced.resolve/validate`, `preflight.advanced_findings` (podcast visível >= 60%, rosto, marca d'água), `build_html` roda de verdade (parâmetro faltando = ERRO `elemento_quebra`) e **evento visual a cada <= 2,5 s** (a mensagem de erro cita as palavras ditas no buraco). Calibrado: o plano do Opus do C24 passa com 0 ERRO.
- **Loop de reparo**: por modelo, até 1 + 3 requisições (a lista de erros volta ao modelo junto do plano reprovado); esgotou com erro -> o próximo modelo da cadeia parte do melhor plano reprovado (máx. 3 modelos por vaga). **Modo N candidatos** (`--candidates N`): N vagas com modelos DIFERENTES; escolhe por `key_of` = (nº de ERROS, -elementos distintos, menor buraco visual, -nº de itens até 30) e registra as notas no `.md`.
- **`swarm-visual-plan --campaign C --clip C## [--candidates 3] [--out nome]`**: lê `cortes/C##/_fontes/clip-ai-draft.json` (ou `clip.json`), grava `_fontes/clip-adv-swarm.json` (draft + `visual_plan`, recipe `podcasts/advanced-papel`, sem `interludes/split_cards`, `hook: []`) + `clip-adv-swarm.md` (escolhido, candidatos, textos de tela, avisos).
- **`swarm-make --campaign C [--run R] [--ids k001,k003 | --clips C24,C25] [--recipe R] [--render] [--visual] [--version s] [--candidates N]`** (`swarm/make.py`): para cada clipe encadeia `fit -> creator` (fases do grafo, retomáveis, portão do critic intocado, modo provisório) -> `visual_planner` (só se a receita for `advanced-papel`) -> `render --preflight-only` (ERRO bloqueia) -> `--render`: render local (espera outro render terminar) -> `clip-score` -> `--visual`: `visual_check` (1 requisição). Falha de um passo/clipe não derruba os outros; estado por clipe em `runs/<run>/make/<C##>.json` (preso ao sha1 do rascunho + flags: repetir = 0 requisição e MP4 reaproveitado). Resumo único: `runs/<run>/RESULTADO.md` + `resultado.json` (status, motivos de reprovação, caminhos dos MP4/.md, requisições gastas). Contratos: `swarm_make/1` (resultado.json), `visual_plan/1` (plano), `visual_plan_example/1` (exemplos).

## IA - seleção v3: pré-portão de código, campos de campanha e prompts v3 (2026-12-01, `docs/planejamento/01_extracao/elicitacao-selecao-cards.md`)
**Decisão do usuário:** a SELEÇÃO não filtra por risco. Os melhores cortes chegam ao portão e o usuário decide. `imagem_negativa` (e referente/pronome/marca/patrocínio curto) são ANOTAÇÕES (unidade + correção sugerida) no `critic.gate.md`, nunca veto, voto ou ranking; os ERROS do pré-voo do `render` continuam sendo do render. Só falha OBJETIVA rejeita: duração fora de 25-60 s, ID inválido, trecho em faixa excluída/anúncio inteiro (`critic.objective_failure`; qualquer `rejeitado` sem falha objetiva vira `ajustar` e guarda `verdict_do_arbitro`). `top_candidates` 28 (critic em lotes de `critic_batch` 10; todos chegam ao gate, ordenados por votos + heat).
- **Campos de `campanha.json`** (`core/campaign_cfg.py`; cada campanha independente): `t_min` (0 = episódio inteiro; Briggs 434, Caleb 0; o `swarm.json` não tem mais t_min do Briggs), `perfil` (vira `{PERFIL}` nos prompts v3), `imagem_negativa_criterio` (NOTA informativa; `{CRITERIO_IMAGEM_NEGATIVA}`), `speaker_aliases` (narrador -> rótulo de câmera; saiu do `swarm.json`), `exige_apresentador` + `apresentador` (+ `apresentador_min_share`, 0,2: "Caleb em quadro"), `peso_60s` (peso em votos do bônus perto de 60 s; ausente = NEUTRO, `dur_weight` 0 e `dur_rule_v2`), `swarm` (sobrescritas de params). `campaign_cfg.swarm_params` mescla com o `swarm.json`; o fingerprint das fases inclui perfil/critério/apresentador. `Ctx.ask` injeta `PERFIL` e `CRITERIO_IMAGEM_NEGATIVA` em todo prompt.
- **Entrada filtrada** (`evidence.annotated_units(c, idx, t_min, excl)`, `moment_finder.finder_input`): episódio SEM o trecho antes do `t_min` e SEM as faixas de `exclusoes.json` (viram a linha `[faixa excluída da campanha ...]`); voto que ainda toque região bloqueada é descartado (`faixa_excluida`/`antes_do_t_min` em `descartes`) ANTES do crítico. Few-shot: `moment_finder` passa `examples` (`agentes/fewshot.py`, `<campanha>/avaliacao/fewshot.json`; Briggs: 3 cortes manuais do `.llc` em 0-434 s, fora da prata avaliável; Caleb: nenhum).
- **Fichas <= 110 s** (`episode_map.cap_story`): ficha acima de `STORY_MAX_S - 10` é cortada em volta do `payoff_uid` (ou os primeiros 110 s sem payoff); ficha que cruza região bloqueada fica com a maior sequência livre (`trim_blocked`); registro em `stories[].ajuste_codigo` e `descartes.fichas_cortadas_110s`.
- **Pré-portão** (`agentes/pregate.py`, 0 requisição, chamado pelo `moment_finder` em cada cluster antes de ordenar; tenta as outras versões do cluster se uma falhar): detecta `pronome_sem_dono` (nomes do mapa; vale para qualquer campanha), `referente_ambiguo` e `patrocinio` (regras do pré-voo), `abertura_host_cta` (welcome back, my guest today, subscribe, link, promo code...), `logo_no_quadro` (só se `cameras.json` tem `logo_boxes`, janela da receita `split`), `apresentador_ausente` (`exige_apresentador`, câmera por unidade via `speakers.camera_track`, cache `.cache/swarm/cams_<sha1>.json`) e `anuncio_inteiro` (>= 50% das unidades). CONSERTA: troca o gancho por opção da ficha, corta unidades iniciais/ofensoras (`drop`), põe o nome da pessoa no overlay, e reajusta a duração com o `fit`. Resultado em `cluster.pregate` (`estado` limpo|consertado|anotado, `acoes`, `anotacoes`) e `finder.pregate` (resumo + descartados). Só descarta falha objetiva (faixa excluída, anúncio inteiro); o que não tem conserto vira anotação que o crítico exibe.
- **Árbitro estruturado** (`arbiter_v3`, `critic/3`): `ajuste` = `{trocar_gancho_por: uID da ficha, cortar_inicio: [uID], cortar_fim: [uID]}` validado por `pregate.parse_adjust` (só IDs do clipe/da ficha; nunca fala nova); a fase `fit` aplica (`pregate.apply_adjust`) e reverte se a duração quebrar (`fit.json.relatorio[].ajuste_estruturado`).
- **Cards consertados em código** (`creator.clean_cards`/`clean_interludes`, `creator/1` ganha `consertos`): texto acima do limite cortado em palavra (citação -> maior trecho literal que cabe), `say` não achado -> janela aproximada ou âncora por assunto, card/title-slam dentro do gancho -> âncora alternativa depois de 3 s, marca bloqueada da campanha no eyebrow -> só o campo sai; descarte só sem conserto (registro em `descartes`).
- **Prompts v3** (genéricos; v1/v2 ficam de histórico): `episode_map_v3`, `moment_finder_v3` (checklist com pesos, sem esporte nem exemplo de campanha), `critic_v3`, `arbiter_v3`, `creator_v3`, `dur_rule_v2` (duração neutra).

## Motor de áudio: gritos e reações (`moments/signals.py`, 2026-12-03)
Detecção **acústica** (não a risada escrita no texto), ligada ao `find` e à evidência do swarm. Lê o wav
16 kHz mono do episódio (`transcricao/audio/<episodio>.wav`) e mede, por janela de ~25 ms, energia (RMS em
dBFS) e taxa de cruzamentos por zero (ZCR). Cada unidade ganha `pico_db` (quanto o pico se ergue acima da
base de fala do PRÓPRIO episódio), `zcr`, `grito`, `reacao` e `excitacao` 0–1. `grito`/`reacao` saem de um
**ranque entre as unidades** (top ~1% / ~5% do pico, com piso absoluto em dB), então funcionam em stream
barulhento e em episódio quieto. É caro em CPU mas roda em segundos por hora de áudio (numpy vetorizado por
soma cumulativa); cache versionado em `<campanha>/.cache/audio_signals/<sha1>.json` (chave = versão + sha1 do
wav + parâmetros + fronteiras das unidades).

- **Por campanha:** bloco `sinais` em `campanha.json` (`ativado`, `peso_reacao`, `gs_db`, `rc_db`...).
  `ativado` é **falso por padrão**: só a campanha que opta muda de comportamento — streams ligam,
  podcast fica só no texto. Emiru liga com `peso_reacao 3.5`.
- **No ranking** (`heuristic.find_moments(signals=...)`): a janela soma `peso_reacao·excitacao` + bônus por
  unidade de reação; categoria vira `reacao` quando a excitação passa de `REACAO_CAT`. Sem `signals` o
  resultado é idêntico ao de antes (goldens seguros).
- **No swarm** (`evidence.tags`): as unidades ganham `{grito}`, `{reacao}` e `{pico +Nd B}`.
- **CLI:** `clippia signals --campaign C --episode EP [--top 20] [--force] [--gs-db] [--rc-db]` gera e
  inspeciona; `clippia find ... [--signals|--no-signals]` (padrão: o que a campanha define).
  O `frame_features` (db/ZCR/tempo por janela) agora mora em `core/audio.py` e é reusado por `core/transcript_health.py`
  (core não pode importar factories).

## Saúde da transcrição (`core/transcript_health.py`, 2026-12-07)
Código puro, 0 requisição, rodado por `swarm run` (pré-voo), `clippia status` e `clippia doctor --campaign`.
Documento `transcript_health/1` (cache `.clippia/transcript_health/<episodio>.json`, chave = sha1 da
transcrição+wav+unidades+capítulos):
- **Lacunas:** intervalos ≥ 6 s sem palavra; com o wav, cada lacuna é dividida em `fala_perdida` × `silencio`
  comparando a energia dos frames (25 ms) com a fala transcrita do próprio episódio (≥ 8 dB abaixo = silêncio).
  Pausas < 1 s são fechadas e ilhas curtas de ruído somem; uma lacuna mista vira dois trechos.
- **Repetições:** unidades com razão de tokens únicos < 0,45 (≥ 8 tokens) — o loop do Whisper (`u0129`/`u0133` no Benavidez).
- **Capítulos:** `core.chapters.load` (YouTube/`yt_meta` → `episode_map` → janelas fixas de 120 s) e % de fala por capítulo.
- **Gate:** `erro` se `fala_perdida` ≥ 5 % da duração ou ≥ 1 capítulo (≥ 20 s) com < 40 % de fala; `aviso` acima de 2 %.
  `swarm run` para com ERRO e grava o veredito em `run.json.health`; `--ignore-transcript-health` roda e registra
  `override: true` (decisão explícita, nunca silenciosa).
- **Benavidez (2026-12-07):** 190,5 s em 10 lacunas, todas `fala_perdida` (RMS ≈ −23,4 dBFS da fala), 2 unidades
  alucinadas e 2 capítulos abaixo de 40 % ⇒ ERRO; `clippia status` lista as janelas 334–379, 394–437, 441–456, 528–557.

## Reparo das lacunas (`transcribe --repair-gaps`, 2026-12-07)
`factories/transcribe/repair.py` (schema `transcript_repair/1`, 0 requisição de LLM). Lê as lacunas
`fala_perdida` da saúde, vira janelas com ±5 s de padding **alargadas até cobrir o segmento inteiro que
encostar** (nunca corta segmento ao meio) e funde janelas vizinhas. Cada janela é re-transcrita com
`vad_filter=False`, `condition_on_previous_text=False`, `beam_size=5` e o mesmo `--hotwords`; os segmentos
antigos que tocam a janela saem e os novos entram em ordem (ids renumerados como no `merge_blocks`).
- **Sem `--apply`:** grava só `<ep>.repair.preview.json` e imprime o diff por janela, a recuperação por
  lacuna (≥ 2,3 palavras/s = fala normal) e o gate antes → depois. Nada da transcrição é tocado.
- **Com `--apply`** (só depois do OK do usuário): backup `<ep>.v1.json`, reescreve `.json/.srt/.txt` de forma
  atômica. O estágio `units` se regenera pelo sha1; as fases do swarm refazem pelo `units_sha1`.
- **Benavidez (2026-12-07):** 10 lacunas → 5 janelas (292 s de CPU, medium.en int8); 190,5 s recuperados
  (100 %, mínimo 3,0 palavras/s), gate `erro → ok`, repetições `2 → 0`, fala perdida residual 23,8 s (1,6 %).


## Princípios (valem para tudo que entrar aqui)
1. **Contratos em arquivo.** Estágios só conversam por JSON versionado (`schema: "x/1"`). Nenhum estágio importa outro estágio.
2. **IDs, nunca segundos.** Métodos de descoberta devolvem IDs de unidade; o código calcula os segundos (`core/contracts.py`).
3. **Determinístico e cacheado.** Chave = sha1(estágio, versão, sha1 das entradas, parâmetros). Mudou o código? Suba a `version`.
4. **Escrita atômica** (`.tmp` + rename); nada em `raw/`; nada apagado sem o usuário confirmar.
5. **Todo experimento é registrado** em `<campanha>/runs/registro.jsonl` com sha1 do script (o projeto não tem git). Caminhos novos
   são relativos à campanha; as linhas antigas (caminho absoluto de antes da mudança de pastas) ficam como histórico.
6. **Um avaliador só** para todos os métodos; o julgamento cego do usuário manda, o gabarito prata é só alarme.
7. **Performance:** CPU fraca (4 núcleos, sem GPU). Estágios baratos rodam em ms; os caros (transcrição, ffmpeg) são
   cacheados, retomáveis em blocos e nunca competem entre si (rodar em sequência, não em paralelo).
8. **O app não depende da profundidade das pastas.** `Campaign.find` acha a campanha pelo nome (ou sufixo do caminho) em qualquer
   nível sob `content/`; nome ambíguo é erro, nunca escolha silenciosa.

## Árvore do app (FINAL)
```
app/
  run.py                  entrada fina: clippia <comando> (ou app/run.py) -> cli.main.main
  ARCHITECTURE.md  README.md
  cli/                    núcleo da CLI: main.py (argparse, comando test), registry.py (descobre factories/*/cli.py), factory_contract.py (factory/1)
  core/                   paths, atomicio, hashing, contracts (units/1, moments/1), stage (cache), experiment (registro), cliargs, units_index. Não importa factories nem cli
  prompts/                prompts centralizados (moments_v1, smoke_v1, ping_v1) + index.json + README; carregados só por core/prompt_store
  tests/                  unittest (stdlib): app/run.py test  (golden/: filtros aprovados, NÃO mudar; test_arquitetura.py guarda as camadas)
  factories/              o pacote Python das factories (cada pasta: factory.json + cli.py + código)
    stages/               units.py, align.py + cli.py: comandos units, align
    moments/              windows, features, heuristic (B), legacy (A), mining (frases: R1–R11), llm (C; prompt em app/prompts/) + cli.py: find, llm-prepare, llm-ingest
    eval/                 metrics, silver (gabarito prata), blind (julgamento cego e rótulos) + cli.py: eval, blind, score
    assets/               manifest.py (biblioteca de elementos, ver abaixo), meta, commons + cli.py: assets-*
    reference/            reference.py (referências de estilo) + cli.py: ref-*
    edit/                 FÁBRICA DE EDIÇÃO (ver seção abaixo): cli.py + helpers.py (clip, render, seams, clip-score, post-seo) e o motor:
                          recipe timeline captions graph camera resolve post render preflight seams scorecard compliance people cards advanced sfx_bus seo
      recipes/<tipo>/<nome>/recipe.json    o formato (podcasts/standard, split, split-cards, advanced-papel...)
    vision/               face.py + cli.py (faces): detecção LOCAL de rosto (MediaPipe, modelo versionado), contrato faceboxes/1
    transcribe/ cutout/ inspecao/   comandos transcribe, cutout, words
    sources/llc.py        leitura do .llc do LosslessCut (só leitura; sem factory.json: biblioteca, não comando)
    (futuro) agents/<nome>/   swarm de IA (OpenRouter), mesmo contrato factory/1
```

## Pensar como clipper: momentos MONTADOS (contrato `moments/1` estendido)
O gosto do usuário só aparece depois da edição (os recortes crus de C01, C03 e C09 levaram nota 0; os clipes montados foram aprovados). Por isso o momento deixou de
ser só um intervalo contíguo: pode trazer `parts` (na **ordem de reprodução**): `hook` (frase falada <= 3,5 s, pode vir do futuro: cold open), `setup`, `tension`
(com `drop` para repetição/enrolação) e `payoff` (frase que fecha). Mais `overlay` (2 linhas na tela, inglês, <= 24 caracteres), `title` e `sense_check`. O contrato
continua sendo `moments/1`; momento sem `parts` (heurística, legado) segue válido.
- **Validação (código, `core/contracts.py`):** hook primeiro e payoff por último; nenhuma unidade tocada duas vezes (cold open exige `drop` na parte que a continha);
  setup/tension/payoff avançam para frente na origem (nunca resposta sob outra pergunta); história <= 120 s entre as pontas; duração tocada 25–60 s (`core.contracts.DUR_MIN/DUR_MAX`); 60 s: bônus `dur_bonus` na heurística; no ranking do swarm o peso é NEUTRO por padrão (`peso_60s` da campanha liga); hook literal e <= 3,5 s.
  `llm.ingest` ainda barra patrocínio, overlay/título malformado ou com japonês/chaves e JSON fora do formato (descarta e conta, não quebra).
- **Features determinísticas (`moments/features.py`):** candidatos a gancho (H), a payoff (P) e início de história (Q) vão marcados nas linhas da entrada do LLM.
  A entrada também leva os clipes aprovados (`"aprovado": true` no clip.json) e as notas do usuário (rotulos.jsonl) como calibração de gosto.
- **Montagem (`factories/edit/resolve.py`):** `segments_from_parts` gera os trechos na ordem de reprodução; `normalize_segments` funde trechos contínuos (sem emenda/queda de áudio)
  e encurta a sobreposição de palavras do Whisper; triggers e fotos do split procuram a frase só nos trechos que tocam, em ordem de reprodução.
- **Pendências conhecidas (revisão do Opus):** a avaliação (`eval/metrics`, `blind`) ainda usa o intervalo da história (start/end), não o que toca: não comparar P@k de
  momento montado com heurística/legado até corrigir; o teste cego do próximo ciclo deve ser sobre o MP4 montado.

## Pré-voo do clipe (`factories/edit/preflight.py` + skill `/clip-preflight`)
Antes de renderizar, o roteiro tocado é lido como um espectador FRIO. Nasceu do C22 (Foreman x Ali): o corte mantinha "I was always an Ali fan" e cortava
"he was the bad guy / Ali was the good guy", então o "him" de "by the time I had fought him" lia-se como Ali, com a tela dizendo Foreman.
- **Código (zero tokens), roda dentro de `clip`:** monta o roteiro (tempo final, quem fala, frase) e acusa `pronome_sem_referente`, `referente_ambiguo` (2 pessoas
  nomeadas antes de um he/him/she/her), `comeca_no_meio`, `tela_cita_quem_ninguem_fala`, `palavrao`, `patrocinio`, `referencia_interna`. **ERRO bloqueia o render**
  (`--ignore-preflight` assume o risco; `--preflight-only` só gera `_fontes/preflight.md`). Pessoas vêm de `content/assets/imagens/pessoas/_pessoas.json` (inclui Muhammad Ali).
- **Skill `clip-preflight` (`.claude/skills/clip-preflight/SKILL.md`):** as 7 perguntas do espectador frio (sobre quem é, a quem cada pronome aponta, conhecimento
  prévio, gancho se cumpre, 3 s iniciais, imagem negativa, emendas), com Red Team + Pre-mortem do `elicitacao`, e a ordem de correção (cortar, trazer o contexto, nomear, reordenar).
- O prompt do LLM (`moments_v1.md`) ganhou a mesma regra: nada de pronome sem dono nem de referência de fora nos primeiros 10 s.
- **Gate de logo (regra 12), vale para standard e split:** `cameras.json` pode guardar caixas de logo por câmera (`logo_boxes`; usadas quando a campanha proíbe logos de terceiros no quadro) e o pré-voo cruza a janela
  VISÍVEL de cada tomada (standard = recorte 9:16 de altura cheia; split = janela 900x800 acima da cintura) com essas caixas: `logo_no_quadro` é ERRO. A camiseta do Zach reprova a
  standard e passa no split.
- **Pré-voo do split:** audita as fotos da metade de baixo (`foto_split`, `foto_generica`, `foto_parada_demais`, `split_sem_foto`) e roda também no comando `render`.
- **Uso obrigatório:** `AGENTS.md`/`CLAUDE.md` mandam rodar `/clip-preflight` antes de renderizar ou entregar qualquer clipe novo ou alterado.

## Auditoria de erros e feedback da seleção (`factories/audit`, `moments/heuristic.py` v2)
`clippia clip-audit --campaign C --clip C## [--recipe <esperada>] [--refresh-preflight]`: lê os artefatos já gravados
(`_fontes/preflight.md` do `render --preflight-only`, `_fontes/<receita>.score.json` do `clip-score`, `_fontes/<receita>.clip.json`
+ `.recipe.json`, `post.md`) e grava `errors/1` em `_fontes/erros.json` / `.md`. Contrato: `achados[]` com `origem`
(preflight | clipscore | spec), `nivel` (ERRO | AVISO), `codigo`, `t`, `msg`, `acao`; `resumo`; `feedback` com uids/trechos
bloqueados e códigos penalizados; `sha1` determinístico. Uma linha compacta vai para `<campanha>/runs/erros.jsonl`
(sem duplicar sha1). `--refresh-preflight` roda o MESMO `_preflight` do render, sem renderizar. A auditoria nunca
aprova nem renderiza: o portão humano continua soberano, e nenhuma IA é chamada.

`find --method heuristic` (v2) consome esse log **por padrão** (`--no-feedback` desliga, `--feedback <arquivo>` aponta
outro): ERRO objetivo (`feedback.bloqueio`) remove janelas que tocam os uids/trechos reprovados; AVISO só desconta
pontos pelos códigos. A qualidade da janela entra no ranking sem modelo: gancho LITERAL que cabe em `HOOK_MAX_S`,
sujeito da campanha nos 3 s iniciais (`falantes` + `speaker_aliases`), payoff na última unidade, palavrão, pausas
>= 350 ms e WPM baixo. Pesos em `heuristic.WEIGHTS`, tudo registrado em `method.params`/`registro.jsonl`.
Erro real corrigido: o C01 (`u0056-u0060`, 441-475 s) veio de um run `llm`, não da heurística, com `hook` string
("sleigh"), receita `podcasts/split` e fotos de boxe — a auditoria agora acusa `receita_divergente`,
`hook_tipo_invalido`, `foto_generica_receita` e `hashtags_da_receita`, e o `find` não propõe
o mesmo trecho de novo. Ver `docs/planejamento/01_extracao/auditoria-erros-selecao.md` e, para o fluxo heurística + subagente,
`docs/planejamento/01_extracao/selecao-heuristica-ia.md`.

## Corte dentro da frase: emendas e guardas de sentido (`factories/edit/seams.py`, `factories/edit/preflight.py`)
Elicitação de 2026-11-30 (Red Team, Pre-mortem, Round Table, Tree of Thoughts): o Whisper cola as palavras (82% das fronteiras com intervalo zero) e erra ±50–100 ms, então
cortar no tempo dele deixava a emenda em cima de fala (10 de 22 bordas dos C01/C12/C22 acima de −38 dB). Regra: **o texto propõe o corte, o áudio decide.**
- **Snap acústico (`seams.snap_segments`, roda no `clip` e no `render` de clip.json antigo):** leva cada borda ao vale de silêncio (<= piso de ruído + 10 dB) dentro de ±120 ms, sem
  engolir nem trazer palavra inteira. Sem vale, a borda NÃO se move e é acusada. Se a borda interna segue sem vale, tenta outra fronteira de frase com vale: **expande** (traz até 0,6 s e 2 palavras)
  ou **encolhe** no máximo 0,8 s. O relatório fica em `clip.json` (`snap_report`, `segments_origem`). Comando de medição: `app/run.py seams --clip C## [--out ab/clip.json]`.
- **Critério de emenda ruim (corrigido):** uma emenda junta o fim mantido do trecho A com o começo mantido do trecho B; é limpa se pelo menos UM lado é silêncio (fim de palavra + pausa, ou
  início de palavra depois de pausa) e ruim só quando os DOIS lados têm fala. `seams` mede o áudio MANTIDO junto de cada borda (não o descartado). Resultado com as palavras alinhadas:
  emendas ruins antes -> depois do ajuste: C01 1 -> 1, C12 1 -> 0, C22 1 -> 0. As emendas que sobram são fala contínua emendada em fronteira de palavra (AVISO `emenda_sem_pausa`).
- **Segmentos refeitos com palavras alinhadas:** `clip` recalcula o padding com os tempos alinhados (antes o fim do C22 incluía um "I" do começo da frase seguinte). Clip.json antigo precisa ser
  regenerado (`clip --units ...`) para aproveitar isso; só o snap é aplicado automaticamente no `render`.
- **Fade de borda do áudio:** 30 -> 15 ms (antes eram ~60 ms de queda em cada emenda: fade-out + fade-in). Golden da `standard` atualizado de propósito.
- **Guardas no pré-voo:** `emenda_em_fala` (energia por emenda; ERRO acima de limiar+15 dB), `ressalva_cortada` (negação, condição, "but/although/thought/if", número que SAI de uma frase tocada em
  parte: ERRO), `marcador_orfao` ("excuse me / I mean" abrindo trecho emendado), `corte_em_palavra_incerta` (Whisper com p < 0,6 ou duração < 0,06 s), `emendas_demais`
  (> 6 ou > 1 a cada 4 s) e a tabela "Frases alteradas pelo corte (origem -> tocado)" no `preflight.md` para o humano aprovar regra 9.
- **Ainda não feito (plano):** limpeza automática de repetição/falso começo nas pontas, cláusulas como unidade do LLM (contrato `moments/1` estendido, nunca índice de palavra),
  alinhador forçado (wav2vec2; precisa de torch) e teste cego sobre o MP4. O Whisper some com as hesitações ("uh/um": 8 em 41 min), então cortar hesitação pelo texto não funciona.

## Fábrica de edição (`app/factories/edit`)
**Receita = formato; clip.json = conteúdo.** Mudar o visual/áudio de todos os clipes novos = editar `recipe.json`, nunca o código.
- **Saída por clipe** (`<campanha>/cortes/C##/`, raiz em `settings/paths.yaml`; legado `content/<...>/<campanha>/cuts/C##/` só leitura; o id C## do segmento, o mesmo do julgamento cego; o nome descritivo fica no clip.json): raiz só com `<receita>.mp4` e `<receita>.md` (ex.: `standard.mp4`, `split.mp4`, um par por
  receita: dá para testar várias receitas no mesmo vídeo). Em `_fontes/`: `clip.json` (compartilhado), `<receita>.recipe.json` (cópia do que foi usado),
  `<receita>.ass`, `<receita>.filter.txt`. Nunca nomear arquivo com parâmetros (`x115`, `riser`, `v2`): isso é a receita.
- **Sem receita padrão obrigatória** (o `split` deixou de ser o padrão; a receita vem da campanha/decisão do usuário). Fotos do split são AUTOMÁTICAS e congeladas no clip.json (`split_auto`):
  `people.plan_photos` põe a foto inteira de cada famoso quando ele é nomeado (texto de tela = desde 0 s), cada foto fica >= 2,5 s e, se passar de 8 s, rodízio com outra foto da
  mesma pessoa; sem famoso com foto, foto genérica de boxe (tags `fallback_q`) com aviso; sem nada, a receita recusa. Só entram fotos liberadas (licença/IA/logo/sensível).
- **Receitas existentes:** `podcasts/standard` (aprovada: 9:16, zoom-out 30%/2,5 s, hook na altura da cabeça, legenda 2 palavras em uma linha, barra, marca d'água,
  riser, 1,15x) e `podcasts/split` (vídeo 1080x960 em cima, foto 1080x960 embaixo, legenda no meio, sem hook/pop). Cada receita é uma cópia independente.
- **Comandos:** `clip --name "descrição" [--id C07] (--moment m003 --run RUN | --units uA-uB[,uC-uD] | --segs a-b,c-d) --hook "L1|L2" --title ... --tags ... [--say "frase=img.png"]`
  e `render --spec .../_fontes/clip.json [--recipe podcasts/split]`.
- **O que é determinístico (zero tokens):** corte e padding pelas palavras vizinhas (`resolve.py`), jump cut de enrolação curta (regex na receita), plano de câmera
  (troca de plano por `scene` do ffmpeg + identificação da câmera por miniatura contra `<campanha>/cameras/*.jpg`; plano desconhecido cai no cx padrão com aviso),
  gatilhos por frase dita (pop do PNG, troca de foto no split), legenda ASS sem sobreposição, grafo ffmpeg, MD do post, checagem de asset no manifesto
  (licença/IA/logo). **O que ainda custa tokens:** escolher o momento (método C), o texto do hook e o título. Próximo passo barato: o prompt v2 já pedir
  `overlay` e `title` por momento.
- **Garantias:** `standard` tem teste golden (filtro idêntico byte a byte ao aprovado) e a re-renderização pelo motor deu SSIM 1.0 contra a versão manual.
  Renderização recusa clipe sem marca d'água, asset bloqueado e duração fora de 15–60 s (aviso).
- **Nota (regra 12, campanha Briggs):** o que a campanha não quer é ANÚNCIO do patrocinador no Short (trechos/cartelas), não a camiseta; as caixas de logo do Briggs foram removidas do `cameras.json`. A receita `split` recorta o vídeo acima desse
  logo (janela da fonte y 0–800). Conferir sempre os frames antes de postar.

## Fluxo de edição assistida: scorecard, cartões e guardas (elicitação de 2026-11-30)
Origem: os vídeos de @matheusgobb1 em `content/referencias/` + `docs/planejamento/00_contexto/elicitacao-fluxo-video.md` (plano 80/20). Implementado e provado no C14.
- **`clip-score`** (`factories/edit/scorecard.py`, `app/run.py clip-score --clip C## [--recipe split-video-a] [--all]`): mede o clipe PRONTO e grava `_fontes/<receita>.score.json` (`clipscore/1`).
  Fala, 1ª palavra, gancho dos 3 s: das palavras alinhadas mapeadas pela Timeline. LUFS e true peak: do MP4. Ritmo visual: do PLANO de render (câmera, foto/vídeo/cartão, texto de tela),
  não da detecção de cena do ffmpeg (que conta a luta se mexendo). Metas em `docs/planejamento/03_estilo/metas.json` (derivadas de referência de outro gênero: nunca passam de `aviso`, exceto 1ª palavra e pico).
- **Volume de entrega:** todas as receitas têm `audio.loudnorm {I -14, TP -1.5, LRA 11}` (loudnorm de **2 passadas**: `render.measure_loudness` mede só o áudio via `graph.audio_plan` e o render usa `<rn>.filter.final.txt` com `measured_*` + `linear=true`; falha = AVISO `ln_fallback` e 1 passada; `verify_loudness` confere o MP4 e grava `<rn>.loudnorm.json`, AVISO `lufs_fora_do_alvo` se |I-alvo| > 0,3 ou TP > -1,0; `--dry` não mede). Antes os clipes saíam em -22 a -24 LUFS, e até o commit da 2 passadas em -14,5 a -15,1. `<rn>.filter.txt` continua sendo o plano de 1 passada (é o que os snapshots de `tests/golden/recipes/` comparam; regenerar de propósito com `UPDATE_GOLDEN=1`).
- **Gate do gancho** (`preflight.hook_findings`, só AVISO): `gancho_fraco` (nenhum traço de número/extremo/conflito/citação/pergunta, ou abre com marcador de setup) e `gancho_sem_sujeito`.
  O convidado (`scorecard.GUEST_NAMES`) conta como pessoa nomeada na fala ou na tela, inclusive para `pronome_sem_referente`/`referente_ambiguo`.
- **Guardas de compliance** (`factories/edit/compliance.py`): ERRO `menciona_ia` (AI/IA/generated... em título, texto de tela, cartões, CTA), `marca_no_texto` (marca de `docs/planejamento/03_estilo/marcas_bloqueadas.json` ESCRITA na tela; falar pode),
  `japones`, `cta_invalida`; AVISO `sem_cta`. `clip.json` ganha `cta_question` (opcional) e o `.md` do post traz o bloco "Comentário fixado".
- **Receita `split-cards`** (`recipes/podcasts/split-cards`, `factories/edit/cards.py`, contrato `split_cards/1`): podcast em cima, cartões desenhados em ASS embaixo (caixa arredondada, rótulo amarelo, título branco, contador animado).
  Itens `{kind: card|quote|counter, say, eyebrow<=18, title<=28 (quote<=36), from/to}`; o 1º começa em 0 s e nomeia QUEM é; cada cartão 2-5 s (aviso `card_duracao`); `quote` só com fala LITERAL do clipe.
  Erros duros: contrato inválido, `say` não encontrado, citação inexistente. Uso: `clip ... --recipe podcasts/split-cards --version a --cards cards.json --cta "Pergunta?"`.
- **Provado no C14** (`cuts/C14/split-cards-a.mp4`, legado em `content/`, 24,2 s, render 54 s): pré-voo 0 ERRO; -14,5 LUFS / -1,5 dBTP; 235 palavras/min; maior intervalo visual 4,8 s. A versão de fotos (`split`) do mesmo corte é REPROVADA
  pelo pré-voo (`pronome_sem_referente`: "her"/"him" sem dono, sem famoso para foto), o que mostra para que serve o cartão.
- **Cartão como overlay / estilo próprio:** a receita `standard-cards` (`recipes/podcasts/standard-cards`) é a standard (vídeo cheio 9:16, hook de texto, pops) com `overlay_cards` ligado: o MESMO contrato `split_cards/1` vira cartões translúcidos no terço de baixo (y 1450, 240 px)
  por cima do vídeo, sem dividir a tela. `render.cards_cfg(recipe)` decide: `layout.type == split-cards` (cartão cheio embaixo) ou `overlay_cards.enabled` (overlay). Provado no C14: `cuts/C14/standard-cards-a.mp4` (legado em `content/`; 21 s de render, -14,5 LUFS, 0 ERRO).
  Cada saída grava `_fontes/<receita>-<v>.clip.json` (o conteúdo exato): versões de receitas diferentes com a mesma letra não se sobrescrevem; o `clip-score` lê esse arquivo primeiro.
- **Não feito:** `publicados.csv` com variável testada, rotina de 3-5 referências do gênero, miniaturas de storyboard, HyperFrames como motor da receita (só o teste em `labs/hf-teste`).

## Nível avançado: `advanced-papel` (HyperFrames + ffmpeg; implementado em 2026-11-30 a partir de `docs/planejamento/07_avancado/plano-avancado-clipe.md`)
Receita `podcasts/advanced-papel` (`layout.type = split-stage`, `overlay.engine = hyperframes`). Provado no C23 (`cuts/C23/advanced-papel-a.mp4` no legado `content/`, 27,9 s, 838 quadros). LAB: não postar até a Reach responder sobre a regra 11.
- **Fluxo:** `clip.json` ganha `visual_plan` (50 itens, ver `plano-avancado-clipe.beats.json`) -> `advanced.resolve` (âncoras `say` das palavras alinhadas + Timeline -> t_in/t_out/t_land em segundos do vídeo FINAL, quadro de 30 fps)
  -> `advanced.build_html` (um HyperFrames 1080x1920 transparente: mesa de papel só na metade de baixo + elementos) -> `hf render --format webm` (alfa) -> `graph.build(overlay=...)` compõe abaixo da marca d'água/legenda e antes do loudnorm.
- **Base de tempo:** o `[bg]` da linha pré-aceleração passa a `fps=30/1,15` e o overlay entra com `setpts=(PTS-STARTPTS)*1,15`: cada quadro do overlay vira exatamente 1 quadro de saída (a fonte é 24 fps). Sem `overlay`, `graph.build` é byte-idêntico (goldens `standard` e `c14_split_cards`).
- **Módulos:** `advanced.py` (resolve/validate/build_html/bake_sprite/run), `motion/elements.py` (ex-hf_elements; 22 geradores puros: mesa, folha rasgada, letras de resgate, etiqueta, risco, carimbo, fichas, fita, régua, marcador, contador, alianças, sol meio-tom, mar, skyline, palmeira, notas, jato, seta, recorte meio-tom, rasgo, cartão),
  `sfx_bus.py` (10 sons sintetizados por DSP do ffmpeg + bus único), `motion/styles/papel-meio-tom/style.json` + `motion/styles/_vendor/gsap.min.js`. Render: `HYPERFRAMES_NO_TELEMETRY=1`, sem rede (GSAP e fontes locais), sem `usage/events`.
- **Guardas:** `advanced.validate` (marca/IA/japonês nos textos, pessoa real só desliza, <= 60 itens), `preflight.advanced_findings` (`elemento_cobre_rosto` > 0,5 s, `cobre_marca_dagua`, `podcast_visivel_min` < 60%; caixas de rosto em `cameras.json`), `clip-score` lê `<rn>.motion.json` para o ritmo visual. `check` do HyperFrames: lint/runtime reprovam; avisos de layout (sobreposição é a linguagem da colagem) só contam.
- **Fallback:** motor falhou -> sai com palco liso (`nivel_entregue: N2-palco-liso` em `<rn>.overlay.json`); o controle do A/B é `split-cards-a` do mesmo corte (`cuts/C23/split-cards-a.mp4`, legado).
- **Medido (C23):** overlay 195 s de render (7x o tempo real) + check ~60 s + ffmpeg 18 s = ~3,8 min por clipe; webm 4,4 MB; -15,1 LUFS, pico -1,5 dBTP; intervalo visual máximo 2,2 s; podcast visível 99%.
- **Diferenças para o plano do Opus (honesto):** UMA camada de overlay (mesa + elementos no mesmo WebM, em vez de `under` mp4 + `over` webm); modos `full` e `card` do podcast NÃO implementados (podcast sempre em split; `moldura_card` e o carimbo em tela cheia viraram palco); `camera_mesa` simplificada (whip/saída/pan/pull-back como transição de cena);
  sem `style-check`, `storyboard` CLI, `bake` genérico nem `stylepack.validate` (só o `style.json`); sprite do Briggs = meio-tom de um quadro do próprio episódio (pessoa real só desliza). Fontes: Arial Black, Impact, Georgia e Courier do Windows (uso local: decisão do usuário pendente para publicação).

## Receita `split-video` (vídeo externo embaixo; oficializada em 2026-11-30 a partir do split-c do C22)
Saída `split-video-<versão>.mp4` na raiz do clipe (ex.: `split-video-a.mp4`). Receita **autônoma**: `recipes/podcasts/split-video/recipe.json` não herda do `split`
(sem `photo_*`, sem pop, sem hook de texto); só compartilha com ele a metade de cima (`graph._split_top`). Quem muda o `split` de fotos não mexe nela.
Comando: `clippia render --spec cortes/C##/_fontes/clip-<v>.json --recipe podcasts/split-video --version a` (o `clip.json` traz `split_videos`).

**Contrato `split_videos/1` (no clip.json):**
```
"split_videos": {
  "source": {"file": "externos/<pasta>/luta.mp4",            # relativo à campanha ou absoluto
             "rights": "third-party" | "licensed" | "own",     # só licensed/own silenciam o aviso de direitos
             "credit": "texto que vai ao .md",
             "logo_boxes": [{"nome": "selo HBO", "box": [x0,y0,x1,y1]}]},   # em pixels da FONTE
  "items": [ {"src_start": 132.0,          # segundos na fonte (corte exato, recodifica)
              "crop": [w, h, x, y],          # pixels da fonte; proporção 1080:960 (±3%)
              "say": "frase falada",          # entra 0,1 s antes da 1ª palavra; o 1º item não tem say e começa em 0 s
              "subject": "briggs", "evidence": "o que o quadro prova", "r9": "ok|revisar|negativo"} ]
}
```
- O trecho dura até o `say` do próximo; a duração na fonte é a da vaga na linha concatenada (a luta acelera junto, 1,15x). Sem áudio da fonte. Corte seco. Trabalha a 60 fps (`work_fps`).
- **Erros duros (SystemExit):** fonte ausente, crop fora da fonte ou sem a proporção da vaga, trecho passa do fim da fonte, `say` não encontrado, `say` fora de ordem, mais de `max_clips` trechos.
- **Pré-voo (`preflight.video_findings`):** ERRO `video_logo_no_crop` (recorte encosta em `logo_boxes`, regra 12), `imagem_negativa` (r9=negativo), `split_comeca_sem_video`, `split_sem_video`.
  AVISO `video_terceiros` (sem licença: Content ID), `video_curto`/`video_longo`, `video_sem_evidencia`, `video_r9_nao_revisado` (r9 diferente de "ok"), `video_ampliado` (> 2x).
- Quem escolhe os trechos hoje é humano/subagente olhando contact sheets (legenda automática da fonte + cortes de cena + energia); a seleção automática ainda não existe. Ver `cuts/C22/_fontes/split-c.como-foi-feito.md` (legado em `content/`).
- Lições do C22: a abertura NÃO pode ser foto nem plano geral (logos de patrocinador e golpes no convidado); a entrada do convidado no ringue (close) funciona; planos de
  corte da TV com selo HBO e Budweiser só passam recortando acima das cinturas.

## Receita `gaming/split-uefn` v3 (Fortnite Creative/UEFN, 2026-12-03)

`recipes/gaming/split-uefn/recipe.json`: canvas 1080×1920 Full HD vertical, `layout.type = split-video`, `video_h = 858`
(webcam 44,7% em cima, jogo 55,3% embaixo). Fonte = 1280×720 (`canvas.source_w`, `framing.src_h`), `zoom.amount = 0`,
`framing.default_cx = 1155`, `anchor_y_src = 320` — crop da webcam medido por template matching do clipe exemplo
(`content/referencias/extraemily-split-titulo/notas-de-estilo.md`). `layout.bottom_crop = [720, 708, 320, 12]` alimenta
`render.auto_split_videos()`: quando o `clip.json` não traz `split_videos`, o próprio render preenche o contrato
`split_videos/1` com o MESMO VOD do clipe (sem vídeo de terceiros, sem direitos, sem áudio da fonte). A colagem manual
com `say` continua valendo para trechos não contíguos — é o que o C02 usa (3 itens, um por trecho).

`overlay.engine = "hyperframes-title"` → `factories/edit/title_overlay.py`, pacote `uefn-title`: projeto HyperFrames
mínimo e transparente, título persistente em 2 linhas (#D0FA58, Arial Black ~60 px, junção do split), renderizado como
WebM com alfa por `advanced.hf()` e-composto em `graph.build`. Cache por `sha1(html + versão do HF)`. Nada de ASS para o
título — `hook` do clip.json continua sendo a entrada de dados (1–2 linhas, 24 caracteres por linha, com nome da criadora).
`captions.enabled = false` por padrão; `overrides.captions.enabled = true` liga a legenda ASS para a variante "com legendas".
Sem logo (`watermark.file = null` + `FilePolicy.marca_dagua == "nenhuma"`) e sem barra de progresso.

## Factory `vision` e rastreamento de webcam (2026-12-04)

`app/factories/vision/` substitui a máscara de pele de `edit/camera.py` por detecção de rosto local:
MediaPipe BlazeFace **full-range** (`models/blaze_face_full_range.tflite`, ~1,06 MB, CPU, sem rede, sem mídia
gerada). O modelo só devolve coordenadas — dentro da regra da campanha (item 12 do `REGRAS.md`).

- `clippia faces --campaign <c> --clip C## [--step 0.5] [--write]`: amostra o VOD, filtra rostos pela
  `framing.webcam_roi`, suaviza o centro com mediana móvel de 3 e grava `cortes/C##/_fontes/faceboxes.json`
  (contrato `faceboxes/1`: `janelas` `[t0,t1,cx,cy]`, `amostras`, `avisos`). `--write` copia as janelas para
  `clip.json.cameras`. Janelas < 2 s são fundidas na anterior (transição, não mudança de enquadramento).
- `edit/camera.plan(..., face_detect=...)`: injeta o detector no lugar de `face_box`/`face_cx`. As receitas
  `gaming/split-uefn` e `gaming/split-uefn-emiru` ligam com `"face_detect": "mediapipe"`; sem essa chave o
  caminho da pele continua (compat). Offsets recalibrados nas duas receitas: o centro do rosto real não é o
  centro do bloco de pele. ROI da Emiru corrigida para `[0, 0.20, 0.25, 0.80]` (a antiga começava em 0,42 e
  cortava o rosto).
- **Desempenho do grafo:** com `zoom.amount == 0`, `_split_top` recorta na fonte (`W/scale × video_h/scale`)
  e escala só a janela. Antes o ffmpeg upscalava o frame inteiro 4× (1920×1080 → 7680×4320 ≈ 33 MP/frame)
  e jogava 97% fora no crop. Com zoom > 0 o filtro antigo segue byte a byte (goldens intactos). Validação no
  frame real: MSE 1,6 e sem deslocamento; 2 s de VOD: 1,85 s → 1,05 s (~1,8×). O gargalo restante do render
  (25 s → 8–53 min) ainda inclui `work_fps=60`, `vstack`, overlay HyperFrames e `loudnorm`.

## Logger centralizado (2026-12-03)

`core/log.py`: `ContextVar` com `Logger` por comando, aberto por `cli.output.executar`. Todo comando grava
`.cache/clippia/<cmd>-<ts>.jsonl` com `STEP/INFO/WARN/ERROR/ARQUIVO/METRICA/FIM` (tempo decorrido, contexto e caminhos;
chaves/textos de segredo mascarados). Factories chamam `from core import log as logevt; logevt.step(...)` sem passar logger.
`--json` devolve `log_jsonl`; `--compact` mostra `-> log: ... · eventos: ...jsonl`. Nenhum contrato de comando mudou.

## Layout padrão da campanha (padronizado em 2026-11-30)
> **LEGADO** (layout de `content/`, só leitura). Vigente: `cortes/C##/` + `.clippia/`, ver "Reorganização de pastas" abaixo e `settings/paths.yaml`.
```
content/<...>/<campanha>/
  raw/            SOMENTE LEITURA
  transcricao/    só transcrição: episodio.json, episodio.aligned.json, .srt, .txt, yt_meta.json, audio/episodio.wav, transcricao.log
  runs/           descoberta: <data>_<método>/moments.json, blind_*/, candidatos_pre.json, registro.jsonl
  avaliacao/      prata.json, rotulos.jsonl, publicados.csv
  cameras/        referências de câmera/anúncio + cameras.json (cx, caixas de logo)
  identidade/     logo e marca d'água
  .cache/         regenerável: stages/ (units), align/, whisper_blocks/  -> pode apagar sem perder nada
  cuts/C##/       <receita>[-<versão>].mp4 e .md na raiz; _fontes/ com o resto
```
- **Versões na raiz:** `standard-a.mp4` e `standard-b.mp4` (ou `split-a/-b`) lado a lado, para assistir e comparar. `--version b` no `clip`/`render`; cada versão tem seu
  `_fontes/clip-<v>.json`. Sem `--version` a versão é a única (`standard.mp4`).
- **Limpeza feita:** `__pycache__`, `transcricao/bench` (benchmark concluído), `transcribe.py` duplicado da raiz, as pastas `_fontes/ab` (superadas pelas versões `-b` na raiz). Movidos:
  caches de dentro de `transcricao/` para `.cache/`, `candidatos_pre.json` para `runs/`, `Images/` -> `identidade/`, `memes/sus.gif` -> `content/assets/_entrada/`.
  `scripts/` foi eliminado no passo 1: `make_clip.py` e `rank_candidates.py` (legado, substituídos pelo app) foram apagados; `transcribe.py`, `cutout.py` e `show_words.py` viraram factories.
- **Alinhamento forçado (`app/run.py align`):** wav2vec2 (torchaudio, CPU, ~4 min no episódio) refina o tempo de cada palavra; o intervalo zero entre palavras caiu de 82% para 0%
  e as pausas >= 60 ms foram de 17% para 54%. O `episodio.json` do Whisper não muda (os IDs das unidades dependem dele); `resolve.load_words` usa o alinhado para cortar e legendar.

## Dados fora do app
> **LEGADO** (árvore de `content/`). Vigente: ver "Reorganização de pastas" abaixo.
```
content/assets/           biblioteca global (músicas, sons, gifs, imagens), manifesto.json
content/<...>/<campanha>/
  raw/                    SOMENTE LEITURA (vídeo bruto, .llc)
  transcricao/            episodio.json/.aligned.json/.srt/.txt, yt_meta.json, audio/ (o cache regenerável fica em .cache/)
  runs/<id>/moments.json  saída de cada execução; runs/registro.jsonl; runs/blind_*/
  avaliacao/              prata.json (gabarito), rotulos.jsonl (suas notas; cresce)
  cuts/C  cameras/ (refs + cameras.json)  REGRAS.md
docs/planejamento/        planos
```

## Biblioteca de elementos (`content/assets/`, global entre campanhas; local/gitignored)
```
content/assets/
  _entrada/                 caixa de entrada: joga aqui, depois move para o tipo certo (o scan só avisa)
  musicas/  por sentimento: inspiracional epica energica tensa misteriosa engracada triste neutra
  sons/     whoosh impacto pop-click risada transicao ambiente
  gifs/     reacao esporte meme
  imagens/  arquivo-esporte memes fundos overlays
  manifesto.json            1 entrada por arquivo, chave = sha1 do conteúdo
```
- As subpastas são só organização; pode criar, mover e renomear. Mover não perde metadados (o scan reencontra pelo hash). As subpastas viram `tags`.
- Cada item guarda `licenca` (propria/livre/licenciada/campanha/desconhecida), `ia_gerado`, `contem_logo` (imagem/GIF), `fonte`, `notas`,
  duração e dimensões. Valor desconhecido **bloqueia** o uso no clipe (`assets-check`): a campanha proíbe vídeo gerado por IA e logos que
  não sejam o logo da campanha. Para músicas, anotar a origem em `fonte` (as plataformas podem silenciar faixa com copyright).
- **Manifesto visual por imagem** (`<arquivo>.meta.json` ao lado do arquivo, viaja junto para o S3): `assets-fetch` baixa do Wikimedia Commons só domínio público/CC0
  e já grava fonte, licença e a descrição original; depois a imagem é LIDA uma vez e o bloco `visual` é preenchido (ação, tags em inglês, cena, enquadramento, foco x/y,
  logos, textos, energia, tom, sensível). O `assets-scan` copia dele a licença e o `contem_logo` (a lista de logos é a fonte da verdade); `assets-check` lista as imagens
  sem manifesto visual. `assets-find knockout victory` ranqueia por palavra-chave (zero tokens) e só devolve imagem liberada e não sensível. No `split`, o clip.json pode
  trazer `{"pick": {"folder": "imagens/pessoas/mike-tyson", "q": ["knockout","ring"]}, "say": "mike tyson"}`: o motor escolhe a foto, sem repetir, e usa o `foco` dela no recorte.
- **S3 (futuro, não implementado):** `s3_key = <tipo>/<sha1[:2]>/<sha1><ext>` já é derivada, mais `manifesto.json` no prefixo.
  Sincronizar = subir o que falta por chave e baixar o que falta localmente; nada precisa ser renomeado. Credenciais em variável de
  ambiente global (ver `~/.claude/CLAUDE.md`), nunca no projeto.

## Reorganização de pastas das campanhas (EXECUTADA em 2026-12-04 — nova raiz configurável em vigor; legado intacto)

**Em vigor (2026-12-04):** a raiz das saídas saiu do código e passou a morar em `settings/*.yaml` — fonte única, sem flag de CLI.
- `settings/paths.yaml`: `roots.saida = C:/Users/mathe/Videos/Cortes` (destino), `roots.legado = content` (campanhas antigas, **só leitura**); pastas visíveis `bruto/`, `cortes/`, `transcricao/`, `documentos/`; estado interno escondido em `.clippia/` com `runs/`, `avaliacao/`, `cameras/`, `identidade/`, `cache/`.
- `settings/naming.yaml`: `raw.mp4` = download, `edited.mp4` = exportado; clipes `C##` com metadados em `_fontes/`; documentos `REGRAS.md` e `fontes.yaml`.
- `settings/campaigns.yaml`: apelidos de `--campaign` (`fortnite-creative`, `shannon-briggs`, `financial-audit`, `puffco`, `sledgehammer`).
- `core.settings.load()` é cached; `reload()` recarrega depois de trocar `SETTINGS_ROOT`. Nenhum módulo `core` importa `factories` nem `cli` (guarda em `test_arquitetura.py`).
- `core.paths.Campaign.find(name)`: apelido do YAML ou sufixo relativo nas duas raízes. Caminho absoluto, drive e `..` dão `SystemExit`; nome ambíguo também dá `SystemExit` (nunca escolha silenciosa). Propriedades `.bruto`/`.raw`, `.cortes`, `.transcricao`, `.documentos`/`.documento()`, `.config()`, `.interno`, `.runs`, `.avaliacao`, `.cameras`, `.identidade`, `.cache_dir`/`.cache`, `.registro`, `.rotulos`, `.transcript()`, `.new_run_dir()` — todas com fallback legado (`raw`, `cuts`, `.cache`, raiz da campanha).
- `core.sources`: `load/ids/escolher/caminho/offset/policy_fontes` leem `documentos/fontes.yaml` (fallback para `campanha.json` legado). **Regra das duas lives:** com 2+ entradas e sem `--episode`, `escolher()` fecha com `SystemExit` listando os ids — nunca escolhe um arquivo sozinho.
- `core.policy.CampaignPolicy` ganhou `fontes_offset_s`; `FilePolicy` lê REGRAS de `documentos/`, e `campanha.json`/`exclusoes.json` de `.clippia/` (com fallback na raiz das campanhas antigas).
- **Decisão final: só `cortes/`.** Não existe `cuts/` nem `clips/`: um único destino para os clipes gerados (a proposta histórica separava prévias brutas e finais; isso foi cortado).
- Nenhuma opção de CLI altera diretório de saída. `content/` permanece somente leitura e `Campaign.find` ainda o varre por sufixo para não quebrar trabalho existente.

### Histórico — proposta avaliada (à época ainda NÃO executada; executada com os ajustes acima em 2026-12-04)

Estado anterior: `content/podcast/double-coverage/campanhas/shannon-briggs` e `content/streams/BenDaDonnn`.
Alvo proposto (nota média dos 2 avaliadores Opus com /elicitacao: **7,25/10 — executar com ajustes**):
```
marcas/<marca>/
  identidade/                 logo e marca d'água (da MARCA, não da campanha)
  campanhas/<campanha>/       REGRAS.md  raw/  transcricao/  runs/  avaliacao/  cuts/ (prévias/brutos)  clips/ (finais p/ postar)
```
Ajustes obrigatórios antes de executar: manifesto (contagem/tamanho/hash) antes e depois dos arquivos que não são `raw/`; `Campaign.find` com teste
(já feito, escopo por sufixo e erro em ambiguidade); marca d'água obrigatória no render (a receita do app já a aplica); decidir o
destino do `registro.jsonl` antigo (congelado como histórico); atualizar AGENTS.md e docs no MESMO passo. Cortado por exagero: `marca.json`,
`tools/losslesscut/` (o exe não existe mais no projeto), convenção de nome `<slug>_<variante>_v<n>`. Pastas com `raw/` são movidas à mão pelo usuário.

## Pipeline alvo (o que existe × o que vem)
| Estágio | Estado | Origem hoje |
|---|---|---|
| ingest (áudio 16 kHz) | futuro | comando ffmpeg manual |
| **transcribe** (faster-whisper, blocos retomáveis) | **pronto** | `factories/transcribe` (`app/run.py transcribe`) |
| **units** | **pronto** | — |
| signals (loudness, pausas, risada, heatmap) | futuro | (o antigo rank_candidates foi apagado; só resta `runs/candidatos_pre.json`) |
| diarize (quem fala) | futuro | não existe |
| **moments** (A legacy, B heurística, C LLM) | **em teste** | `factories/moments` |
| snap (borda em silêncio/palavra) | futuro | — |
| export (csv/.llc para LosslessCut) | futuro | — |
| **render** (receitas standard/split, MD do post) | **pronto** | `app/factories/edit` |
| conformity (checklist da campanha) | futuro | `REGRAS.md` |
| registry de publicação (views, horário do link) | futuro | — |

Diretórios só são criados quando têm código. Um estágio novo = um arquivo em `factories/stages/` com `@stage(nome, versão)`.

## Regra de entrada de método de descoberta
Experimento novo nasce como factory em `app/factories/<nome>/` (nunca como script solto). Vira o método padrão quando: (1) rodou em >= 2 episódios sem editar o código;
(2) lê e grava os contratos; (3) vence o método atual no julgamento cego em >= 2 episódios que não foram usados para ajustá-lo.

## Riscos conhecidos da rodada 1
- Gabarito fraco: os 14 cortes do `.llc` cobrem 78% de 0–434 s (divisão por assunto, não seleção); a prata tem 3–4 itens aproximados.
- `ten_vs_one` na prata foi escolhido pelo usuário a partir de leitura de texto feita pelo agente principal: **contaminado**.
- Um episódio só: nada aqui prova generalização. O LLM é executado por subagente (sem temperatura/lote): reprodutibilidade parcial.
- Texto não vê energia, risada nem quem fala; bordas de unidade dependem da pontuação do Whisper.


## Interlúdios de motion: factory `motion` (receita `standard-interludes`; 2026-11-30, plano em `docs/planejamento/05_interludios/plano-interludios-motion-c14.md`)
Animações de ~2 s (imagem por cima da fala CONTÍNUA; o áudio nunca para) entre trechos do vídeo STANDARD. LAB: não postar até a Reach responder sobre a regra 11.
- **Contrato `interludes/1` (clip.json):** `{"schema":"interludes/1","limits":{...},"items":[{"id","type":"<tipo>@1","start":{"seam":N}|{"say":"...","lead_s":0.1}|{"at_src":s},"end":{"say":...}|{"dur_s":2.0},"params":{...}}]}`. Âncora por frase/emenda/origem, nunca segundos finais soltos.
- **Catálogo (`app/factories/motion/catalog/<tipo>.py`, `META` + `PROOF` + `build()` puro):** `title-slam` (nome + cargo + carimbo), `map-hop` (mapa Natural Earth offline, rota entre quaisquer `PLACES`, avião + contador), `speech-bubbles` (balões à mão; o balão com `quote_say` repete fala LITERAL). Tipo novo = um arquivo + registro em `interludes.CATALOG`. Blocos do registry do HyperFrames (`yt-prism-title`, `hw-text-cloud`) foram adaptados a 1080x1920.
- **Camadas:** `motion` NUNCA importa a `edit` (teste em test_interludes.py); quem precisa de `compliance`/`people` recebe por argumento. A `edit` importa `motion` (render.py compõe o overlay; advanced.py usa `motion.elements` e `motion.styles`).
- **Receita `podcasts/standard-interludes`:** `interludes{max_each_s 2.5, max_share 0.30, podcast_visible_min 0.60, hook_protect_s 2.5, min_gap_s 3.0}`. Overlay = UM webm do clipe todo, composto ANTES da marca d'água e da legenda (estrutural: nenhum interlúdio cobre a marca). Cache: `<campanha>/.cache/interludes/<sha1(html+HF+GSAP+fonte)>.webm` (miss ~90 s, hit 0 s).
- **Pré-voo (ERRO bloqueia):** `interludio_sem_ancora`, `interludio_longo`, `interludio_cobre_gancho`, `interludio_cobre_payoff` (`limits.payoff_window`), `podcast_visivel_min`, `interludio_excesso`, `interludio_sobreposto`, `interludio_tipo`, `interludio_lugar`, `quote_nao_literal`, `rotulo_nao_ingles`, `motivo_proibido`, mais `compliance.text_findings` (marca, IA, japonês) em todo texto. AVISO: `interludio_colado`, `interludio_duracao`, `card_em_interludio` (cartão ASS é ajustado/descartado fora das janelas).
- **Cartões como motion:** `lower-card` (card/quote/counter em papel com fita, overlay no terço de baixo, não conta no podcast visível); a receita liga com `interludes.cards_motion: true` e o cartão ASS deixa de ser desenhado.
- **Comandos:** `interlude-list` (catálogo), `interlude-proof [--type]` (stills das fixtures `PROOF`, com lugares/textos diferentes do C14, em `.cache/interlude-proof/`). Falha do motor: o clipe sai como standard puro (`nivel_entregue: N1-sem-interludios`). `clip-score` conta cada janela como evento visual.
- **Catálogo v2 (papel-meio-tom, 2026-12-01; nota em `docs/planejamento/05_interludios/catalogo.md`):** `stat-counter` {from, to, label<=24, unit<=14, stamp<=14}, `quote-torn` {quote<=60, **quote_say** literal, speaker<=24, accent}, `photo-collage` {photo_say | t_src, ref | crop, label<=24, sub<=30, side esq|dir, rot<=6; `META.pessoa_real`}, `headline-stack` {lines[2-4]{text<=28, say?}, kicker<=20}, `timeline-ruler` {from, to (4-400), start, end, marks[<=4]{at, label<=12}, label<=24, stamp<=12}. Montados com as peças do `motion/elements.py` via `catalog/_papel.py` (placa de papel + faixas kraft; elemento sem `.clip` próprio; tremor/flash do carimbo na placa). Cada tipo tem `check()` chamado pelo `validate` (ERRO novos: `quote_sem_fala`, `pessoa_real_animada`, `foto_logo_no_crop`, `texto_longo`, `interludio_param`; AVISO `interludio_linha_fora`, `foto_sem_crop`). `resolve` converte âncoras internas: `lines[].say` -> `_t` (s da janela) e `photo_say` -> `t_src` (origem). `interludes.prepare_assets` assa o sprite (motion/sprite.py, quadro do vídeo de origem só lido; crop automático pelo `face_box` de cameras.json via `ref`), `write_project(proj, html, assets)` copia sprites e fontes do sistema, `cache_key(html, assets)` inclui os bytes (sem assets/fontes a chave é a de antes). O HTML dos tipos antigos e do advanced (sha1 C23 `bcef3e5b...`) não muda: o CSS/`on2` do kit só entra quando um tipo v2 está na página. O planejador do swarm lê o catálogo GERADO do `META` (`descricao` + `dur_s` + `params_doc`): tipo novo aparece sozinho; template de IA com nome de tipo escrito à mão é ignorado.


### Tipos de interlúdio declarativos gerados por IA: contrato `interlude-template/1` (2026-12-01)
`motion/catalog_ai/<tipo>.json` é DADO (name, version, dur_s, area full|overlay, bg, params text|int|enum|color, html/css/js com `{{param}}`/`{{ID}}`/`{{T0}}`/`{{DUR}}`/`{{C_*}}`, cues de som, textos_de_tela, fixture `proof`); `interludes.py` soma ao CATALOG sem executar código de modelo. `ai_templates.lint/probe_js` validam (tokens proibidos, tags, fontes, zonas da marca d'água e da legenda, sonda node:vm do JS) e `ai_proof.prove` renderiza stills + `hyperframes check` (`interlude-proof --file`). O agente `swarm/agentes/interlude_designer.py` (comando `swarm-interludes`) planeja, pede tipos novos, faz best-of-2 + crítica visual e monta `clip-i-swarm.json`; ver `docs/planejamento/05_interludios/interludios-swarm-C24.md`.

## Fases narrativas (`phases`)
`core/phases.py`: `hook -> setup -> tension -> [twist] -> payoff` (`twist` opcional, no máximo 1, entre tension e payoff). `ROLES` de `contracts.py` vem daqui.
`clip.json` aceita `phases: [{role, start, end}]` em segundos do clipe FINAL (chave opcional; clip/1 continua válido). Clipes montados de `parts` (CLI `clip --run` e rascunho do creator) a recebem sozinhos via `resolve.phases_for_parts`; clipes manuais declaram à mão.
O pré-voo (`preflight.narrative_findings`) dá ERRO `final_incompleto`, `fases_invalidas`, `contexto_antes_do_gancho` (hook > 4,1 s) e AVISO `sem_fases`, `sem_cold_open`. Checagens ainda não feitas: `sem_tensao_inicial`, `hook_nao_cumprido`, `titulo_infiel`.

## IA - SEO da postagem: `creator_v2` e `swarm-post` (2026-12-01)
- **`creator_v2`** (`prompts/creator_v2.md`; `creator_v1` fica como histórico, a carga pega a maior versão): o pacote ganha campos de busca: `titles` (3, <= 100, palavra-chave principal no começo), `caption_short` (<= 150 + hashtags), `youtube_description` (300-2000 caracteres, alvo 800-1800; os ~150 primeiros carregam as keywords e a promessa; 2-3 parágrafos, linha `Topics:`, crédito da fonte), `keywords` (12-25) e `hashtags` (3-5). A mensagem do usuário ganha o bloco **CAMPANHA** (`creator.campaign_brief`: perfil, `hashtags_base`, `seo_foco`, `episodio_url` de `campanha.json`); cada campanha é independente.
- **Validação por código** (`agentes/seo.py`, sem LLM): legenda e descrição só ASCII/emoji (legenda), sem IA/japonês (marca só vale em texto de TELA: título, hook, cartões; descrição e legenda podem citar nomes reais); hashtags da campanha primeiro e hashtag de outra campanha descartada; descrição só pode ter a URL do `episodio_url` (o código acrescenta `Full episode: <URL>` e as hashtags no fim) e reprova keyword stuffing (frase de 2+ palavras > 3x); **keywords filtradas por evidência**: pelo menos metade dos tokens (sem stopwords, plural normalizado) no roteiro tocado, na ficha da história que cobre o clipe, nas entidades do `episode_map` (pessoa só empresta papel/notas se o nome aparece no trecho; capítulos que cobrem o clipe) ou nos termos de formato/`seo_foco`/perfil da campanha; o resto vai para `descartes` com o motivo; sem repetição, <= 25 termos e <= 500 caracteres no campo de tags do YouTube. Avisos (não bloqueiam): descrição < 800, < 12 keywords, sem `Topics:`, primeiros 150 sem keyword.
- **clip.json (rascunho)** passa a levar `description_yt`, `caption_short`, `keywords`, `hashtags` (além de `title`, `tags`, `cta_question`). `post.make_md` imprime, TUDO em blocos de código, título (+ opções), legenda curta, descrição do YouTube, tags do YouTube (<= 500) e hashtags; TikTok/Reels usam a legenda curta e `hashtags` do clipe; hashtags fixas vêm de `CampaignPolicy.hashtags_base` e `post.base_tags` da receita atual. Clipe antigo (sem os campos) gera o `.md` como antes.
- **`swarm-post --campaign C --clip C## [--spec clip-i] [--regen] [--session-limit 30]`** (`swarm/postpack.py`): só o pacote de postagem de um clipe existente (sem render): `creator_v2` em MODO SÓ POSTAGEM, 1 requisição (+1 de reparo se título/legenda/descrição reprovarem no código). Escreve `cortes/C##/_fontes/<clip>.post.json` (pacote, descartes, avisos; cache: sem `--regen` = 0 requisição) e `cortes/C##/<receita>.post.md` ao lado do MP4 (nunca sobrescreve MP4 nem o `.md` do render); se o clipe é `clip-ai-draft.json`, acrescenta os campos SEO a ele. `campanha.json` ganhou `episodio_url` e `seo_foco`.

## Face tracking (`track/1`)
`clippia track --clip C##` (factory `vision`, `vision/track.py`) detecta o nariz por frame (MediaPipe BlazeFace local), suaviza offline (Hampel -> buracos -> Gauss de fase zero -> vmax -> zona morta -> clamp), reinicia a cada corte de plano e simplifica (RDP) em chaves `[t, cx]` gravadas em `cortes/C##/_fontes/<receita>.track.json` (+ `.track.png`, `.track-sheet.jpg`). `t` = linha concatenada pré-speed, `cx` = px da fonte (mesmo referencial de `camera_exprs`).
Receita liga com `tracking.enabled` (hoje só `podcasts/simple-plus`); o render reaproveita o `track.json` se a `chave` (fonte + trechos + parâmetros) bater, senão recalcula. Desligar num clipe: `overrides: {"tracking": {"enabled": false}}`. Cache bruto das detecções em `<campanha>/.clippia/cache/track/`.
`graph.track_expr` compila as chaves numa árvore binária de `if(lt(t,..))` (o ffmpeg quebra com ~98 `if` encadeados); `camera_exprs` usa a mesma ideia quando há > 40 janelas×trechos. O filtro vai ao ffmpeg por arquivo (`-/filter_complex <rn>.filter.txt`). Ordem do grafo: o recorte (com tracking) vem antes de B-roll, marca d'água, legenda. PRD: `docs/prds/face-tracking-prd.md`.

## Presets e camadas (captions, tracking)
Dados -> composição -> adaptadores: `edit/presets/{captions,tracking}.json` (dados, um nome por estilo) -> a receita escolhe com `"captions": {"preset": "limpa-1p"}` / `"tracking": {"preset": "agil"}` (`recipe.apply_presets`: o preset é a base; o que a receita ou os `overrides` do clipe escrevem por cima vence; preset inexistente é erro com a lista) -> adaptadores que só leem o bloco já resolvido (`captions.py` gera ASS; `vision/track.py` gera chaves; `graph.py` gera ffmpeg).
Captions: `case` (`upper`|`lower`|`asis`), `color_cycle` (cores RRGGBB em rodízio por grupo), `words_per_group`. Presets: `classica` (padrão histórico), `limpa-1p` (1 palavra, Montserrat-Alt1 minúscula, branco/verde/azul claro/amarelo).
Tracking: presets `agil` (σ 0,08 s, vmax 400 px/s) e `agressiva` (σ 0,04 s, vmax 700 px/s). Porta `vision/ports.py::FaceDetector`; adaptador MediaPipe registrado em `track.DETECTORS` (trocar de detector não toca no núcleo).

## Face tracking e cameras[]
Nos blocos sem rosto (`origem=padrao`) ou com 2+ rostos (`origem=camera`), a trajetória usa o `cx` da janela de `cameras[]` (convertida para a linha concatenada por `track.cameras_to_pre`) e, sem janela, o `framing.default_cx`. `cameras` entra na `chave` do `track.json`. Bloco < `tracking.min_bloco_s` (0,5 s) colado na borda de um trecho gera AVISO `tracking_plano_relampago` (sobra de outro plano no corte).

## Receitas de podcast: 3 raízes + variantes (reorganizado em 2026-12-06)
`recipes/podcasts/<raiz>/recipe.json` (completa) e `recipes/podcasts/<raiz>/<variante>/recipe.json` (só a diferença: `extends` = a raiz, `remove` = chaves a tirar). Uma regra: variante = mãe + o que declara; dicionário mescla, lista substitui; só 1 nível (variante de variante é erro). `recipe["name"]` = caminho da pasta. `clippia recipe [nome]` mostra o resultado resolvido.
| Nome | Mãe | Antes |
|---|---|---|
| `simple` | raiz | simple |
| `simple/title` | simple | simple-title |
| `simple/plus` | simple | simple-plus |
| `interlude` | raiz | standard-interludes |
| `interlude/cards` | interlude | standard-cards |
| `interlude/plain` | interlude | standard |
| `split` | raiz | split |
| `split/cards` | split | split-cards |
| `split/video` | split | split-video |
| `split/papel` | split | advanced-papel |
Nomes antigos continuam aceitos (`core/naming.py::RECIPE_ALIASES` + `canonical`); o `clip.json` não precisa ser reescrito. Nome do MP4 = caminho sem a categoria com `-` (`simple/title` -> `simple-title.mp4`, `interlude` -> `interlude.mp4`); `standard` deixou de colidir com `simple` (agora `interlude-plain`). Prova de equivalência: as 12 receitas resolvem idênticas à linha de base e os snapshots de filtro (`tests/golden/recipes/`, renomeados) ficaram byte-idênticos. Nos textos acima, `split-video`/`split-cards` como TIPO DE LAYOUT (`layout.type`) não mudaram.

## Regras de receita e decisões fixas (detalhe movido do `AGENTS.md` raiz em 2026-12-06)
O `AGENTS.md` raiz guarda só a regra dura curta; o detalhe mora aqui.
- **Variantes e apelidos:** ver a seção anterior. `clippia recipe` lista; `clippia recipe <nome>` mostra a resolvida. Receitas especiais e regras de anúncio do patrocinador: seções desta página e `docs/planejamento/05_interludios/catalogo.md`.
- **Trava de B-roll no pré-voo** (receita com `broll.enabled`, ex.: `simple/plus`; `preflight.broll_findings`): ERRO `broll_obrigatorio` (0), `broll_lacuna` (> 15 s sem B-roll, do 0 s ao fim), `broll_longo` (> 2 s; `resolve_extras` repete o teto e arredonda `start`/`end` ao quadro), `broll_no_gancho`, `broll_na_emenda`, `broll_receita_sem_suporte` (B-roll no spec de receita sem `broll`); AVISO `broll_proximo` (< 6 s início a início) e `broll_desalinhado` (item com `t_palavra`: entrar 0,05-0,35 s antes). Só `--ignore-broll` libera essas travas (`--ignore-preflight` não). A mensagem lista os slots de `edit/broll_slots.py` (pessoas citadas do registro + léxico de eventos `broll_lexico.json`, fora do gancho/emendas, entrada 0,2 s antes da palavra) e instrui a IA: `download-asset` -> ler `_manifest/<arquivo>.frames.jpg` (nome da pasta em `settings/naming.yaml` -> `clipes.manifesto`; `assets/` só com vídeos; sidecar `.meta.json` na mesma pasta, e o formato antigo ao lado do vídeo ainda é lido) e preencher o sidecar -> `broll` no clip.json -> pré-voo. Fonte (`broll_source_findings`): ERRO `broll_ausente`/`broll_ia` (logo de terceiros no B-roll deixou de ser checado, decisão do usuário em 2026-12-07); AVISO `broll_sem_manifesto`/`broll_nao_revisado`/`broll_sensivel`. `broll[].file` simples = `cortes/C##/assets/<nome>`. Entrada suave: `broll.in_curve/blur_sigma/settle_scale/settle_s/alpha_in_s`. PRD: `docs/prds/broll-momentos-prd.md`.
- **Pré-voo:** corte estendido (≥4 trechos e ≥40 s) sem `phases` = ERRO `fases_obrigatorias`; `sem_janela_camera` = AVISO. `--preflight-only` sai com exit 0 mesmo com ERRO: ler `preflight.md`, não o código de saída.
- **Duração do clipe:** janela de seleção 25-60 s (`core/contracts.py::DUR_MIN/DUR_MAX`, 60 s com prioridade). A meta `dur_s` 20-45 s de `docs/planejamento/03_estilo/metas.json` é de estilo do `clip-score` e só gera aviso. Risco: `factories/moments/mining.py` usa `DUR_MIN = 22.0` (ver `docs/prds/icm-economia-tokens-prd.md` §9).
- **Legado `content/`:** local e gitignored, **somente leitura**, mantido para não quebrar trabalho existente; `Campaign.find` ainda varre essa raiz por sufixo (layout antigo com `raw/` e `cuts/`). Não escrever nada lá. `assets/` e `referencias/` continuam no projeto.
- **Transcrição e velocidade:** sem atempo **na transcrição** (uma passada a 1,0x com palavras); no render, acelerar é escolha da receita (`speed`: `setpts`+`atempo` no fim do grafo).
- **Editores:** pivô é JSON próprio (EDL/CSV não são pivô); LosslessCut é o primeiro editor; CapCut só por último e com versão congelada.
- **Regras comuns de receita (movidas do `AGENTS.md` raiz):** `clip-score` depois do render; todas normalizam para -14 LUFS; Lab não posta sem avaliação da Reach; famoso nomeado pela primeira vez ganha foto na tela; sem marca escrita na tela (`docs/planejamento/03_estilo/marcas_bloqueadas.json`).
