# PRD — `clippia asset search`: busca externa de B-roll (clip.cafe primeiro)

**Arquivo:** `docs/prds/asset-search-clipcafe/prd.md`
**Status:** proposto, aguardando OK
**Data:** 2026-12-26
**Documentos irmãos:** nenhum ainda (`plano-implementacao.md`/`gates.md` só após OK do usuário)
**Relação com PRDs anteriores:** encaixa no passo 2 do garimpo (`referencias/garimpo-broll.md` da skill clippia) — biblioteca local continua passo 1. Complementa `docs/prds/busca-semantica-broll/prd.md` (busca semântica **local**, bloqueada no gate G0 de embeddings NVIDIA): lá o vetor é sobre o acervo próprio; aqui o vetor é server-side no corpus externo do clip.cafe. Não substitui `assets-find` nem `download-asset` — estende os dois.

Legenda: **[V]** verificado no repositório ou na sonda ao vivo · **[H]** hipótese a confirmar nos spikes (§9).

---

## 1. Problema

Achar B-roll externo hoje é manual e fora do sistema: browser no YouTube Shorts, inspecionar storyboard na mão, copiar link, chamar `download-asset` chutando `--start/--dur`. O do
cumento de garimpo (`garimpo-broll.md`) já formaliza o processo (biblioteca → preview → download oficial → folha confirmando), mas a **descoberta** (passo 2) não tem comando: depende do agente
navegar na web com browse e raciocinar sobre thumbs um a um. Resultado: lento, não auditável por comando, sem denylist consultável antes de inspecionar, e o conhecimento de "onde
está cada conceito" se perde entre sessões.

O usuário mapeou o clip.cafe (2026-12-26): a busca canônica é `https://clip.cafe/s/<slug-em-ingles>/`, servindo fala ("A line they said") e descrição visual ("A scene you saw" —
*"We search the pictures, not just the subtitles"*), com filtros laterais serializados em querystring. A pergunta deste PRD: **como transformar isso em comando do Clippia, extraindo
das requisições (não do DOM), de forma que a IA ache B-rolls por conceito e o processo caminhe para a automação completa** — começando pelo clip.cafe, com a mesma fronteira servindo
TikTok/YouTube Shorts no futuro.

## 2. Estado atual [V]

| Peça | Onde mora | Uso hoje |
|---|---|---|
| Busca local de vídeo | `clippia assets-find --video` (`app/factories/assets/cli.py:119`) → `catalog.buscar_videos` sobre a projeção do catálogo | score por substring em nome/tags/`visual.description`; só biblioteca própria |
| Busca de imagens | `assets-find` sem `--video` → `meta.find` (`app/factories/assets/meta.py`) | sidecars `visual` v2 |
| Download oficial de B-roll | `clippia download-asset --campaign --clip --url --start --dur` (`app/factories/download/cli.py:45`; núcleo `asset.py:321`) | yt-dlp (`ytdlp.Downloader`) → folha de quadros → visão NVIDIA obrigatória (salvo `--no-describe`) → item no manifesto `episode-assets/2` → refresh do catálogo. Reuso por fonte+trecho (±0,2 s) |
| Garimpo externo | processo do subagente em `referencias/garimpo-broll.md` | biblioteca primeiro; YouTube Shorts sem texto na tela; preview barato (thumb+storyboard `sb0` → `cheat.jpg`); denylist permanente em `Videos\broll\.metadata\research-previews\index.jsonl` por `video_id`; máx. 1 download/conceito (+1 reposição) |
| Preview de candidato | `clippia assets-preview <video_id|URL>` (`app/factories/assets/preview.py`, ainda não commitado na árvore) | passo 0 do garimpo p/ YouTube: excluído sai sem rede; ID novo baixa só thumb+storyboard |
| Schema do item | `normalize_video_meta` (`app/core/asset_schema.py:269`) | `source{site,page,title,channel,upload_date,downloaded_at}` chaves fixas; **extras no topo são preservados**, extras dentro de `source` são descartados |

## 3. Descoberta: a requisição do clip.cafe [V sonda 2026-12-26]

Nada de DOM/bbrowser: o frontend (`js/find.js`, servido cru pelo próprio site) chama JSON puro.

**Busca** — `GET https://clip.cafe/?phrasefind=<q>&sublang=en&from=0&size=90&<filtros>&<escopo>` com header `X-Requested-With: XMLHttpRequest`.

| Param | Valor | Origem |
|---|---|---|
| `phrasefind` | texto livre; aspas = frase exata, `-termo` = exclui (parser servidor) | `find.js:1329` |
| `sublang` | língua da busca (`en` default) — **nunca** `lang` (troca a UI e redireciona) | `find.js:1327` |
| `from`/`size` | paginação; página do site usa 90 | `find.js:1330` |
| `slop`, `names`, `vs`/`vn` (ou `vec=0`) | tokens ecoados da página 0 nas páginas seguintes — sem eles as páginas misturam tiers de match | `find.js:1331,1284` |
| filtros | `title actor character director writer genre rated type audio subs sl yearStart yearEnd durationStart durationEnd` | `find.js:572` |
| escopo | visual: `onlyCaption=on` · fala: `onlyTranscript=on` · ambos: nenhum param | `find.js:735` |
| facetas de cena | `emotion situation shot motion light theme setting` | `find.js:578` |
| `sort` | relevância/views/newest/shortest/longest (valores exatos: spike S4) | `find.js:740` |

**Resposta (página 0):** `{total, results[], facets, related[], didYouMean[], dropTerm, parsed, slop, nameFallback/mixedFallback/titleFallback, vector{S,V,next,legacy}, movies[], searchLang, regionAudio}`. Cada hit:

`clipID, slug, movie_slug, movie_title, movie_year, imdb, title, lineText, season, episode, duration, resolution ("1280x720"), quality ("HD"/"Full HD"/"4K"), audioLangs[], subLangs[], matchIn ("vector"|"scene"|…), matchLang, scene[{k,v}]|null, hlsUrl, mp4Url, sim (visual)`

URLs deriváveis do slug (confirmadas no código do site): poster `https://clip.cafe/img800/<slug>.jpg`, thumb `img400/…`, legenda `vtt/<slug>-<lang>.vtt`, página do clipe `/<movie_slug>/<slug>`.

**Âncora** — `GET /?phraseanchor=<clipID>&q=<q>&sublang=<lang>` → `{startSec, endSec, exact, lang}`. **Só existe p/ hit de fala**: hit visual/vetor toca do 0:00 de propósito (`find.js:1448` — ancorar no meio estragaria a cena descrita).

**Sonda ao vivo:** `phrasefind="couple arguing"` + `onlyCaption=on`, `size=3` → HTTP 200 JSON, `total=300`, `vector.used=true`, topo com `sim≈0,70`, `duration` 39–59 s, `mp4Url`/`hlsUrl` públicos na resposta, sem cookie/login. O endpoint tem **rate limit** próprio: `429` JSON `{rateLimited, retry_after}` é resposta válida e tratada pelo site (`find.js:1342`).

## 4. Objetivos

| ID | Objetivo | Medida |
|---|---|---|
| O1 | `clippia asset search "<descrição EN>"` devolve candidatos **locais + clip.cafe** em JSON estruturado (`--json` → `dados`), ranqueados, sem abrir browser | 1 comando substitui browser+anotação manual no passo 2 do garimpo |
| O2 | Download do candidato escolhido pelo caminho oficial existente (folha → visão → manifesto → catálogo), sem segunda porta de entrada | item com `origin` clip.cafe no manifesto; `asset:<sha12>` resolve no `clip.json` como hoje |
| O3 | Janela limpa de 4–6 s escolhida **antes** do download final, por preview barato com veredito de visão (conceito legível + zero texto) | preview reprovado ⇒ nenhum download; folha final continua portão |
| O4 | Denylist de previews vale p/ clip.cafe desde o dia 1 (excluído nem aparece) | `index.jsonl` com proveniência; busca filtra antes de ranquear |
| O5 | Fronteira de provedor (`Candidate`) estável p/ TikTok/Shorts entrarem sem tocar comando/manifesto | adaptador novo = 1 arquivo novo + registro |

## 5. Não-objetivos (YAGNI explícito)

- **Garimpo 100% automático** (lista de conceitos → download → relatório sozinho): é a fase 2 sobre esta base (§13), não o MVP.
- **Outros provedores** (TikTok, YouTube Shorts como busca): só a fronteira fica pronta; nenhum adaptador além do clip.cafe.
- **Login/conta clip.cafe, PRO/HD, sessão/cokies**: se o mp4 anônimo barrar no spike, o desenho para nesse ponto (§9) em vez de nascer dependente de credencial.
- **Scraping de DOM** da página `/s/`: proibido pelo desenho — só os endpoints JSON que o próprio frontend usa.
- **Re-rankear no cliente**: o servidor já devolve `sim`/relevância e facetas; ordenamos por desempate documentado (§8.2), não reimplementamos busca.
- Tocar no Concat/timeline, no `assets-find` atual ou nos manifestos existentes além do bloco `origin` em item novo.

## 6. Restrições (regras duras do projeto, valem como estão)

- Saídas só via `settings/*.yaml`; nenhuma flag muda diretório de output. `bruto/` e `.llc` somente leitura. Nada em `.clippia/` editado à mão.
- Download externo **só** pelo comando oficial que grava URL/trecho no manifesto (hoje `download-asset`) — yt-dlp direto p/ `assets/` continua proibido.
- Library-first: conceito resolvido na biblioteca não vira download (§8.2 devolve as duas seções; a decisão continua do operador/IA, como no garimpo de hoje).
- Sem vídeo/imagem/voz gerados por IA; sem texto queimado na tela no asset final; sem imagem negativa do convidado — critérios do garimpo (`garimpo-broll.md`) aplicados ao preview (§8.4) e à folha final.
- Segredos nunca impressos; nenhuma credencial nova nesta fase.
- IA **nunca** roda `clip-review`/`gatilhos-approve` (não muda). Rascunho de IA em vídeo continua exigindo pré-voo + OK antes de renderizar (não muda).

## 7. Abordagens consideradas

**A. Só busca** (`asset search` read-only; download manual com URL/start/dur achados na mão).
+ Menos código. − O atrito que motivou o projeto continua: hit visual não tem janela, e `asset:<sha12>`
não nasce sem passar pelo download oficial com os parâmetros certos.

**B. Busca + download integrado (ESCOLHIDA pelo usuário, 2026-12-26).**
`asset search` ranqueia; preview por folha escolhe a janela; `download-asset --from clipcafe:<id>`
reaproveita a cauda atual trocando só a fonte da mídia (adaptador direto mp4/HLS em vez de yt-dlp genérico).
+ Valor imediato no garimpo real; fundação pronta p/ automação total. − Exige os spikes de mídia (§9) antes do código permanente de download.

**C. Garimpo automático completo** (conceitos → busca → preview → download → relatório, sem operador no meio).
+ O destino final declarado. − Veredito de visão e retries por provedor são risco demais p/ nascer junto com o primeiro adaptador; vira fase 2 (§13) sobre B.

Superfícies descartadas no desenho do download: comando novo `asset download` (segunda porta de entrada — divergência de manifesto/visão) e `asset search --download-top1` (mistura leitura com escrita na biblioteca; impossível auditar candidato a candidato). Janela manual `--start/--dur` como padrão também descartada (é o chute que o garimpo atual já sofre); fica como override explícito.

## 8. Desenho decidido

### 8.1 `Candidate` — schema comum aos provedores

`provider, id, title, line_text, page_url, media_url, hls_url, poster_url, duration_s, resolution, quality, source_title, source_year, imdb, season, episode, scene{facetas}, score{sim|None}, match_in, audio_langs, sub_langs` + bloco de proveniência da busca (`query, scope`). Serializa direto no JSON do comando; é também o que o preview e o download consomem — TikTok/Shorts preencherão os mesmos campos (os que não tiverem vêm `None`, nunca inventados).

### 8.2 `clippia asset search`

```
clippia asset search "man walking away in the rain" \
    [--scope visual|dialog|both] [--provider clipcafe|all] \
    [--limit N] [--external-only|--library-only] \
    [--genre G] [--type movies|tv] [--rated R] [--year-start Y] [--year-end Y] \
    [--duration-max S] [--duration-min S] [--title T] [--sort S] [--concept C]
```

- Posicional como `assets-find` (1+ termos; a descrição visual curta em inglês é o caso de uso — `verbo + sujeito + onde`).
- Saída em duas seções (scores de mundos diferentes não se misturam): `library[]` = `assets-find --video` atual (mesmos filtros `--campaign/--domain/--all-domains`); `external[]` = clip.cafe. Com `--json` global, as duas vão em `dados{library, external, total_external, excluded_count}`.
- Default `--scope visual` (`onlyCaption=on`) porque o caso é B-roll; `--concept` grava o conceito na linha do índice quando o candidato for inspecionado (passo 0 do garimpo).
- Candidatos na denylist (§8.7) são filtrados antes de fatiar: busca `size=90`, remove excluídos, corta no `--limit` (backfill — excluído dentro dos primeiros N não encurta a lista); `excluded_count` e `total_external` (= total do servidor, sem o filtro de denylist) vão em `dados`.
- Ordenação externa: ordem do servidor (`sim`), desempate por maior resolução, menor duração. Paginação: MVP = 1 página (`size=90`); tokens `slop/names/vs/vn` ficam encapsulados no adaptador p/ `--offset` na fase 2.
- Erro externo (`429`, não-JSON) **não derruba a seção library**: o comando sai com os resultados locais e `dados.external_error` nomeado. Library-first nunca fica refém da rede.
- Sem resultado: devolve `related[]`, `didYouMean[]`, `dropTerm` do servidor em `dados` (o site já calcula o "tente sem esta palavra") — nunca lista vazia muda.

### 8.3 Adaptador clip.cafe (`app/factories/assets/search/clipcafe.py`)

Só stdlib (`urllib`), transporte injetável p/ teste. Três operações: `search(query, filtros, limit) -> (total, [Candidate])`, `anchor(clipID, q) -> {startSec,endSec}|None` (só `dialog`), `media(candidate) -> caminho local` (mp4Url direto; fallback HLS via ffmpeg — decisão do spike S1). A página `/s/<slug>/` nunca é aberta.

### 8.4 Preview por folha e escolha da janela

O preview mora **só dentro do `download-asset --from`** (§8.5) — `asset search` nunca gasta HLS nem chamadas de visão por hit. Para o candidato escolhido, gerar folha barata **sem baixar o asset final**: frames do HLS em 0/25/50/75% da duração + poster `img800`, tiles pequenos com timestamp queimado (mesmo padrão visual do `cheat.jpg` atual), salvos em `research-previews/<provider>-<id>/` com a linha no `index.jsonl`. A visão (mesma rota NVIDIA dos prompts existentes, via `prompt_store`) devolve veredito estruturado: `{concept_visible: bool, text_in_image: [..], logo_visible: bool, sensitive: str, best_window: [inicio_s, fim_s] (4–6 s)}`. Veredito é cacheado **por candidato+conceito**; conceito diferente re-julga.

- Preview **não aprova** (regra atual do garimpo): `concept_visible=false`, texto visível ou logo visível ⇒ candidato reprovado sem download; a folha do asset baixado continua sendo o portão final. `sensitive` sozinho **não bloqueia** — fica registrado p/ revisão humana (mesma postura da folha final hoje).
- Reprovou por texto/logo ⇒ gravar `excluido` + motivo literal no índice e apagar os previews da pasta (mesma operação de hoje, `assets-preview-exclude`).
- `--start/--dur` explícitos com `--from` = override: dispensam o preview (bypass registrado no `origin`), nunca o caminho normal.
- `--skip-preview` sem `--start/--dur` = erro nomeado (sem janela definida não há o que recortar); com `--start/--dur` equivale ao override acima.

### 8.5 Download: `download-asset --from clipcafe:<clipID>`

`--from` dispensa `--url/--start/--dur` (mutuamente exclusivos com `--url`); `--campaign/--clip` seguem obrigatórios (escopo do manifesto do episódio, como hoje). `--concept "<texto>"` é o que o veredito do preview julga e o que vai p/ o índice: precedência `--concept` > query gravada na busca (`candidate.json`, spike S5) > `--note`; sem nenhum dos três, erro nomeado (nunca julga sem conceito). Fluxo:

1. resolver o candidato (spike S5: cache da busca em `research-previews/<id>/candidate.json` × re-resolução por slug/id — erro nomeado se não resolver);
2. preview (§8.4) → janela; em hit `dialog`, a âncora **sugere** a janela e a visão **decide** quando os dois existem; override `--start/--dur` dispensa o preview (decisão do usuário 2026-12-26);
3. baixar a mídia p/ temp (escrita atômica `.tmp`+rename, pasta temporária some no `finally` — padrão do `ytdlp.py`), recortar a janela com ffmpeg (recodificação, como `download-sections`);
4. **mesma cauda de hoje**, extraída sem duplicar: folha do trecho → visão (obrigatória salvo `--no-describe`) → item no manifesto → `asset:<sha12>` → refresh do catálogo;
5. metadados: `source{site:"clip.cafe", page:<página do clipe>, title, channel:<movie_title>}`, `clip.requested` = janela no clipe-fonte, e bloco novo no topo **`origin`: `{provider, clip_id, slug, imdb, movie_slug, query, scope, sim, scene, match_in, preview_verdict}`** (o normalizador preserva extras no topo — §2).

Reuso (§2, `_candidatos_mesmo_trecho`): hoje casa por `video_id` de YouTube ou URL igual; estender p/ casar `origin.provider+clip_id` com a mesma tolerância de janela, p/ o mesmo trecho clip.cafe não baixar duas vezes. `--with-audio`/`--refresh` valem como hoje.

### 8.6 Erros (todos nomeados, nenhum silencioso)

| Caso | Comportamento |
|---|---|
| `429 {rateLimited, retry_after}` | erro nomeado com o `retry_after` do servidor; nada é gravado |
| resposta não-JSON (dispatch do site devolve HTML em miss de rota) | erro nomeado citando status/content-type — nunca "0 resultados" falso |
| mp4/HLS barrado (401/403/redirect p/ login) | erro nomeado; se o spike S1 mostrar que é o comportamento normal, **o projeto para aqui** e o desenho volta p/ decisão (sem sessão/login escondido) |
| preview reprovado | download aborta antes de gravar asset; veredito+motivo ficam no índice (§8.4) |
| folha final reprova conteúdo (texto/logo/conceito ausente na janela) | comportamento de hoje, sem denylist automático: arquivo preservado, item gravado com o problema sinalizado p/ revisão humana (`visual.text_in_image`/`sensitive`), comando reporta o problema |
| visão da folha final fora do ar | comportamento atual: item `pending` explícito + erro apontando `assets-describe-episode` |

### 8.7 Denylist multi-provedor

`index.jsonl` ganha `source` (`"youtube"` default p/ linhas antigas) e o id vira namespaced (`clipcafe:<clipID>`); campos atuais (`conceito, veredito, motivo, asset_sha12, baixado_em`) iguais. `assets-preview-list` filtra por `--concept` como hoje; busca (§8.2) e preview (§8.4) consultam o índice antes de qualquer rede.

### 8.8 Mapa de código

| Ação | Arquivo |
|---|---|
| novo pacote | `app/factories/assets/search/{__init__,candidates,clipcafe}.py` |
| comando | parser `asset search` ao lado dos `assets-*` em `app/factories/assets/cli.py` (`register()`), núcleo em `search/cli.py` ou no próprio `cli.py` seguindo o padrão das cmds vizinhas |
| preview | estender `app/factories/assets/preview.py` (hoje só YouTube) ou irmão `search/preview.py` consumindo §8.4 — decisão do plano, sem duplicar `index.jsonl` |
| download | `--from` em `app/factories/download/cli.py` + ramo no núcleo `asset.py` (cauda compartilhada; mídia direta via adaptador novo em `search/clipcafe.py`, **não** via `ytdlp.Downloader`) |
| schema | nada no normalizador (extras no topo já preservados); reuso casa `origin` em `asset.py` |
| testes | `test_cli_registry.py` (comando novo), testes do adaptador com fixture JSON, testes do ramo `--from` com transporte/ffmpeg falsos |

Camadas `cli -> factories -> core` intactas; nenhum caminho novo fora de `settings/*.yaml` + `.metadata` existentes.

## 9. Spikes (gate antes do código permanente de download)

Os spikes são a **Fase 0 do plano**, com desfecho registrado antes de detalhar o download (§8.5 depende deles). Cada spike é descartável, com critério de parada escrito antes de rodar:

| ID | Pergunta | Critério de parada |
|---|---|---|
| S1 | `mp4Url` anônimo baixa e aceita seek p/ recorte barato (range) ou só HLS sequencial? | se exigir login sempre ⇒ parar e redesenhar §8.5 |
| S2 | Extrair 4 frames do HLS custa quanto (tempo/bytes)? `master.m3u8` → variante → segmentos | teto: ~2 MB / ~10 s por candidato (espírito KB do garimpo); acima ⇒ preview cai p/ poster+3 frames do mp4 (S1) |
| S3 | yt-dlp genérico resolve a página do clipe ou o mp4Url? (fallback, não caminho principal) | informativo; não bloqueia |
| S4 | Valores exatos dos enums do form (`genre`, `rated`, `type`, `sort`, facetas) | harvest do HTML do form; divergência ⇒ ajustar §8.2 |
| S5 | Re-resolver candidato por `clipID`/slug no download (sem cache da busca) é confiável? | se não ⇒ cache `candidate.json` (§8.5.1) vira desenho |

## 10. Testes

- Adaptador: fixture JSON gravada da página 0 (sanitizada) → `Candidate`s certos; `429`/não-JSON viram os erros de §8.6; paginação não vaza p/ fora do adaptador.
- Comando: `asset search` com transporte falso devolve as duas seções; excluído some da lista com `excluded_count`; registry atualizado.
- Download `--from`: preview reprovado ⇒ nenhum arquivo novo; preview aprovado ⇒ folha+visão+manifesto com `origin`; reuso por `origin.clip_id`+janela.
- Nenhum teste bate na rede real. Smoke manual final: 1 conceito real de ponta a ponta (busca → preview → download → folha lida), registrado no plano.

## 11. Riscos e pendências

- **API não-oficial**: os endpoints são os do frontend público, sem contrato; podem mudar sem aviso (o próprio código do site documenta dispatch frágil). Mitigação: adaptador isolado, erros nomeados, fixture de teste.
- **Rate limit / volume**: desconhecido o teto anônimo; o desenho trata `429` como resposta normal e não faz retry automático agressivo.
- **Qualidade**: `mp4Url` vem em resolução variada (HD→4K nos hits); versões "HD melhor" são upsell PRO no site — aceitamos a qualidade do `mp4Url` público e registramos `resolution/quality` no `origin`.
- **Licença**: footage de terceiros (`defaults.license="third-party"` como hoje); revisão humana de `visual.sensitive` segue obrigatória. Este PRD não muda a postura jurídica do download-asset atual.
- **`sim` alto ≠ conceito legível**: vetor casa "parecido"; é por isso que preview+folha continuam portões, não o ranking.

## 12. Critérios de aceite

1. `clippia asset search "woman looking out window" --json` (global) devolve `dados.external[0]` com `clipID, slug, mp4_url, poster_url, duration_s, sim` — sem browser, sem DOM.
2. Conceito já na biblioteca aparece em `dados.library` e o operador resolve sem download (library-first preservado).
3. `download-asset --campaign <c> --clip <C##> --from clipcafe:<id>` baixa recorte de 4–6 s da janela do preview, gera folha, preenche `visual` pela visão e grava item com `origin.provider="clipcafe"`.
4. Candidato excluído no índice não aparece na busca seguinte nem gera preview.
5. Preview com texto visível aborta o download com motivo literal no índice.
6. Suíte verde (`clippia test`), nenhum teste com rede.

## 13. Futuro (fora deste PRD)

- **Fase 2 — garimpo automático**: orquestrar §8.2+§8.4+§8.5 por lista de conceitos (slots do `broll.md`/fase 3 do Concat), com relatório `RESOLVIDO/BAIXADO/NÃO ENCONTRADO` do formato atual.
- **Provedores TikTok/YouTube Shorts**: adaptadores novos realizando a mesma fronteira `Candidate` (busca deles é outra conversa — provavelmente yt-dlp/browser, com preview por storyboard como hoje).
- **Semântica local** (`busca-semantica-broll`): quando o gate G0 destravar, `library[]` ganha modo semântico sem mudar este comando.

## 14. Decisões registradas

Do usuário (2026-12-26): nível **B** (busca+download); janela por **preview em folha**; download estendendo **`download-asset`** (porta única); override de janela só com `--start/--dur` explícitos; conceito do preview via `--concept` no download (precedência no §8.5). Chamadas minhas, marcadas p/ correção: duas seções library/external sem mistura de scores; `origin` no topo do item; denylist namespaced no mesmo `index.jsonl`; preview só dentro do download (search nunca gasta visão); erro externo não derruba a seção library; nenhum login nesta fase. O resto (§8.3 transporte, flags exatas do ffmpeg, harvest de enums) é do builder dentro destas fronteiras.

**Baseline:** a árvore de trabalho suja (incl. `preview.py` não commitado) é a base — o plano começa confirmando os testes atuais de preview verdes antes de tocar nos arquivos. Nada é commitado por este desenho sem instrução.
