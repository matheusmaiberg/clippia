# Débito técnico — ledger

Registro único de débito técnico conhecido e **deliberadamente adiado**. Cada item tem
origem, impacto, severidade e o **gatilho** que obriga a pagá-lo. Não é backlog de features:
coisa planejada que ainda não começou vive nos PRDs de `docs/prds/`.

Como usar:
- Antes de mexer numa área, leia os itens dela aqui.
- Item pago: mover para a seção **Pagos** (uma linha, com PR/commit) ou remover; não deixar
  item pago na lista ativa sem marca.
- Item novo vindo de revisão (Minor/Important não bloqueante) entra aqui **no mesmo ciclo** —
  nunca só no ledger de trabalho da branch (ver DT-019).

Severidade: **A** = pode morder em uso normal / perda de dado / custo silencioso; **B** =
atrapalha manutenção ou evolução previsível; **C** = incômodo menor.
Gatilho: o evento concreto que torna o item obrigatório.

---

## A — Pipeline de render e câmera (CameraPlan, PR #44)

| ID | Sev | Item | Evidência | Gatilho para pagar |
|---|---|---|---|---|
| DT-001 | B | O slot V10 do graph conhece zoom por nome: `intro-settle` entra por código bespoke e o efeito `punch-in` **não tem nenhum consumidor** no graph (`grep punch app/factories/edit/*.py` = 0). O `CameraPlan` desacoplou cortes/zoom/legenda, mas a montagem do slot continua manual (réplica do pipeline original para o golden GG2 byte-idêntico). | `app/factories/edit/graph.py:42-75, 199-210` | Ao criar o 3º efeito de zoom, ou à primeira mudança que exija zoom por layout não-standard |
| DT-002 | C | Layouts `split`/`split-video`/`split-cards` **não** recebem zoom alternado (`cut-alternate`) — só o `standard`. Paridade com o protótipo, não bug. | `graph.py:293-345, 996-1010`; revisão PR #44 (Declined) | Quando um clipe em split precisar do push-in alternado |
| DT-003 | C | O teste de wiring do freeze (PR #44) não distingue a **fonte** das chaves congeladas: a fixture usa `doc.chaves` idênticas às `track` keys, então congelar pelas cruas ou pelas ajustadas passa igual. | `app/tests/test_editing.py` (CameraPlanTests, wiring) | Se `adjust_crop_keys`/gaze mudar a ponto de divergir de `track` |
| DT-004 | B | Render real com zoom declarado **nunca foi executado**; equivalência do `cut-alternate` está por construção + goldens (frames não conferidos em ffmpeg). | PR #44; `effects/lib/video/zoom/cut-alternate/` | Primeira receita que declarar `video.zoom.cut-alternate@1` (obriga frame-check antes de entregar) |
| DT-005 | C | Limiares herdados do protótipo e não calibrados: salto de âncora 120px, `vote_window_s` 1.5, freeze 0.25s/blend 0.3s. | `graph.py`, `captions.py`, `camera_plan.py` | Se aparecer caso real de legenda/crop mal ancorado após esses cortes |
| DT-006 | B | `face_anchor` segue o rosto **na tela**, não o falante: em corte para reação do interlocutor, a âncora pode migrar para quem não fala. Mitigado (não resolvido) pelo split de grupo no corte. | `app/factories/edit/captions.py` (group-break), `faceplace.py`; caso C06 ~18,9s | Se voltar a ancorar legenda no rosto errado em clipe novo |
| DT-007 | C | `video.zoom.cut-alternate@1` é efeito novo **ocioso**: nenhuma receita o declara ainda. | `grep cut-alternate` em `recipes/**` = 0 | Ao promover C06 → `cheio/limpa` (DT-024) ou usar em outra receita |

## B — Tracking de rosto / TrackDocument (PR #45 + #47)

| ID | Sev | Item | Evidência | Gatilho para pagar |
|---|---|---|---|---|
| DT-008 | C | Parse é **fail-fast** e valida mais que a base: `blocos[].de`/`trechos[i][j]` malformados levantam `ValueError` já no `from_dict` — inclusive em `clippia track` e no render sem `face_anchor` (antes, lazy → `TypeError` só ao usar). Inalcançável pelo produtor; aceito e documentado. | `app/factories/vision/trackdoc.py` (docstring + `_num`) | Só se um `track.json` corrompido em disco passar a doer |
| DT-009 | C | `_raw` duplica o doc em memória durante toda a vida do `TrackDocument` (necessário para o `to_dict()` lossless; não medido em clipes longos). | `trackdoc.py` (`_raw` snapshot) | Se memória do render virar problema em clipes de 1h+ |
| DT-010 | C | `dataclasses.replace` carrega os snapshots `_raw`/`_extra` (os **cortes** recalculam, mas `to_dict()` pode devolver raw antigo). Sem caller em produção. | `trackdoc.py` (`_raw`/`_extra`, `_cuts init=False`) | Se algum código passar a usar `replace`/`copy` no TD |
| DT-011 | B | `autocam` continua no contrato legado `face.track` (não consome `TrackDocument`): o "contrato único" do tracking **não** cobre esse caminho. | `app/factories/vision/autocam.py:32,52,67`; PR #45 (ruling) | Quando `autocam` precisar de cortes/âncoras consistentes com o plano |
| DT-012 | C | O contrato `face.track` (janelas de câmera do `autocam`) não tem docstring/API formal. | `vision/face.py` / `autocam.py` | Ao mexer no autocam |
| DT-013 | C | `vote_window_s` legado em `captions.face_anchor` mantido (deprecado) porque specs vivos o usam; a resolução única é `tracking.vote_window_s` > legado > 1.5. | `recipe-1.schema.json` (`tracking`/`captions.face_anchor`); `camera_plan.py` | Quando os specs vivos (ex. C06 `_fontes/e/clip.yaml`) forem migrados para `tracking.vote_window_s` |

## C — B-roll (PARIDADE-F3, PR #46 / issue #42, fechada)

| ID | Sev | Item | Evidência | Gatilho para pagar |
|---|---|---|---|---|
| DT-014 | B | `Registry.build()` **ignora em silêncio** qualquer param que não esteja no `effect.json` — foi a causa raiz do bug do `speed` (o graph passava, o registry descartava). Foi corrigido pontualmente (schema ganhou `speed`), mas param desconhecido continua silencioso (sem AVISO/ERRO). | `app/factories/effects/core/registry.py:152-192` | Na próxima vez que um param passado ao efeito "não fizer efeito" — ou já ao tocar no registry |
| DT-015 | B | `speed` por item **não existe** no schema `clip/1` (`broll[]` tem `additionalProperties: false`): só `tl.speed` chega do clip real. O efeito já aceita `speed` por item. | schema `clip/1`; PR #46 (concerns) | Quando um clipe precisar de B-roll com velocidade diferente da do timeline |
| DT-016 | C | Paridade efeito×inline provada por **igualdade do comando ffmpeg** (filtros+inputs), não por frames renderizados. | `app/tests/test_effects_broll_inline.py`; PR #46 | Se um caso de borda de ffmpeg divergir do que a igualdade de comando sugere |
| DT-017 | C | Gate GG5 do PRD-1 ("`grep speed` em `build.py` = 0") já estava violado na base pelo B-roll e continua — decisão de não tocar. Gate desatualizado. | PR #46 (concerns); `docs/prds/broll-biblioteca/gates.md` | Ao revisar os gates do PRD-1 |

## D — PRDs broll-desacoplado: Minors diferidos **e o meta-débito**

| ID | Sev | Item | Evidência | Gatilho para pagar |
|---|---|---|---|---|
| DT-018 | B | Minors diferidos nas revisões dos PRDs, **conteúdo perdido**: PRD-1 M1/M2/M5 (PR #40), PRD-2 M3/M4/M6 (PR #41), PRD-3 M1–M6 (PR #43). Só a contagem/ID sobrevive nos corpos dos PRs; o texto ficava no ledger não versionado (DT-019). | PRs #40/#41/#43 | Ao mexer nas áreas correspondentes — re-derivar do código |
| DT-019 | **A** | **Meta-débito:** ledgers de implementação/revisão (`.superpowers/sdd/<tarefa>/`) **não são versionados** — qualquer débito só anotado ali desaparece quando a worktree é removida (foi o que aconteceu com DT-018). Correção: registrar débito aqui **no mesmo ciclo** e/ou commitar o ledger. | `.superpowers/sdd/` (untracked); `git ls-tree origin/main` sem `sdd/` | Imediato — regra de processo; vale para toda tarefa nova |

## E — Campanha e clipes (double-coverage / Sean O'Malley / C06)

| ID | Sev | Item | Evidência | Gatilho para pagar |
|---|---|---|---|---|
| DT-020 | B | C06 sem `post.yaml` (`post-check` acusa `post_ausente`): pacote de postagem não gerado. | `cortes/006 MERAB/` (só `post.md` manual) | Antes de postar o C06 |
| DT-021 | C | `dark-motivation-d.mp4` sem `preflight.md` (e sem `post.yaml`): versão renderizada sem artefatos de revisão. | `cortes/006 MERAB/` | Se esse clipe for reentregue/republicado |
| DT-022 | C | `doctor` da campanha: `camera_refs_faltantes: ['sean.jpg','zach.jpg','wide.jpg','pip.jpg']` (degrada com AVISO). | `clippia workflow status` (double-coverage) | Antes de usar janelas de câmera nomeadas nessas refs |
| DT-023 | C | Pré-voo AVISO `visual_gap_max_s`: 8,53s nas versões `simple-plus` do C06 (vs 23,62s no `dark-motivation-d`). | `preflight.md` do C06 | Ao fechar o corte final do C06 |
| DT-024 | B | Promoção pendente do bloco `face_anchor` + estilo de texto + zoom alternado para `podcasts/cheio/limpa/recipe.yaml` — aguarda **OK visual** do `cheio-limpa-n.mp4`. | `recipes/podcasts/cheio/limpa/recipe.yaml` (intocada); `cortes/006 MERAB/cheio-limpa-n.mp4` | Ao aprovar visualmente o clipe (também paga DT-007) |
| DT-025 | C | `tts_preroll` da receita `cheio/limpa` tem default de vídeo sem voz (a versão `f` do C06 expôs preroll de vídeo sem `says`, mudo). | `recipes/podcasts/cheio/limpa/recipe.yaml`; C06 versão `f` | Se outro clipe usar o default de preroll |
| DT-026 | C | Versões `cheio/limpa` do C06 estimam 6,8–7,3 MB vs alvo ~6 MB do lote (CRF 25). | `documentos/REGRAS.md` (alvo ~6 MB); frames do C06 | Ao fechar o C06 (ajustar CRF/bitrate) |

## F — Higiene do repositório

| ID | Sev | Item | Evidência | Gatilho para pagar |
|---|---|---|---|---|
| DT-027 | C | Worktrees/branches antigas não removidas: `campaign-context` (com 14 mudanças de WIP — **não** apagar sem o dono), `exp-renderkey-sdd`, `exp-renderkey-user`, `feat-desacoplamento-fundacoes`; branches locais mergeadas ainda penduradas; worktrees em `%TEMP%` prunable. | `git worktree list`; `git branch --merged origin/main` | Faxina periódica (as com WIP só com o dono) |
| DT-028 | C | `docs/prds/prds.resumo.md` marca `broll-biblioteca`/`broll-planejador`/`broll-integracao` como "proposto, aguardando OK", mas os três estão **implementados e mergeados** (PRs #40/#41/#43; PRD-3 com issue #42 fechada). Status desatualizado. | `docs/prds/prds.resumo.md` (linhas 15-17); PRs #40/#41/#43/#46 | Ao reabrir a família broll-desacoplado |

## G — Desacoplamento fachadas restantes (ciclo 2, PRD `docs/prds/desacoplamento-fachadas-restantes/`)

| ID | Sev | Item | Evidência | Gatilho para pagar |
|---|---|---|---|---|
| DT-029 | B | `transcribe/repair.py` importa `factories.stages.units` (`DEFAULTS`, `build_units`): estágio importando estágio (contraria o princípio 1 de `06-principios-e-portas.md`). Fora do ciclo 2 por exigir mover código para `core` e mexer no registro do estágio. | `app/factories/transcribe/repair.py:100` | Próxima mudança em `build_units`/unidades ou ao criar estágio novo que reaproveite a função; pagar movendo `DEFAULTS`/`build_units` para `core` |
| DT-030 | C | `motion.interludes` fica fora de `motion/api.py`: importá-lo dispara `ai_templates.load_all()`/montagem do catálogo no import (`interludes.py:36-42`); `edit/render.py` o carrega lazy (exceção nomeada nas guardas de arquitetura). | `app/factories/motion/interludes.py:36-42`; `app/factories/edit/render.py:541,573` | Se outro módulo precisar de `interludes` ou a carga no import virar custo perceptível; pagar tornando a carga do catálogo lazy (cuidado: comportamento de import) |
| DT-031 | C | `factories/sources` (biblioteca sem `factory.json`/`cli`) é importada profunda (`llc`) por `eval/cli.py` e `moments/cli.py`. | `app/factories/eval/cli.py:11`; `app/factories/moments/cli.py:20` | Se a regra "toda factory tem api" for estendida a bibliotecas; hoje `sources` é explicitamente biblioteca |
| DT-032 | C | Usos privados cross-factory: `moments.llm._clean_overlay` no swarm e `TrackDocument._from_dict_allow_empty` no render. | `app/factories/agents/swarm/agentes/pool.py:410`; `app/factories/edit/render.py:784` | Ao mexer nessas funções/contrato de `trackdoc`/`llm`; pagar expondo versão pública ou documentando contrato |
| DT-033 | C | Guardas de fachada aceitam `from factories import <alvo>` puro (sem terceiro segmento) e `edit/api.py:1` mantém docstring desatualizada ("hoje: o swarm e o cli de assets"). 0 ocorrências do import puro hoje. | `app/tests/test_arquitetura.py`; `app/factories/edit/api.py:1` | Primeira ocorrência real de `from factories import <alvo>` (trocar por análise por instrução AST) ou próxima edição de `edit/api.py` |

---

## Pagos

| ID | Como foi pago |
|---|---|
| — (PR #46) | `PARIDADE-F3` / issue #42: `speed` por item no schema/build do efeito, guarda blur/alpha alinhada, `_broll_inline` removido. Merge `9754b76`. |
| — (PR #47) | 3 Minors do `TrackDocument`: `to_dict()` lossless (69/69 docs reais), fail-fast documentado/pinado, imutabilidade + views por snapshot. Merge `2300cac`. |
| — (PR #44/#45) | Desacoplamento `CameraPlan` (merge `e51688c`) e `TrackDocument` (merge `c136821`). |
