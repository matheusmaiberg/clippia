# Armadilhas (sintoma → saída)

> Regra geral: **“ok” sem readback não prova nada** — conferir `project_get` cru + frame antes de salvar/exportar. Detalhe de dono único nos arquivos citados; narrativa datada em `docs/clipper/historico-concat-skill.md`.

| Sintoma | Causa → saída |
|---|---|
| Legendas viram “Your text” | Patch parcial sem `content` em título de `captions_add`. Não salve → feche sem salvar → reabra → apague placeholders → recrie com `content`+`words`+`wordLooks` juntos. Confira `project_get` antes de salvar (`legendas.md`). |
| Highlight branco (nada acende) | Falta `style.words` e/ou `wordLooks`. `captions_add` simples nunca acende — aplicar os dois por clipe (`legendas.md`), conferir `hasLooks` + cores do **perfil ativo** (`preferencias.md`: brainrot amarela/vermelha; podcast-split branca) no `preview_frame`. |
| Legenda duplicada empilhada (ex.: 99 textos p/ 33 falas) | Repetir `captions_add` clona a lane inteira. Contar clips por lane; manter **uma** lane; chamada única + updates por clipe. |
| `preview_frame` serve cache (quadro idêntico após editar) | Gere PNG antes/depois (`output`) e compare hash (`Get-FileHash`): igual = nada provado. Documento mudou e hash não → cache (limpar `previews/`+`thumbs/` na pasta do projeto resolve sem tocar `cache/` de ~7GB; feche/reabra). Documento não mudou → campo errado. |
| Efeito de imagem em `filters` = no-op silencioso | `filters` é **áudio**. Imagem vai em **`videoEffects`**; transição em `transitionIn` (`efeitos.md`). Reaplicar mesclando a cadeia + confirmar no readback/hash. |
| Cadeia substituída sem querer (shake/punch sumiu) | `videoEffects`/`filters` = **lista inteira**. Ler antes, remover só o id trocado, enviar mesclado, reler (`efeitos.md` §Mesclar). |
| Trim/editor desliza o clipe (timeline explode p/ 1002s) | Trim na borda errada desloca em vez de aparar. Depois de inserir mídia longa, conferir `start`/`sourceStart`/`duration` do novo e a duração total; corrigir posição antes de deslocar o resto. |
| Undo não volta depois de fechar (`canUndo:false`) | Histórico morre ao fechar/reabrir; vale o disco. Se salvou lixo: apagar clips ruins e recriar. Por isso: conferir documento+frame **antes** de salvar. |
| Ripple só fecha a própria lane (legendas/B-roll ~0,13s adiantados) | `clips_remove ripple:true` fecha só a lane editada; `timeline_linkage` não muda isso. Ver receita §Ripple abaixo. |
| Move recusado / cai em lane nova sem erro | Overlap de 0,005–0,03s na fronteira recusa o move; destino ocupado no instante joga p/ lane nova/paralela. Conferir **toda** lane após adds/moves; consolidar **1 a 1** com folga (−0,03/+0,03, move, readback, restaurar). Sinal do trim: delta **positivo estende**, negativo encolhe (`delta = +gap` p/ fechar). |
| Máscara anda junto com o transform (faixa preta na banda errada) | Máscara é coordenada da fonte; transform move foto+mascara juntos. Banda fixa = **`crop`** + `offsetY` 0,25. Horizontal em metade vertical: `scale = aspectoCrop/aspectoAlvo` (720×900, crop t0,15/b0,35 → 1,6; alvo 1,125 → **1,422**). |
| Export “Acesso negado” / `os error 5` no muxing | MP4 aberto no player (MPC-HC/MPV/VLC) segurando o arquivo — não é erro da timeline. Fechar o player (ou exportar p/ temp e substituir) e reexportar. `fraction:1` + `failed` = nada escrito. |
| MCP sem waveform/heatmap | Não existe na namespace `concat`. Gerar do MP4 com ffmpeg (`showwavespic`) — é o **mix**; p/ só-voz, dos segmentos-fonte do `raw.mp4`. |
| `fadeOut: null` não limpa; cadeia some | `null` é ignorado no patch. Usar `fadeOut: 0`. Cadeia de áudio lê de volta como **`audioFilters`**; limpar é patch `{filters: []}` (`{audioFilters: []}` é **ignorado**). |
| `clip_update` ignora enquadramento em silêncio | `{scale, offsetX, offsetY}` no patch não existe. Transform é **`clip_transform`** `{scale, offsetX, offsetY, rotation, stretchX/Y}` — reler `picture:{offset_x, offset_y, scale}` depois. |
| Fonte ausente = fallback silencioso | Família não instalada é aceita e renderiza outra. Conferir famílias (registro `HKLM/HKCU\...\Fonts` + `%LocalAppData%\Microsoft\Windows\Fonts`) **antes** de prometer; testar 1 bloco e reler `font_family` (sem persistir = rejeitada; sem `font_family` no readback não prova falha — some quando o título nunca teve família). |
| Reenquadramento por plano de câmera | `scale 1,8/offsetY −0,23` em plano aberto (dois sofás) corta rostos. Diagnosticar por frames do `raw.mp4` na `sourceStart` (ffmpeg `-ss`, plano fechado × aberto) **antes** de mexer em offset. Correção validada: `clip_transform {scale:2.4, offsetX:0.64, offsetY:-0.13}`. Só `offsetY` não resolve. |

## Ripple (cortes finos — receita validada C13)

1. Pausas por segmento-fonte: `ffmpeg silencedetect=noise=-32dB:d=0.10`. Cortar silêncio >0,15s mantendo 0,03s de respiro (fonte) de cada lado.
2. Processar **de trás p/ frente** — cortes posteriores não mexem nas coordenadas dos anteriores.
3. Split em tempo de timeline: `tSplit = clipStart + relSrc/speed`. Esquerdo mantém o id; localizar o direito por **lane+start≈tSplit** no readback — nunca assumir id (contador não rebobina depois de undo).
4. `clips_remove` do miolo com `ripple:true` (fecha a lane principal).
5. Outras lanes, por corte: clipe atravessando o ponto (`start < cutStart < end`) → `clip_trim` end `−delta`; clipe começando ≥ `cutEnd` → `clips_move` p/ `start − delta`. **Trims antes dos moves** (move sobre clipe não aparado = recusado por overlap).
6. Clipe que começa/termina **dentro** do intervalo removido colapsa p/ `map(cutStart)` (`cutStart − Σ` deltas anteriores) — detectar no readback (`start ∈ [cutStart,cutEnd)`) e corrigir pela função de mapa global, não corte a corte.
7. Logo/clipe de span inteiro: não tocar a cada corte — no fim, um `clip_trim` end `−Σdelta`.
8. Highlight da legenda acompanha move/trim (tempos relativos) — mesmo assim, conferir 1 frame com keyword depois do lote.
9. Com `speed ≠ 1`, não assumir a unidade do `delta` do `clip_trim`: medir `actualDelta = endAntes − endDepois` no readback e usar esse valor nas outras lanes. `clips_split`/`clips_remove` devolvem dump gigante — retornar só `createdId`/projeções.

## Controle de lanes (checklist)

- **1 lane por função:** crus · B-roll (uma só, contígua) · legendas · logo · música · layers pontuais. Nada de stray em lane paralela.
- Depois de add/move em lote: `timeline_read` + contagem por lane/kind; conferir ids **por lane**, não só posições. Stray ⇒ consolidar **1 a 1** com folga p/ a lane certa.
- Flags: readback expõe `hidden:true` — lane oculta some do preview (legenda “zoada” pode ser lane oculta, não cache). Desocultar com `setTrackFlag {flag:"visible", value:true}` via `edit_apply`.
- Lanes vazias: remover só no fim (`edit_apply` batch `removeTrack`), depois de reconciliar.
- Span inteiro (logo/música/normalização) = 1 clip no inventário; música longa sem aparar estoura a duração (`musica.md`).

## Ciclo C13/C14 — regras vivas (narrativa em `docs/clipper/historico-concat-skill.md`)

- Export serializado: 1 job por vez; `export_wait`/`export_status` até `done`/`failed` antes de reexportar/consolidar (`export.md`).
- `clipAdd`/move em destino ocupado cai em lane nova; consolidar 1 a 1 (acima).
- **TP é gate separado:** MP4 final LUFS ≈ −14 **e** TP ≤ −1 dBTP; TP passou = dip no pico/música + reexporte (`musica.md`, `export.md`).
- B-roll: arquivo distinto por slot; reuso só com janela diversa; slot sem cobertura fecha com mesmo universo, nunca pessoa errada (`preferencias.md`).
- Música: conferir os primeiros 0,5s (buraco de offset); default é começar do começo da faixa (`musica.md`).
- Diarização ausente = questão de **pré-voo**, não de edição: confirmar quem fala por áudio/frames no pré-voo frio; se a troca quebrar o entendimento a frio, pare e reporte.
- `assets-find` casa por **nome**, não por conteúdo; fonte do slot é o bin `media/` do projeto (`enderecos.md`).
