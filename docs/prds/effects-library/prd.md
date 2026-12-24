# PRD — Biblioteca de efeitos desacoplada (`effects/1`) com camada de intenção

**Arquivo:** `docs/prds/effects-library/prd.md`
**Status:** proposto, aguardando OK (revisão 3, com as respostas do usuário e o layout de clipe, 2026-12-07)
**Data:** 2026-12-07
**Documentos irmãos:** `docs/prds/effects-library/plano-implementacao.md` (fases), `docs/prds/effects-library/gates.md` (portões), `docs/prds/effects-library/elicitacao-log.md` (rodadas de elicitação, opcional)
**Relação com PRDs anteriores:** continua o `docs/prds/render-declarativo-camadas-prd.md` (status: proposto). Daquele PRD já foram implementados o loudnorm de 2 passadas (`graph._loudnorm_filter` com `analyze`/`measured`, `graph.audio_plan`), o validador de `recipe/1`/`clip/1` (`edit/validar.py`), os goldens por receita (`tests/test_render_snapshots.py`) e a anotação `x-tempo` (6 campos em `edit/schemas/`). O item `recipe.layers` com `z` **não** foi implementado (0 ocorrências de `layers` em `graph.py`/`render.py`) e este PRD o **substitui** pelo mapa de slots (§7.2). Também estende o `docs/prds/broll-momentos-prd.md`: o léxico de eventos sai do código e vai para a campanha (§10).

Legenda: **[V]** verificado no repositório (arquivo:linha ou comando) · **[H]** hipótese a confirmar na implementação.

### Mudanças das revisões 2 e 3 (respostas do usuário)
| Pergunta | Resposta do usuário | Onde entrou |
|---|---|---|
| Léxico de boxe | Tudo desacoplado; o agente decide | §10 (gatilhos por campanha), D9, D12 |
| `fortnitecreative` na raiz | Não é intencional; é defeito | P5, F0 do plano, gate G0.6 |
| AVISO→ERRO | Delegado ao agente | D13 (ciclo para som desconhecido) |
| Overlay duplo | Delegado ao agente | D14 (ERRO imediato no pré-voo, sem junção) |
| Template de animação por IA | Não conta como "IA gerada" | §3, §8.4, D11 |
| Assets | Centralizados por episódio, não por clipe | §11, D15 |
| Registro de aprovação | "Pense nisso" | §12, D16 |
| Local do PRD | `docs/prds/` | este arquivo |
| Layout de clipe (revisão 3) | `cortes/001 Título/` com `_fontes/<versão>/` autocontida; clipes existentes **migram** | §13, D18, D19, trilha P do plano |

---

## 1. Problema

O usuário quer que modelos pequenos (e a IA em geral) componham vídeos escolhendo efeitos sem ler o monólito, e que o sistema perceba quando o falante fala de algo que pede um efeito (B-roll, sfx, zoom, interlúdio). Hoje os efeitos estão em **sete lugares**, cada um com contrato e formato de descrição próprios, e ordem e tempo são regras implícitas.

### 1.1 Inventário real

| Família | Onde mora | Como é referenciado | Descrição para LLM? | Evidência |
|---|---|---|---|---|
| Layout 9:16 (standard, split, split-video, split-cards, split-stage) | `edit/graph.py` `_split_top`, `_split_layout`, `_split_video_layout`, `_split_cards_layout`, ramo `else` de `build` | `recipe.layout.type` (if/elif, l.297-316) | Não | [V] `graph.py:103-173, 297-316` |
| Zoom de abertura (zoom-out que assenta) | termo `Z` **dentro** do `scale` do layout | `recipe.zoom.{amount,duration}` | Não | [V] `graph.py:119, 284, 315` |
| Enquadramento (câmeras, face tracking) | `camera_exprs`, `_step_tree`, `track_expr` | `clip.cameras`, `recipe.tracking` | Não | [V] `graph.py:23-100, 285-287` |
| B-roll em tela cheia + entrada suave | `_broll_layer` | `recipe.broll.*`, `clip.broll[]` | Não | [V] `graph.py:176-204` |
| Swoosh do B-roll | `render.resolve_extras` | `recipe.broll.{swoosh,swoosh_lead_s,swoosh_volume}` | Não | [V] `render.py:559-566` |
| Marca d'água, pops, barra, legenda/hook/cartões (ASS), velocidade | blocos inline em `build` | `recipe.watermark/pop/progress_bar/captions/speed` | Só presets (`descricao`) | [V] `graph.py:332-371`, `edit/presets/*.json` |
| Cadeia de áudio (fade de borda, concat, `atempo`, sfx `amix`, trilha com `sidechaincompress`, loudnorm) | `_seg_audio_line`, `_audio_tail`, `_loudnorm_filter` | `recipe.audio/sfx/music`, `clip.sfx/music` | Não | [V] `graph.py:207-251` |
| Sons sintetizados (10) | `edit/sfx_bus.py` `LIB`/`DB` | nome em string nos `visual_plan` e `cues` do motion | Não | [V] `sfx_bus.py:14-26` |
| Interlúdios/cartões de motion (HyperFrames) | `motion/catalog/<tipo>.py` + `motion/catalog_ai/*.json` | `clip.interludes.items[].type = "<tipo>@1"` | **Sim** (`META.descricao`, `dur_s`, `params`) | [V] `motion/interludes.py:28-42`; `interlude_designer.py:40-50` |
| Nível avançado (papel-meio-tom) | `edit/advanced.py` + `motion/elements.py` | `clip.visual_plan` | Vocabulário em prosa no prompt | [V] `visual_planner_v1.md` |
| Título UEFN | `edit/title_overlay.py` | `recipe.overlay.engine = "hyperframes-title"` | Não | [V] |
| Gatilhos de B-roll | `edit/broll_lexico.json` + `edit/broll_slots.py` | só pelo pré-voo (`edit/helpers.py:58-61`) | Parcial | [V] |
| Pop de pessoa na 1ª menção | `edit/people.py` | `recipe.pop.auto_people` | Não | [V] |
| Sons com boa descrição | `.claude/skills/media-use/audio/assets/sfx/manifest.json` (19 sons, licença Pixabay em `CREDITS.md`) | nenhum código do `app/` lê | Sim | [V] |
| Adaptadores paralelos | `edit/adapters/remocn/` (9), `edit/adapters/ffmpeg_skill.py` | nenhum caminho de produção (só `tests/parity_test_ffmpeg_skill.py`) | Não | [V] grep |

Assets hoje [V]:
- **Por clipe:** `clippia download-asset` grava em `cortes/C##/assets/<slug>-<id>-<t0>s.<ext>`, com sidecar `video-meta/1` e folha de quadros em `cortes/C##/assets/_manifest/` (`factories/download/asset.py:1, 39-48`; `settings/naming.yaml` → `clipes.assets`, `clipes.manifesto`). O render resolve nome simples como `<clipe>/assets/<nome>` (`render.resolve_broll_file`, l.530-535).
- **Biblioteca global:** `content/assets/{musicas,sons,gifs,imagens}/` com `manifesto.json` por sha1 e proveniência (`factories/assets/manifest.py:1-12`; `ARCHITECTURE.md:430-452`). `ASSETS_ROOT` é fixo no código (`core/paths.py`, testado em `test_arquitetura.py:98`), **não** está em `settings/paths.yaml`, e o `sfx_bus.synth_library` **escreve** em `content/assets/sons/sintetizados/`, embora o `AGENTS.md` trate `content/` como legado somente leitura (o `ARCHITECTURE.md:569` abre exceção para `assets/`).

### 1.2 Defeitos que motivam a mudança

| # | Defeito | Evidência |
|---|---|---|
| P1 | **Três bases de tempo misturadas por efeito**: B-roll e pops multiplicam `start*speed`, o zoom usa `duration*speed`, sfx e trilha ficam em tempo final, câmeras em tempo de origem. | [V] `graph.py:119, 134, 159, 184, 351`; `timeline.py` |
| P2 | **Ordem implícita**, e a ordem de alocação das entradas `-i` ≠ a de encadeamento (a marca é alocada antes das fotos e encadeada depois do overlay). | [V] `graph.py:291-375` |
| P3 | **Um efeito não é uma unidade**: o "B-roll suave" está em `_broll_layer`, `resolve_extras` e no pré-voo; o zoom é termo dentro do `scale`. | [V] |
| P4 | **Falhas silenciosas**: (a) `build_bus` faz `continue` em som desconhecido; (b) `render.py:692` gera o overlay HyperFrames e `:704` o **sobrescreve** com os interlúdios; (c) a falha do overlay de título vira aviso por `except Exception` (`render.py:700-702`). | [V] `sfx_bus.py:53-54`; `render.py:690-707` |
| P5 | **Dado de campanha em código e em receita genérica.** `broll_lexico.json` (boxe) é global em `edit/`; `broll_slots.candidates` usa `guest="David Benavidez"` e `" boxing"` fixos, e o pré-voo chama sem parâmetros (`helpers.py:59`). A raiz genérica `podcasts/simple` carrega `post.base_tags: ["fortnitecreative"]` (**defeito confirmado pelo usuário**: herança de campanha antiga). `gaming/split-uefn` e `split-uefn-emiru` também têm `fortnitecreative,uefn`, mas são receitas da campanha Emiru/Fortnite e não declaram isso. | [V] `broll_slots.py:77,106`; `recipes/podcasts/simple/recipe.json:88-91`; varredura das 13 receitas |
| P6 | **Catálogo motion mutável em tempo de execução** (`MI.CATALOG[nm] = _stub(n)` / `pop`). | [V] `interlude_designer.py:264-265, 334, 644` |
| P7 | **Sem descrição semântica**: quem escolhe efeito é o léxico de boxe, a prosa do prompt ou o humano. | [V] |
| P8 | **Rede de proteção com buracos**: a fixture do golden tem 1 B-roll e nenhuma combinação difícil, e `podcasts/simple/plus-hook-first` (não versionada) não tem golden, embora o teste exija o arquivo. | [V] `test_render_snapshots.py:21-43, 60`; `Test-Path = False` |
| P9 | **Duas convenções de âncora**: IDs de unidade (momentos) e frase literal `say` (interlúdios, cartões, `visual_plan`). | [V] `ARCHITECTURE.md:167`; `interlude_planner_v1.md:23` |
| P10 | **Assets presos ao clipe**: o mesmo B-roll usado em dois clipes do mesmo episódio é baixado e revisado duas vezes (folha de quadros + sidecar), e a revisão de logo/IA não é reaproveitada. Não há id estável: o clipe aponta para um nome de arquivo. | [V] `download/asset.py:39, 92-100` (`já existe ... não sobrescrevo` só dentro do mesmo C##) |
| P12 | **A pasta do clipe é ilegível e acumula versões.** `cortes/C01/_fontes/` do `david-benavidez` tem 120+ arquivos (`clip-a..n.json`, `simple-plus-a..n.{ass,clip.json,filter.txt,filter.final.txt,loudnorm*.json,recipe.json,track.json,logo.png}`, mais saídas sem letra como `simple-plus.*` e `standard-interludes.*`); `C02/` tem 8 MP4 na raiz. O nome `C01` não diz o assunto. A letra de versão é calculada **por receita** (`swarm/make.py::next_letter` olha `<stem>-*.mp4`), mas `render.py:726` grava `clip-<v>.json` **por clipe**: a mesma letra em duas receitas sobrescreve o `clip-<v>.json`. JSONs com **caminho absoluto**: 69 de 126 no `david-benavidez`, 207 de 345 no `Emiru/Fortnite` (chaves `file` ×80, `fonte` ×21, `overlay` ×1 no `david-benavidez`). Caminhos montados à mão com `c.cortes / cid` em ~12 módulos e validação `re.fullmatch(r"C\d+")` em 4. | [V] listagem de `C:\Users\mathe\Videos\Cortes\...\cortes\C01`, `C02`; `make.py:327-335`; `render.py:726-727`; varredura de JSON; grep |
| P11 | **Não há registro de aprovação de clipe.** O julgamento cego rotula **momentos** (notas 0/1/2 em `.clippia/avaliacao/rotulos.jsonl`), o `tracking.md` registra **postagens** e o `clip-audit` registra **erros**. Nada diz "este MP4 foi aprovado/rejeitado e por quê", e sem isso não existe "ouro" para avaliar os gatilhos. | [V] `eval/blind.py:1-5, 67`; `campaign/models.py` (`PlatformPost.status`); `core/paths.py:170, 224` |

---

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | Todo efeito é uma pasta com contrato, descoberta por registro imutável; efeito novo não edita `graph.py` | `clippia effects validate --all` sem ERRO; G8.3 |
| O2 | Ordem e tempo saem do contrato (mapa de slots); o efeito recebe tempos já convertidos | GG5; golden a 1,15x |
| O3 | Migração byte-idêntica | `test_render_snapshots` + fixtures de estresse |
| O4 | Descrição semântica obrigatória para efeito escolhível pela IA | G6.2 |
| O5 | A IA escolhe efeito pelo assunto da fala, com âncora por ID | G9, G10 |
| O6 | Descoberta barata para modelo pequeno | índice ≤ 6.000 caracteres |
| O7 | Composição explícita (macros) | G7 |
| O8 | Nenhuma falha silenciosa no caminho de efeitos | G4.4, G7.5 |
| O9 | **Nenhum dado de campanha em código, efeito ou receita genérica**: gatilhos por campanha; receita genérica sem tags/marcas | G0.6, G9.1 |
| O10 | **Assets por episódio, com id de manifesto, sem duplicata por clipe** | GP |
| O11 | **Aprovação de clipe registrada pelo usuário**, presa ao sha1 da saída, alimentando o conjunto de avaliação | GR |
| O12 | **Pasta de clipe legível**: `001 Título/` com só o que importa na raiz e uma pasta autocontida por versão; clipes existentes migrados sem perder nada, com reversão | GP |

## 3. Não-objetivos (YAGNI explícito)

- **Motor novo, Remotion ou timeline em frames** (rejeitados com medição: `render-declarativo-camadas-prd.md` §2.2).
- **Backend remocn agora** (sem chamador de produção). O contrato permite vários `backends`, mas só `ffmpeg`, `ass` e `hyperframes` são implementados.
- **Plugins por entry points; DSL declarativa genérica de filtros** (§6).
- **Base de tempo única; cadeia de áudio reordenável.**
- **IA gerando efeito ffmpeg (código).** A IA escolhe efeito e parâmetros. Tipos HyperFrames novos escritos por IA continuam permitidos como dado lintado (`interlude-template/1`). **Decisão do usuário:** template de animação escrito por IA **não** é "conteúdo gerado por IA" (a regra proíbe vídeo, imagem e voz gerados), mas é código e passa pelo lint, pela prova visual e pela revisão como qualquer outro.
- **Juntar o overlay do `advanced`/título com interlúdios numa só página HyperFrames** (D14).
- **Postar automaticamente; a IA aprovar clipe.** A aprovação é só do usuário (§12).
- **Biblioteca de assets na nuvem (S3).** O layout por episódio (§11) não impede o S3 futuro do `ARCHITECTURE.md:452`.

---

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| **Modelo pequeno `:free`** escolhendo efeitos | Índice curto, enum fechado, roteiro com IDs de unidade, detalhe só do escolhido, erro corrigível | Ver código, devolver segundos, inventar efeito/parâmetro, usar léxico de outra campanha |
| **Agente executor (Sonnet)** | Uma pasta, um contrato, golden do efeito, documentação do slot | Editar `graph.py` para adicionar efeito |
| **Usuário editor** | `clippia effects list/show`, macro com nome humano, pré-voo dizendo qual efeito falhou, aprovar/rejeitar o clipe com motivo em um comando, aprovar os gatilhos da campanha | Depurar filtro ffmpeg |
| **Revisor (Opus, só leitura)** | Golden por efeito/receita, log de decisões, gates objetivos | — |

---

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | Registro `effects.core.registry` descobre `app/factories/effects/lib/**/effect.json`, valida contra `effect/1`, expõe mapa **imutável** `id@major -> Effect`; sobreposições de sessão em `Registry.overlay(...)` (corrige P6). |
| RF2 | Mapa central `effects/core/slots.json`: `id`, `track`, `chain_rank`, `input_rank`, `domain` (origem\|pre\|final), `cardinality`, `aggregator`, `owner`. |
| RF3 | Build puro `build(params, ctx) -> FxOut`, sem I/O, rede ou relógio; tempos já convertidos para o domínio do slot. |
| RF4 | Cinco `kind`: `filter`, `layer`, `modifier`, `event`, `macro`. |
| RF5 | Adaptador de legado `effects.legacy.lower(recipe, clip)`: receitas e `clip.json` existentes continuam válidos sem reescrita. |
| RF6 | Bloco opcional `effects[]` em `recipe/1` e `clip/1`: `{id, use: "<efeito>@<major>", anchor?, params?, porque?, origem?}`. |
| RF7 | Validação em 7 etapas, antes do render, com códigos `fx_*` no pré-voo (§8.5). |
| RF8 | Factory `effects`: `clippia effects list|show|validate|index|explain-order|eval`. |
| RF9 | Índice para LLM em dois níveis (compacto gerado + `show --llm`). |
| RF10 | Camada de intenção (§9): detectores determinísticos -> candidatos -> LLM `:free` escolhe -> snap -> validação -> pré-voo -> OK do usuário. |
| RF11 | **Gatilhos por campanha** (§10): o efeito declara só o **tipo** de detector; o dado (léxico, sujeito, sufixo de busca, quem conta como pessoa) mora em `<campanha>/documentos/gatilhos.yaml`. Sem esse arquivo, **nenhum efeito semântico dispara** e não há fallback. |
| RF12 | Trava de versão `effects_lock` no `clip.json` (id@major, minor, sha1 de `effect.json`+`build.py`). |
| RF13 | Banco de sons por id de manifesto: sintetizados de `sfx_bus.LIB` + arquivos da biblioteca (inclusive os 19 do media-use, importados com manifesto). `audio.sfx.cue@1` só aceita id conhecido (D13). |
| RF14 | **Assets por episódio** (§11): `<campanha>/assets/<episódio>/{broll,fotos,sons}/` com `_manifest/`; referência por id (`asset:<sha1[:12]>`); resolução episódio -> outros episódios da mesma campanha -> biblioteca global; nada duplicado por C##. |
| RF15 | **Receita genérica não carrega dado de campanha**: receita sem `campanha` declarada não pode ter `post.base_tags` nem string que bata com aliases de `settings/campaigns.yaml` ou marcas de `docs/planejamento/03_estilo/marcas_bloqueadas.json`. Receita de uma campanha declara `"campanha": "<alias>"` e só vale para ela. |
| RF16 | **Registro de aprovação** (§12): `clippia clip-review` (só o usuário roda) grava `clip-review/1` em `_fontes/<versão>/review.json` (layout novo, §13), preso ao sha1 do MP4 e do `clip.json`, com estado, motivo e rótulos por efeito; o índice da campanha é derivado. |
| RF17 | **Layout de clipe** (§13): `cortes/<NNN> <Título>/` com `<receita>.mp4`, `<receita>.md`, `post.md` na raiz e `_fontes/<versão>/` autocontida com nomes curtos fixos; porta única de caminhos (`core.cliplayout`), parser de id que aceita `C01`, `1`, `001` e o nome da pasta; leitor tolerante aos dois layouts até a fase P5. |
| RF18 | **Migração de clipes existentes** (§13.6): `clippia cortes-migrate` com dry-run obrigatório, aplicação só com confirmação explícita do usuário, diário com mapa inverso, verificação por sha1, nada apagado, órfãos em `_fontes/_nao-classificados/`. |

### 5.2 Não funcionais

| ID | Requisito |
|---|---|
| RNF1 | Sem dependência nova (`core/jsonschema_lite.py`). |
| RNF2 | `effects` importa só `core`; `edit` e `motion` importam `effects`; a ponte com o motion é por nome de tipo (`motion_type`). |
| RNF3 | O refatoramento não acrescenta filtro ao grafo; efeito novo declara `cost` e o `explain-order` soma (CPU de 4 núcleos, sem GPU). |
| RNF4 | Expressões por janela em árvore balanceada acima de 40 janelas (`effects/core/expr.py`). |
| RNF5 | Determinismo, com formatação numérica idêntica à atual por campo. |
| RNF6 | Escrita atômica; nada em `bruto/`; `.clippia/` só pelo sistema; `documentos/` só por comando explícito do usuário (como `campaign init` já faz com `tracking.md`). |
| RNF7 | Caminhos travados em `settings/*.yaml`. A pasta de assets por episódio entra como chave nova (`pastas.assets` em `paths.yaml`, `assets.*` em `naming.yaml`); nenhuma flag de CLI muda diretório. |

---

## 6. Arquiteturas candidatas e escolha

| Critério (peso) | A. Pasta: `effect.json` + `build.py` puro | B. DSL JSON de filtros | C. Plugins por entry points | D. Status quo + docs |
|---|---|---|---|---|
| Golden byte-idêntico (5) | **Sim** | Difícil (`eval=frame`, árvores `if`, formatos por campo) | Sim | Sim |
| Efeitos de expressão (4) | **Sim** (`modifier`) | Fraco (string concatenada) | Sim | — |
| Descrição para LLM (5) | **Sim** (dado) | Sim | Metadado em código | Não |
| Custo para modelo pequeno implementar (4) | Baixo | Médio | Alto | Alto |
| Autoria por IA (2) | Só HyperFrames via `template.json` | Alta e perigosa | Não | Não |
| Infra nova (3) | Nenhuma | Interpretador | Empacotamento | Nenhuma |
| Encaixe no existente (4) | **Alto** (generaliza o `CATALOG` do motion) | Baixo | Baixo | — |

**Escolha: A.** Concessão de B: efeito HyperFrames pode ser só dado (`template.json` no formato `interlude-template/1`, lintado). Efeito ffmpeg é sempre código revisado.

---

## 7. Arquitetura escolhida

### 7.1 Layout de pastas

```
app/factories/effects/                 # factory nova (factory.json + cli.py); importa só core/
  factory.json  cli.py
  core/
    contract.py  effect-1.schema.json  slots.json  slots.py  registry.py
    timebase.py  expr.py  compose.py  validate.py  triggers.py  index.py  legacy.py
  index.compact.txt                    # GERADO por `effects index`
  lib/
    audio/loudness/loudnorm/  audio/edge/segment-fade/  audio/sfx/cue/  audio/music/bed-ducked/  audio/music/duck-window/
    video/layout/{standard,split,split-video,split-cards}/  video/framing/{camera-windows,face-track}/
    video/zoom/{intro-settle,punch-in}/  video/broll/fullscreen/  video/transition/{slide-in,settle,fade-out}/
    video/overlay/{watermark,pop-slide,progress-bar}/
    text/ass/render/  text/captions/word-highlight/  text/hook/two-line/  text/cards/lower-ass/
    motion/<tipo>/effect.json          # um por tipo do motion/catalog (backend hyperframes -> motion_type)
    macro/{broll-smooth,punch-hit,interlude-ducked}/
app/tests/
  test_effects_registry.py  test_effects_golden.py  test_effects_compose.py  test_effects_intent_eval.py
  test_recipes_sem_campanha.py  test_assets_episodio.py  test_clip_review.py
  golden/effects/<id>.filter.txt
```

Não há léxico, sujeito de busca nem lista de convidados em `app/`: isso mora na campanha (§10). O `effects/sounds.json` da revisão 1 **saiu**: sons são assets com manifesto (§11) e o banco de sons é uma **visão** do manifesto, não um arquivo próprio.

A pasta organiza e o contrato desacopla. ID: `<domínio>.<família>.<nome>`, versão maior no uso (`audio.loudness.loudnorm@1`). Quebra = pasta irmã `loudnorm@2/`.

### 7.2 Mapa de slots (`effects/core/slots.json`)

```json
{
  "schema": "slots/1",
  "video": [
    {"id": "V00.source",    "chain_rank": 0,  "input_rank": 0, "domain": "origem", "cardinality": [1, 1], "owner": "engine", "nota": "trechos -ss/-t, setpts, concat"},
    {"id": "V10.layout",    "chain_rank": 10, "input_rank": 2, "domain": "pre",    "cardinality": [1, 1], "hosts": ["framing", "zoom"], "nota": "fotos/vídeos do split alocam aqui"},
    {"id": "V20.broll",     "chain_rank": 20, "input_rank": 3, "domain": "pre",    "cardinality": [0, 99], "temporal_overlap": "erro", "hosts": ["transition"], "requires_layout": ["standard"]},
    {"id": "V30.overlay",   "chain_rank": 30, "input_rank": 4, "domain": "final",  "cardinality": [0, 1], "aggregator": "hyperframes_page", "nota": "UM webm; uma única fonte de overlay por clipe (D14). `fonte_unica` em V30 NÃO vale contra `motion.*` (mesmo agregador hyperframes_page, uma página só); D14 cobre apenas overlay.engine vs interlúdio (bloco ou macro)"},
    {"id": "V40.watermark", "chain_rank": 40, "input_rank": 1, "domain": "pre",    "cardinality": [0, 1], "policy": "obrigatorio_se_campanha_exige"},
    {"id": "V50.pops",      "chain_rank": 50, "input_rank": 5, "domain": "pre",    "cardinality": [0, 99]},
    {"id": "V60.progress",  "chain_rank": 60, "input_rank": null, "domain": "pre",  "cardinality": [0, 1]},
    {"id": "V70.text",      "chain_rank": 70, "input_rank": null, "domain": "final", "cardinality": [1, 1], "aggregator": "ass_document"},
    {"id": "V90.speed",     "chain_rank": 90, "input_rank": null, "domain": "pre",  "cardinality": [1, 1], "owner": "engine", "nota": "setpts=PTS/speed depois do maior chain_rank"}
  ],
  "audio": [
    {"id": "A00.edge",      "chain_rank": 0,  "input_rank": 0, "domain": "origem", "cardinality": [1, 1], "nota": "afade por trecho"},
    {"id": "A10.concat",    "chain_rank": 10, "input_rank": null, "domain": "pre", "cardinality": [1, 1], "owner": "engine"},
    {"id": "A20.speed",     "chain_rank": 20, "input_rank": null, "domain": "pre", "cardinality": [1, 1], "owner": "engine", "nota": "atempo; só se speed != 1"},
    {"id": "A30.sfx",       "chain_rank": 30, "input_rank": 6, "domain": "final", "cardinality": [0, 99], "aggregator": "amix_por_arquivo_ou_bus"},
    {"id": "A40.music",     "chain_rank": 40, "input_rank": 7, "domain": "final", "cardinality": [0, 1], "nota": "sidechain sobre voz+sfx"},
    {"id": "A90.loudness",  "chain_rank": 90, "input_rank": null, "domain": "final", "cardinality": [0, 1], "terminal": true}
  ]
}
```

Notas [V]: a marca é alocada antes das fotos e encadeada depois do overlay (`graph.py:306, 318, 332-342`); o domínio de `V30` é `final`, e a conversão `fps=30/speed` + `setpts=(PTS-STARTPTS)*speed` (`graph.py:327-331`) é do **slot**. [H] `V70.text` em domínio final: conferir `captions.build_ass` (o golden protege).

### 7.3 Contrato do efeito (`effect/1`)

| Campo | Obrigatório | Conteúdo |
|---|---|---|
| `schema`, `id`, `version {major,minor}`, `status` (`stable`\|`lab`\|`deprecated`), `kind` | sim | — |
| `slot` | sim (exceto macro) | id em `slots.json` |
| `host` | se modifier | família hospedeira e ponto de injeção (`scale_factor`, `cx`, `chain_suffix`, `overlay_x`) |
| `backends` | sim (exceto macro) | `ffmpeg` \| `ass` \| `hyperframes` (`motion_type` ou `template`) |
| `params` | sim | JSON Schema com `x-tempo` (`origem`\|`pre`\|`final`\|`asset`) e `x-screen-text: true`; parâmetro de arquivo é **`x-asset`** (id de manifesto, §11), nunca caminho |
| `anchor` | se a IA posiciona | `{type, lead_s, align, dur_s?}` |
| `cardinality`, `requires`, `conflicts`, `temporal` | não | regras de composição (o mais severo vence) |
| `inputs` | se usa asset | `[{"param", "media", "manifest": "obrigatorio", "ia_gerado": false}]` |
| `cost` | sim | `{render, eval_frame, extra_overlays, notes}` |
| `compliance` | sim | `{screen_text_lang: "en", brand_check, campaign_scoped}` |
| `semantics` | se `ai_selectable` | §9.2; `triggers.detectors` só com **tipos** de detector, nunca dado de campanha |
| `ai_selectable` | sim | `false` para infraestrutura |
| `legacy` | na migração | caminho no `recipe/1`/`clip/1` |
| `proof` | sim | fixture do golden do efeito |

```python
# app/factories/effects/core/contract.py
@dataclass(frozen=True)
class EffectContext:
    canvas: Canvas                 # w, h, fps, source_w, source_h
    tl: TimelineLike               # segments, offsets, speed, pre_dur, final_dur
    domain: str                    # domínio do slot; params x-tempo já convertidos
    label: Callable[[str], str]    # alocador estável de rótulos
    inputs: InputHandles           # índices -i pré-alocados por input_rank
    upstream: str                  # rótulo de entrada ("[bg]", "[ca]")
    host_exprs: dict[str, str]     # para modifiers
    fmt: Fmt                       # formatador legado por campo
    assets: AssetView              # id -> caminho resolvido + sha1 (só leitura; resolvido antes do build)

@dataclass
class FxOut:
    filters: list[str]; inputs: list[list[str]]; out: str
    exprs: dict[str, str]; events: list[dict]; findings: list[dict]

def build(params: dict, ctx: EffectContext) -> FxOut: ...
```

### 7.4 Exemplos completos de `effect.json`

**`lib/audio/loudness/loudnorm/effect.json`**

```json
{
  "schema": "effect/1",
  "id": "audio.loudness.loudnorm",
  "version": {"major": 1, "minor": 0},
  "status": "stable",
  "kind": "filter",
  "slot": "A90.loudness",
  "backends": {"ffmpeg": {"entry": "build.py:build"}},
  "params": {
    "type": "object",
    "additionalProperties": false,
    "required": ["I", "TP", "LRA"],
    "properties": {
      "I": {"type": "number", "minimum": -24, "maximum": -9, "default": -14, "description": "LUFS integrado alvo"},
      "TP": {"type": "number", "minimum": -3, "maximum": 0, "default": -1.5, "description": "true peak máximo (dBTP)"},
      "LRA": {"type": "number", "minimum": 1, "maximum": 20, "default": 11},
      "mode": {"type": "string", "enum": ["one_pass", "analyze", "linear"], "default": "one_pass", "x-set-by": "engine"}
    }
  },
  "cardinality": {"min": 0, "max": 1},
  "requires": [],
  "conflicts": [],
  "cost": {"render": "low", "eval_frame": false, "extra_overlays": 0, "notes": "2 passadas custam ~1,2 s de análise (medido no C01)"},
  "compliance": {"screen_text_lang": "en", "brand_check": false, "campaign_scoped": false},
  "ai_selectable": false,
  "semantics": {"intent": "Normalizar o volume de entrega para -14 LUFS, com pico limitado.", "llm_summary": "infraestrutura: volume de entrega", "use_when": ["toda receita de entrega"], "avoid_when": ["nunca desligar numa receita de entrega"]},
  "legacy": {"recipe_path": "audio.loudnorm"},
  "proof": {"params": {"I": -14, "TP": -1.5, "LRA": 11}, "timeline": {"segments": [[10.0, 14.0], [20.0, 26.0]], "speed": 1.15}}
}
```

**`lib/video/zoom/intro-settle/effect.json`** (modifier)

```json
{
  "schema": "effect/1",
  "id": "video.zoom.intro-settle",
  "version": {"major": 1, "minor": 0},
  "status": "stable",
  "kind": "modifier",
  "slot": "V10.layout",
  "host": {"family": "video.layout", "inject": "scale_factor"},
  "backends": {"ffmpeg": {"entry": "build.py:build"}},
  "params": {
    "type": "object",
    "additionalProperties": false,
    "required": ["amount", "duration_s"],
    "properties": {
      "amount": {"type": "number", "minimum": 0, "maximum": 0.5, "default": 0.1},
      "duration_s": {"type": "number", "minimum": 0, "maximum": 5, "default": 1.5, "x-tempo": "final"},
      "curve": {"type": "integer", "enum": [2], "default": 2}
    }
  },
  "cardinality": {"min": 0, "max": 1},
  "requires": [{"recipe_layout": ["standard", "split", "split-video", "split-cards", "split-stage"], "nivel": "ERRO"}],
  "conflicts": [],
  "cost": {"render": "medium", "eval_frame": true, "extra_overlays": 0, "notes": "no split, amount>0 tira a otimização de recorte na fonte"},
  "compliance": {"screen_text_lang": "en", "brand_check": false, "campaign_scoped": false},
  "ai_selectable": false,
  "semantics": {"intent": "Abrir o clipe com um leve zoom-out que assenta.", "llm_summary": "estilo da receita: zoom-out de abertura", "use_when": ["receita com abertura dinâmica"], "avoid_when": ["fonte vertical já apertada no rosto"]},
  "legacy": {"recipe_path": "zoom", "map": {"amount": "amount", "duration_s": "duration"}},
  "proof": {"params": {"amount": 0.1, "duration_s": 1.5}, "timeline": {"segments": [[10.0, 14.0], [20.0, 26.0]], "speed": 1.15}}
}
```

**`lib/video/broll/fullscreen/effect.json`** (layer escolhível; asset por id; gatilho só por tipo)

```json
{
  "schema": "effect/1",
  "id": "video.broll.fullscreen",
  "version": {"major": 1, "minor": 0},
  "status": "stable",
  "kind": "layer",
  "slot": "V20.broll",
  "host": {"family": "video.broll.fullscreen", "accepts": ["video.transition"]},
  "backends": {"ffmpeg": {"entry": "build.py:build"}},
  "params": {
    "type": "object",
    "additionalProperties": false,
    "required": ["asset", "start", "end"],
    "properties": {
      "asset": {"type": "string", "x-asset": {"media": "video", "tipo": "broll"}, "description": "asset:<sha1[:12]> do manifesto do episódio; nome legado aceito pelo adaptador"},
      "src_start": {"type": "number", "minimum": 0, "default": 0, "x-tempo": "asset"},
      "start": {"type": "number", "minimum": 0, "x-tempo": "final", "x-set-by": "anchor"},
      "end": {"type": "number", "minimum": 0, "x-tempo": "final", "x-set-by": "anchor"}
    }
  },
  "anchor": {"type": "word", "lead_s": 0.2, "align": "start", "dur_s": [1.2, 2.0]},
  "cardinality": {"min": 0, "max": 12},
  "requires": [{"recipe_layout": ["standard"], "nivel": "ERRO", "codigo": "broll_receita_sem_suporte"}],
  "conflicts": [{"id": "video.zoom.punch-in", "regra": "sobreposicao_temporal", "nivel": "AVISO"}],
  "temporal": {"min_gap_s": 4.0, "max_dur_s": 2.0, "guards": ["hook", "seam", "tail"], "overlap_with": {"video.broll.fullscreen": "erro"}},
  "inputs": [{"param": "asset", "media": "video", "manifest": "obrigatorio", "ia_gerado": false}],
  "cost": {"render": "medium", "eval_frame": false, "extra_overlays": 1, "notes": "1 decodificação extra por B-roll"},
  "compliance": {"screen_text_lang": "en", "brand_check": false, "campaign_scoped": false},
  "ai_selectable": true,
  "semantics": {
    "intent": "Mostrar em tela cheia, por 1,2 a 2 s, a coisa concreta ou a pessoa que o falante acabou de nomear, sem cortar o áudio.",
    "llm_summary": "B-roll tela cheia 1.2-2s na coisa/pessoa concreta nomeada",
    "use_when": ["o falante nomeia um objeto, lugar ou evento filmável", "primeira menção de uma pessoa famosa que não está no quadro", "mais de 12 s sem troca visual e há palavra concreta"],
    "avoid_when": ["no gancho, na última 1 s ou a menos de 0,35 s de uma emenda", "palavra abstrata (respeito, legado, mentalidade)", "o momento é a reação no rosto do falante", "imagem negativa do convidado"],
    "triggers": {"detectors": ["lexicon:broll_eventos", "person_first_mention", "proper_noun_sequence"], "speech_patterns": ["relato de evento concreto", "nome próprio de lugar"]},
    "typical_dur_s": [1.2, 2.0],
    "density": {"min_gap_s": 4.0, "max_per_min": 8, "coverage_gap_max_s": 15.0},
    "examples": [
      {"fala": "I sleep in a hyperbaric chamber every night", "ancora": "hyperbaric", "decisao": "usar", "porque": "objeto concreto e incomum"},
      {"fala": "when I fought Tyson in 98", "ancora": "Tyson", "decisao": "usar", "porque": "primeira menção de pessoa famosa"}
    ],
    "counter_examples": [
      {"fala": "it's all about respect, man", "decisao": "não usar", "porque": "abstrato"},
      {"fala": "and that's when I started crying", "decisao": "não usar", "porque": "a emoção está no rosto"}
    ],
    "risks": ["logo de terceiros no quadro", "B-roll genérico demais", "cobrir a punchline"]
  },
  "legacy": {"recipe_path": "broll", "clip_path": "broll", "map": {"asset": "file"}},
  "proof": {"params": {"asset": "asset:000000000001", "src_start": 5.0, "start": 2.0, "end": 4.0}, "timeline": {"segments": [[10.0, 14.0], [20.0, 26.0]], "speed": 1.15}}
}
```

Os exemplos de fala servem para o modelo entender o **padrão**. Eles não são léxico, e `lexicon:broll_eventos` só diz "use a lista `broll_eventos` do `gatilhos.yaml` da campanha".

**`lib/audio/sfx/cue/effect.json`** (event)

```json
{
  "schema": "effect/1",
  "id": "audio.sfx.cue",
  "version": {"major": 1, "minor": 0},
  "status": "stable",
  "kind": "event",
  "slot": "A30.sfx",
  "backends": {"ffmpeg": {"entry": "build.py:build"}},
  "params": {
    "type": "object",
    "additionalProperties": false,
    "required": ["sound"],
    "properties": {
      "sound": {"type": "string", "x-asset": {"media": "audio", "tipo": "som"}, "description": "id de som (sintetizado ou asset:<sha1[:12]>); desconhecido = fx_som_desconhecido (D13)"},
      "at": {"type": "number", "minimum": 0, "x-tempo": "final", "x-set-by": "anchor"},
      "gain_db": {"type": "number", "minimum": -30, "maximum": 6, "default": 0},
      "skip_s": {"type": "number", "minimum": 0, "default": 0, "x-tempo": "asset"}
    }
  },
  "anchor": {"type": "word", "lead_s": 0.03, "align": "start"},
  "cardinality": {"min": 0, "max": 40},
  "temporal": {"min_gap_s": 0.25, "guards": []},
  "inputs": [{"param": "sound", "media": "audio", "manifest": "obrigatorio", "ia_gerado": false}],
  "cost": {"render": "low", "eval_frame": false, "extra_overlays": 0, "notes": "arquivo = 1 amix; sintetizado = bus único"},
  "compliance": {"screen_text_lang": "en", "brand_check": false, "campaign_scoped": false},
  "ai_selectable": true,
  "semantics": {
    "intent": "Pontuar com um som curto um evento visual ou uma palavra de impacto.",
    "llm_summary": "som curto (whoosh, thud, pop) colado num evento ou palavra",
    "use_when": ["entrada de elemento na tela", "palavra de impacto já reforçada visualmente"],
    "avoid_when": ["por cima de fala importante sem evento visual", "mais de um som por segundo"],
    "triggers": {"detectors": ["visual_event", "emphasis_word"]},
    "typical_dur_s": [0.05, 0.6],
    "density": {"min_gap_s": 0.25, "max_per_min": 30},
    "examples": [{"fala": "and BOOM, he's down", "ancora": "BOOM", "decisao": "usar thud", "porque": "impacto com punch-in"}, {"fala": "the doors open and we walk out", "ancora": "open", "decisao": "usar whoosh", "porque": "entrada de B-roll"}],
    "counter_examples": [{"fala": "I think that matters", "decisao": "não usar", "porque": "nada acontece na tela"}],
    "risks": ["mascarar a palavra seguinte", "repetição cansa"]
  },
  "legacy": {"recipe_path": "sfx", "clip_path": "sfx"},
  "proof": {"params": {"sound": "thud", "at": 1.0, "gain_db": -4}, "timeline": {"segments": [[10.0, 14.0]], "speed": 1.0}}
}
```

**`lib/video/zoom/punch-in/effect.json`** (novo, LAB)

```json
{
  "schema": "effect/1",
  "id": "video.zoom.punch-in",
  "version": {"major": 1, "minor": 0},
  "status": "lab",
  "kind": "modifier",
  "slot": "V10.layout",
  "host": {"family": "video.layout", "inject": "scale_factor", "combine": "multiply"},
  "backends": {"ffmpeg": {"entry": "build.py:build"}},
  "params": {
    "type": "object",
    "additionalProperties": false,
    "required": ["at"],
    "properties": {
      "at": {"type": "number", "minimum": 0, "x-tempo": "final", "x-set-by": "anchor"},
      "amount": {"type": "number", "minimum": 0.04, "maximum": 0.25, "default": 0.12},
      "in_s": {"type": "number", "minimum": 0.03, "maximum": 0.3, "default": 0.08, "x-tempo": "final"},
      "hold_s": {"type": "number", "minimum": 0.2, "maximum": 3.0, "default": 1.2, "x-tempo": "final"},
      "out_s": {"type": "number", "minimum": 0, "maximum": 0.6, "default": 0.25, "x-tempo": "final"}
    }
  },
  "anchor": {"type": "word", "lead_s": 0.0, "align": "start"},
  "cardinality": {"min": 0, "max": 6},
  "requires": [{"recipe_layout": ["standard"], "nivel": "ERRO"}],
  "conflicts": [{"id": "video.broll.fullscreen", "regra": "sobreposicao_temporal", "nivel": "AVISO"}],
  "temporal": {"min_gap_s": 6.0, "max_per_min": 4, "guards": ["seam"], "overlap_with": {"video.zoom.punch-in": "erro"}},
  "cost": {"render": "none", "eval_frame": true, "extra_overlays": 0, "notes": "entra na mesma expressão de scale do layout standard"},
  "compliance": {"screen_text_lang": "en", "brand_check": false, "campaign_scoped": false},
  "ai_selectable": true,
  "semantics": {
    "intent": "Aproximar a câmera de repente na palavra de maior impacto para marcar a punchline.",
    "llm_summary": "zoom rápido no rosto na palavra de impacto (punchline, revelação)",
    "use_when": ["revelação ou número chocante dito em voz alta", "punchline de piada", "grito ou reação forte"],
    "avoid_when": ["fala calma explicativa", "menos de 6 s depois de outro punch-in", "B-roll na tela no mesmo instante"],
    "triggers": {"detectors": ["emphasis_word", "audio_peak", "number_shock"]},
    "typical_dur_s": [0.8, 2.0],
    "density": {"min_gap_s": 6.0, "max_per_min": 4},
    "examples": [{"fala": "he paid me eleven million dollars", "ancora": "eleven", "decisao": "usar", "porque": "número chocante"}, {"fala": "and she just said no. NO!", "ancora": "NO", "decisao": "usar", "porque": "grito"}],
    "counter_examples": [{"fala": "so the training starts at six", "decisao": "não usar", "porque": "informativo"}],
    "risks": ["perder o rosto se o tracking estiver na borda", "excesso cansa"]
  },
  "proof": {"params": {"at": 2.0, "amount": 0.12}, "timeline": {"segments": [[10.0, 14.0], [20.0, 26.0]], "speed": 1.15}}
}
```

`video.transition.slide-in`, `video.transition.settle`, `audio.music.duck-window` e `motion.*` seguem o mesmo formato. Os parâmetros de transição vêm de `_broll_layer` (`in_s`, `in_curve`, `blur_sigma`, `alpha_in_s`, `settle_scale`, `settle_s`).

---

## 8. Composição de efeitos

### 8.1 Modelo
- **Atômico** (`filter`/`layer`/`modifier`/`event`) ocupa um slot. **Macro** não tem slot nem build: `compose.expand` o transforma em atômicos antes da validação. A ordem vem do `chain_rank`, nunca da ordem dos filhos.
- **Herança**: só `"$param"`, `when` por igualdade e âncora relativa (`offset_s`). Sem aritmética nem condicionais.
- **Âncora única** do macro, herdada pelos filhos (com `offset_s` em domínio final).
- **Conflitos**: os dos filhos e os do macro (janela total); **o mais severo vence**.
- **Rastreabilidade**: `origin: {macro, instance}` em cada atômico expandido; o achado do pré-voo aponta o macro.
- **Profundidade** ≤ 2; ciclo = ERRO `fx_macro_ciclo`.

### 8.2 B-roll com entrada e saída suavizadas

```json
{
  "schema": "effect/1",
  "id": "macro.broll.smooth",
  "version": {"major": 1, "minor": 0},
  "status": "stable",
  "kind": "macro",
  "params": {
    "type": "object",
    "additionalProperties": false,
    "required": ["asset"],
    "properties": {
      "asset": {"type": "string", "x-asset": {"media": "video", "tipo": "broll"}},
      "src_start": {"type": "number", "minimum": 0, "default": 0, "x-tempo": "asset"},
      "dur_s": {"type": "number", "minimum": 1.2, "maximum": 2.0, "default": 2.0, "x-tempo": "final"},
      "entry": {"type": "string", "enum": ["slide", "cut"], "default": "slide"},
      "exit": {"type": "string", "enum": ["cut", "fade"], "default": "cut"},
      "whoosh": {"type": "boolean", "default": true},
      "whoosh_sound": {"type": "string", "x-asset": {"media": "audio", "tipo": "som"}, "default": "legacy:recipe.broll.swoosh"}
    }
  },
  "anchor": {"type": "word", "lead_s": 0.2, "align": "start"},
  "children": [
    {"use": "video.broll.fullscreen@1", "bind": {"asset": "$asset", "src_start": "$src_start"}, "at": {"anchor": "start", "offset_s": 0, "dur": "$dur_s"}},
    {"use": "video.transition.slide-in@1", "when": {"entry": "slide"}, "host": "video.broll.fullscreen", "params": {"in_s": 0.12, "curve": 3, "blur_sigma": 28, "alpha_in_s": 0.06}},
    {"use": "video.transition.settle@1", "when": {"entry": "slide"}, "host": "video.broll.fullscreen", "params": {"scale": 1.04, "settle_s": 0.4}},
    {"use": "video.transition.fade-out@1", "when": {"exit": "fade"}, "host": "video.broll.fullscreen", "params": {"out_s": 0.15}},
    {"use": "audio.sfx.cue@1", "when": {"whoosh": true}, "bind": {"sound": "$whoosh_sound"}, "params": {"volume_linear": 0.7}, "at": {"anchor": "start", "offset_s": -0.15}}
  ],
  "conflicts": [{"id": "macro.broll.smooth", "regra": "min_gap_s", "valor": 4.0, "nivel": "AVISO", "codigo": "broll_proximo"}],
  "cost": {"render": "medium", "eval_frame": true, "extra_overlays": 1, "notes": "blur só durante 60% do deslize"},
  "compliance": {"screen_text_lang": "en", "brand_check": false, "campaign_scoped": false},
  "ai_selectable": true,
  "semantics": {
    "intent": "B-roll com entrada deslizante e whoosh: a forma padrão de mostrar a coisa nomeada sem corte seco.",
    "llm_summary": "B-roll com entrada suave + whoosh (padrão do simple/plus)",
    "use_when": ["mesmos gatilhos de video.broll.fullscreen", "receita com entrada suave ligada"],
    "avoid_when": ["mesmos de video.broll.fullscreen", "dois B-rolls a menos de 4 s"],
    "triggers": {"detectors": ["lexicon:broll_eventos", "person_first_mention", "proper_noun_sequence"]},
    "typical_dur_s": [1.2, 2.0],
    "density": {"min_gap_s": 4.0, "max_per_min": 8},
    "examples": [{"fala": "we did the weigh in at the MGM", "ancora": "weigh", "decisao": "usar", "porque": "evento filmável"}, {"fala": "I grew up in Phoenix", "ancora": "Phoenix", "decisao": "usar", "porque": "lugar concreto"}],
    "counter_examples": [{"fala": "that changed my whole mindset", "decisao": "não usar", "porque": "abstrato"}],
    "risks": ["whoosh em cima de palavra importante"]
  },
  "proof": {"params": {"asset": "asset:000000000001", "src_start": 5.0}, "anchors": {"start": 2.0}, "timeline": {"segments": [[10.0, 14.0], [20.0, 26.0]], "speed": 1.15}}
}
```

Observações: o swoosh legado é `volume: 0.7` **linear** (`render.py:566`), e o filho usa `volume_linear` para manter o golden byte-idêntico [H]. O default `legacy:recipe.broll.swoosh` lê o caminho da receita via adaptador até o som virar asset com id (P2). Como a IA referencia: `{"id": "fx01", "use": "macro.broll.smooth@1", "anchor": {"unit": "u0412", "word": "weigh"}, "params": {"asset": "asset:3fa9c01b22de"}, "porque": "evento filmável", "origem": "ia"}`.

### 8.3 Punch-in + hit de sfx na palavra-chave

```json
{
  "schema": "effect/1",
  "id": "macro.emphasis.punch-hit",
  "version": {"major": 1, "minor": 0},
  "status": "lab",
  "kind": "macro",
  "params": {
    "type": "object",
    "additionalProperties": false,
    "properties": {
      "intensity": {"type": "string", "enum": ["leve", "forte"], "default": "leve"},
      "sound": {"type": "string", "x-asset": {"media": "audio", "tipo": "som"}, "default": "thud"}
    }
  },
  "anchor": {"type": "word", "lead_s": 0.0, "align": "start"},
  "children": [
    {"use": "video.zoom.punch-in@1", "params": {"amount": 0.1}, "when": {"intensity": "leve"}, "at": {"anchor": "start", "offset_s": 0}},
    {"use": "video.zoom.punch-in@1", "params": {"amount": 0.18, "in_s": 0.05}, "when": {"intensity": "forte"}, "at": {"anchor": "start", "offset_s": 0}},
    {"use": "audio.sfx.cue@1", "bind": {"sound": "$sound"}, "params": {"gain_db": -4}, "at": {"anchor": "start", "offset_s": -0.03}}
  ],
  "conflicts": [
    {"id": "video.broll.fullscreen", "regra": "sobreposicao_temporal", "nivel": "ERRO", "codigo": "fx_punch_sob_broll"},
    {"id": "macro.emphasis.punch-hit", "regra": "min_gap_s", "valor": 6.0, "nivel": "ERRO"}
  ],
  "cost": {"render": "none", "eval_frame": true, "extra_overlays": 0},
  "compliance": {"screen_text_lang": "en", "brand_check": false, "campaign_scoped": false},
  "ai_selectable": true,
  "semantics": {
    "intent": "Marcar a palavra de maior impacto com aproximação rápida e um baque.",
    "llm_summary": "punch-in + baque na palavra de impacto (máx. 1 a cada 6 s)",
    "use_when": ["número ou revelação chocante", "punchline", "grito detectado no áudio"],
    "avoid_when": ["sob B-roll", "fala explicativa", "dois na mesma frase"],
    "triggers": {"detectors": ["emphasis_word", "audio_peak", "number_shock"]},
    "typical_dur_s": [0.8, 1.6],
    "density": {"min_gap_s": 6.0, "max_per_min": 4},
    "examples": [{"fala": "I made two hundred million", "ancora": "hundred", "decisao": "usar forte", "porque": "número chocante"}, {"fala": "he knocked me OUT", "ancora": "OUT", "decisao": "usar leve", "porque": "punchline"}],
    "counter_examples": [{"fala": "my coach told me to relax", "decisao": "não usar", "porque": "sem impacto"}],
    "risks": ["aplicar em toda frase (vira tique)"]
  },
  "proof": {"params": {"intensity": "leve", "sound": "thud"}, "anchors": {"start": 2.0}, "timeline": {"segments": [[10.0, 14.0], [20.0, 26.0]], "speed": 1.15}}
}
```

### 8.4 Interlúdio de motion com ducking da trilha

```json
{
  "schema": "effect/1",
  "id": "macro.interlude.ducked",
  "version": {"major": 1, "minor": 0},
  "status": "lab",
  "kind": "macro",
  "params": {
    "type": "object",
    "additionalProperties": false,
    "required": ["type", "type_params"],
    "properties": {
      "type": {"type": "string", "x-enum-from": "registry:motion.*", "description": "tipo do catálogo motion, escrito à mão ou template de IA aceito (interlude-template/1)"},
      "type_params": {"type": "object"},
      "dur_s": {"type": "number", "minimum": 1.4, "maximum": 2.5, "default": 2.0, "x-tempo": "final"},
      "duck_db": {"type": "number", "minimum": -18, "maximum": -3, "default": -9}
    }
  },
  "anchor": {"type": "unit", "lead_s": 0.1, "align": "start"},
  "children": [
    {"use": "motion.$type@1", "bind": {"params": "$type_params"}, "at": {"anchor": "start", "offset_s": 0, "dur": "$dur_s"}},
    {"use": "audio.music.duck-window@1", "bind": {"gain_db": "$duck_db"}, "params": {"attack_s": 0.15, "release_s": 0.3}, "at": {"anchor": "start", "offset_s": -0.1, "dur": "$dur_s"}}
  ],
  "requires": [{"slot": "A40.music", "regra": "presente", "nivel": "AVISO", "msg": "sem trilha, o duck não faz nada"}],
  "conflicts": [{"slot": "V30.overlay", "regra": "fonte_unica", "nivel": "ERRO", "codigo": "fx_overlay_duplo", "msg": "a receita já tem overlay próprio (advanced/título); interlúdio no mesmo clipe é bloqueado (D14). Cobre overlay.engine vs interlúdio (bloco ou macro); não se aplica a motion.* avulso (mesma página HyperFrames)"}],
  "cost": {"render": "high", "eval_frame": false, "extra_overlays": 1, "notes": "HyperFrames ~90 s sem cache"},
  "compliance": {"screen_text_lang": "en", "brand_check": true, "campaign_scoped": false},
  "ai_selectable": true,
  "semantics": {
    "intent": "Ilustrar uma ideia com animação de ~2 s por cima da fala contínua, abaixando a trilha para os sons da animação aparecerem.",
    "llm_summary": "interlúdio animado 1.4-2.5s numa ideia + trilha abaixa",
    "use_when": ["número, lugar, citação ou lista que vira imagem", "troca de assunto que merece título"],
    "avoid_when": ["no gancho ou no payoff", "mais de 30% do clipe coberto", "o rosto é o conteúdo"],
    "triggers": {"detectors": ["number_with_unit", "place_name", "quote_literal", "topic_shift"]},
    "typical_dur_s": [1.4, 2.5],
    "density": {"min_gap_s": 3.0, "max_share": 0.30},
    "examples": [{"fala": "I went from Brooklyn to Tokyo", "ancora": "u0233", "decisao": "usar map-hop", "porque": "dois lugares"}, {"fala": "four title fights in two years", "ancora": "u0301", "decisao": "usar stat-counter", "porque": "número com unidade"}],
    "counter_examples": [{"fala": "and I just smiled", "decisao": "não usar", "porque": "o rosto é o conteúdo"}],
    "risks": ["texto de tela fora do inglês", "marca bloqueada no rótulo", "cobrir o payoff"]
  },
  "proof": {"params": {"type": "stat-counter", "type_params": {"from": 1, "to": 4, "label": "ROUNDS WON"}}, "anchors": {"start": 3.0}, "timeline": {"segments": [[10.0, 14.0], [20.0, 26.0]], "speed": 1.15}}
}
```

Os templates de IA aceitos (`catalog_ai`) entram no enum: não são "IA gerada" pela regra da campanha (decisão do usuário), mas cada um passa por `ai_templates.lint`, sonda JS, prova visual e aceite, como hoje.

### 8.5 Validação e lugar no schema

Ordem de `effects.core.validate`:
1. `compose.expand` (macros, `when`, `bind`, ciclo e profundidade).
2. Schema dos parâmetros (`fx_param`).
3. Assets resolvidos pelo id (`fx_asset_ausente`, `fx_asset_sem_manifesto`, `fx_asset_outra_campanha`: §11).
4. Âncoras -> tempos no domínio de cada slot (`fx_ancora`).
5. Por slot: cardinalidade, sobreposição, zonas protegidas (as de `broll_slots.zones`), densidade.
6. `requires`/`conflicts` (o mais severo vence) e `check()` do efeito.
7. Compliance: texto de tela (`core.compliance.text_findings`), manifesto com `ia_gerado: false` e licença, marcas, política da campanha.

`recipe/1` (estilo fixo):
```json
"effects": [
  {"use": "video.zoom.intro-settle@1", "params": {"amount": 0.1, "duration_s": 1.5}},
  {"use": "macro.broll.smooth@1", "params": {"entry": "slide", "exit": "cut"}, "role": "default_for:video.broll.fullscreen"}
]
```
`clip/1` (posicionado):
```json
"effects": [
  {"id": "fx01", "use": "macro.broll.smooth@1", "anchor": {"unit": "u0412", "word": "weigh"}, "params": {"asset": "asset:3fa9c01b22de"}, "porque": "evento filmável", "origem": "ia"},
  {"id": "fx02", "use": "macro.emphasis.punch-hit@1", "anchor": {"unit": "u0420", "word": "million"}, "params": {"intensity": "forte"}, "origem": "ia"}
],
"effects_lock": {"macro.broll.smooth@1": {"minor": 0, "sha1": "…"}}
```

---

## 9. Camada de intenção (gatilho semântico)

### 9.1 Fluxo

```
transcrição alinhada (palavras + unidades u####) + <campanha>/documentos/gatilhos.yaml
  -> [0] sem gatilhos.yaml aprovado: PARA aqui (nenhum candidato semântico; o pré-voo diz como criar o arquivo)
  -> [1] detectores determinísticos (effects/core/triggers.py) com dado SÓ da campanha => candidatos {detector, unit, word, termo, força}
  -> [2] filtro por receita e por zonas protegidas
  -> [3] LLM :free (app/prompts/fx_selector_v1.md)            => [{use, anchor:{unit, word}, params, porque}]  (só IDs)
  -> [4] snap no código: (unit, word) -> palavra -> tempo
  -> [5] effects.validate (7 etapas); erros voltam ao LLM 1x, depois o item é descartado
  -> [6] clip-ai-draft.json (ai_draft: true) + preflight --preflight-only
  -> [7] o usuário lê preflight.md, edita, renderiza; depois registra a decisão com `clippia clip-review` (§12). ERRO bloqueia o render.
```

**Âncora:** `{"unit": "u0412", "word": "weigh", "occurrence": 1}`; `{"say": "<3-8 palavras>"}` aceito por compatibilidade (`resolve.find_phrase_played`). Sem índice numérico de palavra no prompt.

### 9.2 Formato da descrição semântica (`semantics`)

| Campo | Limite | Uso |
|---|---|---|
| `intent` | 1 frase, ≤ 140 caracteres | O que o espectador ganha |
| `llm_summary` | ≤ 90 caracteres | Linha do índice compacto |
| `use_when` / `avoid_when` | 2-5 itens cada, ≤ 120 caracteres | `avoid_when` é obrigatório |
| `triggers.detectors` | só **tipos** do vocabulário fechado de `triggers.py` (`lexicon:<chave>` nomeia uma lista que a campanha fornece) | Liga o efeito aos candidatos |
| `triggers.speech_patterns` | texto curto | Dica ao LLM |
| `typical_dur_s`, `density` | números | Usados pelo validador |
| `examples` (≥ 2), `counter_examples` (≥ 1) | fala em inglês | Mostram o padrão; **não** são léxico e não geram candidato |
| `risks` | ≤ 4 | Lembrete no pré-voo |

Anti-drift: validação cruzada `semantics` × contrato e hash do proof no `effects_lock`.

### 9.3 Detectores (vocabulário fechado, todos sem dado embutido)

| Tipo de detector | Dado que consome (sempre da campanha, salvo nota) | Existe hoje? |
|---|---|---|
| `person_first_mention` | `gatilhos.yaml: pessoas` (quem conta, apelidos aceitos) + registro global de fotos `content/assets/imagens/pessoas/_pessoas.json` (só para achar a foto) | Sim (`people.py`, `broll_slots`) |
| `proper_noun_sequence` | `gatilhos.yaml: stop_capitalizadas`, `convidado` | Sim (`broll_slots.py:86-91`), com stoplist hoje embutida no léxico |
| `lexicon:<chave>` | `gatilhos.yaml: lexicos.<chave>` | Hoje `broll_lexico.json` global |
| `number_with_unit`, `number_shock` | `gatilhos.yaml: numeros.limiar_choque` (opcional) | Novo |
| `quote_literal`, `topic_shift`, `place_name` | idioma (en) + `episode_map`/`phases` | Parcial |
| `emphasis_word`, `audio_peak` | `moments/signals.py` | Sinais existem; ligação por palavra é nova |
| `visual_event` | eventos internos já escolhidos | Novo |

O LLM só ancora efeito com `triggers.detectors` num candidato (±1 unidade); `"llm_free_anchor": true` permite qualquer unidade com justificativa.

### 9.4 Custo de tokens
Passo 1: índice compacto (≤ 1.500 tokens) + roteiro com unidades + candidatos. Passo 2: `show --llm` (≤ 2.500 caracteres) só dos efeitos escolhidos com parâmetro livre.

### 9.5 Avaliação de gatilho

- **Fonte dos rótulos:** os registros `clip-review/1` (§12.4). Aprovado = positivo implícito; rejeitado com motivo de efeito no `fx` específico = negativo difícil; `faltou` = falso negativo explícito; diff `clip-ai-draft.json` × `clip.json` final = rótulos de edição. Mais um **conjunto cego** de 20 trechos anotados do zero, sem ver sugestões da IA (§12.5, viés).
- **Casamento:** mesma família e âncora a ≤ 2 palavras (ou ≤ 0,5 s final).
- **Métricas:** precisão, cobertura e F1 por família **e por campanha**; alucinação antes/depois da validação; ERRO de pré-voo nos rascunhos; *keep rate*.
- **Linha de base:** só detectores. O LLM entra se superar a linha de base em F1 sem piorar a precisão.
- **Comando:** `clippia effects eval` grava `.clippia/runs/<id>/fx_eval.json` e registra em `runs/registro.jsonl`.

---

## 10. Gatilhos por campanha (decisão D12)

### 10.1 Regra
- Léxicos, sujeito padrão de busca, sufixo de busca, convidado, stoplist e quem conta como pessoa **nunca** ficam em código, em `effect.json` nem em receita. Moram em `<campanha>/documentos/gatilhos.yaml`.
- O efeito declara só o **tipo** (`lexicon:broll_eventos`, `person_first_mention`).
- **Sem `gatilhos.yaml` aprovado: nenhum efeito semântico dispara.** Não há fallback (nem genérico, nem boxe). O pré-voo e o `swarm-fx` dizem `fx_sem_gatilhos: campanha sem documentos/gatilhos.yaml; rode clippia gatilhos-draft`. As travas de B-roll da receita (`broll_obrigatorio`, `broll_lacuna`) continuam valendo: sem gatilhos, o usuário (ou a IA, por pedido) escolhe à mão.
- O que já existe fora da camada de intenção continua por enquanto: `recipe.pop.auto_people` (pop de pessoa na 1ª menção). Na F9 ele passa a ler `pessoas` do `gatilhos.yaml` e, sem o arquivo, dá AVISO `fx_sem_gatilhos` e não gera pop novo (os `people_pops` já congelados em `clip.json` não mudam).

### 10.2 Formato (`gatilhos/1`)

```yaml
schema: gatilhos/1
campanha: david-benavidez              # conferido contra a pasta; diferente = ERRO
idioma: en
aprovado: {por: usuario, em: "2026-12-08T10:00", sha1_rascunho: "…"}
pessoas:
  convidado: ["david benavidez", "benavidez"]
  usar_registro: true                  # usa content/assets/imagens/pessoas/_pessoas.json para achar foto
  apelido_uma_palavra_exige_maiuscula: true
busca:
  sujeito_padrao: "David Benavidez"    # antes fixo em broll_slots.candidates(guest=...)
  sufixo_pessoa: "boxing"              # antes fixo em broll_slots.py:106
stop_capitalizadas: ["i", "so", "and", "but", "yeah"]
lexicos:
  broll_eventos:                       # frase -> [tier 1-3, termo de busca]
    "hyperbaric chamber": [3, "hyperbaric chamber"]
    "weigh in": [3, "weigh in"]
numeros: {limiar_choque: 1000000}
desligados: []                         # tipos de detector desligados nesta campanha
```

### 10.3 Quem escreve
1. `clippia gatilhos-draft --campaign C [--episode E]`: a IA (`:free`) lê `documentos/fontes.yaml`, `REGRAS.md` e a transcrição, e grava um **rascunho** em `.clippia/runs/<id>/gatilhos.rascunho.yaml`, com o motivo de cada entrada e a contagem de ocorrências na transcrição (entrada com 0 ocorrência sai marcada).
2. O usuário lê e edita o rascunho.
3. `clippia gatilhos-approve --campaign C --run <id>`: comando explícito do usuário. Valida contra `gatilhos/1` e `core.compliance` (sem marca bloqueada nos termos de busca) e grava `documentos/gatilhos.yaml` atomicamente, com `aprovado.sha1_rascunho`. Nunca sobrescreve sem `--replace`, e o anterior vai para `.clippia/runs/<id>/gatilhos.anterior.yaml`.
- A IA nunca escreve em `documentos/` direto. É o mesmo padrão de `campaign init` (comando explícito escreve `documentos/tracking.md`).

### 10.4 O léxico legado (`app/factories/edit/broll_lexico.json`)
- **Dono [V]:** a campanha **`david-benavidez`** (Reach Double Coverage × David Benavidez). Evidências: `docs/prds/broll-momentos-prd.md:3` ("Campanha de teste: `david-benavidez`"), `broll_lexico.json` `"convidado": ["benavidez", "david"]`, o default `guest="David Benavidez"` e o commit de origem `e069a4e` (2026-12-07), que criou léxico, `broll_slots.py` e o PRD juntos. A pasta existe em `C:\Users\mathe\Videos\Cortes\podcast\double-coverage\david-benavidez` (com `documentos/`).
- **[V] Atenção:** `david-benavidez` **não** tem apelido em `settings/campaigns.yaml`, e a pasta não segue o padrão `.../campanhas/<nome>` dos outros apelidos (`shannon-briggs: podcast/double-coverage/campanhas/shannon-briggs`). [H] O `--campaign david-benavidez` funciona pela busca por sufixo do `Campaign.find`; confirmar na F9.
- **Migração (F9):** `gatilhos-draft --from-legacy app/factories/edit/broll_lexico.json --campaign david-benavidez` gera o rascunho com os 24 eventos, a stoplist e o convidado; o usuário aprova; depois `broll_lexico.json` sai do `app/` (o histórico fica no git). `shannon-briggs` também é de boxe, mas **não herda**: se quiser, roda o próprio `gatilhos-draft`.

---

## 11. Assets por episódio (decisão D15)

### 11.1 Estado atual [V]
- B-roll baixado por clipe: `cortes/C##/assets/` + `_manifest/<arquivo>.meta.json` (`video-meta/1`, com sha1) + `.frames.jpg`. Revisão de logo/IA (`visual.logos`, `ia_gerado`, `lido_por`) por arquivo.
- Biblioteca global por sha1: `content/assets/` + `manifesto.json` (licença, `ia_gerado`, `contem_logo`), comandos `assets-scan/check/find/fetch`.
- Sons: arquivos em `content/assets/sons/**` (riser, whoosh das receitas via `{assets}`); sintetizados escritos em `content/assets/sons/sintetizados/` pelo `sfx_bus`; 19 sons Pixabay no `media-use` fora do `app/`.

### 11.2 Layout alvo

```
<campanha>/assets/<episódio>/              # pastas.assets (paths.yaml) + naming.assets.* ; visível ao usuário (revisa folhas de quadros)
  broll/<slug>-<id>-<t0>s.mp4
  fotos/<arquivo>
  sons/<arquivo>
  _manifest/
    manifesto.json                         # asset-manifest/1: id -> {arquivo, tipo, sha1, fonte, licenca, ia_gerado, logos, lido_por, usado_em[]}
    <arquivo>.meta.json                    # video-meta/1 (o atual, sem mudança de formato)
    <arquivo>.frames.jpg
```

- **`<episódio>`** = id do episódio de `documentos/fontes.yaml` (o mesmo do `--episode`). Asset de clipe que junta dois episódios não existe (o clipe é de um episódio só).
- **Id** = `asset:<sha1[:12]>` (colisão em 12 hex: ERRO na indexação, aí usa 16). Mover ou renomear não muda o id.
- **Resolução** (`effects.core.assets.resolve(id, campanha, episodio)`), nesta ordem: episódio atual -> outros episódios **da mesma campanha** -> biblioteca global (`content/assets`, só com `licenca` ≠ `campanha` e `ia_gerado: false`). Nunca de outra campanha: se achar o sha1 só em outra campanha, ERRO `fx_asset_outra_campanha` (o usuário copia de propósito, revisando de novo).
- **`usado_em[]`** no manifesto é derivado (recalculado pelos `clip.json` que citam o id), não editado à mão.
- **Sons:** sons do episódio em `sons/`. Sons genéricos (whoosh, riser, os 19 do media-use e os 10 sintetizados) ficam na biblioteca global. Os do media-use entram por `assets-scan` com `fonte: "media-use/Pixabay"`, `licenca: "livre"` (Pixabay Content License, `CREDITS.md`) e `ia_gerado: null` até o usuário revisar (regra atual: desconhecido bloqueia). Os sintetizados ganham entrada no manifesto global com `ia_gerado: false`, `licenca: "propria"` e id `synth:<nome>` (o `sfx_bus` já grava esse `.meta.json`).
- **Biblioteca global:** a raiz passa a ser chave `roots.biblioteca` em `settings/paths.yaml` com o **mesmo** valor de hoje (`content/assets`), o que tira o caminho fixo do código e resolve a contradição com "content/ é somente leitura": a biblioteca é uma raiz própria, declarada. Mover de lugar é outra decisão, fora deste PRD.

### 11.3 Impacto em cache, hash e render
- O `clip.json` guarda o **id**; o render resolve para caminho só na hora (`EffectContext.assets`). O texto do filtro continua com caminho absoluto (o ffmpeg precisa), então mover um asset muda o `<rn>.filter.txt` de um clipe real. Os goldens usam nomes sintéticos e não mudam.
- O `effects_lock` passa a guardar `assets: {id: sha1}`. Re-render com sha1 diferente para o mesmo id é impossível (o id vem do sha1); arquivo ausente = ERRO `fx_asset_ausente` antes do ffmpeg.
- Cache HyperFrames: a chave já inclui os bytes dos assets (`interludes.cache_key(html, assets)`, `ARCHITECTURE.md:517`), então o local não muda a chave [V doc].

### 11.4 Compliance e proveniência
- A revisão (folha de quadros, `logos`, `ia_gerado`, `sensivel`, `lido_por`) é feita **uma vez por asset** e vale para todos os clipes que o usam. Os achados do pré-voo (`broll_nao_revisado`, `broll_ia`, `broll_sensivel`) passam a ler o manifesto do episódio.
- Asset com `ia_gerado` ≠ `false` ou licença desconhecida não resolve (ERRO), como já faz o `assets-check`.

### 11.5 Migração por estrangulamento (fases da trilha P do plano)
1. **P1 (leitura dupla):** `core.cliplayout.resolve_asset` aceita `asset:<id>` e continua aceitando nome simples (`<pasta do clipe>/assets/<nome>`, nos dois layouts de clipe).
2. **P2 (escrita nova):** `download-asset` grava em `assets/<episódio>/broll/` (o `--clip` vira opcional e só registra `usado_em`); a pasta vem de `settings/*.yaml`, sem flag de diretório. `clippia assets-index --campaign C` gera o `_manifest/manifesto.json` do episódio e lista duplicatas por sha1.
3. **P4 (consolidação, só com confirmação):** `clippia assets-migrate --campaign C` faz dry-run por padrão (origem -> destino, duplicatas, `clip.json` afetados). Com `--apply --confirm <sha1 do plano>`, e só depois do OK do usuário (regra dura: mover/apagar exige confirmação), move para `assets/<episódio>/broll/`, mantém sidecar e folha e grava `assets/<episódio>/_manifest/legado.json` (caminho antigo -> id). Os `clip.json` congelados de versões antigas **não** são reescritos: o resolvedor acha o nome antigo pelo `legado.json`. Duplicata idêntica (mesmo sha1) vira um arquivo só; a cópia extra só é apagada com confirmação separada, e até lá fica em `_fontes/_nao-classificados/`.
4. **P5:** `download-asset` deixa de aceitar destino por clipe; a chave `naming.clipes.assets` fica só para leitura de legado até a data de remoção do leitor duplo (§13.7).

---

## 12. Registro de aprovação de clipe (decisão D16)

### 12.1 O que já existe e é reaproveitado [V]
| Peça | O que faz | Reuso |
|---|---|---|
| `eval/blind.py` + `.clippia/avaliacao/rotulos.jsonl` | rótulos de **momento** (0/1/2), julgamento cego | mesmo diretório (`avaliacao`) e mesmo formato jsonl para o índice; o desenho cego inspira o conjunto cego de gatilhos |
| `swarm/runner.py::approval/write_approval` (`swarm_approval/1`) | aprovação presa ao `data_sha1` da saída; mudou a saída, a aprovação some | **o mesmo mecanismo**, preso ao sha1 do MP4 e do `<rn>.clip.json` |
| `documentos/tracking.md` (`campaign/models.py`, `PlatformPost.status`: posted/scheduled/planned) | onde e quando foi postado | o estado **postado** é derivado daqui, não duplicado |
| `clip-audit` -> `runs/erros.jsonl` (`errors/1`) | erros do pré-voo/score/spec, alimenta a seleção | rejeição com motivo de efeito também gera linha `errors/1` (a seleção já sabe ler) |
| `cortes/C##/_fontes/<rn>.clip.json` / `<rn>.recipe.json` | o conteúdo exato de cada saída | a aprovação aponta para eles por sha1 |

### 12.2 Formato (`clip-review/1`), um arquivo por saída

No layout novo (§13): `cortes/<NNN> <Título>/_fontes/<versão>/review.json`. Durante a transição, no layout antigo: `cortes/C##/_fontes/<rn>.review.json`. A migração (P3) move um para o outro.

```json
{
  "schema": "clip-review/1",
  "clip": "C31",
  "saida": "simple-plus",
  "mp4_sha1": "9b1c…",
  "clip_json_sha1": "e07a…",
  "atual": {"estado": "rejeitado", "em": "2026-12-08T11:20:00", "motivos": ["efeito_fora_de_hora"], "nota": "B-roll da pesagem entra antes de ele falar"},
  "efeitos": {
    "fx01": {"rotulo": "rejeitado", "motivo": "fx_cedo_demais"},
    "fx02": {"rotulo": "aceito"}
  },
  "faltou": [{"unit": "u0433", "word": "Canelo", "familia": "broll", "nota": "primeira menção do Canelo sem foto"}],
  "historico": [
    {"estado": "aprovado", "em": "2026-12-08T10:05:00", "mp4_sha1": "51d0…", "motivos": [], "nota": ""},
    {"estado": "rejeitado", "em": "2026-12-08T11:20:00", "mp4_sha1": "9b1c…", "motivos": ["efeito_fora_de_hora"], "nota": "B-roll da pesagem entra antes de ele falar"}
  ],
  "origem": "clippia clip-review"
}
```

### 12.3 Estados e regras
- `rascunho` é implícito: existe MP4 sem `review.json`, ou com `review.json` cujo `mp4_sha1` ≠ sha1 atual (**desatualizado**: re-render invalida a aprovação, como no `swarm_approval`).
- `aprovado`: motivos opcionais. `rejeitado`: pelo menos 1 motivo da lista fechada: `compreensao`, `gancho`, `corte_emenda`, `efeito_fora_de_hora`, `efeito_errado`, `efeito_generico`, `efeito_excesso`, `efeito_faltando`, `audio`, `compliance_marca`, `imagem_negativa`, `outro` (+ `nota` obrigatória com `outro`).
- `postado`: **derivado** do `tracking.md` (`status: posted`) para a mesma saída; não se grava no review.
- Rótulo por efeito (`aceito`/`rejeitado` + motivo) é **opcional**. Sem rótulo, num clipe aprovado o efeito conta como **aceito implícito** (peso menor na avaliação).
- **Quem escreve: só o usuário**, por `clippia clip-review --campaign C --clip C## --saida <rn> --estado aprovado|rejeitado [--motivo m ...] [--nota "..."] [--fx fx01=rejeitado:fx_cedo_demais] [--faltou u0433:Canelo:broll]`. A IA nunca roda esse comando. Isso não tem trava técnica (a IA roda no mesmo terminal), por isso a regra entra no `AGENTS.md` §3 e na skill `/clippia` (com OK do usuário, que é dono desses arquivos). O agente que precisar de aprovação **pede** ao usuário e cita o comando.
- **Índice da campanha:** `.clippia/avaliacao/revisoes.jsonl` é **derivado** e regenerável por `clippia clip-review --reindex --campaign C` (varre os `review.json` pelos dois layouts, via `core.cliplayout`). A fonte da verdade é o arquivo por saída, que viaja junto com o clipe.
- **Promoção:** aprovar uma versão a torna a saída da raiz (`<receita>.mp4`), como descrito em §13.3.

### 12.4 Como alimenta a avaliação de gatilhos
| Situação | Rótulo para o `fx_eval` |
|---|---|
| Clipe aprovado, efeito sem rótulo | positivo implícito (peso 0,5) |
| `efeitos.fxNN.rotulo = aceito` | positivo explícito (peso 1) |
| `efeitos.fxNN.rotulo = rejeitado` com motivo de efeito | negativo difícil (peso 1) |
| `faltou[]` | falso negativo explícito (mede cobertura) |
| Efeito que estava no `clip-ai-draft.json` e o usuário tirou antes do render | negativo (peso 0,5; motivo desconhecido) |
| Clipe rejeitado só por motivo não ligado a efeito (`compreensao`, `gancho`, `corte_emenda`) | **excluído** do conjunto de efeitos (não é evidência sobre efeito) |
| Saída desatualizada | ignorada |

### 12.5 Viés (o que pode enganar a métrica)
- **Viés de confirmação:** avaliar a IA nos clipes que a própria IA montou e o usuário aprovou infla a precisão. Mitigação: **conjunto cego** de ≥ 20 trechos anotados do zero (o usuário marca onde poria efeito, sem ver sugestão), separado e nunca usado para ajustar prompt.
- **Sobrevivência:** só clipes renderizados recebem review. Mitigação: o diff rascunho × final conta como rótulo.
- **Campanha dominante (boxe):** cota por campanha e métricas separadas (G10.5).
- **Aprovação por outro motivo:** o clipe aprovado pela história pode ter um efeito ruim. Mitigação: peso 0,5 para o implícito e convite para rotular `--fx` quando há efeito.
- **Vazamento de treino:** exemplos de `semantics.examples` não podem vir dos trechos do conjunto cego (teste de sobreposição de texto).

---

## 13. Layout de clipe (decisões D18 e D19)

### 13.1 Estado atual [V]
- `cortes/C##/` na raiz da campanha: MP4 e `.md` de **todas** as versões na raiz (o `C02` do `david-benavidez` tem 8 MP4), `post.md`, `assets/` (+ `_manifest/`) e `_fontes/` plano com tudo misturado: `clip.json` (compartilhado), `clip-<v>.json` (entrada da versão), `clip-ai-draft.json`, `preflight.md`, `post.original.md` e, por saída `<rn>` = `<receita>[-<v>]`: `.ass`, `.clip.json`, `.recipe.json`, `.filter.txt`, `.filter.final.txt`, `.loudnorm-analise.filter.txt`, `.loudnorm.json`, `.track.json` (+ `.track.png`, `.track-sheet.jpg`), `.logo.png`, `.interludes.json`, `.sfxbus.wav`, `.score.json`.
- Saídas sem letra convivem com as versionadas (`simple-plus.*` e `standard-interludes.*` no `C01`).
- Campanhas: `david-benavidez` (14 pastas), `shannon-briggs` (4 pastas **vazias**; os 11 clipes reais estão no legado `content/.../shannon-briggs/cuts`), `Emiru/Fortnite` (67 pastas, com `Cortes`/`Bruto` em maiúscula), `financial-audit` (0).
- O id `C##` é o do julgamento cego (`render.next_clip_id` também olha `runs/blind_*/chave.json`); aparece em `clip.json.id`, `chave.json`, `tracking.md` e no swarm.
- Maior caminho atual sob `Cortes\`: 182 caracteres.

### 13.2 Layout alvo

```
cortes/
  001 Henry Cejudo Sparred Benavidez At 11 Years Old/
    simple-plus.mp4              # saída promovida da receita (aprovada; sem aprovação, a última renderizada)
    simple-plus.md
    post.md
    _fontes/
      clip.json                  # spec de trabalho do clipe (compartilhada entre versões)
      clip-ai-draft.json         # rascunho da IA, quando existe
      preflight.md               # nível do clipe
      post.original.md
      erros.json  erros.md  faceboxes.json
      a/                         # uma pasta por VERSÃO, autocontida
        saida.json               # {receita, versao, mp4, mp4_sha1, promovida, criado_em}
        clip.json                # conteúdo EXATO usado no render (congelado)
        clip.entrada.json        # só se o clip-<v>.json antigo diferia do conteúdo exato
        recipe.json  filter.txt  filter.final.txt  loudnorm-analise.filter.txt  loudnorm.json
        captions.ass  track.json  track.png  track-sheet.jpg  overlay.json  sfxbus.wav  logo.png
        score.json  review.json
        simple-plus.mp4  simple-plus.md          # só quando NÃO é a promovida
      b/ ...
      _nao-classificados/        # tudo que a migração não reconheceu (nunca descartado)
```

- Os nomes dentro da versão são **fixos e curtos**; a receita fica em `saida.json` e no nome do MP4.
- `overlay.json` substitui `<rn>.interludes.json` e o meta do overlay advanced/título (D14 garante uma fonte de overlay por clipe).
- **`assets/` por clipe deixa de existir** (§11). Até a P4, uma `assets/` antiga dentro da pasta migrada continua sendo lida.
- Os nomes `cortes`, `_fontes`, `_nao-classificados`, o formato `{num:03d} {titulo}` e os nomes fixos da versão ficam em `settings/naming.yaml` (bloco `clipes`); a raiz continua em `settings/paths.yaml`. **Nenhuma flag muda diretório.**

### 13.3 Versão e promoção
- **Letra única por clipe**, entre todas as receitas (hoje é por receita e colide em `clip-<v>.json`: P12). Depois de `z`, vem `aa`, `ab`...
- **Promoção:** na raiz fica **um** MP4 por receita, `<receita>.mp4` sem letra. Promovida = a última versão com `review.json` aprovado; sem aprovação, a última renderizada. Trocar a promovida move a anterior de volta para `_fontes/<v>/` e a nova para a raiz, numa operação com diário (mesma rotina da migração), e atualiza os `saida.json` (`promovida`).
- Render novo grava direto em `_fontes/<v>/` e promove se a receita ainda não tem versão aprovada.

### 13.4 Id e título (D18)
- **O id canônico continua `C##`** em todo JSON (`clip.json.id`, `chave.json`, `tracking.md`, swarm). Nada disso é reescrito.
- **Pasta** = `{n:03d} {Título}`, com `n` = número do `C##` (`C01` -> `001`; acima de 999, 4 dígitos).
- **Parser** (`core.cliplayout.parse_clip_ref`) aceita `C01`, `c1`, `1`, `001`, `001 Qualquer coisa` e o caminho da pasta, e devolve `n`. A busca acha a pasta pelo **prefixo numérico** (`^0*n( .*)?$` ou o legado `^C0*n$`). Mais de uma pasta com o mesmo número = ERRO `clipe_ambiguo` com a lista (nunca escolha silenciosa). Pasta sem prefixo numérico = AVISO `pasta_sem_prefixo` no `status`, ignorada.
- **Fonte do título**, nesta ordem: `clip.json.title` (o campo existe e é preenchido pelo swarm/creator: `"Henry Cejudo Sparred Benavidez At 11 Years Old"`) -> `nome` (slug, humanizado: hífen vira espaço, Title Case) -> `hook` (linhas juntadas) -> `"Sem titulo"`.
- **Título mudou depois: a pasta congela.** O nome é escolhido na criação da pasta e nunca é renomeado automaticamente. Motivos: (1) o id vem do prefixo, então o título é só cosmético; (2) renomear sozinho quebra janelas do Explorer abertas, `tracking.md`, caminhos absolutos ainda não migrados e a renomeação manual do usuário (que ganharia de volta o título automático); (3) rename no Windows falha com a pasta aberta e com antivírus, e um render que falha por isso é pior que um título velho. Quem quiser renomeia à mão no Explorer (mantendo o prefixo) ou roda `clippia clip-rename --clip 001 --from-title` (comando do usuário, mesmas regras de nome, com diário).
- **Nome seguro para Windows** (`core.cliplayout.safe_title`): normalização NFKD com remoção de acentos e de tudo que não for ASCII imprimível (emoji incluído); remoção de `< > : " / \ | ? *` e de caracteres de controle; `:` vira ` -` antes da remoção (`Benavidez: Why` -> `Benavidez - Why`); espaços repetidos colapsados; sem ponto/espaço no fim; nome reservado (`CON`, `PRN`, `AUX`, `NUL`, `COM1-9`, `LPT1-9`) ganha `_`; título cortado em fronteira de palavra a **60 caracteres**. O ASCII estrito evita problema de página de código em ferramentas chamadas por subprocesso (ffmpeg, yt-dlp, `npx hyperframes`) [H: nenhum caso medido; escolha conservadora].
- **Orçamento de caminho:** na criação, calcula o maior caminho previsto (`<raiz>/<NNN título>/_fontes/<v>/loudnorm-analise.filter.txt`). Acima de **240** caracteres (margem sobre o limite de 260), encurta o título; se nem `NNN` cabe, ERRO `caminho_longo`.
- **Colisão de título** não existe na prática (o prefixo numérico é único); dois números iguais é o caso `clipe_ambiguo`.

### 13.5 Porta única de caminhos
`app/core/cliplayout.py` (camada `core`, sem importar factories): `parse_clip_ref`, `clip_dir(c, ref)`, `version_dir(c, ref, v)`, `next_version(c, ref)`, `artifact(c, ref, v, nome)`, `promote(...)`, `layout_of(dir) -> "novo" | "legado"`, `resolve_asset(...)`. Todo código que hoje faz `c.cortes / cid` ou `fonts / f"{rn}.<ext>"` passa a chamar a porta. Pontos atuais, levantados por grep [V]:

| Módulo | O que faz hoje |
|---|---|
| `app/core/naming.py` | `output_stem` (nome por receita+versão): passa a dar só o nome do MP4; o resto vai para nomes fixos |
| `app/core/paths.py` | `Campaign.cortes`; l.217 reconhece a pasta `cortes` por nome |
| `app/factories/edit/render.py` | `next_clip_id` (l.101-108, regex `C(\d+)`), `output_root` (l.493-500), `resolve_broll_file` (l.530-535), escrita de `fonts`, `clip-<v>.json`, `<rn>.*` (l.605, 725-728) |
| `app/factories/edit/cli.py` | `re.fullmatch(r"C\d+")` (l.20), `c.cortes / cid` (l.123) |
| `app/factories/edit/helpers.py`, `preflight.py` | pré-voo e score em `_fontes` |
| `app/factories/edit/scorecard.py` (`clip-score`) | lê `<rn>.clip.json` e grava `<rn>.score.json` |
| `app/factories/agents/swarm/make.py` | `fontes()` (l.26), `next_letter` (l.327-335, por receita) |
| `app/factories/agents/swarm/postpack.py` | escolhe MP4 por `glob` e mtime (l.79-81), `post.md` (l.130) |
| `app/factories/agents/swarm/agentes/creator.py` | `clip_dir`, `clip-ai-draft.json` (l.559-561, 757) |
| `app/factories/agents/swarm/cli.py` | caminho fixo `C14/standard-interludes-b.mp4` (l.252) |
| `app/factories/moments/cli.py` | `glob("C*/_fontes/clip.json")` (l.129, 238, 259) |
| `app/factories/audit/cli.py` | `c.cortes / a.clip`, `_fontes` (l.57, 89-92) |
| `app/factories/vision/cli.py` | regex `C\d+` e `_fontes` (l.22-25, 84-87) |
| `app/factories/download/asset.py` | regex `C\d+`, `cortes/C##/assets` (l.30, 40, 44) |
| `app/factories/campaign/{cli.py, clip_registry.py, tracking.py, models.py}` | `c.cortes / clip_id` (l.124; l.9-20), `ClipEntry.arquivos` |
| `app/factories/status/cli.py` | varre `c.cortes` (l.50) |
| `app/factories/motion/ai_proof.py` | `glob("C*/standard-*.mp4")` (l.101) |

O teste de arquitetura ganha a regra: fora de `core/cliplayout.py`, nenhum `c.cortes /` nem `re.fullmatch(r"C\d+")`.

### 13.6 Migração dos clipes existentes (D19)
Confirmado pelo usuário: **todos** os clipes existentes migram (`david-benavidez`, `shannon-briggs`, `Emiru/Fortnite` e o que houver).

**Comando:** `clippia cortes-migrate --campaign C [--clip ref]`.
1. **Dry-run (padrão e obrigatório antes):** não escreve nada. Imprime, por clipe: pasta antiga -> nova, cada arquivo -> destino, versões e letras atribuídas, promovida por receita, órfãos, JSONs com caminho absoluto que serão reescritos e o **sha1 do plano**. Rodar duas vezes sem mudança no disco dá o mesmo sha1.
2. **Aplicação:** `--apply --confirm <8 primeiros do sha1 do plano>`. O plano é recalculado e precisa bater (o usuário aplica exatamente o que leu). É escrita em `cortes/` e exige a confirmação explícita do usuário (regra dura).
3. **Diário antes de mexer:** `.clippia/migracoes/<timestamp>/diario.jsonl` (estado interno, escrito pelo sistema) com o plano, o sha1 de cada arquivo antes e o **mapa inverso**. Cada operação é registrada antes e depois (`pendente` -> `feito`).
4. **Execução por clipe:** renomeia a pasta (`C01` -> `001 Título`, operação atômica no mesmo volume) e depois move cada arquivo para o destino (rename atômico; nunca cópia + apaga). Sem sobrescrita: destino existente = parada com erro.
5. **Verificação:** sha1 de cada arquivo depois do move = sha1 antes; contagem de arquivos por clipe igual; nenhum arquivo fora do mapa.
6. **Reversão:** `clippia cortes-migrate --rollback <timestamp>` aplica o mapa inverso, com a mesma verificação por sha1. Reaplicar depois do rollback dá o mesmo plano.
7. **Falha no meio** (Explorer aberto, antivírus, OneDrive): `PermissionError`/WinError 5 ou 32 tem 3 tentativas com espera crescente; depois disso, para **naquele clipe**, deixa o diário consistente e diz qual pasta fechar. Rodar de novo retoma pelo diário (idempotente).

**Mapa de arquivos antigos -> novos** (por clipe):

| Antigo (`_fontes/` ou raiz) | Novo |
|---|---|
| `<receita>-<v>.mp4`, `.md` (raiz) | `_fontes/<v'>/<receita>.mp4`, `.md`; a promovida vai para a raiz como `<receita>.mp4` |
| `<receita>.mp4` sem letra | ganha letra (abaixo) e segue a mesma regra |
| `<rn>.clip.json` | `<v'>/clip.json` |
| `clip-<v>.json` | igual (sha1) ao `<rn>.clip.json` da versão -> não duplica (fica um só); diferente -> `<v'>/clip.entrada.json`; sem saída correspondente -> `_nao-classificados/` |
| `<rn>.recipe.json`, `.filter.txt`, `.filter.final.txt`, `.loudnorm-analise.filter.txt`, `.loudnorm.json`, `.track.json`, `.track.png`, `.track-sheet.jpg`, `.logo.png`, `.sfxbus.wav`, `.score.json`, `.review.json` | `<v'>/recipe.json`, `filter.txt`, ... (mesmo nome sem o prefixo) |
| `<rn>.ass` | `<v'>/captions.ass` |
| `<rn>.interludes.json`, `<rn>.overlay*.json` | `<v'>/overlay.json` |
| `clip.json`, `clip-ai-draft.json`, `clip-*.rascunho-anterior.json`, `preflight.md`, `post.original.md`, `erros.*`, `faceboxes.json` | ficam em `_fontes/` (nível do clipe) |
| `post.md` (raiz) | raiz |
| `assets/`, `assets/_manifest/` | ficam na pasta do clipe até a P4 (assets por episódio) |
| qualquer outro | `_fontes/_nao-classificados/<caminho relativo original>` |

**Letras (determinístico):** as versões ganham letra única por clipe. Ordem: as letras existentes ficam com a receita que vem primeiro em ordem alfabética do nome curto; colisão (mesma letra em outra receita) e saídas sem letra recebem as próximas letras livres depois da maior letra usada, em ordem alfabética de (receita, letra antiga, sha1 do `.clip.json`). O mapa fica no diário e em `_fontes/<v'>/saida.json` (`letra_antiga`).

**Caminhos absolutos em JSON** (69/126 e 207/345 arquivos): reescrita **controlada**. Só os valores que apontam para **dentro da pasta antiga do clipe** são trocados pelo novo caminho; os que apontam para fora (`content/assets`, `identidade/`, `bruto/`) ficam iguais. O original de cada JSON reescrito é guardado em `.clippia/migracoes/<timestamp>/originais/` (o rollback restaura). JSON que o leitor não consegue parsear não é tocado e entra no relatório.

**Fora da pasta do clipe:**
- `documentos/tracking.md` (`ClipEntry.arquivos`) [H: formato dos caminhos a conferir]: a migração **lista** o que mudaria e só reescreve com uma confirmação separada (é `documentos/`).
- `.clippia/runs/**` com `cortes/C##`: só relatório; os leitores passam pelo parser e aceitam o legado.
- `content/` legado (`shannon-briggs` real): **fora** desta migração (somente leitura).

### 13.7 Leitor duplo e prazo do legado
- Da **P1** até a **P5**, `core.cliplayout` lê os dois layouts (`layout_of`), e toda escrita nova vai para o layout novo.
- **Remoção do leitor legado (P5):** só quando `clippia cortes-migrate --check` der 0 pastas legadas em todas as campanhas de `settings/campaigns.yaml` **e** tiverem passado 2 semanas sem render no legado. A data efetiva fica registrada no `ARCHITECTURE.md` no commit da P5.

### 13.8 Ordem em relação à biblioteca de efeitos (D19)
A trilha **P (caminhos: layout de clipe + assets por episódio)** vem **logo depois da F0 e antes da F1**. As migrações de dados (P3, P4) rodam em paralelo às fases F1-F8, porque mexem em arquivos diferentes. Motivos:
1. `effects_lock`, `review.json`, `asset:<id>`, `saida.json` e o `score.json` por versão são gravados **dentro** de `_fontes/<v>/`. Definir isso antes evita gravar os artefatos novos no layout velho e migrar duas vezes.
2. As fases F1-F8 são refatoração byte-idêntica de `graph.py`, testada com fixture sintética sem caminho de disco. Não dependem do layout e não atrasam.
3. Assets por episódio e layout de clipe mexem nos **mesmos** pontos de código (`render.resolve_broll_file`, `download/asset.py`, `c.cortes / cid`). Fazê-los juntos na mesma porta (`core.cliplayout`) evita dois estrangulamentos no mesmo código.
4. Quanto antes a migração, menos clipes no layout velho para migrar.
O custo é atrasar a F1 em 1-2 sessões, o que é aceitável porque o efeito para o usuário (pastas legíveis, assets reaproveitados) aparece antes.

---

## 14. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Receitas com golden byte-idêntico durante a migração | 13/13 + 4 fixtures de estresse | F0-F8 |
| Efeitos de `graph.py` migrados com `effect.json` + golden | 100% | F8 |
| Linhas de `graph.build` | de 103 para ≤ 40 | F8 |
| Falhas silenciosas conhecidas (P4) | 0 | F4/F7 |
| Receitas genéricas com tag/marca de campanha | 0 (hoje 1: `podcasts/simple`) | F0 |
| Dado de campanha em `app/` (léxico, convidado, sufixo) | 0 arquivos | F9 |
| Assets duplicados por sha1 dentro de uma campanha | 0 (após P4 com OK) | P4 |
| Saídas com `review.json` entre as renderizadas desde a R1 | ≥ 80% | R1 |
| Pastas de clipe no layout legado | 0 em todas as campanhas de `settings/campaigns.yaml` | P3, P5 |
| Arquivos perdidos ou alterados na migração | 0 (sha1 antes = depois) | P3, P4 |
| JSONs migrados apontando para o layout velho | 0 | P3 |
| Pontos de código com `c.cortes /` ou `re.fullmatch(r"C\d+")` fora de `core/cliplayout.py` | 0 | P1 |
| Índice compacto | ≤ 6.000 caracteres | F6 |
| Precisão / cobertura de gatilho (B-roll) | ≥ 0,80 / ≥ 0,60 | F10 |
| Alucinação após validação | 0 | F9 |
| Keep rate | ≥ 0,60 (recalibrar após 20 clipes) | F10 |

---

## 15. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status |
|---|---|---|---|---|---|---|
| R1 | Realocação de índices `-i` muda o golden | 5 | 5 | 25 | `input_rank` em `slots.json`; alocação em duas fases | V |
| R2 | Erro de base de tempo a 1,15x | 5 | 4 | 20 | `x-tempo`; motor converte; GG5 | V |
| R3 | Dado de campanha vaza (léxico, convidado, sufixo, tags na raiz) | 5 | 5 | 25 | §10, RF15, G0.6, G9.1 | V |
| R4 | Falha silenciosa (som, overlay, título) | 4 | 5 | 20 | D13, D14, exceção específica | V |
| R5 | Drift descrição × comportamento | 4 | 4 | 16 | validação cruzada; hash no lock | H |
| R6 | LLM alucina id/parâmetro/âncora | 4 | 4 | 16 | enum, candidatos, reparo e descarte | H |
| R7 | Excesso de engenharia | 3 | 4 | 12 | migrar só o existente; macro sem aritmética | — |
| R8 | Custo de render escondido | 3 | 3 | 9 | `cost` + `explain-order` | H |
| R9 | Catálogo motion mutável | 3 | 3 | 9 | registro imutável + overlay | V |
| R10 | Compliance (texto, marca, IA, campanha) | 5 | 2 | 10 | etapa 7 da validação; manifesto por asset | parcial V |
| R11 | Golden atual quebrado (`plus-hook-first`) | 3 | 4 | 12 | F0 | V |
| R12 | Profundidade de `if` no ffmpeg | 3 | 2 | 6 | `expr.step_tree` | V |
| R13 | Duas convenções de âncora | 3 | 3 | 9 | `unit+word` preferido | V |
| R14 | Cache HF não invalida com versão de efeito | 3 | 2 | 6 | `id@major.minor` na chave | H |
| R15 | Avaliação enviesada (boxe, confirmação) | 4 | 4 | 16 | §12.5 | H |
| R16 | **Migração de assets perde vínculo** de `clip.json` antigo | 4 | 3 | 12 | leitura dupla + `legado.json`; dry-run; `--apply` só com OK; GP4.2 | H |
| R17 | **A IA roda `clip-review`** e "aprova" o próprio trabalho | 4 | 2 | 8 | regra no `AGENTS.md`/skill; `origem` e histórico auditáveis; revisão Opus confere | H (sem trava técnica) |
| R18 | **Campanha sem `gatilhos.yaml` fica sem efeito semântico** e o usuário acha que "parou de funcionar" | 2 | 4 | 8 | mensagem `fx_sem_gatilhos` com o comando; `gatilhos-draft` barato | — |
| R19 | `david-benavidez` sem apelido em `campaigns.yaml` | 2 | 3 | 6 | conferir na F9; propor apelido (edição de settings com OK) | V |
| R20 | **JSON com caminho absoluto** para o layout velho quebra re-render ou leitura (69/126 e 207/345 arquivos) | 5 | 5 | 25 | reescrita controlada só dos caminhos internos ao clipe, original guardado; GP3.6 | V |
| R21 | **Pré-voo/score/post leem `_fontes/preflight.md` e `<rn>.*` pelo caminho velho** e não acham nada (AVISO vira silêncio) | 4 | 4 | 16 | porta única `core.cliplayout`; teste de arquitetura; suíte nos dois layouts (GP1.3) | V (grep) |
| R22 | **Hash/cache dependente de caminho** muda depois da migração (o `filter.txt` tem caminhos absolutos; o `track.json` tem `chave`) | 3 | 4 | 12 | a chave do `track.json` usa fonte + trechos + parâmetros [V `ARCHITECTURE.md:536`], não o caminho do clipe; o cache HF usa bytes; `filter.txt` congelado é histórico e não é recomparado | parcial V |
| R23 | **OneDrive/antivírus/Explorer travam o rename** no meio da migração | 4 | 3 | 12 | rename atômico por arquivo, diário, 3 tentativas, parada por clipe, retomada idempotente, rollback | H (`Videos` não está no OneDrive [V `Test-Path`], mas o antivírus não foi medido) |
| R24 | **Título duplicado ou inválido** no Windows (`:`, `?`, nome reservado, caminho > 260) | 3 | 4 | 12 | `safe_title` + orçamento de 240; o id vem do prefixo | V (títulos reais têm `:` e `?`) |
| R25 | **O usuário renomeia a pasta** e tira o prefixo, ou cria duas com o mesmo número | 3 | 2 | 6 | `pasta_sem_prefixo` (AVISO) e `clipe_ambiguo` (ERRO); nunca escolha silenciosa | — |
| R26 | **Letra por receita × por clipe**: a migração reatribui letras e quem lembra de "simple-plus-h" não acha | 2 | 4 | 8 | `saida.json.letra_antiga` e parser aceita `--version` antigo durante a transição | V (P12) |
| R27 | `tracking.md` e `.clippia/runs` com caminho velho | 3 | 3 | 9 | relatório no dry-run; `tracking.md` só com confirmação separada; runs leem pelo parser | H |

---

## 16. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Arquitetura A (pasta + build puro) | DSL (B), entry points (C) | §6 |
| D2 | Mapa de slots com `chain_rank` e `input_rank`; áudio fixo | `recipe.layers` com `z` | Uma fonte de ordem só |
| D3 | Cinco `kind` | Todo efeito como filtro | Zoom e transições são expressões |
| D4 | O motor converte o tempo | Base única | Já recusada; o que doía era a conversão espalhada |
| D5 | Estrangulamento + adaptador de legado | Reescrever receitas | Clipes e receitas aprovados |
| D6 | Macro sem aritmética | Expressões livres | Evita DSL escondida |
| D7 | Âncora `unit + word` | Índice numérico; segundos | Barato, determinístico, segue "IDs, nunca segundos" |
| D8 | Detectores propõem, o LLM escolhe | LLM livre | Precisão, custo, auditoria |
| D9 | Efeito declara só o tipo de gatilho | Léxico no efeito ou no `app/` | Pedido do usuário: tudo desacoplado |
| D10 | Backends ffmpeg, ASS e HyperFrames | remocn/Remotion | Sem uso; Remotion rejeitado |
| D11 | Motion por `effect.json` que aponta o tipo; templates de IA aceitos no enum | Reescrever o motion; barrar `catalog_ai` | O motion funciona; o usuário decidiu que template de animação não é "IA gerada" |
| D12 | `documentos/gatilhos.yaml` por campanha; a IA rascunha em `.clippia/runs`, o usuário aprova por comando; sem arquivo, nada semântico dispara | Fallback genérico; a IA escrever direto em `documentos/` | Campanhas independentes; fallback seria vazamento disfarçado |
| D13 | **Som desconhecido:** AVISO da F4 até o gate da F7; vira ERRO na F7 se a varredura de todos os `clip.json`/`visual_plan`/`cues` reais der 0 desconhecidos (senão, corrigir os achados primeiro) | ERRO imediato; AVISO para sempre | ERRO imediato pode travar clipes antigos com nome legado ainda não mapeado; AVISO eterno repete a falha silenciosa. O ciclo é medido pela varredura, não por dias |
| D14 | **Overlay duplo:** ERRO **imediato** no pré-voo e no `recipe.load` (receita com `overlay.engine` e `interludes`, ou clipe com interlúdios numa receita com overlay próprio); sem ciclo de AVISO e sem junção em uma página | Juntar `advanced`/título e interlúdios numa página HF; ciclo AVISO | Hoje a saída já sai errada em silêncio (o primeiro overlay some), então não há comportamento legítimo a proteger. Nenhuma das 13 receitas combina os dois [V varredura], logo o ERRO não quebra nada existente. Juntar exige z-order entre páginas de estilos diferentes, cache novo e prova visual: mais risco que valor agora |
| D15 | Assets por episódio com id de manifesto, resolução episódio -> campanha -> biblioteca global, migração com dry-run e `legado.json` | Manter por clipe; biblioteca única global | Pedido do usuário; revisão de logo/IA uma vez por asset; a campanha continua independente |
| D16 | `clip-review/1` por saída em `_fontes/`, preso ao sha1, escrito só por comando do usuário; índice derivado em `.clippia/avaliacao/`; postado derivado do `tracking.md` | Campo no `clip.json`; planilha; a IA marcar aprovação | Reaproveita `swarm_approval` (sha1) e `tracking.md`; o arquivo viaja com o clipe; re-render invalida sozinho |
| D17 | Receita genérica sem dado de campanha; receita de campanha declara `campanha` | Tags na receita raiz | Defeito confirmado (`fortnitecreative`) |
| D18 | Pasta `NNN Título` com id canônico `C##` intacto nos JSONs; título de `clip.json.title` com fallback; **pasta congela** (sem rename automático); nome ASCII seguro, ≤ 60 caracteres de título, caminho ≤ 240 | Renomear quando o título muda; id vindo do título; Unicode livre | O id não pode depender de texto que o usuário edita; rename automático quebra Explorer, `tracking.md` e a renomeação manual |
| D19 | Trilha P (layout de clipe + assets por episódio) logo depois da F0 e antes da F1, numa porta única `core.cliplayout`; migração com dry-run, `--confirm <sha1>`, diário, mapa inverso, verificação por sha1 e rollback; leitor duplo até a P5 | Fazer depois da biblioteca de efeitos; fases separadas para assets e layout; cópia + apaga | Artefatos novos (`review`, `lock`, `asset:id`) nascem no layout certo; os dois mexem nos mesmos pontos de código; rename é atômico e não duplica disco |

---

## 17. Perguntas em aberto (de verdade)

1. **Edição do `AGENTS.md` e da skill `/clippia`**: o PRD propõe acrescentar "a IA nunca roda `clip-review` nem `gatilhos-approve`" e os comandos novos. Esses arquivos são regra do projeto: precisam do OK do usuário para o texto final (a F6 e a R1 entregam a proposta).
2. **Tempo do usuário para rotular**: o conjunto cego (≥ 20 trechos) e os `--fx`/`--faltou` dependem de alguns minutos por clipe. Sem isso, a G10 mede só com rótulo implícito (mais fraco). Quanto tempo por semana dá?
3. **Apelido `david-benavidez` em `settings/campaigns.yaml`**: a pasta foge do padrão `.../campanhas/<nome>`. Criar o apelido (e mover a pasta para o padrão) é decisão de layout do usuário; o PRD só precisa que `--campaign david-benavidez` resolva sem ambiguidade.
4. **`shannon-briggs` no legado `content/`**: as 4 pastas em `Cortes\...\shannon-briggs\cortes` estão vazias e os clipes reais estão no legado (`content/podcast/double-coverage/campanhas/shannon-briggs/cuts`, 11 pastas [V]; também `content/streams/Emiru/campanhas/fortnite-creative/cuts`, 5 pastas), somente leitura. A migração não toca `content/`. Trazer esses clipes para `Cortes\` é uma cópia que só o usuário pode autorizar.
5. **Janela de migração**: a P3 move pastas que o usuário abre à mão. Ela precisa rodar com o Explorer fechado nessas pastas e sem render em andamento: o usuário escolhe quando.

---

## 18. Encaixe automático de música e SFX (80/20) — 2026-12-18

### 18.1 Estado atual [V]

- Música sob a fala já duck automaticamente: no legado, `sidechaincompress` sobre voz+SFX em `app/factories/edit/graph.py`; o efeito `audio.music.bed-ducked@1` existe (`app/factories/effects/lib/audio/music/bed-ducked/build.py`), mas **nenhuma receita usa** `music_bed` nem `sfx_cues` (varredura em `app/factories/edit/recipes/`, 2026-12-18).
- SFX legado tem tempo fixo (`sfx[].at_s` → `adelay` em `graph.py`). O `sfx_bus.build_bus` aceita eventos `{som, t, ganho_db}` com lead de 0,03 s, mas é o bus avançado (overlay/interlúdio), não o caminho principal do render simples.
- O spec do clipe já aceita override por clipe: `spec.music` mescla sobre a receita e `spec.sfx` **substitui** a lista da receita (`app/factories/edit/render.py`) — substituir seco apagaria as cues da receita.
- O `montar` já calcula as fases do momento (hook → setup/tension → payoff) e a `Timeline.to_final()` converte tempo de palavra da origem para o tempo final, speed incluída (`app/factories/edit/timeline.py`).
- Nenhum dos dois caminhos de música faz loop: faixa curta demais (`start_s` + restante < duração final) termina antes do fim do clipe [V leitura dos dois builds].
- Os 18 SFX novos estão catalogados em `content/assets/` (2026-12-18), mas `license`/`source`/`ai_generated` ainda precisam ser completados — valor desconhecido bloqueia o `assets-check`. As músicas categorizadas pelo usuário ainda não estão no manifesto consultável [V: índice da biblioteca só tinha vídeo na checagem].

### 18.2 Decisão D20 — encaixe no spec, IA só sugere intenção

O encaixe automático acontece ao montar o spec, não no `graph.py` e não por timestamp livre da IA:

- **IA sugere só a intenção** no momento: `music_mood` (categoria da trilha) e `payoff_type` (`reveal`/`achievement`/`humor`/`neutro`); ausente = neutro. A IA nunca escreve segundos.
- **Resolver determinístico** (no `montar`, junto de fases/spec) converte estrutura em cues em tempo final: início do hook → riser; entrada de B-roll (− `swoosh_lead_s`) → whoosh; primeira virada para tensão → riser curto/swell; início do payoff → som por `payoff_type` (ding/boom/awkward curto); palavra com número/dinheiro → ding/coin/cash em `to_final(palavra) − 0,03 s`. Tetos: prioridade hook > B-roll > payoff > número, gap mínimo de 2–2,5 s entre cues, volume fixo por tipo. `spec.sfx` = base da receita + cues automáticos (merge com dedupe por tempo+arquivo).
- **Música:** categoria → arquivo do manifesto, com a regra `duração − start_s ≥ duração final do clipe`; `start_s` seguro derivado por seed do clipe dentro do intervalo válido; volume por categoria. Gravado como `spec.music` (o merge no render já existe).
- **Formato legado único no MVP:** `music` + `music_bed` juntos, ou `sfx` + `sfx_cues` juntos, no mesmo clipe = ERRO no pré-voo (os dois slots somariam ducking/mix). Migração para o formato novo é projeto separado, com golden dedicado.
- **Usuário não escolhe segundos:** o pré-voo lista cada cue (`t`, arquivo, motivo) a partir do mesmo caminho que o render lê (`audio_findings` em `render.py`) e valida bounds `[0, final_dur]`, densidade e formato único. Revisar a lista é o ponto de controle humano.

### 18.3 Passos (ordem 80/20)

0. Completar `license`/`source`/`ai_generated` dos 18 SFX até o `assets-check` ficar verde (manifesto em `content/assets/`).
1. Resolver de cues no `montar.py` (a partir de `phases_for_parts` + B-roll + palavras via `Timeline.to_final()`) e tabela evento → arquivo em `content/assets/sons/…`; gravar `spec.sfx` mesclado.
2. Importar/indexar as músicas categorizadas no manifesto e ligar o seletor por categoria no `montar` (grava `spec.music` com a regra de duração).
3. Tags de intenção (`music_mood`, `payoff_type`) no schema/prompt do momento do swarm, default neutro — o resolver consome, a IA não escreve segundos.
4. Pré-voo: listar cues com motivo e validar bounds/densidade/formato único (`app/factories/edit/preflight.py`, via `audio_findings`).
5. Piloto: variante nova sobre `podcasts/cheio/limpa` com o resolver ligado; validar 1 clipe ponta a ponta **sem tocar `graph.py`**.

### 18.4 Fora de escopo (YAGNI) e gatilhos para revisitar

Beat-sync/BPM, loop (`-stream_loop`) no engine, migração para `music_bed`/`sfx_cues`, IA com timestamps livres, SFX semântico por palavra (humor/ironia da fala) e loudness individual por faixa além do loudnorm final. Revisitar loop se as trilhas categorizadas forem sistematicamente curtas; migrar de formato só com suíte golden própria.

### 18.5 Critério de pronto do piloto

`assets-check` verde; spec congelado com `spec.music`/`spec.sfx` gerados pelo resolver; pré-voo listando cues coerentes com hook/B-roll/payoff; 1 clipe piloto renderizado e aprovado pelo usuário (a aprovação continua só do usuário — D16/R17).
