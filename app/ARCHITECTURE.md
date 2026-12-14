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
- **Onde vivem os dados:** prompts em `app/prompts/` (`<nome>_v<N>.md`; o método LLM manual usa `moments_v2.md`, carregado por `factories/moments/llm.py`; o `moments_v1.md` está congelado e só é lido para runs antigos); receitas em
  `app/factories/edit/recipes/<tipo>/<nome>/recipe.json`; estilos visuais e o GSAP embutido em `app/factories/motion/styles/` (`_vendor/gsap.min.js`); goldens de teste em `app/tests/golden/`.
- **Fase feita (swarm de IA, provedor padrão NVIDIA direto; hoje descrito em "Swarm v4" abaixo; `docs/planejamento/06_swarm/plano-openrouter-multifase.md`):** cada agente entra como factory em `app/factories/agents/<nome>/`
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
| `agents/swarm` | swarm (run, status, approve, make, post, visual, visual-plan, replay, metrics, doctor) | `factories/agents/swarm/` (runner de fases, `swarm.json`, agentes em `agentes/`) |
| núcleo (`cli/main.py`) | test | sem factory |

## IA - passo 1: provedor, cliente e cache (provedor padrão NVIDIA direto; 2026-12-10)
- **Provedor (decisão do usuário, 2026-12-10):** NVIDIA direto (`--provider nvidia`, padrão), **qualquer modelo NVIDIA** do catálogo (`llm-models-refresh --provider nvidia`; chave `NVIDIA_API_KEY` no `.env`, rate limiter pelos headers `x-ratelimit-*`).
  OpenRouter continua disponível (`--provider openrouter`), **só `:free`** (id `:free`, preço 0, saída texto; senão `NotFreeModel` ANTES de qualquer rede; `provider.data_collection="deny"`, `OPENROUTER_DATA_COLLECTION=allow` libera).
- **Camadas:** `core/llm_client.py` (transporte urllib injetável, retry/backoff 429/5xx, `mask` da chave, saída JSON com **1 reparo**, circuit breaker **só em memória**, cadeia de **no máximo 2 modelos**, sem passada `temperature=0`, timeout **120 s**),
  `core/llm_catalog.py`, `core/llm_budget.py`, `core/llm_cache.py`, `core/prompt_store.py`, `core/llm_setup.make_client`; a factory `factories/agents/models/` traz o roteador (`router.py` + `routing.json`, `routing/1`) e os comandos.
  `cli/factory_contract.GRUPOS = ("agents",)`: pasta-grupo sem factory.json; cada subpasta é uma factory (nome = subpasta, import `factories.agents.<nome>`).
- **Ordem de cada chamada:** modelo permitido? -> cache (`<campanha>/.cache/llm/<sha1>.json`; chave = modelo + prompt_id + sha1 do prompt + entrada normalizada + parâmetros; hit = 0 requisição) -> chave -> orçamento
  (`budget.json` atômico: 1000/dia, sessão 150 por padrão `--session-limit`, 20 req/min; cada tentativa de rede conta) -> POST. O cache grava `latency_s`, `origin_run` e `origin_ts` (`LLMResult.cache_origin`/`cache_latency_s`).
- **Chave:** `NVIDIA_API_KEY`/`OPENROUTER_API_KEY` do ambiente ou do `.env` (lido só pelo código, uma variável); nunca em log/erro/cache. Só texto sai da máquina.
- **Roteador:** `pick(capability, catalog, exclude)` puro; pula modelo que sumiu/ficou pago/gera mídia/sem `tools`; Nemotron (NVIDIA) primeiro. `routing.json` só tem capacidades com leitor no código (`test_routing_orfas.py`):
  `episode_map`, `moments_window` (lacunas), `critic_cold_viewer` (nota), `broll_plan`, `creator` (post), `visual_plan`, `vision_check`, `smoke`, `ping`.
- **Prompts:** `prompt_store.load(id)` (frontmatter id/version/task/inputs/output_schema; a maior versão vale; `moments_v1.md`/`moments_v2.md` sem frontmatter, metadados em `app/prompts/index.json`); versões antigas sem leitor ficam em `app/prompts/_archive/`; `prompts-check` valida.
- **REGRAS.md da campanha** é injetado só na capacidade da nota (`common.REGRAS_CAPACIDADES`); as demais chamadas não o recebem.

## Swarm v4: pool por código, lacunas, nota e `documentos/moments.md` (2026-12-10; rev. 8 em 2026-12-12; PRD `docs/prds/swarm-simplificacao/`)
O swarm só dá **nota**: nada de veto, votação, portão ou aprovação elimina momento; o usuário escolhe os ids na lista. Grafo (`swarm.json`, `swarm/1`): `episode_map -> pool -> medidas -> nota -> moments` (`medidas`: só código, opcional).
- **Runner** (`runner.py`): fase -> agente (módulo em `agentes/`: `VERSION`, `PROMPTS`, `run(ctx)`) -> capacidade -> entradas. Cada fase grava `runs/<data>_swarm/<fase>.json` (`swarm_phase/2`, atômico, com `input_sha1`, `data_sha1`, `calls`, `exec`);
  **retomável** (`input_sha1` igual = fase pulada, 0 requisição). `run.json` (`swarm_run/1`): campanha, episódio, `units_sha1`, sha1 do grafo, `cache_ns`, `fresh`, `parent_run`, `health`. `--new --fresh` mede custo real (cache `ns-<run>`).
  Falha total de uma fase = erro (exit != 0, log `FIM status: erro`); falha parcial = anotação (`janelas_falhas`, `lacunas_sem_ia`, `sem_nota_ia`). Orçamento insuficiente para o plano de requisições aborta ANTES da rede. A saúde da transcrição só avisa (`run.json.health`), nunca bloqueia.
- **`episode_map`** (rev. 6: DOIS estágios; a chamada única de 6-9k tokens de saída estourava o read timeout): **estágio 1 "mapa"** (`episode_map_v4`, capacidade `episode_map`, `max_tokens` 2000, raciocínio desligado): 1 chamada com o episódio inteiro, só `chapters/people/brands/tone`;
  **estágio 2 "fichas"** (`fichas_v1`, capacidade `episode_fichas`, `max_tokens` 1500, raciocínio 256): 1 chamada por JANELA de capítulos (4-6 min, 30 s de sobreposição), 3 em paralelo, 2 a 4 fichas cada, recebendo o mapa (pessoas, tom) como brief.
  Fusão por código: junta, remove sobreposição >= 50 % entre janelas, reordena, renumera `sNN`; mantém validação, `cap_story`, `trim_blocked`, ganchos por código e o schema `episode_map/3` (o `brief` não mudou). Janela sem resposta = sem fichas dali (`fichas_sem_ia[]`, status `parcial`; o pool por código cobre); falha total do mapa = erro claro.
  Orçamento conferido ANTES da rede (estimado antes do mapa, exato antes das fichas). Benavidez: 1 + 6 = 7 chamadas, entrada do mapa ~10,5 mil tokens.
- **Dimensionamento** (`factories/agents/swarm/dimensionamento.py`, bloco `params.dimensionamento` do `swarm.json`, sobrescrito por `swarm.dimensionamento` da campanha e por `swarm run --set chave=valor`): `capitulos_min/max`, `fichas_min/max`, `janela_min_s/janela_max_s`, `sobreposicao_s`, `lote_nota`, `concorrencia`, `max_momentos_prompt` (teto global de momentos por prompt; o excedente vai em lotes extras, nada é descartado) e `max_tokens.<capacidade>` (manda sobre o `routing.json`). Os prompts recebem os números por placeholder (`{N_FICHAS_MIN}`, `{N_CAP_MAX}`, `{SOBREPOSICAO}`...). Valor inválido = `SystemExit` claro antes da rede.
  Valores efetivos ficam em `run.json.dimensionamento`, no fingerprint das fases (mudou = a fase refaz) e num evento do log com a estimativa de tokens de entrada por chamada. `swarm run --estimar` (zero rede) imprime chamadas e tokens (entrada/saída) por fase e o `--session-limit` mínimo recomendado (1,5x chamadas + 2).
- **`pool`** (`agentes/pool.py`, **0 requisição** para os momentos): (a) fichas -> momento montado (`hook.fit_hook`, `fit`, `pregate.Gate` conserta), (b) heurístico `find_moments`. Fusão por sobreposição >= 50 %: fica a de maior retenção, as outras viram `variantes[]`.
  **Nunca remove:** `listados + fundidos == gerados`, `removidos == 0`; falha objetiva (duração fora da banda da campanha: 25-60 s por padrão) vira risco anotado. IDs `m###` estáveis (sha1 das unidades; `runs/<run>/moment_ids.json`).
  **Riscos por momento (RF16, `agentes/transcricao.py`, código puro):** `fala_perdida` (segundos + % da janela tocada, pela saúde do episódio), `legenda_corrompida` (rótulo de apresentador inserido pelo ASR), `credito_bumper` (crédito/rodapé repetido no episódio) e `gancho_fora_da_janela` (gancho que não aparece literalmente nas unidades tocadas). São anotações (`source: codigo`), nunca veto. **Gancho repetido (RF17):** ganchos normalizados iguais (ou subsequência ordenada com >= 80 % dos tokens) ganham `gancho_duplicado` nos **dois** lados, citando o id do irmão; **não funde, não remove e não reordena**.
  **Lacunas:** capítulo (`core.chapters.load`) com fala >= 20 s e SEM momento depois da fusão -> 1 chamada `moments_window` por capítulo (<= 4 000 tokens; `concorrencia` em paralelo). Falha de modelo -> `lacunas_sem_ia[]`; sem lacuna = 0 requisição.
- **`medidas`** (rev. 7; `agentes/medidas/`, **0 requisição**, entre `pool` e `nota`): roda as medidas de `dimensionamento.medidas` (padrão `["loop"]`; `--set medidas=nenhuma` desliga) sobre os momentos do pool e grava `runs/<run>/medidas.json` (`medidas/1`, por id de momento; o wrapper da fase fica em `medidas_fase.json`). `agentes/medidas/__init__.py` é o registro nome -> módulo (`medir(idx, momento, lim)`, `resumo(dict)`, `FRASE_NOTA`) e o runner da fase; sem classes nem plugins: medida nova = um módulo + uma linha no REGISTRO. A nota recebe UMA linha `medidas: <resumo>` por momento e uma frase na âncora (placeholder `{MEDIDAS}` do `nota_v1`, vazio sem medidas); o `moments.md` ganha uma coluna por medida (antes de `origem`). **Nada filtra nem reordena**: a nota continua só do modelo. Sem a fase no grafo (tirar `medidas` e a entrada `medidas` de nota/moments) ou com `medidas: []`, `nota` e `moments.md` saem byte a byte como antes (testado).
  **`loop`** (`medidas/loop.py`): no clipe MONTADO (ordem hook/setup/tension/payoff, tempo acumulado) mede `abre_s` (1ª unidade com `?`, curiosity gap em inglês tipo "you won't believe"/"the thing is"/"so what happened", mistério, número absurdo; sem nenhum, contraste "but/except"), `fecha_s` (marcador "turns out"/"that's why"/risada ou início da parte payoff), `vao_s`, `fecha_dentro`, `aninhado` (outra abertura forte dentro do vão), `spoiler` (gancho = 1ª unidade do payoff, a <= 3 unidades dela ou dentro da faixa do payoff), `final_aberto` (informativo) e `tipo` (pergunta|promessa|conflito|misterio|numero|nenhum). Limites em `dimensionamento`: `loop_abre_max_s` 5, `loop_vao_min_s` 8, `loop_vao_max_s` 40 (**HIPÓTESES**, a calibrar com retenção real; `--set loop_vao_max_s=30`). Exemplo de célula: `2s→31s pergunta · SPOILER · vão longo`.
- **`nota`** (`agentes/nota.py`, capacidade `critic_cold_viewer`, prompt `nota_v2`): UMA rodada de espectador frio em lotes de `lote_nota` (10; 25 momentos = 3 chamadas), `{id, nota_viral 0-10, motivo, riscos[]}`. O prompt da rev. 8 (RF22) manda usar a escala inteira, sem concentrar tudo em 7–8, e dar nota dura quando o gancho não é pago pelo clipe. O código mede duração, retenção, gancho e riscos e ordena:
  nota desc, nulos no fim, empate por retenção. Lote que falha -> `nota: null` + `sem_nota_ia`; o momento continua na lista. Sem veredito, sem árbitro, sem portão (`swarm approve` só avisa e remete a `swarm make --ids`).
- **`moments`** (`agentes/moments_md.py`, sem LLM): grava `runs/<run>/moments.json` (`moments/1`, consumível por `clip --run <run> --moment m001`) e `<campanha>/documentos/moments.md` (caminho em `settings/naming.yaml` -> `documentos.moments`):
  tabela de 11 colunas (`#, id, nota, episódio, início, fim, dur, título/gancho, motivo, riscos (anotação), origem`), todos os momentos de todos os episódios (`swarm run --episode all`, sempre explícito), nota desc, `—` onde não há valor, escrita atômica. `dur` é a **duração tocada** (RF18; com `parts`, soma das partes; sem `parts`, `end - start`) e `score` volta a ser o score do código, não `nota / 10` (RF19; a nota fica em `flags.nota`).
  **G11 — qualidade do top-10 (mede e avisa):** `agentes/topo.py` roda quatro checks determinísticos nos 10 primeiros momentos da nota: gancho literal, fala perdida <= 20 %, sem crédito/rodapé e duração tocada dentro da **banda da campanha** (25-60 s por padrão). Passa com >= 8/10; se falha, o cabeçalho de `documentos/moments.md` começa a linha com `AVISO` e informa ids + checks (e a banda usada). Nada é removido/reordenado e o run não vira erro.
  Arquivo sem o cabeçalho `Gerado: ... swarm` (do usuário) nunca é sobrescrito. É a única escrita do swarm em `documentos/`.
- **Banda de duração POR CAMPANHA (rev. 9, F11.5):** `core/campaign_cfg.banda_dur(c)` é a **fonte única** e devolve `(min, max, alvo)` em segundos. Sem config: o contrato global (25, 60, **alvo 60**, monótono). Com config: o que a campanha pediu, em `<campanha>/campanha.json` (`dur_min`, `dur_max`, `dur_alvo`; `dur_alvo` ausente = `dur_max`); valor inválido (`min >= max`, alvo fora da faixa, não numérico) = `SystemExit` com mensagem clara na LEITURA (o código nunca grava a config — ela é do usuário).
  A banda vale em todo o funil: validação (`contracts.validate_moment`), heurística (`find_moments` — o `dur_bonus` 1,5 passa a premiar a proximidade do **alvo**), mineração por frase (`mining.py`, mesma forma: pico, patamar e cauda negativa), lacunas (`llm.ingest`), `moments find`, **prompt** (`DUR_MIN`/`DUR_MAX`/`DUR_RULE` por placeholder, texto genérico), **G11** (check (d)) e `swarm metrics`. `core/contracts.dur_pref(dur, lo, hi, alvo)` sobe de 0 em `lo` até 1 no alvo e desce até 0 em `hi` (com alvo = máximo, é idêntica à de antes). A banda entra no fingerprint das fases (`dur_band` nos params + `globals_fingerprint(c)`): mudar a config invalida o cache das fases. **Sem config, nada muda** (byte a byte).
  Rev. 2 fechou os três lugares que ainda usavam o global e quebrariam a banda: o **ajustador de duração** (`agentes/fit.py`: `fit_parts(..., banda=)`; alvos derivados — `target_max = hi-0,5`, `target_min = lo+1,0`, `stretch_to = alvo` quando `alvo < hi`, senão `hi-2`), o **portão** (`agentes/pregate.py::_refit`, que decide "dentro" pela banda e repassa a banda ao `fit`) e a **estimativa** (`swarm/dimensionamento.py`: com banda declarada, conta o prompt **renderizado** da campanha e mostra a janela no `swarm run --estimar`). O `swarm metrics` imprime a banda usada (`- banda de duração: 25-60 s (alvo 60 s)`).
- **`swarm make --ids m003,m007 [--episode E|all] [--render]`** (`make.py`): por momento escolhido monta por código o `clip.json` em **`podcasts/simple/plus`** (outra receita = erro) e o plano de B-roll `cortes/<NNN Título>/_fontes/<v>/broll.md` (1 chamada `broll_plan` por clipe; falha do modelo = busca do código, `sem_ia`).
  Re-execução preserva as linhas `ok`/`sem_material`; sem material o render não roda (pré-voo `broll_pendente`/`broll_lacuna`); só `--ignore-broll` libera. Nada de `cortes/` é sobrescrito (versão nova = pasta nova).
- **B-roll de `simple-plus`** (`factories/edit/broll_plan.py` + `broll_slots.py`): um B-roll a cada ~5 s **de fala** (do fim de um ao início do próximo), cada um <= 2 s, nunca no gancho, nas emendas nem no último 1 s; o arquivo da biblioteca (`asset:<sha12>`) pode servir a vários clipes, com `src_start` distinto.
  Formato do `broll.md`: cabeçalho livre + UMA tabela de 9 colunas (`n, início, fim, palavra, o que mostrar, busca, arquivo, src_start, status`; `status` = pendente | ok | sem_material). Linha ilegível = ERRO `broll_plano_invalido` com o número da linha.
- **Comandos por clipe mantidos (contrato congelado em `tests/test_swarm_contrato_comandos.py`):** `swarm post` (`postpack.py` + `agentes/seo.py`; pacote de postagem, 1 requisição `creator` em modo só postagem, escreve `post.md`/`<clip>.post.json`),
  `swarm visual-plan` (`visual_planner.py`; plano `visual_plan/1` do nível avançado -> `<clip>-adv-swarm.json` + `.md`), (`swarm interludes` e as capacidades `interlude_plan/design/critic` foram removidos em 2026-12-10, rev. 5 do PRD swarm-simplificacao),
  `swarm visual` (`visual_check.py`; ~10 quadros JPEG a um modelo com visão) e `swarm make --recipes` (massa: receitas + interlúdios + `post.md` + score + sheet; `RESULTADO.md`/`resultado.json`).
  `agentes/creator.py` ficou só com os validadores de título/tags/cta/cartões/gancho usados por esses comandos.
- **Replay e métricas (0 requisição):** `swarm replay` roda `pool` + `nota` sobre `tests/golden/swarm_benavidez/` (respostas congeladas); `swarm metrics` calcula cobertura, diversidade e funil (`pool`, `nota`) de um run. A rev. 8 acrescenta a **distribuição da nota** (`nota_dist`: histograma, média, desvio, mediana, banda 6–8,5, notas distintas e empates; RF20), a **calibração contra rótulos humanos** (`nota_rotulos`: MAE, acordo do top-10 e Spearman a partir de `.clippia/avaliacao/rotulos.jsonl`; RF21), o resultado do **G11** e as contagens de momentos com `dur` e com `score` independente da nota (G12).
- **Removidos na F8:** fases `fit`/`compliance_check`/`creator`/`rules_reviewer`/`visual_check`/`interludes` do grafo, árbitro, portão, `assemble`, `benchmark`, `migrate-paths`, os 13 apelidos `swarm-*` (use `clippia swarm <subcomando>`), capacidades órfãs do roteador.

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
  `swarm run` só AVISA (imprime AVISO) e grava o veredito em `run.json.health` (`blocked: false`); nada bloqueia o run (swarm v4); `--ignore-transcript-health` é deprecada e sem efeito.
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
9. **Nome de artefato tem um dono (P2, PRD `workflow-desacoplado`).** Wrapper de fase do swarm = `<id>.phase.json` (`swarm_phase/2`); documento de domínio = nome do schema (`moments.json`, `moments/1`). Nunca coincidem; um `_files` que termina em `.phase.json` falha antes de gravar. Leitura: `core.atomicio.read_phase` (tenta `.phase.json`, depois `_fase.json`, depois o `.json` se parecer wrapper).
10. **Porta `factories/edit/api.py` para o swarm.** O swarm importa de `factories.edit` só `api` (reexporta `Timeline` e os módulos `advanced, broll_plan, camera, montar, people, post, preflight, recipe, render, resolve, scorecard`; sem `def`/`class`, ≤ 40 linhas; guarda em `test_arquitetura`). A regra vale só swarm -> edit; as 65 violações de "factory só importa `api`/`contracts`" em outras factories (assets, audit, vision, status, effects.core, moments, motion, sources, transcribe...) ficam fora do escopo.

### Orquestrador `clippia workflow` (`factories/workflow/`)
Entrada única do fluxo; só chama `clippia <cmd>` por subprocesso (não importa outra factory). `fases.json` (dado) lista 15 fases com `precisa`/`gera`/`manual`; pronta = todo `gera` existe e não é mais velho que o `precisa` (fases do swarm só contam o run cujo `run.json` tem o MESMO `episode`).
- `workflow status`: pronta/falta/manual por fase e o próximo comando exato. `workflow run [--until FASE]`: executa as não prontas e não manuais; para na primeira manual ou falha. `workflow phase <nome>`. `workflow make --ids m101,m203 [--render]` (`swarm make`; render só com `--render`).
- Fases MANUAIS (só imprimem o comando): download (precisa da URL), gatilhos, clip_json/broll/preflight (escolha de ids), render, review, post. `clip-review`, `gatilhos-approve` e render sem `--render` são recusados no código (`BLOQUEADOS`).
- OCULTOS da `--help` (`OCULTOS` em `cli/main.py`; seguem registrados e funcionam): `download-episode, transcribe, units, align, clip, render`.

### Fontes de config (nenhuma flag muda caminho)
| O quê | Onde | Observação |
|---|---|---|
| Caminhos e nomes de pastas/arquivos | `settings/paths.yaml`, `naming.yaml`, `campaigns.yaml` | única forma de mudar um caminho é editar o YAML |
| Dimensionamento do swarm (fases, limites, capability) | `factories/agents/swarm/swarm.json` | schema `swarm/1` |
| Modelos por tarefa | `factories/agents/models/routing.json` | gerado/atualizado por `llm-models-refresh` |
| Formato visual do clipe | `factories/edit/recipes/**/recipe.json` | clip.json = conteúdo; receita = formato |
| Chaves de API | `.env` (nunca lido/impresso por agente) | provedor NVIDIA direto |
Exceção conhecida (decidida em 2026-12-10, ficam como estão, não tocam `runs/`): `campaign` `--output` (default `campaign.ics`, `factories/campaign/cli.py`) e `effects` `--output` (índice compacto, `factories/effects/cli.py`).

## Árvore do app (FINAL)
```
app/
  run.py                  entrada fina: clippia <comando> (ou app/run.py) -> cli.main.main
  ARCHITECTURE.md  README.md
  cli/                    núcleo da CLI: main.py (argparse, comando test), registry.py (descobre factories/*/cli.py), factory_contract.py (factory/1)
  core/                   paths, atomicio, hashing, contracts (units/1, moments/1), stage (cache), experiment (registro), cliargs, units_index. Não importa factories nem cli
  prompts/                prompts centralizados (moments_v2, smoke_v1, ping_v1) + index.json + README; carregados só por core/prompt_store
  tests/                  unittest (stdlib): app/run.py test  (golden/: filtros aprovados, NÃO mudar; test_arquitetura.py guarda as camadas)
  factories/              o pacote Python das factories (cada pasta: factory.json + cli.py + código)
    stages/               units.py, align.py + cli.py: comandos units, align
    moments/              windows, features, heuristic (B), legacy (A), mining (frases: R1–R11), llm (C; prompt em app/prompts/) + cli.py: find, llm-prepare, llm-ingest
    eval/                 metrics, silver (gabarito prata), blind (julgamento cego e rótulos) + cli.py: eval, blind, score
    assets/               manifest.py (biblioteca de elementos, ver abaixo), meta, commons, describe, catalog + api.py (porta pública, só imports) + cli.py: assets-* (incl. assets-describe: visão NVIDIA no bloco visual; assets-catalog: catálogo por sha1)
    reference/            reference.py (referências de estilo) + cli.py: ref-*
    edit/                 FÁBRICA DE EDIÇÃO (ver seção abaixo): cli.py + helpers.py (clip, render, seams, clip-score, post-seo) e o motor:
                          recipe timeline captions graph camera resolve post render preflight seams scorecard compliance people cards advanced sfx_bus seo
      recipes/<tipo>/<nome>/recipe.json    o formato (podcasts/standard, split, split-cards, advanced-papel...)
    vision/               face.py + cli.py (faces): detecção LOCAL de rosto (MediaPipe, modelo versionado), contrato faceboxes/1
    transcribe/ cutout/ inspecao/   comandos transcribe, cutout, words
    sources/llc.py        leitura do .llc do LosslessCut (só leitura; sem factory.json: biblioteca, não comando)
    agents/<nome>/            swarm de IA (NVIDIA direto), mesmo contrato factory/1
```

## Pensar como clipper: momentos MONTADOS (contrato `moments/1` estendido)
O gosto do usuário só aparece depois da edição (os recortes crus de C01, C03 e C09 levaram nota 0; os clipes montados foram aprovados). Por isso o momento deixou de
ser só um intervalo contíguo: pode trazer `parts` (na **ordem de reprodução**): `hook` (frase falada <= 3,5 s, pode vir do futuro: cold open), `setup`, `tension`
(com `drop` para repetição/enrolação) e `payoff` (frase que fecha). Mais `overlay` (2 linhas na tela, inglês, <= 24 caracteres), `title` e `sense_check`. O contrato
continua sendo `moments/1`; momento sem `parts` (heurística, legado) segue válido.
- **Validação (código, `core/contracts.py`):** hook primeiro e payoff por último; nenhuma unidade tocada duas vezes (cold open exige `drop` na parte que a continha);
  setup/tension/payoff avançam para frente na origem (nunca resposta sob outra pergunta); história <= 120 s entre as pontas; duração tocada 25–60 s (`core.contracts.DUR_MIN/DUR_MAX`; a campanha pode estreitar a janela com `core.campaign_cfg.banda_dur`); por padrão o topo da banda (60 s) tem o bônus `dur_bonus` na heurística (com banda da campanha, o bônus premia o ALVO dela); no ranking do swarm o peso é NEUTRO por padrão (`peso_60s` da campanha liga); hook literal e <= 3,5 s.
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
- O prompt do LLM do método manual (`moments_v2.md`) ganhou a mesma regra: nada de pronome sem dono nem de referência de fora nos primeiros 10 s.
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
- **Tempo morto entre falas (`seams.trim_dead_air`, receita com `dead_air.enabled`, ex.: `podcasts/dark-motivation`):** na montagem do spec (`montar_spec`, depois do snap), silêncios embutidos nos trechos maiores que `dead_air.min_gap_s` (default 0,45 s, por palavra) encolhem para `dead_air.keep_s` no total (default 0,25 s, meio a meio), cabeça/cauda inclusive. Com o wav do episódio, cada borda nova é levada ao vale com `snap`; sem vale, o silêncio fica inteiro. Os trechos tocados reais são os `segments` gravados (e `segments_origem`/`dead_air_report` registram o que saiu); `parts_map` e `phases` são calculados **depois** do corte, então continuam verdadeiros. Sem `dead_air` na receita, desligado. O pré-voo lista os silêncios ainda removíveis por trecho no `parts_map` do `preflight.md` (faixa final), para corte manual sem adivinhar segundos brutos.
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

## Content Rewards: cadastro do clipe em até 30 min após o envio (obrigatório)

- **Regra do usuário:** sempre 30 minutos após o envio/postagem, o clipe precisa estar cadastrado no
  Content Rewards. `clippia post-send --confirm` (grava `.clippia/postiz/C##.json` com `integracao`,
  `plataforma`, `data`, `resposta[].postId`) é seguido **obrigatoriamente** pelo coletor de links e
  pela submissão; detalhe operacional na skill `clippia`, seção "Content Rewards".
- **Coletor determinístico `clippia contentrewards-links --campaign <c> --clip C## [--wait <s>] [--interval <s>]` (alias `contentrewards`)
  [--tiktok-url <url>]`** (`factories/campaign/postsend.py`, somente leitura): polling curto (padrão
  `--wait 180`, `--interval 15`; nunca infinito) sobre `postiz posts:list` casado pelo `postId` do
  registro, com fallback `posts:missing` quando publicado sem URL. Fontes do link por plataforma:
  YouTube = canônica `youtube.com/shorts/<releaseId>` (`releaseURL` cru preservado em `release_url`);
  Instagram/Facebook/TikTok/X = `releaseURL` do Postiz quando presente (Instagram: o `releaseId` é id
  numérico de mídia, **não** shortcode — sem `releaseURL` vira "link pendente de resolução", nunca URL
  chutada; TikTok/X idem sem username). `state=ERROR` é terminal e não queima o `--wait`
  (TikTok hoje: `ERROR App not approved for public posting` → pendente, resolvido com `--tiktok-url`
  do post manual no TikTok Studio). Saída em `dados` (`contentrewards/1`): `links`, `pendentes` com
  motivo, `published_at` por plataforma e o **deadline = `posts[].data` + 30 min** (`deadline_utc` +
  `deadline_local` com offset; derivado deterministicamente do registro — não é gravado em arquivo
  novo). Exit ≠0 se restar pendente, com os links parciais em `dados` (`cli/output.py` preserva
  `dados` anexado ao `SystemExit`).
- **Submissão automática determinística (`--submit`, sem IA no loop):** após coletar, o mesmo comando
  submete cada link publicado via `POST /api/submission/submissions` `{campaignId, url}` (payload
  observado no bundle da própria página; a abertura do diálogo usa
  `GET /api/submission/submissions/candidate-videos?campaignId=<uuid>`) executado **dentro da página
  logada** por `factories/campaign/crsubmit.py`: Edge com perfil persistente dedicado
  (`.clippia/edge-cr-profile`, CDP na porta de depuração local, WS mínimo stdlib) faz o fetch
  same-origin com o cookie da sessão — nenhum cookie/token é lido, impresso ou gravado. Login é
  único/manual pelo usuário (`--login` abre o perfil e espera entrar; sem sessão o `--submit` sai
  ≠0 `login_necessario` sem tentar POST). Dedupe: `candidate-videos` (`state=submitted_here`
  pula) + ledger `contentrewards_submissoes` no registro do clipe; duplicata residual recebe
  rejeição do servidor. `--dry-run` imprime os POSTs montados sem enviar. Comprovantes em
  `dados.submissoes` (id/erro por plataforma); falha numa plataforma não impede as outras.
- **Fallback manual:** navegador logado do criador (campanha Double Coverage x Sean O'Malley:
  `https://contentrewards.com/c/campaigns/4ea59b0e-dce1-4e30-bec6-f80164410c89`), plataforma a
  plataforma, **dentro do deadline**. Login expirado → entregar ao usuário os links prontos +
  deadline exato para colar em <1 min.
- **Provado no C005 (sean-omalley, somente leitura):** YouTube `youtube.com/shorts/fRUKgpnpzoU`,
  Instagram `instagram.com/reel/Dg8C9I7ytra` (mesmo shortcode do `/p/` manual), Facebook
  `facebook.com/reel/1783176099447233`, TikTok pendente-ERROR com exit 1 e `dados` completo.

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
O stdout capturado (modo compacto/json) vai para um único log legível rolante, `.cache/clippia/ultimas-1000.log`
(UTF-8 com BOM, append + trim atômico para no máximo as últimas 1000 linhas entre comandos; o campo `log` aponta
para ele). Os `.jsonl` por comando continuam como artefato de máquina.

Chamadas LLM (rev. 7): `LLMClient.complete` emite UM evento `llm_call` por chamada (`model`, `prompt_id`, `prompt_tokens`/`completion_tokens`/`total_tokens`, `latency_s`, `cache_hit`, `tentativa` na cadeia de modelos, `fase`; na falha `ERROR` com `erro`/`timeout`). O `ContextVar` não passa para threads sozinho: submissões paralelas usam `core.log.submit(ex, fn, ...)` e o runner marca a fase com `log.fase(pid)`. O `FIM` traz totais (`llm_chamadas`, `llm_total_tokens`...) e há um `INFO llm resumo <fase> / <modelo>` por par fase/modelo.

## Retenção de versões e partição durável/efêmero (2026-12-14)

Só a versão **promovida** fica visível na raiz do clipe (`promoted_clip` em `core/cliplayout.py` continua a fonte única).
**Duráveis** ficam em `_fontes/<v>/`: `clip.json`, `<receita>-<v>.recipe.json` congelada, `saida.json`, `review.json`, loudnorm final e `preflight.md` (agora versionado, ao lado do spec; leitores aceitam o flat legado `_fontes/preflight.md` como fallback).
**Efêmeros** de trabalho (`.ass`, `.filter.txt` uma vez só, `.filter.final.txt`, `.loudnorm-analise.filter.txt`, `.logo.png`, `.track.json`, `.corpo.mp4`, `score.json`, overlays) vivem em `.clippia/cache/render/<clipe>/<v>/` — cwd do ffmpeg no render, com fallback de leitura para o flat legado.
MP4 rebaixado na promoção vai para `.clippia/cache/mp4/<mp4_sha1>.mp4` (mover, dedupe por sha1, **sem TTL**), com `previous_version`/`previous_mp4_sha1`/`previous_mp4_cache` no `saida.json` da promovente; o `.md` rebaixado volta para `_fontes/<v>/` com guarda `.anterior` (nunca sobrescreve em silêncio — vale também para `review._promover`).
**Guarda de identidade (B-lite):** `content_hash` (spec efetivo canônico + receita nome/versão + sha dos assets do spec) gravado no `saida.json` novo; antes de alocar letra (`_persistir_spec` e render), hit idêntico para com mensagem nomeando versão+mp4 — sem letra nova, sem re-encode. Sem `content_hash` (legado), o hash é recomputado de `clip.json`+receita congelada.
`next_version` conta também os diretórios `_fontes/<v>/` existentes (letra com pasta nunca é reutilizada).
**TTL só do cache efêmero** (`retencao.cache_render_dias` em `settings/paths.yaml`, default 14): varredura por mtime no início de render/`swarm make`, tolerante a falha, logada em 1 linha. Nada disso toca `cortes/` nem o cache de MP4s: arquivo legado existente (corpo órfão, plano flat, MP4 antigo) **não** é movido/apagado automaticamente — só inventariado.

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

## Biblioteca de elementos (`content/assets/` global legada, só leitura + catálogo em `C:/Users/mathe/Videos/biblioteca/_catalogo/`)

**Catálogo único por sha1 (PRD `docs/prds/asset-library-catalog/`, implementado 2026-12-12):** `roots.biblioteca` em `settings/paths.yaml` aponta para `C:/Users/mathe/Videos/biblioteca` (fora do repo, dado local). Lá mora `_catalogo/<sha1[:2]>/<sha1>.json` (contrato `asset/1`, um por asset, com `visual`, `domains`/`not_for`, `used_in[]`) + `index.json` (`catalog-index/1`, gerado e determinístico). `clippia assets-catalog build` regenera a partir das fontes (manifesto global + sidecars + manifestos de episódio/restos legados — só leitura, nunca apaga; recusa gravar em `content/`); `check` valida sha1 nos dois sentidos e lista pendentes; `export --campaign` regenera `assets/<ep>/_manifest/manifesto.json` (`episode-assets/2`); `migrate` tem dry-run + `--apply --confirm <sha1 do plano>` + journal com backups + `--rollback` (nada apagado fora do journal). `assets-find`/`assets-check` leem o índice quando válido (0 aberturas de sidecar; fallback automático se stale). Filtro de domínio: mapa `domains:` em `settings/campaigns.yaml` (enum `combat-sports|sports|business|finance|gaming|entertainment|music|general`); `assets-find --campaign C` filtra pelo domínio da campanha (sem campanha = `general` = sem filtro; `--domain X` troca; `--all-domains` bypassa); `not_for` bloqueia; asset sem `domains` serve pra tudo. `pick` e `broll_reuse` aplicam o mesmo filtro. Porta pública: `factories/assets/api.py` (só imports) — outras factories não importam módulos internos de assets por ela.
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
- **Schema v2 em inglês** (`core/asset_schema.py` — mora no core para o core normalizar sem importar factories; schemas `assets/2`, `image-meta/2`, `video-meta/2`, `episode-assets/2`).
  Manifesto global: `{schema, updated, items{sha1: {id, type, path, name, ext, bytes, mtime_ns, s3_key, tags, license, ai_generated, source, notes, added, missing, duration_s, width, height}}}`
  com `type` = image|sfx|music|gif e `license` = own|free|licensed|campaign|unknown|third-party. Arquivos v1 (chaves em português) ainda são lidos — a carga
  normaliza para v2; quem grava usa sempre v2 (`assets-scan` regrava o manifesto global em v2, `assets-migrate-schema --apply` reescreve os sidecars das imagens).
  Valor desconhecido **bloqueia** o uso no clipe (`assets-check`): a campanha proíbe vídeo gerado por IA.
  A checagem automática de logo foi removida (2026-12-11); a regra editorial de logo continua em `documentos/REGRAS.md`.
  Para músicas, anotar a origem em `source` (as plataformas podem silenciar faixa com copyright).
- **Manifesto visual por imagem** (`<arquivo>.meta.json` ao lado do arquivo, viaja junto para o S3): `assets-fetch` baixa do Wikimedia Commons só domínio público/CC0
  e já grava `source` (site/page/title/license/author/description/date), `file` (width/height/aspect) e `defaults`; depois a imagem é LIDA uma vez pelo modelo de visão
  (`clippia assets-describe`, prompt `app/prompts/asset_describe_v2.md`, modelo VL NVIDIA do catálogo; cache por sha1 da imagem em `.clippia/llm` — re-rodar não gasta requisição;
  falha individual não bloqueia o lote) e o bloco `visual` é gravado em v2, tudo em inglês: description, how_to_use, do_not_use, pairs_with, hook_lines, objects, tags,
  scene, framing, people + people_count, focus x/y, text_in_image, energy, tone, color, sensitive, read_by (modelo + data), **domains** (enum, principal primeiro) e **not_for**. O `download-asset` faz o mesmo
  automaticamente na folha de quadros do B-roll (`--no-describe` desliga; falha = aviso, sidecar segue com visual vazio e `ai_generated` null pra revisão humana).
  O `assets-scan` copia dele o license e as tags; `assets-check` lista as imagens sem manifesto visual. `assets-find knockout victory` ranqueia por palavra-chave
  (zero tokens, campos em inglês) e só devolve imagem liberada (license/ai_generated) e não sensitive. No `split`, o clip.json pode
  trazer `{"pick": {"folder": "imagens/pessoas/mike-tyson", "q": ["knockout","ring"]}, "say": "mike tyson"}`: o motor escolhe a foto, sem repetir, e usa o `focus` dela no recorte.
- **S3 (futuro, não implementado):** `s3_key = <tipo>/<sha1[:2]>/<sha1><ext>` já é derivada, mais `manifesto.json` no prefixo.
  Sincronizar = subir o que falta por chave e baixar o que falta localmente; nada precisa ser renomeado. Credenciais em variável de
  ambiente global (ver `~/.claude/CLAUDE.md`), nunca no projeto.

## Reorganização de pastas das campanhas (EXECUTADA em 2026-12-04 — nova raiz configurável em vigor; legado intacto)

**Em vigor (2026-12-04):** a raiz das saídas saiu do código e passou a morar em `settings/*.yaml` — fonte única, sem flag de CLI.
- `settings/paths.yaml`: `roots.saida = C:/Users/mathe/Videos/Cortes` (destino), `roots.legado = content` (campanhas antigas, **só leitura**); pastas visíveis `bruto/`, `cortes/`, `transcricao/`, `documentos/`, `assets/`; estado interno escondido em `.clippia/` com `runs/`, `avaliacao/`, `cameras/`, `identidade/`, `cache/`.
- `settings/naming.yaml`: `raw.mp4` = download, `edited.mp4` = exportado; clipes `C##` com metadados em `_fontes/`; documentos `REGRAS.md` e `fontes.yaml`.
- `settings/campaigns.yaml`: apelidos de `--campaign` (`fortnite-creative`, `shannon-briggs`, `financial-audit`, `puffco`, `sledgehammer`, `inside-deal`).
- **Layout da campanha (2026-12-11):** `<raiz>/<tipo>/<influenciador>/<campanha>/` (`podcast/inside-deal/ryan-serhant`). O nível `campanhas/` das campanhas antigas não é mais criado; `Campaign.find` continua aceitando o caminho antigo e a pasta pode ser movida (as propriedades têm fallback).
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
`motion/catalog_ai/<tipo>.json` é DADO (name, version, dur_s, area full|overlay, bg, params text|int|enum|color, html/css/js com `{{param}}`/`{{ID}}`/`{{T0}}`/`{{DUR}}`/`{{C_*}}`, cues de som, textos_de_tela, fixture `proof`); `interludes.py` soma ao CATALOG sem executar código de modelo. `ai_templates.lint/probe_js` validam (tokens proibidos, tags, fontes, zonas da marca d'água e da legenda, sonda node:vm do JS) e `ai_proof.prove` renderiza stills + `hyperframes check` (`interlude-proof --file`). O agente `swarm/agentes/interlude_designer.py` foi REMOVIDO (2026-12-10): o contrato `interlude-template/1` e `catalog_ai/` continuam como dado/lint, sem agente de IA que os gere; histórico em `docs/planejamento/05_interludios/interludios-swarm-C24.md`.

## Fases narrativas (`phases`)
`core/phases.py`: `hook -> setup -> tension -> [twist] -> payoff` (`twist` opcional, no máximo 1, entre tension e payoff). `ROLES` de `contracts.py` vem daqui.
`clip.json` aceita `phases: [{role, start, end}]` em segundos do clipe FINAL (chave opcional; clip/1 continua válido). Clipes montados de `parts` (CLI `clip --run` e rascunho do creator) a recebem sozinhos via `resolve.phases_for_parts`; clipes manuais declaram à mão.
O pré-voo (`preflight.narrative_findings`) dá ERRO `final_incompleto`, `fases_invalidas`, `contexto_antes_do_gancho` (hook > 4,1 s) e AVISO `sem_fases`, `sem_cold_open`. Checagens ainda não feitas: `sem_tensao_inicial`, `hook_nao_cumprido`, `titulo_infiel`.

## IA - SEO da postagem: `creator_v3` e `swarm post` (2026-12-01)
- **`creator_v3`** (`prompts/creator_v3.md`; v1/v2 em `prompts/_archive/`, a carga pega a maior versão): o pacote ganha campos de busca: `titles` (3, <= 100, palavra-chave principal no começo), `caption_short` (<= 150 + hashtags), `youtube_description` (300-2000 caracteres, alvo 800-1800; os ~150 primeiros carregam as keywords e a promessa; 2-3 parágrafos, linha `Topics:`, crédito da fonte), `keywords` (12-25) e `hashtags` (3-5). A mensagem do usuário ganha o bloco **CAMPANHA** (`creator.campaign_brief`: perfil, `hashtags_base`, `seo_foco`, `episodio_url` de `campanha.json`); cada campanha é independente.
- **Validação por código** (`agentes/seo.py`, sem LLM): legenda e descrição só ASCII/emoji (legenda), sem IA/japonês (marca só vale em texto de TELA: título, hook, cartões; descrição e legenda podem citar nomes reais); hashtags da campanha primeiro e hashtag de outra campanha descartada; descrição só pode ter a URL do `episodio_url` (o código acrescenta `Full episode: <URL>` e as hashtags no fim) e reprova keyword stuffing (frase de 2+ palavras > 3x); **keywords filtradas por evidência**: pelo menos metade dos tokens (sem stopwords, plural normalizado) no roteiro tocado, na ficha da história que cobre o clipe, nas entidades do `episode_map` (pessoa só empresta papel/notas se o nome aparece no trecho; capítulos que cobrem o clipe) ou nos termos de formato/`seo_foco`/perfil da campanha; o resto vai para `descartes` com o motivo; sem repetição, <= 25 termos e <= 500 caracteres no campo de tags do YouTube. Avisos (não bloqueiam): descrição < 800, < 12 keywords, sem `Topics:`, primeiros 150 sem keyword.
- **clip.json (rascunho)** passa a levar `description_yt`, `caption_short`, `keywords`, `hashtags` (além de `title`, `tags`, `cta_question`). `post.make_md` imprime, TUDO em blocos de código, título (+ opções), legenda curta, descrição do YouTube, tags do YouTube (<= 500) e hashtags; TikTok/Reels usam a legenda curta e `hashtags` do clipe; hashtags fixas vêm de `CampaignPolicy.hashtags_base` e `post.base_tags` da receita atual. Clipe antigo (sem os campos) gera o `.md` como antes.
- **`swarm post --campaign C --clip C## [--spec clip-i] [--regen] [--session-limit 30]`** (`swarm/postpack.py`): só o pacote de postagem de um clipe existente (sem render): `creator_v2` em MODO SÓ POSTAGEM, 1 requisição (+1 de reparo se título/legenda/descrição reprovarem no código). Escreve `cortes/C##/_fontes/<clip>.post.json` (pacote, descartes, avisos; cache: sem `--regen` = 0 requisição) e `cortes/C##/<receita>.post.md` ao lado do MP4 (nunca sobrescreve MP4 nem o `.md` do render); se o clipe é `clip-ai-draft.json`, acrescenta os campos SEO a ele. `campanha.json` ganhou `episodio_url` e `seo_foco`.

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
- **Trava de B-roll no pré-voo** (receita com `broll.enabled`, ex.: `simple/plus`; `preflight.broll_findings`): ERRO `broll_obrigatorio` (0), `broll_lacuna` (> `broll.cada_s` sem B-roll, do 0 s ao fim: 15 s por padrão; **5 s de fala em `simple-plus`**, contados do fim de um B-roll ao início do próximo), `broll_longo` (> 2 s; `resolve_extras` repete o teto e arredonda `start`/`end` ao quadro), `broll_no_gancho`, `broll_na_emenda`, `broll_receita_sem_suporte` (B-roll no spec de receita sem `broll`); ERRO `broll_pendente` (linha `pendente`, ou `ok` sem arquivo, no `_fontes/<v>/broll.md`) e `broll_plano_invalido` (`broll.md` ilegível, com o nº da linha); AVISO `broll_proximo` (< 6 s início a início) e `broll_desalinhado` (item com `t_palavra`: entrar 0,05-0,35 s antes). Só `--ignore-broll` libera essas travas (`--ignore-preflight` não). A mensagem lista os slots de `edit/broll_slots.py` (pessoas citadas do registro + léxico de eventos `broll_lexico.json`, fora do gancho/emendas, entrada 0,2 s antes da palavra) e instrui a IA: `download-asset` -> ler `_manifest/<arquivo>.frames.jpg` (nome da pasta em `settings/naming.yaml` -> `clipes.manifesto`; `assets/` só com vídeos; sidecar `.meta.json` na mesma pasta, e o formato antigo ao lado do vídeo ainda é lido) e preencher o sidecar -> `broll` no clip.json -> pré-voo. Fonte (`broll_source_findings`): ERRO `broll_ausente`/`broll_ia` (logo de terceiros no B-roll deixou de ser checado, decisão do usuário em 2026-12-07); AVISO `broll_sem_manifesto`/`broll_nao_revisado`/`broll_sensivel`. `broll[].file` simples = `cortes/C##/assets/<nome>`. Entrada suave: `broll.in_curve/blur_sigma/settle_scale/settle_s/alpha_in_s`. PRD: `docs/prds/broll-momentos-prd.md`.
- **Pré-voo:** corte estendido (≥4 trechos e ≥40 s) sem `phases` = ERRO `fases_obrigatorias`; `sem_janela_camera` = AVISO. `--preflight-only` sai com exit 0 mesmo com ERRO: ler `preflight.md`, não o código de saída.
- **Câmera em receita com tracking (ex.: `dark-motivation`):** o crop segue o rosto (`factories/vision/track.py`), mas bloco com 2+ rostos comparáveis (`multirosto="camera"`) ou sem rosto **não** segue rosto: usa a janela `spec.cameras` (`[de, ate, cx]` em segundos da origem) que cobrir o bloco, senão `framing.default_cx`. Janela presente muda a fonte para "da câmera" e o bloco não conta no gate `tracking_sem_rosto` do render — ou seja: wide two-shot de podcast pede janela explícita com o cx de quem fala naquele plano (medido no frame da fonte), não `overrides.tracking_sem_rosto_ok` (que só libera o crop central cego). O pré-voo não roda tracking: `sem_janela_camera` é AVISO por trecho sem cobertura de janela; a prova é frame do MP4 final.
- **Tempo morto (`dead_air`) e duração-alvo:** ver a seção de emendas acima. A decisão operacional de 2026-12-13 para o lote `sean-omalley` (registrada no `documentos/REGRAS.md` da campanha) é clipe de **≤25 s** (mirar ≤24,5 s): vale como alvo de montagem do lote — via `cut_rules`/`overrides` no spec — e não muda a banda global de seleção (25–60 s).
- **Duração do clipe:** janela de seleção 25-60 s (`core/contracts.py::DUR_MIN/DUR_MAX`; por padrão o topo da banda, 60 s, tem prioridade). A **banda é por campanha**: `core/campaign_cfg.banda_dur(c)` devolve `(min, max, alvo)` a partir de `dur_min`/`dur_max`/`dur_alvo` em `<campanha>/campanha.json` (sem essas chaves, vale o contrato global 25-60/alvo 60). A meta `dur_s` 20-45 s de `docs/planejamento/03_estilo/metas.json` é de estilo do `clip-score` e só gera aviso. Risco: `factories/moments/mining.py` usa `DUR_MIN = 22.0` como fallback próprio (com a banda da campanha, usa a dela; ver `docs/prds/icm-economia-tokens-prd.md` §9).
- **Legado `content/`:** local e gitignored, **somente leitura**, mantido para não quebrar trabalho existente; `Campaign.find` ainda varre essa raiz por sufixo (layout antigo com `raw/` e `cuts/`). Não escrever nada lá. `assets/` e `referencias/` continuam no projeto.
- **Transcrição e velocidade:** sem atempo **na transcrição** (uma passada a 1,0x com palavras); no render, acelerar é escolha da receita (`speed`: `setpts`+`atempo` no fim do grafo).
- **Editores:** pivô é JSON próprio (EDL/CSV não são pivô); LosslessCut é o primeiro editor; CapCut só por último e com versão congelada.
- **Regras comuns de receita (movidas do `AGENTS.md` raiz):** `clip-score` depois do render; todas normalizam para -14 LUFS; Lab não posta sem avaliação da Reach; famoso nomeado pela primeira vez ganha foto na tela; sem marca escrita na tela (`docs/planejamento/03_estilo/marcas_bloqueadas.json`).
