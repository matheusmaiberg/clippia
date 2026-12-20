# Export

## Índice
- Fluxo: start → status/wait → verificar
- Verificar o arquivo (não confiar só no "done")
- Salvar antes, fechar depois

## Fluxo

1. **Afirme a timeline ativa** (`timeline_read`: id + nome) — o runtime exporta a **timeline ativa**; exportar a errada com tudo “ok” é o erro silencioso clássico com várias timelines no projeto. Selecione a certa antes (`selectTimeline`).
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

## Destino do MP4 (nasce já no Clippia)

O MP4 **nasce no destino final de publicação**, nunca solto no Desktop:

1. Pasta do clipe: `<campanha>/cortes/00# <Título>/` (numeração seguinte da campanha; caminho via `enderecos.md`/`settings`).
2. MP4 na raiz dessa pasta com o nome da timeline (ex.: `C7 Titanium.mp4`).
3. Texto do post em `_fontes/post.yaml` (schema `post/1` **completo**: título, descrição, legenda curta, hashtags/tags, `cta`, `creditos`, `checklist`, `plataformas`, `origem{em, gerado_por, conteudo_sha1}`, `base{versao, clip_json, clip_json_sha1, texto_sha1, campos_sha1, trechos}`). Regras de marca/hashtags da campanha: `documentos/REGRAS.md` da campanha (ex.: `#DoubleCoverage` obrigatório em toda legenda — jake-paul). Schema e gerador moram na skill `clippia`/código dela — **ponteiro, não cópia**: leia lá antes de montar.
4. Daí em diante, **skill `clippia`**: `post-send` (Postiz) e `contentrewards-links` em 30 min. A skill `concat` não duplica esse schema — só garante o destino.

## Salvar antes, fechar depois

Ordem que evita lock preso e versão errada: **editar → conferir frames → `project_save` → exportar → verificar → `project_close(save:true)` → confirmar `notOpen`**. Fechar antes de verificar o export deixa você sem o projeto aberto para corrigir — verifique primeiro, feche por último, sempre.
