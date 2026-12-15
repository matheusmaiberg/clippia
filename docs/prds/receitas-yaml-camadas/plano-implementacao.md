# Plano de implementação — Receitas e specs em YAML total, em camadas

**PRD:** `docs/prds/receitas-yaml-camadas/prd.md` (autoridade; conflitos resolvem contra ele)
**Gates:** `gates.md` (mesma pasta)
**Data:** 2026-12-14 · **Branch:** `fix/broll-fit-janela` (árvore atual do usuário, ver Ruling 1)

## Rulings do orquestrador (decidido, não travar)

1. **Trabalhar na árvore atual, sem worktree novo.** O PRD é não-trackeado e há WIP
   não-commitado sobreposto (`podcasts/elegant`, `captions.py`, `schemas/recipe-1.schema.json`,
   `core/cliplayout.py:version_clip`, `campaign/postsend.py`) do qual a migração depende.
   Custo se errado: hunks pré-existentes podem entrar em commits de fase nos arquivos
   sobrepostos — mitigado listando-os no report (ver "Commits").
2. **§11 respondido:** (1) tabela de nomes: implementador propõe no Apêndice A deste plano
   e aplica na F3 sem parar para aprovação — o pedido "implementar tudo" do usuário
   (2026-12-14) vale como aprovação do desenho; a tabela é revisável no review e
   reversível via alias. (2) Snapshot novo = `clip.yaml` + `recipe.yaml` + `saida.json`
   (§7.4 confirmado). (3) `post.json`/`review.json` continuam JSON (fora de escopo).
3. **16ª receita:** `podcasts/elegant` (não-trackeada, WIP do usuário) entra na migração
   YAML junto com as 15 trackeadas, incluindo seus goldens.
4. **Sem troca de comportamento de encode:** declarar `encode` no schema/pilha, mas NÃO
   mudar CRF/preset das receitas existentes (gate F1 = goldens byte-idênticos manda).
5. **Presets internos** (`presets/captions.json`, `tracking.json`) ficam JSON nesta rodada:
   não são receita autoral nem spec; continuam lidos como hoje.
6. **`layers` sem segunda fonte de verdade:** a pilha declara presença/ordem e parâmetros
   espelhados dos blocos atuais (`broll`, `color_grade`, `watermark`, `hook`/`captions`,
   layout); `graph.py` continua montando o filtro pelos blocos/slots atuais. Divergência
   camada↔bloco = erro nomeado de validação. Ordem de slots não muda (PR #15: grade acima
   de broll; texto/marca limpos por último).

## Global Constraints (do PRD §5/§7 + AGENTS.md, valem em todas as fases)

- Chave faltando/desconhecida/duplicada ou tipo errado = ERRO nomeado (`arquivo:$.caminho`,
  com correção sugerida), exit ≠ 0 no comando que montou/derivou. Nunca silencioso.
- Loader rejeita: chaves duplicadas no mesmo nível (com linha), âncoras/aliases/merge keys
  (`<<`). Campos de texto conhecidos (`hook`, `title`, `cta_question`, `descricao`, `tags[]`)
  rejeitam valor não-string ("ponha entre aspas") — nunca coage.
- Validação contra schema (`recipe/1`, `clip/1`) na carga da receita e na montagem do spec.
- Dump canônico: chaves ordenadas, indentação fixa, LF, UTF-8; sha1 sobre esses bytes.
  Legado `clip.json` mantém sha sobre os bytes do arquivo (campo `clip_json_sha1` intacto).
- Leitura legada `recipe.json`/`clip.json` válida para sempre (leitor duplo permanente).
- Escrita atômica (`.tmp` + rename, padrão `core/atomicio`); nunca sobrescrever versão entregue.
- Nenhuma flag nova muda diretório de saída; caminhos só via `settings/*.yaml`.
- Não tocar: `bruto/`, `.llc`, `.clippia/` à mão, clipes entregues em `Cortes/`, e as áreas
  sujas não-relacionadas (scraper, campaign tracking/postsend além da leitura de spec,
  settings, `desktop/`, `profiles/`, `docs/prds/studio-frontend/`, `workflow-eficiencia/`).
- TDD: teste falhando primeiro (RED) por classe de erro/comportamento, depois GREEN mínimo.
  Suíte inteira (`clippia test`) verde antes de cada commit; goldens só mudam onde o desenho muda.
- Todo comando do projeto via `clippia` (nunca `py -3.12 ... app/run.py`).

## F0 — Loader estrito dual-read (gate: `gates.md` G0)

1. Novo loader YAML estrito reutilizável (espelhar o padrão de `core/atomicio.py`; PyYAML já
   é dependência — `core/settings.py:15`), com: detecção de chave duplicada, rejeição de
   âncoras/aliases/merge, campos-texto sempre string, dump canônico (ordenado/LF/UTF-8).
2. `factories/edit/recipe.py`: `_read` aceita `recipe.yaml` (preferencial) e `recipe.json`;
   MESMA validação estrita nos dois (schema `recipe/1`, erro com `$.caminho`); `extends`/
   `remove`/`deep_merge` e presets inalterados em comportamento. Campo novo `layers` entra
   no schema como opcional nesta fase (validado a fundo na F1).
3. Validação de spec (`clip/1`) exposta pelo loader para a F2 usar na montagem.
4. Testes RED→GREEN por classe: duplicada, âncora/alias, merge key, texto não-string
   (`hook: 1:20`, `title: on`), desconhecido, obrigatório ausente, tipo errado, e paridade
   YAML≡JSON (mesma receita nos dois formatos resolve igual).

## F1 — Receitas em YAML com `layers:` (gate G1)

1. Converter as 15 `recipe.json` + `podcasts/elegant/recipe.json` para `recipe.yaml`
   (conteúdo idêntico, dump canônico); remover os JSON do repo (leitura continua no loader).
2. Cada receita declara `layers:` — pilha de baixo para cima:
   `layout`, `broll` (opcional), `grade`, `overlays` (opcional), `texto`, `marca`, e fora da
   pilha visual `audio`/`encode` conforme §7.1 (decidir a representação no schema e justificar
   no Apêndice). Ordem inválida, camada duplicada, e camada↔bloco divergente = erro de validação.
   Receitas sem `layers` seguem válidas com a pilha default atual (compat, RF3).
3. `graph.py` intacto em comportamento: layers é declaração+validação sobre os blocos atuais.
4. Goldens: filtro de saída byte-idêntico ao atual para todas as receitas (regenerar arquivos
   só se o formato de entrada mudar o nome do golden; qualquer diff de filtro = parar e reportar).

## F2 — Specs novos em `clip.yaml` + snapshot + resolver único (gate G2)

1. Mapear TODOS os escritores de `clip.json`/`recipe.json` congelada (grep exaustivo:
   `clip`, swarm make, workflow, render, vision `--write` se aplicar) e leitores de
   `_fontes/<v>/` (`cliplayout.promoted_clip`/`version_clip`, `audit`, `postsend`,
   `phases`, `assets/migrate`, `effects` scan). Leitores preservam `clip.json` legado.
2. `core/cliplayout.py` vira o resolver único: `spec_path(vdir)`/`recipe_path(vdir)` =
   `clip.yaml` OU `clip.json` legado; `promoted_clip`/`version_clip` passam por ele
   (preservar o refactor `_record` já sujo na árvore).
3. Escritores novos gravam em `_fontes/<v>/`: `clip.yaml` (canônico), `recipe.yaml`
   (receita resolvida, `extends` achatado; nome do campo/sha documentados), `saida.json`.
   `clip_json_sha1` novo = sha1 dos bytes canônicos; legado = bytes do arquivo.
4. `fases.json`/audit/post resolvem spec só via `cliplayout`.
5. Testes: spec novo round-trip YAML; legado JSON abre em promoted/audit/post (amostras
   sintéticas em teste, nunca clipes reais do usuário); sha novo estável e ≠ sha de bytes digitados.

## F3 — Presets renomeados por família visual + alias (gate G3)

1. **Apêndice A** (abaixo): tabela nome-novo ↔ nome-atual, família visual + no máximo um
   traço, derivada do conteúdo real de cada receita (layout/framing/hook/broll/grade).
   Acessório (hook ligado, broll, grade) nunca vira sufixo novo: é layer/parâmetro.
2. Renomear pastas/IDs; `core/naming.canonical`/`RECIPE_ALIASES` resolve nome antigo
   (e o nome swarm sem categoria) com AVISO de deprecação nomeado, nunca silencioso.
   Atualizar todas as referências no código/docs/testes (grep por nome antigo fora do alias).
3. `docs/planejamento/arquitetura/19-receitas-podcast-e-regras.md` atualizada (camadas,
   presets novos, legado). Status do PRD → implementado com ponteiro para este plano.

## Commits graduais semânticos (um por fase, pathspec explícito, nunca `git add -A`)

| # | Mensagem sugerida | Conteúdo |
|---|---|---|
| 1 | `feat(edit): loader estrito dual YAML+JSON com validação na carga` | F0 |
| 2 | `feat(edit): receitas em YAML com layers declaradas` | F1 (inclui remoção dos `recipe.json`) |
| 3 | `feat(edit): specs novos em clip.yaml com snapshot canônico e resolver único` | F2 |
| 4 | `feat(edit): presets por família visual com alias dos nomes antigos` | F3 código |
| 5 | `docs(prds): plano/gates/status do PRD de receitas YAML em camadas` | plano, gates, PRD, doc 19 |

Arquivos já sujos na árvore (`cliplayout.py`, `recipe-1.schema.json`, `captions.py`,
`postsend.py`, doc 19, `prds.resumo.md`): preservar os hunks pré-existentes; quando o hunk
pré-existente for separável, stage seletivo por hunk (patch); quando inseparável, incluir e
**listar no report** o que é pré-existente vs. novo. Report final lista: commits, testes
(RED/GREEN e suíte), goldens alterados e por quê, hunks pré-existentes embutidos, pendências.

## Divergências e exceções aceitas (fix round 1, 2026-12-14)

- **Layout legado continua JSON (aceite explícito):** o caminho legado do `render.py`
  (`clip.json`/`<rn>.clip.json`) e o derivado do `cmd_seams` (`clip-<v>.json`) seguem JSON
  como compat de layout legado. Escrita nova de spec é o layout novo (`_fontes/<v>/clip.yaml`).
- **Reescritas tardias preservam formato sem revalidar:** `vision --write` (grava `cameras`)
  e o `--no-camera` tardio do swarm `make` operam sobre spec já montado — validado na montagem
  (`edit clip`/`swarm make`) e no freeze do render — e só acrescentam campos do schema
  (`cameras`, `camera_decision`, `no_camera`). Preservam o formato do arquivo (YAML canônico
  se `.yaml`, JSON se legado); não revalidam a cada escrita.
- **`_persistir_spec` não valida (primitiva de gravação):** fixtures de teste persistem specs
  parciais sintéticos. A validação estrita mora na montagem (`cmd_clip`, `make_ids`) e no
  freeze do `render.py` (spec efetivo completo, antes de gravar qualquer formato).
- **`write_plan` migrado:** a saída é spec clip/1 consumido por preflight/render — gravada como
  `clip-adv-swarm.yaml` canônico desde o fix round 1 (antes JSON).

## Apêndice A — Tabela de presets (preenchido na F3)

Regra: nome = família visual + no máximo um traço. Acessórios (hook ligado, broll, grade,
música) são camada/parâmetro da receita resolvida, não sufixo. Exceções justificadas abaixo.

| Nome novo | Nome atual | Família visual | Traço | Por quê (conteúdo da receita) |
|---|---|---|---|---|
| `podcasts/cheio` | `podcasts/simple` | tela cheia (`layout.type=standard`, sem janela) | — (raiz crua) | 9:16 cru: sem hook/marca/pops/sfx; legenda 2 palavras MAIÚSCULAS |
| `podcasts/cheio/titulo` | `podcasts/simple/title` | tela cheia | titulo | + título persistente via overlay HyperFrames (camada `overlays`) |
| `podcasts/cheio/limpa` | `podcasts/simple/plus` | tela cheia | limpa (legenda) | legenda limpa 1 palavra minúscula com rodizio de cor (preset `limpa-1p`) é o visual definidor; broll/tracking/preroll/música são parâmetros |
| `podcasts/cheio/limpa-hasta` | `podcasts/simple/plus-hasta` | tela cheia | limpa + trilha hasta | **exceção**: idêntica à limpa exceto `music.file`/`tts_preroll.video` fixos de um clipe específico — mantida como preset pronto com asset fixo, senão o alias perderia o comportamento |
| `podcasts/cheio/gancho` | `podcasts/simple/plus-hook-first` | tela cheia | gancho | igual à limpa mas com `hook.enabled` desde o padrão |
| `podcasts/interludio` | `podcasts/interlude` | interlúdio (standard + zoom de abertura, hook, pops, 1,15x) | — (raiz) | interlúdios de motion + cartões são a família |
| `podcasts/interludio/cartoes` | `podcasts/interlude/cards` | interlúdio | cartoes | cartões ASS no terço de baixo, sem interlúdios de motion |
| `podcasts/interludio/simples` | `podcasts/interlude/plain` | interlúdio | simples | sem interlúdios nem cartões: só zoom, hook, pops, riser |
| `podcasts/dividido` | `podcasts/split` | dividido (`layout.type=split*`) | — (raiz, fotos) | podcast em cima, fotos embaixo (`auto_photos`) |
| `podcasts/dividido/cartoes` | `podcasts/split/cards` | dividido | cartoes | cartões ASS embaixo no lugar das fotos (`split-cards`) |
| `podcasts/dividido/video` | `podcasts/split/video` | dividido | video | trechos de vídeo de terceiros embaixo (`split-video`) |
| `podcasts/dividido/papel` | `podcasts/split/papel` | dividido | papel | palco `split-stage` + overlay HyperFrames mesa de papel (`papel-meio-tom@1`) |
| `podcasts/janela-escura` | `podcasts/dark-motivation` | janela (moldura/janela 4:5 animada) | escura | grade Dark Teal & Orange ligada dentro da janela + tracking; broll opt-in por spec |
| `podcasts/janela-elegante` | `podcasts/elegant` | janela | elegante | mesma janela sem abertura animada, eyebrow/manchete editorial no topo, grade desligada |
| `gaming/gameplay` | `gaming/split-uefn` | gameplay (webcam + gameplay divididos) | — (raiz) | webcam com tracking em cima, gameplay embaixo; overlay de título |
| `gaming/gameplay/emiru` | `gaming/split-uefn-emiru` | gameplay | emiru | **exceção**: crop/ROI/`source_w` medidos para o VOD específico da Emiru (1920x1080, webcam canto inferior esquerdo); virou variante (`extends: gaming/gameplay`, `remove: [steps]`) |

**Representação de `audio`/`encode` nas `layers` (decisão F1):** entram como camadas finais
depois de `marca`, fora da pilha visual — declaram presença e espelham os blocos
(`audio.params.loudnorm`, `encode.params.preset/crf`) sem reordenar a cadeia de áudio
(PRD §3/§7.1: áudio segue a ordem fixa atual). Ordem total validada:
`layout < broll < grade < overlays < texto < marca < audio < encode`.

## Nota de fechamento (2026-12-15) — trocar camadas hoje

Mergeado na `main` via PR #24; gates com evidência em `gates.md` (testes dos gates 47/47 OK isolados em checkout limpo; suíte completa limpa = 1787 testes com falhas alheias ao PRD — falha `test_gp3_2` de migração e erros de recurso `WinError 1455`/`MemoryError`). Sobre a troca de camadas: o array `layers:` é declaração validada contra os blocos (`recipe.py:88` `derive_layers`, `:121` `validate_layers`) e o `graph.py` não o lê — reordenar o array é ERRO nomeado, sem efeito no render. Trocar camada = alternar o bloco espelhado no YAML mantendo os `params` derivados. Fazer a ordem do array mandar no grafo seria a F3 do PRD `render-declarativo-camadas-prd.md` (funções por camada) — trabalho novo, fora deste fechamento. Registro de fechamento de workspaces (2026-12-15): a cópia untracked do doc `19-...` no worktree `doc19` era snapshot antigo pré-YAML (2026-12-06, `recipe.json`, nomes antigos; diff 17+/29− contra a versão da `main`, que é a sucessora direta) — descarte decidido pelo usuário após ver o diff, e só então o worktree foi removido; o worktree `wt-janela-elegante` foi removido após reverificar `status --porcelain` vazio e `merge-base --is-ancestor HEAD origin/main` exit 0, sem `--force` (a remoção do diretório exigiu o prefixo `\\?\` por path longo do Windows).

## Fora de escopo desta implementação

Editor visual; migrar clipes entregues; reordenar áudio; mudar `graph.py`/slots V10–V80;
renomear campanhas/pastas de clipe; `post.json`/`review.json` em YAML; presets internos em YAML.
