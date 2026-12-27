# Leitura da timeline

## timeline_read x project_get

- **`timeline_read`** — leitura compacta da timeline selecionada (lanes/clips em ordem, mídias, ids): **o que toca quando**.
- **`project_get`** — documento inteiro (itens, lanes, títulos com conteúdo/estilo): inspecionar **conteúdo/estilo** de um clipe (legendas têm `words`? `word_looks`? qual `font_size`?).

Regra: `timeline_read` para estrutura; `project_get` só no item que você vai tocar. Não despeje o documento inteiro — custa tokens e esconde o problema.

## Leitura enxuta (projeção filtrada)

`timeline_read` cru devolve timeline ativa **+ binário inteiro de mídias** (~200 itens no DC 002) — nunca volte isso ao contexto. Rode a projeção **dentro do `execute`** e retorne só o objeto projetado (código: `scripts/projecao_timeline.mjs`, função `projetarTimeline(tl, F)` — cole/importe, não reescreva). Com o adapter da skill instalado (`plugins/opencode-concat-projecao/`), a projeção da timeline selecionada é automática no retorno da tool — contrato e instalação em `references/projecao-hook.md` (núcleo único: `scripts/projecao/projetar.mjs`).

| Chamada | Campo em `F` | Efeito |
|---|---|---|
| `--lane <trackId>` | `lane` | só clips dessa lane |
| `--kind <kind>` | `kind` | só clips desse kind (`video`/`audio`/`title`…) |
| `--janela <ini> <fim>` | `janela: [ini, fim]` | só clips que sobrepõem a janela (s) |
| `--refs <id1,id2,…>` | `refs: [...]` | só os clip ids listados |

Filtros combinam com `AND`. Sem filtro = ativa inteira (só quando curta); retorno grande ⇒ estreitar (`--lane`/`--janela`/`--refs`). Alvo: ≤3 leituras filtradas e 0 reaberturas por montagem (1 `project_open` + 1 `selectTimeline`).

Retorno: `timeline{id,nome,dur}` · `lanes[{id,kind,clips[{id,kind,start,end,dur,media,sourceStart,speed,scale,volume,texto≤80c,effects[]}]}]` (campo ausente = default do Concat, ex.: `speed`/`scale` fora = 1) · `contagens` (`midiasForaDosClips: 0` sempre) · `avisos` (refs não encontradas, clips omitidos). Saída boa = falas por segmento + onde cada efeito/card mora. Para copiar padrão visual, vale a **maioria** (`SKILL.md` passo 0).

## Inventário completo + mapa de impacto (edição estrutural)

Toda edição que **insere, move, splita, faz ripple ou apaga** começa por inventário **COMPLETO** da timeline alvo. A projeção filtrada é para conferir trecho — **não é inventário**: clip fora da janela, atravessando o corte ou cobrindo a timeline inteira (logo, música) some da leitura focada, e é esse clip esquecido que quebra a montagem depois.

Fontes (zero filtro; divergência = reler pelo MCP, que manda):

1. **Script offline** (lê o `project.concat` salvo; edição na janela não salva não aparece):
   ```powershell
   py -3.12 .claude/skills/clipper/concat/scripts/inventario_timeline.py `
     "C:\Users\mathe\Desktop\Concat\DC 002\project.concat" --timeline tl2723
   # com ponto de inserção: KEEP/MOVE/CROSSING_SPLIT_OR_EXTEND/FULLSPAN_EXTEND_OR_SPLIT
   py -3.12 .claude/skills/clipper/concat/scripts/inventario_timeline.py `
     "...\project.concat" --timeline "C11c" --at 17.111 --delta 3.8 --format csv --out inventario.csv
   ```
   Sem `--timeline` usa a ativa (`view.showing`); `--format md|csv|json`.
2. **MCP:** `edit_apply selectTimeline` + projeção **sem filtro** (`F` todo null) sobre a timeline inteira.

**Mapa de impacto (antes de editar):** cada clip **exatamente uma vez**, com ação e motivo:

- `MOVE` — começa em/depois do ponto (ou do intervalo mexido): desloca junto, conteúdo intacto
- `SPLIT+MOVE` — atravessa o ponto: split no ponto, segunda parte desloca (conferir `sourceStart` contínuo no readback)
- `EXTEND` — span inteiro (logo, música): não move o início, estende o fim (ou splitar, se a decisão for outra — registrar)
- `KEEP` — termina antes do ponto (inclui cards/legendas que só terminam no ponto)
- `NEW` — clips criados pela edição

Layers, shapes e transições (`transitionIn` viaja com o clip) entram como qualquer clip. Clip atravessando o ponto com layer por cima, SFX/legenda depois do ponto idem — **nenhum clip fora do mapa**.

**Reconciliação pós-edição (gate da fase 2):** re-inventariar e conferir contra o mapa: contagens por lane/kind (antes + splits + novos − removidos), overlap por lane (start < end do anterior = erro, salvo overlap preexistente já registrado), duração final = anterior + Δ quando aplicável. Divergência = corrigir ou voltar ao checkpoint; o relatório traz as contagens.

## Mapear fala → corte (legenda fiel)

A legenda palavra-a-palavra segue **os cortes**, não a transcrição corrida:

1. Cada clipe de vídeo tem `sourceStart` (início no bruto) e `speed` (ex.: 1,13 acelera); a duração na timeline já reflete o speed.
2. Palavras do JSON de transcrição (`.json` com `w/s/e`) dentro de `[sourceStart, sourceStart + duração_no_bruto)`.
3. Dividir a duração **na timeline** proporcionalmente aos caracteres do bloco — timing acompanha o áudio mesmo com speed.
4. Ordem montada de propósito (ex.: “didn't work out” antes da história) é respeitada: legenda segue o corte, não a frase lógica.

Frase cortada no fim (“…with Joshua and”, “…broken so”) fecha com reticências — não invente o resto.

## Conferir estado antes de editar

Responda com evidência: quantas legendas existem e em qual lane (`track`)? Texto real ou “Your text”? Títulos têm `words`/`word_looks` (`project_get.items[id].content.title`)? Quais efeitos já existem e em quais trilhas? Se a leitura mostrar lixo (placeholders, duplicados), **limpe primeiro** (`clips_remove`) e só depois recrie.
