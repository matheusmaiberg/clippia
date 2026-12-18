# PRD — Sinais acústicos de reação no Swarm (seleção de momentos)

- **Status:** rascunho técnico (Fase 1 implementada neste PR)
- **Data:** 2026-12-17
- **Escopo:** integrar o motor acústico de reação (`signals.py`) na seleção de momentos do Swarm, com foco em Shorts
- **Não escopo desta entrega:** mudar gate de hook/contexto, mudar default de campanha, mudar modelo/LLM, UI

## 1. Contexto e problema

O canal tem ~62% de *stayed-to-watch* (retenção inicial abaixo do desejado para Shorts). O gargalo dominante é **gancho/contexto** (o espectador não entende rápido "quem/o quê/por quê"), não apenas falta de energia no trecho.

Já existe um motor acústico determinístico (`app/factories/moments/signals.py`) que mede reação real no áudio (pico/excitação, grito, reação sustentada) por unidade, comparando com a base de fala do próprio episódio (sem limiar absoluto global). Hoje esse sinal:

- **é gerado** de forma pura/cacheada (`signals/1`, cache em `.cache/audio_signals/`, chave por versão + sha1 do wav + params + fronteiras das unidades);
- **é consumido** no `clippia find` (opt-in), tanto na heurística quanto na mineração por frase;
- **NÃO é consumido** no Swarm v4, que monta o pool por código (`pool.py`) chamando a heurística sem sinais.

Resultado: o Swarm seleciona por texto/estrutura/fit/retention, mas perde um sinal barato de "momento quente" (reação/risada/berro/hype) que é especialmente útil para Shorts.

### Evidência no código (estado confirmado)

- `app/factories/moments/signals.py`
  - `config(c)` (L138-145): lê `campaign_cfg.load(c).get("sinais")`, funde com `DEFAULTS`; **`ativado=False` por padrão**.
  - `load(c, episode, idx, ...)` (L146-164): retorna `None` quando desativado ou sem wav; usa cache `audio_signals/<key>.json`; nunca recodifica áudio.
  - `marks(doc)` (L166-169): `{uid: marca}` ou `{}`.
  - `describe(doc)` (L171-178): metadados curtos (ativado, contagens, base_db, wav).
- `app/factories/moments/heuristic.py`
  - `find_moments(...)` (L163): aceita `signals` e `reacao_weight`; calcula `_window_reaction()` (L148-161); soma bônus `reacao * excitacao + reacao_cada * n_reacao` (L210-215); marca categoria `reacao` quando excitacao >= limiar (L246-249).
  - Sem sinais (`signals=None`) o score não muda (coberto por teste).
- `app/factories/moments/mining.py`
  - `build_candidates(...)` (L357) / `find_phrases(...)` (L603): aceitam `signals` (e usam), **mas não aceitam `reacao_weight`**; o peso é fixo em `WEIGHTS["reacao"]`.
- `app/factories/moments/cli.py`
  - `_load_signals()` (L294-310): opt-in por config ou `--signals`; `--no-signals` desliga; loga contagens.
  - Heurística (L516-523): passa `signals=sig_marks` e `reacao_weight=re_w`.
  - Mining (L488-498): passa `signals=sig_marks`, **não passa `reacao_weight`** (inconsistência de alinhamento).
- `app/factories/agents/swarm/agentes/pool.py`
  - L544-546: `heuristic.find_moments(... top=k_heur)` **sem `signals` e sem `reacao_weight`**.
  - Pool não importa `signals`; não registra métrica de sinal.
  - Ranking/fusão usa `retention.retention()` (L424-427, L600-607) — sem componente acústico.
- `app/factories/agents/swarm/swarm.json`: fase `pool` (agente `pool`, capability `moments_window`) roda antes de `medidas`/`nota`/`moments`; sem param de sinais.
- `core/campaign_cfg.py`: `sinais` default `{}` / desativado por padrão; comentário explicita opt-in por campanha.

## 2. Objetivo

Aumentar a chance de Shorts com boa retenção inicial selecionando, quando houver sinal disponível, momentos com **reação acústica real** *sem* degradar o comportamento atual quando o sinal estiver desligado/ausente.

Objetivos mensuráveis (operacionais):
- Swarm pool passa a considerar reação acústica no candidato heurístico quando `sinais.ativado=true` e houver wav/cache.
- Com sinais desligados (default), a saída do pool é idêntica à atual.
- Execução não fica mais lenta em warm cache (leitura JSON) e adiciona no máximo 1 análise por episódio em cold cache.
- Falha/ausência de sinal nunca bloqueia `swarm run`.

## 3. Não objetivos

- Não resolver sozinho o problema de 62% stayed-to-watch (isso exige hook/contexto/gate; sinal é só ranking).
- Não reescrever `signals.py` nem trocar o algoritmo por modelo/ML.
- Não mudar defaults de campanha, pesos globais, schema de `moments.json` público ou contrato de fases.
- Não introduzir gate de hook/contexto no pool (fase separada).
- Não adicionar dependências pesadas.
- Não fazer tuning automático por analytics nesta fase.

## 4. Princípios (obrigatórios)

1. **Desacoplamento**: `signals` é fonte opcional plugável. Pool/swarm não dependem rigidamente de sinais.
2. **No-op por padrão**: `sinais.ativado=false` (default atual) => comportamento idêntico ao atual.
3. **Config-gated**: ativação/ajuste por config de campanha (`sinais.*`), sem flag obrigatória nova.
4. **Nunca bloquear**: sem wav, sem config, cache inválido, erro de leitura/análise => segue sem sinal (com evidência).
5. **Cache-first**: reaproveita `signals/1` existente (`audio_signals/`); custo ~0 warm, 1x cold por episódio.
6. **Boundary pequena**: um único ponto de integração no pool resolve "obter marks de sinal (ou None)"; sem espalhar `if sinais` pelo código.
7. **Separação de responsabilidades**: geração de sinal (já existe) ≠ consumo/ranking (Fase 1) ≠ gate de hook/contexto (fase futura).
8. **Reversível**: desligar por config remove o efeito; remover o adapter não quebra o pool.

## 5. Estado atual (resumo técnico)

| Camada | Hoje | Gap |
|---|---|---|
| Geração de sinal | `signals.load/analyze_wav/analyze` + cache `signals/1` | ok |
| Consumo no `find` | heurística + mining recebem marks; heurística recebe `reacao_weight` | mining não recebe `reacao_weight` |
| Consumo no Swarm pool | não consome | sem integração |
| Ranking/fusão pool | retenção + overlap + variantes | sem evidência acústica |
| Gate hook/contexto | pregate/fit/nota/topo/retention (outros eixos) | reação não mede contexto (não confundir) |
| Observabilidade pool | métricas de geração/cobertura/requests | sem métrica de sinais |

## 6. Opções consideradas

### Opção A — Plug no pool (ranking heurístico) + alinhamento mining (RECOMENDADA / Fase 1)

- No pool, obter marks/weight por um adapter pequeno (lazy+cache, config-gated) e passar para `heuristic.find_moments(...)`.
- Registrar evidência em `pool.metrics.sinais`.
- Alinhar `reacao_weight` em `mining.build_candidates/find_phrases` e CLI.

**Prós:** mudança mínima, reversível, sem mudar default, aproveita infra pronta, baixo risco.  
**Contras:** só influencia candidatos vindos da heurística (não lacunas LLM); não resolve hook.

### Opção B — Ranking/fusão + gate de hook com sinal

- Além de A, usar reação como desempate em fuse/score final e criar gate "reação alta porém hook fraco" (ou boost só com hook ok).

**Prós:** usa sinal em mais pontos; ataca parte do risco "momento quente mas sem contexto".  
**Contras:** maior acoplamento e risco de regressão; mexe em retenção/fusão; precisa calibrar.

### Opção C — Reformulação de seleção por sinal

- Priorizar janelas por picos de reação e derivar cortes ao redor.

**Prós:** simples de explicar.  
**Contras:** alto risco para 62% stayed-to-watch (reação != contexto), pode piorar hooks; abandona estrutura textual.

**Decisão:** executar **A** agora; preparar interface para B; C descartada.

## 7. Arquitetura alvo (desacoplada)

### 7.1 Boundary

Um único helper privado no pool (`_signal_context(ctx)`) encapsula a integração:

- importa `factories.moments.signals` de forma preguiçosa (lazy);
- chama `signals.load(ctx.c, ctx.episode, ctx.idx)` (config-gated + cache + no-op já embutidos);
- resolve `reacao_weight` via `signals.config(ctx.c).get("peso_reacao")`;
- devolve `(marks|None, reacao_weight|None, evidencia_dict)`;
- captura erro e devolve no-op com evidência (`erro`) — nunca propaga.

O pool só usa o retorno desse helper; não lê wav, não calcula sinal, não conhece detalhes do schema `signals/1` além do que `signals` já expõe.

### 7.2 Fluxo (Fase 1)

```
pool.run()
  -> _signal_context(ctx)                # lazy + cache + config-gated; no-op seguro
       -> signals.load()/marks()/config()
  -> heuristic.find_moments(..., signals=marks, reacao_weight=...)
  -> (resto do pool idêntico)
  -> metrics["sinais"] = evidencia
```

Quando desligado/ausente: `marks=None`, `reacao_weight=None`, evidência `ativado=False` => heurística se comporta exatamente como antes.

### 7.3 O que não muda

- `signals.py` (geração/cache/formato) — já pronto.
- Fusão por retenção/overlap, pregate, fit, lacunas LLM, nota, moments_md.
- Defaults de config.
- `make_moment`/schema de momento.

## 8. Fases

### Fase 1 — Consumo no Swarm pool (implementar agora)

**Escopo**
- Adicionar `_signal_context(ctx)` no `pool.py` (boundary única).
- Em `pool.run()`, obter contexto de sinal e passar `signals=`/`reacao_weight=` para `heuristic.find_moments(...)`.
- Registrar `metrics["sinais"]` (evidência de ativado/contagens/erro/wav/base).
- Alinhar `reacao_weight` no `mining.build_candidates/find_phrases` e no `moments/cli.py` (phrases) — trivial, mesmo contrato da heurística.
- Não mudar default.

**Arquivos**
- `app/factories/agents/swarm/agentes/pool.py`
- `app/factories/moments/mining.py` (alinhamento trivial)
- `app/factories/moments/cli.py` (alinhamento trivial)
- `app/tests/test_swarm_pool_signals.py` (novo) e/ou ajuste focado em pool
- `app/tests/test_mining.py` (caso de `reacao_weight`)

**Critérios de aceite**
- Com config default (sem `sinais.ativado`): pool chama heurística sem sinais efetivos e `metrics.sinais.ativado == False`; comportamento igual ao anterior.
- Com sinais ativados e doc disponível: pool passa marks/weight para heurística; métricas registram evidência.
- Com sinal indisponível/erro: pool não falha, segue sem sinal.
- `find` (heuristic e phrases) continua funcionando; mining aceita `reacao_weight=None` sem mudança.
- Testes focados passam.

**Testes**
- Pool: no-op default (sem chamar sinal efetivo / sem alterar args relevantes) e integração com mock de sinais.
- Mining: `reacao_weight` altera score quando há reação (compatível com heurística).
- Regressão: `test_swarm_pool.py`, `test_swarm_pool_dedupe.py`, `test_signals.py`, `test_mining.py`.

**Risco/rollback**
- Risco baixo: caminho default intocado. Rollback = desligar `sinais.ativado` ou remover chamada do helper.

### Fase 2 — Observabilidade de impacto (sem mudar seleção)

**Escopo**
- Registrar no pool/moments evidência comparável: quantos candidatos heurísticos têm reação, score antes/depois (ou marcação), categoria `reacao`.
- Expor no `moments.json`/metrics resumo de sinais por momento selecionado (sem mudar ranking).

**Arquivos**: `pool.py` (métricas), eventualmente `moments_md`/`metrics` (somente leitura/exibição).
**Aceite**: é possível comparar runs com/sem sinais sem alterar seleção.
**Risco**: baixo (telemetria).

### Fase 3 — Consumo controlado além da heurística (experimento)

**Escopo**
- Usar sinal como desempate leve na fusão/ordenação (somente quando empate técnico ou flag ligada), sem trocar fonte primária (retention).
- Configurar peso/flag separada (`sinais.usar_no_pool`, `peso_reacao`) com default conservador.

**Aceite**: A/B por run mostra efeito; default continua no-op.
**Risco**: médio (pode supervalorizar barulho).

### Fase 4 — Gate de hook + reação (ataque ao 62%)

**Escopo**
- Regra desacoplada: reação alta só ganha prioridade se passar no gate de hook/contexto (pregate/retention/hook score).
- Bloquear/penalizar "reação sem contexto" explicitamente.

**Aceite**: menos clips "quentes porém confusos"; melhora em stayed-to-watch nos experimentos.
**Risco**: médio; depende de calibrar hook.

### Fase 5 — Calibração por tipo de campanha/Shorts

**Escopo**
- Perfis de limiar/peso por tipo (podcast/stream) usando config de campanha.
- Medir falso positivo de ruído (palmas/música/risada fora de contexto).

**Aceite**: guia de config por campanha; sem regressão em podcast.

## 9. Métricas de sucesso / instrumentação

### Produto (Shorts)
- stayed-to-watch (principal, alvo: subir de ~62%)
- retenção 3s / 5s / primeiro swipe-away
- % de Shorts publicados vindos de momentos com `category=reacao` ou sinal alto

### Operacionais
- `pool.metrics.sinais.ativado` / `motivo` / `erro`
- `gritos`, `reacoes`, `unidades`, `base_db`, `marks`
- tempo de fase pool (warm vs cold)
- % de runs com sinal disponível

### Segurança de rollout
- diff de seleção com config desligada = zero
- runs sem wav não falham

## 10. Riscos e mitigação

| Risco | Impacto | Mitigação |
|---|---|---|
| Reação != contexto | sobe energia mas mantém 62% | manter sinal como bônus; gate de hook em fase separada |
| Falso positivo (música/aplausos/edição) | momento ruim sobe | baseline por episódio já existe; pesos conservadores; config-gated |
| Custo cold cache | atraso no 1º run | 1x por episódio, cacheado por wav+units+params |
| Erro de leitura wav/formato | quebra run | helper captura exceção => no-op com evidência |
| Acoplamento indevido | difícil remover | boundary única no pool; sem imports espalhados |
| Drift mining/heurística | comportamento inconsistente | alinhar `reacao_weight` no mining/CLI (Fase 1) |

## 11. O que não fazer

- Não espalhar `if sinais` em várias funções/fases.
- Não tornar sinal obrigatório para rodar pool/swarm.
- Não usar sinal como proxy de hook.
- Não mudar defaults globais nem pesos sem experimento.
- Não bloquear seleção por ausência de wav.
- Não adicionar dependência de ML/rede para sinal.
- Não mexer em `bruto/` nem em artefatos gerados manualmente.

## 12. Definição de pronto (Fase 1)

- [x] PRD completo neste caminho.
- [x] Pool consome sinais por boundary única, lazy+cache, config-gated.
- [x] Default desligado => no-op (sem mudança de comportamento).
- [x] Erro/ausência de sinal => no-op, sem quebrar run.
- [x] Métricas/evidência de sinais registradas no resultado do pool.
- [x] `reacao_weight` alinhado em mining/CLI.
- [x] Testes focados adicionados/atualizados e passando.
- [x] Sem commit/push.


