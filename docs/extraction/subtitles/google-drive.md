# Extração de legenda/transcrição de vídeo do Google Drive

Como obter a transcrição de um arquivo de vídeo hospedado no Google Drive (painel
“Transcrição” do player), testado via browse no arquivo `clipping batch.mp4`
(id `1JSCu260TMlb3vmHcOpXqEpGUpM_drzAa`, 10:58, 2,0 GB) da campanha Reach
*$20,000 Double Coverage x Jake Paul* — em 2026-12-19.

Há **dois caminhos**: o DOM harvest (funciona hoje, tempos em segundos inteiros
por segmento) e o caminho exato via requests (playback → timedtext), que está
quase fechado — falta o parâmetro da requisição da trilha (seção 3).

> Segredos: a `key` do serviço de vídeo e o `authpayload` das URLs são valores
> de sessão/versão do player. **Nunca** grave os valores literais em repo/doc —
> abaixo só aparecem placeholders `<...>` e como obtê-los em runtime na aba.

---

## 1. Método que funciona hoje: harvest do painel Transcrição (DOM)

### Pré-condições na aba

- Abrir o arquivo no browser logado (`browse navigate` para
  `https://drive.google.com/file/d/<FILE_ID>/view`) e **dar play / interagir**
  até o botão `Transcrição` habilitar. Observado: em aba recém-aberta o botão
  ficou `disabled` por >20 s; na aba em que o usuário já tinha dado play e
  aberto o painel, os segmentos estavam no DOM.
- O painel aberto tem uma caixa “Pesquisar transcrição” e linhas por segmento.

### Estrutura no DOM (o que procurar)

Cada segmento do painel é uma linha `div.JnEIz` contendo:

- um `div.QvmvOc` só com o timestamp `m:ss`;
- o texto da fala (pode começar com `>>` = troca de locutor);
- um rodapé `Copiar link para esta transcrição` (descartar).

Atenção a falsos positivos fora do painel: a barra de progresso também tem
folhas `m:ss` (tempo atual/duração e preview de scrub `5:16`). Filtre **só**
por `div.JnEIz`.

### Colheita (browse eval)

Lógica usada (rodar via `browse.eval` na aba do Drive): coletar todas as
linhas, rolar o container do painel até o fim (o painel pode não renderizar
tudo de uma vez), deduplicar por timestamp e exportar:

```js
(async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const segs = new Map();
  const collect = () => {
    document.querySelectorAll('div.JnEIz').forEach(row => {
      const lines = (row.innerText || '').split('\n').map(s => s.trim()).filter(Boolean);
      const tIdx = lines.findIndex(s => /^\d{1,3}:\d{2}$/.test(s));
      if (tIdx < 0) return;
      const text = lines.filter((s, i) => i !== tIdx && !s.startsWith('Copiar link'))
        .join(' ').replace(/\s+/g, ' ').trim();
      if (text) segs.set(lines[tIdx], text);
    });
  };
  collect();
  // container rolável = primeiro ancestral do 1º segmento com overflow
  let sc = null; const first = document.querySelector('div.JnEIz');
  if (first) { let p = first; while (p) { if (p.scrollHeight > p.clientHeight + 50) { sc = p; break; } p = p.parentElement; } }
  if (sc) {
    let guard = 0;
    while (guard++ < 90) {
      sc.scrollTop = Math.min(sc.scrollTop + sc.clientHeight * 0.85, sc.scrollHeight);
      await sleep(300); collect();
      if (sc.scrollTop >= sc.scrollHeight - sc.clientHeight - 2) break;
    }
    collect();
  }
  const toSec = t => { const [a, b] = t.split(':').map(Number); return a * 60 + b; };
  const arr = [...segs.entries()]
    .map(([t, text]) => ({ t, start: toSec(t), text }))
    .sort((x, y) => x.start - y.start);
  // download do JSON colhido via blob (cai em ~/Downloads)
  const blob = new Blob([JSON.stringify({
    source: 'google-drive-transcript', harvested_at: new Date().toISOString(), segments: arr
  }, null, 1)], { type: 'application/json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob); a.download = 'ep002-drive-transcript.json';
  document.body.appendChild(a); a.click(); a.remove();
  return { count: arr.length, first: arr[0], last: arr[arr.length - 1] };
})()
```

Resultado obtido no caso real: **175 segmentos, 0:00 → 10:55, nenhum gap >25 s**
(fim do vídeo: 657,6 s por ffprobe).

### Saídas geradas a partir da colheita

Arquivos finais na campanha (padrão reusável):

| Arquivo | Conteúdo |
|---|---|
| `transcricao/ep002.drive.json` | JSON cru da colheita (`{source, file, harvested_at, segments[{t,start,text}]}`) |
| `transcricao/ep002.drive.txt` | `'[mm:ss] texto'` por segmento (leitura/moments) |
| `transcricao/ep002.yt.json` | mesmo schema de palavras do Whisper (`segments[].words[]{w,s,e}`), palavras derivadas interpolando dentro de cada segmento (início da próxima = fim da anterior) — **provisório** |
| `transcricao/ep002.yt.units.json` | units (`build_units`) sobre o `.yt.json` — provisório |

Derivação (no caso real: 2211 palavras, 170 units) via `factories.stages.captions.montar_segmentos`
+ `factories.stages.units.build_units` do repo `clippia`, tokens com prefixo
`>>` limpos. **Limite de precisão**: timestamps são do painel (segundo inteiro,
por segmento) e tempos de palavra são interpolados — serve para descoberta de
moments; corte fino continua exigindo Whisper/`align` sobre o MP4 baixado.

---

## 2. Caminho exato via requests (investigação com network capture)

### 2.1 Captura das requisições (browse)

Procedimento que usamos:

1. `network start` na aba do Drive (tipos `XHR`/`Fetch`), recarregar a página.
2. A requisição-chave do player é:
   `GET https://workspacevideo-pa.clients6.google.com/v1/drive/media/<FILE_ID>/playback?auditContext=forDisplay&key=<KEY>&%24unique=<...>`
   (a captura do browse mostra os **nomes** dos parâmetros; valores de
   segredo vêm redigidos para o agente).
3. Sem a `key`, o mesmo fetch retorna `403 PERMISSION_DENIED` — a key é a do
   JS público do player (padrão `AIza...`), localizada em runtime nos scripts
   da página:

```js
const hay = document.documentElement.innerHTML + '\n' +
  [...document.scripts].map(s => s.textContent || '').join('\n');
const key = hay.match(/AIza[0-9A-Za-z_-]{20,}/)?.[0];
```

Fazer isso **dentro** de um único `eval` (mundo `main`) para a key nunca sair
da aba; os retornos ao agente devem ser só estatísticas/estruturas.

### 2.2 Resposta do playback

`GET .../playback?auditContext=forDisplay&key=<KEY>` (com cookies da sessão)
retorna JSON (28.851 bytes no caso) com chaves de topo:

`mediaStreamingData`, `mediaMetadata`, `thumbnails`, `timedTextDetails`,
`playerConfig`, `videoStoryboard`, `chapterInfo`.

- `mediaStreamingData.serializedHouseBrandPlayerResponse` = player response
  do YouTube (`streamingData`, `playbackTracking`, `videoDetails`,
  `playerConfig`) — **sem `captions`** nesta resposta (busca por
  `captionTracks` no JSON inteiro: 0 hits).
- `timedTextDetails` = `{ timedTextBaseUrl, expireTime }` — a URL assinada do
  timedtext deste arquivo (`id=<FILE_ID>&vid=<...>&authpayload=<...>`,
  expira em ~3 h). É daqui que sai tudo abaixo.

### 2.3 Lista de trilhas (funciona)

`GET <timedTextBaseUrl>&type=list` → `200` com:

```xml
<transcript_list docid="<DOCID>">
  <format fmt_code="1" default="true"/><format fmt_code="srv2"/>
  <format fmt_code="srv3"/><format fmt_code="ttml"/><format fmt_code="vtt"/>
  <track id="0" kind="asr" name="" lang_code="en" lang_translated="English"/>
</transcript_list>
```

### 2.4 Busca da trilha (PONTO ABERTO)

Todas as tentativas de baixar a trilha ASR retornaram **400 genérico**
(“Error 400 — Solicitação inválida”, sem detalhe do parâmetro):

| Variação | Resultado |
|---|---|
| `&lang=en&fmt=srv3` | 400 |
| `&lang=en&kind=asr&name=&fmt=srv3` | 400 |
| `&lang=en&kind=asr&name=&fmt=vtt` / `&lang=en&fmt=vtt` | 400 |
| `&fmt=json3` (qualquer combinação) | 400 (formato nem está na lista) |
| `&docid=<DOCID>&lang=en&fmt={srv3,srv2,1}` | 400 |
| trocar `id=<DOCID>` na base + `&lang=en&fmt=srv3` | 400 |

Pistas já levantadas:

- O bundle `house_brand_player_es6.js` monta `captionTracks` a partir do
  player response (`b.captionTracks`, campo `baseUrl` processado por `ZK(...)`)
  — mas a resposta do playback acima não traz `captions`; o endpoint/request
  que o player usa **com** captions ainda não foi isolado.
- Os bundles externos do Drive e os inline **não** contêm o literal
  `timedtext` nem `type=list` — a busca da trilha é do player (iframe
  `youtube.googleapis.com`), não da página-mãe.
- O botão `Transcrição` na aba nova ficou `disabled` por >20 s (o fetch do
  painel provavelmente só dispara com o player pronto/tocando) — por isso a
  captura “abrir o painel” ainda não pegou a requisição da trilha.

**Próximos passos para fechar o exato** (ordem sugerida):

1. Na aba onde o painel já abriu uma vez (botão habilitado): `network start` →
   fechar painel → reabrir (ou dar play) → `network stop` e listar os
   *nomes* de parâmetros da requisição nova (provável path
   `drive.google.com/timedtext` com 1–2 params a mais, ex. `docid`/`v`/`tlang`).
2. Ou, dentro do iframe do player, inspecionar o objeto do embed player
   (`getCaptionTracks()` da API de embed) e a `baseUrl` que ele recebe.
3. Confirmar a semântica do `srv3` baixado (`<p t=… d=…><s t=… d=…>palavra</s>`:
   `s/@t` é offset dentro do `p` — validar contra um timestamp conhecido do
   painel, ex. `[9:18]`).

---

## 3. Roteiro para virar script (quando o passo 2.4 fechar)

```
1. Obter key atual do JS do player (regex AIza… nos scripts da página/bundle
   público) — nunca hardcodar; o hash da pasta do bundle muda por versão.
2. GET workspacevideo-pa…/v1/drive/media/{fileId}/playback?auditContext=forDisplay&key=…
   (cookies de sessão logada) -> timedTextDetails.timedTextBaseUrl
3. GET {base}&type=list -> docid + trilhas (kind=asr, lang_code)
4. GET {base}&<params-da-trilha>&fmt=srv3 -> XML com tempos por palavra (ms)
5. Converter srv3 -> segments[].words[]{w,s,e} (absoluto = p/@t + s/@t)
   e gravar no schema provisório (<ep>.yt.json) + .txt com [mm:ss]
```

Armadilhas conhecidas:

- `authpayload` expira (~3 h no caso observado) — gerar a base URL na hora do uso.
- `fmt=json3` **não existe** neste endpoint (lista: `1`, `srv2`, `srv3`, `ttml`, `vtt`).
- `DOMParser.parseFromString` no mundo `main` bate em Trusted Types — usar
  regex ou o mundo isolado para parsear XML/HTML recuperado.
- Não confundir os `m:ss` da barra de progresso/scrub com segmentos do painel.
- É download de legenda de conteúdo de terceiros para campanha comercial —
  conferir termos da campanha antes de automatizar em escala.

---

## 4. Evidência do caso trabalhado (2026-12-19)

- Arquivo: `clipping batch.mp4` (Drive `1JSCu260TMlb3vmHcOpXqEpGUpM_drzAa`),
  10:58 no player; ffprobe do MP4 baixado (2.148.459.285 bytes): H.264
  1920×1080 + AAC, 657,59 s.
- Painel: 175 segmentos, 0:00–10:55, sem gaps >25 s; primeiro segmento
  “What was it like fighting Mike Tyson?”.
- Derivado: 2211 palavras interpoladas → 170 units provisórias.
- `type=list`: `docid` presente, 1 trilha ASR `en`. Trilha em si: ver §2.4.
