# Export

## Índice
- Fluxo: start → status/wait → verificar
- Verificar o arquivo (não confiar só no "done")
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
2. `project_save` **antes** de exportar (export lê o documento salvo/em memória conforme o modo — salve para não exportar versão velha).
3. `export_start` com `output` = **destino final no Clippia** (ver §Destino do MP4) — inicia o job; guarde o `job` retornado.
4. `export_wait` (com `timeoutSeconds`) ou `export_status` em polling curto — acompanhe até concluir/falhar. `export_cancel` só se travar de verdade.
5. Verifique o arquivo (§Verificar) e só então feche o projeto (ver `projeto-e-lock.md`).

Exports fazem fila com os do usuário no modo `window` — job “parado” pode ser fila, não erro. Espere o status antes de cancelar.

## Verificar o arquivo

“Export done” não basta. Confira o arquivo gerado:

- Existe, tamanho > 0, duração ≈ duração da timeline (são segundos, sem arredondamento estranho).
- Streams/resolução/fps/duração conferidos **no arquivo** (ex.: `ffprobe`): codec, 1080×1920, fps da timeline, áudio presente. Não confie só no `preview_frame`.
- `preview_frame` em instantes-chave do **projeto** para conferir legenda/efeito **e** 1 frame extraído **do MP4** — o frame do editor é a mesma composição, mas só o arquivo prova o que foi escrito no destino.
- **Armadilha do `preview_frame` (headless):** em timelines novas/complexas ele pode devolver quadro preto ou do topo da tela — **inclusive na C7 original** (t=1,0s). Se o preview vier preto, **exporte um MP4 de conferência** (`export_start` p/ arquivo temporário) e extraia o frame com `ffmpeg -ss <t>` antes de concluir que o vídeo está errado. Não fique iterando `clip_frame`/`scale` às cegas por causa de preview preto.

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
