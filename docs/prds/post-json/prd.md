# PRD — Post como dado: `_fontes/post.json` gera `post.md`

**Arquivo:** `docs/prds/post-json/prd.md`
**Status:** proposto, aguardando OK
**Data:** 2026-12-09
**Documentos irmãos:** `plano-implementacao.md`, `gates.md`
**Relação com PRDs anteriores:** substitui, no `docs/prds/effects-library/prd.md`, o item RF17 (l.136) e a árvore de §13 (l.908, l.996) na parte "`<receita>.md` na raiz", e o critério GP2.1 de `effects-library/gates.md:60` ("raiz com `<receita>.mp4`, `.md`, `post.md`"). O resto do layout `NNN Título/_fontes/<v>/` continua valendo. Fica no lugar do `post-seo`/`seo.md` (R12 de `qualidade-clipes-algoritmo-prd.md`, B9).

Legenda: **[V]** verificado no repositório ou em `Cortes\` (arquivo:linha, listagem ou comando) · **[H]** hipótese a confirmar.

---

## 1. Problema

O texto de postagem de um clipe sai hoje de três geradores de markdown que não conversam: `post.make_md` (render e swarm), `seo.render_md` (`post-seo`) e a cópia por versão `<receita>-<v>.md`. O `post.md` só é escrito "se não existe", então fica preso à primeira versão renderizada, e os `.md` por versão repetem 99% do texto com dados técnicos que já estão no `saida.json`. A IA (swarm) não tem contrato para entregar: o resultado dela vira markdown livre. O usuário quer **um arquivo de dados por clipe** (`_fontes/post.json`) do qual o `post.md` é derivado, e o fim do código que gera os redundantes.

### 1.1 Estado atual

| Peça | Onde | O que faz | Evidência |
|---|---|---|---|
| `post.make_md` | `app/factories/edit/post.py:61-106` | markdown com título, SEO, YouTube/TikTok/Reels/X, CTA, créditos, checklist e uma linha técnica (receita, duração, trechos) | [V] |
| `post.hashtags` | `post.py:12-30` | remove `doublecoverage` de qualquer fonte (l.28) | [V] |
| render, layout novo | `app/factories/edit/render.py:923-933` | escreve `<rn>-<v>.md` (sem créditos) **e** `post.md` só se não existe (com créditos) | [V] |
| render, layout legado | `render.py:954-963` | `post.md` só se não existe + `_fontes/<rn>.creditos.txt` | [V] |
| swarm `post` | `app/factories/agents/swarm/postpack.py:92-147` | IA (`creator`, MODO SÓ POSTAGEM) → código limpa (`agentes/seo.py`) → `_fontes/<spec>.post.json` (cache) → `make_md` → **sobrescreve** `post.md`; reescreve campos SEO no `clip-ai-draft.json` (l.129-131) | [V] |
| swarm `make` | `swarm/make.py:470-489` | decide se roda o `postpack` olhando `*.post.json` + `post.md` | [V] |
| `post-seo` | `app/factories/edit/cli.py:255-288`, `seo.py:111-144` | gera `seo.md` na raiz (título, descrição, tags, miniatura, comentário) | [V] |
| caminhos | `app/core/cliplayout.py:171-216` (`artifact`), `219-241` (`next_version`) | `post.md` e `*-<v>.md` vão para a raiz; `next_version` conta `.mp4` **e** `.md` da raiz | [V] |
| auditoria | `app/factories/audit/cli.py:120-121`, `audit.py:119-124` | lê `post.md` como texto para checar hashtags e nomes | [V] |
| aprovação | `app/factories/edit/review.py:322, 344-346` | `clip-review` move `<saida>.md` junto do MP4 | [V] |
| migração legado | `app/factories/edit/migrate.py:185, 323-335, 374-383` | `.md` por receita vai para a raiz; `post.md`/`post.original.md` ficam na raiz | [V] |
| validação | `app/core/jsonschema_lite.py:4-5` | subconjunto do draft 2020-12; **sem** `maxLength`/`minLength` | [V] |
| política | `app/core/policy.py:21-32, 82-95` | `hashtags_base`, `marcas_bloqueadas`, `checklist` por campanha (`.clippia/campanha.json`) | [V] |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | **`post.md` stale.** No `008 Clipe-008`, `post.md` (19:30) diz "receita `interlude-c` · `interlude-c.mp4` · 31.4 s (x1.15)"; depois vieram as versões d (19:33) e e (19:43), 36.1 s, e o `post.md` não mudou. No `001`, `post.md` cita `simple-plus-n.mp4` (variante m) e a raiz só tem `simple-plus-s-s.mp4` e `simple-plus-v29.mp4`. | [V] `ls`/`head` em `Cortes\podcast\double-coverage\david-benavidez\cortes\{001,008}`; `render.py:929` |
| P2 | **`.md` por versão é cópia.** `simple-plus-d-d.md` × `simple-plus-e.md`: `diff` dá 2 linhas (cabeçalho e linha técnica); o resto (3,6 KB) é idêntico. A linha técnica duplica `_fontes/<v>/saida.json` e `recipe.json`. | [V] `diff` no 008; `render.py:924-925` |
| P3 | **Nome errado no texto.** `simple-plus-d-d.md` diz "Clipe: `simple-plus-d.mp4`", mas o arquivo é `simple-plus-d-d.mp4` (sufixo de versão duplicado: `rn` já leva a versão em `render.py:672` e o render soma de novo em l.920/924; `saida.json` de d grava `recipe: simple-plus-d`). | [V] |
| P4 | **X sem `#DoubleCoverage`.** O bloco "## X" do `simple-plus-e.md` termina em `#boxing #Benavidez #WildCard #underdog`; `post.hashtags` remove `doublecoverage` mesmo quando é a hashtag obrigatória da campanha (`post.py:28`). | [V] |
| P5 | **Crédito de B-roll nunca chega ao post.** `credits_for` só recebe pops e fotos (`render.py:930`) e só lê `fonte.licenca` (`render.py:546-549`); o sidecar do `download-asset` guarda a licença em `defaults.licenca` e o texto em `credito` (`factories/download/asset.py:63-72`). | [V] leitura; [H] não renderizei um clipe com B-roll para ver |
| P6 | **IA sem contrato.** O pacote da IA é validado por código (`agentes/seo.py`), mas o produto final é markdown montado por `make_md`; não há schema do que se posta. | [V] `postpack.py:132-144` |
| P7 | **`post-seo` morto no layout novo.** Compara `cr.folder.name` com `--clip` (`"008 Clipe-008" != "C08"`, `cli.py:268`) e procura `_fontes/clip.json`, que no layout novo está em `_fontes/<v>/clip.json` (`cli.py:271`). | [V] leitura + listagem do 008 |
| P8 | **`next_version` pode reusar letra.** Só olha a raiz (`cliplayout.py:225-232`). No 008 a raiz tem c, d, e; `_fontes/a/` e `_fontes/b/` existem. Sem `--version`, a próxima seria `a`, que já tem pasta. Tirar os `.md` da raiz reduz ainda mais o sinal. | [V] leitura + listagem; não executado |
| P9 | **Doc diverge do código.** `ARCHITECTURE.md:532` diz que o swarm grava `<receita>.post.md`; o código grava `post.md` (`postpack.py:143`). Ajuda do `swarm post` repete o erro (`swarm/cli.py:727`). | [V] |

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | Uma fonte por clipe: `cortes/<NNN Título>/_fontes/post.json` (`post/1`) | G-FONTE, G1.x |
| O2 | `post.md` = função pura de `post.json`, byte-idêntica | G-GOLDEN |
| O3 | Nenhum `*.md` além de `post.md` na raiz depois de render, swarm ou build | G-SEMREDUNDANTE |
| O4 | Texto desatualizado é detectado | G-STALE |
| O5 | Regras de campanha no texto (hashtags obrigatórias, marca, IA, inglês, limites) | G-COMPLIANCE |
| O6 | IA entrega JSON validado por schema, nunca markdown | G-SCHEMAIA |
| O7 | Clipes existentes migrados sem perda | G-MIGRACAO |

## 3. Não-objetivos

- **Cliente do Postiz.** Este PRD só entrega o contrato que ele vai ler (`efetivo(post, plataforma)`). Qual MP4 subir continua vindo de `saida.json` (`promovida`), não do `post.json`.
- **Reescrever o creator/prompt.** O `creator_v2` continua o mesmo; muda só o destino do que ele devolve.
- **Renomear MP4s antigos** (`*-d-d.mp4`). A correção do sufixo duplicado vale só para renders novos (pergunta Q7).
- **Gerar texto com IA no render.** O render só cria um `post.json` inicial determinístico.
- **Tirar os campos SEO do `clip/1`.** `title`, `caption_short`, `description_yt`, `keywords`, `hashtags`, `cta_question` continuam como **semente** do post inicial.
- **Mexer no layout legado `content/`** (somente leitura).

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Usuário que posta | `post.md` legível, com contagem de caracteres e checklist, coerente com o clipe | editar `post.md` e perder a edição |
| IA do swarm (`postpack`) | schema fechado do que preencher | inventar campo, escrever markdown, citar IA |
| Cliente Postiz (futuro) | campos por plataforma prontos para API | parsear markdown |
| Revisor (Opus) | dizer "este texto foi escrito para qual clip.json" | — |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | `post.json` mora em `<clipe>/_fontes/post.json` (pasta `metadados` de `settings/naming.yaml`), um por clipe, para os dois layouts. `artifact(..., "post.json")` devolve esse caminho em qualquer versão. |
| RF2 | `render_md(post) -> str` é pura (sem I/O, sem relógio, sem política): mesmo `post.json` ⇒ mesmos bytes; UTF-8 sem BOM, `\n`. Primeira linha é o cabeçalho de origem (§7.4). |
| RF3 | O render (layout novo e legado) **cria** `post.json` só se não existe (origem `render`), **nunca** o reescreve, e regrava `post.md` a partir dele. Não escreve mais `<rn>-<v>.md` nem `<rn>.creditos.txt`. |
| RF4 | `post.md` editado à mão (corpo não bate com o `corpo_sha1` do cabeçalho) ou sem cabeçalho (legado) **não** é sobrescrito: o comando avisa e o `post-check` dá ERRO. |
| RF5 | `clippia swarm post` produz `post.json` (origem `ia`, modelo `:free`) validado por schema + regras antes de gravar; em ERRO, uma tentativa de reparo (a que já existe), depois falha sem gravar. Não grava mais `<spec>.post.json` nem reescreve o `clip-ai-draft.json`. |
| RF6 | `clippia post-build --campaign C (--clip C## | --all) [--refresh]`: cria `post.json` se falta (a partir do clip.json vigente), com `--refresh` refaz um `post.json` de origem `render` que esteja stale, valida e regrava `post.md`. Recusa `--refresh` em origem `ia`/`usuario`. |
| RF7 | `clippia post-check --campaign C (--clip C## | --all)`: só leitura. Schema, regras da campanha, stale, `post.md == render_md(post.json)`, edição manual do JSON. Sai ≠ 0 se houver ERRO. |
| RF8 | `clippia post-migrate`: dry-run por padrão; `--apply --confirm <sha8>`; `--rollback <ts>`; cria `post.json` (origem `migracao`) do clip.json vigente e **move** `.md` antigos da raiz para `_fontes/_legado-md/`. Nada apagado. |
| RF9 | Créditos: B-roll (`credito` do sidecar do asset), fotos/pops com licença que exige atribuição e `source.credit` do vídeo viram `creditos[]`; cada `texto` precisa aparecer na descrição do YouTube (ERRO se faltar). |
| RF10 | `post-seo` vira alias deprecado de `post-build` (não grava `seo.md`); `seo.compose` passa a ser a semente determinística de título/descrição/tags quando o clip.json não traz campos SEO. |

### 5.2 Não funcionais

- Camadas: contrato puro em `app/factories/edit/post.py`; I/O em `app/factories/edit/post_io.py`; schema em `app/factories/edit/schemas/post-1.schema.json`; `core.compliance` ganha só funções puras de texto. `core` não importa `factories` (guarda em `test_arquitetura.py`).
- Escrita atômica (`core.atomicio.write_text/write_json`, já LF + UTF-8, `atomicio.py:13-22`).
- Nenhuma flag nova muda diretório. `--spec`/`--base` só escolhem entrada.
- 1 comando = 1 função `cmd_*`; ajuda curta; registrar em `edit/factory.json` e em `test_cli_registry.py:16-27`.

## 6. Alternativas e escolha

| Critério (peso) | A. `_fontes/post.json` por clipe (escolhida) | B. `post.json` por versão em `_fontes/<v>/` | C. `post.md` continua fonte (parse) | D. Texto dentro do `clip.json` |
|---|---|---|---|---|
| Um post por clipe (3) | sim | não: N cópias (é o P2 de hoje) | sim | não: clip.json é por versão |
| Contrato p/ IA e Postiz (3) | schema | schema | markdown livre | schema já existe, mas mistura render e texto |
| Editar texto não mexe no render (2) | sim | sim | sim | não: muda sha do input do render |
| Detecta stale (2) | `base` + sha | trivial, mas multiplica arquivos | não | n/a |
| Custo (1) | médio | médio | baixo | baixo |

B repete o problema atual. C não dá contrato nem para a IA nem para o Postiz. D faz cada edição de legenda virar "clip.json novo" e polui o stale/versões.

## 7. Solução escolhida

### 7.1 Layout

```
cortes/008 Clipe-008/
  post.md                      <- DERIVADO (nunca editar)
  simple-plus-e.mp4            <- (MP4s inalterados)
  _fontes/
    post.json                  <- FONTE do texto (post/1), nível do CLIPE
    _legado-md/                <- só criada pelo post-migrate --apply
    e/clip.json  e/saida.json  ...
```

Por que nível do clipe: o post é um por clipe (já era a regra declarada em `postpack.py:5` e `render.py:10`); a versão do vídeo só muda o MP4. Qual versão o texto descreve fica em `base`.

### 7.2 Schema `post/1` (`app/factories/edit/schemas/post-1.schema.json`)

Validado com `jsonschema_lite.validate(..., unknown_level="ERRO")` (parâmetro já existe, `jsonschema_lite.py:45`). `maxLength`/`minLength` entram no `jsonschema_lite` na F1 (hoje não existem); `pattern` passa a ter a semântica ECMA do `$` (só o fim do texto, não antes de um `\n` final). Campos de UMA linha (`titulo`, `titulos_alt[]`, `plataformas.youtube.titulo`, `creditos[].texto`, `creditos[].licenca`) rejeitam `\r`/`\n`; `campanha` é `^[a-z0-9-]+$` (vai no comentário do cabeçalho do `post.md`). `plataformas.x.texto` não tem `maxLength` no schema: o limite do X é de PESO (§7.7), não de caracteres. Limites de plataforma são [H] (fonte externa, conferir antes da F1): YouTube título 100, descrição 5000, tags 500 caracteres somados; Instagram 2200 e 30 hashtags; TikTok 2200 (conservador); X 280.

```json
{
 "type": "object",
 "required": ["schema", "clip", "campanha", "titulo", "legenda_curta", "descricao_yt", "tags_yt", "hashtags", "cta", "creditos", "plataformas", "checklist", "origem", "base"],
 "additionalProperties": false,
 "properties": {
  "schema": {"const": "post/1"},
  "clip": {"type": "string", "pattern": "^C\\d+$"},
  "campanha": {"type": "string", "pattern": "^[a-z0-9-]+$"},
  "titulo": {"type": "string", "minLength": 1, "maxLength": 100, "pattern": "^[^\\r\\n]*$"},
  "titulos_alt": {"type": "array", "maxItems": 5, "items": {"type": "string", "minLength": 1, "maxLength": 100, "pattern": "^[^\\r\\n]*$"}},
  "legenda_curta": {"type": "string", "minLength": 1, "maxLength": 2200},
  "descricao_yt": {"type": "string", "minLength": 1, "maxLength": 5000},
  "tags_yt": {"type": "array", "maxItems": 30, "items": {"type": "string", "minLength": 1, "maxLength": 100}},
  "hashtags": {"type": "array", "minItems": 1, "maxItems": 30, "items": {"type": "string", "pattern": "^[A-Za-z0-9]{2,30}$"}},
  "cta": {"type": "object", "required": ["pergunta", "fixar"], "additionalProperties": false,
          "properties": {"pergunta": {"type": "string", "maxLength": 90}, "fixar": {"type": "boolean"}}},
  "creditos": {"type": "array", "items": {"$ref": "#/$defs/credito"}},
  "plataformas": {"type": "object", "additionalProperties": false, "properties": {
    "youtube": {"type": "object", "additionalProperties": false, "properties": {
      "titulo": {"type": "string", "minLength": 1, "maxLength": 100, "pattern": "^[^\\r\\n]*$"},
      "descricao": {"type": "string", "minLength": 1, "maxLength": 5000},
      "tags": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 100}},
      "visibilidade": {"enum": ["public", "unlisted", "private"]}}},
    "instagram": {"type": "object", "additionalProperties": false, "properties": {"legenda": {"type": "string", "minLength": 1, "maxLength": 2200}}},
    "tiktok": {"type": "object", "additionalProperties": false, "properties": {"legenda": {"type": "string", "minLength": 1, "maxLength": 2200}}},
    "x": {"type": "object", "additionalProperties": false, "properties": {"texto": {"type": "string", "minLength": 1, "maxLength": 2200}}}}},
  "capa": {"type": "object", "required": ["versao", "t_s"], "additionalProperties": false,
           "properties": {"versao": {"type": "string", "pattern": "^([a-z]|v\\d+)$"}, "t_s": {"type": "number", "minimum": 0}}},
  "checklist": {"type": "array", "items": {"type": "string"}},
  "origem": {"type": "object", "required": ["gerado_por", "em", "conteudo_sha1"], "additionalProperties": false, "properties": {
    "gerado_por": {"enum": ["render", "ia", "usuario", "migracao"]},
    "modelo": {"type": "string", "pattern": "^$|:free$"},
    "prompt": {"type": "string"},
    "run": {"type": "string"},
    "em": {"type": "string", "pattern": "^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2}$"},
    "conteudo_sha1": {"type": "string", "pattern": "^[0-9a-f]{40}$"}}},
  "base": {"type": "object", "required": ["versao", "clip_json", "clip_json_sha1", "texto_sha1", "campos_sha1", "trechos"], "additionalProperties": false, "properties": {
    "versao": {"type": "string", "pattern": "^([a-z]|v\\d+)?$"},
    "clip_json": {"type": "string", "pattern": "^[A-Za-z0-9_.-]+\\.json$"},
    "clip_json_sha1": {"type": "string", "pattern": "^[0-9a-f]{40}$"},
    "texto_sha1": {"type": "string", "pattern": "^[0-9a-f]{40}$"},
    "campos_sha1": {"type": "object", "additionalProperties": {"type": "string", "pattern": "^[0-9a-f]{12}$"}},
    "trechos": {"type": "array", "items": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "number", "minimum": 0}}}}}
 },
 "$defs": {
  "credito": {"type": "object", "required": ["texto", "tipo"], "additionalProperties": false, "properties": {
    "texto": {"type": "string", "minLength": 1, "maxLength": 300, "pattern": "^[^\\r\\n]*$"},
    "tipo": {"enum": ["broll", "foto", "video"]},
    "asset": {"type": "string"},
    "licenca": {"type": "string", "pattern": "^[^\\r\\n]*$"}}}
 }
}
```

Significado dos campos que não são óbvios:

| Campo | Regra |
|---|---|
| textos (`titulo`, `legenda_curta`, `descricao_yt`, overrides) | **finais, como vão ao ar** (WYSIWYG). O renderer não concatena hashtags nem créditos. Quem cria (render/IA/migração) já monta o texto final. |
| `plataformas.<p>` | override opcional. Valor efetivo: `efetivo(post, "youtube") = {titulo: yt.titulo or titulo, descricao: yt.descricao or descricao_yt, tags: yt.tags or tags_yt, visibilidade: yt.visibilidade}`; instagram/tiktok: `legenda or legenda_curta`; x: `texto or legenda_curta`. Função pura, a mesma que o Postiz usa. |
| `checklist` | cópia de `CampaignPolicy.checklist` no momento da escrita (mantém `render_md` puro). `post-check` avisa se divergir da política atual. |
| `origem.conteudo_sha1` | `sha1_json` dos campos de conteúdo (tudo menos `origem`, `base`). Se o arquivo mudar e o sha não bater, foi edição manual: `post-check` avisa e o próximo `post-build` grava `gerado_por: usuario`. |
| `base.clip_json_sha1` | sha1 do arquivo clip.json usado (auditoria; é o mesmo campo de `saida.json`). |
| `base.texto_sha1` | `sha1_json` da **projeção de texto** do clip.json: `title, titles_alt, hook, cta_question, caption_short, description_yt, keywords, hashtags, tags, broll, triggers` (**sem** `segments`). Resumo rápido: igual = nada de texto mudou. |
| `base.campos_sha1` | `{campo: sha1_json(valor)[:12]}` para cada campo da projeção presente no clip.json. Permite o `post_stale` dizer QUAIS campos mudaram sem guardar o texto nem depender do clip.json original, e sem comparar o post com o clip (o post diverge de propósito: créditos na descrição, título da IA). |
| `base.trechos` | `[[ini, fim], ...]` de `segments`, arredondados a 0,01 s. O stale compara numericamente (§7.5), não por hash. |
| `schema` | segue a convenção do repo (`clip/1`, `saida/1`, `errors/1`); por isso não há `versao_schema`. |

### 7.3 Exemplo válido (baseado no C08 real; crédito, `texto_sha1` e `conteudo_sha1` ilustrativos; `campos_sha1` e `trechos` vêm do clip C08 da fixture)

```json
{
 "schema": "post/1",
 "clip": "C08",
 "campanha": "david-benavidez",
 "titulo": "David Benavidez Fat Kid Wild Card Knockout Story",
 "titulos_alt": ["Benavidez Was Called The Fat Kid At Wild Card Gym"],
 "legenda_curta": "David Benavidez reveals being called 'fat kid' at Wild Card gym then knocking out an amateur champion 🥊 #DoubleCoverage #boxing #Benavidez #WildCard #underdog",
 "descricao_yt": "David Benavidez shares his Wild Card gym story where he was called the 'fat kid' then knocked out an amateur champion.\n\nFrom the full episode of Double Coverage.\n\nFull episode: https://www.youtube.com/watch?v=FyAd-W8-D7s\n\nCredits: Example Channel — Sparring footage (https://www.youtube.com/watch?v=EXAMPLE)\n\n#DoubleCoverage #boxing #Benavidez #WildCard #underdog",
 "tags_yt": ["David Benavidez", "Wild Card gym", "Freddie Roach", "boxing story", "Double Coverage podcast"],
 "hashtags": ["DoubleCoverage", "boxing", "Benavidez", "WildCard", "underdog"],
 "cta": {"pergunta": "Have you ever been underestimated then proved everyone wrong?", "fixar": true},
 "creditos": [{"texto": "Example Channel — Sparring footage (https://www.youtube.com/watch?v=EXAMPLE)", "tipo": "broll", "asset": "asset:0123456789ab", "licenca": "terceiros"}],
 "plataformas": {"youtube": {"visibilidade": "private"}, "x": {"texto": "Benavidez was the 'fat kid' at Wild Card. Then he knocked out a champion. #DoubleCoverage #boxing"}},
 "capa": {"versao": "e", "t_s": 1.4},
 "checklist": ["- [ ] Legenda com #DoubleCoverage", "- [ ] Texto de tela em inglês", "- [ ] Sem IA, sem botting, sem imagem negativa"],
 "origem": {"gerado_por": "ia", "modelo": "nvidia/nemotron-3.5-lightning:free", "prompt": "creator_v2", "run": "20261209_make", "em": "2026-12-09T19:45:02", "conteudo_sha1": "5f1c0a9e0d2b7c4e8a1f3b6d9c2e4a7b0c1d2e3f"},
 "base": {"versao": "e", "clip_json": "clip.json", "clip_json_sha1": "d4891de018b9e88d95f4b7d6b105bf325d81de16", "texto_sha1": "9b2e4d6f8a0c1e3a5b7d9f1a3c5e7b9d0f2a4c6e",
  "campos_sha1": {"title": "668617b0f5cb", "hook": "50ffd334c081", "cta_question": "5c16d7cf0705", "caption_short": "595ac9233d34", "description_yt": "0f112a1548d9", "keywords": "9da927be3bec", "hashtags": "1b5437b2a2ad"},
  "trechos": [[1218.63, 1236.53], [1244.51, 1253.35], [1276.75, 1279.58], [1280.55, 1287.07]]}
}
```

### 7.4 `post.md` derivado

Função `render_md(post)`. Saída para o exemplo (trecho):

````markdown
<!-- GERADO de _fontes/post.json (post/1) · json_sha1=<sha1_json(post)> · corpo_sha1=<sha1 do texto abaixo desta linha> · NÃO EDITE: edite _fontes/post.json e rode `clippia post-build --campaign <campanha> --clip C08` -->
# C08 · David Benavidez Fat Kid Wild Card Knockout Story

Origem: ia (nvidia/nemotron-3.5-lightning:free, creator_v2) em 2026-12-09T19:45:02 · escrito para `_fontes/e/clip.json` (texto_sha1 9b2e4d6f)

## YouTube Shorts
Título (48/100):
```
David Benavidez Fat Kid Wild Card Knockout Story
```
Descrição (N/5000):
```
...
```
Tags (N/500):
```
David Benavidez, Wild Card gym, Freddie Roach, boxing story, Double Coverage podcast
```
Visibilidade: private

## Instagram Reels (N/2200)
## TikTok (N/2200)
## X (N/280)
## Comentário fixado
## Créditos (já incluídos na descrição do YouTube)
## Títulos alternativos
## Antes de postar
- [ ] Legenda com #DoubleCoverage
...
````

Regras: seções vazias não aparecem; contagens usam `len()` do texto efetivo; ordem fixa; sem data de geração (o `em` é dado do JSON). Sem receita, duração ou trechos: isso está em `_fontes/<v>/saida.json` e `recipe.json`.

### 7.5 Stale

- **Versão vigente** do clipe: `_fontes/<v>/saida.json` com `promovida: true` (gravado pelo `clip-review`, `review.py:356-361`); sem isso, o de maior `promoted_at`; layout legado: `_fontes/clip.json`.
- `post-check` (`post.stale(post, spec_vigente)`; não precisa do clip.json original): campo de texto com `sha1_json(valor)[:12]` ≠ `base.campos_sha1` (ou campo que passou a existir/sumiu) ⇒ **ERRO `post_stale`** citando os campos; trechos: contagem diferente de `base.trechos` ou algum extremo movido em mais de 0,25 s ⇒ **AVISO `post_stale_trechos`** (ruído de snap de até 0,25 s não acusa). Re-render com outra receita e o mesmo texto não acusa. Stale compara o clip.json com o que o post guardou de `base`; NUNCA o texto do post com o do clip (o post diverge de propósito).
- O render, ao achar `post.json` stale, só avisa (`warnings`), não reescreve.
- Correção: origem `render` → `post-build --refresh`; origem `ia` → `swarm post --regen`; origem `usuario` → editar o JSON e `post-build` (que atualiza `base`).

### 7.6 Quem escreve `post.json`

| Escritor | Quando | Origem | Sobrescreve? |
|---|---|---|---|
| render | depois de promover o MP4, se `post.json` não existe | `render` | nunca |
| `post-build` | falta o arquivo; ou `--refresh` em origem `render` stale | `render` | só origem `render` |
| `swarm post` | sempre que chamado | `ia` | `ia`/`render`/`migracao` sem flag; `usuario` só com `--regen` |
| usuário | à mão | detectado por `conteudo_sha1` → `usuario` no próximo `post-build` | — |
| `post-migrate --apply` | clipe sem `post.json` | `migracao` | nunca |

Semente determinística (render, `post-build`, migração), na ordem: campos SEO do clip.json (`title`, `titles_alt`, `caption_short`, `description_yt`, `keywords`, `hashtags`, `cta_question`); o que faltar vem de `seo.compose(spec, words, policy)` (`seo.py:111-130`). Hashtags: `policy.hashtags_base` primeiro, depois as do clip.json, sem duplicar (case-insensitive); `recipe.post.base_tags` só se a campanha não tem `hashtags_base` (comportamento atual, `post.py:12-24`), **sem** o filtro de `doublecoverage`. Legenda curta sem campo no clip.json = `titulo + " " + hashtags`. Descrição sem campo = texto do `seo.compose` + linha `Credits:` + linha de hashtags.

### 7.7 Validação (`post.validate(post, policy) -> findings`)

Formato dos achados do pré-voo (`{"nivel","codigo","caminho","msg"}`).

| Código | Nível | Regra |
|---|---|---|
| `schema_*` | ERRO | `post/1`, campo desconhecido também ERRO |
| `hashtag_obrigatoria` | ERRO | cada `policy.hashtags_base` presente em `hashtags` (sem distinguir caixa) **e** como `#tag` em todo texto efetivo postado (YouTube descrição, Instagram, TikTok, X). `#tag` = `(?<![\w/#])#tag(?!\w)`, sem caixa: `#DoubleCoverage_2024`, `#DoubleCoverageNow` e `https://x.com/#DoubleCoverage` NÃO contam |
| `menciona_ia` | ERRO | `compliance.has_ai_term` (NFKC, sem caracteres de largura zero) em qualquer texto, inclusive `hashtags[]` (com `#`) e `creditos[].licenca`: `AI`/`IA`/`A.I.`/`#AIart`/`OpenAI`/`GPT4`/`ChatGPT`/`generated`/`artificial`/`Claude`; `Claude [E.] Shannon` não conta |
| `japones` / `nao_ingles` | ERRO / AVISO | CJK (kana inclusive meia largura, pontuação CJK como `。`, Ext A, ideogramas, Hangul) = ERRO; letra fora de ASCII (emoji permitido; NFC antes, então acento combinante é visto) = AVISO |
| `homoglifo` | ERRO | palavra que mistura letra latina com cirílica/grega (`Nіke`) |
| `caractere_cr` | ERRO | `\r` em qualquer string do JSON (o `post.md` é LF puro) |
| `yt_caractere_proibido` | ERRO | `<` ou `>` no título ou na descrição efetivos do YouTube |
| `marca_bloqueada` | ERRO | `policy.marcas_bloqueadas` (da campanha) em qualquer texto, em `hashtags[]` e em `creditos[].licenca`; comparação sem caixa, em forma normalizada (NFKC, sem largura zero, cirílico/grego parecido dobrado para latim), aceita plural (`Nikes`) e começo de hashtag (`#NikeAir`). A lista global `marcas_bloqueadas.json` é de **tela** e não se aplica (mantém `agentes/seo.py:85`) — ver Q5 |
| `cta` | ERRO | `compliance.cta_errors(cta.pergunta)` (`core/compliance.py:55-66`) |
| `credito_ausente` | ERRO | cada `creditos[].texto` dentro da descrição efetiva do YouTube |
| `tags_yt_500` | ERRO | `", ".join(tags efetivas)` + 2 por tag com espaço (aspas do YouTube) > 500 [H] |
| `x_280` | ERRO | **peso** do texto efetivo do X > 280 [H]: URL = 23, code point acima de U+10FF = 2 (emoji, CJK, travessão), o resto = 1; números em `post.LIMITES` |
| `hashtags_ig_30` | ERRO | mais de 30 hashtags na legenda do Instagram (`#` de URL, de `C#` e de `&#39;` não contam) |
| `casa_*` | AVISO | limites da casa do swarm (`agentes/seo.py:12-14`: legenda ≤ 150 sem hashtags, também para o override do Instagram; descrição 300-2000, 3-5 hashtags) |
| `checklist_desatualizado` | AVISO | `checklist` ≠ `policy.checklist` |
| `post_stale` / `post_stale_trechos` | ERRO / AVISO | §7.5 |
| `post_md_divergente` | ERRO | `post.md` ≠ `render_md(post.json)` |
| `post_json_editado` | AVISO | `conteudo_sha1` não bate |

### 7.8 Comandos (factory `edit`)

```
clippia post-build   --campaign C (--clip C08 | --all) [--refresh]
clippia post-check   --campaign C (--clip C08 | --all)            # só leitura; exit 1 com ERRO
clippia post-migrate --campaign C [--clip C08] [--base e [--spec clip-ai-draft]] [--apply --confirm <sha8>] [--rollback <ts>]
clippia post-seo ...  # DEPRECADO: chama post-build, não grava seo.md
```

`--clip` aceita `C08`, `8`, `008`, `008 Título` via `parse_clip_ref` (corrige P7).

### 7.9 Migração (`post-migrate`)

- **Estado atual [V]:** david-benavidez tem `post.md` em 001, 002, 008, 010, 017; `post.original.md` em 001; `.md` por versão em 001 (`simple-plus-s-s.md`) e 008 (`simple-plus-d-d.md`, `simple-plus-e.md`); `saida.json` só em 001 (s) e 008 (c, d, e). 002 e 010 não têm `saida.json` (só `clip-*.json`/`clip-ai-draft.json`). Não varri `shannon-briggs` nem `other-campaign`.
- **Mapa:** clipe com versão vigente ⇒ `post.json` (origem `migracao`) derivado do clip.json dela (semente §7.6, **sem parsear markdown**); `post.md`, `post.original.md`, `seo.md` e `*-<v>.md` da raiz ⇒ `_fontes/_legado-md/<mesmo nome>`; depois `post.md` novo é gerado. Sem versão vigente ⇒ `sem_base`, pulado e listado; o usuário escolhe com `--clip X --base <v> [--spec <nome>]`.
- **Dry-run:** não escreve nada; imprime por clipe: base escolhida, arquivos a mover com sha1, e `diff --stat` entre o `post.md` antigo e o novo (para o usuário ver texto que vai sair do `post.md` vigente). Plano salvo em `.clippia/migracoes/<ts>/plano-post.json`; `sha8` do plano.
- **Aplicação:** `--apply --confirm <sha8>`; diário `.clippia/migracoes/<ts>/diario.jsonl` com mapa inverso e sha1 antes/depois (mesmo mecanismo de `migrate.py:526-566`). Nada apagado. Arquivo travado ⇒ para, diário consistente, retomada sem duplicar.
- **Rollback:** `--rollback <ts>` move de volta os `.md` e remove só os `post.json`/`post.md` que o próprio diário criou (sha1 conferido); se o sha1 mudou desde então, não toca e lista.

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| `*.md` na raiz de clipe novo depois de render | 1 (`post.md`) | F3 |
| `post-check --all` nas campanhas migradas | 0 `post_md_divergente` | F7 |
| Chamadores de `make_md`/`seo_block`/`seo.render_md` | 0 | F8 |
| Pacotes da IA gravados sem passar no schema | 0 | F5 |

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status |
|---|---|---|---|---|---|---|
| R1 | Render sobrescreve `post.md` editado à mão | 5 | 3 | 15 | `corpo_sha1` no cabeçalho; sem cabeçalho/divergente = não escreve (RF4) | V: 001 tem `post.original.md`, indício de edição manual |
| R2 | `next_version` reusa letra de `_fontes/<v>/` | 4 | 3 | 12 | F2 passa a contar diretórios de `_fontes/` | V (leitura) |
| R3 | Regex de `artifact` (`cliplayout.py:206`) manda `*.md` com hífen para a raiz; mudar desloca algum chamador | 3 | 2 | 6 | F2 lista os chamadores (`make.py:135` é o único com `.md`) e testa | V (grep) |
| R4 | Stale ruidoso (snap de emendas muda `segments` a cada render) | 3 | 4 | 12 | projeção de texto sem trechos; trechos em `base.trechos` com tolerância de 0,25 s e só AVISO | H |
| R5 | `clip-review`/`clip-score` dependem de nomes | 3 | 2 | 6 | `clip-score` olha só `.mp4` + `recipe.json` (`cli.py:237-238`); `_promover` perde só o bloco do `.md` | V |
| R6 | Clipes legados sem base | 2 | 5 | 10 | `sem_base` + `--base` | V |
| R7 | IA cria campo extra ou markdown | 3 | 3 | 9 | schema com desconhecido = ERRO; reparo 1x | V (param existe) |
| R8 | Limites de plataforma errados | 2 | 3 | 6 | tabela única em `post.py`; [H] até conferir | H |
| R9 | Texto do `post.md` antigo (editado) se perde na migração | 4 | 3 | 12 | move para `_legado-md/` + diff no dry-run | V |
| R10 | `test_cli_registry` exige conjunto exato de comandos (l.61, 64) | 1 | 5 | 5 | atualizar `COMANDOS_ANTIGOS` na F4 | V |
| R11 | Sufixo duplo do MP4 (`-d-d`) faz o `swarm make` não achar o MP4 (`make.py:132-134`) | 3 | 4 | 12 | F3b (Q7) | V leitura; H efeito |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | `post.json` no nível do clipe | por versão | um post por clipe; versão vai em `base` |
| D2 | textos finais (WYSIWYG) | renderer concatenar hashtags/créditos | Postiz e humano veem o mesmo texto; validação simples |
| D3 | `"schema": "post/1"` | `versao_schema` | convenção do repo |
| D4 | checklist copiado no JSON | `render_md(post, policy)` | `render_md` puro e golden estável |
| D5 | campo desconhecido = ERRO só no `post/1` | AVISO global | é contrato de saída da IA; `clip/1` segue na transição |
| D6 | `maxLength`/`minLength` no `jsonschema_lite` | limites só em código | o schema é o que a IA lê; 6 linhas, testável |
| D7 | comandos na factory `edit` | factory nova `post` | `post.py` e `post-seo` já moram lá |
| D8 | `seo.compose` vira semente | apagar `seo.py` | é o único gerador determinístico de título/descrição/tags a partir da fala |
| D9 | `postpack` para de gravar `<spec>.post.json` e de reescrever o draft | manter cache | `post.json` origem `ia` é o cache; reescrever o draft muda o sha do input e dispara stale (Q6) |
| D10 | stale por projeção de texto | sha do arquivo | sha do arquivo muda a cada receita/snap |

## 11. Perguntas em aberto

Ver também o relatório do planejador. Fechadas, com recomendação:

| # | Pergunta | Recomendação |
|---|---|---|
| Q1 | `post-seo`/`seo.md`: absorver em `post-build` (alias deprecado, sem `seo.md`)? | Sim |
| Q2 | Migração move `post.md`/`*-<v>.md`/`post.original.md`/`seo.md` antigos para `_fontes/_legado-md/` (com `--confirm`)? Ou deixa na raiz? | Mover |
| Q3 | Clipe sem `saida.json` (002, 010): pular e exigir `--base`, ou usar o clip json mais recente por data? | Pular |
| Q4 | Stale de texto bloqueia (`post-check` ERRO) ou só avisa? | ERRO (texto); AVISO (só trechos) |
| Q5 | Marca no texto do post: ERRO só para `marcas_bloqueadas` da campanha (lista global vale só para tela)? | Sim |
| Q6 | `swarm post` para de escrever SEO no `clip-ai-draft.json`? | Sim |
| Q7 | Corrigir o sufixo duplo de MP4 novo (`simple-plus-d-d.mp4` → `simple-plus-d.mp4`) numa fase própria? | Sim, F3b, sem renomear antigos |
| Q8 | `visibilidade` do YouTube quando ausente: o cliente Postiz usa `private`? | `private` até a integração ser provada |
| Q9 | TikTok: limite 2200 (conservador) ou 4000? | 2200 |
