> Fonte original: `app/ARCHITECTURE.md` (seções "Reorganização de pastas das campanhas (EXECUTADA em 2026-12-04 — nova raiz configurável em vigor; legado intacto)"), movido em 2026-12-14 na Trilha B do PRD `docs/prds/scraper-campanhas/prd.md` (ver `../00_contexto/mapa-arquitetura.md`). Lar canônico a partir daqui; o monolito guarda só ponteiros.

## Reorganização de pastas das campanhas (EXECUTADA em 2026-12-04 — nova raiz configurável em vigor; legado intacto)

**Em vigor (2026-12-04):** a raiz das saídas saiu do código e passou a morar em `settings/*.yaml` — fonte única, sem flag de CLI.
- `settings/paths.yaml`: `roots.saida = C:/Users/mathe/Videos/Cortes` (destino), `roots.legado = content` (campanhas antigas, **só leitura**); pastas visíveis `bruto/`, `cortes/`, `transcricao/`, `documentos/`, `assets/`; estado interno escondido em `.clippia/` com `runs/`, `avaliacao/`, `cameras/`, `identidade/`, `cache/`.
- `settings/naming.yaml`: `raw.mp4` = download, `edited.mp4` = exportado; clipes `C##` com metadados em `_fontes/`; documentos `REGRAS.md` e `fontes.yaml`.
- `settings/campaigns.yaml`: apelidos de `--campaign` (`fortnite-creative`, `shannon-briggs`, `financial-audit`, `puffco`, `sledgehammer`, `inside-deal`).
- **Layout da campanha (2026-12-11):** `<raiz>/<tipo>/<influenciador>/<campanha>/` (`podcast/inside-deal/ryan-serhant`). O nível `campanhas/` das campanhas antigas não é mais criado; `Campaign.find` continua aceitando o caminho antigo e a pasta pode ser movida (as propriedades têm fallback).
- `core.settings.load()` é cached; `reload()` recarrega depois de trocar `SETTINGS_ROOT`. Nenhum módulo `core` importa `factories` nem `cli` (guarda em `test_arquitetura.py`).
- `core.paths.Campaign.find(name)`: apelido do YAML ou sufixo relativo nas duas raízes. Caminho absoluto, drive e `..` dão `SystemExit`; nome ambíguo também dá `SystemExit` (nunca escolha silenciosa). Propriedades `.bruto`/`.raw`, `.cortes`, `.transcricao`, `.documentos`/`.documento()`, `.config()`, `.interno`, `.runs`, `.avaliacao`, `.cameras`, `.identidade`, `.cache_dir`/`.cache`, `.registro`, `.rotulos`, `.transcript()`, `.new_run_dir()` — todas com fallback legado (`raw`, `cuts`, `.cache`, raiz da campanha).
- `core.sources`: `load/ids/escolher/caminho/offset/policy_fontes` leem `documentos/fontes.yaml` (fallback para `campanha.json` legado). **Regra das duas lives:** com 2+ entradas e sem `--episode`, `escolher()` fecha com `SystemExit` listando os ids — nunca escolhe um arquivo sozinho.
- `core.policy.CampaignPolicy` ganhou `fontes_offset_s`; `FilePolicy` lê REGRAS de `documentos/`, e `campanha.json`/`exclusoes.json` de `.clippia/` (com fallback na raiz das campanhas antigas).
- **Decisão final: só `cortes/`.** Não existe `cuts/` nem `clips/`: um único destino para os clipes gerados (a proposta histórica separava prévias brutas e finais; isso foi cortado).
- Nenhuma opção de CLI altera diretório de saída. `content/` permanece somente leitura e `Campaign.find` ainda o varre por sufixo para não quebrar trabalho existente.

### Histórico — proposta avaliada (à época ainda NÃO executada; executada com os ajustes acima em 2026-12-04)

Estado anterior: `content/podcast/double-coverage/campanhas/shannon-briggs` e `content/streams/BenDaDonnn`.
Alvo proposto (nota média dos 2 avaliadores Opus com /elicitacao: **7,25/10 — executar com ajustes**):
```
marcas/<marca>/
  identidade/                 logo e marca d'água (da MARCA, não da campanha)
  campanhas/<campanha>/       REGRAS.md  raw/  transcricao/  runs/  avaliacao/  cuts/ (prévias/brutos)  clips/ (finais p/ postar)
```
Ajustes obrigatórios antes de executar: manifesto (contagem/tamanho/hash) antes e depois dos arquivos que não são `raw/`; `Campaign.find` com teste
(já feito, escopo por sufixo e erro em ambiguidade); marca d'água obrigatória no render (a receita do app já a aplica); decidir o
destino do `registro.jsonl` antigo (congelado como histórico); atualizar AGENTS.md e docs no MESMO passo. Cortado por exagero: `marca.json`,
`tools/losslesscut/` (o exe não existe mais no projeto), convenção de nome `<slug>_<variante>_v<n>`. Pastas com `raw/` são movidas à mão pelo usuário.

## Retenção de versões e partição durável/efêmero (2026-12-14)

Só a versão **promovida** fica visível na raiz do clipe (`promoted_clip` em `core/cliplayout.py` continua a fonte única).
**Duráveis** ficam em `_fontes/<v>/`: `clip.json`, `<receita>-<v>.recipe.json` congelada, `saida.json`, `review.json`, loudnorm final e `preflight.md` (agora versionado, ao lado do spec; leitores aceitam o flat legado `_fontes/preflight.md` como fallback). `post.yaml` (contrato `post/1`, fonte única de postagem) fica em `_fontes/`, nível do clipe — não por versão; o `post.md` dele derivado fica na raiz.
**Efêmeros** de trabalho (`.ass`, `.filter.txt` uma vez só, `.filter.final.txt`, `.loudnorm-analise.filter.txt`, `.logo.png`, `.track.json`, `.corpo.mp4`, `score.json`, overlays) vivem em `.clippia/cache/render/<clipe>/<v>/` — cwd do ffmpeg no render, com fallback de leitura para o flat legado.
MP4 rebaixado na promoção vai para `.clippia/cache/mp4/<mp4_sha1>.mp4` (mover, dedupe por sha1, **sem TTL**), com `previous_version`/`previous_mp4_sha1`/`previous_mp4_cache` no `saida.json` da promovente; o `.md` rebaixado volta para `_fontes/<v>/` com guarda `.anterior` (nunca sobrescreve em silêncio — vale também para `review._promover`).
**Guarda de identidade (B-lite):** `content_hash` (spec efetivo canônico + receita nome/versão + sha dos assets do spec) gravado no `saida.json` novo; antes de alocar letra (`_persistir_spec` e render), hit idêntico para com mensagem nomeando versão+mp4 — sem letra nova, sem re-encode. Sem `content_hash` (legado), o hash é recomputado de `clip.json`+receita congelada.
`next_version` conta também os diretórios `_fontes/<v>/` existentes (letra com pasta nunca é reutilizada).
**TTL só do cache efêmero** (`retencao.cache_render_dias` em `settings/paths.yaml`, default 14): varredura por mtime no início de render/`swarm make`, tolerante a falha, logada em 1 linha. Nada disso toca `cortes/` nem o cache de MP4s: arquivo legado existente (corpo órfão, plano flat, MP4 antigo) **não** é movido/apagado automaticamente — só inventariado.
