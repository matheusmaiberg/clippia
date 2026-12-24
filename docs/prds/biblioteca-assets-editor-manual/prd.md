# PRD — Biblioteca de assets utilizável no editor manual (find de vídeo, índice humano, stage)

**Arquivo:** `docs/prds/biblioteca-assets-editor-manual/prd.md`
**Status:** proposto, aguardando OK
**Data:** 2026-12-19
**Documentos irmãos:** `plano-implementacao.md`, `gates.md`, `elicitacao-log.md` (a criar na aprovação)
**Relação com PRDs anteriores:** continua `docs/prds/asset-library-catalog/prd.md` (catálogo por sha1) e `docs/prds/broll-biblioteca/prd.md` (broll reutilizável), sem contradizê-los: este PRD não muda o modelo de dados do catálogo nem o fluxo do pipeline; ele abre uma segunda superfície de leitura/uso — a edição manual fora do Clippia. O conserto de órfãos recém-feito (`_varrer_orfos_saida` em `app/factories/assets/catalog.py`) é pré-requisito já entregue, não faz parte deste escopo.

Legenda: **[V]** verificado no repositório (arquivo:linha ou comando) · **[H]** hipótese a confirmar.

---

## 1. Problema

O usuário monta clipes na mão, num editor de vídeo externo, e passou a precisar reaproveitar assets (b-roll baixado para um clipe, abertura, som). Hoje a biblioteca de assets (`C:\Users\mathe\Videos\biblioteca\_catalogo`, 66 itens) serve ao pipeline automático, mas é invisível e ilegível para a edição manual: não há busca de vídeo por conteúdo, metadados se perdem ao subir para o catálogo, e não existe caminho curto do catálogo para dentro do projeto do editor.

### 1.1 Estado atual

| Peça | Onde mora | Quem usa hoje | Evidência |
|---|---|---|---|
| Manifesto de episódio (`episode-assets/2`) | `<campanha>/assets/<ep>/_manifest/manifesto.json` | pipeline (preflight, reuse) | [V] `app/factories/download/asset.py:293-313` grava `url`, `video_id`, `title`, `source`, `clip`, `credit`, `frames` por item |
| Catálogo global por sha1 (`asset/1` + `index.json`) | `biblioteca/_catalogo/<sha[:2]>/<sha>.json` | swarm (`broll_reuse`), `assets-check` | [V] `app/factories/assets/catalog.py` `build`/`_coletar`; 66 itens no índice atual |
| Varredura de órfãos (entregue) | `catalog.py` `_varrer_orfos_saida` | build | [V] vídeo sob `assets/` da saída sem manifesto entra por sha1, sem `source` inventado |
| `assets-find` | `app/factories/assets/cli.py`, `meta.py` | biblioteca global de imagens | [V] `meta.py:133` pula `type != "image"`; `cli.py:110-112` lê só o manifesto global; `catalog.py` `itens_biblioteca` exclui `base=saida` |
| Folha de quadros | `assets/<ep>/_manifest/<arquivo>.frames.jpg` | revisão do download | [V] `asset.py:267`; o `asset/1` não tem campo `frames` (`app/core/asset_schema.py:29-30`) |
| Descrição visual (`visual.tags/domains/description`) | manifesto do episódio / sidecars legados `<file>.mp4.meta.json` | describe (visão) | [V] 26/48 vídeos têm description; sidecars legados de benavidez existem em `_manifest/` mas o catálogo não os lê |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | Busca por conteúdo não enxerga vídeo: os 48 vídeos do índice (todos `base=saida`) são invisíveis ao `assets-find`; "achar o soco no ring" = navegar pasta na mão | [V] `meta.py:133`; `cli.py:110-112`; `catalog.py` `itens_biblioteca` |
| P2 | Licença e `ai_generated` somem do catálogo: 48/48 vídeos com `license=None`, 66/66 com `ai_generated=None` no `index.json` — a regra "sem IA" da campanha fica inverificável fora do pipeline | [V] `catalog.py` `_merge_ep` não copia `defaults` (aprox. linhas 215-246); contagem no índice |
| P3 | Proveniência fina é descartada na subida: `title`, `video_id`, `source{site,page,channel}`, `clip{start,dur}`, `credit`, `frames` nascem no download e morrem no `_merge_ep` (só a `url` sobe, como string) | [V] `asset.py:293-312` vs `catalog.py` `_merge_ep` |
| P4 | Visual rico existe no disco mas não sobe: 17 itens legados (benavidez) têm `<file>.mp4.meta.json` em `_manifest/` com description/tags em PT ("nocaute", "ringue"); manifesto do episódio com visual em 0/17 e catálogo com `tags=[]`; 22/48 vídeos com description vazia | [V] `_merge_ep` lê `it["visual"]` e ignora `it["sidecar"]` |
| P5 | Duplicado por sha vira fantasma por nome: o catálogo guarda 1 `path` por sha; `broll-sanchez.mp4` é byte-idêntico a `broll-sanchez-2.mp4` e o nome que o usuário conhece não está no catálogo | [V] varredura mantém o primeiro por ordenação; conferido por sha1 nos dois arquivos |
| P6 | Órfão só vale dentro de `assets/`: arquivo movido para fora some do próximo build (e o `<sha>.json` velho vira órfão no `check`); as `abertura*.mp4` movidas na edição manual não foram encontradas na campanha jake-paul (varredura recursiva) | [V] poda da varredura (`catalog.py` `_varrer_orfos_saida`); busca recursiva na campanha = 0 |
| P7 | Órfão entra mudo: os 4 conteúdos de jake-paul indexados têm `tags=[]`, sem visual/source/licença/frames e 0 `.frames.jpg`/`.meta.json` na pasta — indexados, mas não identificáveis por conteúdo | [V] itens no índice + listagem da pasta |
| P8 | Metadado técnico pobre para escolher no editor: probe grava só duração/largura/altura; sem fps, codec, `has_audio`, orientação explícita. B-roll de `download-asset` é mudo por construção (`video_only`), mas download manual pode ter áudio e o catálogo não distingue | [V] `manifest.py:46-57` (probe); `media_probe.py` (só `v:0`); `asset.py:241`; ffprobe de `broll-sanchez-ko.mp4` = só vídeo `h264 1080x1920@30` |
| P9 | Nenhuma superfície humana/portável: `_catalogo/` é JSON por sha + `index.json` (sem `.md`/`.csv`); `path` é relativo à raiz `Cortes/`, que o editor não conhece; copiar o arquivo para o projeto corta a proveniência (nenhum sidecar viaja junto); `projection()` existe mas só o swarm consome, sem CLI | [V] listagem de `_catalogo/`; `catalog.py` (`path` relativo, `_INDEX_KEYS` sem `duration_s`); `broll_reuse.py` consome `projection()` |
| P10 | Busca por fala/áudio ("xingamento") e por PT no nível do vídeo | **[H]** hoje o find nem inclui vídeo; sidecars legados são PT com cenas fora do enum; não há transcrição de asset. Impacto alto **se** o uso confirmar |
| P11 | Doc drift: `comandos.md` promete sidecar `.meta.json` do `download-asset`, mas o código embute no manifesto e declara que sidecar não existe | [V] menor; `asset.py` (docstring) vs `.claude/skills/clippia/referencias/comandos.md:21` |

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | Achar vídeo na biblioteca por nome/nota/tag/descrição, em segundos, sem abrir pasta | `assets-find` modo vídeo retorna o item certo (ex.: "sanchez ko") com caminho absoluto |
| O2 | Nenhum metadado já capturado se perder ao subir para o catálogo | licença/IA, título, trecho, crédito, frames e visual legado presentes nos itens vindos de manifesto/sidecar |
| O3 | Usar o asset no editor manual sem perder a proveniência | cópia para o projeto carrega vídeo + folha + sidecar de origem com sha conferível |
| O4 | Biblioteca completa e honesta: todo arquivo em `assets/` aparece, duplicado mostra todos os nomes, órfão aparece como órfão (não some, não finge origem) | índice humano lista todos os itens; órfãos marcados "sem manifesto" |

## 3. Não-objetivos (YAGNI explícito)

- GUI ou plugin dentro do editor (CapCut/Premiere/DaVinci): fora — o editor importa por caminho/pasta; quem precisar de bin/XML específico reabre a decisão com o editor nomeado (ver §11).
- Sincronização em nuvem, S3 ou watcher de pastas: fora — o catálogo é local e derivado (`build` regenera).
- Renomear, apagar ou deduplicar fisicamente arquivos do usuário: fora — duplicado ganha aliases no catálogo, o disco fica como está.
- Inferir licença ou URL de arquivo sem manifesto: proibido — campo ausente, nunca chutado (mesma regra do conserto de órfãos já entregue).
- Transcrição/ASR de asset e busca por fala como passo 1: fora — fase 2, só se `has_audio`/uso confirmar (P10 é [H]).
- Thumbnail novo: fora — a folha de quadros existente basta.
- Varrer a campanha inteira à procura de mp4: fora — polui com renders, `bruto/` e cache; arquivo fora de `assets/` entra só por registro explícito (RF7).

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Editor manual (o usuário, hoje) | achar o asset por conteúdo, abrir/copiar em segundos, nome legível, saber duração/orientação/áudio antes de importar | depender de sha/path relativo; perder a origem ao copiar para o projeto |
| Pipeline (swarm/preflight/render) | catálogo estável por sha1, determinístico, retrocompatível | ter o schema do `asset/1` quebrado ou o build mais lento a ponto de travar o fluxo |
| Bibliotecário/QA (checagem) | órfão visível como pendente nomeado, duplicado sem fantasma, `check` sem falso erro | aceitar órfão como erro fatal nem como invisível |
| PO (reuso entre campanhas/clipes) | reaproveitar asset de outra campanha sem baixar de novo | pagar custo de mídia nova quando o acervo já tem o arquivo |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | `_merge_ep` absorve tudo que o manifesto/sidecar já capturou: `defaults{license, ai_generated}`, `source` (bloco), `title`, `video_id`, `clip{start,dur}`, `credit`, `frames`; havendo `it["sidecar"]`, lê o `<file>.meta.json` em `_manifest/` e normaliza o visual (tags PT preservadas como tags; `domains` só do enum) — corrige P2, P3, P4 |
| RF2 | `build` emite índice humano ao lado do JSON: `index.md` e `index.csv` em `_catalogo/` com nome, duração, orientação, tags, licença/IA, URL de origem (quando houver) e caminho **absoluto**; órfão aparece marcado "sem manifesto"; gerado deterministicamente a partir do mesmo `norm` do build — corrige P7, P9 |
| RF3 | Probe estendido no `asset/1`: `fps`, `codec`, `has_audio`, `orientation` (`vertical`/`horizontal` derivado de w/h), além de duração/largura/altura atuais; probe tolerante (arquivo que não abre não quebra o build) — corrige P8 |
| RF4 | Catálogo guarda todas as cópias físicas por sha (`paths[]`/`names[]`): o item lista cada nome/caminho onde aquele conteúdo existe; o índice humano mostra o canônico + "+N cópias" — corrige P5 |
| RF5 | `assets-find` ganha modo vídeo sobre a projeção do catálogo (hoje só o swarm consome `projection()`): busca por nome, nota, tags (PT+EN) e descrição visual; saída com caminho absoluto e modo `--json` — corrige P1 (e P10 parcial, sem fala) |
| RF6 | `assets-stage` copia para uma pasta de projeto, sem mover nada: mp4 + folha `<arquivo>.frames.jpg` (quando houver) + sidecar `<nome>.clippia.json` com proveniência (sha1, url/source, trecho, licença/IA, caminho de origem); nunca sobrescreve arquivo existente na pasta de destino — corrige P9 (uso no editor) |
| RF7 | `assets-adopt <arquivo> [--note "..."]` registra explicitamente, por sha1, um arquivo **fora** de `assets/` que o usuário quer na biblioteca (sem varredura ampla da campanha) — corrige P6 sem poluir |
| RF8 | Órfão de manifesto é pendente nomeado, não erro nem invisível: aparece no índice humano/check como "sem manifesto" até ganhar nota/visual via manifesto ou adopt — corrige P7 no nível de processo |

### 5.2 Não funcionais

- **Determinismo:** build 2x = bytes idênticos, incluindo `index.md`/`index.csv` (ordenação estável, `updated` derivado das fontes, nunca do relógio) — contrato atual do `build`, preservado.
- **Nunca apaga nem move mp4 do usuário:** `stage` copia, `adopt` registra; o disco do usuário é somente leitura para estas peças (exceto a própria pasta de destino do `stage`, escolhida na hora).
- **Camadas:** CLI (`assets/cli.py`) → factory (`factories/assets`) → `core` (schema/probe); nenhum caminho novo fora de `settings/*.yaml` (raiz da biblioteca já configurada em `roots.biblioteca`).
- **Retrocompatibilidade:** campos novos do `asset/1` são opcionais e default-vazios nos normalizadores; catálogo antigo continua legível; índice JSON mantém as chaves de filtro atuais.
- **Desempenho:** probe lê só cabeçalho (ffprobe campo a campo); varredura de órfãos já existe e não ganha passos novos de rede; `find` lê só o índice/projeção em memória.
- **Escrita atômica** nos arquivos gerados do catálogo (padrão `core.atomicio` já usado).

## 6. Alternativas e escolha

Critérios (peso): achar no editor manual (×3), usar no projeto do editor (×3), esforço de dev invertido (×2), risco de divergir do catálogo invertido (×2).

| Alternativa | Achar | Usar no editor | Esforço | Risco de divergir | Veredito |
|---|---|---|---|---|---|
| T1 — índice humano (`index.md`/`.csv`) emitido pelo build | bom | médio | P | nulo (derivado) | **escolhida (com T4)** |
| T2 — pasta staged por projeto (mp4 + folha + sidecar) | n/a | excelente | M | só se editar a cópia (sha no nome/sidecar mitiga) | **escolhida sob demanda (RF6)** |
| T3 — sidecar `.meta.json` ao lado do mp4 em `broll/` | bom p/ pipeline | fraco p/ projeto externo | P | nulo | só absorver na leitura onde já há legado (RF1); não mover arquivo |
| T4 — `assets-find` de vídeo sobre a projeção, path absoluto/`--json` | excelente | bom (editor importa por path) | M | nulo | **escolhida (com T1)** |

Escolha: **T4+T1 para achar, T2 sob demanda para usar.** T3 isolada não resolve o projeto externo (o sidecar fica para trás quando o usuário copia o mp4).

## 7. Solução escolhida

Ordem de implementação = maior alavanca primeiro (perda na subida), sem tocar em nenhum mp4:

1. **RF1 — parar a perda na subida.** Em `_merge_ep` (`catalog.py`): copiar `defaults.license/ai_generated`; preservar `source` como bloco quando vier de manifesto (hoje a URL vira string solta — manter compat: `source` aceita string legada ou bloco); absorver `title`, `video_id`, `clip`, `credit`, `frames`; se o item trouxer `sidecar`, ler o JSON em `_manifest/` e mesclar o `visual` (description/tags; `domains`/`not_for` só do enum, tags fora do enum ficam em `tags`).
2. **RF2 — índice humano no build.** Ao final de `build`, escrever `index.md` (tabela legível) e `index.csv` a partir dos itens normalizados + resolução de caminho absoluto; uma linha por item, órfãos marcados `sem manifesto`, duplicados com `+N cópias` (RF4).
3. **RF3 — probe estendido.** `manifest.probe`/`media_probe` passam a devolver `fps`, `codec` (vídeo), `has_audio` (existe stream de áudio) e `orientation`; o item do catálogo ganha os quatro campos quando disponíveis.
4. **RF4 — aliases por sha.** `_coletar`/`_varrer_orfos_saida` acumulam `paths[]`/`names[]` (todas as cópias físicas do mesmo conteúdo); `path` canônico continua sendo o primeiro por ordenação determinística.
5. **RF5 — find de vídeo.** Novo modo em `assets/cli.py` sobre `catalog.projection()`: filtros por texto (nome/nota/tags/descrição, PT+EN), `--campaign`, `--domain`, saída em tabela com caminho absoluto e `--json`.
6. **RF6 — stage para o projeto.** `clippia assets-stage --sha <sha12|query> --to <dir>`: copia mp4, folha (se houver) e sidecar `<nome>.clippia.json` com `{sha1, url, source, clip{start,dur}, license, ai_generated, origem_absoluto}`; recusa destino com arquivo já existente de mesmo nome.
7. **RF7 — adopt explícito.** `clippia assets-adopt <arquivo> [--note "..."]`: calcula sha1, probe e registra no catálogo como pendente de manifesto (mesma marca do órfão), sem mover o arquivo.
8. **RF8 — pendente nomeado.** Índice humano e `assets-check` tratam órfão/sem-manifesto como pendência listada, não erro nem ausência.

Exemplo de sidecar do RF6 (contrato de saída, não formato novo de banco):

```json
{
  "arquivo": "broll-sanchez-ko.mp4",
  "sha1": "211f60c9…",
  "asset_id": "asset:211f60c9…",
  "origem_absoluto": "C:/Users/mathe/Videos/Cortes/podcast/double-coverage/jake-paul/assets/001 Frank Sanchez Hits Harder Than Anthony Joshua/broll-sanchez-ko.mp4",
  "source": "https://www.youtube.com/shorts/…",
  "clip": {"start": 2.5, "dur": 2.0},
  "license": "free",
  "ai_generated": false,
  "manifesto": "sem manifesto (órfão varrido pelo build)"
}
```

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Vídeos com `license`/`ai_generated` preenchidos vindos de manifesto com `defaults` | 100% dos itens com manifesto novo (hoje 0/48 vídeos) | RF1 |
| Vídeos com description não-vazia no catálogo | de 26/48 para ≥ 45/48 (sidecars legados absorvidos) | RF1 |
| `assets-find` por "sanchez ko" (ou tag PT equivalente) | retorna `broll-sanchez-ko.mp4` com caminho absoluto existente | RF5 |
| Duplicados com todos os nomes visíveis | `broll-sanchez.mp4` aparece como alias de `broll-sanchez-2.mp4` no índice humano | RF4 |
| `assets-stage` de um sha para pasta de projeto | pasta contém mp4 + sidecar cujo sha1 confere com o índice | RF6 |
| Determinismo | 2 builds = `index.json`, `index.md` e `index.csv` byte-idênticos | RF2 |
| Suíte existente de assets | `test_assets_catalog`, `test_download`, `test_broll_trava`, `test_asset_resolve` verdes (estado atual: 65 passed + teste novo de órfão) | todas |

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status (V/H) |
|---|---|---|---|---|---|---|
| R1 | Normalizar visual PT descarta tags/cenas fora do enum e o find perde o termo que o usuário digita ("nocaute") | 3 | 4 | 12 | `tags` preserva cru (enum vale só para `domains`/`not_for`); find busca em tags cruas + description | [V] sidecars PT existem hoje |
| R2 | `stage` vira cópia editada que diverge do catálogo (usuário edita o arquivo copiado) | 3 | 3 | 9 | sidecar com sha1 + nome do arquivo; stage nunca sobrescreve; documentar "cópia de trabalho" | [H] |
| R3 | Probe estendido custa tempo (fps/codec em arquivo inválido/grande) | 2 | 3 | 6 | ffprobe só cabeçalho, tolerante, timeout existente; itens já conhecidos não são re-probados sem mudança de arquivo | [V] probe atual já é tolerante |
| R4 | Índice humano desatualizado entre builds induz o usuário a confiar em caminho velho | 3 | 3 | 9 | índice é gerado no build e o `download-asset` já refresca a projeção na hora; `find` lê o estado vivo, não o `.md` | [H] |
| R5 | `paths[]` crescer sem bound em pastas `assets/` com muitos renders manuais | 2 | 2 | 4 | varredura continua restrita a `assets/`; adopt é explícito (RF7) | [V] poda atual |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | Corrigir a perda em `_merge_ep` antes de qualquer superfície nova | Começar pelo `assets-stage` (cópia) | Sem RF1, o stage copiaria item mudo; a correção serve pipeline e editor ao mesmo tempo |
| D2 | Índice humano gerado pelo build (`.md`/`.csv`), não tela nova | GUI/web para a biblioteca | Editor manual precisa de arquivo abrível, não de app; YAGNI |
| D3 | Duplicado vira alias no catálogo (`paths[]`), arquivo não é tocado | Renomear/apagar duplicata do usuário | Disco do usuário é intocado; sha decide identidade |
| D4 | Órfão fora de `assets/` só por `adopt` explícito | Varrer a campanha inteira no build | Campanha tem renders/`bruto/`/cache; varrer forma polui e lentifica (P6) |
| D5 | Busca por fala/ASR fora do passo 1 | Transcrever todo asset no build | Maioria dos brolls é muda por construção; custo sem uso confirmado (P10) |
| D6 | `source` no catálogo aceita bloco novo e string legada | Migrar todos os manifestos na marra | Retrocompatível; migração em massa sem ganho para o editor manual |

Decisões delegadas ao autor deste PRD ( elicitação de 2026-12-19, lentes Round Table/Risks/Tournament/Alignment ): ordem RF1→RF8 e o corte YAGNI da §3 — registradas aqui para revisão do usuário, não são fato consumado.

## 11. Perguntas em aberto (de verdade)

1. Qual é o editor manual (CapCut, Premiere, DaVinci, outro)? Se for importar por path/pasta, RF5/RF6 bastam; bin/XML específico só entra com o editor nomeado.
2. O `assets-stage` tem destino padrão (ex.: pasta do clipe/projeto por campanha) ou é sempre `--to <dir>` manual?
3. Aliases de duplicado (RF4): manter todos os nomes como aliases (recomendado, D3) ou eleger um nome canônico e renomear os arquivos? (Renomear mexe no disco do usuário.)
4. Fase 2 (busca por fala em asset com áudio) entra depois de telemetria de uso do RF3/RF5, ou já está confirmada por uso real?
