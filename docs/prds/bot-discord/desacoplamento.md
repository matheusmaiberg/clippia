# Arquitetura desacoplada — Bot Discord de consulta (documento de desacoplamento)

**Arquivo:** `docs/prds/bot-discord/desacoplamento.md`
**Status:** proposto para análise do usuário (2026-12-29) — fecha o desenho antes de retomar qualquer runtime
**Irmãos:** PRD `prd.md` (requisitos/aceite) · arquitetura canônica `docs/planejamento/arquitetura/25-bot-discord-e-servidor-consulta.md`
**Origem:** rascunho do agente do repo → crítica do Gemini no chat "Bot de Clipes" (conta pessoal, 2026-12-29) → reconciliação abaixo (aceito/rejeitado com evidência). Modo de produção: repo escreve, Gemini critica, usuário decide.

> **Decisão pendente do usuário (Q6 do PRD):** qual runtime ativo depois deste contrato fechado — Python/VPS (bot já pronto) ou TS/Cloudflare Workers (porta iniciada e **pausada**). Este documento existe para essa decisão não reescrever regra de negócio.

---

## 1. Princípios

1. **Core puro, zero IO:** parsers, regras de débito/elegibilidade, roteamento de intenção e montagem de payloads JSON do Discord são funções puras (entrada → decisão/payload). Nenhum import de Discord, SQLite/D1 ou Cloudflare no core.
2. **Ports & Adapters (4 portas):** `ShelfStore`, `LedgerStore`, `DiscordOut`, `Clock`. Trocar Workers↔VPS ou D1↔SQLite troca adaptador, não regra.
3. **Contrato de handoff antes do runtime:** Publicador gera `index.json` + `<slug>/atual.json` + `heartbeat.json` (por último). O servidor consome o contrato, nunca a prateleira viva do Windows.
4. **1 runtime ativo:** não manter Python e TS pela metade. Adaptadores dos dois lados podem coexistir escritos, mas só um roda.
5. **Estado de UI no banco, não na sessão:** `thread_id` e paginação (no `custom_id`) sobrevivem a restart em qualquer runtime.

## 2. Mapa (blocos)

```
                         WINDOWS (operador)                SERVIDOR (runtime a decidir)
 ┌──────────────────────────────────────────────┐      ┌───────────────────────────────────────────────┐
 │ COLETA (intocada)                            │      │ ADAPTADOR DE ENTRADA                         │
 │  tick/collect/login ──► prateleira local     │      │  Gateway discord.py  OU  Worker HTTP         │
 │        data/campaigns/<slug>/.clippia/...    │      │        │ traduz p/ InteractionIntent         │
 │ PUBLICADOR + CONTRATO HANDOFF                │      │        ▼                                   │
 │  snapshot() ──► index.json (resumo)          │      │ CORE PURO (zero IO)                        │
 │               <slug>/atual.json (atômico)    │      │  route(intent, leituras) ──► plano de efeitos│
 │               heartbeat.json (POR ÚLTIMO)    │      │  decideCharge / freeEligible / builders JSON │
 └──────────────────┬───────────────────────────┘      └──────┬───────────┬───────────┬──────────────┘
                    │  SCP :ro  OU  R2/S3 PUT                 │           │           │
                    ▼                                         ▼           ▼           ▼
              HANDOFF (contrato)                  ShelfStore  LedgerStore  DiscordOut   Clock
              shelf/index.json                            FS:ro|R2   SQLite|D1   REST|Gateway  relógio
              shelf/<slug>/atual.json                                   ▲
              shelf/heartbeat.json              PAGAMENTO PLUGÁVEL ─────┘ (manual_tx hoje; webhook depois)
                                              HEALTH: HealthScheduler (loop|Cron) lê heartbeat via ShelfStore
```

As **14 camadas transversais (§3A)** envolvem core+portas sem pertencer a nenhum runtime: Dados roda atrás das portas, Avisos/Guard/i18n/Codec são funções puras do core estendido, Log/Fila/Mensagens/Cache/Scheduler são portas+adaptadores (mock inline/in-memory primeiro), Config/Erros/Validação/Retry são fronteiras nomeadas. Nada muda no diagrama acima — as camadas são o detalhamento interno de Core e Adaptadores.

## 3. Blocos e suas funções

### 3.1 Coleta (Windows, intocada — dono: `arquitetura/22` + `23 §1`)

Não conhece Discord, servidor nem contrato de handoff. Só produz a prateleira local.

| Função | Assinatura | Efeito |
|---|---|---|
| `collect` | `(url) → Campaign` | grava campanha em `data/campaigns/<slug>/` |
| `tick` | `() → TickResult` | discover+refresh com tetos (`settings/scraper.yaml:10-12`) |
| `login` assistido | `() → sessão` | renova perfil `data/browser-profile` quando expira |

### 3.2 Publicador + Contrato Handoff (Windows → servidor)

Publicador e contrato são **uma** peça (correção do Gemini ao rascunho de 2 módulos: contrato é schema, não código).

**Sequência obrigatória de publicação** (atômica por arquivo, ordem fixa):
1. `<slug>/atual.json` de cada campanha (temp + rename / PUT completo)
2. `index.json` (resumo pré-calculado — evita listar 57 objetos por clique)
3. `heartbeat.json` **por último** — só o heartbeat fresco sinaliza "publicação completa e sã"

| Função | Assinatura | Efeito |
|---|---|---|
| `snapshotLocal(root)` | `(Path) → list[RawSnapshot]` | lê `atual.json` locais tolerante a erro |
| `buildIndex(snapshots)` | `(list) → IndexEntry[]` | resumo puro (ver §4) |
| `publish(destino)` | `(ShelfWriter) → PublishReport` | escreve na ordem acima; falha no meio = heartbeat velho (alerta), nunca falso-são |
| `heartbeat(browser_ok, total)` | `(bool, int) → Heartbeat` | `{ts, browser_ok, total_campanhas}` |

`ShelfWriter` é adaptador: FS (`:ro` via SCP) · R2 (S3 PUT) · HTTP POST. O Publicador não conhece o destino concreto.

### 3.3 Core puro (o ativo que não se reescreve)

Recebe **intenção normalizada** (adaptador traduz Gateway ou HTTP p/ cá) + leituras já feitas via portas, devolve **plano de efeitos** (payloads JSON + chamadas de porta a executar). Zero IO, zero import de runtime — testável com fakes.

| Função | Assinatura | Regra |
|---|---|---|
| `parseEntry(data, slugHint)` | `(unknown, string) → CampaignEntry` | tolerante: campo ausente/`null` = default vazio |
| `parseClip(data)` | `(unknown) → Clip` | idem |
| `humanizeWarnings(ws)` | `(string[]) → string[]` | `episodes/hashtags_missing` viram aviso; top10 vira "só N clips"; `locale_ptbr` some |
| `ageLabel(captured_at, now)` | `(string, Date) → string` | "Updated Xh ago" (EN, UTC ISO quando precisar de data) p/ card do usuário |
| `accountAgeDays(userId, now)` | `(string, Date) → number` | idade por snowflake (HTTP Interactions não trazem `created_at`) |
| `freeEligible({accountAgeDays, hasRequiredRole, minDays, requiredRoleId})` | `(…) → bool` | trava **só das grátis** (Q5); pago nunca passa aqui |
| `decideCharge({clipsCount, credits, freeUsed, eligibleFree})` | `(…) → "paid" \| "free" \| "none"` | debita **só** com `clipsCount ≥ 1` (RF6); 0/erro = `none` |
| `route(intent, view)` | `(InteractionIntent, CoreView) → Effect[]` | roteia `custom_id`; monta embeds/selects/botões como JSON puro |
| `buildResultPayload(entry, {page, platform, balance, now})` | `(…) → ResultPayload` | fatia clips, avisos humanizados, rodapé de idade/saldo |
| `campaignOptions(indexEntries, page)` | `(IndexEntry[], int) → SelectOption[]` | ≤25/página p/ Select do Discord |
| `resultComponents(payload, ownerId)` | `(ResultPayload, string) → ComponentJSON[]` | `pf:{slug}:{owner}`, `pgprev/pgn:{slug}:{page}:{owner}` |

`InteractionIntent = { kind: "component"\|"modal", customId, values[], userId, memberRoleIds[], channelId, messageRef? }` — é a única forma de entrada do core nos dois runtimes.

### 3.4 Portas (contratos mínimos) e adaptadores

| Porta | Funções (assinatura) | Adaptador A (Python/VPS) | Adaptador B (TS/Workers) |
|---|---|---|---|
| `ShelfStore` | `getIndex() → IndexEntry[]` · `getCampaign(slug) → CampaignEntry\|null` · `getHeartbeat() → Heartbeat\|null` | FS em volume `:ro` (`pathlib`) | R2 (`get/list` em `shelf/`) |
| `LedgerStore` | `ensureUser(userId)` · `getBalance(userId) → {credits, freeUsed, threadId}` · `consumeCredit(userId) → "paid"\|"free"\|null` · `registerPayment({userId, packPrice, credits, txHash}) → {paymentId}` (duplicado = erro nomeado) · `getPayment(paymentId)` · `approvePayment(paymentId) → {ok, creditsAdded}` (idempotente) · `setThreadId(userId, threadId)` · `recordQuery(userId, slug, debited)` | SQLite WAL | D1 (mesmo SQL) |
| `DiscordOut` | `reply(intent, payload)` · `followup(intent, payload)` · `editMessage(ref, payload)` · `sendToChannel(channelId, payload)` · `sendToThread(threadId, payload)` · `createPrivateThread(channelId, name) → threadId` | discord.py (Gateway) | REST API v10 via `fetch` (Workers) |
| `Clock` | `now() → Date` · `nowIso() → string` | `datetime.now(utc)` | `new Date()` |

Regra de ouro (Gemini, aceita): o core decide; o adaptador executa. Nenhum import de lib de runtime dentro do core. No Python atual, `bot.py` mistura core+adaptador nas views — a separação acima é o refator alvo **antes** de qualquer porta de runtime (senão porta-se a mistura).

### 3.5 Pagamento plugável (atrás de `LedgerStore`)

`manual_tx` (MVP): modal tx-hash → `registerPayment` (pending) → mensagem no canal do operador com botão `approve:{paymentId}` (**payment_id curto**, não o tx_hash inteiro no `custom_id` — correção do Gemini: tx de 66 chars + prefixo ameaça o limite de 100) → operador confere on-chain → `approvePayment(paymentId)` idempotente. Futuro `webhook_gateway`: mesma interface, `approvePayment` chamado pelo webhook verificado — o core não muda.

### 3.6 Health (heartbeat)

`HealthScheduler.tick()`: lê `getHeartbeat()`; se `browser_ok=false` ou `ts` >3h → efeito `sendToChannel(LOG, alerta)` + banner de stale no painel (via `route`). Adaptadores: loop `asyncio` (VPS) ou Cron Trigger (Workers). Stale **por campanha** nunca alerta o operador — é só selo no card (`ageLabel`).

## 3A. Camadas transversais completas (14 — tudo separado, mesmo mock/sem uso inicial)

Decisão do usuário (2026-12-29): **separar absolutamente tudo em camadas, mesmo mocks e mesmo que não usemos no início.** Nada aqui é YAGNI-cortado: cada camada existe como contrato + adapter mock/inicial, e ganha adapter real quando o runtime/infra pedir. Desenho discutido com o Gemini (rodada "generoso, sem cortes") e reconciliado; função-chave de cada camada no sumário do §3A.15.

Regra de fronteira entre duas camadas irmãs (do Gemini, aceita): **evento de Mensagens é passado** ("aconteceu", 0..N ouvintes reagem) × **job de Fila é imperativo** ("faça, com retry/DLQ", exatamente 1 worker executa). Misturar os dois é o vazamento clássico.

### 3A.1 Dados (`repositories/` + DTOs + schema do adaptador)

- **Faz:** persistência por repositório atrás das portas, mapeamento linha↔DTO imutável, transações dos passos compostos, schema/migrações do adaptador. Core só enxerga DTOs primitivos/tipados.
- **Não faz:** regra de negócio, texto de UX (i18n EN), Discord/HTTP.
- **Funções:** `UserRepo.ensure(userId)`, `UserRepo.get/setThreadId`, `LedgerRepo.consumeAtomic(userId, creditsCost) → ConsumeResult`, `PaymentRepo.createPending({userId, pack, txHash}) → {paymentId, created}` (trava `tx_hash UNIQUE`), `PaymentRepo.approveIdempotent(paymentId, operatorId)`, `AuditRepo.append(entry)` (append-only: sem UPDATE/DELETE), `UnitOfWork.runInTransaction(fn)` (capacidade do adaptador; D1 pode implementar sequencial idempotente onde transação interativa não existe).
- **Contrato:** entrada DTOs primitivos → DTOs tipados ou erros nomeados (`ConflictError`/`NotFoundError` da camada Erros).
- **Adapters:** mock `InMemoryDataStore` · inicial SQLite WAL (`db.py`) · futuro D1 (mesmo SQL) / Postgres.
- **Status atual:** parcial — `Ledger` Python (`db.py`) e `Ledger` TS (`db.ts`) implementam as operações diretas das portas sem camada Repository/DTO formal nem `UnitOfWork`.

### 3A.2 Avisos (`notices/`)

- **Faz:** traduz fatos brutos em catálogo tipado `Notice{code, severity: info|warn|block, audience: user|operator|both, params}` — sem IO, sem o objeto cru do banco/job.
- **Não faz:** lê banco, monta embed/botão, escreve texto final (texto é da i18n, via `code+params`).
- **Funções:** `mapNotices(ctx) → Notice[]` (pura), `filterByAudience(notices, audience)`, `hasBlocking(notices)`.
- **Contrato:** entrada = `NoticeContext` DTO puro montado pelo orquestrador do core: `{crWarnings[], clipsCount, hasEpisodes, capturedAt/ageHours, balance, freeRemaining, heartbeatOk, heartbeatAgeHours}`. Saída codes: `TOP10_UNAVAILABLE`, `NO_CLIPS`(block), `EPISODES_MISSING`, `HASHTAGS_MISSING`, `CAMPAIGN_STALE`, `HEARTBEAT_STALE`, `LOW_BALANCE`(block), `FREE_INELIGIBLE`(block). Texto final só via i18n **EN** (`code+params` → `en.json`); Avisos nunca emite string localizada.
- **Adapters:** mock/inicial = função pura no core (nenhuma infra) · futuro = catálogo/severidades em config externa sem deploy.
- **Status atual:** parcial — `humanizeWarnings()` (Python `bot.py`, TS `payload.ts`) devolve strings soltas; falta o catálogo `Notice` tipado.

### 3A.3 Log (observabilidade: OpsLog + Audit + Metrics)

- **Faz:** três canais separados — OpsLog estruturado (debug técnico), Audit imutável de negócio, Metrics (contadores/latência) — com redação automática.
- **Não faz:** altera fluxo, engole erro sem propagar, contém texto de UX.
- **Funções:** `OpsLog.info/warn/error(msg, {correlationId, layer, code, meta})`, `AuditLog.record(entry)` (delega ao `AuditRepo.append`), `Metrics.inc(name, tags?)`, `Metrics.timing(name, ms, tags?)`, `redact(payload)` (mascara token/authorization; tx_hash só parcial).
- **Contrato:** tudo JSON serializável; **toda** linha carrega o mesmo `correlationId` nascido na borda e propagado por JobEnvelope e DomainEvent (corta o vazamento "correlação some no worker").
- **Adapters:** mock `NoopSink` · inicial `StdoutJsonSink` + `DiscordOperatorChannelSink` (só WARN/CRITICAL; textos EN via i18n, canal `#operator-logs`) · futuro OTEL/Loki/Logpush.
- **Status atual:** Audit parcial existe (`queries_log` + `record_query`); OpsLog é `print` mínimo no `on_ready`; sem correlation_id/metrics/redact.

### 3A.4 Fila (`queue/`)

- **Faz:** execução assíncrona de jobs serializáveis com idempotência, tentativas, backoff e DLQ.
- **Não faz:** regra de negócio, embed, HTTP síncrono esperando o job.
- **Funções:** `Queue.enqueue(job) → {jobId, deduplicated}`, `Worker.register(type, handler)`, `Worker.processNext()`, `DLQ.push(job, reason)`, `DLQ.list()`.
- **Contrato:** `JobEnvelope<T> = {jobId, type, payload, idempotencyKey, correlationId, attempt, maxAttempts, createdAt}`. Tipos: `disc.result` (entregar após defer), `payment.notify` (canal do operador), `notice.alert`, `thread.archive`, `health.check`, `publish.shelf` (lado Windows), `webhook.process` (futuro gateway).
- **Adapters:** mock/inicial **`InlineSyncQueue`** (executa já no mesmo processo, mas atravessando o contrato de envelope/idempotência — sem infra no MVP) · futuro Cloudflare Queues / Redis.
- **Status atual:** nenhuma fila explícita — chamadas diretas síncronas nos adapters de entrada (equivalente comportamental ao inline, sem o contrato).

### 3A.5 Mensagens (`events/` + builders)

- **Faz:** desacopla fato ocorrido (evento interno versionado, **sem objeto Discord**) de composição **EN** e de entrega.
- **Não faz:** emissor importa Discord; builder faz IO/decide cobrança; `DiscordOut` conhece regra de crédito.
- **Funções:** `EventBus.publish(event)`, `EventBus.subscribe(type, handler)`, `MessageBuilder.buildQueryCard(data, notices, texts) → OutboundMessage`, `buildOperatorAlert(event, notices, texts)`, `buildPanel(balance/notices)` etc. Builders consomem só `t(key, params, "en")`.
- **Contrato:** `DomainEvent.v1` = `{type, correlationId, ...dados}` — nomes **EN**: `QueryCompleted{userId, slug, clipsCount, creditsCharged, balanceAfter}`, `PaymentRegistered{paymentId, userId, txHashMasked}`, `PaymentApproved{paymentId, creditsAdded, operatorId}`, `HeartbeatStale{ageHours, browserOk}`, `PublishCompleted{totalCampaigns, publishedAt}`. Saída neutra `OutboundMessage{title, body, fields[], buttons[], selects[], footer}` traduzida pelo `DiscordOut`.
- **Adapters:** mock `InMemoryEventBus` + console · inicial builders puros já existentes (`buildResultPayload`) · futuro REST/Gateway/Webhook-out.
- **Status atual:** metade (b) parcial existe (builders puros); (a) EventBus não existe.

### 3A.6 Config / Secrets

- **Faz:** ler/validar/tipar ambiente na inicialização, **fail-fast**; segredos só aqui.
- **Não faz:** importar no meio de lógica pura; ler arquivo de campanha.
- **Funções:** `loadConfig(env) → AppConfig`, `getSecret(key)`.
- **Adapters:** mock `.env` local · inicial `BotConfig.from_env` (Python) / `Env` bindings (TS) · futuro Secrets/Vault.
- **Status:** TS fechado em §12 (YAML de produto × ENV de ambiente, `src/core/config.ts`); Python ainda lê env solto — migrar p/ o mesmo contrato quando voltar.
- **Configuração desacoplada (decisão do usuário 2026-12-29):** tudo que é **produto** (planos/preço/créditos, grátis, entitlement, paginação, staleness, plataformas, SLA, flags, retenção) mora em **YAML declarativo versionado** (`server/config.yaml`); tudo que é **ambiente** (segredos, IDs de guild/canal/cargo, carteira+rede, URL de site/prateleira, `OPERATOR_IDS`) mora em **ENV** (secret/bindings/`.dev.vars`). Detalhe e precedência em §12.

### 3A.7 Erros

- **Faz:** taxonomia tipada única; códigos estáveis p/ log/teste/UX.
- **Não faz:** loga, formata resposta, vaza stack trace.
- **Funções/tipos:** `DomainError`, `InsufficientCreditsError`, `DuplicateTxError`, `SchemaValidationError`, `RateLimitedError`, `ShelfUnavailableError`; `isDomainError(err)`, `toErrorCode(err)`.
- **Adapters:** mock = classes/tipos puros no core · futuro mapeamento HTTP/Sentry. **Status:** inexistente (exceções genéricas + `SystemExit`).

### 3A.8 Validação

- **Faz:** blindar fronteiras externas (payload CR, tx_hash, URL CR, `custom_id`, heartbeat).
- **Não faz:** corrigir dado corrompido em silêncio — ou descarta com Notice, ou rejeita com erro nomeado.
- **Funções:** `parseSnapshot(raw)` (= `parseEntry`), `validateTxHash(hash)`, `parseCustomId(raw)` (via codec), `isSafeSlug(s)`.
- **Adapters:** mock/inicial validadores puros (pydantic/zod quando houver) · futuro JSON Schema único Python+TS. **Status:** parcial (parse defensivo do shelf; tx só non-empty).

### 3A.9 Cache

- **Faz:** leitura rápida de `index.json`/heartbeat/snapshots quentes.
- **Não faz:** ser fonte da verdade (sempre descartável).
- **Funções:** `cache.getIndex()`, `cache.getCampaign(slug)`, `cache.invalidate(prefix)` (interno: TTL curto ou invalida no `PublishCompleted`).
- **Adapters:** mock `InMemoryTTLCache` (dict/Map) · futuro KV/Redis. **Status:** inexistente — Python relê a prateleira a cada interação.

### 3A.10 Retry / Idempotência (resilience)

- **Faz:** política de backoff + registro de chaves fora do ledger.
- **Não faz:** decidir recuperabilidade sem a camada Erros.
- **Funções:** `withRetry(fn, {attempts, baseDelayMs})`, `checkAndMark(key, ttlSec) → bool`.
- **Adapters:** mock in-memory · futuro tabela D1/Redis `SETNX`. **Status:** parcial no ledger (de débito condicional, `tx_hash UNIQUE`, approve por status) — sem `withRetry`/chave genérica.

### 3A.11 Permissões / Rate-Limit (guard)

- **Faz:** elegibilidade das grátis (idade/cargo — só grátis), permissão de operador, cooldown/rate-limit por usuário.
- **Não faz:** SQL, envio de mensagem (devolve decisão; core+DiscordOut respondem).
- **Funções:** `canUseFreeTrial({userId, memberRoleIds}, now) → Decision`, `isOperator(userId)`, `checkRateLimit(userId, action) → Decision`.
- **Adapters:** mock sliding-window in-memory + `OPERATOR_IDS` config · futuro binding de rate-limit/Redis. **Status:** `freeEligible` existe; **cooldown ainda não implementado**; `isOperator` existe no Python.

### 3A.12 Textos / i18n

- **Faz:** todas as strings **EN** (labels, templates de aviso via `code+params`, embeds, canal do operador) fora da lógica. **Produto completamente em inglês** (decisão D17 do PRD): locale único `en`, sem mock/fallback pt-BR.
- **Não faz:** embutir regra dentro de string com concatenação espalhada.
- **Funções:** `t(key, params, locale="en") → string` (parâmetro mantido p/ expansão futura sem refactor).
- **Adapters:** mock/inicial dicionário `en.json` em memória · futuro outros locales só se o produto pedir. Formatação: datas ISO UTC / "Updated Xh ago", números com milhar `,` e decimal `.` (`$5.00`, `1,250 views`). **Status:** inexistente — strings hardcoded PT-BR nos builders/handlers atuais, migrar p/ EN na retomada (C3b).

### 3A.13 Serialização (codec)

- **Faz:** `custom_id` (limite 100 chars), JSON seguro, datas ISO UTC.
- **Funções:** `encodeCustomId(action, args)`, `decodeCustomId(raw) → {action, args} | null`, `safeJsonParse(raw)`.
- **Adapters:** mock/inicial codec puro `v1:<action>:<args...>` · futuro compactado se faltar espaço. **Status:** parcial — formatos montados à mão (`camp:{page}`, `pg:{slug}:{page}:{owner}`, `approve:{tx}`) sem codec central; `approve` migra p/ `payment_id` (D14).

### 3A.14 Agendamento (scheduler)

- **Faz:** disparar rotinas periódicas **enfileirando job/publicando evento** (nunca executando a lógica inline do disparo).
- **Funções:** `registerCron(name, expr, jobType)`, `onTick(name)` (adaptador).
- **Adapters:** mock loop local/`asyncio` · futuro Cron Trigger (Workers)/systemd timer. Usos: `health.check` horário, `thread.archive` >48h, backup diário. **Status:** inexistente.

### 3A.15 Sumário — função-chave por camada

| Camada | Função-chave |
|---|---|
| Coleta / Publicador+Contrato | `tick()` / `publish()` (index → snapshots → heartbeat por último) |
| Core | `route(intent, view) → Effect[]` |
| 1 Dados | `consumeAtomic()` · `createPending()` · `approveIdempotent()` · `AuditRepo.append()` |
| 2 Avisos | `mapNotices(ctx) → Notice[]` |
| 3 Log | `OpsLog.*(correlationId)` · `AuditLog.record()` · `Metrics.inc/timing()` · `redact()` |
| 4 Fila | `Queue.enqueue(JobEnvelope)` · `Worker` · `DLQ` |
| 5 Mensagens | `EventBus.publish(DomainEvent.v1)` · `MessageBuilder.* → OutboundMessage` |
| 6 Config | `loadConfig(env)` fail-fast |
| 7 Erros | `DomainError` · `toErrorCode()` |
| 8 Validação | `parseSnapshot()` · `validateTxHash()` · `parseCustomId()` |
| 9 Cache | `getIndex/getCampaign` com TTL + `invalidate(prefix)` |
| 10 Retry/Idempotência | `withRetry()` · `checkAndMark()` |
| 11 Guard | `canUseFreeTrial()` · `isOperator()` · `checkRateLimit()` |
| 12 i18n | `t(key, params, locale)` |
| 13 Codec | `encodeCustomId/decodeCustomId` (≤100 chars) |
| 14 Scheduler | `registerCron(name, expr, jobType)` |

**Reconciliação com a proposta do Gemini:** `UserRepo.ensure(userId, accountAgeOk)` rejeitado de novo — idade é regra do Guard/Core via snowflake+`Clock`, não parâmetro do repositório. Severidades do catálogo são `info|warn|block` (nossas), com os `code`s dele.

## 3B. Subdesacoplamentos (interface segregation — subunidades por camada)

Decisão do usuário (2026-12-29): **desacoplar ainda mais, em subunidades**, discutido com o Gemini. Regra: subunidade só existe com fronteira real (troca de adapter, regra pura separada, ou dependência invertida); as 4 micro-fragmentações sem fronteira foram **fundidas** na reconciliação (§3B.4).

### 3B.1 Ports pequenas (substituem as 4 portas grandes do §3.4)

| Porta pequena | Funções | Travar agora? |
|---|---|---|
| `IndexReader` | `getIndex()` | **sim** |
| `SnapshotReader` | `getSnapshot(slug)` | **sim** |
| `HeartbeatReader` | `getHeartbeat()` | **sim** |
| `UserStore` | `ensure(userId)` | **sim** |
| `CreditsStore` | `consumeCredit(userId)` atômico, `getBalance(userId)` | **sim** |
| `PaymentStore` | `createPending(...) → paymentId`, `approveIdempotent(paymentId, operatorId)` | **sim** |
| `ThreadStore` | `getThreadId/setThreadId` | **sim** |
| `AuditStore` | `append(entry)` | mock (stdout/JSONL/tabela simples) |
| `Responder` | `reply/defer/followup` | **sim** |
| `ModalSender` | `showModal(...)` — resposta HTTP distinta de reply | **sim** |
| `Sender` | `sendToChannel/sendToThread` | **sim** |
| `Editor` | `editComponents/editEmbed` | mock→sim no runtime |
| `ThreadOps` | `createPrivateThread/unarchive` | **sim** |
| `InteractionVerifier` | `verifyEd25519(...)` — crítico no HTTP/Workers, inexistente no Gateway | **sim** (só adaptador HTTP) |
| `InstantClock` | `now()`, `nowIso()` | **sim** |

### 3B.2 Subunidades novas/faltantes que o Gemini achou no rascunho

| Subunidade | Onde mora | Função-chave |
|---|---|---|
| `ViewModelMapper` | Core | `toViewModel(snapshot, notices, balance, age)` — handlers nunca passam DTO cru de banco p/ builder |
| `PackageCatalog` | Pagamento (puro) | `getPackage(price)`, lista pacotes/rede — nada hardcoded em handler/adapter |
| `ManifestDiff` | Publicador (puro) | `diffHashes(local, lastIndex)` — só publica o que mudou (banda/escrita) |
| `InteractionVerifier` | DiscordOut (borda) | `verifyEd25519(rawBody, sig, ts)` |

### 3B.3 Mapa de subunidades por camada (nome → função-chave)

| Camada | Subunidades |
|---|---|
| Core | `IntentParser.parseRaw` · `Router.dispatch` · `Policy.decideCharge/canTryFree` · Handlers `Panel/Search/Pagination/Purchase/Approve` · `ViewModelMapper.toViewModel` |
| Publicador | `SnapshotCollector.readLocal` · `ManifestDiff.diffHashes` · `IndexBuilder.buildIndex` · `ShelfWriter.writeAtomic` · `PublishOrchestrator.run` (snapshots → index → heartbeat) |
| Pagamento | `PackageCatalog.getPackage` · `ManualTxAdapter.registerTx` · `WebhookGatewayAdapter.verifyWebhook` **[mock: lança NotImplemented]** · `PaymentNotifier.enqueueApprovalCard` |
| Dados | `UserRepo` · `CreditsRepo` · `PaymentRepo` · `ThreadRepo` · `AuditRepo` · `SchemaMigrations.migrate` · `RowMappers.toDTO` · `UnitOfWork.runInTx` |
| Avisos | `NoticeCatalog.getSpec` · `Classifier.mapNotices` · `NoticePolicy.isBlocking/getTargets` · `NoticeRenderer.renderEn` (via i18n) · `DedupeThrottle.shouldSend` **[mock]** |
| Log | `CorrelationContext.newId/getId` · `Redactor.redact` · `OpsLog.info/warn/error` · `AuditLog.record` · `MetricsRegistry.inc/timing` **[mock]** · Sinks `stdout/discordOp/noop` · `RetentionPolicy.prune` **[mock]** |
| Fila | `JobCodec.encode/decode` · `EnqueuePort.enqueue` · `HandlerRegistry.register/resolve` · `WorkerLoop.runOnce` **[mock inline]** · `DLQStore.push/list` **[mock]** |
| Mensagens | `EventCatalog` (schemas v1) · `EventBus.publish/subscribe` · `Subscriptions.onQuery/onPayment/onStale/onPublish` · Builders `Panel/QueryCard/OperatorAlert/Error` · `OutboundMessage` (DTO) |
| Config | `EnvLoader.load` · `SecretProvider.getSecret` · `ConfigValidator.validate` · `FeatureFlags.isEnabled` **[mock]** |
| Erros | `Taxonomy` (classes **com** `code` próprio) · `ErrorMapping.toNotice/toLog/toHttp` |
| Validação | `SchemaVersions` (atual/index/heartbeat v1) · `Snapshot/CustomId/TxHash/Slug/HeartbeatValidator` |
| Cache | `KeyPolicy.buildKey` · `CacheStore.get/set` · `NegativeCache.markMissing` · `Invalidator.onPublishCompleted` |
| Retry | `RetryPolicy.shouldRetry/nextDelayMs` (puro) · `WithRetry.execute` · `IdempotencyStore.checkAndMark` |
| Guard | `FreeEligibility.evaluate` · `OperatorPermission.evaluate` · `RateLimiter.check` · `CooldownStore.touch/remaining` — todos → `Decision{allow, reasonCode}` |
| i18n | `Catalog` (`en.json`) · `Resolver.t(key, params)` c/ missing-key mode interno · `Formatters.utcDate/usd/number/plural` |
| Codec | `CustomIdCodec.encode/decode` (≤100) · `JsonCodec.safeParse` · `DateCodec.toIso/fromIso` |
| Scheduler | `Registry.register` · `TickSource` (loop/cron) · `MissedRunPolicy.skip` **[mock]** |

### 3B.4 Grafo DAG anti-ciclo (níveis — ninguém importa quem está acima)

0. **Folhas puras:** Erros/Taxonomy · Codec · InstantClock · EventCatalog · NoticeCatalog · OutboundMessage DTO
1. **Base/formatação:** Config · i18n (depende de DateCodec) · Validação (depende de Erros, Codec)
2. **Observabilidade/resiliência:** Log (Config, Clock) · Retry (Erros, Clock) · Cache (Clock)
3. **Dados:** ports pequenas ← implementações (SQLite/D1 + RowMappers + Migrations + UnitOfWork); AuditLog (AuditStore + CorrelationContext)
4. **Regra pura:** Guard · Avisos (NoticeCatalog, i18n) · PackageCatalog
5. **Mensagens/Fila:** EventBus+Subscriptions (EventCatalog, Log) · Fila (Retry, Log, Correlation) · Builders (Avisos, i18n, OutboundMessage)
6. **Core:** IntentParser → Router → Policy → Handlers → ViewModelMapper → Builders
7. **Bordas/boot:** DiscordOut (todos os ports pequenos) · Pagamento adapters · Publicador · Scheduler

Regra de ouro: o `Invalidator` do Cache **não** é chamado pelo Publicador — é uma **Subscription** do EventBus ouvindo `PublishCompleted`. Quem precisa reagir a evento assina; ninguém importa o publicador.

**Fundidas na reconciliação (sem fronteira real):** `ApprovalPolicy` separada → handler Approve chama `Guard.OperatorPermission` direto · `ErrorCodes registry` separado → `code` é propriedade da classe em Taxonomy · `Producer` separado → core/scheduler dependem direto de `EnqueuePort` · `MissingKeyPolicy` separada → modo interno do Resolver `t()`.

**Travar agora vs mock:** travar = ports do §3B.1 marcadas sim. Mock explícito desde já: `AuditStore` (stdout/tabela simples), `WebhookGatewayAdapter`, `DLQStore/WorkerLoop` (inline), `CacheStore/NegativeCache/Invalidator` (in-memory), `FeatureFlags`, `MissedRunPolicy`, `RetentionPolicy`, `DedupeThrottle`, `MetricsRegistry`.

## 4. Contratos de dados

`index.json` (gerado pelo Publicador, lido por `getIndex()` — 1 objeto por clique de Select):
```json
[{"slug":"<uuid>","title":"...","url":"https://contentrewards.com/c/campaigns/<uuid>",
  "captured_at":"2026-12-29T10:00:00+00:00","clips_count":7,
  "platforms":["x","tiktok"],"warnings":["episodes_missing"], "has_episodes":true}]
```
Campos derivados só de chaves confirmadas do `atual.json` real (`external_id, title, url, captured_at, top_clips[], warnings[], episodes`) — nada de `rf20_ok/hashtags` inventado sem fonte confirmada.

`heartbeat.json`: `{"ts": "<iso>", "browser_ok": true, "total_campanhas": 57}` — **sempre por último** na publicação.

`<slug>/atual.json`: payload cru do CR como hoje (schema real medido no PRD §1.1) — contrato não o altera.

## 5. Fluxos (quem chama quem)

1. **Consulta:** Entrada → `route(bot:search)` → `ShelfStore.getIndex` → Select paginado. Select `camp:{page}` → `getCampaign` → `decideCharge` (clips≥1; senão `none` sem debitar) → `LedgerStore.consumeCredit` (se charge) → `getThreadId`/cria via `DiscordOut.createPrivateThread` (+`setThreadId`) → `sendToThread` com `buildResultPayload`+`resultComponents`. Paginação/troca de plataforma: `route(pgprev/pgn/pf)` → novo payload → `editMessage`.
2. **Compra:** `route(bot:buy)` → select pacote → endereço/QR → `pay:{price}` → modal → `registerPayment` → `sendToChannel(LOG, approve:{paymentId})`. Aprovação: `route(approve:{id})` → checa operador → `approvePayment(id)` → `editMessage` desabilitando o botão.
3. **Health:** `HealthScheduler.tick` (cadência do adaptador) → `getHeartbeat` → stale? → alerta no LOG + painel sinaliza stale na próxima abertura.

## 6. Runtime: onde Cloudflare entra (e o que NÃO é lock-in)

| Peça | Núcleo ou adaptador | Lock-in |
|---|---|---|
| Parsers, regras, payloads, roteamento | **Core** | zero |
| `index.json`/`atual.json`/`heartbeat.json` | **Contrato** | zero (pasta local, bucket S3 ou R2) |
| R2 | Adaptador `ShelfStore` (S3-compatível) | baixo |
| D1 | Adaptador `LedgerStore` (SQLite por baixo, mesmo SQL) | baixo |
| Workers + Cron | Adaptador de entrada/agendador (substituível por FastAPI/VPS) | médio |
| Gateway discord.py | Adaptador de entrada alternativo | zero (lib externa) |

**Estado dos adaptadores escritos até aqui (2026-12-29):** Python/VPS — ShelfStore FS lê tudo de uma vez (sem `index.json` ainda), Ledger SQLite completo, DiscordOut **misturado ao core** em `bot.py`; TS/Workers — `shelf.ts` lista R2 inteiro (sem `index.json`), `db.ts` D1 completo, `discord.ts` REST/builders ok, **sem** adaptador de entrada (`index.ts`) e sem core roteador. Ou seja: os dois lados estão pela metade exatamente onde este documento manda separar.

## 7. O que falta fechar antes de retomar runtime (ordem)

| # | Fechamento de contrato | Toca |
|---|---|---|
| C1 | Publicador gera `index.json`; `ShelfStore.getIndex/getCampaign` nos dois adaptadores | Publicador + ShelfStore |
| C2 | `payments.id` curto; `registerPayment → paymentId`; `approve:{paymentId}` (trocar `approve:{tx_hash}` atual) | LedgerStore + route |
| C3 | Extrair core puro (`route/decideCharge` + builders) dos `bot.py`/`index` atuais consumindo só as portas | Core |
| C3b | Camadas transversais como contratos+mocks (§3A): Avisos tipado, Log/Audit, Fila inline, EventBus in-memory, Config/Erros/Validação/Cache/Retry/Guard-cooldown/i18n/Codec/Scheduler — interfaces vazias ou in-memory onde ainda não há infra | Todas as camadas |
| C4 | **Decisão Q6 do usuário:** runtime ativo (Python/VPS valida venda primeiro — recomendação do Gemini — ou TS/Workers) | PRD §11 |

## 8. Pontos do Gemini **não** incorporados como vieram (reconciliação)

- `ensureUser(userId, accountAgeOk)`: rejeitado — idade de conta é regra do core (`accountAgeDays`+`freeEligible` com `Clock`), não do ledger.
- `rf20_ok`/`has_hashtags` no `index.json`: rejeitados por ora — sem fonte confirmada no payload; índice só com campos derivados de chaves reais (§4).
- "Termine o Python primeiro": vira **recomendação registrada** na decisão Q6, não decisão automática — quem decide o runtime é o usuário após analisar este documento.
- `first_seen_at` como "idade da conta" no Telegram: rejeitado como prova de idade (§9.1) — vira só sinal interno; idade real desconhecida (`null`).
- Injetar cookie da sessão principal do CR em terceiro (ScraperAPI): **rejeitado por segurança** (§9.2) — só endpoint público ou conta burner descartável.

## 9. Cenários de extensão (discutidos com o Gemini, 2026-12-29)

### 9.1 Mesma aplicação também no Telegram

**Intocado:** Core (Policy/ViewModelMapper/Builders), lógica de Credits/Payment, ShelfStore/Publicador, Avisos, PackageCatalog/ManualTx, i18n EN.

**Correções do Gemini ao rascunho inicial:**
- **Identidade em 2 tabelas, não chave composta direta:** `accounts(account_id)` + `platform_identities(platform, external_id, account_id)`. Chave composta (`platform, external_id`) nas tabelas de saldo impediria unificar saldo Discord+Telegram depois sem migrar FKs.
- **`first_seen_at` ≠ idade da conta:** farm clica `/start` em 10 contas hoje e passa no filtro em 15 dias; Bot API não expõe criação da conta. `AccountSignalsProvider` devolve `accountAgeDays: null` no Telegram; elegibilidade grátis por plataforma exige outro critério (membro de canal/grupo, premium, ou menos grátis/pago direto — decisão de produto quando o Telegram entrar).
- **Callback ≤64 bytes UTF-8** (não caracteres): slug UUID + ação + paginação estoura → `ShortRefCodec` (token curto `cb:a9f2` → estado completo no store) ou IDs numéricos curtos.
- **DM-only p/ consulta paga/pagamento:** sem ephemeral no Telegram; em grupo, botão devolve deep-link `t.me/<bot>?start=open_buy`. Resultado mora na DM.
- **Flood control:** limites agressivos da Bot API (429 `Retry-After`, 403 quando bloqueiam o bot) → `TelegramOut` via Fila/Retry respeitando `retry_after`.
- **Aprovação centralizada:** `OperatorInboxPort.notify(msg, originPlatform)` — 1 canal de operador p/ aprovar compras das duas plataformas.

**Ports/adapters novos:**

| Porta/Adapter | Funções-chave |
|---|---|
| `IdentityResolver` | `resolve(platform, externalId) → accountId` · `link(accountId, platform, externalId)` |
| `AccountSignalsProvider` | `getSignals(platform, externalId, rawCtx) → {accountAgeDays\|null, hasVerifiedRoleOrChannel, isPremium?}` |
| `ConversationSessionStore` | `get/set/clear(platform, externalId, state, ttlSec)` |
| `TelegramInboundAdapter` | `verifySecret(header)` (webhook) · `toIntent(rawUpdate) → InteractionIntent\|null` (webhook **ou** polling isolados — roteamento não sabe qual) |
| `TelegramOut` | `answerCallback`, `sendMessage(chatRef,msg,threadRef?)`, `editMessage`, `sendChunked` (escape HTML + 4096 + backoff 429) |
| `OperatorInboxPort` | `notify(msg, originPlatform)` |
| `CommandRegistrarPort` | `sync()` (Telegram `setMyCommands` × Discord painel/guild) |
| `ShortRefCodec` | `encodeRef(state) → cb:xxxx` ≤64 bytes · `resolveRef(token)` |

**Pré-requisitos na ordem:** (1) `account_id`+`platform_identities`; (2) prefixo `platform:` em toda chave de Cache/RateLimit/Cooldown e campo `platform` em JobEnvelope/DomainEvent; (3) Codec global ≤64 bytes ou ShortRefCodec; (4) extrair `AccountSignalsProvider`+`OperatorInboxPort`; (5) implementar SessionStore/TelegramOut/Inbound com DM-only.

### 9.2 Trocar o scraper (Playwright local) por ScraperAPI

**Intocado:** Publicador+Contrato (`index.json`/`atual.json`/heartbeat), ShelfStore, Core, Ledger, Avisos, Pagamento, Discord/Telegram, i18n. A troca vive **dentro da Coleta**.

**Onde o monólito atual vaza (Gemini — mapear antes de trocar):** interceptação de rede (`page.on("response")` pegando JSON de APIs internas do CR), interação de DOM (cliques/scroll/lazy-load) e `page.evaluate()`. Um `fetch(url)` cru não reproduz isso → a porta certa é **semântica**, não URL genérica.

**Subcamadas novas:**

| Subcamada | Funções-chave |
|---|---|
| `CollectorSourcePort` | `listActive() → RawList` · `getDetail(slug) → RawDetail` (esconde DOM/XHR/HTTP) |
| `RawFetcherPort` | `fetch(url, opts) → RawResponse` (browser ou ScraperAPI) |
| `ResponseNormalizer` | `normalize(raw, source) → CanonicalSnapshotInput` (browser interceptado **e** ScraperAPI convergem) |
| `CookieProvider` | `getSessionHeaders(target)` — **só endpoint público ou conta burner descartável**; sessão principal logada nunca vai a terceiro (vaza nos logs deles + anomalia de IP/fingerprint no CR) |
| `CostQuotaGuard` | `authorize(op, estimatedCredits) → Decision` — teto por tick/dia/mês em créditos/USD **antes** de chamar API paga (render JS/proxy premium multiplicam custo por request) |
| `GeoLocalePolicy` | `getRequestOptions(target)` — `country_code` consistente p/ não quebrar locale/moeda/avisos |
| `SourceCircuitBreaker` | `recordSuccess/recordFailure(code)` · `canAttempt()` — N falhas ou 401/403 abre circuito; **sem fallback cego** browser→API paga (risco de fatura dormindo) |

**Migração sem downtime (ordem):** (1) mapear `page.on/clique/evaluate` no Clippia atual; (2) congelar fixtures reais + testes golden do `ResponseNormalizer`; (3) envolver Playwright atual em `CollectorSourcePort` sem mudar comportamento; (4) `ScraperApiFetcher`+`CostQuotaGuard`+`SourceCircuitBreaker` em **shadow** (1–2 campanhas/dia, compara canônico vs browser, sem publicar); (5) virar chave `COLLECTOR_SOURCE=browser|scraperapi` com orçamento diário baixo primeiro.

**Overhead medido × ScraperAPI (rodada Gemini 2026-12-29, workload real do tick):** teto ≈ 50 detalhes/hora (refresh 30 + descoberta 20) + 3 discovers/hora ≈ **~38k ops/mês** saturado. ScraperAPI até faz POST+`keep_headers`+`session_id` (IP fixo/cookies por minutos), mas é a **ferramenta errada p/ sessão autenticada**: exige enviar cookies/tokens por infraestrutura de terceiro (logs deles), sessão efêmera ≠ perfil persistido (não renova token nem refaz login/2FA), IP muda entre requests. Custo no teto: seco 1 crédito/req ≈ $49/mês; JS render ~10x ≈ $149–299/mês; proxy premium/residencial 20–30x ≈ $250–500+/mês — contra **$0 marginal local** (PC+internet já pagos) e VPS Chromium ~$5–15/mês fixo. Setup/manutenção: local = zero (já pronto, login manual quando expirar); VPS = médio/alto (Linux+Playwright+login remoto seguro); terceirizado = médio p/ aprender + **alta** contínua (cota, 429/500, cookie exportado à mão, formato oscilando). Veredito §14: local no MVP → VPS na tração (gatilho: receita >15–20 vendas/mês recorrentes ou SLA <1h 24/7) → terceirizado **só** se os endpoints virarem públicos sem login. Travas inegociáveis se um dia entrar: `CostQuotaGuard` com teto USD/dia contado **antes** de chamar, circuit breaker **sem** fallback cego browser→API paga, shadow 1–2/dia com golden antes de publicar.

## 10. Pontos cegos (unknown unknowns — rodada com o Gemini, 2026-12-29)

O que **não** estava no desenho e agora entra como camada/subunidade/decisão (Sev×Prob do Gemini; status = evidência no contexto atual):

| Ponto cego | Sev/Prob | Mitigação (onde mora) |
|---|---|---|
| **Banimento da conta principal do CR** (+ ToS de revender dado raspado) | CRÍTICA/Alta [V: coleta usa sessão logada real] | **Conta dedicada só-leitura `COLLECTOR_ACCOUNT`** — nunca a conta pessoal de clipping (Coleta/Config). Produto vendido como *campaign intelligence summary*, sem mídia bruta nem marca do CR; disclaimer `NOT_AFFILIATED` no `en.json` (Avisos/i18n) |
| **Bus factor = 1** (operador dormindo/viajando/deslogado) | ALTA/Alta [V] | `SystemStatusPort` / MaintenanceMode `OPEN \| PAUSED_SALES \| DEGRADED_STALE`: pausado → botão Buy some/travar com aviso no `#buy` (Panel handler lê o status; Avisos emite o banner) |
| **Comprador descobre 0 clips depois do cripto irreversível** | ALTA/Alta [V: 12/62 zero] | Contador ao vivo no `#buy` antes do Buy: *"X active campaigns with clips right now"* (Panel via `IndexReader`, `clips_count ≥ 1`) |
| **Credencial do sync no PC diário** / bucket público vazando `index.json` | ALTA/Média [V/H] | Token **write-only no prefixo `shelf/`** (R2 escopado ou SSH forced-command p/ pasta de publish), nunca root/VPS; bucket R2 **privado** (só binding/credencial mínima), pasta VPS `0700` + `:ro` |
| **Falsa aprovação** por humano com acesso ao `#operator-logs` | ALTA/Baixa [H] | `Guard.OperatorPermission` valida `user.id ∈ OPERATOR_IDS` (lista fixa em env, fail-closed se vazia em produção) — **nunca** permissão de canal/cargo |
| Revenda/print das consultas (1 paga, 10 usam) | ALTA/Alta [H] | `WatermarkPolicy` no Builders: rodapé com Query ID + timestamp UTC + user mascarado; nunca CSV em massa, só card paginado privado |
| Pagamento em rede/valor errado (exchange come taxa) | MÉDIA/Média [H] | `PartialPaymentPolicy` no ManualTxAdapter (ex.: 95–99% por taxa = operador aprova; abaixo = proporcional/complemento com Notice); instrução de rede exata no Buy; **nunca** prometer reembolso on-chain de ticket pequeno; carteira dedicada do bot + Audit com `amount_usd/network/timestamp_utc` (livro-caixa fiscal) |
| Crescimento silencioso (snapshots/`queries_log`) | BAIXA/Média [V] | `RetentionPolicy` real via Scheduler: ops logs >30d apaga, snapshots locais compactam >14d, **Audit permanente** |
| Spam fake estourando `RateLimiter` em memória | MÉDIA/Média [H] | `maxEntries` + evicção LRU/TTL no CooldownStore e CacheStore (mock in-memory precisa do teto desde o dia 1) |
| Ban do servidor Discord derruba o negócio | ALTA/Média [H] | Backup diário do `.db` **fora** da VPS (R2/S3) — saldo mora no Ledger, não no guild; reerguer bot em outro guild sem perder créditos |
| Takedown/privacidade de handles (LGPD/GDPR) | MÉDIA/Baixa [H] | `SuppressionList{blocked_slugs, blocked_handles}` filtrada no IndexBuilder/ShelfReader — oculta item na hora, sem mexer no scraper |
| Saturação: todo mundo pega os mesmos top clips | MÉDIA/Baixa [H] | Futuro opcional: QueryCard avisa *"X clippers checked this campaign in the last 24h"* (contagem do `queries_log`, via Avisos INFO) |

**Top 5 do Gemini incorporados como decisão (PRD D21):** conta dedicada CR · MaintenanceMode/SystemStatus · contador de catálogo no `#buy` · credencial mínima + bucket privado · travas de operador fixo + Watermark + PartialPayment.

## 11. Modelo por campanha: fórum-vitrine + desbloqueio (proposta discutida com o Gemini — pendente Q7)

Proposta do usuário (2026-12-29): crédito **por campanha** (campanha nova = 1 crédito), updates contínuos na mesma mensagem/entidade — ou um fórum global atualizado 1x seria mais eficiente que editar mensagens individuais? Discussão com o Gemini reconciliada abaixo. **Não é decisão final**: aguarda Q7 do PRD (modelo + duração do entitlement + nº de grátis pagos).

| Modelo | Fan-out de edits | Gating no Discord | Negócio |
|---|---|---|---|
| Por consulta (atual implementado) | 0 (snapshot na hora) | thread privada ✓ | vende query; revisita paga de novo |
| **Híbrido unlock** (recomendado se manter crédito avulso) | master 1x + lazy/refresh | thread privada por comprador ✓ | $5 fracionado p/ quem quer 2–3 campanhas |
| Fórum único completo (cargo 7/30d) | **1x por campanha mudada** (zero fan-out) | cargo do canal — vaza entre campanhas ✗ | assinatura recorrente, mas ticket maior p/ uso único |

Veredito do Gemini: fórum único ganha em engenharia, mas **muda o negócio** p/ assinatura temporária. Mantido o crédito avulso, o híbrido está arquiteturalmente certo — permissão no Discord é por canal/cargo (post completo vaza; cargo por campanha explode o limite de 250 roles).

**Desenho proposto:**
1. **Vitrine `#campaigns` (fórum):** 1 post/campanha editado pelo `ForumPublisher` quando o `contentHash` muda. Conteúdo **sem URLs e sem top handles** (handle = caminho grátis até o clipe no TikTok/YouTube): título, plataformas, `clips_count`, "Updated Xh ago", tags (plataforma/status). CPM/budget públicos do RF20 só se entrarem no `index.json` futuro.
2. **Unlock 1x:** intent `campaign.unlock` (`v1:ul:<slug>`, cabe em 64B) → `CampaignUnlockStore.unlockOrGet` atômico/idempotente: já desbloqueada = não debita; senão debita 1 crédito (ou grátis, ver abaixo) **só com clips ≥1** e grava `last_seen_hash`. Revisitas/refresh gratuitos.
3. **Entrega privada lazy:** card completo na thread do usuário; intent `campaign.refresh` (`v1:rf:<slug>`) re-renderiza do snapshot atual (custo zero em repouso). Rodapé com `Snapshot: <UTC> • +N new clips since last view` + selo NEW nos clipes novos (histórico não se perde).
4. **Push proativo desligado por padrão:** job `campaign.render_update{slug, contentHash}` coalescido na Fila, flag `ENABLE_PROACTIVE_PUSH=false` — ligar só com poucos compradores cientes do rate-limit.
5. **Fim de campanha:** quem desbloqueou mantém acesso read-only + Notice `CAMPAIGN_ENDED`; novos unlocks pagos bloqueados; post da vitrine ganha tag Ended/arquiva. Reabertura em nova temporada = novo unlock.

**Novas portas/funções:**

| Porta | Funções |
|---|---|
| `CampaignUnlockStore` | `getUnlock(account, slug)` · `unlockOrGet(account, slug, kind: free\|paid, currentHash) → {unlock, charged, balanceAfter}` (atômico+idempotente) · `updateLastSeenHash(account, slug, hash)` |
| `CampaignForumStore` | `getPost(slug) → {forumThreadId, lastPublishedHash}\|null` · `upsertPost(slug, forumThreadId, hash)` — tabela `campaign_forum_posts(slug PK, forum_thread_id, last_published_hash, updated_at)` |
| `ForumPublisher` | `syncFromIndex(changedEntries)` — **Subscription** de `PublishCompleted`; só cria/edita post com hash diferente |

**Ajustes econômicos propostos pelo Gemini (PTESTE pendente do usuário — Q7):** "3 grátis vitalícias" é generoso demais (clipper foca 2–4 campanhas; com 3 livres resolve o mês e não compra) → proposta: **1 campanha grátis completa** (ou 3 consultas one-shot sem updates); unlock pago vale **enquanto a campanha estiver active, teto ~30 dias** (não vitalício). Refresh lazy mantido como decisão certa.

**Avisos novos:** `NEW_CLIPS_AVAILABLE` (INFO/user, quando `currentHash ≠ unlock.last_seen_hash`) e `CAMPAIGN_ENDED` (INFO/user+operator).

## 12. Configuração desacoplada: YAML de produto × ENV de ambiente

Decisão do usuário (2026-12-29): **muitas configs, editáveis sem tocar código** — planos mudam no YAML, credenciais/sites ficam no ENV.

| Fonte | O que mora nela | Onde |
|---|---|---|
| **YAML (produto)** | `plans[]` (id, nome, `price_usd`, `credits`, nome do cargo, `role_env`), `roles.trial_name`, `free{unlocks, min_account_days, required_role_name}`, `entitlement{mode, max_days}`, `pagination{clip_page_size, select_page_size}`, `staleness{snapshot_hours, heartbeat_hours}`, `platforms[]`, `payment{approval_sla_text, partial_min_ratio}`, `features{forum_enabled, proactive_push}`, `retention{ops_log_days, snapshot_days}` | `server/config.yaml` (versionado; Workers importa como Text via `[[rules]]` em `wrangler.toml`) |
| **ENV (ambiente/deploy)** | Segredos (`DISCORD_TOKEN/PUBLIC_KEY/APP_ID`, `ADMIN_SECRET` via `wrangler secret put`/`.dev.vars`); IDs (`GUILD_ID`, `BUY/FORUM/LOG_CHANNEL_ID`, `TRIAL_ROLE_ID`, `OPERATOR_IDS`, cargos dos planos via `role_env`); carteira+rede (`WALLET_ADDRESS/NETWORK`); site (`SHELF_PUBLIC_BASE_URL`); bindings `DB`/`SHELF` | `wrangler.toml [vars]` / secrets / `.dev.vars` (modelo em `server/.dev.vars.example`) |
| **Código (nunca config)** | Regras (clips≥1 debita, idempotência, fail-closed de operador), limites do Discord (select ≤25 validado), schema/migrations | `src/core/*` |

**Precedência e travas:**
- YAML manda no produto; ENV sobrescreve **só** override operacional declarado: `FREE_MIN_ACCOUNT_DAYS` > `free.min_account_days`, `FREE_REQUIRED_ROLE_ID` liga o cargo exigido nas grátis.
- **Preço/crédito de plano nunca vem de ENV** — erro de deploy não pode virar preço errado vendido.
- `role_env` por plano resolve a lista variável de planos × IDs fixos de deploy (adicionar plano no YAML não exige código, só criar cargo + var ENV). **Validado na borda do YAML** (aperto 2026-12-29): nome precisa casar `^[A-Z][A-Z0-9_]*$` e ser **único entre planos** (dois planos no mesmo cargo = badge pisando no outro) — plano inválido não entra no config utilizável.
- Fail-fast: `parseBotConfigYaml`/`validateBotConfig` rejeitam YAML inválido, plano duplicado (id/preço/`role_env`), select >25 — o boot (TS: `src/config/bundled.ts`) estoura nomeado, nunca roda quebrado em silêncio.
- `resolveRuntimeConfig(bot, env, {requireDeployment})`: em produção, `OPERATOR_IDS` vazio/carteira ausente = erro listado (fail-closed, §10); em dev/teste, faltas só são lista.
- **Leitura tipada sem cast no core** (aperto 2026-12-29): o resolver recebe `DeploymentEnv` — superfície com getters **nomeados** (`guildId`, `buyChannelId`, `operatorIdsCsv`, `planRoleEnv(roleEnv)`, …), nenhum índice por string. O único cast mapa→tipado fica confinado no adaptador de entrada (`deploymentEnvFromMap` em `bundled.ts`, que projeta o `Env` do Worker); vars dinâmicas de plano são acessíveis porque o nome já foi validado no YAML. Saída continua `RuntimeConfig { bot, env: DeploymentConfig, effectiveFreeMinDays, deploymentErrors[] }` tipada ponta a ponta.
- Valores já resolvidos pelo usuário: **Starter $5/5 · Pro $10/12 · Elite $30/45**, `free.unlocks=1`, entitlement `while_active` teto `30d` (§11/Q7).

## 13. Segundo produto: Editor Pack (download one-time desacoplado dos créditos)

Discussão com o Gemini (2026-12-29): o **Editor Pack de $5** (músicas + SFX + efeitos p/ clippers) entra como **produto separado**, não como 4º plano. Correções do Gemini à proposta inicial incorporadas: **sem zip dinâmico por usuário** (reempacotar 200MB–1GB por compra estoura CPU/RAM do Workers), licença vira **texto na thread**, TTL curto de link com **re-download livre**, e **bônus automático no Elite**.

| Aspecto | Decisão |
|---|---|
| Modelo | `kind: one_time_download` — entitlement **binário permanente** (`has_product`), não consome saldo, não expira com campanha/season. Credits (fungível, −1) e produto (`products[]`) são trilhas distintas; misturar em `plans[]` sujaria a regra de créditos |
| Bundle | `products[].included_in_plans: [elite]` — aprovar o Elite concede o pack junto (`grant(user, editor_pack, source=bundle)`), custo marginal zero (arquivo estático) |
| Pagamento | `payments` **generalizado** (migration `0003_products.sql`): `item_kind credits\|product` + `item_id` — **sem tabela `orders`** no MVP. A trava não muda: `tx_hash` UNIQUE no registro + `UPDATE … WHERE status='pending'` com rowcount==1 decide o efeito; só então o switch concede (créditos+bundle ou entitlement). `PaymentApproved.v1` ganha `{itemKind, itemId}` |
| Entitlement | `product_entitlements(discord_id, product_id, source purchase\|bundle, payment_id, granted_at)` PK composta — `grant` idempotente (duplo clique não duplica nem erra) |
| Entrega | **Zip estático único** (`delivery_r2_key`) no bucket **privado separado** `R2_PRODUCTS_BUCKET` (binding `PRODUCTS`; credenciais só ENV), link **assinado TTL 24h** (`download_ttl_sec`) emitido na thread privada pós-aprovação. Re-download livre p/ quem tem (link novo a cada pedido; rate-limit 1/5min é do Guard, §3A.11) — download único em ticket de $5 viraria suporte infinito |
| Licença | `LicenseIssuer.issueNotice` (mock/texto no MVP): License ID + Discord ID **no embed/texto da thread**. Zip personalizado por usuário = fase 2 fora do Workers (job no Windows), **não** no caminho de compra |
| Updates | 1 chave ativa no YAML (`delivery_r2_key` → `editor-pack-v1.1.zip`, `version`+`changelog_url`): quem tem entitlement baixa a versão atual; sem `VersionManifest`/links velhos no MVP |
| UX | Botão **Editor Pack ($5)** no painel fixo do `#buy` (ao lado de Buy Credits) — **sem segundo fórum `#products`** no MVP (manutenção extra; reusa o fluxo de pagamento) |
| Direitos | **Só royalty-free/licença comercial de revenda ou asset próprio**, com origem registrada — música com copyright = strike/DMCA derruba servidor e reputação (risco crítico, §10) |

**Portas novas (DAG §3B.4 preservado — nada de ciclo):**

| Porta | Nível | Funções |
|---|---|---|
| `ProductCatalog` (puro, irmão do `PackageCatalog`) | 4 | `getProduct(id)` · `listActive()` · `sellableItem(kind, id)` — compartilham só o DTO `SellableItem{id, kind, name, priceUsd}` |
| `ProductEntitlementStore` | 3 | `has(user, product)` · `grant(user, product, source, paymentId)` idempotente · `listByAccount(user)` |
| `DeliveryPort` | 7 (borda) | `issueDownload(product, user, now) → {url, expiresAtIso, version}` (presigned R2 real; fake em teste) |
| `LicenseIssuer` | 7 (mock) | `issueNotice(user, product) → {licenseId, text}` |

**Handlers (core puro):** `handleProductDownload` (sem entitlement → Notice `PRODUCT_ENTITLEMENT_REQUIRED`, sem link; produto inativo → `PRODUCT_UNAVAILABLE`) · `grantBundleForPlan` (approve de plano → grants dos `included_in_plans`).

**Intocados:** `CreditsStore`, `CampaignUnlockStore`, `CampaignForumStore`, regras clips≥1/idempotência (o approve continua decidindo por rowcount).

**Config:** `products[]` no `server/config.yaml` (`id, name, price_usd, kind, version, delivery_r2_key, included_in_plans, download_ttl_sec, active` — validado fail-fast com checagem de plano referenciado); no ENV **só** bucket/credenciais (`R2_PRODUCTS_BUCKET`, binding `PRODUCTS`) — nunca preço/lista.

**Slice offline já implementado/testável** (`server/`): `src/core/config.ts` (products+catálogo), `src/core/ports.ts`, `src/core/handlers.ts` (download+bundle), `src/adapters/memory.ts` (`InMemoryProductEntitlements`/`FakeDeliveryPort`/`FakeLicenseIssuer`), `migrations/0003_products.sql`, `test/product.test.ts` — zero Discord/Cloudflare (presigned R2 real entra no adapter de borda quando o runtime conectar).

## 14. Camada de coleta: LOCAL no MVP, PROD com scraper de verdade só na escala

Discussão com o Gemini (2026-12-29) sobre **onde o scraper do Content Rewards roda**: Edge/Playwright local no Windows do usuário vs. Chromium 24/7 em servidor. Veredito: **LOCAL no MVP de venda** — "ir pro server" **não** é exportar cookie/sessão pra VPS; coleta em PROD (quando os critérios abaixo baterem) é conta burner isolada + proxy residencial sticky + login assistido confinado, atrás da `CollectorSourcePort` já mapeada (§9.2).

| Fase | Onde roda a coleta | Critério objetivo de virada | Riscos aceitos |
|---|---|---|---|
| **MVP de venda (agora)** | LOCAL (Windows): perfil dedicado persistido (`data/browser-profile`), login manual headed (`clippia scraper login`, nunca digita credencial), tick headless reaproveita a sessão; fallback Edge pareado via CDP 9222; Publicador → R2 com credencial write-only | Manter enquanto volume < ~15–20 vendas/semana **e** heartbeat estável >95% do tempo | PC dorme/internet cai → dado stale (mitigado: Windows sem suspender na tomada + dead-man's switch `HEARTBEAT_STALE` §10 + selo "Updated Xh ago"); IP residencial + Edge real = menor atrito WAF/captcha |
| **Escala / PROD** | VPS/container dedicado: Chromium always-on por worker, **proxy residencial sticky** (mesmo IP/país na vida da sessão), login assistido dentro de GUI temporária em túnel SSH (noVNC) gravando o perfil direto no volume do worker; ou ScraperAPI se os endpoints públicos bastarem (§9.2) | Virar **só** quando: (1) receita paga VPS+proxy com folga; (2) depender do PC ligado deixar de ser aceitável; ou (3) SLA de freshness exigir <1h 24/7 com >1 conta (sharding abaixo) | Custo mensal, manutenção de sessão/browser remoto (perfil travado, update de Chromium), complexidade de proxy — Cloudflare Workers **não** hospeda esse coletor |

**Por que não Chromium+cookie na VPS agora:** a API interna (`/discover/search`) é protegida por sessão logada; IP de datacenter (Contabo/Hetzner) dispara Cloudflare/WAF/captcha/account-flag muito mais rápido que Edge real em IP residencial; sessão caindo na VPS exige noVNC/RDP exposto ou exportação manual de cookies — o login local assistido resolve em segundos na frente do usuário. Custo/manutenção always-on (RAM, `SingletonLock`, update de browser) sem prova de demanda não se paga.

**Proibido em qualquer fase (mantém D21/§9.2):** cookie da conta pessoal de clipping p/ VPS ou terceiro (ScraperAPI); mesma sessão em dois IPs ao mesmo tempo; `storage_state`/perfil em Git ou bucket público.

**Multi-conta (só dilui risco e tempo — não reduz total de requests):**
- Descoberta com **1 worker líder** por turno (lista de `external_id` pendentes); detalhe/refresh particionado por `hash(external_id) % N` — duas contas nunca raspam a mesma campanha no mesmo tick.
- **Cadeado por shard**(`lock:worker-N`, substitui o global único do tick) + merge único gerando `index.json` consolidado; heartbeat **agregado** `{overall_ok, workers:[{id, browser_ok, last_seen, shard_count}]}` (degraded se algum shard >3h) — o `/server` lê o agregado sem saber de contas.

**O que muda/mantém se a coleta virar PROD:**
- *Muda (dentro da Coleta):* `CollectorSourcePort` (§9.2) + `SessionStore` remoto **criptografado por worker** + heartbeat por worker; Publicador continua escrevendo no R2 privado com credencial write-only (coletor **sem** leitura do ledger).
- *Não muda:* servidor TS/Workers, contratos `index.json`/`atual.json`, Core/Ledger/Unlocks/Fórum, Discord, i18n — a prova do desacoplamento é essa lista.

## 15. Tudo no ecossistema Cloudflare (Wrangler): staging × prod

Decisão do usuário (2026-12-29): **manter tudo dentro do Cloudflare** — Worker + D1 + R2 (+ filas/cron quando existirem) gerenciados pelo Wrangler, com separação staging/prod desde o início.

| Peça | Staging (`--env staging`) | Prod (default) |
|---|---|---|
| Worker | `clippia-bot-staging` | `clippia-bot` |
| D1 | `clippia-bot-staging` (binding `DB`) | `clippia-bot` (binding `DB`) |
| R2 shelf | `clippia-shelf-staging` (binding `SHELF`) | `clippia-shelf` |
| R2 produtos | `clippia-products-staging` (binding `PRODUCTS`) | `clippia-products` |
| Discord | App/guild de teste (segredos próprios via `wrangler secret put --env staging`) | App/guild reais |

**Config (espelha §12):** `wrangler.toml` com `[env.staging]` sobrescrevendo **só bindings/vars de ambiente** (`database_id`, buckets, IDs de canal/cargo, `OPERATOR_IDS`, carteira) — produto continua **só** em `server/config.yaml` (planos/preços/grátis iguais nos dois ambientes; staging nunca vira preço divergente). Segredos por ambiente: `wrangler secret put <KEY> --env staging`; local via `.dev.vars` + `.dev.vars.staging` (gitignore já cobre `.dev.vars*`).

**Comandos:** `wrangler dev --env staging` (local com D1/R2 de staging simulados) · `wrangler d1 migrations apply clippia-bot-staging --env staging` antes de prod · `wrangler deploy --env staging` p/ validar no Discord de teste · `wrangler deploy` p/ prod. **O que NÃO entra na Cloudflare:** a coleta (Windows §14 — Workers não hospeda Chromium de sessão) e o zip do Editor Pack personalizado (fase 2, §13); o Publicador escreve no R2 via credencial S3 write-only `shelf/` (§10), nunca via binding do Worker.
