# Design — B-roll descoberto automaticamente (descoberta assistida)

- **Data:** 2026-12-18
- **Status:** desenho aprovado pelo usuário em conversa (escopo + decisões do builder-check incorporadas abaixo)
- **Escopo escolhido:** descoberta assistida **com lista antes de baixar**; seed **adiado** (formato curado quando entrar); busca de fontes **manual pelo usuário no interino** e canais curados de Shorts **futuro adiado** (decisão 2026-12-18)
- **Não é:** implementação. Código só depois do plano aprovado.

## 1. Intenção

Hoje o fluxo de B-roll fecha em diagnóstico (`clip-broll-status`, preflight, `PENDENCIAS.md`), mas **ninguém busca/baixa** o asset de um slot `pendente`: o agente planeja (`broll.md` com `mostrar`/`busca`), o reuso promove o que já existe e o resto volta para o operador caçar URL, baixar, conferir manifesto e editar o plano à mão. Precisamos de mais B-rolls vindos de campanhas/agentes automaticamente — sem afrouxar os gates.

## 2. Estado atual (verificado no repo e testado localmente)

- `asset-library-catalog` está fechado/implementado: catálogo único por sha1 (`asset/1`, `catalog-index/1`); `resolve_asset` resolve episódio → outros episódios → biblioteca global. O catálogo é a “pasta única lógica” dos B-rolls; a fonte física segue por episódio (`assets/<ep>/broll/` + manifesto do episódio), sem cópia física global.
- `broll-biblioteca`: o doc diz “proposto”, mas o código já absorveu RF1/RF3/RF5 — `broll_reuse.build_index` consome a projeção (com `duration_s` em memória), `_promovivel` exige `usable()` + `read_by` + não-sensível, sugestões vão no retorno (RF8) e `download_asset` dispara `refresh_projection`.
- **Divergência:** hoje `_flags` trata `visual.read_by` (preenchido pela **visão**, não por humano) como “revisado”, embora o PRD diga “revisão é ato humano”. Decisão do usuário (builder-check Q2): **duas etapas** — visão descreve, humano confirma (§6.4).
- `broll-planejador`: `montar_plano_broll` já gera `_fontes/<v>/broll.md` (pontos por código, texto IA opcional, reuso só-leitura).
- `broll-integracao-fluxo` (Pri 5): Fase 1 implementada (`clippia clip-broll-status`); Fases 2–3 pendentes.
- `workflow-pendencias-pos-make` (Pri 3): Fases 1–2 implementadas; Fase 3 pendente. A “1 passada” só preenche B-roll quando o asset **já existe**.
- `download-asset` baixa um trecho por comando manual (`--url/--start/--dur`, ≤20s, clipe já existente), gera folha, descreve por visão (não bloqueante), grava manifesto do episódio e atualiza a projeção. **Não existe busca no código.**
- **Shorts (testado no yt-dlp local, 2026-12-18):** o prefixo `youtube:shorts:` é rejeitado (“Unsupported url scheme”); a URL de resultados com filtro `sp=` de Shorts devolveu vídeos normais longos (180s–7639s); `--match-filter "duration < 61"` sobre `ytsearch8` não retornou itens. Logo, “só Shorts” **não** vem de prefixo/filtro de URL: vem de busca normal com pool maior + filtro por metadados (URL `/shorts/`, vertical `height>width`; duração como apoio, pois Shorts podem passar de 60s).
- Defeito concreto: se a 1ª execução baixou mas a visão falhou (`read_by` vazio), a dedupe não reutiliza e a 2ª execução com o mesmo `url+start+dur` morre com “já existe (não sobrescrevo)”.

## 3. Objetivos

1. Para cada slot `pendente`, mostrar uma **lista ranqueada de candidatos** (metadados, sem baixar) a partir da query planejada; o download acontece **depois** da escolha.
2. Candidato baixado alimenta manifesto do episódio + projeção do catálogo, para o próximo `make` reusar; `ok` automático só após confirmação humana (§6.4).
3. Encaixe só com evidência completa; o resto fica `pendente` com motivo e candidatos visíveis.
4. Seed por campanha entra depois (adiado), em formato curado, sem deixar o desenho travado pela campanha do drop.

## 4. Não-objetivos

- Sem detector automático de logo; revisão visual segue humana, sobre folha/`credit`.
- Sem auto-aprovar sensível/não-confirmado por humano; sem inventar licença/`ai_generated`/confirmação.
- Sem vídeo/imagem/voz gerados por IA; sem imagem negativa do convidado/citados.
- Sem baixar “no chute”: lista nasce da query do slot; download só após escolha na lista.
- Sem campo novo de exclusões agora: critério segue em prosa (`documentos/REGRAS.md` da campanha), lido pelo agente na escolha e aplicado na revisão pós-download (§6.3) — decisão do usuário.
- Sem mudar paths/receita/`segments`/`parts`/timing; encaixe só toca `arquivo`/`src_start`/`status`.
- Sem render automático; `clip-review`/`gatilhos-approve` seguem humanos.

## 5. Abordagens consideradas

| Abordagem | Resumo | Decisão |
|---|---|---|
| **A. Descoberta assistida com lista primeiro (escolhida)** | Lista ranqueada por metadados → escolha → download da janela → folha/visão → confirmação humana → encaixe | **Escolhida** (usuário) |
| B. Só encaixe do que já existe | Fases 2–3 sem busca/download novos | Descartada: não resolve “achar B-roll” |
| C. Autônomo total | Busca/baixa/escolhe/encaixa/libera render sem humano | Descartada: viola gates dos PRDs |

## 6. Desenho

### 6.1 Seed por campanha (adiado)

- **Fora do pacote inicial.** Quando entrar: formato **curado** `{campanha/episódio do drop, url, start, dur, note}` por item (reusa direto o núcleo de download), destino `assets/<ep>/broll/` da campanha do lançamento; visibilidade global via projeção do catálogo. Nenhuma campanha nova é criada por este desenho.

### 6.2 Reuso (existente, com a correção do gate)

`swarm make` → `broll.md` → `broll_reuse.preencher` sobre a projeção. Após a Fase 0 (§7), “revisado” para promoção passa a ser a **confirmação humana** (§6.4), não mais o `read_by` da visão; `read_by` continua como evidência (“descrito por visão”).

### 6.3 Descoberta por slot — lista primeiro, baixa depois (ADIADO)

> **Decisão do usuário (2026-12-18):** a busca de fontes segue **manual por ele** no interino; descoberta automática por canais curados de Shorts fica para o **futuro adiado** (ele irá achando os canais). Interino: operador informa `url+start+dur` (ex.: Short do canal no navegador) via `download-asset`; §§6.4–6.5 (confirmação/encaixe/diagnóstico) seguem automáticos. As Tasks 4–5 do plano ficam adiadas com este desenho.

Entrada: linhas `pendente` (`busca` EN + âncora + janela ≤ slot). Por slot:

1. **Re-checar reuso** na projeção do catálogo (seed/baixa nova desde o make).
2. **Listar candidatos (sem baixar):** busca plana com pool maior que o retorno desejado (ex.: `ytsearch20`, configurável); enriquecer a shortlist (top ~8 por título) com metadados completos: `duration`, `width/height`, `webpage_url`, capítulos/descrição com timestamps, canal. Filtro opcional “só Shorts” = metadado: URL `/shorts/` **e/ou** vertical (`height>width`), nunca só duração. Ranquear por termos da query em título/canal/capítulos; agente aplica a prosa de `REGRAS.md` (imagem negativa/logos) nesta escolha.
3. **Apresentar a lista** (id, título, canal, duração, aspecto/Shorts?, timestamp sugerido) e parar para escolha (humano/agente). Nada é baixado antes da escolha.
4. **Escolher a janela no download:** timestamp de capítulo/descrição que casa com os termos da query; sem casamento, `start=0`. Trecho continua ≤20s (teto atual do núcleo). Para Shorts, o mesmo: janela dentro do próprio Short.
5. **Baixar o escolhido** reusando o núcleo de `download_asset` (arquivo em `assets/<ep>/broll/`, folha 1fps, visão → `visual/read_by`, manifesto do episódio, `refresh_projection`). Candidato baixado **não** é encaixado automaticamente nesta etapa.
6. **Relatar** por slot: lista, escolhido, caminho do asset, flags e folha — consumido por `clip-broll-status`/`PENDENCIAS.md`.

Resolução de impasse (Fase 0): visão falhou → reexecução redescreve/retoma o item; já descrito → reutiliza sem rede.

### 6.4 Confirmação humana e encaixe (duas etapas)

1. Descoberta baixa e descreve; item fica como **candidato** (flags: descrito por visão, licença default do download, `ai_generated` default, `sensitive` da visão).
2. Operador confere folha + `credit` e **confirma** (licença/não-IA/logo) por um marcador novo no item do manifesto que **sobreviva** a `normalize_video_meta` e à projeção do catálogo (round-trip testado; `normalize_visual` hoje descarta extras).
3. Só então o encaixe grava `arquivo`/`src_start`/`status=ok` no `broll.md` (atômico, só essa linha), e só com: arquivo existe + manifesto presente + confirmado por humano + `ai_generated != true` + `visual.sensitive` vazio + licença conhecida (`usable()`) + duração/`src_start` coerentes. Logo nunca é marcado limpo por máquina.

### 6.5 Fechamento

`clip-broll-status`/`PENDENCIAS.md`: por slot, estado, lista de candidatos, escolhido, confirmação pendente/ok e próximo comando único. Preflight de B-roll sem ERRO (slots preenchidos) é condição do gate “pronto pra revisão humana”; sem render automático.

### 6.6 Contrato de candidatos

```json
{"arquivo": "asset:9f2c1ab04e77", "src_start": 3.5, "score": 6.0,
 "origem": "biblioteca", "nome": "ali-tyson-1990.mp4",
 "flags": {"revisado_humano": true, "descrito_visao": true, "sensitive": false,
           "ai_generated": false, "licenca": "third-party", "duration_s": 12.4}}
```

### 6.7 Peças (a detalhar no plano)

- `app/factories/download/asset.py`: núcleo reusável (download+folha+visão+manifesto) + retry sem `read_by`.
- `app/core/asset_schema.py` + `app/factories/assets/catalog.py`: marcador de confirmação humana sobrevivendo à normalização/projeção.
- `app/factories/edit/broll_reuse.py`: `revisado` = confirmação humana; candidato com `flags` completas.
- Descoberta (comando a definir no plano): lista por metadados → escolha → núcleo de download → candidato.
- `broll_diag`/`PENDENCIAS`/workflow: candidatos, confirmação e próximo comando por slot.
- Testes: retry, lista sem rede (runner/metadata fake), filtro Shorts por metadado, gate em 2 etapas (cada motivo nega), round-trip do marcador, reuso não-confirmado nunca `ok`.

## 7. Fases (ordem)

0. **Retry + marcador + gate:** corrigir retry do download; marcador de confirmação humana (schema+projeção); `_promovivel` passa a exigir confirmação humana. Gate: testes de round-trip e de promoção.
1. **Descoberta lista→download (ADIADA):** comando/stage que lista candidatos por metadados (com opção só-Shorts por metadado), baixa só o escolhido e registra candidato. Gate: lista reproduzível com fixture; download com runner fake. Interino manual via `download-asset`.
2. **Encaixe após confirmação:** confirmação registrada → encaixe atômico no slot; motivos nomeados. Gate: nenhum `ok` sem confirmação (teste por motivo).
3. **Fechamento:** `clip-broll-status`/`PENDENCIAS.md`/workflow apontam lista, confirmação e próximo comando; preflight limpo no gate de revisão. Gate: clipe com slots ok passa no critério de B-roll.
4. **Seed (adiado):** lista curada por campanha quando o usuário confirmar a campanha do drop.

## 8. Critérios de aceite

- Slot `pendente` gera lista ranqueada **sem baixar nada**; download só após escolha.
- Filtro “só Shorts”, quando ligado, usa metadados (URL `/shorts/` e/ou vertical); prefixo `youtube:shorts:` não é usado.
- Nenhum `ok` automático sem confirmação humana registrada; visão sozinha nunca promove.
- Candidato baixado aparece no manifesto com folha e flags; reexecução não trava em “já existe”.
- Após confirmação+encaixe, preflight sai sem ERRO de B-roll nos slots preenchidos; pendências seguem nomeadas.
- Nenhum passo muda `segments`/`parts`/timing/receita/paths; escrita atômica; `bruto/` intacto.

## 9. Riscos

| Risco | Mitigação |
|---|---|
| Candidato com logo/terceiro | Confirmação humana sobre folha/`credit`; sem “limpo de logo” automático |
| Visão erra `sensitive`/tags | Evidência, não verdade; humano confirma antes do `ok` |
| Defaults do download (`third-party`, `ai_generated=false`) | Só valem como candidato; confirmação humana é o gate |
| Busca retorna irrelevante/longo | Lista primeiro com metadados; pool maior + shortlist; download só do escolhido |
| Retry travado | Fase 0 com teste |

## 10. Relação com os PRDs

- `broll-integracao-fluxo` (Pri 5): Fases 2–3 implementadas por este desenho (descoberta = “resolver candidato” do §4.1 com fonte definida pelo plano).
- `broll-biblioteca`: consome RF1/RF3/RF5/RF8; entrega RF2 (flags) e corrige a divergência “revisado” para o texto do PRD (ato humano).
- `broll-planejador`: consome plano/tempos já implementados.
- `workflow-pendencias-pos-make` (Pri 3): Fase 3 é o fechamento (§6.5).
- `asset-library-catalog` (fechado): nenhuma mudança de schema persistido além do marcador de confirmação, validado por round-trip.

## 11. Decisões registradas (builder-check, usuário, 2026-12-18)

1. Momento da busca: **lista antes de baixar**; opção só-Shorts por **metadados**.
2. Gate: **duas etapas** com confirmação humana antes do `ok`.
3. Seed: **adiado**; formato futuro **curado** `{url,start,dur,note}` na campanha do drop.
4. Exclusões: **só prosa** (`REGRAS.md`) + revisão pós-download; sem campo novo em `gatilhos.yaml`.
5. Pasta única de B-rolls: **lógica** (catálogo por sha1), não física; fonte segue por episódio.
6. Busca de fontes: **manual pelo usuário no interino**; canais curados de Shorts = futuro adiado (ele encontrará os canais e entregará a lista).
