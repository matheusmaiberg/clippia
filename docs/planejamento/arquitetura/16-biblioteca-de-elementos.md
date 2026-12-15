> Fonte original: `app/ARCHITECTURE.md` (seções "Biblioteca de elementos (`content/assets/` global legada, só leitura + catálogo em `C:/Users/mathe/Videos/biblioteca/_catalogo/`)"), movido em 2026-12-14 na Trilha B do PRD `docs/prds/scraper-campanhas/prd.md` (ver `../00_contexto/mapa-arquitetura.md`). Lar canônico a partir daqui; o monolito guarda só ponteiros.

## Biblioteca de elementos (`content/assets/` global legada, só leitura + catálogo em `C:/Users/mathe/Videos/biblioteca/_catalogo/`)

**Catálogo único por sha1 (PRD `docs/prds/asset-library-catalog/`, implementado 2026-12-12):** `roots.biblioteca` em `settings/paths.yaml` aponta para `C:/Users/mathe/Videos/biblioteca` (fora do repo, dado local). Lá mora `_catalogo/<sha1[:2]>/<sha1>.json` (contrato `asset/1`, um por asset, com `visual`, `domains`/`not_for`, `used_in[]`) + `index.json` (`catalog-index/1`, gerado e determinístico). `clippia assets-catalog build` regenera a partir das fontes (manifesto global + sidecars + manifestos de episódio/restos legados — só leitura, nunca apaga; recusa gravar em `content/`); `check` valida sha1 nos dois sentidos e lista pendentes; `export --campaign` regenera `assets/<ep>/_manifest/manifesto.json` (`episode-assets/2`); `migrate` tem dry-run + `--apply --confirm <sha1 do plano>` + journal com backups + `--rollback` (nada apagado fora do journal). `assets-find`/`assets-check` leem o índice quando válido (0 aberturas de sidecar; fallback automático se stale). Filtro de domínio: mapa `domains:` em `settings/campaigns.yaml` (enum `combat-sports|sports|business|finance|gaming|entertainment|music|general`); `assets-find --campaign C` filtra pelo domínio da campanha (sem campanha = `general` = sem filtro; `--domain X` troca; `--all-domains` bypassa); `not_for` bloqueia; asset sem `domains` serve pra tudo. `pick` e `broll_reuse` aplicam o mesmo filtro. Porta pública: `factories/assets/api.py` (só imports) — outras factories não importam módulos internos de assets por ela.
```
content/assets/
  _entrada/                 caixa de entrada: joga aqui, depois move para o tipo certo (o scan só avisa)
  musicas/  por sentimento: inspiracional epica energica tensa misteriosa engracada triste neutra
  sons/     whoosh impacto pop-click risada transicao ambiente
  gifs/     reacao esporte meme
  imagens/  arquivo-esporte memes fundos overlays
  manifesto.json            1 entrada por arquivo, chave = sha1 do conteúdo
```
- As subpastas são só organização; pode criar, mover e renomear. Mover não perde metadados (o scan reencontra pelo hash). As subpastas viram `tags`.
- **Schema v2 em inglês** (`core/asset_schema.py` — mora no core para o core normalizar sem importar factories; schemas `assets/2`, `image-meta/2`, `video-meta/2`, `episode-assets/2`).
  Manifesto global: `{schema, updated, items{sha1: {id, type, path, name, ext, bytes, mtime_ns, s3_key, tags, license, ai_generated, source, notes, added, missing, duration_s, width, height}}}`
  com `type` = image|sfx|music|gif e `license` = own|free|licensed|campaign|unknown|third-party. Arquivos v1 (chaves em português) ainda são lidos — a carga
  normaliza para v2; quem grava usa sempre v2 (`assets-scan` regrava o manifesto global em v2, `assets-migrate-schema --apply` reescreve os sidecars das imagens).
  Valor desconhecido **bloqueia** o uso no clipe (`assets-check`): a campanha proíbe vídeo gerado por IA.
  A checagem automática de logo foi removida (2026-12-11); a regra editorial de logo continua em `documentos/REGRAS.md`.
  Para músicas, anotar a origem em `source` (as plataformas podem silenciar faixa com copyright).
- **Manifesto visual por imagem** (`<arquivo>.meta.json` ao lado do arquivo, viaja junto para o S3): `assets-fetch` baixa do Wikimedia Commons só domínio público/CC0
  e já grava `source` (site/page/title/license/author/description/date), `file` (width/height/aspect) e `defaults`; depois a imagem é LIDA uma vez pelo modelo de visão
  (`clippia assets-describe`, prompt `app/prompts/asset_describe_v2.md`, modelo VL NVIDIA do catálogo; cache por sha1 da imagem em `.clippia/llm` — re-rodar não gasta requisição;
  falha individual não bloqueia o lote) e o bloco `visual` é gravado em v2, tudo em inglês: description, how_to_use, do_not_use, pairs_with, hook_lines, objects, tags,
  scene, framing, people + people_count, focus x/y, text_in_image, energy, tone, color, sensitive, read_by (modelo + data), **domains** (enum, principal primeiro) e **not_for**. O `download-asset` faz o mesmo
  automaticamente na folha de quadros do B-roll (`--no-describe` desliga; falha = aviso, sidecar segue com visual vazio e `ai_generated` null pra revisão humana).
  O `assets-scan` copia dele o license e as tags; `assets-check` lista as imagens sem manifesto visual. `assets-find knockout victory` ranqueia por palavra-chave
  (zero tokens, campos em inglês) e só devolve imagem liberada (license/ai_generated) e não sensitive. No `split`, o clip.json pode
  trazer `{"pick": {"folder": "imagens/pessoas/mike-tyson", "q": ["knockout","ring"]}, "say": "mike tyson"}`: o motor escolhe a foto, sem repetir, e usa o `focus` dela no recorte.
- **S3 (futuro, não implementado):** `s3_key = <tipo>/<sha1[:2]>/<sha1><ext>` já é derivada, mais `manifesto.json` no prefixo.
  Sincronizar = subir o que falta por chave e baixar o que falta localmente; nada precisa ser renomeado. Credenciais em variável de
  ambiente global (ver `~/.claude/CLAUDE.md`), nunca no projeto.
