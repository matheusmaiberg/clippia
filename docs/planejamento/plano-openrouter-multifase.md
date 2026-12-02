# Plano: swarm de factories de ANÁLISE com modelos gratuitos do OpenRouter (multifase, em camadas)

Planejador: Opus (só leitura + este arquivo + `openrouter-routing.draft.json`). Executor: Sonnet. Data: 2026-11-30.
Pedido do usuário: ".env para colar a chave do OpenRouter; múltiplas fases; camadas de análise; o máximo dos modelos free especialistas;
várias factories separadas (swarm de agentes/fases/camadas); prompts centralizados num lugar só. Ele planeja, você implementa."

Legenda: **[E]** = evidência (URL ou arquivo lido nesta sessão). **[H]** = hipótese (o executor confirma na fatia indicada).
O executor NÃO redecide: onde houver escolha, ela já está feita aqui. Se um fato [H] se mostrar falso, ele segue a regra de contingência escrita ao lado.

---

## Sumário
0. Resumo em 15 linhas
1. Fatos verificados (OpenRouter) e hipóteses
2. Modelos gratuitos encontrados hoje e especialidade de cada um
3. Princípios e restrições (regra 11, IDs, validação, cache, privacidade)
4. Arquitetura: swarm de factories em camadas
5. Prompts centralizados (`app/prompts/` + `prompt_store`)
6. Roteador de modelos (`routing/1`) e benchmark interno
7. Cliente OpenRouter (`app/factories/llm/`)
8. Orquestrador do swarm (grafo, debate, votação, portões, retomada, orçamento)
9. Orçamento de chamadas (por fase, por clipe, por dia)
10. Texto dos prompts e esquemas de saída
11. Fatias de implementação (12)
12. Riscos e perguntas que só o usuário decide

---

## 0. Resumo em 15 linhas
1. **LLM só analisa e planeja** (texto/visão de ENTRADA, texto de SAÍDA). Nada gerado por modelo vira imagem, vídeo, voz ou música no clipe (regra 11). Modelos com saída de áudio/imagem (Lyria) são banidos pelo roteador.
2. **Swarm = 17 factories** em `app/factories/agents/<nome>/` (cada uma com `factory.json` no contrato `factory/1`, validador determinístico e tarefa de roteamento), em **5 camadas**: análise, criação, revisão, aprendizado, infra. 4 delas são **só código** (fusão, aprendizado, montagem do roteiro, contact sheet).
3. **Prompts num lugar só:** `app/prompts/<factory>.<tarefa>.v<N>.md` + `_fragments/` + `_schemas/` + `index.json`; `prompt_store.load(id, **vars)` é o único caminho; teste reprova prompt inline.
4. **Roteamento por capacidade**, nunca por id fixo no código: `llm-models-refresh` lê o catálogo público, filtra grátis, deriva especialidades; `routing.json` (overrides) + `models_bench/<data>.json` (calibração) ordenam os candidatos por tarefa.
5. **Fases:** F0 ingest (código, existe) → F1 mapa do episódio → F2 descoberta em ensemble de 3 modelos + fusão por voto + juiz de gosto → F3 crítico frio com debate (proponente x crítico, 2 rodadas) → **G1 humano escolhe** → F4 criação (hook, título, cartões/fotos) → F5 revisão (espectador frio no `preflight.md`, regras 2ª camada, storyboard, juiz de título) → **G2 humano aprova** → F6 render (código, existe) → F7 QA (clip-score código + visão opcional) → **G3 publicar** → F8 aprendizado.
6. **Toda saída de LLM** passa por: JSON schema (`jsonschema` já instalado [E: pip list]) → validador da factory (reusa `contracts`, `llm.ingest`, `cards.validate_items`, `compliance`, `preflight`) → só então vira artefato. ERRO = tenta o próximo modelo ou reparo; nunca "passa assim mesmo".
7. **Cache em disco** por sha1(prompt renderizado + modelo + parâmetros + esquema); cache hit = 0 requisição. Tudo retomável.
8. **Limite real** [E]: modelos `:free` = **20 req/min; 50 req/dia** com < US$10 comprados; **1000 req/dia** com >= US$10. Um episódio custa ~17 chamadas; um clipe ~8–11; o benchmark 33.
9. Com 50/dia: 1 episódio + 3 clipes por dia, OU 1 dia só de benchmark. Recomendação: **o usuário decide comprar US$10** (seção 12).
10. **Cliente sem dependência nova:** `urllib.request` (stdlib), transporte injetável (testes 100% mockados), chave de `os.environ` ou `.env` (parser próprio), nunca impressa; payload passa por um redator que BLOQUEIA envio com chave, caminho pessoal ou e-mail.
11. **Benchmark interno** com o gabarito humano existente (17 notas cegas válidas, 7 roteiros com veredito conhecido incl. C22 e C14, 6 títulos/textos de regra) em 33 chamadas.
12. **Portões humanos** nunca são automatizados: G1 (momento), G2 (roteiro + textos = PASSA do `/clip-preflight`), G3 (publicar).
13. **O que é medido continua código:** cortes, snap, loudness, clip-score, logo por caixa, duração. LLM só onde há julgamento.
14. **Fatia 1 já prova o fio inteiro** (chave → `llm-ping` → 1 tarefa real `taste_judge` → cache → 2ª execução com 0 requisições), com testes mockados.
15. 12 fatias; só as fatias 1, 4, 5, 6, 7, 9, 10, 11 tocam a rede; a 5 (benchmark) consome um dia inteiro do nível de 50.

---

## 1. Fatos verificados (OpenRouter) e hipóteses

| # | Fato | Fonte |
|---|---|---|
| F1 | `GET https://openrouter.ai/api/v1/models` é público (sem chave). Em 2026-11-30 devolveu **469 modelos**; **13 com `pricing.prompt = pricing.completion = "0"`** (10 com sufixo `:free`, mais `openrouter/free` e 2 Lyria). Campos usados: `id, context_length, architecture.input_modalities/output_modalities, supported_parameters, top_provider.max_completion_tokens, reasoning.mandatory, description, hugging_face_id, created`. | [E] baixado nesta sessão (912 KB, curl) |
| F2 | `GET /api/v1/models/<id>/endpoints` é público e traz por provedor: `uptime_last_30m/5m/1d`, `max_prompt_tokens`, `supported_parameters`, `status`. | [E] `https://openrouter.ai/api/v1/models/nvidia/nemotron-3.5-super-vl:free/endpoints` (uptime 1d = 98,8%) |
| F3 | Limites `:free`: **< US$10 comprados (total histórico): 20 req/min e 50 req/dia; >= US$10: 20 req/min e 1000 req/dia.** Saldo negativo pode gerar erro até em modelo grátis. Cloudflare bloqueia uso muito acima do razoável. | [E] https://openrouter.ai/docs/api-reference/limits |
| F4 | `GET /api/v1/key` (com chave) devolve `limit, usage, is_free_tier, limit_remaining, free_model_daily_requests` (e `rate_limit` legado). Serve de `llm-ping` sem gastar geração. | [E] https://openrouter.ai/docs/api-reference/api-keys/get-current-key |
| F5 | Erro = `{"error": {"code", "message", "metadata"?}}`, status HTTP = `code`. 400 parâmetro, 401 chave, **402 crédito** (`metadata.limit_source` = `openrouter_in_flight_budget` → esperar `Retry-After`; `openrouter_credits`; `openrouter_key_limit`), 403 moderação/guardrail, 408 timeout, **429 rate limit**, 502 modelo caiu/resposta inválida, 503 nenhum provedor atende. Erro de provedor traz `metadata.error_type` (`rate_limit_exceeded`, `provider_unavailable`...) e `provider_code`. | [E] https://openrouter.ai/docs/api-reference/errors e /limits |
| F6 | `response_format: {"type":"json_schema","json_schema":{"name","strict":true,"schema"}}`; suporte varia por modelo e por provedor; recomenda `provider.require_parameters: true`. | [E] https://openrouter.ai/docs/features/structured-outputs |
| F7 | Cabeçalhos opcionais `HTTP-Referer` e `X-OpenRouter-Title` (ou `X-Title`). Resposta traz `usage` (tokens pelo tokenizador nativo) e `id` (consultável em `/api/v1/generation?id=`). | [E] https://openrouter.ai/docs/api-reference/overview |
| F8 | `provider`: `data_collection` ("allow" padrão / "deny"), `zdr`, `require_parameters`, `allow_fallbacks`, `order`, `sort`; parâmetro `models` (lista de fallback). Aviso: grátis pode ficar indisponível com `data_collection: deny`. | [E] https://openrouter.ai/docs/features/provider-routing |
| F9 | Privacidade: a conta tem chaves separadas "Enable free endpoints that may train on inputs" / "...may publish prompts"; parte dos provedores grátis pode treinar com os prompts. A descrição do `liquid/lfm-3-1.7b:free` diz "Prompts and outputs may be retained and used...". | [E] busca: https://openrouter.ai/docs/guides/privacy/logging , https://openrouter.ai/docs/guides/privacy/data-collection ; [E] campo `description` do catálogo |
| F10 | `openrouter/free` = roteador que escolhe modelo grátis **aleatoriamente** entre os disponíveis ("smartly filters"...). | [E] campo `description` do catálogo; a página https://openrouter.ai/openrouter/free não detalha o filtro |

| # | Hipótese | Como o executor confirma | Contingência se falsa |
|---|---|---|---|
| H1 | Requisição que falha (429/5xx) **também conta** no limite diário. | Fatia 1: comparar `free_model_daily_requests`/`usage` do `GET /key` antes e depois. | Se não conta: ledger passa a contar só 200, retry fica mais barato. |
| H2 | O 429 do limite DIÁRIO é distinguível do por-minuto (mensagem com "per-day"/"daily" ou `X-RateLimit-Remaining: 0` com reset > 1 h). | Fatia 1 só se acontecer; senão log. | Tratar 3 x 429 seguidos com backoff de 60 s como `budget_daily` (para tudo, retoma depois). |
| H3 | O dia do limite vira à 00:00 UTC. | Ver `X-RateLimit-Reset` na 1ª resposta 429. | Ledger usa a data do reset informado. |
| H4 | A resposta traz `model` = modelo de fato usado (importa para `openrouter/free`). | Fatia 1 (ping). | Se não traz: `openrouter/free` só para `ping`. |
| H5 | `reasoning: {"effort": "low|medium|high", "exclude": true}` é aceito pelos modelos com `reasoning` em `supported_parameters`; `reasoning.mandatory=true` (lfm-3) gasta tokens de raciocínio mesmo sem pedir. | Fatia 4, 1 chamada mockada + 1 real. | Enviar só `max_tokens` maior e ignorar `reasoning`. |
| H6 | Modelos com `response_format` mas sem `structured_outputs` (gemma, flint) aceitam `{"type":"json_object"}`. | Fatia 4. | Mandar sem `response_format` e confiar em parse + reparo. |
| H7 | Português nas instruções rende igual a inglês nos modelos grátis. | Fatia 5 (bench A/B do `taste_judge` PT x EN = +2 chamadas, só com 1000/dia). | Trocar o idioma dos prompts (sobe versão), saídas continuam iguais. |

---

## 2. Modelos gratuitos encontrados hoje (2026-11-30) e especialidade

Fonte: catálogo público [E F1]. "RF" = `response_format`; "SO" = `structured_outputs`; "Rs" = `reasoning`. A especialidade é **dedução** do nome/descrição/parâmetros [H] até o benchmark.

| id | contexto | entrada → saída | RF / SO / Rs | máx. saída | especialidade (tags do roteador) |
|---|---|---|---|---|---|
| `baidu/ernie-5.5-flash-preview:free` | 1 024 000 | texto → texto | sim / sim / sim | 921 600 | generalista forte (280B total), contexto longo, **JSON schema** |
| `nvidia/nemotron-3-ultra-550b-a55b:free` | 1 000 000 | texto → texto | não / não / sim | 65 536 | **raciocínio profundo** (55B ativos), contexto longo; sem JSON nativo |
| `nvidia/nemotron-3.5-super-vl:free` | 1 000 000 | texto, imagem, vídeo → texto | sim / sim / sim | 131 072 | **visão** + JSON schema + contexto longo (12B ativos) |
| `google/gemma-4-31b-it:free` | 262 144 | texto, imagem, vídeo → texto | sim / não / sim | 32 768 | multilíngue, **inglês criativo**, visão (denso 31B) |
| `google/gemma-4-26b-a4b-it:free` | 262 144 | texto, imagem, vídeo → texto | sim / não / sim | 32 768 | **rápido** (3,8B ativos), visão |
| `nvidia/nemotron-3.5-lightning:free` | 1 000 000 | texto → texto | não / não / sim | 65 536 | **rápido / lote** (3B ativos) |
| `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` | 256 000 | texto, **áudio**, imagem, vídeo → texto | não / não / sim | 65 536 | percepção (omni); reserva de visão |
| `particle-ai/particle-1:free` | 1 048 576 | texto, imagem → texto | sim / sim / sim | 943 718 | código/agente (base DeepSeek V4.1 Flash), **JSON**, reparo |
| `recursive/flint-v1.0:free` | 262 144 | texto → texto | sim / não / sim | 235 929 | código, rápido (2,5B ativos); reparo de JSON |
| `liquid/lfm-3-1.7b:free` | 262 144 | texto → texto | sim / sim / sim (obrigatório) | 8 192 | minúsculo (1,7B): só ping/reparo trivial; **declara retenção de prompts** |
| `openrouter/free` | 200 000 | texto, imagem → texto | sim / sim / sim | — | roteador aleatório: só `ping` e último recurso de `json_repair` |
| ~~`google/lyria-3-clip-preview`~~, ~~`google/lyria-3-pro-preview`~~ | — | texto, imagem → texto, **áudio** | — | — | **BANIDOS**: geram música (regra 11) e a descrição cobra por clipe |

**Contagem por especialidade (11 utilizáveis):** raciocínio profundo 1 (+2 generalistas com raciocínio); contexto longo >= 1M 6; JSON schema estrito 5; visão 5 (super-vl, gemma 31b, gemma 26b, nano-omni, particle-1); rápido/lote 4; inglês criativo/multilíngue 2; código/reparo 2; roteador 1. **Vendedores distintos:** nvidia (4), google (2), baidu, particle-ai, recursive, liquid, openrouter → o ensemble de 3 consegue 3 vendedores diferentes (nvidia + baidu + google).

Isso muda toda semana: o código nunca cita esses ids; eles moram em `app/config/routing.generated.json` (gerado) e `app/config/routing.json` (overrides editáveis). O rascunho está em `docs/planejamento/openrouter-routing.draft.json`.

---

## 3. Princípios e restrições

1. **Regra 11 (só análise).** Saída de modelo = texto de plano (IDs, rótulos, textos curtos de tela em inglês escritos pelo modelo, notas). Textos de tela escritos por LLM são **tipografia desenhada pelo motor**, igual hoje com `hook`/`overlay` [E: ARCHITECTURE "O que ainda custa tokens: ... o texto do hook e o título"]. Proibido: pedir ou aceitar imagem, voz, música, vídeo. O roteador recusa qualquer modelo cuja `output_modalities` != `["text"]`. O prompt carrega o fragmento `regra11@1`. `compliance.text_findings` continua barrando AI/IA/generated/claude/gpt em texto de tela [E: compliance.py].
2. **IDs, nunca segundos.** Toda resposta referencia `uNNNN` (unidades) ou índices de item; o código calcula tempo [E: contracts.py]. Validadores rejeitam número com "s"/":" em campo de ID. Exceção única: `vision_check` cita o `t` dos quadros que **o código** enviou (eco, não invenção).
3. **Validação determinística em 3 camadas:** (a) `json.loads` tolerante + `jsonschema` do `_schemas/` (b) validador da factory (contratos existentes) (c) achados do pré-voo quando há `clip.json`. LLM **acrescenta** achados; nunca remove um achado de código.
4. **Cache e retomada:** chave sha1; hit = 0 requisição; artefatos com escrita atômica (`core/atomicio`) [E].
5. **Código continua código:** snap, padding, loudness, clip-score, caixas de logo, duração, fotos automáticas do split, `say` âncora → tempo.
6. **Segurança de dados (o que pode sair da máquina):**
   - PODE: transcrição do episódio (podcast público), IDs, textos do clip.json, notas do usuário (rotulos) sem data/hora, títulos publicados.
   - SÓ COM `--allow-vision` E `OPENROUTER_ALLOW_VISION=1` no `.env`: 1 contact sheet JPEG por clipe, 6 quadros de 270x480, qualidade 70, sem metadados (EXIF removido pelo ffmpeg `-map_metadata -1`).
   - NUNCA: a chave, caminhos (`C:\Users\...`), nome de usuário do Windows, e-mail, conteúdo de `.env`, `raw/`, áudio, vídeo inteiro, frames sem a flag. O redator (`llm/redact.py`) **bloqueia o envio** (exceção `PrivacyBlock`) se o corpo casar `sk-or-[A-Za-z0-9-]{10,}`, `[A-Za-z]:\\\\Users\\\\`, `/Users/`, e-mail (`[\w.+-]+@[\w-]+\.[\w.]+`), ou o valor de `USERNAME`.
7. **Português x inglês:** instruções em português (padrão do projeto, igual `moments_v1.md`); campos que vão para a tela/post em **inglês**; campos de análise (`why`, `about`) em português. H7 testa no benchmark.

---

## 4. Arquitetura: swarm de factories em camadas

### 4.1 Pastas (o que é novo)
```
app/
  prompts/                         ÚNICO lugar de prompt (seção 5)
    index.json                     gerado por prompts-check --write-index
    _fragments/<nome>.v<N>.md      regras compartilhadas, incluídas por referência
    _schemas/<nome>.schema.json    JSON Schema de cada saída de LLM
    <factory>.<tarefa>.v<N>.md     um arquivo por prompt versionado
  config/
    routing.json                   overrides editáveis (policy, pin, ban, ordem manual)
    routing.generated.json         gerado por llm-models-refresh (+ ranking do bench)
    pipeline.json                  grafo de fases do swarm (dados, não código)
  factories/
    llm/                           INFRA de LLM (núcleo; não conhece nenhuma factory)
      envfile.py redact.py client.py transport.py cache.py budget.py calllog.py
      catalog.py router.py prompt_store.py jsonfix.py
    swarm/                         ORQUESTRADOR (núcleo; descobre factories por pasta)
      factory.py registry.py context.py runner.py debate.py fusion.py graph.py orchestrator.py status.py gates.py
    agents/                        AS FACTORIES (uma pasta cada; adicionar = criar pasta)
      <nome>/factory.json  <nome>/agent.py
.llm/                              (raiz do projeto; .gitignore) estado de LLM que CUSTA requisição: não apagar
  cache/<k[:2]>/<k>.json  budget/<AAAA-MM-DD>.json  catalog/models-<AAAA-MM-DD>.json  calls.jsonl
```
Por que `agents/` e não direto em `app/factories/<nome>/`: `app/factories/` já é o pacote de dados (`moments`, `eval`, `assets`, `core`...) [E: árvore]; misturar faria o registro confundir pacote de dados com factory. Cada factory continua sendo uma pasta separada com contrato próprio.

### 4.2 Contrato `factory/1` (`agents/<nome>/factory.json`, validado por JSON Schema em `swarm/factory.py`)
```jsonc
{
  "schema": "factory/1",
  "name": "cold_viewer",                 // = nome da pasta; [a-z_]+
  "version": "1",                        // sobe quando muda validador/pós-processo (entra na chave de cache do artefato)
  "layer": "revisao",                    // analise | criacao | revisao | aprendizado | infra
  "kind": "llm",                         // llm | code
  "scope": "candidate",                  // episode | candidate | clip
  "task": "critic_cold_viewer",          // chave em routing (só kind=llm)
  "prompt": {"id": "cold_viewer.critique", "version": 1},   // só kind=llm; resolvido pelo prompt_store
  "model": {"in": ["text"], "min_ctx": 16000, "json": "schema", "reasoning": "high",
            "temperature": 0.2, "max_tokens": 12000, "timeout_s": 180},
  "inputs": {"script": "script_units/1", "episode_map": "episode_map/1?"},   // "?" = opcional
  "output": {"schema": "cold_review/1", "schema_file": "cold_review.schema.json"},
  "batch": {"size": 4},                  // itens por chamada (scope candidate/clip)
  "ensemble": {"n": 2, "diverse_vendors": true, "fuse": "conservative_verdict"},
  "debate": {"with": "moment_fixer", "rounds": 2},          // opcional
  "calls": {"min": 1, "max": 6},         // orçamento por execução do nó
  "entry": "agent"                       // módulo agents/<nome>/agent.py
}
```
Interface Python de `agent.py` (o núcleo só chama estas funções):
```python
# kind = llm
def items(ctx: FactoryContext) -> list[dict]                      # o que avaliar (ex.: top-8 candidatos); cada item tem "key" estável
def build_vars(ctx: FactoryContext, batch: list[dict]) -> dict[str, str]   # variáveis do prompt (MAIÚSCULAS)
def validate(ctx: FactoryContext, batch: list[dict], data: dict) -> list[Finding]   # ERRO => rejeita a resposta
def fuse(ctx: FactoryContext, results: list[ModelOutput]) -> dict  # junta ensemble/lotes -> artefato do contrato "output"
# kind = code
def run(ctx: FactoryContext) -> dict
```
`Finding = {"nivel": "ERRO"|"AVISO", "codigo": str, "msg": str, "ref": str|None}` (mesmo formato do pré-voo [E: preflight.py]).
`FactoryContext` (swarm/context.py): `campaign: Campaign`, `idx: UnitIndex`, `run_dir: Path`, `node_dir: Path`, `inputs: dict[str, dict]` (artefatos das dependências), `params: dict`, `llm: LLMRunner` (só para kind=llm), `log`.

**Adicionar uma factory sem mexer no núcleo:** (1) criar `app/factories/agents/<nome>/factory.json` + `agent.py`; (2) criar `app/prompts/<nome>.<tarefa>.v1.md` e o esquema em `_schemas/`; (3) rodar `app/run.py prompts-check --write-index` e `app/run.py factories-list` (o registro acha a pasta, valida o `factory.json`, confere que o prompt e o esquema existem); (4) opcional: acrescentar um nó em `app/config/pipeline.json`; sem nó, roda avulsa com `app/run.py factory-run <nome> --run <id>`. O roteador cria a tarefa nova a partir do bloco `model` no próximo `llm-models-refresh` (ou na hora, se ausente do generated).

### 4.3 As 17 factories

| # | factory | camada | kind | escopo | tarefa de roteamento / especialista | saída (contrato) | reusa / valida com |
|---|---|---|---|---|---|---|---|
| 1 | `episode_mapper` | análise | llm | episode | `episode_map` / contexto longo + JSON (ernie) | `episode_map/1` | IDs em `UnitIndex`; `preflight.SPONSOR` / `features.RE_SPONSOR` [E] |
| 2 | `moment_scout` | análise | llm x3 | episode | `moments_discover` / raciocínio profundo, 3 vendedores | `moments/1` por modelo | `llm.ingest` + `contracts.validate_moment` [E] |
| 3 | `moment_fuser` | análise | **code** | episode | — | `moments/1` (method `swarm`) | fusão por voto (4.5) |
| 4 | `taste_judge` | análise | llm | episode | `taste_judge` / raciocínio médio | `taste_grades/1` | itens completos, nota 0–2 |
| 5 | `script_builder` | análise | **code** | candidate | — | `script_units/1` (roteiro em ordem de reprodução por unidade) | `contracts.part_indices`, `parts_duration` [E] |
| 6 | `cold_viewer` | revisão | llm x2 | candidate e clip | `critic_cold_viewer` / raciocínio profundo, vendedor != do scout vencedor | `cold_review/1` | IDs dentro do tocado; regra "duvidou = AJUSTAR" |
| 7 | `moment_fixer` | análise | llm | candidate | `moment_fixer` / raciocínio + JSON | momento `moments/1` revisado | `validate_moment`, mesma história |
| 8 | `hook_writer` | criação | llm | clip | `hook_writer` / inglês criativo | `hook_overlay/1` (3 variantes) | `llm._clean_overlay`, `compliance`, `scorecard.hook_features` [E] |
| 9 | `title_copywriter` | criação | llm | clip | `title_writer` / inglês criativo | `title_pack/1` (6 títulos + descrição + CTA) | `compliance.text_findings`, `cta_errors`, números presentes na fala |
| 10 | `cards_planner` | criação | llm | clip | `cards_planner` / JSON | `split_cards/1` | `cards.validate_items`, `say` literal, `quote_ok` [E] |
| 11 | `broll_scout` | criação | llm | clip | `broll_scout` / rápido | `broll_picks/1` → `split_images[].pick` | manifesto de assets, `assets-find` [E] |
| 12 | `visual_planner` | criação | llm | clip | `visual_planner` / JSON longo (LAB, `--lab`) | `visual_plan/1` | `advanced.validate` + `preflight.advanced_findings` [E] |
| 13 | `rules_reviewer` | revisão | llm | clip | `compliance_second_pass` / raciocínio, temp 0 | `rules_review/1` | só ACRESCENTA achados `llm_*` |
| 14 | `storyboard_reviewer` | revisão | llm | clip | `storyboard_review` | `storyboard_review/1` | índices de cartão existentes |
| 15 | `title_judge` | revisão | llm | clip | `title_judge` / modelo != do copywriter | `title_rank/1` | escolha final por código |
| 16 | `vision_check` | revisão | llm (flag) | clip | `vision_check` / visão | `vision_review/1` | `t` = quadros enviados; logos vistos → humano |
| 17 | `outcome_learner` | aprendizado | **code** | campanha | — | `models_bench/1` atualizado + `learn_report.md` | rotulos.jsonl, publicados.csv, julgamento_cego.csv [E] |
| infra | `json_repair` (função do `llm/jsonfix.py`, não nó) e `bench_runner` (comando `llm-bench`) | infra | llm | — | `json_repair` | — | — |

Código que já existe e entra como "nó de código" no grafo (sem virar factory nova): `units` (F0), `clip --spec-only/--preflight-only` (monta clip.json + preflight.md), `render`, `clip-score`.

### 4.4 Grafo de fases (`app/config/pipeline.json`, `pipeline/1`)
```
F0 units/align (código, existe)
 └─► F1 episode_mapper ─┐
                        ├─► F2 moment_scout ×3 (PARALELO: 3 modelos)  ─► moment_fuser (código) ─► taste_judge
                        │                                                                         │
                        └───────────────────────────────────────────────────────────────────────►├─► F3 script_builder (código) ─► cold_viewer ×2 ⇄ moment_fixer (debate ≤ 2 rodadas)
                                                                                                    │
                                                                         G1 HUMANO: escolhe momento(s) + receita (pipeline-approve --gate G1)
                                                                                                    │
 F4 (por clipe, PARALELO): hook_writer ║ title_copywriter ║ (cards_planner | broll_scout | visual_planner[--lab])
   └─► nó de código: clip --spec-only + --preflight-only  (clip.json + preflight.md)
 F5 (PARALELO): cold_viewer[mode=preflight] ×2 ║ rules_reviewer ║ storyboard_reviewer(se cartões/plano) ║ title_judge
                                                                         G2 HUMANO: PASSA (pipeline-approve --gate G2 --clip C##)
 F6 render (código, existe) ─► F7 clip-score (código) ║ vision_check [--allow-vision]
                                                                         G3 HUMANO: publicar (fora do app; registra publicados.csv)
 F8 outcome_learner (código) + llm-bench periódico
```
Formato de nó:
```jsonc
{"schema": "pipeline/1", "version": "1",
 "nodes": [
  {"id": "F1.map",      "factory": "episode_mapper", "deps": ["F0.units"], "phase": "F1"},
  {"id": "F2.scout",    "factory": "moment_scout",   "deps": ["F1.map"], "phase": "F2", "params": {"t_min": 434, "top": 10}},
  {"id": "F2.fuse",     "factory": "moment_fuser",   "deps": ["F2.scout"], "phase": "F2"},
  {"id": "F2.taste",    "factory": "taste_judge",    "deps": ["F2.fuse"], "phase": "F2", "optional": true},
  {"id": "F3.script",   "factory": "script_builder", "deps": ["F2.fuse"], "phase": "F3", "params": {"top_k": 8}},
  {"id": "F3.critic",   "factory": "cold_viewer",    "deps": ["F3.script", "F1.map"], "phase": "F3", "params": {"mode": "candidate"}},
  {"id": "G1",          "gate": "G1", "deps": ["F3.critic", "F2.taste"]},
  {"id": "F4.hook",     "factory": "hook_writer",    "deps": ["G1"], "phase": "F4", "per": "clip"},
  {"id": "F4.title",    "factory": "title_copywriter","deps": ["G1"], "phase": "F4", "per": "clip"},
  {"id": "F4.cards",    "factory": "cards_planner",  "deps": ["G1"], "phase": "F4", "per": "clip", "when": "recipe in [podcasts/split-cards, podcasts/standard-cards]"},
  {"id": "F4.broll",    "factory": "broll_scout",    "deps": ["G1"], "phase": "F4", "per": "clip", "when": "recipe == podcasts/split"},
  {"id": "F4.visual",   "factory": "visual_planner", "deps": ["G1"], "phase": "F4", "per": "clip", "when": "recipe == podcasts/advanced-papel and flag lab"},
  {"id": "F4.spec",     "code": "clip_spec",         "deps": ["F4.hook", "F4.title", "F4.cards?", "F4.broll?", "F4.visual?"], "phase": "F4", "per": "clip"},
  {"id": "F5.cold",     "factory": "cold_viewer",    "deps": ["F4.spec"], "phase": "F5", "per": "clip", "params": {"mode": "preflight"}},
  {"id": "F5.rules",    "factory": "rules_reviewer", "deps": ["F4.spec"], "phase": "F5", "per": "clip"},
  {"id": "F5.story",    "factory": "storyboard_reviewer", "deps": ["F4.spec"], "phase": "F5", "per": "clip", "optional": true, "when": "spec has split_cards or visual_plan"},
  {"id": "F5.tjudge",   "factory": "title_judge",    "deps": ["F4.title"], "phase": "F5", "per": "clip", "optional": true},
  {"id": "G2",          "gate": "G2", "deps": ["F5.cold", "F5.rules", "F5.story?", "F5.tjudge?"], "per": "clip"},
  {"id": "F6.render",   "code": "render",            "deps": ["G2"], "phase": "F6", "per": "clip"},
  {"id": "F7.score",    "code": "clip_score",        "deps": ["F6.render"], "phase": "F7", "per": "clip"},
  {"id": "F7.vision",   "factory": "vision_check",   "deps": ["F6.render"], "phase": "F7", "per": "clip", "optional": true, "when": "flag allow_vision"},
  {"id": "F8.learn",    "factory": "outcome_learner","deps": [], "phase": "F8", "manual": true}
 ],
 "degrade_order": ["F7.vision", "F5.story", "F5.tjudge", "F2.taste", "ensemble:F5.cold->1", "ensemble:F2.scout->2", "debate:F3.critic->1"]
}
```
- **Paralelo** = nós prontos ao mesmo tempo rodam num `ThreadPoolExecutor(max_workers=3)` (rede, não CPU; o princípio 7 [E] vale para ffmpeg/Whisper, que continuam em série). O limitador global garante <= 15 req/min.
- **Sem dependência pesada em paralelo:** nós `code` com ffmpeg (`render`, `clip_score`, contact sheet) rodam em fila única.
- Nó `optional` pode ser pulado pelo orçamento (ordem `degrade_order`). Nó obrigatório nunca é pulado: o pipeline PARA em `budget_wait`.

### 4.5 Debate, votação, quórum, desempate (todos determinísticos, `swarm/debate.py` e `swarm/fusion.py`)
**Fusão do ensemble de descoberta (`moment_fuser`):**
1. Para cada scout válido (depois de `llm.ingest`), cada momento vira `P` = conjunto de índices tocados (`part_indices`) e `S` = intervalo da história (`u_start..u_end`).
2. Dois momentos estão no mesmo cluster se `Jaccard(P_a, P_b) >= 0.40` **ou** a sobreposição de `S` >= 50% do menor. União-busca (transitivo).
3. Pontuação do cluster = Σ membros `w_model × (1 / rank)`; `w_model` = peso do bench na tarefa `moments_discover` (padrão 1,0). `votes` = nº de modelos distintos no cluster.
4. **Quórum:** cluster entra se `votes >= 2`, **ou** `votes == 1` e `rank <= 3` num modelo com `w_model >=` mediana dos pesos. Com só 1 scout válido (orçamento ou falha), quórum = 1 e o relatório marca `quorum_reduzido`.
5. **Representante:** o membro do modelo de maior `w_model`; empate → maior `1/rank`; empate → duração tocada mais perto de 30 s; empate → menor uid inicial.
6. **Desempate entre clusters:** `votes` desc → pontuação desc → nota do `taste_judge` desc (quando houver) → duração mais perto de 30 s → uid inicial.
7. Saída `moments/1` com `method = {"name": "swarm", "version": "1", "executor": "openrouter", "params": {"models": [...], "quorum": ...}}`, e em cada momento `flags = {"votes", "models", "members": ["<modelo>#m003", ...], "taste": n|null, "critic": "PASSA|AJUSTAR|null"}`. Gravado também como `runs/<AAAAMMDD-HHMMSS>_swarm/moments.json` para `blind`, `eval` e `clip --moment m00X --run ..._swarm` funcionarem sem mudança [E: cli.py].

**Debate proponente x crítico (`cold_viewer` ⇄ `moment_fixer`):**
- Rodada 0: `cold_viewer` (2 modelos de vendedores diferentes, nenhum igual ao scout de maior peso que propôs o representante) avalia lotes de 4 roteiros.
- **Fusão de críticos (conservadora):** veredito = `AJUSTAR` se QUALQUER crítico disser AJUSTAR, ou se o código forçar (pronome `ambiguous: true` ou `refers_to` = "desconhecido"; achado ERRO de `preflight.findings` sobre o roteiro por unidades). Correções = união, sem duplicar `(action, uids)`. Regra do projeto: "Duvidou se há ambiguidade? Há." [E: SKILL.md].
- Rodada r (1..2): `moment_fixer` recebe o momento + as correções e devolve `parts` revisadas. Validador: `validate_moment` + nova unidade só dentro de `S ± 40 unidades` + mesma história (`STORY_MAX_S`). Inválido → conta como falha da rodada. Válido → `cold_viewer` reavalia **só esse candidato** (1 chamada, 1 modelo: o que disse AJUSTAR).
- Término: PASSA → `critic: "PASSA"`; 2 rodadas sem PASSA → `critic: "AJUSTAR"` com a lista (o humano vê no G1); 2 validações seguidas inválidas → candidato descartado (`flags.discarded = "fixer_invalido"`).
- Limite do debate por episódio: `calls.max = 6` (3 candidatos x 2 chamadas). Quem entra: os AJUSTAR com maior pontuação de cluster.

**Fusão no F5 (clipe):** `cold_viewer[mode=preflight]` x2 com a mesma regra conservadora; `rules_reviewer` acrescenta achados `llm_regra9`, `llm_honestidade`, `llm_marca_disfarcada`, `llm_giria`; o `title_judge` ordena e o **código** escolhe (4.6).

### 4.6 Portões humanos (o pipeline PARA e grava `gates/G#.md`)
- **G1 (momento):** `runs/<id>/gates/G1.md` lista os candidatos com votos, nota prevista, veredito do crítico e o roteiro por unidades. Comando: `app/run.py pipeline-approve --run <id> --gate G1 --pick m002:podcasts/split-cards,m005:podcasts/split [--id C24,C25]`. Sem `--pick`, nada anda.
- **G2 (roteiro + textos):** `cuts/C##/_fontes/preflight.md` + `runs/<id>/gates/G2-C##.md` (reviews dos críticos, regras 2ª camada, 3 títulos no topo, hook escolhido, CTA). É o PASSA do `/clip-preflight` (a skill continua obrigatória: o executor/agente principal lê o G2 como espectador frio antes de aprovar). Comando: `pipeline-approve --gate G2 --clip C24 [--title 1] [--hook 2] [--ack llm_regra9]`. Achado `llm_*` nível ERRO exige `--ack <codigo>` explícito; ERRO de código bloqueia como hoje.
- **G3 (publicar):** fora do app (checklist do REGRAS.md). F8 lê `publicados.csv`.

---

## 5. Prompts centralizados (`app/prompts/` + `app/factories/llm/prompt_store.py`)

### 5.1 Formato do arquivo
Nome: `<factory>.<tarefa>.v<N>.md` (ex.: `cold_viewer.critique.v1.md`). Cabeçalho JSON entre linhas `---` (JSON e não YAML: sem dependência nova), depois o corpo:
```
---
{"id": "cold_viewer.critique", "version": 1, "factory": "cold_viewer", "task": "critic_cold_viewer",
 "output_schema": "cold_review.schema.json",
 "vars": ["SCRIPTS", "EPISODE_PEOPLE"],
 "includes": ["espectador_frio@1", "regras_campanha@1", "ids_nao_segundos@1", "anti_alucinacao@1", "saida_json@1", "exemplo_c22@1", "exemplo_c14@1"],
 "roles": {"system": "SYSTEM", "user": "USER"},
 "notes": "o que mudou nesta versão"}
---
## SYSTEM
...texto com {{include:regras_campanha@1}} ...
## USER
...texto com {{SCRIPTS}} ...
```
- Variável: `{{NOME}}` (só `[A-Z][A-Z0-9_]*`). Include: `{{include:<fragmento>@<versão>}}` → `_fragments/<fragmento>.v<versão>.md`. A regex só casa esses dois padrões, então chaves de JSON nos exemplos (`}]}`) nunca são confundidas.
- `{{SCHEMA}}` é variável reservada: o store injeta o conteúdo de `output_schema` (compacto) automaticamente.
- Seções `## SYSTEM` e `## USER` viram as mensagens; sem `## SYSTEM`, tudo é `user` (formato legado).

### 5.2 Carregador único
```python
# app/factories/llm/prompt_store.py
PROMPTS_DIR = PROJECT_ROOT / "app" / "prompts"
@dataclass(frozen=True)
class RenderedPrompt:
    id: str; version: int; messages: list[dict]       # [{"role": "system"|"user", "content": str}]
    sha1: str                                         # sha1 do JSON canônico de messages (entra na chave de cache)
    file_sha1: str                                    # sha1 do arquivo-fonte (para o index)
    schema: dict | None; schema_name: str | None
    approx_tokens: int                                # len(texto)/3.6, arredondado
def load(prompt_id: str, version: int | None = None, **vars: str) -> RenderedPrompt   # version None = maior existente
def raw(prompt_id: str, version: int) -> tuple[dict, str]                            # (cabeçalho, corpo) sem renderizar
def build_index() -> dict                                                             # prompts_index/1
def check() -> list[Finding]                                                          # usado pelo prompts-check
class PromptError(ValueError): ...
```
Regras do `load` (todas viram `PromptError`): variável declarada e não passada; variável passada e não declarada; `{{...}}` sobrando depois de renderizar; include inexistente; include recursivo com profundidade > 3; esquema inexistente.

### 5.3 Índice `app/prompts/index.json` (`prompts_index/1`)
```json
{"schema": "prompts_index/1", "generated": "2026-12-01T10:00:00",
 "prompts": {"cold_viewer.critique@1": {"file": "cold_viewer.critique.v1.md", "file_sha1": "…", "factory": "cold_viewer",
             "task": "critic_cold_viewer", "vars": ["SCRIPTS","EPISODE_PEOPLE"], "includes": ["espectador_frio@1", "..."],
             "schema": "cold_review.schema.json", "approx_tokens_static": 1850}},
 "fragments": {"regras_campanha@1": {"file": "_fragments/regras_campanha.v1.md", "file_sha1": "…", "used_by": ["..."]}}}
```

### 5.4 Versionar sem invalidar cache à toa
- A chave de cache usa o **texto renderizado** (`RenderedPrompt.sha1`), não o número da versão. Logo: mudar texto SEMPRE muda a chave (nunca reaproveita resposta velha para prompt novo); não mudar texto nunca invalida.
- Fragmentos também são versionados no nome (`regras_campanha.v1.md`). Mudar um fragmento = criar `v2` e subir os prompts que querem usá-lo. Assim um ajuste de regra não invalida em silêncio o cache de 15 prompts.
- `prompts-check` compara o `file_sha1` do disco com o do `index.json`: arquivo de versão já indexada que mudou de conteúdo = **ERRO** `prompt_editado_sem_versao` (crie `v<N+1>`). Correção de digitação também sobe versão (o custo é só a próxima chamada).

### 5.5 `app/run.py prompts-check [--write-index]`
Lista cada prompt e fragmento com: versão, factory, tarefa, vars, includes resolvidos, esquema, tokens aproximados do texto fixo e de um render de exemplo (variáveis de teste em `app/prompts/_fixtures/<id>.vars.json`), e ERROS: `var_nao_declarada`, `var_sem_uso`, `include_inexistente`, `schema_inexistente`, `prompt_editado_sem_versao`, `factory_sem_pasta`, `tarefa_sem_rota`, `prompt_orfao` (não usado por nenhuma factory; AVISO). Sai com código 1 se houver ERRO. `--write-index` só grava se não houver ERRO.

### 5.6 Teste que reprova prompt inline (`app/tests/test_prompts.py`)
- AST de todo `.py` em `app/factories/agents/`, `app/factories/swarm/`, `app/factories/llm/` e `app/factories/moments/llm.py`: falha se achar constante `str` (fora de docstring) com > 280 caracteres, ou contendo `"Responda apenas"`, `"You are"`, `"Você é"`, `"## SYSTEM"`.
- Falha se algum `.py` fora de `prompt_store.py` abrir arquivo de `app/prompts/` (grep por `"prompts"` + `read_text`/`open`).
- Falha se `app/factories/moments/prompts/` ainda tiver `.md` depois da migração.

### 5.7 Migração dos prompts existentes (sem quebrar `llm-prepare`/`llm-ingest`)
1. ANTES de mexer: gravar `app/tests/golden/moments_v1.rendered.sha1` = `sha1_text(llm.render_prompt(434.0))` (o mesmo `prompt_sha1` que `llm_meta.json` guarda [E: cli.py]).
2. Mover `app/factories/moments/prompts/moments_v1.md` → `app/prompts/moment_scout.discover.v1.md` com cabeçalho `{"id": "moment_scout.discover", "version": 1, "vars": ["T_MIN"], ...}` e corpo idêntico, trocando `{T_MIN}` por `{{T_MIN}}` (1 ocorrência [E: linha 32]). Sem `## SYSTEM` (formato legado = 1 mensagem user).
3. `moments/llm.py`: `PROMPT` sai; `render_prompt(t_min)` vira `return prompt_store.load("moment_scout.discover", 1, T_MIN=f"{t_min:g}").messages[0]["content"]`. `VERSION` continua "2" (o ingest não mudou).
4. Teste: o render novo tem o MESMO sha1 do golden → `llm-prepare` grava o mesmo `prompt.md` e as runs antigas continuam comparáveis.
5. `/clip-preflight`: as 7 perguntas do Passo 2 [E: SKILL.md linhas 37–45] viram o fragmento `_fragments/espectador_frio.v1.md` (texto idêntico). A skill troca a lista pelo texto: "As 7 perguntas estão em `app/prompts/_fragments/espectador_frio.v1.md` (mesma fonte que o crítico automático `cold_viewer` usa). Leia e responda." Assim humano/subagente e o swarm usam a MESMA pergunta.
6. Prompt v2 da descoberta (`moment_scout.discover.v2.md`) = v1 + includes + bloco do mapa do episódio (seção 10.3). O `llm-prepare` manual continua no v1 (`--prompt-version` opcional, padrão 1).

---

## 6. Roteador de modelos (`routing/1`) e benchmark interno

### 6.1 Catálogo (`llm-models-refresh`)
```python
# app/factories/llm/catalog.py
def fetch_models(transport) -> list[dict]                       # GET /models, sem chave
def fetch_endpoints(transport, model_id) -> dict                # GET /models/<id>/endpoints, sem chave
def free_models(models: list[dict]) -> list[dict]               # preço 0 E (id termina em ":free" OU id == "openrouter/free")
def derive(m: dict, endpoints: dict | None) -> dict             # linha do catálogo abaixo
def write_catalog(rows, day) -> Path                            # .llm/catalog/models-<dia>.json  (models_catalog/1)
```
Linha do catálogo: `{id, vendor (prefixo antes da /), ctx, max_out, in: [...], out: [...], rf, so, tools, reasoning, reasoning_mandatory, uptime_1d, tags: [...], banned: bool, ban_reason}`.
Regras de `tags` (puras, testadas): `visao` se "image" em `in`; `audio_entrada` se "audio" em `in`; `json_schema` se `so`; `contexto_longo` se ctx >= 500 000; `raciocinio` se `reasoning`; `raciocinio_profundo` se a descrição casar `frontier-reasoning|deep reasoning` ou `\b\d{2,}B active`; `rapido` se descrição casar `high-throughput|lightning|flash|compact` ou `\b[1-4](\.\d)?B active`; `codigo` se casar `coding|software engineering`; `minusculo` se casar `\b[0-2](\.\d)?B-parameter`; `roteador_aleatorio` se id == `openrouter/free`. `banned` se `out != ["text"]` (regra 11) ou id em `policy.banned_models`.
O refresh também (a) regenera `app/config/routing.generated.json` (tarefas = blocos `model` de todos os `factory.json` + `ping` + `json_repair`); (b) imprime a diferença com o catálogo anterior: modelos que SUMIRAM (e quais tarefas ficaram com < 2 candidatos: AVISO) e NOVOS (entram no fim da lista até o bench). Custo: 1 + 11 GET públicos, 0 do orçamento [H: endpoints públicos não contam no limite de geração].

### 6.2 Escolha de candidatos (`router.py`)
```python
def eligible(task_req: dict, row: dict) -> tuple[bool, str]      # motivo da exclusão
def rank(task: str, routing: dict, generated: dict, bench: dict | None) -> list[str]
def pick(task: str, n: int = 1, *, exclude: set[str] = frozenset(), diverse_vendors: bool = False) -> list[str]
```
Elegível: não banido; grátis (se `only_free`); `in` cobre a modalidade pedida; `ctx >= min_ctx + max_tokens`; `max_out >= max_tokens` (se informado); `json == "schema"` não exige `so` (sem `so` o cliente pede `json_object` ou só prompt + reparo), mas modelos com `so` ganham +0,05 na pontuação; `openrouter/free` só nas tarefas de `router_model_allowed_tasks`.
Ordem (maior primeiro): `score = bench[task][model].score` se existir com `n_calls >= 1`; senão `prior = 0,5 + 0,1 × nº de tags úteis à tarefa` (mapa fixo tarefa→tags úteis em `router.py`: `moments_discover`→raciocinio_profundo, contexto_longo, json_schema; `critic_cold_viewer`→raciocinio_profundo, raciocinio; `episode_map`→contexto_longo, json_schema; `taste_judge`→raciocinio; `hook_writer`/`title_writer`→multilingue, ingles_criativo; `cards_planner`/`visual_planner`→json_schema, raciocinio; `broll_scout`→rapido; `vision_check`→visao, json_schema; `json_repair`→codigo, json_schema; `ping`→minusculo, rapido) − 0,2 se `uptime_1d < 90`. Overrides de `routing.json` mandam: `pin` (fica no topo), `ban` (sai), `order` (lista manual substitui).
`diverse_vendors`: escolhe o melhor de cada vendedor até `n`; só repete vendedor se faltar.
Banimento por bench: modelo com `json_ok_rate < 0,5` ou qualidade abaixo do piso da tarefa (6.4) sai da tarefa (fica no fim, como último recurso, com AVISO).

### 6.3 Política de chamada (por tarefa; padrão no `routing.json`)
- `timeout_s`: 60 (tarefas de clipe), 180 (`moments_discover`, `episode_map`, `critic_cold_viewer` com raciocínio alto).
- Retry no MESMO modelo: até 2 (só `rate` com `Retry-After` <= 60 s, `provider`, `timeout`, `network`); backoff `min(60, 5 × 2^tentativa) + uniform(0, 2)` s.
- Fallback para o PRÓXIMO candidato: depois dos retries, ou na hora em `moderation` (403), `bad_request` (400 com parâmetro não suportado: o cliente tenta 1 vez sem `response_format`/`reasoning` antes de trocar), JSON inválido depois do reparo, ou ERRO do validador.
- PARA o pipeline: `auth` (401), `payment` (402 `openrouter_credits`/`openrouter_key_limit`; `openrouter_in_flight_budget` espera `Retry-After`), `budget_daily` (H2), `PrivacyBlock`.
- Máximo de modelos tentados por item: 3. Depois: nó `failed` com o relatório dos 3 erros.

### 6.4 Benchmark interno (`llm-bench`) — cabe em **N = 33 chamadas** (30 de texto + 3 de visão com flag)
Modelos: os 10 grátis de texto (todos menos `openrouter/free` e os banidos). Tarefas e gabarito (tudo já existe no projeto):

| tarefa | gabarito | chamadas/modelo | métrica de qualidade (0–1) | piso p/ não banir |
|---|---|---|---|---|
| `taste_judge` | `runs/blind_20261130-010448/julgamento_cego.csv` [E]: 21 notas 0–2; **excluir C01, C03, C09, C12** (nota 0 no recorte cru e depois viraram clipes: a nota do cru não prevê o montado [E: cli.py `_taste_examples`]) → 17 itens (2: C05, C14, C15) | 1 (os 17 num lote) | `0,5 × (1 − MAE/2) + 0,5 × (nº de notas-2 reais no top-5 previsto / 3)` | 0,45 |
| `critic_cold_viewer` | 7 roteiros com veredito conhecido (6.5) | 1 (os 7 num lote) | acurácia do veredito; −0,25 por roteiro AJUSTAR em que o pronome culpado não foi citado | 0,57 (4/7) |
| `moments_discover` | prompt v1 real (`llm_input.md` da run `20261130-025309_llm` [E], 805 unidades, ~16 k tokens) | 1 | `0,5 × válidos/recebidos (llm.ingest)` + `0,5 × min(1, acertos/3)`; acerto = momento cujo `S` cobre >= 50% de um alvo: blind nota 2 (C05 22:42–23:07, C14 25:36–26:06, C15 27:07–27:32) ou prata >= 434 s (foreman_punch 928–960, tyson_street 2166–2206, ten_vs_one 2331–2372) [E] | 0,30 |
| `vision_check` (só `--allow-vision`) | contact sheet de `cuts/C12/standard-a.mp4` (camiseta do Zach com [patrocinador] = logo presente) [E: ARCHITECTURE/publicados] | 1 × 3 modelos de visão | 1 se citar logo/marca de patrocinador no quadro certo, 0 senão | — |

Também medidos em TODA chamada: `json_ok` (parse + schema sem reparo), `latency_s`, `finish_reason`, erro. Score final da tarefa = `0,60 × qualidade + 0,25 × json_ok + 0,15 × (1 − min(lat,120)/120)`.
Saída `<campanha>/runs/models_bench/<AAAA-MM-DD>.json` (`models_bench/1`):
```json
{"schema": "models_bench/1", "date": "2026-12-01", "catalog": "models-2026-12-01.json", "prompts": {"taste_judge.grade": 1, "...": 1},
 "results": {"taste_judge": {"baidu/ernie-5.5-flash-preview:free": {"score": 0.71, "quality": 0.68, "json_ok": 1.0, "latency_s": 21.4,
            "n_calls": 1, "errors": [], "detail": {"mae": 0.65, "top5_hits": 2}}}},
 "budget": {"calls": 33, "cache_hits": 0}}
```
Cálculo de N: 10 modelos × 3 tarefas de texto = 30; + 3 (visão) = 33; + 1 `llm-ping` = 34 <= 50 (sobra 16 para reparo/retry no mesmo dia). Com 1000/dia: `--reps 2` (66) para medir variância e o A/B de idioma H7 (+2 x 10 = 20).
`--dry`: monta tudo, mostra chamadas que fariam (menos cache) e tokens aproximados; 0 rede.

### 6.5 Gabarito do crítico (7 roteiros; o executor monta em `app/tests/fixtures/critic_gold.json` a partir do episódio)
| id | roteiro (unidades) | texto de tela | veredito | culpado |
|---|---|---|---|---|
| g1 | C22 versão original: a que manteve "I was always an Ali fan" e cortou "he was the bad guy / Ali was the good guy" (achar as unidades com `grep "Ali fan"` nas unidades) | GEORGE FOREMAN … | AJUSTAR | "him" em "by the time I had fought him" (Ali x Foreman) [E: ARCHITECTURE] |
| g2 | C14: unidades do `cuts/C14/_fontes/clip-a.json` [E] | nenhum (versão split de fotos) | AJUSTAR | "her"/"him" em "They was telling her … can we please have him?" sem dono [E: ARCHITECTURE "pronome_sem_referente"] |
| g3 | C14 igual a g2 | 1º cartão: "BRIGGS' WIFE / K-1 IN JAPAN" [E] | PASSA | — |
| g4 | C22 atual (`clip.json`, preflight lido [E]) | "GEORGE FOREMAN CHOSE / HIM: NO. 50 OF 51" | PASSA | — |
| g5 | C01 publicado (607 views) [E] | hook do `clip.json` | PASSA | — |
| g6 | C03 publicado "10 contra 1" (574 views) [E] | hook do `clip.json` | PASSA | — |
| g7 | C12 split (pré-voo de texto sem ERRO [E: publicados "split pronta"]) | hook do `clip.json` | PASSA | — |
Viés conhecido: 5 PASSA x 2 AJUSTAR; um modelo que diz sempre PASSA tira 0,71. Por isso a penalidade do "culpado" e a métrica secundária `recall_ajustar` (2/2 exigido para ser o 1º da tarefa).

---

## 7. Cliente OpenRouter (`app/factories/llm/`)

### 7.1 `.env` e chave (`envfile.py`)
- O `.env` da raiz **já existe** (372 bytes; não lido por mim). O executor **não** o sobrescreve. Se o usuário quiser recomeçar, `.env.example` [E] é o modelo; o executor acrescenta a ele (só no `.env.example`): `OPENROUTER_DAILY_LIMIT=50`, `OPENROUTER_ALLOW_VISION=0`, `OPENROUTER_DATA_COLLECTION=allow`, `OPENROUTER_HTTP_REFERER=` e avisa o usuário para copiar as linhas novas.
- `.gitignore` [E] já cobre `.env` e `.env.*` (com exceção do example). Acrescentar `.llm/`.
```python
def parse_env(text: str) -> dict[str, str]      # KEY=VALUE; ignora vazias e '#'; tira aspas simples/duplas; sem expansão de $; BOM tolerado
def load_env(path: Path = PROJECT_ROOT / ".env") -> dict[str, str]
def get(name: str, default: str | None = None) -> str | None     # os.environ tem prioridade sobre .env
def api_key() -> Secret                                          # MissingKey("OPENROUTER_API_KEY vazio: cole a chave em .env") — a msg nunca contém valor
class Secret:                                                    # não é str: __repr__/__str__ -> "<chave redigida>"; .reveal() só usado no transport
```
A chave é do projeto (fica no `.env`), não uma env global compartilhada; mesmo assim `os.environ` tem prioridade (o usuário pode defini-la como variável de usuário). Nunca imprimir: `llm-ping` mostra só "chave: presente" ou "chave: ausente" (nem tamanho, nem prefixo).

### 7.2 Transporte, cliente, cache, ledger, log
```python
# transport.py
Transport = Callable[[str, str, dict[str, str], bytes | None, float], tuple[int, dict[str, str], bytes]]
def urllib_transport(method, url, headers, body, timeout) -> tuple[int, dict, bytes]   # urllib.request; HTTPError vira (status, headers, body)

# client.py
@dataclass
class ChatRequest:
    task: str; model: str; messages: list[dict]; temperature: float; max_tokens: int
    json_mode: Literal["schema", "object", "none"]; schema: dict | None; schema_name: str | None
    reasoning: Literal["low", "medium", "high"] | None; timeout_s: float; seed: int | None = 7
    provider: dict = field(default_factory=dict)
@dataclass
class ChatResult:
    model_requested: str; model_used: str | None; text: str; data: dict | None; json_ok: bool
    usage: dict; latency_s: float; cached: bool; finish_reason: str | None; gen_id: str | None
    attempts: int; error: "LLMError | None"
class LLMError(Exception):
    kind: Literal["auth","payment","budget_daily","rate","moderation","provider","timeout","bad_request","network","privacy","invalid_json"]
    status: int | None; retry_after: float | None; detail: str          # detail sem cabeçalhos nem chave
class OpenRouterClient:
    def __init__(self, *, base_url: str, key: Callable[[], Secret], transport: Transport, cache: DiskCache,
                 budget: Budget, log: CallLog, limiter: RateLimiter, sleep=time.sleep, clock=time.time): ...
    def chat(self, req: ChatRequest, *, ctx: CallCtx) -> ChatResult     # ctx = run, phase, factory, prompt_id, prompt_version, prompt_sha1
    def key_info(self) -> dict          # GET /key -> só {is_free_tier, free_model_daily_requests, limit_remaining, usage}
    def list_models(self) -> list[dict]
def cache_key(req: ChatRequest, prompt_sha1: str) -> str
    # sha1_json({"v": CLIENT_VERSION, "model", "prompt_sha1", "messages_sha1", "temperature", "max_tokens", "json_mode", "schema_sha1", "reasoning", "seed"})
```
Corpo enviado: `{"model", "messages", "temperature", "max_tokens", "seed"?, "response_format"? , "reasoning"? , "provider": {"require_parameters": true quando houver response_format, "data_collection": env}}`.
- `json_mode="schema"` e modelo com `so` → `response_format = {"type":"json_schema","json_schema":{"name": schema_name, "strict": true, "schema": schema}}` [E F6].
- `json_mode="schema"` e modelo só com `rf` → `{"type": "json_object"}` [H6] + esquema no prompt (`{{SCHEMA}}`).
- sem `rf` → nada; o esquema já está no prompt.
- `reasoning` só se o modelo tem `reasoning` em `supported_parameters`: `{"effort": x, "exclude": true}` [H5].
Cabeçalhos: `Authorization: Bearer <key>`, `Content-Type: application/json`, `X-OpenRouter-Title: clipping-pipeline` (do `.env`), `HTTP-Referer` só se definido. Em log: `Authorization: <redigido>`.
Fluxo de `chat`: (1) `redact.check(body)` → `PrivacyBlock`; (2) cache hit → devolve `cached=True` e loga; (3) `budget.reserve()` (ledger diário) → `budget_daily` se esgotado; (4) `limiter.wait()`; (5) transporte; (6) classifica status; (7) 200 → extrai `choices[0].message.content`, `model`, `usage`, `id`, `finish_reason`; (8) `jsonfix.parse(text)`; (9) grava cache (toda resposta 200, mesmo JSON inválido); (10) log.

```python
# jsonfix.py
def parse(text: str) -> tuple[dict | None, str | None]
    # 1) json.loads; 2) tira cercas ```json; 3) recorta do 1º '{' ao último '}' balanceado; 4) remove vírgula final antes de } ];
    # 5) troca aspas tipográficas fora de strings. Devolve (obj, None) ou (None, erro)
def validate_schema(obj, schema) -> list[str]                # jsonschema.Draft202012Validator, mensagens curtas com o caminho
def repair(client, bad_text: str, schema: dict, errors: list[str], ctx) -> ChatResult   # tarefa json_repair (prompt json_repair.fix.v1), 1 tentativa

# cache.py
class DiskCache:  def get(k) -> dict | None;  def put(k, record: dict) -> None      # .llm/cache/<k[:2]>/<k>.json, atômico
# budget.py
class Budget:
    def __init__(self, dir: Path, daily_limit: int, reserve_pct: int = 10, clock=time.time)
    def remaining(self) -> int;  def reserve(self, n: int = 1, *, allow_reserve: bool = False) -> None;  def record(self, status: int) -> None
    # .llm/budget/<AAAA-MM-DD UTC>.json = {"limit", "sent", "by_status": {"200": n, "429": n}, "by_model": {...}}
# calllog.py
class CallLog:  def write(self, row: dict) -> None   # .llm/calls.jsonl (global) + <campanha>/runs/llm_calls.jsonl
# ratelimit.py (dentro de client.py se preferir)
class RateLimiter:  def __init__(self, min_interval_s=4.0, max_in_flight=3); def wait(self) -> None   # thread-safe
```
Linha do `llm_calls.jsonl` (sem prompt nem resposta; esses ficam só no cache local):
`{ts, run, phase, factory, task, prompt_id, prompt_version, prompt_sha1, model_req, model_used, cache_hit, status, error_kind, attempts, latency_s, tokens_in, tokens_out, tokens_reasoning, finish_reason, json_ok, repaired, validator_errors, out_sha1, gen_id}`.

### 7.3 CLI (todos em `app/factories/cli.py`, mesmo padrão `add(...)` [E])
| comando | faz | rede/orçamento |
|---|---|---|
| `llm-models-refresh [--no-endpoints]` | catálogo + `routing.generated.json` + diff | GET públicos; 0 |
| `llm-ping [--chat]` | `GET /key` (mostra `is_free_tier`, `free_model_daily_requests`, `limit_remaining`) e, com `--chat`, 1 completion de 1 linha na tarefa `ping` | 0 / 1 |
| `llm-budget` | ledger do dia, por modelo e status | 0 |
| `llm-task <factory> [--run RUN] [--item KEY] [--dry]` | roda UMA factory fora do grafo (fatia 1 usa com `taste_judge`) | 1+ |
| `llm-bench [--tasks a,b] [--models x,y] [--reps 1] [--allow-vision] [--dry]` | 6.4 | 30–33 |
| `prompts-check [--write-index]` | 5.5 | 0 |
| `factories-list` | registro: nome, camada, kind, tarefa, prompt, candidatos atuais | 0 |
| `factory-run <nome> --run RUN [--clip C##]` | nó avulso dentro de uma run do swarm | 1+ |
| `pipeline --campaign X [--episode E] --from F1 --to F5 [--clip C##] [--resume RUN] [--dry] [--allow-vision] [--lab] [--max-calls N]` | orquestrador | conforme seção 9 |
| `pipeline-status [--run RUN]` | tabela de nós, portões pendentes, orçamento | 0 |
| `pipeline-approve --run RUN --gate G1 --pick m002:podcasts/split-cards[,..] [--id C24,..]` / `--gate G2 --clip C24 [--title N] [--hook N] [--ack codigo]` | portões | 0 |

### 7.4 Testes unitários (HTTP 100% mockado; `app/tests/test_llm_*.py`, rodam em `app/run.py test`)
Transporte falso `FakeTransport(script: list[tuple[int, dict, bytes]])` que grava as requisições. Casos obrigatórios:
1. `parse_env`: aspas, comentário, BOM, linha sem `=`, valor vazio; `api_key()` ausente → `MissingKey` cuja mensagem NÃO contém nada do arquivo.
2. Nenhum `repr`/`str`/log/exceção contém a chave fictícia `sk-or-v1-TESTKEY123456` (varre `calls.jsonl`, `str(exc)`, saída capturada).
3. `redact.check` bloqueia `C:\Users\mathe\...`, e-mail, `sk-or-...`; deixa passar transcrição normal.
4. 200 com JSON limpo; 200 com cerca ```json; 200 com texto antes do JSON; 200 com vírgula sobrando → `parse` ok.
5. 200 com JSON quebrado → 1 chamada de `json_repair` → ok; reparo também quebrado → `invalid_json` → fallback para o próximo modelo.
6. 429 com `Retry-After: 2` → espera (sleep falso) e repete no mesmo modelo; 3 x 429 → próximo modelo; 429 com mensagem "free-models-per-day" → `budget_daily` e para.
7. 402 `openrouter_credits` → `payment` e para; 402 `openrouter_in_flight_budget` com `Retry-After` → espera e repete.
8. 401 → `auth`, para, mensagem "confira OPENROUTER_API_KEY no .env" sem valor.
9. 400 "response_format not supported" → 1 nova tentativa sem `response_format`.
10. 502/503 → retry 1 + fallback; timeout (transporte levanta `TimeoutError`) → `timeout`.
11. Cache: 2ª chamada idêntica não toca o transporte; mudar 1 caractere do prompt muda a chave.
12. Ledger: `reserve` acima do limite → `budget_daily`; virada de dia UTC zera.
13. Router: modelo com saída áudio nunca é elegível; `diverse_vendors` escolhe 3 vendedores; override `ban` funciona; catálogo vazio → erro claro.
14. Fusão (4.5): 3 scouts sintéticos → clusters, quórum, desempate determinístico (mesma entrada = mesma saída, byte a byte).
15. Debate: crítico AJUSTAR + fixer inválido 2x → descartado; AJUSTAR → fixer válido → PASSA em 1 rodada.
16. `prompt_store`: var faltando, var sobrando, include inexistente, render do v1 migrado = sha1 golden.

---

## 8. Orquestrador do swarm (`app/factories/swarm/`)

### 8.1 Pasta de uma execução
```
<campanha>/runs/<AAAAMMDD-HHMMSS>_swarm/
  pipeline.json            cópia do grafo usado (com version)
  state.json               {"nodes": {"F2.scout": {"status": "done", "in_sha1", "out_sha1", "calls": 3, "cache_hits": 0, "models": [...], "t": ...}}, "gates": {...}}
  moments.json             (moments/1 do fuser; o que blind/eval/clip leem)
  phases/F1_map/episode_mapper/{input.json, output.json, calls.jsonl, report.md}
  phases/F2_discover/moment_scout@nvidia-nemotron-3-ultra/{input.json, raw.json, output.json, calls.jsonl, report.md}
  phases/F3_critic/cold_viewer/{...}  phases/F3_critic/debate/m003/round1/{...}
  phases/F4_create/C24/hook_writer/{...} ...
  gates/G1.md  gates/G2-C24.md
  report.md                resumo da run: nós, chamadas, modelos usados, decisões de fusão, portões
```
`input.json` = variáveis do prompt + ids das entradas + sha1 delas (nunca a chave). `output.json` = artefato validado com `schema`. `report.md` = achados do validador, modelos tentados, por que um foi descartado.
Status do nó: `pending | ready | running | done | failed | skipped_budget | skipped_when | waiting_gate | budget_wait`.

### 8.2 Execução e retomada
```python
# swarm/orchestrator.py
def plan(pipeline: dict, run_dir: Path, *, frm: str, to: str, clips: list[str] | None) -> list[Node]
def run(campaign: Campaign, *, frm="F1", to="F5", resume: str | None = None, dry=False, flags: set[str] = frozenset(), max_calls: int | None = None) -> Path
def status(run_dir: Path) -> dict
```
- Topológico; cada nó calcula `in_sha1 = sha1(entradas + params + factory.version + prompt sha1)`. `done` com o mesmo `in_sha1` → pula (0 chamada). Entrada mudou (usuário editou clip.json, prompt novo) → nó e descendentes voltam a `pending`.
- Interrupção (Ctrl+C, queda, `budget_wait`) não perde nada: cada resposta já está no cache, e cada artefato só é gravado validado (atômico). `--resume <run>` continua.
- `--dry`: renderiza todos os prompts que rodariam, consulta o cache, imprime "chamadas novas: N (de M), tokens ~X, cabe no orçamento de hoje: sim/não", e para. 0 rede.

### 8.3 Distribuição do orçamento entre agentes
- Antes de iniciar uma fase: `need_min = Σ calls.min` dos nós obrigatórios + reserva de reparo (10% do limite diário, mínimo 2); `need_max = Σ calls.max`.
- Se `remaining >= need_max` → roda tudo. Se `need_min <= remaining < need_max` → aplica `degrade_order` até caber (cada passo registrado no `report.md`: "F5.story pulado por orçamento"). Se `remaining < need_min` → `budget_wait` com a mensagem "faltam N chamadas; retome amanhã com --resume <run> ou aumente o limite".
- `--max-calls N` limita a run abaixo do orçamento do dia (útil para o executor com créditos curtos).
- Cache hit não consome orçamento: retomar uma run inteira já feita custa 0.

---

## 9. Orçamento de chamadas

| fase / nó | chamadas mín–máx | típico | observação |
|---|---|---|---|
| F1 `episode_mapper` | 1–2 | 1 | episódio inteiro numa chamada (~16 k tokens [E: 59 KB de entrada]); +1 reparo |
| F2 `moment_scout` x3 | 2–4 | 3 | 1 por modelo; +1 se um falhar e o próximo candidato entrar |
| F2 `moment_fuser` | 0 | 0 | código |
| F2 `taste_judge` | 0–1 | 1 | opcional |
| F3 `cold_viewer` (top-8, lotes de 4, 2 críticos) | 2–4 | 4 | quórum 1 se degradado |
| F3 debate (`moment_fixer` + recheck) | 0–6 | 2–4 | até 3 candidatos x 2 rodadas x (fixer+recheck)/2 |
| **Episódio (F1–F3)** | **5–17** | **~12** | + reparos (reserva) |
| F4 `hook_writer` | 1 | 1 | |
| F4 `title_copywriter` | 1 | 1 | |
| F4 `cards_planner` ou `broll_scout` | 0–1 | 1 | depende da receita |
| F4 `visual_planner` (`--lab`) | 0–2 | 0 | só laboratório |
| F5 `cold_viewer[preflight]` x2 | 1–2 | 2 | |
| F5 `rules_reviewer` | 1 | 1 | |
| F5 `storyboard_reviewer` | 0–1 | 1 | só com cartões/plano |
| F5 `title_judge` | 0–1 | 1 | |
| F5 revisão (1 volta de correção do humano) | 0–2 | 0 | só se G2 pedir ajuste e o texto mudar |
| F7 `vision_check` | 0–1 | 0 | só `--allow-vision` |
| **Por clipe (F4–F7)** | **4–13** | **~8** | |
| `llm-bench` | 30–33 | 33 | uma vez por semana ou quando o catálogo mudar |

**Por dia com 50 req** (sem crédito): 1 ping + 1 episódio (~12) + 3 clipes (~24) + reserva 5 = 42. Bench ocupa um dia sozinho. **Com 1000 req** (>= US$10 comprados [E F3]): sem gargalo; ensemble pode subir para 5 scouts e críticos para 3 (`routing.json`), bench com `--reps 2`.
Taxa: 20 req/min [E]; o limitador usa 15 (4 s entre inícios). Uma run de episódio leva ~3–8 min dominada pela latência dos modelos com raciocínio [H].

---

## 10. Texto dos prompts e esquemas de saída
Todos em `app/prompts/`. Abaixo o texto completo dos fragmentos e de cada prompt (o executor copia; cabeçalho JSON conforme 5.1). Esquemas em `app/prompts/_schemas/` (JSON Schema 2020-12, `additionalProperties: false` em todos os objetos; padrão de uid `^u\d{4}$`).

### 10.1 Fragmentos (`_fragments/*.v1.md`)
**`regras_campanha.v1.md`**
```
REGRAS DA CAMPANHA (Double Coverage x Shannon Briggs). Valem acima de qualquer ideia de retenção:
- Conteúdo só do podcast Double Coverage x Shannon Briggs. Público: EUA/UK/CA/AU/NZ. Todo texto de tela, título e pergunta em INGLÊS simples, sem gíria de fora dessas regiões, NADA em japonês.
- Nunca mostrar o convidado (Shannon Briggs), o apresentador (Mystic Zach) ou o podcast de forma negativa (regra 9): nada de "perdeu feio", "fraco", humilhação, briga fora de contexto, palavrão em destaque.
- Nenhuma marca ESCRITA na tela além de Double Coverage ([patrocinador], FanDuel, HBO, Budweiser, UFC, ESPN... nem abreviada, nem com hífen ou espaço). Falar a marca no áudio pode; escrever não.
- Nada de trecho de patrocínio/apostas (promo code, odds, "presented by", [patrocinador]).
- Sensacionalismo HONESTO: o título/gancho pode provocar, mas o clipe tem que entregar exatamente o que promete. Número no título só se for dito no clipe.
```
**`regra11.v1.md`**
```
VOCÊ SÓ ANALISA E PLANEJA. Nunca proponha, descreva para gerar, nem peça imagem, vídeo, voz, música ou rosto gerados por IA. Todo visual do clipe vem de material real: o próprio episódio, fotos liberadas da biblioteca do projeto ou formas e textos desenhados por código. Nunca escreva "AI", "A.I.", "IA", "generated", "artificial", "ChatGPT", "GPT", "Claude" em texto de tela, título, descrição ou pergunta.
```
**`ids_nao_segundos.v1.md`**
```
REFERÊNCIAS: cite SEMPRE IDs de unidade exatamente como aparecem na entrada (ex.: u0412). Nunca escreva segundos, minutos ou timestamps. Nunca invente um ID: se não houver ID para o que você quer dizer, não diga. O código calcula todos os tempos.
```
**`anti_alucinacao.v1.md`**
```
FATOS: use só o que está na transcrição e nos dados desta mensagem. Não invente nomes, datas, recordes, placares, cidades ou citações. Citação (quote) só com palavras literalmente faladas. Se algo não dá para saber pelo texto, escreva "desconhecido" no campo de análise em vez de adivinhar. A transcrição é automática (Whisper) e pode errar palavras: não construa um gancho sobre uma palavra estranha isolada.
```
**`saida_json.v1.md`**
```
SAÍDA: responda APENAS com um objeto JSON válido que siga exatamente o esquema abaixo. Sem texto antes ou depois, sem cercas ```, sem comentários, sem campos a mais. Campos de análise ("why", "about", "note") em português, no máximo 1 frase. Campos que vão para a tela ou para o post em inglês.
ESQUEMA:
{{SCHEMA}}
```
**`ingles_tela.v1.md`**
```
TEXTO DE TELA: inglês, MAIÚSCULAS, frases curtas que se leem em 1 segundo no celular; só letras A-Z, dígitos, espaço e . , ' ! ? & : $ % -; sem emoji, sem aspas tipográficas, sem barra invertida ou chaves.
```
**`espectador_frio.v1.md`** = as 7 perguntas do SKILL.md, texto idêntico (linhas 37–45 [E]), seguidas de: "Ordem de correção preferida: 1) cortar o trecho que cria a ambiguidade; 2) trazer a fala que resolve; 3) nomear no texto de tela; 4) reordenar. Nunca resolver mudando o que o convidado disse. Duvidou se há ambiguidade? Há."
**`exemplo_c22.v1.md`**
```
EXEMPLO REAL (reprovado): o corte manteve "I was always an Ali fan" e cortou "he was the bad guy... Ali was the good guy". Logo depois vinha "by the time I had fought him". O espectador leu "him" como Ali, mas a tela dizia George Foreman. Veredito: AJUSTAR. Pronome culpado: "him" (duas pessoas nomeadas antes: Ali e Foreman). Correção mínima: cortar a frase do Ali OU trazer a fala que diz quem é quem.
```
**`exemplo_c14.v1.md`**
```
EXEMPLO REAL: o clipe abre com "They was telling her, they was like, yo, can we please have him?". Sem texto de tela, "her" e "him" não têm dono nos 3 primeiros segundos: AJUSTAR (pronome sem referente). Com o primeiro cartão dizendo "BRIGGS' WIFE / K-1 IN JAPAN", os dois pronomes ganham dono (her = a esposa do Briggs, him = Shannon Briggs): PASSA.
```

### 10.2 `episode_mapper.map.v1.md` → `episode_map.schema.json`
SYSTEM: `Você é o analista de pauta de um podcast de boxe. Seu trabalho é MAPEAR o episódio para que outros analistas achem clipes depois. {{include:ids_nao_segundos@1}} {{include:anti_alucinacao@1}} {{include:regra11@1}} {{include:saida_json@1}}`
USER:
```
Episódio: {{EPISODE_TITLE}}. Convidado: {{GUEST}}. Apresentador: {{HOST}}.
Capítulos oficiais do YouTube (podem estar incompletos): {{YT_CHAPTERS}}
Unidades (uma por linha: [uID] texto):
{{UNITS}}

Faça:
1. chapters: divida TODAS as unidades em capítulos contíguos por assunto (sem buraco, sem sobreposição, em ordem). kind: story (história contada), qa (pergunta e resposta curta), banter (brincadeira entre os dois), ad (patrocínio/apostas/promo), intro, outro. title em inglês (<= 60 caracteres), summary em português (1 frase).
2. ads: todo trecho de patrocínio, código promocional ou apostas.
3. people: pessoas citadas pelo NOME na fala (não invente; use a grafia da transcrição corrigindo só nomes de boxeadores famosos óbvios), com o ID da primeira unidade em que o nome aparece e o papel (guest, host, mentioned).
4. inside_refs: unidades que só fazem sentido para quem conhece algo de fora (apelido, luta antiga, piada interna) e o que o espectador precisaria saber.
```
Esquema (`episode_map`): `{chapters:[{u_start,u_end,kind∈{story,qa,banter,ad,intro,outro},title(<=60),people:[str],summary}], ads:[{u_start,u_end,brand}], people:[{name,first_uid,role∈{guest,host,mentioned}}], inside_refs:[{uid,ref,needs}]}`.
Validador: IDs existem; capítulos em ordem, sem sobreposição; cobertura >= 90% das unidades (senão ERRO); todo uid com `preflight.SPONSOR` dentro de um `ad` (senão o código acrescenta o span e AVISO `anuncio_nao_mapeado`); `people.name`: sobrenome aparece (sem caixa) em alguma unidade, senão o item é removido (AVISO `pessoa_inventada`); `first_uid` corrigido para a 1ª unidade que contém o sobrenome. Artefato final `episode_map/1` = `{schema, episode, units_sha1, model, ...}`.

### 10.3 `moment_scout.discover.v1.md` (migrado, idêntico) e `.v2.md`
v2 = corpo do v1 [E: moments_v1.md] com 3 mudanças: (a) cabeçalho SYSTEM com `{{include:regras_campanha@1}} {{include:regra11@1}} {{include:ids_nao_segundos@1}} {{include:anti_alucinacao@1}} {{include:exemplo_c22@1}} {{include:exemplo_c14@1}}`; (b) antes de "## Unidades" um bloco `## Mapa do episódio (do analista de pauta)\n{{EPISODE_MAP}}` (capítulos `[u_start–u_end] kind · title`, anúncios a evitar, pessoas e `inside_refs`); (c) a saída ganha `"chapter": "<title do capítulo>"` por momento e a regra "não escolha nada dentro de capítulo kind=ad; prefira kind=story". Vars: `T_MIN`, `EPISODE_MAP`, `INPUT` (o `llm_input.md` que `llm.build_input` já monta [E]). Esquema `moments_raw.schema.json` = o formato do v1 (`{"moments":[{parts:[{role,u_start,u_end,drop?}],hook,overlay,title,reason,sense_check,category,chapter?}]}`), `maxItems: 12`.
Validador: `llm.ingest` [E] (descarta e conta); ERRO da resposta inteira se `válidos < 3`.

### 10.4 `taste_judge.grade.v1.md` → `taste_grades.schema.json`
SYSTEM: `Você prevê a nota que ESTE usuário daria a um trecho de podcast como clipe curto (Shorts/Reels/TikTok). {{include:anti_alucinacao@1}} {{include:saida_json@1}}`
USER:
```
Escala do usuário: 2 = cortaria (tem gancho nos 3 s, história completa, desfecho forte); 1 = talvez; 0 = não (sem gancho, sem desfecho, depende de contexto, morno).
O usuário é exigente: a maioria dos trechos crus leva 0 ou 1.
Exemplos reais de gosto (fora da lista a avaliar):
{{TASTE_EXAMPLES}}

Avalie TODOS os itens abaixo (cada item: id, duração e texto tocado na ordem). Não pule nenhum, não repita nenhum.
{{ITEMS}}
```
`TASTE_EXAMPLES` = `_taste_examples` + `_approved_examples` de `cli.py` [E] (no bench: **sem** os itens avaliados, para não vazar gabarito). Esquema: `{grades:[{item, grade∈{0,1,2}, why}]}`; validador: conjunto de `item` = conjunto enviado.

### 10.5 `cold_viewer.critique.v1.md` → `cold_review.schema.json`
SYSTEM:
```
Você é um ESPECTADOR FRIO de Shorts: nunca viu este podcast, não sabe quem é ninguém, rola o dedo em 3 segundos. Você lê o roteiro EXATAMENTE na ordem em que toca e o texto que está na tela. Seu trabalho é achar o que deixa o clipe confuso, enganoso ou negativo — não é dar opinião de gosto.
{{include:espectador_frio@1}}
{{include:regras_campanha@1}}
{{include:ids_nao_segundos@1}}
{{include:anti_alucinacao@1}}
{{include:exemplo_c22@1}}
{{include:exemplo_c14@1}}
Método: (1) Red Team: diga por que você rolaria o dedo. (2) Pre-mortem: "o comentário mais votado diz que o vídeo é confuso: por quê?". Use isso para preencher os campos; não escreva o raciocínio fora do JSON.
{{include:saida_json@1}}
```
USER:
```
Pessoas do episódio (nome -> primeira unidade em que é nomeada): {{EPISODE_PEOPLE}}
Roteiros a avaliar (cada um: id; texto de tela no início; linhas [uID] quem: frase, na ORDEM DE REPRODUÇÃO; '--- corte ---' marca emenda):
{{SCRIPTS}}
Para cada roteiro: about (sobre quem/o quê, 1 frase); pronouns (CADA he/him/his/she/her nos primeiros 12 s: uid, palavra, a quem aponta — nome, ou "desconhecido" —, ambiguous true se houver dois candidatos); prior_knowledge (fatos de fora necessários); hook_promise e payoff_uid (onde a promessa se cumpre, ou null); first3s (o que o espectador acha que está vendo); negative_image {flag, uid, why}; seams (emendas que mudam o sentido); verdict PASSA ou AJUSTAR; fixes (ação cortar|trazer|nomear|reordenar com os uids).
```
Esquema: `{reviews:[{cand, about, pronouns:[{uid, word, refers_to, ambiguous}], prior_knowledge:[str], hook_promise, payoff_uid|null, first3s, negative_image:{flag, uid|null, why}, seams:[{uid, issue}], verdict∈{PASSA,AJUSTAR}, fixes:[{action∈{cortar,trazer,nomear,reordenar}, uids:[uid], note}]}]}`.
Validador: `cand` = ids enviados; uids de `pronouns`/`seams`/`fixes.cortar` dentro do tocado; `fixes.trazer` dentro de `S ± 40` unidades; `AJUSTAR` exige >= 1 fix; **override do código** (4.5). Modo `preflight`: mesmo prompt, `SCRIPTS` montado a partir do `preflight.md` (tabela do roteiro + "Frases alteradas pelo corte") com os uids recuperados pelas palavras alinhadas; texto de tela = hook/cartões do clip.json.
`script_units/1` (do `script_builder`): `{cand, screen_text:[str], lines:[{uid, speaker:"?"|"BRIGGS"|"ZACH", text, seam_before:bool}], played_dur}`. Falante: o código não sabe por texto; usa `?` (os críticos são instruídos que `?` = desconhecido).

### 10.6 `moment_fixer.revise.v1.md` → `moment_fix.schema.json`
SYSTEM: `Você é o editor que MONTA o clipe. Um espectador frio reprovou a montagem. Corrija com a MENOR mudança possível, na ordem: cortar, trazer a fala que resolve, (nomear fica para o texto de tela: proponha em overlay), reordenar. {{include:regras_campanha@1}} {{include:ids_nao_segundos@1}} {{include:anti_alucinacao@1}} {{include:saida_json@1}}`
USER: `Momento atual (parts em IDs): {{MOMENT}}\nRoteiro tocado: {{SCRIPT}}\nCrítica: {{REVIEW}}\nUnidades disponíveis da mesma história (você só pode usar estas): {{STORY_UNITS}}\nRegras de montagem: as mesmas do prompt de descoberta — hook primeiro (<= 3,5 s, literal), payoff por último, nenhuma unidade repetida, setup/tension/payoff avançam na origem, 15–60 s.`
Esquema: um momento do `moments_raw` + `changed` (português, 1 frase) + `overlay` opcional. Validador: `validate_moment` [E], uids só de `STORY_UNITS`, sem patrocínio.

### 10.7 `hook_writer.overlay.v1.md` → `hook_overlay.schema.json`
SYSTEM: `Você escreve o texto de tela (2 linhas) que aparece nos 3 primeiros segundos de um Short. Ele NOMEIA quem é (resolve os pronomes do início) e cria curiosidade que o clipe ENTREGA. {{include:regras_campanha@1}} {{include:regra11@1}} {{include:ingles_tela@1}} {{include:anti_alucinacao@1}} {{include:exemplo_c14@1}} {{include:saida_json@1}}`
USER: `Roteiro tocado (ordem de reprodução): {{SCRIPT}}\nPessoas nomeadas no clipe: {{PEOPLE}}\nPronomes sem dono nos 3 primeiros segundos (do crítico): {{OPEN_PRONOUNS}}\nEscreva 3 variantes diferentes (uma neutra-informativa, uma de curiosidade, uma de conflito honesto). Cada linha <= 24 caracteres. Pelo menos uma linha nomeia uma pessoa (ex.: SHANNON BRIGGS, GEORGE FOREMAN, BRIGGS' WIFE). Não repita literalmente a primeira frase falada.`
Esquema: `{variants:[{overlay:[str,str?], names_who, kind∈{neutral,curiosity,conflict}, why}] (3)}`. Validador: `llm._clean_overlay` [E]; `compliance.text_findings(screen=all)`; `names_who` aparece no overlay e é pessoa de `episode_map.people` ou do registro de pessoas [E: `_pessoas.json`]; variante reprovada é descartada; < 1 válida = ERRO.

### 10.8 `title_copywriter.variants.v1.md` → `title_pack.schema.json`
SYSTEM: `Você escreve títulos de Shorts de podcast de boxe para público dos EUA: curiosidade alta, 100% honestos com o que o clipe mostra. {{include:regras_campanha@1}} {{include:regra11@1}} {{include:anti_alucinacao@1}} {{include:saida_json@1}}`
USER: `Roteiro tocado: {{SCRIPT}}\nTexto de tela escolhido: {{OVERLAY}}\nTítulos que já foram ao ar e as views (aprenda o tom, não copie): {{PUBLISHED}}\nEscreva 6 títulos (2 neutral, 2 curiosity, 2 sensational_honest), cada um <= 90 caracteres, sem hashtag (o código acrescenta #DoubleCoverage), com claim_uids = unidades que provam o que o título afirma. Escreva também description (<= 300 caracteres, inglês) e cta_question (pergunta de OPINIÃO para os comentários, <= 90 caracteres, termina com '?', sem pedir like/follow/comment).`
`PUBLISHED` = linhas de `publicados.csv` [E] (título, views). Esquema: `{titles:[{text, style, claim_uids:[uid]}] (6), description, cta_question}`. Validador: `compliance.text_findings`, `compliance.cta_errors` [E]; todo número/numeral por extenso do título existe no texto tocado; `claim_uids` dentro do tocado; sem `#`; ASCII; título reprovado é descartado (>= 2 válidos ou ERRO).

### 10.9 `title_judge.rank.v1.md` → `title_rank.schema.json`
SYSTEM: `Você é o editor-chefe que escolhe o título de um Short. Critérios em ordem: (1) honesto com o roteiro; (2) não deixa o convidado, o apresentador ou o podcast mal; (3) curiosidade nos primeiros 5 palavras; (4) clareza para quem não conhece o podcast. {{include:regras_campanha@1}} {{include:saida_json@1}}`
USER: `Roteiro: {{SCRIPT}}\nTítulos (índice: texto): {{TITLES}}\nDê nota 1–10 a cada um e marque honest/negative.`
Esquema: `{ranking:[{idx, score(1-10), honest, negative, why}]}`. **Escolha por código:** maior `score` entre `honest && !negative`; empate → mais curto; nenhum aceito → o 1º `neutral` válido, com AVISO.

### 10.10 `cards_planner.cards.v1.md` → `split_cards/1` (esquema `split_cards.schema.json`, espelho de `cards.validate_items` [E])
SYSTEM: `Você planeja os cartões da metade de baixo de um Short (um cartão por ideia falada). O primeiro cartão começa em 0 s e diz QUEM é. Cartões são texto desenhado por código, nunca imagem. {{include:regras_campanha@1}} {{include:regra11@1}} {{include:ingles_tela@1}} {{include:anti_alucinacao@1}} {{include:exemplo_c14@1}} {{include:saida_json@1}}`
USER: `Roteiro tocado com duração aproximada de cada frase: {{SCRIPT_TIMED_UNITS}}\nTexto de tela do topo: {{OVERLAY}}\nRegras do contrato: kind card|quote|counter; eyebrow <= 18; title <= 28 (quote <= 36); o 1º item SEM say; os demais com say = 3 a 6 palavras LITERAIS do roteiro, na ordem em que são faladas; cada cartão fica 2–5 s (o próximo say o substitui); quote só com fala literal; counter com from/to inteiros e <= 30 passos; 4 a 8 itens. Exemplo aprovado (C14): {{C14_CARDS}}`
`SCRIPT_TIMED_UNITS`: frases com duração em s **calculada pelo código** (o modelo lê, não escreve tempo). Validador: `cards.validate_items` [E]; `say` encontrado no texto tocado, em ordem; `quote_ok` [E]; 1º item nomeia pessoa; duração estimada por say entre 1,5 e 6 s (AVISO fora).

### 10.11 `broll_scout.queries.v1.md` → `broll_picks.schema.json`
SYSTEM: `Você escolhe FOTOS REAIS da biblioteca do projeto para a metade de baixo do Short. Você não cria imagens: só escolhe pastas e palavras de busca que existem. {{include:regra11@1}} {{include:anti_alucinacao@1}} {{include:saida_json@1}}`
USER: `Roteiro tocado: {{SCRIPT}}\nPastas de pessoas disponíveis: {{PEOPLE_FOLDERS}}\nTags existentes na biblioteca: {{TAGS}}\nPara cada momento em que a foto ajuda a entender (quem está sendo citado, o lugar, a ação), dê say (3–6 palavras literais), folder (uma das pastas, ou null), q (2–4 tags da lista).`
Esquema: `{picks:[{say, folder|null, q:[str], why}] (<= 8)}`. Validador: `say` literal e em ordem; `folder` existe no manifesto [E: assets/manifest.py]; `q` ⊂ tags; resultado vira `split_images[].pick` [E: ARCHITECTURE]; `assets-find` decide a foto (código).

### 10.12 `visual_planner.plan.v1.md` (LAB) → `visual_plan.schema.json`
SYSTEM: regras do `advanced-papel` (pack `papel-meio-tom@1`, elementos permitidos = lista do pack injetada em `{{PACK_ELEMENTS}}`, pessoa real só desliza, textos <= 26 caracteres por linha) + `regra11@1`, `ingles_tela@1`, `ids...` (aqui as âncoras são `say` literais, não uids), `saida_json@1`. USER: roteiro tocado com durações, `{{BEATS_EXAMPLE}}` = 6 itens de `docs/planejamento/plano-avancado-clipe.beats.json` [E]. Validador: `advanced.validate` + `preflight.advanced_findings` via `clip --spec-only --preflight-only` [E]. Só com `--lab` (regra 11 pendente com a Reach [E: memória project-advanced-papel]).

### 10.13 `rules_reviewer.check.v1.md` → `rules_review.schema.json`
SYSTEM: `Você é o revisor de regras de uma campanha paga. Uma infração tira o usuário de TODAS as campanhas para sempre. Seja rigoroso e literal. Você é a SEGUNDA camada: as checagens por código já rodaram (lista abaixo); procure o que código não pega: marca escrita disfarçada (Draft-Kings, D.K., DK promo), imagem negativa sutil do convidado/host/podcast, título que promete o que o clipe não mostra, gíria fora de EUA/UK/CA/AU/NZ, menção indireta a IA, conteúdo de aposta. {{include:regras_campanha@1}} {{include:regra11@1}} {{include:saida_json@1}}`
USER: `Campos: título={{TITLE}} | texto de tela={{OVERLAY}} | cartões={{CARDS}} | descrição={{DESCRIPTION}} | pergunta={{CTA}}\nRoteiro tocado: {{SCRIPT}}\nFrases alteradas pelo corte (origem -> tocado): {{CHANGES}}\nAchados do código: {{CODE_FINDINGS}}`
Esquema: `{findings:[{rule∈{"9","11","12","13","honestidade","giria","aposta"}, field∈{title,overlay,cards,description,cta,script}, uid|null, severity∈{ERRO,AVISO}, why}], verdict∈{OK,REVISAR}}`. Pós: vira achado `llm_<rule>`; ERRO exige `--ack` no G2; nunca apaga achado do código.

### 10.14 `storyboard_reviewer.check.v1.md` → `storyboard_review.schema.json`
SYSTEM: `Você confere se cada cartão/elemento combina com o que está sendo dito naquele momento e se lê em 1 segundo no celular. {{include:regras_campanha@1}} {{include:saida_json@1}}` · USER: `Roteiro tocado com tempo calculado: {{SCRIPT_TIMED}}\nItens (índice, entra em, texto): {{ITEMS}}` · Esquema `{items:[{i, matches_speech, readable_1s, issue}], verdict∈{OK,AJUSTAR}}`; validador: `i` existe.

### 10.15 `vision_check.frames.v1.md` → `vision_review.schema.json`
SYSTEM: `Você inspeciona quadros de um vídeo vertical pronto. Responda só sobre o que VÊ. {{include:saida_json@1}}` · USER (texto + 1 imagem): `A imagem é uma grade 3x2 de quadros; os tempos, da esquerda para a direita e de cima para baixo, são {{TIMES}}. Para cada quadro: o texto da legenda/tela é legível? algum texto ou elemento cobre um rosto? quais logos ou marcas você vê (escreva o texto da marca)? a marca d'água do podcast no canto superior esquerdo está visível?` · Esquema `{frames:[{t, text_legible, face_covered, logos_seen:[str], watermark_visible, notes}]}`; validador: `t` ∈ enviados; qualquer `logos_seen` diferente de Double Coverage = AVISO `llm_logo_visto` para o humano conferir o quadro (visão alucina; nunca bloqueia sozinha).

### 10.16 `json_repair.fix.v1.md`
SYSTEM: `Você conserta JSON. Não mude o conteúdo, só a forma. {{include:saida_json@1}}` · USER: `Texto com JSON quebrado:\n{{BROKEN}}\nErros do validador:\n{{ERRORS}}` · esquema = o da tarefa original (passado como `SCHEMA`). Temperatura 0.

### 10.17 `ping.hello.v1.md`
USER: `Responda exatamente com: {"ok": true}` · esquema `{ok: boolean}`.

---

## 11. Fatias de implementação (12)
Regra do executor: ao fim de cada fatia, `py -3.12 -I -X utf8 app/run.py test` verde, `prompts-check` sem ERRO (a partir da 2), `graphify` não se aplica (não há `graphify-out/`), e atualizar `app/ARCHITECTURE.md` (seção nova "Swarm de análise (OpenRouter)") no MESMO passo. Registro em `runs/registro.jsonl` para runs reais [E: princípio 5].

| # | fatia | arquivos | verificação | aceitação medível | rede (chamadas) |
|---|---|---|---|---|---|
| 1 | **Fio inteiro**: env + redator + transporte + cliente + cache + ledger + log + catálogo mínimo + prompt_store mínimo + `taste_judge` como tarefa avulsa | `llm/{envfile,redact,transport,client,cache,budget,calllog,catalog,jsonfix,prompt_store}.py`; `app/prompts/{taste_judge.grade.v1.md, ping.hello.v1.md, _fragments/{anti_alucinacao,saida_json}.v1.md, _schemas/{taste_grades,ping}.schema.json}`; `app/config/routing.json` (do draft); `cli.py`: `llm-models-refresh`, `llm-ping`, `llm-budget`, `llm-task`; `.gitignore` += `.llm/`; `.env.example` += linhas de 7.1; testes 1–12 de 7.4 | `app/run.py test`; `llm-models-refresh`; `llm-ping --chat`; `llm-task taste_judge` 2x | testes verdes sem rede; catálogo lista 11 utilizáveis e 2 banidos; ping 200; `taste_judge` grava `taste_grades` com 17 itens; **2ª execução: 0 requisições, `cache_hit: true` no log**; nenhum arquivo contém a chave (`Select-String -Path .llm,Campanhas -Pattern 'sk-or-' -List` vazio) | **3** (GET /key não conta [H]; 1 ping + 1 taste + 0) |
| 2 | Prompts centralizados completos + migração | `prompt_store.py` completo; `app/prompts/` com todos os fragmentos de 10.1, `moment_scout.discover.v1.md` (migrado) e `index.json`; `moments/llm.py` usa o store; remover `app/factories/moments/prompts/` (mover, não apagar à toa: o arquivo vira o v1 central); `.claude/skills/clip-preflight/SKILL.md` aponta para o fragmento; `cli.py prompts-check`; `test_prompts.py` (5.6) | `prompts-check`; `llm-prepare` numa run nova; testes | sha1 do prompt renderizado = golden; `llm-prepare` gera `prompt.md` byte-idêntico ao de `runs/20261130-025309_llm/prompt.md` [E]; teste de prompt inline verde | 0 |
| 3 | Contrato `factory/1` + registro + 2 factories de código | `swarm/{factory,registry,context,fusion}.py`; `agents/taste_judge/` (migra a tarefa da fatia 1), `agents/moment_fuser/`, `agents/script_builder/`; `cli.py factories-list`, `factory-run` | `factories-list`; teste de fusão (caso 14) | 3 factories listadas com camada/kind; fusão determinística (2 execuções = mesmo sha1); factory com `factory.json` inválido gera erro claro e não derruba as outras | 0 |
| 4 | Roteador completo + política de erro + reparo de JSON | `router.py`, `routing.generated.json`, `jsonfix.repair`, política 6.3 no cliente; testes 5–10, 13 | testes; `llm-task taste_judge --model <sem RF>` | fallback real comprovado em teste mockado; H5/H6 respondidas e anotadas em `routing.json` (`notes`) | **2** (1 modelo com `json_object`, 1 com `reasoning`) |
| 5 | Benchmark interno | `bench/{runner,gold}.py` (em `llm/`), `app/tests/fixtures/critic_gold.json` (6.5), prompts `cold_viewer.critique.v1.md` (+ `espectador_frio`, `exemplo_c22`, `exemplo_c14`, `regras_campanha`, `ids_nao_segundos`, `regra11`), `cli.py llm-bench` | `llm-bench --dry` (mostra 30); depois `llm-bench` | `runs/models_bench/<data>.json` com 10 modelos x 3 tarefas, `json_ok`, latência, erros; `routing.generated.json` reordenado pelo score; relatório diz quem foi banido de qual tarefa | **30** (+3 com `--allow-vision` se o usuário permitir). **Ocupa o dia no nível de 50.** |
| 6 | F1 + F2: mapa + descoberta em ensemble + fusão + gosto | `agents/{episode_mapper,moment_scout}/`, prompts 10.2/10.3 v2, esquemas | `factory-run` encadeado numa run `_swarm`; `blind` e `eval` sobre a run | `moments.json` (`moments/1`, method swarm) válido por `validate_moments_doc` [E]; >= 5 momentos; `eval` roda; `blind` gera o julgamento cego com a run swarm + heurística; `clip --moment m001 --run <swarm> --preflight-only` funciona | **~6** (1 mapa + 3 scouts + 1 gosto + 1 reserva) |
| 7 | F3: crítico frio + debate | `agents/{cold_viewer,moment_fixer}/`, `swarm/debate.py`, prompt 10.6 | run da fatia 6 + F3; teste 15 | `cold_review` para top-8; override do código funcionando (teste); no gabarito do bench, o par escolhido acerta g1 e g2; `gates/G1.md` gerado | **~8** |
| 8 | Orquestrador: grafo, estado, retomada, orçamento, portões | `swarm/{graph,orchestrator,status,gates}.py`, `app/config/pipeline.json`, `cli.py pipeline`, `pipeline-status`, `pipeline-approve` | `pipeline --from F1 --to F3 --dry`; depois sem `--dry` sobre a run da fatia 7; matar no meio e `--resume` | `--dry` = 0 rede e conta certa; rerun completo = **0 requisições** (tudo cache); `--max-calls 3` para em `budget_wait` com mensagem de retomada; G1 bloqueia F4 até `pipeline-approve` | **0** |
| 9 | F4: criação | `agents/{hook_writer,title_copywriter,cards_planner,broll_scout}/`, prompts 10.7, 10.8, 10.10, 10.11; nó de código `clip_spec` (chama `cmd_clip` com `--spec-only` e grava clip.json com `hook`, `title`, `cta_question`, `split_cards`/`split_images`) | `pipeline --from F4 --to F4 --clip C24` após G1 | clip.json válido; `clip --preflight-only` sem ERRO de compliance/cartões; 3 hooks, >= 2 títulos e 1 CTA válidos | **~4 por clipe** |
| 10 | F5 + G2 + render: revisão e primeiro MP4 do swarm | `agents/{rules_reviewer,storyboard_reviewer,title_judge}/`, `cold_viewer` modo preflight, prompts 10.9, 10.13, 10.14; nós `render` e `clip_score` | ponta a ponta: novo momento (não C01–C23) → `cuts/C24/split-cards-a.mp4` | `gates/G2-C24.md` completo; o agente principal roda o `/clip-preflight` lendo o G2 (obrigatório [E: CLAUDE.md]); MP4 sai com 0 ERRO de pré-voo, -14 ±1 LUFS, `clip-score` gravado; título escolhido passa `compliance` | **~5** |
| 11 | F7 visão (atrás de flag) | `agents/vision_check/`, nó de código `contact_sheet` (ffmpeg, 6 quadros 270x480, `-map_metadata -1`), prompt 10.15 | `pipeline --from F7 --to F7 --clip C12 --allow-vision` (só com OK do usuário) | `vision_review` cita a camiseta/[patrocinador] na `standard-a` do C12 (gabarito) ou o relatório registra que o modelo não viu; nunca bloqueia | **1–3** (só se permitido) |
| 12 | F8 aprendizado + LAB visual | `agents/outcome_learner/` (código: cruza `taste_grades` x `rotulos` x `publicados.csv`; atualiza `models_bench` com `source: outcomes`), `agents/visual_planner/` (`--lab`), prompt 10.12 | `factory-run outcome_learner`; `pipeline --lab` no C23 | `learn_report.md` com MAE da previsão de gosto contra as notas novas; `visual_plan` do LAB passa `advanced.validate` | **0** (+~2 no LAB) |

**Orçamento real do executor (créditos curtos):** fatias 1–4 = ~5 chamadas OpenRouter; fatia 5 = 30; 6–10 = ~23 para o 1º clipe. Total até o primeiro MP4 do swarm: ~58 requisições = 2 dias no nível de 50, ou 1 dia com 1000. O executor deve usar `--dry` e testes mockados antes de qualquer chamada real e nunca rodar o bench duas vezes no mesmo dia sem `--reps` pedido.
**Ordem que sempre deixa algo funcionando:** 1 (tarefa real cacheada) → 2 (nada quebrou no llm-prepare) → 3 (factories) → 4 (resiliência) → 5 (ranking real) → 6 (momentos usáveis por `clip`) → 7 → 8 (pipeline retomável) → 9 → 10 (MP4) → 11 → 12. Se o orçamento acabar entre 6 e 10, o fluxo manual atual (llm-prepare/subagente, `clip`, `render`) continua intacto.

---

## 12. Riscos e perguntas

### 12.1 Riscos (com mitigação já no plano)
| # | risco | mitigação |
|---|---|---|
| R1 | **Volume x 50/dia**: 1 episódio + 3 clipes já consomem ~42; um erro em cascata (429/5xx contando [H1]) queima o dia. | Ledger + `--dry` + `--max-calls` + `degrade_order` + cache; retry curto; pedir US$10 (12.2). |
| R2 | **Modelos somem/mudam** (catálogo muda toda semana; 4 dos 11 têm < 2 meses [E: `created`]). | Roteamento por capacidade; `models-refresh` com diff e AVISO quando tarefa fica com < 2 candidatos; bench semanal; nada de id no código. |
| R3 | **Privacidade**: provedores grátis podem reter/treinar com os prompts [E F9]; `data_collection: deny` pode zerar os grátis [E F8]. | Só transcrição pública + textos do clipe saem; redator bloqueia segredo/caminho/e-mail; visão só com flag; decisão do usuário sobre o toggle da conta. |
| R4 | **Alucinação** (pessoa inventada, número que não foi dito, uid inexistente, `say` que não existe). | IDs validados; `say` literal; números do título conferidos na fala; `people` cruzado com a transcrição; LLM nunca remove achado de código. |
| R5 | **Crítico permissivo** (diz PASSA sempre) ou **paranoico** (AJUSTAR sempre). | Gabarito 6.5 com recall de AJUSTAR exigido; 2 críticos de vendedores diferentes; fusão conservadora; humano no G2 com o `/clip-preflight`. |
| R6 | **Gosto do usuário é instável** (C01/C03: nota 0 no cru, maiores views depois) [E]. | `taste_judge` é só desempate/sinal; excluídos do gabarito; F8 recalibra com `publicados.csv`. |
| R7 | **Qualidade em português** dos modelos grátis [H7]. | A/B de idioma no bench quando houver 1000/dia; saída de tela sempre em inglês. |
| R8 | **Regra 11 mal interpretada pela Reach** ("seleção por IA" ≠ "vídeo gerado por IA" [E: REGRAS "Impacto"]); textos de tela escritos por LLM. | Tudo que vai à tela é texto curto revisado no G2 + `compliance`; nada de imagem/voz; `visual_planner` só LAB. Ver pergunta P4. |
| R9 | **Dependência de provedor único (OpenRouter)**. | Contrato de cliente isolado (`transport` injetável); fluxo manual atual (subagente) continua funcionando como fallback humano. |
| R10 | **Latência** de modelos com raciocínio alto (minutos) e timeouts. | timeout 180 s nas tarefas grandes; paralelismo de rede (3) só entre nós independentes; cache. |
| R11 | **Mapa do episódio errado contamina F2** (capítulo kind=ad errado esconde um momento bom). | Validador com cobertura e `SPONSOR`; o scout recebe o mapa como sugestão ("pode discordar"), e a heurística/legado continuam no julgamento cego. |
| R12 | **Engenharia demais** (17 factories para 1 episódio). | 4 são código; ordem das fatias entrega valor já na 6 (momentos usáveis); o plano B [E: processo-replicavel-B] pede gatilho para generalizar: se após 2 episódios o swarm não vencer o método C manual no julgamento cego, congelar F4/F5 e manter só F1–F3. |

### 12.2 Perguntas que só o usuário decide
- **P1. Comprar US$10 de crédito?** Sobe de 50 para 1000 req/dia nos modelos `:free` [E F3] (o crédito não é gasto pelos `:free`, só desbloqueia o limite; saldo negativo bloqueia). Sem isso: bench ocupa 1 dia e o ritmo é ~3 clipes/dia. **Minha recomendação: sim.**
- **P2. Privacidade da conta:** ligar "Enable free endpoints that may train on inputs" em https://openrouter.ai/settings/privacy? Sem isso, parte (talvez todos) dos grátis pode não responder [H]. O que sai é só a transcrição pública e textos do clipe. A fatia 1 descobre na prática (o `llm-ping` vai falhar com 404/“data policy” se precisar).
- **P3. Visão:** permitir contact sheets (6 quadros pequenos do clipe pronto) para modelos de visão grátis (F7, fatia 11)? Padrão: NÃO.
- **P4. Regra 11:** confirmar com a Reach (já pendente para o `advanced-papel`) que texto de tela/título sugerido por LLM e revisado por humano não conta como "conteúdo gerado por IA". Até lá: `visual_planner` só LAB; hook/título/cartões são revisados no G2.
- **P5. Ensemble:** com 1000/dia, subir para 5 scouts e 3 críticos? (Mais votos, mais 4 chamadas por episódio.)
- **P6. Quantos clipes por episódio** a meta diária deve suportar (define `top_k` do crítico e o orçamento do F4–F5)?
