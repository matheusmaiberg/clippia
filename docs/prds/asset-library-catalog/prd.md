# PRD — Catálogo único da biblioteca de assets (por sha1) + classificação por domínio

**Arquivo:** `docs/prds/asset-library-catalog/prd.md`
**Status:** fechado — implementado F0–F5 e auditado (revisão final 2026-12-12: G0–G5 PASS, 0 BLOCKER; Q1–Q5 respondidas na rev. 1). Pendências viraram tarefas próprias: faxina de desacoplamento (15 imports ACOPLAMENTO na fronteira assets → unificar em `assets.api` exportando também o schema), gate de performance do `build` (2,76 s vs <2 s), 5 recortes pendentes de `domains`
**Data:** 2026-12-12
**Documentos irmãos:** `plano-implementacao.md`, `gates.md` (sem `elicitacao-log.md`: nenhuma decisão foi delegada a método de elicitação ainda; se houver, entra depois)
**Relação com PRDs anteriores:**
- **Continua** `effects-library/prd.md` §11 (l.783, "Assets por episódio", decisão D15): o layout `assets/<ep>/broll/` + manifesto por episódio **não muda**; este PRD adiciona a camada global por cima. O gate P4/P5 de `effects-library/progresso.md` (l.39 dry-run, l.51 bloqueada) continua valendo para a migração de restos legados — este PRD não desbloqueia P5.
- **Revoga** a decisão de `render-declarativo-camadas-prd.md` l.45 e l.230 ("catálogo de assets por ID: ganho pequeno, fica para depois") **apenas para a biblioteca global**; o resto do render-declarativo não é tocado.
- **Respeita** `swarm-simplificacao/prd.md` §7.6.1 (l.338, reaproveitamento de B-roll via `broll_reuse.py`): o reuso continua lendo manifesto de episódio; com o índice novo ele passa a ler `index.json` (mesma informação, menos I/O).
- **Respeita** `campaign-context/prd.md` (`documentos/assets.md` derivado, l.163/319/381): o derivado passa a ser gerado do catálogo/índice, não de varredura de pastas.
- **Respeita** `workflow-desacoplado/prd.md`: caminhos novos só em `settings/paths.yaml` (`roots.biblioteca`, hoje `""`); nenhuma flag de CLI muda diretório.
- **Respeita** `qualidade-clipes-algoritmo-prd.md` B1/B2/B14 (l.111-124): o gate de direitos (`check_asset` → manifesto) continua existindo, agora servido pelo índice do catálogo.

Legenda: **[V]** verificado no repositório (arquivo:linha ou comando) · **[H]** hipótese a confirmar.

### Mudanças da revisão 1 (2026-12-12)

| Pergunta | Resposta | Onde entrou |
|---|---|---|
| Q1 | Raiz `biblioteca/` **em `C:/Users/mathe/Videos/biblioteca`** (ao lado de `Cortes/`, fora do repo) | §7.1 layout, RF9, F1.1 do plano; `roots.biblioteca` em `settings/paths.yaml` |
| Q2 | Enum `domains` ganha **`finance` separado de `business`** (ex.: campanha `financial-audit` = `finance`, não `business`) | RF4, §7.2 exemplo, D4, prompt `asset_describe_v2` (F0.3), teste de filtro em F3.4 |
| Q3 | **Opção (a)**: o modelo de visão preenche `domains`/`not_for` sozinho no `asset_describe_v2` + backfill; **sem revisão manual por pasta** (o `read_by` marca a procedência para auditoria futura) | RF4, F0.3/F2.3 do plano, R5 |
| Q4 | **Sim**: migrar os restos legados (`david-benavidez/cortes/**/_manifest`) **nesta fase** (F4), não esperar o P4/P5 do effects-library | §7.5, F4.2/F4.3 do plano |
| Q5 | **Sim**: `assets-find` sem `--campaign` usa domínio `general` = **sem filtro** | RF5, F3.2 do plano |

---

## 1. Problema

Os metadados dos assets estão espalhados em vários manifestos e não há um lugar único; além disso a busca não sabe o **domínio de uso** do asset (uma foto de boxe aparece numa busca de podcast de business).

### 1.1 Estado atual

| Onde mora hoje | O que é | Evidência |
|---|---|---|
| `content/assets/manifesto.json` | Manifesto global, 63 itens, schema `assets/2` (inglês) desde 2026-12-12 | [V] `git`-ignored; `app/core/paths.py:18` `ASSETS_ROOT = PROJECT_ROOT/content/assets`; `app/core/asset_schema.py` |
| `<img>.meta.json` ao lado de cada imagem | Sidecar `image-meta/2`, bloco `visual` em inglês preenchido por visão (`assets-describe`) | [V] 40 sidecars migrados + backfill 2026-12-12; `app/factories/assets/describe.py` |
| `<campanha>/assets/<ep>/_manifest/manifesto.json` | Manifesto por episódio (`episode-assets/1` no disco, lido como v2) + sidecars `video-meta` + `.frames.jpg` | [V] `C:\Users\mathe\Videos\Cortes\podcast\double-coverage\{david-benavidez\assets\benavidez, sean-omalley\assets\ep001}\_manifest\manifesto.json`; `app/core/cliplayout.py::load_episode_manifest` |
| `cortes/assets/_manifest/` e `cortes/017 .../_fontes/_nao-classificados/assets/_manifest/` | Restos legados de layout antigo | [V] varredura em `C:\Users\mathe\Videos\Cortes\podcast\double-coverage\david-benavidez` |
| `assets-find` | Busca por tags livres em inglês, sem filtro de uso | [V] `app/factories/assets/meta.py::score/find` |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | Múltiplos manifestos por escopo (global + por episódio + restos legados): não existe "um lugar" para metadados | [V] tabela 1.1 |
| P2 | Pasta de episódio sem padrão de nome (`benavidez/` vs `ep001/`) | [V] caminhos acima |
| P3 | Busca não diferencia domínio: asset de luta pode ser sugerido pra gaming/business | [V] `meta.py::score` só usa tags/texto; sem campo `domains` |
| P4 | `assets-index --campaign-root` tem default na raiz `Cortes` e não grava nada (B8) | [V] `effects-library/progresso-assets.md` l.15; `app/factories/assets/cli.py::cmd_assets_index` |
| P5 | `roots.biblioteca` existe em `settings/paths.yaml` mas está vazia (`""`); a biblioteca vive dentro de `content/` (legado, somente leitura) | [V] `settings/paths.yaml` roots; `app/core/paths.py:17-18` |
| P6 | Leitor de manifesto espalhado por 4 módulos (meta/manifest/cliplayout/broll_reuse) com normalização repetida na leitura | [V] `app/core/asset_schema.py` usado em cada um |

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | Um único catálogo de metadados por asset, chaveado por sha1: `biblioteca/_catalogo/<sha1[:2]>/<sha1>.json` | 100% dos 63 itens do manifesto global + assets de episódio migrados têm entrada no catálogo; verificação por sha1 |
| O2 | Índice gerado `biblioteca/_catalogo/index.json` com os campos de filtro (type, license, ai_generated, tags, domains, path) | `assets-find`/`assets-check` rodam lendo só o índice (0 aberturas de sidecar em teste instrumentado) |
| O3 | Classificação por domínio: `domains` + `not_for` no asset, `domain` na campanha, filtro automático em `assets-find` e no `pick` do split | busca "knockout" numa campanha `business` retorna 0 resultados de combate; `--all-domains` bypassa |
| O4 | Manifesto por episódio vira **export** gerado do catálogo; restos legados entram no catálogo via dry-run + `--confirm <sha1>` + journal + rollback | gate de migração do template: dry-run não escreve, idempotente, reversível, nenhum arquivo perdido |
| O5 | Uma raiz nova `roots.biblioteca` (fora de `content/`) para assets NOVOS; `content/assets` fica referenciado, não movido | `content/` não é tocado (regra dura); novos `assets-fetch`/`download-asset` vão para a raiz nova quando configurada |

## 3. Não-objetivos (YAGNI explícito)

- **S3 agora**: `s3_key` continua derivada; sincronizar fica para depois (já existe §S3 do ARCHITECTURE).
- **Apagar os sidecars ao lado dos arquivos**: eles viajam com o arquivo (S3) e são a fonte na hora de reindexar — ficam.
- **Mover arquivos de `content/assets`**: `content/` é somente leitura; o catálogo referencia por `path` + sha1.
- **Remover o leitor legado de uma vez**: depende do P5 do effects-library (bloqueado); aqui só paramos de *escrever* em lugares novos.
- **Mudar o layout de `cortes/`** ou o fluxo do swarm: fora de escopo.
- **Banco de dados (sqlite)**: o projeto é arquivo-por-fato; índice JSON gerado cobre a busca.

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Usuário (dono das campanhas) | Um lugar único pra ver/editar metadados; busca que respeite o contexto da campanha | Perder metadados na migração;WRITE em `content/` ou `bruto/` |
| IA (swarm/render/pré-voo) | Ler índice sem abrir 63 arquivos; saber domínio do asset pra não sugerir foto de luta em podcast de business | Gastar tokens lendo sidecar; quebrar `resolve_asset`/`check_asset` |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | Contrato `asset/1` no catálogo: um JSON por sha1 com `{schema, id, type, path, name, ext, bytes, s3_key, license, ai_generated, source, notes, added, missing, duration_s, width, height, tags, domains, not_for, used_in[], sidecar?}` — une o item do manifesto + `used_in` do manifesto de episódio (o "uso.json" vira o campo `used_in`, não arquivo separado) |
| RF2 | `clippia assets-catalog build` gera/atualiza `_catalogo/index.json` a partir dos sidecars+manifestos (fonte) — o índice é derivado, nunca editado à mão |
| RF3 | `clippia assets-catalog check` valida: todo item com arquivo presente tem entrada; sha1 do arquivo bate com a chave; sem órfãos |
| RF4 | `domains` (enum: `combat-sports | sports | business | finance | gaming | entertainment | music | general` — `finance` separado de `business` por decisão do usuário, rev. 1 Q2) e `not_for` (lista livre) no bloco `visual` (image-meta/2) e no nível do item (sons/músicas); preenchidos pelo prompt `asset_describe_v2` (bump de versão invalida só o prompt no cache; sha1 da imagem continua) + backfill delta |
| RF5 | Campanha declara `assets.domain` no config dela (default `general`); `assets-find --domain X` filtra; sem flag, usa o domínio da campanha quando houver `--campaign`; `--all-domains` ignora |
| RF6 | `split` `pick` e `broll_reuse` aplicam o mesmo filtro de domínio |
| RF7 | `assets/<ep>/_manifest/manifesto.json` passa a ser export gerado (`assets-catalog export --campaign X`); `load_episode_manifest` continua lendo (v1/v2) durante a transição |
| RF8 | Migração dos restos legados (`cortes/**/_manifest`) e dos manifestos de episódio para o catálogo segue a regra de fase que move dados do usuário: dry-run que não escreve, `--apply --confirm <sha1 do plano>`, journal com mapa inverso, verificação por sha1, rollback, nada apagado |
| RF9 | `roots.biblioteca` aponta pra `C:/Users/mathe/Videos/biblioteca` (Q1 decidida rev. 1); `assets-fetch` e `download-asset` escrevem lá; `ASSETS_ROOT` vira resolução: `roots.biblioteca` se definida, senão `content/assets` (fallback, read-only). Como a raiz está fora do repo, `biblioteca/` entra no `.gitignore` do usuário global ou o catálogo passa a ser dado local não versionado |

### 5.2 Não funcionais

- Camadas: `cli → factories → core` (o schema já mora em `core/asset_schema.py` por causa disso — `test_arquitetura.py`).
- Escrita atômica (`.tmp` + rename) em tudo que o catálogo grava.
- Determinístico: `build` duas vezes → mesmo `index.json` byte a byte.
- Sem caminho de saída em flag de CLI; tudo em `settings/paths.yaml`.
- Cache LLM por sha1 de imagem preservado (V0 de 2026-12-12).

## 6. Alternativas e escolha

| Critério (peso) | A: catálogo por sha1 (escolhida) | B: manifesto único flat | C: só índice, sem catálogo | D: sqlite |
|---|---|---|---|---|
| Um lugar único (5) | um arquivo por asset, chave = hash | sim, mas arquivo gigante com merge ruim | não (só índice) | sim |
| Reindexar sem perder nada (5) | sha1 é a identidade; mover arquivo não quebra | path é a chave; mover quebra | depende de path | ok |
| Busca rápida (3) | índice derivado | varre tudo | índice | query |
| Simplicidade do repo (4) | arquivos JSON como o resto | simples | simples | nova dependência |
| Conflito com PRDs (5) | não quebra §11 do effects-library | — | — | — |

**Escolhida: A.** B foi descartada porque o manifesto global já provou que arquivo único cresce mal (63 itens hoje, cresce com cada fetch) e o lock/merge é frágil; C não resolve "um lugar"; D adiciona dependência pra um problema de 63 arquivos.

## 7. Solução escolhida

### 7.1 Layout

```
C:/Users/mathe/Videos/biblioteca/   # roots.biblioteca em settings/paths.yaml (Q1 decidida: fora do repo, ao lado de Cortes/)
  _catalogo/
    index.json                 # gerado por assets-catalog build (schema catalog-index/1)
    ab/
      <sha1>.json              # contrato asset/1 (um por asset)
```

`content/assets/**` continua existindo e é referenciado por `path` nos itens do catálogo (read-only, não movido).

### 7.2 Contrato `asset/1` (exemplo válido)

```json
{
  "schema": "asset/1",
  "id": "9f2c...40hex",
  "type": "image",
  "path": "imagens/pessoas/mike-tyson/mike-tyson-after-knocking-out-michael-spinks.jpg",
  "name": "mike-tyson-after-knocking-out-michael-spinks.jpg",
  "ext": ".jpg",
  "bytes": 812345,
  "s3_key": "imagens/9f/9f2c...jpg",
  "license": "free",
  "ai_generated": false,
  "source": "https://commons.wikimedia.org/wiki/File:...",
  "tags": ["knockout", "victory", "belts", "boxing"],
  "domains": ["combat-sports", "sports"],
  "not_for": ["business", "finance", "gaming"],
  "used_in": ["podcast/double-coverage/shannon-briggs:cortes/017"],
  "sidecar": "imagens/pessoas/mike-tyson/....meta.json",
  "visual": { "...": "bloco image-meta/2 completo, em inglês" }
}
```

### 7.3 Índice `catalog-index/1`

```json
{
  "schema": "catalog-index/1",
  "updated": "2026-12-12T04:00:00",
  "items": { "<sha1>": {"type": "image", "path": "...", "license": "free", "ai_generated": false,
                        "tags": ["knockout"], "domains": ["combat-sports"], "missing": false} }
}
```

### 7.4 Fluxo

1. `assets-scan` / `assets-fetch` / `download-asset` / `assets-describe` continuam escrevendo onde escrevem hoje (sidecar + manifesto do escopo) **e** alimentam o catálogo (`assets-catalog build` no fim, ou hook leve).
2. Leituras de busca (`assets-find`, `assets-check`, `broll_reuse`, `pick` do split) migram para o índice; fallback para o modo antigo até o gate G2 passar.
3. `assets-catalog migrate` traz manifestos de episódio + restos legados pro catálogo (regra de migração §7.5).
4. `assets/<ep>/_manifest/manifesto.json` vira export: `assets-catalog export --campaign X` regenera; `load_episode_manifest` continua lendo durante a transição.

### 7.5 Migração (move dados do usuário)

Estado atual [V]: manifesto global `content/assets/manifesto.json` (assets/2) + 2 manifestos de episódio em `Cortes/podcast/double-coverage/*/assets/*/_manifest/manifesto.json` (episode-assets/1 no disco) + restos em `david-benavidez/cortes/**/_manifest/`.
Layout alvo: entradas no catálogo (`C:/Users/mathe/Videos/biblioteca/_catalogo/<sha1[:2]>/<sha1>.json`) referenciando os arquivos nos lugares atuais. **Q4 decidida (rev. 1): os restos legados também entram no catálogo nesta fase (F4)** — os `_manifest/` legados viram export gerado e ficam no lugar até o P5 do effects-library remover o leitor legado; nada é apagado aqui.
Dry-run obrigatório que não escreve → `--apply --confirm <sha1 do plano>` → journal com mapa inverso → verificação por sha1 (arquivo continua existindo, mesmo conteúdo) → rollback → nada apagado.

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Itens no catálogo | 63/63 do global + todos os de episódio migrados, 0 órfãos | F2 |
| Buscas lendo só o índice | 100% de `assets-find`/`assets-check` em F3 | F3 |
| Domínio errado sugerido | 0 em `assets-find` numa campanha com `domain` declarado (teste com fixture boxe × business) | F4 |
| Regressão de readers | `test_asset_resolve`, `test_assets_migrate`, `test_broll_reuse`, `test_download` verdes | todas |
| Tempo de `assets-catalog build` | < 2 s para 63 itens | F2 |

## 9. Riscos

| # | Risco | S | P | S×P | Mitigação | Status |
|---|---|---|---|---|---|---|
| R1 | Duplicar fonte da verdade (catálogo vs sidecar/manifesto) e divergirem | 4 | 3 | 12 | catálogo é derivado: `build` sempre regenera do sidecar/manifesto; `check` compara sha1; nunca editar catálogo à mão | H |
| R2 | Migração apagar/perder asset de usuário | 5 | 2 | 10 | regra de migração do template (dry-run, confirm, journal, rollback, verify sha1); gate G4 bloqueia sem os 4 itens | H |
| R3 | Quebrar `resolve_asset`/`check_asset` usados por render e pré-voo | 5 | 2 | 10 | fase F3 é só leitura nova; readers antigos continuam até gate G3; suíte de testes desses módulos verde | H |
| R4 | Conflito com P4/P5 do effects-library (assets por episódio) | 3 | 3 | 9 | este PRD não desbloqueia P5; export de manifesto de episódio é gravado no mesmo formato v2 que o leitor já normaliza | V (leitura) |
| R5 | `domains` mal preenchido pela visão → filtro errado esconde asset bom | 3 | 3 | 9 | Q3 decidida: só a visão preenche (sem revisão manual); `not_for` é opt-in (vazio = serve pra tudo); `--all-domains` bypassa; procedência fica em `read_by` pra auditoria | H |
| R6 | Custo de visão no backfill do `asset_describe_v2` (re-descreve pra pegar domains) | 2 | 3 | 6 | cache por sha1 da imagem; só o prompt novo invalida; rodar por pasta (`--folder imagens/pessoas` primeiro) | V (cache) |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Identidade do asset = sha1 do conteúdo; catálogo = um JSON por sha1 | path como chave | mover/renomear não perde metadados (já é o comportamento do scan) |
| D2 | `used_in` dentro do `asset/1` (uso.json separado descartado) | arquivo `uso.json` por episódio | um lugar só; o manifesto de episódio vira export |
| D3 | `content/assets` referenciado, não movido | mover tudo pra `biblioteca/` | `content/` é somente leitura (regra dura); mover é fase própria com dry-run depois |
| D4 | `domains` enum fechado (`combat-sports | sports | business | finance | gaming | entertainment | music | general`) + `not_for` livre | tags livres só | busca por domínio precisa de enum; `not_for` cobre o "não usar pra X" do usuário; `finance` separado de `business` (Q2) |
| D5 | Filtro de domínio automático pela campanha, com `--all-domains` de escape | só filtro manual | o usuário deu o exemplo: asset de luta não serve pra gaming/business |

## 11. Perguntas em aberto (de verdade)

| # | Pergunta | Por que importa |
|---|---|---|
| Q1 | ~~raiz `biblioteca/` no projeto ou em `C:\Users\mathe\Videos\`?~~ **RESPONDIDA (rev. 1): `C:/Users/mathe/Videos/biblioteca`** | ver tabela de mudanças acima |
| Q2 | ~~enum serve ou falta algum?~~ **RESPONDIDA (rev. 1): `finance` entra separado de `business`** | ver tabela de mudanças acima |
| Q3 | ~~quem preenche `domains`?~~ **RESPONDIDA (rev. 1): opção (a) — só a visão, automático, sem revisão manual por pasta** | ver tabela de mudanças acima |
| Q4 | ~~restos legados nesta fase ou esperar P4/P5?~~ **RESPONDIDA (rev. 1): nesta fase (F4)** | ver tabela de mudanças acima |
| Q5 | ~~sem `--campaign` = `general` sem filtro?~~ **RESPONDIDA (rev. 1): sim, `general` = sem filtro** | ver tabela de mudanças acima |
