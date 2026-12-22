# Export

## Fluxo (assert → start → status/wait → verificar)

1. **Assert pré-export — nome + id + duração da ativa conferidos:** o runtime exporta a **timeline ativa**; exportar a errada com tudo “ok” é o erro silencioso clássico (DC 002 tem 8 timelines). Antes de `export_start`, releia a ativa e pare se divergir (duração tolerância 0,1 s); divergiu ⇒ `selectTimeline` na certa, releia e prossiga:
   ```js
   const tl = await tools.concat.timeline_read({ path: P });
   const ativa = tl.timeline;
   const esperado = { id: "<id>", nome: "<nome>", dur: 0 }; // dur = duração esperada (s)
   if (!(ativa.id === esperado.id && ativa.name === esperado.nome &&
         Math.abs(ativa.duration - esperado.dur) < 0.1)) {
     throw new Error(`timeline errada: ${ativa.id} "${ativa.name}" ${ativa.duration}`);
   }
   ```
2. `project_save` **antes** de exportar (export lê documento salvo/em memória conforme o modo — salve para não exportar versão velha). O backup datado de `projeto-e-lock.md` é o checkpoint — export de conferência **não** o substitui.
3. `export_start` com `output` = **destino final no Clippia** (§Destino) — guarde o `job`. **Exceção conferência:** `output` = temporário (ex.: `%TEMP%\opencode\<tarefa>-conf.mp4`) — não é publicação, não se registra nem se posta; o assert vale igual.
4. `export_wait` (`timeoutSeconds`) ou `export_status` em polling curto até concluir/falhar; `export_cancel` só se travar de verdade. **Um job por vez:** novo `export_start` com job rodando = `busy` — espere o anterior terminar **antes** de reexportar/consolidar. MP4 aberto no player = `os error 5` (feche o player antes). Em `window`, exports fazem fila com os do usuário — “parado” pode ser fila, não erro.
5. Verifique o arquivo (§Verificar) e só então feche o projeto (`projeto-e-lock.md`).

## Conferir frame: árvore de decisão do preview

**Arquivo exportado é a verdade visual; `preview_frame` é só atalho, nunca veredito.**

1. `preview_frame` em 3 instantes (início/meio/fim), incluindo legenda/card e keyword falada.
2. **Preview plausível e novo** ⇒ segue, mas a entrega ainda exige frame **do MP4** (§Verificar).
3. **Sinais de preview mentiroso** (qualquer um dispara o passo 4): quadro **preto** em **2 instantes** (inclusive timeline entregue — ocorreu na C7, t=1,0s); frame **idêntico ao anterior** após edição visual (hash `Get-FileHash` igual = **cache da janela**); quadro cortado sem relação com o instante pedido.
4. **PROIBIDO mexer em scale/efeito/grade por causa de preview preto/cache.** Em vez de iterar às cegas: `project_save` → assert → `export_start` de **conferência** p/ temporário → `ffmpeg -ss` nos 3 instantes. Julgue **só** pelos frames do MP4: ok ⇒ era preview/cache (registre, siga sem tocar no vídeo); errado ⇒ aí sim diagnostique o clipe com a evidência do arquivo.

## Verificar o arquivo

“Export done” não basta:

- Existe, tamanho > 0, duração ≈ timeline (diferença > 0,5 s = investigar antes de entregar).
- `ffprobe` mínimo sempre: codec, 1080×1920, fps da timeline, **áudio presente**, duração do formato ≈ timeline.
- **Frames do MP4 nos instantes-chave** (nunca só `preview_frame`): hook (0,5–2s), substantivos de B-roll em tela cheia (meio da frase), keyword falada, fecho.
- **Loudnorm do MP4 (gate):** `ffmpeg -i <mp4> -af loudnorm=print_format=json -f null -` → `input_i` ≈ **−14 LUFS** e `input_tp` ≤ **−1 dBTP**. LUFS ok com TP estourado (C14: −0,38) = **reprova**: dip no pico/música, reexporte, re-meça. Conferir também os primeiros 0,5s (buraco de offset da música).

```powershell
ffprobe -v error -show_entries stream=codec_type,codec_name,width,height,avg_frame_rate `
  -show_entries format=duration,size -of default=noprint_wrappers=1 <arquivo.mp4>
ffmpeg -ss <t1> -i <conf.mp4> -frames:v 1 conf-t1.png   # repetir nos 3 instantes-chave
```

## Destino do MP4 (nasce já no Clippia)

O MP4 **nasce no destino final de publicação**, nunca solto no Desktop:

1. Confira as pastas em `<campanha>/cortes/` e use a numeração seguinte livre (layout `{num:03d} {titulo}` onde aplicável; caminho via `enderecos.md`/`settings`). Nunca sobrescreva entregue — crie a letra seguinte (`-a`, `-b`…).
2. MP4 na raiz dessa pasta com o nome da timeline (ex.: `C7 Titanium.mp4`).
3. Texto do post: fonte canônica `_fontes/post.yaml` (`post/1`), gerada por `clippia post-build` quando houver spec; sem spec, autoral validado por `post-check`. **Dono único do schema `post/1` = esta skill** (§abaixo); a skill `clippia` só aponta para cá. Marca/hashtags: `documentos/REGRAS.md` da campanha (ex.: `#DoubleCoverage` obrigatório em jake-paul).
4. **Sequência (skill `clippia`):** `post-check` limpo → `post-send` dry-run → OK do usuário → `--confirm --platforms <explícitas>` → `contentrewards-links` (coletar + `--submit`) em ≤30 min. Sem `--platforms` vale “todas conectadas” — **nunca** poste às cegas; `--public` é o default desde 2026-12-10.
   - **Gate pré-send:** pasta duplicada com o mesmo número (`014 …` ×2) = `clipe_ambiguo` e o post-send não anda (nem com `--clip` cheio). **Uma única pasta `{num} …` por número**; duplicata órfã vai p/ `_arquivo/` com timestamp (mover, nunca apagar sem confirmação). Rode `post-check` antes e depois (`post-build` sobre pasta existente pode **criar** a duplicata).
5. **Submit Whop/Content Rewards:** se `contentrewards-links --submit` falhar (HTTP 422 no C13/C14), caminho **manual na página da campanha**: “Enviar clipe” → link da plataforma → “Li os requisitos” → conferir “Clipe enviado”/“In review” por plataforma. Plataforma não aceita pela UI (Facebook em `prod_L3yjvp6j0ykxe`) ⇒ reporte, não insista. Prazo de **30 min da postagem**.

### Schema `post/1` (campos obrigatórios — dono único)

`schema, clip, campanha, titulo, legenda_curta, descricao_yt, tags_yt, hashtags, cta{pergunta, fixar}, creditos, plataformas, checklist, origem{em, gerado_por, conteudo_sha1}, base{versao, clip_json, clip_json_sha1, texto_sha1, campos_sha1, trechos}`. `post.md` é derivado — nunca edite o `.md`. `*.post.json` é legado (fallback).

## Salvar antes, fechar depois

**Editar → conferir frames → `project_save` → exportar → verificar → `project_close(save:true)` → confirmar `notOpen`.** Fechar antes de verificar deixa você sem o projeto aberto para corrigir — verifique primeiro, feche por último, sempre.
