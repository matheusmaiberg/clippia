# Elicitação — Eficiência do workflow

## Rodada 6 (rev. 6, 2026-12-13) — Q4, Q9 e Q11 decididas (decisões delegadas ao agente)

Gatilho: o usuário delegou as três decisões pendentes ao agente, com as opções registradas abaixo. Nenhuma decisão além destas foi tomada nesta rodada.

| Método | O que revelou | Decisão |
|---|---|---|
| Stakeholder Round Table (decidido × pendente) | Q4, Q9 e Q11 estavam como perguntas abertas com gates condicionais (rev. 5): D4 era proposta, RF5/F1.2 dependia da opção de URL e a base de código aguardava a pilha de PRs. | **Q4 = sim:** gatilhos **não bloqueante** — o workflow segue sem `documentos/gatilhos.yaml` aprovado; `gatilhos-draft` fora do run padrão (D12). D4 vira decisão vigente; G2.6-Q4 deixa de ser condicional. **Q9 = opção A:** URL declarada via `url:` em `documentos/fontes.yaml` (padrão existente do projeto), **não** via flag `--url` no `workflow run` (opção B descartada; G1.2-B não se aplica). **Q11:** implementar sobre o topo da pilha (`feat/edit-recipes-effects`, feito) e mergear a pilha em ordem **#1→#2→#3→#4** quando o CI estiver verde. |
| Critique and Refine (consistência) | Mover as três de "perguntas em aberto" para decisões exige alinhar `prd.md` (D4, RF5, RF9, O3/O6, §10/§11), `gates.md` (G1.2-A/B, G2.6-Q4, cobertura RF↔gate) e `plano-implementacao.md` (item 7, F1.2, F1.3, F1.6, F2.4, F3.2) — sem inventar nada além das três decisões. | Rev. 6 nos quatro documentos: Q4/Q9/Q11 registradas como **DECIDIDAS** com as opções acima; gates G1.2-A e G2.6-Q4 perdem o caráter condicional e G1.2-B é descartado. Seguem pendentes só Q6, Q8 e Q10 (condicionais já marcados). |

---

## Rodada 5 (rev. 5, 2026-12-13) — correção de consistência dos PRDs (sem decisão nova do usuário)

Gatilho: revisão dos cinco documentos achou contradições internas. Métodos aplicados diretamente sobre o texto (nenhuma pergunta nova foi decidida; onde faltava decisão, virou pendência explícita).

| Método | O que revelou | Decisão (registrada nos docs, não como decisão do usuário) |
|---|---|---|
| Critique and Refine (G1.6 × F3.2) | `workflow run` parava em `moments` com "2ª execução = 0 subprocesso", mas o plano incluía `gatilhos-draft` no mesmo run via fase com `gera: []` — que por construção (`_pronta`) nunca fica pronta e roda sempre. | `gatilhos-draft` **fora** do run padrão (draft = config de campanha 1×); F3.2 reescrita, G1.6/G3.2 alinhados (D12). |
| Challenge YAGNI (hotwords, Q12/WV-13) | Órfão: nenhuma RF/fase/gate passava nomes ao Whisper e a fonte de nomes não está decidida. | **Fora de escopo** (§3 do PRD): `--hotwords` manual na CLI/bench; Q12 encerrada, WV-13/V-17 sem gate. |
| Stakeholder Round Table (decidido × pendente) | Q9 (URL), Q4 (não bloqueio) e Q11 (pilha) eram tratadas como decididas em gates/plano (G1.2 opção A; D4; "partir do topo"). | Marcadas **pendentes**: D4 vira proposta; gates viram núcleo decidido + condicional `[Qn]` (G1.2-A/B, G2.6-Q4); base de código aguarda Q11. |
| Self-Consistency (métricas) | Baseline ~109 min é soma [E] de janelas; G8.1 era proxy e G8.3 cronômetro auto-reportado, ambos reprovando a F8. | Rotulados proxies **[E]** informativos (G8.1/G8.3 não reprovam); contagem de comandos (G8.2) segue gate. |
| Analyze Logical Flow (refs cruzadas) | F0.3 citava eventos STEP como "(F1.6)", criados na F1.4; RF2/RF6 sem gate completo. | "(F1.4)"; novo G0.4 + tabela RF↔gate em `gates.md` com lacunas explícitas (RF6 parcial, RF5/RF9 condicionais). |

---

## Rodada 4 (rev. 4, 2026-12-13 noite) — menos comandos; caminho único até moments

Gatilho: decisões do usuário — "o objetivo maior é o tempo humano até lançar vídeo; reduzir comandos (~88/sessão, 42 com erro)"; "a F5 (`--preparar N`) está errada: flag extra, segundo caminho para o que `moments` já faz e força decidir 'quantos?' antes de ver os momentos"; "o caminho até `moments` deve ser um comando só, confiável e rápido; vou testar uma campanha do zero e documentar/corrigir em tempo real".

| Método | O que revelou | Decisão |
|---|---|---|
| Critique and Refine (desenho do usuário × código) | `workflow make --ids` já existe (`workflow/cli.py:129-131,146`) mas sem prova, sem pacote e com `--ids` obrigatório; `status` mostra `<URL>`/`<ids>` e o apelido digitado em vez do nome resolvido (`cli.py:41,68-69`). | F2: `make <ids>` posicional, sempre com prova, sem flag `--prova`; `status` com comando preenchido. |
| Pre-mortem ("o usuário roda `workflow run` numa campanha nova e nada chega ao `moments.md`") | (1) **Nenhum código extrai o WAV** de `bruto/`: `transcribe` exige `transcricao/audio/<ep>.wav` (`transcribe/cli.py:33,74-80`) e a fase falha; (2) download manual com `<URL>` literal e `fontes.yaml` sem URL; (3) `--campaign` com padrão `""`; (4) `.log` vazio e `FIM` sem motivo — o usuário não saberia por quê. | F1.1, F1.2, F1.5 e F0.2 antes de tudo. |
| Hindsight (logs `workflow-*.jsonl` 10–13/12) | Maior `wall_s` do `workflow` = 58 s: o encadeamento transcrição + swarm **nunca rodou inteiro** pelo orquestrador. Os 5 `workflow` com erro não têm motivo. | Teste "campanha do zero" (F1.6) + prova real com protocolo de rodada (`workflow-vivo.md`). |
| Challenge YAGNI (fase `units`) | A rev. 3 propunha `pronta*` inferida. Mas o swarm já chama `units_for` sozinho (`swarm/runner.py:268-269,290-295`): a fase é redundante. | Remover a fase (D10); menos código que inferir. |
| Analyze Logical Flow (dependências de arquivo) | `workflow/cli.py` tem 148 linhas e `test_g97` limita a 150 (`test_workflow.py:180-183`): qualquer passo quebra o teste. F1, F2 e F3.2 disputam `cli.py`/`fases.json`/`test_workflow.py`; F2.1/F2.2/F4/F5 disputam `make.py`. PRs #1-#4 abertos tocam `cli/output.py`, `swarm/*`, `effects/cli.py`, `broll_reuse.py`, `test_download.py`. | F1.0 (dividir `cli.py`); faixas de arquivo e worktree por subagente; base = topo da pilha (`workflow-vivo.md`). |
| Stakeholder Round Table (usuário × subagentes Sonnet × regra dura) | Usuário quer corrigir em tempo real; subagentes precisam de escopo pequeno sem colidir; a regra diz que a IA nunca roda `clip-review`/`gatilhos-approve`. | Plano vivo com protocolo de rodada, tabela de bugs, fila com arquivos exatos e cronômetro (D11). |

Descartado nesta rodada: `--preparar N` (D7); `pronta*` para `units` (D10); flag `--prova` (D9); `workflow run --url` como padrão (fica como opção B da Q9).

---

## Rodada 3 (rev. 3, 2026-12-13) — métrica trocada para minutos humanos

Gatilho: ajuste de prioridade do usuário — "o maior objetivo é o usuário, como humano, lançar vídeos mais rápido; medir e priorizar pelo tempo/atenção humana; tempo de máquina só importa quando bloqueia o humano; travas humanas ficam humanas, mas mais rápidas".

| Método | O que revelou | Decisão |
|---|---|---|
| Hindsight sobre a sessão real do C003 (eventos `FIM` de 2026-12-12, 21:35–23:24) | 88 comandos, **42 com erro**, ~109 min de presença para ~9 min de máquina. 12 `clip` com erro em 3 min; 9 `render` com erro em < 2 s; o clipe foi aprovado às 22:54 e **depois** 25 min foram gastos em `gatilhos-draft`/`gatilhos-approve`; a mesma saída foi aprovada 2 vezes (`review.json`). | Métrica principal = minutos humanos por vídeo (109 -> ≤ 25). |
| Stakeholder Round Table (operador × agente × regra dura) | Operador quer chegar e decidir; agente quer um comando certo; a regra diz que a IA nunca roda `clip-review`/`gatilhos-approve`. Conflito resolvido: a IA **prepara e escreve** os comandos, o usuário **executa**. | Pacote de revisão (F4) com comandos prontos e `<aprovado|rejeitado>` literal (não dá para colar sem decidir). |
| Red Team (pacote de revisão) | Risco de "aprovar sem assistir" (R1). E a coluna de decisão em lote poderia ser preenchida pela IA. | Nenhum `--estado aprovado` pronto; `--lote` só como pergunta (Q2), com a regra de que a IA nunca preenche a decisão. |
| Pre-mortem (gatilhos) | `gatilhos.yaml` é **opcional** no simple-plus (sem ele só há aviso `fx_sem_gatilhos`: `edit/people.py:183,279`), mas a fase manual `gatilhos` trava o `workflow run` antes do `clip_json`. | F2: draft automático (`--if-needed`), aprovação não bloqueante. |
| Tree of Thoughts (onde a máquina prende o humano) | Transcrição (25–35 min) **não** prende se roda sozinha depois do download; montar clip.json + B-roll + pré-voo **prende**, porque só começa depois que o humano escolhe ids. | F5 (`--preparar N`) sobe; transcrição desce para F8. **Revertido na rodada 4:** `--preparar` removido (D7). |
| Self-Consistency (funil) | ~101 pastas de clipe, ~25 MP4 de podcast, **1** `clip-review`, 4 postagens Postiz. A revisão quase nunca é registrada. | Q1 ao usuário antes de otimizar "registrar" vs "assistir". |

---

## Rodada 2 (rev. 2, 2026-12-13 tarde) — sobre o PRD rev. 1 + medição real dos logs

Artefato: `prd.md` rev. 1 + medição de 1.547 eventos `FIM` em `.cache/clippia/*.jsonl`, `transcricao/*.progress.json` das campanhas e `runs/*_swarm/*.phase.json`.
Objetivo: reduzir o tempo de "episódio baixado" até "clipe aprovado e postado".

| Método | O que revelou que a rodada 1 não viu | Decisão |
|---|---|---|
| Critique and Refine (contra o código) | Parte da rev. 1 já foi implementada no commit `af60ff7`: `render --contact-sheet` existe (`edit/cli.py:679`, `edit/render.py:793-1006`, cache só-música em `edit/contact_sheet.py`), e `make_one` chama a prova (`swarm/make.py:220`). Mas o caminho que o operador usa (`workflow make` -> `swarm make --ids` -> `make_ids`) **não tem a prova**: `swarm/cli.py:759-766` não define `--contact-sheet` e `make_ids` (`make.py:426-501`) não a chama. O `getattr(a, "contact_sheet")` de `make_one` é código morto na CLI. | F3 = só ligar o que existe ao caminho real. Nada de comando novo. |
| Critique and Refine | `clip-edit --patch` (RF1 da rev. 1) não existe e é desnecessário: `make_ids` já preserva o `clip.json` editado na reexecução (`make.py:457-458`). O "lote" é: editar o `clip.json` uma vez e reexecutar `workflow make --prova`. | RF1 rebaixado para "fluxo documentado", sem código novo (YAGNI). |
| Pre-mortem ("3 meses depois, o tempo até lançar não caiu") | (a) Ninguém mediu: o logger grava `FIM status=erro` **sem causa e sem argv** (`cli/output.py:108-137`); 28% dos `render`, 46% dos `clip`, 48% dos `swarm` e 10/11 `gatilhos-draft` falharam e não dá para saber por quê. (b) Otimizou-se o render (41 s) e esqueceu-se a transcrição: **25–76 min por episódio** em CPU (`medium.en`, int8, 4 threads, `batched` desligado; 1,38–1,64x tempo real nos `progress.json`). O benchmark de transcrição foi planejado em `01_extracao/CONTEXT.md:12` e nunca fechado. | F0 = observabilidade antes de tudo. F2 = benchmark + troca de padrão da transcrição. |
| Red Team vs Blue Team (transcrição) | Blue: "`--batched` + `small.en` resolve". Red: com `batched`, `hotwords` é descartado (`transcribe.py:137-138`) — nomes próprios pioram, e o pré-voo/legenda dependem deles. E `small.en` pode errar nomes que o swarm usa nas fichas. | Benchmark mede **similaridade de palavras e acerto de nomes** contra o `medium.en` atual, não só velocidade. Troca de padrão só com OK do usuário. |
| Red Team vs Blue Team (deduplicação de assets) | Red: a rev. 1 deduplicava por `video_id`, mas o `video_id` só é conhecido **depois** do `yt-dlp` (`asset.py:155-161`). | Chave = URL normalizada (+ id do YouTube extraído da URL por regex quando houver) + `start` ±0,05 s + `dur` ±0,2 s, consultando `url`/`clip` do item do manifesto (`asset.py:217`). |
| Tree of Thoughts (transcrição) | Ramos: A) trocar modelo/threads/batched (só configuração); B) legenda automática do YouTube como 1ª passada e Whisper depois; C) transcrever só janelas candidatas; D) GPU/nuvem. B dá tempos de palavra piores (corte e legenda dependem deles); C é impossível (o swarm precisa do episódio inteiro); D não existe na máquina (Iris Xe, sem CUDA) e cloud de transcrição não foi autorizada. | A agora; B/C/D descartados. |
| Tree of Thoughts (ciclo de revisão) | Ramos: A) prova visual no `make`; B) preview de vídeo em baixa resolução; C) cache de MP4. A já existe e custa ~segundos; B é o dobro de tempo e só vale se A falhar na prática; C só ajuda no-op. | A (ligar) + C (no-op barato, F5). B fica como pergunta. |
| Pre-mortem (UX) | `workflow status` aponta `units` como próximo passo **em toda campanha**, mesmo com tudo pronto depois (medido hoje em `sean-omalley` e `ryan-serhant`). Um agente frio segue a dica e perde uma volta. | F1.1 (hotfix). |
| Pre-mortem (gatilhos) | `gatilhos-draft` cria o run **antes** de validar (`effects/cli.py:634`): 7 tentativas = 7 pastas de run vazias; modelo fixo `nemotron-3.5-lightning` (`:695`) sem checar catálogo; docstring ainda fala de `OPENROUTER_API_KEY` (`:670`). | F1.3/F1.4. |

Descartado nesta rodada (YAGNI): framework de métricas, painel HTML de lead time, esqueleto determinístico de gatilhos (vira pergunta Q4: com `--if-needed` e validação de modelo, o draft roda 1 vez por campanha e custa ~2 min), lock de manifesto (não há download paralelo hoje; só entra se F4 paralelizar).

---

## Rodada 1 (rev. 1, 2026-12-13 madrugada)

Artefato: `docs/prds/workflow-eficiencia/prd.md` (com `gates.md` e `plano-implementacao.md`).
Objetivo: reduzir o tempo para lançar um clipe — velocidade de código, menos comandos, e revisar o que precisa ser comando avulso vs. fase do workflow.

Nota: os subagentes de elicitação falharam por timeout de fila (infraestrutura), então os métodos foram aplicados diretamente.

| Método | O que revelou que os anteriores não | Decisão |
|---|---|---|
| Pre-mortem (falha em 3 meses) | O maior risco não é técnico: é o PRD virar mais uma camada de comandos que ninguém usa porque o `workflow run` já existe. Se `clip-edit --patch` e `render --contact-sheet` forem comandos avulsos novos, o operador continua sem saber a ordem. | F1 vira **fase do workflow** (`workflow make` ganha etapa de prova visual), não dois comandos novos soltos. O patch é uma etapa interna do `make`, não um comando separado que o usuário precisa decorar. |
| Red Team vs Blue Team | Blue: "deduplicar assets por URL+trecho é trivial". Red: a chave `video_id + start_s + dur_s` falha quando o usuário baixa o mesmo trecho com durações ligeiramente diferentes (1.8 s vs 2.0 s, como no C003). E o reúso pode devolver um asset com `visual` vazio, piorando o ranking. | Deduplicação aceita `dur_s` com tolerância (±0,2 s) e só reutiliza quando `visual.read_by` está preenchido; senão, baixa e descreve de novo. |
| Challenge YAGNI | O cache retomável no `make_ids` (F4) é útil, mas o C003 mostrou que o problema real é **spec mudando**, não no-op. Priorizar F4 antes de F1 seria otimizar o caso que menos acontece. | F4 fica por último e é o menor esforço. F1 (lote + prova visual) é o coração do PRD. |
| Analyze Logical Flow | O plano colocava F3 (deduplicação) antes de F1 (lote). Mas F1 é o que elimina os ciclos de revisão, que são o maior custo de parede. F3 é bug real, mas o ganho por clipe é menor. | Ordem ajustada: F0 → **F1** (lote + prova visual) → **F2** (gatilhos) → **F3** (deduplicação/reúso) → F4. F3 continua importante, mas F1 destrava o fluxo. |
| Stakeholder Round Table | Operador quer menos comandos; IA quer menos tokens; pipeline quer não quebrar contrato. Conflito: "menos comandos" pode significar mais magia dentro do `workflow make`, o que dificulta debugar. | O `workflow status` deve mostrar explicitamente quando uma etapa foi **pulada por cache/deduplicação** (ex.: "broll: 2 reutilizados, 0 baixados"). Transparência evita a sensação de caixa-preta. |
| Hindsight (o que dói depois) | Se a prova visual não detectar problema de **sincronia/áudio**, o usuário vai aprovar o contact sheet e depois rejeitar no `clip-review`, gerando retrabalho pior que o render intermediário. | A prova visual deve incluir um **preview de áudio** (primeiros 3 s) ou um aviso quando a mudança afeta áudio (música nova) — aí o contact sheet sozinho não basta. |

## Problemas adicionais encontrados

| # | Problema | Evidência | Solução |
|---|---|---|---|
| E1 | `fases.json` sugere `gatilhos-approve` sem `--run`, mas a CLI exige a flag. | `fases.json:13`, `effects/cli.py:541` [V] | Preencher `--run` automaticamente com o run mais recente que tem `gatilhos.rascunho.yaml`. |
| E2 | O `workflow status` marca `units` como "falta" mesmo depois de rodar com sucesso (saída "pronta não detectável"). | `workflow status` após `units` [V] | Corrigir a detecção de `units` pronta (artefato existe e é mais novo que a transcrição). |
| E3 | `gatilhos-draft` tentou 7 vezes antes de funcionar (provider errado, modelo descontinuado). | histórico do C003 [V] | Validar provider/modelo/catálogo **antes** de gerar o run, com erro acionável (não começar o draft para falhar no meio). |

## O que ficou de fora (YAGNI)

- **Cache de MP4 por hash para specs que mudaram** — o C003 tinha specs diferentes; só ajuda no-op.
- **Preview de vídeo completo em baixa resolução** — o contact sheet resolve 90% dos casos (título/legenda/B-roll); preview de vídeo fica como opção futura se a prova visual falhar na prática.
- **Unificar os formatos de B-roll restantes** — sem defeito observado além do `build_index` (corrigido em F3).
- **Framework de fases genérico** — fora de escopo, mesma linha do `workflow-desacoplado`.

## Plano priorizado 80/20

1. **F1 — lote + prova visual** (maior eliminação de ciclos de revisão)
2. **F2 — gatilhos fora do caminho + validação prévia de provider/modelo** (E3)
3. **F3 — deduplicação/reúso + tolerância de duração** (bug real, ganho por asset)
4. **F4 — cache no-op no `make_ids`** (menor prioridade)
5. **Quick wins:** E1 (`--run` automático), E2 (detecção de `units` pronta)
