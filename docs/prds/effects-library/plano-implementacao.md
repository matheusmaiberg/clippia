# Plano de implementação — Biblioteca de efeitos, caminhos e aprovação

**PRD:** `docs/prds/effects-library/prd.md` · **Gates:** `docs/prds/effects-library/gates.md` · **Log:** `docs/prds/effects-library/elicitacao-log.md`
**Regra de execução:** o Opus planeja e revisa cada fase (só leitura), e o Sonnet executa. Cada fase vira vários commits semânticos (feat/fix/test/docs, um por subetapa); os testes da fase ficam verdes e o gate só fecha no fim, com todos os commits no histórico. Depois de cada fase que toca código: `graphify update .`.
**Estimativa relativa:** P (≤ meia sessão), M (1 sessão), G (2+ sessões).
**Três trilhas:**
- **F (efeitos):** estrangulamento byte-idêntico do `graph.py` e camada de intenção.
- **P (caminhos):** layout de clipe e assets por episódio.
- **R (aprovação):** registro `clip-review/1`.

**Regras transversais:**
- Até a F8, nenhuma fase muda o texto do filtro nem as entradas de receita.
- Fase marcada **[dados do usuário]** move arquivos em `C:\Users\mathe\Videos\Cortes`. Ela tem dry-run obrigatório, aplicação só com `--confirm <sha1 do plano>` dado pelo usuário, diário com mapa inverso e rollback.
- Fase marcada **[muda comportamento]** tem regra própria no PRD (D13/D14).

| Requisito / objetivo | Fase | Gate |
|---|---|---|
| RF15 / O9 — receita genérica sem dado de campanha | F0 | G0.6 |
| RF14 / O10 — assets por episódio | P2 (escrita) + P4 (consolidação) | GP2.5, GP4.1-GP4.5 |
| RF17 / O12 — layout de clipe e porta única | P1 (leitura) + P2 (escrita) | GP1.1-GP1.6, GP2.1-GP2.4 |
| RF18 / O12 — migração reversível | P3 | GP3.1-GP3.10 |
| RF16 / O11 — registro de aprovação | R1 | GR.1-GR.7 |

## Linha do tempo e dependências

| Ordem | Fase | Depende de | Pode correr junto com |
|---|---|---|---|
| 1 | F0 rede de proteção | — | — |
| 2 | P1 porta única de caminhos + leitor duplo | F0 | — |
| 3 | P2 escrita no layout novo + assets por episódio (escrita) | P1 | — |
| 4 | P3 migração dos clipes existentes **[dados do usuário]** | P2 | F1-F8 (arquivos diferentes) |
| 4 | P4 consolidação de assets por episódio **[dados do usuário]** | P3 | F1-F8 |
| 4 | F1 núcleo de efeitos | F0, P2 | P3, P4 |
| 5 | F2 loudnorm · F3 zoom · F4 áudio/sons · F5 B-roll | F1 (F5 também F3, F4) | P3, P4 |
| 6 | F6 CLI/índice/semântica | F2 (repete a cada efeito migrado) | — |
| 7 | F7 macros e conflitos | F5, F6 | F8 |
| 7 | F8 restante + ponte motion | F5 | F7 (nunca no mesmo `graph.py` ao mesmo tempo) |
| 8 | R1 registro de aprovação | P2 | F7/F8 |
| 9 | F9 intenção + gatilhos por campanha | F6, F7, R1 | — |
| 10 | F10 avaliação | F9, R1 | — |
| 11 | P5 remoção do leitor legado | P3, P4 + 2 semanas sem render no legado | — |

**Por que a trilha P vem antes da F1** (PRD §13.8): `review.json`, `effects_lock`, `asset:<id>`, `saida.json` e `score.json` por versão nascem dentro de `_fontes/<v>/`, então definir o layout antes evita migrar duas vezes. A F1-F8 é refatoração com fixture sintética e não depende de disco. Assets e layout mexem nos mesmos pontos de código. Quanto antes migrar, menos clipe velho. O custo é atrasar a F1 em 1-2 sessões.

**Não há P0.** Inventário e baseline são leitura (dry-run de P3/P4) e já estão na F0/GP3.1/GP4.1. **P3** é a migração dos clipes (§13.6); **P4** é a consolidação dos assets (§11.5.3); **P5** é a remoção do leitor legado (§13.7) e fica por último — a trilha “antes da F1” vale para P1/P2, não para P5.

| Fase | Onde no PRD | Entrega |
|---|---|---|
| P1 | §11.5.1 + §13.5 | porta `core.cliplayout`, leitura dupla, settings |
| P2 | §11.5.2 + §13.3 | escrita no layout novo + assets por episódio |
| P3 | §13.6 | migração dos clipes |
| P4 | §11.5.3 | consolidação dos assets |
| P5 | §11.5.4 + §13.7 | remoção do leitor legado |

---

## F0 — Rede de proteção · P · Sonnet

Entregáveis:
1. Golden de `podcasts/simple/plus-hook-first` (hoje ausente): `UPDATE_GOLDEN=1 clippia test`, diff revisado com o usuário, versionado.
2. Quatro fixtures de estresse em `app/tests/test_render_snapshots.py` (`_stress__speed115_broll_music_sfx`, `_stress__split_photos_track_pops`, `_stress__overlay_watermark_center`, `_stress__many_cameras`).
3. Golden do `audio_plan` e da variante `loudnorm_measured` para 2 receitas.
4. Teste de determinismo de `graph.build`.
5. **Defeito `fortnitecreative`** (confirmado pelo usuário): remover `post.base_tags: ["fortnitecreative"]` de `recipes/podcasts/simple/recipe.json` (vira `[]`). Declarar `"campanha": "fortnite-creative"` em `recipes/gaming/split-uefn` e `split-uefn-emiru`, que são da campanha Emiru/Fortnite e carregam `fortnitecreative,uefn`. Schema `recipe-1` aceita `campanha` (string, apelido de `settings/campaigns.yaml`). Tags não entram no filtro, então o golden não muda [H: conferir que `post` não entra em `Plan`].
6. Teste novo `app/tests/test_recipes_sem_campanha.py` (gate G0.6).
7. Fechar as 6 falhas de base de progresso.md (2026-12-07 23:00; 4 falhas + 2 erros): test_recipe_families (plus-hook-first sem extends), test_render_snapshots (golden ausente), test_arquitetura (2 hashes), test_swarm_replay (critic.aggravate → KeyError '-'), test_transcript_health (dado local). Commits separados; se alguma for ambiente e não puder ser corrigida, registrar exceção no G0.8 com OK do usuário.

Arquivos: `app/tests/test_render_snapshots.py`, `app/tests/golden/recipes/*`, `app/tests/test_recipes_sem_campanha.py`, `app/factories/edit/recipes/podcasts/simple/recipe.json`, `app/factories/edit/recipes/gaming/*/recipe.json`, `app/factories/edit/schemas/recipe-1.schema.json`.
Rollback: reverter o commit.
Gate: G0 + G0.6.

---

## P1 — Porta única de caminhos e leitor duplo · M · Opus desenha a API, Sonnet implementa

Entregáveis:
- `app/core/cliplayout.py`: `parse_clip_ref` (aceita `C01`, `c1`, `1`, `001`, `001 Título`, caminho), `clip_dir`, `layout_of` (`novo`|`legado`), `version_dir`, `artifact(c, ref, v, nome)` (nomes fixos novos e `<rn>.<ext>` legado), `next_version` (letra única por clipe nos dois layouts), `safe_title`, `folder_name`, `resolve_asset` (`asset:<id>` + nome simples legado).
- `settings/naming.yaml`: bloco `clipes` ganha `pasta: "{num:03d} {titulo}"`, `titulo_max: 60`, `caminho_max: 240`, `nao_classificados: "_nao-classificados"`, `versao_arquivos: {clip: clip.json, receita: recipe.json, filtro: filter.txt, ...}; naming.assets: {broll: "broll", fotos: "fotos", sons: "sons", manifest: "_manifest"}`. `settings/paths.yaml`: `pastas.assets: "assets"`, `roots.biblioteca` (mesmo valor atual de `content/assets`).
- pastas.cortes continua em paths.yaml; não criar cortes em naming.yaml (o PRD §13.2 lista por engano). As chaves novas em settings/*.yaml entram só com OK do usuário (AGENTS §3).
- Troca de **todos** os pontos levantados no PRD §13.5 para a porta, **sem mudar o comportamento no layout legado** (a escrita continua indo para o legado nesta fase).
- Teste de arquitetura: fora de `core/cliplayout.py`, nenhum `c.cortes /` e nenhum `re.fullmatch(r"C\d+")` em `app/factories` e `app/core`.
- Fixture de campanha em `tmp` com **dois layouts** (um clipe legado, um novo) usada pelos testes de `render --dry`, `clip-score`, `swarm-post`, `clip-audit`, `track`, `moments` (`_clip_used_ranges`, `_approved_examples`), `status` e `download-asset`.

Arquivos: `app/core/cliplayout.py` (novo), `app/core/{naming.py, paths.py}`, os módulos da tabela §13.5, `settings/{naming,paths}.yaml`, `app/tests/test_cliplayout.py` (novo), `app/tests/test_arquitetura.py`, testes existentes que montam `cortes/C##` à mão.
Rollback: reverter; o layout legado é o único escrito.
Gate: GP1.

## P2 — Escrita no layout novo + assets por episódio (escrita) · M · Sonnet

Entregáveis:
- `render` cria `cortes/<NNN> <Título>/` para clipe **novo** (o título vem de `clip.json.title` com fallback, e a pasta congela) e grava em `_fontes/<v>/` com nomes fixos + `saida.json`. A promoção para a raiz segue o PRD §13.3. Clipe que ainda está no legado continua sendo escrito no legado até a P3, para não misturar layouts na mesma pasta.
- `clippia clip-rename --clip <ref> [--from-title]` (comando do usuário, com diário).
- `download-asset` grava em `assets/<episódio>/broll/` + `_manifest/` e registra `usado_em` quando `--clip` é passado. `clippia assets-index --campaign C` gera `_manifest/manifesto.json` por episódio e lista duplicatas (só escreve o manifesto).
- Sons: `assets-scan` importa os 19 sons do media-use para a biblioteca global (`fonte: media-use/Pixabay`, `licenca: livre`, `ia_gerado: null` até revisão); sintetizados ganham entrada `synth:<nome>`.

Arquivos: `app/factories/edit/render.py`, `app/factories/download/asset.py`, `app/factories/assets/{manifest.py, cli.py}`, `app/core/cliplayout.py`, `app/factories/edit/sfx_bus.py` (manifesto), testes.
Rollback: reverter; clipes criados no layout novo continuam legíveis pelo leitor duplo (que fica).
Gate: GP2.

## P3 — Migração dos clipes existentes · M · Sonnet · [dados do usuário]

Entregáveis:
- `clippia cortes-migrate --campaign C [--clip ref]`: dry-run (padrão), `--apply --confirm <8 hex>`, `--rollback <timestamp>`, `--check` (conta pastas legadas). Regras completas no PRD §13.6: mapa de arquivos, letras determinísticas, promovida por receita, `clip-<v>.json` deduplicado por sha1, `_nao-classificados/`, reescrita controlada dos caminhos absolutos internos ao clipe (originais em `.clippia/migracoes/<ts>/originais/`), relatório de `tracking.md` e `.clippia/runs`.
- Diário `.clippia/migracoes/<ts>/diario.jsonl` escrito **antes** de cada operação; renames atômicos; 3 tentativas para WinError 5/32; parada por clipe; retomada idempotente.
- **Execução real**, campanha por campanha, cada uma com o próprio dry-run lido pelo usuário: `david-benavidez` (14 pastas), depois `Emiru/Fortnite` (67), `shannon-briggs` (4 vazias em `Cortes\`). `content/` (legado) **não** entra.
- Reescrita de `documentos/tracking.md`, se houver caminho velho: comando separado [H: nome da flag a definir; o PRD só exige confirmação separada], com confirmação própria.

Arquivos: `app/factories/edit/migrate.py` (novo) ou factory `cortes` [decidir na revisão do Opus: o comando mexe em layout de saída, então fica na `edit`], `app/core/cliplayout.py`, `app/tests/test_cortes_migrate.py` (novo, fixture em `tmp` copiando a **estrutura** real do `C01`/`C02` com arquivos de bytes sintéticos).
Rollback: `--rollback <ts>`. Nada é apagado.
Gate: GP3.

## P4 — Consolidação de assets por episódio · P · Sonnet · [dados do usuário]

Entregáveis: `clippia assets-migrate --campaign C` (dry-run, `--apply --confirm`, `--rollback`), com os assets de `<clipe>/assets/` indo para `assets/<episódio>/broll/` com sidecar e folha, `legado.json` (caminho antigo -> id) e duplicatas por sha1 juntadas (a cópia extra vai para `_fontes/_nao-classificados/` e só é apagada com confirmação separada). O episódio de cada clipe vem do `clip.json.episode`; clipe sem episódio = fica e entra no relatório.
Arquivos: `app/factories/assets/migrate.py` (novo), `app/core/cliplayout.py`, testes.
Rollback: `--rollback <ts>`.
Gate: GP4.

## P5 — Remoção do leitor legado · P · Sonnet

Só quando: `cortes-migrate --check` = 0 pastas legadas em todas as campanhas de `settings/campaigns.yaml`, `assets-migrate --check` = 0 e 2 semanas sem render no legado (log). Remove os ramos legados de `core/cliplayout.py`, as chaves `naming.clipes.assets`/`manifesto` e o cálculo de versão por receita (`swarm/make.py::next_letter` antigo). A data fica registrada no `app/ARCHITECTURE.md`.
Gate: GP5.

---

## R1 — Registro de aprovação · M · Opus desenha `clip-review/1`, Sonnet implementa

Entregáveis:
- `clippia clip-review --campaign C --clip <ref> --saida <receita>[-<v>] --estado aprovado|rejeitado [--motivo ...] [--nota ...] [--fx fxNN=aceito|rejeitado:motivo] [--faltou unit:palavra:familia]`. Grava `_fontes/<v>/review.json` (layout novo; no legado, `<rn>.review.json`) preso ao `mp4_sha1` e ao `clip_json_sha1`, com histórico. Aprovar promove a versão (PRD §13.3).
- `--reindex` gera `.clippia/avaliacao/revisoes.jsonl` (derivado).
- Estado `postado` derivado do `tracking.md`; `clippia status` mostra rascunho/aprovado/rejeitado/desatualizado/postado por saída.
- Rejeição com motivo de efeito gera linha `errors/1` em `runs/erros.jsonl` (o `clip-audit` e a seleção já leem).
- Proposta de texto para o `AGENTS.md` §3 e para a skill `/clippia`: "a IA nunca roda `clip-review` nem `gatilhos-approve`". **Não** editar sem OK do usuário.

Arquivos: `app/factories/edit/review.py` (novo), `app/factories/edit/cli.py`, `app/factories/status/cli.py`, `app/core/cliplayout.py`, `app/tests/test_clip_review.py`.
Rollback: reverter; nenhum dado existente muda.
Gate: GR.

---

## F1 — Núcleo `factories/effects` · M · Sonnet

`app/factories/effects/{factory.json, cli.py}`, `core/{contract.py, effect-1.schema.json, slots.json, slots.py, registry.py, timebase.py, expr.py}`; `expr.py` recebe `_step_tree`/`track_expr` (o `graph.py` importa de lá); registro imutável + overlay de sessão; teste de arquitetura (`effects` só importa `core`); `EffectContext.assets` lendo `core.cliplayout.resolve_asset`.
Gate: G1.

## F2 — `audio.loudness.loudnorm` · P · Sonnet
Efeito + golden nos 3 modos; `_audio_tail` chama o registro; `_loudnorm_filter` sai. Gate: G2.

## F3 — `video.zoom.intro-settle` (modifier) · M · Sonnet
Host de modifiers no layout; some o `duration * speed` de `graph.py:119, 284`; a otimização do split com `amount == 0` fica. Gate: G3.

## F4 — Resto do áudio + sons por id · M · Sonnet · [muda comportamento: D13]
`audio.edge.segment-fade`, `audio.sfx.cue` (sons por id de manifesto/`synth:`), `audio.music.bed-ducked`; `volume` linear legado preservado. `fx_som_desconhecido` como **AVISO** a partir daqui, mais o comando `clippia effects validate --sounds --scan-clips --campaign C`, que varre `clip.json`, `visual_plan` e `cues` reais. **Sons não têm arquivo próprio:** effects/sounds.json não existe na rev3; o banco de sons é uma visão do manifesto do episódio/global (§7.1/§11). Não criar esse arquivo. Gate: G4.

## F5 — B-roll + transições · M · Sonnet
`video.broll.fullscreen` (param `asset`), `video.transition.{slide-in,settle}`, swoosh como evento do adaptador; regras de 2 s/layout/sobreposição saem do motor para o contrato; alocador por `input_rank`. Gate: G5.

## F6 — CLI, índice, semântica · M · Sonnet + revisão Opus + OK do usuário nos textos
`effects list|show|validate|index|explain-order`, índice compacto, validação cruzada `semantics` × contrato, schemas com `effects[]`/`effects_lock`. Gate: G6.

## F7 — Macros e conflitos · M · Opus desenha `compose.py`, Sonnet implementa · [muda comportamento: D13 e D14]
- `compose.expand` e os três macros (`broll.smooth` como `default_for`, `emphasis.punch-hit` LAB, `interlude.ducked` LAB) com validação das etapas 3-6.
- **D14:** `fx_overlay_duplo` como ERRO **desde já**, no `recipe.load` e no pré-voo. Pode ser antecipado para qualquer fase anterior, porque nenhuma receita atual combina os dois. Sem ciclo de AVISO.
- **D13:** `fx_som_desconhecido` vira ERRO no gate desta fase, se a varredura da F4 der 0 desconhecidos em todas as campanhas. Se não der, os achados são corrigidos e o gate só fecha depois disso.
Gate: G7.

## F8 — Restante do vídeo + ponte motion · G · Sonnet (F8a/F8b)
F8a: layouts, framing, overlays, texto ASS; `graph.build` ≤ 40 linhas. F8b: `effects/lib/motion/<tipo>/effect.json` para os 9 tipos (templates de IA aceitos no enum: não são "IA gerada"), com o planejador lendo o índice e sem mutação de `MI.CATALOG`. Gate: G8.

## F9 — Intenção + gatilhos por campanha · G · Opus desenha prompt e detectores, Sonnet implementa · [nova funcionalidade, LAB]

Entregáveis:
1. `effects/core/triggers.py` (detectores sem dado embutido).
2. `gatilhos/1`, com três comandos:
   - `clippia gatilhos-draft --campaign C [--episode E] [--from-legacy <arquivo>]`: a IA `:free` grava o rascunho em `.clippia/runs/<id>/`.
   - `clippia gatilhos-approve --campaign C --run <id> [--replace]`: comando do usuário, grava `documentos/gatilhos.yaml`.
   - `clippia gatilhos-show`.
3. Sem `gatilhos.yaml` aprovado: `fx_sem_gatilhos` e nenhum candidato semântico. `auto_people` passa a ler `pessoas` da campanha.
4. **Migração do léxico legado:** `gatilhos-draft --from-legacy app/factories/edit/broll_lexico.json --campaign david-benavidez`, o usuário revisa e aprova, e depois `broll_lexico.json` sai do `app/`. Em `broll_slots.py`, o `guest="David Benavidez"` e o `" boxing"` saem e passam a vir de `busca.*` da campanha. O apelido `david-benavidez` em `settings/campaigns.yaml` só entra com OK do usuário (pergunta 3 do PRD).
5. `app/prompts/fx_selector_v1.md`, agente `fx_selector.py` (2 passos, 1 reparo, descarte), `clippia swarm-fx` grava `clip-ai-draft.json` e roda `--preflight-only`.
6. `clippia effects eval` com rótulos vindos do `clip-review/1` (PRD §12.4) e do conjunto cego.

Arquivos: os novos acima, `app/factories/edit/{broll_slots.py, helpers.py, people.py}`, `app/ARCHITECTURE.md`.
Gate: G9.

## F10 — Avaliação e calibração · M · Sonnet + usuário + Opus
Rodar `effects eval` (2-3 modelos `:free` × linha de base), ajustar `semantics` (cada ajuste sobe o `minor`), 20 rascunhos reais com review e decisão de LAB. Gate: G10.

---

## Resumo

| Fase | Tamanho | Executa | Toca dados do usuário? | Muda o filtro? | Gate |
|---|---|---|---|---|---|
| F0 | P | Sonnet | não | não | G0 + G0.6 |
| P1 | M | Opus API + Sonnet | não | não | GP1 |
| P2 | M | Sonnet | só clipes/assets novos | não | GP2 |
| P3 | M | Sonnet + **confirmação do usuário** | **sim (move)** | não | GP3 |
| P4 | P | Sonnet + **confirmação do usuário** | **sim (move)** | não | GP4 |
| P5 | P | Sonnet | não | não | GP5 |
| R1 | M | Opus formato + Sonnet | grava `review.json` só por comando do usuário | não | GR |
| F1-F5 | P/M | Sonnet | não | não | G1-G5 |
| F6 | M | Sonnet + Opus | não | não | G6 |
| F7 | M | Opus + Sonnet | não | não (receitas existentes) | G7 |
| F8 | G | Sonnet | não | não | G8 |
| F9 | G | Opus + Sonnet | `documentos/gatilhos.yaml` só por comando do usuário | só em clipes novos com `effects[]` | G9 |
| F10 | M | Sonnet + usuário + Opus | não | não | G10 |

A ordem de execução é a da tabela “Linha do tempo”; a ordem das seções é de leitura. R1 pode rodar em paralelo com F7/F8; P5 é sempre a última.

Fora do plano, de propósito: backend remocn, remoção de `edit/adapters/` (limpeza separada, com OK), `recipe.layers` do PRD anterior (substituído pelos slots), edição de `AGENTS.md`/skill sem OK, e mexer em `content/` (legado somente leitura, incluindo os 11 clipes do `shannon-briggs` e os 5 do `fortnite-creative` lá).

---

## Fases H0–H6 — continuação pós-revisão (protocolo de orquestração)

Fases abertas depois da revisão independente das correções (F1–F10 + R1). Cada uma segue o protocolo: Planejador (Opus, leitura) → Implementador (Sonnet) → V1/V2 pelo orquestrador → Revisor independente (Opus, prompt novo) → docs. Gates globais: G-LIMPO, G-COMPORTA, G-INDEP, G-FONTE, G-GIT.

| Ordem | Fase | Depende de | Entrega | Gate |
|---|---|---|---|---|
| 1 | H0 fechamento da revisão | — | corrigir NÃO RESOLVE/REGRESSÃO da revisão pós-correção; varredura min/max real | G-LIMPO, G-COMPORTA, G-INDEP |
| 2 | H1 integração | H0 | merge da branch em main + V1 em main | G-GIT, G-LIMPO |
| 3 | H2 ligação real | H1 | `sfx_cues`/`music_bed` no render (`assets=`, `synth:`), primeira receita real em `effects[]`, golden byte-idêntico, V2 sintético | G-COMPORTA, G-FONTE |
| 4 | H3 macros | H2 | `interlude.ducked` com params diretos; conflitos C/D/G da revisão com teste de comportamento | G-COMPORTA |
| 5 | H4 intenção em campanha real | H3 | `gatilhos-draft` para david-benavidez; **usuário** aprova; remover `broll_lexico.json` | G-INDEP + aprovação do usuário |
| 6 | H5 postagem (Postiz) | H4 | cliente Postiz (chaves por referência), `settings/postiz.yaml`; só posta com `clip-review` aprovado | G-COMPORTA + OK do usuário |
| 7 | H6 velocidade e análise | H2 | instrumentação de tempo por etapa, fila de aprovação em lote, A/B do mesmo momento (desenho aprovado antes) | a definir |

Pontos de parada: merge/push/remoção de branch ou worktree; escrita em `Cortes/`/`content/`; edição de `AGENTS.md`/skills; aprovação de gatilhos; decisão de escopo; dois ciclos implementador+revisor sem fechar gate.
