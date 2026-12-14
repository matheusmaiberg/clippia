# Log de elicitação — Algoritmo de boas campanhas (`metrics.yaml`)

**Método:** skill `elicitacao` (Red Team vs Blue Team, Pre-mortem/Hindsight, Challenge/YAGNI, Tree of Thoughts para a normalização) + brainstorming (abordagens em §6 do PRD). Um agente só, sem subagentes — registrado por exigência do despacho.
**Artefato:** desenho do scoring de campanhas sobre `campaign/1` + prateleira (pai §7.3/§7.12). **Objetivo:** ranquear candidatas pós-RF20 de forma reproduzível e auditável, sem inventar dado. Rodada sobre o estado em 2026-12-14 (goldens Ryan/Sean/Gurudev lidos na íntegra; `graphify query` antes de qualquer grep amplo).

Achados desta rodada que **mudaram** o PRD estão marcados →PRD. O resto é o registro do que foi atacado e seguiu de pé.

## Red Team vs Blue Team — como o score pode ser enganado

| # | Ataque (Red) | Defesa (Blue) | Resíduo aceito / decisão |
|---|---|---|---|
| RT1 | **Views compradas/bottadas** inflam `views_dia`, `slope_recente` e os `top_clips` — campanha podre parece tração de ouro | Esforço usa **mediana** de top_clips (1 viral comprado não move); `concentracao_top1` pune dependência de 1 clip; views não são a fonte de pagamento (aprovadas/CR são) | →PRD R1: detector de bot está **fora** (não-objetivo). Sinal barato futuro: `views_por_aprovado` outlier como warning — não pontua na v1 |
| RT2 | **Pico de lançamento**: nos primeiros dias tudo é estreia; Sean tem 2,58d e `views_dia` de 259k rivaliza com Ryan-10d | Warning `launch_janela_curta` <7d deixa o viés visível em vez de corrigir com fator inventado; `slope_recente` contrapesa quando houver série | →PRD R2 + M3 mede `views_dia` × idade. Denominador com piso 7d foi **rejeitado**: puniria campanha nova boa por construção |
| RT3 | **CPM alto com MVR impossível**: vitrine de R$1,25/1K, mas MVR 50k e mínimo $25 → payout real ~0 | `esforco_primeiro_payout` mede views até o primeiro payout real (MVR **e** mínimo, o maior dos dois) sobre views típicas de clip | É a métrica que mais protege o score; peso 10 em remuneração. Caso-limite nos goldens: Ryan e Sean têm payout@MVR exatamente = mínimo (250¢/750¢) |
| RT4 | **CPM só-tier1**: agência anuncia CPM cheio pagando só p/ audiência tier-1 (base 0) — o clipper BR lê 125¢ e recebe 0 | `geo_paga_frac` + warnings `geo_outros_zero`/`cpm_so_tier1` expõem; CPM efetivo do esforço usa a plataforma do `cpm_max` | →PRD R3. Ryan é o caso real: tiktok/youtube base `rate_cents: 0`, tier-1 125¢ (golden l.162-166) |
| RT5 | **Handle de audiência errado ou do convidado**: somar seguidores do Sean (convidado) ao Double Coverage infla qualquer campanha com celebridade | Entidade travada = canal/show; convidado em campo separado report-only, nunca somado; handle nunca inferido de título | →PRD D11/R10. Ataque simétrico: show pequeno com convidado gigante perde alcance potencial — aceito: a v1 mede o replicável, não o carona |
| RT6 | **Participante fantasma**: agência infla `creator_count` p/ parecer demanda — ou o inverso, esconder concorrência | `restante_por_criador` usa o número como está; se inflar, a métrica só piora p/ a própria campanha (autoflagrante) | Sem defesa forte na v1; é diagnóstico de saturação, peso baixo (4) |
| RT7 | **Goodhart no peso**: sabendo que CPM pesa 15, agência sobe CPM anunciado e baixa o mínimo real | Esforço+geo contam o CPM dos dois lados; mudança de peso é decisão do usuário com `config_sha` (Q3), não movedor silencioso | →PRD R7 |
| RT8 | **Prateleira-enchimento**: criar campanha ruim de propósito derruba o percentil da concorrência (se B fosse o ranking) | B **não** é ranking (D1/D3): percentil é sombra; score absoluto é imune à composição da prateleira | Ataque que matou a alternativa B em §6 do PRD |
| RT9 | **Seguidor comprado** (audiência): show compra 2M de seguidores no TikTok e ganha a dimensão alcance | Média de logs por plataforma limita o estrago de 1 plataforma comprada; seguidores não entram em `views_dia`/esforço (são denominador de nada) | Peso 10 compartimentado; M3 pode cruzar audiência × views reais e rebaixar a dimensão se não correlacionar (gatilho em Q8) |

## Pre-mortem ("daqui a 3 meses o score virou enfeite — o que faltou?")

| # | Causa imaginada do fracasso | Se ao menos… | Entrou no PRD como |
|---|---|---|---|
| PM1 | `historico.jsonl` nunca populou views/spent por linha → `dias_folego` e `slope` ficaram `null` para sempre e metade do fôlego/tração sumiu | o desenho tratasse ausência como estado normal com cobertura visível, não como erro | RF4 + `coverage` no índice (GM2.2); diagnóstico `gasto_dia_launch_avg` report-only |
| PM2 | Âncoras chutadas saturaram: tudo 100 em CPM ou tudo 0 em audiência e o ranking virou `external_id` | houvesse relatório de saturação com gatilho de revisão | M3/GM3.1/GM3.4 + D3 |
| PM3 | Tick de audiência estourou teto de fetches, tomou bot-check e a prateleira inteira parou de atualizar | coleta de perfil tivesse teto próprio e degrade p/ `null` | R9 + GM2.4 + Q9 |
| PM4 | Alguém editou `metrics.yaml` calculado à mão p/ forçar uma promoção e ninguém percebeu | o derivado tivesse dono claro e sha de config | cabeçalho `Gerado:` + `config_sha` (RF2), mesmo padrão do índice RF21 |
| PM5 | Anexos do parser nunca persistidos (P2) e, seis meses depois, descobrem que o score rodava com 6 métricas `null` sem ninguém notar | cobertura fosse exposta no índice desde a M2 | GM2.2 (`sem_score`/coverage visível); Q7 |

## YAGNI — candidata a candidata (inclui ou corta, com motivo)

| Candidata | Veredito | Motivo (poder de decisão) |
|---|---|---|
| `cpm_max_cents` | **inclui** (15) | É o preço do trabalho; já é a definição canônica do parser |
| `esforco_primeiro_payout` | **inclui** (10) | Único antídoto p/ RT3; usa `top_clips`/MVR que o payload já entrega |
| restante em ¢ (bruto) | inclui como input | Reportado cru; pontua via `restante_log` |
| `restante_log` | **inclui** (8) | Log porque $500→$5.000 importa menos que $50→$500 |
| `budget_progress_bps` pontuando | **corta → gate+report** | Ignora o total e duplica o restante (D5) |
| `dias_folego` | **inclui condicional** (8) | Decisivo, mas só com histórico real (D7); sem histórico é `null`, não chute |
| `gasto_dia_launch_avg` pontuando | **corta → report-only** | Média desde a estreia superestima o gasto corrente (RT2) |
| `views_dia` | **inclui** (12) | Demanda medida do jeito que o payload entrega; viés de janela sinalizado |
| `aprovacoes_dia` pontuando | **corta → report-only** | Denominador miúdo (21 aprovadas em 2,6d no Sean) = ruído; demanda já está em views |
| `slope_recente` | **inclui condicional** (8) | Distingue regime de estreia; Ryan +610% nos buckets mostra o teto do sinal |
| `participantes` bruto pontuando | **corta → report-only** | Sinal ambíguo (prova × saturação) sem denominador não decide nada |
| `restante_por_criador` | **inclui** (4) | É o operável do item acima: fatia restante por concorrente |
| `velocidade_participantes` | **corta → report-only** | Exige histórico inexistente (P5); M3 revisita |
| `operabilidade_fonte` | **inclui** (7) | Decide se dá p/ produzir amanhã; tabela fechada de 6 níveis |
| `carga_regras` (flags) | **inclui** (4) | Friction real e contável; texto livre nunca pontua (honestidade do input) |
| `geo_paga_frac` | **inclui** (4) | Expõe RT4 com o `by_country` que o `campaign/1` já tem |
| `concentracao_top1` | **inclui** (5) | Dependência de 1 viral comprado/azarado é risco legível |
| `track_record_org` | **inclui** (5) | `campaigns_launched` já vem no `campaign/1` e separa agência séria de aventureira |
| `audiencia_canal` (média log/plataforma) | **inclui** (10) | Ver §Alcance abaixo |
| soma/mediana/máximo de audiência; razão audiência/top-clips; audiência do convidado | **cortam → report-only** | §Alcance abaixo |

Sobreviventes pontuando: **13 métricas** em 6 dimensões (pesos 25/20/20/10/15/10).

## §Alcance — audiência do canal/show: formas candidatas × veredito

Objetivo declarado: dimensão de alcance (TikTok/YouTube/Instagram/Twitch) sem média aritmética crua como única forma, sem inventar seguidores no exemplo (goldens não têm nenhum), entidade = show, plataforma faltante = `null`.

| Forma | Como pontuaria | Problema estrutural | Veredito |
|---|---|---|---|
| **Média de subscores log por plataforma** (âncora própria/plataforma, média só dos disponíveis) | `mean(L_p(followers_p))` | Âncoras por plataforma são chute até a M3; 1 plataforma só = média dela (mitigado por `audience_coverage` visível, sem penalidade) | **ESCOLHIDA** — trata escala sem coorte, `null` sai da média, amplitude multi-plataforma não infla por soma |
| Soma bruta em log `L(Σ followers)` | total de seguidores log | Conta a mesma pessoa até 4×; dominada pela maior plataforma; plataforma não coletada **subestima** a soma (ausência vira penalidade disfarçada — viola null≠zero) | report-only (diagnóstico `audience_sum`) |
| Mediana entre plataformas | mediana dos followers disponíveis | Mistura escalas num número só (mediana cai na plataforma do meio por acidente); ignora breadth; com 2 plataformas é média disfarçada | report-only |
| Maior plataforma `max` | maior audiência única | Ignora breadth; viés p/ plataforma de contagem estruturalmente maior; não-coleta da maior plataforma distorce p/ baixo sem sinalizar | report-only |
| Percentil por plataforma na coorte (média dos disponíveis) | rank relativo/plataforma | Herda todas as falhas de B (§6 do PRD): coorte filtrada, <5 por plataforma some, nota muda quando a prateleira muda; percentis calculados só entre quem tem valor na plataforma (correto) mas com n minúsculo | **reserva D3** — sombra quando coorte/plataforma ≥5; nunca ranking na v1 |
| Razão audiência / mediana views top_clips | potencial de descoberta/saturação | **Direção ambígua**: razão alta = audiência não convertida (oportunidade?) ou formato que não entrega (sinal ruim?); denominador ausente em Gurudev | report-only até a M3 medir o sinal; candidata explícita a revisão |

Custo da métrica (preço declarado, R9): coleta de perfil é fetch extra por plataforma/campanha; sem teto próprio ela come o orçamento de descoberta do pai §7.12.2. Desenho: teto próprio, refresh semanal, degrada p/ `null`. Se esse custo se mostrar alto na M2, Q9 cai p/ manual-only sem mudar fórmula nem pesos — a dimensão só fica `null` com mais frequência (renormalização absorve).

## Tree of Thoughts — normalização (resumo da exploração)

1. **Score absoluto por percentil de coorte** → morre no coorte 3 do exemplo (100/50/0 p/ views/dia que diferem por 3%) e na prateleira já filtrada.
2. **Score absoluto com âncoras** → sobrevive a coorte, tempo e auditoria; risco é âncora errada → mitigado por M3 (saturação) e por âncoras serem config.
3. **Lexicográfico puro** → transparente mas cego a trade-off (CPM 126¢×restante $200 perde p/ CPM 125¢×restante $9k? não: o lexicográfico diria que CPM maior vence sempre — decisão errada).
4. Híbrido escolhido: **2 como ranking, 3 como veto (gates), 1 como sombra** — cada forma no papel onde sua falha não morde.

## Consolidação 80/20 (o que esta rodada mudou antes de escrever)

1. Null≠zero virou contrato (RF4 + `on_missing` validado + GM1.5/1.6) — não só p/ audiência, p/ tudo.
2. Alcance entrou como dimensão própria (10), tirando peso de remuneração/fôlego — scores do exemplo recalculados (Ryan 79,6 > Gurudev 78,9 > Sean 72,0 gated) e a sensibilidade de pesos iguais **inverte** o topo no exemplo (registrado na M3, não escondido).
3. Esforço-até-o-1º-payout e geo viraram os antídotos nomeados de RT3/RT4 em vez de CPM cru sozinho.
4. Coleta de audiência ganhou teto próprio e degradação p/ `null` — custo nomeado como risco (R9) e pergunta (Q9), não escondido no tick.

Fora do escopo desta rodada (registrado, não decidido): detector de bot/views compradas; audiência do convidado como métrica; penalidade por cobertura parcial de plataformas (gate futuro, default desligado — Q8); calibração numérica das âncoras (M3 com dados reais).
