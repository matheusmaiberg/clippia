# Leitura da timeline

## Índice
- Fonte da verdade: timeline_read x project_get
- Leitura enxuta (helper de projeção filtrada)
- Mapear fala → corte (sourceStart, speed, scale)
- Conferir estado antes de editar

## timeline_read x project_get

- **`timeline_read`** — leitura compacta da timeline selecionada: lanes/clips em ordem de tempo, mídias, ids. Use para entender **o que toca quando**.
- **`project_get`** — documento inteiro do projeto (todos os itens, lanes, títulos com conteúdo/estilo). Use para inspecionar **conteúdo e estilo** de um clipe específico (ex.: legenda tem `words`? `word_looks`? qual `font_size`?).

Regra: leia com `timeline_read` para estrutura; confirme com `project_get` só o item que você vai tocar. Não despeje o documento inteiro sem recorte — custa tokens e esconde o problema.

## Leitura enxuta (helper de projeção filtrada)

`timeline_read` cru devolve a timeline ativa **e o binário inteiro de mídias do projeto** (~200 itens no DC 002) — isso nunca volta ao contexto. Rode sempre a projeção abaixo **dentro do `execute`** e retorne só o objeto projetado: clips da timeline ativa, agrupados por lane, mídia resolvida **só para os clips incluídos** pelos filtros.

| Chamada | Campo em `F` | Efeito |
|---|---|---|
| `--lane <trackId>` | `lane` | só clips dessa lane |
| `--kind <kind>` | `kind` | só clips desse kind (`video`/`audio`/`title`…) |
| `--janela <ini> <fim>` | `janela: [ini, fim]` | só clips que sobrepõem a janela (s) |
| `--refs <id1,id2,…>` | `refs: [...]` | só os clip ids listados |

Filtros combinam com `AND`. Sem filtro, a projeção devolve a ativa inteira — use só quando ela for curta; retorno grande ⇒ estreite (`--lane`/`--janela`/`--refs`) em vez de aceitar o dump. Alvo: ≤3 leituras filtradas e 0 reaberturas por montagem (1 `project_open` + 1 `selectTimeline`).

```js
// Projeção filtrada: devolve SÓ isto — nunca retorne `tl` nem `tl.media`.
const P = "C:\\Users\\mathe\\Desktop\\Concat\\DC 002"; // path absoluto (enderecos.md/settings)
const F = { lane: null, kind: null, janela: null, refs: null }; // --lane/--kind/--janela/--refs

const tl = await tools.concat.timeline_read({ path: P });
const T = tl.timeline || {};
const tracks = T.tracks || tl.tracks || [];
const allClips = T.clips || tl.clips || [];
const refs = F.refs ? new Set(F.refs) : null;
const passa = (c) =>
  (!F.lane || c.track === F.lane) &&
  (!F.kind || c.kind === F.kind) &&
  (!F.janela || (c.start < F.janela[1] && c.end > F.janela[0])) &&
  (!refs || refs.has(c.id));
const included = allClips.filter(passa);
// Mídia: resolvida só agora, só para os ids dos clips incluídos.
const mediaName = (id) => (tl.media || []).find((m) => m.id === id)?.name ?? null;
const r3 = (n) => (typeof n === "number" ? Math.round(n * 1000) / 1000 : null);
const efeitosDe = (c) =>
  [...(c.effects || c.videoEffects || []), ...(c.audioFilters || [])]
    .map((e) => (typeof e === "string" ? e : e.package || e.id || e.name))
    .filter(Boolean);
const projClip = (c) => {
  const mid = typeof c.media === "string" ? c.media : c.media?.id;
  const textoBruto = typeof c.text === "string" ? c.text : (c.text?.content ?? c.content?.title?.content ?? null);
  return {
    id: c.id, kind: c.kind, start: r3(c.start), end: r3(c.end), dur: r3(c.duration ?? c.dur),
    media: (typeof c.media === "object" ? c.media?.name : null) || (mid ? mediaName(mid) : null) || c.name || null,
    ...(c.sourceStart != null ? { sourceStart: r3(c.sourceStart) } : {}),
    ...(c.speed != null ? { speed: r3(c.speed) } : {}),
    ...((c.scale ?? c.transform?.scale ?? c.picture?.scale) != null
      ? { scale: r3(c.scale ?? c.transform?.scale ?? c.picture?.scale) } : {}),
    ...(c.volume != null ? { volume: r3(c.volume) } : {}),
    ...(textoBruto ? { texto: String(textoBruto).replace(/\s+/g, " ").slice(0, 80) } : {}),
    effects: efeitosDe(c),
  };
};
const laneIds = [...new Set(included.map((c) => c.track))]
  .sort((a, b) => ((tracks.find((t) => t.id === a)?.index ?? 999) - (tracks.find((t) => t.id === b)?.index ?? 999)));
const lanes = laneIds.map((id) => {
  const clips = included.filter((c) => c.track === id).sort((a, b) => a.start - b.start).map(projClip);
  const tr = tracks.find((t) => t.id === id) || {};
  // timeline_read não traz kind na lane: usa o kind predominante dos clips retornados.
  const kinds = [...new Set(clips.map((c) => c.kind))];
  return { id, kind: tr.kind || tr.type || (kinds.length === 1 ? kinds[0] : null), clips };
});
const mediaResolvidas = new Set(included.map((c) => (typeof c.media === "string" ? c.media : c.media?.id)).filter(Boolean)).size;
const avisos = [];
if (refs) for (const id of refs) if (!allClips.some((c) => c.id === id)) avisos.push(`ref não encontrada na ativa: ${id}`);
if (included.length < allClips.length) avisos.push(`${allClips.length - included.length} clips omitidos pelos filtros`);
return {
  timeline: { id: T.id, nome: T.name, dur: r3(T.duration) },
  lanes,
  contagens: {
    clipsNaAtiva: allClips.length, clipsRetornados: included.length,
    lanesRetornadas: lanes.length, midiasResolvidas: mediaResolvidas, midiasForaDosClips: 0,
  },
  avisos,
};
```

Leitura do retorno: `timeline{id,nome,dur}` da ativa · `lanes[{id,kind,clips[{id,kind,start,end,dur,media,sourceStart,speed,scale,volume,texto≤80c,effects[]}]}]` (campos opcionais ausentes = default do Concat, ex.: `speed`/`scale` fora do retorno são 1) · `contagens` prova o enxugamento (`midiasForaDosClips: 0` sempre — o binário nunca é retornado) · `avisos` lista refs não encontradas e clips omitidos.

Saída boa = frases faladas por segmento + onde cada efeito/card mora. Saída ruim = dump bruto sem agrupamento. Para copiar padrão visual de referência, vale a regra da **maioria** (`projeto-e-lock.md` item 1 / `SKILL.md` passo 0) — a projeção acima é como você confere as timelines entregues sem despejar mídia.

## Inventário completo + mapa de impacto (edição estrutural)

Toda edição que **insere, move, splita, faz ripple ou apaga** clips começa por inventário COMPLETO da timeline alvo. A projeção filtrada (`--lane`/`--kind`/`--janela`/`--refs`) é para conferir trecho — ela **não** é inventário: clip que começa depois da janela, atravessa o ponto de corte ou cobre a timeline inteira (logo, música) some da leitura focada, e é exatamente esse clip esquecido que quebra a montagem depois.

Fontes do inventário (zero filtro; divergência entre elas = reler pelo MCP, que manda):
1. **Script offline** (não precisa abrir o editor; lê o `project.concat` salvo em disco — edição na janela ainda não salva não aparece):
   ```powershell
   py -3.12 .claude/skills/clipper/concat/scripts/inventario_timeline.py `
     "C:\Users\mathe\Desktop\Concat\DC 002\project.concat" --timeline tl2723
   # com ponto de inserção: classifica KEEP/MOVE/CROSSING_SPLIT_OR_EXTEND/FULLSPAN_EXTEND_OR_SPLIT
   py -3.12 .claude/skills/clipper/concat/scripts/inventario_timeline.py `
     "...\project.concat" --timeline "C11c" --at 17.111 --delta 3.8 --format csv --out inventario.csv
   ```
   Sem `--timeline` usa a ativa (`view.showing`); `--format md|csv|json`.
2. **MCP:** `edit_apply selectTimeline` + projeção do helper acima **sem nenhum filtro** (`F` todo null) sobre a timeline inteira.

**Mapa de impacto (obrigatório antes de editar):** cada clip do inventário aparece **exatamente uma vez**, com ação e motivo:
- `MOVE` — começa em/depois do ponto (ou do intervalo mexido): desloca junto, conteúdo intacto
- `SPLIT+MOVE` — atravessa o ponto: split no ponto, segunda parte desloca (conferir `sourceStart` contínuo no readback)
- `EXTEND` — span inteiro (logo, música): não move o início, estende o fim para cobrir o trecho novo (ou splitar, se a decisão for outra — registrar)
- `KEEP` — termina antes do ponto (inclui cards/legendas que só terminam no ponto)
- `NEW` — clips criados pela edição

Layers, shapes e transições (`transitionIn` viaja com o clip) entram no mapa como qualquer clip. Clip atravessando o ponto com layer por cima, SFX começando depois do ponto e legenda começando depois do ponto idem — **nenhum clip fora do mapa**.

**Reconciliação pós-edição (gate da fase 1):** re-inventariar (script ou MCP) e conferir contra o mapa: contagens por lane/kind (antes + splits + novos − removidos), overlap por lane (start < end do anterior na mesma lane = erro, salvo overlap preexistente já registrado no mapa), textos das legendas idênticos aos de antes (só timing muda), duração final = anterior + Δ quando aplicável. Divergência = corrigir ou voltar ao checkpoint; o relatório traz as contagens.

## Mapear fala → corte (para legenda fiel)

A legenda palavra-a-palavra precisa seguir **os cortes da timeline**, não a transcrição corrida:

1. Cada clipe de vídeo tem `sourceStart` (onde começa no bruto) e `speed` (ex.: 1,13 acelera a fala). A duração na timeline já reflete o speed.
2. Pegue as palavras do JSON de transcrição (`.json` com `w/s/e`) dentro de `[sourceStart, sourceStart + duração_no_bruto)`.
3. Divida a duração **na timeline** proporcionalmente ao nº de caracteres das palavras do bloco — assim o timing acompanha o áudio mesmo com speed.
4. Ordem montada de propósito (ex.: “didn't work out” antes da história do Tyson) deve ser respeitada: legenda segue o corte, não a frase lógica.

Frases cortadas no fim do clipe (“…with Joshua and”, “…broken so”) ganham reticências na legenda — não invente o resto da frase.

## Conferir estado antes de editar

Antes de mexer, responda com evidência:

- Quantas legendas existem hoje? Em qual lane (`track`)? O texto é real ou “Your text”?
- Os títulos têm `words`/`word_looks` (via `project_get.items[id].content.title`)?
- Quais efeitos já existem (layers/transições) e em quais trilhas? Efeito novo não deve duplicar o que já está lá.

Se a leitura mostrar lixo (placeholders, duplicados), **limpe primeiro** (`clips_remove` dos ids ruins) e só depois recrie. Editar por cima de lixo só empilha o erro.
