# PRD — Eficiência do workflow: menos minutos HUMANOS por vídeo lançado

**Arquivo:** `docs/prds/workflow-eficiencia/prd.md`
**Status:** proposto, aguardando OK (rev. 6, 2026-12-13 — Q4, Q9 e Q11 decididas)
**Documentos irmãos:** `plano-implementacao.md` (passo a passo para Sonnet/Haiku), `gates.md`, `elicitacao-log.md` (rodadas 1–6), **`workflow-vivo.md`** (plano vivo: bugs da campanha real, fila de subagentes, cronômetro, PRs abertos)
**Relação com outros PRDs:**
- Continua `workflow-desacoplado` (criou `clippia workflow`; F0-F9 implementadas). Não o substitui.
- Respeita `swarm-simplificacao` (swarm v4 = só nota), `asset-library-catalog` (manifesto de episódio = export do catálogo) e `effects-library` R1 (só o usuário roda `clip-review`/`gatilhos-approve`).
- Sobrepõe-se em parte a `campaign-context` (estado por clipe em `documentos/clips.md`; branch `feat/campaign-context` tem um avaliador de "próximo passo" próprio, `factories/context/etapas.yaml`). Este PRD **não** cria arquivos em `documentos/`: o pacote de revisão vive no `RESULTADO.md` do run do `swarm make`. Ver Q7.
- **Arquivado por este PRD:** `docs/prds/swarm-candidatos-v3/PLANO-EFICIENCIA.md` -> `docs/prds/_archive/swarm-v3-plano-eficiencia.md`. Motivo: o plano de tempo do swarm v3 foi implementado (controle de raciocínio em `core/llm_client.py:301-308`; escalonamento só com `finish_reason == "length"` em `:326-330`; `exec`/`fresh` em `*.phase.json`) ou perdeu o objeto (critic, árbitro e rules_reviewer saíram no swarm v4). O swarm caiu de 43,6 min para ~6 min.

Legenda: **[V]** verificado (arquivo:linha, comando, log) · **[E]** estimativa · **[H]** hipótese a medir.

**Revisões:** rev. 1 (madrugada 13/12) focava em re-render; rev. 2 mediu logs e pôs a transcrição como maior gargalo de máquina; rev. 3 trocou a métrica para **minutos humanos por vídeo lançado**; **rev. 4 (esta)**, por decisão do usuário: (a) remove `workflow run --preparar N` (antiga F5) e a Q3 — flag extra, segundo caminho para o que `moments` já faz, e decisão de "quantos?" antes de ver os momentos; (b) prioridade 1 = `clippia workflow run` vai sozinho do download até `documentos/moments.md` (hoje há bugs que impedem, ver §1.5 e `workflow-vivo.md`); (c) prioridade 2 = `clippia workflow make <ids>` (clip.json + broll.md + pré-voo + prova + pacote, sem render) e `workflow status` com o próximo comando já preenchido. As travas humanas (`clip-review`, `gatilhos-approve`, OK do pré-voo) continuam humanas; o PRD as torna rápidas, nunca automáticas. **Rev. 5 (correção de consistência, sem decisão nova do usuário):** (a) `gatilhos-draft` sai do `workflow run` padrão — é configuração de campanha 1×, não artefato de episódio; a fase com `gera: []` nunca ficava "pronta" e quebrava o "2ª execução = 0 subprocesso" de O3/G1.6 (D12); (b) Q9 (URL), Q4 (gatilhos não bloqueante) e Q11 (pilha de PRs) voltam a **perguntas abertas** — D4 é proposta, não decisão vigente, e os gates que dependem delas são condicionais (§10/§11, `gates.md`); (c) hotwords no workflow (Q12/WV-13) declarado **fora de escopo** (§3); (d) metas de minutos humanos rotuladas proxy **[E]** e fora dos gates que reprovam fase (§8, G8.1/G8.3); (e) referência F0.3 corrigida para F1.4 e mapa RF↔gate explícito em `gates.md`. **Rev. 6 (decisões Q4/Q9/Q11, 2026-12-13):** Q4 = gatilhos **não bloqueante** (o workflow segue sem `documentos/gatilhos.yaml` aprovado; `gatilhos-draft` fora do run padrão, D12); Q9 = **opção A** (URL declarada via `url:` em `documentos/fontes.yaml`, padrão existente do projeto — **não** via flag `--url` no `workflow run`); Q11 = implementar sobre o topo da pilha (`feat/edit-recipes-effects`, feito) e **mergear a pilha em ordem #1→#2→#3→#4** quando o CI estiver verde. D4 deixa de ser proposta e vira decisão; RF5/G1.2-A, G2.6-Q4 e a base de código deixam de ser condicionais/pendentes (G1.2-B descartado).

---

## 1. Problema

O usuário: *"Estamos demorando muito pra lançar um clipe"*. Medido: o que demora é a **presença humana**, não a máquina. E a presença é feita de **comandos**: ~88 por sessão, 42 com erro.

### 1.1 Uma sessão real: C003 (`sean-omalley`, 2026-12-12) [V]

Reconstruída pelos eventos `FIM` de `.cache/clippia/*-20261212-*.jsonl` (88 comandos entre 21:35 e 23:24) e por `cortes/003 TOMMY/_fontes/a/review.json`.

| Janela | O que o humano (com o agente) fazia | Presença | Máquina |
|---|---|---:|---:|
| 21:35–22:08 | 8 renders para ajustar título/legenda/música, um de cada vez | ~33 min | ~3 min |
| 22:06–22:27 | B-roll: buscar, baixar 3 trechos, **12 `clip` com erro seguidos em 3 min** (22:22–22:25) | ~21 min | ~2 min |
| 22:27–22:50 | 9 `render` com erro em < 2 s (argumento/caminho errado), render final, `clip-score` (2 com erro) | ~23 min | ~2 min |
| 22:50–22:54 | revisão e `clip-review` aprovado | ~4 min | 0 |
| 22:55–23:20 | **depois do clipe aprovado**: 4 `gatilhos-approve` com erro, 7 `gatilhos-draft` com erro, 4 `llm-models-refresh` | ~25 min | 2,2 min |
| 23:20–23:24 | revisão de novo (mesmo MP4, `review.json` com 2 aprovações) | ~4 min | 0 |
| **Total** | | **~109 min** | **~9 min** |

Os minutos de "presença" são a soma das janelas entre comandos (sessão contínua) [E sobre timestamps V]. Não é possível separar o tempo do agente do tempo do usuário; os dois estavam na mesma conversa, e o usuário precisava estar presente para decidir.

### 1.2 Minutos humanos por vídeo: baseline -> meta

| Atividade humana | Baseline (C003) | Meta por vídeo | Alavanca (fase) |
|---|---:|---:|---|
| Levar um episódio novo até `moments.md` (download, áudio, transcrição, swarm, comandos entre fases) | não medido; ≥ 5 comandos e passos manuais (WAV, `fontes.yaml`) [V] | 1 comando, presença ~0 | caminho único (F1) |
| Iterar título/legenda/música/B-roll em renders sucessivos | 33 min [V] | 8 min | prova visual no `make <ids>` + 1 edição em lote (F2) |
| Montar B-roll (buscar, baixar, corrigir erros) | 21 min [V] | 8 min | plano de B-roll pronto no `make` (F2) + dedup/reúso (F6) |
| Tentativa e erro de comando (erros em < 2 s) | ~15 min [E] | ~1 min | motivo do erro no log, próximo comando já preenchido, `workflow make <ids>` (F0, F1, F2) |
| Esperar render/score com a conversa aberta | ~5 min [E] | 0 | render em lote desacompanhado depois da prova (F2, F4) |
| Revisão final + `clip-review` | 4 min (+4 repetida) [V] | 3 min | pacote de revisão com comando pronto, sem revisão repetida (F4) |
| Gatilhos no meio do caminho | 25 min [V] | 0 por vídeo (≤ 3 min por campanha, 1 vez) | draft avulso `--if-needed` 1×/campanha, fora do `workflow run` (F3) |
| Postagem | não medido | ≤ 3 min | fila de postagem no pacote (F4) [H] |
| **Total por vídeo** | **~109 min** | **≤ 25 min** (≤ 15 min/vídeo num lote de 5) | |

Meta de lead time de calendário (download -> postado) fica secundária: ≤ 1 dia útil, porque a parte de máquina (transcrição 25–35 min, swarm ~6 min) roda **sem o humano** (§1.4).

### 1.3 Sintomas de que a trava humana hoje é cara [V]

| Sinal | Evidência |
|---|---|
| O caminho até `moments` nunca rodou inteiro pelo `workflow` | `workflow-*.jsonl` de 10/12 a 13/12: maior `wall_s` = 58 s; nenhuma execução cobriu transcrição (25–76 min) + swarm (~6 min) |
| Só **1** `clip-review` registrado em toda a base | `find Cortes -name review.json` -> só `sean-omalley/cortes/003 TOMMY/_fontes/a/review.json`; há ~25 MP4 de podcast e 4 postagens via Postiz (`.clippia/postiz/*.json`). A revisão acontece fora do registro (no chat) ou é pulada [H: perguntar, Q1] |
| A mesma saída foi aprovada 2 vezes | `review.json` `historico`: 22:54:20 e 23:23:29, mesmo `mp4_sha1` |
| 10/11 `gatilhos-draft` falharam; 4 `gatilhos-approve` falharam por falta de `--run` | logs de 11–12/12; `effects/cli.py:541` exige `--run`; `fases.json:13` não o mostra |
| `workflow status` manda rodar `units` com tudo pronto depois | `clippia workflow status --campaign sean-omalley` em 2026-12-13: `[falta] units`, `próximo: clippia units ...`; `fases.json:7` `"gera": []` |
| Falhas sem causa no log | `render` 28%, `clip` 46%, `swarm` 48% de `FIM status=erro`, sem motivo nem argv (`cli/output.py:104-137`); os `.log` de `workflow`/`transcribe`/`units` com erro estão vazios |

### 1.4 Máquina: só importa quando prende o humano

| Etapa | Tempo [V] | Prende o humano? | Decisão |
|---|---|---|---|
| Extração do WAV 16 kHz | segundos [E] | **Sim, hoje**: nenhum código cria `transcricao/audio/<ep>.wav`; é passo manual e a fase `transcribe` falha sem ele (`transcribe/cli.py:33,74-80`) | F1.1 |
| Transcrição (CPU, `medium.en`, 4 threads) | 25–35 min por episódio de 45 min (1,38–1,64x tempo real, `transcricao/*.progress.json`); até 76 min em live de 2 h | **Não**, se rodar sozinha em background | F1 (encadear); F7 (benchmark) |
| Swarm v4 | ~6 min (`episode_map` 277–322 s, `nota` 57–69 s) | Não, se encadeado; hoje são até 5 subprocessos (`fases.json:8-12`) | F1.3 (1 subprocesso) |
| `workflow run` parando em `gatilhos` | — | **Sim**: a fase é manual e vira o "próximo" antes do `make` (`fases.json:13`), embora `gatilhos.yaml` seja opcional no simple-plus (sem ele o pré-voo só avisa `fx_sem_gatilhos`: `edit/people.py:183,279`, `effects/core/triggers.py:9`) | F2.4 (`--run` preenchido; não bloqueante — decisão Q4 = sim, rev. 6); F3 (draft fora do run) |
| Plano de B-roll + pré-voo + prova por momento | ~1–2 min por momento [E] | Pouco: roda depois da escolha, em lote, num comando (`make <ids>`); o humano não precisa ficar | F2; custo aceito (D7) |
| Render simple-plus | ~41 s [V] | Pouco, se em lote | F4: render em lote depois das provas |

### 1.5 Defeitos de código que custam minutos humanos

Bugs do caminho até `moments` têm id `WV-xx` no plano vivo (`workflow-vivo.md`), que é onde o status é mantido.

| # | Defeito | Evidência | Fase |
|---|---|---|---|
| P1 | `FIM status=erro` sem motivo nem argv; `.log` vazio | [V] `cli/output.py:104-112,137` (WV-06) | F0 |
| P2 | `workflow status` aponta `units` para sempre; a fase é redundante (o swarm calcula as unidades) | [V] `fases.json:7` `"gera": []`; `swarm/runner.py:268-269,290-295` (WV-03) | F1 |
| P3 | Comando sugerido de `gatilhos-approve` sem `--run` | [V] `fases.json:13`, `effects/cli.py:541` | F2 |
| P4 | `gatilhos-draft` cria run antes de validar; modelo fixo sem checar catálogo; sem `--if-needed`; docstring cita `OPENROUTER_API_KEY` | [V] `effects/cli.py:634,695-697,670` | F3 |
| P5 | Fase `gatilhos` manual vira o "próximo" antes do `make` | [V] `fases.json:13-14`, `workflow/cli.py:86-87,97-99` | F2, F3 |
| P6 | Prova visual existe no `render`, mas não no caminho `workflow make` -> `swarm make --ids` -> `make_ids` | [V] `edit/cli.py:679`, `edit/render.py:793-1006`; `swarm/cli.py:759-766` sem `--contact-sheet`; `make.py:426-501` sem prova | F2 |
| P7 | `RESULTADO.md` não diz o que o humano precisa fazer nem em que ordem | [V] `make.py:288-325` | F4 |
| P9 | `make_ids` refaz B-roll (com LLM), pré-voo, render e score a cada reexecução | [V] `make.py:469-493` | F5 |
| P10 | `download-asset` baixa antes de saber se o trecho já existe | [V] `asset.py:155-168` | F6 |
| P11 | `build_index` ignora `item.visual` do manifesto (formato novo) | [V] `broll_reuse.py:94-98` | F6 |
| P12 | Transcrição: padrão nunca medido; `--batched` descarta `hotwords` | [V] `transcribe/cli.py:93-94`, `transcribe.py:137-138`, `01_extracao/CONTEXT.md:12` | F7 |
| P13 | Nenhum código extrai `transcricao/audio/<ep>.wav` de `bruto/`; a mensagem de erro cita `episodio.wav` | [V] `transcribe/cli.py:33,74-80`; Grep sem extração em `app/` (WV-01, WV-08) | F1 |
| P14 | Download só manual, com `<URL>` literal; `fontes.yaml` não guarda URL; `download-episode` pede para colar YAML à mão | [V] `fases.json:5`, `core/sources.py:39-59`, `download/cli.py:11` (WV-02) | F1 |
| P15 | `transcribe` depende de `bruto/*` inteiro: arquivo novo de outra live desatualiza todas as transcrições | [V] `fases.json:6`, `workflow/cli.py:36-38` (WV-04) | F1 |
| P16 | Sem progresso nem tempo por fase: pipe do filho sem `PYTHONUNBUFFERED`; `--compact` captura até o fim; `workflow-*.jsonl` só com `FIM` | [V] `workflow/cli.py:54-59`, `cli/output.py:115-117`; [H] buffering (WV-07) | F1 |
| P17 | Status/run por glob da campanha inteira nas fases por clipe; comando com apelido em vez do nome resolvido; `<ids>`/`<URL>` | [V] `fases.json:15-20`, `workflow/cli.py:41,68-69` (WV-10, WV-11) | F2 |
| P18 | `clip-audit` nunca roda dentro de fase | [V] `make.py` sem audit; só `score` em l.490 (WV-14) | F4 |

(P8 da rev. 3 — "humano escolhe ids e depois espera montar" — deixou de ser defeito: a espera é de um comando em lote, desacompanhado; D7.)

---

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | **≤ 25 min humanos por vídeo lançado** (≤ 15 em lote de 5) | proxy **[E]**, informativo — não reprova fase: cronômetro do usuário (F8, `workflow-vivo.md`) + sessões do `lead_time.py` |
| O2 | Toda falha explica o porquê | 100% dos `FIM status=erro` com `motivo` e `argv` |
| O3 | **Um comando até `moments.md`** | campanha com a fonte resolvida conforme a **Q9 (decidida: opção A — URL em `fontes.yaml`)** -> `clippia workflow run --campaign C` termina com `documentos/moments.md`; reexecução = 0 subprocesso (gatilhos-draft não é fase do run — D12) |
| O4 | **Um comando por lote de clipes** | `clippia workflow make --campaign C <ids>` deixa clip.json, broll.md, preflight.md, contact.jpg e pacote, sem render; `--render` no mesmo comando para o lote aprovado |
| O5 | Nunca adivinhar o próximo comando | `workflow status` imprime o próximo comando já preenchido (campanha resolvida, episódio, run); só `<ids>` e decisões do usuário ficam literais |
| O6 | Gatilhos fora do caminho do vídeo | `workflow run` não para em `gatilhos` e não gera draft (draft é avulso `gatilhos-draft --if-needed`, 1×/campanha, sugerido pronto no `status`/pacote); aprovação em 1 comando. Não bloquear o vídeo é a decisão **Q4 = sim** (D4, rev. 6) |
| O7 | Reexecução não gasta nada | `make_ids` no-op: 0 LLM, 0 pré-voo, 0 render |
| O8 | Zero download repetido de B-roll | 0 `yt-dlp` para URL+trecho já no manifesto com visual lido |

## 3. Não-objetivos

- **Não** automatizar `clip-review`, `gatilhos-approve`, OK do pré-voo nem `post-send --confirm`. A IA prepara, ordena, resume e escreve o comando; quem roda é o usuário.
- **Não** renderizar MP4 antes do OK do usuário na prova (regra: rascunho de IA exige pré-voo e OK antes de renderizar).
- **Não** preparar momentos antes da escolha do usuário (`--preparar N` removido na rev. 4): o usuário vê `moments.md` e escolhe.
- **Não** criar arquivos em `documentos/` (só `moments.md` tem exceção). O pacote fica no `RESULTADO.md` do run.
- **Não** comando novo de patch (`clip-edit --patch` da rev. 1): editar o `clip.json` e reexecutar já é o lote (`make.py:457-458` preserva a edição).
- **Não** acelerar render simple-plus (41 s) nem o swarm em si (~6 min).
- **Não** transcrição em nuvem/GPU/legenda do YouTube/transcrição parcial (Tree of Thoughts, `elicitacao-log.md`).
- **Não** incluir `gatilhos-draft` no `workflow run` padrão (rev. 5, D12): draft é configuração de campanha 1×/campanha, não artefato de episódio; como fase com `gera: []` ele nunca ficava "pronto" e rodava em toda reexecução, quebrando O3. Fica comando avulso robusto (`--if-needed`), sugerido pronto no `status`/pacote.
- **Não** passar hotwords automaticamente do workflow ao Whisper (rev. 5; era Q12/WV-13, órfã de RF/gate): YAGNI — a fonte de nomes não está decidida/declada (`fontes.yaml`? `REGRAS.md`?), o ganho não foi medido e com `--batched` o Whisper descarta `hotwords` (`transcribe.py:137-138`). `--hotwords` segue opção manual da CLI `transcribe` e é usado à mão no benchmark da F7. Sem RF e sem gate; revisitar só com fonte de nomes decidida pelo usuário.
- **Não** painel de métricas: um script de leitura em `docs/planejamento/_tools/` e a tabela de cronômetro em `workflow-vivo.md`.
- **Não** flag que mude diretório; **não** escrever em `bruto/` fora do download pedido; **não** apagar nada sem confirmação.

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Operador (Matheus) | Declarar a fonte, rodar 1 comando, voltar e escolher momentos; depois 1 comando por lote e decidir em lote | Ficar presente enquanto o agente tenta comandos, re-renderiza ou conserta gatilhos |
| Agente IA (Sonnet/Haiku) | Próximo comando pronto, motivo do erro, um comando por etapa, um bug por vez com teste | Rodar `clip-review`/`gatilhos-approve`; renderizar sem OK; escolher pelo usuário |
| Pipeline | Reusar o que já calculou | Perder nomes, metadados visuais ou licença |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito | Fase |
|---|---|---|
| RF1 | `FIM` com `status=erro` grava `motivo` (mascarado, ≤ 300 chars) e `argv` (string mascarada) | F0 |
| RF2 | `docs/planejamento/_tools/lead_time.py` (só leitura): por comando n/falhas/mediana/p90; top motivos; **sessões**; **minutos de máquina por fase do workflow** | F0 |
| RF3 | **Caminho único até moments:** `workflow run` encadeia download (fonte conforme Q9) -> WAV -> transcrição -> swarm (1 subprocesso) -> `moments.md` e para na escolha de ids; **não inclui `gatilhos-draft`** (D12); sem fase fantasma (`units` sai); `precisa`/`gera` por episódio (`{fonte}`); `--campaign` obrigatório; reexecução no-op | F1 |
| RF4 | `transcribe` extrai `transcricao/audio/<ep>.wav` (16 kHz mono, escrita atômica) da fonte do episódio quando falta | F1 |
| RF5 | **[DECIDIDA — Q9 = opção A, rev. 6]** `fontes.yaml` aceita `url:` por fonte (padrão existente do projeto) e `download-episode` sem `--url` usa a URL declarada; **não** há flag `--url` no `workflow run` (opção B descartada). Arquivo existente = no-op, sem `<URL>` literal e erro acionável quando a URL falta (gate G1.2 + G1.2-A) | F1 |
| RF6 | `workflow run` mostra progresso do filho e grava `STEP workflow-fase` com `wall_s` e `rc` por fase | F1 |
| RF7 | `swarm make --ids ... --contact-sheet` gera `contact.jpg` depois do pré-voo sem ERRO e sem `--render` | F2 |
| RF8 | `workflow make <ids>` (posicional; `--ids` como apelido) sempre com prova e sem render; `--render` renderiza o lote | F2 |
| RF9 | `workflow status` imprime o próximo comando já preenchido (nome resolvido da campanha, episódio, run do rascunho de gatilhos); depois de `moments`, sugere `workflow make` com os primeiros ids listados; fases por clipe resumidas numa linha; `gatilhos` com `--run` preenchido sempre, e **não bloqueante (decisão Q4 = sim, rev. 6)** | F2 |
| RF10 | `gatilhos-draft --if-needed` robusto como comando avulso 1×/campanha (**fora** do `workflow run` padrão — D12), sugerido pronto no `status`/pacote: valida modelo no catálogo antes; cria run só depois do YAML validado; `reasoning: "off"` | F3 |
| RF11 | `RESULTADO.md` vira **pacote de revisão** (ordem de risco, comandos prontos para o usuário, "já revisado" por `mp4_sha1`); `status`/`make` imprimem o caminho; `clip-audit` roda depois do render | F4 |
| RF12 | `make_ids` guarda chave sha1 (conteúdo do `clip.json` + receita + versão + flags) e pula passos já feitos | F5 |
| RF13 | `download-asset` procura URL normalizada + `start` ±0,05 s + `dur` ±0,2 s no manifesto antes do `yt-dlp`; `build_index` usa `item.visual` | F6 |
| RF14 | Benchmark de transcrição reproduzível; troca de padrão só com OK | F7 |

### 5.2 Não funcionais

- Camadas `cli -> factories -> core`; swarm importa de edit só por `factories/edit/api.py`; `workflow/` não importa `factories`/`cli` (`test_g94`).
- `workflow/*.py` ≤ 150 linhas cada, sem classes (`test_g97`, ampliado na F1.0).
- Escrita atômica (`core.atomicio` ou `.tmp` + `os.replace`) em estado e WAV novos.
- Testes sem rede, LLM ou ffmpeg (injetáveis existentes + `proof_fn`, `audit_fn`, `runner` do WAV).
- Nenhum segredo no log (`mask`).
- Caminhos só de `settings/*.yaml`.
- `BLOQUEADOS = {"clip-review", "gatilhos-approve", "render"}` (`workflow/cli.py:7`) não perde nenhum item.

## 6. Alternativas e escolha

| Critério (peso) | A: caminho único + decidir em lote | B: acelerar máquina (transcrição/render) | C: automatizar revisão com IA |
|---|---|---|---|
| Minutos humanos por vídeo (0,40) | **alto** (109 -> ≤ 25) | baixo (máquina já roda sozinha) | alto |
| Respeita regras duras (0,25) | sim | sim | **não** (IA nunca roda `clip-review`) |
| Risco de regressão (0,15) | baixo | médio (nomes na transcrição) | alto |
| Mensurável (0,10) | sim (F0, cronômetro) | sim | sim |
| Esforço (0,10) | ~500 linhas | ~80 linhas | — |
| **Veredito** | **escolhido** | entra como F7 (baixa prioridade) | **vetado** |

## 7. Solução

### 7.1 Visão do fluxo do usuário depois do PRD

```
(usuário)  declara a live em documentos/fontes.yaml (arquivo, tipo, url)   # 1x por live (Q9=A decidida, rev. 6)
(usuário)  clippia workflow run --campaign C                                         # 1 comando, em background:
(máquina)  download-episode -> WAV -> transcribe -> swarm run (1x) -> moments.md   # para aqui; gatilhos-draft NÃO entra no run (D12)
(usuário)  lê documentos/moments.md; `clippia workflow status --campaign C` já mostra:
             próximo: clippia workflow make --campaign C --episode E <ids>
(usuário)  clippia workflow make --campaign C --episode E m101 m203 m117           # clip.json + broll.md + pré-voo + prova + pacote, sem MP4
(usuário)  abre o pacote (caminho impresso), olha as provas, edita clip.json se quiser
           [1x por campanha, fora do run] clippia gatilhos-draft --campaign C --if-needed   # comando pronto no status/pacote
           [1x por campanha] clippia gatilhos-approve --campaign C --run <id>       # comando já escrito no pacote/status
(máquina)  clippia workflow make --campaign C --episode E m101 m117 --render       # lote; score e audit dentro
(usuário)  assiste os MP4s na ordem do pacote; cola os `clip-review` prontos        # ~2 min/clipe
(usuário)  postagem em lote (comandos `swarm post`/`post-send` no pacote)
```

### 7.2 F0 — medir e depurar
`executar()` grava `motivo`/`argv` no `FIM`. `lead_time.py` agrupa comandos em sessões (intervalo < 10 min) e soma minutos de máquina por fase do workflow (eventos da F1.4). É proxy de presença; a medida final é o cronômetro do usuário (`workflow-vivo.md`).

### 7.3 F1 — caminho único até moments (prioridade 1)
`transcribe` extrai o WAV quando falta; `download-episode` resolve a URL conforme a **Q9 = opção A** (`fontes.yaml` via `url:`; sem flag `--url` no `workflow run`); `fases.json` perde `units`, ganha `{fonte}` e o grupo `swarm` (uma invocação); `workflow run` mostra progresso e grava o tempo de cada fase; `--campaign` obrigatório; teste "campanha do zero" com `EXEC` que materializa artefatos; depois, prova numa campanha real com o protocolo de `workflow-vivo.md` (rodar, registrar bug, corrigir, testar, rerodar).

### 7.4 F2 — `make <ids>` e status com comando pronto (prioridade 2)
`make_ids` ganha `proof_fn` (padrão `visual_proof`, `make.py:146`); `swarm make --contact-sheet`; `workflow make <ids>` sempre com prova e sem render (sem flag `--prova`). `status` mostra o próximo comando com campanha/episódio/run preenchidos; `gatilhos` ganha `--run` preenchido sempre e pendência **não bloqueante (Q4 = sim, decidida na rev. 6)**; fases por clipe resumidas.

### 7.5 F3 — gatilhos dentro das fases
`gatilhos-draft --if-needed` robusto como comando avulso 1×/campanha, **fora** do `workflow run` padrão (D12), apenas sugerido pronto pelo `status`/pacote. A aprovação continua humana; ser não bloqueante para o clipe é a decisão **Q4 = sim** (D4, rev. 6).

### 7.6 F4 — pacote de revisão (o coração da decisão humana)
`write_result` (`make.py:288-325`) em ordem de risco, com comandos prontos para o usuário colar (`<aprovado|rejeitado>` literal), seção "já revisado" por `mp4_sha1`, e `clip-audit` depois do render.

### 7.7 F5 — cache no-op do `make_ids`; F6 — assets; F7 — transcrição
Chave pelo conteúdo do `clip.json`; dedup por URL+trecho (o `video_id` só existe depois do download); `build_index` lendo `item.visual`; benchmark de transcrição medindo nomes com `--hotwords` manual na CLI do bench (o `--batched` descarta `hotwords`; passar nomes pelo workflow está fora de escopo — §3).

## 8. Métricas de sucesso

| Métrica | Baseline | Alvo | Como medir |
|---|---|---|---|
| **Minutos humanos por vídeo lançado** (proxy **[E]**) | ~109 (C003) [E: soma de janelas entre comandos; timestamps V, soma E — §1.1] | ≤ 25; ≤ 15 em lote de 5 **[E]** | cronômetro do usuário (`workflow-vivo.md`) — informativo, não reprova fase (G8.3) |
| Comandos digitados até `moments.md` | ≥ 5 + passos manuais (WAV, YAML) [V] | 1 | protocolo de rodada (`workflow-vivo.md`) |
| Comandos digitados de `moments.md` até MP4 revisável | não medido | 2 (`make <ids>`, `make <ids> --render`) | idem |
| Duração de sessão por clipe aprovado (proxy **[E]**, não gate) | 109 min [E, idem acima] | ≤ 30 min **[E]** | `lead_time.py --sessoes` — informativo (G8.1) |
| Comandos com erro por sessão | 42 de 88 na sessão do C003 [V] | ≤ 5 | `lead_time.py` |
| Renders por clipe aprovado | 8 [V] | ≤ 2 | logs |
| Revisões repetidas do mesmo MP4 | 1 em 1 [V] | 0 | `review.json` |
| `workflow run` parado em `gatilhos` | sempre sem `gatilhos.yaml` [V] | nunca | teste G3.2 |
| `FIM erro` com motivo | 0% [V] | 100% | `lead_time.py` |
| Transcrição (parede, desacompanhada) | 1,38–1,64x tempo real [V] | ≥ 3,5x [H] | `progress.json` |

**Nota (§8):** as linhas de minutos humanos são proxies **[E]** (o baseline ~109 min é soma de janelas entre comandos — timestamps [V], soma [E]; §1.1). Elas **não reprovam fase** (G8.1/G8.3 informativos em `gates.md`); o que reprova é a contagem de comandos/erros e os testes.

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação |
|---|---|---|---|---|---|
| R1 | Pacote de revisão "convida" a aprovar sem assistir | 5 | 3 | 15 | O pacote nunca traz `--estado aprovado` sozinho; `clip-review` exige `--saida` que só existe depois do render; registro mostra `origem` |
| R2 | Download automático baixa a coisa errada ou sem pedido | 4 | 2 | 8 | Só baixa URL dada pelo usuário conforme a Q9 decidida (opção A: declarada via `url:` em `fontes.yaml`); nunca sobrescreve; nome vem da fonte declarada |
| R3 | **[ativo — Q4 = sim decidida, rev. 6]** Gatilhos não bloqueante -> vídeos saem sem foto de pessoa/B-roll de evento | 3 | 3 | 9 | Pré-voo já avisa `fx_sem_gatilhos`; pacote e status destacam "gatilhos pendentes" com o comando |
| R4 | Prova aprovada mas áudio/sincronia ruins | 3 | 3 | 9 | Pacote avisa quando `music` mudou; MP4 ainda é assistido antes do `clip-review` |
| R5 | Cache do `make_ids` serve resultado velho | 4 | 2 | 8 | Chave pelo conteúdo do `clip.json`; MP4 tem de existir; teste |
| R6 | Modelo de transcrição mais rápido erra nomes | 4 | 3 | 12 | Gate de nomes + similaridade; troca só com OK |
| R7 | Agrupar o swarm num subprocesso esconde em qual fase falhou | 2 | 3 | 6 | O `swarm run` já imprime "Parou em"; `STEP workflow-fase` grava `rc`; `--until` continua para isolar |
| R8 | `argv` vaza segredo | 5 | 1 | 5 | `mask()` + teste |
| R9 | Subagentes em paralelo colidem nos mesmos arquivos | 3 | 4 | 12 | Faixas de arquivo disjuntas e worktree isolado (`workflow-vivo.md`, "Regras de paralelismo") |
| R10 | Implementar sobre `main` com a pilha de PRs aberta gera conflito | 3 | 4 | 12 | **Q11 decidida (rev. 6):** implementar sobre o topo da pilha (`feat/edit-recipes-effects`, feito) e mergear a pilha em ordem **#1→#2→#3→#4** quando o CI estiver verde; ordem de merge em `workflow-vivo.md` |

## 10. Decisões

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Métrica = minutos humanos por vídeo | Tempo de máquina | Pedido do usuário; máquina já roda desacompanhada |
| D2 | Preparar o que dá antes, decidir em lote | Uma conversa por clipe | C003: 109 min de presença para 9 de máquina |
| D3 | IA escreve o comando de revisão, usuário executa | IA executa `clip-review`/`gatilhos-approve` | Regra dura |
| D4 | **[DECIDIDA — Q4 = sim, rev. 6]** Gatilhos **não bloqueante**: o workflow segue sem `documentos/gatilhos.yaml` aprovado; `gatilhos-draft` fora do run padrão (D12) | Manter parada obrigatória | `gatilhos.yaml` é opcional no simple-plus; travava 25 min. Gate G2.6-Q4 deixa de ser condicional |
| D5 | Transcrição como F7 | Prioridade 1 (rev. 2) | Não prende o humano se roda sozinha |
| D6 | Pacote no `RESULTADO.md` do run | `documentos/revisao.md` | `documentos/` só por comando do usuário; conflito com `campaign-context` (Q7) |
| D7 | **Sem `--preparar N`** (rev. 4) | Montar os top-N antes do humano chegar | Flag extra, segundo caminho para o que `moments` já faz, e obriga a decidir "quantos?" antes de ver os momentos (usuário, 2026-12-13) |
| D8 | **Caminho único até moments é a prioridade 1** (rev. 4) | Começar pelo pacote de revisão | Sem o caminho confiável, nenhum ganho depois aparece; ~88 comandos/sessão, 42 com erro |
| D9 | `workflow make <ids>` posicional e sempre com prova | Flag `--prova` | Menos flags; render continua só com `--render` |
| D10 | Remover a fase `units` do `fases.json` | `pronta*` inferida (rev. 3) | O swarm já calcula as unidades; a fase só gerava a dica errada |
| D11 | Plano vivo (`workflow-vivo.md`) para bugs da campanha real | Bugs no chat ou no `progresso.md` | Usuário e subagentes atualizam em tempo real; fila com arquivos exatos evita colisão |
| D12 | **`gatilhos-draft` fora do `workflow run` padrão; hotwords fora de escopo** (rev. 5) | Fase automática `gatilhos_draft` com `gera: []`; hotwords pelo workflow sem fonte decidida | Draft é config de campanha 1×, não artefato de episódio — a fase nunca ficava pronta e quebrava O3/G1.6. Hotwords: ver §3 (YAGNI). Correção de consistência; não decide Q4/Q9/Q11 |

**Decisão vigente × pendente (rev. 6):** vigentes = D1–D12 (incl. D4) e os fatos de código citados. **Decididas na rev. 6:** **Q4** (gatilhos não bloqueante, D4), **Q9** (opção A, `url:` em `fontes.yaml`; RF5/F1.2/G1.2-A) e **Q11** (implementar sobre o topo da pilha, feito; mergear #1→#2→#3→#4 quando o CI estiver verde). Seguem pendentes, sem gate que dependa delas antes da resposta: **Q6** (F7), **Q8** (cronômetro, informativo) e **Q10** (campanha de teste, G1.7), como gates condicionais já marcados. Q1/Q2/Q5/Q7 não têm gate dependente. Q12 foi encerrada como fora de escopo (§3).

## 11. Perguntas em aberto (para o usuário)

Gates marcados `[Qn]` em `gates.md` só valem depois da resposta; até lá são "pendente de decisão" e **não reprovam fase**. Nenhum gate de fase depende de Q1, Q2, Q5 ou Q7.

1. **Q1 — Revisão hoje:** só 1 `clip-review` foi registrado. Você revisa no chat e não registra, ou nem sempre revisa? Isso muda se o pacote deve focar em "registrar rápido" ou em "assistir rápido".
2. **Q2 — Aprovação em lote:** quer um `clippia clip-review --lote <arquivo>` em que **você** preenche a decisão de cada clipe num arquivo e roda 1 comando? (A IA nunca preencheria a coluna de decisão.) Ou prefere colar 1 comando por clipe?
3. ~~Q3 — Preparar quantos~~ — **removida na rev. 4** (D7).
4. ~~**Q4 — Gatilhos não bloqueante**~~ — **DECIDIDA na rev. 6: sim.** O workflow segue sem `documentos/gatilhos.yaml` aprovado (gatilhos não bloqueante; `gatilhos-draft` fora do run padrão, D12). D4 é decisão vigente e o gate G2.6-Q4 deixa de ser condicional (o núcleo — `--run` preenchido e `_seguro` — vale já).
5. **Q5 — Prova visual:** a folha 540 px basta para aprovar título/legenda/B-roll, ou quer preview de vídeo em baixa resolução?
6. **Q6 — Transcrição (F7):** autoriza ~1 h de CPU em background para o benchmark? Em qual campanha/episódio?
7. **Q7 — campaign-context:** o `clips.md` daquele PRD (e o avaliador `etapas.yaml` da branch `feat/campaign-context`) deve absorver o pacote de revisão e o "próximo passo" no futuro, ou este segue independente?
8. **Q8 — Cronômetro (F8):** aceita cronometrar 1 episódio real (presença por fase) na tabela de `workflow-vivo.md`?
9. ~~**Q9 — De onde vem a URL do episódio (F1.2)**~~ — **DECIDIDA na rev. 6: opção A.** Campo `url:` em `documentos/fontes.yaml` (padrão existente do projeto), escrito pelo usuário uma vez, e `workflow run` baixa sozinho; **não** via flag `--url` no `workflow run` (opção B descartada). F1.2 implementa a opção A (gate G1.2-A; G1.2-B descartado).
10. **Q10 — Campanha de teste:** qual campanha (existente do zero, ou nova com `clippia campaign-init`) e qual live? Duas lives -> `--episode` obrigatório em todos os comandos.
11. ~~**Q11 — Pilha de PRs (#1-#4)**~~ — **DECIDIDA na rev. 6:** implementar sobre o topo da pilha (`feat/edit-recipes-effects` — feito) e **mergear a pilha em ordem #1→#2→#3→#4 quando o CI estiver verde**. A base de código é o topo da pilha.
12. ~~**Q12 — Hotwords**~~ — **encerrada na rev. 5: fora de escopo** (§3, D12). O workflow não passa nomes ao Whisper; `--hotwords` segue manual na CLI/bench. Só reabre com fonte de nomes decidida pelo usuário.
