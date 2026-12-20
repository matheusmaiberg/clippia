# Export

## Índice
- Fluxo: assert → start → status/wait → verificar
- Conferir frame: árvore de decisão do preview (preto/cache/hash igual ⇒ export de conferência)
- Verificar o arquivo: ffprobe mínimo (não confiar só no "done")
- Salvar antes, fechar depois

## Fluxo

1. **Assert pré-export — nome + id + duração da ativa conferidos:** o runtime exporta a **timeline ativa**; exportar a errada com tudo “ok” é o erro silencioso clássico com várias timelines no projeto (DC 002 tem 8). Antes de `export_start`, releia a ativa e pare se qualquer campo divergir do esperado (duração com tolerância de 0,1 s); divergiu ⇒ `selectTimeline` na certa, releia e só então prossiga:
   ```js
   const tl = await tools.concat.timeline_read({ path: P });
   const ativa = tl.timeline;
   const esperado = { id: "<id>", nome: "<nome>", dur: 0 }; // dur = duração esperada (s)
   if (!(ativa.id === esperado.id && ativa.name === esperado.nome &&
         Math.abs(ativa.duration - esperado.dur) < 0.1)) {
     throw new Error(`timeline errada: ${ativa.id} "${ativa.name}" ${ativa.duration}s (esperado ${esperado.id} "${esperado.nome}" ${esperado.dur}s)`);
   }
   ```
2. `project_save` **antes** de exportar (export lê o documento salvo/em memória conforme o modo — salve para não exportar versão velha). Antes da montagem nova, o backup datado (`project.concat.bak-AAAA-MM-DD-HHmm`, `projeto-e-lock.md` item 0) já é o checkpoint — export de conferência **não** substitui backup.
3. `export_start` com `output` = **destino final no Clippia** (ver §Destino do MP4) — inicia o job; guarde o `job` retornado. **Exceção conferência:** para conferir frame (ver árvore abaixo), `output` = arquivo **temporário** (ex.: `%TEMP%\opencode\<tarefa>-conf.mp4`) — esse MP4 não é publicação, não se registra nem se posta; o assert do passo 1 vale igual (exporta a timeline **ativa**).
4. `export_wait` (com `timeoutSeconds`) ou `export_status` em polling curto — acompanhe até concluir/falhar. `export_cancel` só se travar de verdade.
5. Verifique o arquivo (§Verificar) e só então feche o projeto (ver `projeto-e-lock.md`).

Exports fazem fila com os do usuário no modo `window` — job “parado” pode ser fila, não erro. Espere o status antes de cancelar.

## Conferir frame: árvore de decisão do preview

**Arquivo exportado é a verdade visual; `preview_frame` é só atalho, nunca veredito.**

1. Rode `preview_frame` em 3 instantes espalhados (início/meio/fim), incluindo um com legenda/card e um com keyword falada.
2. **Preview plausível e novo** (mudou após edição que devia mudar a imagem) ⇒ segue, mas a entrega ainda exige frame **do MP4** (§Verificar) — preview não aprova sozinho.
3. **Sinais de preview mentiroso** — qualquer um dispara o passo 4:
   - quadro **preto** em **2 instantes** (inclusive em timeline de referência entregue — ocorreu na C7 original, t=1,0s);
   - frame **idêntico ao anterior** depois de edição visual (scale/efeito/legenda): confira o hash — `Get-FileHash <frame.png>` igual ao de antes da edição = **cache da janela**, não prova de que a edição falhou;
   - quadro “do topo da tela”/cortado sem relação com o instante pedido.
4. **PROIBIDO mexer em scale/efeito/grade por causa de preview preto/cache/hash igual.** Em vez de iterar `scale`/`clip_frame` às cegas: `project_save` → assert do passo 1 → `export_start` de **conferência** p/ temporário → `ffmpeg -ss` nos 3 instantes (§Verificar). Julgue **só** pelos frames do MP4:
   - frame do MP4 ok ⇒ o problema era o preview/cache; registre e siga sem tocar no vídeo;
   - frame do MP4 errado ⇒ aí sim diagnostique o clipe (scale/efeito/legenda) com a evidência do arquivo na mão.

## Verificar o arquivo

“Export done” não basta. Confira o arquivo gerado:

- Existe, tamanho > 0, duração ≈ duração da timeline (tolerância curta: diferença > 0,5 s = investigar antes de entregar).
- `ffprobe` mínimo, sempre (§ abaixo): codec, 1080×1920, fps da timeline, **áudio presente** (stream de áudio), duração do formato ≈ duração da timeline.
- **3 frames extraídos do MP4** (nunca só `preview_frame`): `ffmpeg -ss <t>` em início/meio/fim — um com legenda+card, um com palavra falada/keyword. Só o arquivo prova o que foi escrito no destino.

```powershell
# ffprobe mínimo do MP4 (conferência ou final)
ffprobe -v error -show_entries stream=codec_type,codec_name,width,height,avg_frame_rate `
  -show_entries format=duration,size -of default=noprint_wrappers=1 <arquivo.mp4>

# 3 instantes do MP4 de conferência (troque <t1>/<t2>/<t3> pelos instantes-chave)
ffmpeg -ss <t1> -i <conf.mp4> -frames:v 1 conf-t1.png
ffmpeg -ss <t2> -i <conf.mp4> -frames:v 1 conf-t2.png
ffmpeg -ss <t3> -i <conf.mp4> -frames:v 1 conf-t3.png
```

## Destino do MP4 (nasce já no Clippia)

O MP4 **nasce no destino final de publicação**, nunca solto no Desktop:

1. **Confira as pastas existentes** em `<campanha>/cortes/` e use a numeração seguinte livre (layout `{num:03d} {titulo}` onde aplicável; caminho via `enderecos.md`/`settings`). Nunca sobrescreva clipe/versão entregue — crie a letra seguinte (`-a`, `-b`…).
2. MP4 na raiz dessa pasta com o nome da timeline (ex.: `C7 Titanium.mp4`).
3. Texto do post: fonte canônica `_fontes/post.yaml` (`post/1`), gerada por `clippia post-build` quando houver spec; sem spec (MP4 manual), autoral completo validado por `post-check`. **Dono único do schema `post/1` = esta skill** (campos obrigatórios em `references/export.md` §schema abaixo); a skill `clippia` só aponta para cá. Regras de marca/hashtags: `documentos/REGRAS.md` da campanha (ex.: `#DoubleCoverage` obrigatório — jake-paul).
4. **Sequência com readback (skill `clippia`):** `post-check` limpo → `post-send` dry-run → OK do usuário → `--confirm --platforms <explícitas>` → `contentrewards-links` (coletar + `--submit`) em ≤30 min. Sem `--platforms`, vale “todas conectadas” — **nunca** poste às cegas; `--public` é o default desde 2026-12-10.

### Schema `post/1` (campos obrigatórios — dono único)

`schema, clip, campanha, titulo, legenda_curta, descricao_yt, tags_yt, hashtags, cta{pergunta, fixar}, creditos, plataformas, checklist, origem{em, gerado_por, conteudo_sha1}, base{versao, clip_json, clip_json_sha1, texto_sha1, campos_sha1, trechos}`. `post.md` é derivado — nunca edite o `.md`. `*.post.json` é legado (fallback).

## Salvar antes, fechar depois

Ordem que evita lock preso e versão errada: **editar → conferir frames → `project_save` → exportar → verificar → `project_close(save:true)` → confirmar `notOpen`**. Fechar antes de verificar o export deixa você sem o projeto aberto para corrigir — verifique primeiro, feche por último, sempre.
