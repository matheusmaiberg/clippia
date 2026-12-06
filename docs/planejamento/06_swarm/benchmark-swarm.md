---
role: Product
schema: swarm/1
version: 1
source: docs/planejamento/06_swarm/benchmark-swarm.md
---
# Benchmark do swarm (gerado por `swarm-benchmark`; 0 requisição)

Gabarito honesto e pequeno: prata = escolhas de fora do nosso método (poucos itens, tempos aproximados), rótulos = notas 0-2 do usuário no julgamento cego. Serve de alarme, não de ciência. Cobertura = o candidato toca o item (IoU >= 0,3 ou cobre >= 50% do menor).

Prata avaliável (início >= 434 s): foreman_punch, tyson_street, ten_vs_one; fora da região de exemplos (não avaliável): rampage. Rótulos: 21 (nota 2: 3).

## INCONSISTÊNCIA no gabarito (reportada, nenhum lado escolhido)
- prata `tyson_street` (2166-2206 s: teaser do episódio; capítulo 'The Truth Behind the Viral Mike Tyson Video' começa em 2166 ) x rótulo 2180-2207 s com nota 0. a prata inclui este trecho como bom corte e o rótulo do usuário deu nota 0 ao mesmo trecho; NENHUM lado foi escolhido: o usuário precisa dizer qual vale (possível causa: o rótulo foi dado a um RECORTE específico no julgamento cego, não ao tema).
- prata `ten_vs_one` (2331-2372 s: clipe escolhido pelo usuário (melhor corte até agora).) x rótulo 2332-2377 s com nota 0. a prata inclui este trecho como bom corte e o rótulo do usuário deu nota 0 ao mesmo trecho; NENHUM lado foi escolhido: o usuário precisa dizer qual vale (possível causa: o rótulo foi dado a um RECORTE específico no julgamento cego, não ao tema).

## Runs do swarm

| run | finder | votos válidos | req. total | tempo | fases (req) | modelos |
|---|---|---|---|---|---|---|
| 20261130-215519_swarm | finder/1 | ?/? (0%) | 11 | 36 min | episode_map 2, moment_finder 6, critic 3 | 3 |
| 20261130-230743_swarm | finder/2 | 10/30 (33%) | 10 | 23 min | episode_map 2, moment_finder 5, critic 3 | 3 |
| 20261130-234201_swarm | finder/2 | 19/30 (63%) | 3 | 6 min | episode_map 0, moment_finder 0, critic 3, fit 0, creator 0, rules_reviewer 0 | 3 |

### 20261130-215519_swarm

| conjunto | prata | rótulos cobertos (nota média) | nota 2 achados | nota 0 cobertos | n | dentro 25-60 s | 50-60 s | mediana |
|---|---|---|---|---|---|---|---|---|
| clusters_do_finder | 1/3 {'foreman_punch': None, 'tyson_street': None, 'ten_vs_one': 'k001'} | 15/21 (0.8) | 3/3 | 6 | 14 | 7 | 3 | 25.8 |
| candidatos_do_critic | 1/3 {'foreman_punch': None, 'tyson_street': None, 'ten_vs_one': 'k001'} | 12/21 (0.75) | 3/3 | 6 | 12 | 7 | 3 | 27.9 |
| aprovados_ajustar | 1/3 {'foreman_punch': None, 'tyson_street': None, 'ten_vs_one': 'k001'} | 3/21 (1) | 1/3 | 1 | 4 | 4 | 0 | 30.2 |
| heuristico_top10 | 0/3 {'foreman_punch': None, 'tyson_street': None, 'ten_vs_one': None} | 12/21 (0.75) | 2/3 | 5 | 10 | 2 | 0 | 22.2 |
| COMBINACAO_aprovados+heuristico | 1/3 {'foreman_punch': None, 'tyson_street': None, 'ten_vs_one': 'k001'} | 14/21 (0.71) | 2/3 | 6 | 14 | 6 | 0 | 24.2 |

### 20261130-230743_swarm

| conjunto | prata | rótulos cobertos (nota média) | nota 2 achados | nota 0 cobertos | n | dentro 25-60 s | 50-60 s | mediana |
|---|---|---|---|---|---|---|---|---|
| clusters_do_finder | 1/3 {'foreman_punch': None, 'tyson_street': 'k008', 'ten_vs_one': None} | 13/21 (0.77) | 3/3 | 6 | 15 | 15 | 4 | 40.0 |
| candidatos_do_critic | 1/3 {'foreman_punch': None, 'tyson_street': 'k008', 'ten_vs_one': None} | 10/21 (0.7) | 2/3 | 5 | 12 | 12 | 4 | 47.5 |
| aprovados_ajustar | 0/3 {'foreman_punch': None, 'tyson_street': None, 'ten_vs_one': None} | 4/21 (1.25) | 2/3 | 1 | 7 | 7 | 3 | 48.7 |
| heuristico_top10 | 0/3 {'foreman_punch': None, 'tyson_street': None, 'ten_vs_one': None} | 12/21 (0.75) | 2/3 | 5 | 10 | 2 | 0 | 22.2 |
| COMBINACAO_aprovados+heuristico | 0/3 {'foreman_punch': None, 'tyson_street': None, 'ten_vs_one': None} | 14/21 (0.86) | 3/3 | 5 | 17 | 9 | 3 | 26.2 |

Descartes do finder: {'invalidos': 19, 'montados': 10, 'duracao': 13, 'overlay_invalido': 2, 'antes_de_t_min': 1}.

### 20261130-234201_swarm

| conjunto | prata | rótulos cobertos (nota média) | nota 2 achados | nota 0 cobertos | n | dentro 25-60 s | 50-60 s | mediana |
|---|---|---|---|---|---|---|---|---|
| clusters_do_finder | 1/3 {'foreman_punch': None, 'tyson_street': 'k006', 'ten_vs_one': None} | 14/21 (0.79) | 3/3 | 6 | 18 | 18 | 5 | 29.3 |
| candidatos_do_critic | 1/3 {'foreman_punch': None, 'tyson_street': 'k006', 'ten_vs_one': None} | 7/21 (1) | 2/3 | 2 | 12 | 12 | 5 | 31.5 |
| aprovados_ajustar | 1/3 {'foreman_punch': None, 'tyson_street': 'k006', 'ten_vs_one': None} | 4/21 (1) | 1/3 | 1 | 7 | 7 | 2 | 29.3 |
| pos_fit | 1/3 {'foreman_punch': None, 'tyson_street': 'k006', 'ten_vs_one': None} | 4/21 (1) | 1/3 | 1 | 7 | 7 | 2 | 29.3 |
| heuristico_top10 | 0/3 {'foreman_punch': None, 'tyson_street': None, 'ten_vs_one': None} | 12/21 (0.75) | 2/3 | 5 | 10 | 2 | 0 | 22.2 |
| COMBINACAO_aprovados+heuristico | 1/3 {'foreman_punch': None, 'tyson_street': 'k006', 'ten_vs_one': None} | 15/21 (0.73) | 2/3 | 6 | 17 | 9 | 2 | 26.2 |

Fit: {'entrada': 7, 'saida': 7, 'ajustados': 0, 'falhou': 0}. Creator: {'pacotes_completos': 6, 'rascunhos_ok': 0}.

Descartes do finder: {'invalidos': 10, 'montados': 19, 'duracao': 4, 'overlay_invalido': 3, 'antes_de_t_min': 1}.

## Outros métodos (top 10 de cada run)

| run | prata | rótulos cobertos (nota média) | nota 2 achados | n | dentro 25-60 s |
|---|---|---|---|---|---|
| 20261130-010356_heuristic | 0/3 | 12/21 (0.75) | 2/3 | 10 | 2 |
| 20261130-010356_llm | 2/3 | 15/21 (0.53) | 2/3 | 10 | 9 |
| 20261130-025309_llm | 2/3 | 14/21 (0.64) | 2/3 | 10 | 7 |
| 20261130-010356_legacy | 1/3 | 10/21 (0.5) | 1/3 | 8 | 6 |

## Evidência para o roteador (routing.json)

| modelo | tentativas | ok | requisições | por tarefa (ok/tentativas) |
|---|---|---|---|---|
| `nvidia/nemotron-3.5-super-vl:free` | 10 | 10 | 11 | episode_map 3/3, voto1 3/3, rodada1_critico 2/2, revisao_de_regras 1/1, visual_check 1/1 |
| `nvidia/nemotron-3-ultra-550b-a55b:free` | 7 | 7 | 5 | rodada1_critico 1/1, voto2 3/3, rodada2_arbitro 2/2, pacotes 1/1 |
| `nvidia/nemotron-3.5-lightning:free` | 4 | 4 | 8 | rodada2_arbitro 1/1, voto3 3/3 |
| `google/gemma-4-31b-it:free` | 1 | 0 | 0 | visual_check 0/1 |

Leitura: a amostra é de poucas chamadas por modelo e por tarefa (1 run = 3 votantes + crítico + árbitro). Não há base estatística para reordenar o roteador; a ordem só muda quando o MESMO modelo falha repetidamente na MESMA tarefa em runs diferentes.
