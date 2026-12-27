# PRD — Busca semântica de B-roll (embeddings NVIDIA)

**Arquivo:** `docs/prds/busca-semantica-broll/prd.md`
**Status:** proposto, aguardando OK — **implementação bloqueada no gate G0 (probe 2026-12-23)**
**Data:** 2026-12-23
**Documentos irmãos:** nenhum ainda (`plano-implementacao.md`/`gates.md` só após OK do usuário)
**Relação com PRDs anteriores:** complementa `docs/prds/busca-rapida/prd.md` (busca literal por palavra/SRT/assets) e `docs/prds/busca-total/prd.md` (busca ampla local). Não substitui o `assets-find` atual — adiciona modo semântico sobre as mesmas fontes globais de `Videos\broll\` + `.metadata\`.

Legenda: **[V]** verificado no repositório (arquivo:linha ou comando) · **[H]** hipótese a confirmar.

---

## 1. Problema

A busca de B-roll hoje é literal por substring (nome do arquivo, tags, título e `visual.description` dos manifestos globais) — sinônimo fora do corpus volta zero, mesmo com o asset certo na biblioteca. O usuário já garimpa Shorts sem texto na tela por um fluxo manual que funciona bem; o que falta é a biblioteca local responder a **conceito** ("noiva chorando", "homem atrás das grades") em vez de palavra exata, para o agente montar os slots do clipe sem depender do garimpo manual nem de leitura humana de 130 folhas.

### 1.1 Estado atual

| Peça | Onde mora | Uso hoje |
|---|---|---|
| `clippia assets-find` | `app/factories/assets/cli.py:128-132` → `projection()`/`buscar_videos` (`app/factories/assets/catalog.py:1147-1199`) | score por substring em nome/path/tags/title/notes/`visual.description`; só score > 0 |
| Biblioteca global | `C:\Users\mathe\Videos\broll\` (130 vídeos) + `.metadata\` (8 manifestos ativos, 130 entries/sha1 únicos, 130/130 com arquivo+folha+descrição) | metadados manuais (119) + visão (11) [V auditoria 2026-12-23] |
| Folhas (framesheets) | `.metadata\frames\` — 136 `.frames.jpg` com tiles timestampados | leitura humana/agente p/ preencher `describe_status=manual` [V] |
| Refresh de modelos | `clippia llm-models-refresh --provider nvidia` (`app/factories/agents/models/cli.py:78`) | GET catálogo real da NVIDIA → cache `.clippia\cache\llm\models_nvidia.json` (33 modelos após refresh 2026-12-23) [V] |
| Filtros corrigidos | `--campaign` por escopo do manifesto, `--limit` sem corte no ramo `--video`, catálogo com checagem de frescor | `assets-find --video --campaign jake-paul boxing` = 50; `boxing` sem limit = 80 [V 2026-12-23] |

### 1.2 Defeitos

| # | Defeito | Evidência |
|---|---|---|
| P1 | Termo fora do corpus (sinônimo) = 0 resultados, mesmo com asset certo na biblioteca | [V] `catalog.py:1183-1197` — score só por substring; auditoria 2026-12-23, causa 6 |
| P2 | Cobertura de conceito depende de tags/descrições manuais por item; 119 itens com `visual.domains` vazio e framing vazio em 111 | [V] auditoria `.metadata` 2026-12-23 (`visual_erros` reprova no portão; não afeta o find literal) |
| P3 | Busca manual em Shorts externos (fluxo do usuário, sem texto na tela) não alimenta os manifestos locais — link/corpus se perdem fora do `download-asset` oficial | [V] regra do projeto: `clippia download-asset` é a única porta de entrada |
| P4 | Embeddings NVIDIA listados no catálogo, mas funções **morto na rota integrate** (probe 2026-12-23, ver §7.1) | [V] 8 chamadas texto → 400/404; 2 imagem → timeout/400 |

## 2. Objetivos

| ID | Objetivo | Medida (detalhe em `gates.md`) |
|---|---|---|
| O1 | `clippia assets-find --video "<conceito livre>" --semantic` retorna os vídeos da biblioteca cujo **conteúdo visual** casa com o conceito, sem exigir a palavra no nome/tags | prova com termos fora do corpus (ex.: "noiva chorando" acha o asset de noiva mesmo sem a palavra "noiva" no nome) |
| O2 | Reuso total das fontes atuais: mesma projeção/catálogo, mesmos manifestos globais, mesmos filtros (`--campaign`, `--domain`, `--limit`) | comandos atuais sem `--semantic` idênticos ao comportamento de 2026-12-23 (prova de não-regressão) |
| O3 | Custo zero de rede na consulta quando o índice existir (vetores locais em `.metadata\`) | busca semântica offline < 2 s sobre 130 itens |
| O4 | Gate honesto: nada é implementado enquanto o endpoint de embeddings não devolver um 200 real (probe reprodutível) | G0 verde antes de qualquer índice/código permanente |

## 3. Não-objetivos (YAGNI explícito)

- Não aposentar a busca literal/substring (ela segue default; semântica é opt-in por flag).
- Não trocar o provedor de IA do pipeline (NVIDIA direto, decisão do usuário 2026-12-10) nem os modelos de VL/swarm.
- Não rodar CLIP local nesta fase (alternativa B documentada; só vira plano se a API NVIDIA seguir morta após re-probe).
- Não embutir áudio/transcrição dos B-rolls (só quadro visual + texto da consulta).
- Não criar serviço/vector DB externo (índice é arquivo local em `.metadata\`).
- Não baixar/inserir B-roll novo como parte deste PRD (o índice cobre o acervo existente; downloads seguem pelo `download-asset` oficial).

## 4. Personas

| Persona | Precisa de | Não pode |
|---|---|---|
| Editor/agente montando clipe no Concat | achar B-roll por conceito em segundos, com janela confirmada na folha | ler 130 folhas ou decorar palavras do corpus |
| Usuário (garimpo manual de Shorts) | que o conceito dele ("sem texto na tela") seja o critério de busca, não a sorte da tag | depender de sinônimo exato no nome do arquivo |

## 5. Requisitos

### 5.1 Funcionais

| ID | Requisito |
|---|---|
| RF1 | `clippia assets-find --video "<conceito>" --semantic` embute a consulta (texto) 1× e ranqueia os itens do índice por cosseno, devolvendo o mesmo formato dos hits atuais (score, arquivo, path, duração, tags) |
| RF2 | Índice de vetores por item: 1 vetor por **tile** da folha (`.frames.jpg`) + 1 vetor agregado do item — a busca pode casar no tile certo e reportar o instante (timestamp do tile no resultado) |
| RF3 | Comando oficial de (re)indexação incremental (`assets-index` ou subflag do `assets-catalog`): embute só itens novos/alterados (hash do arquivo/folha), escrita atômica, retomável |
| RF4 | Fallback honesto: índice ausente/desatualizado ou endpoint fora ⇒ `assets-find --semantic` cai para a busca literal atual com aviso explícito na saída (nunca zero silencioso nem score inventado) |
| RF5 | Filtros existentes valem no modo semântico: `--campaign`, `--domain`, `--all-domains`, `--limit` cortam o ranking antes de imprimir |
| RF6 | Modelo configurável por `settings/*.yaml` (id do modelo de embedding + endpoint), nunca hardcoded; chave só por env/`.env`, nunca impressa |
| RF7 | Probe reprodutível como gate G0: script/comando mínimo que prova 200 real em texto **e** imagem antes de indexar qualquer item |

### 5.2 Não funcionais

- Camadas: `cli -> factories -> core`; sem flag muda diretório de saída [V regra do projeto].
- Caminhos só via `settings/*.yaml` (`roots.broll` global + `.metadata\`); `bruto/` somente leitura.
- Escrita atômica (`.tmp` + rename) no índice; índice é artefato derivado (regenerável, nunca fonte de verdade — manifestos continuam donos).
- Determinístico no ranking para o mesmo índice+consulta; tempo de embeddings fora do caminho da consulta.
- Custo controlado: lote de indexação com teto de chamadas declarada antes de rodar (estimativa por item×tiles); consulta = 1 chamada.

## 6. Alternativas e escolha

| Critério (peso) | A: API NVIDIA embeddings | B: CLIP local (open_clip/torch) | C: só tags/descrições manuais |
|---|---|---|---|
| Qualidade multimodal texto×imagem (3) | 5 (nemotron-3.5-embed multimodal) | 3 (CLIP base) | 1 (substring) |
| Instalação nesta máquina (2) | 5 (zero; chave já existe) | 2 (torch + modelo, GBs) | 5 |
| Custo por uso (2) | 2 (pago por chamada; catálogo sem preço [H]) | 5 (zero após instalar) | 5 |
| Dependência de provedor (2) | 1 (hoje DEGRADED/404) | 5 (offline) | 5 |
| Reuso do pipeline atual (1) | 4 (mesma chave/catálogo refresh) | 2 (runtime novo) | 5 |
| **Total** | **19** | 17 | 17 |

**Escolha: A** — decidido pelo usuário 2026-12-23 ("api de embeddings da nvidia é melhor"): zero instalação, qualidade multimodal maior, usa a chave e o `llm-models-refresh` que já existem. B fica como plano B documentado se o G0 continuar vermelho após re-probe; C é o status quo que este PRD supera.

## 7. Solução escolhida

### 7.1 Gate G0 — probe (2026-12-23, resultado atual)

Refresh real: `clippia llm-models-refresh --provider nvidia --campaign guillaume-dulude` → **33 modelos**; candidatos embed/clip no cache: `nvidia/embed-qa-4`, `nvidia/llama-3.2-nemoretriever-1b-vlm-embed-v1`, `nvidia/llama-3.2-nv-embedqa-1b-v1`, `nvidia/nemotron-3.5-embed-1b`, `nvidia/nemotron-3.5-embed-8b`, `nvidia/nv-embedqa-mistral-7b-v2`, `nvidia/nvclip`, `snowflake/arctic-embed-l` (todos `pricing=None`, `input_modalities=['text']` genérico no catálogo). **Rerank: zero** neste catálogo. [V]

Probe (10/12 chamadas, POST `/v1/embeddings` em `https://integrate.api.nvidia.com/v1`):

| Alvo | Resultado |
|---|---|
| Texto nos 8 candidatos | `nemotron-3.5-embed-1b/8b` → **HTTP 400** `"DEGRADED function cannot be invoked"`; outros 6 → **HTTP 404** `"Function '<uuid>': Not found for account '…'"` |
| Imagem (frame C2 @28,5s, 768px, 28 KB) no `embed-1b` | 1ª tentativa timeout 120s; retry → mesmo 400 `DEGRADED` |
| Vetores/cossenos | **zero** — nenhuma chamada 200 |

**Veredito G0: VERMELHO** — bloqueio de deployment/rota na conta, distinto do 503 de screening das VLs. Nenhum índice é construído sobre endpoint morto. Re-probe (mesmo roteiro, ~10 chamadas) é o único caminho para verde.

### 7.2 Índice (quando G0 ficar verde)

```
Videos\broll\.metadata\embeddings\
  index.json            # por sha1: modelo, dim, feito_em, tiles[{t, vetor_ref}]
  vectors.npy           # matriz float32 (itens × dim) + tiles (item,tile × dim) [H formato final]
```

- Vetor de consulta: texto do conceito. Vetor de item: tiles da folha (`.frames.jpg`, grade com timestamps) embutidos um a um; agregado = média normalizada dos tiles.
- Chave = `sha1` do manifesto global (mesma identidade de hoje); trocou o arquivo/folha ⇒ hash muda ⇒ re-embute só esse item.
- O índice **não** entra nos manifestos: é projeção derivada, regenerável do zero a partir de `Videos\broll\` + `.metadata\frames\`.

### 7.3 Consulta

```
clippia assets-find --video "noiva chorando" --semantic
clippia assets-find --video "man behind bars" --semantic --campaign guillaume-dulude --limit 6
```

Fluxo: projeção atual (frescor/catálogo) → filtro escopo/domínio → cosseno consulta×(tile|agregado) → ordena → imprime no formato atual + campo `tile_t` quando o match for por tile. Sem índice ou sem rede p/ embutir a consulta ⇒ fallback literal com aviso (RF4).

### 7.4 Contrato do item de índice (exemplo)

```json
{"sha1": "abc123…", "modelo": "nvidia/nemotron-3.5-embed-1b", "dim": 2048,
 "arquivo": "<sha12>-nome.mp4", "folha": "<slug>.frames.jpg",
 "feito_em": "2026-12-23T18:00:00Z", "fonte_sha1": "…",
 "tiles": [{"i": 0, "t": 0.0}, {"i": 1, "t": 2.667}]}
```

## 8. Métricas de sucesso

| Métrica | Alvo | Fase |
|---|---|---|
| Recall conceitual | conceito fora do corpus acha o item certo no top-5 em ≥4 de 5 provas (noiva/prisão/porch/lágrima/barco) | validação pós-índice |
| Latência da consulta (índice pronto) | < 2 s offline (só o cosseno local) | validação |
| Não-regressão literal | `sad/korowai/canoe/hyperbaric/piglet` e união mp4+webm 130/130 idênticos a 2026-12-23 | testes |
| Custo de indexação inicial | teto declarado antes de rodar (130 itens × tiles) e respeitado | execução do índice |

## 9. Riscos (S e P de 1 a 5)

| # | Risco | S | P | S×P | Mitigação | Status (V/H) |
|---|---|---|---|---|---|---|
| R1 | Endpoint seguir DEGRADED/404 na conta (bloqueio total) | 5 | 4 | 20 | Gate G0 antes de qualquer código de índice; re-probe periódico; plano B = CLIP local | [V] probe 2026-12-23 |
| R2 | Screening de imagem (503 histórico das VLs) também barrar o embedding de imagem | 4 | 3 | 12 | Probe separa texto de imagem; se só texto viver, busca texto×descrição manual como modo reduzido (declarar, não fingir) | [H] |
| R3 | Custo pago por tile estourar o teto da indexação inicial | 3 | 3 | 9 | Teto de chamadas declarado + lote incremental; consulta = 1 chamada | [H] catálogo sem preço |
| R4 | Vetor de tile casar conceito errado (falso positivo bonito) | 3 | 3 | 9 | Resultado sempre com folha p/ conferência humana; janela confirmada na folha antes de inserir (regra atual do B-roll) | [H] |
| R5 | Índice desatualizado servir score velho após manifesto novo | 2 | 3 | 6 | Mesma regra de frescor do catálogo (`load_index`): fonte mais nova que o índice ⇒ reindexa ou cai no literal com aviso | [V] padrão já existe |

## 10. Decisões e alternativas descartadas

| # | Decisão | Descartado | Por quê |
|---|---|---|---|
| D1 | API NVIDIA de embeddings como caminho principal | CLIP local | Decisão do usuário 2026-12-23: zero instalação, qualidade multimodal, chave/catálogo já existem. CLIP local é plano B se G0 seguir vermelho |
| D2 | Índice em arquivo local `.metadata\embeddings\` | Vector DB/serviço externo | Acervo é local e pequeno (130); arquivo regenerável basta e não vira fonte de verdade |
| D3 | Plano em PRD antes de implementar | Implementar direto | Decisão do usuário: "só o plano, sem implementar" + probe primeiro mostrou endpoint morto |
| D4 | Embeddings por tile da folha (não por frame solto novo) | Extrair frames dedicados p/ embedding | As folhas já existem com timestamps; reusar evita nova geração e mantém o instante auditável |

## 11. Perguntas em aberto (de verdade)

| # | Pergunta | Por que importa | Default proposto |
|---|---|---|---|
| Q1 | Re-probar a NVIDIA **quando** (e com que frequência) até o G0 ficar verde? | Sem 200 real, o PRD não sai do papel | Re-probe manual a cada retomada do tema; nenhum cron nesta fase |
| Q2 | Se só texto embutir (imagem barrada), o modo reduzido texto×descrição entra no escopo ou o PRD volta p/ CLIP local? | Muda a qualidade do que se busca (conceito visual vs. palavra do humano) | Reduzido só com OK explícito; senão, plano B |
| Q3 | Teto de custo aceitável p/ a indexação inicial (chamadas/valores)? | Catálogo não declara preço hoje [H] | Teto declarado antes de rodar; nunca indexar sem ele |
