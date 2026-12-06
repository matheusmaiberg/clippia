# Elicitação: Rate Limiter NVIDIA API — Design Desacoplado e Reutilizável

---

## Contexto Recapitulado

- **Projeto**: Clippia (clipping de lives/episódios)
- **Provider NVIDIA**: já implementado via `--provider nvidia` (API direta `build.nvidia.com`)
- **Headers de rate limit NVIDIA** (documentados no prompt):
  - `x-ratelimit-remaining-requests` — requisições restantes na janela atual
  - `x-ratelimit-reset` — timestamp Unix **ou** segundos até reset da janela
- **Transporte atual**: `urllib` via `default_transport()` em `llm_client.py:84-90`
- **Cliente**: `LLMClient` em `llm_client.py:127-306`, instanciado por `make_client()` em `llm_setup.py:9-40`
- **Orçamento existente**: `Budget` em `llm_budget.py` (limites diário/sessão/RPM **locais**, não sincronizados com o provedor)

---

## Métodos Aplicados

| Método | Aplicação |
|--------|-----------|
| **1. Analyze Logical Flow and Dependencies** | Mapeado fluxo: request → response headers → decisão de wait/retry → próxima request |
| **2. Identify Risks** | Race conditions, clock skew, header ausente, múltiplos clientes independentes, burst |
| **3. Challenge from Critical Perspective (YAGNI)** | Separado essencial (pause quando `remaining ≈ 0`) de over-engineering (token bucket completo, persistence cross-process) |
| **4. Red Team vs Blue Team** | Ataques: burst, header spoofing, clock drift, header parsing falho; Defesas: jitter, fallback conservativo, validação de header, token bucket local como backup |

---

## PROBLEMAS

| # | Problema | Evidência | Impacto | Esforço | Método |
|---|----------|-----------|---------|---------|--------|
| P1 | **Nenhum consumo dos headers de rate limit da NVIDIA** | `llm_client.py:_post()` lê `Retry-After` (linha 188) mas **ignora** `x-ratelimit-remaining-requests` e `x-ratelimit-reset` | **G** — estoura quota do provedor, recebe 429 repetidos, retry inútil gasta orçamento local | **P** | 1, 2 |
| P2 | **`Budget` é só local, não reflete estado real do provedor** | `llm_budget.py` conta tentativas locais; janela RPM = 60s fixo; não sabe da janela NVIDIA | **M** — pode permitir burst que o provedor rejeita, ou bloquear desnecessariamente quando provedor tem quota | **M** | 1, 2 |
| P3 | **Race condition entre múltiplos `LLMClient` / threads** | `Budget._lock` protege contadores locais (linha 33, 48), mas **não há sincronização cross-process**; CLI roda em processos separados | **M** — dois processos podem estourar quota NVIDIA simultaneamente | **M** | 2 |
| P4 | **Clock skew entre cliente e servidor NVIDIA** | `x-ratelimit-reset` pode vir como timestamp Unix **ou** segundos relativos; `time.time()` local pode divergir | **M** — espera cedo demais (perde throughput) ou tarde demais (leva 429) | **P** | 2, 4 |
| P5 | **Header ausente ou malformado = comportamento indefinido** | Nenhuma validação/parsing defensivo; se NVIDIA mudar formato ou omitir header, código quebra ou ignora silenciosamente | **P** — falha silenciosa perigosa; pode virar loop de 429 | **P** | 2, 4 |
| P6 | **Acoplamento: rate limiting dentro de `LLMClient._post()`** | Lógica de retry/backoff misturada com transporte (linhas 163-200); não reutilizável por CLI direto, scripts, ou outro cliente HTTP | **G** — viola requisito "plugável/reutilizável"; duplicação se outro consumidor precisar | **M** | 1, 3 |
| P7 | **Sem jitter no backoff** | Backoff exponencial determinístico (linha 191): `backoff_base * (2 ** attempt)` | **P** — thundering herd se múltiplos clientes retry ao mesmo tempo | **P** | 4 |
| P8 | **YAGNI: token bucket persistente cross-process é over-engineering** | Requisito pede "thread-safe se possível", não "process-safe persistente" | **G** (evitado) — adicionaria complexidade (arquivo lock, IPC) sem ganho real para uso típico (um CLI por vez) | **G** | 3 |

---

## SOLUÇÕES

| # | Solução | Problema(s) Endereçado(s) | Método de Origem |
|---|---------|---------------------------|------------------|
| S1 | **Criar classe `RateLimiter` independente em `app/core/rate_limiter.py`** com interface:<br>```python<br>class RateLimiter:<br>    def before_request(self) -> None: ...<br>    def after_response(self, headers: dict) -> None: ...<br>``` | P1, P2, P6 | 1, 3 |
| S2 | **Parsing defensivo dos headers NVIDIA** em `after_response`:<br>- `remaining = int(headers.get("x-ratelimit-remaining-requests", -1))`<br>- `reset = parse_reset(headers.get("x-ratelimit-reset"))`<br>- Se header ausente/inválido → **fallback conservador**: assumir `remaining=0`, `reset=now+60s` | P1, P4, P5 | 2, 4 |
| S3 | **`parse_reset(value)` aceita ambos formatos**:<br>- Unix timestamp (ex: `1733500800`) → `max(0, reset_ts - now())`<br>- Segundos relativos (ex: `45`) → `value`<br>- Inválido → `60` (default conservador) | P4, P5 | 2, 4 |
| S4 | **Token bucket local simples** (em memória, por instância) sincronizado com headers:<br>- `capacity = remaining` (atualizado a cada response)<br>- `refill_at = now() + reset`<br>- `before_request()` consome 1 token; se vazio → `sleep(max(0, refill_at - now()) + jitter)` | P1, P2, P7 | 1, 4 |
| S5 | **Jitter aleatório** (0.1–0.5s) adicionado ao sleep de refill e ao backoff de 429 | P7 | 4 |
| S6 | **Injeção no `LLMClient`** via parâmetro opcional `rate_limiter: RateLimiter \| None = None`;<br>em `_post()`: `self.rate_limiter?.before_request()` antes da request, `self.rate_limiter?.after_response(headers)` após | P6 | 1, 3 |
| S7 | **Factory `make_rate_limiter(provider="nvidia", **kwargs)`** em `llm_setup.py` ou novo módulo;<br>configurável: `threshold` (pausar quando `remaining <= threshold`), `backoff_base`, `backoff_cap`, `jitter_range` | P6, P8 | 3 |
| S8 | **Thread-safe**: `RateLimiter` usa `threading.Lock` interno; **não** process-safe (fora de escopo YAGNI) | P3 (parcial), P8 | 3, 4 |
| S9 | **Log/observabilidade**: `RateLimiter.snapshot() -> dict` expõe `remaining`, `reset_in`, `waiting`, `tokens_available` para debug e `llm-ping` | P1, P2 | 1 |

---

## PLANO ORDENADO 80/20

| Ordem | Dono/Arquivo | Ação | Por Que 80/20 |
|-------|--------------|------|---------------|
| **1** | `app/core/rate_limiter.py` (novo) | Criar `RateLimiter` + `NVIDIARateLimiter` (subclasse com parsing headers NVIDIA) + `parse_reset()` + token bucket + jitter | **Core**: resolve P1, P2, P4, P5, P7, P6 (desacoplamento). ~150 linhas. |
| **2** | `app/core/llm_client.py` | Adicionar param `rate_limiter: RateLimiter \| None = None` no `__init__`; chamar `before_request()`/`after_response()` em `_post()` | **Integração mínima**: 5 linhas de mudança, zero breaking change. |
| **3** | `app/core/llm_setup.py` | `make_rate_limiter(provider, threshold=2, backoff_base=2.0, backoff_cap=30.0, jitter_range=(0.1, 0.5))`; passar para `make_client()` → `LLMClient` | **Configuração**: centraliza defaults, permite override por CLI/env. |
| **4** | `app/cli/llm.py` (ou onde `--provider nvidia` é definido) | Expor flags opcionais: `--rate-limit-threshold`, `--rate-limit-backoff-base`, `--rate-limit-backoff-cap` | **UX**: opt-in para tuning; defaults sensatos. |
| **5** | `app/core/llm_budget.py` (opcional, futuramente) | Deprecar `RPM_LIMIT` local em favor do `RateLimiter.snapshot()` para `llm-ping`/`llm-status` | **Limpeza**: evita dois limitadores divergentes. **Fora do 80/20** — YAGNI agora. |
| **6** | Testes `app/tests/test_rate_limiter.py` | Unit tests: parsing headers (ambos formatos), token bucket refill, jitter, thread-safety, fallback conservador | **Qualidade**: garante S2–S5. **Pode vir depois** se prazo apertado. |

---

## O QUE FICA DE FORA (E POR QUÊ)

| Item | Por Que Fora |
|------|--------------|
| **Persistência cross-process (file lock, SQLite, Redis)** | YAGNI: uso típico = 1 CLI por vez; adiciona complexidade de locking, corrupção, deploy. `threading.Lock` cobre threads no mesmo processo. |
| **Token bucket compartilhado entre múltiplos `LLMClient` no mesmo processo** | Não há caso de uso hoje; cada CLI cria seu cliente. Se surgir, instanciar **um** `RateLimiter` e injetar em ambos. |
| **Integração com `Budget` (fusão dos dois)** | `Budget` = política de negócio (limites diários/sessão); `RateLimiter` = sincronização com provedor. Manter separados evita acoplamento e permite usar `RateLimiter` sem `Budget` (ex: scripts diretos). |
| **Suporte a outros provedores (OpenRouter, Anthropic, etc.) agora** | Interface `RateLimiter` é abstrata; `NVIDIARateLimiter` é a implementação concreta. Outros provedores = novas subclasses quando necessário. |
| **Métricas/telemetria avançada (Prometheus, etc.)** | `snapshot()` expõe dict simples; suficiente para `llm-ping` e logs. Observabilidade completa = escopo separado. |
| **Retry automático de 429 dentro do `RateLimiter`** | `LLMClient._post()` já trata retry/backoff; `RateLimiter` só **pausa antes** da request. Separation of concerns. |
| **Configuração via YAML (`settings/rate_limiter.yaml`)** | Flags CLI + env vars cobrem 90% dos casos; YAML adiciona indireção sem valor imediato. |

---

## DECISÕES DE DESIGN CHAVE (PARA REVISÃO)

1. **Herança vs Composição**: `NVIDIARateLimiter` herda de `RateLimiter` (Template Method: `after_response` chama `_parse_nvidia_headers`). Alternativa: strategy pattern com `HeaderParser` injetado. **Decisão**: herança simples — um provedor, uma implementação.

2. **`threshold` default = 2**: pausa quando `remaining <= 2` (não 0) para absorver latência de rede e evitar 429 na borda. Configurável.

3. **`x-ratelimit-reset` ambíguo**: NVIDIA docs não garantem formato único. `parse_reset` tenta `float` → se > 1e10 → timestamp Unix; senão → segundos relativos. Fallback 60s.

4. **Jitter range (0.1, 0.5)**: pequeno, não atrapalha throughput, quebra sincronismo. Não configurável no 80/20 (hardcoded), mas fácil de expor depois.

5. **Sem `async`**: códigobase é sync (`urllib`, `time.sleep`). `RateLimiter` sync. Se surgir `async` no futuro, duplicar interface com `async def`.

---

## PRÓXIMOS PASSOS (APÓS APROVAÇÃO)

1. Implementar `app/core/rate_limiter.py` (S1–S5, S8–S9)
2. Patch `llm_client.py` (S6)
3. Patch `llm_setup.py` (S7)
4. Flags CLI (opcional, S4)
5. Testes unitários (opcional, item 6 do plano)