# PRD — Contexto de campanha: um comando e quatro markdowns derivados

**Arquivo:** `docs/prds/campaign-context/prd.md`
**Status:** proposto, aguardando OK
**Data:** 2026-12-09
**Documentos irmãos:** `plano-implementacao.md`, `gates.md`, `elicitacao-log.md`
**Relação com PRDs anteriores:**
- **Lê, não escreve**, os contratos de `effects-library/prd.md` (§11 assets por episódio, §12 `clip-review/1`, §13 layout `NNN Título/_fontes/<v>/`, R1 "só o usuário aprova") e de `post-json/prd.md` (§7.1 `_fontes/post.json`, §7.5 stale). Onde esses PRDs ainda não foram implementados, a etapa aparece como "n/d" no checklist, nunca inventada.
- **Tolera** a troca de fases de `swarm-simplificacao/prd.md` (proposto em paralelo, rev. 2: tira `moment_finder`, portão `critic` e vereditos, cria `pool/1` e nota 0-10): a leitura de runs é por adaptador por `schema` e schema desconhecido vira AVISO, não quebra; a etapa "seleção" só se aplica a run que tem portão (`aplica:` no `etapas.yaml`).
- **CONFLITA** com `swarm-simplificacao/prd.md` rev. 2 (RF8, §7.3): os dois PRDs querem escrever **`documentos/moments.md`**, com semânticas diferentes (lá: último run de cada episódio, ordenado por nota, escrito por `swarm run`; aqui: todos os runs deduplicados, com estado usado/rejeitado/livre). Até a decisão Q10, o RF4 garante que nenhum dos dois apaga o arquivo do outro (sem o marcador deste PRD, `context` não sobrescreve e avisa `arquivo_humano`).
- **Substitui com o tempo** o "Próximo comando sugerido" de `clippia status` (`app/factories/status/cli.py:75-83`) e a varredura de `clippia runs`. Os dois continuam existindo até a pergunta Q6.
- **Restrição do usuário (2026-12-09): "tudo desacoplado".** `context` é uma factory própria que depende **só de `core`**; lê o estado por portas de leitura próprias (uma por fonte, contrato = arquivo + schema versionado); as etapas do checklist são **dados** (`etapas.yaml`); os renderers são puros sobre o modelo `context/1`. Onde este PRD cita lógica de outra factory (`edit/review.py`, `campaign/tracking.py`, `swarm/runner.py`), é para dizer **o que** o leitor próprio replica e qual teste de contrato pega a divergência, nunca para importar. Ver §7.1, §7.3, §7.6 e o mapa em §7.14.

Legenda: **[V]** verificado (arquivo:linha, comando, ou leitura de campanha real) · **[M]** medido com script de leitura (somente leitura; scripts no scratchpad da sessão) · **[H]** hipótese a confirmar.
Campanhas lidas (nada escrito): `Cortes\podcast\double-coverage\david-benavidez` (1 episódio `benavidez`) e `content\podcast\double-coverage\campanhas\shannon-briggs` (legado; é para onde o apelido `shannon-briggs` resolve [V] `settings/campaigns.yaml`).

---

## 1. Problema

Um agente que abre uma campanha não sabe o que já foi feito. Os momentos achados ficam espalhados em 13 pastas de run com ids que colidem e repetem, o estado dos clipes fica em 6 tipos de arquivo por pasta, os assets em outro manifesto, e o único "próximo passo" que existe (`clippia status`) está errado para campanhas do swarm. O usuário quer **um comando** que recalcula tudo das fontes da verdade e **poucos markdowns em `documentos/`** que digam: o que existe, o que falta e qual é o próximo comando exato. O primeiro uso é o **primeiro run do agente**: vídeo baixado e transcrito, o agente roda um comando, lê `checklist.md` e sabe o que fazer.

### 1.1 Estado atual

| Peça | Onde mora | Evidência |
|---|---|---|
| `clippia status` | `factories/status/cli.py`: transcrição, 5 runs mais recentes por mtime (l.42), 5 primeiros clipes (l.52-71), próximo comando (l.75-83) | [V] |
| `clippia runs` | `factories/runs/cli.py`: estágio = `moments.json`/`llm_raw`/`llm_input` (l.124-130); não conhece fases do swarm | [V] |
| `clippia swarm-status` | `swarm/runner.py:381-404`: estado por fase de **um** run (feita/desatualizada/bloqueada, portão) via `fingerprint` | [V] |
| Momentos | `.clippia/runs/<run>/`: `candidate_pool.json` (`cp###`), `critic.json` (`k###` ou `cp###`, `verdict`), `fit.json`, `moment_finder.json` (`clusters`), `critic.approved.json` (ids aprovados no portão), `moments.json` | [V] leitura dos 13 runs |
| Clipes | `cortes/<NNN Título>/` (novo) ou `cortes/C##`/`cuts/C##` (legado); `_fontes/<v>/{clip.json,saida.json,review.json,score.json}`, `preflight.md`, `clip-ai-draft.json`, `post.md` | [V] `core/cliplayout.py:171-216` |
| Assets | `assets/<ep>/broll/` + `_manifest/manifesto.json` (`episode-assets/1`, `usado_em`) + `<arquivo>.meta.json` (`video-meta/1`, `visual.acao/logos/pessoas`) | [V] `cliplayout.py:412-453` |
| Postado | `documentos/tracking.md` (`tracking/1`, `PlatformPost.status`); legado: `avaliacao/publicados.csv` | [V] `campaign/models.py:28-52`; arquivo do shannon legado |
| Rejeição do usuário | `critic.approved.json` (o que **não** entrou no portão), `avaliacao/rotulos.jsonl` (nota 0/1/2, julgamento cego), `runs/erros.jsonl` (`errors/1`), `exclusoes.json`, `review.json` rejeitado | [V] |
| Escrita atômica | `core/atomicio.write_text` (`.tmp` + `os.replace`, `newline="\n"`) | [V] `atomicio.py:13-17` |

### 1.2 Defeitos (medidos nas campanhas reais)

| # | Defeito | Evidência |
|---|---|---|
| P1 | **Momentos repetidos entre runs.** Benavidez: 49 registros de momento em 4 runs úteis viram **19 momentos únicos**; shannon-briggs: 85 registros em 7 runs viram **27**. 8 spans idênticos repetidos só no Benavidez. | [M] `dedup.py`, `chrono_s.py` |
| P2 | **Ids colidem.** `k001` existe nos runs `012041` e `012102` com momentos diferentes; dentro de um run, o candidato `k001` carrega `moment.id = m002`, e o assemble renumera de novo para `m001`. Três espaços de id (`k/cp`, `m` do finder, `m` do assemble) | [V] `critic.json` de `20261206-012102_swarm`; `assemble.py:23` |
| P3 | **`moments.json` do swarm é sobrescrito.** O assemble grava `moments.json` (`moments/1`) por `_files` e, na linha seguinte, o runner grava o envelope da fase `moments` no **mesmo nome**. O arquivo final só tem `{"ids": [...]}`; `clippia clip --moment m001 --run 20261206-012102_swarm` lê `["moments"]` e quebra | [V] `runner.py:149-150, 478-484`; `swarm.json` fase `moments`; `edit/cli.py:70` |
| P4 | **Todos os runs usam a transcrição antiga.** Os 13 runs do Benavidez têm `units_sha1 = 46dd2d43…` = `benavidez.v1.json`; a atual é `78b5d12c…`. Das 399 unidades antigas, só **44** têm o mesmo início na nova (ex.: `u0302` = 1236,5 s antes, 1111,4 s agora). Um `--moment` (que resolve `u_start/u_end` no índice ATUAL, `edit/cli.py:83-86`) corta o trecho errado sem aviso | [M] `stage_key` read-only nos 3 arquivos de `transcricao/`; caches `units/46dd…json`, `78b5…json` |
| P5 | **9 de 13 runs não têm momento.** 2 vazios, 5 só com `episode_map`, 2 com `candidate_pool` vazio (`n=0`); 1 parado no portão sem aprovação (`034338`, 2 candidatos) | [M] `ids.py` |
| P6 | **`status` sugere o comando errado.** Para o Benavidez (só swarm) ele testa `llm_input_*.md` (l.78) e manda `llm-prepare`; nunca sugere `swarm-run`, pré-voo, render ou review. E **escreve** caches (`transcript_health.load` → `units_for` → `write_json`) | [V] `status/cli.py:32,78`; `transcript_health.py:291-325`; `stage.py:56-66` |
| P7 | **Versão final indeterminada.** Benavidez: 15 MP4; só 4 têm `saida.json` ligado à letra do MP4 (001 `s`, 008 `c/d/e`). O 002 tem 8 MP4 e 0 `saida.json`. A migração espalhou artefatos de uma saída em pastas de "versão" que são pedaços do nome (`_fontes/plus/`, `_fontes/png/`, `_fontes/m/simple-plus.filter.final.txt`) | [M] `clips.py`; `cortes/017 …/_fontes/` |
| P8 | **Ligação clipe→momento perdida.** `clip.json.ai_draft.run` grava o **nome da campanha**, não o run (`"run": "david-benavidez"`); 005 e 008 dizem `candidate: k001` de runs diferentes | [V] `creator.py:624`; `cortes/005…/_fontes/a/clip-ai-draft.json` |
| P9 | **Mesmo momento em 2 clipes sem ninguém notar.** 005 e 016 caem no mesmo momento (GGG aos 15); 002 e 015 também | [M] sobreposição em segundos |
| P10 | **Pré-voo só em markdown.** 14/15 pastas têm `preflight.md`; ERRO/AVISO só existem como linhas `- **ERRO** \`codigo\`` na seção "Achados determinísticos". 7 rascunhos sem MP4 têm ≥ 1 ERRO | [M] `state.py` |
| P11 | **Manifesto de assets incompleto e divergente.** 9 itens, todos com `usado_em`; só 5 são citados (`asset:<sha12>`) em algum `clip.json`; só 1/9 tem `meta.json` no manifesto do episódio; 3 `meta.json` ficaram em `cortes/assets/_manifest/` | [M] |
| P12 | **Legado invisível.** `scan_clips` monta `root/"cortes"` direto (`cliplayout.py:346`) e ignora `cuts/`; o shannon-briggs legado (11 clipes em `cuts/`) aparece como "nenhum clipe" | [V] |
| P13 | **`documentos/` de campanha legada = raiz da campanha em `content/`** (`paths.py:120-123`), que é somente leitura. Gerar `.md` "em documentos" no shannon-briggs escreveria em `content/` | [V] |
| P14 | **`tracking.md` com dado suspeito.** Benavidez: só cabeçalho, `pasta_base` aponta para `…\campanhas\david-benavidez` (não existe). `Cortes\…\shannon-briggs\documentos\tracking.md`: URLs `…/C14abc`, `…/C17future` e datas depois de hoje | [V] |
| P15 | **O estado está acoplado a internos.** `status` importa `factories.edit.review` (l.55) e `transcript_health` (que roda estágio e grava); `runs` não conhece o swarm. Qualquer refatoração de outra factory quebra o diagnóstico | [V] `status/cli.py:30-31,55` |

### 1.3 Achados colaterais (fora do escopo; para o usuário decidir)
1. P3 (`moments.json` sobrescrito): renomear a fase para `assemble` ou o arquivo `_files` para outro nome; hoje `clip --moment` com run do swarm não funciona.
2. P4: `clip --moment` deveria recusar run com `units_sha1` ≠ atual (ERRO) em vez de cortar trecho errado.
3. P8: `creator.py:624` deveria gravar o nome do run (`ctx.run_dir.name`).
4. P12: `scan_clips`/`iter_clip_folders` deveriam usar `Campaign.cortes` (entra na F0 deste plano porque o leitor de clipes depende; é mudança em `core`).
5. P7/P11: dados migrados com versões espalhadas e `usado_em` divergente: só relatório.

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | Um comando (`clippia context`) dá ao agente o próximo passo certo | G-FONTE: em 8 fixtures de estado, o próximo comando bate com o esperado |
| O2 | Momentos únicos, com id estável entre execuções | G-DEDUP; Benavidez 49→19 e shannon 85→27 com o limiar escolhido |
| O3 | Saída barata para modelo pequeno | G-TOKENS: stdout ≤ 1 500 tok; `checklist.md` ≤ 2 500 tok no Benavidez (tokens = ⌈bytes/3,5⌉) |
| O4 | Derivado, nunca editado: mesma entrada ⇒ mesmos bytes | G-GOLDEN, G-DETERMINISMO |
| O5 | Não escreve fora de `documentos/` (e nunca em legado) | G-SEMESCRITA |
| O6 | Avisa o que está velho ou quebrado (P3, P4, P7, P9, P11, P14) | G-STALE |
| O7 | Funciona nos dois layouts e com 2 episódios | G-LEGADO, fixture com 2 lives |
| O8 | Desacoplado: só `core`; etapa nova = editar `etapas.yaml`; leitor quebrado degrada | G-ARQ (imports), G-ETAPA (diff só no yaml), G-DEGRADA (leitor que levanta ⇒ AVISO, exit 0) |

## 3. Não-objetivos

- **Consertar** os defeitos P3, P4, P7, P8, P11, P12 nos dados ou no código de outras factories. O contexto **detecta e avisa**; os consertos vão para §1.3 e para o usuário decidir.
- Checklist mantido à mão; `CONTEXT.md` único gigante; banco de dados (ver §6).
- Chamar LLM, rodar render, calcular sha1 de MP4 com cache persistente.
- Escrever em `.clippia/`, `cortes/`, `bruto/`, `assets/`, `content/`.
- Integração com Postiz: não existe código [V `grep -ri postiz app` = 0]; a etapa "rascunho no Postiz" sai como "n/d" até a H5 do effects-library.
- Substituir `swarm-status` (detalhe de fase de um run) ou `campaign-tracking` (métricas).
- Ler as fichas `episode_map.stories` como momentos (são hipóteses de história sem voto; ver Q7).

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Agente novo (inclusive modelo pequeno) | 1 comando, 1 arquivo curto, 1 próximo comando copiável | ler 13 runs; adivinhar run/momento; rodar `clip-review`/`gatilhos-approve` |
| Usuário | ver no Explorer o que falta, sem abrir JSON | ter um `.md` seu sobrescrito |
| Revisor Opus | provar que o `.md` bate com o disco | aceitar "parece certo" |

## 5. Requisitos

### 5.1 Funcionais
| ID | Requisito |
|---|---|
| RF1 | `clippia context --campaign C [--episode E] [--no-write] [--check]` recalcula tudo das fontes e (re)gera `documentos/{checklist,moments,clips,assets}.md`. `--json` devolve `context/1` em `dados`. Sem `--episode` com 2+ lives: cobre **todas** (ver Q2) |
| RF2 | Nenhuma flag muda diretório. Destino = `Campaign.documentos` (de `settings/paths.yaml`) |
| RF3 | Campanha fora de `roots.saida` (legado em `content/`) ⇒ não escreve, imprime, AVISO `legado_somente_leitura` |
| RF4 | Arquivo de destino existente sem o marcador `GERADO por clippia context` na 1ª linha ⇒ não sobrescreve aquele arquivo, AVISO `arquivo_humano` |
| RF5 | Escrita atômica (`atomicio.write_text`); se o conteúdo é igual ao do disco, não escreve (0 escrita, mtime intacto) |
| RF6 | `--check`: não escreve; exit 1 se algum `.md` difere do que seria gerado (para hook/CI) |
| RF7 | `clippia moment show <id> --campaign C` mostra um momento (membros, segundos, partes, clipes, rejeições) e o comando seguro (`--segs` em segundos) |
| RF8 | Próximo comando: exato, copiável, com `--campaign`/`--episode` preenchidos; ação humana marcada `[usuário]` e nunca executável pela IA (R1) |
| RF9 | Zero LLM, zero rede, zero ffmpeg |
| RF10 | Factory própria `app/factories/context/` (`factory.json` + `cli.py`); importa só `core`, stdlib e `yaml`. Proibido importar `factories.*` (edit, agents/swarm, moments, download, campaign, status, runs, stages, assets…) |
| RF11 | Uma **porta de leitura** por fonte (`leitores/*.py`); contrato: arquivo(s) + lista de `schema` aceitos → dataclass. Formato desconhecido ou exceção ⇒ `Leitura(ok=False, aviso=…)`; o fato vira `desconhecido` e a etapa sai ⚠ "não verificável", nunca traceback |
| RF12 | Etapas do checklist em `app/factories/context/etapas.yaml` (id, rótulo, nível, fato, condição, bloqueia, quem, próximo comando como modelo). O avaliador é genérico; nenhuma etapa é `if` no código |
| RF13 | Renderers (`render.py`) recebem só o dict `context/1` e devolvem texto; não importam leitores nem `core.paths` |
| RF14 | Nada de campanha, marca, esporte ou nome de pessoa em código ou em `etapas.yaml`; tudo que varia por campanha vem de `documentos/`/`.clippia/campanha.json` lidos por porta |

### 5.2 Não funcionais
- Camadas: `cli → factories/context → core`. Nenhuma outra factory é importada (RF10); a equivalência com a lógica dos donos (review, tracking, aprovação do portão) é garantida por **testes de contrato** em `app/tests/`, que podem importar os dois lados.
- Leitura defensiva: JSON ilegível, schema desconhecido, pasta faltando ⇒ AVISO com caminho, nunca traceback.
- Desempenho: ≤ 10 s no Benavidez (688 arquivos fora de `bruto/`, 15 MP4 = 316 MB [M]); o maior custo é o sha1 dos MP4 para "aprovação desatualizada" (só quando há `review.json`).
- Ordem determinística em tudo (ordenar por chave explícita; nunca por mtime, exceto onde dito); sem relógio no `.md`.
- LF puro nos arquivos gerados e nos goldens (`.gitattributes`, ver §7.10).

## 6. Alternativas e escolha

| Critério (peso) | A: checklist à mão | B: `CONTEXT.md` único | C: SQLite em `.clippia/` | D: só stdout | **E: comando + 4 md derivados** |
|---|---|---|---|---|---|
| Fica certo sozinho (5) | 1 (apodrece) | 5 | 5 | 5 | 5 |
| Custo de leitura p/ modelo pequeno (4) | 3 | 1 (tudo junto, > 5k tok) | 2 (precisa de SQL) | 4 | 5 (lê só o checklist) |
| Visível ao usuário no Explorer (3) | 5 | 4 | 1 | 1 | 5 |
| Determinismo/teste por golden (3) | 1 | 4 | 3 | 4 | 5 |
| Não cria fonte da verdade nova (4) | 1 | 5 | 1 (vira cache a invalidar) | 5 | 5 |
| **Total** | 33 | 67 | 46 | 70 | **95** |

D cai porque o usuário pediu arquivos e porque um subagente sem shell não lê stdout. B cai pelo custo: o agente só precisa do checklist em 90% das vezes. C cria um segundo estado que pode divergir do disco.

## 7. Solução escolhida

### 7.1 Visão (desacoplada)

```
app/factories/context/                      (importa só core + stdlib + yaml)
  factory.json            {"nome": "context", "camada": "diagnostico", "comandos": ["context", "moment"]}
  cli.py                  argparse, escrita atômica, --check, --json; única peça com I/O de escrita
  leitores/               PORTAS DE LEITURA, uma por fonte; cada uma: ler(campanha) -> Leitura[T]
    fontes.py             documentos/fontes.yaml + bruto/            (core.sources)
    transcricao.py        transcricao/<ep>.json|.wav|.aligned.json, .clippia/transcript_health/<ep>.json,
                          .clippia/cache/stages/units/<k16>.json (só leitura; source_sha1)
    runs.py               .clippia/runs/*/ ; adaptadores por schema: swarm_phase/1-2 × {finder/2, candidate_pool/1,
                          critic/3, fit/1, assemble/1}, moments/1, swarm_approval/1, swarm_run/1, swarm_make/1
    clipes.py             cortes/ via core.cliplayout (novo e legado), clip/1, saida/1, preflight.md, score.json
    review.py             _fontes/**/review.json (clip-review/1)
    post.py               _fontes/post.json (post/1) e post.md legado
    tracking.py           documentos/tracking.md (tracking/1); avaliacao/publicados.csv (legado)
    assets.py             assets/<ep>/_manifest/manifesto.json (episode-assets/1), *.meta.json (video-meta/1)
    rejeicoes.py          avaliacao/rotulos.jsonl, runs/erros.jsonl (errors/1), .clippia/exclusoes.json (exclusoes/1)
    config.py             .clippia/campanha.json (só `sinais.ativado`), documentos/gatilhos.yaml (presença)
  fatos.py                Leituras -> dicionário plano de FATOS (ex.: "ep.transcricao.json" = true)
  momentos.py             dedup + identidade (puro, sobre registros do leitor runs)
  etapas.yaml             DADOS: etapas, condições sobre fatos, quem, modelo do próximo comando
  avaliador.py            genérico: etapas.yaml × fatos -> estados ✔/✘/⚠/n/a/? + próximo
  modelo.py               monta o dict context/1 (schema em schemas/context-1.schema.json)
  render.py               context/1 -> 4 strings markdown (puro; não importa leitores nem core.paths)
                                   ↓
                    documentos/checklist.md · moments.md · clips.md · assets.md
```

Contrato de cada porta: `Leitura[T] = {ok: bool, valor: T | None, schemas_vistos: [..], avisos: [{codigo, caminho, msg}]}`. Schema fora da lista aceita ⇒ `ok=False`, aviso `formato_desconhecido` com o schema lido. Exceção dentro do leitor ⇒ capturada **pelo chamador** (`fatos.py`), aviso `leitor_falhou` com o nome do leitor; os fatos daquele leitor ficam `desconhecido`; as etapas que dependem deles saem `?` com o motivo. O comando termina com exit 0 (só `--check` usa exit 1).

### 7.2 Protocolo do primeiro run do agente

1. `clippia context --campaign <c> --compact` (sempre; nunca confiar num `.md` sem rodar antes).
2. Ler `documentos/checklist.md` (só ele). A 3ª linha é o **próximo comando**.
3. Se o próximo é `[usuário]`, parar e pedir ao usuário citando o comando. Senão, rodar o comando (com `/clippia`; se for render, antes `/clip-preflight`).
4. Para escolher momento: `documentos/moments.md`; detalhe: `clippia moment show <M##> --campaign <c>`; texto: `clippia words INI FIM --campaign <c>`.
5. Depois de qualquer comando que muda estado, voltar ao passo 1.

**Proposta de texto** (só com OK do usuário; AGENTS.md §0 ganha 1 linha, skill `/clippia` ganha 1 linha na tabela):
> AGENTS.md §0: "Ao entrar numa campanha: `clippia context --campaign <c> --compact` e leia `documentos/checklist.md` (gerado; não edite). O próximo comando está na 3ª linha; `[usuário]` = peça ao usuário."
> Skill `/clippia`, Mapa de comandos, 1ª linha: "| Onde estou / o que falta | `clippia context --campaign <c> --compact` → `documentos/checklist.md` |"

### 7.3 Portas de leitura: fonte da verdade → fato

| Fato (exemplos) | Porta | Fonte e schema aceito | Regra (replica, sem importar) |
|---|---|---|---|
| `ep.lista`, `ep.<e>.fonte_declarada` | `fontes` | `documentos/fontes.yaml` via `core.sources` | sem arquivo: id padrão + AVISO `sem_fontes_yaml` |
| `ep.<e>.download` | `fontes` | `bruto/<arquivo>` | existe |
| `ep.<e>.transcricao`, `.wav`, `.alinhado` | `transcricao` | arquivos em `transcricao/` | existem |
| `ep.<e>.saude` | `transcricao` | `.clippia/transcript_health/<ep>.json` (`transcript_health/1`) | **só o arquivo**; nunca `transcript_health.load` (grava). Ausente ⇒ `desconhecido` |
| `ep.<e>.units_atual_sha1` | `transcricao` | sha1 de `transcricao/<ep>.json` (`core.hashing`) | comparado ao `source_sha1` do cache `units/<units_sha1[:16]>.json` de cada run. Sem cache ⇒ `desconhecido` (não usa `core.stage`, cujo spec fica em `factories.stages`) [M: 46dd…→`6ca31f2a` = v1; atual `19df0c7f`] |
| `ep.<e>.sinais_ligado` | `config` | `.clippia/campanha.json` | `sinais.ativado` falso/ausente ⇒ etapa n/a |
| `ep.<e>.runs.*`, registros de momento | `runs` | §7.1, ordenados pelo **nome** | classificação §7.4.1 |
| `ep.<e>.portao_aprovado` | `runs` | `critic.approved.json` (`swarm_approval/1`) | válido se `data_sha1` = o de `critic.json` (mesma regra de `runner.approval`, `runner.py:291-297`) |
| `clipe.<n>.*` | `clipes` | `core.cliplayout` sobre `Campaign.cortes` (requer F0, P12); `clip/1`, `saida/1` | versão final §7.5 |
| `clipe.<n>.preflight_erros` | `clipes` | `preflight.md` mais recente; seção "Achados determinísticos": `^- \*\*(ERRO\|AVISO)\*\* \`(\w+)\`` | seção ausente ⇒ `preflight_ilegivel` |
| `clipe.<n>.score` | `clipes` | `score.json` / `<rn>.score.json` da versão final | existe |
| `clipe.<n>.review` | `review` | `review.json` (`clip-review/1`) | `atual.estado`; `desatualizado` se sha1 do MP4 ≠ `mp4_sha1` (regra de `edit/review.py:243-246`) |
| `clipe.<n>.post` | `post` | `_fontes/post.json` (`post/1`) | `post_ok` se schema aceito e `base.clip_json_sha1` = sha1 do clip.json vigente; antes do post-json, `post.md` = `legado` |
| `clipe.<n>.postado` | `tracking` | `documentos/tracking.md` (`tracking/1`: frontmatter + `## C## — …` + tabela `\| plataforma \| status \|`); legado `publicados.csv` | qualquer linha `posted` |
| `asset.*` | `assets` | `manifesto.json` (`episode-assets/1`), `*.meta.json` (`video-meta/1`) | `usado_em` recalculado por `asset:[0-9a-f]{12}` nos `*clip*.json` |
| rejeições | `rejeicoes`, `runs`, `review` | §7.4.5 | |

Cada porta declara `SCHEMAS = {...}` e tem fixture própria (um arquivo bom, um com schema desconhecido, um corrompido). As três regras replicadas (portão, review desatualizado, tracking) ganham **teste de contrato** em `app/tests/test_context_contratos.py`, que importa a porta **e** o dono (`swarm.runner.approval`, `edit.review.gerar_revisoes`, `campaign.tracking.TrackingFile`) e compara a saída na mesma fixture: se o dono mudar a regra, o teste quebra; a factory continua sem importar o dono.

### 7.3b Etapas como dados (`etapas.yaml`)

```yaml
schema: context-etapas/1
# condicoes: vocabulário fechado do avaliador: existe, igual, em, min, todos, algum, nao
etapas:
  - id: transcricao
    nivel: episodio            # campanha | episodio | clipe
    rotulo: transcrição
    ok:   {todos: [{fato: "ep.{e}.transcricao", igual: true}, {fato: "ep.{e}.wav", igual: true}]}
    bloqueia: true
    quem: ia
    proximo: "clippia transcribe --campaign {c} --episode {e}"
  - id: alinhamento
    nivel: episodio
    rotulo: alinhamento
    ok: {fato: "ep.{e}.alinhado", igual: true}
    bloqueia: false            # opcional: aparece, nunca vira "próximo" sozinho
    quem: ia
    proximo: "clippia align --campaign {c} --episode {e}"
  - id: sinais
    nivel: episodio
    aplica: {fato: "ep.{e}.sinais_ligado", igual: true}     # falso => n/a
    ok: {fato: "ep.{e}.sinais", igual: true}
    quem: ia
    proximo: "clippia signals --campaign {c} --episode {e}"
  - id: review
    nivel: clipe
    rotulo: review
    depende_de: [render]
    ok: {fato: "clipe.{n}.review", em: [aprovado, postado]}
    alerta: {fato: "clipe.{n}.review", em: [desatualizado]}
    bloqueia: true
    quem: usuario              # R1: o checklist imprime "[usuário]" e o agente NÃO roda
    proximo: "clippia clip-review --campaign {c} --clip {n} --saida {saida} --estado aprovado|rejeitado"
```

Avaliador (`avaliador.py`, genérico): para cada etapa e cada alvo do nível, expande `{c} {e} {n} {saida}` a partir do modelo, avalia `aplica` → `ok` → `alerta`; fato `desconhecido` ⇒ `?`. Próximo comando = primeira etapa `bloqueia: true` não-ok na ordem do arquivo × (episódio, clipe). O avaliador não conhece nenhum `id` de etapa: adicionar, tirar ou reordenar etapa é editar o yaml (G-ETAPA). Fatos novos exigem porta nova ou campo novo de porta (isso é código, de propósito: o fato tem schema). Validação do yaml na carga: `id` único, `nivel` válido, `fato` existente no catálogo de fatos declarado pelas portas, chaves desconhecidas = ERRO de carga (o comando imprime o erro e sai 2; é defeito do repositório, não da campanha).

### 7.4 Momentos

**7.4.1 Classificação de run** (por arquivos presentes, sem relógio): `vazio` (0 arquivos) · `so_mapa` (só `episode_map`) · `so_finder` (`moment_finder` sem `critic`) · `sem_candidatos` (pool/finder com 0) · `no_portao` (`critic.json` sem aprovação válida) · `aprovado` (aprovação válida) · `com_make` (`resultado.json`) · `legado_llm`/`legado_find` (`moments.json` `moments/1`) · `desconhecido` (schema não lido: AVISO). Episódio do run: `run.json.episode`; senão `units_sha1` comparado com `stage_key` de `<ep>.json` e `<ep>.v*.json`; senão, campanha de 1 live ⇒ essa, com AVISO `run_episodio_inferido`.

**7.4.2 Registro.** Um registro por (run, id do candidato), pegando o estágio mais avançado: `critic` > `fit`/`moments/1` > `candidate_pool` > `moment_finder.clusters`. Campos: `start`/`end` **em segundos** (o próprio `moment.start/end` do run), `u_start/u_end`, `parts`, `title`, `hook`, `category`, `votes`, `verdict`, `retention.score`, `units_sha1`.

**7.4.3 Dedup (algoritmo e limiar).**
- Processa os registros em ordem **cronológica**: (nome do run, prioridade do estágio, id). Ligação **completa**: o registro entra no primeiro grupo em que a sobreposição com **todos** os membros é ≥ 0,6; senão abre um grupo novo. Sobreposição = `|A∩B| / min(|A|,|B|)` em segundos, só entre registros do **mesmo episódio**.
- **Segundos, não unidades:** unidades mudam com a transcrição (P4: 44/399 mantidas); segundos do vídeo não.
- **Por que 0,6 e ligação completa** [M]: grupos únicos por limiar, segundos, ligação completa: Benavidez 0,4/0,5/**0,6**/0,7/0,8 → 19/19/**19**/20/21; shannon 27/27/**27**/27/30. Patamar estável de 0,4 a 0,6 nas duas: 0,6 é o topo do patamar (separa mais, sem quebrar duplicata real). Ligação simples encadeia trechos vizinhos (shannon: 23 grupos a 0,5, junta "Foreman picked Briggs" com "The Foreman Punch", sobreposição 0,52); IoU é instável (Benavidez 24→34 entre 0,5 e 0,9) e separa duplicatas reais ("Lennox regret", sobreposição 0,67 mas IoU 0,24-0,32).
- O `moment_finder.cluster` usa 0,5 sobre unidades **dentro** de um run (`moment_finder.py:28`); aqui o problema é **entre** runs e transcrições, por isso a regra própria.

**7.4.4 Identidade estável.** Id canônico = âncora = primeiro registro do grupo na ordem cronológica: `<run>/<id>` (ex.: `20261206-012041_swarm/k001`). Apelido curto `M01…` = ordem de criação do grupo. **Estável por construção** [M]: runs novos são processados depois, então só acrescentam membros ou grupos; provado nos dois casos removendo os últimos runs um a um (`chrono.py`, "prefix-estavel=True"). Apagar um run antigo renumera os `M##`, e o contexto não tem onde lembrar a numeração anterior sem gravar estado. Por isso o `M##` é **apelido de exibição** (sempre impresso ao lado do canônico), `moment show` aceita os dois, e nenhum arquivo do sistema guarda `M##`.

**7.4.5 Estado do momento** (prioridade de cima para baixo):

| Estado | Regra |
|---|---|
| `usado: 008` (e estado do clipe) | algum clipe tem Σ\|seg ∩ momento\| / Σ\|seg\| ≥ 0,5 (segmentos do `clip.json`/`clip-ai-draft.json` vigente). Medido com o algoritmo final: 15/15 clipes do Benavidez ligam (10 com 1,0; mínimo 0,62 no 007); 13 dos 19 momentos usados, 6 livres (M03, M07, M09, M14, M16, M19) [M]. 2+ clipes ⇒ AVISO `momento_em_2_clipes` |
| `rejeitado_usuario` | fora do `critic.approved.json` válido do run da âncora; ou `rotulos.jsonl` nota 0 sobrepondo ≥ 0,5; ou `review.json` rejeitado com `compreensao`/`gancho`/`corte_emenda` no clipe que o usou |
| `excluido` | ≥ 0,5 dentro de `exclusoes.json.ranges` ou de trecho bloqueado em `erros.jsonl` |
| `rejeitado_ia` | todos os membros com `verdict = rejeitado` |
| `livre` | resto |

Atributo, não estado: `transcricao_velha` (units do registro ≠ atual) ⇒ o comando sugerido é `--segs` com segundos, nunca `--moment`.

Ordem em `moments.md`: livres primeiro; dentro, por `votos` máx desc, `retention.score` desc, `start` asc. Top 30; o resto em uma linha "+N (ver `clippia moment show`)".

### 7.5 Clipes

- **Versão final**, em ordem: `saida.json` com `promovida: true` → `review.json` aprovado mais recente (por `atual.em`) → maior `promoted_at` → (sem `saida.json`) MP4 mais novo por mtime com AVISO `final_por_mtime`. 0 MP4 ⇒ rascunho.
- **Estado do clipe** (o mais avançado verdadeiro): `rascunho_ia` (só `clip-ai-draft.json`) → `spec` → `preflight_erro`/`preflight_ok` → `renderizado` → `medido` (score) → `aprovado`/`rejeitado`/`desatualizado` (review) → `post_ok` → `postado`.
- Pastas `001`… com título `Clipe-NNN` são normais (o título congela, effects §13.4); não é aviso.

### 7.6 Etapas do checklist e próximo comando

Esta tabela é o **conteúdo inicial de `etapas.yaml`** (§7.3b), não código. Por episódio, depois por clipe (ordem: id do episódio, número do clipe). O **próximo comando** é o da **primeira** etapa `bloqueia: true` não-ok nessa ordem.

| Etapa | ✔ quando | Próximo se ✘ | Quem |
|---|---|---|---|
| fontes | `fontes.yaml` declara a live | editar `documentos/fontes.yaml` | usuário |
| download | arquivo existe em `bruto/` | `clippia download-episode --campaign C --url <link>` | usuário (AGENTS: só por pedido) |
| transcrição | `.json` e `.wav` | `clippia transcribe --campaign C --episode E` | IA |
| saúde | cache `ok`/`aviso` | `clippia transcribe --campaign C --episode E --repair-gaps` (e `--apply`) | IA |
| alinhamento | `.aligned.json` (opcional, nunca bloqueia) | `clippia align --campaign C --episode E` | IA |
| sinais | n/a se `sinais.ativado` falso | `clippia signals --campaign C --episode E` | IA |
| momentos | ≥ 1 run `aprovado`/`no_portao` com units **atual** | `clippia swarm-run --campaign C --episode E --new` | IA |
| seleção | portão aprovado | ler `critic.gate.md`; `clippia swarm-approve critic --campaign C --ids …` | usuário (Q5) |
| clipe | pasta com spec | `clippia clip --campaign C --episode E --segs a-b --name … --recipe podcasts/split --preflight-only` | IA |
| pré-voo | 0 ERRO | `/clip-preflight` no clipe | IA |
| OK do rascunho IA | (só com `ai_draft`) | pedir OK do usuário para renderizar | usuário |
| render | MP4 da versão final | `clippia render --campaign C --spec <clip.json> --recipe <r>` | IA |
| score | `score.json` | `clippia clip-score --campaign C --clip NNN` | IA |
| review | `review.json` aprovado e não desatualizado | `clippia clip-review --campaign C --clip NNN --saida <rn> --estado …` | **usuário (R1)** |
| post.json | `_fontes/post.json` válido (n/d antes do post-json F2) | `clippia post-build --campaign C --clip NNN` | IA |
| Postiz | n/d (sem integração) | — | — |
| postado | `tracking.md` `posted` | `clippia campaign-tracking …` | usuário |

### 7.7 Avisos (código fechado; ordenados por gravidade, depois código, depois alvo)

`runs_transcricao_velha` · `moments_json_sobrescrito` (P3) · `run_vazio`/`run_sem_candidatos` (agregados numa linha) · `portao_pendente` · `momento_em_2_clipes` · `final_por_mtime` · `review_desatualizado` · `clipe_sem_post_json` · `preflight_ilegivel` · `preflight_mais_velho_que_spec` (mtime; fraco, [H]) · `usado_em_divergente` · `asset_sem_meta` · `meta_orfao` · `tracking_pasta_base` · `arquivo_humano` · `legado_somente_leitura` · `run_episodio_inferido` · `formato_desconhecido` (porta não aceita o `schema` lido) · `leitor_falhou` (exceção capturada; nome da porta) · `json_ilegivel` · `units_nao_verificavel` (cache de units ausente). Avisos que dependem do relógio (datas futuras no tracking) saem **só no stdout**, nunca no `.md`.

### 7.8 Schema `context/1` (stdout `--json`, campo `dados`; trecho real do Benavidez)

```json
{
 "schema": "context/1",
 "campanha": "david-benavidez",
 "entradas_sha1": "<sha1 do conjunto de entradas>",
 "dados_ate": "2026-12-09T19:30:53",
 "proximo": {"comando": "clippia swarm-run --campaign david-benavidez --episode benavidez --new", "quem": "ia", "motivo": "13/13 runs usam a transcrição antiga (units 46dd2d43; atual 78b5d12c)"},
 "episodios": [{"id": "benavidez", "etapas": {"download": "ok", "transcricao": "ok", "saude": "ok", "alinhamento": "falta", "sinais": "na", "momentos": "velho", "selecao": "ok"},
   "runs": {"total": 13, "por_classe": {"vazio": 2, "so_mapa": 5, "sem_candidatos": 2, "no_portao": 1, "aprovado": 1, "com_make": 1, "so_finder": 1}}}],
 "momentos": {"registros": 49, "unicos": 19, "livres": 6, "itens": [{"m": "M01", "id": "20261206-012041_swarm/k001", "ep": "benavidez", "start": 1318.9, "end": 1419.1, "titulo": "Benavidez: GGG Tried To Kill Me At 15", "votos": 2, "membros": 6, "runs": 4, "estado": "usado", "clipes": ["005", "016"], "transcricao_velha": true}]},
 "clipes": [{"n": 8, "pasta": "008 Clipe-008", "layout": "novo", "final": {"versao": "e", "mp4": "simple-plus-e.mp4", "regra": "promoted_at"}, "estado": "renderizado", "preflight": {"erro": 1, "aviso": 9}, "score": false, "review": null, "post": "legado", "postado": false, "momento": "M05"}],
 "assets": [{"id": "asset:0508851fab4b", "ep": "benavidez", "arquivo": "anthony-joshua-knocks-out-jake-paul-…mp4", "acao": null, "logos": null, "usado_em_manifesto": ["017"], "usado_em_clip_json": []}],
 "avisos": [{"codigo": "runs_transcricao_velha", "nivel": "ERRO", "alvo": "benavidez", "msg": "13 runs / 49 momentos em units 46dd2d43; só 44/399 ids mantêm o tempo"}],
 "arquivos": {"checklist.md": "escrito", "moments.md": "igual", "clips.md": "escrito", "assets.md": "escrito"}
}
```
`dados_ate` = maior timestamp ISO **lido dentro** das entradas (`created`, `promoted_at`, `atual.em`), não o relógio. `entradas_sha1` = sha1 da lista ordenada de (caminho relativo, tamanho, sha1 do conteúdo para JSON/MD; tamanho+mtime para MP4).

### 7.9 Formato dos `.md` (exemplos com dados medidos do Benavidez, truncados)

Cabeçalho comum (1ª linha, igual em todos): `<!-- GERADO por clippia context (context/1) · entradas=<sha1[:12]> · dados_ate=<iso> · NÃO EDITE: rode `clippia context --campaign <c>` -->`. Sem relógio: duas execuções sobre o mesmo disco produzem os mesmos bytes. O "em <data>" pedido no rascunho vira `dados_ate` por isso.

**`checklist.md`** (meta ≤ 2 500 tok):
```markdown
<!-- GERADO por clippia context (context/1) · entradas=3f0c… · dados_ate=2026-12-09T19:30:53 · NÃO EDITE … -->
# Checklist · david-benavidez
Próximo: `clippia swarm-run --campaign david-benavidez --episode benavidez --new`
Motivo: 13/13 runs usam a transcrição antiga; os ids de unidade não valem mais.

## Avisos (6)
- ERRO runs_transcricao_velha: 49 momentos em units 46dd2d43 (benavidez.v1.json); atual 78b5d12c. Use `--segs` com os segundos de moments.md, nunca `--moment`.
- ERRO moments_json_sobrescrito: 20261206-012102_swarm/moments.json só tem ids (fase `moments` grava por cima).
- AVISO runs: 9/13 sem momento (2 vazios, 5 só mapa, 2 sem candidatos); 1 no portão (20261207-034338_swarm, 2 candidatos).
- AVISO momento_em_2_clipes: M01 → 005, 016 · M15 → 002, 015
- AVISO usado_em_divergente: 4/9 assets citados no manifesto e em nenhum clip.json
- AVISO tracking_pasta_base: documentos/tracking.md aponta para …\campanhas\david-benavidez (não existe)

## Episódio benavidez
| Etapa | | Evidência | Próximo |
|---|---|---|---|
| download | ✔ | bruto/raw.mp4 | |
| transcrição | ✔ | benavidez.json + wav | |
| saúde | ✔ | ok · fala 98% · perdida 23,8 s | |
| alinhamento | – | opcional, ausente | `clippia align --campaign david-benavidez --episode benavidez` |
| sinais | n/a | desligado em campanha.json | |
| momentos | ⚠ | 19 únicos, todos em transcrição velha | `clippia swarm-run … --new` |
| seleção | ✔ | portão aprovado em 20261206-012102_swarm | |

## Clipes (15)
| Clipe | Momento | Spec | Pré-voo | Render | Score | Review | Post | Postado | Próximo |
|---|---|---|---|---|---|---|---|---|---|
| 001 Henry Cejudo Sparred… | M04 | ✔ | ✔ 0/3 | ✔ s | ✘ | ✘ | legado | ✘ | `clippia clip-score --campaign david-benavidez --clip 001` |
| 002 Clipe-002 | M15 | ✔ | ✔ 0/7 | ⚠ 8 MP4, final por mtime | ✘ | ✘ | legado | ✘ | escolher a final: [usuário] |
| 005 Clipe-005 | M01 | IA | ✘ 1/7 | ✘ | | | | | `/clip-preflight` 005 |
| 008 Clipe-008 | M05 | ✔ | ✘ 1/9 | ✔ e | ✘ | ✘ | legado | ✘ | `/clip-preflight` 008 |
| … (11 linhas) |
```

**`moments.md`** (top 30):
```markdown
<!-- GERADO … -->
# Momentos · david-benavidez · 19 únicos de 49 registros em 4/13 runs
Limiar: sobreposição ≥ 0,6 em segundos (ligação completa). Detalhe: `clippia moment show M07 --campaign david-benavidez`.
⚠ Todos em transcrição velha: use `--segs INI-FIM` (segundos), não `--moment`.

| M | Início–fim (s) | Título | Votos | Runs | Estado | Id canônico |
|---|---|---|---|---|---|---|
| M07 | 754–797 | Benavidez: Bivol Won't Say My Name, I Hurt Him | 1 | 2 | livre | 20261206-012041_swarm/k007 |
| M09 | 842–902 | Benavidez: Fury Said Stop Joshua In 3, I'll Do It | 1 | 1 | livre | 20261206-012041_swarm/k009 |
| M01 | 1319–1419 | Benavidez: GGG Tried To Kill Me At 15 | 2 | 4 | usado: 005, 016 | 20261206-012041_swarm/k001 |
| … |
```

**`clips.md`**: uma seção por clipe, ≤ 8 linhas: pasta, layout, versões (letras), final e regra, momento (`M##` + canônico + sobreposição), pré-voo (códigos ERRO), score, review (estado e sha curto), post (`post.json`/legado/ausente), postado (plataformas), assets citados.

**`assets.md`**: uma linha por item do manifesto do episódio: `asset:<sha12>` · arquivo · o que mostra (`visual.acao` ou "sem meta.json") · logos (`visual.logos` ou "não revisado") · `ia_gerado` · usado em (clip.json) · usado em (manifesto) quando diverge. Rodapé: sons do episódio (`assets/<ep>/sons/`, 0 no Benavidez) e órfãos (`cortes/assets/_manifest/`: 3 `meta.json`).

### 7.10 Escrita, idempotência e Windows

- Ordem: calcula as 4 strings → compara com o disco → escreve só as diferentes, uma a uma, com `atomicio.write_text` (`.tmp` + `os.replace`). Falha no meio deixa arquivos antigos inteiros; a próxima execução conserta.
- `documentos/` não existe (campanha nova): cria só se a campanha está sob `roots.saida`.
- LF puro: `write_text(newline="\n")`; `.gitattributes` novo com `app/tests/golden/** -text` (hoje `core.autocrlf=true` e goldens saem `w/crlf` no checkout [V `git ls-files --eol`]). Comparação de golden em **bytes**.
- Trava: não usa o `.lock` da campanha; leitura concorrente com `swarm-run` é aceitável (o próximo `context` corrige). [H] arquivo aberto no editor do usuário: `os.replace` falha com WinError 5/32 ⇒ AVISO e segue.

### 7.11 Orçamento de tokens

Medida: `tokens = ceil(bytes_utf8 / 3,5)` (convenção do `icm-economia-tokens-prd.md` §2). Limites: stdout normal ≤ 1 500; `--compact` ≤ 6 linhas (já garantido por `output.resumo`, `output.py:58`); `checklist.md` ≤ 2 500 no Benavidez e ≤ 4 000 em fixture de 60 clipes (clipes `postado` viram uma linha agregada); `moments.md` ≤ 2 000. Medido por teste sobre os goldens.

### 7.12 Contratos com outros PRDs

| PRD | O que o contexto lê | Regra |
|---|---|---|
| effects-library §12 / R1 | `review.json` (`clip-review/1`) pela porta `review` (sem importar `edit/review.py`; teste de contrato) | contexto **nunca** sugere a IA rodar `clip-review`/`gatilhos-approve`: em `etapas.yaml` essas etapas têm `quem: usuario` e o teste G-R1 confere |
| effects-library §11 | manifesto do episódio, `usado_em` | recalcula e compara; não grava |
| effects-library §13 | `saida.json`, `_fontes/<v>/` | leitor duplo via `core.cliplayout` |
| effects-library §10 | `documentos/gatilhos.yaml` | presença = informativo no checklist da campanha |
| post-json §7.1/§7.5 | `_fontes/post.json` (`post/1`) pela porta `post` | antes da F2 de lá, "n/d"; depois, `post_ok` = schema aceito + `base.clip_json_sha1` igual; a validação completa (`post-check`) continua do dono e entra como **próximo comando**, não como import |
| swarm-simplificacao | `pool/1`, nota 0-10, fases novas; **dono disputado de `documentos/moments.md`** | adaptador por `schema`; desconhecido ⇒ AVISO; campos `nota`, `motivo`, `riscos` entram em `moments.md` como colunas quando existirem; dono do arquivo = Q10 |

### 7.13 `clippia moment show`

`clippia moment show <M##|run/id> --campaign C [--episode E]`: membros (run, estágio, id, veredito, votos), início–fim em segundos, títulos/ganchos distintos, `parts` convertidas para segundos com as unidades **do run** (cache `units/<units_sha1[:16]>.json`, só leitura; sem cache ⇒ mostra ids e avisa), clipes ligados, rejeições, e o comando seguro: `clippia clip --campaign C --episode E --segs 1318.9-1419.1 --name "…" --recipe podcasts/split --preflight-only`. Fica no grupo `moment` (subparser, como `swarm`) porque `show` já é comando do effects [V `test_cli_registry.py:24`]. É registrado pelo `register(sub)` da própria factory (`factory.json` declara `["context", "moment"]`); o único arquivo fora da factory que muda é a lista `COMANDOS_ANTIGOS` do `test_cli_registry.py`, que já exige isso de toda factory nova.

### 7.14 Como a restrição "tudo desacoplado" foi atendida

| Pedido | Onde no desenho | Prova |
|---|---|---|
| 1. Factory própria, só `core`; portas de leitura por fonte com contrato arquivo+schema → dataclass; degrada com AVISO | §7.1 (árvore e contrato `Leitura[T]`), §7.3 (10 portas, `SCHEMAS`), RF10-RF11 | G-ARQ (allowlist de imports), G-DEGRADA (porta que levanta e schema desconhecido ⇒ exit 0 + `?` + aviso) |
| 2. Etapas declarativas; adicionar etapa = editar arquivo; nada de campanha/marca/boxe no código | §7.3b, §7.6, RF12, RF14 | G-ETAPA (etapa de teste num yaml temporário aparece no checklist sem diff em `.py`), G-NEUTRO (varredura de termos proibidos em `factories/context/`) |
| 3. Renderers puros sobre `context/1` | §7.1 (`render.py`), RF13 | G-ARQ.3 (`render.py` não importa `leitores`/`core.paths`), G-GOLDEN (render de dict fixo) |
| 4. Registro via `factory.json` | §7.13 | `test_cli_registry` verde só com a lista de comandos acrescida |

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Próximo comando certo nas fixtures | 8/8 | F3 |
| Momentos únicos Benavidez / shannon | 19 / 27 (±0) | F2, F7 |
| Tokens stdout / checklist (Benavidez) | ≤ 1 500 / ≤ 2 500 | F4 |
| Execuções repetidas sem mudança | 0 bytes escritos, mtime intacto | F5 |
| Escrita fora de `documentos/` | 0 arquivos | F5, F7 |
| Tempo no Benavidez | ≤ 10 s | F7 |

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status |
|---|---|---|---|---|---|---|
| R1 | Agente confia no `.md` velho sem rodar o comando | 4 | 3 | 12 | protocolo §7.2 passo 1; `--check` para hook; cabeçalho com `entradas` | H |
| R2 | Sobrescrever `.md` do usuário com o mesmo nome | 5 | 2 | 10 | RF4 (marcador na 1ª linha) | V (desenho) |
| R3 | Escrever em `content/` legado | 5 | 2 | 10 | RF3 + G-SEMESCRITA | V |
| R4 | Dedup junta momentos distintos | 3 | 2 | 6 | ligação completa, 0,6, `moment show` lista membros | M |
| R5 | `M##` muda quando run antigo é apagado | 2 | 2 | 4 | canônico `run/id` sempre ao lado | M |
| R6 | Schema do swarm muda (swarm-simplificacao) | 3 | 4 | 12 | adaptadores por schema + fixture por schema | H |
| R7 | Ler `status` errado vira hábito (dois comandos) | 2 | 3 | 6 | Q6 | H |
| R8 | sha1 de MP4 lento em campanha grande | 2 | 2 | 4 | só com `review.json`; medir em F7 | M (316 MB) |
| R9 | Próximo comando sugere ação humana à IA | 5 | 2 | 10 | campo `quem`; teste que `clip-review`/`gatilhos-approve`/`download-episode` só aparecem com `[usuário]` | V (desenho) |
| R10 | Parser do `preflight.md` quebra se o texto mudar | 3 | 3 | 9 | `preflight_ilegivel`; Q4 propõe `preflight.json` | H |
| R11 | `documentos/` "só por comando explícito do usuário" (regra do template) | 3 | 5 | 15 | Q1: exceção escrita para os 4 derivados | H |
| R12 | Regra replicada (portão, review desatualizado, tracking) diverge do dono | 3 | 3 | 9 | testes de contrato que importam os dois lados (§7.3) | H |
| R13 | `etapas.yaml` vira linguagem de programação | 3 | 2 | 6 | vocabulário fechado de 7 condições; condição nova = mudança de código revisada | H |
| R14 | Dois escritores de `documentos/moments.md` (este PRD e swarm-simplificacao RF8) | 4 | 5 | 20 | Q10 (um dono); até lá RF4 impede sobrescrita mútua | V (os dois PRDs) |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | 4 derivados: checklist, moments, clips, assets | 1 arquivo; 6+ arquivos | o agente lê 1 (checklist); os outros são sob demanda |
| D2 | Recalcular sempre, sem cache | cache em `.clippia/` | G-SEMESCRITA; o custo medido cabe em 10 s |
| D3 | Dedup em segundos, ligação completa, 0,6, ordem cronológica | unidades; IoU; ligação simples | §7.4.3 (P4, números medidos) |
| D4 | Id = âncora `run/id`; `M##` só apelido | hash do span; id gravado em arquivo | hash muda quando o grupo cresce; gravar exige estado |
| D5 | Sem relógio no `.md`; `dados_ate` do conteúdo | data de geração | byte-idempotência (G-GOLDEN) |
| D6 | Clipe↔momento por sobreposição de segmentos | `ai_draft.run/candidate` | P8: o campo grava a campanha |
| D7 | Legado: só imprime | escrever em `content/` | regra dura |
| D8 | Etapa sem implementação = "n/d" | esconder a etapa | o agente precisa saber que não há o que fazer |
| D9 | Portas de leitura próprias + testes de contrato (restrição do usuário) | importar `edit.review`, `campaign.tracking`, `swarm.runner` | refatorar outra factory não pode quebrar o diagnóstico; a divergência aparece no teste, não em produção |
| D10 | Etapas em `etapas.yaml` com vocabulário fechado | `if/else` por etapa; DSL livre (expressões Python) | etapa nova sem código; vocabulário fechado evita `eval` e mantém o avaliador testável |
| D11 | Unidades atuais pelo `source_sha1` do cache de units | `core.stage.stage_key` | o spec do estágio vive em `factories.stages` (import proibido) |

## 11. Perguntas fechadas ao usuário (com recomendação)

| # | Pergunta | Recomendação |
|---|---|---|
| Q1 | Os 4 `.md` derivados podem ser escritos em `documentos/` por `clippia context` (exceção à regra "documentos/ só por comando explícito do usuário"), inclusive quando o agente roda o comando? | **Sim**, só esses 4 nomes, com marcador e RF4 |
| Q2 | Com 2+ lives, `context` sem `--episode` cobre todas (é visão, não escolha)? | **Sim**; os comandos sugeridos sempre trazem `--episode` |
| Q3 | Nomes: `checklist.md`, `moments.md`, `clips.md`, `assets.md`? | **Sim** (inglês, como os pedidos) |
| Q4 | O pré-voo passa a gravar também `preflight.json` (achados) ao lado do `.md`? | **Sim, depois**: fase opcional F-ext; até lá, parser do `.md` |
| Q5 | `swarm-approve` é ação só do usuário (como `clip-review`)? | **Sim**: o checklist marca `[usuário]` |
| Q6 | `clippia status` vira apelido de `context --no-write` depois da F7? | **Sim**, com 2 semanas de convivência |
| Q7 | Incluir as fichas `episode_map.stories` em `moments.md` como "ideias sem voto"? | **Não** nesta versão |
| Q8 | Os achados colaterais P3, P4, P8 viram correções separadas agora? | **Sim** P3 e P4 (corte errado silencioso); P8 junto |
| Q9 | Validar gerando os `.md` só em diretório temporário, ou pode escrever em `Cortes\…\david-benavidez\documentos\` na F7? | **Temporário** primeiro; `Cortes` só com seu OK explícito |
| Q10 | Quem é dono de `documentos/moments.md`: `swarm run` (swarm-simplificacao RF8) ou `clippia context`? | **`context`**: o swarm grava a nota e o motivo nos JSON do run (que ele já mantém, RF8 de lá) e termina imprimindo "rode `clippia context`"; o `context` é o único escritor do `.md` e junta todos os runs com dedup e estado, incluindo as colunas de nota/motivo/riscos do formato §7.3 de lá. Alternativa, se você preferir o swarm como dono: o arquivo deste PRD vira `documentos/momentos-estado.md` e lê o do swarm como mais uma fonte |

### Não verificado
- Comportamento em `Emiru/Fortnite` (67 pastas) e `financial-audit`; tempo de execução real (só estimado por tamanho).
- Se `os.replace` falha com o `.md` aberto no VS Code/Notepad no Windows (R1 de §7.10).
- Formato exato do `rotulos.jsonl` de campanhas novas (só o legado do shannon foi lido).
- Se `swarm-approve` sem `--campaign` resolve a campanha certa (não rodei comandos).
