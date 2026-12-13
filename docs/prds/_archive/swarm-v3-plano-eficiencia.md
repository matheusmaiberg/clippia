# Swarm — plano de eficiência (ganhos rápidos)

> **ARQUIVADO em 2026-12-13** (antes: `docs/prds/swarm-candidatos-v3/PLANO-EFICIENCIA.md`). Superado: controle de raciocínio e escalonamento só por `length` implementados em `app/core/llm_client.py`; critic, árbitro e rules_reviewer saíram no swarm v4 (`docs/prds/swarm-simplificacao/`). Eficiência do fluxo inteiro: `docs/prds/workflow-eficiencia/prd.md`. Histórico, não ler para tarefa corrente.

Recorte do [PRD.md](../swarm-candidatos-v3/PRD.md) focado em **tempo até o resultado**, sem mexer na geração de candidatos (Fase 2 do PRD).
Data: 2026-12-07. Base: [EVIDENCIAS.md](../swarm-candidatos-v3/EVIDENCIAS.md) (E1, E6, E7) + pesquisa de modelos (seção 2).
Legenda: **[F]** fato medido/lido · **[E]** estimativa · **[H]** hipótese a testar.

## 1. Onde vai o tempo hoje [F]

| Fase | Parede | Por quê |
|---|---|---|
| episode_map | 314,6 s | 29 k tokens de saída, ~85 % raciocínio |
| moment_finder | 517,1 s | 3 votos em paralelo; o mais lento (lightning) 516 s, 92 % raciocínio |
| critic + arbiter | 789,5 s | 4 chamadas **sequenciais**; árbitro concorda 18/18 com o crítico |
| creator | 768,0 s | **1 chamada** para 16 candidatos; 2 requisições (escalonamento de `max_tokens`) |
| rules_reviewer | 227,3 s | 2 requisições (escalonamento) |
| **Total** | **≈ 2 616 s (43,6 min)** | sem render |

Causa comum: **o cliente nunca desliga o raciocínio.** `app/core/llm_client.py` monta o payload só com `model`, `messages`, `temperature`, `max_tokens`, `response_format` — sem `chat_template_kwargs` (grep: 0 ocorrências de `enable_thinking` em `app/core`). Todo Nemotron roda no padrão, que é **raciocínio ligado**.

## 2. Pesquisa: qual Nemotron para cada fase

### 2.1 O que existe no catálogo NVIDIA desta máquina [F]
`.clippia/cache/llm/models_nvidia.json`: `nemotron-3.5-super-vl-120b-a12b`, `nemotron-3-ultra-550b-a55b`, `nemotron-3.5-lightning-30b-a3b`, `nemotron-3.5-bolt-e4b`, `nemotron-3-nano-omni-30b-a3b-reasoning` (todos 128 k de contexto no catálogo). Não existe "Nemotron 3.5 Ultra"; o maior é o 3 Ultra 550B.

### 2.2 Dados públicos (Artificial Analysis, docs NVIDIA)
| Modelo | Índice de inteligência | Saída (tok/s) | Tempo por tarefa | Raciocínio desligável |
|---|---|---|---|---|
| **3.5 Super VL 120B-A12B** | **14** (maior) | **326** (mais rápido) | 4,2 min | sim: `enable_thinking` on/off + modo "medium effort" |
| 3 Ultra 550B-A55B | 12 | 179 | 4,8 min | [H] não confirmado no card hospedado |
| 3.5 Lightning 30B-A3B | 6 | 245 (~305 em outra medição) | 4,4 min | sim: `enable_thinking: false` ou `thinking_token_budget` |
| 3.5 Bolt E4B | — | — | — | sim; modelo pequeno (8B) para conversa |

Fatos de documentação:
- Desligar: `"chat_template_kwargs": {"enable_thinking": false}`. Orçamento: `"chat_template_kwargs": {"enable_thinking": true}, "thinking_token_budget": 2048`. **Raciocínio e resposta dividem o mesmo `max_tokens`** (isso explica as respostas vazias e o escalonamento 1→2 requisições).
- `response_format: json_object` "pode suprimir o raciocínio visível"; a NVIDIA recomenda **desligar o raciocínio para saída estruturada** — que é tudo o que o swarm pede.
- Super VL: amostragem recomendada `temperature 1.0`, `top_p 0.95` (para raciocínio ligado).

### 2.3 Conclusões para o projeto
1. **O Ultra 550B não se paga aqui:** é mais lento (179 tok/s) e pontua **abaixo** do Super VL (12 × 14). Hoje ele é árbitro e creator, as duas fases mais lentas.
2. **Super VL é o melhor generalista**: o melhor votante medido (9/10 válidos contra 3/10 dos outros dois, E2.1), o mais inteligente e o mais rápido.
3. **Lightning serve para o que é classificação simples** com raciocínio desligado; com raciocínio ligado e episódio inteiro errou formato (3/10).
4. **Bolt e Nano: fora** (pequenos demais para montar cortes; Nano é a variante só de raciocínio).
5. **Independência continua um problema:** trocar Nemotron por Nemotron não dá voto independente. Para "segunda opinião" usar outra família `:free` (gemma-4-31b, ernie-5.5-flash) quando houver cota.

### 2.4 Roteamento recomendado (a validar com o teste da seção 3, item E0)
| Capacidade | Modelo | Raciocínio | `max_tokens` | Temperatura |
|---|---|---|---|---|
| `episode_map` | Super VL | orçamento 4 096 | 12 000 | 0,2 |
| `moments_discover` (por janela / hoje episódio) | Super VL | **desligado** (cai para orçamento 2 048 se a qualidade no replay cair) | 6 000 | 0,4 |
| `critic_cold_viewer` | Super VL | orçamento 2 048 | 6 000 | 0,2 |
| `swarm_arbiter` (só contestados) | Ultra 550B **ou** Super VL | orçamento 4 096 | 8 000 | 0,1 |
| `creator` (por candidato) | Super VL | **desligado** | 6 000 | 0,6 |
| `rules_review` | Lightning | **desligado** | 4 000 | 0,1 |
| fallback de todas | Lightning desligado → gemma/ernie (`:free`) | — | — | — |

## 3. Tarefas, em ordem (cada uma com aceite mensurável)

| # | Tarefa | Arquivos | Ganho [E] | Aceite |
|---|---|---|---|---|
| **E0** | **Teste de 3 requisições** (com OK do usuário): `llm-ping` em Super VL, Lightning e Ultra com `enable_thinking: false` e com `thinking_token_budget: 2048`, conferindo se a API hospedada aceita o campo e quanto cai a latência | só comando | decide o resto | tabela modelo × modo × latência × tokens gravada nesta pasta |
| **E1** | Controle de raciocínio por capacidade: `routing.json` ganha `reasoning: "off" \| {"budget": N} \| "default"`; `llm_client.complete` traduz para `chat_template_kwargs`/`thinking_token_budget` quando `provider == "nvidia"`; entra na chave do cache (L1) | `core/llm_client.py`, `factories/agents/models/routing.json`, `router.py` | **−60 a −85 % por chamada** (85–95 % da saída é raciocínio) | `test_payload_reasoning_off` (transporte falso confere o JSON enviado); replay do finder com respostas novas mantém ≥ 14 válidos |
| **E2** | `max_tokens` inicial realista e escalonar **só** com `finish_reason == "length"` (hoje: resposta vazia ⇒ dobra até 3×, gastando a 1ª requisição) | `core/llm_client.py:318-328`, `routing.json` | −1 requisição em creator, critic, rules (≈ −3 a −5 min) | 0 escalonamentos no run seguinte; teste com transporte que devolve `length` |
| **E3** | Critic e árbitro em paralelo: lotes da rodada 1 com `ThreadPoolExecutor(4)` (mesmo padrão de `moment_finder.py`); árbitro **só** nos contestados (crítico ≠ regra de código) | `agentes/critic.py:167-184` | 789 s → ≈ 3–4 min | parede do critic ≤ 240 s; vereditos iguais no replay |
| **E4** | Creator por candidato, em paralelo (4 workers), saída ≤ 3 000 tokens, 1 reparo com os erros do validador; `drafts` vira `max_attempts` (sem teto silencioso em 3) | `agentes/creator.py`, `prompts/creator_v4.md` | 768 s → ≈ 2–4 min; mais rascunhos tentados | `drafts_ok/drafts_tentados` no `creator.json`; parede ≤ 240 s com 16 candidatos |
| **E5** | `rules_reviewer` sem transformar anotação do critic em ERRO (`rules_reviewer.py:20`) e com dedupe de achados de código | `agentes/rules_reviewer.py` | não é tempo de máquina: é **menos ciclos humanos** (11/13 bloqueios artificiais) | bloqueio ≤ 40 % no replay; teste `test_rules_nao_bloqueia_por_anotacao_do_critic` |
| **E6** | Replay offline (T0.2 do PLANO) — iterar código em segundos sem LLM | `swarm/replay.py`, `cli.py`, `tests/golden/` | horas de desenvolvimento por semana | replay reproduz 15 válidos (3/3/9) em < 10 s, 0 requisição |
| **E7** | `exec`/origem por fase e `--fresh` (T0.4) — parar de medir errado | `runner.py`, `llm_cache.py`, `cli.py` | evita repetir runs "para conferir" | `swarm status` mostra `fresh/cache_hit` e custo original |

Ordem sugerida: **E0 → E1 → E2** (destravam tudo, ~1 dia) → **E3 + E4** (paralelismo) → **E5** → **E6/E7**. E6 pode começar em paralelo desde o início.

## 4. Meta após o plano

| | Hoje | Depois [E] |
|---|---|---|
| Parede LLM (episode_map → rules) | 43,6 min | **≤ 12 min** (com raciocínio desligado) · ≤ 20 min (se só der para usar orçamento) |
| Requisições por passada | 15–21 | 25–35 (mais chamadas pequenas e paralelas; cabe nos 20 req/min) |
| Requisições desperdiçadas (escalonamento) | 3 por passada | 0 |
| Rascunhos tentados | parados em 3 | todos os completos (até `max_attempts`) |
| Ciclo de teste de código | 30–45 min com LLM | **segundos** no replay |

## 5. Riscos
- **Qualidade cai com o raciocínio desligado** [H]: medir no replay e numa execução `--fresh` antes de adotar; fallback = orçamento de 2 048 tokens por capacidade.
- **API hospedada pode ignorar `thinking_token_budget`** (documentado para o NIM self-hosted): o teste E0 decide; se for ignorado, usar só on/off.
- **Cache:** o modo de raciocínio precisa entrar na chave do cache (senão uma resposta "pensada" é servida para pedido "sem raciocínio" e vice-versa).
- **Temperatura:** a recomendação 1,0/0,95 do Super VL é para raciocínio ligado; com saída JSON e raciocínio desligado manter 0,2–0,6 e confirmar no replay.
- Não muda compliance, pré-voo, portões humanos, `bruto/` nem diretórios de saída.

## Fontes
- [Get Started with Nemotron 3.5 Lightning (NVIDIA NIM docs)](https://docs.nvidia.com/nim/large-language-models/2.0.10/get-started/advanced/get-started-nemotron-3.5-lightning)
- [nemotron-3.5-lightning-30b-a3b (build.nvidia.com)](https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b)
- [NVIDIA Nemotron 3.5 Super VL 120B A12B (Hugging Face)](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-BF16)
- [Nemotron 3.5 Super VL model card (NGC)](https://catalog.ngc.nvidia.com/orgs/nim/nvidia/models/nemotron-3.5-super-vl-120b-a12b/-/model-card)
- [NVIDIA Models — Artificial Analysis](https://artificialanalysis.ai/models/creators/nvidia)
- [Nemotron 3.5 Lightning — Artificial Analysis](https://artificialanalysis.ai/models/nemotron-3-5-lightning)
- [Every Nemotron AI Model Explained and Compared](https://www.secondtalent.com/resources/every-nemotron-ai-model-explained-compared/)
- [Enable Reasoning for NVIDIA RAG Blueprint](https://docs.nvidia.com/rag/latest/enable-nemotron-thinking.html)
