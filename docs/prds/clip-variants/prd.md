# PRD — Variantes/testes de clipe (A/B de hook / 1º segundo, mesmo payoff)

Status: em andamento. Fase 1 implementada. Fase 2 implementada em código (render explícito de slot de teste + promoção explícita do vencedor + rastreio em `trace.json`). Fase 3 implementada em código (contrato viewer/promessa alinhado + `--init` template do spec vigente). Validação operacional automatizada feita em fixture (branch feat/prd2-clipvariants-validacao), incl. fix de rollback do órfão de promoção (promoção reprovada no preflight remove o dir canônico recém-criado por ela); falta validação em campanha real + OK humano do usuário. Débitos: integração swarm, comparação A/B empacotada, winner em `variants.yaml`.
Data: 2026-12-17.
Autor do contexto: decisão registrada nesta conversa + evidência do código atual.

## Status de implementação (fase 1)

- Implementado: schema `clip-variants/1` (`app/factories/edit/schemas/clip-variants-1.schema.json`), validação+expansão determinística (`app/factories/edit/variants.py`) e comando `clippia clip-variants --campaign ... --clip ... [--file ...]`.
- Saída por variante (não promovida): `_fontes/_tests/<variant-id>/clip.yaml` + `preflight.md` + `trace.json` (lote) com rastreio variante->artefato/hash/avisos.
- Guardrails: sem render automático, sem promoção para raiz, sem sobrescrita de versão entregue; MP4 de teste pré-existente no slot (futuro) é movido para cache por sha1 antes de sobrescrever.
- B-roll (conservador, MVP): abertura não herdada cegamente; B-roll herdado do spec antigo só é mantido se mapear inteiro para o MESMO segmento de payoff e for remapeado com confiança para a timeline da variante; caso contrário é descartado com aviso.
- Pendente (fases futuras): render explícito de slot não promovido, promoção do vencedor para versão canônica, marcação de `winner` operacional, integração swarm, comparação A/B empacotada.

## Status de implementação (fase 2)

- Implementado: `clippia clip-variants ... --render <variant-id>` renderiza **uma** variante no slot de teste (`_fontes/_tests/<id>/`) sem promoção para raiz, sem demote de versão canônica e sem `post.yaml`/`post.md`; antes de sobrescrever MP4 do slot, move o anterior para `.clippia/cache/mp4/<sha1>.mp4`.
- Implementado: `clippia clip-variants ... --promote <variant-id>` promove vencedor como versão canônica normal (nova letra alocada, diferente do id da variante; `_persistir_spec` + preflight + `render` normal com promoção), sem sobrescrever versão entregue.
- Implementado: `trace.json` (fonte única) acumula por variante `test_render` (slot/sha1/rendered_at) e `promocao` (variant_id -> version_canonica/spec/sha1/promoted_at); re-gerar specs/preflight preserva promoção e preserva test_render só quando o `spec_sha1` do slot não mudou.
- Guardrails mantidos: sem render em massa; `--render`/`--promote` são explícitos e mutuamente exclusivos; `post_io.vigente()` continua apontando só para versão promovida/única/legado (slots `_tests` não entram).
- Pendente (fases futuras): validação operacional em campanha real, marcação de `winner` também em `variants.yaml` (avaliar divergência de fonte), integração swarm, comparação A/B empacotada.

## Status de implementação (fase 3 - contrato viewer/promessa)

- Implementado (compat): schema `clip-variants/1` aceita campos opcionais por variante `viewer_effect`, `promise_1s`, `payoff_proof`, `context_ok`, `context_note` (além de `goal` legado).
- Validação: ao usar contrato de promessa/viewer (qualquer campo do contrato), `viewer_effect/promise_1s/payoff_proof/context_ok` devem estar completos em todas as variantes (A/B comparável). `promise_1s` deve ser distinta entre variantes; `defaults.payoff_segments` continua único (mesmo payoff).
- Operacional: `clippia clip-variants --init --campaign ... --clip ...` gera template `_fontes/variants.yaml` a partir do spec vigente (primeiro segmento = first_second, resto = payoff), sem render. Fluxo: init -> editar A/B (hook/1ºs/promessa) -> `clip-variants` (gera specs+preflight, gate normal) -> `--render <id>` explícito -> `--promote <id>`.
- Trace/CLI: resultado de variantes propaga `viewer_effect/promise_1s/payoff_proof/context_ok/context_note` quando presentes (sem quebrar consumidores antigos).

## Status de implementação (validação operacional automatizada)

- Validado em 2026-12-18 por teste operacional automatizado sobre fixture sintética em diretório temporário (`OperacionalE2E` em `app/tests/test_clip_variants.py`): campanha/clipe/mídia gerados no teste (áudio/vídeo lavfi do ffmpeg, receita raiz `podcasts/cheio` sem assets externos), exercitando o fluxo completo `--init` (template do spec vigente) -> edição A/B (hook/first_second + contrato `viewer_effect`/`promise_1s`/`payoff_proof`/`context_ok`) -> expansão (specs+preflight por variante, gate real do pré-voo sem ERRO) -> `--render <id>` explícito no slot de teste -> `--promote <id>` do vencedor, com asserções em `trace.json` (`test_render` e `promocao` preservados ao re-expandir spec inalterado; `winner`/`winner_version_canonica`) e garantia de que slots `_tests` nunca vazam para `post_io.vigente()` antes da promoção. O exercício expôs um defeito pré-existente de `promover_vencedor` (review da Task 8, round 1): o spec canônico era persistido antes do pré-voo de promoção e, se o pré-voo reprovava, sobrava diretório de versão canônica órfão deixando `vigente()` ambíguo. Corrigido com rollback que remove só o dir fresco da promoção quando o pré-voo lança, relançando a falha original (regressão `PromoverRollbackPreflight` em `app/tests/test_clip_variants.py`).
- Segue pendente (usuário): validação operacional em campanha real com clip real + OK humano (pré-voo do entregável + revisão), conforme a regra de render de clipe real.
- Débitos nomeados (fora deste escopo): integração swarm (`swarm make --variants`), comparação A/B empacotada, marcação de `winner` também em `variants.yaml` (hoje a promoção marca o vencedor só no `trace.json`, fonte operacional única).

## Referências obrigatórias (ler antes de implementar)

- `docs/referencias/lleo-500m-views/analise.md` — análise principal (lições LLEO e mapa para o Clippia; base deste PRD).
- `docs/referencias/lleo-500m-views/transcript.clean.txt` — transcrição limpa.
- `docs/referencias/lleo-500m-views/transcript.timestamped.txt` — transcrição com timestamps.
- `docs/referencias/lleo-500m-views/transcript.en-orig.vtt` — legenda bruta (origem).
- `docs/referencias/lleo-500m-views/audio.m4a` — áudio de referência (análise foi feita pela transcrição; não é insumo automático do pipeline).

Lição central usada aqui (LLEO): "Make a second version of your best moment with a different first second" (`analise.md`, itens 4/8). A hipótese é de hook/abertura, não de payoff.

## 1. Problema / contexto

Dor atual ao testar dois hooks para o mesmo momento:

- Montagem manual duplicada: hoje cada versão exige um comando `clippia clip ...` separado, com `--hook`, `--segs`/`--units`/`--moment`, `--title`, `--recipe` e `--version` repetidos (`app/factories/edit/cli.py:1015-1043`, `cmd_clip` em `cli.py:73-121`).
- Risco de drift de payoff: nada prende estruturalmente que A e B compartilhem o mesmo payoff; o operador pode errar `--segs` ou o momento base e comparar coisas diferentes.
- Sem registro estruturado da hipótese: o spec (`clip.yaml`/`clip.json`) guarda `hook`, `segments`, `title`, `phases` etc. (`app/factories/edit/montar.py:147-209`), mas não registra "isto é variante B do mesmo payoff", objetivo da variante, nem qual campo era permitido variar.
- Custo de pré-voo/render duplicado sem trilha: cada render gera spec/preflight/saída por versão (`helpers._persistir_spec` + `_preflight`; `render.render()`), mas a intenção A/B fica só na cabeça do operador.
- Sinal externo (LLEO): caption/hashtag importa menos que o primeiro segundo; vale investir no hook, não em variação aleatória de edição (`analise.md`, seções 2, 5, 9).

Contexto técnico atual (evidência):

- `recipe.yaml` (`schema: recipe/1`, ex. `app/factories/edit/recipes/podcasts/janela-elegante/recipe.yaml`) define estilo/render (canvas, captions, hook overlay visual, layers, loudnorm, encode etc.). Não define conteúdo do momento.
- Conteúdo do clipe vive no spec montado (`schema: clip/1`) e congelado em `_fontes/<v>/clip.yaml` (layout novo) ou legado (`core/cliplayout.py:203-213 spec_path`; `render.py:1147-1158` grava `clip.yaml` + `recipe.yaml` resolvida).
- Versão atual é letra/vN por clipe/receita: `--version` validada por `_validar_version` (`cli.py:45-50`); `output_stem` monta `<receita-canônica>-<versão>` (`core/naming.py:97-115`); `is_letter_version` aceita só `[a-z]` (`naming.py:118-120`).
- Promoção/cache: render promove `<receita>-<v>.mp4` para a raiz do clipe (`render.py:1270-1317`, `promoted_paths`/`previous_version_in`/`demote_previous` em `render.py:714-757`); MP4 anterior promovido vai para `.clippia/cache/mp4/<sha1>.mp4` por `move_mp4_to_cache` (`core/cliplayout.py:515-535`); `saida.json` registra `previous_version`, `previous_mp4_sha1`, `previous_mp4_cache`, `content_hash` (`render.py:1285-1303`).
- Guarda de identidade: `_persistir_spec` barra spec idêntico já existente (B-lite) (`helpers.py:127-147`); render barra antes de gravar/encodar e re-checa após spec efetivo (`render.py:956-968`, `1141-1145`, `content_hash` em `cliplayout.py:602-617`).
- Preflight é gate operacional: `cmd_clip`/`cmd_render` chamam `_preflight` antes do render (`cli.py:104-121`, `217-233`); `_preflight` grava `preflight.md` e bloqueia ERRO salvo `--ignore-preflight` (e trava de B-roll só cai com `--ignore-broll`) (`helpers.py:161-375`).
- `swarm make` chama o CLI público `clippia` (`app/factories/agents/swarm/make.py:111-176`), não `app/run.py`.

## 2. Objetivos / não-objetivos

### Objetivos

- Tornar A/B de hook/primeiro segundo um artefato explícito, validável e reproduzível.
- Travar a regra 80/20: **mesmo payoff**, **muda só 1º segundo/hook** (e metadados de hipótese).
- Gerar specs/preflights por variante de forma mecânica, sem drift manual de segmentos.
- Integrar com o fluxo atual (`clip` -> preflight -> render -> clip-score/review humano -> promoção), sem criar pipeline paralelo.
- Deixar rastro auditável: qual variante existe, qual hipótese testou, qual foi promovida/vencedora.

### Não-objetivos

- Não é A/B automático com métrica online (sem integração com API de plataforma, sem "winner" por views automático).
- Não muda receita/render style (`recipe.yaml`) nem o grafo de render.
- Não gera vídeo/imagem/voz por IA.
- Não muda diretórios de saída. Caminhos continuam vindo de `settings/*.yaml` e `core/paths.py` (regra dura).
- Não cria flags de CLI que alterem dir de output.
- Não automatiza `clip-review` nem `gatilhos-approve` (ação humana).
- Não resolve seleção criativa do hook; só estrutura/valida/executa a hipótese declarada.

## 3. Fluxo de usuário

### 3.1 Autor humano

1. Escolhe um momento vencedor (ex.: do `moments.md` / clip existente) e define a hipótese: "mesmo payoff, hook A vs B".
2. Cria `variants.yaml` no nível `_fontes/` do clipe (ver seção 4).
3. Roda validação/expansão (comando futuro; nesta fase só PRD): o sistema monta, para cada variante, o spec efetivo = `defaults` + delta da variante.
4. Gera specs + preflight por variante (`--preflight-only` / equivalente). **Sem render automático.**
5. Usuário revisa `preflight.md` de cada variante (leitura do md, não exit code cego) e o texto/overlay.
6. Só após OK humano: render da(s) variante(s) escolhida(s).
7. Compara com `clip-score` (técnico) + revisão humana (mudo 0.5s, entendimento, vontade de ver final). `clip-review` só o usuário roda.
8. Promove vencedor (versão canônica). Registra decisão no artefato de variantes (campo de vencedor/nota) sem apagar histórico.

### 3.2 Autor IA (assistente)

1. Pode propor rascunho de `variants.yaml` (2 hooks, mesmo payoff) a partir do momento/spec.
2. Não renderiza sem preflight e sem OK do usuário quando o rascunho for da IA (regra AGENTS/fluxo).
3. Não roda `clip-review` nem `gatilhos-approve`.
4. Não escolhe vencedor sozinho por "achismo"; pode resumir diferenças e riscos.

### 3.3 Gate mudo antes de postar

Checklist mínimo (humano): assistir sem som; entender em ~0,5s; querer ver o final; primeiro segundo carrega; payoff cumpre o hook. Isso reaproveita o espírito do `/clip-preflight` e da lição LLEO ("fix the first second, not the caption", `analise.md` §9).

## 4. Schema proposto (Opção 3 escolhida: `defaults` + `variants`)

### 4.1 Decisão

**Escolhida: Opção 3 (base+delta), com nomes `defaults` e `variants`.** Um arquivo por clipe, fora da receita. O delta permitido por padrão é só `hook` + `first_second`.

### 4.2 Formato

```yaml
# <cortes>/<NNN Título>/_fontes/variants.yaml
schema: clip-variants/1
campaign: guillaume-dulude
episode: ep1
clip_id: C009
name: "Mingi babies rule"
moment: m153
recipe: podcasts/janela-elegante
defaults:
  title: "Mingi babies"
  caption: ""                  # texto de postagem; vazio = decidir depois
  payoff_segments: ["5830.29-5854.35", "5865.51-5875.97", "5885.31-5895.01"] # NÃO muda
variants:
  - id: a
    goal: curiosity            # rótulo de hipótese, não métrica
    hook: ["A tribe's deadly rule for babies", "Mingi babies: top teeth first"]
    first_second: ["5813.57-5821.45"]   # SÓ isso muda (1º segundo)
  - id: b
    goal: shock
    hook: ["Top teeth came in first", "So they killed the baby"]
    first_second: ["5815.91-5821.45"]
```

Expansão mecânica (determinística):

```text
segments = first_second + payoff_segments
hook     = variants[i].hook
title    = defaults.title (ou override explícito futuro, fora do MVP)
caption  = defaults.caption (metadado de postagem; não entra no render)
```

Comando alvo equivalente (conceito, não implementação):

```bash
clippia clip --campaign <camp> --episode <ep> --id <C##> --name "<name>" \
  --segs "<join(first_second + payoff_segments)>" \
  --hook "<L1>|<L2>" --title "<title>" --recipe <recipe> \
  --version <id> --preflight-only
```

Isso reaproveita o contrato existente de `cmd_clip`: `--segs` aceita `a-b,c-d` (`montar.py:153-155`), `--hook` aceita `L1|L2` (`montar.py:204`), `--version` aceita letra (`cli.py:45-50`).

### 4.3 Campos, tipos, defaults e validações

| Campo | Tipo | Obrig. | Default | Validação |
|---|---|---:|---|---|
| `schema` | string | sim | - | literal `clip-variants/1`. |
| `campaign` | string | sim | - | deve bater com campanha resolvida; não muda paths. |
| `episode` | string | sim | - | id de episódio válido (respeita regra de `--episode` obrigatório com 2+ lives). |
| `clip_id` | string | sim | - | formato aceito por `parse_clip_ref`/`_normalizar_id` (ex. `C009`). |
| `name` | string | sim | - | nome humano do clipe. |
| `moment` | string | não | `""` | id `m...` quando vier de moments; informativo/rastreio. |
| `recipe` | string | sim | - | nome canônico/alias aceito por `recipe.load`. |
| `defaults.title` | string | sim | - | título base. |
| `defaults.caption` | string | não | `""` | legenda de postagem; não entra no MP4. |
| `defaults.payoff_segments` | list[string] | sim | - | >=1 segmento `inicio-fim` (s); ordem preservada; sem sobreposição; não vazio. |
| `variants` | list[obj] | sim | - | 2 itens no MVP (A/B); ids únicos. |
| `variants[].id` | string | sim | - | `[a-z0-9]` ou `vN` (compatível com `_validar_version`); recomendado `a`/`b`. |
| `variants[].goal` | string | não | `""` | rótulo curto (`curiosity`, `shock`, `clarity` etc.); sem semântica no render. |
| `variants[].hook` | list[string] | sim | - | 1-2 linhas; texto não vazio; sem marca/JP conforme regras da campanha; revisar overlay no preflight. |
| `variants[].first_second` | list[string] | sim | - | >=1 segmento; representa abertura/1º segundo; ordem preservada. |
| `variants[].notes` | string | não | `""` | observação humana/IA. |

Validações semânticas (implementação futura):

- **Payoff congelado:** `defaults.payoff_segments` é idêntico para toda expansão; variante não pode ter `payoff_segments` próprio no MVP.
- **Delta mínimo:** duas variantes só podem diferir em `first_second`, `hook`, `goal`, `notes`; qualquer outro campo divergente = ERRO.
- **Sem sobreposição/ordem:** validar com a mesma disciplina de segmentos (`montar`/`resolve.normalize_segments` e checks de sobreposição em `render.py:971-976`).
- **Limite de tamanho:** primeiro bloco deve ser curto (alvo <= 3,5 s / primeiro segundo de leitura) — AVISO inicial, calibrar depois; payoff total continua sujeito a `cut_rules` da receita.
- **Episódio/campanha:** resolver via `Campaign.find` + `c.episode_id(...)` (não hardcode de path).
- **Spec estrito:** o spec expandido final continua passando por `validar_spec_estrito` (`helpers.py:83-90`) e `validate_clip`/`validate_recipe` no preflight/render.

### 4.4 Opção 2 (alternativa aceita, pior para IA)

Lista completa por variante, duplicando payoff:

```yaml
schema: clip-variants/1
...
variants:
  - id: a
    goal: curiosity
    hook: ["...", "..."]
    segments: ["5813.57-5821.45", "5830.29-5854.35", "5865.51-5875.97", "5885.31-5895.01"]
  - id: b
    goal: shock
    hook: ["...", "..."]
    segments: ["5815.91-5821.45", "5830.29-5854.35", "5865.51-5875.97", "5885.31-5895.01"]
```

Prós: explícito; fácil de depurar. Contras: duplica payoff; IA/humano pode divergir payoff sem perceber; diff ruim; viola a intenção "muda só 1º segundo" na forma do arquivo.

### 4.5 Opção 1 (rejeitada)

Colocar variantes dentro de `recipe.yaml`.

Motivos de rejeição:

- Mistura camadas: receita é estilo/render (camada 2 do sistema de receitas, `docs/planejamento/arquitetura/19-receitas-podcast-e-regras.md`); variante é conteúdo editorial do clipe.
- Reuso ruim: a mesma receita serve muitos clipes; variante é por clipe/momento.
- Campos de conteúdo na receita virariam ruído sem efeito no render (`recipe` valida contra schema `recipe/1`; chaves desconhecidas são erro).
- Aumenta risco de acoplamento com presets/layers/overrides e com o congelamento `recipe.yaml` por versão (`render.py:1147-1158`).

## 5. Naming / versioning / promoção / cache

### 5.1 Estado atual (evidência)

- Nome promovido: `<receita-canônica>-<versão>.mp4` na raiz do clipe (`core/naming.py:97-115`; `render.py:714-717`).
- Versão: letra `a-z` ou `vN` (`core/naming.py:118-120`, `cli.py:45-50`, `core/cliplayout.py:712-799`).
- `next_version` (layout novo) é único por clipe e considera mp4/md na raiz e diretórios `_fontes/<v>/` (`core/cliplayout.py:712-756`).
- `_persistir_spec` pula versão "entregue" (mp4 na raiz ou `_fontes/<v>/` existente) e também barra hash idêntico (`helpers.py:97-147`).
- `demote_previous` move o MP4 anterior promovido para `.clippia/cache/mp4/<sha1>.mp4` e preserva `.md` legado em `_fontes/<v>/` (`render.py:736-757`).
- `saida.json` guarda identidade/promoção/ponteiro para cache (`render.py:1285-1303`).
- `spec` efetivo é congelado antes de gravar/encodar; dry-run não grava/promove (`render.py:1139-1160`, `1234-1236`).

### 5.2 Proposta de convenção

#### Versão entregue/promovida (canônica)

- Manter nome canônico: `<receita>-<letra>.mp4` na raiz do clipe.
- "Vencedor" promovido = versão canônica normal (`a`/`b`/`c`...), promovida pelo fluxo existente de render.
- Não colocar `goal/emotion/caption/title` no nome do MP4. Semântica fica em `variants.yaml` e nos artefatos da versão (`clip.yaml`, `preflight.md`, `saida.json`, `post.yaml`).
- Motivo: nome de arquivo é identificador estável; metadado editorial muda e contém texto livre/ambiguidades; nomear por emoção/title gera churn e parsing frágil.

#### Slot de teste (não promovido) — compatível com a regra dura

Distinção obrigatória:

- **Slot de teste sobrescrevível**: espaço de trabalho para iterar antes de promover. Pode ser sobrescrito conscientemente. Não é "entregue".
- **Versão entregue/promovida**: MP4 canônico na raiz + histórico em `_fontes/<v>/`; nunca sobrescrever. Nova tentativa = nova letra (`-a`, `-b`, ...), preservando histórico.

Proposta compatível (MVP, sem mexer em settings):

- Diretório de teste por variante: `_fontes/_tests/<variant-id>/` (ou equivalente sob `_fontes/`), com `clip.yaml`, `preflight.md`, artefatos de prova/score locais.
- Render de teste **não promove** para raiz e não usa `promoted_paths` canônico. Saída de teste fica marcada como não promovida (ex.: `saida.json` com `promoted: false`, `slot: test`).
- Ao promover vencedor: materializa como versão canônica nova (`a/b/...`) via fluxo normal (`_persistir_spec` + render), preservando o teste como evidência.
- Sobrescrever slot de teste: permitido só no slot `_tests/*` (não promovido). Antes de sobrescrever, copiar o MP4 anterior do slot para `.clippia/cache/mp4/<sha1>.mp4` (reuso de `move_mp4_to_cache`) e registrar `previous_mp4_sha1/cache` no metadata do slot. Isso atende o pedido "sobrescrever slot de teste mas guardar hash" sem violar "nunca sobrescrever versão entregue".

Conflito com regra dura (explicito):

- O pedido do usuário traz "v1-{emotion}-{caption/title}.mp4 sobrescrevível...". Isso conflita com a convenção atual e com a regra operacional de não sobrescrever versão entregue.
- Resolução recomendada: aceitar a **intenção** (slot rápido sobrescrevível + hash guardado), mas **não** o nome no formato proposto para arquivo promovido/entregue. O nome canônico promovido permanece `<receita>-<letra>.mp4`.

### 5.3 Caso "sobrescrever slot de teste mas guardar hash"

Fluxo:

1. Existe `.../_fontes/_tests/a/` com render de teste.
2. Novo render de teste para `a` chega.
3. Se houver MP4 anterior no slot: calcular sha1, mover para `.clippia/cache/mp4/<sha1>.mp4` (dedupe por sha1, sem TTL, como hoje).
4. Gravar novo `saida.json` do slot com ponteiro `previous_test_mp4_sha1/cache`.
5. Não tocar na raiz do clipe nem em versões promovidas.

Isso reaproveita o conceito já existente (`demote_previous` / `move_mp4_to_cache`) mas sem semântica de promoção.

## 6. Integração com código existente

### 6.1 Pontos de encaixe prováveis

| Área | Arquivo (evidência) | Encaixe provável | Observação |
|---|---|---|---|
| Schema/validação de variants | novo módulo em `app/factories/edit/` (ex.: `variants.py`) + schema em `app/factories/edit/schemas/` | carregar/validar `clip-variants/1`; expandir defaults+delta para specs | manter validação estrita nomeada (`arquivo:$.campo`), estilo `core/yamlstrict.py` / `helpers.validar_spec_estrito`. |
| Montagem de spec | `app/factories/edit/cli.py:73-121` (`cmd_clip`), `app/factories/edit/montar.py:129-209` (`montar_spec`) | criar função que gera spec por variante sem duplicar lógica de `--segs/--hook` | não duplicar parser de segmentos/hook em dois lugares. |
| Persistência de spec | `app/factories/edit/helpers.py:92-158` (`_persistir_spec`) | persistir spec da variante (slot teste ou versão canônica) | respeitar guarda de identidade e regra de não sobrescrever entregue. |
| Preflight | `app/factories/edit/helpers.py:161-375` (`_preflight`), `cli.py:104-110/217-225` | gerar `preflight.md` por variante; `--preflight-only` sem render | gate obrigatório antes de render. |
| Render/promoção/cache | `app/factories/edit/render.py:901-1345` (`render`), `714-757`, `1285-1317` | reusar render existente para versão canônica; slot teste exigiria caminho sem promoção | não alterar contrato de promoção da raiz sem decisão explícita. |
| Layout/artefatos | `app/core/cliplayout.py:170-260`, `430-560`, `712-800` | localizar `_fontes/`, versão, spec_path, cache mp4 | `spec_path` já resolve `clip.yaml`/legado (`203-213`). |
| Naming | `app/core/naming.py:73-129` | manter `output_stem` canônico; não codificar emoção no nome | `canonical/short_name/output_stem` já são a porta de naming. |
| Paths/campanha | `app/core/paths.py:200-320` (`Campaign.corte/episode_id/cache`) | resolver clip/campanha/episódio; nunca aceitar dir de saída por flag | `--campaign` já é apelido controlado (AGENTS). |
| Swarm make | `app/factories/agents/swarm/cli.py:483-563` (`cmd_make_ids/cmd_make`), `app/factories/agents/swarm/make.py:111-176` | possível extensão futura: `make --ids ... --variants` ou gerar A/B pós-make | swarm chama CLI público `clippia` (make.py:111-115). Não embutir lógica de render paralela. |
| Swarm post | `app/factories/agents/swarm/cli.py:565-589`, `app/factories/edit/post_io.py:70-219` | pós-publicação deve apontar para versão promovida/vencedora | `post_io.vigente()` escolhe promovida/única/legado (`post_io.py:70-85`). |
| B-roll | `app/factories/edit/broll_plan.py:1-220`, `render.py:807-867` (resolve_extras/broll_md) | decidir se B-roll é compartilhado ou por variante | por padrão: payoff igual => B-roll do payoff pode ser herdado; abertura diferente pode exigir ajuste. |
| Preflight visual/score | `app/factories/edit/scorecard.py` (usado por cli/review context), `app/factories/edit/cli.py:257-320` (`cmd_clip_score`) | comparar variantes com mesmo scorecard técnico | score é por MP4 renderizado/receita. |
| Review humano | `app/factories/edit/review.py:1-120` (`clip-review/1`, estados) | registrar aprovação da variante promovida; não automatizar | cabeçalho reforça: usuário roda `clip-review`. |

### 6.2 O que NÃO mexer

- `app/factories/edit/recipes/**` (a não ser docs futuras; variante não entra em receita).
- `settings/*.yaml` sem necessidade real; e mesmo assim nunca para criar flag de output.
- `core/graph.py` / pipeline de composição / encode.
- Contrato `post/1` além de compatibilidade de leitura.
- `bruto/` e `.clippia/` (estado interno; cache mp4 já é gerido pelo código).
- `.claude/` / skills operacionais além de referência no PRD.

## 7. Compatibilidade / migração

- Clipes antigos sem `variants.yaml` continuam iguais: ausência do arquivo = comportamento atual.
- `campaign-init` não muda.
- Layout de clipe atual permanece (`NNN Título/_fontes/<v>/...`, raiz com `<receita>-<v>.mp4`).
- Specs existentes (`clip.yaml`/`clip.json`) continuam válidos; `read_spec/spec_path` já suporta ambos (`core/cliplayout.py:203-245`).
- Versões legadas sem `saida.json` continuam tratadas por fallbacks existentes (`promoted_clip`/`sole_version_spec`/`find_identical_version`).
- `swarm make --ids` sem variante continua igual.
- Para clipes legados (pasta C##), o fluxo pode suportar só leitura/diagnóstico inicialmente; criação de variante pode exigir layout novo ou regra explícita (open question).

## 8. Riscos e mitigações

| Risco | Impacto | Mitigação |
|---|---|---|
| Sobrescrita acidental de versão entregue/promovida | alto | Manter regra dura: versão promovida nunca sobrescreve. Slot de teste sobrescrevível só em área não promovida (`_tests`), com hash/cache antes de substituir. |
| Drift de payoff entre variantes | alto | `payoff_segments` único em `defaults`; expansão mecânica; validação que compara payoff efetivo de A/B. |
| Hook overlay enganoso (não cumpre payoff) | alto | Preflight obrigatório por variante; manter `hook_sem_payoff`/revisão humana; gate mudo. |
| Sensibilidade editorial / imagem negativa / contexto | alto | Aplicar `/clip-preflight` e regras da campanha (`documentos/REGRAS.md`); variante não isenta revisão. |
| Explosão de renders/custo | médio | MVP = 2 variantes; render só sob comando explícito; default gerar specs/preflight, não MP4. |
| Confusão "qual é o promovido" | alto | Só raiz canônica é promovida; `saida.json` continua sendo fonte de promoção; vencedor marcado no `variants.yaml` (metadado) e promovido como versão canônica. |
| Cache/hash/colisão/limpeza | médio | Reusar `move_mp4_to_cache` (sha1, dedupe). Não apagar cache manualmente. Slot de teste registra previous hash. |
| Compat com `post_io.vigente()` (1 versão vigente) | alto | `vigente()` já olha promovida/única/legado (`post_io.py:70-85`). Testes não promovidos não devem virar "vigente". Promover só vencedor. |
| Compat com `post-build`/`post-send`/`clip-score` assumindo 1 spec | médio | Operar por versão explícita quando necessário; score/review apontam para saída específica. Não mudar defaults sem mapear callers. |
| `swarm make --ids`/fluxo em massa | médio | Não acoplar MVP ao swarm; primeiro comando manual/isolado. Se integrar, um momento => pacote de variantes opcional. |
| Receitas com/sem dead_air, hook overlay, interlúdios | médio | Reusar `montar_spec`/render existentes; variante muda segmentos/hook, não receita. Validar com preflight real por variante. |
| Versões legadas sem clip.yaml/sem layout novo | médio | Resolver spec por `spec_path/read_spec` (`cliplayout.py:203-245`). Slot de teste MVP pode exigir layout novo. |
| Guarda de identidade bloqueia teste intencional | médio | Esperado quando conteúdo é idêntico (B-lite). Mensagem deve orientar reutilizar versão existente. Para A/B real, hashes devem diferir. |
| Nome pedido `v1-{emotion}-{caption/title}.mp4` conflita com regra | alto | Não usar para entregue. Usar só como ideia conceitual de slot; nome canônico fica `<receita>-<letra>.mp4`. |

## 9. Open questions

- **Local canônico do arquivo:** `_fontes/variants.yaml` (por clipe) é a proposta; confirmar se pode coexistir com futuros artefatos de planejamento no mesmo nível.
- **Comando:** `clippia clip --variants <path>` (expansão/render por variante) ou `clippia variants ...` separado? Ou integrar em `swarm make --variants` depois do MVP?
- **MVP de execução:** gerar só specs+preflight por padrão, render só com flag explícita? (recomendado).
- **Como marcar vencedor:** campo `winner: b` em `variants.yaml` + promoção real para versão canônica; ou só promoção real? (precisa evitar fonte dupla divergente).
- **`goal/emotion` entra no nome/metadata?** Nome: não. Metadata: sim em `variants.yaml` e opcional em `saida.json`/post.
- **B-roll por variante:** compartilhar B-roll do payoff por padrão? abertura diferente pode pedir B-roll diferente no primeiro segundo; precisa regra de herança/override.
- **Interação com post:** caption por variante (`defaults.caption`/`variants[].caption`?) ou uma caption final só do vencedor?
- **Suporte a mais de 2 variantes:** schema permite lista; MVP operacional deve limitar a 2 por custo/foco.
- **Slot de teste em layout legado:** suportar ou bloquear com erro nomeado?
- **Onde guardar evidência de comparação:** `preflight.md`/`clip-score` já existem; falta índice pequeno por pacote de variantes?

## 10. Critérios de aceite do PRD (para implementação futura)

1. Existe especificação clara de `clip-variants/1` com `defaults` + `variants` (Opção 3 escolhida), exemplos válidos e inválidos.
2. O PRD define expansão mecânica determinística `segments = first_second + payoff_segments` e regra "mesmo payoff, só 1º segundo/hook muda".
3. O PRD mapeia integração com `cmd_clip`, `_persistir_spec`, `_preflight`, `render`, `cliplayout`, `naming`, `paths`, `post_io`, `swarm make/post`, `broll_plan`, `clip-score` e `clip-review`, citando arquivos.
4. O PRD distingue explicitamente "slot de teste sobrescrevível" de "versão entregue/promovida" e define política de hash/cache para sobrescrita de teste.
5. O PRD mantém compatibilidade com layout/artefatos atuais (`clip.yaml`/`clip.json`, `_fontes/<v>/`, `saida.json`, `promoted_paths`) e não propõe flag de output.
6. O PRD lista riscos concretos (drift, sobrescrita, promoção ambígua, compat post/score/review, B-roll, legado) com mitigação.
7. O PRD deixa open questions fecháveis sem reescrever a direção (comando, vencedor, B-roll por variante, herança de caption).
8. A implementação futura que seguir este PRD consegue: validar um `variants.yaml`, gerar 2 specs/preflights A/B com mesmo payoff, renderizar só após gate humano, e promover vencedor sem sobrescrever versão entregue.

## Resumo de recomendação (curto)

- Implementar Opção 3 com `defaults` + `variants`, arquivo por clipe.
- MVP: validar + expandir + gerar spec/preflight por variante; render explícito; promoção canônica só do vencedor.
- Não inventar naming semântico no MP4 promovido; usar metadados.
- Tratar "slot de teste sobrescrevível" como área não promovida com cache por sha1, nunca como sobrescrita de entregue.