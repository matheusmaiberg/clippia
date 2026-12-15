> Fonte original: `app/ARCHITECTURE.md` (seções "IA - passo 1: provedor, cliente e cache (provedor padrão NVIDIA direto; 2026-12-10)"), movido em 2026-12-14 na Trilha B do PRD `docs/prds/scraper-campanhas/prd.md` (ver `../00_contexto/mapa-arquitetura.md`). Lar canônico a partir daqui; o monolito guarda só ponteiros.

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
