# Progresso — swarm-simplificacao

F0-F9 feitas (ver commits). Este arquivo registra o resultado da G10.

## G10 — Medição real (2026-12-10): FALHA

Autorização: 1 run `--new --fresh --session-limit 10`, sem render.

### O que rodou
1. `clippia swarm run --campaign david-benavidez --episode david-benavidez --new --fresh --session-limit 10`: erro em 1,4 s ("sem saída de texto"). Id de episódio errado (o id real é `benavidez`). Antes de qualquer requisição, sem custo.
2. `clippia swarm run --campaign david-benavidez --new --fresh --session-limit 0` (checagem do id; 0 requisições por construção): `BudgetExceeded` em 1,4 s, como esperado. Deixou um run vazio `20261210-044158_swarm`.
3. Run real: `clippia swarm run --campaign david-benavidez --new --fresh --session-limit 10` (run `20261210-044203_swarm`, provedor nvidia).

### Resultado do run real
- Parou na 1ª fase (`episode_map`) com `LLMError: todos os modelos da cadeia falharam`:
  - `nvidia/nemotron-3.5-super-vl-120b-a12b`: HTTP 0, read operation timed out
  - `nvidia/nemotron-3-ultra-550b-a55b`: HTTP 0, read operation timed out
- Parede: 993,8 s (16m43s) só para 2 tentativas que deram timeout.
- Contador `llm-budget`: 0/1000 (falhas de rede não contam).

### Gates
| ID | Resultado | Medido |
|---|---|---|
| G10.1 | PASSA (parcial) | 1 run real, ≤ 10 requisições (2 tentativas) |
| G10.2 | FALHA | 994 s com 0 fase concluída (meta ≤ 600 s) |
| G10.3 | FALHA | 0 momentos (meta ≥ 20); `moments.md` não gerado |
| G10.4 | N/D | 0 removidos (nada processado) |
| G10.5 | FALHA | 0 capítulos cobertos (meta ≥ 17/20) |
| G10.6 | FALHA | `medicao-F10.md` não escrito (sem fases para tabelar) |
| G10.7 | PASSA | listagem de `cortes/` idêntica antes/depois |

### Problemas observados
- **Bug provável:** o timeout de 120 s do cliente (F8.2) não é respeitado. 2 tentativas levaram 994 s (~497 s cada), ou seja o "read timeout" é por leitura de socket e não um prazo total de requisição (resposta em streaming/lenta, ou o timeout é reiniciado). Corrigir com prazo total (deadline) por chamada.
- Os modelos NVIDIA grandes (120B VL e 550B) não responderam ao prompt do `episode_map` (transcrição inteira) dentro do tempo. Pode ser indisponibilidade pontual do provedor ou prompt grande demais para a cadeia atual.
- Falha total não gravou nada em `moments.md`, comportamento coerente com G1.3 (erro, não resultado vazio).
- Nenhum re-run: a autorização cobria 1 run e ele chegou à rede.

### Próximos passos (precisam de decisão do usuário)
1. Corrigir o timeout total por chamada.
2. Testar `llm-ping` na NVIDIA / revisar a cadeia de modelos do `episode_map`.
3. Nova autorização para repetir a G10.
