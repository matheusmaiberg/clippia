# Armadilhas (o que custou tempo — e como sair)

## Índice
- "Your text" nas legendas
- Highlight branco (nada acende)
- Legenda duplicada empilhada
- preview_frame servindo cache
- Efeito de imagem em `filters` (no-op silencioso)
- Cadeia substituída sem querer (`videoEffects`/`filters` = lista inteira)
- Trim/editor deslizando o clipe
- Undo não volta depois de fechar

## "Your text" nas legendas

**Sintoma:** todas as legendas viram o placeholder “Your text”.
**Causa:** `clip_update` de restyle sem `content` (patch parcial) em título criado por `captions_add`.
**Saída:** não salve → feche sem salvar → reabra (disco bom) → apague placeholders → recrie enviando `content` + `words` + `wordLooks` juntos. Confira `project_get` antes de salvar.

## Highlight branco (nada acende)

**Sintoma:** legenda aparece, mas palavra falada não fica amarela nem keyword vermelha.
**Causa:** falta `style.words` (tempos por palavra) e/ou `wordLooks` (spoken/keyword/motion). `captions_add` simples nunca acende.
**Saída:** aplicar `words` + `wordLooks` por clipe (ver `legendas.md`), conferindo `hasLooks` no documento e o amarelo no `preview_frame`.

## Legenda duplicada empilhada

**Sintoma:** texto sobreposto/fantasma, 99 clipes de texto para 33 falas.
**Causa:** repetir `captions_add` com a mesma lista (cada chamada clona a lane) ou criar uma chamada por legenda achando que cada uma vai para a mesma lane.
**Saída:** contar clipes por lane (`timeline_read`); manter **uma** lane, remover as cópias (`clips_remove`). Uma chamada única + updates por clipe é a forma estável.

## preview_frame servindo cache

**Sintoma:** quadro idêntico ao anterior mesmo após editar/salvar.
**Causa:** janela/modo servindo frame em cache **ou** a edição foi no-op (campo errado — ver abaixo).
**Saída (protocolo de prova):**
1. Gere o frame com `output` em arquivo (antes e depois) e **compare o hash** (`Get-FileHash`): igual = nada provado ainda.
2. Releia o documento (`timeline_read`/`project_get` com ids + params): documento **mudou** e hash não → é cache (feche/reabra e gere novo); documento **não mudou** → o campo estava errado.
3. Não conclua “não funcionou” com base em frame velho nem em “ok” da API.

## Efeito de imagem em `filters` (no-op silencioso)

**Sintoma:** `clip_update` volta “ok”, mas o frame não muda (hash idêntico).
**Causa:** efeito/filter de **imagem** foi para `filters` — que é **áudio** (“The sound filters”). Imagem vai em **`videoEffects`** (“The picture effects”); transição vai em `transitionIn`. Ver tabela campo×canal em `efeitos.md`.
**Saída:** reaplique em `videoEffects` (mesclando a cadeia) e confirme no readback (`timeline_read` deve mostrar o id em `effects`) + hash do PNG.

## Cadeia substituída sem querer

**Sintoma:** efeito antigo (shake/punch) sumiu depois de aplicar um novo.
**Causa:** `videoEffects`/`filters` são a **lista inteira** — enviar lista nova substitui a cadeia, não acrescenta.
**Saída:** leia a cadeia atual antes, remova só o id trocado e envie a lista mesclada (ver `efeitos.md` §Mesclar a cadeia).

## Trim/editor deslizando o clipe

**Sintoma:** clipe inserido “some” para 1002s na timeline (duração total explode).
**Causa:** trim na borda errada desloca o clipe em vez de só aparar a cabeça.
**Saída:** depois de inserir mídia longa, confira `start`/`sourceStart`/`duration` do clipe novo; corrija posição com move para o início correto **antes** de deslocar o resto. Confira a duração total após cada inserção grande.

## Undo não volta depois de fechar

**Sintoma:** `edit_undo` retorna `canUndo:false` mas o estrago continua.
**Causa:** fechou/reabriu — o histórico de undo morreu com a sessão; o documento em disco (se salvou o lixo) é o que vale.
**Saída:** se salvou lixo, apague os clipes ruins e recrie do zero. Por isso a regra: **confira no documento e no frame antes de salvar**.
